"""Transport-independent client request policy."""

import logging
import socket
from collections.abc import Callable, Iterable, Sequence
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
from little_a2s.protocol import A2SClientProtocol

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

    Returns the canonical ``(host, port)`` identity and the normalized
    destination address, preserving IPv6 flow-info and scope-id for sending.

    :raises TypeError: The address has an invalid shape or field type.
    :raises ValueError: The address has an invalid host or port value.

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

    # CLIENT-007 excludes scope-id from identity. The tradeoff is that the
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


def select_addrinfo(
    addresses: Sequence[tuple[socket.AddressFamily, socket.SocketKind, int, str, object]],
    *,
    prefer_ipv4: bool,
) -> tuple[socket.AddressFamily, socket.SocketKind, int, AddressIdentity, Address]:
    """Choose one UDP getaddrinfo result and canonicalize its address."""
    if not addresses:
        raise AddressResolutionError

    if prefer_ipv4:
        family, sock_type, proto, _, addr = next(
            (entry for entry in addresses if entry[0] == socket.AF_INET),
            addresses[0],
        )
    else:
        family, sock_type, proto, _, addr = addresses[0]

    identity, destination = normalize_address(addr)
    return family, sock_type, proto, identity, destination


class ClientCore:
    """Own per-client address rules and per-address protocol state."""

    def __init__(
        self,
        protocol_factory: Callable[[], A2SClientProtocol],
        *,
        subject: str,
    ) -> None:
        """Initialize the core with a protocol factory and error subject."""
        self._protocol_factory = protocol_factory
        self._subject = subject
        self._protocols: dict[AddressIdentity, A2SClientProtocol] = {}

    def reset(self) -> None:
        """Discard all per-address protocol state."""
        self._protocols = {}

    def normalize_request_address(
        self,
        default_remote_addr: Address | None,
        addr: Address | None,
    ) -> tuple[AddressIdentity, Address]:
        """Resolve the request address against the default remote address."""
        if default_remote_addr is not None:
            if addr is not None:
                raise RemoteAddressDisallowedError(self._subject)

            raw_addr = default_remote_addr
        else:
            if addr is None:
                raise MissingRemoteAddressError(self._subject)

            raw_addr = addr

        return normalize_address(raw_addr)

    def protocol_for(self, identity: AddressIdentity) -> A2SClientProtocol:
        """Return the protocol for an address identity, creating it if needed."""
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
        """Feed a datagram from a known address to its protocol and drain events."""
        proto = self._protocols.get(identity)
        if proto is None:
            log.debug("Ignoring data from unknown address %s", identity)
            return []

        proto.receive_datagram(data)
        return proto.events_received()


class RequestExchange(Generic[ClientEventT]):
    """Transport-independent state of one request exchange."""

    max_attempts = 3

    def __init__(self, target: type[ClientEventT]) -> None:
        """Initialize an exchange waiting for the given target event."""
        self._target = target
        self._sends = 0

    def begin_send(self) -> None:
        """Count one outbound send, raising after the retry budget."""
        if self._sends >= self.max_attempts:
            raise ChallengeError
        self._sends += 1

    def classify(
        self,
        events: Iterable[ClientEvent],
    ) -> tuple[ClientEventT | None, bool]:
        """Return the target event and whether a challenge was received."""
        event_list = list(events)
        target = first(self._target, event_list)
        challenge = any(isinstance(event, ClientEventChallenge) for event in event_list)
        return target, challenge
