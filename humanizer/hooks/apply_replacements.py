#!/usr/bin/env python3
"""apply_replacements.py: the byte-exact splice for the model's residual
pass (wave 5; protected-capture pre-check wave 6).

After the mechanical repair pass (hooks/repair.py), the /voice flow hands
only the residual named lines to the model under the repair-all-named
law. The model returns replacement PHRASES for those named lines - not a
rewritten draft - and this script splices them byte-exactly: the model's
pass becomes phrase-scale instead of draft-scale. Before anything
splices, a deterministic protected-capture pre-check (preserve.py's own
shapes) rejects any record that would delete a protected number capture
or cut through a protected span: the preserve "lost number" rejection
moves BEFORE the revision round burns instead of after (wave 6, AM-16).
preserve.py still guards the result, exactly as after a model pass
today.

Usage:
  python -I apply_replacements.py --draft <draft.txt> --replacements <replacements.json> [--out <path>]

  --draft          the current draft text. Required.
  --replacements   a JSON array of replacement records, each
                       {"offset": <int>, "old": <str>, "new": <str>}
                   where offset locates `old` in the draft. Offsets are
                   character offsets in the UTF-8-decoded draft text (the
                   same offset space repair.py, repair_rank.py
                   --offsets, and Python string slicing use). Required.
  --out            where the spliced copy lands. Default: in place, over
                   the draft.

The splice law:
  1. Records apply in DESCENDING offset order.
  2. Each `old` must match text[offset:offset+len(old)] on the CURRENT
     text exactly (character for character), checked before that record
     is applied.
  3. Protected-capture pre-check (wave 6, AM-16), per record, AFTER the
     offset match and BEFORE the record applies:
       a. Number captures: preserve.py's own RE_NUMBER (imported, the
          single source of truth) runs over the old span and over the
          new span; the captures compare as multisets. A capture present
          in the old span with no copy left in the new span rejects the
          record (a deleted or changed number). ADDING a number is safe
          (a surplus new capture never rejects).
       b. Span intersection: either span (the old span [offset,
          offset+len(old)) or the new span [offset, offset+len(new)),
          same start) intersecting a link, bold, code, heading, or
          citation span of the CURRENT text (preserve.py's RE_LINK,
          RE_BOLD, RE_CODE, RE_HEADING, RE_CIT_BRACKET, RE_CIT_PAREN)
          rejects the record. Fenced blocks stay out of scope here
          exactly as in preserve.py's own scan.
     The first offending record in descending application order exits 2
     with one plain stderr line naming the record's index in the JSON
     array (0-based) and the capture class; nothing is written. Records
     pass or fail whole: there is no partial splice.
  4. All-or-nothing: the file writes only after every record verified
     and applied in memory. Any mismatch (wrong offset, stale `old`, or
     two records whose spans overlap so the later application invalidates
     the earlier verification) or any protected-capture rejection exits 2
     with one plain line on stderr and writes NOTHING: a record failing
     the protected check leaves the file untouched, like a mismatch.
  5. Byte-exact everywhere else: the draft reads and writes with
     newline="" (EOLs preserved byte-for-byte) and encoding utf-8
     (errors="replace"; an undecodable byte becomes U+FFFD on read, the
     same convention as every hook in this plugin).
  6. Fail-safe loader: the pre-check reads preserve.py from beside this
     script (importlib, the gate.py loading pattern, so the tool keeps
     running under -I). If that load fails, the splice refuses to run:
     exit 2 with one usage line. The guard never degrades silently.

Output (stdout, plain lines, deterministic, no timestamps):
  applied <n> replacements to "<draft>"
  wrote: "<out path>"

Exit codes: 0 = applied (the n records landed); 2 = usage, mismatch, or
protected-capture rejection (a missing or unreadable file, JSON that is
not an array of well-formed records, a mismatch under the splice law, a
record that fails the protected-capture pre-check, or a preserve.py
load failure). Deterministic: same inputs, same output bytes, every run.

Zero model tokens, zero state, zero gate-path involvement. Stdlib only
(argparse, collections, importlib.util, json, os, sys, pathlib).
"""
import argparse
import importlib.util
import json
import os
import sys
from collections import Counter
from pathlib import Path

# The protected shapes live in preserve.py (single source of truth): the
# pre-check imports the module beside this script instead of restating
# any regex. importlib with an absolute sibling path keeps the tool
# runnable under -I (the script directory is not on sys.path there); the
# gate.py loading pattern, with the sticky _PRESERVE_OK flag so a failed
# load refuses the splice instead of silently skipping the guard.
_HERE = os.path.dirname(os.path.abspath(__file__))
_preserve_spec = importlib.util.spec_from_file_location(
    "preserve", os.path.join(_HERE, "preserve.py"))
preserve = importlib.util.module_from_spec(_preserve_spec)
try:
    _preserve_spec.loader.exec_module(preserve)
    _PRESERVE_OK = True
except Exception:
    _PRESERVE_OK = False

# Span classes and their preserve regexes, in the fixed check order; the
# citation class reads both citation shapes (preserve CATEGORIES carries
# one "citation" class over two regexes).
_SPAN_CLASSES = (
    ("link", (preserve.RE_LINK,)),
    ("bold", (preserve.RE_BOLD,)),
    ("code", (preserve.RE_CODE,)),
    ("heading", (preserve.RE_HEADING,)),
    ("citation", (preserve.RE_CIT_BRACKET, preserve.RE_CIT_PAREN)),
) if _PRESERVE_OK else ()


def read_text(path):
    with Path(path).open("r", encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def write_text(path, text):
    with Path(path).open("w", encoding="utf-8", errors="replace", newline="") as f:
        f.write(text)


def parse_replacements(path):
    """The records from --replacements: a JSON array of
    {"offset": int, "old": str, "new": str}, or None (anything else)."""
    try:
        raw = Path(path).expanduser().read_text(encoding="utf-8",
                                                errors="replace")
    except Exception:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, list):
        return None
    for rec in data:
        if not isinstance(rec, dict):
            return None
        if not isinstance(rec.get("offset"), int) or isinstance(rec.get("offset"), bool):
            return None
        if not isinstance(rec.get("old"), str) or not isinstance(rec.get("new"), str):
            return None
    return data


def protected_violation(work, off, old, new):
    """The protected-capture pre-check for one record (wave 6, AM-16):
    None = the record is clean; otherwise the capture class of the first
    violation, as a plain string ("number", "link", "bold", "code",
    "heading", "citation"). Deterministic: the number captures compare
    first (preserve.py RE_NUMBER over the old span vs the new span, as
    multisets; a LOST capture rejects, an added capture is safe), then
    the span classes run in the fixed link/bold/code/heading/citation
    order, each record span [off, off + len(span)) checked against every
    shape span of the current text."""
    lost = Counter(preserve.RE_NUMBER.findall(work[off:off + len(old)]))
    lost.subtract(preserve.RE_NUMBER.findall(new))
    if +lost:
        return "number"
    end = off + max(len(old), len(new))
    for name, rxs in _SPAN_CLASSES:
        for rx in rxs:
            for m in rx.finditer(work):
                if m.start() < end and off < m.end():
                    return name
    return None


def splice(text, records):
    """The descending-order splice with per-record verification against
    the current text, then the protected-capture pre-check (offset match
    first, then the pre-check, per record, fail-fast at the first
    offending record in application order). Returns (new_text, None),
    or (None, err): err = ("mismatch", index) for the splice law's
    offset/match failures, ("protected", index, class) for a rejected
    pre-check - index is the record's position in the records array
    (0-based). All-or-nothing: the caller writes only a non-None result,
    so a protected rejection leaves the file untouched like a
    mismatch."""
    work = text
    for idx in sorted(range(len(records)),
                      key=lambda i: records[i]["offset"], reverse=True):
        rec = records[idx]
        off = rec["offset"]
        old = rec["old"]
        if off < 0 or off > len(work) or work[off:off + len(old)] != old:
            return None, ("mismatch", idx)
        cls = protected_violation(work, off, old, rec["new"])
        if cls:
            return None, ("protected", idx, cls)
        work = work[:off] + rec["new"] + work[off + len(old):]
    return work, None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="apply_replacements.py",
        description="The byte-exact splice: applies the model's replacement "
                    "phrases to the named residual lines without ever "
                    "touching another byte.")
    parser.add_argument("--draft", required=True, help="the current draft text")
    parser.add_argument("--replacements", required=True,
                        help='JSON array of {"offset", "old", "new"} records')
    parser.add_argument("--out", default=None,
                        help="output path (default: in place over the draft)")
    args = parser.parse_args(argv)

    draft_path = Path(args.draft).expanduser()
    if not draft_path.is_file():
        print("usage: --draft FILE must point to a readable draft file",
              file=sys.stderr)
        return 2
    try:
        draft = read_text(str(draft_path))
    except Exception:
        print("usage: --draft FILE must point to a readable draft file",
              file=sys.stderr)
        return 2
    records = parse_replacements(args.replacements)
    if records is None:
        print("usage: --replacements FILE must be a JSON array of "
              '{"offset": int, "old": str, "new": str} records',
              file=sys.stderr)
        return 2
    out_path = Path(args.out).expanduser() if args.out else draft_path
    if not out_path.parent.is_dir():
        print("usage: --out FILE must land in an existing directory",
              file=sys.stderr)
        return 2
    if not _PRESERVE_OK:
        # The guard never degrades silently: without preserve.py's own
        # shapes the protected-capture pre-check cannot run, so the
        # splice refuses (usage-class failure, deterministic).
        print("usage: the preserve module beside this hook failed to "
              "load; the protected-capture pre-check cannot run",
              file=sys.stderr)
        return 2

    spliced, err = splice(draft, records)
    if spliced is None:
        if err is not None and err[0] == "protected":
            print("splice: replacement record %d touches protected %s "
                  "captures; nothing written (all-or-nothing)"
                  % (err[1], err[2]), file=sys.stderr)
        else:
            print("splice: a replacement did not match the draft at its "
                  "offset; nothing written (all-or-nothing)", file=sys.stderr)
        return 2
    try:
        write_text(str(out_path), spliced)
    except Exception:
        print("usage: cannot write %s" % out_path, file=sys.stderr)
        return 2
    print('applied %d replacements to "%s"' % (len(records), str(draft_path)))
    print('wrote: "%s"' % out_path)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass
    sys.exit(main())
