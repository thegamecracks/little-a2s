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
from dataclasses import asdict, dataclass
from datetime import timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Protocol, assert_never

from little_a2s import (
    A2S,
    A2SGoldsource,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
    Error,
)

_Address = tuple[str, int]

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


class _ClientFactory(Protocol):
    """Create a client for the CLI to query."""

    def __call__(
        self,
        host: str,
        port: int,
        *,
        timeout: float,
        prefer_ipv4: bool,
        goldsource: bool,
    ) -> A2S | A2SGoldsource:
        """Create a connected client for the given address options."""
        ...


def main(
    argv: Sequence[str] | None = None,
    *,
    client_factory: _ClientFactory | None = None,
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
    # TODO: this flag will become obsolete once A2SGoldsource is merged into A2S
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

    addr: _Address = args.addr
    info: bool = args.info
    players: bool = args.players
    rules: bool = args.rules
    fmt: _OutputFormat = args.fmt
    goldsource: bool = args.goldsource
    strict: bool = args.strict
    timeout: float = args.timeout
    verbose: int = args.verbose

    with _setup_logging(verbose=verbose):
        try:
            results = _query_addr(
                addr,
                query_flags=_QueryFlags(info=info, players=players, rules=rules),
                goldsource=goldsource,
                strict=strict,
                timeout=timeout,
                client_factory=client_factory,
            )
        except (Error, TimeoutError, OSError) as e:
            log.error("Failed to query server: %s", e)  # noqa: TRY400
            return 1 if strict else 0

        _print_query_results(results, fmt=fmt)
        return 0


@dataclass
class _QueryFlags:
    """Flags indicating which A2S queries to perform."""

    info: bool
    players: bool
    rules: bool


class _OutputFormat(StrEnum):
    """Supported output formats for query results."""

    JSON = "json"
    NONE = "none"
    TEXT = "text"


def _parse_address(addr: str) -> _Address:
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


@dataclass(kw_only=True)
class _QueryResults:
    """Results collected from the requested A2S queries."""

    info: ClientEventInfo | ClientEventGoldsourceInfo | None
    players: ClientEventPlayers | None
    rules: ClientEventRules | None


def _create_client(
    host: str,
    port: int,
    *,
    timeout: float,
    prefer_ipv4: bool,
    goldsource: bool,
) -> A2S | A2SGoldsource:
    """Create a connected client using the appropriate client class."""
    if goldsource:
        return A2SGoldsource.from_addr(
            host,
            port,
            timeout=timeout,
            prefer_ipv4=prefer_ipv4,
        )
    return A2S.from_addr(host, port, timeout=timeout, prefer_ipv4=prefer_ipv4)


def _query_addr(  # noqa: PLR0913
    addr: _Address,
    *,
    query_flags: _QueryFlags,
    goldsource: bool,
    strict: bool,
    timeout: float,
    client_factory: _ClientFactory | None = None,
) -> _QueryResults:
    """Query a server at the given address and return the results."""
    if not (query_flags.info or query_flags.players or query_flags.rules):
        return _QueryResults(info=None, players=None, rules=None)

    host, port = addr
    host = str(host)
    create_client = client_factory or _create_client
    results = _QueryResults(info=None, players=None, rules=None)
    try:
        a2s = create_client(
            host,
            port,
            timeout=timeout,
            prefer_ipv4=True,
            goldsource=goldsource,
        )
        with a2s:
            results = _query_client(a2s, query_flags=query_flags, strict=strict)
    except (Error, TimeoutError, OSError) as e:
        if strict:
            raise

        log.warning("Failed to query server: %s", e)

    return results


def _query_client(
    a2s: A2S | A2SGoldsource,
    *,
    query_flags: _QueryFlags,
    strict: bool,
) -> _QueryResults:
    @contextmanager
    def maybe_query(name: str) -> Generator[None]:
        log.info("Querying %s...", name)
        try:
            yield
        except (Error, TimeoutError, OSError) as e:
            if not strict:
                return log.warning("%s", e)
            raise

    results = _QueryResults(info=None, players=None, rules=None)

    if query_flags.info:
        with maybe_query("A2S_INFO"):
            results.info = a2s.info()

    if query_flags.players:
        with maybe_query("A2S_PLAYER"):
            results.players = a2s.players()

    if query_flags.rules:
        with maybe_query("A2S_RULES"):
            results.rules = a2s.rules()

    return results


def _print_query_results(results: _QueryResults, *, fmt: _OutputFormat) -> None:
    """Print query results in the requested output format."""
    if fmt == _OutputFormat.JSON:
        _print_query_results_json(results)
    elif fmt == _OutputFormat.NONE:
        pass  # useful for checking that a server is online without output
    elif fmt == _OutputFormat.TEXT:
        _print_query_results_text(results)
    else:
        assert_never(fmt)


def _print_query_results_json(results: _QueryResults) -> None:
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


def _print_query_results_text(results: _QueryResults) -> None:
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
