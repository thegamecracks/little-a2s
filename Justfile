versions := "3.11 3.12 3.13 3.14 3.15"

# Show available recipes.
_default:
    @just --list

# Remove the per-version test environments.
clean:
    rm -rf .venvs

# Build the HTML documentation with warnings as errors.
# -j auto: parallelize reading and writing across available CPUs.
# -W: turn Sphinx warnings into errors.
# --keep-going: report all warnings instead of stopping at the first.
# -b html: write the HTML builder output.
docs:
    uv run --locked sphinx-build -j auto -W --keep-going -b html docs docs/_build/html

# Run the test suite on all supported Python versions, or on one version.
test version="":
    #!/usr/bin/env bash
    set -euo pipefail

    matrix="{{version}}"
    if [[ -z "$matrix" ]]; then
        matrix="{{versions}}"
    fi

    mkdir -p .venvs

    for version in $matrix; do
        printf 'Python %s: ' "$version"
        log=".venvs/pytest-$version.log"
        if UV_PROJECT_ENVIRONMENT=".venvs/$version" uv run --quiet --python "$version" \
            pytest -q --tb=short >"$log" 2>&1; then
            echo "passed"
            rm -f "$log"
        else
            echo "failed"
            cat "$log"
            exit 1
        fi
    done
