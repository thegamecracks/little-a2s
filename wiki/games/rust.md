# Rust (rust) malformed responses

## Summary

Rust has two player-query malformed clusters (55 cases total). The large cluster
is a Rust-specific `A2S_PLAYER` overflow: the server always sends a `0xFF`
player count but appends 262-2231 standard player records (all with index 0).
little-a2s previously parsed 255 records and rejected the rest as trailing data;
it now treats `0xFF` as an overflow sentinel and parses records until a clean
EOF while requiring at least 255 complete records (fixed in `6b58978`). The
small cluster is a single padded challenge frame (`0x41`, 4-byte challenge, then
15 NUL bytes) returned by four servers that appear to share a query proxy.

| Bucket | Clusters | Cases |
| --- | --- | --- |
| `game-specific` | 1 | 51 |
| `malformed` | 1 | 4 |
| `little-a2s-gap` | 0 | 0 |
| `unknown` | 0 | 0 |

## Clusters

### rust/players/001 (51 cases)

**Status:** Fixed in `6b58978`.

- Representative: server `1002256`, `Rustafied.com - EU Friday`.
  `uv run python -m utils.battlemetrics_a2s export-fixture rust/players/001` or
  `uv run python -m utils.battlemetrics_a2s show 1002256 --game rust --request players`.
- Observed failure before the fix: `MalformedPayloadError`:
  `unexpected trailing data: <n> unread bytes` (`n` from 117 to 41515). The
  response is a simple `0x44` `A2S_PLAYER` payload whose count byte is always
  `0xFF` (255). After it, the payload contains 262-2231 standard records of
  `index(u8) + name(cstring) + score(i32) + duration(float32)`. Every parsed
  record has index `0` and score `0`; names are often Rust's streamer-mode
  censor names. The representative has 1358 records in 20519 payload bytes;
  little-a2s previously read 255 records, then rejected the remaining 16622
  bytes.
- Taxonomy: `game-specific` / subclass: `over-255-player-list` / confidence:
  `high`
- Evidence: Across all 51 cases the count byte is `0xFF` and the record count is
  strictly greater than 255, so the failure is consistently the count cap rather
  than random trailing bytes. little-a2s `ClientEventPlayers.from_reader` loops
  `range(reader.read_byte())`, consuming exactly 255 records, and then calls
  `_ensure_eof`, which raises `UnexpectedTrailingDataError`. External evidence:
  - python-a2s issue 24, <https://github.com/Yepoleb/python-a2s/issues/24>,
    reports the same Rust behavior: "at
    <https://www.battlemetrics.com/servers/rust> they have more than 255
    players ... I can get max 255 using a2s.player. (Game RUST)", and the
    maintainer notes "Whatever Rust is doing is nonstandard". python-a2s's own
    README also states: "Player counts above 255 do not work and there's no way
    to make them work. This is a limitation in the specification of the
    protocol."
  - python-a2s `a2s/players.py`,
    <https://github.com/Yepoleb/python-a2s/blob/master/a2s/players.py>, reads
    the count byte and returns exactly that many records without rejecting
    trailing bytes, silently truncating Rust's longer list. It also documents
    `Player.index` as "Apparently an entry index, but seems to be always 0".
  - python-a2s issue 41, <https://github.com/Yepoleb/python-a2s/issues/41>,
    shows Rust output with repeated `Player(index=0, ...)`, score `0`, and
    random censor names; a comment identifies the server setting
    `server.censorplayerlist false`, confirming the names are server-side
    obfuscation rather than a wire-layout defect.
- Fixer guidance implemented in `6b58978`: `ClientEventPlayers.from_reader`
  treats count byte `0xFF` as an overflow sentinel, parses standard player
  records until a clean EOF, preserves repeated indices and all records, and
  requires at least 255 complete records. A partial final record still raises
  `EOFError`; responses with count `< 0xFF` keep exact-count plus strict-EOF
  parsing. No arbitrary record cap was added: parsing is bounded by the received
  payload, and the docstring explains the Rust rationale (python-a2s issue #24).
  Parser- and protocol-seam tests use compact 256-record synthetic payloads,
  cover fewer-than-255 and truncated-final-record rejection, and assert no event
  is queued on failure.
- Live re-query: on 2026-12-29, `195.60.166.150:28018`
  (`Rustafied.com - EU Friday`, server `1002256`) returned an 18891-byte
  `A2S_PLAYER` response with count `0xFF` and 1257 complete records with no
  trailing bytes, confirming the overflow format persists.
- Member cases: 51 cases across Rust servers (including Rustafied, Rustoria,
  WARBANDITS, Atlas, SURVIVORS, Magic Rust, and others). 46 cases end on a
  complete player record. Five outliers are exactly 7000-byte datagrams whose
  record bytes end mid-record: servers `33856379`
  (`Rustoria.co - EU East Long`), `18651201` (`Magic Rust #15`), `39283374`
  (`MIRAGE RUST | MONDAY 2x`), `20942373` (`Magic Rust #20`), and `20943634`
  (`Magic Rust #6`), with 2, 2, 7, 10, and 1 trailing record bytes respectively.
  They still reject because EOF is accepted only at a record boundary.

### rust/players/002 (4 cases)

**Status:** Unresolved.

- Representative: server `11378166`, `Rusty Moose |EU Monthly|`.
  `uv run python -m utils.battlemetrics_a2s export-fixture rust/players/002` or
  `show 11378166 --game rust --request players`.
- Observed failure: `MalformedPayloadError`:
  `unexpected trailing data: 15 unread bytes`. Every case returns the same
  24-byte datagram:
  `ff ff ff ff 41 cf bf da bc 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00`.
  That is selector `0x41` (challenge) with challenge `cfbfdabc`, padded with 15
  zero bytes. little-a2s `ClientEventChallenge.from_reader` reads the 4-byte
  challenge and rejects the trailing zeros.
- Taxonomy: `malformed` / subclass: `padded-challenge` / confidence: `medium`
- Evidence: The bytes show a plausible challenge value followed by 15 NUL bytes.
  All four member servers return the exact same challenge value and padding, and
  server `15328540` also returned a normal 9-byte `41 cfbfdabc` challenge for a
  rules request, which suggests a shared query proxy/implementation returning a
  padded challenge only on some responses rather than a Rust game format.
  Standard client code reads only the 4-byte challenge payload:
  - python-a2s `a2s/a2s_sync.py`,
    <https://github.com/Yepoleb/python-a2s/blob/master/a2s/a2s_sync.py>, handles
    `response_type == A2S_CHALLENGE_RESPONSE` by reading
    `challenge = reader.read_uint32()` and immediately retrying, ignoring any
    remaining bytes.
  - node-gamedig `protocols/valve.js`,
    <https://github.com/gamedig/node-gamedig/blob/master/protocols/valve.js>,
    reads the challenge with `reader.readUInt32LE()` on type `0x41` and does not
    require EOF. Valve's
    [Server queries](../raw/2026-10-14-valve-server-queries.md#a2s_player)
    defines the challenge response as `0x41` followed by a 4-byte challenge
    number, matching the open-source implementations above. No source documents
    15-byte NUL padding as part of the protocol.
- Fixer guidance: Strict rejection is correct for this malformed padded packet;
  no parser change is required. Add a regression test/fixture asserting the
  24-byte challenge frame raises `UnexpectedTrailingDataError` with 15 trailing
  zero bytes. If the project later chooses compatibility with these proxy
  servers, narrow tolerance could accept all-zero trailing bytes on `0x41`
  challenge frames (matching tolerant clients), but do not broaden trailing-data
  acceptance for actual payloads.
- Member cases: 4 cases: servers `11378166` (`Rusty Moose |EU Monthly|`),
  `15328540` (`WEREWOLF GAMING.CO 5x Solo/Duo/Trio|...`), `9594571`
  (`Rustoria.co - EU Long`), and `9611134` (`Rusty Moose |EU Mondays|`). No
  outliers; all return the identical 24-byte padded challenge frame.

## Dispositions

```json
{"clusters": {"rust/players/001": {"taxonomy": "game-specific", "subclass": "over-255-player-list", "confidence": "high", "notes": "Rust A2S_PLAYER sends count byte 0xFF as an overflow sentinel and appends 262-2231 standard player records with index 0. Resolved in 6b58978: ClientEventPlayers.from_reader parses records until clean EOF for count 0xFF, requires at least 255 complete records, preserves repeated indices, and rejects partial final records; count < 0xFF keeps exact-count strict-EOF parsing. A 2026-12-29 live query of 1002256 returned 1257 complete records. 5 cases (33856379, 18651201, 39283374, 20942373, 20943634) end mid-record at 7000-byte datagrams and still reject."}, "rust/players/002": {"taxonomy": "malformed", "subclass": "padded-challenge", "confidence": "medium", "notes": "Four servers (sharing fixed challenge cfbfdabc, likely a query proxy) return 0x41 + 4-byte challenge + 15 NUL padding bytes. Standard clients read only the 4-byte challenge. Strict rejection is correct; add fixture/regression test for the 24-byte padded challenge. Only add narrow tolerance if proxy compatibility is explicitly desired."}}}
```

## Open questions

- The exact identity of the shared query proxy or implementation behind the four
  24-byte padded challenge frames is unconfirmed; no live re-queries were sent.
- The five 7000-byte truncated player datagrams may reflect a shared
  server/proxy capture size limit, but their primary classification follows the
  same count-overflow cluster.
