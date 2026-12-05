#!/usr/bin/env python3
"""voice_brief.py: the /voice numeric brief builder (issue #173, wave 1,
items 1+2; wave 3 adds the third section, item 3).

At the /voice rewrite step the command flow runs this builder once and
feeds its three stdout sections to the rewrite pass as drafting
instructions. The builder is deterministic file work: zero model
tokens, zero network, zero state (one run = one brief section triple,
stdout only; it writes nothing anywhere). It never touches the gate
path; the gate files never read it.

Section 1 - numeric targets (item 1). The user's playbook/profile
bands become plain-words drafting instructions, machine-computed from
the user's own measurement artifacts: the voice-setup bands in the
learned-state chain (<learned>/state/voice-bands.json, the
VOICE_LEARNED_DIR chain moves it; pooled bands plus per-situation
layer-2 factors). No invented norms: every number in an instruction
comes from the user's own stored measurement, and when a measurement
is absent its instruction line is absent (fail-open, per-line). The
mapping from band row to instruction sentence is the fixed documented
table below (TABLE); no LLM, no network. The machine bench informs the
measurement level only; no drafting instruction derives from it. The
profile's plain rules already ride the rewrite pass (commands/voice.md
step 2 applies them); this builder adds the numeric layer.

Section 2 - contrastive pairs (item 2). At most MAX_PAIRS (2) pairs
per brief. One pair = the best-matching pool passage against a FIXED
synthetic AI-register counterexample (the closed COUNTEREXAMPLES list
shipped here, clearly labeled as synthetic; never user text). The pool
is the user's private reference store, read through the same chain
voice_setup.py resolves (VOICE_REFERENCE_DIR env, then setup.json's
reference_dir, then the learned dir); the read is read-only (the
builder never mkdirs, never writes). Pool text stays runtime-only: it
is quoted to stdout and never stored by the builder, never lands in
any repo file, the payload, CI, or a test.

Pair selection (documented choice): the deterministic proxy the
battery already uses - the pool's stored per-document battery vectors
(the document-level fallback the pool already carries) scored against
the applied band by the battery's z-score distance shape, mean absolute
z over the shared rows with band sd > 0; lowest distance (the most
typical passage of the requested situation) wins, ties break by
document id ascending. The embedding-vector layer is deliberately not
used: the builder is zero-model and zero-network, so no embedder runs.
When a specific situation is requested, only passages tagged with that
situation compete; when none carries the tag, the pooled selection
applies (one plain note). When the stored bands file is absent, the
pairs score against a pooled band derived from the pool's own vectors
(the same derivation voice_setup.bands_from_pool uses); the numeric
targets still skip in that case - they read only the stored bands.

The layer-2 factor application mirrors the report renderer
(voice_battery_report.py: pooled base + situation factor on the factor
rows); the brief shifts the row's mean, min, and max by the stored
factor, so the quoted plain-words interval keeps the pooled width.

Section 3 - reference passages (issue #173 wave 3, item 3). At most
MAX_PASSAGES (3) chunk-level passages from the pool's retrieval cache
(voice_retrieval.py), scored against the same applied band the pairs
use, nearest the band center first (the pair_score shape, paragraph
grain). The cache is read read-only: it stores sha256 keys + battery
measures, never text; the passage text is recovered from the pool's
own store at print time and quoted up to 80 words on a word boundary
(the pairs quote law). The retrieval module's functions are imported
as a library, never subprocess; the query path never writes (the cache
is built only by the explicit voice_retrieval.py --index run). No
index, no pool, or no scoreable rows: the section skips with one plain
line.

Fail-open everywhere: absent bands skip the numeric-target section
with one plain line; an absent or empty (or unscoreable) pool skips
the contrastive-pairs section with one plain line; a missing (or
unreadable) retrieval cache skips the reference-passages section with
one plain line. No crash paths; the brief is never broken by missing
data.

Output: three plain-words sections, byte-identical for identical
inputs (no timestamps, no wall clock). Exit codes: 0 = at least one
section built (a skipped section prints its one skip line in place);
2 = usage (bad flags; a whitespace-only --situation); 3 = no usable
measurements (all three sections skipped; exactly the three skip lines
print). The command flow treats exit 3 as "no brief sections this
pass" and proceeds.

Stdlib only (argparse, importlib.util, json, math, os, sys, pathlib).
The U+2014 character is banned in this repository's output; this
module is ASCII.
"""
import argparse
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <plugin>/learn/
PLUGIN_DIR = HERE.parent                        # <plugin>/

BANDS_REL = ("state", "voice-bands.json")       # under the learned dir

# The fixed mapping table: band row -> plain-words instruction sentence.
# Every number in a rendered line comes from the user's own band (min /
# max / mean, shifted by the layer-2 factor when a situation carries one).
# kind:  "range" = the min..max interval; "upper" = the max as a ceiling;
# "pct"  = the share as percent (min..max * 100); "mean" = the mean alone;
# "cap0" = the max floored as an "at most" cap (a zero cap renders the
# zero_template line). places = the decimal places a number keeps.
# A missing band row (or its numbers) drops the line: per-line fail-open.
TABLE = (
    ("L4-1", "range", 0, "Keep most sentences inside {lo} to {hi} words.", None),
    ("L4-3", "upper", 0, "Keep nearly every sentence at {hi} words or fewer.", None),
    ("L4-5", "pct", 0, "Keep sentences over 20 words to about {lo} to {hi} percent of sentences.", None),
    ("L4-6", "pct", 0, "Keep short sentences of 8 words or fewer near {lo} to {hi} percent.", None),
    ("L1-1", "cap0", 0, "Use at most {hi} em dashes per 1,000 words.", "Use no em dashes."),
    ("L1-2", "cap0", 0, "Use at most {hi} exclamation marks per 1,000 words.", "Use no exclamation marks."),
    ("L1-8", "mean", 1, "Keep commas near {mean} per sentence.", None),
    ("L2-6", "range", 1, "Keep your average word at {lo} to {hi} letters.", None),
    ("L9-2", "range", 0, "Use I about {lo} to {hi} times per 1,000 words.", None),
    ("L9-3", "range", 0, "Use we about {lo} to {hi} times per 1,000 words.", None),
    ("L9-4", "range", 1, "Keep hedge words near {lo} to {hi} per 1,000 words.", None),
    ("L9-5", "range", 0, "Keep booster words near {lo} to {hi} per 1,000 words.", None),
    ("L9-11", "range", 1, "Keep politeness markers near {lo} to {hi} per 1,000 words.", None),
    ("L9-12", "range", 1, "Keep indirect requests near {lo} to {hi} per 1,000 words.", None),
    ("L9-16", "range", 0, "Start sentences with you or please in about {lo} to {hi} of every 100 sentences.", None),
    ("L4-10", "pct", 0, "Keep passive voice near {lo} to {hi} percent of sentences.", None),
)

MAX_PAIRS = 2                                   # bounded pairs per brief
MAX_PASSAGES = 3                                # bounded passages per brief
QUOTE_WORDS = 80                                # the quoted passage bound

# The fixed synthetic AI-register counterexample list (closed; shipped in
# the module; clearly labeled as synthetic at print time; never user text).
COUNTEREXAMPLES = (
    "In today's fast-paced world, it is crucial to leverage seamless, "
    "cutting-edge solutions that unlock synergy across your workflow, "
    "delving deeper into a rich tapestry of game-changing insights.",
    "This is not just a feature; it is a revolution: a world-class, "
    "best-in-class platform with a proven track record of delivering "
    "robust, innovative, and unparalleled results for passionate teams.",
)

SKIP_BANDS = ("voice-brief: no voice bands are stored (skipping the numeric "
              "targets); run /voice-setup to learn them.")
SKIP_POOL = ("voice-brief: no usable reference pool (skipping the contrastive "
             "pairs); store samples with /voice-setup.")
SKIP_RETRIEVAL = ("voice-brief: no retrieval index beside the reference pool "
                  "(skipping the reference passages); build it with "
                  "learn/voice_retrieval.py --index.")
TARGETS_TITLE_POOLED = "Numeric targets (your own measured bands, pooled):"
TARGETS_TITLE_SIT = ("Numeric targets (your own measured bands, "
                     "situation: %s):")
PASSAGES_TITLE = "Reference passages (nearest passages from your pool):"
PAIRS_TITLE = ("Contrastive pairs (good shape from your pool vs a synthetic "
               "AI-register example):")


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR overrides),
    the same contract as hooks/revise.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def load_bands():
    """The stored voice-setup bands, or None (absent, unreadable, or not
    an object; the numeric-target section then skips, fail-open)."""
    p = learned_dir()
    for part in BANDS_REL:
        p = p / part
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def reference_dir():
    """The private reference store, resolved in the order voice_setup.py
    documents: the VOICE_REFERENCE_DIR environment variable, then
    setup.json's reference_dir, then the learned dir (read-only mirror;
    the builder never creates anything)."""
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


def pool_read():
    """All pool records, sorted by document id: [(doc_id, text, vector)].
    Read-only mirror of voice_setup.pool_read (no mkdir; a record without
    its text file, or with an unreadable side, is skipped)."""
    d = reference_dir() / "pool"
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


def _load_retrieval():
    """The passage-retrieval module as a library (the sibling learn tool,
    loaded by path; the plugin's importlib convention), fail-open None
    (the section then skips with its one line)."""
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_brief_retrieval", HERE / "voice_retrieval.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def _num(x, places):
    """One plain-words number: rounded, trailing zeros stripped
    (4.0 -> "4", 4.6 -> "4.6", 1.5 -> "1.5")."""
    v = round(float(x), places)
    if places <= 0:
        return str(int(round(v)))
    s = "%.*f" % (places, v)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s if s else "0"


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) \
        and math.isfinite(float(x))


def brief_lines(band):
    """The instruction lines for one applied band, in the fixed table
    order; an absent band row (or its numbers) drops its line."""
    if not isinstance(band, dict):
        return []
    out = []
    for mid, kind, places, template, zero_template in TABLE:
        st = band.get(mid)
        if not isinstance(st, dict):
            continue
        lo, hi, mean = st.get("min"), st.get("max"), st.get("mean")
        if not all(_finite(v) for v in (lo, hi, mean)):
            continue
        lo, hi, mean = float(lo), float(hi), float(mean)
        if kind == "range":
            out.append(template.format(lo=_num(lo, places), hi=_num(hi, places)))
        elif kind == "upper":
            out.append(template.format(hi=_num(hi, places)))
        elif kind == "pct":
            out.append(template.format(lo=_num(lo * 100.0, places),
                                       hi=_num(hi * 100.0, places)))
        elif kind == "mean":
            out.append(template.format(mean=_num(mean, places)))
        elif kind == "cap0":
            cap = int(math.floor(hi))
            out.append(zero_template if cap <= 0
                       else template.format(hi=str(cap)))
    return out


def apply_band(bands, situation):
    """(applied band dict, note line or None): the pooled base, with the
    requested situation's stored factors shifting the factor rows
    (mean, min, and max move by the factor; the interval keeps its
    pooled width). A fallback or unknown situation reads the pooled
    base and says so; no situation prints no note."""
    if not isinstance(bands, dict):
        return None, None
    pooled = bands.get("pooled")
    if not isinstance(pooled, dict) or not pooled:
        return None, None
    applied, note = pooled, None
    sit = (bands.get("situations") or {}).get(situation) if situation else None
    factors = (sit or {}).get("factors") if isinstance(sit, dict) else None
    if situation and factors and not (sit or {}).get("fallback"):
        applied = dict(pooled)
        for mid in sorted(factors):
            fac = (factors.get(mid) or {}).get("factor")
            st = applied.get(mid)
            if not _finite(fac) or not isinstance(st, dict):
                continue
            st2 = dict(st)
            for key in ("mean", "min", "max"):
                if _finite(st.get(key)):
                    st2[key] = float(st[key]) + float(fac)
            applied[mid] = st2
        note = ("note: bands read at situation %s: pooled base + your "
                "situation factor" % situation)
    elif situation:
        note = ("note: no learned factor for situation %s; the pooled base "
                "applies" % situation)
    return applied, note


def band_from_pool(records):
    """The pool's own pooled band (mean and sample sd per measure over the
    stored per-document vectors; the same derivation
    voice_setup.bands_from_pool uses), for pair scoring only - the
    numeric targets never read it. None when nothing scoreable remains."""
    cols = {}
    for _doc_id, _text, vector in records:
        measures = vector.get("measures")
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


def pair_score(vector, band):
    """The battery's z-score distance shape: the mean absolute z over the
    rows the vector and the band share with band sd > 0 (lower = the
    more typical passage). None when nothing scoreable is shared."""
    measures = vector.get("measures")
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


def select_pairs(records, band, situation):
    """At most MAX_PAIRS best passages: nearest the applied band center,
    ties break by document id ascending. A requested situation first
    competes only its tagged passages; when none carries the tag the
    pooled selection applies. Returns (pairs, tagged_filter_used)."""
    cands, used_filter = records, False
    if situation:
        tagged = [r for r in records
                  if isinstance(r[2].get("situation"), str)
                  and r[2].get("situation") == situation]
        if tagged:
            cands, used_filter = tagged, True
    scored = []
    for doc_id, text, vector in cands:
        s = pair_score(vector, band)
        if s is not None:
            scored.append((s, doc_id, text))
    scored.sort(key=lambda t: (t[0], t[1]))
    return scored[:MAX_PAIRS], used_filter


def excerpt(text, n=QUOTE_WORDS):
    """The passage head, up to n words, cut on a word boundary; a cut
    passage carries the ' ...' tail. Whitespace collapses to single
    spaces (the quote stays one plain line)."""
    words = text.split()
    if len(words) <= n:
        return " ".join(words)
    return " ".join(words[:n]) + " ..."


def render_targets(applied, note, situation):
    lines = brief_lines(applied)
    if not lines:
        return None
    title = TARGETS_TITLE_SIT % situation if situation else TARGETS_TITLE_POOLED
    block = [title]
    if note:
        block.append(note)
    block.extend("- " + ln for ln in lines)
    return "\n".join(block)


def render_passages(records, band):
    """The third brief section: at most MAX_PASSAGES chunk-grain passages
    from the pool's retrieval cache, nearest the applied band center
    (the pair_score shape the brief already uses), each quoted up to 80
    words on a word boundary. Read-only library path: no cache, no pool,
    or no scoreable rows answers None (the caller prints the one skip
    line); the retrieval module never writes here."""
    vr = _load_retrieval()
    if vr is None or not records or not band:
        return None
    try:
        passages = vr.retrieve_passages(reference_dir(), band, MAX_PASSAGES)
    except Exception:
        return None
    if not passages:
        return None
    block = [PASSAGES_TITLE]
    for p in passages:
        sit = p.get("situation")
        tag = ("situation %s" % sit) if isinstance(sit, str) and sit \
            else "no situation tag"
        head = "- distance %.3f | document %s (%s)" % (
            p.get("distance", 0.0), p.get("doc_id"), tag)
        text = p.get("text")
        if text:
            block.append('%s: "%s"' % (head, vr.excerpt(text)))
        else:
            block.append(head + " (text not recovered from the pool)")
    return "\n".join(block)


def render_pairs(pairs, tagged_filter_used, pool_note, situation):
    if not pairs:
        return None
    block = [PAIRS_TITLE]
    if situation and not tagged_filter_used:
        block.append("note: no pool passage carries situation %s; the pooled "
                     "selection applies" % situation)
    if pool_note:
        block.append(pool_note)
    for i, (_score, _doc_id, text) in enumerate(pairs):
        block.append("Pair %d:" % (i + 1))
        block.append('- Good shape (from your pool): "%s"' % excerpt(text))
        block.append('- Synthetic AI-register counterexample (never copy '
                     'this): "%s"' % COUNTEREXAMPLES[i % len(COUNTEREXAMPLES)])
    return "\n".join(block)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="voice_brief.py",
        description="The /voice numeric brief builder (issue #173 wave 1): "
                    "plain-words drafting targets from the user's own bands, "
                    "plus bounded contrastive pool pairs. Zero model, zero "
                    "network, zero state; stdout only.")
    parser.add_argument("--situation", default=None,
                        help="the target's surface (for example blog, "
                             "linkedin, report); without the flag the pooled "
                             "band applies")
    args = parser.parse_args(argv)
    situation = ""
    if args.situation is not None:
        situation = args.situation.strip()
        if not situation:
            print("usage: --situation must name a situation (or omit the "
                  "flag for the pooled band)", file=sys.stderr)
            return 2

    blocks = []
    targets_built = retrieval_built = pairs_built = False

    bands = load_bands()
    applied, note = apply_band(bands, situation)
    targets = render_targets(applied, note, situation)
    if targets is not None:
        blocks.append(targets)
        targets_built = True
    else:
        blocks.append(SKIP_BANDS)

    records = pool_read()
    pool_note = None
    score_band = applied
    if records and score_band is None:
        score_band = band_from_pool(records)
        pool_note = ("note: no stored bands; the pairs score against the "
                     "pool's own vectors.")

    passages_block = render_passages(records, score_band)
    if passages_block is not None:
        blocks.append(passages_block)
        retrieval_built = True
    else:
        blocks.append(SKIP_RETRIEVAL)

    pairs, used_filter = ([], False)
    if records and score_band:
        pairs, used_filter = select_pairs(records, score_band, situation)
    pairs_block = render_pairs(pairs, used_filter, pool_note, situation)
    if pairs_block is not None:
        blocks.append(pairs_block)
        pairs_built = True
    else:
        blocks.append(SKIP_POOL)

    sys.stdout.write("\n\n".join(blocks) + "\n")
    return 0 if (targets_built or retrieval_built or pairs_built) else 3


if __name__ == "__main__":
    sys.exit(main())
