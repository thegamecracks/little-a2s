"""Events and data models representing decoded A2S responses."""

from collections.abc import (
    Callable,
    Generator,
    ItemsView,
    Iterator,
    KeysView,
    Mapping,
    Sequence,
    ValuesView,
)
from dataclasses import dataclass
from enum import IntEnum
from typing import (
    TYPE_CHECKING,
    Self,
    SupportsIndex,
    TypeVar,
    overload,
)

from little_a2s._enums import EnumReprMixin
from little_a2s.errors import (
    UnknownEnumValueError,
    UnknownExtraDataFlagError,
    UnknownModPresenceError,
)
from little_a2s.reader import Reader

if not TYPE_CHECKING:

    def override(func: Callable[..., object]) -> Callable[..., object]:
        """No-op decorator used when type checking is disabled."""
        return func


if TYPE_CHECKING:
    from typing_extensions import override

__all__ = (
    "VAC",
    "ClientEvent",
    "ClientEventChallenge",
    "ClientEventGoldsourceInfo",
    "ClientEventInfo",
    "ClientEventPlayers",
    "ClientEventRules",
    "Environment",
    "Event",
    "ExtraInfo",
    "GoldsourceMod",
    "GoldsourceModDLL",
    "GoldsourceModType",
    "Player",
    "ServerType",
    "Visibility",
)

_EnumT = TypeVar("_EnumT", bound=IntEnum)


def _read_enum(reader: Reader, enum_cls: type[_EnumT]) -> _EnumT:
    value = reader.read_byte()
    try:
        return enum_cls(value)
    except ValueError:
        raise UnknownEnumValueError.from_enum(enum_cls, value) from None


def _read_ascii_case_insensitive_enum(reader: Reader, enum_cls: type[_EnumT]) -> _EnumT:
    """Read a single-byte ASCII enum, folding uppercase letters to lowercase.

    GoldSource legacy A2S_INFO servers send uppercase server type and
    environment letters such as ``D`` (dedicated) and ``L`` (Linux). Valve's
    obsolete GoldSource response table documents the uppercase form, and the
    malformed-response corpus includes nine Counter-Strike servers sending it.
    Fold only ASCII ``A``-``Z`` to ``a``-``z`` so other unknown bytes remain
    invalid and report their original wire value.
    """
    value = reader.read_byte()
    folded = value | 0x20 if ord("A") <= value <= ord("Z") else value
    try:
        return enum_cls(folded)
    except ValueError:
        raise UnknownEnumValueError.from_enum(enum_cls, value) from None


# ClientEventInfo types
class ServerType(EnumReprMixin, IntEnum):
    """Indicates the type of server."""

    DEDICATED = ord("d")
    LISTEN = ord("l")
    RELAY = ord("p")


class Environment(EnumReprMixin, IntEnum):
    """Indicates the operating system of the server."""

    LINUX = ord("l")
    WINDOWS = ord("w")
    MACOS_M = ord("m")  # Ergh, can this be combined?
    MACOS_O = ord("o")


class Visibility(EnumReprMixin, IntEnum):
    """Indicates whether the server requires a password."""

    PUBLIC = 0
    PRIVATE = 1


class VAC(EnumReprMixin, IntEnum):
    """Specifies whether the server uses Valve Anti Cheat."""

    INSECURE = 0
    SECURE = 1


@dataclass(kw_only=True, slots=True, frozen=True)
class ExtraInfo:
    """Extra data included with an A2S_INFO response.

    Keyword-only, slotted, and frozen. Fields not selected by the EDF flag are
    ``None``.

    .. versionchanged:: 1.0.0

        Made slotted and frozen. Unknown EDF flags now raise
        ``UnknownExtraDataFlagError``.

    """

    port: int | None = None
    """The server's game port number."""
    steam_id: int | None = None
    """The server's steam ID."""
    spectator_port: int | None = None
    """The spectator port number for SourceTV."""
    spectator_name: str | None = None
    """The name of the spectator server for SourceTV."""
    keywords: str | None = None
    """Tags that describe the game according to the server."""
    game_id: int | None = None
    """The server's game ID."""

    @classmethod
    def from_reader(cls, reader: Reader, flag: int) -> Self:
        """Parse this class from a reader.

        Reads the fields selected by the EDF flag in this order:
        ``port``, ``steam_id``, ``spectator_port`` and ``spectator_name``,
        ``keywords``, then ``game_id``. Bits outside ``0xF1`` are malformed.

        As a nested helper, this consumes only its own fields and does not
        reject trailing data.

        .. versionchanged:: 1.0.0

            Unknown EDF bits now raise ``UnknownExtraDataFlagError``.

        :param reader: The reader to consume.
        :param flag: The Extra Data Flag (EDF) indicating which fields are included.
        :raises EOFError: The record is truncated.
        :raises UnknownExtraDataFlagError: The flag contains unknown bits.

        """
        if flag & ~0xF1:
            raise UnknownExtraDataFlagError(flag)

        port = reader.read_ushort() if flag & 0x80 else None
        steam_id = reader.read_uint64() if flag & 0x10 else None
        if flag & 0x40:
            spectator_port = reader.read_ushort()
            spectator_name = reader.read_null_utf8()
        else:
            spectator_port = None
            spectator_name = None

        keywords = reader.read_null_utf8() if flag & 0x20 else None
        game_id = reader.read_uint64() if flag & 0x01 else None

        return cls(
            port=port,
            steam_id=steam_id,
            spectator_port=spectator_port,
            spectator_name=spectator_name,
            keywords=keywords,
            game_id=game_id,
        )


# ClientEventGoldsourceInfo types
class GoldsourceModType(EnumReprMixin, IntEnum):
    """Indicates the type of mod for :class:`GoldsourceMod`."""

    SINGLE_AND_MULTIPLAYER = 0
    MULTIPLAYER_ONLY = 1


class GoldsourceModDLL(EnumReprMixin, IntEnum):
    """Indicates whether a :class:`GoldsourceMod` uses its own DLL."""

    NATIVE = 0
    """This mod uses the Half-Life DLL."""

    EXTENSION = 1
    """This mod provides its own DLL."""


@dataclass(kw_only=True, slots=True, frozen=True)
class GoldsourceMod:
    """Information about the Goldsource mod, if the game is a mod.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    link: str
    """URL to mod website. May be empty."""
    download_link: str
    """URL to download the mod. May be empty."""
    version: int
    """Version of mod installed on server."""
    size: int
    """Space (in bytes) the mod takes up."""
    type: GoldsourceModType
    """Indicates the type of mod."""
    dll: GoldsourceModDLL
    """Indicates whether the mod uses its own DLL."""

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader.

        Consumes the mod record fields, leaving any enclosing fields for the
        caller; trailing data is not checked here.

        :raises EOFError: The record is truncated.
        :raises ValueError: An enum value is unknown.

        """
        link = reader.read_null_utf8()
        download_link = reader.read_null_utf8()
        reader.read_null()
        version = reader.read_ulong()
        size = reader.read_ulong()
        mod_type = _read_enum(reader, GoldsourceModType)
        dll = _read_enum(reader, GoldsourceModDLL)

        return cls(
            link=link,
            download_link=download_link,
            version=version,
            size=size,
            type=mod_type,
            dll=dll,
        )


# ClientEventPlayer types
@dataclass(kw_only=True, slots=True, frozen=True)
class Player:
    """A player returned in the A2S_PLAYER response.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    index: int
    """Index of player."""
    name: str
    """Name of the player."""
    score: int
    """Player's score, such as kills."""
    duration: float
    """Time (in seconds) player has been connected to the server."""


# Event types
class Event:
    """The base class for all A2S protocol events.

    A slotted marker base class, not a dataclass.

    .. versionchanged:: 1.0.0

        Changed from a dataclass to a plain slotted marker base class.

    """

    __slots__ = ()


class ClientEvent(Event):
    """An A2S client protocol event.

    A slotted marker base class, not a dataclass. Concrete client events provide
    ``from_reader()`` classmethods; this base class has none.

    .. versionchanged:: 1.0.0

        Changed from a dataclass to a plain slotted marker base class.

    """

    __slots__ = ()


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientEventInfo(ClientEvent):
    """An A2S_INFO client protocol event.

    This follows the Source format. For the Goldsource equivalent,
    see :class:`ClientEventGoldsourceInfo`.

    Keyword-only, slotted, and frozen. Manual construction performs no extra
    domain validation.

    .. versionchanged:: 1.0.0

        Made slotted and frozen. Wire parsing now rejects unknown EDF flags,
        enum values, and trailing bytes.

    """

    protocol: int
    """Protocol version used by the server."""
    name: str
    """Name of the server."""
    map: str
    """Map the server has currently loaded."""
    folder: str
    """Name of the folder containing the game files."""
    game: str
    """Full name of the game."""
    id: int
    """Steam Application ID of game."""
    players: int
    """Number of players on the server."""
    max_players: int
    """Maximum number of players the server reports it can hold."""
    bots: int
    """Number of bots on the server. """
    type: ServerType
    """Indicates the type of server."""
    environment: Environment
    """Indicates the operating system of the server."""
    visibility: Visibility
    """Indicates whether the server requires a password."""
    vac: VAC
    """Specifies whether the server uses Valve Anti Cheat."""
    version: str
    """Version of the game installed on the server."""
    extra: ExtraInfo | None
    """Extra data included with the response."""

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader.

        Consumes a complete Source INFO payload after the selector byte. If no
        bytes remain after ``version``, ``extra`` is ``None``. Otherwise, it
        reads one EDF flag byte and its selected fields.

        The reader must be at EOF afterward; trailing bytes are rejected.

        :raises EOFError: The payload is truncated.
        :raises ValueError: An enum value, EDF flag, or trailing byte is invalid.

        """
        protocol = reader.read_byte()
        name = reader.read_null_utf8()
        map_name = reader.read_null_utf8()
        folder = reader.read_null_utf8()
        game = reader.read_null_utf8()
        app_id = reader.read_ushort()
        players = reader.read_byte()
        max_players = reader.read_byte()
        bots = reader.read_byte()
        server_type = _read_enum(reader, ServerType)
        environment = _read_enum(reader, Environment)
        visibility = _read_enum(reader, Visibility)
        vac = _read_enum(reader, VAC)
        # Extra data will be here for The Ship
        version = reader.read_null_utf8()

        try:
            extra_flag = reader.read_byte()
        except EOFError:
            extra = None
        else:
            extra = ExtraInfo.from_reader(reader, extra_flag)

        reader.ensure_eof()

        return cls(
            protocol=protocol,
            name=name,
            map=map_name,
            folder=folder,
            game=game,
            id=app_id,
            players=players,
            max_players=max_players,
            bots=bots,
            type=server_type,
            environment=environment,
            visibility=visibility,
            vac=vac,
            version=version,
            extra=extra,
        )


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientEventGoldsourceInfo(ClientEvent):
    """An A2S_INFO Goldsource client protocol event.

    Keyword-only, slotted, and frozen. Manual construction performs no extra
    domain validation.

    .. versionchanged:: 1.0.0

        Made slotted and frozen. Wire parsing now rejects unknown enum values,
        mod presence values other than 0 or 1, and trailing bytes.

    """

    address: str
    """IP address and port of the server."""
    name: str
    """Name of the server."""
    map: str
    """Map the server has currently loaded."""
    folder: str
    """Name of the folder containing the game files."""
    game: str
    """Full name of the game."""
    players: int
    """Number of players on the server."""
    max_players: int
    """Maximum number of players the server reports it can hold."""
    protocol: int
    """Protocol version used by the server."""
    type: ServerType
    """Indicates the type of server."""
    environment: Environment
    """Indicates the operating system of the server."""
    visibility: Visibility
    """Indicates whether the server requires a password."""
    mod: GoldsourceMod | None
    """Information about the Goldsource mod, if the game is a mod."""
    vac: VAC
    """Specifies whether the server uses Valve Anti Cheat."""
    bots: int
    """Number of bots on the server. """

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader.

        Consumes a complete Goldsource INFO payload after the selector byte,
        including an optional mod record. Legacy GoldSource servers may send
        uppercase ASCII server type and environment bytes (for example ``D``
        and ``L``); those are folded to the existing lowercase enum values.
        Other unknown enum bytes remain invalid.

        The reader must be at EOF afterward; trailing bytes are rejected.

        :raises EOFError: The payload is truncated.
        :raises ValueError: An enum value, mod presence byte, or trailing byte
            is invalid.

        """
        address = reader.read_null_utf8()
        name = reader.read_null_utf8()
        map_name = reader.read_null_utf8()
        folder = reader.read_null_utf8()
        game = reader.read_null_utf8()
        players = reader.read_byte()
        max_players = reader.read_byte()
        protocol = reader.read_byte()
        server_type = _read_ascii_case_insensitive_enum(reader, ServerType)
        environment = _read_ascii_case_insensitive_enum(reader, Environment)
        visibility = _read_enum(reader, Visibility)
        mod_presence = reader.read_byte()
        if mod_presence == 0:
            mod = None
        elif mod_presence == 1:
            mod = GoldsourceMod.from_reader(reader)
        else:
            raise UnknownModPresenceError(mod_presence)

        vac = _read_enum(reader, VAC)
        bots = reader.read_byte()
        reader.ensure_eof()

        return cls(
            address=address,
            name=name,
            map=map_name,
            folder=folder,
            game=game,
            players=players,
            max_players=max_players,
            protocol=protocol,
            type=server_type,
            environment=environment,
            visibility=visibility,
            mod=mod,
            vac=vac,
            bots=bots,
        )


def _read_player(reader: Reader, index: int) -> Player:
    """Read one standard player record after its index byte."""
    name = reader.read_null_utf8()
    score = reader.read_long()
    duration = reader.read_float()
    # Extra data will be here for The Ship
    return Player(index=index, name=name, score=score, duration=duration)


def _iter_overflow_players(reader: Reader) -> Generator[Player, None, None]:
    """Read player records until a clean EOF at a record boundary."""
    while True:
        try:
            index = reader.read_byte()
        except EOFError:
            return

        yield _read_player(reader, index)


@dataclass(kw_only=True, slots=True)
class ClientEventPlayers(ClientEvent, Sequence[Player]):
    """An A2S_PLAYER client protocol event.

    Implements :class:`~collections.abc.Sequence` over its ``players`` field.

    .. versionchanged:: 1.0.0

        Made slotted and mutable. The ``players`` field is annotated as a
        sequence and retains the caller's backing collection without copying.

    .. versionchanged:: 0.5.1

        Added support for the sequence protocol to interact with
        the underlying list of players.

    """

    players: Sequence[Player]
    """Sequence of players whose information was gathered."""

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader.

        Consumes a complete players payload after the selector byte. Zero
        records are valid, and repeated player indices are preserved
        independently.

        A count byte of ``0xFF`` is treated as an overflow sentinel rather than
        an exact count: Rust servers send ``0xFF`` and continue appending
        standard player records until EOF when more than 255 players are online
        (see https://github.com/Yepoleb/python-a2s/issues/24). At least 255
        complete records are still required, and parsing remains bounded by the
        received payload.

        The reader must be at EOF afterward; trailing bytes are rejected.

        .. versionchanged:: 1.0.0

            A count byte of ``0xFF`` now parses standard records until EOF for
            Rust servers with more than 255 players.

        :raises EOFError: The payload is truncated or has fewer than 255 records
            when the count byte is ``0xFF``.
        :raises ValueError: A trailing byte is present.

        """
        count = reader.read_byte()
        if count == 0xFF:
            # Rust uses 0xFF as an overflow sentinel and appends records until
            # EOF instead of encoding a count above 255.
            players = list(_iter_overflow_players(reader))
            if len(players) < 0xFF:
                raise EOFError

            return cls(players=players)

        players = [_read_player(reader, reader.read_byte()) for _ in range(count)]
        reader.ensure_eof()

        return cls(players=players)

    def __contains__(self, item: object) -> bool:
        return item in self.players

    @overload
    def __getitem__(self, index: SupportsIndex) -> Player: ...
    @overload
    def __getitem__(self, index: slice) -> list[Player]: ...
    def __getitem__(self, index):
        return self.players[index]

    def __iter__(self) -> Iterator[Player]:
        yield from self.players

    def __len__(self) -> int:
        return len(self.players)


@dataclass(kw_only=True, slots=True)
class ClientEventRules(ClientEvent, Mapping[bytes, bytes]):
    """An A2S_RULES client protocol event.

    Implements :class:`~collections.abc.Mapping` over its ``rules`` field.

    .. versionchanged:: 1.0.0

        Made slotted and mutable. The ``rules`` field is annotated as a mapping
        and retains the caller's backing mapping without copying.

    .. versionchanged:: 0.5.1

        Added support for the mapping protocol to interact with
        the underlying dictionary of rules.

    """

    rules: Mapping[bytes, bytes]
    """The server rules or configuration variables.

    While the protocol states these should be UTF-8 strings, some games might
    provide binary data in rules which may not decode correctly as UTF-8.
    If you know the game doesn't do this, you can use the :meth:`decode()`
    method for convenience.

    """

    def decode(self) -> dict[str, str]:
        """Return all rules decoded with strict UTF-8.

        :raises UnicodeDecodeError: A rule name or value is not valid UTF-8.

        """
        return {k.decode(): v.decode() for k, v in self.rules.items()}

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader.

        Consumes a complete rules payload after the selector byte. Each name and
        value is returned as raw bytes. Empty strings are valid, and a repeated
        name keeps the last value.

        The reader must be at EOF afterward; trailing bytes are rejected.

        :raises EOFError: The payload is truncated.
        :raises ValueError: A trailing byte is present.

        """
        rules = {}
        for _ in range(reader.read_ushort()):
            name = reader.read_null_string()
            value = reader.read_null_string()
            rules[name] = value

        reader.ensure_eof()

        return cls(rules=rules)

    def __contains__(self, item: object) -> bool:
        return item in self.rules

    def __getitem__(self, index: bytes) -> bytes:
        return self.rules[index]

    def __iter__(self) -> Iterator[bytes]:
        yield from self.rules

    def __len__(self) -> int:
        return len(self.rules)

    @override
    def keys(self) -> KeysView[bytes]:
        return self.rules.keys()

    @override
    def items(self) -> ItemsView[bytes, bytes]:
        return self.rules.items()

    @override
    def values(self) -> ValuesView[bytes]:
        return self.rules.values()


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientEventChallenge(ClientEvent):
    """An S2C_CHALLENGE client protocol event.

    Keyword-only, slotted, and frozen.

    .. versionchanged:: 1.0.0

        Made slotted and frozen.

    """

    challenge: int
    """The challenge number to append to subsequent requests."""

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader.

        Consumes a complete challenge payload after the selector byte.

        The reader must be at EOF afterward; trailing bytes are rejected.

        :raises EOFError: The payload is truncated.
        :raises ValueError: A trailing byte is present.

        """
        challenge = reader.read_long()
        reader.ensure_eof()

        return cls(challenge=challenge)
