# AGENTS.md

## Tooling references

When configuring or troubleshooting Python tooling, read the
[Ruff](https://docs.astral.sh/ruff/llms.txt),
[ty](https://docs.astral.sh/ty/llms.txt), or
[uv](https://docs.astral.sh/uv/llms.txt) docs. When configuring or
troubleshooting Markdown, link, or hook tooling, read the
[rumdl](https://rumdl.dev/global-settings/),
[lychee](https://lychee.cli.rs/guides/config/), or
[prek](https://prek.j178.dev/llms.txt) docs.

## Workflow

When making user-visible changes, add an entry under `[Unreleased]` in
`CHANGELOG.md`.

When finishing any change, stage new files before running pre-commit hooks, then
run `prek run -q --all-files`. If hooks modify files, run it again, then stage
all changes before committing. When finishing a Python change, also run
`uv run pytest -q --tb=short`.

## Specification conformance tests

Load the `testing` skill before writing or changing tests. Conformance tests
live under `tests/spec/` and assert `spec/` rather than current behavior. They
must not be weakened with `xfail`, `skip`, or implementation-conditional
assertions, and they must not assert any outcome for `UNSPEC-*` entries.

Tests use only these public seams:

| Seam | Catches | Misses |
| --- | --- | --- |
| Public package exports, value objects, enums, errors, utilities | API surface, dataclass semantics, enum values, exception hierarchy, utility functions | wire parsing, protocol and client behavior |
| `Reader` and direct parser seams (`ClientEvent*.from_reader`, nested helpers, `Arma3Rules.from_rules`, `Arma3Difficulty.from_int`) | byte layouts, truncation, trailing data, malformed fields, Arma 3 decoding | multipart framing, protocol state, sockets |
| Sans-I/O protocol and `MultiPartResponse` (`receive_datagram`, `events_received`, packet builders, `invalidate_response`, `add`/`assemble`) | framing, multipart assembly, challenges, atomicity, event queueing, compression validation | client queueing, socket and loop lifecycle |
| Sync clients (`A2S`, `A2SGoldsource`, constructors, context manager, request methods) through real loopback UDP | socket ownership, address identity, retry limits, dropped datagrams, timeouts, per-address state | async concurrency and loop affinity |
| Async clients (`AsyncA2S`, `AsyncA2SGoldsource`, public callbacks, connector, constructors) through loopback and/or a public transport stub | lifecycle, loop affinity, transport loss, concurrent and queued requests, cancellation, malformed-datagram fanout | sync socket behavior |
| CLI callable (`little_a2s.cli.main`) in-process with `capsys`, `caplog`, loopback UDP, and the client factory seam | argument validation, return codes, JSON schema, text escaping, strict and non-strict behavior, logging verbosity, resolution options | `python -m` wiring, process-level exit codes |
| CLI module entrypoint (`python -m little_a2s`) as a subprocess against loopback UDP | module wiring, process exit codes, stdout/stderr behavior | exhaustive CLI behavior |
| Traceability meta-test over `spec/` and `tests/spec/` | missing or unknown requirement citations and forbidden UNSPEC assertions | runtime behavior |

Test constraints:

- Exercise only public API and documented parser seams; do not import private
  modules, touch private attributes, or monkeypatch internal symbols.
- Use loopback UDP by default for network behavior. A minimal transport stub may
  be passed through the public connector or `connection_made()` seam where
  loopback cannot trigger transport-loss behavior deterministically. Only the
  stdlib resolver boundary may be patched for `from_addr()` resolution tests.
- Never contact external hosts or use fixed ports.
- Each test that covers a requirement cites it in a docstring tag like
  `Requirement: WIRE-017, WIRE-018`. The meta-test enforces full normative
  coverage and forbids unknown or `UNSPEC` citations.
- Keep conformance modules self-contained under `tests/spec/`; do not import
  `tests/constants.py` or share a mutable `conftest.py` across parallel work.
- Do not modify `src/`, `spec/`, legacy tests, CI config, or `pyproject.toml` to
  make conformance tests pass.
- Async tests rely on `asyncio_mode = "auto"`; do not add explicit asyncio
  markers.
