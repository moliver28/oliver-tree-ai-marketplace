#!/usr/bin/env python3
"""Norm-tables contract suite (W1 1.22.0 + W2 1.23.0 + W3 1.24.0; issues #268 #269 #272 #275 #276 #277).

The derived-table law as a contract test over the shipped derived tables in
``humanizer/data/``:

  aoa-derived.json              - age of acquisition (Kuperman et al. 2012)
  vad-derived.json              - valence, arousal, dominance (Warriner et al. 2013)
  rm-marker-derived.json        - RM marker categories (Johnson & Raye 1981 line)
  gamache-derived.json          - regulatory focus words (Gamache et al. 2015)
  attribution-verb-derived.json - reporting verbs (Li, Zhao & Lou 2023)
  lcm-derived.json              - LCM verb classes (Collins & Boyd 2025)

Every table (a) JSON-loads, (b) carries ``_provenance`` as its FIRST key
with the source paper, the doi, a license line, the sidecar path, the
derivation date, and the row counts, (c) keeps parallel arrays of equal
length with sorted unique lowercase single-word keys, (d) carries values in
the published range or the fixed label vocabulary, and (e) matches its
EOL-normalized sha256 pin (the ``tests/test_parity.py`` convention). The
LICENSE sidecar of each table exists and names the source doi. The
Loughran-McDonald and eMFD word lists never ship: only the derivers and
their license notices do.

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
    "rm-marker-derived.json": {
        "kind": "category",
        "count": 96,
        "arrays": ("words", "categories"),
        "labels": {"sensory-perceptual", "spatial", "temporal", "cognitive-operations"},
        "doi": "10.5093/ejpalc2021a10",
        "pin": "17b77063c27069914562f95cdab91502c8bd10d29419f8f90805e627d9654565",
    },
    "gamache-derived.json": {
        "kind": "category",
        "count": 52,
        "arrays": ("words", "categories"),
        "labels": {"promotion", "prevention"},
        "doi": "10.5465/amj.2013.0377",
        "pin": "e6ea112a6d01c1485e33ba164d39bded0680ea3f2e60520350793399a94d8b93",
    },
    "attribution-verb-derived.json": {
        "kind": "category",
        "count": 65,
        "arrays": ("words", "groups"),
        "nested": ("groups",),
        "labels": {"speech", "mental", "speech-act", "manner"},
        "source_sha": False,
        "doi": "10.3389/fpsyg.2023.1137382",
        "pin": "cc0600bed129a2c5796d2b9925069edfd6a684a048cecb922912979c487aecc2",
    },
    "lcm-derived.json": {
        "kind": "category",
        "count": 7477,
        "arrays": ("words", "categories"),
        "labels": {"dav", "iav", "sv"},
        "doi": "10.1177/0261927X251318887",
        "pin": "9f4574761d3e724a313d534fa10d515e3d2092d40d718af6ef2f70be7f2ed3b1",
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
        if want.get("source_sha", True):
            ck(re.search(r"(?i)sha256.{0,8}[0-9a-f]{64}", prov_text) is not None,
               f"{name}: provenance records a full 64-hex source file sha256")
        else:
            ck(re.search(r"(?i)sha256", prov_text) is not None
               and re.search(r"(?i)no staged file", prov_text) is not None,
               f"{name}: provenance states the source sha is absent (no staged file)")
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
        if want.get("kind", "numeric") == "category":
            for arr in want["arrays"][1:]:
                vals = obj.get(arr) or []
                if arr in want.get("nested", ()):
                    ck(all(isinstance(v, list) and v and set(v) <= want["labels"] for v in vals),
                       f"{name}: every {arr} entry is a non-empty list from the fixed vocabulary")
                else:
                    ck(set(vals) <= want["labels"],
                       f"{name}: every {arr} value sits in the fixed vocabulary",
                       str(set(vals) - want["labels"]))
        else:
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

    # the causal-relation lexicon (W3, issue #272): our selection over the
    # published causal categories; the papers define the categories only
    p = DATA / "causal-lexicon-derived.json"
    ck(p.is_file(), "causal-lexicon-derived.json: ships in humanizer/data/")
    want_pin = "0b532c5f40cf025bfe78f5a90221ccb3bac10e14acbf6e82b7966265cce4164c"
    ck(p.is_file() and eol_sha256(p) == want_pin,
       "causal-lexicon-derived.json: byte pin matches the landed table",
       eol_sha256(p)[:12] if p.is_file() else "")
    if p.is_file():
        cobj = json.loads(p.read_text(encoding="utf-8"))
        ck(next(iter(cobj)) == "_provenance",
           "causal-lexicon-derived.json: _provenance is the first key")
        cprov = " ".join(cobj.get("_provenance") or [])
        ck("Halliday" in cprov and "Kintsch" in cprov and "Wolff" in cprov,
           "causal-lexicon-derived.json: provenance names the category sources")
        ck(re.search(r"(?i)license", cprov) is not None,
           "causal-lexicon-derived.json: provenance carries a license line")
        ck(re.search(r"(?i)\brows:.*connective 10 words, causative_verb 61", cprov) is not None,
           "causal-lexicon-derived.json: the Rows chain reconciles to the shipped counts")
        ck(re.search(r"\d{4}-\d{2}-\d{2}", cprov) is not None,
           "causal-lexicon-derived.json: provenance records the derivation date")
        cwords = cobj.get("words") or []
        clabels = cobj.get("labels") or []
        ck(len(cwords) == 71 and cwords == sorted(set(cwords))
           and all(WORD_OK.match(w) for w in cwords),
           "causal-lexicon-derived.json: 71 sorted unique lowercase word keys",
           str(len(cwords)))
        ck(len(clabels) == len(cwords)
           and set(clabels) == {"connective", "causative_verb"},
           "causal-lexicon-derived.json: one vocabulary label per word")
        ck(sorted(cwords) == sorted((cobj.get("categories") or {}).get("connective", [])
                                    + (cobj.get("categories") or {}).get("causative_verb", [])),
           "causal-lexicon-derived.json: the category lists partition the words")
        clic = DATA / "causal-lexicon-derived-LICENSE.txt"
        ck(clic.is_file(), "causal-lexicon-derived.json: LICENSE sidecar ships beside the table")
        ctext = clic.read_text(encoding="utf-8") if clic.is_file() else ""
        ck("Barzilay" not in ctext and "Halliday" in ctext and "owned selection" in ctext,
           "causal-lexicon-derived.json: the sidecar names the sources and the owned selection")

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

    # the eMFD word scores never ship either: the deriver and its notice do
    ck((LEARN / "emfd_derive.py").is_file(), "emfd: the deriver ships in learn/")
    ck((LEARN / "emfd-LICENSE.txt").is_file(),
       "emfd: the license notice ships beside the deriver")
    etext = (LEARN / "emfd-LICENSE.txt").read_text(encoding="utf-8") \
        if (LEARN / "emfd-LICENSE.txt").is_file() else ""
    ck("Hopp" in etext and "2020" in etext and "never" in etext.lower(),
       "emfd: the notice cites Hopp et al. 2020 and the never-redistributed terms")
    estray = sorted(str(p.relative_to(human)) for p in human.rglob("emfd*")
                    if p.name not in ("emfd_derive.py", "emfd-LICENSE.txt"))
    ck(not estray, "emfd: no eMFD word list or derived table anywhere in the payload",
       str(estray))

    print(f"\nnorm tables contract: {len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
