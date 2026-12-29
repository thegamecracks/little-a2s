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
