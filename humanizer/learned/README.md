# learned/ - per-user artifacts (zero-LLM)

Everything in this directory is built at runtime by the learn tools or the /voice command; nothing here is a shipped payload except this README and the empty phrase sink.

The state root follows one resolution chain (`voice_tells._resolve_learned_dir`, shared with `learn/edit_learning.py`): `VOICE_LEARNED_DIR` wins. Next comes `CLAUDE_PLUGIN_DATA/learned`, the harness's persistent per-plugin data dir. A legacy plugin-dir `learned/` that already holds state keeps working, with one stderr note. A plugin update replaces the install dir, so new state lands in persistent storage; move legacy state under `CLAUDE_PLUGIN_DATA/learned` once to keep it.

- `phrases.log`: append-only, zero-LLM. After each successful /voice run, the command appends one line:
  `<date>\t<verbatim user input>`. No model tokens; a shell redirect. Ships empty: the contract is
  existence, not content. Line-capped at 200 request lines, mirroring the delivery-ledger cap
  (issue #248 H5): a `learn/distill_phrases.py` run over the cap rotates the log atomically to the
  newest lines and prints one plain line.
- `models/bge-small-en-v1.5/`: the ONNX availability-path model pair, downloaded once and
  digest-pinned (issue #248 H8). A pre-1.20.0 cache at the legacy `HERMES_HOME/state/models` path
  keeps working read-only; fresh installs land here. Warm-up (issue #248 H9): run the learn build
  once after install so the model lands before any scan needs it - with Ollama down and both
  caches absent, the first gated scan downloads inside the scan window (bounded 120 s), which
  exceeds the adapter's 8 s hook window and fail-opens once.
- `profile.json`: written by `learn/build_voice_profile.py` (sentence-length distribution, paragraph
  shape, punctuation frequencies, top content n-grams, opener histogram, passive/intensifier density,
  per-pattern hit rates against the gate patterns, the `function_words` Burrows' Delta profile:
  per-document mean + sample stddev over 60 hardcoded function words, unit per-1000-words (sample
  stddev, divide by k - 1), the reference profile for `learn/acceptance_check.py --backend delta`,
  and the 1.2.0 `battery` section: per-measure mean, sample deviation, min, max, and k over the 79
  Tier A rows, plus the pooled reference rows, the per-level holdout counts, and the rank vector).
- `profile-pca.json` / `<profile-stem>-pca.json` and `profile-covariance.json` /
  `<profile-stem>-covariance.json`: written beside profile.json by
  `learn/build_voice_profile.py` (1.2.0, the delta1 rows L7-6 and L11-11). User-local R3 data
  computed from the user's samples: the PCA eigenvector with its means, deviations, and projection
  band, and the Cholesky factor of the shrunk covariance with its leave-one-out distance band.
  Rebuilt by the same command; nothing ships; absent files make the two report rows read n/a.
- `rules.json`: written by `learn/distill_phrases.py` (recurring request phrasings, deterministic merge;
  preserves a `manual` list across runs).
- `calibration.json`: written by `learn/calibrate.py` (per-pattern hit rates over the user's clean
  corpus + deviations to decide by hand). Entries of `clean-corpus-index.txt` are scanned in addition
  to the `--corpus` directory.
- `voice-tells-vectors.json` / `voice-tells-calibration.json`: written by `learn/voice_vector_build.py`
  (per-user exemplar vectors + per-class thresholds, backend-keyed). Never committed: with these files
  absent the vector layer skips itself (fail-open) and the regex layer stands.
- `voice-centroid.json`: written by `learn/voice_vector_build.py` (backend-keyed; the L2-normalized
  mean of per-document chunk embeddings of the user's clean corpus, unit `document-chunks`, plus
  optional per-channel centroids under `channels` when built with `--channel`). Consumed by
  `hooks/voice_tells.py` `voice_fit` for the gate's attraction-side score. Hash-keyed/no-recompute rule:
  the build hashes the sorted corpus contents + the exemplar set first; with unchanged hashes it prints
  `current (hash <12 chars>), nothing rebuilt` and never loads the embedder.
- `embed-cache.json`: written by `hooks/gate.py --source` (bounded disk cache of source-text embeddings,
  max 64 entries, oldest dropped on overflow, atomic write; key `<backend>:<sha256(text)[:16]>`). The
  no-recompute rule: a repeated /voice run on the same draft reuses the cached source embedding instead
  of re-embedding it.
- `<name>-<sha256(resolved source path)[:16]>.voice-pass`: the clean-scan markers written by
  `hooks/voice_check.py` (issue #171, one per scanned file; content stays one UTC ISO timestamp line).
  They live here, never beside the scanned documents: no plugin artifacts land in user content folders.
  `hooks/voice_tells.py voice_pass_marker(source)` computes the same path for the render-marker gate
  consumer; a failing scan removes the marker it owns.
- `state/model-approvals.json`: pending no-digest rows written by `hooks/voice_tells.py` when the lazy
  ONNX fallback is asked for a hosted artifact with no committed sha256 digest (issue #171). The row
  carries the artifact name, `digest: null`, a UTC timestamp, and a plain note; the download stays
  refused (fail closed) until a digest lands in the committed record `hooks/model-digests.json`. A
  digest mismatch refuses the same way and leaves no partial install. Files already on disk are never
  re-fetched, so offline installs behave exactly as before.
- `voice-classifier.json`: written by `learn/train_voice_classifier.py` (hashed char 3-5-gram logistic
  regression: buckets, hash algo, sparse weights, bias, `voice_baseline`, advisory `thresholds`,
  `corpus_hash`, `seeder_version`, plain-number train stats). Hash-keyed/no-recompute rule: the corpus
  hash covers every contributing document (clean corpus, edit-delta, clean-corpus-index) plus the
  seeder/bucket config; unchanged inputs print `nothing retrained` and skip training.
- `deliveries.log`: append-only, written by /voice after each successful NON-dry delivery (shell append
  + sha256 of the delivered copy, zero model tokens): `<date>\t<sha256(delivered)>\t<target id/path>`.
  Ships absent (created by the first delivery); `/voice learn-edit` matches its edited file against
  column 2.
- `edit-delta/`: written by `learn/edit_learning.py` (`/voice learn-edit`). `after/<sha256(AFTER)>.txt`
  + `before/<sha256(AFTER)>.txt` pairs from substantial edits (>15% of tokens changed; classifier
  positives at weight 0.5 / negatives) and `light/<sha256(AFTER)>.txt` copies from light edits
  (<=15%). Deterministic filenames keyed by the AFTER hash; re-runs overwrite identical content.
- `clean-corpus-index.txt`: append-only index of edit-confirmed texts, one
  `<path>\tedit-confirmed` line per light edit (the durable copy under `edit-delta/light/`). Consumed
  by `learn/calibrate.py` (regex layer), the centroid builder and the classifier trainer; all three
  are hash-guarded, so a new index entry changes the hash and triggers the one rebuild that reflects it.
- `models/gpt2-onnx/`: optional user-placed GPT-2 small ONNX files (`model.onnx`, `vocab.json`,
  `merges.txt`, ~250 MB) for `learn/acceptance_check.py --backend onnx`; never downloaded by the plugin,
  never shipped, never in the delivery gate.
- `state/machine-bench.json`, `state/setup.json`, `state/voice-bands.json`: written by
  `learn/voice_setup.py` (1.3.0, the /voice-setup install experience). The machine bench (measured
  interpreter spawn, gate command, and battery costs), the chosen measurement level and budget, and
  the per-situation voice bands with the layer-2 factors (pooled source-blind bands + shrunk
  situation factors, k / (k + 5)). Samples and bands stay user-local; never committed; never shipped.
  `learn/voice_brief.py` (1.7.0, issue #173 wave 1) reads these bands and the private pool at /voice
  rewrite time and prints the two brief sections (numeric targets, contrastive pairs) to stdout. The
  builder is stateless: it writes nothing anywhere; pool text is runtime-only stdout and never
  enters the repo.
- `contextual/<situation-key>.md`: written by `learn/contextual_notes.py` (1.6.3, the opt-in
  `/voice --contextual-review` notes store, issue #166; once-then-remember/apply). One plain-markdown
  artifact per situation/profile pair: the header (situation, profile, stored UTC stamp, the
  disclosure stamp) plus the five advisory sections (meaning, evidence, coherence, narrative, voice
  dimensions; 3-6 bullets each). First use for a pair distills the sections in the command flow's own
  model pass (the disclosure line prints before it); every later run for the same pair applies the
  stored notes mechanically as rewrite instruction context, with no review pass. Advisory forever:
  the notes never gate, never block, and the delivery gate never reads this directory. Removed only
  by the helper's `--forget` (or `/voice --contextual-review --refresh`, forget + distill again
  under the same disclosure); the notes never expire silently.
- The repair-priority ranker (`learn/repair_rank.py`, 1.8.0, issue #173 wave 2, item 4) is
  stateless: it writes nothing anywhere. One run reads the gate's fail JSON, the draft text, and two
  learned artifacts when present (`voice-classifier.json`, `state/voice-bands.json`), orders the
  gate's unsuppressed repair-contract lines by the documented composite severity (family tier +
  classifier delta + paragraph fit drop; every component fails open with one plain note), and prints
  the ordered contract to stdout. Zero model tokens, zero network; it never touches the gate path
  (gate.py, voice_check.py, and voice_tells.py stay byte-identical to develop).
- `retrieval/chunks.jsonl` in the reference store: written by `learn/voice_retrieval.py --index`
  (1.9.0, issue #173 wave 3, item 3). Append-shaped JSONL, one row per pool paragraph (chunk),
  keyed by the chunk's sha256: each row carries the source document id, the situation tag when the
  pool vector carries one, the battery measures, the measured-on UTC date, and the format version.
  Measured-once law: a row whose key exists is recomputed only by the explicit
  `--index --remeasure`; a plain `--index` keeps every stored row byte for byte and adds only the
  missing keys, so the same pool indexes to a byte-identical cache. Privacy law: the cache stores
  sha256 keys + measures, NEVER text; the chunk text lives in the pool's own store and is quoted
  read-only at query time only (runtime-only stdout; never in the repo, the payload, CI, or a
  test). `learn/voice_brief.py` reads the cache read-only for the brief's third section
  (Reference passages); no index means that section skips with one plain line, and the builder
  still writes nothing.
- The best-of-n reranker (`learn/voice_rerank.py`, 1.9.0, issue #173 wave 3, item 5) is
  stateless: it writes nothing anywhere. One run reads n candidate drafts (2 to 5) and three
  learned artifacts when present (`state/voice-bands.json`, `profile.json`,
  `voice-classifier.json`), scores each draft by the documented three-component composite (battery
  z-distance + Burrows' Delta + classifier swing; every component fails open with one plain note),
  and prints the winner (rank 1) plus the score table to stdout. The /voice flow's opt-in
  `--best-of-n` flag feeds only the rank-1 winner to the gate. Zero model tokens, zero network; it
  never touches the gate path (gate.py, voice_check.py, and voice_tells.py stay byte-identical to
  develop).

## The private reference store (voice-setup, 1.3.0)

The reference pool lives where the user points it, in this order:

1. The `VOICE_REFERENCE_DIR` environment variable (wins when set).
2. The setup settings file: `learned/state/setup.json`'s `reference_dir`
   (written by `learn/voice_setup.py --reference-dir <path>`).
3. The default: the learned directory itself (the plugin's `learned/`,
   movable with `VOICE_LEARNED_DIR`).

Pool layout: one `<sha256(text)[:16]>.txt` (the document text) beside one
`<same-id>.json` (the per-document vector: format version, measure-set
version, situation tag, word count, every battery row value; a harvested
document also carries its provenance row: source `harvest`, the UTC
timestamp, the word count, and the situation tag). Storing is
idempotent by the text sha256: a re-store refreshes the vector in place.
The bands and factors derive from the stored vectors; they are never
stored per-source. Nothing from a real pool enters the repo, the payload,
CI, or a test.

## Passive harvest (wave G6, consent-gated, default OFF)

The hook `hooks/harvest.py` appends accepted final drafts to this pool and
rebuilds the derived measurements mechanically. It runs only when the
settings file carries both the flag and the accepted input:

    "harvest": {
      "enabled": true,
      "accepted_dir": "<directory of accepted drafts>",
      "accepted_glob": "*.md",
      "situation": "blog"
    }

(`accepted_glob` and `situation` are optional.) With the flag off or
without `accepted_dir` the hook does nothing and logs nothing. Turning the
flag on means: accepted drafts get stored in your own local reference
pool. They are never transmitted anywhere. No model distill runs and no
repository file is written. An exact duplicate skips silently. A draft
under the battery's 500-word document floor skips with one line. Full
details: `hooks/HOOKS.md`, section "Passive harvest".

Two more files join the state files above when the loop runs:

- `state/voice-bands.json` (existing): refreshed silently by the shared
  `learn/regenerate.py` `rebuild_pool()` body after pool growth; the
  bands are advisory rows.
- `state/band-approvals.json` (wave G6): pending budget-band rows
  (candidate + active numbers, plain-words note). A budget-override band
  (`aphorism`) can change a fail line, so its candidate never lands
  silently. The candidate is the pool maximum shrunk toward the active
  budget with the plugin's own k/(k+5) shape (k=5), rounded up, never
  below 1; the raw maximum rides the row beside it (methodology ruling,
  2026-11-28). `python3 hooks/harvest.py --approve-bands` promotes the
  rows into the runtime state file under the source name
  `harvest-bands`. Until then the old budget stays active.

One transient state file joins them (issue #164): `state/revise-loop.json`
is the improve-mode revise-loop counter (`hooks/revise.py`; the cap scales
with the draft's break mass - clamp(ceil(hit_count / 7) + 1, 2, 6), never
shrinking mid-run - then a stop report). It holds two
numbers (`cap`, `used`), exists only while a loop is armed, and the
`--clear` step removes it after a pass, a stop, or the delivery. It moves
with the same `VOICE_LEARNED_DIR` chain as the files above and never
carries document text.

`--remeasure` refreshes: any stored vector whose measure set is stale, or
that lacks rows the current battery carries, is recomputed from the stored
text, and the bands and factors rebuild from the refreshed vectors even
with no fresh samples. The one-shot way to refresh every derived artifact
at once is the scripted regenerate pass:
`python3 learn/regenerate.py --corpus <clean writing dir> --samples <sample dir>`
(one line per step, hash-guarded builders, zero model tokens).

To point the store at a NAS mount, set the pool root to any private path
the user controls, for example:

    VOICE_REFERENCE_DIR=<reference-store-root>/Writing Style References python3 learn/voice_setup.py --samples <samples-root>

or record it once with `--reference-dir <reference-store-root>/Writing Style References`.
Replace `<reference-store-root>` with the mount point of the share. The
report names the store path, its document count, the measure-set version,
and the measured free bytes of the store drive. Nothing from a real pool
enters the repo, the payload, CI, or a test.

### The store backend (voice_store, 1.10.0, issue #172)

The pool can move from flat files to the store backend: canonical rows
in four tables (`pools`, `documents`, `measures`, `battery_rows`) with
the full 64-character sha256 of the LF-normalized text as the document
key. One client serves both backends (`learn/voice_store.py`); the
`files` default is byte-identical to the layout above, and the store
backend is OFF until you turn it on. Two keys select it, in this order
(an env key wins, then the setup file, then the default):

1. `VOICE_STORE_BACKEND`: `files` (default, the byte-identical flat
   pool) or `store` (the row store).
2. `VOICE_STORE_DIR`: the store root that holds the Parquet mirror
   (`documents.parquet`, `battery_rows.parquet`, `measures.parquet`,
   `pools.parquet` - the canonical cross-machine copy; a NAS mount is a
   documented placement). Default: `<reference-dir>/store`.

The same choice can be recorded in `learned/state/setup.json` (a
`store` section with `backend` and `dir`, or flat `store_backend` /
`store_dir` fields); the env keys win over it.

The query layer is one machine-local DuckDB file,
`<learned-dir>/state/store.duckdb` (moved by `VOICE_LEARNED_DIR`). It
never lives on a network share read-write: single-file databases on
SMB or NFS shares corrupt under concurrent access, so the share holds
only Parquet snapshots and every machine keeps its own query file.
Backup rule: when you copy or move the query file, copy the `.wal`
beside the `.duckdb` with it (the checkpoint sidecar), or the last
writes stay behind.

Conventions. Single-writer: one machine writes at a time (there is no
file locking; writes are rare and human-paced). `learn/voice_store.py
--merge` union-merges the canonical Parquet rows into the local query
file by the full sha256 key: documents are content-addressed, so a
merge is a set union, and the same key on both sides resolves to the
newer `stored_at` stamp (the last-writer vector refresh; OWNED
CONVENTION, owner confirms at mo-review). The mirror-staleness bound
is 7 days (OWNED CONVENTION, owner confirms at mo-review): a store
command with an older mirror prints one stale line and the next store
write refreshes the mirror. Scan hooks never check freshness because
they never touch the store at all (the zero-network law: the gate
reads only the derived local state and makes zero network calls).

Migration laws (nothing here deletes data; no migration executes
until the owner runs it on their own machine). `python3
learn/voice_store.py --import` walks the file pool read-only, prints
the counts, and is idempotent (a second import changes nothing;
`--remeasure` refreshes store rows from the stored text). `--export
<dir>` rebuilds a file pool from the store rows (the rollback path;
keys and texts round-trip through the LF-normalized form; it never
deletes). `--verify` counts: documents in = documents out, every full
key matches, every measure row present or NULL. `--status` prints the
backend, the store root, the local query file, the document count, and
the mirror age. Dual-read window: after the key flips to `store`, a
store read falls back to the file pool with one plain line per read;
the window runs for two weeks of real use (the owner can re-cut it any
time). Rollback = flip the key back to `files` (or unset it): the file
pool was never mutated, so the old behavior is byte-identical.

## Tier B local-runtime extras (voice_steer, voice_adapter, voice_decode, 1.11.0, issue #174)

Three opt-in learn-side tools stand beside the learn tools. They alter
the model's internal process on a LOCAL open-weights runtime only; on
cloud APIs nothing here applies. The opt-in law: everything is OFF by
default and needs the `VOICE_LOCAL_RUNTIME` env key pointing at an
adapter module (a path to a .py file the user supplies; any
hooks-capable backend, capability-probed, never a named dependency of
the plugin). The fail-open law: an unset key, an absent file, a broken
import, or a missing capability bit is one plain skip line and nothing
else changes (the `pdf_text.py` pattern); the default payload never
grows.

- `state/voice-steer.json` (written by `learn/voice_steer.py --build
  --situation <situation>`): the B1 steering vector rows plus the D2
  advisory rows. The construction is the content-matched-negative law
  (owner ruling D1): positive = the pool passage's own activations,
  negative = the local model's zero-shot output on the same content
  (the StyleVector construction); the static-exemplar corpus stays out
  of construction. Calibration runs on a held-out split (the
  even-key-index split fits the vector, the odd-key-index split selects
  layer + scale; the split sizes store with the vector). Every vector
  row carries the model name + revision digest, layer, scale, closed
  position scope, n_pos/n_neg, the sha256 lists of the pool documents
  used, the calibration + separability numbers, the direction,
  format_version, and an RFC 3339 UTC stamp. The digest-refusal law:
  the loader refuses a row whose digest does not match the running
  model, and refuses a row with no digest fields at all. Minimum-n:
  below 3 content-matched pairs per side nothing caches (OWNED
  CONVENTION, owner confirms at mo-review). The advisory rows (paired
  scan deltas on the hold-out passages with vs without steering, the
  stored KL-style drift metric, the persona-vectors projection record)
  are advisory data; the shipped zero-model, zero-network gate never
  reads them, and any advisory-to-enforce switch needs thresholds
  fitted on held-out data with a stated error rate (OWNED CONVENTION,
  owner confirms at mo-review).
- `state/voice-adapters.json` (written by `learn/voice_adapter.py
  --register`): the B2 adapter profile rows (adapter file sha256 +
  path, base model name + digest, rank, situation, stamp), beside the
  steering vectors. The plugin never trains anything and never ships
  weights: `--train` validates the user's config and shells out to the
  USER's own training entry point; the adapter file stays wherever
  that run wrote it. The same digest-refusal law governs the loader.
- `state/voice-decode-profile.json` (written by
  `learn/voice_decode.py --write-profile`): the B3 decode profile, the
  shipped closed register ban list as data for a runtime token
  processor; no new bans are invented, ever. `--guide` is the B4
  paragraph-grain guided-decode loop (cost line first, fixed cap of 2
  regenerations per paragraph, the violation named from the shipped
  labels); the loop writes nothing, the copy rides stdout.
- `state/voice-tierb-probe.json`: the machine-bench-style capability
  rows, one row per module (`--probe`, or any build run): the probed
  capability bits plus a UTC stamp. Learned-state data only.

Privacy law carries: pool text never enters the repo, the payload, CI,
or a test; these rows hold numbers, digests, sha256 key lists, and
situation tags, never text. Scan hooks never import any Tier B module
(the zero-network law carries; gate.py, voice_check.py, and
voice_tells.py stay byte-identical to develop).

## Detector bands in the runtime state file (wave H-C, 2026-11-27)

The new detection methods read their thresholds from the runtime state
file (`$VOICE_RULES_STATE` or `<HERMES_HOME>/state/voice-rules.json`), not
from code constants: a source there may carry a `bands` object, for
example `"bands": {"cycling": {"t_sem": 0.62, "t_lex": 0.35},
"compression": {"sd_hi": 0.09}}`. Absent bands mean the signal stays
advisory with no fail line; invalid band entries skip per entry and log
`state_skip`; valid numbers load at scan time (issue #5 data contract,
clause 4).

## The cross-OS learning loop (Windows + macOS, 1.12.0, issue #5 ruling 8)

The learning loop is portable to both Windows and macOS, and the shared
voice store on the NAS serves both machines (the Parquet mirror is the
canonical cross-machine copy; every machine keeps its own DuckDB query
file). The laws that make this true, each pinned by
`tests/humanizer/test_cross_os.py`:

- Every learn tool names its file encoding (`encoding="utf-8"`) on every
  data/state read and write; no tool depends on the OS default code page
  (the Windows-cp1252 vs macOS-UTF-8 trap). The gate's state-file loader
  reads `voice-rules.json` the same way.
- The store keys and the corpus hash guards hash TEXT (LF-normalized),
  never raw file bytes, so the same corpus moved between machines keeps
  its hashes even when the on-disk line endings differ (CRLF vs LF).
- Paths ride pathlib and the env-key chains
  (`VOICE_LEARNED_DIR` / `VOICE_REFERENCE_DIR` / `VOICE_STORE_DIR`);
  POSIX-style roots (`/volume1/voice-store`) and UNC roots
  (`\\nas\share`) both resolve, and the default store root is
  `<reference-dir>/store`.
- The DuckDB query file stays machine-local
  (`<learned-dir>/state/store.duckdb`); the share holds only Parquet
  snapshots. Backups copy the `.wal` beside the `.duckdb` (the store
  section above).
- `learn/regenerate.py` fails open portably: absent state is one plain
  line per step, exit 0, on any OS.

The Mac-live pass is the owner's run on the Mac; until it runs, Mac-live
stays an honest UNKNOWN, never a claim. The commands:

```
python3 tests/humanizer/test_cross_os.py
python3 scripts/verify.py
export VOICE_STORE_DIR=/volume1/voice-store   # the NAS mount on the Mac
python3 humanizer/learn/voice_store.py --status
python3 humanizer/learn/regenerate.py --corpus <clean-dir> --samples <samples-dir>
```

Maintenance passes distill recurring phrasings from phrases.log into plugin descriptions per
MAINTENANCE.md section 10; the gate never spends tokens on vocabulary updates. Every tool above is
deterministic and spends zero model tokens; the per-user directory can be relocated with
`VOICE_LEARNED_DIR` (tests, side-by-side installs; same override contract as `VOICE_RULES_STATE`
and `VOICE_GATE_LOG`).

## The instrument stamp's learned-state digests (1.13.0, finding AM-15)

Every gate output row carries an `instrument` object whose `learned_digests`
field holds cheap sha256 file digests of the learned-state files a scan
consults, keyed by file name (never by path): `voice-rules.json` (the
runtime state file above), `rules.yaml` (the user-authored voice rules,
1.19.0, digested whenever the file exists), `voice-classifier.json`,
`voice-tells-vectors.json`, `voice-tells-calibration.json`, and
`voice-centroid.json`. When none of them exists the field reads the
literal string `none`. The digests let two scan rows prove instrument
invariance (same learned state on both sides of a paired comparison) or
detect a change: a state file edited between the two scans changes its
digest and voids the pair. `embed-cache.json` is never digested: it is a
derived cache keyed by content hash, never a state input, so its bounded
eviction cannot look like a state change. Digests are cached per
(path, mtime, size); an unchanged file is never re-read.

## The user rules file (rules.yaml, 1.19.0, issue #247)

`/voice rule add` saves the user's own voice rules here as `rules.yaml`
(one `rules:` map; the daneel shape extended with effect
require/avoid/rate_max, scope, level, and an optional when
profile/situation binding). The gate reads it statelessly at scan time -
zero model tokens - and the authoring CLI (`learn/voice_rule.py`)
validates the schema, holds the board at 32 rules, and measures every
rule's scan cost on a 5 KB sample before saving (over the 3.0 ms
per-rule budget the rule is rejected; the measured ms is recorded as
`cost_ms`). Hand-edits are read as-is: the loader re-validates each
rule and skips an invalid one with a logged line, but a hand-edited
pattern skips the save-time cost measurement. The file never ships and
never commits. Full contract: `hooks/HOOKS.md`, "User-authored voice
rules".

## Register defaults (1.21.0)

Beside your own learned numbers, the plugin ships built-in reference
numbers for three writing situations. Each set is a small table of
aggregate counts and rates in `data/register/` - measurements only,
never anyone's words. They were measured once, offline, at build time
from large public collections (chats and DMs, UX-research interview
transcripts, and resumes/job posts). They are reference data for
learned profiles and per-situation bands; the delivery gate never
reads them, and they never scan a draft.

- Chat and DM writing: messages per turn, message length, reply speed,
  lowercase and punctuation habits, filler words, and small conventions
  (emoji, greetings, hedges) - four tables.
- Interview transcripts: question rates and types, hedge and uncertainty
  rates, spoken and typed fillers, and topic vocabulary - four tables.
- Application writing (resumes and job posts): bullet length and
  openings, numbers and first-person rates, job-post requirement
  phrasing, and how well a skill vocabulary covers the words people
  actually use - three tables.

Each table records its sources, license line, and build date in a
`_provenance` key; the engineering ledger is `data/PROVENANCE.md`.
