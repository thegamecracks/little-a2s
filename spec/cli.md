# Command-line interface

The module entry point is `python -m little_a2s`.

**CLI-001:** The positional argument is `HOST:PORT`, with the port separated by
the last colon so IPv6 literals work. `HOST` MUST be non-empty. `PORT` MUST be a
decimal integer in `1..65535`. Invalid arguments are argparse usage errors and
exit with status `2`.

**CLI-002:** Request-selection flags are `--info` / `--no-info`, `--players` /
`--no-players`, and `--rules` / `--no-rules`. All three default to enabled. The
CLI requests enabled sections sequentially in the order INFO, PLAYER, RULES. If
all are disabled, the CLI short-circuits before host resolution or socket setup:
no client is created, no request is made, text/none stdout is empty, JSON prints
all three sections as `null`, and the exit status is `0`.

**CLI-003:** `--goldsource` is deprecated; it still selects `A2SGoldsource` and
Goldsource INFO parsing instead of `A2S`, and logs a deprecation warning to
stderr when used. `--strict` aborts on the first selected request failure.
`--timeout FLOAT` defaults to `1.0` and MUST be finite and greater than zero;
otherwise it is an argparse usage error with status `2`. `-v`/`--verbose`
increases logging verbosity.

**CLI-004:** Output format is selected with `-f`/`--format` from `text`
(default), `json`, and `none`. Normal request output goes to stdout. Logs and
diagnostics go to stderr.

**CLI-005:** The CLI resolves hosts through the client `from_addr()` with
`prefer_ipv4=True` and the requested timeout.

**CLI-006:** In non-strict mode, a failure caused by an `Error` subclass,
`TimeoutError`, or `OSError` from resolution, socket setup, or a request is
logged to stderr and the next enabled request proceeds. Results from successful
sections are still printed. If resolution/socket setup fails before any request,
the selected sections are treated as failed/empty. The process exits `0`, even
if every selected request failed. In strict mode, the first such failure is
logged to stderr and exits `1`; stdout MUST be completely empty, including any
results from earlier successful requests.

**CLI-007:** With `--format none`, stdout is empty. Without `--format none`, a
successful run prints only the selected output format.

## JSON output

**CLI-008:** JSON output is a JSON object containing exactly the top-level keys
`info`, `players`, and `rules`. Every key is present. A section that was
disabled or failed is `null`.

**CLI-009:** `info` is `null` or an object mirroring the public INFO event
dataclass field names (including nested `extra`/`mod` objects where present).
Enum values are serialized as their integer values; nullable fields are `null`
when absent.

**CLI-010:** `players` is `null` or a list of objects mirroring `Player` fields:
`index`, `name`, `score`, and `duration`.

**CLI-011:** If all rule names and values decode as strict UTF-8, `rules` is a
JSON object of string keys to string values. Otherwise `rules` is an object
whose keys and values are strings produced by byte escaping: bytes `0x20`
through `0x7E` become their ASCII character and every other byte becomes
lowercase `\xNN` (for example byte `0xE8` becomes `\xe8`). JSON indentation and
whitespace are not contractual.

## Text output

**CLI-012:** Text output is human-oriented and its exact spacing, ordering, and
timestamps are not contractual. It prints a section only for each selected,
successfully requested section, using recognizable `A2S_INFO:`, `A2S_PLAYER:`,
and `A2S_RULES:` headings, the public field values, one line per player, and one
line per rule. Rules use the same all-or-nothing UTF-8 decision as CLI-011: if
any rule name or value is invalid UTF-8, every rule name and value in that
section uses deterministic byte escaping. Newlines and control characters are
escaped (for example `\n`) in all displayed text fields—INFO strings, player
names, and rule names/values—so each player and rule occupies one output line.
Long rule values may be truncated after escaping.
