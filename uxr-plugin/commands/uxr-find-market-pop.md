---
description: "Find underserved market populations for an early org: workaround-driven scan over a pre-approved source floor, evidence-graded candidates, JTBD statements, top-3 shortlist"
argument-hint: "[<domain-or-need>] [prior-scan: file or pasted output]"
---
Find market populations to serve. Standalone; `uxr-validate` can pick up
shortlist name(s). Chat output only; no files.

Grounding: `references/market-scan-sources.md` (pre-approved source floor,
S1-S4 grade definitions, staleness protocol); fresh web search always
supplements the floor; every factual claim carries a dated, graded source.
Output opens with Q, the query log: every search string used this run,
flagged date-bounded or not.

Input: `$ARGUMENTS`. A domain/need focuses the scan; empty = open scan
across 5+ diverse domains (vary industry, life stage, work context). Name
populations by situation, not industry jargon: the job lives in the
circumstance, not the buyer attribute (Christensen, HBR 2016).

Steps:

1. Primary method: hunt the underserved and the workaround builders.
   Search for people solving hard, underserved needs with improvised
   means: forum help threads, OSS issue trackers, spreadsheet and script
   hacks, duct-taped integrations, hired help, abandoned features. A built
   workaround is a commitment; praise is only a compliment (Mom Test).
   Behavioral evidence outranks anything stated.
2. Secondary lenses, applied to the same space: nonconsumers (priced or
   skill-excluded), the overserved, lead users living the need in extreme
   form (von Hippel). These sharpen the primary hunt; they never replace
   it.
3. Sources: follow the staleness protocol in
   `references/market-scan-sources.md`: the list is a floor, never a
   ceiling; at least a third of queries date-bounded to the last 90 days;
   fresh query formulations every run; verify each source live before
   citing; grade every unit S1-S4.
4. Optional scan memory: if `$ARGUMENTS` names a prior scan (file or
   pasted), extract its shortlist as the prior-winner archive. Quarantine
   repeat winners into a Known Durable Signals register: acknowledged, but
   out of shortlist competition. Re-entry only on regime-shift evidence in
   the last 30-90 days (new shock, policy, technology, funding), never on
   score alone. Recurrence is the same measurement twice, not validation.
5. Screen 8+ candidates before cutting. Render F1, candidate table:
   population + problem, the underserved need, workaround proof (source +
   grade), why-now (dated source), competitor density (incumbents + OSS),
   AI-opportunity class: Cheap-with-AI, Only-AI-Can-Do, AI-Discoverable
   Need, AI-Optional (must justify differentiation without AI).
6. Screen to the 3-5 strongest; render F2, one JTBD statement each:
   "When <situation>, I want <motivation>, so I can <outcome>."
7. Render F3, workaround evidence per candidate: what they built, what it
   costs them, dated source + grade; declared-only evidence stays flagged,
   never upgraded.
8. Render F4, top-3 concept cards: value proposition, entry wedge
   (narrowest beachhead), H/M/L viability on problem-solution fit,
   differentiation, feasibility, market signal, and one standardized line:
   proto-persona (hypothetical): <who> / <situation> / <pain> /
   <workaround today>.
9. Render F5, shortlist recommendation: winner + rationale + limitations,
   brutal honesty. Name each candidate so `uxr-validate <name>` resolves.

Hard rules: (1) honesty over enthusiasm; kill weak candidates at the
screen and say why; (2) no trend without a dated, graded source; (3)
assumptions labeled as assumptions, evidence graded S1-S4 per
`references/market-scan-sources.md`; (4) market-first: founder skills and
network not loaded; founder-fit overlay only on explicit request, never
changes market evidence; (5) AI-Optional must justify differentiation
without AI or drop the class; (6) scan memory quarantines, never
deletes; (7) chat output only, no files, no persistence tools.
