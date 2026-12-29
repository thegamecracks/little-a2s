"""Synchronous A2S client implementations."""

import errno
import logging
import socket
from collections.abc import Callable
from types import TracebackType
from typing import ClassVar, Self, cast, overload

from little_a2s.client.constants import DEFAULT_TIMEOUT
from little_a2s.client.exchange import (
    ClientCore,
    RequestExchange,
    normalize_address,
    select_addrinfo,
)
from little_a2s.client.types import (
    Address,
    AddressIdentity,
    ClientEventT,
)
from little_a2s.errors import InvalidSocketTypeError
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

    The client uses UDP datagram sockets and is not thread-safe. It takes
    ownership of ``sock`` and closes it when its context manager exits;
    there is no separate public ``close()`` method.

    The constructor requires a socket whose type is
    :data:`socket.SOCK_DGRAM`, raising ``InvalidSocketTypeError`` (a
    :exc:`TypeError` subclass) otherwise. Whether the socket is connected is
    inferred with :meth:`socket.socket.getpeername`; success records the
    normalized peer as the default address, while an :exc:`OSError` with
    :data:`errno.ENOTCONN` means the socket is unconnected and any other error
    propagates. Connected sockets forbid an explicit ``addr`` argument, and
    unconnected sockets require one on every request.

    Unconnected request addresses must be numeric IP addresses rather than
    hostnames (use :meth:`from_addr` to resolve hostnames). IPv4
    ``(host, port)`` addresses and IPv6 ``(host, port)`` or OS-style
    ``(host, port, flowinfo, scopeid)`` addresses are accepted. Protocol state
    and response matching use the canonical numeric host and port as the
    address identity, ignoring IPv6 flow-info and scope-id. Invalid address
    forms raise a :exc:`TypeError` or :exc:`ValueError` subclass before
    sending: ``AddressTupleTypeError``, ``AddressLengthError``,
    ``AddressHostTypeError``, ``AddressPortTypeError``, and
    ``NonIPv6TupleError`` are type errors; ``AddressHostFormatError``,
    ``AddressPortRangeError``, and ``AddressFieldRangeError`` are value errors.

    Request methods block according to the socket timeout and process one
    datagram at a time. Datagrams from a source other than the request address
    are dropped before protocol lookup and never affect protocol state.
    Well-formed events from the request address that are neither the target
    event nor a challenge are ignored while waiting continues. Each address
    keeps its own protocol instance, latest challenge, and multipart state. On
    a challenge the client updates that stored challenge and resends; a
    request may send at most three times total (the initial send plus two
    retries), raising :exc:`ChallengeError` if all three sends are challenged.
    A socket timeout raises :exc:`TimeoutError`, socket send/receive failures
    propagate as :exc:`OSError`, and malformed datagrams from the request
    address raise :exc:`PayloadError` without corrupting protocol state.

    Entering the context manager acquires the socket and returns the client.
    Exiting closes the socket without suppressing exceptions from the context
    body. Sequential requests may be issued within one context; after exit the
    underlying socket operations fail and the client is not reusable with a
    new socket.

    :param sock:
        The UDP socket to send and receive queries from.
        The socket may already be connected with
        :meth:`~socket.socket.connect()`, in which case request methods omit
        the ``addr`` argument. Set a timeout with
        :meth:`~socket.socket.settimeout()` if desired, or use
        :meth:`from_addr()`, :meth:`from_ipv4()`, or :meth:`from_ipv6()` to
        construct the socket for you.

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
    _remote_addr: Address | None = None
    _dialect: ClassVar[Dialect] = Dialect.SOURCE
    _info_event_type: ClassVar[type[ClientEvent]] = ClientEventInfo

    def __init__(self, sock: socket.socket) -> None:
        """Initialize the client with the given UDP socket.

        The socket must be a :data:`socket.SOCK_DGRAM` socket, otherwise
        ``InvalidSocketTypeError`` is raised. A connected socket is detected
        with :meth:`socket.socket.getpeername` and its normalized peer address
        becomes the default remote address; an :exc:`OSError` with
        :data:`errno.ENOTCONN` leaves the socket unconnected, and any other
        error propagates.

        .. versionchanged:: 1.0.0

            Raises ``InvalidSocketTypeError`` and infers connected sockets with
            :meth:`socket.socket.getpeername`.

        """
        if sock.type != socket.SOCK_DGRAM:
            raise InvalidSocketTypeError

        self._sock = sock
        self._core = ClientCore(self._create_protocol, subject="Socket")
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

        The client is not reusable with a new socket after exiting.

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
    ) -> Self:
        """Resolve the given host and create a connected A2S query.

        ::

            with A2S.from_addr("127.0.0.1", 27015) as a2s:
                print(a2s.info())
                print(a2s.players())
                print(a2s.rules())

        The hostname is resolved for UDP and a socket is connected to the
        selected address. With ``prefer_ipv4=True`` the first IPv4 result is
        chosen when present, otherwise the first result; with ``False`` the
        first result is used. If resolution returns no addresses,
        ``AddressResolutionError`` (an :exc:`OSError` subclass) is raised.
        ``timeout`` defaults to ``3.0`` and is passed directly to
        :meth:`socket.socket.settimeout` without extra validation, so ``None``
        blocks, ``0`` is non-blocking, and invalid values raise according to
        Python socket semantics.

        :param host: The IPv4 address, IPv6 address, or domain name to query.
        :param port: The port to query.
        :param timeout: The timeout to set on the socket.
        :param prefer_ipv4:
            If True, prefer to resolve hostnames to IPv4 addresses.
            This may still connect the socket to an IPv6 address so if you
            need more control, consider using :func:`socket.getaddrinfo()`
            to manually create a socket and pass it to the constructor.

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
        family, sock_type, proto, _, destination = select_addrinfo(
            addresses,
            prefer_ipv4=prefer_ipv4,
        )
        sock = socket.socket(family, sock_type, proto)
        sock.settimeout(timeout)
        sock.connect(destination)

        return cls(sock)

    @classmethod
    def from_ipv4(cls, timeout: float | None = DEFAULT_TIMEOUT) -> Self:
        """Create an unconnected A2S query with a UDP IPv4 socket.

        This allows you to use the same socket with ``addr`` arguments::

            with A2S.from_ipv4() as a2s:
                info = a2s.info(("127.0.0.1", 2303))
                info = a2s.info(("127.0.0.1", 27015))

        ``timeout`` defaults to ``3.0`` and is passed directly to
        :meth:`socket.socket.settimeout` without extra validation. Request
        addresses for the unconnected socket must be numeric IPv4 addresses.

        :param timeout: The timeout to set on the socket.

        .. versionadded:: 0.4.0

        .. versionchanged:: 1.0.0

            Request addresses are validated and canonicalized.

        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.settimeout(timeout)
        return cls(sock)

    @classmethod
    def from_ipv6(cls, timeout: float | None = DEFAULT_TIMEOUT) -> Self:
        """Create an unconnected A2S query with a UDP IPv6 socket.

        This allows you to use the same socket with ``addr`` arguments::

            with A2S.from_ipv6() as a2s:
                info = a2s.info(("::1", 2303))
                info = a2s.info(("::1", 27015))

        ``timeout`` defaults to ``3.0`` and is passed directly to
        :meth:`socket.socket.settimeout` without extra validation. Request
        addresses for the unconnected socket must be numeric IPv6 addresses,
        in either two-element or OS-style four-element tuple form; identity
        uses canonical host plus port and ignores flow-info and scope-id.

        :param timeout: The timeout to set on the socket.

        .. versionadded:: 0.4.0

        .. versionchanged:: 1.0.0

            Request addresses are validated and canonicalized.

        """
        sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.settimeout(timeout)
        return cls(sock)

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

        The request is blocking and uses the socket timeout. A challenge
        response updates the address's stored challenge and retries, up to
        three sends total. Datagrams from other sources are ignored, and
        unrelated events from the request address do not end the wait. See
        :class:`A2S` for the full address, retry, and error contract.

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

        :raises ChallengeError: All three sends received only challenges.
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

        Shares the blocking request, address, challenge retry, filtering, and
        error behavior described for :meth:`info` and :class:`A2S`.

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

        :raises ChallengeError: All three sends received only challenges.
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

        Shares the blocking request, address, challenge retry, filtering, and
        error behavior described for :meth:`info` and :class:`A2S`.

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

        :raises ChallengeError: All three sends received only challenges.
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

    def _create_protocol(self) -> A2SClientProtocol:
        """Create the A2S protocol for this client's dialect."""
        return A2SClientProtocol(dialect=self._dialect)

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

        :raises ChallengeError: All three sends received only challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.
        :raises OSError: Sending or receiving on the socket failed.

        """
        exchange = RequestExchange(t)
        while True:
            exchange.begin_send()
            self._sock.sendto(bytes(payload()), destination)

            while True:
                target, challenge = exchange.classify(self._recv(identity))
                if target is not None:
                    return target
                if challenge:
                    break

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

    _dialect = Dialect.GOLDSOURCE
    _info_event_type = ClientEventGoldsourceInfo
