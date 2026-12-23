#!/usr/bin/env python3
"""Cross-OS contract tests (issue #5, owner ruling 8: the learning loop
runs on BOTH Windows and macOS; the NAS voice store serves both).

The loop chain (learn/ tools + the passive harvest + the one regenerate
pass + the gate's state-file loader) must carry no OS-specific
assumption. This suite pins the portable laws as tests:

A. the AST encoding law: every text-mode file read/write in the loop
   chain names its encoding explicitly (no locale-default IO; the
   Windows-cp1252 vs macOS-UTF-8 default-encoding trap). The scanned set
   is the 15 loop-chain modules plus gate.py and the three regenerate
   step learners (calibrate, distill_phrases, voice_vector_build).
   Exemptions, disclosed: voice_tells.py (a frozen gate-path file; its
   state loader IS explicit-UTF-8, pinned in A3; its five latent
   locale-default sites at lines 279/541/556/662/802 are documented in
   the PR, none is the state loader, none carries non-ASCII content in
   any shipped flow, and the zero-gate-path law forbids touching the
   file); scripts/verify.py (the verifier, not loop chain; its IO reads
   ASCII content); voice_check.py / preserve.py / revise.py (scan hooks
   outside the loop chain; voice_check frozen).
B. the keying + hash-guard laws are line-ending invariant: the store
   keys and the two hash guards (vector build, classifier) hash TEXT,
   never raw bytes, so a corpus moved between a Windows machine (CRLF)
   and a macOS machine (LF), or through a NAS share, keeps its hashes.
   This is the red-before pair: before the 2026-12-05 fix both guards
   hashed raw bytes and the two checks failed.
C. the path chains round-trip: POSIX-style absolute roots
   (/volume1/voice-store) and UNC roots (\\nas\\share) resolve through
   the VOICE_LEARNED_DIR / VOICE_REFERENCE_DIR / VOICE_STORE_DIR chains
   without loss (pathlib round-trip; platform-neutral laws so the suite
   stays green on both OSs and on the ubuntu CI runner).
D. the regenerate pass fails open portably: absent state = one plain
   line per step, exit 0, no traceback, on any OS.
E. the store laws hold with NAS-style roots: the DuckDB query file is
   machine-local by construction (never under the store root), the
   backup .wal rides beside it (learned/state/, pinned by
   test_voice_store G1 on the doc side), and the dual-read fallback
   answers with one plain line (the live duckdb part SKIP-counts when
   the optional library is absent, the pdf_text pattern).
F. zero gate-path: gate.py / voice_check.py / voice_tells.py /
   commands/voice.md byte-identical to the develop head (EOL-normalized
   sha256 pins, f86b2fe).
G. docs + parity: learned/README.md carries the cross-OS section (the
   two-OS contract, the NAS store serving both, the exact Mac-live
   commands, Mac-live = honest UNKNOWN); the AM-14 naming note (the
   gate JSON field voice_delta is the classifier swing p_ai - 0.0828,
   NOT Burrows' Delta; docs note only, no code rename); version parity
   1.12.0 across the six surfaces.

Privacy: every fixture is runtime-built synthetic text; pool text never
enters the repo, the payload, CI, or a test.

Run: python3 tests/humanizer/test_cross_os.py
(also loads clean under: python -m unittest tests.humanizer.test_cross_os)
Exit 0 = every contract gate green.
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

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                      # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"                # humanizer/
LEARN = PLUGIN_DIR / "learn"
HOOKS = PLUGIN_DIR / "hooks"

# The loop chain (issue #5 ruling 8 scope) + gate.py + the three
# regenerate step learners that Unit 1 audited alongside them.
CHAIN = [
    LEARN / "voice_setup.py",
    HOOKS / "harvest.py",
    LEARN / "regenerate.py",
    LEARN / "build_voice_profile.py",
    LEARN / "train_voice_classifier.py",
    LEARN / "voice_retrieval.py",
    LEARN / "voice_brief.py",
    LEARN / "voice_rerank.py",
    LEARN / "repair_rank.py",
    LEARN / "voice_store.py",
    LEARN / "pdf_text.py",
    LEARN / "contextual_notes.py",
    LEARN / "voice_steer.py",
    LEARN / "voice_adapter.py",
    LEARN / "voice_decode.py",
    HOOKS / "gate.py",
    LEARN / "calibrate.py",
    LEARN / "distill_phrases.py",
    LEARN / "voice_vector_build.py",
]

REGEN = LEARN / "regenerate.py"
STORE_TOOL = LEARN / "voice_store.py"
SETUP_TOOL = LEARN / "voice_setup.py"
VECTOR_TOOL = LEARN / "voice_vector_build.py"
CLASSIFIER_TOOL = LEARN / "train_voice_classifier.py"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
LEARNED_README = PLUGIN_DIR / "learned" / "README.md"
HOOKS_MD = PLUGIN_DIR / "hooks" / "HOOKS.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
PLUGIN_YAML = PLUGIN_DIR / "plugin.yaml"
MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
PLUGIN_JSON = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
CHANGELOG = PLUGIN_DIR / "CHANGELOG.md"
VERIFY_PY = REPO_ROOT / "scripts" / "verify.py"

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.20.0
# (issues #249/#248/#250: the linguist advisory block, the deadline and the
# version fallback in gate.py; the hardening H1-H4 + H8/H9 in voice_tells.py);
# gate.py moved again in 1.22.0 (the Wave-3 release constant) and in 1.24.0
# (the W3 release constant), in 1.25.2 (the W4 release constant and the chunk-fix fallback constant), and in 1.25.3 (the W4 Signal-B diagnostic release constant); the pin
# below is the regenerated EOL-normalized
# sha256 of the landed file (CONTRIBUTING: regenerate hash-pinned goldens in
# the same change when code really changes).
# commands/voice.md moved in 1.20.0 (the "What each measure watches" glossary);
# voice_check.py stays byte-identical to the wave-6 base (2565f65, PR #199 head).
GATE_SHA = {
    "gate.py": "39b75457afe09d5a8578d0aca88ca4bee3d18b6f60d9f0050a247c5b3b3d052b",
    "voice_check.py": "835fc923985efce0fa9c9511b87146c9e9fb3e89d5bb7fd2018f77b8e37ef85e",
    "voice_tells.py": "bed641dacaa587572516eb5acd7a005f035410dcc35ad6bc96a11c31250a3ab0",
}
VOICE_MD_SHA = "c08395d154e5d591ff94e27b177b55096493e7e6827a5f53a6943482965bd56f"

VERSION = "1.25.3"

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


class env_over:
    """Scoped env override (restore on exit; the suite never leaks keys).
    A None value deletes the key for the block."""

    def __init__(self, **values):
        self.values = values
        self.saved = {}

    def __enter__(self):
        for k, v in self.values.items():
            self.saved[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        return self

    def __exit__(self, *exc):
        for k, old in self.saved.items():
            if old is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = old
        return False


# The modules under test (loaded once; every section guards on them).
store = load_module("voice_store_crossos", STORE_TOOL)
vs = load_module("voice_setup_crossos", SETUP_TOOL)
vvb = load_module("voice_vector_build_crossos", VECTOR_TOOL)
tvc = load_module("train_voice_classifier_crossos", CLASSIFIER_TOOL)

# duckdb presence gates the live store part (the pdf_text pattern).
def _duck_present():
    try:
        return importlib.util.find_spec("duckdb") is not None
    except (ValueError, ModuleNotFoundError):
        return False


DUCK = _duck_present()

# Synthetic fixture text (never pool text; the non-ASCII words exercise
# the UTF-8 paths, the embedded newlines exercise the EOL paths).
_SYNTH = ("the weekly note keeps the numbers in plain rows for the\n"
          "café review — naïve claims drop out.\n"
          "The draft names its sources and the sentences stay steady\n"
          "for every reader.")

# ---- A. the AST encoding law -------------------------------------------------

_TEXT_MODES = {"r", "w", "a", "x", "r+", "w+", "a+", "x+",
               "rt", "wt", "at", "xt", "tr", "tw", "ta", "tx"}


def _io_encoding_findings(path):
    """Text-mode IO calls without an explicit encoding kwarg (AST-walk,
    so continuation lines count; binary modes exempt)."""
    out = []
    tree = ast.parse(path.read_bytes(), filename=str(path))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = fn.id if isinstance(fn, ast.Name) else \
            (fn.attr if isinstance(fn, ast.Attribute) else "")
        if name == "open":
            args = node.args
            mode = None
            if isinstance(fn, ast.Attribute) and args:
                # Path.open(mode): the first positional arg is the mode.
                a = args[0]
                mode = a.value if isinstance(a, ast.Constant) else None
            elif len(args) >= 2:
                a = args[1]
                mode = a.value if isinstance(a, ast.Constant) else None
            elif len(args) == 1:
                mode = "r"
            if mode is None or ("b" in mode and "+" not in mode) \
                    or mode not in _TEXT_MODES:
                continue
            kws = {k.arg for k in node.keywords}
            if "encoding" not in kws:
                out.append((node.lineno, f"open({mode})"))
        elif name in ("read_text", "write_text"):
            kws = {k.arg for k in node.keywords}
            if "encoding" not in kws:
                out.append((node.lineno, name + "()"))
    return out


def section_a():
    missing = [p for p in CHAIN if not p.is_file()]
    ck(not missing, "A1: every loop-chain module exists",
       str([str(m) for m in missing]))
    if missing:
        return
    findings = []
    for p in CHAIN:
        for line, what in _io_encoding_findings(p):
            findings.append(f"{p.name}:{line} {what} without encoding=")
    ck(not findings,
       "A2: the loop chain opens every data/state file with an explicit "
       "encoding (AST scan over %d modules)" % len(CHAIN),
       "; ".join(findings[:6]))
    ascii_only = []
    for p in CHAIN:
        src = p.read_text(encoding="utf-8")
        if "ensure_ascii=False" in src:
            ascii_only.append(p.name)
    ck(not ascii_only,
       "A4: the chain writes JSON with ensure_ascii=True (default), so "
       "state bytes are ASCII on every OS",
       str(ascii_only))
    # A3: the frozen gate-path file's state loader IS explicit (the
    # zero-gate-path law keeps the file itself untouched).
    vt_tree = ast.parse((HOOKS / "voice_tells.py").read_bytes(),
                        filename="voice_tells.py")
    loader_ok = False
    for node in ast.walk(vt_tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_parse_state":
            ok = True
            for call in ast.walk(node):
                if isinstance(call, ast.Call):
                    fn = call.func
                    name = fn.attr if isinstance(fn, ast.Attribute) else \
                        (fn.id if isinstance(fn, ast.Name) else "")
                    if name in ("read_text", "open"):
                        kws = {k.arg for k in call.keywords}
                        if "encoding" not in kws:
                            ok = False
            loader_ok = ok
    ck(loader_ok,
       "A3: the gate's state loader (voice_tells._parse_state) reads "
       "voice-rules.json with encoding='utf-8' (frozen file; loader "
       "explicit)")


# ---- B. keying + hash-guard line-ending invariance (the red pair) ------------

def _write_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)


def section_b():
    if store is None:
        ck(False, "B0: voice_store loads")
        return
    lf = _SYNTH
    crlf = _SYNTH.replace("\n", "\r\n")
    ck(store.normalize_text("a\r\nb\rc\nd") == "a\nb\nc\nd",
       "B1: normalize_text folds CRLF and lone CR to LF")
    ck(store.doc_key(crlf) == store.doc_key(lf),
       "B2: the store key is the sha256 over the LF-normalized text, "
       "never over file bytes")
    if vvb is None or tvc is None:
        ck(False, "B3: the guard modules load")
        return
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        # The guards are path-tagged by law (a renamed file counts as a
        # change), so the EOL-invariance pin re-hashes the SAME path
        # rewritten with the other line-ending form.
        one_file = tdp / "corpus.txt"
        _write_bytes(one_file, lf.encode("utf-8"))
        h_lf = vvb._file_hash([one_file])
        _write_bytes(one_file, crlf.encode("utf-8"))
        h_crlf = vvb._file_hash([one_file])
        ck(h_lf == h_crlf,
           "B3: the vector-build corpus hash is line-ending invariant "
           "(same path, same text, CRLF vs LF bytes, one hash) "
           "[red-before: this check failed on the develop head]")
        _write_bytes(one_file, lf.encode("utf-8"))
        h1 = vvb._file_hash([one_file])
        h2 = vvb._file_hash([one_file])
        ck(h1 == h2 and len(h1) == 64,
           "B4: the corpus hash is deterministic for identical inputs")
        odd_file = tdp / "corpus_latin1.txt"
        _write_bytes(odd_file, b"caf\xe9 note\n")
        ck(vvb._file_hash([odd_file]) == vvb._file_hash([odd_file]),
           "B5: a non-UTF-8 corpus file hashes deterministically "
           "(errors='replace'; the portable failure mode)")
        _write_bytes(one_file, lf.encode("utf-8"))
        h_lf = tvc._corpus_hash([("user", one_file)], {"buckets": 8})
        _write_bytes(one_file, crlf.encode("utf-8"))
        h_crlf = tvc._corpus_hash([("user", one_file)], {"buckets": 8})
        ck(h_lf == h_crlf,
           "B6: the classifier corpus hash is line-ending invariant "
           "(same path, same text, CRLF vs LF bytes, one hash) "
           "[red-before: this check failed on the develop head]")


# ---- C. the path chains round-trip (ON THIS OS; pathlib laws) ----------------

def _roundtrip(p):
    """Pathlib round-trip + child composition (the portable laws)."""
    if pathlib.Path(str(p)) != p:
        return False
    child = p / "state" / "setup.json"
    if pathlib.Path(str(child)) != child:
        return False
    return child.parents[1] == p


def _not_under_store(duck_path, root):
    """The machine-local law: the query file never sits inside the store
    root (case-folded; separators normalized for the comparison)."""
    d = str(duck_path).replace("\\", "/").lower()
    r = str(root).replace("\\", "/").lower()
    return not (d == r or d.startswith(r.rstrip("/") + "/"))


def _norm(p):
    return str(p).replace("\\", "/")


def section_c():
    if store is None or vs is None:
        ck(False, "C0: the path-chain modules load")
        return
    roots = ["/volume1/voice-store", "\\\\nas\\share"]
    labels = ["POSIX-style absolute", "UNC-style"]
    for root, label in zip(roots, labels):
        with env_over(VOICE_LEARNED_DIR=root):
            ld_s = store.learned_dir()
            ld_v = vs.learned_dir()
            ck(_roundtrip(ld_s),
               f"C1: the {label} VOICE_LEARNED_DIR root round-trips "
               "through the store chain (pathlib laws)",
               str(ld_s))
            ck(_roundtrip(ld_v),
               f"C2: the {label} VOICE_LEARNED_DIR root round-trips "
               "through the setup chain",
               str(ld_v))
        with env_over(VOICE_STORE_DIR=root):
            sr = store.store_root()
            ck(pathlib.Path(str(sr)) == sr
               and _norm(sr).rstrip("/") == _norm(root).rstrip("/"),
               f"C3: the {label} VOICE_STORE_DIR root resolves exactly",
               str(sr))
        with env_over(VOICE_REFERENCE_DIR=root):
            rd = store.reference_dir()
            ck(_norm(rd).rstrip("/") == _norm(root).rstrip("/")
               and pathlib.Path(str(rd)) == rd,
               f"C5: the {label} VOICE_REFERENCE_DIR root resolves "
               "exactly", str(rd))
        # The machine-local law with a NAS-style store root: the store
        # root rides the share; the query file stays under the machine's
        # own learned dir (default placement, machine-local by
        # construction).
        with tempfile.TemporaryDirectory() as td:
            local_learned = pathlib.Path(td) / "learned"
            with env_over(VOICE_STORE_DIR=root,
                          VOICE_LEARNED_DIR=str(local_learned)):
                sr = store.store_root()
                dq = store.duckdb_path()
                ck(_norm(dq).lower().startswith(_norm(local_learned).lower())
                   and _not_under_store(dq, sr),
                   f"C4: with the {label} store root, the DuckDB query "
                   "file stays machine-local (never under the store root)",
                   f"{dq} vs {sr}")
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        state = tdp / "state"
        state.mkdir(parents=True, exist_ok=True)
        (state / "setup.json").write_text(
            json.dumps({"reference_dir": "/volume1/ref"}, indent=2,
                       sort_keys=True) + "\n", encoding="utf-8")
        with env_over(VOICE_LEARNED_DIR=str(tdp),
                      VOICE_REFERENCE_DIR=None,
                      VOICE_STORE_DIR=None):
            rd = store.reference_dir()
            ck(str(rd) == str(pathlib.Path("/volume1/ref")),
               "C6: setup.json's reference_dir (POSIX-style string) "
               "resolves through the store chain", str(rd))
        with env_over(VOICE_LEARNED_DIR=str(tdp),
                      VOICE_REFERENCE_DIR="/volume1/ref",
                      VOICE_STORE_DIR=None):
            dr = store.store_root()
            ck(_norm(dr) == _norm(pathlib.Path("/volume1/ref") / "store"),
               "C7: the default store root is <reference-dir>/store "
               "(POSIX-style root, child join)", str(dr))


# ---- D. the regenerate pass fails open portably -------------------------------

def _run_regen(args, learned):
    """One hermetic regenerate run: the subprocess blocks the optional
    embedder libraries (sys.modules poison, the established pattern) and
    points the ollama URL at a dead port, so the vector step answers its
    documented no-embedder skip line fast, on any machine. Absent state
    in a temp learned dir; no repo file is written."""
    bootstrap = learned.parent / "_regen_bootstrap.py"
    bootstrap.write_text(
        "import sys\n"
        "sys.modules['onnxruntime'] = None\n"
        "sys.modules['ollama'] = None\n"
        "sys.argv = [sys.argv[1]] + sys.argv[2:]\n"
        "import runpy\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n",
        encoding="utf-8")
    env = {**os.environ}
    for k in ("VOICE_LEARNED_DIR", "VOICE_REFERENCE_DIR", "VOICE_STORE_DIR",
              "VOICE_STORE_BACKEND", "DANEEL_RULES_YAML", "HERMES_HOME",
              "VOICE_LOCAL_RUNTIME"):
        env.pop(k, None)
    env["VOICE_LEARNED_DIR"] = str(learned)
    env["VOICE_GATE_OLLAMA_URL"] = "http://127.0.0.1:9/api/embeddings"
    try:
        return subprocess.run(
            [sys.executable, "-I", str(bootstrap), str(REGEN)] + args,
            capture_output=True, text=True, errors="replace", env=env,
            timeout=240)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timeout")


def section_d():
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        r = _run_regen([], tdp / "learned")
        out = r.stdout or ""
        ck(r.returncode == 0,
           "D1: the regenerate pass over absent state exits 0",
           f"rc={r.returncode}")
        ck("Traceback" not in out and "Traceback" not in (r.stderr or ""),
           "D2: no traceback on absent state (fail-open, one plain line "
           "per step)")
        lines = [ln for ln in out.splitlines() if ln.strip()]
        step_labels = ("regenerate calibrate:", "regenerate distill:",
                       "regenerate vectors:", "regenerate classifier:",
                       "regenerate profile:", "regenerate pool:")
        missing = [s for s in step_labels
                   if not any(ln.startswith(s) for ln in lines)]
        ck(not missing,
           "D3: the fixed-order step labels each answer one plain line "
           "(absent inputs skip, never error)",
           str(missing))
        ck(any("pool empty" in ln for ln in lines),
           "D4: the absent pool reads as one plain pool-empty line")
        ck(any(ln.startswith("regenerate distill:") and "written" in ln
               for ln in lines),
           "D5: the distill step reports its data-file write")
        rules = tdp / "learned" / "rules.json"
        ck(rules.is_file(),
           "D6: the distill step writes its data file into the learned "
           "dir (learners write only data files)")
        if rules.is_file():
            try:
                json.loads(rules.read_text(encoding="utf-8"))
                ok = True
            except Exception:
                ok = False
            ck(ok, "D7: the distilled rules file parses as JSON "
                "(portable absence handling)")
        r2 = _run_regen(["--corpus", str(tdp / "absent-dir")],
                        tdp / "learned2")
        ck(r2.returncode == 2 and "must be a directory" in (r2.stderr or ""),
           "D8: a named --corpus path that does not exist answers exit 2 "
           "with one usage line")


# ---- E. the store laws hold with NAS-style roots -------------------------------

def section_e():
    # Always-run pure-path pins (no filesystem touched outside temp).
    if store is None:
        ck(False, "E0: voice_store loads")
        return
    for root in ("/volume1/voice-store", "\\\\nas\\share"):
        with env_over(VOICE_STORE_DIR=root, VOICE_LEARNED_DIR=None):
            ck(_not_under_store(store.duckdb_path(), store.store_root()),
               f"E1: the .wal/query-file law holds with the NAS-style "
               f"root {root}: the query file lives under learned/state/, "
               "never under the store root")
    # The live dual-read part needs the optional duckdb library.
    if not DUCK or store._duck() is None:
        sk("E2: the dual-read fallback line (store backend, file-pool "
           "extras)", "the optional duckdb library is absent")
        return
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        ref = tdp / "ref"
        learned = tdp / "learned"
        synth2 = _SYNTH + " The close names one number and one owner."
        vec = {"format_version": 1, "measure_set": "", "situation": None,
               "words": len(_SYNTH.split()), "measures": {}}
        vec2 = dict(vec, words=len(synth2.split()))
        # 1. one document into the store (local query file + mirror).
        with env_over(VOICE_REFERENCE_DIR=str(ref),
                      VOICE_LEARNED_DIR=str(learned),
                      VOICE_STORE_BACKEND="store",
                      VOICE_STORE_DIR=str(tdp / "store")):
            store.put(_SYNTH, dict(vec))
        # 2. a second document into the file pool only.
        with env_over(VOICE_REFERENCE_DIR=str(ref),
                      VOICE_LEARNED_DIR=str(learned),
                      VOICE_STORE_BACKEND="files",
                      VOICE_STORE_DIR=str(tdp / "store")):
            store.put(synth2, dict(vec2))
        # 3. the store read serves both, with its one plain fallback line.
        with env_over(VOICE_REFERENCE_DIR=str(ref),
                      VOICE_LEARNED_DIR=str(learned),
                      VOICE_STORE_BACKEND="store",
                      VOICE_STORE_DIR=str(tdp / "store")):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                records = store.read_all()
            printed = buf.getvalue()
            got = {t for t, _v in records}
            ck(got == {_SYNTH, synth2},
               "E2: the dual-read serves the store record plus the "
               "file-pool record",
               f"{len(records)} record(s)")
            ck("file pool" in printed and "dual-read" in printed,
               "E3: the dual-read answers with its one plain line",
               repr(printed[:120]))
            ck(store.duckdb_path().parent == learned / "state",
               "E4: the local query file stays machine-local while the "
               "store root carries the mirror")


# ---- F. zero gate-path ---------------------------------------------------------

def section_f():
    for name, pin in GATE_SHA.items():
        path = HOOKS / name
        got = sha(path) if path.is_file() else "absent"
        ck(got == pin,
           f"F1: {name} stays byte-identical to the develop head "
           "(EOL-normalized sha256)",
           got[:16] if got != "absent" else got)
    got = sha(VOICE_MD) if VOICE_MD.is_file() else "absent"
    ck(got == VOICE_MD_SHA,
       "F2: commands/voice.md stays byte-identical to the develop head",
       got[:16] if got != "absent" else got)


# ---- G. docs + parity -----------------------------------------------------------

def section_g():
    readme = eol(LEARNED_README.read_text(encoding="utf-8")) \
        if LEARNED_README.is_file() else ""
    ck("## The cross-OS learning loop" in readme,
       "G1: learned/README.md carries the cross-OS section")
    for needle in ("macOS", "NAS serves both", "honest UNKNOWN"):
        ck(needle in readme,
           f"G2: the cross-OS section names {needle}")
    ck("python3 humanizer/learn/regenerate.py" in readme,
       "G3: the cross-OS section carries the exact Mac-live commands")
    hooks_md = eol(HOOKS_MD.read_text(encoding="utf-8")) \
        if HOOKS_MD.is_file() else ""
    ck("voice_delta" in hooks_md and "Burrows" in hooks_md,
       "G4: the AM-14 naming note: the gate JSON field voice_delta is "
       "the classifier swing p_ai - 0.0828, NOT Burrows' Delta")
    skill = eol(SKILL_MD.read_text(encoding="utf-8")) \
        if SKILL_MD.is_file() else ""
    mj = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
    py = eol(PLUGIN_YAML.read_text(encoding="utf-8")) \
        if PLUGIN_YAML.is_file() else ""
    vsrc = eol(VERIFY_PY.read_text(encoding="utf-8")) \
        if VERIFY_PY.is_file() else ""
    versions = set()
    front = ""
    for line in skill.splitlines():
        if line.startswith("version:"):
            front = line.split(":", 1)[1].strip()
            break
    versions = {front, pj.get("version"),
                next((p.get("version") for p in mj.get("plugins", [])
                      if p.get("name") == "humanizer-voice"), None)}
    ck(versions == {VERSION},
       f"G5: parity: SKILL.md frontmatter == plugin.json == "
       f"marketplace.json at {VERSION}",
       str(versions))
    ck(f"version: {VERSION}" in py,
       f"G6: parity: plugin.yaml carries the {VERSION} version")
    ck(CHANGELOG.is_file()
       and f"[{VERSION}]" in eol(CHANGELOG.read_text(encoding="utf-8")),
       f"G7: parity: the changelog carries the {VERSION} entry")
    ck(f'"{VERSION}"' in vsrc,
       f"G8: parity: the verify.py pin moves to {VERSION}")


def main():
    section_a()
    section_b()
    section_c()
    section_d()
    section_e()
    section_f()
    section_g()
    print(f"\ncross-OS contract: {len(fails)} failure(s), "
          f"{len(skips)} skip(s) (duckdb absent)")
    if fails:
        print("failed checks:")
        for name in fails:
            print(f"  - {name}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
