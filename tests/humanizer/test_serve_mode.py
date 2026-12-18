#!/usr/bin/env python3
"""Serve-mode contract tests (issue #250, 1.20.0).

Run: python3 tests/humanizer/test_serve_mode.py
Exit 0 = every contract gate green.

Sections:

A. Contract: ping answers pong + ruleset_version; a scan request answers
   the gate row byte-identical to the one-shot CLI (same stdin text, same
   flags) plus exactly one additive "verdict" field; verdict maps the exit
   semantics (fail = exit 4; pass/skip = exit 0; usage = error).
B. Statelessness + reload: two identical requests answer identically; an
   edited learned-state file (mtime change) is picked up on the next
   request (the aphorism budget band flips a fail to a pass, the
   verify.py G6 pattern).
C. Kill switch identical: HUMANIZER_HOOKS=off and the OFF file answer
   {"verdict": "off"} before any scan; the switch answering nothing else.
D. Fail-open: a stale/garbage port file reads as "no server" (silent); a
   killed server turns serve_scan into None with exactly one stderr line;
   the adapter's one-shot fallback still answers after a crash.
E. Server robustness: a malformed request line answers {"verdict":
   "error"} in-band and the server keeps serving; a usage-level request
   (empty text) answers error without killing the process.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HOOKS = ROOT / "humanizer" / "hooks"
SERVE = HOOKS / "serve.py"
GATE = HOOKS / "gate.py"

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    if not ok:
        fails.append(name)


FIXTURES = [
    ("clean", "One short line."),
    ("sloppy", "The tool serves as a foundation for innovation, and that is okay. "
               "It is not just about speed, it is about unlocking value at the end of the day."),
    ("advisory", ("The plan of the team of the client of the agency of the partner of the council held. "
                  "The plan of the team of the client of the agency of the partner of the council held again. "
                  "The plan of the team of the client of the agency of the partner of the council held twice.")),
]

td = Path(tempfile.mkdtemp(prefix="serve-test-"))
DATA = td / "data"
DATA.mkdir(parents=True, exist_ok=True)
base_env = {**os.environ, "HERMES_HOME": str(td / "home"),
            "VOICE_LEARNED_DIR": str(td / "learned"),
            "VOICE_GATE_LOG": str(td / "gate.log"),
            "CLAUDE_PLUGIN_DATA": str(DATA)}

srv = subprocess.Popen([sys.executable, "-I", str(SERVE), "--listen"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=base_env)
sys.path.insert(0, str(HOOKS))
os.environ.update({k: v for k, v in base_env.items()
                   if k.startswith(("HERMES", "VOICE", "CLAUDE_PLUGIN_DATA"))})
try:
    import serve  # noqa: E402
except Exception as e:
    print(f"FAIL serve module import ({e!r})")
    srv.terminate()
    sys.exit(1)

pong = None
for _ in range(60):
    pong = serve.ping()
    if pong:
        break
    time.sleep(0.1)
try:
    check("A server starts and the port file carries port + pid",
          pong is not None and json.loads(serve.PORT_FILE.read_text(encoding="utf-8")).get("pid") == srv.pid)
    check("A ping answers with a non-empty ruleset_version",
          bool(pong.get("ruleset_version")))

    # A. round-trip parity with the one-shot CLI
    for name, text in FIXTURES:
        row = serve.serve_scan(text, "public")
        cli = subprocess.run([sys.executable, "-I", str(GATE), "--surface", "public",
                              "--situation", "public"],
                             input=text, capture_output=True, text=True, env=base_env)
        crow = json.loads(cli.stdout)
        verdict = row.pop("verdict")
        want = "fail" if cli.returncode == 4 else crow.get("status", "pass")
        check(f"A {name}: serve row byte-identical to the CLI row", row == crow,
              f"diff keys: {sorted(set(json.dumps(row)) ^ set(json.dumps(crow)))[:5]}")
        check(f"A {name}: verdict carries the exit semantics", verdict == want,
              f"verdict={verdict} want={want} exit={cli.returncode}")

    # usage-level request: empty text -> in-band error, exit semantics 2
    r = serve.serve_scan("", "public")
    check("A empty text answers verdict error in-band",
          r is not None and r.get("verdict") == "error")

    # skip mode: a process-level env key binds at SERVER start (the serve
    # law), so a dedicated server carries VOICE_GATE_MODE=skip; the port
    # file is re-pointed at the main server afterwards (one port file)
    main_port = serve.read_port()
    srv_skip = subprocess.Popen([sys.executable, "-I", str(SERVE), "--listen"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env={**base_env, "VOICE_GATE_MODE": "skip"})
    try:
        for _ in range(100):  # wait until the NEW server owns the port file
            if serve.read_port() != main_port and serve.ping():
                break
            time.sleep(0.1)
        row = serve.serve_scan(FIXTURES[1][1], "public")
        check("A skip mode (server-start env): the server answers the honest skip row",
              row is not None and row.get("verdict") == "skip" and row.get("status") == "skip")
    finally:
        srv_skip.terminate()
        try:
            srv_skip.wait(timeout=5)
        except Exception:
            srv_skip.kill()
        time.sleep(0.3)
        serve.write_port_file(main_port)

    # B. statelessness + learned-state reload on mtime change
    r1 = serve.serve_scan(FIXTURES[1][1], "public")
    r2 = serve.serve_scan(FIXTURES[1][1], "public")
    check("B stateless: two identical requests answer identically", r1 == r2)
    # the G6 pattern: a 2-kicker text fails on the embedded aphorism budget,
    # passes once the learned band file carries the relaxed budget
    two_kickers = "Ship it.\n\nNo pain, no gain."
    pre = serve.serve_scan(two_kickers, "public")
    (Path(base_env["VOICE_RULES_STATE"]) if base_env.get("VOICE_RULES_STATE")
     else Path(td / "home" / "state" / "voice-rules.json")).parent.mkdir(parents=True, exist_ok=True)
    st = td / "home" / "state" / "voice-rules.json"
    st.write_text(json.dumps({"format": 1, "sources": {"harvest-bands": {"bands": {
        "aphorism": {"max_per_section": 2, "max_per_piece": 6}}}}}), encoding="utf-8")
    post = serve.serve_scan(two_kickers, "public")
    check("B learned-state reload on mtime change (aphorism band flips fail -> pass)",
          pre is not None and post is not None and pre.get("verdict") == "fail"
          and post.get("verdict") == "pass",
          f"pre={pre and pre.get('verdict')} post={post and post.get('verdict')}")

    # C. kill switch identical: the env variant needs its own server (the
    # env binds at server start); the OFF-file variant hits the shared file
    main_port = serve.read_port()
    srv_off = subprocess.Popen([sys.executable, "-I", str(SERVE), "--listen"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               env={**base_env, "HUMANIZER_HOOKS": "off"})
    try:
        for _ in range(100):  # wait until the NEW server owns the port file
            if serve.read_port() != main_port and serve.ping():
                break
            time.sleep(0.1)
        row = serve.serve_scan(FIXTURES[1][1], "public")
        check("C HUMANIZER_HOOKS=off (server-start env) answers verdict off before any scan",
              row is not None and row.get("verdict") == "off")
    finally:
        srv_off.terminate()
        try:
            srv_off.wait(timeout=5)
        except Exception:
            srv_off.kill()
        time.sleep(0.3)
        serve.write_port_file(main_port)
    (DATA / "OFF").write_text("", encoding="utf-8")
    row = serve.serve_scan(FIXTURES[1][1], "public")
    check("C the OFF file answers verdict off (same precedence)",
          row is not None and row.get("verdict") == "off")
    (DATA / "OFF").unlink()

    # D. fail-open: stale port file, dead server, fallback
    serve.PORT_FILE.write_text(json.dumps({"port": 59999, "pid": 1}), encoding="utf-8")
    err = io_capture = None
    import io
    buf = io.StringIO()
    from contextlib import redirect_stderr
    with redirect_stderr(buf):
        row = serve.serve_scan(FIXTURES[1][1], "public")
    check("D a dead registered server: serve_scan returns None",
          row is None)
    check("D the dead-server fallback prints exactly one stderr line",
          len([ln for ln in buf.getvalue().splitlines() if ln.strip()]) == 1,
          repr(buf.getvalue()[:120]))
    # no port file at all: silent (serve mode never started)
    serve.PORT_FILE.unlink()
    buf2 = io.StringIO()
    with redirect_stderr(buf2):
        row = serve.serve_scan(FIXTURES[1][1], "public")
    check("D no port file: silent None (no stderr line)", row is None and buf2.getvalue() == "")
    # the one-shot fallback still answers after the crash (adapter path)
    serve.write_port_file(59999)  # re-register a dead endpoint, then restore the live one
    cli = subprocess.run([sys.executable, "-I", str(GATE), "--surface", "public"],
                         input=FIXTURES[1][1], capture_output=True, text=True, env=base_env)
    check("D one-shot CLI answers after the serve crash",
          cli.returncode in (0, 4) and bool(cli.stdout.strip()))
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()
    time.sleep(0.3)

# E. server robustness against malformed lines (fresh server)
srv2 = subprocess.Popen([sys.executable, "-I", str(SERVE), "--listen"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=base_env)
try:
    pong2 = None
    for _ in range(60):
        pong2 = serve.ping()
        if pong2:
            break
        time.sleep(0.1)
    import socket
    port = serve.read_port()
    with socket.create_connection(("127.0.0.1", port), timeout=3) as conn:
        conn.sendall(b"this is not json\n")
        data = conn.recv(65536)
        ans = json.loads(data.split(b"\n", 1)[0].decode("utf-8", "replace"))
    check("E malformed request line answers in-band error",
          ans.get("verdict") == "error")
    still = serve.serve_scan("One short line.", "public")
    check("E the server keeps serving after a malformed line",
          still is not None and "verdict" in still)
    check("E loopback only: the server binds 127.0.0.1",
          "127.0.0.1" in (HOOKS / "serve.py").read_text(encoding="utf-8"))
finally:
    srv2.terminate()
    try:
        srv2.wait(timeout=5)
    except Exception:
        srv2.kill()
    serve.remove_port_file()
    shutil.rmtree(td, ignore_errors=True)

print()
if fails:
    print(f"FAILED ({len(fails)}): " + "; ".join(fails))
    sys.exit(1)
print("serve mode: all contract gates green")
sys.exit(0)
