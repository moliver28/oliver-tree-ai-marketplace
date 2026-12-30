#!/usr/bin/env python3
"""spawn-cost setup: collect data, verify structure, write calibration, print the 30-word lesson.

Read-only over telemetry; writes only to the spawn-cost data dir.
"""
from __future__ import annotations

import argparse
import time
from collections import defaultdict

from spawn_cost_lib import (
    breakeven,
    data_dir,
    find_telemetry_files,
    lesson_line,
    load_calls,
    load_json,
    save_json,
    session_stats,
    statistics,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since-days", type=float, default=90.0)
    ap.add_argument("--keep-prices", action="store_true", help="preserve hand-verified price blocks")
    args = ap.parse_args()

    out = data_dir()
    out.mkdir(parents=True, exist_ok=True)
    cal_path = out / "calibration.json"
    prior = load_json(cal_path) if args.keep_prices else {}
    cutoff = time.time() - args.since_days * 86400

    buckets = defaultdict(list)
    models = set()
    cache_shares = []
    n_sessions = 0

    # one pass: group calls by (sid, src, model)
    sessions = defaultdict(list)
    for f in find_telemetry_files():
        if f.stat().st_mtime < cutoff:
            continue
        for sid, src, model, ts, usage, names in load_calls(f):
            models.add(model)
            sessions[(sid, src, model)].append((ts, usage, names))

    per_model = defaultdict(list)
    all_steps = []
    per_tool = defaultdict(list)
    for (sid, src, model), group in sessions.items():
        st = session_stats(group)
        if not st:
            continue
        n_sessions += 1
        cache_shares.append(st["cacheReadShare"])
        per_model[(src, model)].append(st)
        all_steps.extend(st["bloatList"])
        for nm, v in st["stepObs"]:
            per_tool[nm].append(v)

    step_costs = {}
    if all_steps:
        step_costs["_perStep"] = _q(all_steps)
    for nm, vals in per_tool.items():
        if len(vals) >= 3:
            step_costs[nm] = _q(vals)

    cal = {
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "models": sorted(models),
        "sessionsAnalyzed": n_sessions,
        "cacheReadShare": round(statistics.median(cache_shares), 4) if cache_shares else None,
        "cachePriceRatio": prior.get("cachePriceRatio"),
        "cachePriceRatioByModel": prior.get("cachePriceRatioByModel") or {},
        "usdPerMTok": prior.get("usdPerMTok") or {},
        "sources": prior.get("sources") or {},
        "stepCosts": step_costs,
        "perModel": {},
    }
    for (src, model), sums in per_model.items():
        cal["perModel"].setdefault(model, {})[src] = {
            "sessions": len(sums),
            "setupTokens": int(statistics.median(s["setupTokens"] for s in sums)),
            "bloatPerStep": int(statistics.median(s["bloatMedian"] for s in sums)),
            "outputPerStep": int(statistics.median(s["outputPerStep"] for s in sums)),
        }

    main_m = cal["perModel"].get(cal["models"][0], {}).get("main", {}) if cal["models"] else {}
    S = main_m.get("setupTokens")
    B = (step_costs.get("_perStep") or {}).get("p50")
    c = cal["cachePriceRatio"] or 0.19
    be = breakeven(S, B, c) if S and B else None
    cal["lesson"] = lesson_line(S, B, be, c)
    save_json(cal_path, cal)
    print(cal["lesson"])
    return 0


def _q(vals):
    return {
        "n": len(vals),
        "p50": int(statistics.median(vals)),
        "p90": int(statistics.quantiles(vals, n=10)[-1]) if len(vals) >= 10 else None,
    }


if __name__ == "__main__":
    raise SystemExit(main())
