# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/) and this
project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

This release comes with a lot of new features and bug fixes, including support for 9 previously-incompatible games, a stricter parser, a new exception hierarchy, and new tutorials/guides following the [Diátaxis](https://diataxis.fr/) framework. Our test suite was also expanded to 100% coverage. See [Game compatibility](https://little-a2s.readthedocs.io/en/latest/compatibility.html) for tested games, and [v1.0.0b1](https://github.com/thegamecracks/little-a2s/releases/tag/v1.0.0b1) for additional release notes.

> [!CAUTION]
>
> This release was heavily AI-assisted. The last version to be LLM-free is [v0.7.3](https://github.com/thegamecracks/little-a2s/tree/v0.7.3).

**Migration from 0.7.x:**

See the [migration guide](https://little-a2s.readthedocs.io/en/latest/howto/migrate.html#migrate-v1-0) for complete upgrade steps. The breaking changes most likely to affect you are:

- Value objects are frozen and slotted. Use `dataclasses.replace()` or build a new object instead of mutating them.
- Unconnected clients reject hostname request addresses. Use `.from_addr()` or resolve the hostname first.
- Parsing and Arma 3 rules validation are stricter, and failures raise specific exception subclasses.
- `little_a2s.enums` and `little_a2s.client.constants` moved to internal module names, and public submodules define `__all__`.

### Added

- Add the `A2SClientProtocolLike` structural interface and injectable `protocol_factory` support to sync and async clients, with a public `default_protocol_factory` class attribute for custom protocol implementations.
- Add a migration guide covering v0.7.x to v1.0.0.
- Export `ClientFactory` from `little_a2s.cli`, and export `Address` and `MultiAnyHeader` from `little_a2s`.
- Add a full exception hierarchy overview to the errors reference.
- Add a tutorial for querying several servers concurrently with asyncio.
- Add a tutorial for building a Trio client with the Sans-I/O protocol.
- Add an explanation of why unconnected clients reject hostname request addresses, including the asyncio datagram endpoint matrix from opengsq/opengsq-python#51, and link it from the concurrent servers tutorial.
- Add per-page meta descriptions to the documentation so generated `llms.txt` summaries describe each page accurately.
- Reuse the HTML doctrees for the Markdown sub-build to speed up documentation builds.
- Add `Reader.ensure_eof()` for top-level parsers to reject unread trailing bytes through the public reader interface.

### Changed

- **Breaking:** Define `__all__` on public submodules, so wildcard imports only include their documented public exports rather than internal names or imported dependencies.
- **Breaking:** Mark `little_a2s.client.constants` module as internal, renaming to `little_a2s.client._constants`.
- **Breaking:** Mark `little_a2s.enums` module as internal, renaming to `little_a2s._enums`.
- Replace the monitoring how-to guide with per-server timeout and dual-stack guidance in the concurrent servers tutorial and client lifecycle explanation.

### Fixed

- Preserve IPv6 flow-info and scope-id when connected async clients resolve hostnames with `from_addr()`.

## [1.0.0b1] - 2026-12-30

> [!CAUTION]
>
> This release was heavily AI-assisted.

little-a2s 1.0.0b1 adds a command-line interface, a structured exception hierarchy, dialect-aware multipart framing, and optional DayZ server descriptions. It also brings the sync, async, sans-I/O, parser, and CLI behavior in line with the documented contracts.

**Migration from 0.7.x:**

- If you use `.from_ipv4()` or `.from_ipv6()` unconnected clients, make sure you resolve hostnames to IP addresses before passing it to the `info()` / `players()` / `rules()` request methods, since hostnames are now explicitly forbidden to avoid [unreliable requests](https://github.com/opengsq/opengsq-python/issues/51#issuecomment-3503920192) across proactor and selector event loops. The `.from_addr()` factory still resolves hostnames as normal.
- Events, headers, packets, and `Player` dataclasses are now frozen and hashable. No mutation allowed.
- `A2SClientProtocol.invalidate_response(id=...)` is renamed to `response_id=...`.
- If you were sharing the async client across two event loops... don't do that

### Added

- Add the `python -m little_a2s HOST:PORT` command-line interface and the callable `little_a2s.cli.main(argv=None, *, client_factory=None)` entry point. It supports section toggles (`--info`/`--no-info`, `--players`/`--no-players`, `--rules`/`--no-rules`), `text`/`json`/`none` output formats, `--goldsource`, `--strict`, `--timeout` (default 1.0 second), and `-v`/`--verbose`. Logs use INFO level by default, non-strict mode logs query failures and continues, `--strict` aborts on the first failure with exit status 1, and JSON output preserves UTF-8.
- Add `Dialect` (`SOURCE`, `GOLDSOURCE`) and the keyword-only `A2SClientProtocol(dialect=...)` option for selecting Source or Goldsource multipart framing. `A2SGoldsourceClientProtocol` pins the Goldsource dialect.
- Add 49 concrete public exception subclasses for multipart/payload, reader, Arma 3, address, socket, and client lifecycle failures, including `UnknownEnumValueError` for invalid enum values. They are exported from `little_a2s` with public context attributes (such as trailing bytes, missing or unexpected chunk indices, invalid indices, and escape offsets) and pickle support. The hierarchy refines the existing `Error`, `PayloadError`, and standard exception types, so broad `except` clauses keep working. See the API documentation for the full hierarchy.
- Add `Arma3Rules.description` for the optional DayZ version 2 server description.
- Add return-type overloads for `A2SGoldsource.info()` and `AsyncA2SGoldsource.info()`.
- Annotate collection fields on `ClientEventPlayers`, `ClientEventRules`, and `Arma3Rules` with `Sequence` or `Mapping`, while retaining caller-provided backing collections.
- Add a "Query your first server" tutorial for new users.
- Add a how-to guide for querying Arma 3 server mods, DLC, and signatures.
- Add a how-to guide for monitoring many servers with shared async clients.
- Add a how-to guide for scripting server status checks from the CLI.
- Generate `llms.txt` and Markdown context files with `sphinx-llm` for agent-friendly documentation.

### Changed

- **Breaking:** Exported value-object dataclasses are now keyword-only and slotted. Immutable value objects are frozen and hashable, `Event` and `ClientEvent` are plain slotted marker bases, and `MultiPartResponse` remains mutable with slots. Update code that mutates value objects or relies on `__dict__`.
- **Breaking:** `A2SClientProtocol.invalidate_response(id=...)` keyword calls are renamed to `response_id=...`; positional calls are unchanged.
- **Breaking:** Parsers and protocol interfaces now reject trailing data, unknown enum values, unknown extra-data flags, invalid mod presence bytes, invalid multipart metadata, and malformed compressed payloads. Protocol and client failures raise specific `PayloadError` subclasses with contextual messages (including the affected response, field, and observed values; `MalformedPayloadError` also summarizes the underlying cause), and `receive_datagram()` is atomic, so failed datagrams leave challenge, buffers, and queued events unchanged.
- **Breaking:** Sync and async clients now validate and canonicalize numeric request addresses and ignore IPv6 flow-info and scope-id differences for address identity. Synchronous clients additionally infer connected sockets with `getpeername()` and drop non-request-source datagrams before protocol lookup.
- **Breaking:** Async clients enforce single-loop lifecycle and loop affinity, roll back failed startup, close idempotently, and do not permit reuse after close. Same-address requests queue FIFO, and malformed-datagram `PayloadError` failures fan out to active requests for that address.
- **Breaking:** `Reader` loops over short reads for exact byte counts, validates separator arguments strictly (`0..255`), rejects non-readable inputs with `TypeError`, and raises specific parser errors. Direct parser methods still raise `EOFError` for truncation and `ValueError` for malformed data.
- **Breaking:** Arma 3 rule parsing validates complete one-based chunk sets independently of mapping order. It rejects unsupported versions, duplicate or missing chunks, malformed escape sequences, and invalid Steam ID lengths, and raises `DifficultyRangeError` from `Arma3Difficulty.from_int()` instead of an assertion failure. `Arma3Difficulty.from_int(0xFFFF)` is accepted, and mod names and signatures decode with UTF-8 replacement.
- Group documentation pages under section headings in the sidebar.
- Hide inherited `add_note` and `with_traceback` methods from the exception API docs.
- Move detailed client lifecycle, address, retry, concurrency, and shutdown documentation out of client docstrings into dedicated explanation and reference pages.
- Move wire format and multipart processing documentation out of protocol docstrings into dedicated explanation and reference pages.
- Move Arma 3 rules format and parsing documentation out of rules docstrings into dedicated explanation and reference pages.
- Move the exception model and malformed-response troubleshooting guidance from the exception reference into an explanation page.
- Document game compatibility, including tested server counts, supported game-specific A2S variations, and strict-rejection behavior.
- Document parsing exceptions and add troubleshooting guidance for malformed server responses.
- Document how timeout placement affects async startup and show how to give startup its own timeout.
- Document the project's AI-assistance disclosures in README and documentation.
- Document the CLI, full exception hierarchy, wire format, value-object semantics, lifecycle/concurrency contracts, and version history across the API reference and README.

### Fixed

- Fix CLI output escaping for rule and text fields, argument validation for addresses and timeouts, strict-mode empty stdout and exit status, per-invocation logging configuration, and short-circuiting when all sections are disabled.
- Fix Goldsource multipart header decoding so `current = byte >> 4` and `total = byte & 0x0F`, and fix Source compression-bit detection using the high bit of the response ID.
- Fix multipart reception atomicity, duplicate and out-of-range part validation, decompression/size/checksum errors, and stale buffered state after malformed datagrams.
- Fix sync and async client address validation, source-address filtering, async request scheduling, cancellation, transport loss, and challenge fanout edge cases.
- Fix Arma 3 chunk assembly order independence, escape translation, DayZ version 2 description parsing, and malformed UTF-8 handling in mod names and signatures.
- Accept Rust `A2S_PLAYER` responses that use `0xFF` as an overflow sentinel and append standard player records until EOF beyond the 255-player count limit.
- Accept uppercase ASCII server type and environment bytes in Goldsource `A2S_INFO` responses, mapping them to the existing enum members while still rejecting unknown values.
- Strip one optional nested `0xFFFFFFFF` simple-response header from assembled multipart payloads, after decompression and before selector dispatch, for both Source and Goldsource framing.

## [0.7.3] - 2026-04-29

### Changed

- Add project metadata keywords to improve discoverability
- Bump development and CI/CD dependencies

## [0.7.2] - 2026-02-04

### Fixed

- Tolerate malformed UTF-8 strings in most fields by replacing unknown characters with � (U+FFFD)
- Typo in multipart response log message

## [0.7.1] - 2025-11-27

### Fixed

- Improper parsing of DayZ rules when using the `Arma3Rules.from_rules()` method

## [0.7.0] - 2025-11-26

### Changed

- BREAKING CHANGE: Remove `A2SClientProtocol.packets_to_send()` method

  This is to simplify the Sans-IO API, as it was a holdover from my berconpy project and is not useful for the A2S protocol which doesn't require replying to server packets. This should have no visible impact on usage of the `A2S` and `AsyncA2S` clients.

### Fixed

- `PayloadError` exceptions not being propagated by `AsyncA2S` request methods (`.info()`, `.players()`, `.rules()`)

  Concurrent, pending requests to one address can raise the same PayloadError if any received packet is malformed.

## [0.6.0.post2] - 2025-11-24

### Changed

- Undocumented `TimeoutError` in `AsyncA2S` methods since the fake `TimeoutError` for repeated challenges was replaced in v0.6.0 with `ChallengeError`, leaving actual timeouts to be defined by the caller with `asyncio.timeout()` or equivalent

## [0.6.0.post1] - 2025-11-22

### Changed

- Documented the `TypeError` exceptions added in v0.6.0 for `A2S.info()`, `.players()`, and `.rules()`

## [0.6.0] - 2025-11-22

### Added

- `Error`, `PayloadError`, and `ChallengeError` exception classes

### Changed

- BREAKING CHANGE: Raise `TypeError` instead of `ValueError` when constructing the `A2S` client with a non-UDP socket
- BREAKING CHANGE: Raise `ChallengeError` instead of `TimeoutError` when a server repeatedly challenges the `A2S` and `AsyncA2S` clients
- BREAKING CHANGE: Raise `TypeError` when improperly passing `addr=` arguments to `A2S` methods, similar to `AsyncA2S`
- Raise `PayloadError` as a subclass of `ValueError` when passing malformed packets to `A2SClientProtocol.receive_datagram()`
- Refactor some `A2S` internals to more closely mimic its `AsyncA2S` counterpart

### Fixed

- `A2S` potentially sending a redundant request packet just before raising `TimeoutError`, only when a server repeatedly replies with the wrong response

## [0.5.2] - 2025-11-07

### Fixed

- Regression in v0.5.1 where `A2S.players()` would always raise `TimeoutError` when server responded with an empty list of players

## [0.5.1] - 2025-11-07

### Changed

- Support sequence protocol with `ClientEventPlayers` instances
- Support mapping protocol with `ClientEventRules` instances

## [0.5.0] - 2025-11-07

### Added

- `AsyncA2S` and `AsyncA2SGoldsource` asyncio client implementations

  The implementation of these classes should be more robust than the sync clients, particularly when sending to multiple addresses concurrently.

### Changed

- BREAKING CHANGE: Remove `A2S.events_received()` method and event cache
- BREAKING CHANGE: Remove `A2S(challenge=)` parameter
- Allow passing `addr` to A2S methods as positional arguments

## [0.4.0] - 2025-11-06

### Added

- `A2S.from_ipv4()` and `A2S.from_ipv6()` class methods to create queries with unconnected UDP sockets
- `addr=` parameters for `A2S.info()`, `.players()`, `.rules()`, and `.events_received()`

### Fixed

- Potential `TimeoutError` with `A2S` when receiving a multi-packet response

## [0.3.0] - 2025-11-06

### Added

- Parsers for binary Arma 3 / DayZ rules: `Arma3Rules`, `Arma3DLC`, `Arma3Difficulty`, `Arma3Mod`

### Changed

- Reorganized documentation's API reference into pages
- Tweaked rendering of typehints in documentation

### Fixed

- Missing length check in examples/async_protocol.py

## [0.2.1] - 2025-11-06

### Added

- `A2S.from_addr(prefer_ipv4=)` parameter to choose IPv4 addresses over IPv6, enabled by default

## [0.2.0] - 2025-11-06

### Added

- `A2S` and `A2SGoldsource` synchronous client implementations
- [Read The Docs](https://little-a2s.rtfd.io/) documentation
- Module-level `__version__` attribute
- Additional test payloads from different games

### Changed

- BREAKING CHANGE: Move A2S protocols from client.py to protocol.py
- BREAKING CHANGE: Rename `A2SGoldsourceClientProtocol` to `A2SGoldsourceClientProtocol`
- BREAKING CHANGE: Remove `MultiPartResponse.current` attribute

### Fixed

- A2S_RULES count not being parsed correctly, leading to keys/values being swapped (off by 1 byte)
- `EOFError` not being replaced with `ValueError` in `A2SClientProtocol.receive_datagram()`

## [0.1.0] - 2025-11-05

### Added

- Initial release of `little-a2s`, implementing the A2S protocol with automated tests
- Installation from PyPI with `pip install little-a2s`

[Unreleased]: https://github.com/thegamecracks/little-a2s/compare/v1.0.0b1...HEAD
[1.0.0b1]: https://github.com/thegamecracks/little-a2s/compare/v0.7.3...v1.0.0b1
[0.7.3]: https://github.com/thegamecracks/little-a2s/compare/v0.7.2...v0.7.3
[0.7.2]: https://github.com/thegamecracks/little-a2s/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/thegamecracks/little-a2s/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/thegamecracks/little-a2s/compare/v0.6.0.post2...v0.7.0
[0.6.0.post2]: https://github.com/thegamecracks/little-a2s/compare/v0.6.0.post1...v0.6.0.post2
[0.6.0.post1]: https://github.com/thegamecracks/little-a2s/compare/v0.6.0...v0.6.0.post1
[0.6.0]: https://github.com/thegamecracks/little-a2s/compare/v0.5.2...v0.6.0
[0.5.2]: https://github.com/thegamecracks/little-a2s/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/thegamecracks/little-a2s/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/thegamecracks/little-a2s/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/thegamecracks/little-a2s/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/thegamecracks/little-a2s/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/thegamecracks/little-a2s/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/thegamecracks/little-a2s/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/thegamecracks/little-a2s/releases/tag/v0.1.0
