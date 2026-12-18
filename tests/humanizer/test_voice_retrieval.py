#!/usr/bin/env python3
"""Passage-retrieval contract tests (issue #173 wave 3, item 3).

The chunk-level retrieval tool: learn/voice_retrieval.py indexes the
user's private reference pool at paragraph grain (the repair_rank.py
paragraph split) into <reference-dir>/retrieval/chunks.jsonl, one
battery-measured row per chunk keyed by the chunk's sha256, and answers
k = 3 nearest-passage queries scored by the brief's pair-scoring z
shape. The /voice brief (learn/voice_brief.py) reads the same index as
a library for its third section, "Reference passages", between the
numeric targets and the contrastive pairs. The cache stores sha256
keys + battery measures, NEVER text; the measured-once law keeps a
stored row recomputable only by --index --remeasure; the brief stays
stateless (it writes nothing, and a missing index skips the section
with one plain line). Zero model, zero network; the gate path is
untouched (gate.py, voice_check.py, voice_tells.py byte-identical to
the develop head, pinned below).

Run: python3 tests/humanizer/test_voice_retrieval.py
(also loads clean under: python -m unittest tests.humanizer.test_voice_retrieval)
Exit 0 = every contract gate green.

Sections:

A. the index
   1. --index builds chunks.jsonl beside the pool, exit 0, the mode
      line prints the count.
   2. One row per paragraph (the fixture counts its own chunks).
   3. The sha256 key pin: every row's key is the sha256 of its chunk
      text; the provenance-row shape is exact (key, doc_id, situation
      when carried, measures, measured date, format_version 1).
   4. Index determinism: the same pool content in a second ref dir
      indexes to a byte-identical cache.
   5. Measured-once: a second --index run changes nothing (byte-equal
      file, the mode line reports 0 new); --remeasure recomputes a
      corrupted measures value back to the battery's own.
   6. An unreadable cache is rebuilt from scratch with one note.
   7. The cache mirrors the current pool: rows of a removed doc do not
      survive a rebuild.
   8. An absent pool answers one plain line (exit 3).
   9. Privacy: the cache carries no text (the fixture marker appears
      in no cache byte).
B. the query
   1. The top-k bound: at most 3 numbered passages from a 7-chunk
      pool, exit 0, the plain-words header line.
   2. The distance order pin: querying with the exact text of one
      stored paragraph returns that document's chunk at rank 1 with
      distance 0.000 (the identical vector sits on the band's own
      z scores).
   3. Output shape: every row carries its distance, document id, and
      situation tag (or the defined no-tag phrase); the quoted text
      line follows, 80 words max, cut on a word boundary with the
      " ..." tail.
   4. Fail-open: an absent pool answers one plain line (exit 3); a
      query under the battery's own floor answers one plain line
      (exit 3); a pool of tiny chunks (no scoreable rows) answers one
      plain line (exit 3).
   5. The absent-cache rebuild-once note at CLI query time (one note,
      then the passages).
   6. Determinism: two query runs print byte-identical output.
   7. Stateless: a query with the index present writes nothing
      (learned + reference snapshot unchanged).
   8. Usage: no mode flag, both mode flags, --remeasure alone, and an
      empty query each answer exit 2.
C. the brief's third section
   1. Section order: the numeric targets, then "Reference passages",
      then "Contrastive pairs" (title lines pinned, output order
      pinned).
   2. At most 3 passages, each quoted up to 80 words on a word
      boundary; every line names distance, doc id, situation.
   3. Fail-open: a pool without an index skips the section with the
      exact one skip line; the pairs section still builds; the brief
      never creates the retrieval directory (stateless-brief pin).
   4. Determinism: two brief runs print byte-identical output; the
      learned + reference snapshot is unchanged.
D. zero gate-path tokens
   1. hooks/gate.py, hooks/voice_check.py, hooks/voice_tells.py are
      byte-identical to the develop head (EOL-normalized sha256 pins,
      47fef71) and carry no retrieval token.
E. the flow law pins (the docs carry the law)
   1. commands/voice.md: the indexer call, the measured-once law, the
      never-text privacy law, the skip law.
   2. SKILL.md: the same wiring and laws.
   3. learned/README.md: the measured-once law and the never-text law
      on the cache.
   4. plugin.yaml lists the tool; README.md and PROVENANCE.md carry
      the rows.
   5. Version parity 1.12.0: SKILL.md frontmatter == plugin.json ==
      marketplace.json, the changelog entry, and the verify.py pin.
F. usage + imports
   1. The tool imports stdlib only and carries a main().
   2. The module carries no U+2014 character.
"""
import ast
import hashlib
import importlib.util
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
TOOL = PLUGIN_DIR / "learn" / "voice_retrieval.py"
BRIEF = PLUGIN_DIR / "learn" / "voice_brief.py"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
LEARNED_README = PLUGIN_DIR / "learned" / "README.md"
PLUGIN_YAML = PLUGIN_DIR / "plugin.yaml"
PROVENANCE = REPO_ROOT / "PROVENANCE.md"
README = REPO_ROOT / "README.md"
MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
PLUGIN_JSON = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
CHANGELOG = PLUGIN_DIR / "CHANGELOG.md"
VERIFY_PY = REPO_ROOT / "scripts" / "verify.py"

# The exact fail-open lines (pinned by the contract suite).
NO_POOL = ("voice-retrieval: no usable reference pool (nothing to index or "
           "query); store samples with /voice-setup.")
NO_CHUNKS = ("voice-retrieval: no scoreable chunk rows; store longer samples "
             "or run --index.")
NO_QUERY_SCORE = ("voice-retrieval: the query carries no scoreable battery "
                  "rows; nothing to rank.")
REBUILT_NOTE = "note: no readable chunk cache; built it beside the pool once."
SKIP_RETRIEVAL = ("voice-brief: no retrieval index beside the reference pool "
                  "(skipping the reference passages); build it with "
                  "learn/voice_retrieval.py --index.")

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.17.0
# (epic #243: the capitalization family and the situation filter); voice_check.py
# keeps its 1.16.3 hash.
GATE_SHA = {
    "gate.py": "a902e4a1e15f94f71d7efcf4eb5fdebeca17355edbf08d3f7bad8f980aa2a80e",
    "voice_check.py": "560061d3da07f1e7702ada17bb2b871442d4cca629d46c9603d0575fdf443094",
    "voice_tells.py": "1f21503e9407be06bff4f079ad34f34606f215ce34619b2c3a09633fe5b49193",
}

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def eol(text):
    return text.replace("\r\n", "\n")


def sha(path):
    return hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# TEST-only battery import: the fixture vectors are battery-measured so the
# brief's pairs band and the retrieval rows share one math source.
battery = load_module("battery_rettest",
                      PLUGIN_DIR / "learn" / "voice_battery.py")


def run_tool(args, learned=None, ref=None):
    """One tool run against relocated learned + reference dirs (-I
    isolated; the env chain is the only input)."""
    env = {**os.environ}
    env.pop("VOICE_REFERENCE_DIR", None)
    if learned is not None:
        env["VOICE_LEARNED_DIR"] = str(learned)
    if ref is not None:
        env["VOICE_REFERENCE_DIR"] = str(ref)
    try:
        return subprocess.run(
            [sys.executable, "-I", str(TOOL)] + args,
            capture_output=True, text=True, errors="replace", env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "tool missing")


def run_brief(args, learned=None, ref=None):
    """One brief run against relocated learned + reference dirs."""
    env = {**os.environ}
    env.pop("VOICE_REFERENCE_DIR", None)
    if learned is not None:
        env["VOICE_LEARNED_DIR"] = str(learned)
    if ref is not None:
        env["VOICE_REFERENCE_DIR"] = str(ref)
    try:
        return subprocess.run(
            [sys.executable, "-I", str(BRIEF)] + args,
            capture_output=True, text=True, errors="replace", env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "brief missing")


# ---- synthetic fixture inputs (never real user text) ------------------------
# Built at runtime so the marker never appears as a repo-file literal
# (the privacy walks below grep every repo file for it).
MARKER = "-".join(["ZQCHUNKMARKER", "4b2"])

_VARIED = ("the rollout stayed calm and the numbers held under load "
           "which the weekly report records in plain rows for the team "
           "we kept the draft short and the sentences steady and clear "
           "the reviewers asked for fewer claims and more measured notes "
           "so the draft names its sources and keeps every number honest ")
_PLAIN = ("a second paragraph keeps the same shape with shorter lines "
          "and fewer claims the team reads it before the weekly call "
          "each sentence carries one idea and stops the word choice stays "
          "plain the verbs stay active the details stay small and checked ")
_FAR = ("repeat the same words again and again the same words again "
        "and again the same words again and again the same words again "
        "and again the same words again and again the same words again ")


def para(lead, body):
    """One fixture chunk: the lead, the runtime marker, then filler to
    push past the battery's own ~100-word floor (deterministic)."""
    words = []
    while len(words) < 118:
        words.extend(body.split())
    return lead + " " + MARKER + " " + " ".join(words[:112])


# Four documents; seven paragraphs total. doc-d carries no situation tag.
DOCS = [
    ("docaaaaaaaaaaaaaaa", "blog", [
        para("alpha one.", _VARIED),
        para("alpha two.", _PLAIN),
    ]),
    ("docbbbbbbbbbbbbbbb", "blog", [
        para("bravo one.", _PLAIN),
        para("bravo two.", _VARIED),
    ]),
    ("docccccccccccccccc", "linkedin", [
        para("charlie one.", _FAR),
    ]),
    ("docddddddddddddddd", None, [
        para("delta one.", _VARIED),
        para("delta two.", _PLAIN),
    ]),
]
CHUNKS = [(doc_id, sit, p) for doc_id, sit, paras in DOCS
          for p in paras]                      # the fixture's own chunk truth
NEAR_DOC, _near_sit, NEAR_TEXT = CHUNKS[0]      # the order pin's target


def write_pool(ref):
    """Write the synthetic pool: text beside a battery-measured vector
    (the vector carries the situation tag when the doc has one)."""
    d = ref / "pool"
    d.mkdir(parents=True, exist_ok=True)
    for doc_id, sit, paras in DOCS:
        text = "\n\n".join(paras)
        acc = battery.scan(text)
        vector = {"format_version": 1, "measure_set": "0.9.0",
                  "words": acc["n"], "measures": battery.values(acc)}
        if sit:
            vector["situation"] = sit
        (d / (doc_id + ".txt")).write_text(text, encoding="utf-8")
        (d / (doc_id + ".json")).write_text(
            json.dumps(vector, sort_keys=True) + "\n", encoding="utf-8")


def read_rows(ref):
    p = ref / "retrieval" / "chunks.jsonl"
    if not p.is_file():
        return []
    try:
        return [json.loads(ln) for ln in
                p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except Exception:
        return []


def cache_bytes(ref):
    p = ref / "retrieval" / "chunks.jsonl"
    return p.read_bytes() if p.is_file() else b""


def write_cache_raw(ref, text):
    """Write the cache path directly (the red-tree runs have no cache to
    corrupt; the parent dir is created here so the write never crashes
    the suite)."""
    p = ref / "retrieval" / "chunks.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def snap(root):
    out = {}
    for p in sorted(pathlib.Path(root).rglob("*")):
        if p.is_file():
            out[str(p)] = p.read_bytes()
    return out


def quote_words(q):
    """The quoted passage's word count, with the ' ...' tail excluded
    (the tail is the cut marker, not a passage word)."""
    body = q[:-4] if q.endswith(" ...") else q
    return len(body.split())


def bands_fixture():
    """A stored pooled band for the order pin: one TABLE row builds the
    numeric-targets title, and the diversity rows (the rows a
    paragraph-grain chunk actually carries at the battery's own
    minimums) give the retrieval and pairs scoring shared rows."""
    return {"format_version": "1.0", "docs": 6, "window_words": 500,
            "pooled": {
                "L4-1": {"mean": 14.0, "sd": 3.0, "min": 8.0, "max": 20.0,
                         "k": 6},
                "L2-4": {"mean": 38.0, "sd": 5.0, "min": 30.0, "max": 46.0,
                         "k": 6},
                "L10-13": {"mean": 38.0, "sd": 5.0, "min": 30.0, "max": 46.0,
                           "k": 6},
                "L2-5": {"mean": 0.75, "sd": 0.05, "min": 0.65, "max": 0.85,
                         "k": 6},
            },
            "situations": {}, "measure_set": "0.9.0"}


def write_bands(learned):
    state = learned / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "voice-bands.json").write_text(
        json.dumps(bands_fixture(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8")


# A. the index -----------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    r = run_tool(["--index"], ref=ref)
    cache = ref / "retrieval" / "chunks.jsonl"
    ck(r.returncode == 0 and cache.is_file(),
       "index: --index builds chunks.jsonl beside the pool (exit 0)",
       f"exit={r.returncode} err={r.stderr[:120]!r}")
    ck("indexed %d chunk rows beside the pool" % len(CHUNKS) in r.stdout
       and "(%d new, 0 kept)" % len(CHUNKS) in r.stdout,
       "index: the mode line prints the count",
       r.stdout[:160])
    rows = read_rows(ref)
    ck(len(rows) == len(CHUNKS),
       "index: one row per paragraph (the fixture counts its own chunks)",
       f"{len(rows)} rows vs {len(CHUNKS)} chunks")
    want_keys = {hashlib.sha256(t.encode("utf-8")).hexdigest()
                 for _d, _s, t in CHUNKS}
    got_keys = {row["key"] for row in rows}
    ck(got_keys == want_keys,
       "index: the sha256 key pin (every key is its chunk's sha256)",
       str(len(got_keys - want_keys)))
    shape_ok = True
    for row in rows:
        want = {"key", "doc_id", "measures", "measured", "format_version"}
        if row.get("situation"):
            want.add("situation")
        if set(row) != want or row["format_version"] != 1 \
                or not isinstance(row["measures"], dict) \
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["measured"]):
            shape_ok = False
    ck(shape_ok,
       "index: the provenance-row shape (key, doc_id, situation when "
       "carried, measures, RFC 3339 date, format_version 1)")
    ck(all(row.get("situation") == "blog" for row in rows
           if row["doc_id"] == "docaaaaaaaaaaaaaaa"),
       "index: the situation tag rides the row when the pool carries one")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref1, ref2 = tdp / "ref1", tdp / "ref2"
    write_pool(ref1)
    write_pool(ref2)
    r1 = run_tool(["--index"], ref=ref1)
    r2 = run_tool(["--index"], ref=ref2)
    ck(r1.returncode == 0 and r2.returncode == 0
       and cache_bytes(ref1) == cache_bytes(ref2)
       and cache_bytes(ref1),
       "index: determinism - the same pool content in a second ref dir "
       "indexes to a byte-identical cache",
       f"exit={r1.returncode}/{r2.returncode}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    run_tool(["--index"], ref=ref)
    before = cache_bytes(ref)
    r2 = run_tool(["--index"], ref=ref)
    after = cache_bytes(ref)
    ck(r2.returncode == 0 and before == after
       and "(0 new, %d kept)" % len(CHUNKS) in r2.stdout,
       "measured-once: a second --index run changes nothing (byte-equal "
       "cache, the mode line reports 0 new)",
       f"exit={r2.returncode} out={r2.stdout[:120]!r}")
    rows = read_rows(ref)
    if rows:
        rows[0]["measures"] = {"L4-1": 999.0}  # corrupt one row by hand
        write_cache_raw(ref, "".join(
            json.dumps(r, sort_keys=True) + "\n" for r in rows))
    r3 = run_tool(["--index", "--remeasure"], ref=ref)
    rows_after = read_rows(ref)
    fixed = next((r for r in rows_after if rows
                  and r["key"] == rows[0]["key"]), None)
    ck(r3.returncode == 0 and fixed is not None
       and fixed["measures"] != {"L4-1": 999.0}
       and "remeasured" in r3.stdout and "recomputed" in r3.stdout,
       "measured-once: --remeasure recomputes a stored row (the corrupted "
       "measures value returns to the battery's own)",
       f"exit={r3.returncode} out={r3.stdout[:120]!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    run_tool(["--index"], ref=ref)
    write_cache_raw(ref, "{not jsonl")
    r = run_tool(["--index"], ref=ref)
    rows = read_rows(ref) if (ref / "retrieval" / "chunks.jsonl").is_file() \
        else []
    ck(r.returncode == 0
       and "rebuilt it from scratch" in r.stdout
       and len(rows) == len(CHUNKS),
       "measured-once: an unreadable cache is rebuilt from scratch with "
       "one note",
       f"exit={r.returncode} out={r.stdout[:140]!r}")
    r2 = run_tool(["--index"], ref=ref)
    (ref / "pool" / "docccccccccccccccc.json").unlink()
    (ref / "pool" / "docccccccccccccccc.txt").unlink()
    r3 = run_tool(["--index"], ref=ref)
    rows3 = read_rows(ref)
    ck(r3.returncode == 0
       and all(row["doc_id"] != "docccccccccccccccc" for row in rows3)
       and len(rows3) == len(CHUNKS) - 1,
       "measured-once: the cache mirrors the current pool (a removed "
       "document's rows do not survive a rebuild)",
       f"exit={r3.returncode} rows={len(rows3)}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r = run_tool(["--index"], learned=tdp / "learned", ref=tdp / "ref")
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    ck(r.returncode == 3 and lines == [NO_POOL],
       "index: an absent pool answers one plain line (exit 3)",
       f"exit={r.returncode} lines={lines!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    run_tool(["--index"], ref=ref)
    raw = cache_bytes(ref)
    ck(bool(raw) and MARKER.encode("utf-8") not in raw,
       "privacy: the cache carries no text (the fixture marker appears in "
       "no cache byte)")

# B. the query -----------------------------------------------------------------
QUERY_TEXT = NEAR_TEXT                            # the exact stored chunk
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    run_tool(["--index"], ref=ref)
    r = run_tool(["--query", QUERY_TEXT], ref=ref)
    ck(r.returncode == 0
       and r.stdout.startswith("retrieval: 3 nearest reference passages "
                               "(mean z distance; lower = closer):"),
       "query: the plain-words header line (exit 0, k = 3 named)",
       f"exit={r.returncode} out={r.stdout[:120]!r}")
    numbered = [ln for ln in r.stdout.splitlines() if re.match(r"^\d+\. ", ln)]
    ck(len(numbered) == 3,
       "query: at most 3 numbered passages from a 7-chunk pool (the k "
       "bound)",
       str(len(numbered)))
    ck(numbered and numbered[0].startswith(
           "1. distance 0.000 | document %s | situation blog" % NEAR_DOC),
       "query: the distance order pin - the exact stored chunk ranks 1 "
       "with distance 0.000 and its own doc id + situation",
       numbered[0][:90] if numbered else "no rows")
    quotes = re.findall(r'^   "(.*)"$', r.stdout, re.MULTILINE)
    ck(len(quotes) == 3
       and all(quote_words(q) <= 80 for q in quotes),
       "query: every passage quotes up to 80 words",
       str([quote_words(q) for q in quotes]))
    ck(MARKER in r.stdout,
       "query: the chunk text prints at query time (the marker rides "
       "stdout, runtime-only)")
    long_q = [q for q in quotes if quote_words(q) == 80]
    ck(bool(long_q) and all(q.endswith(" ...") for q in long_q),
       "query: a cut passage carries the word-boundary ' ...' tail",
       str([q[-20:] for q in long_q]))
    ck(all(("situation " in ln or "no situation tag" in ln)
           for ln in numbered),
       "query: every row names its situation tag (or the defined no-tag "
       "phrase)",
       str(numbered))
    r1 = run_tool(["--query", QUERY_TEXT], ref=ref)
    r2 = run_tool(["--query", QUERY_TEXT], ref=ref)
    ck(r1.stdout == r2.stdout and r1.stdout == r.stdout,
       "query: determinism - two runs print byte-identical output")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    run_tool(["--index"], ref=ref)
    before = {"learned": snap(tdp / "learned") if (tdp / "learned").exists()
              else {}, "ref": snap(ref)}
    run_tool(["--query", QUERY_TEXT], ref=ref)
    after = {"learned": snap(tdp / "learned") if (tdp / "learned").exists()
             else {}, "ref": snap(ref)}
    ck(before == after,
       "state: a query with the index present writes nothing (learned + "
       "reference snapshot unchanged)")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    r = run_tool(["--query", QUERY_TEXT], learned=tdp / "learned",
                 ref=tdp / "ref")
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    ck(r.returncode == 3 and lines == [NO_POOL],
       "query: an absent pool answers one plain line (exit 3)",
       f"exit={r.returncode} lines={lines!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    run_tool(["--index"], ref=ref)
    short = "too short to measure"
    r = run_tool(["--query", short], ref=ref)
    ck(r.returncode == 3 and r.stdout.strip() == NO_QUERY_SCORE,
       "query: a query under the battery's own floor answers one plain "
       "line (exit 3)",
       f"exit={r.returncode} out={r.stdout[:120]!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    tiny = ref / "pool"
    tiny.mkdir(parents=True)
    (tiny / "tinyaaaaaaaaaaaaaa.txt").write_text("two words.", encoding="utf-8")
    (tiny / "tinyaaaaaaaaaaaaaa.json").write_text(
        json.dumps({"format_version": 1, "measure_set": "0.9.0",
                    "situation": "blog", "words": 2, "measures": {}}),
        encoding="utf-8")
    (tiny / "tinybbbbbbbbbbbbbb.txt").write_text("three words here.",
                                                 encoding="utf-8")
    (tiny / "tinybbbbbbbbbbbbbb.json").write_text(
        json.dumps({"format_version": 1, "measure_set": "0.9.0",
                    "situation": "blog", "words": 3, "measures": {}}),
        encoding="utf-8")
    r = run_tool(["--index"], ref=ref)
    ck(r.returncode == 3 and r.stdout.strip() == NO_CHUNKS,
       "query: a pool of unmeasurable chunks indexes to the one plain "
       "line (exit 3)",
       f"exit={r.returncode} out={r.stdout[:120]!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    r = run_tool(["--query", QUERY_TEXT], ref=ref)
    cache = ref / "retrieval" / "chunks.jsonl"
    ck(r.returncode == 0 and cache.is_file()
       and REBUILT_NOTE in r.stdout.splitlines()[0],
       "query: an absent cache rebuilds once with the note, then the "
       "passages (CLI convenience)",
       f"exit={r.returncode} out={r.stdout[:120]!r}")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    ref = tdp / "ref"
    write_pool(ref)
    r1 = run_tool([], ref=ref)
    r2 = run_tool(["--index", "--query", QUERY_TEXT], ref=ref)
    r3 = run_tool(["--remeasure"], ref=ref)
    r4 = run_tool(["--query", "   "], ref=ref)
    ck(r1.returncode == 2 and r2.returncode == 2 and r3.returncode == 2
       and r4.returncode == 2,
       "usage: no mode flag, both mode flags, --remeasure alone, and an "
       "empty query each answer exit 2",
       str([r.returncode for r in (r1, r2, r3, r4)]))

# C. the brief's third section ---------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned, ref = tdp / "learned", tdp / "ref"
    write_bands(learned)
    write_pool(ref)
    run_tool(["--index"], ref=ref)
    r = run_brief(["--situation", "blog"], learned=learned, ref=ref)
    out = r.stdout
    order = [out.find(t) for t in ("Numeric targets (", "Reference passages (",
                                   "Contrastive pairs (")]
    ck(r.returncode == 0 and -1 not in order
       and order == sorted(order),
       "brief: the three sections print in the pinned order (targets, "
       "reference passages, contrastive pairs) and exit 0",
       f"exit={r.returncode} order={order}")
    ck("Reference passages (nearest passages from your pool):" in out,
       "brief: the section title line is pinned",
       out[order[1]:order[1] + 60] if order[1] >= 0 else "missing")
    dist_lines = [ln for ln in out.splitlines() if ln.startswith("- distance ")]
    ck(1 <= len(dist_lines) <= 3,
       "brief: at most 3 passages (one '- distance ' line each)",
       str(len(dist_lines)))
    ck(all("document " in ln and ("situation " in ln or "no situation tag"
                                  in ln) for ln in dist_lines),
       "brief: every passage line names distance, doc id, situation",
       str(dist_lines[:1]))
    block = out.split("Reference passages (", 1)[1].split(
        "Contrastive pairs (", 1)[0] if "Reference passages (" in out else ""
    quotes = re.findall(r': "(.*)"$', block, re.MULTILINE)
    ck(bool(quotes) and all(quote_words(q) <= 80 for q in quotes),
       "brief: every passage quotes up to 80 words on a word boundary",
       str([quote_words(q) for q in quotes]))
    r2 = run_brief(["--situation", "blog"], learned=learned, ref=ref)
    ck(r2.stdout == r.stdout,
       "brief: determinism - two runs print byte-identical output")
    before = {"learned": snap(learned), "ref": snap(ref)}
    run_brief(["--situation", "blog"], learned=learned, ref=ref)
    after = {"learned": snap(learned), "ref": snap(ref)}
    ck(before == after,
       "brief: stateless - the learned + reference snapshot is unchanged "
       "(the brief itself still writes nothing)")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    learned, ref = tdp / "learned", tdp / "ref"
    write_pool(ref)
    r = run_brief(["--situation", "blog"], learned=learned, ref=ref)
    ck(r.returncode == 0
       and SKIP_RETRIEVAL in r.stdout
       and "Reference passages (" not in r.stdout
       and "Pair 1:" in r.stdout,
       "brief: a pool without an index skips the section with the exact "
       "one skip line; the pairs still build",
       f"exit={r.returncode} out={r.stdout[:200]!r}")
    ck(not (ref / "retrieval").exists(),
       "brief: the brief never creates the retrieval directory (the "
       "library path never writes)")

# D. zero gate-path tokens --------------------------------------------------------
for fname, want in GATE_SHA.items():
    p = PLUGIN_DIR / "hooks" / fname
    ck(p.is_file() and sha(p) == want,
       f"gate-path: hooks/{fname} is byte-identical to the develop head "
       "(47fef71)",
       f"got={sha(p)[:12] if p.is_file() else 'missing'} want={want[:12]}")
    if p.is_file():
        src = p.read_text(encoding="utf-8", errors="replace")
        for token in ["voice_retrieval", "chunks.jsonl"]:
            ck(token not in src,
               f"gate-path: hooks/{fname} carries no {token!r} token")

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
   "privacy: the pool marker appears in stdout only - no repo file "
   "carries it (the tree-walk pin)",
   str(repo_hit[:5]))

# E. the flow law pins --------------------------------------------------------------
voice = eol(VOICE_MD.read_text(encoding="utf-8")) if VOICE_MD.is_file() else ""
skill = eol(SKILL_MD.read_text(encoding="utf-8")) if SKILL_MD.is_file() else ""
learned_readme = (eol(LEARNED_README.read_text(encoding="utf-8"))
                  if LEARNED_README.is_file() else "")
plugin_yaml = (eol(PLUGIN_YAML.read_text(encoding="utf-8"))
               if PLUGIN_YAML.is_file() else "")
provenance = (eol(PROVENANCE.read_text(encoding="utf-8"))
              if PROVENANCE.is_file() else "")
readme = eol(README.read_text(encoding="utf-8")) if README.is_file() else ""
verify_src = (eol(VERIFY_PY.read_text(encoding="utf-8"))
              if VERIFY_PY.is_file() else "")

LAW_ONCE_MD = ("measured-once law: a stored row is recomputed only by "
               "`--index --remeasure`")
LAW_ONCE_SKILL = ("measured-once law: a stored row is recomputed only by "
                  "`--index --remeasure`")
LAW_TEXT_MD = "the cache stores sha256 keys + battery measures, never text"
LAW_TEXT_SKILL = "the cache stores sha256 keys + battery measures, never text"
LAW_SKIP = ("skips the reference-passages section with one plain line")

ck('learn/voice_retrieval.py" --index' in voice,
   "law: voice.md wires the indexer call at the brief step")
ck(LAW_ONCE_MD in voice and LAW_TEXT_MD in voice,
   "law: voice.md pins the measured-once law and the never-text law")
ck(LAW_SKIP in voice,
   "law: voice.md pins the skip law on the third section")
ck("$CLAUDE_PLUGIN_ROOT/learn/voice_retrieval.py --index" in skill,
   "law: SKILL.md wires the indexer call")
ck(LAW_ONCE_SKILL in skill and LAW_TEXT_SKILL in skill,
   "law: SKILL.md pins the measured-once law and the never-text law")
ck(LAW_SKIP in skill,
   "law: SKILL.md pins the skip law on the third section")
ck("retrieval/chunks.jsonl" in learned_readme
   and "Measured-once law" in learned_readme
   and "NEVER text" in learned_readme,
   "law: learned/README.md carries the measured-once and never-text laws "
   "on the cache")
ck("learn/voice_retrieval.py" in plugin_yaml,
   "law: plugin.yaml lists the retrieval tool among the learn tools")
ck("learn/voice_retrieval.py" in readme and "retrieval" in readme.lower(),
   "law: README.md names the retrieval tool in the plugin row")
ck("passage-level retrieval (issue #173 wave 3, item 3" in provenance
   and "NEVER text" in provenance
   and "gate.py, voice_check.py, voice_tells.py byte-identical to develop"
       in provenance,
   "law: PROVENANCE.md carries the wave-3 retrieval row")

skill_version = re.search(r"(?m)^version: (.+)$", skill)
mj = json.loads(MARKETPLACE.read_text(encoding="utf-8")) if MARKETPLACE.is_file() else {}
pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8")) if PLUGIN_JSON.is_file() else {}
versions = {skill_version.group(1).strip() if skill_version else None,
            pj.get("version"),
            next((p.get("version") for p in mj.get("plugins", [])
                  if p.get("name") == "humanizer-voice"), None)}
ck(versions == {"1.17.0"},
   "parity: SKILL.md frontmatter == plugin.json == marketplace.json at 1.12.0",
   str(versions))
ck(CHANGELOG.is_file() and "[1.11.0]" in CHANGELOG.read_text(encoding="utf-8"),
   "parity: the changelog carries the 1.11.0 entry")
ck('"1.17.0"' in verify_src,
   "parity: the verify.py pin moves to 1.12.0")

# F. usage + imports -----------------------------------------------------------------
tool_src = TOOL.read_text(encoding="utf-8") if TOOL.is_file() else ""
ck(TOOL.is_file(), "imports: learn/voice_retrieval.py exists")
if TOOL.is_file():
    tree = ast.parse(tool_src)
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= {"argparse", "hashlib", "importlib.util", "json",
                       "math", "os", "sys", "time", "pathlib"},
       "imports: the tool imports stdlib only (no network, no model path)",
       str(sorted(top_imports)))
    ck(any(isinstance(n, ast.FunctionDef) and n.name == "main"
           for n in tree.body),
       "imports: the tool carries a main() (the learn-tool convention)")
    ck("\u2014" not in tool_src,
       "style: the module carries no U+2014 character (the repository "
       "output ban)")

print(f"\nvoice retrieval contract: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
