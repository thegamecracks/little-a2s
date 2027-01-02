"""Sans-I/O protocol state machine for A2S queries."""

import logging
from enum import StrEnum
from typing import Protocol, assert_never

from little_a2s._enums import EnumReprMixin
from little_a2s.errors import (
    IncompletePayloadError,
    MalformedPayloadError,
    PayloadError,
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
from little_a2s.multipart import MultiPartResponse, _MultipartBuffer
from little_a2s.packets import (
    ClientPacketInfo,
    ClientPacketPlayers,
    ClientPacketRules,
)
from little_a2s.reader import Reader

__all__ = (
    "A2SClientProtocol",
    "A2SClientProtocolLike",
    "A2SGoldsourceClientProtocol",
    "Dialect",
    "MultiPartResponse",  # backwards compatibility
)

log = logging.getLogger(__name__)

_INCOMPLETE_PAYLOAD_MESSAGE = "Server sent incomplete A2S payload"


def _malformed_payload_message(cause: Exception) -> str:
    detail = str(cause)
    detail = type(cause).__name__ if not detail else detail[0].lower() + detail[1:]
    return f"Server sent malformed A2S payload: {detail}"


class Dialect(EnumReprMixin, StrEnum):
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


class A2SClientProtocolLike(Protocol):
    """The structural interface required by the A2S clients.

    A protocol implementation parses datagrams for one server address and
    creates request packets using its current challenge. The clients rely only
    on this interface, so a game-specific implementation can be plugged in
    through ``protocol_factory`` without subclassing
    :class:`A2SClientProtocol`.

    .. versionadded:: 1.0.0

    """

    def receive_datagram(self, data: bytes) -> None:
        """Process a packet from the server."""
        ...

    def events_received(self) -> list[ClientEvent]:
        """Return and clear all events queued since the previous call."""
        ...

    def info(self) -> ClientPacketInfo:
        """Create an A2S_INFO packet from the current challenge."""
        ...

    def players(self) -> ClientPacketPlayers:
        """Create an A2S_PLAYER packet from the current challenge."""
        ...

    def rules(self) -> ClientPacketRules:
        """Create an A2S_RULES packet from the current challenge."""
        ...


class A2SClientProtocol:
    """Implements the client-side protocol for A2S.

    This follows the Source format. For the Goldsource equivalent,
    see :class:`A2SGoldsourceClientProtocol`.

    For how framing, assembly, and atomic reception fit together, see
    :doc:`/explanation/about-protocol-processing`. For the exact state-machine
    contract, see :doc:`/reference/protocol-behaviour`.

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
        self._multipart = _MultipartBuffer()

    def __repr__(self) -> str:
        type_ = type(self).__name__
        challenge = self.challenge
        events = len(self._events)
        return f"<{type_} {challenge=}, {events} events>"

    def receive_datagram(self, data: bytes) -> None:
        """Process a packet from the server.

        If you're debugging malformed responses, buffered parts, or protocol state,
        see :doc:`/explanation/about-protocol-processing`. For the atomicity, event
        queueing, and validation contract, see :doc:`/reference/protocol-behaviour`.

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

            if isinstance(header, (MultiHeader, MultiGoldsourceHeader)):
                event = self._multipart.receive_part(
                    header,
                    payload,
                    self._parse_multipart_payload,
                )
                if event is None:
                    return
            else:
                event = self._parse_event(payload)

            if isinstance(event, ClientEventChallenge):
                self.challenge = event.challenge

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

        See :doc:`/reference/protocol-behaviour` for the buffered state it clears.

        .. versionchanged:: 1.0.0

            Renamed the ``id`` parameter to ``response_id``; positional calls
            are unchanged. Also clears any associated Source metadata.

        :param response_id: The exact raw response ID to discard.
        :returns: The removed response, or ``None`` if none was buffered.
        """
        return self._multipart.invalidate(response_id)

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

    def _parse_multipart_payload(self, payload: bytes) -> ClientEvent:
        if payload.startswith(b"\xff\xff\xff\xff"):
            log.debug("Stripping nested simple header from multipart payload")
            payload = payload[4:]

        return self._parse_event(payload)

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

    Pins ``dialect=Dialect.GOLDSOURCE`` and otherwise shares the Source protocol's
    payload parsing, validation, atomic reception, and event queue semantics. See
    :doc:`/explanation/about-protocol-processing` for the framing differences.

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
