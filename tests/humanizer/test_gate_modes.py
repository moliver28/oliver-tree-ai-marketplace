#!/usr/bin/env python3
"""Gate mode contract tests (issue #164: warn / improve / skip).

Run: python3 tests/humanizer/test_gate_modes.py
(also loads clean under: python -m unittest tests.humanizer.test_gate_modes)
Exit 0 = every contract gate green.

Sections:

A. warn byte-identity (the default; the pre-mode behavior)
   1. The pass line is byte-identical with the key unset, set to warn,
      set to improve, and set to an unknown value (fallback = warn).
   2. The fail JSON is byte-identical across the same four settings
      (exit 4 everywhere).
   3. The chat surface keeps the same identity (unset vs improve).
B. skip honesty (findings suppressed, never a fake clean pass)
   1. Telling text in skip mode: exit 0, status "skip", the suppressed
      count matches the warn-mode hit count, and the output carries no
      instruction, no findings, no REPAIR text, and never status pass.
   2. Clean text in skip mode: status "skip" with hit count 0 - still
      visibly a skipped pass, never a fake pass line.
   3. The chat surface keeps the honest skip shape.
   4. Values read case-insensitively with surrounding spaces dropped;
      any other value reads warn (byte-identical to unset).
   5. voice_check.py ignores the knob: with mode skip it still fails a
      telling file and still passes (and marks) a clean file, so the
      render-marker contract cannot be defeated by the mode.
C. improve resolves to warn at the hook (named check; equality proof).
D. the improve revise-loop cap helper (hooks/revise.py, command flow)
   1. The cap constants: CAP_DEFAULT 2, CAP_MAX 6; stdlib-only imports.
   2. --start arms a fresh loop (counter 0) in the relocated state dir.
   3. --status reads the counter; no state reads one honest line.
   4. The --next ladder: two revision opportunities (exit 0, "1 of 2"
      then "2 of 2"), then the cap (exit 3 stop report), and the stop
      is idempotent (a repeated call prints the same report).
   5. The stop report shape: STOP line, cap note in plain words, the
      remaining count, finding lines with their domain tags, a hand-edit
      closing line, and no percentage anywhere.
   6. With no findings array, the stop report lists the fail JSON's
      instruction fix lines instead (STE/battery-only fails stay honest).
   7. Usage errors exit 2: non-JSON stdin, a non-fail JSON, and a fail
      JSON without a hit count.
   8. --clear removes the state; the next --next ladder starts fresh.
   9. A real gate fail JSON drives the same ladder end to end, and the
      stop report's remaining count equals the gate's hit_count.
  10. Determinism: the same ladder in a fresh state dir prints the same
      lines byte for byte. No wall-clock asserts anywhere.
  11. State relocation: the state file lands under the VOICE_LEARNED_DIR
      chain and never inside the repository.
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
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/
GATE = PLUGIN_DIR / "hooks" / "gate.py"
REVISE = PLUGIN_DIR / "hooks" / "revise.py"
CHECK = PLUGIN_DIR / "hooks" / "voice_check.py"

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


CLEAN = "The scanner loads the rules from the shared module, so the hook and the checker cannot drift."
SLOPPY = ("The tool serves as a foundation for innovation, and that is okay. "
          "It is not just about speed, it is about unlocking value at the end of the day.")
TELL = "Use `leverage` in the build script before the audit reads the seamless stack."
CHAT_STE = ("The configuration was completed in order to provide a really robust "
            "system that everybody in the building uses daily without any problems.")


def gate_env(tdp, mode=None):
    """Hermetic gate env: tmp home/log/learned, vector layer off, the mode
    key only when a mode is named (never inherited from the machine)."""
    env = {**os.environ, "HERMES_HOME": str(tdp), "VOICE_GATE_VECTOR": "off",
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    env.pop("VOICE_GATE_MODE", None)
    if mode is not None:
        env["VOICE_GATE_MODE"] = mode
    return env


def run_gate(text, tdp, mode=None, surface=None):
    argv = [sys.executable, "-I", str(GATE)]
    if surface:
        argv += ["--surface", surface]
    return subprocess.run(argv, input=text, capture_output=True, text=True,
                          errors="replace", env=gate_env(tdp, mode))


def run_revise(args, tdp, stdin_text=None):
    env = {**os.environ, "HERMES_HOME": str(tdp),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    env.pop("VOICE_GATE_MODE", None)
    return subprocess.run([sys.executable, "-I", str(REVISE)] + args,
                          input=stdin_text, capture_output=True, text=True,
                          errors="replace", env=env)


# A. warn byte-identity ----------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    runs = {m: run_gate(CLEAN, tdp, m) for m in
            (None, "warn", "improve", "totally-unknown-value")}
    outs = {m: r.stdout.strip() for m, r in runs.items()}
    ck(all(r.returncode == 0 for r in runs.values()),
       "warn: the clean text exits 0 under unset/warn/improve/unknown")
    ck(len(set(outs.values())) == 1
       and outs[None] == '{"status": "pass", "surface": "public", "tokens_to_model": 0, '
           '"instrument": {"ruleset_version": "1.16.0", "battery_version": "1.3.0", '
           '"learned_digests": "none", "surface": "public", "situation": "public", '
           '"profile": "public"}, '
           '"measures": {"repeats": 0, "polite": 0.0, "conc_mean": 3.35, '
           '"conc_cov": 77.8, "conc_n": [9, 7]}}',
       "warn: the pass line is byte-identical under unset/warn/improve/unknown "
       "(the additive keys are the 1.16.0 instrument stamp (AM-15) and the 1.16.0 measures block)",
       repr(sorted(set(outs.values()))))
    fruns = {m: run_gate(SLOPPY, tdp, m) for m in
             (None, "warn", "improve", "totally-unknown-value")}
    fout = {m: r.stdout.strip() for m, r in fruns.items()}
    ck(all(r.returncode == 4 for r in fruns.values()),
       "warn: the sloppy text exits 4 under unset/warn/improve/unknown")
    ck(len(set(fout.values())) == 1
       and json.loads(fout[None])["status"] == "fail",
       "warn: the fail JSON is byte-identical under unset/warn/improve/unknown")
    r_chat_w = run_gate(CLEAN, tdp, None, surface="chat")
    r_chat_i = run_gate(CLEAN, tdp, "improve", surface="chat")
    ck(r_chat_w.returncode == 0 and r_chat_i.returncode == 0
       and r_chat_w.stdout == r_chat_i.stdout,
       "warn: the chat pass line is byte-identical unset vs improve")

# B. skip honesty ----------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    warn_fail = run_gate(SLOPPY, tdp, "warn")
    warn_j = json.loads(warn_fail.stdout)
    skip_fail = run_gate(SLOPPY, tdp, "skip")
    try:
        j = json.loads(skip_fail.stdout)
        ck(skip_fail.returncode == 0 and j["status"] == "skip",
           "skip: telling text exits 0 with status skip (never a fail, never a pass)")
        ck(j.get("hit_count") == warn_j["hit_count"],
           "skip: the suppressed hit count matches the warn-mode hit count",
           f"skip={j.get('hit_count')} warn={warn_j['hit_count']}")
        ck("instruction" not in j and "findings" not in j
           and "REPAIR" not in skip_fail.stdout
           and list(j) == ["status", "surface", "hit_count", "tokens_to_model",
                           "instrument", "measures"],
           "skip: the skip JSON carries no instruction, no findings, no REPAIR text")
    except Exception as e:
        ck(False, "skip: skip JSON parse on telling text", repr(e))
    skip_clean = run_gate(CLEAN, tdp, "skip")
    try:
        jc = json.loads(skip_clean.stdout)
        ck(skip_clean.returncode == 0 and jc["status"] == "skip"
           and jc["hit_count"] == 0,
           "skip: clean text still reads status skip with count 0 (never a fake pass)")
    except Exception as e:
        ck(False, "skip: skip JSON parse on clean text", repr(e))
    skip_chat = run_gate(CHAT_STE, tdp, "skip", surface="chat")
    try:
        jb = json.loads(skip_chat.stdout)
        ck(skip_chat.returncode == 0 and jb["status"] == "skip"
           and jb["surface"] == "chat",
           "skip: the chat surface keeps the honest skip shape")
    except Exception as e:
        ck(False, "skip: chat skip JSON parse", repr(e))
    r_pad = run_gate(SLOPPY, tdp, "  SKIP ")
    r_low = run_gate(CLEAN, tdp, "Warn")
    try:
        ck(r_pad.returncode == 0 and json.loads(r_pad.stdout)["status"] == "skip",
           "skip: value reads case-insensitively with spaces dropped")
        ck(r_low.returncode == 0 and r_low.stdout.strip()
           == '{"status": "pass", "surface": "public", "tokens_to_model": 0, '
               '"instrument": {"ruleset_version": "1.16.0", "battery_version": "1.3.0", '
               '"learned_digests": "none", "surface": "public", "situation": "public", '
               '"profile": "public"}, '
               '"measures": {"repeats": 0, "polite": 0.0, "conc_mean": 3.35, '
               '"conc_cov": 77.8, "conc_n": [9, 7]}}',
           "warn: a cased warn value stays byte-identical to unset")
    except Exception as e:
        ck(False, "skip: cased value parse", repr(e))

# B5. voice_check ignores the knob (render-marker law) ----------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned-state"
    learned.mkdir()
    env = {**os.environ, "VOICE_GATE_VECTOR": "off", "HERMES_HOME": str(tdp),
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(learned), "VOICE_GATE_MODE": "skip"}
    telling = tdp / "telling.md"
    telling.write_text(TELL, encoding="utf-8")
    r1 = subprocess.run([sys.executable, "-I", str(CHECK), str(telling)],
                        capture_output=True, text=True, errors="replace", env=env)
    clean_f = tdp / "clean.md"
    clean_f.write_text(CLEAN, encoding="utf-8")
    r2 = subprocess.run([sys.executable, "-I", str(CHECK), str(clean_f)],
                        capture_output=True, text=True, errors="replace", env=env)
    vt = load_module("modes_voice_tells", PLUGIN_DIR / "hooks" / "voice_tells.py")
    saved = vt.LEARNED_DIR
    vt.LEARNED_DIR = learned
    try:
        marker = vt.voice_pass_marker(clean_f)
    finally:
        vt.LEARNED_DIR = saved
    ck(r1.returncode == 1 and r1.stdout.startswith("FAIL "),
       "skip: voice_check still fails a telling file with mode skip "
       "(findings never suppressed at the render-check path)",
       f"exit={r1.returncode} out={r1.stdout[:40]!r}")
    ck(r2.returncode == 0 and "PASS" in r2.stdout and marker.is_file(),
       "skip: voice_check clean pass unchanged with mode skip (marker still written)")

# C. improve resolves to warn at the hook (named contract check) ------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    base = run_gate(TELL, tdp, None)
    impr = run_gate(TELL, tdp, "improve")
    ck(impr.returncode == 4 and impr.stdout == base.stdout,
       "improve: at the hook the fail output is byte-identical to warn "
       "(findings raised once; the loop lives in the command flow)")

# D. the improve revise-loop cap helper -------------------------------------------
vt_self = None
if REVISE.is_file():
    vt_self = load_module("modes_revise", REVISE)
ck(vt_self is not None and getattr(vt_self, "CAP_DEFAULT", 0) == 2
   and getattr(vt_self, "CAP_MAX", 0) == 6,
   "cap: the helper exists and the cap constants are CAP_DEFAULT 2 / CAP_MAX 6")
if REVISE.is_file():
    tree = ast.parse(REVISE.read_text(encoding="utf-8"))
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "json", "os", "sys", "pathlib"},
       "cap: the helper imports stdlib only (no network, no model path)",
       str(sorted(top_imports)))

FAIL3 = json.dumps({
    "status": "fail", "surface": "public", "hit_count": 3,
    "instruction": "REPAIR, DO NOT REWRITE.\n- fix one\n- fix two",
    "findings": [
        {"hit": "em dash (U+2014): use comma, period, colon or parentheses",
         "domain": "prose"},
        {"hit": "negative parallelism 'not just/merely/only' construction",
         "domain": "prose"}]})


def ladder_lines(tdp):
    """One full ladder: start, two opportunities, the cap, a repeat."""
    outs = []
    r0 = run_revise(["--start"], tdp)
    outs.append((r0.returncode, r0.stdout.strip()))
    r1 = run_revise(["--next"], tdp, FAIL3)
    outs.append((r1.returncode, r1.stdout.strip()))
    r2 = run_revise(["--next"], tdp, FAIL3)
    outs.append((r2.returncode, r2.stdout.strip()))
    r3 = run_revise(["--next"], tdp, FAIL3)
    outs.append((r3.returncode, r3.stdout.strip()))
    r4 = run_revise(["--next"], tdp, FAIL3)
    outs.append((r4.returncode, r4.stdout.strip()))
    return outs, r3


with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r_arm = run_revise(["--start"], tdp)
    st = tdp / "learned" / "state" / "revise-loop.json"
    try:
        st_json = json.loads(st.read_text(encoding="utf-8"))
    except Exception as e:
        st_json = {}
    ck(r_arm.returncode == 0
       and r_arm.stdout.strip() == "revise: loop armed (0 of 2 revisions used)"
       and st.is_file() and st_json.get("cap") == 2 and st_json.get("used") == 0,
       "cap: --start arms a fresh loop and writes the relocated state file",
       repr((r_arm.returncode, r_arm.stdout.strip(), st_json)))
    rs = run_revise(["--status"], tdp)
    ck(rs.returncode == 0 and rs.stdout.strip() == "revise: 0 of 2 revisions used",
       "cap: --status reads the armed counter", repr(rs.stdout.strip()))
    outs, r3 = ladder_lines(tdp)
    with tempfile.TemporaryDirectory() as td2:
        rs2 = run_revise(["--status"], pathlib.Path(td2))
        ck(rs2.returncode == 0 and rs2.stdout.strip() == "revise: no loop state",
           "cap: --status with no state reads one honest line",
           repr(rs2.stdout.strip()))
    ck(outs[1][0] == 0 and "1 of 2 revisions used" in outs[1][1]
       and "re-run the gate" in outs[1][1],
       "cap: the first fail allows one revision opportunity (1 of 2)",
       repr(outs[1]))
    ck(outs[2][0] == 0 and "2 of 2 revisions used" in outs[2][1],
       "cap: the second fail allows the second (and last) opportunity",
       repr(outs[2]))
    ck(outs[3][0] == 3 and outs[3][1].startswith("STOP:"),
       "cap: the third fail hits the cap and prints the stop report (exit 3)",
       repr(outs[3][:80]))
    ck(outs[4] == outs[3],
       "cap: the stop is idempotent (a repeated call prints the same report)")
    rep = outs[3][1]
    ck("2 of 2 revisions used" in rep and "3 findings remain" in rep
       and "\n- " in rep and "[domain: prose]" in rep
       and "Edit by hand" in rep and "%" not in rep,
       "cap: the stop report carries the cap note, the remaining count, "
       "finding lines with domains, the closing line, and no percentage",
       repr(rep))
    with tempfile.TemporaryDirectory() as td3:
        outs_b, _ = ladder_lines(pathlib.Path(td3))
        ck(outs == outs_b,
           "cap: the ladder is deterministic across fresh state dirs "
           "(byte-identical lines)")
    rc = run_revise(["--clear"], tdp)
    st2 = tdp / "learned" / "state" / "revise-loop.json"
    ck(rc.returncode == 0 and not st2.exists(),
       "cap: --clear removes the state")
    rn = run_revise(["--next"], tdp, FAIL3)
    ck(rn.returncode == 0 and "1 of 2 revisions used" in rn.stdout,
       "cap: after --clear the next ladder starts fresh", repr(rn.stdout.strip()))

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r_bad = run_revise(["--next"], tdp, "not json at all")
    r_pass = run_revise(["--next"], tdp, json.dumps({"status": "pass"}))
    r_nohc = run_revise(["--next"], tdp,
                        json.dumps({"status": "fail", "findings": []}))
    ck(r_bad.returncode == 2 and r_bad.stderr.strip() != "",
       "cap: non-JSON stdin is a usage error (exit 2, one stderr line)",
       repr(r_bad.stderr[:60]))
    ck(r_pass.returncode == 2,
       "cap: a non-fail JSON is a usage error (exit 2)")
    ck(r_nohc.returncode == 2,
       "cap: a fail JSON without a hit count is a usage error (exit 2)")
    j_empty = json.dumps({"status": "fail", "hit_count": 2,
                          "instruction": "REPAIR, DO NOT REWRITE.\n- S6 delete the intensifier.\n- S1 split the sentence."})
    r_e1 = run_revise(["--start"], tdp)
    run_revise(["--next"], tdp, j_empty)
    run_revise(["--next"], tdp, j_empty)
    r_e3 = run_revise(["--next"], tdp, j_empty)
    ck(r_e3.returncode == 3 and "2 findings remain" in r_e3.stdout
       and "\n- S6" in r_e3.stdout and "\n- S1" in r_e3.stdout,
       "cap: with no findings array the stop report lists the instruction "
       "fix lines (STE-only fails stay honest)",
       repr(r_e3.stdout[:120]))

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    rg = run_gate(TELL, tdp, "warn")
    gate_fail = rg.stdout
    gj = json.loads(gate_fail)
    run_revise(["--start"], tdp)
    ra = run_revise(["--next"], tdp, gate_fail)
    rb = run_revise(["--next"], tdp, gate_fail)
    rcap = run_revise(["--next"], tdp, gate_fail)
    ck(ra.returncode == 0 and rb.returncode == 0 and rcap.returncode == 3
       and f"{gj['hit_count']} findings remain" in rcap.stdout,
       "cap: a real gate fail JSON drives the ladder end to end; the stop "
       "report's remaining count equals the gate hit_count",
       f"gate hit_count={gj['hit_count']}")

# D11. state relocation ------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    run_revise(["--start"], tdp)
    st = tdp / "learned" / "state" / "revise-loop.json"
    repo_state = PLUGIN_DIR / "learned" / "state" / "revise-loop.json"
    ck(st.is_file() and not repo_state.exists(),
       "cap: the state lands under the VOICE_LEARNED_DIR chain, never the repo")

print(f"\ngate modes contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
