# Data

[`malformed-cases.jsonl`](malformed-cases.jsonl) is the 455-row sidecar for
malformed BattleMetrics query responses. Each row identifies one
game/server/request case, its structural cluster, and its diagnosis fields.

Regenerate the skeleton with:

```sh
uv run python -m utils.battlemetrics_a2s clusters --write-cases wiki/data/malformed-cases.jsonl
```

Validate coverage, cluster IDs, fingerprints, and taxonomy values against the
local query artifact with:

```sh
uv run python -m utils.battlemetrics_a2s validate-cases wiki/data/malformed-cases.jsonl --require-taxonomy
```

Taxonomy values are `game-specific`, `little-a2s-gap`, `malformed`, and
`unknown`.
