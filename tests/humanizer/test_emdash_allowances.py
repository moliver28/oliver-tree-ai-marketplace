#!/usr/bin/env python3
"""Em-dash formatting allowance contract tests (issue #168).

Run: python3 tests/humanizer/test_emdash_allowances.py
(also loads clean under: python -m unittest tests.humanizer.test_emdash_allowances)
Exit 0 = every contract gate green.

The em-dash ban stays total for prose; two formatting-use shapes are exempt
in the scan layer (hooks/voice_tells.py regex layer, every caller that rides
it): the bullet-label separator and the em-dash-only table cell. Prose inside
bullets/tables stays governed.

Sections:

A. the probe matrix (allow / allow / flag / flag)
   1. allow: the bullet-label separator ("- Status <dash> Ready": the dash
      ends a short list-item label before a non-empty value) passes the gate
      (exit 0, status pass) and produces no em-dash entry in the scan layer.
   2. allow: the em-dash-only table cell ("| Status | <dash> |") passes.
   3. flag: a prose dash inside a bullet body sentence fails with the
      em-dash hit.
   4. flag: a table cell with the dash around words fails with the em-dash
      hit.
B. prose stays governed (the allowance bounds, line-aware)
   1. a second dash after an allowed label-value pair flags, and the single
      em-dash entry reports the FIRST governed dash (the coverage law: the
      allowance never hides a later prose dash).
   2. a clause-sized bullet body sentence flags (the label bound rejects it).
   3. a bullet label carrying sentence-ending punctuation flags.
   4. a dangling dash (no value side) flags.
   5. a non-bullet labeled line ("Status <dash> Ready") flags (the allowance
      is list-item scoped; plain prose lines stay governed).
   6. an ordered-list item ("1. Status <dash> Ready") flags (the bullet
      convention matches the gate's ste_hits one: [-* bullet] + space).
   7. a dash inside a code fence or inline code that looks like a table row
      flags (code stays governed; the flag-only domain law).
   8. a dash-only cell among several cells passes.
   9. a bold label and a two-word label pass.
C. prose golden byte-identity: the fail JSON of a prose-only doc (dashes
   outside the two shapes) is byte-identical to the pre-#168 gate row
   (captured from pristine develop at 62dd7b5, stdin and --file modes
   identical; the ruleset_version moved 1.16.2 -> 1.16.3 with the manifests,
   the only expected delta).
D. determinism: the same input twice prints the same bytes (probes + the
   golden doc). No wall-clock asserts anywhere.
E. rider consistency: voice_check.py --json sees the same exemptions (the
   allowed shapes exit 0; a prose dash exits 1 with the em-dash finding),
   so the hook and the checker cannot drift.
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
GATE = PLUGIN_DIR / "hooks" / "gate.py"
CHECK = PLUGIN_DIR / "hooks" / "voice_check.py"
TELLS = PLUGIN_DIR / "hooks" / "voice_tells.py"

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


DASH = "\u2014"

# The four probe lines of issue #168 (the exact request: allow / allow /
# flag / flag), plus the boundary texts of section B.
BULLET_LABEL = "- Status " + DASH + " Ready\n"
CELL_ONLY = "| Status | " + DASH + " |\n"
BULLET_PROSE = "- I built the thing " + DASH + " it shipped\n"
CELL_WORDS = "| Result | shipped " + DASH + " on time |\n"
MULTI_DASH = ("- Status " + DASH + " Ready, and the second dash " + DASH
              + " stays governed\n")
LONG_CLAUSE = "- Built the parser from scratch at home " + DASH + " shipped on time\n"
LABEL_PERIOD = "- Status. " + DASH + " Ready\n"
DANGLING = "- Status " + DASH + "\n"
NON_BULLET = "Status " + DASH + " Ready\n"
ORDERED = "1. Status " + DASH + " Ready\n"
CODE_FENCE = "```\n| " + DASH + " |\n```\n"
INLINE_CODE = "The row `" + DASH + "` stays literal\n"
CELL_ONLY_MULTI = "| one | " + DASH + " | two |\n"
BOLD_LABEL = "- **Status** " + DASH + " Ready\n"
TWO_WORD_LABEL = "- Current status " + DASH + " Ready\n"
MIXED_DOC = ("- Status " + DASH + " Ready\n"
             "\n"
             "The parser shipped late " + DASH + " the client noticed.\n")

# The prose-only golden doc: every dash sits outside the two allowance
# shapes, so the pre-#168 gate row must reproduce byte for byte (section C).
PROSE_GOLDEN_DOC = ("The first draft carried the old frame " + DASH
                    + " the revision kept it.\n"
                    "\n"
                    "The note ran long " + DASH
                    + " the close still named one owner and one date.\n"
                    "\n"
                    "We shipped the parser " + DASH + " the tests stayed green.\n")

# The pre-#168 gate row (captured from pristine develop at 62dd7b5, both
# stdin and --file modes, byte-identical). The ruleset_version moved
# 1.16.2 -> 1.16.3 with the manifests in the same patch (the pin law); that
# substitution is the only expected delta. Raw string: the JSON's own
# escaping (\n, \u2014) stays literal.
PROSE_GOLDEN_JSON = r'''{"status": "fail", "surface": "public", "hit_count": 1, "reported": 1, "instruction_char_budget": 900, "instruction": "REPAIR, DO NOT REWRITE. Each line below names one rule break with its nearby context. Patch that phrase in place; keep voice, length, and all other text identical. Do not paste the full text back unless the surface forces one final copy.\n- em dash (U+2014): use comma, period, colon or parentheses (near: 'ft carried the old frame \u2014 the revision kept it.  T') -> Replace with comma, period, colon, or parentheses in place. [domain: prose]", "instrument": {"ruleset_version": "1.16.3", "battery_version": "1.3.0", "learned_digests": "none", "surface": "public", "situation": "public", "profile": "public"}, "words": 32, "family_counts": {"em dash": 1}, "measures": {"pairs": [[1, 2, 0.0, 0], [2, 3, 0.0, 0]], "repeats": 0, "polite": 0.03, "strat": {"15": 1}, "conc_mean": 3.47, "conc_cov": 95.5, "conc_n": [22, 21]}, "findings": [{"hit": "em dash (U+2014): use comma, period, colon or parentheses (near: 'ft carried the old frame \u2014 the revision kept it.  T')", "domain": "prose"}]}'''


def gate_env(tdp):
    """Hermetic gate env: tmp home/log/learned, vector layer off, no mode /
    exceptions / daneel keys inherited from the machine."""
    env = {**os.environ, "HERMES_HOME": str(tdp), "VOICE_GATE_VECTOR": "off",
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    for key in ("VOICE_GATE_MODE", "VOICE_GATE_EXCEPTIONS",
                "DANEEL_RULES_YAML", "VOICE_RULES_STATE", "VOICE_STYLE_EMBED"):
        env.pop(key, None)
    return env


def run_gate(text, tdp, extra=None):
    """File mode (the deterministic UTF-8 read path: the probes carry a
    non-ASCII character, so stdin piped through a cp1252 locale could
    mojibake it before the scan sees it)."""
    doc = tdp / "doc.md"
    doc.write_text(text, encoding="utf-8", newline="\n")
    argv = [sys.executable, "-I", str(GATE), "--file", str(doc)]
    if extra:
        argv += extra
    return subprocess.run(argv, capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          env=gate_env(tdp))


def gate_row(text, tdp, extra=None):
    r = run_gate(text, tdp, extra)
    try:
        return r.returncode, json.loads(r.stdout.strip())
    except Exception as e:
        return r.returncode, {"_stdout": r.stdout, "_stderr": r.stderr,
                              "_err": repr(e)}


def emdash_hits(tells, text):
    """The em-dash entries of the scan layer: [(hit, start)] filtered to the
    em-dash register entry."""
    return [(h, p) for h, p in tells.regex_hits_with_pos(text)
            if h.startswith("em dash")]


# The scan layer loads once per suite run against a temp state chain, so the
# embedded register is the scanned register and nothing machine-local rides
# in.
_tdir = tempfile.TemporaryDirectory()
_tdp = pathlib.Path(_tdir.name)
os.environ["HERMES_HOME"] = str(_tdp)
os.environ["VOICE_RULES_STATE"] = str(_tdp / "absent-state.json")
os.environ["VOICE_LEARNED_DIR"] = str(_tdp / "learned")
os.environ["VOICE_GATE_LOG"] = str(_tdp / "gate.log")
tells = load_module("voice_tells_emdash_contract", TELLS)

# A. the probe matrix -------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    for name, text, want_pass in (
            ("A1 bullet-label separator", BULLET_LABEL, True),
            ("A2 em-dash-only table cell", CELL_ONLY, True),
            ("A3 prose dash in a bullet body sentence", BULLET_PROSE, False),
            ("A4 prose dash in a table cell with words", CELL_WORDS, False)):
        code, row = gate_row(text, tdp)
        ck(code == (0 if want_pass else 4) and row.get("status") == ("pass" if want_pass else "fail"),
           f"{name}: gate exit {'0 pass' if want_pass else '4 fail'}",
           f"exit={code} row={row.get('status')}")
        if want_pass:
            ck("findings" not in row and "hit_count" not in row,
               f"{name}: no findings ride the pass row (the exempt dash "
               "produces no finding)",
               repr(row.get("findings")))
        else:
            hits = [f["hit"] for f in row.get("findings", [])
                    if f["hit"].startswith("em dash")]
            ck(len(hits) == 1 and DASH in hits[0],
               f"{name}: exactly one em-dash finding names the governed dash",
               repr(row.get("findings")))
    # The scan layer agrees with the gate rows (same helpers).
    ck(emdash_hits(tells, BULLET_LABEL) == [],
       "A1 scan layer: the exempt bullet-label dash produces no entry",
       repr(emdash_hits(tells, BULLET_LABEL)))
    ck(emdash_hits(tells, CELL_ONLY) == [],
       "A2 scan layer: the exempt dash-only cell produces no entry",
       repr(emdash_hits(tells, CELL_ONLY)))
    a3 = emdash_hits(tells, BULLET_PROSE)
    ck(len(a3) == 1 and a3[0][1] == BULLET_PROSE.index(DASH),
       "A3 scan layer: the prose dash in the bullet flags at its offset",
       repr(a3))
    a4 = emdash_hits(tells, CELL_WORDS)
    ck(len(a4) == 1 and a4[0][1] == CELL_WORDS.index(DASH),
       "A4 scan layer: the prose dash in the words-cell flags at its offset",
       repr(a4))

# B. prose stays governed ---------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    code, row = gate_row(MULTI_DASH, tdp)
    governed = MULTI_DASH.index(DASH, MULTI_DASH.index(DASH) + 1)
    ck(code == 4 and row.get("status") == "fail",
       "B1 a second dash after an allowed label-value pair flags",
       f"exit={code}")
    b1 = emdash_hits(tells, MULTI_DASH)
    ck(len(b1) == 1 and b1[0][1] == governed,
       "B1 the single entry reports the FIRST governed dash (the second one)",
       f"want offset {governed}, got {b1}")
    for name, text, label in (
            ("B2 clause-sized bullet body sentence", LONG_CLAUSE, "flag"),
            ("B3 label with sentence-ending punctuation", LABEL_PERIOD, "flag"),
            ("B4 dangling dash (no value side)", DANGLING, "flag"),
            ("B5 non-bullet labeled line", NON_BULLET, "flag"),
            ("B6 ordered-list item", ORDERED, "flag"),
            ("B7 dash inside a code fence", CODE_FENCE, "flag"),
            ("B7 dash inside inline code", INLINE_CODE, "flag"),
            ("B8 dash-only cell among several cells", CELL_ONLY_MULTI, "pass"),
            ("B9 bold label", BOLD_LABEL, "pass"),
            ("B9 two-word label", TWO_WORD_LABEL, "pass")):
        code, row = gate_row(text, tdp)
        want_pass = label == "pass"
        ck(code == (0 if want_pass else 4)
           and row.get("status") == ("pass" if want_pass else "fail"),
           f"{name}: {label}",
           f"exit={code} row={row.get('status')}")
    # B7 at the scan layer: the fence line alone (no surrounding fence in the
    # file-mode row above is needed - the fence pair is in the text).
    ck(len(emdash_hits(tells, CODE_FENCE)) == 1,
       "B7 scan layer: the fenced table row stays governed",
       repr(emdash_hits(tells, CODE_FENCE)))
    # The mixed doc: the allowed bullet-label row passes through, the prose
    # paragraph still flags - and at the PROSE dash, not the allowed one.
    code, row = gate_row(MIXED_DOC, tdp)
    bmx = emdash_hits(tells, MIXED_DOC)
    ck(code == 4 and len(bmx) == 1
       and bmx[0][1] == MIXED_DOC.rindex(DASH),
       "mixed doc: the allowed bullet-label dash stays exempt, the prose "
       "dash flags at its own offset",
       f"exit={code} hits={bmx}")

# C. prose golden byte-identity ---------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    code, row = gate_row(PROSE_GOLDEN_DOC, tdp)
    out = json.dumps(row, ensure_ascii=True, sort_keys=False)
    ck(code == 4 and row.get("status") == "fail",
       "C the prose golden doc fails (prose dashes stay governed)",
       f"exit={code}")
    ck(out == PROSE_GOLDEN_JSON,
       "C the prose-only fail JSON is byte-identical to the pre-#168 gate "
       "row (captured from pristine develop at 62dd7b5; ruleset_version "
       "moved 1.16.2 -> 1.16.3 with the manifests, the only expected delta)",
       "first mismatch: " + next((f"{a!r} != {b!r} at {i}" for i, (a, b)
                                  in enumerate(zip(out, PROSE_GOLDEN_JSON))
                                  if a != b), "length "
                                  + f"{len(out)} vs {len(PROSE_GOLDEN_JSON)}"))
    # The instruction line names the em-dash hit with the same near context.
    ck("- em dash (U+2014)" in row.get("instruction", "")
       and "(near: 'ft carried the old frame" in row.get("instruction", ""),
       "C the instruction line keeps the pre-#168 near context",
       repr(row.get("instruction", "")[-160:]))

# D. determinism ------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    outs = []
    for _ in range(2):
        r = run_gate(PROSE_GOLDEN_DOC, tdp)
        outs.append((r.returncode, r.stdout, r.stderr))
    ck(len(set(outs)) == 1,
       "D the same input twice prints the same bytes (golden doc)",
       repr(outs))
    outs = []
    for _ in range(2):
        r = run_gate(MULTI_DASH, tdp)
        outs.append((r.returncode, r.stdout, r.stderr))
    ck(len(set(outs)) == 1,
       "D the same input twice prints the same bytes (multi-dash probe)",
       repr(outs))

# E. rider consistency ------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    allowed = tdp / "allowed.md"
    allowed.write_text(BULLET_LABEL, encoding="utf-8", newline="\n")
    prose = tdp / "prose.md"
    prose.write_text(BULLET_PROSE, encoding="utf-8", newline="\n")
    env = gate_env(tdp)
    # The child reads the UTF-8 probe files; its locale (cp1252 on Windows)
    # would mojibake the em dash into the curly-quote rule's trigger. The
    # old env["PYTHONUTF8"] = "1" was dead: the child runs with -I, which
    # implies -E and ignores every PYTHON* env var. -X utf8 rides the argv
    # and survives -I (utf8_mode=1 with ignore_environment=1).
    r1 = subprocess.run([sys.executable, "-I", "-X", "utf8", str(CHECK), "--json",
                         str(allowed)],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", env=env)
    ck(r1.returncode == 0 and "PASS" in r1.stdout
       and "em dash" not in r1.stdout,
       "E voice_check --json: the allowed bullet-label shape exits 0 as a "
       "clean pass (no em-dash finding)",
       f"exit={r1.returncode} out={r1.stdout[:120]!r}")
    r2 = subprocess.run([sys.executable, "-I", "-X", "utf8", str(CHECK), "--json",
                         str(prose)],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", env=env)
    try:
        rows = [json.loads(line) for line in r2.stdout.strip().splitlines()]
    except Exception:
        rows = []
    ck(r2.returncode == 1
       and any(row.get("hit", "").startswith("em dash") for row in rows),
       "E voice_check --json: the prose dash in the bullet exits 1 with the "
       "em-dash finding (the rider sees no exemption drift)",
       f"exit={r2.returncode} rows={rows}")

_tdir.cleanup()

print(f"\nem-dash allowance contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
