#!/usr/bin/env python3
"""Preservation compare contract tests (issue #165).

Run: python3 tests/humanizer/test_preserve.py
(also loads clean under: python -m unittest tests.humanizer.test_preserve)
Exit 0 = every contract gate green.

Sections:

A. recording + full preservation
   1. A document with links, a bold span, a code span, two headings,
      bare numbers, quantities, and both citation shapes, compared
      against itself: exit 0, the preserved verdict line, the preserved
      counts line (all seven categories), and progress as not-assessable.
   2. The recorded counts match the document's real items (2 links,
      1 bold span, 1 code span, 2 headings, 2 numbers, 2 quantities,
      2 citations).
B. lost and changed protected material (exit 5, one plain line each)
   1. A dropped link fails with a lost-link line that names text and
      target.
   2. A changed number fails with a changed-number line.
   3. A changed link target (same text) fails with a changed-link line,
      not a lost-link line.
   4. Unwrapping a bold span (text kept) loses the bold span only.
   5. Unwrapping a code span loses the code span.
   6. A dropped heading fails with the level named.
   7. A changed quantity (3 GB -> 5 GB) fails with a changed-quantity
      line.
   8. A dropped bracket citation fails with a lost-citation line.
C. lack-of-progress detection (the two fail JSONs)
   1. Identical findings sets print the one plain line (the revisions
      did not move the findings) and the exit stays clean on a clean
      pair (progress never changes the exit code).
   2. Different findings sets print the moved line with both counts.
   3. A fail JSON with no findings array falls back to its instruction
      fix lines (the revise.py fallback).
   4. A real gate fail JSON drives the same identical-set line end to
      end.
   5. One flag without the other is a usage error (exit 2).
D. usage errors (exit 2, one stderr line)
   1. A missing file. 2. A non-JSON fail JSON. 3. A non-fail JSON.
   4. A findings row without a hit field.
E. determinism: two runs on the same inputs print byte-identical
   reports; the module source carries no gate key (zero gate-path
   involvement).
F. the flow docs carry the law: commands/voice.md, SKILL.md, and
   hooks/HOOKS.md name the tool, the status line, and the non-waivable
   hard stop.
G. stdlib-only import pin.
"""
import ast
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/
PRESERVE = PLUGIN_DIR / "hooks" / "preserve.py"
GATE = PLUGIN_DIR / "hooks" / "gate.py"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
HOOKS_MD = PLUGIN_DIR / "hooks" / "HOOKS.md"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def run_preserve(args):
    """One tool run; a missing tool reads as a failing run (returncode
    127) so a red-before suite fails cleanly instead of crashing."""
    try:
        return subprocess.run([sys.executable, "-I", str(PRESERVE)] + args,
                              capture_output=True, text=True,
                              errors="replace")
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "tool missing")


FULL = (
    "# The migration plan\n"
    "\n"
    "The pipeline reads [the config guide](https://example.com/config) "
    "and the [runbook](https://example.com/runbook).\n"
    "\n"
    "## Steps\n"
    "\n"
    "The scan takes **5 ms** on a clean tree and the loader costs "
    "`zero tokens`.\n"
    "\n"
    "Row 42 carries 1,000 entries and the cache holds 3 GB. See [1] and "
    "(Smith 2020).\n"
)

COUNTS = ("preserved: 2 links, 1 bold span, 1 code span, 2 headings, "
          "2 numbers, 2 quantities, 2 citations")

FAILS = {
    "f1": {"status": "fail", "surface": "public", "hit_count": 2,
           "instruction": "REPAIR, DO NOT REWRITE.\n- fix one\n- fix two",
           "findings": [{"hit": "em dash (U+2014)", "domain": "prose"},
                        {"hit": "negative parallelism", "domain": "prose"}]},
    "f2": {"status": "fail", "surface": "public", "hit_count": 1,
           "instruction": "REPAIR, DO NOT REWRITE.\n- fix one",
           "findings": [{"hit": "em dash (U+2014)", "domain": "prose"}]},
    "f4": {"status": "fail", "surface": "public", "hit_count": 2,
           "instruction": "REPAIR, DO NOT REWRITE.\n- S6 delete the "
                          "intensifier.\n- S1 split the sentence."},
    "badhit": {"status": "fail", "surface": "public", "hit_count": 1,
               "findings": [{"domain": "prose"}]},
}


def write_docs(td, name, text):
    p = pathlib.Path(td) / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def write_fail(td, name, obj):
    p = pathlib.Path(td) / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return str(p)


# A. recording + full preservation -------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    b = write_docs(td, "before.md", FULL)
    a = write_docs(td, "after.md", FULL)
    r = run_preserve([b, a])
    ck(r.returncode == 0,
       "preserve: a fully preserved document exits 0",
       f"exit={r.returncode} out={r.stdout[:120]!r}")
    ck("verdict: all protected material preserved (0 lost, 0 changed)"
       in r.stdout,
       "preserve: the clean run prints the preserved verdict line",
       repr(r.stdout[:200]))
    ck(COUNTS in r.stdout,
       "preserve: the preserved counts line names all seven categories",
       repr(r.stdout[:250]))
    ck("progress: not-assessable (no fail JSONs were given)" in r.stdout,
       "preserve: without the flags progress reads not-assessable",
       repr(r.stdout[-90:]))
with tempfile.TemporaryDirectory() as td:
    b = write_docs(td, "before.md", FULL)
    a = write_docs(td, "after.md",
                   FULL.replace("Row 42 carries 1,000 entries",
                                "Row 42 carries 1,000 entries and the "
                                "pool grows by 7 drafts"))
    r = run_preserve([b, a])
    ck(r.returncode == 0 and "verdict: all protected material preserved"
       in r.stdout,
       "preserve: added material draws no line and never fails the run",
       f"exit={r.returncode} out={r.stdout[:200]!r}")

# B. lost and changed protected material ---------------------------------------
cases = [
    ("a dropped link fails (exit 5, lost-link line names text and target)",
     FULL.replace(" and the [runbook](https://example.com/runbook)", ""),
     5, '- lost link: "runbook" -> "https://example.com/runbook"'),
    ("a changed number fails (exit 5, changed-number line)",
     FULL.replace("Row 42 carries", "Row 43 carries"),
     5, '- changed number: "42" is now "43"'),
    ("a changed link target fails (exit 5, changed-link line, "
     "not a lost-link line)",
     FULL.replace("https://example.com/runbook",
                  "https://example.com/runbook-v2"),
     5, '- changed link: "runbook" target '
        '"https://example.com/runbook" is now '
        '"https://example.com/runbook-v2"'),
    ("an unwrapped bold span loses the bold span (text kept)",
     FULL.replace("**5 ms**", "5 ms"),
     5, '- lost bold span: "5 ms"'),
    ("an unwrapped code span loses the code span",
     FULL.replace("`zero tokens`", "zero tokens"),
     5, '- lost code span: "zero tokens"'),
    ("a dropped heading fails with the level named",
     FULL.replace("## Steps\n", ""),
     5, '- lost heading: "## Steps"'),
    ("a changed quantity fails (exit 5, changed-quantity line)",
     FULL.replace("3 GB", "5 GB"),
     5, '- changed quantity: "3 GB" is now "5 GB"'),
    ("a dropped bracket citation fails (lost-citation line)",
     FULL.replace("See [1] and ", "See the"),
     5, '- lost citation: "[1]"'),
]
for name, after_text, want_exit, want_line in cases:
    with tempfile.TemporaryDirectory() as td:
        b = write_docs(td, "before.md", FULL)
        a = write_docs(td, "after.md", after_text)
        r = run_preserve([b, a])
        ck(r.returncode == want_exit, f"preserve: {name}",
           f"exit={r.returncode} out={r.stdout[:200]!r}")
        ck(want_line in r.stdout,
           f"preserve: {name} (the report line is exact)",
           repr(r.stdout[:260]))
with tempfile.TemporaryDirectory() as td:
    b = write_docs(td, "before.md", FULL)
    a = write_docs(td, "after.md",
                   FULL.replace("https://example.com/runbook",
                                "https://example.com/runbook-v2"))
    r = run_preserve([b, a])
    ck("- lost link:" not in r.stdout,
       "preserve: a changed target never reads as a lost link",
       repr([ln for ln in r.stdout.splitlines() if "link" in ln]))

# C. lack-of-progress detection --------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    b = write_docs(td, "before.md", FULL)
    a = write_docs(td, "after.md", FULL)
    f1 = write_fail(td, "f1.json", FAILS["f1"])
    f1b = write_fail(td, "f1b.json", FAILS["f1"])
    f2 = write_fail(td, "f2.json", FAILS["f2"])
    f4 = write_fail(td, "f4.json", FAILS["f4"])
    r = run_preserve([b, a, "--fail-before", f1, "--fail-after", f1b])
    ck(r.returncode == 0
       and "progress: none (the findings are identical; the revisions "
           "did not move the findings)" in r.stdout,
       "progress: identical findings print the one plain line and the "
       "exit stays clean (progress never changes the exit code)",
       f"exit={r.returncode} out={r.stdout[-160:]!r}")
    r = run_preserve([b, a, "--fail-before", f1, "--fail-after", f2])
    ck("progress: the findings moved (2 findings before, 1 findings "
       "after)" in r.stdout and r.returncode == 0,
       "progress: different findings print the moved line with both "
       "counts",
       repr(r.stdout[-120:]))
    r = run_preserve([b, a, "--fail-before", f4, "--fail-after", f4])
    ck("progress: none (the findings are identical; the revisions "
       "did not move the findings)" in r.stdout,
       "progress: a fail without a findings array falls back to its "
       "instruction fix lines",
       repr(r.stdout[-120:]))
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env = {**os.environ, "HERMES_HOME": str(tdp),
           "VOICE_GATE_VECTOR": "off",
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    sloppy = ("The tool serves as a foundation for innovation, and that "
              "is okay. It is not just about speed, it is about unlocking "
              "value at the end of the day.")
    rg = subprocess.run([sys.executable, "-I", str(GATE),
                         "--surface", "public"], input=sloppy,
                        capture_output=True, text=True,
                        errors="replace", env=env)
    gate_fail = write_docs(td, "gatefail.json", rg.stdout)
    b = write_docs(td, "before.md", FULL)
    a = write_docs(td, "after.md", FULL)
    r = run_preserve([b, a, "--fail-before", gate_fail,
                      "--fail-after", gate_fail])
    ck(rg.returncode == 4 and r.returncode == 0 and "progress: none"
       in r.stdout,
       "progress: a real gate fail JSON drives the identical-set line "
       "end to end",
       f"gate exit={rg.returncode} preserve exit={r.returncode} "
       f"out={r.stdout[-120:]!r}")
    r = run_preserve([b, a, "--fail-before", gate_fail])
    ck(r.returncode == 2 and r.stderr.strip() != "",
       "progress: one flag without the other is a usage error (exit 2)",
       f"exit={r.returncode}")

# D. usage errors -----------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    b = write_docs(td, "before.md", FULL)
    a = write_docs(td, "after.md", FULL)
    f1 = write_fail(td, "f1.json", FAILS["f1"])
    badhit = write_fail(td, "badhit.json", FAILS["badhit"])
    passing = write_fail(td, "pass.json", {"status": "pass"})
    nonjson = write_docs(td, "nonjson.json", "not json at all")
    r = run_preserve([b, str(pathlib.Path(td) / "missing.md")])
    ck(r.returncode == 2 and r.stderr.strip() != "",
       "usage: a missing file exits 2 with one stderr line",
       f"exit={r.returncode}")
    r = run_preserve([b, a, "--fail-before", nonjson,
                      "--fail-after", f1])
    ck(r.returncode == 2,
       "usage: a non-JSON fail JSON exits 2")
    r = run_preserve([b, a, "--fail-before", passing,
                      "--fail-after", f1])
    ck(r.returncode == 2,
       "usage: a non-fail JSON exits 2")
    r = run_preserve([b, a, "--fail-before", badhit,
                      "--fail-after", f1])
    ck(r.returncode == 2,
       "usage: a findings row without a hit field exits 2")

# E. determinism -------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    b = write_docs(td, "before.md", FULL)
    a = write_docs(td, "after.md",
                   FULL.replace("Row 42 carries", "Row 43 carries"))
    f1 = write_fail(td, "f1.json", FAILS["f1"])
    f2 = write_fail(td, "f2.json", FAILS["f2"])
    r1 = run_preserve([b, a, "--fail-before", f1, "--fail-after", f2])
    r2 = run_preserve([b, a, "--fail-before", f1, "--fail-after", f2])
    ck(r1.stdout == r2.stdout and r1.returncode == r2.returncode == 5,
       "determinism: two runs on the same inputs print byte-identical "
       "reports",
       repr(r1.stdout[:80]))
src = PRESERVE.read_text(encoding="utf-8")
ck("VOICE_GATE" not in src,
   "determinism: the tool never reads a gate key (zero gate-path "
   "involvement)")

# F. the flow docs carry the law ------------------------------------------------------
voice = VOICE_MD.read_text(encoding="utf-8") if VOICE_MD.is_file() else ""
skill = SKILL_MD.read_text(encoding="utf-8") if SKILL_MD.is_file() else ""
hooks = HOOKS_MD.read_text(encoding="utf-8") if HOOKS_MD.is_file() else ""
ck("hooks/preserve.py" in voice and "hard stop" in voice
   and "no assessment step can waive it" in voice
   and "voice: stopped (protected material changed)" in voice,
   "flow: commands/voice.md wires the check, the status line, and the "
   "non-waivable law")
ck("hooks/preserve.py" in skill and "hard stop that no assessment step "
   "can waive" in skill
   and "voice: stopped (protected material changed)" in skill,
   "flow: SKILL.md carries the surface contract, the status line, and "
   "the non-waivable law")
ck("preserve.py" in hooks and "not-assessable" in hooks
   and "voice: stopped (protected material changed)" in hooks
   and "hard stop" in hooks,
   "flow: HOOKS.md documents the tool contract, the exit codes, the "
   "progress line, and the hard stop")

# G. stdlib-only import pin ------------------------------------------------------------
ck(PRESERVE.is_file(), "preserve: hooks/preserve.py exists")
if PRESERVE.is_file():
    tree = ast.parse(PRESERVE.read_text(encoding="utf-8"))
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "collections", "difflib", "json", "re",
                       "sys", "pathlib"},
       "imports: the tool imports stdlib only (difflib + re, no network, "
       "no model path)",
       str(sorted(top_imports)))

print(f"\npreservation compare contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
