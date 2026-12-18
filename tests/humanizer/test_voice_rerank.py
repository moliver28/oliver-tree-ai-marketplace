#!/usr/bin/env python3
"""Best-of-n rerank contract tests (issue #173 wave 3, item 5).

The polish-pass scorer: learn/voice_rerank.py reads n candidate drafts
(2 to 5) and scores each by the documented three-component composite -
the battery z-distance against the user's own pooled bands (the brief
pair-scoring shape), the voice_fit Burrows' Delta against the learned
profile (with that tool's own 500-word floor), and the classifier swing
p_ai - voice_baseline (repair_rank.py clf_score) - and prints the
winner (rank 1) plus the full score table, one line per draft, each
absent component carrying its note. The /voice flow's opt-in
--best-of-n flag prints the cost line FIRST, feeds ONLY the rank-1
winner to the gate, and reports the table verbatim; the default flow
without the flag stays byte-identical (the #166 default-flow fixtures
carry the new flag block, refreshed in the same change). Stateless,
zero-model, zero-network; the gate path is untouched (gate.py,
voice_check.py, voice_tells.py byte-identical to the develop head,
pinned below).

Run: python3 tests/humanizer/test_voice_rerank.py
(also loads clean under: python -m unittest tests.humanizer.test_voice_rerank)
Exit 0 = every contract gate green.

Sections:

A. the composite
   1. Battery-only ordering: bands built from draft a's own battery
      measures (sd 1) put a exactly on the band (distance 0.000); a
      ranks 1 with no profile and no classifier (their notes print).
   2. The add-ons flip the order as documented: with wide bands (sd
      100) the battery gap is negligible; the profile's Delta favors b
      (a carries the profile's marked word, b does not), so b ranks 1
      with the Delta alone; adding the classifier fixture (weights on
      b's distinctive n-gram) keeps b at rank 1.
   3. Absent-component notes: no bands, no profile, no classifier each
      carry the exact note in the row slots; a draft under the
      500-word delta floor carries the floor note.
   4. A draft with every component absent is not scoreable: it ranks
      last with "composite not scoreable" and the run still exits 0;
      when every draft is unscoreable the run answers exit 3 with the
      one plain line.
B. the winner + the table
   1. The summary line names the count and says rank 1 wins and goes
      to the gate; one line per draft; every line carries rank, the
      three component slots, the composite, and the draft path.
   2. --drafts-dir expands to the sorted .md/.txt files and scores
      them (exit 0).
C. usage + exit codes
   1. One draft, six drafts, an unreadable draft, an empty drafts
      dir, and an unknown flag each answer exit 2.
D. determinism + stateless + zero gate-path
   1. Two runs on identical inputs print byte-identical output.
   2. The scorer writes nothing anywhere (learned snapshot unchanged);
      it never reads a gate key and carries no U+2014.
   3. hooks/gate.py, hooks/voice_check.py, hooks/voice_tells.py are
      byte-identical to the develop head (EOL-normalized sha256 pins,
      47fef71) and carry no rerank token.
E. the flow law pins (the docs carry the law)
   1. commands/voice.md: the opt-in flag, the cost line FIRST (before
      the scorer call in the text), the scorer call, the at-most-5 and
      at-least-2 bounds, the only-the-winner-gates law, the exit-3
      first-candidate law.
   2. SKILL.md: the same wiring, the off-by-default law, the
      zero-model law, the OWNED CONVENTION marker on the composite
      weights.
   3. learned/README.md: the stateless law on the reranker; plugin.yaml
      lists the tool; README.md and PROVENANCE.md carry the rows (the
      OWNED CONVENTION markers on the composite weights).
   4. Version parity 1.12.0: SKILL.md frontmatter == plugin.json ==
      marketplace.json, the changelog entry, and the verify.py pin.
   5. The default-flow pin: both #166 fixtures carry the new flag
      block, and each flow doc adds exactly one contiguous best-of-n
      block (the #166 one-block shape).
F. imports
   1. The scorer imports stdlib only and carries a main().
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
TOOL = PLUGIN_DIR / "learn" / "voice_rerank.py"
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
FIXTURE_VOICE = HERE / "fixtures" / "default_flow_voice.md"
FIXTURE_SKILL = HERE / "fixtures" / "default_flow_skill.md"

# The exact fail-open lines and notes (pinned by the contract suite).
NOTHING = ("voice-rerank: nothing is scoreable in any draft (every "
           "component is absent); run the learn tools to store your "
           "bands, profile, or classifier.")
USAGE_FEW = ("usage: give at least 2 draft files (--draft FILE, repeatable, "
             "or --drafts-dir DIR)")
COST_LINE = "Best-of-n: this flag runs n model passes, not one."

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.17.0
# (epic #243: the capitalization family and the situation filter); voice_check.py
# keeps its 1.16.3 hash.
GATE_SHA = {
    "gate.py": "803f7db5f406976d9a7525f10a695c255e2ffd64b8617dff81ec1dafbdf7a372",
    "voice_check.py": "835fc923985efce0fa9c9511b87146c9e9fb3e89d5bb7fd2018f77b8e37ef85e",
    "voice_tells.py": "58a8b3743bc585ce8d8d32a4a97e849e98cf76eddc5e13990a3f086066360657",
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


# TEST-only imports: the battery (the bands fixture is built from draft
# a's own measures) and the rerank module (weight constants).
battery = load_module("battery_rrtest",
                      PLUGIN_DIR / "learn" / "voice_battery.py")
rr = load_module("rerank_rrtest", TOOL) if TOOL.is_file() else None


def run_tool(args, learned=None):
    """One scorer run against a relocated learned dir (-I isolated; the
    env chain is the only input)."""
    env = {**os.environ}
    env.pop("VOICE_REFERENCE_DIR", None)
    if learned is not None:
        env["VOICE_LEARNED_DIR"] = str(learned)
    try:
        return subprocess.run(
            [sys.executable, "-I", str(TOOL)] + args,
            capture_output=True, text=True, errors="replace", env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "scorer missing")


# ---- synthetic fixture inputs (never real user text) ------------------------
_BODY_A = ("the rollout stayed calm and the numbers held under load "
           "which the weekly report records in plain rows for the team "
           "we kept the draft short and the sentences steady and clear "
           "the reviewers asked for fewer claims and more measured notes "
           "so the draft names its sources and keeps every number honest ")
_BODY_B = ("the second draft moves the same facts into shorter lines "
           "with plainer verbs the team reads it before the weekly call "
           "each sentence carries one idea and stops the word choice "
           "stays plain the details stay small and the claims stay few ")


def draft_text(lead, marker_word, body, n=620, markers=1):
    """One fixture draft: the lead, the marker word repeated (a
    distinctive token the profile and classifier fixtures weight), then
    filler to pass the battery's own minimums (deterministic)."""
    words = []
    while len(words) < n - 4 - markers:
        words.extend(body.split())
    return (lead + " " + " ".join(words[: n - 4 - markers]) + " "
            + " ".join([marker_word] * markers) + ".")


DRAFT_A = draft_text("Draft alpha.", "zzqw", _BODY_A, markers=12)
DRAFT_B = draft_text("Draft bravo.", "qqzz", _BODY_B)     # the swing draft
DRAFT_C = draft_text("Draft charlie.", "rryy", _BODY_B)


def write_draft(tmp, name, text):
    p = tmp / name
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def bands_from_draft(text, sd):
    """The bands fixture: every battery row the draft measures becomes a
    band row centered on the draft's own value (the draft sits exactly
    on the band; z distance 0)."""
    acc = battery.scan(text)
    vals = battery.values(acc)
    return {mid: {"mean": v, "sd": sd, "min": v - 1, "max": v + 1, "k": 6}
            for mid, v in vals.items() if v is not None}


def write_bands(learned, sd=1.0):
    state = learned / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "voice-bands.json").write_text(
        json.dumps({"format_version": "1.0", "docs": 6, "window_words": 500,
                    "pooled": bands_from_draft(DRAFT_A, sd),
                    "situations": {}, "measure_set": "0.9.0"},
                   sort_keys=True) + "\n", encoding="utf-8")


def write_classifier(learned):
    """The classifier fixture: a large positive weight on the one
    distinctive n-gram of draft b (its marker word), bias 0, baseline
    0.25 - the swing favors b (its p_ai falls to 0, a stays at the
    0.5 coin flip)."""
    idx = int(hashlib.md5(" qqzz".encode("utf-8")).hexdigest()[:8],
              16) % (1 << 16)
    artifact = {"format": 1, "buckets": 1 << 16,
                "hash_algo": "md5-mod-65536", "ngram_range": [3, 5],
                "weights": {str(idx): 4000.0}, "bias": 0.0,
                "voice_baseline": 0.25,
                "thresholds": {"ai_flag": 0.9, "voice_delta": 0.5}}
    learned.mkdir(parents=True, exist_ok=True)
    (learned / "voice-classifier.json").write_text(json.dumps(artifact),
                                                   encoding="utf-8")


def write_profile(learned):
    """The profile fixture: one marked word (zzqw, draft a's marker)
    with mean 0 and a wide stored deviation - the Delta favors the
    draft that does NOT carry the word (b), the documented add-on
    flip."""
    fw = {"words": ["zzqw"], "mean": {"zzqw": 0.0},
          "stddev": {"zzqw": 20.0}, "docs": 3}
    learned.mkdir(parents=True, exist_ok=True)
    (learned / "profile.json").write_text(
        json.dumps({"words": 620, "sentences": 40,
                    "function_words": fw}, sort_keys=True) + "\n",
        encoding="utf-8")


def snap(root):
    out = {}
    for p in sorted(pathlib.Path(root).rglob("*")):
        if p.is_file():
            out[str(p)] = p.read_bytes()
    return out


# A. the composite ---------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, sd=1.0)                      # bands only
    da = write_draft(tdp, "a.md", DRAFT_A)
    db = write_draft(tdp, "b.md", DRAFT_B)
    r = run_tool(["--draft", str(da), "--draft", str(db)], learned=learned)
    lines = r.stdout.splitlines()
    ck(r.returncode == 0 and "rank 1 |" in r.stdout,
       "composite: the battery-only run answers exit 0 with the table",
       f"exit={r.returncode} out={r.stdout[:160]!r}")
    first = lines[1] if len(lines) > 1 else ""
    ck("battery 0.00 z" in first and str(da) in first,
       "composite: battery-only ordering - the band's own draft sits at "
       "distance 0.000 and ranks 1",
       first[:140])
    ck("voice delta absent (no learned profile)" in r.stdout
       and "classifier absent (no voice classifier stored)" in r.stdout,
       "composite: absent profile and classifier carry their exact notes")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, sd=100.0)                    # wide bands
    write_profile(learned)                            # Delta favors b
    da = write_draft(tdp, "a.md", DRAFT_A)
    db = write_draft(tdp, "b.md", DRAFT_B)
    args = ["--draft", str(da), "--draft", str(db)]
    r1 = run_tool(args, learned=learned)
    first1 = r1.stdout.splitlines()[1] if r1.returncode == 0 else ""
    ck(r1.returncode == 0 and str(db) in first1 and "voice delta 0.00" in first1,
       "composite: the Delta add-on alone flips the order to b (the wide "
       "battery gap is negligible; a carries the profile's marked word)",
       first1[:140])
    write_classifier(learned)
    r2 = run_tool(args, learned=learned)
    first2 = r2.stdout.splitlines()[1] if r2.returncode == 0 else ""
    ck(r2.returncode == 0 and str(db) in first2
       and "classifier -0.250" in first2 and "classifier 0.250" in r2.stdout,
       "composite: the classifier fixture keeps b at rank 1 (the swing "
       "values carry the documented math: b -0.250, a 0.250)",
       first2[:140])

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, sd=1.0)
    write_profile(learned)
    da = write_draft(tdp, "a.md", DRAFT_A)
    de = write_draft(tdp, "e.md", "A short draft. Only a few words here.")
    r = run_tool(["--draft", str(da), "--draft", str(de)], learned=learned)
    ck(r.returncode == 0
       and "voice delta absent (under the 500-word delta floor)" in r.stdout,
       "composite: a draft under the 500-word delta floor carries the "
       "floor note",
       f"exit={r.returncode} out={r.stdout[:200]!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, sd=1.0)
    write_profile(learned)                            # no classifier
    da = write_draft(tdp, "a.md", DRAFT_A)
    db = write_draft(tdp, "b.md", DRAFT_B)
    de = write_draft(tdp, "e.md", "A short draft. Only a few words here.")
    r = run_tool(["--draft", str(da), "--draft", str(db), "--draft",
                  str(de)], learned=learned)
    lines = r.stdout.splitlines()
    last = lines[-1] if lines else ""
    ck(r.returncode == 0 and "composite not scoreable" in last
       and str(de) in last
       and "battery absent (no scoreable battery rows)" in last,
       "composite: a draft with every component absent ranks last with "
       "'composite not scoreable' and the run exits 0",
       f"exit={r.returncode} last={last[:140]}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    da = write_draft(tdp, "a.md", DRAFT_A)
    db = write_draft(tdp, "b.md", DRAFT_B)
    r = run_tool(["--draft", str(da), "--draft", str(db)],
                 learned=tdp / "learned")
    ck(r.returncode == 3 and r.stdout.strip() == NOTHING,
       "composite: every draft unscoreable answers exit 3 with the one "
       "plain line",
       f"exit={r.returncode} out={r.stdout[:160]!r}")

# B. the winner + the table --------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, sd=1.0)
    da = write_draft(tdp, "a.md", DRAFT_A)
    db = write_draft(tdp, "b.md", DRAFT_B)
    dc = write_draft(tdp, "c.md", DRAFT_C)
    r = run_tool(["--draft", str(da), "--draft", str(db), "--draft",
                  str(dc)], learned=learned)
    lines = r.stdout.splitlines()
    ck(r.returncode == 0 and lines and lines[0].startswith(
           "best-of-n: 3 drafts scored (composite = battery z + voice "
           "delta + classifier swing; equal weights, lower = closer). "
           "Rank 1 wins and goes to the gate."),
       "table: the summary line names the count and the rank-1 winner "
       "law",
       lines[0][:160] if lines else "no output")
    ck(len(lines) == 4
       and all(re.match(r"^rank \d+ \| battery ", ln) for ln in lines[1:]),
       "table: one line per draft, each carrying rank, the three "
       "component slots, the composite, and the path",
       str(lines[1:]))
    ck(all(" | composite " in ln for ln in lines[1:]),
       "table: every line carries the composite slot")
    ck(len(lines) > 1 and str(da) in lines[1] and str(db) not in lines[1],
       "table: the winner is rank 1")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, sd=1.0)
    ddir = tdp / "cands"
    ddir.mkdir()
    (ddir / "a.md").write_text(DRAFT_A, encoding="utf-8", newline="\n")
    (ddir / "b.txt").write_text(DRAFT_B, encoding="utf-8", newline="\n")
    r = run_tool(["--drafts-dir", str(ddir)], learned=learned)
    ck(r.returncode == 0 and "best-of-n: 2 drafts scored" in r.stdout
       and str(ddir / "a.md") in r.stdout and str(ddir / "b.txt") in r.stdout,
       "table: --drafts-dir expands to the sorted .md/.txt files (exit 0)",
       f"exit={r.returncode} out={r.stdout[:160]!r}")

# C. usage + exit codes --------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    da = write_draft(tdp, "a.md", DRAFT_A)
    drafts = [write_draft(tdp, "d%d.md" % i, DRAFT_A)
              for i in range(6)]
    r1 = run_tool(["--draft", str(da)], learned=learned)
    six = []
    for d in drafts:
        six += ["--draft", str(d)]
    r2 = run_tool(six, learned=learned)
    r3 = run_tool(["--draft", str(tdp / "missing.md"), "--draft", str(da)],
                  learned=learned)
    empty = tdp / "empty"
    empty.mkdir()
    r4 = run_tool(["--drafts-dir", str(empty)], learned=learned)
    r5 = run_tool(["--nope", "--draft", str(da), "--draft", str(da)],
                  learned=learned)
    ck(r1.returncode == 2 and r1.stdout == "" and USAGE_FEW in r1.stderr,
       "usage: one draft answers exit 2 with the one stderr line",
       f"exit={r1.returncode} err={r1.stderr[:80]!r}")
    ck(r2.returncode == 2 and "at most 5 drafts (got 6)" in r2.stderr,
       "usage: six drafts answer exit 2 with the n-cap line",
       f"exit={r2.returncode}")
    ck(r3.returncode == 2 and r3.stderr.strip() != "",
       "usage: an unreadable draft answers exit 2",
       f"exit={r3.returncode}")
    ck(r4.returncode == 2 and r4.stderr.strip() != "",
       "usage: an empty drafts dir answers exit 2",
       f"exit={r4.returncode}")
    ck(r5.returncode == 2, "usage: an unknown flag answers exit 2",
       f"exit={r5.returncode}")

# D. determinism + stateless + zero gate-path -----------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    write_bands(learned, sd=1.0)
    write_classifier(learned)
    da = write_draft(tdp, "a.md", DRAFT_A)
    db = write_draft(tdp, "b.md", DRAFT_B)
    args = ["--draft", str(da), "--draft", str(db)]
    before = snap(learned)
    r1 = run_tool(args, learned=learned)
    r2 = run_tool(args, learned=learned)
    ck(r1.returncode == 0 and r1.stdout == r2.stdout,
       "determinism: two runs on identical inputs print byte-identical "
       "output")
    ck(before == snap(learned),
       "state: the scorer writes nothing (learned snapshot unchanged)")
    if rr is not None:
        src = TOOL.read_text(encoding="utf-8")
        ck("VOICE_GATE" not in src,
           "state: the scorer never reads a gate key (zero gate-path "
           "involvement)")
        ck("\u2014" not in src,
           "style: the module carries no U+2014 character (the repository "
           "output ban)")

for fname, want in GATE_SHA.items():
    p = PLUGIN_DIR / "hooks" / fname
    ck(p.is_file() and sha(p) == want,
       f"gate-path: hooks/{fname} is byte-identical to the develop head "
       "(47fef71)",
       f"got={sha(p)[:12] if p.is_file() else 'missing'} want={want[:12]}")
    if p.is_file():
        src = p.read_text(encoding="utf-8", errors="replace")
        for token in ["voice_rerank", "best-of-n"]:
            ck(token not in src,
               f"gate-path: hooks/{fname} carries no {token!r} token")

# E. the flow law pins ------------------------------------------------------------------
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

ck("`/voice --best-of-n <n> <target>`" in voice
   and "opt-in polish pass" in voice and "off by default" in voice,
   "law: voice.md carries the opt-in flag and the off-by-default law")
ck("Print the cost line FIRST" in voice
   and voice.find(COST_LINE) < voice.find("voice_rerank.py"),
   "law: voice.md pins the cost line FIRST, before the scorer call")
ck('learn/voice_rerank.py" --draft' in voice,
   "law: voice.md wires the scorer call on the candidates")
ck("at most 5 drafts; fewer than 2 is a usage error" in voice,
   "law: voice.md pins the n bounds")
ck("feed ONLY the rank-1 winner to the gate" in voice,
   "law: voice.md pins the only-the-winner-gates law")
ck("when nothing is scoreable (exit 3) the flow proceeds with the first "
   "candidate unchanged" in voice,
   "law: voice.md pins the exit-3 first-candidate law")
ck("`/voice --best-of-n <n> <target>`" in skill
   and "off by default" in skill,
   "law: SKILL.md carries the opt-in flag and the off-by-default law")
ck(COST_LINE in skill
   and skill.find(COST_LINE) < skill.find("voice_rerank.py"),
   "law: SKILL.md pins the cost line FIRST, before the scorer call")
ck("$CLAUDE_PLUGIN_ROOT/learn/voice_rerank.py --draft" in skill,
   "law: SKILL.md wires the scorer call on the candidates")
ck("feeds ONLY the rank-1 winner to the gate" in skill,
   "law: SKILL.md pins the only-the-winner-gates law")
ck("zero model tokens" in skill.lower()
   and "deterministic local scoring" in skill,
   "law: SKILL.md pins the zero-model law on the scorer")
ck("OWNED CONVENTION" in skill and "confirmed at mo-review" in skill,
   "law: SKILL.md marks the composite weights OWNED CONVENTION")
ck("learn/voice_rerank.py" in learned_readme and "stateless" in learned_readme,
   "law: learned/README.md carries the stateless reranker law")
ck("learn/voice_retrieval.py" in plugin_yaml
   and "learn/voice_rerank.py" in plugin_yaml,
   "law: plugin.yaml lists both wave-3 tools among the learn tools")
ck("learn/voice_rerank.py" in readme and "best-of-n" in readme.lower(),
   "law: README.md names the reranker in the plugin row")
ck("best-of-n rerank (issue #173 wave 3, item 5" in provenance
   and "OWNED CONVENTION" in provenance
   and "composite weights" in provenance
   and "gate.py, voice_check.py, voice_tells.py byte-identical to develop"
       in provenance,
   "law: PROVENANCE.md carries the wave-3 rerank row with the OWNED "
   "CONVENTION markers")

skill_version = re.search(r"(?m)^version: (.+)$", skill)
mj = json.loads(MARKETPLACE.read_text(encoding="utf-8")) if MARKETPLACE.is_file() else {}
pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8")) if PLUGIN_JSON.is_file() else {}
versions = {skill_version.group(1).strip() if skill_version else None,
            pj.get("version"),
            next((p.get("version") for p in mj.get("plugins", [])
                  if p.get("name") == "humanizer-voice"), None)}
ck(versions == {"1.19.0"},
   "parity: SKILL.md frontmatter == plugin.json == marketplace.json at 1.12.0",
   str(versions))
ck(CHANGELOG.is_file() and "[1.11.0]" in CHANGELOG.read_text(encoding="utf-8"),
   "parity: the changelog carries the 1.11.0 entry")
ck('"1.19.0"' in verify_src,
   "parity: the verify.py pin moves to 1.12.0")

# the default-flow pin: the refreshed #166 fixtures carry the new flag block,
# and each flow doc adds exactly one contiguous best-of-n block (the #166 shape)
ck(FIXTURE_VOICE.is_file() and FIXTURE_SKILL.is_file(),
   "default: the #166 snapshot fixtures exist")
fx_voice = eol(FIXTURE_VOICE.read_text(encoding="utf-8"))
fx_skill = eol(FIXTURE_SKILL.read_text(encoding="utf-8"))
ck(COST_LINE in fx_voice and COST_LINE in fx_skill,
   "default: the refreshed #166 fixtures carry the new flag block")
for name, text in (("commands/voice.md", voice), ("SKILL.md", skill)):
    lines = text.split("\n")
    hits = [i for i, ln in enumerate(lines)
            if ln.lstrip().startswith("`/voice --best-of-n")
            or ln.lstrip().startswith("- `/voice --best-of-n")]
    ck(len(hits) == 1,
       f"default: {name} adds exactly one contiguous best-of-n block",
       str(hits))
    ck(text.count(COST_LINE) == 1,
       f"default: the cost line appears exactly once in {name}",
       str(text.count(COST_LINE)))

# F. imports ------------------------------------------------------------------------------
tool_src = TOOL.read_text(encoding="utf-8") if TOOL.is_file() else ""
ck(TOOL.is_file(), "imports: learn/voice_rerank.py exists")
if TOOL.is_file():
    tree = ast.parse(tool_src)
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "importlib.util", "math", "os", "sys",
                       "pathlib"},
       "imports: the scorer imports stdlib only (no network, no model "
       "path)", str(sorted(top_imports)))
    ck(any(isinstance(n, ast.FunctionDef) and n.name == "main"
           for n in tree.body),
       "imports: the scorer carries a main() (the learn-tool convention)")
if rr is not None:
    ck(rr.W_BATTERY == 1.0 and rr.W_DELTA == 1.0 and rr.W_CLF == 1.0
       and rr.MAX_DRAFTS == 5 and rr.MIN_DRAFTS == 2,
       "imports: the composite weights and the n bounds are the "
       "documented constants")

print(f"\nvoice rerank contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
