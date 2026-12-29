# Team Fortress 2 (tf2) malformed responses

## Summary

Both TF2 clusters have the same wire defect: a Source split response whose
reassembled payload still carries a redundant `0xFFFFFFFF` simple-response
header before the real payload selector (`0x44` for players, `0x45` for rules).
little-a2s assembles the split parts and passes the payload straight to event
parsing, so it reads the first `0xFF` as the payload header and raises
`UnknownPayloadHeaderError`.

Counts: 2 clusters, 95 cases total (`tf2/players/001`: 2 cases; `tf2/rules/001`:
93 cases). All are classified `little-a2s-gap` with high confidence, based on
direct wire evidence plus two independent open-source clients that explicitly
strip the duplicate header.

## Clusters

### tf2/players/001 (2 cases)

- Representative: server `33823286`,
  `[US] Bangerz.TF Engineer Fortress || 36 HUMANS MAX`.
  `uv run python -m utils.battlemetrics_a2s export-fixture tf2/players/001` or
  `uv run python -m utils.battlemetrics_a2s show 33823286 --game tf2 --request players`.
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`.
  Two uncompressed Source split packets (`0xFFFFFFFE`), total 2, size 1248. Part
  0 starts with `ff ff ff ff 44 51 00 ...`; part 1 continues mid-player name.
  After concatenation the payload is `ff ff ff ff 44 ...`, not the expected
  `44 ...`.
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: Dropping the first 4 bytes yields a valid `A2S_PLAYER` payload:
  `ClientEventPlayers.from_reader(Reader(body[1:]))` parses with 0 remaining
  bytes. little-a2s's `A2SClientProtocol.receive_datagram` assembles multipart
  parts and calls `_parse_event(assembled)` directly, so `0xFF` is rejected by
  `_parse_event`. External evidence: Valve's Server queries page documents the
  split header
  (`Header long Always equal to -2 (0xFFFFFFFE). Means the packet is split.`)
  and simple response header (`Header long Always equal to -1 (0xFFFFFFFF).`) at
  <https://developer.valvesoftware.com/wiki/Server_queries> (direct fetch was
  bot-protected; quoted text came from the search index). Source clients
  tolerate the duplicate header after reassembly:
  - python-a2s,
    <https://github.com/Yepoleb/python-a2s/blob/master/a2s/a2s_sync.py>:
    `# Sometimes there's an additional header present` followed by
    `if reassembled.startswith(b"\xFF\xFF\xFF\xFF"): reassembled = reassembled[4:]`.
  - node-gamedig,
    <https://github.com/gamedig/node-gamedig/blob/master/protocols/valve.js>:
    after concatenating split parts, `assembledReader.skip(4) // header`.
- Fixer guidance: After successfully assembling a multipart payload, if it
  starts with `b"\xff\xff\xff\xff"` strip exactly those 4 bytes before
  `_parse_event` (or equivalent multipart path). Do not strip from simple
  single-packet responses, and keep strict rejection when the remaining payload
  has an unknown selector, truncation, or trailing bytes. Add parser/protocol
  seam tests using the players fixture: split packets whose reassembled payload
  has the duplicate `0xFFFFFFFF` prefix must emit `ClientEventPlayers`; a simple
  response beginning with `0xFF` must still fail.
- Member cases: 2 cases: server `33823286` and server `5007511`
  (`skial.com | 2FORT+ | US 1`). No outliers; both have the duplicate prefix and
  reassemble to valid players payloads after stripping.

### tf2/rules/001 (93 cases)

- Representative: server `13239468`, `-EotL- Payload Extreme 5.0 | NO ADS`.
  `uv run python -m utils.battlemetrics_a2s export-fixture tf2/rules/001` or
  `uv run python -m utils.battlemetrics_a2s show 13239468 --game tf2 --request rules`.
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`.
  Uncompressed Source split responses with 4-11 parts and packet size 1248. Part
  0 begins with `ff ff ff ff 45 ...`; continuation parts carry raw continuation
  bytes. Concatenation yields `ff ff ff ff 45 ...` where the parser expects
  selector `0x45` first.
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: Dropping the leading 4 bytes yields a valid `A2S_RULES` payload:
  `ClientEventRules.from_reader(Reader(body[1:]))` parses with 0 remaining
  bytes. All 93 cases have the same shape: part 0 starts with `0xFFFFFFFF`, no
  part is compressed, and every reassembled body parses cleanly after stripping
  those 4 bytes. Seven received datagrams in this cluster are simple
  `0xFFFFFFFF 0x41` challenge responses and are unrelated preludes. External
  evidence is the same as `tf2/players/001`: Valve's Server queries page
  documents the split and simple headers, while python-a2s
  (<https://github.com/Yepoleb/python-a2s/blob/master/a2s/a2s_sync.py>) and
  node-gamedig
  (<https://github.com/gamedig/node-gamedig/blob/master/protocols/valve.js>)
  explicitly remove the extra 4-byte header after multipart assembly.
- Fixer guidance: Same protocol-level fix and strictness as `tf2/players/001`.
  Use the rules fixture to cover multi-part assembly (including 6+ parts) with
  the leading `0xFFFFFFFF` duplicate header; keep strict validation of rule
  count, key/value strings, and trailing data after stripping. No game-specific
  TF2 rule parser change is warranted.
- Member cases: 93 cases across 92 distinct server IDs (server `33823286`
  appears in both players and rules clusters). The cases are spread across
  community TF2 servers and include servers `13239468`, `13479439`, `13904658`,
  and 89 others. No outliers: every member matches the signature
  `multi-major(prefix=ffffffff,selector=45,parts=multi)` and has no compression
  or framing anomaly.

## Dispositions

```json
{"clusters": {"tf2/players/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "Reassembled Source split payload starts with redundant 0xFFFFFFFF before 0x44; strip exactly 4 bytes on the multipart path before _parse_event. Other clients (python-a2s, node-gamedig) do this. Keep simple responses strict."}, "tf2/rules/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "Reassembled Source split payload starts with redundant 0xFFFFFFFF before 0x45 across 4-11 parts; same multipart-only strip fix as players. After stripping, rules payload parses with no trailing bytes; no TF2-specific rule format issue."}}}
```

## Open questions

None for the framing diagnosis. The Valve wiki page could not be fetched
directly because of its Anubis bot challenge; the quoted header definitions came
from a search-index snippet, while the duplicate-header tolerance claim is
backed directly by the linked python-a2s and node-gamedig source lines.
