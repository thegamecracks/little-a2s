Game compatibility
==================

.. currentmodule:: little_a2s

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
   * - 7 Days to Die
     - Supported
     - Tested on 95 servers.
   * - 83
     - Supported
     - Tested on 7 servers.
   * - ARK: Survival Ascended
     - Supported
     - Tested on 100 servers.
   * - ARK: Survival Evolved
     - Supported
     - Tested on 88 servers.
   * - ArmA 2
     - Supported
     - Tested on 99 servers.
   * - ArmA 3
     - Supported
     - Tested on 92 servers.
   * - Arma Reforger
     - Not yet supported
     - ``A2S_PLAYER`` responses with undocumented 20-byte records and oversized responses with Reforger's big-endian split header raise :class:`MalformedPayloadError`. Clean ``A2S_INFO`` and ``A2S_RULES`` responses work. Tested on 94 servers. See `little-a2s issue #1 <https://github.com/thegamecracks/little-a2s/issues/1>`_.
   * - Atlas
     - Supported
     - Tested on 100 servers.
   * - Battalion 1944
     - Supported
     - Tested on 75 servers.
   * - Beyond the Wire
     - Supported
     - Tested on 1 server.
   * - Conan Exiles
     - Supported
     - Tested on 98 servers.
   * - Counter-Strike (Goldsource)
     - Supported
     - Legacy uppercase ASCII ``type`` and ``environment`` bytes in ``A2S_INFO`` are accepted. Source multipart responses may nest one redundant ``0xFFFFFFFF`` simple header; it is stripped after assembly. Tested on 82 servers.
   * - Counter-Strike: Source
     - Supported
     - Source multipart players and rules responses may nest one redundant ``0xFFFFFFFF`` simple header; it is stripped after assembly. Tested on 98 servers.
   * - Dark and Light
     - Supported
     - Tested on 95 servers.
   * - DayZ
     - Supported
     - Tested on 93 servers.
   * - Enshrouded
     - Supported
     - Tested on 97 servers.
   * - Garry's Mod
     - Supported
     - Nested multipart simple headers are stripped from players and rules responses after assembly. Tested on 94 servers.
   * - Hell Let Loose
     - Supported
     - Tested on 92 servers.
   * - Insurgency
     - Supported
     - A nested multipart simple header is stripped from players responses after assembly. Tested on 39 servers.
   * - Insurgency: Sandstorm
     - Supported
     - Tested on 97 servers.
   * - MORDHAU
     - Supported
     - Tested on 77 servers.
   * - Myth of Empires
     - Supported
     - Tested on 78 servers.
   * - Palworld
     - Supported
     - Tested on 88 servers.
   * - PixARK
     - Supported
     - Tested on 88 servers.
   * - Project Zomboid
     - Supported
     - Tested on 98 servers.
   * - Rend
     - Supported
     - Tested on 7 servers.
   * - Renown
     - Supported
     - Tested on 5 servers.
   * - Rising Storm 2: Vietnam
     - Supported
     - Tested on 37 servers.
   * - Rust
     - Supported with exceptions
     - ``A2S_PLAYER`` count ``0xFF`` is treated as an overflow sentinel for more than 255 players: standard records are parsed until a clean EOF and at least 255 complete records are required. Responses from GMC Hosting's DDoS-protected anycast proxy that pad the ``A2S_PLAYER`` challenge with 15 NUL bytes are rejected as malformed. Tested on 92 servers.
   * - SCUM
     - Supported
     - Tested on 90 servers.
   * - Soulmask
     - Supported
     - Tested on 92 servers.
   * - Squad
     - Supported
     - Tested on 92 servers.
   * - Squad 44
     - Supported
     - Tested on 14 servers.
   * - Team Fortress 2
     - Supported
     - Nested multipart simple headers are stripped from players and rules responses after assembly. Tested on 99 servers.
   * - Unturned
     - Supported
     - Tested on 86 servers.
   * - V Rising
     - Supported
     - Tested on 99 servers.
   * - Valheim
     - Supported
     - Tested on 96 servers.

Unlisted Source and Goldsource games are expected to follow the standard
protocol. If a query returns unexpected data or times out, check whether the
game uses a separate query port rather than the game connection port. Confirmed
game-specific variations are added here as they are identified.

Malformed and unsupported responses
-----------------------------------

Parsers validate complete records, truncation, and trailing bytes. On failure,
protocol and client methods raise a :class:`PayloadError` subclass and emit no
partial event; failed datagrams also leave protocol state and queued events
unchanged. See :ref:`exception-troubleshooting
<exception-troubleshooting>` for diagnosing parse errors and :doc:`protocol`
for the wire format.
