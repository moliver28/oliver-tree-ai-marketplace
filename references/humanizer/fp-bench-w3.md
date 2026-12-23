# W3 FP bench - W1/W2 candidate rows (wave 3, issue #277)

Bench run 2026-12-23 on the shipped labeled fixtures only (no new corpus, no
network). Script: `references/humanizer/fp_bench_w3.py`; raw run output:
`references/humanizer/fp-bench-w3.out.txt`. Interpreter
`/Users/moliver/.local/bin/python3.11`, env without the learned-state overrides.

Labels and sources (proxy-only: no fixture is verified human authorship):

- Human side (non-AI-register proxy fixtures):
  `tests/humanizer/fixtures/sitefactory_p18.json` (candidate text plus its
  three 10-13-word toy sample texts; a parity/template fixture, not recorded
  human-written documents) and `tests/fixtures/voice/clean/clean-notes.md`
  (the shipped clean fixture).
- AI side: the fixed labeled synthetic AI-register counterexamples in
  `humanizer/learn/voice_brief.py` (COUNTEREXAMPLES), the AI-tell register
  exemplars in `humanizer/hooks/voice_tells.py` (EXEMPLARS), and
  `tests/fixtures/voice/tells/tell-sample.md`.
- Not usable as bench text: the 11 `data/register/` tables are aggregate-only
  by their own law (no document text), so they contribute zero documents; the
  battery goldens are a seeded random-word synthetic corpus with no human or
  AI-register label, so they sit on neither side.

Method: per candidate row, the raw statistic is computed with the shipped
table loaders and statistic helpers, ignoring the battery's word floors (every
doc here is far under them; the floor is recorded per row). The candidate
threshold is the pooled human nearest-rank b99 (the #249 band law).

Promotion rule, exactly as implemented in the script's `_reason`: a row
promotes only when (1) the human side clears the 10-doc margin floor (`hn <
10` blocks the row), (2) the human Wilson-95 upper bound is at most 0.15, and
(3) the AI-side Wilson-95 lower bound clears the human upper bound. The
delta-direction check (separation read in one consistent direction) is part
of the rule as the build brief describes it; the default run reports the
direction from the raw medians and does not evaluate it mechanically, while
the pool run (`--fixture-pool`) evaluates it mechanically and a `fail`
blocks promotion; with the human flag rate pinned at 0 the separation ratio
is undefined on every row.

Structural fact: the nearest-rank b99 threshold is the human maximum for n
human docs below 100 (at n = 100 it is the 99th of 100 values, so at most one
doc can flag), so the human-side flag rate is exactly 0 by construction at
this bench's n = 5. Separation can only be carried by the AI-side Wilson
lower bound; the human-side rate carries no signal here. No row clears the
rule.

## Bench set

```
BENCH SET
  human docs: 5 (200 words)
    sitefactory_p18.candidate     122 words
    sitefactory_p18.sample1        13 words
    sitefactory_p18.sample2        10 words
    sitefactory_p18.sample3        13 words
    voice-clean-notes              42 words
  AI docs: 25 (451 words)
    voice_brief.counterexample1    30 words
    voice_brief.counterexample2    32 words
    voice_tells.exemplar01         14 words
    voice_tells.exemplar02         17 words
    voice_tells.exemplar03         13 words
    voice_tells.exemplar04         19 words
    voice_tells.exemplar05         14 words
    voice_tells.exemplar06         16 words
    voice_tells.exemplar07         16 words
    voice_tells.exemplar08         13 words
    voice_tells.exemplar09         14 words
    voice_tells.exemplar10         15 words
    voice_tells.exemplar11         15 words
    voice_tells.exemplar12         12 words
    voice_tells.exemplar13         19 words
    voice_tells.exemplar14         14 words
    voice_tells.exemplar15         15 words
    voice_tells.exemplar16         15 words
    voice_tells.exemplar17         20 words
    voice_tells.exemplar18         22 words
    voice_tells.exemplar19         17 words
    voice_tells.exemplar20         16 words
    voice_tells.exemplar21         17 words
    voice_tells.exemplar22         16 words
    voice-tell-sample              40 words
  not usable as text: data/register/ (11 aggregate-only tables, 0 docs);
                      battery goldens (seeded random-word corpus, no label)
```

## Per-row numbers (verbatim run output)

```
L2-13  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=4.921 mean=4.895 min=4.179 max=6.008
  AI   : median=6.091 mean=6.006 min=4.603 max=7.283
  delta (AI mean - human mean) = 1.111
  candidate threshold (human b99, fire above) = 6.008
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 14/25 = 0.560 [Wilson 0.371..0.733]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-14  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=0.000 mean=0.006 min=0.000 max=0.030
  AI   : median=0.000 mean=0.009 min=0.000 max=0.091
  delta (AI mean - human mean) = 0.003
  candidate threshold (human b99, fire above) = 0.030
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 3/25 = 0.120 [Wilson 0.042..0.300]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-15  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=5.643 mean=5.614 min=5.237 max=5.910
  AI   : median=6.000 mean=5.878 min=4.230 max=7.040
  delta (AI mean - human mean) = 0.264
  candidate threshold (human b99, fire above) = 5.910
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 14/25 = 0.560 [Wilson 0.371..0.733]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-16  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=0.707 mean=0.727 min=0.468 max=0.955
  AI   : median=1.002 mean=0.988 min=0.492 max=1.888
  delta (AI mean - human mean) = 0.261
  candidate threshold (human b99, fire above) = 0.955
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 14/25 = 0.560 [Wilson 0.371..0.733]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-17  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=3.405 mean=3.542 min=3.237 max=4.119
  AI   : median=4.364 mean=4.281 min=3.513 max=4.934
  delta (AI mean - human mean) = 0.739
  candidate threshold (human b99, fire above) = 4.119
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 16/25 = 0.640 [Wilson 0.445..0.798]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-18  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=5.820 mean=5.751 min=5.323 max=6.395
  AI   : median=5.715 mean=5.711 min=4.390 max=6.614
  delta (AI mean - human mean) = -0.040
  candidate threshold (human b99, fire above) = 6.395
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 1/25 = 0.040 [Wilson 0.007..0.195]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-19  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=0.000 mean=0.000 min=0.000 max=0.000
  AI   : median=0.000 mean=6.276 min=0.000 max=58.824
  delta (AI mean - human mean) = 6.276
  candidate threshold (human b99, fire above) = 0.000
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 3/25 = 0.120 [Wilson 0.042..0.300]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-20  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=0.000 mean=21.639 min=0.000 max=100.000
  AI   : median=0.000 mean=15.915 min=0.000 max=133.333
  delta (AI mean - human mean) = -5.725
  candidate threshold (human b99, fire above) = 100.000
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 1/25 = 0.040 [Wilson 0.007..0.195]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-21  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=0.000 mean=20.843 min=0.000 max=71.429
  AI   : median=0.000 mean=5.714 min=0.000 max=71.429
  delta (AI mean - human mean) = -15.129
  candidate threshold (human b99, fire above) = 71.429
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 0/25 = 0.000 [Wilson 0.000..0.133]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-22  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=0.000 mean=1.639 min=0.000 max=8.197
  AI   : median=0.000 mean=4.706 min=0.000 max=117.647
  delta (AI mean - human mean) = 3.067
  candidate threshold (human b99, fire above) = 8.197
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 1/25 = 0.040 [Wilson 0.007..0.195]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-23  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=0.231 mean=0.257 min=0.200 max=0.311
  AI   : median=0.214 mean=0.219 min=0.000 max=0.364
  delta (AI mean - human mean) = -0.037
  candidate threshold (human b99, fire above) = 0.311
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 6/25 = 0.240 [Wilson 0.115..0.434]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L2-24  (SPEC floor words=300)
  n human=5 n AI=24
  human: median=0.000 mean=0.077 min=0.000 max=0.333
  AI   : median=0.000 mean=0.072 min=0.000 max=0.400
  delta (AI mean - human mean) = -0.005
  candidate threshold (human b99, fire above) = 0.333
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 1/24 = 0.042 [Wilson 0.007..0.202]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L9-21  (SPEC floor words=300)
  n human=0 n AI=2
  human: median=n/a mean=n/a min=n/a max=n/a
  AI   : median=1.000 mean=1.000 min=1.000 max=1.000
  delta (AI mean - human mean) = n/a
  candidate threshold (human b99, fire above) = n/a
  flag rate at threshold: human 0/0 = 0.000 [Wilson 0.000..1.000]  AI 0/2 = 0.000 [Wilson 0.000..0.658]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: one side has no evaluable doc

L9-21-prev  (SPEC floor words=None)
  n human=5 n AI=25
  human: median=0.000 mean=0.000 min=0.000 max=0.000
  AI   : median=0.000 mean=0.000 min=0.000 max=0.000
  delta (AI mean - human mean) = 0.000
  candidate threshold (human b99, fire above) = 0.000
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 0/25 = 0.000 [Wilson 0.000..0.133]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L9-21-promo  (SPEC floor words=None)
  n human=5 n AI=25
  human: median=0.000 mean=0.000 min=0.000 max=0.000
  AI   : median=0.000 mean=3.818 min=0.000 max=50.000
  delta (AI mean - human mean) = 3.818
  candidate threshold (human b99, fire above) = 0.000
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 2/25 = 0.080 [Wilson 0.022..0.250]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15

L9-22  (SPEC floor words=300)
  n human=5 n AI=25
  human: median=32.787 mean=41.942 min=0.000 max=100.000
  AI   : median=0.000 mean=6.706 min=0.000 max=117.647
  delta (AI mean - human mean) = -35.236
  candidate threshold (human b99, fire above) = 100.000
  flag rate at threshold: human 0/5 = 0.000 [Wilson 0.000..0.434]  AI 1/25 = 0.040 [Wilson 0.007..0.195]
  separation (AI rate / human rate) = undefined (human rate 0)
  promote = no: n human=5 is below the 10-doc margin floor; Wilson upper 0.434 exceeds 0.15
```

## Expanded labeled pool re-run (issue #298, 2026-12-23)

The pool run extends both labeled sides at run time through the new
`--fixture-pool` flag; the default run above is unchanged byte for byte.
Pool (runtime-only, user-side fixtures area, never committed): 38 human
documents - 14 Project Gutenberg public-domain prose excerpts, 11
US-government public-domain pages (NPS, NWS, EPA), 1 gov.uk page under the
Open Government Licence v3.0, 12 Wikipedia articles under CC BY-SA 4.0 -
and 25 newly authored synthetic-AI register variants (provenance
"synthetic, generated by agent build 2026-12-23"). Every file is at least
120 words (the window target is 900; the smallest is 168) and is verified
against its recorded sha256. The three 10-13-word toy samples are dropped
from this run's distributions; the shipped fixture file stays unchanged.
Per-file provenance (source, license, fetch date, sha256) is printed by the
run; the manifest format is documented in
`references/humanizer/fixture-pool.md`. The manifest document contents and
shas stay user-side; the real source URLs are committed in
`fetch_fixture_pool.py` by design for reproducibility. Reruns are
conservative: a target whose sha256 matches the manifest is skipped without
network, a mismatched existing target aborts instead of overwriting, and a
byte-identical synthetic rerun keeps its prior build dates (live refetch,
upstream drift and cross-day rerun remain UNVERIFIED; offline tests only).

Bench set in this run: 40 human docs (33,390 battery words) and 50 AI docs
(5,100 battery words) - the shipped non-toy sets plus the pool. The
promotion pass now also evaluates the rule's delta-direction check (on a
fire-above band, a row whose AI mean sits below its human mean cannot
promote). The human flag rate is still 0 by construction (nearest-rank b99
is the maximum for n < 100), but the human Wilson-95 upper bound is now
0.088 at n = 40 (0.121 for L9-21 at n = 28), below 0.15, so the AI-side
bound and the direction check decide. Four rows pass the recorded rule on
paper: L2-15 (valence mean), L2-17 (arousal mean), L2-18 (dominance mean),
and L9-21-promo (promotion-word rate). They remain advisory CANDIDATES,
not wired dispositions: the advisory key lives in `humanizer/hooks/gate.py`,
this issue forbids hooks changes, and promotion needs the owner's separate
ruling. Every other row keeps its no disposition (AI-side bound not
cleared, inverted direction, or no evaluable document).

Per-row numbers (verbatim run output; the run's BENCH SET document list and
the per-file provenance report are omitted here because the provenance
report carries the user-side sha256 values):

```
PER ROW (raw statistics; battery word floors not applied)

L2-13  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=5.868 mean=5.896 min=4.969 max=9.038
  AI   : median=6.596 mean=6.423 min=4.603 max=7.302
  delta (AI mean - human mean) = 0.527
  candidate threshold (human b99, fire above) = 9.038
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 0/50 = 0.000 [Wilson 0.000..0.071]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: AI Wilson lower bound 0.000 does not clear the human upper 0.088

L2-14  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=0.011 mean=0.016 min=0.000 max=0.129
  AI   : median=0.000 mean=0.012 min=0.000 max=0.091
  delta (AI mean - human mean) = -0.005
  candidate threshold (human b99, fire above) = 0.129
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 0/50 = 0.000 [Wilson 0.000..0.071]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = fail
  promote = no: AI Wilson lower bound 0.000 does not clear the human upper 0.088

L2-15  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=5.730 mean=5.696 min=4.920 max=6.023
  AI   : median=5.942 mean=5.901 min=4.230 max=7.040
  delta (AI mean - human mean) = 0.205
  candidate threshold (human b99, fire above) = 6.023
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 16/50 = 0.320 [Wilson 0.208..0.458]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: rule passes on paper; still needs the owner's separate ruling

L2-16  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=1.042 mean=1.065 min=0.759 max=1.400
  AI   : median=0.954 mean=0.952 min=0.492 max=1.888
  delta (AI mean - human mean) = -0.113
  candidate threshold (human b99, fire above) = 1.400
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 3/50 = 0.060 [Wilson 0.021..0.162]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = fail
  promote = no: AI Wilson lower bound 0.021 does not clear the human upper 0.088

L2-17  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=4.013 mean=3.981 min=3.475 max=4.381
  AI   : median=4.059 mean=4.151 min=3.513 max=4.934
  delta (AI mean - human mean) = 0.170
  candidate threshold (human b99, fire above) = 4.381
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 11/50 = 0.220 [Wilson 0.128..0.352]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: rule passes on paper; still needs the owner's separate ruling

L2-18  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=5.491 mean=5.525 min=5.155 max=5.852
  AI   : median=5.870 mean=5.803 min=4.390 max=6.614
  delta (AI mean - human mean) = 0.277
  candidate threshold (human b99, fire above) = 5.852
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 28/50 = 0.560 [Wilson 0.423..0.688]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: rule passes on paper; still needs the owner's separate ruling

L2-19  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=1.085 mean=2.264 min=0.000 max=10.215
  AI   : median=0.000 mean=4.211 min=0.000 max=58.824
  delta (AI mean - human mean) = 1.947
  candidate threshold (human b99, fire above) = 10.215
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 5/50 = 0.100 [Wilson 0.043..0.214]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: AI Wilson lower bound 0.043 does not clear the human upper 0.088

L2-20  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=7.456 mean=8.065 min=0.000 max=18.494
  AI   : median=0.000 mean=11.516 min=0.000 max=133.333
  delta (AI mean - human mean) = 3.451
  candidate threshold (human b99, fire above) = 18.494
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 8/50 = 0.160 [Wilson 0.083..0.285]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: AI Wilson lower bound 0.083 does not clear the human upper 0.088

L2-21  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=10.235 mean=12.608 min=0.000 max=71.429
  AI   : median=0.000 mean=7.733 min=0.000 max=71.429
  delta (AI mean - human mean) = -4.876
  candidate threshold (human b99, fire above) = 71.429
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 0/50 = 0.000 [Wilson 0.000..0.071]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = fail
  promote = no: AI Wilson lower bound 0.000 does not clear the human upper 0.088

L2-22  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=1.085 mean=2.311 min=0.000 max=14.538
  AI   : median=0.000 mean=2.993 min=0.000 max=117.647
  delta (AI mean - human mean) = 0.682
  candidate threshold (human b99, fire above) = 14.538
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 1/50 = 0.020 [Wilson 0.004..0.105]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: AI Wilson lower bound 0.004 does not clear the human upper 0.088

L2-23  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=0.196 mean=0.201 min=0.009 max=0.311
  AI   : median=0.234 mean=0.237 min=0.000 max=0.364
  delta (AI mean - human mean) = 0.036
  candidate threshold (human b99, fire above) = 0.311
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 8/50 = 0.160 [Wilson 0.083..0.285]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: AI Wilson lower bound 0.083 does not clear the human upper 0.088

L2-24  (SPEC floor words=300)
  n human=40 n AI=49
  human: median=0.115 mean=0.112 min=0.000 max=0.287
  AI   : median=0.118 mean=0.105 min=0.000 max=0.400
  delta (AI mean - human mean) = -0.007
  candidate threshold (human b99, fire above) = 0.287
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 4/49 = 0.082 [Wilson 0.032..0.192]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = fail
  promote = no: AI Wilson lower bound 0.032 does not clear the human upper 0.088

L9-21  (SPEC floor words=300)
  n human=28 n AI=22
  human: median=0.000 mean=-0.103 min=-1.000 max=1.000
  AI   : median=0.000 mean=-0.018 min=-1.000 max=1.000
  delta (AI mean - human mean) = 0.085
  candidate threshold (human b99, fire above) = 1.000
  flag rate at threshold: human 0/28 = 0.000 [Wilson 0.000..0.121]  AI 0/22 = 0.000 [Wilson 0.000..0.149]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: AI Wilson lower bound 0.000 does not clear the human upper 0.121

L9-21-prev  (SPEC floor words=None)
  n human=40 n AI=50
  human: median=0.907 mean=4.659 min=0.000 max=47.493
  AI   : median=0.000 mean=2.446 min=0.000 max=20.833
  delta (AI mean - human mean) = -2.213
  candidate threshold (human b99, fire above) = 47.493
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 0/50 = 0.000 [Wilson 0.000..0.071]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = fail
  promote = no: AI Wilson lower bound 0.000 does not clear the human upper 0.088

L9-21-promo  (SPEC floor words=None)
  n human=40 n AI=50
  human: median=0.000 mean=0.936 min=0.000 max=5.659
  AI   : median=0.000 mean=3.984 min=0.000 max=50.000
  delta (AI mean - human mean) = 3.048
  candidate threshold (human b99, fire above) = 5.659
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 9/50 = 0.180 [Wilson 0.098..0.308]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = pass
  promote = no: rule passes on paper; still needs the owner's separate ruling

L9-22  (SPEC floor words=300)
  n human=40 n AI=50
  human: median=3.272 mean=5.561 min=0.000 max=32.787
  AI   : median=0.000 mean=4.839 min=0.000 max=117.647
  delta (AI mean - human mean) = -0.723
  candidate threshold (human b99, fire above) = 32.787
  flag rate at threshold: human 0/40 = 0.000 [Wilson 0.000..0.088]  AI 2/50 = 0.040 [Wilson 0.011..0.135]
  separation (AI rate / human rate) = undefined (human rate 0)
  direction check (AI mean above human mean, fire-above band) = fail
  promote = no: AI Wilson lower bound 0.011 does not clear the human upper 0.088
```
