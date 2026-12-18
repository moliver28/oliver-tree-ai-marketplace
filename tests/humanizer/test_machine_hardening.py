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
import subprocess
import sys
import tempfile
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

if fails:
    print("FAILED-CHECKS: " + "; ".join(fails))
sys.exit(1 if fails else 0)
