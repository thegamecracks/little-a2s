# little-a2s wiki

little-a2s's wiki: malformed-response diagnosis, game compatibility research,
and the sources behind it. Thegamecracks reads it on GitHub.

## Two kinds of pages

- **As-built and plan:** none yet. Add pages here when the wiki starts tracking
  live code or a roadmap.
- **Everything else** holds exploration, ideas, and references. When a page
  touches something already built, summarize what exists under
  **In little-a2s today** and link to the code or docs instead of repeating
  implementation detail.

## Keeping ideas distinct from decisions

- Keep what thegamecracks has decided apart from un-adopted proposals, agent
  brainstorms, and external references, with separate sections or plain
  attribution such as "Proposed" or "In <reference>".
- Cite a source once in the section lead-in when every bullet shares it; cite
  per bullet only when mixing sources.
- When thegamecracks pushes back on an idea, record the pushback beside the
  idea, and keep both.
- Names invented in brainstorms are placeholders until thegamecracks adopts
  them; say so where they first appear and in
  [open questions](open-questions.md).

## Structure and style

- Read [README.md](README.md) first to orient.
- Each area's `README.md` owns the one-line summary of every page in it. Pages
  open however their subject needs, without repeating that line.
- `sources/` holds one summary page per ingested source; `sources/README.md`
  describes the folder rather than listing files.
- `raw/` holds immutable source material. The only edit after saving is
  rewriting image links to local copies in `raw/assets/`. Files too large for
  git stay external, with a stub `.md` in `raw/`.
- One subject per page, organized however the subject wants. Common sections:
  **In little-a2s today**, **Tensions**, and **Open** (unanswered questions);
  Tensions and Open are mirrored in [open questions](open-questions.md).
- Plain, concrete prose. Write for thegamecracks, who knows the project.
- The wiki is temporary and will be dropped once all malformed-response clusters
  are resolved. Keep root-cause explanations in code and test docstrings
  self-contained, including the observed wire pattern and protocol rationale, so
  future maintainers do not need these pages.
- Use standard GitHub-flavored Markdown. Link with relative Markdown links,
  `[page](page.md)`, so links work on GitHub and in any editor. When you move or
  rename a page, fix every inbound link in the same change.
- The git log is the wiki's change log: commit each ingest, filed answer, or
  maintenance pass as one `wiki: …` commit whose body says what changed and why.
  Commit mode: agents commit directly.

## Operations

Load the `llm-wiki` skill to ingest a source, file an answer back, or lint,
merge, or compact pages.
