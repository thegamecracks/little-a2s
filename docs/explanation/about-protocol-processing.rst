.. _protocol-processing:

.. currentmodule:: little_a2s

About protocol processing
=========================

The sans-I/O protocol classes turn datagrams into typed events without
performing any I/O. The synchronous and asynchronous clients wrap these classes
to add sockets, transports, timeouts, and scheduling. This page describes the
wire format and the processing model they share. For the exact state-machine
contract, see :doc:`/reference/protocol-behaviour`.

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

Framing dialects
----------------

Source and Goldsource framing differ only in how they encode multipart headers.
Both dialects recognize every payload type; a Goldsource server can still send
a Source INFO payload, and a Source server can use the Goldsource multipart
header layout. :class:`Dialect` selects which multipart decoder the protocol
uses.

The Source header carries the full response ID and a separate current index and
total, plus an optional compressed size and checksum. The Goldsource header
packs current and total into one byte to save space. In both dialects the raw
response ID identifies which parts belong together, so a client can buffer
interleaved multipart responses from the same server.

The compression bit is part of the Source response ID rather than a separate
flag. Keeping the raw ID preserves the server's identifier for matching parts
and also tells the protocol whether decompression metadata follows.

Multipart assembly
------------------

A multipart response is buffered by response ID until every part arrives. Each
part validates the response ID, total, current index, and Source compression
metadata before it is stored. Duplicate parts, out-of-range indices, and
non-positive totals are rejected instead of overwriting buffered data.

When the last missing part arrives, the protocol concatenates the parts in
ascending index order. Compressed payloads are decompressed with bz2 and
checked against the expected decompressed size and CRC32 checksum. Only after
assembly, decompression, and payload parsing all succeed does the protocol
queue the event and remove the buffered response.

This ordering is why a malformed datagram cannot corrupt protocol state. The
protocol works on a staged copy of an existing multipart response, validates
the payload before committing, and only updates the stored challenge or event
queue after every step succeeds. A failed datagram leaves the challenge,
buffered parts, and queued events exactly as they were, which lets a client
report the error without discarding partial responses that another datagram
could still complete.

Nested simple headers
---------------------

Some servers wrap a multipart payload with an extra ``0xFFFFFFFF`` simple
header even though the multipart header already identifies the datagram.
Protocols strip one such leading header from assembled multipart payloads after
decompression and before reading the payload selector. Simple responses are not
normalized, so extra leading bytes in a simple response remain malformed.

Using the protocol directly
---------------------------

:class:`A2SClientProtocol` is a state machine rather than a socket wrapper. Feed
it received datagrams with :meth:`~A2SClientProtocol.receive_datagram`, create
outbound packets with :meth:`~A2SClientProtocol.info`,
:meth:`~A2SClientProtocol.players`, and :meth:`~A2SClientProtocol.rules`, and
drain the resulting events with :meth:`~A2SClientProtocol.events_received`.
Incoming events are not filtered by which request method created the last
packet, so your transport is responsible for matching events to requests and
for timeouts. See :doc:`/reference/protocol-behaviour` for the exact method
contracts and exception types.
