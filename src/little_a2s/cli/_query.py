"""Query orchestration for the CLI."""

import logging
from dataclasses import dataclass
from typing import Protocol

from little_a2s import (
    A2S,
    A2SGoldsource,
    ClientEventGoldsourceInfo,
    ClientEventInfo,
    ClientEventPlayers,
    ClientEventRules,
    Error,
)

Address = tuple[str, int]

log = logging.getLogger(__name__)


class ClientFactory(Protocol):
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


@dataclass(frozen=True, slots=True, kw_only=True)
class QueryFlags:
    """Flags indicating which A2S queries to perform."""

    info: bool
    players: bool
    rules: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class QueryFailure:
    """One failure collected during a CLI query."""

    section: str | None
    error: BaseException


@dataclass(frozen=True, slots=True, kw_only=True)
class QueryOutcome:
    """Results and failures collected from one CLI query."""

    info: ClientEventInfo | ClientEventGoldsourceInfo | None = None
    players: ClientEventPlayers | None = None
    rules: ClientEventRules | None = None
    failures: tuple[QueryFailure, ...] = ()


def query(  # noqa: PLR0913
    addr: Address,
    *,
    flags: QueryFlags,
    goldsource: bool,
    timeout: float,
    abort_on_failure: bool,
    client_factory: ClientFactory | None = None,
) -> QueryOutcome:
    """Run the selected A2S requests and return their outcomes."""
    if not (flags.info or flags.players or flags.rules):
        return QueryOutcome()

    host, port = addr
    host = str(host)
    create_client = client_factory or _create_client
    try:
        a2s = create_client(
            host,
            port,
            timeout=timeout,
            prefer_ipv4=True,
            goldsource=goldsource,
        )
        with a2s:
            return _query_client(
                a2s,
                flags=flags,
                abort_on_failure=abort_on_failure,
            )
    except (Error, TimeoutError, OSError) as error:
        return QueryOutcome(failures=(QueryFailure(section=None, error=error),))


def _create_client(
    host: str,
    port: int,
    *,
    timeout: float,
    prefer_ipv4: bool,
    goldsource: bool,
) -> A2S | A2SGoldsource:
    """Create a connected client using the appropriate dialect adapter."""
    client_cls = A2SGoldsource if goldsource else A2S

    return client_cls.from_addr(
        host,
        port,
        timeout=timeout,
        prefer_ipv4=prefer_ipv4,
    )


def _query_client(
    a2s: A2S | A2SGoldsource,
    *,
    flags: QueryFlags,
    abort_on_failure: bool,
) -> QueryOutcome:
    failures: list[QueryFailure] = []
    info: ClientEventInfo | ClientEventGoldsourceInfo | None = None
    players: ClientEventPlayers | None = None
    rules: ClientEventRules | None = None

    sections = (
        (flags.info, "INFO", "A2S_INFO", a2s.info),
        (flags.players, "PLAYER", "A2S_PLAYER", a2s.players),
        (flags.rules, "RULES", "A2S_RULES", a2s.rules),
    )
    for enabled, section, label, request in sections:
        if not enabled:
            continue

        log.info("Querying %s...", label)
        try:
            event = request()
        except (Error, TimeoutError, OSError) as error:
            failures.append(QueryFailure(section=section, error=error))
            if abort_on_failure:
                break
        else:
            if isinstance(event, ClientEventPlayers):
                players = event
            elif isinstance(event, ClientEventRules):
                rules = event
            else:
                info = event

    return QueryOutcome(
        info=info,
        players=players,
        rules=rules,
        failures=tuple(failures),
    )
