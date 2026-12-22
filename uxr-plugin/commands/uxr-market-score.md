---
description: "Score one startup idea's market value 0-100: evidence-graded 8-dimension scorecard with tier caps, bottom-up market sizing, validation confidence, pre-mortem"
argument-hint: "<idea> [evidence from earlier phases optional]"
---
Score one idea's market value on evidence, not optimism. Standalone; prior
`uxr-ideate` / `uxr-validate` output may be supplied as evidence and
enters at its tier, never as a free upgrade. Chat output only; no files.

Grounding: no registered sources; web search + reasoning; every factual
claim carries a dated source.

Input: `$ARGUMENTS`. One idea, optionally with notes from earlier phases.

Steps:

1. Web-research fresh. Evidence tiers: purchases, revenue, waitlists (T1);
   built workarounds, switching, time spent (T2); interviews, forums,
   reviews (T3); analogies, expert opinion, trend extrapolation (T4).
2. Render F1, the scorecard. Fixed row order: Problem Severity 20%, Market
   Size 15%, Competitive Gap 15%, Differentiation 15%, Feasibility 10%,
   MVP Clarity 10%, Durability 8%, Measurability 7%. Per row: score 0-10,
   evidence tier, one-line rationale, cap applied. Caps: T1-2 support 7+;
   T3 alone caps 6; T4 alone caps 4. Weighted sum x 10 = 0-100.
3. Render F2, market sizing: bottom-up first (population x price x
   frequency, dated source per input), then a top-down sanity check;
   confidence high / medium / low.
4. Render F3, validation-confidence block: evidence basis, strongest tier
   used, top assumptions needing primary validation, single next
   evidence-gathering action.
5. Render F4, the pre-mortem, exactly 3 lines: most likely failure mode,
   hidden dependency, competitive response. Contradictions lower affected
   scores; state which rows moved.
6. Render F5, the verdict: total 0-100, band (70-100 strong, 50-69
   promising, 30-49 pivot/park, 0-29 archive), next 3 concrete actions.

Hard rules: (1) score on evidence quality: "could be big" low, "here is
data showing X" high; (2) caps mandatory: report the capped value and name
the cap; (3) no trend without a dated source; assumptions labeled; (4)
pre-mortem contradictions must move scores; (5) archive is legitimate;
(6) chat output only, no files, no persistence tools.
