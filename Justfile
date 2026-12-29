# Show available recipes.
_default:
    @just --list

# Cut a new release with an explicit version or major/minor/patch bump.
release version:
    #!/usr/bin/env bash
    set -euo pipefail
    version="{{version}}"

    if ! command -v changelog >/dev/null; then
        echo "error: the keep-a-changelog CLI is required (npm install -g keep-a-changelog)" >&2
        exit 1
    fi
    if [[ -n "$(git status --porcelain)" ]]; then
        echo "error: working tree must be clean before cutting a release" >&2
        exit 1
    fi

    case "$version" in
        major|minor|patch)
            next_version="$(uv version --bump "$version" --dry-run --short)"
            version_args=(--bump "$version")
            ;;
        *)
            next_version="$(uv version "$version" --dry-run --short)"
            version_args=("$version")
            ;;
    esac

    tag="v$next_version"
    if git rev-parse --verify --quiet "refs/tags/$tag" >/dev/null; then
        echo "error: tag $tag already exists" >&2
        exit 1
    fi

    uv version "${version_args[@]}"
    changelog --format markdownlint --release --version "$next_version"
    changelog --format markdownlint --create none

    git add pyproject.toml uv.lock CHANGELOG.md
    git commit -m "build: bump version to $next_version"
    git tag "$tag"

    printf '\nRelease %s is committed and tagged. Push it with:\n\n' "$tag"
    printf '  git push\n  git push --tags\n'
