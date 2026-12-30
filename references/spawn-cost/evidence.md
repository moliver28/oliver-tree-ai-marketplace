# spawn-cost — tool-effectiveness evidence (repo-side; never ships in the payload)

Reference machine: Windows 11, Python 3.15, Node 24, ZCode (GLM-5.3-Flash), 2026-12-29.
All numbers measured on the owner's machine during the build session; telemetry set = 3 ZCode
rollout files, 167 steps (90-day window).

## Measured effectiveness

| Recipe | Evidence (in → out) |
|---|---|
| Zero-inference calibration | setup.py on 3 rollout files: 42,144 main / 26,217 subagent setup tokens, 881–947 tok/step, cache share 96.9% — written to `~/.spawn-cost/calibration.json` in one pass, no model in the loop |
| The 30-word lesson | 28 words, 5th-grade reading level, on the reference data: "A new agent starts with 43k tokens. Every step adds about 909 more. Stay under 63k tokens total, then start fresh or shrink. decide.py has exact numbers." (limit = C\* = S + √(2S·B/c), the cost-optimal total context; assert ≤30 words in `lesson_line`) |
| decide.py tool-mix estimate | `--tools "Read:4,Bash:6"` → B=832/step, T=10 → KEEP INLINE (breakeven 27 steps = 22.5k tok of work); matches the personal build's independent implementation (same verdict shape; breakeven 31 steps at its own B=607) |
| k* worker length | kstar 16.2 / 9.3 / 5.1 steps at 1k/3k/10k bloat (S=26.2k, c=0.2) — identical to the personal build's independent implementation (16.2 / 9.3 / 5.1) |
| Model tiering | `--model-ratio 0.11` → SPAWN, 87.4% cheaper at T=6 (personal build: 87–90% at same ratio) |
| Disposable noise | `--noise 30000` → SPAWN (150k inline vs 41.9k spawn) |
| Prompt-surface compression | The same design applied to its origin skill: SKILL.md 8,643 → 3,100 B (−64%), description −42%, hook context −20% — all verified still green post-compression |

## Latency law declaration (AGENTS.md ruling 2026-12-15)

`hooks/spawn-gate.mjs`: budget declared **inline advisory gate ≤ 250 ms**. Measured (n=20,
win32): p50 203 ms, p90 214 ms, max 221 ms — 95% Node process startup; gate logic (one
calibration read + closed-form scan) is <5 ms. Dispatch-time gate must run before the call,
so it stays inline; the budget is the whole process, and the 250 ms ceiling holds with margin.

`hooks/cost-gate.mjs`: budget declared **opt-in inline gate ≤ 250 ms**. Measured on the shipping
copy (n=20, win32): armed p50 90 ms, p90 126 ms, max 185 ms; disarmed (the default — the gate is
inactive until `budget.py --set`) p50 117 ms, p90 147 ms, max 174 ms. Node startup dominates;
the incremental tail-read of telemetry is <10 ms. The 250 ms ceiling holds in both states.

## Data sources & provenance

- ZCode rollout JSONL (`~/.zcode/cli/rollout/model-io-*.jsonl`): per-call
  `response.usage` (input/output/cacheRead/cacheWrite), `querySource` (main_turn/subagent),
  delta messages with `toolName` — per-step tool attribution.
- Claude Code transcripts (`~/.claude/projects/*/*.jsonl`): `message.usage`,
  `content[].type=="tool_use"` names, `isSidechain` → subagent. Best-effort parser, not
  verified on this machine (no Claude Code data present) — marked UNKNOWN until a Claude Code
  machine confirms.
- Provider prices: `usdPerMTok` / `cachePriceRatioByModel` stay UNKNOWN until verified against
  the provider's official pricing page; the setup output teaches the user this rule.
- Coding-plan quota weighting per model: UNKNOWN everywhere until dashboard burn is verified.

## Known limits (disclosed)

- Telemetry loaders are format-tolerant but only two CLI formats are implemented; an unknown
  format yields "Not enough local data yet" and no calibration.
- Subagent setup is the *smallest observed spawn* (closest to pure harness setup); inherited
  context inflates it, never deflates.
- The lesson's breakeven uses the main-context setup and the overall per-step median; a task
  with p90-heavy steps needs explicit `--bloat`.
- The cost-gate enforces tokens only (USD is display-only while any involved model's prices are
  UNKNOWN); it counts telemetry appended after `--set` — offsets are seeded at arm time with
  forward-slash keys, so a key mismatch would under-count, never double-count.
