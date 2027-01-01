# Testing

Load the `testing` skill before writing or changing tests. Current tests live
under `tests/`, and older regression tests live under `tests/legacy/`. Both
suites run by default and must pass.

Tests use only these public seams:

| Seam | Catches | Misses |
| --- | --- | --- |
| Public package exports, value objects, enums, errors, utilities | API surface, dataclass semantics, enum values, exception hierarchy, utility functions | wire parsing, protocol and client behavior |
| `Reader` and direct parser seams (`ClientEvent*.from_reader`, nested helpers, `Arma3Rules.from_rules`, `Arma3Difficulty.from_int`) | byte layouts, truncation, trailing data, malformed fields, Arma 3 decoding | multipart framing, protocol state, sockets |
| Sans-I/O protocol and `MultiPartResponse` (`receive_datagram`, `events_received`, packet builders, `invalidate_response`, `add`/`assemble`) | framing, multipart assembly, challenges, atomicity, event queueing, compression validation | client queueing, socket and loop lifecycle |
| Client request exchange module (`RequestExchange`, action and outcome values, `ResolvedEndpoint`, `resolve_endpoint` in `client.exchange`) | retry budget, event-batch classification, target-over-challenge precedence, outcome retention, failure completion, endpoint selection and destination preservation | client queueing, socket and loop lifecycle, request address rules |
| Sync clients (`A2S`, `A2SGoldsource`, constructors, context manager, request methods) through real loopback UDP | socket ownership, address identity, retry limits, dropped datagrams, timeouts, per-address state | async concurrency and loop affinity |
| Async clients (`AsyncA2S`, `AsyncA2SGoldsource`, public callbacks, connector, constructors) through loopback and/or a public transport stub | lifecycle, loop affinity, transport loss, concurrent and queued requests, cancellation, malformed-datagram fanout | sync socket behavior |
| CLI callable (`little_a2s.cli.main`) in-process with `capsys`, `caplog`, loopback UDP, and the client factory seam | argument validation, return codes, JSON schema, text escaping, strict and non-strict behavior, logging verbosity, resolution options | `python -m` wiring, process-level exit codes |
| CLI module entrypoint (`python -m little_a2s`) as a subprocess against loopback UDP | module wiring, process exit codes, stdout/stderr behavior | exhaustive CLI behavior |

Test constraints:

- Exercise only public API, documented parser seams, and the client request
  exchange seam; do not import other private modules, touch private attributes,
  or monkeypatch internal symbols.
- Use loopback UDP by default for network behavior. A minimal transport stub may
  be passed through the public connector or `connection_made()` seam where
  loopback cannot trigger transport-loss behavior deterministically. Only the
  stdlib resolver boundary may be patched for `from_addr()` resolution tests.
- Never contact external hosts or use fixed ports.
- Keep new tests self-contained under `tests/`; do not share mutable fixtures or
  a `conftest.py` across parallel work.
- Async tests rely on `asyncio_mode = "auto"`; do not add explicit asyncio
  markers.
