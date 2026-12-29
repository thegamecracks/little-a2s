"""Synchronous A2S client implementations."""

import errno
import logging
import socket
from collections.abc import Callable
from types import TracebackType
from typing import TYPE_CHECKING, Self

from little_a2s.client.constants import DEFAULT_TIMEOUT
from little_a2s.client.types import (
    Address,
    AddressIdentity,
    ClientEventT,
    filter_type,
    first,
    normalize_address,
)
from little_a2s.errors import ChallengeError
from little_a2s.events import (
    ClientEvent,
    ClientEventChallenge,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
)
from little_a2s.packets import ClientPacket
from little_a2s.protocol import A2SClientProtocol, A2SGoldsourceClientProtocol

log = logging.getLogger(__name__)

if not TYPE_CHECKING:

    def override(func: Callable[..., object]) -> Callable[..., object]:
        """No-op decorator used when type checking is disabled."""
        return func


if TYPE_CHECKING:
    from typing_extensions import override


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

    This class supports the context manager protocol which automatically
    closes the socket upon exit.

    This class is not thread-safe.

    :param sock:
        The UDP socket to send and receive queries from.
        The socket can be connected to a remote address beforehand
        with :meth:`~socket.socket.connect()`, if you want to skip
        ``addr`` arguments in send methods. You may also want to
        set a timeout with :meth:`~socket.socket.settimeout()`.
        Alternatively, use :meth:`from_addr()`, :meth:`from_ipv4()`,
        or :meth:`from_ipv6()` to construct the socket for you.

    .. versionadded:: 0.2.0

    .. versionchanged:: 0.5.0

        Removed the ``challenge=`` parameter.

    .. versionchanged:: 0.5.0

        Removed the ``events_received()`` method.

    .. versionchanged:: 0.6.0

        Passing a socket that is not of type :data:`socket.SOCK_DGRAM`
        will raise :exc:`TypeError` instead of :exc:`ValueError`.

    """

    buffer_size = 32768  # probably overkill?
    _remote_addr: Address | None = None
    _protocols: dict[AddressIdentity, A2SClientProtocol]

    def __init__(self, sock: socket.socket) -> None:
        """Initialize the client with the given UDP socket."""
        if sock.type != socket.SOCK_DGRAM:
            raise TypeError("Socket type must be SOCK_DGRAM")

        self._sock = sock
        self._protocols = {}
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
        self._sock.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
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
        """Resolve the given host and create an A2S query.

        ::

            with A2S.from_addr("127.0.0.1", 27015) as a2s:
                print(a2s.info())
                print(a2s.players())
                print(a2s.rules())

        :param host: The IPv4 address, IPv6 address, or domain name to query.
        :param port: The port to query.
        :param timeout: The timeout to set on the socket.
        :param prefer_ipv4:
            If True, prefer to resolve hostnames to IPv4 addresses.
            This may still connect the socket to an IPv6 address so if you
            need more control, consider using :func:`socket.getaddrinfo()`
            to manually create a socket and pass it to the constructor.

            .. versionadded:: 0.2.1
        :raises OSError: The address could not be resolved.

        """
        addresses = socket.getaddrinfo(
            host,
            port,
            type=socket.SOCK_DGRAM,
            proto=socket.IPPROTO_UDP,
        )
        if not addresses:
            raise OSError("Address could not be resolved")

        if prefer_ipv4:
            addr = next((a for a in addresses if a[0] == socket.AF_INET), addresses[0])
        else:
            addr = addresses[0]

        family, sock_type, proto, _, addr = addr
        sock = socket.socket(family, sock_type, proto)
        sock.settimeout(timeout)
        sock.connect(addr)

        return cls(sock)

    @classmethod
    def from_ipv4(cls, timeout: float | None = DEFAULT_TIMEOUT) -> Self:
        """Create an A2S query with a UDP IPv4 socket not connected to any address.

        This allows you to use the same socket with ``addr`` arguments::

            with A2S.from_ipv4() as a2s:
                info = a2s.info(("127.0.0.1", 2303))
                info = a2s.info(("127.0.0.1", 27015))

        :param timeout: The timeout to set on the socket.

        .. versionadded:: 0.4.0

        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.settimeout(timeout)
        return cls(sock)

    @classmethod
    def from_ipv6(cls, timeout: float | None = DEFAULT_TIMEOUT) -> Self:
        """Create an A2S query with a UDP IPv6 socket not connected to any address.

        This allows you to use the same socket with ``addr`` arguments::

            with A2S.from_ipv6() as a2s:
                info = a2s.info(("::1", 2303))
                info = a2s.info(("::1", 27015))

        :param timeout: The timeout to set on the socket.

        .. versionadded:: 0.4.0

        """
        sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.settimeout(timeout)
        return cls(sock)

    # Request methods

    def info(self, addr: Address | None = None) -> ClientEventInfo:
        """Send an A2S_INFO request and wait for a response.

        .. versionchanged:: 0.5.0

            addr can now be a positional argument.

        :param addr:
            The address to send the request to.
            Does not apply if socket is already connected to an address,
            such as from :meth:`from_addr()`.

            .. versionadded:: 0.4.0

        :raises ChallengeError: The server sent too many challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.
        :raises TypeError: The addr argument was required or forbidden.

        """
        identity, destination = self._get_addr(addr)
        proto = self._get_protocol(identity)
        return self._send(ClientEventInfo, destination, identity, proto.info)

    def players(self, addr: Address | None = None) -> ClientEventPlayers:
        """Send an A2S_PLAYER request and wait for a response.

        .. versionchanged:: 0.5.0

            addr can now be a positional argument.

        :param addr:
            The address to send the request to.
            Does not apply if socket is already connected to an address,
            such as from :meth:`from_addr()`.

            .. versionadded:: 0.4.0

        :raises ChallengeError: The server sent too many challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.
        :raises TypeError: The addr argument was required or forbidden.

        """
        identity, destination = self._get_addr(addr)
        proto = self._get_protocol(identity)
        return self._send(ClientEventPlayers, destination, identity, proto.players)

    def rules(self, addr: Address | None = None) -> ClientEventRules:
        """Send an A2S_RULES request and wait for a response.

        .. versionchanged:: 0.5.0

            addr can now be a positional argument.

        :param addr:
            The address to send the request to.
            Does not apply if socket is already connected to an address,
            such as from :meth:`from_addr()`.

            .. versionadded:: 0.4.0

        :raises ChallengeError: The server sent too many challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.
        :raises TypeError: The addr argument was required or forbidden.

        """
        identity, destination = self._get_addr(addr)
        proto = self._get_protocol(identity)
        return self._send(ClientEventRules, destination, identity, proto.rules)

    def _get_addr(self, addr: Address | None) -> tuple[AddressIdentity, Address]:
        if self._remote_addr is not None:
            if addr is not None:
                raise TypeError("Socket has remote address, addr= is disallowed")
            return normalize_address(self._remote_addr)
        if addr is None:
            raise TypeError("Socket has no remote address, addr= is required")
        return normalize_address(addr)

    def _get_protocol(self, identity: AddressIdentity) -> A2SClientProtocol:
        """Get the A2S protocol for the given address identity.

        Creates a new protocol if one doesn't already exist.

        :param identity: The canonical address identity to bind to.

        """
        # NOTE: not thread-safe!
        proto = self._protocols.get(identity)
        if proto is not None:
            return proto

        proto = self._create_protocol()
        self._protocols[identity] = proto
        return proto

    def _create_protocol(self) -> A2SClientProtocol:
        """Create the A2S protocol to manage state.

        This method can be overridden by subclasses.

        """
        return A2SClientProtocol()

    def _send(
        self,
        t: type[ClientEventT],
        destination: Address,
        identity: AddressIdentity,
        payload: Callable[[], ClientPacket],
    ) -> ClientEventT:
        """Send a request and wait for the server to respond with the given event type.

        Uses the given request function to generate an outbound packet.
        This automatically handles challenge responses, re-sending the request
        and waiting again.

        :raises ChallengeError: The server sent too many challenges.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError:
            The socket timed out, or the server did not respond with the event.

        """
        types = (t, ClientEventChallenge)

        for _ in range(3):
            self._sock.sendto(bytes(payload()), destination)
            events = list(filter_type(types, self._recv(identity)))
            if not events:
                # TODO: not really a timeout, should be a custom exception
                raise TimeoutError(f"Server failed to respond with {t.__name__}")
            if (found := first(t, events)) is not None:
                return found

        raise ChallengeError("Server responded with too many challenges")

    def _recv(self, identity: AddressIdentity) -> list[ClientEvent]:
        """Read one datagram from the socket and pass it to the protocol.

        This may call :meth:`~socket.socket.recvfrom()` multiple times
        until a datagram from the given address is received.

        :param identity: The canonical address identity to wait for.
        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.

        """
        # NOTE: not thread-safe!
        data, recv_addr = self._sock.recvfrom(self.buffer_size)
        source_identity, _ = normalize_address(recv_addr)
        events = self._receive_datagram(data, source_identity)

        while not events or identity != source_identity:
            data, recv_addr = self._sock.recvfrom(self.buffer_size)
            source_identity, _ = normalize_address(recv_addr)
            events = self._receive_datagram(data, source_identity)

        return events

    def _receive_datagram(self, data: bytes, identity: AddressIdentity) -> list[ClientEvent]:
        """Pass the datagram to the protocol and return any generated events.

        :raises PayloadError: The server sent a malformed packet.
        :raises TimeoutError: The socket timed out.

        """
        proto = self._protocols.get(identity)
        if proto is None:
            log.debug("Ignoring data from unexpected address %s", identity)
            return []

        proto.receive_datagram(data)

        return proto.events_received()


class A2SGoldsource(A2S):
    """A synchronous client for A2S Goldsource queries."""

    @override
    def info(self, addr: Address | None = None) -> ClientEventGoldsourceInfo:  # ty: ignore[incompatible-method-override]
        identity, destination = self._get_addr(addr)
        proto = self._get_protocol(identity)
        return self._send(ClientEventGoldsourceInfo, destination, identity, proto.info)

    def _create_protocol(self) -> A2SGoldsourceClientProtocol:
        return A2SGoldsourceClientProtocol()
