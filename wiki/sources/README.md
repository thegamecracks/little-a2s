# Sources

One page per source the wiki has ingested: a chat, a set of articles, a stack of
scans, a survey. The source page is the wiki's account of the source, not the
source itself. The source sits unchanged in [`raw/`](../raw/), and the source
page links to it.

Each page says what the source is and where it lives (files too big for git stay
outside the repository). It then picks out what in it matters for little-a2s,
records what thegamecracks decided or turned down, and links to the pages the
source fed.

Pages are named `YYYY-MM-DD-slug.md`, by the date the source was made, so a
folder listing is in date order and this README doesn't repeat it.

To see what an ingest changed, read its commit:
`git log --oneline -- wiki/sources/` lists them, and each message says what the
source added and which pages it touched.
