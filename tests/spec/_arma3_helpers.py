"""Independent byte builders for Arma 3 rules conformance tests."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def escape_encode(data: bytes) -> bytes:
    """Encode bytes as an Arma 3 escape stream that translates back to data."""
    encoded = bytearray()
    for byte in data:
        if byte == 0x01:
            encoded.extend(b"\x01\x01")
        elif byte == 0x00:
            encoded.extend(b"\x01\x02")
        elif byte == 0xFF:
            encoded.extend(b"\x01\x03")
        else:
            encoded.append(byte)
    return bytes(encoded)


def chunk_rules(
    data: bytes,
    *,
    chunk_size: int = 125,
    extra: Mapping[bytes, bytes] | None = None,
    reverse: bool = False,
) -> dict[bytes, bytes]:
    """Split escaped chunk data into one-based (current, final) rule entries."""
    if not data:
        chunks = [b""]
    else:
        chunks = [data[index : index + chunk_size] for index in range(0, len(data), chunk_size)]

    total = len(chunks)
    items = [(bytes((current, total)), chunk) for current, chunk in enumerate(chunks, start=1)]
    if reverse:
        items.reverse()

    rules = dict(items)
    if extra is not None:
        rules.update(extra)
    return rules


def rules_for_payload(
    payload: bytes,
    *,
    chunk_size: int = 125,
    extra: Mapping[bytes, bytes] | None = None,
    reverse: bool = False,
) -> dict[bytes, bytes]:
    """Build chunk rules whose assembled and translated data is payload."""
    return chunk_rules(
        escape_encode(payload),
        chunk_size=chunk_size,
        extra=extra,
        reverse=reverse,
    )


def varchar1(data: bytes) -> bytes:
    """Encode a byte string with a one-byte length prefix."""
    return bytes((len(data),)) + data


def mod_record(  # noqa: PLR0913
    *,
    hash_: int,
    dlc: bool,
    steam_id: int,
    steam_id_length: int,
    name: bytes,
    length_byte: int | None = None,
) -> bytes:
    """Build one raw Arma 3 mod record."""
    if length_byte is None:
        length_byte = (0x10 if dlc else 0) | steam_id_length
    return (
        hash_.to_bytes(4, "little")
        + bytes((length_byte,))
        + steam_id.to_bytes(steam_id_length, "little")
        + varchar1(name)
    )


def build_payload(  # noqa: PLR0913
    *,
    version: int = 3,
    overflow: int = 0,
    dlc: int = 0,
    difficulty: int = 0,
    dlc_hashes: Sequence[int] = (),
    mods: Sequence[bytes] = (),
    signature_payloads: Sequence[bytes] = (),
    trailing: bytes = b"",
    include_mod_count: bool = True,
    include_mods: bool = True,
    include_signature_count: bool = True,
    include_signatures: bool = True,
    mod_count: int | None = None,
    signature_count: int | None = None,
) -> bytes:
    """Build an untranslated Arma 3 payload from its logical fields."""
    data = bytearray((version, overflow))
    data.extend(dlc.to_bytes(2, "little"))
    if version != 2:
        data.extend(difficulty.to_bytes(2, "little"))

    for hash_ in dlc_hashes:
        data.extend(hash_.to_bytes(4, "little"))

    if include_mods:
        if include_mod_count:
            data.append(len(mods) if mod_count is None else mod_count)
        for mod in mods:
            data.extend(mod)

    if include_signatures:
        if include_signature_count:
            data.append(
                len(signature_payloads) if signature_count is None else signature_count,
            )
        for signature in signature_payloads:
            data.extend(varchar1(signature))

    data.extend(trailing)
    return bytes(data)
