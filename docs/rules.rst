Game-Specific Rules
===================

.. meta::
   :description: API reference for little-a2s game-specific rule parsers such as Arma3Rules.

.. versionadded:: 0.3.0

This provides a few classes for parsing some game-specific rules, in particular
Arma 3 and its relatives like DayZ, which uses the A2S_RULES response to send
a binarized list of game details, mods, and signatures.

For how the binary rules payload is put together, see
:doc:`/explanation/about-arma3-rules`. For the exact parsing contract and
exception list, see :doc:`/reference/arma3-rules-format`.

Arma 3
------

.. autoclass:: little_a2s.Arma3Rules
.. autoclass:: little_a2s.Arma3DLC
   :no-inherited-members:
.. autoclass:: little_a2s.Arma3Difficulty
.. autoclass:: little_a2s.Arma3Mod
