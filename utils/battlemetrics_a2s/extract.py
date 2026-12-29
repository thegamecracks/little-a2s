"""Extract A2S-speaking server mappings from BattleMetrics."""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .constants import (
    BATTLEMETRICS_API_BASE,
    GAME_DIALECTS,
    MAX_SERVERS_PER_GAME,
    SCHEMA_VERSION,
    ServerRecord,
)

log = logging.getLogger(__name__)


def battlemetrics_get(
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


def extract_servers_for_game(
    game_id: str,
    token: str,
) -> list[ServerRecord]:
    """Fetch and filter up to 100 servers for one BattleMetrics game."""
    payload = battlemetrics_get(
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


def run_extract(output_path: Path) -> None:
    """Extract the BattleMetrics server mapping into a JSONL artifact."""
    token = os.environ.get("BATTLEMETRICS_API_TOKEN")
    if not token:
        raise SystemExit("BATTLEMETRICS_API_TOKEN is not set")  # noqa: TRY003

    output_path.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with output_path.open("w", encoding="utf-8") as file:
        for game_id in GAME_DIALECTS:
            records = extract_servers_for_game(game_id, token)
            for record in records:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
            file.flush()
            total += len(records)
            log.info("%s: %d servers", game_id, len(records))

    log.info("Wrote %d servers to %s", total, output_path)
