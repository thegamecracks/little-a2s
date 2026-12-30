.. _client-lifecycles:

.. currentmodule:: little_a2s

About client lifecycles
=======================

little-a2s provides a synchronous client (:class:`A2S`) and an asyncio client
(:class:`AsyncA2S`). Both speak the same protocol, keep protocol state per
server address, and retry challenged requests, but they make different choices
about who drives the event loop and who owns the connection.

This page explains how those choices shape a client's lifetime. For a
task-oriented recipe that shares clients across many servers, see
:doc:`/howto/monitor-many-servers`. For exact rules, exception types, and
method contracts, see :doc:`/reference/client-behaviour`.

Connected and unconnected clients
---------------------------------

A client is either connected to one default remote address or unconnected.

- A connected client stores one server address and sends every request there.
  Passing an explicit ``addr`` argument is an error.
- An unconnected client stores no default address. Every request must name its
  destination.

The synchronous client takes an existing socket, so it decides whether it is
connected by asking ``getpeername()``. The async client wraps a transport, and
its constructors decide whether startup creates a connected or unconnected
endpoint. In both cases :meth:`A2S.from_addr()` and
:meth:`AsyncA2S.from_addr()` resolve a hostname for you, while the ``from_ipv4``
and ``from_ipv6`` constructors create unconnected clients.

Request addresses must be numeric IP addresses. Only the constructors resolve
hostnames, which keeps request methods from blocking on DNS in the middle of a
conversation. The client identifies an address by its canonical numeric host
and port; IPv6 flow-info and scope-id do not create a separate identity.

Per-address state
-----------------

Each address a client has used gets its own protocol instance, latest challenge
value, and multipart response buffers. This lets one unconnected client talk to
several servers without their challenges or partial responses interfering with
each other.

Datagrams from an unknown address are ignored because the client has no state
to match them against. On the async client, a datagram from a known address is
parsed even when no request is waiting for it, so a late challenge still updates
that address for the next request. Datagrams from an address other than the one
a synchronous request is waiting on, or from a different loop in the async
client, never affect protocol state for that request.

Challenges and retries
----------------------

An address's stored challenge is sent with every request to that server. When
the server answers with a challenge, the client updates the stored value and
sends again. A request may send at most three times in total: the first attempt
and two retries after challenges. If all three attempts are challenged, the
request fails with :class:`ChallengeError`.

A challenge event can arrive while several async requests for the same address
are active. All of them retry with the updated challenge, and each still has
its own three-send budget.

Synchronous client lifetime
---------------------------

The synchronous client takes ownership of the socket you pass to it and closes
it when the context manager exits. There is no separate public ``close()``
method. Requests block using the socket's timeout, and the client is not
thread-safe, so one client handles one request at a time.

Entering the context manager acquires the socket; exiting closes it without
suppressing exceptions from the context body. Sequential requests can share one
context, but once the context exits the socket is closed and the client is not
useful for a new connection.

Constructors such as :meth:`A2S.from_addr()` create and connect the socket for
you, while :meth:`A2S.from_ipv4()` and :meth:`A2S.from_ipv6()` create
unconnected sockets. The timeout is passed straight to the socket, so normal
Python socket timeout rules apply, including ``None`` for blocking mode and
zero for non-blocking mode.

Asynchronous client lifetime
----------------------------

An async client moves through five phases: unstarted, starting, started,
closing, and retired. Constructing the client does not create a transport or
bind an event loop; :meth:`AsyncA2S.start()` does both. This matters because
``from_addr()`` resolves the hostname during startup, and you may want a
different timeout for startup than for requests::

    a2s = AsyncA2S.from_addr("example.com", 27015)
    try:
        async with asyncio.timeout(3):
            await a2s.start()
        async with asyncio.timeout(3):
            print(await a2s.info())
    finally:
        await a2s.close()

A started client is bound to the event loop that ran :meth:`AsyncA2S.start`.
Later
operations and callbacks on a different loop fail or are ignored, because the
client's transport, scheduler, and pending requests belong to that loop.

Starting is retryable after a failure. If the connector raises, is cancelled,
or returns without establishing a transport, startup rolls back, closes any
transport it created, and returns the client to the unstarted state. Starting
an already started, starting, closing, or retired client raises
:class:`ClientAlreadyStartedError`.

Closing is one-way. :meth:`AsyncA2S.close()` is idempotent and waits for
teardown without an internal timeout; concurrent closes share the same
teardown. Once the client has closed, it is retired and cannot be started
again. A transport that closes on its own leaves the client ready for close
and reports the loss to every pending request. The first close after an
improper loss re-raises that exception, while later calls return ``None``.

The client-managed mode is meant for the common case where you want one context
manager around the whole connection::

    async with asyncio.timeout(3), AsyncA2S.from_addr("example.com", 27015) as a2s:
        print(await a2s.info())

Context managers enter left to right, so putting ``asyncio.timeout()`` first
bounds startup as well as the requests inside the block. If you put the client
first, the timeout only starts after startup finishes.

Concurrent requests on the async client
---------------------------------------

Async requests have no internal timeout. They wait until a matching response,
cancellation, or transport closure, so you choose the budget with
``asyncio.timeout()`` or another cancellation mechanism.

The client allows one active request per ``(address, target event type)`` pair.
A second request for the same pair waits in FIFO order until the active request
finishes, fails, or is cancelled. Requests for different addresses or different
target event types can run concurrently. Cancelling a waiting or active request
releases its slot and wakes the next queued request without disturbing other
requests or protocol state.

Because datagrams are parsed once per address, a malformed datagram fails every
active request for that address with the same :class:`PayloadError` instance.
Queued requests and other addresses are left alone, and protocol parsing is
atomic, so later requests can still succeed. Events that match no pending
request are discarded, while a challenge in the same batch is still applied to
protocol state.
