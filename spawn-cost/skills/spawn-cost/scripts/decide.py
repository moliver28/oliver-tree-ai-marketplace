#!/usr/bin/env python3
"""spawn-cost decide: spawn-vs-inline, worker length, tiering — closed-form, zero inference.
All sizes in tokens (1 step = B tokens). Exit 0 = spawn, 1 = inline, 2 = config error."""
from __future__ import annotations

import argparse
import sys

from spawn_cost_lib import (
    best_plan,
    breakeven,
    c1_single,
    data_dir,
    kstar,
    load_json,
)

BLOAT_CLASSES = {"light": 1000, "medium": 3000, "heavy": 10000}


def fmt(n):
    if n >= 1_000_000:
        return f"{n/1e6:.2f}M"
    if n >= 1000:
        return f"{n/1e3:.1f}k"
    return f"{n:.0f}"


def section(cal, name, model=None):
    per_model = cal.get("perModel") or {}
    if model and model in per_model:
        return per_model[model].get(name) or {}
    return next(iter(per_model.values()), {}).get(name) or {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--setup", "-S", type=int)
    ap.add_argument("--bloat", "-B", type=int)
    ap.add_argument("--steps", "-T", type=int)
    ap.add_argument("--cache", "-c", type=float)
    ap.add_argument("--model-ratio", "-m", type=float, default=1.0)
    ap.add_argument("--handoff", type=int, default=1000)
    ap.add_argument("--model", help="calibration model key")
    ap.add_argument("--source", choices=["main", "subagent"], default="subagent")
    ap.add_argument("--kstar", action="store_true")
    ap.add_argument("--noise", type=int)
    ap.add_argument("--remaining", type=int, default=20)
    ap.add_argument("--tools", help='task as tool mix, e.g. "Read:4,Bash:6"')
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    cal = load_json(data_dir() / "calibration.json")

    c = args.cache
    if c is None:
        model_name = args.model or next(iter(cal.get("perModel") or {}), None)
        c = (cal.get("cachePriceRatioByModel") or {}).get(model_name) or cal.get("cachePriceRatio") or 0.19

    S = args.setup
    if S is None:
        S = section(cal, args.source, args.model).get("setupTokens")
    if args.kstar:
        if not S:
            print("decide: no setup known — run setup.py first (exit 2)", file=sys.stderr)
            return 2
        print(f"Setup S={fmt(S)} tok cache c={c} -> k* = sqrt(2S/(cB)):")
        for name, b in BLOAT_CLASSES.items():
            k = kstar(S, b, c)
            print(f"  {name:6s} B={fmt(b):>5s} tok/step -> k* = {k:5.1f} steps = {fmt(b * k)} tok of work/worker")
        return 0

    if args.noise is not None:
        if not S:
            print("decide: no setup known — run setup.py first (exit 2)", file=sys.stderr)
            return 2
        inline_noise = args.noise * (1 + args.remaining * c)
        spawn_cost = args.model_ratio * S * (1 + 3 * c)
        verdict = "SPAWN (noise disposable)" if spawn_cost < inline_noise else "INLINE (noise cheap enough)"
        print(f"noise test: dump {fmt(args.noise)} tok, {args.remaining} main steps left -> "
              f"inline {fmt(inline_noise)} vs spawn {fmt(spawn_cost)} -> {verdict}")
        return 0 if "SPAWN" in verdict else 1

    B = args.bloat
    T = args.steps
    if args.tools:
        sc = cal.get("stepCosts") or {}
        total = 0
        weighted = 0.0
        unknown = []
        for part in args.tools.split(","):
            name, _, cnt = part.strip().rpartition(":")
            if not cnt.isdigit():
                name, cnt = part.strip(), 1
            entry = sc.get(name.strip()) or sc.get("_perStep")
            if entry:
                weighted += entry["p50"] * int(cnt)
                total += int(cnt)
            else:
                unknown.append(name.strip())
        if not total:
            print("decide: no known tools and no _perStep baseline — run setup.py first", file=sys.stderr)
            return 2
        B = int(weighted / total)
        T = total
        if unknown:
            print(f"  note: unknown tools fell back to _perStep: {', '.join(unknown)}")
    if B is None:
        B = section(cal, args.source, args.model).get("bloatPerStep") or 3000
    if T is None:
        print("decide: --steps or --tools required", file=sys.stderr)
        return 2

    C1 = c1_single(S, B, T, c)
    N_best, CN = best_plan(T, S, B, c, args.model_ratio, args.handoff)
    k_opt = max(1, round(T / N_best))
    ks = kstar(S, B, c)
    be = breakeven(S, B, c, args.model_ratio, args.handoff)
    spawn_wins = CN < C1
    best, worst = (CN, C1) if spawn_wins else (C1, CN)
    pct = round(100 * (1 - best / worst), 1)

    if args.json:
        import json
        print(json.dumps({
            "verdict": "spawn" if spawn_wins else "single",
            "exit": 0 if spawn_wins else 1,
            "S": S, "B": B, "T": T, "c": c, "m": args.model_ratio,
            "singleCost": round(C1), "workersCost": round(CN),
            "N*": N_best, "k_per_worker": k_opt, "k*": round(ks, 1) if ks else None,
            "breakevenSteps": be,
            "taskWorkTokens": round(B * T),
            "breakevenTokens": round(B * be) if be else None,
            "kstarTokens": round(B * ks) if ks else None,
        }, indent=2))
    else:
        print(f"S={fmt(S)} tok setup | {fmt(B)} tok/step | task {T} steps = {fmt(B * T)} tok of work | c={c} m={args.model_ratio}")
        print(f"  inline single agent : {fmt(C1)} tok-equiv")
        print(f"  {N_best} workers x {k_opt} steps (k*={ks:.0f} steps = {fmt(B * ks)} tok/worker): {fmt(CN)} tok-equiv")
        if be:
            print(f"  breakeven: spawn wins past {be} steps = {fmt(B * be)} tok of work")
        print(f"  VERDICT: {'SPAWN subagents' if spawn_wins else 'KEEP INLINE'} ({pct}% vs worst plan)")
    return 0 if spawn_wins else 1


if __name__ == "__main__":
    sys.exit(main())
