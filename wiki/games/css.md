# Counter-Strike: Source (css) malformed responses

## Summary

Both malformed `css` clusters, 13 cases total, share one defect: a Source
multipart response whose reassembled payload begins with an extra `0xFFFFFFFF`
connectionless header before the normal payload selector (`0x45` rules or `0x44`
players). little-a2s assembles the parts correctly and then reads `0xFF` as the
payload header, raising `UnknownPayloadHeaderError`.

- `css/players/001`: 1 case, `little-a2s-gap` / `multipart-nested-simple-header`
  / confidence high.
- `css/rules/001`: 12 cases, `little-a2s-gap` / `multipart-nested-simple-header`
  / confidence high.

After stripping the extra four bytes, every recorded payload parses cleanly with
little-a2s (12 rules responses and 1 players response). Evidence is direct from
the recorded wire bytes plus two independent open-source A2S clients that unwrap
the same prefix.

## Clusters

### css/players/001 (1 case)

- Representative: server `36758921`,
  `G.3.X // NSBR DEATHMATCH Feliz Natal! *<|:-)`,
  `uv run python -m utils.battlemetrics_a2s show 36758921 --game css --request players`
  or `uv run python -m utils.battlemetrics_a2s export-fixture css/players/001`.
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`.
  Two Source multipart datagrams (`id=0x1bc0`, `total=2`, `size=0x04E0`) carry
  payloads `ffffffff 44 3c 00 ...` and `...`. The assembled bytes start
  `ff ff ff ff 44`, i.e. a full `A2S_PLAYER` single-packet response with its
  `0xFFFFFFFF` header inside the multipart payload.
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: The recorded bytes directly show the nested tag: multipart header
  `feffffff | id | total=2 | current=0 | size=04e0 | ffffffff 44 ...`. The
  second part continues the player list, so the `0xFFFFFFFF` appears exactly
  once at the start of the reassembled payload. little-a2s's
  `A2SClientProtocol.receive_datagram` calls `_parse_event` on the assembled
  bytes without checking for an embedded simple header, so it reads `0xFF`.
  Other A2S clients handle this explicitly:
  [Yepoleb/python-a2s `a2s_sync.py`](https://github.com/Yepoleb/python-a2s/blob/master/a2s/a2s_sync.py#L82-L85)
  reassembles fragments and comments
  `# Sometimes there's an additional header present`, then strips it when
  `reassembled.startswith(b"\xFF\xFF\xFF\xFF")`.
  [gamedig/node-gamedig `protocols/valve.js`](https://github.com/gamedig/node-gamedig/blob/master/protocols/valve.js#L463-L474)
  does
  `const assembledReader = this.reader(assembled); assembledReader.skip(4) // header`
  before parsing a split response. These are implementation evidence, not an
  explicit claim in Valve's wiki page (which was bot-blocked during research).
- Fixer guidance: After `MultiPartResponse.assemble()` succeeds, if the
  assembled payload starts with `b"\xff\xff\xff\xff"`, strip those 4 bytes
  before `_parse_event` (do this after decompression so compressed versions
  would also unwrap). Apply the same unwrap to both Source and Goldsource
  multipart completions. Add protocol-seam tests with a multipart players
  response whose part 0 payload starts `ffffffff 44 ...`, asserting
  `ClientEventPlayers` is emitted; keep malformed inner payloads rejected. This
  is not a strict-rejection case.
- Member cases: `css/36758921/players` only (server `36758921`). No outliers.

### css/rules/001 (12 cases)

- Representative: server `17170710`, `▄▀▄***ЧЕСТНЫЙ СЕРВЕР***`,
  `uv run python -m utils.battlemetrics_a2s show 17170710 --game css --request rules`
  or `uv run python -m utils.battlemetrics_a2s export-fixture css/rules/001`.
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`.
  All 12 cases are Source multipart rules responses (`total=2` to `4`,
  `size=0x04E0`, uncompressed ids) whose first-part payload starts
  `ffffffff 45 <count> ...`. The assembled bytes begin `ff ff ff ff 45`, and
  stripping the four-byte simple header leaves a valid `A2S_RULES` payload with
  85-190 rules.
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: Every member has the same wire pattern: `feffffff` multipart header,
  then part 0 payload begins `ffffffff 45`. Cases `25117814` and `31601029` also
  include a preceding simple `0x41` challenge response before the multipart
  rules response, which is unrelated and ignored by the cluster signature. The
  same external evidence as above applies:
  [python-a2s strips an extra `0xFFFFFFFF` after fragment reassembly](https://github.com/Yepoleb/python-a2s/blob/master/a2s/a2s_sync.py#L82-L85),
  and
  [node-gamedig skips four bytes of the assembled split payload](https://github.com/gamedig/node-gamedig/blob/master/protocols/valve.js#L472-L474).
  The same nested-header pattern also appears in the Goldsource `cs/rules/001`
  cluster, so it is a shared Source/Goldsource server behavior rather than a
  Counter-Strike: Source-only format.
- Fixer guidance: Same parser fix as `css/players/001`: strip an optional
  leading `0xFFFFFFFF` from a successfully assembled multipart payload before
  dispatching by payload selector. Add protocol-seam tests with multipart rules
  payloads beginning `ffffffff 45 ...`, plus a case with a preceding challenge
  prelude, asserting `ClientEventRules` is emitted and all rules are decoded.
  Keep strict validation of the unwrapped `A2S_RULES` payload (bad counts,
  truncation, trailing data still reject). Not a strict-rejection case.
- Member cases: 12 rules cases on servers `17170710`, `20878503`, `22473166`,
  `22473173`, `22473559`, `25117814`, `28589009`, `31601029`, `31933890`,
  `32186917`, `36758921`, and `38098011`. All are the same pattern; only the
  multipart part count (2-4), challenge prelude presence, and rule counts vary.

## Dispositions

```json
{"clusters": {"css/players/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "Source multipart assembled payload starts with an extra 0xFFFFFFFF simple header before the 0x44 players selector; strip optional 0xFFFFFFFF after multipart reassembly (and decompression) before payload dispatch. Other A2S clients (python-a2s, node-gamedig) handle this. Add protocol-seam test; inner payload is valid and must not be strict-rejected."}, "css/rules/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "Source multipart assembled payload starts with an extra 0xFFFFFFFF simple header before the 0x45 rules selector; same shared Source/Goldsource behavior as cs/rules/001. Strip optional 0xFFFFFFFF after reassembly/decompression before payload dispatch. Add protocol-seam rules tests including challenge prelude; validate unwrapped payload strictly. Not malformed."}}}
```

## Open questions

None for classification. The only missing source is an explicit Valve
documentation statement on the optional embedded header; the Valve Developer
Community page was blocked by a bot check during this pass. Two independent
open-source clients handling the exact prefix are sufficient for the current
`little-a2s-gap` disposition.
