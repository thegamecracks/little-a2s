# Workflow

When making user-visible changes, add an entry under `[Unreleased]` in
`CHANGELOG.md`.

When finishing any change, stage new files before running pre-commit hooks, then
run `prek run -q --all-files`. If hooks modify files, run it again, then stage
all changes before committing. You can skip the final `prek` run when you are
about to commit, since the installed pre-commit hooks run during commit; if they
modify files, stage those changes and retry the commit. When finishing a Python
change, also run `uv run pytest -q --tb=short`.
