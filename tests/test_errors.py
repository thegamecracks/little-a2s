"""Conformance tests for the specific public exception hierarchy."""

from __future__ import annotations

import pickle
from enum import IntEnum

import pytest

from little_a2s import (
    AddressFieldRangeError,
    AddressFieldTypeError,
    AddressHostFormatError,
    AddressHostTypeError,
    AddressLengthError,
    AddressPortRangeError,
    AddressPortTypeError,
    AddressResolutionError,
    AddressTupleTypeError,
    ChallengeError,
    ChunkTotalMismatchError,
    ClientAlreadyStartedError,
    CompressionMismatchError,
    ConnectorDidNotConnectError,
    DecompressionError,
    DifficultyRangeError,
    DuplicateChunkError,
    DuplicateResponsePartError,
    Error,
    EventLoopMismatchError,
    ExpectedNullByteError,
    IncompleteEscapeSequenceError,
    IncompletePayloadError,
    InvalidReaderInputError,
    InvalidSocketTypeError,
    MalformedPayloadError,
    MissingArma3ChunksError,
    MissingRemoteAddressError,
    NoArma3ChunksError,
    NonIPv6TupleError,
    NonPositiveResponseTotalError,
    PacketSizeMismatchError,
    PayloadChecksumMismatchError,
    PayloadError,
    PayloadIndicesOutOfRangeError,
    PayloadSizeMismatchError,
    RemoteAddressDisallowedError,
    ResponseIDMismatchError,
    ResponsePartIndexRangeError,
    ResponseTotalMismatchError,
    SeparatorRangeError,
    SeparatorTypeError,
    ServerType,
    SteamIDLengthError,
    TransportAlreadyConnectedError,
    TransportNotConnectedError,
    UnexpectedTrailingDataError,
    UnknownEnumValueError,
    UnknownEscapeSequenceError,
    UnknownExtraDataFlagError,
    UnknownModPresenceError,
    UnknownPayloadHeaderError,
    UnsupportedArma3VersionError,
    Visibility,
)

EXCEPTION_CASES: list[
    tuple[
        type[Exception],
        tuple[object, ...],
        str,
        dict[str, object],
        tuple[type[Exception], ...],
    ]
] = [
    (
        NonPositiveResponseTotalError,
        (0,),
        "Server sent malformed multi-part response: expected a positive total, got 0",
        {"total": 0},
        (PayloadError, ValueError, Error),
    ),
    (
        ResponseIDMismatchError,
        (1, 2),
        "Server sent malformed multi-part response: expected ID 1, got 2",
        {"expected_id": 1, "actual_id": 2},
        (PayloadError, ValueError, Error),
    ),
    (
        ResponseTotalMismatchError,
        (2, 3),
        "Server sent malformed multi-part response: expected total 2, got 3",
        {"expected_total": 2, "actual_total": 3},
        (PayloadError, ValueError, Error),
    ),
    (
        ResponsePartIndexRangeError,
        (2, 2),
        "Server sent malformed multi-part response: expected part index in range [0, 2), got 2",
        {"total": 2, "current": 2},
        (PayloadError, ValueError, Error),
    ),
    (
        DuplicateResponsePartError,
        (1,),
        "Server sent malformed multi-part response: duplicate part index 1",
        {"current": 1},
        (PayloadError, ValueError, Error),
    ),
    (
        CompressionMismatchError,
        ("a", "b"),
        "Server sent malformed multi-part response: expected compression metadata 'a', got 'b'",
        {"expected": "a", "actual": "b"},
        (PayloadError, ValueError, Error),
    ),
    (
        PayloadIndicesOutOfRangeError,
        (2, (2, -1)),
        "Server sent malformed multi-part response: invalid payload indices for total 2: (2, -1)",
        {"total": 2, "indices": (2, -1)},
        (PayloadError, ValueError, Error),
    ),
    (
        DecompressionError,
        (),
        "Server sent malformed multi-part response: failed to decompress bz2 payload",
        {},
        (PayloadError, ValueError, Error),
    ),
    (
        PayloadSizeMismatchError,
        (10, 5),
        "Server sent malformed multi-part response: expected decompressed payload size 10, got 5",
        {"expected_size": 10, "actual_size": 5},
        (PayloadError, ValueError, Error),
    ),
    (
        PayloadChecksumMismatchError,
        (0x10, 0x20),
        (
            "Server sent malformed multi-part response: expected decompressed "
            "payload checksum 0x00000010, got 0x00000020"
        ),
        {"expected": 0x10, "actual": 0x20},
        (PayloadError, ValueError, Error),
    ),
    (
        IncompletePayloadError,
        ("Server sent incomplete A2S payload",),
        "Server sent incomplete A2S payload",
        {},
        (PayloadError, ValueError, Error),
    ),
    (
        MalformedPayloadError,
        ("Server sent malformed A2S payload: bad data",),
        "Server sent malformed A2S payload: bad data",
        {},
        (PayloadError, ValueError, Error),
    ),
    (
        PacketSizeMismatchError,
        (None, 4),
        "Server sent malformed multi-part response: expected packet size None, got 4",
        {"expected_size": None, "actual_size": 4},
        (PayloadError, ValueError, Error),
    ),
    (
        UnknownPayloadHeaderError,
        (0xAB,),
        "Server sent unknown payload header type 171 (0xAB)",
        {"header": 0xAB},
        (PayloadError, ValueError, Error),
    ),
    (
        UnknownExtraDataFlagError,
        (0x2,),
        "Unknown extra data flag bits: 2 (0x02); expected a subset of 0xF1",
        {"flag": 2},
        (ValueError, Error),
    ),
    (
        UnknownModPresenceError,
        (2,),
        "Unknown mod presence value: 2 (0x02); expected 0 or 1",
        {"value": 2},
        (ValueError, Error),
    ),
    (
        UnknownEnumValueError,
        ("ServerType", 88, "DEDICATED (100), LISTEN (108), or RELAY (112)"),
        (
            "Invalid ServerType value 88 (0x58); expected "
            "DEDICATED (100), LISTEN (108), or RELAY (112)"
        ),
        {
            "enum": "ServerType",
            "value": 88,
            "expected": "DEDICATED (100), LISTEN (108), or RELAY (112)",
        },
        (ValueError, Error),
    ),
    (
        InvalidReaderInputError,
        ("int",),
        "Expected bytes-like data or Readable, got int",
        {"input_type": "int"},
        (TypeError, Error),
    ),
    (
        ExpectedNullByteError,
        (1,),
        "Expected null byte, got 1 (0x01)",
        {"value": 1},
        (ValueError, Error),
    ),
    (
        SeparatorTypeError,
        ("str",),
        "Expected sep to be an integer, got str",
        {"sep_type": "str"},
        (TypeError, Error),
    ),
    (
        SeparatorRangeError,
        (256,),
        "Expected sep in range [0, 255], got 256",
        {"sep": 256},
        (ValueError, Error),
    ),
    (
        UnexpectedTrailingDataError,
        (b"\x01\x02",),
        "Unexpected trailing data: 2 unread bytes",
        {"data": b"\x01\x02"},
        (ValueError, Error),
    ),
    (
        UnsupportedArma3VersionError,
        (4,),
        "Invalid Arma 3 rules version 4; expected 2 or 3",
        {"version": 4},
        (ValueError, Error),
    ),
    (
        ChunkTotalMismatchError,
        (2, 3),
        "Arma 3 rule chunks disagree on total: expected 2, got 3",
        {"expected_total": 2, "actual_total": 3},
        (ValueError, Error),
    ),
    (
        DuplicateChunkError,
        (1,),
        "Duplicate Arma 3 rule chunk index 1",
        {"index": 1},
        (ValueError, Error),
    ),
    (
        NoArma3ChunksError,
        (),
        "Arma 3 rules contain no two-byte chunk entries",
        {},
        (ValueError, Error),
    ),
    (
        MissingArma3ChunksError,
        (3, (2,), ()),
        "Missing Arma 3 rule chunks: expected indices 1 through 3; missing 2",
        {"total": 3, "missing": (2,), "unexpected": ()},
        (ValueError, Error),
    ),
    (
        MissingArma3ChunksError,
        (2, (), (0, 3)),
        "Missing Arma 3 rule chunks: expected indices 1 through 2; unexpected 0, 3",
        {"total": 2, "missing": (), "unexpected": (0, 3)},
        (ValueError, Error),
    ),
    (
        IncompleteEscapeSequenceError,
        (5,),
        "Incomplete Arma 3 escape sequence at byte offset 5",
        {"offset": 5},
        (ValueError, Error),
    ),
    (
        UnknownEscapeSequenceError,
        (0x04, 5),
        "Unknown Arma 3 escape sequence byte 4 (0x04) at byte offset 5",
        {"escaped": 4, "offset": 5},
        (ValueError, Error),
    ),
    (
        DifficultyRangeError,
        (-1,),
        "Expected difficulty in range [0, 65535], got -1",
        {"value": -1},
        (ValueError, Error),
    ),
    (
        SteamIDLengthError,
        (0,),
        "Expected Arma 3 mod Steam ID length in range [1, 8], got 0",
        {"length": 0},
        (ValueError, Error),
    ),
    (
        AddressTupleTypeError,
        ("list",),
        "Expected address tuple, got list",
        {"got_type": "list"},
        (TypeError, Error),
    ),
    (
        AddressLengthError,
        (3,),
        "Expected 2-tuple or 4-tuple address, got length 3",
        {"length": 3},
        (TypeError, Error),
    ),
    (
        AddressFieldTypeError,
        ("flowinfo", "x"),
        "Address flowinfo must be an integer",
        {"field": "flowinfo", "value": "x"},
        (TypeError, Error),
    ),
    (
        AddressFieldRangeError,
        ("scopeid", -1),
        "Address scopeid must be in range [0, 4294967295], got -1",
        {"field": "scopeid", "value": -1},
        (ValueError, Error),
    ),
    (
        AddressHostTypeError,
        (),
        "Address host must be a string",
        {},
        (TypeError, Error),
    ),
    (
        AddressPortTypeError,
        (),
        "Address port must be an integer",
        {},
        (TypeError, Error),
    ),
    (
        AddressPortRangeError,
        (70000,),
        "Address port must be in range [0, 65535], got 70000",
        {"port": 70000},
        (ValueError, Error),
    ),
    (
        AddressHostFormatError,
        ("bad",),
        "Address host must be a numeric IP address: 'bad'",
        {"host": "bad"},
        (ValueError, Error),
    ),
    (
        NonIPv6TupleError,
        (),
        "Only IPv6 addresses may use 4-tuple form",
        {},
        (TypeError, Error),
    ),
    (
        InvalidSocketTypeError,
        (),
        "Socket type must be SOCK_DGRAM",
        {},
        (TypeError, Error),
    ),
    (
        AddressResolutionError,
        (),
        "Address could not be resolved",
        {},
        (OSError, Error),
    ),
    (
        RemoteAddressDisallowedError,
        ("Socket",),
        "Socket has remote address, addr= is disallowed",
        {"subject": "Socket"},
        (TypeError, Error),
    ),
    (
        MissingRemoteAddressError,
        ("Transport",),
        "Transport has no remote address, addr= is required",
        {"subject": "Transport"},
        (TypeError, Error),
    ),
    (
        EventLoopMismatchError,
        (),
        "Client is bound to a different event loop",
        {},
        (RuntimeError, Error),
    ),
    (
        ClientAlreadyStartedError,
        (),
        "Transport is not unstarted",
        {},
        (RuntimeError, Error),
    ),
    (
        ConnectorDidNotConnectError,
        (),
        "Connector failed to call connection_made()",
        {},
        (RuntimeError, Error),
    ),
    (
        TransportNotConnectedError,
        (),
        "Transport not connected",
        {},
        (RuntimeError, Error),
    ),
    (
        TransportAlreadyConnectedError,
        (),
        "Transport already connected",
        {},
        (RuntimeError, Error),
    ),
]


@pytest.mark.parametrize(
    ("exc_type", "args", "message", "attributes", "bases"),
    EXCEPTION_CASES,
    ids=[case[0].__name__ for case in EXCEPTION_CASES],
)
def test_concrete_exception_contract(
    exc_type: type[Exception],
    args: tuple[object, ...],
    message: str,
    attributes: dict[str, object],
    bases: tuple[type[Exception], ...],
) -> None:
    """Concrete exceptions preserve bases, messages, attributes, and pickling."""
    exc = exc_type(*args)

    assert str(exc) == message
    assert exc.args == (message,)
    for base in bases:
        assert isinstance(exc, base)

    for name, value in attributes.items():
        assert getattr(exc, name) == value

    restored = pickle.loads(pickle.dumps(exc))  # noqa: S301
    assert type(restored) is exc_type
    assert str(restored) == message
    assert restored.args == (message,)
    for name, value in attributes.items():
        assert getattr(restored, name) == value


def test_unexpected_trailing_data_rejects_empty_bytes() -> None:
    """UnexpectedTrailingDataError requires at least one trailing byte."""
    with pytest.raises(ValueError, match="must not be empty"):
        UnexpectedTrailingDataError(b"")


def test_unknown_enum_value_error_from_enum() -> None:
    """from_enum derives the enum name and expected member list."""
    exc = UnknownEnumValueError.from_enum(ServerType, 88)

    assert str(exc) == (
        "Invalid ServerType value 88 (0x58); expected DEDICATED (100), LISTEN (108), or RELAY (112)"
    )
    assert exc.enum == "ServerType"
    assert exc.value == 88
    assert exc.expected == "DEDICATED (100), LISTEN (108), or RELAY (112)"


def test_unknown_enum_value_error_from_enum_member_list_shapes() -> None:
    """from_enum formats single, two-member, and longer expected lists."""

    class SingleMember(IntEnum):
        ONLY = 1

    single = UnknownEnumValueError.from_enum(SingleMember, 2)
    assert single.expected == "ONLY (1)"
    assert str(single) == "Invalid SingleMember value 2 (0x02); expected ONLY (1)"

    pair = UnknownEnumValueError.from_enum(Visibility, 2)
    assert pair.expected == "PUBLIC (0) or PRIVATE (1)"
    assert str(pair) == "Invalid Visibility value 2 (0x02); expected PUBLIC (0) or PRIVATE (1)"


def test_challenge_error_default_and_custom_messages() -> None:
    """ChallengeError provides its default message while accepting a custom one."""
    assert str(ChallengeError()) == "Server responded with too many challenges"
    assert str(ChallengeError("custom")) == "custom"
