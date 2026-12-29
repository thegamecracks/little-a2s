# Asynchronous client

`AsyncA2S` is an asyncio datagram-protocol client. `AsyncA2SGoldsource` has the
same contract except that it uses Goldsource multipart framing and its `info()`
method waits for `ClientEventGoldsourceInfo` instead of `ClientEventInfo`.

## Construction and lifecycle

**ASYNC-001:** `AsyncA2S(connector)` accepts a connector callable taking the
client instance and returning an awaitable that resolves to a remote address or
`None`. Construction MAY occur outside a running event loop. The client binds to
the running loop when a successful `start()` commits; all later calls to
`start()`, `close()`, request methods, and the `transport` property MUST occur
on that same loop, and invocations from a different running loop raise
`RuntimeError`. Datagram callbacks invoked from a different running loop are
ignored.

**ASYNC-002:** `start()` awaits the connector exactly once. The connector MUST
call `connection_made()` with a usable datagram transport before it returns. The
connector's return value becomes the default remote address; `None` means
unconnected. If the connector raises, that exception propagates and the client
rolls back to the unstarted state: any transport established during the failed
attempt is closed and discarded, stored transport/remote state is cleared, loop
binding is removed, and a later `start()` is allowed on any running loop. If the
connector returns without establishing a transport, `start()` clears partial
state and raises `RuntimeError`, also leaving the client unstarted and unbound.

**ASYNC-003:** Starting an already-started client raises `RuntimeError`. The
async context manager calls `start()` on entry and returns the client.

**ASYNC-004:** `from_addr(host, port, *, prefer_ipv4=True)` resolves the host
for UDP and creates a connected datagram endpoint with `remote_addr` set to the
resolved address. It uses the same IPv4-preference rule as the synchronous
`from_addr()`: choose the first IPv4 result when preferred and available,
otherwise the first result. If no result exists, resolution fails with
`OSError`. There is no internal request timeout.

**ASYNC-005:** `from_ipv4()` and `from_ipv6()` create unconnected datagram
endpoints bound to an ephemeral local port of the selected family. They have no
default remote address and no internal timeout. As with the synchronous client,
unconnected request addresses must be numeric IP addresses; IPv6 two-tuples and
OS four-tuples are accepted and matched by canonical host plus port, ignoring
flow-info and scope-id.

**ASYNC-006:** `transport` returns the current datagram transport or raises
`RuntimeError` when no transport is connected. After clean `close()` or
`connection_lost()`, the transport reference is cleared, so `transport` raises
`RuntimeError`; `close()` itself remains idempotent.

**ASYNC-007:** `close()` is idempotent. Calling it before `start()` or on an
already-closed client returns `None`. Closing a connected client closes its
transport and waits for teardown with no internal timeout. Concurrent `close()`
calls await the same teardown; only the first call observes and re-raises a
transport-loss exception, while later and concurrent calls return `None`. On a
clean close or clean `connection_lost(None)`, all active and queued pending
requests fail with `ConnectionError`. If transport loss reported an exception,
all active and queued pending requests fail with that original exception and the
first `close()` re-raises it after teardown; subsequent `close()` calls return
`None`. Datagrams arriving after `close()` begins are ignored, and pending
requests fail only when `connection_lost()` reports the outcome. If
`transport.close()` raises synchronously, the client retires, clears the
transport, fails all pending requests with that exception, and the first
`close()` propagates it; later calls return `None`.

**ASYNC-008:** Exiting the async context manager calls `close()` and resets
per-connection state in a `finally` path even if `close()` re-raises a
transport-loss exception. The client instance is not reusable after context exit
or explicit `close()`; a fresh `start()` raises `RuntimeError`, and request
methods after reset raise `RuntimeError`. Request methods before `start()`,
during starting, while closing, or after `close()` also raise `RuntimeError`.
Calling `close()` after context reset returns `None`. A pending request canceled
by its caller releases its request slot and sends no further retries; it must
not fail or cancel unrelated requests.

**ASYNC-017:** A client has one connection lifecycle with phases unstarted,
starting, started, closing, and retired. `start()` transitions from unstarted to
starting and then to started on success. `start()` during starting, closing, or
retired raises `RuntimeError`. `close()` during starting waits for `start()` to
settle, then closes the client if it started or returns `None` if `start()`
failed. A successful `start()` is committed for one connection only; explicit
`close()` retires the client so a later `start()` raises `RuntimeError`.

**ASYNC-018:** `connection_made()` outside the starting phase or while a
transport is already recorded raises `RuntimeError` and leaves any recorded
transport unchanged.

## Address and request behavior

**ASYNC-009:** `info(addr=None)`, `players(addr=None)`, and `rules(addr=None)`
send the corresponding packet and wait for the corresponding event. A connected
client forbids an explicit address; an unconnected client requires one.
Violating this raises `TypeError`.

**ASYNC-010:** An address is *known* once a protocol instance exists for it,
which happens when a request uses that address; an address with no protocol
instance is unknown. Datagrams from unknown addresses are ignored completely.
Every datagram from a known address is parsed, even if no request is currently
pending. Well-formed non-challenge events that do not match a pending request
are ignored. No internal timeout is applied; requests wait until a response,
challenge retries, cancellation, or transport closure. Malformed data handling
is defined by ASYNC-014.

**ASYNC-011:** Each address has its own protocol instance and challenge state.
Every successfully parsed challenge from a known address updates that address's
protocol, even when the address is idle, so the updated challenge is used by
future requests. The last challenge received wins; there is no per-packet-type
challenge scoping.

## Concurrency

**ASYNC-012:** Multiple requests may be in flight concurrently on one client.
Requests to different addresses or for different target event types may run
concurrently. At most one active request may exist for each
`(address, target event type)` key, and that request holds the key for its
entire lifecycle including all challenge retries. Additional requests with the
same key are queued and wait until the active request succeeds, fails, or is
canceled.

**ASYNC-013:** A challenge received for an address causes every pending request
for that address that is active and awaiting a response to retry with the
updated challenge. Each request enforces the same limit as CLIENT-010: at most
three sends total (initial plus at most two retries); if all three sends receive
only challenge events without the target event, raise `ChallengeError`. If a
target event and a challenge are both present in one processed event queue, the
target request succeeds and the challenge still updates protocol state.

**ASYNC-014:** A malformed datagram from a known address raises `PayloadError`
in every active (sent, awaiting response) request for that address, using the
same exception instance, releases their request slots, and leaves requests for
other addresses unaffected. Requests queued for the same key that have not yet
sent are untouched and proceed when their slot opens. Protocol parsing is
atomic, so protocol state is unchanged; later requests to the same address
proceed normally and do not inherit the error. If no active request exists for
the address, the malformed datagram is ignored (apart from optional debug
logging). Non-challenge late responses with no matching pending request are
ignored. Only `PayloadError` raised by protocol parsing is delivered as a
malformed-datagram failure; other exceptions propagate from the callback instead
of being treated as malformed peer data.

**ASYNC-015:** Canceling one pending request releases its key and wakes any
queued request for that key. Cancellation does not cancel other requests,
discard protocol state, or stop challenge processing for other pending requests.

**ASYNC-019:** Queued requests with the same key are granted the active slot in
FIFO order. Canceling a queued request removes it from the queue without
disturbing the active request or the order of the remaining queued requests.

## Context manager and transport callbacks

**ASYNC-016:** `__aenter__` calls `start()` and returns the client. `__aexit__`
calls `close()` and resets per-connection state in a `finally` path so reset
still happens if `close()` raises. `connection_made()` records the transport.
`connection_lost(exc)` completes teardown and clears the transport reference:
when `exc` is not `None`, it is delivered to all active and queued pending
requests and to the first `close()`; when `exc` is `None`, all active and queued
pending requests receive `ConnectionError` and a clean `close()` returns `None`.
Subsequent `close()` calls return `None`. Datagram callbacks route by normalized
address identity; known-address handling follows ASYNC-010/011/014 and unknown
addresses are ignored.
