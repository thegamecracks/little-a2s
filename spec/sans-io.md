# Sans-I/O protocol

`A2SClientProtocol` and `A2SGoldsourceClientProtocol` implement the client side
of A2S without owning sockets or event loops. Callers feed received datagrams
into `receive_datagram()` and obtain outbound packet value objects from
`info()`, `players()`, and `rules()`.

**PROTO-001:** A protocol instance starts with `challenge = -1`, an empty event
queue, and no buffered multipart responses. `challenge` is a public integer
attribute and controls the challenge field of every subsequent packet created by
that protocol. Passing `challenge=` to the constructor sets the initial value.

**PROTO-002:** `info()`, `players()`, and `rules()` return new
`ClientPacketInfo`, `ClientPacketPlayers`, and `ClientPacketRules` objects
carrying the protocol's current `challenge`. Calling them does not alter
protocol state.

**PROTO-003:** `events_received()` returns all queued events in the order they
were emitted since the previous call, then clears the queue. Calling it again
without new datagrams returns an empty list.

**PROTO-004:** `invalidate_response(id)` removes and returns the buffered
`MultiPartResponse` for that exact ID, or returns `None` when none is stored. It
does not affect any other ID.

**PROTO-005:** `receive_datagram(data)` is atomic. If it succeeds, it may update
`challenge`, multipart buffers, and the event queue. If it raises, `challenge`,
every multipart buffer, and the event queue MUST be identical to their state
before the call. Parsing errors are raised as `PayloadError`, never as raw
`EOFError` or `ValueError`.

**PROTO-006:** A successfully parsed datagram produces at most one event. A
complete multipart response produces its single event only after all parts have
been assembled and the assembled payload has been parsed successfully. Partial
parts do not produce events.

**PROTO-007:** `A2SClientProtocol` accepts a keyword-only `dialect` argument
defaulting to `Dialect.SOURCE`, and exposes it as the public `dialect`
attribute. `A2SGoldsourceClientProtocol` pins `Dialect.GOLDSOURCE`. Both
recognize every payload type in WIRE-006. The only protocol difference is
multipart header decoding: `Dialect.SOURCE` uses Source multipart framing and
`Dialect.GOLDSOURCE` uses Goldsource multipart framing.

## Multipart state

**PROTO-008:** A `MultiPartResponse` has public attributes `id` (`int`), `total`
(`int`), `compressed` (`Compression | None`), and `payloads`
(`dict[int, bytes]`, defaulting to an empty dict). It is mutable and excluded
from the frozen value-object contract. `id` and `compressed` retain the full raw
ID including the Source compression bit and the compression metadata from the
response.

**PROTO-009:** `MultiPartResponse.add(header, payload)` validates, in any order,
that:

- `header.id == self.id`
- `header.total == self.total`
- `0 <= header.current < self.total`
- `self.total > 0`
- `header.current` is not already present in `payloads`
- if `header` is a `MultiHeader`, its `compressed` value equals
  `self.compressed`

If any check fails, it raises `PayloadError` and leaves `payloads` unchanged. On
success it stores the payload under `header.current`.

**PROTO-010:** `MultiPartResponse.assemble()` raises `PayloadError` when
`total <= 0`. Otherwise it returns `None` while the stored keys are a proper
subset of `0..total-1`. If `payloads` contains any key outside `0..total-1`
(including after caller mutation of the public dict), it raises `PayloadError`
and leaves parts unchanged. When the key set is exactly `0..total-1`, it
concatenates payloads in ascending index order. For compressed responses it then
decompresses the bytes with bz2, checks that the decompressed length equals
`compressed.size`, and checks that the unsigned CRC32 equals
`compressed.checksum`; mismatch or any decompression failure raises
`PayloadError`. `assemble()` is idempotent: repeated calls on a complete
response return the same bytes without mutating parts. A failed `assemble()`
leaves parts unchanged.

**PROTO-011:** For a Source multipart response, metadata comes from the first
part that creates the buffered response and is fixed for that response. All
later parts with the same ID MUST have the same `id`, `total`, `size`, and
compression presence/size/checksum metadata. The protocol tracks the Source
`size` privately without adding a public `MultiPartResponse.size` field and
rejects mismatches before accepting a part. Any mismatch raises `PayloadError`.
Because `receive_datagram()` is atomic, such an error MUST NOT invalidate,
remove, or modify the existing response. `MultiPartResponse.add()` validates its
public invariants and, when given a `MultiHeader`, compression equality; a
`MultiGoldsourceHeader` carries no compression metadata. Protocols only pass
headers from their own framing dialect to `add()`.

**PROTO-012:** On successful complete assembly and successful payload parsing,
the protocol removes the buffered response for that ID before queueing its
event. After that, a later part with the same ID starts a new response. Callers
may call `invalidate_response()` after their own timeout to discard an
incomplete response.

## Payload handling

**PROTO-013:** A valid challenge payload (`0x41`) updates `protocol.challenge`
to the new signed 32-bit value and appends a `ClientEventChallenge` to the event
queue. The event is observable in addition to updating protocol state.

**PROTO-014:** A valid Source INFO payload appends a `ClientEventInfo`; a valid
Goldsource INFO payload appends a `ClientEventGoldsourceInfo`; a valid players
payload appends a `ClientEventPlayers`; and a valid rules payload appends a
`ClientEventRules`.

**PROTO-015:** The protocol does not filter payloads by which request method
created the last packet. If a valid payload of any recognized type arrives, it
is parsed and emitted. A malformed payload raises `PayloadError` and, through
PROTO-005, leaves all protocol state and queued events unchanged.

**PROTO-016:** Multipart responses with interleaved IDs are tracked
independently. Parts may arrive in any order and multiple response IDs may be
incomplete at the same time. `total == 0`, out-of-range `current`, duplicate
indices, mismatched total/ID against an existing response, malformed compression
metadata, and extra trailing bytes after a parsed payload are malformed.
