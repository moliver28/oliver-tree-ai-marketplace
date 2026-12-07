#!/usr/bin/env python3
"""Ranker --offsets contract tests (wave 5).

Run: python3 tests/humanizer/test_repair_rank_offsets.py
(also loads clean under: python -m unittest tests.humanizer.test_repair_rank_offsets)
Exit 0 = every contract gate green.

The flag under test: learn/repair_rank.py --offsets (wave 5, additive).
Per ranked line it emits one extra "offset START+LEN" slot naming the
match's span in the draft, in the same ranking order with the same line
text. WITHOUT the flag the output stays byte-identical to the pre-flag
ranker - pinned here against the pre-change golden runs captured from
the frozen 2026-12-06 re-run evidence (ruleset 1.15.0, learned digests
none) before the flag landed. The fixture pair and the goldens live in
fixtures/repair_offsets/.

Sections:

A. default-output byte-identity: a run WITHOUT --offsets on each frozen
   fixture pair reproduces the pre-change golden bytes (EOL-normalized),
   and two fresh runs stay byte-identical to each other.
B. offsets land on the named matches: on the frozen S1 pair, every
   ranked row's offset+length slices exactly the over-long sentence the
   gate line names; with the flag on, two runs stay byte-identical.
C. the humanizer 35 section row emits the section's unit span; the
   default run on that pair stays golden-identical.
D. a pattern-register row emits the matched span itself: the gate runs
   on a synthetic draft at test time, the ranker orders its fail JSON,
   and the em-dash row's offset+length slices exactly the em-dash
   character the register matched.
E. the offsets flag changes nothing else: the ranked line text and the
   ranking order are identical with and without the flag (the offset
   slot is the only delta).
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
RANKER = REPO_ROOT / "humanizer" / "learn" / "repair_rank.py"
GATE = REPO_ROOT / "humanizer" / "hooks" / "gate.py"
FIX = HERE / "fixtures" / "repair_offsets"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def run_ranker(report_path, draft_path, extra=None):
    args = [sys.executable, "-I", str(RANKER), "--report", str(report_path),
            "--draft", str(draft_path)] + (extra or [])
    try:
        return subprocess.run(args, capture_output=True, text=True,
                              errors="replace")
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "tool missing")


def eol(b):
    return b.replace(b"\r\n", b"\n")


# ---- A. default-output byte-identity (the pre-change goldens) ----

for stem in ("L2-d06.r1", "L3-d02.r1"):
    golden = eol((FIX / (stem + ".golden.out")).read_bytes())
    r1 = run_ranker(FIX / (stem + ".json"), FIX / (stem + ".txt"))
    r2 = run_ranker(FIX / (stem + ".json"), FIX / (stem + ".txt"))
    ck(r1.returncode == 0 and eol(r1.stdout.encode("utf-8")) == golden,
       "A1[%s]: a run without --offsets reproduces the pre-change golden"
       " bytes (EOL-normalized)" % stem,
       f"exit={r1.returncode} got={r1.stdout[:120]!r}")
    ck(r1.stdout == r2.stdout,
       "A2[%s]: two fresh default runs stay byte-identical" % stem)

# ---- B. offsets land on the named matches (the frozen S1 pair) ----

DRAFT_S1 = (FIX / "L3-d02.r1.txt").read_text(encoding="utf-8")
r = run_ranker(FIX / "L3-d02.r1.json", FIX / "L3-d02.r1.txt",
               ["--offsets"])
ck(r.returncode == 0 and r.stdout.count("offset ") >= 1,
   "B1: the S1 pair with --offsets runs and carries offset slots",
   f"exit={r.returncode}")
EXPECT_S1 = [
    ("This sounds minor but it changes the total loop time to about"
     " thirty minutes, so build the extra five minutes into your"
     " morning if you connect to a train.", 880),
    ("The tracker app already shows the winter loop as a separate"
     " route, so the old saved stops will need to be re-added.", 1036),
    ("Nothing else changes: same driver, same bus, and the same rule"
     " that the shuttle will not wait past the posted time for people"
     " who cross the parking lot.", 1152),
    ("If a school closure or a city snow emergency cancels the loop on"
     " a given morning, the cancellation goes out on the same channels"
     " as the weather alerts by 5:30 a.m.", 1305),
]
ok_all = True
detail = []
for line in r.stdout.splitlines():
    if " | offset " not in line:
        continue
    tail = line.rsplit(" | offset ", 1)[1]
    start, length = tail.split("+")
    start, length = int(start), int(length)
    sliced = DRAFT_S1[start:start + length]
    hit = any(sent == sliced for sent, _off in EXPECT_S1)
    ok_all = ok_all and hit
    detail.append((start, length, sliced[:40]))
ck(ok_all and len(detail) == 4,
   "B2: every S1 offset+length slices exactly the named over-long"
   " sentence",
   f"spans={detail!r}")
r2 = run_ranker(FIX / "L3-d02.r1.json", FIX / "L3-d02.r1.txt",
                ["--offsets"])
ck(r.stdout == r2.stdout,
   "B3: two --offsets runs stay byte-identical")
default = run_ranker(FIX / "L3-d02.r1.json", FIX / "L3-d02.r1.txt")
strip = "\n".join(ln.rsplit(" | offset ", 1)[0] if " | offset " in ln
                  else ln for ln in r.stdout.splitlines())
strip_default = "\n".join(default.stdout.splitlines())
ck(strip == strip_default,
   "B4: the offsets flag changes nothing but the extra slots (same"
   " order, same line text)")

# ---- C. the humanizer 35 section row ----

DRAFT_H35 = (FIX / "L2-d06.r1.txt").read_text(encoding="utf-8")
r = run_ranker(FIX / "L2-d06.r1.json", FIX / "L2-d06.r1.txt",
               ["--offsets"])
sec_start = None
sec_len = None
lines = r.stdout.splitlines()
for i, line in enumerate(lines):
    if " | offset " in line:
        gate_line = lines[i + 1] if i + 1 < len(lines) else ""
        if "humanizer 35" in gate_line:
            tail = line.rsplit(" | offset ", 1)[1]
            sec_start, sec_len = (int(x) for x in tail.split("+"))
ck(sec_start is not None,
   "C1: the h35 section row emits an offset slot",
   f"out={r.stdout[-400:]!r}")
if sec_start is not None:
    sliced = DRAFT_H35[sec_start:sec_start + sec_len]
    ck(sliced.startswith("Status update on the customer feedback")
       and sliced.rstrip().endswith("instead of the queue."),
       "C2: the h35 span covers the opening section's units",
       f"sliced={sliced[:60]!r}...{sliced[-40:]!r}")
golden = eol((FIX / "L2-d06.r1.golden.out").read_bytes())
ck(eol(r.stdout.encode("utf-8")) != golden
   and " | offset " in r.stdout,
   "C3: with --offsets the golden pair gains the offset slots (the"
   " additive delta)")

# ---- D. a pattern-register row emits the matched span ----

EM = chr(0x2014)
SYN = ("The launch plan" + EM + "including every rollout step we know"
       " about" + EM + "lands in March.\n\nThe second paragraph stays"
       " plain on purpose so nothing else fires here at all.")
with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    dp = rd / "draft.txt"
    dp.write_text(SYN, encoding="utf-8", newline="")
    # --file with a UTF-8 file: the gate reads the draft with its own
    # explicit utf-8 read, so the scan decodes identically on every OS
    # (a stdin pipe on a cp1252 console would mojibake the em-dash)
    g = subprocess.run([sys.executable, "-I", str(GATE), "--surface",
                        "public", "--file", str(dp)],
                       capture_output=True, text=True, errors="replace")
    try:
        gd = json.loads(g.stdout)
    except Exception:
        gd = {}
    ck(g.stdout.strip().startswith("{") and gd.get("status") == "fail"
       and EM in SYN,
       "D1: the gate fails the synthetic em-dash draft (the register"
       " row exists to test)",
       f"exit={g.returncode} out={g.stdout[:120]!r}")
    if gd.get("status") == "fail":
        rp = rd / "fail.json"
        rp.write_text(json.dumps(gd), encoding="utf-8")
        r = run_ranker(rp, dp, ["--offsets"])
        pat_detail = None
        for line in r.stdout.splitlines():
            if " | offset " in line:
                tail = line.rsplit(" | offset ", 1)[1]
                start, length = (int(x) for x in tail.split("+"))
                pat_detail = (start, length, SYN[start:start + length])
        ck(pat_detail is not None,
           "D2: the pattern row emits an offset slot",
           f"detail={pat_detail!r}")
        if pat_detail is not None:
            start, length, sliced = pat_detail
            ck(EM in sliced and length <= len(EM) + 4,
               "D3: the pattern row's span lands on the em-dash match",
               f"start={start} len={length} sliced={sliced!r}")

print(f"\nranker offsets contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
