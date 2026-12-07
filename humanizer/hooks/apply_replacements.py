#!/usr/bin/env python3
"""apply_replacements.py: the byte-exact splice for the model's residual
pass (wave 5).

After the mechanical repair pass (hooks/repair.py), the /voice flow hands
only the residual named lines to the model under the repair-all-named
law. The model returns replacement PHRASES for those named lines - not a
rewritten draft - and this script splices them byte-exactly: the model's
pass becomes phrase-scale instead of draft-scale. preserve.py still
guards the result, exactly as after a model pass today.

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
  3. All-or-nothing: the file writes only after every record verified
     and applied in memory. Any mismatch (wrong offset, stale `old`, or
     two records whose spans overlap so the later application invalidates
     the earlier verification) exits 2 with one plain line on stderr and
     writes NOTHING.
  4. Byte-exact everywhere else: the draft reads and writes with
     newline="" (EOLs preserved byte-for-byte) and encoding utf-8
     (errors="replace"; an undecodable byte becomes U+FFFD on read, the
     same convention as every hook in this plugin).

Output (stdout, plain lines, deterministic, no timestamps):
  applied <n> replacements to "<draft>"
  wrote: "<out path>"

Exit codes: 0 = applied (the n records landed); 2 = usage or mismatch
(a missing or unreadable file, JSON that is not an array of well-formed
records, a mismatch under the splice law). Deterministic: same inputs,
same output bytes, every run.

Zero model tokens, zero state, zero gate-path involvement. Stdlib only
(argparse, json, sys, pathlib).
"""
import argparse
import json
import sys
from pathlib import Path


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", errors="replace", newline="") as f:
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


def splice(text, records):
    """The descending-order splice with per-record verification against
    the current text. Returns the new text, or None on any mismatch
    (all-or-nothing: the caller writes only a non-None result)."""
    work = text
    for rec in sorted(records, key=lambda r: r["offset"], reverse=True):
        off = rec["offset"]
        old = rec["old"]
        if off < 0 or off > len(work) or work[off:off + len(old)] != old:
            return None
        work = work[:off] + rec["new"] + work[off + len(old):]
    return work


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

    spliced = splice(draft, records)
    if spliced is None:
        print("splice: a replacement did not match the draft at its offset; "
              "nothing written (all-or-nothing)", file=sys.stderr)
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
