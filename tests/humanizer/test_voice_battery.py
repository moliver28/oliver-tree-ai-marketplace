#!/usr/bin/env python3
"""Contract tests for learn/voice_battery.py, learn/voice_battery_core.py,
learn/voice_battery_report.py, and the battery sections of
learn/build_voice_profile.py and hooks/gate.py (v1.2.0).

Run: python3 tests/humanizer/test_voice_battery.py
Exit 0 = every contract gate green.

The contract this file pins:

1. Spec: the 117 per-text Tier A rows (the 79 rows of the 1.21 line plus the
   W1 norm rows: 6 AoA/VAD, 4 Loughran-McDonald, 1 language style matching,
   plus the W2 rows: 4 RM, propositional density, LCM abstraction, Gamache
   predominance, attribution verbs, 5 eMFD foundations, plus the W3 rows:
   3 deep-syntax, 4 cohesion, causal-relation density, plus the W4 rows:
   6 surprisal / UID contour);
   the battery totals 123 rows with the 3 corpus-level report rows (L11-12
   MMD two-sample, L10-16 and L10-17 variability) and the 3 wave H-C method
   rows (L10-18 chunk-pair divergence, L10-19 aphorism shapes, L10-20
   compression profile), with the per-level counts, and every row carries a
   unit, a minimum rule, and a count-floor rule; the renderer carries an
   edit reading for every row. Two different numbers share this section and
   each states what it counts: 123 is the battery total (117 + 3 corpus + 3
   method), while the report's own denominator line reads len(vb.ALL_IDS) + 3
   = 120, because the 3 corpus rows are excluded from the report's row count
   by design (they print only in their own sections, e.g. --samples).
2. Closed-list sizes (deterministic; the payload contract of decision D1b):
   5.6 KB of R0/R1 lists in total, never more.
3. Tokenizer sync: voice_battery_core.py mirrors build_voice_profile.py
   byte for byte on the five tokenizer constants (the core module exists
   for the gate's latency budget and must never drift from the source of
   truth). No timing asserts in CI: list sizes and pattern strings only.
4. Band math: t quantiles by degrees of freedom (df = k - 1), the map's
   prediction factors, and the verdict thresholds.
5. Battery goldens: one deterministic synthetic corpus (built in-process,
   seeded; no personal text) measured on the shipped code; the full value
   row pins as a rounded-JSON SHA-256 plus named floats. Golden run on
   Python 3.11.15.
6. Profile battery section: per-measure mean / sample deviation / min /
   max / k (AM-04), the pooled reference rows, the per-level holdout
   outside counts, and the rank vector.
7. Gate fast core: a marker word produces at most ONE family-deduped fail
   line; the clean pass line stays byte-identical; fast_core is
   deterministic.
8. Report: the section-6 shape (11 level blocks, overall band, length
   confidence note, no decimal fit score), byte-deterministic, fail-open
   without a profile.
9. stdlib-only: the three new modules never leave the stdlib set.
"""
import ast
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/
ALLOWED_IMPORTS = {"importlib", "json", "math", "os", "pathlib", "random", "re", "hashlib"}
ALLOWED_IMPORTS_REPORT = {"argparse", "importlib", "json", "math", "os", "sys", "pathlib"}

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


vb = load_module("voice_battery_contract", PLUGIN_DIR / "learn" / "voice_battery.py")
core = load_module("voice_battery_core_contract", PLUGIN_DIR / "learn" / "voice_battery_core.py")
bvp = load_module("voice_profile_contract", PLUGIN_DIR / "learn" / "build_voice_profile.py")

# 1. Spec pins -----------------------------------------------------------------
PER_LEVEL = {"L1": 13, "L2": 21, "L3": 6, "L4": 15, "L5": 13, "L6": 1,
             "L7": 4, "L8": 2, "L9": 22, "L10": 13, "L11": 7}
got_levels = {}
for mid in vb.ALL_IDS:
    lv = vb.SPEC[mid][0]
    got_levels[lv] = got_levels.get(lv, 0) + 1
ck(len(vb.ALL_IDS) == 117 and got_levels == PER_LEVEL,
   "spec: the 117 Tier A rows (79 at the 1.21 line plus the W1, W2, W3 and W4 rows) with the per-level counts",
   str(got_levels))
ck(len(vb.ALL_IDS) == 117 and len(vb.ALL_IDS) + 3 == 120
   and (len(vb.ALL_IDS) + 3 + 3) == 123,
   "spec: the totals pin 117 per-text + 3 corpus + 3 method = 123, and the report's own "
   "denominator is 120 (len(vb.ALL_IDS) + 3, corpus rows excluded by design)")
ck(all(vb.SPEC[mid][2] in vb.UNIT_TEXT for mid in vb.ALL_IDS),
   "spec: every row carries a known unit")
ck(all(vb.SPEC[mid][4] is not None for mid in vb.ALL_IDS if vb.SPEC[mid][3] != "win"),
   "spec: every row carries a minimum rule (L2-1 reads in windows only, no word floor)")
report_mod = load_module("voice_battery_report_contract", PLUGIN_DIR / "learn" / "voice_battery_report.py")
missing_readings = [mid for mid in vb.ALL_IDS if mid not in report_mod.EDIT_READINGS]
ck(not missing_readings, "spec: the renderer carries an edit reading for every row", str(missing_readings[:4]))
ck(all(r[2] in ("sentence length", "word choice", "punctuation", "structure", "links",
                "tone", "machine patterns", "no edit")
       for r in report_mod.EDIT_READINGS.values()),
   "spec: every reading maps to one of the eight edit classes")

# 2. Closed-list sizes ---------------------------------------------------------
sizes = {
    "function words": (len(set(bvp.FUNCTION_WORDS)), 60),
    "stop words": (len(bvp.STOPWORDS), 119),
    "prepositions": (len(set(vb.PREPOSITIONS)), 54),
    "subordinators": (len(set(vb.SUBORDINATORS)), 21),
    "coordinators": (len(set(vb.COORDINATORS)), 6),
    "pronouns": (len(set(vb.PRON_I + vb.PRON_WE + vb.PRON_YOU + vb.PRON_P3 + vb.PRON_OTHER)), 47),
    "hedges": (len(set(vb.HEDGES)), 58),
    "boosters": (len(set(vb.BOOSTERS)), 26),
    "intensifiers": (len(set(vb.INTENSIFIERS)), 7),
    "politeness words": (len(set(vb.POLITE)), 6),
    "machine markers": (len(set(vb.MACHINE)), 21),
    "verbs": (len(set(vb.VERBS)), 103),
    "gate markers": (len(core.GATE_MARKERS), 20),
}
bad = {k: v for k, v in sizes.items() if v[0] != v[1]}
ck(not bad, "sizes: the closed lists match their pinned entry counts", str(bad))
ck(core.STOPWORDS == bvp.STOPWORDS,
   "sizes: the core content-word stop list stays byte-identical to build_voice_profile (sync pin)")
ck(set(core.VERBS) == set(vb.VERBS),
   "sizes: the core verb frame list stays byte-identical to voice_battery VERBS (sync pin)")
ck(len(vb.PHRASE_FAMILIES) == 3
   and [len(vb.PHRASE_FAMILIES[k]) for k in ("L10-2", "L9-12", "L5-10")] == [15, 5, 15],
   "sizes: the three Tier A phrase families carry their pinned alternative counts")
ck(all(w in vb.MACHINE for w in ("tapestry",)) and "tapestry" not in core.GATE_MARKERS,
   "sizes: tapestry stays in the L10-1 measure but out of the gate rule (one family per word)")

# 3. Tokenizer sync pins -------------------------------------------------------
drift = []
BVP_CONSTS = ("WORD_RE", "SENT_SPLIT", "PASSIVE_RE")       # defined by the source of truth
CORE_ONLY = ("PARA_SPLIT", "HEADING_RE", "ITEM_RE")        # core and battery share
for name in BVP_CONSTS:
    if getattr(core, name).pattern != getattr(bvp, name).pattern:
        drift.append(name)
    if getattr(core, name).pattern != getattr(vb, name).pattern:
        drift.append(name + " (battery)")
for name in CORE_ONLY:
    if getattr(core, name).pattern != getattr(vb, name).pattern:
        drift.append(name + " (battery)")
ck(not drift, "sync: voice_battery_core tokenizer constants are byte-identical across the modules",
   str(drift))

# 4. Band math pins ------------------------------------------------------------
t_pins = {(3, 4.3027), (5, 2.7764), (10, 2.2622), (20, 2.0930), (50, 2.0096)}
ck(all(abs(vb.t_value(k) - want) < 5.0e-5 for k, want in t_pins),
   "band: t quantiles match the map values (df = k - 1)")
ck(abs(vb.band_factor(5) - 3.042) < 1.0e-3 and abs(vb.band_factor(3) - 4.969) < 1.0e-3,
   "band: prediction factors match the map's worked values (3.042 at k 5, 4.969 at k 3)")
ck(vb.t_value(2) is None and vb.t_value(51) == vb.t_value(50),
   "band: k under 3 has no t value; k above 50 holds the df 49 value")
ck(vb.verdict(0.9, 2.7764) == "inside" and vb.verdict(3.5, 2.7764) == "near the edge"
   and vb.verdict(4.5, 2.7764) == "outside",
   "band: verdict thresholds sit at t and 1.5 t")
ck(abs(vb.eff_sd(2.0, 5.4) - math.sqrt(4.0 + 5.4)) < 1.0e-12,
   "band: s_eff = sqrt(s^2 + floor), the AM-06 count floor")

# 4b. Reference-derived axis goldens (delta1 rows L7-6 and L11-11) --------------
R3 = [[1.0, 0.9, 0.9], [0.9, 1.0, 0.9], [0.9, 0.9, 1.0]]
v1, lam = vb.power_iteration(R3)
want_v = 1.0 / math.sqrt(3.0)
ck(all(abs(x - want_v) < 1.0e-9 for x in v1) and abs(lam - 2.8) < 1.0e-9,
   "pca: power iteration pins the eigenvector (1,1,1)/sqrt(3) and lambda 2.8 of the fixed matrix",
   "%s %.6f" % (["%.9f" % x for x in v1], lam))
PC_ROWS = [[2.0, 1.0, 0.5], [1.0, 2.0, 1.5], [3.0, 2.5, 2.0], [1.5, 1.0, 0.5], [2.5, 3.0, 2.5]]
pc_v1, pc_mean, pc_sd, pc_projs = vb.first_pca(PC_ROWS)
PC_V1_GOLDEN = [0.471858, 0.623438, 0.623438]
PC_PROJ_GOLDEN = -1.035107
ck(all(abs(a - b) < 1.0e-6 for a, b in zip(pc_v1, PC_V1_GOLDEN)),
   "pca: the fixed rate rows pin the first eigenvector", str(["%.6f" % x for x in pc_v1]))
proj_row = [1.2, 1.4, 1.1]
z_row = [(proj_row[w] - pc_mean[w]) / pc_sd[w] if pc_sd[w] > 0 else 0.0 for w in range(3)]
proj = sum(pc_v1[w] * z_row[w] for w in range(3))
ck(abs(proj - PC_PROJ_GOLDEN) < 1.0e-6,
   "pca: the fixed candidate pins its projection score", "%.6f" % proj)
L2x2 = vb.cholesky_lower([[4.0, 2.0], [2.0, 3.0]])
ck(abs(L2x2[0][0] - 2.0) < 1.0e-12 and L2x2[0][1] == 0.0
   and abs(L2x2[1][0] - 1.0) < 1.0e-12 and abs(L2x2[1][1] - math.sqrt(2.0)) < 1.0e-12,
   "chol: the fixed 2x2 covariance pins its Cholesky factor",
   str([("%.9f" % x) for row in L2x2 for x in row]))
dist = vb.mahalanobis_distance([2.0, 2.0], [1.0, 1.0], L2x2)
ck(abs(dist - math.sqrt(0.375)) < 1.0e-12,
   "chol: the fixed difference pins the full-covariance distance (sqrt(0.375))", "%.9f" % dist)
# shrinkage fallback at k = 30: word 3 = word 0 + word 1 makes the covariance
# singular, so the unshrunk solve fails and the shrunk solve stays stable
rows30 = [[1.0 + 0.1 * (i % 5), 2.0 + 0.2 * (i % 3), 0.5 + 0.05 * ((i + 1) % 4),
           3.0 + 0.1 * (i % 5) + 0.2 * (i % 3)] for i in range(30)]
S_raw, _ = vb.shrunk_covariance(rows30, alpha=0.0)
raw_failed = False
try:
    vb.cholesky_lower(S_raw)
except ValueError:
    raw_failed = True
S_shr, mean30 = vb.shrunk_covariance(rows30, alpha=0.1)
shr_ok = False
try:
    L30 = vb.cholesky_lower(S_shr)
    d30 = vb.mahalanobis_distance(rows30[7], mean30, L30)
    shr_ok = d30 >= 0.0
except ValueError:
    shr_ok = False
ck(raw_failed and shr_ok,
   "chol: shrinkage fallback at k = 30 (unshrunk solve fails on the singular matrix, shrunk solve is stable)")

# 4c. MATTR window pin (Kendro et al. 2025: window 50; the prototype's 100 is
# superseded) and the excess-vocabulary list (Kobak et al. 2025, figure S6) ----
ck(vb.MATTR_WINDOW == 50 and len(set(vb.EXCESS_WORDS)) == 291,
   "rows: MATTR window pins at 50 and the excess list pins at 291 words (Kobak figure S6)")
toks_m = ["w%d" % (i % 13) for i in range(200)]
manual = vb.sample_mean([len(set(toks_m[i:i + 50])) / 50.0 for i in range(151)])
ck(abs(vb._mattr(toks_m) - manual) < 1.0e-12,
   "rows: MATTR equals the mean type-token ratio over consecutive 50-token windows")
excess_text = " ".join(["plain"] * 1998 + ["delve", "intricate"])
excess_vals = vb.values(vb.scan(excess_text), ref={})
ck(excess_vals["L10-15"] == 1.0,
   "rows: two excess words in 2,000 tokens read 1.0 per 1,000 words", str(excess_vals["L10-15"]))

# 4c2. W1 norm rows (AoA, VAD, LM, LSM; report-only) ---------------------------
aoa = vb.norm_table("aoa")
vad = vb.norm_table("vad")
ck(isinstance(aoa, dict) and len(aoa) == 31105
   and isinstance(vad, dict) and len(vad) == 13802,
   "norms: the shipped AoA (31,105 words) and VAD (13,802 words) tables load",
   "%s / %s" % (len(aoa or {}), len(vad or {})))
ck(abs(vb.aoa_late_cut() - 13.2) < 1.0e-9,
   "norms: the late-acquired cut is computed against the table (upper quartile, 13.2 years)",
   str(vb.aoa_late_cut()))
ck(all(len(t) == 3 and all(1.0 <= x <= 9.0 for x in t) for t in list(vad.values())[:5000]),
   "norms: every VAD entry carries three ratings on the 1-9 scale")
norm_text = "the system report stays simple and clear " * 60
nvals = vb.values(vb.scan(norm_text), ref={})
ck(all(isinstance(nvals[mid], float)
       for mid in ("L2-13", "L2-14", "L2-15", "L2-16", "L2-17", "L2-18")),
   "norms: the six AoA/VAD rows read numbers on ordinary prose",
   str({mid: nvals[mid] for mid in ("L2-13", "L2-14", "L2-15")}))
ck(0.0 <= nvals["L2-14"] <= 1.0 and nvals["L2-16"] >= 0.0,
   "norms: the late-acquired share stays in 0 to 1 and the valence SD is non-negative")
noval = vb.values(vb.scan("123 456 " * 200), ref={})
ck(all(noval[mid] is None
       for mid in ("L2-13", "L2-14", "L2-15", "L2-16", "L2-17", "L2-18")),
   "norms: no in-table token reads None, never a seeded 0.0")
grouped = [w for _name, ws in vb.LSM_GROUPS for w in ws.split()]
ck(sorted(grouped) == sorted(bvp.FUNCTION_WORDS),
   "lsm: the nine style groups partition the 60 function words exactly once",
   "%d grouped" % len(grouped))
fw_mean_fix = {w: 1000.0 / 60 for w in bvp.FUNCTION_WORDS}
ck(abs(vb.lsm_synchrony({w: 1 for w in bvp.FUNCTION_WORDS}, 60, fw_mean_fix) - 1.0) < 1.0e-12
   and vb.lsm_synchrony({}, 0, fw_mean_fix) is None,
   "lsm: identical rates read 1.0, no counts read None")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env_old = os.environ.get("VOICE_LEARNED_DIR")
    os.environ["VOICE_LEARNED_DIR"] = td
    try:
        ck(vb.lm_table() is None
           and vb.values(vb.scan("perhaps risk must " * 200), ref={})["L9-17"] is None,
           "lm: an absent user table reads None (unavailable), never an error")
        rows = ["Word,Uncertainty,Litigious,Constraining,Strong_Modal,Weak_Modal"]
        for i in range(1200):
            rows.append("word%d,0,0,0,0,0" % i)
        rows += ["perhaps,3,0,0,0,0", "removed,-1,0,0,0,0", "risk,0,2,0,0,0",
                 "must,0,0,0,1,0", "could,0,0,0,0,2", "bound,0,0,1,0,0"]
        csvp = tdp / "lm.csv"
        csvp.write_text("\n".join(rows) + "\n", encoding="utf-8")
        deriver = PLUGIN_DIR / "learn" / "lm_derive.py"
        rchk = subprocess.run([sys.executable, "-I", str(deriver), str(csvp), "--check"],
                              capture_output=True, text=True)
        ck(rchk.returncode == 0,
           "lm: --check validates the fetched CSV (Word column, category columns, row count)",
           rchk.stderr.strip()[:80])
        bad = tdp / "bad.csv"
        bad.write_text("not a dictionary\n", encoding="utf-8")
        rbad = subprocess.run([sys.executable, "-I", str(deriver), str(bad), "--check"],
                              capture_output=True, text=True)
        ck(rbad.returncode == 2, "lm: --check rejects a non-dictionary CSV with exit 2")
        out = tdp / "lm-derived.json"
        rder = subprocess.run([sys.executable, "-I", str(deriver), str(csvp), "--out", str(out)],
                              capture_output=True, text=True)
        tbl = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        ck(rder.returncode == 0 and "_provenance" in tbl
           and "perhaps" in tbl.get("uncertainty", [])
           and "removed" not in tbl.get("uncertainty", [])
           and "risk" in tbl.get("litigious", [])
           and "bound" in tbl.get("constraining", [])
           and "must" in tbl.get("modal", []) and "could" in tbl.get("modal", []),
           "lm: the deriver keeps values above 0, drops negative removal flags, and merges the modal columns")
        ck(any("Loughran" in line for line in tbl.get("_provenance", [])),
           "lm: the derived table cites Loughran-McDonald in its provenance")
        lm_vals = vb.values(vb.scan("perhaps risk must could bound " * 200), ref={})
        ck(all(lm_vals[mid] is not None and lm_vals[mid] > 0
               for mid in ("L9-17", "L9-18", "L9-19", "L9-20")),
           "lm: the four category rows read rates when the user table exists",
           str({mid: lm_vals[mid] for mid in ("L9-17", "L9-18", "L9-19", "L9-20")}))
    finally:
        if env_old is None:
            os.environ.pop("VOICE_LEARNED_DIR", None)
        else:
            os.environ["VOICE_LEARNED_DIR"] = env_old

# 4c3. W2 lexicon rows (RM, Gamache, attribution, LCM/PD, eMFD; report-only) ----
rm_t = vb.category_table("rm")
gam_t = vb.category_table("gamache")
att_t = vb.attribution_table()
lcm_t = vb.category_table("lcm")
ck(isinstance(rm_t, dict) and len(rm_t) == 96
   and isinstance(gam_t, dict) and len(gam_t) == 52
   and isinstance(att_t, dict) and len(att_t) == 65
   and isinstance(lcm_t, dict) and len(lcm_t) == 7477,
   "lex: the four shipped W2 tables load with their pinned sizes",
   "%s/%s/%s/%s" % (len(rm_t or {}), len(gam_t or {}), len(att_t or {}), len(lcm_t or {})))
ck(set(rm_t.values()) == set(vb.RM_CATEGORIES),
   "lex: the RM table carries exactly the four RM categories", str(set(rm_t.values())))
ck([sum(1 for v in gam_t.values() if v == "promotion"),
    sum(1 for v in gam_t.values() if v == "prevention")] == [27, 25],
   "lex: the Gamache table carries the published 27 promotion and 25 prevention words")
ck(set(lcm_t.values()) == {"dav", "iav", "sv"}
   and all(isinstance(g, tuple) and g for g in att_t.values()),
   "lex: the LCM classes and the attribution groups read their fixed vocabularies")
lex_text = ("see heard felt where inside before after thought knew decided accomplish "
            "avoid risk said reported confirmed abandon abandons abhor abhorred " * 20)
lvals = vb.values(vb.scan(lex_text), ref={})
ck(all(isinstance(lvals[mid], float) for mid in
       ("L2-19", "L2-20", "L2-21", "L2-22", "L2-23", "L2-24", "L9-21", "L9-22")),
   "lex: the eight shipped-table rows read numbers on ordinary prose",
   str({m: lvals[m] for m in ("L2-19", "L2-20", "L2-21", "L2-22")}))
ck(lvals["L2-19"] > 0 and lvals["L2-20"] > 0 and lvals["L2-21"] > 0 and lvals["L2-22"] > 0
   and 0.0 < lvals["L2-23"] <= 1.0 and 0.0 <= lvals["L2-24"] <= 1.0
   and -1.0 <= lvals["L9-21"] <= 1.0 and lvals["L9-22"] > 0,
   "lex: the row values stay in their defined ranges")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env_old = os.environ.get("VOICE_LEARNED_DIR")
    os.environ["VOICE_LEARNED_DIR"] = td
    try:
        ck(vb.emfd_table() is None
           and vb.values(vb.scan("cared unfair " * 200), ref={})["L9-23"] is None,
           "emfd: an absent user table reads None (unavailable), never an error")
        rows = ["word,care_p,fairness_p,loyalty_p,authority_p,sanctity_p"]
        for i in range(3000):
            rows.append("word%d,0.01,0,0,0,0" % i)
        rows += ["cared,0.8,0.05,0.05,0.05,0.05", "unfair,0.05,0.8,0.05,0.05,0.05"]
        csvp = tdp / "emfd.csv"
        csvp.write_text("\n".join(rows) + "\n", encoding="utf-8")
        deriver = PLUGIN_DIR / "learn" / "emfd_derive.py"
        rchk = subprocess.run([sys.executable, "-I", str(deriver), str(csvp), "--check"],
                              capture_output=True, text=True)
        ck(rchk.returncode == 0 and re.search(r"sha256 [0-9a-f]{64}", rchk.stdout),
           "emfd: --check validates the CSV and prints the full source sha256",
           (rchk.stdout + rchk.stderr).strip()[:80])
        bad = tdp / "bad.csv"
        bad.write_text("not a dictionary\n", encoding="utf-8")
        rbad = subprocess.run([sys.executable, "-I", str(deriver), str(bad), "--check"],
                              capture_output=True, text=True)
        ck(rbad.returncode == 2, "emfd: --check rejects a non-dictionary CSV with exit 2")
        out = tdp / "emfd-derived.json"
        rder = subprocess.run([sys.executable, "-I", str(deriver), str(csvp), "--out", str(out)],
                              capture_output=True, text=True)
        tbl = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        ck(rder.returncode == 0 and "_provenance" in tbl
           and len(tbl.get("words", [])) == 3002
           and re.search(r"sha256 [0-9a-f]{64}", rder.stdout),
           "emfd: the deriver writes the foundation table and prints the full source sha256")
        evals = vb.values(vb.scan("cared unfair " * 200), ref={})
        ck(evals["L9-23"] is not None and evals["L9-23"] > evals["L9-24"],
           "emfd: the care row dominates on care-heavy text",
           str({m: evals[m] for m in ("L9-23", "L9-24")}))
        mass = sum(evals[m] for m in ("L9-23", "L9-24", "L9-25", "L9-26", "L9-27"))
        ck(abs(mass - 1.0) < 1.0e-12, "emfd: the five foundation proportions sum to 1")
    finally:
        if env_old is None:
            os.environ.pop("VOICE_LEARNED_DIR", None)
        else:
            os.environ["VOICE_LEARNED_DIR"] = env_old

# 4d. MMD two-sample goldens (P84; delta2; owner-approved 2026-11-27) ----------
GOLD_A = [[0.0, 0.0, 2.0], [0.2, 0.1, 1.8], [0.1, 0.2, 2.2]]
GOLD_B = [[4.0, 5.0, 0.5], [4.2, 4.8, 0.3], [3.8, 5.2, 0.7], [4.1, 4.9, 0.4]]
mmd = vb.mmd_two_sample(GOLD_A, GOLD_B)
ck(mmd is not None and abs(mmd["distance"] - 0.85163739) < 1.0e-7,
   "mmd: the fixed matrices pin the squared MMD distance (Python 3.11.15 run)",
   str(mmd and mmd["distance"]))
ck(abs(mmd["null_ci_low"] - 0.00052637) < 1.0e-8
   and abs(mmd["null_ci_high"] - 0.01221897) < 1.0e-8
   and abs(mmd["null_mean"] - 0.00587241) < 1.0e-8,
   "mmd: the fixed matrices pin the human-human CI bounds (200 seeded resamples)",
   str((mmd["null_ci_low"], mmd["null_ci_high"], mmd["null_mean"])))
ck(mmd["beyond"] is True and mmd["units_cand"] == 3 and mmd["units_ref"] == 4
   and mmd["features"] == 3 and mmd["null_units"] == 4,
   "mmd: the verdict, unit counts, and feature count are pinned")
ck(vb.mmd_two_sample([], GOLD_B) is None and vb.mmd_two_sample(GOLD_A, []) is None,
   "mmd: an empty sample reads None, never a made-up distance")
segs = vb.mmd_segments(" ".join(["w%d" % (i % 7) for i in range(12)]), words=5)
ck([len(part) for part in segs] == [5, 5],
   "mmd: segmentation cuts full 500-token chunks and drops the remainder")
fv = vb.mmd_feature_vector({"L1-8": 1.5, "L2-4": None})
ck(len(fv) == len(vb.MMD_FEATURE_ROWS) == 24 and fv[0] == 1.5 and fv[2] == 0.0,
   "mmd: the feature vector is the fixed 24-row battery vector; None reads 0.0")

# 4e. Variability row goldens (P84 section 6.2 and P86; delta4; rows
# L10-16 / L10-17; report path only, never the gate) ---------------------------
import random as _random
_rng = _random.Random(5)
VAR_ROWS = [[round(_rng.uniform(0.0, 5.0 + (2.0 if i < 20 else 6.0)), 4) for _ in range(20)]
            for i in range(40)]
_var_mean = [vb.sample_mean([r[w] for r in VAR_ROWS]) for w in range(20)]
_var_sd = [vb.sample_sd([r[w] for r in VAR_ROWS]) for w in range(20)]
VAR_Z = [[(r[w] - _var_mean[w]) / _var_sd[w] if _var_sd[w] > 0 else 0.0 for w in range(20)]
         for r in VAR_ROWS]
VAR_CAND = [[round(_rng.uniform(2.0, 2.4), 4) + 0.001 * w for w in range(20)] for _i in range(10)]
VAR_CAND_Z = [[(r[w] - _var_mean[w]) / _var_sd[w] if _var_sd[w] > 0 else 0.0 for w in range(20)]
              for r in VAR_CAND]
v_ref = vb.var_v(VAR_Z)
ck(abs(v_ref - 20.0) < 1.0e-9,
   "var: V of the z-scored reference pool pins at the feature count (20.0)", str(v_ref))
null = vb.var_null(VAR_Z, VAR_ROWS)
ck(null is not None and abs(null["v_lo"] - 0.753432) < 1.0e-6
   and abs(null["v_hi"] - 1.216457) < 1.0e-6
   and abs(null["sl_lo"] - 0.737244) < 1.0e-6 and abs(null["sl_hi"] - 1.302521) < 1.0e-6
   and abs(null["ss_lo"] - 0.587201) < 1.0e-6 and abs(null["ss_hi"] - 1.633815) < 1.0e-6
   and null["seed"] == vb.VAR_SEED == 20261127,
   "var: the recorded-seed null pins the V1 CI bounds and the two V2 intervals",
   str(null))
sl_ref, ss_ref = vb.var_reduction(VAR_ROWS)
ck(abs(sl_ref - 2.946987) < 1.0e-6 and abs(ss_ref - 2.619303) < 1.0e-6,
   "var: the m_d and s_d reductions pin on the fixed matrix")
r_v, r_sl, r_ss = vb.var_ratios(VAR_CAND_Z, VAR_CAND, round(v_ref, 6),
                                round(sl_ref, 6), round(ss_ref, 6))
ck(abs(r_v - 0.001978) < 1.0e-6 and abs(r_sl - 0.043302) < 1.0e-6
   and abs(r_ss - 0.047107) < 1.0e-6,
   "var: the two ratios pin for the compressed candidate pool (R_V, R_SL, R_SS)",
   "%.6f %.6f %.6f" % (r_v, r_sl, r_ss))
ck(vb.var_verdict(r_v, null["v_lo"], null["v_hi"]) == "below"
   and vb.var_verdict(1.0, null["v_lo"], null["v_hi"]) == "inside"
   and vb.var_verdict(2.0, null["v_lo"], null["v_hi"]) == "above",
   "var: the verdict sits below / inside / against the stored interval, never a bare AI verdict")
ck(len(vb.VAR_FEATURE_ROWS) == 18 and len(vb.var_feature_vector(
    {"n": 100, "n_contra": 1, "lens": [5, 7]}, {"L1-1": 1.0})) == 20,
   "var: the fixed 20-feature vector (18 catalog rows + contraction rate + sentence-length SD)")
segs_rule = vb.variability_segments(
    "Short one. Another short sentence. " * 30)
ck(all(len(seg) >= 20 for seg in segs_rule) or not segs_rule,
   "var: segments under 20 sentences are discarded")

# 5. Battery goldens on a synthetic corpus -------------------------------------
# The whole golden block runs against a fresh empty learned dir: the in-repo
# humanizer/learned/ (or a legacy VOICE_LEARNED_DIR value) must never leak a
# user table or a parse row into the pinned golden values.
_GOLDEN_SAVED = os.environ.get("VOICE_LEARNED_DIR")
_GOLDEN_TD = tempfile.TemporaryDirectory()
os.environ["VOICE_LEARNED_DIR"] = _GOLDEN_TD.name
NOUNS = ("system engine report market pattern measure sample signal model document writer reader "
         "process result profile sentence corpus method study answer network service dataset").split()
VERBS = "shows uses needs gives takes makes finds keeps holds moves reads writes tests tracks adds".split()
ADJS = "simple clear short long fast slow stable rough exact useful common rare public local early late".split()
PP = "shown used needed given taken made found kept held moved read written tested tracked".split()


def sent(r):
    kind = r.randrange(12)
    if kind == 0:
        return "The %s %s the %s %s." % (r.choice(NOUNS), r.choice(VERBS), r.choice(ADJS), r.choice(NOUNS))
    if kind == 1:
        return "We %s the %s because our %s %s it, and we don't %s the %s." % (
            r.choice(VERBS), r.choice(NOUNS), r.choice(NOUNS), r.choice(VERBS), r.choice(VERBS), r.choice(NOUNS))
    if kind == 2:
        return "You can %s the %s when you %s the %s; it's %s." % (
            r.choice(VERBS), r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS), r.choice(ADJS))
    if kind == 3:
        return "Does the %s %s the %s? It %s %s %ss." % (
            r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS), r.choice(VERBS), r.choice(ADJS), r.choice(NOUNS))
    if kind == 4:
        return "The %s may %s the %s, but it might not %s the %s." % (
            r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS))
    if kind == 5:
        return "Because the %s %s the %s, the %s %s %s %s when the %s %s." % (
            r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS), r.choice(NOUNS), r.choice(VERBS),
            r.choice(ADJS), r.choice(NOUNS), r.choice(NOUNS), r.choice(VERBS))
    if kind == 6:
        return "The %s %s three things: %s, %s, and %s." % (
            r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS), r.choice(NOUNS), r.choice(NOUNS))
    if kind == 7:
        return "The %s was %s by the %s, and the %s was %s in the %s." % (
            r.choice(NOUNS), r.choice(PP), r.choice(NOUNS), r.choice(NOUNS), r.choice(PP), r.choice(NOUNS))
    if kind == 8:
        return "The %s %s the %s; the %s %s it (see the %s)." % (
            r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS), r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS))
    if kind == 9:
        return "If the %s %s the %s, it %s the %s until the %s %s the %s." % (
            r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS),
            r.choice(NOUNS), r.choice(VERBS), r.choice(NOUNS))
    if kind == 10:
        return "The %s %s %s the %s--the %s %s it." % (
            r.choice(NOUNS), r.choice(VERBS), r.choice(ADJS), r.choice(NOUNS), r.choice(NOUNS), r.choice(VERBS))
    return "- The %s %s the %s." % (r.choice(NOUNS).title(), r.choice(VERBS), r.choice(NOUNS))


def build_synthetic(n_words, seed):
    r = random.Random(seed)
    paras, count, i = [], 0, 0
    while count < n_words:
        i += 1
        if i % 8 == 0:
            p = "## %s %s" % (r.choice(NOUNS).title(), r.choice(NOUNS).title())
        elif i % 5 == 0:
            p = "\n".join(sent(r) for _ in range(r.randint(2, 4)))
        else:
            p = " ".join(sent(r) for _ in range(r.randint(2, 6)))
        paras.append(p)
        count += len(bvp.WORD_RE.findall(p))
    return "\n\n".join(paras)


DOC_TEXTS = [build_synthetic(1000, 900 + i) for i in range(5)]
CAND_TEXT = build_synthetic(1000, 777)
accs = [vb.scan(t, phrases=True, tri=True) for t in DOC_TEXTS]
docs_fw = [vb.fw_counts(a) for a in accs]
pooled = vb.pooled_counts(docs_fw)
fw_pooled = dict(zip(vb.FUNCTION_WORDS, pooled))
tri_pooled = vb.tri_merge([a["tri"] for a in accs])
window = int(round(vb.median([float(a["n"]) for a in accs])))
fw_rows = []
for t in DOC_TEXTS:
    toks = [w.lower() for w in bvp.WORD_RE.findall(t)]
    counts = {w: 0 for w in bvp.FUNCTION_WORDS}
    for w in toks:
        if w in counts:
            counts[w] += 1
    base = len(toks)
    fw_rows.append({w: counts[w] * 1000.0 / base for w in bvp.FUNCTION_WORDS})
mean = {w: sum(row[w] for row in fw_rows) / len(fw_rows) for w in bvp.FUNCTION_WORDS}
sd = {w: vb.sample_sd([row[w] for row in fw_rows]) for w in bvp.FUNCTION_WORDS}
rows0 = [vb.values(a, ref=vb.ref_block(mean, sd, fw_pooled, None, tri_pooled, 5), window=window)
         for a in accs]
col71 = [r["L7-1"] for r in rows0]
col72 = [r["L7-2"] for r in rows0]
reg = {"L7-1": (vb.sample_mean(col71), vb.sample_sd(col71)),
       "L7-2": (vb.sample_mean(col72), vb.sample_sd(col72)),
       "range": vb.sample_sd(col71)}
full_rows = [vb.values(a, ref=vb.ref_block(mean, sd, fw_pooled, reg, tri_pooled, 5), window=window)
             for a in accs]
cand_vals = vb.run(CAND_TEXT, ref=vb.ref_block(mean, sd, fw_pooled, reg, tri_pooled, 5), window=window)
golden_payload = json.dumps({mid: (round(v, 6) if isinstance(v, float) else v)
                             for mid, v in sorted(cand_vals.items())}, sort_keys=True)
GOLDEN_SHA = "f8e30adafd4ec666c76634467e178f378fb4a4577a78061ca6a66b0d4572c9ef"
got_sha = hashlib.sha256(golden_payload.encode("utf-8")).hexdigest()
ck(got_sha == GOLDEN_SHA,
   "goldens: the candidate battery row pins its SHA-256 (117 rounded values, Python 3.11.15 run)",
   got_sha)
ck(abs(cand_vals["L4-1"] - 11.010870) < 1.0e-6 and abs(cand_vals["L11-4"] - 0.511455) < 1.0e-6,
   "goldens: named floats (mean sentence length 11.010870, Jensen-Shannon 0.511455)",
   "%.6f / %.6f" % (cand_vals["L4-1"], cand_vals["L11-4"]))
det2 = vb.run(CAND_TEXT, ref=vb.ref_block(mean, sd, fw_pooled, reg, tri_pooled, 5), window=window)
ck(det2 == cand_vals, "goldens: two battery runs on the same text agree exactly")
ck(vb.values(vb.scan(CAND_TEXT), ref={})["L11-4"] is None,
   "goldens: L11 distances read None without a reference (never a made-up 0)")
if _GOLDEN_SAVED is None:
    os.environ.pop("VOICE_LEARNED_DIR", None)
else:
    os.environ["VOICE_LEARNED_DIR"] = _GOLDEN_SAVED
_GOLDEN_TD.cleanup()

# 6. Profile battery section ---------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env = {**os.environ, "VOICE_LEARNED_DIR": str(tdp / "learned")}
    (tdp / "learned").mkdir()
    samples = tdp / "samples"
    samples.mkdir()
    for i, text in enumerate(DOC_TEXTS):
        (samples / ("s%d.md" % (i + 1))).write_text(text, encoding="utf-8")
    cand = tdp / "cand.md"
    cand.write_text(CAND_TEXT, encoding="utf-8")
    rbp = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / "build_voice_profile.py"),
                          str(samples), "--out", str(tdp / "learned" / "profile.json")],
                         capture_output=True, text=True, env=env)
    prof = json.loads((tdp / "learned" / "profile.json").read_text(encoding="utf-8"))
    batt = prof.get("battery") or {}
    ck(rbp.returncode == 0 and batt.get("docs") == 5 and isinstance(batt.get("window_words"), int),
       "profile: the battery section carries the document count and the window size")
    meas = batt.get("measures") or {}
    shape_bad = [mid for mid, st in meas.items()
                 if not ({"mean", "sd", "min", "max", "k"} <= set(st) and st["k"] >= 2)]
    ck(len(meas) >= 55 and not shape_bad,
       "profile: per-measure mean, sample deviation, min, max, and k are stored",
       "%d stored, bad %s" % (len(meas), shape_bad[:3]))
    sd_bad = []
    for w, v in prof["function_words"]["stddev"].items():
        col = [row[w] for row in fw_rows]
        mu = sum(col) / len(col)
        want = math.sqrt(sum((x - mu) ** 2 for x in col) / (len(col) - 1))
        if abs(v - want) > 1.0e-6:
            sd_bad.append(w)
    ck(not sd_bad, "profile: function_words stores the SAMPLE deviation, divide by k - 1 (AM-04)",
       str(sd_bad[:3]))
    lh = batt.get("levels_holdout") or {}
    ck(sorted(lh.keys()) == sorted(vb.LEVELS) and all(isinstance(v, int) for v in lh.values()),
       "profile: per-level holdout outside counts are stored", str(lh))
    rank = batt.get("rank") or {}
    ck(rank.get("measure") == "L11-4" and len(rank.get("d") or []) == 5,
       "profile: the rank vector holds one leave-one-out distance per document")
    pca_side = json.loads((tdp / "learned" / "profile-pca.json").read_text(encoding="utf-8"))
    chol_side = json.loads((tdp / "learned" / "profile-covariance.json").read_text(encoding="utf-8"))
    ck(pca_side.get("k") == 5 and len(pca_side.get("v1") or []) == 60
       and isinstance(pca_side.get("proj_sd"), float),
       "profile: profile-pca.json carries the eigenvector and the projection band (5 documents)")
    ck(chol_side.get("k") == 5 and 2 <= len(chol_side.get("words") or []) <= 60
       and len((chol_side.get("band") or {}).get("distances") or []) == 5
       and chol_side.get("alpha") == 0.1,
       "profile: profile-covariance.json carries the shrinkage factor and the leave-one-out band",
       "words kept %d" % len(chol_side.get("words") or []))
    ck("L7-6" in meas and "L11-11" in meas and "L2-5" in meas,
       "profile: the axes and MATTR store per-measure bands like every other row")
    refw = (batt.get("reference") or {})
    ck(len(refw.get("fw_pooled") or []) == 60 and len(refw.get("docs_fw")) == 5
       and len(refw.get("docs_words")) == 5
       and sum(refw.get("fw_pooled") or []) == sum(sum(r) for r in refw.get("docs_fw") or []),
       "profile: the pooled reference rows carry 60-word counts per document and pooled")
    # report renderer against the built profile
    rrep = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / "voice_battery_report.py"),
                           str(cand), "--profile", str(tdp / "learned" / "profile.json")],
                          capture_output=True, text=True, env=env)
    out1 = rrep.stdout
    level_lines = [l for l in out1.splitlines() if re.match(r"^L\d+ ", l)]
    ck(rrep.returncode == 0 and len(level_lines) == 11,
       "report: eleven level blocks print, exit 0", str(len(level_lines)))
    ck(out1.startswith("voice fit  (reference: 5 documents)")
       and out1.rstrip().endswith("rank false alarm 1 of 6"),
       "report: the header names the reference and the length note closes with the false alarm")
    ck("overall: " in out1 and "length: " in out1 and not re.search(r"\bfit [0-9]+\.[0-9]", out1),
       "report: overall band and length note present, no decimal fit score")
    rrep2 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / "voice_battery_report.py"),
                            str(cand), "--profile", str(tdp / "learned" / "profile.json")],
                           capture_output=True, text=True, env=env)
    ck(rrep2.returncode == 0 and rrep2.stdout == out1,
       "report: two runs print byte-identical text")
    ck("L7-6 function-word PCA projection" in out1 and "L11-11 full-covariance Delta" in out1
       and "by the stored leave-one-out distances" in out1,
       "report: the two axis rows print, L11-11 with its leave-one-out rank line")
    ck("L11-12 (needs --samples" in out1,
       "report: L11-12 reads n/a without --samples with the defined reason")
    rj = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / "voice_battery_report.py"),
                         str(cand), "--profile", str(tdp / "learned" / "profile.json"), "--json"],
                        capture_output=True, text=True, env=env)
    jrep = json.loads(rj.stdout)
    ck(rj.returncode == 0 and jrep.get("overall") in ("inside", "near the edge", "outside")
       and "L11-8" in " ".join(jrep.get("suppressed") or []),
       "report: --json carries the overall band and lists L11-8 as suppressed without --samples")
    sup_join = " ".join(jrep.get("suppressed") or [])
    ck("L9-17" in sup_join and "unavailable" in sup_join,
       "report: the LM rows read unavailable with the defined note when the user table is absent")
    ck("L9-23" in sup_join and "eMFD" in sup_join,
       "report: the eMFD rows read unavailable with the defined note when the user table is absent")
    # fail-open: no profile at all
    env_np = {**os.environ, "VOICE_LEARNED_DIR": str(tdp / "absent")}
    rnp = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / "voice_battery_report.py"),
                          str(cand)], capture_output=True, text=True, env=env_np)
    ck(rnp.returncode == 0 and "no profile at" in rnp.stdout and "overall: n/a" in rnp.stdout,
       "report: fail-open with no profile, exit 0, defined note, overall n/a")
    # usage errors
    rerr = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / "voice_battery_report.py"),
                           str(tdp / "missing.md")], capture_output=True, text=True, env=env)
    ck(rerr.returncode == 2, "report: a missing candidate file exits 2 (bad usage)")

# 7. Gate fast core ------------------------------------------------------------
MARKER_TEXT = ("The team will unravel the intricate process.\n\n"
               "We prioritize the solace of the reader, and the palpable result stays.\n\n"
               "The scanner loads the rules from the shared module, so the hook and the checker cannot drift.")
CLEAN_TEXT = "The scanner loads the rules from the shared module, so the hook and the checker cannot drift."
fc1 = core.fast_core(MARKER_TEXT)
fc2 = core.fast_core(MARKER_TEXT)
ck(fc1 == fc2 and fc1["marker_counts"].get("unravel") == 1 and fc1["marker_counts"].get("intricate") == 1
   and "tapestry" not in fc1["marker_counts"],
   "gate core: fast_core is deterministic and counts the marker words (tapestry excluded)")
with tempfile.TemporaryDirectory() as td:
    env = {**os.environ, "VOICE_LEARNED_DIR": td, "VOICE_GATE_LOG": str(pathlib.Path(td, "gate.log")),
           "HERMES_HOME": str(pathlib.Path(td, "hermes")),
           "VOICE_RULES_STATE": str(pathlib.Path(td, "rules-state.json")),
           "VOICE_GATE_VECTOR": "off"}
    r = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "gate.py"), "--surface", "public"],
                       input=MARKER_TEXT, capture_output=True, text=True, env=env)
    j = json.loads(r.stdout)
    battery_lines = [ln for ln in j.get("instruction", "").splitlines() if "battery marker" in ln]
    ck(r.returncode == 4 and j["status"] == "fail" and len(battery_lines) == 5
       and j.get("reported", 0) <= 7,
       "gate: a marker text fails with one battery marker line per distinct marker word "
       "(5 markers -> 5 named lines) inside the 7-line cap")
    ck(all(any(w in ln for ln in battery_lines)
           for w in ("unravel", "intricate", "prioritize", "solace", "palpable")),
       "gate: every battery marker line names its own marker word")
    r2 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "gate.py"), "--surface", "public"],
                        input=CLEAN_TEXT, capture_output=True, text=True, env=env)
    ck(r2.returncode == 0 and r2.stdout.strip() == '{"status": "pass", "surface": "public", "tokens_to_model": 0, "instrument": '
       '{"ruleset_version": "1.25.2", "battery_version": "1.3.0", "learned_digests": "none", '
       '"surface": "public", "situation": "public", "profile": "public"}, "measures": {"repeats": 0, "polite": 0.0, "conc_mean": 3.35, "conc_cov": 77.8, "conc_n": [9, 7]}}',
       "gate: the clean pass line stays byte-identical with the battery core loaded")
    # per-hit repair naming pins (1.14.0, short-text wave): one instruction line
    # per break, at most MAX_PATTERNS = 7 reported lines per pass.
    EIGHT_MARKERS = ("The old map shows a fleeting gap. They grapple with the delay. "
                     "The team will unravel the intricate plan.\n\n"
                     "We prioritize the solace of the reader. A palpable hush settled over "
                     "the room. Amidst the noise, the crew shipped.\n\n"
                     "The audit closes in March. The ledger stays clean.")
    r8 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "gate.py"), "--surface", "public"],
                        input=EIGHT_MARKERS, capture_output=True, text=True, env=env)
    try:
        j8 = json.loads(r8.stdout)
        lines8 = j8.get("instruction", "").splitlines()[1:]
        ck(r8.returncode == 4 and j8["status"] == "fail" and j8["hit_count"] == 8
           and j8["reported"] == 7 and j8.get("family_counts") == {"battery marker": 8}
           and len(lines8) == 7 and all(ln.strip().startswith("- ") for ln in lines8),
           "gate: 8 same-family hits report 7 per-break lines (the cap) while "
           "family_counts stays untruncated at 8 (AM-12)")
        named8 = sorted(re.findall(r"L10-1\) '([a-z]+)'", "\n".join(lines8)))
        ck(all("battery marker" in ln for ln in lines8)
           and named8 == ["amidst", "fleeting", "grapple", "intricate",
                          "palpable", "prioritize", "solace"],
           "gate: the 8th same-family break waits for the next pass (unnamed past the cap)",
           str(named8))
    except Exception:
        ck(False, "gate: 8-marker cap JSON parse")
    r1 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "gate.py"), "--surface", "public"],
                        input="The plan will unravel without data.", capture_output=True, text=True, env=env)
    try:
        j1 = json.loads(r1.stdout)
        b1 = [ln for ln in j1.get("instruction", "").splitlines() if "battery marker" in ln]
        ck(r1.returncode == 4 and j1["status"] == "fail" and j1["hit_count"] == 1
           and j1["reported"] == 1 and len(b1) == 1 and "unravel" in b1[0],
           "gate: a single battery marker emits exactly 1 per-break line")
    except Exception:
        ck(False, "gate: single-marker JSON parse")

# 8 + 9. stdlib-only import pins ------------------------------------------------
for name, path, allowed in (
        ("voice_battery", PLUGIN_DIR / "learn" / "voice_battery.py", ALLOWED_IMPORTS),
        # voice_battery_core: math joined in wave 6 (math.isfinite is the
        # ruling's mandated consumer-side band validation; AM-17 law).
        ("voice_battery_core", PLUGIN_DIR / "learn" / "voice_battery_core.py", {"math", "re", "zlib"}),
        ("voice_battery_report", PLUGIN_DIR / "learn" / "voice_battery_report.py", ALLOWED_IMPORTS_REPORT)):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    ck(imported <= allowed, f"stdlib-only: {name} imports stay in the pinned set", str(sorted(imported)))

# 10. Opt-in parse rows and the causal-relation row (W3, issues #271 #272) -------
LONG_TEXT = " ".join(["The team reads the plan and ships the change."] * 40)
CAUSAL_TEXT = LONG_TEXT + " The delay happened because the build failed."
long_toks = vb.scan(LONG_TEXT)["tokens"]
causal_toks = vb.scan(CAUSAL_TEXT)["tokens"]
base_vals = vb.values(vb.scan(LONG_TEXT))
ck(all(base_vals[mid] is None for mid in
       ("L4-17", "L4-18", "L4-19", "L5-11", "L5-12", "L5-13", "L5-14")),
   "parse rows: absent parse table -> every parse row reads None (unavailable, never 0.0)")
ck(base_vals["L5-15"] == 0.0,
   "causal row: a text with no causal token reads 0.0 (the table ships, the count is 0)")
causal_vals = vb.values(vb.scan(CAUSAL_TEXT))
n_causal = sum(1 for w in causal_toks if w in vb.causal_lexicon())
ck(vb.causal_lexicon() is not None and "because" in vb.causal_lexicon()
   and n_causal == 1
   and abs(causal_vals["L5-15"] - 1000.0 * n_causal / len(causal_toks)) < 1.0e-9,
   "causal row: causal-relation density = causal tokens per 1,000 words from the shipped lexicon",
   str(causal_vals["L5-15"]))
key = vb.token_key(long_toks)
ck(key == vb.token_key(list(long_toks)) and key != vb.token_key(causal_toks),
   "parse rows: the token key is stable and text-specific")
with tempfile.TemporaryDirectory() as td:
    saved_env = os.environ.get("VOICE_LEARNED_DIR")
    os.environ["VOICE_LEARNED_DIR"] = td
    try:
        fake = {"rows": {key: {"L4-17": 2.5, "L4-18": 6.0, "L4-19": 2.0,
                               "L5-11": 0.75, "L5-12": 0.5, "L5-13": 1.25,
                               "L5-14": 3.5}}}
        (pathlib.Path(td) / "parse-derived.json").write_text(
            json.dumps(fake), encoding="utf-8")
        lit = vb.values(vb.scan(LONG_TEXT))
        ck(lit["L4-17"] == 2.5 and lit["L4-18"] == 6.0 and lit["L4-19"] == 2.0
           and lit["L5-11"] == 0.75 and lit["L5-12"] == 0.5 and lit["L5-13"] == 1.25
           and lit["L5-14"] == 3.5,
           "parse rows: a stored entry lights exactly its seven rows",
           str({m: lit[m] for m in ("L4-17", "L5-11")}))
        ck(vb.values(vb.scan(CAUSAL_TEXT))["L4-17"] is None,
           "parse rows: another text does not inherit the entry (key match only)")
        vb.write_parse_rows(causal_toks, {"L4-17": 1.0})
        obj = json.loads((pathlib.Path(td) / "parse-derived.json").read_text(encoding="utf-8"))
        ck(set(obj["rows"]) == {key, vb.token_key(causal_toks)}
           and obj["rows"][key]["L4-18"] == 6.0,
           "parse rows: write merges by key and keeps other entries")
        for i in range(vb.PARSE_TABLE_CAP + 5):
            vb.write_parse_rows(["filler%d" % i], {"L4-17": float(i)})
        obj = json.loads((pathlib.Path(td) / "parse-derived.json").read_text(encoding="utf-8"))
        ck(len(obj["rows"]) == vb.PARSE_TABLE_CAP,
           "parse rows: the table stays bounded to the cap", str(len(obj["rows"])))
    finally:
        if saved_env is None:
            os.environ.pop("VOICE_LEARNED_DIR", None)
        else:
            os.environ["VOICE_LEARNED_DIR"] = saved_env

print(f"\nvoice_battery contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
