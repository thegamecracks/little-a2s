# Known implementation gaps

This file is non-normative. It records observed differences between the current
implementation and the normative specification. Conformance tests MUST follow
the specification even when the current implementation fails. This list is not a
cap on defects; it is evidence for known mismatches only.

| Requirement | Current behavior | Evidence |
| --- | --- | --- |
| API-002, API-003, API-004, API-006 | Exported dataclasses use `@dataclass(kw_only=True)` without `slots=True` or `frozen=True`; collection fields are annotated as `list`/`dict` rather than immutable interfaces. | `src/little_a2s/events.py`, `headers.py`, `packets.py`, `rules/arma3.py`, `protocol.py` |
| CLI-001 | Host emptiness and port range are not validated; only `int(port)` is attempted. | `src/little_a2s/cli.py` (`_parse_address`) |
| CLI-002 | All request flags disabled still creates a client through `from_addr()`, resolving/connecting before the no-request path. | `src/little_a2s/cli.py` (`_query_addr`) |
| CLI-003 | Timeout is parsed as a float with no finiteness or positivity validation. | `src/little_a2s/cli.py` (`main`) |
| CLI-006 | `main()` catches only `Error`/`TimeoutError`, not `OSError`; it logs and returns normally, so strict-mode request failures exit `0` instead of `1`. | `src/little_a2s/cli.py` (`main`, `_query_client`) |
| CLI-011 | The invalid-UTF-8 rules fallback uses `chr(byte).isprintable()`, which emits printable non-ASCII characters instead of `\xNN` for bytes `>= 0x80`. | `src/little_a2s/cli.py` (`_stringify_bytes`) |
| CLI-012 | Text output prints decoded rule strings directly, so embedded newlines can make one rule span multiple lines and invalid-byte fallback is not the specified escape form. | `src/little_a2s/cli.py` (`_print_query_results_text`) |
