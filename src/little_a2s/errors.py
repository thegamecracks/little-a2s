"""Exceptions raised by little-a2s."""

from typing import ClassVar, Self


class Error(Exception):
    """The base class for A2S exceptions.

    .. versionadded:: 0.6.0

    """


class _StructuredError(Error):
    """Base class for exceptions that rebuild from public field values."""

    _fields: ClassVar[tuple[str, ...]] = ()

    def __reduce__(self) -> tuple[type[Self], tuple[object, ...]]:
        return type(self), tuple(getattr(self, name) for name in self._fields)


class PayloadError(ValueError, Error):
    """A malformed A2S packet was received.

    This is raised by :class:`A2SClientProtocol` and propagated up to
    the :class:`A2S` and :class:`AsyncA2S` clients.

    .. versionadded:: 0.6.0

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


class NonPositiveResponseTotalError(PayloadError, _StructuredError):
    """A multi-part response declared a non-positive total."""

    _fields = ("total",)

    def __init__(self, total: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected positive total, got {total!r}")
        self._total = total

    @property
    def total(self) -> int:
        """The invalid total."""
        return self._total


class ResponseIDMismatchError(PayloadError, _StructuredError):
    """A multi-part payload carried a different response ID."""

    _fields = ("expected_id", "actual_id")

    def __init__(self, expected_id: int, actual_id: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected ID {expected_id!r}, got {actual_id!r}")
        self._expected_id = expected_id
        self._actual_id = actual_id

    @property
    def expected_id(self) -> int:
        """The expected response ID."""
        return self._expected_id

    @property
    def actual_id(self) -> int:
        """The received response ID."""
        return self._actual_id


class ResponseTotalMismatchError(PayloadError, _StructuredError):
    """A multi-part payload declared a different total part count."""

    _fields = ("expected_total", "actual_total")

    def __init__(self, expected_total: int, actual_total: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected total {expected_total!r}, got {actual_total!r}")
        self._expected_total = expected_total
        self._actual_total = actual_total

    @property
    def expected_total(self) -> int:
        """The expected total part count."""
        return self._expected_total

    @property
    def actual_total(self) -> int:
        """The received total part count."""
        return self._actual_total


class ResponsePartIndexRangeError(PayloadError, _StructuredError):
    """A multi-part payload carried an out-of-range part index."""

    _fields = ("total", "current")

    def __init__(self, total: int, current: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected current in range [0, {total!r}), got {current!r}")
        self._total = total
        self._current = current

    @property
    def total(self) -> int:
        """The total number of parts."""
        return self._total

    @property
    def current(self) -> int:
        """The invalid part index."""
        return self._current


class DuplicateResponsePartError(PayloadError, _StructuredError):
    """A multi-part response received the same part index twice."""

    _fields = ("current",)

    def __init__(self, current: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Duplicate current index {current!r}")
        self._current = current

    @property
    def current(self) -> int:
        """The duplicated part index."""
        return self._current


class CompressionMismatchError(PayloadError, _StructuredError):
    """A multi-part payload declared unexpected compression metadata."""

    _fields = ("expected", "actual")

    def __init__(self, expected: object, actual: object) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected compression {expected!r}, got {actual!r}")
        self._expected = expected
        self._actual = actual

    @property
    def expected(self) -> object:
        """The expected compression metadata."""
        return self._expected

    @property
    def actual(self) -> object:
        """The received compression metadata."""
        return self._actual


class PayloadIndicesOutOfRangeError(PayloadError, _StructuredError):
    """A multi-part response contains out-of-range payload indices."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Payload indices out of range")


class DecompressionError(PayloadError, _StructuredError):
    """A compressed multi-part payload could not be decompressed."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Failed to decompress bz2 payload")


class PayloadSizeMismatchError(PayloadError, _StructuredError):
    """A decompressed payload did not match its declared size."""

    _fields = ("expected_size", "actual_size")

    def __init__(self, expected_size: int, actual_size: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected payload size {expected_size}, got {actual_size}")
        self._expected_size = expected_size
        self._actual_size = actual_size

    @property
    def expected_size(self) -> int:
        """The declared payload size."""
        return self._expected_size

    @property
    def actual_size(self) -> int:
        """The actual decompressed payload size."""
        return self._actual_size


class PayloadChecksumMismatchError(PayloadError, _StructuredError):
    """A decompressed payload did not match its declared checksum."""

    _fields = ("expected", "actual")

    def __init__(self, expected: int, actual: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected checksum {expected:X}, got {actual:X}")
        self._expected = expected
        self._actual = actual

    @property
    def expected(self) -> int:
        """The declared payload checksum."""
        return self._expected

    @property
    def actual(self) -> int:
        """The actual decompressed payload checksum."""
        return self._actual


class IncompletePayloadError(PayloadError, _StructuredError):
    """A payload ended before all expected data was read."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Received incomplete data")


class MalformedPayloadError(PayloadError, _StructuredError):
    """A payload contained malformed data."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Received malformed data")


class PacketSizeMismatchError(PayloadError, _StructuredError):
    """A multi-part packet size did not match the first packet."""

    _fields = ("expected_size", "actual_size")

    def __init__(self, expected_size: int | None, actual_size: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected packet size {expected_size!r}, got {actual_size!r}")
        self._expected_size = expected_size
        self._actual_size = actual_size

    @property
    def expected_size(self) -> int | None:
        """The expected packet size."""
        return self._expected_size

    @property
    def actual_size(self) -> int:
        """The received packet size."""
        return self._actual_size


class UnknownPayloadHeaderError(PayloadError, _StructuredError):
    """A payload started with an unknown header byte."""

    _fields = ("header",)

    def __init__(self, header: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown payload header type {header:X}")
        self._header = header

    @property
    def header(self) -> int:
        """The unknown payload header byte."""
        return self._header


# Event parsing errors


class UnknownExtraDataFlagError(ValueError, _StructuredError):
    """An A2S_INFO response contained unknown extra data flag bits."""

    _fields = ("flag",)

    def __init__(self, flag: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown extra data flag bits: {flag:#x}")
        self._flag = flag

    @property
    def flag(self) -> int:
        """The invalid extra data flag bits."""
        return self._flag


class UnknownModPresenceError(ValueError, _StructuredError):
    """A Goldsource A2S_INFO response contained an unknown mod presence value."""

    _fields = ("value",)

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown mod presence value: {value}")
        self._value = value

    @property
    def value(self) -> int:
        """The unknown mod presence value."""
        return self._value


# Reader errors


class InvalidReaderInputError(TypeError, _StructuredError):
    """A Reader was given something that is not bytes-like or Readable."""

    _fields = ("input_type",)

    def __init__(self, input_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected bytes-like or Readable, got {input_type}")
        self._input_type = input_type

    @property
    def input_type(self) -> str:
        """The type name of the invalid input."""
        return self._input_type


class ExpectedNullByteError(ValueError, _StructuredError):
    """A Reader expected a null byte but read another value."""

    _fields = ("got",)

    def __init__(self, got: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected null byte, got {got!r}")
        self._got = got

    @property
    def got(self) -> int:
        """The unexpected byte value."""
        return self._got


class SeparatorTypeError(TypeError, _StructuredError):
    """A Reader separator was not an integer."""

    _fields = ("sep_type",)

    def __init__(self, sep_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected integer sep, got {sep_type}")
        self._sep_type = sep_type

    @property
    def sep_type(self) -> str:
        """The type name of the invalid separator."""
        return self._sep_type


class SeparatorRangeError(ValueError, _StructuredError):
    """A Reader separator was outside the byte range."""

    _fields = ("sep",)

    def __init__(self, sep: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected sep in range [0, 255], got {sep!r}")
        self._sep = sep

    @property
    def sep(self) -> int:
        """The invalid separator value."""
        return self._sep


class UnexpectedTrailingDataError(ValueError, _StructuredError):
    """A terminal parser found unread bytes."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Unexpected trailing data")


# Arma 3 parsing errors


class UnsupportedArma3VersionError(ValueError, _StructuredError):
    """An Arma 3 rules payload used an unsupported version."""

    _fields = ("version",)

    def __init__(self, version: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unsupported Arma 3 rules version: {version}")
        self._version = version

    @property
    def version(self) -> int:
        """The unsupported rules version."""
        return self._version


class ChunkTotalMismatchError(ValueError, _StructuredError):
    """Arma 3 rules chunks disagreed on their total chunk count."""

    _fields = ("expected_total", "actual_total")

    def __init__(self, expected_total: int, actual_total: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected total {expected_total}, got {actual_total}")
        self._expected_total = expected_total
        self._actual_total = actual_total

    @property
    def expected_total(self) -> int:
        """The expected total chunk count."""
        return self._expected_total

    @property
    def actual_total(self) -> int:
        """The received total chunk count."""
        return self._actual_total


class DuplicateChunkError(ValueError, _StructuredError):
    """Arma 3 rules contained a duplicate chunk index."""

    _fields = ("index",)

    def __init__(self, index: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Duplicate chunk index {index}")
        self._index = index

    @property
    def index(self) -> int:
        """The duplicated chunk index."""
        return self._index


class NoArma3ChunksError(ValueError, _StructuredError):
    """Arma 3 rules contained no valid chunks."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Rules contain no valid Arma 3 chunks")


class MissingArma3ChunksError(ValueError, _StructuredError):
    """Arma 3 rules were missing one or more expected chunk indices."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Chunk indices must contain every value from 1 through final")


class IncompleteEscapeSequenceError(ValueError, _StructuredError):
    """Arma 3 rules ended in the middle of an escape sequence."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Incomplete escape sequence")


class UnknownEscapeSequenceError(ValueError, _StructuredError):
    """Arma 3 rules contained an unknown escape sequence."""

    _fields = ("escaped",)

    def __init__(self, escaped: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown escape sequence: {escaped:#x}")
        self._escaped = escaped

    @property
    def escaped(self) -> int:
        """The unknown escaped byte."""
        return self._escaped


class DifficultyRangeError(ValueError, _StructuredError):
    """An Arma 3 difficulty value was outside the 16-bit range."""

    _fields = ("value",)

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected difficulty in range [0, 0xFFFF], got {value!r}")
        self._value = value

    @property
    def value(self) -> int:
        """The invalid difficulty value."""
        return self._value


class SteamIDLengthError(ValueError, _StructuredError):
    """An Arma 3 mod Steam ID length was outside the valid range."""

    _fields = ("length",)

    def __init__(self, length: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected Steam ID length in range [1, 8], got {length}")
        self._length = length

    @property
    def length(self) -> int:
        """The invalid Steam ID length."""
        return self._length


# Client address errors


class AddressTupleTypeError(TypeError, _StructuredError):
    """An address was not provided as a tuple."""

    _fields = ("got_type",)

    def __init__(self, got_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected address tuple, got {got_type}")
        self._got_type = got_type

    @property
    def got_type(self) -> str:
        """The type name of the invalid address."""
        return self._got_type


class AddressLengthError(TypeError, _StructuredError):
    """An address tuple did not have two or four items."""

    _fields = ("length",)

    def __init__(self, length: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected 2-tuple or 4-tuple address, got length {length}")
        self._length = length

    @property
    def length(self) -> int:
        """The invalid address tuple length."""
        return self._length


class AddressFieldTypeError(TypeError, _StructuredError):
    """An IPv6 address extension field was not an integer."""

    _fields = ("field", "value")

    def __init__(self, field: str, value: object) -> None:
        """Initialize the exception."""
        super().__init__(f"Address {field} must be an integer")
        self._field = field
        self._value = value

    @property
    def field(self) -> str:
        """The invalid address field name."""
        return self._field

    @property
    def value(self) -> object:
        """The invalid field value."""
        return self._value


class AddressFieldRangeError(ValueError, _StructuredError):
    """An IPv6 address extension field was outside the 32-bit range."""

    _fields = ("field", "value")

    def __init__(self, field: str, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Address {field} must be in range [0, 4294967295], got {value}")
        self._field = field
        self._value = value

    @property
    def field(self) -> str:
        """The invalid address field name."""
        return self._field

    @property
    def value(self) -> int:
        """The invalid field value."""
        return self._value


class AddressHostTypeError(TypeError, _StructuredError):
    """An address host was not a string."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Address host must be a string")


class AddressPortTypeError(TypeError, _StructuredError):
    """An address port was not an integer."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Address port must be an integer")


class AddressPortRangeError(ValueError, _StructuredError):
    """An address port was outside the valid UDP port range."""

    _fields = ("port",)

    def __init__(self, port: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Address port must be in range [0, 65535], got {port}")
        self._port = port

    @property
    def port(self) -> int:
        """The invalid port."""
        return self._port


class AddressHostFormatError(ValueError, _StructuredError):
    """An address host was not a numeric IP address."""

    _fields = ("host",)

    def __init__(self, host: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Address host must be a numeric IP address: {host!r}")
        self._host = host

    @property
    def host(self) -> str:
        """The invalid host."""
        return self._host


class NonIPv6TupleError(TypeError, _StructuredError):
    """A non-IPv6 address was provided in four-tuple form."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Only IPv6 addresses may use 4-tuple form")


# Client lifecycle and socket errors


class InvalidSocketTypeError(TypeError, _StructuredError):
    """A client was given a socket that is not a datagram socket."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Socket type must be SOCK_DGRAM")


class AddressResolutionError(OSError, _StructuredError):
    """An address could not be resolved to any socket address."""

    # OSError defines __reduce__, so select the structured implementation explicitly.
    __reduce__ = _StructuredError.__reduce__

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Address could not be resolved")


class RemoteAddressDisallowedError(TypeError, _StructuredError):
    """An address was passed to a client or socket with a remote address."""

    _fields = ("subject",)

    def __init__(self, subject: str) -> None:
        """Initialize the exception."""
        super().__init__(f"{subject} has remote address, addr= is disallowed")
        self._subject = subject

    @property
    def subject(self) -> str:
        """The client or socket subject name."""
        return self._subject


class MissingRemoteAddressError(TypeError, _StructuredError):
    """No address was passed to a client or socket without a remote address."""

    _fields = ("subject",)

    def __init__(self, subject: str) -> None:
        """Initialize the exception."""
        super().__init__(f"{subject} has no remote address, addr= is required")
        self._subject = subject

    @property
    def subject(self) -> str:
        """The client or socket subject name."""
        return self._subject


class EventLoopMismatchError(RuntimeError, _StructuredError):
    """An async client operation ran on a different event loop than its own."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Client is bound to a different event loop")


class ClientAlreadyStartedError(RuntimeError, _StructuredError):
    """An async client was started when it was not unstarted."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Transport is not unstarted")


class ConnectorDidNotConnectError(RuntimeError, _StructuredError):
    """An async connector completed without calling connection_made()."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Connector failed to call connection_made()")


class TransportNotConnectedError(RuntimeError, _StructuredError):
    """An async client operation required a connected transport."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Transport not connected")


class TransportAlreadyConnectedError(RuntimeError, _StructuredError):
    """connection_made() was called while a transport was already recorded."""

    def __init__(self) -> None:
        """Initialize the exception."""
        super().__init__("Transport already connected")
