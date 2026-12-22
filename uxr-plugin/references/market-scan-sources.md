# Market scan sources (pre-approved floor)

Shared reference for `uxr-find-market-pop`, `uxr-validate`, and
`uxr-market-score`: the pre-approved source floor, the S1-S4 grade scale,
the staleness protocol, and the standard proto-persona line. Chat-output
commands read this file; it ships in the payload.

## Grade scale (S1-S4)

Not all evidence is equal. Every citation gets one grade; grades cap what
they can prove.

| Grade | Evidence type | Typical examples | Score effect |
|---|---|---|---|
| S1 | Transactional | Purchases, revenue, waitlist signups, crowdfunding pledges, pricing pages paid for | Supports 7+ |
| S2 | Behavioral | Built workarounds (scripts, spreadsheets, OSS forks), switching, time spent, OSS issue-tracker pain | Supports 7+ |
| S3 | Declared | Forum threads, reviews (G2, Capterra, app stores), interviews, social posts | Caps a dimension at 6 |
| S4 | Speculative | Analogies, expert opinion, trend extrapolation, analyst commentary | Caps a dimension at 4 |

Scoring rule: the strongest grade present sets the ceiling. S3 alone caps
at 6; S4 alone caps at 4. Declared evidence stays flagged, never upgraded.

## Pre-approved sources (floor, not ceiling)

Use these first; supplement freely with fresh web search. A source not on
this list is usable once graded.

| Source | Typical grade | Use it for |
|---|---|---|
| SEC EDGAR (filings, 10-Ks) | S1 | Revenue, segments, incumbent pain admissions |
| Public pricing pages | S1 | What people already pay for |
| Crowdfunding pages (Kickstarter, Indiegogo) | S1 | Pledged demand proof |
| GitHub (OSS repos, issue trackers, trending) | S2 | Workaround code, issue-pain clusters, stalled maintenance |
| Stack Overflow | S2 | Script/workaround answers, unanswered hard questions |
| Hacker News (hn.algolia.com) | S2-S3 | Launch traction (S2); discussion (S3) |
| Product Hunt | S2 | Launch traction, comparison comments |
| Reddit niche subreddits | S2-S3 | Posted builds (S2); complaints (S3) |
| G2 / Capterra / app-store reviews | S3 | Declared pain, competitor failure modes |
| Forum + community threads | S3 | Workaround stories, help-seeking |
| YouTube how-to demand | S3 | Tutorial demand as workaround proxy |
| Google Trends | S4 | Direction only; never load-bearing |
| Analyst/news summaries (free tiers) | S4 | Context; never load-bearing |
| HBR / MIT SMR / NN/g | Method | Framework grounding, not market evidence |
| First Round / Lenny's / a16z / YC Library | Method | Practitioner method grounding |

## Staleness protocol (runs close together)

1. The list is a floor, never a ceiling: every run supplements with fresh
   web search.
2. At least one third of queries date-bounded to the last 90 days.
3. Fresh query formulations every run; never re-run prior strings.
4. Verify each source live before citing: a fetch or a dated snippet from
   this run. No cached evidence reuse across runs.
5. Every citation carries a date and a grade; no grade, no cite.
6. With scan memory active (see `uxr-find-market-pop` step 4), quarantined
   winners re-enter only on regime-shift evidence from the last 30-90
   days, never on score alone.

## Standard proto-persona line

proto-persona (hypothetical): <who> / <situation> / <pain> / <workaround
today>

One line, always flagged hypothetical, identical format across all three
commands. Field instruments (interview-script, survey-script skills) turn
it into a real persona.
