import json, os, subprocess, sys, pathlib
A = sys.argv[1]; D = pathlib.Path(os.environ["CLAUDE_PLUGIN_DATA"])
def _spawn(ev, hook_env=None, fresh=True):
    if fresh:
        for f in D.glob("*.json"): f.unlink()
    e = {k: v for k, v in os.environ.items() if k != "HUMANIZER_HOOKS"}
    e.update(hook_env or {})
    return subprocess.run([sys.executable, A], input=json.dumps(ev), capture_output=True, text=True, env=e)
def _verdict(out):
    out = out.strip()
    if not out: return "silent"
    h = json.loads(out); s = h.get("hookSpecificOutput", {})
    return s.get("permissionDecision") or ("nudge" if "additionalContext" in s else h.get("decision", "?"))
def run(ev, fresh=True):
    return _verdict(_spawn(ev, fresh=fresh).stdout)
BAD = "Heads up team. It's not a bug. It's a feature, we should utilize this — fully today."
notion = lambda t: {"hook_event_name": "PreToolUse", "tool_name": "mcp__x__notion-update-page", "tool_input": {"content": t}}
rows = "\n".join(f"| Item {i} | Result for the group was {i*3}.5 percent across the long study window | Pass |" for i in range(26))
cases = [
 ("1 nudge first", run({"hook_event_name": "UserPromptSubmit", "session_id": "a", "prompt": "draft a slack reply"}), "nudge"),
 ("2 nudge same session", None, "silent"),
 ("3 code prompt", run({"hook_event_name": "UserPromptSubmit", "session_id": "b", "prompt": "fix the post handler"}), "silent"),
 ("4 notion bad", run(notion(BAD)), "deny"),
 ("5 notion bad retry", None, "silent"),
 ("6 slack draft bad", run({"hook_event_name": "PreToolUse", "tool_name": "mcp__x__slack_send_message_draft", "tool_input": {"message": BAD}}), "allow"),
 ("7 gw append bad", run({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "gw doc-append abc --text \"" + BAD + "\""}}), "deny"),
 ("8 gw read", run({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "gw doc-read abc"}}), "silent"),
 ("9 26-row table", run(notion("| A | B | C |\n|---|---|---|\n" + rows)), "silent"),
 ("10 bold-label bullets", run(notion("- **Survey:** 66.7, was 62.5\n- **Click test:** 71.0, was 64.2\n- **Interviews:** 9 sessions held this month")), "silent"),
]
# 2 and 5 reuse state from 1 and 4
D.mkdir(parents=True, exist_ok=True)
run({"hook_event_name": "UserPromptSubmit", "session_id": "a", "prompt": "draft a slack reply"})
c2 = run({"hook_event_name": "UserPromptSubmit", "session_id": "a", "prompt": "draft a slack reply"}, fresh=False)
run(notion(BAD)); c5 = run(notion(BAD), fresh=False)
cases[1] = ("2 nudge same session", c2, "silent"); cases[4] = ("5 notion bad retry", c5, "silent")
bad = 0
for n, got, want in cases:
    ok = got == want; bad += not ok; print(("PASS " if ok else "FAIL ") + n + ("" if ok else f" got={got} want={want}"))
open(D / "OFF", "w").close(); k = run(notion("Fresh text. We should utilize this — fully today, no doubt."), fresh=False); (D / "OFF").unlink()
print(("PASS " if k == "silent" else "FAIL ") + "11 kill switch"); bad += k != "silent"
# --- mute mode (#244): HUMANIZER_HOOKS=mute is silent-but-learning ---
MUTE = {"HUMANIZER_HOOKS": "mute"}
log = pathlib.Path(os.environ.get("VOICE_LEARNED_DIR") or (D / "learned")) / "deliveries.log"
def log_lines():
    return len(log.read_text(encoding="utf-8").splitlines()) if log.is_file() else 0
HARD = "Fresh text. We should utilize this — fully today, no doubt."  # proven hard text (case 11)
# 12: mute + nudge prompt -> silent (nothing emitted at all)
n12 = _spawn({"hook_event_name": "UserPromptSubmit", "session_id": "m1", "prompt": "draft a slack reply"}, MUTE).stdout.strip()
ok12 = n12 == ""
print(("PASS " if ok12 else "FAIL ") + "12 mute nudge silent"); bad += not ok12
# 13: mute + hard text -> bare allow (no additionalContext) and ledger grew by one
n0 = log_lines()
r13 = _spawn(notion(HARD), MUTE)
ok13 = _verdict(r13.stdout) == "allow"
try: ok13 = ok13 and "additionalContext" not in json.loads(r13.stdout).get("hookSpecificOutput", {})
except ValueError: ok13 = False
ok13 = ok13 and log_lines() == n0 + 1
print(("PASS " if ok13 else "FAIL ") + "13 mute hard allow + ledger line"); bad += not ok13
# 14: mute + second identical text -> still silent (and the ledger still grows: learn runs before the gate)
n1 = log_lines()
k = _verdict(_spawn(notion(HARD), MUTE, fresh=False).stdout)
ok14 = k == "silent" and log_lines() == n1 + 1
print(("PASS " if ok14 else "FAIL ") + "14 mute repeat silent"); bad += not ok14
# 15: OFF file beats mute -> no run at all
open(D / "OFF", "w").close(); n2 = log_lines()
k = _verdict(_spawn(notion("One more. We should utilize this — fully today, indeed."), MUTE, fresh=False).stdout)
(D / "OFF").unlink()
ok15 = k == "silent" and log_lines() == n2
print(("PASS " if ok15 else "FAIL ") + "15 OFF beats mute"); bad += not ok15
# 16: unknown value fails open to full behavior (nudge fires, hard text denies)
k = _verdict(_spawn({"hook_event_name": "UserPromptSubmit", "session_id": "b2", "prompt": "draft a slack reply"}, {"HUMANIZER_HOOKS": "banana"}).stdout)
ok16 = k == "nudge"
r16 = _spawn(notion("Also fresh. We should utilize this — fully today, mate."), {"HUMANIZER_HOOKS": "banana"})
ok16 = ok16 and _verdict(r16.stdout) == "deny"
print(("PASS " if ok16 else "FAIL ") + "16 unknown value fail-open"); bad += not ok16
# 17: same input delivers the same ledger count under full and mute
fresh_text = "Ledger pair. We should utilize this — fully today, folks."
n3 = log_lines()
k_full = _verdict(_spawn(notion(fresh_text)).stdout)
n4 = log_lines()
k_mute = _verdict(_spawn(notion(fresh_text), MUTE).stdout)
n5 = log_lines()
ok17 = k_full == "deny" and k_mute == "allow" and (n4 - n3) == 1 and (n5 - n4) == 1
print(("PASS " if ok17 else "FAIL ") + "17 ledger count identical on vs mute"); bad += not ok17
sys.exit(1 if bad else 0)
