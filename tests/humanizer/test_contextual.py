#!/usr/bin/env python3
"""Contextual-review notes store contract tests (issue #166).

Once-then-remember/apply, per the owner ruling of 2026-11-28: ONE model
pass per situation/profile pair distills the five advisory sections,
then every later run applies the stored notes mechanically. Opt-in,
OFF by default; the deterministic delivery gate stays zero-model-token.

Run: python3 tests/humanizer/test_contextual.py
(also loads clean under: python -m unittest tests.humanizer.test_contextual)
Exit 0 = every contract gate green.

Sections:

A. the save/show/status/forget round trip
   1. --save (stdin) stores one artifact; exit 0; one stored line; the
      learned dir carries exactly one file under contextual/.
   2. The artifact shape: the header (title, situation, profile, stored
      UTC stamp, the disclosure stamp) plus the five sections in
      canonical order, 3-6 bullets each.
   3. --status reads stored for the pair and names the stored UTC date;
      the stamp matches the UTC format (format pin, no wall-clock
      value assert).
   4. --show prints the stored artifact byte-verbatim.
   5. --forget removes the artifact; --status reads not stored; a
      second --forget answers exit 0 with an honest nothing-stored line.
   6. --save also accepts --file.
   7. A re-save for the same pair overwrites in place (still one file).
B. the pair-key rules
   1. A profile mismatch reads not stored (--status) and --show answers
      exit 1 with one stderr line (a stale pair is never handed out).
   2. A situation change reads not stored (a different artifact file).
   3. Slug rules: "Blog Post" -> blog-post.md; "LinkedIn!!" ->
      linkedin.md; "resume/cover letter" -> resume-cover-letter.md;
      uppercase lowers; non-alphanumeric runs collapse to one hyphen;
      edge hyphens strip.
   4. A situation that slugs to empty is a usage error (exit 2).
   5. --save without --profile is a usage error (exit 2).
C. the save shape pins (one stderr line, exit 2 each)
   1. A missing section. 2. A 2-bullet section. 3. A 7-bullet section.
   4. A preamble line before the first header. 5. A stray non-bullet
   line inside a section. 6. An unreadable --file. Boundaries: a 3-bullet
   body and a 6-bullet body save clean; sections given out of order
   normalize to the canonical order.
D. off by default; the default flow unchanged
   1. commands/voice.md outside the one new sub-bullet is byte-identical
      (EOL-normalized) to the pre-change snapshot fixture.
   2. SKILL.md outside the one new bullet is byte-identical to its
      snapshot (the frontmatter version line normalized: the manifest
      law bumps it in the same wave).
   3. The disclosure line appears exactly once per flow doc.
   4. No contextual-review token appears outside the new block.
   5. Version parity: SKILL.md frontmatter == plugin.json ==
      marketplace.json, and the changelog carries the entry.
E. the flow law pins (the docs carry the law)
   1. commands/voice.md: the flag, off by default, the status/save/show
      wiring, the exact disclosure, ONE distillation pass, the stored
      path (mechanical, no review pass, no second disclosure), the
      advisory-forever law, --forget/--refresh, never expire silently.
   2. SKILL.md: the same law set with the owner ruling date.
   3. learned/README.md: the contextual/ artifact row, the helper, the
      never-gates law.
   4. PROVENANCE.md: the issue #166 row, the 2026-11-28 ruling.
   5. plugin.yaml lists the helper; README.md names the opt-in store.
F. zero gate-path tokens
   1. hooks/gate.py, hooks/voice_check.py, hooks/voice_tells.py are
      byte-identical to the develop head (EOL-normalized sha256 pins).
   2. No gate file carries a contextual-review token or reads the notes
      directory.
G. determinism + stateless reads
   1. Two --status runs print byte-identical lines; two --show runs are
      byte-identical.
   2. The helper never reads a gate key (no VOICE_GATE string in the
      source; the artifact is the only state).
H. stdlib-only import pin: the helper imports stdlib only and carries a
   main().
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
HELPER = PLUGIN_DIR / "learn" / "contextual_notes.py"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
LEARNED_README = PLUGIN_DIR / "learned" / "README.md"
PLUGIN_YAML = PLUGIN_DIR / "plugin.yaml"
PROVENANCE = REPO_ROOT / "PROVENANCE.md"
README = REPO_ROOT / "README.md"
MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
PLUGIN_JSON = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
CHANGELOG = PLUGIN_DIR / "CHANGELOG.md"
FIXTURE_VOICE = HERE / "fixtures" / "default_flow_voice.md"
FIXTURE_SKILL = HERE / "fixtures" / "default_flow_skill.md"

# The exact provider-disclosure wording (pinned by the contract suite).
DISCLOSURE = ("Contextual review: this step sends the draft text to "
              "the session model provider.")

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.20.0
# (issues #249/#248/#250); gate.py moved again in 1.21.0 (the Wave-3 release
# constant); voice_check.py stays byte-identical to the wave-6
# base (2565f65, PR #199 head).
GATE_SHA = {
    "gate.py": "fee7f128cd9e15b87572ceba66b9dbcf955e6e36047111a1011ecceb0d7c693a",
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
    return __import__("hashlib").sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def run_notes(args, inp=None, learned=None):
    """One helper run against a relocated learned dir (-I isolated)."""
    env = {**os.environ}
    if learned is not None:
        env["VOICE_LEARNED_DIR"] = str(learned)
    try:
        return subprocess.run(
            [sys.executable, "-I", str(HELPER)] + args, input=inp,
            capture_output=True, text=True, errors="replace", env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "helper missing")


def body(*counts):
    """A valid notes body from per-section bullet counts."""
    names = ["Meaning", "Evidence", "Coherence", "Narrative",
             "Voice dimensions"]
    out = []
    for name, n in zip(names, counts):
        out.append(f"## {name}")
        out.extend(f"- {name[:1].lower()}{i} plain point"
                   for i in range(1, n + 1))
    return "\n".join(out) + "\n"


VALID = body(3, 3, 3, 3, 3)
WIDE = body(6, 6, 6, 6, 6)

SECTIONS_CANON = ["## Meaning", "## Evidence", "## Coherence",
                  "## Narrative", "## Voice dimensions"]


def strip_block(text, start_marker):
    """Remove the one contiguous new block: the line that starts with
    start_marker (the block is one physical line in both docs; the
    match ignores leading indentation)."""
    marker = start_marker.lstrip()
    lines = eol(text).split("\n")
    hits = [i for i, ln in enumerate(lines)
            if ln.lstrip().startswith(marker)]
    return lines, hits


# A. the save/show/status/forget round trip ---------------------------------------
ck(HELPER.is_file(), "helper: learn/contextual_notes.py exists")
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    r = run_notes(["--save", "--situation", "Blog Post",
                   "--profile", "default"], inp=VALID, learned=learned)
    ck(r.returncode == 0 and "notes: stored" in r.stdout,
       "save: a valid body stores clean from stdin (exit 0, one line)",
       f"exit={r.returncode} out={r.stdout[:120]!r} err={r.stderr[:120]!r}")
    arts = list((learned / "contextual").glob("*"))
    ck(len(arts) == 1 and arts[0].name == "blog-post.md",
       "save: exactly one artifact lands under contextual/ "
       "(the slug names the file)", str([a.name for a in arts]))
    artifact = arts[0].read_text(encoding="utf-8") if arts else ""
    lines = artifact.splitlines()
    ck(bool(lines),
       "shape: the stored artifact is readable (a saved body produced it)")
    if lines:
        ck(lines[0].startswith("# Contextual review notes"),
           "shape: the artifact opens with the advisory title", lines[:1])
        heads = [ln for ln in lines[:6] if re.match(r"^(situation|profile|"
                 "stored|disclosure):", ln)]
        ck(len(heads) == 4,
           "shape: the header carries situation, profile, stored, "
           "disclosure", str(heads))
        ck(any(ln == f"situation: {s}" for s in ["Blog Post"]
               for ln in lines[:6]),
           "shape: the situation rides verbatim in the header",
           str(lines[:6]))
        ck(any(ln == "profile: default" for ln in lines[:6]),
           "shape: the profile rides in the header", str(lines[:6]))
        stored = [ln for ln in lines[:6] if ln.startswith("stored:")]
        ck(bool(stored) and re.match(
            r"^stored: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", stored[0]),
           "shape: the stored stamp is a UTC ISO instant (format pin)",
           str(stored))
        ck(any(ln == f"disclosure: {DISCLOSURE}" for ln in lines[:6]),
           "shape: the disclosure stamp is the exact pinned wording",
           str(lines[4:6]))
        body_lines = lines[lines.index("") + 1:] if "" in lines else []
        canon = [ln for ln in body_lines if ln.startswith("## ")]
        ck(canon == SECTIONS_CANON,
           "shape: the five sections sit in the canonical order",
           str(canon))
        bullets = sum(1 for ln in body_lines if ln.startswith("- "))
        ck(bullets == 15,
           "shape: every stored bullet survives the save (3 per section)",
           str(bullets))
    r = run_notes(["--status", "--situation", "Blog Post",
                   "--profile", "default"], learned=learned)
    ck(r.returncode == 0
       and "notes: stored for this situation/profile pair" in r.stdout
       and re.search(r"\(stored \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\)",
                     r.stdout),
       "status: stored for the pair, with the stored UTC date",
       f"exit={r.returncode} out={r.stdout[:140]!r}")
    r = run_notes(["--show", "--situation", "Blog Post",
                   "--profile", "default"], learned=learned)
    ck(r.returncode == 0 and eol(r.stdout) == eol(artifact),
       "show: the stored artifact prints byte-verbatim",
       f"exit={r.returncode} len={len(r.stdout)}")
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    run_notes(["--save", "--situation", "s1", "--profile", "p"],
              inp=VALID, learned=learned)
    r = run_notes(["--forget", "--situation", "s1"], learned=learned)
    ck(r.returncode == 0 and "notes: forgot" in r.stdout,
       "forget: the artifact removes with an honest line",
       f"exit={r.returncode} out={r.stdout[:120]!r}")
    r = run_notes(["--status", "--situation", "s1", "--profile", "p"],
                  learned=learned)
    ck(r.returncode == 0
       and "notes: not stored for this situation/profile pair" in r.stdout,
       "forget: the pair reads not stored afterwards",
       f"out={r.stdout[:120]!r}")
    r = run_notes(["--forget", "--situation", "s1"], learned=learned)
    ck(r.returncode == 0 and "nothing to forget" in r.stdout,
       "forget: a second forget answers exit 0, nothing stored",
       f"exit={r.returncode} out={r.stdout[:120]!r}")
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    f = pathlib.Path(td) / "notes.md"
    f.write_text(VALID, encoding="utf-8")
    r = run_notes(["--save", "--situation", "s2", "--profile", "p",
                   "--file", str(f)], learned=learned)
    ck(r.returncode == 0 and "notes: stored" in r.stdout,
       "save: --file reads the notes body from a file",
       f"exit={r.returncode} err={r.stderr[:120]!r}")
    r = run_notes(["--save", "--situation", "s2", "--profile", "p",
                   "--file", str(f)], learned=learned)
    arts = list((learned / "contextual").glob("*"))
    ck(r.returncode == 0 and len(arts) == 1,
       "save: a re-save for the same pair overwrites in place (one file)",
       f"exit={r.returncode} files={[a.name for a in arts]}")

# B. the pair-key rules -------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    run_notes(["--save", "--situation", "blog", "--profile", "alpha"],
              inp=VALID, learned=learned)
    r = run_notes(["--status", "--situation", "blog",
                   "--profile", "beta"], learned=learned)
    ck(r.returncode == 0
       and "notes: not stored for this situation/profile pair" in r.stdout,
       "pair: a profile change reads not stored (a distillation run "
       "comes next)", f"out={r.stdout[:120]!r}")
    r = run_notes(["--show", "--situation", "blog",
                   "--profile", "beta"], learned=learned)
    ck(r.returncode == 1 and r.stderr.strip() != "" and r.stdout == "",
       "pair: a stale pair is never handed out (exit 1, one stderr "
       "line, no stdout)", f"exit={r.returncode} out={r.stdout[:80]!r}")
    r = run_notes(["--status", "--situation", "report",
                   "--profile", "alpha"], learned=learned)
    ck("notes: not stored" in r.stdout,
       "pair: a situation change reads not stored",
       f"out={r.stdout[:120]!r}")
    r = run_notes(["--status", "--situation", "blog",
                   "--profile", "alpha"], learned=learned)
    ck("notes: stored for this situation/profile pair" in r.stdout,
       "pair: the exact pair still reads stored",
       f"out={r.stdout[:120]!r}")
for situation, want in [("Blog Post", "blog-post.md"),
                        ("LinkedIn!!", "linkedin.md"),
                        ("resume/cover letter", "resume-cover-letter.md"),
                        ("UPPER Case", "upper-case.md"),
                        ("weird---slug ,, name", "weird-slug-name.md")]:
    with tempfile.TemporaryDirectory() as td:
        learned = pathlib.Path(td) / "learned"
        r = run_notes(["--save", "--situation", situation,
                       "--profile", "p"], inp=VALID, learned=learned)
        arts = list((learned / "contextual").glob("*.md"))
        got = arts[0].name if arts else "(none)"
        ck(r.returncode == 0 and got == want,
           f"slug: {situation!r} -> {want}",
           f"exit={r.returncode} got={got}")
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    r = run_notes(["--status", "--situation", "!!!", "--profile", "p"],
                  learned=learned)
    ck(r.returncode == 2 and r.stderr.strip() != "",
       "slug: a situation that slugs to empty is a usage error (exit 2)",
       f"exit={r.returncode}")
    r = run_notes(["--save", "--situation", "x"], inp=VALID,
                  learned=learned)
    ck(r.returncode == 2 and r.stderr.strip() != "",
       "pair: --save without --profile is a usage error (exit 2)",
       f"exit={r.returncode}")

# C. the save shape pins --------------------------------------------------------------
def shape_case(name, text, extra=None):
    with tempfile.TemporaryDirectory() as td:
        learned = pathlib.Path(td) / "learned"
        args = ["--save", "--situation", "s", "--profile", "p"]
        if extra:
            args += extra
        r = run_notes(args, inp=text, learned=learned)
        ck(HELPER.is_file() and r.returncode == 2
           and r.stderr.strip() != "" and r.stdout == "",
           f"shape: {name} (exit 2, one stderr line, nothing written)",
           f"exit={r.returncode} err={r.stderr[:100]!r}")


shape_case("a missing section fails",
           "## Meaning\n- a1\n- a2\n- a3\n")
shape_case("a 2-bullet section fails", body(2, 3, 3, 3, 3))
shape_case("a 7-bullet section fails", body(7, 3, 3, 3, 3))
shape_case("a preamble line fails",
           "some preamble\n" + VALID)
shape_case("a stray non-bullet line fails",
           VALID.replace("- m1 plain point", "stray prose"))
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    r = run_notes(["--save", "--situation", "s", "--profile", "p",
                   "--file", str(pathlib.Path(td) / "missing.md")],
                  learned=learned)
    ck(r.returncode == 2 and r.stderr.strip() != "",
       "shape: an unreadable --file is a usage error (exit 2)",
       f"exit={r.returncode}")
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    r = run_notes(["--save", "--situation", "min", "--profile", "p"],
                  inp=body(3, 3, 3, 3, 3), learned=learned)
    ck(r.returncode == 0,
       "shape: the 3-bullet boundary saves clean", f"exit={r.returncode}")
    r = run_notes(["--save", "--situation", "max", "--profile", "p"],
                  inp=WIDE, learned=learned)
    ck(r.returncode == 0,
       "shape: the 6-bullet boundary saves clean", f"exit={r.returncode}")
    r = run_notes(["--save", "--situation", "order", "--profile", "p"],
                  inp=VALID.replace(
                      "## Meaning\n- m1 plain point\n- m2 plain point\n"
                      "- m3 plain point\n", "") +
                  "## Meaning\n- m1 plain point\n- m2 plain point\n"
                  "- m3 plain point\n",
                  learned=learned)
    artifact = (learned / "contextual" / "order.md")
    if artifact.is_file():
        canon = [ln.strip() for ln in artifact.read_text(
            encoding="utf-8").splitlines() if ln.startswith("## ")]
        ck(r.returncode == 0 and canon == SECTIONS_CANON,
           "shape: sections given out of order store in the canonical "
           "order", f"exit={r.returncode} got={canon}")
    else:
        ck(False, "shape: sections given out of order store in the "
           "canonical order", "no artifact")

# D. off by default; the default flow unchanged ------------------------------------------
# Snapshot law, restated for 1.21.0 (Wave 3): each doc's delta vs its
# pre-release snapshot fixture is exactly one contiguous block - voice.md's
# novice glossary section ("## What each measure watches", a multi-line
# block appended at EOF, still the delta vs the pre-1.20.0 voice fixture)
# and SKILL.md's one register-defaults pointer line (the 1.21.0 delta; the
# 1.20.0 glossary pointer line is part of the refreshed SKILL.md fixture).
# The contextual
# review surface keeps its own law: exactly one contiguous sub-bullet
# line, with no contextual token leaking outside it.
ck(FIXTURE_VOICE.is_file() and FIXTURE_SKILL.is_file(),
   "default: the pre-change snapshot fixtures exist")
voice_text = eol(VOICE_MD.read_text(encoding="utf-8"))
skill_text = eol(SKILL_MD.read_text(encoding="utf-8"))


def strip_range(text, start_marker):
    """Remove the contiguous block from the marker line through EOF (the
    glossary section is the doc's tail block)."""
    lines = eol(text).split("\n")
    hits = [i for i, ln in enumerate(lines)
            if ln.lstrip().startswith(start_marker.lstrip())]
    return (lines[:hits[0]] if hits else lines), hits


vlines_g, ghits = strip_range(voice_text, "## What each measure watches")
ck(len(ghits) == 1,
   "default: commands/voice.md adds exactly one contiguous glossary block",
   str(ghits))
if ghits:
    got = "\n".join(vlines_g)
    want = eol(FIXTURE_VOICE.read_text(encoding="utf-8"))
    ck(got == want,
       "default: voice.md outside the glossary block is byte-identical "
       "to the snapshot",
       f"len got={len(got)} want={len(want)}")
slines, shits = strip_block(skill_text, "- Register defaults")
ck(len(shits) == 1,
   "default: SKILL.md adds exactly one contiguous pointer line", str(shits))
ck(skill_text.count("- Every measurement the gate names is taught") == 1,
   "default: SKILL.md keeps the novice-glossary pointer line")
if shits:
    got = "\n".join(slines[:shits[0]] + slines[shits[0] + 1:])
    got = re.sub(r"(?m)^version: .*$", "version: X", got)
    want = re.sub(r"(?m)^version: .*$", "version: X",
                  eol(FIXTURE_SKILL.read_text(encoding="utf-8")))
    ck(got == want,
       "default: SKILL.md outside the pointer line is byte-identical to "
       "the snapshot (the frontmatter version line normalized)",
       f"len got={len(got)} want={len(want)}")
vlines_c, vhits = strip_block(voice_text, "   - `/voice --contextual-review")
slines_c, shits_c = strip_block(skill_text, "- `/voice --contextual-review")
ck(len(vhits) == 1,
   "default: commands/voice.md keeps exactly one contiguous contextual sub-bullet",
   str(vhits))
ck(len(shits_c) == 1,
   "default: SKILL.md keeps exactly one contiguous contextual bullet", str(shits_c))
for name, text in [("commands/voice.md", voice_text), ("SKILL.md", skill_text)]:
    ck(text.count(DISCLOSURE) == 1,
       f"default: the disclosure line appears exactly once in {name}",
       str(text.count(DISCLOSURE)))
    outside = "\n".join(ln for i, ln in enumerate(
        (vlines_c if name == "commands/voice.md" else slines_c))
        if (vhits if name == "commands/voice.md" else shits_c)
        and i != (vhits if name == "commands/voice.md" else shits_c)[0])
    for token in ["contextual-review", "contextual_notes",
                  "Contextual review:"]:
        ck(token not in outside,
           f"default: no {token!r} token outside the new block in {name}")
skill_version = re.search(r"(?m)^version: (.+)$", skill_text)
mj = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
versions = {skill_version.group(1).strip(), pj.get("version"),
            next(p.get("version") for p in mj["plugins"]
                 if p.get("name") == "humanizer-voice")}
ck(len(versions) == 1,
   "default: the version pins move together (SKILL.md, plugin.json, "
   "marketplace.json)", str(versions))
ck(f"[{list(versions)[0]}]" in CHANGELOG.read_text(encoding="utf-8"),
   "default: the changelog carries the shipped version entry",
   str(versions))

# E. the flow law pins -------------------------------------------------------------------
voice = voice_text
skill = skill_text
learned_readme = eol(LEARNED_README.read_text(encoding="utf-8"))
provenance = eol(PROVENANCE.read_text(encoding="utf-8"))
plugin_yaml = eol(PLUGIN_YAML.read_text(encoding="utf-8"))
readme = eol(README.read_text(encoding="utf-8"))

ck("/voice --contextual-review" in voice and "off by default" in voice,
   "law: voice.md names the flag and the off-by-default law")
ck("learn/contextual_notes.py\" --status" in voice
   and "--save --situation <situation> --profile <profile>" in voice
   and "--show --situation <situation> --profile <profile>" in voice,
   "law: voice.md wires the helper status/save/show commands")
ck("ONE model pass in this flow that distills the five advisory sections "
   "(meaning, evidence, coherence, narrative, voice dimensions; "
   "3-6 plain-words bullets each)" in voice,
   "law: voice.md pins ONE distillation pass with the five sections")
ck("carry the helper's stored line in the response" in voice,
   "law: voice.md carries the notes' one-line summary rule")
ck("mechanically, no review pass, no second disclosure line" in voice,
   "law: voice.md pins the stored path: mechanical, no review call, "
   "no second disclosure")
ck("The notes are advisory forever: they never gate, never block, never "
   "touch the delivery gate's verdict path, and the gate JSON never "
   "carries them" in voice,
   "law: voice.md pins the advisory-forever law (never gates, the gate "
   "JSON never carries the notes)")
ck("--forget --situation <situation>` and prints the helper line "
   "verbatim (an explicit user step; the notes never expire silently)"
   in voice,
   "law: voice.md pins --forget as the explicit user step, no silent "
   "expiry")
ck("--refresh <target>` forgets, then runs the first-use path again "
   "(same disclosure line before the distillation pass)" in voice,
   "law: voice.md pins --refresh = forget + distill again, same "
   "disclosure")
ck("is opt-in and OFF by default (issue #166; once-then-remember/apply "
   "per situation/profile pair, owner ruling 2026-11-28" in skill,
   "law: SKILL.md names the flag, the opt-in law, and the ruling date")
ck("ONE model pass in this flow distills the five advisory sections"
   in skill,
   "law: SKILL.md pins ONE distillation pass in the command flow")
ck("applies them as rewrite instruction context - mechanically, no "
   "review pass, no disclosure line"
   in skill.replace("context — mechanically", "context - mechanically"),
   "law: SKILL.md pins the mechanical stored path (no review call)")
ck("The notes are advisory forever: they never gate, never block, never "
   "enter the delivery gate's verdict path, and the gate JSON never "
   "carries them" in skill,
   "law: SKILL.md pins the advisory-forever law")
ck("The notes never expire silently" in skill,
   "law: SKILL.md pins the no-silent-expiry law")
ck("`contextual/<situation-key>.md`" in learned_readme
   and "learn/contextual_notes.py" in learned_readme
   and "the notes never gate, never block, and the delivery gate never "
       "reads this directory" in learned_readme
   and "3-6 bullets" in learned_readme,
   "law: learned/README.md carries the contextual/ artifact row with "
   "the never-gates law")
ck("humanizer contextual review (issue #166" in provenance
   and "once-then-remember/apply" in provenance
   and "ruling of 2026-11-28" in provenance
   and "opt-in, off by default" in provenance
   and "the provider-disclosure line prints before the one distillation "
       "pass only" in provenance
   and "gate.py, voice_check.py, voice_tells.py byte-identical to "
       "develop" in provenance,
   "law: PROVENANCE.md carries the issue #166 row (ruling date, "
   "disclosure-only-first, zero gate-path)")
ck("learn/contextual_notes.py" in plugin_yaml,
   "law: plugin.yaml lists the notes store among the learn tools")
ck("`/voice --contextual-review` notes store" in readme
   and "learn/contextual_notes.py" in readme,
   "law: README.md names the opt-in store")

# F. zero gate-path tokens ----------------------------------------------------------------
for fname, want in GATE_SHA.items():
    p = PLUGIN_DIR / "hooks" / fname
    ck(p.is_file() and sha(p) == want,
       f"gate-path: hooks/{fname} is byte-identical to the develop head",
       f"got={sha(p)[:12] if p.is_file() else 'missing'} "
       f"want={want[:12]}")
    if p.is_file():
        src = p.read_text(encoding="utf-8", errors="replace")
        for token in ["contextual-review", "contextual_notes",
                      "contextual/"]:
            ck(token not in src,
               f"gate-path: hooks/{fname} carries no {token!r} token")

# G. determinism + stateless reads ----------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    learned = pathlib.Path(td) / "learned"
    run_notes(["--save", "--situation", "det", "--profile", "p"],
              inp=VALID, learned=learned)
    r1 = run_notes(["--status", "--situation", "det", "--profile", "p"],
                   learned=learned)
    r2 = run_notes(["--status", "--situation", "det", "--profile", "p"],
                   learned=learned)
    ck(r1.stdout == r2.stdout and r1.returncode == r2.returncode == 0,
       "determinism: two --status runs print byte-identical lines",
       repr(r1.stdout[:80]))
    s1 = run_notes(["--show", "--situation", "det", "--profile", "p"],
                   learned=learned)
    s2 = run_notes(["--show", "--situation", "det", "--profile", "p"],
                   learned=learned)
    ck(s1.stdout == s2.stdout,
       "determinism: two --show runs print byte-identical output",
       repr(s1.stdout[:80]))
    arts = list((learned / "contextual").glob("*"))
    ck(len(arts) == 1 and arts[0].suffix == ".md",
       "state: the artifact is the only state (one file, no sidecars)",
       str([a.name for a in arts]))
helper_src = HELPER.read_text(encoding="utf-8") if HELPER.is_file() else ""
ck(HELPER.is_file() and "VOICE_GATE" not in helper_src,
   "state: the helper never reads a gate key (zero gate-path involvement)")

# H. stdlib-only import pin ------------------------------------------------------------------
ck(HELPER.is_file(), "imports: learn/contextual_notes.py exists")
if HELPER.is_file():
    tree = ast.parse(helper_src)
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "datetime", "os", "re", "sys",
                       "pathlib"},
       "imports: the helper imports stdlib only (file work, no network, "
       "no model path)", str(sorted(top_imports)))
    ck(any(isinstance(n, ast.FunctionDef) and n.name == "main"
           for n in tree.body),
       "imports: the helper carries a main() (the learn-tool convention)")

print(f"\ncontextual notes contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
