---
description: "Score one startup idea's market value 0-100: closed-form S1-S4 evidence scoring on an 8-dimension scorecard (grade ceiling x unit volume), bottom-up sizing, coverage block, pre-mortem"
argument-hint: "<idea> [evidence from earlier phases optional]"
---
Score one idea's market value on evidence, not optimism. Standalone; prior
`uxr-find-market-pop` / `uxr-validate` output may be supplied as evidence
and enters at its grade, never as a free upgrade. Chat output only; no
files.

Grounding: `references/market-scan-sources.md` for S1-S4 grade definitions
and the source floor; fresh web search; every factual claim carries a
dated, graded source.
Output opens with Q, the query log: every search string used this run,
flagged date-bounded or not. Then U, the unit log (ID, actor tag,
grade, date, source), fields that cite unit IDs, and the lint line, per
the run output contract in `references/market-scan-sources.md`.

Input: `$ARGUMENTS`. One idea, optionally with notes from earlier phases.

Steps:

1. Load the S1-S4 grades from `references/market-scan-sources.md`.
   Web-research fresh (staleness protocol applies). Code the evidence:
   unitize into citable units (one claim, one source, one grade each);
   tag each demand side or supply side; count units as independent only
   when both source and actor differ (the reference defines this);
   constant-comparison across sources before scoring; no unit cites a
   source that was not verified live this run.
2. Render F1, the scorecard. Fixed row order: Problem Severity 20%, Market
   Size 15%, Competitive Gap 15%, Differentiation 15%, Feasibility 10%,
   MVP Clarity 10%, Durability 8%, Measurability 7%. Each row's score is
   closed-form: min(ceiling, volume), minus 2 per contradiction found in
   F4. Ceiling by strongest demand-side grade present: S1 10, S2 8, S3
   6, S4 4 (S1-S2 support 7+; S3 alone caps 6; S4 alone caps 4).
   Volume by independent demand-side units on the row: 0 units 0, 1 unit
   3, 2-3 units 5, 4-6 units 7, 7-12 units 8, 13+ units 10. A row with
   no coded demand-side units scores 0. Print per row: the units cited
   (by ID), the ceiling and cap applied, one-line rationale.
3. Render F2, market sizing: bottom-up first (population x price x
   frequency, graded source per input), then a top-down sanity check
   (Waveup 2026). Confidence is the grade of the weakest input you
   actually multiplied; an S3 population figure caps the sizing; no
   high / medium / low labels.
4. Render F3, the coverage block (RICE's reach term, applied here):
   coverage = the sum of the row weights whose rows hold at least one
   demand-side S1 or S2 unit. Report it with: strongest grade used,
   grade distribution, top assumptions needing primary validation,
   single next evidence-gathering action.
5. Render F4, the pre-mortem, prospective hindsight: it is 18 months from
   now and the idea failed; exactly 3 lines (most likely failure mode,
   hidden dependency, competitive response) (Klein, HBR 2007).
   Each contradiction subtracts 2 from the affected row's score; state
   which rows moved.
6. Render F5, the verdict: total 0-100, band (70-100 strong, 50-69
   promising, 30-49 pivot/park, 0-29 archive), next 3 concrete actions.
   Archive is legitimate. Non-compensatory gate: Problem Severity at 4
   or below caps the band at pivot/park whatever the total.

Required in every output: (1) arithmetic slot: the weighted sum printed
line by line next to the total, each row weight x score; (2) cap slot:
any capped row reports the capped value and names the cap; (3) evidence
slot: "could be big" scores low, n graded units score high; no trend
without a dated, graded source; assumptions labeled; (4) pre-mortem
slot: contradictions move scores, stated by row; (5) chat-only slot:
no files, no persistence tools.
