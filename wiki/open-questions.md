# Open questions

Everything unanswered across the project, and every contradiction, by area, with
the pages it touches. Strike an item off by deleting it in the commit that
answers it.

## Contradictions

- **Shared nested multipart header subclass:** agents initially proposed
  different subclass names and one page calls the extra `0xFFFFFFFF` header a
  duplicate simple header while Valve's wording is a nested single-message
  header. The taxonomy uses `multipart-nested-simple-header` consistently. Any
  direct check of Valve's page should confirm the wording. →
  [Malformed-response taxonomy](malformed-taxonomy.md#current-cluster-inventory)

## Games

- **MoE `0x07` source:** what produces the single `0x07` byte, and would a
  configured query port return standard A2S? → [Myth of Empires](games/moe.md)
- **ARK missing player:** was the count/existing-record mismatch a transient
  disconnect or an omitted Epic/crossplay player? → [ARK](games/ark.md)
- **Reforger extra player field:** what do the four extra bytes per player
  record mean, and what is the `0x72` rules body? →
  [Arma Reforger](games/reforger.md)
- **Rust padded challenge:** which shared proxy emitted the identical padded
  challenge frame? → [Rust](games/rust.md)

## Data

- **Valve wiki access:** direct fetches of the Valve Server queries page were
  blocked by anti-bot checks; the pages use quoted search-index text plus
  open-source client evidence. A browser or archived check could confirm the
  nested-header wording. → [Malformed-response taxonomy](malformed-taxonomy.md)
