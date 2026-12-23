#!/usr/bin/env python3
"""Per-family per-glob file exceptions contract tests (issue #169).

Run: python3 tests/humanizer/test_exceptions.py
(also loads clean under: python -m unittest tests.humanizer.test_exceptions)
Exit 0 = every contract gate green.

Sections:

A. absent / empty / broken config = today's behavior, byte-identical
   1. The env key unset: the --file pass line is the exact plain pass JSON.
   2. An empty config object ({}): byte-identical stdout to the unset run,
      fail path, exit 4 both; no stderr note (a valid empty config is quiet).
   3. An empty env value reads unset: byte-identical stdout AND a silent
      stderr.
   4. A config file that does not exist: byte-identical stdout to the unset
      run, exit codes equal, exactly one stderr note line (fail-open warn).
   5. A config file that is not JSON: the same fail-open warn shape.
B. a matching glob suppresses the named family (partial suppression)
   1. A file under a matching glob with one em dash hit and one banned hit,
      config {"banned": [glob]}: exit 4; the fail decision counts only the
      unsuppressed hits (hit_count drops by the suppressed count); the
      suppressed rows appear in findings with "suppressed": true and their
      family id; the kept rows keep the exact ["hit", "domain"] shape;
      a suppressed_count field joins the JSON.
   2. Determinism: a second run prints byte-identical stdout.
C. a non-matching path is byte-identical to no config (same text, same
   flags: stdout equal byte for byte, exit codes equal).
D. a suppressed-only fail is a PASS that stays visible: exit 0, status
   pass, suppressed_count equals the warn-mode hit count, every carried
   row reads suppressed=true, no instruction, no REPAIR text, and the
   JSON keys are exactly the pass keys plus suppressed_count + findings.
E. the "all" catch-all suppresses every family for a matching file (same
   visible-pass shape as D).
F. human lines and the human pass line
   1. Suppressed findings keep their instruction lines with a visible
      " [suppressed]" tag; unsuppressed lines carry none.
   2. The human pass line stays byte-identical: a clean file under a
      matching glob prints the exact plain pass JSON (no suppressed
      fields when nothing was suppressed).
G. config errors
   1. A family name that names no registered family: exit 2, empty
      stdout, exactly one stderr line naming the family.
   2. The same error fires with stdin input too (a config error is path
      independent).
H. stdin mode is unaffected: a valid config with a matching-shaped glob
   changes nothing when no path is passed (stdout byte-identical to the
   unset run, exit codes equal).
I. the render-marker law: voice_check.py ignores the exceptions file
   1. With the exceptions file set to suppress everything for the file,
      voice_check still fails a telling file (exit 1, stdout byte-equal
      to the unset run) and still writes no marker.
   2. The delivery gate with the same config and path answers the
      visible suppressed pass (the two surfaces differ by law).
J. the gate-only layers are addressable by their short ids
   1. Config {"S6": [glob]} suppresses the S6 vague-intensifier row and
      keeps the S1/S3/S4 rows (exit 4, one suppressed S6 row).
   2. Config {"battery marker": [glob]} suppresses the battery marker
      row (a suppressed-only visible pass, suppressed_count 1).
K. the docs carry the law: HOOKS.md documents the key, the visibility
   rule, the render-marker law, and the no-default-exceptions rule;
   SKILL.md names the key; PROVENANCE.md carries the origin row.
L. the gate imports stdlib only (fnmatch joins the pin set).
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
CHECK = PLUGIN_DIR / "hooks" / "voice_check.py"
HOOKS_MD = PLUGIN_DIR / "hooks" / "HOOKS.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
PROV_MD = REPO_ROOT / "PROVENANCE.md"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


CLEAN = "The scanner loads the rules from the shared module, so the hook and the checker cannot drift."
# Exactly two regex families: em dash (one row, first match wins) and one
# banned word. No STE row (14 words, no passive, no -ing chain, no
# intensifier), no battery marker word ("seamless" is not in the marker list).
MIX = "The pilot \u2014 a quiet one \u2014 leaned on a seamless stack and finished early."
# One battery marker word only ("solace" is in the marker list, in no regex
# label, and the sentence stays short and active).
MARKER = "The pilot found solace in the quiet build window and finished early."
# Two battery marker words ("solace", "reminder") plus the em dash and the
# banned word: the per-break suppressed-tagging fixture (F2). The sentences
# stay short and active, so no other family joins.
MIXMARK = ("The pilot found solace in the quiet build window and finished early. "
           "The pilot read a reminder about the launch. The pilot \u2014 a quiet one \u2014 "
           "leaned on a seamless stack.")
# Four STE rows: S1 (22 words), S3 ("was completed"), S4 ("in order to"),
# S6 ("really"). No battery marker word.
STEXT = ("The configuration was completed in order to provide a really robust "
         "system that everybody in the building uses daily without any problems.")
TELL = "Use `leverage` in the build script before the audit reads the seamless stack."

MATCH_GLOB = "**/legacy/*.md"
MATCH_CFG = {"banned": [MATCH_GLOB]}


def gate_env(tdp, exc=None):
    """Hermetic gate env: tmp home/log/learned, vector layer off; the
    exceptions key only when a value is named (never inherited)."""
    env = {**os.environ, "HERMES_HOME": str(tdp), "VOICE_GATE_VECTOR": "off",
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    env.pop("VOICE_GATE_EXCEPTIONS", None)
    env.pop("VOICE_GATE_MODE", None)
    if exc is not None:
        env["VOICE_GATE_EXCEPTIONS"] = exc
    return env


def write_cfg(tdp, obj, name="exc.json"):
    p = tdp / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return str(p)


def run_gate(tdp, exc=None, text=None, path=None):
    """One gate run. With path: the CLI file mode (--file; the file is the
    text, stdin stays empty). Without path: stdin mode (no path known)."""
    argv = [sys.executable, "-I", str(GATE)]
    if path is not None:
        argv += ["--file", str(path)]
    return subprocess.run(argv, input=(text if text is not None else ""),
                          capture_output=True, text=True, errors="replace",
                          env=gate_env(tdp, exc))


# A. absent / empty / broken config ------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(CLEAN, encoding="utf-8")
    r = run_gate(tdp, None, path=f)
    ck(r.returncode == 0 and r.stdout.strip()
       == '{"status": "pass", "surface": "public", "tokens_to_model": 0, '
           '"instrument": {"ruleset_version": "1.25.1", "battery_version": "1.3.0", '
           '"learned_digests": "none", "surface": "public", "situation": "public", '
           '"profile": "public"}, '
           '"measures": {"repeats": 0, "polite": 0.0, "conc_mean": 3.35, '
           '"conc_cov": 77.8, "conc_n": [9, 7]}}',
       "absent: the unset key keeps the exact plain pass JSON on a --file run",
       repr(r.stdout[:80]))
    cfg = write_cfg(tdp, {})
    r_e = run_gate(tdp, cfg, path=f)  # empty config object, path would match
    ck(r_e.returncode == r.returncode and r_e.stdout == r.stdout,
       "empty: an empty config object is byte-identical to unset (pass path)")
    ck(r_e.stderr.strip() == "",
       "empty: a valid empty config prints no stderr note")
    f2 = legacy / "sloppy.md"
    f2.write_text(MIX, encoding="utf-8")
    r_b = run_gate(tdp, None, path=f2)
    r_e2 = run_gate(tdp, cfg, path=f2)
    ck(r_b.returncode == 4 and r_e2.returncode == 4 and r_e2.stdout == r_b.stdout,
       "empty: the fail path is byte-identical to unset under an empty config")
    r_v = run_gate(tdp, "", path=f)
    ck(r_v.returncode == 0 and r_v.stdout == r.stdout and r_v.stderr.strip() == "",
       "empty: an empty env value reads unset (byte-identical, silent stderr)")
    r_m = run_gate(tdp, str(tdp / "nope.json"), path=f)
    ck(r_m.returncode == 0 and r_m.stdout == r.stdout,
       "unreadable: a missing config file runs the default posture (byte-equal stdout)")
    ck(len(r_m.stderr.strip().splitlines()) == 1 and "VOICE_GATE_EXCEPTIONS" in r_m.stderr,
       "unreadable: the missing config warns once on stderr",
       repr(r_m.stderr[:100]))
    bad = tdp / "bad.json"
    bad.write_text("not json at all", encoding="utf-8")
    r_j = run_gate(tdp, str(bad), path=f2)
    ck(r_j.returncode == 4 and r_j.stdout == r_b.stdout
       and len(r_j.stderr.strip().splitlines()) == 1,
       "unreadable: a non-JSON config warns once and stays byte-identical (fail path)")

# B. a matching glob suppresses the named family ------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(MIX, encoding="utf-8")
    warn = run_gate(tdp, None, path=f)
    try:
        warn_j = json.loads(warn.stdout)
    except Exception:
        warn_j = {}
    ck(warn.returncode == 4 and warn_j.get("hit_count", 0) >= 2,
       "baseline: the mixed text fails with both families at the warn posture",
       f"exit={warn.returncode} hits={warn_j.get('hit_count')}")
    cfg = write_cfg(tdp, MATCH_CFG)
    r = run_gate(tdp, cfg, path=f)
    try:
        j = json.loads(r.stdout)
        sup = [x for x in j.get("findings", []) if x.get("suppressed")]
        kept = [x for x in j.get("findings", []) if not x.get("suppressed")]
        ck(r.returncode == 4 and j["status"] == "fail",
           "suppress: the fail decision stands while one family is suppressed")
        ck(j.get("suppressed_count") == 1 and len(sup) == 1,
           "suppress: one suppressed row, counted once in suppressed_count",
           f"count={j.get('suppressed_count')} rows={len(sup)}")
        ck(j["hit_count"] == warn_j["hit_count"] - j["suppressed_count"],
           "suppress: hit_count counts only unsuppressed hits",
           f"hit_count={j['hit_count']} warn={warn_j['hit_count']}")
        ck(all(x.get("family") == "banned" for x in sup),
           "suppress: the suppressed row names its family id",
           repr(sup))
        ck(all(list(x) == ["hit", "domain"] for x in kept) and kept,
           "suppress: kept rows keep the exact [hit, domain] shape",
           repr(kept))
        ck(all(list(x)[-1] == "suppressed" for x in sup),
           "suppress: the suppressed key sits last on a suppressed row")
    except Exception as e:
        ck(False, "suppress: fail JSON parse", repr(e))
    r2 = run_gate(tdp, cfg, path=f)
    ck(r2.returncode == r.returncode and r2.stdout == r.stdout,
       "suppress: a second run is byte-identical (deterministic)")
    r3 = run_gate(tdp, cfg, text=MIX, path=f)  # hook shape: stdin text + the path
    try:
        j3 = json.loads(r3.stdout)
        ck(r3.returncode == 4 and j3.get("suppressed_count") == 1
           and j3["status"] == "fail",
           "suppress: a hook adapter passing --file with stdin text gets the "
           "same suppression (the path rides with the flag)",
           f"exit={r3.returncode} out={r3.stdout[:60]!r}")
    except Exception as e:
        ck(False, "suppress: hook-shape parse", repr(e))

# C. a non-matching path is byte-identical -------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    other = tdp / "other"
    other.mkdir()
    f = other / "draft.md"
    f.write_text(MIX, encoding="utf-8")
    cfg = write_cfg(tdp, MATCH_CFG)
    r_on = run_gate(tdp, cfg, path=f)
    r_off = run_gate(tdp, None, path=f)
    ck(r_on.returncode == r_off.returncode == 4 and r_on.stdout == r_off.stdout,
       "nomatch: a non-matching path is byte-identical to no config (fail path)")

# D. a suppressed-only fail is a visible pass ----------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(MIX, encoding="utf-8")
    warn = run_gate(tdp, None, path=f)
    try:
        warn_j = json.loads(warn.stdout)
    except Exception:
        warn_j = {}
    cfg = write_cfg(tdp, {"banned": [MATCH_GLOB], "em dash": [MATCH_GLOB]})
    r = run_gate(tdp, cfg, path=f)
    try:
        j = json.loads(r.stdout)
        ck(r.returncode == 0 and j["status"] == "pass",
           "visible-pass: a fully suppressed fail answers exit 0 status pass")
        ck(j.get("suppressed_count") == warn_j["hit_count"],
           "visible-pass: suppressed_count equals the warn-mode hit count",
           f"sup={j.get('suppressed_count')} warn={warn_j['hit_count']}")
        ck(j.get("findings") and all(x.get("suppressed") is True for x in j["findings"]),
           "visible-pass: every carried row reads suppressed true (never a fake clean pass)")
        ck("instruction" not in j and "REPAIR" not in r.stdout,
           "visible-pass: no instruction and no REPAIR text on the visible pass")
        ck(list(j) == ["status", "surface", "tokens_to_model", "instrument",
                       "measures", "suppressed_count", "findings"],
           "visible-pass: the JSON keys are the pass keys plus the two fields",
           repr(list(j)))
    except Exception as e:
        ck(False, "visible-pass: parse", repr(e))

# E. the all catch-all ----------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(MIX, encoding="utf-8")
    warn = run_gate(tdp, None, path=f)
    try:
        warn_j = json.loads(warn.stdout)
    except Exception:
        warn_j = {}
    cfg = write_cfg(tdp, {"all": [MATCH_GLOB]})
    r = run_gate(tdp, cfg, path=f)
    try:
        j = json.loads(r.stdout)
        ck(r.returncode == 0 and j["status"] == "pass"
           and j.get("suppressed_count") == warn_j["hit_count"]
           and all(x.get("suppressed") is True for x in j.get("findings", [])),
           "all: the catch-all suppresses every family for a matching file "
           "(same visible-pass shape)")
    except Exception as e:
        ck(False, "all: parse", repr(e))

# F. human lines and the human pass line ----------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(MIX, encoding="utf-8")
    cfg = write_cfg(tdp, MATCH_CFG)
    r = run_gate(tdp, cfg, path=f)
    try:
        j = json.loads(r.stdout)
        ins = j.get("instruction", "")
        tag_lines = [ln for ln in ins.splitlines() if ln.strip().startswith("- ")
                     and ln.rstrip().endswith("[suppressed]")]
        plain_lines = [ln for ln in ins.splitlines() if ln.strip().startswith("- ")
                       and not ln.rstrip().endswith("[suppressed]")]
        ck(r.returncode == 4 and len(tag_lines) >= 1 and len(plain_lines) >= 1,
           "lines: the instruction keeps the suppressed line tagged and the "
           "kept line plain",
           f"tagged={len(tag_lines)} plain={len(plain_lines)}")
        ck(" [suppressed]" in ins and ins.count("[suppressed]") == len(tag_lines),
           "lines: the tag reads ' [suppressed]' and appears once per tagged line")
        f2 = legacy / "clean.md"
        f2.write_text(CLEAN, encoding="utf-8")
        r_c = run_gate(tdp, cfg, path=f2)
        ck(r_c.returncode == 0 and r_c.stdout.strip()
           == '{"status": "pass", "surface": "public", "tokens_to_model": 0, '
           '"instrument": {"ruleset_version": "1.25.1", "battery_version": "1.3.0", '
           '"learned_digests": "none", "surface": "public", "situation": "public", '
           '"profile": "public"}, '
           '"measures": {"repeats": 0, "polite": 0.0, "conc_mean": 3.35, '
           '"conc_cov": 77.8, "conc_n": [9, 7]}}',
           "lines: the human pass line stays byte-identical under an active "
           "config with nothing suppressed",
           repr(r_c.stdout[:80]))
    except Exception as e:
        ck(False, "lines: parse", repr(e))

# F2. per-break suppressed tagging (1.14.0, short-text wave): every suppressed
# hit keeps its own tagged line next to the kept plain lines -------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(MIXMARK, encoding="utf-8")
    cfg = write_cfg(tdp, {"battery marker": [MATCH_GLOB]})
    r = run_gate(tdp, cfg, path=f)
    try:
        j = json.loads(r.stdout)
        ins = j.get("instruction", "")
        tag_lines = [ln for ln in ins.splitlines() if ln.strip().startswith("- ")
                     and ln.rstrip().endswith("[suppressed]")]
        plain_lines = [ln for ln in ins.splitlines() if ln.strip().startswith("- ")
                       and not ln.rstrip().endswith("[suppressed]")]
        ck(r.returncode == 4 and j["status"] == "fail"
           and j.get("suppressed_count") == 2 and j.get("hit_count") == 2,
           "lines2: two suppressed battery hits count once each in suppressed_count, "
           "and the kept hits alone carry the fail",
           f"suppressed={j.get('suppressed_count')} hits={j.get('hit_count')}")
        ck(len(tag_lines) == 2 and len(plain_lines) == 2
           and all("battery marker" in ln for ln in tag_lines)
           and j.get("reported", 0) == 4,
           "lines2: each suppressed hit keeps its own ' [suppressed]' line beside "
           "the kept plain lines (per-break repair naming)")
        ck("solace" in " ".join(tag_lines) and "reminder" in " ".join(tag_lines),
           "lines2: both suppressed marker words stay named (one line per break)")
    except Exception as e:
        ck(False, "lines2: parse", repr(e))

# G. config errors ---------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(MIX, encoding="utf-8")
    cfg = write_cfg(tdp, {"totally unknown family": [MATCH_GLOB]})
    r = run_gate(tdp, cfg, path=f)
    ck(r.returncode == 2 and r.stdout.strip() == "",
       "error: an unknown family name is a config error (exit 2, empty stdout)",
       f"exit={r.returncode} out={r.stdout[:60]!r}")
    ck(len(r.stderr.strip().splitlines()) == 1
       and "totally unknown family" in r.stderr,
       "error: exactly one stderr line names the unknown family",
       repr(r.stderr[:120]))
    r_s = run_gate(tdp, cfg, text=MIX)  # stdin mode, no path: still a config error
    ck(r_s.returncode == 2 and "totally unknown family" in r_s.stderr,
       "error: the config error fires in stdin mode too (path independent)")

# H. stdin mode is unaffected -----------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    cfg = write_cfg(tdp, {"em dash": ["**/*.md"], "banned": ["**/*.md"]})
    r_on = run_gate(tdp, cfg, text=MIX)   # stdin: no path is known
    r_off = run_gate(tdp, None, text=MIX)
    ck(r_on.returncode == r_off.returncode == 4 and r_on.stdout == r_off.stdout,
       "stdin: a valid config changes nothing when no path is passed "
       "(byte-identical)")

# I. the render-marker law: voice_check ignores the exceptions file ---------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned-state"
    learned.mkdir()
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "telling.md"
    f.write_text(TELL, encoding="utf-8")
    cfg = write_cfg(tdp, {"all": ["**/*.md"]})
    base_env = {**os.environ, "VOICE_GATE_VECTOR": "off", "HERMES_HOME": str(tdp),
                "VOICE_GATE_LOG": str(tdp / "gate.log"),
                "VOICE_LEARNED_DIR": str(learned)}
    base_env.pop("VOICE_GATE_EXCEPTIONS", None)
    r_on = subprocess.run([sys.executable, "-I", str(CHECK), str(f)],
                          capture_output=True, text=True, errors="replace",
                          env={**base_env, "VOICE_GATE_EXCEPTIONS": cfg})
    r_off = subprocess.run([sys.executable, "-I", str(CHECK), str(f)],
                           capture_output=True, text=True, errors="replace",
                           env=base_env)
    ck(r_on.returncode == 1 and r_on.stdout == r_off.stdout
       and r_on.stdout.startswith("FAIL "),
       "render: voice_check fails the telling file with the exceptions file "
       "set (stdout byte-equal to unset)",
       f"exit={r_on.returncode} out={r_on.stdout[:40]!r}")
    spec = importlib.util.spec_from_file_location(
        "exc_voice_tells", PLUGIN_DIR / "hooks" / "voice_tells.py")
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    saved = vt.LEARNED_DIR
    vt.LEARNED_DIR = learned
    try:
        marker = vt.voice_pass_marker(f)
    finally:
        vt.LEARNED_DIR = saved
    ck(not marker.is_file(),
       "render: no marker is minted while the exceptions file is set "
       "(the render-marker contract is not waivable)")
    gr = subprocess.run([sys.executable, "-I", str(GATE), "--file", str(f)],
                        capture_output=True, text=True, errors="replace",
                        env={**gate_env(tdp, cfg), "VOICE_LEARNED_DIR": str(learned)})
    try:
        gj = json.loads(gr.stdout)
        ck(gr.returncode == 0 and gj["status"] == "pass"
           and gj.get("suppressed_count", 0) >= 1,
           "render: the delivery gate answers the visible suppressed pass "
           "for the same file (the two surfaces differ by law)",
           f"exit={gr.returncode} out={gr.stdout[:80]!r}")
    except Exception as e:
        ck(False, "render: gate parse", repr(e))

# J. the gate-only layers are addressable by their short ids ----------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    legacy = tdp / "legacy"
    legacy.mkdir()
    f = legacy / "draft.md"
    f.write_text(STEXT, encoding="utf-8")
    cfg = write_cfg(tdp, {"S6": [MATCH_GLOB]})
    r = run_gate(tdp, cfg, path=f)
    try:
        j = json.loads(r.stdout)
        sup = [x for x in j.get("findings", []) if x.get("suppressed")]
        ck(r.returncode == 4
           and j.get("suppressed_count") == 1
           and len(sup) == 1 and sup[0].get("family") == "S6",
           "ste: the S6 id suppresses the intensifier row and keeps the rest",
           f"count={j.get('suppressed_count')} sup={sup}")
    except Exception as e:
        ck(False, "ste: parse", repr(e))
    f2 = legacy / "marker.md"
    f2.write_text(MARKER, encoding="utf-8")
    warn = run_gate(tdp, None, path=f2)
    ck(warn.returncode == 4,
       "battery: the marker word alone fails the warn posture",
       f"exit={warn.returncode} out={warn.stdout[:60]!r}")
    cfg2 = write_cfg(tdp, {"battery marker": [MATCH_GLOB]}, name="exc2.json")
    r2 = run_gate(tdp, cfg2, path=f2)
    try:
        j2 = json.loads(r2.stdout)
        ck(r2.returncode == 0 and j2["status"] == "pass"
           and j2.get("suppressed_count") == 1
           and j2["findings"][0].get("family") == "battery marker"
           and j2["findings"][0].get("suppressed") is True,
           "battery: the battery marker id suppresses the marker row "
           "(visible pass, count 1)",
           repr(r2.stdout[:120]))
    except Exception as e:
        ck(False, "battery: parse", repr(e))

# K. the docs carry the law --------------------------------------------------------------
hooks = HOOKS_MD.read_text(encoding="utf-8") if HOOKS_MD.is_file() else ""
skill = SKILL_MD.read_text(encoding="utf-8") if SKILL_MD.is_file() else ""
prov = PROV_MD.read_text(encoding="utf-8") if PROV_MD.is_file() else ""
ck("VOICE_GATE_EXCEPTIONS" in hooks and "suppressed" in hooks
   and "ignores the exceptions file" in hooks
   and "No default exceptions" in hooks
   and "normcase" in hooks,
   "docs: HOOKS.md carries the key, the visibility rule, the render-marker "
   "law, the no-default rule, and the normcase rule")
ck("VOICE_GATE_EXCEPTIONS" in skill,
   "docs: SKILL.md names the exceptions key")
ck("issue #169" in prov,
   "docs: PROVENANCE.md carries the origin row (issue #169)")

# L. the gate imports stdlib only --------------------------------------------------------
ck(GATE.is_file(), "imports: hooks/gate.py exists")
if GATE.is_file():
    tree = ast.parse(GATE.read_text(encoding="utf-8"))
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"fnmatch", "hashlib", "importlib.util", "json", "os",
                       "re", "sys", "pathlib", "time"},
       "imports: the gate imports stdlib only (fnmatch and time join the pin set)",
       str(sorted(top_imports)))

print(f"\nfile exceptions contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
