.. _query-your-first-server:

.. currentmodule:: little_a2s

Query your first server
=======================

In this tutorial, we will write a Python script that queries a game server with
little-a2s and prints its name, map, player list, and rules.

Before we start
---------------

We need:

- Python 3.11 or newer.
- little-a2s installed.
- A reachable A2S-speaking game server. We will use its ``HOST:PORT`` address
  and replace the placeholder values in the script below.

The example output in this tutorial comes from a live Nuclear Option server.
Your server's values will differ.

Step 1: Install little-a2s
---------------------------

Install the package with pip:

.. code-block:: sh

   python3 -m pip install little-a2s

On Windows, run ``py -m pip install little-a2s`` instead.

Step 2: Query server information
--------------------------------

Create a file named ``query.py`` and add the following code. Replace the
``HOST`` and ``PORT`` values with your server's address.

.. code-block:: python

   from little_a2s import A2S

   HOST = "example.com"
   PORT = 27015

   with A2S.from_addr(HOST, PORT, timeout=1) as a2s:
       info = a2s.info()

   print(info.name)
   print(info.map)
   print(f"{info.players}/{info.max_players} players on {info.game}")

Run the script:

.. code-block:: sh

   python3 query.py

The output should look something like this:

.. code-block:: text

   [Dedicated PvE] play.thegamecracks.xyz | Escalation TGC
   Escalation Co-op as PALA
   3/24 players on Nuclear Option Server

Notice that the fields come straight from the server's A2S_INFO response. The
``with`` statement closes the client when the block exits, and ``timeout=1``
sets the socket timeout in seconds.

If the script finishes with ``TimeoutError``, the server did not respond. Check
the host, port, and network first. For the full list of failure types, see
:doc:`/errors`.

Step 3: List the players
------------------------

Now we will also query the player list inside the ``with`` block:

.. code-block:: python

   from little_a2s import A2S

   HOST = "example.com"
   PORT = 27015

   with A2S.from_addr(HOST, PORT, timeout=1) as a2s:
       info = a2s.info()
       players = a2s.players()

   print(info.name)
   print(info.map)
   print(f"{info.players}/{info.max_players} players on {info.game}")

   for player in players.players:
       print(f"- {player.name or '(unnamed)'} (score {player.score}, {player.duration:.0f}s)")

Run the script again:

.. code-block:: sh

   python3 query.py

The output should now include one line per player:

.. code-block:: text

   [Dedicated PvE] play.thegamecracks.xyz | Escalation TGC
   Escalation Co-op as PALA
   3/24 players on Nuclear Option Server
   - (unnamed) (score 0, 2842s)
   - (unnamed) (score 0, 1002s)
   - (unnamed) (score 0, 633s)

Notice that ``player.duration`` is in seconds. Some servers do not publish
player names, which is why these lines show ``(unnamed)``.

Step 4: Read the server rules
-----------------------------

Finally, we will query the rules and print the first few entries:

.. code-block:: python

   from little_a2s import A2S

   HOST = "example.com"
   PORT = 27015

   with A2S.from_addr(HOST, PORT, timeout=1) as a2s:
       info = a2s.info()
       players = a2s.players()
       rules = a2s.rules()

   print(info.name)
   print(info.map)
   print(f"{info.players}/{info.max_players} players on {info.game}")

   for player in players.players:
       print(f"- {player.name or '(unnamed)'} (score {player.score}, {player.duration:.0f}s)")

   print(f"{len(rules)} rules received")
   for name, value in list(rules.items())[:4]:
       decoded_name = name.decode(errors="replace")
       decoded_value = value.decode(errors="replace")
       print(f"- {decoded_name} = {decoded_value[:30]!r}")

Run the script one more time:

.. code-block:: sh

   python3 query.py

The output should end with the rule count and a few rule entries:

.. code-block:: text

   [Dedicated PvE] play.thegamecracks.xyz | Escalation TGC
   Escalation Co-op as PALA
   3/24 players on Nuclear Option Server
   - (unnamed) (score 0, 2842s)
   - (unnamed) (score 0, 1002s)
   - (unnamed) (score 0, 633s)
   8 rules received
   - d0 = 'An enormous, high intensity wa'
   - d1 = 'rful aircraft, and eventually '
   - d2 = '\n\nVictory is acheived when all'
   - d3 = 'e midway through the battle, i'

Notice that rule names and values are raw ``bytes``, so we decode them and
limit each value to 30 characters with ``repr`` to keep the output readable.
Some games put binary data in rules; see :class:`ClientEventRules` for the
available helpers and :doc:`/reference/arma3-rules-format` for Arma 3's binary
rules format.

What we built
-------------

We queried a server's INFO, PLAYER, and RULES responses with the synchronous
:class:`A2S` client, examined their fields, and closed the client cleanly.

Next, read the how-to guides for :doc:`/howto/query-arma3-mods-and-dlc`,
:doc:`/howto/monitor-many-servers`, or :doc:`/howto/script-server-status`, or
read :doc:`/explanation/about-client-lifecycles` to understand how clients
manage connections and retries.
