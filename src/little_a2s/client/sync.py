"""Synchronous A2S client implementations."""

import errno
import logging
import socket
from collections.abc import Callable
from types import TracebackType
from typing import ClassVar, Self, assert_never, cast, overload

from little_a2s.client._constants import DEFAULT_TIMEOUT
from little_a2s.client._exchange import (
    ClientCore,
    RequestExchange,
    RequestFailed,
    RequestSend,
    RequestSucceeded,
    RequestWait,
    normalize_address,
    resolve_endpoint,
)
from little_a2s.client.types import (
    Address,
    AddressIdentity,
    ClientEventT,
)
from little_a2s.errors import Error, InvalidSocketTypeError
from little_a2s.events import (
    ClientEvent,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
)
from little_a2s.packets import ClientPacket
from little_a2s.protocol import (
    A2SClientProtocol,
    A2SClientProtocolLike,
    A2SGoldsourceClientProtocol,
)

__all__ = (
    "A2S",
    "A2SGoldsource",
)

log = logging.getLogger(__name__)


class A2S:
    """A synchronous client for A2S queries.

    ::

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(1)
        sock.connect(("127.0.0.1", 27015))
        with A2S(sock) as a2s:
            print(a2s.info())
            print(a2s.players())
            print(a2s.rules())

    This follows the Source format. For the Goldsource equivalent,
    see :class:`A2SGoldsource`.

    For how socket ownership, addressing, and challenge retries fit together, see
    :doc:`/explanation/about-client-lifecycles`. For the exact contract, see
    :doc:`/reference/client-behaviour`.

    :param sock:
        The UDP socket to send and receive queries from.
        The socket may already be connected with
        :meth:`~socket.socket.connect()`, in which case request methods omit
        the ``addr`` argument. Set a timeout with
        :meth:`~socket.socket.settimeout()` if desired, or use
        :meth:`from_addr()`, :meth:`from_ipv4()`, or :meth:`from_ipv6()` to
        construct the socket for you.
    :param protocol_factory:
        A callable creating one protocol instance per address identity.
        Defaults to :attr:`default_protocol_factory`.

        .. versionadded:: 1.0.0

    .. versionadded:: 0.2.0

    .. versionchanged:: 0.5.0

        Removed the ``challenge=`` parameter.

    .. versionchanged:: 0.5.0

        Removed the ``events_received()`` method.

    .. versionchanged:: 0.6.0

        Passing a socket that is not of type :data:`socket.SOCK_DGRAM`
        will raise :exc:`TypeError` instead of :exc:`ValueError`.

    .. versionchanged:: 1.0.0

        Infers connected sockets with :meth:`socket.socket.getpeername`,
        validates and canonicalizes numeric request addresses, drops datagrams
        from other source addresses before protocol lookup, and raises
        specific exception subclasses that remain compatible with the previous
        standard types.
    """

    buffer_size = 32768  # probably overkill?
    default_protocol_factory: ClassVar[Callable[[], A2SClientProtocolLike]] = A2SClientProtocol
    _remote_addr: Address | None = None
    _info_event_type: ClassVar[type[ClientEvent]] = ClientEventInfo

    def __init__(
        self,
        sock: socket.socket,
        *,
        protocol_factory: Callable[[], A2SClientProtocolLike] | None = None,
    ) -> None:
        """Initialize the client with the given UDP socket.

        See :doc:`/reference/client-behaviour` for socket validation and connected
        socket detection.

        .. versionchanged:: 1.0.0

            Raises ``InvalidSocketTypeError`` and infers connected sockets with
            :meth:`socket.socket.getpeername`.
        """
        if sock.type != socket.SOCK_DGRAM:
            raise InvalidSocketTypeError

        self._sock = sock
        if protocol_factory is None:
            protocol_factory = self.default_protocol_factory
        self._core = ClientCore(protocol_factory, subject="Socket")
        try:
            peer = sock.getpeername()
        except OSError as exc:
            if exc.errno != errno.ENOTCONN:
                raise
            self._remote_addr = None
        else:
            _, self._remote_addr = normalize_address(peer)

    # Connection methods

    def __enter__(self) -> Self:
        """Acquire the underlying socket and return this client."""
        self._sock.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the underlying socket without suppressing exceptions.

        See :doc:`/explanation/about-client-lifecycles` for what happens to the
        client after the context exits.
        """
        return self._sock.__exit__(exc_type, exc_val, tb)

    # Constructor methods

    @classmethod
    def from_addr(
        cls,
        host: str,
        port: int,
        timeout: float | None = DEFAULT_TIMEOUT,
        *,
        prefer_ipv4: bool = True,
        protocol_factory: Callable[[], A2SClientProtocolLike] | None = None,
    ) -> Self:
        """Resolve the given host and create a connected A2S query.

        ::

            with A2S.from_addr("127.0.0.1", 27015) as a2s:
                print(a2s.info())
                print(a2s.players())
                print(a2s.rules())

        If you're choosing between hostname resolution and a prebuilt socket, see
        :doc:`/explanation/about-client-lifecycles`. For resolution ordering and
        timeout rules, see :doc:`/reference/client-behaviour`.

        :param host: The IPv4 address, IPv6 address, or domain name to query.
        :param port: The port to query.
        :param timeout: The timeout to set on the socket.
        :param prefer_ipv4:
            If True, prefer to resolve hostnames to IPv4 addresses.

            .. versionadded:: 0.2.1
        :raises AddressResolutionError: No address was returned for the host.

        .. versionchanged:: 1.0.0

            Canonicalizes the resolved address identity and raises
            ``AddressResolutionError`` when resolution returns no results.
        """
        addresses = socket.getaddrinfo(
            host,
            port,
            type=socket.SOCK_DGRAM,
            proto=socket.IPPROTO_UDP,
        )
        endpoint = resolve_endpoint(addresses, prefer_ipv4=prefer_ipv4)
        sock = endpoint.connect_socket(timeout=timeout)

        return cls(sock, protocol_factory=protocol_factory)

    @classmethod
    def from_ipv4(
        cls,
        timeout: float | None = DEFAULT_TIMEOUT,
        *,
        protocol_factory: Callable[[], A2SClientProtocolLike] | None = None,
    ) -> Self:
        """Create an unconnected A2S query with a UDP IPv4 socket.

        This allows you to use the same socket with ``addr`` arguments::

            with A2S.from_ipv4() as a2s:
                info = a2s.info(("127.0.0.1", 2303))
                info = a2s.info(("127.0.0.1", 27015))

        See :doc:`/reference/client-behaviour` for the timeout and address rules.

        :param timeout: The timeout to set on the socket.

        .. versionadded:: 0.4.0

        .. versionchanged:: 1.0.0

            Request addresses are validated and canonicalized.
        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.settimeout(timeout)
        return cls(sock, protocol_factory=protocol_factory)

    @classmethod
    def from_ipv6(
        cls,
        timeout: float | None = DEFAULT_TIMEOUT,
        *,
        protocol_factory: Callable[[], A2SClientProtocolLike] | None = None,
    ) -> Self:
        """Create an unconnected A2S query with a UDP IPv6 socket.

        This allows you to use the same socket with ``addr`` arguments::

            with A2S.from_ipv6() as a2s:
                info = a2s.info(("::1", 2303))
                info = a2s.info(("::1", 27015))

        See :doc:`/reference/client-behaviour` for the timeout and address rules.

        :param timeout: The timeout to set on the socket.

        .. versionadded:: 0.4.0

        .. versionchanged:: 1.0.0

            Request addresses are validated and canonicalized.
        """
        sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.settimeout(timeout)
        return cls(sock, protocol_factory=protocol_factory)

    # Request methods

    @overload
    def info(
        self: "A2SGoldsource",
        addr: Address | None = None,
    ) -> ClientEventGoldsourceInfo: ...

    @overload
    def info(self, addr: Address | None = None) -> ClientEventInfo: ...

    def info(
        self,
        addr: Address | None = None,
    ) -> ClientEventInfo | ClientEventGoldsourceInfo:
        """Send an A2S_INFO request and wait for a response.

        If you're troubleshooting a timeout, stuck retry, or unexpected response,
        see :doc:`/explanation/about-client-lifecycles`. For the blocking, filtering,
        and retry contract, see :doc:`/reference/client-behaviour`.

        .. versionchanged:: 0.5.0

            addr can now be a positional argument.

        .. versionchanged:: 1.0.0

            Validates and canonicalizes ``addr``, drops datagrams from other
            sources, and raises specific exception subclasses.

        :param addr:
            The address to send the request to.
            Does not apply if the socket is already connected to an address,
            such as from :meth:`from_addr()`.

            .. versionadded:: 0.4.0

        :raises ChallengeError: All three sends were challenged.
        :raises PayloadError: A datagram from the request address was malformed.
        :raises TimeoutError: The socket timed out.
        :raises OSError: Sending or receiving on the socket failed.
        :raises RemoteAddressDisallowedError:
            The socket is connected and ``addr`` was passed.
        :raises MissingRemoteAddressError:
            The socket is unconnected and ``addr`` was omitted.
        :raises TypeError: ``addr`` has an invalid shape or field type.
        :raises ValueError: ``addr`` has an invalid host, port, or IPv6 field value.
        """
        identity, destination = self._get_addr(addr)
        proto = self._core.protocol_for(identity)
        return cast(
            ClientEventInfo | ClientEventGoldsourceInfo,
            self._send(self._info_event_type, destination, identity, proto.info),
        )

    def players(self, addr: Address | None = None) -> ClientEventPlayers:
        """Send an A2S_PLAYER request and wait for a response.

        Shares the behavior described for :meth:`info`.

        .. versionchanged:: 0.5.0

            addr can now be a positional argument.

        .. versionchanged:: 1.0.0

            Validates and canonicalizes ``addr``, drops datagrams from other
            sources, and raises specific exception subclasses.

        :param addr:
            The address to send the request to.
            Does not apply if the socket is already connected to an address,
            such as from :meth:`from_addr()`.

            .. versionadded:: 0.4.0

        :raises ChallengeError: All three sends were challenged.
        :raises PayloadError: A datagram from the request address was malformed.
        :raises TimeoutError: The socket timed out.
        :raises OSError: Sending or receiving on the socket failed.
        :raises RemoteAddressDisallowedError:
            The socket is connected and ``addr`` was passed.
        :raises MissingRemoteAddressError:
            The socket is unconnected and ``addr`` was omitted.
        :raises TypeError: ``addr`` has an invalid shape or field type.
        :raises ValueError: ``addr`` has an invalid host, port, or IPv6 field value.
        """
        identity, destination = self._get_addr(addr)
        proto = self._core.protocol_for(identity)
        return self._send(ClientEventPlayers, destination, identity, proto.players)

    def rules(self, addr: Address | None = None) -> ClientEventRules:
        """Send an A2S_RULES request and wait for a response.

        Shares the behavior described for :meth:`info`.

        .. versionchanged:: 0.5.0

            addr can now be a positional argument.

        .. versionchanged:: 1.0.0

            Validates and canonicalizes ``addr``, drops datagrams from other
            sources, and raises specific exception subclasses.

        :param addr:
            The address to send the request to.
            Does not apply if the socket is already connected to an address,
            such as from :meth:`from_addr()`.

            .. versionadded:: 0.4.0

        :raises ChallengeError: All three sends were challenged.
        :raises PayloadError: A datagram from the request address was malformed.
        :raises TimeoutError: The socket timed out.
        :raises OSError: Sending or receiving on the socket failed.
        :raises RemoteAddressDisallowedError:
            The socket is connected and ``addr`` was passed.
        :raises MissingRemoteAddressError:
            The socket is unconnected and ``addr`` was omitted.
        :raises TypeError: ``addr`` has an invalid shape or field type.
        :raises ValueError: ``addr`` has an invalid host, port, or IPv6 field value.
        """
        identity, destination = self._get_addr(addr)
        proto = self._core.protocol_for(identity)
        return self._send(ClientEventRules, destination, identity, proto.rules)

    def _get_addr(self, addr: Address | None) -> tuple[AddressIdentity, Address]:
        return self._core.normalize_request_address(self._remote_addr, addr)

    def _send(
        self,
        t: type[ClientEventT],
        destination: Address,
        identity: AddressIdentity,
        payload: Callable[[], ClientPacket],
    ) -> ClientEventT:
        """Send a request and wait for the server to respond with the given event type.

        Uses the given request function to generate an outbound packet.
        The packet is sent at most three times total: once initially and again
        whenever a challenge event is received. Each resend uses the latest
        challenge stored by the protocol. Unrelated events from the destination
        are ignored while waiting.

        :raises ChallengeError: All three sends were challenged.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.
        :raises OSError: Sending or receiving on the socket failed.

        """
        exchange = RequestExchange(t)
        action = exchange.start()
        while True:
            if isinstance(action, RequestSend):
                try:
                    self._sock.sendto(bytes(payload()), destination)
                except (Error, OSError) as exc:
                    action = exchange.fail(exc)
                else:
                    action = RequestWait()
            elif isinstance(action, RequestWait):
                try:
                    events = self._recv(identity)
                except (Error, OSError) as exc:
                    action = exchange.fail(exc)
                else:
                    action = exchange.receive(events)
            elif isinstance(action, RequestSucceeded):
                return action.event
            elif isinstance(action, RequestFailed):
                raise action.error
            else:
                assert_never(action)

    def _recv(self, identity: AddressIdentity) -> list[ClientEvent]:
        """Read one matching datagram and pass it to the protocol.

        Blocks until a datagram arrives from ``identity``. Datagrams whose
        canonical source address does not match the requested identity are
        dropped before protocol lookup, so they never update another address's
        state or raise for this request. Well-formed non-challenge events
        unrelated to the request are returned and later ignored by the
        exchange.

        :param identity: The canonical address identity to wait for.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.
        :raises OSError: Receiving on the socket failed.

        """
        # NOTE: not thread-safe!
        while True:
            data, recv_addr = self._sock.recvfrom(self.buffer_size)
            source_identity, _ = normalize_address(recv_addr)
            if source_identity == identity:
                return self._core.receive_datagram(identity, data)

            log.debug("Ignoring data from unexpected address %s", recv_addr)


class A2SGoldsource(A2S):
    """A synchronous client for A2S Goldsource queries.

    This has the same contract as :class:`A2S`, except that it uses
    Goldsource multipart framing and :meth:`info()` waits for and returns
    :class:`~little_a2s.ClientEventGoldsourceInfo`.

    .. versionchanged:: 1.0.0

        Uses Goldsource framing through the shared client implementation and
        follows the updated :class:`A2S` address, retry, and exception
        behavior.

    """

    default_protocol_factory = A2SGoldsourceClientProtocol
    _info_event_type = ClientEventGoldsourceInfo
