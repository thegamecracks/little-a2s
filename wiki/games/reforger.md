# Arma Reforger (reforger) malformed responses

## Summary

All three `reforger` clusters (19 cases) are deviations from Valve's
little-endian Source A2S wire format that recur across Arma Reforger servers.
The server either returns a simple `A2S_PLAYER` response with 20-byte per-player
records instead of 16-byte records, or prefixes an oversized response with a
big-endian split-style header whose total/current fields are zero bytes.
little-a2s rejects the first pattern as trailing data (resolved with strict
rejection) and the second as an invalid little-endian header value. A 2026-12-29
live re-query reproduced the 20-byte player records with 17 players and a
346-byte response, `6 + 17 * 20`.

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

**Status:** Unresolved.

- Representative: server `31450723`,
  `#1 EXD.gg » 1PP | New Player Friendly | EU | Vanilla | Discord.exd.gg`;
  `uv run python -m utils.battlemetrics_a2s export-fixture reforger/players/002`
  or `show 31450723 --game reforger --request players`.
- Observed failure: `MalformedPayloadError`:
  `-16777217 is not a valid HeaderType`. Every case receives a single 1264-byte
  datagram beginning `ff ff ff fe 00 00 00 64 00 00 00 00 ff ff ff ff 44 ...`.
  Read little-endian by little-a2s, the first four bytes are `0xFEFFFFFF`
  (`-16777217`), not `HeaderType.SIMPLE` (`-1`) or `MULTI` (`-2`). Read as
  big-endian, the prefix is a split-style header with header value `-2`
  (`0xFFFFFFFE`), id `100` (`0x64`), and zero total/current bytes. After the
  12-byte prefix is another `ff ff ff ff` then `44` (`A2S_PLAYER`) and count
  bytes (`0x7e`, `0x7f`, `0x7c`, `0x51`, `0x53`, `0x80` across cases), followed
  by Reforger's 20-byte player records. The datagram is 1264 bytes and ends
  mid-record, so the rest of the split response was not captured after
  little-a2s rejected the first datagram.
- Taxonomy: `game-specific` / subclass: `big-endian-split-header` / confidence:
  `high`
- Evidence: The bytes directly show `ff ff ff fe`, the big-endian encoding of
  `-2`, followed by an id and zero total/current fields, then the nested
  `ffffffff 44` payload. The maintainer's capture in
  [little-a2s issue #1](https://github.com/thegamecracks/little-a2s/issues/1)
  has the same prefix for Arma Reforger
  (`ff ff ff fe 00 00 00 64 00 00 00 00 ff ff ff ff 44 ...`) and states: "the
  types used by Arma Reforger appear to be big-endian which contradicts the
  Valve documentation" and "the total and current are set to null bytes". An
  independent open-source Reforger poller in
  [gruppe-adler/arsa-backend `server_query.rs`](https://github.com/gruppe-adler/arsa-backend/blob/main/src/server_query.rs)
  handles Reforger's nonstandard framing: it notes "Arma Reforger answers the
  request right away" without a challenge, consumes a split header of at least
  12 bytes (`p[12..]`), and strips a leading `ffffffff` after joining. Valve's
  [Server queries](https://developer.valvesoftware.com/wiki/Server_queries)
  documents all types as little-endian and the split header as `0xFFFFFFFE`
  little-endian.
- Fixer guidance: Add Reforger-aware recognition of the byte-reversed split
  header (`ff ff ff fe` followed by big-endian id and null total/current), or
  explicitly classify it as an unsupported game-specific framing variant. Do not
  simply accept `-16777217` as a generic header. If implementing tolerance,
  unwrap the 12-byte outer prefix, tolerate the nested `ffffffff` simple header
  after joining, and then apply Reforger player-record handling for the 20-byte
  records. Because the artifact contains only the first 1264-byte datagram and
  it ends mid-record, construct a complete multi-datagram fixture or test the
  envelope unwrapping separately; keep strict validation of the unwrapped
  payload. This is not an ordinary malformed random header.
- Member cases: 9 player cases on servers `31450723`, `31451981`, `33259838`,
  `35744919`, `36772815`, `38790684`, `38906027`, `39010383`, and `40392803`.
  All share the same big-endian prefix and `header=fffffffe` signature; counts
  and payload truncation offsets vary. The same 9 servers also make up
  `reforger/rules/001`.

### reforger/rules/001 (9 cases)

**Status:** Unresolved.

- Representative: server `31450723`,
  `#1 EXD.gg » 1PP | New Player Friendly | EU | Vanilla | Discord.exd.gg`;
  `uv run python -m utils.battlemetrics_a2s export-fixture reforger/rules/001`
  or `show 31450723 --game reforger --request rules`.
- Observed failure: `MalformedPayloadError`:
  `-16777217 is not a valid HeaderType`. The response begins with the same
  big-endian split-style prefix as `reforger/players/002`, except the id is
  `0x66` (`102`) and the next word is `0x00000001`:
  `ff ff ff fe 00 00 00 66 00 00 00 01 ff ff ff ff 72 00 ...`. After the 12-byte
  prefix and nested `ffffffff`, the next byte is `0x72`, not the `A2S_RULES`
  selector `0x45`. The remaining body consists of the same 20-byte
  player-record-like entries as the players clusters (indices continuing from
  `0x3f` in the 1264-byte cases), not name/value rule strings.
- Taxonomy: `game-specific` / subclass: `big-endian-split-header` / confidence:
  `high`
- Evidence: The failure and wire signature are the Reforger big-endian
  split-style prefix documented under `reforger/players/002`; direct bytes show
  `ff ff ff fe` instead of the little-endian `fe ff ff ff` expected by Valve's
  split header. The same sources apply:
  [little-a2s issue #1](https://github.com/thegamecracks/little-a2s/issues/1)
  describes Arma Reforger's big-endian split header with null total/current, and
  [arsa-backend `server_query.rs`](https://github.com/gruppe-adler/arsa-backend/blob/main/src/server_query.rs)
  strips the 12-byte split envelope and nested `ffffffff`. Secondary anomaly:
  once unwrapped, this payload is also not a valid `A2S_RULES` response (`0x72`
  selector and player-record-shaped body); no external source documents a
  Reforger rules format matching those bytes, so that inner body is malformed
  even though the outer framing defect is game-specific.
- Fixer guidance: Handle the outer Reforger big-endian split header consistently
  with `reforger/players/002`, but keep the inner rules payload strictly
  rejected: after unwrapping, require selector `0x45`, valid rule count, valid
  key/value cstrings, and EOF. Do not add a `0x72` rules parser or accept
  player-shaped records as rules. Add a protocol/parser fixture that proves the
  outer framing error path separately from strict rejection of the invalid rules
  body; if only the envelope is fixed, this cluster should still reject with an
  unknown-payload-header or rules-format error.
- Member cases: 9 rules cases on the same 9 servers as `reforger/players/002`
  (`31450723`, `31451981`, `33259838`, `35744919`, `36772815`, `38790684`,
  `38906027`, `39010383`, `40392803`). Datagram lengths vary (390, 430, 1250,
  1264); the prefix and `0x72` body signature are the same across all cases.

## Dispositions

```json
{"clusters": {"reforger/players/001": {"taxonomy": "game-specific", "subclass": "player-record-extra-field", "confidence": "medium", "notes": "A2S_PLAYER simple response uses 20-byte records (index, cstring, then 12 bytes) instead of Valve's 16-byte records; 6 + 9*20 = 186 explains the trailing-data error. Same 20-byte layout appears in little-a2s issue #1 and reproduced live on 2026-12-29 with 17 records/346 bytes. Extra field is undocumented and node-gamedig reports Reforger player lists are unusable; keep strict rejection, pinned by parser/protocol tests linking issue #1 as pending support."}, "reforger/players/002": {"taxonomy": "game-specific", "subclass": "big-endian-split-header", "confidence": "high", "notes": "Response starts with ff ff ff fe (big-endian -2), big-endian id, and zero total/current bytes before nested ffffffff 44 player payload; little-a2s reads -16777217 as little-endian HeaderType. Documented by little-a2s issue #1 and handled by arsa-backend's Reforger poller. Recognize/unwrap Reforger framing or reject explicitly; fixture only has first truncated datagram."}, "reforger/rules/001": {"taxonomy": "game-specific", "subclass": "big-endian-split-header", "confidence": "high", "notes": "Same Reforger big-endian split prefix (id 0x66, next word 1) causes -16777217 header error. Secondary malformed payload: after unwrapping, selector is 0x72 instead of 0x45 and body is player-record-shaped, not valid A2S_RULES. Handle outer framing consistently with players/002 but keep unwrapped rules payload strictly rejected; do not accept 0x72 as a rules selector."}}}
```

## Open questions

- The meaning of the extra four bytes per Reforger player record is unknown;
  only the 20-byte stride and fixture bytes (`11 zero bytes + 0x01` after the
  name) are observed. The same pattern appears in issue #1 and reproduced live
  on 2026-12-29, but no protocol document names the field. little-a2s currently
  rejects this layout; hypothetical future events would drop the suffix and
  expose `Player(index=..., name="player", score=0, duration=0)`, but that is
  un-adopted pending documented support in issue #1.
- For the big-endian split header, the `0x00000000` / `0x00000001` field after
  the response id is not explained by the issue or arsa-backend; the artifact
  contains only the first captured datagram per request, so the continuation
  packet layout and true total/current encoding could not be verified offline.
- The `reforger/rules/001` body (`ffffffff 72 ...` with player-like records)
  remains unexplained; a later live re-query of a Reforger server could confirm
  whether A2S_RULES is unsupported, returns a custom format, or whether the
  artifact body is truncated/misattributed.
