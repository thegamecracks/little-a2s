---
name: sansio
description: Design, review, or refactor Python protocol code as sans-IO (I/O-free). Use when implementing a protocol parser or state machine, reviewing protocol code for leaked sockets, event loops, clocks, or other ambient dependencies, designing an adapter between a protocol core and a transport, or deciding how to test protocol logic deterministically.
---

# Sans-IO Protocol Design

A **sans-IO** protocol implementation converts between bytes and protocol events
using synchronous, non-blocking functions. The core owns parsing, encoding, and
protocol state. Its caller owns the transport, scheduling, timing, and retries.

Keep the core a pure state machine over buffers and events, and put all I/O and
async flow control in a thin adapter at the edge. This makes the same protocol
logic usable with sockets, asyncio, Trio, Twisted, or an in-memory test harness.

## Core rules

- **Bytes and events only.** The core consumes byte chunks or datagrams and
  produces byte chunks or datagrams plus semantic events. It does not open
  sockets, files, or subprocesses, and it does not read the environment.
- **No async or blocking primitives.** No `async def`, `await`, futures, locks,
  queues, threads, callbacks, signals, or event-loop calls inside the core.
  Every method runs to completion and returns immediately.
- **Inject external facts.** Pass timestamps, deadlines, random values,
  generated IDs, and peer addresses into the core as arguments or events. Never
  call `time`, `random`, or network helpers inside protocol logic.
- **Buffer incomplete input.** Accept arbitrary chunk boundaries. Keep partial
  frames in an internal buffer until a complete event can be parsed; do not
  assume one read equals one message.
- **Make output explicit.** For byte streams, default to an input buffer and an
  output buffer. For datagram protocols, consume and return iterables of bytes
  so each item preserves a datagram boundary. Use an output buffer when
  receiving input can automatically produce bytes (ACKs, flow-control updates,
  protocol errors); otherwise returning bytes from the triggering call is fine.
- **Use semantic events.** Represent peer actions and completed protocol results
  as immutable values, usually frozen dataclasses. Events describe what
  happened, not raw wire frames, unless the protocol layer is explicitly a frame
  codec.
- **Validate with an explicit state machine.** Keep named states and legal
  transitions visible. Parsing and serialization can be delegated to incremental
  reader/writer helpers, but state transitions stay in the core.
- **Report errors at the protocol seam.** Raise typed protocol errors or emit
  error events. Queue any required protocol-level response bytes (for example,
  an error frame) before returning; the adapter closes the transport.

## Default API shape

Choose one consistent convention and keep inbound and outbound symmetrical:

- **Buffer + commands** (hyper-h2 style): `receive_data(data)` queues bytes and
  returns events; `send_*()` methods validate state and queue outbound bytes;
  `data_to_send()` drains them. Prefer this when inbound data can trigger output
  automatically.
- **Events in, events out** (h11 style): `receive_data(data)` buffers bytes;
  `next_event()` lazily pulls events and returns a sentinel such as `NEED_DATA`;
  `send(event)` returns bytes. Prefer this when callers want a simple
  synchronous parser API.

Whichever convention you choose, keep the send and receive paths symmetric and
document how the caller signals EOF, backpressure, protocol errors, and
transport write failure.

A minimal core skeleton:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class MessageReceived:
    payload: bytes


class Protocol:
    def __init__(self) -> None:
        self._incoming = bytearray()
        self._outgoing = bytearray()

    def receive_bytes(self, data: bytes) -> None:
        self._incoming.extend(data)

    def next_event(self) -> MessageReceived | None:
        # Parse one complete message from self._incoming, or return None
        # when more bytes are required.
        ...

    def send_message(self, payload: bytes) -> None:
        # Validate state, encode the message, and append it to _outgoing.
        ...

    def take_bytes(self) -> bytes:
        data = bytes(self._outgoing)
        self._outgoing.clear()
        return data
```

A minimal adapter seam:

```python
class TransportAdapter:
    def __init__(self, protocol: Protocol, transport: Transport) -> None:
        self._protocol = protocol
        self._transport = transport

    def on_bytes(self, data: bytes) -> None:
        self._protocol.receive_bytes(data)
        while (event := self._protocol.next_event()) is not None:
            self._handle_event(event)
        self._flush()

    def _flush(self) -> None:
        if data := self._protocol.take_bytes():
            self._transport.write(data)

    def _handle_event(self, event: MessageReceived) -> None: ...
```

## Authoring a protocol core

1. Define the wire units (stream chunks or datagrams), the event vocabulary, and
   the protocol states before writing parsers.
2. Write the byte/event boundary first: feed bytes in, pull events out, and
   drain output bytes. Keep it independent of any transport.
3. Add the state machine and incremental readers/writers behind that boundary.
4. Identify external facts (time, randomness, addresses, limits) and pass them
   in explicitly instead of reading them inside the core.
5. Finish with deterministic tests through the public byte/event API.

## Reviewing or refactoring existing code

Look for leaked dependencies first: imports of `asyncio`, `socket`, `select`,
`time`, `random`, `threading`, `os`, or transport libraries in the protocol
module; awaits or blocking calls in protocol methods; parsers that assume a
complete message per read; protocol state or validation living in the transport
adapter; and tests that mock sockets or event loops.

To refactor, cut the seam at bytes and events. Move transport reads/writes,
connection setup, retries, timeouts, and scheduling into an adapter. Replace
ambient time/randomness with arguments or events. Preserve partial input in a
buffer and make output draining explicit. Keep the public behavior covered by
tests that feed split, partial, and malformed byte sequences.

## Integrating with I/O

- **Native-feeling API or reusable adapter:** either lean on the platform's
  idioms in a dedicated adapter, or keep the adapter tiny so one core serves
  several I/O models. Never put protocol rules in the adapter.
- **Adapter owns the transport lifecycle:** connecting, reading, writing, TLS,
  DNS, timeouts, cancellation, retry policy, and cleanup belong outside the
  core.
- **Drain output after every inbound or command.** The caller decides when to
  write and how to apply backpressure. If writes can fail, expose a
  `send_failed()`-style hook so the core can update its state.
- **Express flow control explicitly.** Use return values, sentinels, or buffer
  thresholds (`NEED_DATA`, `PAUSED`, pending output) instead of awaiting inside
  protocol methods. For datagram protocols, preserve message boundaries all the
  way through the adapter.

## Testing the core

Test only through the public byte/event API. Aim for complete branch coverage
without mocks, sockets, real clocks, or event loops. Feed arbitrarily split
chunks, multiple messages per chunk, truncated frames, malformed frames,
out-of-order events, EOF, and datagram boundaries. Inject fake timestamps and
randomness. Test the adapter separately with loopback I/O, and keep those tests
out of the core suite.

## Architecture references

Both references are snapshots of mature sans-IO implementations that isolate
protocol logic from I/O in different ways. Open only the one matching the design
question.

| When you need | Read | Pattern |
| --- | --- | --- |
| An outbound buffer with imperative commands and returned inbound events | [`references/hyper-h2.md`](references/hyper-h2.md) | HTTP/2 connection and stream state machines; explicit flow-control acknowledgement; automatic responses queued into an output buffer |
| An events-in/events-out API with lazy pull parsing and explicit backpressure sentinels | [`references/h11.md`](references/h11.md) | HTTP/1.1 `Connection` with `receive_data`, `next_event`, `send`, and incremental readers/writers |

## Source

Adapted from
[Writing I/O-Free (Sans-I/O) Protocol Implementations](https://sans-io.readthedocs.io/how-to-sans-io.html)
by Brett Cannon. The architecture references are independent summaries of the
linked repositories, not copies of their code.
