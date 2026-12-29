Command-line Interface
======================

.. versionadded:: 1.0.0

The package includes a command-line interface runnable as
``python -m little_a2s HOST:PORT``. The same behavior is available in-process
through :func:`little_a2s.cli.main`.

Arguments
---------

``HOST:PORT`` is required. The address is split at the last colon, so IPv6
literals work without brackets. The host must be non-empty and the port must be
a decimal integer from 1 through 65535. Invalid addresses and invalid timeout
values are argparse usage errors with exit status 2.

The following options select requests and behavior:

``--info`` / ``--no-info``
    Query ``A2S_INFO`` (enabled by default).

``--players`` / ``--no-players``
    Query ``A2S_PLAYER`` (enabled by default).

``--rules`` / ``--no-rules``
    Query ``A2S_RULES`` (enabled by default).

``--goldsource``
    Use :class:`A2SGoldsource` and Goldsource INFO parsing instead of
    :class:`A2S`.

``--strict``
    Abort on the first selected request failure.

``-t`` / ``--timeout FLOAT``
    Query timeout in seconds. Defaults to 1.0 and must be finite and greater
    than zero.

``-f`` / ``--format {text,json,none}``
    Output format. Defaults to ``text``.

``-v`` / ``--verbose``
    Increase logging verbosity. Logs and diagnostics go to stderr.

Enabled sections are queried sequentially in INFO, PLAYER, RULES order. If all
sections are disabled, the command exits 0 without resolving the host or
creating a client: text and ``none`` output are empty, while JSON prints all
three sections as ``null``.

Failure behavior
----------------

Hosts are resolved through the client ``from_addr()`` with
``prefer_ipv4=True`` and the requested timeout.

In non-strict mode, failures from resolution, socket setup, or a request are
logged to stderr and the next enabled request proceeds. Successful sections are
still printed, and the exit status is 0 even if every selected request failed.

In strict mode, the first such failure is logged to stderr and the process
exits 1. Stdout is empty, including results from earlier successful requests.

JSON output
-----------

JSON output is an object with exactly the top-level keys ``info``, ``players``,
and ``rules``. Every key is present, and a disabled or failed section is
``null``.

``info`` is ``null`` or an object mirroring the public INFO event field names,
including nested ``extra`` and ``mod`` objects where present. Enum values are
serialized as their integer values and absent nullable fields are ``null``.

``players`` is ``null`` or a list of objects mirroring :class:`Player` fields:
``index``, ``name``, ``score``, and ``duration``.

If all rule names and values decode as strict UTF-8, ``rules`` is an object of
string keys to string values. Otherwise both keys and values use deterministic
byte escaping: bytes ``0x20`` through ``0x7E`` become their ASCII character and
every other byte becomes a lowercase ``\xNN`` escape. JSON whitespace and
indentation are not contractual.

Text output
-----------

Text output is human-oriented; spacing, ordering, and timestamps are not
contractual. It prints one section for each selected section that succeeded,
using ``A2S_INFO:``, ``A2S_PLAYER:``, and ``A2S_RULES:`` headings, public field
values, one line per player, and one line per rule.

Rules use the same all-or-nothing UTF-8 decision as JSON output. If any rule
name or value is invalid UTF-8, every rule name and value in that section uses
byte escaping. Newlines and control characters are escaped in all displayed
text fields so each player and rule occupies one output line. Long rule values
may be truncated after escaping.
