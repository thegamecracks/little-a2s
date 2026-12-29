"""Asyncio scheduling of active and queued A2S requests."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import AsyncGenerator, Callable, Iterable
from contextlib import asynccontextmanager

from little_a2s.client.exchange import RequestExchange
from little_a2s.client.types import AddressIdentity, ClientEventT
from little_a2s.events import ClientEvent, ClientEventChallenge

log = logging.getLogger(__name__)

RequestKey = tuple[AddressIdentity, type[ClientEvent]]


class _RequestSlot:
    granted: asyncio.Future[None]
    result: asyncio.Future[ClientEvent | None] | None
    fail_exc: BaseException | None
    buffered_event: ClientEvent | None
    active: bool

    __slots__ = ("active", "buffered_event", "fail_exc", "granted", "result")

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.granted = loop.create_future()
        self.result = None
        self.fail_exc = None
        self.buffered_event = None
        self.active = False


class RequestScheduler:
    """Grant request keys to active requests and queue the rest."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Initialize the scheduler on its connection's event loop."""
        self._loop = loop
        self._requests: dict[RequestKey, asyncio.Future[ClientEvent | None]] = {}
        self._queues: dict[RequestKey, deque[_RequestSlot]] = {}

    async def exchange(
        self,
        identity: AddressIdentity,
        target: type[ClientEventT],
        send: Callable[[], None],
    ) -> ClientEventT:
        """Run one request exchange and return its target event."""
        key = (identity, target)
        exchange = RequestExchange(target)

        async with self._claim_request(key) as slot:
            while True:
                exchange.begin_send()
                fut: asyncio.Future[ClientEvent | None] = self._loop.create_future()
                slot.result = fut
                self._requests[key] = fut
                try:
                    send()
                    event = await fut
                finally:
                    if self._requests.get(key) is fut:  # pragma: no branch - one future per key
                        del self._requests[key]

                    slot.result = None

                if slot.fail_exc is not None:
                    raise slot.fail_exc

                if event is None and slot.buffered_event is not None:
                    event = slot.buffered_event
                    slot.buffered_event = None

                if event is not None:
                    target_event, _ = exchange.classify((event,))
                    assert target_event is not None

                    return target_event

    def deliver(
        self,
        identity: AddressIdentity,
        events: Iterable[ClientEvent],
    ) -> None:
        """Route received events and notify active requests of challenges."""
        challenge = False
        for event in events:
            if isinstance(event, ClientEventChallenge):
                challenge = True
            else:
                self._route_event(identity, event)

        if challenge:
            self._notify_challenge(identity)

    def fail_address(
        self,
        identity: AddressIdentity,
        exc: BaseException,
    ) -> None:
        """Fail active requests for one address, leaving queued requests waiting."""
        for (addr, _), queue in list(self._queues.items()):
            if addr != identity:
                continue

            for slot in list(queue):
                if slot.active:
                    self._fail_active_slot(slot, exc)

    def fail_all(self, exc: BaseException) -> None:
        """Fail every active and queued request."""
        for queue in list(self._queues.values()):
            for slot in list(queue):
                if slot.active:
                    self._fail_active_slot(slot, exc)
                else:
                    if slot.fail_exc is None:  # pragma: no branch - first error retained
                        slot.fail_exc = exc

                    if not slot.granted.done():  # pragma: no branch - grant pending until wake
                        slot.granted.set_result(None)

    def _route_event(self, identity: AddressIdentity, event: ClientEvent) -> None:
        key = (identity, type(event))
        fut = self._requests.get(key)
        if fut is None:
            log.debug("Ignoring unexpected %s", type(event).__name__)

            return

        if fut.done():
            self._buffer_event(key, fut, event)

            return

        fut.set_result(event)

    def _buffer_event(
        self,
        key: RequestKey,
        fut: asyncio.Future[ClientEvent | None],
        event: ClientEvent,
    ) -> None:
        if fut.cancelled() or fut.result() is not None:
            return

        queue = self._queues.get(key)
        if not queue:  # pragma: no cover - pending future implies queue
            return

        slot = queue[0]
        if slot.active and slot.result is fut:  # pragma: no branch - active slot matches
            slot.buffered_event = event

    def _notify_challenge(self, identity: AddressIdentity) -> None:
        for (fut_addr, _), fut in list(self._requests.items()):
            if identity == fut_addr and not fut.done():
                fut.set_result(None)

    def _fail_active_slot(self, slot: _RequestSlot, exc: BaseException) -> None:
        result = slot.result
        if result is None:  # pragma: no cover - active slot has a future
            return

        if not result.done():
            result.set_exception(exc)
        elif not result.cancelled() and result.result() is None:  # pragma: no branch - done-null
            slot.fail_exc = exc

    @asynccontextmanager
    async def _claim_request(
        self,
        key: RequestKey,
    ) -> AsyncGenerator[_RequestSlot]:
        slot = _RequestSlot(self._loop)
        queue = self._queues.setdefault(key, deque())
        queue.append(slot)
        if len(queue) == 1:
            slot.granted.set_result(None)

        try:
            await slot.granted
            if slot.fail_exc is not None:
                raise slot.fail_exc

            slot.active = True
            yield slot
        finally:
            slot.active = False
            slot.buffered_event = None
            if slot in queue:  # pragma: no branch - removed only here
                queue.remove(slot)

            if queue:
                if not queue[0].granted.done():  # pragma: no branch - granted once
                    queue[0].granted.set_result(None)
            else:
                self._queues.pop(key, None)
