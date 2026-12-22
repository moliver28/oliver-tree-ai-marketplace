---
description: "Score one startup idea's market value 0-100: code-anchored evidence grading S1-S4 on an 8-dimension scorecard with caps, bottom-up sizing, validation confidence, pre-mortem"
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
flagged date-bounded or not.

Input: `$ARGUMENTS`. One idea, optionally with notes from earlier phases.

Steps:

1. Load the S1-S4 grades from `references/market-scan-sources.md`.
   Web-research fresh (staleness protocol applies). Code the evidence:
   unitize into citable units (one claim, one source, one grade each);
   constant-comparison across sources before scoring; no unit cites a
   source that was not verified live this run.
2. Render F1, the scorecard. Fixed row order: Problem Severity 20%, Market
   Size 15%, Competitive Gap 15%, Differentiation 15%, Feasibility 10%,
   MVP Clarity 10%, Durability 8%, Measurability 7%. Per row: score 0-10,
   evidence units (n) with their grades, one-line rationale, cap applied.
   Caps by strongest grade: S1-S2 support 7+; S3 alone caps 6; S4 alone
   caps 4. A score is a code-anchored scale, not an impression: the coded
   units and their grade distribution set the value and its ceiling; a
   dimension with no coded units scores 0.
3. Render F2, market sizing: bottom-up first (population x price x
   frequency, graded source per input), then a top-down sanity check;
   confidence high / medium / low (Waveup 2026).
4. Render F3, validation-confidence block: evidence basis, strongest grade
   used, grade distribution, top assumptions needing primary validation,
   single next evidence-gathering action.
5. Render F4, the pre-mortem, prospective hindsight: it is 18 months from
   now and the idea failed; exactly 3 lines (most likely failure mode,
   hidden dependency, competitive response) (Klein, HBR 2007).
   Contradictions lower affected scores; state which rows moved.
6. Render F5, the verdict: total 0-100, band (70-100 strong, 50-69
   promising, 30-49 pivot/park, 0-29 archive), next 3 concrete actions.
   Archive is legitimate.

Hard rules: (1) score on evidence: "could be big" scores low; "here are n
graded units showing X" scores high (RICE's confidence-gate logic); (2)
caps mandatory: report the capped value and name the cap; (3) no trend
without a dated, graded source; assumptions labeled; (4) pre-mortem
contradictions must move scores; (5) chat output only, no files, no
persistence tools.
