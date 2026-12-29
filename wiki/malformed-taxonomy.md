# Malformed-response taxonomy

This page defines the diagnosis vocabulary for the BattleMetrics
malformed-response corpus. The corpus lives in the untracked local query
artifact `utils/artifacts/battlemetrics_queries.pkl.gz`;
[malformed-cases.jsonl](data/malformed-cases.jsonl) records one disposition per
malformed case.

## Case and cluster model

- A **case** is one malformed request record: `game/server_id/request`. Every
  one of the 455 malformed records has one row in the sidecar.
- A **cluster** groups cases with the same game, request, normalized error, and
  structural response signature. Its stable ID is `game/request/NNN`; its
  `fingerprint` is the short hash of the structural signature.
- A **taxonomy bucket** is the primary explanation for a cluster. Each case
  inherits its cluster's bucket, subclass, confidence, and notes. Mixed cases
  keep one primary bucket and record secondary anomalies in notes.

Structural signatures ignore challenge preludes, payload content, multipart part
count, packet size, and volatile numbers in error messages. This groups repeated
instances of the same wire-layout defect together while keeping different
defects separate. Use `clusters` and `export-fixture` from the utility to
inspect them offline.

## Taxonomy buckets

### `game-specific`

A coherent, reproducible response format attributable to a game or engine
variant, ideally backed by vendor/community protocol documentation or an
open-source implementation. Subclasses name the game-specific behavior.

### `little-a2s-gap`

Behavior covered by Valve's A2S documentation or standard Source/Goldsource
behavior that little-a2s mishandles or rejects. Subclasses name the missing or
incorrect parser/protocol behavior.

### `malformed`

Incoherent, truncated, mispacketed, wrong-protocol, or otherwise broken
responses that match no known format or defensible extension. Subclasses name
the observable failure pattern.

### `unknown`

Insufficient evidence to distinguish a game-specific format, an implementation
gap, or malformed output. Note the missing evidence and candidate re-query/check
in the page.

## Evidence rules

Require at least one external source before claiming `game-specific` or
`little-a2s-gap`, and cite the URL plus the relevant claim in the game page. If
only consistent bytes are available with no source, use `unknown` and describe
the inferred pattern. Absence of a source never by itself justifies `malformed`.

## Fixer handoff

Each game page records its clusters with member counts, representative `show` or
`export-fixture` commands, evidence, taxonomy bucket and subclass, and fixer
guidance. The fixer extracts fixtures from the local artifact through the CLI
rather than relying on committed raw bytes. Confirmed gaps can become
implementation changes and parser-seam tests. Unsupported or malformed formats
should be documented and may be tested as strict rejection; no test may be
weakened with `xfail` or `skip`.

After changing diagnoses, update
[malformed-cases.jsonl](data/malformed-cases.jsonl) and run
`validate-cases --require-taxonomy`.

## Current cluster inventory

The corpus resolves to 17 clusters across 9 games: 311 `little-a2s-gap` cases,
70 `game-specific` cases, 74 `malformed` cases, and 0 `unknown` cases. Each game
page carries the bytes, evidence, and fixer guidance behind its rows.

| Cluster | Bucket | Subclass | Cases | Confidence | Status |
| --- | --- | --- | ---: | --- | --- |
| `ark/players/001` | `malformed` | `truncated-player-list` | 1 | high | Resolved (strict rejection) |
| `cs/info/001` | `little-a2s-gap` | `goldsource-uppercase-info-enums` | 9 | high | Fixed in `942a838` |
| `cs/rules/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 77 | high | Fixed in `994e7a8` |
| `css/players/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 1 | high | Fixed in `994e7a8` |
| `css/rules/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 12 | high | Fixed in `994e7a8` |
| `gmod/players/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 31 | high | Fixed in `994e7a8` |
| `gmod/rules/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 85 | high | Fixed in `994e7a8` |
| `insurgency/players/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 1 | high | Fixed in `994e7a8` |
| `moe/players/001` | `malformed` | `single-byte-0x07-response` | 36 | medium | Resolved (strict rejection) |
| `moe/rules/001` | `malformed` | `single-byte-0x07-response` | 33 | medium | Resolved (strict rejection) |
| `reforger/players/001` | `game-specific` | `player-record-extra-field` | 1 | medium | Resolved (strict rejection) |
| `reforger/players/002` | `game-specific` | `big-endian-split-header` | 9 | high | Resolved (strict rejection) |
| `reforger/rules/001` | `game-specific` | `big-endian-split-header` | 9 | high | Resolved (misattributed continuation) |
| `rust/players/001` | `game-specific` | `over-255-player-list` | 51 | high | Fixed in `6b58978` |
| `rust/players/002` | `malformed` | `padded-challenge` | 4 | high | Resolved (strict rejection) |
| `tf2/players/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 2 | high | Fixed in `994e7a8` |
| `tf2/rules/001` | `little-a2s-gap` | `multipart-nested-simple-header` | 93 | high | Fixed in `994e7a8` |

## Fixer progress

- **Fixed in `942a838`:** `cs/info/001` accepts uppercase Goldsource INFO
  server-type and environment bytes with parser-seam and protocol tests.
- **Fixed in `994e7a8`:** all eight `multipart-nested-simple-header` clusters
  (`cs/rules/001`, `css/players/001`, `css/rules/001`, `gmod/players/001`,
  `gmod/rules/001`, `insurgency/players/001`, `tf2/players/001`, and
  `tf2/rules/001`) unwrap one nested simple header after multipart assembly and
  decompression, with Source and Goldsource protocol-seam coverage.
- **Resolved (strict rejection):** `ark/players/001` keeps strict rejection,
  pinned by parser- and protocol-seam tests for a player count exceeding the
  complete records. A 2026-12-29 live re-query of the representative server
  returned a consistent 39/39 response, confirming the original 55/54 mismatch
  was not persistent.
- **Resolved (strict rejection):** `moe/players/001` and `moe/rules/001` keep
  strict rejection, pinned by a protocol-seam test for the bare `0x07` datagram.
  A 2026-12-29 live re-query of an artifact server on its query port `12888`
  returned standard A2S info/players/rules, supporting the game-port versus
  query-port mismatch explanation.
- **Resolved (strict rejection):** `reforger/players/001` keeps strict rejection
  of the undocumented 20-byte player records, pinned by parser- and
  protocol-seam tests linking little-a2s issue #1 as pending support. A
  2026-12-29 live re-query returned 17 records in a 346-byte response,
  reproducing the layout.
- **Resolved (Reforger):** `reforger/players/002` keeps strict rejection of the
  big-endian split envelope, pinned by a protocol-seam test and linked to
  little-a2s issue #1 for the expected solution. A 2026-12-29 live capture
  showed two parts whose per-part nested headers strip to a standard player
  payload. `reforger/rules/001` is resolved as a misattributed queued
  continuation of that players response; a clean rules query returns standard
  `ffffffff 45 00 00`.
- **Fixed in `6b58978`:** `rust/players/001` treats count byte `0xFF` as Rust's
  overflow sentinel and parses standard player records until clean EOF while
  requiring at least 255 complete records and rejecting partial final records.
  Parser- and protocol-seam tests cover >255 records, fewer than 255, and a
  truncated final record. A 2026-12-29 live re-query returned 1257 complete
  records using the sentinel; five artifact outliers end mid-record and still
  reject.
- **Resolved (strict rejection):** `rust/players/002` keeps strict rejection of
  the 24-byte padded challenge frame, pinned by parser- and protocol-seam tests
  in `646a420`. Reverse DNS identified all four servers as GMC Hosting (AS19186)
  DDoS-protected anycast IPs, and a 2026-12-29 live query reproduced the padded
  `A2S_PLAYER` challenge while the rules path returned a normal 9-byte
  challenge.
- No unresolved clusters remain; all 17 have dispositions.

## Fixer starting points

- `multipart-nested-simple-header` covers 302 cases in six game IDs. Valve's
  [Server queries](raw/2026-10-14-valve-server-queries.md#protocol) page calls
  this "erroneously nesting the single message header inside the split payload".
  Strip one optional leading `0xFFFFFFFF` from assembled multipart payloads
  before payload-selector dispatch, and add protocol-seam tests for both Source
  and Goldsource framing plus prefixed and unprefixed payloads.
- `goldsource-uppercase-info-enums` covers 9 GoldSource INFO responses. Valve's
  obsolete GoldSource response table documents uppercase type and environment
  bytes. Accept case-insensitive type and environment bytes without weakening
  other enum validation.
- `game-specific` Reforger parsing remains pending support in little-a2s
  issue #1: the 20-byte player-record layout and big-endian split envelope are
  documented and strictly rejected with tests. The expected solution is in
  issue #1's follow-up comment; keep unwrapped payload validation strict, and do
  not add a `0x72` rules parser because clean rules responses are standard.
- `malformed` clusters should stay strictly rejected. Parser- and protocol-seam
  tests now pin `ark/players/001`, the MoE clusters, `reforger/players/001`,
  `reforger/players/002`, and `rust/players/002`.
