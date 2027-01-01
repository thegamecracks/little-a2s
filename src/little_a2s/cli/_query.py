"""Query orchestration for the CLI.

Enabled sections are requested sequentially in INFO, PLAYER, RULES order. If
all sections are disabled, no client is created.

Hosts are resolved through ``from_addr()`` with ``prefer_ipv4=True`` and the
requested timeout. Goldsource selects :class:`A2SGoldsource`; Source selects
:class:`A2S`. Failures are collected so the CLI can decide whether to continue
or abort.

.. versionadded:: 1.0.0

"""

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

__all__ = (
    "Address",
    "ClientFactory",
    "QueryFlags",
    "QueryOutcome",
    "query",
)

log = logging.getLogger(__name__)


class ClientFactory(Protocol):
    """Create a client for the CLI to query.

    The callable receives the resolved host and port plus keyword arguments
    ``timeout``, ``prefer_ipv4=True``, and ``goldsource``, and returns a
    connected :class:`~little_a2s.A2S` or :class:`~little_a2s.A2SGoldsource`
    client.
    """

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
    """Run the selected A2S requests and return their outcomes.

    Enabled sections run in INFO, PLAYER, RULES order. If no section is enabled,
    an empty outcome is returned without creating a client. ``goldsource``
    selects :class:`A2SGoldsource`; otherwise :class:`A2S` is used. Client
    creation resolves the host through ``from_addr()`` with
    ``prefer_ipv4=True`` and the given ``timeout``.

    Failures from resolution, socket setup, or requests are collected;
    ``abort_on_failure`` stops after the first selected failure.
    """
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
