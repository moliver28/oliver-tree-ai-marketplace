#!/usr/bin/env python3
"""voice_cohesion.py: cohesion battery rows (opt-in parse extra; W3, issue
#272, 1.24.0).

The rows (report-only, never gate):

  L5-11  entity-grid coherence index: share of continue-or-retain
         transitions over all entity transitions between adjacent
         sentence pairs (Barzilay & Lapata 2008, "Modeling local
         coherence: An entity-based approach", Computational Linguistics
         34(1):1-34; Centering Theory after Grosz, Joshi & Weinstein
         1995 and Poesio et al. 2004)
  L5-12  adjacent-sentence shared-entity adjacency: share of adjacent
         sentence pairs that share at least one entity
  L5-13  referential density: entity mentions per sentence
  L5-14  ambiguous-pronoun rate per 1,000 words: a personal pronoun
         with no noun head in its own sentence before it and none in the
         three preceding sentences
  L5-15  causal-relation density per 1,000 words (the shipped
         data/causal-lexicon-derived.json; printed here, computed as the
         battery row L5-15 itself)

Implementation reading of the entity grid: entities are noun-chunk
heads (lemma), the role is S for a subject head, O for an object or
predicate-nominal head, X otherwise, and the most salient role wins for a
repeated entity in one sentence. Transitions: same role = continue; the
entity stops being a subject = shift; it becomes a subject or changes
between non-subject roles = retain.

Why opt-in: the parse needs spaCy plus a model, which violates the
stdlib-only hot path (latency law, owner 2026-12-15). The gate imports
nothing new; this tool runs offline and writes its row values into the
user-local parse table (learned/parse-derived.json, keyed by the battery
token hash), where learn/voice_battery.py reads them as report rows.
The graph math is stdlib dicts and sets; networkx is not used or needed.

Dependency posture: spaCy (MIT) is a user-side install, never vendored;
the model download is user-side too. No TAACO code or data is used
(CC BY-NC-SA, excluded), and no embedding cosine is computed (LM tier,
issue #270).

Usage:
  python3 learn/voice_cohesion.py DRAFT.md      measure and store the rows
  python3 learn/voice_cohesion.py -             read the draft from stdin
  ... --no-write                               print only, store nothing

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

ROWS = ("L5-11", "L5-12", "L5-13", "L5-14")
PRON_TAGS = ("PRP", "PRP$")
SUBJ_DEPS = frozenset(("nsubj", "nsubjpass", "csubj", "csubjpass", "expl"))
OBJ_DEPS = frozenset(("dobj", "obj", "pobj", "dative", "attr", "oprd"))
ROLE_RANK = {"S": 3, "O": 2, "X": 1}
SPACY_HINT = ("Cohesion rows need the opt-in parse extra: pip install spacy "
              "and python -m spacy download en_core_web_sm; the tool skips.")


def load_nlp():
    """The spaCy pipeline, or None when the extra is absent or broken
    (fail-open; the ValueError case covers a blocked sys.modules entry).
    The model-version probe runs BEFORE the spaCy import so a present
    interpreter with no installed model costs the hint path nothing."""
    try:
        import importlib.util
        if importlib.util.find_spec("spacy") is None:
            return None
        from importlib.metadata import PackageNotFoundError, version
        try:
            version("en_core_web_sm")
        except PackageNotFoundError:
            return None
    except (ValueError, ModuleNotFoundError):
        return None
    try:
        import spacy
        return spacy.load("en_core_web_sm")
    except Exception:
        return None


def entity_grid(doc):
    """Per sentence: {entity lemma: S|O|X} over noun-chunk heads."""
    grid = []
    for sent in doc.sents:
        roles = {}
        for chunk in sent.noun_chunks:
            root = chunk.root
            if root.pos_ in ("PRON", "DET") or not root.lemma_:
                continue
            ent = root.lemma_.lower()
            role = "S" if root.dep_ in SUBJ_DEPS else (
                "O" if root.dep_ in OBJ_DEPS else "X")
            rank = ROLE_RANK[role]
            if rank > ROLE_RANK.get(roles.get(ent), 0):
                roles[ent] = role
        grid.append(roles)
    return grid


def grid_rows(grid):
    """(coherence index, adjacency share, referential density)."""
    cont = retain = shift = 0
    pairs = list(zip(grid, grid[1:]))
    for prev, nxt in pairs:
        for ent in set(prev) & set(nxt):
            a, b = prev[ent], nxt[ent]
            if a == b:
                cont += 1
            elif a == "S":
                shift += 1
            else:
                retain += 1
    total = cont + retain + shift
    coh = (cont + retain) / float(total) if total else None
    adj = (sum(1 for p, q in pairs if set(p) & set(q)) / float(len(pairs))
           if pairs else None)
    dens = (sum(len(r) for r in grid) / float(len(grid)) if grid else None)
    return coh, adj, dens


def ambiguous_pronoun_rate(doc):
    """Ambiguous personal pronouns per 1,000 words (no local antecedent).

    The antecedent lookup is per pronoun and sentence-local: a noun head
    before the pronoun in its own sentence (offsets relative to the sentence
    start, never doc offsets) or a noun head in the three preceding sentences.
    """
    sents = list(doc.sents)
    nouns = [set(t.lemma_.lower() for t in s if t.pos_ in ("NOUN", "PROPN"))
             for s in sents]
    n_pron = n_amb = 0
    for si, sent in enumerate(sents):
        window = set()
        for back in range(max(0, si - 3), si):
            window |= nouns[back]
        for t in sent:
            if t.pos_ == "PRON" and t.tag_ in PRON_TAGS:
                n_pron += 1
                local = any(x.pos_ in ("NOUN", "PROPN")
                            for x in sent[:t.i - sent.start])
                if not window and not local:
                    n_amb += 1
    n_words = sum(1 for t in doc if not t.is_space and not t.is_punct)
    return 1000.0 * n_amb / n_words if n_words else None


def causal_density(doc):
    """Causal-relation tokens per 1,000 words (the shipped derived lexicon).

    Measured over the battery's own tokens (vb.scan: punctuation-free,
    normalized), so the printed value matches the battery row L5-15 exactly.
    """
    lex = vb.causal_lexicon()
    toks = vb.scan(doc.text)["tokens"]
    if not lex or not toks:
        return None
    return 1000.0 * sum(1 for w in toks if w in lex) / len(toks)


def measure_doc(doc):
    """The four stored rows plus the printed causal row (None when absent)."""
    grid = entity_grid(doc)
    coh, adj, dens = grid_rows(grid)
    rows = {"L5-11": coh, "L5-12": adj, "L5-13": dens,
            "L5-14": ambiguous_pronoun_rate(doc),
            "L5-15": causal_density(doc)}
    return rows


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
    stored = {mid: v for mid, v in rows.items() if mid in ROWS}
    if not args.no_write and any(v is not None for v in stored.values()):
        path = vb.write_parse_rows(vb.scan(text)["tokens"], stored)
        print("stored beside %s" % path, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
