.. _query-servers-concurrently:

.. currentmodule:: little_a2s

Query servers with asyncio
==========================

In this tutorial, we'll use the asynchronous client to query several servers
concurrently.

Step 1: Query one server
------------------------

Create a file named ``query_servers.py`` and add the following code. Replace
the ``HOST`` and ``PORT`` values with your server's address.

.. code-block:: python

   import asyncio

   from little_a2s import AsyncA2S

   HOST = "203.0.113.10"
   PORT = 27015

   async def main() -> None:
       async with asyncio.timeout(3), AsyncA2S.from_addr(HOST, PORT) as a2s:
           info = await a2s.info()
           players = await a2s.players()
           rules = await a2s.rules()

       print(
           f"{HOST}:{PORT} {info.name!r}: "
           f"{info.players}/{info.max_players} players, "
           f"{len(players.players)} player records, {len(rules)} rules"
       )

   asyncio.run(main())

Run the script:

.. code-block:: sh

   python3 query_servers.py

The output should look something like this:

.. code-block:: text

   203.0.113.10:27015 'Escalation TGC': 3/24 players, 3 player records, 8 rules

This works similarly to the synchronous client where each request is processed
sequentially. Of course, the difference is it yields to the event loop so it can
run other tasks while waiting for the A2S responses.

Step 2: Send several requests at once
-------------------------------------

Try replacing the three sequential requests with :func:`asyncio.gather()`:

.. code-block:: python

   import asyncio

   from little_a2s import AsyncA2S

   HOST = "203.0.113.10"
   PORT = 27015

   async def main() -> None:
       async with asyncio.timeout(3), AsyncA2S.from_addr(HOST, PORT) as a2s:
           info, players, rules = await asyncio.gather(a2s.info(), a2s.players(), a2s.rules())

       print(
           f"{HOST}:{PORT} {info.name!r}: "
           f"{info.players}/{info.max_players} players, "
           f"{len(players.players)} player records, {len(rules)} rules"
       )

   asyncio.run(main())

Run the script again, and the output should be the same:

.. code-block:: text

   203.0.113.10:27015 'Escalation TGC': 3/24 players, 3 player records, 8 rules

``asyncio.gather()`` starts all three requests before waiting for any of them,
so INFO, PLAYER, and RULES are requested concurrently. Next, we'll use the
same idea to dispatch requests for several servers in a task group.

Step 3: Query several servers with a task group
-----------------------------------------------

:meth:`AsyncA2S.from_addr()` creates a connected client that only sends requests
to the address you passed to it. To query several servers with one client, use
:meth:`AsyncA2S.from_ipv4()` and :meth:`~AsyncA2S.from_ipv6` instead. These
create unconnected clients that let you specify different addresses for each
request call. The main limitation is you don't get hostname resolution that
``from_addr()`` does, so you'll need to pass IP addresses directly.

.. note::

   *Why can't I just pass a hostname like gameserver.example.com?*

   The proactor and selector event loops don't like to resolve hostnames
   correctly when using unconnected sockets
   (see `opengsq/opengsq-python#51 <https://github.com/opengsq/opengsq-python/issues/51#issuecomment-3503920192>`_).
   Don't ask me why it does that, but to avoid people falling into this trap,
   the library will validate addresses with :func:`~ipaddress.ip_address()` and
   raise :exc:`AddressHostFormatError` if it's a hostname.

Anyway, try writing the following code to use ``AsyncA2S.from_ipv4()``
and an :class:`asyncio.TaskGroup`.
Add your servers to ``SERVERS`` like so:

.. code-block:: python

   import asyncio
   import sys

   from little_a2s import AsyncA2S, Error

   SERVERS = (
       ("203.0.113.10", 27015),
       ("203.0.113.11", 27015),
       ("203.0.113.12", 27015),
   )

   async def query_server(a2s: AsyncA2S, host: str, port: int) -> None:
       addr = (host, port)
       try:
           info, players, rules = await asyncio.gather(
               a2s.info(addr),
               a2s.players(addr),
               a2s.rules(addr),
           )
       except (Error, OSError, TimeoutError) as e:
           print(f"{host}:{port} failed: {type(e).__name__}: {e}", file=sys.stderr)
           return

       print(
           f"{host}:{port} {info.name!r}: "
           f"{info.players}/{info.max_players} players, "
           f"{len(players.players)} player records, {len(rules)} rules"
       )

   async def main() -> None:
       async with asyncio.timeout(3), AsyncA2S.from_ipv4() as a2s:
           async with asyncio.TaskGroup() as tasks:
               for host, port in SERVERS:
                   tasks.create_task(query_server(a2s, host, port))

   asyncio.run(main())

When you run the script, you should see one line per server.
The lines can appear in any order as each query task runs on its own:

.. code-block:: text

   203.0.113.10:27015 'Escalation TGC': 3/24 players, 3 player records, 8 rules
   203.0.113.11:27015 'The Northmen Deer Isle': 12/64 players, 12 player records, 27 rules
   203.0.113.12:27015 'Arma 3 Server': 0/16 players, 0 player records, 4 rules

How the client keys and queues requests
---------------------------------------

The client allows one active request for each ``(address, target event type)``
pair. In this tutorial, every server gets one INFO, one PLAYER, and one RULES
request. Those are three different target event types, so all three can run
concurrently for the same address.

If we sent a second INFO request to an address while the first is still active,
the second would wait in FIFO order until the first one finishes, fails, or gets
cancelled. See :doc:`/explanation/about-client-lifecycles` and
:doc:`/reference/client-behaviour` for details.

What about Trio and anyio?
--------------------------

little-a2s only provides an asyncio client. If your application uses another
event loop such as Trio or anyio, you can build a client on the
:doc:`sans-I/O protocol </protocol>` instead. See
:doc:`/explanation/about-protocol-processing` for how the protocol layer is
separated from I/O.

Next steps
----------

We queried one server with sequential ``await`` calls, combined its requests
with ``asyncio.gather()``, and queried multiple servers concurrently with a
shared :class:`AsyncA2S` client and :class:`asyncio.TaskGroup`.

Next, read :doc:`/howto/monitor-many-servers` to query both IPv4 and IPv6
servers with shared clients, or read :doc:`/explanation/about-client-lifecycles`
to understand startup, shutdown, queueing, and cancellation in more detail.
