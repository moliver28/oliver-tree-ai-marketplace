# Hook contract (token economy)

The gate runs between generation and delivery. It is deterministic code; it never calls the model to evaluate.

| Outcome | Model tokens spent | What happens |
|---|---|---|
| Pass | 0 | Gate emits `{"status": "pass"}` plus the additive `instrument` stamp (see the stamp section below). Nothing is re-read, nothing re-enters context. |
| Chat nudge (STE on chat output) | <= ~60 | One STE fix line to the assistant before it sends; the user never sees it unless they ask why. Fail-open on scan error. |
| Fail | <= ~200 | Gate emits the hit JSON. The fail-row contract, exactly as the code builds it: the findings report one fix line per break (not per family), at most 7 lines are reported (`MAX_PATTERNS = 7`) — the reported 7 are woven one hit per family per round (families in first-appearance order) so no family starves — under the declared 900-character instruction budget (`instruction_char_budget: 900`), and the untruncated counts ride beside the budget: `hit_count` (every kept hit) and `family_counts` (per-family hit counts; their sum equals `hit_count`), plus `words` (the whole-output word count, the pairing field of the improvement report). One instruction block: "REPAIR, DO NOT REWRITE." The model patches the named spans only; the pass is not regenerated and the whole output is not re-emitted. The family-35 aphorism budget lines (one per over-budget section, then the piece line) report as per-break lines under the same cap: each line names the section and the count, never an AI accusation. Each pattern finding also carries its domain class (issue #163): the fail JSON gains a `findings` array of `{"hit", "domain"}` objects with the domain key last (`code`, `quote`, `syntax`, or `prose`), and each pattern fix line carries a trailing `[domain: X]` tag. Flag-only: the class is reported, never used to skip or re-weight. |
| Scan error | 0 | Fail-open: the gate logs and delivers (designed posture; availability misses must not block delivery). |
| Advisory signals (v1.1.0: `voice_fit`, `source_fidelity` via `--source`, classifier `p_ai`/`voice_delta`) | 0 | Computed inside the gate process (embedding pass + dot products, no model call); appear as extra fields in the pass/fail JSON only when their learned artifacts exist. Wave H-C adds two band-gated advisory fields, `cycling_pairs` (family 11, chunk-pair divergence) and `compression_profile`; they appear only when the learned state carries the matching bands (`bands` in the runtime state file), so the uncalibrated pass line stays byte-identical. Fidelity/voice-fit cost zero model tokens; the pass stays silent toward the model. Advisory only in 1.1.0: they NEVER change pass/fail. |

Surfaces: `--surface chat` = STE layer only, always on (Discord/Slack/agent replies); `--surface public` = tell scan + STE (or the onboarding STE-mode choice). Same token economy per outcome below.

Em-dash allowances (issue #168): the pattern register's em-dash entry carries two formatting-use exemptions in the scan layer (`hooks/voice_tells.py`; every caller that rides the regex layer - the gate, `voice_check.py`, the host adapters - sees the same exemptions): a bullet-label separator (a bullet line whose dash ends a short label before a non-empty value, like `- Status — Ready`; label side at most 24 characters and 2 words, no sentence-ending punctuation) and an em-dash-only Markdown table cell (the cell trims to the dash alone) do not flag. Everything else stays governed: a dash inside a bullet body sentence, a dash around words in a table cell, a dash in code or inline code, and a second dash after an allowed label-value pair. The single em-dash entry reports the first governed dash, so prose findings outside the two shapes stay byte-identical to the pre-#168 gate.

A note on names (AM-14): the advisory `voice_delta` field is the classifier swing `p_ai - 0.0828` (the fitted voice baseline; `max(0, p_ai - voice_baseline)` in `learn/train_voice_classifier.py`). It is NOT Burrows' Delta, the stylometric distance measure. The same label applies beside the paired improvement report: the improvement block never carries classifier fields, and any text that mentions `voice_delta` beside the report must name it the classifier swing. Docs note only; no code rename.

## The measures block (1.16.0)

Every gate row (pass, fail, skip) carries one additive advisory key `measures`: the four-scan measure set from `hooks/gate_measures.py`, run after the battery fast core on the same text with the battery's sentence boundaries. The four scans: C2-1 depth-2 politeness (the released Stanford Politeness API cue lexicon, Apache-2.0, 20 Table-3 rows with depth-1 printed weights), C3-4 adjacent-pair content-word overlap shares with raw counts plus the non-adjacent repeated content-bigram count, C3-5 MATTR-50 with the paired drop against the shipped default-voice pool mean, C1-3 concreteness mean + coverage (Brysbaert-derived table, closed-form morphology pass). The four together budget at or under 20 ms per draft (owner law); measured worst fixture draft about 0.6-1.1 ms and 659-post LinkedIn median about 0.33 ms, p90 about 1.2 ms. Keys drop out when absent - a silent 0.0 never stands in for absent (under-window drafts read no mattr/drop; a one-sentence draft reads no pairs; a 0-hit text reads no conc_mean while its conc_cov stays). Per-scan wall-clock never rides the row (instrumentation, not a draft measurement). Advisory only: never changes pass/fail, never enters the improvement block, never enters `findings`. Fail-open: an unavailable measure layer means no key, never a gate error. Data ships in `humanizer/data/` (see `data/PROVENANCE.md`).

## The linguist advisory rows (issue #249, 1.20.0)

Every gate row carries one additive advisory key `advisory_measures` when at least one of the eight promoted linguist measurements fires; absent otherwise, so healthy rows stay byte-identical. Each row is one user-words finding line that names the concept, what it observed, and why it matters; rows never block, never gate, never enter `findings` or the improvement block. The eight (bench 2026-12-17, FP-bench provenance in COVERAGE.md): pointer openers (fire above 33.3 per 100 sentences with the 3+-run guard), opener monotony (same-opener run over 4), stock-phrase reuse (22.8 tripled 4-grams per 1000 words), guarded tricolon (2.98 per 1000 words), sentence-rhythm burstiness B (fire below −0.636, 8-sentence floor), epistemic-modal hedge rate (45-item modal subclass of the shipped 58-item list, fire above 3.96 per 100 words), possessive of-rate (fire above 7.41 per 100 words), and coordinator openers (per-situation learned band ONLY - the fragile pooled band never fires it). Bands are embedded pooled constants; learned per-situation bands (`name@situation`) supersede when present. Floors: rhythm 8 sentences, monotony 3 openers, rate measures 50 words, tricolon 30 words; below floor = no row. Union law (measured, binding): extreme tells anti-co-occur, so any multi-tell advisory row must use union (any-signal) rules, never conjunctions; the three opener counts share one sentence-opener pass. Concept names are taught in one line each under "What each measure watches" in `commands/voice.md` (the finding lines use the same words). Advisory only; the block runs inside the gate process, measured about 0.6 ms p50 on an 898-word 5 KB sample (max 1.24 ms), inside the 20 ms advisory budget.

## Serve mode (issue #250, 1.20.0)

`hooks/serve.py` runs the gate as a persistent process: newline-delimited JSON over loopback TCP (127.0.0.1 only), one request = one scan row. Requests: `{"op": "ping"}` answers `{"pong": true, "ruleset_version": "..."}`; `{"op": "scan", "text": "..."}` (optional `surface`, `situation`, `profile`, `source`, `file`, `pair_from`) answers the gate row EXACTLY as the one-shot CLI prints it plus one additive `"verdict"` field (`pass` | `fail` | `skip` | `off` | `error`) - the CLI exit semantics carried in-band (exit 4 = `fail`). Requests are stateless; learned state reloads on mtime change through the gate's existing (path, mtime, size)-keyed caches. The kill switch is identical: `HUMANIZER_HOOKS=off` or the `OFF` file answers `{"verdict": "off"}` before any scan (the adapter keeps its own check, so precedence is unchanged).

Run it once: `python3 "$CLAUDE_PLUGIN_ROOT/hooks/serve.py" --listen` (writes `${CLAUDE_PLUGIN_DATA}/serve.json` so the adapter can find it; `--ping` health-checks; Ctrl-C removes the port file). The adapter (`hooks/claude_code_adapter.py`) tries the persistent server first - health ping, then scan over the same connection - and falls back to the one-shot CLI on ANY failure: no port file (silent, serve mode was never started), dead process, or malformed answer (one stderr line). A dead or broken serve process never blocks a scan. hooks.json timeouts are unchanged; the serve request timeout (6 s) sits under the adapter's 8 s window. Without a started server the adapter behaves byte-identically to the pre-serve adapter. The server never spawns itself; stdlib only; no new language or build surface (the C/Rust/Cython rewrite stays rejected).

Baseline latency, measured on the reference machine (Windows 10.0.26300, CPython 3.15.2, 898-word 5 KB fixture, min/p50/p90/max ms):

| Path | n | min | p50 | p90 | max |
|---|---|---|---|---|---|
| Interpreter spawn (`python -I -c pass`) | 20 | 22.42 | 23.57 | 24.09 | 24.74 |
| One-shot gate.py end-to-end (spawn + scan) | 15 | 98.20 | 103.05 | 107.70 | 112.19 |
| Serve ping (health check, loopback) | 20 | 0.47 | 0.77 | 14.36 | 15.24 |
| Serve scan round-trip (warm, 5 KB) | 30 | 13.66 | 15.82 | 32.98 | 36.02 |
| In-process four-scan measure set | 60 | 1.32 | 1.37 | 1.67 | 2.58 |
| In-process linguist block (8 measures) | 60 | 0.58 | 0.61 | 0.66 | 1.24 |
| Vector layer, fresh install (no learned vectors) | 10 | 0.00 | 0.00 | 0.00 | 0.00 |

Reading: spawn dominates the one-shot path (~24 of ~103 ms); serve mode removes it and the round-trip lands at ~16 ms p50 (about 7x), with the transport itself under 1 ms (the ping row). The per-scan compute (~1.4 ms measures + ~0.6 ms linguist) is two orders under the ~100 ms perception line. The vector row is the fresh-install truth (the layer short-circuits inactive before any embed); an active learned pool rides the existing 2 s sticky fallback and 8 s adapter window, unchanged by this wave. Scan work on the serve path still runs gate.main() per request, so the remaining ~14 ms is the scan's own layers - the next shave would be cache work, not spawn work, and it is not needed at this distance from the threshold.

## The style-embedding extra (1.16.0, opt-in, default OFF)

The `VOICE_STYLE_EMBED` env key enables one additive advisory field `style_match` ({top, cosine, ms}): a StyleDistance int8 embedding of the draft, cosine against the 4 shipped reference centroids (`data/style-centroids.npz`). OFF (unset, empty, any other value): the row is byte-identical to the pre-extra gate and `hooks/style_embed.py` never loads - the onnx stack never imports. ON: the first enabled call installs the extra inside a plugin-managed venv in a user-writable cache dir (`VOICE_STYLE_CACHE` overrides; per-OS default): interpreter venv from `sys.executable`, the three pinned wheels (`onnxruntime==1.32.0`, `tokenizers==0.23.3`, `numpy==2.5.5`; on a 3.11 interpreter `numpy==2.4.6` because 2.5.x publishes no cp311 wheel), and the int8 model bundle downloaded once from the pinned GitHub release asset (`style-model-int8-v1`, bundle SHA256 pinned in the installer, progress printed). Every install step is idempotent. Any failure (no network, no wheel, denied write) skips the field with the reason on the log channel; the base gate never breaks, and the install is one-time setup cost, never carried by the draft budget (enabled queries measured p50 about 15-16 ms, p95 about 69-75 ms against the about-100 ms line; cold load about 550-670 ms). Advisory only: never changes pass/fail, never enters the improvement block. Signal caveat recorded, not settled: latency PASS is not signal PASS on this corpus (quant cosine 0.9174, n=3); adoption gate is a STEL-class benchmark, the owner's call. CISR Style-Embedding (AnnaWegmann/Style-Embedding) is NOT wired in: no license field on the HF hub (no grant found - recorded UNKNOWN).

## Instrument stamp (finding AM-15, 1.13.0)

Every gate scan output row (pass, fail, skip) carries an additive `instrument` object. Its keys:

- `ruleset_version`: the plugin manifest version (`.claude-plugin/plugin.json`), the shipped rule set's version. The manifest is the version-of-record; when a second harness ships without that manifest, the stamp falls back to the baked-in release constant in gate.py instead of reading "unknown" (issue #248 H7).
- `voice_rules`: appears ONLY when the daneel rules layer's last load attempt failed (broken file, bad rule shape, missing PyYAML): the value is the literal `"error"`, one stderr line names the cause, and the scan continues without that layer (issue #248 H1 - a broken rules file is a visible error, never a dishonest pass). The key is absent on healthy scans, so the stamp stays byte-identical there.
- `battery_version`: the battery measure-set version (`BATTERY_MEASURE_SET_VERSION` in `learn/voice_battery_core.py`, mirroring `BATTERY_VERSION` in `learn/voice_battery.py`).
- `learned_digests`: cheap sha256 file digests of the learned-state files the scan consults (the runtime rules state, the classifier artifact, the exemplar vectors, the calibration table, the clean-corpus centroid), keyed by file name, never by path. The literal string `"none"` when no learned-state file is loaded. The embed cache is excluded: it is a derived cache keyed by content hash and never changes a number, so its bounded eviction must not void an honest pair.
- `surface`, `situation`, `profile`: the scan's own parameters.

The stamp is additive JSON on the machine channel; it never changes pass/fail and it never changes delivered text. From two stamped rows alone one can prove instrument invariance (same rule set, same measure set, same learned state) or detect a change: this is the hard precondition for the paired improvement report below (ruling P1 condition 1). Digests are cached per (path, mtime, size), so repeat reads of an unchanged file never re-hash and the gate's timing caps hold.

## The paired improvement report (rulings P1+P3+P4, 2026-12-05)

`gate.py --pair-from FILE` takes the turn's first gate fail JSON, as the command flow saved it. When this scan is a CLEAN pass (status `pass`, no hits; never a suppressed-only pass and never a skip - suppressed rows did not move, so no delta may claim them), the passing row carries an additive `improvement` object. An unreadable or invalid pair file warns once on stderr and the gate answers normally without a block (fail-open; the scan outcome never depends on the pair file).

The too-short floor (ruling P3). The floor is the constant 5 words, counted with the gate tokenizer (`[A-Za-z0-9']+`) over the whole output (all sentences summed, not per sentence). It binds the CLAIM layer only: the gate keeps scanning, repairing, and answering every text unchanged, pass/fail never reads the floor, and sub-floor runs still log raw counts (logging is not claiming). Wherever the improvement report would claim a delta on a sub-floor text (either side of the pair), it emits the exact line `too short to measure: N words < 5` instead. Declared limit: non-Latin scripts read 0 tokens under this tokenizer and get the same honest line - a known English-facing limit, owned convention.

The claim grammar (ruling section 3 tables, verbatim). The block reports event deltas in the APPROVED GRAMMAR ONLY:

Allowed at n=1 (event claims; exact integers or booleans from the paired scans)

| Claim form | Example shape | Source row |
|---|---|---|
| Gate outcome flip | "gate now passes" / "fail → pass" | gate exit 4 → 0 |
| Repair hits to zero | "repair hits: 6 → 0" | `hit_count` (untruncated) |
| Named-row count deltas | "3 marker-word tells removed"; "S6 intensifier hits: 2 → 0"; "S1 long sentences: 1 → 0"; "passive markers: 1 → 0" | fast-core and STE counts |
| Family-35 budget deltas [audit-gated, AM-13] | "kickers: 2 → 1 (budget 1 per section)" | family-35 counts |
| The combined improvement claim | "k tells removed (families: ...); gate now passes" | the n=1 primary form |
| Honest no-change rows | "no change on rows X, Y" | measured, did not move |

Forbidden at n=1

| Claim form | Why forbidden |
|---|---|
| Averages, rates, percentages ("improves X by Y percent"; "0.5 tells on average") | population statistics; need k outputs and a floor |
| Any corpus-row value for one output (MATTR, TTR, contraction rate, variability ratios, MMD) | P2; rows read absent below their minimums; MMD is a two-sample test |
| Classifier or p_ai or "reads more human" claims | advisory-only in 1.1.0; uncalibrated; `voice_delta` field name-collided (AM-14) |
| "The system improves text" / "typically" / "always" | effectiveness claim; pooled only |
| Any claim about a future output | nothing measured |

(The ruling's third table, Pooled-only, governs the powered A/B path - pooled k at least 20, per-situation k at least 10, k printed per row, 95 percent interval - never this per-output block.)

Block shape and laws:

- `gate`: the outcome flip, the string `fail → pass`.
- `repair_hits`: `pre → 0`, read from `hit_count` and the kept-hit counts - never from `reported`, which is budget-truncated (AM-12).
- `rows`: per-family count deltas `pre → post` keyed by the register's family ids (marker words are the `battery marker` family; `S1` long sentences; `S6` intensifiers and dangling references; `S3` passive; the tell families).
- `family_35`: the family-35 delta with the label `audit-gated (AM-13): descriptive until the owner hand-audit passes`; family 35 stays out of primary per-output claims until that audit passes.
- `no_change`: the honest no-change form `no change on rows X, Y` when a family's count did not move.
- `void`: when the two rows' `instrument` stamps differ, or the pre-scan row carries no stamp (a pre-stamp output), the pair is void: the block says so and reports no deltas (measurement invariance, ruling P1 condition 1).
- `too_short`: the exact floor line from the P3 law above.
- Advisory fields (`p_ai`, `voice_delta` - the classifier swing, AM-14) and corpus rows never appear in the block; a per-output report renders a corpus row below its minimum as `absent (below row minimum: <row> needs N words)` in the battery report, never as a value here (ruling P2).

The command flow reports the block in the combined form of the grammar table - `voice: k tells removed (families: ...); gate now passes` - or prints the `too_short` / `void` line verbatim; no other improvement wording is licensed.

## Gate modes (issue #164)

The gate reads one mode key: the `VOICE_GATE_MODE` env variable. Exactly three values, one documented default.

- `warn` (default) — findings raised once. The pre-mode behavior, byte-identical: same pass line, same fail JSON, same exit codes.
- `improve` — the /voice revise-loop mode. At the hook it resolves to `warn`: the findings are raised once per scan. The loop (a mass-aware revision cap, 1.15.0: each fail row's hit_count computes the run's remaining budget, clamp(ceil(hit_count / 7) + 1, 2, 6), monotone within a run - it never shrinks - then a stop report) lives in the command flow with `hooks/revise.py`, never here; the gate path stays zero-model-token.
- `skip` — findings suppressed for that pass. The scan still runs; the gate answers exit 0 with `{"status": "skip", "surface": ..., "hit_count": N, "tokens_to_model": 0}` plus the additive `instrument` stamp (advisory fields ride along as usual). A skipped pass is visibly a skipped pass — never a fake clean pass — so no downstream contract can read it as a pass. Suppression is a pass-level posture, not a content decision: the domain-class flag-only law (issue #163) is unchanged.
- Any other value (unset, empty, unknown) reads `warn`.

The key belongs to `gate.py` only. `voice_check.py` ignores it: with the key set to `skip` it still fails a telling file and still writes the clean-scan marker for a clean file, so a skipped pass can never mint the render marker and the render-gate contract cannot be defeated by the mode. The /voice command flow carries the loop protocol (`hooks/revise.py --start` / `--next` / `--status` / `--clear`; state at `<learned-dir>/state/revise-loop.json`, moved by the `VOICE_LEARNED_DIR` chain).

## File exceptions (issue #169)

The gate reads one more env key: `VOICE_GATE_EXCEPTIONS`. It names a small JSON file that maps family ids (or the `all` catch-all) to glob patterns:

    {"resume-slop": ["site/drafts/*.md", "**/legacy/**"],
     "humanizer 18": ["**/archive/*.md"],
     "all": ["vendor/**/*.md"]}

When the scanned path matches a glob, the named families' findings are suppressed FOR THAT FILE. The scan itself is untouched (`voice_tells.py` is not modified): the suppression is a gate-side filter on the findings list, deterministic, microseconds.

- Family ids are the register's own ids: the situational-table families (`humanizer N`, `daneel`, `banned`, `resume-slop`, `signpost`, `filler`, `persuasive`, `negative parallelism`, `copula`, `reassurance`, `slop`, `voice ban`, `blog cliché`, `chatbot`), the ASD-STE100 row ids (`S1` through `S6`), the battery marker family (`battery marker`), and the budget family (`humanizer 35`). A family name that names no registered family is a config error: one stderr line, exit 2.
- Path matching uses stdlib `fnmatch` on the OS-native path form: both the path and the glob go through `os.path.normcase`, so matching is case-insensitive on Windows and case-sensitive elsewhere, and either slash separator works on Windows. `*` crosses separators, so subtree globs read `**/dir/*.md`. The matched path is the resolved absolute scanned path.
- The scanned path arrives with `gate.py --file FILE` (the CLI file mode; the file is also the text source when stdin carries nothing). A hook adapter that knows the target path passes it through the same flag. In stdin mode (no path), suppression does not apply: the gate runs byte-identical.
- Suppressed findings NEVER vanish. They appear in the fail JSON's findings array with `"suppressed": true` and their family id; `hit_count` and the fail decision count only unsuppressed hits; a `suppressed_count` field joins the JSON. In the human instruction the suppressed lines stay, tagged ` [suppressed]`. A fail whose every finding is suppressed is a PASS that visibly carries the suppressed rows and the `suppressed_count` (never a fake clean pass); the count note lives in the JSON only, so no human pass line changes.
- Config posture: with the key unset or empty the gate is byte-identical to the pre-exceptions gate. No default exceptions ship: the mechanism only. A missing, unreadable, or wrong-shaped file fails open: one stderr warn line, then the default posture. The config is read once per run and never cached; there is no state file (learned state is untouched).
- The render-marker contract stays intact: `voice_check.py` ignores the exceptions file. Suppressed findings at the render-check path still fail the scan and still withhold the marker, so a per-file exception can never waive the render gate (the same shape as the gate-mode key: mode and exceptions live in the delivery gate only).

## Reference store keys (issue #172)

Two more env keys select where the private reference pool lives. Neither is read by any scan hook: the gate, `voice_check.py`, and `voice_tells.py` never open a store path, mount, socket, or URL (the zero-network law; all store traffic lives in the learn/setup/harvest commands, and the gate makes zero network calls).

- `VOICE_STORE_BACKEND` (default `files`): `files` keeps the pool as the flat `<id>.txt` + `<id>.json` pairs (byte-identical to the shipped behavior); `store` moves pool reads and writes to the row store - canonical rows in four tables keyed by the full sha256 of the LF-normalized text, with the Parquet mirror at the store root as the canonical cross-machine copy.
- `VOICE_STORE_DIR`: the store root for the Parquet mirror (default `<reference-dir>/store`). A NAS mount is a documented placement; the DuckDB query file never goes on the share read-write (it stays machine-local at `<learned-dir>/state/store.duckdb`).

Both keys can also be recorded in `learned/state/setup.json` (a `store` section with `backend`/`dir`, or flat `store_backend`/`store_dir`); env keys win. The one client is `learn/voice_store.py` (`--import` | `--export DIR` | `--merge` | `--verify` | `--status`; the owner runs `--import` while the backend key still reads `files`, then flips the key). The `duckdb` library lazy-imports only when the store backend runs; an absent library skips the store with one install hint and the files behavior continues. The scan hooks stay byte-identical either way: harvest routes its pool checks through the client, and the gate path imports nothing. Full laws (single writer, union merge, the never-on-a-share rule, the `.wal` copy rule, the two-week dual-read window, the flip-the-key rollback): `learned/README.md`, "The store backend".

## Preservation checks (issue #165)

`hooks/preserve.py` compares two file states (before / after a revision) and prints one preservation report. It is deterministic and stateless: stdlib only (`difflib` + `re`), zero model tokens, no state file, and zero gate-path involvement (the gate hook is untouched, so the comparison adds no gate latency by construction).

What it records (plain shapes, one regex each, documented in the module docstring and pinned by `tests/humanizer/test_preserve.py`): markdown links `[text](target)`, bold spans `**text**`, inline code spans (backtick spans), headings (`#` through `######`, level included), numbers (`42`, `3.5`, `1,000`), numbers with units (`5 ms`, `3 GB`, `34%`; a fixed case-sensitive unit list), and citations (`[1]` and `(Author 2020)` shapes). Fenced code blocks are out of scope. The before state's items are diffed against the after state's; every lost or changed item draws one plain-words line, the preserved counts print in plain words, and added material draws no line.

Exit codes: `0` = every protected item preserved; `5` = protected material lost or changed (a distinct failing exit the flow can act on; the gate's fail is `4`, so a pipeline can tell the two apart); `2` = usage (a missing or unreadable file, one progress flag without the other, or a `--fail` JSON that is not a gate fail JSON).

Lack of progress: with `--fail-before <gate fail JSON> --fail-after <gate fail JSON>` the tool compares the two findings sets mechanically (the findings arrays; a fail that carries no findings array falls back to its instruction fix lines, the same fallback `revise.py` uses). Identical sets print `progress: none (the findings are identical; the revisions did not move the findings)`. Without the flags the report states progress as `not-assessable`. The progress line never changes the exit code; only lost or changed protected material does. Two runs on the same inputs print byte-identical reports.

Flow law (improve mode): the /voice flow runs the check after each repair pass, before the next gate run (`preserve.py <pre-repair copy> <repaired copy>`), and once more with the two fail JSONs when a later fail arrives. Exit 5 is a hard stop: the report prints verbatim, the copy is not delivered as a pass, the status line is `voice: stopped (protected material changed)`, and no assessment step can waive it — it is never a judgment call.

## Mechanical repair + phrase splice (wave 5)

`hooks/repair.py` is the deterministic mechanical repair pass: on the gate fail JSON plus the draft (`python3 -I hooks/repair.py --report <fail.json> --draft <draft.txt> [--out <path>]; default --out is in place over the draft`), it clears the mechanical families of the named lines with zero inference and leaves the rest for the model. Mechanical families: S1 sentence splits at an existing punctuation boundary (em-dash, semicolon, colon, or a comma directly before a coordinating conjunction; most-balanced halves first, leftmost ties, recursion until every fragment holds 20 words or fewer; digit-adjacent punctuation never splits); S2 paragraph breaks at the unit boundary that best balances unit counts (a heading line or a list-item line is one unit and is never split); battery-marker word deletions (every whole-word occurrence whose sentence keeps a verb-form token and whose line is not a heading; no synonym is invented); humanizer 35 kicker deletions from the END of the over-budget section (or the piece, for the piece-total line) until the named budget holds, skipping kickers that carry protected material. Model-residual families: S3 and S5 (the shipped rules need actor naming or verb inversion - no byte-safe closed form), the char-count families (voice calls), S4, S6, and every pattern-register, daneel, and humanizer 11 line.

Two safety laws govern every candidate edit. The internal re-check law: the script re-runs the gate's own mechanical counters (ste_hits + the fast core + the aphorism budget) on the projected text and rejects any candidate that would create or net-increase ANY mechanical-family hit against the original draft (an S1 split that pushes a paragraph past 3 units dies; a split that leaves two passive constructions where the per-sentence rule counted one dies; a split fragment that mints a fresh kicker shape dies). The protected-spans law: no edit deletes or rewrites through protected material (numbers, quantities, links, bold, code spans and fenced blocks, headings, citations; the shapes are preserve.py's own, loaded from it). preserve.py stays the external guard; this law is the internal second lock. When the detector layers cannot load, no edit applies (fail-closed): every named line reports residual.

Output (stdout, plain lines, deterministic, no timestamps): one `repair:` header line, a `fixed N mechanically; C cleared by an earlier edit; R left for the model` line, then each gate line verbatim under exactly one head (`- fixed:` / `- cleared:` / `- residual:` / `- suppressed:`), then `wrote: "<out path>"`. Exit codes: `0` = at least one mechanical fix applied; `3` = zero mechanical fixes available for every named line (all model-residual), or no named lines; `2` = usage or input error. Byte discipline: the draft reads and writes with newline="" (EOLs preserved) and utf-8 (errors="replace"); same input bytes, same output bytes; idempotent (a second pass on its own output applies 0 more fixes and exits 3). The mechanical fix pass is not a revision; the revision cap counts model passes only (issue #164), and the preservation check runs after it like after any pass.

`hooks/apply_replacements.py` is the byte-exact splice for the model's residual pass: `python3 -I hooks/apply_replacements.py --draft <draft.txt> --replacements <replacements.json> [--out <path>]`. The replacements JSON is an array of `{"offset": int, "old": str, "new": str}` records; offsets are character offsets in the UTF-8-decoded draft (the same offset space repair_rank.py `--offsets` emits). Records apply in descending offset order; each `old` must match the current text exactly before it applies; the file writes only after every record verified (all-or-nothing: any mismatch exits 2 with one stderr line and writes nothing). Exit codes: `0` = applied; `2` = usage or mismatch. Deterministic, zero state, zero model tokens, zero gate-path involvement. This utility makes the model's residual pass phrase-scale instead of draft-scale: the model returns replacement phrases for the named lines only; python splices them; preserve.py still guards the result.

`learn/repair_rank.py --offsets` (additive): per ranked line, one extra `offset START+LEN` slot after the composite. Without the flag the output stays byte-identical to the pre-flag ranker. The span resolves, first match wins: the STE row's (para N, sent M / para N) tag through the gate's own enumeration, a battery-marker row's quoted word, a humanizer 35 section row's unit span (the piece-total line emits none), a pos_map match's own span (pattern register re-run; near-context length law for daneel rows), else the located draft line's span; nothing locates, no field for that row.

Conditional design rules:

- The hook decides what the model sees. Pass = silence; fail = the minimum repair contract. There is no standing instruction blob in context; pattern knowledge lives in the scan code, not in prompts.
- Feedback names spans, so the model re-reads at most the flagged region; on a patch-capable surface it edits in place instead of writing the full text again.
- One fix line per break (not per family) names every break the scan found, so one pass can clear a dense short draft.
- Max 7 reported lines per pass (`MAX_PATTERNS = 7`); the reported 7 are woven one hit per family per round (families in first-appearance order) so no family starves, and anything further waits for the next pass so the repair contract stays small. The untruncated `hit_count` and `family_counts` ride beside the declared 900-character instruction budget, so no count is ever read off the truncated lines (AM-12). The revise-loop cap is mass-aware (issue #164, 1.15.0): each fail row's hit_count computes the run's remaining budget, clamp(ceil(hit_count / 7) + 1, 2, 6), monotone within a run, so a dense long-form draft is not capped below its backlog.
- Domain classes (issue #163) are additive metadata only: one linear pre-scan pass per document builds three interval sets (`code`: fenced backtick blocks and same-length inline spans; `quote`: `>`-first line runs; `syntax`: URLs, filesystem paths, and snake_case / dotted.path / CamelCase identifiers), and each pattern finding classifies by one bisect lookup of its match-START offset, precedence code > quote > syntax > prose. String findings keep their exact text; the pass line is byte-identical; the vector layer carries no document offset and stays untagged. `voice_check.py --json` prints the same finding objects one per line; its exit codes and the render marker are unchanged.
- The user still sees only the copy plus `voice: pass` or `voice: N fixes applied` (with `(fidelity 0.91)` / `(voice-fit 0.72)` appended when the advisory JSON carried those numbers); the JSON and instruction are hook-facing.
- Advisory signals fail open and stay out of the way: absent learned artifacts (centroid, classifier, embed cache) mean absent JSON fields and zero added latency; a missing embedder is logged (`vec_skip`) and never blocks. `--source FILE` embeds the source once into the bounded, hash-keyed disk cache `learned/embed-cache.json` (max 64 entries, oldest dropped, atomic write; key `<backend>:<sha256(text)[:16]>`) so a repeated /voice run on the same draft does not re-embed the source (ruling 1, issue #127).

## Runtime hook adapters (config-driven surfaces)

The gate ships as ONE deterministic scanner (`gate.py --surface chat|public`).
A platform that supports pre-send/pre-write hooks points its hook at the gate;
it never re-implements the pattern list. Which texts get scanned is decided by
the installing user's learned profile, not by anything hard-coded here:

- **Chat sends** (`--surface chat`): the platform's outgoing-message hook pipes
  the reply text to the gate and blocks on exit 4 (repair contract) or sends on
  exit 0. Status-token lines and code-fence bodies pass untouched.
- **Public-facing file writes** (`--surface public`): the platform's write hook
  pipes file content to the gate when the target path is one of the user's
  public surfaces (posts, docs, marketing, career materials). The surface list
  comes from the user's onboarding profile (template section 6) or their learned
  rules; the adapter carries no built-in path regexes.
- **Render marker gate**: a deterministic render step (PDF export and similar)
  may require the voice-pass marker written by `voice_check.py` on a clean
  scan; no marker, no render. The marker lives in the learned-state
  directory, never beside the scanned file (issue #171): its path is
  `voice_tells.voice_pass_marker(source)` = `<learned-dir>/<file name>-<sha256
  of the resolved source path, first 16 hex>.voice-pass` (the `VOICE_LEARNED_DIR`
  chain moves the learned dir; the marker content stays one UTC ISO timestamp
  line). The same function computes the path for the consumer; a failing scan
  removes the marker it owns. The learned dir itself resolves through one
  chain (`voice_tells._resolve_learned_dir`, shared with the learn tools):
  `VOICE_LEARNED_DIR`, then `CLAUDE_PLUGIN_DATA/learned` (persistent across
  plugin updates), then a legacy plugin-dir `learned/` with existing state
  (kept, one stderr note), then the plugin default.
- **Delegation briefs**: when a task touches public prose, the adapter appends
  the enforcement contract (scan before writing or rendering) to the brief.

Every fire logs JSONL events (block/pass/render_block/state_load/state_skip and
the vector-layer events) to the platform's log sink. Fail-open posture is
unchanged: a scan error delivers, never blocks.

## Claude Code adapter

`hooks/claude_code_adapter.py` wires the gate into Claude Code through `hooks/hooks.json`. It adds no scan logic. Pass is silent. Only hard findings block. Each text blocks once. Drafts never block. Rows S1 to S6 and `humanizer NN` never block. State (seen hashes, nudged sessions) lives in `${CLAUDE_PLUGIN_DATA}`. The adapter has three modes:

| Mode | How to set it | Emits | Learning ledger |
|---|---|---|---|
| on (default) | Nothing, or any other value | The nudge, the deny, and the Stop block | Records every gated text |
| mute | `HUMANIZER_HOOKS=mute` | Nothing; a hard deny becomes a bare allow | Records every gated text |
| off | The `OFF` file, or `HUMANIZER_HOOKS=off` | Nothing; the hook exits before any scan | Records nothing |

`OFF` and `off` beat `mute`. Mute keeps the gate verdict and the ledger record. Every error exits 0.

## User-authored voice rules (issue #247, 1.19.0)

The user states a personal rule in words; ONE authoring model pass turns it into a structured rule the gate enforces deterministically. Storage: `<learned-dir>/rules.yaml` (the learned-dir chain shared with every learn tool; user data - never ships, never commits). Authoring: `/voice rule add "<sentence>"` runs the one model pass (effect/scope/pattern/max/when/level/message), prints the rule, asks `y/N`, and saves through `learn/voice_rule.py` (a preview run validates + measures the cost and writes nothing; `--confirm` writes atomically; every rejection is one `rejected:` line). The gate path spends zero per-scan model tokens: enforcement is this scan reading the file. `/voice rule list` prints id + the user's own words only; `/voice rule remove <id>` removes one rule.

Schema (extends the daneel rules shape): a `rules:` map of id -> `{message, effect, pattern, scope, level, ...}` - `effect:` `require` | `avoid` | `rate_max`; `pattern:` a regex with the daneel semantics (case-insensitive default, a literal `(?-i)` prefix disables it, a multi-line pattern compiles VERBOSE); `scope:` `line_item` (markdown bullet/numbered item text, the marker stripped) | `sentence` (the gate's ste chunking) | `paragraph` (blank-line split) | `document`; `level:` `block` | `advise`; `max:` integer >= 1 (required for rate_max); `when:` optional `{profile, situation}` binding (a rule bound to `profile: resume` fires only under `--profile resume`); `allowlist:` optional token exemption on avoid/rate_max counts only (require + allowlist is rejected at authoring); plus the recorded `cost_ms`, `added` date, and `source` (the user's original sentence).

Effects. `require`: every unit in scope must match the pattern - a single miss reads as exactly one block line (the count and the named unit together); 2-3 misses name each; more name the first 3 plus one count line. `avoid`: the daneel behavior - one finding per rule, first match wins, the near context rides. `rate_max`: matches counted per scope unit; the first unit over `max` is one finding per rule. A `block` rule joins the hard-finding law: user block lines cap at FIVE per scan; overflow becomes exactly one line, `- user rules: +N more (see /voice rule list)`. An `advise` rule never gates: its rows ride the additive `user_rules_advise` JSON key only (pass and fail rows alike), never the instruction, never `hit_count`.

Cost guard. Max 32 rules. At save time the rule's own match work is measured on a deterministic 5 KB sample - one rep in a killable child process bounded by a 2 s wall-clock window, so a catastrophic pattern is rejected without hanging (a thread cannot preempt C-level re matching; the child process can be killed). Over the 3.0 ms per-rule budget the rule is rejected with one line (32 rules x 3 ms stays under the about-100 ms perception line even on a full board); the measured ms is recorded on the rule as `cost_ms`. The loader reads the file statelessly once per scan (the daneel layer's posture), so the per-rule budget covers 32 worst-case rules.

Fail-open. An invalid rule is skipped at scan time with one logged `user_rule_skip` event; an unreadable or wrong-shaped file turns the layer off for that scan; with NO rules file every gate row is byte-identical to the pre-1.19.0 gate. The `rules.yaml` digest rides `instrument.learned_digests` whenever the file exists, so a rule change between the two scans of a paired turn voids the improvement report (the AM-15 invariance law). PyYAML is a soft dependency (lazy import, the daneel posture): without it the scan layer is off; authoring refuses with one honest line (it cannot write the file).

Precedence (the #244 semantics over user rules). `OFF` / `HUMANIZER_HOOKS=off` stop the adapter before any scan, user rules included; `mute` lets the scan run and the ledger record while a user-rule deny becomes a bare allow. The key is adapter-level: a direct gate call still scans. The `skip` gate mode counts user findings in its honest skip row. File exceptions can suppress the `user rule` and `user rules` families like any registered family. The layer runs after the situation table on purpose: a rule's own `when` binding is its filter, so a chat/email scan cannot silently drop a user rule. `voice_check.py` is untouched: user rules live in the delivery gate only (the same boundary as the gate modes and the exceptions file).

Contract suite: `tests/humanizer/test_user_rules.py` (the authoring contract, every effect, the scopes, the when-binding, advise, fail-open, the 32-rule cap, the cost guard, the overflow line, the adapter precedence, the no-rules byte-identity, and the stdlib-only shape law).

## Durability laws (issue #248, 1.20.0)

State-file forward-compat (H3). Every state-file loader pins exactly the format it accepts, and the format it accepts is the format its writer ships: voice-rules.json format 1 (`hooks/voice_tells.py` `_parse_state`), exemplar vectors format 2 (the legacy flat-cache shim upgrades pre-0.2.0 caches to 2, then pins), calibration + centroid format 1, harvest pending.json format 1, setup.json `format_version` "1.0", distilled rules.json format 1. A file WITHOUT the field predates the field and reads as its pinned value; a file carrying any other format is skipped with one honest line (stderr where the layer has one, the log channel on the gate path) - never partially applied, never silently ignored. New formats bump the field and teach the loader to read both during a migration window; the law is documented here, beside the state-file contract.

Encoding discipline (H4). Every payload code path pins `encoding="utf-8"` on text reads and writes; the contract suite greps the whole payload tree (hooks + learn) and fails on a bare `read_text()` or a text-mode `open(` without an encoding argument (binary modes are exempt). On a cp1252 Windows host an unpinned read corrupts non-ASCII state and rules text; the gate has pinned every read since 1.13.0 and the rest of the payload now matches it.

Runtime gate deadline (H6). `VOICE_GATE_DEADLINE_MS` (optional, default OFF - unset keeps every row byte-identical) bounds the wall clock between the advisory layers: past the deadline the remaining optional layers (the four-scan measure block, the linguist rows, the vector/classifier advisory signals, the style extra) are skipped and the row carries the additive `"deadline"` note `{"ms", "at"}` naming where the budget ran out. The mandatory core (regex register, STE, battery, voice rules, user rules) always runs. The same key makes the ONNX availability path refuse an in-scan model download (H9): a 120 s fetch can never fit a deadline, so the vector layer fail-opens with a log line that names the fix.

Model cache location + warm-up (H8/H9). The ONNX fallback model pair lives under the learned-state chain (`<learned-dir>/models/bge-small-en-v1.5/`; `VOICE_LEARNED_DIR` moves it like every other per-user artifact). A pre-1.20.0 cache at the legacy `HERMES_HOME/state/models` path keeps working read-only: files found there are used in place, never re-downloaded or moved; fresh installs land in the learned dir. Cold-start honesty (H9): with Ollama down and both model caches absent, the first gated scan downloads inside the scan window (bounded 120 s, digest-pinned) - that exceeds the adapter's 8 s hook window, so the hook fail-opens silently once. The fix is a one-time warm-up: run the learn build once (`/voice learn` or `python3 hooks/voice_tells.py`-backed vector build) right after install, without the deadline key set, so the model lands before any scan needs it.

Rules-layer visibility (H1/H2). The daneel rules layer (and the user rules flow beside it) treats a broken rules file as a visible error, not a silent pass: import, parse, and read failures each print exactly one stderr line, the gate stamp carries `voice_rules: "error"` while the error stands, and a valid load clears it. Rule compiles are cached per (pattern, flags) for the process, and a rules file caps at 200 rules with one plain skip line, so one giant or pathological file can neither slow the scan unbounded nor hang it (the contract suite bounds per-rule wall clock).

phrases.log rotation (H5). `learned/phrases.log` is line-capped at 200 request lines, mirroring the delivery-ledger cap: a `learn/distill_phrases.py` run that finds the log over the cap rotates it atomically to the newest lines and prints one plain line; the distill then computes from the kept window.

## Passive harvest (wave G6, consent-gated, default OFF)

`hooks/harvest.py` grows the user's reference pool from accepted final drafts,
then rebuilds every derived measurement mechanically. It spends zero model
tokens: no distill pass, no network model call, no embedding pass.

What the flag does. The hook runs only when BOTH settings exist in
`<learned>/state/setup.json` (the file `/voice-setup` owns):

    "harvest": {
      "enabled": true,
      "accepted_dir": "<directory of accepted drafts>",
      "accepted_glob": "*.md",
      "situation": "blog"
    }

`accepted_glob` and `situation` are optional. With the flag off, absent, or
without `accepted_dir`, the hook reads that one settings file and exits 0.
It costs nothing and logs nothing. Turning the flag on means: accepted
drafts in `accepted_dir` get stored in the user's own local reference pool.

Wiring. A platform never re-implements the pool append; it points its hooks
at this script:

- Session end: run `python3 hooks/harvest.py`. The hook scans
  `accepted_dir` through `accepted_glob` in sorted order and harvests the
  new drafts.
- Document acceptance: run `python3 hooks/harvest.py --file <path>` right
  after the user accepts a draft. The file must sit inside the consented
  `accepted_dir`; anything else is bad usage (exit 2).

What is stored where. One pool record per accepted draft in the reference
pool (the `VOICE_REFERENCE_DIR` chain): `<sha256(text)[:16]>.txt` beside the
per-document vector JSON. The vector carries a provenance row: source
`harvest`, the UTC timestamp, the word count, and the situation tag. An
exact sha256 duplicate skips silently (idempotent append). A draft under
the battery's 500-word document floor skips with one line. The hook stores
only in the user's learned-state chain. It never touches repository files.

What never happens. Nothing harvested is transmitted anywhere. No model
distill runs. No repository file is written. The script contains no
document text. After pool growth the hook calls the shared `rebuild_pool()`
body of `learn/regenerate.py`: stale pool vectors recompute from the stored
text and the bands rebuild into `learned/state/voice-bands.json`. That
rebuild is pure local compute. If the regenerate pass is absent (older
install), the hook prints one notice line and skips it; it never errors.

Band approvals. The refreshed bands are advisory rows and update silently.
A budget-override band (`aphorism`: `max_per_section`, `max_per_piece`) is
the only band kind that can change a fail line, so its refreshed candidate
never lands silently: the candidate and the active numbers are written as
pending rows into `learned/state/band-approvals.json` with a plain-words
note, and the old budget stays active. The candidate is the pool maximum
shrunk toward the active budget with the plugin's own k/(k+5) shape
(k=5), rounded up, never below 1 (methodology ruling, 2026-11-28). The
pending row carries the raw maximum beside the shrunk number. The note
names the pool size: a small pool reads a start-value line, a larger one
reads a tracks-most or nearly-all line. The user promotes them explicitly:

    python3 hooks/harvest.py --approve-bands

This writes the approved numbers into the runtime state file
(`<HERMES_HOME>/state/voice-rules.json`, override `VOICE_RULES_STATE`)
under the source name `harvest-bands`. That is a data write only; gate code
never changes. Until the approval the old budget stays active.
