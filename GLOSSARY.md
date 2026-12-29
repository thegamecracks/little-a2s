# little-a2s

The domain vocabulary for `little-a2s` and its specification: the client side of
Valve's A2S server-query protocol.

## Specification

**Specification**: The normative contract for how `little-a2s` is intended to
behave, independent of the current **implementation**. _Avoid_: Docs,
documentation, design

**Implementation**: The code currently shipping in the package, which may differ
from the **specification**. _Avoid_: Library, codebase

**Requirement**: A single normative statement in the **specification**,
identified by a stable **requirement ID**. _Avoid_: Rule, clause

**Requirement ID**: The stable label combining a document prefix and number (for
example `WIRE-003`) that identifies one **requirement** for tests and review.
_Avoid_: Spec number, ticket

**Unspecified behavior**: Behavior the **specification** has deliberately not
decided, recorded as a **UNSPEC entry**; tests must not assert either acceptance
or rejection. _Avoid_: Undefined behavior, TODO, open question

**UNSPEC entry**: A numbered register item in `spec/unspecified.md` describing
one case of **unspecified behavior**. _Avoid_: Gap, known issue

**Known gap**: An observed difference between the current **implementation** and
the **specification**, which does not weaken any **requirement**. _Avoid_: Bug
list, defect

## Wire protocol

**Datagram**: The bytes of one UDP datagram on the wire, including any framing
header. _Avoid_: Packet, message, frame

**Packet**: A value object describing either an outbound **request** or a
**framing header**; its serialized bytes are sent as or embedded in a
**datagram**. _Avoid_: Datagram, message, frame

**Request**: A client asking the server for INFO, PLAYER, or RULES; its
serialized form is a **packet**. _Avoid_: Query, command

**Request exchange**: One **request** from its first **packet** send through any
**challenge value** updates to its final **event** or failure. _Avoid_: Query,
call, transaction

**Response**: The complete inbound result for one **request**: a simple
datagram's **payload**, or a fully assembled multipart **payload**. _Avoid_:
Reply, result, answer

**Simple response**: A **response** carried entirely in one **datagram** without
multipart framing.

**Multipart response**: A **response** carried across multiple **parts** that
must be assembled before its **payload** can be parsed.

**Part**: One **datagram** belonging to a **multipart response**. _Avoid_:
Fragment, chunk, packet

**Framing header**: The leading bytes of a **datagram** that declare whether it
is a **simple response** or a **multipart response** and carry any multipart
metadata. _Avoid_: Packet header, prefix

**Dialect**: One of the two framing dialects, **Source framing** or
**Goldsource framing**. _Avoid_: Variant, mode

**Source framing** and **Goldsource framing**: The two multipart framing
dialects, distinguished only by how they encode multipart headers. _Avoid_:
Engine, protocol variant

**Payload**: The bytes after the **framing header**: a whole simple datagram
body, or the concatenation of all **parts** of a **multipart response**. Its
first byte is the **format selector**. _Avoid_: Body, data, content

**Format selector**: The first byte of a **payload**, identifying which payload
format follows. _Avoid_: Type byte, opcode, header

**Challenge payload**: A **payload** carrying only a new **challenge value**.

**Source INFO payload**: A **payload** carrying Source server information,
including optional extra data fields.

**Goldsource INFO payload**: A **payload** carrying Goldsource server
information, including an optional mod record.

**Players payload**: A **payload** carrying a list of player records.

**Rules payload**: A **payload** carrying rule entries as raw byte names and
values.

**Challenge value**: The signed 32-bit token stored on the protocol and sent in
every subsequent **request**; receiving a **challenge payload** replaces it.
_Avoid_: Nonce, token

**Multipart buffer**: An in-progress **multipart response** stored by response
ID until all **parts** arrive, it is invalidated, or it is removed after
assembly.

## Events

**Event**: The typed, parsed form of one successful **response payload**.
_Avoid_: Response, result, message

**Target event**: The **event** type a specific **request** is waiting for.

**Challenge event**: The **event** emitted alongside updating the
**challenge value**; it is never a **target event** for INFO, PLAYER, or RULES
requests. _Avoid_: Challenge response

**Unrelated event**: A well-formed non-challenge **event** that matches no
pending **request**; it is discarded without affecting the **request**. _Avoid_:
Late response, stray packet

## Addresses and clients

**Address identity**: The canonical numeric host plus port identifying a server
address. IPv6 flow-info and scope-id are not part of it. _Avoid_: Address key,
endpoint

**Connected client**: A client tied to one default remote address that forbids
explicit request addresses. _Avoid_: Bound client

**Unconnected client**: A client with no default remote address that requires an
explicit **request address** for every **request**. _Avoid_: Bound socket,
serverless client

**Default remote address**: The single server address stored on a
**connected client**.

**Request address**: The server address a particular **request** is sent to,
either the **default remote address** or an explicit argument.

**Known address**: An address for which a protocol instance exists, created when
a **request** first uses it.

**Unknown address**: An address with no protocol instance; datagrams from it are
ignored completely.

**Request key**: The `(address, target event type)` pair that allows at most one
**active request** at a time.

**Active request**: A **request** holding its **request key** for its entire
lifecycle, including challenge retries, while sent and awaiting a response.

**Queued request**: A **request** waiting for the **active request** on the same
**request key** to finish, fail, or be canceled.

**Request scheduler**: The client mechanism that grants each **request key** to
one **active request** and queues additional **requests** in FIFO order.
_Avoid_: Request pool, mutex, lock

## CLI

**CLI query**: One invocation of the CLI against one address, requesting the
selected sections sequentially and producing a **query outcome**. _Avoid_: Run,
job

**Query outcome**: The section results and ordered failures collected from one
**CLI query**. _Avoid_: Report, result bundle

## Arma 3 rules

**Rule entry**: One name/value pair in a **Rules payload**.

**Chunk**: A **rule entry** whose two-byte name encodes a one-based index and
final index, carrying part of an **Arma payload**. _Avoid_: Part, fragment

**Chunk assembly**: Reconstructing the concatenated chunk data from all
**chunk** entries in a **Rules payload**, independent of mapping order.

**Arma payload**: The translated byte stream resulting from **chunk assembly**
and **escape translation**, parsed into Arma 3 server details; it is not a wire
**payload**. _Avoid_: Payload, translated payload

**Escape translation**: The single left-to-right pass that decodes escape
sequences in assembled chunk data into the **Arma payload**.

**Mod record**: An entry in the **Arma payload** describing one Arma 3 mod,
including its Steam ID, name, hash, and DLC flag.

**Signature**: A byte string entry in the **Arma payload** following the mod
records.

**DLC hash**: One hash value corresponding to a set bit in the Arma 3 DLC flag,
preserved even for unnamed bits.

## Value objects and parsing

**Value object**: An exported data type whose field-based equality and
immutability rules are contractual. _Avoid_: Model, struct

**Collection-bearing value object**: A **value object** that holds a
caller-supplied collection and is therefore mutable and not required to be
hashable. _Avoid_: Container, mutable dataclass

**Public parser seam**: A documented entry point that parses protocol data
directly, outside the protocol and client interfaces. _Avoid_: Parser API,
helper function

**Top-level parser**: A **public parser seam** that consumes one complete
payload and rejects trailing data.

**Nested record helper**: A **public parser seam** that consumes exactly one
nested record and leaves enclosing fields on the supplied reader. _Avoid_:
Sub-parser, inner parser
