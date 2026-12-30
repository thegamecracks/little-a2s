.. _protocol-behaviour:

.. currentmodule:: little_a2s

Protocol behaviour reference
============================

This page records the exact behavior of the sans-I/O protocol classes and
multipart response helper. For the wire format and processing model, see
:doc:`/explanation/about-protocol-processing`. For signatures and class
listings, see :doc:`/protocol`.

Protocol state
--------------

:class:`A2SClientProtocol` implements the Source multipart dialect by default.
:class:`A2SGoldsourceClientProtocol` pins ``dialect=Dialect.GOLDSOURCE`` and
otherwise shares the same payload parsing, validation, atomic reception, and
event queue semantics.

``challenge`` starts at ``-1`` and supplies the challenge field of every packet
created by :meth:`~A2SClientProtocol.info`,
:meth:`~A2SClientProtocol.players`, and
:meth:`~A2SClientProtocol.rules`. Those methods return a new packet without
altering protocol state. ``dialect`` defaults to :attr:`Dialect.SOURCE`. Neither
attribute is filtered or validated against incoming payload types.

:meth:`~A2SClientProtocol.events_received` returns queued events in emission
order and clears the queue. Calling it again without receiving new datagrams
returns an empty list.

:meth:`~A2SClientProtocol.invalidate_response` removes and returns the buffered
:class:`MultiPartResponse` for the exact ``response_id``, along with any
associated Source size metadata, or returns ``None`` when none is stored. Other
response IDs are unaffected.

Receiving datagrams
-------------------

:meth:`A2SClientProtocol.receive_datagram` processes one datagram atomically
and emits at most one event.

On success it may update ``challenge``, buffered multipart responses, and the
event queue. A complete multipart response emits its event only after all parts
are assembled, decompressed when necessary, and parsed successfully; the
buffered response is removed before the event is queued. Partial parts produce
no events. Incoming payloads are not filtered by which request method created
the last packet.

After assembly and decompression, one leading ``0xFFFFFFFF`` simple-response
header is stripped from a multipart payload before payload selector dispatch.
Simple responses are not normalized. A challenge event updates ``challenge``
when it is parsed.

On failure, ``challenge``, every buffered multipart response, and the event
queue are identical to their state before the call. Malformed framing,
metadata, payloads, compression, or trailing bytes raise a
:class:`PayloadError` subclass, never a raw :exc:`EOFError` or
:exc:`ValueError`.

Reception raises:

- :class:`IncompletePayloadError`: the datagram or payload is truncated.
- :class:`MalformedPayloadError`: a payload is malformed or has trailing bytes.
- :class:`UnknownPayloadHeaderError`: the payload selector byte is unknown.
- :class:`PayloadError` subclasses for multipart validation failures, including
  :class:`NonPositiveResponseTotalError`, :class:`ResponseIDMismatchError`,
  :class:`ResponseTotalMismatchError`, :class:`ResponsePartIndexRangeError`,
  :class:`DuplicateResponsePartError`, :class:`CompressionMismatchError`,
  :class:`PacketSizeMismatchError`, :class:`PayloadIndicesOutOfRangeError`,
  :class:`DecompressionError`, :class:`PayloadSizeMismatchError`, and
  :class:`PayloadChecksumMismatchError`.

Multipart response helper
-------------------------

:class:`MultiPartResponse` is keyword-only, slotted, and mutable. Public fields
are ``id`` (the full raw response ID including the Source compression bit),
``total``, ``compressed`` (the Source compression header or ``None``), and
``payloads`` (a mutable dict mapping zero-based indices to payload bytes).

:meth:`MultiPartResponse.add` validates before storing the payload under
``header.current``:

- ``total > 0``
- ``header.id == self.id``
- ``header.total == self.total``
- ``0 <= header.current < self.total``
- ``header.current`` is not already in ``payloads``
- for :class:`MultiHeader`, ``header.compressed == self.compressed``

A failed check raises a :class:`PayloadError` subclass and leaves ``payloads``
unchanged: :class:`NonPositiveResponseTotalError`,
:class:`ResponseIDMismatchError`, :class:`ResponseTotalMismatchError`,
:class:`ResponsePartIndexRangeError`, :class:`DuplicateResponsePartError`, or
:class:`CompressionMismatchError`.

:meth:`MultiPartResponse.assemble` raises
:class:`NonPositiveResponseTotalError` when ``total <= 0`` and
:class:`PayloadIndicesOutOfRangeError` when any stored key is not an integer in
``0..total - 1``. It returns ``None`` while the stored keys are a proper subset
of ``0..total - 1``. Once all indices are present, it concatenates payloads in
ascending index order.

Compressed responses are decompressed with bz2 and checked against
``compressed.size`` and the unsigned CRC32 ``compressed.checksum``. Failures
raise :class:`DecompressionError`, :class:`PayloadSizeMismatchError`, or
:class:`PayloadChecksumMismatchError`. Repeated calls on a complete response
are idempotent and return the same bytes without mutating parts; failed calls
leave parts unchanged.
