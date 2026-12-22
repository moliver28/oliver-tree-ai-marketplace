---
description: "Surface, screen, and shortlist startup opportunities for an early org: candidate opportunities table, JTBD statements, workaround evidence, top-3 concept cards"
argument-hint: "[<domain-or-need>] (omit for an open scan)"
---
Find startup opportunities: scan a domain (or 5+ diverse domains for an
open scan), screen on evidence, shortlist the top 3. Standalone; a later
`uxr-validate` can pick up shortlist names. Chat output only; no files.

Grounding: no registered sources; web search + reasoning; every factual
claim carries a dated source.

Input: `$ARGUMENTS`. A domain/need focuses the scan; empty = open scan
across 5+ diverse domains (vary industry, life stage, work context). Name
populations by situation, not industry jargon.

Steps:

1. Scan: web-search each domain for populations with problems (recurring
   complaints, expensive manual work, regulation or platform shifts); 8+
   candidates before screening.
2. Decompose needs per candidate: explicit / implicit / latent (hunt
   behavioral proxies; never ask users to name latent needs) /
   AI-discoverable (visible only in data AI reads at scale).
3. Render F1, candidate opportunities table: population + problem, why-now
   (one dated source per row), AI-opportunity class: Cheap-with-AI,
   Only-AI-Can-Do, AI-Discoverable Need, AI-Optional (must justify
   differentiation without AI).
4. Screen to the 3-5 strongest; render F2, one JTBD statement each:
   "When <situation>, I want <motivation>, so I can <outcome>."
5. Render F3, workaround evidence per candidate: what people already do
   instead (spreadsheets, duct tape, hired help), dated behavioral source;
   declared-only evidence stays flagged, never upgraded.
6. Render F4, top-3 concept cards: value proposition, entry wedge
   (narrowest beachhead), H/M/L viability on problem-solution fit,
   differentiation, feasibility, market signal.
7. Render F5, shortlist recommendation: winner + rationale + limitations,
   brutal honesty. Name each candidate so `uxr-validate <name>` resolves.

Hard rules: (1) honesty over enthusiasm; kill weak candidates at step 4
and say why; proto-personas flagged hypothetical; (2) no trend without a
dated source; (3) assumptions labeled as assumptions, evidence labeled by
nature (behavioral, declared); (4) market-first: founder skills and
network not loaded; founder-fit overlay only on explicit request, never
changes market evidence; (5) AI-Optional must justify differentiation
without AI or drop the class; (6) chat output only, no files, no
persistence tools.
