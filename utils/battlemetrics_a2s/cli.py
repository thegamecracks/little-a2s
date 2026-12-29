"""Command-line interface for the BattleMetrics A2S utility."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from .analysis import (
    build_clusters,
    case_rows,
    cluster_to_dict,
    find_cluster,
    fixture_text,
    format_cluster_summary,
    load_case_rows,
    validate_case_rows,
    write_case_rows,
)
from .artifact import load_query_records
from .constants import (
    DEFAULT_QUERIES_PATH,
    DEFAULT_SERVERS_PATH,
    REQUEST_NAMES,
)
from .extract import run_extract
from .query import run_query
from .reporting import run_report, run_show_list, run_show_record


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Extract BattleMetrics A2S servers, query them with little-a2s, "
            "and report malformed responses."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract_parser = subparsers.add_parser(
        "extract",
        help="Extract top servers and game mappings from BattleMetrics.",
    )
    extract_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_SERVERS_PATH,
        help=f"Server mapping output path (default: {DEFAULT_SERVERS_PATH})",
    )

    query_parser = subparsers.add_parser(
        "query",
        help="Query servers and save responses (run on a VPS).",
    )
    query_parser.add_argument(
        "--servers",
        type=Path,
        default=DEFAULT_SERVERS_PATH,
        help=f"Server mapping input path (default: {DEFAULT_SERVERS_PATH})",
    )
    query_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_QUERIES_PATH,
        help=f"Query artifact output path (default: {DEFAULT_QUERIES_PATH})",
    )
    query_parser.add_argument(
        "--capture-all",
        action="store_true",
        help="Store raw wire datagrams for successful requests too.",
    )

    report_parser = subparsers.add_parser(
        "report",
        help="Summarize query results and malformed categories.",
    )
    report_parser.add_argument(
        "--queries",
        type=Path,
        default=DEFAULT_QUERIES_PATH,
        help=f"Query artifact input path (default: {DEFAULT_QUERIES_PATH})",
    )

    show_parser = subparsers.add_parser(
        "show",
        help="List malformed records or print a server's wire bytes.",
    )
    show_parser.add_argument(
        "server_id",
        nargs="?",
        help="BattleMetrics server id to inspect.",
    )
    show_parser.add_argument(
        "--queries",
        type=Path,
        default=DEFAULT_QUERIES_PATH,
        help=f"Query artifact input path (default: {DEFAULT_QUERIES_PATH})",
    )
    show_parser.add_argument(
        "--list",
        action="store_true",
        dest="list_records",
        help="List matching malformed records instead of printing bytes.",
    )
    show_parser.add_argument(
        "--game",
        help="Filter or disambiguate by BattleMetrics game id.",
    )
    show_parser.add_argument(
        "--request",
        choices=REQUEST_NAMES,
        help="Filter by A2S request type.",
    )
    show_parser.add_argument(
        "--error-type",
        help="Filter listed malformed records by exception type name.",
    )

    clusters_parser = subparsers.add_parser(
        "clusters",
        help="Group malformed responses by structural wire signature.",
    )
    clusters_parser.add_argument(
        "--queries",
        type=Path,
        default=DEFAULT_QUERIES_PATH,
        help=f"Query artifact input path (default: {DEFAULT_QUERIES_PATH})",
    )
    clusters_parser.add_argument(
        "--game",
        help="Filter displayed clusters by BattleMetrics game id.",
    )
    clusters_parser.add_argument(
        "--request",
        choices=REQUEST_NAMES,
        help="Filter displayed clusters by A2S request type.",
    )
    clusters_parser.add_argument(
        "--error-type",
        help="Filter displayed clusters by exception type name.",
    )
    clusters_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format for cluster listing (default: text).",
    )
    clusters_parser.add_argument(
        "--write-cases",
        type=Path,
        help="Write skeleton case sidecar JSONL for all malformed cases.",
    )

    export_parser = subparsers.add_parser(
        "export-fixture",
        help="Print a cluster's representative wire transcript.",
    )
    export_parser.add_argument("cluster_id", help="Cluster id to export.")
    export_parser.add_argument(
        "--queries",
        type=Path,
        default=DEFAULT_QUERIES_PATH,
        help=f"Query artifact input path (default: {DEFAULT_QUERIES_PATH})",
    )

    validate_parser = subparsers.add_parser(
        "validate-cases",
        help="Validate that a case sidecar covers malformed artifact records.",
    )
    validate_parser.add_argument("cases", type=Path, help="Case sidecar JSONL path.")
    validate_parser.add_argument(
        "--queries",
        type=Path,
        default=DEFAULT_QUERIES_PATH,
        help=f"Query artifact input path (default: {DEFAULT_QUERIES_PATH})",
    )
    validate_parser.add_argument(
        "--require-taxonomy",
        action="store_true",
        help="Fail unless every case has a valid taxonomy value.",
    )

    return parser


def _run_clusters(  # noqa: PLR0913
    queries_path: Path,
    *,
    game: str | None,
    request: str | None,
    error_type: str | None,
    output_format: str,
    write_cases: Path | None,
) -> None:
    """List structural clusters and optionally write the full case sidecar."""
    records = load_query_records(queries_path)
    clusters = build_clusters(records)
    if write_cases is not None:
        write_case_rows(write_cases, case_rows(clusters))
        case_count = sum(len(cluster.members) for cluster in clusters)
        print(f"Wrote {case_count} cases to {write_cases}", file=sys.stderr)

    selected = [
        cluster
        for cluster in clusters
        if (game is None or cluster.game == game)
        and (request is None or cluster.request == request)
        and (error_type is None or cluster.error_type == error_type)
    ]
    if output_format == "json":
        print(json.dumps([cluster_to_dict(cluster) for cluster in selected], indent=2))
    else:
        print(format_cluster_summary(selected))


def _run_export_fixture(queries_path: Path, cluster_id: str) -> None:
    """Print the representative wire transcript for one cluster."""
    clusters = build_clusters(load_query_records(queries_path))
    print(fixture_text(find_cluster(clusters, cluster_id)))


def _run_validate_cases(
    queries_path: Path,
    cases_path: Path,
    *,
    require_taxonomy: bool,
) -> None:
    """Validate a case sidecar against all malformed artifact records."""
    clusters = build_clusters(load_query_records(queries_path))
    rows = load_case_rows(cases_path)
    errors = validate_case_rows(clusters, rows, require_taxonomy=require_taxonomy)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        raise SystemExit(1)

    print(f"Validated {len(rows)} cases across {len(clusters)} clusters.")


def main() -> None:  # noqa: C901
    """Run the selected subcommand."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
        stream=sys.stderr,
    )
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "extract":
        run_extract(args.output)
    elif args.command == "query":
        asyncio.run(run_query(args.servers, args.output, capture_all=args.capture_all))
    elif args.command == "report":
        run_report(args.queries)
    elif args.command == "show":
        if args.list_records:
            if args.server_id is not None:
                parser.error("server_id cannot be used with --list")
            records = load_query_records(args.queries)
            run_show_list(
                records,
                game=args.game,
                request=args.request,
                error_type=args.error_type,
            )
        else:
            if not args.server_id:
                parser.error("server_id is required unless --list is used")
            if args.error_type is not None:
                parser.error("--error-type requires --list")
            records = load_query_records(args.queries)
            run_show_record(
                records,
                server_id=args.server_id,
                game=args.game,
                request=args.request,
            )
    elif args.command == "clusters":
        _run_clusters(
            args.queries,
            game=args.game,
            request=args.request,
            error_type=args.error_type,
            output_format=args.format,
            write_cases=args.write_cases,
        )
    elif args.command == "export-fixture":
        _run_export_fixture(args.queries, args.cluster_id)
    elif args.command == "validate-cases":
        _run_validate_cases(
            args.queries,
            args.cases,
            require_taxonomy=args.require_taxonomy,
        )
