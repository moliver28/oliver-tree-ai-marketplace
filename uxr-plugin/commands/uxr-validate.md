---
description: "Stress-test one startup idea qualitatively: ranked assumption map, riskiest assumption with test artifact and numeric kill signal, pivot map, competitor map incl. OSS"
argument-hint: "<idea description, or a uxr-find-market-pop shortlist name>"
---
Qualitative stress-test of one idea. No numeric scoring here (that is
`uxr-market-score`); this decides proceed / pivot / park on structure.
Chat output only; no files.

Grounding: `references/market-scan-sources.md` for S1-S4 grade definitions
and the source floor; web search + reasoning; every factual claim carries
a dated, graded source.
Output opens with Q, the query log: every search string used this run,
flagged date-bounded or not.

Input: `$ARGUMENTS`. One idea, or a shortlist name from a prior
`uxr-find-market-pop` run. Ambiguous or empty: ask for the idea; never
guess.

Steps:

1. Restate the idea in one paragraph. The problem space is the market:
   who has the problem, how many, how acutely. The solution space is the
   competitor set: what they use today, commercial or improvised. Then
   web-search that market/competitor space: incumbents, near-misses, dead
   startups and post-mortems.
2. Render F1, the assumption map: what must be true for the idea to work.
   Rate each importance 1-5 and uncertainty 1-5, rank by product, flag the
   top 2, tag each risk class (desirability, viability, feasibility)
   (Bland 2019).
3. Render F2: the riskiest assumption (highest importance x uncertainty),
   its earliest testable artifact (smallest evidence-producing thing: a
   landing page, a concierge run, a manual pilot), and a kill signal: one
   numeric threshold with a deadline that kills the idea if missed,
   pre-committed (INITE 2026).
4. Render F3, the pivot map: 2+ pivots, each a named Ries type (zoom-in,
   zoom-out, customer segment, customer need, channel, technology) with a
   named trigger signal that fires it. Zero plausible pivots: dead-end
   flag.
5. Render F4, the competitor map, three layers, graded sources:
   commercial incumbents (what they miss and why), OSS tools (repo
   activity, issue-tracker pain clusters, license limits, stalled
   maintenance), and the workaround ecosystem (scripts, spreadsheets,
   hired help). Argue why the gap is structural (business model, data
   position, workflow lock-in), not a missing feature an incumbent or OSS
   maintainer could close in a quarter.
6. Close with the verdict: proceed / pivot / park, one line of why; park
   is a legitimate verdict.

Hard rules: (1) no numeric scoring: no 0-10 rows, no total; (2)
assumptions distinguished from evidence in every line; kill signals
pre-committed, never reinterpreted; (3) competitive claims carry dated,
graded sources; structural-vs-feature argued, not asserted; (4) every
candidate gets one standardized line: proto-persona (hypothetical):
<who> / <situation> / <pain> / <workaround today>; (5) chat output only,
no files, no persistence tools.
