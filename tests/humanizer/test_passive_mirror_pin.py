#!/usr/bin/env python3
"""Passive mirror pin: PASSIVE_RE (learn/voice_battery_core.py) is the
re-check's conservative superset of the gate's participle-true S3 detector
(hooks/gate.py S3_PASSIVE + S3_NON_PARTICIPLES): every sentence the gate
flags, the mirror flags too; the gate may spare a non-participle tail
the mirror still flags. Run: python3 tests/humanizer/test_passive_mirror_pin.py"""
import importlib.util
import pathlib, re, sys

PLUGIN = pathlib.Path(__file__).resolve().parent.parent.parent / "humanizer"

def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, PLUGIN / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

core = load("vbc_mirror_pin", "learn/voice_battery_core.py")
gate = load("gate_mirror_pin", "hooks/gate.py")

def gate_flags(s):
    return any(m.group(0).split()[-1].lower() not in gate.S3_NON_PARTICIPLES
               for m in re.finditer(gate.S3_PASSIVE, s, re.IGNORECASE))

CASES = [  # (sentence, gate flags it): true passives, then spared tails
    ("The report was written by the team.", True), ("The truck was loaded before dawn.", True),
    ("The terms are defined in section two.", True), ("The Wednesday meeting is when the team syncs.", False),
    ("The count is eleven and the margin is ten.", False), ("The shop is open today.", False)]

fails = 0
if gate.S3_PASSIVE != core.PASSIVE_RE.pattern:
    print("FAIL pattern drift: S3_PASSIVE != PASSIVE_RE"); fails += 1
for s, flagged in CASES:
    if gate_flags(s) != flagged:
        print(f"FAIL fixture drift (gate_flags != {flagged}): {s}"); fails += 1
    if not core.PASSIVE_RE.search(s):
        print(f"FAIL mirror must flag: {s}"); fails += 1
print(f"passive mirror pin: {fails} failure(s)")
sys.exit(1 if fails else 0)
