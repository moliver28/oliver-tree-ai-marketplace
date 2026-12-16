#!/usr/bin/env python3
"""Per-output improvement report contract tests (rulings P1/P2/P3/P4,
athena one-sentence ruling 2026-12-05; findings AM-15, AM-16).

Run: python3 tests/humanizer/test_improvement_report.py
(also loads clean under: python -m unittest tests.humanizer.test_improvement_report)
Exit 0 = every contract gate green.

Sections:

A. the instrument stamp (AM-15)
   1. Every row type (pass, fail, skip) carries the additive `instrument`
      object with exactly six keys; learned_digests reads the literal "none"
      when no learned-state file is loaded; ruleset_version equals the plugin
      manifest version; battery_version equals the battery core constant.
   2. The digest-change law: with a runtime rules-state file present the
      digests carry voice-rules.json; two scans of an unchanged file carry
      equal digests (invariance provable from the two rows alone), and a
      changed file changes the digest (a change is detectable the same way).
   3. The stamp is additive: the scan outcome and the fail row's existing
      contract keys are unchanged, and `findings` stays the fail row's last
      key.
B. the too-short floor (P3)
   1. Boundary pairs: a 3-word and a 4-word clean pass carry the exact line
      "too short to measure: N words < 5"; a 5-word and a 6-word clean pass
      carry the event block instead.
   2. The floor binds the CLAIM layer only: a sub-floor telling text still
      fails the gate (exit 4) with its raw counts logged (logging is not
      claiming), and the gate outcome never reads the floor.
   3. Non-Latin scripts read 0 tokens under the gate tokenizer and get the
      same honest line ("too short to measure: 0 words < 5").
   4. A sub-floor BEFORE side voids the claim the same way (the line names
      the before side's count).
C. the paired improvement block (P1/P4)
   1. A full fail-then-pass pair reports the approved event forms: gate
      "fail -> pass" (U+2192 arrows), repair_hits "N -> 0" read from
      hit_count (never the budget-truncated `reported`, AM-12), per-family
      rows "k -> 0".
   2. Grammar law: the serialized block contains no "%", "average", "rate",
      "MATTR", "TTR", "MMD", "p_ai", or "voice_delta" string.
   3. Advisory exclusion: advisory keys on the pair file never reach the
      block.
   4. Family 35 rides audit-gated: its delta lives in the `family_35`
      object with the AM-13 label, not in `rows`.
   5. Honest no-change rows: equal counts render the "no change on rows X"
      form (exercised on the block builder directly; a clean pass never
      produces one).
   6. The void laws: a stamp mismatch voids the pair with no deltas; a
      pre-stamp pair file voids the same way.
   7. Pair-file fail-open: an unreadable or invalid pair file prints one
      stderr note and the gate answers normally (no block, exit 0).
   8. No block off the flip: a fail-to-fail re-scan and a suppressed-only
      pass carry no improvement block.
   9. The pairing fields: family_counts sums to hit_count; words equals the
      gate tokenizer's whole-output count.
D. absent-row rendering (P2) and the docs law
   1. The battery report renders a below-minimum row in the ruled exact
      form "absent (below row minimum: <row> needs N words)" (id + SPEC
      name + minimum), never a 0.0 fill.
   2. The battery measure-set version sync pin: the gate-path core constant
      equals BATTERY_VERSION in the full battery module.
   3. The docs carry the law: the ruling's claim-grammar tables (verbatim
      rows), the floor line, and the --pair-from flag are quoted in gate.py,
      HOOKS.md, SKILL.md, and commands/voice.md.

Privacy: no pool text anywhere; every fixture is runtime-built synthetic.
"""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                     # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"               # humanizer/
GATE = PLUGIN_DIR / "hooks" / "gate.py"
CORE = PLUGIN_DIR / "learn" / "voice_battery_core.py"
BATTERY = PLUGIN_DIR / "learn" / "voice_battery.py"
REPORT = PLUGIN_DIR / "learn" / "voice_battery_report.py"
GATE_MD = PLUGIN_DIR / "hooks" / "HOOKS.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"

fails = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gate = load_module("gate_improvement_report", GATE)
core = load_module("voice_battery_core_improvement_report", CORE)
battery = load_module("voice_battery_improvement_report", BATTERY)

# Fixtures (synthetic; the fail and clean pair repairs one targeted phrase
# set: S3 passive, S4 filler, the S6 intensifier, the register filler family).
FAILTEXT = "Very really basically, this was finalized in order to complete the setup."
FAIL35 = "Ship it. Move fast. Very really basically, this was finalized in order to complete the setup."
CLEAN = "The team finished the setup before noon."
SHORT = {3: "Team finished setup.",
         4: "Team finished the setup.",
         5: "Team finished the setup early.",
         6: "The team finished the setup early."}
NONLATIN = "\u3053\u306e\u6587\u7ae0\u306f\u975e\u5e38\u306b\u8aad\u307f\u3084\u3059\u3044\u3002"
SKIPTEXT = ("The configuration was completed in order to provide a really robust "
            "system that everybody in the building uses daily without any problems.")

STAMP_KEYS = ["battery_version", "learned_digests", "profile",
              "ruleset_version", "situation", "surface"]


def gate_env(tdp, mode=None):
    """Hermetic gate env: tmp home/log/learned, vector layer off; the gate
    mode key only when named (never inherited)."""
    env = {**os.environ, "HERMES_HOME": str(tdp), "VOICE_GATE_VECTOR": "off",
           "VOICE_GATE_LOG": str(tdp / "gate.log"),
           "VOICE_LEARNED_DIR": str(tdp / "learned")}
    env.pop("VOICE_GATE_EXCEPTIONS", None)
    env.pop("VOICE_GATE_MODE", None)
    if mode is not None:
        env["VOICE_GATE_MODE"] = mode
    return env


def run_gate(tdp, text, pair=None, mode=None):
    """One gate run; --pair-from added when a pair path is given. The text
    rides a UTF-8 temp file through the gate's explicit-UTF-8 --file read
    (the cross-OS-pinned path), so non-ASCII fixtures cross any locale
    byte-exact; stdin stays empty."""
    argv = [sys.executable, "-I", str(GATE)]
    if pair is not None:
        argv += ["--pair-from", str(pair)]
    f = tdp / "input.txt"
    f.write_text(text, encoding="utf-8")
    argv += ["--file", str(f)]
    return subprocess.run(argv, input="", capture_output=True, text=True,
                          errors="replace", env=gate_env(tdp, mode))


def write_fail(tdp, text, name="fail.json", mutate=None):
    """One real fail scan, saved as the flow would save it; mutate(ro, tdp)
    may edit the parsed row before it is written back (crafting the crafted
    pair files of B4/C3/C6)."""
    r = run_gate(tdp, text)
    assert r.returncode == 4, r.stdout + r.stderr
    row = json.loads(r.stdout)
    if mutate is not None:
        mutate(row, tdp)
    p = tdp / name
    p.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
    return p, row


def block_of(row):
    return row.get("improvement")


def manifest_version():
    return json.loads((PLUGIN_DIR / ".claude-plugin" / "plugin.json")
                      .read_text(encoding="utf-8"))["version"]


# A. the instrument stamp (AM-15) -------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    manifest = json.loads((PLUGIN_DIR / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    r_p = run_gate(tdp, CLEAN)
    r_f = run_gate(tdp, FAILTEXT)
    r_s = run_gate(tdp, SKIPTEXT, mode="skip")
    rows = {"pass": (r_p, json.loads(r_p.stdout)),
            "fail": (r_f, json.loads(r_f.stdout)),
            "skip": (r_s, json.loads(r_s.stdout))}
    for label, (r, row) in rows.items():
        ins = row.get("instrument")
        ck(r.returncode in (0, 4) and isinstance(ins, dict)
           and sorted(ins) == STAMP_KEYS,
           f"A1 {label}: the row carries the six-key instrument object",
           json.dumps(ins, sort_keys=True)[:120])
        ck(ins.get("learned_digests") == "none",
           f"A1 {label}: digests read the literal none with an empty learned dir",
           repr(ins.get("learned_digests")))
        ck(ins.get("ruleset_version") == manifest["version"],
           f"A1 {label}: ruleset_version equals the plugin manifest version",
           f"{ins.get('ruleset_version')} vs {manifest['version']}")
        ck(ins.get("battery_version") == core.BATTERY_MEASURE_SET_VERSION,
           f"A1 {label}: battery_version equals the battery core constant",
           repr(ins.get("battery_version")))
    ck(rows["pass"][1]["instrument"]["surface"] == "public"
       and rows["pass"][1]["instrument"]["situation"] == "public"
       and rows["pass"][1]["instrument"]["profile"] == "public",
       "A1 pass: the stamp carries surface, situation, profile",
       json.dumps(rows["pass"][1]["instrument"]))
    ck(rows["fail"][1].get("hit_count", 0) >= 3 and rows["skip"][1]["status"] == "skip",
       "A1: the fail and skip rows scanned their text (postures unchanged)",
       f"fail hits {rows['fail'][1].get('hit_count')}")

    # A2 digest-change law: a rules-state file enters the digest map; an
    # unchanged file re-scans equal (invariance), a changed file differs.
    home_state = tdp / "state"
    home_state.mkdir()
    state_file = home_state / "voice-rules.json"
    state_file.write_text('{"sources": {}}', encoding="utf-8")
    d1 = json.loads(run_gate(tdp, CLEAN).stdout)["instrument"]["learned_digests"]
    d2 = json.loads(run_gate(tdp, CLEAN).stdout)["instrument"]["learned_digests"]
    ck(isinstance(d1, dict) and "voice-rules.json" in d1
       and re.fullmatch(r"[0-9a-f]{64}", d1["voice-rules.json"]) is not None,
       "A2: the loaded rules-state file is digested by name (sha256 hex)",
       json.dumps(d1)[:100])
    ck(d1 == d2,
       "A2: two scans of an unchanged state carry equal digests (invariance provable)")
    state_file.write_text('{"sources": {"x": {"patterns": []}}}', encoding="utf-8")
    d3 = json.loads(run_gate(tdp, CLEAN).stdout)["instrument"]["learned_digests"]
    ck(d3 != d1,
       "A2: a changed state file changes the digest (a change is detectable)")

    # A3 additive-only: the fail row keeps its contract keys and findings last.
    frow = rows["fail"][1]
    contract = ["status", "surface", "hit_count", "reported",
                "instruction_char_budget", "instruction"]
    ck(all(k in frow for k in contract) and list(frow)[-1] == "findings"
       and "instrument" in frow and "words" in frow and "family_counts" in frow,
       "A3: the fail row keeps its contract keys with findings last",
       json.dumps(list(frow)))

# B. the too-short floor (P3) -----------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    pair_path, _ = write_fail(tdp, FAILTEXT)
    for n in (3, 4):
        r = run_gate(tdp, SHORT[n], pair=pair_path)
        b = block_of(json.loads(r.stdout))
        ck(r.returncode == 0 and b == {"too_short": f"too short to measure: {n} words < 5"},
           f"B1 {n}-word pair: the exact honest line replaces every delta",
           json.dumps(b, ensure_ascii=False))
    for n in (5, 6):
        r = run_gate(tdp, SHORT[n], pair=pair_path)
        b = block_of(json.loads(r.stdout))
        ck(r.returncode == 0 and isinstance(b, dict) and "too_short" not in b
           and b.get("gate") == "fail \u2192 pass",
           f"B1 {n}-word pair: at and above the floor the event block reports",
           json.dumps(b, ensure_ascii=False)[:120])
    # B2 the floor binds claims only: a sub-floor telling text still fails,
    # with its raw counts logged (logging is not claiming).
    telling_short = "Use solace here."
    r_t = run_gate(tdp, telling_short)
    trow = json.loads(r_t.stdout)
    toks = len(re.findall(r"[A-Za-z0-9']+", telling_short))
    ck(r_t.returncode == 4 and trow["status"] == "fail"
       and trow["hit_count"] >= 1 and isinstance(trow["family_counts"], dict)
       and trow["words"] == toks,
       "B2: a sub-floor telling text still fails with raw counts logged",
       f"exit {r_t.returncode}, hits {trow.get('hit_count')}, words {trow.get('words')}")
    # B3 non-Latin scripts read 0 tokens under the gate tokenizer.
    r_j = run_gate(tdp, NONLATIN, pair=pair_path)
    b_j = block_of(json.loads(r_j.stdout))
    ck(r_j.returncode == 0 and b_j == {"too_short": "too short to measure: 0 words < 5"},
       "B3: non-Latin text gets the same honest line (declared limit)",
       json.dumps(b_j, ensure_ascii=False))
    # B4 a sub-floor BEFORE side voids the claim the same way.
    def shrink_words(row, tdp_):
        row["words"] = 2
    pair_pre_short, _ = write_fail(tdp, FAILTEXT, name="fail_short_pre.json",
                                   mutate=shrink_words)
    r_b = run_gate(tdp, CLEAN, pair=pair_pre_short)
    b_b = block_of(json.loads(r_b.stdout))
    ck(b_b == {"too_short": "too short to measure: 2 words < 5"},
       "B4: a sub-floor before side carries the honest line too",
       json.dumps(b_b, ensure_ascii=False))

# C. the paired improvement block (P1/P4) -----------------------------------------
FORBIDDEN = ["%", "average", "rate", "mattr", "ttr", "mmd", "p_ai", "voice_delta"]
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    pair_path, pre = write_fail(tdp, FAILTEXT)
    pre_count = pre["hit_count"]
    r = run_gate(tdp, CLEAN, pair=pair_path)
    row = json.loads(r.stdout)
    b = block_of(row)
    rows_expected = {fam: f"{n} \u2192 0" for fam, n in pre["family_counts"].items()}
    ck(r.returncode == 0 and b.get("gate") == "fail \u2192 pass",
       "C1: the block reports the gate outcome flip", json.dumps(b, ensure_ascii=False)[:120])
    ck(b.get("repair_hits") == f"{pre_count} \u2192 0",
       "C1: repair hits read the untruncated hit_count (AM-12)",
       f"{b.get('repair_hits')} vs pre hit_count {pre_count}, reported {pre.get('reported')}")
    ck(b.get("rows") == rows_expected and len(rows_expected) >= 3,
       "C1: named-row count deltas render the k -> 0 forms",
       json.dumps(b.get("rows"), ensure_ascii=False))
    blob = json.dumps(b, ensure_ascii=False).lower()
    bad = [w for w in FORBIDDEN if w in blob]
    ck(not bad,
       "C2: the block carries no forbidden string (percent, average, rate, "
       "MATTR, TTR, MMD, p_ai, voice_delta)",
       repr(bad))
    ck("no_change" not in b and "void" not in b,
       "C2: the clean-pass block carries no no-change or void field",
       json.dumps(sorted(b)))
    # C3 advisory exclusion: advisory keys on the pair file never reach the block.
    def add_advisory(row_, tdp_):
        row_["p_ai"] = 0.9
        row_["voice_delta"] = 0.1
        row_["voice_fit"] = 0.72
    pair_adv, _ = write_fail(tdp, FAILTEXT, name="fail_adv.json", mutate=add_advisory)
    r_a = run_gate(tdp, CLEAN, pair=pair_adv)
    row_a = json.loads(r_a.stdout)
    blob_a = json.dumps(block_of(row_a), ensure_ascii=False).lower()
    ck("p_ai" not in blob_a and "voice_delta" not in blob_a and "voice_fit" not in blob_a
       and block_of(row_a) == b,
       "C3: advisory fields on the pair file never reach the block (P4 condition 1)",
       blob_a[:100])
    # C4 family 35 rides audit-gated: its delta lives in family_35, not rows.
    pair_35, pre_35 = write_fail(tdp, FAIL35, name="fail_35.json")
    ck("humanizer 35" in pre_35.get("family_counts", {}),
       "C4: the family-35 fixture fails the kicker budget",
       json.dumps(pre_35.get("family_counts", {})))
    r_35 = run_gate(tdp, CLEAN, pair=pair_35)
    b_35 = block_of(json.loads(r_35.stdout))
    ck("humanizer 35" not in (b_35.get("rows") or {})
       and isinstance(b_35.get("family_35"), dict)
       and b_35["family_35"]["hits"].endswith("\u2192 0")
       and "audit-gated" in b_35["family_35"]["note"]
       and "AM-13" in b_35["family_35"]["note"],
       "C4: the family-35 delta is audit-gated and labeled descriptive (AM-13)",
       json.dumps(b_35.get("family_35"), ensure_ascii=False))
    # C6 the void laws.
    (tdp / "state").mkdir()
    state_file = tdp / "state" / "voice-rules.json"
    state_file.write_text('{"sources": {}}', encoding="utf-8")
    r_v1 = run_gate(tdp, CLEAN, pair=pair_path)  # digest map now differs from pre
    b_v1 = block_of(json.loads(r_v1.stdout))
    ck(b_v1.get("void") == "instrument changed between scans; the pair is void"
       and "rows" not in b_v1 and "repair_hits" not in b_v1,
       "C6: a rule-set/learned-state change between scans voids the pair",
       json.dumps(b_v1, ensure_ascii=False))
    def strip_stamp(row_, tdp_):
        row_.pop("instrument", None)
    pair_pre_stamp, _ = write_fail(tdp, FAILTEXT, name="fail_prestamp.json",
                                   mutate=strip_stamp)
    (tdp / "state" / "voice-rules.json").unlink()
    r_v2 = run_gate(tdp, CLEAN, pair=pair_pre_stamp)
    b_v2 = block_of(json.loads(r_v2.stdout))
    ck("void" in b_v2 and "rows" not in b_v2,
       "C6: a pre-stamp pair file voids the pair the same way",
       json.dumps(b_v2, ensure_ascii=False)[:100])
    # C7 pair-file fail-open.
    r_bad = run_gate(tdp, CLEAN, pair=tdp / "missing.json")
    ck(r_bad.returncode == 0 and "improvement" not in json.loads(r_bad.stdout)
       and len(r_bad.stderr.strip().splitlines()) == 1
       and "--pair-from" in r_bad.stderr,
       "C7: an unreadable pair file warns once and the gate answers normally",
       repr(r_bad.stderr[:90]))
    junk = tdp / "junk.json"
    junk.write_text('{"status": "pass", "hit_count": 0}', encoding="utf-8")
    r_junk = run_gate(tdp, CLEAN, pair=junk)
    ck(r_junk.returncode == 0 and "improvement" not in json.loads(r_junk.stdout)
       and len(r_junk.stderr.strip().splitlines()) == 1,
       "C7: a non-fail pair file is no pair (one stderr note, no block)",
       repr(r_junk.stderr[:90]))
    # C8 no block off the flip: fail-to-fail and suppressed-only pass.
    r_ff = run_gate(tdp, FAILTEXT, pair=pair_path)
    ck(r_ff.returncode == 4 and "improvement" not in json.loads(r_ff.stdout),
       "C8: a still-failing re-scan carries no improvement block")
    exc = tdp / "exc.json"
    exc.write_text(json.dumps({"all": ["**/x.md"]}), encoding="utf-8")
    scanned = tdp / "x.md"
    scanned.write_text(FAILTEXT, encoding="utf-8")
    env_x = gate_env(tdp)
    env_x["VOICE_GATE_EXCEPTIONS"] = str(exc)
    r_sup = subprocess.run([sys.executable, "-I", str(GATE), "--file", str(scanned),
                            "--pair-from", str(pair_path)],
                           input="", capture_output=True, text=True,
                           errors="replace", env=env_x)
    sup_row = json.loads(r_sup.stdout)
    ck(r_sup.returncode == 0 and sup_row["status"] == "pass"
       and sup_row.get("suppressed_count", 0) >= 1
       and "improvement" not in sup_row,
       "C8: a suppressed-only pass carries no improvement block (rows did not move)",
       json.dumps({k: sup_row.get(k) for k in ("status", "suppressed_count")}))
    # C9 pairing fields.
    ck(sum(pre["family_counts"].values()) == pre["hit_count"]
       and pre["words"] == len(re.findall(r"[A-Za-z0-9']+", FAILTEXT)),
       "C9: family_counts sums to hit_count; words is the whole-output count",
       json.dumps(pre["family_counts"]))

# C5 honest no-change rows (block builder, grammar-complete form) -----------------
_pre = {"status": "fail", "hit_count": 3, "words": 10,
        "family_counts": {"S1": 1, "S6": 2},
        "instrument": {"ruleset_version": "x", "battery_version": "y",
                       "learned_digests": "none", "surface": "public",
                       "situation": "public", "profile": "public"}}
_stamp = {"instrument": dict(_pre["instrument"])}
b_nc = gate._improvement_block(_pre, _stamp, 10, {"S6": 2})
ck(b_nc.get("no_change") == "no change on rows S6"
   and b_nc.get("rows") == {"S1": "1 \u2192 0"},
   "C5: equal counts render the honest no-change form",
   json.dumps(b_nc, ensure_ascii=False))

# D. absent-row rendering (P2) and the docs law -----------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    cand = tdp / "cand.txt"
    cand.write_text("The team finished the setup before noon. The scanner reads the config first.",
                    encoding="utf-8")
    env_r = {**os.environ, "VOICE_LEARNED_DIR": str(tdp / "absent")}
    rr = subprocess.run([sys.executable, "-I", str(REPORT), str(cand)],
                        capture_output=True, text=True, env=env_r)
    m = re.search(r"L2-5: absent \(below row minimum: MATTR needs 200 words\)", rr.stdout)
    ck(rr.returncode == 0 and m is not None,
       "D1: below-minimum rows render the ruled exact absent form (id + name + minimum)",
       (m.group(0) if m else "no match"))
    ck("absent (below row minimum:" in rr.stdout and "(0.0)" not in rr.stdout,
       "D1: the absent form renders, never a 0.0 fill")
    ck(core.BATTERY_MEASURE_SET_VERSION == battery.BATTERY_VERSION,
       "D2: the battery measure-set version sync pin holds",
       f"{core.BATTERY_MEASURE_SET_VERSION} vs {battery.BATTERY_VERSION}")
    gate_doc = GATE.read_text(encoding="utf-8")
    hooks_doc = GATE_MD.read_text(encoding="utf-8")
    skill_doc = SKILL_MD.read_text(encoding="utf-8")
    voice_doc = VOICE_MD.read_text(encoding="utf-8")
    for label, doc, needles in (
        ("gate.py", gate_doc, ["Gate outcome flip", "no change on rows X, Y",
                               "too short to measure", "Forbidden at n=1"]),
        ("HOOKS.md", hooks_doc, ["Gate outcome flip", "no change on rows X, Y",
                                 "too short to measure: N words < 5",
                                 "Forbidden at n=1", "absent (below row minimum:",
                                 "audit-gated", "classifier swing"]),
        ("SKILL.md", skill_doc, ["instrument", "too short to measure"]),
        ("voice.md", voice_doc, ["--pair-from", "too short to measure",
                                 "k tells removed (families: ...); gate now passes"]),
    ):
        missing = [n for n in needles if n not in doc]
        ck(not missing, f"D3 {label}: the docs carry the ruling's law verbatim",
           repr(missing))
    ck(gate._plugin_version() == manifest_version(),
       "D3: the stamp's rule-set version reads the live manifest")

print(f"\nimprovement report contract: {len(fails)} failure(s)")
if fails:
    print("failed checks:")
    for name in fails:
        print(f"  - {name}")
sys.exit(1 if fails else 0)
