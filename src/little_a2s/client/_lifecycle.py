"""Asyncio connection lifecycle state for the asynchronous A2S clients."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum, auto

from little_a2s.client.types import Address
from little_a2s.errors import (
    ClientAlreadyStartedError,
    ConnectorDidNotConnectError,
    EventLoopMismatchError,
    TransportAlreadyConnectedError,
    TransportNotConnectedError,
)

__all__ = ("ConnectionLifecycle",)

log = logging.getLogger(__name__)


class _State(Enum):
    """Lifecycle phases of an asynchronous client connection."""

    UNSTARTED = auto()
    STARTING = auto()
    STARTED = auto()
    CLOSING = auto()
    RETIRED = auto()


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionOutcome:
    """Errors produced when a connection loses its transport or closes.

    ``request_error`` fails pending requests, while ``close_error`` is the
    improper-loss error that the first close re-raises.

    """

    request_error: BaseException | None = None
    close_error: BaseException | None = None


class ConnectionLifecycle:
    """Own the phases, loop affinity, transport, and teardown of a connection.

    The client adapter forwards callbacks and supplies the connector awaitable;
    this module owns startup rollback, shared close teardown, loss recording,
    and the default remote address.

    """

    def __init__(self) -> None:
        """Initialize an unstarted, loop-unbound connection lifecycle."""
        self._loop: asyncio.AbstractEventLoop | None = None
        self._state = _State.UNSTARTED
        self._transport: asyncio.DatagramTransport | None = None
        self._remote_addr: Address | None = None
        self._teardown_fut: asyncio.Future[None] | None = None
        self._start_done: asyncio.Future[None] | None = None
        self._loss_exc: BaseException | None = None
        self._unreported_request_error: BaseException | None = None

    @property
    def default_remote_addr(self) -> Address | None:
        """Return the default remote address established by startup."""
        return self._remote_addr

    @property
    def is_unstarted(self) -> bool:
        """Return whether the connection is in the unstarted phase."""
        return self._state is _State.UNSTARTED

    @property
    def is_retired(self) -> bool:
        """Return whether the connection is in the retired phase."""
        return self._state is _State.RETIRED

    def operation_loop(self) -> asyncio.AbstractEventLoop:
        """Return the running loop or raise if it differs from the bound loop."""
        loop = asyncio.get_running_loop()
        if self._loop is not None and loop is not self._loop:
            raise EventLoopMismatchError

        return loop

    def callback_loop_is_current(self) -> bool:
        """Return whether a callback is running on the bound loop, if any."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # pragma: no cover - no-loop callbacks allowed
            return True

        return self._loop is None or loop is self._loop

    @property
    def transport(self) -> asyncio.DatagramTransport:
        """Return the current transport, checking connection and loop affinity.

        :raises TransportNotConnectedError: No transport is connected.
        :raises EventLoopMismatchError:
            Accessed from a different running event loop.

        """
        if self._transport is None:
            raise TransportNotConnectedError

        self.operation_loop()
        return self._transport

    def require_started(self) -> None:
        """Check loop affinity and the started phase before a request.

        :raises TransportNotConnectedError:
            The connection is not started or has no transport.
        :raises EventLoopMismatchError:
            Called from a different running event loop.

        """
        self.operation_loop()
        if self._state is not _State.STARTED or self._transport is None:
            raise TransportNotConnectedError

    def accepts_datagrams(self) -> bool:
        """Return whether datagram callbacks should be processed."""
        return self._state is _State.STARTED and self._transport is not None

    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        """Record a transport during startup.

        :raises TransportAlreadyConnectedError:
            Called outside the starting phase or when a transport is already
            recorded.

        """
        if not self.callback_loop_is_current():
            return

        if self._state is not _State.STARTING or self._transport is not None:
            raise TransportAlreadyConnectedError

        self._transport = transport

    def connection_lost(self, exc: Exception | None) -> ConnectionOutcome | None:
        """Record transport loss and return the error pending requests need."""
        if not self.callback_loop_is_current():
            return None

        if self._state in (_State.UNSTARTED, _State.RETIRED):
            return None

        self._transport = None
        self._loss_exc = exc
        error = exc if exc is not None else ConnectionError("Connection closed")
        self._resolve_teardown()
        return ConnectionOutcome(request_error=error)

    async def start(self, connector: Callable[[], Awaitable[Address | None]]) -> None:
        """Run startup around the connector and commit the started phase.

        :raises ClientAlreadyStartedError: The connection is not unstarted.
        :raises ConnectorDidNotConnectError:
            The connector returned without establishing a transport.
        :raises EventLoopMismatchError:
            Called on a different running event loop.

        """
        loop = self.operation_loop()
        if self._state is not _State.UNSTARTED:
            raise ClientAlreadyStartedError

        self._loop = loop
        self._state = _State.STARTING
        self._teardown_fut = loop.create_future()
        start_done = self._start_done = loop.create_future()
        try:
            remote_addr = await connector()
        except BaseException:
            self._rollback_start(start_done)
            raise

        if self._transport is None:
            self._rollback_start(start_done)
            raise ConnectorDidNotConnectError

        self._remote_addr = remote_addr
        self._state = _State.STARTED
        self._start_done = None
        if not start_done.done():  # pragma: no branch - resolved once on completion
            start_done.set_result(None)

    async def close(self) -> ConnectionOutcome:
        """Close the connection and wait for shared teardown.

        :raises EventLoopMismatchError:
            Called on a different running event loop.

        """
        self.operation_loop()
        if self._state in (_State.UNSTARTED, _State.RETIRED):
            return ConnectionOutcome()

        if self._state is _State.STARTING and not await self._wait_for_start():
            return ConnectionOutcome()

        if self._state is _State.CLOSING:
            await self._wait_for_teardown()
            return ConnectionOutcome()

        self._state = _State.CLOSING
        self._close_transport()
        await self._wait_for_teardown()
        return self._finish_close()

    def reset(self) -> None:
        """Retire the connection and discard its per-connection state."""
        self._transport = None
        self._remote_addr = None
        self._teardown_fut = None
        self._start_done = None
        self._loss_exc = None
        self._unreported_request_error = None
        self._state = _State.RETIRED

    def _rollback_start(self, start_done: asyncio.Future[None]) -> None:
        transport = self._transport
        self._remote_addr = None
        self._transport = None
        self._teardown_fut = None
        self._loss_exc = None
        self._unreported_request_error = None
        self._loop = None
        self._state = _State.UNSTARTED
        self._start_done = None
        if not start_done.done():  # pragma: no branch - resolved once on rollback
            start_done.set_result(None)

        if transport is not None:
            try:
                transport.close()
            except Exception:
                log.debug("Failed to close rolled-back transport", exc_info=True)

    async def _wait_for_start(self) -> bool:
        start_done = self._start_done
        if start_done is not None:  # pragma: no branch - set for whole STARTING phase
            await asyncio.shield(start_done)

        return self._state not in (_State.UNSTARTED, _State.RETIRED)

    async def _wait_for_teardown(self) -> None:
        teardown = self._teardown_fut
        if teardown is not None:  # pragma: no branch - teardown exists until retired
            await asyncio.shield(teardown)

    def _close_transport(self) -> None:
        transport = self._transport
        if transport is None:
            return

        try:
            transport.close()
        except Exception as exc:  # noqa: BLE001
            self._transport = None
            self._loss_exc = exc
            self._unreported_request_error = exc
            self._resolve_teardown()

    def _finish_close(self) -> ConnectionOutcome:
        self._state = _State.RETIRED
        self._transport = None
        self._remote_addr = None
        self._teardown_fut = None
        close_error = self._loss_exc
        request_error = self._unreported_request_error
        self._loss_exc = None
        self._unreported_request_error = None
        return ConnectionOutcome(
            request_error=request_error,
            close_error=close_error,
        )

    def _resolve_teardown(self) -> None:
        teardown = self._teardown_fut
        if teardown is not None and not teardown.done():  # pragma: no branch - resolves once
            teardown.set_result(None)
