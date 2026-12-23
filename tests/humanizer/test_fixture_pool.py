#!/usr/bin/env python3
"""Contract tests for the W3 runtime fixture pool (issue #298).

Offline only: every test builds a tiny temp manifest under a TemporaryDirectory
and never touches the real user-side fixtures dir or the network.

Pins:
1. Manifest and directory forms of --fixture-pool both load a valid pool.
2. Self-integrity: a sha256 mismatch aborts loudly (nonzero, stderr).
3. Manifest validation rejects schema_version != 1 (and missing), invalid or
   missing side, duplicate doc ids, empty or missing docs, and doc paths that
   resolve outside the manifest directory (relative traversal and absolute).
4. fetch_fixture_pool.py rejects unknown --only ids loudly (listing every
   unknown id, nonzero exit, before any fetch or dir write) while known ids
   keep their semantics.
5. Conservative reruns: an existing target whose sha256 matches the manifest
   is skipped without network ("skip (sha match)") and keeps its prior record;
   a mismatched existing target aborts loudly with delete-to-refetch
   instructions and is never overwritten.
6. Synthetic date drift: a byte-identical synthetic rerun keeps the prior
   fetched date and matching source build-date line; changed bytes get today
   in both.

Run: python3 tests/humanizer/test_fixture_pool.py
Exit 0 = every contract gate green.
"""
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
FP_BENCH = REPO_ROOT / "references" / "humanizer" / "fp_bench_w3.py"
FETCH = REPO_ROOT / "references" / "humanizer" / "fetch_fixture_pool.py"
PY = sys.executable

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


def sha(data):
    return hashlib.sha256(data).hexdigest()


def doc_record(fx, doc_id, side, rel, text, **over):
    target = fx / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    target.write_bytes(data)
    rec = {
        "id": doc_id,
        "side": side,
        "path": rel,
        "title": "test title " + doc_id,
        "source": "https://example.invalid/" + doc_id,
        "license": "test license",
        "fetched": "2001-01-01",
        "sha256": sha(data),
        "source_sha256": None,
        "words": len(text.split()),
        "extraction": "test excerpt",
    }
    rec.update(over)
    return rec


def base_manifest(recs):
    return {
        "schema_version": 1,
        "generator": "references/humanizer/fetch_fixture_pool.py",
        "created": "2001-01-01",
        "note": "offline test manifest",
        "window_target_words": 900,
        "docs": recs,
    }


def write_raw(fx, obj):
    fx.mkdir(parents=True, exist_ok=True)
    p = fx / "manifest.json"
    p.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    return p


def write_manifest(fx, docs):
    return write_raw(fx, base_manifest(docs))


def run_bench(target):
    return subprocess.run([PY, str(FP_BENCH), "--fixture-pool", str(target)],
                          capture_output=True, text=True, cwd=str(REPO_ROOT))


def run_fetch(args):
    return subprocess.run([PY, str(FETCH), *args],
                          capture_output=True, text=True, cwd=str(REPO_ROOT))


# 1. manifest and directory forms
with tempfile.TemporaryDirectory() as td:
    fx = pathlib.Path(td) / "fixtures"
    write_manifest(fx, [
        doc_record(fx, "h-one", "human", "human/h-one.txt",
                   "The audit reads the config first and saves the log. " * 6),
        doc_record(fx, "ai-one", "ai", "syn-ai/ai-one.txt",
                   "In order to unlock seamless value, the audit reads the config first. " * 6),
    ])
    r_m = run_bench(fx / "manifest.json")
    ck(r_m.returncode == 0 and "FIXTURE POOL" in r_m.stdout
       and "pool docs: 2 (human 1, synthetic-AI 1)" in r_m.stdout
       and "pool/h-one" in r_m.stdout and "pool/ai-one" in r_m.stdout,
       "manifest form: valid pool loads and reports both sides",
       f"rc={r_m.returncode} stderr={r_m.stderr.strip()[:160]}")
    r_d = run_bench(fx)
    ck(r_d.returncode == 0 and r_d.stdout == r_m.stdout,
       "dir form: --fixture-pool DIR reads <dir>/manifest.json identically",
       f"rc={r_d.returncode} stderr={r_d.stderr.strip()[:160]}")


# 2. sha256 mismatch abort
with tempfile.TemporaryDirectory() as td:
    fx = pathlib.Path(td) / "fixtures"
    rec = doc_record(fx, "h-one", "human", "human/h-one.txt",
                     "Original text for the mismatch check. " * 6)
    write_manifest(fx, [rec])
    (fx / "human" / "h-one.txt").write_bytes(b"tampered bytes\n")
    r = run_bench(fx)
    ck(r.returncode != 0 and "sha256 mismatch" in r.stderr,
       "sha mismatch aborts loudly with nonzero exit",
       f"rc={r.returncode} stderr={r.stderr.strip()[:160]}")


# 3. manifest validation rejections (each must be nonzero + clear stderr)
def expect_reject(name, needle, setup):
    with tempfile.TemporaryDirectory() as td:
        target = setup(pathlib.Path(td))
        r = run_bench(target)
        ck(r.returncode != 0 and needle in r.stderr, name,
           f"rc={r.returncode} stderr={r.stderr.strip()[:160]}")


def _one_doc(root):
    fx = root / "fx"
    rec = doc_record(fx, "h-one", "human", "human/h-one.txt",
                     "Read the config first and save the log. " * 6)
    return fx, rec


def setup_bad_schema(root):
    fx, rec = _one_doc(root)
    obj = base_manifest([rec])
    obj["schema_version"] = 2
    return write_raw(fx, obj)


def setup_missing_schema(root):
    fx, rec = _one_doc(root)
    obj = base_manifest([rec])
    obj.pop("schema_version")
    return write_raw(fx, obj)


def setup_bad_side(root):
    fx = root / "fx"
    rec = doc_record(fx, "x-one", "robot", "human/x-one.txt",
                     "Read the config first and save the log. " * 6)
    return write_raw(fx, base_manifest([rec]))


def setup_missing_side(root):
    fx = root / "fx"
    rec = doc_record(fx, "x-one", "human", "human/x-one.txt",
                     "Read the config first and save the log. " * 6)
    del rec["side"]
    return write_raw(fx, base_manifest([rec]))


def setup_duplicate_id(root):
    fx = root / "fx"
    r1 = doc_record(fx, "dup", "human", "human/dup-a.txt",
                    "Read the config first and save the log. " * 6)
    r2 = doc_record(fx, "dup", "human", "human/dup-b.txt",
                    "Save the log first and read the config. " * 6)
    return write_raw(fx, base_manifest([r1, r2]))


def setup_empty_docs(root):
    fx = root / "fx"
    return write_raw(fx, base_manifest([]))


def setup_missing_docs(root):
    fx = root / "fx"
    obj = base_manifest([])
    obj.pop("docs")
    return write_raw(fx, obj)


def setup_relative_escape(root):
    fx = root / "fx"
    rec = doc_record(fx, "escape", "human", "../outside.txt",
                     "Outside the manifest directory. " * 6)
    return write_raw(fx, base_manifest([rec]))


def setup_absolute_escape(root):
    fx = root / "fx"
    outside = root / "abs-outside.txt"
    rec = doc_record(fx, "escape", "human", str(outside),
                     "Outside the manifest directory. " * 6)
    return write_raw(fx, base_manifest([rec]))


expect_reject("schema_version 2 rejected loudly",
              "unsupported schema_version", setup_bad_schema)
expect_reject("missing schema_version rejected loudly",
              "unsupported schema_version", setup_missing_schema)
expect_reject("unknown side rejected loudly",
              "invalid side", setup_bad_side)
expect_reject("missing side rejected loudly",
              "invalid side", setup_missing_side)
expect_reject("duplicate doc ids rejected loudly",
              "duplicate doc id", setup_duplicate_id)
expect_reject("empty docs array rejected loudly",
              "docs must be a non-empty array", setup_empty_docs)
expect_reject("missing docs array rejected loudly",
              "docs must be a non-empty array", setup_missing_docs)
expect_reject("relative path escaping manifest dir rejected loudly",
              "resolves outside the manifest directory", setup_relative_escape)
expect_reject("absolute path escaping manifest dir rejected loudly",
              "resolves outside the manifest directory", setup_absolute_escape)


# 4. fetch_fixture_pool --only validation + docstring
mod_fetch = load_module("fetch_fixture_pool_test", FETCH)

with tempfile.TemporaryDirectory() as td:
    fx = pathlib.Path(td) / "fx"
    r = run_fetch(["--fixtures-dir", str(fx), "--only", "bogus-one,bogus-two"])
    ck(r.returncode != 0 and "unknown --only" in r.stderr
       and "bogus-one" in r.stderr and "bogus-two" in r.stderr,
       "unknown --only ids rejected loudly, listing every unknown id",
       f"rc={r.returncode} stderr={r.stderr.strip()[:160]}")
    ck(not fx.exists(),
       "unknown --only rejection happens before the fixtures dir is created",
       f"exists={fx.exists()}")

try:
    mod_fetch.check_only_ids({s[0] for s in mod_fetch.SOURCES})
    known_ok = True
except SystemExit as exc:
    known_ok = False
    known_detail = str(exc)
else:
    known_detail = ""
ck(known_ok, "known --only ids still accepted (semantics unchanged)", known_detail)
ck("NASA" not in (mod_fetch.__doc__ or ""),
   "fetch docstring carries no stale NASA source mention")
ck(len(mod_fetch.SOURCES) == 38,
   "SOURCES carries the 38 documented human source ids",
   f"got {len(mod_fetch.SOURCES)}")


# 5. conservative reruns: matching sha skips network-free; mismatch aborts
with tempfile.TemporaryDirectory() as td:
    fx = pathlib.Path(td) / "fx"
    src_id = mod_fetch.SOURCES[0][0]
    rel = mod_fetch.doc_rel_path(src_id, "human").as_posix()
    rec = doc_record(fx, src_id, "human", rel,
                     "Existing human prose for the skip path. " * 6,
                     fetched="2001-01-01", source="https://example.invalid/old")
    write_manifest(fx, [rec])
    before_bytes = (fx / rel).read_bytes()
    called = []
    saved_fetch = mod_fetch.fetch
    saved_argv = sys.argv

    def boom(*args, **kwargs):
        called.append(args)
        raise AssertionError("network fetch called during sha-match skip")

    mod_fetch.fetch = boom
    sys.argv = ["fetch_fixture_pool.py", "--fixtures-dir", str(fx), "--only", src_id]
    out, err = io.StringIO(), io.StringIO()
    rc = None
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = mod_fetch.main()
    except SystemExit as exc:
        rc = exc.code
    finally:
        mod_fetch.fetch = saved_fetch
        sys.argv = saved_argv
    manifest = json.loads((fx / "manifest.json").read_text(encoding="utf-8"))
    doc = manifest["docs"][0] if manifest.get("docs") else {}
    ck(rc == 0 and not called and "skip (sha match)" in out.getvalue()
       and doc.get("fetched") == "2001-01-01"
       and (fx / rel).read_bytes() == before_bytes,
       "rerun with matching sha skips fetch (network-free), keeps prior record",
       f"rc={rc} out={out.getvalue().strip()[:120]} err={err.getvalue().strip()[:120]}")

with tempfile.TemporaryDirectory() as td:
    fx = pathlib.Path(td) / "fx"
    src_id = mod_fetch.SOURCES[0][0]
    rel = mod_fetch.doc_rel_path(src_id, "human").as_posix()
    rec = doc_record(fx, src_id, "human", rel,
                     "Original manifest text for mismatch. " * 6)
    write_manifest(fx, [rec])
    target = fx / rel
    target.write_bytes(b"changed user bytes\n")
    saved_bytes = target.read_bytes()
    r = run_fetch(["--fixtures-dir", str(fx), "--only", src_id])
    ck(r.returncode != 0 and "refusing to overwrite" in r.stderr
       and "Delete that file to force a refetch" in r.stderr
       and target.read_bytes() == saved_bytes,
       "rerun with mismatched sha aborts loudly and never overwrites",
       f"rc={r.returncode} stderr={r.stderr.strip()[:160]}")


# 6. synthetic date drift on byte-identical rerun
with tempfile.TemporaryDirectory() as td:
    fx = pathlib.Path(td) / "fx"
    syn = fx / "syn-ai"
    syn.mkdir(parents=True)
    p = syn / "syn-ai-01.txt"
    p.write_text("Synthetic AI register prose for date drift. " * 6, encoding="utf-8")
    data = p.read_bytes()
    old_rec = {
        "id": "syn-ai/syn-ai-01",
        "side": "ai",
        "path": "syn-ai/syn-ai-01.txt",
        "title": "synthetic AI-register variant syn-ai-01",
        "source": "synthetic, generated by agent build 2001-01-01",
        "license": "synthetic, repository-authored (no third-party text)",
        "fetched": "2001-01-01",
        "sha256": sha(data),
        "source_sha256": None,
        "words": len(data.decode("utf-8").split()),
        "extraction": "test",
    }
    write_manifest(fx, [old_rec])
    r = run_fetch(["--fixtures-dir", str(fx), "--syn-ai-only"])
    m = json.loads((fx / "manifest.json").read_text(encoding="utf-8"))
    d = m["docs"][0] if m.get("docs") else {}
    ck(r.returncode == 0 and d.get("fetched") == "2001-01-01"
       and d.get("source") == "synthetic, generated by agent build 2001-01-01",
       "synthetic byte-identical rerun keeps prior fetched and source date",
       f"rc={r.returncode} doc={d} stderr={r.stderr.strip()[:120]}")
    p.write_text("Changed synthetic AI register prose bytes. " * 6, encoding="utf-8")
    r2 = run_fetch(["--fixtures-dir", str(fx), "--syn-ai-only"])
    m2 = json.loads((fx / "manifest.json").read_text(encoding="utf-8"))
    d2 = m2["docs"][0] if m2.get("docs") else {}
    today = datetime.date.today().isoformat()
    ck(r2.returncode == 0 and d2.get("fetched") == today
       and d2.get("source") == "synthetic, generated by agent build " + today,
       "synthetic changed bytes get today's date in both fetched and source",
       f"rc={r2.returncode} doc={d2} stderr={r2.stderr.strip()[:120]}")


print(f"\nfixture pool contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
