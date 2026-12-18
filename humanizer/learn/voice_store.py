#!/usr/bin/env python3
"""voice_store.py: the one reference-store client of the humanizer plugin
(issue #172; the serverless Parquet + DuckDB design the owner approved on
2026-12-03, note .zcode/notes/storage-design-172.md).

One client, two backends:

- `files` (DEFAULT): today's behavior, byte-identical. The pool is the
  flat `<id>.txt` + `<id>.json` pairs under the VOICE_REFERENCE_DIR chain
  (the env key, then setup.json's reference_dir, then the learned dir).
  The document key is the sha256 over the LF-normalized in-memory text
  (the measured keying law of the design note, section 1: keys are never
  taken from file bytes). A re-put refreshes the vector in place
  (idempotent, the shipped law).
- `store`: canonical rows in four tables. pools(pool_id, notes);
  documents(doc_sha256 CHAR(64) PRIMARY KEY, pool_id, situation, words,
  source, stored_at, measure_set, text_body); measures(measure_id,
  measure_set, unit); battery_rows(doc_sha256, measure_set, measure_id,
  value, one row per document per measure, NULL = not measured). The
  full 64-character sha256 of the LF-normalized text is the document
  key; text_body is the LF-normalized text. One deviation from the
  note's Postgres rendering, documented: stored_at rides as the UTC ISO
  8601 TEXT stamp (the tz-aware TIMESTAMPTZ type needs the IANA
  time-zone database, which a machine without tzdata cannot assume; the
  text stamp sorts correctly and any engine reads it).

Storage layout. The canonical cross-machine copy is the Parquet mirror
at the store root: pools.parquet, documents.parquet, measures.parquet,
battery_rows.parquet (VOICE_STORE_DIR; default <reference-dir>/store; a
NAS mount is a documented placement). The query layer is ONE machine-
local DuckDB file, <learned-dir>/state/store.duckdb (moved by
VOICE_LEARNED_DIR); it never lives on a share read-write (note section
6: single-file databases corrupt under concurrent access on SMB/NFS
shares; the share holds only Parquet snapshots). The duckdb library
lazy-imports only when the store backend runs; an absent library is a
graceful skip with one install hint (the pdf_text.py pattern), and the
files behavior continues. A failed store write prints one line and
lands the record in the file pool (never silent, never lost).

Backend selection: the VOICE_STORE_BACKEND env key (`files` | `store`),
then the setup settings file (a `store` section with `backend`/`dir`,
or flat `store_backend`/`store_dir` fields), then the default `files`.
VOICE_STORE_DIR selects the store root the same way; an unknown backend
value reads files. The store CLI verbs below drive the store directly,
so the owner runs --import while the backend key still reads `files`,
then flips the key when the dual-read window is green.

Single-writer convention: one machine writes at a time. There is no
file locking; writes are rare and human-paced (setup, harvest, edits).
Two copies converge with --merge, a union on the full sha256 keys (the
documents are content-addressed); the same key on both sides resolves
to the newer stored_at stamp (last-writer vector refresh; OWNED
CONVENTION, owner confirms at mo-review). The mirror-staleness bound is
7 days (one config constant, STALE_DAYS; OWNED CONVENTION, owner
confirms at mo-review): a store command with an older mirror prints one
stale line; scan hooks never check freshness because they never touch
the store at all.

Zero-network law (note section 3): scan hooks NEVER import this module.
All store traffic lives in the learn/setup/harvest commands; the gate
reads only the derived local state and makes zero network calls.

Migration verbs (the phases of note section 5; nothing here deletes
data): --import walks the file pool read-only, normalizes CRLF,
recomputes the full keys from the normalized text, inserts the rows,
writes the Parquet mirror, and prints the counts plus the counted
verification (idempotent: a second import changes nothing; --remeasure
refreshes store rows from the stored text). --export DIR rebuilds a
file pool from the store rows (the rollback path; keys and texts
round-trip through the LF-normalized form; the exported id is the
established 16-hex prefix; never deletes). --merge union-merges the
canonical Parquet rows into the local query file. --verify counts:
documents in = documents out, every full key matches its text, every
measure row present or NULL. --status prints the backend, the store
root, the local query file, the document count, and the mirror
freshness age in plain words.

Dual-read (phase 3): with the store backend selected, a read answers
from the store; a document that only exists in the file pool falls back
to the file copy with one plain line per read. Writes go to the store
only; the file pool is never mutated by this module (the importer is
read-only; only --export writes pool files, into the target directory
it was given). Rebuilt store vectors carry the schema columns
(format version, measure set, situation, words, measures); the
harvest provenance block stays a file-pool detail and is not
reconstructed on export.

Privacy law: this module holds the user's own writing. Nothing from a
real pool enters the repo, the payload, CI, or a test. Standard library
only at module scope; the store library lazy-imports in the one store
branch. Exit codes: 0 = done; 2 = bad usage; 3 = nothing usable (one
plain line each).
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent          # humanizer/learn/
PLUGIN_DIR = HERE.parent                        # humanizer/

BACKENDS = ("files", "store")
DEFAULT_BACKEND = "files"
DEFAULT_POOL_ID = "main"
STORE_FORMAT_VERSION = 1
STALE_DAYS = 7                  # the mirror-staleness bound (OWNED CONVENTION)
MIRROR_TABLES = ("pools", "documents", "measures", "battery_rows")

DUCKDB_HINT = ("voice-store: the store backend needs the optional query "
               "library: pip install duckdb (it reads and writes Parquet "
               "natively); files behavior continues.")

# ---- the key laws -----------------------------------------------------------


def normalize_text(text):
    """The canonical in-memory form: CRLF and lone CR normalize to LF
    (what every reader of the pool sees through universal newlines)."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def doc_key(text):
    """The full 64-character sha256 over the LF-normalized text (the
    measured keying law: never from file bytes)."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def doc_id(text):
    """The established display id: the 16-hex prefix of the full key."""
    return doc_key(text)[:16]


# ---- resolution chains (the established env-knob style) ---------------------


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR overrides),
    the same contract as voice_setup.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def _settings():
    """The setup settings the /voice-setup command owns (read-only; a
    missing or unreadable file reads {})."""
    try:
        data = json.loads((learned_dir() / "state" / "setup.json")
                          .read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def reference_dir(ref_dir=None):
    """The reference-store root, resolved exactly like
    voice_setup.py reference_dir(): the explicit argument, then the
    VOICE_REFERENCE_DIR env key, then setup.json's reference_dir, then
    the learned dir."""
    if ref_dir:
        return Path(ref_dir)
    env = os.environ.get("VOICE_REFERENCE_DIR")
    if env:
        return Path(env)
    ref = _settings().get("reference_dir")
    if ref:
        return Path(ref)
    return learned_dir()


def backend_name():
    """`files` | `store`: the VOICE_STORE_BACKEND env key, then the
    setup settings (a `store` section's backend, then the flat
    store_backend field), then the default `files`. An unknown value
    reads files (fail-open)."""
    env = os.environ.get("VOICE_STORE_BACKEND")
    if env:
        return env if env in BACKENDS else DEFAULT_BACKEND
    data = _settings()
    sec = data.get("store")
    if isinstance(sec, dict) and sec.get("backend"):
        return str(sec["backend"]) if str(sec["backend"]) in BACKENDS \
            else DEFAULT_BACKEND
    flat = data.get("store_backend")
    if flat:
        return str(flat) if str(flat) in BACKENDS else DEFAULT_BACKEND
    return DEFAULT_BACKEND


def store_root(ref_dir=None):
    """The store root that holds the Parquet mirror: the VOICE_STORE_DIR
    env key, then the setup settings (a `store` section's dir, then the
    flat store_dir field), then <reference-dir>/store."""
    env = os.environ.get("VOICE_STORE_DIR")
    if env:
        return Path(env)
    data = _settings()
    sec = data.get("store")
    if isinstance(sec, dict) and sec.get("dir"):
        return Path(str(sec["dir"]))
    flat = data.get("store_dir")
    if flat:
        return Path(str(flat))
    return reference_dir(ref_dir) / "store"


def duckdb_path():
    """The machine-local query file: <learned-dir>/state/store.duckdb.
    Machine-local by construction; never under the store root (note
    section 6: the DuckDB file never lives on a share read-write)."""
    return learned_dir() / "state" / "store.duckdb"


# ---- lazy library loaders (the pdf_text.py pattern) --------------------------


def _duck():
    """The duckdb module, or None when the extra is absent or blocked
    (the ValueError case covers a deliberately blocked sys.modules
    entry, which the contract tests use)."""
    try:
        if importlib.util.find_spec("duckdb") is None:
            return None
    except (ValueError, ModuleNotFoundError):
        return None
    try:
        import duckdb
        return duckdb
    except Exception:
        return None


_BATTERY_MOD = None


def _battery():
    """The battery module (for the measure units), loaded once; None
    when it does not load (units ride as empty strings then)."""
    global _BATTERY_MOD
    if _BATTERY_MOD is None:
        path = HERE / "voice_battery.py"
        if not path.is_file():
            return None
        try:
            spec = importlib.util.spec_from_file_location(
                "voice_store_battery", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception:
            return None
        _BATTERY_MOD = mod
    return _BATTERY_MOD


def _measure_unit(mid):
    """The battery spec's own unit name for one measure id ("" when the
    battery does not load)."""
    mod = _battery()
    if mod is None:
        return ""
    row = (getattr(mod, "SPEC", {}) or {}).get(mid)
    return str(row[2]) if row and len(row) > 2 else ""


def _load_setup():
    """The voice_setup module (the --remeasure machinery: the battery and
    the shared pool context), or None when it does not load."""
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_store_setup", HERE / "voice_setup.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


# ---- the store layer (lazy duckdb; never touches the file pool) --------------

SCHEMA_SQL = (
    "CREATE TABLE IF NOT EXISTS pools (pool_id TEXT PRIMARY KEY, notes TEXT);",
    "CREATE TABLE IF NOT EXISTS documents (doc_sha256 CHAR(64) PRIMARY KEY, "
    "pool_id TEXT, situation TEXT, words INTEGER, source TEXT, "
    "stored_at TEXT, measure_set TEXT, text_body TEXT);",
    "CREATE TABLE IF NOT EXISTS measures (measure_id TEXT, measure_set TEXT, "
    "unit TEXT, PRIMARY KEY (measure_id, measure_set));",
    "CREATE TABLE IF NOT EXISTS battery_rows (doc_sha256 CHAR(64), "
    "measure_set TEXT, measure_id TEXT, value DOUBLE, "
    "PRIMARY KEY (doc_sha256, measure_set, measure_id));",
)


def _connect(write=False):
    """A duckdb connection to the local query file (schema ensured when
    write), or None when the library is absent or the file is absent on
    a read."""
    duck = _duck()
    if duck is None:
        return None
    path = duckdb_path()
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = duck.connect(str(path))
        for stmt in SCHEMA_SQL:
            db.execute(stmt)
        return db
    if not path.is_file():
        return None
    return duck.connect(str(path), read_only=True)


def _utcnow():
    """The UTC ISO 8601 stamp (one format everywhere, so stamps sort)."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _esc(path):
    return str(Path(path).as_posix()).replace("'", "''")


def _executemany(db, sql, rows):
    """One shared executemany with the empty-batch guard (issue #201):
    duckdb >= 1.5 raises InvalidInputException on an empty parameter list
    where older releases no-op'd, so every batch call site skips the call
    when there is nothing to write and both behaviors stay identical.
    Non-empty batches take the same executemany call as before."""
    if rows:
        db.executemany(sql, rows)


def _write_mirror(db, root):
    """The four Parquet files at the store root (the canonical
    cross-machine copy; deterministic row order, one write per store
    write, so the mirror is never staler than the last write)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for table in MIRROR_TABLES:
        target = _esc(root / (table + ".parquet"))
        db.execute("COPY (SELECT * FROM %s ORDER BY 1) TO '%s' "
                   "(FORMAT PARQUET)" % (table, target))


def _mirror_age_days(root):
    """The mirror's freshness age in days (the newest parquet mtime), or
    None when no mirror file exists."""
    root = Path(root)
    newest = None
    for table in MIRROR_TABLES:
        p = root / (table + ".parquet")
        if p.is_file():
            t = p.stat().st_mtime
            newest = t if newest is None else max(newest, t)
    if newest is None:
        return None
    return max(0.0, (time.time() - newest) / 86400.0)


def _stale_line(root):
    """The one stale line for a store command (None while the mirror is
    fresh or absent)."""
    age = _mirror_age_days(root)
    if age is None or age <= STALE_DAYS:
        return None
    return ("voice-store: the Parquet mirror is stale (built %.0f days "
            "ago; the freshness bound is %d days); it refreshes on the "
            "next store write." % (age, STALE_DAYS))


def _vector_rows(vector):
    """The measures dict of one vector as {mid: value}, NULL for absent
    or non-numeric values."""
    mrow = vector.get("measures")
    mrow = mrow if isinstance(mrow, dict) else {}
    vals = {}
    for mid, v in mrow.items():
        vals[str(mid)] = float(v) if isinstance(v, (int, float)) else None
    return vals


def _store_put(text, vector, stored_at=None, source=None):
    """One document into the local query file + the mirror. Idempotent
    by the full key: a re-put refreshes the row in place (a new
    stored_at stamp, the vector columns rewritten). The battery-row
    universe covers the vector's own keys plus every measure row
    already recorded for the measure set (one row per document per
    measure, NULL = not measured). Returns the full key; raises on a
    store failure (the caller prints one line and falls back to the
    files record)."""
    duck = _duck()
    if duck is None:
        return None
    key = doc_key(text)
    body = normalize_text(text)
    stamp = stored_at or _utcnow()
    prov = vector.get("provenance")
    prov = prov if isinstance(prov, dict) else {}
    src = source or prov.get("source") or "setup"
    ms = str(vector.get("measure_set") or "")
    words = int(vector.get("words") or 0)
    situation = vector.get("situation")
    if situation == "":
        situation = None
    vals = _vector_rows(vector)
    db = _connect(write=True)
    if db is None:
        return None
    try:
        have = set(vals)
        for (mid,) in db.execute(
                "SELECT measure_id FROM measures WHERE measure_set = ?",
                [ms]).fetchall():
            have.add(mid)
        rows = [(key, ms, mid, vals.get(mid)) for mid in sorted(have)]
        db.execute("BEGIN TRANSACTION")
        db.execute("INSERT OR REPLACE INTO documents VALUES "
                   "(?, ?, ?, ?, ?, ?, ?, ?)",
                   [key, DEFAULT_POOL_ID, situation, words, src, stamp,
                    ms, body])
        db.execute("INSERT OR REPLACE INTO pools VALUES (?, NULL)",
                   [DEFAULT_POOL_ID])
        for mid in sorted(have):
            db.execute("INSERT OR REPLACE INTO measures VALUES (?, ?, ?)",
                       [mid, ms, _measure_unit(mid)])
        db.execute("DELETE FROM battery_rows "
                   "WHERE doc_sha256 = ? AND measure_set = ?", [key, ms])
        _executemany(db, "INSERT INTO battery_rows VALUES (?, ?, ?, ?)", rows)
        db.execute("COMMIT")
        _write_mirror(db, store_root())
    finally:
        db.close()
    return key


def _store_read_all():
    """All store records, sorted by the full key: [(text, vector)]. The
    rebuilt vector carries the schema columns (format version, measure
    set, situation, words, measures)."""
    db = _connect(write=False)
    if db is None:
        return []
    try:
        docs = db.execute(
            "SELECT doc_sha256, situation, words, source, measure_set, "
            "text_body FROM documents ORDER BY doc_sha256").fetchall()
        brows = db.execute(
            "SELECT doc_sha256, measure_set, measure_id, value "
            "FROM battery_rows").fetchall()
    finally:
        db.close()
    battery = {}
    for k, ms, mid, v in brows:
        battery.setdefault((k, ms), {})[mid] = v
    out = []
    for k, situation, words, src, ms, body in docs:
        mrow = battery.get((k, ms), {})
        vector = {"format_version": STORE_FORMAT_VERSION,
                  "measure_set": ms,
                  "situation": situation,
                  "words": int(words or 0),
                  "measures": {mid: mrow[mid] for mid in sorted(mrow)}}
        out.append((body, vector))
    return out


def _store_ids():
    """The full document keys in the local query file (empty when the
    file is absent)."""
    db = _connect(write=False)
    if db is None:
        return set()
    try:
        rows = db.execute("SELECT doc_sha256 FROM documents").fetchall()
    finally:
        db.close()
    return {k for (k,) in rows}


# ---- the files layer (byte-identical to the shipped pool laws) ---------------


def _pool_write(pool, text, vector):
    """The two files of one record under a pool directory (the develop
    law: write_text with the default newline handling, the JSON payload
    with indent 2, sorted keys, one trailing newline)."""
    pool = Path(pool)
    pool.mkdir(parents=True, exist_ok=True)
    wid = doc_id(text)
    (pool / (wid + ".txt")).write_text(normalize_text(text), encoding="utf-8")
    payload = json.dumps(vector, indent=2, sort_keys=True) + "\n"
    (pool / (wid + ".json")).write_text(payload, encoding="utf-8")
    return doc_key(text)


def _files_records(pool, create):
    """The file-pool records, sorted by id: [(text, vector)]. create
    mirrors the shipped pool_dir() behavior (the files read path creates
    the pool directory; the store fallback read never does)."""
    pool = Path(pool)
    if create:
        pool.mkdir(parents=True, exist_ok=True)
    out = []
    if not pool.is_dir():
        return out
    for j in sorted(pool.glob("*.json")):
        t = j.with_suffix(".txt")
        if not t.is_file():
            continue
        try:
            vector = json.loads(j.read_text(encoding="utf-8"))
            text = t.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if isinstance(vector, dict):
            out.append((text, vector))
    return out


def _files_ids(ref_dir):
    """The 16-hex ids present as .txt files (the duplicate-check truth
    of the files backend)."""
    pool = reference_dir(ref_dir) / "pool"
    if not pool.is_dir():
        return set()
    return {p.stem for p in pool.glob("*.txt")}


def _files_has(text, ref_dir):
    """The <id>.txt presence check (no directory creation; the same
    decision the shipped call sites made)."""
    return (reference_dir(ref_dir) / "pool" / (doc_id(text) + ".txt")) \
        .is_file()


# ---- the one client (backend-dispatching API) ---------------------------------


def put(text, vector, ref_dir=None, stored_at=None, source=None):
    """One document into the selected backend. The full key is computed
    from the LF-normalized text; a re-put refreshes the record in place
    (idempotent). The files backend writes the same two files byte for
    byte as the shipped pool_store; the store backend upserts the rows
    and refreshes the mirror (a failed store write prints one line and
    lands the record in the file pool)."""
    if backend_name() != "store":
        return _pool_write(reference_dir(ref_dir) / "pool", text, vector)
    if _duck() is None:
        print(DUCKDB_HINT)
        return _pool_write(reference_dir(ref_dir) / "pool", text, vector)
    try:
        return _store_put(text, vector, stored_at=stored_at, source=source)
    except Exception as e:
        print("voice-store: the store write failed (%s); the record "
              "landed in the file pool." % (repr(e)[:100],))
        return _pool_write(reference_dir(ref_dir) / "pool", text, vector)


def read_all(ref_dir=None):
    """All pool records, sorted by key: [(text, vector)]. files backend:
    today's read. store backend: the store answers; a document only in
    the file pool falls back with one plain line per read (dual-read);
    an absent library or an unreadable local store serves the file pool
    with one line."""
    if backend_name() != "store":
        return _files_records(reference_dir(ref_dir) / "pool", create=True)
    if _duck() is None:
        print(DUCKDB_HINT)
        return _files_records(reference_dir(ref_dir) / "pool", create=False)
    try:
        records = _store_read_all()
    except Exception as e:
        print("voice-store: the local store did not read (%s); the file "
              "pool answers." % (repr(e)[:80],))
        return _files_records(reference_dir(ref_dir) / "pool", create=False)
    have = {doc_key(x) for x, _v in records}
    extras = [(t, v) for t, v in _files_records(
        reference_dir(ref_dir) / "pool", create=False)
        if doc_key(t) not in have]
    if extras and not records:
        print("voice-store: the store is empty; %d document(s) served "
              "from the file pool (run --import)." % len(extras))
    elif extras:
        print("voice-store: %d document(s) served from the file pool "
              "(not in the store yet; dual-read)." % len(extras))
    combined = records + extras
    combined.sort(key=lambda pair: doc_key(pair[0]))
    return combined


def has_text(text, ref_dir=None):
    """Is this document's key already stored? files backend: the
    <id>.txt presence check; store backend: the documents table (the
    file pool answers when the library is absent)."""
    if backend_name() != "store":
        return _files_has(text, ref_dir)
    if _duck() is None:
        return _files_has(text, ref_dir)
    try:
        db = _connect(write=False)
        if db is None:
            return False
        try:
            row = db.execute(
                "SELECT 1 FROM documents WHERE doc_sha256 = ?",
                [doc_key(text)]).fetchone()
        finally:
            db.close()
        return row is not None
    except Exception:
        return _files_has(text, ref_dir)


def known_ids(ref_dir=None):
    """The 16-hex ids the selected backend holds (files: the .txt
    stems; store: the document keys' prefixes; the file pool answers
    when the library is absent). One call per run feeds the cheap
    duplicate pre-filter."""
    if backend_name() != "store":
        return _files_ids(ref_dir)
    if _duck() is None:
        return _files_ids(ref_dir)
    try:
        return {k[:16] for k in _store_ids()}
    except Exception:
        return _files_ids(ref_dir)


# ---- the migration verbs (CLI; they drive the store directly) ------------------


def import_pool(ref_dir=None, remeasure=False):
    """Phase 2: walk the file pool read-only, insert the rows, write the
    mirror, print the counts + the counted verification. Idempotent: a
    second import changes nothing. --remeasure first refreshes the
    store rows from the stored text (the battery machinery of
    voice_setup.py loaded as a library; the file pool is never
    written)."""
    if _duck() is None:
        print(DUCKDB_HINT)
        return 3
    pool = reference_dir(ref_dir) / "pool"
    records = _files_records(pool, create=False)
    if not records:
        print("voice-store: no usable file pool at %s (nothing to "
              "import); store samples with /voice-setup." % pool)
        return 3
    existing = set()
    try:
        existing = _store_ids()
    except Exception:
        existing = set()
    added = skipped = 0
    for text, vector in records:
        if doc_key(text) in existing:
            skipped += 1
            continue
        _store_put(text, vector)
        added += 1
    if remeasure:
        code = _remeasure_store()
        if code:
            return code
    if not added and not remeasure:
        print("voice-store: imported 0 document(s) (0 new, %d already "
              "present); nothing changed." % skipped)
        return 0
    print("voice-store: imported %d document(s) (%d new, %d already "
          "present)." % (added + skipped, added, skipped))
    return _print_verify(ref_dir=ref_dir)


def _remeasure_store():
    """Refresh every stale store row from its stored text (the
    pool_refresh law: a stale measure set, or rows the current battery
    carries that the vector lacks, recompute through the shared pool
    context). Writes the store only; the file pool stays untouched."""
    vs = _load_setup()
    if vs is None:
        print("voice-store: --remeasure needs learn/voice_setup.py (the "
              "battery machinery); it did not load.")
        return 3
    records = _store_read_all()
    if not records:
        print("voice-store: remeasured 0 of 0 document(s) (the store is "
              "empty).")
        return 0
    srcs = {}
    db = _connect(write=False)
    if db is not None:
        try:
            srcs = {k: (src or "setup") for k, src in db.execute(
                "SELECT doc_sha256, source FROM documents").fetchall()}
        finally:
            db.close()
    texts = [t for t, _v in records]
    try:
        ref1, window = vs.pool_context(texts)
    except Exception as e:
        print("voice-store: the pool context did not compute (%s); "
              "nothing remeasured." % (repr(e)[:80],))
        return 3
    refreshed = 0
    for text, vector in records:
        mrow = vector.get("measures") or {}
        missing = [mid for mid in vs.vb.ALL_IDS if mid not in mrow]
        stale = vector.get("measure_set") != vs.MEASURE_SET
        if not missing and not stale:
            continue
        acc = vs.vb.scan(text, phrases=True, tri=False)
        row = vs.vb.values(acc, ref=ref1, window=window)
        new_vector = {"format_version": STORE_FORMAT_VERSION,
                      "measure_set": vs.MEASURE_SET,
                      "situation": vector.get("situation"),
                      "words": acc["n"],
                      "measures": row}
        _store_put(text, new_vector, source=srcs.get(doc_key(text)))
        refreshed += 1
    print("voice-store: remeasured %d of %d document(s) from stored "
          "text (measure set %s)." % (refreshed, len(records),
                                      vs.MEASURE_SET))
    return 0


def _read_side(db, from_mirror, root):
    """One side's rows (local tables or the Parquet mirror) as
    (documents, battery_rows, measures, pools) row tuples."""
    if from_mirror:
        docs = brows = meas = pools = []
        for table, sink in (("documents", "d"), ("battery_rows", "b"),
                            ("measures", "m"), ("pools", "p")):
            p = Path(root) / (table + ".parquet")
            if not p.is_file():
                continue
            rows = db.execute(
                "SELECT * FROM read_parquet('%s')" % _esc(p)).fetchall()
            if sink == "d":
                docs = rows
            elif sink == "b":
                brows = rows
            elif sink == "m":
                meas = rows
            else:
                pools = rows
        return docs, brows, meas, pools
    docs = db.execute("SELECT doc_sha256, pool_id, situation, words, "
                      "source, stored_at, measure_set, text_body "
                      "FROM documents").fetchall()
    brows = db.execute("SELECT doc_sha256, measure_set, measure_id, value "
                       "FROM battery_rows").fetchall()
    meas = db.execute("SELECT measure_id, measure_set, unit "
                      "FROM measures").fetchall()
    pools = db.execute("SELECT pool_id, notes FROM pools").fetchall()
    return docs, brows, meas, pools


def merge(ref_dir=None):
    """Union-merge the canonical Parquet mirror into the local query
    file: set union on the full keys; the same key on both sides
    resolves to the newer stored_at stamp (equal stamps keep the local
    row); the winner's battery rows ride along; measures and pools
    union. One plain count line."""
    if _duck() is None:
        print(DUCKDB_HINT)
        return 3
    root = store_root(ref_dir)
    local = duckdb_path()
    mirror = root / "documents.parquet"
    if not local.is_file() and not mirror.is_file():
        print("voice-store: nothing to merge (no local store and no "
              "Parquet mirror).")
        return 3
    stale = _stale_line(root)
    if stale:
        print(stale)
    db = _connect(write=True)
    if db is None:
        print(DUCKDB_HINT)
        return 3
    try:
        ld, lb, lm, lp = _read_side(db, False, root)
        md, mb, mm, mp = _read_side(db, True, root)
        local_docs = {r[0]: r for r in ld}
        mirror_docs = {r[0]: r for r in md}
        kept = taken = added = 0
        winner = {}
        for k, row in local_docs.items():
            winner[k] = "local"
            if k in mirror_docs:
                if str(mirror_docs[k][5] or "") > str(row[5] or ""):
                    winner[k] = "mirror"
                    taken += 1
                else:
                    kept += 1
            else:
                kept += 1
        for k in mirror_docs:
            if k not in winner:
                winner[k] = "mirror"
                added += 1
        merged_docs = []
        for k in sorted(set(local_docs) | set(mirror_docs)):
            merged_docs.append(mirror_docs[k] if winner[k] == "mirror"
                               else local_docs[k])
        local_brows = {}
        for r in lb:
            local_brows[(r[0], r[1], r[2])] = r[3]
        mirror_brows = {}
        for r in mb:
            mirror_brows[(r[0], r[1], r[2])] = r[3]
        merged_brows = []
        for k in sorted(set(local_brows) | set(mirror_brows)):
            side = winner.get(k[0], "mirror")
            src = mirror_brows if side == "mirror" else local_brows
            if k in src:
                merged_brows.append((k[0], k[1], k[2], src[k]))
            else:
                other = local_brows if side == "mirror" else mirror_brows
                if k in other:
                    merged_brows.append((k[0], k[1], k[2], other[k]))
        merged_meas = sorted(set(lm) | set(mm))
        merged_pools = sorted(set(lp) | set(mp))
        db.execute("BEGIN TRANSACTION")
        db.execute("DELETE FROM pools")
        db.execute("DELETE FROM documents")
        db.execute("DELETE FROM measures")
        db.execute("DELETE FROM battery_rows")
        _executemany(db, "INSERT INTO documents VALUES "
                         "(?, ?, ?, ?, ?, ?, ?, ?)", merged_docs)
        _executemany(db, "INSERT INTO battery_rows VALUES (?, ?, ?, ?)",
                     merged_brows)
        _executemany(db, "INSERT INTO measures VALUES (?, ?, ?)", merged_meas)
        _executemany(db, "INSERT INTO pools VALUES (?, ?)", merged_pools)
        db.execute("COMMIT")
        _write_mirror(db, root)
    finally:
        db.close()
    total = kept + taken + added
    print("voice-store: merged %d document(s) into the local store "
          "(%d kept local, %d taken from the mirror (newer stamp), "
          "%d added from the mirror)." % (total, kept, taken, added))
    return 0


def _verify_rows(docs, brows, meas):
    """The counted verification over raw rows: documents in = out, every
    full key matches its LF-normalized text, every measure row present
    or NULL. Returns (ok, lines)."""
    n = len(docs)
    keys_ok = 0
    slots = 0
    present = 0
    brows_by_key = {}
    for k, ms, mid, v in brows:
        brows_by_key.setdefault(k, set()).add(mid)
    meas_by_set = {}
    for mid, ms, _unit in meas:
        meas_by_set.setdefault(ms, set()).add(mid)
    for row in docs:
        key, _pool, _sit, _words, _src, _stamp, ms, body = row
        if doc_key(body) == key:
            keys_ok += 1
        want = meas_by_set.get(ms, set())
        got = brows_by_key.get(key, set())
        slots += len(want)
        present += len(got & want)
    ok = (keys_ok == n) and (present == slots)
    lines = ["voice-store verify: %d document(s) checked" % n,
             "keys: %d of %d full keys match the LF-normalized text"
             % (keys_ok, n),
             "measure rows: %d of %d row slots present or NULL"
             % (present, slots),
             "result: %s" % ("ok" if ok else "NOT ok")]
    return ok, lines


def _store_verify_rows():
    """The raw rows for verification: local tables first, the mirror as
    the fallback copy. Returns (rows, from_mirror) or (None, _)."""
    if duckdb_path().is_file():
        db = _connect(write=False)
        if db is not None:
            try:
                return _read_side(db, False, store_root()), False
            except Exception:
                pass
    root = store_root()
    if (root / "documents.parquet").is_file():
        db = _connect(write=False)
        if db is not None:
            try:
                return _read_side(db, True, root), True
            except Exception:
                return None, True
    return None, False


def verify_store(ref_dir=None):
    """The counted verification (plain words). Exit 0 clean, 3 on any
    mismatch or on nothing usable."""
    if _duck() is None:
        print(DUCKDB_HINT)
        return 3
    try:
        sides, from_mirror = _store_verify_rows()
    except Exception as e:
        print("voice-store: the store did not read (%s)." % (repr(e)[:80],))
        return 3
    if sides is None:
        print("voice-store: nothing to verify (no local store and no "
              "Parquet mirror).")
        return 3
    docs, brows, meas, _pools = sides
    ok, lines = _verify_rows(docs, brows, meas)
    if from_mirror:
        lines[0] += " (the Parquet mirror)"
    for line in lines:
        print(line)
    return 0 if ok else 3


def _print_verify(ref_dir=None):
    """The counted verification after an import (the counts print in
    plain words; the import's exit code rides the result)."""
    db = _connect(write=False)
    if db is None:
        print("voice-store: the local store did not open for "
              "verification.")
        return 3
    try:
        docs, brows, meas, _pools = _read_side(db, False,
                                               store_root(ref_dir))
    finally:
        db.close()
    ok, lines = _verify_rows(docs, brows, meas)
    for line in lines:
        print(line)
    return 0 if ok else 3


def export_pool(target, ref_dir=None):
    """Phase 4 rollback: rebuild a file pool from the store rows into
    <target>/pool (the 16-hex ids; keys and texts round-trip through
    the LF-normalized form). Never deletes anything."""
    if _duck() is None:
        print(DUCKDB_HINT)
        return 3
    records = None
    origin = None
    if duckdb_path().is_file():
        try:
            records = _store_read_all()
            origin = "the local store"
        except Exception:
            records = []
    if not records:
        root = store_root(ref_dir)
        if (root / "documents.parquet").is_file():
            db = _connect(write=False)
            if db is None:
                print(DUCKDB_HINT)
                return 3
            try:
                docs, brows, meas, _pools = _read_side(db, True, root)
            finally:
                db.close()
            records = _rows_to_records(docs, brows)
            origin = "the Parquet mirror"
    if not records:
        print("voice-store: nothing to export (no local store and no "
              "Parquet mirror).")
        return 3
    pool = Path(str(target)).expanduser() / "pool"
    pool.mkdir(parents=True, exist_ok=True)
    for text, vector in records:
        _pool_write(pool, text, vector)
    print("voice-store: exported %d document(s) to %s (from %s)."
          % (len(records), pool, origin))
    return 0


def _rows_to_records(docs, brows):
    """Vector rebuild from raw mirror rows (the same shape the local
    read builds)."""
    battery = {}
    for k, ms, mid, v in brows:
        battery.setdefault((k, ms), {})[mid] = v
    out = []
    for k, _pool, situation, words, _src, _stamp, ms, body in docs:
        mrow = battery.get((k, ms), {})
        vector = {"format_version": STORE_FORMAT_VERSION,
                  "measure_set": ms,
                  "situation": situation,
                  "words": int(words or 0),
                  "measures": {mid: mrow[mid] for mid in sorted(mrow)}}
        out.append((body, vector))
    return out


def status(ref_dir=None):
    """The plain-words status: backend, store root, local query file,
    document count, mirror freshness age."""
    root = store_root(ref_dir)
    lines = ["voice-store status:",
             "backend: %s" % backend_name(),
             "store root: %s" % root,
             "local query file: %s" % duckdb_path()]
    n = 0
    try:
        n = len(_store_read_all())
    except Exception:
        n = 0
    lines.append("documents: %d" % n)
    age = _mirror_age_days(root)
    if age is None:
        lines.append("mirror: absent")
    elif age > STALE_DAYS:
        lines.append("mirror: stale (built %.0f days ago; the bound is "
                     "%d days)" % (age, STALE_DAYS))
    elif age < 1.0:
        lines.append("mirror: fresh (built less than a day ago)")
    else:
        lines.append("mirror: fresh (built %.0f day(s) ago)" % age)
    for line in lines:
        print(line)
    return 0


# ---- the CLI --------------------------------------------------------------------


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="voice_store.py",
        description="The one reference-store client: the files default "
                    "(byte-identical flat pool) and the store backend "
                    "(canonical Parquet mirror + one machine-local DuckDB "
                    "query file), with the migration verbs.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--import", dest="do_import", action="store_true",
                       help="walk the file pool read-only and import the "
                            "rows into the store (idempotent; --remeasure "
                            "refreshes the store rows from the stored text)")
    group.add_argument("--export", dest="do_export", metavar="DIR",
                       default=None,
                       help="rebuild a file pool from the store rows into "
                            "DIR/pool (the rollback path; never deletes)")
    group.add_argument("--merge", dest="do_merge", action="store_true",
                       help="union-merge the canonical Parquet mirror into "
                            "the local query file (newer stored_at wins)")
    group.add_argument("--verify", dest="do_verify", action="store_true",
                       help="counted verification: keys match, measure "
                            "rows present or NULL")
    group.add_argument("--status", dest="do_status", action="store_true",
                       help="backend, store root, local query file, "
                            "document count, mirror freshness age")
    parser.add_argument("--remeasure", action="store_true",
                        help="with --import: refresh the store rows from "
                             "the stored text (measure-set refresh)")
    args = parser.parse_args(argv)
    if args.remeasure and not args.do_import:
        print("usage: --remeasure rides --import (it refreshes the "
              "imported store rows)", file=sys.stderr)
        return 2
    if not (args.do_import or args.do_export or args.do_merge
            or args.do_verify or args.do_status):
        print("usage: pick one verb: --import | --export DIR | --merge | "
              "--verify | --status", file=sys.stderr)
        return 2
    if args.do_status:
        return status()
    if args.do_import:
        return import_pool(remeasure=args.remeasure)
    if args.do_export:
        return export_pool(args.do_export)
    if args.do_merge:
        return merge()
    return verify_store()


if __name__ == "__main__":
    sys.exit(main())
