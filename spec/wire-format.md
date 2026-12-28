# Wire format and parsing

All multi-byte integers are little-endian unless stated otherwise. Unsigned
integers use their full declared width. Signed integers use two's-complement
encoding. `float32` is IEEE 754 binary32 little-endian.

A *cstring* is a sequence of bytes terminated by `0x00`. The terminator is
consumed. Text strings decode as UTF-8 with `errors="replace"`, so invalid byte
sequences produce `U+FFFD` instead of failing the response. Raw rule keys and
values remain `bytes`. The complete value-object field reference is in
`README.md`.

## Datagram framing

**WIRE-001:** Every server datagram starts with a signed 32-bit header type:

- `-1` (`ff ff ff ff`): simple response
- `-2` (`fe ff ff ff`): multipart response

Any other header type is malformed.

**WIRE-002:** A simple response has no framing fields after the header; all
remaining bytes are the response payload.

**WIRE-003:** A Source multipart response continues after the header with:

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | `uint32` | response identifier |
| `total` | `uint8` | number of parts; MUST be greater than zero |
| `current` | `uint8` | zero-based part index; MUST satisfy `0 <= current < total` |
| `size` | `uint16` | maximum packet size; present in the standard header |
| `decompressed_size` | `uint32` | present only when compressed |
| `checksum` | `uint32` | CRC32 of uncompressed payload; present only when compressed |

Compression is present exactly when bit `0x80000000` of `id` is set. The full
raw `id`, including that bit, is used to match parts of the same response.
Except for the omitted-`size` header explicitly governed by `UNSPEC-002`, the
standard fields are required and malformed metadata—including `total == 0`,
out-of-range `current`, unknown compression layout, or inconsistent metadata
between parts—raises `PayloadError`. All later parts of one response MUST carry
the same `id`, `total`, `size`, and compression presence/size/checksum as the
first part.

**WIRE-004:** A Goldsource multipart response continues after the header with
`id` (`uint32`) and one packet-number byte. The high nibble is the zero-based
`current` index and the low nibble is `total`, so `current = byte >> 4` and
`total = byte & 0x0F`. `total` MUST be greater than zero and `current < total`.
`MultiGoldsourceHeader` exposes the decoded values in `current` and `total`,
not the packed byte.

**WIRE-005:** After the framing header, all remaining datagram bytes are that
part's payload. Simple payloads are parsed directly. Multipart payloads are
buffered and assembled according to `sans-io.md` before their payload is
parsed.

## Response payloads

**WIRE-006:** The first byte of an assembled response payload selects its
format:

| Byte | Payload |
| --- | --- |
| `0x41` | `S2C_CHALLENGE` |
| `0x49` | Source `A2S_INFO` |
| `0x6D` | Goldsource `A2S_INFO` |
| `0x44` | `A2S_PLAYER` |
| `0x45` | `A2S_RULES` |

Any other payload byte raises `PayloadError`.

**WIRE-007 — Challenge (`0x41`):** The payload is followed by a signed 32-bit
`challenge` integer and nothing else.

**WIRE-008 — Source INFO (`0x49`):**

1. `protocol`: `uint8`
2. `name`, `map`, `folder`, `game`: four cstrings
3. `id`: `uint16`
4. `players`, `max_players`, `bots`: three `uint8` values
5. `type`: one byte, one of `d` (dedicated), `l` (listen), `p` (relay)
6. `environment`: one byte, one of `l` (Linux), `w` (Windows), `m` or `o`
   (macOS variants)
7. `visibility`: `uint8`, `0` (public) or `1` (private)
8. `vac`: `uint8`, `0` (insecure) or `1` (secure)
9. `version`: cstring
10. Optional extra-data field: if no bytes remain, `extra` is `None`; otherwise
    one EDF flag byte is read and followed by the fields selected below.

The EDF bit layout is:

| Bit | Field |
| --- | --- |
| `0x80` | `port`: `uint16` |
| `0x10` | `steam_id`: `uint64` |
| `0x40` | `spectator_port`: `uint16`, then `spectator_name`: cstring |
| `0x20` | `keywords`: cstring |
| `0x01` | `game_id`: `uint64` |

Fields appear in the order listed in the table. Bits outside `0xF1` are
malformed. A present `0x00` flag produces an `ExtraInfo` whose optional fields
are all `None`; it does not produce `extra=None`. Unknown enum values raise
`PayloadError`.

**WIRE-009 — Goldsource INFO (`0x6D`):**

1. `address`, `name`, `map`, `folder`, `game`: five cstrings
2. `players`, `max_players`, `protocol`: three `uint8` values
3. `type`: one ASCII lowercase byte, one of `d`, `l`, `p`
4. `environment`: one ASCII lowercase byte, one of `l`, `w`, `m`, `o`
5. `visibility`: `uint8`, `0` or `1`
6. `mod`: one `uint8` that MUST be `0` or `1`; `1` is followed by the mod
   record below
7. `vac`: `uint8`, `0` or `1`
8. `bots`: `uint8`

The mod record is:

1. `link`: cstring
2. `download_link`: cstring
3. one null byte (`0x00`)
4. `version`: `uint32`
5. `size`: `uint32`
6. `type`: `uint8`, `0` (single- and multiplayer) or `1` (multiplayer only)
7. `dll`: `uint8`, `0` (native) or `1` (extension)

Uppercase letters are not accepted in `type` or `environment`. Any unknown
letter, mod presence byte, mod enum, or visibility/VAC value raises
`PayloadError`.

**WIRE-010 — Players (`0x44`):** A `uint8` count is followed by that many
records. Each record contains:

1. `index`: `uint8`
2. `name`: cstring
3. `score`: `int32`
4. `duration`: `float32` seconds

Zero records is valid. Repeated `index` values are preserved independently; no
uniqueness or ordering rule is imposed. The Ship per-player extra data is
`UNSPEC` (see `unspecified.md`).

**WIRE-011 — Rules (`0x45`):** A `uint16` count is followed by that many
name/value pairs. Each name and each value is a cstring returned as raw
`bytes`; empty strings are valid. Zero pairs is valid. If a name repeats, the
last value wins. Rules are not decoded as UTF-8 unless
`ClientEventRules.decode()` is called.

**WIRE-012:** Except for data explicitly marked `UNSPEC` (including
`UNSPEC-001` and `UNSPEC-002`), every payload parser MUST consume exactly the
bytes belonging to the defined format. Truncation, invalid values, and
unexpected trailing bytes are malformed. Through protocol/client interfaces
these raise `PayloadError`; direct public parser methods are covered by
WIRE-022.

## Packet value objects and serialization

**WIRE-013:** `HeaderType` is an `IntEnum` with `SIMPLE = -1` and `MULTI = -2`.
Header and compression dataclasses have these attributes:

| Class | Attributes |
| --- | --- |
| `Header` | no fields |
| `SimpleHeader` | no fields |
| `Compression` | `size: int` (decompressed size), `checksum: int` (CRC32) |
| `MultiHeader` | `id: int`, `current: int`, `total: int`, `size: int`, `compressed: Compression \| None` |
| `MultiGoldsourceHeader` | `id: int`, `current: int`, `total: int` |

`MultiHeader.id` and `MultiPartResponse.id` retain the full raw ID including
the compression bit. An uncompressed `MultiHeader` has `compressed=None`.

**WIRE-014:** A `ClientPacket` has `header` (`bytes`), `payload` (`bytes`), and
`challenge` (`int`). Its byte representation is:

```text
header || payload || challenge.to_bytes(4, "little", signed=True)
```

A challenge outside `-2**31..2**31-1` raises `OverflowError`. Parsed challenges
are signed 32-bit integers.

**WIRE-015:** The concrete client packets have fixed non-init `header` and
`payload` fields and accept only `challenge`, defaulting to `-1`:

| Class | Header | Payload |
| --- | --- | --- |
| `ClientPacketInfo` | `ff ff ff ff 54` | `Source Engine Query\0` |
| `ClientPacketPlayers` | `ff ff ff ff 55` | empty |
| `ClientPacketRules` | `ff ff ff ff 56` | empty |

## Reader contract

**WIRE-016:** `Readable` is a runtime-checkable protocol for objects providing
`read(n: int = -1, /) -> bytes`. A conforming `Readable.read(n)` returns up to
`n` requested bytes (or all remaining bytes for negative `n`) and returns
`b""` only at EOF; it may return short chunks before EOF. `Reader(data)` accepts
`bytes`, `bytearray`, `memoryview`, or a `Readable`. Other non-`Readable`
objects raise `TypeError`. `Reader` reads from the supplied stream
sequentially and owns its current position, not the stream's lifetime.

**WIRE-017:** `Reader.read(n=-1)` returns all remaining bytes when `n < 0`.
For `n >= 0`, it loops reading until it has exactly `n` bytes or the underlying
stream returns `b""`. If `b""` arrives before `n` bytes are collected, it raises
`EOFError`; all bytes collected before EOF have been consumed. Short chunks
returned by a `Readable` before EOF are not by themselves an error.

**WIRE-018:** Fixed-width readers use these formats:

- `read_byte()`: unsigned 8-bit
- `read_short()` / `read_ushort()`: signed / unsigned 16-bit
- `read_long()` / `read_ulong()`: signed / unsigned 32-bit
- `read_uint64()`: unsigned 64-bit
- `read_float()`: IEEE 754 binary32
- `read_char()`: exactly one byte decoded as strict ASCII

All raise `EOFError` when truncated. `read_char()` raises
`UnicodeDecodeError` for a non-ASCII byte.

**WIRE-019:** `read_null()` reads one byte, returns `0`, and raises `ValueError`
if the byte is nonzero. `read_null_string()` reads until and consumes a zero
byte, returning the bytes before it. `read_null_utf8()` decodes that result as
UTF-8 with replacement. An absent terminator raises `EOFError`.

**WIRE-020:** `read_until(sep)` accepts an integer in `0..255` inclusive,
raising `TypeError` for non-integer arguments and `ValueError` for integer
arguments outside that range. It consumes bytes through the first occurrence of
`sep`, returns the bytes before it, and raises `EOFError` if `sep` is absent.

**WIRE-021:** `read_varchar1`, `read_varchar2`, `read_varchar4`, and
`read_varchar8` read an unsigned length of 1, 2, 4, or 8 bytes respectively,
then read exactly that many bytes. Truncation of either the length or body
raises `EOFError` with the same stream-consumption rules as WIRE-017.

**WIRE-022:** The public parsing seams are the top-level payload parsers
`ClientEventChallenge.from_reader(reader)`,
`ClientEventInfo.from_reader(reader)`,
`ClientEventGoldsourceInfo.from_reader(reader)`,
`ClientEventPlayers.from_reader(reader)`,
`ClientEventRules.from_reader(reader)` (each starting after the WIRE-006
selector byte), and `Arma3Rules.from_rules(...)`. These consume the complete
payload (or assembled rules) and reject unexpected trailing data. Nested helper
parsers `ExtraInfo.from_reader(reader, flag)`,
`GoldsourceMod.from_reader(reader)`, and `Arma3Mod.from_reader(reader)` consume
exactly their own record and leave enclosing fields for the caller; they do not
check for trailing data. `ClientEvent` has no `from_reader()`, and
`Arma3Difficulty` uses `from_int()`. Direct calls raise `EOFError` for
truncation and `ValueError` for malformed data; protocol/client parsing
translates those failures to `PayloadError`.
