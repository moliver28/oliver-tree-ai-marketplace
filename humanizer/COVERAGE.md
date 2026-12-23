# Coverage contract

Contract version: 1.0.0 (2026-11-28). State verified against the shipped code at
base commit d8f476d (the humanizer 1.5.0 line, the wave G6 tip).

This file maps every catalog pattern to a coverage status. It is the drift
anchor for the pattern register: `scripts/verify.py` re-checks every count and
every family in this file against the compiled code. The register in
`hooks/voice_tells.py` is the mechanical mirror of the 35-pattern authority
named in the "Voice-correction authority" section of `SKILL.md`. When the code
moves a count or a family name, update this file in the same commit. The
drift check lives at `tests/humanizer/coverage_contract_check.py`.

## Status vocabulary

- implemented: shipped mechanical code can flag the pattern at delivery time.
- contextual-only: the rewrite contract addresses the pattern; no mechanical
  rule can fire a fail line for it.
- out of scope: the plugin does not address the pattern. No catalog pattern
  holds this status today.

## Plain-language counts

- Compiled register patterns: 101 (one hundred one)
- Exemplar classes: 22 (twenty-two)
- Compiled register families: 32 (thirty-two)
- Catalog patterns: 35 (thirty-five)
- ASD-STE100 rules: 6 (six)
- Battery families: 4 (four)
- Gate marker words: 20 (twenty)

In words: the register carries one hundred one patterns in thirty-two families.
Twenty-two catalog rows say implemented, thirteen say contextual-only, and
none says out of scope. The gate adds six plain-language rules and four
battery families to that register.

## Catalog patterns (35)

| Pattern | Family | Status | Evidence |
|---|---|---|---|
| 1. Undue emphasis on significance, legacy, and broader trends | humanizer 1 | implemented | humanizer/hooks/voice_tells.py:216-220 |
| 2. Undue emphasis on notability and media coverage | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 3. Superficial analyses with -ing endings | skill-side | contextual-only | humanizer/SKILL.md:31; humanizer/hooks/gate.py:125-127 |
| 4. Promotional and advertisement-like language | humanizer 4 | implemented | humanizer/hooks/voice_tells.py:221-223 |
| 5. Vague attributions and weasel words | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 6. Outline-like challenges-and-prospects sections | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 7. Overused AI-vocabulary words | banned | implemented | humanizer/hooks/voice_tells.py:140-157 |
| 8. Avoidance of is and are (copula avoidance) | humanizer 8 | implemented | humanizer/hooks/voice_tells.py:224; humanizer/hooks/voice_tells.py:109-110 |
| 9. Negative parallelisms and tailing negations | negative parallelism | implemented | humanizer/hooks/voice_tells.py:102-107; humanizer/hooks/voice_tells.py:111-112 |
| 10. Rule-of-three overuse | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 11. Elegant variation (synonym cycling) | skill-side | contextual-only | humanizer/SKILL.md:31; humanizer/hooks/voice_tells.py:905-936 |
| 12. False ranges | humanizer 12 | implemented | humanizer/hooks/voice_tells.py:207 |
| 13. Passive voice and subjectless fragments | S3 | implemented | humanizer/hooks/gate.py:84; humanizer/hooks/gate.py:130-137 |
| 14. Em dash overuse | em dash | implemented | humanizer/hooks/voice_tells.py:99-100 |
| 15. Overuse of boldface | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 16. Inline-header vertical lists | humanizer 16 | implemented | humanizer/hooks/voice_tells.py:203 |
| 17. Title case in headings | humanizer 17 | implemented | humanizer/hooks/voice_tells.py:204 |
| 18. Emoji decoration | humanizer 18 | implemented | humanizer/hooks/voice_tells.py:205 |
| 19. Curly quotation marks | humanizer 19 | implemented | humanizer/hooks/voice_tells.py:201 |
| 20. Collaborative communication artifacts | chatbot | implemented | humanizer/hooks/voice_tells.py:164-166 |
| 21. Knowledge-limit disclaimers and guesses | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 22. Sycophantic or servile tone | humanizer 22 | implemented | humanizer/hooks/voice_tells.py:170-174 |
| 23. Filler phrases | filler | implemented | humanizer/hooks/voice_tells.py:127-133 |
| 24. Excessive hedging | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 25. Generic positive conclusions | humanizer 25 | implemented | humanizer/hooks/voice_tells.py:176-179 |
| 26. Hyphenated word pair overuse | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 27. Persuasive authority tropes | humanizer 27 | implemented | humanizer/hooks/voice_tells.py:181-183; humanizer/hooks/voice_tells.py:114-117 |
| 28. Signposting and announcements | humanizer 28 | implemented | humanizer/hooks/voice_tells.py:185-189; humanizer/hooks/voice_tells.py:124-126 |
| 29. Fragmented headers | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 30. Writing about the previous version | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 31. Forced punchlines and dramatic fragments | skill-side | contextual-only | humanizer/SKILL.md:31 |
| 32. Rhetorical questions answered immediately | humanizer 32 | implemented | humanizer/hooks/voice_tells.py:191-193 |
| 33. Sentence-opener tics | humanizer 33 | implemented | humanizer/hooks/voice_tells.py:195-197 |
| 34. Reassurance leftovers | humanizer 34 | implemented | humanizer/hooks/voice_tells.py:199 |
| 35. Aphorism budget (the pattern-35 kicker budget) | L10-19 | implemented | humanizer/learn/voice_battery_core.py:283-342; humanizer/hooks/gate.py:170-180 |

Notes on the partial scopes the statuses carry: pattern 3 rides the S5
-ing-chain rule and the pattern-1 importance phrases only in part, so it
stays contextual-only. Pattern 13 rides the S3 passive-voice rule for its
passive half; the subjectless-fragment half stays rewrite-contract. Pattern
11 ships the chunk-grain advisory signal (`cycling_signals`), which never
fires a fail line until the owner calibrates its bands in the state file.
Pattern 35 is a budget counter, not a pattern match: `aphorism_budget_hits`
enforces the skill's own budget (at most one kicker per section, at most
three per piece), with the learned-state aphorism band as the approved
override. Pattern 15 (boldface) has only the pattern-16 list-item neighbor,
so it stays contextual-only.

## Register families outside the catalog numbering (17)

These families come from the de-personalized register and the personal-voice
hard bans. The family column is the exact `_family()` classifier output over
the embedded register; the drift check compares these names byte for byte.

| Family | Status | Evidence |
|---|---|---|
| capitalization | implemented | humanizer/hooks/voice_tells.py:128-130 |
| em dash | implemented | humanizer/hooks/voice_tells.py:131 |
| spaced double hyphen used as a dash | implemented | humanizer/hooks/voice_tells.py:100 |
| negative parallelism | implemented | humanizer/hooks/voice_tells.py:102-105 |
| the 'less about X, more about Y' contrast cliché | implemented | humanizer/hooks/voice_tells.py:106-107 |
| copula | implemented | humanizer/hooks/voice_tells.py:109-110 |
| 'not a X, but a Y' contrast construction | implemented | humanizer/hooks/voice_tells.py:111-112 |
| persuasive | implemented | humanizer/hooks/voice_tells.py:114-117 |
| blog cliché | implemented | humanizer/hooks/voice_tells.py:118-123 |
| signpost | implemented | humanizer/hooks/voice_tells.py:124-126; humanizer/hooks/voice_tells.py:163 |
| filler | implemented | humanizer/hooks/voice_tells.py:127-133 |
| reassurance | implemented | humanizer/hooks/voice_tells.py:135-138 |
| banned | implemented | humanizer/hooks/voice_tells.py:140-157 |
| resume-slop | implemented | humanizer/hooks/voice_tells.py:158-161 |
| slop | implemented | humanizer/hooks/voice_tells.py:162 |
| chatbot | implemented | humanizer/hooks/voice_tells.py:164-166 |
| voice ban | implemented | humanizer/hooks/voice_tells.py:209-213 |

## ASD-STE100 rules (6)

The gate carries six plain-language rules. Both surfaces enforce them; the
resume profile exempts bullets and labeled section lines from S1 and filters
the pattern-16 and pattern-17 formatting families
(`humanizer/hooks/gate.py:120-121`, `humanizer/hooks/gate.py:323-330`).

| Rule | Family | Status | Evidence |
|---|---|---|---|
| S1. Sentence length (no sentence over 20 words) | ASD-STE100 | implemented | humanizer/hooks/gate.py:79; humanizer/hooks/gate.py:122-124 |
| S2. Paragraph length (no paragraph over 3 sentences) | ASD-STE100 | implemented | humanizer/hooks/gate.py:80; humanizer/hooks/gate.py:110-113 |
| S3. Passive voice | ASD-STE100 | implemented | humanizer/hooks/gate.py:84; humanizer/hooks/gate.py:130-137 |
| S4. Inflated verb chains | ASD-STE100 | implemented | humanizer/hooks/gate.py:83; humanizer/hooks/gate.py:130-137 |
| S5. -ing chains | ASD-STE100 | implemented | humanizer/hooks/gate.py:125-127 |
| S6. Approved-word discipline | ASD-STE100 | implemented | humanizer/hooks/gate.py:82; humanizer/hooks/gate.py:138-140 |

## Battery families (4)

The battery report carries 123 rows in full (117 per-text spec rows, 3 corpus
rows, 3 method rows; the suite pins the total). Four battery families touch
the coverage surface this contract tracks: the gate marker family, the
family-35 budget row, and the two band-gated advisory method rows of wave
H-C.

| Family | Status | Evidence |
|---|---|---|
| L10-1. Machine marker words | implemented | humanizer/learn/voice_battery_core.py:44-46; humanizer/hooks/gate.py:183-220 |
| L10-18. Chunk-pair divergence (the family-11 signal) | contextual-only | humanizer/hooks/voice_tells.py:905-936; humanizer/hooks/gate.py:280-287 |
| L10-19. Aphorism shapes against the budget (the family-35 counter) | implemented | humanizer/learn/voice_battery_core.py:283-342; humanizer/hooks/gate.py:170-180 |
| L10-20. Compression profile | contextual-only | humanizer/learn/voice_battery_core.py:205-225; humanizer/hooks/gate.py:276-289 |

L10-18 and L10-20 stay contextual-only because both are band-gated advisory
fields: absent learned bands mean no output and no fail line, so no
mechanical rule can fire for them today. The battery's other 119 rows are
report-only measures with their own spec pins in
`tests/humanizer/test_voice_battery.py`; they measure, they never gate.

## Linguist advisory entries (8, issue #249, 1.20.0)

Eight bench-proven measurements promoted to advisory by the FP bench of
2026-12-17 (contrast sets: MAGE apache-2.0 + HC3 cc-by-sa-4.0, licenses
verified via the Hugging Face API 2026-12-17; RAID MIT recorded as the
alternative). Band = the chosen band, the pooled human pool's nearest-rank
b99 (bench-exact values in parentheses where the promote table rounds).
FP = firing human docs over evaluable human docs; separation = contrast
rate over human FP rate. Support: CI = Wilson-95-supported; point = point
estimate only (small human-fire counts; Wilson CIs cross 2 percent - grow
the human pool before any gate talk). All rows are advisory ONLY; they ride
the additive `advisory_measures` JSON key in `hooks/gate_measures.py`
(user-words lines, one per fired row) and never gate.

Promotion law: a measure moves from advisory to gate only after a
re-measured FP rate on a grown owner pool plus a fresh AI contrast set,
recorded beside the choice. None of the eight rows may gate today.

| Measure | Band (fire rule) | Bench-exact | FP | Separation | Support | Floor |
|---|---|---|---|---|---|---|
| Pointer openers | above 33.3 /100 sentences + 3+-run guard | 33.333 | 0.58% | 16.4 | CI-supported | sentences >= 1 |
| Opener monotony | same-opener run > 4 | 4 | 0.91% | 3.7 | point | >= 3 sentences |
| Stock-phrase reuse | above 22.8 tripled 4-grams /1000 words | 22.770 | 0.86% | 3.5 | point (band must stay b99; b95 FP 4.9%) | >= 50 words |
| Coordinator openers | above 25.0 /100 sentences | 25 | 0.29% | 3.4 | point, fragile (2 docs) | per-situation learned band ONLY, never pooled |
| Tricolon, shape-guarded | above 2.98 /1000 words | 2.976 | 0.88% | 2.5 | point | >= 30 words |
| Sentence rhythm (burstiness B) | below B = -0.636 | -0.6359 | 0.51% | 9.8 | CI-supported | >= 8 sentences |
| Epistemic-modal hedge rate | above 3.96 /100 words (45-item modal subclass of the shipped 58-item list) | 3.960 | 0.86% | 2.20 | point (supersedes the full-list hold, sep 1.94; the 13-item interpersonal subclass rejected, sep 1.27) | >= 50 words |
| Possessive of-rate | above 7.41 /100 words | 7.407 | 0.98% | 2.44 | point (share form unusable; of+abstract-head variant rejected, sep 0.97) | >= 50 words |

Combination law (measured, binding): extreme tells anti-co-occur across
contrast docs (joint true positives 0-10 vs member 83-126), so conjunction
rules zero out recall. Multi-tell advisory rows use UNION (any-signal)
rules, never conjunctions. Measured unions, all FP <= 2 percent (point
supported): opener monotony + pointer openers F1 0.2240 (+32 percent,
FP 1.63, sep 7.8); pointer openers + rhythm-B F1 0.2236 (+40 percent,
FP 1.02, sep 12.4); pointer openers + epistemic hedge F1 0.1948
(+12 percent, FP 1.46, sep 7.5). The shipped rows are single-tell; the two
opener counts share one sentence-opener scan pass.

Timing on the shipped 1.20.0 code (reference machine, CPython 3.15.2,
representative 898-word 5 KB draft, min-of-60): every measure's own slice
stays under 2 ms (the contract suite pins each one; parse 0.15, heaviest
stock-phrase 0.26, tricolon 0.22 ms) and the whole block reads about
0.6 ms p50. Disclosed: an adversarial every-sentence comma+and draft
pushes the tricolon regex pass to about 2 ms per 898 words; the shared
parse and the other seven measures stay far under their slices there.

Holds and rejects carried from the bench (do not build): nominalization
load (sep 0.12-0.64, direction inverted - register, not origin; report-only
register dial), clause-mix variety (5 percent coverage, sep 0.017),
interpersonal hedge rate (sep 1.27), hedge+certainty co-occurrence
(sep 1.83), stock-phrase precision variants (band-level no-ops). The
contrast set is 2023-24-era QA/forum/news register: the union law and the
hedge subclass split need a register-matched modern-model re-check when a
licensed corpus is available. Concept names for every row are taught in one
line each under "What each measure watches" in `commands/voice.md`
(engineering prose stays here; that file is the user surface).

## Drift law

`scripts/verify.py` enforces this file against the compiled state on every
run. The check requires: the count block above to equal the compiled totals;
exactly the 35 catalog rows, ids 1 to 35, with a status from the vocabulary
and at least one resolvable file:line pointer per row; every compiled
`humanizer N` family to have its catalog row marked implemented; every
implemented row to point into shipped plugin code and to name a compiled
family, an STE rule id, or a battery family id; the register-family names to
match the `_family()` classifier output byte for byte in both directions;
exactly S1 to S6; and exactly the four battery family ids. Removing a row,
editing a count, flipping a mirrored status, or renaming a family fails the
gate deterministically.

## Sources

The seed content is the fourteen-bar coverage walk of 2026-11-27 (the issue
#144 walk artifact), re-verified row by row against the shipped code at the
base commit. The catalog names follow the lineage the authority section
names: the upstream humanizer skill (MIT; see the PROVENANCE.md row) names
patterns 1 to 29 at its v2.5.1 vintage and patterns 30 to 31 at its
continuation vintages; patterns 32 to 35 carry the names our own register
labels and SKILL.md use. The private master skill stays the naming
authority, and attribution stays in PROVENANCE.md.

## Wave 3 register tables (1.21.0, issues #228 #229 #230)

`data/register/` ships 11 owner-granted aggregate tables (rulings
R1/R2/R3, 2026-12-17; build 2026-12-18). Each table carries `_provenance`
(ruling issue link, license line, build date, aggregate_only). Basis: the
screened corpora only (chat/interview/application screens, 2026-12-17);
synthetic sources contribute zero rows; rate rows are English-only where
the ruling set that default; rows cited from the wave-2 aggregates name
that basis in `_provenance`. The contract suite
`tests/humanizer/test_register_tables.py` enforces the aggregate-only law
and pins the table bytes (EOL-normalized sha256). Learn-side law: the
tables inform learned profiles and per-situation bands only; the gate
path never reads them (zero gate-path cost).

- chat-burst-stats.json - messages-per-turn bins + chars-per-message
  percentiles + sender-alternation reference over 521,559 docs /
  1,862,393 messages (4 human sources; the discord two-author chain is
  noted in-table).
- chat-latency-stats.json - sender-change response gaps, pooled n=413,514
  (bucket edges 5 s to 24 h) + thread-revival shares at the ruled >= 24 h
  gap; the DM row is `unavailable` (no timestamped DM source); gaps are
  message-pair rows, not sender-verified turns (caveat in-table).
- chat-disfluency-rates.json - contraction/lowercase/terminal-punct rates
  over 1,859,901 English-row messages / 26,439,379 words (540 docs
  excluded by the non-ASCII-majority rule).
- chat-conventions.json - emoji/emoticon/ellipsis/greeting/closing rates
  + per-marker hedge rows (the 19-item fixed list; the label-vs-enumeration
  note rides in-table) per 1k messages.
- interview-question-stats.json - 1,250 transcripts; 24,515 questions;
  q/turn 1.557; qtype shares; probe follow-up 0.0903 (the screened
  segmentation supersedes the wave-2 number; the cross-check trail rides
  in `_provenance`).
- interview-hedges-rates.json - the 24-item inventory + 4 uncertainty
  markers; anthropic-participants 0.6212/100 (n=946,348); annomi strata
  rows; AMI/ICSI meeting rows cited (subsample basis noted).
- verbatim-disfluency-rates.json - the verbatim-only law: AMI/ICSI spoken
  rows cited; anthropic typed rows recomputed (n=985,115); the callcenter
  divergence reference cites the CC BY-NC 4.0 line; ASR corpora excluded.
- interview-vocab-stats.json - 6 families per 1k words (usability-ease,
  usefulness, friction, affect-pos, affect-neg, time-value); annomi
  strata rows; meeting + linkedin contrast rows cited.
- resume-bullet-stats.json - 210,250 CVs (3 excluded non-ASCII-majority);
  910,113 bullets; length + quantification + first-person + opening
  rates; the screened-composition basis (header + looking_for +
  highlights) is recorded in `_provenance`.
- jd-requirement-stats.json - 141,897 JDs; length + phrasing rates +
  keyword density; learn-side reference target only (never a gate
  target).
- taxonomy-coverage.json - O*NET 31.1 + SkillSpan + TechWolf vocabulary
  (17,877 words) vs 233,578 corpus unique words; coverage 0.0575 (the
  full-corpus pass supersedes the wave-2 20% sample; both recorded);
  capped top-50 word->count rows (Brysbaert-derived-table shape).

## Psycholinguistic norm tables and rows (1.22.0, W1; issues #268 #276)

Two derived norm tables land under `data/` (owner ruling D1, 2026-12-20,
issue #268), each with a LICENSE sidecar:

- aoa-derived.json - 31,105 words, mean age of acquisition in years.
  Kuperman, Stadthagen-Gonzalez & Brysbaert 2012, Behavior Research
  Methods 44:978-990 (doi 10.3758/s13428-012-0210-4). Sidecar
  aoa-derived-LICENSE.txt.
- vad-derived.json - 13,802 words, mean valence, arousal, and dominance on
  the 1-9 scale (parallel arrays). Warriner, Kuperman & Brysbaert 2013,
  Behavior Research Methods 45:1191-1207 (doi 10.3758/s13428-012-0314-x).
  Sidecar vad-derived-LICENSE.txt.

The battery rows are report-only (zero gate coupling): L2-13 mean AoA,
L2-14 late-acquired word share (the cut is the table's upper quartile,
13.2 years, computed against the table, never a guessed threshold), L2-15
mean valence, L2-16 valence SD, L2-17 mean arousal, L2-18 mean dominance,
and L11-13 language style matching (nine style groups over the existing
60 function words; no new data). A row with no in-table token reads None,
never a seeded 0.0. The contract suite is
tests/humanizer/test_norm_tables.py (byte pins, counts, ranges, provenance).

The Loughran-McDonald list never ships (owner ruling D4, 2026-12-20,
issue #276): learn/lm_derive.py derives a user-local category table
(uncertainty, litigious, constraining, modal) from a user-fetched SRAF CSV,
and --check validates that CSV without writing. learn/lm-LICENSE.txt carries
the academic-research terms and the Loughran & McDonald 2011 citation.
Battery rows L9-17 to L9-20 read the derived table when it exists; absent,
they read unavailable with the defined note, never an error.

## W2 lexicon tables and rows (1.23.0, W2; issues #275 #276 #269)

Four derived lexicon tables land under `data/` (owner rulings D3, D4, D2,
2026-12-20), each with `_provenance` as its first key and a LICENSE sidecar.
The battery rows are report-only (zero gate coupling, fail-open):

- rm-marker-derived.json - 96 words in sensory-perceptual, spatial,
  temporal, cognitive-operations. Our word selection instantiating the
  published RM criteria (Johnson & Raye 1981; Sporer 1997; Vrij et al.
  2000; reviewed by Gancedo et al. 2021, doi 10.5093/ejpalc2021a10).
  Rows L2-19 to L2-22. Needs a measured FP bench and a separate ruling
  before any advisory use; never gates. Sidecar rm-marker-derived-LICENSE.txt.
- gamache-derived.json - the validated 52-word regulatory-focus list (27
  promotion, 25 prevention) from Gamache, McNamara, Mannor & Johnson 2015
  (AMJ 58(4):1261-1282, doi 10.5465/amj.2013.0377), read from the CC BY 4.0
  S1 Table reprint of Marszalek et al. 2023 (PLOS ONE 18(7):e0288726).
  Row L9-21 predominance. Sidecar gamache-derived-LICENSE.txt.
- attribution-verb-derived.json - 16 head verbs (65 word entries with the
  explicit inflected forms), grouped speech, mental, speech-act, manner,
  from Li, Zhao & Lou 2023 (Frontiers in Psychology 14:1137382, doi
  10.3389/fpsyg.2023.1137382), which adopts Xin & Gao 2019 and quotes
  Yamashita 1998. Row L9-22. Sidecar attribution-verb-derived-LICENSE.txt.
- lcm-derived.json - 7,477 verbs (2,794 DAV, 4,057 IAV, 626 SV) from the
  LCM dictionary of ryanboyd/autoLIB (MIT; Collins & Boyd 2025, Journal of
  Language and Social Psychology 44(3-4), doi 10.1177/0261927X251318887,
  based on Seih et al. 2017 and the General Inquirer). Rows L2-23
  propositional density (verb share) and L2-24 abstraction index
  (state-verb share). Sidecar lcm-derived-LICENSE.txt.

The eMFD word scores never ship (issue #269): the repository is GPL-3.0
and non-commercial with no separate data grant, so learn/emfd_derive.py
derives a user-local foundation table from a user-fetched emfd_scoring.csv
(with --check and the full source sha256 printed in both modes), and
learn/emfd-LICENSE.txt carries the terms plus the Hopp et al. 2020
citation (Behavior Research Methods, doi 10.3758/s13428-020-01433-0).
Rows L9-23 to L9-27 (the five foundation proportions) read that table
when it exists; absent, they read unavailable with the defined note,
never an error. The eMFDscore code stays excluded unconditionally.

The contract suite tests/humanizer/test_norm_tables.py covers the six
shipped tables (counts, parallel arrays, label vocabularies or value
ranges, provenance shape, byte pins, sidecars) and the two never-shipped
word lists.

## FP bench for the W1/W2 rows (W3, issue #277) - no promotions

The W3 bench measures 14 candidate measures across 16 printed row blocks on
the repository's own shipped proxy fixtures only (no new corpus, no network;
run 2026-12-23, script and verbatim output in
`references/humanizer/fp_bench_w3.py` and `references/humanizer/fp-bench-w3.md`).
Human side (non-AI-register proxy fixtures; the label provenance is
proxy-only, no fixture is verified human authorship):
`tests/humanizer/fixtures/sitefactory_p18.json` (a parity/template fixture:
the candidate text plus three 10-13-word toy sample texts, not recorded
human-written documents) and the shipped clean fixture
`tests/fixtures/voice/clean/clean-notes.md` (5 docs, 200 words). AI side: the
labeled synthetic AI-register exemplars in `humanizer/learn/voice_brief.py`
(COUNTEREXAMPLES), `humanizer/hooks/voice_tells.py` (EXEMPLARS), and
`tests/fixtures/voice/tells/tell-sample.md` (25 docs, 451 words). The 11
`data/register/` tables are aggregate-only by their own law and contribute
zero documents; the battery goldens are a seeded random-word corpus with no
human or AI-register label and sit on neither side.

Promotion rule, exactly as implemented in the bench script's `_reason`: a row
promotes only when (1) the human side clears the 10-doc margin floor (`hn <
10` blocks the row), (2) the human Wilson-95 upper bound is at most 0.15, and
(3) the AI-side Wilson-95 lower bound clears the human upper bound. The
delta-direction check (separation read in one consistent direction) is part
of the rule as the build brief describes it; the script does not evaluate it
mechanically (the direction is reported from the raw medians), and with the
human flag rate pinned at 0 the separation ratio is undefined on every row.
Threshold = the pooled human nearest-rank b99 (#249's band law). Structural
fact: for n human docs below 100 the nearest-rank b99 band is the human
maximum, so the human-side flag rate is exactly 0 by construction (at n = 100
the band is the 99th of 100 values, so at most one doc can flag); separation
must be carried by the AI-side Wilson bound, never by a human-side signal.
Raw row statistics are computed with the shipped table loaders; every
document is far under the battery's 300-word row floor, so the floors are
recorded, never applied, and no reading here is band-grade.

| Row | n human / AI | human median | AI median | delta | b99 threshold | human rate | AI rate | promote |
|---|---|---|---|---|---|---|---|---|
| L2-13 | 5 / 25 | 4.921 | 6.091 | 1.111 | 6.008 | 0/5 (0.000) | 14/25 (0.560) | no |
| L2-14 | 5 / 25 | 0.000 | 0.000 | 0.003 | 0.030 | 0/5 (0.000) | 3/25 (0.120) | no |
| L2-15 | 5 / 25 | 5.643 | 6.000 | 0.264 | 5.910 | 0/5 (0.000) | 14/25 (0.560) | no |
| L2-16 | 5 / 25 | 0.707 | 1.002 | 0.261 | 0.955 | 0/5 (0.000) | 14/25 (0.560) | no |
| L2-17 | 5 / 25 | 3.405 | 4.364 | 0.739 | 4.119 | 0/5 (0.000) | 16/25 (0.640) | no |
| L2-18 | 5 / 25 | 5.820 | 5.715 | -0.040 | 6.395 | 0/5 (0.000) | 1/25 (0.040) | no |
| L2-19 | 5 / 25 | 0.000 | 0.000 | 6.276 | 0.000 | 0/5 (0.000) | 3/25 (0.120) | no |
| L2-20 | 5 / 25 | 0.000 | 0.000 | -5.725 | 100.000 | 0/5 (0.000) | 1/25 (0.040) | no |
| L2-21 | 5 / 25 | 0.000 | 0.000 | -15.129 | 71.429 | 0/5 (0.000) | 0/25 (0.000) | no |
| L2-22 | 5 / 25 | 0.000 | 0.000 | 3.067 | 8.197 | 0/5 (0.000) | 1/25 (0.040) | no |
| L2-23 | 5 / 25 | 0.231 | 0.214 | -0.037 | 0.311 | 0/5 (0.000) | 6/25 (0.240) | no |
| L2-24 | 5 / 24 | 0.000 | 0.000 | -0.005 | 0.333 | 0/5 (0.000) | 1/24 (0.042) | no |
| L9-21 | 0 / 2 | n/a | 1.000 | n/a | n/a | 0/0 (0.000) | 0/2 (0.000) | no |
| L9-21-prev | 5 / 25 | 0.000 | 0.000 | 0.000 | 0.000 | 0/5 (0.000) | 0/25 (0.000) | no |
| L9-21-promo | 5 / 25 | 0.000 | 0.000 | 3.818 | 0.000 | 0/5 (0.000) | 2/25 (0.080) | no |
| L9-22 | 5 / 25 | 32.787 | 0.000 | -35.236 | 100.000 | 0/5 (0.000) | 1/25 (0.040) | no |

Every row stays report-only. Reason, with the numbers: n human = 5 (one
document over 40 words, all under the 300-word row floor), so the nearest-rank
b99 threshold is the human maximum by construction, the human flag rate is
0/5 with a Wilson-95 upper bound of 0.434 - far above 0.15 - and the
separation ratio is undefined (human rate 0). L9-21 has no evaluable human
document at all (no Gamache word appears in the human fixtures). Direction
notes only: AI-side medians run higher on AoA (L2-13), valence and valence SD
(L2-15, L2-16), arousal (L2-17), and lower on attribution-verb rate (L9-22);
with n = 5 these directions are not margin-defensible and carry no promotion.

## Expanded fixture-pool bench (W3, issue #298, 2026-12-23) - four promotion candidates, none wired

The W3 bench re-ran over a runtime-only expanded labeled pool through the
new `--fixture-pool` flag (the default run is unchanged byte for byte;
script `references/humanizer/fp_bench_w3.py`, full numbers in
`references/humanizer/fp-bench-w3.md`). The pool is user-side only and
never committed: 38 human documents (14 Project Gutenberg public-domain
prose excerpts, 11 US-government public-domain pages from NPS/NWS/EPA, 1
gov.uk page under the Open Government Licence v3.0, 12 Wikipedia articles
under CC BY-SA 4.0) and 25 synthetic-AI register variants authored for this
build ("synthetic, generated by agent build 2026-12-23"). The manifest
format is documented in `references/humanizer/fixture-pool.md`; per-file
provenance (source, license, fetched date, sha256) is printed by the run
and lives beside the corpus, not in the repository.

Bench set: 40 human docs (33,390 battery words; the two shipped non-toy
docs plus the pool - the three 10-13-word toy samples are dropped from
this run, the shipped fixture file is unchanged) against 50 AI docs (5,100
battery words; the shipped exemplars plus the 25 authored variants). The
promotion pass applies the recorded rule (10-doc margin floor, human
Wilson-95 upper at most 0.15, AI Wilson-95 lower above the human upper)
plus the delta-direction check. The human flag rate remains 0 by
construction (nearest-rank b99 is the maximum for n < 100) with a human
Wilson-95 upper bound of 0.088 at n = 40 (0.121 for L9-21 at n = 28). Four
rows pass on paper and stay CANDIDATES only: L2-15 valence mean, L2-17
arousal mean, L2-18 dominance mean, L9-21-promo promotion-word rate. The
advisory key lives in `hooks/gate.py`; wiring is a hooks change outside
issue #298 and needs the owner's separate ruling. Every other row keeps
its no disposition.

| Row | n human / AI | human median | AI median | delta | b99 threshold | human rate | AI rate | direction | promote |
|---|---|---|---|---|---|---|---|---|---|
| L2-13 | 40 / 50 | 5.868 | 6.596 | 0.527 | 9.038 | 0/40 (0.000) | 0/50 (0.000) | pass | no |
| L2-14 | 40 / 50 | 0.011 | 0.000 | -0.005 | 0.129 | 0/40 (0.000) | 0/50 (0.000) | fail | no |
| L2-15 | 40 / 50 | 5.730 | 5.942 | 0.205 | 6.023 | 0/40 (0.000) | 16/50 (0.320) | pass | candidate |
| L2-16 | 40 / 50 | 1.042 | 0.954 | -0.113 | 1.400 | 0/40 (0.000) | 3/50 (0.060) | fail | no |
| L2-17 | 40 / 50 | 4.013 | 4.059 | 0.170 | 4.381 | 0/40 (0.000) | 11/50 (0.220) | pass | candidate |
| L2-18 | 40 / 50 | 5.491 | 5.870 | 0.277 | 5.852 | 0/40 (0.000) | 28/50 (0.560) | pass | candidate |
| L2-19 | 40 / 50 | 1.085 | 0.000 | 1.947 | 10.215 | 0/40 (0.000) | 5/50 (0.100) | pass | no |
| L2-20 | 40 / 50 | 7.456 | 0.000 | 3.451 | 18.494 | 0/40 (0.000) | 8/50 (0.160) | pass | no |
| L2-21 | 40 / 50 | 10.235 | 0.000 | -4.876 | 71.429 | 0/40 (0.000) | 0/50 (0.000) | fail | no |
| L2-22 | 40 / 50 | 1.085 | 0.000 | 0.682 | 14.538 | 0/40 (0.000) | 1/50 (0.020) | pass | no |
| L2-23 | 40 / 50 | 0.196 | 0.234 | 0.036 | 0.311 | 0/40 (0.000) | 8/50 (0.160) | pass | no |
| L2-24 | 40 / 49 | 0.115 | 0.118 | -0.007 | 0.287 | 0/40 (0.000) | 4/49 (0.082) | fail | no |
| L9-21 | 28 / 22 | 0.000 | 0.000 | 0.085 | 1.000 | 0/28 (0.000) | 0/22 (0.000) | pass | no |
| L9-21-prev | 40 / 50 | 0.907 | 0.000 | -2.213 | 47.493 | 0/40 (0.000) | 0/50 (0.000) | fail | no |
| L9-21-promo | 40 / 50 | 0.000 | 0.000 | 3.048 | 5.659 | 0/40 (0.000) | 9/50 (0.180) | pass | candidate |
| L9-22 | 40 / 50 | 3.272 | 0.000 | -0.723 | 32.787 | 0/40 (0.000) | 2/50 (0.040) | fail | no |

## W3 opt-in parse tools and rows (1.24.0, W3; issues #271 #272)

Two opt-in tools read the dependency parse offline (spaCy plus a model are
user-side installs; the hot path stays stdlib-only and the gate imports
nothing new). Both write their row values into the user-local parse table
(`learned/parse-derived.json`, keyed by the sha256 of the battery tokens),
which `learn/voice_battery.py` reads as report rows; absent file or absent
key reads unavailable, never an error.

- learn/voice_deepsyntax.py - rows L4-17 mean dependency distance, L4-18
  dependency-tree depth, L4-19 clause-embedding depth (issue #271). spaCy
  (MIT) and TextDescriptives (Apache-2.0) are dependencies, never vendored;
  no TAASSC code or data is used (CC BY-NC-SA, excluded). The parse-tree
  entropy stretch row is skipped on purpose (a second tree pass for a
  report-only number).
- learn/voice_cohesion.py - rows L5-11 entity-grid coherence index, L5-12
  adjacent-sentence shared-entity adjacency, L5-13 referential density,
  L5-14 ambiguous-pronoun rate (issue #272). Entity grid after Barzilay &
  Lapata 2008 (Computational Linguistics 34(1):1-34), Centering Theory
  after Grosz, Joshi & Weinstein 1995 and Poesio et al. 2004; the graph
  math is stdlib dicts and sets (networkx not used). No TAACO code or data
  (CC BY-NC-SA, excluded); no embedding cosine (LM tier, #270).
- data/causal-lexicon-derived.json - our selection instantiating the causal
  categories of Halliday & Hasan 1976, Sanders, Spooren & Noordman 1992,
  Kintsch 1998, Trabasso & Sperry 1985, and Wolff 2003: 71 words (10 causal
  connectives, 61 causative verb forms), sidecar
  causal-lexicon-derived-LICENSE.txt. Battery row L5-15 causal-relation
  density (stdlib token lookup, report-only). Contract pins in
  tests/humanizer/test_norm_tables.py.

All eight new rows are report-only (zero gate coupling, fail-open) and carry
the same reading as W2: report-only rows do not bump the battery measure-set
version (BATTERY_VERSION stays 1.3.0; #274 carries no rule for a bump and W1
and W2 added rows without one). The parse-tool contracts live in
tests/humanizer/test_parse_tools.py.

## W4 opt-in surprisal tool and rows (1.25.0, W4; issue #270)

`learn/voice_surprisal.py` scores per-token surprisal offline with a local
causal LM and writes six report-only battery rows into the user-local parse
table (`learned/parse-derived.json`, the W3 channel: absent file or absent
key reads unavailable, never an error). Rows: L10-21 mean surprisal in bits,
L10-22 surprisal variance, L10-23 UID deviation rate, L10-24 contour trend,
L10-25 contour peak position, L10-26 contour burstiness. The formulas sit in
the tool docstring and `PROVENANCE.md`; UID after Jaeger 2010 (Cognitive
Science 34(4):680-722) and Levy & Jaeger 2007 (NIPS 19), burstiness after
Goh & Barabasi 2008 (EPL 81:48002). All six rows sit on the battery word
unit: tokenizer-token surprisals aggregate into the containing battery word
through the tokenizer's offset mapping, and the 300-word floors stay
word-based. L10-23 is an OWNED OPERATIONALIZATION: Jaeger 2010 and Levy &
Jaeger 2007 motivate the equal-information principle, not our formula.

Tier: opt-in offline batch, report-only. Never gate, never advisory: no row
of this family is on the gate path, and promotion would need its own
measured FP bench plus a separate ruling.

Backend constraint (binding): local causal LM only, through the MIT
minicons wrapper over transformers + torch (user-side installs, never
vendored; `VOICE_SURPRISAL_MODEL` names the model, default `gpt2`). Zero
cloud-LM scoring (the Claude API has no logprobs; see #267), zero network at
run time: `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` are hard-set to 1
before the model load, so a model that is
not already on the machine fails open with one install hint and exit 0.
Absent extra behaves identically (one hint, exit 0, no table and no cache
write).

Latency note (offline tool, never on the hot path): measured on this
machine (CPython 3.11.15). Absent-extra paths 40.4 ms (surprisal), 39.9 ms
(deep-syntax), 51.5 ms (cohesion, after the 1.25.1 lazy-probe fix), each
end-to-end including the interpreter start. Live-LM path (1.25.2, gpt2-124
M on CPU, 1,540 words = 1,761 tokens = two context windows): cold score
2.69 s including the model load warm-up, warm second pass 0.98 s, a
400-word text 0.24 s, about 0.6 ms per token. With the extras installed
the live parse costs measure 2.22 s (voice_deepsyntax) and 1.79 s
(voice_cohesion) end-to-end, model load included. The pure contour math
reads 0.34 ms per 500 values. None of this touches the gate hot path.
The gate imports nothing new: `grep -n voice_surprisal humanizer/hooks/*.py
humanizer/learn/voice_battery_core.py` is empty.

Cache: `learned/surprisal-cache.json`, digest-keyed (sha256 of the model
name, the raw-text sha256, and the snapshot digest), rows carry the model
name, the raw-text sha256, the snapshot id beside its sha256, and the six
measures only, never text; bounded to the most recent 200 documents. The
contract suite is `tests/humanizer/test_surprisal_tool.py`.

## Signal-B family diagnostic (1.25.3, issue #301)

`learn/acceptance_check.py` gains ONE report-only Signal-B family diagnostic
reading the offline surprisal artifacts (`learned/surprisal-cache.json`,
written by `learn/voice_surprisal.py`): mean surprisal L10-21 in base-two
bits. It is an offline diagnostic only: never gate, never advisory, zero
coupling into `gate.py` or any enforce path, and it adds no advisory row.

| Signal | Reading | Evidence | Tier |
|---|---|---|---|
| Signal-B mean surprisal (L10-21) | Mean base-two surprisal in bits from a schema-verified local-run identity cache row (consistency-checked, not origin-proven) | humanizer/learn/acceptance_check.py:336; humanizer/learn/voice_surprisal.py:78 | diagnostic-only (offline, report-only, fail-open) |

Why mean surprisal over the other fixture rows: mean surprisal is the direct
mean of the local causal LM's negated base-two log-probabilities (positive
by construction) and carries no owned formula; the UID deviation rate
(L10-23) is an owned operationalization and contour burstiness (L10-26) is
a scale-dependent variance/mean ratio.

Backend constraint (#267 local-LM posture, binding): the diagnostic is
meaningful only when the artifacts came from a local LM run (the Claude API
exposes no logprobs). A cache row is accepted only with schema-verified
local-run identity fields: a non-empty model name and snapshot id with
`snapshot_sha256 == sha256(snapshot_id)` (consistency-checked, not
origin-proven) and a finite positive L10-21. Absent,
unreadable-or-corrupt, mismatched-model, ambiguous, or foreign artifacts are
omitted with distinct reason strings beside the row (`surprisal_diagnostic`
status `omitted` in JSON; `mean_surprisal=omitted (...)` in plain output),
never an error and never a seeded 0.0; unusable rows omit without raising
and values below the three-decimal precision floor omit instead of reading
0.0. The contract suite is `tests/humanizer/test_signal_b_diagnostic.py`.
