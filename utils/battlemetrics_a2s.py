r"""Collect real A2S server responses from BattleMetrics for offline testing.

This utility has three stages:

1. ``extract`` queries the BattleMetrics API for up to 100 top-ranked,
   online servers per hardcoded A2S-speaking game and writes a server mapping
   artifact as JSONL.
2. ``query`` reads that mapping, queries each server with ``little-a2s`` for
   INFO, PLAYER, and RULES, and writes the results as a gzipped pickle stream.
   Arma 3 and DayZ rule payloads are also parsed with ``Arma3Rules``.
3. ``report`` reads the query artifact, prints a summary by game and outcome,
   and writes malformed cases with their exact wire payloads to JSONL.

Run ``query`` from a throwaway VPS or other machine you do not mind exposing
to third-party game servers. The script adds a random delay while holding a
global concurrency semaphore so queries are spaced out intentionally.

Typical workflow::

    export BATTLEMETRICS_API_TOKEN=...
    uv run python utils/battlemetrics_a2s.py extract
    # Copy this script and utils/artifacts/battlemetrics_servers.jsonl to a VPS.
    uv run python utils/battlemetrics_a2s.py query
    # Copy back utils/artifacts/battlemetrics_queries.pkl.gz locally.
    uv run python utils/battlemetrics_a2s.py report

Artifacts are written relative to this script in ``utils/artifacts/`` by
default: ``battlemetrics_servers.jsonl``, ``battlemetrics_queries.pkl.gz``,
and ``malformed.jsonl``. Override them with subcommand flags as needed.

The query artifact is a gzipped stream of pickled plain Python records (bytes
are kept as bytes). It is trusted local output, not a format for loading
untrusted files or preserving compatibility across script edits. Use the
malformed JSONL records to add offline tests in ``tests/`` with exact server
addresses and raw datagrams.

Agents should run only ``extract`` locally unless explicitly told otherwise,
leave the generated artifacts untracked, and use ``report`` output to reproduce
malformed responses without network access.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import gzip
import json
import logging
import os
import pickle
import secrets
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from enum import Enum, IntFlag
from pathlib import Path
from typing import Literal, Self, TypedDict, cast
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from little_a2s import (
    Arma3Rules,
    AsyncA2S,
    AsyncA2SGoldsource,
    ChallengeError,
    ClientEvent,
    ClientEventRules,
    PayloadError,
)
from little_a2s.client.types import Address

log = logging.getLogger(__name__)

DialectName = Literal["source", "goldsource"]


class ErrorFields(TypedDict):
    """Serializable fields describing an exception."""

    error_type: str
    error_message: str
    error_details: dict[str, object] | None


class StartError(ErrorFields):
    """Client startup failure recorded for a server."""

    outcome: str
    error_stage: str


class ServerRecord(TypedDict):
    """One BattleMetrics server mapping record."""

    schema_version: int
    game: str
    game_name: str
    dialect: DialectName
    server_id: str
    server_name: str
    ip: str
    port: int
    game_port: int | None
    rank: int | None
    query_status: str


class QueryResult(TypedDict):
    """One A2S request result within a server query record."""

    request: str
    outcome: str
    elapsed: float
    error_stage: str | None
    error_type: str | None
    error_message: str | None
    error_details: dict[str, object] | None
    parsed: dict[str, object] | None
    wire: list[tuple[str, bytes]] | None


class ServerQueryRecord(ServerRecord):
    """One server's query results and optional startup failure."""

    start_error: StartError | None
    queries: list[QueryResult]


class WireEntry(TypedDict):
    """One JSON-encoded datagram in a malformed fixture."""

    direction: str
    hex: str


class FixtureAddress(TypedDict):
    """Address fields in a malformed fixture."""

    ip: str
    port: int
    game_port: int | None


class MalformedFixture(TypedDict):
    """One malformed response fixture ready for offline reproduction."""

    schema_version: int
    game: str
    game_name: str
    dialect: DialectName
    server_id: str
    server_name: str
    address: FixtureAddress
    request: str
    error_stage: str | None
    error_type: str | None
    error_message: str | None
    error_details: dict[str, object] | None
    wire: list[WireEntry]


SCRIPT_DIR = Path(__file__).resolve().parent
ARTIFACT_DIR = SCRIPT_DIR / "artifacts"
DEFAULT_SERVERS_PATH = ARTIFACT_DIR / "battlemetrics_servers.jsonl"
DEFAULT_QUERIES_PATH = ARTIFACT_DIR / "battlemetrics_queries.pkl.gz"
DEFAULT_MALFORMED_PATH = ARTIFACT_DIR / "malformed.jsonl"

BATTLEMETRICS_API_BASE = "https://api.battlemetrics.com"
SCHEMA_VERSION = 1
MAX_SERVERS_PER_GAME = 100
CONCURRENCY = 10
REQUEST_TIMEOUT = 2.0
SERVER_TIMEOUT = 10.0
DELAY_RANGE = (0.5, 1.5)
REQUEST_NAMES = ("info", "players", "rules")
ARMA3_RULES_GAMES = frozenset({"arma3", "dayz"})
OUTCOME_ORDER = (
    "success",
    "timeout",
    "malformed",
    "transport_error",
    "challenge_error",
    "error",
)

# Game ids from BattleMetrics' /games endpoint that are expected to answer A2S.
# Counter-Strike uses Goldsource framing; the rest use Source framing.
GAME_DIALECTS: dict[str, tuple[str, DialectName]] = {
    "7dtd": ("7 Days to Die", "source"),
    "83": ("83", "source"),
    "ark": ("ARK: Survival Evolved", "source"),
    "arksa": ("ARK: Survival Ascended", "source"),
    "arma2": ("ArmA 2", "source"),
    "arma3": ("ArmA 3", "source"),
    "atlas": ("Atlas", "source"),
    "battalion1944": ("Battalion 1944", "source"),
    "battlebit": ("BattleBit Remastered", "source"),
    "btw": ("Beyond the Wire", "source"),
    "conanexiles": ("Conan Exiles", "source"),
    "cs": ("Counter-Strike", "goldsource"),
    "css": ("Counter-Strike: Source", "source"),
    "dayz": ("DayZ", "source"),
    "dnl": ("Dark and Light", "source"),
    "enshrouded": ("Enshrouded", "source"),
    "gmod": ("Garry's Mod", "source"),
    "hll": ("Hell Let Loose", "source"),
    "hllv": ("Hell Let Loose: Vietnam", "source"),
    "insurgency": ("Insurgency", "source"),
    "moe": ("Myth of Empires", "source"),
    "mordhau": ("MORDHAU", "source"),
    "palworld": ("Palworld", "source"),
    "pixark": ("PixARK", "source"),
    "postscriptum": ("Squad 44", "source"),
    "reforger": ("Arma Reforger", "source"),
    "rend": ("Rend", "source"),
    "renown": ("Renown", "source"),
    "rs2vietnam": ("Rising Storm 2: Vietnam", "source"),
    "rust": ("Rust", "source"),
    "sandstorm": ("Insurgency: Sandstorm", "source"),
    "scum": ("SCUM", "source"),
    "soulmask": ("Soulmask", "source"),
    "squad": ("Squad", "source"),
    "tf2": ("Team Fortress 2", "source"),
    "thefront": ("The Front", "source"),
    "unturned": ("Unturned", "source"),
    "valheim": ("Valheim", "source"),
    "vrising": ("V Rising", "source"),
    "wardogs": ("WARDOGS", "source"),
    "zomboid": ("Project Zomboid", "source"),
}


class _RecordingTransport:
    """Proxy a datagram transport while recording sent datagrams."""

    def __init__(
        self,
        transport: asyncio.DatagramTransport,
        wire: list[tuple[str, bytes]],
    ) -> None:
        """Wrap the given transport and append to the wire log."""
        self._transport = transport
        self._wire = wire

    def sendto(self, data: bytes, addr: Address | None = None) -> None:
        """Record and forward one datagram."""
        self._wire.append(("sent", bytes(data)))
        if addr is None:
            self._transport.sendto(data)
        else:
            self._transport.sendto(data, addr)

    def close(self) -> None:
        """Close the wrapped transport."""
        self._transport.close()


class _RecordingSourceClient(AsyncA2S):
    """Source-dialect client that records raw datagrams."""

    wire: list[tuple[str, bytes]]

    def __init__(
        self,
        connector: Callable[[Self], Awaitable[Address | None]],
    ) -> None:
        """Initialize recording state before the client connector."""
        self.wire = []
        super().__init__(connector)

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        """Wrap the transport passed to the client."""
        datagram_transport = cast("asyncio.DatagramTransport", transport)
        recording_transport = cast(
            "asyncio.DatagramTransport",
            _RecordingTransport(datagram_transport, self.wire),
        )
        super().connection_made(recording_transport)

    def datagram_received(self, data: bytes, addr: Address) -> None:
        """Record the datagram before handing it to the client."""
        self.wire.append(("received", bytes(data)))
        super().datagram_received(data, addr)


class _RecordingGoldsourceClient(AsyncA2SGoldsource):
    """Goldsource-dialect client that records raw datagrams."""

    wire: list[tuple[str, bytes]]

    def __init__(
        self,
        connector: Callable[[Self], Awaitable[Address | None]],
    ) -> None:
        """Initialize recording state before the client connector."""
        self.wire = []
        super().__init__(connector)

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        """Wrap the transport passed to the client."""
        datagram_transport = cast("asyncio.DatagramTransport", transport)
        recording_transport = cast(
            "asyncio.DatagramTransport",
            _RecordingTransport(datagram_transport, self.wire),
        )
        super().connection_made(recording_transport)

    def datagram_received(self, data: bytes, addr: Address) -> None:
        """Record the datagram before handing it to the client."""
        self.wire.append(("received", bytes(data)))
        super().datagram_received(data, addr)


def _plain(value: object) -> object:
    """Convert a parsed value into pickle-friendly plain Python containers."""
    if isinstance(value, bytes | str | int | float | bool) or value is None:
        return value
    if isinstance(value, Enum):
        return value.value if isinstance(value, IntFlag) else value.name
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _plain(getattr(value, field.name)) for field in dataclasses.fields(value)
        }
    if isinstance(value, dict):
        return {_plain(key): _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]

    return repr(value)


def _error_record(error: BaseException) -> ErrorFields:
    """Create a serializable description of an exception."""
    details = {key: _plain(value) for key, value in vars(error).items() if not key.startswith("_")}

    return {
        "error_type": type(error).__name__,
        "error_message": str(error),
        "error_details": details or None,
    }


def _classify_error(error: BaseException, *, stage: str = "a2s") -> str:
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


def _battlemetrics_get(
    path: str,
    params: dict[str, object],
    token: str,
) -> dict[str, object]:
    """Fetch one JSON object from the BattleMetrics API with retries."""
    url = f"{BATTLEMETRICS_API_BASE}{path}?{urlencode(params)}"
    request = Request(  # noqa: S310
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": "little-a2s-battlemetrics-utility",
        },
    )
    for attempt in range(5):
        try:
            with urlopen(request, timeout=30) as response:  # noqa: S310
                payload = json.load(response)
        except HTTPError as error:
            if error.code != 429 and not 500 <= error.code < 600:
                raise

            retry_after = error.headers.get("Retry-After")
            try:
                delay = float(retry_after) if retry_after is not None else 2.0**attempt
            except ValueError:
                delay = 2.0**attempt
            delay = min(delay, 30.0)
            log.warning(
                "BattleMetrics returned HTTP %d; retrying in %.1fs",
                error.code,
                delay,
            )
            time.sleep(delay)
            continue
        else:
            if not isinstance(payload, dict):
                raise TypeError("BattleMetrics response was not a JSON object")  # noqa: TRY003

            return payload

    raise RuntimeError(f"BattleMetrics request failed after retries: {url}")  # noqa: TRY003


def _extract_servers_for_game(
    game_id: str,
    token: str,
) -> list[ServerRecord]:
    """Fetch and filter up to 100 servers for one BattleMetrics game."""
    payload = _battlemetrics_get(
        "/servers",
        {
            "filter[game]": game_id,
            "page[size]": MAX_SERVERS_PER_GAME,
        },
        token,
    )
    data = payload.get("data")
    if not isinstance(data, list):
        raise TypeError(f"Unexpected BattleMetrics response for {game_id}")  # noqa: TRY003

    game_name, dialect = GAME_DIALECTS[game_id]
    records: list[ServerRecord] = []
    seen: set[tuple[str, int]] = set()

    for item in data:
        if not isinstance(item, dict):
            continue

        attributes = item.get("attributes")
        if not isinstance(attributes, dict):
            continue

        query_status = attributes.get("queryStatus")
        ip = attributes.get("ip")
        port_query = attributes.get("portQuery")
        port = attributes.get("port")
        if query_status != "valid":
            continue
        if not isinstance(ip, str) or not ip:
            continue
        if not isinstance(port_query, int) or port_query <= 0 or port_query > 65535:
            continue

        key = (ip, port_query)
        if key in seen:
            continue

        seen.add(key)
        records.append(
            {
                "schema_version": SCHEMA_VERSION,
                "game": game_id,
                "game_name": game_name,
                "dialect": dialect,
                "server_id": str(attributes.get("id", item.get("id", ""))),
                "server_name": str(attributes.get("name", "")),
                "ip": ip,
                "port": port_query,
                "game_port": port if isinstance(port, int) else None,
                "rank": attributes.get("rank"),
                "query_status": query_status,
            },
        )

    return records


def _run_extract(output_path: Path) -> None:
    """Extract the BattleMetrics server mapping into a JSONL artifact."""
    token = os.environ.get("BATTLEMETRICS_API_TOKEN")
    if not token:
        raise SystemExit("BATTLEMETRICS_API_TOKEN is not set")  # noqa: TRY003

    output_path.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with output_path.open("w", encoding="utf-8") as file:
        for game_id in GAME_DIALECTS:
            records = _extract_servers_for_game(game_id, token)
            for record in records:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
            file.flush()
            total += len(records)
            log.info("%s: %d servers", game_id, len(records))

    log.info("Wrote %d servers to %s", total, output_path)


def _load_servers(path: Path) -> list[ServerRecord]:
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


async def _request(
    client: _RecordingSourceClient | _RecordingGoldsourceClient,
    request_name: str,
) -> ClientEvent:
    """Send one A2S request and return its event."""
    if request_name == "info":
        return await client.info()
    if request_name == "players":
        return await client.players()
    if request_name == "rules":
        return await client.rules()

    raise ValueError(f"Unknown request: {request_name}")  # noqa: TRY003


def _summarize_event(
    event: ClientEvent,
    game_id: str,
) -> dict[str, object]:
    """Convert a parsed event, plus optional Arma 3 rules, to plain data."""
    summary: dict[str, object] = {"event": _plain(event)}
    if isinstance(event, ClientEventRules) and game_id in ARMA3_RULES_GAMES:
        parsed_rules = Arma3Rules.from_rules(event)
        summary["arma3_rules"] = _plain(parsed_rules)

    return summary


def _make_query_record(  # noqa: PLR0913
    request_name: str,
    outcome: str,
    elapsed: float,
    *,
    stage: str | None = None,
    error: BaseException | None = None,
    parsed: dict[str, object] | None = None,
    wire: list[tuple[str, bytes]] | None = None,
) -> QueryResult:
    """Build one per-request query result record."""
    record: QueryResult = {
        "request": request_name,
        "outcome": outcome,
        "elapsed": round(elapsed, 3),
        "error_stage": stage,
        "error_type": None,
        "error_message": None,
        "error_details": None,
        "parsed": parsed,
        "wire": wire,
    }
    if error is not None:
        error_fields = _error_record(error)
        record["error_type"] = error_fields["error_type"]
        record["error_message"] = error_fields["error_message"]
        record["error_details"] = error_fields["error_details"]

    return record


def _create_client(
    dialect: DialectName,
    host: str,
    port: int,
) -> _RecordingSourceClient | _RecordingGoldsourceClient:
    """Create a recording client for the given dialect."""
    if dialect == "goldsource":
        return _RecordingGoldsourceClient.from_addr(host, port)
    if dialect == "source":
        return _RecordingSourceClient.from_addr(host, port)

    raise ValueError(f"Unknown dialect: {dialect}")  # noqa: TRY003


async def _query_server(  # noqa: PLR0915
    server: ServerRecord,
    *,
    capture_all: bool,
) -> ServerQueryRecord:
    """Query one server for INFO, PLAYER, and RULES and return its record."""
    game_id = server["game"]
    game_name = server["game_name"]
    dialect = server["dialect"]
    server_id = server["server_id"]
    server_name = server["server_name"]
    host = server["ip"]
    port = server["port"]
    game_port = server["game_port"]
    base_record: ServerRecord = {
        "schema_version": SCHEMA_VERSION,
        "game": game_id,
        "game_name": game_name,
        "dialect": dialect,
        "server_id": server_id,
        "server_name": server_name,
        "ip": host,
        "port": port,
        "game_port": game_port,
        "rank": server["rank"],
        "query_status": server["query_status"],
    }

    client = _create_client(dialect, host, port)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + SERVER_TIMEOUT
    try:
        remaining = max(0.0, deadline - loop.time())
        async with asyncio.timeout(remaining):
            await client.start()
    except Exception as error:  # noqa: BLE001
        outcome = _classify_error(error, stage="client_start")
        start_error: StartError = {
            "outcome": outcome,
            "error_stage": "client_start",
            **_error_record(error),
        }
        log.debug("Client start failed for %s:%d: %s", host, port, error)

        return {**base_record, "start_error": start_error, "queries": []}

    queries: list[QueryResult] = []
    try:
        for request_name in REQUEST_NAMES:
            start_index = len(client.wire)
            started = loop.time()
            remaining = deadline - started
            if remaining <= 0:
                wire = client.wire[start_index:]
                queries.append(
                    _make_query_record(
                        request_name,
                        "timeout",
                        0.0,
                        stage="deadline",
                        error=TimeoutError("Server deadline exceeded before request"),
                        wire=list(wire),
                    ),
                )
                continue

            timeout = min(REQUEST_TIMEOUT, remaining)
            try:
                async with asyncio.timeout(timeout):
                    event = await _request(client, request_name)
            except Exception as error:  # noqa: BLE001
                elapsed = loop.time() - started
                wire = client.wire[start_index:]
                queries.append(
                    _make_query_record(
                        request_name,
                        _classify_error(error),
                        elapsed,
                        stage="a2s",
                        error=error,
                        wire=list(wire),
                    ),
                )
                log.debug(
                    "%s %s:%d -> %s: %s",
                    request_name,
                    host,
                    port,
                    type(error).__name__,
                    error,
                )
                continue

            elapsed = loop.time() - started
            wire = client.wire[start_index:]
            try:
                parsed = _summarize_event(event, game_id)
            except Exception as error:  # noqa: BLE001
                queries.append(
                    _make_query_record(
                        request_name,
                        "malformed",
                        elapsed,
                        stage="rules_parse",
                        error=error,
                        wire=list(wire),
                    ),
                )
                log.debug(
                    "%s %s:%d rules parse failed: %s",
                    request_name,
                    host,
                    port,
                    error,
                )
                continue

            queries.append(
                _make_query_record(
                    request_name,
                    "success",
                    elapsed,
                    parsed=parsed,
                    wire=list(wire) if capture_all else None,
                ),
            )
    finally:
        try:
            await client.close()
        except Exception:
            log.debug("Client close failed for %s:%d", host, port, exc_info=True)

    return {**base_record, "start_error": None, "queries": queries}


async def _query_with_delay(
    server: ServerRecord,
    semaphore: asyncio.Semaphore,
    *,
    capture_all: bool,
) -> ServerQueryRecord:
    """Delay while holding a concurrency slot, then query one server."""
    async with semaphore:
        delay = secrets.SystemRandom().uniform(*DELAY_RANGE)
        await asyncio.sleep(delay)
        return await _query_server(server, capture_all=capture_all)


async def _run_query(
    servers_path: Path,
    output_path: Path,
    *,
    capture_all: bool,
) -> None:
    """Query all servers and stream records to a gzipped pickle artifact."""
    servers = _load_servers(servers_path)
    if not servers:
        raise SystemExit(f"No servers found in {servers_path}")  # noqa: TRY003

    log.info("Querying %d servers", len(servers))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(CONCURRENCY)
    tasks = [
        asyncio.create_task(
            _query_with_delay(server, semaphore, capture_all=capture_all),
        )
        for server in servers
    ]
    completed = 0
    with gzip.open(output_path, "wb") as file:
        for future in asyncio.as_completed(tasks):
            record = await future
            pickle.dump(record, file, protocol=pickle.HIGHEST_PROTOCOL)
            file.flush()
            completed += 1
            if completed % 100 == 0 or completed == len(servers):
                log.info("Completed %d/%d servers", completed, len(servers))

    log.info("Wrote %d server records to %s", len(servers), output_path)


def _load_query_records(path: Path) -> list[ServerQueryRecord]:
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


def _wire_to_json(wire: list[tuple[str, bytes]] | None) -> list[WireEntry]:
    """Convert raw wire datagrams to JSON-friendly hex entries."""
    if not wire:
        return []

    return [{"direction": direction, "hex": data.hex()} for direction, data in wire]


def _is_malformed_query(record: QueryResult) -> bool:
    """Return whether a per-request record represents a malformed response."""
    return record["outcome"] == "malformed"


def _run_report(queries_path: Path, malformed_path: Path) -> None:  # noqa: PLR0915
    """Summarize query outcomes and write malformed cases for reproduction."""
    records = _load_query_records(queries_path)
    by_game: dict[str, Counter[str]] = defaultdict(Counter)
    totals: Counter[str] = Counter()
    malformed: list[tuple[ServerQueryRecord, QueryResult]] = []
    server_count = 0
    query_count = 0
    start_failures = 0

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
            if _is_malformed_query(query):
                malformed.append((record, query))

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
    print(f"Malformed cases: {len(malformed)}")

    malformed_path.parent.mkdir(parents=True, exist_ok=True)
    with malformed_path.open("w", encoding="utf-8") as file:
        for index, (record, query) in enumerate(malformed, start=1):
            wire = _wire_to_json(query["wire"])
            fixture: MalformedFixture = {
                "schema_version": SCHEMA_VERSION,
                "game": record["game"],
                "game_name": record["game_name"],
                "dialect": record["dialect"],
                "server_id": record["server_id"],
                "server_name": record["server_name"],
                "address": {
                    "ip": record["ip"],
                    "port": record["port"],
                    "game_port": record["game_port"],
                },
                "request": query["request"],
                "error_stage": query["error_stage"],
                "error_type": query["error_type"],
                "error_message": query["error_message"],
                "error_details": query["error_details"],
                "wire": wire,
            }
            file.write(json.dumps(fixture, ensure_ascii=False) + "\n")

            print()
            print(
                f"[{index}] game={fixture['game']} "
                f"server={fixture['server_id']} "
                f"address={fixture['address']['ip']}:{fixture['address']['port']} "
                f"request={fixture['request']}",
            )
            print(
                f"    stage={fixture['error_stage']} "
                f"error={fixture['error_type']}: {fixture['error_message']}",
            )
            if fixture["error_details"]:
                print(f"    details={fixture['error_details']!r}")
            for wire_index, datagram in enumerate(wire):
                print(
                    f"    {datagram['direction']}[{wire_index}]={datagram['hex']}",
                )

    print()
    print(f"Wrote {len(malformed)} malformed cases to {malformed_path}")


def _build_parser() -> argparse.ArgumentParser:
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
        help="Summarize query results and emit malformed fixtures.",
    )
    report_parser.add_argument(
        "--queries",
        type=Path,
        default=DEFAULT_QUERIES_PATH,
        help=f"Query artifact input path (default: {DEFAULT_QUERIES_PATH})",
    )
    report_parser.add_argument(
        "--malformed-output",
        type=Path,
        default=DEFAULT_MALFORMED_PATH,
        help=f"Malformed JSONL output path (default: {DEFAULT_MALFORMED_PATH})",
    )

    return parser


def main() -> None:
    """Run the selected subcommand."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
        stream=sys.stderr,
    )
    parser = _build_parser()
    args = parser.parse_args()
    if args.command == "extract":
        _run_extract(args.output)
    elif args.command == "query":
        asyncio.run(_run_query(args.servers, args.output, capture_all=args.capture_all))
    elif args.command == "report":
        _run_report(args.queries, args.malformed_output)


if __name__ == "__main__":
    main()
