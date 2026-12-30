# Release

Cut releases with `just release <version>`, where `<version>` is `major`,
`minor`, `patch`, or an explicit version. The working tree must be clean and the
`changelog` CLI from `keep-a-changelog` must be installed.

The recipe uses `uv version` to bump `pyproject.toml` and `uv.lock`, updates
`CHANGELOG.md` with the `changelog` CLI, then commits
`build: bump version to <version>` and tags `v<version>`.

Push the branch and tag to trigger `.github/workflows/release.yml`, which builds
and smoke-tests the wheel and source distribution, validates the tagged release
entry with `parse-changelog`, publishes to PyPI, and creates the GitHub release
from `CHANGELOG.md`.

See [tooling](tooling.md) for the `just`, `keep-a-changelog`, and
`parse-changelog` documentation links.
