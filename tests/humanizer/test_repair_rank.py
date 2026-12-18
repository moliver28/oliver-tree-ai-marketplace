#!/usr/bin/env python3
"""Repair-priority ranker contract tests (issue #173 wave 2, item 4).

The ranker: when the delivery gate fails, the /voice flow runs
learn/repair_rank.py on the gate fail JSON plus the draft text and
repairs all ranked lines in rank order in ONE targeted pass, then
re-gates; the lines beyond the gate's named 7 report as leftovers.
The order is a documented composite
severity: family tier (a fixed closed tier table over every family id
the gate can emit) + classifier-score delta (the trainer's own scoring
math over learned/voice-classifier.json, score(draft) minus score(draft
with the finding's hit lines removed)) + paragraph voice-fit drop (the
battery measured on the finding's paragraphs against the user's own
stored bands, in z units, the brief pair-scoring shape). Every component
fails open with one plain note; suppressed rows (the #169
"suppressed": true key) never rank; the ranker is deterministic,
stateless, zero-model, zero-network, and never touches the gate path.

Run: python3 tests/humanizer/test_repair_rank.py
(also loads clean under: python -m unittest tests.humanizer.test_repair_rank)
Exit 0 = every contract gate green.

Sections:

A. the tier table
   1. The tier values are a closed set (1-3).
   2. Every family id the gate can emit is present: the label families
      derived with the register's own rule (voice_tells.PATTERNS via
      voice_tells._family, imported in this TEST only), the gate-layer
      short ids S1..S6, the battery marker family, and humanizer 11/35.
   3. The gate's own family derivation and the ranker's replication
      agree on every embedded label hit and every gate-layer shape
      (parity pin against hooks/gate.py _family_of, TEST-only import).
   4. The composite weights are the documented constants (pinned), and
      every mapped battery row id exists in the battery spec.
B. ordering pins (hand-built gate fail JSONs + synthetic drafts)
   1. A tier-3 family with a big classifier delta beats a tier-1 family
      with none (rank 1 flips; the composite carries the weights).
   2. Suppressed rows never rank: a suppressed-tagged line and a
      "suppressed": true row are skipped with one plain note.
   3. Equal composites break by gate row order (the report order holds).
   4. With every component absent, the tier alone orders the contract.
   5. The gate instruction lines print verbatim (the gate fix text is
      the contract; the ranker only orders it).
C. classifier parity (the trainer module's own scoring, TEST-only import)
   1. The ranker's replicated score equals the trainer's own math on
      shared synthetic fixtures (exact float parity).
   2. The printed delta equals the trainer score difference between the
      draft and the draft with the finding's hit lines removed.
D. fail-open notes
   1. No classifier artifact: the component drops with the one global
      note; the composite still ranks.
   2. No stored bands: the fit drop drops with the one global note.
   3. A family id outside the tier table: the tier slot drops with a
      per-finding note (never a crash).
   4. Hit lines not found in the draft: the delta slot carries the
      per-finding note.
E. determinism + stateless + zero gate-path
   1. Two runs on identical inputs print byte-identical output.
   2. The ranker writes nothing anywhere (learned dir snapshot
     unchanged); it never reads a gate key and carries no U+2014.
   3. hooks/gate.py, hooks/voice_check.py, hooks/voice_tells.py are
      byte-identical to the develop head (EOL-normalized sha256 pins)
      and carry no ranker token.
F. the flow law pins (the docs carry the law)
   1. commands/voice.md: the ranker call in the gate-fail branch, the
      one-pass law, the leftovers law.
   2. SKILL.md: the same wiring, the one-pass law, the leftovers law,
      and the zero-model law.
   3. learned/README.md: the stateless law on the ranker.
   4. plugin.yaml lists the ranker among the learn tools; README.md and
      PROVENANCE.md carry the rows (the OWNED CONVENTION markers on the
      tier table + the composite weights).
   5. Version parity 1.8.0: SKILL.md frontmatter == plugin.json ==
      marketplace.json, the changelog entry, and the verify.py pin.
G. usage + exit codes + imports
   1. Missing/unreadable --draft: usage exit 2 with one stderr line.
   2. An unreadable or non-fail report: exit 3 with one plain line.
   3. No unsuppressed findings: exit 3 with one plain line.
   4. The ranker imports stdlib only at the top level and carries a
      main() (the learn-tool convention).
"""
import ast
import hashlib
import importlib.util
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
RANKER = PLUGIN_DIR / "learn" / "repair_rank.py"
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

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.17.0
# (epic #243: the capitalization family and the situation filter); voice_check.py
# stays byte-identical to the wave-6 base (2565f65, PR #199 head).
GATE_SHA = {
    "gate.py": "a902e4a1e15f94f71d7efcf4eb5fdebeca17355edbf08d3f7bad8f980aa2a80e",
    "voice_check.py": "560061d3da07f1e7702ada17bb2b871442d4cca629d46c9603d0575fdf443094",
    "voice_tells.py": "1f21503e9407be06bff4f079ad34f34606f215ce34619b2c3a09633fe5b49193",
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
    return hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# TEST-only imports of the register, the gate adapter, the trainer, and
# the battery (the ranker module itself never imports the trainer).
vt = load_module("voice_tells_ranktest", PLUGIN_DIR / "hooks" / "voice_tells.py")
gate = load_module("gate_ranktest", PLUGIN_DIR / "hooks" / "gate.py")
trainer = load_module("trainer_ranktest",
                      PLUGIN_DIR / "learn" / "train_voice_classifier.py")
battery = load_module("battery_ranktest",
                      PLUGIN_DIR / "learn" / "voice_battery.py")


def run_ranker(args, learned=None, inp=None):
    """One ranker run against a relocated learned dir (-I isolated; the
    env chain is the only input)."""
    env = {**os.environ}
    env.pop("VOICE_REFERENCE_DIR", None)
    if learned is not None:
        env["VOICE_LEARNED_DIR"] = str(learned)
    try:
        return subprocess.run(
            [sys.executable, "-I", str(RANKER)] + args,
            capture_output=True, text=True, errors="replace", env=env,
            input=inp)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "ranker missing")


# ---- the register families the gate can emit (TEST-side derivation) ----
LABEL_HITS = [f"{label} (near: 'synthetic context text for the fixture')"
              for _rx, label in vt.PATTERNS]
GATE_SHAPE_HITS = [
    "S1 sentence over 20 words (24) (para 1, sent 1 near: 'a long one...')",
    "S6 vague intensifier (para 1, sent 2 near: 'a vague one...')",
    "battery marker word (L10-1) 'tapestry' (near: '...a tapestry line...')",
    "humanizer 35 aphorism budget: section 'plans' carries 2 kicker shapes "
    "(budget: at most 1 per section)",
    "daneel vx-1: synthetic rule message (near: 'some nearby text')",
]
# A vector-layer hit carries no stable family id: the gate's own
# registered-family set excludes it, so it stays out of the tier table
# and the tier component drops for it with the per-finding note (the
# section D fixture ranks one).
EMITTABLE = [vt._family(hit) for hit in LABEL_HITS] + \
            [gate._family_of(hit) for hit in GATE_SHAPE_HITS] + \
            ["humanizer 11", "humanizer 35"]


# ---- hand-built gate fail JSON in the gate's exact shape ----------------
def fail_report(fix_lines, findings):
    instruction = ("REPAIR, DO NOT REWRITE. Each line below names one rule "
                   "break with its nearby context.\n" + "\n".join(fix_lines))
    return {"status": "fail", "surface": "public", "hit_count": len(findings),
            "reported": len(fix_lines), "instruction_char_budget": 900,
            "instruction": instruction, "findings": findings}


def write_report(td, report):
    td.mkdir(parents=True, exist_ok=True)
    p = td / "fail.json"
    p.write_text(json.dumps(report), encoding="utf-8")
    return p


def write_draft(td, text):
    p = td / "draft.md"
    p.write_text(text, encoding="utf-8")
    return p


# The near-context shape of a pattern hit is byte-identical to the
# scanner's formula (label + " (near: " + repr of the +-25 window with
# newlines collapsed), so a fixture hit built here locates in the draft
# exactly as a real gate hit would.
def pattern_hit(label, line, needle):
    m = re.search(re.escape(needle), line)
    near = line[max(0, m.start() - 25):m.end() + 25].replace("\n", " ")
    return f"{label} (near: {near!r})"


def label_with(fragment):
    return next(l for _rx, l in vt.PATTERNS if fragment in l)


# ---- classifier artifact fixture (weights from the trainer's own
# feature math; the parity pin shares it with the ordering pins) ---------
DRAFT_A = ("The rollout stayed calm and the numbers held under load, "
           "which the weekly report records in plain rows.\n"
           "tapestry tapestry tapestry of synergy, the seamless platform "
           "unlocked leverage across the journey toward scale.\n"
           "And that's okay, the team kept the draft short.\n")
LINE_TAPESTRY = DRAFT_A.split("\n")[1]
LINE_OKAY = DRAFT_A.split("\n")[2]
NEEDLE_TAPESTRY = "tapestry tapestry tapestry"
GRAM_TAPESTRY = "stry "          # a 5-char window unique to that line


def classifier_fixture():
    """A scoreable synthetic artifact: +1 on every bucket of the calm
    line, -400 on the one distinctive bucket of the tapestry line
    (a single bucket keeps cross-line bucket collisions out), bias +6,
    voice_baseline 0.25. Removing the tapestry line swings p_ai hard
    (the delta discriminator); removing the okay line does not."""
    calm = DRAFT_A.split("\n")[0]
    weights = {}
    for k in trainer.features(calm):
        weights[str(k)] = weights.get(str(k), 0.0) + 1.0
    idx = int(hashlib.md5(GRAM_TAPESTRY.encode("utf-8")).hexdigest()[:8],
              16) % (1 << 16)
    weights[str(idx)] = -400.0
    return {"format": 1, "buckets": 1 << 16, "hash_algo": "md5-mod-65536",
            "ngram_range": [3, 5], "weights": weights, "bias": 6.0,
            "voice_baseline": 0.25,
            "thresholds": {"ai_flag": 0.9, "voice_delta": 0.5}}


def write_classifier(learned, artifact):
    learned.mkdir(parents=True, exist_ok=True)
    (learned / "voice-classifier.json").write_text(
        json.dumps(artifact), encoding="utf-8")


def trainer_score(artifact, text):
    """The trainer-side score with the trainer's own math (features +
    sigmoid + the stored baseline), unrounded; the parity anchor."""
    z = float(artifact["bias"])
    for k, v in trainer.features(text).items():
        wv = artifact["weights"].get(str(k))
        if wv:
            z += wv * v
    return (1.0 - trainer._sigmoid(z)) - float(artifact["voice_baseline"])


# A. the tier table ---------------------------------------------------------
ck(RANKER.is_file(), "table: learn/repair_rank.py exists")
ranker = load_module("repair_rank_test", RANKER) if RANKER.is_file() else None
if ranker is not None:
    tiers = set(ranker.FAMILY_TIER.values())
    ck(tiers <= {1, 2, 3} and tiers,
       "table: the tier values are a closed set inside 1 to 3", str(tiers))
    missing = sorted({f for f in EMITTABLE if f not in ranker.FAMILY_TIER})
    ck(not missing,
       "table: every family id the gate can emit is present (the register "
       "label families, S1..S6, battery marker, daneel, humanizer 11/35)",
       f"missing {missing[:6]}")
    mism = []
    for hit in LABEL_HITS + GATE_SHAPE_HITS:
        if gate._family_of(hit) != ranker.family_of(hit):
            mism.append(hit[:40])
    ck(not mism,
       "table: the ranker family derivation matches the gate's own "
       "_family_of on every embedded label hit and gate-layer shape",
       str(mism[:4]))
    ck(ranker.W_TIER == 1.0 and ranker.W_DELTA == 3.0 and ranker.W_DROP == 1.0,
       "table: the composite weights are the documented constants "
       "(tier 1.0 per step, delta 3.0, drop 1.0)")
    rows_all = set()
    for mids in ranker.FAMILY_ROWS.values():
        rows_all |= set(mids)
    ck(rows_all <= set(battery.SPEC),
       "table: every mapped battery row id exists in the battery spec",
       str(sorted(rows_all - set(battery.SPEC))))
    ck(set(ranker.FAMILY_ROWS) <= set(ranker.FAMILY_TIER),
       "table: every family-row entry names a tiered family",
       str(sorted(set(ranker.FAMILY_ROWS) - set(ranker.FAMILY_TIER))))

# B. ordering pins -------------------------------------------------------------
HIT_EM_DASH = pattern_hit(label_with("em dash"), LINE_TAPESTRY, "tapestry")
HIT_OKAY = pattern_hit(label_with("okay"), LINE_OKAY, "okay")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_classifier(learned, classifier_fixture())
    # The tapestry line hit carries the em-dash family (tier 3); the
    # okay line hit carries reassurance (tier 1). Removing the tapestry
    # line swings the classifier hard, so the composite must put the
    # tier-3 line first when the swing dominates the tier step.
    rep = fail_report(
        ["- " + HIT_OKAY + " -> Delete the reassurance clause; the point "
         "stands without it.",
         "- " + HIT_EM_DASH + " -> Replace with comma, period, colon, or "
         "parentheses in place."],
        [{"hit": HIT_OKAY, "domain": "prose"},
         {"hit": HIT_EM_DASH, "domain": "prose"}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(rp), "--draft", str(dr)], learned=learned)
    ok_heads = (r.returncode == 0 and "Repair first" in r.stdout
                and "Leftovers (report, do not repair this pass)" in r.stdout)
    ck(ok_heads,
       "order: the run answers exit 0 with both heads (the one-pass law "
       "and the leftovers law)",
       f"exit={r.returncode} out={r.stdout[:160]!r}")
    if ok_heads:
        first = r.stdout.split("Repair first", 1)[1].split("Leftovers", 1)[0]
        second = r.stdout.split("Leftovers (report, do not repair this "
                                "pass)", 1)[1]
        ck(HIT_EM_DASH[:30] in first and HIT_OKAY[:30] not in first,
           "order: a big classifier swing ranks the tier-3 finding first "
           "(the tier-1 no-delta finding reports as a leftover)",
           first[:160])
        ck(bool(re.search(r"rank 1 \|", first))
           and bool(re.search(r"rank 2 \|", second)),
           "order: the ranks number 1 then 2 across the two heads")
        ck(HIT_EM_DASH in r.stdout and HIT_OKAY in r.stdout,
           "order: the gate instruction lines print verbatim (the gate fix "
           "text is the contract)")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_classifier(learned, classifier_fixture())
    rep = fail_report(
        ["- " + HIT_EM_DASH + " -> Replace with comma, period, colon, or "
         "parentheses in place.",
         "- " + HIT_OKAY + " -> Delete the reassurance clause. [suppressed]"],
        [{"hit": HIT_EM_DASH, "domain": "prose"},
         {"hit": HIT_OKAY, "domain": "prose", "family": "reassurance",
          "suppressed": True}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(rp), "--draft", str(dr)], learned=learned)
    ck(r.returncode == 0 and HIT_OKAY not in r.stdout
       and HIT_EM_DASH in r.stdout,
       "suppressed: a suppressed row never ranks (its line stays out of "
       "both heads)",
       f"exit={r.returncode}")
    ck("note: 1 suppressed finding skipped." in r.stdout,
       "suppressed: one plain note counts the skipped row",
       r.stdout[:200])

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    rep = fail_report(
        ["- " + HIT_OKAY + " -> Delete the reassurance clause; the point "
         "stands without it.",
         "- " + HIT_EM_DASH + " -> Replace with comma, period, colon, or "
         "parentheses in place."],
        [{"hit": HIT_OKAY, "domain": "prose"},
         {"hit": HIT_EM_DASH, "domain": "prose"}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(rp), "--draft", str(dr)], learned=learned)
    ck(r.returncode == 0 and "rank 1 | tier 1 " in r.stdout,
       "order: with every component absent the tier alone orders the "
       "contract (reassurance tier 1 beats em dash tier 3)",
       r.stdout[:200])
    # exact tie: two hits of one tier and no scoreable components
    rep2 = fail_report(
        ["- " + HIT_EM_DASH + " -> Replace with comma, period, colon, or "
         "parentheses in place.",
         "- " + pattern_hit(label_with("em dash"), LINE_TAPESTRY, "seamless")
         + " -> Replace with comma, period, colon, or parentheses in place."],
        [])
    rp2 = write_report(tdp / "r2", rep2)
    r2 = run_ranker(["--report", str(rp2), "--draft", str(dr)],
                    learned=learned)
    m1 = re.search(r"rank 1 \| tier (\d) \| composite ([\d.]+)", r2.stdout)
    m2 = re.search(r"rank 2 \| tier (\d) \| composite ([\d.]+)", r2.stdout)
    ck(r2.returncode == 0 and m1 and m2 and m1.group(1) == m2.group(1)
       and m1.group(2) == m2.group(2)
       and r2.stdout.find(HIT_EM_DASH) < r2.stdout.find(
           pattern_hit(label_with("em dash"), LINE_TAPESTRY, "seamless")),
       "order: equal composites break by gate row order (same tier, same "
       "empty components; the report order holds)",
       f"exit={r2.returncode} out={r2.stdout[:160]!r}")

# C. classifier parity -----------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    artifact = classifier_fixture()
    write_classifier(learned, artifact)
    after = "\n".join(ln for ln in DRAFT_A.split("\n")
                      if NEEDLE_TAPESTRY not in ln)
    want_delta = trainer_score(artifact, DRAFT_A) - trainer_score(artifact,
                                                                  after)
    rep = fail_report(
        ["- " + HIT_EM_DASH + " -> Replace with comma, period, colon, or "
         "parentheses in place."],
        [{"hit": HIT_EM_DASH, "domain": "prose"}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(rp), "--draft", str(dr)], learned=learned)
    got = re.search(r"classifier delta (-?[\d.]+)", r.stdout)
    ck(r.returncode == 0 and got
       and abs(float(got.group(1)) - round(want_delta, 3)) < 0.0011,
       "parity: the printed delta equals the trainer's own score swing "
       "(score(draft) - score(draft minus the hit line), 3 decimals)",
       f"got={got.group(1) if got else None} want={round(want_delta, 3)}")
    if ranker is not None:
        ck(abs((ranker.clf_score(artifact, DRAFT_A)
                - ranker.clf_score(artifact, after)) - want_delta) < 1e-9,
           "parity: the ranker's replicated score matches the trainer's own "
           "math exactly on the shared fixture",
           f"{ranker.clf_score(artifact, DRAFT_A)!r} vs {want_delta!r}")

# D. fail-open notes ----------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    rep = fail_report(
        ["- " + HIT_EM_DASH + " -> Replace with comma, period, colon, or "
         "parentheses in place."],
        [{"hit": HIT_EM_DASH, "domain": "prose"}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(rp), "--draft", str(dr)], learned=learned)
    body = r.stdout.replace(
        "note: no voice classifier is stored; the classifier delta drops "
        "from the composite.", "").replace(
        "note: no voice bands are stored; the paragraph fit drop drops "
        "from the composite.", "")
    ck(r.returncode == 0
       and "note: no voice classifier is stored; the classifier delta drops "
           "from the composite." in r.stdout
       and "note: no voice bands are stored; the paragraph fit drop drops "
           "from the composite." in r.stdout
       and "classifier delta" not in body,
       "fail-open: absent classifier and bands drop their components with "
       "the one global note each and the contract still ranks",
       r.stdout[:240])
    ck("rank 1 | tier 3 | composite 1.000" in r.stdout,
       "fail-open: the composite carries the tier weight alone (em dash "
       "tier 3 = 1.000)",
       r.stdout[:200])

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_classifier(learned, classifier_fixture())
    unk_hit = ("vector tell 'banned vocabulary' sim=0.81 (near exemplar: "
               "synthetic)")
    rep = fail_report(["- " + unk_hit + " -> Rewrite that phrase plainly."],
                      [{"hit": unk_hit, "domain": "prose"}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(rp), "--draft", str(dr)], learned=learned)
    ck(r.returncode == 0 and "tier absent" in r.stdout,
       "fail-open: a family id outside the tier table drops the tier slot "
       "with a per-finding note (never a crash)",
       r.stdout[:240])

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_classifier(learned, classifier_fixture())
    ghost = pattern_hit(label_with("em dash"), "a line not in the draft",
                        "draft")
    rep = fail_report(
        ["- " + ghost + " -> Replace with comma, period, colon, or "
         "parentheses in place."],
        [{"hit": ghost, "domain": "prose"}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(rp), "--draft", str(dr)], learned=learned)
    ck(r.returncode == 0
       and "classifier delta absent (hit lines not found in the draft)"
       in r.stdout,
       "fail-open: hit lines missing from the draft drop the delta slot "
       "with the defined per-finding note",
       r.stdout[:240])

# E. determinism + stateless + zero gate-path --------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_classifier(learned, classifier_fixture())
    rep = fail_report(
        ["- " + HIT_EM_DASH + " -> Replace with comma, period, colon, or "
         "parentheses in place.",
         "- " + HIT_OKAY + " -> Delete the reassurance clause."],
        [{"hit": HIT_EM_DASH, "domain": "prose"},
         {"hit": HIT_OKAY, "domain": "prose"}])
    rp = write_report(tdp, rep)
    dr = write_draft(tdp, DRAFT_A)

    def snap(root):
        out = {}
        for p in sorted(root.rglob("*")):
            if p.is_file():
                out[str(p)] = p.read_bytes()
        return out
    before = snap(learned)
    r1 = run_ranker(["--report", str(rp), "--draft", str(dr)],
                    learned=learned)
    r2 = run_ranker(["--report", str(rp), "--draft", str(dr)],
                    learned=learned)
    ck(r1.returncode == 0 and r1.stdout == r2.stdout,
       "determinism: two runs on identical inputs print byte-identical "
       "output")
    ck(before == snap(learned),
       "state: the ranker writes nothing (learned dir snapshot unchanged)")
    if ranker is not None:
        src = RANKER.read_text(encoding="utf-8")
        ck("VOICE_GATE" not in src,
           "state: the ranker never reads a gate key (zero gate-path "
           "involvement)")
        ck("\u2014" not in src,
           "style: the module carries no U+2014 character (the repository "
           "output ban)")

for fname, want in GATE_SHA.items():
    p = PLUGIN_DIR / "hooks" / fname
    ck(p.is_file() and sha(p) == want,
       f"gate-path: hooks/{fname} is byte-identical to the develop head",
       f"got={sha(p)[:12] if p.is_file() else 'missing'} want={want[:12]}")
    if p.is_file():
        src = p.read_text(encoding="utf-8", errors="replace")
        for token in ["repair_rank", "repair-rank"]:
            ck(token not in src,
               f"gate-path: hooks/{fname} carries no {token!r} token")

# F. the flow law pins ----------------------------------------------------------
voice = eol(VOICE_MD.read_text(encoding="utf-8")) if VOICE_MD.is_file() else ""
skill = eol(SKILL_MD.read_text(encoding="utf-8")) if SKILL_MD.is_file() else ""
learned_readme = (eol(LEARNED_README.read_text(encoding="utf-8"))
                  if LEARNED_README.is_file() else "")
plugin_yaml = (eol(PLUGIN_YAML.read_text(encoding="utf-8"))
               if PLUGIN_YAML.is_file() else "")
provenance = (eol(PROVENANCE.read_text(encoding="utf-8"))
              if PROVENANCE.is_file() else "")
readme = eol(README.read_text(encoding="utf-8")) if README.is_file() else ""
verify_src = (eol(VERIFY_PY.read_text(encoding="utf-8"))
              if VERIFY_PY.is_file() else "")

CALL_MD = 'learn/repair_rank.py" --report <gate-fail-json> --draft <draft>'
CALL_SKILL = ("$CLAUDE_PLUGIN_ROOT/learn/repair_rank.py --report "
              "<gate-fail-json> --draft <draft>")
LAW_ONE_PASS = "ONE targeted pass"

ck(CALL_MD in voice,
   "law: voice.md wires the ranker call in the gate-fail branch")
ck(LAW_ONE_PASS in voice and "rank-1" in voice,
   "law: voice.md pins the one-pass law on the rank-1 instruction")
ck("leftovers" in voice.lower(),
   "law: voice.md pins the leftovers law")
ck(CALL_SKILL in skill,
   "law: SKILL.md wires the ranker call")
ck(LAW_ONE_PASS in skill and "gate-named line" in skill,
   "law: SKILL.md pins the one-pass repair-all-named law")
ck("leftovers" in skill.lower(),
   "law: SKILL.md pins the leftovers law")
ck("zero model tokens" in skill.lower()
   and "deterministic local scoring" in skill,
   "law: SKILL.md pins the zero-model law on the ranker")
ck("learn/repair_rank.py" in learned_readme and "stateless" in learned_readme,
   "law: learned/README.md carries the stateless ranker law")
ck("learn/repair_rank.py" in plugin_yaml,
   "law: plugin.yaml lists the ranker among the learn tools")
ck("learn/repair_rank.py" in readme and "repair" in readme.lower(),
   "law: README.md names the ranker in the plugin row")
ck("repair-priority ranking (issue #173 wave 2, item 4" in provenance
   and "OWNED CONVENTION" in provenance
   and "tier table" in provenance and "composite weights" in provenance
   and "gate.py, voice_check.py, voice_tells.py byte-identical to develop"
       in provenance,
   "law: PROVENANCE.md carries the wave-2 row with the OWNED CONVENTION "
   "markers")

skill_version = re.search(r"(?m)^version: (.+)$", skill)
mj = json.loads(MARKETPLACE.read_text(encoding="utf-8")) if MARKETPLACE.is_file() else {}
pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8")) if PLUGIN_JSON.is_file() else {}
versions = {skill_version.group(1).strip() if skill_version else None,
            pj.get("version"),
            next((p.get("version") for p in mj.get("plugins", [])
                  if p.get("name") == "humanizer-voice"), None)}
ck(versions == {"1.17.0"},
   "parity: SKILL.md frontmatter == plugin.json == marketplace.json at 1.12.0",
   str(versions))
ck(CHANGELOG.is_file() and "[1.8.0]" in CHANGELOG.read_text(encoding="utf-8"),
   "parity: the changelog carries the 1.8.0 entry")
ck('"1.17.0"' in verify_src,
   "parity: the verify.py pin moves to 1.12.0")

# G. usage + exit codes + imports --------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    rp = write_report(tdp, fail_report(["- x -> y"], []))
    r = run_ranker(["--report", str(rp)], learned=tdp / "learned")
    ck(r.returncode == 2 and r.stderr.strip() != "",
       "usage: a missing --draft answers exit 2 with one stderr line",
       f"exit={r.returncode}")
    bad = tdp / "draft-missing.md"
    r2 = run_ranker(["--report", str(rp), "--draft", str(bad)],
                    learned=tdp / "learned")
    ck(r2.returncode == 2 and r2.stderr.strip() != "",
       "usage: an unreadable --draft answers exit 2 with one stderr line",
       f"exit={r2.returncode}")
    r3 = run_ranker(["--nope", "--report", str(rp), "--draft", str(rp)],
                    learned=tdp / "learned")
    ck(r3.returncode == 2, "usage: an unknown flag answers exit 2",
       f"exit={r3.returncode}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    bad = tdp / "broken.json"
    bad.write_text("{not json", encoding="utf-8")
    dr = write_draft(tdp, DRAFT_A)
    r = run_ranker(["--report", str(bad), "--draft", str(dr)],
                   learned=tdp / "learned")
    ck(r.returncode == 3 and len(r.stdout.strip().splitlines()) == 1,
       "fail-open: an unreadable report answers exit 3 with one plain line",
       f"exit={r.returncode} out={r.stdout[:120]!r}")
    passy = write_report(tdp / "p", {"status": "pass", "surface": "public",
                                     "tokens_to_model": 0})
    r2 = run_ranker(["--report", str(passy), "--draft", str(dr)],
                    learned=tdp / "learned")
    ck(r2.returncode == 3 and len(r2.stdout.strip().splitlines()) == 1,
       "fail-open: a report that is not a gate fail answers exit 3 with "
       "one plain line",
       f"exit={r2.returncode}")
    r3p = run_ranker(["--draft", str(dr)], learned=tdp / "learned", inp="")
    ck(r3p.returncode == 3 and len(r3p.stdout.strip().splitlines()) == 1,
       "fail-open: an empty stdin report answers exit 3 with one plain "
       "line",
       f"exit={r3p.returncode}")
    empt = write_report(tdp / "e", {"status": "fail", "surface": "public",
                                    "hit_count": 0, "reported": 0,
                                    "instruction": "REPAIR, DO NOT REWRITE.",
                                    "findings": []})
    r4 = run_ranker(["--report", str(empt), "--draft", str(dr)],
                    learned=tdp / "learned")
    ck(r4.returncode == 3 and len(r4.stdout.strip().splitlines()) == 1,
       "fail-open: no unsuppressed findings answers exit 3 with one plain "
       "line",
       f"exit={r4.returncode}")

ranker_src = RANKER.read_text(encoding="utf-8") if RANKER.is_file() else ""
ck(RANKER.is_file(), "imports: learn/repair_rank.py exists")
if RANKER.is_file():
    tree = ast.parse(ranker_src)
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "ast", "hashlib", "importlib.util",
                       "json", "math", "os", "re", "sys", "pathlib"},
       "imports: the ranker imports stdlib only at the top level (no "
       "network, no model path)", str(sorted(top_imports)))
    ck(any(isinstance(n, ast.FunctionDef) and n.name == "main"
           for n in tree.body),
       "imports: the ranker carries a main() (the learn-tool convention)")

print(f"\nrepair rank contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
