#!/usr/bin/env python3
"""voice_surprisal.py: surprisal / UID contour battery rows (opt-in LM
extra; W4, issue #270, 1.25.0).

The rows (report-only, never gate):

  L10-21  mean surprisal in bits (base two)
  L10-22  surprisal variance (sample variance, divide by n - 1)
  L10-23  UID deviation rate: the mean absolute deviation from the
          equal-information allocation, normalized by the mean
          surprisal (0 = perfectly uniform; UID after Jaeger 2010,
          "Redundancy and reduction: speakers manage syntactic
          information density", Cognitive Science 34(4):680-722, and
          Levy & Jaeger 2007, "Speakers optimize information density
          through syntactic reduction", NIPS 19)
  L10-24  contour trend: Pearson r between token position and surprisal
  L10-25  contour peak position: the argmax of the centered 5-token
          moving average, mapped to 0..1
  L10-26  contour burstiness: the Goh & Barabasi 2008 burstiness
          parameter over the surprisal values

Formulas, recorded here and in PROVENANCE.md (s_i = the surprisal of
token i, i = 1..n, the first token dropped: it has no context):

  s_i = -log2 p(t_i | t_<i)
  mu = mean(s), sigma = the sample SD (divide by n - 1)
  L10-21 = mu
  L10-22 = sigma^2
  L10-23 = mean(|s_i - mu|) / mu
  L10-24 = Pearson r(position 1..n, s); 0.0 when either side has no spread
  L10-25 = argmax_j m_j / (n - 1), m_j = mean of s over the centered
           window [j - 2, j + 3) truncated at the edges; 0.0 when n < 2
  L10-26 = (sigma - mu) / (sigma + mu): -1 is perfectly regular, 1 bursty
           (Goh & Barabasi 2008, "Burstiness and memory in complex
           systems", EPL 81:48002)

Fewer than 3 scored tokens reads every row None (a contour needs a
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
time: HF_HUB_OFFLINE is set before the model load, so a model that is not
already on the machine fails open instead of downloading. A GPT-2-class
local model is enough; VOICE_SURPRISAL_MODEL names it (default gpt2).

Cache: the per-document rows land in learned/surprisal-cache.json, keyed
by sha256(model name + "|" + battery token key); a row carries the model
name, the sha256 of the HF snapshot id, and the six measures only, never
text. A cache hit needs no LM load at all.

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


def model_name():
    """The local model id or directory the user points at (never fetched)."""
    return os.environ.get(MODEL_ENV) or DEFAULT_MODEL


def load_scorer():
    """The minicons scorer over the local causal LM, or None when the extra
    or the local model is absent (fail-open; the caller prints one hint).
    The hub runs offline: HF_HUB_OFFLINE is set before the load, so the
    backend law holds (local direct only, zero network at run time)."""
    try:
        import importlib.util
        for mod in EXTRA_MODULES:
            if importlib.util.find_spec(mod) is None:
                return None
    except (ValueError, ModuleNotFoundError):
        return None
    try:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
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
    """sha256 of the snapshot id, recorded beside the model name."""
    return hashlib.sha256(snapshot_id(scorer).encode("utf-8")).hexdigest()


def token_surprisals(scorer, text):
    """Per-token surprisals in bits (base two), the no-context first token
    dropped. The scorer is duck-typed: the minicons IncrementalLMScorer in
    production, a fake pair list in the tests."""
    scored = scorer.token_score(text, base_two=True)
    if scored and isinstance(scored[0], (list, tuple)) and scored[0] \
            and isinstance(scored[0][0], (list, tuple)):
        scored = scored[0]
    return [float(score) for _tok, score in scored[1:]]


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


def cache_key(tokens, model):
    """Content key of one document's model output: sha256 over the model
    name and the battery token key (the same text key the parse rows use)."""
    return hashlib.sha256(("%s|%s" % (model, vb.token_key(tokens))).encode("utf-8")).hexdigest()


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
        key = cache_key(tokens, model_name())
        row = cache.get(key)
        if row is None:
            if scorer is None:
                scorer = load_scorer()
            if scorer is None:
                if not hint_printed:
                    print(LM_HINT, file=sys.stderr)
                    hint_printed = True
                continue
            vals = token_surprisals(scorer, text)
            rows = measure_surprisals(vals)
            row = {"model": model_name(), "snapshot_sha256": snapshot_digest(scorer),
                   "rows": rows}
            cache[key] = row
            cache_dirty = True
        print(json.dumps({"doc": label, "model": row.get("model"),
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
