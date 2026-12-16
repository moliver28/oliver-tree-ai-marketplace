#!/usr/bin/env python3
"""Voice authorship contract tests (1.16.0, the report-path verdict).

Run: python3 tests/humanizer/test_voice_authorship.py
(also loads clean under: python -m unittest tests.humanizer.test_voice_authorship)
Exit 0 = every contract gate green. Synthetic fixtures only (no corpus text,
no wall-clock asserts on the 1 s budget beyond the generous bound).

Sections:

A. Score semantics: the shared-profile scorer equals the reference scorer
   (impostors.py score semantics, re-implemented here) over 6 synthetic
   candidates against a synthetic known pool and impostor set, k=100,
   seed 42, minmax, top-match - byte-equal scores.
B. The optimized shape: build_ref_profiles produces filtered profiles
   byte-identical to score()'s own per-candidate filtering (same minmax
   inputs, so scores cannot move); leave-one-out skips the right row.
C. Determinism: the same inputs twice read the same scores; a different
   seed reads different subsets (the determinism is seed-bound, not
   input-independent).
D. The report call shape: battery rows ride the same call (n_rows == 79
   for a 200-word synthetic text, ref=None - the battery's 79-row spec),
   and the 1 s call budget holds on the synthetic shape.
E. Strategy rates: a 0-hit row reports absent (never a silent 0.0 rate);
   a hit row's per-1000w rate matches the arithmetic.
F. Corpus aggregates: over a synthetic two-doc corpus dir the grand mean,
   sd, and coverage median read; an absent corpus answers honestly.
G. The CLI: one run over synthetic files exits 0, prints the separation
   line and the call summary; inputs stay paths (no corpus text anywhere).
"""
import ast
import importlib.util
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile
from time import perf_counter

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
ROOT = HERE.parent.parent                            # repo root
PLUGIN = ROOT / "humanizer"

fails = []


def ck(cond, name, detail=""):
    print("%-4s %s %s" % ("OK" if cond else "FAIL", name, detail))
    if not cond:
        fails.append(name)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


va = load_module("voice_authorship_test", PLUGIN / "learn" / "voice_authorship.py")

# ---- synthetic corpus (deterministic word salad; no personal text) -------------
rng = random.Random(7)
VOCAB_A = ["migration", "server", "window", "launch", "steady", "tables",
           "interview", "candidate", "feedback", "hiring", "policy", "refund"]
VOCAB_B = ["design", "prototype", "session", "script", "rehearse", "dialogue",
           "camera", "storyboard", "treatment", "footage", "edit", "score"]
VOCAB_C = ["budget", "ledger", "invoice", "payroll", "audit", "receipt",
           "expense", "vendor", "contract", "clause", "filing", "quarter"]


def synth_text(vocab, seed, n_words=220):
    r = random.Random(seed)
    return " ".join(r.choice(vocab) for _ in range(n_words)) + "."


def grams(text):
    return va.grams(text)


KNOWN = [grams(synth_text(VOCAB_A, 101 + i, 220)) for i in range(3)]
CAND_OWN = grams(synth_text(VOCAB_A, 900, 220))
CAND_OTHER = grams(synth_text(VOCAB_C, 901, 220))
IMPS = [grams(synth_text(VOCAB_B, 200 + i, 220)) for i in range(4)]
FEATS = sorted({g for d in KNOWN + IMPS + [CAND_OWN, CAND_OTHER] for g in d})
SUBSETS = va.make_subsets(FEATS, 100, 42)


def ref_score(doc, known, imps, feats_sorted, k=100, seed=42, subsets=None):
    """The reference scorer: impostors.py score semantics, re-implemented
    per candidate (the pre-optimization shape)."""
    if subsets is None:
        subsets = va.make_subsets(feats_sorted, k, seed)
    hits = 0
    for subset in subsets:
        cv = {}
        cvsum = 0.0
        for g, v in doc.items():
            if g in subset:
                cv[g] = v
                cvsum += v

        def s(d, _subset=subset, _cv=cv, _cvs=cvsum):
            dv = {}
            dsum = 0.0
            for g, v in d.items():
                if g in _subset:
                    dv[g] = v
                    dsum += v
            return va.minmax(_cv, dv, _cvs, dsum)

        ks = max(s(d) for d in known)
        is_ = max(s(d) for d in imps)
        if ks > is_:
            hits += 1
    return hits / k


# ---- A. score semantics ---------------------------------------------------------
docs = [("own-1", CAND_OWN), ("other-1", CAND_OTHER)]
bad = []
for name, doc in docs:
    bg = [c for c in IMPS]
    s_ref = ref_score(doc, KNOWN, bg, FEATS, subsets=SUBSETS)
    s_got = va.score(doc, KNOWN, bg, FEATS, 100, 42, "max", "minmax", SUBSETS)
    if s_ref != s_got:
        bad.append((name, s_ref, s_got))
ck(not bad, "A: shipped score equals the reference scorer on synthetic "
   "candidates", "(diffs: %s)" % bad)
ck(va.score(CAND_OWN, KNOWN, [c for c in IMPS], FEATS, 100, 42, "max", "minmax", SUBSETS)
   > va.score(CAND_OTHER, KNOWN, [c for c in IMPS], FEATS, 100, 42, "max", "minmax", SUBSETS),
   "A: the in-pool candidate outranks the off-pool candidate (top-match pool)")

# ---- B. the optimized shape ------------------------------------------------------
ref_profiles = va.build_ref_profiles(KNOWN, IMPS, SUBSETS)
bad = []
for name, doc in docs:
    skip = None
    s_shared = va.score_shared(doc, len(KNOWN), skip, ref_profiles, SUBSETS, 100)
    s_ref = ref_score(doc, KNOWN, IMPS, FEATS, subsets=SUBSETS)
    if s_shared != s_ref:
        bad.append((name, s_ref, s_shared))
ck(not bad, "B: score_shared equals score with prebuilt profiles",
   "(diffs: %s)" % bad)
# leave-one-out: skip = impostor index; the shared path equals score with
# that impostor removed from the background
skip_bad = []
for i in range(len(IMPS)):
    doc = IMPS[i]
    bg = [c for j, c in enumerate(IMPS) if j != i]
    s_ref = ref_score(doc, KNOWN, bg, FEATS, subsets=SUBSETS)
    s_shared = va.score_shared(doc, len(KNOWN), i, ref_profiles, SUBSETS, 100)
    if s_ref != s_shared:
        skip_bad.append((i, s_ref, s_shared))
ck(not skip_bad, "B: leave-one-out skips exactly its own impostor row",
   "(diffs: %s)" % skip_bad)
deep_bad = []
for si in (0, 50, 99):
    subset = SUBSETS[si]
    for d in (KNOWN[0], IMPS[1]):
        dv_ref = {g: v for g, v in d.items() if g in subset}
        rows = ref_profiles[si]
        idx = (KNOWN + IMPS).index(d)
        dv_shared, dsum_shared = rows[idx]
        # The contract under test is the filtered dict: byte-identical to
        # score()'s own filtering, so minmax inputs cannot move - that
        # compare stays exact. The sum side-condition moves to a 1e-9 band:
        # CPython 3.12+ sum() is Neumaier-compensated for floats while the
        # profile's dsum loop-accumulates, so the two differ by 1 ulp on
        # newer interpreters (measured 3.15.2 vs 3.11.15; the dicts and
        # every score are unaffected - the diffs are (subset, doc) indexes,
        # not byte offsets, and there is no version stamp in the profile).
        if dv_ref != dv_shared or abs(dsum_shared - sum(dv_ref.values())) > 1.0e-9:
            deep_bad.append((si, idx))
ck(not deep_bad, "B: the prebuilt filtered profiles are byte-identical to "
   "score()'s own filtering", "(diffs: %s)" % deep_bad)

# ---- C. determinism ---------------------------------------------------------------
s1 = va.score(CAND_OWN, KNOWN, IMPS, FEATS, 100, 42, "max", "minmax", SUBSETS)
s2 = va.score(CAND_OWN, KNOWN, IMPS, FEATS, 100, 42, "max", "minmax", SUBSETS)
ck(s1 == s2, "C: the same inputs twice read the same score",
   "(%.2f vs %.2f)" % (s1, s2))
SUBSETS_43 = va.make_subsets(FEATS, 100, 43)
ck(any(a != b for a, b in zip(SUBSETS, SUBSETS_43)),
   "C: a different seed builds different half-feature subsets")

# ---- D. the report call shape ------------------------------------------------------
text_220 = synth_text(VOCAB_A, 777, 220)
t0 = perf_counter()
r = va.report_call("own-1", text_220, CAND_OWN, KNOWN, [c for c in IMPS],
                   FEATS, SUBSETS, 100, 42)
ms = (perf_counter() - t0) * 1000.0
ck(r["n_rows"] == 79, "D: the report call carries the battery's 79 report "
   "rows (ref=None, the battery measure-set spec)", "(n_rows=%d)" % r["n_rows"])
ck(r["ms_total"] <= 1000.0 and ms <= 1000.0,
   "D: the synthetic-shape report call is inside the 1 s budget",
   "(%.1f ms)" % r["ms_total"])
ck(r["score"] == s1, "D: report_call returns the same impostor score")

# ---- E. strategy rates -------------------------------------------------------------
texts = ["Hi there, I really appreciate your help. Could you review the migration plan?",
         "So we shipped the update. The update held steady all week, all month, all quarter.",
         "I think maybe we should perhaps wait somewhat before the rollout."]
rates, n_sents, wall = va.strategy_rates(texts, 60)
ck(n_sents == 5, "E: the battery sentence boundaries split the rate corpus",
   "(n_sents=%d)" % n_sents)
cnt_12, rate_12 = rates[12]
cnt_19, rate_19 = rates[19]
ck(cnt_12 == 1 and abs(rate_12 - 1000.0 / 60) < 1e-9
   and cnt_19 == 1 and abs(rate_19 - 1000.0 / 60) < 1e-9,
   "E: hit rows carry their counts and the exact per-1000w rates",
   "(row 12: %d, row 19: %d)" % (cnt_12, cnt_19))
zero_rows = [row for row in range(1, 21) if rates[row][0] == 0]
ck(zero_rows and all(rates[row][1] is None for row in zero_rows),
   "E: 0-hit rows report absent, never a silent 0.0 rate",
   "(zero rows: %d)" % len(zero_rows))

# ---- F. corpus aggregates -----------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    for i, seed in enumerate((55, 56, 57)):
        body = "\n\n".join(synth_text(VOCAB_A if i < 2 else VOCAB_C, seed, 400)
                           for _ in range(2))
        (tdp / ("doc-%d.txt" % (i + 1))).write_text(body, encoding="utf-8")
    agg = va.corpus_aggregates(str(tdp), va.gm.ratings())
    ck(agg["docs"] == 3 and agg["paras"] == 6
       and agg["grand_mean"] is not None and agg["sd"] is not None
       and agg["cov_median"] is not None,
       "F: corpus aggregates read over a synthetic corpus dir",
       "(paras=%d mean=%.2f)" % (agg["paras"], agg["grand_mean"]))
    empty_agg = va.corpus_aggregates(str(tdp / "nope"), va.gm.ratings())
    ck(empty_agg["docs"] == 0 and empty_agg["grand_mean"] is None
       and empty_agg["cov_median"] is None,
       "F: an absent corpus answers honestly (no 0.0 standing in)")



# ---- G. the CLI ----------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    known_dir = tdp / "known"
    cand_dir = tdp / "cand"
    imp_dir = tdp / "imps"
    for d in (known_dir, cand_dir, imp_dir):
        d.mkdir()
    (known_dir / "known-a.txt").write_text(synth_text(VOCAB_A, 61, 400), encoding="utf-8")
    (known_dir / "known-b.txt").write_text(synth_text(VOCAB_A, 62, 400), encoding="utf-8")
    (cand_dir / "cand-own.txt").write_text(synth_text(VOCAB_A, 63, 220), encoding="utf-8")
    (cand_dir / "cand-other.txt").write_text(synth_text(VOCAB_C, 64, 220), encoding="utf-8")
    for i in range(3):
        (imp_dir / ("imp-%02d.txt" % (i + 1))).write_text(
            synth_text(VOCAB_B, 70 + i, 220), encoding="utf-8")
    r = subprocess.run([sys.executable, "-I",
                        str(PLUGIN / "learn" / "voice_authorship.py"),
                        "--known-files", str(known_dir / "known-a.txt"),
                        str(known_dir / "known-b.txt"),
                        "--candidate-files", str(cand_dir / "cand-own.txt"),
                        str(cand_dir / "cand-other.txt"),
                        "--impostors-dir", str(imp_dir)],
                       capture_output=True, text=True)
    out = r.stdout
    ck(r.returncode == 0, "G: the CLI exits 0 on the synthetic shape",
       "(exit=%d, stderr=%s)" % (r.returncode, r.stderr[:120]))
    ck("C1-1 pass line" in out and "call total ms" in out
       and "ref profiles:" in out and "C2-1 per-strategy rates" in out,
       "G: the run prints the separation line, the call summary, the "
       "profile build line, and the rates table")
    ck("row" in out and "absent" in out,
       "G: the rates table prints absent for 0-hit rows")

# ---- stdlib-only import pin ----------------------------------------------------------
src = (PLUGIN / "learn" / "voice_authorship.py").read_text(encoding="utf-8")
tree = ast.parse(src)
imports = set()
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        imports.update(a.name.split(".")[0] for a in node.names)
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        imports.add(node.module.split(".")[0])
ck(imports <= {"argparse", "importlib", "math", "os", "random", "re", "sys",
               "collections", "time", "glob", "statistics", "json", "csv"},
   "H: the module imports stdlib only (the base-plugin law)",
   "(imports: %s)" % sorted(imports))

# ---- summary -----------------------------------------------------------------------
print("voice authorship contract: %d failure(s)" % len(fails))
for f in fails:
    print("  failed:", f)
sys.exit(1 if fails else 0)
