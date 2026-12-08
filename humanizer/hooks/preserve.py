#!/usr/bin/env python3
"""Preservation compare for the /voice rewrite flow (issue #165).

The preserve rule protects the reader's facts and the markdown structure of
a rewritten document. Until now it lived as command instruction text only;
this helper makes the comparison mechanical. Input = two file states (the
copy before the revision, the copy after it). Output = one preservation
report. Zero model tokens, zero state: the tool reads two files, compares,
prints, and exits. It never touches the gate path (no gate import, no gate
env key, no gate latency), and it stores nothing anywhere.

What counts as protected material (plain shapes, one regex each; the
shapes are the contract, pinned by tests/humanizer/test_preserve.py):

  links        [text](target)          text and target, no nested brackets
  bold spans   **text**                same line only
  code spans   `text`                  same line only
  headings     # through ######        level + text (level is part of the item)
  numbers      42, 3.5, 1,000          a digit run ending on a digit; the
                                       char before the first digit is not
                                       a letter, digit, dot, or slash (so
                                       v2, L10-18, paths, and dates beyond
                                       the leading year do not match). A
                                       comma adjacent to a number is prose
                                       punctuation (a list comma), never
                                       part of the capture: "22," captures
                                       "22"; digits, thousands separators
                                       (1,234), and decimals (3.5) stay
                                       protected verbatim.
  quantities   a number + unit:        unit list is fixed and case-sensitive:
               5 ms, 3 GB, 34%         ms, us, s, KB, MB, GB, TB, words,
                                       tokens, rows, tests, patterns, and a
                                       trailing % (no space before %). A
                                       number inside a quantity is tracked
                                       once, as that quantity.
  citations    [1] and (Author 2020)   bracket: 1-3 digits. Paren: starts with
               shapes                  a capital letter, holds letters only
                                       before the year, year is 19xx/20xx.

Scan order and removal: fenced ``` blocks come out first (out of scope;
inline spans and prose quantities are the protected shapes). Then code
spans, links, and bracket citations are removed (their insides are not
prose: no bold, number, or quantity is read from a URL or code body). Both
citation shapes come out before the quantity scan (a citation's year is
not also a bare number). Bold and headings are unwrapped (their inner
text stays in the stream for the quantity scan). Quantities are taken
before bare numbers. Every category compares in a fixed order, every lost
line keeps
its before-appearance order, and there is no timestamp: two runs on the
same inputs print byte-identical reports.

Report shape (plain words; one line per lost or changed item):

  preserve: "<before path>" -> "<after path>"
  preserved: 2 links, 1 bold span, 3 code spans, 2 headings, 12 numbers, ...
  - lost link: "the spec" -> "https://example.com/spec"
  - changed link: "the spec" target ".../v1" is now ".../v2"
  - changed number: "5" is now "9"
  verdict: protected material changed (1 lost, 0 changed)
  progress: not-assessable (no fail JSONs were given)

Added material is not lost and not changed; it draws no line. Exit codes:
0 = every protected item preserved; 5 = protected material lost or
changed (the distinct failing exit the /voice improve flow stops on; it is
5, not the gate's 4, so a pipeline can tell the two apart); 2 = usage (a
missing or unreadable file, one progress flag without the other, or a
--fail JSON that is unreadable, not JSON, or not a fail). Stdlib only:
argparse, collections, difflib, json, re, sys, pathlib.

Lack-of-progress detection (the two gate fail JSONs): --fail-before and
--fail-after name the fail JSON of the state before the revisions and the
fail JSON of the state after them. The tool compares the findings sets
mechanically (the findings arrays; when a fail JSON carries no findings
array, the instruction's fix lines, the same fallback revise.py uses; the
comparison is a count-aware set compare). Identical sets print the one
plain line: the revisions did not move the findings. Without the flags
the report states progress as not-assessable. The progress line never
changes the exit code: only lost or changed protected material does.

Flow law (enforced by commands/voice.md, not here): in improve mode the
/voice flow runs this tool after each repair pass, before the next gate
run. Exit 5 is a hard stop: the report prints verbatim, the copy is not
delivered as a pass, and no assessment step can waive it.
"""
import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

# The protected shapes (documented in the module docstring; one regex each).
RE_FENCE = re.compile(r"```.*?```", re.DOTALL)
RE_CODE = re.compile(r"`([^`\n]+)`")
RE_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\n]+)\)")
RE_CIT_BRACKET = re.compile(r"\[(\d{1,3})\]")
RE_BOLD = re.compile(r"\*\*(.+?)\*\*")
RE_HEADING = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
RE_QTY = re.compile(
    r"(?<![\w./-])(\d[\d,]*(?:\.\d+)?)(?:\s+(ms|us|s|KB|MB|GB|TB|words|tokens"
    r"|rows|tests|patterns)|%)(?![A-Za-z])")
RE_NUMBER = re.compile(r"(?<![\w./-])(\d[\d,]*\d(?:\.\d+)?|\d(?:\.\d+)?)")
RE_CIT_PAREN = re.compile(r"\(([A-Z][A-Za-z.'\-]{0,60}?,?\s(?:19|20)\d{2})\)")

# Fixed report order for the categories (stable, deterministic).
CATEGORIES = ("link", "bold", "code", "heading", "number", "quantity",
              "citation")
COUNT_ONE = {
    "link": "link", "bold": "bold span", "code": "code span",
    "heading": "heading", "number": "number", "quantity": "quantity",
    "citation": "citation",
}
COUNT_MANY = {
    "link": "links", "bold": "bold spans", "code": "code spans",
    "heading": "headings", "number": "numbers", "quantity": "quantities",
    "citation": "citations",
}


def count_name(cat, n):
    return COUNT_ONE[cat] if n == 1 else COUNT_MANY[cat]


def read_text(path):
    """The file text, or None (unreadable: one stderr line, exit 2)."""
    try:
        return Path(path).expanduser().read_text(encoding="utf-8",
                                                  errors="replace")
    except Exception as e:
        print(f"usage: cannot read {path} ({e!r})", file=sys.stderr)
        return None


def scan(text):
    """Record the protected items of one file state. Returns a dict with
    one list per category (fixed keys, appearance order inside)."""
    items = {c: [] for c in CATEGORIES}
    work = RE_FENCE.sub(" ", text)
    for m in RE_CODE.finditer(work):
        items["code"].append(m.group(1))
    work = RE_CODE.sub(" ", work)
    for m in RE_LINK.finditer(work):
        items["link"].append((m.group(1), m.group(2)))
    work = RE_LINK.sub(" ", work)
    for m in RE_CIT_BRACKET.finditer(work):
        items["citation"].append(f"[{m.group(1)}]")
    work = RE_CIT_BRACKET.sub(" ", work)
    for m in RE_CIT_PAREN.finditer(work):
        items["citation"].append(f"({m.group(1)})")
    work = RE_CIT_PAREN.sub(" ", work)
    for m in RE_BOLD.finditer(work):
        items["bold"].append(m.group(1))
    work = RE_BOLD.sub(lambda m: m.group(1), work)
    for m in RE_HEADING.finditer(work):
        items["heading"].append((len(m.group(1)), m.group(2).strip()))
    work = RE_HEADING.sub(lambda m: m.group(2), work)
    for m in RE_QTY.finditer(work):
        q = f"{m.group(1)} {m.group(2)}" if m.group(2) else f"{m.group(1)}%"
        items["quantity"].append(q)
    work = RE_QTY.sub(" ", work)
    items["number"] = [m.group(1) for m in RE_NUMBER.finditer(work)]
    return items


def multiset_lost(before_items, after_items):
    """The before items with no after copy left, in before-appearance
    order (a count-aware set difference: two lost copies draw two lines)."""
    left = Counter(after_items)
    lost = []
    for it in before_items:
        if left[it] > 0:
            left[it] -= 1
        else:
            lost.append(it)
    return lost


def link_lines(b_links, a_links):
    """Link report lines. A link lost while its text keeps another target
    in the after state reads as a changed target; the rest read as lost."""
    lines = []
    preserved = 0
    lost = 0
    changed = 0
    b_cnt = Counter(b_links)
    a_cnt = Counter(a_links)
    preserved = sum((b_cnt & a_cnt).values())
    surplus = {}
    for pair in a_links:                      # after-appearance order
        if a_cnt[pair] > b_cnt.get(pair, 0):
            surplus.setdefault(pair[0], []).append(pair[1])
    for text, target in b_links:              # before-appearance order
        if b_cnt[(text, target)] > a_cnt.get((text, target), 0):
            b_cnt[(text, target)] -= 1        # count one lost copy only once
            if surplus.get(text):
                new = surplus[text].pop(0)
                lines.append(f'- changed link: "{text}" target "{target}" '
                             f'is now "{new}"')
                changed += 1
            else:
                lines.append(f'- lost link: "{text}" -> "{target}"')
                lost += 1
    return lines, preserved, lost, changed


def seq_lines(category, b_items, a_items):
    """Ordered-category report lines (numbers, quantities, citations):
    difflib aligns the two streams; equal runs preserve, replace runs pair
    positionally as changed, delete runs are lost, insert runs are new
    material (no line). autojunk off: the alignment is deterministic."""
    lines = []
    preserved = 0
    lost = 0
    changed = 0
    sm = difflib.SequenceMatcher(None, b_items, a_items, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            preserved += i2 - i1
        elif tag == "delete":
            for it in b_items[i1:i2]:
                lines.append(f"- lost {category}: \"{it}\"")
                lost += 1
        elif tag == "insert":
            continue                          # added material: no line
        else:                                 # replace: pair positionally
            for k in range(min(i2 - i1, j2 - j1)):
                lines.append(f"- changed {category}: "
                             f"\"{b_items[i1 + k]}\" is now \"{a_items[j1 + k]}\"")
                changed += 1
            for it in b_items[i1 + min(i2 - i1, j2 - j1):i2]:
                lines.append(f"- lost {category}: \"{it}\"")
                lost += 1
    return lines, preserved, lost, changed


def heading_text(item):
    return '"' + "#" * item[0] + " " + item[1] + '"'


def report(before_path, after_path, b, a, progress):
    """The report text (stdout) and the lost/changed totals. Deterministic:
    fixed category order, appearance order inside, no timestamps."""
    lines = [f'preserve: "{before_path}" -> "{after_path}"']
    lost_total = 0
    changed_total = 0
    preserved_bits = []
    body = []
    for cat in CATEGORIES:
        if cat == "link":
            cat_lines, kept, lost, changed = link_lines(b["link"], a["link"])
        elif cat in ("number", "quantity", "citation"):
            cat_lines, kept, lost, changed = seq_lines(cat, b[cat], a[cat])
        else:
            lost_items = multiset_lost(b[cat], a[cat])
            kept = len(b[cat]) - len(lost_items)
            lost = len(lost_items)
            changed = 0
            cat_lines = []
            for it in lost_items:
                if cat == "heading":
                    cat_lines.append(f"- lost heading: {heading_text(it)}")
                else:
                    cat_lines.append(f"- lost {cat} span: \"{it}\"")
        preserved_bits.append(f"{kept} {count_name(cat, kept)}")
        lost_total += lost
        changed_total += changed
        body.extend(cat_lines)
    lines.append("preserved: " + ", ".join(preserved_bits))
    lines.extend(body)
    if lost_total or changed_total:
        lines.append(f"verdict: protected material changed "
                     f"({lost_total} lost, {changed_total} changed)")
    else:
        lines.append("verdict: all protected material preserved "
                     "(0 lost, 0 changed)")
    lines.append(progress)
    return "\n".join(lines), lost_total, changed_total


def read_fail(path):
    """One gate fail JSON, or None (usage). The contract matches
    revise.py's read_fail_json: an object with status fail and a
    whole-number hit_count."""
    try:
        data = json.loads(Path(path).expanduser().read_text(
            encoding="utf-8", errors="replace"))
    except Exception as e:
        print(f"usage: cannot read fail JSON {path} ({e!r})", file=sys.stderr)
        return None
    if not isinstance(data, dict) or data.get("status") != "fail":
        print(f"usage: {path} is not a gate fail JSON "
              "(an object with status fail)", file=sys.stderr)
        return None
    if not isinstance(data.get("hit_count"), int) or data["hit_count"] < 0:
        print(f"usage: {path} carries no whole-number hit_count",
              file=sys.stderr)
        return None
    return data


def finding_set(fail):
    """The mechanical findings of one fail JSON: the findings array's
    (hit, domain) pairs, or the instruction's fix lines when the array is
    absent or empty (STE and battery fails carry no findings array; the
    same fallback revise.py uses). A malformed row is a usage problem."""
    rows = fail.get("findings")
    if isinstance(rows, list) and rows:
        keys = []
        for row in rows:
            if not isinstance(row, dict) or "hit" not in row:
                return None
            keys.append((str(row.get("hit")), str(row.get("domain", ""))))
        return keys
    instruction = fail.get("instruction", "")
    return [line[2:].strip() for line in instruction.splitlines()
            if line.startswith("- ")]


def progress_line(fail_before_path, fail_after_path):
    """The one progress line. Identical findings sets mean the revisions
    did not move the findings; without the flags progress is
    not-assessable. The line never changes the exit code."""
    if fail_before_path is None:
        return "progress: not-assessable (no fail JSONs were given)"
    before = read_fail(fail_before_path)
    after = read_fail(fail_after_path)
    if before is None or after is None:
        return None                           # usage: exit 2
    b_set = finding_set(before)
    a_set = finding_set(after)
    if b_set is None or a_set is None:
        print("usage: a findings array carries a row without a hit "
              "field", file=sys.stderr)
        return None
    if Counter(b_set) == Counter(a_set):
        return ("progress: none (the findings are identical; the revisions "
                "did not move the findings)")
    return (f"progress: the findings moved ({len(b_set)} findings before, "
            f"{len(a_set)} findings after)")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        description="Preservation compare for the /voice rewrite flow "
                    "(issue #165): two file states in, one preservation "
                    "report out. Zero model tokens, zero state.")
    parser.add_argument("before", metavar="BEFORE",
                        help="the file state before the revision")
    parser.add_argument("after", metavar="AFTER",
                        help="the file state after the revision")
    parser.add_argument("--fail-before", metavar="PATH", default=None,
                        help="the gate fail JSON of the state before the "
                             "revisions (with --fail-after)")
    parser.add_argument("--fail-after", metavar="PATH", default=None,
                        help="the gate fail JSON of the state after the "
                             "revisions (with --fail-before)")
    args = parser.parse_args(argv)
    if (args.fail_before is None) != (args.fail_after is None):
        print("usage: --fail-before and --fail-after go together "
              "(give both or neither)", file=sys.stderr)
        return 2
    b_text = read_text(args.before)
    a_text = read_text(args.after)
    if b_text is None or a_text is None:
        return 2
    progress = progress_line(args.fail_before, args.fail_after)
    if progress is None:
        return 2
    text, lost, changed = report(args.before, args.after,
                                 scan(b_text), scan(a_text), progress)
    print(text)
    return 5 if (lost or changed) else 0


if __name__ == "__main__":
    sys.exit(main())
