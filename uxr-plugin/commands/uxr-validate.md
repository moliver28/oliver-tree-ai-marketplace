---
description: "Stress-test one startup idea qualitatively: ranked assumption map, riskiest assumption with test artifact and numeric kill signal, pivot map, competitive teardown"
argument-hint: "<idea description, or a uxr-ideate shortlist name>"
---
Qualitative stress-test of one idea. No numeric scoring here (that is
`uxr-market-score`); this decides proceed / pivot / park on structure.
Chat output only; no files.

Grounding: no registered sources; web search + reasoning; every factual
claim carries a dated source.

Input: `$ARGUMENTS`. One idea, or a shortlist name from a prior
`uxr-ideate` run. Ambiguous or empty: ask for the idea; never guess.

Steps:

1. Restate the idea in one paragraph: who has the problem, what changes
   for them, why now. Web-search the space first: incumbents, near-misses,
   dead startups and post-mortems.
2. Render F1, the assumption map: what must be true for the idea to work.
   Rate each importance 1-5 and uncertainty 1-5, rank by product, flag the
   top 2, tag each risk class (desirability, viability, feasibility).
3. Render F2: the riskiest assumption (highest importance x uncertainty),
   its earliest testable artifact (smallest evidence-producing thing: a
   landing page, a concierge run, a manual pilot), and a kill signal: one
   numeric threshold with a deadline that kills the idea if missed.
4. Render F3, the pivot map: 2+ pivots, each a named Ries type (zoom-in,
   zoom-out, customer segment, customer need, channel, technology) with a
   named trigger signal that fires it. Zero plausible pivots: dead-end
   flag.
5. Render F4, the competitive teardown: what incumbents miss and why it is
   structural (business model, data position, workflow), not a missing
   feature.
6. Close with the verdict: proceed / pivot / park, one line of
   why.

Hard rules: (1) no numeric scoring: no 0-10 rows, no total; (2)
assumptions distinguished from evidence in every line; kill signals
pre-committed, never reinterpreted; (3) competitive claims carry dated
sources; structural-vs-feature argued, not asserted; (4) park is a
legitimate verdict; (5) chat output only, no files, no persistence tools.
