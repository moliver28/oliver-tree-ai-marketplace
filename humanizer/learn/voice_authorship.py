#!/usr/bin/env python3
"""Report-path authorship verdict: the impostors check + the corpus
measures + the battery rows (one entry point).

C1-1 impostors method (Koppel and Winter 2014, "Determining If Two
Documents Are Written by the Same Author"; paper read in full): space-free
character 4-gram features plus short words (p. 7), document vectors of
relative frequencies; per round a random HALF of the features (p. 10) and
the min-max similarity sum(min)/sum(max) (p. 7). A round hits when the
candidate's TOP known-text match (max over known documents, p. 10 step b)
beats its similarity to EVERY impostor (p. 13 step 2). Score = hits/k,
k=100 (p. 11), seed 42, minmax, top-match pool. The paper's symmetric
second term is out of scope here (the documented reduction). Deterministic
given the seed: every candidate sees the same 100 half-feature samples,
built once per run and shared by all candidates (scores cannot move).

The verified optimized shape: per-subset filtered reference profiles
(known + impostor docs) are built once per run and shared by all
candidates; identical minmax inputs, identical scores, one plain line for
the build cost.

Also wired in the same report call:
  C1-3  corpus aggregates over a corpus dir passed as an argument (one
        per run; grand mean, sd, coverage median)
  C2-1  per-strategy rates over the input set (a 0-hit row prints absent)
  battery report rows via learn/voice_battery.py run() (the repo battery)

Inputs are paths (arguments). No corpus, pool, or post text is read from
or stored in the repo. Budget (owner law): mean and worst report call
inside 1 s in the plugin context; the measured shape runs about 43 ms mean
/ 66 ms worst over the 32-call verification shape. Standard library only.

Usage:
  python3 voice_authorship.py --known-files A.txt B.txt --candidate-files C.txt
         --impostors-dir D [--corpus DIR] [--k 100] [--seed 42]
"""
import argparse
import importlib.util
import math
import os
import random
import re
import sys
from collections import Counter
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))          # humanizer/learn/

_gm_spec = importlib.util.spec_from_file_location(
    "gate_measures_mod", os.path.join(HERE, os.pardir, "hooks", "gate_measures.py"))
gm = importlib.util.module_from_spec(_gm_spec)
_gm_spec.loader.exec_module(gm)

_vb_spec = importlib.util.spec_from_file_location(
    "voice_battery_mod", os.path.join(HERE, "voice_battery.py"))
VB = importlib.util.module_from_spec(_vb_spec)
_vb_spec.loader.exec_module(VB)

WS = re.compile(r"\s+")

REPORT_BUDGET_MS = 1000.0


def grams(text, n=4):
    """Space-free character 4-grams plus whole words of <= 4 characters,
    as relative frequencies (Koppel-Winter 2014 p. 7)."""
    feats = Counter()
    for tok in WS.split(text.lower()):
        if len(tok) <= n:
            feats[tok] += 1
        for i in range(len(tok) - n + 1):
            feats[tok[i:i + n]] += 1
    total = sum(feats.values()) or 1
    return {g: c / total for g, c in feats.items()}


def cosine(a, b):
    if not a or not b:
        return 0.0
    if len(b) < len(a):
        a, b = b, a
    dot = sum(v * b.get(g, 0) for g, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def minmax(a, b, a_total=None, b_total=None):
    """Koppel-Winter 2014 p. 7: sum of per-feature minima over sum of
    per-feature maxima. Single pass over the smaller profile; the larger
    profile's unshared mass arrives as its total minus the shared mass.
    Totals must cover exactly the features of the profile they name."""
    if not a or not b:
        return 0.0
    if len(b) < len(a):
        a, b = b, a
        a_total, b_total = b_total, a_total
    if b_total is None:
        b_total = sum(b.values())
    smin = smax = shared = 0.0
    bget = b.get
    for g, v in a.items():
        w = bget(g, 0.0)
        if w:
            shared += w
            if v < w:
                smin += v
                smax += w
            else:
                smin += w
                smax += v
        else:
            smax += v
    smax += b_total - shared
    return smin / smax if smax else 0.0


def make_subsets(feats_sorted, k, seed):
    rng = random.Random(seed)
    half = max(len(feats_sorted) // 2, 1)
    return [frozenset(rng.sample(feats_sorted, half)) for _ in range(k)]


def score(doc, known, imps, feats_sorted, k, seed, agg="max", measure="minmax",
          subsets=None):
    """Reference scorer: the candidate against the known pool with the
    impostor background. subsets = precomputed half-feature samples shared
    by every candidate (identical to per-candidate sampling with the same
    seed)."""
    if subsets is None:
        subsets = make_subsets(feats_sorted, k, seed)
    hits = 0
    for subset in subsets:
        cv = {}
        cvsum = 0.0
        for g, v in doc.items():
            if g in subset:
                cv[g] = v
                cvsum += v

        def s(d, _subset=subset, _cv=cv, _cvs=cvsum):
            """Filter d to the subset and sum the filtered profile in the
            same pass (the total must cover only subset features)."""
            dv = {}
            dsum = 0.0
            for g, v in d.items():
                if g in _subset:
                    dv[g] = v
                    dsum += v
            return minmax(_cv, dv, _cvs, dsum) if measure == "minmax" else cosine(_cv, dv)

        sims_known = [s(d) for d in known]
        ks = max(sims_known) if agg == "max" else min(sims_known)
        is_ = max(s(d) for d in imps)
        if ks > is_:
            hits += 1
    return hits / k if k else 0.0


def build_ref_profiles(known, imps, subsets):
    """Per-subset filtered (profile, sum) for every known + impostor doc,
    built once per run and shared by all candidates. The filtered dicts
    are byte-identical to the ones score() builds per candidate, so minmax
    inputs and scores cannot move."""
    ref = list(known) + list(imps)
    out = []
    for subset in subsets:
        rows = []
        for d in ref:
            dv = {}
            dsum = 0.0
            for g, v in d.items():
                if g in subset:
                    dv[g] = v
                    dsum += v
            rows.append((dv, dsum))
        out.append(rows)
    return out


def score_shared(doc, n_known, skip, ref_profiles, subsets, k):
    """score() with precomputed reference profiles. skip = index of the
    candidate inside the impostor rows for leave-one-out, else None."""
    hits = 0
    for rows, subset in zip(ref_profiles, subsets):
        cv = {}
        cvsum = 0.0
        for g, v in doc.items():
            if g in subset:
                cv[g] = v
                cvsum += v
        known_rows = rows[:n_known]
        if skip is None:
            imp_rows = rows[n_known:]
        else:
            imp_rows = [rows[i] for i in range(n_known, len(rows))
                        if i != n_known + skip]
        ks = max(minmax(cv, dv, cvsum, dsum) for dv, dsum in known_rows)
        is_ = max(minmax(cv, dv, cvsum, dsum) for dv, dsum in imp_rows)
        if ks > is_:
            hits += 1
    return hits / k if k else 0.0


def chunk_words(text, size, floor):
    """Split into non-overlapping word windows; drop tails below floor."""
    words = WS.sub(" ", text).strip().split(" ")
    out = []
    for i in range(0, len(words), size):
        if len(words[i:i + size]) >= floor:
            out.append((i, " ".join(words[i:i + size])))
    return out


def load_docs(paths, tag):
    return [(os.path.basename(p), grams(open(p, encoding="utf-8").read()))
            for p in paths]


def seg_files(paths, size, floor, kind):
    """kind 'known': files longer than size are segmented, else used whole.
    kind 'candidate': always chunked."""
    docs = []
    for p in paths:
        text = open(p, encoding="utf-8").read()
        words = WS.sub(" ", text).strip().split(" ")
        if kind == "known" and len(words) <= size:
            docs.append(("%s:whole" % os.path.basename(p), grams(text)))
            continue
        for off, chunk in chunk_words(text, size, floor):
            docs.append(("%s:w%d" % (os.path.basename(p), off), grams(chunk)))
    return docs


def corpus_aggregates(corpus_dir, ratings_map, pattern="doc-*.txt"):
    """C1-3 report-side aggregates over one corpus dir (one-time per run;
    paragraphs with >= 15 content words; absent-safe rows)."""
    import glob
    import statistics
    means, covs, paras = [], [], 0
    t0 = perf_counter()
    paths = sorted(glob.glob(os.path.join(corpus_dir, pattern)))
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        paras_list = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
        for para in paras_list:
            n_content, n_hits, mean, cov, _lows = gm.conc_score(para, ratings_map)
            if n_content >= 15:
                paras += 1
                if mean is not None:
                    means.append(mean)
                covs.append(cov)
    wall = (perf_counter() - t0) * 1000.0
    return {"paras": paras,
            "grand_mean": (sum(means) / len(means)) if means else None,
            "sd": statistics.stdev(means) if len(means) > 1 else None,
            "cov_median": (sorted(covs)[len(covs) // 2]) if covs else None,
            "ms": wall, "docs": len(paths)}


def strategy_rates(texts, total_words):
    """C2-1 per-strategy hit counts and per-1000-words rates; a 0-hit row
    reports absent, never a silent 0.0 rate."""
    strat, t0 = Counter(), perf_counter()
    sents = 0
    for text in texts:
        for s in gm.battery_sentences(text):
            sents += 1
            for row in gm.detect2_fast([t.lower() for t in gm.PWORD.findall(s)],
                                       s.lower()):
                strat[row] += 1
    wall = (perf_counter() - t0) * 1000.0
    rates = {}
    for row in range(1, 21):
        cnt = strat.get(row, 0)
        rates[row] = (cnt, None if cnt == 0 else 1000.0 * cnt / max(total_words, 1))
    return rates, sents, wall


def report_call(name, text, doc, known, bg, feats, subsets, k, seed, agg="max",
                measure="minmax", battery=True):
    """One report call: impostor verdict + battery report rows for one
    input. Returns the score, the split wall-clock, and the row count."""
    t0 = perf_counter()
    s = score(doc, known, bg, feats, k, seed, agg, measure, subsets)
    ms_imp = (perf_counter() - t0) * 1000.0
    ms_vb = 0.0
    n_rows = 0
    if battery:
        t1 = perf_counter()
        rows = VB.run(text, ref=None)
        ms_vb = (perf_counter() - t1) * 1000.0
        n_rows = len(rows)
    return {"name": name, "score": s, "ms_imp": ms_imp, "ms_vb": ms_vb,
            "ms_total": ms_imp + ms_vb, "n_rows": n_rows}


def _pctl(vals, q):
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, round(q / 100 * (len(s) - 1))))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--known-files", nargs="+", required=True)
    ap.add_argument("--candidate-files", nargs="+", required=True)
    ap.add_argument("--impostors-dir", help="dir of impostor texts (scored leave-one-out)")
    ap.add_argument("--corpus", help="corpus dir for the C1-3 aggregates (doc-*.txt)")
    ap.add_argument("--k", type=int, default=100)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--segment-words", type=int, default=200)
    ap.add_argument("--chunk-words", type=int, default=200)
    ap.add_argument("--floor-words", type=int, default=100)
    args = ap.parse_args(argv)
    t_main = perf_counter()
    known = seg_files(args.known_files, args.segment_words, args.floor_words, "known")
    cands = seg_files(args.candidate_files, args.chunk_words, args.floor_words, "candidate")
    imps = []
    if args.impostors_dir:
        paths = [os.path.join(args.impostors_dir, f) for f in sorted(os.listdir(args.impostors_dir))
                 if f.endswith(".txt")]
        imps = load_docs(paths, "imp")
        cands += imps
    imp_names = {n for n, _ in imps}
    t0 = perf_counter()
    feats = sorted({g for _, c in known + cands + imps for g in c})
    subsets = make_subsets(feats, args.k, args.seed)
    print("known %d segs, candidates %d, impostors %d, features %d, feats+subsets %.1f ms"
          % (len(known), len(cands), len(imps), len(feats), (perf_counter() - t0) * 1000.0))
    agg = None
    if args.corpus:
        agg = corpus_aggregates(args.corpus, gm.ratings())
        print("C1-3 corpus aggregates: %d docs, %d paras, grand mean %s sd %s, "
              "cov median %s, one-time %.1f ms" % (
                  agg["docs"], agg["paras"], gm.fmt(agg["grand_mean"], "%.2f"),
                  gm.fmt(agg["sd"], "%.2f"),
                  "absent" if agg["cov_median"] is None else "%.1f%%" % agg["cov_median"],
                  agg["ms"]))
    texts_by_name = {}
    for p in args.known_files + args.candidate_files:
        text = open(p, encoding="utf-8").read()
        base = os.path.basename(p)
        words = WS.sub(" ", text).strip().split(" ")
        if p in args.known_files and len(words) <= args.segment_words:
            texts_by_name["%s:whole" % base] = text
        else:
            for off, chunk in chunk_words(text, args.chunk_words, args.floor_words):
                texts_by_name["%s:w%d" % (base, off)] = chunk
    if args.impostors_dir:
        for f in sorted(os.listdir(args.impostors_dir)):
            if f.endswith(".txt"):
                texts_by_name[f] = open(os.path.join(args.impostors_dir, f),
                                        encoding="utf-8").read()
    input_texts = [texts_by_name[n] for n, _ in cands]
    total_words = sum(len(WS.sub(" ", t).strip().split(" ")) for t in input_texts)
    rates, n_sents, ms_rates = strategy_rates(input_texts, total_words)
    print("C2-1 per-strategy rates over the input set (n=%d texts, %d words, "
          "%d sents, %.1f ms):" % (len(input_texts), total_words, n_sents, ms_rates))
    for row in range(1, 21):
        cnt, rate = rates[row]
        print("  row %2d %-18s hits %4d, per-1000w %s" % (
            row, gm.WEIGHTS[row][0], cnt,
            "absent" if rate is None else "%.3f" % rate))
    t0 = perf_counter()
    ref_profiles = build_ref_profiles([c for _, c in known], [c for _, c in imps], subsets)
    print("ref profiles: %d subsets x %d docs, one-time %.1f ms" % (
        len(subsets), len(known) + len(imps), (perf_counter() - t0) * 1000.0))
    imp_idx = {n: i for i, (n, _) in enumerate(imps)}
    results = []
    for name, doc in cands:
        t0 = perf_counter()
        s = score_shared(doc, len(known), imp_idx.get(name), ref_profiles, subsets, args.k)
        ms_imp = (perf_counter() - t0) * 1000.0
        t0 = perf_counter()
        rows = VB.run(texts_by_name[name], ref=None)
        ms_vb = (perf_counter() - t0) * 1000.0
        r = {"name": name, "score": s, "ms_imp": ms_imp, "ms_vb": ms_vb,
             "ms_total": ms_imp + ms_vb, "n_rows": len(rows)}
        results.append(r)
        print("report call %-28s imp %.2f  imp %.1f ms + battery %.1f ms "
              "= %.1f ms (%d rows)" % (name, r["score"], r["ms_imp"],
                                       r["ms_vb"], r["ms_total"], r["n_rows"]))
    own = [r["score"] for r, (n, _) in zip(results, cands) if n not in imp_names]
    imp_s = [r["score"] for r, (n, _) in zip(results, cands) if n in imp_names]
    totals = [r["ms_total"] for r in results]
    print("== report run summary ==")
    print("call total ms: mean %.1f, worst %.1f over %d calls (budget %.0f) -> %s"
          % (sum(totals) / max(len(totals), 1), max(totals), len(totals),
             REPORT_BUDGET_MS,
             "INSIDE" if totals and max(totals) <= REPORT_BUDGET_MS else "OVER"))
    if own and imp_s:
        verdict = "PASS" if min(own) > max(imp_s) else "FAIL"
        print("C1-1 pass line (owner min %.2f > impostor max %.2f): %s"
              % (min(own), max(imp_s), verdict))
    print("whole run wall %.2f s (one-time blocks + %d calls)"
          % (perf_counter() - t_main, len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
