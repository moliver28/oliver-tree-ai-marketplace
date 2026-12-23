#!/usr/bin/env python3
"""voice_retrieval.py: the /voice passage-level retrieval tool (issue #173,
wave 3, item 3).

The reference pool stores one per-document vector beside each document
text (voice_setup.py). This module adds the passage grain: the pool's
documents are split into chunks (paragraph grain, the repair_rank.py
paragraph split - maximal runs of non-blank lines), every chunk is
measured once with the battery (learn/voice_battery.py, the report
surface's library), and one JSON row per chunk lands in the chunk cache
beside the pool:

    <reference-dir>/retrieval/chunks.jsonl

The cache is one JSON row per line. Each row carries the provenance:
the chunk's sha256 key, the source document id, the situation tag when
the pool vector carries one, the battery measures dict, the measured-on
UTC date (RFC 3339 full-date), and the format version. Measured-once
law: a row whose sha256 key exists is recomputed ONLY by the explicit
`--index --remeasure` flag (the harvest row-recompute pattern); a plain
`--index` keeps every existing row byte for byte and adds only the
missing keys' rows, in canonical (document id, paragraph) order, so the
same pool indexes to a byte-identical cache. An unreadable cache is
rebuilt from scratch (the corrupt file is replaced; one plain note says
so). Rows for pool documents that later vanish do not survive a build:
the cache mirrors the current pool, which is what makes it
deterministic.

Privacy law: the cache stores sha256 keys + measures, NEVER text. The
chunk text already lives in the pool's own store; the cache adds no
text. Chunk text is quoted to stdout only at query time, recovered
read-only from the pool store by re-splitting the document text and
matching the sha256 key; nothing from a real pool enters the repo, the
payload, CI, or a test.

Modes:
  --index          build the chunk cache beside the pool (measured-once;
                   `--remeasure` recomputes existing rows). One mode line
                   prints the count.
  --query TEXT|FILE
                   k-nearest retrieval: battery-measure the query at the
                   same paragraph grain, score it against the chunk rows,
                   and print the top K (= 3) chunk texts with their
                   document id, situation tag, and score, in plain words.

Scoring (the brief's pair-scoring z shape, mean absolute z over the
shared rows with band sd > 0; lower = closer):
  - The band is the pool's own derived band over the chunk rows (the
    voice_brief.band_from_pool shape: per-measure mean and sample sd,
    only rows with two or more finite values and sd > 0).
  - The CLI query scores each (query chunk, chunk row) pair by the mean
    absolute difference of the two z scores over the shared scoreable
    rows; each chunk row takes its nearest query chunk. Ties break by
    document id, then key, ascending.
  - The brief's third section (voice_brief.py, the library path) scores
    each chunk row against the brief's own applied band with the exact
    pair_score shape (mean |z| against the band center).
  - The vector is honest about its thinness: the battery's own measure
    minimums leave a paragraph-grain chunk the rows the battery can
    measure at that length (the diversity rows L2-4 and L10-13, the
    moving-window TTR, plus any punctuation row the chunk carries at
    the battery's own count floor). Chunks and queries under about 100
    words carry no scoreable row; the fail-open lines answer them.

Fail-open everywhere: an absent or empty pool answers one plain line
(exit 3); no scoreable chunks answer one plain line (exit 3); a query
against an absent cache rebuilds it once with a note (the library path
never writes: it answers nothing scoreable and the caller prints its
one skip line). No crash paths.

Zero model, zero network. The gate path is untouched by construction:
gate.py, voice_check.py, and voice_tells.py never read this module.

Exit codes: 0 = the index built or the passages printed; 2 = usage (no
mode flag, both mode flags, an unreadable --query file, empty query
text); 3 = nothing usable (empty pool, no scoreable chunks; one plain
line).

Stdlib only (argparse, hashlib, importlib.util, json, math, os, sys,
time, pathlib). The U+2014 character is banned in this repository's
output; this module is ASCII.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <plugin>/learn/
PLUGIN_DIR = HERE.parent                        # <plugin>/

FORMAT_VERSION = 1
K = 3                                           # the fixed small top-k
QUOTE_WORDS = 80                                # the quoted passage bound
RETRIEVAL_REL = ("retrieval", "chunks.jsonl")   # beside the reference dir

NO_POOL = ("voice-retrieval: no usable reference pool (nothing to index or "
           "query); store samples with /voice-setup.")
NO_CHUNKS = ("voice-retrieval: no scoreable chunk rows; store longer samples "
             "or run --index.")
NO_QUERY_SCORE = ("voice-retrieval: the query carries no scoreable battery "
                  "rows; nothing to rank.")
NO_BATTERY = ("voice-retrieval: the battery did not measure the pool chunks; "
              "nothing indexed.")

REBUILT_NOTE = "note: no readable chunk cache; built it beside the pool once."


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR overrides),
    the same contract as voice_brief.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def reference_dir():
    """The private reference store, resolved in the order voice_setup.py
    documents: the VOICE_REFERENCE_DIR environment variable, then
    setup.json's reference_dir, then the learned dir. Read-only here:
    only --index creates anything (the retrieval dir beside the pool)."""
    env = os.environ.get("VOICE_REFERENCE_DIR")
    if env:
        return Path(env)
    settings = learned_dir() / "state" / "setup.json"
    try:
        data = json.loads(settings.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    ref = data.get("reference_dir") if isinstance(data, dict) else None
    if ref:
        return Path(ref)
    return learned_dir()


def pool_read(ref_dir=None):
    """All pool records, sorted by document id: [(doc_id, text, vector)].
    Read-only mirror of the voice_brief.pool_read read (no mkdir; a
    record without its text side, or with an unreadable side, skips)."""
    d = (ref_dir or reference_dir()) / "pool"
    out = []
    if not d.is_dir():
        return out
    for j in sorted(d.glob("*.json")):
        t = j.with_suffix(".txt")
        if not t.is_file():
            continue
        try:
            vector = json.loads(j.read_text(encoding="utf-8"))
            text = t.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if isinstance(vector, dict):
            out.append((j.stem, text, vector))
    return out


def split_paragraphs(text):
    """The chunk grain: maximal runs of non-blank lines (the
    repair_rank.py paragraph split), one chunk text per run, in order."""
    runs, cur = [], []
    for ln in text.split("\n"):
        if ln.strip():
            cur.append(ln)
        elif cur:
            runs.append("\n".join(cur))
            cur = []
    if cur:
        runs.append("\n".join(cur))
    return runs


_battery_mod = None


def battery_module():
    """The battery library (learn/voice_battery.py), loaded once,
    fail-open None (the caller then answers one plain line)."""
    global _battery_mod
    if _battery_mod is not None:
        return _battery_mod
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_retrieval_battery", PLUGIN_DIR / "learn" / "voice_battery.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _battery_mod = mod
    except Exception:
        return None
    return _battery_mod


def measure_chunk(text):
    """One battery-measured vector row body for one chunk text:
    the measures dict (a below-minimum row reads None, the battery's own
    convention), or None when the battery did not load."""
    mod = battery_module()
    if mod is None:
        return None
    try:
        acc = mod.scan(text)
        return mod.values(acc)
    except Exception:
        return None


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) \
        and math.isfinite(float(x))


def cache_path(ref_dir=None):
    """The chunk cache path: <reference-dir>/retrieval/chunks.jsonl."""
    p = (ref_dir or reference_dir())
    for part in RETRIEVAL_REL:
        p = p / part
    return p


def load_index(ref_dir=None):
    """The chunk rows from the cache, in file order, or None (absent,
    unreadable, or not valid JSONL; fail-open). Read-only: this function
    never writes (the brief's library path stays stateless)."""
    p = cache_path(ref_dir)
    if not p.is_file():
        return None
    rows = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if isinstance(row, dict) and isinstance(row.get("key"), str):
                rows.append(row)
    except Exception:
        return None
    return rows or None


def band_from_rows(rows):
    """The pool's own derived band over the chunk rows (the
    voice_brief.band_from_pool shape: per-measure mean and sample sd,
    min and max; only rows with two or more finite values and sd > 0).
    None when nothing scoreable remains."""
    cols = {}
    for row in rows:
        measures = row.get("measures")
        if not isinstance(measures, dict):
            continue
        for mid, val in measures.items():
            if _finite(val):
                cols.setdefault(mid, []).append(float(val))
    out = {}
    for mid, col in cols.items():
        if len(col) < 2:
            continue
        mean = sum(col) / len(col)
        sd = math.sqrt(sum((x - mean) ** 2 for x in col) / (len(col) - 1))
        if sd > 0:
            out[mid] = {"mean": mean, "sd": sd, "min": min(col), "max": max(col)}
    return out or None


def row_score(measures, band):
    """The brief's pair_score shape: the mean absolute z against the band
    center over the rows the vector and the band share with band sd > 0.
    None when nothing scoreable is shared."""
    if not isinstance(measures, dict):
        return None
    total, rows = 0.0, 0
    for mid, st in band.items():
        if not isinstance(st, dict):
            continue
        mean, sd = st.get("mean"), st.get("sd")
        if not (_finite(mean) and _finite(sd)) or float(sd) <= 0:
            continue
        val = measures.get(mid)
        if not _finite(val):
            continue
        total += abs(float(val) - float(mean)) / float(sd)
        rows += 1
    return total / rows if rows else None


def pair_distance(q_measures, c_measures, band):
    """The query-side distance for one (query chunk, chunk row) pair: the
    mean absolute difference of the two z scores over the shared rows
    with band sd > 0 (the pair-scoring shape applied pairwise). None when
    nothing scoreable is shared."""
    if not isinstance(q_measures, dict) or not isinstance(c_measures, dict):
        return None
    total, n = 0.0, 0
    for mid, st in band.items():
        if not isinstance(st, dict):
            continue
        mean, sd = st.get("mean"), st.get("sd")
        if not (_finite(mean) and _finite(sd)) or float(sd) <= 0:
            continue
        qv, cv = q_measures.get(mid), c_measures.get(mid)
        if not (_finite(qv) and _finite(cv)):
            continue
        zq = (float(qv) - float(mean)) / float(sd)
        zc = (float(cv) - float(mean)) / float(sd)
        total += abs(zq - zc)
        n += 1
    return total / n if n else None


def rank_rows(rows, band, k=K):
    """The top-k chunk rows nearest the band center (the pair_score
    shape), ties break by (document id, key) ascending. Rows with no
    scoreable shared rows never rank."""
    scored = []
    for row in rows:
        s = row_score(row.get("measures"), band)
        if s is not None:
            scored.append((s, row.get("doc_id") or "", row.get("key") or "", row))
    scored.sort(key=lambda t: (t[0], t[1], t[2]))
    return [(s, row) for s, _d, _k, row in scored[:k]]


def chunk_text(ref_dir, row):
    """The chunk text, recovered read-only from the pool's own store by
    re-splitting the document text and matching the sha256 key. None
    when the document is gone or no paragraph matches (fail-open; the
    caller prints the row's provenance without text)."""
    doc_id = row.get("doc_id")
    key = row.get("key")
    if not doc_id or not key:
        return None
    p = (ref_dir or reference_dir()) / "pool" / (doc_id + ".txt")
    if not p.is_file():
        return None
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    for para in split_paragraphs(text):
        if chunk_key(para) == key:
            return para
    return None


def chunk_key(text):
    """The sha256 hex key of one chunk text (the cache's row key)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def excerpt(text, n=QUOTE_WORDS):
    """The passage head, up to n words, cut on a word boundary; a cut
    passage carries the ' ...' tail (the brief's quote law). Whitespace
    collapses to single spaces."""
    words = text.split()
    if len(words) <= n:
        return " ".join(words)
    return " ".join(words[:n]) + " ..."


def retrieve_passages(ref_dir, band, k=K):
    """The brief's library path: the top-k passages nearest the band
    center, as dicts (doc_id, situation, distance, text). Read-only and
    silent: never writes, never prints, never builds the cache (an
    absent cache answers an empty list; the caller prints its one skip
    line)."""
    rows = load_index(ref_dir)
    if not rows or not band:
        return []
    out = []
    for distance, row in rank_rows(rows, band, k):
        text = chunk_text(ref_dir, row)
        out.append({"doc_id": row.get("doc_id"),
                    "situation": row.get("situation")
                    if isinstance(row.get("situation"), str) else None,
                    "distance": distance,
                    "text": text})
    return out


# ---- the index writer (the only code here that writes anything) --------

def _index_rows(ref_dir):
    """The canonical chunk rows for the whole pool, in (document id,
    paragraph order). None when the battery did not load. A chunk with
    no finite measure never lands in the cache (the row could never
    score; the pool's tiny paragraphs stay out)."""
    records = pool_read(ref_dir)
    rows = []
    for doc_id, text, vector in records:
        situation = vector.get("situation")
        for para in split_paragraphs(text):
            measures = measure_chunk(para)
            if measures is None:
                return None
            if not any(_finite(v) for v in measures.values()):
                continue
            row = {"key": chunk_key(para), "doc_id": doc_id,
                   "measures": measures,
                   "measured": time.strftime("%Y-%m-%d", time.gmtime()),
                   "format_version": FORMAT_VERSION}
            if isinstance(situation, str) and situation:
                row["situation"] = situation
            rows.append(row)
    return rows


def _write_rows(path, rows):
    """One JSON row per line, sorted keys, newline-terminated; written
    through a sibling temp file (atomic replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    payload = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    tmp.write_text(payload, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def index_build(ref_dir, remeasure=False):
    """Build the chunk cache beside the pool. Returns
    (path, total, added, recomputed, note) where note is a plain line or
    None. Measured-once law: without --remeasure, a row whose sha256 key
    exists is kept byte for byte; with --remeasure, every current-pool
    row is recomputed (fresh measures, fresh date). Either way the cache
    ends up as the canonical rows of the current pool in canonical
    order, so the same pool indexes to a byte-identical cache. An
    unreadable cache is rebuilt from scratch with one note. A None
    message return means the battery measured nothing."""
    existing = load_index(ref_dir)
    note = None
    if existing is None and cache_path(ref_dir).is_file():
        note = "note: the chunk cache was unreadable; rebuilt it from scratch."
    fresh = _index_rows(ref_dir)
    if fresh is None:
        return cache_path(ref_dir), 0, 0, 0, NO_BATTERY
    path = cache_path(ref_dir)
    by_key = {r["key"]: r for r in existing or []}
    out, added, recomputed = [], 0, 0
    for row in fresh:
        old = by_key.get(row["key"])
        if old is not None and not remeasure:
            out.append(old)
            continue
        out.append(row)
        if old is not None:
            recomputed += 1
        else:
            added += 1
    _write_rows(path, out)
    return path, len(out), added, recomputed, note


# ---- the CLI ------------------------------------------------------------

def _query_text(arg):
    """--query value: an existing file's text, else the literal text.
    (None, err) on an unreadable file or empty text."""
    p = Path(arg).expanduser()
    try:
        is_file = p.is_file()
    except OSError:
        # a path-shaped probe can raise on a literal query (ENAMETOOLONG and
        # friends): the tool is zero-model/zero-network, so an unusable probe
        # means the argument is literal query text, never a crash
        is_file = False
    if is_file:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return None, "usage: --query FILE must point to a readable file"
    else:
        text = arg
    if not text.strip():
        return None, "usage: --query needs text or a readable file"
    return text, None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="voice_retrieval.py",
        description="The /voice passage-level retrieval tool (issue #173 "
                    "wave 3, item 3): a chunk-level sha256-keyed cache "
                    "beside the reference pool, and k-nearest passage "
                    "lookup. Zero model, zero network.")
    parser.add_argument("--index", action="store_true",
                        help="build the chunk cache beside the pool "
                             "(measured-once; add --remeasure to recompute)")
    parser.add_argument("--remeasure", action="store_true",
                        help="with --index: recompute the rows the cache "
                             "already carries")
    parser.add_argument("--query", default=None,
                        help="text or a file path: the k-nearest chunk "
                             "passages (k = %d)" % K)
    args = parser.parse_args(argv)
    if bool(args.index) == bool(args.query is not None):
        print("usage: pass exactly one of --index or --query TEXT|FILE",
              file=sys.stderr)
        return 2
    if args.remeasure and not args.index:
        print("usage: --remeasure belongs to --index", file=sys.stderr)
        return 2

    ref_dir = reference_dir()

    if args.index:
        records = pool_read(ref_dir)
        if not records:
            print(NO_POOL)
            return 3
        path, total, new, recomputed, note = index_build(ref_dir,
                                                         remeasure=args.remeasure)
        if total == 0:
            print(note or NO_CHUNKS)
            return 3
        if note:
            print(note)
        if args.remeasure:
            print("remeasured %d chunk rows beside the pool (%d recomputed, "
                  "%d added) at %s" % (total, recomputed, new, path))
        else:
            print("indexed %d chunk rows beside the pool (%d new, %d kept) "
                  "at %s" % (total, new, total - new, path))
        return 0

    # --query
    records = pool_read(ref_dir)
    if not records:
        print(NO_POOL)
        return 3
    text, err = _query_text(args.query)
    if err:
        print(err, file=sys.stderr)
        return 2
    rows = load_index(ref_dir)
    if rows is None:
        # CLI convenience: one rebuild-once with a note (the library path
        # never writes; it answers an empty list instead).
        path, total, new, recomputed, note = index_build(ref_dir)
        if total == 0:
            print(note or NO_CHUNKS)
            return 3
        print(REBUILT_NOTE)
        rows = load_index(ref_dir)
        if rows is None:
            print(NO_CHUNKS)
            return 3
    band = band_from_rows(rows)
    if not band:
        print(NO_CHUNKS)
        return 3
    q_chunks = []
    for para in split_paragraphs(text):
        m = measure_chunk(para)
        if m is not None and row_score(m, band) is not None:
            q_chunks.append(m)
    if not q_chunks:
        print(NO_QUERY_SCORE)
        return 3
    scored = []
    for row in rows:
        best = None
        for qm in q_chunks:
            d = pair_distance(qm, row.get("measures"), band)
            if d is not None and (best is None or d < best):
                best = d
        if best is not None:
            scored.append((best, row.get("doc_id") or "",
                           row.get("key") or "", row))
    if not scored:
        print(NO_CHUNKS)
        return 3
    scored.sort(key=lambda t: (t[0], t[1], t[2]))
    out = ["retrieval: %d nearest reference passages (mean z distance; "
           "lower = closer):" % min(K, len(scored))]
    for i, (d, _doc, _key, row) in enumerate(scored[:K]):
        sit = row.get("situation")
        head = "distance %.3f | document %s | %s" % (
            d, row.get("doc_id"),
            "situation %s" % sit if isinstance(sit, str) and sit
            else "no situation tag")
        out.append("%d. %s" % (i + 1, head))
        t = chunk_text(ref_dir, row)
        if t is None:
            out.append('   (text not recovered from the pool)')
        else:
            out.append('   "%s"' % excerpt(t))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
