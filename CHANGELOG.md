# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/) and this
project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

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

[Unreleased]: https://github.com/thegamecracks/little-a2s/compare/v0.7.3...HEAD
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
