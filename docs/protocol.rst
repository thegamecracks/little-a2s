Protocol Classes
================

.. currentmodule:: little_a2s

This covers the Sans-I/O interface provided by little-a2s.

Wire format
-----------

Multi-byte integers are little-endian unless stated otherwise. Signed integers
use two's-complement encoding, and floats are IEEE 754 binary32. A cstring ends
with ``0x00``. Text fields decode as UTF-8 with replacement, while rule keys
and values remain raw ``bytes``.

Every server datagram starts with a signed 32-bit header type: ``-1`` for a
simple response or ``-2`` for a multipart response. Any other value is
malformed. A simple response carries its payload directly after the header.

A Source multipart response continues with:

======= ======= =======================================================
Field   Type    Meaning
======= ======= =======================================================
id      uint32  response identifier including the compression bit
total   uint8   number of parts, greater than zero
current uint8   zero-based part index, less than ``total``
size    uint16  maximum packet size
size*   uint32  decompressed size when compressed
crc*    uint32  CRC32 of uncompressed payload when compressed
======= ======= =======================================================

Compression is present exactly when bit ``0x80000000`` of ``id`` is set. The
full raw ``id`` identifies matching parts, and every part must carry the same
``id``, ``total``, ``size``, and compression metadata as the first part.

A Goldsource multipart response continues with a ``uint32`` response ``id``
and one packet-number byte. Its high nibble is the zero-based ``current`` index
and its low nibble is ``total``: ``current = byte >> 4`` and
``total = byte & 0x0F``.

Some servers nest a redundant simple-response header inside a multipart
payload, so the assembled payload starts with ``0xFFFFFFFF`` before its format
selector. Protocols strip one leading ``0xFFFFFFFF`` from multipart payloads
after decompression; simple responses are not normalized.

The first byte of each assembled payload selects its format:

===== =============================
Byte  Payload
===== =============================
0x41  ``S2C_CHALLENGE``
0x49  Source ``A2S_INFO``
0x6D  Goldsource ``A2S_INFO``
0x44  ``A2S_PLAYER``
0x45  ``A2S_RULES``
===== =============================

Challenge payloads carry one signed 32-bit integer.

Source INFO payloads carry, in order:

- ``protocol: uint8``
- four cstrings: ``name``, ``map``, ``folder``, and ``game``
- ``id: uint16``
- three ``uint8`` values: ``players``, ``max_players``, and ``bots``
- single-byte ``type``, ``environment``, ``visibility``, and ``vac``
- a ``version`` cstring
- an optional EDF flag byte, followed by fields in this order: ``port``
  (``0x80``), ``steam_id`` (``0x10``), ``spectator_port`` and
  ``spectator_name`` (``0x40``), ``keywords`` (``0x20``), and ``game_id``
  (``0x01``)

Bits outside ``0xF1`` are malformed. A flag byte of ``0x00`` produces an
:class:`ExtraInfo` with all optional fields unset.

Goldsource INFO payloads carry five cstrings (``address``, ``name``, ``map``,
``folder``, and ``game``), three ``uint8`` values (``players``, ``max_players``,
and ``protocol``), single-byte ``type`` and ``environment`` (accepted
case-insensitively because legacy servers send uppercase letters),
``visibility``, a mod presence byte (``0`` or ``1``), ``vac``, and ``bots``.
When present, the mod record contains ``link`` and ``download_link`` cstrings,
one null byte, ``version: uint32``, ``size: uint32``, ``type: uint8``, and
``dll: uint8``.

Player payloads start with a ``uint8`` count followed by records containing
``index: uint8``, a ``name`` cstring, ``score: int32``, and
``duration: float32``. A count of ``0xFF`` is treated as an overflow sentinel
for Rust servers, which send ``0xFF`` and append standard records until EOF when
more than 255 players are online; at least 255 complete records are still
required. Rules payloads start with a ``uint16`` count followed by that many
raw-byte cstring name/value pairs; repeated names use the last value.

Payload parsers must consume exactly the defined bytes and reject truncation,
invalid values, and unexpected trailing data, except for the ``0xFF`` player
count which terminates at a clean EOF record boundary as described above.
Direct parser methods raise ``EOFError`` for truncation and ``ValueError`` for
malformed data. Protocol and client interfaces translate those failures to
:class:`PayloadError`.

Protocols
---------

.. autoclass:: little_a2s.Dialect
   :no-inherited-members:
.. autoclass:: little_a2s.A2SClientProtocol
.. autoclass:: little_a2s.A2SGoldsourceClientProtocol

Events
------

.. autoclass:: little_a2s.Event
.. autoclass:: little_a2s.ClientEvent
.. autoclass:: little_a2s.ClientEventChallenge
.. autoclass:: little_a2s.ClientEventGoldsourceInfo
.. autoclass:: little_a2s.ClientEventInfo
.. autoclass:: little_a2s.ClientEventPlayers
.. autoclass:: little_a2s.ClientEventRules
.. autoclass:: little_a2s.Environment
   :no-inherited-members:
.. autoclass:: little_a2s.ExtraInfo
.. autoclass:: little_a2s.GoldsourceMod
.. autoclass:: little_a2s.GoldsourceModDLL
   :no-inherited-members:
.. autoclass:: little_a2s.GoldsourceModType
   :no-inherited-members:
.. autoclass:: little_a2s.Player
.. autoclass:: little_a2s.ServerType
   :no-inherited-members:
.. autoclass:: little_a2s.VAC
   :no-inherited-members:
.. autoclass:: little_a2s.Visibility
   :no-inherited-members:

Headers
-------

.. autoclass:: little_a2s.Header
.. autoclass:: little_a2s.HeaderType
   :no-inherited-members:
.. autoclass:: little_a2s.SimpleHeader
.. autoclass:: little_a2s.MultiHeader
.. autoclass:: little_a2s.Compression
.. autoclass:: little_a2s.MultiGoldsourceHeader

Packets
-------

.. autoclass:: little_a2s.Packet
.. autoclass:: little_a2s.ClientPacket
.. autoclass:: little_a2s.ClientPacketInfo
.. autoclass:: little_a2s.ClientPacketPlayers
.. autoclass:: little_a2s.ClientPacketRules

Utilities
---------

.. autoclass:: little_a2s.MultiPartResponse
.. autoclass:: little_a2s.Readable
.. autoclass:: little_a2s.Reader
.. autofunction:: little_a2s.filter_type
.. autofunction:: little_a2s.first
.. autofunction:: little_a2s.last
