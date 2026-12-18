#!/usr/bin/env python3
"""Trust-posture hardening contract tests (issue #171).

Run: python3 tests/humanizer/test_trust_hardening.py
(also loads clean under: python -m unittest tests.humanizer.test_trust_hardening)
Exit 0 = every contract gate green.

Sections:

A. Voice-pass marker relocation (issue #171, unit 1)
   1. A clean scan writes the marker into the learned-state directory
      (the VOICE_LEARNED_DIR chain), never beside the scanned source
      file; the marker content stays a UTC ISO timestamp line.
   2. A failing scan writes no marker anywhere (beside the source AND
      in the state dir), and removes a stale marker it owns.
   3. The marker path function keeps same-named files in different
      folders from colliding (name + short sha256 of the resolved
      path), and every marker lands inside the learned-state dir.

B. ONNX fallback digest pin (issue #171, unit 2)
   1. A digest match downloads and installs both model files.
   2. A digest mismatch fails closed with the defined line and leaves
      no partial install (neither model file, no .part leftovers).
   3. An artifact with no committed digest is refused before any fetch
      (defined line), and the honest pending row lands in the
      learned-state approvals file (model-approvals.json).
   4. Offline behavior is unchanged: present files mean no fetch.
   5. The committed digest record parses and pins both artifacts with
      a revision, 64-hex sha256 digests, and byte counts.
"""
import functools
import hashlib
import http.server
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vt = load_module("trust_voice_tells", PLUGIN_DIR / "hooks" / "voice_tells.py")

CLEAN_TEXT = ("The scanner loads the rules from the shared module, "
              "so the hook and the checker cannot drift.")
TELL_TEXT = ("In order to move forward, the team unlocked seamless value "
             "during the audit, and the review reads it.")


def voice_check_env(tdp, learned):
    return {**os.environ, "HERMES_HOME": str(tdp),
            "VOICE_GATE_LOG": str(tdp / "gate.log"),
            "VOICE_GATE_VECTOR": "off",
            "VOICE_LEARNED_DIR": str(learned)}


def run_voice_check(script, env):
    return subprocess.run([sys.executable, "-I",
                           str(PLUGIN_DIR / "hooks" / "voice_check.py"), str(script)],
                          capture_output=True, text=True, errors="replace", env=env)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve_dir(root):
    """A loopback-only static file server over root; returns (server, base_url)."""
    handler = functools.partial(_QuietHandler, directory=str(root))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


# A. Marker relocation ----------------------------------------------------------
saved_learned = vt.LEARNED_DIR
try:
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        learned = tdp / "learned-state"
        learned.mkdir()
        content = tdp / "content"
        content.mkdir()
        vt.LEARNED_DIR = learned
        env = voice_check_env(tdp, learned)

        # A1: clean scan -> marker in the learned-state dir, none beside the source
        clean_f = content / "clean.md"
        clean_f.write_text(CLEAN_TEXT, encoding="utf-8")
        r1 = run_voice_check(clean_f, env)
        try:
            marker = vt.voice_pass_marker(clean_f)
            a1_state = (r1.returncode == 0 and "PASS" in r1.stdout
                        and marker.is_file()
                        and marker.parent == learned)
            a1_beside = not list(content.glob("*.voice-pass"))
            a1_content = False
            if marker.is_file():
                text = marker.read_text(encoding="utf-8")
                try:
                    stamp = datetime.fromisoformat(text.strip())
                    a1_content = text.endswith("\n") and stamp.tzinfo is not None
                except ValueError:
                    a1_content = False
            ck(a1_state, "marker: a clean scan writes the marker into the learned-state "
                         "dir (VOICE_LEARNED_DIR chain), exit 0 + PASS line",
               repr(r1.stdout[:120]))
            ck(a1_beside, "marker: no marker lands beside the scanned source file",
               str(list(content.glob('*.voice-pass'))))
            ck(a1_content, "marker: the marker content stays a UTC ISO timestamp line",
               repr(text if marker.is_file() else "missing"))
        except AttributeError as e:
            ck(False, "marker: voice_pass_marker exists (unit 1 not built yet?)", repr(e))

        # A2: failing scan -> no marker beside the source AND none in the state dir
        tell_f = content / "probe.md"
        tell_f.write_text(TELL_TEXT, encoding="utf-8")
        r2 = run_voice_check(tell_f, env)
        try:
            state_marker = vt.voice_pass_marker(tell_f)
            ck(r2.returncode == 1
               and not list(content.glob("*.voice-pass"))
               and not state_marker.exists(),
               "marker: a failing scan writes no marker beside the source "
               "and none in the state dir", repr(r2.stdout[:120]))
        except AttributeError as e:
            ck(False, "marker: voice_pass_marker exists (fail case)", repr(e))

        # A3: same-named files in two folders never share a marker
        try:
            f1 = content / "a" / "report.md"
            f2 = content / "b" / "report.md"
            f1.parent.mkdir()
            f2.parent.mkdir()
            f1.write_text(CLEAN_TEXT, encoding="utf-8")
            f2.write_text(CLEAN_TEXT, encoding="utf-8")
            m1, m2 = vt.voice_pass_marker(f1), vt.voice_pass_marker(f2)
            ck(m1 != m2 and m1.parent == learned and m2.parent == learned
               and m1.name.startswith("report.md-") and m1.name.endswith(".voice-pass"),
               "marker: same-named files in different folders get distinct "
               "markers inside the learned-state dir", f"{m1.name} vs {m2.name}")
        except AttributeError as e:
            ck(False, "marker: voice_pass_marker exists (collision case)", repr(e))
finally:
    vt.LEARNED_DIR = saved_learned

# B. ONNX fallback digest pin ---------------------------------------------------
saved = {k: getattr(vt, k) for k in ("ONNX_DIR", "ONNX_BASE", "DIGESTS_PATH", "LEARNED_DIR",
                                     "_LEGACY_ONNX_DIR")
         if hasattr(vt, k)}
try:
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        learned = tdp / "learned-state"
        learned.mkdir()
        vt.LEARNED_DIR = learned
        model_bytes = b"fake onnx model bytes for the digest contract test\n" * 8
        tok_bytes = b'{"model": {"vocab": {"[CLS]": 101}}}'
        want_model = hashlib.sha256(model_bytes).hexdigest()
        want_tok = hashlib.sha256(tok_bytes).hexdigest()

        def set_record(rec):
            p = tdp / "record.json"
            p.write_text(json.dumps(rec), encoding="utf-8")
            vt.DIGESTS_PATH = p

        _dir_n = [0]

        def reset_dirs():
            _dir_n[0] += 1
            od = tdp / f"onnx-dir-{_dir_n[0]}"   # a fresh dir every section
            od.mkdir()
            vt.ONNX_DIR = od
            # the 1.20.0 legacy-HERMES_HOME fallback must stay inside the
            # sandbox too (a real machine cache would answer first)
            vt._LEGACY_ONNX_DIR = tdp / f"legacy-onnx-{_dir_n[0]}" / vt.ONNX_MODEL
            return od

        # B1: digest match downloads and installs both files
        srv = None
        try:
            payload = tdp / "payload"
            (payload / "onnx").mkdir(parents=True)
            (payload / "onnx" / "model_quantized.onnx").write_bytes(model_bytes)
            (payload / "tokenizer.json").write_bytes(tok_bytes)
            srv, base = serve_dir(payload)
            vt.ONNX_BASE = base
            od = reset_dirs()
            set_record({"format": 1, "model": "bge-small-en-v1.5", "publisher": "Xenova",
                        "revision": "0" * 64, "recorded": "2026-11-28",
                        "artifacts": {
                            "onnx/model_quantized.onnx": {"sha256": want_model,
                                                          "bytes": len(model_bytes)},
                            "tokenizer.json": {"sha256": want_tok,
                                               "bytes": len(tok_bytes)}}})
            try:
                vt._ensure_model_files()
                installed = ((od / "model_quantized.onnx").read_bytes() == model_bytes
                             and (od / "tokenizer.json").read_bytes() == tok_bytes
                             and not list(od.glob("*.part")))
                ck(installed, "digest: a matching record downloads and installs "
                              "both model files with no .part leftovers",
                   str(sorted(p.name for p in od.iterdir())))
            except AttributeError:
                ck(False, "digest: _ensure_model_files exists (unit 2 not built yet?)", "")
            except Exception as e:
                ck(False, "digest: a matching record installs cleanly", repr(e))
        finally:
            if srv is not None:
                srv.shutdown()

        # B2: digest mismatch fails closed, no partial install
        try:
            payload = tdp / "payload2"
            (payload / "onnx").mkdir(parents=True)
            (payload / "onnx" / "model_quantized.onnx").write_bytes(model_bytes)
            (payload / "tokenizer.json").write_bytes(tok_bytes)
            srv, base = serve_dir(payload)
            vt.ONNX_BASE = base
            od = reset_dirs()
            wrong = "0" * 64
            set_record({"format": 1, "artifacts": {
                "onnx/model_quantized.onnx": {"sha256": want_model, "bytes": len(model_bytes)},
                "tokenizer.json": {"sha256": wrong, "bytes": len(tok_bytes)}}})
            try:
                vt._ensure_model_files()
                ck(False, "digest: a mismatch must raise", "no error raised")
            except ValueError as e:
                left = sorted(p.name for p in od.iterdir())
                ck("sha256 mismatch for tokenizer.json" in str(e) and want_tok in str(e),
                   "digest: a mismatch fails closed with the defined line "
                   "(expected + actual digests named)", str(e))
                ck(left == [], "digest: a mismatch leaves no partial install "
                               "(no model file, no .part)", str(left))
            finally:
                srv.shutdown()
        except AttributeError:
            ck(False, "digest: _ensure_model_files exists (mismatch case)", "")

        # B3: no committed digest -> refused before any fetch + honest approvals row
        try:
            vt.ONNX_BASE = "http://127.0.0.1:1"   # a refusal must never touch the network
            od = reset_dirs()
            set_record({"format": 1, "artifacts": {}})
            try:
                vt._ensure_model_files()
                ck(False, "digest: an unpinned artifact must refuse", "no error raised")
            except ValueError as e:
                row_file = learned / "state" / "model-approvals.json"
                rows = []
                if row_file.is_file():
                    data = json.loads(row_file.read_text(encoding="utf-8"))
                    rows = data.get("pending") if isinstance(data, dict) else []
                ck(str(e).startswith("no committed sha256 digest for onnx/model_quantized.onnx"),
                   "digest: an unpinned artifact refuses with the defined line "
                   "(fail closed, no fetch attempted)", str(e))
                ck(list(od.iterdir()) == [],
                   "digest: the refused fetch installs nothing", str(list(od.iterdir())))
                ck(len(rows) == 1 and rows[0].get("artifact") == "onnx/model_quantized.onnx"
                   and rows[0].get("digest") is None and "digest" in rows[0].get("note", ""),
                   "approvals: the honest no-digest row lands in the learned-state "
                   "approvals file with digest null and a plain note", json.dumps(rows))
        except AttributeError:
            ck(False, "digest: _ensure_model_files exists (no-digest case)", "")

        # B4: offline behavior unchanged - present files mean no fetch
        od = reset_dirs()
        (od / "model_quantized.onnx").write_bytes(model_bytes)
        (od / "tokenizer.json").write_bytes(tok_bytes)
        vt.ONNX_BASE = "http://127.0.0.1:1"
        set_record({"format": 1, "artifacts": {}})
        try:
            vt._ensure_model_files()
            untouched = ((od / "model_quantized.onnx").read_bytes() == model_bytes
                         and (od / "tokenizer.json").read_bytes() == tok_bytes)
            ck(untouched, "digest: offline installs behave exactly as before "
                          "(present files, no fetch, bytes untouched)", "")
        except Exception as e:
            ck(False, "digest: offline installs raise nothing", repr(e))
finally:
    for k, v in saved.items():
        setattr(vt, k, v)

# B5: the committed digest record pins both hosted artifacts --------------------
try:
    rec = json.loads((PLUGIN_DIR / "hooks" / "model-digests.json").read_text(encoding="utf-8"))
    arts = rec.get("artifacts") if isinstance(rec, dict) else None
    rev = rec.get("revision", "") if isinstance(rec, dict) else ""
    pair_ok = (isinstance(arts, dict)
               and sorted(arts) == ["onnx/model_quantized.onnx", "tokenizer.json"]
               and all(isinstance(a.get("sha256"), str) and len(a["sha256"]) == 64
                       and isinstance(a.get("bytes"), int) and a["bytes"] > 0
                       for a in arts.values()))
    ck(bool(pair_ok) and len(rev) == 40 and all(c in "0123456789abcdef" for c in rev),
       "digest: the committed record pins both artifacts with a git revision, "
       "64-hex sha256 digests, and byte counts", json.dumps(rec)[:200])
except FileNotFoundError:
    ck(False, "digest: model-digests.json is committed", "file absent")
except Exception as e:
    ck(False, "digest: committed record parses", repr(e))

print(f"\ntrust hardening: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
