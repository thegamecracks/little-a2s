# Release

Cut releases with `uv run scripts/release.py <version>`, where `<version>` is
`major`, `minor`, `patch`, or an explicit PEP 440 version. The working tree must
be clean.

The script uses `uv version` to bump `pyproject.toml` and `uv.lock`, updates the
`[Unreleased]` heading and comparison links in `CHANGELOG.md`, then commits
`build: bump version to <version>` and tags `v<version>`.

Push the branch and tag to trigger `.github/workflows/release.yml`, which builds
and smoke-tests the wheel and source distribution, validates the tagged release
entry with `parse-changelog`, publishes to PyPI, and creates the GitHub release
from `CHANGELOG.md`.

See [tooling](tooling.md) for the `parse-changelog` documentation link.
