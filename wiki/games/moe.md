# Myth of Empires (moe) malformed responses

## Summary

Both MoE clusters (`moe/players/001` and `moe/rules/001`, 69 cases total) share
one wire pattern: after an `A2S_PLAYER` (`0x55`) or `A2S_RULES` (`0x56`) request
with the initial `0xFFFFFFFF` challenge, the server replies with a single byte
`0x07`. That datagram has no `0xFFFFFFFF` header and no A2S response selector,
so little-a2s raises `IncompletePayloadError` while parsing the truncated
payload.

Both clusters are classified as `malformed` / subclass
`single-byte-0x07-response` with medium confidence. The observed bytes are
direct and consistently non-A2S; external sources confirm that MoE is known to
be non-standard for Valve queries and that game and query ports are configured
separately, but no source explains `0x07` as a documented MoE protocol message.
All 78 MoE servers in the local artifact also timed out on `A2S_INFO`.

## Clusters

### moe/players/001 (36 cases)

**Status:** Unresolved.

- Representative: server `26653504`, `moegame-hk-world-18-815`.
  `uv run python -m utils.battlemetrics_a2s export-fixture moe/players/001` or
  `uv run python -m utils.battlemetrics_a2s show 26653504 --game moe --request players`.
- Observed failure:
  `IncompletePayloadError: Server sent incomplete A2S payload`. Sent
  `ff ff ff ff 55 ff ff ff ff`; received exactly `07` (length 1). little-a2s's
  header parser/event parser expects an A2S framing header and selector, so the
  one-byte datagram reaches EOF and is classified as incomplete.
- Taxonomy: `malformed` / subclass: `single-byte-0x07-response` / confidence:
  `medium`
- Evidence: The captured datagram is directly `b"\x07"` on all 36 cases; it has
  no `0xFFFFFFFF` simple-response header and no `0x44` player response byte.
  Valve's Server queries documentation defines A2S responses with a `0xFFFFFFFF`
  header and payload type (`A2S_PLAYER` response type `0x44`), so a bare `0x07`
  is not a valid or truncated standard A2S response:
  <https://developer.valvesoftware.com/wiki/Server_queries> ("Header long Always
  equal to -1 (0xFFFFFFFF)."; "A2S_PLAYER ... Response ... Type byte 0x44").
  Community evidence shows MoE's A2S support is non-standard: node-gamedig
  issue #542 reports queries against BattleMetrics MoE servers failed on all
  existing protocols and a commenter says "it seems as if they are not 100%
  Compatible with the protocol specs" and that Source Admin Tool and HLSW can
  query it (<https://github.com/gamedig/node-gamedig/issues/542>). The eventual
  support PR notes "port 11888 being the default one with 12888 being the
  default query one" and that servers responded on the query port with the Valve
  protocol (<https://github.com/gamedig/node-gamedig/pull/557>). This makes a
  wrong-port or custom-error reply plausible, but no source documents `0x07`, so
  this is not promoted to `game-specific`.
- Fixer guidance: Keep strict rejection of short/non-A2S framing; do not add a
  special case that accepts bare `0x07` as an empty player list or challenge. If
  a future fixture captures a longer MoE response, re-diagnose from the raw
  bytes. A useful follow-up check (offline/approved only) is whether querying
  the configured query port rather than the BattleMetrics `portQuery` (which
  equals the game port for every MoE record in the artifact) returns a standard
  challenge/response instead of `0x07`.
- Member cases: 36 servers, all with the identical signature
  `short(len=1,hex=07)`. 33 of them also appear in `moe/rules/001`; three are
  players-only (`28099024`, `38430708`, `33157539`, whose rules requests timed
  out). No case-specific wire outliers.

### moe/rules/001 (33 cases)

**Status:** Unresolved.

- Representative: server `26653504`, `moegame-hk-world-18-815`.
  `uv run python -m utils.battlemetrics_a2s export-fixture moe/rules/001` or
  `uv run python -m utils.battlemetrics_a2s show 26653504 --game moe --request rules`.
- Observed failure:
  `IncompletePayloadError: Server sent incomplete A2S payload`. Sent
  `ff ff ff ff 56 ff ff ff ff`; received exactly `07` (length 1). The parser
  again sees a one-byte datagram with no A2S header/selector.
- Taxonomy: `malformed` / subclass: `single-byte-0x07-response` / confidence:
  `medium`
- Evidence: Same direct byte evidence as `moe/players/001`. A standard
  `A2S_RULES` response is framed with `0xFFFFFFFF` and type `0x45`; a bare
  `0x07` matches no documented A2S framing
  (<https://developer.valvesoftware.com/wiki/Server_queries>). The MoE
  non-standard/port caveats from node-gamedig issue #542 and PR #557 apply
  equally here. No source found that documents `0x07` as a MoE rules response,
  error code, or challenge.
- Fixer guidance: Same as `moe/players/001`: strict rejection is correct; no
  game-specific rules parser change is warranted from this wire data. Document
  the failure and optionally add a strict-rejection regression test covering a
  bare `0x07` datagram for both parser/protocol seams.
- Member cases: 33 servers, all with signature `short(len=1,hex=07)`. All 33
  also appear in `moe/players/001`; there are no rules-only cases or wire
  outliers. The remaining MoE servers in the artifact timed out on rules.

## Dispositions

```json
{"clusters": {"moe/players/001": {"taxonomy": "malformed", "subclass": "single-byte-0x07-response", "confidence": "medium", "notes": "A2S_PLAYER with -1 challenge receives a bare 0x07 datagram (no 0xFFFFFFFF header or 0x44 selector), causing IncompletePayloadError. Not a valid or documented A2S/MoE extension; MoE is known to be non-standard and separate query ports exist, but no source explains 0x07. Keep strict rejection; optional recheck on configured query port (BattleMetrics portQuery equals game port for all MoE records)."}, "moe/rules/001": {"taxonomy": "malformed", "subclass": "single-byte-0x07-response", "confidence": "medium", "notes": "A2S_RULES with -1 challenge receives the same bare 0x07 datagram, no 0xFFFFFFFF/0x45 framing. Same diagnosis and strict-rejection guidance as players; all 33 servers overlap the players cluster."}}}
```

## Open questions

- What produces the single `0x07` byte? It may be a custom application error
  from the game/query service or a response from querying the game port instead
  of MoE's configured query port. The artifact has `port == game_port` for all
  78 MoE servers, while community sources describe separate game/query ports.
- A future offline-approved re-query of a known MoE server on its configured
  query port (and/or game port) would confirm whether standard A2S challenge and
  responses appear there and whether `0x07` is port-specific. No live game
  queries were sent for this diagnosis.
