"""Query A2S servers and record raw wire exchanges."""

from __future__ import annotations

import asyncio
import gzip
import logging
import pickle
import secrets
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Self, cast

from little_a2s import (
    Arma3Rules,
    AsyncA2S,
    AsyncA2SGoldsource,
    ClientEvent,
    ClientEventRules,
)
from little_a2s.client.types import Address

from .artifact import classify_error, error_record, load_servers, plain_value
from .constants import (
    ARMA3_RULES_GAMES,
    CONCURRENCY,
    DELAY_RANGE,
    REQUEST_NAMES,
    REQUEST_TIMEOUT,
    SCHEMA_VERSION,
    SERVER_TIMEOUT,
    DialectName,
    QueryResult,
    ServerQueryRecord,
    ServerRecord,
    StartError,
)

log = logging.getLogger(__name__)


class RecordingTransport:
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


class RecordingSourceClient(AsyncA2S):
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
            RecordingTransport(datagram_transport, self.wire),
        )
        super().connection_made(recording_transport)

    def datagram_received(self, data: bytes, addr: Address) -> None:
        """Record the datagram before handing it to the client."""
        self.wire.append(("received", bytes(data)))
        super().datagram_received(data, addr)


class RecordingGoldsourceClient(AsyncA2SGoldsource):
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
            RecordingTransport(datagram_transport, self.wire),
        )
        super().connection_made(recording_transport)

    def datagram_received(self, data: bytes, addr: Address) -> None:
        """Record the datagram before handing it to the client."""
        self.wire.append(("received", bytes(data)))
        super().datagram_received(data, addr)


async def send_request(
    client: RecordingSourceClient | RecordingGoldsourceClient,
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


def summarize_event(
    event: ClientEvent,
    game_id: str,
) -> dict[str, object]:
    """Convert a parsed event, plus optional Arma 3 rules, to plain data."""
    summary: dict[str, object] = {"event": plain_value(event)}
    if isinstance(event, ClientEventRules) and game_id in ARMA3_RULES_GAMES:
        parsed_rules = Arma3Rules.from_rules(event)
        summary["arma3_rules"] = plain_value(parsed_rules)

    return summary


def make_query_record(  # noqa: PLR0913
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
        error_fields = error_record(error)
        record["error_type"] = error_fields["error_type"]
        record["error_message"] = error_fields["error_message"]
        record["error_details"] = error_fields["error_details"]

    return record


def create_client(
    dialect: DialectName,
    host: str,
    port: int,
) -> RecordingSourceClient | RecordingGoldsourceClient:
    """Create a recording client for the given dialect."""
    if dialect == "goldsource":
        return RecordingGoldsourceClient.from_addr(host, port)
    if dialect == "source":
        return RecordingSourceClient.from_addr(host, port)

    raise ValueError(f"Unknown dialect: {dialect}")  # noqa: TRY003


async def query_server(  # noqa: PLR0915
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

    client = create_client(dialect, host, port)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + SERVER_TIMEOUT
    try:
        remaining = max(0.0, deadline - loop.time())
        async with asyncio.timeout(remaining):
            await client.start()
    except Exception as error:  # noqa: BLE001
        outcome = classify_error(error, stage="client_start")
        start_error: StartError = {
            "outcome": outcome,
            "error_stage": "client_start",
            **error_record(error),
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
                    make_query_record(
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
                    event = await send_request(client, request_name)
            except Exception as error:  # noqa: BLE001
                elapsed = loop.time() - started
                wire = client.wire[start_index:]
                queries.append(
                    make_query_record(
                        request_name,
                        classify_error(error),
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
                parsed = summarize_event(event, game_id)
            except Exception as error:  # noqa: BLE001
                queries.append(
                    make_query_record(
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
                make_query_record(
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


async def query_with_delay(
    server: ServerRecord,
    semaphore: asyncio.Semaphore,
    *,
    capture_all: bool,
) -> ServerQueryRecord:
    """Delay while holding a concurrency slot, then query one server."""
    async with semaphore:
        delay = secrets.SystemRandom().uniform(*DELAY_RANGE)
        await asyncio.sleep(delay)
        return await query_server(server, capture_all=capture_all)


async def run_query(
    servers_path: Path,
    output_path: Path,
    *,
    capture_all: bool,
) -> None:
    """Query all servers and stream records to a gzipped pickle artifact."""
    servers = load_servers(servers_path)
    if not servers:
        raise SystemExit(f"No servers found in {servers_path}")  # noqa: TRY003

    log.info("Querying %d servers", len(servers))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(CONCURRENCY)
    tasks = [
        asyncio.create_task(
            query_with_delay(server, semaphore, capture_all=capture_all),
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
