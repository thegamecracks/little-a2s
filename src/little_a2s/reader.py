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


@runtime_checkable
class Readable(Protocol):
    """A readable binary stream accepted by :class:`Reader`."""

    def read(self, n: int = -1, /) -> bytes:
        """Read up to n bytes, or the entire stream if n is negative."""
        raise NotImplementedError


class Reader:
    """A simple reader for parsing serialized data."""

    def __init__(self, data: bytes | Readable) -> None:
        """Initialize the reader from bytes or a readable binary stream."""
        if isinstance(data, (bytes, bytearray, memoryview)):
            data = BytesIO(data)
        elif not isinstance(data, Readable):
            raise InvalidReaderInputError(type(data).__name__)

        self._file = data

    def read(self, n: int = -1, /) -> bytes:
        """Read exactly n bytes, or the entire stream if n is negative.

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

    def read_byte(self) -> int:
        """Read a single unsigned byte.

        :raises EOFError: Not enough bytes could be read.

        """
        return self.read(1)[0]

    def read_char(self) -> str:
        """Read a single ASCII character.

        :raises EOFError: Not enough bytes could be read.

        """
        return self.read(1).decode("ascii")

    def read_null(self) -> int:
        """Read a null byte.

        :raises EOFError: Not enough bytes could be read.
        :raises ValueError: A non-null byte was read.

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
        """Read a null-terminated byte string.

        :raises EOFError: Not enough bytes could be read.

        """
        return self.read_until(0)

    def read_null_utf8(self) -> str:
        """Read a null-terminated, UTF-8 decoded string.

        :raises EOFError: Not enough bytes could be read.

        """
        s = self.read_null_string()
        return s.decode(errors="replace")

    def read_until(self, sep: int) -> bytes:
        """Read until the sep character is found and return all bytes before sep.

        :raises EOFError: Not enough bytes could be read.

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


def _ensure_eof(reader: Reader) -> None:
    """Reject any unread bytes remaining on a terminal parser's reader."""
    try:
        reader.read(1)
    except EOFError:
        return

    raise UnexpectedTrailingDataError
