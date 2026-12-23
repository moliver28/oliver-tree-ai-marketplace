#!/usr/bin/env python3
"""voice_deepsyntax.py: deep-syntax battery rows (opt-in parse extra; W3,
issue #271, 1.24.0).

The rows (report-only, never gate):

  L4-17  mean dependency distance (MDD): mean |head position - token
         position| over the parsed tokens, the root excluded
         (Hudson 1995; Liu 2008, "Dependency distance as a metric of
         language comprehension difficulty", Cognitive Science 32(4))
  L4-18  dependency-tree depth: the longest path from the root to a token
  L4-19  clause-embedding depth: the maximum number of clause-level
         ancestors (ccomp, xcomp, advcl, acl, relcl, csubj, csubjpass,
         parataxis) on a path from the root

Why opt-in: the parse needs spaCy plus a model, which violates the
stdlib-only hot path (latency law, owner 2026-12-15). The gate imports
nothing new; this tool runs offline and writes its row values into the
user-local parse table (learned/parse-derived.json, keyed by the battery
token hash), where learn/voice_battery.py reads them as report rows.

Dependency posture: spaCy (MIT) and TextDescriptives (Apache-2.0, the
verified companion of this tier) are user-side installs, never vendored.
The model download is user-side too. No TAASSC code or data is used or
referenced (CC BY-NC-SA, excluded).

The parse-tree entropy stretch row is skipped on purpose: it adds a full
second pass over the tree for a report-only number, and the brief allows
skipping it when it bloats the tool.

Usage:
  python3 learn/voice_deepsyntax.py DRAFT.md     measure and store the rows
  python3 learn/voice_deepsyntax.py -            read the draft from stdin
  ... --no-write                                print only, store nothing

Absent extra: one install hint line, exit 0 (graceful skip).
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import voice_battery as vb  # noqa: E402

ROWS = ("L4-17", "L4-18", "L4-19")
CLAUSE_DEPS = frozenset(("ccomp", "xcomp", "advcl", "acl", "relcl", "csubj",
                        "csubjpass", "parataxis"))
SPACY_HINT = ("Deep-syntax rows need the opt-in parse extra: pip install spacy "
              "textdescriptives and python -m spacy download en_core_web_sm; the tool skips.")


def load_nlp():
    """The spaCy pipeline, or None when the extra is absent or broken
    (fail-open; the ValueError case covers a blocked sys.modules entry)."""
    try:
        import importlib.util
        if importlib.util.find_spec("spacy") is None or \
                importlib.util.find_spec("textdescriptives") is None:
            return None
    except (ValueError, ModuleNotFoundError):
        return None
    try:
        import spacy
        import textdescriptives  # noqa: F401  (Apache-2.0 companion, never vendored)
        return spacy.load("en_core_web_sm")
    except Exception:
        return None


def measure_doc(doc):
    """The three rows over one parsed doc; every value is a number or None
    (a silent 0.0 never stands in for absent)."""
    toks = [t for t in doc if not t.is_space]
    if not toks:
        return {mid: None for mid in ROWS}
    dists = [abs(t.i - t.head.i) for t in toks if t.head is not t]
    mdd = sum(dists) / float(len(dists)) if dists else None
    # depth and clause-embedding depth walk each token's ancestor chain once
    depth = {}
    clause = {}
    for t in toks:
        chain = []
        cur = t
        guard = 0
        while cur.head is not cur and guard < 1000:
            chain.append(cur)
            cur = cur.head
            guard += 1
        depth[t.i] = len(chain)
        clause[t.i] = sum(1 for c in chain if c.dep_ in CLAUSE_DEPS)
    return {"L4-17": mdd,
            "L4-18": float(max(depth.values())) if depth else None,
            "L4-19": float(max(clause.values())) if clause else None}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("draft", nargs="?", default="-",
                    help="draft path, or - for stdin (default)")
    ap.add_argument("--no-write", action="store_true",
                    help="print the rows only; store nothing")
    args = ap.parse_args(argv)
    text = (sys.stdin.read() if args.draft == "-"
            else pathlib.Path(args.draft).expanduser().read_text(encoding="utf-8"))
    nlp = load_nlp()
    if nlp is None:
        print(SPACY_HINT, file=sys.stderr)
        return 0
    rows = measure_doc(nlp(text))
    print(json.dumps({"rows": rows}, sort_keys=True))
    if not args.no_write and any(v is not None for v in rows.values()):
        path = vb.write_parse_rows(vb.scan(text)["tokens"], rows)
        print("stored beside %s" % path, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
