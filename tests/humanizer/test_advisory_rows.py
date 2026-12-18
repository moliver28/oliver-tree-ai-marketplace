#!/usr/bin/env python3
"""Wave-6 advisory stylometry rows: the athena ruling test expectations.

Run: python3 tests/humanizer/test_advisory_rows.py
(also loads clean under: python -m unittest tests.humanizer.test_advisory_rows)
Exit 0 = every ruling expectation green.

The rows under test: R-V1 (per-paragraph word-variety MATTR-50 floor) and
R-F1 (per-paragraph stop-list share ceiling), implemented in
learn/voice_battery_core.py (word_variety_lines / function_rate_lines)
and delivered by hooks/gate.py as the ONE additive JSON key
"advisory_lines". Binding spec: the athena wave-6 ruling (2026-12-07,
sections 2-6); every section below pins one of the ruling's 12 test
expectations. Learned-bands-only (AM-17): no embedded defaults; an
absent or invalid band suppresses the key entirely. All fixtures are
synthetic (expectation 12).

The byte-identity goldens (expectations 1-2) were captured from the
pre-wave gate at the wave-6 base (2565f65) with the exact fixture text
and the exact band-state bytes embedded below; the band-state digests
are content-addressed, so the goldens are machine-independent.
"""
import importlib.util
import inspect
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/
GATE = PLUGIN_DIR / "hooks" / "gate.py"
CORE = PLUGIN_DIR / "learn" / "voice_battery_core.py"
BATTERY = PLUGIN_DIR / "learn" / "voice_battery.py"
REPAIR_RANK = PLUGIN_DIR / "learn" / "repair_rank.py"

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


def eol(text):
    return text.replace("\r\n", "\n")


# ---- fixtures (synthetic; expectation 12) ------------------------------------

BAND_MAIN = {
    "format": 1,
    "sources": {
        "harvest-bands": {
            "bands": {
                "word_variety": {"floor": 0.5, "min_tokens": 50,
                                 "quantile": 0.1, "k": 12},
                "function_rate": {"ceiling": 0.45, "min_tokens": 50,
                                  "quantile": 0.9, "k": 12},
            }
        }
    },
}

BAND_CAP = {
    "format": 1,
    "sources": {
        "harvest-bands": {
            "bands": {
                "word_variety": {"floor": 0.5, "min_tokens": 50,
                                 "quantile": 0.1, "k": 12},
            }
        }
    },
}

BAND_SIT = {
    "format": 1,
    "sources": {
        "harvest-bands": {
            "bands": {
                "word_variety@blog": {"floor": 0.5, "min_tokens": 50,
                                      "quantile": 0.1, "k": 12},
            }
        }
    },
}

BAND_K9 = {
    "format": 1,
    "sources": {
        "harvest-bands": {
            "bands": {
                "word_variety": {"floor": 0.5, "min_tokens": 50,
                                 "quantile": 0.1, "k": 9},
            }
        }
    },
}

BAND_NAN = {
    "format": 1,
    "sources": {
        "harvest-bands": {
            "bands": {
                "word_variety": {"floor": float("nan"), "min_tokens": 50,
                                 "quantile": 0.1, "k": 12},
            }
        }
    },
}

BAND_MIN49 = {
    "format": 1,
    "sources": {
        "harvest-bands": {
            "bands": {
                "word_variety": {"floor": 0.5, "min_tokens": 49,
                                 "quantile": 0.1, "k": 12},
            }
        }
    },
}


def state_bytes(state):
    """The exact state-file bytes: sorted-key JSON, LF, so the learned
    digest the gate stamps is stable across machines and runs."""
    return json.dumps(state, indent=2, sort_keys=True).encode("utf-8")


_P1 = ("The cat sat on the mat and the dog sat on the log and the fox sat on"
       " the box. The cat sat on the mat and the dog sat on the log and the"
       " hen sat on the pen. The cat sat on the mat and the dog sat on the"
       " log and the pig sat on the twig.")
_P2 = ("The bee flew to the tree and the ant ran to the hill and the moth"
       " hid in the silk. The bee flew to the tree and the ant ran to the"
       " hill and the bug hid in the bark. The bee flew to the tree and the"
       " ant ran to the hill and the elk hid in the fern.")
_P3 = ("The cat sat on the mat and the dog sat on the log and the owl sat on"
       " the rail. The cat sat on the mat and the dog sat on the log and the"
       " owl sat on the rail and the deer stood quite still near the fence"
       " corner.")

FIXTURE_PASS = _P1 + "\n\n" + _P2
FIXTURE_FAIL = FIXTURE_PASS + "\n\nThe audit tapestry shows the plan."
FIXTURE_INDEX = _P1 + "\n\n## Field notes\n\n" + _P3

_CAP_PARAS = [
    ("The crow hopped on the fence and the wren hid in the vine and the"
     " finch sat on the wire. The crow hopped on the fence and the wren hid"
     " in the vine and the dove sat on the shed. The crow hopped on the"
     " fence and the wren hid in the vine and the hawk sat on the post."),
    ("The trout swam in the creek and the frog sat on the rock and the newt"
     " hid in the reed. The trout swam in the creek and the frog sat on the"
     " rock and the gull hid in the sedge. The trout swam in the creek and"
     " the frog sat on the rock and the eel hid in the silt."),
    ("The mare ran in the field and the colt hid in the barn and the lamb"
     " sat in the shade. The mare ran in the field and the colt hid in the"
     " barn and the goat sat in the lane. The mare ran in the field and the"
     " colt hid in the barn and the ox sat in the pen."),
    ("The robin sang in the pine and the sparrow hid in the hedge and the"
     " wren sat in the ivy. The robin sang in the pine and the sparrow hid"
     " in the hedge and the lark sat in the fern. The robin sang in the"
     " pine and the sparrow hid in the hedge and the owl sat in the elm."),
    ("The baker kept the flour in the bin and the cook kept the pans in the"
     " rack. The baker kept the flour in the bin and the cook kept the jars"
     " in the shelf. The baker kept the flour in the bin and the cook kept"
     " the mugs in the crate."),
    ("The smith hit the iron on the block and the boy hit the nail on the"
     " board. The smith hit the iron on the block and the boy hit the peg"
     " on the rail. The smith hit the iron on the block and the boy hit"
     " the clamp on the desk."),
]

FIXTURE_CAP = "\n\n".join(_CAP_PARAS)

# Unit-level paragraphs (one PARA_SPLIT chunk each). UNIT_50 carries exactly
# 50 prose tokens with TTR 0.20; UNIT_49 is its 49-token sibling, whose
# MATTR (10 types / 49 tokens ~ 0.20) would also violate the 0.9 floor if
# the ruled minimum did not suppress it first. RATE_49/RATE_50 carry a
# stop-list share of about 0.53, above the 0.45 ceiling, so the minimum
# law is what decides the 49-token case for both rows.
UNIT_50 = " ".join(["alpha beta gamma delta zeta eta theta iota kappa mu"] * 5)
UNIT_49 = " ".join(["alpha beta gamma delta zeta eta theta iota kappa mu"] * 4) \
    + " alpha beta gamma delta zeta eta theta iota kappa"

RATE_49 = " ".join(["the cat sat on the mat and the dog"] * 5) + " the fox sat log"
RATE_50 = RATE_49 + " runs"

UNIT_BAND = {"floor": 0.9, "min_tokens": 50, "quantile": 0.1, "k": 12.0}
RATE_BAND = {"ceiling": 0.45, "min_tokens": 50, "quantile": 0.9, "k": 12.0}

# ---- pre-wave goldens (captured at 2565f65, before the wave) -----------------

GOLD_PASS_NOSTATE = '{"status": "pass", "surface": "public", "tokens_to_model": 0, "instrument": {"ruleset_version": "1.21.0", "battery_version": "1.3.0", "learned_digests": "none", "surface": "public", "situation": "public", "profile": "public"}, "measures": {"pairs": [[1, 2, 0.7143, 5], [2, 3, 0.7143, 5], [3, 4, 0.0, 0], [4, 5, 0.7778, 7], [5, 6, 0.7778, 7]], "repeats": 10, "mattr": 0.3561, "drop": 0.501, "polite": -0.04, "strat": {"5": 2}, "conc_mean": 4.43, "conc_cov": 68.5, "conc_n": [54, 37]}, "advisory_measures": ["Opener monotony: 6 sentences in a row start with \'the\'; vary the openings.", "Stock phrases: \'tree and the ant\' appears 3 times; keep one, rephrase the rest."]}'

GOLD_FAIL_NOSTATE = '{"status": "fail", "surface": "public", "hit_count": 1, "reported": 1, "instruction_char_budget": 900, "instruction": "REPAIR, DO NOT REWRITE. Patch each named break in place; keep voice, length, and all other text identical. Do not paste the full text back unless the surface forces one final copy.\\n- banned word \'tapestry\' (near: \' in the fern.  The audit tapestry shows the plan.\') -> Rewrite that phrase plainly, in the profile\'s voice, same length intent. [domain: prose]", "instrument": {"ruleset_version": "1.21.0", "battery_version": "1.3.0", "learned_digests": "none", "surface": "public", "situation": "public", "profile": "public"}, "words": 126, "family_counts": {"banned": 1}, "measures": {"pairs": [[1, 2, 0.7143, 5], [2, 3, 0.7143, 5], [3, 4, 0.0, 0], [4, 5, 0.7778, 7], [5, 6, 0.7778, 7], [6, 7, 0.0, 0]], "repeats": 10, "mattr": 0.3579, "drop": 0.4992, "polite": -0.04, "strat": {"5": 2}, "conc_mean": 4.36, "conc_cov": 69.0, "conc_n": [58, 40]}, "advisory_measures": ["Opener monotony: 7 sentences in a row start with \'the\'; vary the openings.", "Stock phrases: \'tree and the ant\' appears 3 times; keep one, rephrase the rest."], "findings": [{"hit": "banned word \'tapestry\' (near: \' in the fern.  The audit tapestry shows the plan.\')", "domain": "prose"}]}'

GOLD_PASS_BAND = '{"status": "pass", "surface": "public", "tokens_to_model": 0, "instrument": {"ruleset_version": "1.21.0", "battery_version": "1.3.0", "learned_digests": {"voice-rules.json": "04f12c42cef0fe9afdbbe7c827925bd61ff48446e51c40e61a7b3a9ac31c7871"}, "surface": "public", "situation": "public", "profile": "public"}, "measures": {"pairs": [[1, 2, 0.7143, 5], [2, 3, 0.7143, 5], [3, 4, 0.0, 0], [4, 5, 0.7778, 7], [5, 6, 0.7778, 7]], "repeats": 10, "mattr": 0.3561, "drop": 0.501, "polite": -0.04, "strat": {"5": 2}, "conc_mean": 4.43, "conc_cov": 68.5, "conc_n": [54, 37]}, "advisory_measures": ["Opener monotony: 6 sentences in a row start with \'the\'; vary the openings.", "Stock phrases: \'tree and the ant\' appears 3 times; keep one, rephrase the rest."], "advisory_lines": ["advisory: para 1 word variety 0.25 is below your floor 0.50 (MATTR, window 50, 60 words)", "advisory: para 1 function-word share 0.55 is above your ceiling 0.45 (33 of 60 words on your stop list)", "advisory: para 2 word variety 0.31 is below your floor 0.50 (MATTR, window 50, 60 words)", "advisory: para 2 function-word share 0.55 is above your ceiling 0.45 (33 of 60 words on your stop list)"]}'

GOLD_FAIL_BAND = '{"status": "fail", "surface": "public", "hit_count": 1, "reported": 1, "instruction_char_budget": 900, "instruction": "REPAIR, DO NOT REWRITE. Patch each named break in place; keep voice, length, and all other text identical. Do not paste the full text back unless the surface forces one final copy.\\n- banned word \'tapestry\' (near: \' in the fern.  The audit tapestry shows the plan.\') -> Rewrite that phrase plainly, in the profile\'s voice, same length intent. [domain: prose]", "instrument": {"ruleset_version": "1.21.0", "battery_version": "1.3.0", "learned_digests": {"voice-rules.json": "04f12c42cef0fe9afdbbe7c827925bd61ff48446e51c40e61a7b3a9ac31c7871"}, "surface": "public", "situation": "public", "profile": "public"}, "words": 126, "family_counts": {"banned": 1}, "measures": {"pairs": [[1, 2, 0.7143, 5], [2, 3, 0.7143, 5], [3, 4, 0.0, 0], [4, 5, 0.7778, 7], [5, 6, 0.7778, 7], [6, 7, 0.0, 0]], "repeats": 10, "mattr": 0.3579, "drop": 0.4992, "polite": -0.04, "strat": {"5": 2}, "conc_mean": 4.36, "conc_cov": 69.0, "conc_n": [58, 40]}, "advisory_measures": ["Opener monotony: 7 sentences in a row start with \'the\'; vary the openings.", "Stock phrases: \'tree and the ant\' appears 3 times; keep one, rephrase the rest."], "advisory_lines": ["advisory: para 1 word variety 0.25 is below your floor 0.50 (MATTR, window 50, 60 words)", "advisory: para 1 function-word share 0.55 is above your ceiling 0.45 (33 of 60 words on your stop list)", "advisory: para 2 word variety 0.31 is below your floor 0.50 (MATTR, window 50, 60 words)", "advisory: para 2 function-word share 0.55 is above your ceiling 0.45 (33 of 60 words on your stop list)"], "findings": [{"hit": "banned word \'tapestry\' (near: \' in the fern.  The audit tapestry shows the plan.\')", "domain": "prose"}]}'

# ---- machinery ----------------------------------------------------------------

core = load_module("wave6_core", CORE)
battery = load_module("wave6_battery_pin", BATTERY)


def run_gate(text, state=None, extra=None, mode=None):
    """One gate subprocess in a fresh temp learned dir. state = the band
    state dict (None = no state file at the path)."""
    td = tempfile.TemporaryDirectory()
    tdp = pathlib.Path(td.name)
    learned = tdp / "learned"
    learned.mkdir()
    sp = tdp / "voice-rules.json"
    if state is not None:
        sp.write_bytes(state_bytes(state))
    env = {k: v for k, v in os.environ.items()
           if k not in ("VOICE_GATE_MODE", "VOICE_GATE_EXCEPTIONS",
                        "VOICE_RULES_STATE", "VOICE_GATE_VECTOR",
                        "VOICE_LEARNED_DIR", "VOICE_GATE_LOG")}
    env.update({"VOICE_GATE_VECTOR": "off",
                "VOICE_LEARNED_DIR": str(learned),
                "VOICE_RULES_STATE": str(sp),
                "VOICE_GATE_LOG": str(tdp / "gate.log")})
    if mode:
        env["VOICE_GATE_MODE"] = mode
    r = subprocess.run([sys.executable, "-I", str(GATE), "--surface", "public"]
                       + (extra or []),
                       input=text, capture_output=True, text=True, env=env)
    r.td = td
    return r


def gate_row(text, state=None, extra=None, mode=None):
    r = run_gate(text, state, extra, mode)
    row = json.loads(r.stdout)
    return r, row


def write_pair(row):
    """The pair file for --pair-from; the caller unlinks it."""
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(row))
    return pathlib.Path(path)


def adv_idx(lines):
    return [int(re.search(r"para (\d+)", ln).group(1)) for ln in lines]


def _inst_eq(row, base):
    """instrument equality ignoring learned_digests (the band state file
    carries a digest; the empty path reads none)."""
    a = {k: v for k, v in row["instrument"].items() if k != "learned_digests"}
    b = {k: v for k, v in base["instrument"].items() if k != "learned_digests"}
    return a == b


# ---- 1. byte-identity with no band state --------------------------------------

r, row = gate_row(FIXTURE_PASS)
ck(eol(r.stdout.rstrip("\r\n")) == eol(GOLD_PASS_NOSTATE),
   "1: with no band state the pass row is byte-identical to the pre-wave"
   " output",
   f"exit={r.returncode}")
r.td.cleanup()

r, row = gate_row(FIXTURE_FAIL)
ck(eol(r.stdout.rstrip("\r\n")) == eol(GOLD_FAIL_NOSTATE),
   "1: with no band state the fail row is byte-identical to the pre-wave"
   " output",
   f"exit={r.returncode}")
r.td.cleanup()

# ---- 2. with a binding band only advisory_lines moves -------------------------

r, row = gate_row(FIXTURE_FAIL, BAND_MAIN)
ck(r.returncode == 4 and "advisory_lines" in row,
   "2: the band-state fail row carries advisory_lines",
   f"exit={r.returncode}")
base_nostate = json.loads(GOLD_FAIL_NOSTATE)
ck(set(row) - set(base_nostate) == {"advisory_lines"}
   and _inst_eq(row, base_nostate)
   and list(row) == list(base_nostate)[:-1] + ["advisory_lines"] + list(base_nostate)[-1:],
   "2: the fail JSON differs from the no-state scan ONLY by"
   " advisory_lines (status, hit_count, reported, instruction,"
   " family_counts, words, stamp byte-identical; key order pinned, the"
   " additive key sits with the advisory block before findings)",
   f"added={sorted(set(row) - set(base_nostate))}")
r.td.cleanup()

r, row = gate_row(FIXTURE_PASS, BAND_MAIN)
base_nostate = json.loads(GOLD_PASS_NOSTATE)
ck(set(row) - set(base_nostate) == {"advisory_lines"}
   and _inst_eq(row, base_nostate),
   "2: the pass JSON differs from the no-state scan only by"
   " advisory_lines",
   f"added={sorted(set(row) - set(base_nostate))}")
ck(len(row.get("advisory_lines", [])) == 4
   and row["advisory_lines"][0] == "advisory: para 1 word variety 0.25 is"
   " below your floor 0.50 (MATTR, window 50, 60 words)"
   and row["advisory_lines"][1] == "advisory: para 1 function-word share"
   " 0.55 is above your ceiling 0.45 (33 of 60 words on your stop list)"
   and row["advisory_lines"][2].startswith("advisory: para 2 word variety")
   and row["advisory_lines"][3].startswith("advisory: para 2 function-word"),
   "2: the line templates match ruling section 5 exactly (lowest para"
   " index first; within one paragraph variety before rate)",
   str(row.get("advisory_lines")))
r.td.cleanup()

# ---- 2b. situation resolution: @situation band first, else bare, else none ----

r, row = gate_row(FIXTURE_PASS, BAND_SIT)
ck("advisory_lines" not in row,
   "2b: with only a @blog band, the default situation resolves nothing"
   " (suppressed)")
r.td.cleanup()
r, row = gate_row(FIXTURE_PASS, BAND_SIT, extra=["--situation", "blog"])
ck("advisory_lines" in row,
   "2b: the @blog band binds under --situation blog")
r.td.cleanup()

# ---- 3. AM-19 numbering: advisory para N == S-row para N ----------------------

r, row = gate_row(FIXTURE_INDEX, BAND_MAIN)
adv = row.get("advisory_lines", [])
adv_paras = sorted(set(adv_idx(adv)))
instr = row.get("instruction", "")
s_paras = sorted(set(int(m) for m in re.findall(r"\(para (\d+),", instr)))
ck(r.returncode == 4 and 3 in adv_paras and 2 not in adv_paras,
   "3: the advisory indexes count non-empty PARA_SPLIT chunks (the"
   " heading-only run is para 2 with no line; the second prose chunk is"
   ' advisory "para 3")',
   f"adv={adv_paras}")
ck(adv_paras and s_paras and set(s_paras).issubset(adv_paras)
   and 3 in s_paras and 3 in adv_paras,
   "3: the advisory 'para N' equals the S-row '(para N' number for the"
   " same text (every paragraph an S-row names carries the same advisory"
   " number)",
   f"adv={adv_paras} s={s_paras}")
rr = load_module("wave6_repair_rank", REPAIR_RANK)
idx_lines = eol(FIXTURE_INDEX).split("\n")
runs = rr.paragraph_runs(idx_lines)
lines3 = [idx_lines[i] for i in runs[2]]
ck(len(runs) == 3 and len(lines3) == 1
   and "owl sat on the rail" in lines3[0],
   "3: repair_rank.paragraph_runs()[n-1] locates the same lines as the"
   ' advisory "para 3"',
   f"runs={[len(x) for x in runs]}")
r.td.cleanup()

# ---- 4. suppression ------------------------------------------------------------

r, row = gate_row(FIXTURE_FAIL)
ck("advisory_lines" not in row,
   "4: absent state -> no advisory_lines key (gate level)")
r.td.cleanup()

r, row = gate_row(FIXTURE_PASS, BAND_K9)
ck("advisory_lines" not in row,
   "4: k < 10 stored -> no advisory_lines key (the band never binds)")
r.td.cleanup()

r, row = gate_row(FIXTURE_PASS, BAND_NAN)
ck("advisory_lines" not in row,
   "4: NaN floor stored (the loader passes NaN) -> no advisory_lines key")
r.td.cleanup()

r, row = gate_row(FIXTURE_PASS, BAND_MIN49)
ck("advisory_lines" not in row,
   "4: min_tokens < 50 stored -> no advisory_lines key (a smaller stored"
   " value never relaxes the ruled floor)")
r.td.cleanup()

ck(core.word_variety_lines(FIXTURE_PASS, {"floor": True, "min_tokens": 50,
                                          "k": 12.0}) == []
   and core.word_variety_lines(FIXTURE_PASS, {"floor": 0.5, "min_tokens":
                                              True, "k": 12.0}) == []
   and core.word_variety_lines(FIXTURE_PASS, {"floor": 0.5, "min_tokens":
                                              50, "k": True}) == [],
   "4: bool band values never bind (consumer-side; unit level)")
ck(core.word_variety_lines(FIXTURE_PASS, None) == []
   and core.function_rate_lines(FIXTURE_PASS, "junk") == [],
   "4: a non-dict band suppresses the row entirely (unit level)")
ck(core.word_variety_lines(FIXTURE_PASS, {"floor": 1.0, "min_tokens": 50,
                                          "k": 12.0}) == []
   and core.function_rate_lines(FIXTURE_PASS, {"ceiling": 0.0,
                                               "min_tokens": 50,
                                               "k": 12.0}) == [],
   "4: floor/ceiling must satisfy 0 < bound < 1 strictly (unit level)")

# ---- 5. the 50-prose-token floor law -------------------------------------------

got = core.word_variety_lines(UNIT_50, UNIT_BAND)
want = ("advisory: para 1 word variety 0.20 is below your floor 0.90"
        " (MATTR, window 50, 50 words)")
ck(len(got) == 1 and got[0][0] == 1 and got[0][1] == want,
   "5: exactly 50 prose tokens -> the line fires per the math (exact"
   " template)",
   str(got))
ck(core.word_variety_lines(UNIT_49, UNIT_BAND) == [],
   "5: 49 prose tokens -> no variety line (absent, never 0.0)")
ck(core.function_rate_lines(RATE_49, RATE_BAND) == [],
   "5: 49 prose tokens -> no rate line (the would-fire share is"
   " suppressed by the minimum)")
got = core.function_rate_lines(RATE_50, RATE_BAND)
want = ("advisory: para 1 function-word share 0.52 is above your ceiling"
        " 0.45 (26 of 50 words on your stop list)")
ck(len(got) == 1 and got[0][1] == want,
   "5: exactly 50 prose tokens -> the rate line fires with the exact"
   " template",
   str(got))

# ---- 6. the prose filter --------------------------------------------------------

bullet_words = " ".join(UNIT_50.split()[:10])
head_bullets = "## Head\n" + "\n".join("- " + bullet_words for _ in range(5))
ck(core.word_variety_lines(head_bullets, UNIT_BAND) == []
   and core.function_rate_lines(head_bullets, RATE_BAND) == [],
   "6: a chunk that is heading + bullets only -> no line, no computation"
   " (50 exempt tokens never reach the estimators)")

labeled = "Skills: " + " ".join(UNIT_50.split())
ck(len(core.word_variety_lines(labeled, UNIT_BAND)) == 1,
   "6: under the public profile a labeled line is prose (line fires)")
ck(core.word_variety_lines(labeled, UNIT_BAND, profile="resume") == [],
   "6: the resume profile keeps labeled ATS lines out of the prose tokens")

# ---- 7. instrument pin: the byte-identical _mattr mirror ------------------------

src_a = eol(inspect.getsource(core._mattr))
src_b = eol(inspect.getsource(battery._mattr))
ck(src_a == src_b,
   "7: the per-paragraph MATTR mirror is a byte-identical copy of"
   " voice_battery._mattr (sync pin, STOPWORDS precedent)")
ck(core.MATTR_WINDOW == battery.MATTR_WINDOW == 50,
   "7: MATTR_WINDOW stays 50 on both sides (sync pin)")
toks = [w.lower() for w in re.findall(r"[A-Za-z0-9']+", _P1 + " " + _P2)]
ck(core._mattr(toks) == battery._mattr(toks, 50),
   "7: per-paragraph MATTR equality with _mattr(toks, 50) on shared text")
ck(len(core.STOPWORDS) == 119,
   "7: the rate row reads the shared 119-word STOPWORDS (byte-identity"
   " pin lives in test_voice_battery.py)")

# ---- 8. the 5-line cap -----------------------------------------------------------

r, row = gate_row(FIXTURE_CAP, BAND_CAP)
lines = row.get("advisory_lines", [])
ck(len(lines) == 5 and adv_idx(lines) == [1, 2, 3, 4, 5],
   "8: more than 5 violating paragraphs -> exactly 5 lines, lowest para"
   " indices, ascending order",
   f"n={len(lines)} idx={adv_idx(lines)}")
r.td.cleanup()

# ---- 9. modes: the rows ride pass, fail, and skip; exit codes unchanged ---------

r, row = gate_row(FIXTURE_PASS, BAND_MAIN)
ck(r.returncode == 0 and row["status"] == "pass"
   and "advisory_lines" in row,
   "9: pass mode carries advisory_lines, exit 0")
r.td.cleanup()

r, row = gate_row(FIXTURE_FAIL, BAND_MAIN)
ck(r.returncode == 4 and row["status"] == "fail"
   and "advisory_lines" in row,
   "9: fail mode carries advisory_lines, exit 4")
r.td.cleanup()

r, row = gate_row(FIXTURE_PASS, BAND_MAIN, mode="skip")
ck(r.returncode == 0 and row["status"] == "skip"
   and "advisory_lines" in row,
   "9: skip mode carries advisory_lines, exit 0")
r.td.cleanup()

r, row = gate_row(FIXTURE_PASS)
ck(r.returncode == 0 and "advisory_lines" not in row,
   "9: pass mode without bands stays exit 0 with no key")
r.td.cleanup()
r, row = gate_row(FIXTURE_FAIL)
ck(r.returncode == 4 and "advisory_lines" not in row,
   "9: fail mode without bands stays exit 4 with no key")
r.td.cleanup()
r, row = gate_row(FIXTURE_PASS, mode="skip")
ck(r.returncode == 0 and row["status"] == "skip"
   and "advisory_lines" not in row,
   "9: skip mode without bands stays exit 0 with no key")
r.td.cleanup()

r = run_gate("", state=BAND_MAIN)
ck(r.returncode == 2, "9: usage (empty stdin) stays exit 2 with bands")
r.td.cleanup()
r = run_gate("")
ck(r.returncode == 2, "9: usage (empty stdin) stays exit 2 without bands")
r.td.cleanup()

# ---- 10. the improvement report never reads advisory_lines ----------------------

r, pair_row = gate_row(FIXTURE_FAIL, BAND_MAIN)
r.td.cleanup()
pair = dict(pair_row)
pair_path = write_pair(pair)
r, row = gate_row(FIXTURE_PASS, BAND_MAIN,
                  extra=["--pair-from", str(pair_path)])
block_with = row.get("improvement")
r.td.cleanup()
pair_path.unlink()
pair_no_adv = {k: v for k, v in pair.items() if k != "advisory_lines"}
pair_path = write_pair(pair_no_adv)
r, row = gate_row(FIXTURE_PASS, BAND_MAIN,
                  extra=["--pair-from", str(pair_path)])
block_without = row.get("improvement")
r.td.cleanup()
pair_path.unlink()
ck(block_with is not None and block_with == block_without,
   "10: the paired delta block is identical with and without"
   " advisory_lines in the pair file (it never reads the key)",
   f"{block_with!r} vs {block_without!r}")
ck(block_with is not None and "advisory" not in json.dumps(block_with),
   "10: no advisory content enters the improvement block")

# ---- 11. determinism -------------------------------------------------------------

outs = []
for _ in range(2):
    r = run_gate(FIXTURE_PASS, BAND_MAIN)
    outs.append(eol(r.stdout.rstrip("\r\n")))
    r.td.cleanup()
ck(outs[0] == outs[1],
   "11: identical text + identical state -> byte-identical JSON (no"
   " timestamps)")

# ---- 12. privacy -----------------------------------------------------------------

FIXTURE_BLOB = (FIXTURE_PASS + FIXTURE_FAIL + FIXTURE_INDEX + FIXTURE_CAP
                + UNIT_50 + UNIT_49 + RATE_49 + RATE_50)
ck(not re.search(r"(https?://|www\.|@\|\\\\|/)", FIXTURE_BLOB)
   and not re.search(r"\d", FIXTURE_BLOB),
   "12: every fixture is an inline synthetic literal (no URLs, no paths,"
   " no digits, no pool text)")
advisory_src = eol(CORE.read_text(encoding="utf-8"))
advisory_src = advisory_src[advisory_src.index("def _mattr"):]
ck("read_text" not in advisory_src and "open(" not in advisory_src
   and "Path(" not in advisory_src and "subprocess" not in advisory_src,
   "12: the advisory rows are pure (no file I/O in the wave-6 section)")

print(f"\nwave-6 advisory rows: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
