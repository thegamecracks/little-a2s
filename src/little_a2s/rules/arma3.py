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

    Instances are keyword-only and slotted but mutable. The collection fields
    are annotated as :class:`~collections.abc.Sequence` and retain the backing
    collection supplied to the constructor without copying. Manually
    constructing this class performs no validation; payloads are validated by
    :meth:`from_rules`.

    Reference: https://community.bistudio.com/wiki/Arma_3:_ServerBrowserProtocol3

    .. versionadded:: 0.3.0

    .. versionchanged:: 0.7.1

        Fixed handling DayZ payloads with :meth:`from_rules()`.

        If the rules mapping version is 2, the difficulty will always
        be set to ``Arma3Difficulty.from_int(0)``.

    .. versionchanged:: 1.0.0

        Added the optional :attr:`description` field for DayZ version 2
        payloads and stricter validation with specific ``ValueError``
        subclasses. The class is now slotted and its collection fields are
        annotated as :class:`~collections.abc.Sequence`.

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
    """The optional DayZ server description from a version 2 payload.

    This is ``None`` when no description is present or when the payload version
    is 3. A version 2 description is a ``read_varchar1()`` byte string decoded
    as UTF-8 with replacement and must consume all bytes remaining after the
    signatures.

    .. versionadded:: 1.0.0

    """

    @classmethod
    def from_rules(cls, rules: Mapping[bytes, bytes] | ClientEventRules) -> Self:
        """Parse this class from a rules mapping.

        Passing a :class:`ClientEventRules` uses its ``rules`` mapping. Mapping
        keys and values are consumed as raw bytes without UTF-8 decoding.

        Entries whose keys are not exactly two bytes are ignored. Two-byte keys
        are one-based ``(current, final)`` chunks collected independently of
        mapping order. Assembly requires every index from 1 through ``final``
        to appear exactly once with ``final >= 1`` and concatenates their
        values in ascending index order.

        After concatenation, escape sequences are translated in a single
        left-to-right pass: ``01 01`` becomes ``01``, ``01 02`` becomes ``00``,
        and ``01 03`` becomes ``FF``. Other bytes pass through unchanged, while
        an incomplete or unknown escape sequence is malformed.

        The payload supports versions 2 and 3. Version 2 reads a 16-bit DLC
        flag and forces the difficulty to ``Arma3Difficulty.from_int(0)``;
        version 3 reads a 16-bit DLC flag followed by a 16-bit difficulty
        decoded with :meth:`Arma3Difficulty.from_int`. One 32-bit hash is read
        for each set DLC bit, including bits without an :class:`Arma3DLC`
        member. A mod count and that many mod records follow (see
        :meth:`Arma3Mod.from_reader`), then a signature count and that many
        variable-length signatures. Mod names and signatures are decoded as
        UTF-8 with replacement; zero mods and zero signatures are valid.

        After all signatures, version 2 payloads may contain an optional DayZ
        description: no remaining bytes produce ``description=None``, otherwise
        a single ``read_varchar1()`` byte string is decoded as UTF-8 with
        replacement and must consume all remaining bytes. A short description
        body raises :class:`EOFError`; bytes left after the description are
        malformed. Version 3 payloads always set ``description=None`` and reject
        any trailing bytes.

        As a top-level parser seam, this method rejects trailing data after
        parsing all fields. Truncated data raises :class:`EOFError`; malformed
        data raises a :class:`ValueError` subclass.

        :raises EOFError: Not enough bytes could be read, including a short
            DayZ description body.
        :raises ChunkTotalMismatchError: Two chunks declared different totals.
        :raises DuplicateChunkError: A chunk index appeared more than once.
        :raises NoArma3ChunksError: No two-byte chunk entries were present.
        :raises MissingArma3ChunksError: One or more expected chunk indices
            were absent or out of range.
        :raises IncompleteEscapeSequenceError: An escape sequence ended in the
            middle of the data.
        :raises UnknownEscapeSequenceError: An escape sequence used an unknown
            escaped byte.
        :raises UnsupportedArma3VersionError: The payload version was not 2 or
            3.
        :raises SteamIDLengthError: A mod Steam ID length was outside 1 through
            8.
        :raises UnexpectedTrailingDataError: Unread bytes followed the parsed
            payload.
        :raises ValueError: The payload was otherwise malformed.

        .. versionchanged:: 1.0.0

            Added optional DayZ version 2 descriptions and stricter validation
            of chunks, escapes, versions, mod lengths, and trailing data using
            the specific exceptions listed above.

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

    This is an :class:`~enum.IntFlag` with the members below. Some bits may be
    set that aren't part of this flag's members, up to 0xFFFF, and such unknown
    bits remain present in the flag value.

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

    Instances are keyword-only, slotted, and frozen value objects, so fields
    cannot be reassigned and instances are hashable when all field values are
    hashable. Manual construction performs no validation; use :meth:`from_int`
    to decode the 16-bit difficulty integer from a payload.

    .. versionadded:: 0.3.0

    .. versionchanged:: 1.0.0

        Instances are now slotted and frozen, and :meth:`from_int` accepts the
        full 16-bit range including ``0xFFFF`` and raises
        :class:`DifficultyRangeError` for out-of-range values.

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
        """Parse this class from a 16-bit unsigned integer.

        Accepts ``0 <= n <= 0xFFFF`` and decodes ``difficulty`` from bits 0..2,
        ``skill`` from bits 3..5, ``advanced_flight_model`` from bit 6,
        ``third_person_view`` from bit 7, and ``weapon_crosshair`` from bit 8.
        Higher bits within the 16-bit input are ignored.

        :raises DifficultyRangeError: The value was outside ``0..0xFFFF``.

        .. versionchanged:: 1.0.0

            Accepts ``0xFFFF`` and raises :class:`DifficultyRangeError` instead
            of an assertion failure for out-of-range values.

        """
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

    Instances are keyword-only, slotted, and frozen value objects, so fields
    cannot be reassigned and instances are hashable when all field values are
    hashable. Manual construction performs no validation; payload records are
    parsed by :meth:`from_reader`.

    .. versionadded:: 0.3.0

    .. versionchanged:: 1.0.0

        Instances are now slotted and frozen, and :meth:`from_reader` validates
        Steam ID lengths and decodes names as UTF-8 with replacement.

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

        This nested record helper consumes exactly one mod record and leaves
        any enclosing fields for the caller; it does not check for trailing
        data. The record contains a 32-bit ``hash``, a length byte whose bit
        ``0x10`` is the ``dlc`` flag and whose low nibble is the Steam ID
        length, a Steam ID stored as an unsigned little-endian integer of that
        length, and a ``read_varchar1()`` name decoded as UTF-8 with
        replacement. Only bit ``0x10`` and the low nibble are defined.

        :raises EOFError: Not enough bytes could be read.
        :raises SteamIDLengthError: The Steam ID length nibble was outside
            1 through 8.

        .. versionchanged:: 1.0.0

            Validates the Steam ID length with :class:`SteamIDLengthError` and
            decodes names as UTF-8 with replacement.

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
