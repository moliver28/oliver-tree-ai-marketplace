#!/usr/bin/env python3
"""W3 FP bench (issue #277 wave 3; brief w3-build.md Phase A).

By default measures the W1/W2 candidate battery rows on the repo's own
shipped labeled fixtures only - no new corpus, no network (the opt-in
runtime pool is described at the end of this docstring):

  human side  the non-AI-register proxy fixtures (tests/humanizer/fixtures/
              sitefactory_p18.json candidate + samples; tests/fixtures/voice/
              clean/clean-notes.md); the label provenance is proxy-only, no
              fixture is verified human authorship
  AI side     the labeled synthetic AI-register exemplars (learn/voice_brief.py
              COUNTEREXAMPLES; hooks/voice_tells.py EXEMPLARS; the tell fixture)

Not usable as bench text, with the reason recorded in the output:
  data/register/ tables are aggregate-only (their own law), straight into the
  register source, so they contribute zero documents; the battery goldens are
  a seeded random-word synthetic corpus with no human or AI-register label.

For every candidate row the script reports the per-side distribution, the
pooled human nearest-rank b99 candidate threshold (the #249 band law), the
per-side flag rate at that threshold, the separation, and Wilson 95 percent
bounds. Raw statistics are computed with the shipped table loaders and the
shipped statistic helpers; the battery's own word floors are recorded, not
applied, so that the short fixtures still produce an honest number.

Run: /Users/moliver/.local/bin/python3.11 references/humanizer/fp_bench_w3.py

--fixture-pool MANIFEST_OR_DIR (issue #298) extends BOTH labeled sides for that
run only with the runtime-only labeled fixture pool (the user-side manifest the
fetch script writes; corpus text is never committed). The shipped 10-13-word
toy samples are dropped from the pool run's distributions (their fixture file
stays untouched) and the script prints the per-file provenance report. The
pool run also evaluates the promotion rule's delta-direction check: a row
whose AI mean sits below its human mean cannot promote on a fire-above band.
The default run (no flag) prints exactly what it printed before the flag.
"""
import ast
import hashlib
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "humanizer" / "learn"))
import voice_battery as vb  # noqa: E402


def words(text):
    return vb.scan(text)["tokens"]


def wilson(k, n, z=1.96):
    """Wilson 95 percent interval for k of n; (0, 1) at n = 0."""
    if not n:
        return 0.0, 1.0
    p = k / float(n)
    d = 1.0 + z * z / n
    c = p + z * z / (2.0 * n)
    r = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return max(0.0, (c - r) / d), min(1.0, (c + r) / d)


def pctl(xs, q):
    """Nearest-rank percentile over a sorted copy (the #249 band law)."""
    if not xs:
        return None
    s = sorted(xs)
    k = max(1, int(math.ceil(q * len(s))))
    return s[min(k, len(s)) - 1]


def row_values(text):
    a = vb.scan(text)
    toks, n = a["tokens"], a["n"]
    out = {}
    if not n:
        return out
    rm = vb.category_table("rm")
    if rm:
        for mid, cat in zip(("L2-19", "L2-20", "L2-21", "L2-22"), vb.RM_CATEGORIES):
            out[mid] = 1000.0 * sum(1 for w in toks if rm.get(w) == cat) / n
    gam = vb.category_table("gamache")
    if gam:
        promo = sum(1 for w in toks if gam.get(w) == "promotion")
        prev = sum(1 for w in toks if gam.get(w) == "prevention")
        out["L9-21-promo"] = 1000.0 * promo / n
        out["L9-21-prev"] = 1000.0 * prev / n
        out["L9-21"] = (promo - prev) / float(promo + prev) if promo + prev else None
    attrib = vb.attribution_table()
    if attrib:
        out["L9-22"] = 1000.0 * sum(1 for w in toks if w in attrib) / n
    lcm = vb.category_table("lcm")
    if lcm:
        cls = [lcm[w] for w in toks if w in lcm]
        out["L2-23"] = len(cls) / float(n)
        out["L2-24"] = (sum(1 for c in cls if c == "sv") / float(len(cls))
                        if cls else None)
    aoa = vb.norm_table("aoa")
    if aoa:
        av = [aoa[w] for w in toks if w in aoa]
        cut = vb.aoa_late_cut()
        out["L2-13"] = vb.sample_mean(av) if av else None
        out["L2-14"] = (sum(1 for v in av if v > cut) / float(len(av))
                        if av and cut is not None else None)
    vad = vb.norm_table("vad")
    if vad:
        vv = [vad[w] for w in toks if w in vad]
        if vv:
            vals = [t[0] for t in vv]
            out["L2-15"] = vb.sample_mean(vals)
            out["L2-16"] = vb.sample_sd(vals)
            out["L2-17"] = vb.sample_mean([t[1] for t in vv])
            out["L2-18"] = vb.sample_mean([t[2] for t in vv])
        else:
            for mid in ("L2-15", "L2-16", "L2-17", "L2-18"):
                out[mid] = None
    out["_n"] = n
    return out


def human_texts(pool=None):
    p = ROOT / "tests" / "humanizer" / "fixtures" / "sitefactory_p18.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    docs = [("sitefactory_p18.candidate", obj["candidate_text"])]
    if pool is None:
        for i, t in enumerate(obj.get("sample_texts") or []):
            docs.append(("sitefactory_p18.sample%d" % (i + 1), t))
    clean = ROOT / "tests" / "fixtures" / "voice" / "clean" / "clean-notes.md"
    docs.append(("voice-clean-notes", clean.read_text(encoding="utf-8")))
    if pool is not None:
        docs += [("pool/" + d["id"], d["text"]) for d in pool if d["side"] == "human"]
    return docs


def ai_texts(pool=None):
    sys.path.insert(0, str(ROOT / "humanizer" / "learn"))
    import voice_brief as vbr
    docs = [("voice_brief.counterexample%d" % (i + 1), t)
            for i, t in enumerate(vbr.COUNTEREXAMPLES)]
    tells = ROOT / "humanizer" / "hooks" / "voice_tells.py"
    tree = ast.parse(tells.read_text(encoding="utf-8"))
    exemplars = []
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", None) == "EXEMPLARS"):
            exemplars = ast.literal_eval(node.value)
    docs += [("voice_tells.exemplar%02d" % (i + 1), t)
             for i, t in enumerate(exemplars)]
    tell_fix = ROOT / "tests" / "fixtures" / "voice" / "tells" / "tell-sample.md"
    docs.append(("voice-tell-sample", tell_fix.read_text(encoding="utf-8")))
    if pool is not None:
        docs += [("pool/" + d["id"], d["text"]) for d in pool if d["side"] == "ai"]
    return docs


def load_fixture_pool(path):
    """Read the runtime-only labeled pool: a manifest.json or its directory.

    Every file is verified against its recorded sha256. Returns
    (manifest path, docs) where each doc carries id, side, source, license,
    fetched, sha256, words and the document text.
    """
    p = pathlib.Path(path).expanduser()
    if p.is_dir():
        p = p / "manifest.json"
    if not p.is_file():
        raise SystemExit("fixture pool manifest not found: %s" % p)
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise SystemExit("fixture pool manifest is not valid JSON: %s: %s" % (p, exc))
    if not isinstance(obj, dict):
        raise SystemExit("fixture pool manifest must be a JSON object: %s" % p)
    sv = obj.get("schema_version")
    if type(sv) is not int or sv != 1:
        raise SystemExit("fixture pool manifest %s: unsupported schema_version %r "
                         "(expected 1)" % (p, sv))
    raw_docs = obj.get("docs")
    if not isinstance(raw_docs, list) or not raw_docs:
        raise SystemExit("fixture pool manifest %s: docs must be a non-empty array" % p)
    base = p.parent.resolve()
    seen = set()
    docs = []
    for rec in raw_docs:
        if not isinstance(rec, dict):
            raise SystemExit("fixture pool manifest %s: doc record must be an object: %r"
                             % (p, rec))
        doc_id = rec.get("id")
        if not isinstance(doc_id, str) or not doc_id:
            raise SystemExit("fixture pool manifest %s: doc record missing non-empty "
                             "string id: %r" % (p, doc_id))
        if doc_id in seen:
            raise SystemExit("fixture pool manifest %s: duplicate doc id %r" % (p, doc_id))
        seen.add(doc_id)
        side = rec.get("side")
        if side not in ("human", "ai"):
            raise SystemExit("fixture pool manifest %s: doc %r has invalid side %r "
                             "(expected 'human' or 'ai')" % (p, doc_id, side))
        rel = rec.get("path")
        if not isinstance(rel, str) or not rel:
            raise SystemExit("fixture pool manifest %s: doc %r missing path"
                             % (p, doc_id))
        target = (p.parent / rel).resolve()
        try:
            target.relative_to(base)
        except ValueError:
            raise SystemExit("fixture pool manifest %s: doc %r path %r resolves "
                             "outside the manifest directory" % (p, doc_id, rel))
        if not target.is_file():
            raise SystemExit("fixture pool manifest %s: doc %r file not found: %s"
                             % (p, doc_id, target))
        raw = target.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != rec.get("sha256"):
            raise SystemExit("fixture sha256 mismatch for %s: manifest %s, file %s"
                             % (doc_id, rec.get("sha256"), digest))
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SystemExit("fixture pool doc %s is not UTF-8: %s" % (doc_id, exc))
        docs.append(dict(rec, text=text))
    return p, docs


def toy_sample_count():
    p = ROOT / "tests" / "humanizer" / "fixtures" / "sitefactory_p18.json"
    return len(json.loads(p.read_text(encoding="utf-8")).get("sample_texts") or [])


def print_pool_report(manifest, pool):
    """Per-file provenance report for the runtime pool (pool runs only)."""
    print("\nFIXTURE POOL (runtime-only; corpus text is never committed)")
    print("  manifest: %s" % manifest)
    print("  pool docs: %d (human %d, synthetic-AI %d)" % (
        len(pool), sum(1 for d in pool if d["side"] == "human"),
        sum(1 for d in pool if d["side"] == "ai")))
    print("  shipped 10-13-word toy samples excluded from this run: %d "
          "(fixture files unchanged)" % toy_sample_count())
    for side, label in (("human", "human side"), ("ai", "synthetic-AI side")):
        print("  %s:" % label)
        for d in pool:
            if d["side"] != side:
                continue
            print("    %-46s %5d words" % (d["id"], d["words"]))
            print("      source: %s" % d["source"])
            print("      license: %s | fetched: %s | sha256: %s" % (
                d["license"], d["fetched"], d["sha256"]))


# The battery's own word floor per row (SPEC min_val, min_kind w) - recorded,
# never applied to the raw bench values.
FLOORS = {mid: vb.SPEC[mid][4] for mid in vb.SPEC if vb.SPEC[mid][3] == "w"}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    pool = None
    manifest = None
    if argv:
        if len(argv) == 2 and argv[0] == "--fixture-pool":
            manifest, pool = load_fixture_pool(argv[1])
        else:
            print("usage: fp_bench_w3.py [--fixture-pool MANIFEST_OR_DIR]",
                  file=sys.stderr)
            return 2
    human = [(name, row_values(t)) for name, t in human_texts(pool)]
    ai = [(name, row_values(t)) for name, t in ai_texts(pool)]
    print("BENCH SET")
    print("  human docs: %d (%d words)" % (len(human), sum(r.get("_n", 0) for _n, r in human)))
    for name, r in human:
        print("    %-28s %4d words" % (name, r.get("_n", 0)))
    print("  AI docs: %d (%d words)" % (len(ai), sum(r.get("_n", 0) for _n, r in ai)))
    for name, r in ai:
        print("    %-28s %4d words" % (name, r.get("_n", 0)))
    print("  not usable as text: data/register/ (11 aggregate-only tables, 0 docs);")
    print("                      battery goldens (seeded random-word corpus, no label)")
    if pool is not None:
        print_pool_report(manifest, pool)
    ids = sorted({k for _n, r in human + ai for k in r if not k.startswith("_")})
    print("\nPER ROW (raw statistics; battery word floors not applied)")
    for mid in ids:
        hv = [r[mid] for _n, r in human if r.get(mid) is not None]
        av = [r[mid] for _n, r in ai if r.get(mid) is not None]
        if not hv and not av:
            print("\n%s: no evaluable doc on either side" % mid)
            continue
        hmed, amed = pctl(hv, 0.5), pctl(av, 0.5)
        hmean = vb.sample_mean(hv) if hv else None
        amean = vb.sample_mean(av) if av else None
        delta = (amean - hmean) if (hmean is not None and amean is not None) else None
        band = pctl(hv, 0.99) if hv else None
        hk = sum(1 for v in hv if band is not None and v > band)
        ak = sum(1 for v in av if band is not None and v > band)
        hu, au = wilson(hk, len(hv)), wilson(ak, len(av))
        sep = (ak / float(len(av))) / (hk / float(len(hv))) if hv and hk else None
        print("\n%s  (SPEC floor words=%s)" % (mid, FLOORS.get(mid)))
        print("  n human=%d n AI=%d" % (len(hv), len(av)))
        print("  human: median=%s mean=%s min=%s max=%s" % (
            _f(hmed), _f(hmean), _f(min(hv) if hv else None), _f(max(hv) if hv else None)))
        print("  AI   : median=%s mean=%s min=%s max=%s" % (
            _f(amed), _f(amean), _f(min(av) if av else None), _f(max(av) if av else None)))
        print("  delta (AI mean - human mean) = %s" % _f(delta))
        print("  candidate threshold (human b99, fire above) = %s" % _f(band))
        print("  flag rate at threshold: human %d/%d = %.3f [Wilson %.3f..%.3f]  "
              "AI %d/%d = %.3f [Wilson %.3f..%.3f]" % (
                  hk, len(hv), hk / float(len(hv)) if hv else 0.0, hu[0], hu[1],
                  ak, len(av), ak / float(len(av)) if av else 0.0, au[0], au[1]))
        print("  separation (AI rate / human rate) = %s" % (
            "%.2f" % sep if sep is not None else "undefined (human rate 0)"))
        direction = None
        if pool is not None:
            direction = None if delta is None else delta >= 0
            print("  direction check (AI mean above human mean, fire-above band) = %s"
                  % ("n/a" if direction is None else ("pass" if direction else "fail")))
        print("  promote = no: %s" % _reason(hk, len(hv), ak, len(av), hu, au,
                                            direction))
    return 0


def _f(x):
    return "n/a" if x is None else "%.3f" % x


def _reason(hk, hn, ak, an, hu, au, direction=None):
    if not hn or not an:
        return "one side has no evaluable doc"
    if hn < 10:
        return ("n human=%d is below the 10-doc margin floor; Wilson upper %.3f "
                "exceeds 0.15" % (hn, hu[1]) if hu[1] > 0.15 else
                "n human=%d is below the 10-doc margin floor" % hn)
    if hu[1] > 0.15:
        return "human Wilson upper bound %.3f exceeds 0.15" % hu[1]
    if au[0] <= hu[1]:
        return "AI Wilson lower bound %.3f does not clear the human upper %.3f" % (au[0], hu[1])
    if direction is False:
        return ("delta direction is inverted (AI mean below human mean on a "
                "fire-above band)")
    return "rule passes on paper; still needs the owner's separate ruling"


if __name__ == "__main__":
    sys.exit(main())
