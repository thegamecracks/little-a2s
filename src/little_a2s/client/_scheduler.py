"""Asyncio scheduling of active and queued A2S requests."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import AsyncGenerator, Callable, Iterable
from contextlib import asynccontextmanager, suppress
from typing import assert_never

from little_a2s.client._exchange import (
    RequestExchange,
    RequestFailed,
    RequestSend,
    RequestSucceeded,
    RequestWait,
)
from little_a2s.client.types import AddressIdentity, ClientEventT
from little_a2s.events import ClientEvent

__all__ = ("RequestScheduler",)

log = logging.getLogger(__name__)

RequestKey = tuple[AddressIdentity, type[ClientEvent]]
"""The canonical address identity and target event type for a request."""


class _ActiveRequest:
    """The asyncio delivery state for one active request."""

    __slots__ = ("events", "fail_exc", "wakeup")

    def __init__(self) -> None:
        self.wakeup = asyncio.Event()
        self.events: list[ClientEvent] = []
        self.fail_exc: BaseException | None = None

    def deliver(self, events: list[ClientEvent]) -> None:
        self.events.extend(events)
        self.wakeup.set()

    def fail(self, exc: BaseException) -> None:
        if self.fail_exc is None:  # pragma: no branch - first error retained
            self.fail_exc = exc

        self.wakeup.set()


class _WaiterFailure:
    """A failure handed directly to a queued request."""

    __slots__ = ("error",)

    def __init__(self, error: BaseException) -> None:
        self.error = error


class _KeyState:
    """The active request and queued waiters for one request key."""

    __slots__ = ("active", "waiters")

    def __init__(self, active: _ActiveRequest) -> None:
        self.active = active
        self.waiters: deque[asyncio.Future[_ActiveRequest | _WaiterFailure]] = deque()


class RequestScheduler:
    """Grant request keys to active requests and queue the rest.

    Requests are keyed by canonical address identity and target event type.
    At most one request is active per key; additional requests wait in FIFO
    order.

    The scheduler routes received events to the matching active requests, wakes
    active same-address requests on challenges, and fans failures out to active
    or all pending requests.

    """

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        """Initialize the scheduler on its connection's event loop."""
        self._loop = loop
        self._keys: dict[RequestKey, _KeyState] = {}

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

        async with self._claim_request(key) as active:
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
                    events, failure = await self._wait_for_active(active)
                    if events:
                        action = exchange.receive(events)

                    if failure is not None:
                        action = exchange.fail(failure)
                elif isinstance(action, RequestSucceeded):
                    return action.event
                elif isinstance(action, RequestFailed):
                    raise action.error
                else:
                    assert_never(action)

    async def _wait_for_active(
        self,
        active: _ActiveRequest,
    ) -> tuple[list[ClientEvent], BaseException | None]:
        while not active.events and active.fail_exc is None:
            active.wakeup.clear()
            await active.wakeup.wait()

        events = active.events
        active.events = []
        failure = active.fail_exc
        active.fail_exc = None
        return events, failure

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
        for (addr, _), state in list(self._keys.items()):
            if addr != identity:
                continue

            state.active.deliver(event_list)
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
        for (addr, _), state in list(self._keys.items()):
            if addr != identity:
                continue

            state.active.fail(exc)

    def fail_all(self, exc: BaseException) -> None:
        """Fail every active and queued request with the given exception.

        Active requests receive the exception through their wakeup state.
        Queued requests fail directly through their waiter.

        """
        for state in list(self._keys.values()):
            state.active.fail(exc)
            while state.waiters:
                waiter = state.waiters.popleft()
                if not waiter.done():  # pragma: no branch - cancellation removes waiters
                    waiter.set_result(_WaiterFailure(exc))

    def _release_active(
        self,
        key: RequestKey,
        state: _KeyState,
        active: _ActiveRequest,
    ) -> None:
        assert state.active is active
        active.events.clear()
        active.fail_exc = None

        while state.waiters:
            waiter = state.waiters.popleft()
            if waiter.done():  # pragma: no cover - cancellation races handoff
                continue

            next_active = _ActiveRequest()
            state.active = next_active
            waiter.set_result(next_active)
            return

        self._keys.pop(key, None)

    @asynccontextmanager
    async def _claim_request(
        self,
        key: RequestKey,
    ) -> AsyncGenerator[_ActiveRequest]:
        """Acquire the key's active request or wait in FIFO order.

        Yields an active request after all earlier queued requests finish. On
        exit, cancellation, or failure, releases the active request and grants
        the next queued waiter.
        """
        state = self._keys.get(key)
        if state is None:
            active = _ActiveRequest()
            state = _KeyState(active)
            self._keys[key] = state
        else:
            waiter = self._loop.create_future()
            state.waiters.append(waiter)
            try:
                outcome = await waiter
            except BaseException:
                if waiter.cancelled():
                    with suppress(ValueError):
                        state.waiters.remove(waiter)
                elif waiter.done():  # pragma: no cover - cancellation races handoff
                    result = waiter.result()
                    if isinstance(result, _ActiveRequest):
                        self._release_active(key, state, result)
                raise

            if isinstance(outcome, _WaiterFailure):
                raise outcome.error

            active = outcome

        try:
            yield active
        finally:
            self._release_active(key, state, active)
