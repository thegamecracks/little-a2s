"""Types and helpers for the A2S clients."""

from collections.abc import Iterable, Iterator
from typing import TypeVar

from little_a2s.events import ClientEvent

__all__ = (
    "Address",
    "filter_type",
    "first",
    "last",
)

Address = tuple[str, int] | tuple[str, int, int, int] | tuple[int, bytes]
"""A UDP address accepted by the clients."""
AddressIdentity = tuple[str, int]
"""The canonical numeric host and port used to identify per-address state."""
T = TypeVar("T")
ClientEventT = TypeVar("ClientEventT", bound=ClientEvent)


def filter_type(
    t: type[T] | tuple[type[T], ...],
    it: Iterable[object],
    /,
) -> Iterator[T]:
    """Yield elements of an iterable that are instances of the given type.

    :param t: A type or tuple of types to match with :func:`isinstance`.
    :param it: The iterable to filter lazily.

    .. versionadded:: 0.2.0

    """
    for x in it:
        if isinstance(x, t):
            yield x


def first(t: type[T] | tuple[type[T], ...], it: Iterable[object], /) -> T | None:
    """Return the first element of the given type in an iterable.

    Returns ``None`` if no element matches. Stops at the first match.

    :param t: A type or tuple of types to match with :func:`isinstance`.
    :param it: The iterable to search lazily.

    .. versionadded:: 0.2.0

    """
    return next(filter_type(t, it), None)


def last(t: type[T] | tuple[type[T], ...], it: Iterable[object], /) -> T | None:
    """Return the last element of the given type in an iterable.

    Consumes the iterable and returns ``None`` if no element matches.

    :param t: A type or tuple of types to match with :func:`isinstance`.
    :param it: The iterable to search.

    .. versionadded:: 0.2.0

    """
    x = None
    for x in filter_type(t, it):  # noqa: B007
        pass
    return x
