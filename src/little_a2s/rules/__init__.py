"""Parsers and models for game-specific A2S rule payloads.

This package currently provides Arma 3 and compatible Real Virtuality rules
parsing. :class:`Arma3Rules` accepts either a raw rules mapping or a
:class:`ClientEventRules`. It assembles the one-based binary chunks
independently of mapping order, translates Arma 3 escape sequences in a single
pass, and validates version 2 and version 3 payloads, including the optional
DayZ version 2 server description. Malformed rules raise specific
``ValueError`` subclasses.

The exported models are keyword-only dataclasses:

- :class:`Arma3Rules` is slotted and mutable. Its ``Sequence`` collection
  fields retain the caller-provided backing collections.
- :class:`Arma3Mod` and :class:`Arma3Difficulty` are slotted and frozen.
- :class:`Arma3DLC` is an :class:`~enum.IntFlag` that preserves unknown bits
  within the 16-bit field.

.. versionchanged:: 1.0.0

    Added DayZ version 2 descriptions and stricter chunk, escape, version, mod,
    and trailing-data validation with specific exception types.

"""

from .arma3 import (
    Arma3Difficulty as Arma3Difficulty,
    Arma3DLC as Arma3DLC,
    Arma3Mod as Arma3Mod,
    Arma3Rules as Arma3Rules,
)

__all__ = (
    "Arma3DLC",
    "Arma3Difficulty",
    "Arma3Mod",
    "Arma3Rules",
)
