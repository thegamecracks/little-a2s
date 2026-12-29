# Myth of Empires (moe) malformed responses

## Summary

Both MoE clusters (`moe/players/001` and `moe/rules/001`, 69 cases total) share
one wire pattern: after an `A2S_PLAYER` (`0x55`) or `A2S_RULES` (`0x56`) request
with the initial `0xFFFFFFFF` challenge, the server replies with a single byte
`0x07`. That datagram has no `0xFFFFFFFF` header and no A2S response selector,
so little-a2s raises `IncompletePayloadError` while parsing the truncated
payload. Both clusters are classified as `malformed` / subclass
`single-byte-0x07-response` with medium confidence and resolved with strict
rejection pinned by a protocol-seam test.

The evidence points to querying MoE's game port instead of its Valve query port.
node-gamedig's MoE support PR documents game port `11888` with query port
`12888`, and a 2026-12-29 live re-query of artifact server `41520321` on
`91.233.168.157:12888` returned standard `A2S_INFO`, `A2S_PLAYER`, and
`A2S_RULES` responses. Its artifact port was game port `11888`. A second `11888`
server timed out on `12888`, and re-querying representative `43.135.13.208:7721`
on its artifact game port still produced the bare `0x07` on players. All 78 MoE
servers in the local artifact have `portQuery` equal to the game port, and all
timed out on `A2S_INFO`. No source documents `0x07` itself as an A2S or MoE
protocol message.

## Clusters

### moe/players/001 (36 cases)

**Status:** Resolved (strict rejection).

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
  this is not promoted to `game-specific`. A 2026-12-29 live re-query of
  artifact server `41520321` (`91.233.168.157`) on port `12888`, the query port
  documented by the node-gamedig PR for game port `11888`, returned standard
  `A2S_INFO`, `A2S_PLAYER` (`ffffffff 44 00`), and `A2S_RULES` (8 rules)
  responses. The other artifact server with game port `11888` (`176.9.20.73`)
  timed out on `12888`; re-querying representative `43.135.13.208:7721` on its
  artifact game port still returned bare `0x07` for players and timed out for
  info/rules. This supports the game-port versus query-port mismatch explanation
  while leaving `0x07` itself undocumented.
- Fixer guidance: Keep strict rejection of short/non-A2S framing; do not add a
  special case that accepts bare `0x07` as an empty player list or challenge. A
  protocol-seam test pins a bare `0x07` datagram raising
  `IncompletePayloadError` with no event emitted. If a future fixture captures a
  longer MoE response, re-diagnose from the raw bytes.
- Member cases: 36 servers, all with the identical signature
  `short(len=1,hex=07)`. 33 of them also appear in `moe/rules/001`; three are
  players-only (`28099024`, `38430708`, `33157539`, whose rules requests timed
  out). No case-specific wire outliers.

### moe/rules/001 (33 cases)

**Status:** Resolved (strict rejection).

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
  non-standard/port caveats and the 2026-12-29 live re-query results from
  `moe/players/001` apply equally here. No source found that documents `0x07` as
  a MoE rules response, error code, or challenge.
- Fixer guidance: Same as `moe/players/001`: strict rejection is correct; no
  game-specific rules parser change is warranted from this wire data. The
  protocol-seam bare-`0x07` regression test covers the shared framing failure.
- Member cases: 33 servers, all with signature `short(len=1,hex=07)`. All 33
  also appear in `moe/players/001`; there are no rules-only cases or wire
  outliers. The remaining MoE servers in the artifact timed out on rules.

## Dispositions

```json
{"clusters": {"moe/players/001": {"taxonomy": "malformed", "subclass": "single-byte-0x07-response", "confidence": "medium", "notes": "A2S_PLAYER with -1 challenge receives a bare 0x07 datagram (no 0xFFFFFFFF header or 0x44 selector), causing IncompletePayloadError. Evidence points to querying the game port instead of the query port: node-gamedig PR #557 documents game 11888/query 12888, and a 2026-12-29 live re-query of server 41520321 on port 12888 returned standard A2S info/players/rules while representative 43.135.13.208:7721 still returned bare 0x07 on its game port. 0x07 remains undocumented; keep strict rejection, pinned by a protocol-seam test."}, "moe/rules/001": {"taxonomy": "malformed", "subclass": "single-byte-0x07-response", "confidence": "medium", "notes": "A2S_RULES with -1 challenge receives the same bare 0x07 datagram, no 0xFFFFFFFF/0x45 framing. Same game-port versus query-port evidence and strict-rejection guidance as players; all 33 servers overlap the players cluster, pinned by the shared protocol-seam bare-0x07 test."}}}
```
