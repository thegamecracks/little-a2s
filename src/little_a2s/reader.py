"""A simple binary reader used to parse A2S data."""

import struct
from io import BytesIO
from typing import Protocol, runtime_checkable

from little_a2s.errors import (
    ExpectedNullByteError,
    InvalidReaderInputError,
    SeparatorRangeError,
    SeparatorTypeError,
    UnexpectedTrailingDataError,
)

__all__ = (
    "Readable",
    "Reader",
)


@runtime_checkable
class Readable(Protocol):
    """A readable binary stream accepted by :class:`Reader`.

    A conforming stream implements ``read(n: int = -1, /) -> bytes``. The method
    returns up to ``n`` requested bytes (or all remaining bytes when ``n`` is
    negative) and returns ``b""`` only at EOF. It may return short chunks
    before EOF.
    """

    def read(self, n: int = -1, /) -> bytes:
        """Read up to n bytes, or the entire stream if n is negative."""
        raise NotImplementedError


class Reader:
    """A sequential binary reader for parsing serialized A2S data.

    The reader accepts ``bytes``, ``bytearray``, ``memoryview``, or any object
    implementing :class:`Readable`. Other inputs raise
    :class:`~little_a2s.errors.InvalidReaderInputError` (a :class:`TypeError`).
    It consumes the supplied stream sequentially and owns its current position,
    not the stream's lifetime.

    .. versionchanged:: 1.0.0

        Added support for ``bytearray`` and ``memoryview`` inputs and raised
        ``InvalidReaderInputError`` for unsupported input types.

    """

    def __init__(self, data: bytes | Readable) -> None:
        """Initialize the reader from bytes or a readable binary stream.

        :raises InvalidReaderInputError: The input is not bytes-like or readable.

        """
        if isinstance(data, (bytes, bytearray, memoryview)):
            data = BytesIO(data)
        elif not isinstance(data, Readable):
            raise InvalidReaderInputError(type(data).__name__)

        self._file = data

    def read(self, n: int = -1, /) -> bytes:
        """Read exactly n bytes, or all remaining bytes if n is negative.

        For non-negative n, repeatedly reads until exactly n bytes are collected
        or the underlying stream returns ``b""`` at EOF. Short chunks before EOF
        are allowed. If EOF is reached before n bytes, raises :class:`EOFError`;
        all bytes collected before EOF have been consumed.

        .. versionchanged:: 1.0.0

            Short reads from the underlying stream are now collected across
            multiple read calls.

        :raises EOFError: Not enough bytes could be read.

        """
        if n < 0:
            return self._file.read(n)

        data = bytearray()
        remaining = n
        while remaining > 0:
            chunk = self._file.read(remaining)
            if not chunk:
                raise EOFError

            data.extend(chunk)
            remaining -= len(chunk)

        return bytes(data)

    def ensure_eof(self) -> None:
        """Reject any unread bytes remaining on the reader.

        Top-level parsers call this after consuming one complete payload. Nested
        record helpers leave the reader open for enclosing fields instead.

        .. versionadded:: 1.0.0

        :raises UnexpectedTrailingDataError: Unread bytes remain on the reader.

        """
        data = self.read()
        if data:
            raise UnexpectedTrailingDataError(data)

    def read_byte(self) -> int:
        """Read a single unsigned byte.

        :raises EOFError: Not enough bytes could be read.

        """
        return self.read(1)[0]

    def read_char(self) -> str:
        """Read a single byte decoded as strict ASCII.

        :raises EOFError: Not enough bytes could be read.
        :raises UnicodeDecodeError: The byte is not valid ASCII.

        """
        return self.read(1).decode("ascii")

    def read_null(self) -> int:
        """Read a single null byte and return 0.

        .. versionchanged:: 1.0.0

            A nonzero byte now raises ``ExpectedNullByteError``.

        :raises EOFError: Not enough bytes could be read.
        :raises ExpectedNullByteError: A non-null byte was read (a ValueError).

        """
        n = self.read_byte()
        if n != 0:
            raise ExpectedNullByteError(n)
        return n

    def read_short(self) -> int:
        """Read a signed 16-bit integer.

        :raises EOFError: Not enough bytes could be read.

        """
        return int.from_bytes(self.read(2), "little", signed=True)

    def read_ushort(self) -> int:
        """Read an unsigned 16-bit integer.

        :raises EOFError: Not enough bytes could be read.

        """
        return int.from_bytes(self.read(2), "little")

    def read_long(self) -> int:
        """Read a signed 32-bit integer.

        :raises EOFError: Not enough bytes could be read.

        """
        return int.from_bytes(self.read(4), "little", signed=True)

    def read_ulong(self) -> int:
        """Read an unsigned 32-bit integer.

        :raises EOFError: Not enough bytes could be read.

        """
        return int.from_bytes(self.read(4), "little")

    def read_float(self) -> float:
        """Read a 32-bit float.

        :raises EOFError: Not enough bytes could be read.

        """
        return struct.unpack("<f", self.read(4))[0]

    def read_uint64(self) -> int:
        """Read an unsigned 64-bit integer.

        :raises EOFError: Not enough bytes could be read.

        """
        return int.from_bytes(self.read(8), "little")

    def read_null_string(self) -> bytes:
        """Read a null-terminated byte string, consuming the terminator.

        :raises EOFError: Not enough bytes could be read.

        """
        return self.read_until(0)

    def read_null_utf8(self) -> str:
        """Read a null-terminated string decoded as UTF-8 with replacement.

        :raises EOFError: Not enough bytes could be read.

        """
        s = self.read_null_string()
        return s.decode(errors="replace")

    def read_until(self, sep: int) -> bytes:
        """Read until sep is found and return all bytes before sep.

        The separator is consumed. ``sep`` must be an integer in ``0..255``
        inclusive.

        .. versionchanged:: 1.0.0

            ``sep`` is now validated as an integer in the inclusive range
            ``0..255`` and invalid separators raise ``SeparatorTypeError`` or
            ``SeparatorRangeError``.

        :raises EOFError: Not enough bytes could be read before sep was found.
        :raises SeparatorTypeError: sep is not an integer (a TypeError).
        :raises SeparatorRangeError: sep is outside 0..255 (a ValueError).

        """
        if not isinstance(sep, int):
            raise SeparatorTypeError(type(sep).__name__)
        if not 0x00 <= sep <= 0xFF:
            raise SeparatorRangeError(sep)

        # TODO: is this hot loop slow?
        data = bytearray()
        while (char := self.read_byte()) != sep:
            data.append(char)

        return bytes(data)

    def read_varchar1(self) -> bytes:
        """Read a byte ``length`` and then return exactly ``length`` bytes.

        :raises EOFError: Not enough bytes could be read.

        """
        length = self.read_byte()
        return self.read(length)

    def read_varchar2(self) -> bytes:
        """Read a 2-byte ``length`` and then return exactly ``length`` bytes.

        :raises EOFError: Not enough bytes could be read.

        """
        length = self.read_ushort()
        return self.read(length)

    def read_varchar4(self) -> bytes:
        """Read a 4-byte ``length`` and then return exactly ``length`` bytes.

        :raises EOFError: Not enough bytes could be read.

        """
        length = self.read_ulong()
        return self.read(length)

    def read_varchar8(self) -> bytes:
        """Read an 8-byte ``length`` and then return exactly ``length`` bytes.

        :raises EOFError: Not enough bytes could be read.

        """
        length = self.read_uint64()
        return self.read(length)
