#!/usr/bin/env python3
"""Contract tests for the opt-in surprisal tool (W4, issue #270, 1.25.0).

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
5. Scorer wrapper: base_two=True is requested, the no-context first token is
   dropped, and both minicons return shapes normalize.
6. Digest-keyed cache: the key is stable and text/model specific, the rows
   carry the model, the snapshot sha256 and measures only (never text), the
   table stays bounded, and a cache hit needs no LM (proved with minicons
   blocked).
7. Backend law: HF_HUB_OFFLINE is set before the model load (local direct
   only, zero network at run time).
8. Present-extra path (SKIP when minicons or a local model is absent): a
   real short draft stores its rows and the battery reads them back.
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
FIXED_KEY = "553ddb8070de53bc3fa00c131ffd95af10f26af21d936227750bef9953ff85d8"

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
ck("vb.write_parse_rows(" in src and "def token_key" not in src
   and "vb.token_key(" in src,
   "rows are stored through voice_battery.write_parse_rows; the token key is the shared one")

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
   "math: below 3 scored tokens every row reads None, never a seeded 0.0")

# 5. scorer wrapper -----------------------------------------------------------
class FakeScorer:
    def __init__(self, out):
        self.out, self.calls = out, []

    def token_score(self, text, base_two=False):
        self.calls.append((text, base_two))
        return self.out


fake = FakeScorer([("<s>", 0.0), ("The", 2.0), (" plan", 3.5)])
ck(tool.token_surprisals(fake, "x") == [2.0, 3.5] and fake.calls == [("x", True)],
   "scorer: base_two=True is requested and the no-context first token is dropped",
   str(fake.calls))
fake_nested = FakeScorer([[("<s>", 0.0), ("a", 1.0), ("b", 2.0)]])
ck(tool.token_surprisals(fake_nested, "x") == [1.0, 2.0],
   "scorer: the list-of-lists return shape normalizes")

# 6. digest-keyed cache -------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    saved = __import__("os").environ.get("VOICE_LEARNED_DIR")
    __import__("os").environ["VOICE_LEARNED_DIR"] = td
    try:
        toks = tool.vb.scan(FIXED_TEXT, phrases=False)["tokens"]
        ck(tool.cache_key(toks, "gpt2") == FIXED_KEY,
           "cache: the key pins for the fixed text and model", tool.cache_key(toks, "gpt2"))
        ck(tool.cache_key(toks, "gpt2-xl") != FIXED_KEY
           and tool.cache_key(tool.vb.scan(FIXED_TEXT + " again", phrases=False)["tokens"], "gpt2") != FIXED_KEY,
           "cache: the key is model specific and text specific")
        row = {"model": "gpt2", "snapshot_sha256": "0" * 64,
               "rows": tool.measure_surprisals([1.0, 2.0, 3.0, 4.0])}
        tool.save_cache({FIXED_KEY: row})
        raw = (pathlib.Path(td) / tool.CACHE_FILE).read_text(encoding="utf-8")
        ck(tool.load_cache() == {FIXED_KEY: row} and "team" not in raw and "plan" not in raw,
           "cache: a row round-trips and stores keys + measures only, never text")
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
ck("HF_HUB_OFFLINE" in src.split("def load_scorer")[1].split("def snapshot_id")[0],
   "backend law: HF_HUB_OFFLINE is set before the model load (local only, no network)")

# 8. present-extra path -------------------------------------------------------
try:
    HAS_MINICONS = importlib.util.find_spec("minicons") is not None
except (ValueError, ModuleNotFoundError):
    HAS_MINICONS = False
if HAS_MINICONS:
    with tempfile.TemporaryDirectory() as td:
        draft = pathlib.Path(td) / "draft.md"
        draft.write_text("The team reads the plan. It ships the change because the review "
                         "closed. The reader checks the result.", encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(TOOL), str(draft)],
                           capture_output=True, text=True,
                           env={"VOICE_LEARNED_DIR": str(pathlib.Path(td) / "learned"),
                                "PATH": "/usr/bin:/bin"})
        ck(r.returncode == 0 and '"L10-21"' in r.stdout,
           "present extra: a real draft prints its rows", (r.stdout + r.stderr).strip()[:160])
else:
    print("SKIP present-extra path: minicons is not installed on this machine "
          "(the opt-in LM extra is the point; the absent-extra and model-free pins above still ran)")

print(f"\nsurprisal tool contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
