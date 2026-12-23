# Resources

Everything this study reads, collects, or cites lives here, indexed in
`INDEX.md`. Cite evidence inline as `[S:<slug>]`; the citation resolves
to a file anywhere under this folder with the provenance front matter
described per section below.

## Layout

- `INDEX.md` - one row per item; add the row in the same change that
  adds the file.
- `sessions/` - session summaries; raw transcripts and the participant
  key stay gitignored.
- `documents/` - provided docs and first-party, non-session inputs.
- `External/` - third-party items, one subfolder per type:
  `desk-research/`, `market-research/`, `analytics/`, `media/`.
- `References/` - merged reference notes reused across deliverables.

File name: `<topic-slug>-<YYYY-MM-DD>.md`. The topic slug is yours to
choose; the date is the artifact's own date, or the retrieval date when
the artifact has none.

Front matter (every field, in this order):

    ---
    slug: <topic-slug>, matches the file name exactly
    type: the subfolder under this directory the item sits in
    title: human-readable title
    canonical_url: <URL, or empty when the source is local-only>
    canonical_id: <drive file id, ticket key, or empty>
    author: <original author or team>
    artifact_date: <YYYY-MM-DD, or empty when unknown>
    retrieved_at: <YYYY-MM-DD>
    retrieved_by: <who retrieved it>
    retrieval_method: drive | tracker | chat | web | manual
    size_notes: <length or size, e.g. 12 pages or 45 min>
    related_slugs: [other-slug, ...] when items belong together
    supports-rq: [RQ1, ...], or "none" for study-agnostic background
    refutes-rq: [RQ1, ...], or omit
    verdict: supports | refutes | mixed | inconclusive
    method-tag: <the study method this item feeds, or omit>
    origin: first-party | third-party (External/analytics/ items)
    ---

The RQ fields key the evidence-to-RQ rollup: `supports-rq`, `refutes-rq`,
and `verdict` are seeded on every new item, and the study-id inherits
from the study folder, so the fields never repeat the study id.

Cite inline anywhere in the workspace as `[S:<slug>]`. Add one row per
item to `INDEX.md` in the same change, and never record participant
personal data in a Resources file.
