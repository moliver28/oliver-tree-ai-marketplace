#!/usr/bin/env python3
"""lm_derive.py: derive the user-local Loughran-McDonald category table.

The LM master dictionary is fetched by the user from SRAF (Software
Repository for Accounting and Finance, University of Notre Dame). It is
never committed to this repository: this deriver reads the fetched CSV and
writes a small category table under the learned-state directory, which the
battery's LM rows (L9-17 to L9-20) read. See lm-LICENSE.txt for the terms
and the citation.

Input CSV: the SRAF master dictionary. The deriver finds the Word column by
name and the category columns by name:

  uncertainty  <- Uncertainty
  litigious    <- Litigious
  constraining <- Constraining
  modal        <- Strong_Modal + Weak_Modal (or a single Modal column)

A row joins a category when that category's column carries a value above 0
(a count). Negative values are removal flags (the per-year columns of the
master dictionary) and never count; empty cells never count. Year columns
are ignored: the category summary columns carry the current membership.

Usage:
  lm_derive.py <csv> [--out PATH] [--check]

--check validates the fetched CSV (Word column, category columns, row-count
sanity) and writes nothing. The default output is
<learned dir>/lm-derived.json, where <learned dir> is $VOICE_LEARNED_DIR or
the plugin's learned/ directory.

Exit codes: 0 = wrote the table (or the check passed); 2 = bad usage, an
unreadable CSV, or a CSV that fails the check.
"""
import argparse
import csv
import hashlib
import json
import os
import pathlib
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MIN_ROWS = 1000
CATEGORY_COLUMNS = (
    ("uncertainty", ("uncertainty",)),
    ("litigious", ("litigious",)),
    ("constraining", ("constraining",)),
    ("modal", ("strong_modal", "weak_modal", "modal")),
)


def learned_dir():
    return os.environ.get("VOICE_LEARNED_DIR") or os.path.join(HERE, "..", "learned")


def norm_header(name):
    return (name or "").strip().lower().replace(" ", "_")


def sha256_file(path):
    h = hashlib.sha256()
    with pathlib.Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    """(header map, data rows) with the BOM stripped and blank rows dropped."""
    with pathlib.Path(path).open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            return {}, []
        hmap = {}
        for i, name in enumerate(header):
            hmap.setdefault(norm_header(name), i)
        rows = [r for r in reader if any(cell.strip() for cell in r)]
    return hmap, rows


def cell(row, idx):
    return row[idx].strip() if idx is not None and idx < len(row) else ""


def number(raw):
    """The cell as a float, or None when empty or not a number."""
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def category_indexes(hmap):
    out = {}
    for cat, names in CATEGORY_COLUMNS:
        idxs = [hmap[name] for name in names if name in hmap]
        if idxs:
            out[cat] = idxs
    return out


def derive(hmap, rows):
    """{category: sorted word list}; a word joins a category when any of its
    columns carries a value above 0."""
    wi = hmap.get("word")
    cats = category_indexes(hmap)
    members = {cat: set() for cat in cats}
    seen = 0
    unparsed = 0
    for row in rows:
        word = cell(row, wi).lower()
        if not word:
            continue
        seen += 1
        for cat, idxs in cats.items():
            vals = []
            for i in idxs:
                raw = cell(row, i)
                v = number(raw)
                if raw and v is None:
                    unparsed += 1
                    continue
                if v is not None:
                    vals.append(v)
            if any(v > 0 for v in vals):
                members[cat].add(word)
    return {cat: sorted(words) for cat, words in members.items()}, seen, unparsed


def check(path):
    """Validate the fetched CSV without writing. Returns the exit code."""
    if not os.path.isfile(path):
        print("lm csv check: FAIL  file not found: %s" % path, file=sys.stderr)
        return 2
    hmap, rows = read_csv(path)
    problems = []
    if "word" not in hmap:
        problems.append("no Word column")
    cats = category_indexes(hmap)
    missing = [cat for cat, _names in CATEGORY_COLUMNS if cat not in cats]
    words, seen, unparsed = derive(hmap, rows)
    if seen < MIN_ROWS:
        problems.append("row-count sanity: %d word rows, at least %d expected"
                        % (seen, MIN_ROWS))
    if unparsed:
        problems.append("%d category cells are not numbers" % unparsed)
    if problems:
        print("lm csv check: FAIL  " + "; ".join(problems), file=sys.stderr)
        return 2
    print("lm csv check: OK  %d data rows, %d word rows, sha256 %s"
          % (len(rows), seen, sha256_file(path)))
    print("  category columns: " + ", ".join(
        "%s (%d words)" % (cat, len(words.get(cat, []))) for cat, _n in CATEGORY_COLUMNS))
    if missing:
        print("  note: no column for %s; those categories stay empty" % ", ".join(missing))
    return 0


def write_json(path, obj):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with pathlib.Path(tmp).open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=True, separators=(",", ":"))
        fh.write("\n")
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Derive the user-local Loughran-McDonald category table from a fetched SRAF CSV.")
    ap.add_argument("csv", help="the SRAF master dictionary CSV you fetched")
    ap.add_argument("--out", default=os.path.join(learned_dir(), "lm-derived.json"),
                    help="output path (default: <learned dir>/lm-derived.json)")
    ap.add_argument("--check", action="store_true",
                    help="validate the CSV (columns + row-count sanity) and write nothing")
    args = ap.parse_args(argv)
    if args.check:
        return check(args.csv)
    if not os.path.isfile(args.csv):
        print("lm_derive: csv not found: %s" % args.csv, file=sys.stderr)
        return 2
    hmap, rows = read_csv(args.csv)
    if "word" not in hmap:
        print("lm_derive: the CSV carries no Word column; run with --check for the full report",
              file=sys.stderr)
        return 2
    cats = category_indexes(hmap)
    if not cats:
        print("lm_derive: the CSV carries none of the category columns (Uncertainty, "
              "Litigious, Constraining, Strong_Modal/Weak_Modal); run with --check",
              file=sys.stderr)
        return 2
    digest = sha256_file(args.csv)
    words, seen, unparsed = derive(hmap, rows)
    prov = [
        "Loughran-McDonald category table - user-local derived file (never committed)",
        "Source: %s sha256 %s (%d data rows, %d word rows)"
        % (os.path.basename(args.csv), digest, len(rows), seen),
        "Derived by learn/lm_derive.py: a word joins a category when its column value is above 0;",
        "negative values are removal flags and never count.",
        "Citation: Loughran, T., & McDonald, B. (2011). When is a liability not a liability?",
        "Textual analysis, dictionaries, and 10-Ks. Journal of Finance, 66(1), 35-65.",
        "License: academic-research terms from SRAF (see learn/lm-LICENSE.txt); the word list",
        "is never redistributed, only this derived category table stays on this machine.",
        "Category sizes: " + ", ".join("%s %d" % (cat, len(words.get(cat, [])))
                                       for cat, _n in CATEGORY_COLUMNS),
    ]
    if unparsed:
        prov.append("Note: %d category cells were not numbers and were skipped." % unparsed)
    obj = {"_provenance": prov}
    for cat, _names in CATEGORY_COLUMNS:
        obj[cat] = words.get(cat, [])
    write_json(args.out, obj)
    print("lm_derive: wrote %s  source sha256 %s  %s" % (
        args.out, digest,
        ", ".join("%s %d" % (cat, len(obj[cat])) for cat, _n in CATEGORY_COLUMNS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
