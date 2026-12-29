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


class Dialect(_EnumReprMixin, StrEnum):
    """The multipart framing dialect used by a protocol.

    .. versionadded:: 0.8.0

    """

    SOURCE = "source"
    """Source framing."""
    GOLDSOURCE = "goldsource"
    """Goldsource framing."""


@dataclass(kw_only=True, slots=True)
class MultiPartResponse:
    """A multi-part response waiting to be assembled.

    .. versionchanged:: 0.2.0

        Removed the ``current`` attribute.

    """

    id: int
    """Unique number assigned by server per answer."""
    total: int
    """The total number of packets in the response."""
    compressed: Compression | None
    """An optional compression header. Mostly present in ~2006-era engines."""
    payloads: dict[int, bytes] = field(default_factory=dict)
    """A sequenced mapping of payloads to be assembled."""

    def add(self, header: MultiAnyHeader, payload: bytes) -> None:
        """Add a payload with the given header to the response.

        :raises PayloadError: The data is malformed.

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

        :raises PayloadError: The data is malformed.

        """
        if self.total <= 0:
            raise NonPositiveResponseTotalError(self.total)
        if any(
            not isinstance(index, int) or not 0 <= index < self.total for index in self.payloads
        ):
            raise PayloadIndicesOutOfRangeError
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
    see :class:`A2SGoldsourceClientProtocol`.

    :param challenge:
        The challenge sequence to use for requests.
        This can change dynamically when receiving S2C_CHALLENGE responses.
    :param dialect:
        The multipart framing dialect to decode.

    .. versionchanged:: 0.8.0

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

        :raises PayloadError: The data is malformed.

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
            raise IncompletePayloadError from e
        except ValueError as e:
            raise MalformedPayloadError from e

    def events_received(self) -> list[ClientEvent]:
        """Return a list of events received since this last call."""
        current_events, self._events = self._events, []
        return current_events

    def info(self) -> ClientPacketInfo:
        """Create an A2S_INFO packet to send to the server."""
        return ClientPacketInfo(challenge=self.challenge)

    def players(self) -> ClientPacketPlayers:
        """Create an A2S_PLAYER packet to send to the server."""
        return ClientPacketPlayers(challenge=self.challenge)

    def rules(self) -> ClientPacketRules:
        """Create an A2S_RULES packet to send to the server."""
        return ClientPacketRules(challenge=self.challenge)

    def invalidate_response(self, response_id: int) -> MultiPartResponse | None:
        """Invalidate an incomplete multi-part response with the given ID.

        This should be invoked after some sort of timeout.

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

    .. versionchanged:: 0.8.0

        Pins the ``GOLDSOURCE`` dialect instead of overriding multipart decoding.

    .. versionchanged:: 0.2.0

        Renamed to A2SGoldsourceClientProtocol from A2SClientGoldsourceProtocol.

    """

    def __init__(self, *, challenge: int = -1) -> None:
        """Initialize the Goldsource protocol with the given challenge sequence."""
        super().__init__(challenge=challenge, dialect=Dialect.GOLDSOURCE)
