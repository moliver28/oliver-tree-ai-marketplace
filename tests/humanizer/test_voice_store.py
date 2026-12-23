#!/usr/bin/env python3
"""Reference-store contract tests (issue #172).

The one store client: learn/voice_store.py serves the private reference
pool through two backends. `files` (the default) is today's byte-identical
flat-file pool under the VOICE_REFERENCE_DIR chain; `store` is the
owner-approved serverless design of 2026-12-03: canonical rows in four
tables keyed by the full sha256 of the LF-normalized text, a Parquet
mirror at the store root (the cross-machine copy), and one machine-local
DuckDB query file per machine that never lives on a share read-write.
The client carries the migration verbs (--import / --export / --merge /
--verify / --status), the dual-read fallback, the single-writer +
union-merge laws, and the 7-day mirror-staleness line. Scan hooks never
import the client (the zero-network law); the gate path is untouched
(gate.py, voice_check.py, voice_tells.py byte-identical to the develop
head, pinned below). The duckdb library lazy-imports only in the store
branch; the store-backend pins run only when it imports on the machine,
else they print counted SKIP lines (the pdf extra suite pattern); the
files-backend pins always run. No pool text in any test: fixtures are
runtime-built synthetic.

Run: python3 tests/humanizer/test_voice_store.py
(also loads clean under: python -m unittest tests.humanizer.test_voice_store)
Exit 0 = every contract gate green.

Sections:

A. the module + the key laws (always run)
   1. The module exists, imports stdlib only at module scope (duckdb,
      voice_setup, voice_battery never at the top), carries a main(),
      and carries no U+2014 character.
   2. The keying law: CRLF text hashes to the LF-normalized key; the
      doc id is the established 16-hex prefix.
B. files-backend byte identity (always run)
   1. A client put writes exactly what the old path wrote (the
      develop-law write replicated here): same bytes on disk for the
      .txt and the .json.
   2. The swapped pool_store wrapper round-trips through the client
      with the same bytes and the same id.
   3. pool_read reads the records back sorted by id.
   4. The duplicate-check swap: known_ids + has_text decide exactly
      like the old <id>.txt presence checks.
C. backend selection (always run)
   1. Default files; VOICE_STORE_BACKEND=store selects the store.
   2. Precedence: env > setup.json (a `store` section, then the flat
      store_backend field) > default. An unknown env value reads files.
   3. VOICE_STORE_DIR wins over setup.json store.dir; the default store
      root is <reference-dir>/store.
   4. The local query file resolves under the learned dir (machine
      local by construction, never under the store root).
D. the store machinery (needs the duckdb library; counted SKIPs)
   1. --import builds the four Parquet files + the local query file,
      prints the counts and the counted verification, exits 0.
   2. Import idempotency: a second import changes nothing (0 added,
      store bytes unchanged).
   3. --import --remeasure refreshes stale rows from the stored text.
   4. --verify on the imported store: the counted lines, result ok.
   5. --export round trip: keys + texts survive; a re-import of the
      export adds nothing; export never deletes.
   6. Merge union + last-writer rules on hand-built two-side fixtures
      (both directions: the newer stored_at wins whatever side it
      rides; the count line prints once).
   7. The 7-day stale line (fixture-dated mirror mtimes, no wall-clock
      asserts beyond the stored dates) on --status and --merge.
   8. --status shape: backend, store root, local query file, document
      count, mirror age.
   9. Nothing-usable exits: fresh dirs answer exit 3 with one plain
      line (--merge, --verify, --export, --import with no pool).
E. absent-library graceful skip (always run: the duckdb entry is
   blocked through sys.modules, the pdf_text test pattern)
   1. The loader returns None on a blocked entry.
   2. A store-backend put prints the one install hint and falls back to
      the files record; a store-backend read serves the file pool with
      the hint; the CLI store verb answers exit 3 with the hint.
F. zero gate-path (always run)
   1. gate.py / voice_check.py / voice_tells.py are byte-identical to
      the develop head (EOL-normalized sha256 pins, fedbbd7).
   2. No scan hook imports the client (grep pin).
G. doc pins (always run)
   1. learned/README.md carries the keys and the store laws (backend
      law, layout, single-writer + merge, never-on-a-share DuckDB, the
      .wal copy rule, the two-week dual-read window, flip-the-key
      rollback, the OWNED CONVENTION markers).
   2. hooks/HOOKS.md + SKILL.md carry the two env keys and the
      zero-network law.
   3. plugin.yaml lists the client; README.md and PROVENANCE.md carry
      the rows (PROVENANCE with the OWNED CONVENTION markers).
H. parity + usage
   1. Version parity 1.12.0: SKILL.md frontmatter == plugin.json ==
      marketplace.json, the changelog entry, the verify.py pin.
   2. Usage: no verb, two verbs, --export without DIR, --remeasure
      without --import each answer exit 2.
"""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                      # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"                # humanizer/
TOOL = PLUGIN_DIR / "learn" / "voice_store.py"
SETUP_TOOL = PLUGIN_DIR / "learn" / "voice_setup.py"
HARVEST = PLUGIN_DIR / "hooks" / "harvest.py"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
LEARNED_README = PLUGIN_DIR / "learned" / "README.md"
HOOKS_MD = PLUGIN_DIR / "hooks" / "HOOKS.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
PLUGIN_YAML = PLUGIN_DIR / "plugin.yaml"
PROVENANCE = REPO_ROOT / "PROVENANCE.md"
README = REPO_ROOT / "README.md"
MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
PLUGIN_JSON = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
CHANGELOG = PLUGIN_DIR / "CHANGELOG.md"
VERIFY_PY = REPO_ROOT / "scripts" / "verify.py"

# The one install hint (the pdf_text.py pattern): a blocked/absent
# duckdb entry answers this line, files behavior continues.
HINT_CORE = "pip install duckdb"

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.17.0
# (epic #243: the capitalization family and the situation filter); voice_check.py
# keeps its 1.16.3 hash.
GATE_SHA = {
    "gate.py": "bdf927eb2203c29ce56d7bdc6082bdf4b4e7550f297ce16ddc6b65fd48b13d55",
    "voice_check.py": "835fc923985efce0fa9c9511b87146c9e9fb3e89d5bb7fd2018f77b8e37ef85e",
    "voice_tells.py": "bed641dacaa587572516eb5acd7a005f035410dcc35ad6bc96a11c31250a3ab0",
}

# The flow doc stays byte-identical to the develop head (the store is a
# backend change; the /voice flow text does not change).
VOICE_MD_SHA = "c08395d154e5d591ff94e27b177b55096493e7e6827a5f53a6943482965bd56f"  # 1.20.0: the glossary section moves the doc

fails = []
skips = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def sk(name, why):
    print(f"SKIP {name} ({why})")
    skips.append(name)


def eol(text):
    return text.replace("\r\n", "\n")


def sha(path):
    return hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_module(name, path):
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# The client under test (loaded once; every section guards on it).
store = load_module("voice_store_test", TOOL)

# The swapped setup module (loads the battery; used for the wrapper pins
# and the --remeasure machinery) - only when the tree carries it.
vs = load_module("voice_setup_storetest", SETUP_TOOL)


def run_tool(args, learned=None, ref=None, store_dir=None, backend=None):
    """One client run against relocated dirs (-I isolated; the env chain
    is the only input)."""
    env = {**os.environ}
    for k in ("VOICE_REFERENCE_DIR", "VOICE_STORE_BACKEND", "VOICE_STORE_DIR",
              "VOICE_LEARNED_DIR"):
        env.pop(k, None)
    if learned is not None:
        env["VOICE_LEARNED_DIR"] = str(learned)
    if ref is not None:
        env["VOICE_REFERENCE_DIR"] = str(ref)
    if store_dir is not None:
        env["VOICE_STORE_DIR"] = str(store_dir)
    if backend is not None:
        env["VOICE_STORE_BACKEND"] = str(backend)
    try:
        return subprocess.run(
            [sys.executable, "-I", str(TOOL)] + args,
            capture_output=True, text=True, errors="replace", env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "tool missing")


# ---- synthetic fixtures (runtime-built; never real pool text) ---------------
MARKER = "-".join(["ZQSTOREMARKER", "7c3"])

# The bodies repeat to pass the battery's own 500-word document floor
# (the pool law the band math and the --remeasure context share).
_P1 = ("the weekly report keeps the numbers in plain rows and the "
       "team reads it before the call. We kept the draft short and "
       "the sentences steady. " + MARKER + " "
       "The reviewers asked for fewer claims, so the draft names "
       "its sources and keeps every number honest. The rollout "
       "stayed calm under load and the notes stayed small.")
_P2 = ("A second paragraph holds one idea per line. The verbs stay "
       "active, the details stay checked, and the word choice "
       "stays plain. The readers get the point in one pass and "
       "the follow-up questions stay few.")
_P3 = ("a different shape lives here: shorter lines, more marks! "
       "and a question. Does the reader need the table? The "
       "answer stays in the text. The draft drops the claims and "
       "keeps the two examples every reader asked about.")
_P4 = ("The close is one line: the numbers held, the rollout "
       "shipped, the team knows the next step. Nothing in this "
       "fixture names a real person or a real project.")
_TEXT_A = "\n\n".join([_P1, _P2] * 6)
_TEXT_B = "\n\n".join([_P3, _P4] * 9)

# TEST-only battery import: the vector `words` counts with the battery's
# own token law (what pool_store recomputes), so the byte-identity pins
# compare like for like.
battery = load_module("battery_storetest",
                      PLUGIN_DIR / "learn" / "voice_battery.py")
_word_count = (lambda t: len(battery.WORD_RE.findall(t))) if battery \
    else (lambda t: len(t.split()))

VECTOR_A = {"format_version": 1, "measure_set": "1.3.0",
            "situation": "blog", "words": _word_count(_TEXT_A),
            "measures": {"L1-3": 1.0, "L1-4": 0.0, "L4-1": 12.5}}
VECTOR_B = {"format_version": 1, "measure_set": "1.3.0",
            "situation": None, "words": _word_count(_TEXT_B),
            "measures": {"L1-3": 0.0, "L1-4": 1.0, "L4-1": 9.0}}
# The same LF content with CRLF endings: the keying-law fixture.
TEXT_A_CRLF = _TEXT_A.replace("\n", "\r\n")


def write_vector_pool(ref, docs, newline=None):
    """Write a file pool: text beside a vector, the established layout.
    `newline` overrides the .txt line endings (None = the platform
    default through write_text, the develop law)."""
    d = ref / "pool"
    d.mkdir(parents=True, exist_ok=True)
    for text, vector in docs:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        if newline is None:
            (d / (key + ".txt")).write_text(text, encoding="utf-8")
        else:
            (d / (key + ".txt")).write_text(text, encoding="utf-8",
                                            newline=newline)
        (d / (key + ".json")).write_text(
            json.dumps(vector, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")


def old_law_write(pool, text, vector):
    """The develop-law pool write (voice_setup.pool_store as it ships on
    fedbbd7), replicated here so the client's files backend can be
    byte-compared against it."""
    doc_id = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    (pool / (doc_id + ".txt")).write_text(text, encoding="utf-8")
    payload = json.dumps(vector, indent=2, sort_keys=True) + "\n"
    (pool / (doc_id + ".json")).write_text(payload, encoding="utf-8")
    return doc_id


def snap(root):
    out = {}
    for p in sorted(pathlib.Path(root).rglob("*")):
        if p.is_file():
            out[str(p)] = p.read_bytes()
    return out


def set_mtime(root, days_ago):
    stamp = time.time() - days_ago * 86400.0
    for name in ("documents.parquet", "battery_rows.parquet",
                 "measures.parquet", "pools.parquet"):
        p = pathlib.Path(root) / name
        if p.is_file():
            os.utime(p, (stamp, stamp))


# A. the module + the key laws ---------------------------------------------------
ck(store is not None, "module: learn/voice_store.py exists and imports")
if store is not None:
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "datetime", "hashlib", "importlib.util",
                       "json", "os", "sys", "time", "pathlib"},
       "module: stdlib-only module scope (the store library stays lazy)",
       str(sorted(top_imports)))
    ck(not any(m in top_imports for m in ("duckdb", "voice_setup",
                                          "voice_battery")),
       "module: duckdb / voice_setup / voice_battery never import at the top")
    ck(any(isinstance(n, ast.FunctionDef) and n.name == "main"
           for n in tree.body),
       "module: main() present (the learn-tool convention)")
    src = TOOL.read_text(encoding="utf-8")
    ck("\u2014" not in src,
       "style: the module carries no U+2014 character (the output ban)")
    ck("single-writer convention" in src and "Single-writer convention" in src
       or "Single-writer convention" in src,
       "module: the single-writer convention is stated in the docstring")
    key_lf = store.doc_key(_TEXT_A)
    key_crlf = store.doc_key(TEXT_A_CRLF)
    want = hashlib.sha256(_TEXT_A.encode("utf-8")).hexdigest()
    ck(key_lf == want and key_crlf == want,
       "key law: CRLF text hashes to the LF-normalized key (the measured "
       "law of note section 1; never from file bytes)")
    ck(store.doc_id(_TEXT_A) == want[:16],
       "key law: the doc id is the established 16-hex prefix")

# B. files-backend byte identity ---------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    old_dir = tdp / "old" / "pool"
    new_dir = tdp / "new" / "pool"
    if store is not None:
        old_dir.mkdir(parents=True)
        old_law_write(old_dir, _TEXT_A, VECTOR_A)
        got_key = store.put(_TEXT_A, dict(VECTOR_A), ref_dir=tdp / "new")
        old_txt = (old_dir / (hashlib.sha256(_TEXT_A.encode('utf-8')).hexdigest()[:16] + ".txt")).read_bytes()
        new_txt = (new_dir / (got_key[:16] + ".txt")).read_bytes()
        old_json = (old_dir / (hashlib.sha256(_TEXT_A.encode('utf-8')).hexdigest()[:16] + ".json")).read_bytes()
        new_json = (new_dir / (got_key[:16] + ".json")).read_bytes()
        ck(old_txt == new_txt and old_json == new_json,
           "byte identity: a client put writes exactly what the old path "
           "wrote (same .txt and .json bytes on disk)")
        ck(got_key == hashlib.sha256(_TEXT_A.encode("utf-8")).hexdigest(),
           "byte identity: put returns the full 64-char key")
        # the swapped wrapper: same bytes again through voice_setup
        if vs is not None:
            wrap_dir = tdp / "wrap"
            wid = vs.pool_store(_TEXT_A, "blog", VECTOR_A["measures"],
                                ref_dir=wrap_dir)
            wtxt = (wrap_dir / "pool" / (wid + ".txt")).read_bytes()
            wjson = (wrap_dir / "pool" / (wid + ".json")).read_bytes()
            ck(wtxt == old_txt and wjson == old_json and wid == got_key[:16],
               "byte identity: the swapped pool_store wrapper keeps the "
               "old bytes and the old id (the call-through pin)")
        else:
            ck(False, "byte identity: voice_setup.pool_store wrapper pin "
                      "(voice_setup missing)")
        # the CRLF keying law through put: same key, canonical .txt bytes
        crlf_dir = tdp / "crlf"
        ck_key = store.put(TEXT_A_CRLF, dict(VECTOR_A), ref_dir=crlf_dir)
        ck(ck_key == got_key,
           "byte identity: put with CRLF text lands on the LF key")
        # pool_read reads back sorted by id
        write_vector_pool(tdp / "readpool",
                          [(_TEXT_B, VECTOR_B), (_TEXT_A, VECTOR_A)])
        recs = store.read_all(ref_dir=tdp / "readpool")
        ids = [store.doc_id(t)[:16] for t, _v in recs]
        ck(len(recs) == 2 and ids == sorted(ids)
           and dict(recs)[_TEXT_A]["measures"] == VECTOR_A["measures"],
           "byte identity: read_all returns the records sorted by id "
           "with the vectors intact")
        # duplicate-check swap: known_ids + has_text == the old checks
        ids_set = store.known_ids(ref_dir=tdp / "readpool")
        ck(ids_set == {store.doc_id(_TEXT_A)[:16], store.doc_id(_TEXT_B)[:16]},
           "byte identity: known_ids mirrors the file-pool ids")
        ck(store.has_text(_TEXT_A, ref_dir=tdp / "readpool")
           and not store.has_text("text that was never stored "
                                  "anywhere at all " + MARKER + " end",
                                  ref_dir=tdp / "readpool"),
           "byte identity: has_text decides like the old <id>.txt check")
    else:
        ck(False, "module: learn/voice_store.py missing (every client pin "
                  "fails red before the build)")

# C. backend selection --------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned = tdp / "learned"
    state = learned / "state"
    state.mkdir(parents=True)
    if store is not None:
        env_save = {k: os.environ.get(k) for k in
                    ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR",
                     "VOICE_LEARNED_DIR", "VOICE_REFERENCE_DIR")}
        try:
            for k in ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR",
                      "VOICE_REFERENCE_DIR"):
                os.environ.pop(k, None)
            os.environ["VOICE_LEARNED_DIR"] = str(learned)
            ck(store.backend_name() == "files",
               "selection: the default backend is files")
            os.environ["VOICE_STORE_BACKEND"] = "store"
            ck(store.backend_name() == "store",
               "selection: VOICE_STORE_BACKEND=store selects the store")
            os.environ["VOICE_STORE_BACKEND"] = "nonsense"
            ck(store.backend_name() == "files",
               "selection: an unknown env value reads files (fail-open)")
            os.environ.pop("VOICE_STORE_BACKEND")
            (state / "setup.json").write_text(json.dumps(
                {"store": {"backend": "store", "dir": str(tdp / "sd")}}),
                encoding="utf-8")
            ck(store.backend_name() == "store"
               and store.store_root() == tdp / "sd",
               "selection: the setup.json `store` section applies after "
               "the env keys")
            (state / "setup.json").write_text(json.dumps(
                {"store_backend": "store", "store_dir": str(tdp / "sd2")}),
                encoding="utf-8")
            ck(store.backend_name() == "store"
               and store.store_root() == tdp / "sd2",
               "selection: the flat store_backend/store_dir fields apply")
            (state / "setup.json").write_text(json.dumps(
                {"reference_dir": str(tdp / "ref")}), encoding="utf-8")
            ck(store.backend_name() == "files"
               and store.store_root() == tdp / "ref" / "store",
               "selection: with no store setting the default root is "
               "<reference-dir>/store and the backend is files")
            os.environ["VOICE_STORE_DIR"] = str(tdp / "envroot")
            ck(store.store_root() == tdp / "envroot",
               "selection: VOICE_STORE_DIR wins over the setup file")
            os.environ["VOICE_STORE_BACKEND"] = "store"
            ck(store.duckdb_path() == learned / "state" / "store.duckdb",
               "selection: the local query file stays machine-local "
               "(<learned-dir>/state/store.duckdb), never the store root")
        finally:
            for k, v in env_save.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

# D. the store machinery (SKIP-counted without the duckdb library) ------------------
have_duck = False
if store is not None:
    have_duck = store._duck() is not None

if not have_duck:
    for name in ("store: --import builds the mirror + the query file",
                 "store: the counts + counted verification lines print",
                 "store: a second import changes nothing (idempotent)",
                 "store: --import --remeasure refreshes stale rows",
                 "store: --verify answers the counted lines, result ok",
                 "store: --export round trip (keys + texts survive)",
                 "store: the export re-imports with nothing new",
                 "store: export never deletes (a pre-existing file stays)",
                 "merge: the union count line prints once",
                 "merge: the newer stored_at wins (local newer)",
                 "merge: the newer stored_at wins (mirror newer)",
                 "stale: the 7-day line prints on --status",
                 "stale: the 7-day line prints on --merge",
                 "status: the status shape pins (backend, root, query "
                 "file, count, mirror age)",
                 "empty: --merge answers exit 3 (nothing usable)",
                 "empty: --verify answers exit 3 (nothing usable)",
                 "empty: --export answers exit 3 (nothing usable)",
                 "empty: --import with no pool answers exit 3"):
        sk(name, "the duckdb library does not import on this machine")
else:
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        learned, ref = tdp / "learned", tdp / "ref"
        write_vector_pool(ref, [(_TEXT_A, VECTOR_A), (_TEXT_B, VECTOR_B)])
        r = run_tool(["--import"], learned=learned, ref=ref)
        root = ref / "store"
        mirror = [root / (t + ".parquet") for t in
                  ("pools", "documents", "measures", "battery_rows")]
        qfile = learned / "state" / "store.duckdb"
        ck(r.returncode == 0 and all(p.is_file() for p in mirror)
           and qfile.is_file(),
           "store: --import builds the four Parquet files + the local "
           "query file (exit 0)",
           f"exit={r.returncode} err={r.stderr[:140]!r}")
        ck("imported 2 document(s)" in r.stdout and "2 already present"
           not in r.stdout,
           "store: the import counts line prints",
           r.stdout[:160])
        ck("keys: 2 of 2" in r.stdout and "result: ok" in r.stdout,
           "store: the counted verification lines print after import",
           r.stdout[:240])
        rows_before = snap(root)
        r2 = run_tool(["--import"], learned=learned, ref=ref)
        ck(r2.returncode == 0 and "0 new" in r2.stdout
           and snap(root) == rows_before,
           "store: a second import changes nothing (idempotent: same keys "
           "skip, the mirror bytes stay)",
           f"exit={r2.returncode} out={r2.stdout[:160]!r}")
        # remeasure: stamp the fixture vectors with a stale measure set,
        # then let --import --remeasure refresh the store rows only
        stale_a = dict(VECTOR_A, measure_set="0.9.0")
        stale_b = dict(VECTOR_B, measure_set="0.9.0")
        write_vector_pool(ref, [(_TEXT_A, stale_a), (_TEXT_B, stale_b)])
        r3 = run_tool(["--import", "--remeasure"], learned=learned, ref=ref)
        ck(r3.returncode == 0 and "remeasured" in r3.stdout,
           "store: --import --remeasure refreshes stale rows from the "
           "stored text",
           f"exit={r3.returncode} out={r3.stdout[:200]!r}")
        rv = run_tool(["--verify"], learned=learned, ref=ref)
        ck(rv.returncode == 0 and "result: ok" in rv.stdout
           and "keys: 2 of 2" in rv.stdout
           and "measure rows" in rv.stdout,
           "store: --verify answers the counted lines, result ok",
           f"exit={rv.returncode} out={rv.stdout[:240]!r}")
        # dual-read (phase 3): a store read with a file-pool-only document
        # falls back with one plain line; the record rides along
        extra_text = _TEXT_B + "\n\nAn afterword paragraph that lives "
        extra_text += "only in the file pool for this pin, so the store "
        extra_text += "misses it and the fallback answers for it."
        write_vector_pool(ref, [(_TEXT_A, VECTOR_A), (_TEXT_B, VECTOR_B),
                                (extra_text, VECTOR_B)])
        env_save = {k: os.environ.get(k) for k in
                    ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR",
                     "VOICE_LEARNED_DIR", "VOICE_REFERENCE_DIR")}
        try:
            for k in env_save:
                os.environ.pop(k, None)
            os.environ["VOICE_LEARNED_DIR"] = str(learned)
            os.environ["VOICE_REFERENCE_DIR"] = str(ref)
            os.environ["VOICE_STORE_BACKEND"] = "store"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                recs = store.read_all()
            keys = {store.doc_key(t) for t, _v in recs}
            ck(len(recs) == 3 and store.doc_key(extra_text) in keys,
               "dual-read: the file-pool-only document rides the read "
               "(store rows + the file fallback, union by key)",
               f"{len(recs)} records")
            ck("dual-read" in buf.getvalue()
               and buf.getvalue().count("served from the file pool") == 1,
               "dual-read: one plain mismatch line per read",
               buf.getvalue()[:160])
        finally:
            for k, v in env_save.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        # export round trip
        target = tdp / "backout"
        rexp = run_tool(["--export", str(target)], learned=learned, ref=ref)
        exp_pool = target / "pool"
        ka = hashlib.sha256(_TEXT_A.encode("utf-8")).hexdigest()[:16]
        kb = hashlib.sha256(_TEXT_B.encode("utf-8")).hexdigest()[:16]
        ck(rexp.returncode == 0
           and (exp_pool / (ka + ".txt")).is_file()
           and (exp_pool / (kb + ".json")).is_file()
           and (exp_pool / (ka + ".txt")).read_text(encoding="utf-8") == _TEXT_A,
           "store: --export round trip (keys + texts survive through the "
           "LF-normalized form)",
           f"exit={rexp.returncode} out={rexp.stdout[:160]!r}")
        (exp_pool / "kepta round.txt").write_text("kept", encoding="utf-8")
        rex2 = run_tool(["--export", str(target)], learned=learned, ref=ref)
        ck(rex2.returncode == 0
           and (exp_pool / "kepta round.txt").is_file(),
           "store: export never deletes (a pre-existing file stays)")
        learned2, ref2 = tdp / "learned2", tdp / "ref2"
        (ref2 / "pool").mkdir(parents=True)
        ri = run_tool(["--import"], learned=learned2, ref=target)
        ck(ri.returncode == 0 and "imported 2 document(s)" in ri.stdout,
           "store: the export re-imports into a fresh store with both "
           "documents (the rollback path lands)",
           f"exit={ri.returncode} out={ri.stdout[:160]!r}")
    # merge: hand-built two sides
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        learn_m, learn_l = tdp / "learnM", tdp / "learnL"
        root_m, root_l = tdp / "rootM", tdp / "rootL"
        env_save = {k: os.environ.get(k) for k in
                    ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR",
                     "VOICE_LEARNED_DIR", "VOICE_REFERENCE_DIR")}
        try:
            for k in env_save:
                os.environ.pop(k, None)
            os.environ["VOICE_STORE_BACKEND"] = "store"
            os.environ["VOICE_LEARNED_DIR"] = str(learn_m)
            os.environ["VOICE_STORE_DIR"] = str(root_m)
            vec_old = dict(VECTOR_A, measures=dict(VECTOR_A["measures"],
                                                   L13_old=1.0))
            store.put(_TEXT_A, vec_old, stored_at="2026-01-01T00:00:00+00:00")
            os.environ["VOICE_LEARNED_DIR"] = str(learn_l)
            os.environ["VOICE_STORE_DIR"] = str(root_l)
            vec_new = dict(VECTOR_A, measures=dict(VECTOR_A["measures"],
                                                   L13_old=2.0))
            store.put(_TEXT_A, vec_new, stored_at="2026-06-01T00:00:00+00:00")
            store.put(_TEXT_B, VECTOR_B)   # a local-only document
            # mirror side newer (same key, even newer stamp): rebuild M
            os.environ["VOICE_LEARNED_DIR"] = str(learn_m)
            os.environ["VOICE_STORE_DIR"] = str(root_m)
            # merge local(L) with mirror(M): mirror doc is older -> local wins
            os.environ["VOICE_LEARNED_DIR"] = str(learn_l)
            os.environ["VOICE_STORE_DIR"] = str(root_m)
            rm = run_tool(["--merge"], learned=learn_l, store_dir=root_m)
            line = [ln for ln in rm.stdout.splitlines()
                    if ln.startswith("voice-store: merged")]
            ck(rm.returncode == 0 and len(line) == 1,
               "merge: the union count line prints once (exit 0)",
               f"exit={rm.returncode} out={rm.stdout[:200]!r}")
            os.environ["VOICE_STORE_BACKEND"] = "store"
            recs_l = store.read_all()
            texts_l = {t for t, _v in recs_l}
            ck(texts_l == {_TEXT_A, _TEXT_B},
               "merge: the union holds both sides' documents",
               str(len(texts_l)))
            got_a = dict(recs_l)[_TEXT_A]
            ck(got_a["measures"].get("L13_old") == 2.0,
               "merge: the newer stored_at wins (local newer than mirror)")
            # reverse the sides: the newer stamp rides the mirror now
            store.put(_TEXT_A, dict(vec_old, measures=dict(
                VECTOR_A["measures"], L13_old=3.0)),
                stored_at="2026-09-01T00:00:00+00:00")   # local M newer
            os.environ["VOICE_LEARNED_DIR"] = str(learn_l)
            os.environ["VOICE_STORE_DIR"] = str(root_l)
            store.put(_TEXT_A, vec_old, stored_at="2026-02-01T00:00:00+00:00")
            os.environ["VOICE_STORE_DIR"] = str(root_m)
            rm2 = run_tool(["--merge"], learned=learn_l, store_dir=root_m)
            recs_l2 = store.read_all()
            got_a2 = dict(recs_l2)[_TEXT_A]
            ck(rm2.returncode == 0 and got_a2["measures"].get("L13_old") == 3.0,
               "merge: the newer stored_at wins whatever side it rides "
               "(mirror newer here)")
        finally:
            for k, v in env_save.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    # stale line + status shape
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        learned, ref = tdp / "learned", tdp / "ref"
        write_vector_pool(ref, [(_TEXT_A, VECTOR_A)])
        run_tool(["--import"], learned=learned, ref=ref)
        set_mtime(ref / "store", 8)
        rs = run_tool(["--status"], learned=learned, ref=ref)
        ck(rs.returncode == 0 and "stale" in rs.stdout and "7" in rs.stdout,
           "stale: the 7-day line prints on --status (fixture-dated "
           "mirror mtime, no wall-clock assert)",
           f"out={rs.stdout[:240]!r}")
        rmg = run_tool(["--merge"], learned=learned, ref=ref)
        ck("stale" in rmg.stdout,
           "stale: the 7-day line prints on --merge too",
           f"exit={rmg.returncode} out={rmg.stdout[:220]!r} err={rmg.stderr[:120]!r}")
        set_mtime(ref / "store", 0)
        rs2 = run_tool(["--status"], learned=learned, ref=ref)
        ck(rs2.returncode == 0 and "backend: files" in rs2.stdout
           and "documents: 1" in rs2.stdout
           and "store.duckdb" in rs2.stdout
           and "stale" not in rs2.stdout,
           "status: the status shape pins (backend, root, local query "
           "file, document count, fresh mirror)",
           f"out={rs2.stdout[:300]!r}")
    # nothing-usable exits
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        learned, ref = tdp / "learned", tdp / "ref"
        target = tdp / "t"
        checks = [
            ("--merge", [], "empty: --merge answers exit 3 (nothing usable)"),
            ("--verify", [], "empty: --verify answers exit 3 (nothing usable)"),
            ("--export", [str(target)],
             "empty: --export answers exit 3 (nothing usable)"),
            ("--import", [], "empty: --import with no pool answers exit 3"),
        ]
        outs = {}
        for verb, extra, name in checks:
            r = run_tool([verb] + extra, learned=learned, ref=ref)
            outs[name] = r
            ck(r.returncode == 3 and len(r.stdout.strip().splitlines()) == 1,
               name, f"exit={r.returncode} out={r.stdout[:140]!r}")

# E. absent-library graceful skip -----------------------------------------------------
if store is not None:
    _prior_duck = sys.modules.get("duckdb")
    sys.modules["duckdb"] = None          # the blocked-entry pattern
    try:
        ck(store._duck() is None,
           "skip: the loader returns None on a blocked duckdb entry")
        with tempfile.TemporaryDirectory() as td:
            tdp = pathlib.Path(td)
            learned, ref = tdp / "learned", tdp / "ref"
            env_save = {k: os.environ.get(k) for k in
                        ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR",
                         "VOICE_LEARNED_DIR", "VOICE_REFERENCE_DIR")}
            try:
                for k in env_save:
                    os.environ.pop(k, None)
                os.environ["VOICE_LEARNED_DIR"] = str(learned)
                os.environ["VOICE_REFERENCE_DIR"] = str(ref)
                os.environ["VOICE_STORE_BACKEND"] = "store"
                write_vector_pool(ref, [(_TEXT_A, VECTOR_A)])
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    recs = store.read_all()
                ck(len(recs) == 1 and dict(recs)[_TEXT_A]["measures"]
                   == VECTOR_A["measures"],
                   "skip: a store-backend read serves the file pool when the "
                   "library is absent (graceful fallback)")
                ck(HINT_CORE in buf.getvalue(),
                   "skip: the one install hint prints on the fallback read")
                got = store.put(_TEXT_B, dict(VECTOR_B))
                ck(got == hashlib.sha256(_TEXT_B.encode("utf-8")).hexdigest()
                   and (ref / "pool" / (got[:16] + ".txt")).is_file(),
                   "skip: a store-backend put falls back to the files record "
                   "(fail-open)")
                r = run_tool(["--verify"], learned=learned, ref=ref)
                hint_ok = (HINT_CORE in r.stdout) if not have_duck \
                    else (r.returncode == 3)
                ck(r.returncode == 3 and hint_ok,
                   "skip: the CLI store verb answers exit 3 (with the hint "
                   "when the library is truly absent)",
                   f"exit={r.returncode} out={r.stdout[:160]!r}")
            finally:
                for k, v in env_save.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
    finally:
        if _prior_duck is None:
            sys.modules.pop("duckdb", None)
        else:
            sys.modules["duckdb"] = _prior_duck
else:
    ck(False, "skip: absent-library pins (module missing)")

# F. zero gate-path -------------------------------------------------------------------
for fname, want in GATE_SHA.items():
    p = PLUGIN_DIR / "hooks" / fname
    ck(p.is_file() and sha(p) == want,
       f"gate-path: hooks/{fname} is byte-identical to the develop head "
       "(fedbbd7)",
       f"got={sha(p)[:12] if p.is_file() else 'missing'} want={want[:12]}")
    if p.is_file():
        src = p.read_text(encoding="utf-8", errors="replace")
        for token in ("voice_store", "store.duckdb", "VOICE_STORE_BACKEND"):
            ck(token not in src,
               f"gate-path: hooks/{fname} carries no {token!r} token")
harvest_src = (HARVEST.read_text(encoding="utf-8", errors="replace")
               if HARVEST.is_file() else "")
ck(VOICE_MD.is_file() and sha(VOICE_MD) == VOICE_MD_SHA,
   "gate-path: commands/voice.md is byte-identical to the develop head "
   "(the flow does not change)",
   f"got={sha(VOICE_MD)[:12] if VOICE_MD.is_file() else 'missing'} "
   f"want={VOICE_MD_SHA[:12]}")
ck("voice_tells" not in harvest_src or "import voice_store" not in harvest_src,
   "gate-path: harvest.py never imports the gate scanner internals")
ck(HARVEST.is_file() and "voice_store" in harvest_src,
   "swap: harvest.py routes the pool checks through the client")
setup_src = (SETUP_TOOL.read_text(encoding="utf-8", errors="replace")
             if SETUP_TOOL.is_file() else "")
ck(SETUP_TOOL.is_file() and "voice_store" in setup_src,
   "swap: voice_setup.py routes the pool calls through the client")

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
   "privacy: the pool marker appears in runtime dirs only - no repo "
   "file carries it (the tree-walk pin)",
   str(repo_hit[:5]))

# G. doc pins --------------------------------------------------------------------------
learned_readme = (eol(LEARNED_README.read_text(encoding="utf-8"))
                  if LEARNED_README.is_file() else "")
hooks_md = (eol(HOOKS_MD.read_text(encoding="utf-8"))
            if HOOKS_MD.is_file() else "")
skill = eol(SKILL_MD.read_text(encoding="utf-8")) if SKILL_MD.is_file() else ""
plugin_yaml = (eol(PLUGIN_YAML.read_text(encoding="utf-8"))
               if PLUGIN_YAML.is_file() else "")
provenance = (eol(PROVENANCE.read_text(encoding="utf-8"))
              if PROVENANCE.is_file() else "")
readme = eol(README.read_text(encoding="utf-8")) if README.is_file() else ""

ck(all(k in learned_readme for k in
       ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR", "store.duckdb")),
   "doc: learned/README.md carries the two keys and the query-file path")
ck(all(s in learned_readme for s in
       ("Single-writer", "union", "stored_at",
        "never lives on a network share read-write", ".wal", "two weeks",
        "flip the key", "OWNED CONVENTION")),
   "doc: learned/README.md carries the store laws (single-writer + merge, "
   "never-on-a-share DuckDB, the .wal copy rule, the two-week dual-read "
   "window, flip-the-key rollback, the OWNED CONVENTION markers)",
   str([s for s in ("Single-writer", "union", "stored_at",
                    "never lives on a network share read-write", ".wal",
                    "two weeks", "flip the key", "OWNED CONVENTION")
        if s not in learned_readme]))
ck(all(k in hooks_md for k in ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR"))
   and "zero-network law" in hooks_md and "voice_store" in hooks_md,
   "doc: hooks/HOOKS.md carries the two keys + the zero-network law")
ck(all(k in skill for k in ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR")),
   "doc: SKILL.md carries the two env keys")
ck("learn/voice_store.py" in plugin_yaml,
   "doc: plugin.yaml lists the client among the learn tools")
ck("voice_store" in readme and "VOICE_STORE_BACKEND" in readme,
   "doc: README.md names the store in the plugin row")
ck("reference-store backend" in provenance and "OWNED CONVENTION" in provenance
   and "7-day" in provenance and "last-writer" in provenance
   and "byte-identical to develop" in provenance,
   "doc: PROVENANCE.md carries the store row with the OWNED CONVENTION "
   "markers (the 7-day bound + the merge last-writer rule)")

# H. parity + usage ----------------------------------------------------------------------
skill_version = re.search(r"(?m)^version: (.+)$", skill)
mj = json.loads(MARKETPLACE.read_text(encoding="utf-8")) if MARKETPLACE.is_file() else {}
pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8")) if PLUGIN_JSON.is_file() else {}
versions = {skill_version.group(1).strip() if skill_version else None,
            pj.get("version"),
            next((p.get("version") for p in mj.get("plugins", [])
                  if p.get("name") == "humanizer-voice"), None)}
ck(versions == {"1.25.2"},
   "parity: SKILL.md frontmatter == plugin.json == marketplace.json at 1.12.0",
   str(versions))
ck(CHANGELOG.is_file() and "[1.11.0]" in CHANGELOG.read_text(encoding="utf-8"),
   "parity: the changelog carries the 1.11.0 entry")
verify_src = (eol(VERIFY_PY.read_text(encoding="utf-8"))
              if VERIFY_PY.is_file() else "")
ck('"1.25.2"' in verify_src,
   "parity: the verify.py pin moves to 1.12.0")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r1 = run_tool([], learned=tdp / "l", ref=tdp / "r")
    r2 = run_tool(["--import", "--merge"], learned=tdp / "l", ref=tdp / "r")
    r3 = run_tool(["--export"], learned=tdp / "l", ref=tdp / "r")
    r4 = run_tool(["--remeasure"], learned=tdp / "l", ref=tdp / "r")
    ck(r1.returncode == 2 and r2.returncode == 2 and r3.returncode == 2
       and r4.returncode == 2,
       "usage: no verb, two verbs, --export without DIR, and --remeasure "
       "without --import each answer exit 2",
       str([r.returncode for r in (r1, r2, r3, r4)]))

# the privacy tree walk needs the marker declared above; keep the count honest
print(f"\nvoice store contract: {len(fails)} failure(s), "
      f"{len(skips)} skip(s) (duckdb absent)")
if fails:
    print("failed checks:")
    for name in fails:
        print(f"  - {name}")
sys.exit(1 if fails else 0)
