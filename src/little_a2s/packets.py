"""Packets sent by A2S clients."""

from dataclasses import dataclass, field

__all__ = (
    "ClientPacket",
    "ClientPacketInfo",
    "ClientPacketPlayers",
    "ClientPacketRules",
    "Packet",
)


@dataclass(kw_only=True, slots=True, frozen=True)
class Packet:
    """The base class of all A2S packets.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientPacket(Packet):
    """An A2S packet sent by the client.

    This class and its subclasses can be coerced into byte streams by passing
    them to :class:`bytes() <bytes>`, for example ``bytes(packet)``. The byte
    representation is
    ``header + payload + challenge.to_bytes(4, "little", signed=True)``. A
    challenge outside the signed 32-bit range raises :class:`OverflowError`.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    header: bytes
    """The header bytes of the request."""
    payload: bytes
    """The payload bytes of the request."""
    challenge: int
    """The signed 32-bit challenge number last given by the server."""

    def __bytes__(self) -> bytes:
        challenge = self.challenge.to_bytes(4, "little", signed=True)
        return b"".join((self.header, self.payload, challenge))


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientPacketInfo(ClientPacket):
    """An A2S_INFO packet sent by the client.

    Uses the fixed header ``ff ff ff ff 54`` and payload
    ``Source Engine Query`` followed by a null byte. Only ``challenge`` may be
    passed at construction; it defaults to ``-1``.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    header: bytes = field(default=b"\xff\xff\xff\xff\x54", init=False)
    payload: bytes = field(default=b"Source Engine Query\x00", init=False)
    challenge: int = -1


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientPacketPlayers(ClientPacket):
    """An A2S_PLAYER packet sent by the client.

    Uses the fixed header ``ff ff ff ff 55`` and an empty payload. Only
    ``challenge`` may be passed at construction; it defaults to ``-1``.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    header: bytes = field(default=b"\xff\xff\xff\xff\x55", init=False)
    payload: bytes = field(default=b"", init=False)
    challenge: int = -1


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientPacketRules(ClientPacket):
    """An A2S_RULES packet sent by the client.

    Uses the fixed header ``ff ff ff ff 56`` and an empty payload. Only
    ``challenge`` may be passed at construction; it defaults to ``-1``.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    header: bytes = field(default=b"\xff\xff\xff\xff\x56", init=False)
    payload: bytes = field(default=b"", init=False)
    challenge: int = -1
