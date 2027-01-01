"""Sans-I/O tests for the request exchange module."""

from __future__ import annotations

import socket

import pytest

from little_a2s import (
    AddressResolutionError,
    ChallengeError,
    ClientEventChallenge,
    ClientEventPlayers,
    ClientEventRules,
)
from little_a2s.client.exchange import (
    RequestExchange,
    RequestFailed,
    RequestSend,
    RequestSucceeded,
    RequestWait,
    ResolvedEndpoint,
    resolve_endpoint,
)


def test_exchange_start_and_unrelated_event_wait() -> None:
    """Starting requests a send and non-matching events request a wait."""
    exchange = RequestExchange(ClientEventRules)
    assert exchange.start() == RequestSend()
    assert exchange.receive([ClientEventPlayers(players=[])]) == RequestWait()


def test_exchange_target_event_wins_over_challenge_in_batch() -> None:
    """A target event completes the exchange even with a challenge in the batch."""
    exchange = RequestExchange(ClientEventRules)
    exchange.start()
    target = ClientEventRules(rules={b"key": b"value"})

    outcome = exchange.receive([ClientEventChallenge(challenge=1), target])

    assert outcome == RequestSucceeded(event=target)
    assert exchange.receive([ClientEventChallenge(challenge=2)]) is outcome
    assert exchange.fail(RuntimeError("late")) is outcome


def test_exchange_retries_challenges_until_budget_exhausted() -> None:
    """Challenges request two retries and then fail after three sends."""
    exchange = RequestExchange(ClientEventRules)
    exchange.start()
    challenge = ClientEventChallenge(challenge=7)

    assert exchange.receive([challenge]) == RequestSend()
    assert exchange.receive([challenge]) == RequestSend()
    outcome = exchange.receive([challenge])

    assert isinstance(outcome, RequestFailed)
    assert isinstance(outcome.error, ChallengeError)
    assert exchange.receive([challenge]) is outcome


def test_resolve_endpoint_prefers_ipv4_and_preserves_destination() -> None:
    """Resolution chooses by preference and keeps the resolved destination."""
    addresses = [
        (
            socket.AF_INET6,
            socket.SOCK_DGRAM,
            socket.IPPROTO_UDP,
            "",
            ("fe80::1", 27015, 7, 9),
        ),
        (
            socket.AF_INET,
            socket.SOCK_DGRAM,
            socket.IPPROTO_UDP,
            "",
            ("127.0.0.1", 27015),
        ),
    ]

    ipv4 = resolve_endpoint(addresses, prefer_ipv4=True)
    ipv6 = resolve_endpoint(addresses, prefer_ipv4=False)

    assert ipv4 == ResolvedEndpoint(
        family=socket.AF_INET,
        sock_type=socket.SOCK_DGRAM,
        protocol=socket.IPPROTO_UDP,
        destination=("127.0.0.1", 27015),
    )
    assert ipv6.destination == ("fe80::1", 27015, 7, 9)


def test_resolve_endpoint_rejects_empty_results() -> None:
    """Resolution raises AddressResolutionError when no addresses exist."""
    with pytest.raises(AddressResolutionError):
        resolve_endpoint([], prefer_ipv4=True)


def test_resolved_endpoint_connect_socket_uses_destination() -> None:
    """connect_socket creates a UDP socket connected to the destination."""
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        server.bind(("127.0.0.1", 0))
        destination = server.getsockname()
        endpoint = ResolvedEndpoint(
            family=socket.AF_INET,
            sock_type=socket.SOCK_DGRAM,
            protocol=socket.IPPROTO_UDP,
            destination=destination,
        )

        sock = endpoint.connect_socket(timeout=0.5)
        try:
            assert sock.family == socket.AF_INET
            assert sock.type == socket.SOCK_DGRAM
            assert sock.proto == socket.IPPROTO_UDP
            assert sock.getpeername() == destination
            assert sock.gettimeout() == 0.5
        finally:
            sock.close()
    finally:
        server.close()


def test_exchange_failure_retains_first_error() -> None:
    """Adapter failures complete the exchange and retain the first error."""
    exchange = RequestExchange(ClientEventRules)
    exchange.start()
    error = OSError("send failed")

    outcome = exchange.fail(error)

    assert outcome == RequestFailed(error=error)
    assert exchange.fail(TimeoutError("later")) is outcome
    assert exchange.receive([ClientEventChallenge(challenge=1)]) is outcome
