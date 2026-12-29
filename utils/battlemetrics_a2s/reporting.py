"""Report malformed query summaries and inspect captured wire bytes."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .artifact import is_malformed_query, iter_malformed, load_query_records
from .constants import OUTCOME_ORDER, QueryResult, ServerQueryRecord


def run_report(queries_path: Path) -> None:  # noqa: PLR0915
    """Summarize query outcomes and malformed categories."""
    records = load_query_records(queries_path)
    by_game: dict[str, Counter[str]] = defaultdict(Counter)
    totals: Counter[str] = Counter()
    malformed_requests: Counter[str] = Counter()
    malformed_errors: Counter[str] = Counter()
    server_count = 0
    query_count = 0
    start_failures = 0
    malformed_count = 0

    for record in records:
        server_count += 1
        game_id = record["game"]
        start_error = record["start_error"]
        if start_error is not None:
            outcome = start_error["outcome"]
            by_game[game_id][outcome] += 1
            totals[outcome] += 1
            start_failures += 1

        for query in record["queries"]:
            query_count += 1
            outcome = query["outcome"]
            by_game[game_id][outcome] += 1
            totals[outcome] += 1
            if is_malformed_query(query):
                malformed_count += 1
                malformed_requests[query["request"]] += 1
                error_key = query["error_type"] or "unknown"
                stage = query["error_stage"]
                if stage and stage != "a2s":
                    error_key = f"{stage}:{error_key}"
                malformed_errors[error_key] += 1

    print(f"Query artifact: {queries_path}")
    print(f"Servers: {server_count} ({start_failures} connection failures)")
    print(f"Requests: {query_count}")
    print()
    print("Summary by game and outcome:")
    header = f"{'game':<16} " + " ".join(f"{outcome:>15}" for outcome in OUTCOME_ORDER)
    print(header)
    print("-" * len(header))
    for game_id in sorted(by_game):
        counts = by_game[game_id]
        row = f"{game_id:<16} " + " ".join(
            f"{counts.get(outcome, 0):>15}" for outcome in OUTCOME_ORDER
        )
        print(row)
    total_row = f"{'TOTAL':<16} " + " ".join(
        f"{totals.get(outcome, 0):>15}" for outcome in OUTCOME_ORDER
    )
    print("-" * len(header))
    print(total_row)
    print()
    print(f"Malformed cases: {malformed_count}")
    if malformed_count:
        print("Malformed by request:")
        for request_name, count in sorted(malformed_requests.items()):
            print(f"  {request_name}: {count}")
        print("Malformed by error:")
        for error_name, count in malformed_errors.most_common():
            print(f"  {error_name}: {count}")


def format_byte_literal(data: bytes) -> list[str]:
    """Split bytes into chunked Python bytes literal lines."""
    escaped = "".join(f"\\x{byte:02x}" for byte in data)
    if not escaped:
        return ['b""']

    chunk_size = 18 * 4
    return [
        f'b"{escaped[index : index + chunk_size]}"' for index in range(0, len(escaped), chunk_size)
    ]


def format_wire_literal(wire: list[tuple[str, bytes]] | None) -> str:
    """Render a wire log as a pasteable Python list literal."""
    if wire is None:
        return "wire = None"

    lines = ["wire = ["]
    for direction, data in wire:
        lines.append("    (")
        lines.append(f'        "{direction}",')
        chunks = format_byte_literal(data)
        for index, chunk in enumerate(chunks):
            suffix = "," if index == len(chunks) - 1 else ""
            lines.append(f"        {chunk}{suffix}")
        lines.append("    ),")
    lines.append("]")

    return "\n".join(lines)


def format_query_wire(record: ServerQueryRecord, query: QueryResult) -> str:
    """Format metadata and wire bytes for one query result."""
    lines = [
        f"# game={record['game']} game_name={record['game_name']!r} dialect={record['dialect']}",
        f"# server_id={record['server_id']} server_name={record['server_name']!r}",
        f"# address={record['ip']}:{record['port']} game_port={record['game_port']}",
        f"# request={query['request']} outcome={query['outcome']} elapsed={query['elapsed']}",
    ]
    if query["error_type"] is not None:
        lines.append(
            f"# error_stage={query['error_stage']} "
            f"error={query['error_type']}: {query['error_message']}",
        )
    if query["error_details"]:
        lines.append(f"# error_details={query['error_details']!r}")
    if query["wire"] is None:
        lines.append("# wire not captured; rerun query with --capture-all")

    lines.append(format_wire_literal(query["wire"]))

    return "\n".join(lines)


def run_show_list(
    records: list[ServerQueryRecord],
    *,
    game: str | None,
    request: str | None,
    error_type: str | None,
) -> None:
    """List malformed cases compactly with optional filters."""
    matches = [
        (record, query)
        for record, query in iter_malformed(records)
        if (game is None or record["game"] == game)
        and (request is None or query["request"] == request)
        and (error_type is None or query["error_type"] == error_type)
    ]
    if not matches:
        raise SystemExit("No matching malformed records")  # noqa: TRY003

    matches.sort(key=lambda pair: (pair[0]["game"], pair[0]["server_id"], pair[1]["request"]))
    header = (
        f"{'game':<12} {'server_id':<10} {'address':<24} {'request':<8} "
        f"{'error_stage':<12} {'error_type':<28} error_message"
    )
    print(header)
    print("-" * len(header))
    for record, query in matches:
        address = f"{record['ip']}:{record['port']}"
        stage = query["error_stage"] or "-"
        err = query["error_type"] or "-"
        message = query["error_message"] or ""
        print(
            f"{record['game']:<12} {record['server_id']:<10} {address:<24} "
            f"{query['request']:<8} {stage:<12} {err:<28} {message}",
        )


def run_show_record(
    records: list[ServerQueryRecord],
    *,
    server_id: str,
    game: str | None,
    request: str | None,
) -> None:
    """Print pasteable wire bytes for matching server query records."""
    blocks: list[str] = []
    for record in records:
        if record["server_id"] != server_id:
            continue
        if game is not None and record["game"] != game:
            continue

        start_error = record["start_error"]
        if start_error is not None and request is None:
            blocks.append(
                f"# game={record['game']} server_id={server_id} "
                f"start_error={start_error['error_type']}: "
                f"{start_error['error_message']}",
            )
        for query in record["queries"]:
            if request is not None and query["request"] != request:
                continue

            blocks.append(format_query_wire(record, query))

    if not blocks:
        raise SystemExit(f"No matching queries for server {server_id}")  # noqa: TRY003

    print("\n\n".join(blocks))
