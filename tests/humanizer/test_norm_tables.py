#!/usr/bin/env python3
"""Norm-tables contract suite (W1, 1.22.0; issues #268 #276).

The derived-table law as a contract test over the two shipped
psycholinguistic norm tables in ``humanizer/data/``:

  aoa-derived.json  - age of acquisition (Kuperman et al. 2012)
  vad-derived.json  - valence, arousal, dominance (Warriner et al. 2013)

Every table (a) JSON-loads, (b) carries ``_provenance`` as its FIRST key
with the source paper, the doi, a license line, the sidecar path, the
derivation date, and the row counts, (c) keeps parallel arrays of equal
length with sorted unique lowercase single-word keys, (d) carries values in
the published range, and (e) matches its EOL-normalized sha256 pin (the
``tests/test_parity.py`` convention). The LICENSE sidecar of each table
exists and names the source doi. The Loughran-McDonald word list never
ships: only the deriver and its license notice do.

Run: ``python3 tests/humanizer/test_norm_tables.py`` (wired into
``scripts/verify.py``). Exit 0 = green.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATA = REPO_ROOT / "humanizer" / "data"
LEARN = REPO_ROOT / "humanizer" / "learn"

TABLES = {
    "aoa-derived.json": {
        "count": 31105,
        "arrays": ("words", "ratings"),
        "value_arrays": ("ratings",),
        "range": (1.0, 25.0),
        "doi": "10.3758/s13428-012-0210-4",
        "pin": "fc9b8a93749a4eb4b9d64952ab60af50e9cc426bc61fa4acc69f70324f802179",
    },
    "vad-derived.json": {
        "count": 13802,
        "arrays": ("words", "valence", "arousal", "dominance"),
        "value_arrays": ("valence", "arousal", "dominance"),
        "range": (1.0, 9.0),
        "doi": "10.3758/s13428-012-0314-x",
        "pin": "e0b6c28704bdfde4c45b773397f5b3cb85d6950160ffc10543281e59d23cf80f",
    },
}

WORD_OK = re.compile(r"^[a-z][a-z'-]*$")
fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def eol_sha256(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def main():
    for name, want in sorted(TABLES.items()):
        p = DATA / name
        ck(p.is_file(), f"{name}: ships in humanizer/data/")
        if not p.is_file():
            continue
        ck(eol_sha256(p) == want["pin"], f"{name}: byte pin matches the landed table",
           eol_sha256(p)[:12])
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            ck(False, f"{name}: JSON-loads", repr(e))
            continue
        ck(isinstance(obj, dict) and next(iter(obj)) == "_provenance",
           f"{name}: _provenance is the first key")
        prov = obj.get("_provenance") or []
        prov_text = " ".join(prov) if isinstance(prov, list) else str(prov)
        ck(isinstance(prov, list) and len(prov) >= 5, f"{name}: provenance block present")
        ck(want["doi"] in prov_text, f"{name}: provenance names the source doi")
        ck(re.search(r"(?i)license", prov_text) is not None,
           f"{name}: provenance carries a license line")
        ck(re.search(r"(?i)sha256.{0,8}[0-9a-f]{64}", prov_text) is not None,
           f"{name}: provenance records a full 64-hex source file sha256")
        ck(re.search(r"(?i)\brows:.*" + str(want["count"]), prov_text) is not None,
           f"{name}: provenance carries a Rows chain that reconciles to the shipped count")
        ck(re.search(r"\d{4}-\d{2}-\d{2}", prov_text) is not None,
           f"{name}: provenance records the derivation date")
        words = obj.get("words")
        ck(isinstance(words, list) and len(words) == want["count"],
           f"{name}: required row count ({want['count']})", str(len(words or [])))
        ck(isinstance(words, list) and words == sorted(set(words))
           and all(isinstance(w, str) and WORD_OK.match(w) for w in words),
           f"{name}: word keys are sorted, unique, lowercase single words")
        lens = {len(obj.get(a) or []) for a in want["arrays"]}
        ck(lens == {want["count"]}, f"{name}: parallel arrays share one length", str(lens))
        lo, hi = want["range"]
        for arr in want["value_arrays"]:
            vals = obj.get(arr) or []
            ck(all(isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
                   for v in vals),
               f"{name}: every {arr} value sits in the published range {lo} to {hi}")
            ck(len(set(vals)) > 100, f"{name}: {arr} carries real spread, not a constant")
        lic = DATA / name.replace(".json", "-LICENSE.txt")
        ck(lic.is_file(), f"{name}: LICENSE sidecar ships beside the table")
        if lic.is_file():
            text = lic.read_text(encoding="utf-8")
            ck(want["doi"] in text and re.search(r"(?i)citation|cite|attribution", text) is not None,
               f"{name}: the sidecar names the doi and the citation duty")

    # the LM word list never ships: the deriver and its notice do
    ck((LEARN / "lm_derive.py").is_file(), "lm: the deriver ships in learn/")
    ck((LEARN / "lm-LICENSE.txt").is_file(), "lm: the license notice ships beside the deriver")
    lic_text = (LEARN / "lm-LICENSE.txt").read_text(encoding="utf-8") \
        if (LEARN / "lm-LICENSE.txt").is_file() else ""
    ck("Loughran" in lic_text and "2011" in lic_text,
       "lm: the notice cites Loughran-McDonald (2011) and the academic-research terms")
    human = DATA.parent
    stray = sorted(p.name for p in DATA.glob("lm*")) \
        + sorted(str(p.relative_to(human)) for p in human.rglob("*.csv")) \
        + sorted(str(p.relative_to(human)) for p in human.rglob("lm-derived*"))
    ck(not stray, "lm: no LM word list, derived table, or raw CSV anywhere in the payload", str(stray))

    print(f"\nnorm tables contract: {len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
