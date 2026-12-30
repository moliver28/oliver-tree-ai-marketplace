# Changelog

All notable changes to spawn-cost. One `## [X.Y.Z]` heading per release, newest first.

## [0.1.0] - 2026-12-29

Initial publication.

- `skills/spawn-cost/scripts/`: `spawn_cost_lib.py` (data-dir resolution, telemetry loaders for
  ZCode rollout JSONL and Claude Code project transcripts, cost math), `setup.py` (one-pass
  calibration builder + the <=30-word lesson), `decide.py` (spawn-vs-inline, k* worker length,
  disposable-noise test, tiering via `--model-ratio`).
- `hooks/spawn-gate.mjs` + `hooks/hooks.json`: PreToolUse `Agent|Task` gate injecting live
  constants before any dispatch; advisory, fail-open.
- `hooks/cost-gate.mjs` + `skills/spawn-cost/scripts/budget.py`: opt-in live budget —
  `budget.py --set` arms a PreToolUse gate that exit-2 denies tool calls once
  telemetry-appended tokens pass the limit; `--clause` prints a per-brief token cutoff from
  verified prices + the model's measured mix; `--status` reports session spend.
- Lesson and decide output speak tokens, not steps (breakeven/worker reported as tok of work).
- Manifests: plugin.json, marketplace entry, README/catalog/PROVENANCE rows.
- Origin: authored here (Michael Oliver + ZCode agent); constants from local telemetry only.
