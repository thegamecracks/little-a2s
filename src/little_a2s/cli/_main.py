"""Query a server at the given host and port.

Examples:
    python -m little_a2s 127.0.0.1:27015
    python -m little_a2s ::1:27015
    python -m little_a2s example.com:27015

"""

import argparse
import json
import logging
import math
import unicodedata
from collections.abc import Generator, Sequence
from contextlib import contextmanager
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
    Error,
)

from ._query import Address, ClientFactory, QueryFlags, QueryOutcome, query

log = logging.getLogger(__name__)

_TEXT_ESCAPES = MappingProxyType(
    {
        "\\": "\\\\",
        "\n": "\\n",
        "\r": "\\r",
        "\t": "\\t",
    },
)


class _EmptyHostError(ValueError, Error):
    """The query address omitted a host."""

    def __init__(self, message: str = "host must not be empty") -> None:
        """Initialize the exception."""
        super().__init__(message)


class _InvalidPortTextError(ValueError, Error):
    """The query address port was not a decimal integer."""

    def __init__(self, message: str = "port must be a decimal integer") -> None:
        """Initialize the exception."""
        super().__init__(message)


class _PortRangeError(ValueError, Error):
    """The query address port was outside the valid UDP port range."""

    def __init__(self, message: str = "port must be between 1 and 65535") -> None:
        """Initialize the exception."""
        super().__init__(message)


class _InvalidTimeoutError(ValueError, Error):
    """The query timeout was not finite and positive."""

    def __init__(self, message: str = "timeout must be finite and greater than zero") -> None:
        """Initialize the exception."""
        super().__init__(message)


def main(
    argv: Sequence[str] | None = None,
    *,
    client_factory: ClientFactory | None = None,
) -> int:
    """Run the little-a2s command-line interface."""
    formats = [e.value for e in _OutputFormat]
    formats_str = ", ".join(formats)
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--info",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Query A2S_INFO from server (default: %(default)s)",
    )
    parser.add_argument(
        "--players",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Query A2S_PLAYER from server (default: %(default)s)",
    )
    parser.add_argument(
        "--rules",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Query A2S_RULES from server (default: %(default)s)",
    )
    parser.add_argument(
        "-f",
        "--format",
        default="text",
        dest="fmt",
        choices=formats,
        help=f"The output format to use ({formats_str}) (default: %(default)s)",
        type=_OutputFormat,
    )
    parser.add_argument(
        "--goldsource",
        action="store_true",
        help="[EXPERIMENTAL] Parse Goldsource A2S_INFO responses instead of Source",
    )
    # TODO: is there a better name for this flag?
    parser.add_argument(
        "--strict",
        action="store_true",
        help="[EXPERIMENTAL] Fail if any query receives no response",
    )
    parser.add_argument(
        "-t",
        "--timeout",
        default=1.0,
        help="The query timeout in seconds (default: %(default)s)",
        type=_parse_timeout,
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Increase logging verbosity",
    )
    parser.add_argument(
        "addr",
        help="The query address in host:port format",
        type=_parse_address,
    )

    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        if isinstance(e.code, int):
            return e.code
        return 0 if e.code is None else 1  # pragma: no cover - argparse uses int codes

    addr: Address = args.addr
    info: bool = args.info
    players: bool = args.players
    rules: bool = args.rules
    fmt: _OutputFormat = args.fmt
    goldsource: bool = args.goldsource
    strict: bool = args.strict
    timeout: float = args.timeout
    verbose: int = args.verbose

    with _setup_logging(verbose=verbose):
        outcome = query(
            addr,
            flags=QueryFlags(info=info, players=players, rules=rules),
            goldsource=goldsource,
            timeout=timeout,
            abort_on_failure=strict,
            client_factory=client_factory,
        )
        if strict and outcome.failures:
            log.error("Failed to query server: %s", outcome.failures[0].error)
            return 1

        for failure in outcome.failures:
            if failure.section is None:
                log.warning("Failed to query server: %s", failure.error)
            else:
                log.warning("%s", failure.error)

        _print_query_results(outcome, fmt=fmt)
        return 0


class _OutputFormat(StrEnum):
    """Supported output formats for query results."""

    JSON = "json"
    NONE = "none"
    TEXT = "text"


def _parse_address(addr: str) -> Address:
    """Split a host:port string into a host and integer port."""
    host, _, port_text = addr.rpartition(":")
    if not host:
        raise _EmptyHostError
    if not port_text.isascii() or not port_text.isdigit():
        raise _InvalidPortTextError

    port = int(port_text)
    if not 1 <= port <= 65535:
        raise _PortRangeError

    return host, port


def _parse_timeout(value: str) -> float:
    """Parse a positive, finite timeout value in seconds."""
    timeout = float(value)
    if not math.isfinite(timeout) or timeout <= 0:
        raise _InvalidTimeoutError

    return timeout


@contextmanager
def _setup_logging(*, verbose: int) -> Generator[None]:
    """Configure root logging for the duration of a CLI invocation."""
    if verbose > 0:
        fmt = "%(levelname)-7s: %(name)-30s: %(message)s"
        root_level = logging.DEBUG
    else:
        fmt = "%(levelname)s: %(message)s"
        root_level = logging.INFO

    root = logging.getLogger()
    previous_level = root.level
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(fmt))
    root.addHandler(handler)
    root.setLevel(root_level)
    try:
        yield
    finally:
        root.removeHandler(handler)
        handler.close()
        root.setLevel(previous_level)


def _print_query_results(results: QueryOutcome, *, fmt: _OutputFormat) -> None:
    """Print query results in the requested output format."""
    if fmt == _OutputFormat.JSON:
        _print_query_results_json(results)
    elif fmt == _OutputFormat.NONE:
        pass  # useful for checking that a server is online without output
    elif fmt == _OutputFormat.TEXT:
        _print_query_results_text(results)
    else:
        assert_never(fmt)


def _print_query_results_json(results: QueryOutcome) -> None:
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

    print(json.dumps(data, ensure_ascii=False, indent=4))


def _print_query_results_text(results: QueryOutcome) -> None:
    if results.info is not None:
        _print_info_text(results.info)
    if results.players is not None:
        _print_players_text(results.players)
    if results.rules is not None:
        _print_rules_text(results.rules)


def _print_info_text(info_event: ClientEventInfo | ClientEventGoldsourceInfo) -> None:
    print("A2S_INFO:")
    for key, value in asdict(info_event).items():
        displayed = _escape_text(value) if isinstance(value, str) else value
        print(f"  {key} = {displayed}")

    print()


def _print_players_text(players_event: ClientEventPlayers) -> None:
    print("A2S_PLAYER:")
    for i, player in enumerate(players_event, start=1):
        duration = timedelta(seconds=int(player.duration))
        name = _escape_text(player.name)
        print(f"  {i: 3d}. {name:32s} (score: {player.score}, duration: {duration})")

    print()


def _print_rules_text(rules_event: ClientEventRules) -> None:
    print("A2S_RULES:")
    try:
        decoded_rules = rules_event.decode()
    except UnicodeDecodeError:
        for key, raw_value in rules_event.items():
            name = _stringify_bytes(key)
            value = _truncate_rule_value(_stringify_bytes(raw_value))
            print(f"  {name}: {value}")
    else:
        for key, raw_value in decoded_rules.items():
            name = _escape_text(key)
            value = _truncate_rule_value(_escape_text(raw_value))
            print(f"  {name}: {value}")

    print()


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
