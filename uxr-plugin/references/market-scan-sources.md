# Market scan sources (pre-approved floor)

Shared reference for `uxr-find-market-pop`, `uxr-validate`, and
`uxr-market-score`: the pre-approved source floor, the S1-S4 grade scale,
the staleness protocol, and the standard proto-persona line. Chat-output
commands read this file; it ships in the payload.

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

## Standard proto-persona line

proto-persona (hypothetical): <who> / <situation> / <pain> / <workaround
today>

One line, always flagged hypothetical, identical format across all three
commands. Field instruments (interview-script, survey-script skills) turn
it into a real persona.
