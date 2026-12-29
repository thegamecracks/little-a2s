"""Parsing and models for Arma 3 server rules."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import IntFlag
from typing import Self

from little_a2s.errors import (
    ChunkTotalMismatchError,
    DifficultyRangeError,
    DuplicateChunkError,
    IncompleteEscapeSequenceError,
    MissingArma3ChunksError,
    NoArma3ChunksError,
    SteamIDLengthError,
    UnknownEscapeSequenceError,
    UnsupportedArma3VersionError,
)
from little_a2s.events import ClientEventRules
from little_a2s.reader import Reader, _ensure_eof


@dataclass(kw_only=True, slots=True)
class Arma3Rules:
    """A deserialized set of rules, mods, and signatures for Arma 3.

    This also supports similar Real Virtuality games like DayZ.

    Reference: https://community.bistudio.com/wiki/Arma_3:_ServerBrowserProtocol3

    .. versionadded:: 0.3.0

    .. versionchanged:: 0.7.1

        Fixed handling DayZ payloads with :meth:`from_rules()`.

        If the rules mapping version is 2, the difficulty will always
        be set to ``Arma3Difficulty.from_int(0)``.

    """

    version: int
    """The version of this protocol."""
    overflow: int
    """General flags (overflow flags)."""
    dlc: Arma3DLC
    """A set of DLC flags indicated by the server.

    Some bits may be set that aren't part of this flag's members, up to 0xFFFF.

    """
    difficulty: Arma3Difficulty
    """The difficulty options defined by the server."""
    dlc_hashes: Sequence[int]
    """A list of hashes for each DLC flag set, in order."""
    mods: Sequence[Arma3Mod]
    """A list of mods that are required by the server, including CDLC."""
    signatures: Sequence[str]
    """A list of key filenames loaded on the server, not including the .bikey suffix."""
    description: str | None = None
    """The DayZ server description, if included in a version 2 payload."""

    @classmethod
    def from_rules(cls, rules: Mapping[bytes, bytes] | ClientEventRules) -> Self:
        """Parse this class from a rules mapping.

        :raises EOFError: Not enough bytes could be read.
        :raises ValueError: The data is malformed.

        """
        if isinstance(rules, ClientEventRules):
            rules = rules.rules

        data = cls._assemble_rules(rules)
        data = cls._translate_escapes(data)
        reader = Reader(data)

        version = reader.read_byte()
        overflow = reader.read_byte()

        if version == 2:
            # https://community.bistudio.com/wiki/Arma_3:_ServerBrowserProtocol2
            # Below works for DayZ, but it doesn't conform to the wiki
            # which says there's meant to be two bytes for difficulty...
            dlc = Arma3DLC(reader.read_ushort())
            difficulty = Arma3Difficulty.from_int(0)
        elif version == 3:
            dlc = Arma3DLC(reader.read_ushort())
            difficulty = Arma3Difficulty.from_int(reader.read_ushort())
        else:
            raise UnsupportedArma3VersionError(version)

        dlc_hashes = [reader.read_ulong() for _ in range(dlc.bit_count())]

        n_mods = reader.read_byte()
        mods = [Arma3Mod.from_reader(reader) for _ in range(n_mods)]

        n_signatures = reader.read_byte()
        signatures = [reader.read_varchar1().decode(errors="replace") for _ in range(n_signatures)]

        if version == 2:
            description = _parse_dayz_description(reader)
        else:
            _ensure_eof(reader)
            description = None

        return cls(
            version=version,
            overflow=overflow,
            dlc=dlc,
            difficulty=difficulty,
            dlc_hashes=dlc_hashes,
            mods=mods,
            signatures=signatures,
            description=description,
        )

    @staticmethod
    def _assemble_rules(rules: Mapping[bytes, bytes]) -> bytes:
        # Real Virtuality stores the payload in chunks of 125 bytes,
        # ordered and enumerated.
        chunks: dict[int, bytes] = {}
        final: int | None = None

        for k, v in rules.items():
            if len(k) != 2:
                continue

            current, total = k
            if final is None:
                final = total
            elif total != final:
                raise ChunkTotalMismatchError(final, total)
            if current in chunks:
                raise DuplicateChunkError(current)
            chunks[current] = v

        if final is None or final < 1:
            raise NoArma3ChunksError
        if set(chunks) != set(range(1, final + 1)):
            raise MissingArma3ChunksError

        return b"".join(chunks[index] for index in range(1, final + 1))

    @staticmethod
    def _translate_escapes(data: bytes) -> bytes:
        result = bytearray()
        index = 0
        length = len(data)

        while index < length:
            byte = data[index]
            if byte != 0x01:
                result.append(byte)
                index += 1
                continue

            if index + 1 >= length:
                raise IncompleteEscapeSequenceError

            escaped = data[index + 1]
            if escaped == 0x01:
                result.append(0x01)
            elif escaped == 0x02:
                result.append(0x00)
            elif escaped == 0x03:
                result.append(0xFF)
            else:
                raise UnknownEscapeSequenceError(escaped)
            index += 2

        return bytes(result)


class Arma3DLC(IntFlag):
    """A set of DLC flags indicated by the server.

    Some bits may be set that aren't part of this flag's members, up to 0xFFFF.

    .. versionadded:: 0.3.0

    """

    KART = 0x1
    MARKSMEN = 0x2
    HELI = 0x4
    CURATOR = 0x8
    EXPANSION = 0x10
    JETS = 0x20
    ORANGE = 0x40  # Laws of War
    ARGO = 0x80
    TACOPS = 0x100
    TANKS = 0x200
    CONTACT = 0x400  # Contact platform
    ENOCH = 0x800  # Contact DLC
    ART_OF_WAR = 0x1000


@dataclass(kw_only=True, slots=True, frozen=True)
class Arma3Difficulty:
    """The difficulty options defined by the server.

    .. versionadded:: 0.3.0

    """

    difficulty: int
    """The difficulty level, usually between 0-3."""
    skill: int
    """The AI skill level, usually between 0-3."""
    advanced_flight_model: bool
    """Indicates if Advanced Flight Model is enabled."""
    third_person_view: bool
    """Indicates if third-person view is enabled."""
    weapon_crosshair: bool
    """Indicates if the weapon crosshair is enabled."""

    @classmethod
    def from_int(cls, n: int) -> Self:
        """Parse this class from a 16-bit unsigned integer."""
        if not 0 <= n <= 0xFFFF:
            raise DifficultyRangeError(n)

        return cls(
            difficulty=n & 0b111,
            skill=n >> 3 & 0b111,
            advanced_flight_model=bool(n >> 6 & 0b1),
            third_person_view=bool(n >> 7 & 0b1),
            weapon_crosshair=bool(n >> 8 & 0b1),
        )


@dataclass(kw_only=True, slots=True, frozen=True)
class Arma3Mod:
    """A mod required by the server.

    .. versionadded:: 0.3.0

    """

    hash: int
    """The 32-bit hash of that mod."""
    dlc: bool
    """Indicates if this is a DLC mod."""
    steam_id: int
    """The workshop ID of the mod, or app ID if it is DLC."""
    name: str
    """The name of the mod. Usually omitted for DLC."""

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader.

        :raises EOFError: Not enough bytes could be read.
        :raises ValueError: The data is malformed.

        """
        hash_ = reader.read_ulong()

        length_byte = reader.read_byte()
        dlc = bool(length_byte & 0x10)
        length = length_byte & 0x0F
        if not 1 <= length <= 8:
            raise SteamIDLengthError(length)
        steam_id = int.from_bytes(reader.read(length), "little")
        name = reader.read_varchar1().decode(errors="replace")

        return cls(
            hash=hash_,
            dlc=dlc,
            steam_id=steam_id,
            name=name,
        )


def _parse_dayz_description(reader: Reader) -> str | None:
    """Parse the optional DayZ server description following v2 signatures."""
    try:
        length = reader.read_byte()
    except EOFError:
        return None

    description = reader.read(length).decode(errors="replace")
    _ensure_eof(reader)

    return description
