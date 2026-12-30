.. _errors:

.. currentmodule:: little_a2s

Exceptions
==========

.. meta::
   :description: API reference for the little-a2s exception hierarchy.

This page covers the exception classes provided by little-a2s.

Every library-defined exception derives from :class:`Error`. Payload parsing
errors also derive from :class:`ValueError`, while argument, address, and
lifecycle errors refine the matching Python built-in exception type, so
existing ``except`` clauses keep working. For the reasoning behind the
hierarchy and guidance on diagnosing malformed responses, see
:doc:`/explanation/about-error-handling`.

Concrete exceptions set their message as both ``str(exc)`` and the sole item in
``exc.args``. Contextual values are exposed as public attributes, and
:meth:`Error.__reduce__` preserves both the message and public attributes when
an exception is pickled.

Exception hierarchy
-------------------

* :class:`Error`

  * :class:`AddressFieldRangeError` (also :exc:`ValueError`)
  * :class:`AddressFieldTypeError` (also :exc:`TypeError`)
  * :class:`AddressHostFormatError` (also :exc:`ValueError`)
  * :class:`AddressHostTypeError` (also :exc:`TypeError`)
  * :class:`AddressLengthError` (also :exc:`TypeError`)
  * :class:`AddressPortRangeError` (also :exc:`ValueError`)
  * :class:`AddressPortTypeError` (also :exc:`TypeError`)
  * :class:`AddressResolutionError` (also :exc:`OSError`)
  * :class:`AddressTupleTypeError` (also :exc:`TypeError`)
  * :class:`ChallengeError`
  * :class:`ChunkTotalMismatchError` (also :exc:`ValueError`)
  * :class:`ClientAlreadyStartedError` (also :exc:`RuntimeError`)
  * :class:`ConnectorDidNotConnectError` (also :exc:`RuntimeError`)
  * :class:`DifficultyRangeError` (also :exc:`ValueError`)
  * :class:`DuplicateChunkError` (also :exc:`ValueError`)
  * :class:`EventLoopMismatchError` (also :exc:`RuntimeError`)
  * :class:`ExpectedNullByteError` (also :exc:`ValueError`)
  * :class:`IncompleteEscapeSequenceError` (also :exc:`ValueError`)
  * :class:`InvalidReaderInputError` (also :exc:`TypeError`)
  * :class:`InvalidSocketTypeError` (also :exc:`TypeError`)
  * :class:`MissingArma3ChunksError` (also :exc:`ValueError`)
  * :class:`MissingRemoteAddressError` (also :exc:`TypeError`)
  * :class:`NoArma3ChunksError` (also :exc:`ValueError`)
  * :class:`NonIPv6TupleError` (also :exc:`TypeError`)
  * :class:`PayloadError` (also :exc:`ValueError`)

    * :class:`CompressionMismatchError`
    * :class:`DecompressionError`
    * :class:`DuplicateResponsePartError`
    * :class:`IncompletePayloadError`
    * :class:`MalformedPayloadError`
    * :class:`NonPositiveResponseTotalError`
    * :class:`PacketSizeMismatchError`
    * :class:`PayloadChecksumMismatchError`
    * :class:`PayloadIndicesOutOfRangeError`
    * :class:`PayloadSizeMismatchError`
    * :class:`ResponseIDMismatchError`
    * :class:`ResponsePartIndexRangeError`
    * :class:`ResponseTotalMismatchError`
    * :class:`UnknownPayloadHeaderError`

  * :class:`RemoteAddressDisallowedError` (also :exc:`TypeError`)
  * :class:`SeparatorRangeError` (also :exc:`ValueError`)
  * :class:`SeparatorTypeError` (also :exc:`TypeError`)
  * :class:`SteamIDLengthError` (also :exc:`ValueError`)
  * :class:`TransportAlreadyConnectedError` (also :exc:`RuntimeError`)
  * :class:`TransportNotConnectedError` (also :exc:`RuntimeError`)
  * :class:`UnexpectedTrailingDataError` (also :exc:`ValueError`)
  * :class:`UnknownEnumValueError` (also :exc:`ValueError`)
  * :class:`UnknownEscapeSequenceError` (also :exc:`ValueError`)
  * :class:`UnknownExtraDataFlagError` (also :exc:`ValueError`)
  * :class:`UnknownModPresenceError` (also :exc:`ValueError`)
  * :class:`UnsupportedArma3VersionError` (also :exc:`ValueError`)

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
