"""Conformance tests for the sans-I/O protocol."""

from __future__ import annotations

import bz2
import struct
import zlib

import pytest

from little_a2s import (
    VAC,
    A2SClientProtocol,
    A2SGoldsourceClientProtocol,
    ClientEventChallenge,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
    ClientPacketInfo,
    ClientPacketPlayers,
    ClientPacketRules,
    Compression,
    Dialect,
    Environment,
    IncompletePayloadError,
    MalformedPayloadError,
    MultiGoldsourceHeader,
    MultiHeader,
    MultiPartResponse,
    PayloadError,
    PayloadIndicesOutOfRangeError,
    Player,
    ServerType,
    UnexpectedTrailingDataError,
    UnknownPayloadHeaderError,
    Visibility,
)
from tests._protocol_helpers import (
    challenge_payload,
    goldsource_info_payload,
    goldsource_multi_datagram,
    players_payload,
    rules_payload,
    simple_datagram,
    source_compressed_multi_datagram,
    source_info_payload,
    source_multi_datagram,
)


def test_protocol_starts_with_default_state() -> None:
    """Verify initial challenge, event queue, and multipart state."""
    protocol = A2SClientProtocol()
    assert protocol.challenge == -1
    assert protocol.events_received() == []
    assert protocol.invalidate_response(0) is None

    assert A2SClientProtocol(challenge=42).challenge == 42
    assert A2SGoldsourceClientProtocol(challenge=-7).challenge == -7


def test_dialect_selects_multipart_framing() -> None:
    """Verify dialect configures framing and subclasses pin their dialect."""
    source = A2SClientProtocol()
    assert source.dialect is Dialect.SOURCE

    goldsource = A2SClientProtocol(dialect=Dialect.GOLDSOURCE)
    assert goldsource.dialect is Dialect.GOLDSOURCE
    assert A2SGoldsourceClientProtocol().dialect is Dialect.GOLDSOURCE

    goldsource.receive_datagram(
        goldsource_multi_datagram(response_id=7, total=2, current=0, payload=b"\x41\x2a"),
    )
    goldsource.receive_datagram(
        goldsource_multi_datagram(response_id=7, total=2, current=1, payload=b"\x00\x00\x00"),
    )
    assert goldsource.events_received() == [ClientEventChallenge(challenge=42)]


def test_challenge_attribute_controls_new_packets() -> None:
    """Verify assigning challenge changes every subsequent request packet."""
    protocol = A2SClientProtocol()
    protocol.challenge = 123456

    assert protocol.info().challenge == 123456
    assert protocol.players().challenge == 123456
    assert protocol.rules().challenge == 123456
    assert protocol.challenge == 123456


def test_request_builders_return_new_packets_without_mutating_state() -> None:
    """Verify request builder return types, challenge values, and purity."""
    protocol = A2SClientProtocol(challenge=321)

    info = protocol.info()
    players = protocol.players()
    rules = protocol.rules()

    assert isinstance(info, ClientPacketInfo)
    assert isinstance(players, ClientPacketPlayers)
    assert isinstance(rules, ClientPacketRules)
    assert info is not protocol.info()

    assert info.challenge == 321
    assert players.challenge == 321
    assert rules.challenge == 321
    assert protocol.challenge == 321
    assert protocol.events_received() == []
    assert protocol.invalidate_response(1) is None


def test_events_received_returns_order_and_clears_queue() -> None:
    """Verify queued events are returned once in emission order."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(simple_datagram(challenge_payload(11)))
    protocol.receive_datagram(simple_datagram(players_payload()))
    protocol.receive_datagram(simple_datagram(rules_payload()))

    events = protocol.events_received()
    assert [type(event) for event in events] == [
        ClientEventChallenge,
        ClientEventPlayers,
        ClientEventRules,
    ]
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 11
    assert isinstance(events[1], ClientEventPlayers)
    assert len(events[1]) == 2
    assert isinstance(events[2], ClientEventRules)
    assert dict(events[2].rules) == {b"hostname": b"Example", b"empty": b""}
    assert protocol.events_received() == []


def test_invalidate_response_removes_only_the_exact_id() -> None:
    """Verify invalidation returns and removes only the matching buffer."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(response_id=11, total=2, current=0, payload=b"A"),
    )
    protocol.receive_datagram(
        source_multi_datagram(response_id=12, total=2, current=0, payload=b"B"),
    )

    removed = protocol.invalidate_response(11)
    assert isinstance(removed, MultiPartResponse)
    assert removed.id == 11
    assert removed.total == 2
    assert removed.payloads == {0: b"A"}
    assert protocol.invalidate_response(11) is None

    other = protocol.invalidate_response(12)
    assert isinstance(other, MultiPartResponse)
    assert other.id == 12
    assert other.payloads == {0: b"B"}
    assert protocol.invalidate_response(13) is None


def test_failed_datagram_leaves_challenge_and_events_unchanged() -> None:
    """Verify malformed datagrams raise PayloadError without updating state."""
    protocol = A2SClientProtocol(challenge=5)
    with pytest.raises(IncompletePayloadError) as exc_info:
        protocol.receive_datagram(simple_datagram(b"\x41\x01\x02"))
    assert str(exc_info.value) == "Server sent incomplete A2S payload"
    assert isinstance(exc_info.value.__cause__, EOFError)
    assert protocol.challenge == 5
    assert protocol.events_received() == []

    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            simple_datagram(challenge_payload(99) + b"\x00"),
        )
    assert protocol.challenge == 5
    assert protocol.events_received() == []

    protocol.receive_datagram(simple_datagram(challenge_payload(77)))
    with pytest.raises(PayloadError):
        protocol.receive_datagram(simple_datagram(b"\x44"))
    assert protocol.challenge == 77
    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 77


def test_failed_multipart_completion_leaves_buffer_unchanged() -> None:
    """Verify a malformed completed payload does not consume buffered parts."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=3,
            total=2,
            current=0,
            payload=b"\x99",
        ),
    )

    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=3,
                total=2,
                current=1,
                payload=b"rest",
            ),
        )

    buffered = protocol.invalidate_response(3)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.payloads == {0: b"\x99"}
    assert protocol.events_received() == []


def test_simple_and_multipart_emit_one_event_only_after_success() -> None:
    """Verify partial parts emit nothing and complete assembly emits one event."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(simple_datagram(challenge_payload(5)))
    simple_events = protocol.events_received()
    assert len(simple_events) == 1

    payload = challenge_payload(9)
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=4,
            total=2,
            current=0,
            payload=payload[:2],
        ),
    )
    assert protocol.events_received() == []

    protocol.receive_datagram(
        source_multi_datagram(
            response_id=4,
            total=2,
            current=1,
            payload=payload[2:],
        ),
    )
    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 9


def test_both_protocols_recognize_every_payload_type() -> None:
    """Verify Source and Goldsource protocols parse every selector payload."""
    for protocol_type in (A2SClientProtocol, A2SGoldsourceClientProtocol):
        protocol = protocol_type()
        protocol.receive_datagram(simple_datagram(challenge_payload(10)))
        protocol.receive_datagram(simple_datagram(source_info_payload()))
        protocol.receive_datagram(simple_datagram(goldsource_info_payload()))
        protocol.receive_datagram(simple_datagram(players_payload()))
        protocol.receive_datagram(simple_datagram(rules_payload()))

        events = protocol.events_received()
        assert [type(event) for event in events] == [
            ClientEventChallenge,
            ClientEventInfo,
            ClientEventGoldsourceInfo,
            ClientEventPlayers,
            ClientEventRules,
        ]


def test_protocols_decode_their_own_multipart_framing() -> None:
    """Verify each protocol assembles multipart datagrams in its dialect."""
    source = A2SClientProtocol()
    source_part = challenge_payload(12)
    source.receive_datagram(
        source_multi_datagram(
            response_id=20,
            total=2,
            current=0,
            payload=source_part[:2],
        ),
    )
    source.receive_datagram(
        source_multi_datagram(
            response_id=20,
            total=2,
            current=1,
            payload=source_part[2:],
        ),
    )
    source_events = source.events_received()
    assert len(source_events) == 1
    assert isinstance(source_events[0], ClientEventChallenge)
    assert source_events[0].challenge == 12

    goldsource = A2SGoldsourceClientProtocol()
    gs_part = challenge_payload(34)
    goldsource.receive_datagram(
        goldsource_multi_datagram(
            response_id=21,
            total=2,
            current=0,
            payload=gs_part[:2],
        ),
    )
    goldsource.receive_datagram(
        goldsource_multi_datagram(
            response_id=21,
            total=2,
            current=1,
            payload=gs_part[2:],
        ),
    )
    gs_events = goldsource.events_received()
    assert len(gs_events) == 1
    assert isinstance(gs_events[0], ClientEventChallenge)
    assert gs_events[0].challenge == 34


def test_single_part_multipart_response_emits_event_without_buffering() -> None:
    """Verify a complete one-part multipart response is not left buffered."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=22,
            total=1,
            current=0,
            payload=challenge_payload(77),
        ),
    )

    assert protocol.events_received() == [ClientEventChallenge(challenge=77)]
    assert protocol.invalidate_response(22) is None


def test_multipart_strips_nested_simple_header_for_source_players() -> None:
    """Source multipart players payloads accept a nested 0xFFFFFFFF header.

    Some Source servers assemble ``A2S_PLAYER`` responses with a redundant
    simple-response header inside the split payload, as seen in the
    malformed-response corpus for CSS and TF2 and documented by Valve's Server
    queries page. Stripping exactly one leading header yields the normal 0x44
    selector payload.
    """
    nested = b"\xff\xff\xff\xff" + players_payload()
    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=30,
            total=2,
            current=0,
            payload=nested[:8],
        ),
    )
    assert protocol.events_received() == []

    protocol.receive_datagram(
        source_multi_datagram(
            response_id=30,
            total=2,
            current=1,
            payload=nested[8:],
        ),
    )
    assert protocol.events_received() == [
        ClientEventPlayers(
            players=[
                Player(index=0, name="Alice", score=10, duration=12.5),
                Player(index=1, name="Bob", score=-3, duration=0.5),
            ],
        ),
    ]


def test_multipart_strips_nested_simple_header_after_challenge_prelude() -> None:
    """Source multipart rules unwrap a nested header after a challenge prelude.

    Some Source servers return a simple 0x41 challenge prelude followed by a
    split ``A2S_RULES`` payload whose assembled bytes begin with a redundant
    0xFFFFFFFF header, as reproduced for CSS and TF2. The prelude updates the
    challenge normally, and the assembled rules payload is unwrapped before
    selector dispatch.
    """
    protocol = A2SClientProtocol()
    protocol.receive_datagram(simple_datagram(challenge_payload(77)))
    assert protocol.events_received() == [ClientEventChallenge(challenge=77)]

    nested = b"\xff\xff\xff\xff" + rules_payload()
    parts = [nested[:4], nested[4:10], nested[10:]]
    for current, payload in enumerate(parts):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=31,
                total=len(parts),
                current=current,
                payload=payload,
            ),
        )
    assert protocol.events_received() == [
        ClientEventRules(rules={b"hostname": b"Example", b"empty": b""}),
    ]


def test_multipart_strips_nested_simple_header_for_goldsource_rules() -> None:
    """Goldsource multipart rules payloads accept a nested 0xFFFFFFFF header.

    Counter-Strike Goldsource servers in the malformed-response corpus nest a
    simple-response header before the 0x45 rules selector inside a split
    payload. The same multipart normalization strips it for the Goldsource
    framing dialect without affecting later parts.
    """
    nested = b"\xff\xff\xff\xff" + rules_payload()
    protocol = A2SGoldsourceClientProtocol()
    parts = [nested[:6], nested[6:]]
    for current, payload in enumerate(parts):
        protocol.receive_datagram(
            goldsource_multi_datagram(
                response_id=32,
                total=len(parts),
                current=current,
                payload=payload,
            ),
        )
    assert protocol.events_received() == [
        ClientEventRules(rules={b"hostname": b"Example", b"empty": b""}),
    ]


def test_multipart_strips_nested_simple_header_after_decompression() -> None:
    """Compressed Source multipart payloads also unwrap a nested header.

    The nested header is inside the compressed response body, so normalization
    must happen after assembly and bz2 decompression rather than on the raw
    compressed bytes.
    """
    nested = b"\xff\xff\xff\xff" + rules_payload()
    compressed = bz2.compress(nested)
    checksum = zlib.crc32(nested) & 0xFFFFFFFF
    split = len(compressed) // 2
    protocol = A2SClientProtocol()
    for current, payload in enumerate((compressed[:split], compressed[split:])):
        protocol.receive_datagram(
            source_compressed_multi_datagram(
                response_id=0x80000021,
                total=2,
                current=current,
                payload=payload,
                compression=(len(nested), checksum),
            ),
        )
    assert protocol.events_received() == [
        ClientEventRules(rules={b"hostname": b"Example", b"empty": b""}),
    ]


def test_simple_response_does_not_strip_nested_simple_header() -> None:
    """Simple responses keep strict selector dispatch after their outer header.

    Only assembled multipart payloads are normalized. A simple response whose
    payload itself begins with 0xFFFFFFFF still dispatches on the first 0xFF
    byte and raises UnknownPayloadHeaderError.
    """
    protocol = A2SClientProtocol()
    datagram = simple_datagram(b"\xff\xff\xff\xff" + players_payload())
    with pytest.raises(UnknownPayloadHeaderError) as exc_info:
        protocol.receive_datagram(datagram)
    assert exc_info.value.header == 0xFF


def test_multipart_strips_only_one_nested_simple_header() -> None:
    """Repeated nested headers are not stripped as a compatibility shortcut.

    The corpus and Valve's documentation describe a single erroneously nested
    simple-response header. A payload with two leading headers must still
    reject the second 0xFF as an unknown selector.
    """
    nested = b"\xff\xff\xff\xff" * 2 + players_payload()
    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=33,
            total=2,
            current=0,
            payload=nested[:8],
        ),
    )
    with pytest.raises(UnknownPayloadHeaderError) as exc_info:
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=33,
                total=2,
                current=1,
                payload=nested[8:],
            ),
        )
    assert exc_info.value.header == 0xFF
    buffered = protocol.invalidate_response(33)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.payloads == {0: nested[:8]}
    assert protocol.events_received() == []


def test_multipart_nested_header_keeps_failed_payload_atomic() -> None:
    """A malformed payload after unwrapping still leaves buffered parts intact.

    Stripping a valid nested header must not commit multipart state when the
    unwrapped selector or body is invalid; the failed datagram leaves the
    previously buffered part available for inspection or retry.
    """
    nested = b"\xff\xff\xff\xff\x99"
    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=34,
            total=2,
            current=0,
            payload=nested[:2],
        ),
    )
    with pytest.raises(UnknownPayloadHeaderError) as exc_info:
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=34,
                total=2,
                current=1,
                payload=nested[2:],
            ),
        )
    assert exc_info.value.header == 0x99
    buffered = protocol.invalidate_response(34)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.payloads == {0: nested[:2]}
    assert protocol.events_received() == []


def test_multipart_response_public_attributes_and_mutability() -> None:
    """Verify MultiPartResponse fields, defaults, and mutability."""
    response = MultiPartResponse(
        id=0x80000005,
        total=2,
        compressed=Compression(size=10, checksum=123),
    )
    other = MultiPartResponse(id=1, total=1, compressed=None)

    assert response.id == 0x80000005
    assert response.total == 2
    assert response.compressed == Compression(size=10, checksum=123)
    assert response.payloads == {}
    assert other.payloads == {}

    response.payloads[0] = b"a"
    assert response.payloads == {0: b"a"}
    assert other.payloads == {}

    response.id = 6
    response.total = 3
    response.compressed = None
    assert response.id == 6
    assert response.total == 3
    assert response.compressed is None


def test_protocol_buffer_retains_raw_id_and_compression_metadata() -> None:
    """Verify buffered Source responses preserve raw ID and compression."""
    protocol = A2SClientProtocol()
    raw_id = 0x80000005
    protocol.receive_datagram(
        source_compressed_multi_datagram(
            response_id=raw_id,
            total=2,
            current=0,
            payload=b"x",
            compression=(10, 123),
        ),
    )

    buffered = protocol.invalidate_response(raw_id)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.id == raw_id
    assert buffered.compressed == Compression(size=10, checksum=123)


def test_multipart_add_validates_header_and_stores_payload() -> None:
    """Verify MultiPartResponse.add checks every invariant atomically."""
    response = MultiPartResponse(id=5, total=2, compressed=None)
    response.add(
        MultiHeader(
            id=5,
            current=0,
            total=2,
            size=1248,
            compressed=None,
        ),
        b"first",
    )
    assert response.payloads == {0: b"first"}

    invalid_headers = [
        MultiHeader(id=6, current=1, total=2, size=1248, compressed=None),
        MultiHeader(id=5, current=1, total=3, size=1248, compressed=None),
        MultiHeader(id=5, current=-1, total=2, size=1248, compressed=None),
        MultiHeader(id=5, current=2, total=2, size=1248, compressed=None),
        MultiHeader(id=5, current=0, total=2, size=1248, compressed=None),
        MultiHeader(
            id=5,
            current=1,
            total=2,
            size=1248,
            compressed=Compression(size=1, checksum=2),
        ),
    ]
    for header in invalid_headers:
        with pytest.raises(PayloadError):
            response.add(header, b"bad")
        assert response.payloads == {0: b"first"}

    compressed_response = MultiPartResponse(
        id=7,
        total=2,
        compressed=Compression(size=4, checksum=9),
    )
    compressed_response.add(
        MultiHeader(
            id=7,
            current=0,
            total=2,
            size=1248,
            compressed=Compression(size=4, checksum=9),
        ),
        b"a",
    )
    with pytest.raises(PayloadError):
        compressed_response.add(
            MultiHeader(
                id=7,
                current=1,
                total=2,
                size=1248,
                compressed=Compression(size=4, checksum=10),
            ),
            b"b",
        )
    assert compressed_response.payloads == {0: b"a"}

    zero_response = MultiPartResponse(id=9, total=0, compressed=None)
    with pytest.raises(PayloadError):
        zero_response.add(
            MultiHeader(
                id=9,
                current=0,
                total=0,
                size=1248,
                compressed=None,
            ),
            b"x",
        )
    assert zero_response.payloads == {}


def test_multipart_add_accepts_goldsource_header_without_compression_check() -> None:
    """Verify Goldsource headers carry no compression metadata for add()."""
    response = MultiPartResponse(
        id=11,
        total=2,
        compressed=Compression(size=4, checksum=9),
    )
    response.add(MultiGoldsourceHeader(id=11, current=0, total=2), b"g")
    assert response.payloads == {0: b"g"}


def test_multipart_assemble_incomplete_order_and_idempotence() -> None:
    """Verify assemble waits for all parts, orders them, and is idempotent."""
    response = MultiPartResponse(id=1, total=3, compressed=None)
    assert response.assemble() is None

    response.payloads = {0: b"a", 2: b"c"}
    assert response.assemble() is None

    response.payloads = {2: b"c", 0: b"a", 1: b"b"}
    before = dict(response.payloads)
    assert response.assemble() == b"abc"
    assert response.payloads == before
    assert response.assemble() == b"abc"
    assert response.payloads == before


def test_multipart_assemble_rejects_nonpositive_total() -> None:
    """Verify assemble rejects total values at or below zero."""
    for total in (0, -1):
        response = MultiPartResponse(id=2, total=total, compressed=None)
        with pytest.raises(PayloadError):
            response.assemble()
        assert response.payloads == {}


def test_multipart_assemble_rejects_out_of_range_keys_atomically() -> None:
    """Verify assemble rejects keys outside the total range without mutation."""
    response = MultiPartResponse(id=3, total=2, compressed=None)

    response.payloads = {0: b"a", 2: b"x"}
    before = dict(response.payloads)
    with pytest.raises(PayloadIndicesOutOfRangeError) as exc_info:
        response.assemble()
    assert exc_info.value.total == 2
    assert exc_info.value.indices == (2,)
    assert response.payloads == before

    response.payloads = {0: b"a", 1: b"b", 2: b"x"}
    before = dict(response.payloads)
    with pytest.raises(PayloadIndicesOutOfRangeError) as exc_info:
        response.assemble()
    assert exc_info.value.indices == (2,)
    assert response.payloads == before

    response.payloads = {-1: b"x", 0: b"a", 1: b"b"}
    before = dict(response.payloads)
    with pytest.raises(PayloadIndicesOutOfRangeError) as exc_info:
        response.assemble()
    assert exc_info.value.indices == (-1,)
    assert response.payloads == before


def test_multipart_assemble_validates_compressed_payload() -> None:
    """Verify bz2 decompression and metadata checks for compressed responses."""
    original = challenge_payload(0)
    compressed = bz2.compress(original)
    checksum = zlib.crc32(original) & 0xFFFFFFFF
    compression = Compression(size=len(original), checksum=checksum)

    response = MultiPartResponse(
        id=0x80000001,
        total=2,
        compressed=compression,
    )
    response.add(
        MultiHeader(
            id=0x80000001,
            current=0,
            total=2,
            size=1248,
            compressed=compression,
        ),
        compressed[:3],
    )
    response.add(
        MultiHeader(
            id=0x80000001,
            current=1,
            total=2,
            size=1248,
            compressed=compression,
        ),
        compressed[3:],
    )
    before = dict(response.payloads)
    assert response.assemble() == original
    assert response.payloads == before
    assert response.assemble() == original
    assert response.payloads == before

    wrong_size = MultiPartResponse(
        id=2,
        total=1,
        compressed=Compression(size=len(original) + 1, checksum=checksum),
    )
    wrong_size.payloads = {0: compressed}
    before = dict(wrong_size.payloads)
    with pytest.raises(PayloadError):
        wrong_size.assemble()
    assert wrong_size.payloads == before

    wrong_checksum = MultiPartResponse(
        id=3,
        total=1,
        compressed=Compression(size=len(original), checksum=checksum ^ 1),
    )
    wrong_checksum.payloads = {0: compressed}
    before = dict(wrong_checksum.payloads)
    with pytest.raises(PayloadError):
        wrong_checksum.assemble()
    assert wrong_checksum.payloads == before

    corrupt = MultiPartResponse(
        id=4,
        total=1,
        compressed=Compression(size=len(original), checksum=checksum),
    )
    corrupt.payloads = {0: b"not bz2 data"}
    before = dict(corrupt.payloads)
    with pytest.raises(PayloadError):
        corrupt.assemble()
    assert corrupt.payloads == before


def test_source_multipart_fixes_metadata_and_tracks_size_privately() -> None:
    """Verify later Source parts must match first-part metadata atomically."""
    part = challenge_payload(50)

    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=7,
            total=2,
            current=0,
            size=100,
            payload=part[:2],
        ),
    )
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=7,
                total=2,
                current=1,
                size=200,
                payload=part[2:],
            ),
        )
    buffered = protocol.invalidate_response(7)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.total == 2
    assert buffered.payloads == {0: part[:2]}
    assert not hasattr(buffered, "size")
    assert protocol.events_received() == []

    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=8,
            total=2,
            current=0,
            size=100,
            payload=part[:2],
        ),
    )
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=8,
                total=3,
                current=1,
                size=100,
                payload=part[2:],
            ),
        )
    buffered = protocol.invalidate_response(8)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.total == 2
    assert buffered.payloads == {0: part[:2]}
    assert protocol.events_received() == []


def test_source_multipart_fixes_compression_metadata() -> None:
    """Verify later Source parts cannot change compression metadata."""
    original = challenge_payload(60)
    compressed = bz2.compress(original)
    size = len(original)
    checksum = zlib.crc32(original) & 0xFFFFFFFF
    raw_id = 0x80000007

    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_compressed_multi_datagram(
            response_id=raw_id,
            total=2,
            current=0,
            payload=compressed[:3],
            compression=(size, checksum),
        ),
    )
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_compressed_multi_datagram(
                response_id=raw_id,
                total=2,
                current=1,
                payload=compressed[3:],
                compression=(size, checksum ^ 1),
            ),
        )

    buffered = protocol.invalidate_response(raw_id)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.id == raw_id
    assert buffered.compressed == Compression(size=size, checksum=checksum)
    assert buffered.payloads == {0: compressed[:3]}
    assert protocol.events_received() == []


def test_source_multipart_assembles_valid_compressed_response() -> None:
    """Verify valid compressed Source multipart responses emit one event."""
    original = challenge_payload(64)
    compressed = bz2.compress(original)
    checksum = zlib.crc32(original) & 0xFFFFFFFF
    raw_id = 0x80000008

    protocol = A2SClientProtocol()
    protocol.receive_datagram(
        source_compressed_multi_datagram(
            response_id=raw_id,
            total=2,
            current=0,
            payload=compressed[:3],
            compression=(len(original), checksum),
        ),
    )
    assert protocol.events_received() == []
    protocol.receive_datagram(
        source_compressed_multi_datagram(
            response_id=raw_id,
            total=2,
            current=1,
            payload=compressed[3:],
            compression=(len(original), checksum),
        ),
    )

    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 64
    assert protocol.invalidate_response(raw_id) is None


def test_completed_response_is_removed_and_id_can_be_reused() -> None:
    """Verify complete responses are removed and later parts start anew."""
    protocol = A2SClientProtocol()
    part = challenge_payload(70)
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=9,
            total=2,
            current=0,
            payload=part[:2],
        ),
    )
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=9,
            total=2,
            current=1,
            payload=part[2:],
        ),
    )
    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 70
    assert protocol.invalidate_response(9) is None

    next_part = challenge_payload(71)
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=9,
            total=2,
            current=1,
            payload=next_part[2:],
        ),
    )
    assert protocol.events_received() == []
    buffered = protocol.invalidate_response(9)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.total == 2
    assert buffered.payloads == {1: next_part[2:]}

    protocol.receive_datagram(
        source_multi_datagram(
            response_id=10,
            total=2,
            current=0,
            payload=b"x",
        ),
    )
    assert protocol.invalidate_response(10) is not None
    assert protocol.invalidate_response(10) is None


def test_challenge_payload_rejects_gmc_proxy_padding() -> None:
    """Reject the GMC Hosting proxy's padded challenge without changing state.

    Four Rust servers behind GMC Hosting DDoS-protected anycast IPs reply to
    A2S_PLAYER with 0x41, challenge cfbfdabc, and 15 trailing NUL bytes. The
    padded frame is malformed; a clean 9-byte challenge from the same server's
    rules path still updates state normally.
    """
    protocol = A2SClientProtocol(challenge=5)
    padded = challenge_payload(-1126514737) + b"\x00" * 15

    with pytest.raises(MalformedPayloadError) as exc_info:
        protocol.receive_datagram(simple_datagram(padded))

    cause = exc_info.value.__cause__
    assert isinstance(cause, UnexpectedTrailingDataError)
    assert cause.data == b"\x00" * 15
    assert protocol.challenge == 5
    assert protocol.events_received() == []

    protocol.receive_datagram(simple_datagram(challenge_payload(-1126514737)))
    events = protocol.events_received()
    assert events == [ClientEventChallenge(challenge=-1126514737)]
    assert protocol.challenge == -1126514737


def test_challenge_payload_updates_state_and_emits_event() -> None:
    """Verify challenge payloads update signed challenge and append events."""
    protocol = A2SClientProtocol()
    for value in (123456789, -42, 0x7FFFFFFF, -0x80000000):
        protocol.receive_datagram(simple_datagram(challenge_payload(value)))
        assert protocol.challenge == value
        events = protocol.events_received()
        assert len(events) == 1
        assert isinstance(events[0], ClientEventChallenge)
        assert events[0].challenge == value


def test_source_info_payload_emits_client_event_info() -> None:
    """Verify a valid Source INFO payload appends ClientEventInfo."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(simple_datagram(source_info_payload()))
    events = protocol.events_received()
    assert events == [
        ClientEventInfo(
            protocol=17,
            name="Test Server",
            map="test_map",
            folder="test_folder",
            game="Test Game",
            id=1234,
            players=3,
            max_players=16,
            bots=1,
            type=ServerType.DEDICATED,
            environment=Environment.LINUX,
            visibility=Visibility.PUBLIC,
            vac=VAC.SECURE,
            version="1.0.0",
            extra=None,
        ),
    ]


def test_goldsource_info_payload_emits_goldsource_info_event() -> None:
    """Verify a valid Goldsource INFO payload appends its event type."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(simple_datagram(goldsource_info_payload()))
    events = protocol.events_received()
    assert events == [
        ClientEventGoldsourceInfo(
            address="127.0.0.1:27015",
            name="GS Server",
            map="gs_map",
            folder="gs_folder",
            game="GS Game",
            players=2,
            max_players=16,
            protocol=48,
            type=ServerType.DEDICATED,
            environment=Environment.LINUX,
            visibility=Visibility.PUBLIC,
            mod=None,
            vac=VAC.SECURE,
            bots=2,
        ),
    ]


def test_players_payload_emits_players_event() -> None:
    """Verify a valid players payload appends ClientEventPlayers."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(simple_datagram(players_payload()))
    events = protocol.events_received()
    assert events == [
        ClientEventPlayers(
            players=[
                Player(index=0, name="Alice", score=10, duration=12.5),
                Player(index=1, name="Bob", score=-3, duration=0.5),
            ],
        ),
    ]


def test_reforger_big_endian_split_header_is_rejected() -> None:
    """Reject Arma Reforger's big-endian split header pending support (#1).

    Reforger prefixes split responses with ``ff ff ff fe`` and big-endian
    fields instead of Valve's little-endian split header; see
    https://github.com/thegamecracks/little-a2s/issues/1.
    """
    protocol = A2SClientProtocol()
    datagram = b"\xff\xff\xff\xfe\x00\x00\x00\x64\x00\x00\x00\x00\xff\xff\xff\xff\x44\x00"

    with pytest.raises(MalformedPayloadError) as exc_info:
        protocol.receive_datagram(datagram)

    assert isinstance(exc_info.value.__cause__, ValueError)
    assert protocol.events_received() == []


def test_players_payload_rejects_reforger_extra_record_field() -> None:
    """Reject Arma Reforger's 20-byte player records pending support (#1).

    Reforger appends an undocumented 4-byte suffix after duration; see
    https://github.com/thegamecracks/little-a2s/issues/1.
    """
    protocol = A2SClientProtocol()
    payload = b"\x44\x01\x00player\x00" + b"\x00" * 11 + b"\x01"

    with pytest.raises(MalformedPayloadError) as exc_info:
        protocol.receive_datagram(simple_datagram(payload))

    cause = exc_info.value.__cause__
    assert isinstance(cause, UnexpectedTrailingDataError)
    assert cause.data == b"\x00\x00\x00\x01"
    assert protocol.events_received() == []


def test_players_payload_0xff_sentinel_emits_all_records() -> None:
    """Rust uses 0xFF as an overflow sentinel rather than an exact count.

    Rust servers with more than 255 players send 0xFF as the A2S_PLAYER count
    and append standard records until EOF (python-a2s issue #24); a live
    Rustafied query reproduced 1257 records this way. The protocol consumes
    every record in the received payload.
    """
    record = b"\x00p\x00" + struct.pack("<if", 0, 0.0)
    payload = b"\x44\xff" + record * 256
    protocol = A2SClientProtocol()

    protocol.receive_datagram(simple_datagram(payload))

    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventPlayers)
    assert len(events[0].players) == 256
    assert events[0].players[0] == Player(index=0, name="p", score=0, duration=0.0)


def test_players_payload_0xff_rejects_truncated_final_record() -> None:
    """EOF after partial record bytes is still an incomplete payload."""
    record = b"\x00p\x00" + struct.pack("<if", 0, 0.0)
    incomplete = b"\x44\xff" + record * 255 + b"\x00partial"
    protocol = A2SClientProtocol()

    with pytest.raises(IncompletePayloadError) as exc_info:
        protocol.receive_datagram(simple_datagram(incomplete))

    assert isinstance(exc_info.value.__cause__, EOFError)
    assert protocol.events_received() == []


def test_players_payload_rejects_missing_declared_record() -> None:
    """Verify a count exceeding complete records emits no player event."""
    protocol = A2SClientProtocol()
    incomplete = b"\x44\x03" + players_payload()[2:]

    with pytest.raises(IncompletePayloadError) as exc_info:
        protocol.receive_datagram(simple_datagram(incomplete))

    assert isinstance(exc_info.value.__cause__, EOFError)
    assert protocol.events_received() == []


def test_bare_single_byte_response_is_incomplete_framing() -> None:
    """Verify a bare 0x07 datagram is rejected without emitting an event.

    Myth of Empires game ports replied to A2S_PLAYER and A2S_RULES with this
    single byte; it has no 0xFFFFFFFF header or response selector and must not
    be accepted as an empty payload or challenge.
    """
    protocol = A2SClientProtocol()

    with pytest.raises(IncompletePayloadError) as exc_info:
        protocol.receive_datagram(b"\x07")

    assert isinstance(exc_info.value.__cause__, EOFError)
    assert protocol.events_received() == []


def test_rules_payload_emits_rules_event() -> None:
    """Verify a valid rules payload appends ClientEventRules."""
    protocol = A2SClientProtocol()
    protocol.receive_datagram(simple_datagram(rules_payload()))
    events = protocol.events_received()
    assert events == [
        ClientEventRules(rules={b"hostname": b"Example", b"empty": b""}),
    ]


def test_payload_parsing_ignores_last_request_method() -> None:
    """Verify any recognized payload is parsed regardless of prior request."""
    protocol = A2SClientProtocol()

    protocol.info()
    protocol.receive_datagram(simple_datagram(players_payload()))
    assert [type(event) for event in protocol.events_received()] == [
        ClientEventPlayers,
    ]

    protocol.players()
    protocol.receive_datagram(simple_datagram(rules_payload()))
    assert [type(event) for event in protocol.events_received()] == [
        ClientEventRules,
    ]

    protocol.rules()
    protocol.receive_datagram(simple_datagram(challenge_payload(55)))
    assert protocol.challenge == 55
    assert [type(event) for event in protocol.events_received()] == [
        ClientEventChallenge,
    ]

    protocol.info()
    protocol.receive_datagram(simple_datagram(goldsource_info_payload()))
    assert [type(event) for event in protocol.events_received()] == [
        ClientEventGoldsourceInfo,
    ]


def test_malformed_payload_leaves_state_and_queue_unchanged() -> None:
    """Verify malformed payloads raise PayloadError without side effects."""
    protocol = A2SClientProtocol(challenge=31)
    protocol.receive_datagram(simple_datagram(challenge_payload(44)))
    with pytest.raises(PayloadError):
        protocol.receive_datagram(simple_datagram(b"\x49\x00"))

    assert protocol.challenge == 44
    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 44


def test_interleaved_multipart_ids_are_tracked_independently() -> None:
    """Verify multiple IDs can be incomplete and parts may arrive out of order."""
    protocol = A2SClientProtocol()
    first = challenge_payload(101)
    second = challenge_payload(202)

    protocol.receive_datagram(
        source_multi_datagram(
            response_id=1,
            total=2,
            current=1,
            payload=first[2:],
        ),
    )
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=2,
            total=2,
            current=1,
            payload=second[2:],
        ),
    )
    assert protocol.events_received() == []

    protocol.receive_datagram(
        source_multi_datagram(
            response_id=1,
            total=2,
            current=0,
            payload=first[:2],
        ),
    )
    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 101

    protocol.receive_datagram(
        source_multi_datagram(
            response_id=2,
            total=2,
            current=0,
            payload=second[:2],
        ),
    )
    events = protocol.events_received()
    assert len(events) == 1
    assert isinstance(events[0], ClientEventChallenge)
    assert events[0].challenge == 202


def test_malformed_multipart_framing_is_rejected_atomically() -> None:
    """Verify zero total, out-of-range index, duplicates, and bad metadata fail."""
    protocol = A2SClientProtocol()
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=1,
                total=0,
                current=0,
                payload=challenge_payload(1),
            ),
        )
    assert protocol.invalidate_response(1) is None
    assert protocol.events_received() == []

    protocol = A2SGoldsourceClientProtocol()
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            goldsource_multi_datagram(
                response_id=1,
                total=0,
                current=0,
                payload=challenge_payload(1),
            ),
        )
    assert protocol.invalidate_response(1) is None

    protocol = A2SClientProtocol()
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=2,
                total=2,
                current=2,
                payload=challenge_payload(1),
            ),
        )
    assert protocol.invalidate_response(2) is None

    protocol = A2SGoldsourceClientProtocol()
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            goldsource_multi_datagram(
                response_id=2,
                total=2,
                current=2,
                payload=challenge_payload(1),
            ),
        )
    assert protocol.invalidate_response(2) is None

    protocol = A2SClientProtocol()
    duplicate_part = challenge_payload(3)
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=3,
            total=2,
            current=0,
            payload=duplicate_part[:2],
        ),
    )
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=3,
                total=2,
                current=0,
                payload=duplicate_part[2:],
            ),
        )
    buffered = protocol.invalidate_response(3)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.payloads == {0: duplicate_part[:2]}

    protocol = A2SClientProtocol()
    raw_id = 0x80000001
    malformed_compression = (
        b"\xfe\xff\xff\xff"
        + raw_id.to_bytes(4, "little")
        + bytes([1, 0])
        + (1248).to_bytes(2, "little")
        + b"\x41"
    )
    with pytest.raises(PayloadError):
        protocol.receive_datagram(malformed_compression)
    assert protocol.invalidate_response(raw_id) is None
    assert protocol.events_received() == []


def test_trailing_bytes_after_payload_are_rejected() -> None:
    """Verify extra bytes after a complete parsed payload are malformed."""
    protocol = A2SClientProtocol()
    with pytest.raises(MalformedPayloadError) as exc_info:
        protocol.receive_datagram(
            simple_datagram(challenge_payload(5) + b"\x00"),
        )
    assert str(exc_info.value) == (
        "Server sent malformed A2S payload: unexpected trailing data: 1 unread byte"
    )
    cause = exc_info.value.__cause__
    assert isinstance(cause, UnexpectedTrailingDataError)
    assert cause.data == b"\x00"
    assert protocol.challenge == -1
    assert protocol.events_received() == []

    protocol = A2SClientProtocol()
    payload = challenge_payload(5) + b"\x00"
    protocol.receive_datagram(
        source_multi_datagram(
            response_id=4,
            total=2,
            current=0,
            payload=payload[:2],
        ),
    )
    with pytest.raises(PayloadError):
        protocol.receive_datagram(
            source_multi_datagram(
                response_id=4,
                total=2,
                current=1,
                payload=payload[2:],
            ),
        )
    assert protocol.challenge == -1
    assert protocol.events_received() == []
    buffered = protocol.invalidate_response(4)
    assert isinstance(buffered, MultiPartResponse)
    assert buffered.payloads == {0: payload[:2]}
