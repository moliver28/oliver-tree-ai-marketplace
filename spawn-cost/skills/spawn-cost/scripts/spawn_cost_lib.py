#!/usr/bin/env python3
"""spawn-cost shared library: data-dir resolution, telemetry loaders, cost math."""
from __future__ import annotations

import json
import os
import statistics
from pathlib import Path

CHARS_PER_TOKEN = 3.8


def data_dir() -> Path:
    d = os.environ.get("SPAWN_COST_DATA")
    return Path(d) if d else Path.home() / ".spawn-cost"


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_json(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _norm_usage(u: dict) -> dict:
    return {
        "inputTokens": int(u.get("inputTokens") or u.get("input_tokens") or 0),
        "outputTokens": int(u.get("outputTokens") or u.get("output_tokens") or 0),
        "cacheReadTokens": int(u.get("cacheReadTokens") or u.get("cache_read_input_tokens") or 0),
        "cacheWriteTokens": int(u.get("cacheWriteTokens") or u.get("cache_creation_input_tokens") or 0),
    }


def load_calls(path: Path):
    """Normalize one telemetry file to ordered (sid, src, model, ts, usage, names).

    Supports ZCode rollout JSONL (response.usage, delta messages with
    toolName) and Claude Code project transcripts (message.usage,
    tool_use blocks, isSidechain)."""
    calls = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                resp = rec.get("response") or {}
                usage = resp.get("usage") or (resp.get("body") or {}).get("usage") or (rec.get("message") or {}).get("usage")
                if not usage:
                    continue
                usage = _norm_usage(usage)
                if not usage["inputTokens"]:
                    continue
                if rec.get("querySource"):
                    src = {"main_turn": "main", "subagent": "subagent"}.get(rec["querySource"], rec["querySource"])
                else:
                    src = "subagent" if rec.get("isSidechain") else "main"
                if src not in ("main", "subagent"):
                    continue
                model = (rec.get("model") or {}).get("modelId") or (rec.get("message") or {}).get("model") or "unknown"
                ts = rec.get("startedAt") or rec.get("timestamp") or ""
                sid = rec.get("sessionId") or path.stem
                names = []
                for m in (rec.get("request") or {}).get("messages") or []:
                    if m.get("role") == "tool" and m.get("toolName"):
                        names.append(m["toolName"])
                if not names:
                    for b in (rec.get("message") or {}).get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name"):
                            names.append(b["name"])
                calls.append((str(sid), src, str(model), ts, usage, names))
    except OSError:
        return []
    calls.sort(key=lambda c: c[3])
    return calls


def find_telemetry_files():
    roots = [
        Path.home() / ".zcode" / "cli" / "rollout",
        Path.home() / ".claude" / "projects",
    ]
    files = []
    for root in roots:
        if not root.is_dir():
            continue
        if root.name == "rollout":
            files.extend(root.glob("model-io-*.jsonl"))
        else:
            files.extend(root.glob("*/*.jsonl"))
    return files


def session_stats(group):
    """group: ordered (ts, usage, names). Returns per-session summary."""
    inputs = [u["inputTokens"] for _, u, _ in group]
    if len(inputs) < 2:
        return None
    deltas = [b - a for a, b in zip(inputs, inputs[1:]) if b - a > 0]
    outputs = [u["outputTokens"] for _, u, _ in group]
    cache_read = sum(u["cacheReadTokens"] for _, u, _ in group)
    total_in = sum(inputs)
    step_obs = []
    names_by_call = [n for _, _, n in group]
    for i in range(1, len(inputs)):
        d = inputs[i] - inputs[i - 1]
        if d <= 0:
            continue
        names = names_by_call[i] or ["<text>"]
        for nm in names:
            step_obs.append((nm, d / len(names)))
    return {
        "steps": len(inputs),
        "setupTokens": inputs[0],
        "bloatMedian": int(statistics.median(deltas)) if deltas else 0,
        "outputPerStep": int(statistics.mean(outputs)) if outputs else 0,
        "cacheReadShare": round(cache_read / total_in, 4) if total_in else 0.0,
        "stepObs": step_obs,
        "bloatList": deltas,
    }


def c1_single(S, B, T, c):
    return S + B * T + c * (T * S + B * T * (T - 1) / 2)


def cn_workers(T, N, S, B, c, m=1.0, H=1000):
    k = T / N
    return N * m * (S + B * k + c * (k * S + B * k * (k - 1) / 2)) + H * N


def best_plan(T, S, B, c, m=1.0, H=1000):
    return min(((N, cn_workers(T, N, S, B, c, m, H)) for N in range(1, T + 1)), key=lambda p: p[1])


def breakeven(S, B, c, m=1.0, H=1000, limit=400):
    for t in range(2, limit):
        if best_plan(t, S, B, c, m, H)[1] < c1_single(S, B, t, c):
            return t
    return None


def kstar(S, B, c):
    return (2 * S / (c * B)) ** 0.5 if c > 0 and B > 0 else None


def lesson_line(S, B, be, c=0.19):
    """One <=30-word simple-English lesson from the user's own numbers (tokens, not steps)."""
    def tok(n):
        return f"{round(n / 1000)}k" if n >= 1000 else str(round(n))
    if not (S and B and be):
        return "Not enough local data yet. Use your agent a little, then run setup.py again."
    limit = round(S + (2 * S * B / c) ** 0.5)
    line = (
        f"A fresh agent starts at {tok(S)} tokens; each step adds about {tok(B)}. "
        f"Keep total context under {tok(limit)} tokens; past that, spawn fresh workers or compact. "
        f"decide.py has exact numbers."
    )
    assert len(line.split()) <= 30
    return line
