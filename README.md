# Oliver Tree AI Marketplace

Private index of reusable system assets for pointing ANY AI tool (Claude, Codex, other Hermes profiles) at, without copy-pasting prompts each session.

## Index

| Asset | Path | Use |
|---|---|---|
| /voice plugin (canonical voice system) | `humanizer/` | Learn a voice profile with deterministic tools, rewrite copy via `/voice`, quiet tell gate on delivery; the gate also reports voice-fit to the user's clean-corpus centroid and source fidelity (`--source`, zero tokens), `/voice learn-edit` teaches the plugin from hand-edited deliveries, `/voice fit` prints the advisory stylometry table (`learn/voice_fit.py`: surface stats + Burrows' Delta vs the learned sample, parity-pinned to the sitefactory P18 block, never gates), the opt-in `/voice --contextual-review` notes store (`learn/contextual_notes.py`: once-then-remember/apply per situation/profile pair, off by default; the provider-disclosure line prints before the one distillation pass, then every later run applies the stored advisory notes mechanically; the notes never gate), the /voice rewrite reads its voice brief first (`learn/voice_brief.py`: plain-words drafting targets machine-computed from the user's own measured bands, at most 2 contrastive pairs - good shape quoted from the private pool at runtime against a fixed labeled synthetic AI-register counterexample - and at most 3 chunk-grain reference passages retrieved from the pool's retrieval index (`learn/voice_retrieval.py --index` builds the sha256-keyed cache beside the pool, measured-once, keys + measures only, never text; stateless, fail-open, pool text runtime-only and never in the repo; zero gate-path), the opt-in `/voice --best-of-n` polish pass scores n candidate rewrites with a deterministic three-component reranker (`learn/voice_rerank.py`: battery z-distance + Burrows' Delta + classifier swing; the cost line prints before the n model passes, the score table reports verbatim, only the rank-1 winner goes to the gate; stateless, zero-model, zero gate-path; the composite weights are OWNED CONVENTION, confirmed at mo-review), on a gate fail the flow ranks the repair contract first (`learn/repair_rank.py`: the gate's unsuppressed findings ordered by a documented composite severity - family tier + classifier-score delta + paragraph voice-fit drop, each component fail-open from the user's own learned artifacts; the flow repairs the rank-1 instruction in one targeted pass, then re-gates, and the leftovers report as-is; deterministic, stateless, zero-model, zero gate-path; the tier table and the composite weights are OWNED CONVENTION, confirmed at mo-review); every gate row also carries an additive instrument stamp (rule-set version, battery measure-set version, learned-state file digests or the literal none, surface, situation, profile - finding AM-15) so a paired fail-then-pass turn can prove instrument invariance, and the repair re-run can carry the per-output improvement report in the approved event grammar only (k tells removed (families: ...); gate now passes; below the 5-word floor the exact line too short to measure: N words < 5; no averages, rates, percentages, corpus rows, or classifier fields - rulings P1/P2/P3/P4, 2026-12-05, the one-sentence measurement protocol), and `/voice-setup` is the install experience (machine bench, measurement-level picker against the user's delay budget, per-situation voice learning with pooled + shrunk situation factors, plain-words report), `/voice-fit` prints the on-demand gestalt report of the 123-row battery (117 per-text spec rows plus the 3 corpus rows and the 3 detection-method rows) (`learn/voice_battery.py`: one band per level plus the overall band, each row mapped to an edit class, bands from the user's own profile; closed R0/R1 lists only, about 5.6 KB, one PROVENANCE row per list; the gate carries the battery fast core only, one marker fail line, pass line byte-identical; the report surface also reads text-layer PDFs through the opt-in `pypdf` extra (`learn/pdf_text.py`: without the reader a PDF prints one install hint and is skipped, no OCR claim), and `learn/regenerate.py` is the one scripted pass that rebuilds every derived artifact from source data; detector thresholds load from the learned-state chain at scan time, never code constants; the passive harvest loop (`hooks/harvest.py`, wave G6, consent-gated, default OFF) can append accepted drafts to the private reference pool and rebuild the derived measurements mechanically with zero model calls; a fail-affecting budget band never moves without the explicit `hooks/harvest.py --approve-bands` approval; the private pool can also move to the store backend (`learn/voice_store.py`, issue #172: one client, two backends - the `files` default is byte-identical, and the OFF-by-default `store` backend keeps canonical rows keyed by the full sha256 of the LF-normalized text with the Parquet mirror at the store root and one machine-local DuckDB query file per machine, plus the idempotent `--import`, the rollback `--export`, the union `--merge` (newer `stored_at` wins, OWNED CONVENTION), `--verify`, and `--status`; `VOICE_STORE_BACKEND`/`VOICE_STORE_DIR` select it, the `duckdb` library lazy-imports with one install hint, scan hooks never touch the store, and no migration executes until the owner runs it on their own machine); and the Tier B local-runtime extras (issue #174: three opt-in learn-side tools that alter the model's internal process on a local open-weights runtime only - `learn/voice_steer.py` builds content-matched steering vectors with held-out-split calibration and digest-keyed cache rows, `learn/voice_adapter.py` is the adapter training wrapper + digest-refusing loader (the plugin never trains and never ships weights), `learn/voice_decode.py` writes the closed register ban list as a decode profile and runs the paragraph-grain guided-decode loop; all OFF by default, fail-open without the `VOICE_LOCAL_RUNTIME` adapter, learned-state data only, the shipped gate never reads them or their advisory rows)); the 1.16.0 wave adds the four-scan measures block on every gate row (`hooks/gate_measures.py`: depth-2 politeness, adjacent-pair overlap, MATTR-50 drop vs the shipped pool mean, concreteness mean + coverage - about 0.3 ms at the median against the 20 ms scan budget, absent keys drop out, advisory only) and the opt-in style-embedding extra (`hooks/style_embed.py`: one env key enables a style_match advisory field and self-installs pinned wheels + the pinned release-asset model bundle into a user-writable cache on first enable; disabled = byte-identical row, onnx stack never imports); and `/voice rule add|list|remove` writes user-authored voice rules (issue #247: say the rule in words; ONE authoring model pass translates it, y/N confirm saves it to the learned dir's `rules.yaml` - max 32 rules, save-time cost guard of 3.0 ms per rule on a 5 KB sample; the gate enforces deterministically at zero per-scan tokens with require/avoid/rate_max effects over line_item/sentence/paragraph/document scopes, block lines capped at five plus a "+N more (see /voice rule list)" overflow line, advise rows advisory only, OFF/mute precedence per the #244 semantics, and with no rules file every gate row byte-identical). The owner's personal voice artifacts were removed from this mirror (de-personalization, 2026-11-21); the shipped plugin is fully generic. |
| Engineering workflows | `engineering/` | codebase-inspection, llm-integration, node/python debuggers, meta-decision, prompt-engineering, deliberation, iit-hci-integration. |
| Research workflows | `research/` | grounded-citations, document-to-action-items, meeting-action-items, nlp-analyst, academic, literature-review. |
| Prompt engineering | `engineering/prompt-engineering/` | COSTAR prompt optimization with evidence-based technique selection; explains every change it makes. |
| Deliberation | `engineering/deliberation/` | Multi-perspective stress-test: initial analysis, simulated stakeholder reactions from parallel subagents, refined conclusion. |
| IIT+HCI integration | `engineering/iit-hci-integration/` | Discovers the agent CLI's components at runtime, maps workflow gaps, wires dual-layer enforcement. |
| File query | `engineering/file-query/` | Query-first file access: extract exact slices (md, JSON, CSV, YAML/TOML, PDF, HTML, archives, sqlite, lockfiles) via CLI query tools; command-output compression (git, logs, lint, infra CLIs); batch exec (dir flags, `fd -x/-X`); session/memory queries; tool-error recovery (retry/scope discipline, silent-no-op verify); in-place CRUD; installer/updater (`engineering/file-query/install.sh`); optional one-shot insert into CLAUDE.md/AGENTS.md. |
| Academic sourcing | `research/academic/` | Parallel scholarly database search; peer-review status, evidence hierarchy, citation rigor. |
| Literature review | `research/literature-review/` | FSM-based systematic review protocol: scoping through PRISMA-style reporting. |
| Decision advisor plugin | `decision-advisor/` | `/decide` and the decision-advisor agent run the meta-decision pipeline on one-way doors; pairs with `engineering/meta-decision/`. |
| UX research operations plugin | `uxr-plugin/` | Full UXR ops: study tickets, specs, recruitment, interview scripts, reports, decks; 16 `/uxr-*` commands, 3 skills, fail-open local analytics hooks. |
| Spawn-cost gate plugin | `spawn-cost/` | Measures your own agent telemetry (setup per spawn, tokens per step by tool, cache share, models seen), then answers spawn-vs-inline, worker length, and model tiering with closed-form math; zero LLM inference; one 30-word lesson on first setup; opt-in live budget — `budget.py --set` arms a gate that stops the agent past a token limit, `--clause` prints a per-brief cutoff. |
| Triage of everything else | `catalog.md` | Assessed: move-port / list / exclude, with reasons. |
| Provenance ledger | `PROVENANCE.md` | Origin verification per published asset; removals and folds documented |

## Install (Claude Code)

```
claude plugin marketplace add moliver28/oliver-tree-ai-marketplace
claude plugin install humanizer-voice@oliver-tree-ai-marketplace
claude plugin install decision-advisor@oliver-tree-ai-marketplace
claude plugin install uxr-plugin@oliver-tree-ai-marketplace
claude plugin install spawn-cost@oliver-tree-ai-marketplace

Updates (run after any release note here):
```
claude plugin update humanizer-voice@oliver-tree-ai-marketplace
claude plugin update decision-advisor@oliver-tree-ai-marketplace
claude plugin update uxr-plugin@oliver-tree-ai-marketplace
claude plugin update spawn-cost@oliver-tree-ai-marketplace
```

Then one onboarding pass (`humanizer/learn/VOICE_ONBOARDING.template.md`), after which `/voice <text>` works everywhere. Consumable from any other AI tool by pointing it at `CLAUDE.md` in this repo.

## Install (agent-host runtime, one command)

For a Hermes-style agent host (pre-send/pre-write hooks + scanner shims), a single idempotent script replaces the manual multi-step wiring; safe to re-run on every plugin update (timestamped backups in `~/.hermes/cache/scratch/` if anything is overwritten, dirty-block/clean-pass probes must pass or the script exits 1):

```
sh scripts/install-runtime.sh                      # with an existing checkout at ~/ai-marketplace
REPO_DIR=$HOME/ai-marketplace HOOKS_DIR=~/.hermes/agent-hooks sh scripts/install-runtime.sh
```

First install clones the repo shallow (`--depth 1`) so setup stays fast. `voice-gate.py` (the host-side hook-decision logic) is runtime-owned and never touched by the script; see `humanizer/hooks/HOOKS.md` for what it does.

Runtime voice-rules layer (optional, one step): point the gate at a named-regex YAML (`pattern`, `severity`, optional `fix`, `message`, `allowlist`) per host and every scan adds those standing voice rules on top of the embedded register:

```
DANEEL_RULES_YAML=~/.hermes/scripts/daneel_style_rules.yaml python3 humanizer/hooks/gate.py --surface public < text.md
```

Resume-mode scan: add `--profile resume` (ATS exemptions per the humanizer skill's document-type condition logic: labeled section lines and Title Case headings; everything else still enforced).

## Verify

```
python3 scripts/verify.py
```

Exit 0 = manifests parse, all skills carry frontmatter, the delivery gate demonstrably fails sloppy text and passes clean text, the learn tools behave deterministically on fixture corpora, and the de-personalization token scan is clean. Run before any publish claim.

## Pairing rule

Profile sets register and structure; the tell scan plus the aphorism budget (max one kicker per section, at most three per piece; enforced mechanically since the wave H-C build) gate the pass before delivery. Enforcement code lives inside the plugin: `humanizer/hooks/` (gate, scanner, pattern register), learn tools in `humanizer/learn/`.

## Out of scope (pointed, not stored here)

- **corpus-kb**: local RAG/KG/SQL corpus. Code and docs at `moliver28/corpus-kb` (public repo); live data in `~/.corpus-kb/corpus.db`. Do NOT copy corpus content into this marketplace; tools connect directly.
- **Obsidian vault**: KB notes live in `moliver28/obsidian-vault`. Referenced by wikilink, never copied here.
- **Owner's personal voice artifacts** (voice spec, register, exemplar vectors, calibration, runtime hook adapter, real article briefs): removed from this public mirror by the de-personalization ruling (2026-11-21) and archived privately outside this repo. The shipped plugin is the generic engine; per-user artifacts are built at runtime into `humanizer/learned/`.

## Canonical copy policy

The canonical copies live in the Hermes skill directories; this repo mirrors them. When a skill updates, re-copy it here in the same pass (same rule as profile propagation in humanizer's maintenance note). This repo is the distribution target for external tools; do not fork edits here first.
