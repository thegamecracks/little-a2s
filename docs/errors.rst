Exceptions
==========

.. currentmodule:: little_a2s

This page covers the exception classes provided by little-a2s.

Every library-defined exception derives from :class:`Error`. Payload parsing
errors also derive from :class:`ValueError`, while argument, address, and
lifecycle errors refine the matching Python built-in exception type, so
existing ``except`` clauses keep working.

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

Base classes
------------

.. autoclass:: little_a2s.Error
   :exclude-members: add_note, with_traceback
   :special-members: __reduce__
.. autoclass:: little_a2s.PayloadError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ChallengeError
   :exclude-members: add_note, with_traceback

Protocol and payload errors
---------------------------

These errors derive from :class:`PayloadError` and are raised while parsing or
assembling datagrams.

.. autoclass:: little_a2s.NonPositiveResponseTotalError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ResponseIDMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ResponseTotalMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ResponsePartIndexRangeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.DuplicateResponsePartError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.CompressionMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.PayloadIndicesOutOfRangeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.DecompressionError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.PayloadSizeMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.PayloadChecksumMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.IncompletePayloadError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.MalformedPayloadError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.PacketSizeMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.UnknownPayloadHeaderError
   :exclude-members: add_note, with_traceback

Parser and reader errors
------------------------

These errors derive from :class:`Error` and refine :class:`ValueError` or
:class:`TypeError`.

.. autoclass:: little_a2s.UnknownExtraDataFlagError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.UnknownModPresenceError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.UnknownEnumValueError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.InvalidReaderInputError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ExpectedNullByteError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.SeparatorTypeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.SeparatorRangeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.UnexpectedTrailingDataError
   :exclude-members: add_note, with_traceback

Arma 3 rules errors
-------------------

These errors derive from :class:`Error` and :class:`ValueError`, and are raised
when decoding binary Arma 3 / DayZ rules.

.. autoclass:: little_a2s.UnsupportedArma3VersionError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ChunkTotalMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.DuplicateChunkError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.NoArma3ChunksError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.MissingArma3ChunksError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.IncompleteEscapeSequenceError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.UnknownEscapeSequenceError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.DifficultyRangeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.SteamIDLengthError
   :exclude-members: add_note, with_traceback

Address errors
--------------

These errors derive from :class:`Error` and refine :class:`TypeError`,
:class:`ValueError`, or :class:`OSError` when validating or resolving UDP
addresses.

.. autoclass:: little_a2s.AddressTupleTypeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressLengthError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressFieldTypeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressFieldRangeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressHostTypeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressPortTypeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressPortRangeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressHostFormatError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.NonIPv6TupleError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.InvalidSocketTypeError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.AddressResolutionError
   :exclude-members: add_note, with_traceback

Client and transport errors
---------------------------

These errors derive from :class:`Error` and refine :class:`TypeError`,
:class:`RuntimeError`, or :class:`OSError` for client and transport lifecycle
misuse.

.. autoclass:: little_a2s.RemoteAddressDisallowedError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.MissingRemoteAddressError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.EventLoopMismatchError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ClientAlreadyStartedError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.ConnectorDidNotConnectError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.TransportNotConnectedError
   :exclude-members: add_note, with_traceback
.. autoclass:: little_a2s.TransportAlreadyConnectedError
   :exclude-members: add_note, with_traceback
