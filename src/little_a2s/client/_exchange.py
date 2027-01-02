"""Transport-independent client address, protocol-state, and request policy."""

import logging
import socket
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from ipaddress import IPv6Address, ip_address
from typing import Generic

from little_a2s.client.types import Address, AddressIdentity, ClientEventT, first
from little_a2s.errors import (
    AddressFieldRangeError,
    AddressFieldTypeError,
    AddressHostFormatError,
    AddressHostTypeError,
    AddressLengthError,
    AddressPortRangeError,
    AddressPortTypeError,
    AddressResolutionError,
    AddressTupleTypeError,
    ChallengeError,
    MissingRemoteAddressError,
    NonIPv6TupleError,
    RemoteAddressDisallowedError,
)
from little_a2s.events import ClientEvent, ClientEventChallenge
from little_a2s.protocol import A2SClientProtocolLike

__all__ = (
    "ClientCore",
    "RequestExchange",
    "RequestFailed",
    "RequestSend",
    "RequestSucceeded",
    "RequestWait",
    "normalize_address",
    "resolve_endpoint",
)

log = logging.getLogger(__name__)


def _unpack_address(addr: object) -> tuple[object, object, tuple[object, object] | None]:
    if not isinstance(addr, tuple):
        raise AddressTupleTypeError(type(addr).__name__)
    if len(addr) == 2:
        host, port = addr
        return host, port, None
    if len(addr) == 4:
        host, port, flowinfo, scopeid = addr
        return host, port, (flowinfo, scopeid)
    raise AddressLengthError(len(addr))


def _validate_ipv6_extra(extra: tuple[object, object]) -> tuple[int, int]:
    flowinfo, scopeid = extra
    for name, value in (("flowinfo", flowinfo), ("scopeid", scopeid)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise AddressFieldTypeError(name, value)
        if not 0 <= value <= 0xFFFFFFFF:
            raise AddressFieldRangeError(name, value)
    assert isinstance(flowinfo, int)
    assert isinstance(scopeid, int)
    return flowinfo, scopeid


def normalize_address(addr: object) -> tuple[AddressIdentity, Address]:
    """Validate a numeric UDP address for canonical identity and sending.

    Accepts IPv4 ``(host, port)`` and IPv6 ``(host, port)`` or OS-style
    ``(host, port, flowinfo, scopeid)`` tuples. Hosts must be numeric IP
    addresses, not hostnames, and ports must be integers in ``0..65535``.

    The canonical identity is ``(str(ip), port)`` with IPv6 flow-info and
    scope-id excluded, so the same link-local host and port on different
    interfaces shares protocol state and response matching. The returned
    destination preserves IPv6 flow-info and scope-id for sending.

    :raises TypeError: The address has an invalid shape or field type
        (``AddressTupleTypeError``, ``AddressLengthError``,
        ``AddressHostTypeError``, ``AddressPortTypeError``, or
        ``NonIPv6TupleError``).
    :raises ValueError: The address has an invalid host or port value
        (``AddressHostFormatError``, ``AddressPortRangeError``, or
        ``AddressFieldRangeError``).

    """
    host, port, extra = _unpack_address(addr)
    if not isinstance(host, str):
        raise AddressHostTypeError
    if isinstance(port, bool) or not isinstance(port, int):
        raise AddressPortTypeError
    if not 0 <= port <= 65535:
        raise AddressPortRangeError(port)

    try:
        ip = ip_address(host)
    except ValueError as exc:
        raise AddressHostFormatError(host) from exc

    # Address identity excludes scope-id. The tradeoff is that the
    # same link-local host:port on different interfaces shares protocol state
    # and response matching, so those destinations cannot be distinguished.
    identity = (str(ip), port)
    if extra is None:
        return identity, identity
    if not isinstance(ip, IPv6Address):
        raise NonIPv6TupleError

    flowinfo, scopeid = _validate_ipv6_extra(extra)
    destination: Address = (identity[0], identity[1], flowinfo, scopeid)
    return identity, destination


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolvedEndpoint:
    """A resolved UDP endpoint ready to be connected.

    The destination preserves IPv6 flow-info and scope-id for connecting and
    sending. Address identity is derived separately with
    :func:`normalize_address` when protocol state is stored or matched.

    """

    family: socket.AddressFamily
    """The UDP address family of the endpoint."""
    sock_type: socket.SocketKind
    """The socket type of the endpoint."""
    protocol: int
    """The socket protocol of the endpoint."""
    destination: Address
    """The canonical destination address preserving IPv6 flow-info and scope-id."""

    def connect_socket(self, *, timeout: float | None = None) -> socket.socket:
        """Create a UDP socket connected to :attr:`destination`.

        The socket timeout is passed directly to :meth:`socket.socket.settimeout`
        before connecting. A timeout of ``0.0`` creates the nonblocking socket
        required by asyncio transports.

        """
        sock = socket.socket(self.family, self.sock_type, self.protocol)
        try:
            sock.settimeout(timeout)
            sock.connect(self.destination)
        except BaseException:
            sock.close()
            raise

        return sock


def resolve_endpoint(
    addresses: Sequence[tuple[socket.AddressFamily, socket.SocketKind, int, str, object]],
    *,
    prefer_ipv4: bool,
) -> ResolvedEndpoint:
    """Choose one UDP ``getaddrinfo`` result and resolve its destination.

    When ``prefer_ipv4`` is true, the first IPv4 result is chosen if any
    exists, otherwise the first result is used. Otherwise the first result is
    always used. The selected address is validated and canonicalized with
    :func:`normalize_address`, preserving IPv6 flow-info and scope-id in the
    returned destination.

    :raises AddressResolutionError: No address results were provided.
    :raises TypeError: The selected address has an invalid shape or field type.
    :raises ValueError: The selected address has an invalid host or port value.

    """
    if not addresses:
        raise AddressResolutionError

    if prefer_ipv4:
        family, sock_type, proto, _, addr = next(
            (entry for entry in addresses if entry[0] == socket.AF_INET),
            addresses[0],
        )
    else:
        family, sock_type, proto, _, addr = addresses[0]

    _, destination = normalize_address(addr)
    return ResolvedEndpoint(
        family=family,
        sock_type=sock_type,
        protocol=proto,
        destination=destination,
    )


class ClientCore:
    """Own per-client address rules and per-address protocol state.

    This shared core enforces connected/unconnected request address rules,
    maps canonical address identities to independent protocol instances, and
    feeds known-address datagrams to their protocols.

    """

    def __init__(
        self,
        protocol_factory: Callable[[], A2SClientProtocolLike],
        *,
        subject: str,
    ) -> None:
        """Initialize the core with a protocol factory and error subject."""
        self._protocol_factory = protocol_factory
        self._subject = subject
        self._protocols: dict[AddressIdentity, A2SClientProtocolLike] = {}

    def reset(self) -> None:
        """Discard all per-address protocol state and stored challenges."""
        self._protocols = {}

    def normalize_request_address(
        self,
        default_remote_addr: Address | None,
        addr: Address | None,
    ) -> tuple[AddressIdentity, Address]:
        """Resolve and validate a request address against the default remote.

        A connected client (one with a default remote address) forbids an
        explicit ``addr`` and uses the default; an unconnected client requires
        ``addr``. The chosen address is validated and canonicalized with
        :func:`normalize_address`.

        :raises RemoteAddressDisallowedError:
            A default remote address exists and ``addr`` was passed.
        :raises MissingRemoteAddressError:
            No default remote address exists and ``addr`` was omitted.
        :raises TypeError: The address has an invalid shape or field type.
        :raises ValueError: The address has an invalid host or port value.

        """
        if default_remote_addr is not None:
            if addr is not None:
                raise RemoteAddressDisallowedError(self._subject)

            raw_addr = default_remote_addr
        else:
            if addr is None:
                raise MissingRemoteAddressError(self._subject)

            raw_addr = addr

        return normalize_address(raw_addr)

    def protocol_for(self, identity: AddressIdentity) -> A2SClientProtocolLike:
        """Return the protocol for an address identity, creating it if needed.

        Each address identity gets its own protocol instance with independent
        challenge and multipart state.

        """
        proto = self._protocols.get(identity)
        if proto is None:
            proto = self._protocol_factory()
            self._protocols[identity] = proto

        return proto

    def receive_datagram(
        self,
        identity: AddressIdentity,
        data: bytes,
    ) -> list[ClientEvent]:
        """Feed a datagram from an address to its protocol and drain events.

        Unknown addresses are ignored and return an empty list. Protocol
        parsing is atomic, so a malformed datagram raises :exc:`PayloadError`
        without corrupting the address's state.

        :raises PayloadError: The datagram was malformed.

        """
        proto = self._protocols.get(identity)
        if proto is None:
            log.debug("Ignoring data from unknown address %s", identity)
            return []

        proto.receive_datagram(data)
        return proto.events_received()


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestSend:
    """Action requesting that the adapter send the current request packet."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestWait:
    """Action requesting that the adapter wait for more response events."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestSucceeded(Generic[ClientEventT]):
    """Outcome holding the target event received by the exchange."""

    event: ClientEventT


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestFailed:
    """Outcome holding the error that ended the exchange."""

    error: BaseException


class RequestExchange(Generic[ClientEventT]):
    """Transport-independent state of one request exchange.

    Drives a single request from its initial send through challenge retries to a
    target event or failure. The adapter performs each returned action and
    supplies parsed events back to the exchange.

    """

    max_attempts = 3
    """Maximum total sends, including the initial send and retries."""

    def __init__(self, target: type[ClientEventT]) -> None:
        """Initialize an exchange waiting for the given target event."""
        self._target = target
        self._sends = 0
        self._outcome: RequestSucceeded[ClientEventT] | RequestFailed | None = None

    def start(self) -> RequestSend:
        """Start the exchange and return the initial send action."""
        self._sends = 1
        return RequestSend()

    def receive(
        self,
        events: Iterable[ClientEvent],
    ) -> RequestSend | RequestWait | RequestSucceeded[ClientEventT] | RequestFailed:
        """Process a batch of parsed events and return the next action or outcome.

        A target event wins over a challenge event in the same batch. A
        challenge event requests another send until the retry budget is spent.

        """
        event_list = list(events)
        target = first(self._target, event_list)
        if target is not None:
            outcome = RequestSucceeded(event=target)
            self._outcome = outcome
            return outcome

        if any(isinstance(event, ClientEventChallenge) for event in event_list):
            if self._sends >= self.max_attempts:
                outcome = RequestFailed(error=ChallengeError())
                self._outcome = outcome
                return outcome

            self._sends += 1
            return RequestSend()

        return RequestWait()

    def fail(self, error: BaseException) -> RequestFailed | RequestSucceeded[ClientEventT]:
        """Complete the exchange with the given adapter-side error."""
        if self._outcome is None:
            self._outcome = RequestFailed(error=error)
        return self._outcome
