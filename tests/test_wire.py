"""Conformance tests for the wire format, reader contract, packets, and parser seams."""

from __future__ import annotations

import bz2
import struct
import zlib
from collections.abc import Callable
from enum import IntEnum
from typing import cast

import pytest

from little_a2s import (
    VAC,
    A2SClientProtocol,
    A2SGoldsourceClientProtocol,
    Arma3Difficulty,
    Arma3Mod,
    Arma3Rules,
    ClientEvent,
    ClientEventChallenge,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
    ClientPacket,
    ClientPacketInfo,
    ClientPacketPlayers,
    ClientPacketRules,
    Compression,
    Environment,
    ExpectedNullByteError,
    ExtraInfo,
    GoldsourceMod,
    GoldsourceModDLL,
    GoldsourceModType,
    Header,
    HeaderType,
    MultiGoldsourceHeader,
    MultiHeader,
    MultiPartResponse,
    PayloadError,
    Player,
    Readable,
    Reader,
    ServerType,
    SimpleHeader,
    UnexpectedTrailingDataError,
    UnknownEnumValueError,
    UnknownExtraDataFlagError,
    UnknownModPresenceError,
    Visibility,
)
from tests._wire_helpers import (
    MINIMAL_ARMA3_PAYLOAD,
    MULTI_HEADER,
    SIMPLE_HEADER,
    ChunkedReadable,
    arma3_mod_payload,
    arma3_rules_mapping,
    challenge_payload,
    edf,
    goldsource_info_payload,
    goldsource_mod_payload,
    goldsource_multi_header,
    players_payload,
    rules_payload,
    source_info_payload,
    source_multi_header,
)


def _expect_raises(exc_type: type[Exception], call: Callable[[], object]) -> None:
    """Assert that calling a zero-argument callable raises exc_type."""
    with pytest.raises(exc_type):
        call()


@pytest.mark.parametrize("header_type", [0, 1, 2, -3, 12345])
def test_unknown_datagram_header_type_is_malformed(header_type: int) -> None:
    """Any signed 32-bit header type other than -1 or -2 is malformed."""
    protocol = A2SClientProtocol()
    datagram = struct.pack("<i", header_type) + b"\x41" + challenge_payload(7)
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(datagram))


def test_simple_response_treats_all_bytes_after_header_as_payload() -> None:
    """A simple response has no framing fields after its -1 header."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(SIMPLE_HEADER + b"\x41" + challenge_payload(-12345))
    events = protocol.events_received()
    assert events == [ClientEventChallenge(challenge=-12345)]
    assert protocol.challenge == -12345


def test_source_multipart_rejects_zero_total() -> None:
    """Source multipart metadata requires total greater than zero."""
    protocol = A2SClientProtocol()
    datagram = source_multi_header(response_id=1, total=0, current=0) + b"\x41"
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(datagram))


@pytest.mark.parametrize("current", [1, 2, 255])
def test_source_multipart_rejects_out_of_range_current(current: int) -> None:
    """Source multipart metadata requires 0 <= current < total."""
    protocol = A2SClientProtocol()
    datagram = source_multi_header(response_id=1, total=1, current=current) + b"\x41"
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(datagram))


def test_source_multipart_compression_bit_is_most_significant_bit() -> None:
    """Compression is present only when bit 0x80000000 of id is set."""
    protocol = A2SClientProtocol()
    response_id = 0x00008000
    first_payload = b"\x41\x2a"
    second_payload = b"\x00\x00\x00"
    first = source_multi_header(response_id=response_id, total=2, current=0) + first_payload
    second = source_multi_header(response_id=response_id, total=2, current=1) + second_payload
    protocol.receive_datagram(first)
    protocol.receive_datagram(second)
    assert protocol.events_received() == [ClientEventChallenge(challenge=42)]


def test_source_multipart_compressed_header_reads_size_and_checksum() -> None:
    """The compressed header fields are read when bit 0x80000000 is set."""
    protocol = A2SClientProtocol()
    raw_payload = b"\x41" + challenge_payload(99)
    compressed = bz2.compress(raw_payload)
    response_id = 0x80000005
    split = len(compressed) // 2
    parts = [compressed[:split], compressed[split:]]
    for current, part in enumerate(parts):
        header = source_multi_header(
            response_id=response_id,
            total=2,
            current=current,
            decompressed_size=len(raw_payload),
            checksum=zlib.crc32(raw_payload),
        )
        protocol.receive_datagram(header + part)
    assert protocol.events_received() == [ClientEventChallenge(challenge=99)]


def test_source_multipart_rejects_truncated_compression_metadata() -> None:
    """A compressed Source multipart header requires its compression fields."""
    protocol = A2SClientProtocol()
    header = MULTI_HEADER + struct.pack("<IBBH", 0x80000001, 2, 0, 1248)
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(header))


def test_source_multipart_rejects_inconsistent_size_between_parts() -> None:
    """Later parts must carry the same size as the first part."""
    protocol = A2SClientProtocol()
    first = source_multi_header(response_id=17, total=2, current=0, size=1248) + b"\x41\x2a"
    second = source_multi_header(response_id=17, total=2, current=1, size=1000) + b"\x00\x00\x00"
    protocol.receive_datagram(first)
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(second))


def test_source_multipart_rejects_inconsistent_compression_between_parts() -> None:
    """Later parts must carry the same compression metadata as the first part."""
    protocol = A2SClientProtocol()
    response_id = 0x80000011
    first = (
        source_multi_header(
            response_id=response_id,
            total=2,
            current=0,
            decompressed_size=10,
            checksum=111,
        )
        + b"first"
    )
    second = (
        source_multi_header(
            response_id=response_id,
            total=2,
            current=1,
            decompressed_size=10,
            checksum=222,
        )
        + b"second"
    )
    protocol.receive_datagram(first)
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(second))


def test_source_multipart_rejects_inconsistent_total_between_parts() -> None:
    """Later parts must carry the same total as the first part."""
    protocol = A2SClientProtocol()
    first = source_multi_header(response_id=23, total=2, current=0) + b"\x41\x2a"
    second = source_multi_header(response_id=23, total=3, current=1) + b"\x00\x00\x00"
    protocol.receive_datagram(first)
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(second))


def test_goldsource_multipart_decodes_packed_current_and_total() -> None:
    """Goldsource multipart headers decode current from the high nibble."""
    protocol = A2SGoldsourceClientProtocol()
    first = (
        goldsource_multi_header(
            response_id=5,
            total=2,
            current=0,
        )
        + b"\x41\x2a"
    )
    second = (
        goldsource_multi_header(
            response_id=5,
            total=2,
            current=1,
        )
        + b"\x00\x00\x00"
    )
    protocol.receive_datagram(first)
    protocol.receive_datagram(second)
    assert protocol.events_received() == [ClientEventChallenge(challenge=42)]


def test_goldsource_header_exposes_current_and_total_attributes() -> None:
    """MultiGoldsourceHeader exposes decoded current and total fields."""
    header = MultiGoldsourceHeader(id=123, current=1, total=3)
    assert header.id == 123
    assert header.current == 1
    assert header.total == 3


@pytest.mark.parametrize(("current", "total"), [(0, 0), (1, 1), (2, 1)])
def test_goldsource_multipart_rejects_invalid_index_metadata(
    current: int,
    total: int,
) -> None:
    """Goldsource multipart metadata requires total > 0 and current < total."""
    protocol = A2SGoldsourceClientProtocol()
    datagram = goldsource_multi_header(response_id=9, total=total, current=current) + b"\x41"
    _expect_raises(PayloadError, lambda: protocol.receive_datagram(datagram))


def test_multipart_payload_is_buffered_until_all_parts_arrive() -> None:
    """Multipart parts are buffered and assembled before payload parsing."""
    protocol = A2SClientProtocol()
    first = source_multi_header(response_id=3, total=2, current=1) + b"\x00\x00\x00"
    second = source_multi_header(response_id=3, total=2, current=0) + b"\x41\x2a"
    protocol.receive_datagram(first)
    assert protocol.events_received() == []
    protocol.receive_datagram(second)
    assert protocol.events_received() == [ClientEventChallenge(challenge=42)]


@pytest.mark.parametrize(
    ("selector_payload", "expected_event"),
    [
        (
            b"\x41" + challenge_payload(7),
            ClientEventChallenge(challenge=7),
        ),
        (
            b"\x49" + source_info_payload(),
            ClientEventInfo(
                protocol=17,
                name="Test Server",
                map="de_dust2",
                folder="cstrike",
                game="Counter-Strike",
                id=240,
                players=2,
                max_players=16,
                bots=1,
                type=ServerType.DEDICATED,
                environment=Environment.LINUX,
                visibility=Visibility.PUBLIC,
                vac=VAC.INSECURE,
                version="1.0.0.0",
                extra=None,
            ),
        ),
        (
            b"\x6d" + goldsource_info_payload(),
            ClientEventGoldsourceInfo(
                address="1.2.3.4:27015",
                name="Goldsource Server",
                map="de_dust",
                folder="cstrike",
                game="Counter-Strike",
                players=3,
                max_players=16,
                protocol=47,
                type=ServerType.DEDICATED,
                environment=Environment.LINUX,
                visibility=Visibility.PUBLIC,
                mod=None,
                vac=VAC.INSECURE,
                bots=0,
            ),
        ),
        (
            b"\x44" + players_payload([]),
            ClientEventPlayers(players=[]),
        ),
        (
            b"\x45" + rules_payload([]),
            ClientEventRules(rules={}),
        ),
    ],
)
def test_payload_selector_chooses_response_format(
    selector_payload: bytes,
    expected_event: ClientEvent,
) -> None:
    """The first payload byte selects the response format."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(SIMPLE_HEADER + selector_payload)
    assert protocol.events_received() == [expected_event]


@pytest.mark.parametrize("selector", [0x00, 0x40, 0x42, 0x48, 0x4A, 0x6C, 0x46, 0xFF])
def test_unknown_payload_selector_raises_payload_error(selector: int) -> None:
    """Any payload byte other than the five defined selectors is malformed."""
    protocol = A2SClientProtocol()
    _expect_raises(
        PayloadError,
        lambda: protocol.receive_datagram(SIMPLE_HEADER + bytes([selector])),
    )


@pytest.mark.parametrize("challenge", [-2147483648, -1, 0, 42, 2147483647])
def test_challenge_payload_parses_signed_int32(challenge: int) -> None:
    """A challenge payload is followed by a signed 32-bit integer."""
    event = ClientEventChallenge.from_reader(Reader(challenge_payload(challenge)))
    assert event == ClientEventChallenge(challenge=challenge)


def test_challenge_payload_rejects_trailing_bytes_directly() -> None:
    """A challenge payload contains nothing after its challenge integer."""
    reader = Reader(challenge_payload(1) + b"\x00\x01")
    with pytest.raises(UnexpectedTrailingDataError) as exc_info:
        ClientEventChallenge.from_reader(reader)
    assert exc_info.value.data == b"\x00\x01"
    assert str(exc_info.value) == "Unexpected trailing data: 2 unread bytes"


def test_challenge_rejects_gmc_proxy_padding() -> None:
    """Reject the GMC Hosting proxy's padded A2S_PLAYER challenge frame.

    The four Rust cluster servers sit behind GMC Hosting DDoS-protected anycast
    IPs and reply to A2S_PLAYER with selector 0x41, challenge cfbfdabc, and 15
    trailing NUL bytes. Standard clients read only the 4-byte challenge; live
    checks showed the same servers' rules path returns a normal 9-byte frame.
    """
    payload = challenge_payload(-1126514737) + b"\x00" * 15

    with pytest.raises(UnexpectedTrailingDataError) as exc_info:
        ClientEventChallenge.from_reader(Reader(payload))

    assert exc_info.value.data == b"\x00" * 15


def test_challenge_payload_rejects_truncation_directly() -> None:
    """A truncated challenge payload raises EOFError at the direct seam."""
    _expect_raises(
        EOFError,
        lambda: ClientEventChallenge.from_reader(Reader(b"\x01\x02\x03")),
    )


def test_source_info_parses_core_fields() -> None:
    """Source INFO parses all core fields in wire order."""
    payload = source_info_payload(
        protocol=48,
        name=b"Server Name",
        map_name=b"cp_dustbowl",
        folder=b"tf",
        game=b"Team Fortress",
        app_id=440,
        players=5,
        max_players=24,
        bots=2,
        server_type=b"l",
        environment=b"w",
        visibility=1,
        vac=1,
        version=b"2.3.4.5",
    )
    event = ClientEventInfo.from_reader(Reader(payload))
    assert event == ClientEventInfo(
        protocol=48,
        name="Server Name",
        map="cp_dustbowl",
        folder="tf",
        game="Team Fortress",
        id=440,
        players=5,
        max_players=24,
        bots=2,
        type=ServerType.LISTEN,
        environment=Environment.WINDOWS,
        visibility=Visibility.PRIVATE,
        vac=VAC.SECURE,
        version="2.3.4.5",
        extra=None,
    )


@pytest.mark.parametrize(
    ("server_type", "expected_type"),
    [(b"d", ServerType.DEDICATED), (b"l", ServerType.LISTEN), (b"p", ServerType.RELAY)],
)
def test_source_info_accepts_all_server_types(
    server_type: bytes,
    expected_type: ServerType,
) -> None:
    """Source INFO accepts dedicated, listen, and relay server types."""
    payload = source_info_payload(server_type=server_type)
    event = ClientEventInfo.from_reader(Reader(payload))
    assert event.type is expected_type


@pytest.mark.parametrize(
    ("environment", "expected_environment"),
    [
        (b"l", Environment.LINUX),
        (b"w", Environment.WINDOWS),
        (b"m", Environment.MACOS_M),
        (b"o", Environment.MACOS_O),
    ],
)
def test_source_info_accepts_all_environments(
    environment: bytes,
    expected_environment: Environment,
) -> None:
    """Source INFO accepts all four documented environment bytes."""
    payload = source_info_payload(environment=environment)
    event = ClientEventInfo.from_reader(Reader(payload))
    assert event.environment is expected_environment


def test_source_info_parses_all_edf_fields_in_order() -> None:
    """Source INFO reads EDF fields in the documented table order."""
    extra = edf(
        port=27020,
        steam_id=9007199254740993,
        spectator_port=27021,
        spectator_name=b"Spectator",
        keywords=b"bt,r220",
        game_id=107410,
    )
    payload = source_info_payload(extra=extra)
    event = ClientEventInfo.from_reader(Reader(payload))
    assert event.extra == ExtraInfo(
        port=27020,
        steam_id=9007199254740993,
        spectator_port=27021,
        spectator_name="Spectator",
        keywords="bt,r220",
        game_id=107410,
    )


def test_source_info_zero_edf_flag_is_present_extra_with_no_fields() -> None:
    """A present 0x00 EDF flag yields an ExtraInfo with all fields None."""
    payload = source_info_payload(extra=b"\x00")
    event = ClientEventInfo.from_reader(Reader(payload))
    assert event.extra is not None
    assert event.extra == ExtraInfo()


@pytest.mark.parametrize("flag", [0x02, 0x04, 0x08, 0x0E, 0xFF])
def test_source_info_rejects_unknown_edf_bits(flag: int) -> None:
    """EDF bits outside 0xF1 are malformed."""
    payload = source_info_payload(extra=bytes([flag]))
    with pytest.raises(UnknownExtraDataFlagError) as exc_info:
        ClientEventInfo.from_reader(Reader(payload))
    assert exc_info.value.flag == flag


@pytest.mark.parametrize(
    ("payload", "enum", "value", "expected"),
    [
        (
            source_info_payload(server_type=b"x"),
            "ServerType",
            120,
            "DEDICATED (100), LISTEN (108), or RELAY (112)",
        ),
        (
            source_info_payload(environment=b"x"),
            "Environment",
            120,
            "LINUX (108), WINDOWS (119), MACOS_M (109), or MACOS_O (111)",
        ),
        (
            source_info_payload(visibility=2),
            "Visibility",
            2,
            "PUBLIC (0) or PRIVATE (1)",
        ),
        (
            source_info_payload(vac=2),
            "VAC",
            2,
            "INSECURE (0) or SECURE (1)",
        ),
    ],
)
def test_source_info_rejects_unknown_enum_values(
    payload: bytes,
    enum: str,
    value: int,
    expected: str,
) -> None:
    """Unknown Source INFO enum values are malformed."""
    with pytest.raises(UnknownEnumValueError) as exc_info:
        ClientEventInfo.from_reader(Reader(payload))
    assert exc_info.value.enum == enum
    assert exc_info.value.value == value
    assert exc_info.value.expected == expected


def test_source_info_decodes_utf8_with_replacement() -> None:
    """Text strings decode as UTF-8 with replacement on invalid bytes."""
    payload = source_info_payload(name=b"bad\xffname")
    event = ClientEventInfo.from_reader(Reader(payload))
    assert event.name == "bad\ufffdname"


def test_goldsource_info_parses_core_fields_without_mod() -> None:
    """Goldsource INFO parses all core fields and accepts mod presence 0."""
    payload = goldsource_info_payload(
        address=b"10.0.0.5:27016",
        name=b"GS Server",
        map_name=b"cs_assault",
        folder=b"cstrike",
        game=b"Counter-Strike 1.6",
        players=4,
        max_players=20,
        protocol=48,
        server_type=b"p",
        environment=b"m",
        visibility=1,
        mod_presence=0,
        vac=1,
        bots=3,
    )
    event = ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert event == ClientEventGoldsourceInfo(
        address="10.0.0.5:27016",
        name="GS Server",
        map="cs_assault",
        folder="cstrike",
        game="Counter-Strike 1.6",
        players=4,
        max_players=20,
        protocol=48,
        type=ServerType.RELAY,
        environment=Environment.MACOS_M,
        visibility=Visibility.PRIVATE,
        mod=None,
        vac=VAC.SECURE,
        bots=3,
    )


@pytest.mark.parametrize(
    ("mod_type", "dll", "expected_type", "expected_dll"),
    [
        (0, 0, GoldsourceModType.SINGLE_AND_MULTIPLAYER, GoldsourceModDLL.NATIVE),
        (1, 1, GoldsourceModType.MULTIPLAYER_ONLY, GoldsourceModDLL.EXTENSION),
    ],
)
def test_goldsource_info_parses_mod_record(
    mod_type: int,
    dll: int,
    expected_type: GoldsourceModType,
    expected_dll: GoldsourceModDLL,
) -> None:
    """A present mod record is parsed with all of its fields in order."""
    mod = goldsource_mod_payload(
        link=b"https://mod.example",
        download_link=b"https://download.example/pkg.zip",
        version=9,
        size=1234567,
        mod_type=mod_type,
        dll=dll,
    )
    payload = goldsource_info_payload(mod_presence=1, mod=mod)
    event = ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert event.mod == GoldsourceMod(
        link="https://mod.example",
        download_link="https://download.example/pkg.zip",
        version=9,
        size=1234567,
        type=expected_type,
        dll=expected_dll,
    )


@pytest.mark.parametrize(
    ("server_type", "expected_type"),
    [
        (b"d", ServerType.DEDICATED),
        (b"D", ServerType.DEDICATED),
        (b"l", ServerType.LISTEN),
        (b"L", ServerType.LISTEN),
        (b"p", ServerType.RELAY),
        (b"P", ServerType.RELAY),
    ],
)
def test_goldsource_info_accepts_uppercase_server_type(
    server_type: bytes,
    expected_type: ServerType,
) -> None:
    """GoldSource INFO accepts uppercase server type letters like D, L, and P.

    Legacy GoldSource servers send uppercase type bytes as documented by
    Valve's obsolete GoldSource response table. The malformed-response corpus
    reproduces ``D`` on nine Counter-Strike servers, so ASCII case folding maps
    those bytes to the existing lowercase enum members.
    """
    payload = goldsource_info_payload(server_type=server_type)
    event = ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert event.type is expected_type


@pytest.mark.parametrize(
    ("environment", "expected_environment"),
    [
        (b"l", Environment.LINUX),
        (b"L", Environment.LINUX),
        (b"w", Environment.WINDOWS),
        (b"W", Environment.WINDOWS),
        (b"m", Environment.MACOS_M),
        (b"M", Environment.MACOS_M),
        (b"o", Environment.MACOS_O),
        (b"O", Environment.MACOS_O),
    ],
)
def test_goldsource_info_accepts_uppercase_environment(
    environment: bytes,
    expected_environment: Environment,
) -> None:
    """GoldSource INFO accepts uppercase environment letters like L and W.

    Valve's obsolete GoldSource response table documents uppercase environment
    bytes, and the malformed-response corpus reproduces ``L`` on nine
    Counter-Strike servers. ASCII case folding accepts uppercase equivalents
    for every supported environment while mapping them to existing members.
    """
    payload = goldsource_info_payload(environment=environment)
    event = ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert event.environment is expected_environment


@pytest.mark.parametrize(
    ("payload", "enum", "value"),
    [
        (goldsource_info_payload(server_type=b"x"), "ServerType", ord("x")),
        (goldsource_info_payload(server_type=b"X"), "ServerType", ord("X")),
        (goldsource_info_payload(environment=b"x"), "Environment", ord("x")),
        (goldsource_info_payload(environment=b"X"), "Environment", ord("X")),
        (goldsource_info_payload(visibility=2), "Visibility", 2),
        (goldsource_info_payload(vac=2), "VAC", 2),
    ],
)
def test_goldsource_info_rejects_unknown_enum_values(
    payload: bytes,
    enum: str,
    value: int,
) -> None:
    """Unknown Goldsource INFO enum values remain malformed after case folding."""
    with pytest.raises(UnknownEnumValueError) as exc_info:
        ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert exc_info.value.enum == enum
    assert exc_info.value.value == value


@pytest.mark.parametrize("mod_type", [2, 255])
def test_goldsource_mod_rejects_unknown_type(mod_type: int) -> None:
    """Goldsource mod type must be 0 or 1."""
    mod = goldsource_mod_payload(mod_type=mod_type)
    payload = goldsource_info_payload(mod_presence=1, mod=mod)
    with pytest.raises(UnknownEnumValueError) as exc_info:
        ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert exc_info.value.enum == "GoldsourceModType"
    assert exc_info.value.value == mod_type


@pytest.mark.parametrize("dll", [2, 255])
def test_goldsource_mod_rejects_unknown_dll(dll: int) -> None:
    """Goldsource mod DLL byte must be 0 or 1."""
    mod = goldsource_mod_payload(dll=dll)
    payload = goldsource_info_payload(mod_presence=1, mod=mod)
    with pytest.raises(UnknownEnumValueError) as exc_info:
        ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert exc_info.value.enum == "GoldsourceModDLL"
    assert exc_info.value.value == dll


def test_goldsource_mod_rejects_nonzero_null_separator() -> None:
    """The Goldsource mod record's separator byte must be null."""
    mod = goldsource_mod_payload(separator=b"\x01")
    payload = goldsource_info_payload(mod_presence=1, mod=mod)
    with pytest.raises(ExpectedNullByteError) as exc_info:
        ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert exc_info.value.value == 1


def test_goldsource_info_rejects_invalid_mod_presence() -> None:
    """Mod presence must be 0 or 1."""
    payload = goldsource_info_payload(mod_presence=2)
    with pytest.raises(UnknownModPresenceError) as exc_info:
        ClientEventGoldsourceInfo.from_reader(Reader(payload))
    assert exc_info.value.value == 2


def test_players_parses_records_and_zero_records() -> None:
    """Players parses a count followed by that many player records."""
    payload = players_payload(
        [
            (1, b"Alice", 12, 1.5),
            (2, b"Bob", -3, 0.25),
        ],
    )
    event = ClientEventPlayers.from_reader(Reader(payload))
    assert event == ClientEventPlayers(
        players=[
            Player(index=1, name="Alice", score=12, duration=1.5),
            Player(index=2, name="Bob", score=-3, duration=0.25),
        ],
    )
    assert ClientEventPlayers.from_reader(Reader(b"\x00")) == ClientEventPlayers(
        players=[],
    )


def test_players_preserves_repeated_indices_independently() -> None:
    """Repeated player indices are preserved without imposing uniqueness."""
    payload = players_payload(
        [
            (4, b"First", 1, 1.0),
            (4, b"Second", 2, 2.0),
            (1, b"Third", 3, 3.0),
        ],
    )
    event = ClientEventPlayers.from_reader(Reader(payload))
    assert [player.index for player in event.players] == [4, 4, 1]
    assert [player.name for player in event.players] == ["First", "Second", "Third"]


def test_players_decodes_name_with_utf8_replacement() -> None:
    """Player names decode as UTF-8 with replacement on invalid bytes."""
    payload = players_payload([(0, b"bad\xffname", 0, 0.0)])
    event = ClientEventPlayers.from_reader(Reader(payload))
    assert event.players[0].name == "bad\ufffdname"


def test_players_rejects_reforger_extra_record_field() -> None:
    """Reject Arma Reforger's 20-byte player records pending support (#1).

    Reforger appends an undocumented 4-byte suffix after duration, leaving
    trailing bytes after standard parsing; see
    https://github.com/thegamecracks/little-a2s/issues/1.
    """
    payload = b"\x01\x00player\x00" + b"\x00" * 11 + b"\x01"

    with pytest.raises(UnexpectedTrailingDataError) as exc_info:
        ClientEventPlayers.from_reader(Reader(payload))

    assert exc_info.value.data == b"\x00\x00\x00\x01"


def test_players_0xff_sentinel_parses_records_until_eof() -> None:
    """Rust uses 0xFF as an overflow sentinel, not an exact player count.

    Rust servers with more than 255 players send 0xFF as the A2S_PLAYER count
    and continue appending standard records until EOF; python-a2s issue #24
    documents the same pattern. Parse all records beyond 255 while preserving
    repeated indices.
    """
    record = (0, b"p", 0, 0.0)
    payload = players_payload([record] * 256, count=0xFF)

    event = ClientEventPlayers.from_reader(Reader(payload))

    assert len(event.players) == 256
    assert all(
        player == Player(index=0, name="p", score=0, duration=0.0) for player in event.players
    )


def test_players_0xff_sentinel_rejects_fewer_than_255_complete_records() -> None:
    """A 0xFF count still requires at least 255 complete records.

    The sentinel replaces the upper bound, not the declared minimum, so a
    truncated overflow list must not be accepted as a shorter valid response.
    """
    record = b"\x00p\x00" + struct.pack("<if", 0, 0.0)
    payload = b"\xff" + record * 3

    with pytest.raises(EOFError):
        ClientEventPlayers.from_reader(Reader(payload))


def test_players_0xff_sentinel_rejects_truncated_final_record() -> None:
    """EOF terminates a 0xFF list only at a clean record boundary.

    Several Rust artifact cases end mid-record; a partial final record after
    255 complete records is truncation, not an end-of-list marker.
    """
    record = b"\x00p\x00" + struct.pack("<if", 0, 0.0)
    payload = b"\xff" + record * 255 + b"\x00partial"

    with pytest.raises(EOFError):
        ClientEventPlayers.from_reader(Reader(payload))


def test_players_rejects_count_exceeding_available_records() -> None:
    """A player count larger than the complete records is truncated.

    ARK: Survival Evolved server 39620417 declared 55 players in A2S_PLAYER but
    sent only 54 complete records before EOF; the declared missing record must
    not be silently omitted or synthesized.
    """
    payload = b"\x02\x00Alice\x00" + struct.pack("<if", 12, 1.5)

    with pytest.raises(EOFError):
        ClientEventPlayers.from_reader(Reader(payload))


def test_rules_parses_raw_byte_names_and_values() -> None:
    """Rules returns raw bytes for names and values, including empty ones."""
    payload = rules_payload(
        [
            (b"empty_value", b""),
            (b"", b"empty_name"),
            (b"binary\xffname", b"\x01\xffvalue"),
        ],
    )
    event = ClientEventRules.from_reader(Reader(payload))
    assert event.rules == {
        b"empty_value": b"",
        b"": b"empty_name",
        b"binary\xffname": b"\x01\xffvalue",
    }


def test_rules_zero_pairs_is_valid() -> None:
    """A rules payload with a zero count is valid."""
    event = ClientEventRules.from_reader(Reader(b"\x00\x00"))
    assert event == ClientEventRules(rules={})


def test_rules_repeated_name_last_value_wins() -> None:
    """If a rule name repeats, the last value wins."""
    payload = rules_payload(
        [
            (b"key", b"first"),
            (b"other", b"value"),
            (b"key", b"second"),
        ],
    )
    event = ClientEventRules.from_reader(Reader(payload))
    assert event.rules == {b"key": b"second", b"other": b"value"}


def test_rules_remain_bytes_until_decode_is_called() -> None:
    """Rules are not decoded as UTF-8 until ClientEventRules.decode() is called."""
    payload = rules_payload([("n\u00e4me".encode(), "v\u00e4lue".encode())])
    event = ClientEventRules.from_reader(Reader(payload))
    assert event.rules == {b"n\xc3\xa4me": b"v\xc3\xa4lue"}
    assert event.decode() == {"n\u00e4me": "v\u00e4lue"}


@pytest.mark.parametrize(
    "payload",
    [
        b"\x41\x00",
        b"\x49",
        b"\x6d",
        b"\x44\x01",
        b"\x45\x01\x00",
    ],
)
def test_protocol_translates_truncated_payloads_to_payload_error(
    payload: bytes,
) -> None:
    """Truncated payloads raise PayloadError through the protocol interface."""
    protocol = A2SClientProtocol()
    _expect_raises(
        PayloadError,
        lambda: protocol.receive_datagram(SIMPLE_HEADER + payload),
    )


@pytest.mark.parametrize(
    "payload",
    [
        b"\x41" + challenge_payload(1) + b"\x00",
        b"\x49" + source_info_payload(extra=edf()) + b"\x00",
        b"\x6d" + goldsource_info_payload() + b"\x00",
        b"\x44" + players_payload([]) + b"\x00",
        b"\x45" + rules_payload([]) + b"\x00",
    ],
)
def test_protocol_rejects_trailing_payload_bytes(payload: bytes) -> None:
    """Unexpected trailing payload bytes raise PayloadError through the protocol."""
    protocol = A2SClientProtocol()
    _expect_raises(
        PayloadError,
        lambda: protocol.receive_datagram(SIMPLE_HEADER + payload),
    )


@pytest.mark.parametrize(
    "payload",
    [
        b"\x49" + source_info_payload(extra=b"\x02"),
        b"\x49" + source_info_payload(visibility=2),
        b"\x6d" + goldsource_info_payload(environment=b"X"),
        b"\x6d" + goldsource_info_payload(mod_presence=2),
    ],
)
def test_protocol_rejects_invalid_payload_values_as_payload_error(
    payload: bytes,
) -> None:
    """Invalid payload values, including unknown uppercase enums, raise PayloadError."""
    protocol = A2SClientProtocol()
    _expect_raises(
        PayloadError,
        lambda: protocol.receive_datagram(SIMPLE_HEADER + payload),
    )


def test_header_type_int_enum_values() -> None:
    """HeaderType is an IntEnum with SIMPLE=-1 and MULTI=-2."""
    assert issubclass(HeaderType, IntEnum)
    assert HeaderType.SIMPLE == -1
    assert HeaderType.MULTI == -2


def test_header_and_compression_value_object_attributes() -> None:
    """Header and compression dataclasses expose their documented attributes."""
    assert isinstance(Header(), Header)
    assert isinstance(SimpleHeader(), SimpleHeader)

    compression = Compression(size=1024, checksum=0xDEADBEEF)
    assert compression.size == 1024
    assert compression.checksum == 0xDEADBEEF

    header = MultiHeader(
        id=7,
        current=2,
        total=5,
        size=1248,
        compressed=compression,
    )
    assert header.id == 7
    assert header.current == 2
    assert header.total == 5
    assert header.size == 1248
    assert header.compressed == compression
    assert (
        MultiHeader(
            id=8,
            current=0,
            total=1,
            size=1248,
            compressed=None,
        ).compressed
        is None
    )

    goldsource = MultiGoldsourceHeader(id=9, current=1, total=2)
    assert (goldsource.id, goldsource.current, goldsource.total) == (9, 1, 2)


def test_multipart_ids_retain_full_raw_id_with_compression_bit() -> None:
    """MultiHeader and MultiPartResponse retain the raw ID including its high bit."""
    raw_id = 0x8000002A
    compression = Compression(size=10, checksum=99)
    header = MultiHeader(
        id=raw_id,
        current=0,
        total=2,
        size=1248,
        compressed=compression,
    )
    response = MultiPartResponse(id=raw_id, total=2, compressed=compression)
    assert header.id == raw_id
    assert response.id == raw_id
    assert response.compressed == compression

    protocol = A2SClientProtocol()
    part = (
        source_multi_header(
            response_id=raw_id,
            total=2,
            current=0,
            size=1248,
            decompressed_size=10,
            checksum=99,
        )
        + b"x"
    )
    protocol.receive_datagram(part)
    buffered = protocol.invalidate_response(raw_id)
    assert buffered is not None
    assert buffered.id == raw_id
    assert buffered.compressed == Compression(size=10, checksum=99)


def test_client_packet_serializes_header_payload_and_signed_challenge() -> None:
    """ClientPacket bytes are header || payload || signed little-endian challenge."""
    packet = ClientPacket(header=b"HEAD", payload=b"BODY", challenge=0x01020304)
    assert bytes(packet) == b"HEADBODY" + struct.pack("<i", 0x01020304)
    assert bytes(ClientPacket(header=b"H", payload=b"P", challenge=-5)) == b"HP" + (
        struct.pack("<i", -5)
    )


@pytest.mark.parametrize("challenge", [-(2**31), 2**31 - 1])
def test_client_packet_accepts_signed_32_bit_challenge_bounds(
    challenge: int,
) -> None:
    """Challenges at the signed 32-bit boundaries serialize successfully."""
    packet = ClientPacket(header=b"", payload=b"", challenge=challenge)
    assert bytes(packet) == struct.pack("<i", challenge)


@pytest.mark.parametrize("challenge", [-(2**31) - 1, 2**31, 2**40])
def test_client_packet_rejects_out_of_range_challenge(challenge: int) -> None:
    """A challenge outside the signed 32-bit range raises OverflowError."""
    packet = ClientPacket(header=b"", payload=b"", challenge=challenge)
    _expect_raises(OverflowError, lambda: bytes(packet))


@pytest.mark.parametrize("raw", [0xFFFFFFFF, 0x80000000, 0x7FFFFFFF])
def test_parsed_challenge_is_signed_32_bit_integer(raw: int) -> None:
    """Parsed challenge bytes are interpreted as a signed 32-bit integer."""
    expected = struct.unpack("<i", struct.pack("<I", raw))[0]
    event = ClientEventChallenge.from_reader(Reader(struct.pack("<I", raw)))
    assert event.challenge == expected


@pytest.mark.parametrize(
    ("packet_factory", "header", "payload"),
    [
        (ClientPacketInfo, b"\xff\xff\xff\xff\x54", b"Source Engine Query\x00"),
        (ClientPacketPlayers, b"\xff\xff\xff\xff\x55", b""),
        (ClientPacketRules, b"\xff\xff\xff\xff\x56", b""),
    ],
)
def test_concrete_client_packets_have_fixed_header_and_payload(
    packet_factory: Callable[..., ClientPacket],
    header: bytes,
    payload: bytes,
) -> None:
    """Concrete client packets fix their header and payload and default challenge to -1."""
    packet = packet_factory()
    assert packet.header == header
    assert packet.payload == payload
    assert packet.challenge == -1
    assert bytes(packet) == header + payload + struct.pack("<i", -1)

    custom = packet_factory(challenge=123)
    assert custom.challenge == 123
    assert bytes(custom) == header + payload + struct.pack("<i", 123)


@pytest.mark.parametrize(
    "packet_factory",
    [ClientPacketInfo, ClientPacketPlayers, ClientPacketRules],
)
def test_concrete_client_packets_reject_header_and_payload_arguments(
    packet_factory: Callable[..., ClientPacket],
) -> None:
    """Concrete client packets do not accept header or payload constructor args."""
    _expect_raises(TypeError, lambda: packet_factory(header=b"x"))
    _expect_raises(TypeError, lambda: packet_factory(payload=b"x"))


def test_readable_is_runtime_checkable_protocol() -> None:
    """Readable is a runtime-checkable protocol with a read method."""
    assert isinstance(ChunkedReadable([b"abc"]), Readable)
    assert not isinstance(object(), Readable)


@pytest.mark.parametrize(
    "data",
    [b"abc", bytearray(b"abc"), memoryview(b"abc")],
)
def test_reader_accepts_bytes_like_inputs(
    data: bytes | bytearray | memoryview,
) -> None:
    """Reader accepts bytes, bytearray, and memoryview inputs."""
    reader = Reader(cast("bytes", data))
    assert reader.read() == b"abc"


def test_reader_accepts_readable_and_reads_sequentially() -> None:
    """Reader accepts a Readable and consumes it sequentially."""
    reader = Reader(ChunkedReadable([b"ab", b"cd"]))
    assert reader.read(2) == b"ab"
    assert reader.read(2) == b"cd"
    assert reader.read() == b""


@pytest.mark.parametrize("data", [123, None, "abc", object(), [1, 2]])
def test_reader_rejects_non_readable_objects(data: object) -> None:
    """Reader raises TypeError for non-Readable objects other than bytes-like inputs."""
    _expect_raises(TypeError, lambda: Reader(cast("bytes", data)))


def test_reader_read_negative_returns_all_remaining_bytes() -> None:
    """Reader.read with a negative n returns all remaining bytes."""
    reader = Reader(b"abcdef")
    assert reader.read(2) == b"ab"
    assert reader.read(-1) == b"cdef"
    assert reader.read(-7) == b""


def test_reader_read_loops_over_short_chunks_until_exact_length() -> None:
    """Short chunks before EOF are not by themselves an error."""
    reader = Reader(ChunkedReadable([b"ab", b"cd", b"ef"]))
    assert reader.read(5) == b"abcde"


def test_reader_read_exact_zero_bytes() -> None:
    """Reader.read(0) returns b'' without consuming bytes."""
    reader = Reader(b"abc")
    assert reader.read(0) == b""
    assert reader.read() == b"abc"


def test_reader_read_eof_before_n_consumes_collected_bytes() -> None:
    """EOF before n bytes raises EOFError and has consumed all collected bytes."""
    reader = Reader(ChunkedReadable([b"ab", b"cd"]))
    _expect_raises(EOFError, lambda: reader.read(5))
    assert reader.read() == b""


def test_reader_read_eof_on_empty_stream_raises_for_positive_n() -> None:
    """Reading a positive number of bytes from an empty stream raises EOFError."""
    _expect_raises(EOFError, lambda: Reader(b"").read(1))


def test_reader_ensure_eof_accepts_exhausted_reader() -> None:
    """Reader.ensure_eof returns when no unread bytes remain."""
    reader = Reader(b"ab")
    assert reader.read(2) == b"ab"
    reader.ensure_eof()
    reader.ensure_eof()


def test_reader_ensure_eof_rejects_unread_bytes() -> None:
    """Reader.ensure_eof raises UnexpectedTrailingDataError with remaining bytes."""
    reader = Reader(b"abcd")
    assert reader.read(2) == b"ab"
    with pytest.raises(UnexpectedTrailingDataError) as exc_info:
        reader.ensure_eof()

    assert exc_info.value.data == b"cd"


@pytest.mark.parametrize(
    ("method", "data", "expected"),
    [
        ("read_byte", b"\x80", 128),
        ("read_byte", b"\xff", 255),
        ("read_short", b"\xff\xff", -1),
        ("read_short", b"\x00\x80", -32768),
        ("read_ushort", b"\xff\xff", 65535),
        ("read_ushort", b"\x01\x02", 513),
        ("read_long", b"\xff\xff\xff\xff", -1),
        ("read_long", b"\x78\x56\x34\x12", 0x12345678),
        ("read_ulong", b"\xff\xff\xff\xff", 2**32 - 1),
        ("read_uint64", b"\xff" * 8, 2**64 - 1),
        ("read_float", struct.pack("<f", 1.5), 1.5),
        ("read_char", b"A", "A"),
    ],
)
def test_fixed_width_readers_decode_little_endian_values(
    method: str,
    data: bytes,
    expected: object,
) -> None:
    """Fixed-width readers decode their declared little-endian formats."""
    reader = Reader(data)
    assert getattr(reader, method)() == expected


@pytest.mark.parametrize(
    ("method", "data"),
    [
        ("read_byte", b""),
        ("read_short", b"\x01"),
        ("read_ushort", b"\x01"),
        ("read_long", b"\x01\x02\x03"),
        ("read_ulong", b"\x01\x02\x03"),
        ("read_uint64", b"\x00" * 7),
        ("read_float", b"\x00\x00\x00"),
        ("read_char", b""),
    ],
)
def test_fixed_width_readers_raise_eof_when_truncated(
    method: str,
    data: bytes,
) -> None:
    """All fixed-width readers raise EOFError when truncated."""
    reader = Reader(data)
    _expect_raises(EOFError, getattr(reader, method))


@pytest.mark.parametrize("data", [b"\x80", b"\xff"])
def test_read_char_rejects_non_ascii_bytes(data: bytes) -> None:
    """read_char decodes strict ASCII and rejects non-ASCII bytes."""
    reader = Reader(data)
    _expect_raises(UnicodeDecodeError, reader.read_char)


def test_read_null_returns_zero_and_consumes_byte() -> None:
    """read_null returns 0 and consumes one null byte."""
    reader = Reader(b"\x00rest")
    assert reader.read_null() == 0
    assert reader.read() == b"rest"


def test_read_null_rejects_nonzero_byte() -> None:
    """read_null raises ValueError when the byte is nonzero."""
    reader = Reader(b"\x01")
    with pytest.raises(ExpectedNullByteError) as exc_info:
        reader.read_null()
    assert exc_info.value.value == 1


def test_read_null_raises_eof_when_absent() -> None:
    """read_null raises EOFError at an empty stream."""
    _expect_raises(EOFError, lambda: Reader(b"").read_null())


def test_read_null_string_returns_bytes_and_consumes_terminator() -> None:
    """read_null_string returns bytes before the zero byte and consumes it."""
    reader = Reader(b"abc\x00rest")
    assert reader.read_null_string() == b"abc"
    assert reader.read() == b"rest"
    assert Reader(b"\x00").read_null_string() == b""


def test_read_null_string_raises_eof_without_terminator() -> None:
    """read_null_string raises EOFError if the terminator is absent."""
    _expect_raises(EOFError, lambda: Reader(b"abc").read_null_string())


def test_read_null_utf8_decodes_with_replacement() -> None:
    """read_null_utf8 decodes with UTF-8 replacement on invalid bytes."""
    assert Reader(b"valid\xc3\xa4\x00").read_null_utf8() == "valid\u00e4"
    assert Reader(b"bad\xff\x00").read_null_utf8() == "bad\ufffd"


def test_read_until_consumes_separator_and_returns_preceding_bytes() -> None:
    """read_until returns bytes before the first separator and consumes it."""
    reader = Reader(b"ab,cd,ef")
    assert reader.read_until(ord(",")) == b"ab"
    assert reader.read() == b"cd,ef"
    assert Reader(b",rest").read_until(ord(",")) == b""


def test_read_until_accepts_separator_boundaries() -> None:
    """read_until accepts integer separators in the inclusive range 0..255."""
    assert Reader(b"ab\x00rest").read_until(0) == b"ab"
    reader = Reader(b"ab\xffrest")
    assert reader.read_until(255) == b"ab"
    assert reader.read() == b"rest"


@pytest.mark.parametrize("sep", [-1, 256, 1000])
def test_read_until_rejects_out_of_range_integer_separator(sep: int) -> None:
    """read_until raises ValueError for integer separators outside 0..255."""
    reader = Reader(b"abc")
    _expect_raises(ValueError, lambda: reader.read_until(sep))


@pytest.mark.parametrize("sep", [1.0, "a", None, b"a"])
def test_read_until_rejects_non_integer_separator(sep: object) -> None:
    """read_until raises TypeError for non-integer separators."""
    reader = Reader(b"abc\xff")
    _expect_raises(TypeError, lambda: reader.read_until(cast("int", sep)))


def test_read_until_raises_eof_when_separator_absent() -> None:
    """read_until raises EOFError when the separator is absent."""
    reader = Reader(b"abc")
    _expect_raises(EOFError, lambda: reader.read_until(ord("x")))


@pytest.mark.parametrize(
    ("method", "data", "expected"),
    [
        ("read_varchar1", b"\x03abcREST", b"abc"),
        ("read_varchar2", b"\x03\x00abcREST", b"abc"),
        ("read_varchar4", b"\x03\x00\x00\x00abcREST", b"abc"),
        ("read_varchar8", b"\x03\x00\x00\x00\x00\x00\x00\x00abcREST", b"abc"),
    ],
)
def test_varchar_readers_consume_unsigned_length_then_body(
    method: str,
    data: bytes,
    expected: bytes,
) -> None:
    """Varchar readers read their declared unsigned length then exact body bytes."""
    reader = Reader(data)
    assert getattr(reader, method)() == expected
    assert reader.read() == b"REST"


@pytest.mark.parametrize(
    ("method", "data"),
    [
        ("read_varchar1", b""),
        ("read_varchar1", b"\x03ab"),
        ("read_varchar2", b"\x01"),
        ("read_varchar2", b"\x03\x00ab"),
        ("read_varchar4", b"\x01\x00\x00"),
        ("read_varchar4", b"\x03\x00\x00\x00ab"),
        ("read_varchar8", b"\x01\x00\x00\x00\x00\x00\x00"),
        ("read_varchar8", b"\x03\x00\x00\x00\x00\x00\x00\x00ab"),
    ],
)
def test_varchar_readers_raise_eof_on_length_or_body_truncation(
    method: str,
    data: bytes,
) -> None:
    """Truncation of either the varchar length or body raises EOFError."""
    reader = Reader(data)
    _expect_raises(EOFError, getattr(reader, method))


def test_varchar_reader_handles_short_chunks() -> None:
    """Varchar body reads loop over short chunks."""
    reader = Reader(ChunkedReadable([b"\x03", b"a", b"b", b"c"]))
    assert reader.read_varchar1() == b"abc"


def test_varchar_eof_consumption_matches_reader_read_rules() -> None:
    """Truncated varchar body consumes all bytes collected before EOF."""
    reader = Reader(ChunkedReadable([b"\x03", b"a", b"b"]))
    _expect_raises(EOFError, reader.read_varchar1)
    assert reader.read() == b""


def test_client_event_has_no_from_reader_and_difficulty_uses_from_int() -> None:
    """ClientEvent has no from_reader(), and Arma3Difficulty uses from_int()."""
    assert not hasattr(ClientEvent, "from_reader")
    assert hasattr(Arma3Difficulty, "from_int")
    assert not hasattr(Arma3Difficulty, "from_reader")


@pytest.mark.parametrize(
    ("parser", "valid_data"),
    [
        (ClientEventChallenge.from_reader, challenge_payload(1)),
        (ClientEventInfo.from_reader, source_info_payload(extra=edf())),
        (ClientEventGoldsourceInfo.from_reader, goldsource_info_payload()),
        (ClientEventPlayers.from_reader, players_payload([])),
        (ClientEventRules.from_reader, rules_payload([])),
    ],
)
def test_top_level_payload_parsers_reject_trailing_data(
    parser: object,
    valid_data: bytes,
) -> None:
    """Top-level payload parsers consume the complete payload and reject trailing data."""
    assert callable(parser)
    call = cast("Callable[[Reader], object]", parser)
    with pytest.raises(UnexpectedTrailingDataError) as exc_info:
        call(Reader(valid_data + b"\x00\xff"))
    assert exc_info.value.data == b"\x00\xff"
    assert str(exc_info.value) == "Unexpected trailing data: 2 unread bytes"


@pytest.mark.parametrize(
    "parser",
    [
        ClientEventChallenge.from_reader,
        ClientEventInfo.from_reader,
        ClientEventGoldsourceInfo.from_reader,
        ClientEventPlayers.from_reader,
        ClientEventRules.from_reader,
    ],
)
def test_top_level_payload_parsers_raise_eof_on_truncation(parser: object) -> None:
    """Top-level payload parsers raise EOFError for truncated input."""
    assert callable(parser)
    call = cast("Callable[[Reader], object]", parser)
    _expect_raises(EOFError, lambda: call(Reader(b"")))


def test_top_level_payload_parser_raises_value_error_for_malformed_data() -> None:
    """Top-level payload parsers raise ValueError for malformed field data."""
    payload = source_info_payload(server_type=b"x")
    with pytest.raises(UnknownEnumValueError) as exc_info:
        ClientEventInfo.from_reader(Reader(payload))
    assert exc_info.value.enum == "ServerType"
    assert exc_info.value.value == ord("x")


def test_extra_info_nested_helper_leaves_enclosing_bytes() -> None:
    """ExtraInfo.from_reader consumes exactly its selected fields."""
    reader = Reader(struct.pack("<H", 513) + b"enclosing")
    extra = ExtraInfo.from_reader(reader, 0x80)
    assert extra.port == 513
    assert reader.read() == b"enclosing"


def test_goldsource_mod_nested_helper_leaves_enclosing_bytes() -> None:
    """GoldsourceMod.from_reader consumes exactly one mod record."""
    mod_bytes = goldsource_mod_payload(
        link=b"link",
        download_link=b"download",
        version=3,
        size=4,
        mod_type=1,
        dll=0,
    )
    reader = Reader(mod_bytes + b"enclosing")
    mod = GoldsourceMod.from_reader(reader)
    assert mod == GoldsourceMod(
        link="link",
        download_link="download",
        version=3,
        size=4,
        type=GoldsourceModType.MULTIPLAYER_ONLY,
        dll=GoldsourceModDLL.NATIVE,
    )
    assert reader.read() == b"enclosing"


def test_arma3_mod_nested_helper_leaves_enclosing_bytes() -> None:
    """Arma3Mod.from_reader consumes exactly one mod record."""
    mod_bytes = arma3_mod_payload(
        mod_hash=0x01020304,
        dlc=True,
        steam_id=0x0A0B0C0D,
        name=b"Mod",
    )
    reader = Reader(mod_bytes + b"enclosing")
    mod = Arma3Mod.from_reader(reader)
    assert mod == Arma3Mod(
        hash=0x01020304,
        dlc=True,
        steam_id=0x0A0B0C0D,
        name="Mod",
    )
    assert reader.read() == b"enclosing"


def test_arma3_rules_top_level_parser_rejects_trailing_data() -> None:
    """Arma3Rules.from_rules consumes assembled rules and rejects trailing bytes."""
    parsed = Arma3Rules.from_rules(arma3_rules_mapping(MINIMAL_ARMA3_PAYLOAD))
    assert parsed.version == 3
    _expect_raises(
        ValueError,
        lambda: Arma3Rules.from_rules(
            arma3_rules_mapping(MINIMAL_ARMA3_PAYLOAD + b"\x00"),
        ),
    )


def test_arma3_rules_top_level_parser_raises_eof_on_truncation() -> None:
    """Arma3Rules.from_rules raises EOFError for truncated assembled data."""
    _expect_raises(
        EOFError,
        lambda: Arma3Rules.from_rules(arma3_rules_mapping(b"\x03")),
    )
