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
   :special-members: __reduce__
.. autoclass:: little_a2s.PayloadError
.. autoclass:: little_a2s.ChallengeError

Protocol and payload errors
---------------------------

These errors derive from :class:`PayloadError` and are raised while parsing or
assembling datagrams.

.. autoclass:: little_a2s.NonPositiveResponseTotalError
.. autoclass:: little_a2s.ResponseIDMismatchError
.. autoclass:: little_a2s.ResponseTotalMismatchError
.. autoclass:: little_a2s.ResponsePartIndexRangeError
.. autoclass:: little_a2s.DuplicateResponsePartError
.. autoclass:: little_a2s.CompressionMismatchError
.. autoclass:: little_a2s.PayloadIndicesOutOfRangeError
.. autoclass:: little_a2s.DecompressionError
.. autoclass:: little_a2s.PayloadSizeMismatchError
.. autoclass:: little_a2s.PayloadChecksumMismatchError
.. autoclass:: little_a2s.IncompletePayloadError
.. autoclass:: little_a2s.MalformedPayloadError
.. autoclass:: little_a2s.PacketSizeMismatchError
.. autoclass:: little_a2s.UnknownPayloadHeaderError

Parser and reader errors
------------------------

These errors derive from :class:`Error` and refine :class:`ValueError` or
:class:`TypeError`.

.. autoclass:: little_a2s.UnknownExtraDataFlagError
.. autoclass:: little_a2s.UnknownModPresenceError
.. autoclass:: little_a2s.UnknownEnumValueError
.. autoclass:: little_a2s.InvalidReaderInputError
.. autoclass:: little_a2s.ExpectedNullByteError
.. autoclass:: little_a2s.SeparatorTypeError
.. autoclass:: little_a2s.SeparatorRangeError
.. autoclass:: little_a2s.UnexpectedTrailingDataError

Arma 3 rules errors
-------------------

These errors derive from :class:`Error` and :class:`ValueError`, and are raised
when decoding binary Arma 3 / DayZ rules.

.. autoclass:: little_a2s.UnsupportedArma3VersionError
.. autoclass:: little_a2s.ChunkTotalMismatchError
.. autoclass:: little_a2s.DuplicateChunkError
.. autoclass:: little_a2s.NoArma3ChunksError
.. autoclass:: little_a2s.MissingArma3ChunksError
.. autoclass:: little_a2s.IncompleteEscapeSequenceError
.. autoclass:: little_a2s.UnknownEscapeSequenceError
.. autoclass:: little_a2s.DifficultyRangeError
.. autoclass:: little_a2s.SteamIDLengthError

Address errors
--------------

These errors derive from :class:`Error` and refine :class:`TypeError`,
:class:`ValueError`, or :class:`OSError` when validating or resolving UDP
addresses.

.. autoclass:: little_a2s.AddressTupleTypeError
.. autoclass:: little_a2s.AddressLengthError
.. autoclass:: little_a2s.AddressFieldTypeError
.. autoclass:: little_a2s.AddressFieldRangeError
.. autoclass:: little_a2s.AddressHostTypeError
.. autoclass:: little_a2s.AddressPortTypeError
.. autoclass:: little_a2s.AddressPortRangeError
.. autoclass:: little_a2s.AddressHostFormatError
.. autoclass:: little_a2s.NonIPv6TupleError
.. autoclass:: little_a2s.InvalidSocketTypeError
.. autoclass:: little_a2s.AddressResolutionError

Client and transport errors
---------------------------

These errors derive from :class:`Error` and refine :class:`TypeError`,
:class:`RuntimeError`, or :class:`OSError` for client and transport lifecycle
misuse.

.. autoclass:: little_a2s.RemoteAddressDisallowedError
.. autoclass:: little_a2s.MissingRemoteAddressError
.. autoclass:: little_a2s.EventLoopMismatchError
.. autoclass:: little_a2s.ClientAlreadyStartedError
.. autoclass:: little_a2s.ConnectorDidNotConnectError
.. autoclass:: little_a2s.TransportNotConnectedError
.. autoclass:: little_a2s.TransportAlreadyConnectedError
