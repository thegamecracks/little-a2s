"""Byte builders and payload samples for sans-I/O protocol conformance tests."""

from __future__ import annotations

import struct

SIMPLE_HEADER = b"\xff\xff\xff\xff"
MULTI_HEADER = b"\xfe\xff\xff\xff"


def simple_datagram(payload: bytes) -> bytes:
    """Return a simple-framed datagram carrying the given payload."""
    return SIMPLE_HEADER + payload


def _source_header(
    *,
    response_id: int,
    total: int,
    current: int,
    size: int,
    compressed: tuple[int, int] | None,
) -> bytes:
    """Return a Source multipart framing header."""
    header = (
        MULTI_HEADER
        + response_id.to_bytes(4, "little")
        + total.to_bytes(1, "little")
        + current.to_bytes(1, "little")
        + size.to_bytes(2, "little")
    )
    if compressed is not None:
        compressed_size, checksum = compressed
        header += compressed_size.to_bytes(4, "little")
        header += checksum.to_bytes(4, "little")

    return header


def source_multi_datagram(
    *,
    response_id: int,
    total: int,
    current: int,
    payload: bytes,
    size: int = 1248,
) -> bytes:
    """Return an uncompressed Source multipart-framed datagram."""
    return (
        _source_header(
            response_id=response_id,
            total=total,
            current=current,
            size=size,
            compressed=None,
        )
        + payload
    )


def source_compressed_multi_datagram(
    *,
    response_id: int,
    total: int,
    current: int,
    payload: bytes,
    compression: tuple[int, int],
) -> bytes:
    """Return a compressed Source multipart-framed datagram."""
    return (
        _source_header(
            response_id=response_id,
            total=total,
            current=current,
            size=1248,
            compressed=compression,
        )
        + payload
    )


def goldsource_multi_datagram(
    *,
    response_id: int,
    total: int,
    current: int,
    payload: bytes,
) -> bytes:
    """Return a Goldsource multipart-framed datagram."""
    number = (current << 4) | total
    return MULTI_HEADER + response_id.to_bytes(4, "little") + number.to_bytes(1, "little") + payload


def challenge_payload(challenge: int) -> bytes:
    """Return a challenge payload with the given signed 32-bit value."""
    return b"\x41" + struct.pack("<i", challenge)


def source_info_payload() -> bytes:
    """Return a valid Source INFO payload without extra data."""
    return (
        b"\x49\x11Test Server\x00test_map\x00test_folder\x00Test Game\x00"
        + (1234).to_bytes(2, "little")
        + b"\x03\x10\x01dl\x00\x011.0.0\x00"
    )


def goldsource_info_payload() -> bytes:
    """Return a valid Goldsource INFO payload without a mod record."""
    return (
        b"\x6d127.0.0.1:27015\x00GS Server\x00gs_map\x00gs_folder\x00GS Game\x00"
        + bytes([2, 16, 48])
        + b"dl\x00\x00\x01\x02"
    )


def players_payload() -> bytes:
    """Return a valid players payload with two records."""
    return (
        b"\x44\x02\x00Alice\x00"
        + struct.pack("<i", 10)
        + struct.pack("<f", 12.5)
        + b"\x01Bob\x00"
        + struct.pack("<i", -3)
        + struct.pack("<f", 0.5)
    )


def rules_payload() -> bytes:
    """Return a valid rules payload with two entries."""
    return b"\x45\x02\x00hostname\x00Example\x00empty\x00\x00"
