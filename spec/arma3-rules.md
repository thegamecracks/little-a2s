# Arma 3 rules

Arma 3 and related Real Virtuality games encode structured server details, mods,
and signatures in binary chunks carried inside A2S_RULES names and values.
`Arma3Rules.from_rules()` parses either a `ClientEventRules` or a
`Mapping[bytes, bytes]` of rule names to values.

**ARMA-001:** `from_rules()` uses the mapping's key/value bytes without any
UTF-8 decoding of rules. Passing a `ClientEventRules` uses its `.rules` mapping.
It is a top-level parser seam: after parsing all fields it rejects trailing
bytes. Truncated data raises `EOFError`; malformed data (including trailing
bytes) raises `ValueError`. No `AssertionError` is part of the public error
contract.

## Chunk assembly

**ARMA-002:** Rule entries whose key is not exactly two bytes are ignored during
Arma chunk assembly, because ordinary A2S rules coexist with the binary chunks.
A two-byte key has the form `(current, final)`, where both bytes are unsigned
integers.

**ARMA-003:** Chunks are one-based. Collect all entries whose key has length two
as `(current, final)` pairs, independent of mapping insertion order. Let `N` be
the common `final` byte. Assembly requires the set of collected `current` values
to be exactly `{1, 2, ..., N}` with no duplicates and `N >= 1`, then
concatenates values in ascending `current` order.

**ARMA-004:** Assembly rejects with `ValueError` when there are no two-byte
chunk entries (for example a mapping containing only ordinary rules), the
`final` bytes disagree, `N < 1`, any index in `1..N` is missing, any index
outside `1..N` is present, or any chunk index is yielded more than once. The
ordering of internal validation checks is not contractual; all such malformed
mappings raise `ValueError`.

**ARMA-005:** After concatenation, escape sequences are translated in a single
left-to-right pass:

- `0x01 0x01` -> `0x01`
- `0x01 0x02` -> `0x00`
- `0x01 0x03` -> `0xFF`

Other bytes pass through unchanged. A `0x01` followed by any other byte or at
end of data is malformed and raises `ValueError`. Overlapping replacements must
not be used; each input byte is consumed at most once.

## Parsed Arma payload

**ARMA-006:** The Arma payload begins with `version` (`uint8`) and `overflow`
(`uint8`). Unsupported versions raise `ValueError`. Only versions `2` and `3`
are defined.

**ARMA-007:** For version `2`, `dlc` is read as `uint16` and `difficulty` is
forced to `Arma3Difficulty.from_int(0)`. For version `3`, `dlc` is read as
`uint16` followed by `difficulty` as `uint16` and converted with
`Arma3Difficulty.from_int()`. Unknown bits in `dlc` and `overflow` are
preserved.

**ARMA-008:** `dlc_hashes` contains `dlc.bit_count()` `uint32` values, including
bits not named by `Arma3DLC` members.

**ARMA-009:** A `uint8` mod count is followed by that many mod records. Zero is
valid. Each mod record is:

1. `hash`: `uint32`
2. a length byte whose bit `0x10` (value 16) is the `dlc` flag and whose low
   nibble is the length of the variable-length Steam ID; reserved upper bits are
   `UNSPEC`
3. `steam_id`: unsigned little-endian integer of exactly that nibble length
4. `name`: a `read_varchar1()` byte string decoded as UTF-8 with replacement

The Steam ID low-nibble length MUST be in `1..8` and raises `ValueError`
otherwise, regardless of any reserved bits in the same byte. Truncation raises
`EOFError`. When the low nibble is otherwise valid, behavior for nonzero
reserved bits is `UNSPEC-003`.

**ARMA-010:** A `uint8` signature count follows the mods; zero is valid. Each
signature is a `read_varchar1()` byte string decoded as UTF-8 with replacement.
After all signatures, any remaining bytes are malformed and raise `ValueError`,
except for the optional version `2` DayZ description defined in ARMA-014.

**ARMA-011:** `Arma3DLC` is an `IntFlag` with these defined bits: `KART=0x1`,
`MARKSMEN=0x2`, `HELI=0x4`, `CURATOR=0x8`, `EXPANSION=0x10`, `JETS=0x20`,
`ORANGE=0x40`, `ARGO=0x80`, `TACOPS=0x100`, `TANKS=0x200`, `CONTACT=0x400`,
`ENOCH=0x800`, `ART_OF_WAR=0x1000`. Unknown bits up to the 16-bit field width
remain present in the flag value.

**ARMA-012:** `Arma3Difficulty.from_int(n)` accepts `0 <= n <= 0xFFFF` and
raises `ValueError` outside that range. It decodes:

| Field | Bits |
| --- | --- |
| `difficulty` | bits 0..2 |
| `skill` | bits 3..5 |
| `advanced_flight_model` | bit 6 |
| `third_person_view` | bit 7 |
| `weapon_crosshair` | bit 8 |

Higher bits within the 16-bit input are ignored.

**ARMA-013:** `Arma3Rules`, `Arma3Mod`, and `Arma3Difficulty` expose the fields
listed in the README field reference. `Arma3Rules.dlc_hashes`, `.mods`, and
`.signatures` are annotated as `Sequence`; `Arma3Rules` is a collection-bearing
value object governed by API-004, while `Arma3Mod` and `Arma3Difficulty` follow
the frozen value-object rules in API-002/API-003.

**ARMA-014:** For version `2` payloads, an optional DayZ server description may
follow the signatures. If no bytes remain, `Arma3Rules.description` is `None`.
Otherwise it is read as a single `read_varchar1()` byte string, decoded as UTF-8
with `errors="replace"`, and exposed as `description`; it must consume all
remaining bytes. A short description body raises `EOFError`; bytes left after
the description raise `ValueError`. Version `3` payloads always have
`description = None` and reject trailing bytes per ARMA-010.
