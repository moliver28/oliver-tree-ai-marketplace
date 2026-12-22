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
flagged date-bounded or not. Then U, the unit log (ID, actor tag,
grade, date, source), fields that cite unit IDs, and the lint line, per
the run output contract in `references/market-scan-sources.md`.

Input: `$ARGUMENTS`. A domain/need focuses the scan; empty = open scan
across 5+ diverse domains (vary industry, life stage, work context). Name
populations by situation, not industry jargon: the job lives in the
circumstance, not the buyer attribute (Christensen, HBR 2016).

Steps:

1. Primary method: hunt the underserved and the workaround builders.
   Underserved is defined, not felt: an outcome both important to the
   population and poorly served by what exists (Ulwick's Opportunity
   Algorithm scores it 10 or higher; threshold library in
   `references/market-scan-sources.md`). The builders are von Hippel's
   lead users by his own identification rule: users actively innovating
   to serve the need. The hunt IS the lead-user method, not a lens on
   it. Search for people solving hard, underserved needs with improvised
   means: forum help threads, OSS issue trackers, spreadsheet and script
   hacks, duct-taped integrations, hired help, abandoned features. A built
   workaround is a commitment; praise is only a compliment (Mom Test).
   Behavioral evidence outranks anything stated.
2. Secondary lenses, applied to the same space: nonconsumers (priced or
   skill-excluded) and the overserved. These sharpen the primary hunt;
   they never replace it.
3. Sources: follow the staleness protocol in
   `references/market-scan-sources.md`: the list is a floor, never a
   ceiling; at least a third of queries date-bounded to the last 90 days;
   fresh query formulations every run; verify each source live before
   citing; grade every unit S1-S4; at most 15 queries and 30 units this
   run; stop hunting at saturation (new sources stop yielding new
   units), not at a count.
4. Optional scan memory: if `$ARGUMENTS` names a prior scan (file or
   pasted), extract its shortlist as the prior-winner archive. Quarantine
   repeat winners into a Known Durable Signals register: acknowledged, but
   out of shortlist competition. Re-entry only on regime-shift evidence in
   the last 30-90 days (new shock, policy, technology, funding), never on
   score alone. Recurrence is the same measurement twice, not validation.
5. Screen 8+ candidates before cutting. Render F1, candidate table:
   population + problem, the underserved need, workaround proof (unit
   ID + grade), why-now (one of Drucker's seven innovation sources,
   named, with a dated source), competitor density (incumbents + OSS),
   AI-opportunity class: Cheap-with-AI, Only-AI-Can-Do, AI-Discoverable
   Need, AI-Optional (must justify differentiation without AI).
6. Before cutting, run the negative pass on each candidate (saturation
   stop and negative pass in `references/market-scan-sources.md`):
   search for what would disprove it, state what was checked. Screen to
   exactly 3; render F2, one JTBD statement each:
   "When <situation>, I want <motivation>, so I can <outcome>."
7. Render F3, workaround evidence per candidate: what they built, what it
   costs them, unit ID + grade; declared-only evidence stays flagged,
   never upgraded.
8. Render F4, top-3 concept cards: value proposition, entry wedge
   (narrowest beachhead), credibility = strongest demand-side grade
   present (S1-S2 wins it, S3 caps it, S4 caps it harder), differentiation,
   feasibility, market signal, and one standardized line:
   proto-persona (hypothetical): <who> / <situation> / <pain> /
   <workaround today>.
9. Render F5, shortlist recommendation: winner + rationale + limitations,
   brutal honesty. Name each candidate so `uxr-validate <name>` resolves.

Required in every output: (1) honesty slot: weak candidates killed at
the screen, with the reason; enthusiasm never substitutes; (2) evidence
slot: no trend without a dated, graded source; assumptions labeled;
grades S1-S4 per `references/market-scan-sources.md`; (3) market-first
slot: founder skills and network enter only on explicit request and
never change market evidence; (4) AI-Optional slot: differentiation
without AI justified, or the class drops; (5) scan-memory slot:
quarantines, never deletes; (6) chat-only slot: no files, no
persistence tools.
