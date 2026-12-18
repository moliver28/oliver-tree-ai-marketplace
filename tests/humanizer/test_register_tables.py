#!/usr/bin/env python3
"""Register-tables contract suite (Wave 3, 1.21.0; issues #228 #229 #230).

The aggregate-only law as a contract test over the 11 shipped register
tables in ``humanizer/data/register/``. Every table (a) JSON-loads,
(b) carries a ``_provenance`` block with the ruling issue link, a license
line, and the build date, and (c) holds no corpus text: readable strings
outside ``_provenance`` are restricted to schema keys, fixed lexicon items,
schema labels, source ids, and taxonomy single words. Red-flag shapes
(emails, @handles, /u/ handles, URLs, scrub tokens, any string longer than
60 chars) and UNC-shape strings fail outright. The tables stay learn-side
reference targets: nothing here reads a draft and the gate path never reads
the tables (architecture law). EOL-normalized sha256 pins (the
``tests/test_parity.py`` convention) anchor the table bytes against silent
drift; a rebuild must move pins deliberately in the same commit.

Run: ``python3 tests/humanizer/test_register_tables.py`` (standalone on
both interpreters; wired into ``scripts/verify.py``). Exit 0 = green.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
REGISTER = REPO_ROOT / "humanizer" / "data" / "register"

# The 11 owner-granted tables (rulings R1/R2/R3, 2026-12-17) -> ruling issue.
TABLES = {
    "chat-burst-stats.json": 228,
    "chat-conventions.json": 228,
    "chat-disfluency-rates.json": 228,
    "chat-latency-stats.json": 228,
    "interview-hedges-rates.json": 229,
    "interview-question-stats.json": 229,
    "interview-vocab-stats.json": 229,
    "verbatim-disfluency-rates.json": 229,
    "jd-requirement-stats.json": 230,
    "resume-bullet-stats.json": 230,
    "taxonomy-coverage.json": 230,
}

# EOL-normalized sha256 pins (recorded at the byte-faithful landing, 1.21.0).
SHA_PINS = {
    "chat-burst-stats.json": "252e90220d5055efa967ebdb54c8d91b1f3c5b3b617070b8a67413c36a4d16ad",
    "chat-conventions.json": "6529ab6de3bb5da066027f584486ef53ebb1c0a9a864d923dc8320b3d5067eef",
    "chat-disfluency-rates.json": "b55ddeed3388608cbf6e75873123f1b2a66a2958739848cfd93c71234a4dad23",
    "chat-latency-stats.json": "1369f1729be86555f2d97bbae9705b9cda0b72676beb97723e0ca36a4268f3cc",
    "interview-hedges-rates.json": "85ff35d6b5abcd71a53d0f756d294b7001fe3667074f6f04a94d727a100240f5",
    "interview-question-stats.json": "aa2b8b9222448452f15ec66fe3a0e4b62c01dfcb332b9e91f35ba4e63e6b988a",
    "interview-vocab-stats.json": "2f5c2fdb455fa60471fc711b17e4aeca167e9e4943460b0e95cd7ddb2424815e",
    "jd-requirement-stats.json": "9b429ddf2aa1339a1fce7bb9ce12bc1fe7a26f5cc81220298131942b834203c6",
    "resume-bullet-stats.json": "35121fe150fbd9cba188b65cad3eb7b661d4ec63b151341819c730a605ac0995",
    "taxonomy-coverage.json": "63aed30041084bf312e0a503197f3616c067743a961a363b74311c34f34c521e",
    "verbatim-disfluency-rates.json": "4f18af07b127194604a2d1082cf142783e9ddc15bc8d2a3e15c391e4de43883c",
}

# Declared readable-string classes outside _provenance (mirrors the builder's
# privacy scan: fixed lexicon items, schema labels, source registry ids).
LEXICON = set()
LEXICON.update(["i think", "i guess", "i mean", "i believe", "not sure", "dunno", "maybe",
                "probably", "kind of", "kinda", "sort of", "sorta", "seems like", "sounds like",
                "sounds good", "lmk", "no worries", "my bad", "sorry"])
LEXICON.update(["i think", "i guess", "i mean", "kind of", "sort of", "kinda", "sorta",
                "maybe", "perhaps", "probably", "i believe", "i'm not sure", "not sure",
                "i don't know", "it seems", "seems like", "a bit", "a little", "somewhat",
                "more or less", "depends", "possibly", "apparently", "guess"])
LEXICON.update(["not sure", "i don't know", "no idea", "unclear"])
LEXICON.update(["usability-ease", "usefulness", "friction", "affect-pos", "affect-neg", "time-value"])
SCHEMA_LABELS = {"message", "1k words", "letter-starting message", "message (>=3 words)",
                 "conversation", "channel", "channel_pooled", "unavailable", "seconds",
                 "5+", "<5s", "5-30s", "30s-2m", "2-10m", "10m-1h", "1-6h", "6-24h", ">=24h"}
SOURCE_IDS = {"slack-chats", "ubuntu-dialogue", "discord-openmicae", "nus-sms", "soc-2508",
              "soda", "anthropic-interviewer", "annomi", "ladderteam-transcripts", "ami",
              "ami-meetings", "icsi", "icsi-meetings", "callcenter-en", "linkedin-posts",
              "anthropic-participants", "annomi-all-speakers", "annomi-client",
              "annomi-therapist", "djinni-candidate-profiles", "djinni-job-descriptions",
              "djinni-candidate-profiles + djinni-job-descriptions"}
ALLOWED = LEXICON | SCHEMA_LABELS | SOURCE_IDS

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HANDLE_RE = re.compile(r"(^|[\s\"'\(])@[A-Za-z0-9_]{3,}")
UREDDIT_RE = re.compile(r"(^|[\s\"'\(])/u/[A-Za-z0-9_-]{3,}")
URL_RE = re.compile(r"https?://|\bwww\.|\b[a-z0-9-]{2,}\.(?:com|org|net|io|co|ua|me|dev)\b")
SCRUB_RE = re.compile(r"\b[A-Z]\+[0-9a-f]{8}\b|\bH[0-9a-f]{8}\b|"
                      r"\b(?:email_broken|email|url|phone|ssn|address|handle|ureddit|"
                      r"name_header|name_label|name_self|license|dob|age)-[0-9a-f]{8}\b")
UNC_RE = re.compile(r"^(?:\\\\|//).+")
SINGLE_WORD_RE = re.compile(r"^[a-z][a-z'-]{1,}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LICENSE_RE = re.compile(r"(?i)\b(license|cc[- ]by|mit|apache)")

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def eol_sha256(path: Path) -> str:
    """EOL-normalized content hash (the tests/test_parity.py convention)."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def classify(path, node, in_prov, out, taxonomy_mode=False):
    """Walk one table: dict keys are schema keys (allowed); strings under
    _provenance are allowed; every other string must hit a declared class
    or a declared shape, and must never match a red-flag pattern."""
    if isinstance(node, dict):
        for k, v in node.items():
            out["keys"] += 1
            classify(path, v, in_prov or k == "_provenance", out,
                     taxonomy_mode and k == "top_uncovered")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            classify(path, v, in_prov, out, taxonomy_mode)
    elif isinstance(node, str):
        out["strings_total"] += 1
        if in_prov:
            out["provenance_strings"] += 1
            if UNC_RE.match(node):
                out["violations"].append((path, "unc-shape provenance string", node[:60]))
            return
        if UNC_RE.match(node):
            out["violations"].append((path, "unc-shape string", node[:60]))
            return
        if taxonomy_mode and SINGLE_WORD_RE.match(node):
            out["taxonomy_words"] += 1
            return
        if node in ALLOWED:
            out["declared_strings"] += 1
            return
        out["violations"].append((path, node[:120]))
        for name, rx in (("email", EMAIL_RE), ("handle", HANDLE_RE), ("ureddit", UREDDIT_RE),
                         ("url", URL_RE), ("scrub_token", SCRUB_RE)):
            if rx.search(node):
                out["redflag_hits"].append((path, name, node[:80]))
        if len(node) > 60:
            out["redflag_hits"].append((path, "long_span", node[:80]))


def check_provenance(name, prov, issue):
    """The _provenance contract: ruling issue link + license line + dates +
    the aggregate-only flag (law: aggregates only, no corpus text)."""
    ck(isinstance(prov, dict), f"{name}: _provenance is an object")
    if not isinstance(prov, dict):
        return
    link = prov.get("issue", "")
    ck(isinstance(link, str) and link.endswith(f"/issues/{issue}"),
       f"{name}: _provenance.issue links ruling issue #{issue}", str(link)[:90])
    ck(bool(prov.get("ruling")), f"{name}: _provenance.ruling line present")
    ck(bool(DATE_RE.match(str(prov.get("ruling_date", "")))),
       f"{name}: _provenance.ruling_date is a date")
    ck(bool(DATE_RE.match(str(prov.get("build_date", "")))),
       f"{name}: _provenance.build_date is a date")
    lic = " ".join(str(v) for v in prov.values() if isinstance(v, str))
    ck(bool(LICENSE_RE.search(lic)),
       f"{name}: _provenance carries a license line")
    ck(prov.get("aggregate_only") is True,
       f"{name}: _provenance.aggregate_only is true")


def main():
    present = sorted(p.name for p in REGISTER.glob("*.json")) if REGISTER.is_dir() else []
    ck(REGISTER.is_dir(), "register dir exists beside data/PROVENANCE.md",
       str(REGISTER))
    ck(present == sorted(TABLES), "exactly the 11 granted tables, no extras",
       str(present))

    for name in sorted(TABLES):
        p = REGISTER / name
        if not p.is_file():
            continue
        pin = eol_sha256(p)
        ck(pin == SHA_PINS[name], f"{name}: byte pin matches the landed table",
           f"{pin[:12]} != pinned {SHA_PINS[name][:12]}")
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            ck(isinstance(obj, dict), f"{name}: JSON-loads to an object")
        except Exception as e:
            ck(False, f"{name}: JSON-loads", repr(e))
            continue
        check_provenance(name, obj.get("_provenance"), TABLES[name])
        if name == "jd-requirement-stats.json":
            prov = obj.get("_provenance", {})
            note = str(prov.get("learn_side_note", ""))
            ck("learn" in note.lower(),
               "jd table: learn-side reference-target note present (never a gate target)")
        out = {"keys": 0, "strings_total": 0, "provenance_strings": 0,
               "taxonomy_words": 0, "declared_strings": 0, "violations": [],
               "redflag_hits": []}
        classify(name, obj, False, out, taxonomy_mode=name == "taxonomy-coverage.json")
        ck(not out["violations"], f"{name}: no undeclared readable strings",
           f"{out['violations'][:3]}")
        ck(not out["redflag_hits"], f"{name}: no text-span / PII red flags",
           f"{out['redflag_hits'][:3]}")
        ck(out["provenance_strings"] > 0 and out["keys"] > 0,
           f"{name}: provenance + schema-key strings present",
           f"prov={out['provenance_strings']} keys={out['keys']}")

    print(f"\nregister tables contract: {len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
