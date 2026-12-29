"""Conformance tests for the public API, value objects, and runtime constraints."""

from __future__ import annotations

import asyncio
import dataclasses
import importlib.metadata
import inspect
import itertools
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from typing import Any, cast, get_origin, get_type_hints

import pytest

import little_a2s
from little_a2s import (
    A2S,
    VAC,
    A2SClientProtocol,
    A2SGoldsource,
    A2SGoldsourceClientProtocol,
    Arma3Difficulty,
    Arma3DLC,
    Arma3Mod,
    Arma3Rules,
    AsyncA2S,
    ChallengeError,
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
    Error,
    Event,
    ExtraInfo,
    GoldsourceMod,
    GoldsourceModDLL,
    GoldsourceModType,
    Header,
    HeaderType,
    MultiGoldsourceHeader,
    MultiHeader,
    MultiPartResponse,
    Packet,
    PayloadError,
    Player,
    Readable,
    Reader,
    ServerType,
    SimpleHeader,
    Visibility,
    filter_type,
    first,
    last,
)

PUBLIC_EXPORTS = [
    "A2S",
    "A2SGoldsource",
    "AsyncA2S",
    "AsyncA2SGoldsource",
    "filter_type",
    "first",
    "last",
    "Error",
    "PayloadError",
    "ChallengeError",
    "Event",
    "ClientEvent",
    "ClientEventChallenge",
    "ClientEventGoldsourceInfo",
    "ClientEventInfo",
    "ClientEventPlayers",
    "ClientEventRules",
    "ExtraInfo",
    "GoldsourceMod",
    "GoldsourceModDLL",
    "GoldsourceModType",
    "Player",
    "ServerType",
    "Environment",
    "Visibility",
    "VAC",
    "Compression",
    "Header",
    "HeaderType",
    "MultiGoldsourceHeader",
    "MultiHeader",
    "SimpleHeader",
    "Packet",
    "ClientPacket",
    "ClientPacketInfo",
    "ClientPacketPlayers",
    "ClientPacketRules",
    "Dialect",
    "A2SClientProtocol",
    "A2SGoldsourceClientProtocol",
    "MultiPartResponse",
    "Readable",
    "Reader",
    "Arma3DLC",
    "Arma3Difficulty",
    "Arma3Mod",
    "Arma3Rules",
    "__version__",
]

ALL_DATACLASSES: list[type[Any]] = [
    Header,
    SimpleHeader,
    Compression,
    MultiHeader,
    MultiGoldsourceHeader,
    ExtraInfo,
    GoldsourceMod,
    Player,
    ClientEventChallenge,
    ClientEventInfo,
    ClientEventGoldsourceInfo,
    ClientEventPlayers,
    ClientEventRules,
    Packet,
    ClientPacket,
    ClientPacketInfo,
    ClientPacketPlayers,
    ClientPacketRules,
    MultiPartResponse,
    Arma3Rules,
    Arma3Mod,
    Arma3Difficulty,
]

COLLECTION_DATACLASSES: list[type[Any]] = [
    ClientEventPlayers,
    ClientEventRules,
    Arma3Rules,
]

FROZEN_DATACLASSES: list[type[Any]] = [
    cls
    for cls in ALL_DATACLASSES
    if cls not in COLLECTION_DATACLASSES and cls is not MultiPartResponse
]


def _difficulty() -> Arma3Difficulty:
    return Arma3Difficulty(
        difficulty=1,
        skill=2,
        advanced_flight_model=False,
        third_person_view=True,
        weapon_crosshair=False,
    )


def _arma3_mod() -> Arma3Mod:
    return Arma3Mod(hash=1, dlc=False, steam_id=2, name="mod")


def _sample_kwargs(cls: type[Any]) -> dict[str, Any]:
    samples: dict[type[Any], dict[str, Any]] = {
        Header: {},
        SimpleHeader: {},
        Compression: {"size": 16, "checksum": 0x1234},
        MultiHeader: {
            "id": 0x80000001,
            "current": 0,
            "total": 2,
            "size": 1248,
            "compressed": Compression(size=16, checksum=0x1234),
        },
        MultiGoldsourceHeader: {"id": 1, "current": 0, "total": 2},
        ExtraInfo: {},
        GoldsourceMod: {
            "link": "https://example.invalid",
            "download_link": "https://example.invalid",
            "version": 7,
            "size": 1024,
            "type": GoldsourceModType.SINGLE_AND_MULTIPLAYER,
            "dll": GoldsourceModDLL.NATIVE,
        },
        Player: {"index": 1, "name": "player", "score": 2, "duration": 1.5},
        ClientEventChallenge: {"challenge": -7},
        ClientEventInfo: {
            "protocol": 17,
            "name": "Server",
            "map": "map",
            "folder": "folder",
            "game": "game",
            "id": 730,
            "players": 2,
            "max_players": 16,
            "bots": 1,
            "type": ServerType.DEDICATED,
            "environment": Environment.LINUX,
            "visibility": Visibility.PUBLIC,
            "vac": VAC.SECURE,
            "version": "1.0",
            "extra": None,
        },
        ClientEventGoldsourceInfo: {
            "address": "127.0.0.1:27015",
            "name": "Server",
            "map": "map",
            "folder": "folder",
            "game": "game",
            "players": 1,
            "max_players": 8,
            "protocol": 47,
            "type": ServerType.LISTEN,
            "environment": Environment.WINDOWS,
            "visibility": Visibility.PRIVATE,
            "mod": None,
            "vac": VAC.INSECURE,
            "bots": 0,
        },
        ClientEventPlayers: {
            "players": [Player(index=1, name="player", score=2, duration=1.5)],
        },
        ClientEventRules: {"rules": {b"key": b"value"}},
        Packet: {},
        ClientPacket: {"header": b"\xff\xff\xff\xff\x54", "payload": b"x", "challenge": -1},
        ClientPacketInfo: {"challenge": -1},
        ClientPacketPlayers: {"challenge": -1},
        ClientPacketRules: {"challenge": -1},
        MultiPartResponse: {"id": 1, "total": 2, "compressed": None},
        Arma3Rules: {
            "version": 3,
            "overflow": 0,
            "dlc": Arma3DLC.KART,
            "difficulty": _difficulty(),
            "dlc_hashes": [1],
            "mods": [_arma3_mod()],
            "signatures": ["key"],
            "description": "DayZ description",
        },
        Arma3Mod: {"hash": 1, "dlc": False, "steam_id": 2, "name": "mod"},
        Arma3Difficulty: {
            "difficulty": 1,
            "skill": 2,
            "advanced_flight_model": False,
            "third_person_view": True,
            "weapon_crosshair": False,
        },
    }
    return dict(samples[cls])


EXPECTED_FIELDS: dict[type[Any], set[str]] = {
    Header: set(),
    SimpleHeader: set(),
    Compression: {"size", "checksum"},
    MultiHeader: {"id", "current", "total", "size", "compressed"},
    MultiGoldsourceHeader: {"id", "current", "total"},
    ExtraInfo: {
        "port",
        "steam_id",
        "spectator_port",
        "spectator_name",
        "keywords",
        "game_id",
    },
    GoldsourceMod: {"link", "download_link", "version", "size", "type", "dll"},
    Player: {"index", "name", "score", "duration"},
    ClientEventChallenge: {"challenge"},
    ClientEventInfo: {
        "protocol",
        "name",
        "map",
        "folder",
        "game",
        "id",
        "players",
        "max_players",
        "bots",
        "type",
        "environment",
        "visibility",
        "vac",
        "version",
        "extra",
    },
    ClientEventGoldsourceInfo: {
        "address",
        "name",
        "map",
        "folder",
        "game",
        "players",
        "max_players",
        "protocol",
        "type",
        "environment",
        "visibility",
        "mod",
        "vac",
        "bots",
    },
    ClientEventPlayers: {"players"},
    ClientEventRules: {"rules"},
    Packet: set(),
    ClientPacket: {"header", "payload", "challenge"},
    ClientPacketInfo: {"header", "payload", "challenge"},
    ClientPacketPlayers: {"header", "payload", "challenge"},
    ClientPacketRules: {"header", "payload", "challenge"},
    MultiPartResponse: {"id", "total", "compressed", "payloads"},
    Arma3Rules: {
        "version",
        "overflow",
        "dlc",
        "difficulty",
        "dlc_hashes",
        "mods",
        "signatures",
        "description",
    },
    Arma3Mod: {"hash", "dlc", "steam_id", "name"},
    Arma3Difficulty: {
        "difficulty",
        "skill",
        "advanced_flight_model",
        "third_person_view",
        "weapon_crosshair",
    },
}

EXPECTED_FIELD_TYPES: dict[type[Any], dict[str, Any]] = {
    Compression: {"size": int, "checksum": int},
    MultiHeader: {
        "id": int,
        "current": int,
        "total": int,
        "size": int,
        "compressed": Compression | None,
    },
    MultiGoldsourceHeader: {"id": int, "current": int, "total": int},
    ExtraInfo: {
        "port": int | None,
        "steam_id": int | None,
        "spectator_port": int | None,
        "spectator_name": str | None,
        "keywords": str | None,
        "game_id": int | None,
    },
    GoldsourceMod: {
        "link": str,
        "download_link": str,
        "version": int,
        "size": int,
        "type": GoldsourceModType,
        "dll": GoldsourceModDLL,
    },
    Player: {"index": int, "name": str, "score": int, "duration": float},
    ClientEventChallenge: {"challenge": int},
    ClientEventInfo: {
        "protocol": int,
        "name": str,
        "map": str,
        "folder": str,
        "game": str,
        "id": int,
        "players": int,
        "max_players": int,
        "bots": int,
        "type": ServerType,
        "environment": Environment,
        "visibility": Visibility,
        "vac": VAC,
        "version": str,
        "extra": ExtraInfo | None,
    },
    ClientEventGoldsourceInfo: {
        "address": str,
        "name": str,
        "map": str,
        "folder": str,
        "game": str,
        "players": int,
        "max_players": int,
        "protocol": int,
        "type": ServerType,
        "environment": Environment,
        "visibility": Visibility,
        "mod": GoldsourceMod | None,
        "vac": VAC,
        "bots": int,
    },
    ClientPacket: {"header": bytes, "payload": bytes, "challenge": int},
    ClientPacketInfo: {"header": bytes, "payload": bytes, "challenge": int},
    ClientPacketPlayers: {"header": bytes, "payload": bytes, "challenge": int},
    ClientPacketRules: {"header": bytes, "payload": bytes, "challenge": int},
    MultiPartResponse: {
        "id": int,
        "total": int,
        "compressed": Compression | None,
        "payloads": dict[int, bytes],
    },
    Arma3Mod: {"hash": int, "dlc": bool, "steam_id": int, "name": str},
    Arma3Difficulty: {
        "difficulty": int,
        "skill": int,
        "advanced_flight_model": bool,
        "third_person_view": bool,
        "weapon_crosshair": bool,
    },
}

EXPECTED_ENUMS: dict[type[Any], dict[str, int]] = {
    HeaderType: {"SIMPLE": -1, "MULTI": -2},
    ServerType: {"DEDICATED": ord("d"), "LISTEN": ord("l"), "RELAY": ord("p")},
    Environment: {
        "LINUX": ord("l"),
        "WINDOWS": ord("w"),
        "MACOS_M": ord("m"),
        "MACOS_O": ord("o"),
    },
    Visibility: {"PUBLIC": 0, "PRIVATE": 1},
    VAC: {"INSECURE": 0, "SECURE": 1},
    GoldsourceModType: {"SINGLE_AND_MULTIPLAYER": 0, "MULTIPLAYER_ONLY": 1},
    GoldsourceModDLL: {"NATIVE": 0, "EXTENSION": 1},
    Arma3DLC: {
        "KART": 0x1,
        "MARKSMEN": 0x2,
        "HELI": 0x4,
        "CURATOR": 0x8,
        "EXPANSION": 0x10,
        "JETS": 0x20,
        "ORANGE": 0x40,
        "ARGO": 0x80,
        "TACOPS": 0x100,
        "TANKS": 0x200,
        "CONTACT": 0x400,
        "ENOCH": 0x800,
        "ART_OF_WAR": 0x1000,
    },
}


def _simple(payload: bytes) -> bytes:
    return b"\xff\xff\xff\xff" + payload


def _source_info_payload(
    *,
    server_type: int = ord("d"),
    environment: int = ord("l"),
    visibility: int = 0,
    vac: int = 1,
    extra: bytes = b"",
) -> bytes:
    return (
        b"\x11"
        b"Name\0Map\0Folder\0Game\0"
        + struct.pack("<H", 730)
        + bytes([2, 16, 1, server_type, environment, visibility, vac])
        + b"1.0\0"
        + extra
    )


def _goldsource_mod_record() -> bytes:
    return b"https://link\0https://download\0\x00" + struct.pack("<II", 7, 1024) + bytes([0, 1])


def _goldsource_info_payload(
    *,
    server_type: int = ord("d"),
    environment: int = ord("l"),
    mod_presence: int = 0,
    trailing: bytes = b"",
) -> bytes:
    data = b"127.0.0.1:27015\0Name\0Map\0Folder\0Game\0" + bytes(
        [1, 8, 47, server_type, environment, 0, mod_presence],
    )
    if mod_presence == 1:
        data += _goldsource_mod_record()
    return data + bytes([0, 0]) + trailing


def _players_payload(
    records: list[tuple[int, str, int, float]],
    *,
    trailing: bytes = b"",
) -> bytes:
    data = bytes([len(records)])
    for index, name, score, duration in records:
        data += bytes([index]) + name.encode() + b"\0" + struct.pack("<if", score, duration)
    return data + trailing


def _rules_payload(
    pairs: list[tuple[bytes, bytes]],
    *,
    trailing: bytes = b"",
) -> bytes:
    data = struct.pack("<H", len(pairs))
    for name, value in pairs:
        data += name + b"\0" + value + b"\0"
    return data + trailing


def _arma3_mod_record(
    *,
    hash_: int = 0x01020304,
    dlc: bool = False,
    steam_id: int = 0x12345678,
    name: str = "mod",
) -> bytes:
    name_bytes = name.encode()
    length_byte = (0x10 if dlc else 0) | 4
    return (
        struct.pack("<I", hash_)
        + bytes([length_byte])
        + steam_id.to_bytes(4, "little")
        + bytes([len(name_bytes)])
        + name_bytes
    )


def _arma3_rules_mapping(data: bytes) -> dict[bytes, bytes]:
    return {b"\x01\x01": data}


VALID_ARMA3_V2 = b"\x02\x00\x00\x00\x00\x00"


@pytest.mark.parametrize("name", PUBLIC_EXPORTS)
def test_public_exports_are_present(name: str) -> None:
    """The documented top-level public API names are exported.

    Requirement: API-001
    """
    assert hasattr(little_a2s, name), f"little_a2s.{name} is missing"


def test_version_is_valid_for_installed_distribution() -> None:
    """The package version matches the installed distribution and is non-empty.

    Requirement: API-001
    """
    version = little_a2s.__version__
    assert isinstance(version, str)
    assert version != ""
    assert re.match(r"^\d+(\.\d+)+", version)
    assert version == importlib.metadata.version("little-a2s")


def test_module_entry_point_is_executable() -> None:
    """The package can be invoked through python -m little_a2s.

    Requirement: API-001
    """
    result = subprocess.run(
        [sys.executable, "-m", "little_a2s", "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 0


@pytest.mark.parametrize("enum_cls", list(EXPECTED_ENUMS))
def test_enum_members_and_values(enum_cls: type[Any]) -> None:
    """Enums expose exactly the documented members and integer values.

    Requirement: API-001
    """
    expected = EXPECTED_ENUMS[enum_cls]
    actual = {member.name: member.value for member in enum_cls}
    assert actual == expected
    for name, value in expected.items():
        member = getattr(enum_cls, name)
        assert int(member) == value
        assert isinstance(member, int)


@pytest.mark.parametrize("cls", ALL_DATACLASSES)
def test_dataclass_fields_match_field_reference(cls: type[Any]) -> None:
    """Exported dataclasses expose the documented field names, defaults, and types.

    Requirement: API-001, API-002, API-005
    """
    assert dataclasses.is_dataclass(cls)
    fields = dataclasses.fields(cls)
    assert {field.name for field in fields} == EXPECTED_FIELDS[cls]

    defaults: dict[str, object] = {}
    if cls is ExtraInfo:
        defaults = {field.name: None for field in fields}
    elif cls in {ClientPacketInfo, ClientPacketPlayers, ClientPacketRules}:
        defaults = {"challenge": -1}
    elif cls is Arma3Rules:
        defaults = {"description": None}

    for field in fields:
        if field.name == "payloads" and cls is MultiPartResponse:
            assert field.default is dataclasses.MISSING
            assert field.default_factory is not dataclasses.MISSING
        elif field.name in defaults:
            assert field.default == defaults[field.name]
        elif cls in {ClientPacketInfo, ClientPacketPlayers, ClientPacketRules} and field.name in {
            "header",
            "payload",
        }:
            assert field.init is False
        else:
            assert field.default is dataclasses.MISSING
            assert field.default_factory is dataclasses.MISSING

    hints = get_type_hints(cls)
    for field_name, expected_type in EXPECTED_FIELD_TYPES.get(cls, {}).items():
        assert hints[field_name] == expected_type


def test_concrete_client_packet_fixed_fields() -> None:
    """Concrete client packets have fixed non-init header and payload fields.

    Requirement: API-001, API-006
    """
    expected: dict[type[Any], tuple[bytes, bytes]] = {
        ClientPacketInfo: (
            b"\xff\xff\xff\xff\x54",
            b"Source Engine Query\x00",
        ),
        ClientPacketPlayers: (b"\xff\xff\xff\xff\x55", b""),
        ClientPacketRules: (b"\xff\xff\xff\xff\x56", b""),
    }
    for cls, (header, payload) in expected.items():
        packet = cls()
        assert packet.header == header
        assert packet.payload == payload
        assert packet.challenge == -1
        with pytest.raises(TypeError):
            cls(header=b"x")
        with pytest.raises(TypeError):
            cls(payload=b"x")


def test_event_base_classes_are_slotted_markers() -> None:
    """Event and ClientEvent are plain slotted marker base classes.

    Requirement: API-002, API-003
    """
    for cls in (Event, ClientEvent):
        assert not dataclasses.is_dataclass(cls)
        assert cls.__dict__["__slots__"] == ()
        assert not hasattr(cls(), "__dict__")

    assert issubclass(ClientEvent, Event)
    assert issubclass(ClientEventChallenge, ClientEvent)
    assert issubclass(ClientEventInfo, ClientEvent)
    assert issubclass(ClientEventGoldsourceInfo, ClientEvent)
    assert issubclass(ClientEventPlayers, ClientEvent)
    assert issubclass(ClientEventRules, ClientEvent)


@pytest.mark.parametrize("cls", ALL_DATACLASSES)
def test_exported_dataclasses_are_keyword_only_and_slotted(cls: type[Any]) -> None:
    """Every exported dataclass is keyword-only and has no instance __dict__.

    Requirement: API-002
    """
    signature = inspect.signature(cls)
    assert all(
        parameter.kind is inspect.Parameter.KEYWORD_ONLY
        for parameter in signature.parameters.values()
    )
    instance = cls(**_sample_kwargs(cls))
    assert not hasattr(instance, "__dict__")


@pytest.mark.parametrize("cls", ALL_DATACLASSES)
def test_dataclass_equality_is_field_based(cls: type[Any]) -> None:
    """Exported dataclasses compare equal by field values.

    Requirement: API-002
    """
    left = cls(**_sample_kwargs(cls))
    right = cls(**_sample_kwargs(cls))
    assert left == right


def test_dataclass_equality_distinguishes_field_values() -> None:
    """Exported dataclasses compare unequal when a field differs.

    Requirement: API-002
    """
    assert Player(index=1, name="a", score=0, duration=1.0) != Player(
        index=2,
        name="a",
        score=0,
        duration=1.0,
    )
    assert Compression(size=1, checksum=2) != Compression(size=1, checksum=3)
    assert ClientEventChallenge(challenge=1) != ClientEventChallenge(challenge=2)
    assert Arma3Mod(hash=1, dlc=False, steam_id=2, name="a") != Arma3Mod(
        hash=1,
        dlc=True,
        steam_id=2,
        name="a",
    )


@pytest.mark.parametrize("cls", FROZEN_DATACLASSES)
def test_non_collection_dataclasses_are_frozen_and_hashable(cls: type[Any]) -> None:
    """Non-collection exported dataclasses are frozen and hashable by value.

    Requirement: API-003
    """
    instance = cls(**_sample_kwargs(cls))
    assert cls.__dataclass_params__.frozen is True

    for field in dataclasses.fields(instance):
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(instance, field.name, object())

    other = cls(**_sample_kwargs(cls))
    assert hash(instance) == hash(other)


def test_collection_dataclasses_are_mutable_slotted_and_keyword_only() -> None:
    """Collection-bearing dataclasses are mutable, slotted, and keyword-only.

    Requirement: API-004
    """
    for cls in COLLECTION_DATACLASSES:
        assert cls.__dataclass_params__.frozen is False
        assert all(
            parameter.kind is inspect.Parameter.KEYWORD_ONLY
            for parameter in inspect.signature(cls).parameters.values()
        )
        instance = cls(**_sample_kwargs(cls))
        assert not hasattr(instance, "__dict__")

    players = ClientEventPlayers(players=[])
    players.players = [Player(index=1, name="p", score=0, duration=0.0)]
    assert len(players.players) == 1

    rules = ClientEventRules(rules={})
    rules.rules = {b"a": b"b"}
    assert rules.rules == {b"a": b"b"}

    arma = Arma3Rules(**_sample_kwargs(Arma3Rules))
    arma.signatures = ["new"]
    assert arma.signatures == ["new"]


def test_collection_dataclass_annotations_use_immutable_interfaces() -> None:
    """Collection fields are annotated with Sequence or Mapping interfaces.

    Requirement: API-004
    """
    expected = {
        ClientEventPlayers: {"players": (Sequence, (Player,))},
        ClientEventRules: {"rules": (Mapping, (bytes, bytes))},
        Arma3Rules: {
            "dlc_hashes": (Sequence, (int,)),
            "mods": (Sequence, (Arma3Mod,)),
            "signatures": (Sequence, (str,)),
        },
    }
    for cls, fields in expected.items():
        hints = get_type_hints(cls)
        for field_name, (origin, args) in fields.items():
            annotation = hints[field_name]
            assert get_origin(annotation) is origin
            assert getattr(annotation, "__args__", None) == args


def test_collection_dataclasses_retain_backing_collections() -> None:
    """Constructors retain caller-supplied collections without copying them.

    Requirement: API-004, API-005
    """
    player_list = [Player(index=1, name="p", score=0, duration=0.0)]
    players = ClientEventPlayers(players=player_list)
    assert players.players is player_list

    rules_dict = {b"key": b"value"}
    rules = ClientEventRules(rules=rules_dict)
    assert rules.rules is rules_dict

    dlc_hashes: list[int] = []
    mods: list[Arma3Mod] = []
    signatures: list[str] = []
    arma = Arma3Rules(
        version=3,
        overflow=0,
        dlc=Arma3DLC(0),
        difficulty=_difficulty(),
        dlc_hashes=dlc_hashes,
        mods=mods,
        signatures=signatures,
    )
    assert arma.dlc_hashes is dlc_hashes
    assert arma.mods is mods
    assert arma.signatures is signatures


def test_manual_construction_does_not_validate_or_enforce_types() -> None:
    """Manual public dataclass construction performs no extra validation.

    Requirement: API-005
    """
    bad_index: Any = "not-int"
    bad_name: Any = 123
    bad_score: Any = None
    bad_duration: Any = "slow"
    player = Player(index=bad_index, name=bad_name, score=bad_score, duration=bad_duration)
    assert player.index == "not-int"
    assert player.name == 123
    assert player.score is None
    assert player.duration == "slow"

    bad_port: Any = "port"
    extra = ExtraInfo(port=bad_port, steam_id=-1)
    assert extra.port == "port"
    assert extra.steam_id == -1

    bad_hash: Any = "hash"
    bad_dlc: Any = 1
    bad_mod_name: Any = b"bytes"
    mod = Arma3Mod(hash=bad_hash, dlc=bad_dlc, steam_id=-1, name=bad_mod_name)
    assert mod.hash == "hash"
    assert mod.dlc == 1
    assert mod.name == b"bytes"

    packet = ClientPacketInfo(challenge=2**40)
    assert packet.challenge == 2**40
    with pytest.raises(OverflowError):
        bytes(packet)


def test_multipart_response_is_mutable_and_slotted() -> None:
    """MultiPartResponse is keyword-only, slotted, and mutable.

    Requirement: API-005
    """
    assert MultiPartResponse.__dataclass_params__.frozen is False
    assert all(
        parameter.kind is inspect.Parameter.KEYWORD_ONLY
        for parameter in inspect.signature(MultiPartResponse).parameters.values()
    )
    response = MultiPartResponse(id=1, total=2, compressed=None)
    assert not hasattr(response, "__dict__")
    assert response.payloads == {}

    response.id = 2
    response.total = 3
    response.compressed = Compression(size=10, checksum=5)
    response.payloads[0] = b"part"
    assert response.id == 2
    assert response.total == 3
    assert response.compressed == Compression(size=10, checksum=5)
    assert response.payloads == {0: b"part"}

    second = MultiPartResponse(id=2, total=3, compressed=None)
    assert second.payloads == {}
    assert second.payloads is not response.payloads


def test_client_packet_bytes_representation() -> None:
    """Client packets serialize header, payload, and signed challenge bytes.

    Requirement: API-006
    """
    packet = ClientPacket(header=b"H", payload=b"P", challenge=0x01020304)
    assert bytes(packet) == b"HP\x04\x03\x02\x01"

    negative = ClientPacket(header=b"", payload=b"", challenge=-2)
    assert bytes(negative) == b"\xfe\xff\xff\xff"

    low = ClientPacket(header=b"", payload=b"", challenge=-(2**31))
    assert bytes(low) == b"\x00\x00\x00\x80"

    high = ClientPacket(header=b"", payload=b"", challenge=2**31 - 1)
    assert bytes(high) == b"\xff\xff\xff\x7f"

    info = ClientPacketInfo(challenge=1)
    assert bytes(info) == b"\xff\xff\xff\xffT" + b"Source Engine Query\0" + b"\x01\x00\x00\x00"
    players = ClientPacketPlayers(challenge=2)
    assert bytes(players) == b"\xff\xff\xff\xffU" + b"\x02\x00\x00\x00"
    rules = ClientPacketRules()
    assert bytes(rules) == b"\xff\xff\xff\xffV" + b"\xff\xff\xff\xff"

    with pytest.raises(OverflowError):
        bytes(ClientPacket(header=b"", payload=b"", challenge=2**31))


def test_client_event_players_sequence_protocol() -> None:
    """ClientEventPlayers implements Sequence over its players field.

    Requirement: API-006
    """
    first_player = Player(index=1, name="one", score=1, duration=1.0)
    second_player = Player(index=2, name="two", score=2, duration=2.0)
    event = ClientEventPlayers(players=[first_player, second_player])
    assert isinstance(event, Sequence)
    assert len(event) == 2
    assert list(event) == [first_player, second_player]
    assert event[0] == first_player
    assert event[1:] == [first_player, second_player][1:]
    assert first_player in event
    assert event.players == [first_player, second_player]


def test_client_event_rules_mapping_protocol_and_decode() -> None:
    """ClientEventRules implements Mapping and strict UTF-8 decode.

    Requirement: API-006
    """
    event = ClientEventRules(
        rules={b"name": b"value", b"numeric": b"42"},
    )
    assert isinstance(event, Mapping)
    assert len(event) == 2
    assert set(event) == {b"name", b"numeric"}
    assert event[b"name"] == b"value"
    assert b"name" in event
    assert dict(event.items()) == {b"name": b"value", b"numeric": b"42"}
    assert set(event.values()) == {b"value", b"42"}
    assert event.decode() == {"name": "value", "numeric": "42"}
    assert isinstance(event.decode(), dict)

    invalid_key = ClientEventRules(rules={b"\xff": b"value"})
    with pytest.raises(UnicodeDecodeError):
        invalid_key.decode()

    invalid_value = ClientEventRules(rules={b"key": b"\xff"})
    with pytest.raises(UnicodeDecodeError):
        invalid_value.decode()


def test_exception_hierarchy() -> None:
    """Library exceptions have the documented inheritance relationships.

    Requirement: API-007
    """
    assert issubclass(Error, Exception)
    assert issubclass(PayloadError, ValueError)
    assert issubclass(PayloadError, Error)
    assert issubclass(ChallengeError, Error)
    assert not issubclass(ChallengeError, ValueError)
    assert not issubclass(Error, ValueError)
    assert isinstance(PayloadError("malformed"), ValueError)
    assert isinstance(PayloadError("malformed"), Error)
    assert isinstance(ChallengeError("challenged"), Error)


def test_protocol_translates_malformed_data_to_payload_error() -> None:
    """Protocol rejects malformed datagrams with PayloadError, not raw parse errors.

    Requirement: API-008
    """
    malformed_datagrams = [
        b"",
        b"\x00\x00\x00\x00",
        b"\xff\xff\xff\xff",
        b"\xff\xff\xff\xff\x99",
        b"\xff\xff\xff\xff\x41\x00",
        _simple(_source_info_payload(server_type=ord("x"))),
    ]
    for data in malformed_datagrams:
        protocol = A2SClientProtocol()
        with pytest.raises(PayloadError) as exc_info:
            protocol.receive_datagram(data)
        assert isinstance(exc_info.value, PayloadError)

    goldsource = A2SGoldsourceClientProtocol()
    with pytest.raises(PayloadError) as exc_info:
        goldsource.receive_datagram(b"\xff\xff\xff\xff\x41\x00")
    assert isinstance(exc_info.value, PayloadError)


def test_reader_and_arma3_retain_standard_parse_errors() -> None:
    """Reader and Arma 3 parsing retain their documented standard exceptions.

    Requirement: API-008, API-012
    """
    with pytest.raises(EOFError):
        Reader(b"").read(1)
    with pytest.raises(EOFError):
        Reader(b"").read_byte()
    with pytest.raises(ValueError):  # noqa: PT011
        Reader(b"x").read_null()
    with pytest.raises(UnicodeDecodeError):
        Reader(b"\xff").read_char()
    with pytest.raises(EOFError):
        Reader(b"unterminated").read_null_utf8()

    with pytest.raises(EOFError):
        Arma3Rules.from_rules(_arma3_rules_mapping(b"\x02"))
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules({b"ordinary": b"rule"})
    with pytest.raises(EOFError):
        Arma3Rules.from_rules(_arma3_rules_mapping(VALID_ARMA3_V2 + b"\xff"))


def test_sync_client_translates_malformed_datagram_to_payload_error() -> None:
    """Client raises PayloadError for malformed responses from the request address.

    Requirement: API-008
    """
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    server.settimeout(2.0)
    addr = server.getsockname()

    def respond() -> None:
        _data, peer = server.recvfrom(65535)
        server.sendto(b"\xff\xff\xff\xff\x41\x00", peer)

    thread = threading.Thread(target=respond, daemon=True)
    thread.start()
    try:
        with A2S.from_ipv4(timeout=1.0) as client:
            with pytest.raises(PayloadError) as exc_info:
                client.info(addr)
            assert isinstance(exc_info.value, PayloadError)
    finally:
        server.close()
        thread.join(timeout=2)


def test_misused_api_arguments_raise_type_error() -> None:
    """Misused API arguments raise TypeError.

    Requirement: API-009
    """
    invalid_reader: Any = object()
    with pytest.raises(TypeError):
        Reader(invalid_reader)

    stream_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(TypeError):
            A2S(stream_socket)
        with pytest.raises(TypeError):
            A2SGoldsource(stream_socket)
    finally:
        stream_socket.close()

    with A2S.from_ipv4(timeout=0.1) as client, pytest.raises(TypeError):
        client.info()

    with pytest.raises(TypeError):
        cast(Any, filter_type)(t=int, it=[])
    with pytest.raises(TypeError):
        cast(Any, first)(t=int, it=[])
    with pytest.raises(TypeError):
        cast(Any, last)(t=int, it=[])


def test_lifecycle_misuse_raises_runtime_error() -> None:
    """Lifecycle misuse raises RuntimeError.

    Requirement: API-009
    """

    async def check() -> None:
        async def connector(_client: AsyncA2S) -> None:
            return None

        client = AsyncA2S(connector)
        with pytest.raises(RuntimeError):
            _ = client.transport

    asyncio.run(check())


def test_network_failures_retain_timeout_or_os_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Network and resolution failures retain TimeoutError or OSError.

    Requirement: API-009
    """
    blackhole = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    blackhole.bind(("127.0.0.1", 0))
    try:
        addr = blackhole.getsockname()
        with A2S.from_ipv4(timeout=0.05) as client:
            with pytest.raises(TimeoutError) as exc_info:
                client.info(addr)
            assert isinstance(exc_info.value, TimeoutError)
    finally:
        blackhole.close()

    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [])
    with pytest.raises(OSError) as exc_info:  # noqa: PT011
        A2S.from_addr("example.invalid", 27015)
    assert isinstance(exc_info.value, OSError)


def test_filter_type_is_lazy_and_preserves_order() -> None:
    """filter_type lazily yields matching elements in iteration order.

    Requirement: API-010
    """
    consumed: list[int] = []

    def source() -> Iterator[int]:
        for value in (1, 2, 3):
            consumed.append(value)
            yield value

    filtered = filter_type(int, source())
    assert consumed == []
    assert next(filtered) == 1
    assert consumed == [1]
    assert list(filtered) == [2, 3]

    assert list(filter_type(int, [1, "a", 2, b"b", 3])) == [1, 2, 3]
    assert list(filter_type((int, bytes), [1, "a", 2, b"b", 3])) == [1, 2, b"b", 3]
    assert list(filter_type(str, [1, "a", 2])) == ["a"]
    assert list(filter_type(str, [])) == []
    assert list(filter_type(str, itertools.islice(itertools.count(), 5))) == []


def test_first_and_last_return_matching_elements_or_none() -> None:
    """First and last return the first/last matching element or None.

    Requirement: API-010
    """
    values: list[object] = [1, "a", 2, b"b", 3]
    assert first(int, values) == 1
    assert last(int, values) == 3
    assert first((str, bytes), values) == "a"
    assert last((str, bytes), values) == b"b"
    assert first(float, values) is None
    assert last(float, values) is None
    assert first(int, []) is None
    assert last(int, []) is None


def test_utilities_propagate_iteration_errors() -> None:
    """filter_type, first, and last propagate exceptions from iteration.

    Requirement: API-010
    """

    def failing_iterator() -> Iterator[object]:
        yield "not an int"
        raise RuntimeError("iteration failed")

    with pytest.raises(RuntimeError, match="iteration failed"):
        list(filter_type(int, failing_iterator()))
    with pytest.raises(RuntimeError, match="iteration failed"):
        first(int, failing_iterator())
    with pytest.raises(RuntimeError, match="iteration failed"):
        last(int, failing_iterator())


def test_mapping_equality_ignores_insertion_order() -> None:
    """Rule mapping equality and items follow mapping semantics, not insertion order.

    Requirement: API-011
    """
    left = ClientEventRules(rules={b"a": b"1", b"b": b"2"})
    right = ClientEventRules(rules={b"b": b"2", b"a": b"1"})
    assert left == right
    assert set(left.items()) == set(right.items())
    assert dict(left) == dict(right)


def test_top_level_challenge_parser_consumes_and_rejects_trailing() -> None:
    """ClientEventChallenge.from_reader consumes a complete challenge payload.

    Requirement: API-012
    """
    reader = Reader(struct.pack("<i", -12345))
    event = ClientEventChallenge.from_reader(reader)
    assert event.challenge == -12345
    assert reader.read() == b""

    with pytest.raises(EOFError):
        ClientEventChallenge.from_reader(Reader(b"\x01\x00"))
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventChallenge.from_reader(Reader(struct.pack("<i", 1) + b"\x00"))


def test_top_level_source_info_parser_consumes_and_rejects_trailing() -> None:
    """ClientEventInfo.from_reader consumes complete Source INFO payloads.

    Requirement: API-012
    """
    reader = Reader(_source_info_payload())
    event = ClientEventInfo.from_reader(reader)
    assert event.protocol == 0x11
    assert event.name == "Name"
    assert event.map == "Map"
    assert event.folder == "Folder"
    assert event.game == "Game"
    assert event.id == 730
    assert event.players == 2
    assert event.max_players == 16
    assert event.bots == 1
    assert event.type is ServerType.DEDICATED
    assert event.environment is Environment.LINUX
    assert event.visibility is Visibility.PUBLIC
    assert event.vac is VAC.SECURE
    assert event.version == "1.0"
    assert event.extra is None
    assert reader.read() == b""

    with_extra = _source_info_payload(
        extra=b"\x80" + struct.pack("<H", 27015),
    )
    reader = Reader(with_extra)
    parsed = ClientEventInfo.from_reader(reader)
    assert parsed.extra == ExtraInfo(port=27015)
    assert reader.read() == b""

    with pytest.raises(EOFError):
        ClientEventInfo.from_reader(Reader(_source_info_payload()[:-1]))
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventInfo.from_reader(
            Reader(
                _source_info_payload(
                    extra=b"\x80" + struct.pack("<H", 27015) + b"\xff",
                ),
            ),
        )
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventInfo.from_reader(
            Reader(_source_info_payload(server_type=ord("x"))),
        )


def test_nested_extra_info_consumes_only_its_record() -> None:
    """ExtraInfo.from_reader leaves enclosing bytes on the supplied reader.

    Requirement: API-012
    """
    data = (
        struct.pack("<H", 27015)
        + struct.pack("<Q", 0x1122334455667788)
        + struct.pack("<H", 27016)
        + b"Spectator\0"
        + b"tag1,tag2\0"
        + struct.pack("<Q", 123456789)
        + b"remaining"
    )
    reader = Reader(data)
    extra = ExtraInfo.from_reader(reader, 0xF1)
    assert extra.port == 27015
    assert extra.steam_id == 0x1122334455667788
    assert extra.spectator_port == 27016
    assert extra.spectator_name == "Spectator"
    assert extra.keywords == "tag1,tag2"
    assert extra.game_id == 123456789
    assert reader.read() == b"remaining"

    with pytest.raises(EOFError):
        ExtraInfo.from_reader(Reader(b"\x01"), 0x80)


def test_top_level_goldsource_info_parser_consumes_and_rejects_trailing() -> None:
    """ClientEventGoldsourceInfo.from_reader consumes complete Goldsource INFO.

    Requirement: API-012
    """
    reader = Reader(_goldsource_info_payload())
    event = ClientEventGoldsourceInfo.from_reader(reader)
    assert event.address == "127.0.0.1:27015"
    assert event.name == "Name"
    assert event.map == "Map"
    assert event.folder == "Folder"
    assert event.game == "Game"
    assert event.players == 1
    assert event.max_players == 8
    assert event.protocol == 47
    assert event.type is ServerType.DEDICATED
    assert event.environment is Environment.LINUX
    assert event.visibility is Visibility.PUBLIC
    assert event.mod is None
    assert event.vac is VAC.INSECURE
    assert event.bots == 0
    assert reader.read() == b""

    reader = Reader(_goldsource_info_payload(mod_presence=1))
    with_mod = ClientEventGoldsourceInfo.from_reader(reader)
    assert with_mod.mod == GoldsourceMod(
        link="https://link",
        download_link="https://download",
        version=7,
        size=1024,
        type=GoldsourceModType.SINGLE_AND_MULTIPLAYER,
        dll=GoldsourceModDLL.EXTENSION,
    )
    assert reader.read() == b""

    with pytest.raises(EOFError):
        ClientEventGoldsourceInfo.from_reader(
            Reader(_goldsource_info_payload()[:-1]),
        )
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventGoldsourceInfo.from_reader(
            Reader(_goldsource_info_payload(trailing=b"\xff")),
        )
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventGoldsourceInfo.from_reader(
            Reader(_goldsource_info_payload(server_type=ord("x"))),
        )
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventGoldsourceInfo.from_reader(
            Reader(_goldsource_info_payload(mod_presence=2)),
        )


def test_nested_goldsource_mod_consumes_only_its_record() -> None:
    """GoldsourceMod.from_reader leaves enclosing fields on the reader.

    Requirement: API-012
    """
    record = _goldsource_mod_record()
    reader = Reader(record + b"enclosing")
    mod = GoldsourceMod.from_reader(reader)
    assert mod.link == "https://link"
    assert mod.download_link == "https://download"
    assert mod.version == 7
    assert mod.size == 1024
    assert mod.type is GoldsourceModType.SINGLE_AND_MULTIPLAYER
    assert mod.dll is GoldsourceModDLL.EXTENSION
    assert reader.read() == b"enclosing"

    with pytest.raises(EOFError):
        GoldsourceMod.from_reader(Reader(b"link\0"))
    with pytest.raises(ValueError):  # noqa: PT011
        GoldsourceMod.from_reader(
            Reader(b"link\0download\0\x00" + struct.pack("<II", 1, 2) + bytes([2, 0])),
        )


def test_top_level_players_parser_consumes_and_rejects_trailing() -> None:
    """ClientEventPlayers.from_reader consumes complete players payloads.

    Requirement: API-012
    """
    reader = Reader(_players_payload([(1, "Alice", -5, 1.5)]))
    event = ClientEventPlayers.from_reader(reader)
    assert list(event) == [
        Player(index=1, name="Alice", score=-5, duration=1.5),
    ]
    assert reader.read() == b""

    reader = Reader(_players_payload([]))
    empty = ClientEventPlayers.from_reader(reader)
    assert list(empty) == []
    assert reader.read() == b""

    with pytest.raises(EOFError):
        ClientEventPlayers.from_reader(Reader(b"\x01\x00name\0"))
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventPlayers.from_reader(Reader(b"\x00\xff"))


def test_top_level_rules_parser_consumes_and_rejects_trailing() -> None:
    """ClientEventRules.from_reader consumes complete rules payloads.

    Requirement: API-012
    """
    reader = Reader(_rules_payload([(b"raw\xff", b"value"), (b"a", b"1"), (b"a", b"2")]))
    event = ClientEventRules.from_reader(reader)
    assert event.rules == {b"raw\xff": b"value", b"a": b"2"}
    assert reader.read() == b""

    reader = Reader(_rules_payload([]))
    empty = ClientEventRules.from_reader(reader)
    assert empty.rules == {}
    assert reader.read() == b""

    with pytest.raises(EOFError):
        ClientEventRules.from_reader(Reader(b"\x01\x00key\0"))
    with pytest.raises(ValueError):  # noqa: PT011
        ClientEventRules.from_reader(Reader(_rules_payload([], trailing=b"\xff")))


def test_top_level_arma3_rules_parser_consumes_and_rejects_trailing() -> None:
    """Arma3Rules.from_rules consumes assembled rules and rejects trailing data.

    Requirement: API-012
    """
    parsed = Arma3Rules.from_rules(_arma3_rules_mapping(VALID_ARMA3_V2))
    assert parsed.version == 2
    assert parsed.overflow == 0
    assert parsed.dlc == Arma3DLC(0)
    assert parsed.difficulty == Arma3Difficulty.from_int(0)
    assert parsed.dlc_hashes == []
    assert parsed.mods == []
    assert parsed.signatures == []
    assert parsed.description is None

    wrapped = Arma3Rules.from_rules(
        ClientEventRules(rules=_arma3_rules_mapping(VALID_ARMA3_V2)),
    )
    assert wrapped == parsed

    with pytest.raises(EOFError):
        Arma3Rules.from_rules(_arma3_rules_mapping(b"\x02"))
    with pytest.raises(EOFError):
        Arma3Rules.from_rules(_arma3_rules_mapping(VALID_ARMA3_V2 + b"\xff"))
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(_arma3_rules_mapping(VALID_ARMA3_V2 + b"\x00\xff"))
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules({b"ordinary": b"rule"})
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(_arma3_rules_mapping(b"\x04\x00\x00\x00\x00\x00"))


def test_nested_arma3_mod_consumes_only_its_record() -> None:
    """Arma3Mod.from_reader leaves enclosing fields on the reader.

    Requirement: API-012
    """
    reader = Reader(_arma3_mod_record(dlc=True) + b"enclosing")
    mod = Arma3Mod.from_reader(reader)
    assert mod == Arma3Mod(
        hash=0x01020304,
        dlc=True,
        steam_id=0x12345678,
        name="mod",
    )
    assert reader.read() == b"enclosing"

    with pytest.raises(EOFError):
        Arma3Mod.from_reader(Reader(b"\x01\x00"))
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Mod.from_reader(Reader(b"\x01\x00\x00\x00\x00\x01a"))
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Mod.from_reader(Reader(b"\x01\x00\x00\x00\x09" + b"\x00" * 12))


def test_arma3_difficulty_from_int_decodes_and_validates_range() -> None:
    """Arma3Difficulty.from_int decodes bitfields and rejects out-of-range input.

    Requirement: API-012
    """
    value = 0b1_11111_111
    difficulty = Arma3Difficulty.from_int(value)
    assert difficulty == Arma3Difficulty(
        difficulty=7,
        skill=7,
        advanced_flight_model=True,
        third_person_view=True,
        weapon_crosshair=True,
    )
    assert Arma3Difficulty.from_int(0xFFFF).difficulty == 7
    assert Arma3Difficulty.from_int(0x100) == Arma3Difficulty(
        difficulty=0,
        skill=0,
        advanced_flight_model=False,
        third_person_view=False,
        weapon_crosshair=True,
    )
    for invalid in (-1, 0x10000):
        with pytest.raises(ValueError):  # noqa: PT011
            Arma3Difficulty.from_int(invalid)


def test_base_client_event_has_no_from_reader() -> None:
    """The base ClientEvent does not define a from_reader parser seam.

    Requirement: API-012
    """
    assert not hasattr(ClientEvent, "from_reader")
    assert not hasattr(Event, "from_reader")


def test_runtime_constraints_metadata_and_loop_agnostic_protocol() -> None:
    """Runtime supports Python 3.11+, has no dependencies, and protocol is sans-I/O.

    Requirement: RUNTIME-001
    """
    assert sys.version_info >= (3, 11)
    metadata = importlib.metadata.metadata("little-a2s")
    requires_python = metadata["Requires-Python"]
    assert requires_python is not None
    assert "3.11" in requires_python
    assert not metadata.get_all("Requires-Dist")

    protocol = A2SClientProtocol()
    protocol.receive_datagram(b"\xff\xff\xff\xff\x41" + struct.pack("<i", 7))
    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 7
    assert Readable is not None
    assert Packet is not None


def test_sync_client_constructor_timeout_defaults() -> None:
    """Synchronous client constructors default timeout to 3.0.

    Requirement: RUNTIME-002
    """
    for cls in (A2S, A2SGoldsource):
        for method_name in ("from_addr", "from_ipv4", "from_ipv6"):
            signature = inspect.signature(getattr(cls, method_name))
            assert signature.parameters["timeout"].default == 3.0


def test_cli_timeout_default_is_one_second() -> None:
    """The CLI uses a default timeout of 1.0 seconds.

    Requirement: RUNTIME-002
    """
    blackhole = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    blackhole.bind(("127.0.0.1", 0))
    host, port = blackhole.getsockname()
    started = time.monotonic()
    try:
        result = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "little_a2s",
                "--no-players",
                "--no-rules",
                f"{host}:{port}",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        elapsed = time.monotonic() - started
    finally:
        blackhole.close()

    assert result.returncode == 0
    assert 0.5 <= elapsed < 2.5
