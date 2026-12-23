#!/usr/bin/env python3
"""Contract tests for the machine-hardening fixes (audit F1-F4, P1-1..P1-4).

Run: python3 tests/humanizer/test_machine_hardening.py
Exit 0 = every contract gate green.

A. voice_check.py reads scanned files as UTF-8, so its verdict and its
   regex-layer hit list match the gate's on non-ASCII text (no drift).
B. deliveries.log pruning is append-first and atomic: two concurrent
   writers leave a TSV-clean log, unique hashes, the cap held, and no
   torn temp file.
C. a corrupt edit-phrases.json resets with one plain line, exits 0, and
   leaves valid JSON behind (no traceback; the 0/2 exit contract holds).
D. the learned-state root resolves through the shared chain:
   CLAUDE_PLUGIN_DATA/learned for Claude hosts, a populated legacy
   plugin-dir learned/ kept with one stderr note, VOICE_LEARNED_DIR first.
"""
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stderr

ROOT = pathlib.Path(__file__).resolve().parents[2]
HUM = ROOT / "humanizer"
PY = sys.executable

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    if not ok:
        fails.append(name)

def hermetic(td):
    return {**os.environ, "HERMES_HOME": str(td / "home"),
            "VOICE_LEARNED_DIR": str(td / "learned"),
            "VOICE_GATE_LOG": str(td / "gate.log"),
            "VOICE_GATE_VECTOR": "off"}

# ---- A. P1-1: the standalone scanner reads UTF-8 like the gate -------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    doc = tdp / "drift-probe.md"
    doc.write_text('The draft "carries weight" \u2014 and the report\u2019s claims stay plain.',
                   encoding="utf-8")
    env = hermetic(tdp)
    # Both calls hand text over through the locale codec on purpose: the
    # gate reads stdin locale-side, so parent and child stay in one codec
    # and both scanners see the same true text on any host. voice_check
    # then reads the UTF-8 file itself (the F1 pin under test).
    g = subprocess.run([PY, "-I", str(HUM / "hooks" / "gate.py"), "--surface", "public"],
                       input=doc.read_text(encoding="utf-8"), capture_output=True,
                       text=True, errors="replace", env=env)
    v = subprocess.run([PY, "-I", str(HUM / "hooks" / "voice_check.py"), "--json", str(doc)],
                       capture_output=True, text=True, errors="replace", env=env)
    v_labels = set()
    for line in v.stdout.splitlines():
        if line.startswith("{"):
            try:
                v_labels.add(json.loads(line)["hit"].split(" (near")[0])
            except ValueError:
                pass
    check("A1 gate fails the non-ASCII probe (exit 4)", g.returncode == 4, f"exit={g.returncode}")
    check("A2 voice_check flags the same text (exit 1)", v.returncode == 1, f"exit={v.returncode}")
    check("A3 both scanners name the em dash", "em dash" in g.stdout and "em dash" in v.stdout,
          f"gate={'em dash' in g.stdout} vc={'em dash' in v.stdout}")
    check("A4 both scanners name the curly quotes",
          "humanizer 19" in g.stdout and "humanizer 19" in v.stdout,
          f"gate={'humanizer 19' in g.stdout} vc={'humanizer 19' in v.stdout}")
    check("A5 voice_check hit list carries no mojibake",
          v.stdout.count("\u00e2") == 0 and v.stdout.count("\ufffd") == 0, repr(v.stdout[:120]))

# ---- B. P1-2: two concurrent ledger writers --------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    env = {**os.environ, "VOICE_LEARNED_DIR": str(learned),
           "VOICE_RULES_STATE": str(tdp / "state.json"), "HERMES_HOME": str(tdp / "home")}
    learn_dir = str(HUM / "learn")
    pruner = (
        "import sys\n"
        f"sys.path.insert(0, r'{learn_dir}')\n"
        "import edit_learning as E\n"
        "E.LEDGER_CAP = 100\n"
        "for i in range(300):\n"
        "    E.record_delivery(sys.argv[1], 'Prune text number %d for the team today.' % i, 'prune')\n"
    )
    appender = (
        "import sys, time\n"
        f"sys.path.insert(0, r'{learn_dir}')\n"
        "import edit_learning as E\n"
        "for i in range(200):\n"
        "    E.append_delivery(sys.argv[1], '2026-12-17',"
        " E.delivery_hash('Append text number %d for the crew now.' % i), 'append')\n"
        "    time.sleep(0.005)\n"
    )
    procs = [subprocess.Popen([PY, "-I", "-c", script, str(learned)], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for script in (pruner, appender)]
    outs = [p.communicate() for p in procs]
    check("B1 both writers exit clean", all(p.returncode == 0 for p in procs),
          f"rc={[p.returncode for p in procs]} err={[o[1][-120:] for o in outs]}")
    # Appends that land after the last prune legitimately exceed the cap
    # (the fix guarantees convergence on the NEXT record, not mid-race).
    # One final parent record drives that prune; the cap then holds.
    sys.path.insert(0, str(HUM / "learn"))
    import edit_learning as E
    E.LEDGER_CAP = 100
    probe = "Final probe text for the newest-delivery match."
    E.record_delivery(learned, probe, "final")
    log = learned / "deliveries.log"
    rows = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    cols_ok = all(r.count("\t") == 2 for r in rows)
    hashes = [r.split("\t")[1] for r in rows if r.count("\t") == 2]
    check("B2 every line parses as a 3-column TSV row", bool(rows) and cols_ok,
          f"rows={len(rows)}")
    check("B3 every hash appears exactly once", len(hashes) == len(set(hashes)),
          f"{len(hashes)} rows, {len(set(hashes))} unique")
    check("B4 the cap holds after the converging prune", 0 < len(rows) <= 100,
          f"rows={len(rows)}")
    newest = E.learn_run(probe, probe, str(learned))["message"]
    check("B6 the newest delivery still matches", "no matching delivery" not in newest,
          repr(newest[:90]))
    check("B5 no torn temp file survives", not (learned / "deliveries.log.tmp").exists(),
          str(sorted(p.name for p in learned.glob('*.tmp'))))

# ---- C. P1-3: corrupt edit-phrases.json resets honestly ---------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    cenv = {**os.environ, "VOICE_LEARNED_DIR": str(learned),
            "HERMES_HOME": str(tdp / "home")}
    sys.path.insert(0, str(HUM / "learn"))
    import edit_learning as E
    before = "Please send it in order to close the loop today."
    E.record_delivery(learned, before, "t")
    (learned / "edit-phrases.json").write_text("{not json", encoding="utf-8")
    edited = tdp / "edited.txt"
    edited.write_text("Please send it to close the loop today.", encoding="utf-8")
    h = E.delivery_hash(before)[:12]
    r = subprocess.run([PY, "-I", str(HUM / "learn" / "edit_learning.py"),
                        "--learn", h, str(edited)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=cenv)
    phrases = learned / "edit-phrases.json"
    ok_json = False
    try:
        ok_json = isinstance(json.loads(phrases.read_text(encoding="utf-8")), dict)
    except ValueError:
        pass
    check("C1 the --learn path exits 0 on a corrupt phrase ledger", r.returncode == 0,
          f"exit={r.returncode} err={r.stderr[-160:]!r}")
    check("C2 one plain reset line prints", "starting a fresh phrase ledger" in r.stdout,
          repr(r.stdout[:140]))
    check("C3 no traceback reaches stderr", "Traceback" not in r.stderr, repr(r.stderr[-120:]))
    check("C4 the phrase ledger is valid JSON afterward", ok_json,
          repr(phrases.read_text(encoding="utf-8")[:80]))

# ---- D. P1-4: the learned-state root chain ----------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    spec = importlib.util.spec_from_file_location("vt_chain", HUM / "hooks" / "voice_tells.py")
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)

    legacy_rich = tdp / "plugin-rich" / "learned"
    legacy_rich.mkdir(parents=True)
    (legacy_rich / "README.md").write_text("x", encoding="utf-8")
    (legacy_rich / "phrases.log").write_text("", encoding="utf-8")
    (legacy_rich / "profile.json").write_text("{}", encoding="utf-8")
    data_dir = str(tdp / "data")
    envs = {"CLAUDE_PLUGIN_DATA": data_dir}
    # No stderr kwarg here: the note must take the module's own sys.stderr
    # branch (the import-time call path passes stderr=None), so a missing
    # import in the scanner module fails this check instead of hiding.
    err = io.StringIO()
    with redirect_stderr(err):
        got = vt._resolve_learned_dir(tdp / "plugin-rich", envs)
    check("D1 populated legacy state wins over empty plugin data",
          str(got) == str(legacy_rich), f"got={got}")
    check("D2 the migration note prints once on stderr",
          "learned state stays in the legacy plugin learned/ dir" in err.getvalue(),
          repr(err.getvalue()[:120]))

    legacy_clean = tdp / "plugin-clean" / "learned"
    legacy_clean.mkdir(parents=True)
    (legacy_clean / "README.md").write_text("x", encoding="utf-8")
    (legacy_clean / "phrases.log").write_text("", encoding="utf-8")
    err2 = io.StringIO()
    got2 = vt._resolve_learned_dir(tdp / "plugin-clean", envs, stderr=err2)
    check("D3 a clean plugin dir defers to CLAUDE_PLUGIN_DATA/learned",
          str(got2) == str(pathlib.Path(data_dir) / "learned"), f"got={got2}")
    check("D4 no note prints when nothing is legacy", err2.getvalue() == "", repr(err2.getvalue()))

    got3 = vt._resolve_learned_dir(tdp / "plugin-clean",
                                   {"VOICE_LEARNED_DIR": str(tdp / "override"),
                                    "CLAUDE_PLUGIN_DATA": data_dir}, stderr=err2)
    check("D5 VOICE_LEARNED_DIR keeps first precedence",
          str(got3) == str(tdp / "override"), f"got={got3}")

    got4 = vt._resolve_learned_dir(tdp / "plugin-clean", {}, stderr=err2)
    check("D6 no envs at all keeps the plugin default",
          str(got4) == str(tdp / "plugin-clean" / "learned"), f"got={got4}")

    # child-level: only CLAUDE_PLUGIN_DATA set -> the ledger lands there.
    # When the machine's plugin learned/ holds legacy state, the chain keeps
    # that root by law (D1), so the child would write there on purpose; this
    # case then records a SKIP instead of writing into the repo payload.
    data_root = tdp / "data-live"
    cenv = {k: v for k, v in os.environ.items() if k != "VOICE_LEARNED_DIR"}
    cenv.update({"CLAUDE_PLUGIN_DATA": str(data_root),
                 "HERMES_HOME": str(tdp / "home"), "VOICE_GATE_VECTOR": "off"})
    resolved = vt._resolve_learned_dir(HUM, cenv)
    plain = tdp / "plain.txt"
    plain.write_text("Record me under the persistent data root today, please.", encoding="utf-8")
    if pathlib.Path(resolved) == data_root / "learned":
        r1 = subprocess.run([PY, "-I", str(HUM / "learn" / "edit_learning.py"),
                             "--record", "claude", str(plain)],
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env=cenv)
        lands = data_root / "learned" / "delivered"
        check("D7 the ledger lands under CLAUDE_PLUGIN_DATA/learned",
              r1.returncode == 0 and lands.is_dir() and any(lands.iterdir()),
              f"exit={r1.returncode} err={r1.stderr[-140:]!r}")
        stray = ROOT / "humanizer" / "learned" / "delivered"
        check("D8 nothing strays into the repo payload learned/", not stray.exists(), str(stray))
    else:
        print("SKIP D7 the ledger lands under CLAUDE_PLUGIN_DATA/learned "
              f"(the chain keeps the legacy root {resolved})")
        print("SKIP D8 nothing strays into the repo payload learned/ (D7 skipped)")
        check("D7 the ledger lands under CLAUDE_PLUGIN_DATA/learned", True, "skipped: legacy state kept")
        check("D8 nothing strays into the repo payload learned/", True, "skipped: legacy state kept")

    # child-level: VOICE_LEARNED_DIR still wins over CLAUDE_PLUGIN_DATA
    ovr = tdp / "ovr"
    cenv2 = {**cenv, "VOICE_LEARNED_DIR": str(ovr)}
    r2 = subprocess.run([PY, "-I", str(HUM / "learn" / "edit_learning.py"),
                         "--record", "claude", str(plain)],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", env=cenv2)
    check("D9 the VOICE_LEARNED_DIR override stays byte-identical",
          r2.returncode == 0 and (ovr / "delivered").is_dir(),
          f"exit={r2.returncode} err={r2.stderr[-140:]!r}")

# ---- E-L. durability hardening (issue #248, 1.20.0) ------------------------
# E-H1: a broken daneel rules file is a VISIBLE error - one stderr line and
# the gate stamp's "voice_rules": "error" note; a valid load clears it.
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    broken = tdp / "broken.yaml"
    broken.write_text("rules: [broken", encoding="utf-8")
    env = hermetic(tdp)
    g = subprocess.run([PY, "-I", str(HUM / "hooks" / "gate.py"), "--surface", "public"],
                       input="One quiet sentence with no tells at all.", capture_output=True,
                       text=True, errors="replace", env={**env, "DANEEL_RULES_YAML": str(broken)})
    stamp = json.loads(g.stdout).get("instrument", {})
    check("E1-H1 broken rules file: one stderr line, no traceback",
          len([ln for ln in g.stderr.splitlines()
               if ln.startswith("voice-rules layer:")]) == 1 and "Traceback" not in g.stderr,
          repr(g.stderr[:160]))
    check("E2-H1 the gate stamp carries the voice_rules error note",
          stamp.get("voice_rules") == "error", repr(stamp))
    good = tdp / "good.yaml"
    good.write_text("rules:\n  r1:\n    pattern: 'zenithword'\n", encoding="utf-8")
    # PyYAML lives in user site-packages, which -I hides: under -I the layer
    # honestly reports the environment error. The clear-on-valid-load path
    # needs a child that can import yaml, so this one runs plain.
    g2 = subprocess.run([PY, str(HUM / "hooks" / "gate.py"), "--surface", "public"],
                        input="One quiet sentence with no tells at all.", capture_output=True,
                        text=True, errors="replace", env={**env, "DANEEL_RULES_YAML": str(good)})
    stamp2 = json.loads(g2.stdout).get("instrument", {})
    check("E3-H1 a valid rules load clears the note (key absent)",
          "voice_rules" not in stamp2 and g2.stderr == "", repr(g2.stderr[:120]))

# F-H2: compiles cache; the rule count caps with one skip line; per-rule
# wall-clock stays bounded on the fixture.
_tells_spec = importlib.util.spec_from_file_location("vt_hard", HUM / "hooks" / "voice_tells.py")
vt = importlib.util.module_from_spec(_tells_spec)
try:
    _tells_spec.loader.exec_module(vt)
    _VT_OK = True
except Exception:
    _VT_OK = False
if _VT_OK:
    first = vt._compile_voice_rule("zenithword", re.IGNORECASE)
    second = vt._compile_voice_rule("zenithword", re.IGNORECASE)
    info = vt._compile_voice_rule.cache_info()
    check("F1-H2 the compile is cached per (pattern, flags)",
          first is second and info.hits >= 1, repr(info))
    bad = vt._compile_voice_rule("([unclosed", 0)
    check("F2-H2 a non-compiling rule reads None (fail-open, unchanged)",
          bad is None)
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        n_rules = vt.VOICE_RULES_CAP + 30
        big = tdp / "big.yaml"
        big.write_text("rules: {}\n", encoding="utf-8")
        # verify.py runs this suite under -I, where the user-site PyYAML is
        # hidden: inject a minimal yaml stub so the cap logic itself is what
        # the check exercises (the parse path is covered by the E-section
        # children). The stub is removed after the call.
        import types
        stub = types.ModuleType("yaml")
        stub.safe_load = lambda _fh: {"rules": {
            f"r{i}": {"pattern": f"word{i}", "message": f"m{i}"} for i in range(n_rules)}}
        saved_yaml = sys.modules.get("yaml")
        sys.modules["yaml"] = stub
        err_buf = io.StringIO()
        try:
            with redirect_stderr(err_buf):
                saved_rules_yaml = vt._RULES_YAML
                vt._RULES_YAML = str(big)
                try:
                    items = vt._load_voice_rules()
                finally:
                    vt._RULES_YAML = saved_rules_yaml
                    vt.VOICE_RULES_LAST_ERROR = None
        finally:
            if saved_yaml is None:
                sys.modules.pop("yaml", None)
            else:
                sys.modules["yaml"] = saved_yaml
        lines = [ln for ln in err_buf.getvalue().splitlines() if "cap" in ln]
        check("F3-H2 the rule count caps at VOICE_RULES_CAP with one skip line",
              len(items) == vt.VOICE_RULES_CAP and len(lines) == 1,
              f"items={len(items)} lines={lines[:1]}")
    fixture = ("The team reviewed the rollout plan and the numbers held. "
               "We shipped the first slice on Thursday and the error rate fell. ") * 30
    fixture = fixture[:5200]
    worst = 0.0
    for pat, _label in vt.PATTERNS[:40]:
        rx = vt._compile_voice_rule(pat, vt._FLAGS)
        if rx is None:
            continue
        t0 = time.perf_counter()
        rx.search(fixture)
        worst = max(worst, (time.perf_counter() - t0) * 1000.0)
    check("F4-H2 per-rule scan wall-clock stays bounded on the 5 KB fixture",
          worst < 500.0, f"worst={worst:.1f} ms")
else:
    check("F1-H2 voice_tells importable", False)

# G-H3: every state-file loader pins exactly its shipped format.
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env = hermetic(tdp)
    st = tdp / "state-f2.json"
    st.write_text(json.dumps({"format": 2, "sources": {}}), encoding="utf-8")
    g = subprocess.run([PY, "-I", str(HUM / "hooks" / "gate.py"), "--surface", "public"],
                       input="One quiet sentence with no tells at all.",
                       capture_output=True, text=True, errors="replace",
                       env={**env, "VOICE_RULES_STATE": str(st)})
    digests = json.loads(g.stdout).get("instrument", {}).get("learned_digests", {})
    log_text = (tdp / "gate.log")
    log_body = log_text.read_text(encoding="utf-8") if log_text.exists() else ""
    check("G1-H3 a voice-rules state of the wrong format is skipped with a log line",
          "state_skip" in log_body and "loader pins format 1" in log_body,
          repr(log_body[-160:]))
    st1 = tdp / "state-legacy.json"
    st1.write_text(json.dumps({"sources": {}}), encoding="utf-8")
    g2 = subprocess.run([PY, "-I", str(HUM / "hooks" / "gate.py"), "--surface", "public"],
                        input="One quiet sentence with no tells at all.",
                        capture_output=True, text=True, errors="replace",
                        env={**env, "VOICE_RULES_STATE": str(st1)})
    digests2 = json.loads(g2.stdout).get("instrument", {}).get("learned_digests", {})
    check("G2-H3 a format-less legacy state file still loads",
          "voice-rules.json" in digests2, repr(digests2))
    learned = tdp / "learned"
    learned.mkdir(parents=True, exist_ok=True)
    (learned / "voice-tells-vectors.json").write_text(
        json.dumps({"format": 3, "backends": {}}), encoding="utf-8")
    # the module binds its cache paths at import: a hermetic env first
    saved_home, saved_learned_env = os.environ.get("HERMES_HOME"), os.environ.get("VOICE_LEARNED_DIR")
    os.environ["HERMES_HOME"] = str(tdp / "home")
    os.environ["VOICE_LEARNED_DIR"] = str(learned)
    try:
        vt2_spec = importlib.util.spec_from_file_location("vt_hard2", HUM / "hooks" / "voice_tells.py")
        vt2 = importlib.util.module_from_spec(vt2_spec)
        vt2_spec.loader.exec_module(vt2)
        cache = vt2._load_vectors()
        check("G3-H3 the vectors loader pins format 2 and skips a future format",
              cache == {"format": 2, "backends": {}})
    finally:
        for k, v in (("HERMES_HOME", saved_home), ("VOICE_LEARNED_DIR", saved_learned_env)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    har_spec = importlib.util.spec_from_file_location("har_hard", HUM / "hooks" / "harvest.py")
    har = importlib.util.module_from_spec(har_spec)
    try:
        har_spec.loader.exec_module(har)
        (learned / "state").mkdir(parents=True, exist_ok=True)
        saved_learned = os.environ.get("VOICE_LEARNED_DIR")
        os.environ["VOICE_LEARNED_DIR"] = str(learned)
        try:
            (learned / "state" / "band-approvals.json").write_text(
                json.dumps({"format": 2, "pending": []}), encoding="utf-8")
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                _p, rows = har.read_pending()
            check("G4-H3 the pending loader pins format 1 (a future format skips with a line)",
                  rows == [] and "format 1" in err_buf.getvalue(), repr(err_buf.getvalue()[:120]))
            (learned / "state" / "setup.json").write_text(
                json.dumps({"format_version": "2.0", "harvest": {"enabled": True}}), encoding="utf-8")
            err_buf2 = io.StringIO()
            with redirect_stderr(err_buf2):
                cfg = har.read_settings()
            check("G5-H3 the setup.json loader pins format_version 1.0",
                  cfg == {} and "format_version 1.0" in err_buf2.getvalue(),
                  repr(err_buf2.getvalue()[:120]))
        finally:
            if saved_learned is None:
                os.environ.pop("VOICE_LEARNED_DIR", None)
            else:
                os.environ["VOICE_LEARNED_DIR"] = saved_learned
    except Exception as e:
        check("G4-H3 harvest module importable", False, repr(e))

# H-H4: the payload-tree encoding grep gate - every text read/write in the
# shipped payload pins an encoding; binary modes are exempt.
def _unpinned_calls(tree):
    """Balanced-paren scan: every open( call without encoding= and without a
    binary mode, plus every zero-argument read_text()."""
    bad = []
    for path in sorted(tree):
        src = path.read_text(encoding="utf-8")
        for m in re.finditer(r"\bread_text\(\s*\)", src):
            bad.append(f"{path.name}:{src[:m.start()].count(chr(10)) + 1}: bare read_text()")
        for m in re.finditer(r"(?<![.\w])open\(", src):
            depth, i = 1, m.end()
            while i < len(src) and depth:
                if src[i] == "(":
                    depth += 1
                elif src[i] == ")":
                    depth -= 1
                i += 1
            call = src[m.start():i]
            if "encoding=" in call:
                continue
            mode_m = re.search(r"['\"]([rwa+b]*)['\"]", call)
            if mode_m and "b" in mode_m.group(1):
                continue  # binary mode: no text encoding applies
            bad.append(f"{path.name}:{src[:m.start()].count(chr(10)) + 1}: "
                       f"open without encoding: {call[:80]!r}")
    return bad


payload = sorted(HUM.glob("hooks/*.py")) + sorted((HUM / "learn").rglob("*.py"))
unpinned = _unpinned_calls(payload)
check("H1-H4 the payload tree carries zero unpinned text reads/writes",
      not unpinned, "; ".join(unpinned[:4]))

# I-H5: phrases.log rotation mirrors the ledger cap.
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    learned.mkdir(parents=True)
    log = learned / "phrases.log"
    log.write_text("".join(f"2026-12-1{i % 10}\trequest number {i}\n" for i in range(230)),
                   encoding="utf-8")
    out = learned / "rules.json"
    r = subprocess.run([PY, "-I", str(HUM / "learn" / "distill_phrases.py"),
                        "--log", str(log), "--out", str(out)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env={**os.environ, "VOICE_LEARNED_DIR": str(learned)})
    kept = log.read_text(encoding="utf-8").splitlines()
    check("I1-H5 the log rotates to the newest 200 lines (the ledger cap)",
          r.returncode == 0 and len(kept) == 200 and kept[0].endswith("request number 30"),
          f"exit={r.returncode} lines={len(kept)} first={kept[:1]}")
    check("I2-H5 the rotation prints one plain line",
          sum(1 for ln in r.stdout.splitlines() if "rotated" in ln) == 1,
          repr(r.stdout[:160]))
    log.write_text("2026-12-18\tone request\n", encoding="utf-8")
    r2 = subprocess.run([PY, "-I", str(HUM / "learn" / "distill_phrases.py"),
                         "--log", str(log), "--out", str(out)],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", env={**os.environ, "VOICE_LEARNED_DIR": str(learned)})
    check("I3-H5 a log under the cap never rotates",
          r2.returncode == 0 and len(log.read_text(encoding="utf-8").splitlines()) == 1
          and "rotated" not in r2.stdout)

# J-H6: the optional gate deadline, default off, honest note when on.
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env = hermetic(tdp)
    text = ("The group met and shared the plan of the season with the whole team today. ") * 8
    g_off = subprocess.run([PY, "-I", str(HUM / "hooks" / "gate.py"), "--surface", "public"],
                           input=text, capture_output=True, text=True, errors="replace", env=env)
    row_off = json.loads(g_off.stdout)
    check("J1-H6 deadline unset: no deadline key (byte-identical default)",
          "deadline" not in row_off)
    g_on = subprocess.run([PY, "-I", str(HUM / "hooks" / "gate.py"), "--surface", "public"],
                          input=text, capture_output=True, text=True, errors="replace",
                          env={**env, "VOICE_GATE_DEADLINE_MS": "0.01"})
    row_on = json.loads(g_on.stdout)
    note = row_on.get("deadline", {})
    check("J2-H6 deadline breached: the row carries the honest {ms, at} note",
          note.get("ms") == 0.01 and note.get("at") in ("measures", "linguist", "signals", "style"),
          repr(note))
    check("J3-H6 the deadline never changes pass/fail",
          row_off.get("status") == row_on.get("status") and g_on.returncode == g_off.returncode)

# K-H7: the stamp falls back to the baked-in version when no manifest exists.
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    (tdp / "hooks").mkdir()
    shutil.copy(HUM / "hooks" / "gate.py", tdp / "hooks" / "gate.py")
    spec_g = importlib.util.spec_from_file_location("gate_h7", tdp / "hooks" / "gate.py")
    gate_mod = importlib.util.module_from_spec(spec_g)
    spec_g.loader.exec_module(gate_mod)
    v = gate_mod._plugin_version()
    check("K1-H7 no manifest: the stamp reads the baked-in version, never 'unknown'",
          v == "1.24.0", repr(v))

# L-H8/H9: the model cache lives under the learned chain; a deadline refuses
# the in-scan download with the warm-up fix named.
if _VT_OK:
    check("L1-H8 ONNX_DIR resolves under the learned-state chain",
          vt.ONNX_DIR == vt.LEARNED_DIR / "models" / vt.ONNX_MODEL, str(vt.ONNX_DIR))
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        legacy = tdp / "home" / "state" / "models" / vt.ONNX_MODEL
        legacy.mkdir(parents=True)
        (legacy / "model_quantized.onnx").write_bytes(b"x")
        (legacy / "tokenizer.json").write_text("{}", encoding="utf-8")
        # hermetic env BEFORE the module import: the paths bind at import
        saved_home, saved_learned_env = os.environ.get("HERMES_HOME"), os.environ.get("VOICE_LEARNED_DIR")
        os.environ["HERMES_HOME"] = str(tdp / "home")
        os.environ["VOICE_LEARNED_DIR"] = str(tdp / "learned-fresh")
        try:
            vt3_spec = importlib.util.spec_from_file_location("vt_hard3", HUM / "hooks" / "voice_tells.py")
            vt3 = importlib.util.module_from_spec(vt3_spec)
            vt3_spec.loader.exec_module(vt3)
            m, t = vt3._ensure_model_files()
            check("L2-H8 a pre-1.20.0 HERMES_HOME cache keeps working read-only",
                  pathlib.Path(m).parent == legacy and pathlib.Path(t).parent == legacy, str(m))
            vt4_spec = importlib.util.spec_from_file_location("vt_hard4", HUM / "hooks" / "voice_tells.py")
            vt4 = importlib.util.module_from_spec(vt4_spec)
            vt4_spec.loader.exec_module(vt4)
            # fresh caches only: no legacy pair, no learned pair (L2 filled
            # the legacy dir in THIS sandbox; the refusal case needs none)
            vt4.ONNX_DIR = vt4.LEARNED_DIR / "models" / vt4.ONNX_MODEL
            vt4._LEGACY_ONNX_DIR = vt4.HOME / "state" / "models" / vt4.ONNX_MODEL / "empty-probe"
            os.environ["VOICE_GATE_DEADLINE_MS"] = "3000"
            try:
                try:
                    vt4._ensure_model_files()
                    refused = False
                except RuntimeError as e:
                    refused = "warm up" in str(e)
            finally:
                os.environ.pop("VOICE_GATE_DEADLINE_MS", None)
            check("L3-H9 the deadline refuses the in-scan download and names the warm-up fix",
                  refused is True)
        finally:
            for k, v in (("HERMES_HOME", saved_home), ("VOICE_LEARNED_DIR", saved_learned_env)):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

if fails:
    print("FAILED-CHECKS: " + "; ".join(fails))
sys.exit(1 if fails else 0)
