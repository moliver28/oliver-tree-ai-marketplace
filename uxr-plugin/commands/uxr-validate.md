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
flagged date-bounded or not. Then U, the unit log (ID, actor tag,
grade, date, source), fields that cite unit IDs, and the lint line, per
the run output contract in `references/market-scan-sources.md`.

Input: `$ARGUMENTS`. One idea, or a shortlist name from a prior
`uxr-find-market-pop` run. Ambiguous or empty: ask for the idea; never
guess.

Steps:

1. Restate the idea in one paragraph. The problem space is the market:
   who has the problem, how many, how acutely. The solution space is the
   competitor set: what they use today, commercial or improvised. Then
   web-search that market/competitor space: incumbents, near-misses, dead
   startups and post-mortems.
2. Derive F1, the assumption map, mechanically, not by brainstorm:
   work backwards from the end state (the reverse income statement,
   McGrath and MacMillan 1995; Roger Martin's "what would have to be
   true"). Rate each assumption: importance = how many of
   `uxr-market-score`'s eight scorecard rows fall to 0 if it is false
   (0-8); uncertainty = the best evidence grade present (none 5, S4 4,
   S3 3, S2 2, S1 1). Rank by importance x uncertainty, flag the top 2,
   tag each with its risk class: desirability, viability, feasibility,
   usability, ethics (Torres's five assumption types; Bland 2019 for
   the map).
3. Render F2: the riskiest assumption (highest importance x uncertainty),
   its earliest testable artifact (smallest evidence-producing thing: a
   landing page, a concierge run, a manual pilot), and a kill signal in
   the XYZ grammar: "kill unless at least X% of Y do Z by D", the
   numeric threshold with its deadline, pre-committed (INITE 2026;
   Savoia's XYZ; Bland and Osterwalder's test card: "We believe that...
   We are right if..."). Name the grade the test can earn.
4. Render F3, the pivot map: 2+ pivots, each a named Ries type (zoom-in,
   zoom-out, customer segment, customer need, channel, technology) with a
   named trigger signal that fires it. Zero plausible pivots: dead-end
   flag.
5. Render F4, the competitor map, three layers, graded sources:
   commercial incumbents (what they miss and why), OSS tools (repo
   activity, issue-tracker pain clusters, license limits, stalled
   maintenance), and the workaround ecosystem (scripts, spreadsheets,
   hired help). Add the habit layer (Moesta's four forces: the push of
   the situation, the pull of the new way, the anxiety of the new way,
   the habit of the present): state which force keeps users on each
   incumbent. Argue why the gap is structural (business model, data
   position, workflow lock-in), not a missing feature an incumbent or OSS
   maintainer could close in a quarter.
6. Close with the verdict, decided by predicates on observable outputs,
   not feel:
   proceed: the riskiest assumption's kill signal has been run and not
   triggered, or is not yet due, and at least one demand-side S1-S2
   unit supports desirability;
   pivot: the kill signal triggered, but a mapped pivot (step 4)
   replaces the failed assumption with one holding S1-S2 support;
   park: the kill signal triggered and no mapped pivot addresses the
   failure, or the run produced no demand-side S1-S2 unit at all.
   One line of why; park is a legitimate verdict.

Required in every output: (1) structure slot: no numeric scoring, no
0-10 rows, no total; assumptions distinguished from evidence in every
line; kill signals pre-committed, never reinterpreted; (2) competitive
slot: dated, graded sources; structural-vs-feature argued, not
asserted; (3) proto-persona slot: every candidate gets the standard
line: proto-persona (hypothetical): <who> / <situation> / <pain> /
<workaround today>; (4) chat-only slot: no files, no persistence tools.
