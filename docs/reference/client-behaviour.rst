.. _client-behaviour:

.. currentmodule:: little_a2s

Client behaviour reference
==========================

This page records the exact behavior shared across client methods. For the
reasoning behind these rules, see :doc:`/explanation/about-client-lifecycles`.
For signatures and usage examples, see the :doc:`/sync` and :doc:`/async`
API pages.

.. _sync-client-contract:

Synchronous client contract
---------------------------

Constructor and addresses
~~~~~~~~~~~~~~~~~~~~~~~~~

:class:`A2S` accepts only a UDP socket (:data:`socket.SOCK_DGRAM`). Any other
socket type raises :class:`InvalidSocketTypeError`, which subclasses
:exc:`TypeError`.

The constructor tests whether the socket is connected with
:meth:`socket.socket.getpeername`. A successful call records the normalized peer
as the default remote address. An :exc:`OSError` with :data:`errno.ENOTCONN`
leaves the client unconnected; any other error propagates.

Unconnected request addresses must be numeric IP addresses. The client accepts
IPv4 ``(host, port)`` addresses and IPv6 ``(host, port)`` or OS-style
``(host, port, flowinfo, scopeid)`` addresses. Canonical host plus port is the
address identity used for protocol state and response matching, so IPv6
flow-info and scope-id differences do not distinguish addresses.

Invalid address forms raise before sending:

- :class:`AddressTupleTypeError`, :class:`AddressLengthError`,
  :class:`AddressHostTypeError`, :class:`AddressPortTypeError`, and
  :class:`NonIPv6TupleError` subclass :exc:`TypeError`.
- :class:`AddressHostFormatError`, :class:`AddressPortRangeError`, and
  :class:`AddressFieldRangeError` subclass :exc:`ValueError`.

Connected sockets forbid an explicit ``addr`` argument and raise
:class:`RemoteAddressDisallowedError`. Unconnected sockets require one on every
request and raise :class:`MissingRemoteAddressError` when it is omitted.

The ``from_addr()`` constructor resolves the hostname for UDP and connects the
socket to the selected address. With ``prefer_ipv4=True`` the first IPv4 result
is chosen when present, otherwise the first result; with ``False`` the first
result is used. No results raises :class:`AddressResolutionError`, an
:exc:`OSError` subclass. Its ``timeout`` defaults to ``3.0`` and is passed
directly to :meth:`socket.socket.settimeout` without extra validation.
``from_ipv4()`` and ``from_ipv6()`` create unconnected sockets and apply the
same timeout semantics.

Context manager and ownership
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The client takes ownership of the socket. Entering the context manager acquires
the socket and returns the client. Exiting calls the socket's context manager
exit method, closing the socket without suppressing exceptions from the body.
There is no separate public ``close()`` method. After exit, socket operations
fail and the client cannot be reused with a new socket.

The synchronous client is not thread-safe.

Requests
~~~~~~~~

Request methods block according to the socket timeout and process one datagram
at a time. Each address keeps its own protocol instance, latest challenge, and
multipart state.

- Datagrams from a source other than the request address are dropped before
  protocol lookup and never affect protocol state.
- Well-formed events from the request address that are neither the target event
  nor a challenge are ignored while waiting continues.
- A challenge updates the stored challenge and resends. A request sends at most
  three times total; three challenges raise :class:`ChallengeError`.
- A socket timeout raises :exc:`TimeoutError`, and send or receive failures
  propagate as :exc:`OSError`.
- A malformed datagram from the request address raises :class:`PayloadError`
  without corrupting protocol state.

Sequential requests may be issued within one context.

:class:`A2SGoldsource` follows the same contract but uses Goldsource multipart
framing, and :meth:`A2SGoldsource.info` waits for and returns
:class:`ClientEventGoldsourceInfo`.

.. _async-client-contract:

Asynchronous client contract
----------------------------

Lifecycle
~~~~~~~~~

:class:`AsyncA2S` has five lifecycle phases: unstarted, starting, started,
closing, and retired.

Construction may happen outside a running event loop and creates no transport.
:meth:`AsyncA2S.start` awaits the connector exactly once. The connector must
call :meth:`AsyncA2S.connection_made` with a usable datagram transport before returning.
Its return value becomes the default remote address, or ``None`` for an
unconnected client. On success, the client binds to the current running loop
and commits the started state.

If the connector raises or is cancelled, that exception propagates and the
client rolls back to unstarted: any transport established during the attempt is
closed, stored transport and remote state are cleared, and the loop binding is
removed so a later start is allowed on any running loop. If the connector
returns without establishing a transport, partial state is cleared and
:class:`ConnectorDidNotConnectError` is raised.

Starting while not unstarted raises :class:`ClientAlreadyStartedError`. Later
:meth:`AsyncA2S.start`, :meth:`AsyncA2S.close`, request calls, and access to
:attr:`AsyncA2S.transport` must run on the loop that ran a successful start or
raise :class:`EventLoopMismatchError`, a :exc:`RuntimeError` subclass.
Datagram callbacks invoked from a different running loop are ignored.

:meth:`AsyncA2S.close` is idempotent and has no internal timeout. Calling it
before :meth:`AsyncA2S.start`, or on an already closed or retired client, returns
``None``. Closing during startup waits for :meth:`AsyncA2S.start` to settle, then closes
the client if it started or returns ``None`` if startup failed. Concurrent
closes await the same teardown. The context manager calls :meth:`AsyncA2S.start` on
entry and :meth:`AsyncA2S.close` on exit, and resets per-connection state in a
``finally`` path even if :meth:`AsyncA2S.close` re-raises a transport-loss exception.

Closing or leaving the context manager retires the client and clears
per-connection state. A later start raises :class:`ClientAlreadyStartedError`,
requests raise :class:`TransportNotConnectedError`, and :meth:`AsyncA2S.close` returns
``None``.

A clean close or ``connection_lost(None)`` fails all active and queued requests
with :exc:`ConnectionError`. A transport-loss exception fails them with the
original exception and is re-raised by the first :meth:`AsyncA2S.close` after teardown;
later and concurrent closes return ``None``. If ``transport.close()`` raises
synchronously, the client retires, fails pending requests with that exception,
and the first close propagates it. Datagrams arriving after close begins are
ignored.

The :attr:`AsyncA2S.transport` property raises
:class:`TransportNotConnectedError` after close or loss. It checks loop
affinity before returning the transport.

Callbacks
~~~~~~~~~

:meth:`AsyncA2S.connection_made` is valid only during the starting phase while no
transport is recorded. It raises :class:`TransportAlreadyConnectedError`
otherwise, leaving any recorded transport unchanged.

:meth:`AsyncA2S.connection_lost` clears the transport reference. Callbacks while
unstarted or retired are ignored. If ``exc`` is not ``None``, active and queued
requests fail with that exception and the first close re-raises it; if ``exc``
is ``None``, they fail with :exc:`ConnectionError`. Subsequent closes return
``None``.

:meth:`AsyncA2S.datagram_received` ignores callbacks before the client is fully started,
after close begins, from a different loop, and with invalid or unknown
addresses. It normalizes addresses to canonical numeric host plus port.
Datagrams from known addresses are parsed even when idle, and a successful
challenge updates that address's stored challenge. A :class:`PayloadError`
fails every active request for that address with the same exception instance;
queued requests, other addresses, and protocol state remain untouched. Other
exceptions propagate to the callback caller.

Requests
~~~~~~~~

Requests have no internal timeout. A client must be started on the current
running loop or the request raises :class:`TransportNotConnectedError`.

- At most one active request may exist for each
  ``(address, target event type)`` key, including all retries. Further requests
  for that key queue in FIFO order until the active request succeeds, fails, or
  is cancelled.
- Cancelling a request releases its slot and wakes the next queued request
  without affecting other requests or protocol state.
- A challenge for an address makes every active request for that address retry
  with the updated challenge, with at most three sends total per request before
  raising :class:`ChallengeError`.
- If a target event and a challenge are both present in one event queue, the
  target request succeeds and the challenge still updates protocol state.
- A malformed datagram from a known address raises :class:`PayloadError` in
  every active request for that address using the same exception instance,
  releases their slots, and leaves queued requests and other addresses
  unaffected. If no active request exists for the address, the malformed
  datagram is ignored.
- Non-challenge late responses with no matching pending request are ignored.

The ``from_addr()`` constructor resolves the hostname when :meth:`AsyncA2S.start` runs,
not when the constructor returns. A connected endpoint is created with the
resolved address as its default remote address. Resolution follows the same
``prefer_ipv4`` rules as the synchronous client and raises
:class:`AddressResolutionError` when no addresses are returned. No packets are
sent until you make a request. ``from_ipv4()`` and ``from_ipv6()`` create
unconnected endpoints bound to an ephemeral local port and apply no internal
timeout.

Request methods raise :class:`EventLoopMismatchError` on the wrong loop,
:class:`RemoteAddressDisallowedError` or :class:`MissingRemoteAddressError` for
connected and unconnected address rules, and the same address validation
exceptions as the synchronous client.

:class:`AsyncA2SGoldsource` follows the same contract but uses Goldsource
multipart framing, and :meth:`AsyncA2S.info` waits for and returns
:class:`ClientEventGoldsourceInfo`.
