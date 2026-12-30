"""Check Python code blocks in reStructuredText files for syntax errors."""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path

DIRECTIVE_RE = re.compile(r"^(?P<indent>[ \t]*)\.\.\s+code-block::\s+python\s*$")


def collect_body(
    lines: Sequence[str],
    start: int,
    base_indent: int,
) -> tuple[list[str], int]:
    """Collect an indented directive body and return it with the next line index."""
    body: list[str] = []
    end = start + 1
    while end < len(lines):
        line = lines[end]
        if line.strip() and len(line) - len(line.lstrip()) <= base_indent:
            break

        body.append(line if line.strip() else "")
        end += 1

    while body and not body[-1].strip():
        body.pop()

    return body, end


def skip_directive_options(body: Sequence[str]) -> int:
    """Return the index of the first line of code after directive options."""
    offset = 0
    while offset < len(body):
        stripped = body[offset].strip()
        if stripped and not stripped.startswith(":"):
            break

        offset += 1

    return offset


def iter_python_blocks(lines: Sequence[str]) -> Iterator[tuple[int, str]]:
    """Yield the starting line number and source for each Python code block."""
    index = 0
    while index < len(lines):
        match = DIRECTIVE_RE.match(lines[index])
        if match is None:
            index += 1
            continue

        body, end = collect_body(lines, index, len(match.group("indent")))
        offset = skip_directive_options(body)
        code_lines = body[offset:]
        if code_lines:
            code_indent = min(len(line) - len(line.lstrip()) for line in code_lines if line.strip())
            code = "\n".join(line[code_indent:] if line.strip() else "" for line in code_lines)
            yield index + offset + 2, code

        index = end


def check_file(path: Path) -> int:
    """Check one file and return its number of syntax errors."""
    lines = path.read_text(encoding="utf-8").splitlines()
    errors = 0
    for start_line, code in iter_python_blocks(lines):
        try:
            ast.parse(code, filename=str(path))
        except SyntaxError as error:
            line = start_line + (error.lineno or 1) - 1
            message = error.msg or str(error)
            print(
                f"{path}:{line}: invalid Python in code block: {message}",
                file=sys.stderr,
            )
            errors += 1

    return errors


def main(argv: Sequence[str] | None = None) -> int:
    """Run the Python code block check for the given files or all docs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="reStructuredText files to check (default: all docs/**/*.rst)",
    )
    args = parser.parse_args(argv)
    paths = args.paths or sorted(Path("docs").rglob("*.rst"))

    errors = 0
    for path in paths:
        errors += check_file(path)

    return int(errors > 0)


if __name__ == "__main__":
    raise SystemExit(main())
