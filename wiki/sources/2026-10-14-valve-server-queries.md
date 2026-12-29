# Source: Server queries - Valve Developer Community (2026-10-14)

Valve Developer Community's reference page for the A2S server query protocol:
packet headers, multipart framing and compression, requests, challenge handling,
and the Source and obsolete GoldSource response layouts. Thegamecracks saved it
to replace bot-blocked direct fetches and give the malformed-response diagnoses
a primary protocol reference.

- **Raw:**
  [raw/2026-10-14-valve-server-queries.md](../raw/2026-10-14-valve-server-queries.md)
  (saved from <https://developer.valvesoftware.com/wiki/Server_queries>, oldid
  523892, last edited 14 October 2026).
- **Whose:** Valve Developer Community contributors; the page is an external
  reference, not the owner's own notes. Citations use
  `([Valve, Server queries](../raw/2026-10-14-valve-server-queries.md))`, with a
  heading anchor where useful.

## What came out of it

- **Valve explicitly documents nested simple headers in split payloads.** Under
  Protocol: "Some titles when using the split packet method have been observed
  erroneously nesting the single message header inside the split payload." This
  gives the `multipart-nested-simple-header` clusters a vendor statement rather
  than only client-implementation evidence.
  [Malformed-response taxonomy](../malformed-taxonomy.md#fixer-starting-points),
  [Counter-Strike](../games/cs.md#csrules001-77-cases),
  [Counter-Strike: Source](../games/css.md#cssrules001-12-cases),
  [Garry's Mod](../games/gmod.md#gmodrules001-85-cases),
  [Insurgency](../games/insurgency.md#insurgencyplayers001-1-case),
  [Team Fortress 2](../games/tf2.md#tf2rules001-93-cases)
- **Valve documents uppercase enums for obsolete GoldSource INFO.** The
  GoldSource response table gives server type `'D'`/`'L'`/`'P'` and environment
  `'L'`/`'W'`, confirming that the `cs/info/001` bytes are a documented legacy
  layout rather than an undocumented variant.
  [Counter-Strike](../games/cs.md#csinfo001-9-cases)
- **Any A2S query may return a challenge.** Since December 2020, a server may
  reply with `S2C_CHALLENGE` (`0x41`) when the challenge is omitted, wrong, or
  expired, not only for `A2S_INFO`; the page also documents the four-byte
  challenge appended to `A2S_INFO` requests and the deprecated
  `A2S_SERVERQUERY_GETCHALLENGE`.
- **Protocol framing details now have a primary citation.** Source split packets
  carry a `Size` short on Orange Box and above (default 1248, absent for AppIDs
  215, 17550, 17700, and 240 at protocol 7), and compressed responses carry
  uncompressed size and CRC32 before bzip2 payloads; GoldSource split headers
  pack current/total into one byte. The page also notes Rust sending packets up
  to 64 KB instead of the documented 1400-byte limit, and documents the standard
  16-byte Source player record.

## What thegamecracks decided

Nothing yet.
