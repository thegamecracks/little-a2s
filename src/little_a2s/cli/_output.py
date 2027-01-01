r"""Output formatting for CLI query results.

JSON output always contains the keys ``info``, ``players``, and ``rules``, using
``null`` for disabled or failed sections. Rules decode as strict UTF-8 only when
all names and values are valid; otherwise every byte is escaped as printable
ASCII or lowercase ``\xNN``.

Text output uses ``A2S_INFO:``, ``A2S_PLAYER:``, and ``A2S_RULES:`` headings.
It escapes newlines and control characters and may truncate long rule values
after escaping. ``none`` output is empty.

.. versionadded:: 1.0.0

"""

import json
import unicodedata
from dataclasses import asdict, dataclass
from datetime import timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any, assert_never

from little_a2s import (
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
)

from ._query import QueryOutcome

__all__ = (
    "OutputFormat",
    "build_result_view",
    "render",
)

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


@dataclass(frozen=True, slots=True, kw_only=True)
class ResultView:
    """Normalized, output-ready view of CLI query results."""

    info: ClientEventInfo | ClientEventGoldsourceInfo | None = None
    players: ClientEventPlayers | None = None
    rules: tuple[tuple[str, str], ...] | None = None
    rules_escaped: bool = False


def build_result_view(results: QueryOutcome) -> ResultView:
    r"""Normalize query results for output adapters.

    Rule keys and values are decoded as strict UTF-8 when possible. If any key
    or value is invalid UTF-8, every byte in the rules section is escaped as
    printable ASCII or lowercase ``\xNN``, and ``rules_escaped`` is set.
    """
    rules: tuple[tuple[str, str], ...] | None = None
    rules_escaped = False
    if results.rules is not None:
        try:
            decoded_rules = results.rules.decode()
        except UnicodeDecodeError:
            rules = tuple(
                (_stringify_bytes(k), _stringify_bytes(v)) for k, v in results.rules.items()
            )
            rules_escaped = True
        else:
            rules = tuple(decoded_rules.items())

    return ResultView(
        info=results.info,
        players=results.players,
        rules=rules,
        rules_escaped=rules_escaped,
    )


def render(view: ResultView, *, fmt: OutputFormat) -> str:
    """Render a normalized result view in the requested output format.

    ``json`` renders an object with exactly the keys ``info``, ``players``, and
    ``rules``; disabled or failed sections are ``null``. ``text`` renders
    headings only for available sections, escapes newlines and control
    characters in displayed text, and may truncate long rule values after
    escaping. ``none`` renders an empty string.
    """
    if fmt == OutputFormat.JSON:
        return _render_json(view)
    if fmt == OutputFormat.NONE:
        return ""  # useful for checking that a server is online without output
    if fmt == OutputFormat.TEXT:
        return _render_text(view)
    assert_never(fmt)


def _render_json(view: ResultView) -> str:
    data: dict[str, Any] = {"info": None, "players": None, "rules": None}

    if view.info is not None:
        data["info"] = asdict(view.info)

    if view.players is not None:
        data["players"] = [asdict(p) for p in view.players.players]

    if view.rules is not None:
        data["rules"] = dict(view.rules)

    return json.dumps(data, ensure_ascii=False, indent=4) + "\n"


def _render_text(view: ResultView) -> str:
    parts: list[str] = []

    if view.info is not None:
        parts.append(_render_info_text(view.info))
    if view.players is not None:
        parts.append(_render_players_text(view.players))
    if view.rules is not None:
        parts.append(_render_rules_text(view.rules, escaped=view.rules_escaped))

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


def _render_rules_text(rules: tuple[tuple[str, str], ...], *, escaped: bool) -> str:
    lines = ["A2S_RULES:"]
    for key, value in rules:
        if escaped:
            name = key
            displayed = _truncate_rule_value(value)
        else:
            name = _escape_text(key)
            displayed = _truncate_rule_value(_escape_text(value))

        lines.append(f"  {name}: {displayed}")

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
