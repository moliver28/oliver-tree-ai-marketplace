#!/usr/bin/env python3
"""Claude Code hook adapter for the gate. Calls gate.py; adds no scan logic. Zero model tokens.
Rules: pass is silent; only hard findings block; each text blocks once; drafts never block;
soft findings (STE rows S1-S6, 'humanizer NN' rows) never block; every error exits 0.
Kill switch: file OFF in the data dir, or HUMANIZER_HOOKS=off.
Mute: HUMANIZER_HOOKS=mute emits nothing (deny becomes a bare allow); the ledger still records.
Read-back (fallback only): PostToolUse writes land one pending.json entry each
(delivered hash, target, locator ids, written_at); no background check runs."""
import hashlib, json, os, re, shlex, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".cache" / "humanizer-voice")
SOFT = re.compile(r"^- (S\d\b|humanizer \d+)")
DRAFT = re.compile(r"(slack_send_message_draft|create_draft|update_draft)$")
SITUATION = [(re.compile(r"slack"), "chat"), (re.compile(r"gmail|create_draft|update_draft|send_message|reply|forward"), "email")]
NUDGE_RE = re.compile(r"\b(slack|notion|gmail|google docs?|superhuman|proofread|reword|rewrite|redraft)\b"
                      r"|\bdraft (a|an|the|my|this)\b|\bin my voice\b|\breply to\b", re.I)
NUDGE = "Humanizer: apply the voice profile (/voice) to this draft."
GW_WRITE = {"doc-append", "doc-insert", "doc-replace", "sheet-write", "sheet-append", "slide-replace"}


def seen(key, name, ttl=3600, cap=200):
    """True when key was recorded under name within ttl seconds. Records it otherwise."""
    DATA.mkdir(parents=True, exist_ok=True)
    f, now = DATA / (name + ".json"), time.time()
    try:
        with f.open(encoding="utf-8") as fh:
            d = {k: v for k, v in json.load(fh).items() if now - v < ttl}
    except Exception:
        d = {}
    hit = key in d
    d[key] = now
    for k in sorted(d, key=d.get)[:-cap]:
        d.pop(k)
    tmp = f.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(tmp, f)
    return hit


def gate(text, situation):
    """Hard instruction lines (at most 5). Empty when the gate passes or fails open.
    Serve mode (issue #250): the persistent scan server is tried first (health
    ping + scan over loopback, the port file in the data dir); ANY failure -
    absent server, dead process, malformed answer - falls back to the one-shot
    CLI below. Without a started server this behaves byte-identically to the
    pre-serve adapter (hooks.json timeouts unchanged; the 8 s budget bounds
    both paths). Fail-open: a dead or broken serve process never blocks a scan."""
    if len(text.strip()) < 20:
        return []
    row = None
    try:
        import serve as vsrv  # same hooks dir; stdlib only, no scan logic
        row = vsrv.serve_scan(text, situation, timeout=6.0)
    except Exception:
        row = None
    if row is not None:
        verdict = row.get("verdict")
        if verdict == "off":  # kill switch answered server-side: same posture
            return []
        if verdict == "fail":
            lines = [l for l in row.get("instruction", "").splitlines() if l.startswith("- ")]
            return [l for l in lines if not SOFT.match(l)][:5]
        return []
    r = subprocess.run([sys.executable, str(HERE / "gate.py"), "--surface", "public", "--situation", situation],
                       input=text, capture_output=True, text=True, timeout=8)
    if r.returncode != 4:
        return []
    lines = [l for l in json.loads(r.stdout).get("instruction", "").splitlines() if l.startswith("- ")]
    return [l for l in lines if not SOFT.match(l)][:5]


def strings(o, out):
    if isinstance(o, str):
        if len(o) >= 30 and not o.startswith(("http://", "https://")):
            out.append(o)
    elif isinstance(o, dict):
        [strings(v, out) for v in o.values()]
    elif isinstance(o, list):
        [strings(v, out) for v in o]


def gw_text(cmd):
    try:
        t = shlex.split(cmd)
    except ValueError:
        return ""
    for i, w in enumerate(t):
        if w.rsplit("/", 1)[-1] == "gw" and i + 1 < len(t) and t[i + 1] in GW_WRITE:
            out = []
            for j in range(i + 2, len(t) - 1):
                if t[j] in ("--text", "--replace", "--values"):
                    try:
                        strings(json.loads(t[j + 1]), out)
                    except ValueError:
                        out.append(t[j + 1])
            return "\n\n".join(out)
    return ""


def last_reply(path):
    text = ""
    for line in Path(path).open(encoding="utf-8"):
        try:
            m = json.loads(line)
        except ValueError:
            continue
        c = (m.get("message") or {}).get("content")
        if m.get("type") == "assistant" and isinstance(c, list):
            t = "\n".join(b.get("text", "") for b in c if b.get("type") == "text")
            text = t or text
    return text


def learn(text, target):
    """Store the text in the learning ledger so /voice correct can name it later. Fail open."""
    try:
        sys.path.insert(0, str(HERE.parent / "learn"))
        from edit_learning import _learned_dir, record_delivery
        record_delivery(_learned_dir(), text, target)
    except Exception:
        pass


def locator(o, out=None):
    """Scalar id fields from the tool_response (the write's locator). Never guesses."""
    out = {} if out is None else out
    if isinstance(o, dict):
        for k, v in o.items():
            k = str(k).lower()
            if isinstance(v, (str, int, float)) and v != "" and (k in ("id", "ts", "channel") or k.endswith("_id")):
                out[k] = str(v)
            else:
                locator(v, out)
    elif isinstance(o, list):
        for v in o[:3]:
            locator(v, out)
    return out


def record(ev):
    """PostToolUse: one pending.json entry per write, keyed by tool_use_id. No output, no network."""
    try:
        ti = ev.get("tool_input", {}) or {}
        parts = []
        if ev.get("tool_name") == "Bash":
            parts = [gw_text(ti.get("command", ""))]
        else:
            strings(ti, parts)
        text = "\n\n".join(p for p in parts if p)
        if not text:
            return
        sys.path.insert(0, str(HERE.parent / "learn"))
        from edit_learning import _learned_dir, delivery_hash
        f = _learned_dir() / "pending.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        try:
            d = json.loads(f.read_text("utf-8")) if f.is_file() else {}
        except Exception:
            d = {}
        entry = {"hash": delivery_hash(text), "target": ev.get("tool_name", ""),
                 "locator": locator(ev.get("tool_response")),
                 "written_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        d[str(ev.get("tool_use_id") or entry["written_at"])] = entry
        cutoff = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - 7 * 86400))
        d = {k: v for k, v in d.items()
             if isinstance(v, dict) and str(v.get("written_at", "")) >= cutoff}
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, f)
    except Exception:
        pass


def say(**kw):
    print(json.dumps(kw))


def main():
    _mode = os.environ.get("HUMANIZER_HOOKS", "")
    if _mode == "off" or (DATA / "OFF").exists():
        return
    mute = _mode == "mute"  # silent-but-learning (#244): outputs stop, gate + ledger keep running
    ev = json.load(sys.stdin)
    name = ev.get("hook_event_name")
    if name == "PostToolUse":
        record(ev)
        return
    key = lambda t: hashlib.sha256(" ".join(t.split()).encode()).hexdigest()[:16]
    if name == "UserPromptSubmit":
        p = ev.get("prompt", "")
        if not mute and not p.startswith("/") and NUDGE_RE.search(p) and not seen(ev.get("session_id", ""), "nudged", ttl=86400, cap=50):
            say(hookSpecificOutput={"hookEventName": name, "additionalContext": NUDGE})
    elif name == "PreToolUse":
        tool, ti = ev.get("tool_name", ""), ev.get("tool_input", {})
        parts = []
        if tool == "Bash":
            parts = [gw_text(ti.get("command", ""))]
        else:
            strings(ti, parts)
        text = "\n\n".join(p for p in parts if p)
        if text:
            learn(text, tool)
        sit = next((s for rx, s in SITUATION if rx.search(tool)), "public")
        hard = gate(text, sit) if text else []
        if hard and not seen(key(text), "flagged"):
            body = "Humanizer: patch these spans in place, do not rewrite the rest.\n" + "\n".join(hard)
            if mute:
                say(hookSpecificOutput={"hookEventName": name, "permissionDecision": "allow"})
            elif DRAFT.search(tool):
                say(hookSpecificOutput={"hookEventName": name, "permissionDecision": "allow", "additionalContext": body})
            else:
                say(hookSpecificOutput={"hookEventName": name, "permissionDecision": "deny",
                                        "permissionDecisionReason": body + "\nRetry the same call after the patch."})
    elif name == "Stop" and not ev.get("stop_hook_active"):
        text = last_reply(ev.get("transcript_path", ""))
        if 80 <= len(text) <= 20000:
            learn(text, "stop")
        hard = gate(text, "chat") if 80 <= len(text) <= 20000 else []
        if hard and not seen(key(text), "flagged") and not mute:
            say(decision="block", reason="Humanizer: patch these spans in place, do not rewrite the rest.\n" + "\n".join(hard))


try:
    main()
except Exception:
    pass
sys.exit(0)
