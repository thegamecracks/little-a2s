.. _query-arma3-mods-and-dlc:

.. currentmodule:: little_a2s

How to query an Arma 3 server's mods and DLC
============================================

Arma 3 and DayZ servers send required mods, Creator DLC, and server signatures
in a binary rules payload. Use :class:`Arma3Rules` to parse that payload after
querying the server.

Query and parse the server
--------------------------

If you want to list a server's mods and DLC, query A2S_INFO first to confirm the
server is Arma 3 or DayZ, then query A2S_RULES and pass the response to
:meth:`Arma3Rules.from_rules`. The complete script is available at
``examples/arma3_mods.py``:

.. literalinclude:: ../../examples/arma3_mods.py
   :language: python

The script prints each required mod with its Steam ID and whether it is a
Creator DLC, then lists the server signatures. Each mod entry exposes
``steam_id``, ``name``, and ``dlc``. Signatures are the key names loaded on the
server without the ``.bikey`` suffix. DLC entries often have an empty ``name``,
so the script falls back to ``Creator DLC (<steam_id>)``.

If the rules payload is malformed, :meth:`Arma3Rules.from_rules` raises
:exc:`EOFError` or :exc:`ValueError`. The script reports the failure to stderr
and exits with status 1 instead of printing partial mod data. See
:doc:`/reference/arma3-rules-format` for the accepted payload format and
exceptions.

If your application already uses asyncio, call ``await a2s.rules()`` on
:class:`AsyncA2S` and pass the result to the same
:meth:`Arma3Rules.from_rules` method.

.. seealso::

   For filtering an installed mod library against the server's signatures and
   producing launcher presets, see `arma3-query-modpack
   <https://github.com/thegamecracks/arma3-query-modpack>`_.
