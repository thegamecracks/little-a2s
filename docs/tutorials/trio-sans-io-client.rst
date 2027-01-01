.. _trio-sans-io-client:

.. currentmodule:: little_a2s

Build a Trio client with the Sans-I/O protocol
==============================================

.. meta::
   :description: Drive the little-a2s Sans-I/O protocol directly with artificial datagrams, then wrap it in a Trio client for querying A2S servers.

In this tutorial, we'll build a client for the Valve Source Query (A2S) protocol
using little-a2s's Sans-I/O interface and `Trio <https://trio.readthedocs.io/en/stable/>`_.
We'll start by calling :class:`A2SClientProtocol` directly with artificial
datagrams, then wrap the protocol with a Trio client to send and receive network
packets.

This tutorial assumes you're familiar with Trio. If you haven't used it before,
read the `Trio tutorial <https://trio.readthedocs.io/en/stable/tutorial.html>`_
first.

Step 1: Build request packets
-----------------------------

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

:class:`A2SClientProtocol` is a state machine: :meth:`~A2SClientProtocol.info`,
:meth:`~A2SClientProtocol.players`, and :meth:`~A2SClientProtocol.rules` create
frozen :class:`ClientPacket` objects, and ``bytes(packet)`` turns each one into
datagrams you can send over UDP. The trailing ``\xff\xff\xff\xff`` is the
initial challenge value of ``-1`` encoded as a signed 32-bit integer.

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

The byte literal is a
`S2C_CHALLENGE <https://developer.valvesoftware.com/wiki/Server_queries#Challenge_Mechanism>`_
response. :meth:`~A2SClientProtocol.receive_datagram` parses the datagram and
stores the challenge number, while also emitting a :class:`ClientEventChallenge`
event from the :meth:`~A2SClientProtocol.events_received` method.

When we call ``protocol.info()`` again, the new packet includes the updated
challenge at the end. Most game servers typically challenge the first request
and expect the client to retry the request with that challenge.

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

This is an
`A2S_PLAYER <https://developer.valvesoftware.com/wiki/Server_queries#A2S_PLAYER>`_
payload, containing each player's index, name, score, and duration. The protocol
turns this into a :class:`ClientEventPlayers` event with a ``players`` attribute
containing a sequence of :class:`Player` objects.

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

This is a
`A2S_RULES <https://developer.valvesoftware.com/wiki/Server_queries#A2S_RULES>`_
payload, a server-defined mapping of name and value pairs. The
:class:`ClientEventRules` event implements the Mapping protocol so you can
retrieve values by doing ``event[b"hello"]`` or ``event.rules[b"hello"]``.
You can also call :meth:`ClientEventRules.decode` to return a dictionary of
UTF-8 decoded strings, if you know the game server always sends valid text.

Step 5: Move the protocol calls behind a Trio client
----------------------------------------------------

Install Trio:

.. code-block:: sh

   python3 -m pip install trio

Now we'll replace the artificial datagrams with a connected Trio UDP socket.
The complete script is available at
`examples/trio_protocol.py <https://github.com/thegamecracks/little-a2s/blob/main/examples/trio_protocol.py>`_.
We'll look at the main parts first, then put the whole file together.

Resolving the address and opening the socket
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Let's call our class ``TrioA2S``. We could make it take a plain ``host`` and
``port`` as parameters, but we can provide more flexibility by letting it accept
any UDP socket since that's all it needs anyway. For convenience, we'll
add a ``TrioA2S.from_addr()`` factory method to create the socket and client:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: TrioA2S.from_addr

It uses :func:`trio.socket.getaddrinfo` to resolve hostnames and selects the
first IPv4 address by default. For a deeper look at address handling, see
:doc:`/explanation/about-hostname-resolution`.

Sending a packet and receiving an event
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The protocol still does all the parsing. The difference is that datagrams now
come from the socket:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: TrioA2S._send

The method converts the packet with ``bytes(packet)``, sends it, then calls
``recv()`` and :meth:`~A2SClientProtocol.receive_datagram` until
:meth:`~A2SClientProtocol.events_received` returns an event. Usually one
datagram is enough. Large responses can arrive as several datagrams, so the
protocol buffers those parts until the response is complete. See
:doc:`/explanation/about-protocol-processing` for the multipart framing and
assembly rules.

Malformed datagrams raise :class:`PayloadError` which propagates out of
``_send()`` in this example. It's a good idea to document this for your callers.

Retrying challenged requests
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Servers commonly challenge a request before answering it, which means the
request packet has to change to append the new challenge. To handle this,
we add a ``_send_or_challenge()`` helper method which takes a callable to
generate a packet:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: TrioA2S._send_or_challenge

The protocol updates its challenge when it emits a :class:`ClientEventChallenge`
event, so calling ``self._protocol.info()``, ``players()``, or ``rules()`` again
produces a packet with the new challenge. For misconfigured servers, we make
sure to stop after 3 retries and raise ``TooManyChallengesError`` so we're not
infinitely sending packets.

Running the client
~~~~~~~~~~~~~~~~~~

Here's how to use the client:

.. literalinclude:: ../../examples/trio_protocol.py
   :language: python
   :pyobject: main

Each request waits for its own event before the next one starts. A2S doesn't
support request IDs, so if you send several packets at once, you need to match
the events back to the waiting callers yourself. For simplicity, a lock can be
used to serialize requests, but for a larger client, you might route events
by type or run one protocol instance per in-flight request.

Alternatively, because we made ``TrioA2S`` accept a socket, we can also use the
client with any UDP socket we want:

.. code-block:: python

   import trio

   from trio_protocol import TrioA2S


   async def main() -> None:
       sock = trio.socket.socket(
           trio.socket.AF_INET,
           trio.socket.SOCK_DGRAM,
           trio.socket.IPPROTO_UDP,
       )

       with trio.fail_after(3), sock:
           await sock.connect(("203.0.113.10", 27015))
           a2s = TrioA2S(sock)
           info = await a2s.info()

       print(info.name)


   trio.run(main)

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

.. note::

   Goldsource servers have a different payload format from Source-like servers.
   If you're building a Goldsource client, you'll need the
   :class:`A2SGoldsourceClientProtocol` instead.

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
