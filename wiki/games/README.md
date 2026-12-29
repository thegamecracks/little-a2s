# Games

One page per BattleMetrics game with malformed A2S responses. Each page covers
that game's clusters, taxonomy assignments, evidence, and fixer guidance.

- [ARK: Survival Evolved](ark.md): one truncated player-list case, classified
  `malformed` and strictly rejected; a later re-query was consistent.
- [Counter-Strike](cs.md): uppercase GoldSource INFO enums and nested multipart
  simple headers, both `little-a2s-gap`.
- [Counter-Strike: Source](css.md): nested multipart simple headers in players
  and rules, `little-a2s-gap`.
- [Garry's Mod](gmod.md): nested multipart simple headers in players and rules,
  `little-a2s-gap`.
- [Insurgency](insurgency.md): nested multipart simple header in players,
  `little-a2s-gap`.
- [Myth of Empires](moe.md): bare `0x07` responses to players and rules,
  `malformed` and strictly rejected; likely game-port vs query-port mismatch.
- [Arma Reforger](reforger.md): 20-byte player records and big-endian split
  framing strictly rejected, with rules captures resolved as misattributed
  continuation, all `game-specific`.
- [Rust](rust.md): over-255 player lists fixed; GMC proxy padded challenges
  resolved as strict rejection.
- [Team Fortress 2](tf2.md): nested multipart simple headers in players and
  rules, `little-a2s-gap`.
