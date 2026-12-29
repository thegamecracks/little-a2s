"""Types and helpers for the A2S clients."""

from collections.abc import Iterable, Iterator
from ipaddress import IPv6Address, ip_address
from typing import TypeVar

from little_a2s.errors import (
    AddressFieldRangeError,
    AddressFieldTypeError,
    AddressHostFormatError,
    AddressHostTypeError,
    AddressLengthError,
    AddressPortRangeError,
    AddressPortTypeError,
    AddressTupleTypeError,
    NonIPv6TupleError,
)
from little_a2s.events import ClientEvent

Address = tuple[str, int] | tuple[str, int, int, int] | tuple[int, bytes]
AddressIdentity = tuple[str, int]
T = TypeVar("T")
ClientEventT = TypeVar("ClientEventT", bound=ClientEvent)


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


def filter_type(
    t: type[T] | tuple[type[T], ...],
    it: Iterable[object],
    /,
) -> Iterator[T]:
    """Filter through an iterable for elements of the given type.

    .. versionadded:: 0.2.0

    """
    for x in it:
        if isinstance(x, t):
            yield x


def first(t: type[T] | tuple[type[T], ...], it: Iterable[object], /) -> T | None:
    """Return the first element of the given type in an iterable.

    .. versionadded:: 0.2.0

    """
    return next(filter_type(t, it), None)


def last(t: type[T] | tuple[type[T], ...], it: Iterable[object], /) -> T | None:
    """Return the last element of the given type in an iterable.

    .. versionadded:: 0.2.0

    """
    x = None
    for x in filter_type(t, it):  # noqa: B007
        pass
    return x
