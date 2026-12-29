# Arma Reforger (reforger) malformed responses

## Summary

All three `reforger` clusters (19 cases) are deviations from Valve's
little-endian Source A2S wire format that recur across Arma Reforger servers.
The server returns simple `A2S_PLAYER` responses with 20-byte per-player records
instead of 16-byte records, and prefixes oversized responses with a big-endian
split-style header whose fields are not fully explained. little-a2s rejects both
patterns with strict rejection resolved. A 2026-12-29 live re-query reproduced
the 20-byte player records with 17 players and a 346-byte response, and captured
a complete two-part players response. The `reforger/rules/001` artifact capture
turned out to be the queued second players part misattributed to a rules
request; a clean `A2S_RULES` query returned standard `ffffffff 45 00 00`.

| Bucket | Clusters | Cases |
| --- | --- | --- |
| `game-specific` | 3 | 19 |
| `little-a2s-gap` | 0 | 0 |
| `malformed` | 0 | 0 |
| `unknown` | 0 | 0 |

Confidence is high for the big-endian split framing (direct bytes plus the
maintainer's Reforger capture in little-a2s issue #1 and an open-source Reforger
A2S poller), and medium for the 20-byte player record because its extra field is
observed directly but its meaning is not documented.

## Clusters

### reforger/players/001 (1 case)

**Status:** Resolved (strict rejection).

- Representative: server `32661676`,
  `[LATAMSQUAD] VANILLA OFICIAL | Conflict Everon | Discord.gg/latamsquad`;
  `uv run python -m utils.battlemetrics_a2s export-fixture reforger/players/001`
  or `show 32661676 --game reforger --request players`.
- Observed failure: `MalformedPayloadError`:
  `unexpected trailing data: 84 unread bytes`. The datagram is a plain Source
  response `ff ff ff ff 44 09 ...` (`A2S_PLAYER`, count 9). After the six-byte
  header and count, the remaining 180 bytes are nine 20-byte records:
  `index byte`, `"player\0"`, then 12 bytes (in this capture 11 zero bytes and a
  trailing `0x01`). The standard layout is 16 bytes per record (`index`, cstring
  name, 4-byte score, 4-byte duration), so 6 + 9 * 16 = 150 bytes would parse;
  the 20-byte stride leaves 84 bytes unread after the parser's misaligned reads.
- Taxonomy: `game-specific` / subclass: `player-record-extra-field` /
  confidence: `medium`
- Evidence: Direct bytes show the consistent 20-byte record stride and that 6 +
  9 * 20 = 186 accounts for the whole datagram. The same 20-byte record pattern
  appears in Arma Reforger's captured `A2S_PLAYER` response in
  [little-a2s issue #1](https://github.com/thegamecracks/little-a2s/issues/1)
  ("Arma Reforger's A2S_PLAYER response on a 128/128 server running v1.6.0
  appears to be multi-packet"; its log shows records of `index`, `player\0`, and
  the same 12-byte suffix). That capture does not name or explain the extra four
  bytes, and Valve's
  [Server queries](https://developer.valvesoftware.com/wiki/Server_queries) page
  documents only the 16-byte Source player record. Evidence for the layout is
  direct; evidence for the field's semantics is missing. A 2026-12-29 live
  re-query of the same server (`82.40.22.225:17772`) reported `players=17` in
  `A2S_INFO` and returned `ffffffff 44 11` plus 17 identical 20-byte `"player"`
  records for 346 bytes total (`6 + 17 * 20`), confirming the pattern persists.
  node-gamedig issue #679 comment says Reforger does not provide a usable player
  list and BattleMetrics does not either unless RCON is used; PR #680 documents
  that limitation. The current capture and wiki findings were posted to
  [little-a2s issue #1](https://github.com/thegamecracks/little-a2s/issues/1#issuecomment-8202750241)
  as pending Arma Reforger support.
- Fixer guidance: Keep strict rejection of the 20-byte record layout. The extra
  field is undocumented, the placeholder names suggest unusable data, and
  silently discarding 4 unknown bytes per record would invent semantics. Parser-
  and protocol-seam tests pin the trailing `00 00 00 01` suffix rejection, with
  docstrings linking issue #1 as pending Arma Reforger support. If a future
  source documents the field, revisit constrained parsing; do not loosen generic
  trailing data checks.
- Member cases: `reforger/32661676/players` only. This server's `info` and
  `rules` requests succeeded; only `players` used this simple-header record
  variant.

### reforger/players/002 (9 cases)

**Status:** Resolved (strict rejection).

- Representative: server `31450723`,
  `#1 EXD.gg » 1PP | New Player Friendly | EU | Vanilla | Discord.exd.gg`;
  `uv run python -m utils.battlemetrics_a2s export-fixture reforger/players/002`
  or `show 31450723 --game reforger --request players`.
- Observed failure: `MalformedPayloadError`:
  `-16777217 is not a valid HeaderType`. Every artifact case receives only the
  first 1264-byte datagram beginning
  `ff ff ff fe 00 00 00 64 00 00 00 00 ff ff ff ff 44 ...`. Read little-endian,
  the first four bytes are `0xFEFFFFFF` (`-16777217`), not `HeaderType.SIMPLE`
  (`-1`) or `MULTI` (`-2`). Read as big-endian, the prefix is a split-style
  header with value `-2` (`0xFFFFFFFE`), first word `100` (`0x64`), and second
  word `0`; after the 12-byte prefix is nested `ff ff ff ff` then `44`
  (`A2S_PLAYER`), count byte, and 20-byte player records. The artifact captured
  only the first datagram because little-a2s rejected it immediately.
- Live capture: on 2026-12-29, `95.135.0.100:17777` returned two datagrams for
  `A2S_PLAYER`: part 0 had prefix
  `ff ff ff fe 00 00 00 64 00 00 00 00 ff ff ff ff` plus 1248 payload bytes
  starting `44 7b ...`; part 1 had
  `ff ff ff fe 00 00 00 66 00 00 00 01 ff ff ff ff` plus the remaining 1214
  payload bytes starting `72 00 ...`. Each part carries its own nested
  `ff ff ff ff`. Stripping both the 12-byte prefix and nested header per part,
  then concatenating, gives exactly the standard `A2S_PLAYER` payload `44 7b` +
  123 twenty-byte records = 2462 bytes.
- Taxonomy: `game-specific` / subclass: `big-endian-split-header` / confidence:
  `high`
- Evidence: Direct bytes show `ff ff ff fe` (big-endian `-2`) and the split
  envelope; the maintainer's capture in
  [little-a2s issue #1](https://github.com/thegamecracks/little-a2s/issues/1)
  has the same prefix, and
  [gruppe-adler/arsa-backend `server_query.rs`](https://github.com/gruppe-adler/arsa-backend/blob/main/src/server_query.rs)
  strips a 12-byte split envelope and a leading `ffffffff` after joining. The
  2026-12-29 live capture confirmed the two-part assembly. Across parts, the
  second 32-bit word is the part index (`0`, then `1`), while the first word
  changed from `0x64` to `0x66`; the exact meaning of that word and how
  multi-part totals are encoded remain unverified because only two-part
  responses were captured. The expected solution is documented in
  [issue #1's follow-up comment](https://github.com/thegamecracks/little-a2s/issues/1#issuecomment-8203016196).
- Fixer guidance: Keep strict rejection for now. Do not accept `-16777217` as a
  generic header, and do not add partial assembly while part-count encoding and
  the 20-byte record suffix remain undocumented. If implemented later, recognize
  the big-endian split header, determine part count and ordering (capture a
  three-part response from a full 128-player server), strip each part's nested
  `ffffffff` before concatenation, validate the assembled payload, and then
  apply the pending player-record handling. Because the payload still uses
  rejected 20-byte records, framing support alone does not unlock usable player
  parsing.
- Member cases: 9 player cases on servers `31450723`, `31451981`, `33259838`,
  `35744919`, `36772815`, `38790684`, `38906027`, `39010383`, and `40392803`.
  All share the same big-endian prefix and `header=fffffffe` signature; counts
  and payload truncation offsets vary. The same 9 servers also make up
  `reforger/rules/001`.

### reforger/rules/001 (9 cases)

**Status:** Resolved (misattributed continuation).

- Representative: server `31450723`,
  `#1 EXD.gg » 1PP | New Player Friendly | EU | Vanilla | Discord.exd.gg`;
  `uv run python -m utils.battlemetrics_a2s export-fixture reforger/rules/001`
  or `show 31450723 --game reforger --request rules`.
- Observed failure: `MalformedPayloadError`:
  `-16777217 is not a valid HeaderType`. The datagram begins with the same
  big-endian split prefix as `reforger/players/002`, except the first word is
  `0x66` (`102`) and the second word is `0x00000001`:
  `ff ff ff fe 00 00 00 66 00 00 00 01 ff ff ff ff 72 00 ...`. After the 12-byte
  prefix and nested `ffffffff`, the body starts `72 00 ...` and then continues
  with 20-byte player records whose indices continue from `0x3f` in the
  1264-byte cases.
- Wire interpretation: this is not an `A2S_RULES` response and `0x72` is not a
  rules selector. It is the continuation of the preceding split `A2S_PLAYER`
  response: `0x72` is the final `r` of `"player\0"` split across the part
  boundary, followed by the rest of that record. Payload lengths match the
  remaining players bytes: e.g. a count of 81 players needs `2 + 81 * 20 = 1622`
  bytes, the first part carries 1248, and the captured "rules" datagram is 390 =
  12 prefix + 4 nested header + 374 remaining bytes (`1622 - 1248 = 374`).
- Taxonomy: `game-specific` / subclass: `big-endian-split-header` / confidence:
  `high` (the bytes are a genuine Reforger split packet, but the request
  association was misattributed)
- Evidence: The query harness sends players immediately before rules on one
  client. After little-a2s rejected the first players part, the queued second
  part remained buffered and was read as the reply to the rules request. A
  2026-12-29 live capture using a fresh socket for each request confirmed this:
  the players request returned the two split parts above, and a separate
  `A2S_RULES` request returned a standard simple response `ff ff ff ff 45 00 00`
  (selector `0x45`, zero rules). The earlier sources in
  [little-a2s issue #1](https://github.com/thegamecracks/little-a2s/issues/1)
  still describe the big-endian split header; there is no `0x72` rules body.
- Fixer guidance: Do not add a `0x72` rules parser; the standard rules parser
  already handles the clean `0x45` response. Implementing Reforger split framing
  correctly for `reforger/players/002` would also consume all parts of a split
  players response and prevent this queued-continuation misattribution. No
  rules-specific code change is needed.
- Member cases: 9 rules cases on the same 9 servers as `reforger/players/002`
  (`31450723`, `31451981`, `33259838`, `35744919`, `36772815`, `38790684`,
  `38906027`, `39010383`, and `40392803`). Datagram lengths vary (390, 430,
  1250, 1264); all are continuation parts of the corresponding players
  responses.

## Dispositions

```json
{"clusters": {"reforger/players/001": {"taxonomy": "game-specific", "subclass": "player-record-extra-field", "confidence": "medium", "notes": "A2S_PLAYER simple response uses 20-byte records (index, cstring, then 12 bytes) instead of Valve's 16-byte records; 6 + 9*20 = 186 explains the trailing-data error. Same 20-byte layout appears in little-a2s issue #1 and reproduced live on 2026-12-29 with 17 records/346 bytes. Extra field is undocumented and node-gamedig reports Reforger player lists are unusable; keep strict rejection, pinned by parser/protocol tests linking issue #1 as pending support."}, "reforger/players/002": {"taxonomy": "game-specific", "subclass": "big-endian-split-header", "confidence": "high", "notes": "Response starts with ff ff ff fe (big-endian -2), first word 0x64, second word 0 (part index), nested ffffffff, then A2S_PLAYER payload; little-a2s reads -16777217 as little-endian HeaderType. 2026-12-29 live capture returned two parts with first word 0x64/0x66 and second word 0/1; stripping each part's 12-byte prefix and nested ffffffff then concatenating reproduces the standard payload with 123 20-byte records. Keep strict rejection for now; expected solution in issue #1 follow-up comment."}, "reforger/rules/001": {"taxonomy": "game-specific", "subclass": "big-endian-split-header", "confidence": "high", "notes": "Same Reforger big-endian split prefix (first word 0x66, second word 1, nested ffffffff, body starting 72 00...) causes -16777217 header error. Not an A2S_RULES body: it is the queued continuation of the preceding split A2S_PLAYER response read after part 0 was rejected. A clean 2026-12-29 live A2S_RULES query returned standard ff ff ff ff 45 00 00. Resolved as misattributed continuation; do not add a 0x72 rules parser."}}}
```

## Open questions

- The meaning of the extra four bytes per Reforger player record is unknown;
  only the 20-byte stride and fixture bytes (`11 zero bytes + 0x01` after the
  name) are observed. The same pattern appears in issue #1 and reproduced live
  on 2026-12-29, but no protocol document names the field. little-a2s currently
  rejects this layout; hypothetical future events would drop the suffix and
  expose `Player(index=..., name="player", score=0, duration=0)`, but that is
  un-adopted pending documented support in issue #1.
- For Reforger's big-endian split header, the 2026-12-29 live capture showed the
  second 32-bit word as the part index (`0`, then `1`) while the first word
  changed from `0x64` to `0x66`; the exact meaning of the first word and the
  multi-part total encoding remain unverified because only two-part responses
  were captured. A three-part capture from a full 128-player server would settle
  the layout.
