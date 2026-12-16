#!/usr/bin/env python3
"""Integrated gate measures: the four-scan measure set on the gate path.

One entry point, `integrated_scan`: input is one 20-300-word draft (or a
ready sentence list), output is the full measure set, every value present
or None (None renders "absent" through `fmt`; a silent 0.0 never stands in
for absent):

  C2-1  depth-2 politeness mean + per-strategy hit counts (the released
        Stanford Politeness API cue lexicon, Apache-2.0, Table-3 rows with
        depth-1 printed weights; tokenization is upper-case inclusive
        PWORD - the scan_c_depth2 semantics, kept verbatim)
  C3-4  adjacent-pair content-word overlap shares with raw counts, plus
        the non-adjacent repeated content-bigram count
  C3-5  MATTR-50 of the draft + the paired drop vs the default-voice pool
        mean (the pool mean ships as one aggregate line in the data dir)
  C1-3  concreteness mean + coverage percent (Brysbaert-derived table,
        closed-form morphology pass, per-process memo)

Sentence boundaries: the battery fast core's rule (voice_battery_core):
paragraph split on blank lines; lines split hard; markdown headings and
list items are units, not sentences; prose lines split on sentence enders.
C3-4 and C3-5 share one text-first tokenization per sentence (the verified
v2 shape: mattr tokens are the concatenation; a token never spans a
boundary). C2-1 keeps its own released-lexicon tokenizer; C1-3 keeps the
concreteness TOKEN pass. n_words counts with the lower-case WORD pattern on
the original text (the prototype's display count, kept value-identical).

Budgets (owner law): the four scans together run at or under 20 ms per
draft; measured on the fixture battery (worst draft about 0.6 ms) and the
659-post LinkedIn batch (median about 0.27 ms, p90 about 1.0 ms). The data
tables load once per process as JSON (build-time repack of the released
lexicon and the derived concreteness table; provenance rides in-file and
in data/PROVENANCE.md).

Standard library only. Absent values are None, never a silent 0.0.
"""
import json
import os
import re
from time import perf_counter

_HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(_HERE, os.pardir, "data")

WINDOW = 50
BUDGET_MS = 20.0

# C3-4/C3-5 tokenizer (lower-case only, the audit/gate_scan pattern) and the
# content-word stop list that pair shares with the battery's MATTR line.
WORD = re.compile(r"[a-z0-9']+")
STOP_C3 = frozenset("""a an the and or but if then so of to in on at by for with from as is are was
were be been being am it its this that these those we our us you your i my me he she they them
their theirs has have had do does did not no nor can will would could should shall may might must
than when while after before over under out up down into onto per via each both all any some more
most less least very also just now own same such only about between through during without within
along across behind beyond above below off further once here there what which who whom whose how
why one two three four five six seven eight nine ten get got make made let every""".split())

# C2-1 tokenizer: upper-case inclusive (the released-lexicon scan's semantics).
PWORD = re.compile(r"[A-Za-z0-9']+")

# C1-3 tokenizer + stop list + morphology (the concreteness scorer's rules).
CONC_TOKEN = re.compile(r"[a-z][a-z']+", re.IGNORECASE)
STOP_C1 = frozenset("""
a about after all also an and any are as at be been being but by can could
did do does down during each even every few for from further had has have
having he her here hers him his how i if in into is it its itself just may
me might more most must my no nor not now of off on once only or other our
ours out over own s shall she should so some such t than that the their
theirs them then there these they this those through to too under until up
very was we were what when where which while who whom why will with would
you your yours
""".split())

LOW = 2.5

IRREGULAR = {}
_words = """
went go gone go made make said say knew know known know took take taken take
saw see seen see found find gave give given give told tell came come left
leave felt feel brought bring thought think ran run wrote write written write
meant mean became become grew grow drew draw held hold kept keep began begin
begun begin built build sent send spent spend sat sit stood stand spoke speak
spoken speak broke break broken break chose choose chosen choose drove drive
driven drive ate eat eaten eat fell fall fallen fall won win lost lose met
meet paid pay sold sell children child men man women woman people person
feet foot teeth tooth better good worse bad less little
""".split()
for _i in range(0, len(_words) - 1, 2):
    IRREGULAR[_words[_i]] = _words[_i + 1]

# Battery fast-core sentence boundaries (voice_battery_core patterns, verbatim).
PARA_SPLIT = re.compile(r"\n\s*\n")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")
ITEM_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+(.*)$")

# C2-1 strategy weights (Danescu et al. 2013 Table 3, depth-1 printed weights).
WEIGHTS = {
    1: ("gratitude", 0.87), 2: ("deference", 0.78), 3: ("greeting", 0.43),
    4: ("positive lexicon", 0.12), 5: ("negative lexicon", -0.13),
    6: ("apologizing", 0.36), 7: ("please (medial)", 0.49),
    8: ("please start", -0.30), 9: ("indirect (btw)", 0.63),
    10: ("direct question", -0.27), 11: ("direct start", -0.43),
    12: ("counterfactual modal", 0.47), 13: ("indicative modal", 0.09),
    14: ("1st person start", 0.12), 15: ("1st person pl.", 0.08),
    16: ("1st person", 0.08), 17: ("2nd person", 0.05),
    18: ("2nd person start", -0.30), 19: ("hedges", 0.14),
    20: ("factuality", -0.38),
}

DEFER = frozenset("great good nice interesting cool excellent awesome".split())
GREET = frozenset("hi hello hey".split())
APOLOGY = frozenset("sorry woops oops".split())
P1 = frozenset("i my mine myself".split())
P1PL = frozenset("we our us ourselves".split())
P2 = frozenset("you your yours yourself".split())
WH = frozenset("what why who how".split())
CONJ = frozenset("so then and but or".split())
FACTUAL = frozenset("really actually honestly surely".split())

_LEXICON = None
_CONC = None
_POOL_MEAN = None
_CONC_MEMO = {}


def _data(name):
    return os.path.join(DATA_DIR, name)


def lexicon():
    """The released politeness cue lexicon (build-time JSON repack)."""
    global _LEXICON
    if _LEXICON is None:
        with open(_data("politeness-lexicon.json"), encoding="utf-8") as fh:
            lex = json.load(fh)
        _LEXICON = {
            "hedges_words": frozenset(lex["hedges_words"]),
            "hedges_phrases": lex["hedges_phrases"],
            "POS": frozenset(lex["positive"]),
            "NEG": frozenset(lex["negative"]),
        }
    return _LEXICON


def ratings():
    """The derived concreteness table (parallel arrays -> one dict)."""
    global _CONC
    if _CONC is None:
        with open(_data("concreteness-derived.json"), encoding="utf-8") as fh:
            conc = json.load(fh)
        _CONC = dict(zip(conc["words"], conc["ratings"]))
    return _CONC


def pool_mean():
    """The shipped pool MATTR mean (one aggregate line; absent = None)."""
    global _POOL_MEAN
    if _POOL_MEAN is None:
        try:
            with open(_data("mattr-pool-mean.txt"), encoding="utf-8") as fh:
                _POOL_MEAN = float(fh.readline().split("#")[0].strip())
        except (OSError, ValueError):
            return None
    return _POOL_MEAN


def battery_sentences(text):
    """The battery fast core's sentence traversal (same boundaries, no
    counters): paragraph split on blank lines, hard line boundaries,
    heading and list-item lines are units out of the sentence set, prose
    lines split on sentence enders."""
    out = []
    for p in PARA_SPLIT.split(text):
        p = p.strip()
        if not p:
            continue
        for line in p.split("\n"):
            line = line.strip()
            if not line:
                continue
            if HEADING_RE.match(line) or ITEM_RE.match(line):
                continue
            for s in SENT_SPLIT.split(line):
                if s.strip():
                    out.append(s.strip())
    return out


def detect2_fast(toks, low):
    """The depth-2 politeness detector with tokenization and lower-casing
    done once upstream (toks = lowered PWORD tokens of the sentence,
    low = the sentence lowered). Body mirrors the released-lexicon scan
    line for line; equality with the reference detector is pinned by the
    contract suite on the battery rows, the fixture drafts, and (when the
    corpora key names them) the LinkedIn batch."""
    lx = lexicon()
    first = toks[0] if toks else ""
    hits = set()
    if any(t.startswith("thank") for t in toks) or "i appreciate" in low:
        hits.add(1)
    if first in DEFER:
        hits.add(2)
    if first in GREET:
        hits.add(3)
    if lx["POS"].intersection(toks):
        hits.add(4)
    if lx["NEG"].intersection(toks):
        hits.add(5)
    if any(t in APOLOGY for t in toks) or "excuse me" in low or "forgive me" in low:
        hits.add(6)
    if "please" in toks[1:]:
        hits.add(7)
    if first == "please":
        hits.add(8)
    if "by the way" in low:
        hits.add(9)
    if any(t in WH for t in toks[:2]):
        hits.add(10)
    if first in CONJ:
        hits.add(11)
    if "could you" in low or "would you" in low:
        hits.add(12)
    if "can you" in low or "will you" in low:
        hits.add(13)
    if first in P1:
        hits.add(14)
    elif P1.intersection(toks):
        hits.add(16)
    if P1PL.intersection(toks):
        hits.add(15)
    if first in P2:
        hits.add(18)
    elif P2.intersection(toks):
        hits.add(17)
    if lx["hedges_words"].intersection(toks) or any(p in low for p in lx["hedges_phrases"]):
        hits.add(19)
    if FACTUAL.intersection(toks) or "in fact" in low:
        hits.add(20)
    return hits


def score2(hits):
    return sum(WEIGHTS[h][1] for h in hits)


def _try(ratings_map, cands):
    for c in cands:
        if c and len(c) >= 3 and c in ratings_map:
            return c
    return None


def morph_key(ratings_map, tok):
    """Closed-form morphology pass: irregular map, plurals, past, gerund,
    comparative/superlative (with doubling). Returns the table key or None."""
    if tok in ratings_map:
        return tok
    m = IRREGULAR.get(tok)
    if m is not None and m in ratings_map:
        return m
    hit = None
    if tok.endswith("ies") and len(tok) > 4:
        hit = _try(ratings_map, [tok[:-3] + "y"])
    elif tok.endswith("es"):
        hit = _try(ratings_map, [tok[:-2], tok[:-1]])
    elif tok.endswith("s") and not tok.endswith("ss"):
        hit = _try(ratings_map, [tok[:-1]])
    if hit is None and tok.endswith("ed"):
        stem2 = tok[:-3] if len(tok) >= 4 and tok[-3] == tok[-4] else None
        hit = _try(ratings_map, [tok[:-1], tok[:-2], stem2])
    if hit is None and tok.endswith("ing"):
        double = tok[:-4] if len(tok) >= 5 and tok[-4] == tok[-5] else None
        hit = _try(ratings_map, [tok[:-3] + "e", tok[:-3], double])
    if hit is None and (tok.endswith("er") or tok.endswith("est")):
        big = tok.endswith("est")
        base = tok[:-3] if big else tok[:-2]
        double = tok[:-4] if big and len(tok) >= 5 and tok[-4] == tok[-5] else (
            tok[:-3] if not big and len(tok) >= 4 and tok[-3] == tok[-4] else None)
        iey = base[:-1] + "y" if base.endswith("i") else None
        hit = _try(ratings_map, [base, double, iey])
    return hit


def conc_lookup(ratings_map, tok):
    key = morph_key(ratings_map, tok)
    return None if key is None else ratings_map[key]


def conc_score(text, ratings_map, memo=None):
    """C1-3 with a per-process token->rating memo; TOKEN pass and morphology
    stay the scorer's own. Returns (n_content, n_hits, mean, coverage, lows)."""
    toks = [m.group(0).lower() for m in CONC_TOKEN.finditer(text)]
    content = [t for t in toks if len(t) >= 3 and t not in STOP_C1]
    hits, lows = [], []
    if memo is None:
        memo = {}
    for t in content:
        r = memo.get(t, _MISSING)
        if r is _MISSING:
            r = conc_lookup(ratings_map, t)
            memo[t] = r
        if r is not None:
            hits.append(r)
            if r < LOW:
                lows.append(t)
    mean = sum(hits) / len(hits) if hits else None
    coverage = 100.0 * len(hits) / len(content) if content else 0.0
    return len(content), len(hits), mean, coverage, lows


_MISSING = object()


def overlap_fast(content):
    """C3-4 on precomputed per-sentence content-word lists (the one
    text-first tokenization happens once upstream, shared with C3-5).
    Each sentence's set builds once (the shares reuse it twice)."""
    sets = [set(cl) for cl in content]
    pairs = []
    for i in range(len(content) - 1):
        shared = sorted(sets[i] & sets[i + 1])
        m = min(len(sets[i]), len(sets[i + 1]))
        pairs.append((i + 1, i + 2, len(shared) / m if m else 0.0, len(shared)))
    seen = {}
    for si, cl in enumerate(content):
        for g in set(zip(cl, cl[1:])):
            seen.setdefault(g, []).append(si)
    repeats = sum(1 for occ in seen.values() if len(occ) > 1 for a in range(len(occ))
                  for b in range(a + 1, len(occ)) if occ[b] > occ[a] + 1)
    return pairs, repeats


def mattr(tokens, win=WINDOW):
    """Mean TTR over all sliding window positions; absent (None) below the
    window floor - never a silent 0.0."""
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


def _absent(tag):
    return {"tag": tag, "n_sents": 0, "n_words": 0, "pairs": None,
            "repeats": None, "mattr": None, "drop": None, "polite": None,
            "strat": {}, "conc_mean": None, "conc_cov": None,
            "conc_n": (0, 0), "ms_c34": 0.0, "ms_c35": 0.0,
            "ms_c21": 0.0, "ms_c13": 0.0, "ms_total": 0.0}


def integrated_scan(text=None, sents=None, pool_mean_val=None, ratings_map=None,
                    tag="unknown"):
    """All four measures on one draft. Every value is present or None
    (None renders "absent" and never a silent 0.0). sents wins over text;
    without sents the battery fast core's sentence boundaries split the
    text. pool_mean_val/ratings_map default to the shipped aggregates."""
    if sents is None:
        sents = battery_sentences(text or "")
    sents = [s for s in sents if s.strip()]
    if not sents:
        return _absent(tag)
    if pool_mean_val is None:
        pool_mean_val = pool_mean()
    if ratings_map is None:
        ratings_map = ratings()
    joined = " ".join(sents)
    out = {"tag": tag, "n_sents": len(sents),
           "n_words": len(WORD.findall(joined))}
    t0 = perf_counter()
    sent_toks = [WORD.findall(s.lower()) for s in sents]
    content = [[t for t in toks if t not in STOP_C3 and len(t) >= 3]
               for toks in sent_toks]
    pairs, repeats = overlap_fast(content)
    out["ms_c34"] = (perf_counter() - t0) * 1000.0
    out["pairs"] = pairs if len(sents) >= 2 else None
    out["repeats"] = repeats
    t0 = perf_counter()
    dm = mattr([t for cl in sent_toks for t in cl], WINDOW)
    out["ms_c35"] = (perf_counter() - t0) * 1000.0
    out["mattr"] = dm
    out["drop"] = (pool_mean_val - dm) if (pool_mean_val is not None and dm is not None) else None
    t0 = perf_counter()
    scores, hits = [], {}
    for s in sents:
        h = detect2_fast([t.lower() for t in PWORD.findall(s)], s.lower())
        scores.append(score2(h))
        for row in h:
            hits[row] = hits.get(row, 0) + 1
    out["ms_c21"] = (perf_counter() - t0) * 1000.0
    out["polite"] = (sum(scores) / len(scores)) if scores else None
    out["strat"] = hits
    t0 = perf_counter()
    n_content, n_hits, cmean, cov, lows = conc_score(joined, ratings_map, _CONC_MEMO)
    out["ms_c13"] = (perf_counter() - t0) * 1000.0
    out["conc_mean"] = cmean if n_hits else None
    out["conc_cov"] = cov if n_content else None
    out["conc_n"] = (n_content, n_hits)
    out["ms_total"] = out["ms_c34"] + out["ms_c35"] + out["ms_c21"] + out["ms_c13"]
    return out


def signal(r):
    """C3-4 planted-vs-clean signal: any pair share above zero or any
    repeated content bigram."""
    pairs = r["pairs"] or []
    return any(p[2] > 0 for p in pairs) or r["repeats"] > 0


def fmt(x, spec="%.4f"):
    """One value or the literal word absent - never a silent 0.0."""
    return "absent" if x is None else (spec % x)


def dist(vals, spec="%.3f"):
    """min/median/p90/max line for a list of ms values; n=0 reads honestly."""
    if not vals:
        return "n=0"
    s = sorted(vals)
    p90 = s[max(0, (90 * len(s) + 99) // 100 - 1)]
    return ("n=%d min=" + spec + " median=" + spec + " p90=" + spec + " max=" + spec) % (
        len(s), s[0], s[len(s) // 2], p90, s[-1])


def main(argv=None):
    """Read one draft from a file or stdin and print the measure line."""
    import argparse
    import sys
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--draft", help="path to the draft text; stdin when omitted")
    ap.add_argument("--tag", default="unknown")
    args = ap.parse_args(argv)
    if args.draft:
        with open(args.draft, encoding="utf-8") as fh:
            text = fh.read()
    else:
        text = sys.stdin.read()
    r = integrated_scan(text=text, tag=args.tag)
    pairs = "-" if r["pairs"] is None else " ".join(
        "s%d-s%d:%.2f(%d)" % p for p in r["pairs"])
    strat = " ".join("%d:%d" % (k, r["strat"][k]) for k in sorted(r["strat"])) or "-"
    print("%s %dw/%ds pairs[%s] repeats=%s mattr=%s drop=%s polite=%s strat[%s] "
          "conc_mean=%s conc_cov=%s ms c34=%.3f c35=%.3f c21=%.3f c13=%.3f total=%.3f" % (
              args.tag, r["n_words"], r["n_sents"], pairs, fmt(r["repeats"], "%d"),
              fmt(r["mattr"]), fmt(r["drop"]), fmt(r["polite"], "%+.2f"), strat,
              fmt(r["conc_mean"], "%.2f"), fmt(r["conc_cov"], "%.1f%%"),
              r["ms_c34"], r["ms_c35"], r["ms_c21"], r["ms_c13"], r["ms_total"]))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
