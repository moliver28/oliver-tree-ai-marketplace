#!/usr/bin/env python3
"""Contract tests for the opt-in surprisal tool (W4, issue #270, 1.25.2).

Run: python3 tests/humanizer/test_surprisal_tool.py
Exit 0 = every contract gate green (SKIP lines, never failures, cover the
paths that need the opt-in LM extra on this machine).

Pins:
1. Absent extra: learn/voice_surprisal.py prints ONE install hint and exits
   0 (graceful skip, no parse-table write, no cache write).
2. Lazy import shape: the minicons / transformers / torch imports sit inside
   load_scorer; module scope stays stdlib plus the local battery.
3. One key law: rows are stored through voice_battery.write_parse_rows and
   the token key is never re-implemented here.
4. Model-free math pins: mean / sample variance / UID deviation rate / trend
   / peak position / burstiness on fixed sequences, by hand.
5. Scorer wrapper + word alignment: base_two=True is requested, the
   no-context first token is dropped, both minicons return shapes normalize,
   and token surprisals sum into the battery word that contains them
   (largest character overlap; a token outside every word contributes
   nowhere; a stream that does not align 1:1 reads None).
6. Digest-keyed cache: the key carries the model name, the raw-text sha256
   and the snapshot sha256 (case/punctuation edits and snapshot changes
   never share an entry), a row carries the model, the text digest, the
   snapshot id beside its sha256 and measures only (never text), the table
   stays bounded, and a cache hit needs no LM (proved with minicons
   blocked).
7. Backend law: HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE are hard-set to "1"
   before the model load (local direct only, zero network at run time).
8. Present-extra path (the local model is probed first; SKIP with an honest
   note when minicons imports but no model loads): a real short draft stores
   its rows and the battery read-back sees them.
"""
import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
PLUGIN_DIR = REPO_ROOT / "humanizer"
TOOL = PLUGIN_DIR / "learn" / "voice_surprisal.py"
FIXED_TEXT = "The team reads the plan and ships the change."
FIXED_KEY = "1ec3873a554fdb0a45c963dce26d0656cfcb249a488caa41f968be294801ec61"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def load_tool():
    spec = importlib.util.spec_from_file_location("voice_surprisal_contract", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = load_tool()

# 1. absent-extra path (deterministic: block minicons via sys.modules) --------
with tempfile.TemporaryDirectory() as td:
    code = (
        "import sys; sys.modules['minicons'] = None; "
        "sys.argv = ['t', '-']; "
        "import importlib.util as iu; "
        "spec = iu.spec_from_file_location('t', %r); "
        "m = iu.module_from_spec(spec); spec.loader.exec_module(m); "
        "sys.exit(m.main())" % str(TOOL))
    r = subprocess.run([sys.executable, "-I", "-c", code], input=FIXED_TEXT,
                       capture_output=True, text=True,
                       env={"VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                            "PATH": "/usr/bin:/bin"})
    ck(r.returncode == 0 and "pip install minicons" in r.stderr
       and len([ln for ln in r.stderr.splitlines() if ln.strip()]) == 1,
       "absent extra -> one install hint, exit 0", r.stderr.strip()[:120])
    ck(not (pathlib.Path(td) / "learned" / "parse-derived.json").exists()
       and not (pathlib.Path(td) / "learned" / "surprisal-cache.json").exists(),
       "absent extra writes neither the parse table nor the cache")

# 2. lazy import shape --------------------------------------------------------
src = TOOL.read_text(encoding="utf-8")
import ast  # noqa: E402  (the check itself is stdlib-only either way)
tree = ast.parse(src)
module_imports = set()
for node in tree.body:
    if isinstance(node, ast.Import):
        module_imports.update(a.name.split(".")[0] for a in node.names)
    elif isinstance(node, ast.ImportFrom) and node.module:
        module_imports.add(node.module.split(".")[0])
ck(module_imports <= {"argparse", "hashlib", "json", "math", "os", "pathlib", "sys", "voice_battery"},
   "the module scope imports stdlib plus the local battery only", str(sorted(module_imports)))
ck(src.index("def load_scorer") < src.index("from minicons")
   and "\nimport torch" not in src.split("def load_scorer")[0]
   and "\nimport transformers" not in src.split("def load_scorer")[0],
   "the minicons / transformers / torch imports sit lazily inside load_scorer")

# 3. one key law --------------------------------------------------------------
ck("vb.write_parse_rows(" in src and "def token_key" not in src,
   "rows are stored through voice_battery.write_parse_rows; the token key is not re-implemented here")

# 4. model-free math pins (hand-worked) ----------------------------------------
got = tool.measure_surprisals([1.0, 2.0, 3.0, 4.0])
want = {"L10-21": 2.5, "L10-22": 5.0 / 3.0, "L10-23": 0.4, "L10-24": 1.0,
        "L10-25": 1.0, "L10-26": (5.0 / 3.0) ** 0.5 - 2.5}
want["L10-26"] = (want["L10-22"] ** 0.5 - 2.5) / (want["L10-22"] ** 0.5 + 2.5)
ck(all(abs(got[mid] - want[mid]) < 1.0e-9 for mid in tool.ROWS),
   "math: mean 2.5, variance 5/3, UID rate 0.4, trend 1, peak 1, burstiness pinned",
   str(got))
flat = tool.measure_surprisals([2.0, 2.0, 2.0, 2.0])
ck(flat == {"L10-21": 2.0, "L10-22": 0.0, "L10-23": 0.0, "L10-24": 0.0,
            "L10-25": 0.0, "L10-26": -1.0},
   "math: a flat curve reads zero variance / zero UID / zero trend and burstiness -1", str(flat))
ck(all(v is None for v in tool.measure_surprisals([1.0, 2.0]).values()),
   "math: below 3 scored words every row reads None, never a seeded 0.0")

# 5. scorer wrapper + word alignment ------------------------------------------
class FakeScorer:
    def __init__(self, out):
        self.out, self.calls = out, []

    def token_score(self, text, base_two=False):
        self.calls.append((text, base_two))
        return self.out


fake = FakeScorer([("<s>", 0.0), ("The", -2.0), (" plan", -3.5)])
ck(tool.token_surprisals(fake, "x") == [2.0, 3.5] and fake.calls == [("x", True)],
   "scorer: base_two=True is requested, the no-context first token is dropped, "
   "and log-probabilities negate into surprisals",
   str(fake.calls))
fake_nested = FakeScorer([[("<s>", 0.0), ("a", -1.0), ("b", -2.0)]])
ck(tool.token_surprisals(fake_nested, "x") == [1.0, 2.0],
   "scorer: the list-of-lists return shape normalizes")

# the alignment is pure and hand-pinned: " team" (3-8) and " reads" (8-14)
# land in their words; the "." (14-15) overlaps no word and contributes
# nowhere; the first word lost its only token to the no-context drop.
ALIGN_TEXT = "The team reads."
ALIGN_WORDS = [(0, 3), (4, 8), (9, 14)]
ck(tool.word_spans(ALIGN_TEXT) == ALIGN_WORDS,
   "align: the battery words and their spans are the declared unit",
   str(tool.word_spans(ALIGN_TEXT)))
ck(tool.align_words([1.5, 2.5, 0.25], [(3, 8), (8, 14), (14, 15)], ALIGN_WORDS)
   == [1.5, 2.5],
   "align: token surprisals sum within their word, punctuation contributes nowhere")
ck(tool.align_words([1.0], [(0, 6)], [(0, 3), (3, 6)]) == [1.0],
   "align: a tie in character overlap goes to the earlier word")


class FakeTokenizer:
    def __init__(self, spans):
        self.spans, self.calls = spans, []

    def __call__(self, text, add_special_tokens=True,
                 return_offsets_mapping=False):
        self.calls.append((text, add_special_tokens, return_offsets_mapping))
        return {"offset_mapping": self.spans}


class AlignScorer(FakeScorer):
    def __init__(self, out, spans):
        super().__init__(out)
        self.tokenizer = FakeTokenizer(spans)


aligned = AlignScorer([("The", -0.5), (" team", -1.5), (" reads", -2.5), (".", -0.25)],
                      [(0, 3), (3, 8), (8, 14), (14, 15)])
ck(tool.word_surprisals(aligned, ALIGN_TEXT) == [1.5, 2.5]
   and aligned.tokenizer.calls == [(ALIGN_TEXT, False, True)],
   "align: word_surprisals sums the token stream per word with special tokens off",
   str(aligned.tokenizer.calls))
ck(tool.word_surprisals(fake, ALIGN_TEXT) is None,
   "align: no tokenizer -> no alignment -> None (fail-open, never a guess)")
short = AlignScorer([("a", -1.0), ("b", -2.0)], [(0, 1)])
ck(tool.word_surprisals(short, "ab") is None,
   "align: a token stream that does not align 1:1 with the offsets reads None")

# 5b. context chunking (model-free): the pure boundary rule and, with a fake
# scorer whose config exposes a small window, the full chunked splice.
WORDS8 = [(i * 5, i * 5 + 4) for i in range(8)]
SPANS8 = [(0, 4)] + [(i * 5 - 1, i * 5 + 4) for i in range(1, 8)]
ck(tool.chunk_starts(SPANS8, WORDS8, 4) == [3, 6],
   "chunk: budget 4 cuts an 8-token stream at word boundaries whenever the "
   "remaining run exceeds the budget",
   str(tool.chunk_starts(SPANS8, WORDS8, 4)))
ck(tool.sliced_chunks(SPANS8, [3, 6]) == [(0, 3), (3, 6), (6, 8)],
   "chunk: sliced_chunks partitions contiguously from 0 to len(spans)")
WORDS20 = [(i * 5, i * 5 + 4) for i in range(20)]
FULL = " ".join(["abcd"] * 20)
CH1 = " ".join(["abcd"] * 15)
CH2 = FULL[15 * 5 - 1:]
class ChunkTokenizer:
    def __init__(self, spans): self.spans, self.calls = spans, []
    def __call__(self, text, add_special_tokens=True,
                 return_offsets_mapping=False):
        self.calls.append(text)
        return {"offset_mapping": self.spans.get(text, [])}
def spans_for(n_words):
    return [(0, 4)] + [(i * 5 - 1, i * 5 + 4) for i in range(1, n_words)]
class ChunkScorer:
    """fake: n_positions=21 (budget 16: a chunk carries at most 16 tokens),
    token_score returns the chunk's real-token pairs INCLUDING the
    no-context leading one, logp of global token i being -(i + 1)."""
    def __init__(self):
        from types import SimpleNamespace as NS
        self.model = NS(config=NS(n_positions=21))
        self.tokenizer = ChunkTokenizer({
            FULL: spans_for(20), CH1: spans_for(15),
            CH2: [(i * 5, i * 5 + 5) for i in range(5)],
        })
    def token_score(self, text, base_two=False):
        idx = self.tokenizer.spans.get(text)
        off = {CH1: 0, CH2: 15}.get(text)
        if idx is None or off is None:
            return None
        return [("tok", -(off + k + 1)) for k in range(len(idx))]
chunk_sc = ChunkScorer()
vals = tool.word_surprisals(chunk_sc, FULL)
ck(vals == [float(v) for v in range(2, 16)] + [17.0, 18.0, 19.0, 20.0],
   "chunk: two context chunks splice into one positive word stream; the "
   "no-context first token of every chunk drops (words 0 and 15 unseen)",
   str(vals))
ck(len(chunk_sc.tokenizer.calls) == 3 and chunk_sc.tokenizer.calls[0] == FULL,
   "chunk: the tokenizer runs once for the full text and once per chunk",
   str(chunk_sc.tokenizer.calls))

# 6. digest-keyed cache -------------------------------------------------------
SNAP = "0" * 64
with tempfile.TemporaryDirectory() as td:
    saved = __import__("os").environ.get("VOICE_LEARNED_DIR")
    __import__("os").environ["VOICE_LEARNED_DIR"] = td
    try:
        toks = tool.vb.scan(FIXED_TEXT, phrases=False)["tokens"]
        tsha = tool.text_digest(FIXED_TEXT)
        ck(tool.cache_key(tsha, "gpt2", SNAP) == FIXED_KEY,
           "cache: the key pins for the fixed text, model, and snapshot",
           tool.cache_key(tsha, "gpt2", SNAP))
        ck(tool.cache_key(tsha, "gpt2-xl", SNAP) != FIXED_KEY
           and tool.cache_key(tool.text_digest(FIXED_TEXT + " again"), "gpt2", SNAP) != FIXED_KEY
           and tool.cache_key(tool.text_digest(FIXED_TEXT.lower()), "gpt2", SNAP) != FIXED_KEY
           and tool.cache_key(tsha, "gpt2", "1" * 64) != FIXED_KEY,
           "cache: the key is model, raw-text (case/punctuation), and snapshot specific")
        row = {"model": "gpt2", "text_sha256": tsha, "snapshot_id": "gpt2",
               "snapshot_sha256": SNAP,
               "rows": tool.measure_surprisals([1.0, 2.0, 3.0, 4.0])}
        tool.save_cache({FIXED_KEY: row})
        raw = (pathlib.Path(td) / tool.CACHE_FILE).read_text(encoding="utf-8")
        ck(tool.load_cache() == {FIXED_KEY: row} and "team" not in raw and "plan" not in raw,
           "cache: a row round-trips and stores keys + measures only, never text")
        ck(tool.find_cached({FIXED_KEY: row}, "gpt2", tsha) == row
           and tool.find_cached({FIXED_KEY: row}, "gpt2-xl", tsha) is None
           and tool.find_cached({FIXED_KEY: row}, "gpt2",
                                tool.text_digest(FIXED_TEXT + "!")) is None,
           "cache: the no-LM lookup matches on model + raw-text digest only")
        two = {FIXED_KEY: row, "other": dict(row, snapshot_sha256="1" * 64)}
        ck(tool.find_cached(two, "gpt2", tsha) is None,
           "cache: two snapshots for one text read ambiguous -> miss, never a guess")
        many = {"k%03d" % i: row for i in range(tool.CACHE_CAP + 5)}
        tool.save_cache(many)
        loaded = tool.load_cache()
        ck(len(loaded) == tool.CACHE_CAP and "k000" not in loaded and "k004" not in loaded
           and "k005" in loaded,
           "cache: the table stays bounded to the cap, oldest rows dropped",
           str(len(loaded)))
        # a cache hit needs no LM: minicons blocked, the rows still print and store
        tool.save_cache({FIXED_KEY: row})
        code = (
            "import sys; sys.modules['minicons'] = None; "
            "sys.argv = ['t', '-']; "
            "import importlib.util as iu; "
            "spec = iu.spec_from_file_location('t', %r); "
            "m = iu.module_from_spec(spec); spec.loader.exec_module(m); "
            "sys.exit(m.main())" % str(TOOL))
        r = subprocess.run([sys.executable, "-I", "-c", code], input=FIXED_TEXT,
                           capture_output=True, text=True,
                           env={"VOICE_LEARNED_DIR": td, "PATH": "/usr/bin:/bin"})
        stored = json.loads((pathlib.Path(td) / "parse-derived.json").read_text(encoding="utf-8"))
        printed = json.loads(r.stdout) if r.stdout.strip() else {}
        ck(r.returncode == 0 and "pip install" not in r.stderr
           and printed.get("rows", {}).get("L10-21") == 2.5
           and printed.get("snapshot_id") == "gpt2"
           and stored.get("rows", {}).get(tool.vb.token_key(toks), {}).get("L10-24") == 1.0,
           "cache: a hit prints and stores the rows with minicons blocked (no LM load)",
           (r.stdout + r.stderr).strip()[:160])
        r2 = subprocess.run([sys.executable, "-I", "-c", code], input=FIXED_TEXT,
                            capture_output=True, text=True,
                            env={"VOICE_LEARNED_DIR": td, "PATH": "/usr/bin:/bin"})
        ck(r2.returncode == 0 and r2.stdout == r.stdout,
           "cache: a second hit prints the byte-identical row, exit 0")
        r_nw = subprocess.run([sys.executable, "-I", "-c", code.replace(
            "['t', '-']", "['t', '-', '--no-write']")], input=FIXED_TEXT,
            capture_output=True, text=True,
            env={"VOICE_LEARNED_DIR": td, "PATH": "/usr/bin:/bin"})
        ck(r_nw.returncode == 0 and not r_nw.stderr and r_nw.stdout == r.stdout,
           "--no-write prints the same row, stays silent and exit 0")
    finally:
        if saved is None:
            __import__("os").environ.pop("VOICE_LEARNED_DIR", None)
        else:
            __import__("os").environ["VOICE_LEARNED_DIR"] = saved

# 7. backend law --------------------------------------------------------------
scorer_src = src.split("def load_scorer")[1].split("def snapshot_id")[0]
ck('os.environ["HF_HUB_OFFLINE"] = "1"' in scorer_src
   and 'os.environ["TRANSFORMERS_OFFLINE"] = "1"' in scorer_src
   and ".setdefault(" not in scorer_src
   and scorer_src.index('os.environ["HF_HUB_OFFLINE"] = "1"') < scorer_src.index("from minicons")
   and scorer_src.index('os.environ["TRANSFORMERS_OFFLINE"] = "1"') < scorer_src.index("from minicons"),
   "backend law: HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE are hard-set to 1 "
   "before the minicons import (local only, no network)")

# 8. present-extra path (the local model is probed BEFORE the run) ------------
try:
    HAS_MINICONS = importlib.util.find_spec("minicons") is not None
except (ValueError, ModuleNotFoundError):
    HAS_MINICONS = False
probe = tool.load_scorer() if HAS_MINICONS else None
if not HAS_MINICONS:
    print("SKIP present-extra path: minicons is not installed on this machine "
          "(the opt-in LM extra is the point; the absent-extra and model-free pins above still ran)")
elif probe is None:
    print("SKIP present-extra path: minicons imports but no local model loads on this "
          "machine (point VOICE_SURPRISAL_MODEL at a local GPT-2-class model; the "
          "absent-extra and model-free pins above still ran)")
else:
    DRAFT_TEXT = ("The team reads the plan. It ships the change because the review "
                  "closed. The reader checks the result.")
    with tempfile.TemporaryDirectory() as td:
        draft = pathlib.Path(td) / "draft.md"
        draft.write_text(DRAFT_TEXT, encoding="utf-8")
        learned = pathlib.Path(td) / "learned"
        r = subprocess.run([sys.executable, "-I", str(TOOL), str(draft)],
                           capture_output=True, text=True,
                           env={"VOICE_LEARNED_DIR": str(learned),
                                "PATH": "/usr/bin:/bin"})
        ck(r.returncode == 0 and '"L10-21"' in r.stdout,
           "present extra: a real draft prints its rows", (r.stdout + r.stderr).strip()[:160])
        saved = __import__("os").environ.get("VOICE_LEARNED_DIR")
        __import__("os").environ["VOICE_LEARNED_DIR"] = str(learned)
        try:
            toks = tool.vb.scan(DRAFT_TEXT, phrases=False)["tokens"]
            back = tool.vb.parse_rows(toks)
        finally:
            if saved is None:
                __import__("os").environ.pop("VOICE_LEARNED_DIR", None)
            else:
                __import__("os").environ["VOICE_LEARNED_DIR"] = saved
        ck(all(back.get(mid) is not None for mid in tool.ROWS),
           "present extra: the parse-table rows are stored and the battery "
           "read-back surface sees them", str(sorted(back)))

print(f"\nsurprisal tool contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
