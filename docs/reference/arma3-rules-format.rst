.. _arma3-rules-format:

.. currentmodule:: little_a2s

Arma 3 rules format reference
=============================

This page records the exact parsing contract for :class:`Arma3Rules` and its
helper types. For the payload structure and design context, see
:doc:`/explanation/about-arma3-rules`. For class and field listings, see
:doc:`/rules`.

Arma3Rules construction
-----------------------

:class:`Arma3Rules` instances are keyword-only, slotted, and mutable.
Collection fields are annotated as :class:`~collections.abc.Sequence` and keep
the backing collection passed to the constructor without copying. Manual
construction performs no validation; :meth:`Arma3Rules.from_rules` validates
payloads.

:meth:`Arma3Rules.from_rules` accepts a mapping of raw byte keys to raw byte
values or a :class:`ClientEventRules`, in which case it uses its ``rules``
mapping. Keys and values are read as raw bytes and are not decoded as UTF-8
at this stage.

Entries whose keys are not exactly two bytes are ignored. Two-byte keys are
one-based ``(current, final)`` chunks collected independently of mapping order.
Every index from 1 through ``final`` must appear exactly once, with
``final >= 1``. Values are concatenated in ascending index order.

After concatenation, escape sequences are translated in a single left-to-right
pass:

- ``01 01`` becomes ``01``.
- ``01 02`` becomes ``00``.
- ``01 03`` becomes ``FF``.
- Other bytes pass through unchanged.
- An incomplete or unknown escape sequence is malformed.

The payload supports versions 2 and 3:

- Version 2 reads a 16-bit DLC flag and forces the difficulty to
  ``Arma3Difficulty.from_int(0)``.
- Version 3 reads a 16-bit DLC flag, then a 16-bit difficulty decoded with
  :meth:`Arma3Difficulty.from_int`.

One 32-bit hash is read for each set DLC bit, including bits without an
:class:`Arma3DLC` member. Next comes a mod count and that many mod records (see
:meth:`Arma3Mod.from_reader`), then a signature count and that many
variable-length signatures. Mod names and signatures decode as UTF-8 with
replacement. Zero mods and zero signatures are valid.

After all signatures, version 2 payloads may contain an optional DayZ
description. No remaining bytes produces ``description=None``. Otherwise, a
single ``read_varchar1()`` byte string is decoded as UTF-8 with replacement and
must consume all remaining bytes. A short description body raises
:exc:`EOFError`; bytes left after the description are malformed. Version 3
payloads always set ``description=None`` and reject any trailing bytes.

As a top-level parser seam, this method rejects trailing data after parsing all
fields. Truncated data raises :exc:`EOFError`; malformed data raises a
:class:`ValueError` subclass.

:meth:`Arma3Rules.from_rules` raises:

- :exc:`EOFError`: not enough bytes could be read, including a short DayZ
  description body.
- :class:`ChunkTotalMismatchError`: two chunks declared different totals.
- :class:`DuplicateChunkError`: a chunk index appeared more than once.
- :class:`NoArma3ChunksError`: no two-byte chunk entries were present.
- :class:`MissingArma3ChunksError`: one or more expected chunk indices were
  absent or out of range.
- :class:`IncompleteEscapeSequenceError`: an escape sequence ended in the
  middle of the data.
- :class:`UnknownEscapeSequenceError`: an escape sequence used an unknown
  escaped byte.
- :class:`UnsupportedArma3VersionError`: the payload version was not 2 or 3.
- :class:`SteamIDLengthError`: a mod Steam ID length was outside 1 through 8.
- :class:`UnexpectedTrailingDataError`: unread bytes followed the parsed
  payload.
- :exc:`ValueError`: the payload was otherwise malformed.

Difficulty decoding
-------------------

:class:`Arma3Difficulty` instances are keyword-only, slotted, and frozen value
objects. They are hashable when all field values are hashable. Manual
construction performs no validation; use :meth:`Arma3Difficulty.from_int` to
decode the 16-bit payload value.

:meth:`Arma3Difficulty.from_int` accepts ``0 <= n <= 0xFFFF`` and decodes
``difficulty`` from bits 0..2, ``skill`` from bits 3..5,
``advanced_flight_model`` from bit 6, ``third_person_view`` from bit 7, and
``weapon_crosshair`` from bit 8. Higher bits within the 16-bit input are
ignored. Values outside the range raise :class:`DifficultyRangeError`.

Mod records
-----------

:class:`Arma3Mod` instances are keyword-only, slotted, and frozen value
objects. They are hashable when all field values are hashable. Manual
construction performs no validation; :meth:`Arma3Mod.from_reader` parses payload
records.

:meth:`Arma3Mod.from_reader` consumes exactly one mod record and leaves any
enclosing fields for the caller. It does not check for trailing data. The
record contains:

- A 32-bit ``hash``.
- A length byte whose bit ``0x10`` is the ``dlc`` flag and whose low nibble is
  the Steam ID length. Only bit ``0x10`` and the low nibble are defined.
- A Steam ID stored as an unsigned little-endian integer of that length.
- A ``read_varchar1()`` name decoded as UTF-8 with replacement.

It raises :exc:`EOFError` when not enough bytes can be read and
:class:`SteamIDLengthError` when the Steam ID length nibble is outside 1
through 8.
