#!/usr/bin/env python3
"""Gate measures contract tests (1.16.0, the four-scan measure set).

Run: python3 tests/humanizer/test_gate_measures.py
(also loads clean under: python -m unittest tests.humanizer.test_gate_measures)
Exit 0 = every contract gate green.

Sections:

A. The 30-draft fixture battery (20 phase-3 gate fixtures + 10 band-edge
   drafts, all synthetic): the integrated scan's C3-4 signal matches the
   planted/clean label on every draft (0 mismatches), and the worst draft's
   four-scan wall-clock stays inside the 20 ms budget (owner law; the
   measured worst is about 0.6 ms, so the pin holds with 30x margin).
B. Absent pins (the absent law): under-window drafts read mattr absent
   (e01, e09), at-window drafts read present (e02: 49 raw words = 50
   lowered tokens - the standalone "I" counts; e03), e09 carries pairs +
   mattr + drop absent with politeness present, and the empty draft reads
   every value absent with no 0.0 standing in.
C. The depth-2 politeness battery on the shipped detect2_fast: 18 or more
   of the 20 Table-3 rows detected on their fixture sentences, the
   please-position split right (initial = row 8, medial = row 7), the
   report fail example not polite, and the composite control polite.
D. Sentence boundaries = the battery fast core's rule: markdown headings
   and list items stay out of the sentence set, blank lines split
   paragraphs, prose lines split on sentence enders, a line without an
   ender is one sentence.
E. The C1-3 morphology pass: irregular map hits, -ies/-es/-s plurals,
   doubled -ed/-ing stems, -er/-est with doubling and -y restoration; the
   memoized scorer equals a fresh no-memo scorer on the same texts; a
   0-hit text reads mean absent while coverage reads its real 0.0.
F. Component parity on the fixture drafts: the shipped one-pass overlap +
   flattened-token MATTR equal straightforward reference re-implementations
   on the same drafts (the v1/v2 equality law, ported).
G. Gate integration: the pass/fail/skip rows carry the additive "measures"
   key; the value shape (absent keys dropped, no wall-clock on the row);
   and with the style-embedding extra disabled the gate row stays free of
   "style_match" and the onnx stack never imports.
"""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from time import perf_counter

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
ROOT = HERE.parent.parent                            # repo root
PLUGIN = ROOT / "humanizer"
FIXTURES = HERE / "fixtures"

_gm_spec = importlib.util.spec_from_file_location(
    "gate_measures_test", PLUGIN / "hooks" / "gate_measures.py")
gm = importlib.util.module_from_spec(_gm_spec)
_gm_spec.loader.exec_module(gm)

fails = []


def ck(cond, name, detail=""):
    print("%-4s %s %s" % ("OK" if cond else "FAIL", name, detail))
    if not cond:
        fails.append(name)


def eol(s):
    return s.replace("\r\n", "\n").replace("\r", "\n")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fixture_drafts():
    """(id, label, [sentence lines]) from the synthetic fixture files."""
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


# ---- reference implementations (the parity law's independent side) ----------

REF_WORD = re.compile(r"[a-z0-9']+")


def ref_content_words(text):
    return [t for t in REF_WORD.findall(text.lower())
            if t not in gm.STOP_C3 and len(t) >= 3]


def ref_overlap(sents):
    """The two-pass overlap form (per-draft tokenization, the prototype's
    overlap_measures shape) for the component-parity check."""
    ctoks = [ref_content_words(s) for s in sents]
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
    """The scorer without the memo (fresh lookups per token)."""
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
    """The reference depth-2 detector: tokenizes inside (the prototype's
    scan_c_depth2.detect2 shape) using the shipped lexicon."""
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


def battery_fixture():
    """{id: [lines]} from the c-sentences battery fixture."""
    out, cur = {}, None
    for ln in eol((FIXTURES / "c-sentences.md").read_text(encoding="utf-8")).splitlines():
        s = ln.strip()
        if s.startswith("## "):
            cur = s[3:]
            out[cur] = []
        elif s and not s.startswith("#") and cur:
            out[cur].append(s)
    return out


# ---- A. the 30-draft battery -------------------------------------------------
drafts = fixture_drafts()
ck(len(drafts) == 30, "A: the fixture battery holds 30 drafts (20 phase-3 "
   "+ 10 band-edge)", "(n=%d)" % len(drafts))
ratings_map = gm.ratings()
mism, worst, scans = 0, 0.0, {}
t0 = perf_counter()
for did, label, sents in drafts:
    r = gm.integrated_scan(sents=sents, tag=label)
    scans[did] = (label, r)
    if gm.signal(r) != (label == "planted"):
        mism += 1
    worst = max(worst, r["ms_total"])
ck(mism == 0, "A: 0 label mismatches on the 30-draft battery", "(mismatches=%d)" % mism)
ck(worst <= 20.0, "A: worst draft's four scans inside the 20 ms budget",
   "(worst %.3f ms)" % worst)
print("     scan wall for the whole battery: %.1f ms (n=30)" % ((perf_counter() - t0) * 1000.0))

# ---- B. absent pins ------------------------------------------------------------
e01 = scans["e01"][1]
e02 = scans["e02"][1]
e03 = scans["e03"][1]
e09 = scans["e09"][1]
ck(e01["mattr"] is None and e09["mattr"] is None
   and e02["mattr"] is not None and e03["mattr"] is not None,
   "B: under-window drafts absent (e01, e09), at-window present (e02, e03)",
   "(e02: 49 raw words = 50 lowered tokens, the standalone I counts)")
ck(e09["pairs"] is None and e09["mattr"] is None and e09["drop"] is None
   and e09["polite"] is not None,
   "B: e09 pairs + mattr + drop absent while politeness stays present")
empty = gm.integrated_scan(text="")
absent_fields = ("pairs", "repeats", "mattr", "drop", "polite", "conc_mean",
                 "conc_cov")
ck(all(empty[f] is None for f in absent_fields) and empty["strat"] == {}
   and empty["conc_n"] == (0, 0)
   and empty["n_sents"] == 0 and empty["n_words"] == 0,
   "B: the empty draft reads every value absent, no 0.0 stands in")
one_hit = gm.conc_score("zzz qqq xxx wvv", ratings_map)
ck(one_hit[2] is None and one_hit[0] == 4 and one_hit[1] == 0 and one_hit[3] == 0.0,
   "B: a 0-hit text reads mean absent while coverage reads its real 0.0")

# ---- C. the depth-2 politeness battery ------------------------------------------
fx = battery_fixture()
detected = [n for n in range(1, 21)
            if n in gm.detect2_fast([t.lower() for t in gm.PWORD.findall(fx["c%02d" % n][0])],
                                    fx["c%02d" % n][0].lower())]
ck(len(detected) >= 18, "C: the depth-2 battery detects 18+ of 20 Table-3 rows",
   "(rows %d/20)" % len(detected))
init = gm.detect2_fast([t.lower() for t in gm.PWORD.findall(fx["probe-please-initial"][0])],
                       fx["probe-please-initial"][0].lower())
med = gm.detect2_fast([t.lower() for t in gm.PWORD.findall(fx["probe-please-medial"][0])],
                      fx["probe-please-medial"][0].lower())
ck(8 in init and 7 not in init and 7 in med and 8 not in med,
   "C: the please-position split reads right (initial row 8, medial row 7)")
fail_score = gm.score2(gm.detect2_fast([t.lower() for t in gm.PWORD.findall("Please do not remove warnings.")],
                                       "please do not remove warnings."))
comp = fx["probe-polite-composite"]
comp_mean = sum(gm.score2(gm.detect2_fast([t.lower() for t in gm.PWORD.findall(s)], s.lower()))
                for s in comp) / len(comp)
ck(fail_score <= 0, "C: the report fail example is not polite",
   "(%+.2f)" % fail_score)
ck(comp_mean > 0, "C: the composite positive control is polite",
   "(%+.2f)" % comp_mean)

# ---- D. sentence boundaries = the battery fast core's rule ----------------------
b = gm.battery_sentences("# Heading line\n\nProse line one. Prose line two? "
                         "Prose three!\n\n- bullet item\n1. numbered item\n"
                         "no ender on this line\n\nAfter a blank line.")
ck(b == ["Prose line one.", "Prose line two?", "Prose three!",
         "no ender on this line", "After a blank line."],
   "D: headings and list items sit out of the sentence set; blank lines "
   "split; enders split", repr(b))
ck(len(gm.battery_sentences("One. Two. Three.")) == 3
   and len(gm.battery_sentences("")) == 0,
   "D: enders split inside a line; empty text reads no sentences")

# ---- E. the morphology pass + the memo ------------------------------------------
rm = ratings_map
checks = [("cities", "city"), ("stories", "story"), ("flies", "fly"),
          ("boxes", "box"), ("planned", "plan"), ("happier", "happy"),
          ("easiest", "easy")]
bad_morph = [t for t, expect in checks
             if gm.morph_key(rm, t) != expect]
ck(not bad_morph, "E: plurals (-ies/-es/-s), doubled -ed, and -y "
   "restoration resolve to table keys", "(misses: %s)" % bad_morph)
direct = ["children", "running", "stopped", "went", "biggest"]
bad_direct = [t for t in direct if gm.morph_key(rm, t) != t]
ck(not bad_direct and "easier" in rm,
   "E: a direct table row wins before morphology (the lookup rule: "
   "exact match first; the derived table carries inflected rows too)",
   "(diffs: %s)" % bad_direct)
ck("go" not in rm and gm.morph_key(rm, "wolves") is None
   and gm.morph_key(rm, "simpler") is None,
   "E: forms whose every candidate key misses the table read absent "
   "(no silent 0.0)")
texts = [" ".join(s) for _d, _l, s in drafts[:6]]
bad_memo = [i for i, t in enumerate(texts)
            if gm.conc_score(t, rm, {}) != ref_conc_score(t, rm)]
ck(not bad_memo, "E: the memoized scorer equals the fresh no-memo scorer",
   "(diffs: %s)" % bad_memo)

# ---- F. component parity on the fixture drafts ----------------------------------
bad_p = bad_m = bad_c = 0
for did, label, sents in drafts:
    p1, r1 = ref_overlap(sents)
    p2, r2 = gm.overlap_fast([[t for t in REF_WORD.findall(s.lower())
                               if t not in gm.STOP_C3 and len(t) >= 3]
                              for s in sents])
    if p1 != p2 or r1 != r2:
        bad_p += 1
    m1 = ref_mattr(REF_WORD.findall(" ".join(sents).lower()))
    m2 = gm.mattr([t for cl in [[t for t in REF_WORD.findall(s.lower())]
                                for s in sents] for t in cl])
    if m1 != m2:
        bad_m += 1
    c1 = ref_conc_score(" ".join(sents), rm)
    c2 = gm.conc_score(" ".join(sents), rm, {})
    if c1 != c2:
        bad_c += 1
ck(bad_p == 0, "F: shipped overlap equals the reference two-pass form "
   "on 30 drafts", "(diffs=%d)" % bad_p)
ck(bad_m == 0, "F: flattened-token MATTR equals the joined-text MATTR "
   "on 30 drafts", "(diffs=%d)" % bad_m)
ck(bad_c == 0, "F: shipped concreteness equals the reference scorer "
   "on 30 drafts", "(diffs=%d)" % bad_c)
d1 = ref_detect2("Hi there, I really appreciate your help. Could you take a look?")
d2 = gm.detect2_fast([t.lower() for t in gm.PWORD.findall(
    "Hi there, I really appreciate your help. Could you take a look?")],
    "hi there, i really appreciate your help. could you take a look?")
ck(d1 == d2, "F: the shipped detector equals the reference detector "
   "on a composite sentence", "(%s vs %s)" % (sorted(d1), sorted(d2)))

# ---- G. gate integration ----------------------------------------------------------
CLEAN = "The scanner loads the rules from the shared module, so the hook and the checker cannot drift."


def run_gate(text, env_extra=None):
    td = tempfile.TemporaryDirectory()
    env = {k: v for k, v in os.environ.items()
           if k not in ("VOICE_GATE_MODE", "VOICE_GATE_EXCEPTIONS",
                        "VOICE_RULES_STATE", "VOICE_GATE_VECTOR",
                        "VOICE_LEARNED_DIR", "VOICE_GATE_LOG",
                        "VOICE_STYLE_EMBED", "VOICE_STYLE_CACHE")}
    env.update({"VOICE_LEARNED_DIR": str(pathlib.Path(td.name) / "learned"),
                "VOICE_GATE_LOG": str(pathlib.Path(td.name) / "gate.log")})
    if env_extra:
        env.update(env_extra)
    r = subprocess.run([sys.executable, "-I", str(PLUGIN / "hooks" / "gate.py"),
                        "--surface", "public"],
                       input=text, capture_output=True, text=True, env=env)
    r.td = td
    return r


r = run_gate(CLEAN)
row = json.loads(r.stdout)
ck(r.returncode == 0 and row.get("measures", {}).get("conc_mean") == 3.35
   and row["measures"]["conc_n"] == [9, 7] and "pairs" not in row["measures"]
   and "mattr" not in row["measures"],
   "G: the pass row carries the measures block with absent keys dropped",
   repr(row.get("measures")))
ck(not any(k.startswith("ms_") for k in row.get("measures", {})),
   "G: the row carries no wall-clock (timing is instrumentation, not a "
   "draft measurement)")
long_text = ("The tapestry of innovation drives synergy forward. " * 3
             + "It is not about the destination. It is about the journey. " * 3)
r2 = run_gate(long_text)
row2 = json.loads(r2.stdout)
ck(row2["status"] == "fail" and row2.get("measures", {}).get("pairs"),
   "G: the fail row carries the measures block too", repr(row2.get("measures"))[:120])
r3 = run_gate(long_text, {"VOICE_GATE_MODE": "skip"})
row3 = json.loads(r3.stdout)
ck(row3["status"] == "skip" and row3.get("measures"),
   "G: the skip row carries the measures block (the scan still ran)")
probe = (
    "import sys, json, subprocess, os, tempfile, pathlib\n"
    "root = pathlib.Path(r%r)\n"
    "env = {k: v for k, v in os.environ.items() if not k.startswith('VOICE_')}\n"
    "td = tempfile.TemporaryDirectory()\n"
    "env['VOICE_LEARNED_DIR'] = str(pathlib.Path(td.name) / 'learned')\n"
    "r = subprocess.run([sys.executable, '-I', str(root / 'humanizer' / 'hooks' / 'gate.py'),\n"
    "                    '--surface', 'public'], input='The scanner loads the rules from the shared module, so the hook and the checker cannot drift.',\n"
    "                    capture_output=True, text=True, env=env)\n"
    "row = json.loads(r.stdout)\n"
    "print(json.dumps({'measures': 'measures' in row,\n"
    "                  'style_match': 'style_match' in row,\n"
    "                  'onnx': 'onnxruntime' in sys.modules,\n"
    "                  'tokenizers': 'tokenizers' in sys.modules,\n"
    "                  'numpy': 'numpy' in sys.modules,\n"
    "                  'style_embed_loaded': any('style_embed' in m for m in sys.modules)}))\n"
) % str(ROOT)
rr = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True)
flags = json.loads(rr.stdout.strip().splitlines()[-1])
ck(flags["measures"] and not flags["style_match"] and not flags["onnx"]
   and not flags["tokenizers"] and not flags["numpy"] and not flags["style_embed_loaded"],
   "G: with the extra disabled the row has no style_match and the onnx "
   "stack never imports", repr(flags))

# ---- summary -----------------------------------------------------------------------
print("gate measures contract: %d failure(s)" % len(fails))
for f in fails:
    print("  failed:", f)
sys.exit(1 if fails else 0)
