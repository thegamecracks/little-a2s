"""Conformance tests for Arma 3 rules parsing and chunk assembly."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import FrozenInstanceError, fields
from enum import IntFlag
from typing import get_args, get_origin, get_type_hints

import pytest

from little_a2s import (
    Arma3Difficulty,
    Arma3DLC,
    Arma3Mod,
    Arma3Rules,
    ClientEventRules,
    Reader,
)
from tests.spec._arma3_helpers import (
    build_payload,
    chunk_rules,
    escape_encode,
    mod_record,
    rules_for_payload,
)

MINIMAL_VERSION_3 = build_payload(version=3, signature_payloads=())


class _DuplicateChunkMapping(Mapping[bytes, bytes]):
    """Mapping that yields one chunk key more than once."""

    def __init__(self, items: list[tuple[bytes, bytes]]) -> None:
        self._items = items

    def __getitem__(self, key: bytes) -> bytes:
        for item_key, item_value in self._items:
            if item_key == key:
                return item_value
        raise KeyError(key)

    def __iter__(self) -> Iterator[bytes]:
        for key, _ in self._items:
            yield key

    def __len__(self) -> int:
        return len(self._items)


def test_from_rules_uses_raw_rule_bytes_for_mapping_and_event() -> None:
    """Both input forms use raw bytes without UTF-8 decoding ordinary rules.

    Requirement: ARMA-001
    """
    payload = build_payload(
        version=3,
        overflow=5,
        signature_payloads=[b"sig!"],
    )
    rules = rules_for_payload(
        payload,
        extra={
            b"\xff\xfe\xfd": b"\x80",
            b"": b"ordinary",
            b"long-rule-name": b"\x01\xff",
        },
    )

    from_mapping = Arma3Rules.from_rules(rules)
    from_event = Arma3Rules.from_rules(ClientEventRules(rules=rules))

    assert from_mapping == from_event
    assert from_mapping.version == 3
    assert from_mapping.overflow == 5
    assert from_mapping.signatures == ["sig!"]


def test_from_rules_rejects_trailing_bytes() -> None:
    """Top-level rules parsing rejects bytes after the final signature.

    Requirement: ARMA-001, ARMA-010
    """
    payload = build_payload(
        version=3,
        signature_payloads=[b"sig!"],
        trailing=b"x",
    )

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules_for_payload(payload))


@pytest.mark.parametrize("chunk_data", [b"", b"\x03\x00"])
def test_from_rules_truncated_data_raises_eof_error(chunk_data: bytes) -> None:
    """Truncated assembled payloads raise EOFError.

    Requirement: ARMA-001
    """
    with pytest.raises(EOFError):
        Arma3Rules.from_rules(chunk_rules(chunk_data))


def test_from_rules_malformed_data_raises_value_error_not_assertion_error() -> None:
    """Malformed mappings raise ValueError, not AssertionError.

    Requirement: ARMA-001, ARMA-004
    """
    rules = {
        b"\x01\x02": MINIMAL_VERSION_3,
        b"\x02\x02": b"\x00",
        b"\x03\x03": b"\x00",
    }

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules)


def test_non_two_byte_rule_keys_are_ignored() -> None:
    """Ordinary rule keys do not participate in Arma chunk assembly.

    Requirement: ARMA-002
    """
    payload = build_payload(version=3, overflow=7, signature_payloads=())
    rules = rules_for_payload(
        payload,
        extra={
            b"": b"\xff",
            b"x": b"\xfe",
            b"abc": b"\x01\x02",
            b"\xff\xfe\xfd": b"\x00",
        },
    )

    parsed = Arma3Rules.from_rules(rules)

    assert parsed.version == 3
    assert parsed.overflow == 7


def test_chunks_are_assembled_independent_of_mapping_order() -> None:
    """Out-of-order chunk entries assemble in ascending index order.

    Requirement: ARMA-003
    """
    payload = build_payload(
        version=3,
        overflow=9,
        difficulty=0x0001,
        signature_payloads=[b"key!"],
    )
    expected = Arma3Rules.from_rules(rules_for_payload(payload))
    reversed_rules = rules_for_payload(payload, chunk_size=4, reverse=True)

    assert len(reversed_rules) > 1
    assert Arma3Rules.from_rules(reversed_rules) == expected


def test_chunks_are_one_based_and_concatenated_in_index_order() -> None:
    """Chunk keys encode (current, final) unsigned bytes starting at one.

    Requirement: ARMA-002, ARMA-003
    """
    payload = build_payload(version=3, overflow=3, signature_payloads=[])
    encoded = escape_encode(payload)
    split = len(encoded) // 2
    rules = {
        b"\x01\x02": encoded[:split],
        b"\x02\x02": encoded[split:],
    }

    parsed = Arma3Rules.from_rules(rules)

    assert parsed.version == 3
    assert parsed.overflow == 3
    assert parsed.signatures == []


@pytest.mark.parametrize("rules", [{}, {b"ordinary": b"value"}, {b"": b"", b"x": b"y"}])
def test_chunk_assembly_rejects_mappings_without_chunks(
    rules: dict[bytes, bytes],
) -> None:
    """A mapping must contain at least one two-byte chunk entry.

    Requirement: ARMA-004
    """
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules)


def test_chunk_assembly_rejects_disagreeing_final_bytes() -> None:
    """All chunk entries must agree on the final index byte.

    Requirement: ARMA-004
    """
    rules = {b"\x01\x02": b"\x03", b"\x02\x03": b"\x00"}

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules)


def test_chunk_assembly_rejects_zero_final_index() -> None:
    """The final index byte must be at least one.

    Requirement: ARMA-004
    """
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules({b"\x01\x00": MINIMAL_VERSION_3})


@pytest.mark.parametrize(
    "rules",
    [
        {b"\x01\x02": MINIMAL_VERSION_3},
        {b"\x01\x03": MINIMAL_VERSION_3, b"\x03\x03": b""},
    ],
)
def test_chunk_assembly_rejects_missing_indices(rules: dict[bytes, bytes]) -> None:
    """Every index from one through N must be present.

    Requirement: ARMA-004
    """
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules)


@pytest.mark.parametrize(
    "rules",
    [
        {b"\x00\x02": b"", b"\x01\x02": MINIMAL_VERSION_3, b"\x02\x02": b""},
        {b"\x01\x02": MINIMAL_VERSION_3, b"\x02\x02": b"", b"\x03\x02": b""},
    ],
)
def test_chunk_assembly_rejects_indices_outside_range(
    rules: dict[bytes, bytes],
) -> None:
    """Indices zero and N+1 are outside the required 1..N set.

    Requirement: ARMA-004
    """
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules)


def test_chunk_assembly_rejects_duplicate_chunk_indices() -> None:
    """A chunk index yielded more than once is malformed.

    Requirement: ARMA-004
    """
    rules = _DuplicateChunkMapping(
        [
            (b"\x01\x01", MINIMAL_VERSION_3),
            (b"\x01\x01", MINIMAL_VERSION_3),
        ],
    )

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules)


def test_escape_sequences_translate_in_one_left_to_right_pass() -> None:
    """All escape sequences decode exactly once without overlapping replacements.

    Requirement: ARMA-005
    """
    translated_hash = b"\x01\x02\x00\xff"
    payload = build_payload(
        version=3,
        dlc=1,
        dlc_hashes=[int.from_bytes(translated_hash, "little")],
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload, chunk_size=7))

    assert parsed.dlc == Arma3DLC.KART
    assert parsed.dlc_hashes == [int.from_bytes(translated_hash, "little")]


def test_escape_translation_passes_other_bytes_through_unchanged() -> None:
    """Bytes other than escape sequences remain unchanged.

    Requirement: ARMA-005
    """
    hash_bytes = b"\x10\x20\x30\x40"
    payload = build_payload(
        version=3,
        dlc=1,
        dlc_hashes=[int.from_bytes(hash_bytes, "little")],
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.dlc_hashes == [int.from_bytes(hash_bytes, "little")]


@pytest.mark.parametrize("suffix", [b"\x01", b"\x01\x00", b"\x01\x04", b"\x01\xff"])
def test_escape_translation_rejects_incomplete_or_unknown_sequences(
    suffix: bytes,
) -> None:
    """An escape byte followed by an unknown byte or end of data is malformed.

    Requirement: ARMA-005
    """
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(chunk_rules(MINIMAL_VERSION_3 + suffix))


@pytest.mark.parametrize("version", [0, 1, 4, 255])
def test_unsupported_payload_versions_raise_value_error(version: int) -> None:
    """Only payload versions 2 and 3 are defined.

    Requirement: ARMA-006
    """
    payload = build_payload(
        version=version,
        overflow=0,
        dlc=0,
        difficulty=0,
        signature_payloads=(),
    )

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules_for_payload(payload))


@pytest.mark.parametrize("payload", [b"", b"\x02", b"\x03"])
def test_payload_truncated_before_version_or_overflow_raises_eof_error(
    payload: bytes,
) -> None:
    """Truncation before version or overflow raises EOFError.

    Requirement: ARMA-006
    """
    with pytest.raises(EOFError):
        Arma3Rules.from_rules(chunk_rules(payload))


def test_version_2_reads_dlc_and_forces_zero_difficulty() -> None:
    """Version 2 reads dlc immediately after overflow and has zero difficulty.

    Requirement: ARMA-007
    """
    payload = build_payload(
        version=2,
        overflow=8,
        dlc=1,
        dlc_hashes=[0x11223344],
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.version == 2
    assert parsed.overflow == 8
    assert parsed.dlc == Arma3DLC.KART
    assert parsed.dlc_hashes == [0x11223344]
    assert parsed.difficulty == Arma3Difficulty.from_int(0)


def test_version_3_reads_dlc_and_difficulty_and_preserves_unknown_bits() -> None:
    """Version 3 reads dlc then difficulty and preserves unknown flag bits.

    Requirement: ARMA-007
    """
    dlc = 0x8005
    difficulty = 0x0175
    hashes = [0x11111111, 0x22222222, 0x33333333]
    payload = build_payload(
        version=3,
        overflow=0xAB,
        dlc=dlc,
        difficulty=difficulty,
        dlc_hashes=hashes,
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.version == 3
    assert parsed.overflow == 0xAB
    assert int(parsed.dlc) == dlc
    assert parsed.difficulty == Arma3Difficulty.from_int(difficulty)
    assert parsed.dlc_hashes == hashes


@pytest.mark.parametrize(
    ("dlc", "hashes"),
    [
        (0, []),
        (0xA000, [0xDEADBEEF, 0x12345678]),
    ],
)
def test_dlc_hashes_count_includes_unnamed_dlc_bits(
    dlc: int,
    hashes: list[int],
) -> None:
    """dlc_hashes contains one uint32 for every set bit, named or not.

    Requirement: ARMA-008
    """
    payload = build_payload(
        version=3,
        dlc=dlc,
        dlc_hashes=hashes,
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.dlc_hashes == hashes


def test_mod_count_zero_is_valid() -> None:
    """A payload with no mod records parses successfully.

    Requirement: ARMA-009
    """
    payload = build_payload(
        version=3,
        mods=(),
        mod_count=0,
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.mods == []


def test_mod_records_parse_hash_dlc_steam_id_and_name() -> None:
    """Mod records parse all four fields and replacement-decode names.

    Requirement: ARMA-009
    """
    first = mod_record(
        hash_=0xDEADBEEF,
        dlc=True,
        steam_id=0x12345678,
        steam_id_length=4,
        name=b"Mod\xc3\xa9",
    )
    second = mod_record(
        hash_=0x11223344,
        dlc=False,
        steam_id=0xAB,
        steam_id_length=1,
        name=b"bad\xffname",
    )
    payload = build_payload(
        version=3,
        mods=[first, second],
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.mods == [
        Arma3Mod(
            hash=0xDEADBEEF,
            dlc=True,
            steam_id=0x12345678,
            name="Modé",
        ),
        Arma3Mod(
            hash=0x11223344,
            dlc=False,
            steam_id=0xAB,
            name="bad\ufffdname",
        ),
    ]


@pytest.mark.parametrize("length", [1, 2, 3, 4, 5, 6, 7, 8])
def test_mod_steam_id_lengths_one_through_eight_are_valid(length: int) -> None:
    """The low nibble accepts every Steam ID byte length from 1 through 8.

    Requirement: ARMA-009
    """
    steam_id_bytes = b"\x88\x77\x66\x55\x44\x33\x22\x11"[:length]
    steam_id = int.from_bytes(steam_id_bytes, "little")
    record = mod_record(
        hash_=0x11223344,
        dlc=length % 2 == 0,
        steam_id=steam_id,
        steam_id_length=length,
        name=b"mod",
    )
    payload = build_payload(
        version=3,
        mods=[record],
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.mods == [
        Arma3Mod(
            hash=0x11223344,
            dlc=length % 2 == 0,
            steam_id=steam_id,
            name="mod",
        ),
    ]


@pytest.mark.parametrize("length_byte", [0x00, 0x09, 0x0F, 0x2A, 0x2F])
def test_mod_invalid_steam_id_length_raises_value_error(length_byte: int) -> None:
    """Steam ID low-nibble lengths outside 1..8 raise ValueError.

    Requirement: ARMA-009
    """
    length = length_byte & 0x0F
    record = mod_record(
        hash_=0x11223344,
        dlc=False,
        steam_id=0,
        steam_id_length=length,
        name=b"",
        length_byte=length_byte,
    )
    payload = build_payload(
        version=3,
        mods=[record],
        signature_payloads=(),
    )

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules_for_payload(payload))


@pytest.mark.parametrize(
    "record",
    [
        b"\xaa\xbb",
        b"\x00\x00\x00\x00",
        b"\x00\x00\x00\x00\x04\xaa\xbb",
        b"\x00\x00\x00\x00\x02\xaa\xbb",
        b"\x00\x00\x00\x00\x02\xaa\xbb\x04AB",
    ],
)
def test_mod_truncation_raises_eof_error(record: bytes) -> None:
    """Truncation inside a mod record raises EOFError.

    Requirement: ARMA-009
    """
    payload = build_payload(
        version=3,
        mods=[record],
        include_signatures=False,
    )

    with pytest.raises(EOFError):
        Arma3Rules.from_rules(rules_for_payload(payload))


def test_mod_name_decodes_utf8_with_replacement() -> None:
    """Invalid UTF-8 in mod names is replaced rather than raising.

    Requirement: ARMA-009
    """
    record = mod_record(
        hash_=0xDEADBEEF,
        dlc=False,
        steam_id=0xAB,
        steam_id_length=1,
        name=b"ok\xffname\xc3\xa9",
    )
    payload = build_payload(
        version=3,
        mods=[record],
        signature_payloads=(),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.mods[0].name == "ok\ufffdnameé"


def test_arma3_mod_from_reader_consumes_exactly_one_record() -> None:
    """The nested mod parser leaves following bytes on the reader.

    Requirement: ARMA-009
    """
    record = mod_record(
        hash_=0xDEADBEEF,
        dlc=True,
        steam_id=0x12345678,
        steam_id_length=4,
        name=b"Mod",
    )
    reader = Reader(record + b"tail")

    parsed = Arma3Mod.from_reader(reader)

    assert parsed == Arma3Mod(
        hash=0xDEADBEEF,
        dlc=True,
        steam_id=0x12345678,
        name="Mod",
    )
    assert reader.read(4) == b"tail"


def test_arma3_mod_from_reader_rejects_invalid_length() -> None:
    """The nested mod parser enforces the Steam ID length range.

    Requirement: ARMA-009
    """
    record = b"\x00\x00\x00\x00\x00\x00"

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Mod.from_reader(Reader(record))


def test_signature_count_zero_is_valid() -> None:
    """A payload with no signatures parses successfully.

    Requirement: ARMA-010
    """
    payload = build_payload(
        version=3,
        signature_payloads=(),
        signature_count=0,
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.signatures == []


def test_signatures_parse_and_decode_utf8_with_replacement() -> None:
    """Each signature is a varchar1 byte string decoded with replacement.

    Requirement: ARMA-010
    """
    payload = build_payload(
        version=3,
        signature_payloads=[b"key1", b"\xffkey", b""],
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.signatures == ["key1", "\ufffdkey", ""]


@pytest.mark.parametrize(
    "payload",
    [
        build_payload(version=3, signature_payloads=(), include_signatures=False),
        build_payload(version=3, signature_payloads=(), include_signatures=False) + b"\x01",
        build_payload(version=3, signature_payloads=(), include_signatures=False) + b"\x01\x04AB",
    ],
)
def test_signature_truncation_raises_eof_error(payload: bytes) -> None:
    """Missing or short signature fields raise EOFError.

    Requirement: ARMA-010
    """
    with pytest.raises(EOFError):
        Arma3Rules.from_rules(rules_for_payload(payload))


@pytest.mark.parametrize(
    ("signature_payloads", "trailing"),
    [
        ((), b"\x00"),
        ((b"key!",), b"x"),
    ],
)
def test_bytes_after_signatures_raise_value_error(
    signature_payloads: tuple[bytes, ...],
    trailing: bytes,
) -> None:
    """Any bytes remaining after the signatures are malformed.

    Requirement: ARMA-010
    """
    payload = build_payload(
        version=3,
        signature_payloads=signature_payloads,
        trailing=trailing,
    )

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules_for_payload(payload))


def test_v2_without_description_sets_none() -> None:
    """A version 2 payload with no trailing bytes has no description.

    Requirement: ARMA-014
    """
    payload = build_payload(
        version=2,
        signature_payloads=(b"key!",),
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.version == 2
    assert parsed.signatures == ["key!"]
    assert parsed.description is None


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        (b"", ""),
        (b"DayZ server description", "DayZ server description"),
        (b"bad\xffname", "bad\ufffdname"),
    ],
)
def test_dayz_v2_decodes_optional_server_description(
    description: bytes,
    expected: str,
) -> None:
    """DayZ v2 payloads expose one replacement-decoded varchar1 description.

    Requirement: ARMA-014
    """
    payload = build_payload(
        version=2,
        signature_payloads=(b"key!",),
        trailing=bytes([len(description)]) + description,
    )

    parsed = Arma3Rules.from_rules(rules_for_payload(payload))

    assert parsed.version == 2
    assert parsed.signatures == ["key!"]
    assert parsed.description == expected


def test_v3_has_no_description_and_rejects_trailing() -> None:
    """Version 3 payloads always have description None and reject trailing bytes.

    Requirement: ARMA-010, ARMA-014
    """
    payload = build_payload(
        version=3,
        signature_payloads=(),
        trailing=b"\x00",
    )

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules_for_payload(payload))


@pytest.mark.parametrize("trailing", [b"\xff", b"\x02x"])
def test_dayz_v2_short_description_raises_eof_error(trailing: bytes) -> None:
    """A DayZ description whose declared body is short raises EOFError.

    Requirement: ARMA-014
    """
    payload = build_payload(
        version=2,
        signature_payloads=(),
        trailing=trailing,
    )

    with pytest.raises(EOFError):
        Arma3Rules.from_rules(rules_for_payload(payload))


@pytest.mark.parametrize("trailing", [b"\x00extra", b"\x01xextra"])
def test_dayz_v2_extra_bytes_after_description_raise_value_error(
    trailing: bytes,
) -> None:
    """Bytes after a complete DayZ description raise ValueError.

    Requirement: ARMA-014
    """
    payload = build_payload(
        version=2,
        signature_payloads=(),
        trailing=trailing,
    )

    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Rules.from_rules(rules_for_payload(payload))


def test_arma3_dlc_flag_members_and_values() -> None:
    """Arma3DLC is an IntFlag with the defined member values.

    Requirement: ARMA-011
    """
    expected = {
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
    }

    assert issubclass(Arma3DLC, IntFlag)
    for name, value in expected.items():
        member = getattr(Arma3DLC, name)
        assert int(member) == value
    assert int(Arma3DLC.KART | Arma3DLC.HELI) == 0x5


@pytest.mark.parametrize("value", [0x2000, 0x8000, 0xA000, 0xFFFF])
def test_arma3_dlc_preserves_unknown_bits(value: int) -> None:
    """Unknown bits within the 16-bit field remain present in the flag value.

    Requirement: ARMA-011
    """
    flag = Arma3DLC(value)

    assert int(flag) == value
    assert flag & value == value


@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (0x0000, (0, 0, False, False, False)),
        (0x0001, (1, 0, False, False, False)),
        (0x0007, (7, 0, False, False, False)),
        (0x0008, (0, 1, False, False, False)),
        (0x0038, (0, 7, False, False, False)),
        (0x0040, (0, 0, True, False, False)),
        (0x0080, (0, 0, False, True, False)),
        (0x0100, (0, 0, False, False, True)),
        (0x01FF, (7, 7, True, True, True)),
        (0xFFFF, (7, 7, True, True, True)),
        (0xFE00, (0, 0, False, False, False)),
    ],
)
def test_difficulty_from_int_decodes_bitfields(
    n: int,
    expected: tuple[int, int, bool, bool, bool],
) -> None:
    """Arma3Difficulty.from_int decodes the documented bit fields.

    Requirement: ARMA-012
    """
    parsed = Arma3Difficulty.from_int(n)
    (
        difficulty,
        skill,
        advanced_flight_model,
        third_person_view,
        crosshair,
    ) = expected

    assert parsed.difficulty == difficulty
    assert parsed.skill == skill
    assert parsed.advanced_flight_model is advanced_flight_model
    assert parsed.third_person_view is third_person_view
    assert parsed.weapon_crosshair is crosshair


@pytest.mark.parametrize("n", [-1, -256, 0x10000, 0x10001])
def test_difficulty_from_int_rejects_out_of_range_values(n: int) -> None:
    """Values below zero or above 0xFFFF raise ValueError.

    Requirement: ARMA-012
    """
    with pytest.raises(ValueError):  # noqa: PT011
        Arma3Difficulty.from_int(n)


def test_difficulty_from_int_accepts_both_endpoints() -> None:
    """Both zero and 0xFFFF are valid inputs.

    Requirement: ARMA-012
    """
    low = Arma3Difficulty.from_int(0)
    high = Arma3Difficulty.from_int(0xFFFF)

    assert low.difficulty == 0
    assert high.difficulty == 7
    assert high.skill == 7
    assert high.weapon_crosshair is True


def test_arma3_value_objects_expose_documented_fields() -> None:
    """The Arma 3 value objects expose the documented field reference.

    Requirement: ARMA-013
    """
    difficulty = Arma3Difficulty(
        difficulty=1,
        skill=2,
        advanced_flight_model=True,
        third_person_view=False,
        weapon_crosshair=True,
    )
    mod = Arma3Mod(hash=123, dlc=True, steam_id=456, name="mod")
    rules = Arma3Rules(
        version=3,
        overflow=4,
        dlc=Arma3DLC.KART,
        difficulty=difficulty,
        dlc_hashes=[789],
        mods=[mod],
        signatures=["key"],
    )

    assert {field.name for field in fields(Arma3Rules)} == {
        "version",
        "overflow",
        "dlc",
        "difficulty",
        "dlc_hashes",
        "mods",
        "signatures",
        "description",
    }
    assert {field.name for field in fields(Arma3Mod)} == {
        "hash",
        "dlc",
        "steam_id",
        "name",
    }
    assert {field.name for field in fields(Arma3Difficulty)} == {
        "difficulty",
        "skill",
        "advanced_flight_model",
        "third_person_view",
        "weapon_crosshair",
    }
    assert rules.version == 3
    assert rules.overflow == 4
    assert rules.dlc == Arma3DLC.KART
    assert rules.difficulty == difficulty
    assert rules.dlc_hashes == [789]
    assert rules.mods == [mod]
    assert rules.signatures == ["key"]
    assert rules.description is None
    assert mod.hash == 123
    assert mod.dlc is True
    assert mod.steam_id == 456
    assert mod.name == "mod"
    assert difficulty.difficulty == 1
    assert difficulty.skill == 2
    assert difficulty.advanced_flight_model is True
    assert difficulty.third_person_view is False
    assert difficulty.weapon_crosshair is True


def test_arma3_value_objects_are_keyword_only_and_slotted() -> None:
    """Arma 3 dataclasses take keyword-only fields and have no __dict__.

    Requirement: ARMA-013
    """
    difficulty = Arma3Difficulty(
        difficulty=0,
        skill=0,
        advanced_flight_model=False,
        third_person_view=False,
        weapon_crosshair=False,
    )
    mod = Arma3Mod(hash=1, dlc=False, steam_id=2, name="")
    rules = Arma3Rules(
        version=3,
        overflow=0,
        dlc=Arma3DLC(0),
        difficulty=difficulty,
        dlc_hashes=[],
        mods=[],
        signatures=[],
    )

    for cls in (Arma3Rules, Arma3Mod, Arma3Difficulty):
        assert all(field.kw_only for field in fields(cls))
    for instance in (rules, mod, difficulty):
        assert not hasattr(instance, "__dict__")


def test_arma3_rules_is_mutable_and_retains_collections() -> None:
    """Arma3Rules is slotted, mutable, and keeps caller-supplied collections.

    Requirement: ARMA-013
    """
    hashes = [1]
    mods = [Arma3Mod(hash=1, dlc=False, steam_id=2, name="")]
    signatures = ["key"]
    difficulty = Arma3Difficulty.from_int(0)
    rules = Arma3Rules(
        version=3,
        overflow=0,
        dlc=Arma3DLC(0),
        difficulty=difficulty,
        dlc_hashes=hashes,
        mods=mods,
        signatures=signatures,
    )

    assert rules.dlc_hashes is hashes
    assert rules.mods is mods
    assert rules.signatures is signatures

    rules.version = 4
    assert rules.version == 4


def test_arma3_mod_and_difficulty_are_frozen_hashable_value_objects() -> None:
    """Arma3Mod and Arma3Difficulty are frozen, equal by field, and hashable.

    Requirement: ARMA-013
    """
    mod = Arma3Mod(hash=1, dlc=False, steam_id=2, name="mod")
    same_mod = Arma3Mod(hash=1, dlc=False, steam_id=2, name="mod")
    other_mod = Arma3Mod(hash=1, dlc=False, steam_id=2, name="other")
    difficulty = Arma3Difficulty(
        difficulty=1,
        skill=2,
        advanced_flight_model=False,
        third_person_view=True,
        weapon_crosshair=False,
    )
    same_difficulty = Arma3Difficulty(
        difficulty=1,
        skill=2,
        advanced_flight_model=False,
        third_person_view=True,
        weapon_crosshair=False,
    )

    assert mod == same_mod
    assert mod != other_mod
    assert hash(mod) == hash(same_mod)
    assert difficulty == same_difficulty
    assert hash(difficulty) == hash(same_difficulty)

    with pytest.raises(FrozenInstanceError):
        mod.name = "changed"  # ty: ignore[invalid-assignment]
    with pytest.raises(FrozenInstanceError):
        difficulty.skill = 7  # ty: ignore[invalid-assignment]


def test_arma3_rules_collection_fields_are_annotated_as_sequence() -> None:
    """Arma3Rules collection fields use Sequence annotations.

    Requirement: ARMA-013
    """
    hints = get_type_hints(Arma3Rules)

    assert get_origin(hints["dlc_hashes"]) is Sequence
    assert get_args(hints["dlc_hashes"]) == (int,)
    assert get_origin(hints["mods"]) is Sequence
    assert get_args(hints["mods"]) == (Arma3Mod,)
    assert get_origin(hints["signatures"]) is Sequence
    assert get_args(hints["signatures"]) == (str,)
