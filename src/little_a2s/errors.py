"""Exceptions raised by little-a2s.

All library-defined exceptions inherit from :class:`Error`, which subclasses
:class:`Exception`. Concrete exceptions also inherit from the standard
exception they refine, so handlers for :class:`ValueError`, :class:`TypeError`,
:class:`RuntimeError`, or :class:`OSError` remain compatible.

The public exception hierarchy is:

* :class:`Error`

  * :class:`PayloadError` (also a :class:`ValueError`)

    * :class:`NonPositiveResponseTotalError`
    * :class:`ResponseIDMismatchError`
    * :class:`ResponseTotalMismatchError`
    * :class:`ResponsePartIndexRangeError`
    * :class:`DuplicateResponsePartError`
    * :class:`CompressionMismatchError`
    * :class:`PayloadIndicesOutOfRangeError`
    * :class:`DecompressionError`
    * :class:`PayloadSizeMismatchError`
    * :class:`PayloadChecksumMismatchError`
    * :class:`IncompletePayloadError`
    * :class:`MalformedPayloadError`
    * :class:`PacketSizeMismatchError`
    * :class:`UnknownPayloadHeaderError`

  * :class:`ChallengeError`
  * :class:`UnknownExtraDataFlagError` (also a :class:`ValueError`)
  * :class:`UnknownModPresenceError` (also a :class:`ValueError`)
  * :class:`UnknownEnumValueError` (also a :class:`ValueError`)
  * :class:`InvalidReaderInputError` (also a :class:`TypeError`)
  * :class:`ExpectedNullByteError` (also a :class:`ValueError`)
  * :class:`SeparatorTypeError` (also a :class:`TypeError`)
  * :class:`SeparatorRangeError` (also a :class:`ValueError`)
  * :class:`UnexpectedTrailingDataError` (also a :class:`ValueError`)
  * :class:`UnsupportedArma3VersionError` (also a :class:`ValueError`)
  * :class:`ChunkTotalMismatchError` (also a :class:`ValueError`)
  * :class:`DuplicateChunkError` (also a :class:`ValueError`)
  * :class:`NoArma3ChunksError` (also a :class:`ValueError`)
  * :class:`MissingArma3ChunksError` (also a :class:`ValueError`)
  * :class:`IncompleteEscapeSequenceError` (also a :class:`ValueError`)
  * :class:`UnknownEscapeSequenceError` (also a :class:`ValueError`)
  * :class:`DifficultyRangeError` (also a :class:`ValueError`)
  * :class:`SteamIDLengthError` (also a :class:`ValueError`)
  * :class:`AddressTupleTypeError` (also a :class:`TypeError`)
  * :class:`AddressLengthError` (also a :class:`TypeError`)
  * :class:`AddressFieldTypeError` (also a :class:`TypeError`)
  * :class:`AddressFieldRangeError` (also a :class:`ValueError`)
  * :class:`AddressHostTypeError` (also a :class:`TypeError`)
  * :class:`AddressPortTypeError` (also a :class:`TypeError`)
  * :class:`AddressPortRangeError` (also a :class:`ValueError`)
  * :class:`AddressHostFormatError` (also a :class:`ValueError`)
  * :class:`NonIPv6TupleError` (also a :class:`TypeError`)
  * :class:`InvalidSocketTypeError` (also a :class:`TypeError`)
  * :class:`AddressResolutionError` (also an :class:`OSError`)
  * :class:`RemoteAddressDisallowedError` (also a :class:`TypeError`)
  * :class:`MissingRemoteAddressError` (also a :class:`TypeError`)
  * :class:`EventLoopMismatchError` (also a :class:`RuntimeError`)
  * :class:`ClientAlreadyStartedError` (also a :class:`RuntimeError`)
  * :class:`ConnectorDidNotConnectError` (also a :class:`RuntimeError`)
  * :class:`TransportNotConnectedError` (also a :class:`RuntimeError`)
  * :class:`TransportAlreadyConnectedError` (also a :class:`RuntimeError`)

Concrete exceptions set their message as both ``str(exc)`` and the sole item
in ``exc.args``. Contextual values are exposed as public attributes, and
:meth:`Error.__reduce__` preserves both the message and public attributes when
an exception is pickled.

"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from typing import Self

_EMPTY_TRAILING_DATA = "Trailing data must not be empty"


def _format_byte(value: int) -> str:
    return f"{value} (0x{value:02X})"


def _format_expected_members(enum_cls: type[Enum]) -> str:
    names = [f"{member.name} ({member.value})" for member in enum_cls]
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} or {names[1]}"
    return f"{', '.join(names[:-1])}, or {names[-1]}"


class Error(Exception):
    """The base class for A2S exceptions.

    All library-defined exceptions inherit from this class. Concrete
    exceptions expose their message as ``str(exc)``, with the same value as the
    sole item in :attr:`BaseException.args`, and expose contextual values as
    public attributes.

    .. versionadded:: 0.6.0

    .. versionchanged:: 1.0.0

        Added the concrete exception hierarchy and pickle support through
        :meth:`__reduce__`.

    """

    def __reduce__(self) -> str | tuple[object, ...]:
        """Rebuild an exception from its public field values when unpickling.

        Exception classes that declare public fields in their class annotations
        are reconstructed by passing those field values back to the exception
        class. This preserves both the message and contextual attributes when
        the exception is unpickled. Exception classes without public fields use
        the default exception pickling behavior.

        .. versionadded:: 1.0.0

        """
        fields = type(self).__annotations__
        if not fields:
            return super().__reduce__()
        return type(self), tuple(getattr(self, name) for name in fields)


class PayloadError(ValueError, Error):
    """A malformed A2S packet was received.

    This is raised by :class:`A2SClientProtocol` and propagated up to
    the :class:`A2S` and :class:`AsyncA2S` clients. Concrete subclasses
    identify specific malformed-data failures. Parsing errors usually mean
    the game server sent data that does not match the A2S wire format.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 0.6.0

    .. versionchanged:: 1.0.0

        Added concrete subclasses for specific malformed-data failures.

    """


class ChallengeError(Error):
    """The server repeatedly challenged our client despite compliance attempts.

    This is a rare exception that suggests the server's A2S implementation is broken.

    .. versionadded:: 0.6.0

    """

    def __init__(self, message: str = "Server responded with too many challenges") -> None:
        """Initialize the exception."""
        super().__init__(message)


# Protocol errors


class NonPositiveResponseTotalError(PayloadError):
    """A multi-part response declared a non-positive total.

    Raised by :meth:`MultiPartResponse.add` or
    :meth:`MultiPartResponse.assemble` when the declared total is zero or
    negative. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    total: int
    """The invalid total."""

    def __init__(self, total: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected a positive total, got {total!r}",
        )
        self.total = total


class ResponseIDMismatchError(PayloadError):
    """A multi-part payload carried a different response ID.

    Raised by :meth:`MultiPartResponse.add` when a later part declares an ID
    that differs from the response being assembled.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    expected_id: int
    """The expected response ID."""
    actual_id: int
    """The received response ID."""

    def __init__(self, expected_id: int, actual_id: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected ID {expected_id!r}, "
            f"got {actual_id!r}",
        )
        self.expected_id = expected_id
        self.actual_id = actual_id


class ResponseTotalMismatchError(PayloadError):
    """A multi-part payload declared a different total part count.

    Raised by :meth:`MultiPartResponse.add` when a later part declares a total
    that differs from the response being assembled.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    expected_total: int
    """The expected total part count."""
    actual_total: int
    """The received total part count."""

    def __init__(self, expected_total: int, actual_total: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected total "
            f"{expected_total!r}, got {actual_total!r}",
        )
        self.expected_total = expected_total
        self.actual_total = actual_total


class ResponsePartIndexRangeError(PayloadError):
    """A multi-part payload carried an out-of-range part index.

    Raised by :meth:`MultiPartResponse.add` when the part index is not in the
    half-open range ``0..total``. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    total: int
    """The total number of parts."""
    current: int
    """The invalid part index."""

    def __init__(self, total: int, current: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected part index "
            f"in range [0, {total!r}), got {current!r}",
        )
        self.total = total
        self.current = current


class DuplicateResponsePartError(PayloadError):
    """A multi-part response received the same part index twice.

    Raised by :meth:`MultiPartResponse.add` when the response already contains
    a payload for that part index. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    current: int
    """The duplicated part index."""

    def __init__(self, current: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: duplicate part index {current!r}",
        )
        self.current = current


class CompressionMismatchError(PayloadError):
    """A multi-part payload declared unexpected compression metadata.

    Raised by :meth:`MultiPartResponse.add` when a Source part's compression
    metadata differs from the first part. See :ref:`exception-troubleshooting`
    for guidance.

    .. versionadded:: 1.0.0

    """

    expected: object
    """The expected compression metadata."""
    actual: object
    """The received compression metadata."""

    def __init__(self, expected: object, actual: object) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected compression metadata "
            f"{expected!r}, got {actual!r}",
        )
        self.expected = expected
        self.actual = actual


class PayloadIndicesOutOfRangeError(PayloadError):
    """A multi-part response contains out-of-range payload indices.

    Raised by :meth:`MultiPartResponse.assemble` when stored payload keys are
    not integers in ``0..total - 1``. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    total: int
    """The total number of parts in the response."""
    indices: tuple[object, ...]
    """The stored payload indices that were out of range."""

    def __init__(self, total: int, indices: Sequence[object]) -> None:
        """Initialize the exception."""
        self.total = total
        self.indices = tuple(indices)
        super().__init__(
            f"Server sent malformed multi-part response: invalid payload indices "
            f"for total {total}: {self.indices!r}",
        )


class DecompressionError(PayloadError):
    """A compressed multi-part payload could not be decompressed.

    Raised by :meth:`MultiPartResponse.assemble` when bz2 decompression fails.
    Inspect ``__cause__`` for the decompressor error.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    def __init__(
        self,
        message: str = "Server sent malformed multi-part response: "
        "failed to decompress bz2 payload",
    ) -> None:
        """Initialize the exception."""
        super().__init__(message)


class PayloadSizeMismatchError(PayloadError):
    """A decompressed payload did not match its declared size.

    Raised by :meth:`MultiPartResponse.assemble` when the decompressed length
    differs from the size in the compression metadata.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    expected_size: int
    """The declared payload size."""
    actual_size: int
    """The actual decompressed payload size."""

    def __init__(self, expected_size: int, actual_size: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected decompressed "
            f"payload size {expected_size}, got {actual_size}",
        )
        self.expected_size = expected_size
        self.actual_size = actual_size


class PayloadChecksumMismatchError(PayloadError):
    """A decompressed payload did not match its declared checksum.

    Raised by :meth:`MultiPartResponse.assemble` when the decompressed CRC32
    differs from the checksum in the compression metadata.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    expected: int
    """The declared payload checksum."""
    actual: int
    """The actual decompressed payload checksum."""

    def __init__(self, expected: int, actual: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected decompressed "
            f"payload checksum 0x{expected:08X}, got 0x{actual:08X}",
        )
        self.expected = expected
        self.actual = actual


class IncompletePayloadError(PayloadError):
    """A payload ended before all expected data was read.

    Raised by :meth:`A2SClientProtocol.receive_datagram` when a datagram or
    parsed payload is truncated. Inspect ``__cause__`` for the underlying
    :class:`EOFError`. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str) -> None:
        """Initialize the exception."""
        super().__init__(message)


class MalformedPayloadError(PayloadError):
    """A payload contained malformed data.

    Raised by :meth:`A2SClientProtocol.receive_datagram` when payload parsing
    fails or bytes remain after the payload. The message summarizes the
    underlying cause, which is also available through ``__cause__``.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str) -> None:
        """Initialize the exception."""
        super().__init__(message)


class PacketSizeMismatchError(PayloadError):
    """A multi-part packet size did not match the first packet.

    Raised by :meth:`A2SClientProtocol.receive_datagram` when a later Source
    part declares a different packet size from the first part.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    expected_size: int | None
    """The expected packet size."""
    actual_size: int
    """The received packet size."""

    def __init__(self, expected_size: int | None, actual_size: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent malformed multi-part response: expected packet size "
            f"{expected_size!r}, got {actual_size!r}",
        )
        self.expected_size = expected_size
        self.actual_size = actual_size


class UnknownPayloadHeaderError(PayloadError):
    """A payload started with an unknown header byte.

    Raised while parsing a server payload whose selector byte does not match a
    defined response type. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    header: int
    """The unknown payload header byte."""

    def __init__(self, header: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Server sent unknown payload header type {_format_byte(header)}",
        )
        self.header = header


# Event parsing errors


class UnknownExtraDataFlagError(ValueError, Error):
    """An A2S_INFO response contained unknown extra data flag bits.

    Raised by :meth:`ExtraInfo.from_reader` or top-level Source INFO parsing
    when the EDF flag includes bits outside ``0xF1``. The server sent
    unsupported extra data flags. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    flag: int
    """The invalid extra data flag bits."""

    def __init__(self, flag: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Unknown extra data flag bits: {_format_byte(flag)}; expected a subset of 0xF1",
        )
        self.flag = flag


class UnknownModPresenceError(ValueError, Error):
    """A Goldsource A2S_INFO response contained an unknown mod presence value.

    Raised by :meth:`ClientEventGoldsourceInfo.from_reader` when the mod
    presence byte is neither ``0`` nor ``1``. See
    :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    value: int
    """The unknown mod presence value."""

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Unknown mod presence value: {_format_byte(value)}; expected 0 or 1",
        )
        self.value = value


class UnknownEnumValueError(ValueError, Error):
    """An A2S payload contained an invalid enum value.

    Raised by event parsers when a response field contains a byte that does not
    match an enum member. :meth:`from_enum` builds the exception and expected
    member list from an enum class. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    enum: str
    """The enum class name."""
    value: int
    """The invalid enum value."""
    expected: str
    """A readable list of expected enum members."""

    def __init__(self, enum: str, value: int, expected: str) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Invalid {enum} value {_format_byte(value)}; expected {expected}",
        )
        self.enum = enum
        self.value = value
        self.expected = expected

    @classmethod
    def from_enum(cls, enum_cls: type[Enum], value: int) -> Self:
        """Build an exception from an enum class and invalid value.

        The enum class name becomes ``enum``, and the member names and values
        are formatted into ``expected``.

        .. versionadded:: 1.0.0

        """
        return cls(
            enum_cls.__name__,
            value,
            _format_expected_members(enum_cls),
        )


# Reader errors


class InvalidReaderInputError(TypeError, Error):
    """A Reader was given something that is not bytes-like or Readable.

    Raised by :class:`Reader` when its input is not ``bytes``, ``bytearray``,
    ``memoryview``, or a :class:`Readable`. This is a caller input error.
    See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    input_type: str
    """The type name of the invalid input."""

    def __init__(self, input_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected bytes-like data or Readable, got {input_type}")
        self.input_type = input_type


class ExpectedNullByteError(ValueError, Error):
    """A Reader expected a null byte but read another value.

    Raised by :meth:`Reader.read_null` and parsers that expect a zero
    separator. The server payload may be malformed, or a caller-supplied
    stream may be misaligned. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    value: int
    """The unexpected byte value."""

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected null byte, got {_format_byte(value)}")
        self.value = value


class SeparatorTypeError(TypeError, Error):
    """A Reader separator was not an integer.

    Raised by :meth:`Reader.read_until` when ``sep`` is not an integer. This is
    a caller argument error. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    sep_type: str
    """The type name of the invalid separator."""

    def __init__(self, sep_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected sep to be an integer, got {sep_type}")
        self.sep_type = sep_type


class SeparatorRangeError(ValueError, Error):
    """A Reader separator was outside the byte range.

    Raised by :meth:`Reader.read_until` when ``sep`` is outside ``0..255``.
    This is a caller argument error. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    sep: int
    """The invalid separator value."""

    def __init__(self, sep: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected sep in range [0, 255], got {sep!r}")
        self.sep = sep


class UnexpectedTrailingDataError(ValueError, Error):
    """A terminal parser found unread bytes.

    Raised by terminal payload parsers when bytes remain after the expected
    fields. ``data`` holds the unread bytes, while the message only reports
    their count. The server usually sent extra or unexpected bytes. See
    :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    data: bytes
    """The unread trailing bytes."""

    def __init__(self, data: bytes) -> None:
        """Initialize the exception."""
        if not data:
            raise ValueError(_EMPTY_TRAILING_DATA)
        unit = "byte" if len(data) == 1 else "bytes"
        super().__init__(f"Unexpected trailing data: {len(data)} unread {unit}")
        self.data = data


# Arma 3 parsing errors


class UnsupportedArma3VersionError(ValueError, Error):
    """An Arma 3 rules payload used an unsupported version.

    Raised by :meth:`Arma3Rules.from_rules` when the version byte is not 2 or
    3. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    version: int
    """The unsupported rules version."""

    def __init__(self, version: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Invalid Arma 3 rules version {version}; expected 2 or 3")
        self.version = version


class ChunkTotalMismatchError(ValueError, Error):
    """Arma 3 rules chunks disagreed on their total chunk count.

    Raised during Arma 3 chunk assembly when two two-byte rule keys declare
    different final counts. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    expected_total: int
    """The expected total chunk count."""
    actual_total: int
    """The received total chunk count."""

    def __init__(self, expected_total: int, actual_total: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Arma 3 rule chunks disagree on total: expected {expected_total}, got {actual_total}",
        )
        self.expected_total = expected_total
        self.actual_total = actual_total


class DuplicateChunkError(ValueError, Error):
    """Arma 3 rules contained a duplicate chunk index.

    Raised during Arma 3 chunk assembly when the same chunk index appears more
    than once. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    index: int
    """The duplicated chunk index."""

    def __init__(self, index: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Duplicate Arma 3 rule chunk index {index}")
        self.index = index


class NoArma3ChunksError(ValueError, Error):
    """Arma 3 rules contained no valid chunks.

    Raised during Arma 3 chunk assembly when no two-byte chunk entries are
    present. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    def __init__(
        self,
        message: str = "Arma 3 rules contain no two-byte chunk entries",
    ) -> None:
        """Initialize the exception."""
        super().__init__(message)


class MissingArma3ChunksError(ValueError, Error):
    """Arma 3 rules were missing expected chunk indices or had unexpected ones.

    Raised during Arma 3 chunk assembly when the chunk index set does not
    exactly match ``1..total``. ``missing`` lists expected indices that were
    absent, and ``unexpected`` lists present indices outside that range. See
    :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    total: int
    """The final chunk index declared by the payload."""
    missing: tuple[int, ...]
    """Expected chunk indices that were not present."""
    unexpected: tuple[int, ...]
    """Present chunk indices outside the expected one-based range."""

    def __init__(
        self,
        total: int,
        missing: Sequence[int],
        unexpected: Sequence[int],
    ) -> None:
        """Initialize the exception."""
        self.total = total
        self.missing = tuple(missing)
        self.unexpected = tuple(unexpected)

        details = []
        if self.missing:
            details.append("missing " + ", ".join(map(str, self.missing)))
        if self.unexpected:
            details.append("unexpected " + ", ".join(map(str, self.unexpected)))
        suffix = f"; {'; '.join(details)}" if details else ""

        super().__init__(
            f"Missing Arma 3 rule chunks: expected indices 1 through {total}{suffix}",
        )


class IncompleteEscapeSequenceError(ValueError, Error):
    """Arma 3 rules ended in the middle of an escape sequence.

    Raised during Arma 3 escape translation when a ``0x01`` escape byte is the
    last byte of the data. ``offset`` is the byte offset where the escape
    sequence starts. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    offset: int
    """The byte offset where the escape sequence starts."""

    def __init__(self, offset: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Incomplete Arma 3 escape sequence at byte offset {offset}")
        self.offset = offset


class UnknownEscapeSequenceError(ValueError, Error):
    """Arma 3 rules contained an unknown escape sequence.

    Raised during Arma 3 escape translation when the byte after ``0x01`` is not
    ``0x01``, ``0x02``, or ``0x03``. ``offset`` is the byte offset where the
    escape sequence starts. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    escaped: int
    """The unknown escaped byte."""
    offset: int
    """The byte offset where the escape sequence starts."""

    def __init__(self, escaped: int, offset: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Unknown Arma 3 escape sequence byte {_format_byte(escaped)} at byte offset {offset}",
        )
        self.escaped = escaped
        self.offset = offset


class DifficultyRangeError(ValueError, Error):
    """An Arma 3 difficulty value was outside the 16-bit range.

    Raised by :meth:`Arma3Difficulty.from_int` when the value is outside
    ``0..65535``. This can come from a malformed server payload or invalid
    caller input. See :ref:`exception-troubleshooting` for guidance.

    .. versionadded:: 1.0.0

    """

    value: int
    """The invalid difficulty value."""

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected difficulty in range [0, 65535], got {value!r}")
        self.value = value


class SteamIDLengthError(ValueError, Error):
    """An Arma 3 mod Steam ID length was outside the valid range.

    Raised by :meth:`Arma3Mod.from_reader` when the low nibble of the mod
    length byte is outside ``1..8``. See :ref:`exception-troubleshooting` for
    guidance.

    .. versionadded:: 1.0.0

    """

    length: int
    """The invalid Steam ID length."""

    def __init__(self, length: int) -> None:
        """Initialize the exception."""
        super().__init__(
            f"Expected Arma 3 mod Steam ID length in range [1, 8], got {length}",
        )
        self.length = length


# Client address errors


class AddressTupleTypeError(TypeError, Error):
    """An address was not provided as a tuple.

    .. versionadded:: 1.0.0

    """

    got_type: str
    """The type name of the invalid address."""

    def __init__(self, got_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected address tuple, got {got_type}")
        self.got_type = got_type


class AddressLengthError(TypeError, Error):
    """An address tuple did not have two or four items.

    .. versionadded:: 1.0.0

    """

    length: int
    """The invalid address tuple length."""

    def __init__(self, length: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected 2-tuple or 4-tuple address, got length {length}")
        self.length = length


class AddressFieldTypeError(TypeError, Error):
    """An IPv6 address extension field was not an integer.

    .. versionadded:: 1.0.0

    """

    field: str
    """The invalid address field name."""
    value: object
    """The invalid field value."""

    def __init__(self, field: str, value: object) -> None:
        """Initialize the exception."""
        super().__init__(f"Address {field} must be an integer")
        self.field = field
        self.value = value


class AddressFieldRangeError(ValueError, Error):
    """An IPv6 address extension field was outside the 32-bit range.

    .. versionadded:: 1.0.0

    """

    field: str
    """The invalid address field name."""
    value: int
    """The invalid field value."""

    def __init__(self, field: str, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Address {field} must be in range [0, 4294967295], got {value}")
        self.field = field
        self.value = value


class AddressHostTypeError(TypeError, Error):
    """An address host was not a string.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Address host must be a string") -> None:
        """Initialize the exception."""
        super().__init__(message)


class AddressPortTypeError(TypeError, Error):
    """An address port was not an integer.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Address port must be an integer") -> None:
        """Initialize the exception."""
        super().__init__(message)


class AddressPortRangeError(ValueError, Error):
    """An address port was outside the valid UDP port range.

    .. versionadded:: 1.0.0

    """

    port: int
    """The invalid port."""

    def __init__(self, port: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Address port must be in range [0, 65535], got {port}")
        self.port = port


class AddressHostFormatError(ValueError, Error):
    """An address host was not a numeric IP address.

    .. versionadded:: 1.0.0

    """

    host: str
    """The invalid host."""

    def __init__(self, host: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Address host must be a numeric IP address: {host!r}")
        self.host = host


class NonIPv6TupleError(TypeError, Error):
    """A non-IPv6 address was provided in four-tuple form.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Only IPv6 addresses may use 4-tuple form") -> None:
        """Initialize the exception."""
        super().__init__(message)


# Client lifecycle and socket errors


class InvalidSocketTypeError(TypeError, Error):
    """A client was given a socket that is not a datagram socket.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Socket type must be SOCK_DGRAM") -> None:
        """Initialize the exception."""
        super().__init__(message)


class AddressResolutionError(OSError, Error):
    """An address could not be resolved to any socket address.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Address could not be resolved") -> None:
        """Initialize the exception."""
        super().__init__(message)


class RemoteAddressDisallowedError(TypeError, Error):
    """An address was passed to a client or socket with a remote address.

    .. versionadded:: 1.0.0

    """

    subject: str
    """The client or socket subject name."""

    def __init__(self, subject: str) -> None:
        """Initialize the exception."""
        super().__init__(f"{subject} has remote address, addr= is disallowed")
        self.subject = subject


class MissingRemoteAddressError(TypeError, Error):
    """No address was passed to a client or socket without a remote address.

    .. versionadded:: 1.0.0

    """

    subject: str
    """The client or socket subject name."""

    def __init__(self, subject: str) -> None:
        """Initialize the exception."""
        super().__init__(f"{subject} has no remote address, addr= is required")
        self.subject = subject


class EventLoopMismatchError(RuntimeError, Error):
    """An async client operation ran on a different event loop than its own.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Client is bound to a different event loop") -> None:
        """Initialize the exception."""
        super().__init__(message)


class ClientAlreadyStartedError(RuntimeError, Error):
    """An async client was started when it was not unstarted.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Transport is not unstarted") -> None:
        """Initialize the exception."""
        super().__init__(message)


class ConnectorDidNotConnectError(RuntimeError, Error):
    """An async connector completed without calling connection_made().

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Connector failed to call connection_made()") -> None:
        """Initialize the exception."""
        super().__init__(message)


class TransportNotConnectedError(RuntimeError, Error):
    """An async client operation required a connected transport.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Transport not connected") -> None:
        """Initialize the exception."""
        super().__init__(message)


class TransportAlreadyConnectedError(RuntimeError, Error):
    """connection_made() was called while a transport was already recorded.

    .. versionadded:: 1.0.0

    """

    def __init__(self, message: str = "Transport already connected") -> None:
        """Initialize the exception."""
        super().__init__(message)
