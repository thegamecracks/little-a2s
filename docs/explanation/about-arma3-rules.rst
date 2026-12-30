.. _arma3-rules:

.. currentmodule:: little_a2s

About Arma 3 rules
==================

Arma 3 and related Real Virtuality games such as DayZ use ``A2S_RULES`` to send
a binary payload describing the server's DLC, required mods, signatures, and
difficulty settings. :class:`Arma3Rules` turns that payload into a structured
object. This page explains how the payload is put together. For a task-oriented
recipe, see :doc:`/howto/query-arma3-mods-and-dlc`. For the exact parsing
contract and exception list, see :doc:`/reference/arma3-rules-format`.

From rules mapping to bytes
---------------------------

The rules response is a mapping of raw byte keys to raw byte values, which is
an awkward container for a binary payload. Real Virtuality works around this by
splitting the payload into 125-byte chunks and storing each chunk under a
two-byte key: the current chunk index and the final chunk index, both one-based.

Other rule entries whose keys are not exactly two bytes are left alone. The
two-byte entries are collected independently of mapping order and concatenated
in ascending index order. A complete, unambiguous chunk set is required: every
index from 1 through the final index must appear exactly once, and the final
index must be at least 1. Missing, duplicated, or conflicting chunks are
rejected rather than guessed at.

Escaped bytes
-------------

After the chunks are concatenated, the payload is scanned once from left to
right for escape sequences:

- ``01 01`` becomes ``01``.
- ``01 02`` becomes ``00``.
- ``01 03`` becomes ``FF``.

Any other byte passes through unchanged. An escape sequence that ends in the
middle of the data or uses an unknown second byte makes the payload malformed.
Decoding happens in one pass, so an escaped byte produced by one sequence is not
rescanned as the start of another.

Payload versions
----------------

The first two bytes are the payload version and general overflow flags. Version
2 and version 3 share the same overall structure: DLC flags, one 32-bit hash for
each set DLC bit, a mod count and mod records, then a signature count and that
many variable-length signatures.

Version 2 was also used by DayZ with a variation that does not match the wiki's
format. After the DLC flag, the difficulty is fixed to
``Arma3Difficulty.from_int(0)`` instead of reading a difficulty field. Version 3
reads a 16-bit DLC flag followed by a 16-bit difficulty integer.

A 32-bit hash is read for every set DLC bit, including bits that do not have a
named :class:`Arma3DLC` member. The flags therefore preserve unknown bits up to
``0xFFFF`` instead of discarding them. Mod records and signatures follow; names
and signatures decode as UTF-8 with replacement, and zero mods or zero
signatures are valid.

Version 2 payloads may end with an optional DayZ server description. No bytes
left after the signatures means no description. Otherwise one
``read_varchar1()`` byte string is decoded as UTF-8 with replacement and must
consume all remaining bytes. Version 3 always has no description and rejects
trailing bytes.

Mod records
-----------

Each mod record carries a 32-bit hash, a length byte, a little-endian Steam ID
of that length, and a ``read_varchar1()`` name. The low nibble of the length
byte gives the Steam ID length in bytes, while bit ``0x10`` marks the mod as
DLC. Only that bit and the low nibble are defined. The length must be between 1
and 8, so the parser rejects zero, oversized, or malformed Steam IDs.

Difficulty bits
---------------

:meth:`Arma3Difficulty.from_int` unpacks the 16-bit difficulty value into five
fields. The low three bits hold the difficulty level, the next three bits hold
AI skill, and the following three bits are single booleans for advanced flight
model, third-person view, and weapon crosshair. Higher bits within the 16-bit
input are ignored. Values outside ``0..0xFFFF`` are rejected because they do
not fit the wire field.
