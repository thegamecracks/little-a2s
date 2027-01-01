"""Headers for A2S response packets."""

# https://developer.valvesoftware.com/wiki/Server_queries
from dataclasses import dataclass
from enum import IntEnum

from little_a2s._enums import EnumReprMixin

__all__ = (
    "Compression",
    "Header",
    "HeaderType",
    "MultiGoldsourceHeader",
    "MultiHeader",
    "SimpleHeader",
)


class HeaderType(EnumReprMixin, IntEnum):
    """Indicates whether an A2S response is split across packets."""

    SIMPLE = -1
    """Means the response isn't split."""
    MULTI = -2
    """Means the response is split."""


@dataclass(kw_only=True, slots=True, frozen=True)
class Compression:
    """The compression header for Source games. Mostly present in ~2006-era engines.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    size: int
    """Size of the whole response once it is decompressed."""
    checksum: int
    """Unsigned CRC32 checksum of the uncompressed response."""


@dataclass(kw_only=True, slots=True, frozen=True)
class Header:
    """An A2S response header.

    Keyword-only, slotted, and frozen. This is a marker base class.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """


@dataclass(kw_only=True, slots=True, frozen=True)
class SimpleHeader(Header):
    """A single-packet A2S response header.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """


@dataclass(kw_only=True, slots=True, frozen=True)
class MultiHeader(Header):
    """A multi-packet A2S response header for Source games.

    Keyword-only, slotted, and frozen. ``id`` retains the full raw response ID,
    including the compression bit; an uncompressed header has
    ``compressed=None``.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    id: int
    """Unique raw response ID assigned by the server per answer."""
    current: int
    """The zero-based number of the packet."""
    total: int
    """The total number of packets in the response."""
    size: int  # Some games omit this field!
    """The maximum size of packet before packet switching occurs, usually 1248 bytes."""
    compressed: Compression | None
    """An optional compression header. Mostly present in ~2006-era engines."""


@dataclass(kw_only=True, slots=True, frozen=True)
class MultiGoldsourceHeader(Header):
    """A multi-packet A2S response header for Goldsource games.

    Keyword-only, slotted, and frozen. ``current`` and ``total`` are the decoded
    high and low nibbles of the wire packet-number byte, not the packed byte.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    id: int
    """Unique raw response ID assigned by the server per answer."""
    current: int
    """The zero-based number of the packet."""
    total: int
    """The total number of packets in the response."""
