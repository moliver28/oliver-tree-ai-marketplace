# LEARN-VOICE: the zero-LLM learning procedure

How the humanizer plugin learns a user's voice and enforces it. Every stage
here is deterministic code: no model is prompted, no tokens are spent, and no
output is inferred. The ONLY stage in the whole plugin where a language model
runs is the `/voice` rewrite itself (the generation pass). Learning, scanning,
calibrating, and distilling are scripts.

The machine register lives in code: `hooks/voice_tells.py` holds the pattern
list (each entry: one regex, one label) and the tell exemplars. There is no
separate register document to keep in sync; read the pattern list in that file
to see exactly what the gate enforces. Users extend or override rules as DATA
in the runtime state file (`<HERMES_HOME>/state/voice-rules.json`), never by
editing the shipped code.

## Stage 1: Install

Install the plugin (`claude plugin install humanizer-voice@oliver-tree-ai-marketplace`
or point any agent CLI at this repo). Zero tokens: installation is file copying;
nothing runs at install time except the host's own plugin loader.

## Stage 2: Onboard (hand-fill, no model)

1. Copy `humanizer/learn/VOICE_ONBOARDING.template.md` and walk through it with
   the user. The host tool asks the questions and records the answers; it does
   not generate answers for the user.
2. Optional deterministic prefill: run
   `python3 humanizer/learn/build_voice_profile.py <sample files or dirs>`
   over 3 or more of the user's real .md/.txt samples. The tool prints a draft
   of template sections 2 (voice DNA), 3 (reader), and 5 (hard rules) computed
   from the samples and writes `learned/profile.json` (sentence-length
   distribution, paragraph shape, punctuation frequencies, top content
   n-grams, opener histogram, passive and intensifier density, per-pattern hit
   rates against the gate patterns). The user confirms or corrects every line;
   the draft is an input to the hand-fill, never a replacement for it.
3. The filled profile is stored wherever the platform keeps config (memory,
   `~/.voice-profile.md`, or the platform equivalent). Zero tokens: this stage
   is a questionnaire plus two shell commands.

## Stage 3: Initial learn

1. `python3 humanizer/learn/calibrate.py --corpus <clean writing dir> [--deliveries DIR]`
   over a directory of the user's real clean writing. The tool runs the
   `voice_tells.py` regex layer over the corpus and writes
   `learned/calibration.json` (per-pattern hit rates, deviation flags). A
   pattern that fires on clean prose is a candidate personalization: the user
   decides whether to ban it, allow it, or add a state-file override.
2. Optional vector layer + voice centroid: `python3 humanizer/learn/voice_vector_build.py
   --backend ollama [--corpus <clean writing files/dirs>] [--channel]` (or
   `--backend onnx`) embeds the effective exemplars, calibrates the per-class
   thresholds, and persists the user's clean-corpus voice centroid
   (`learned/voice-centroid.json`; per-document chunk embeddings, optional
   per-channel centroids when the corpus has channel subdirectories). Without
   these files the vector layer and the voice-fit score skip themselves and
   the regex layer stands; with them, paraphrase-level tells are caught as
   well and the gate JSON carries `voice_fit` (attraction side, issue #127
   Tier 1). Every artifact is hash-guarded: unchanged corpus/exemplar inputs
   print `current (hash <12 chars>), nothing rebuilt` and the embedder is
   never loaded. This step needs a local embedder (Ollama or the ONNX
   fallback); it never calls a hosted model.
3. Optional trained classifier: `python3 humanizer/learn/train_voice_classifier.py
   --corpus <clean writing files/dirs>` trains the char n-gram authorship
   classifier (issue #127 Tier 2) on the user corpus + edit-confirmed texts
   against pre-edit deliveries + a deterministic synthetic AI-prose seeder,
   and writes `learned/voice-classifier.json`. The gate then reports `p_ai` +
   `voice_delta` as advisory fields (zero tokens, never blocking in 1.1.0);
   threshold action waits until the owner reviews score distributions. Same
   hash guard: unchanged inputs -> `nothing retrained`.
4. Optional phrase distillation: after `/voice` has logged real requests, run
   `python3 humanizer/learn/distill_phrases.py` to fold recurring phrasings
   from `learned/phrases.log` into `learned/rules.json`. Zero tokens: all
   frequency counting is string arithmetic.

## Stage 4: Enforce

- The delivery gate `hooks/gate.py` runs on every generated surface: pass =
  zero tokens delivered (the model is never re-engaged); fail = one repair
  contract naming one line per break, at most 7 reported lines, with
  patch-in-place instructions; scan error = fail-open (deliver). Advisory signals:
  `voice_fit` (clean-corpus centroid cosine), `source_fidelity` (with
  `--source FILE`) and the classifier's `p_ai`/`voice_delta` appear in the
  JSON only when their learned artifacts exist, cost zero model tokens, and
  never change pass/fail in 1.1.0.
- The repair flow is mechanical first (wave 5): on a fail, `hooks/repair.py`
  clears the mechanical families (S1 sentence splits, S2 paragraph breaks,
  battery-marker deletions, humanizer 35 kicker deletions) with zero
  inference, then the gate re-scans; only the residual named lines reach the
  model, and the model answers with replacement phrases that
  `hooks/apply_replacements.py` splices byte-exactly (all-or-nothing). The
  ranker `learn/repair_rank.py` orders the contract; with `--offsets` it also
  emits each match's offset + length for the splice. The mechanical fix
  pass is not a revision; the revision cap counts model passes only.
  preserve.py guards the protected material after every pass, mechanical
  passes included. The full contracts live in `hooks/HOOKS.md`.
- `/voice` applies the profile and gates the result. `/voice --dry` gates the
  raw text only. Nothing in the gate loop calls a model.

## Stage 5: Continuous learn

- `/voice` appends one line per successful run to `learned/phrases.log`
  (`<date>\t<verbatim request>`); a shell append, not a model call. It also
  appends one line to `learned/deliveries.log`
  (`<date>\t<sha256(delivered)>\t<target>`) so hand edits can be matched to
  their delivery later.
- When you edited the delivered copy by hand, teach the plugin:
  `/voice learn-edit <edited-file> <delivered-original>` runs
  `learn/edit_learning.py`, matches the delivery hash, and diffs the pair
  with difflib. A substantial edit (>15% of tokens changed) files BEFORE and
  AFTER under `learned/edit-delta/{before,after}/` (classifier negatives /
  positives; retrain pending). A light edit (<=15%) files the edited copy
  durably and adds it to `learned/clean-corpus-index.txt` as `edit-confirmed`
  (BEFORE discarded). After learning edits, retrain the classifier and
  rebuild the centroid (both hash-guarded) and rerun `learn/calibrate.py`,
  which scans the index entries too.
- Periodically (or during a maintenance pass), rerun `learn/calibrate.py` on
  new clean writing, `learn/distill_phrases.py` on the grown log, and
  `learn/voice_vector_build.py` after any exemplar or state-file change. The
  one-shot way is the scripted regenerate pass (issue #5 ruling, clause 3):
  `python3 learn/regenerate.py --corpus <clean writing dir> --samples <sample dir>`
  runs every hash-guarded builder in one pass, one line per step, zero model
  tokens; each step with a missing input prints a defined skip line.
- Rule edits from learned data go into the runtime state file
  (`voice-rules.json`) as DATA with per-source provenance; the gate picks them
  up at scan time without a restart.

## Stage 6: Offline acceptance check (optional, never in the hot path)

`learn/acceptance_check.py` scores finished prose BEFORE publication; it
never runs in the delivery gate and never blocks delivery.

- Signal A (default, zero setup): `python3 humanizer/learn/acceptance_check.py
  FILE...` scores Burrows' Delta: the candidate's per-1000-words frequency
  profile over 60 hardcoded function words z-scored against the
  `function_words` section of `learned/profile.json` (rebuild the profile
  after growing the corpus: the profile needs >= 2 documents for nonzero
  stddevs). Plain numbers or `--json`.
- Signal B (optional): `--backend onnx` adds local GPT-2 small perplexity +
  burstiness via onnxruntime. One-time setup on an M2 16GB-class machine
  (estimate, pending owner confirmation): model download ~250 MB (1-3 min
  broadband) + `pip install onnxruntime` (30-60 s, numpy included) + corpus
  scoring (seconds) ~= 3-6 minutes total, under the 10-minute bar. Place the
  model files in `learned/models/gpt2-onnx/` (`model.onnx`, `vocab.json`,
  `merges.txt`); with onnxruntime or the files absent the tool prints
  `onnx backend unavailable: pip install onnxruntime + place <model> (see docs)`
  and exits 2 (defined behavior).
- Signal-B family diagnostic (1.25.3, issue #301, offline diagnostic only):
  every acceptance row also reads `learned/surprisal-cache.json` (written by
  `learn/voice_surprisal.py`) and adds ONE value: mean surprisal L10-21 in
  base-two bits. It is report-only, never gate, never advisory. A cache
  row is accepted only with schema-verified local-run identity fields
  (model and snapshot id present, `snapshot_sha256 == sha256(snapshot_id)`,
  consistency-checked, not origin-proven; finite positive L10-21, #267
  posture); absent, unreadable-or-corrupt, mismatched-model, ambiguous, or
  foreign artifacts are omitted with a distinct reason beside the row
  (`mean_surprisal=omitted (...)` or the JSON `surprisal_diagnostic` record),
  never an error; unusable rows omit without raising and values below the
  three-decimal precision floor omit instead of reading 0.0.
- Companion table (`learn/voice_fit.py`, same math, advisory presentation):
  `python3 humanizer/learn/voice_fit.py CANDIDATE --samples SAMPLES_DIR`
  renders one row per surface metric (sample column vs candidate column),
  then the Burrows' Delta row with the leave-one-out sample-self number
  (`lower = closer`), then the length confidence note (delta firms up near
  ~5,000 words, usable from about 1,500-2,000). Fails open: with no profile
  or samples the table still renders the candidate column with n/a reference
  columns, exit 0. The same numbers pass a parity fixture generated from the
  sitefactory P18 portable stylometry block
  (`tests/humanizer/test_voice_fit.py`); never in the delivery gate.

## File formats: the opt-in PDF extra (formats issue #167)

The report surface (`/voice-fit`, `learn/voice_battery_report.py`) reads
text-layer PDFs through the OPT-IN extra `learn/pdf_text.py`. Install the
reader once (floor pin: `pypdf >= 7.2.0`, the newest stable release at
build time 2026-11-26; no ceiling pin): `pip install pypdf`. Without the
reader a PDF input prints one line (the install hint and the note that
most LLM harnesses read PDFs natively) and the file is skipped; no error,
no OCR claim (a scanned-image PDF reads as no text layer). The default
install never carries pypdf: absence = graceful skip, and the default
payload does not grow. All other inputs stay .md/.txt.

## Conflict rule (no model arbitration)

When two learned rules conflict, or a rule is ambiguous on a given sentence
(both a ban and an allowance could apply), the plugin prints one line: "decide
by hand". It NEVER silently picks a winner and NEVER sends the conflict to a
model for arbitration. The user resolves conflicts by editing the profile or
the state file; the gate keeps enforcing the deterministic union until they do.

## Tier B local-runtime extras (opt-in pointer)

The local-runtime extras (B1 steering vectors, B2 adapter wrapper +
loader, B3 decode profile, B4 guided decode, issue #174) live outside
the default procedure above: they are opt-in, OFF by default, and they
need the user's own local hooks-capable runtime (the
`VOICE_LOCAL_RUNTIME` env key; absent runtime = one skip line,
fail-open). Read the Tier B section of `learned/README.md` for the
opt-in law, the fail-open law, the digest-refusal law, the minimum-n
convention, and the D2 advisory rows. The tools are
`learn/voice_steer.py`, `learn/voice_adapter.py`, and
`learn/voice_decode.py`; the default learn stages never touch them.

## LinkedIn post pipeline (optional module)

`learn/linkedin/` carries the LinkedIn rendering + checking stack
(`linkedin_render.py`, `linkedin_voicebook_check.py`, `linkedin_lever_check.py`,
`templates/`). See
`learn/linkedin/README.md` for the derivation procedure. The verification
battery is dev-side only. It does not ship with the plugin.
