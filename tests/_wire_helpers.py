"""Builders and stream stubs shared by wire-format conformance tests."""

from __future__ import annotations

import struct
from collections import deque
from collections.abc import Iterable

SIMPLE_HEADER = b"\xff\xff\xff\xff"
MULTI_HEADER = b"\xfe\xff\xff\xff"


class ChunkedReadable:
    """A Readable that yields one short chunk per read call until exhausted."""

    def __init__(self, chunks: Iterable[bytes]) -> None:
        self._chunks = deque(chunks)

    def read(self, n: int = -1, /) -> bytes:
        """Read up to n bytes, or all remaining bytes for negative n."""
        if n < 0:
            data = b"".join(self._chunks)
            self._chunks.clear()
            return data

        if not self._chunks:
            return b""

        chunk = self._chunks.popleft()
        if len(chunk) > n:
            self._chunks.appendleft(chunk[n:])
            return chunk[:n]
        return chunk


def cstring(value: bytes) -> bytes:
    """Encode a cstring."""
    return value + b"\x00"


def challenge_payload(challenge: int) -> bytes:
    """Encode a challenge payload without its selector byte."""
    return struct.pack("<i", challenge)


def challenge_datagram(challenge: int) -> bytes:
    """Encode a simple challenge datagram."""
    return SIMPLE_HEADER + b"\x41" + challenge_payload(challenge)


def source_info_payload(  # noqa: PLR0913
    *,
    protocol: int = 17,
    name: bytes = b"Test Server",
    map_name: bytes = b"de_dust2",
    folder: bytes = b"cstrike",
    game: bytes = b"Counter-Strike",
    app_id: int = 240,
    players: int = 2,
    max_players: int = 16,
    bots: int = 1,
    server_type: bytes = b"d",
    environment: bytes = b"l",
    visibility: int = 0,
    vac: int = 0,
    version: bytes = b"1.0.0.0",
    extra: bytes = b"",
) -> bytes:
    """Encode a Source INFO payload without its selector byte."""
    return b"".join(
        (
            bytes([protocol]),
            cstring(name),
            cstring(map_name),
            cstring(folder),
            cstring(game),
            struct.pack("<H", app_id),
            bytes([players, max_players, bots]),
            server_type,
            environment,
            bytes([visibility, vac]),
            cstring(version),
            extra,
        ),
    )


def edf(  # noqa: PLR0913
    *,
    port: int | None = None,
    steam_id: int | None = None,
    spectator_port: int | None = None,
    spectator_name: bytes | None = None,
    keywords: bytes | None = None,
    game_id: int | None = None,
) -> bytes:
    """Encode an EDF flag byte and its selected fields in wire order."""
    flag = 0
    data = bytearray()
    if port is not None:
        flag |= 0x80
        data.extend(struct.pack("<H", port))
    if steam_id is not None:
        flag |= 0x10
        data.extend(struct.pack("<Q", steam_id))
    if spectator_port is not None:
        flag |= 0x40
        data.extend(struct.pack("<H", spectator_port))
        data.extend(cstring(spectator_name or b""))
    elif spectator_name is not None:
        flag |= 0x40
        data.extend(struct.pack("<H", 0))
        data.extend(cstring(spectator_name))
    if keywords is not None:
        flag |= 0x20
        data.extend(cstring(keywords))
    if game_id is not None:
        flag |= 0x01
        data.extend(struct.pack("<Q", game_id))
    return bytes([flag, *data])


def goldsource_mod_payload(  # noqa: PLR0913
    *,
    link: bytes = b"http://mod.example",
    download_link: bytes = b"http://download.example",
    version: int = 7,
    size: int = 184000000,
    mod_type: int = 0,
    dll: int = 0,
    separator: bytes = b"\x00",
) -> bytes:
    """Encode a Goldsource mod record."""
    return b"".join(
        (
            cstring(link),
            cstring(download_link),
            separator,
            struct.pack("<II", version, size),
            bytes([mod_type, dll]),
        ),
    )


def goldsource_info_payload(  # noqa: PLR0913
    *,
    address: bytes = b"1.2.3.4:27015",
    name: bytes = b"Goldsource Server",
    map_name: bytes = b"de_dust",
    folder: bytes = b"cstrike",
    game: bytes = b"Counter-Strike",
    players: int = 3,
    max_players: int = 16,
    protocol: int = 47,
    server_type: bytes = b"d",
    environment: bytes = b"l",
    visibility: int = 0,
    mod_presence: int = 0,
    mod: bytes | None = None,
    vac: int = 0,
    bots: int = 0,
) -> bytes:
    """Encode a Goldsource INFO payload without its selector byte."""
    parts = [
        cstring(address),
        cstring(name),
        cstring(map_name),
        cstring(folder),
        cstring(game),
        bytes([players, max_players, protocol]),
        server_type,
        environment,
        bytes([visibility, mod_presence]),
    ]
    if mod_presence == 1:
        parts.append(goldsource_mod_payload() if mod is None else mod)
    parts.append(bytes([vac, bots]))
    return b"".join(parts)


def players_payload(
    records: list[tuple[int, bytes, int, float]],
    *,
    count: int | None = None,
) -> bytes:
    """Encode a players payload without its selector byte."""
    parts = [bytes([len(records) if count is None else count])]
    for index, name, score, duration in records:
        parts.append(bytes([index]))
        parts.append(cstring(name))
        parts.append(struct.pack("<i", score))
        parts.append(struct.pack("<f", duration))
    return b"".join(parts)


def rules_payload(pairs: list[tuple[bytes, bytes]]) -> bytes:
    """Encode a rules payload without its selector byte."""
    parts = [struct.pack("<H", len(pairs))]
    for name, value in pairs:
        parts.append(cstring(name))
        parts.append(cstring(value))
    return b"".join(parts)


def source_multi_header(  # noqa: PLR0913
    *,
    response_id: int,
    total: int,
    current: int,
    size: int = 1248,
    decompressed_size: int | None = None,
    checksum: int | None = None,
) -> bytes:
    """Encode a Source multipart header including its type header."""
    parts = [
        MULTI_HEADER,
        struct.pack("<IBBH", response_id, total, current, size),
    ]
    if decompressed_size is not None or checksum is not None:
        parts.append(struct.pack("<II", decompressed_size or 0, checksum or 0))
    return b"".join(parts)


def goldsource_multi_header(*, response_id: int, total: int, current: int) -> bytes:
    """Encode a Goldsource multipart header including its type header."""
    packed = ((current & 0x0F) << 4) | (total & 0x0F)
    return MULTI_HEADER + struct.pack("<IB", response_id, packed)


def arma3_mod_payload(
    *,
    mod_hash: int = 0xDEADBEEF,
    dlc: bool = False,
    steam_id: int = 0x01020304,
    name: bytes = b"Test Mod",
) -> bytes:
    """Encode one Arma 3 mod record using a four-byte Steam ID."""
    steam_id_bytes = steam_id.to_bytes(4, "little")
    length_byte = (0x10 if dlc else 0) | len(steam_id_bytes)
    return b"".join(
        (
            struct.pack("<I", mod_hash),
            bytes([length_byte]),
            steam_id_bytes,
            bytes([len(name)]),
            name,
        ),
    )


def arma3_rules_mapping(payload: bytes) -> dict[bytes, bytes]:
    """Wrap an Arma payload in a single valid one-based chunk."""
    return {b"\x01\x01": payload}


MINIMAL_ARMA3_PAYLOAD = b"\x03\x00\x00\x00\x00\x00\x00\x00"
