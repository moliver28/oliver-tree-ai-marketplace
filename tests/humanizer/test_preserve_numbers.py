#!/usr/bin/env python3
"""Number-capture precision contract tests (wave 4).

Run: python3 tests/humanizer/test_preserve_numbers.py
(also loads clean under: python -m unittest tests.humanizer.test_preserve_numbers)
Exit 0 = every contract gate green.

Evidence base: the 2026-12-06 re-run (40 frozen drafts, ruleset 1.15.0)
hard-stopped 6 of 40 drafts on preserve exit 5, every rejection a
list-comma-only change with the digits byte-identical (22, -> 22 and the
mirror). The old number regex read the greedy [\\d,]* run inside the
capture, so a trailing list comma landed in the capture and a comma-only
prose edit read as a changed number.

The capture law under test: a number capture ENDS ON A DIGIT. A comma
adjacent to a number is prose punctuation (a list comma), editable
prose; the digits, thousands separators (1,234), and decimals (3.5)
stay protected verbatim.

Sections:

A. list commas are prose punctuation (cases 1, 2, 6, 7)
   1. A list-comma deletion (22, -> 22) exits 0 with no changed-number
      line.
   2. A list-comma addition (22 -> 22,) exits 0.
   3. A trailing period never joins the capture: deleting the period
      after 22 changes no number (the capture reads 22, not 22.).
   4. The preserved-count line counts a list of numbers (22, 38, 05)
      as 3 numbers.
B. protected shapes stay protected (cases 3, 4, 5)
   1. A digit change (22 -> 23) still exits 5 with one changed-number
      line.
   2. Thousands separators stay verbatim: 1,234 unchanged exits 0; the
      comma edit beside it is prose; 1,234 -> 1,734 exits 5.
   3. Decimals stay verbatim: 3.5 unchanged exits 0; 3.5 -> 3.6 exits
      5.
C. regression guard (case 9): the six re-run rejections replay as
   state pairs and all exit 0 now.
D. determinism (case 8): two runs on the same inputs print
   byte-identical reports with the same exit code.
E. verdict + progress semantics unchanged (case 10): exit 5 stays exit
   5 with fail JSONs attached (progress never changes the exit code);
   the identical-set, moved-counts, and instruction-fallback progress
   lines read exactly as before.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PRESERVE = REPO_ROOT / "humanizer" / "hooks" / "preserve.py"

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


def write_doc(td, name, text):
    p = pathlib.Path(td) / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def write_fail(td, name, obj):
    p = pathlib.Path(td) / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return str(p)


def pair_run(before_text, after_text, extra=None):
    """One before/after run in a fresh temp dir (paths, not fixtures)."""
    with tempfile.TemporaryDirectory() as td:
        b = write_doc(td, "before.txt", before_text)
        a = write_doc(td, "after.txt", after_text)
        return run_preserve([b, a] + (extra or []))


def no_number_lines(stdout):
    """True when the report draws no lost/changed number line."""
    return ("- changed number:" not in stdout
            and "- lost number:" not in stdout)


# A. list commas are prose punctuation ---------------------------------------------
r = pair_run("The sample holds 22, plus the rest of the batch.",
             "The sample holds 22 plus the rest of the batch.")
ck(r.returncode == 0 and no_number_lines(r.stdout),
   "numbers: a list-comma deletion (22, -> 22) exits 0 with no "
   "changed-number line",
   f"exit={r.returncode} out={r.stdout[:200]!r}")
r = pair_run("The sample holds 22 plus the rest of the batch.",
             "The sample holds 22, plus the rest of the batch.")
ck(r.returncode == 0 and no_number_lines(r.stdout),
   "numbers: a list-comma addition (22 -> 22,) exits 0",
   f"exit={r.returncode} out={r.stdout[:200]!r}")
r = pair_run("The count stopped at 22. The next row follows.",
             "The count stopped at 22 The next row follows.")
ck(r.returncode == 0 and no_number_lines(r.stdout),
   "numbers: the capture ends on a digit (deleting a trailing period "
   "after 22 changes no number; the capture reads 22, never 22.)",
   f"exit={r.returncode} out={r.stdout[:200]!r}")
r = pair_run("Rows 22, 38, 05 in the table.",
             "Rows 22, 38, 05 in the table.")
want_counts = ("preserved: 0 links, 0 bold spans, 0 code spans, "
               "0 headings, 3 numbers, 0 quantities, 0 citations")
ck(r.returncode == 0 and want_counts in r.stdout,
   "numbers: the preserved-count line counts a list of numbers "
   "(22, 38, 05) as 3 numbers",
   f"exit={r.returncode} out={r.stdout[:250]!r}")

# B. protected shapes stay protected -----------------------------------------------
r = pair_run("The sample holds 22 in the first row.",
             "The sample holds 23 in the first row.")
changed_lines = [ln for ln in r.stdout.splitlines()
                 if ln.startswith("- changed number:")]
ck(r.returncode == 5 and len(changed_lines) == 1
   and changed_lines[0] == '- changed number: "22" is now "23"',
   "numbers: a digit change (22 -> 23) exits 5 with exactly one "
   "changed-number line",
   f"exit={r.returncode} lines={changed_lines!r}")
r = pair_run("The log kept 1,234 entries on the first shard.",
             "The log kept 1,234 entries on the first shard.")
ck(r.returncode == 0 and no_number_lines(r.stdout),
   "numbers: 1,234 unchanged exits 0 (thousands separator stays "
   "verbatim)",
   f"exit={r.returncode} out={r.stdout[:200]!r}")
r = pair_run("The log kept 1,234, plus 5 entries on the shard.",
             "The log kept 1,234 plus 5 entries on the shard.")
ck(r.returncode == 0 and no_number_lines(r.stdout),
   "numbers: the list comma beside 1,234 is prose (deletion exits 0)",
   f"exit={r.returncode} out={r.stdout[:200]!r}")
r = pair_run("The log kept 1,234 entries on the first shard.",
             "The log kept 1,734 entries on the first shard.")
ck(r.returncode == 5
   and '- changed number: "1,234" is now "1,734"' in r.stdout,
   "numbers: 1,234 -> 1,734 exits 5 with the changed-number line "
   "(thousands separator stays protected)",
   f"exit={r.returncode} out={r.stdout[:220]!r}")
r = pair_run("The run took 3.5 seconds on the clean tree.",
             "The run took 3.5 seconds on the clean tree.")
ck(r.returncode == 0 and no_number_lines(r.stdout),
   "numbers: 3.5 unchanged exits 0 (decimal stays verbatim)",
   f"exit={r.returncode} out={r.stdout[:200]!r}")
r = pair_run("The run took 3.5 seconds on the clean tree.",
             "The run took 3.6 seconds on the clean tree.")
ck(r.returncode == 5
   and '- changed number: "3.5" is now "3.6"' in r.stdout,
   "numbers: 3.5 -> 3.6 exits 5 with the changed-number line "
   "(decimal digits stay in the capture)",
   f"exit={r.returncode} out={r.stdout[:220]!r}")

# C. regression guard: the six re-run rejections (2026-12-06) ----------------------
REJECTIONS = [
    ("L2-d07: 22, -> 22",
     "Cohort A reached 22, then the study closed the first wave.",
     "Cohort A reached 22 then the study closed the first wave."),
    ("L4-d07: 22, -> 22",
     "The queue held 22, when the drain began.",
     "The queue held 22 when the drain began."),
    ("L4-d01: 8, -> 8",
     "The batch kept 8, and the tests passed.",
     "The batch kept 8 and the tests passed."),
    ("L4-d03: 22 -> 22, + 38, -> 38 + 05, -> 05",
     "Tally: 22 38, 05, in the ledger.",
     "Tally: 22, 38 05 in the ledger."),
    ("L4-d05: 63, -> 63",
     "The meter read 63, before the reset.",
     "The meter read 63 before the reset."),
    ("L4-d09: 12, -> 12 + 15, -> 15",
     "Scores 12, and 15, in the log.",
     "Scores 12 and 15 in the log."),
]
for name, before_text, after_text in REJECTIONS:
    r = pair_run(before_text, after_text)
    ck(r.returncode == 0 and no_number_lines(r.stdout),
       f"regression: re-run rejection replays clean ({name})",
       f"exit={r.returncode} out={r.stdout[:200]!r}")

# D. determinism -------------------------------------------------------------------
BEFORE_22 = "The sample holds 22 in the first row."
AFTER_23 = "The sample holds 23 in the first row."
LIST_TEXT = "Rows 22, 38, 05 in the table."
with tempfile.TemporaryDirectory() as td:
    b = write_doc(td, "before.txt", BEFORE_22)
    a = write_doc(td, "after.txt", AFTER_23)
    r1 = run_preserve([b, a])
    r2 = run_preserve([b, a])
    ck(r1.stdout == r2.stdout and r1.returncode == r2.returncode == 5,
       "determinism: two runs on the same changed pair print "
       "byte-identical reports (exit 5 both)",
       repr(r1.stdout[:80]))
with tempfile.TemporaryDirectory() as td:
    b = write_doc(td, "before.txt", LIST_TEXT)
    a = write_doc(td, "after.txt", LIST_TEXT)
    r3 = run_preserve([b, a])
    r4 = run_preserve([b, a])
    ck(r3.stdout == r4.stdout and r3.returncode == r4.returncode == 0,
       "determinism: two runs on the same clean pair print "
       "byte-identical reports (exit 0 both)",
       repr(r3.stdout[:80]))

# E. verdict + progress semantics unchanged ----------------------------------------
FAIL_IDENT = {"status": "fail", "surface": "public", "hit_count": 2,
              "instruction": "REPAIR, DO NOT REWRITE.\n- fix one\n- fix two"}
FAIL_MOVED_A = {"status": "fail", "surface": "public", "hit_count": 2,
                "findings": [{"hit": "em dash (U+2014)", "domain": "prose"},
                             {"hit": "negative parallelism",
                              "domain": "prose"}]}
FAIL_MOVED_B = {"status": "fail", "surface": "public", "hit_count": 1,
                "findings": [{"hit": "em dash (U+2014)",
                              "domain": "prose"}]}
with tempfile.TemporaryDirectory() as td:
    b = write_doc(td, "before.txt", BEFORE_22)
    a = write_doc(td, "after.txt", AFTER_23)
    f1 = write_fail(td, "f1.json", FAIL_IDENT)
    f1b = write_fail(td, "f1b.json", FAIL_IDENT)
    r = run_preserve([b, a, "--fail-before", f1, "--fail-after", f1b])
    ck(r.returncode == 5
       and "verdict: protected material changed (0 lost, 1 changed)"
           in r.stdout
       and "progress: none (the findings are identical; the revisions "
           "did not move the findings)" in r.stdout,
       "progress: exit 5 stays exit 5 with identical fail JSONs "
       "(progress never changes the exit code; the verdict line reads "
       "exactly as before)",
       f"exit={r.returncode} out={r.stdout[-220:]!r}")
with tempfile.TemporaryDirectory() as td:
    b = write_doc(td, "before.txt", BEFORE_22)
    a = write_doc(td, "after.txt", AFTER_23)
    f2 = write_fail(td, "f2.json", FAIL_MOVED_A)
    f3 = write_fail(td, "f3.json", FAIL_MOVED_B)
    r = run_preserve([b, a, "--fail-before", f2, "--fail-after", f3])
    ck(r.returncode == 5
       and "progress: the findings moved (2 findings before, 1 findings "
           "after)" in r.stdout,
       "progress: different findings arrays print the moved line with "
       "both counts and the exit stays 5",
       f"exit={r.returncode} out={r.stdout[-200:]!r}")
with tempfile.TemporaryDirectory() as td:
    b = write_doc(td, "before.txt", BEFORE_22)
    a = write_doc(td, "after.txt", AFTER_23)
    f4 = write_fail(td, "f4.json",
                    {"status": "fail", "hit_count": 1,
                     "instruction": "REPAIR, DO NOT REWRITE.\n- fix one"})
    f5 = write_fail(td, "f5.json",
                    {"status": "fail", "hit_count": 1,
                     "instruction": "REPAIR, DO NOT REWRITE.\n- fix two"})
    r = run_preserve([b, a, "--fail-before", f4, "--fail-after", f5])
    ck(r.returncode == 5
       and "progress: the findings moved (1 findings before, 1 findings "
           "after)" in r.stdout,
       "progress: the instruction fallback law is untouched (fail JSONs "
       "with no findings array fall back to their fix lines)",
       f"exit={r.returncode} out={r.stdout[-200:]!r}")

print(f"\nnumber-capture precision contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
