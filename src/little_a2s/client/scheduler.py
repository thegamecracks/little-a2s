"""Asyncio scheduling of active and queued A2S requests."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import AsyncGenerator, Callable, Iterable
from contextlib import asynccontextmanager
from typing import assert_never

from little_a2s.client.exchange import (
    RequestExchange,
    RequestFailed,
    RequestSend,
    RequestSucceeded,
    RequestWait,
)
from little_a2s.client.types import AddressIdentity, ClientEventT
from little_a2s.events import ClientEvent

log = logging.getLogger(__name__)

RequestKey = tuple[AddressIdentity, type[ClientEvent]]
"""The canonical address identity and target event type for a request."""


class _RequestSlot:
    granted: asyncio.Future[None]
    wakeup: asyncio.Event
    events: list[ClientEvent]
    fail_exc: BaseException | None
    active: bool

    __slots__ = ("active", "events", "fail_exc", "granted", "wakeup")

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.granted = loop.create_future()
        self.wakeup = asyncio.Event()
        self.events = []
        self.fail_exc = None
        self.active = False


class RequestScheduler:
    """Grant request keys to active requests and queue the rest.

    Requests are keyed by canonical address identity and target event type.
    At most one request is active per key; additional requests wait in FIFO
    order.

    The scheduler routes received events to the matching active request, wakes
    active same-address requests on challenges, and fans failures out to active
    or all pending requests.

    """

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Initialize the scheduler on its connection's event loop."""
        self._loop = loop
        self._queues: dict[RequestKey, deque[_RequestSlot]] = {}

    async def exchange(
        self,
        identity: AddressIdentity,
        target: type[ClientEventT],
        send: Callable[[], None],
    ) -> ClientEventT:
        """Run one request exchange and return its target event.

        Holds the request's key for the entire exchange, including challenge
        retries, and sends at most three times before raising
        :exc:`ChallengeError`. Cancellation releases the slot and wakes the
        next queued request.

        :raises ChallengeError: All three sends were challenged.
        :raises PayloadError: A malformed datagram failed this request.
        :raises ConnectionError: The transport closed cleanly while pending.

        """
        key = (identity, target)
        exchange = RequestExchange(target)

        async with self._claim_request(key) as slot:
            action = exchange.start()
            while True:
                if isinstance(action, RequestSend):
                    try:
                        send()
                    except Exception as exc:  # noqa: BLE001
                        action = exchange.fail(exc)
                    else:
                        action = RequestWait()
                elif isinstance(action, RequestWait):
                    slot.wakeup.clear()
                    await slot.wakeup.wait()
                    events = slot.events
                    slot.events = []
                    if events:
                        action = exchange.receive(events)

                    failure = slot.fail_exc
                    if failure is not None:
                        slot.fail_exc = None
                        action = exchange.fail(failure)
                elif isinstance(action, RequestSucceeded):
                    return action.event
                elif isinstance(action, RequestFailed):
                    raise action.error
                else:
                    assert_never(action)

    def deliver(
        self,
        identity: AddressIdentity,
        events: Iterable[ClientEvent],
    ) -> None:
        """Deliver received events to active requests for the address.

        Every active request for the address receives the same events and is
        woken to classify them. Events for an address with no active request are
        ignored.

        """
        event_list = list(events)
        delivered = False
        for (addr, _), queue in list(self._queues.items()):
            if addr != identity:
                continue

            slot = queue[0]
            if not slot.active:  # pragma: no cover - head becomes active when granted
                continue

            slot.events.extend(event_list)
            slot.wakeup.set()
            delivered = True

        if not delivered:
            for event in event_list:
                log.debug("Ignoring unexpected %s", type(event).__name__)

    def fail_address(
        self,
        identity: AddressIdentity,
        exc: BaseException,
    ) -> None:
        """Fail active requests for one address, leaving queued requests waiting.

        Every active request for the address receives the same exception
        instance. Queued requests for that address are untouched and proceed
        when their slot opens.

        """
        for (addr, _), queue in list(self._queues.items()):
            if addr != identity:
                continue

            for slot in list(queue):
                if slot.active:
                    self._fail_active_slot(slot, exc)

    def fail_all(self, exc: BaseException) -> None:
        """Fail every active and queued request with the given exception.

        Active requests receive the exception and queued requests retain it
        until they are granted their slot.

        """
        for queue in list(self._queues.values()):
            for slot in list(queue):
                if slot.active:
                    self._fail_active_slot(slot, exc)
                else:
                    if slot.fail_exc is None:  # pragma: no branch - first error retained
                        slot.fail_exc = exc

                    if not slot.granted.done():  # pragma: no branch - grant pending until wake
                        slot.granted.set_result(None)

    def _fail_active_slot(self, slot: _RequestSlot, exc: BaseException) -> None:
        if slot.fail_exc is None:  # pragma: no branch - first error retained
            slot.fail_exc = exc

        slot.wakeup.set()

    @asynccontextmanager
    async def _claim_request(
        self,
        key: RequestKey,
    ) -> AsyncGenerator[_RequestSlot]:
        """Acquire the key's active slot or wait in FIFO order.

        Yields an active slot after all earlier queued requests finish. On
        exit, cancellation, or failure, removes the slot and grants the next
        queued request.
        """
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
            slot.events.clear()
            if slot in queue:  # pragma: no branch - removed only here
                queue.remove(slot)

            if queue:
                if not queue[0].granted.done():  # pragma: no branch - granted once
                    queue[0].granted.set_result(None)
            else:
                self._queues.pop(key, None)
