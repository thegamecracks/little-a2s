"""Load query artifacts and classify recorded failures."""

from __future__ import annotations

import dataclasses
import gzip
import json
import pickle
from collections.abc import Generator
from enum import Enum, IntFlag
from pathlib import Path
from typing import cast

from little_a2s import ChallengeError, PayloadError

from .constants import ErrorFields, QueryResult, ServerQueryRecord, ServerRecord


def plain_value(value: object) -> object:
    """Convert a parsed value into pickle-friendly plain Python containers."""
    if isinstance(value, bytes | str | int | float | bool) or value is None:
        return value
    if isinstance(value, Enum):
        return value.value if isinstance(value, IntFlag) else value.name
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: plain_value(getattr(value, field.name))
            for field in dataclasses.fields(value)
        }
    if isinstance(value, dict):
        return {plain_value(key): plain_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [plain_value(item) for item in value]

    return repr(value)


def error_record(error: BaseException) -> ErrorFields:
    """Create a serializable description of an exception."""
    details = {
        key: plain_value(value) for key, value in vars(error).items() if not key.startswith("_")
    }

    return {
        "error_type": type(error).__name__,
        "error_message": str(error),
        "error_details": details or None,
    }


def classify_error(error: BaseException, *, stage: str = "a2s") -> str:
    """Map an exception to a report outcome."""
    if isinstance(error, TimeoutError):
        return "timeout"
    if isinstance(error, PayloadError):
        return "malformed"
    if stage == "rules_parse":
        return "malformed"
    if isinstance(error, ChallengeError):
        return "challenge_error"
    if isinstance(error, ConnectionError | OSError):
        return "transport_error"

    return "error"


def load_servers(path: Path) -> list[ServerRecord]:
    """Read server mapping records from the JSONL artifact."""
    servers: list[ServerRecord] = []
    with path.open(encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.strip()
            if not line:
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise SystemExit(f"Invalid JSON in {path} at line {line_number}") from error  # noqa: TRY003
            if not isinstance(record, dict):
                raise SystemExit(f"Expected object in {path} at line {line_number}")  # noqa: TRY003

            servers.append(cast("ServerRecord", record))

    return servers


def load_query_records(path: Path) -> list[ServerQueryRecord]:
    """Read all pickled server records from the query artifact."""
    records: list[ServerQueryRecord] = []
    with gzip.open(path, "rb") as file:
        while True:
            try:
                record = pickle.load(file)  # noqa: S301
            except EOFError:
                break
            if not isinstance(record, dict):
                raise SystemExit(f"Unexpected record type in {path}")  # noqa: TRY003

            records.append(cast("ServerQueryRecord", record))

    return records


def is_malformed_query(record: QueryResult) -> bool:
    """Return whether a per-request record represents a malformed response."""
    return record["outcome"] == "malformed"


def iter_malformed(
    records: list[ServerQueryRecord],
) -> Generator[tuple[ServerQueryRecord, QueryResult], None, None]:
    """Yield malformed server/query record pairs."""
    for record in records:
        for query in record["queries"]:
            if is_malformed_query(query):
                yield record, query
