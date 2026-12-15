#!/usr/bin/env python3
"""Style-embed extra contract tests (1.16.0, opt-in, default OFF).

Run: python3 tests/humanizer/test_style_embed.py
(also loads clean under: python -m unittest tests.humanizer.test_style_embed)
Exit 0 = every contract gate green. Offline: no download happens in tests;
the model side uses a local bundle (the installer's local-file override)
and the pip/network stage is exercised through deterministic stand-ins.

Sections:

A. The env-key law: the extra runs only when VOICE_STYLE_EMBED reads a
   true value (1/on/true/yes, case- and space-insensitive); unset, empty,
   and unknown read OFF.
B. The cache dir: the VOICE_STYLE_CACHE override wins; the per-OS default
   is a user-writable path outside the repo.
C. The installer machine: idempotent steps (venv -> deps -> model ->
   verify) with completed steps skipped on re-runs; a missing wheel set
   and a denied cache dir each fail with one reason and no partial state;
   a local bundle dir/zip fills the model step; the pinned hashes and
   wheel versions are the constants.
D. Graceful skip: with no cache and no bundle, load() answers (None,
   reason) and the gate answers its normal row with no style_match key
   (the scan outcome never depends on the extra).
E. The gate disabled path is byte-identical (covered with the onnx
   never-imports law in test_gate_measures section G; here: the enabled
   path with a broken cache still exits 0 and keeps the base row shape).
F. Status: one plain line naming cache, venv, deps, model, reference,
   and the pinned hash prefix.
G. Payload law: the module imports stdlib only at load; the onnx stack
   imports only inside _deps (lazy), never at module import.
"""
import ast
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
ROOT = HERE.parent.parent                            # repo root
PLUGIN = ROOT / "humanizer"

fails = []


def ck(cond, name, detail=""):
    print("%-4s %s %s" % ("OK" if cond else "FAIL", name, detail))
    if not cond:
        fails.append(name)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


se = load_module("style_embed_test", PLUGIN / "hooks" / "style_embed.py")

# ---- A. the env-key law ----------------------------------------------------------
ck(se.enabled("") is False and se.enabled(None) is False
   and se.enabled("off") is False and se.enabled("0") is False,
   "A: unset/empty/unknown read OFF (the default gate never loads the extra)")
ck(all(se.enabled(v) for v in ("1", "on", "ON", "true", "TRUE", "yes", " yes "))
   and se.enabled(" 1 ") is True,
   "A: the true values read case- and space-insensitively")

# ---- B. the cache dir --------------------------------------------------------------
ck(se.cache_root("/tmp/override") == "/tmp/override",
   "B: the explicit override wins")
root = se.cache_root("")
low = root.lower()
ck("humanizer" not in low and "oliver-tree" not in low,
   "B: the default cache lives outside the repo", "(%s)" % root)

# ---- C. the installer machine (offline stand-ins) -----------------------------------
ck(se.PIP_PINS == ["onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy==2.5.5"]
   and se.PIP_PINS_311 == ["onnxruntime==1.32.0", "tokenizers==0.23.3", "numpy==2.4.6"]
   and se.pip_pins() == (se.PIP_PINS if sys.version_info >= (3, 12) else se.PIP_PINS_311),
   "C: the wheel pins are the bench-verified constants, per interpreter "
   "(numpy 2.5.x publishes no cp311 wheel)", repr(se.pip_pins()))
ck(se.MODEL_SHA256 == "ce7b1f7e9eef3ae2ecf85d231c0372c595d1d0a10e657271b9f8b59ad9aeb1ed",
   "C: the model hash pin is the measured int8 digest")
ck(sorted(se.BUNDLE_MEMBERS) == sorted(["model_int8.onnx", "tokenizer.json",
   "sentence_bert_config.json", "tokenizer_config.json", "config.json",
   "special_tokens_map.json"]),
   "C: the bundle carries the model plus the tokenizer files")

_real_deps_present = se._deps_present
_real_sha = se._sha256


def fake_deps_present(py):
    return True


def fake_sha(path, chunk=1 << 20):
    return se.MODEL_SHA256


with tempfile.TemporaryDirectory() as td:
    bundle = pathlib.Path(td) / "bundle"
    bundle.mkdir()
    for name in se.BUNDLE_MEMBERS:
        (bundle / name).write_text("placeholder %s" % name, encoding="utf-8")
    se._deps_present = fake_deps_present
    se._sha256 = fake_sha
    try:
        cache = pathlib.Path(td) / "cache"
        log = []
        ok, why = se.install(root=str(cache), local_bundle=str(bundle),
                             log=log.append)
        ck(ok and "installed" in why and any("venv" in s for s in log)
           and any("model (local bundle)" in s for s in log),
           "C: a fresh cache installs venv + model from a local bundle "
           "(deps present = pip step skipped)", why)
        ck((pathlib.Path(cache) / "model" / "model_int8.onnx").is_file(),
           "C: the model lands in the cache's model dir")
        ok2, why2 = se.install(root=str(cache), local_bundle=str(bundle),
                               log=log.append)
        ck(ok2 and "model (kept)" in why2 and "venv (kept)" in why2,
           "C: re-runs skip completed steps (idempotent)", why2)
        missing = pathlib.Path(td) / "bundle2"
        missing.mkdir()
        (missing / "model_int8.onnx").write_text("x", encoding="utf-8")
        ok3, why3 = se.install(root=str(pathlib.Path(td) / "cache2"),
                               local_bundle=str(missing), log=None)
        ck(not ok3 and "misses" in why3,
           "C: a bundle missing tokenizer files fails with one reason",
           why3)
        notabundle = pathlib.Path(td) / "notabundle.txt"
        notabundle.write_text("x", encoding="utf-8")
        ok4, why4 = se.install(root=str(pathlib.Path(td) / "cache3"),
                               local_bundle=str(notabundle), log=None)
        ck(not ok4 and "neither a dir nor a zip" in why4,
           "C: a non-dir non-zip local bundle fails with one reason", why4)

        def fake_deps_absent(py):
            return False

        real_run = se._run

        def run_venv_only(cmd, log=None):
            return "venv" in cmd

        se._deps_present = fake_deps_absent
        se._run = run_venv_only
        try:
            ok5, why5 = se.install(root=str(pathlib.Path(td) / "cache4"),
                                   local_bundle=str(bundle), log=None)
            ck(not ok5 and "pip install failed" in why5,
               "C: a failed wheel install fails with one reason and no "
               "partial model", why5)
            ck(not (pathlib.Path(td) / "cache4" / "model").exists(),
               "C: no model lands when the wheels never installed")
            se._run = lambda cmd, log=None: False
            ok6, why6 = se.install(root=str(pathlib.Path(td) / "cache5"),
                                   local_bundle=str(bundle), log=None)
            ck(not ok6 and "venv creation failed" in why6,
               "C: a failed venv creation fails with one reason", why6)
        finally:
            se._run = real_run
    finally:
        se._deps_present = _real_deps_present
        se._sha256 = _real_sha

# ---- D. graceful skip -----------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    emb, why = se.load(root=str(pathlib.Path(td)), local_bundle=None,
                       do_install=False)
    ck(emb is None and "venv missing" in why,
       "D: load with no install and no venv answers (None, reason)", why)
    env = {k: v for k, v in os.environ.items()
           if k not in ("VOICE_GATE_MODE", "VOICE_GATE_EXCEPTIONS",
                        "VOICE_RULES_STATE", "VOICE_GATE_VECTOR",
                        "VOICE_LEARNED_DIR", "VOICE_GATE_LOG",
                        "VOICE_STYLE_CACHE")}
    env.update({"VOICE_STYLE_EMBED": "1",
                # The old posture pointed the child at the DEFAULT cache,
                # whose install state is machine state, so the check could
                # only pass where that cache did not verify: with a completed
                # matching venv the enabled row carries style_match (red on a
                # 3.11 host), with a same-minor different-build venv the child
                # hard-crashed importing the foreign onnxruntime (access
                # violation, anaconda 3.11.5 vs a uv-cpython-3.11.15 venv,
                # child rc 0xC0000005), and on 3.15.2 it passed only by the
                # version-mismatch accident. An empty temp cache is wrong too:
                # the frictionless law installs on the first enabled call
                # (network, minutes, then style_match appears). The offline
                # deterministic shape: a cache whose venv slot is a plain
                # file - venv creation fails with its one plain reason on
                # every interpreter, the enabled gate skips the field and
                # answers its normal row, which is the fail-open posture
                # under test.
                "VOICE_STYLE_CACHE": str(pathlib.Path(td) / "style-cache"),
                "VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                "VOICE_GATE_LOG": str(pathlib.Path(td) / "gate.log")})
    (pathlib.Path(td) / "style-cache").mkdir()
    (pathlib.Path(td) / "style-cache" / "venv").write_text("", encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(PLUGIN / "hooks" / "gate.py"),
                        "--surface", "public"],
                       input="Set the timeout.\n\nShip it.",
                       capture_output=True, text=True, env=env)
    row = json.loads(r.stdout)
    ck(r.returncode == 0 and row["status"] == "pass"
       and "style_match" not in row,
       "D: the enabled gate with an unloadable style stack skips the field "
       "and answers its normal row (fail-open)", r.stdout[:100])

# ---- E. the disabled row keeps its base shape -----------------------------------------
with tempfile.TemporaryDirectory() as td:
    env = {k: v for k, v in os.environ.items()
           if k not in ("VOICE_GATE_MODE", "VOICE_GATE_EXCEPTIONS",
                        "VOICE_RULES_STATE", "VOICE_GATE_VECTOR",
                        "VOICE_LEARNED_DIR", "VOICE_GATE_LOG",
                        "VOICE_STYLE_EMBED", "VOICE_STYLE_CACHE")}
    env.update({"VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                "VOICE_GATE_LOG": str(pathlib.Path(td) / "gate.log")})
    r = subprocess.run([sys.executable, "-I", str(PLUGIN / "hooks" / "gate.py"),
                        "--surface", "public"],
                       input="Set the timeout.\n\nShip it.",
                       capture_output=True, text=True, env=env)
    row = json.loads(r.stdout)
    ck(r.returncode == 0 and "style_match" not in row
       and list(row) == ["status", "surface", "tokens_to_model", "instrument",
                         "measures"],
       "E: the disabled gate row keeps the exact base key order "
       "(no style key, the onnx stack never imports in-process)",
       repr(list(row)))

# ---- F. status --------------------------------------------------------------------------
line = se.status()
ck("cache" in line and "venv" in line and "deps" in line and "model" in line
   and "reference shipped" in line and "ce7b1f7e9eef3ae2" in line,
   "F: the status line names cache, venv, deps, model, reference, and "
   "the pinned hash prefix", line[:120])

# ---- G. payload law ----------------------------------------------------------------------
src = (PLUGIN / "hooks" / "style_embed.py").read_text(encoding="utf-8")
tree = ast.parse(src)
top_imports = set()
for node in tree.body:
    if isinstance(node, ast.Import):
        top_imports.update(a.name.split(".")[0] for a in node.names)
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        top_imports.add(node.module.split(".")[0])
ck(top_imports <= {"argparse", "hashlib", "importlib", "json", "os",
                   "subprocess", "sys", "zipfile", "time"},
   "G: the module-level imports are stdlib only (nothing onnx at load)",
   "(top imports: %s)" % sorted(top_imports))
lazy_ok = False
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name == "_deps":
        for sub in ast.walk(node):
            if isinstance(sub, ast.ImportFrom) and sub.module == "tokenizers":
                lazy_ok = True
ck(lazy_ok, "G: the tokenizers import sits inside _deps (lazy, extra only)")

# ---- summary -----------------------------------------------------------------------------
print("style embed contract: %d failure(s)" % len(fails))
for f in fails:
    print("  failed:", f)
sys.exit(1 if fails else 0)
