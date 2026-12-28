# Synchronous client

`A2S` is the Source synchronous client. `A2SGoldsource` has the same contract
except that it uses Goldsource multipart framing and its `info()` method waits
for `ClientEventGoldsourceInfo` instead of `ClientEventInfo`.

**CLIENT-001:** Clients use UDP datagram sockets and are not thread-safe. No
synchronization guarantees are made for concurrent access from multiple
threads.

**CLIENT-002:** Request methods are `info(addr=None)`, `players(addr=None)`, and
`rules(addr=None)`. `addr` may be positional. They send the corresponding
packet and return the corresponding event:

- `A2S.info()` -> `ClientEventInfo`
- `A2SGoldsource.info()` -> `ClientEventGoldsourceInfo`
- `players()` -> `ClientEventPlayers` for both clients
- `rules()` -> `ClientEventRules` for both clients

## Socket ownership and addresses

**CLIENT-003:** `A2S(sock)` and `A2SGoldsource(sock)` require a socket whose
`type` is `socket.SOCK_DGRAM`; otherwise they raise `TypeError`. The client owns
the socket and closes it when its context manager exits. There is no separate
public `close()` method.

**CLIENT-004:** Whether a caller-supplied socket is connected is inferred by
calling `getpeername()`. Success means the socket is connected, and its
normalized peer address becomes the default address. `OSError` with
`errno.ENOTCONN` means the socket is unconnected; any other error propagates
from construction. A connected socket forbids an explicit `addr` argument; an
unconnected socket requires one for every request. Omitting the argument in the
forbidden/required case raises `TypeError`.

**CLIENT-005:** `from_addr(host, port, timeout=3.0, *, prefer_ipv4=True)`
resolves the host for UDP, creating a connected socket and recording the
resolved remote address. If resolution returns no addresses, it raises
`OSError`. With `prefer_ipv4=True`, the first IPv4 result is chosen if present,
otherwise the first result; with `False`, the first result is used. The timeout
is passed directly to `socket.settimeout()` without extra library validation,
so its accepted values and errors follow Python socket semantics (`None` for
blocking, `0` for non-blocking, invalid values raising accordingly).

**CLIENT-006:** `from_ipv4(timeout=3.0)` and `from_ipv6(timeout=3.0)` create
unconnected UDP sockets for the requested family and pass `timeout` directly to
`socket.settimeout()` with the same semantics as CLIENT-005. They have no
default remote address. All three constructors use `timeout=3.0` by default.

**CLIENT-007:** For unconnected clients, request addresses MUST be numeric IP
addresses rather than hostnames. Hostname resolution is provided by
`from_addr()`. Callers may pass IPv4 `(host, port)` addresses and either
`(host, port)` or OS-style `(host, port, flowinfo, scopeid)` IPv6 addresses.
Address identity for protocol state and response matching is canonical numeric
host plus port; IPv6 flow-info and scope-id are not part of identity. Invalid
address forms raise `TypeError` or `ValueError` before sending.

**CLIENT-008:** The synchronous clients operate on datagrams in blocking
fashion according to the socket timeout. A datagram whose source address does
not match the current request address is dropped before protocol lookup,
whether that source address is unknown or previously known; it never updates
another address's challenge or multipart state and cannot raise for the
current request. Well-formed events from the request address that are neither
the requested event type nor a challenge are ignored, and the client continues
waiting rather than treating them as timeouts. A socket timeout raises
`TimeoutError`; socket send/receive failures propagate as `OSError`. Malformed
datagrams from the request address raise `PayloadError`.

## Challenge and retry behavior

**CLIENT-009:** Each protocol instance stores the latest challenge received for
its address. A successful challenge updates that challenge and persists for
later requests to the same address in the same client context.

**CLIENT-010:** A request operation sends its packet, then waits for either the
target event or a challenge. On a challenge, it updates the protocol challenge
and resends with the new value. A request may send at most three times total
(initial send plus at most two retries). If all three sends result in challenges
without a target event, raise `ChallengeError`.

**CLIENT-011:** The synchronous client processes one datagram at a time; under
WIRE-006/PROTO-006 each successful datagram yields at most one event, so a
target response and a challenge cannot be delivered in one datagram. A target
event returns immediately; a challenge event updates protocol state and
retries according to CLIENT-010; an unrelated event is ignored and waiting
continues.

**CLIENT-012:** A malformed datagram from the request address encountered while
waiting raises `PayloadError` and, because protocol parsing is atomic, does not
corrupt protocol state. Subsequent requests in the same context may proceed.
Events unrelated to the current request are discarded; they do not update
anything except protocol state recorded by their own parsing.

## Lifecycle

**CLIENT-013:** Entering the context manager returns the client and entering the
underlying socket acquires it. Exiting closes the socket and does not suppress
exceptions from the context body. Multiple sequential requests may be issued
within one context. After the context exits, socket operations fail with the
underlying socket error; the client is not reusable with a new socket.

**CLIENT-014:** Protocol state is isolated per address. Using one unconnected
client for multiple addresses keeps separate challenge and multipart state for
each address, while operations themselves remain sequential because the client
is synchronous. Datagrams from non-request addresses are dropped before
protocol lookup as required by CLIENT-008, so background traffic for one
address never mutates another address's stored state.
