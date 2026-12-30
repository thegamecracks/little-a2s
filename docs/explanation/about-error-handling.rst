.. _error-handling:

.. currentmodule:: little_a2s

About error handling
====================

little-a2s separates failures by where they come from and by the standard
Python exception type a caller is likely to catch. This page explains that
model and how to respond to malformed server responses. For the exception
hierarchy and per-class details, see :doc:`/errors`. For how clients handle
failed datagrams during a request, see
:doc:`/explanation/about-client-lifecycles`.

Why the exception hierarchy is shaped this way
----------------------------------------------

Every library-defined exception derives from :class:`Error`, so you can catch
all library failures with one handler. Concrete exceptions also derive from the
standard exception they refine: parsing errors derive from :exc:`ValueError`,
argument and address shape errors from :exc:`TypeError`, lifecycle failures from
:exc:`RuntimeError`, and resolution or socket failures from :exc:`OSError`.
Existing handlers written for those built-in types keep working.

Malformed server data has its own branch under :class:`PayloadError`, which
also derives from :exc:`ValueError`. Its subclasses identify the particular
wire-format failure, such as a mismatched response ID, a duplicate multipart
part, a failed decompression checksum, or trailing bytes. A caller that only
wants to know "the server sent something invalid" can catch
:class:`PayloadError`; a caller diagnosing the server implementation can catch
the specific subclass and read its public context attributes.

Parser and reader errors outside the payload branch cover malformed enum values,
invalid reader input, bad escape sequences, and similar lower-level failures.
When a direct parser seam raises :exc:`EOFError`, protocol and client
interfaces wrap it in :class:`IncompletePayloadError` or another
:class:`PayloadError` subclass, preserving the original failure in
``__cause__``. That keeps the top-level API consistent even though direct
parsers still follow simpler ``EOFError`` and :exc:`ValueError` conventions.

Clients do not leave partial state behind when a response fails. Protocol
reception is atomic: a malformed datagram raises without changing the stored
challenge, multipart buffers, or queued events. On the async client, one
malformed datagram fails every active request for that address with the same
:class:`PayloadError` instance, while queued requests and other addresses
continue normally.

Exception context and pickling
------------------------------

Concrete exceptions set their message as both ``str(exc)`` and the sole item in
``exc.args``. Contextual values are exposed as public attributes, such as
``UnexpectedTrailingDataError.data`` or ``MissingArma3ChunksError.missing``, so
you can inspect them without parsing the message string.
:meth:`Error.__reduce__` preserves both the message and those public attributes
when an exception is unpickled.

.. _exception-troubleshooting:

Troubleshooting malformed server responses
------------------------------------------

If a query fails with a parsing exception, the game server or one of its mods
usually sent a response that does not match the A2S wire format. Custom server
implementations, modded servers, and older games that extend the protocol are
common sources. Retrying the query can help when a single response was corrupt,
and updating or restarting the server can help when the problem persists.

Report the problem to the server or game maintainers when the server sends
malformed data for its own response type. File an issue on the
`little-a2s issue tracker <https://github.com/thegamecracks/little-a2s/issues>`_
if the payload follows the documented protocol and little-a2s rejects it, or if
the error points to a parser or client bug.

Include the exception class and message, any public context attributes (such as
``UnexpectedTrailingDataError.data`` or ``MissingArma3ChunksError.missing``),
the response type (``A2S_INFO``, ``A2S_PLAYER``, ``A2S_RULES``, and so on), the
game and server version if known, and the raw response bytes or debug logs if
available. Protocol errors often wrap an underlying parser error in
``__cause__``; include that cause too.
