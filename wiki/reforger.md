# Arma Reforger A2S deviations

Arma Reforger deviates from Valve's little-endian Source A2S format in two
observed ways: oversized `A2S_PLAYER` responses use a big-endian split-style
envelope, and player records are 20 bytes instead of Valve's 16. little-a2s
currently rejects both. The upstream issue is
[little-a2s #1](https://github.com/thegamecracks/little-a2s/issues/1).

## Big-endian split envelope

Oversized responses begin with `ff ff ff fe` (big-endian `-2`) instead of the
standard little-endian split header. Read as little-endian, those bytes are
`-16777217` and fail header parsing.

A 2026-12-29 live capture of `A2S_PLAYER` from `95.135.0.100:17777` returned two
datagrams:

- Part 0: `ff ff ff fe 00 00 00 64 00 00 00 00 ff ff ff ff` followed by 1248
  payload bytes starting `44 7b ...`.
- Part 1: `ff ff ff fe 00 00 00 66 00 00 00 01 ff ff ff ff` followed by 1214
  payload bytes starting `72 00 ...`.

Each part has a 12-byte big-endian split prefix followed by its own nested
`ff ff ff ff` simple header. Stripping both from each part and concatenating the
payloads yields the standard `A2S_PLAYER` payload: `44 7b` and 123 20-byte
records (2462 bytes total).

The second 32-bit word after the header is the part index (`0`, then `1`). The
first word changed from `0x64` to `0x66`; its meaning and how the multipart
total is encoded are unverified.

A local BattleMetrics survey artifact
(`utils/artifacts/battlemetrics_queries.pkl.gz`, ignored by git) has nine
malformed split Reforger servers. Across all nine, part 0 is
`ff ff ff fe 00 00 00 64 00 00 00 00 ff ff ff ff` followed by 1248 payload bytes
(a 1264-byte datagram), and every captured part 1 begins
`ff ff ff fe 00 00 00 66 00 00 00 01 ff ff ff ff`. The first word is therefore
constant per part across servers, not a random per-request ID. A 124-player
response fits in two parts (`2 + 124 * 20 = 2482` payload bytes); captures with
126-128 players need 2522-2562 bytes, so they require at least one part beyond
the two captured datagrams, but no such part was captured.

The original capture in issue #1 has the same big-endian prefix.
[gruppe-adler/arsa-backend](https://github.com/gruppe-adler/arsa-backend/blob/main/src/server_query.rs)
strips a 12-byte split envelope and a leading `ffffffff`, though its live test
only covered an empty server.

## 20-byte player records

Valve documents 16-byte Source player records: an index byte, cstring name,
4-byte score, and 4-byte duration
([Valve, Server queries](raw/2026-10-14-valve-server-queries.md#a2s_player)).
Reforger records use 20 bytes: the same fields plus an undocumented four-byte
suffix after duration.

In captures, indices run consecutively from 0, every name is `"player"`, score
is `0`, duration is `0.0`, and the suffix is `00 00 00 01`. The 12 bytes after
the name are therefore eleven `00` bytes followed by `01`.

The layout occurs in both split and simple `A2S_PLAYER` responses. A simple
response from `82.40.22.225:17772` reported 17 players in `A2S_INFO` and
returned `ff ff ff ff 44 11` plus 17 records (346 bytes total, `6 + 17 * 20`).
The survey artifact also has a simple 186-byte response from server `32661676`:
`ff ff ff ff 44 09` plus 9 records.

## A2S_RULES

A clean `A2S_RULES` request returns the standard simple response
`ff ff ff ff 45 00 00` (zero rules). The previously captured `0x72` body is not
a rules selector: it is the queued second part of a split `A2S_PLAYER` response
read after part 0 was rejected. `0x72` is the final `r` of `"player\0"` split
across the part boundary. In the nine-server survey, every malformed `rules`
entry was such a queued part 1 (header ending `00 00 00 66 00 00 00 01`, payload
starting `72 00`); no actual `A2S_RULES` response showed the 20-byte player
layout.

## Decision

Reforger support is deferred to a future handoff as a best-effort implementation
in a custom `A2SClientProtocol` subclass, not implemented in the issue #1
session. This supersedes the earlier idea of auto-detecting the big-endian
header inside the default Source protocol.

## Open

- **Split header fields:** The meaning of the first 32-bit word in the split
  header and how multipart totals are encoded are unknown. Only parts 0 and 1
  have been captured; a response that needs a third part would show its first
  word and how completion is signalled. How out-of-order or duplicate parts are
  handled is also unknown.
- **Player record suffix:** What do the four extra bytes per Reforger player
  record (`00 00 00 01`) mean, and can they vary?
- **Placeholder player data:** Why is every name `"player"` with score 0 and
  duration 0.0? Whether these are placeholders or redaction, and whether real
  values ever appear, is unknown.
- **Scope of split envelope:** Whether the big-endian split envelope is limited
  to `A2S_PLAYER` or can also carry large `A2S_INFO` or `A2S_RULES` responses is
  unknown.
- **Nested header and chunk size:** Whether the nested `ff ff ff ff` is always
  present on every part, and whether the 1248-byte payload chunk size is fixed,
  are unverified.
