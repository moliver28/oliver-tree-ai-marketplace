#!/usr/bin/env python3
"""Persistent-process serve mode for the voice gate (issue #250, 1.20.0).

The gate's dominant per-invocation cost is interpreter spawn (order tens of
ms on Windows); scan compute is about 1.5 ms. Serve mode removes the spawn:
one long-lived process answers newline-delimited JSON requests on a loopback
TCP connection, one request = one scan row.

Wire contract (one JSON object per line, both directions):

  request  {"op": "ping"}
  answer   {"pong": true, "ruleset_version": "<v>"}

  request  {"op": "scan", "text": "...", "surface": "public",
            "situation": "public", "profile": "public",
            "source": null, "file": null, "pair_from": null}
  answer   the gate row EXACTLY as the one-shot CLI prints it (same code
           path, byte-identical bytes) plus one additive "verdict" field:
           "pass" | "fail" | "skip" | "off" | "error" - the CLI's exit
           semantics carried in-band (exit 0 pass/skip, exit 4 fail; "off"
           is the kill switch answering before any scan; "error" is a usage
           exit 2 or a per-request failure, which never kills the server).

Laws (each pinned in tests/humanizer/test_serve_mode.py):

- Stateless per request: no request reads or writes another request's
  state; the only process-wide caches are the gate's own (path, mtime,
  size)-keyed loaders, so a learned-state file edit is picked up on the
  next request automatically (reload on mtime change).
- Process-level env keys (VOICE_GATE_MODE, VOICE_GATE_EXCEPTIONS,
  VOICE_STYLE_EMBED, VOICE_GATE_DEADLINE_MS, HUMANIZER_HOOKS) bind at
  server start, exactly like a long-lived CLI; per-request variation
  rides the request fields. Restart the server to change them.
- Fail-open: a dead, broken, or absent server never blocks a scan - the
  adapter falls back to the one-shot CLI silently when no server is
  registered, with one stderr line when a REGISTERED server fails.
- Kill switch identical: HUMANIZER_HOOKS=off or the OFF file in the data
  dir answers {"verdict": "off"} before any scan (the adapter keeps its
  own check, so precedence is unchanged; this is defense in depth).
- Loopback only: the server binds 127.0.0.1, never a public interface.
  The port file lives beside the adapter's own state (data_dir()); a
  stale file (dead pid, refused connect) reads as "no server".
- Stdlib only, zero model tokens, no repo writes.

Run:  python3 serve.py --listen [--port N]   (starts the server; writes the
      port file; Ctrl-C or SIGTERM removes it, best effort)
      python3 serve.py --ping [--port N]     (one health ping; exit 0 pong)
The adapter never spawns a daemon: the owner starts the server (one
command, documented in HOOKS.md); without it every hook behaves exactly
as before the serve wave.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import socket
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".cache" / "humanizer-voice")
PORT_FILE = DATA / "serve.json"
PING_TIMEOUT_S = 0.75      # health-check budget: absent server fails fast
REQUEST_TIMEOUT_S = 6.0    # under the adapter's 8 s hook window
RECV_CAP = 8 * 1024 * 1024  # one request line never exceeds the cap


def data_dir():
    """The adapter's data dir (the same resolution), for the port file and
    the kill-switch OFF file."""
    return Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".cache" / "humanizer-voice")


def kill_switch_off():
    """True when the hook kill switch is active (identical precedence to the
    adapter: HUMANIZER_HOOKS=off wins, then the OFF file)."""
    if os.environ.get("HUMANIZER_HOOKS", "") == "off":
        return True
    try:
        return (data_dir() / "OFF").exists()
    except Exception:
        return False


# ---------------------------------------------------------------- server side

_gate = {"mod": None, "lock": threading.Lock()}


def _gate_mod():
    """hooks/gate.py loaded once; scan requests run through its main() with
    redirected stdin/stdout so a serve row is byte-identical to the CLI row
    by construction (same code path, same env contract)."""
    if _gate["mod"] is None:
        spec = importlib.util.spec_from_file_location("voice_gate_serve", HERE / "gate.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _gate["mod"] = mod
    return _gate["mod"]


def handle_request(obj):
    """One parsed request object -> one answer object. Never raises: any
    failure answers {"verdict": "error"} with a short message."""
    if not isinstance(obj, dict):
        return {"verdict": "error", "message": "request must be a JSON object"}
    op = obj.get("op")
    if op == "ping":
        try:
            return {"pong": True, "ruleset_version": _gate_mod()._plugin_version()}
        except Exception as e:
            return {"pong": True, "ruleset_version": "unknown", "note": repr(e)[:80]}
    if op != "scan":
        return {"verdict": "error", "message": "op must be 'ping' or 'scan'"}
    if kill_switch_off():
        return {"verdict": "off"}
    text = obj.get("text")
    if not isinstance(text, str) or not text.strip():
        return {"verdict": "error", "message": "scan needs non-empty 'text'"}
    argv = ["gate.py", "--surface", "public", "--situation", "public"]
    if obj.get("surface") in ("chat", "public"):
        argv[2] = obj["surface"]
    if isinstance(obj.get("situation"), str) and obj["situation"]:
        argv[4] = obj["situation"]
    if obj.get("profile") in ("public", "resume"):
        argv += ["--profile", obj["profile"]]
    for key, flag in (("source", "--source"), ("file", "--file"), ("pair_from", "--pair-from")):
        if isinstance(obj.get(key), str) and obj[key]:
            argv += [flag, obj[key]]
    try:
        with _gate["lock"]:  # one scan at a time; gate.main() touches sys.stdin/stdout
            mod = _gate_mod()
            out, err = io.StringIO(), io.StringIO()
            old_in, old_out, old_err, old_argv = sys.stdin, sys.stdout, sys.stderr, sys.argv
            sys.stdin, sys.stdout, sys.stderr, sys.argv = io.StringIO(text), out, err, argv
            try:
                code = mod.main()
            finally:
                sys.stdin, sys.stdout, sys.stderr, sys.argv = old_in, old_out, old_err, old_argv
        row = json.loads(out.getvalue()) if out.getvalue().strip() else {}
        verdict = {0: row.get("status", "pass"), 2: "error", 4: "fail"}.get(code, "error")
        row["verdict"] = verdict
        if code == 2:
            row.setdefault("message", (err.getvalue().strip().splitlines() or ["usage"])[-1][:200])
        return row
    except Exception as e:
        return {"verdict": "error", "message": repr(e)[:200]}


def write_port_file(port):
    """Atomic port-file write: the adapter's discovery record."""
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = PORT_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"port": port, "pid": os.getpid(),
                               "started": datetime.now(timezone.utc).isoformat()},
                              sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, PORT_FILE)


def remove_port_file():
    try:
        PORT_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def serve_loop(port=0, host="127.0.0.1"):
    """Accept connections until interrupted. One request line in, one
    answer line out; EOF closes the connection. A per-request failure
    answers in-band and the server keeps serving (fail-open)."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(4)
    bound = srv.getsockname()[1]
    write_port_file(bound)
    print("voice gate serve: listening on %s:%d (port file %s)"
          % (host, bound, PORT_FILE), file=sys.stderr, flush=True)
    try:
        while True:
            conn, _addr = srv.accept()
            try:
                conn.settimeout(REQUEST_TIMEOUT_S)
                buf = b""
                chunk = b""
                while True:
                    while b"\n" not in buf:
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        buf += chunk
                        if len(buf) > RECV_CAP:
                            break
                    if b"\n" not in buf:
                        break
                    line, buf = buf.split(b"\n", 1)
                    if len(line) > RECV_CAP:
                        answer = {"verdict": "error", "message": "request line over cap"}
                    else:
                        try:
                            obj = json.loads(line.decode("utf-8", "replace"))
                        except Exception as e:
                            obj = {"verdict": "error", "message": "bad JSON: %r" % e.__class__.__name__}
                        answer = handle_request(obj)
                    conn.sendall((json.dumps(answer, ensure_ascii=False) + "\n").encode("utf-8"))
                    if not buf and not chunk:
                        break
            except Exception:
                pass  # connection-level trouble: drop it, keep serving
            finally:
                with contextlib.suppress(Exception):
                    conn.close()
    finally:
        remove_port_file()


# ---------------------------------------------------------------- client side

def read_port():
    """The registered server endpoint, or None (absent/stale/garbage file)."""
    try:
        d = json.loads(PORT_FILE.read_text(encoding="utf-8"))
        port = int(d.get("port"))
        if not (0 < port < 65536):
            return None
        return port
    except Exception:
        return None


def _talk(port, obj, timeout):
    """One connection, one request, one answer dict."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as conn:
        conn.settimeout(timeout)
        conn.sendall((json.dumps(obj) + "\n").encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            chunk = conn.recv(65536)
            if not chunk:
                raise ConnectionError("server closed the connection")
            buf += chunk
        return json.loads(buf.split(b"\n", 1)[0].decode("utf-8", "replace"))


def ping(port=None, timeout=PING_TIMEOUT_S):
    """Health ping. Returns the pong dict or None (no server / any trouble)."""
    port = port if port is not None else read_port()
    if port is None:
        return None
    try:
        return _talk(port, {"op": "ping"}, timeout)
    except Exception:
        return None


def serve_scan(text, situation="public", surface="public", timeout=REQUEST_TIMEOUT_S):
    """One scan through the persistent server. Returns the row dict (with
    "verdict"), or None when the persistent path is unavailable - in which
    case the caller falls back to the one-shot CLI. A REGISTERED server
    that fails prints exactly one stderr line (the fail-open law); no
    port file at all stays silent (serve mode was never started)."""
    port = read_port()
    if port is None:
        return None
    try:
        row = _talk(port, {"op": "scan", "text": text, "surface": surface,
                           "situation": situation}, timeout)
        if not isinstance(row, dict) or "verdict" not in row:
            raise ValueError("malformed serve answer")
        return row
    except Exception as e:
        print("voice gate serve: persistent server unavailable (%s); one-shot fallback"
              % e.__class__.__name__, file=sys.stderr)
        return None


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--listen", action="store_true", help="run the persistent scan server")
    ap.add_argument("--ping", action="store_true", help="one health ping, then exit")
    ap.add_argument("--port", type=int, default=None,
                    help="TCP port (default: ephemeral for --listen, port file for --ping)")
    args = ap.parse_args(argv)
    if args.listen:
        serve_loop(port=args.port or 0)
        return 0
    if args.ping:
        pong = ping(port=args.port)
        if pong is None:
            print("voice gate serve: no server answered", file=sys.stderr)
            return 1
        print(json.dumps(pong))
        return 0
    ap.print_help(file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
