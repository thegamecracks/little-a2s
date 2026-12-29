# Known implementation gaps

This file is non-normative. It records observed differences between the current
implementation and the normative specification. Conformance tests MUST follow
the specification even when the current implementation fails. This list is not a
cap on defects; it is evidence for known mismatches only.

| Requirement | Current behavior | Evidence |
| --- | --- | --- |
| API-002, API-003, API-004, API-006 | Exported dataclasses use `@dataclass(kw_only=True)` without `slots=True` or `frozen=True`; collection fields are annotated as `list`/`dict` rather than immutable interfaces. | `src/little_a2s/events.py`, `headers.py`, `packets.py`, `rules/arma3.py`, `protocol.py` |
| CLIENT-004 | `A2S.__init__` does not infer connectedness from `getpeername()`; `_remote_addr` is always initialized to `None`. | `src/little_a2s/client/sync.py` (`A2S.__init__`) |
| CLIENT-008, CLIENT-014 | A well-formed but irrelevant event batch causes synchronous `_send` to raise `TimeoutError` immediately instead of continuing to wait; datagrams from a different known address are parsed into that address's protocol instead of being dropped before lookup, and malformed data from such an address can raise for the current request. | `src/little_a2s/client/sync.py` (`_send`, `_recv`, `_receive_datagram`) |
| ASYNC-001, ASYNC-006 | `AsyncA2S.__init__` calls `get_running_loop()` through `_reset()`, so construction outside a running loop raises `RuntimeError`; operations from a different running loop are not explicitly rejected with the specified lifecycle error; after clean close/connection loss the transport reference is not cleared, so `transport` can still return a closed transport. | `src/little_a2s/client/async_.py` (`__init__`, `_reset`, `connection_lost`, `close`, `transport`) |
| ASYNC-002 | If a custom connector calls `connection_made()` and then raises, `start()` leaves the recorded transport in place instead of rolling back; later `start()` reports an already-connected error. | `src/little_a2s/client/async_.py` (`start`) |
| ASYNC-005, CLIENT-007 | Protocol state is keyed by the raw address tuple passed by the caller/OS; IPv6 two-tuples and four-tuples are not normalized, so response matching can fail. | `src/little_a2s/client/sync.py`, `async_.py` (`_get_protocol`) |
| ASYNC-007 | `close()` before start raises `RuntimeError` via the `transport` property; closing or losing the transport does not complete or fail pending request futures; after a transport exception, subsequent `close()` calls can re-raise the same stored exception. | `src/little_a2s/client/async_.py` (`close`, `connection_lost`) |
| ASYNC-008, ASYNC-016 | After `close()` or context reset, the transport reference is not cleared, so request methods can attempt to use a closed transport instead of raising lifecycle `RuntimeError`; `__aexit__` resets state after `await self.close()` without a `finally`, so a transport-loss exception skips reset. | `src/little_a2s/client/async_.py` (`__aexit__`, `close`, `_reset`, `_send`) |
| ASYNC-012 | The `(address, event type)` request key is released between challenge retries because `_claim_request` is inside the retry loop, allowing same-key queued requests to interleave. | `src/little_a2s/client/async_.py` (`_send`, `_claim_request`) |
| CLI-001 | Host emptiness and port range are not validated; only `int(port)` is attempted. | `src/little_a2s/cli.py` (`_parse_address`) |
| CLI-002 | All request flags disabled still creates a client through `from_addr()`, resolving/connecting before the no-request path. | `src/little_a2s/cli.py` (`_query_addr`) |
| CLI-003 | Timeout is parsed as a float with no finiteness or positivity validation. | `src/little_a2s/cli.py` (`main`) |
| CLI-006 | `main()` catches only `Error`/`TimeoutError`, not `OSError`; it logs and returns normally, so strict-mode request failures exit `0` instead of `1`. | `src/little_a2s/cli.py` (`main`, `_query_client`) |
| CLI-011 | The invalid-UTF-8 rules fallback uses `chr(byte).isprintable()`, which emits printable non-ASCII characters instead of `\xNN` for bytes `>= 0x80`. | `src/little_a2s/cli.py` (`_stringify_bytes`) |
| CLI-012 | Text output prints decoded rule strings directly, so embedded newlines can make one rule span multiple lines and invalid-byte fallback is not the specified escape form. | `src/little_a2s/cli.py` (`_print_query_results_text`) |
