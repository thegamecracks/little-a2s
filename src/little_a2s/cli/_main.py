"""Query a server at the given host and port.

Examples:
    python -m little_a2s 127.0.0.1:27015
    python -m little_a2s ::1:27015
    python -m little_a2s example.com:27015

"""

import argparse
import logging
import math
from collections.abc import Generator, Sequence
from contextlib import contextmanager

from little_a2s import Error

from ._output import OutputFormat, build_result_view, render
from ._query import Address, ClientFactory, QueryFlags, query

log = logging.getLogger(__name__)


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
    formats = [e.value for e in OutputFormat]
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
        type=OutputFormat,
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
    fmt: OutputFormat = args.fmt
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

        view = build_result_view(outcome)
        output = render(view, fmt=fmt)
        print(output, end="")
        return 0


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
