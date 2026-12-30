# Workflow

When making user-visible changes, add an entry under `[Unreleased]` in
`CHANGELOG.md`.

When finishing a Python change, run `uv run pytest -q --tb=short`. The installed
pre-commit hooks already run during commit, so there is no need to run `prek`
separately before committing. If hooks modify files during the commit, stage
those changes and retry the commit.
