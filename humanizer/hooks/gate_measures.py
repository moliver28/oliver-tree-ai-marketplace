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


# ---------------- linguist advisory rows (issue #249, 1.20.0) ----------------
# Eight bench-proven advisory measurements (FP bench 2026-12-17; linguist
# design memo Part A + upgrades memo). Advisory ONLY - never gates, never
# enters findings or the improvement block, never changes pass/fail.
#
# Band law (binding): each embedded constant is the promote table's chosen
# band = the pooled human pool's nearest-rank b99 (FP bench 2026-12-17; the
# bench-exact values ride in COVERAGE.md beside the FP/separation numbers).
# A value fires strictly beyond its band. Per-situation learned bands
# supersede the pooled constant when present (the existing band law); the
# coordinator-openers row is the one exception in the other direction: the
# bench pooled band is fragile (2 human docs), so that row resolves from a
# learned per-situation band ONLY and never fires on the embedded constant.
#
# Union law (measured, binding): extreme tells ANTI-co-occur across contrast
# docs (joint true positives 0-10 vs member 83-126; conjunctions zero out
# recall). Any future multi-tell advisory row must use a UNION (any-signal)
# rule, never a conjunction. The eight rows shipped here are single-tell
# rows; the three opener counts share one sentence-opener pass (near-free).
#
# Timing (bench 2026-12-17): all 10 measures total 0.85 ms on a 5 KB sample
# with this shared parse hoisted; heaviest is the 4-gram scan at 0.49 ms.
# Every measure stays inside the <= 2 ms gate slice (contract-suite pins).

LING_POINTER_BAND = 33.3      # per 100 sentences, fire above; 3+-run guard
LING_MONOTONY_RUN = 4         # longest same-opener run, fire when > 4
LING_STOCK_BAND = 22.8        # tripled 4-grams per 1000 words, fire above
LING_TRICOLON_BAND = 2.98     # guarded tricolons per 1000 words, fire above
LING_RHYTHM_B_BAND = -0.636   # burstiness B, fire BELOW (flat rhythm)
LING_HEDGE_BAND = 3.96        # epistemic-modal hedges per 100 words, above
LING_OF_BAND = 7.41           # of-tokens per 100 words, fire above

LING_MIN_SENTS = 8            # rhythm floor (bench A1 mitigation)
LING_MONOTONY_FLOOR = 3       # opener-monotony sentence floor
LING_RATE_WORD_FLOOR = 50     # rate measures: under 50 words not evaluable
LING_TRICOLON_WORD_FLOOR = 30 # bench m10 word floor

# Bench tokenization (verbatim port; the bands were measured on this parse):
# tokens keep possessive clitics attached, sentences are prose lines split on
# sentence enders where a newline always ends a sentence unit, and headings,
# list items, tables, quotes, and fenced blocks never enter the sentence set.
LING_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['\u2019][A-Za-z0-9]+)*")
LING_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
LING_TRI_RE = re.compile(
    r"([A-Za-z][^,.!?;]{0,60}?)\s*,\s*([A-Za-z][^,.!?;]{0,60}?)"
    r"\s*,?\s+(?:and|or)\s+([A-Za-z][^,.!?;]{0,60}?)(?=[,.!?;:]|$)")
LING_HEADING_ITEM_RE = re.compile(r"^(#{1,6}\s|[-*+>]\s|\d+[.)]\s|\||\s*---+\s*$)")
LING_FENCE_RE = re.compile(r"^\s*```")

LING_STOPWORDS = frozenset("""a an the and or but nor so yet if then than that this these those there
here of in on at by for with from to into over under between against before after during
is are was were be been being am do does did have has had will would can could should may
might must not no nor as it its it's they them their you your we our us he she his her
i me my mine what which who whom whose when where why how all any both each few more most
other some such only own same too very just also about above below up down out off again
once because while until unless since after before""".split())

# The shipped 58-item hedge list (voice_battery HEDGES; the bench's design
# source) split form-based: 13 interpersonal items out, 45 epistemic-modal
# items in (Salager-Meyer shields/approximators + Hyland judgmental/evidential
# verbs; owned convention, lineage recorded in COVERAGE.md). The interpersonal
# subclass separates at 1.27 and is deliberately not measured here.
LING_HEDGES_INTERPERSONAL = frozenset(("argue arguably assume claim doubt estimate feel "
                                       "guess indicate infer suggest suppose suspect").split())
LING_HEDGES = frozenset(("about almost apparently appears approximately argue around assume broadly claim could doubt essentially "
                         "estimate fairly feel frequently generally guess indicate infer largely likely mainly may maybe might "
                         "mostly often perhaps plausibly possible possibly presumably probably quite rather relatively roughly "
                         "seems should sometimes suggest suppose suspect tend typically uncertain unlikely usually would "
                         "arguably somewhat nearly partially predominantly rarely seldom").split())
LING_HEDGES_EPISTEMIC = frozenset(w for w in LING_HEDGES if w not in LING_HEDGES_INTERPERSONAL)

LING_POINTER = frozenset(("this", "these", "it", "there"))
LING_COORD = frozenset(("and", "but", "so", "or"))

# Terminal-suffix classes for the tricolon shape guard (owned convention:
# three items, equal token counts, equal terminal-suffix class of the last
# token; the counts-only and first-word guards measured worse - upgrades memo
# variants 6a/6b - so the original guard is the validated one).
LING_SUFFIX_CLASSES = ("ities", "ity", "tions", "tion", "ments", "ment", "ances",
                       "ance", "ences", "ence", "isms", "ism", "ing", "ed", "ly",
                       "ers", "er", "ors", "or", "able", "ible", "ous", "ful",
                       "ize", "ise", "ify", "ate", "al", "ic", "s")


def _ling_suffix_class(w):
    for suf in LING_SUFFIX_CLASSES:
        if w.endswith(suf) and len(w) > len(suf) + 2:
            return suf
    return "none"


def linguist_parse(text):
    """The bench's shared parse, hoisted once per scan: (sent_units, tokens,
    n_words) where sent_units = [(raw, toks)] over prose lines only."""
    lines = []
    fence = False
    for line in text.splitlines():
        if LING_FENCE_RE.match(line):
            fence = not fence
            continue
        if fence or not line.strip() or LING_HEADING_ITEM_RE.match(line):
            continue
        lines.append(line)
    sents = []
    for line in lines:
        for piece in LING_SENT_SPLIT.split(line.strip()):
            toks = [t.lower() for t in LING_TOKEN_RE.findall(piece)]
            if toks:
                sents.append((piece, toks))
    tokens = [t for _raw, tks in sents for t in tks]
    return sents, tokens, len(tokens)


def _ling_rhythm_b(sents):
    """Goh-Barabasi burstiness B = (cv - 1) / (cv + 1) over sentence token
    counts; None under the 8-sentence floor. Fire below the band."""
    n = len(sents)
    if n < LING_MIN_SENTS:
        return None
    lens = [len(tks) for _raw, tks in sents]
    mean = sum(lens) / n
    if mean == 0:
        return None
    var = sum((x - mean) ** 2 for x in lens) / n
    cv = (var ** 0.5) / mean
    return (cv - 1) / (cv + 1)


def _ling_pointer(sents):
    """(rate per 100 sentences, longest consecutive pointer-opener run);
    rate None with no sentences."""
    if not sents:
        return None, 0
    ops = [tks[0] for _raw, tks in sents if tks]
    hits = sum(1 for o in ops if o in LING_POINTER)
    best = run = 0
    for o in ops:
        run = run + 1 if o in LING_POINTER else 0
        best = max(best, run)
    return 100.0 * hits / len(ops), best


def _ling_monotony(sents):
    """(longest run of consecutive sentences with the same first token, that
    opener); None under the 3-sentence floor."""
    if len(sents) < LING_MONOTONY_FLOOR:
        return None, ""
    ops = [tks[0] for _raw, tks in sents if tks]
    best = cur = 1
    best_op = ops[0] if ops else ""
    for i in range(1, len(ops)):
        cur = cur + 1 if ops[i] == ops[i - 1] else 1
        if cur > best:
            best, best_op = cur, ops[i]
    return best, best_op


def _ling_stock(tokens, n_words):
    """Distinct 4-grams at 3+ occurrences (2+ non-stopword members) per 1000
    words, plus the top gram by count for the finding line; None under the
    50-word floor (rate measures are not evaluable below it)."""
    if n_words < LING_RATE_WORD_FLOOR:
        return None, None, 0
    counts = {}
    for i in range(n_words - 3):
        gram = tuple(tokens[i:i + 4])
        if sum(1 for w in gram if w not in LING_STOPWORDS) >= 2:
            counts[gram] = counts.get(gram, 0) + 1
    tripled = [(c, g) for g, c in counts.items() if c >= 3]
    if not tripled:
        return 0.0, None, 0
    top_c, top_g = max(tripled)
    return 1000.0 * len(tripled) / n_words, " ".join(top_g), top_c


def _ling_tricolon(sents, n_words):
    """Guarded tricolons per 1000 words (three items, equal token counts,
    equal terminal-suffix class); None under the 30-word bench floor."""
    if n_words < LING_TRICOLON_WORD_FLOOR:
        return None
    hits = 0
    for raw, _tks in sents:
        # exact prefilters (C-speed; the regex below always needs all three
        # shapes): a spaced and/or, and a comma whose distance to that
        # and/or can still hold the <= 60-char middle item
        if " and " not in raw and " or " not in raw:
            continue
        viable = False
        for conj in (" and ", " or "):
            pos = raw.find(conj)
            while pos != -1:
                c = raw.rfind(",", 0, pos)
                if c != -1 and pos - c <= 64:
                    viable = True
                    break
                pos = raw.find(conj, pos + 1)
            if viable:
                break
        if not viable:
            continue
        for m in LING_TRI_RE.finditer(raw):
            a, b, c = ([t.lower() for t in LING_TOKEN_RE.findall(m.group(i))]
                       for i in (1, 2, 3))
            if not (a and b and c):
                continue
            if not (len(a) == len(b) == len(c)):
                continue
            sa, sb, sc = (_ling_suffix_class(x[-1]) for x in (a, b, c))
            if sa != sb or sb != sc:
                continue
            hits += 1
    return 1000.0 * hits / n_words, hits


def _ling_coord_rate(sents):
    """Sentences opening And/But/So/Or per 100 sentences; None when empty."""
    if not sents:
        return None
    ops = [tks[0] for _raw, tks in sents if tks]
    hits = sum(1 for o in ops if o in LING_COORD)
    return 100.0 * hits / len(ops)


def _ling_hedge_epistemic(tokens, n_words):
    """Epistemic-modal hedge tokens per 100 words; None under the 50-word
    floor. (The bench's per-paragraph variant separated worse; the doc rate
    is the promoted form.)"""
    if n_words < LING_RATE_WORD_FLOOR:
        return None
    hits = sum(1 for t in tokens if t in LING_HEDGES_EPISTEMIC)
    return 100.0 * hits / n_words, hits


def _ling_of_rate(tokens, n_words):
    """of-tokens per 100 words (the possessive family's promoted form; the
    share statistic and the of+abstract-head variant are rejected rows)."""
    if n_words < LING_RATE_WORD_FLOOR:
        return None
    hits = sum(1 for t in tokens if t == "of")
    return 100.0 * hits / n_words, hits


def linguist_scan(text=None, sents=None, bands=None, situation="public"):
    """The eight promoted advisory rows (issue #249). Returns the list of
    fired finding lines (user words, one line each, at most eight) - empty
    when nothing fires, every floor holds, or no learned band binds the
    coordinator row. All inputs consumed read-only; every step is stdlib
    and fails open (a parse or band problem means an empty list, never an
    error). Advisory only: the caller never gates on any row here.

    Band resolution: embedded pooled constants apply by default; a learned
    per-situation band "name@situation" supersedes its pooled constant when
    present (the existing band law, AM-17 hygiene). The coordinator-openers
    row resolves from "coordinator_openers@situation" ONLY - the pooled
    bench band never fires it (fragile support, 2 human docs)."""
    try:
        if sents is None:
            sents, tokens, n_words = linguist_parse(text or "")
        else:
            sents = [(s, [t.lower() for t in LING_TOKEN_RE.findall(s)])
                     for s in sents if s.strip()]
            tokens = [t for _r, tks in sents for t in tks]
            n_words = len(tokens)
        bands = bands if isinstance(bands, dict) else {}
        out = []
        # One sentence-opener pass feeds three counts (the union law's
        # near-free shared scan; each row keeps its own band decision).
        prate, prun = _ling_pointer(sents)
        pband = bands.get("pointer_openers@%s" % situation) or bands.get("pointer_openers")
        pthresh = pband.get("fire_above") if isinstance(pband, dict) and isinstance(
            pband.get("fire_above"), (int, float)) else LING_POINTER_BAND
        if prate is not None and prate > pthresh and prun >= 3:
            n_ops = len(sents)
            out.append("Pointer openers: %d of %d sentences open with This/It/There, "
                       "%d in a row; name the actor instead."
                       % (round(prate * n_ops / 100.0), n_ops, prun))
        mrun, mopener = _ling_monotony(sents)
        mband = bands.get("opener_monotony@%s" % situation) or bands.get("opener_monotony")
        mthresh = mband.get("fire_above") if isinstance(mband, dict) and isinstance(
            mband.get("fire_above"), (int, float)) else LING_MONOTONY_RUN
        if mrun is not None and mrun > mthresh:
            out.append("Opener monotony: %d sentences in a row start with %r; "
                       "vary the openings." % (mrun, mopener))
        srate, top_gram, top_c = _ling_stock(tokens, n_words)
        sband = bands.get("stock_phrases@%s" % situation) or bands.get("stock_phrases")
        sthresh = sband.get("fire_above") if isinstance(sband, dict) and isinstance(
            sband.get("fire_above"), (int, float)) else LING_STOCK_BAND
        if srate is not None and srate > sthresh and top_gram:
            out.append("Stock phrases: %r appears %d times; keep one, "
                       "rephrase the rest." % (top_gram, top_c))
        tval = _ling_tricolon(sents, n_words)
        tband = bands.get("tricolon@%s" % situation) or bands.get("tricolon")
        tthresh = tband.get("fire_above") if isinstance(tband, dict) and isinstance(
            tband.get("fire_above"), (int, float)) else LING_TRICOLON_BAND
        if tval is not None and tval[0] > tthresh:
            out.append("Tricolon: %d three-part parallel lists; keep the "
                       "strongest, cut the rest." % tval[1])
        b = _ling_rhythm_b(sents)
        bband = bands.get("sentence_rhythm@%s" % situation) or bands.get("sentence_rhythm")
        bthresh = bband.get("fire_below") if isinstance(bband, dict) and isinstance(
            bband.get("fire_below"), (int, float)) else LING_RHYTHM_B_BAND
        if b is not None and b < bthresh:
            lens = [len(tks) for _r, tks in sents]
            mean_len = int(round(sum(lens) / len(lens)))
            out.append("Sentence rhythm flat: %d sentences hold near %d words "
                       "each; vary the lengths." % (len(lens), mean_len))
        cval = _ling_coord_rate(sents)
        # Coordinator openers: per-situation learned band ONLY, never the
        # pooled constant (fragile bench support; the memo's register dial).
        cband = bands.get("coordinator_openers@%s" % situation)
        cthresh = cband.get("fire_above") if isinstance(cband, dict) and isinstance(
            cband.get("fire_above"), (int, float)) else None
        if cval is not None and cthresh is not None and cval > cthresh:
            n_ops = len(sents)
            out.append("Coordinator openers: %d of %d sentences open with "
                       "And/But/So; join the clauses differently."
                       % (round(cval * n_ops / 100.0), n_ops))
        hval = _ling_hedge_epistemic(tokens, n_words)
        hband = bands.get("modal_hedging@%s" % situation) or bands.get("modal_hedging")
        hthresh = hband.get("fire_above") if isinstance(hband, dict) and isinstance(
            hband.get("fire_above"), (int, float)) else LING_HEDGE_BAND
        if hval is not None and hval[0] > hthresh:
            out.append("Modal hedging: %d hedges like may/might/perhaps per "
                       "100 words; state the claim." % round(hval[0]))
        oval = _ling_of_rate(tokens, n_words)
        oband = bands.get("of_phrasing@%s" % situation) or bands.get("of_phrasing")
        othresh = oband.get("fire_above") if isinstance(oband, dict) and isinstance(
            oband.get("fire_above"), (int, float)) else LING_OF_BAND
        if oval is not None and oval[0] > othresh:
            out.append("Of-phrasing: %d of-uses per 100 words; prefer the "
                       "possessive or direct naming." % round(oval[0]))
        return out[:8]
    except Exception:
        return []  # fail-open: an advisory row problem is never a gate error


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
