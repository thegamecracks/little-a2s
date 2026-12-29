# Known implementation gaps

This file is non-normative. It records observed differences between the current
implementation and the normative specification. Conformance tests MUST follow
the specification even when the current implementation fails. This list is not a
cap on defects; it is evidence for known mismatches only.

| Requirement | Current behavior | Evidence |
| --- | --- | --- |
| API-002, API-003, API-004, API-006 | Exported dataclasses use `@dataclass(kw_only=True)` without `slots=True` or `frozen=True`; collection fields are annotated as `list`/`dict` rather than immutable interfaces. | `src/little_a2s/events.py`, `headers.py`, `packets.py`, `rules/arma3.py`, `protocol.py` |
