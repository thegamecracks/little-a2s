# Unspecified behavior

This register lists behavior that has not been decided. Tests MUST NOT assert
any outcome for these cases—neither acceptance nor rejection. If a test needs
one of these cases, bring it to the spec owner for a decision and update this
list before writing the test.

## UNSPEC-001 — The Ship per-player extra data

Some The Ship A2S_PLAYER responses include additional bytes after each player
record. The public `Player` value has no fields for that data, and the library
does not yet define whether to ignore, reject, or model it. Payloads containing
The Ship per-player extra data are unspecified. Ordinary player payloads with
zero records or exact WIRE-010 records remain fully specified.

## UNSPEC-002 — Source multipart headers omitting `size`

Some third-party servers reportedly omit the `uint16 size` field from Source
multipart headers. Because the remaining bytes are not self-describing, the
standard WIRE-003 header requires `size`, but omitted-size headers are outside
the testable contract and are an explicit exception to WIRE-003/WIRE-012.
Heuristic parsing is not defined. Tests MUST NOT construct or assert acceptance
or rejection of omitted-size Source multipart headers until a decision is made.
All standard-header validation in WIRE-003/WIRE-012 remains normative.

## UNSPEC-003 — Reserved bits in the Arma 3 mod length byte

The Arma 3 mod length byte uses the low nibble for the Steam ID length and bit
`0x10` for the DLC flag. The meaning and validation of bits `0x20`, `0x40`, and
`0x80` are unspecified only when the low nibble is otherwise valid (`1..8`).
Low-nibble validation in ARMA-009 always applies, even if reserved bits are set.
When the low nibble is valid, tests MUST NOT assert acceptance or rejection of
nonzero reserved bits.
