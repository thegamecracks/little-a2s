"""Cluster malformed responses and validate wiki case inventories."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from .artifact import iter_malformed
from .constants import QueryResult, ServerQueryRecord
from .reporting import format_query_wire

TAXONOMY_VALUES = frozenset(
    {"game-specific", "little-a2s-gap", "malformed", "unknown"},
)


@dataclasses.dataclass(frozen=True, kw_only=True, slots=True)
class MalformedCluster:
    """A structural cluster of malformed response cases."""

    cluster_id: str
    fingerprint: str
    game: str
    game_name: str
    request: str
    error_type: str
    normalized_error: str
    signature: tuple[str, ...]
    members: tuple[tuple[ServerQueryRecord, QueryResult], ...]

    @property
    def representative(self) -> tuple[ServerQueryRecord, QueryResult]:
        """Return the deterministic representative case for this cluster."""
        return self.members[0]


def malformed_cases(
    records: Iterable[ServerQueryRecord],
) -> Iterator[tuple[ServerQueryRecord, QueryResult]]:
    """Yield every malformed server/query pair from the artifact."""
    for record in records:
        yield from iter_malformed([record])


def case_id(record: ServerQueryRecord, query: QueryResult) -> str:
    """Return the stable identifier for one malformed request case."""
    return f"{record['game']}/{record['server_id']}/{query['request']}"


def normalize_error_message(message: str) -> str:
    """Normalize volatile numbers in an error message for signatures."""
    normalized = re.sub(r"0x[0-9A-Fa-f]+", "<hex>", message)
    return re.sub(r"\b\d+\b", "<n>", normalized)


def _multipart_part_shape(part: bytes, current: int) -> tuple[str, str]:
    prefix = "ffffffff" if part.startswith(b"\xff\xff\xff\xff") else "none"
    payload = part[4:] if prefix != "none" else part
    selector = f"{payload[0]:02x}" if current == 0 and payload else "none"
    return prefix, selector


def _received_datagram_shape(  # noqa: PLR0911
    dialect: str,
    data: bytes,
) -> tuple[str, ...] | tuple[int, str, str] | None:
    """Summarize one received datagram, returning multipart metadata separately."""
    if len(data) < 4:
        return (f"short(len={len(data)},hex={data.hex()})",)

    head = data[:4]
    body = data[4:]
    if head == b"\xfe\xff\xff\xff":
        if dialect == "goldsource":
            if len(body) < 5:
                return (f"short-multi(len={len(data)})",)
            number = body[4]
            current = number >> 4
            part = body[5:]
        else:
            if len(body) < 8:
                return (f"short-multi(len={len(data)})",)
            current = body[5]
            part = body[8:]

        prefix, selector = _multipart_part_shape(part, current)
        return current, prefix, selector
    if head == b"\xff\xff\xff\xff":
        if len(data) == 9 and body[:1] == b"\x41":
            return None

        selector = f"{body[0]:02x}" if body else "none"
        return (f"simple(selector={selector})",)
    return (f"header={head.hex()}",)


def response_signature(record: ServerQueryRecord, query: QueryResult) -> tuple[str, ...]:
    """Summarize the structural shape of malformed received responses.

    Challenge preludes are ignored because they vary by server state and are
    not part of the defect. Multipart continuations are collapsed so payload
    size and part count do not split the same wire-layout pattern.
    """
    dialect = record["dialect"]
    parts: list[tuple[int, str, str]] = []
    shapes: list[str] = []

    for direction, data in query["wire"] or []:
        if direction != "received":
            continue

        shape = _received_datagram_shape(dialect, data)
        if shape is None:
            continue
        if isinstance(shape[0], int):
            parts.append(shape)  # type: ignore[arg-type]
        else:
            shapes.extend(shape)  # type: ignore[arg-type]

    if parts:
        first_parts = [part for part in parts if part[0] == 0]
        if first_parts:
            _, prefix, selector = first_parts[0]
            shapes.append(
                f"multi-major(prefix={prefix},selector={selector},"
                f"parts={'multi' if len(parts) > 1 else 1})",
            )
        else:
            shapes.append(
                f"multi-major(part0=absent,parts={'multi' if len(parts) > 1 else 1})",
            )

    return tuple(shapes)


def case_fingerprint(
    record: ServerQueryRecord,
    query: QueryResult,
) -> tuple[str, tuple[str, ...], str]:
    """Return the structural fingerprint, signature, and normalized error."""
    signature = response_signature(record, query)
    normalized_error = normalize_error_message(query["error_message"] or "")
    payload = {
        "error_type": query["error_type"],
        "error": normalized_error,
        "responses": signature,
    }
    encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    fingerprint = hashlib.sha256(encoded.encode()).hexdigest()[:10]
    return fingerprint, signature, normalized_error


def build_clusters(records: Iterable[ServerQueryRecord]) -> list[MalformedCluster]:
    """Group malformed cases into deterministic wire-signature clusters."""
    grouped: dict[
        tuple[str, str, str],
        list[tuple[ServerQueryRecord, QueryResult]],
    ] = defaultdict(list)
    metadata: dict[tuple[str, str, str], tuple[tuple[str, ...], str]] = {}

    for record, query in malformed_cases(records):
        fingerprint, signature, normalized_error = case_fingerprint(record, query)
        key = (record["game"], query["request"], fingerprint)
        grouped[key].append((record, query))
        metadata[key] = (signature, normalized_error)

    counters: Counter[tuple[str, str]] = Counter()
    clusters: list[MalformedCluster] = []
    for key in sorted(grouped):
        game, request, fingerprint = key
        counters[game, request] += 1
        sequence = counters[game, request]
        members = tuple(
            sorted(
                grouped[key],
                key=lambda pair: (pair[0]["server_id"], pair[1]["request"]),
            ),
        )
        signature, normalized_error = metadata[key]
        first_record, first_query = members[0]
        clusters.append(
            MalformedCluster(
                cluster_id=f"{game}/{request}/{sequence:03d}",
                fingerprint=fingerprint,
                game=game,
                game_name=first_record["game_name"],
                request=request,
                error_type=first_query["error_type"] or "unknown",
                normalized_error=normalized_error,
                signature=signature,
                members=members,
            ),
        )

    return clusters


def cluster_to_dict(cluster: MalformedCluster) -> dict[str, Any]:
    """Serialize a cluster to a JSON-compatible dictionary."""
    representative, representative_query = cluster.representative
    return {
        "cluster_id": cluster.cluster_id,
        "fingerprint": cluster.fingerprint,
        "game": cluster.game,
        "game_name": cluster.game_name,
        "request": cluster.request,
        "error_type": cluster.error_type,
        "normalized_error": cluster.normalized_error,
        "signature": list(cluster.signature),
        "case_count": len(cluster.members),
        "representative": {
            "case_id": case_id(representative, representative_query),
            "server_id": representative["server_id"],
            "server_name": representative["server_name"],
            "error_message": representative_query["error_message"],
        },
        "cases": [
            {
                "case_id": case_id(record, query),
                "server_id": record["server_id"],
                "server_name": record["server_name"],
                "error_message": query["error_message"],
                "elapsed": query["elapsed"],
            }
            for record, query in cluster.members
        ],
    }


def case_rows(clusters: Iterable[MalformedCluster]) -> list[dict[str, Any]]:
    """Build one sidecar row for every malformed case."""
    rows: list[dict[str, Any]] = []
    for cluster in clusters:
        for record, query in cluster.members:
            rows.append(
                {
                    "case_id": case_id(record, query),
                    "cluster_id": cluster.cluster_id,
                    "fingerprint": cluster.fingerprint,
                    "game": cluster.game,
                    "game_name": cluster.game_name,
                    "server_id": record["server_id"],
                    "server_name": record["server_name"],
                    "request": cluster.request,
                    "error_stage": query["error_stage"],
                    "error_type": query["error_type"],
                    "error_message": query["error_message"],
                    "taxonomy": None,
                    "subclass": None,
                    "confidence": None,
                    "notes": None,
                },
            )

    rows.sort(key=lambda row: (row["game"], str(row["server_id"]), row["request"]))
    return rows


def write_case_rows(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    """Write case sidecar rows as JSON Lines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def load_case_rows(path: Path) -> list[dict[str, Any]]:
    """Read case sidecar rows from JSON Lines."""
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.strip()
            if not line:
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise SystemExit(f"Expected object in {path} at line {line_number}")  # noqa: TRY003
            rows.append(row)
    return rows


def _expected_cases(
    clusters: Iterable[MalformedCluster],
) -> dict[str, tuple[MalformedCluster, ServerQueryRecord, QueryResult]]:
    expected: dict[str, tuple[MalformedCluster, ServerQueryRecord, QueryResult]] = {}
    for cluster in clusters:
        for record, query in cluster.members:
            expected[case_id(record, query)] = (cluster, record, query)
    return expected


def _validate_case_row(
    row: dict[str, Any],
    expected: tuple[MalformedCluster, ServerQueryRecord, QueryResult],
    *,
    identifier: str,
    require_taxonomy: bool,
) -> list[str]:
    cluster, record, query = expected
    errors: list[str] = []
    checks = (
        ("cluster_id", cluster.cluster_id),
        ("fingerprint", cluster.fingerprint),
        ("game", record["game"]),
        ("server_id", record["server_id"]),
        ("request", query["request"]),
    )
    for field, value in checks:
        if row.get(field) != value:
            errors.append(f"{identifier}: {field} {row.get(field)!r} != {value!r}")
    if require_taxonomy and row.get("taxonomy") not in TAXONOMY_VALUES:
        errors.append(f"{identifier}: invalid or missing taxonomy {row.get('taxonomy')!r}")
    return errors


def validate_case_rows(
    clusters: Iterable[MalformedCluster],
    rows: Iterable[dict[str, Any]],
    *,
    require_taxonomy: bool = False,
) -> list[str]:
    """Return validation errors comparing sidecar rows to the artifact."""
    expected = _expected_cases(clusters)
    errors: list[str] = []
    seen: set[str] = set()
    for row in rows:
        identifier = row.get("case_id")
        if not isinstance(identifier, str):
            errors.append(f"Row has invalid case_id: {row!r}")
            continue
        if identifier in seen:
            errors.append(f"Duplicate case_id: {identifier}")
            continue
        seen.add(identifier)
        if identifier not in expected:
            errors.append(f"Unexpected case_id not in artifact: {identifier}")
            continue
        errors.extend(
            _validate_case_row(
                row,
                expected[identifier],
                identifier=identifier,
                require_taxonomy=require_taxonomy,
            ),
        )

    missing = sorted(set(expected) - seen)
    errors.extend(f"Missing case_id from sidecar: {identifier}" for identifier in missing)
    return errors


def format_cluster_summary(clusters: Iterable[MalformedCluster]) -> str:
    """Format a text table summarizing malformed clusters."""
    header = (
        f"{'cluster_id':<24} {'cases':>5} {'fingerprint':<10} "
        f"{'error_type':<28} {'server_id':<10} server_name"
    )
    lines = [header, "-" * 112]
    for cluster in clusters:
        record, _ = cluster.representative
        lines.append(
            f"{cluster.cluster_id:<24} {len(cluster.members):>5} "
            f"{cluster.fingerprint:<10} {cluster.error_type:<28} "
            f"{record['server_id']:<10} {record['server_name']}",
        )
    return "\n".join(lines)


def fixture_text(cluster: MalformedCluster) -> str:
    """Format the representative request transcript for a cluster fixture."""
    record, query = cluster.representative
    header = (
        f"# cluster_id={cluster.cluster_id} fingerprint={cluster.fingerprint} "
        f"cases={len(cluster.members)}"
    )
    lines = [
        header,
        "# taxonomy=<fill me> subclass=<fill me> confidence=<fill me>",
        format_query_wire(record, query),
    ]
    return "\n".join(lines)


def find_cluster(
    clusters: Iterable[MalformedCluster],
    cluster_id: str,
) -> MalformedCluster:
    """Return the cluster matching the given identifier."""
    for cluster in clusters:
        if cluster.cluster_id == cluster_id:
            return cluster
    raise SystemExit(f"No matching cluster: {cluster_id}")  # noqa: TRY003
