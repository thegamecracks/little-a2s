"""Sans-I/O tests for the request exchange module."""

from __future__ import annotations

from little_a2s import (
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


def test_exchange_failure_retains_first_error() -> None:
    """Adapter failures complete the exchange and retain the first error."""
    exchange = RequestExchange(ClientEventRules)
    exchange.start()
    error = OSError("send failed")

    outcome = exchange.fail(error)

    assert outcome == RequestFailed(error=error)
    assert exchange.fail(TimeoutError("later")) is outcome
    assert exchange.receive([ClientEventChallenge(challenge=1)]) is outcome
