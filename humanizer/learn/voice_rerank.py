#!/usr/bin/env python3
"""voice_rerank.py: the /voice best-of-n rerank scorer (issue #173, wave 3,
item 5).

The opt-in /voice --best-of-n polish pass generates n candidate
rewrites (the flow's own model passes; the flow prints the cost line
before any of them) and hands the candidates to this scorer. One run =
one score table: the scorer reads the n draft files, scores each draft
by a documented three-component composite, prints the winner (rank 1)
and the full table in plain words, and exits. The flow feeds ONLY the
rank-1 winner to the gate. Stateless (writes nothing anywhere), zero
model tokens, zero network, deterministic (byte-identical output for
identical inputs). It never touches the gate path: gate.py,
voice_check.py, and voice_tells.py never read this module.

The composite (OWNED CONVENTION, see PROVENANCE.md; the owner confirms
the weights at mo-review):

    composite = W_BATTERY * battery_z + W_DELTA * voice_delta
                + W_CLF * classifier_swing

All three components read "lower = closer to the user's own voice",
the weights are equal (1.0 each: the plain sum of the available
components, each in its native unit), and an absent component
contributes 0 and carries its note in the table row:

  1. Battery z-distance. The draft measured with the battery report
     library (learn/voice_battery.py), scored against the user's own
     stored pooled bands (<learned>/state/voice-bands.json, the same
     resolver repair_rank.py uses): the mean absolute z over the rows
     with band sd > 0 and a finite draft value (the brief pair-scoring
     shape). No bands or no scoreable rows: the component drops with
     its note.
  2. Voice delta. Burrows' Delta of the draft against the learned
     profile (learn/voice_fit.py as a library: the profile's
     function_words section, the same math the fit table prints),
     honored with the fit table's own 500-word floor (below it the
     delta reads n/a, an owned floor of that tool). No profile, a
     profile under 2 documents, or no scoreable delta: the component
     drops with its note.
  3. Classifier swing. p_ai(draft) - voice_baseline, the trainer's own
     scoring math taken from repair_rank.py clf_score (the ranker
     replicates the trainer; the reranker reuses the ranker's
     replication, so the math has one source beside the trainer). Lower
     reads closer to the user's own baseline. No classifier artifact:
     the component drops with its note.

A draft with every component absent is not scoreable: it contributes
no composite, ranks after the scoreable drafts in input order, and its
row reads "not scoreable". When EVERY draft is unscoreable the run
answers exit 3 with one plain line.

Ordering: ascending composite; equal composites break by input order
(a stable sort).

Input: --draft FILE (repeatable) and/or --drafts-dir DIR (expands to
the sorted .md/.txt files of the directory, the voice_fit convention).
At most 5 drafts (usage error above); at least 2 (usage error below).
An unreadable draft file is a usage error.

Exit codes: 0 = the table printed (the winner is rank 1); 2 = usage
(fewer than 2 drafts, more than 5, a missing or unreadable draft, an
empty drafts dir, bad flags); 3 = nothing scoreable (one plain line).

Stdlib only (argparse, importlib.util, math, os, sys, pathlib). The
U+2014 character is banned in this repository's output; this module is
ASCII.
"""
import argparse
import importlib.util
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <plugin>/learn/
PLUGIN_DIR = HERE.parent                        # <plugin>/

# ---- composite weights (OWNED CONVENTION, confirmed at mo-review) ----
W_BATTERY = 1.0   # per z unit of battery distance
W_DELTA = 1.0     # per unit of Burrows' Delta
W_CLF = 1.0       # per unit of classifier swing (p_ai - baseline)

MAX_DRAFTS = 5                                   # the n cap
MIN_DRAFTS = 2                                   # best-of-n needs n >= 2

USAGE_FEW = ("usage: give at least 2 draft files (--draft FILE, repeatable, "
             "or --drafts-dir DIR)")
USAGE_MANY = "usage: at most %d drafts (got %%d); split the pass" % MAX_DRAFTS
USAGE_DRAFT = "usage: --draft FILE must point to a readable file"
USAGE_DIR = "usage: --drafts-dir DIR holds no .md/.txt files"
NOTHING_SCOREABLE = ("voice-rerank: nothing is scoreable in any draft (every "
                     "component is absent); run the learn tools to store "
                     "your bands, profile, or classifier.")

NOTE_NO_BANDS = "no voice bands stored"
NOTE_NO_ROWS = "no scoreable battery rows"
NOTE_NO_PROFILE = "no learned profile"
NOTE_NO_FLOOR = "under the 500-word delta floor"
NOTE_NO_DELTA = "no scoreable delta"
NOTE_NO_CLF = "no voice classifier stored"


def _load_plugin_module(name, rel):
    """One sibling plugin module by path (the gate's own importlib
    convention), or None when it cannot load (fail-open per use)."""
    try:
        spec = importlib.util.spec_from_file_location(name, PLUGIN_DIR / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


# ---- the learned-artifact handles (loaded once per run) --------------------

def load_handles():
    """The learned artifacts, loaded once per run, each fail-open:
    (rank_mod, fit_mod, battery, bands, clf, profile). Any of them can
    be None; its component then drops with its note."""
    rank_mod = _load_plugin_module("voice_rerank_rank", "learn/repair_rank.py")
    fit_mod = _load_plugin_module("voice_rerank_fit", "learn/voice_fit.py")
    battery = _load_plugin_module("voice_rerank_battery",
                                  "learn/voice_battery.py")
    bands = rank_mod.load_bands() if rank_mod else None
    clf = rank_mod.load_classifier() if rank_mod else None
    profile = None
    if fit_mod is not None:
        try:
            profile, _note = fit_mod.load_profile(fit_mod.learned_profile_path())
        except Exception:
            profile = None
    return rank_mod, fit_mod, battery, bands, clf, profile


# ---- the three components -------------------------------------------------

def battery_distance(battery, bands, draft):
    """Component 1: the mean absolute z of the draft against the user's
    own pooled bands (the brief pair-scoring shape). Returns
    (value_or_None, note_or_None)."""
    if not bands or battery is None:
        return None, NOTE_NO_BANDS
    try:
        acc = battery.scan(draft)
        vals = battery.values(acc)
    except Exception:
        return None, NOTE_NO_ROWS
    total, n = 0.0, 0
    for mid, st in bands.items():
        if not isinstance(st, dict):
            continue
        mean, sd = st.get("mean"), st.get("sd")
        if not (isinstance(mean, (int, float)) and not isinstance(mean, bool)
                and isinstance(sd, (int, float)) and not isinstance(sd, bool)
                and float(sd) > 0):
            continue
        val = vals.get(mid)
        if not (isinstance(val, (int, float)) and not isinstance(val, bool)
                and math.isfinite(float(val))):
            continue
        total += abs(float(val) - float(mean)) / float(sd)
        n += 1
    if not n:
        return None, NOTE_NO_ROWS
    return total / n, None


def voice_delta(fit_mod, profile, draft):
    """Component 2: Burrows' Delta of the draft against the learned
    profile, with the fit table's own 500-word floor. Returns
    (value_or_None, note_or_None)."""
    if fit_mod is None or profile is None:
        return None, NOTE_NO_PROFILE
    fw = profile.get("function_words")
    if not isinstance(fw, dict):
        return None, NOTE_NO_PROFILE
    if not (isinstance(fw.get("docs"), int) and fw["docs"] >= 2):
        return None, NOTE_NO_DELTA
    if len(fit_mod.words(draft)) < fit_mod.DELTA_MIN_WORDS:
        return None, NOTE_NO_FLOOR
    try:
        value, _n, _used = fit_mod.burrows_delta(draft, fw)
    except Exception:
        return None, NOTE_NO_DELTA
    if value is None:
        return None, NOTE_NO_DELTA
    return value, None


def classifier_swing(rank_mod, clf, draft):
    """Component 3: p_ai(draft) - voice_baseline (repair_rank.py
    clf_score). Returns (value_or_None, note_or_None)."""
    if rank_mod is None or clf is None:
        return None, NOTE_NO_CLF
    try:
        return float(rank_mod.clf_score(clf, draft)), None
    except Exception:
        return None, NOTE_NO_CLF


# ---- the table -------------------------------------------------------------

def score_drafts(drafts, handles):
    """Score every draft. Each row carries the draft path, the three
    (value, note) slots, and the composite (None when every component is
    absent; an absent component contributes 0 with its note)."""
    rank_mod, fit_mod, battery, bands, clf, profile = handles
    rows = []
    for path, text in drafts:
        b_val, b_note = battery_distance(battery, bands, text)
        d_val, d_note = voice_delta(fit_mod, profile, text)
        c_val, c_note = classifier_swing(rank_mod, clf, text)
        composite = 0.0
        if b_val is not None:
            composite += W_BATTERY * b_val
        if d_val is not None:
            composite += W_DELTA * d_val
        if c_val is not None:
            composite += W_CLF * c_val
        scoreable = b_val is not None or d_val is not None or c_val is not None
        rows.append({"path": path, "battery": (b_val, b_note),
                     "delta": (d_val, d_note), "clf": (c_val, c_note),
                     "composite": composite if scoreable else None})
    return rows


def _slot(value, fmt, note):
    if value is None:
        return "absent (%s)" % note
    shown = fmt % value
    if shown.strip("-").strip(".").strip("0") == "":
        shown = fmt % 0.0  # never print a signed zero
    return shown


def render(rows):
    """The stdout text: the summary line, then one line per draft. The
    order is already final here: scoreable drafts ascending composite
    (ties in input order), then the unscoreable drafts in input order."""
    n = len(rows)
    out = ["best-of-n: %d drafts scored (composite = battery z + voice delta "
           "+ classifier swing; equal weights, lower = closer). Rank 1 wins "
           "and goes to the gate." % n]
    for i, row in enumerate(rows):
        slots = ["rank %d" % (i + 1)]
        slots.append("battery %s" % _slot(row["battery"][0], "%.2f z",
                                          row["battery"][1]))
        slots.append("voice delta %s" % _slot(row["delta"][0], "%.2f",
                                              row["delta"][1]))
        slots.append("classifier %s" % _slot(row["clf"][0], "%.3f",
                                             row["clf"][1]))
        if row["composite"] is None:
            slots.append("composite not scoreable")
        else:
            slots.append("composite %.3f" % row["composite"])
        slots.append(row["path"])
        out.append(" | ".join(slots))
    return "\n".join(out) + "\n"


def order_rows(rows):
    """Scoreable drafts first, ascending composite with ties in input
    order (a stable sort); unscoreable drafts keep input order after
    them."""
    scoreable = [r for r in rows if r["composite"] is not None]
    unscoreable = [r for r in rows if r["composite"] is None]
    scoreable.sort(key=lambda r: r["composite"])   # stable: input order on ties
    return scoreable + unscoreable


def collect_drafts(args):
    """The draft list in the documented order: every --draft file in flag
    order, then each --drafts-dir's sorted .md/.txt files. Returns
    (drafts, err): drafts are (path, text) pairs; err is a usage message
    or None."""
    paths = list(args.draft or [])
    for d in (args.drafts_dir or []):
        p = Path(d).expanduser()
        found = []
        if p.is_dir():
            found = [f for f in sorted(p.rglob("*"))
                     if f.is_file() and f.suffix.lower() in (".md", ".txt")]
        if not found:
            return None, USAGE_DIR
        paths.extend(found)
    if len(paths) < MIN_DRAFTS:
        return None, USAGE_FEW
    if len(paths) > MAX_DRAFTS:
        return None, USAGE_MANY % len(paths)
    drafts = []
    for p in paths:
        f = Path(p).expanduser()
        if not f.is_file():
            return None, USAGE_DRAFT
        try:
            drafts.append((str(f), f.read_text(encoding="utf-8",
                                               errors="replace")))
        except Exception:
            return None, USAGE_DRAFT
    return drafts, None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="voice_rerank.py",
        description="The /voice best-of-n rerank scorer (issue #173 wave 3, "
                    "item 5): scores n candidate drafts by the documented "
                    "three-component composite (battery z-distance + "
                    "Burrows' Delta + classifier swing) and names the "
                    "winner. Zero model, zero network, zero state; stdout "
                    "only.")
    parser.add_argument("--draft", action="append", default=None,
                        help="one candidate draft file (repeatable, "
                             "at most %d)" % MAX_DRAFTS)
    parser.add_argument("--drafts-dir", action="append", default=None,
                        help="a directory of candidate drafts (sorted "
                             ".md/.txt files)")
    args = parser.parse_args(argv)
    if not args.draft and not args.drafts_dir:
        print(USAGE_FEW, file=sys.stderr)
        return 2
    drafts, err = collect_drafts(args)
    if err:
        print(err, file=sys.stderr)
        return 2

    handles = load_handles()
    rows = score_drafts(drafts, handles)
    if all(r["composite"] is None for r in rows):
        print(NOTHING_SCOREABLE)
        return 3
    sys.stdout.write(render(order_rows(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
