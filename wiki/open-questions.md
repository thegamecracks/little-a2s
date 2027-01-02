# Open questions

Everything unanswered across the project, and every contradiction, by area, with
the pages it touches. Strike an item off by deleting it in the commit that
answers it.

## Contradictions

None.

## Arma Reforger

- **Split header fields:** what are the first 32-bit word, total encoding,
  completion signal, and out-of-order/duplicate-part handling in Reforger's
  big-endian split header? → [Arma Reforger A2S deviations](reforger.md#open)
- **Player record suffix:** what do the four extra bytes per Reforger player
  record (`00 00 00 01`) mean, and can they vary? →
  [Arma Reforger A2S deviations](reforger.md#open)
- **Placeholder player data:** are names, scores, and durations always
  `"player"`, `0`, and `0.0`, or are these placeholders/redaction? →
  [Arma Reforger A2S deviations](reforger.md#open)
- **Scope of split envelope:** can large `A2S_INFO` or `A2S_RULES` responses use
  the big-endian split envelope, or only `A2S_PLAYER`? →
  [Arma Reforger A2S deviations](reforger.md#open)
- **Nested header and chunk size:** is the nested `ff ff ff ff` always present
  on every part, and is the 1248-byte payload chunk size fixed? →
  [Arma Reforger A2S deviations](reforger.md#open)
