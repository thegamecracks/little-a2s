"""Events and data models representing decoded A2S responses."""

from collections.abc import Callable, ItemsView, Iterator, KeysView, Mapping, Sequence, ValuesView
from dataclasses import dataclass
from enum import IntEnum
from typing import (
    TYPE_CHECKING,
    Self,
    SupportsIndex,
    overload,
)

from little_a2s.enums import _EnumReprMixin
from little_a2s.errors import UnknownExtraDataFlagError, UnknownModPresenceError
from little_a2s.reader import Reader, _ensure_eof

if not TYPE_CHECKING:

    def override(func: Callable[..., object]) -> Callable[..., object]:
        """No-op decorator used when type checking is disabled."""
        return func


if TYPE_CHECKING:
    from typing_extensions import override


# ClientEventInfo types
class ServerType(_EnumReprMixin, IntEnum):
    """Indicates the type of server."""

    DEDICATED = ord("d")
    LISTEN = ord("l")
    RELAY = ord("p")


class Environment(_EnumReprMixin, IntEnum):
    """Indicates the operating system of the server."""

    LINUX = ord("l")
    WINDOWS = ord("w")
    MACOS_M = ord("m")  # Ergh, can this be combined?
    MACOS_O = ord("o")


class Visibility(_EnumReprMixin, IntEnum):
    """Indicates whether the server requires a password."""

    PUBLIC = 0
    PRIVATE = 1


class VAC(_EnumReprMixin, IntEnum):
    """Specifies whether the server uses Valve Anti Cheat."""

    INSECURE = 0
    SECURE = 1


@dataclass(kw_only=True, slots=True, frozen=True)
class ExtraInfo:
    """Extra data included with an A2S_INFO response."""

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

        :param reader: The reader to consume.
        :param flag: The Extra Data Flag (EDF) indicating which fields are included.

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
class GoldsourceModType(_EnumReprMixin, IntEnum):
    """Indicates the type of mod for :class:`GoldsourceMod`."""

    SINGLE_AND_MULTIPLAYER = 0
    MULTIPLAYER_ONLY = 1


class GoldsourceModDLL(_EnumReprMixin, IntEnum):
    """Indicates whether a :class:`GoldsourceMod` uses its own DLL."""

    NATIVE = 0
    """This mod uses the Half-Life DLL."""

    EXTENSION = 1
    """This mod provides its own DLL."""


@dataclass(kw_only=True, slots=True, frozen=True)
class GoldsourceMod:
    """Information about the Goldsource mod, if the game is a mod."""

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
        """Parse this class from a reader."""
        link = reader.read_null_utf8()
        download_link = reader.read_null_utf8()
        reader.read_null()
        version = reader.read_ulong()
        size = reader.read_ulong()
        mod_type = GoldsourceModType(reader.read_byte())
        dll = GoldsourceModDLL(reader.read_byte())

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
    """A player returned in the A2S_PLAYER response."""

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
    """The base class for all A2S protocol events."""

    __slots__ = ()


class ClientEvent(Event):
    """An A2S client protocol event."""

    __slots__ = ()


@dataclass(kw_only=True, slots=True, frozen=True)
class ClientEventInfo(ClientEvent):
    """An A2S_INFO client protocol event.

    This follows the Source format. For the Goldsource equivalent,
    see :class:`ClientEventGoldsourceInfo`.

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
        """Parse this class from a reader."""
        protocol = reader.read_byte()
        name = reader.read_null_utf8()
        map_name = reader.read_null_utf8()
        folder = reader.read_null_utf8()
        game = reader.read_null_utf8()
        app_id = reader.read_ushort()
        players = reader.read_byte()
        max_players = reader.read_byte()
        bots = reader.read_byte()
        server_type = ServerType(reader.read_byte())
        environment = Environment(reader.read_byte())
        visibility = Visibility(reader.read_byte())
        vac = VAC(reader.read_byte())
        # Extra data will be here for The Ship
        version = reader.read_null_utf8()

        try:
            extra_flag = reader.read_byte()
        except EOFError:
            extra = None
        else:
            extra = ExtraInfo.from_reader(reader, extra_flag)

        _ensure_eof(reader)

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
    """An A2S_INFO Goldsource client protocol event."""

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
        """Parse this class from a reader."""
        address = reader.read_null_utf8()
        name = reader.read_null_utf8()
        map_name = reader.read_null_utf8()
        folder = reader.read_null_utf8()
        game = reader.read_null_utf8()
        players = reader.read_byte()
        max_players = reader.read_byte()
        protocol = reader.read_byte()
        server_type = ServerType(reader.read_byte())
        environment = Environment(reader.read_byte())
        visibility = Visibility(reader.read_byte())
        mod_presence = reader.read_byte()
        if mod_presence == 0:
            mod = None
        elif mod_presence == 1:
            mod = GoldsourceMod.from_reader(reader)
        else:
            raise UnknownModPresenceError(mod_presence)

        vac = VAC(reader.read_byte())
        bots = reader.read_byte()
        _ensure_eof(reader)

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


@dataclass(kw_only=True, slots=True)
class ClientEventPlayers(ClientEvent, Sequence[Player]):
    """An A2S_PLAYER client protocol event.

    .. versionchanged:: 0.5.1

        Added support for the sequence protocol to interact with
        the underlying list of players.

    """

    players: Sequence[Player]
    """List of players whose information was gathered."""

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader."""
        players = []
        for _ in range(reader.read_byte()):
            index = reader.read_byte()
            name = reader.read_null_utf8()
            score = reader.read_long()
            duration = reader.read_float()
            # Extra data will be here for The Ship
            player = Player(index=index, name=name, score=score, duration=duration)
            players.append(player)

        _ensure_eof(reader)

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
        """Return all rules decoded with UTF-8."""
        return {k.decode(): v.decode() for k, v in self.rules.items()}

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader."""
        rules = {}
        for _ in range(reader.read_ushort()):
            name = reader.read_null_string()
            value = reader.read_null_string()
            rules[name] = value

        _ensure_eof(reader)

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
    """An S2C_CHALLENGE client protocol event."""

    challenge: int
    """The challenge number to append to subsequent requests."""

    @classmethod
    def from_reader(cls, reader: Reader) -> Self:
        """Parse this class from a reader."""
        challenge = reader.read_long()
        _ensure_eof(reader)

        return cls(challenge=challenge)
