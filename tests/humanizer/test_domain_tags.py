#!/usr/bin/env python3
"""Contract tests for the domain pre-scan (issue #163; additive, flag-only).

Run: python3 tests/humanizer/test_domain_tags.py
Exit 0 = every contract gate green.

Sections:

A. Mechanical interval rules (domain_intervals, one pass per document)
   1. code: fenced backtick blocks (an opener line holds a backtick run of
      three or more; the closer is a later line that holds only a run at
      least as long; an unclosed fence runs to the end of the document)
      and inline spans (a backtick run closes at the next run of the same
      length; an unmatched opener stays literal text).
   2. quote: maximal runs of consecutive lines whose first non-space
      character is '>'; a blank or unmarked line ends the run; a lazy
      continuation line stays prose.
   3. syntax: URL shapes (http://, https://, www.), filesystem path tokens
      (non-space runs holding '/' or '\\'), and the identifier shapes
      snake_case / dotted.path / CamelCase; plain words and bare acronyms
      stay out.
B. Classification: the match-START offset decides; precedence
   code > quote > syntax > prose (one test per class + each pair).
C. Byte identity + key order: hit strings equal the string layer exactly,
   "domain" is appended LAST in every finding object.
D. Flag-only: no suppression, no drop, no re-weight; a tell inside a code
   span still fails the gate; the pass JSON stays untouched.
E. Surfaces: voice_check lines + --json, the gate findings array and the
   [domain: X] fix-line tag, state-file and daneel rules classified, and
   vector-layer hits stay untagged (no document offset).
F. Structure: every interval set is merged, sorted, and overlap-free (the
   bisect precondition). No wall-clock asserts anywhere (measurement lives
   outside the suite, reported in the PR).
"""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/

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


vt = load_module("domain_voice_tells", PLUGIN_DIR / "hooks" / "voice_tells.py")

# A. Mechanical interval rules -------------------------------------------------
# A1 code: inline spans (single and multi backtick, same-length closing)
t = "Keep the `seamless` helper."
iv = vt.domain_intervals(t)["code"]
ck(len(iv) == 1 and t[iv[0][0]:iv[0][1]] == "`seamless`"
   and vt.domain_class(10, vt.domain_intervals(t)) == "code",
   "code: a single-backtick span is one code interval over the span text")
t = "Run the ``seamless`` tool."
iv = vt.domain_intervals(t)["code"]
ck(len(iv) == 1 and t[iv[0][0]:iv[0][1]] == "``seamless``",
   "code: a multi-backtick span closes at the same-length run")
t = "``a ` b`` tail"
iv = vt.domain_intervals(t)["code"]
ck(len(iv) == 1 and t[iv[0][0]:iv[0][1]] == "``a ` b``",
   "code: a shorter run inside a span is content, not a closer")
t = "a ` b and c"
ck(vt.domain_intervals(t)["code"] == [],
   "code: an unmatched opener stays literal text (no interval)")
# A1 code: fenced blocks
t = "```python\nseamless body\n```\nafter the fence"
dom = vt.domain_intervals(t)
ck(len(dom["code"]) == 1 and dom["code"][0][0] == 0
   and vt.domain_class(t.index("seamless"), dom) == "code"
   and vt.domain_class(t.index("after"), dom) == "prose",
   "code: a fenced block with an info string classifies code, the next line prose")
t = "```\nplain\n```"
dom = vt.domain_intervals(t)
ck(len(dom["code"]) == 1 and dom["code"][0][0] == 0 and dom["code"][0][1] == len(t),
   "code: a plain fence covers its block")
t = "```\nseamless text runs on"
dom = vt.domain_intervals(t)
ck(len(dom["code"]) == 1 and dom["code"][0][1] == len(t)
   and vt.domain_class(t.index("seamless"), dom) == "code",
   "code: an unclosed fence runs to the end of the document")
# A2 quote
t = "top\n> quoted line\n> more\nbottom"
dom = vt.domain_intervals(t)
ck(dom["quote"] and all(vt.domain_class(p, dom) == "quote"
                        for p in (t.index("> quoted"), t.index("> more")))
   and vt.domain_class(t.index("top"), dom) == "prose"
   and vt.domain_class(t.index("bottom"), dom) == "prose",
   "quote: consecutive '>'-first lines form quote intervals, neighbors stay prose")
t = "> first\n\n> second"
dom = vt.domain_intervals(t)
ck(len(dom["quote"]) == 2,
   "quote: a blank line ends the run (two runs, not one)")
t = "> quoted\nlazy continuation"
dom = vt.domain_intervals(t)
ck(vt.domain_class(t.index("lazy"), dom) == "prose",
   "quote: a lazy continuation line stays prose (mechanical '>'-run rule)")
# A3 syntax
t = "see https://a.io/p and http://b.io and www.c.io here"
dom = vt.domain_intervals(t)
urls = [t[s:e] for s, e in dom["syntax"] if t[s:e].startswith(("https://", "http://", "www."))]
ck(sorted(urls) == ["http://b.io", "https://a.io/p", "www.c.io"],
   "syntax: URL shapes (http, https, www) cover their non-space runs")
t = "open src/app/x.py and C:\\temp\\y.txt"
dom = vt.domain_intervals(t)
paths = [t[s:e] for s, e in dom["syntax"]]
ck("src/app/x.py" in paths and "C:\\temp\\y.txt" in paths,
   "syntax: filesystem path tokens ('/' or '\\') are one syntax interval each")
t = "snake_case and dotted.path and CamelCase and AI and plain"
dom = vt.domain_intervals(t)
words = {t[s:e] for s, e in dom["syntax"]}
ck({"snake_case", "dotted.path", "CamelCase"} <= words
   and "AI" not in words and "plain" not in words and "and" not in words,
   "syntax: identifier shapes are snake_case, dotted.path, CamelCase; "
   "bare acronyms and plain words stay out",
   str(sorted(words)))

# B. Classification (match-START rule; precedence code > quote > syntax > prose)
def classes(text):
    """({label -> domain} per finding, findings) for one probe text. The key
    is the full label (everything before the ' (near:' context)."""
    fnd = vt.scan_findings(text)
    return fnd, {f["hit"].split(" (near:")[0]: f["domain"] for f in fnd}

# one test per class: the same probe carries two distinct patterns so each
# finding's class is pinned independently (the register fires once per
# pattern, first match wins)
fnd, got = classes("Keep the `seamless` helper and the plain seamless text.")
ck(got.get("banned word 'seamless(ly)'") == "code"
   and sum(1 for f in fnd) == 1,
   "classify: a pattern hit inside an inline code span classifies code")
fnd, got = classes("> In order to ship, read the seamless note.")
ck(got.get("filler 'in order to' (use 'to')") == "quote",
   "classify: a hit inside a block quote classifies quote")
fnd, got = classes("See https://example.com/unlock before the seamless launch.")
ck(got.get("banned word 'unlock' (state the concrete outcome)") == "syntax"
   and got.get("banned word 'seamless(ly)'") == "prose",
   "classify: a hit inside a URL is syntax, the same word in prose is prose")
fnd, got = classes("Open config/app/seamless.py before the plain seamless call.")
ck(got.get("banned word 'seamless(ly)'") == "syntax",
   "classify: a hit inside a filesystem path token is syntax")
fnd, got = classes("Load the seamless.flow module before the plain seamless call.")
ck(got.get("banned word 'seamless(ly)'") == "syntax",
   "classify: a hit inside a dotted.path identifier is syntax")
# precedence pairs
fnd, got = classes("> the `seamless` quote line")
ck(got.get("banned word 'seamless(ly)'") == "code",
   "precedence: code > quote (a span inside a quote line reads code)")
fnd, got = classes("check `https://a.io/unlock` here")
ck(got.get("banned word 'unlock' (state the concrete outcome)") == "code",
   "precedence: code > syntax (a URL inside a span reads code)")
fnd, got = classes("> see https://a.io/unlock today")
ck(got.get("banned word 'unlock' (state the concrete outcome)") == "quote",
   "precedence: quote > syntax (a URL inside a quote line reads quote)")
# the match-START offset decides: a fence covering the first character of the
# match makes the whole finding code even though the match runs past prose
t = "```\nseamless"
ck(vt.scan_findings(t)[0]["domain"] == "code",
   "classify: the match-START offset decides (start inside the fence -> code)")

# C. Byte identity + key order -------------------------------------------------
PROSE_PROBE = ("In order to move the audit forward, the team unlocked seamless "
               "value during the review.")
hits = vt.find_regex_hits(PROSE_PROBE)
fnd = vt.scan_findings(PROSE_PROBE)
ck(bool(hits) and [f["hit"] for f in fnd] == hits
   and all(list(f) == ["hit", "domain"] and f["domain"] == "prose" for f in fnd),
   "byte identity: pure-prose findings keep the exact string-layer hits, "
   f"domain appended last as prose ({len(hits)} hits)")
ck(json.dumps(fnd[0]).endswith('"domain": "prose"}'),
   "byte identity: json.dumps serializes domain as the final key")
MIXED_PROBE = ("Keep the `leverage` helper, open config/app/seamless.py, and then:\n"
               "> In order to audit, read the note\nplain unlock prose after "
               "the review.")
hits_m = vt.find_regex_hits(MIXED_PROBE)
fnd_m = vt.scan_findings(MIXED_PROBE)
doms = {f["domain"] for f in fnd_m}
ck([f["hit"] for f in fnd_m] == hits_m
   and {"code", "syntax", "quote", "prose"} <= doms
   and all(list(f) == ["hit", "domain"] for f in fnd_m),
   "byte identity: mixed doc keeps every hit string; all four classes appear; "
   "key order hit->domain everywhere",
   str(sorted(doms)))

# D. Flag-only: the class never suppresses, drops, or re-weights ---------------
CODE_TELL = "Run `leverage` now in the build script."
ck(len(vt.find_regex_hits(CODE_TELL)) == 1,
   "flag-only: a tell inside a code span still fires on the string layer")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env = {**os.environ, "VOICE_GATE_VECTOR": "off", "HERMES_HOME": str(tdp),
           "VOICE_GATE_LOG": str(tdp / "gate.log")}
    r = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "gate.py"),
                        "--surface", "public"], input=CODE_TELL,
                       capture_output=True, text=True, errors="replace", env=env)
    try:
        j = json.loads(r.stdout)
        ck(r.returncode == 4 and j["status"] == "fail",
           "flag-only: the gate still fails a code-span-only tell document (no auto-skip)")
    except Exception as e:
        ck(False, "flag-only: gate fail JSON parse on a code-span tell", repr(e))
    clean = ("The scanner loads the rules from the shared module, so the hook "
             "and the checker cannot drift.")
    r2 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "gate.py"),
                         "--surface", "public"], input=clean,
                        capture_output=True, text=True, errors="replace", env=env)
    try:
        j2 = json.loads(r2.stdout)
        ck(r2.returncode == 0 and j2["status"] == "pass" and "findings" not in j2
           and list(j2) == ["status", "surface", "tokens_to_model", "instrument",
                            "measures"],
           "flag-only: the pass JSON keeps its shape (no findings key; the "
           "additive keys are the 1.16.0 instrument stamp and measures)")
    except Exception as e:
        ck(False, "flag-only: gate pass JSON parse", repr(e))

# E. Surfaces ------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned-state"
    learned.mkdir()
    env = {**os.environ, "VOICE_GATE_VECTOR": "off", "HERMES_HOME": str(tdp),
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(learned)}
    probe = tdp / "probe.md"
    probe.write_text("In order to move forward, the team unlocked seamless value "
                     "during the audit, and the review reads it.")
    r = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "voice_check.py"),
                        str(probe)], capture_output=True, text=True, errors="replace", env=env)
    lines = r.stdout.splitlines()
    want = vt.find_regex_hits(probe.read_text(encoding="utf-8"))
    ok_lines = (r.returncode == 1 and lines and lines[0].startswith("FAIL ")
                and len(lines) == 1 + len(want)
                and all(lines[i + 1] == f"  - {h} [domain: prose]"
                        for i, h in enumerate(want)))
    ck(ok_lines,
       "surface: voice_check human lines carry the additive [domain: prose] tag, "
       "prefix byte-identical",
       repr(lines[:2]))
    # clean text: exit 0 + marker in the learned-state dir (issue #171 moved it
    # out of the user content folders; exit code and PASS line unchanged)
    clean_f = tdp / "clean.md"
    clean_f.write_text("The scanner loads the rules from the shared module, "
                       "so the hook and the checker cannot drift.")
    r2 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "voice_check.py"),
                         str(clean_f)], capture_output=True, text=True, errors="replace", env=env)
    _saved_learned = vt.LEARNED_DIR
    vt.LEARNED_DIR = learned
    try:
        _marker = vt.voice_pass_marker(clean_f)
    finally:
        vt.LEARNED_DIR = _saved_learned
    ck(r2.returncode == 0 and "PASS" in r2.stdout
       and _marker.is_file() and _marker.parent == learned
       and not list(tdp.glob("*.voice-pass")),
       "surface: voice_check clean pass writes the marker into the learned-state "
       "dir, exit 0 (location moved by #171, exit + PASS line unchanged)")
    # --json: one finding object per line, domain last, exit codes unchanged
    r3 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "voice_check.py"),
                         "--json", str(probe)], capture_output=True, text=True, errors="replace", env=env)
    try:
        rows = [json.loads(line) for line in r3.stdout.strip().splitlines()]
        ck(r3.returncode == 1 and rows
           and all(list(row) == ["hit", "domain"] and row["domain"] in vt.DOMAIN_CLASSES
                   for row in rows),
           "surface: voice_check --json emits one finding object per line, "
           "domain key last, exit 1 on tells")
    except Exception as e:
        ck(False, "surface: voice_check --json parse", repr(e))
    # gate fail JSON: additive findings array + [domain: X] fix-line tag
    r4 = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "hooks" / "gate.py"),
                         "--surface", "public"],
                        input="Use `leverage` in the build script before the audit reads the seamless stack.",
                        capture_output=True, text=True, errors="replace", env=env)
    try:
        j4 = json.loads(r4.stdout)
        fnds = j4.get("findings")
        tagged = [ln for ln in j4.get("instruction", "").splitlines()
                  if "[domain: " in ln]
        ck(r4.returncode == 4 and isinstance(fnds, list) and fnds
           and all(list(f) == ["hit", "domain"]
                   and f["domain"] in vt.DOMAIN_CLASSES for f in fnds)
           and any(f["domain"] == "code" for f in fnds)
           and len(tagged) >= 1
           and list(j4)[:6] == ["status", "surface", "hit_count", "reported",
                                "instruction_char_budget", "instruction"]
           and list(j4)[-1] == "findings",
           "surface: the gate fail JSON gains the findings array (objects end with "
           "the domain key, existing key order unchanged) and pattern fix lines "
           "carry the [domain: X] tag")
    except Exception as e:
        ck(False, "surface: gate findings JSON parse", repr(e))
    # state-file pattern classified through the same pre-scan (loader chain)
    stf = tdp / "voice-rules.json"
    stf.write_text(json.dumps({"format": 1, "sources": {"manual": {"patterns": [
        {"pattern": "\\bseamless\\b", "label": "state pattern 'seamless'"}]}}}))
    saved_state = os.environ.get("VOICE_RULES_STATE")
    os.environ["VOICE_RULES_STATE"] = str(stf)
    try:
        fnd_q = vt.scan_findings("> the seamless note in a quote\n\nplain seamless prose")
        state_hits = [f for f in fnd_q if f["hit"].startswith("state pattern")]
        ck(len(state_hits) == 1 and state_hits[0]["domain"] == "quote",
           "surface: a state-file pattern classifies through the same pre-scan (quote)")
    finally:
        if saved_state is None:
            os.environ.pop("VOICE_RULES_STATE", None)
        else:
            os.environ["VOICE_RULES_STATE"] = saved_state
    # daneel voice-rules YAML layer classified too (env-gated layer)
    try:
        import yaml  # the layer itself imports lazily; skip like the plugin does
        yml = tdp / "rules.yaml"
        yml.write_text("rules:\n  no-unlock:\n    pattern: '\\bunlocked\\b'\n"
                       "    message: 'state the plain verb'\n")
        saved_yaml = os.environ.get("DANEEL_RULES_YAML")
        os.environ["DANEEL_RULES_YAML"] = str(yml)
        try:
            # the layer reads the env at module import: a fresh module instance
            # carries the configured rules into the same pre-scan
            vt_yaml = load_module("domain_voice_tells_yaml",
                                  PLUGIN_DIR / "hooks" / "voice_tells.py")
            fnd_d = vt_yaml.scan_findings("see https://a.io/unlocked today")
            d_hits = [f for f in fnd_d if f["hit"].startswith("daneel")]
            ck(len(d_hits) == 1 and d_hits[0]["domain"] == "syntax",
               "surface: a daneel voice-rules hit classifies through the same pre-scan (syntax)")
        finally:
            if saved_yaml is None:
                os.environ.pop("DANEEL_RULES_YAML", None)
            else:
                os.environ["DANEEL_RULES_YAML"] = saved_yaml
    except ImportError:
        print("SKIP surface: daneel voice-rules layer (pyyaml not installed locally; CI installs it)")
    # vector-layer hits carry no domain (no document offset) and stay out of scan_findings
    fnd_v = vt.scan_findings("In order to move forward, the team unlocked seamless "
                             "value during the audit, and the review reads it.")
    ck(all(not f["hit"].startswith("vector tell") for f in fnd_v),
       "surface: vector-layer hits never enter the domain-tagged findings (no offset)")

# F. Structure: merged, sorted, overlap-free (the bisect precondition) ---------
MIXED_DOC = ("# Title\n\nIn order to be seamless, use `leverage` from config/app/x.py.\n\n"
             "> quoted seamless note\n\nSee https://a.io/unlock and the CamelCase "
             "snake_case dotted.path tokens.\n\n```py\nseamless code fence\n```\n")
for name, ivs in vt.domain_intervals(MIXED_DOC).items():
    ok_shape = (ivs == sorted(ivs)
                and all(a[1] < b[0] for a, b in zip(ivs, ivs[1:])))
    ck(ok_shape, f"structure: {name} intervals are sorted and overlap-free",
       str(ivs[:3]))

print(f"\ndomain tags: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
