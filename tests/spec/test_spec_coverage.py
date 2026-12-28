"""Verify that the conformance suite cites every normative requirement."""

from __future__ import annotations

import ast
import re
from pathlib import Path

SPEC_DIR = Path(__file__).resolve().parents[2] / "spec"
TEST_DIR = Path(__file__).resolve().parent

NORMATIVE_SPECS = [
    "README.md",
    "wire-format.md",
    "sans-io.md",
    "sync-client.md",
    "async-client.md",
    "arma3-rules.md",
    "cli.md",
]

REQUIREMENT_DEFINITION_RE = re.compile(r"\*\*([A-Z]+-\d{3}):\*\*")
REQUIREMENT_ID_RE = re.compile(r"\b[A-Z]+-\d{3}\b")
REQUIREMENT_TAG_RE = re.compile(r"Requirement:\s*(.+)")


def _normative_requirement_ids() -> set[str]:
    ids: set[str] = set()
    for name in NORMATIVE_SPECS:
        text = (SPEC_DIR / name).read_text(encoding="utf-8")
        ids.update(REQUIREMENT_DEFINITION_RE.findall(text))
    return ids


def _cited_requirement_ids() -> dict[str, set[str]]:
    cited: dict[str, set[str]] = {}
    for path in sorted(TEST_DIR.rglob("test_*.py")):
        if path.name == "test_spec_coverage.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found: set[str] = set()
        for node in ast.walk(tree):
            if not isinstance(
                node,
                ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
            ):
                continue
            docstring = ast.get_docstring(node)
            if docstring is None:
                continue
            for line in docstring.splitlines():
                match = REQUIREMENT_TAG_RE.search(line)
                if match is None:
                    continue
                found.update(REQUIREMENT_ID_RE.findall(match.group(1)))
        if found:
            cited[path.relative_to(TEST_DIR).as_posix()] = found
    return cited


def test_every_normative_requirement_is_cited() -> None:
    """Every normative requirement ID has at least one conformance test."""
    normative = _normative_requirement_ids()
    cited = set().union(*_cited_requirement_ids().values(), set())
    missing = sorted(normative - cited)

    assert normative, "No requirement definitions were found in spec/"
    assert not missing, f"Uncited normative requirements: {', '.join(missing)}"


def test_no_unknown_or_unspec_requirement_is_cited() -> None:
    """Tests cite only known normative requirement IDs, never UNSPEC entries."""
    normative = _normative_requirement_ids()
    cited_by_file = _cited_requirement_ids()

    unknown = {
        path: sorted(ids - normative) for path, ids in cited_by_file.items() if ids - normative
    }
    unspec = {
        path: sorted(req_id for req_id in ids if req_id.startswith("UNSPEC-"))
        for path, ids in cited_by_file.items()
        if any(req_id.startswith("UNSPEC-") for req_id in ids)
    }

    assert not unknown, f"Unknown requirement citations: {unknown}"
    assert not unspec, f"UNSPEC citations are forbidden: {unspec}"
