"""Asynchronous A2S client implementations."""

from __future__ import annotations

import asyncio
import logging
import socket
from collections.abc import Awaitable, Callable
from enum import Enum, auto
from functools import partial
from types import TracebackType
from typing import TYPE_CHECKING, ClassVar, Self, cast, overload

from little_a2s.client.exchange import (
    ClientCore,
    normalize_address,
    resolve_endpoint,
)
from little_a2s.client.scheduler import RequestScheduler
from little_a2s.client.types import (
    Address,
    AddressIdentity,
    ClientEventT,
)
from little_a2s.errors import (
    ClientAlreadyStartedError,
    ConnectorDidNotConnectError,
    EventLoopMismatchError,
    PayloadError,
    TransportAlreadyConnectedError,
    TransportNotConnectedError,
)
from little_a2s.events import (
    ClientEvent,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
)
from little_a2s.packets import ClientPacket
from little_a2s.protocol import A2SClientProtocol, Dialect

log = logging.getLogger(__name__)

if not TYPE_CHECKING:

    def override(func: Callable[..., object]) -> Callable[..., object]:
        """No-op decorator used when type checking is disabled."""
        return func


if TYPE_CHECKING:
    from typing_extensions import override


class _State(Enum):
    """Lifecycle phases of an asynchronous client connection."""

    UNSTARTED = auto()
    STARTING = auto()
    STARTED = auto()
    CLOSING = auto()
    RETIRED = auto()


class AsyncA2S(asyncio.DatagramProtocol):
    """An asynchronous client for A2S queries.

    ::

        async with asyncio.timeout(3), AsyncA2S.from_addr("127.0.0.1", 27015) as a2s:
            print(await a2s.info())
            print(await a2s.players())
            print(await a2s.rules())

    This follows the Source format. For the Goldsource equivalent,
    see :class:`AsyncA2SGoldsource`.

    For how lifecycle phases, loop affinity, queueing, and shutdown fit together,
    see :doc:`/explanation/about-client-lifecycles`. For the exact contract, see
    :doc:`/reference/client-behaviour`.

    :param connector:
        A callable taking this client and returning an awaitable that resolves
        to a remote address or ``None``. It must call :meth:`connection_made`
        with a usable datagram transport before returning. See also
        :meth:`from_addr()`, :meth:`from_ipv4()`, and :meth:`from_ipv6()`.

    .. versionadded:: 0.5.0

    .. versionchanged:: 0.7.0

        Fixed :exc:`PayloadError` not being raised by request methods.

        Concurrent, pending requests to one address can raise the same PayloadError
        if any received packet is malformed.

    .. versionchanged:: 1.0.0

        Enforces the single-loop lifecycle with start rollback, idempotent
        close and shared teardown, retirement after close, per-key FIFO request
        scheduling with cancellation, challenge fanout, and shared
        malformed-datagram failure for active same-address requests. Raises
        specific exception subclasses that remain compatible with previous
        standard types.
    """

    _remote_addr: Address | None = None
    _transport: asyncio.DatagramTransport | None = None
    _dialect: ClassVar[Dialect] = Dialect.SOURCE
    _info_event_type: ClassVar[type[ClientEvent]] = ClientEventInfo
    _scheduler: RequestScheduler | None

    def __init__(
        self,
        connector: Callable[[Self], Awaitable[Address | None]],
    ) -> None:
        """Initialize the client with the given transport connector.

        Construction does not bind an event loop or create a transport. See
        :doc:`/explanation/about-client-lifecycles` for why startup owns the
        connection.
        """
        self.connector = connector
        self._loop: asyncio.AbstractEventLoop | None = None
        self._state = _State.UNSTARTED
        self._remote_addr = None
        self._transport = None
        self._core = ClientCore(self._create_protocol, subject="Transport")
        self._scheduler = None
        self._teardown_fut: asyncio.Future[None] | None = None
        self._start_done: asyncio.Future[None] | None = None
        self._loss_exc: BaseException | None = None

    def _reset(self) -> None:
        self._core.reset()
        self._scheduler = None
        self._transport = None
        self._remote_addr = None
        self._teardown_fut = None
        self._start_done = None
        self._loss_exc = None
        self._state = _State.RETIRED

    def _operation_loop(self) -> asyncio.AbstractEventLoop:
        loop = asyncio.get_running_loop()
        if self._loop is not None and loop is not self._loop:
            raise EventLoopMismatchError

        return loop

    def _callback_loop_is_current(self) -> bool:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # pragma: no cover - no-loop callbacks allowed
            return True

        return self._loop is None or loop is self._loop

    # Connection methods

    async def __aenter__(self) -> Self:
        """Call :meth:`start` and return this client."""
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Call :meth:`close` and reset per-connection state.

        Per-connection state is reset in a ``finally`` path even if
        :meth:`close` re-raises a transport-loss exception. The client is not
        reusable after context exit.

        .. versionchanged:: 1.0.0

            Resets per-connection state in a ``finally`` path and retires the
            client after exit.
        """
        try:
            await self.close()
        finally:
            self._reset()

    async def start(self) -> None:
        """Call the connector function to create the datagram transport.

        For the lifecycle phases, startup rollback, and timeout placement, see
        :doc:`/explanation/about-client-lifecycles`. For the exact connector and loop
        contract, see :doc:`/reference/client-behaviour`.

        To use different timeouts for startup and requests, start the client
        separately and always close it::

            a2s = AsyncA2S.from_addr("example.com", 27015)
            try:
                async with asyncio.timeout(3):
                    await a2s.start()
                async with asyncio.timeout(3):
                    print(await a2s.info())
            finally:
                await a2s.close()

        :raises OSError: The connector could not resolve the address.
        :raises ClientAlreadyStartedError: The client is not in the unstarted state.
        :raises ConnectorDidNotConnectError:
            The connector returned without establishing a transport.
        :raises EventLoopMismatchError:
            Called on a different running event loop.

        .. versionchanged:: 1.0.0

            Added loop binding, explicit lifecycle phases, rollback and retry
            after failed start, single-use connections, and specific
            exceptions.
        """
        loop = self._operation_loop()
        if self._state is not _State.UNSTARTED:
            raise ClientAlreadyStartedError

        self._loop = loop
        self._state = _State.STARTING
        self._scheduler = RequestScheduler(loop)
        self._teardown_fut = loop.create_future()
        start_done = self._start_done = loop.create_future()
        try:
            remote_addr = await self.connector(self)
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

    def _rollback_start(self, start_done: asyncio.Future[None]) -> None:
        transport = self._transport
        self._remote_addr = None
        self._transport = None
        self._core.reset()
        self._scheduler = None
        self._teardown_fut = None
        self._loss_exc = None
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

    async def close(self) -> None:
        """Close the current datagram transport and wait for teardown.

        For what happens to pending requests during shutdown, see
        :doc:`/explanation/about-client-lifecycles`. For idempotency, transport-loss,
        and shared-teardown rules, see :doc:`/reference/client-behaviour`.

        :raises EventLoopMismatchError:
            Called on a different running event loop.
        :raises BaseException:
            Re-raises the transport-loss exception on the first close after an
            improper connection close.

        .. versionchanged:: 1.0.0

            Made close idempotent, shared teardown among concurrent calls,
            retired the client after close, and propagated transport-loss
            exceptions only from the first close.
        """
        self._operation_loop()
        if self._state in (_State.UNSTARTED, _State.RETIRED):
            return

        if self._state is _State.STARTING and not await self._wait_for_start():
            return

        if self._state is _State.CLOSING:
            await self._wait_for_teardown()
            return

        self._state = _State.CLOSING
        self._close_transport()
        await self._wait_for_teardown()
        self._finish_close()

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
            assert self._scheduler is not None
            self._scheduler.fail_all(exc)
            self._resolve_teardown()

    def _finish_close(self) -> None:
        self._state = _State.RETIRED
        self._transport = None
        self._remote_addr = None
        self._core.reset()
        self._scheduler = None
        self._teardown_fut = None
        loss = self._loss_exc
        self._loss_exc = None
        if loss is not None:
            raise loss

    @property
    def transport(self) -> asyncio.DatagramTransport:
        """The current datagram transport.

        See :doc:`/reference/client-behaviour` for when the property is cleared and
        which loop checks apply.

        :raises TransportNotConnectedError: No transport is connected.
        :raises EventLoopMismatchError:
            Accessed from a different running event loop.

        .. versionchanged:: 1.0.0

            Clears the transport on close or loss, checks loop affinity, and
            raises :exc:`TransportNotConnectedError`.
        """
        if self._transport is None:
            raise TransportNotConnectedError

        self._operation_loop()
        return self._transport

    # Constructor methods

    @classmethod
    def from_addr(
        cls,
        host: str,
        port: int,
        *,
        prefer_ipv4: bool = True,
    ) -> Self:
        """Resolve the given host and create a connected A2S query.

        ::

            async with asyncio.timeout(3), AsyncA2S.from_addr("127.0.0.1", 27015) as a2s:
                print(await a2s.info())
                print(await a2s.players())
                print(await a2s.rules())

        If you're deciding when hostname resolution runs or how to bound startup, see
        :doc:`/explanation/about-client-lifecycles`. For resolution ordering and
        error rules, see :doc:`/reference/client-behaviour`.

        :param host: The IPv4 address, IPv6 address, or domain name to query.
        :param port: The port to query.
        :param prefer_ipv4: If True, prefer to resolve hostnames to IPv4 addresses.
        :raises AddressResolutionError: No address was returned for the host.

        .. versionchanged:: 1.0.0

            Canonicalizes the resolved address identity and raises
            ``AddressResolutionError`` when resolution returns no results.
        """
        connector = partial(
            cls._connect_from_addr,
            host=host,
            port=port,
            prefer_ipv4=prefer_ipv4,
        )
        return cls(connector)

    async def _connect_from_addr(
        self,
        *,
        host: str,
        port: int,
        prefer_ipv4: bool = True,
    ) -> Address:
        """Resolve ``host`` and create a connected datagram endpoint."""
        loop = asyncio.get_running_loop()
        addresses = await loop.getaddrinfo(
            host,
            port,
            type=socket.SOCK_DGRAM,
            proto=socket.IPPROTO_UDP,
        )
        endpoint = resolve_endpoint(addresses, prefer_ipv4=prefer_ipv4)
        sock = endpoint.connect_socket(timeout=0.0)
        try:
            await loop.create_datagram_endpoint(
                lambda: self,
                sock=sock,
            )
        except BaseException:  # pragma: no cover - loop only fails before ownership
            sock.close()
            raise

        return endpoint.destination

    @classmethod
    def from_ipv4(cls) -> Self:
        """Create an unconnected A2S query with a UDP IPv4 datagram endpoint.

        This allows you to use the same endpoint with ``addr`` arguments::

            async with asyncio.timeout(3), AsyncA2S.from_ipv4() as a2s:
                info = await a2s.info(("127.0.0.1", 2303))
                info = await a2s.info(("127.0.0.1", 27015))

        See :doc:`/explanation/about-client-lifecycles` and
        :doc:`/reference/client-behaviour` for endpoint and address rules.

        .. versionchanged:: 1.0.0

            Request addresses are validated and canonicalized.
        """
        connector = partial(cls._connect_from_family, family=socket.AF_INET)
        return cls(connector)

    @classmethod
    def from_ipv6(cls) -> Self:
        """Create an unconnected A2S query with a UDP IPv6 datagram endpoint.

        This allows you to use the same endpoint with ``addr`` arguments::

            async with asyncio.timeout(3), AsyncA2S.from_ipv6() as a2s:
                info = await a2s.info(("::1", 2303))
                info = await a2s.info(("::1", 27015))

        See :doc:`/explanation/about-client-lifecycles` and
        :doc:`/reference/client-behaviour` for endpoint and address rules.

        .. versionchanged:: 1.0.0

            Request addresses are validated and canonicalized.
        """
        connector = partial(cls._connect_from_family, family=socket.AF_INET6)
        return cls(connector)

    async def _connect_from_family(self, *, family: socket.AddressFamily) -> None:
        """Create an unconnected datagram endpoint for the given family."""
        loop = asyncio.get_running_loop()
        await loop.create_datagram_endpoint(
            lambda: self,
            local_addr=("::" if family == socket.AF_INET6 else "0.0.0.0", 0),  # noqa: S104
            family=family,
            proto=socket.IPPROTO_UDP,
        )

    # Request methods

    @overload
    async def info(
        self: AsyncA2SGoldsource,
        addr: Address | None = None,
    ) -> ClientEventGoldsourceInfo: ...

    @overload
    async def info(self, addr: Address | None = None) -> ClientEventInfo: ...

    async def info(
        self,
        addr: Address | None = None,
    ) -> ClientEventInfo | ClientEventGoldsourceInfo:
        """Send an A2S_INFO request and wait for a response.

        If requests are queueing, cancelling, or failing under concurrency, see
        :doc:`/explanation/about-client-lifecycles`. For the queueing, challenge, and
        malformed-datagram contract, see :doc:`/reference/client-behaviour`.

        .. versionchanged:: 1.0.0

            Added lifecycle and loop checks, per-key FIFO request queueing,
            challenge fanout, cancellation slot release, and shared
            malformed-datagram :exc:`PayloadError` delivery.

        :param addr:
            The address to send the request to.
            Does not apply if the client is already connected to an address,
            such as from :meth:`from_addr()`.

        :raises ChallengeError: All three sends received only challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises ConnectionError: The transport closed cleanly while pending.
        :raises TransportNotConnectedError:
            The client is not in the started state or has no transport.
        :raises EventLoopMismatchError: Called on a different running event loop.
        :raises RemoteAddressDisallowedError:
            The client is connected and ``addr`` was passed.
        :raises MissingRemoteAddressError:
            The client is unconnected and ``addr`` was omitted.
        :raises TypeError: ``addr`` has an invalid shape or field type.
        :raises ValueError: ``addr`` has an invalid host, port, or IPv6 field value.
        """
        identity, destination = self._prepare_request(addr)
        proto = self._core.protocol_for(identity)
        return cast(
            ClientEventInfo | ClientEventGoldsourceInfo,
            await self._send(self._info_event_type, identity, destination, proto.info),
        )

    async def players(self, addr: Address | None = None) -> ClientEventPlayers:
        """Send an A2S_PLAYER request and wait for a response.

        Shares the behavior described for :meth:`info`.

        .. versionchanged:: 1.0.0

            Added lifecycle and loop checks, per-key FIFO request queueing,
            challenge fanout, cancellation slot release, and shared
            malformed-datagram :exc:`PayloadError` delivery.

        :param addr:
            The address to send the request to.
            Does not apply if the client is already connected to an address,
            such as from :meth:`from_addr()`.

        :raises ChallengeError: All three sends received only challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises ConnectionError: The transport closed cleanly while pending.
        :raises TransportNotConnectedError:
            The client is not in the started state or has no transport.
        :raises EventLoopMismatchError: Called on a different running event loop.
        :raises RemoteAddressDisallowedError:
            The client is connected and ``addr`` was passed.
        :raises MissingRemoteAddressError:
            The client is unconnected and ``addr`` was omitted.
        :raises TypeError: ``addr`` has an invalid shape or field type.
        :raises ValueError: ``addr`` has an invalid host, port, or IPv6 field value.
        """
        identity, destination = self._prepare_request(addr)
        proto = self._core.protocol_for(identity)
        return await self._send(ClientEventPlayers, identity, destination, proto.players)

    async def rules(self, addr: Address | None = None) -> ClientEventRules:
        """Send an A2S_RULES request and wait for a response.

        Shares the behavior described for :meth:`info`.

        .. versionchanged:: 1.0.0

            Added lifecycle and loop checks, per-key FIFO request queueing,
            challenge fanout, cancellation slot release, and shared
            malformed-datagram :exc:`PayloadError` delivery.

        :param addr:
            The address to send the request to.
            Does not apply if the client is already connected to an address,
            such as from :meth:`from_addr()`.

        :raises ChallengeError: All three sends received only challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises ConnectionError: The transport closed cleanly while pending.
        :raises TransportNotConnectedError:
            The client is not in the started state or has no transport.
        :raises EventLoopMismatchError: Called on a different running event loop.
        :raises RemoteAddressDisallowedError:
            The client is connected and ``addr`` was passed.
        :raises MissingRemoteAddressError:
            The client is unconnected and ``addr`` was omitted.
        :raises TypeError: ``addr`` has an invalid shape or field type.
        :raises ValueError: ``addr`` has an invalid host, port, or IPv6 field value.
        """
        identity, destination = self._prepare_request(addr)
        proto = self._core.protocol_for(identity)
        return await self._send(ClientEventRules, identity, destination, proto.rules)

    def _prepare_request(
        self,
        addr: Address | None,
    ) -> tuple[AddressIdentity, Address]:
        """Validate lifecycle, loop affinity, and address rules for a request."""
        self._operation_loop()
        if self._state is not _State.STARTED or self._transport is None:
            raise TransportNotConnectedError

        return self._core.normalize_request_address(self._remote_addr, addr)

    def _create_protocol(self) -> A2SClientProtocol:
        """Create the A2S protocol for this client's dialect."""
        return A2SClientProtocol(dialect=self._dialect)

    # DatagramProtocol methods

    @override
    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        """Record the datagram transport for this connection.

        See :doc:`/reference/client-behaviour` for the starting-phase and loop rules.

        :raises TransportAlreadyConnectedError:
            Called outside the starting phase or when a transport is already
            recorded. Any recorded transport is left unchanged.

        .. versionchanged:: 1.0.0

            Enforced the starting-phase-only contract and loop affinity, and
            raised :exc:`TransportAlreadyConnectedError` on misuse.
        """
        if not self._callback_loop_is_current():
            return

        if self._state is not _State.STARTING or self._transport is not None:
            raise TransportAlreadyConnectedError

        self._transport = transport

    @override
    def connection_lost(self, exc: Exception | None) -> None:
        """Complete teardown when the datagram transport is lost.

        See :doc:`/explanation/about-client-lifecycles` for how pending requests fail
        during shutdown. For the exact callback contract, see
        :doc:`/reference/client-behaviour`.

        .. versionchanged:: 1.0.0

            Clears the transport, fails active and queued requests with the
            loss exception or :exc:`ConnectionError`, and enforces loop
            affinity.
        """
        if not self._callback_loop_is_current():
            return

        if self._state in (_State.UNSTARTED, _State.RETIRED):
            return

        self._transport = None
        self._loss_exc = exc
        error = exc if exc is not None else ConnectionError("Connection closed")
        assert self._scheduler is not None
        self._scheduler.fail_all(error)
        self._resolve_teardown()

    def _resolve_teardown(self) -> None:
        teardown = self._teardown_fut
        if teardown is not None and not teardown.done():  # pragma: no branch - resolves once
            teardown.set_result(None)

    @override
    def datagram_received(self, data: bytes, addr: Address) -> None:
        """Route a received datagram by canonical address identity.

        If an idle or unknown address behaves unexpectedly, see
        :doc:`/explanation/about-client-lifecycles`. For routing, filtering, and
        malformed-datagram rules, see :doc:`/reference/client-behaviour`.

        .. versionchanged:: 1.0.0

            Added loop/state filtering, canonical address routing, idle
            challenge updates, and shared malformed-datagram fanout to active
            same-address requests.
        """
        if not self._callback_loop_is_current():
            return
        if self._state is not _State.STARTED or self._transport is None:
            return

        identity = self._normalize_rx_address(addr)
        if identity is None:
            return

        assert self._scheduler is not None

        try:
            events = self._core.receive_datagram(identity, data)
        except PayloadError as exc:
            self._scheduler.fail_address(identity, exc)
            return

        self._scheduler.deliver(identity, events)

    def _normalize_rx_address(self, addr: Address) -> AddressIdentity | None:
        """Return the canonical identity for a received address, or ``None``."""
        try:
            identity, _ = normalize_address(addr)
        except (TypeError, ValueError):
            log.debug("Ignoring datagram with invalid address %r", addr)
            return None

        return identity

    async def _send(
        self,
        t: type[ClientEventT],
        identity: AddressIdentity,
        destination: Address,
        payload: Callable[[], ClientPacket],
    ) -> ClientEventT:
        """Send a request through the scheduler and return its target event.

        :raises ChallengeError: All three sends received only challenges.
        :raises PayloadError: A malformed datagram failed this request.
        :raises ConnectionError: The transport closed cleanly while pending.

        """
        scheduler = self._scheduler
        assert scheduler is not None

        def send() -> None:
            transport = self._transport
            if transport is None:  # pragma: no cover - loss sets fail_exc first
                raise TransportNotConnectedError

            transport.sendto(bytes(payload()), destination)

        return await scheduler.exchange(identity, t, send)


class AsyncA2SGoldsource(AsyncA2S):
    """An asynchronous client for A2S Goldsource queries.

    This has the same contract as :class:`AsyncA2S`, except that it uses
    Goldsource multipart framing and :meth:`~little_a2s.AsyncA2S.info` waits for
    and returns :class:`~little_a2s.ClientEventGoldsourceInfo`.

    .. versionchanged:: 1.0.0

        Uses Goldsource framing through the shared client implementation and
        follows the updated :class:`AsyncA2S` lifecycle and request behavior.

    """

    _dialect = Dialect.GOLDSOURCE
    _info_event_type = ClientEventGoldsourceInfo
