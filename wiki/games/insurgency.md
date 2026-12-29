# Insurgency (insurgency) malformed responses

## Summary

One malformed cluster: `insurgency/players/001` (1 case), a Source multipart
response whose reassembled payload begins with an extra `ffffffff` simple header
before the `44` player selector. Diagnosis: `little-a2s-gap` /
`multipart-nested-simple-header`, confidence high. The inner response is
otherwise a complete, valid 39-player `A2S_PLAYER` payload.

## Clusters

### insurgency/players/001 (1 case)

**Status:** Fixed in `994e7a8`.

- Representative: server `16531810`,
  `EU-RU| International Gaming League - PVP48 | Rank Match`
  - `show 16531810 --game insurgency --request players`
  - `export-fixture insurgency/players/001`
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`
  at the `a2s` stage.
- Wire pattern: two Source multipart datagrams (`feffffff` header, id `0x0afe`,
  total 2, parts 0 and 1, size `0x04a4`). After reassembly the payload is
  `ffffffff 44 27 ...`: a full simple-response header plus `A2S_PLAYER`, count
  `27` (39), and 39 complete standard player records (indices `00` through
  `26`), consuming the assembled payload exactly. The `A2S_INFO` query reports
  31 players, which does not affect the internal consistency of the player
  payload.
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: the bytes show a valid `A2S_PLAYER` response wrapped inside Source
  multipart framing with an additional `ff ff ff ff` prefix. Common Source A2S
  implementations explicitly tolerate this: python-a2s reassembles fragments and
  comments "Sometimes there's an additional header present", stripping a leading
  `b"\xFF\xFF\xFF\xFF"`
  ([a2s_sync.py](https://github.com/Yepoleb/python-a2s/blob/master/a2s/a2s_sync.py#L82-L85));
  node-gamedig skips 4 bytes after assembling split parts with the comment
  `assembledReader.skip(4) // header`
  ([valve.js](https://github.com/gamedig/node-gamedig/blob/master/protocols/valve.js)).
  little-a2s only strips the simple header in `_parse_header`; multipart
  payloads are passed straight from `MultiPartResponse.assemble()` to
  `_parse_event`, which reads the leading `0xFF` as the payload selector and
  raises `UnknownPayloadHeaderError(255)`. A project issue with a real Arma
  Reforger capture shows the same inner `ffffffff` prefix in Source multipart
  responses
  ([little-a2s issue #1](https://github.com/thegamecracks/little-a2s/issues/1)).
  Valve's [Server queries](../raw/2026-10-14-valve-server-queries.md#protocol)
  page also notes that some split responses "erroneously nest the single message
  header inside the split payload".
- Fixer guidance: after assembling a multipart payload, accept and strip an
  optional leading `ff ff ff ff` before parsing the selector byte (applies to
  Source and Goldsource multipart assembly). Keep rejecting any other leading
  header, malformed framing, and trailing bytes. Add parser-seam fixtures for
  multipart payloads both with and without the prefix, using the exported
  Insurgency transcript as the prefixed real-world case.
- Member cases: `insurgency/16531810/players` only.

## Dispositions

```json
{"clusters": {"insurgency/players/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "Reassembled Source multipart payload starts with an extra ff ff ff ff simple header before selector 44; stripping that optional prefix yields a complete valid 39-player A2S_PLAYER payload. Common open-source A2S libraries handle this prefix. Strip optional leading ff ff ff ff after multipart assembly and add fixtures with and without the prefix."}}}
```

## Open questions

- None for the fixed cluster. Evidence covers the inner `ffffffff` prefix across
  multiple Source and Goldsource games in the corpus, and the generic multipart
  fix handles them together.
