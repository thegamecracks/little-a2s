"""Exceptions raised by little-a2s."""


class Error(Exception):
    """The base class for A2S exceptions.

    .. versionadded:: 0.6.0

    """

    def __reduce__(self) -> str | tuple[object, ...]:
        """Rebuild exceptions with public fields from those field values."""
        fields = type(self).__annotations__
        if not fields:
            return super().__reduce__()
        return type(self), tuple(getattr(self, name) for name in fields)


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


class NonPositiveResponseTotalError(PayloadError):
    """A multi-part response declared a non-positive total."""

    total: int
    """The invalid total."""

    def __init__(self, total: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected positive total, got {total!r}")
        self.total = total


class ResponseIDMismatchError(PayloadError):
    """A multi-part payload carried a different response ID."""

    expected_id: int
    """The expected response ID."""
    actual_id: int
    """The received response ID."""

    def __init__(self, expected_id: int, actual_id: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected ID {expected_id!r}, got {actual_id!r}")
        self.expected_id = expected_id
        self.actual_id = actual_id


class ResponseTotalMismatchError(PayloadError):
    """A multi-part payload declared a different total part count."""

    expected_total: int
    """The expected total part count."""
    actual_total: int
    """The received total part count."""

    def __init__(self, expected_total: int, actual_total: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected total {expected_total!r}, got {actual_total!r}")
        self.expected_total = expected_total
        self.actual_total = actual_total


class ResponsePartIndexRangeError(PayloadError):
    """A multi-part payload carried an out-of-range part index."""

    total: int
    """The total number of parts."""
    current: int
    """The invalid part index."""

    def __init__(self, total: int, current: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected current in range [0, {total!r}), got {current!r}")
        self.total = total
        self.current = current


class DuplicateResponsePartError(PayloadError):
    """A multi-part response received the same part index twice."""

    current: int
    """The duplicated part index."""

    def __init__(self, current: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Duplicate current index {current!r}")
        self.current = current


class CompressionMismatchError(PayloadError):
    """A multi-part payload declared unexpected compression metadata."""

    expected: object
    """The expected compression metadata."""
    actual: object
    """The received compression metadata."""

    def __init__(self, expected: object, actual: object) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected compression {expected!r}, got {actual!r}")
        self.expected = expected
        self.actual = actual


class PayloadIndicesOutOfRangeError(PayloadError):
    """A multi-part response contains out-of-range payload indices."""

    def __init__(self, message: str = "Payload indices out of range") -> None:
        """Initialize the exception."""
        super().__init__(message)


class DecompressionError(PayloadError):
    """A compressed multi-part payload could not be decompressed."""

    def __init__(self, message: str = "Failed to decompress bz2 payload") -> None:
        """Initialize the exception."""
        super().__init__(message)


class PayloadSizeMismatchError(PayloadError):
    """A decompressed payload did not match its declared size."""

    expected_size: int
    """The declared payload size."""
    actual_size: int
    """The actual decompressed payload size."""

    def __init__(self, expected_size: int, actual_size: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected payload size {expected_size}, got {actual_size}")
        self.expected_size = expected_size
        self.actual_size = actual_size


class PayloadChecksumMismatchError(PayloadError):
    """A decompressed payload did not match its declared checksum."""

    expected: int
    """The declared payload checksum."""
    actual: int
    """The actual decompressed payload checksum."""

    def __init__(self, expected: int, actual: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected checksum {expected:X}, got {actual:X}")
        self.expected = expected
        self.actual = actual


class IncompletePayloadError(PayloadError):
    """A payload ended before all expected data was read."""

    def __init__(self, message: str = "Received incomplete data") -> None:
        """Initialize the exception."""
        super().__init__(message)


class MalformedPayloadError(PayloadError):
    """A payload contained malformed data."""

    def __init__(self, message: str = "Received malformed data") -> None:
        """Initialize the exception."""
        super().__init__(message)


class PacketSizeMismatchError(PayloadError):
    """A multi-part packet size did not match the first packet."""

    expected_size: int | None
    """The expected packet size."""
    actual_size: int
    """The received packet size."""

    def __init__(self, expected_size: int | None, actual_size: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected packet size {expected_size!r}, got {actual_size!r}")
        self.expected_size = expected_size
        self.actual_size = actual_size


class UnknownPayloadHeaderError(PayloadError):
    """A payload started with an unknown header byte."""

    header: int
    """The unknown payload header byte."""

    def __init__(self, header: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown payload header type {header:X}")
        self.header = header


# Event parsing errors


class UnknownExtraDataFlagError(ValueError, Error):
    """An A2S_INFO response contained unknown extra data flag bits."""

    flag: int
    """The invalid extra data flag bits."""

    def __init__(self, flag: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown extra data flag bits: {flag:#x}")
        self.flag = flag


class UnknownModPresenceError(ValueError, Error):
    """A Goldsource A2S_INFO response contained an unknown mod presence value."""

    value: int
    """The unknown mod presence value."""

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown mod presence value: {value}")
        self.value = value


# Reader errors


class InvalidReaderInputError(TypeError, Error):
    """A Reader was given something that is not bytes-like or Readable."""

    input_type: str
    """The type name of the invalid input."""

    def __init__(self, input_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected bytes-like or Readable, got {input_type}")
        self.input_type = input_type


class ExpectedNullByteError(ValueError, Error):
    """A Reader expected a null byte but read another value."""

    value: int
    """The unexpected byte value."""

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected null byte, got {value!r}")
        self.value = value


class SeparatorTypeError(TypeError, Error):
    """A Reader separator was not an integer."""

    sep_type: str
    """The type name of the invalid separator."""

    def __init__(self, sep_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected integer sep, got {sep_type}")
        self.sep_type = sep_type


class SeparatorRangeError(ValueError, Error):
    """A Reader separator was outside the byte range."""

    sep: int
    """The invalid separator value."""

    def __init__(self, sep: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected sep in range [0, 255], got {sep!r}")
        self.sep = sep


class UnexpectedTrailingDataError(ValueError, Error):
    """A terminal parser found unread bytes."""

    def __init__(self, message: str = "Unexpected trailing data") -> None:
        """Initialize the exception."""
        super().__init__(message)


# Arma 3 parsing errors


class UnsupportedArma3VersionError(ValueError, Error):
    """An Arma 3 rules payload used an unsupported version."""

    version: int
    """The unsupported rules version."""

    def __init__(self, version: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unsupported Arma 3 rules version: {version}")
        self.version = version


class ChunkTotalMismatchError(ValueError, Error):
    """Arma 3 rules chunks disagreed on their total chunk count."""

    expected_total: int
    """The expected total chunk count."""
    actual_total: int
    """The received total chunk count."""

    def __init__(self, expected_total: int, actual_total: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected total {expected_total}, got {actual_total}")
        self.expected_total = expected_total
        self.actual_total = actual_total


class DuplicateChunkError(ValueError, Error):
    """Arma 3 rules contained a duplicate chunk index."""

    index: int
    """The duplicated chunk index."""

    def __init__(self, index: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Duplicate chunk index {index}")
        self.index = index


class NoArma3ChunksError(ValueError, Error):
    """Arma 3 rules contained no valid chunks."""

    def __init__(self, message: str = "Rules contain no valid Arma 3 chunks") -> None:
        """Initialize the exception."""
        super().__init__(message)


class MissingArma3ChunksError(ValueError, Error):
    """Arma 3 rules were missing one or more expected chunk indices."""

    def __init__(
        self,
        message: str = "Chunk indices must contain every value from 1 through final",
    ) -> None:
        """Initialize the exception."""
        super().__init__(message)


class IncompleteEscapeSequenceError(ValueError, Error):
    """Arma 3 rules ended in the middle of an escape sequence."""

    def __init__(self, message: str = "Incomplete escape sequence") -> None:
        """Initialize the exception."""
        super().__init__(message)


class UnknownEscapeSequenceError(ValueError, Error):
    """Arma 3 rules contained an unknown escape sequence."""

    escaped: int
    """The unknown escaped byte."""

    def __init__(self, escaped: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Unknown escape sequence: {escaped:#x}")
        self.escaped = escaped


class DifficultyRangeError(ValueError, Error):
    """An Arma 3 difficulty value was outside the 16-bit range."""

    value: int
    """The invalid difficulty value."""

    def __init__(self, value: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected difficulty in range [0, 0xFFFF], got {value!r}")
        self.value = value


class SteamIDLengthError(ValueError, Error):
    """An Arma 3 mod Steam ID length was outside the valid range."""

    length: int
    """The invalid Steam ID length."""

    def __init__(self, length: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected Steam ID length in range [1, 8], got {length}")
        self.length = length


# Client address errors


class AddressTupleTypeError(TypeError, Error):
    """An address was not provided as a tuple."""

    got_type: str
    """The type name of the invalid address."""

    def __init__(self, got_type: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected address tuple, got {got_type}")
        self.got_type = got_type


class AddressLengthError(TypeError, Error):
    """An address tuple did not have two or four items."""

    length: int
    """The invalid address tuple length."""

    def __init__(self, length: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Expected 2-tuple or 4-tuple address, got length {length}")
        self.length = length


class AddressFieldTypeError(TypeError, Error):
    """An IPv6 address extension field was not an integer."""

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
    """An IPv6 address extension field was outside the 32-bit range."""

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
    """An address host was not a string."""

    def __init__(self, message: str = "Address host must be a string") -> None:
        """Initialize the exception."""
        super().__init__(message)


class AddressPortTypeError(TypeError, Error):
    """An address port was not an integer."""

    def __init__(self, message: str = "Address port must be an integer") -> None:
        """Initialize the exception."""
        super().__init__(message)


class AddressPortRangeError(ValueError, Error):
    """An address port was outside the valid UDP port range."""

    port: int
    """The invalid port."""

    def __init__(self, port: int) -> None:
        """Initialize the exception."""
        super().__init__(f"Address port must be in range [0, 65535], got {port}")
        self.port = port


class AddressHostFormatError(ValueError, Error):
    """An address host was not a numeric IP address."""

    host: str
    """The invalid host."""

    def __init__(self, host: str) -> None:
        """Initialize the exception."""
        super().__init__(f"Address host must be a numeric IP address: {host!r}")
        self.host = host


class NonIPv6TupleError(TypeError, Error):
    """A non-IPv6 address was provided in four-tuple form."""

    def __init__(self, message: str = "Only IPv6 addresses may use 4-tuple form") -> None:
        """Initialize the exception."""
        super().__init__(message)


# Client lifecycle and socket errors


class InvalidSocketTypeError(TypeError, Error):
    """A client was given a socket that is not a datagram socket."""

    def __init__(self, message: str = "Socket type must be SOCK_DGRAM") -> None:
        """Initialize the exception."""
        super().__init__(message)


class AddressResolutionError(OSError, Error):
    """An address could not be resolved to any socket address."""

    def __init__(self, message: str = "Address could not be resolved") -> None:
        """Initialize the exception."""
        super().__init__(message)


class RemoteAddressDisallowedError(TypeError, Error):
    """An address was passed to a client or socket with a remote address."""

    subject: str
    """The client or socket subject name."""

    def __init__(self, subject: str) -> None:
        """Initialize the exception."""
        super().__init__(f"{subject} has remote address, addr= is disallowed")
        self.subject = subject


class MissingRemoteAddressError(TypeError, Error):
    """No address was passed to a client or socket without a remote address."""

    subject: str
    """The client or socket subject name."""

    def __init__(self, subject: str) -> None:
        """Initialize the exception."""
        super().__init__(f"{subject} has no remote address, addr= is required")
        self.subject = subject


class EventLoopMismatchError(RuntimeError, Error):
    """An async client operation ran on a different event loop than its own."""

    def __init__(self, message: str = "Client is bound to a different event loop") -> None:
        """Initialize the exception."""
        super().__init__(message)


class ClientAlreadyStartedError(RuntimeError, Error):
    """An async client was started when it was not unstarted."""

    def __init__(self, message: str = "Transport is not unstarted") -> None:
        """Initialize the exception."""
        super().__init__(message)


class ConnectorDidNotConnectError(RuntimeError, Error):
    """An async connector completed without calling connection_made()."""

    def __init__(self, message: str = "Connector failed to call connection_made()") -> None:
        """Initialize the exception."""
        super().__init__(message)


class TransportNotConnectedError(RuntimeError, Error):
    """An async client operation required a connected transport."""

    def __init__(self, message: str = "Transport not connected") -> None:
        """Initialize the exception."""
        super().__init__(message)


class TransportAlreadyConnectedError(RuntimeError, Error):
    """connection_made() was called while a transport was already recorded."""

    def __init__(self, message: str = "Transport already connected") -> None:
        """Initialize the exception."""
        super().__init__(message)
