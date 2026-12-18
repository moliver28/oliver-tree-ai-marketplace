#!/usr/bin/env python3
"""edit_learning.py: post-hoc edit learning for the humanizer (Tier 2, ruling 2, zero-LLM).

When the user edited a delivered copy by hand, teach the plugin from the pair:

    python3 edit_learning.py <edited-file> <delivered-original-file> [--learned-dir DIR]

Two-argument contract (both required):
1. The delivered original's sha256 is matched against learned/deliveries.log
   column 2. /voice appends one line there after every successful non-dry
   delivery: "<date>\\t<sha256(delivered)>\\t<target id/path>" (a shell append,
   zero model tokens, in addition to the phrases.log line that stays
   verbatim-input). No matching hash -> one line, nothing learned:
   "no matching delivery recorded; nothing learned".
2. Edit magnitude = changed-token share from difflib.SequenceMatcher opcodes
   over word tokens: matched = tokens inside equal blocks; share = (1 -
   matched / max(1, max(before_tokens, after_tokens))) * 100, rounded to one
   decimal — the share of the larger token stream that changed, bounded to
   0-100%. (difflib unified-diff machinery, magnitude only; the pair is stored
   whole, never the diff.)
3. share > 15% -> substantial: BEFORE is written to
   learned/edit-delta/before/<sha256(AFTER)>.txt and AFTER to
   learned/edit-delta/after/<sha256(AFTER)>.txt (classifier negative /
   positive; retrain pending). share <= 15% -> light: AFTER is copied to
   learned/edit-delta/light/<sha256(AFTER)>.txt and THAT durable path joins
   learned/clean-corpus-index.txt as "<path>\\tedit-confirmed" (durable copy, so
   index entries survive moves of the user's original file); BEFORE discarded.
4. One line out, e.g. "learned: substantial edit (34% changed) -> classifier
   retrain pending" / "learned: light edit (6% changed) -> corpus updated".
   Never mentions model tokens.

learn_run(before_text, after_text, learned_dir) is the importable core
(scripts/verify.py exercises it without the CLI); append_delivery() writes the
deliveries.log line for tools and tests. Every step is deterministic; identical
inputs produce identical files (re-runs overwrite the same content, and an
already-indexed light edit is not duplicated).

Delivery ledger (issue: learn after every use). Every text the plugin delivers
or gates is recorded: learned/delivered/<sha256>.txt plus one deliveries.log
line. The ledger holds the newest LEDGER_CAP texts; it deletes older texts and
their log lines. A correction names one entry by any hash prefix of 8 or more
characters. Phrase learning: an edit's removed word 2-grams to 5-grams
(stopword-only spans excluded, 8-word span cap) count once per distinct AFTER
text; PROMOTE_AT distinct edits promote a phrase to a whole-phrase rule in the
shared state file (the "learn" source). One learning system, one state file.

CLI rows (each zero-model):
    --record TARGET FILE     store a delivered text in the ledger
    --list [N]               show the newest N recorded deliveries (default 5)
    --candidates HASH FILE   print the phrases the edit removed (no writes)
    --learn HASH FILE        run the learning step against a stored delivery
    --ban PHRASE             ban one phrase now (owner rule; no delivery needed)
    EDITED DELIVERED         the two-argument pair contract (unchanged)

Exit codes: 0 = processed (or the defined no-match case); 2 = bad arguments.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent          # humanizer/learn/
PLUGIN_DIR = HERE.parent                        # humanizer/

WORD_RE = re.compile(r"[A-Za-z0-9']+", re.UNICODE)
SUBSTANTIAL_ABOVE_PCT = 15.0
DELIVERIES_LOG = "deliveries.log"
CLEAN_CORPUS_INDEX = "clean-corpus-index.txt"
PROVENANCE_TAG = "edit-confirmed"
PHRASES_FILE = "edit-phrases.json"   # phrase -> sha256 list of the AFTER texts that removed it
PROMOTE_AT = 2                       # distinct edits that remove a phrase before it becomes a rule
MAX_SPAN = 8                         # an edit span longer than this is a rewrite, not a phrase
STOP = frozenset("the a an and or but of to in on for with is are was were it this that we i you at as by be".split())
sys.path.insert(0, str(PLUGIN_DIR / "hooks"))


def _learned_dir():
    """Per-user learned-artifact directory: the shared hooks/voice_tells.py
    resolution chain (VOICE_LEARNED_DIR, then CLAUDE_PLUGIN_DATA/learned,
    then the legacy plugin-dir learned/ with one stderr note)."""
    from voice_tells import learned_dir
    return learned_dir()


def delivery_hash(text):
    """sha256 hexdigest of a delivered text (deliveries.log column 2)."""
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def append_delivery(learned, date, dhash, target):
    """Append one deliveries.log line (tools + tests; the /voice command
    appends the same format with a plain shell redirect). Appends retry
    briefly when an atomic prune replace races the open on Windows; a
    persistent race skips the line with one stderr note, never a crash."""
    log = Path(learned) / DELIVERIES_LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    for _try in range(3):
        try:
            with open(log, "a", encoding="utf-8") as f:
                f.write(f"{date}\t{dhash}\t{target}\n")
            return
        except PermissionError:
            time.sleep(0.02)
    print("deliveries.log append skipped: concurrent prune race", file=sys.stderr)


def find_delivery(learned, dhash):
    """ deliveries.log row for a delivered-text hash, or None. Tolerates
    trailing columns; a malformed line (fewer than 2 columns) is skipped."""
    log = Path(learned) / DELIVERIES_LOG
    if not log.is_file():
        return None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        cols = line.split("\t")
        if len(cols) >= 2 and cols[1].strip() == dhash:
            return cols
    return None


def changed_share(before_text, after_text):
    """Changed-token share in percent (see module docstring for the exact
    definition; difflib.SequenceMatcher opcodes over word tokens, bounded to
    0-100)."""
    before = WORD_RE.findall(before_text)
    after = WORD_RE.findall(after_text)
    sm = difflib.SequenceMatcher(None, before, after, autojunk=False)
    matched = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            matched += i2 - i1
    return round((1.0 - matched / max(1, max(len(before), len(after)))) * 100.0, 1)


def classify_edit(before_text, after_text):
    """{"changed_pct": float, "substantial": bool} — share > 15% is substantial."""
    share = changed_share(before_text, after_text)
    return {"changed_pct": share, "substantial": share > SUBSTANTIAL_ABOVE_PCT}


def removed_phrases(before_text, after_text):
    """Word 2-grams to 5-grams that the edit removed or replaced and that AFTER no longer holds."""
    b, a = WORD_RE.findall(before_text), WORD_RE.findall(after_text)
    after_l = " " + " ".join(w.lower() for w in a) + " "
    out = set()
    for tag, i1, i2, _j1, _j2 in difflib.SequenceMatcher(None, b, a, autojunk=False).get_opcodes():
        if tag not in ("delete", "replace") or i2 - i1 > MAX_SPAN:
            continue
        span = [w.lower() for w in b[i1:i2]]
        for n in range(2, min(5, len(span)) + 1):
            for s in range(len(span) - n + 1):
                g = span[s:s + n]
                if not all(w in STOP for w in g) and " " + " ".join(g) + " " not in after_l:
                    out.add(" ".join(g))
    return out


def add_rule(phrase, source, label):
    """Append a whole-phrase rule to the runtime state file (the issue #5 loader contract).
    Returns False when the rule is already there or the state file is unusable."""
    from voice_tells import state_path
    pat = "(?i)\\b" + "\\s+".join(re.escape(w) for w in phrase.split()) + "\\b"
    p = state_path()
    try:
        st = json.loads(p.read_text("utf-8")) if p.is_file() else {"format": 1, "sources": {}}
        rules = st.setdefault("sources", {}).setdefault(source, {}).setdefault("patterns", [])
    except (ValueError, AttributeError):
        return False
    if any(r.get("pattern") == pat for r in rules):
        return False
    rules.append({"pattern": pat, "label": label})
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    return True


def promote_phrases(learned, phrases, after_hash):
    """Count each removed phrase once per distinct edit; promote at PROMOTE_AT. Returns the promoted phrases.
    A corrupt or non-object file resets to an empty ledger with one plain line."""
    f = Path(learned) / PHRASES_FILE
    try:
        seen = json.loads(f.read_text("utf-8")) if f.is_file() else {}
        if not isinstance(seen, dict):
            raise ValueError("edit-phrases.json is not a JSON object")
    except ValueError:
        print("edit-phrases.json was unreadable; starting a fresh phrase ledger")
        seen = {}
    promoted = []
    for ph in sorted(phrases):
        hashes = seen.setdefault(ph, [])
        if after_hash not in hashes:
            hashes.append(after_hash)
        if len(hashes) == PROMOTE_AT and add_rule(ph, "learn", "'%s' (learned from your edits)" % ph):
            promoted.append(ph)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(seen, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, f)
    return promoted


def learn_run(before_text, after_text, learned):
    """Core edit-learning step (importable, deterministic). Returns
    {"status": "no_match" | "substantial" | "light", "changed_pct": float|None,
     "message": one line, "paths": [written files]}."""
    learned = Path(learned)
    dhash = delivery_hash(before_text)
    hit = find_delivery(learned, dhash)
    if hit is None:
        return {"status": "no_match", "changed_pct": None,
                "message": "no matching delivery recorded; nothing learned", "paths": []}
    share = changed_share(before_text, after_text)
    after_hash = delivery_hash(after_text)
    promoted = promote_phrases(learned, removed_phrases(before_text, after_text), after_hash)
    note = "; rule learned: " + ", ".join("'%s'" % x for x in promoted) if promoted else ""
    if share > SUBSTANTIAL_ABOVE_PCT:
        before_path = learned / "edit-delta" / "before" / f"{after_hash}.txt"
        after_path = learned / "edit-delta" / "after" / f"{after_hash}.txt"
        for p, content in ((before_path, before_text), (after_path, after_text)):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return {"status": "substantial", "changed_pct": share,
                "message": f"learned: substantial edit ({share:g}% changed) -> classifier retrain pending" + note,
                "paths": [str(before_path), str(after_path)]}
    light_dir = learned / "edit-delta" / "light"
    light_dir.mkdir(parents=True, exist_ok=True)
    light_path = light_dir / f"{after_hash}.txt"
    light_path.write_text(after_text, encoding="utf-8")
    index = learned / CLEAN_CORPUS_INDEX
    index.parent.mkdir(parents=True, exist_ok=True)
    existing = set()
    if index.is_file():
        for line in index.read_text(encoding="utf-8", errors="replace").splitlines():
            cols = line.split("\t")
            if cols:
                existing.add(cols[0].strip())
    line = f"{light_path}\t{PROVENANCE_TAG}"
    if str(light_path) not in existing:  # already indexed: no duplicate line
        with open(index, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    return {"status": "light", "changed_pct": share,
            "message": f"learned: light edit ({share:g}% changed) -> corpus updated" + note,
            "paths": [str(light_path), str(index)]}


LEDGER = "delivered"    # one <sha256>.txt per recorded delivery; the newest LEDGER_CAP entries are kept
LEDGER_CAP = 200


def _read(path):
    return Path(path).expanduser().read_text(encoding="utf-8", errors="replace")


def record_delivery(learned, text, target):
    """Store a delivered text so a later /voice correct can name it. Called by /voice (--record)
    and by the hook adapter for every gated text, pass or block. Zero model tokens. Returns the sha256."""
    learned = Path(learned)
    h = delivery_hash(text)
    store = learned / LEDGER
    store.mkdir(parents=True, exist_ok=True)
    (store / (h + ".txt")).write_text(text, encoding="utf-8")
    append_delivery(learned, time.strftime("%Y-%m-%dT%H:%M:%S"), h, target)
    log = learned / DELIVERIES_LOG
    rows = log.read_text(encoding="utf-8", errors="replace").splitlines()
    keep = rows[-LEDGER_CAP:]
    kept = {r.split("\t")[1] for r in keep if r.count("\t") >= 2}
    for old in rows[:-LEDGER_CAP]:
        cols = old.split("\t")
        if len(cols) >= 2 and cols[1] not in kept:
            (store / (cols[1] + ".txt")).unlink(missing_ok=True)
    if len(rows) > LEDGER_CAP:
        # Atomic prune (issue-law: one writer per run, atomic replace). The
        # append above already landed, so a concurrent writer loses at most
        # one prune; a crash mid-rewrite never truncates the log.
        tmp = log.with_suffix(".log.tmp")
        tmp.write_text("\n".join(keep) + "\n", encoding="utf-8")
        for _try in range(3):
            try:
                os.replace(tmp, log)
                break
            except PermissionError:
                time.sleep(0.02)
        else:
            tmp.unlink(missing_ok=True)
    return h


def stored_text(learned, prefix):
    """Stored text for a hash prefix (at least 8 characters), or None when absent or ambiguous."""
    if len(prefix) < 8:
        return None
    hits = list((Path(learned) / LEDGER).glob(prefix + "*.txt"))
    return _read(hits[0]) if len(hits) == 1 else None


def list_deliveries(learned, n=5):
    """The last n recorded deliveries, newest first: short hash, time, target, first line of text."""
    log = Path(learned) / DELIVERIES_LOG
    if not log.is_file():
        return []
    rows = [r.split("\t") for r in log.read_text(encoding="utf-8", errors="replace").splitlines()]
    out = []
    for c in [c for c in rows if len(c) >= 2][-n:][::-1]:
        f = Path(learned) / LEDGER / (c[1] + ".txt")
        lines = _read(f).strip().splitlines() if f.is_file() else []
        preview = lines[0][:70] if lines else "(text not stored)"
        out.append("%s  %s  %s  %s" % (c[1][:12], c[0], c[2] if len(c) > 2 else "-", preview))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("edited", nargs="?", help="the file the user edited by hand (AFTER)")
    ap.add_argument("delivered", nargs="?", help="the original delivered copy (BEFORE; a file or saved paste)")
    ap.add_argument("--learned-dir", default=None,
                    help="learned-artifact directory (default: the plugin's learned/, VOICE_LEARNED_DIR overrides)")
    ap.add_argument("--ban", metavar="PHRASE", help="ban one phrase now (owner rule); no delivery needed")
    ap.add_argument("--record", nargs=2, metavar=("TARGET", "FILE"), help="store a delivered text in the ledger")
    ap.add_argument("--list", nargs="?", const=5, type=int, metavar="N", help="show the last N recorded deliveries")
    ap.add_argument("--candidates", nargs=2, metavar=("HASH", "EDITED"),
                    help="phrases an edit removed from a recorded delivery (no writes)")
    ap.add_argument("--learn", nargs=2, metavar=("HASH", "EDITED"),
                    help="learn from an edit of a recorded delivery")
    a = ap.parse_args(argv)
    learned = Path(a.learned_dir).expanduser() if a.learned_dir else _learned_dir()
    if a.ban:
        print("banned: %s" % a.ban if add_rule(a.ban, "owner", "'%s' (banned by you)" % a.ban)
              else "already banned or state file unusable")
        return 0
    if a.record:
        target, path = a.record
        print("recorded: %s" % record_delivery(learned, _read(path), target)[:12])
        return 0
    if a.list is not None:
        print("\n".join(list_deliveries(learned, a.list)) or "no deliveries recorded")
        return 0
    if a.candidates or a.learn:
        h, path = a.candidates or a.learn
        before = stored_text(learned, h)
        if before is None:
            print("no stored text for %s (run --list)" % h)
            return 0
        after = _read(path)
        if a.candidates:
            print("\n".join(sorted(removed_phrases(before, after))) or "no phrase removed")
            return 0
        print(learn_run(before, after, learned)["message"])
        return 0
    if not (a.edited and a.delivered):
        ap.error("give edited and delivered, or one of --ban, --record, --list, --candidates, --learn")
    for p in (Path(a.edited).expanduser(), Path(a.delivered).expanduser()):
        if not p.is_file():
            print(f"missing file: {p}", file=sys.stderr)
            return 2
    print(learn_run(_read(a.delivered), _read(a.edited), learned)["message"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
