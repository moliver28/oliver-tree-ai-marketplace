#!/usr/bin/env python3
"""Long-form wave contract tests (1.15.0: detector precision, family
interleave, mass-aware revise cap, repair-all-named law).

Run: python3 tests/humanizer/test_long_form.py
(also loads clean under: python -m unittest tests.humanizer.test_long_form)
Exit 0 = every contract gate green.

Evidence base: the 2026-12-06 long-form diagnosis (L1/L2 10/10 but L3 1/10,
L4 0/10 at 1.14.0; raw L3/L4 mass 468 with 40 of 66 visible S5 tokens
noun/function-word uses, 5 of 60 named S3 tails not participles, 16 of 20
drafts raw > 2 x 7 named lines, and the humanizer-35 + battery-marker
families past line 7 on every L4 pass).

Sections:

A. S5 counts present participles only (the S5_NON_PARTICIPLES blocklist)
   1. ceiling/morning/during noun/function-word uses do not count; a
      real participle pair still fires exactly one S5 line.
   2. A sentence whose every -ing token is blocklisted never fires S5.
B. S3 skips non-participle tails (S3_NON_PARTICIPLES)
   1. 'is when' / 'is open' / 'was fifteen' no longer fire; a real
      passive ('was signed') still fires.
   2. The one-hit-per-sentence-per-family break law holds (two passive
      shapes in one sentence still emit one line, the first emitted).
C. the family interleave (_weave)
   1. Determinism: identical input gives an identical weave.
   2. Every family with mass >= 1 has at least one line in the weave.
   3. When every hit belongs to one family the weave equals insertion
      order exactly.
   4. Distinct-family input at or under the cap weaves to insertion
      order; within-family relative order survives the weave.
   5. Starvation proof: STE mass > 7 plus one tail-family hit names the
      tail family inside the cap (hits[:7] never did).
D. the gate end to end (family starvation on a real fail row)
   1. A draft with 8 over-long sentences + one battery marker word
      names the marker line inside the reported 7 (the interleave),
      while `hit_count` = 9 and `family_counts` stay untruncated
      (AM-12 unchanged).
E. the mass-aware revise cap (issue #164, 1.15.0)
   1. computed_cap: h=40 -> 6, h=15 -> 4, h=7 -> 2, h=1 -> 2.
   2. --start arms cap = CAP_DEFAULT (state {cap: 2, used: 0};
      "0 of 2 revisions used").
   3. A h=40 fail row grants up to 6 ("1 of 6"); a following h=1 row
      keeps cap 6 (monotone: "2 of 6", never "2 of 2").
   4. The stop report prints the real cap ("6 of 6 revisions used").
   5. load_state clamps used <= cap ({"cap": 4, "used": 9} reads 4 of 4).
   6. load_state validates cap (cap 0 = one stderr note, fresh loop).
   7. Exit codes unchanged: 0 grants one revision, 3 = stop report.
F. the repair-all-named law (docs + ranker text, no logic change)
   1. SKILL.md carries the repair-every-gate-named-line law (rank
      order, one targeted pass) and the interleave leftovers law.
   2. repair_rank.py carries the new docstring + summary phrases; the
      old "Repair rank 1 only" phrase is gone.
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
REPO_ROOT = HERE.parent.parent                      # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"                # humanizer/
GATE = PLUGIN_DIR / "hooks" / "gate.py"
REVISE = PLUGIN_DIR / "hooks" / "revise.py"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
RANKER = PLUGIN_DIR / "learn" / "repair_rank.py"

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


gate = load_module("long_form_gate", GATE)
revise = load_module("long_form_revise", REVISE)


def gate_env(tdp):
    """Hermetic gate env (the test_gate_modes conventions)."""
    env = {**os.environ, "HERMES_HOME": str(tdp), "VOICE_GATE_VECTOR": "off",
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    env.pop("VOICE_GATE_MODE", None)
    env.pop("VOICE_GATE_EXCEPTIONS", None)
    return env


def run_gate(text, tdp):
    return subprocess.run([sys.executable, "-I", str(GATE)], input=text,
                          capture_output=True, text=True, errors="replace",
                          env=gate_env(tdp))


def run_revise(args, tdp, stdin_text=None):
    env = {**os.environ, "HERMES_HOME": str(tdp),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    env.pop("VOICE_GATE_MODE", None)
    return subprocess.run([sys.executable, "-I", str(REVISE)] + args,
                          input=stdin_text, capture_output=True, text=True,
                          errors="replace", env=env)


def fail_json(h):
    """A minimal gate fail row with hit_count h (the cap law's input)."""
    return json.dumps({"status": "fail", "surface": "public",
                       "hit_count": h,
                       "instruction": "REPAIR, DO NOT REWRITE.\n- fix one",
                       "findings": []})


# A. S5 counts present participles only -------------------------------------------
S5_NOUNS = ("The ceiling fan hums in the morning during the booking window "
            "while the heating crew waits.")
S5_MIXED = ("The ceiling fan hums in the morning during the week while the "
            "crew is running late and facing the deadline.")
r = gate.ste_hits(S5_MIXED)
s5 = [h for h in r if h.startswith("S5 ")]
ck(len(s5) == 1,
   "S5: blocklisted nouns/function words do not count; one real participle "
   "pair fires exactly one S5 line",
   repr(s5))
r2 = gate.ste_hits(S5_NOUNS)
ck(not [h for h in r2 if h.startswith("S5 ")],
   "S5: a sentence whose every -ing token is blocklisted never fires",
   repr([h for h in r2 if h.startswith("S5 ")]))
ck(isinstance(gate.S5_NON_PARTICIPLES, frozenset)
   and len(gate.S5_NON_PARTICIPLES) == 21
   and {"ceiling", "morning", "during", "shipping", "listening"} \
       <= set(gate.S5_NON_PARTICIPLES),
   "S5: the blocklist is the shipped 21-token frozenset")

# B. S3 skips non-participle tails -------------------------------------------------
cases = [("The answer is when the market settles.", False),
         ("The corner store is open all night.", False),
         ("The limit was fifteen minutes.", False),
         ("The form was signed yesterday.", True)]
for text, want in cases:
    hits = [h for h in gate.ste_hits(text) if h.startswith("S3 ")]
    ck(bool(hits) == want,
       f"S3: {text.split()[0:3]!r}... fires={want} (S3_NON_PARTICIPLES tail "
       f"skip)", repr(hits))
double = ("The form was signed and the permit was filed the same day.")
hits = [h for h in gate.ste_hits(double) if h.startswith("S3 ")]
ck(len(hits) == 1,
   "S3: the one-hit-per-sentence-per-family break law holds (two passive "
   "shapes, one line, the first emitted)", repr(hits))
ck(isinstance(gate.S3_NON_PARTICIPLES, frozenset)
   and sorted(gate.S3_NON_PARTICIPLES) == sorted(
       "often open seven ten eleven thirteen fourteen fifteen sixteen "
       "seventeen eighteen nineteen when then".split()),
   "S3: the blocklist is the shipped 14-token frozenset")

# C. the family interleave (_weave) ------------------------------------------------
CAP = gate.MAX_PATTERNS
ck(CAP == 7, "weave: the cap stays MAX_PATTERNS = 7")


def s1(i):
    return f"S1 sentence over 20 words ({21 + i}) (para 1, sent {i + 1} near: 'filler...')"


h35 = ("humanizer 35 aphorism budget: section '(opening)' carries 4 kicker "
       "shapes (budget: at most 1 per section)")
w1 = gate._weave([s1(i) for i in range(8)] + [h35], CAP)
w2 = gate._weave([s1(i) for i in range(8)] + [h35], CAP)
ck(w1 == w2, "weave: determinism (identical input, identical weave)")
ck(len(w1) == CAP, "weave: the cap bounds the weave", str(len(w1)))
fams = [gate._family_of(h) for h in w1]
ck("battery marker" not in set(fams) and "humanizer 35" in set(fams),
   "weave: the tail family (humanizer 35) is named inside the cap "
   "(hits[:7] never named it)", repr(sorted(set(fams))))
ck(w1[1] == h35,
   "weave: the tail family's line lands in round 0 (position 2 overall)")
one = [s1(i) for i in range(5)]
ck(gate._weave(one, CAP) == one,
   "weave: one-family input weaves to insertion order exactly")
distinct = [s1(0),
            "S2 paragraph has 4 sentences (max 3) (para 1 near: 'x...')",
            "S3 passive voice (para 1, sent 1 near: '...was signed...') [fix: x]",
            h35]
ck(gate._weave(distinct, CAP) == distinct,
   "weave: distinct-family input at or under the cap reads insertion order")
interleaved = [s1(0), s1(1),
               "S2 paragraph has 4 sentences (max 3) (para 1 near: 'x...')"]
w3 = gate._weave(interleaved, CAP)
ck([h for h in w3 if h.startswith("S1 ")] == interleaved[:2],
   "weave: within-family relative order survives the weave", repr(w3))
fams3 = [gate._family_of(h) for h in w3]
ck(fams3[0] == "S1" and fams3[1] == "S2" and fams3[2] == "S1",
   "weave: rounds emit one hit per family, families in first-appearance "
   "order", repr(fams3))
ck(gate._weave([], CAP) == [] and gate._weave(one, 0) == [],
   "weave: empty input and a zero cap answer empty")

# D. the gate end to end ------------------------------------------------------------
def long_sent(n, marker=False):
    body = (f"The delivery team mapped every warehouse stop for the {n} "
            "route last quarter and printed the whole plan before the first "
            "driver arrived at the depot gate")
    if marker:
        body += " and watched the schedule unravel"
    return body + "."


PARAS = [" ".join([long_sent("north"), long_sent("south"), long_sent("east")]),
         " ".join([long_sent("west"), long_sent("central"),
                   long_sent("coastal")]),
         " ".join([long_sent("mountain", marker=True), long_sent("lakeside")])]
DRAFT = "\n\n".join(PARAS)
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    rg = run_gate(DRAFT, tdp)
    try:
        j = json.loads(rg.stdout)
    except Exception as e:
        j = {}
        ck(False, "gate end to end: fail JSON parses", repr(e))
    fc = j.get("family_counts", {})
    ck(rg.returncode == 4 and j.get("status") == "fail"
       and fc.get("S1") == 8 and fc.get("battery marker") == 1
       and j.get("hit_count") == 9,
       "gate end to end: 8 S1 sentences + 1 battery marker; the untruncated "
       "counts ride beside the budget (AM-12)",
       repr((rg.returncode, fc, j.get("hit_count"))))
    lines = [ln for ln in j.get("instruction", "").splitlines()
             if ln.startswith("- ")]
    ck(len(lines) == 7,
       "gate end to end: the reported line count stays MAX_PATTERNS = 7",
       str(len(lines)))
    ck(any("battery marker" in ln for ln in lines),
       "gate end to end: the battery-marker line IS named inside the "
       "reported 7 (the interleave; hits[:7] starved it)",
       repr(lines[:2]))
    ck(sum(1 for ln in lines if ln.startswith("- S1 ")) == 6,
       "gate end to end: the STE family keeps its round-by-round share",
       repr([ln[:12] for ln in lines]))

# E. the mass-aware revise cap -------------------------------------------------------
cc = revise.computed_cap
ck(cc(40) == 6 and cc(15) == 4 and cc(7) == 2 and cc(1) == 2,
   "cap law: computed_cap h=40 -> 6, h=15 -> 4, h=7 -> 2, h=1 -> 2",
   repr((cc(40), cc(15), cc(7), cc(1))))
ck(revise.CAP_DEFAULT == 2 and revise.CAP_MAX == 6 and revise.MAX_SHOWN == 7,
   "cap law: CAP_DEFAULT 2 / CAP_MAX 6 / MAX_SHOWN 7 (matches the gate cap)")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r0 = run_revise(["--start"], tdp)
    st = tdp / "learned" / "state" / "revise-loop.json"
    try:
        st_json = json.loads(st.read_text(encoding="utf-8"))
    except Exception:
        st_json = {}
    ck(r0.returncode == 0
       and r0.stdout.strip() == "revise: loop armed (0 of 2 revisions used)"
       and st_json == {"cap": 2, "used": 0},
       "cap law: --start arms cap = CAP_DEFAULT and writes the state",
       repr((r0.stdout.strip(), st_json)))
    r1 = run_revise(["--next"], tdp, fail_json(40))
    ck(r1.returncode == 0
       and r1.stdout.startswith("revise: 1 of 6 revisions used"),
       "cap law: a h=40 fail row raises the run cap to 6 (the line says "
       "1 of 6)", repr(r1.stdout.strip()))
    r2 = run_revise(["--next"], tdp, fail_json(1))
    ck(r2.returncode == 0
       and r2.stdout.startswith("revise: 2 of 6 revisions used"),
       "cap law: monotone - a lighter row never shrinks the cap (2 of 6, "
       "never 2 of 2)", repr(r2.stdout.strip()))
    rs = run_revise(["--status"], tdp)
    ck(rs.stdout.strip() == "revise: 2 of 6 revisions used",
       "cap law: --status prints the run's real cap", repr(rs.stdout.strip()))
    last = None
    for _ in range(5):
        last = run_revise(["--next"], tdp, fail_json(40))
    ck(last.returncode == 3
       and last.stdout.startswith("STOP: the improve cap is reached "
                                  "(6 of 6 revisions used). 40 findings "
                                  "remain."),
       "cap law: the stop report prints the real cap (6 of 6, exit 3)",
       repr(last.stdout.splitlines()[0] if last.stdout else ""))
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    st = tdp / "learned" / "state" / "revise-loop.json"
    st.parent.mkdir(parents=True)
    st.write_text(json.dumps({"cap": 4, "used": 9}), encoding="utf-8")
    rs = run_revise(["--status"], tdp)
    ck(rs.returncode == 0
       and rs.stdout.strip() == "revise: 4 of 4 revisions used",
       "cap law: load_state clamps used <= cap (9 -> 4)",
       repr(rs.stdout.strip()))
    st.write_text(json.dumps({"cap": 0, "used": 1}), encoding="utf-8")
    rb = run_revise(["--status"], tdp)
    ck(rb.returncode == 0
       and rb.stdout.strip() == "revise: no loop state"
       and rb.stderr.strip() != "",
       "cap law: load_state validates cap (cap 0 = one stderr note, fresh "
       "loop)", repr((rb.stdout.strip(), rb.stderr[:60])))

# F. the repair-all-named law --------------------------------------------------------
skill = SKILL_MD.read_text(encoding="utf-8").replace("\r\n", "\n")
ranker_src = RANKER.read_text(encoding="utf-8").replace("\r\n", "\n")
# The pin below was born stale: "repair EVERY gate-named line in rank order in
# ONE targeted pass" exists only in CHANGELOG.md and this file - SKILL.md has
# never carried it at any commit (git grep). The shipped law surface is the
# wave-5 repair-flow paragraph's residual line, pinned byte-exact below; the
# supersession note holds and stays pinned.
ck("only the residual gate-named lines go to the model under the "
   "repair-all-named law in rank order in ONE targeted pass" in skill
   and "superseded throughput law per the 2026-12-06 long-form iteration "
       "directive" in skill,
   "law: SKILL.md carries the repair-all-named law with the supersession "
   "note")
ck("the lines the gate did not name (beyond the 7)" in skill
   and "the gate's interleave guarantees every family a named line each "
       "pass" in skill,
   "law: SKILL.md carries the interleave leftovers law")
ck("Repair rank 1 only" not in ranker_src
   and "Repair all ranked lines in rank order: " in ranker_src
   and "repairs all ranked" in ranker_src,
   "law: repair_rank.py carries the new docstring + summary phrases")
ast.parse(REVISE.read_text(encoding="utf-8"))
ck(True, "cap: revise.py parses (structure intact)")

print(f"\nlong-form contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
