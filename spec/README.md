# little-a2s specification

This directory is the normative specification of how `little-a2s` is intended to
behave. It is not a description of the current implementation. Tests must assert
this specification even when the current implementation fails them.

Requirement IDs are stable references for tests and review. The keywords
**MUST**, **MUST NOT**, **SHOULD**, and **MAY** are used as described by RFC
2119. A requirement without an explicit keyword is normative in the same way as
**MUST**.

Examples and byte vectors are non-normative unless a requirement explicitly
refers to them. `known-gaps.md` records observed differences between this
specification and the current implementation; it does not weaken any
requirement. `unspecified.md` lists behavior that has not been decided and MUST
NOT be asserted by tests.

## Documents

| Document | Contract area |
| --- | --- |
| `README.md` | Public API, value-object rules, errors, conventions |
| `wire-format.md` | Byte layouts, packet parsing, reader contract |
| `sans-io.md` | Stateful protocol parsing, multipart assembly, event queue |
| `sync-client.md` | Synchronous client and shared request semantics |
| `async-client.md` | Asyncio client lifecycle, concurrency, and requests |
| `arma3-rules.md` | Arma 3 / Real Virtuality rules decoding |
| `cli.md` | `python -m little_a2s` behavior and JSON schema |
| `unspecified.md` | Undecided behavior that tests must not cover |
| `known-gaps.md` | Current implementation mismatches, non-normative |

## Public API boundary

The following top-level names exported by `little_a2s` are the public API:

- Clients: `A2S`, `A2SGoldsource`, `AsyncA2S`, `AsyncA2SGoldsource`
- Client helpers: `filter_type`, `first`, `last`
- Errors: `Error`, `PayloadError`, `ChallengeError`
- Events and value types: `Event`, `ClientEvent`, `ClientEventChallenge`,
  `ClientEventGoldsourceInfo`, `ClientEventInfo`, `ClientEventPlayers`,
  `ClientEventRules`, `ExtraInfo`, `GoldsourceMod`, `GoldsourceModDLL`,
  `GoldsourceModType`, `Player`, `ServerType`, `Environment`, `Visibility`,
  `VAC`
- Headers: `Compression`, `Header`, `HeaderType`, `MultiGoldsourceHeader`,
  `MultiHeader`, `SimpleHeader`
- Packets: `Packet`, `ClientPacket`, `ClientPacketInfo`, `ClientPacketPlayers`,
  `ClientPacketRules`
- Protocol utilities: `Dialect`, `A2SClientProtocol`,
  `A2SGoldsourceClientProtocol`, `MultiPartResponse`
- Reader utilities: `Readable`, `Reader`
- Arma 3 types: `Arma3DLC`, `Arma3Difficulty`, `Arma3Mod`, `Arma3Rules`
- `__version__`, which MUST be a valid version string for the installed
  distribution; its value is not specified
- The module entry point `python -m little_a2s` described in `cli.md`

**API-001:** Top-level exports listed above, the module entry point, and public
methods/attributes explicitly described by this specification are contractual.
Names that exist only in submodules are not public API, and private attributes
are not contractual.

**API-012:** The public direct parser seams are:

- Top-level payload parsers, each starting after the WIRE-006 selector byte:
  `ClientEventChallenge.from_reader(reader)`,
  `ClientEventInfo.from_reader(reader)`,
  `ClientEventGoldsourceInfo.from_reader(reader)`,
  `ClientEventPlayers.from_reader(reader)`, and
  `ClientEventRules.from_reader(reader)`, plus `Arma3Rules.from_rules(...)`.
  These consume the complete payload/assembled rules and reject trailing data.
- Nested record helpers: `ExtraInfo.from_reader(reader, flag)`,
  `GoldsourceMod.from_reader(reader)`, and `Arma3Mod.from_reader(reader)`. These
  consume exactly their own record and leave enclosing fields on the supplied
  reader; they do not inspect for trailing data.
- `Arma3Difficulty` uses `from_int(n)`. The base `ClientEvent` has no
  `from_reader()`.

When called directly, these methods raise `EOFError` for truncation and
`ValueError` for malformed data (including trailing data for top-level parsers).
Protocol and client interfaces translate those failures to `PayloadError`.

## Value objects and dataclasses

**API-002:** Every exported dataclass MUST be keyword-only and use slots, so it
has no `__dict__` attribute. Field-based dataclass equality is contractual.
`Event` and `ClientEvent` are plain slotted marker base classes, not
dataclasses, so concrete events may be frozen while collection-bearing events
remain mutable.

**API-003:** Exported dataclasses without collection-valued fields MUST be
frozen. Assigning to one of their fields raises
`dataclasses.FrozenInstanceError`. They are hashable when all their field values
are hashable, following normal frozen-dataclass rules.

**API-004:** The collection-bearing exported dataclasses `ClientEventPlayers`,
`ClientEventRules`, and `Arma3Rules` MUST be keyword-only and use slots, but
MUST NOT be frozen. Their collection fields are annotated with immutable
interfaces (`Sequence` or `Mapping`), but constructors retain the caller's
backing collection without copying or converting it. Attribute reassignment
remains allowed on these classes. Because their backing collections may be
mutable, they are not required to be hashable.

**API-005:** Manual construction of a public dataclass does not perform extra
domain validation or runtime type enforcement beyond normal Python behavior.
Wire parsing is where packet-domain validation happens. `MultiPartResponse` is a
fourth exception to the frozen value-object contract: it is keyword-only and
slotted, but mutable and not frozen; it is a stateful utility rather than an
immutable event/value object.

**API-006:** `ClientPacket` and its subclasses are value objects whose bytes
representation is defined in `wire-format.md`. `ClientEventPlayers` implements
`Sequence[Player]` over its `players` field. `ClientEventRules` implements
`Mapping[bytes, bytes]` over its `rules` field and provides
`decode() -> dict[str, str]`, which decodes every key and value with strict
UTF-8 and propagates `UnicodeDecodeError` on invalid data.

## Value object field reference

All fields below are keyword-only. Exported dataclasses are frozen and slotted
as required by API-002/API-003, except for the three collection-bearing
dataclasses (`ClientEventPlayers`, `ClientEventRules`, `Arma3Rules`), which are
slotted but mutable, and `MultiPartResponse`, which is slotted, mutable, and
documented in `sans-io.md`. `Event` and `ClientEvent` are plain slotted base
classes rather than dataclasses. Fields with a default may be omitted at
construction; other fields are required.

| Class | Fields |
| --- | --- |
| `Header`, `SimpleHeader` | no fields |
| `Compression` | `size: int`, `checksum: int` |
| `MultiHeader` | `id: int`, `current: int`, `total: int`, `size: int`, `compressed: Compression \| None` |
| `MultiGoldsourceHeader` | `id: int`, `current: int`, `total: int` |
| `ExtraInfo` | `port: int \| None = None`, `steam_id: int \| None = None`, `spectator_port: int \| None = None`, `spectator_name: str \| None = None`, `keywords: str \| None = None`, `game_id: int \| None = None` |
| `GoldsourceMod` | `link: str`, `download_link: str`, `version: int`, `size: int`, `type: GoldsourceModType`, `dll: GoldsourceModDLL` |
| `Player` | `index: int`, `name: str`, `score: int`, `duration: float` |
| `Event`, `ClientEvent` | slotted marker base classes, no fields |
| `ClientEventChallenge` | `challenge: int` |
| `ClientEventInfo` | `protocol: int`, `name: str`, `map: str`, `folder: str`, `game: str`, `id: int`, `players: int`, `max_players: int`, `bots: int`, `type: ServerType`, `environment: Environment`, `visibility: Visibility`, `vac: VAC`, `version: str`, `extra: ExtraInfo \| None` |
| `ClientEventGoldsourceInfo` | `address: str`, `name: str`, `map: str`, `folder: str`, `game: str`, `players: int`, `max_players: int`, `protocol: int`, `type: ServerType`, `environment: Environment`, `visibility: Visibility`, `mod: GoldsourceMod \| None`, `vac: VAC`, `bots: int` |
| `ClientEventPlayers` | `players: Sequence[Player]` |
| `ClientEventRules` | `rules: Mapping[bytes, bytes]` |
| `Packet` | no fields |
| `ClientPacket` | `header: bytes`, `payload: bytes`, `challenge: int` |
| `ClientPacketInfo`, `ClientPacketPlayers`, `ClientPacketRules` | `challenge: int = -1`; fixed non-init `header`/`payload` |
| `MultiPartResponse` | `id: int`, `total: int`, `compressed: Compression \| None`, `payloads: dict[int, bytes]` (default empty dict); mutable, see `sans-io.md` |
| `Arma3Rules` | `version: int`, `overflow: int`, `dlc: Arma3DLC`, `difficulty: Arma3Difficulty`, `dlc_hashes: Sequence[int]`, `mods: Sequence[Arma3Mod]`, `signatures: Sequence[str]`, `description: str \| None = None` |
| `Arma3Mod` | `hash: int`, `dlc: bool`, `steam_id: int`, `name: str` |
| `Arma3Difficulty` | `difficulty: int`, `skill: int`, `advanced_flight_model: bool`, `third_person_view: bool`, `weapon_crosshair: bool` |

Enum value objects use these exact members and integer values:

| Enum | Members and values |
| --- | --- |
| `HeaderType` | `SIMPLE = -1`, `MULTI = -2` |
| `ServerType` | `DEDICATED = ord("d")`, `LISTEN = ord("l")`, `RELAY = ord("p")` |
| `Environment` | `LINUX = ord("l")`, `WINDOWS = ord("w")`, `MACOS_M = ord("m")`, `MACOS_O = ord("o")` |
| `Visibility` | `PUBLIC = 0`, `PRIVATE = 1` |
| `VAC` | `INSECURE = 0`, `SECURE = 1` |
| `GoldsourceModType` | `SINGLE_AND_MULTIPLAYER = 0`, `MULTIPLAYER_ONLY = 1` |
| `GoldsourceModDLL` | `NATIVE = 0`, `EXTENSION = 1` |
| `Arma3DLC` | `KART = 0x1`, `MARKSMEN = 0x2`, `HELI = 0x4`, `CURATOR = 0x8`, `EXPANSION = 0x10`, `JETS = 0x20`, `ORANGE = 0x40`, `ARGO = 0x80`, `TACOPS = 0x100`, `TANKS = 0x200`, `CONTACT = 0x400`, `ENOCH = 0x800`, `ART_OF_WAR = 0x1000` |

Closed enum fields reject unknown wire values with `PayloadError`; unknown
`Arma3DLC` bits are preserved as described in `arma3-rules.md`.

## Errors

**API-007:** The library-defined exception hierarchy is:

- `Error(Exception)`
- `PayloadError(ValueError, Error)`: malformed A2S data received from a peer
- `ChallengeError(Error)`: the server repeatedly challenged a client without
  returning the requested response
- Concrete subclasses of `Error`, `PayloadError`, `ValueError`, `TypeError`,
  `RuntimeError`, and `OSError` for specific failure modes, exported from
  `little_a2s`

Each concrete exception subclasses the general exception type it refines
(`Error`, `PayloadError`, the previously raised standard exception, or both).
Its formatted message is available as `str(exc)` and as the sole element of
`exc.args`; contextual values are exposed as public attributes.

**API-008:** Malformed data encountered by a protocol or client MUST raise a
`PayloadError`. Low-level `EOFError` or `ValueError` from internal parsing MUST
NOT leak through protocol or client interfaces. Public `Reader` methods retain
their own documented standard exceptions, and Arma 3 parsing raises `EOFError`
for truncation and `ValueError` for malformed data.

**API-009:** Misused API arguments raise `TypeError`; lifecycle misuse raises
`RuntimeError` unless a more specific requirement says otherwise; socket/network
failures retain `OSError` or `TimeoutError`. Tests MUST assert the minimum
documented exception type with `isinstance`, not exact concrete class identity.
Future library exceptions MUST subclass an existing public exception they refine
so existing `except` clauses remain compatible.

## Public utility functions

**API-010:** `filter_type(t, it, /)` lazily yields, in iteration order, each
element of `it` for which `isinstance(element, t)` is true. `t` may be a type or
a tuple of types. `first(t, it, /)` returns the first matching element or
`None`; `last(t, it, /)` returns the last matching element or `None`. All three
propagate exceptions from iterating `it`.

## Runtime constraints

**RUNTIME-001:** The package supports Python 3.11 and newer and has no runtime
third-party dependencies. Network I/O uses UDP datagrams. The provided async
client uses asyncio only; the sans-I/O protocol is event-loop agnostic.

**RUNTIME-002:** Documented signature defaults are contractual, including
`timeout=3.0` for synchronous client constructors and `timeout=1.0` for the CLI.

## Non-contractual details

**API-011:** Exact exception message text, normal `repr()`/`str()` output
(including enum repr text), logging output, private attributes, internal buffer
sizes, and performance characteristics are not contractual. Mapping equality
follows mapping semantics rather than insertion order; rule iteration order is
not promised. Arma 3 chunk assembly sorts independently of mapping order as
specified by ARMA-003.
