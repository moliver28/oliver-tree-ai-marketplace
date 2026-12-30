#!/usr/bin/env python3
"""spawn-cost budget: session spend, brief cutoff clause, cost-gate arming. Zero LLM inference.

Exit 0 = ok, 2 = missing data/prices (UNKNOWN never moves money).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time

from spawn_cost_lib import data_dir, find_telemetry_files, load_calls, load_json, save_json


def prices(cal, model):
    return (cal.get("usdPerMTok") or {}).get(model) or {}


def bucket(cal, model):
    pm = (cal.get("perModel") or {}).get(model)
    if isinstance(pm, str):
        pm = json.loads(pm) if pm else {}
    sub = (pm or {}).get("subagent") or (pm or {}).get("main") or {}
    if isinstance(sub, str):
        sub = json.loads(sub)
    return sub or {}


def blended(cal, model):
    """(usd_per_tok, tok_per_step) from the model's measured usage mix (bloat = fresh in,
    cached re-reads from cacheReadShare, output from outputPerStep)."""
    sub, p = bucket(cal, model), prices(cal, model)
    if not (sub and p):
        return None, None
    b = sub.get("bloatPerStep") or 900
    o = sub.get("outputPerStep") or 800
    share = min(cal.get("cacheReadShare") or 0.94, 0.99)
    cached = b * share / (1 - share)
    usd_step = (b * p["input"] + cached * p["cacheRead"] + o * p["output"]) / 1e6
    tok_step = b + cached + o
    return usd_step / tok_step, tok_step


def cutoff_tokens(cal, model, usd):
    per_tok, _ = blended(cal, model)
    if not per_tok:
        return None
    return max(1000, math.floor(usd / per_tok / 1000) * 1000)


def spend(files):
    out = {}
    for f in files:
        for _sid, _src, model, _ts, usage, _names in load_calls(f):
            u = out.setdefault(model, {"in": 0, "out": 0, "cr": 0, "cw": 0})
            u["in"] += usage["inputTokens"]
            u["out"] += usage["outputTokens"]
            u["cr"] += usage["cacheReadTokens"]
            u["cw"] += usage["cacheWriteTokens"]
    return out


def usd_spend(per_model, cal):
    total = 0.0
    for model, u in per_model.items():
        p = prices(cal, model)
        if not p:
            return None
        fresh = max(0, u["in"] - u["cr"] - u["cw"])
        total += (fresh * p["input"] + u["cr"] * p["cacheRead"] + u["cw"] * p["input"] + u["out"] * p["output"]) / 1e6
    return total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--clause", action="store_true", help="one-line Budget line for a subagent brief")
    ap.add_argument("--usd", type=float)
    ap.add_argument("--tok", type=int, help="explicit token cap (caps --clause/--set)")
    ap.add_argument("--set", dest="arm", action="store_true", help="arm cost-gate")
    ap.add_argument("--clear", action="store_true", help="disarm cost-gate")
    ap.add_argument("--status", action="store_true", help="spent in the newest telemetry file")
    args = ap.parse_args()

    d = data_dir()
    cal = load_json(d / "calibration.json")
    model = args.model or next(iter(cal.get("perModel") or {}), None)
    if not model:
        print("budget: no perModel data — run setup.py first (exit 2)", file=sys.stderr)
        return 2

    if args.clear:
        for name in ("budget.json", "cost-gate-state.json"):
            (d / name).unlink(missing_ok=True)
        print("cost-gate disarmed")
        return 0

    if args.status:
        files = sorted(find_telemetry_files(), key=lambda p: p.stat().st_mtime)
        if not files:
            print("budget: no telemetry files found", file=sys.stderr)
            return 2
        per_model = spend([files[-1]])
        tok = sum(u["in"] + u["out"] for u in per_model.values())
        usd = usd_spend(per_model, cal)
        line = f"{files[-1].name}: {tok:,} tok" + (f" ~ ${usd:.4f}" if usd is not None else " (prices UNKNOWN - tokens only)")
        armed = load_json(d / "budget.json")
        if armed:
            st = load_json(d / "cost-gate-state.json")
            gated = sum((m.get("in") or 0) + (m.get("out") or 0) for m in (st.get("spent") or {}).values())
            line += f" | armed limit {armed.get('limitTok', 0):,} tok; gated spend {gated:,} tok"
        print(line)
        return 0

    if args.clause or args.arm:
        cutoff = args.tok
        if args.usd:
            if not prices(cal, model):
                print(f"budget: prices UNKNOWN for {model} — verify the provider pricing page, then set usdPerMTok + sources in calibration.json (exit 2)", file=sys.stderr)
                return 2
            cut = cutoff_tokens(cal, model, args.usd)
            if not cut:
                print("budget: no usage mix for the model — run setup.py first (exit 2)", file=sys.stderr)
                return 2
            cutoff = min(cutoff, cut) if cutoff else cut
        elif not cutoff:
            print("budget: need --usd or --tok", file=sys.stderr)
            return 2

        if args.clause:
            est = args.usd
            if est is None and prices(cal, model):
                per_tok, _ = blended(cal, model)
                est = cutoff * per_tok if per_tok else None
            print(f"Budget: stop at {cutoff:,} tokens" + (f" (~${est:.2f})" if est is not None else "") + f" on {model} — write findings to your task file and end.")
            return 0

        # --set: arm; offsets seed current telemetry sizes so only new spend counts
        offsets = {str(f).replace("\\", "/"): f.stat().st_size for f in find_telemetry_files()}
        save_json(d / "budget.json", {"limitTok": cutoff, "limitUsd": args.usd, "model": model,
                                      "armedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
        save_json(d / "cost-gate-state.json", {"offsets": offsets, "remainders": {}, "spent": {}})
        print(f"cost-gate armed: deny past {cutoff:,} tok" + (f" (~${args.usd:.2f})" if args.usd else "")
              + f" on {model}; clear with --clear.")
        return 0

    print("budget: nothing to do — try --clause / --set / --status / --clear", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
