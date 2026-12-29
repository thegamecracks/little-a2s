# Garry's Mod (gmod) malformed responses

## Summary

Two clusters (116 cases total) fail the same way: a valid Source multipart
response reassembles to a payload that still starts with a `0xFFFFFFFF`
simple-response header before the `0x44` (players) or `0x45` (rules) selector.
little-a2s strips only the outer multipart header and then reads `0xFF` as the
payload selector, raising `UnknownPayloadHeaderError`. Both clusters are
`little-a2s-gap` with a high-confidence, directly observable and externally
corroborated Source framing quirk.

| Bucket | Clusters | Cases |
| --- | --- | --- |
| `little-a2s-gap` | 2 | 116 |
| `game-specific` | 0 | 0 |
| `malformed` | 0 | 0 |
| `unknown` | 0 | 0 |

## Clusters

### gmod/players/001 (31 cases)

- Representative: server `22462495`, "►Civil Networks ▌SCP UK ▌C.I. ▌Custom
  ▌Breach Queue�";
  `uv run python -m utils.battlemetrics_a2s export-fixture gmod/players/001`
  (also `show 22462495 --game gmod --request players`).
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`
  at the A2S payload-selection stage after multipart assembly.
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: the wire contains a complete Source multipart response
  (`0xFFFFFFFE`, response ID `40785`, total `2`, parts `0` and `1`, size
  `0x04E0` = 1248), with adjacent payload boundaries that join cleanly.
  Assembled payload begins `ff ff ff ff 44 6d 00 48 65 6c 69 ...`: `0xFFFFFFFF`
  is the simple-response header, followed by `0x44` (`A2S_PLAYER`), player count
  `0x6d` (109), and 109 well-formed player records. Parsing the assembled
  payload after removing the leading 4 bytes consumes exactly all bytes (0
  trailing). Tiny little-a2s behavior: `A2SClientProtocol.receive_datagram`
  concatenates multipart payloads and passes them directly to `_parse_event`,
  which reads the first byte as the selector and raises
  `UnknownPayloadHeaderError(0xFF)`. External behavior: Valve's
  [Server queries](https://developer.valvesoftware.com/wiki/Server_queries)
  defines the simple header as `-1 (0xFFFFFFFF)` and the split header as
  `-2 (0xFFFFFFFE)` but does not spell out the nested-header case.
  [python-a2s a2s_sync.py](https://raw.githubusercontent.com/Yepoleb/python-a2s/master/a2s/a2s_sync.py)
  explicitly handles it after reassembly:
  `# Sometimes there's an additional header present` /
  `if reassembled.startswith(b"\xFF\xFF\xFF\xFF"): reassembled = reassembled[4:]`.
  [go-a2s player.go](https://raw.githubusercontent.com/rumblefrog/go-a2s/master/player.go)
  similarly discards the 4-byte response header before reading the `0x44`
  selector on both simple and multipart paths.
- Fixer guidance: after assembling a multipart response, strip one optional
  leading `0xFFFFFFFF` simple-header marker before parsing the selector (or
  otherwise ignore that redundant header). Do not reject these responses; strict
  rejection is incorrect. Add parser-seam fixtures/tests using
  `source_multi_datagram` parts whose concatenated payload starts with
  `ff ff ff ff 44 ...` and `ff ff ff ff 45 ...`, and assert the resulting
  players/rules events match the payload without the extra 4 bytes. Keep the
  simple-response path unchanged and avoid stripping arbitrary repeated headers.
- Member cases: 31 cases across 31 unique servers (IDs `22462495` through
  `43116403`; all report the exact same `0xFF` error). 30 of these servers also
  appear in `gmod/rules/001`. No outliers or case-specific exceptions.

### gmod/rules/001 (85 cases)

- Representative: server `14057181`, "yufu.su • Demon Slayer #1 •
  discord.gg/yufu";
  `uv run python -m utils.battlemetrics_a2s export-fixture gmod/rules/001` (also
  `show 14057181 --game gmod --request rules`).
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`
  at the A2S payload-selection stage after multipart assembly.
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: the wire is a complete Source multipart response (`0xFFFFFFFE`,
  response ID `29372`, total `6`, parts `0`–`5`, size `0x04E0` = 1248).
  Assembled payload begins `ff ff ff ff 45 21 01 61 64 76 ...`: `0xFFFFFFFF`
  simple header, `0x45` (`A2S_RULES`), rule count `0x0121` (289), then 289
  name/value cstrings ending at the end of the final part. Parsing after
  removing the leading 4 bytes consumes exactly all bytes (0 trailing).
  little-a2s's multipart path passes the assembled bytes directly to
  `_parse_event`, which reads `0xFF` instead of the selector. The same external
  evidence as `gmod/players/001` applies: Valve defines the `-1`/`-2` headers,
  while python-a2s and go-a2s tolerate the redundant `0xFFFFFFFF` header left at
  the start of an assembled multipart payload.
- Fixer guidance: same as `gmod/players/001`: accept and strip one optional
  leading `0xFFFFFFFF` header on assembled multipart payloads before selector
  parsing, and add a multipart rules parser-seam test with the nested header.
  Strict rejection is incorrect. The same signature appears in the corpus for
  other Source games (`cs`, `css`, `insurgency`, `tf2`), which is consistent
  with a general Source client-side normalization rather than a GMod-only
  format.
- Member cases: 85 cases across 85 unique servers (IDs `14057181` through
  `43044126`; all report the exact same `0xFF` error). 30 servers overlap with
  `gmod/players/001`; 55 are rules-only. No outliers or case-specific
  exceptions.

## Dispositions

```json
{"clusters": {"gmod/players/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "Valid Source multipart A2S_PLAYER response whose assembled payload begins with a redundant 0xFFFFFFFF simple-response header before the 0x44 selector. Strip one optional leading 0xFFFFFFFF after multipart assembly before parsing the event; add multipart players fixture with nested header."}, "gmod/rules/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "Valid Source multipart A2S_RULES response whose assembled payload begins with a redundant 0xFFFFFFFF simple-response header before the 0x45 selector. Strip one optional leading 0xFFFFFFFF after multipart assembly before parsing the event; add multipart rules fixture with nested header."}}}
```

## Open questions

- Valve's documentation does not explicitly mention the extra `0xFFFFFFFF`
  header inside multipart payloads; the normalization is evidenced by the
  consistent wire bytes and common client implementations rather than a vendor
  statement.
- The same structural signature appears for other Source games in the local
  corpus, so the shared fix should be validated across those game pages rather
  than implemented as a GMod-specific branch. No live server re-queries were
  performed.
