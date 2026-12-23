#!/usr/bin/env python3
"""Contract tests for the Signal-B family diagnostic over surprisal artifacts
(issue #301, 1.25.3).

Run: python3 tests/humanizer/test_signal_b_diagnostic.py
Exit 0 = every contract gate green.

The contract this file pins:

1. One signal only: acceptance_check.py reads the offline surprisal artifacts
   (learned/surprisal-cache.json) and adds ONE diagnostic value, mean
   surprisal L10-21 in base-two bits. The docstring records why mean
   surprisal was chosen over the UID deviation rate and contour burstiness.
2. Offline diagnostic only: the value is report-only, never gate, never
   advisory, and the gate path (gate.py, voice_tells.py, the battery core)
   never references it or the cache.
3. Backend constraint (#267 local-LM posture): a row counts as local-LM only
   when it carries a model name and snapshot id with
   snapshot_sha256 == sha256(snapshot_id) and a finite positive L10-21.
4. Fail-open: absent, unreadable, mismatched-model, ambiguous, or foreign
   artifacts are omitted with a reason, never an error and never a 0.0.
5. Output shape: --json rows carry the additive surprisal_diagnostic record;
   plain rows carry the mean_surprisal fragment.
6. stdlib-only: the module-scope imports stay in the stdlib set.
"""
import ast
import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
PLUGIN_DIR = REPO_ROOT / "humanizer"
TOOL = PLUGIN_DIR / "learn" / "acceptance_check.py"
TEXT = "The team reads the plan and ships the change."
ALLOWED_IMPORTS = {"argparse", "hashlib", "importlib", "json", "math",
                   "os", "re", "sys", "pathlib"}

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


ac = load_module("acceptance_check_signal_b_contract", TOOL)
vs = load_module("voice_surprisal_signal_b_contract", PLUGIN_DIR / "learn" / "voice_surprisal.py")
src = TOOL.read_text(encoding="utf-8")

# 1. one signal, documented rationale -----------------------------------------
ck(ac.SURPRISAL_SIGNAL == "mean_surprisal" and ac.SURPRISAL_ROW == "L10-21",
   "one signal: mean_surprisal over L10-21 (base-two bits)",
   f"{ac.SURPRISAL_SIGNAL}/{ac.SURPRISAL_ROW}")
doc = ac.__doc__ or ""
ck("mean surprisal" in doc and "L10-23" in doc and "L10-26" in doc
   and "never gate" in doc and "never advisory" in doc,
   "docstring records mean surprisal as the choice over UID deviation and burstiness "
   "and states never gate / never advisory")

# 2. backend constraint documented --------------------------------------------
ck("local LM" in doc and "#267" in doc and "HF_HUB_OFFLINE" in doc
   and "no logprobs" in doc,
   "docstring records the local-LM-only backend constraint and the #267 posture")
ck("foreign artifacts are omitted" in doc,
   "docstring defines foreign-artifact omission")

# 3. pure diagnostic pins ------------------------------------------------------
MODEL = "gpt2"
SNAP_ID = "gpt2"
SNAP_SHA = hashlib.sha256(SNAP_ID.encode("utf-8")).hexdigest()


def make_row(model=MODEL, snapshot_id=SNAP_ID, snapshot_sha=SNAP_SHA,
             rows=None, text=TEXT):
    return {"model": model, "text_sha256": vs.text_digest(text),
            "snapshot_id": snapshot_id, "snapshot_sha256": snapshot_sha,
            "rows": {"L10-21": 2.5, "L10-22": 1.0, "L10-23": 0.2,
                     "L10-24": 0.0, "L10-25": 0.5, "L10-26": -0.5}
            if rows is None else rows}


def cache_with(row, text=TEXT):
    key = vs.cache_key(vs.text_digest(text), row["model"], row["snapshot_sha256"])
    return {key: row}


saved_model = os.environ.get("VOICE_SURPRISAL_MODEL")
os.environ["VOICE_SURPRISAL_MODEL"] = "gpt2"
try:
    good = ac.surprisal_diagnostic(TEXT, cache_with(make_row()))
    ck(good == {"signal": "mean_surprisal", "status": "ok", "value": 2.5,
                "unit": "bits", "model": "gpt2"},
       "valid local-LM row -> mean surprisal 2.5 bits", str(good))

    absent = ac.surprisal_diagnostic(TEXT, None)
    ck(absent["status"] == "omitted" and "no local-LM surprisal artifact" in absent["reason"]
       and "value" not in absent,
       "absent cache -> omitted with a reason (fail-open, never 0.0)", str(absent))

    no_hit = ac.surprisal_diagnostic(TEXT, {})
    ck(no_hit["status"] == "omitted" and "for this text" in no_hit["reason"],
       "cache without this text/model -> omitted with a reason", str(no_hit))

    wrong_model = ac.surprisal_diagnostic(TEXT, cache_with(make_row(model="gpt2-xl")))
    ck(wrong_model["status"] == "omitted" and "for this text" in wrong_model["reason"],
       "a row for another model does not match the configured local model", str(wrong_model))

    bad_sha = ac.surprisal_diagnostic(TEXT, cache_with(make_row(snapshot_sha="0" * 64)))
    ck(bad_sha["status"] == "omitted" and "foreign surprisal artifact" in bad_sha["reason"]
       and "snapshot digest" in bad_sha["reason"],
       "foreign artifact (snapshot digest mismatch) -> omitted with a reason", str(bad_sha))

    no_id = ac.surprisal_diagnostic(TEXT, cache_with(make_row(snapshot_id="")))
    ck(no_id["status"] == "omitted" and "foreign surprisal artifact" in no_id["reason"],
       "foreign artifact (missing snapshot id) -> omitted with a reason", str(no_id))

    for label, bad_value in (("none", None), ("zero", 0.0), ("negative", -1.5),
                             ("string", "2.5"), ("bool", True)):
        bad = ac.surprisal_diagnostic(TEXT, cache_with(make_row(rows={"L10-21": bad_value})))
        ck(bad["status"] == "omitted" and "L10-21" in bad["reason"],
           f"invalid mean surprisal ({label}) -> omitted with a reason", str(bad))

    row_a = make_row()
    key_a = vs.cache_key(vs.text_digest(TEXT), "gpt2", SNAP_SHA)
    twin = make_row(snapshot_id="gpt2")
    twin["snapshot_sha256"] = SNAP_SHA
    key_b = vs.cache_key(vs.text_digest(TEXT), "gpt2", "1" * 64)
    twin["snapshot_sha256"] = "1" * 64
    ambiguous = ac.surprisal_diagnostic(TEXT, {key_a: row_a, key_b: twin})
    ck(ambiguous["status"] == "omitted" and "for this text" in ambiguous["reason"],
       "two snapshots for one text -> ambiguous miss, omitted with a reason", str(ambiguous))

    ck(ac.format_surprisal_diagnostic(good) == "mean_surprisal=2.5 bits (gpt2)"
       and ac.format_surprisal_diagnostic(absent).startswith("mean_surprisal=omitted ("),
       "plain fragment names the value or the omission reason")
finally:
    if saved_model is None:
        os.environ.pop("VOICE_SURPRISAL_MODEL", None)
    else:
        os.environ["VOICE_SURPRISAL_MODEL"] = saved_model

# 4. stdout / CLI contract (subprocess, offline, temp learned dir) ------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    draft = tdp / "draft.md"
    draft.write_text(TEXT, encoding="utf-8")
    profile = tdp / "profile.json"
    profile.write_text(json.dumps({"function_words": {
        "words": ["the"], "mean": {"the": 0.0}, "stddev": {"the": 1.0}}}),
        encoding="utf-8")

    def run_cli(learned, extra=()):
        env = {**os.environ, "VOICE_LEARNED_DIR": str(learned),
               "VOICE_SURPRISAL_MODEL": "gpt2", "PATH": "/usr/bin:/bin"}
        return subprocess.run([sys.executable, "-I", str(TOOL), str(draft),
                               "--profile", str(profile)] + list(extra),
                              capture_output=True, text=True, env=env)

    absent_dir = tdp / "learned-absent"
    absent_dir.mkdir()
    r_abs = run_cli(absent_dir, ("--json",))
    try:
        j_abs = json.loads(r_abs.stdout)
        diag_abs = j_abs[0].get("surprisal_diagnostic") or {}
        ck(r_abs.returncode == 0 and diag_abs.get("status") == "omitted"
           and "no local-LM surprisal artifact" in diag_abs.get("reason", "")
           and "burrows_delta" in j_abs[0],
           "CLI with absent cache: exit 0, row keeps Delta and omits the diagnostic "
           "with a reason", (r_abs.stdout + r_abs.stderr).strip()[:160])
    except Exception as e:
        ck(False, "CLI with absent cache JSON parse", repr(e))
    r_abs_txt = run_cli(absent_dir)
    ck(r_abs_txt.returncode == 0 and "mean_surprisal=omitted (" in r_abs_txt.stdout
       and "burrows_delta=" in r_abs_txt.stdout,
       "CLI plain output with absent cache: omits with a reason, exit 0",
       r_abs_txt.stdout.strip()[:160])

    good_dir = tdp / "learned-good"
    good_dir.mkdir()
    # save_cache writes under VOICE_LEARNED_DIR; point it at good_dir for the write
    old_learned = os.environ.get("VOICE_LEARNED_DIR")
    os.environ["VOICE_LEARNED_DIR"] = str(good_dir)
    try:
        vs.save_cache({vs.cache_key(vs.text_digest(TEXT), "gpt2", SNAP_SHA): make_row()})
    finally:
        if old_learned is None:
            os.environ.pop("VOICE_LEARNED_DIR", None)
        else:
            os.environ["VOICE_LEARNED_DIR"] = old_learned
    r_good = run_cli(good_dir, ("--json",))
    try:
        j_good = json.loads(r_good.stdout)
        diag_good = j_good[0].get("surprisal_diagnostic") or {}
        ck(r_good.returncode == 0 and diag_good.get("status") == "ok"
           and diag_good.get("value") == 2.5 and diag_good.get("model") == "gpt2",
           "CLI with a valid local-LM cache row: row carries mean_surprisal 2.5 bits",
           r_good.stdout.strip()[:160])
    except Exception as e:
        ck(False, "CLI with valid cache JSON parse", repr(e))
    r_good_txt = run_cli(good_dir)
    ck(r_good_txt.returncode == 0
       and "mean_surprisal=2.5 bits (gpt2)" in r_good_txt.stdout,
       "CLI plain output with valid cache: prints mean_surprisal value",
       r_good_txt.stdout.strip()[:160])

    corrupt_dir = tdp / "learned-corrupt"
    corrupt_dir.mkdir()
    (corrupt_dir / "surprisal-cache.json").write_text("{corrupt json", encoding="utf-8")
    r_corrupt = run_cli(corrupt_dir, ("--json",))
    try:
        jc = json.loads(r_corrupt.stdout)
        dc = jc[0].get("surprisal_diagnostic") or {}
        ck(r_corrupt.returncode == 0 and dc.get("status") == "omitted"
           and "no local-LM surprisal artifact" in dc.get("reason", ""),
           "CLI with corrupt cache: exit 0, diagnostic omitted with a reason",
           r_corrupt.stdout.strip()[:120])
    except Exception as e:
        ck(False, "CLI corrupt cache JSON parse", repr(e))

    foreign_dir = tdp / "learned-foreign"
    foreign_dir.mkdir()
    (foreign_dir / "surprisal-cache.json").write_text(json.dumps({"rows": {
        vs.cache_key(vs.text_digest(TEXT), "gpt2", "0" * 64):
            make_row(snapshot_sha="0" * 64)}}), encoding="utf-8")
    r_foreign = run_cli(foreign_dir, ("--json",))
    try:
        jf = json.loads(r_foreign.stdout)
        df = jf[0].get("surprisal_diagnostic") or {}
        ck(r_foreign.returncode == 0 and df.get("status") == "omitted"
           and "foreign surprisal artifact" in df.get("reason", ""),
           "CLI with a foreign artifact: exit 0, diagnostic omitted with a reason",
           r_foreign.stdout.strip()[:120])
    except Exception as e:
        ck(False, "CLI foreign cache JSON parse", repr(e))

# 5. zero gate coupling + stdlib-only module scope ----------------------------
gate_sources = []
for rel in ("hooks/gate.py", "hooks/voice_tells.py", "hooks/gate_measures.py",
            "learn/voice_battery_core.py"):
    p = PLUGIN_DIR / rel
    if p.is_file():
        gate_sources.append((rel, p.read_text(encoding="utf-8")))
ck(all("surprisal_diagnostic" not in s and "mean_surprisal" not in s
       and "surprisal-cache.json" not in s for _rel, s in gate_sources),
   "zero gate coupling: the gate path never references the diagnostic or the cache",
   ", ".join(rel for rel, s in gate_sources
             if "surprisal_diagnostic" in s or "mean_surprisal" in s
             or "surprisal-cache.json" in s))
ck("import voice_surprisal" not in src
   and '"gate.py"' not in src and '"voice_tells.py"' not in src
   and 'gate"' not in src,
   "acceptance_check never imports the gate or the scanner")

tree = ast.parse(src)
module_imports = set()
for node in tree.body:
    if isinstance(node, ast.Import):
        module_imports.update(a.name.split(".")[0] for a in node.names)
    elif isinstance(node, ast.ImportFrom) and node.module:
        module_imports.add(node.module.split(".")[0])
ck(module_imports <= ALLOWED_IMPORTS,
   "stdlib-only: module-scope imports stay in the stdlib set",
   str(sorted(module_imports)))

# 6. lazy offline posture: reading artifacts loads no LM ----------------------
ck("load_scorer" not in src and "minicons" not in src and "transformers" not in src,
   "acceptance_check reads the cache rows only and loads no LM extra")

print(f"\nsignal-B diagnostic contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
