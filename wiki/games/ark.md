# ARK: Survival Evolved (ark) malformed responses

## Summary

One malformed cluster: `ark/players/001` (1 case), a simple `A2S_PLAYER`
response whose count byte declares 55 players but carries only 54 complete
player records. Diagnosis: `malformed` / `truncated-player-list`, confidence
high for the wire defect, with strict rejection pinned by parser and protocol
tests. A live re-query on 2026-12-29 returned a consistent 39 declared / 39
complete record response, so the mismatch was not persistent on that server; the
original server-side cause remains unconfirmed.

## Clusters

### ark/players/001 (1 case)

**Status:** Resolved (strict rejection).

- Representative: server `39620417`,
  `ArkSky x7 EPIC/STEAM [EU/EN/RU] NOMODS Gen2`
  - `show 39620417 --game ark --request players`
  - `export-fixture ark/players/001`
- Observed failure: `IncompletePayloadError: Server sent incomplete A2S payload`
  at the `a2s` stage.
- Wire pattern: simple response header `ffffffff`, selector `44`, count byte
  `37` (55), followed by 54 standard player records with indices `00` through
  `35` and immediate EOF. Each record is index + null-terminated UTF-8 name +
  little-endian int32 score + float32 duration; all 54 records parse cleanly.
  The `A2S_INFO` query for the same server also reports `players=55`, `bots=0`.
- Taxonomy: `malformed` / subclass: `truncated-player-list` / confidence: `high`
- Evidence: ARK's documented A2S layout follows Valve's player format: the
  player-count byte is the number of connected players and "For each player, a
  player entry is included"
  ([ARK Server Browser](https://ark.wiki.gg/wiki/Server_Browser#Player_Requests)).
  This response declares one more entry than the payload contains, so it is
  truncated relative to its own count. little-a2s loops
  `range(reader.read_byte())` in `ClientEventPlayers.from_reader`, reads the 54
  available records, then raises `EOFError` on the 55th, which is converted to
  `IncompletePayloadError`. Community reports confirm ARK player queries can be
  inconsistent: python-a2s issue #12 documents ARK returning phantom/unexpected
  player data and count mismatches between Steam and the player list
  ([issue #12](https://github.com/Yepoleb/python-a2s/issues/12)), and issue #48
  reports that ARK does not list players connected through Epic Games
  ([issue #48](https://github.com/Yepoleb/python-a2s/issues/48)). This server is
  crossplay (`EPIC/STEAM`), so an omitted Epic player is a candidate cause, but
  neither source directly documents a count byte that exceeds the record count.
  A live re-query of the same server on 2026-12-29 returned `A2S_INFO`
  `players=39` and an `A2S_PLAYER` count of 39 followed by 39 complete records
  and clean EOF, confirming the mismatch was transient or state-specific there
  rather than a persistent ARK player-list format.
- Fixer guidance: keep strict rejection. The payload has no defensible encoding
  for a missing record and cannot be recovered without inventing data. Parser-
  and protocol-seam tests pin a compact count-exceeds-records payload raising
  `EOFError` / `IncompletePayloadError` with no event emitted. Do not weaken
  strict count/trailing-data validation.
- Member cases: `ark/39620417/players` only.

## Dispositions

```json
{"clusters": {"ark/players/001": {"taxonomy": "malformed", "subclass": "truncated-player-list", "confidence": "high", "notes": "A2S_PLAYER declares 55 players (matching A2S_INFO) but contains only 54 complete standard records before EOF. Inconsistent with ARK/Valve player format; likely transient server-side truncation or omitted crossplay player, not a parser extension. A 2026-12-29 live re-query returned 39 declared/39 complete records, confirming the mismatch was not persistent. Keep strict rejection, pinned by count-exceeds-records parser and protocol tests."}}}
```
