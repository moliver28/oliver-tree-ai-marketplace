#!/usr/bin/env python3
"""Voice-brief builder contract tests (issue #173, wave 1, items 1+2).

The generation-side numeric brief: at the /voice rewrite step the flow
runs learn/voice_brief.py and feeds its two sections as drafting
instructions. Section 1 (numeric targets) machine-computes plain-words
drafting instructions from the user's own stored bands (the
voice-setup chain: pooled bands + layer-2 situation factors); no
invented norms - every number comes from the user's own measurement,
and an absent measurement drops its line (per-line fail-open).
Section 2 (contrastive pairs) sets at most 2 good-shape passages
quoted from the user's private pool (the VOICE_REFERENCE_DIR chain,
runtime-only) against a fixed, labeled synthetic AI-register
counterexample list. The builder is stateless, zero-model,
zero-network, and never touches the gate path; pool text never enters
the repo (pinned by a repo-tree walk for a fixture marker).

Run: python3 tests/humanizer/test_voice_brief.py
(also loads clean under: python -m unittest tests.humanizer.test_voice_brief)
Exit 0 = every contract gate green.

Sections:

A. the numeric-target section
   1. The pooled band renders the exact plain-words lines in the fixed
      table order (every line pinned by its exact text).
   2. The mapping table is fixed and bounded (16 rows, pinned ids).
   3. Per-line fail-open: a band row removed drops exactly its line.
   4. A situation with layer-2 factors shifts the quoted interval by
      the stored factor (the report's pooled base + factor shape).
   5. A fallback situation reads the pooled base with the defined
      note; an unknown situation reads the pooled base too.
B. the contrastive-pairs section
   1. At most 2 pairs from a 3-document synthetic pool.
   2. Deterministic selection: nearest the applied band center (the
      battery's z-score distance; the documented deterministic proxy -
      embeddings cosine is not used, the builder is zero-model and
      zero-network; the pool's stored per-document vectors are the
      document-level fallback). Winner order pinned by hand-built
      deviations, for the situation filter and pooled alike.
   3. The synthetic counterexample list is fixed, closed, and labeled
      (size == MAX_PAIRS == 2; every pair carries the label).
   4. A requested situation with no tagged pool passages falls back to
      the pooled selection with the defined note.
   5. Pool text rides stdout only: the fixture marker prints in the
      output and lands in NO repo file (repo-tree walk).
   6. A long passage quotes 80 words and cuts on a word boundary
      (" ..." tail).
C. fail-open exits
   1. Absent bands AND absent pool: exit 3, exactly the two skip
      lines, no titles, no bullets.
   2. Absent bands, present pool: exit 0, the bands skip line plus a
      built pairs section (the pairs score against the pool's own
      vectors, with the defined note).
   3. Present bands, absent pool: exit 0, the targets section plus the
      pool skip line.
D. determinism + stateless
   1. Two runs on identical inputs print byte-identical output.
   2. The builder writes nothing anywhere (learned dir + pool dir
     snapshot before/after the runs is unchanged; zero state).
   3. The builder never reads a gate key (no VOICE_GATE string).
E. zero gate-path tokens
   1. hooks/gate.py, hooks/voice_check.py, hooks/voice_tells.py are
      byte-identical to the develop head (EOL-normalized sha256 pins).
   2. No gate file carries a voice_brief token.
F. the flow law pins (the docs carry the law)
   1. commands/voice.md: the builder call at the rewrite step, both
      fail-open laws, the rewrite proceeds.
   2. SKILL.md: the same wiring, both laws, the privacy law (pool text
      is runtime-only, never enters the repo).
   3. learned/README.md: the stateless law on the builder.
   4. plugin.yaml lists the builder among the learn tools; README.md
      and PROVENANCE.md carry the rows.
   5. Version parity 1.7.0: SKILL.md frontmatter == plugin.json ==
      marketplace.json, the changelog entry, and the verify.py pin.
G. usage + imports
   1. A whitespace-only --situation is a usage error (exit 2).
   2. An unknown flag is a usage error (exit 2).
   3. The builder imports stdlib only and carries a main().
"""
import ast
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                      # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"                # humanizer/
BUILDER = PLUGIN_DIR / "learn" / "voice_brief.py"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
LEARNED_README = PLUGIN_DIR / "learned" / "README.md"
PLUGIN_YAML = PLUGIN_DIR / "plugin.yaml"
PROVENANCE = REPO_ROOT / "PROVENANCE.md"
README = REPO_ROOT / "README.md"
MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
PLUGIN_JSON = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
CHANGELOG = PLUGIN_DIR / "CHANGELOG.md"
VERIFY_PY = REPO_ROOT / "scripts" / "verify.py"

# The exact skip lines (pinned by the contract suite).
SKIP_BANDS = ("voice-brief: no voice bands are stored (skipping the numeric "
              "targets); run /voice-setup to learn them.")
SKIP_POOL = ("voice-brief: no usable reference pool (skipping the contrastive "
             "pairs); store samples with /voice-setup.")
SKIP_RETRIEVAL = ("voice-brief: no retrieval index beside the reference pool "
                  "(skipping the reference passages); build it with "
                  "learn/voice_retrieval.py --index.")

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.17.0
# (epic #243: the capitalization family and the situation filter); voice_check.py
# keeps its 1.16.3 hash.
GATE_SHA = {
    "gate.py": "b3baae5462470087ba246cf97cbdb1d57b4fc048855724ccb510713c5d72639b",
    "voice_check.py": "835fc923985efce0fa9c9511b87146c9e9fb3e89d5bb7fd2018f77b8e37ef85e",
    "voice_tells.py": "bed641dacaa587572516eb5acd7a005f035410dcc35ad6bc96a11c31250a3ab0",
}

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def eol(text):
    return text.replace("\r\n", "\n")


def sha(path):
    import hashlib
    return hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def run_builder(args, learned=None, ref=None):
    """One builder run against relocated learned + reference dirs
    (-I isolated; the env chain is the only input)."""
    env = {**os.environ}
    env.pop("VOICE_REFERENCE_DIR", None)
    if learned is not None:
        env["VOICE_LEARNED_DIR"] = str(learned)
    if ref is not None:
        env["VOICE_REFERENCE_DIR"] = str(ref)
    try:
        return subprocess.run(
            [sys.executable, "-I", str(BUILDER)] + args,
            capture_output=True, text=True, errors="replace", env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "builder missing")


# ---- synthetic fixture inputs (never real user text) ------------------------
POOLED_ROWS = {
    "L4-1":  {"mean": 14.0, "sd": 3.0, "min": 8.0, "max": 20.0, "k": 6},
    "L4-3":  {"mean": 28.0, "sd": 4.0, "min": 22.0, "max": 34.0, "k": 6},
    "L4-5":  {"mean": 0.10, "sd": 0.02, "min": 0.06, "max": 0.14, "k": 6},
    "L4-6":  {"mean": 0.20, "sd": 0.03, "min": 0.12, "max": 0.28, "k": 6},
    "L1-1":  {"mean": 0.0, "sd": 0.0, "min": 0.0, "max": 0.0, "k": 6},
    "L1-2":  {"mean": 1.2, "sd": 0.5, "min": 0.4, "max": 2.4, "k": 6},
    "L1-8":  {"mean": 1.57, "sd": 0.2, "min": 1.2, "max": 1.9, "k": 6},
    "L2-6":  {"mean": 4.3, "sd": 0.2, "min": 4.0, "max": 4.6, "k": 6},
    "L9-2":  {"mean": 12.0, "sd": 4.0, "min": 5.0, "max": 21.0, "k": 6},
    "L9-3":  {"mean": 8.0, "sd": 3.0, "min": 3.0, "max": 15.0, "k": 6},
    "L9-4":  {"mean": 4.0, "sd": 1.5, "min": 1.5, "max": 7.5, "k": 6},
    "L9-5":  {"mean": 5.0, "sd": 1.0, "min": 3.0, "max": 8.0, "k": 6},
    "L9-11": {"mean": 0.5, "sd": 0.2, "min": 0.2, "max": 0.9, "k": 6},
    "L9-12": {"mean": 1.0, "sd": 0.5, "min": 0.3, "max": 2.0, "k": 6},
    "L9-16": {"mean": 6.0, "sd": 2.0, "min": 2.0, "max": 12.0, "k": 6},
    "L4-10": {"mean": 0.08, "sd": 0.02, "min": 0.05, "max": 0.12, "k": 6},
}

# The exact plain-words lines the pooled fixture band must render, in the
# fixed table order (hand-computed from POOLED_ROWS).
EXPECTED_POOLED = [
    "- Keep most sentences inside 8 to 20 words.",
    "- Keep nearly every sentence at 34 words or fewer.",
    "- Keep sentences over 20 words to about 6 to 14 percent of sentences.",
    "- Keep short sentences of 8 words or fewer near 12 to 28 percent.",
    "- Use no em dashes.",
    "- Use at most 2 exclamation marks per 1,000 words.",
    "- Keep commas near 1.6 per sentence.",
    "- Keep your average word at 4 to 4.6 letters.",
    "- Use I about 5 to 21 times per 1,000 words.",
    "- Use we about 3 to 15 times per 1,000 words.",
    "- Keep hedge words near 1.5 to 7.5 per 1,000 words.",
    "- Keep booster words near 3 to 8 per 1,000 words.",
    "- Keep politeness markers near 0.2 to 0.9 per 1,000 words.",
    "- Keep indirect requests near 0.3 to 2 per 1,000 words.",
    "- Start sentences with you or please in about 2 to 12 of every 100 "
    "sentences.",
    "- Keep passive voice near 5 to 12 percent of sentences.",
]
# The blog situation shifts the L9-4 row by its stored factor (+1.5, the
# report's pooled base + factor shape applied to the whole interval:
# min 1.5 -> 3, max 7.5 -> 9).
EXPECTED_BLOG_HEDGE = "- Keep hedge words near 3 to 9 per 1,000 words."

# Built at runtime so the marker never appears as a repo-file literal
# (the privacy walk below greps every repo file for it).
MARKER = "-".join(["ZQPOOLMARKER", "7f3a"])


def bands_fixture(with_l4_1=True):
    pooled = {k: dict(v) for k, v in POOLED_ROWS.items()}
    if not with_l4_1:
        pooled.pop("L4-1")
    return {
        "format_version": "1.0", "docs": 6, "window_words": 500,
        "pooled": pooled,
        "situations": {
            "blog": {"docs": 3,
                     "bands": {"L9-4": {"mean": 6.0, "sd": 1.0,
                                        "min": 4.0, "max": 9.0, "k": 3}},
                     "factors": {"L9-4": {"factor": 1.5, "k": 3}}},
            "report": {"docs": 1, "bands": {}, "factors": {},
                       "fallback": "pooled band applies (fewer than 3 documents)"},
        },
        "measure_set": "0.9.0",
    }


def write_bands(learned, with_l4_1=True):
    state = learned / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "voice-bands.json").write_text(
        json.dumps(bands_fixture(with_l4_1), indent=2, sort_keys=True) + "\n",
        encoding="utf-8")


def pool_text(lead):
    """A synthetic pool passage: the lead word, the marker, then filler
    to push past the 80-word quote bound (deterministic, no real text)."""
    filler = ("the report keeps plain words short sentences and steady "
              "paragraphs about measured work")
    words = []
    while len(words) < 95:
        words.extend(filler.split())
    return lead + " " + MARKER + " " + " ".join(words)


def pool_vector(situation, dev=None):
    measures = {mid: row["mean"] for mid, row in POOLED_ROWS.items()}
    for mid, val in (dev or {}).items():
        measures[mid] = val
    return {"format_version": 1, "measure_set": "0.9.0",
            "situation": situation, "words": 95, "measures": measures}


def write_pool(ref):
    """Three synthetic pool documents: doc-b sits exactly on the pooled
    means (distance 0), doc-c deviates 2 sd on L9-2, doc-a deviates 6 sd
    on L4-1. doc-a and doc-b carry the blog tag."""
    d = ref / "pool"
    d.mkdir(parents=True, exist_ok=True)
    docs = [
        ("doc-a", pool_text("alpha"), pool_vector(
            "blog", {"L4-1": POOLED_ROWS["L4-1"]["mean"] + 6 * POOLED_ROWS["L4-1"]["sd"]})),
        ("doc-b", pool_text("bravo"), pool_vector("blog")),
        ("doc-c", pool_text("charlie"), pool_vector(
            "linkedin", {"L9-2": POOLED_ROWS["L9-2"]["mean"] + 2 * POOLED_ROWS["L9-2"]["sd"]})),
    ]
    for doc_id, text, vector in docs:
        (d / (doc_id + ".txt")).write_text(text, encoding="utf-8")
        (d / (doc_id + ".json")).write_text(
            json.dumps(vector, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def bullet_lines(out):
    return [ln for ln in out.splitlines() if ln.startswith("- ")]


def titles_in(out):
    return [ln for ln in out.splitlines()
            if ln.startswith("Numeric targets (") or ln.startswith("Contrastive pairs (")]


# A. the numeric-target section ------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned)
    r = run_builder([], learned=learned)
    ck(r.returncode == 0 and "Numeric targets (your own measured bands, pooled):" in r.stdout,
       "targets: a pooled run builds the section (exit 0, plain-words title)",
       f"exit={r.returncode} out={r.stdout[:140]!r}")
    bullets = bullet_lines(r.stdout.split("Contrastive pairs")[0])
    ck(bullets[:len(EXPECTED_POOLED)] == EXPECTED_POOLED,
       "targets: the pooled band renders the exact plain-words lines in the "
       "fixed table order",
       f"got {len(bullets)} bullets, first diff: "
       + str(next((i for i, (a, b) in enumerate(zip(bullets, EXPECTED_POOLED)) if a != b), None)))
    ck(len(bullets) == len(EXPECTED_POOLED),
       "targets: no invented lines beyond the fixed table",
       f"{len(bullets)} vs {len(EXPECTED_POOLED)}")
    ck(SKIP_POOL in r.stdout,
       "targets: an absent pool prints its one skip line (fail-open, exit 0)",
       f"exit={r.returncode} out={r.stdout[:200]!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, with_l4_1=False)
    r = run_builder([], learned=learned)
    bullets = bullet_lines(r.stdout.split("Contrastive pairs")[0])
    ck(r.returncode == 0
       and not any(ln.startswith("- Keep most sentences inside") for ln in bullets)
       and len(bullets) == len(EXPECTED_POOLED) - 1,
       "targets: per-line fail-open - a removed band row drops exactly its "
       "line",
       f"exit={r.returncode} bullets={len(bullets)}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned)
    r = run_builder(["--situation", "blog"], learned=learned)
    bullets = bullet_lines(r.stdout.split("Contrastive pairs")[0])
    ck("Numeric targets (your own measured bands, situation: blog):" in r.stdout,
       "targets: the situation title names the requested situation")
    ck(EXPECTED_BLOG_HEDGE in bullets,
       "targets: the layer-2 factor shifts the quoted interval by the stored "
       "factor (pooled base + factor)",
       str([ln for ln in bullets if "hedge" in ln]))
    ck("- Keep most sentences inside 8 to 20 words." in bullets,
       "targets: rows without a factor keep the pooled numbers")
    ck("note: bands read at situation blog: pooled base + your situation factor"
       in r.stdout,
       "targets: the factor note prints under the title")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned)
    r = run_builder(["--situation", "report"], learned=learned)
    ck("note: no learned factor for situation report; the pooled base applies"
       in r.stdout
       and "- Keep hedge words near 1.5 to 7.5 per 1,000 words." in r.stdout,
       "targets: a fallback situation reads the pooled base with the defined "
       "note")
    r2 = run_builder(["--situation", "resume"], learned=learned)
    ck("note: no learned factor for situation resume; the pooled base applies"
       in r2.stdout
       and "- Keep hedge words near 1.5 to 7.5 per 1,000 words." in r2.stdout,
       "targets: an unknown situation reads the pooled base too (no crash)")

# B. the contrastive-pairs section ----------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    ref = tdp / "ref"
    write_bands(learned)
    write_pool(ref)
    r = run_builder(["--situation", "blog"], learned=learned, ref=ref)
    pair_block = r.stdout.split("Contrastive pairs (")[1] if "Contrastive pairs (" in r.stdout else ""
    pairs = pair_block.count("Pair ")
    ck(r.returncode == 0 and pairs == 2,
       "pairs: at most 2 pairs from a 3-document pool",
       f"exit={r.returncode} pairs={pairs}")
    excerpts = re.findall(r'- Good shape \(from your pool\): "(\S+)', pair_block)
    ck(excerpts == ["bravo", "alpha"],
       "pairs: deterministic selection - nearest the applied band center "
       "first (blog: doc-b then doc-a)",
       str(excerpts))
    ck(pair_block.count("(never copy this)") == 2
       and pair_block.count("Synthetic AI-register counterexample") == 2,
       "pairs: every pair labels the counterexample as synthetic")
    ck(MARKER in r.stdout,
       "pairs: the pool passage quotes at runtime (marker in stdout)")
    ck("ZQNOTEVER 7f3a-dead" not in r.stdout, "pairs: sanity marker absent")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    ref = tdp / "ref"
    write_bands(learned)
    write_pool(ref)
    r = run_builder([], learned=learned, ref=ref)
    pair_block = r.stdout.split("Contrastive pairs (")[1] if "Contrastive pairs (" in r.stdout else ""
    excerpts = re.findall(r'- Good shape \(from your pool\): "(\S+)', pair_block)
    ck(excerpts == ["bravo", "charlie"],
       "pairs: pooled selection spans every tagged document (doc-b then "
       "doc-c)",
       str(excerpts))

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    ref = tdp / "ref"
    write_bands(learned)
    write_pool(ref)
    r = run_builder(["--situation", "report"], learned=learned, ref=ref)
    ck("note: no pool passage carries situation report; the pooled selection "
       "applies" in r.stdout,
       "pairs: a situation with no tagged passages falls back to pooled "
       "selection with the defined note")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    ref = tdp / "ref"
    write_bands(learned)
    write_pool(ref)
    r = run_builder([], learned=learned, ref=ref)
    got = re.search(r'- Good shape \(from your pool\): "(.*)"$',
                    r.stdout, re.MULTILINE)
    ck(bool(got) and got.group(1).count(" ") >= 79 and got.group(1).endswith(" ..."),
       "pairs: a long passage quotes 80 words and cuts on a word boundary",
       (got.group(1)[-30:] if got else "no excerpt"))

# the privacy pin: the pool marker lands in NO repo file
repo_hit = []
for p in sorted(REPO_ROOT.rglob("*")):
    if not p.is_file() or ".git" in p.parts:
        continue
    try:
        if p.stat().st_size > 2_000_000:
            continue
        if MARKER in p.read_text(encoding="utf-8", errors="ignore"):
            repo_hit.append(str(p))
    except Exception:
        continue
ck(not repo_hit,
   "privacy: the pool marker appears in stdout only - no repo file carries "
   "it",
   str(repo_hit[:5]))

# C. fail-open exits --------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r = run_builder([], learned=tdp / "learned")
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    ck(r.returncode == 3 and lines == [SKIP_BANDS, SKIP_RETRIEVAL, SKIP_POOL],
       "fail-open: absent bands, index, and pool answer exit 3 with exactly "
       "the three skip lines (section order)",
       f"exit={r.returncode} lines={lines!r}")
    ck(not titles_in(r.stdout) and not bullet_lines(r.stdout),
       "fail-open: exit 3 carries no section titles and no bullets")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    ref = tdp / "ref"
    write_pool(ref)
    r = run_builder([], learned=learned, ref=ref)
    ck(r.returncode == 0 and SKIP_BANDS in r.stdout and "Pair 1:" in r.stdout
       and "note: no stored bands; the pairs score against the pool's own "
           "vectors." in r.stdout,
       "fail-open: absent bands still build the pairs (the pool's own "
       "vectors score them, with the defined note)",
       f"exit={r.returncode} out={r.stdout[:200]!r}")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned)
    r = run_builder([], learned=learned)
    ck(r.returncode == 0 and SKIP_POOL in r.stdout
       and "- Keep most sentences inside 8 to 20 words." in r.stdout,
       "fail-open: an absent pool still builds the targets",
       f"exit={r.returncode}")

# D. determinism + stateless -------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    ref = tdp / "ref"
    write_bands(learned)
    write_pool(ref)

    def snap(root):
        out = {}
        for p in sorted(root.rglob("*")):
            if p.is_file():
                out[str(p)] = p.read_bytes()
        return out
    before = {"learned": snap(learned), "ref": snap(ref)}
    r1 = run_builder(["--situation", "blog"], learned=learned, ref=ref)
    r2 = run_builder(["--situation", "blog"], learned=learned, ref=ref)
    ck(r1.returncode == 0 and r1.stdout == r2.stdout,
       "determinism: two runs on identical inputs print byte-identical output")
    after = {"learned": snap(learned), "ref": snap(ref)}
    ck(before == after,
       "state: the builder writes nothing (learned + pool snapshot "
       "unchanged)")

# E. zero gate-path tokens ----------------------------------------------------------
for fname, want in GATE_SHA.items():
    p = PLUGIN_DIR / "hooks" / fname
    ck(p.is_file() and sha(p) == want,
       f"gate-path: hooks/{fname} is byte-identical to the develop head",
       f"got={sha(p)[:12] if p.is_file() else 'missing'} want={want[:12]}")
    if p.is_file():
        src = p.read_text(encoding="utf-8", errors="replace")
        for token in ["voice_brief", "voice-brief"]:
            ck(token not in src,
               f"gate-path: hooks/{fname} carries no {token!r} token")
builder_src = BUILDER.read_text(encoding="utf-8") if BUILDER.is_file() else ""
ck(BUILDER.is_file() and "VOICE_GATE" not in builder_src,
   "state: the builder never reads a gate key (zero gate-path involvement)")

# F. the flow law pins ----------------------------------------------------------------
voice = eol(VOICE_MD.read_text(encoding="utf-8")) if VOICE_MD.is_file() else ""
skill = eol(SKILL_MD.read_text(encoding="utf-8")) if SKILL_MD.is_file() else ""
learned_readme = eol(LEARNED_README.read_text(encoding="utf-8")) if LEARNED_README.is_file() else ""
plugin_yaml = eol(PLUGIN_YAML.read_text(encoding="utf-8")) if PLUGIN_YAML.is_file() else ""
provenance = eol(PROVENANCE.read_text(encoding="utf-8")) if PROVENANCE.is_file() else ""
readme = eol(README.read_text(encoding="utf-8")) if README.is_file() else ""
verify_src = eol(VERIFY_PY.read_text(encoding="utf-8")) if VERIFY_PY.is_file() else ""

CALL_MD = '$CLAUDE_PLUGIN_ROOT/learn/voice_brief.py" --situation <situation>'
CALL_SKILL = "$CLAUDE_PLUGIN_ROOT/learn/voice_brief.py --situation <situation>"
LAW_BANDS = "absent bands skip the numeric-target section with one plain line"
LAW_POOL = "an absent or empty pool skips the pairs section with one plain line"

ck(CALL_MD in voice,
   "law: voice.md wires the builder call at the rewrite step")
ck(LAW_BANDS in voice and LAW_POOL in voice,
   "law: voice.md pins both fail-open laws")
ck("the rewrite proceeds unchanged" in voice,
   "law: voice.md pins that the rewrite proceeds when a section skips")
ck(CALL_SKILL in skill,
   "law: SKILL.md wires the builder call")
ck(LAW_BANDS in skill and LAW_POOL in skill,
   "law: SKILL.md pins both fail-open laws")
ck("pool text is runtime-only" in skill and "never enters the repo" in skill,
   "law: SKILL.md pins the privacy law (runtime-only pool text)")
ck("at most 2" in skill and "synthetic AI-register counterexample" in skill,
   "law: SKILL.md pins the bounded pairs and the synthetic label")
ck("learn/voice_brief.py" in learned_readme and "stateless" in learned_readme
   and "runtime-only" in learned_readme,
   "law: learned/README.md carries the stateless builder law")
ck("learn/voice_brief.py" in plugin_yaml,
   "law: plugin.yaml lists the brief builder among the learn tools")
ck("learn/voice_brief.py" in readme and "voice brief" in readme.lower(),
   "law: README.md names the brief builder in the plugin row")
ck("voice brief builder (issue #173" in provenance
   and "items 1+2" in provenance
   and "ordered build line of 2026-11-27" in provenance
   and "gate.py, voice_check.py, voice_tells.py byte-identical to develop"
       in provenance,
   "law: PROVENANCE.md carries the issue #173 wave-1 row")

skill_version = re.search(r"(?m)^version: (.+)$", skill)
mj = json.loads(MARKETPLACE.read_text(encoding="utf-8")) if MARKETPLACE.is_file() else {}
pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8")) if PLUGIN_JSON.is_file() else {}
versions = {skill_version.group(1).strip() if skill_version else None,
            pj.get("version"),
            next((p.get("version") for p in mj.get("plugins", [])
                  if p.get("name") == "humanizer-voice"), None)}
ck(versions == {"1.25.1"},
   "parity: SKILL.md frontmatter == plugin.json == marketplace.json at 1.12.0",
   str(versions))
ck(CHANGELOG.is_file() and "[1.7.0]" in CHANGELOG.read_text(encoding="utf-8"),
   "parity: the changelog carries the 1.7.0 entry")
ck('"1.25.1"' in verify_src,
   "parity: the verify.py pin moves to 1.12.0")

# G. usage + imports -------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r = run_builder(["--situation", "   "], learned=tdp / "learned")
    ck(r.returncode == 2 and r.stderr.strip() != "",
       "usage: a whitespace-only --situation answers exit 2 with one stderr "
       "line",
       f"exit={r.returncode}")
    r2 = run_builder(["--nope"], learned=tdp / "learned")
    ck(r2.returncode == 2, "usage: an unknown flag answers exit 2",
       f"exit={r2.returncode}")

ck(BUILDER.is_file(), "imports: learn/voice_brief.py exists")
if BUILDER.is_file():
    tree = ast.parse(builder_src)
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "importlib.util", "json", "math", "os",
                       "re", "sys", "pathlib"},
       "imports: the builder imports stdlib only (no network, no model "
       "path)", str(sorted(top_imports)))
    ck(any(isinstance(n, ast.FunctionDef) and n.name == "main"
           for n in tree.body),
       "imports: the builder carries a main() (the learn-tool convention)")

print(f"\nvoice brief contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
