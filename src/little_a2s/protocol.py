"""Sans-I/O protocol state machine for A2S queries."""

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import assert_never

from little_a2s.enums import _EnumReprMixin
from little_a2s.errors import (
    CompressionMismatchError,
    DecompressionError,
    DuplicateResponsePartError,
    IncompletePayloadError,
    MalformedPayloadError,
    NonPositiveResponseTotalError,
    PacketSizeMismatchError,
    PayloadChecksumMismatchError,
    PayloadError,
    PayloadIndicesOutOfRangeError,
    PayloadSizeMismatchError,
    ResponseIDMismatchError,
    ResponsePartIndexRangeError,
    ResponseTotalMismatchError,
    UnknownPayloadHeaderError,
)
from little_a2s.events import (
    ClientEvent,
    ClientEventChallenge,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
)
from little_a2s.headers import (
    Compression,
    Header,
    HeaderType,
    MultiGoldsourceHeader,
    MultiHeader,
    SimpleHeader,
)
from little_a2s.packets import (
    ClientPacketInfo,
    ClientPacketPlayers,
    ClientPacketRules,
)
from little_a2s.reader import Reader

MultiAnyHeader = MultiHeader | MultiGoldsourceHeader

log = logging.getLogger(__name__)

_INCOMPLETE_PAYLOAD_MESSAGE = "Server sent incomplete A2S payload"


def _malformed_payload_message(cause: Exception) -> str:
    detail = str(cause)
    detail = type(cause).__name__ if not detail else detail[0].lower() + detail[1:]
    return f"Server sent malformed A2S payload: {detail}"


class Dialect(_EnumReprMixin, StrEnum):
    """The multipart framing dialect used by a protocol.

    Select ``Dialect.SOURCE`` for Source multipart headers (ID, total, current,
    size, and optional compression metadata) or ``Dialect.GOLDSOURCE`` for the
    Goldsource header with packed packet-number nibbles.

    .. versionadded:: 1.0.0

    """

    SOURCE = "source"
    """Source framing."""
    GOLDSOURCE = "goldsource"
    """Goldsource framing."""


@dataclass(kw_only=True, slots=True)
class MultiPartResponse:
    """A multi-part response waiting to be assembled.

    Keyword-only and slotted, with mutable public state. This stateful utility
    is excluded from the frozen value-object contract.

    ``id`` retains the full raw response ID, including the Source compression
    bit, and ``compressed`` retains the compression metadata from the response.
    ``payloads`` is a public dict that callers may mutate. :meth:`add` and
    :meth:`assemble` validate its contents and leave it unchanged when they
    fail.

    .. versionchanged:: 1.0.0

        Made slotted. :meth:`add` and :meth:`assemble` now validate response
        metadata, packet indices, compression, decompressed size, and checksum.

    .. versionchanged:: 0.2.0

        Removed the ``current`` attribute.

    """

    id: int
    """Unique raw response ID assigned by the server per answer, including the compression bit."""
    total: int
    """The total number of packets in the response."""
    compressed: Compression | None
    """An optional compression header. Mostly present in ~2006-era engines."""
    payloads: dict[int, bytes] = field(default_factory=dict)
    """A mapping of zero-based packet indices to payload bytes to be assembled."""

    def add(self, header: MultiAnyHeader, payload: bytes) -> None:
        """Add a payload with the given header to the response.

        Before storing the payload under ``header.current``, this checks the
        response metadata and packet index:

        - ``total > 0``
        - ``header.id == self.id``
        - ``header.total == self.total``
        - ``0 <= header.current < self.total``
        - ``header.current`` is not already in ``payloads``
        - for a :class:`MultiHeader`, ``header.compressed == self.compressed``

        If any check fails, it raises a :class:`PayloadError` subclass and
        leaves ``payloads`` unchanged.

        .. versionchanged:: 1.0.0

            Added validation of nonpositive totals, duplicate or out-of-range
            indices, and Source compression metadata, raising specific
            ``PayloadError`` subclasses without mutating ``payloads`` on failure.

        :raises NonPositiveResponseTotalError: ``total`` is not positive.
        :raises ResponseIDMismatchError: The header ID does not match ``id``.
        :raises ResponseTotalMismatchError: The header total does not match ``total``.
        :raises ResponsePartIndexRangeError: ``header.current`` is out of range.
        :raises DuplicateResponsePartError: The packet index was already received.
        :raises CompressionMismatchError: Source compression metadata differs.

        """
        if self.total <= 0:
            raise NonPositiveResponseTotalError(self.total)
        if header.id != self.id:
            raise ResponseIDMismatchError(self.id, header.id)
        if header.total != self.total:
            raise ResponseTotalMismatchError(self.total, header.total)
        if not 0 <= header.current < self.total:
            raise ResponsePartIndexRangeError(self.total, header.current)
        if header.current in self.payloads:
            raise DuplicateResponsePartError(header.current)
        if isinstance(header, MultiHeader) and header.compressed != self.compressed:
            raise CompressionMismatchError(self.compressed, header.compressed)

        self.payloads[header.current] = payload

    def assemble(self) -> bytes | None:
        """Assemble the payload together if all parts have been received.

        Raises :class:`NonPositiveResponseTotalError` when ``total <= 0`` and
        :class:`PayloadIndicesOutOfRangeError` if any stored key is not an
        integer in ``0..total - 1``. Returns ``None`` while the stored keys are
        a proper subset of ``0..total - 1``.

        When all indices are present, concatenates payloads in ascending index
        order. Compressed responses are decompressed with bz2 and validated
        against ``compressed.size`` and the unsigned CRC32
        ``compressed.checksum``. Repeated calls on a complete response are
        idempotent and return the same bytes without mutating parts; failed
        calls leave parts unchanged.

        .. versionchanged:: 1.0.0

            Added total and index validation, bz2 decompression validation,
            and specific ``PayloadError`` subclasses.

        :raises NonPositiveResponseTotalError: ``total`` is not positive.
        :raises PayloadIndicesOutOfRangeError: A stored index is out of range.
        :raises DecompressionError: The compressed payload could not be decompressed.
        :raises PayloadSizeMismatchError: The decompressed size does not match.
        :raises PayloadChecksumMismatchError: The decompressed CRC32 does not match.

        """
        if self.total <= 0:
            raise NonPositiveResponseTotalError(self.total)
        invalid_indices = tuple(
            index
            for index in self.payloads
            if not isinstance(index, int) or not 0 <= index < self.total
        )
        if invalid_indices:
            raise PayloadIndicesOutOfRangeError(self.total, invalid_indices)
        if len(self.payloads) < self.total:
            return None

        payload = b"".join(self.payloads[i] for i in range(self.total))
        if not self.compressed:
            return payload

        return self._decompress_payload(payload)

    def _decompress_payload(self, payload: bytes) -> bytes:
        import bz2  # noqa: PLC0415
        import zlib  # noqa: PLC0415

        assert self.compressed is not None
        size = self.compressed.size
        checksum = self.compressed.checksum

        log.debug("Decompressing bz2 payload")
        try:
            payload = bz2.decompress(payload)
        except (EOFError, OSError, ValueError) as e:
            raise DecompressionError from e

        if len(payload) != size:
            raise PayloadSizeMismatchError(size, len(payload))
        checksum_actual = zlib.crc32(payload)
        if checksum_actual != checksum:
            raise PayloadChecksumMismatchError(checksum, checksum_actual)

        return payload


class A2SClientProtocol:
    """Implements the client-side protocol for A2S.

    This follows the Source format. For the Goldsource equivalent,
    see :class:`A2SGoldsourceClientProtocol`. Both variants recognize every
    payload type; only multipart header decoding differs by dialect.

    The public ``challenge`` attribute starts at ``-1`` and controls the
    challenge field of every subsequent packet created by this protocol. The
    public ``dialect`` attribute defaults to :attr:`Dialect.SOURCE`. Neither
    attribute is filtered or validated against incoming payload types.

    :param challenge:
        The initial challenge sequence to use for requests.
        This can change dynamically when receiving S2C_CHALLENGE responses.
    :param dialect:
        The multipart framing dialect to decode.

    .. versionchanged:: 1.0.0

        Added the ``dialect`` parameter.

    .. versionchanged:: 0.7.0

        Removed the ``packets_to_send()`` method.

    """

    _events: list[ClientEvent]
    _responses: dict[int, MultiPartResponse]
    _source_sizes: dict[int, int]

    def __init__(
        self,
        *,
        challenge: int = -1,
        dialect: Dialect = Dialect.SOURCE,
    ) -> None:
        """Initialize the protocol with the given challenge sequence and dialect."""
        self.challenge = challenge
        self.dialect = dialect

        self._events = []
        self._responses = {}
        self._source_sizes = {}

    def __repr__(self) -> str:
        type_ = type(self).__name__
        challenge = self.challenge
        events = len(self._events)
        return f"<{type_} {challenge=}, {events} events>"

    def receive_datagram(self, data: bytes) -> None:
        """Process a packet from the server.

        Processes one received datagram atomically and emits at most one event.
        On success, it may update ``challenge``, buffered multipart responses,
        and the event queue.

        A complete multipart response emits its event only after all parts are
        assembled and the payload is parsed successfully. The buffered response
        is removed before its event is queued. Partial parts do not produce
        events. Incoming payloads are not filtered by which request method
        created the last packet. Some servers nest a redundant simple-response
        header (``0xFFFFFFFF``) at the start of a multipart payload; after
        assembly and decompression, one such leading header is stripped before
        payload selector dispatch. Simple responses are not normalized.

        On failure, ``challenge``, every buffered multipart response, and the
        event queue are identical to their state before the call. Malformed
        framing, metadata, payloads, compression, or trailing bytes raise a
        :class:`PayloadError` subclass, never a raw :class:`EOFError` or
        :class:`ValueError`.

        .. versionchanged:: 1.0.0

            Reception is now atomic and raises specific ``PayloadError``
            subclasses. A failed datagram no longer modifies ``challenge``,
            multipart state, or the event queue.

        :raises IncompletePayloadError: The datagram or payload is truncated.
        :raises MalformedPayloadError: A payload is malformed or has trailing bytes.
        :raises UnknownPayloadHeaderError: The payload selector byte is unknown.
        :raises PayloadError: A multipart response fails validation with a
            specific subclass such as :class:`NonPositiveResponseTotalError`,
            :class:`ResponseIDMismatchError`, :class:`ResponseTotalMismatchError`,
            :class:`ResponsePartIndexRangeError`, :class:`DuplicateResponsePartError`,
            :class:`CompressionMismatchError`, :class:`PacketSizeMismatchError`,
            :class:`PayloadIndicesOutOfRangeError`, :class:`DecompressionError`,
            :class:`PayloadSizeMismatchError`, or
            :class:`PayloadChecksumMismatchError`.

        """
        log.debug("Receiving datagram: %r", data)
        reader = Reader(data)

        try:
            header = self._parse_header(reader)
            payload = reader.read()
            completed_id: int | None = None

            if isinstance(header, (MultiHeader, MultiGoldsourceHeader)):
                response, source_size = self._stage_response(header)
                log.debug("Adding payload part %d of %d", header.current + 1, header.total)
                response.add(header, payload)
                assembled = response.assemble()

                if assembled is None:
                    self._responses[header.id] = response
                    if source_size is not None:
                        self._source_sizes[header.id] = source_size
                    return

                log.debug("Successfully assembled payload")
                if assembled.startswith(b"\xff\xff\xff\xff"):
                    log.debug("Stripping nested simple header from multipart payload")
                    assembled = assembled[4:]
                payload = assembled
                completed_id = header.id

            event = self._parse_event(payload)

            if isinstance(event, ClientEventChallenge):
                self.challenge = event.challenge

            if completed_id is not None:
                self.invalidate_response(completed_id)

            log.debug("Appending event: %s", type(event).__name__)
            self._events.append(event)
        except PayloadError:
            raise
        except EOFError as e:
            raise IncompletePayloadError(_INCOMPLETE_PAYLOAD_MESSAGE) from e
        except ValueError as e:
            raise MalformedPayloadError(_malformed_payload_message(e)) from e

    def events_received(self) -> list[ClientEvent]:
        """Return and clear all events queued since the previous call.

        Events are returned in the order they were emitted. Calling this again
        without receiving new datagrams returns an empty list.
        """
        current_events, self._events = self._events, []
        return current_events

    def info(self) -> ClientPacketInfo:
        """Create an A2S_INFO packet to send to the server.

        Returns a new :class:`ClientPacketInfo` carrying the protocol's current
        ``challenge`` without altering protocol state.
        """
        return ClientPacketInfo(challenge=self.challenge)

    def players(self) -> ClientPacketPlayers:
        """Create an A2S_PLAYER packet to send to the server.

        Returns a new :class:`ClientPacketPlayers` carrying the protocol's
        current ``challenge`` without altering protocol state.
        """
        return ClientPacketPlayers(challenge=self.challenge)

    def rules(self) -> ClientPacketRules:
        """Create an A2S_RULES packet to send to the server.

        Returns a new :class:`ClientPacketRules` carrying the protocol's current
        ``challenge`` without altering protocol state.
        """
        return ClientPacketRules(challenge=self.challenge)

    def invalidate_response(self, response_id: int) -> MultiPartResponse | None:
        """Invalidate an incomplete multi-part response with the given ID.

        Removes and returns the buffered :class:`MultiPartResponse` for the
        exact ``response_id``, or returns ``None`` when none is stored. Other
        response IDs are unaffected. This should be invoked after some sort of
        timeout.

        .. versionchanged:: 1.0.0

            Renamed the ``id`` parameter to ``response_id``; positional calls
            are unchanged. Also clears any associated Source metadata.

        :param response_id: The exact raw response ID to discard.
        :returns: The removed response, or ``None`` if none was buffered.

        """
        response = self._responses.pop(response_id, None)
        self._source_sizes.pop(response_id, None)

        if response:
            log.debug("Invalidated response %d", response.id)

        return response

    def _parse_header(self, reader: Reader) -> Header:
        header_type = HeaderType(reader.read_long())
        if header_type == HeaderType.SIMPLE:
            log.debug("Parsing simple header")
            return self._parse_simple_header(reader)
        if header_type == HeaderType.MULTI:
            log.debug("Parsing multi-packet header")
            return self._parse_multi_header(reader)
        assert_never(header_type)

    def _parse_simple_header(self, reader: Reader) -> Header:
        return SimpleHeader()

    def _parse_multi_header(self, reader: Reader) -> Header:
        if self.dialect is Dialect.GOLDSOURCE:
            response_id = reader.read_ulong()
            number = reader.read_byte()
            current = number >> 4
            total = number & 0x0F
            return MultiGoldsourceHeader(id=response_id, current=current, total=total)

        # Source format
        response_id = reader.read_ulong()
        total = reader.read_byte()
        current = reader.read_byte()
        size = reader.read_ushort()  # Some games omit this field!

        if response_id & 0x80000000:
            # Our crc32() function returns an unsigned int, so we need ulong here.
            log.debug("Payload is marked as compressed")
            decompressed_size = reader.read_ulong()
            checksum = reader.read_ulong()
            compressed = Compression(size=decompressed_size, checksum=checksum)
        else:
            compressed = None

        return MultiHeader(
            id=response_id,
            current=current,
            total=total,
            size=size,
            compressed=compressed,
        )

    def _stage_response(
        self,
        header: MultiAnyHeader,
    ) -> tuple[MultiPartResponse, int | None]:
        response = self._responses.get(header.id)
        if response is not None:
            log.debug("Found previous response %d", response.id)

            if isinstance(header, MultiHeader):
                expected_size = self._source_sizes.get(header.id)
                if expected_size != header.size:
                    raise PacketSizeMismatchError(expected_size, header.size)

            staged = MultiPartResponse(
                id=response.id,
                total=response.total,
                compressed=response.compressed,
                payloads=response.payloads.copy(),
            )

            return staged, None

        log.debug("Creating new response %d", header.id)
        compressed = header.compressed if isinstance(header, MultiHeader) else None
        response = MultiPartResponse(
            id=header.id,
            total=header.total,
            compressed=compressed,
        )
        source_size = header.size if isinstance(header, MultiHeader) else None

        return response, source_size

    def _parse_event(self, data: bytes) -> ClientEvent:
        reader = Reader(data)

        header = reader.read_byte()

        if header == 0x41:  # S2C_CHALLENGE
            log.debug("Parsing S2C_CHALLENGE payload")
            return ClientEventChallenge.from_reader(reader)
        if header == 0x49:  # A2S_INFO
            log.debug("Parsing A2S_INFO payload")
            return ClientEventInfo.from_reader(reader)
        if header == 0x6D:  # Goldsource A2S_INFO
            log.debug("Parsing Goldsource A2S_INFO payload")
            return ClientEventGoldsourceInfo.from_reader(reader)
        if header == 0x44:  # A2S_PLAYER
            log.debug("Parsing A2S_PLAYER payload")
            return ClientEventPlayers.from_reader(reader)
        if header == 0x45:  # A2S_RULES
            log.debug("Parsing A2S_RULES payload")
            return ClientEventRules.from_reader(reader)

        raise UnknownPayloadHeaderError(header)


class A2SGoldsourceClientProtocol(A2SClientProtocol):
    """The Goldsource variant of the A2S client protocol used by older games.

    Pins ``dialect=Dialect.GOLDSOURCE``, decoding Goldsource multipart headers
    where the high nibble is the zero-based current index and the low nibble is
    the total. It otherwise shares the Source protocol's payload parsing,
    validation, atomic reception, and event queue semantics.

    .. versionchanged:: 1.0.0

        Pins the ``GOLDSOURCE`` dialect instead of overriding multipart decoding.
        Goldsource multipart indices are now decoded from the high and low
        nibbles.

    .. versionchanged:: 0.2.0

        Renamed to A2SGoldsourceClientProtocol from A2SClientGoldsourceProtocol.

    """

    def __init__(self, *, challenge: int = -1) -> None:
        """Initialize the Goldsource protocol with the given challenge sequence."""
        super().__init__(challenge=challenge, dialect=Dialect.GOLDSOURCE)
