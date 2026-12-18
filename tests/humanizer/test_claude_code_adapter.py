import json, os, subprocess, sys, pathlib
A = sys.argv[1]; D = pathlib.Path(os.environ["CLAUDE_PLUGIN_DATA"])
def run(ev, fresh=True):
    if fresh:
        for f in D.glob("*.json"): f.unlink()
    r = subprocess.run([sys.executable, A], input=json.dumps(ev), capture_output=True, text=True)
    out = r.stdout.strip()
    if not out: return "silent"
    h = json.loads(out); s = h.get("hookSpecificOutput", {})
    return s.get("permissionDecision") or ("nudge" if "additionalContext" in s else h.get("decision", "?"))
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
sys.exit(1 if bad else 0)
