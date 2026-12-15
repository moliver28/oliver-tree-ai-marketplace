# Reference corpora and data tables

This file documents every reference corpus and data table the plugins analyze
against, its role, and the rules for using it. AGENTS.md carries the short
index; this file carries the detail. Update it whenever a source is added,
removed, or re-ruled.

## Default human voice source — `C:/Users/moliv/Downloads/Writing Style References/`

Role: the humanizer's default voice. Owner ruling 2026-12-10: this corpus is
not optional; every default-style derivation and default-voice measurement runs
against it. The shipped default style uses aggregate statistics only — no text
from this corpus ships, no per-document text leaves the corpus folder except
into the scratch extraction area below.

Contents (verified 2026-12-10):

- `Op Eds/` — 9 PDFs (FT, The Hill). Argument-led short articles.
- `Professional Long Form/` — 29 PDFs (FT, NYT, ProPublica, Reuters, SF
  Chronicle, WaPo). Reported long-form journalism.

Extraction: text extraction runs to scratch only
(`C:/Users/moliv/uxr-scratch/voice-beta-out/`), one text file per PDF, never
into tests, fixtures, payloads, or commits. The current extraction covers 4
Professional Long Form PDFs (`texts/doc-1.txt` … `doc-4.txt`, 5,664 words);
the remaining 34 PDFs extract on demand the same way.

## LinkedIn short-form corpus — `C:/Users/moliv/uxr-scratch/li-corpus/`

Found 2026-12-10 (owner: "look through previous session"); built 2026-11-28.
Role: the analyzable LinkedIn short-form corpus — real public posts for
measuring the short-form gate methods and (provisionally) short-form
default-voice derivation. Lives in scratch; text never ships, aggregate
statistics only in anything derived from it.

Contents:

- `raw/luminati/linkedin-posts.csv` — Bright Data sample dataset, 1,000
  public LinkedIn posts (17 MB CSV; post text, engagement, author fields).
  Source: github.com/luminati-io/linkedin-posts-dataset-sample (Bright Data
  API extraction). License: no LICENSE file (default copyright); Bright
  Data dataset terms govern — lawful analysis of public data dev-side.
- `raw/tenexperts/` — 10 practitioner post collections as .md (50 posts
  parsed), B2B SaaS operators, saved public posts.
- `out/` — the previous session's screening artifacts: 916 of 936 parsed
  posts kept after a 4-layer screen (date bucket, tell families, author
  density flag, skim top-20); per-post battery-vector columns in
  `out/style_kept.csv` (sentence-length rows L4-*, variability, cycling,
  aphorism, opener tics, word/sentence counts); full run provenance in
  `out/provenance.json` (run_date 2026-11-28).

Usage rules: analysis and aggregate statistics only; no post text in
payloads, fixtures, tests, or commits; cite `out/provenance.json` for what
was dropped and why (composition limitation: 107 kept posts are under 20
words, 257 under 50 — apply a 50-word floor for measure stability and
report at real n). The corpus holds no user-vs-rewrite pairs, so
homogenization-pair (C3-5) claims on it stay synthetic-only — the corpus
gives real distributions, not paired rewrites. `learn/linkedin/` in the
humanizer remains code and
templates only. Prior ruling still applies to any NEW scraping: owner
decision required (LinkedIn terms allow no clean-corpus right).

## Data tables — license status and rulings

- Brysbaert concreteness norms (39,954 rows; C1-3): owner ruling 2026-12-10 —
  reuse approved as a derived table with provenance. Ship shape follows the
  measures-bench pattern: derived table in the payload, full source table
  stays dev-side, provenance comment names the source and this ruling.
  Source table lives dev-side under the gap-test scratch area
  (`humanizer-gap-tests/data/brysbaert/`); license remains free-to-read,
  no explicit reuse grant — covered by the ruling above.
- All other candidate tables (VADER derive-data, NRC-VAD, politeness cue
  lexicon supplement) still need an owner per-table ruling before shipping;
  scratch use is legal meanwhile.
- Politeness cue-lexicon depth (C2-1): owner ruling 2026-12-10 — depth is
  decided by measured latency, not by preference. The gate path must run
  nearly or at the perception threshold (about 100 ms). Build the deepest
  lexicon whose measured gate-path latency stays at or under that line;
  record the measurement next to the choice.

## Usage rules that apply to every corpus above

1. Aggregate statistics only in anything that ships. No corpus text in
   payloads, fixtures, tests, or commits.
2. Personal and pool text stays in place (read-only) — scripts take paths as
   arguments.
3. Every derived table carries provenance: source, ruling or license line,
   and the date.
4. New sources enter only through this file plus the AGENTS.md index line.

