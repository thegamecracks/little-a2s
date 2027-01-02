"""A sync + async + sans-I/O library for the Valve Source Query (A2S) protocol."""

from .client import (
    A2S as A2S,
    A2SGoldsource as A2SGoldsource,
    Address as Address,
    AsyncA2S as AsyncA2S,
    AsyncA2SGoldsource as AsyncA2SGoldsource,
    filter_type as filter_type,
    first as first,
    last as last,
)
from .errors import (
    AddressFieldRangeError as AddressFieldRangeError,
    AddressFieldTypeError as AddressFieldTypeError,
    AddressHostFormatError as AddressHostFormatError,
    AddressHostTypeError as AddressHostTypeError,
    AddressLengthError as AddressLengthError,
    AddressPortRangeError as AddressPortRangeError,
    AddressPortTypeError as AddressPortTypeError,
    AddressResolutionError as AddressResolutionError,
    AddressTupleTypeError as AddressTupleTypeError,
    ChallengeError as ChallengeError,
    ChunkTotalMismatchError as ChunkTotalMismatchError,
    ClientAlreadyStartedError as ClientAlreadyStartedError,
    CompressionMismatchError as CompressionMismatchError,
    ConnectorDidNotConnectError as ConnectorDidNotConnectError,
    DecompressionError as DecompressionError,
    DifficultyRangeError as DifficultyRangeError,
    DuplicateChunkError as DuplicateChunkError,
    DuplicateResponsePartError as DuplicateResponsePartError,
    Error as Error,
    EventLoopMismatchError as EventLoopMismatchError,
    ExpectedNullByteError as ExpectedNullByteError,
    IncompleteEscapeSequenceError as IncompleteEscapeSequenceError,
    IncompletePayloadError as IncompletePayloadError,
    InvalidReaderInputError as InvalidReaderInputError,
    InvalidSocketTypeError as InvalidSocketTypeError,
    MalformedPayloadError as MalformedPayloadError,
    MissingArma3ChunksError as MissingArma3ChunksError,
    MissingRemoteAddressError as MissingRemoteAddressError,
    NoArma3ChunksError as NoArma3ChunksError,
    NonIPv6TupleError as NonIPv6TupleError,
    NonPositiveResponseTotalError as NonPositiveResponseTotalError,
    PacketSizeMismatchError as PacketSizeMismatchError,
    PayloadChecksumMismatchError as PayloadChecksumMismatchError,
    PayloadError as PayloadError,
    PayloadIndicesOutOfRangeError as PayloadIndicesOutOfRangeError,
    PayloadSizeMismatchError as PayloadSizeMismatchError,
    RemoteAddressDisallowedError as RemoteAddressDisallowedError,
    ResponseIDMismatchError as ResponseIDMismatchError,
    ResponsePartIndexRangeError as ResponsePartIndexRangeError,
    ResponseTotalMismatchError as ResponseTotalMismatchError,
    SeparatorRangeError as SeparatorRangeError,
    SeparatorTypeError as SeparatorTypeError,
    SteamIDLengthError as SteamIDLengthError,
    TransportAlreadyConnectedError as TransportAlreadyConnectedError,
    TransportNotConnectedError as TransportNotConnectedError,
    UnexpectedTrailingDataError as UnexpectedTrailingDataError,
    UnknownEnumValueError as UnknownEnumValueError,
    UnknownEscapeSequenceError as UnknownEscapeSequenceError,
    UnknownExtraDataFlagError as UnknownExtraDataFlagError,
    UnknownModPresenceError as UnknownModPresenceError,
    UnknownPayloadHeaderError as UnknownPayloadHeaderError,
    UnsupportedArma3VersionError as UnsupportedArma3VersionError,
)
from .events import (
    VAC as VAC,
    ClientEvent as ClientEvent,
    ClientEventChallenge as ClientEventChallenge,
    ClientEventGoldsourceInfo as ClientEventGoldsourceInfo,
    ClientEventInfo as ClientEventInfo,
    ClientEventPlayers as ClientEventPlayers,
    ClientEventRules as ClientEventRules,
    Environment as Environment,
    Event as Event,
    ExtraInfo as ExtraInfo,
    GoldsourceMod as GoldsourceMod,
    GoldsourceModDLL as GoldsourceModDLL,
    GoldsourceModType as GoldsourceModType,
    Player as Player,
    ServerType as ServerType,
    Visibility as Visibility,
)
from .headers import (
    Compression as Compression,
    Header as Header,
    HeaderType as HeaderType,
    MultiGoldsourceHeader as MultiGoldsourceHeader,
    MultiHeader as MultiHeader,
    SimpleHeader as SimpleHeader,
)
from .multipart import (
    MultiAnyHeader as MultiAnyHeader,
    MultiPartResponse as MultiPartResponse,
)
from .packets import (
    ClientPacket as ClientPacket,
    ClientPacketInfo as ClientPacketInfo,
    ClientPacketPlayers as ClientPacketPlayers,
    ClientPacketRules as ClientPacketRules,
    Packet as Packet,
)
from .protocol import (
    A2SClientProtocol as A2SClientProtocol,
    A2SClientProtocolLike as A2SClientProtocolLike,
    A2SGoldsourceClientProtocol as A2SGoldsourceClientProtocol,
    Dialect as Dialect,
)
from .reader import Readable as Readable, Reader as Reader
from .rules import (
    Arma3Difficulty as Arma3Difficulty,
    Arma3DLC as Arma3DLC,
    Arma3Mod as Arma3Mod,
    Arma3Rules as Arma3Rules,
)


def _get_version() -> str:
    from importlib.metadata import version  # noqa: PLC0415

    return version(_dist_name)


_dist_name = "little-a2s"
__version__ = _get_version()
