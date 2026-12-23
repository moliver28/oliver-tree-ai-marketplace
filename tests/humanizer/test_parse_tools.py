#!/usr/bin/env python3
"""Contract tests for the opt-in parse tools (W3, issues #271 #272, 1.24.0).

Run: python3 tests/humanizer/test_parse_tools.py
Exit 0 = every contract gate green (SKIP lines, never failures, cover the
paths that need the opt-in parse extra on this machine).

Pins:
1. Absent extra: learn/voice_deepsyntax.py and learn/voice_cohesion.py each
   print ONE install hint and exit 0 (graceful skip, no table write).
2. Lazy import shape: the spaCy import sits inside load_nlp; module scope
   stays stdlib plus the local battery.
3. The parse table contract: the tools write through
   voice_battery.write_parse_rows, so the token key can never drift between
   writer and reader.
4. Present-extra paths (SKIP when spaCy or its model is not installed): a
   parsed draft stores its rows and the battery reads them back.
"""
import importlib.util
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
PLUGIN_DIR = REPO_ROOT / "humanizer"
TOOLS = ("voice_deepsyntax.py", "voice_cohesion.py")

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


HAS_MODEL = False
try:
    import spacy  # noqa: F401
    spacy.load("en_core_web_sm")
    HAS_MODEL = True
except Exception:
    HAS_MODEL = False

# 1. absent-extra path (deterministic: block spaCy via sys.modules) ------------
for tool in TOOLS:
    with tempfile.TemporaryDirectory() as td:
        code = (
            "import sys, pathlib; sys.modules['spacy'] = None; "
            "sys.argv = ['t', '-']; "
            "import importlib.util as iu; "
            "spec = iu.spec_from_file_location('t', %r); "
            "m = iu.module_from_spec(spec); spec.loader.exec_module(m); "
            "sys.exit(m.main())" % str(PLUGIN_DIR / "learn" / tool))
        r = subprocess.run([sys.executable, "-I", "-c", code], input="The plan ships.",
                           capture_output=True, text=True,
                           env={"VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                                "PATH": "/usr/bin:/bin"})
        ck(r.returncode == 0 and "pip install spacy" in r.stderr
           and len([ln for ln in r.stderr.splitlines() if ln.strip()]) == 1,
           f"{tool}: absent extra -> one install hint, exit 0", r.stderr.strip()[:120])
        ck(not (pathlib.Path(td) / "learned" / "parse-derived.json").exists(),
           f"{tool}: absent extra writes no parse table")

# 2. lazy import shape ---------------------------------------------------------
for tool in TOOLS:
    src = (PLUGIN_DIR / "learn" / tool).read_text(encoding="utf-8")
    ck(src.index("def load_nlp") < src.index("import spacy")
       and "\nimport spacy" not in src.split("def load_nlp")[0],
       f"{tool}: the spaCy import sits lazily inside load_nlp (module scope stays clean)")

# 3. one writer for the token key ----------------------------------------------
for tool in TOOLS:
    src = (PLUGIN_DIR / "learn" / tool).read_text(encoding="utf-8")
    ck("vb.write_parse_rows(" in src and "token_key" not in src,
       f"{tool}: rows are stored through voice_battery.write_parse_rows (one key law)")

# 4. present-extra paths -------------------------------------------------------
if HAS_MODEL:
    for tool in TOOLS:
        with tempfile.TemporaryDirectory() as td:
            draft = pathlib.Path(td) / "draft.md"
            draft.write_text("The team reads the plan. It ships the change because the "
                             "review closed. The reader checks the result.", encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / tool),
                                str(draft)],
                               capture_output=True, text=True,
                               env={"VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                                    "PATH": "/usr/bin:/bin"})
            tbl = pathlib.Path(td) / "learned" / "parse-derived.json"
            ck(r.returncode == 0 and tbl.is_file() and '"L4-17"' in r.stdout + r.stderr
               if tool == "voice_deepsyntax.py" else
               r.returncode == 0 and tbl.is_file() and '"L5-11"' in r.stdout,
               f"{tool}: a parsed draft stores its rows in the parse table",
               (r.stdout + r.stderr).strip()[:160])
else:
    print("SKIP parse present-extra paths: spaCy or the en_core_web_sm model is not "
          "installed on this machine (the opt-in extra is the point; the absent-extra "
          "pins above still ran)")

print(f"\nparse tools extra: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
