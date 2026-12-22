# Market scan sources (pre-approved floor)

Shared reference for `uxr-find-market-pop`, `uxr-validate`, and
`uxr-market-score`: the pre-approved source floor, the S1-S4 grade
scale, unit and actor-tag rules, the staleness protocol, the run output
contract, the saturation stop, the threshold library, and the standard
proto-persona line. Chat-output commands read this file; it ships in
the payload.

## Grade scale (S1-S4)

Not all evidence is equal. Every citation gets one grade; grades cap what
they can prove.

| Grade | Evidence type | What a unit must show | Score effect |
|---|---|---|---|
| S1 | Transactional | Money or a binding commitment spent: purchases, preorders, deposits, signed contracts, crowdfunding pledges, reported revenue | Supports 7+ |
| S2 | Behavioral | Work done: built workarounds (scripts, spreadsheets, OSS forks, code posted in any thread), switching, recurring time spent | Supports 7+ |
| S3 | Declared | Past-tense specific accounts: help threads, bug reports, reviews (G2, Capterra, app stores), interviews, social posts; weak commitments such as waitlist signups | Caps a dimension at 6 |
| S4 | Speculative | Words that cost the speaker nothing: feature requests, praise, upvotes, "I would pay"; analogies, expert opinion, trend extrapolation, analyst commentary | Caps a dimension at 4 |

Grading rule: grade the unit, not the source. One issue thread can hold
an S2 script and S3 complaints; points and upvotes are clicks, not
commitments. The strongest grade present sets the ceiling. S3 alone caps
at 6; S4 alone caps at 4. Declared evidence stays flagged, never upgraded.

## Units, actor tags, and independence

A unit is one claim from one actor in one place. Count a unit as
independent only when both its source and its actor differ from every
other unit counted: three quotes from one forum thread are one unit; the
same person posting on two sites is one unit; a vendor's blog post and
that vendor's customer testimonial are one unit (both supply side).
Every unit gets an actor tag: demand side (a buyer or user speaks) or
supply side (a seller speaks). Volume counts demand-side units only;
supply-side units still inform, never set a dimension's volume.

## Pre-approved sources (floor, not ceiling)

Use these first; supplement freely with fresh web search. A source not on
this list is usable once graded.

| Source | Best grade a unit there earns | Use it for |
|---|---|---|
| SEC EDGAR (filings, 10-Ks) | S1 | Revenue, segments, incumbent pain admissions |
| Crowdfunding pages (Kickstarter, Indiegogo) | S1 | Pledged demand proof |
| Public pricing pages | S3 | What sellers charge; not proof buyers pay (filings or customer counts earn S1) |
| GitHub (OSS repos, issue trackers, trending) | S2 | Workaround code, forks, commits, stalled maintenance; issue text is S3 |
| Stack Overflow | S2 | Answers with working code; question text is S3 |
| Hacker News (hn.algolia.com) | S3 | Discussion and launch reactions; points are clicks, not commitments |
| Product Hunt | S3 | Launch reactions and comparison comments; upvotes are clicks, not commitments |
| Reddit niche subreddits | S2 | Posted builds with code or a repo; complaints and help requests are S3 |
| G2 / Capterra / app-store reviews | S3 | Declared pain, competitor failure modes |
| Forum + community threads | S3 | Workaround stories, help-seeking; feature requests are S4 |
| YouTube how-to demand | S3 | Tutorial demand as workaround proxy |
| Google Trends | S4 | Direction only; never load-bearing |
| Analyst/news summaries (free tiers) | S4 | Context; never load-bearing |
| HBR / MIT SMR / NN/g | Method | Framework grounding, not market evidence |
| First Round / Lenny's / a16z / YC Library | Method | Practitioner method grounding |

## Staleness protocol (runs close together)

1. The list is a floor, never a ceiling: every run supplements with fresh
   web search.
2. At least one third of queries date-bounded to the last 90 days.
3. Fresh query formulations every run; with a prior scan in hand, never
   re-run a string from its query log.
4. Every run opens its output with a query log: each search string used
   this run, flagged date-bounded or not. The log is how rules 2 and 3
   are checked, and how a null result is read (searched, found nothing).
5. Verify each source live before citing: a fetch or a dated snippet from
   this run. No cached evidence reuse across runs.
6. Every citation carries a date and a grade; no grade, no cite.
7. With scan memory active (see `uxr-find-market-pop` step 4), quarantined
   winners re-enter only on regime-shift evidence from the last 30-90
   days, never on score alone.

## Run output contract

Every run of the three commands renders, in this order:

1. Q, the query log (staleness protocol rule 4).
2. U, the unit log: one line per unit, ID (U1, U2, ...), actor tag
   (demand/supply), grade, date, source. Cost caps per run: at most 15
   queries and 30 units.
3. The command's fields, citing unit IDs instead of re-quoting sources.
4. A lint line: queries used (n/15), units logged (n/30), S1 count, S2
   count, demand-side count, and "all fields cite unit IDs".

The caps are a budget, not a quota: stopping earlier at saturation (see
below) is correct.

## Saturation stop and negative pass

Hunting stops when fresh sources stop producing new units, not when a
count is reached. For one homogeneous population, Hennink and Kaiser
(2022) measured saturation between 9 and 17 sources; read that as the
expected range, never a quota. Before any shortlist or verdict is
final, run one negative pass per candidate: search for what would
disprove it and state what was checked (Heuer's Analysis of Competing
Hypotheses: evidence that fits every hypothesis decides nothing, so
prefer the disconfirming kind).

## Graded threshold library

Thresholds are declared instruments: name the number and where it comes
from, never invent one silently.

| Threshold | Instrument | Provenance |
|---|---|---|
| At least X% of Y will do Z by D | XYZ hypothesis | Savoia's grammar, threshold declared by the runner |
| 40% "very disappointed" without the product | Sean Ellis test | Ellis, 2009, benchmarked across ~100 startups |
| Opportunity 10+ = underserved | Ulwick's Opportunity Algorithm: importance + max(importance - satisfaction, 0) | Strategyn |
| Ahead of the trend + high expected benefit | Lead-user test | von Hippel 1986; in practice, users actively innovating to serve the need |

## S3 authenticity check

AI-generated text now pollutes declared channels: curl shut its bug
bounty in January 2026 over an explosion of AI-slop vulnerability
reports, and review platforms carry the same wave. Before an S3 unit
carries weight, check the tells: template phrasing, identical structure
across accounts, review or issue bursts inside a short window, accounts
with no history. A unit that fails the check is discarded, not
downgraded.

## Standard proto-persona line

proto-persona (hypothetical): <who> / <situation> / <pain> / <workaround
today>

One line, always flagged hypothetical, identical format across all three
commands. Field instruments (interview-script, survey-script skills) turn
it into a real persona.
