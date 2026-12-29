"""Shared constants and artifact record types for the BattleMetrics utility."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, TypedDict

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


SCRIPT_DIR = Path(__file__).resolve().parent.parent
ARTIFACT_DIR = SCRIPT_DIR / "artifacts"
DEFAULT_SERVERS_PATH = ARTIFACT_DIR / "battlemetrics_servers.jsonl"
DEFAULT_QUERIES_PATH = ARTIFACT_DIR / "battlemetrics_queries.pkl.gz"
