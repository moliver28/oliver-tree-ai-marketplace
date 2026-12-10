#!/usr/bin/env python3
"""Gate measures regression suite (1.16.0): the 16 regression checks of
the phase-4 rerun, ported to run against the plugin code paths.

Run: python3 tests/humanizer/test_gate_measures_regression.py
Exit 0 = every check green (or honestly skipped); 1 = any FAIL.

The checks run against humanizer/hooks/gate_measures.py and
humanizer/learn/voice_authorship.py. Synthetic inputs (the battery fixture,
the 30 fixture drafts, synthetic impostor docs) run everywhere. The
corpus-dependent checks read their corpora only when the environment names
them - each skipped check prints one plain line, never a silent pass:

  VOICE_MEASURES_CORPUS      dir of doc-*.txt (the default-voice corpus)
  VOICE_MEASURES_IMPOSTORS   dir of imp-*.txt (the impostor pool)
  VOICE_MEASURES_LI          LinkedIn corpus root (out/style_kept.csv +
                             raw/luminati/linkedin-posts.csv + raw/tenexperts)

Checks (the phase-4 rerun's 16, verbatim mapping):
  1. detect2_fast == the reference detector (battery + fixtures + LI)
  2. conc_score(memo) == the no-memo reference scorer (same texts)
  3. overlap_fast == the two-pass reference overlap (same texts)
  4. flattened-token MATTR == joined-text MATTR (same texts)
  5. integrated_scan values == the reference-component composition (30
     fixtures; the v1/v2 equality law in its ported form)
  6. 0 label mismatches on the 30 fixtures
  7. worst fixture scan total inside the 20 ms budget
  8. absent pins: under-window drafts absent, at-window present (e02 49
     raw words = 50 lowered tokens)
  9. absent pins: e09 pairs + mattr + drop absent, politeness present
 10. the empty draft reads every value absent
 11. the sd line 37/37 on the conc path (corpus-gated)
 12. the coverage line 32/37 (corpus-gated)
 13. impostors score == score_shared over the 32-call shape (synthetic
     always; the real shape corpus-gated)
 14. the depth-2 battery on detect2_fast (18/20, split, fail, composite)
 15. the C1-1 separation line on the reference scorer (corpus-gated)
 16. the C1-1 separation line on score_shared (corpus-gated)
"""
import csv
import importlib.util
import os
import pathlib
import sys
from time import perf_counter

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
ROOT = HERE.parent.parent                            # repo root
PLUGIN = ROOT / "humanizer"
FIXTURES = HERE / "fixtures"

fails = []
skipped = []


def ck(cond, name, detail=""):
    print("%-4s %s %s" % ("OK" if cond else "FAIL", name, detail))
    if not cond:
        fails.append(name)


def skip(name, why):
    print("SKIP %s (%s)" % (name, why))
    skipped.append(name)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gm = load_module("gm_reg", PLUGIN / "hooks" / "gate_measures.py")
va = load_module("va_reg", PLUGIN / "learn" / "voice_authorship.py")

CORPUS = os.environ.get("VOICE_MEASURES_CORPUS", "").strip()
IMPOSTORS = os.environ.get("VOICE_MEASURES_IMPOSTORS", "").strip()
LI = os.environ.get("VOICE_MEASURES_LI", "").strip()


def eol(s):
    return s.replace("\r\n", "\n").replace("\r", "\n")


def fixture_drafts():
    out = []
    for path in sorted(FIXTURES.glob("li-gate-*.md")):
        did = label = None
        buf = []
        for ln in eol(path.read_text(encoding="utf-8")).splitlines():
            s = ln.strip()
            if s.startswith("## "):
                if did:
                    out.append((did, label, buf))
                parts = s[3:].split()
                did, label, buf = parts[0], parts[1], []
            elif s and not s.startswith("#") and did:
                buf.append(s)
        if did:
            out.append((did, label, buf))
    return out


def battery_fixture():
    out, cur = {}, None
    for ln in eol((FIXTURES / "c-sentences.md").read_text(encoding="utf-8")).splitlines():
        s = ln.strip()
        if s.startswith("## "):
            cur = s[3:]
            out[cur] = []
        elif s and not s.startswith("#") and cur:
            out[cur].append(s)
    return out


import re
REF_WORD = re.compile(r"[a-z0-9']+")


def ref_overlap(sents):
    ctoks = [[t for t in REF_WORD.findall(s.lower())
              if t not in gm.STOP_C3 and len(t) >= 3] for s in sents]
    pairs = []
    for i in range(len(sents) - 1):
        shared = sorted(set(ctoks[i]) & set(ctoks[i + 1]))
        m = min(len(set(ctoks[i])), len(set(ctoks[i + 1])))
        pairs.append((i + 1, i + 2, len(shared) / m if m else 0.0, len(shared)))
    grams = [list(zip(t, t[1:])) for t in ctoks]
    seen = {}
    for si, gl in enumerate(grams):
        for g in set(gl):
            seen.setdefault(g, []).append(si)
    repeats = sum(1 for occ in seen.values() if len(occ) > 1
                  for a in range(len(occ)) for b in range(a + 1, len(occ))
                  if occ[b] > occ[a] + 1)
    return pairs, repeats


def ref_mattr(tokens, win=50):
    if len(tokens) < win:
        return None
    counts = {}
    for t in tokens[:win]:
        counts[t] = counts.get(t, 0) + 1
    total = len(counts)
    for i in range(win, len(tokens)):
        old = tokens[i - win]
        counts[old] -= 1
        if not counts[old]:
            del counts[old]
        new = tokens[i]
        counts[new] = counts.get(new, 0) + 1
        total += len(counts)
    return total / (float(len(tokens) - win + 1) * win)


def ref_conc_score(text, ratings_map):
    toks = [m.group(0).lower() for m in gm.CONC_TOKEN.finditer(text)]
    content = [t for t in toks if len(t) >= 3 and t not in gm.STOP_C1]
    hits, lows = [], []
    for t in content:
        r = gm.conc_lookup(ratings_map, t)
        if r is not None:
            hits.append(r)
            if r < gm.LOW:
                lows.append(t)
    mean = sum(hits) / len(hits) if hits else None
    coverage = 100.0 * len(hits) / len(content) if content else 0.0
    return len(content), len(hits), mean, coverage, lows


def ref_detect2(sent):
    lx = gm.lexicon()
    toks = [t.lower() for t in gm.PWORD.findall(sent)]
    low = sent.lower()
    first = toks[0] if toks else ""
    hits = set()
    if any(t.startswith("thank") for t in toks) or "i appreciate" in low:
        hits.add(1)
    if first in gm.DEFER:
        hits.add(2)
    if first in gm.GREET:
        hits.add(3)
    if lx["POS"].intersection(toks):
        hits.add(4)
    if lx["NEG"].intersection(toks):
        hits.add(5)
    if any(t in gm.APOLOGY for t in toks) or "excuse me" in low or "forgive me" in low:
        hits.add(6)
    if "please" in toks[1:]:
        hits.add(7)
    if first == "please":
        hits.add(8)
    if "by the way" in low:
        hits.add(9)
    if any(t in gm.WH for t in toks[:2]):
        hits.add(10)
    if first in gm.CONJ:
        hits.add(11)
    if "could you" in low or "would you" in low:
        hits.add(12)
    if "can you" in low or "will you" in low:
        hits.add(13)
    if first in gm.P1:
        hits.add(14)
    elif gm.P1.intersection(toks):
        hits.add(16)
    if gm.P1PL.intersection(toks):
        hits.add(15)
    if first in gm.P2:
        hits.add(18)
    elif gm.P2.intersection(toks):
        hits.add(17)
    if lx["hedges_words"].intersection(toks) or any(p in low for p in lx["hedges_phrases"]):
        hits.add(19)
    if gm.FACTUAL.intersection(toks) or "in fact" in low:
        hits.add(20)
    return hits


ratings_map = gm.ratings()
drafts = fixture_drafts()
fx = battery_fixture()

li_texts = None
in_scope = None
if LI:
    kept_path = os.path.join(LI, "out", "style_kept.csv")
    lum = os.path.join(LI, "raw", "luminati", "linkedin-posts.csv")
    ten = os.path.join(LI, "raw", "tenexperts")
    if os.path.isfile(kept_path) and os.path.isdir(ten):
        tests_scripts = os.environ.get("VOICE_MEASURES_LI_READER", "")
        if tests_scripts and os.path.isdir(tests_scripts):
            sys.path.insert(0, tests_scripts)
        try:
            import li_real_run as L  # the screening run's own readers
        except ImportError:
            L = None
        if L is not None:
            with open(kept_path, newline="", encoding="utf-8", errors="replace") as fh:
                kept = {r["id"]: r for r in csv.DictReader(fh)}
            li_texts = L.load_texts(kept, lum, ten)
            in_scope = [i for i in kept
                        if int(kept[i]["n_words"] or 0) >= 50 and i in li_texts]
    if li_texts is None:
        skip("LI equality parts of checks 1-4", "no LinkedIn reader on the path")
        LI = ""

sentence_sets = []
for key, sents in fx.items():
    sentence_sets.append(("battery:" + key, sents))
for did, label, sents in drafts:
    sentence_sets.append(("fixture:" + did, sents))
if in_scope:
    for pid in in_scope:
        sentence_sets.append(("li:" + pid, gm.battery_sentences(li_texts[pid])))

# ---- checks 1-4: component equality over battery + fixtures (+ LI) --------
n_d = bad_d = n_c = bad_c = n_o = bad_o = n_m = bad_m = 0
memo = {}
for tag, sents in sentence_sets:
    for s in sents:
        toks = [t.lower() for t in gm.PWORD.findall(s)]
        if ref_detect2(s) != gm.detect2_fast(toks, s.lower()):
            bad_d += 1
        n_d += 1
    joined = " ".join(sents)
    c1 = ref_conc_score(joined, ratings_map)
    c2 = gm.conc_score(joined, ratings_map, memo)
    if c1 != c2:
        bad_c += 1
    n_c += 1
    sent_toks = [REF_WORD.findall(s.lower()) for s in sents]
    content = [[t for t in toks if t not in gm.STOP_C3 and len(t) >= 3]
               for toks in sent_toks]
    p1, r1 = ref_overlap(sents)
    p2, r2 = gm.overlap_fast(content)
    if p1 != p2 or r1 != r2:
        bad_o += 1
    n_o += 1
    m1 = ref_mattr(REF_WORD.findall(joined.lower()))
    m2 = gm.mattr([t for cl in sent_toks for t in cl])
    if m1 != m2:
        bad_m += 1
    n_m += 1
ck(bad_d == 0, "1: detect2_fast == reference detector (battery+fixtures%s)"
   % ("+LI" if in_scope else ""), "(n=%d)" % n_d)
ck(bad_c == 0, "2: conc_score(memo) == reference scorer",
   "(n=%d)" % n_c)
ck(bad_o == 0, "3: overlap_fast == two-pass reference overlap",
   "(n=%d)" % n_o)
ck(bad_m == 0, "4: flattened-token mattr == joined mattr",
   "(n=%d)" % n_m)

# ---- checks 5-7: the integrated values on the 30 fixtures ------------------
fields = ("pairs", "repeats", "mattr", "drop", "polite", "strat",
          "conc_mean", "conc_cov", "conc_n")
pool_mean = gm.pool_mean()
bad_v = 0
scans = {}
for did, label, sents in drafts:
    r = gm.integrated_scan(sents=sents, tag=label)
    scans[did] = (label, r)
    joined = " ".join(sents)
    sent_toks = [REF_WORD.findall(s.lower()) for s in sents]
    content = [[t for t in toks if t not in gm.STOP_C3 and len(t) >= 3]
               for toks in sent_toks]
    pairs, repeats = ref_overlap(sents)
    comp = {"pairs": pairs if len(sents) >= 2 else None, "repeats": repeats,
            "mattr": ref_mattr([t for cl in sent_toks for t in cl])}
    comp["drop"] = (pool_mean - comp["mattr"]) if comp["mattr"] is not None else None
    scores, strat = [], {}
    for s in sents:
        h = ref_detect2(s)
        scores.append(gm.score2(h))
        for row in h:
            strat[row] = strat.get(row, 0) + 1
    comp["polite"] = (sum(scores) / len(scores)) if scores else None
    comp["strat"] = strat
    nc, nh, cmean, cov, _lows = ref_conc_score(joined, ratings_map)
    comp["conc_mean"] = cmean if nh else None
    comp["conc_cov"] = cov if nc else None
    comp["conc_n"] = (nc, nh)
    if any(r[f] != comp[f] for f in fields):
        bad_v += 1
ck(bad_v == 0, "5: integrated_scan values == reference-component "
   "composition on 30 fixtures", "(diffs=%d)" % bad_v)
mism = sum(1 for did, (label, r) in scans.items()
           if gm.signal(r) != (label == "planted"))
ck(mism == 0, "6: 0 label mismatches on the 30 fixtures", "(n=%d)" % len(scans))
worst = max(r["ms_total"] for _l, r in scans.values())
ck(worst <= 20.0, "7: worst fixture scan total inside the 20 ms budget",
   "(worst %.3f ms)" % worst)

# ---- checks 8-10: the absent pins -------------------------------------------
e01 = scans["e01"][1]
e02 = scans["e02"][1]
e03 = scans["e03"][1]
e09 = scans["e09"][1]
ck(e01["mattr"] is None and e09["mattr"] is None
   and e02["mattr"] is not None and e03["mattr"] is not None,
   "8: under-window absent (e01, e09), at-window present (e02, e03)",
   "(49 raw words = 50 lowered tokens: standalone I counts)")
ck(e09["pairs"] is None and e09["mattr"] is None and e09["drop"] is None
   and e09["polite"] is not None,
   "9: e09 pairs + mattr + drop absent, politeness present")
empty = gm.integrated_scan(text="")
ck(all(empty[f] is None for f in fields if f not in ("conc_n", "strat"))
   and empty["conc_n"] == (0, 0) and empty["strat"] == {},
   "10: the empty draft reads every value absent, no 0.0 stands in")

# ---- checks 11-12: the corpus lines (gated) ---------------------------------
if CORPUS and os.path.isdir(CORPUS):
    import glob
    import statistics
    doc_sd, doc_cov, n_pass = [], [], 0
    memo2 = {}
    for path in sorted(glob.glob(os.path.join(CORPUS, "doc-*.txt"))):
        with open(path, encoding="utf-8") as fh:
            means, covs = [], []
            for para in gm.battery_paragraphs(fh.read()) if hasattr(gm, "battery_paragraphs") \
                    else [p for p in re.split(r"\n\s*\n", fh.read()) if p.strip()]:
                nc, nh, m, cv, _lows = gm.conc_score(para, ratings_map, memo2)
                if nc >= 15:
                    if m is not None:
                        means.append(m)
                    covs.append(cv)
        doc_sd.append(statistics.stdev(means) if len(means) > 1 else 0.0)
        doc_cov.append(100.0 - statistics.mean(covs))
        n_pass += 1
    sd_ok = sum(1 for s in doc_sd if s < 0.5)
    cov_ok = sum(1 for m in doc_cov if m <= 20.0)
    ck(sd_ok == 37 == n_pass, "11: sd line 37/37 on the conc path (max %.2f)"
       % max(doc_sd), "(%d/37)" % sd_ok)
    ck(cov_ok == 32, "12: coverage line 32/37 (miss > 20%)", "(%d/37)" % cov_ok)
else:
    skip("11: sd line 37/37", "VOICE_MEASURES_CORPUS not set")
    skip("12: coverage line 32/37", "VOICE_MEASURES_CORPUS not set")

# ---- checks 13 + 15 + 16: the impostor shape --------------------------------
if CORPUS and IMPOSTORS and os.path.isdir(CORPUS) and os.path.isdir(IMPOSTORS):
    known = va.seg_files([os.path.join(CORPUS, "doc-1.txt"), os.path.join(CORPUS, "doc-2.txt")],
                         200, 100, "known")
    cands = va.seg_files([os.path.join(CORPUS, "doc-3.txt"), os.path.join(CORPUS, "doc-4.txt")],
                         200, 100, "candidate")
    imps = va.load_docs([os.path.join(IMPOSTORS, f)
                         for f in sorted(os.listdir(IMPOSTORS))
                         if f.endswith(".txt") and not f.startswith("manifest")], "imp")
    cands += imps
    imp_idx = {n: i for i, (n, _) in enumerate(imps)}
    feats = sorted({g for _, c in known + cands + imps for g in c})
    subsets = va.make_subsets(feats, 100, 42)
    ref_profiles = va.build_ref_profiles([c for _, c in known],
                                         [c for _, c in imps], subsets)
    n_s = bad_s = 0
    own_v1, imp_v1, own_v2, imp_v2 = [], [], [], []
    t0 = perf_counter()
    for name, doc in cands:
        bg = [c for n, c in imps if n != name]
        s1 = va.score(doc, [c for _, c in known], bg, feats, 100, 42, "max",
                      "minmax", subsets)
        s2 = va.score_shared(doc, len(known), imp_idx.get(name),
                             ref_profiles, subsets, 100)
        if s1 != s2:
            bad_s += 1
        n_s += 1
        if name in imp_idx:
            imp_v1.append(s1)
            imp_v2.append(s2)
        else:
            own_v1.append(s1)
            own_v2.append(s2)
    wall = (perf_counter() - t0) * 1000.0
    ck(bad_s == 0, "13: impostors score == score_shared over the real "
       "32-call shape", "(n=%d)" % n_s)
    ck(min(own_v1) > max(imp_v1), "15: C1-1 separation on the reference "
       "scorer 0.05 > 0.02", "(%.2f > %.2f)" % (min(own_v1), max(imp_v1)))
    ck(min(own_v2) > max(imp_v2), "16: C1-1 separation on score_shared "
       "0.05 > 0.02", "(%.2f > %.2f)" % (min(own_v2), max(imp_v2)))
    print("     32-call shape wall %.1f ms (%.1f ms/call mean)"
          % (wall, wall / max(n_s, 1)))
else:
    skip("13: real-shape score == score_shared",
         "VOICE_MEASURES_CORPUS / VOICE_MEASURES_IMPOSTORS not set")
    skip("15: real-shape separation (reference scorer)", "corpus keys not set")
    skip("16: real-shape separation (score_shared)", "corpus keys not set")

# synthetic-shape score == score_shared always runs (check 13's base)
import random
rng = random.Random(11)
V1 = ["alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"]
V2 = ["nova pulse quantum vector matrix prism beacon cipher gear axle rotor span"]


def synth(seed, vocab, n=180):
    r = random.Random(seed)
    return " ".join(r.choice(vocab[0].split()) for _ in range(n)) + "."


def grams(t):
    return va.grams(t)


K = [grams(synth(101 + i, V1)) for i in range(3)]
I = [grams(synth(201 + i, V2)) for i in range(3)]
C_OWN = grams(synth(301, V1))
C_OTHER = grams(synth(302, V2))
FE = sorted({g for d in K + I + [C_OWN, C_OTHER] for g in d})
SU = va.make_subsets(FE, 100, 42)
RP = va.build_ref_profiles(K, I, SU)
bad_syn = 0
for name, doc in (("own", C_OWN), ("other", C_OTHER)):
    bg = [c for c in I]
    if va.score(doc, K, bg, FE, 100, 42, "max", "minmax", SU) != \
            va.score_shared(doc, len(K), None, RP, SU, 100):
        bad_syn += 1
for i in range(len(I)):
    bg = [c for j, c in enumerate(I) if j != i]
    if va.score(I[i], K, bg, FE, 100, 42, "max", "minmax", SU) != \
            va.score_shared(I[i], len(K), i, RP, SU, 100):
        bad_syn += 1
ck(bad_syn == 0, "13b: score == score_shared on the synthetic shape",
   "(diffs=%d)" % bad_syn)

# ---- check 14: the depth-2 battery on detect2_fast ---------------------------
det = [n for n in range(1, 21)
       if n in gm.detect2_fast([t.lower() for t in gm.PWORD.findall(fx["c%02d" % n][0])],
                               fx["c%02d" % n][0].lower())]
init = gm.detect2_fast([t.lower() for t in gm.PWORD.findall(fx["probe-please-initial"][0])],
                       fx["probe-please-initial"][0].lower())
med = gm.detect2_fast([t.lower() for t in gm.PWORD.findall(fx["probe-please-medial"][0])],
                      fx["probe-please-medial"][0].lower())
split_ok = 8 in init and 7 not in init and 7 in med and 8 not in med
fail_score = gm.score2(gm.detect2_fast([t.lower() for t in gm.PWORD.findall("Please do not remove warnings.")],
                                       "please do not remove warnings."))
comp = fx["probe-polite-composite"]
comp_mean = sum(gm.score2(gm.detect2_fast([t.lower() for t in gm.PWORD.findall(s)], s.lower()))
                for s in comp) / len(comp)
ck(len(det) >= 18 and split_ok and fail_score <= 0 and comp_mean > 0,
   "14: depth-2 battery on detect2_fast (18/20, split, fail, composite)",
   "(rows %d/20, fail %+.2f, composite %+.2f)" % (len(det), fail_score, comp_mean))

# ---- summary -----------------------------------------------------------------
print("gate measures regression: %d failure(s), %d skip(s)"
      % (len(fails), len(skipped)))
for f in fails:
    print("  failed:", f)
sys.exit(1 if fails else 0)
