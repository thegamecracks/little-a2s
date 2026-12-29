"""Command-line interface for the BattleMetrics A2S utility."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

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

    return parser


def main() -> None:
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
