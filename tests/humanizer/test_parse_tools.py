#!/usr/bin/env python3
"""Contract tests for the opt-in parse tools (W3, issues #271 #272, 1.24.0).

Run: python3 tests/humanizer/test_parse_tools.py
Exit 0 = every contract gate green (SKIP lines, never failures, cover the
paths that need the opt-in parse extra on this machine).

Pins:
1. Absent extra: learn/voice_deepsyntax.py and learn/voice_cohesion.py each
   print ONE install hint and exit 0 (graceful skip, no table write).
2. Lazy import shape: the spaCy import sits inside load_nlp; module scope
   stays stdlib plus the local battery.
3. The parse table contract: the tools write through
   voice_battery.write_parse_rows, so the token key can never drift between
   writer and reader.
4. Present-extra paths (SKIP when spaCy or its model is not installed): a
   parsed draft stores its rows and the battery reads them back.
5. Model-free parse-tree pins (SKIP without spaCy, never a model file): a
   hand-built Doc pins MDD / tree depth / clause-embedding depth exactly.
6. Entity-grid X-role pin: an X-role noun chunk registers and its
   continue transition counts.
7. Ambiguous-pronoun window pin: sentence-local offsets, a noun after the
   pronoun never resolves it, a noun before it does.
"""
import importlib.util
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
PLUGIN_DIR = REPO_ROOT / "humanizer"
TOOLS = ("voice_deepsyntax.py", "voice_cohesion.py")

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


HAS_MODEL = False
try:
    import spacy  # noqa: F401
    spacy.load("en_core_web_sm")
    HAS_MODEL = True
except Exception:
    HAS_MODEL = False
try:
    HAS_SPACY = importlib.util.find_spec("spacy") is not None
except (ValueError, ModuleNotFoundError):
    HAS_SPACY = False

# 1. absent-extra path (deterministic: block spaCy via sys.modules) ------------
for tool in TOOLS:
    with tempfile.TemporaryDirectory() as td:
        code = (
            "import sys, pathlib; sys.modules['spacy'] = None; "
            "sys.argv = ['t', '-']; "
            "import importlib.util as iu; "
            "spec = iu.spec_from_file_location('t', %r); "
            "m = iu.module_from_spec(spec); spec.loader.exec_module(m); "
            "sys.exit(m.main())" % str(PLUGIN_DIR / "learn" / tool))
        r = subprocess.run([sys.executable, "-I", "-c", code], input="The plan ships.",
                           capture_output=True, text=True,
                           env={"VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                                "PATH": "/usr/bin:/bin"})
        ck(r.returncode == 0 and "pip install spacy" in r.stderr
           and len([ln for ln in r.stderr.splitlines() if ln.strip()]) == 1,
           f"{tool}: absent extra -> one install hint, exit 0", r.stderr.strip()[:120])
        ck(not (pathlib.Path(td) / "learned" / "parse-derived.json").exists(),
           f"{tool}: absent extra writes no parse table")

# 2. lazy import shape ---------------------------------------------------------
for tool in TOOLS:
    src = (PLUGIN_DIR / "learn" / tool).read_text(encoding="utf-8")
    ck(src.index("def load_nlp") < src.index("import spacy")
       and "\nimport spacy" not in src.split("def load_nlp")[0],
       f"{tool}: the spaCy import sits lazily inside load_nlp (module scope stays clean)")

# 3. one writer for the token key ----------------------------------------------
for tool in TOOLS:
    src = (PLUGIN_DIR / "learn" / tool).read_text(encoding="utf-8")
    ck("vb.write_parse_rows(" in src and "token_key" not in src,
       f"{tool}: rows are stored through voice_battery.write_parse_rows (one key law)")

# 4. present-extra paths -------------------------------------------------------
if HAS_MODEL:
    for tool in TOOLS:
        with tempfile.TemporaryDirectory() as td:
            draft = pathlib.Path(td) / "draft.md"
            draft.write_text("The team reads the plan. It ships the change because the "
                             "review closed. The reader checks the result.", encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(PLUGIN_DIR / "learn" / tool),
                                str(draft)],
                               capture_output=True, text=True,
                               env={"VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                                    "PATH": "/usr/bin:/bin"})
            tbl = pathlib.Path(td) / "learned" / "parse-derived.json"
            ck(r.returncode == 0 and tbl.is_file() and '"L4-17"' in r.stdout + r.stderr
               if tool == "voice_deepsyntax.py" else
               r.returncode == 0 and tbl.is_file() and '"L5-11"' in r.stdout,
               f"{tool}: a parsed draft stores its rows in the parse table",
               (r.stdout + r.stderr).strip()[:160])
else:
    print("SKIP parse present-extra paths: spaCy or the en_core_web_sm model is not "
          "installed on this machine (the opt-in extra is the point; the absent-extra "
          "pins above still ran)")

# 5. model-free parse-tree contract (F1): a hand-built Doc, no model files -------
# The tree is the brief's example: "The dog barked . It ran ." with heads
# [1,2,2,2,5,5,5] (spaCy Doc head indices are the token indices themselves).
# Roots: barked (2) and ran (5). Head-index distances: The 1, dog 1, . 1,
# It 1, . 1 -> five dependency pairs, sum 5, MDD 5/5 = 1.0 (the two roots are
# excluded from both the sum and the denominator, Liu 2008 Eq. 1: n is the
# number of dependency pairs). Depths: The walks The -> dog -> barked = 2.
# dog carries dep acl on purpose, so the clause-embedding count is 1 (The's
# chain holds one clause-level ancestor), not a trivial 0.
if HAS_SPACY:
    from spacy.tokens import Doc
    nlp_blank = spacy.blank("en")

    def load_tool(name):
        spec = importlib.util.spec_from_file_location(
            name[:-3].replace("-", "_"), PLUGIN_DIR / "learn" / name)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    ds = load_tool("voice_deepsyntax.py")
    doc_tree = Doc(nlp_blank.vocab,
                   words=["The", "dog", "barked", ".", "It", "ran", "."],
                   heads=[1, 2, 2, 2, 5, 5, 5],
                   deps=["det", "acl", "ROOT", "punct", "nsubj", "ROOT", "punct"])
    rows = ds.measure_doc(doc_tree)
    ck(rows["L4-17"] == 1.0,
       "deepsyntax: MDD pins at 1.0 (5 dependency pairs, sum 5, both roots excluded)",
       str(rows["L4-17"]))
    ck(rows["L4-18"] == 2.0,
       "deepsyntax: tree depth pins at 2 (The -> dog -> barked)", str(rows["L4-18"]))
    ck(rows["L4-19"] == 1.0,
       "deepsyntax: clause-embedding depth pins at 1 (dog's acl on The's chain)",
       str(rows["L4-19"]))

    # 6. entity-grid X-role pin (F2): an X-role noun chunk registers ------------
    coh = load_tool("voice_cohesion.py")
    doc_x = Doc(nlp_blank.vocab,
                words=["In", "Paris", ".", "In", "Paris", "."],
                heads=[1, 1, 1, 4, 4, 4],
                deps=["case", "appos", "punct", "case", "appos", "punct"])
    for t in doc_x:
        t.pos_ = ("ADP" if t.text == "In"
                  else "PROPN" if t.text == "Paris" else "PUNCT")
        t.lemma_ = t.text.lower()
    grid = coh.entity_grid(doc_x)
    ck(grid == [{"paris": "X"}, {"paris": "X"}],
       "cohesion: an X-role noun chunk inserts into the entity grid (rank default 0)",
       str(grid))
    ck(coh.grid_rows(grid) == (1.0, 1.0, 1.0),
       "cohesion: the X-to-X continue transition is registered (coherence 1.0)",
       str(coh.grid_rows(grid)))

    # 7. ambiguous-pronoun window pin (F3): sentence-local offsets --------------
    # Sentence 1 ("Go now .") carries no noun and no pronoun. In "It reviews
    # Paris ." the only noun stands AFTER the pronoun: with doc-level offsets
    # the slice sent[:t.i] reaches past the sentence start and finds it, so the
    # pronoun reads as resolved; with sentence-local offsets the slice is
    # empty and the pronoun is ambiguous (1 of 5 words -> 200.0 per 1,000).
    # In "Paris reviews it ." the noun stands BEFORE the pronoun: resolved
    # either way (0.0).
    def pronoun_doc(noun_after):
        words = (["Go", "now", ".", "It", "reviews", "Paris", "."] if noun_after
                 else ["Go", "now", ".", "Paris", "reviews", "it", "."])
        d = Doc(nlp_blank.vocab, words=words, heads=[0, 0, 0, 4, 4, 4, 4],
                deps=["ROOT", "advmod", "punct", "nsubj", "ROOT", "dobj", "punct"])
        pos = {"Go": "VERB", "now": "ADV", ".": "PUNCT", "It": "PRON",
               "reviews": "VERB", "Paris": "PROPN", "it": "PRON"}
        tag = {"It": "PRP", "it": "PRP", "Paris": "NNP"}
        for t in d:
            t.pos_ = pos[t.text]
            t.tag_ = tag.get(t.text, "")
            t.lemma_ = t.text.lower()
        return d

    after = coh.ambiguous_pronoun_rate(pronoun_doc(True))
    before = coh.ambiguous_pronoun_rate(pronoun_doc(False))
    ck(after == 200.0 and before == 0.0 and after != before,
       "cohesion: a noun after the pronoun does not resolve it, a noun before does "
       "(sentence-local offsets)", "after %r / before %r" % (after, before))
else:
    print("SKIP model-free parse-tree pins: spaCy is not installed on this machine "
          "(Doc(words, heads, deps) needs the library, never a model file)")

print(f"\nparse tools extra: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
