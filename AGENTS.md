# AGENTS.md

## Tooling references

When configuring linting, type checking, environments, or typing backports, read
the [Ruff](https://docs.astral.sh/ruff/llms.txt),
[ty](https://docs.astral.sh/ty/llms.txt),
[uv](https://docs.astral.sh/uv/llms.txt), or
[typing-extensions](https://typing-extensions.readthedocs.io/en/latest/)
docs.

When configuring async tests, coverage, or parallel test runs, read the
[pytest-asyncio](https://pytest-asyncio.readthedocs.io/en/latest/),
[pytest-cov](https://pytest-cov.readthedocs.io/en/latest/),
[pytest-xdist](https://pytest-xdist.readthedocs.io/en/latest/), or
[coverage.py](https://coverage.readthedocs.io/en/latest/) docs.

When configuring docs builds, autodoc output, the HTML theme, or agent-readable
docs, read the [Sphinx](https://www.sphinx-doc.org/en/master/),
[sphinx-autodoc-typehints](https://sphinx-autodoc-typehints.readthedocs.io/en/stable/),
[sphinx-book-theme](https://sphinx-book-theme.readthedocs.io/en/stable/),
[sphinx-llm](https://sphinx-llm.readthedocs.io/en/latest/index.md), or
[Read the Docs config](https://docs.readthedocs.io/en/stable/config-file/v2.html)
docs.

When configuring Markdown, link checking, or commit hooks, read the
[rumdl](https://rumdl.dev/global-settings/),
[lychee](https://lychee.cli.rs/guides/config/),
[prek](https://prek.j178.dev/llms.txt), or
[conventional-pre-commit](https://github.com/compilerla/conventional-pre-commit)
docs.

When editing Justfile recipes or release and changelog automation, read the
[just](https://just.systems/man/en/),
[keep-a-changelog](https://github.com/oscarotero/keep-a-changelog), or
[parse-changelog](https://github.com/taiki-e/parse-changelog) docs.

When editing GitHub Actions security or Dependabot update policy, read the
[zizmor](https://woodruffw.github.io/zizmor/) or
[Dependabot options](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference)
docs.

## Workflow

When making user-visible changes, add an entry under `[Unreleased]` in
`CHANGELOG.md`.

When finishing any change, stage new files before running pre-commit hooks, then
run `prek run -q --all-files`. If hooks modify files, run it again, then stage
all changes before committing. When finishing a Python change, also run
`uv run pytest -q --tb=short`.

## Tests

Load the `testing` skill before writing or changing tests. Current tests live
under `tests/`, and older regression tests live under `tests/legacy/`. Both
suites run by default and must pass.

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

Test constraints:

- Exercise only public API and documented parser seams; do not import private
  modules, touch private attributes, or monkeypatch internal symbols.
- Use loopback UDP by default for network behavior. A minimal transport stub may
  be passed through the public connector or `connection_made()` seam where
  loopback cannot trigger transport-loss behavior deterministically. Only the
  stdlib resolver boundary may be patched for `from_addr()` resolution tests.
- Never contact external hosts or use fixed ports.
- Keep new tests self-contained under `tests/`; do not share mutable fixtures or
  a `conftest.py` across parallel work.
- Async tests rely on `asyncio_mode = "auto"`; do not add explicit asyncio
  markers.
