# Counter-Strike (cs) malformed responses

## Summary

Both assigned clusters come from GoldSource (Counter-Strike 1.6 / HLDS era)
servers and expose the `goldsource` dialect. All 86 malformed cases are
classified as `little-a2s-gap`: the wire formats are coherent and reproducible,
and are documented or handled by existing A2S implementations, but little-a2s
rejects them.

- `cs/info/001` (9 cases): GoldSource legacy INFO uses uppercase `D`/`L`
  server-type and environment bytes; little-a2s only accepts lowercase.
- `cs/rules/001` (77 cases): GoldSource multipart rules responses nest a second
  `FF FF FF FF` simple-response header inside the first multipart payload; after
  assembly little-a2s sees `0xFF` instead of the `0x45` rules selector.

Confidence is `high` for both clusters because the bytes are direct and
consistent across all cases, and open-source protocol implementations document
or work around the same patterns. The 9 servers in `cs/info/001` are a subset of
the 77 servers in `cs/rules/001`.

## Clusters

### cs/info/001 (9 cases)

- Representative: server id `31299915`, name `NEW SERVER IP 5.231.120.14:27015`.
  Commands:
  `uv run python -m utils.battlemetrics_a2s export-fixture cs/info/001` and
  `uv run python -m utils.battlemetrics_a2s show 31299915 --game cs --request info`.
- Observed failure: `MalformedPayloadError` from an invalid ServerType value
  `68` (`0x44`); expected DEDICATED, LISTEN, or RELAY. The wire is a simple
  response `FF FF FF FF 6D` (Goldsource INFO), five cstrings (`address`, `name`,
  `map`, `folder`, `game`), then the fixed tail `1E 20 2F 44 4C 00 00 00 01`: 30
  players, 32 max players, protocol 47, server type `0x44` (`D`), environment
  `0x4C` (`L`), public visibility, non-mod, insecure VAC, 1 bot. All 9 cases
  have the identical tail.
- Taxonomy: `little-a2s-gap` / subclass: `goldsource-uppercase-info-enums` /
  confidence: `high`
- Evidence: the bytes are a complete, coherent GoldSource legacy INFO payload.
  little-a2s parses it with `ClientEventGoldsourceInfo.from_reader`, which calls
  `_read_enum` against `ServerType` (`d`, `l`, `p`) and `Environment` (`l`, `w`,
  `m`, `o`); both definitions only contain lowercase ASCII bytes, so parsing
  fails at `D` before it even reaches the uppercase `L` environment. External
  implementations confirm the uppercase GoldSource variant: rust-gamedig's
  GoldSrc INFO parser explicitly maps `68 => Server::Dedicated, // 'D'`,
  `76 => Server::NonDedicated, // 'L'`, `80 => Server::TV, // 'P'` and
  environment `76 => Environment::Linux, // 'L'`,
  `87 => Environment::Windows, // 'W'` in
  <https://github.com/gamedig/rust-gamedig/blob/main/crates/lib/src/protocols/valve/protocol.rs>
  (see `get_goldsrc_server_info`); its shared GoldSrc enum helper lowercases
  bytes with `value.to_ascii_lowercase()` in
  <https://github.com/gamedig/rust-gamedig/blob/main/crates/lib/src/protocols/valve/types.rs>
  (see `Server::from_gldsrc` and `Environment::from_gldsrc`). python-a2s also
  reads these GoldSource fields as raw characters without lowercasing in
  <https://github.com/Yepoleb/python-a2s/blob/master/a2s/info.py>
  (`parse_goldsrc`: `server_type = reader.read_char()`,
  `platform = reader.read_char()`), so it accepts uppercase `D`/`L`.
- Fixer guidance: accept case-insensitive GoldSource INFO server-type and
  environment bytes, normalizing uppercase `D`/`L`/`P` and `L`/`W` (and any
  uppercase equivalents of supported `M`/`O`) to the existing `ServerType` and
  `Environment` members. Keep strict rejection for other unknown values. Add
  parser-seam tests and fixtures for uppercase type/environment combinations,
  including the cluster representative; verify no trailing bytes are accepted.
- Member cases: 9 servers on 4 IPs (six labelled `NEW SERVER IP ...`), namely
  server IDs `31299915`, `31299917`, `31299918`, `31942044`, `32614942`,
  `34419330`, `34780993`, `35253952`, `38770494`. All 9 also appear in
  `cs/rules/001`; there are no case-specific outliers.

### cs/rules/001 (77 cases)

- Representative: server id `12689292`, name
  `> SECTOR > DEATHMATCH International`. Commands:
  `uv run python -m utils.battlemetrics_a2s export-fixture cs/rules/001` and
  `uv run python -m utils.battlemetrics_a2s show 12689292 --game cs --request rules`.
- Observed failure:
  `UnknownPayloadHeaderError: Server sent unknown payload header type 255 (0xFF)`.
  The response is GoldSource multipart: datagrams start
  `FE FF FF FF <id:uint32> <packed current/total byte>`. The first part's
  payload starts with a nested simple header and rules selector,
  `FF FF FF FF 45 <rule-count:uint16> ...`; continuation parts contain only raw
  rule-string bytes. After little-a2s concatenates the parts, the assembled
  payload starts with `FF FF FF FF`, so selector dispatch reads the first
  payload byte as `0xFF` instead of `0x45`. All 77 cases show the same part-0
  prefix and selector (`ffffffff` + `45`).
- Taxonomy: `little-a2s-gap` / subclass: `multipart-nested-simple-header` /
  confidence: `high`
- Evidence: Valve's A2S documentation explicitly calls out this behavior: "Some
  titles when using the split packet method have been observed erroneously
  nesting the single message header inside the split payload."
  (<https://developer.valvesoftware.com/wiki/Server_queries>). python-a2s has a
  matching workaround in its packet reassembly:
  `# Sometimes there's an additional header present` followed by
  `if reassembled.startswith(b"\xFF\xFF\xFF\xFF"): reassembled = reassembled[4:]`
  (<https://github.com/Yepoleb/python-a2s/blob/master/a2s/a2s_sync.py>). In
  little-a2s, `A2SClientProtocol.receive_datagram` hands the assembled bytes
  directly to `_parse_event`, whose dispatch expects the selector at byte 0 and
  therefore raises `UnknownPayloadHeaderError(0xFF)`.
- Fixer guidance: after assembling a multipart response, strip one leading
  `FF FF FF FF` simple-response header if present, then dispatch on the
  following selector. Restrict this normalization to multipart payloads so
  simple datagrams are unaffected, and keep strict rejection of other prefixes,
  truncation, and trailing data. Add protocol-seam fixtures for the 2-part and
  3-part forms, and a transcript with a challenge prelude; extracting the
  representative from the local artifact is sufficient.
- Member cases: 77 servers, all Counter-Strike GoldSource servers in the local
  corpus (`show --list --game cs` / sidecar list all IDs). 49 use 2 multipart
  parts and 28 use 3; 3 cases include a simple `S2C_CHALLENGE` prelude before
  the multipart response, and 74 have no prelude. The 9 `cs/info/001` servers
  are included here; there are no other outliers.

## Dispositions

```json
{"clusters": {"cs/info/001": {"taxonomy": "little-a2s-gap", "subclass": "goldsource-uppercase-info-enums", "confidence": "high", "notes": "GoldSource legacy A2S_INFO sends uppercase server type/environment bytes (observed D=0x44, L=0x4C); little-a2s accepts only lowercase enum values. Normalize case for GoldSource INFO type/environment while keeping other unknown values strict."}, "cs/rules/001": {"taxonomy": "little-a2s-gap", "subclass": "multipart-nested-simple-header", "confidence": "high", "notes": "GoldSource multipart A2S_RULES nests a leading FFFFFFFF simple header inside the first part before selector 0x45. Strip one leading FFFFFFFF from assembled multipart payloads before selector dispatch; documented by Valve and worked around by python-a2s."}}}
```

## Open questions

- The Valve wiki page could not be fetched directly because of its Anubis
  anti-bot challenge; the uppercase GoldSource enum claim is backed by
  rust-gamedig and python-a2s source instead. A browser check of the Valve wiki
  obsolete GoldSource table could add official confirmation, but the existing
  evidence is already direct and consistent.
- Only GoldSource multipart `A2S_RULES` responses are in this corpus. Whether
  other GoldSource multipart response types can also carry the nested header is
  not observed here; a general multipart-prefix fix would cover them if seen.
