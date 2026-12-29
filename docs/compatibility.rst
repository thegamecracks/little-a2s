Game compatibility
==================

little-a2s implements Valve's Source Query (A2S) protocol for Source and
Goldsource games. It also handles the documented game-specific response
variations below, and rejects malformed or unsupported responses with a
:class:`PayloadError` instead of returning partial data.

Game-specific behavior
----------------------

.. list-table::
   :header-rows: 1
   :widths: 22 18 60

   * - Game
     - Status
     - Notes
   * - Counter-Strike (Goldsource)
     - Supported
     - Legacy uppercase ASCII ``type`` and ``environment`` bytes in
       ``A2S_INFO`` are accepted. Source multipart responses may nest one
       redundant ``0xFFFFFFFF`` simple header; it is stripped after assembly.
   * - Counter-Strike: Source
     - Supported
     - Source multipart players and rules responses may nest one redundant
       ``0xFFFFFFFF`` simple header; it is stripped after assembly.
   * - Garry's Mod
     - Supported
     - Nested multipart simple headers are stripped from players and rules
       responses after assembly.
   * - Insurgency
     - Supported
     - A nested multipart simple header is stripped from players responses
       after assembly.
   * - Team Fortress 2
     - Supported
     - Nested multipart simple headers are stripped from players and rules
       responses after assembly.
   * - Rust
     - Supported with exceptions
     - ``A2S_PLAYER`` count ``0xFF`` is treated as an overflow sentinel for
       more than 255 players: standard records are parsed until a clean EOF and
       at least 255 complete records are required. Responses from GMC Hosting's
       DDoS-protected anycast proxy that pad the ``A2S_PLAYER`` challenge with
       15 NUL bytes are rejected as malformed.
   * - ARK: Survival Evolved
     - Strict rejection
     - A player list whose declared count exceeds the complete records raises
       :class:`IncompletePayloadError`. Standard responses are supported.
   * - Myth of Empires
     - Strict rejection
     - A bare ``0x07`` response to ``A2S_PLAYER`` or ``A2S_RULES`` raises
       :class:`IncompletePayloadError`. Query the Valve query port, not the
       game port.
   * - Arma Reforger
     - Not yet supported
     - ``A2S_PLAYER`` responses with undocumented 20-byte records and oversized
       responses with Reforger's big-endian split header raise
       :class:`MalformedPayloadError`. Clean ``A2S_INFO`` and ``A2S_RULES``
       responses work. See `little-a2s issue #1
       <https://github.com/thegamecracks/little-a2s/issues/1>`_.

Unlisted Source and Goldsource games are expected to follow the standard
protocol. Confirmed game-specific variations are added here as they are
identified.

Malformed and unsupported responses
-----------------------------------

Parsers validate complete records, truncation, and trailing bytes. On failure,
protocol and client methods raise a :class:`PayloadError` subclass and emit no
partial event; failed datagrams also leave protocol state and queued events
unchanged. See :ref:`exception-troubleshooting
<exception-troubleshooting>` for diagnosing parse errors and :doc:`protocol`
for the wire format.
