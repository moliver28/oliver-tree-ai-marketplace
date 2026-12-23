#!/usr/bin/env python3
"""W3 FP bench (issue #277 wave 3; brief w3-build.md Phase A).

Measures the W1/W2 candidate battery rows on the repo's own shipped labeled
fixtures only - no new corpus, no network:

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
"""
import ast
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


def human_texts():
    p = ROOT / "tests" / "humanizer" / "fixtures" / "sitefactory_p18.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    docs = [("sitefactory_p18.candidate", obj["candidate_text"])]
    for i, t in enumerate(obj.get("sample_texts") or []):
        docs.append(("sitefactory_p18.sample%d" % (i + 1), t))
    clean = ROOT / "tests" / "fixtures" / "voice" / "clean" / "clean-notes.md"
    docs.append(("voice-clean-notes", clean.read_text(encoding="utf-8")))
    return docs


def ai_texts():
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
    return docs


# The battery's own word floor per row (SPEC min_val, min_kind w) - recorded,
# never applied to the raw bench values.
FLOORS = {mid: vb.SPEC[mid][4] for mid in vb.SPEC if vb.SPEC[mid][3] == "w"}


def main():
    human = [(name, row_values(t)) for name, t in human_texts()]
    ai = [(name, row_values(t)) for name, t in ai_texts()]
    print("BENCH SET")
    print("  human docs: %d (%d words)" % (len(human), sum(r.get("_n", 0) for _n, r in human)))
    for name, r in human:
        print("    %-28s %4d words" % (name, r.get("_n", 0)))
    print("  AI docs: %d (%d words)" % (len(ai), sum(r.get("_n", 0) for _n, r in ai)))
    for name, r in ai:
        print("    %-28s %4d words" % (name, r.get("_n", 0)))
    print("  not usable as text: data/register/ (11 aggregate-only tables, 0 docs);")
    print("                      battery goldens (seeded random-word corpus, no label)")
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
        print("  promote = no: %s" % _reason(hk, len(hv), ak, len(av), hu, au))
    return 0


def _f(x):
    return "n/a" if x is None else "%.3f" % x


def _reason(hk, hn, ak, an, hu, au):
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
    return "rule passes on paper; still needs the owner's separate ruling"


if __name__ == "__main__":
    sys.exit(main())
