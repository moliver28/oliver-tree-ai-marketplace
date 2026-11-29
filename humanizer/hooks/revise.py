#!/usr/bin/env python3
"""Revise-loop cap for the /voice improve mode (issue #164).

In improve mode (VOICE_GATE_MODE=improve) the /voice command flow feeds
the gate findings to a bounded revise loop: AT MOST two revision
opportunities (two patch-in-place repair passes), then a stop report.
This helper owns the cap so the cap never depends on the model counting
its own passes: one counter file under the learned-state dir, written
only by this script.

Zero model tokens: this script is deterministic file and JSON work. The
gate hook (hooks/gate.py) never runs a loop and never runs a model; in
improve mode it resolves to warn (findings raised once per scan). The
loop protocol lives in the /voice command (commands/voice.md).

State: <learned-dir>/state/revise-loop.json (the VOICE_LEARNED_DIR chain
moves it; tests relocate it). Shape: {"cap": 2, "used": N}. The stored
count never passes the cap, so a call at the cap always answers with the
same stop report (idempotent stop).

Commands (one per run):
  --start   arm a fresh loop: the counter resets to 0.
  --next    one gate fail JSON arrives on stdin; the helper counts one
            revision opportunity. Exit 0 = one revision may happen (the
            line says N of 2 used). Exit 3 = the cap is reached: the
            stop report prints (remaining findings + the cap note, in
            plain words, no percentages).
  --status  one line: N of 2 revisions used (or: no loop state).
  --clear   remove the loop state (after a pass, a stop, or delivery).

Exit codes: 0 ok, 2 usage (bad arguments, or stdin is not a gate fail
JSON), 3 cap stop. Stdlib only (argparse, json, os, sys, pathlib).
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <plugin>/hooks/
PLUGIN_DIR = HERE.parent                        # <plugin>/
STATE_NAME = "revise-loop.json"
CAP = 2                                          # revision opportunities per run
MAX_SHOWN = 5                                    # matches the gate's MAX_PATTERNS cap


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR overrides),
    the same contract as hooks/voice_tells.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def state_path():
    return learned_dir() / "state" / STATE_NAME


def load_state():
    """The stored counter, or None (absent or unreadable; a corrupt file
    reads one stderr note and the loop starts fresh - fail-open, and the
    note keeps the reset honest)."""
    p = state_path()
    if not p.is_file():
        return None
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
        used = state.get("used")
        if not isinstance(used, int) or used < 0:
            raise ValueError("used is not a whole number")
        return {"cap": CAP, "used": min(used, CAP)}
    except Exception as e:
        print(f"revise: the loop state file is unreadable ({e!r}); a fresh loop starts",
              file=sys.stderr)
        return None


def store_used(used):
    """Write the counter atomically (the plugin's write convention)."""
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"cap": CAP, "used": used}), encoding="utf-8")
    os.replace(tmp, p)


def _shown_lines(fail):
    """The remaining-finding display lines: the findings array when it
    carries entries (each with its domain tag), else the instruction's
    fix lines (STE and battery fails carry no findings array). At most
    MAX_SHOWN lines show; the note names the rest in plain words."""
    findings = fail.get("findings")
    rows = []
    if isinstance(findings, list) and findings:
        for f in findings[:MAX_SHOWN]:
            hit = f.get("hit", "")
            domain = f.get("domain")
            rows.append(f"- {hit}" + (f" [domain: {domain}]" if domain else ""))
        hidden = len(findings) - len(rows)
    else:
        instruction = fail.get("instruction", "")
        for line in instruction.splitlines():
            if line.startswith("- "):
                rows.append(line)
            if len(rows) >= MAX_SHOWN:
                break
        hidden = sum(1 for line in instruction.splitlines()
                     if line.startswith("- ")) - len(rows)
    if hidden > 0:
        rows.append(f"- ...and {hidden} more findings stay in the gate output.")
    return rows


def stop_report(fail):
    """The cap stop: the cap note and the remaining count in plain words
    (no percentages), the finding lines, one closing instruction."""
    remaining = fail.get("hit_count", 0)
    lines = [f"STOP: the improve cap is reached ({CAP} of {CAP} revisions used). "
             f"{remaining} findings remain."]
    lines.extend(_shown_lines(fail))
    lines.append("The gate did not pass this copy. Edit by hand, or run /voice again.")
    return "\n".join(lines)


def read_fail_json(stream):
    """The gate fail JSON from stdin, or None on any usage problem
    (non-JSON, not an object, not a fail, no whole-number hit count)."""
    try:
        fail = json.loads(stream.read())
    except Exception:
        return None
    if not isinstance(fail, dict) or fail.get("status") != "fail":
        return None
    if not isinstance(fail.get("hit_count"), int) or fail["hit_count"] < 0:
        return None
    return fail


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        description="Revise-loop cap for the /voice improve mode (issue #164).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--start", action="store_true",
                       help="arm a fresh loop (counter 0)")
    group.add_argument("--next", action="store_true",
                       help="count one revision opportunity; the gate fail JSON arrives on stdin")
    group.add_argument("--status", action="store_true",
                       help="print the counter")
    group.add_argument("--clear", action="store_true",
                       help="remove the loop state")
    args = parser.parse_args(argv)

    if args.start:
        store_used(0)
        print(f"revise: loop armed (0 of {CAP} revisions used)")
        return 0
    if args.status:
        state = load_state()
        print("revise: no loop state" if state is None
              else f"revise: {state['used']} of {CAP} revisions used")
        return 0
    if args.clear:
        p = state_path()
        if p.exists():
            p.unlink()
        print("revise: loop state cleared")
        return 0
    # --next: one gate fail arrived; count one revision opportunity.
    fail = read_fail_json(sys.stdin)
    if fail is None:
        print("usage: --next reads the gate fail JSON on stdin "
              "(status fail, whole-number hit_count)", file=sys.stderr)
        return 2
    state = load_state()
    used = (state["used"] if state else 0) + 1
    if used <= CAP:
        store_used(used)
        print(f"revise: {used} of {CAP} revisions used; "
              f"apply the repair contract, then re-run the gate")
        return 0
    print(stop_report(fail))
    return 3


if __name__ == "__main__":
    sys.exit(main())
