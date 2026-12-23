#!/usr/bin/env python3
"""voice_surprisal.py: surprisal / UID contour battery rows (opt-in LM
extra; W4, issue #270, 1.25.0).

The rows (report-only, never gate), all on the battery word unit:

  L10-21  mean surprisal in bits (base two)
  L10-22  surprisal variance (sample variance, divide by n - 1)
  L10-23  UID deviation rate: the mean absolute deviation from the
          equal-information allocation, normalized by the mean
          surprisal (0 = perfectly uniform). OWNED OPERATIONALIZATION:
          the formula below is ours; Jaeger 2010 and Levy & Jaeger 2007
          motivate the equal-information principle, not this formula
          (Jaeger 2010, "Redundancy and reduction: speakers manage
          syntactic information density", Cognitive Science 34(4):680-722;
          Levy & Jaeger 2007, "Speakers optimize information density
          through syntactic reduction", NIPS 19)
  L10-24  contour trend: Pearson r between word position and surprisal
  L10-25  contour peak position: the argmax of the centered 5-word
          moving average, mapped to 0..1
  L10-26  contour burstiness: the Goh & Barabasi 2008 burstiness
          parameter over the surprisal values

Unit and alignment: the battery declares a word surface (WORD_RE, the
same tokenization as every battery measure, and the 300-word floors stay
word-based). The causal LM scores subword tokens, so each tokenizer token
maps to the battery word with the largest character overlap through the
tokenizer's offset mapping (ties: the earlier word) and the token
surprisals sum within their word; a token that overlaps no word
(whitespace, punctuation) contributes nowhere. A tokenizer without an
offset mapping is unsupported: one plain line, no rows.

Formulas, recorded here and in PROVENANCE.md (s_i = the surprisal of
battery word i, i = 1..n; the first token's surprisal is dropped because
it has no context):

  s_i = the sum of -log2 p(t | context) over the tokenizer tokens that
        map to word i
  mu = mean(s), sigma = the sample SD (divide by n - 1)
  L10-21 = mu
  L10-22 = sigma^2
  L10-23 = mean(|s_i - mu|) / mu
  L10-24 = Pearson r(position 1..n, s); 0.0 when either side has no spread
  L10-25 = argmax_j m_j / (n - 1), m_j = mean of s over the centered
           window [j - 2, j + 3) truncated at the edges
  L10-26 = (sigma - mu) / (sigma + mu): -1 is perfectly regular, 1 bursty
           (Goh & Barabasi 2008, "Burstiness and memory in complex
           systems", EPL 81:48002)

Texts longer than the model's context window score in consecutive chunks
cut only at word boundaries (each chunk re-tokenizes to the same stream);
every chunk's no-context first token drops like the unchunked first, so the
rows stay on one causal per-word stream.

The scorer reports log-probabilities in the requested base; the surprisal
is their negation (the 1.25.2 correction: the un-negated run read a
negative mean).

Fewer than 3 scored words reads every row None (a contour needs a
contour), never a seeded 0.0.

Why opt-in: surprisal needs a causal LM forward pass, which violates the
stdlib-only hot path (latency law, owner 2026-12-15). The gate imports
nothing new; this tool runs offline and writes its row values into the
user-local parse table (learned/parse-derived.json, keyed by the battery
token hash), where learn/voice_battery.py reads them as report rows.

Backend law (issue #270, binding): logprob methods are LOCAL DIRECT only.
The scorer is the MIT-licensed minicons wrapper (kanishkamisra/minicons)
over a local causal LM from transformers + torch; all three are user-side
installs, never vendored. Zero cloud-LM scoring, zero network at run
time: HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE are hard-set to "1" before
the model load (never setdefault: an inherited value must not re-enable
the network), so a model that is not already on the machine fails open
instead of downloading. A GPT-2-class local model is enough;
VOICE_SURPRISAL_MODEL names it (default gpt2).

Cache: the per-document rows land in learned/surprisal-cache.json. A row
is keyed by sha256(model name + "|" + sha256(raw scored text) + "|" +
snapshot digest), so two texts that differ only in case or punctuation
never share an entry and a model snapshot change never reuses a stale
row; a row carries the model name, the raw-text sha256, the snapshot id
beside the snapshot sha256, and the six measures only, never text.
snapshot_id is the HF snapshot commit hash when the model came from a hub
cache; for a plain local model directory it falls back to the model name,
so snapshot_sha256 is then sha256 of that name: a fallback identity, not
a digest of the weights. A lookup without the LM accepts a row only when
exactly one row matches the model name and the raw-text digest, so a
cache hit needs no LM load at all.

Usage:
  python3 learn/voice_surprisal.py DRAFT.md     measure and store the rows
  python3 learn/voice_surprisal.py -            read the draft from stdin
  ... --pool                                   also measure the stored reference pool
  ... --no-write                               print only, store nothing

Absent extra: one install hint line, exit 0 (graceful skip).
"""
import argparse
import hashlib
import json
import math
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import voice_battery as vb  # noqa: E402

ROWS = ("L10-21", "L10-22", "L10-23", "L10-24", "L10-25", "L10-26")
EXTRA_MODULES = ("minicons", "transformers", "torch")
MODEL_ENV = "VOICE_SURPRISAL_MODEL"
DEFAULT_MODEL = "gpt2"
CACHE_FILE = "surprisal-cache.json"
CACHE_CAP = 200
LM_HINT = ("Surprisal rows need the opt-in LM extra: pip install minicons transformers torch "
           "and a local GPT-2-class model (%s); the tool skips." % MODEL_ENV)
ALIGN_HINT = ("Surprisal rows need a tokenizer with an offset mapping (a fast "
              "tokenizer); this model exposes none, so the word-aligned rows are skipped.")


def model_name():
    """The local model id or directory the user points at (never fetched)."""
    return os.environ.get(MODEL_ENV) or DEFAULT_MODEL


def load_scorer():
    """The minicons scorer over the local causal LM, or None when the extra
    or the local model is absent (fail-open; the caller prints one hint).
    The hub runs offline: HF_HUB_OFFLINE and TRANSFORMERS_OFFLINE are
    hard-set before the load, so the backend law holds (local direct only,
    zero network at run time)."""
    try:
        import importlib.util
        for mod in EXTRA_MODULES:
            if importlib.util.find_spec(mod) is None:
                return None
    except (ValueError, ModuleNotFoundError):
        return None
    try:
        # Backend law: hard offline assignment (never setdefault, which an
        # inherited 0 could defeat) BEFORE the lazy import / model load.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        from minicons import scorer as mn_scorer
        return mn_scorer.IncrementalLMScorer(model_name(), device="cpu")
    except Exception:
        return None


def snapshot_id(scorer):
    """The HF snapshot id of the loaded model (the config's commit hash),
    or the model name for a plain local directory."""
    for obj in (getattr(scorer, "model", None), getattr(scorer, "lm", None)):
        commit = getattr(getattr(obj, "config", None), "_commit_hash", None)
        if commit:
            return str(commit)
    return model_name()


def snapshot_digest(scorer):
    """sha256 of the snapshot id, recorded beside it in the cache row."""
    return hashlib.sha256(snapshot_id(scorer).encode("utf-8")).hexdigest()


def token_pairs(scorer, text):
    """[(token surface, surprisal in bits)] from the scorer, the no-context
    first token dropped. The scorer reports log-probabilities in the
    requested base (negative), so the surprisal is their negation. The
    scorer is duck-typed: the minicons IncrementalLMScorer in production, a
    fake pair list in the tests."""
    scored = scorer.token_score(text, base_two=True)
    if scored and isinstance(scored[0], (list, tuple)) and scored[0] \
            and isinstance(scored[0][0], (list, tuple)):
        scored = scored[0]
    return [(tok, -float(score)) for tok, score in scored[1:]]


def token_surprisals(scorer, text):
    """Per-token surprisals in bits (base two), first token dropped."""
    return [score for _tok, score in token_pairs(scorer, text)]


def word_spans(text):
    """Character spans of the battery words in text (the declared unit)."""
    return [m.span() for m in vb.WORD_RE.finditer(text)]


def token_spans(scorer, text):
    """One character span per tokenizer token, from the tokenizer's offset
    mapping (add_special_tokens=False, the same encoding the scorer runs),
    or None when the tokenizer is slow / exposes no offsets."""
    tok = getattr(scorer, "tokenizer", None)
    if tok is None:
        return None
    try:
        enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
        spans = enc["offset_mapping"]
    except Exception:
        return None
    if spans is None:
        return None
    return [(int(a), int(b)) for a, b in spans]


def align_words(scores, spans, words):
    """Sum token surprisals within battery words: each token belongs to the
    word with the largest character overlap (ties: the earlier word); a
    token that overlaps no word contributes nowhere. A word that received
    no token is dropped from the sequence (never a seeded 0.0)."""
    sums, seen = [0.0] * len(words), [False] * len(words)
    for score, (a, b) in zip(scores, spans):
        if b <= a:
            continue
        best, best_ov = -1, 0
        for wi, (wa, wb) in enumerate(words):
            ov = min(b, wb) - max(a, wa)
            if ov > best_ov:
                best, best_ov = wi, ov
        if best >= 0:
            sums[best] += score
            seen[best] = True
    return [v for v, hit in zip(sums, seen) if hit]


def context_budget(scorer):
    """Tokens a chunk may carry: the model's context window minus the
    special-token margin, or None when the config exposes no cap (then the
    text scores unchunked, the historical behavior)."""
    for obj in (getattr(scorer, "model", None), getattr(scorer, "lm", None)):
        cfg = getattr(obj, "config", None)
        if cfg is None:
            continue
        n = getattr(cfg, "n_positions", None) or \
            getattr(cfg, "max_position_embeddings", None)
        if isinstance(n, int) and n > 16:
            return n - 5
    return None


def chunk_starts(spans, words, budget):
    """Token indices where context chunks start (pure function). Chunk
    boundaries sit only where the token begins at a word start or at
    inter-word whitespace (GPT-2-class pre-tokenizers never merge across
    such a boundary, so each chunk re-tokenizes to the same stream). Greedy:
    every stretch of `budget` tokens ends at the last boundary inside it;
    with no boundary in a window, the stretch hard-cuts short of budget."""
    starts_of = {wa for wa, _wb in words}
    ends_of = {wb for _wa, wb in words}
    boundary = [i > 0 and (a in starts_of or a - 1 in ends_of)
                for i, (a, _b) in enumerate(spans)]
    out, prev = [], 0
    while len(spans) - prev > budget:
        window = [i for i in range(prev + 1, prev + budget) if boundary[i]]
        cut = window[-1] if window else prev + budget - 1
        out.append(cut)
        prev = cut
    return out


def sliced_chunks(spans, starts):
    """Contiguous (i0, i1) offset ranges from the chunk starts: chunk 0
    starts at token 0, every next at a boundary, the last ends at
    len(spans)."""
    edges = sorted(set([0] + [s for s in starts if 0 < s < len(spans)]))
    return [(edges[k], edges[k + 1] if k + 1 < len(edges) else len(spans))
            for k in range(len(edges))]


def word_surprisals(scorer, text):
    """Per-battery-word surprisals, or None when the token stream and the
    tokenizer offsets do not align 1:1 (fail-open, never a guess). A text
    longer than the model's context window is scored in consecutive chunks
    cut at word boundaries (cut chunks re-tokenize identically), and each
    chunk's no-context first token is dropped like the unchunked first; the
    per-chunk streams splice into one before alignment."""
    words = word_spans(text)
    offsets = token_spans(scorer, text)
    if offsets is None:
        return None
    budget = context_budget(scorer)
    if budget is None or len(offsets) <= budget:
        pairs = token_pairs(scorer, text)
        if len(offsets) != len(pairs) + 1:
            return None
        return align_words([s for _tok, s in pairs], offsets[1:], words)
    scores, chunk_spans = [], []
    for i0, i1 in sliced_chunks(offsets, chunk_starts(offsets, words, budget)):
        chunk = text[offsets[i0][0]:offsets[i1 - 1][1]]
        cpairs = token_pairs(scorer, chunk)
        cspans = token_spans(scorer, chunk)
        if cspans is None or len(cspans) != len(cpairs) + 1:
            return None
        scores.extend(s for _tok, s in cpairs)
        chunk_spans.extend((a + offsets[i0][0], b + offsets[i0][0])
                           for a, b in cspans[1:])
    if len(chunk_spans) != len(scores):
        return None
    return align_words(scores, chunk_spans, words)


def measure_surprisals(vals):
    """The six rows over one surprisal sequence (None below 3 values)."""
    n = len(vals)
    if n < 3:
        return {mid: None for mid in ROWS}
    mu = sum(vals) / n
    var = sum((v - mu) ** 2 for v in vals) / (n - 1)
    sd = math.sqrt(var)
    uid = (sum(abs(v - mu) for v in vals) / n / mu) if mu > 0 else None
    x_mean = (n + 1) / 2.0
    sxx = sum((i - x_mean) ** 2 for i in range(1, n + 1))
    sxy = sum((i - x_mean) * (v - mu) for i, v in enumerate(vals, 1))
    syy = sum((v - mu) ** 2 for v in vals)
    trend = sxy / math.sqrt(sxx * syy) if syy > 0 else 0.0
    smooth = [sum(vals[max(0, j - 2):min(n, j + 3)])
              / (min(n, j + 3) - max(0, j - 2)) for j in range(n)]
    peak = smooth.index(max(smooth)) / (n - 1.0)
    burst = ((sd - mu) / (sd + mu)) if (sd + mu) > 0 else None
    return {"L10-21": mu, "L10-22": var, "L10-23": uid, "L10-24": trend,
            "L10-25": peak, "L10-26": burst}


def cache_path():
    return pathlib.Path(vb.learned_dir()) / CACHE_FILE


def text_digest(text):
    """sha256 of the raw scored text: the exact-bytes identity, so two texts
    differing only in case or punctuation never share a cache entry."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cache_key(text_sha256, model, snapshot_sha256):
    """Content key of one document's model output: sha256 over the model
    name, the raw-text digest, and the model snapshot digest."""
    return hashlib.sha256(("%s|%s|%s" % (model, text_sha256,
                                        snapshot_sha256)).encode("utf-8")).hexdigest()


def find_cached_matches(rows, model, text_sha256):
    """Every cache row matching (model, raw text), in cache order: the
    caller can tell no hit (empty) from an ambiguous multi-snapshot hit
    (>1)."""
    return [r for r in rows.values() if isinstance(r, dict)
            and r.get("model") == model and r.get("text_sha256") == text_sha256]


def find_cached(rows, model, text_sha256):
    """The one cache row for (model, raw text), or None when none or more
    than one snapshot matches (an ambiguous hit always misses, never
    guesses)."""
    hits = find_cached_matches(rows, model, text_sha256)
    return hits[0] if len(hits) == 1 else None


def load_cache():
    """{digest: {"model", "snapshot_sha256", "rows"}} or {} (fail-open)."""
    try:
        obj = json.loads(cache_path().read_text(encoding="utf-8"))
    except Exception:
        return {}
    rows = obj.get("rows") if isinstance(obj, dict) else None
    return rows if isinstance(rows, dict) else {}


def save_cache(rows):
    """Atomic bounded write of the cache rows (keys + measures only)."""
    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    while len(rows) > CACHE_CAP:
        rows.pop(next(iter(rows)))
    tmp = str(path) + ".tmp"
    with pathlib.Path(tmp).open("w", encoding="utf-8") as fh:
        json.dump({"rows": rows}, fh, ensure_ascii=False, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def pool_texts():
    """Every stored reference-pool document through the one store client;
    [] when the pool is empty or unreadable (fail-open)."""
    try:
        import voice_setup
        return [text for text, _vector in voice_setup.pool_read()]
    except Exception:
        return []


def read_inputs(paths):
    """[(label, text)] for the CLI paths ("-" reads stdin once); a missing
    path is a usage error (exit 2), never a traceback."""
    out = []
    for p in paths:
        if p == "-":
            out.append(("-", sys.stdin.read()))
            continue
        path = pathlib.Path(p).expanduser()
        if not path.is_file():
            print("usage: draft file not found: %s" % path, file=sys.stderr)
            return None
        out.append((str(path), path.read_text(encoding="utf-8")))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("drafts", nargs="+",
                    help="draft paths, or - for stdin")
    ap.add_argument("--pool", action="store_true",
                    help="also measure every stored reference-pool document")
    ap.add_argument("--no-write", action="store_true",
                    help="print the rows only; store nothing")
    args = ap.parse_args(argv)
    docs = read_inputs(args.drafts)
    if docs is None:
        return 2
    if args.pool:
        docs.extend(("pool[%d]" % i, text) for i, text in enumerate(pool_texts()))
    cache = load_cache()
    scorer = None
    hint_printed = False
    cache_dirty = False
    for label, text in docs:
        tokens = vb.scan(text, phrases=False)["tokens"]
        text_sha = text_digest(text)
        row = find_cached(cache, model_name(), text_sha)
        if row is None:
            if scorer is None:
                scorer = load_scorer()
            if scorer is None:
                if not hint_printed:
                    print(LM_HINT, file=sys.stderr)
                    hint_printed = True
                continue
            snap = snapshot_digest(scorer)
            key = cache_key(text_sha, model_name(), snap)
            row = cache.get(key)
            if row is None:
                vals = word_surprisals(scorer, text)
                if vals is None:
                    if not hint_printed:
                        print(ALIGN_HINT, file=sys.stderr)
                        hint_printed = True
                    continue
                rows = measure_surprisals(vals)
                row = {"model": model_name(), "text_sha256": text_sha,
                       "snapshot_id": snapshot_id(scorer),
                       "snapshot_sha256": snap, "rows": rows}
                cache[key] = row
                cache_dirty = True
        print(json.dumps({"doc": label, "model": row.get("model"),
                          "snapshot_id": row.get("snapshot_id"),
                          "snapshot_sha256": row.get("snapshot_sha256"),
                          "rows": row.get("rows") or {}}, sort_keys=True))
        stored = row.get("rows") or {}
        if not args.no_write and any(v is not None for v in stored.values()):
            vb.write_parse_rows(tokens, stored)
    if cache_dirty and not args.no_write:
        save_cache(cache)
    return 0


if __name__ == "__main__":
    sys.exit(main())
