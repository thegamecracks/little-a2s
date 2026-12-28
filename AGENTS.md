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
