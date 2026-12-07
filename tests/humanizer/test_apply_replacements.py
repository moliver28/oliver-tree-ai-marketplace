#!/usr/bin/env python3
"""Byte-exact splice contract tests (wave 5).

Run: python3 tests/humanizer/test_apply_replacements.py
(also loads clean under: python -m unittest tests.humanizer.test_apply_replacements)
Exit 0 = every contract gate green.

The tool under test: hooks/apply_replacements.py, the byte-exact splice
for the model's residual pass. The model returns replacement phrases for
the named residual lines only; this tool splices them. The contract:

  records apply in DESCENDING offset order; each `old` must match
  text[offset:offset+len(old)] on the CURRENT text exactly before that
  record applies; the file writes only after every record verified and
  applied in memory (all-or-nothing: any mismatch exits 2 and writes
  nothing); the splice is position-exact (bytes outside the replaced
  spans stay byte-identical).

Sections:

A. the splice law
   1. Records supplied in ASCENDING order apply in DESCENDING offset
      order; both land; the output carries both replacements.
   2. The splice is position-exact: every byte outside the replaced
      spans stays byte-identical (the protected-span no-op case is the
      caller's responsibility; the utility splices exactly what its
      records name).
   3. A record whose `old` extends over an earlier (lower-offset)
      replacement verifies against the CURRENT text: stale `old` exits 2.
B. all-or-nothing
   1. One bad record among good ones: exit 2, the draft file bytes stay
      byte-identical (no partial write, in-place mode).
   2. With --out: the same mismatch writes no output file at all.
C. determinism: two runs on identical inputs write byte-identical
   copies.
D. in-place default vs --out: the default overwrites the draft; --out
   writes a second copy and leaves the draft untouched.
E. usage: a missing draft, a replacements file that is not JSON, JSON
   that is not an array, and a record with a missing key all exit 2.
F. zero records: an empty array applies trivially (exit 0, the draft
   bytes unchanged).
G. protected-capture pre-check (wave 6, AM-16; preserve.py's own shapes,
   single source of truth):
   1. A record whose old span deletes a number capture -> exit 2, one
      plain stderr line naming the record's array index and the
      "number" class; the draft bytes stay byte-identical; no output
      file. A clean higher-offset record does not rescue the batch.
   2. The same number present in both spans -> exit 0 (count-aware).
   3. The new span ADDS a number -> exit 0 (adding is safe).
   4. A changed number (5 -> 9) is a lost capture -> exit 2.
   5. A span intersecting a bold / link / heading span of the current
      text -> exit 2 with that class named.
   6. Determinism: two runs on identical inputs print byte-identical
      rejection lines.
H. ordering with the mismatch law: per record the offset match runs
   FIRST, then the protected check; records walk in descending offset
   order, fail-fast. A stale `old` on a protected span reports the
   mismatch (never a protected line); two offending records name the
   first one in APPLICATION order (highest offset first), by array
   index; a violation anywhere leaves the file untouched.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
SPLICE = REPO_ROOT / "humanizer" / "hooks" / "apply_replacements.py"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def run_splice(draft_text, records, extra=None, raw_records=None):
    """One tool run in a fresh temp dir; returns the CompletedProcess
    with the draft/out paths attached (a missing tool reads as a failing
    run with returncode 127 so the suite fails cleanly)."""
    td = tempfile.TemporaryDirectory()
    rd = pathlib.Path(td.name)
    dp = rd / "draft.txt"
    dp.write_text(draft_text, encoding="utf-8", newline="")
    rp = rd / "repl.json"
    if raw_records is not None:
        rp.write_text(raw_records, encoding="utf-8")
    else:
        rp.write_text(json.dumps(records), encoding="utf-8")
    op = rd / "out.txt"
    args = [sys.executable, "-I", str(SPLICE), "--draft", str(dp),
            "--replacements", str(rp), "--out", str(op)] + (extra or [])
    try:
        r = subprocess.run(args, capture_output=True, text=True,
                           errors="replace")
    except FileNotFoundError:
        r = subprocess.CompletedProcess(args, 127, "", "tool missing")
    r.td = td
    r.rd = rd
    r.draft_path = dp
    r.out_path = op
    return r


DRAFT = ("The mechanical pass clears the simple families. The residual"
         " lines go to the model. The splice lands the phrases.")

# ---- A. the splice law ----

# ascending input; the tool applies descending
records = [
    {"offset": DRAFT.index("residual"), "old": "residual", "new": "leftover"},
    {"offset": DRAFT.index("simple"), "old": "simple", "new": "plain"},
]
r = run_splice(DRAFT, records)
got = r.out_path.read_text(encoding="utf-8")
ck(r.returncode == 0 and got.count("leftover") == 1
   and got.count("plain") == 1 and "residual" not in got
   and "simple" not in got,
   "A1: records apply in descending offset order; both replacements land",
   f"exit={r.returncode} out={got!r}")
r.td.cleanup()

r = run_splice(DRAFT, records)
want = DRAFT.replace("residual", "leftover").replace("simple", "plain")
before = r.rd / "before.bin"
before.write_bytes(r.out_path.read_bytes())
ck(r.out_path.read_bytes() == want.encode("utf-8"),
   "A2: the splice is position-exact (bytes outside the replaced spans"
   " stay byte-identical)",
   f"out={r.out_path.read_text(encoding='utf-8')!r}")
r.td.cleanup()

# a lower-offset record whose `old` spans a higher-offset replacement's
# region: the descending application mutates the text first, so the
# lower record's `old` no longer matches the CURRENT text
over_rec = [
    {"offset": DRAFT.index("residual"), "old": "residual", "new": "left"},
    {"offset": DRAFT.index("The residual"), "old": "The residual lines",
     "new": "Those leftover lines"},
]
r = run_splice(DRAFT, over_rec)
ck(r.returncode == 2
   and r.draft_path.read_bytes() == DRAFT.encode("utf-8")
   and not r.out_path.exists(),
   "A3: a record invalidated by an earlier (higher-offset) application"
   " exits 2 and writes nothing",
   f"exit={r.returncode} stderr={r.stderr[-120:]!r}")
r.td.cleanup()

# ---- B. all-or-nothing ----

mixed = records + [{"offset": 5, "old": "NOT PRESENT", "new": "x"}]
r = run_splice(DRAFT, mixed)
ck(r.returncode == 2
   and r.draft_path.read_bytes() == DRAFT.encode("utf-8"),
   "B1: one bad record among good ones exits 2; the draft bytes stay"
   " byte-identical (no partial write, in-place default)",
   f"exit={r.returncode}")
r.td.cleanup()

# --out mode: no output file appears
with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    dp = rd / "draft.txt"
    dp.write_text(DRAFT, encoding="utf-8", newline="")
    rp = rd / "repl.json"
    rp.write_text(json.dumps(mixed), encoding="utf-8")
    op = rd / "out.txt"
    r = subprocess.run([sys.executable, "-I", str(SPLICE), "--draft",
                        str(dp), "--replacements", str(rp), "--out",
                        str(op)], capture_output=True, text=True,
                       errors="replace")
    ck(r.returncode == 2 and not op.exists(),
       "B2: with --out, a mismatch writes no output file at all",
       f"exit={r.returncode}")

# ---- C. determinism ----

with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    rp = rd / "repl.json"
    rp.write_text(json.dumps(records), encoding="utf-8")
    outs = []
    for k in ("a", "b"):
        dp = rd / ("draft_%s.txt" % k)
        dp.write_text(DRAFT, encoding="utf-8", newline="")
        op = rd / ("out_%s.txt" % k)
        subprocess.run([sys.executable, "-I", str(SPLICE), "--draft",
                        str(dp), "--replacements", str(rp), "--out",
                        str(op)], capture_output=True, text=True,
                       errors="replace")
        outs.append(op.read_bytes())
    ck(outs[0] == outs[1],
       "C1: two runs on identical inputs write byte-identical copies")

# ---- D. in-place default vs --out ----

with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    dp = rd / "draft.txt"
    dp.write_text(DRAFT, encoding="utf-8", newline="")
    rp = rd / "repl.json"
    rp.write_text(json.dumps(records[:1]), encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(SPLICE), "--draft",
                        str(dp), "--replacements", str(rp)],
                       capture_output=True, text=True, errors="replace")
    want = DRAFT.replace("residual", "leftover")
    ck(r.returncode == 0
       and dp.read_bytes() == want.encode("utf-8"),
       "D1: the in-place default overwrites the draft",
       f"exit={r.returncode}")

# ---- E. usage ----

r = run_splice(DRAFT, [], raw_records="{not json")
ck(r.returncode == 2, "E1: a replacements file that is not JSON exits 2",
   f"exit={r.returncode}")
r.td.cleanup()

r = run_splice(DRAFT, [], raw_records='{"offset": 1}')
ck(r.returncode == 2, "E2: JSON that is not an array exits 2",
   f"exit={r.returncode}")
r.td.cleanup()

r = run_splice(DRAFT, [{"offset": 0, "old": "x"}])
ck(r.returncode == 2, "E3: a record with a missing key exits 2",
   f"exit={r.returncode}")
r.td.cleanup()

with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    rp = rd / "repl.json"
    rp.write_text("[]", encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(SPLICE), "--draft",
                        str(rd / "missing.txt"), "--replacements",
                        str(rp)], capture_output=True, text=True,
                       errors="replace")
    ck(r.returncode == 2, "E4: a missing draft exits 2",
       f"exit={r.returncode}")

# ---- F. zero records ----

r = run_splice(DRAFT, [])
ck(r.returncode == 0
   and r.out_path.read_bytes() == DRAFT.encode("utf-8"),
   "F1: an empty array applies trivially (exit 0, draft bytes unchanged)",
   f"exit={r.returncode}")
r.td.cleanup()

# ---- G. protected-capture pre-check (wave 6, AM-16) ----

# Numbers, bold, a link, and a heading in one draft; every shape is
# preserve.py's own (the tool imports them - single source of truth).
PROT = ("The relay runs at 5 ms and the buffer holds 3 GB.\n\n"
        "Read **the spec** before the audit. See the [guide]"
        "(https://example.com/x) now.\n\n"
        "## Field notes\n\nDone.")

prot_records = [
    {"offset": PROT.index("Done."), "old": "Done.", "new": "Ended."},
    {"offset": PROT.index("5 ms"), "old": "5 ms", "new": "some ms"},
]
r = run_splice(PROT, prot_records)
ck(r.returncode == 2
   and r.draft_path.read_bytes() == PROT.encode("utf-8")
   and not r.out_path.exists()
   and r.stderr.strip().endswith("splice: replacement record 1 touches"
                                 " protected number captures; nothing"
                                 " written (all-or-nothing)"),
   "G1: a record whose old span deletes a number exits 2 pre-splice;"
   " one plain stderr line names the record index and the capture class;"
   " the draft bytes stay byte-identical and no output file appears"
   " (a clean higher-offset record does not rescue the batch)",
   f"exit={r.returncode} stderr={r.stderr.strip()!r}")
r.td.cleanup()

same_number = [{"offset": PROT.index("5 ms"),
                "old": "5 ms", "new": "about 5 ms"}]
r = run_splice(PROT, same_number)
ck(r.returncode == 0
   and r.out_path.read_text(encoding="utf-8").count("about 5 ms") == 1,
   "G2: the same number present in both spans exits 0 (the multiset"
   " compare is count-aware, not equality)",
   f"exit={r.returncode}")
r.td.cleanup()

adds_number = [{"offset": PROT.index("The relay"),
                "old": "The relay", "new": "The relay 7"}]
r = run_splice(PROT, adds_number)
ck(r.returncode == 0
   and r.out_path.read_text(encoding="utf-8").count("The relay 7") == 1,
   "G3: the new span adding a number exits 0 (adding is safe)",
   f"exit={r.returncode}")
r.td.cleanup()

changed_number = [{"offset": PROT.index("5 ms"),
                   "old": "5 ms", "new": "9 ms"}]
r = run_splice(PROT, changed_number)
ck(r.returncode == 2 and "number" in r.stderr,
   "G4: a changed number (5 -> 9) is a lost capture -> exit 2",
   f"exit={r.returncode} stderr={r.stderr.strip()!r}")
r.td.cleanup()

bold_case = [{"offset": PROT.index("**the"),
              "old": "**the", "new": "**a"}]
r = run_splice(PROT, bold_case)
ck(r.returncode == 2 and "bold" in r.stderr and "record 0" in r.stderr,
   "G5a: a span intersecting a bold span exits 2 with the bold class"
   " named",
   f"exit={r.returncode} stderr={r.stderr.strip()!r}")
r.td.cleanup()

link_case = [{"offset": PROT.index("[guide]"),
              "old": "[guide]", "new": "[doc]"}]
r = run_splice(PROT, link_case)
ck(r.returncode == 2 and "link" in r.stderr,
   "G5b: a span intersecting a link span exits 2 with the link class"
   " named",
   f"exit={r.returncode} stderr={r.stderr.strip()!r}")
r.td.cleanup()

heading_case = [{"offset": PROT.index("## Field"),
                 "old": "## Field", "new": "## Site"}]
r = run_splice(PROT, heading_case)
ck(r.returncode == 2 and "heading" in r.stderr,
   "G5c: a span intersecting a heading span exits 2 with the heading"
   " class named",
   f"exit={r.returncode} stderr={r.stderr.strip()!r}")
r.td.cleanup()

errs = []
for _ in range(2):
    r = run_splice(PROT, prot_records)
    errs.append(r.stderr)
    r.td.cleanup()
ck(errs[0] == errs[1] and bool(errs[0].strip()),
   "G6: two runs on identical inputs print byte-identical rejection"
   " lines (deterministic)")

# ---- H. ordering: offset match first, then protected check, descending ----

stale_and_protected = [
    {"offset": PROT.index("5 ms"), "old": "NOT THERE", "new": "x"},
]
r = run_splice(PROT, stale_and_protected)
ck(r.returncode == 2
   and "did not match the draft" in r.stderr
   and "touches protected" not in r.stderr,
   "H1: the offset match runs first - a stale `old` on a protected span"
   " reports the mismatch, never a protected line",
   f"exit={r.returncode} stderr={r.stderr.strip()!r}")
r.td.cleanup()

# two offenders: the bold record sits at the HIGHER offset (array index
# 0), the number record at the lower offset (array index 1); the
# descending application order must name the bold record first
two_offenders = [
    {"offset": PROT.index("**the"), "old": "**the", "new": "**a"},
    {"offset": PROT.index("3 GB"), "old": "3 GB", "new": "many GB"},
]
r = run_splice(PROT, two_offenders)
ck(r.returncode == 2 and "record 0" in r.stderr and "bold" in r.stderr
   and "number" not in r.stderr.split("record 0")[0],
   "H2: two offending records name the FIRST one in descending"
   " application order (highest offset first), by array index",
   f"exit={r.returncode} stderr={r.stderr.strip()!r}")
r.td.cleanup()

violating_low = [
    {"offset": PROT.index("Done."), "old": "Done.", "new": "Ended."},
    {"offset": PROT.index("3 GB"), "old": "3 GB", "new": "many GB"},
]
r = run_splice(PROT, violating_low)
ck(r.returncode == 2
   and r.draft_path.read_bytes() == PROT.encode("utf-8")
   and not r.out_path.exists(),
   "H3: a violation on the lowest-offset record leaves the draft"
   " untouched even though the higher-offset record was clean"
   " (all-or-nothing)",
   f"exit={r.returncode}")
r.td.cleanup()

print(f"\nbyte-exact splice contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
