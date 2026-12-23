#!/usr/bin/env python3
"""emfd_derive.py: derive the user-local eMFD foundation table.

The eMFD word scores are distributed inside the eMFDscore repository
(medianeuroscience/emfdscore, dictionaries/emfd_scoring.csv). The
repository is GPL-3.0 and the data carries no separate redistribution
grant, so neither the CSV nor any table built from it is ever committed
to this repository: this deriver reads the user-fetched CSV and writes a
small foundation-probability table under the learned-state directory,
which the battery's eMFD rows (L9-23 to L9-27) read. See
emfd-LICENSE.txt for the terms and the citation.

Input CSV: the eMFD scoring file. The deriver finds the Word column by
name and the five foundation probability columns by name:

  care_p, fairness_p, loyalty_p, authority_p, sanctity_p

The sentiment columns (*_sent) are ignored: the battery rows measure the
foundation proportions, not sentiment. A cell that is empty or not a
number reads 0.0, and the run reports how many such cells it skipped.

Usage:
  emfd_derive.py <csv> [--out PATH] [--check]

--check validates the fetched CSV (Word column, foundation columns,
row-count sanity) and writes nothing. The default output is
<learned dir>/emfd-derived.json, where <learned dir> is
$VOICE_LEARNED_DIR or the plugin's learned/ directory.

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
MIN_ROWS = 3000
FOUNDATIONS = ("care", "fairness", "loyalty", "authority", "sanctity")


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


def foundation_indexes(hmap):
    return {f: hmap[f + "_p"] for f in FOUNDATIONS if f + "_p" in hmap}


def derive(hmap, rows):
    """{foundation: [(word, p), ...]} with p > 0 only, plus the counters."""
    wi = hmap.get("word")
    idxs = foundation_indexes(hmap)
    out = {f: [] for f in idxs}
    seen = 0
    unparsed = 0
    for row in rows:
        word = cell(row, wi).lower()
        if not word or " " in word:
            continue
        seen += 1
        for f, i in idxs.items():
            raw = cell(row, i)
            v = number(raw)
            if raw and v is None:
                unparsed += 1
                continue
            if v is not None and v > 0:
                out[f].append((word, v))
    return out, seen, unparsed


def check(path):
    """Validate the fetched CSV without writing. Returns the exit code."""
    if not os.path.isfile(path):
        print("emfd csv check: FAIL  file not found: %s" % path, file=sys.stderr)
        return 2
    hmap, rows = read_csv(path)
    problems = []
    if "word" not in hmap:
        problems.append("no Word column")
    idxs = foundation_indexes(hmap)
    missing = [f for f in FOUNDATIONS if f not in idxs]
    out, seen, unparsed = derive(hmap, rows)
    if seen < MIN_ROWS:
        problems.append("row-count sanity: %d word rows, at least %d expected"
                        % (seen, MIN_ROWS))
    if unparsed:
        problems.append("%d foundation cells are not numbers" % unparsed)
    if problems:
        print("emfd csv check: FAIL  " + "; ".join(problems), file=sys.stderr)
        return 2
    print("emfd csv check: OK  %d data rows, %d word rows, sha256 %s"
          % (len(rows), seen, sha256_file(path)))
    print("  foundation columns: " + ", ".join(
        "%s_p (%d words)" % (f, len(out.get(f, []))) for f in FOUNDATIONS))
    if missing:
        print("  note: no column for %s; those foundations stay empty" % ", ".join(missing))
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
        description="Derive the user-local eMFD foundation table from a fetched scoring CSV.")
    ap.add_argument("csv", help="the eMFD scoring CSV you fetched")
    ap.add_argument("--out", default=os.path.join(learned_dir(), "emfd-derived.json"),
                    help="output path (default: <learned dir>/emfd-derived.json)")
    ap.add_argument("--check", action="store_true",
                    help="validate the CSV (columns + row-count sanity) and write nothing")
    args = ap.parse_args(argv)
    if args.check:
        return check(args.csv)
    if not os.path.isfile(args.csv):
        print("emfd_derive: csv not found: %s" % args.csv, file=sys.stderr)
        return 2
    hmap, rows = read_csv(args.csv)
    if "word" not in hmap:
        print("emfd_derive: the CSV carries no Word column; run with --check for the full report",
              file=sys.stderr)
        return 2
    idxs = foundation_indexes(hmap)
    if not idxs:
        print("emfd_derive: the CSV carries none of the foundation columns (care_p, "
              "fairness_p, loyalty_p, authority_p, sanctity_p); run with --check", file=sys.stderr)
        return 2
    digest = sha256_file(args.csv)
    out, seen, unparsed = derive(hmap, rows)
    prov = [
        "eMFD foundation-probability table - user-local derived file (never committed)",
        "Source: %s sha256 %s (%d data rows, %d word rows)"
        % (os.path.basename(args.csv), digest, len(rows), seen),
        "Derived by learn/emfd_derive.py: the five foundation probabilities are kept as",
        "published; the sentiment columns are ignored; empty or non-numeric cells read 0 and",
        "are counted in the note when any exist.",
        "Citation: Hopp, F. R., Fisher, J. T., Cornell, D., Huskey, R., & Weber, R. (2020).",
        "The extended Moral Foundations Dictionary (eMFD). Behavior Research Methods.",
        "doi 10.3758/s13428-020-01433-0.",
        "License: no separate data grant; the file lives in a GPL-3.0, non-commercial",
        "repository (see learn/emfd-LICENSE.txt). The word-score list is never redistributed,",
        "only this derived table stays on this machine.",
        "Non-zero entries: " + ", ".join("%s %d" % (f, len(out.get(f, [])))
                                        for f in FOUNDATIONS),
    ]
    if unparsed:
        prov.append("Note: %d foundation cells were not numbers and were skipped." % unparsed)
    maps = {f: dict(out.get(f, [])) for f in FOUNDATIONS}
    words = sorted(set().union(*maps.values()))
    prov.append("Rows: %d words with at least one non-zero foundation probability."
                % len(words))
    obj = {"_provenance": prov, "words": words}
    for f in FOUNDATIONS:
        obj[f] = [maps[f].get(w, 0.0) for w in words]
    write_json(args.out, obj)
    print("emfd_derive: wrote %s  source sha256 %s  %d words  %s" % (
        args.out, digest, len(words),
        ", ".join("%s %d" % (f, len(maps[f])) for f in FOUNDATIONS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
