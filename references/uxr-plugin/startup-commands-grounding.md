# Startup commands grounding (uxr-find-market-pop, uxr-validate, uxr-market-score)

Design rulings for the three startup-stage commands added in uxr-plugin 0.9.0: prompt-only (web search + reasoning), chat-first, standalone; no lib, hooks, tracker, or adapter plumbing. Full source URLs: delta table in the research output (session artifact; full URLs below where cited).

## Provenance (seed -> command)

- uxr-find-market-pop (drafted as uxr-ideate): Identify Market Populations scan (domain rotation, means-blind population-first screening) + Ideation Engine (needs layers, JTBD framing, H/M/L viability screen).
- uxr-validate: Validate Business Idea (theory formation, assumption bridge, pivot map) + assumption mapping (Bland 2019) + pre-committed kill criteria (2025-26 practice).
- uxr-market-score: Market Evaluation 8-dimension weighted rubric + evidence tiers with caps, pre-mortem, validation confidence; scorecard-with-confidence-gate precedent is RICE (Intercom 2016). Honesty rules carry into all three.

## Keep / change / adopt (publication + year; full URLs at bottom)

1. Keep: 4-tier taxonomy with caps (Helix Canvas 2026).
2. Keep: honesty rules + market-first default (Mom Test 2013; Savoia 2019).
3. Keep: weighted scorecard + bands (McBride, Intercom 2016).
4. Keep, attribution corrected 2026-12-22: the "When... I want... so I can..." line is the job-story format (Klement; used at Intercom). The circumstance rule is Christensen et al., HBR 2016.
5. Keep+adopt: importance x uncertainty map with D/V/F tags (Bland 2019).
6. Adopt: kill signals as metric + threshold + deadline (INITE 2026).
7. Change (narrowed): founder-actionable Ries pivot types (Ries 2011).
8. Keep: Klein pre-mortem, findings move scores (HBR 2007).
9. Keep+caveat: latent layer contested (Ulwick, Strategyn, c. 2014), so hunt behavioral proxies; AI-discoverable layer owner-original (adjacent: Manning, Jun 2025).
10. Keep: bottom-up sizing first (Waveup 2026).
11. Owner-original as designed: 4-class AI opportunity classifier (Cheap-with-AI / Only-AI-Can-Do / AI-Discoverable Need / AI-Optional).

## Deliberately left out

- Scan-memory / novelty-gate machinery: needs a persistent scan store; early orgs have no corpus; commands must run stateless.
- Persona slates: proto-personas stay one-line hypothetical flags.
- Notion / tracker persistence: chat-first; no org-setup coupling.
- Numeric scoring in uxr-validate: phase 2 kills cheaply on structure; scoring needs phase 3's evidence pass.
- HMW prompts + 7 divergent lenses: workshop generation aids; solo founders need the screening half.
- Problem-space / solution-space question batteries: field instruments; the interview-script and survey-script skills cover them.

## Sources

- Helix Canvas, 2026. https://helixcanvas.ai/blog/how-to-validate-a-startup-idea-the-2026-founders-guide
- Fitzpatrick, The Mom Test, 2013. https://www.momtestbook.com/
- Savoia, The Right It, 2019. https://d1xcdyhu7q1ws8.cloudfront.net/wp-content/uploads/2019/01/05174226/RightIt_Enhance.pdf
- McBride, Intercom blog, 2016. https://www.intercom.com/blog/rice-simple-prioritization-for-product-managers
- Christensen et al., HBR, 2016. https://hbr.org/2016/09/know-your-customers-jobs-to-be-done
- Klement, job-story format (Intercom write-up naming the essay), checked 2026-12-22. https://shavinpeiries.com/how-to-design-with-job-stories/
- Bland, Testing Business Ideas, 2019. https://designsprintkit.withgoogle.com/methodology/phase2-define/assumptions-mapping
- INITE Studio, 2026. https://inite.studio/en/blog/kill-criteria-in-practice
- Ries, The Lean Startup, 2011 (excerpt). https://www.fastcompany.com/1669814/eric-ries-10-classic-strategies-for-a-fast-user-focused-company-reboot
- Klein, HBR, 2007. https://hbr.org/2007/09/performing-a-project-premortem
- Ulwick, Strategyn white paper, c. 2014. https://innovationroundtable.com/summit/wp-content/uploads/2014/05/Strategyn_what_is_Outcome_Driven_Innovation.pdf
- Manning, Jun 2025. https://manningbooks.medium.com/how-to-identify-high-value-ai-product-opportunities-5206c4250700
- Waveup, 2026. https://waveup.com/blog/top-down-and-bottom-up-market-size-calculation
- von Hippel, Management Science, 1986. https://web.mit.edu/evhippel/www-old/papers/Lead%20Users%20Paper%20-1986.pdf
- Hennink and Kaiser, Social Science & Medicine 292, 2022. https://www.sciencedirect.com/science/article/pii/S0277953621008558
- Moesta (four forces, with Spiek), Jobs-to-be-Done Radio. https://jobstobedone.org/radio/unpacking-the-progress-making-forces-diagram/
- Ellis, Startup Marketing blog, 2009. https://www.startup-marketing.com/2009/07/
- McGrath and MacMillan, HBR, 1995. https://hbr.org/1995/07/discovery-driven-planning
- Martin, Reverse-Engineering Strategy Possibilities (what-would-have-to-be-true). https://rogerlmartin.substack.com/p/reverse-engineering-strategy-possibilities
- Drucker, Innovation and Entrepreneurship (1985), sources-of-innovation reading (Drucker Institute). https://drucker.institute/wp-content/uploads/2018/08/Reading_Sources-of-Innovation.pdf
- Torres, The 5 Types of Assumptions that Underlie Our Ideas. https://www.producttalk.org/five-types-of-assumptions/
- Heuer, A Tradecraft Primer (CIA, 2009), Analysis of Competing Hypotheses. https://www.cia.gov/resources/csi/static/Tradecraft-Primer-apr09.pdf
- Stenberg, The end of the curl bug-bounty, 2026. https://daniel.haxx.se/blog/2026/01/26/the-end-of-the-curl-bug-bounty/

## Revision 2 (2026-12-21, owner directives)

Applied on PR #281 before merge:

1. Rename: `uxr-ideate` -> `uxr-find-market-pop` (matches the seed's Identify Market Populations step).
2. Theory in the steps, not just links: each step now names the operating concept it uses (commitments over compliments, circumstances not attributes, nonconsumers/overservice, lead users, prospective hindsight, confidence-gate scoring).
3. Optional scan memory: `uxr-find-market-pop` accepts a prior scan (file or pasted); repeat winners quarantine to a Known Durable Signals register, re-entering only on 30-90-day regime-shift evidence, never on score alone (recurrence is the same measurement twice, not validation). Stateless default unchanged.
4. Pre-approved source list: `references/market-scan-sources.md` ships in the payload as the floor. Staleness fix (owner-flagged risk): floor-not-ceiling, at least one third of queries date-bounded to the last 90 days, fresh query formulations every run, verify each source live before citing, no cached reuse across runs.
5. Source-strength grading: one unified S1-S4 scale (transactional / behavioral / declared / speculative) in the shared reference; grades cap scores (S1-S2 support 7+, S3 caps 6, S4 caps 4); no grade, no cite.
6. Competitor mapping incl. OSS: `uxr-validate` F4 is now a three-layer map (commercial incumbents, OSS tools with repo-activity and issue-pain signals, workaround ecosystem) with a structural-vs-closable gap argument.
7. Problem/solution space = market/competitor space: `uxr-validate` step 1 states the mapping explicitly (problem space is the market; solution space is the competitor set, commercial or improvised).
8. Primary scan method is underserved needs + workaround builders; secondary lenses (nonconsumers, overserved, lead users) sharpen but never replace it.
9. Proto-persona stays a standardized one-line instruction, identical across all three commands, defined once in the shared reference.
10. Qual-to-scales ruling (owner question "why not use research-method thinking to operationalize qual review into scales"): adopted. A score is a code-anchored scale: unitize evidence into citable units, grade each unit S1-S4, run constant comparison across sources, and let the coded units plus their grade distribution set the dimension value and its ceiling; a dimension with no coded units scores 0. This replaces impressionistic 0-10 ratings with an ordinal anchored in coded, graded evidence.

## Revision 3 (2026-12-22, review fixes)

Applied on PR #281 before merge, after an audit of the commands against
their cited sources. Scope held to fixes that correct an error or complete
an existing ruling; the design choices that need an owner ruling are parked
in issue #282.

1. Grades attach to units, not sources. The S1-S4 table now states what a
   unit must show, and the source table's column is "best grade a unit
   there earns". Corrections: GitHub issue text and Stack Overflow question
   text are S3 (only posted code is S2); public pricing pages are S3 (what
   sellers charge, not proof buyers pay); Hacker News and Product Hunt are
   S3 (points and upvotes are clicks); waitlist signups are S3, not S1.
   Caps are unchanged (S1-S2 support 7+, S3 caps 6, S4 caps 4).
2. Feature requests, praise, upvotes, and "I would pay" are S4. Before,
   they fell under "forum threads" at S3 and could carry a dimension to 6.
3. Query log. Every run now opens its output with Q, the query log (each
   search string, flagged date-bounded or not). Without it staleness rules
   2 (one third date-bounded) and 3 (fresh formulations) could not be
   checked, and a stateless run could not know a prior run's strings. The
   protocol is now seven points.
4. Attribution: the "When... I want... so I can..." line is the job-story
   format (Klement; used at Intercom), not Christensen et al. 2016, which
   supplies the circumstance rule.
5. Naming: this document's heading and provenance line still said
   uxr-ideate after the Revision 2 rename.

## Revision 4 (2026-12-22, issue #282 fold)

Owner ruling by AskUserQuestion 2026-12-22: fold all four parked sections
(A mechanics, B mechanical ratings, C output contract, D leading-source
language) into the PR before merge; E (runtime verification) settles by
manual dry-run after merge, before the release. Every new source verified
live the same day; the new URLs are in Sources above. Amendments to
earlier rulings are listed where they occur.

A. Mechanical scoring (uxr-market-score):

1. Closed-form row score: min(ceiling, volume) minus 2 per contradiction
   found in the pre-mortem. Ceilings by strongest demand-side grade: S1
   10, S2 8, S3 6, S4 4. This refines, not replaces, the Revision 2 caps:
   S1-S2 still support 7+ (10 and 8 are both at or above 7), S3 still
   caps 6, S4 still caps 4.
2. Volume by independent demand-side units: 0 units 0, 1 unit 3, 2-3
   units 5, 4-6 units 7, 7-12 units 8, 13+ units 10. A row with no
   demand-side units scores 0 (the Revision 2 "no coded units = 0" rule,
   now demand-side only).
3. Independent unit defined once in the payload reference: one claim,
   one actor, one place; source AND actor must both differ from every
   other counted unit. Actor tags: demand side or supply side; supply
   side never sets volume.
4. Coverage block replaces the validation-confidence block (RICE's
   reach term, applied): the sum of the row weights whose rows hold at
   least one demand-side S1 or S2 unit. The RICE citation stays, now
   load-bearing.
5. Non-compensatory gate: Problem Severity at 4 or below caps the band
   at pivot/park whatever the total.
6. Sizing confidence = the grade of the weakest input actually
   multiplied; the high/medium/low label is gone.
7. The arithmetic prints line by line next to the total.

B. Mechanical ratings (uxr-validate, uxr-find-market-pop):

1. Assumption importance = how many of market-score's eight scorecard
   rows fall to 0 if the assumption is false; uncertainty = best
   evidence grade present (none 5, S4 4, S3 3, S2 2, S1 1). The
   impression-based 1-5 ratings are gone from a command that bans
   numeric scoring.
2. Concept-card credibility = strongest demand-side grade present;
   the H/M/L viability labels are gone.
3. Kill signals use the XYZ grammar ("kill unless at least X% of Y do Z
   by D") with the grade the test can earn named; the Bland and
   Osterwalder test-card fields ("We believe that... We are right
   if...") ground the artifact.
4. Verdict predicates (proceed / pivot / park) on observable outputs:
   kill-signal state + demand-side S1-S2 desirability support decide;
   no feel.

C. Output contract:

1. Ordered output: Q query log, U unit log (ID, actor tag, grade, date,
   source), fields citing unit IDs, lint line with five counts.
2. Caps: at most 15 queries and 30 units per run; exactly 3 shortlisted
   (was 3-5).
3. Prohibition lists became required slots (positive recipes) in all
   three commands' tails.
4. Saturation stop (Hennink and Kaiser 2022: 9-17 homogeneous sources,
   measured in Social Science & Medicine, not BMC as #282 implied) and
   a negative pass per candidate (Heuer's ACH diagnosticity) before any
   shortlist or verdict.

D. Leading-source language:

1. Underserved is defined in the primary method (Ulwick's Opportunity
   Algorithm, 10+ = underserved); a workaround is important and poorly
   served at once.
2. Lead users are no longer a secondary lens: by von Hippel's own
   identification rule ("users who are actively innovating"), the
   workaround hunt IS the lead-user method. This amends Revision 2
   item 8's lens list.
3. The competitor map gains the habit layer (Moesta's four forces:
   push of the situation, pull of the new way, anxiety of the new way,
   habit of the present).
4. Why-now uses Drucker's seven sources of innovation as the vocabulary.
5. Assumptions derive backwards from the end state (McGrath and
   MacMillan's reverse income statement 1995; Martin's what-would-have-
   to-be-true), not by brainstorming.
6. Risk classes follow Torres's five assumption types (adds usability
   and ethics to the previous three).
7. The threshold library carries grades and provenance: XYZ (Savoia),
   Sean Ellis 40% (2009, benchmarked across ~100 startups, a declared
   instrument), Ulwick 10+, von Hippel lead-user test.
8. The S3 authenticity check: AI-slop tells, discard-not-downgrade;
   grounding example is curl's bug-bounty closure (January 2026).

E. Runtime verification (dry-run after merge, before release):

1. Reference loading: the commands name `references/market-scan-sources.md`
   by relative path. Anthropic's plugin command reference says relative
   paths resolve against the current directory, not the plugin, and
   documents `@${CLAUDE_PLUGIN_ROOT}/...`. The dry-runs test the
   relative form first; if it fails to load, a path-fix commit lands
   before release. All 21 older commands use the same relative form, so
   a fix would have to cover the whole plugin or none.
2. Consistency: one dry-run per command, same sample input, outputs
   compared for score and citation consistency (no fresh agents; owner
   ruled dry-run only).

