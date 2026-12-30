.. _query-your-first-server:

.. currentmodule:: little_a2s

Query your first server
=======================

.. meta::
   :description: Query a game server with little-a2s and print its name, map, player list, and rules.

In this tutorial, we'll write a Python script to query a game server and print
its name, map, player list, and rules.

Before we start
---------------

Make sure you have these prerequisites:

- Python 3.11 or newer.
- An A2S-compatible game server. It can be your own game server or a public one.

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

This makes an `A2S_INFO <https://developer.valvesoftware.com/wiki/Server_queries#A2S_INFO>`_
request to the server using :meth:`A2S.info()`.

If the script exits with :exc:`TimeoutError`, the server failed to respond.
For the full list of failure types, see :doc:`/errors`.

Step 3: List the players
------------------------

Let's also query the player list using :meth:`A2S.players()`:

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

Step 4: Read the server rules
-----------------------------

Finally, let's query the rules with :meth:`A2S.rules()` and print the first few entries:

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
   decoded = rules.decode()
   for name, value in list(decoded.items())[:4]:
       print(f"- {name} = {value[:30]!r}")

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

The ``rules()`` method returns a :class:`ClientEventRules` event which mimics
a regular dictionary/mapping. Rule names and values are normally :class:`bytes`
since not all games return text data. However, most games do return text rules,
so you can use its :meth:`.decode() <ClientEventRules.decode>` method to decode
as UTF-8.

Next steps
----------

We queried a server's INFO, PLAYER, and RULES responses with the synchronous
:class:`A2S` client, examined their fields, and closed the client.

If you want to use asyncio, continue with
:doc:`/tutorials/query-servers-concurrently` to query several servers
concurrently.

Next, read the how-to guides for :doc:`/howto/query-arma3-mods-and-dlc`,
:doc:`/howto/monitor-many-servers`, or :doc:`/howto/script-server-status`, or
read :doc:`/explanation/about-client-lifecycles` to understand how clients
manage connections and retries.
