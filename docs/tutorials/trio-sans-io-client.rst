.. _trio-sans-io-client:

.. currentmodule:: little_a2s

Build a Trio client with the Sans-I/O protocol
==============================================

.. meta::
   :description: Drive the little-a2s Sans-I/O protocol directly with artificial datagrams, then wrap it in a Trio client for querying A2S servers.

.. admonition:: AI Disclosure

   This page was written with AI assistance. The artificial datagrams and
   example client were tested against little-a2s's protocol implementation and
   a live A2S server.

In this tutorial, we'll build a client for the Valve Source Query (A2S) protocol
using little-a2s's Sans-I/O interface and `Trio <https://trio.readthedocs.io/en/stable/>`_.
We'll start by calling :class:`A2SClientProtocol` directly with artificial
datagrams and no sockets. Then we'll wrap the same protocol calls in a small
Trio client that queries a real server.

This tutorial assumes you're familiar with Trio. If you haven't used it before,
read the `Trio tutorial <https://trio.readthedocs.io/en/stable/tutorial.html>`_
first.

Before we start
---------------

Make sure you have these prerequisites:

- Python 3.11 or newer.
- An A2S-compatible game server. It can be your own game server or a public one.

Step 1: Build request packets
-----------------------------

Install little-a2s with pip:

.. code-block:: sh

   python3 -m pip install little-a2s

On Windows, run ``py -m pip install little-a2s`` instead.

Create a file named ``protocol.py`` and add the following code:

.. code-block:: python

   from little_a2s import A2SClientProtocol

   protocol = A2SClientProtocol()

   print("INFO:", bytes(protocol.info()))
   print("PLAYERS:", bytes(protocol.players()))
   print("RULES:", bytes(protocol.rules()))

Run the script:

.. code-block:: sh

   python3 protocol.py

The output should look like this:

.. code-block:: text

   INFO: b'\xff\xff\xff\xffTSource Engine Query\x00\xff\xff\xff\xff'
   PLAYERS: b'\xff\xff\xff\xffU\xff\xff\xff\xff'
   RULES: b'\xff\xff\xff\xffV\xff\xff\xff\xff'

Notice that no sockets were created. :class:`A2SClientProtocol` is a state
machine: :meth:`~A2SClientProtocol.info`,
:meth:`~A2SClientProtocol.players`, and :meth:`~A2SClientProtocol.rules` create
frozen :class:`ClientPacket` objects, and ``bytes(packet)`` turns each one into
the exact datagram you would send over UDP. The trailing ``\xff\xff\xff\xff``
is the initial challenge value of ``-1`` encoded as a signed 32-bit integer.

Step 2: Feed a challenge response
---------------------------------

Add the following lines to the bottom of ``protocol.py``:

.. code-block:: python

   CHALLENGE_RESPONSE = b"\xff\xff\xff\xffA\x78\x56\x34\x12"

   protocol.receive_datagram(CHALLENGE_RESPONSE)
   event = protocol.events_received()
   print("EVENT:", event)
   print("CHALLENGE:", protocol.challenge)
   print("INFO AFTER CHALLENGE:", bytes(protocol.info()))

Run the script again. The new output should look like this:

.. code-block:: text

   EVENT: [ClientEventChallenge(challenge=305419896)]
   CHALLENGE: 305419896
   INFO AFTER CHALLENGE: b'\xff\xff\xff\xffTSource Engine Query\x00xV4\x12'

The byte literal is a minimal ``S2C_CHALLENGE`` response: a simple response
header (``\xff\xff\xff\xff``), the ``0x41`` selector, and the challenge
``305419896`` (``0x12345678``) in little-endian order.
:meth:`~A2SClientProtocol.receive_datagram` parsed the datagram and updated the
protocol's ``challenge`` state. :meth:`~A2SClientProtocol.events_received`
returned the queued events and cleared them.

When we call ``protocol.info()`` again, the new packet includes the updated
challenge at the end. In a real query, servers commonly challenge the first
request and expect the client to send the request again with that challenge.
We'll handle that retry once we add the Trio client.

Step 3: Parse a player response
--------------------------------

Add these lines to ``protocol.py``:

.. code-block:: python

   PLAYER_RESPONSE = (
       b"\xff\xff\xff\xffD"
       b"\x01"  # player count: one player
       b"\x00"  # player index
       b"Player\x00"  # player name
       b"\x2a\x00\x00\x00"  # score: 42
       b"\x00\x00HA"  # duration: 12.5 as a float32
   )

   protocol.receive_datagram(PLAYER_RESPONSE)
   print("PLAYERS EVENT:", protocol.events_received())

Run the script. It should now end with:

.. code-block:: text

   PLAYERS EVENT: [ClientEventPlayers(players=[Player(index=0, name='Player', score=42, duration=12.5)])]

The ``0x44`` selector identifies an ``A2S_PLAYER`` payload. The response starts
with a count byte, then one record with the player's index, null-terminated
name, score, and duration. The protocol turned those bytes into a
:class:`ClientEventPlayers` event whose ``players`` field is a sequence of
:class:`Player` objects.

Step 4: Parse a rules response
------------------------------

Finally, add these lines to ``protocol.py``:

.. code-block:: python

   RULES_RESPONSE = (
       b"\xff\xff\xff\xffE"
       b"\x01\x00"  # rule count: one rule
       b"title\x00"
       b"Hello world!\x00"
   )

   protocol.receive_datagram(RULES_RESPONSE)
   print("RULES EVENT:", protocol.events_received())

Run the script one more time. The final line should be:

.. code-block:: text

   RULES EVENT: [ClientEventRules(rules={b'title': b'Hello world!'})]

The ``0x45`` selector identifies an ``A2S_RULES`` payload, which contains a
16-bit rule count followed by null-terminated name and value pairs. The
protocol produces a :class:`ClientEventRules` event that behaves like a mapping.
Rule names and values stay as :class:`bytes` because not every game sends valid
UTF-8 text; use :meth:`ClientEventRules.decode` when you know the server does.

We've now used the protocol without any I/O at all: we built packets, fed it
datagrams, and read events. Keep those three steps in mind. A real client only
adds a transport around them.

Step 5: Move the protocol calls behind a Trio client
----------------------------------------------------

Install Trio:

.. code-block:: sh

   python3 -m pip install trio

Now we'll replace the artificial datagrams with a connected Trio UDP socket.
The complete script is available at ``examples/trio_protocol.py``. We'll look at
the main parts first, then put the whole file together.

Resolving the address and opening the socket
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``TrioA2S.from_addr()`` is an asynchronous context manager that resolves a host
and port, opens a connected UDP socket, and yields the client:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: TrioA2S.from_addr

It uses ``trio.socket.getaddrinfo()`` instead of blocking the Trio run loop,
sorts IPv4 results first when ``prefer_ipv4`` is true, and falls back to IPv6
when no IPv4 result exists. The ``with trio.socket.socket(...) as sock:`` block
uses Trio's synchronous socket context manager to close the socket when the
client exits. Because the socket is connected, later calls to ``send()`` and
``recv()`` don't need an address.

You can also construct ``TrioA2S(sock)`` directly with a socket you own. We'll
show that after the full script. For a deeper look at address handling, see
:doc:`/explanation/about-hostname-resolution`.

Sending a packet and receiving an event
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The protocol still does all the parsing. The difference is that datagrams now
come from the socket:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: TrioA2S._send

The method converts the packet with ``bytes(packet)``, sends it, then keeps
calling ``recv()`` and :meth:`~A2SClientProtocol.receive_datagram` until
:meth:`~A2SClientProtocol.events_received` returns an event. Usually one
datagram is enough. Large responses can arrive as several datagrams, and the
protocol buffers those parts until the response is complete, so no event appears
until the last part arrives. See
:doc:`/explanation/about-protocol-processing` for the multipart framing and
assembly rules.

Malformed datagrams raise :class:`PayloadError`, which propagates out of
``_send()`` here. For a more resilient client, you could log and ignore those
errors and keep waiting instead.

Retrying challenged requests
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Servers commonly challenge a request before answering it. The helper receives
a request method instead of a packet so it can ask the protocol for a new packet
after each challenge:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: TrioA2S._send_or_challenge

The protocol updates its challenge when it emits a
:class:`ClientEventChallenge` event, so calling ``self._protocol.info()``,
``players()``, or ``rules()`` again produces a packet with the new challenge.
The loop retries up to 3 times and raises ``TooManyChallengesError`` if the
server keeps challenging us.

Running the client
~~~~~~~~~~~~~~~~~~

The example keeps requests sequential rather than starting several at once:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: main

Each request waits for its own event before the next one starts. The protocol's
events don't carry a request ID, so if you send several packets at once, you
need to match the events back to the waiting callers yourself. Serializing
requests avoids that bookkeeping for this minimal client. For a larger client,
you might route events by type or run one protocol instance per in-flight
request.

The ``with trio.fail_after(3):`` block is a caller-owned cancel scope. The
client doesn't set timeouts on its own, so you can choose a deadline for the
whole session or separate deadlines around individual calls.

The complete script
~~~~~~~~~~~~~~~~~~~

Replace ``HOST`` and ``PORT`` with your server's address. Both IP addresses and
hostnames work.

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python

Run the script:

.. code-block:: sh

   python3 trio_protocol.py

The output should look something like this (server details vary):

.. code-block:: text

   Example Server on Chernarus
   2/64 players (0 bots) in Example Game
   - Alice: score 5, 120s
   - Bob: score 1, 45s
   14 rules

Using your own socket
~~~~~~~~~~~~~~~~~~~~~

``TrioA2S(sock)`` doesn't close or own the socket you pass in. If you already
have a connected Trio UDP socket, create the client directly and manage the
socket with your own context manager:

.. code-block:: python

   import trio

   from trio_protocol import TrioA2S


   async def main() -> None:
       addresses = await trio.socket.getaddrinfo(
           "203.0.113.10",
           27015,
           type=trio.socket.SOCK_DGRAM,
           proto=trio.socket.IPPROTO_UDP,
       )
       family, type_, proto, _, sockaddr = addresses[0]

       with trio.fail_after(3), trio.socket.socket(family, type_, proto) as sock:
           await sock.connect(sockaddr)
           a2s = TrioA2S(sock)
           info = await a2s.info()

       print(info.name)


   trio.run(main)

If you're querying a Goldsource server instead of a Source server, swap
:class:`A2SClientProtocol` for :class:`A2SGoldsourceClientProtocol` in
``TrioA2S.__init__``. The packet and event flow stays the same; the protocol
just uses the Goldsource multipart framing.

Next steps
----------

We drove :class:`A2SClientProtocol` directly with artificial datagrams, then
wrapped its packet, feed, and event methods in a Trio client that queries a live
server.

To understand the protocol layer in more detail, read
:doc:`/explanation/about-protocol-processing` and
:doc:`/reference/protocol-behaviour`. For the full API, see
:doc:`/protocol`, or return to :doc:`/tutorials/query-your-first-server` to use
the synchronous client.
