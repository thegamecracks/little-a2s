"""Output formatting for CLI query results."""

import json
import unicodedata
from dataclasses import asdict
from datetime import timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any, assert_never

from little_a2s import (
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
)

from ._query import QueryOutcome

_TEXT_ESCAPES = MappingProxyType(
    {
        "\\": "\\\\",
        "\n": "\\n",
        "\r": "\\r",
        "\t": "\\t",
    },
)


class OutputFormat(StrEnum):
    """Supported output formats for query results."""

    JSON = "json"
    NONE = "none"
    TEXT = "text"


def render(results: QueryOutcome, *, fmt: OutputFormat) -> str:
    """Render query results in the requested output format."""
    if fmt == OutputFormat.JSON:
        return _render_json(results)
    if fmt == OutputFormat.NONE:
        return ""  # useful for checking that a server is online without output
    if fmt == OutputFormat.TEXT:
        return _render_text(results)
    assert_never(fmt)


def _render_json(results: QueryOutcome) -> str:
    data: dict[str, Any] = {"info": None, "players": None, "rules": None}

    if results.info is not None:
        data["info"] = asdict(results.info)

    if results.players is not None:
        data["players"] = [asdict(p) for p in results.players.players]

    if results.rules is not None:
        try:
            data["rules"] = results.rules.decode()
        except UnicodeDecodeError:
            data["rules"] = {
                _stringify_bytes(k): _stringify_bytes(v) for k, v in results.rules.items()
            }

    return json.dumps(data, ensure_ascii=False, indent=4) + "\n"


def _render_text(results: QueryOutcome) -> str:
    parts: list[str] = []

    if results.info is not None:
        parts.append(_render_info_text(results.info))
    if results.players is not None:
        parts.append(_render_players_text(results.players))
    if results.rules is not None:
        parts.append(_render_rules_text(results.rules))

    return "".join(parts)


def _render_info_text(info_event: ClientEventInfo | ClientEventGoldsourceInfo) -> str:
    lines = ["A2S_INFO:"]
    for key, value in asdict(info_event).items():
        displayed = _escape_text(value) if isinstance(value, str) else value
        lines.append(f"  {key} = {displayed}")

    return "\n".join(lines) + "\n\n"


def _render_players_text(players_event: ClientEventPlayers) -> str:
    lines = ["A2S_PLAYER:"]
    for i, player in enumerate(players_event, start=1):
        duration = timedelta(seconds=int(player.duration))
        name = _escape_text(player.name)
        lines.append(f"  {i: 3d}. {name:32s} (score: {player.score}, duration: {duration})")

    return "\n".join(lines) + "\n\n"


def _render_rules_text(rules_event: ClientEventRules) -> str:
    lines = ["A2S_RULES:"]
    try:
        decoded_rules = rules_event.decode()
    except UnicodeDecodeError:
        for key, raw_value in rules_event.items():
            name = _stringify_bytes(key)
            value = _truncate_rule_value(_stringify_bytes(raw_value))
            lines.append(f"  {name}: {value}")
    else:
        for key, raw_value in decoded_rules.items():
            name = _escape_text(key)
            value = _truncate_rule_value(_escape_text(raw_value))
            lines.append(f"  {name}: {value}")

    return "\n".join(lines) + "\n\n"


def _stringify_bytes(b: bytes) -> str:
    r"""Escape bytes as literal printable ASCII or lowercase ``\xNN``."""
    return "".join(chr(n) if 0x20 <= n <= 0x7E else f"\\x{n:02x}" for n in b)


def _escape_text(value: str) -> str:
    """Escape control characters in text so it stays on one line."""
    return "".join(_escape_text_char(char) for char in value)


def _escape_text_char(char: str) -> str:
    """Escape a single character for human-readable text output."""
    if (escaped := _TEXT_ESCAPES.get(char)) is not None:
        return escaped
    if unicodedata.category(char) == "Cc" or char in "\u2028\u2029":
        return char.encode("unicode_escape").decode("ascii")

    return char


def _truncate_rule_value(value: str) -> str:
    """Truncate an escaped rule value to a fixed length."""
    length = 80
    return value if len(value) <= length else value[:length] + " [...]"
