#!/usr/bin/env python3
"""Contract tests for the capitalization family and its situation wiring.

Run: python3 tests/humanizer/test_capitalization_situations.py
Exit 0 = every probe green.

The nine probes from the capitalization issue, each one gate.py call from the
repo root: the family flags in the chat and email situations only, stays off
in every "all" situation, skips code domains and known abbreviations, and the
em dash ban covers chat and email too.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "humanizer" / "hooks" / "gate.py"
tmp = Path(tempfile.mkdtemp())
ENV = {**os.environ, "HERMES_HOME": str(tmp), "VOICE_LEARNED_DIR": str(tmp / "learned"),
       "VOICE_GATE_LOG": str(tmp / "gate.log"), "VOICE_GATE_VECTOR": "off"}

def probe(situation, text):
    """(exit code, family_counts) for one gate run over text. The parent
    side pins UTF-8 (the -I child ignores PYTHONUTF8; sibling-suite idiom)."""
    r = subprocess.run([sys.executable, str(GATE), "--surface", "public", "--situation", situation],
                       input=text, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV)
    counts = {}
    try:
        counts = json.loads(r.stdout).get("family_counts", {})
    except ValueError:
        counts = {"_stdout_head": r.stdout[:120], "_stderr_tail": r.stderr[-200:]}
    return r.returncode, counts

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    if not ok:
        fails.append(name)

e, c = probe("chat", "hey team. i think this works.")
check("1 chat fail names capitalization", e == 4 and "capitalization" in c, f"exit={e} counts={c}")
e, _c = probe("chat", "Hey team. I think this works, e.g. today.")
check("2 clean chat passes (e.g. skipped)", e == 0, f"exit={e} counts={_c}")
e, _c = probe("public", "hey team. i think this works.")
check("3 family off in public", e == 0, f"exit={e} counts={_c}")
e, _c = probe("report", "hey team. i think this works.")
check("4 family off in report", e == 0, f"exit={e} counts={_c}")
e, _c = probe("email", "hey Dana. i will send it.")
check("5 email fail", e == 4, f"exit={e} counts={_c}")
e, _c = probe("chat", "Run this:\n\n```\nfor i in range(3):\n    print(i)\n```")
check("6 code block skipped", e == 0, f"exit={e} counts={_c}")
e, c = probe("chat", "hey. i agree \u2014 fully.")
check("7 em dash joins chat", e == 4 and "em dash" in c, f"exit={e} counts={c}")
e, _c = probe("chat", "He said \"i\" is a letter and [i] is an index.")
check("8 quoted and bracketed i skipped", e == 0, f"exit={e} counts={_c}")
e, _c = probe("chat", "Ask Dr. smith about it.")
check("9 abbreviation skipped", e == 0, f"exit={e} counts={_c}")

sys.exit(1 if fails else 0)
