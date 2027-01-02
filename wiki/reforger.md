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
total is encoded are unverified because only two-part responses have been
captured.

The original capture in issue #1 has the same big-endian prefix.
[gruppe-adler/arsa-backend](https://github.com/gruppe-adler/arsa-backend/blob/main/src/server_query.rs)
strips a 12-byte split envelope and a leading `ffffffff`, though its live test
only covered an empty server.

## 20-byte player records

Valve documents 16-byte Source player records: an index byte, cstring name,
4-byte score, and 4-byte duration
([Valve, Server queries](raw/2026-10-14-valve-server-queries.md#a2s_player)).
Reforger records use 20 bytes: the same prefix plus 12 bytes after the name.

In captures, every name is `"player"` and the 12 bytes after the name are eleven
`00` bytes followed by `01`. That leaves an undocumented four-byte suffix after
the standard score and duration fields. A simple `A2S_PLAYER` response from
`82.40.22.225:17772` reported 17 players in `A2S_INFO` and returned
`ff ff ff ff 44 11` plus 17 records (346 bytes total, `6 + 17 * 20`).

## A2S_RULES

A clean `A2S_RULES` request returns the standard simple response
`ff ff ff ff 45 00 00` (zero rules). The previously captured `0x72` body is not
a rules selector: it is the queued second part of a split `A2S_PLAYER` response
read after part 0 was rejected. `0x72` is the final `r` of `"player\0"` split
across the part boundary.

## Open

- The meaning of the extra four bytes per player record is unknown. Only the
  20-byte stride and observed suffix bytes (`11` zero bytes plus `01` after the
  name) are known; no protocol document names the field.
- The meaning of the first 32-bit word in the split header and how multipart
  totals are encoded are unknown. Only two-part responses have been captured; a
  three-part capture from a full server would settle the layout.
