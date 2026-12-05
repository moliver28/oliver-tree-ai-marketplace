#!/usr/bin/env python3
"""voice_steer.py: the B1 contrastive activation-steering machinery of the
humanizer plugin (Tier B local-runtime extra, issue #174; opt-in EXTRA,
default OFF; the athena methodology verdict APPROVE-WITH-CHANGES of
2026-12-03 and the owner rulings D1/D2 bind this build; see the design
note section "B1 steering math requirements").

What this module is. A learn-side tool that builds, caches, and checks
ONE style-direction steering vector per situation, for use on a local
open-weights model through a hooks-capable runtime. The shipped
zero-model, zero-network gate (hooks/gate.py, voice_check.py,
voice_tells.py) never reads this module, its state file, or its advisory
rows: scan hooks never import it (grep-pinned by the contract suite),
and every row it writes is learned-state data (numbers, digests,
sha256 key lists, and the situation tag; never passage or generated
text).

The local runtime. The local-runtime library is ANY hooks-capable
backend: this module never names a model library as a dependency. The
user points the VOICE_LOCAL_RUNTIME env key at an adapter module (a
path to a .py file). The adapter contract (every method optional;
capability bits probed through capabilities()):

    capabilities() -> dict of bool bits
        "activations"       per-layer hidden states (forward hooks)
        "generate"          plain zero-shot generation
        "steered_generate"  generation with a vector added at one layer
        "drift"             a KL- or CE-style drift number at one setting
    model_info()     -> {"name": str, "revision_digest": <sha256 hex>}
    layer_indices()  -> [int, ...]            (the probed layers)
    activations(text, layers) -> {layer: [float, ...]}
    zero_shot(text) -> str                    ("" when nothing came back)
    steered_generate(text, direction, layer, scale, position_scope) -> str
    drift(texts, direction, layer, scale) -> float

An unset env key, an absent file, a broken import, an absent capability
bit, or an absent method is the same event: the runtime capability is
absent, the tool prints one plain skip line and nothing else changes
(fail-open; the pdf_text.py lazy-import pattern).

The math (each piece pinned by the contract suite against a fake
activation source; no real runtime is needed to check the math):

1. Content-matched-negative construction (owner ruling D1; the
   StyleVector construction, ACL 2025, arXiv:2503.05213). For each pool
   passage the POSITIVE side is the passage's own activations at the
   probed layers; the NEGATIVE side is the local model's zero-shot
   output on the SAME content. The direction at one layer is the mean
   difference over the content-matched pairs: direction = mean(pos
   vectors) - mean(neg vectors). A passage whose zero-shot output is
   empty, or whose activations are missing on either side, contributes
   NO pair (one plain line, fail-open). The static-exemplar corpus
   stays out of construction (D1).

2. Held-out-split calibration (athena requirement 2; the AM-02 law
   shape: the split that fits the vector is not the split that selects
   the setting). The situation's pool documents sort by their full
   sha256 key; the FIT split takes the even indexes and the HOLD-OUT
   split takes the odd indexes (disjoint by construction; the suite
   pins fit never equals select). The direction fits on the fit split
   at every probed layer; the layer and the scale select on the
   hold-out split only, by held-out separability (the standardized mean
   projection difference of the positive vs the negative activations,
   the linear-probe-style margin; ties break to the lower layer, then
   to the smaller scale). Scale rides a closed ladder (0.5, 1.0, 1.5,
   2.0): each ladder step re-generates the hold-out content with the
   vector applied and scores the steered outputs' activations against
   the unsteered negatives on the same content. The drift metric (the
   ITI precedent, NeurIPS 2023, arXiv:2306.03341; KL-style) comes from
   the adapter at the chosen setting and is stored as advisory data
   (owner ruling D2, part ii). Split sizes store with the vector
   (n_fit / n_holdout).

3. Model keying + full provenance per cached vector (athena requirement
   3; the AM-04 digest law on a new artifact class). Every cached
   vector row carries: format_version, situation, model name + revision
   digest, layer index, scale, closed position scope, n_pos and n_neg,
   the sha256 lists of the pool documents used (all / fit / hold-out),
   the calibration and separability numbers, the direction itself, and
   an RFC 3339 UTC build stamp. The loader REFUSES a vector whose model
   digest does not match the running model (one plain refusal line,
   exit 3), and refuses a row with no digest fields at all.

4. Minimum-n honesty (athena requirement 4). MIN_PAIRS_PER_SIDE = 3 is
   the owned minimum-count convention (OWNED CONVENTION, owner confirms
   at mo-review): below 3 content-matched pairs per side nothing caches
   (one plain line names the minimum; exit 3; fail-open). n_pos and
   n_neg print on every user-facing line about a vector.

5. The D2 advisory signal (owner ruling D2; advisory data rows in the
   learned-state chain; the shipped gate NEVER reads it). Three row
   kinds land beside the vector at build time:
     scan_delta   paired register-scan deltas on the hold-out pool
                  passages, steering OFF vs steering ON, same passages,
                  the deterministic scanner the gate uses
                  (hooks/voice_tells.py find_regex_hits; zero model).
                  A row carries the pool passage count, the unsteered
                  zero-shot count, and the steered count, plus the
                  shipped pattern labels that fired; never text.
     drift        the stored drift metric at the chosen layer + scale.
     projection   one Persona-Vectors-style projection record (the mean
                  hold-out projection of the positive, negative, and
                  steered activations onto the direction;
                  arXiv:2507.21509). Data row only: no live monitoring
                  code ships.
   Any future advisory-to-enforce switch needs thresholds fitted on
   held-out data with a stated error rate (the binding rule in the
   design note); nothing here enforces anything.

CLI (one verb per call, one plain line per result, exit 0 done / 2 bad
usage / 3 nothing usable):
    --build --situation S  probe the runtime, read the pool through the
                           one client (learn/voice_store.py), construct
                           the pairs, calibrate on the hold-out split,
                           cache the vector row with full provenance +
                           the advisory rows (one situation per call).
    --status               rows, situations, digests, the minimum-n
                           line, the advisory summary.
    --verify               counted: rows in = rows out, every digest
                           present, every provenance field present; with
                           a runtime present, every digest matches it.
    --probe                record the probed capability bits in the
                           machine-bench-style row (learned-state data;
                           state/voice-tierb-probe.json, one row per
                           module).

Privacy law: pool text never enters the repo, the payload, CI, or a
test. Cached rows are learned-state data under <learned-dir>/state/
(VOICE_LEARNED_DIR moves the dir): numbers + digests + doc-sha256 lists
+ the situation tag, never text. Standard library only at module scope;
the runtime adapter loads lazily in the one runtime branch.
"""
import argparse
import datetime
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # humanizer/learn/
PLUGIN_DIR = HERE.parent                        # humanizer/

RUNTIME_ENV = "VOICE_LOCAL_RUNTIME"
FORMAT_VERSION = 1
MIN_PAIRS_PER_SIDE = 3      # OWNED CONVENTION, owner confirms at mo-review
SCALE_LADDER = (0.5, 1.0, 1.5, 2.0)
POSITION_SCOPES = ("all", "completion", "last")
DRIFT_KIND = "kl"
PROBE_KEY = "voice_steer"

# Every provenance field the refusing loader demands (athena req 3).
REQUIRED_FIELDS = (
    "format_version", "situation", "model_name", "model_digest", "layer",
    "scale", "position_scope", "n_pos", "n_neg", "pool_doc_sha256",
    "fit_doc_sha256", "holdout_doc_sha256", "n_fit", "n_holdout",
    "calibration", "separability", "direction", "built_at",
)


# ---- paths (the established env-knob chain) ----------------------------------


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR moves it),
    the same contract as voice_store.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def state_path():
    """The learned-state chain file for the steering vectors."""
    return learned_dir() / "state" / "voice-steer.json"


def probe_path():
    """The shared machine-bench-style capability row file (one row per
    Tier B module; learned-state data only)."""
    return learned_dir() / "state" / "voice-tierb-probe.json"


def _utcnow():
    """RFC 3339 UTC stamp (one format everywhere, so stamps sort)."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


# ---- the runtime adapter (lazy; never a named dependency) ---------------------


def load_runtime(env_key=RUNTIME_ENV):
    """The adapter module named by the env key, as (module, caps); or
    (None, skip line). Any failure is the same fail-open event."""
    raw = os.environ.get(env_key)
    if not raw:
        return None, ("voice-steer: no local runtime is configured (set "
                      "%s to an adapter module); steering stays off."
                      % env_key)
    path = Path(raw).expanduser()
    if not path.is_file():
        return None, ("voice-steer: the runtime adapter file is absent "
                      "(%s); steering stays off." % path)
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_local_runtime", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:
        return None, ("voice-steer: the runtime adapter did not load "
                      "(%r); steering stays off." % (repr(e)[:80],))
    try:
        caps = mod.capabilities()
    except Exception:
        caps = {}
    if not isinstance(caps, dict):
        caps = {}
    return mod, caps


def write_probe_row(mod, caps):
    """Upsert this module's machine-bench-style row (learned-state data
    only; one plain row per module, single-writer convention)."""
    if not isinstance(caps, dict):
        caps = {}          # the absent-runtime skip line rides this slot
    path = probe_path()
    data = {"format_version": FORMAT_VERSION, "modules": {}}
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(got, dict):
            data["modules"] = got.get("modules") or {}
    except Exception:
        pass
    data["modules"][PROBE_KEY] = {
        "present": mod is not None,
        "caps": {str(k): bool(v) for k, v in sorted(caps.items())},
        "probed_at": _utcnow(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return data["modules"][PROBE_KEY]


# ---- the pool (read-only, through the one client) ------------------------------


def load_store():
    """The one reference-store client (learn/voice_store.py), or None."""
    path = HERE / "voice_store.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_steer_store", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def situation_pool(store, situation):
    """[(doc_sha256, text)] for one situation, sorted by key. The text
    rides memory only: it never lands in any row this module writes."""
    out = []
    for text, vector in store.read_all():
        if isinstance(vector, dict) and vector.get("situation") == situation:
            out.append((store.doc_key(text), text))
    out.sort()
    return out


# ---- the math (pure; each pinned by the suite) ---------------------------------


def mean_difference(pairs):
    """The StyleVector construction at one layer: direction = mean(pos)
    - mean(neg) over the content-matched pairs. [] for no pairs."""
    if not pairs:
        return []
    k = len(pairs[0][0])
    pos = [0.0] * k
    neg = [0.0] * k
    for p_vec, n_vec in pairs:
        for i in range(k):
            pos[i] += float(p_vec[i])
            neg[i] += float(n_vec[i])
    n = float(len(pairs))
    return [(pos[i] - neg[i]) / n for i in range(k)]


def project(vec, direction):
    """The normalized projection of one activation vector on the
    direction (cosine shape; 0.0 for a zero direction or vector)."""
    dot = sum(float(a) * float(b) for a, b in zip(vec, direction))
    nd = math.sqrt(sum(float(b) * float(b) for b in direction)) or 1.0
    nv = math.sqrt(sum(float(a) * float(a) for a in vec)) or 1.0
    return dot / (nd * nv)


def separability(pos_vecs, neg_vecs, direction):
    """The held-out separability margin: the standardized mean projection
    difference between the positive and the negative sides (the
    linear-probe-style margin of the CAA dataset-quality check)."""
    if not pos_vecs or not neg_vecs:
        return 0.0
    p = [project(v, direction) for v in pos_vecs]
    n = [project(v, direction) for v in neg_vecs]
    mp = sum(p) / len(p)
    mn = sum(n) / len(n)
    sp = math.sqrt(sum((x - mp) ** 2 for x in p) / len(p))
    sn = math.sqrt(sum((x - mn) ** 2 for x in n) / len(n))
    pooled = math.sqrt((sp * sp + sn * sn) / 2.0)
    if pooled < 1e-12:
        return 0.0 if abs(mp - mn) < 1e-12 else (mp - mn) * 1e6
    return (mp - mn) / pooled


def split_keys(keys):
    """The held-out split law: sorted keys, the even indexes fit the
    vector, the odd indexes select the setting (disjoint by
    construction; the AM-02 law shape)."""
    ks = sorted(keys)
    return ks[0::2], ks[1::2]


def build_pairs(mod, layers, items):
    """The D1 pair construction. Returns (pairs_by_layer, drops,
    key_order): pairs_by_layer maps layer -> [(pos_vec, neg_vec)] with
    one entry per content-matched passage (the same passage order on
    every layer, so key_order zips with any layer's pair list); drops
    carries one plain line per passage that contributed no pair (empty
    zero-shot output, or activations missing on either side)."""
    pairs_by_layer = {layer: [] for layer in layers}
    drops = []
    key_order = []
    for key, text in items:
        neg_text = ""
        try:
            neg_text = mod.zero_shot(text) or ""
        except Exception:
            neg_text = ""
        if not neg_text:
            drops.append("voice-steer: %s contributed no pair (the "
                         "zero-shot side came back empty)." % key[:12])
            continue
        try:
            pos_acts = mod.activations(text, layers) or {}
            neg_acts = mod.activations(neg_text, layers) or {}
        except Exception:
            drops.append("voice-steer: %s contributed no pair (the "
                         "activations did not come back)." % key[:12])
            continue
        vecs = {}
        ok = True
        for layer in layers:
            p_vec = pos_acts.get(layer)
            n_vec = neg_acts.get(layer)
            if not isinstance(p_vec, list) or not isinstance(n_vec, list):
                ok = False
                break
            vecs[layer] = (p_vec, n_vec)
        if not ok:
            drops.append("voice-steer: %s contributed no pair (a probed "
                         "layer is missing from the activations)."
                         % key[:12])
            continue
        key_order.append(key)
        for layer in layers:
            pairs_by_layer[layer].append(vecs[layer])
    return pairs_by_layer, drops, key_order


def select_layer(pairs_fit, pairs_hold, layers):
    """Layer selection on the HOLD-OUT split only: the direction fits on
    the fit pairs at every probed layer, then the hold-out separability
    picks the layer (ties break to the lower layer). Returns
    (layer, holdout_separability, direction) or (None, 0.0, [])."""
    best = (None, 0.0, [])
    for layer in sorted(layers):
        direction = mean_difference(pairs_fit.get(layer, []))
        if not direction:
            continue
        hold = pairs_hold.get(layer, [])
        sep = separability([p for p, _n in hold], [n for _p, n in hold],
                           direction)
        if best[0] is None or sep > best[1] + 1e-12:
            best = (layer, sep, direction)
    return best


def select_scale(mod, direction, layer, scope, hold_items, neg_by_key):
    """Scale selection on the HOLD-OUT split only, over the closed
    ladder: each step steers the hold-out content and scores the
    steered outputs' activations against the unsteered negatives on the
    same content (ties break to the smaller scale). Returns
    (scale, separability, steered_vecs, steered_texts) or
    (None, 0.0, [], [])."""
    best = (None, 0.0, [], [])
    for scale in SCALE_LADDER:
        steered_vecs = []
        steered_texts = []
        ok = True
        for key, text in hold_items:
            try:
                out = mod.steered_generate(text, direction, layer, scale,
                                           scope) or ""
            except Exception:
                out = ""
            if not out:
                ok = False
                break
            try:
                acts = mod.activations(out, [layer]) or {}
            except Exception:
                acts = {}
            vec = acts.get(layer)
            if not isinstance(vec, list):
                ok = False
                break
            steered_vecs.append(vec)
            steered_texts.append((key, out))
        if not ok or not steered_vecs:
            continue
        negs = [neg_by_key[key] for key, _t in steered_texts
                if key in neg_by_key]
        sep = separability(steered_vecs, negs, direction)
        if best[0] is None or sep > best[1] + 1e-12:
            best = (scale, sep, steered_vecs, steered_texts)
    return best


# ---- the refusing loader (AM-04 law on the new artifact class) -----------------


def check_row(row, running_digest=None):
    """The refusing loader law. Returns (ok, line): a row with no model
    digest fields is refused outright; with a running digest given, a
    digest mismatch is refused too (one plain refusal line, exit 3)."""
    if not isinstance(row, dict):
        return False, "voice-steer: refused a row that is not an object."
    for field in ("model_name", "model_digest"):
        val = row.get(field)
        if not isinstance(val, str) or not val:
            return False, ("voice-steer: refused the %s vector with no %s "
                           "field (the digest law)."
                           % (row.get("situation", "?"), field))
    if running_digest is not None and row["model_digest"] != running_digest:
        return False, ("voice-steer: refused the %s vector (model digest "
                       "%s does not match the running model %s)."
                       % (row["situation"], row["model_digest"][:12],
                          str(running_digest)[:12]))
    return True, ""


def provenance_gaps(row):
    """The missing REQUIRED_FIELDS of one row (the counted --verify law)."""
    return [f for f in REQUIRED_FIELDS if f not in row]


# ---- the learned-state IO -------------------------------------------------------


def read_state():
    """The cached rows + advisory rows (a missing or broken file reads
    empty; nothing here deletes data)."""
    empty = {"format_version": FORMAT_VERSION, "vectors": [],
             "advisory": []}
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
    except Exception:
        return empty
    if not isinstance(data, dict):
        return empty
    if not isinstance(data.get("vectors"), list):
        data["vectors"] = []
    if not isinstance(data.get("advisory"), list):
        data["advisory"] = []
    return data


def write_state(data):
    """One learned-state write (indent 2, sorted keys, one trailing
    newline; the established state-file law)."""
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


# ---- the deterministic scanner (the gate's own; zero model) ---------------------


def load_scanner():
    """hooks/voice_tells.py (the deterministic scanner the gate uses),
    or None when it does not load (the advisory scan rows then skip)."""
    path = PLUGIN_DIR / "hooks" / "voice_tells.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_steer_scanner", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def scan_row_parts(vt, text):
    """(findings count, domains dict, sorted shipped labels) for one
    text, with NO text in the result (the scanner's hit strings carry a
    context excerpt, so only the label prefix before ' (near:' is kept;
    labels are shipped code strings)."""
    if vt is None:
        return None
    try:
        hits = vt.find_regex_hits(text)
        domains = {}
        for f in vt.scan_findings(text):
            dom = f.get("domain")
            domains[dom] = domains.get(dom, 0) + 1
    except Exception:
        return None
    labels = sorted({h.split(" (near:")[0] for h in hits})
    return len(hits), domains, labels


# ---- the build (one situation per call) -----------------------------------------


def build_situation(situation, position_scope):
    """The --build pipeline. Returns (exit_code, lines). Writes state
    only when a vector row lands (below the minimum, nothing caches)."""
    lines = []
    mod, caps = load_runtime()
    write_probe_row(mod, caps)
    if mod is None:
        lines.append(caps)
        return 3, lines
    missing = [bit for bit in ("activations", "generate", "steered_generate")
               if not caps.get(bit)]
    if missing:
        lines.append("voice-steer: the runtime lacks %s; the build skips "
                     "(one plain line, fail-open)." % ", ".join(missing))
        return 3, lines
    try:
        layers = sorted(int(x) for x in (mod.layer_indices() or []))
        info = mod.model_info() or {}
    except Exception as e:
        lines.append("voice-steer: the runtime did not answer the layer or "
                     "model probes (%r); the build skips."
                     % (repr(e)[:60],))
        return 3, lines
    if not layers:
        lines.append("voice-steer: the runtime probed no layers; the "
                     "build skips.")
        return 3, lines
    digest = info.get("revision_digest")
    model_name = info.get("name")
    if not (isinstance(digest, str) and digest
            and isinstance(model_name, str) and model_name):
        lines.append("voice-steer: the runtime answered no model name or "
                     "revision digest; nothing caches without model "
                     "keying (the digest law).")
        return 3, lines
    store = load_store()
    if store is None:
        lines.append("voice-steer: learn/voice_store.py did not load (the "
                     "one pool client); the build skips.")
        return 3, lines
    items = situation_pool(store, situation)
    if not items:
        lines.append("voice-steer: no pool documents carry the situation "
                     "%r; the build skips (store samples with "
                     "/voice-setup)." % situation)
        return 3, lines
    fit_keys, hold_keys = split_keys([k for k, _t in items])
    fit_items = [it for it in items if it[0] in set(fit_keys)]
    hold_items = [it for it in items if it[0] in set(hold_keys)]
    pairs_fit, drops_fit, fit_order = build_pairs(mod, layers, fit_items)
    pairs_hold, drops_hold, hold_order = build_pairs(mod, layers, hold_items)
    lines.extend(drops_fit)
    lines.extend(drops_hold)
    n_fit = len(fit_order)
    n_hold = len(hold_order)
    n_pos = n_neg = n_fit + n_hold
    lines.append("voice-steer: pairs per side: %d fit + %d hold-out "
                 "(minimum %d per side)." % (n_fit, n_hold,
                                             MIN_PAIRS_PER_SIDE))
    if n_pos < MIN_PAIRS_PER_SIDE or n_neg < MIN_PAIRS_PER_SIDE:
        lines.append("voice-steer: below the minimum of %d pairs per side; "
                     "nothing caches (n_pos=%d, n_neg=%d)."
                     % (MIN_PAIRS_PER_SIDE, n_pos, n_neg))
        return 3, lines
    if n_hold < 1:
        lines.append("voice-steer: the hold-out split has no usable pair; "
                     "the setting cannot select (nothing caches).")
        return 3, lines
    layer, hold_sep, direction = select_layer(pairs_fit, pairs_hold, layers)
    if layer is None:
        lines.append("voice-steer: no layer produced a direction; the "
                     "build skips.")
        return 3, lines
    hold_set = set(hold_order)
    hold_paired = [it for it in hold_items if it[0] in hold_set]
    neg_by_key = {key: neg for key, (_pos, neg)
                  in zip(hold_order, pairs_hold[layer])}
    scale, scale_sep, steered_vecs, steered_texts = select_scale(
        mod, direction, layer, position_scope, hold_paired, neg_by_key)
    if scale is None:
        lines.append("voice-steer: no ladder scale produced a steered "
                     "hold-out output; the build skips.")
        return 3, lines
    fit_sep = separability([p for p, _n in pairs_fit.get(layer, [])],
                           [n for _p, n in pairs_fit.get(layer, [])],
                           direction)
    drift_val = None
    if caps.get("drift"):
        try:
            drift_val = float(mod.drift([t for _k, t in hold_paired],
                                        direction, layer, scale))
        except Exception:
            drift_val = None
        if drift_val is None:
            lines.append("voice-steer: the drift metric did not compute; "
                         "the advisory drift row skips (fail-open).")
    direction_norm = math.sqrt(sum(float(x) * float(x) for x in direction))
    row = {
        "format_version": FORMAT_VERSION,
        "situation": situation,
        "model_name": model_name,
        "model_digest": digest,
        "layer": layer,
        "scale": scale,
        "position_scope": position_scope,
        "n_pos": n_pos,
        "n_neg": n_neg,
        "pool_doc_sha256": sorted(fit_keys + hold_keys),
        "fit_doc_sha256": sorted(fit_keys),
        "holdout_doc_sha256": sorted(hold_keys),
        "n_fit": n_fit,
        "n_holdout": n_hold,
        "calibration": {
            "layer_candidates": layers,
            "scale_ladder": list(SCALE_LADDER),
            "fit_separability": round(float(fit_sep), 6),
            "holdout_separability": round(float(hold_sep), 6),
            "scale_separability": round(float(scale_sep), 6),
            "drift_metric": (round(drift_val, 6)
                             if drift_val is not None else None),
            "drift_kind": DRIFT_KIND if drift_val is not None else None,
            "split_law": "fit = even key indexes, hold-out = odd "
                         "(disjoint by construction)",
        },
        "separability": round(float(hold_sep), 6),
        "direction_norm": round(float(direction_norm), 6),
        "direction": [round(float(x), 8) for x in direction],
        "built_at": _utcnow(),
    }
    advisory = build_advisory(situation, row, mod, caps,
                              hold_paired=hold_paired,
                              hold_pairs=pairs_hold[layer],
                              steered_vecs=steered_vecs,
                              steered_texts=steered_texts,
                              drift_val=drift_val, lines=lines)
    data = read_state()
    data["vectors"] = [r for r in data["vectors"]
                       if not (r.get("situation") == situation
                               and r.get("model_digest") == digest)]
    data["vectors"].append(row)
    data["advisory"].extend(advisory)
    write_state(data)
    lines.append("voice-steer: built the %s vector (model %s, digest %s, "
                 "layer %s, scale %.2f, scope %s; n_pos=%d, n_neg=%d; "
                 "fit %d, hold-out %d; minimum %d per side); cached to %s."
                 % (situation, model_name, digest[:12], layer, scale,
                    position_scope, n_pos, n_neg, n_fit, n_hold,
                    MIN_PAIRS_PER_SIDE, state_path()))
    lines.append("voice-steer: %d advisory row(s) recorded (advisory "
                 "data only; the shipped gate never reads them)."
                 % len(advisory))
    return 0, lines


def build_advisory(situation, row, mod, caps, hold_paired, hold_pairs,
                   steered_vecs, steered_texts, drift_val, lines):
    """The D2 advisory rows: paired scan deltas, the drift row, the
    projection row. Every piece fails open with one plain line; the
    rows are learned-state data (counts, shipped labels, numbers, doc
    keys; never text)."""
    advisory = []
    stamp = _utcnow()
    layer = row["layer"]
    direction = row["direction"]
    steered_by_key = dict(steered_texts)
    vt = load_scanner()
    if vt is None:
        lines.append("voice-steer: the gate scanner did not load; the "
                     "advisory scan-delta rows skip (fail-open).")
    else:
        for key, text in hold_paired:
            pool_scan = scan_row_parts(vt, text)
            without_text = ""
            if caps.get("generate"):
                try:
                    without_text = mod.zero_shot(text) or ""
                except Exception:
                    without_text = ""
            without_scan = (scan_row_parts(vt, without_text)
                            if without_text else None)
            with_text = steered_by_key.get(key, "")
            with_scan = (scan_row_parts(vt, with_text) if with_text
                         else None)
            if without_scan is None or with_scan is None:
                lines.append("voice-steer: the scan pair for %s is "
                             "incomplete; the row skips (fail-open)."
                             % key[:12])
                continue
            advisory.append({
                "kind": "scan_delta",
                "situation": situation,
                "doc_sha256": key,
                "pool_passage_findings": (pool_scan[0] if pool_scan
                                          else None),
                "without_findings": without_scan[0],
                "with_findings": with_scan[0],
                "without_domains": without_scan[1],
                "with_domains": with_scan[1],
                "without_labels": without_scan[2],
                "with_labels": with_scan[2],
                "recorded_at": stamp,
            })
    if drift_val is not None:
        advisory.append({
            "kind": "drift",
            "situation": situation,
            "layer": layer,
            "scale": row["scale"],
            "drift": drift_val,
            "metric": DRIFT_KIND,
            "recorded_at": stamp,
        })
    if steered_vecs:
        pos_vecs = [p for p, _n in hold_pairs]
        neg_vecs = [n for _p, n in hold_pairs]
        mp = (sum(project(v, direction) for v in pos_vecs) / len(pos_vecs)
              if pos_vecs else None)
        mn = (sum(project(v, direction) for v in neg_vecs) / len(neg_vecs)
              if neg_vecs else None)
        ms = (sum(project(v, direction) for v in steered_vecs)
              / len(steered_vecs))
        advisory.append({
            "kind": "projection",
            "situation": situation,
            "layer": layer,
            "scale": row["scale"],
            "mean_pos": round(float(mp), 6) if mp is not None else None,
            "mean_neg": round(float(mn), 6) if mn is not None else None,
            "mean_steered": round(float(ms), 6),
            "note": "persona-vectors-style projection row, data only; no "
                    "live monitoring code ships (arXiv:2507.21509)",
            "recorded_at": stamp,
        })
    return advisory


# ---- status / verify ------------------------------------------------------------


def status_lines():
    """The --status lines (rows, situations, digests, the minimum-n line,
    the advisory summary; n on every vector line)."""
    lines = ["voice-steer status:", "state: %s" % state_path()]
    data = read_state()
    vectors = data["vectors"]
    lines.append("vectors: %d" % len(vectors))
    for row in vectors:
        ok, _refusal = check_row(row)
        mark = "ok" if ok else "REFUSED (no digest fields)"
        lines.append("  %s | model %s digest %s | layer %s scale %s scope "
                     "%s | n_pos=%d n_neg=%d | built %s | %s"
                     % (row.get("situation", "?"),
                        row.get("model_name", "?"),
                        str(row.get("model_digest", ""))[:12],
                        row.get("layer"), row.get("scale"),
                        row.get("position_scope"), row.get("n_pos", -1),
                        row.get("n_neg", -1), row.get("built_at", "?"),
                        mark))
    lines.append("minimum per side: %d (OWNED CONVENTION, owner confirms "
                 "at mo-review); below it nothing caches."
                 % MIN_PAIRS_PER_SIDE)
    advisory = data["advisory"]
    kinds = {}
    for row in advisory:
        kinds[row.get("kind", "?")] = kinds.get(row.get("kind", "?"), 0) + 1
    lines.append("advisory rows: %d (%s) | advisory data only; the "
                 "shipped gate never reads them."
                 % (len(advisory),
                    ", ".join("%s=%d" % kv for kv in sorted(kinds.items()))
                    or "none"))
    mod, caps = load_runtime()
    if mod is None:
        lines.append("voice-steer: no local runtime is configured "
                     "(%s unset or absent); steering stays off."
                     % RUNTIME_ENV)
    else:
        bits = ", ".join("%s=%s" % (k, "yes" if caps.get(k) else "no")
                         for k in ("activations", "generate",
                                   "steered_generate", "drift"))
        lines.append("voice-steer: local runtime present (%s)." % bits)
    return lines


def verify_state():
    """The counted --verify: rows in = rows out, every digest present,
    every provenance field present; with a runtime present, every digest
    must match it (a mismatch is a refusal, exit 3). Returns
    (exit_code, lines)."""
    data = read_state()
    vectors = data["vectors"]
    n = len(vectors)
    running_digest = None
    mod, _caps = load_runtime()
    if mod is not None:
        try:
            info = mod.model_info() or {}
            running_digest = info.get("revision_digest")
        except Exception:
            running_digest = None
        if not (isinstance(running_digest, str) and running_digest):
            running_digest = None
    prov_ok = 0
    digest_ok = 0
    refusals = []
    matched = None
    for row in vectors:
        if not provenance_gaps(row):
            prov_ok += 1
        ok, refusal = check_row(row, running_digest)
        if ok:
            digest_ok += 1
        else:
            refusals.append(refusal)
        if running_digest is not None and \
                row.get("model_digest") == running_digest:
            matched = (matched or 0) + 1
    ok = (prov_ok == n) and (digest_ok == n)
    lines = ["voice-steer verify: %d vector row(s) checked" % n,
             "provenance: %d of %d rows carry every required field"
             % (prov_ok, n),
             "digests: %d of %d rows carry name + revision digest"
             % (digest_ok, n)]
    if running_digest is not None:
        lines.append("running model: %d of %d rows match the running "
                     "model digest %s"
                     % (matched or 0, n, str(running_digest)[:12]))
    lines.append("advisory rows: %d" % len(data["advisory"]))
    lines.append("result: %s" % ("ok" if ok else "NOT ok"))
    lines.extend(refusals)
    return (0 if ok else 3), lines


# ---- the CLI ----------------------------------------------------------------------


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="voice_steer.py",
        description="The B1 steering machinery: build, cache, and check "
                    "one content-matched style-direction vector per "
                    "situation for a local hooks-capable runtime "
                    "(opt-in; default OFF; fail-open without the "
                    "runtime).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--build", dest="do_build", action="store_true",
                       help="build + cache one situation's vector with "
                            "full provenance and the advisory rows")
    group.add_argument("--status", dest="do_status", action="store_true",
                       help="rows, digests, the minimum-n line, the "
                            "advisory summary")
    group.add_argument("--verify", dest="do_verify", action="store_true",
                       help="counted rows + provenance + digest checks")
    group.add_argument("--probe", dest="do_probe", action="store_true",
                       help="record the probed capability bits (the "
                            "machine-bench-style row)")
    parser.add_argument("--situation", dest="situation", default=None,
                        help="the situation tag (required with --build)")
    parser.add_argument("--position-scope", dest="scope", default="all",
                        choices=list(POSITION_SCOPES),
                        help="the closed position scope (default all)")
    args = parser.parse_args(argv)
    if not (args.do_build or args.do_status or args.do_verify
            or args.do_probe):
        print("usage: pick one verb: --build --situation S | --status | "
              "--verify | --probe", file=sys.stderr)
        return 2
    if args.do_probe:
        mod, caps = load_runtime()
        write_probe_row(mod, caps)
        if mod is None:
            print("voice-steer: no local runtime configured; the probe "
                  "row records bits=absent (steering stays off; "
                  "fail-open).")
        else:
            bits = ", ".join("%s=%s" % (k, "yes" if caps.get(k) else "no")
                             for k in sorted(caps))
            print("voice-steer: local runtime present (%s); the probe row "
                  "recorded it." % (bits or "no bits declared"))
        return 0
    if args.do_status:
        for line in status_lines():
            print(line)
        return 0
    if args.do_verify:
        code, lines = verify_state()
        for line in lines:
            print(line)
        return code
    if not args.situation:
        print("usage: --build needs --situation S (one situation per "
              "call)", file=sys.stderr)
        return 2
    code, lines = build_situation(args.situation, args.scope)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
