"""Collect real A2S server responses from BattleMetrics for offline testing.

This utility has three stages:

1. ``extract`` queries the BattleMetrics API for up to 100 top-ranked,
   online servers per hardcoded A2S-speaking game and writes a server mapping
   artifact as JSONL.
2. ``query`` reads that mapping, queries each server with ``little-a2s`` for
   INFO, PLAYER, and RULES, and writes the results as a gzipped pickle stream.
   Arma 3 and DayZ rule payloads are also parsed with ``Arma3Rules``.
3. ``report`` reads the query artifact and prints a concise summary by game,
   outcome, request, and malformed error type.
4. ``show`` lists malformed cases or prints a specific server/request's raw
   wire datagrams as pasteable Python bytes literals.
5. ``clusters`` groups malformed cases by structural wire signature and can
   write the wiki case sidecar; ``export-fixture`` prints a cluster's
   representative transcript; ``validate-cases`` checks sidecar coverage.

Run ``query`` from a throwaway VPS or other machine you do not mind exposing
to third-party game servers. The script adds a random delay while holding a
global concurrency semaphore so queries are spaced out intentionally.

Typical workflow::

    export BATTLEMETRICS_API_TOKEN=...
    uv run python -m utils.battlemetrics_a2s extract
    # Copy this package and utils/artifacts/battlemetrics_servers.jsonl to a VPS.
    uv run python -m utils.battlemetrics_a2s query
    # Copy back utils/artifacts/battlemetrics_queries.pkl.gz locally.
    uv run python -m utils.battlemetrics_a2s report
    uv run python -m utils.battlemetrics_a2s show --list --game cs
    uv run python -m utils.battlemetrics_a2s show 34780993 --request info

Artifacts are written relative to the package in ``utils/artifacts/`` by
default: ``battlemetrics_servers.jsonl`` and
``battlemetrics_queries.pkl.gz``. Override them with subcommand flags as
needed.

The query artifact is a gzipped stream of pickled plain Python records (bytes
are kept as bytes). It is trusted local output, not a format for loading
untrusted files or preserving compatibility across script edits. Use ``show``
to inspect malformed cases and print exact server bytes as Python literals for
offline tests.

Agents should run only offline commands locally unless explicitly told
otherwise, leave the generated artifacts untracked, and use ``report`` plus ``show`` to
reproduce malformed responses without network access.
"""

from __future__ import annotations
