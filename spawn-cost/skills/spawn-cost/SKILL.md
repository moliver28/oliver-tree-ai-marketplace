---
name: spawn-cost
description: Spawn-cost gate — whether to spawn subagents, how many, how long, which model tier, from measured telemetry (zero inference). First load runs setup.py once and prints a <=30-word lesson. Use when the user says: 'should I spawn a subagent', 'delegate this', 'how much is one step'.
---

# spawn-cost

Deterministic spawn-economics for any agent CLI. Zero LLM inference.
Data in `~/.spawn-cost/` (env override `SPAWN_COST_DATA`).

## First load on a machine (run once)

```bash
python "<plugin>/skills/spawn-cost/scripts/setup.py"
```

- Collects: setup-per-spawn, tokens-per-step (overall + per tool), cache
  share, models seen (from local session telemetry), prints ONE
  <=30-word lesson using the user's own numbers.
- Prices: script stamps UNKNOWN until verified — verify the provider's
  official pricing page via web, then set
  `usdPerMTok` + `cachePriceRatioByModel` + `sources` in
  `~/.spawn-cost/calibration.json` (value + stamp in the same edit).

## Every decision

```bash
python "<plugin>/skills/spawn-cost/scripts/decide.py" --tools "Read:4,Bash:6"
python decide.py --kstar                      # worker length per bloat class
python decide.py --noise 30000 --remaining 20 # disposable-noise test
```
Exit 0 = spawn, 1 = inline, 2 = no data yet (run setup.py).

## Math

S=setup tok/spawn, B=tok/step, T=steps, c=cache price ratio, m=model ratio.

```
C1(T)   = S + B·T + c·(T·S + B·T(T-1)/2)                       # single agent
CN(T,N) = N·m·(S + B·k + c·(k·S + B·k(k-1)/2)) + H·N,  k=T/N   # workers, fresh context each
k* = sqrt(2S/(c·B))     # worker length; breakeven = numeric scan in decide.py
```

## Rules

1. Cite a decide.py verdict before any dispatch; quote the line.
2. No source = UNKNOWN; never decide on it. Measured constants only from local telemetry.
3. Prices >30d or money-moving verdicts: re-verify official pricing page; value + source stamp in same edit.
4. Same-model: spawn only past breakeven, huge disposable noise, or independent parallel chunks.
5. Model tiering beats step economics — verify prices before trusting tier verdicts.

## The 30-word lesson (template setup.py prints; keep under 30 words)

```
{S} tokens per spawn, {B} per step. Subagents win past {BE} steps. Run decide.py --tools before dispatching.
```
