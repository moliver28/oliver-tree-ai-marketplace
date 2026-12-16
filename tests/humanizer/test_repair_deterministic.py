#!/usr/bin/env python3
"""Deterministic mechanical repair contract tests (wave 5).

Run: python3 tests/humanizer/test_repair_deterministic.py
(also loads clean under: python -m unittest tests.humanizer.test_repair_deterministic)
Exit 0 = every contract gate green.

The tool under test: hooks/repair.py, the mechanical-first repair pass of
the /voice flow (wave 5). It clears the mechanical families of the gate's
named lines with zero inference - S1 sentence splits, S2 paragraph
breaks, battery-marker word deletions, humanizer 35 kicker deletions -
and leaves every other family model-residual. Two safety laws govern
every candidate edit (pinned here):

  the internal re-check law: no edit may create or net-increase ANY
  mechanical-family count against the original draft (the gate's own
  ste_hits + the fast core + the aphorism budget re-run on the
  projected text);
  the protected-spans law: no edit deletes or rewrites through
  protected material (numbers, quantities, links, bold, code, headings,
  citations; preserve.py's own shapes).

Sections:

A. the S1 split law
   1. A comma directly before a coordinating conjunction splits: the
      comma becomes a period, the kept conjunction opens the second
      fragment capitalized, every fragment holds 20 words or fewer.
   2. Semicolon, colon, and em-dash boundaries each map to a period.
   3. Equal-balance boundaries break leftmost.
   4. An over-long fragment recurses on its own boundaries until every
      fragment lands at 20 words or fewer.
   5. No safe boundary: the line reports model-residual and the draft
      stays byte-identical (exit 3).
   6. Digit-adjacent punctuation never splits (10:30, 5-30 are numeral
      joins, not clause boundaries).
   7. Heading text is protected: an S1 inside a heading stays residual.
B. the battery-marker law
   1. A grammatical deletion (the sentence keeps a verb-form token)
      removes the marker word and one adjacent space.
   2. The marker as the sentence's only verb-form token: deletion
      blocked, model-residual.
   3. A marker word inside a heading line: model-residual.
   4. A marker word inside a code span: protected, model-residual.
C. the model-residual families: S3 and S5 lines never edit the draft
   (the shipped rules need actor naming or verb inversion).
D. the humanizer 35 kicker law
   1. An over-budget section deletes whole kicker sentences from the
      END until the named budget holds; the first kicker survives.
   2. A kicker carrying protected material (a number) is skipped and
      left for the model; unprotected kickers still delete (exit 0).
   3. The piece-total line deletes from the end of the piece (the last
      section's kicker) until the piece budget holds.
   4. The piece-total line already resolved by the section line's
      deletions reports "cleared", not residual.
E. the S2 paragraph law: one break at the best-balanced unit boundary
   (leftmost ties); headings and items never split.
F. the internal re-check law: an S1 split that pushes a 3-sentence
   paragraph past 3 units is rejected (model-residual, byte-identical
   draft, exit 3).
G. the protected-spans law: a boundary inside bold spans dies with the
   candidate (colon and em-dash cases), byte-identical draft.
H. idempotency: repair.py on its own output applies 0 more fixes
   (exit 3, byte-identical text).
I. byte determinism: two runs on identical inputs write byte-identical
   copies.
J. exit codes: 0 (a fix applied), 3 (all residual), 2 (usage: a missing
   draft, a report that is not a fail JSON, a report that is not JSON).
K. in-place default vs --out: the default overwrites the draft; --out
   writes a second copy and leaves the draft untouched.
L. hardening: a marker-family line that does not match the marker's
   quoted-word shape routes to residual (fail closed, byte-identical
   draft, exit 3), never a traceback.

Every gate line in the fixtures carries the gate's real line shapes (the
same shapes hooks/gate.py emits), so the parsers resolve against the
contract the gate actually writes.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
REPAIR = REPO_ROOT / "humanizer" / "hooks" / "repair.py"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def run_repair(report_obj, draft_text, extra=None, report_text=None):
    """One tool run in a fresh temp dir; returns the CompletedProcess
    plus the draft/out paths (a missing tool reads as a failing run with
    returncode 127 so the suite fails cleanly instead of crashing)."""
    td = tempfile.TemporaryDirectory()
    rd = pathlib.Path(td.name)
    rp = rd / "fail.json"
    if report_text is not None:
        rp.write_text(report_text, encoding="utf-8")
    else:
        rp.write_text(json.dumps(report_obj), encoding="utf-8")
    dp = rd / "draft.txt"
    dp.write_text(draft_text, encoding="utf-8", newline="")
    op = rd / "fixed.txt"
    args = [sys.executable, "-I", str(REPAIR), "--report", str(rp),
            "--draft", str(dp), "--out", str(op)] + (extra or [])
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


def s1_line(n_words, near):
    return ("- S1 sentence over 20 words (%d) (para 1, sent 1 near: '%s')"
            " -> Split the sentence at the natural clause; keep both halves"
            " under 20 words." % (n_words, near))


def fail_json(*lines):
    return {"status": "fail", "hit_count": len(lines), "reported": len(lines),
            "instruction": "REPAIR, DO NOT REWRITE.\n" + "\n".join(lines)}


def read_bytes(p):
    return pathlib.Path(p).read_bytes()


# ---- A. the S1 split law ----

A1_SENT = ("The team shipped the first version of the migration tool in"
           " March, and the second version followed after the spring"
           " review window closed.")
A1_WANT = ("The team shipped the first version of the migration tool in"
           " March. And the second version followed after the spring"
           " review window closed.")

r = run_repair(fail_json(s1_line(23, A1_SENT[:40])), A1_SENT)
ck(r.returncode == 0 and A1_WANT in r.out_path.read_text(encoding="utf-8"),
   "A1: the conjunction-comma split maps the comma to a period and"
   " capitalizes the kept conjunction",
   f"exit={r.returncode} out={r.out_path.read_text(encoding='utf-8')!r}")
ck("- fixed:" in r.stdout and "- residual:" not in r.stdout,
   "A1b: the line reports fixed", r.stdout[-200:])
r.td.cleanup()

A2_SENT = ("The gate scans every generated surface before delivery;"
           " the scan itself costs zero model tokens and never blocks"
           " a clean pass.")
A2_WANT = ("The gate scans every generated surface before delivery."
           " The scan itself costs zero model tokens and never blocks"
           " a clean pass.")
r = run_repair(fail_json(s1_line(21, A2_SENT[:40])), A2_SENT)
ck(r.returncode == 0
   and A2_WANT in r.out_path.read_text(encoding="utf-8"),
   "A2: the semicolon boundary maps to a period",
   f"exit={r.returncode} out={r.out_path.read_text(encoding='utf-8')!r}")
r.td.cleanup()

A3_SENT = ("The rule is simple: the model returns replacement phrases"
           " for the named lines only and never a rewritten draft of"
           " any kind.")
A3_WANT = ("The rule is simple. The model returns replacement phrases"
           " for the named lines only and never a rewritten draft of"
           " any kind.")
r = run_repair(fail_json(s1_line(22, A3_SENT[:40])), A3_SENT)
ck(r.returncode == 0
   and A3_WANT in r.out_path.read_text(encoding="utf-8"),
   "A3: the colon boundary maps to a period",
   f"exit={r.returncode} out={r.out_path.read_text(encoding='utf-8')!r}")
r.td.cleanup()

EM = chr(0x2014)
A4_SENT = ("The register bans that pattern word outright" + EM + "two"
           " families must never name the same tell in one repair"
           " contract, the precedent says.")
A4_WANT = ("The register bans that pattern word outright. Two families"
           " must never name the same tell in one repair contract, the"
           " precedent says.")
r = run_repair(fail_json(s1_line(22, A4_SENT[:40])), A4_SENT)
ck(r.returncode == 0
   and A4_WANT in r.out_path.read_text(encoding="utf-8"),
   "A4: the em-dash boundary maps to a period",
   f"exit={r.returncode} out={r.out_path.read_text(encoding='utf-8')!r}")
r.td.cleanup()

A5_SENT = ("The team shipped the first build, and the rollout notes"
           " covered every single region of the rollout, but the tail"
           " stayed short.")
r = run_repair(fail_json(s1_line(23, A5_SENT[:40])), A5_SENT)
got = r.out_path.read_text(encoding="utf-8")
ck(r.returncode == 0 and "first build. And the rollout" in got
   and "rollout, but the tail" in got,
   "A5: equal-balance boundaries break leftmost",
   f"exit={r.returncode} out={got!r}")
r.td.cleanup()

A6_SENT = ("The migration moved the storage layer to the new region over"
           " the long weekend window, and the cutover finished ahead of"
           " the schedule while the dashboards stayed quiet and green"
           " throughout, but the follow-up checks kept running.")
r = run_repair(fail_json(s1_line(37, A6_SENT[:40])), A6_SENT)
got = r.out_path.read_text(encoding="utf-8")
ck(r.returncode == 0 and "weekend window. And the cutover" in got
   and "green throughout. But the follow" in got,
   "A6: an over-long fragment recurses until every fragment lands at 20"
   " words or fewer (three fragments)",
   f"exit={r.returncode} out={got!r}")
r.td.cleanup()

A7_SENT = ("Every long sentence without a usable boundary stays for the"
           " model pass because no safe mechanical split exists anywhere"
           " inside it at all.")
r = run_repair(fail_json(s1_line(23, A7_SENT[:40])), A7_SENT)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == A7_SENT
   and "- residual:" in r.stdout,
   "A7: no safe boundary keeps the line model-residual and the draft"
   " byte-identical (exit 3)",
   f"exit={r.returncode} out={r.out_path.read_text(encoding='utf-8')!r}")
r.td.cleanup()

A8_SENT = ("The morning window opens at 6:40 sharp and closes at 10:15"
           " while the evening window runs from 5:30 until midnight"
           " every single day.")
r = run_repair(fail_json(s1_line(26, A8_SENT[:40])), A8_SENT)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == A8_SENT,
   "A8: digit-adjacent punctuation never splits (numeral joins)",
   f"exit={r.returncode}")
r.td.cleanup()

A9_HEAD = "# Overview and the long version of the story so far"
A9_SENT = A9_HEAD + " continues below"
r = run_repair(fail_json(s1_line(12, A9_SENT[:40])), A9_SENT)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == A9_SENT,
   "A9: heading text is protected; the S1 inside a heading stays"
   " model-residual",
   f"exit={r.returncode}")
r.td.cleanup()

# ---- B. the battery-marker law ----

def marker_line(word, near):
    return ("- battery marker word (L10-1) '%s' (near: '%s')"
            " -> Replace the marker word with the plain word."
            % (word, near))


B1_SENT = "The vibrant market shifted overnight."
B1_WANT = "The market shifted overnight."
r = run_repair(fail_json(marker_line("vibrant", B1_SENT[:40])), B1_SENT)
ck(r.returncode == 0
   and r.out_path.read_text(encoding="utf-8") == B1_WANT,
   "B1: a grammatical marker deletion removes the word and one space",
   f"exit={r.returncode} out={r.out_path.read_text(encoding='utf-8')!r}")
r.td.cleanup()

B2_SENT = "Efforts to grapple scarcity."
r = run_repair(fail_json(marker_line("grapple", B2_SENT[:40])), B2_SENT)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == B2_SENT,
   "B2: the marker as the sentence's only verb-form token stays"
   " (deletion blocked, model-residual)",
   f"exit={r.returncode}")
r.td.cleanup()

B3_DOC = "# The vibrant palette problem\n\nBody text here."
r = run_repair(fail_json(marker_line("vibrant", "vibrant")), B3_DOC)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == B3_DOC,
   "B3: a marker word inside a heading line stays (heading words never"
   " delete)",
   f"exit={r.returncode}")
r.td.cleanup()

B4_DOC = "The config ships a `vibrant` default."
r = run_repair(fail_json(marker_line("vibrant", "vibrant")), B4_DOC)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == B4_DOC,
   "B4: a marker word inside a code span is protected (model-residual)",
   f"exit={r.returncode}")
r.td.cleanup()

# ---- C. the model-residual families ----

C_DOC = "The report was written by the team."
C_LINE = ("- S3 passive voice (para 1, sent 1 near: 'The report was"
          " written by the team.') [fix: S3 passive voice detected:"
          " rewrite the clause active at that spot.] -> Rewrite the"
          " clause active: name the actor as subject.")
r = run_repair(fail_json(C_LINE), C_DOC)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == C_DOC
   and "- residual:" in r.stdout,
   "C1: an S3 passive line never edits the draft (model-residual)",
   f"exit={r.returncode}")
r.td.cleanup()

C2_DOC = "Running tests and checking results takes real time."
C2_LINE = ("- S5 two or more -ing forms in one sentence (para 1, sent 1"
           " near: 'Running tests and checking results takes real"
           " time...') -> Convert -ing constructions to main verbs in"
           " separate clauses.")
r = run_repair(fail_json(C2_LINE), C2_DOC)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == C2_DOC,
   "C2: an S5 -ing-chain line never edits the draft (model-residual)",
   f"exit={r.returncode}")
r.td.cleanup()

# ---- D. the humanizer 35 kicker law ----

D1_DOC = ("Status update on the backlog. It is the only open item."
          " Ship it today. The queue moved on the normal schedule.")
D1_WANT = ("Status update on the backlog. The queue moved on the normal"
           " schedule.")
D1_LINE = ("- humanizer 35 aphorism budget: section '(opening)' carries"
           " 3 kicker shapes (budget: at most 1 per section) -> Keep at"
           " most one kicker per section (at most three per piece);"
           " rewrite the extra kickers as plain sentences.")
r = run_repair(fail_json(D1_LINE), D1_DOC)
ck(r.returncode == 0
   and r.out_path.read_text(encoding="utf-8") == D1_WANT,
   "D1: the over-budget section deletes whole kickers from the END"
   " until the named budget holds",
   f"exit={r.returncode} out={r.out_path.read_text(encoding='utf-8')!r}")
r.td.cleanup()

D2_DOC = ("Status update on the backlog. Ship 3 fixes today."
          " The queue moved on the normal schedule.")
D2_LINE = ("- humanizer 35 aphorism budget: section '(opening)' carries"
           " 2 kicker shapes (budget: at most 1 per section) -> Keep at"
           " most one kicker per section (at most three per piece);"
           " rewrite the extra kickers as plain sentences.")
r = run_repair(fail_json(D2_LINE), D2_DOC)
got = r.out_path.read_text(encoding="utf-8")
ck(r.returncode == 0 and "Ship 3 fixes today." in got
   and "Status update on the backlog." not in got,
   "D2: a kicker carrying a number is skipped and left for the model;"
   " the unprotected kicker still deletes (exit 0)",
   f"exit={r.returncode} out={got!r}")
r.td.cleanup()

D3_DOC = ("# A\n\nKicker one here.\n\n# B\n\nKicker two here.\n\n"
          "# C\n\nKicker three here.\n\n# D\n\nKicker four here.")
D3_LINE = ("- humanizer 35 aphorism budget: the piece carries 4 kicker"
           " shapes (budget: at most 3 per piece) -> Keep at most one"
           " kicker per section (at most three per piece); rewrite the"
           " extra kickers as plain sentences.")
r = run_repair(fail_json(D3_LINE), D3_DOC)
got = r.out_path.read_text(encoding="utf-8")
ck(r.returncode == 0 and "Kicker four here." not in got
   and all(k in got for k in ("Kicker one here.", "Kicker two here.",
                              "Kicker three here.")),
   "D3: the piece-total line deletes from the end of the piece (the"
   " last section's kicker)",
   f"exit={r.returncode} out={got!r}")
r.td.cleanup()

D4_DOC = ("# A\n\nAlpha kicker works here. Beta kicker works here."
          " Gamma kicker works here.\n\n# B\n\nKicker two here.\n\n"
          "# C\n\nKicker three here.")
D4_LINES = ("- humanizer 35 aphorism budget: section 'A' carries 3"
            " kicker shapes (budget: at most 1 per section) -> Keep at"
            " most one kicker per section (at most three per piece);"
            " rewrite the extra kickers as plain sentences.",
            "- humanizer 35 aphorism budget: the piece carries 5 kicker"
            " shapes (budget: at most 3 per piece) -> Keep at most one"
            " kicker per section (at most three per piece); rewrite the"
            " extra kickers as plain sentences.")
r = run_repair(fail_json(*D4_LINES), D4_DOC)
ck(r.returncode == 0 and "- cleared:" in r.stdout,
   "D4: the piece-total line already resolved by the section line's"
   " deletions reports cleared",
   f"exit={r.returncode} out={r.stdout[-300:]!r}")
r.td.cleanup()

# ---- E. the S2 paragraph law ----

E_DOC = ("The first sentence opens the section with a short claim."
         " The second sentence carries the supporting evidence for it."
         " The third sentence turns to the next idea in line. The"
         " fourth sentence adds the caveat about timing. The fifth"
         " sentence closes the whole paragraph out cleanly.")
E_LINE = ("- S2 paragraph has 5 sentences (max 3) (para 1 near: 'The"
          " first sentence opens the section with a short claim...')"
          " -> Split the paragraph into one sentence per idea.")
r = run_repair(fail_json(E_LINE), E_DOC)
got = r.out_path.read_text(encoding="utf-8")
ck(r.returncode == 0
   and "evidence for it.\n\nThe third sentence" in got,
   "E1: the S2 break lands at the best-balanced unit boundary (2+3,"
   " leftmost of the tied boundaries)",
   f"exit={r.returncode} out={got!r}")
r.td.cleanup()

# ---- F. the internal re-check law ----

F_S1 = ("The migration moved the storage layer to the new region over"
        " the weekend, and the cutover finished ahead of the schedule"
        " window.")
F_DOC = (F_S1 + " The dashboards stayed quiet. The queue stayed still.")
F_LINE = s1_line(23, F_S1[:40])
r = run_repair(fail_json(F_LINE), F_DOC)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == F_DOC
   and "- residual:" in r.stdout,
   "F1: an S1 split that pushes a 3-sentence paragraph past 3 units is"
   " rejected (the re-check law; exit 3, byte-identical draft)",
   f"exit={r.returncode} out={r.stdout[-300:]!r}")
r.td.cleanup()

# ---- G. the protected-spans law ----

G1_SENT = ("The release notes cover the launch details **note: and the"
           " rollout plan spans the whole quarter with three phases"
           " listed** for the readers.")
G1_LINE = s1_line(23, G1_SENT[:40])
r = run_repair(fail_json(G1_LINE), G1_SENT)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == G1_SENT,
   "G1: a colon boundary inside a bold span dies with the candidate"
   " (protected spans)",
   f"exit={r.returncode}")
r.td.cleanup()

G2_SENT = ("The launch notes **plan " + EM + " including the whole"
           " rollout and the follow-up checks and the risk register"
           " notes** cover everything in depth.")
G2_LINE = s1_line(22, G2_SENT[:40])
r = run_repair(fail_json(G2_LINE), G2_SENT)
ck(r.returncode == 3
   and r.out_path.read_text(encoding="utf-8") == G2_SENT,
   "G2: an em-dash boundary inside a bold span dies with the candidate"
   " (protected spans)",
   f"exit={r.returncode}")
r.td.cleanup()

# ---- H. idempotency ----

with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    rp = rd / "fail.json"
    rp.write_text(json.dumps(fail_json(D1_LINE)), encoding="utf-8")
    dp = rd / "draft.txt"
    dp.write_text(D1_DOC, encoding="utf-8", newline="")
    op1 = rd / "one.txt"
    r1 = subprocess.run([sys.executable, "-I", str(REPAIR), "--report",
                         str(rp), "--draft", str(dp), "--out", str(op1)],
                        capture_output=True, text=True, errors="replace")
    first = op1.read_bytes()
    r2 = subprocess.run([sys.executable, "-I", str(REPAIR), "--report",
                         str(rp), "--draft", str(op1), "--out", str(op1)],
                        capture_output=True, text=True, errors="replace")
    ck(r1.returncode == 0 and r2.returncode == 3
       and op1.read_bytes() == first,
       "H1: repair.py on its own output applies 0 more fixes (exit 3,"
       " byte-identical)",
       f"exit1={r1.returncode} exit2={r2.returncode}")

# ---- I. byte determinism ----

with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    rp = rd / "fail.json"
    rp.write_text(json.dumps(fail_json(D1_LINE)), encoding="utf-8")
    outs = []
    for k in ("a", "b"):
        dp = rd / ("draft_%s.txt" % k)
        dp.write_text(D1_DOC, encoding="utf-8", newline="")
        op = rd / ("out_%s.txt" % k)
        subprocess.run([sys.executable, "-I", str(REPAIR), "--report",
                        str(rp), "--draft", str(dp), "--out", str(op)],
                       capture_output=True, text=True, errors="replace")
        outs.append(op.read_bytes())
    ck(outs[0] == outs[1],
       "I1: two runs on identical inputs write byte-identical copies")

# ---- J. exit codes ----

r = run_repair(None, D1_DOC, report_text="{not json at all")
ck(r.returncode == 2, "J1: a report that is not JSON exits 2",
   f"exit={r.returncode}")
r.td.cleanup()

r = run_repair(None, D1_DOC,
               report_text='{"status": "pass", "hit_count": 0}')
ck(r.returncode == 2, "J2: a report that is not a fail JSON exits 2",
   f"exit={r.returncode}")
r.td.cleanup()

with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    rp = rd / "fail.json"
    rp.write_text(json.dumps(fail_json(D1_LINE)), encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(REPAIR), "--report",
                        str(rp), "--draft", str(rd / "missing.txt")],
                       capture_output=True, text=True, errors="replace")
    ck(r.returncode == 2, "J3: a missing draft exits 2",
       f"exit={r.returncode}")

# ---- K. in-place default vs --out ----

with tempfile.TemporaryDirectory() as td:
    rd = pathlib.Path(td)
    rp = rd / "fail.json"
    rp.write_text(json.dumps(fail_json(D1_LINE)), encoding="utf-8")
    dp = rd / "draft.txt"
    dp.write_text(D1_DOC, encoding="utf-8", newline="")
    r = subprocess.run([sys.executable, "-I", str(REPAIR), "--report",
                        str(rp), "--draft", str(dp)],
                       capture_output=True, text=True, errors="replace")
    ck(r.returncode == 0 and dp.read_text(encoding="utf-8") == D1_WANT,
       "K1: the in-place default overwrites the draft",
       f"exit={r.returncode}")

# ---- L. the unmatchable-shape guard (compliance wave) ----

BAD_MARKER = ("- battery marker word (L10-1) ignite (para 1, sent 1 near:"
              " 'ignite the tapestry') -> Delete the marker word; the"
              " sentence stays grammatical without it.")
r = run_repair(fail_json(BAD_MARKER), "Please ignite the tapestry today.")
ck(r.returncode == 3 and "- residual:" in r.stdout and "- fixed:" not in r.stdout,
   "L1: a malformed marker line routes to residual, no traceback",
   f"exit={r.returncode} err={r.stderr[-200:]!r} out={r.stdout[-200:]!r}")
ck(r.out_path.read_text(encoding="utf-8") == "Please ignite the tapestry today.",
   "L1b: the guard leaves the draft byte-identical",
   repr(r.out_path.read_text(encoding="utf-8")))
r.td.cleanup()

print(f"\ndeterministic mechanical repair contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
