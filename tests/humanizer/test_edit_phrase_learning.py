#!/usr/bin/env python3
"""Phrase learning in learn/edit_learning.py. Run from the repo root:
python3 tests/humanizer/test_edit_phrase_learning.py   (exit 0 = pass)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUM = ROOT / "humanizer" if (ROOT / "humanizer").is_dir() else ROOT
tmp = Path(tempfile.mkdtemp())
os.environ.update(VOICE_LEARNED_DIR=str(tmp / "learned"), VOICE_RULES_STATE=str(tmp / "state.json"), HERMES_HOME=str(tmp))
sys.path.insert(0, str(HUM / "learn"))
import edit_learning as E

L, S = os.environ["VOICE_LEARNED_DIR"], Path(os.environ["VOICE_RULES_STATE"])
fails = []
def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name); (not ok) and fails.append(name)
def rules(src):
    return [r["label"] for r in json.loads(S.read_text())["sources"].get(src, {}).get("patterns", [])] if S.exists() else []
def edit(before, after):
    E.append_delivery(L, "2026-12-17", E.delivery_hash(before), "t")
    return E.learn_run(before, after, L)["message"]
def gate(text):
    r = subprocess.run([sys.executable, str(HUM / "hooks/gate.py"), "--surface", "public"], input=text, capture_output=True, text=True)
    return "in order" in r.stdout

m1 = edit("We want to leverage the synergy in order to ship the plan today.", "We want to ship the plan today.")
check("one edit does not promote", "rule learned" not in m1 and not rules("learn"))
m1b = edit("We want to leverage the synergy in order to ship the plan today.", "We want to ship the plan today.")
check("same edit twice counts once", not rules("learn"))
m2 = edit("Please review it in order to confirm the date for Friday.", "Please review it to confirm the date for Friday.")
check("second distinct edit promotes", "rule learned: 'in order'" in m2 and len(rules("learn")) == 1)
check("gate flags the learned phrase", gate("We act in order to win the deal."))
m3 = edit("Please send it in order to close the loop on Monday.", "Please send it to close the loop on Monday.")
check("a rule is added once", len(rules("learn")) == 1 and "rule learned" not in m3)
check("stopword-only phrases never promote", all("of the" not in l and "in the" not in l for l in rules("learn")))
cli = lambda *a: subprocess.run([sys.executable, str(HUM / "learn/edit_learning.py"), *a], capture_output=True, text=True).stdout.strip()
check("--ban adds an owner rule", cli("--ban", "circle back") == "banned: circle back" and len(rules("owner")) == 1)
check("--ban twice is a no-op", cli("--ban", "circle back").startswith("already") and len(rules("owner")) == 1)
(tmp / "a.txt").write_text("x y z")
check("unmatched edit keeps the old line", cli(str(tmp / "a.txt"), str(tmp / "a.txt")) == "no matching delivery recorded; nothing learned")
S.write_text("{not json")
check("corrupt state file is left alone", cli("--ban", "foo bar").startswith("already") and S.read_text() == "{not json")
# --- ledger, correction by hash, and hook recording ---
S.unlink(missing_ok=True)
r = E.record_delivery(L, "Ship the plan today. Thanks.", "t1")
check("record stores the text under its hash", (Path(L) / "delivered" / (r + ".txt")).read_text(encoding="utf-8") == "Ship the plan today. Thanks.")
check("list shows the recorded delivery", any(r[:12] in x and " t1 " in x for x in E.list_deliveries(L, 5)))
E.LEDGER_CAP = 2
for i in range(3):
    E.record_delivery(L, f"Note number {i} for the team.", "t2")
rows = (Path(L) / "deliveries.log").read_text(encoding="utf-8").splitlines()
check("ledger keeps the newest LEDGER_CAP rows", len(rows) == 2 and rows[-1].split("\t")[2] == "t2")
check("pruned text is deleted", not (Path(L) / "delivered" / (r + ".txt")).exists())
E.LEDGER_CAP = 200
hb = E.record_delivery(L, "We should leverage the synergy in order to win the deal today.", "t3")
ae = tmp / "after.txt"; ae.write_text("We should win the deal today.", encoding="utf-8")
check("candidates name the removed phrase", "in order" in cli("--candidates", hb[:12], str(ae)))
check("learn by hash counts the edit", "learned" in cli("--learn", hb[:12], str(ae)))
check("unknown hash is reported, not guessed", "no stored text" in cli("--learn", "deadbeef0000", str(ae)))
before_files = set((Path(L) / "delivered").glob("*.txt"))
ev = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "mcp__x__notion-update-page",
                 "tool_input": {"content": "Fresh text. We should utilize this, fully today, no doubt about it."}})
subprocess.run([sys.executable, str(HUM / "hooks/claude_code_adapter.py")], input=ev, capture_output=True, text=True,
               env=dict(os.environ, CLAUDE_PLUGIN_DATA=str(tmp / "data")))
check("hook-gated text lands in the ledger", len(set((Path(L) / "delivered").glob("*.txt")) - before_files) == 1)
sys.exit(1 if fails else 0)
