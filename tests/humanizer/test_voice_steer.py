#!/usr/bin/env python3
"""Tier B local-runtime extras contract tests (issue #174).

The four opt-in extras (B1 steering, B2 adapter wrapper + loader, B3
decode profile, B4 guided decode) live in three learn-side modules:
learn/voice_steer.py, learn/voice_adapter.py, learn/voice_decode.py.
Everything is OFF by default and fails open without the runtime: the
VOICE_LOCAL_RUNTIME env key names an adapter module (any hooks-capable
backend, capability-probed, never a named dependency), and an unset
key is one plain skip line. The athena-bound math pins run against a
deterministic fake activation source (a runtime-built adapter file; no
real runtime is needed to verify the math). The shipped zero-model,
zero-network gate never reads any Tier B module or its advisory rows
(grep-pinned; gate.py, voice_check.py, voice_tells.py byte-identical
to the develop head d320893, pinned below). Pins that need a REAL
local runtime run only when the machine's capability probe succeeds,
else they print counted SKIP lines (the voice_store duckdb SKIP
pattern). No pool text in any test: fixtures are runtime-built
synthetic.

Run: python3 tests/humanizer/test_voice_steer.py
(also loads clean under: python -m unittest tests.humanizer.test_voice_steer)
Exit 0 = every contract gate green.

Sections:

A. the module laws (always run)
   1. The three modules exist, import stdlib only at module scope (no
      torch/transformers/duckdb/onnxruntime at the top), carry a
      main(), and carry no U+2014 character.
   2. The owned constants: MIN_PAIRS_PER_SIDE == 3 (OWNED CONVENTION),
      the closed SCALE_LADDER + POSITION_SCOPES, the FIXED GUIDE_CAP
      == 2, the never-trains line in the adapter wrapper.
B. the math pins (fake activation source; always run)
   1. Construction = mean-difference over content-matched pairs
      (crafted pairs give the exact direction).
   2. The held-out split law: sorted keys, even indexes fit, odd
      indexes select; disjoint by construction; deterministic.
   3. Separability: the standardized projection margin separates
      crafted sides; equal sides read 0.
   4. Layer selection on the hold-out split only: the argmax layer
      wins; a tie breaks to the lower layer.
   5. Scale selection over the closed ladder: argmax wins; a tie
      breaks to the smaller scale.
   6. The refusing loader: a row with no digest fields is refused; a
      digest mismatch is refused; a match passes.
   7. Pair construction drop law: a passage with no zero-shot output
      or a missing layer contributes no pair (one plain line).
C. B1 build end-to-end (the fake adapter through the CLI)
   1. --build --situation blog: exit 0, the counted pair line, the
      built line with n_pos/n_neg and the minimum named, the advisory
      count line.
   2. The cached row: every provenance field present, the split sizes,
      the pool doc sha256 lists match the fixture keys, the direction
      is a non-empty float list, built_at parses as RFC 3339 UTC.
   3. The advisory rows: paired scan_delta rows (counts + shipped
      labels, no text), the drift row, the projection row.
   4. --verify with the runtime present: every digest matches, exit 0;
      a tampered digest row answers the mismatch refusal, exit 3.
   5. --verify with a digest-field-stripped row: refused, exit 3.
   6. Minimum-n fail-open: a 2-document pool answers exit 3 with the
      line naming the minimum (3) and caches nothing.
   7. Absent runtime: --build answers exit 3 with one plain skip line.
   8. Closed position scope: an unknown --position-scope answers exit
      2.
D. B2 wrapper + loader (the fake adapter through the CLI)
   1. --train happy path: the never-trains line prints first, the
      user's entry point runs, exit 0; no weight-shaped file lands in
      the learned dir.
   2. --train refusals: a config with no base-model digest, an absent
      entry point, an absent input - one plain line each, exit 3.
   3. --register: the row lands (sha256, base model digest, rank,
      situation, stamp); a digest-less config refuses; re-register is
      idempotent (one row).
   4. --verify with the runtime present: match, exit 0; a tampered
      digest answers the mismatch refusal, exit 3.
E. B3 decode profile
   1. --write-profile: exit 0; the ban count equals the shipped list;
      the (kind, pattern, label) set matches the shipped list exactly.
   2. --verify: the written profile reads ok; a tampered label answers
      "does NOT match", exit 3.
   3. Fail-open: without a runtime the profile still writes (one plain
      line); with the fake runtime the token_bans hand-off line
      prints.
F. B4 guided decode
   1. The cost line prints FIRST (before any model work).
   2. Convergence: a dirty paragraph regenerates with the violation
      named (the instruction carries a shipped label), then delivers
      clean; the per-paragraph call count stays inside 1 + cap.
   3. The fixed cap: a permanently dirty answer stops at 2
      regenerations per paragraph, the stop line prints, exit 0.
   4. Absent runtime: one plain skip line, exit 3. No text: exit 2.
G. the machine-bench-style probes
   1. Each module's --probe records its row in the shared
      voice-tierb-probe.json (present + caps + stamp); all three rows
      coexist.
   2. Without a runtime: one skip line, exit 0, the row records
      present: false.
H. zero gate-path (always run)
   1. gate.py / voice_check.py / voice_tells.py are byte-identical to
      the develop head (EOL-normalized sha256 pins, d320893).
   2. commands/voice.md is byte-identical (the default flow does not
      change).
   3. No scan hook imports or names any Tier B module (grep pin).
I. privacy (always run)
   1. The pool marker lands in NO repo file (the tree-walk pin).
   2. The learned-state rows carry no text (no marker, no fixture
      sentence in the cached JSON).
J. doc pins (always run)
   1. learned/README.md carries the Tier B section: the opt-in law,
      the fail-open law, the digest-refusal law, the minimum-n
      convention, the D2 advisory rows, the gate never reads them.
   2. learn/LEARN-VOICE.md carries the Tier B pointer.
   3. plugin.yaml lists the three modules; README.md names the extras;
      PROVENANCE.md carries the row with the OWNED CONVENTION markers;
      SKILL.md carries the one Surface-contract bullet.
K. parity + usage (always run)
   1. Version parity 1.12.0: SKILL.md frontmatter == plugin.json ==
      marketplace.json == plugin.yaml, the changelog entry, the
      verify.py pin.
   2. Usage: each module's no-verb and missing-argument cases answer
      exit 2.
L. real-runtime pins (SKIP-counted without a real local runtime)
"""
import ast
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent      # tests/humanizer/
REPO_ROOT = HERE.parent.parent                      # the repository root
PLUGIN_DIR = REPO_ROOT / "humanizer"                # humanizer/
TOOL = PLUGIN_DIR / "learn" / "voice_steer.py"
ADAPTER_TOOL = PLUGIN_DIR / "learn" / "voice_adapter.py"
DECODE_TOOL = PLUGIN_DIR / "learn" / "voice_decode.py"
VOICE_MD = PLUGIN_DIR / "commands" / "voice.md"
LEARNED_README = PLUGIN_DIR / "learned" / "README.md"
LEARN_VOICE = PLUGIN_DIR / "learn" / "LEARN-VOICE.md"
SKILL_MD = PLUGIN_DIR / "SKILL.md"
PLUGIN_YAML = PLUGIN_DIR / "plugin.yaml"
PROVENANCE = REPO_ROOT / "PROVENANCE.md"
README = REPO_ROOT / "README.md"
MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
PLUGIN_JSON = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
CHANGELOG = PLUGIN_DIR / "CHANGELOG.md"
VERIFY_PY = REPO_ROOT / "scripts" / "verify.py"

# EOL-normalized sha256 pins: gate.py and voice_tells.py moved in 1.17.0
# (epic #243: the capitalization family and the situation filter); voice_check.py
# keeps its 1.16.3 hash.
GATE_SHA = {
    "gate.py": "dc0be4ba162ed29432f5cb7dedda064b59843fb29601c48e16b60999ff04a388",
    "voice_check.py": "835fc923985efce0fa9c9511b87146c9e9fb3e89d5bb7fd2018f77b8e37ef85e",
    "voice_tells.py": "bed641dacaa587572516eb5acd7a005f035410dcc35ad6bc96a11c31250a3ab0",
}

# The flow doc stays byte-identical to the develop head (the Tier B
# extras are learn-side; the /voice flow text does not change).
VOICE_MD_SHA = "c08395d154e5d591ff94e27b177b55096493e7e6827a5f53a6943482965bd56f"  # 1.20.0: the glossary section moves the doc

fails = []
skips = []


def ck(cond, name, detail=""):
    if cond:
        print(f"OK   {name}")
    else:
        print(f"FAIL {name}" + (f" ({detail})" if detail else ""))
        fails.append(name)


def sk(name, why):
    print(f"SKIP {name} ({why})")
    skips.append(name)


def eol(text):
    return text.replace("\r\n", "\n")


def sha(path):
    return hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_module(name, path):
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


steer = load_module("voice_steer_test", TOOL)
adapter = load_module("voice_adapter_test", ADAPTER_TOOL)
decode = load_module("voice_decode_test", DECODE_TOOL)

# The shipped closed register list (the B3 profile must match it exactly).
vt = load_module("voice_tells_contract", PLUGIN_DIR / "hooks" / "voice_tells.py")


# ---- the deterministic fake activation source (runtime-built) ---------------

FAKE_ADAPTER = '''\
import hashlib
import os


def _vec(seed, layer):
    h = hashlib.sha256((seed + "|%d" % layer).encode("utf-8")).digest()
    return [((b / 255.0) - 0.5) + (0.9 if i == 0 and b % 2 == 0 else 0.0)
            for i, b in enumerate(h[:16])]


def capabilities():
    return {"activations": True, "generate": True, "steered_generate": True,
            "drift": True, "token_bans": True}


def model_info():
    return {"name": "fake-local-model", "revision_digest": "a" * 64}


def layer_indices():
    return [3, 7]


def activations(text, layers):
    return {int(l): _vec(text, l) for l in layers}


def zero_shot(text):
    return ("In order to unlock seamless value at the end of the day, "
            "consider the platform: " + text[:32])


def steered_generate(text, direction, layer, scale, position_scope):
    return "plain words carry the point across and stay steady. " + text[:16]


def drift(texts, direction, layer, scale):
    return 0.25 + 0.01 * int(layer) + float(scale)


def generate(text, instruction=None):
    log = os.environ.get("FAKE_ADAPTER_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write("call instruction=%s\\n" % ("yes" if instruction
                                                 else "no"))
        if instruction:
            with open(log, "a", encoding="utf-8") as fh:
                fh.write("instruction=%s\\n" % instruction[:200])
    if instruction and os.environ.get("FAKE_ADAPTER_MODE") != "dirty":
        return "plain words carry the point across and stay steady."
    return ("In order to unlock seamless value at the end of the day, "
            "keep the momentum going across the platform.")


def apply_token_bans(profile):
    return int(profile.get("count", 0))
'''

DIRTY_TEXT = ("In order to unlock seamless value at the end of the day, "
              "keep the momentum going across the platform.")


def write_fake_adapter(tdp):
    path = tdp / "fake_adapter.py"
    path.write_text(FAKE_ADAPTER, encoding="utf-8")
    return path


# ---- synthetic pool fixtures (runtime-built; never real pool text) ----------
MARKER = "-".join(["ZQTIERBMARKER", "9d1"])

_PARA = ("the weekly report keeps the numbers in plain rows and the team "
         "reads it before the call. We kept the draft short and the "
         "sentences steady. The reviewers asked for fewer claims, so the "
         "draft names its sources. " + MARKER + " The rollout stayed "
         "calm and the notes stayed small.")


def write_pool(ref, n, situation="blog"):
    """n synthetic documents in the flat file pool layout."""
    pool = ref / "pool"
    pool.mkdir(parents=True, exist_ok=True)
    keys = []
    for i in range(n):
        text = _PARA + " Passage number %d stays plain and checked." % i
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        keys.append(key)
        (pool / (key[:16] + ".txt")).write_text(text, encoding="utf-8")
        (pool / (key[:16] + ".json")).write_text(json.dumps(
            {"format_version": 1, "measure_set": "1.3.0",
             "situation": situation, "words": 60, "measures": {}},
            indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return keys


def base_env(tdp, runtime=True):
    """A clean env for one subprocess run: relocated dirs, the fake
    runtime adapter when asked, the files backend."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("VOICE_REFERENCE_DIR", "VOICE_STORE_BACKEND",
                        "VOICE_STORE_DIR", "VOICE_LEARNED_DIR",
                        "VOICE_LOCAL_RUNTIME", "VOICE_LEARNED_DIR")}
    env["VOICE_LEARNED_DIR"] = str(tdp / "learned")
    env["VOICE_REFERENCE_DIR"] = str(tdp / "ref")
    if runtime:
        env["VOICE_LOCAL_RUNTIME"] = str(tdp / "fake_adapter.py")
    return env


def run_tool(tool, args, env):
    try:
        return subprocess.run([sys.executable, "-I", str(tool)] + args,
                              capture_output=True, text=True,
                              errors="replace", env=env)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "tool missing")


# A. the module laws ---------------------------------------------------------------
STD_OK = {"argparse", "datetime", "hashlib", "importlib.util", "json",
          "math", "os", "subprocess", "sys", "pathlib"}
NEVER_LAZY = {"torch", "transformers", "duckdb", "onnxruntime"}

for tool, label in ((TOOL, "voice_steer"), (ADAPTER_TOOL, "voice_adapter"),
                    (DECODE_TOOL, "voice_decode")):
    mod = {"voice_steer": steer, "voice_adapter": adapter,
           "voice_decode": decode}[label]
    ck(mod is not None,
       f"module: learn/{label}.py exists and imports (with main())")
    if mod is None:
        continue
    tree = ast.parse(tool.read_text(encoding="utf-8"))
    top_imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            top_imports.add(node.module)
    ck(top_imports <= STD_OK,
       f"module: {label} imports stdlib only at module scope",
       str(sorted(top_imports)))
    ck(not any(m in top_imports for m in NEVER_LAZY),
       f"module: {label} names no runtime library at the top")
    ck(any(isinstance(n, ast.FunctionDef) and n.name == "main"
           for n in tree.body),
       f"module: {label}.main() present (the learn-tool convention)")
    src = tool.read_text(encoding="utf-8")
    ck("\u2014" not in src,
       f"style: {label} carries no U+2014 character (the output ban)")

if steer is not None:
    ck(steer.MIN_PAIRS_PER_SIDE == 3,
       "constant: the minimum-n convention is 3 pairs per side "
       "(OWNED CONVENTION)")
    ck(steer.SCALE_LADDER == (0.5, 1.0, 1.5, 2.0),
       "constant: the scale ladder is closed (0.5/1.0/1.5/2.0)")
    ck(steer.POSITION_SCOPES == ("all", "completion", "last"),
       "constant: the position scope vocabulary is closed")
    ck("OWNED CONVENTION" in TOOL.read_text(encoding="utf-8"),
       "module: the minimum-n convention carries the OWNED CONVENTION "
       "marker")
else:
    ck(False, "constant: the minimum-n convention is 3 pairs per side "
              "(voice_steer missing; red before the build)")

if adapter is not None:
    ck("never trains anything" in ADAPTER_TOOL.read_text(encoding="utf-8"),
       "module: the never-trains law is stated in the adapter wrapper")
else:
    ck(False, "module: the never-trains law is stated in the adapter "
              "wrapper (voice_adapter missing; red before the build)")

if decode is not None:
    ck(decode.GUIDE_CAP == 2,
       "constant: the guided-decode cap is fixed at 2")
else:
    ck(False, "constant: the guided-decode cap is fixed at 2 "
              "(voice_decode missing; red before the build)")

# B. the math pins ------------------------------------------------------------------
if steer is not None:
    # 1. construction = mean-difference over content-matched pairs
    pairs = [([1.0, 3.0], [1.0, 1.0]), ([3.0, 5.0], [1.0, 1.0])]
    got = steer.mean_difference(pairs)
    ck(got == [1.0, 3.0],
       "math: the direction is the mean difference over the "
       "content-matched pairs",
       str(got))
    ck(steer.mean_difference([]) == [],
       "math: no pairs give no direction (fail-open shape)")
    # 2. the held-out split law
    keys = ["k5", "k1", "k4", "k2", "k3"]
    fit, hold = steer.split_keys(keys)
    ck(fit == ["k1", "k3", "k5"] and hold == ["k2", "k4"],
       "math: the split is sorted even/odd (fit = even indexes)",
       str((fit, hold)))
    ck(not (set(fit) & set(hold)) and set(fit) | set(hold) == set(keys),
       "math: the split is disjoint by construction and covers the "
       "pool (the fit split is never the select split)")
    fit2, hold2 = steer.split_keys(keys)
    ck((fit, hold) == (fit2, hold2),
       "math: the split is deterministic (same keys, same splits)")
    # 3. separability
    direction = [1.0, 0.0]
    pos = [[2.0, 0.0], [3.0, 0.0]]
    neg = [[-2.0, 0.0], [-3.0, 0.0]]
    sep = steer.separability(pos, neg, direction)
    ck(sep > 4.0,
       "math: separability is the standardized projection margin "
       "(positive when the sides separate)",
       str(sep))
    ck(steer.separability(pos, pos, direction) == 0.0,
       "math: equal sides read separability 0")
    ck(steer.separability([], neg, direction) == 0.0,
       "math: an empty side reads separability 0 (fail-open shape)")
    # 4. layer selection: hold-out only, argmax, ties to the lower layer
    fit_pairs = {3: [([2.0], [0.0]), ([3.0], [0.0]), ([2.5], [0.0])],
                 7: [([1.0], [0.0]), ([3.0], [0.0]), ([2.0], [0.0])]}
    hold_pairs = {3: [([2.0], [0.0]), ([3.0], [0.0])],
                  7: [([1.0], [1.0]), ([1.1], [1.0])]}
    layer, sep_l, direction_l = steer.select_layer(fit_pairs, hold_pairs,
                                                   [3, 7])
    ck(layer == 3,
       "math: the layer with the higher hold-out separability wins "
       "(selection rides the hold-out split only)",
       f"layer={layer} sep={sep_l}")
    tie_fit = {3: [([2.0], [0.0]), ([3.0], [0.0]), ([2.5], [0.0])],
               7: [([2.0], [0.0]), ([3.0], [0.0]), ([2.5], [0.0])]}
    tie_hold = {3: [([2.0], [0.0]), ([3.0], [0.0])],
                7: [([2.0], [0.0]), ([3.0], [0.0])]}
    tie_layer, _s, _d = steer.select_layer(tie_fit, tie_hold, [3, 7])
    ck(tie_layer == 3,
       "math: a separability tie breaks to the lower layer")
    # 5. scale selection: argmax over the ladder, ties to the smaller scale
    class FakeScaleMod:
        def __init__(self, mapping):
            self.mapping = mapping
        def steered_generate(self, text, direction, layer, scale, scope):
            return "%s|s%.2f" % (text, scale)
        def activations(self, text, layers):
            scale = float(text.rsplit("|s", 1)[1])
            val = self.mapping.get(scale, [0.0, 1.0])
            return {int(l): list(val) for l in layers}
    neg_by_key = {"k2": [0.0, 0.0], "k4": [0.0, 0.0]}
    items = [("k2", "t2"), ("k4", "t4")]
    got_scale, got_sep, _vecs, _texts = steer.select_scale(
        FakeScaleMod({0.5: [1.0, 1.0], 1.0: [2.0, 0.0]}),
        [1.0, 0.0], 3, "all", items, neg_by_key)
    ck(got_scale == 1.0,
       "math: the scale with the higher hold-out separability wins "
       "(argmax over the closed ladder; separability is the "
       "projection-margin shape)",
       f"scale={got_scale} sep={got_sep}")
    tie_scale, _s2, _v2, _t2 = steer.select_scale(
        FakeScaleMod({0.5: [2.0, 0.0], 1.0: [3.0, 0.0]}),
        [1.0, 0.0], 3, "all", items, neg_by_key)
    ck(tie_scale == 0.5,
       "math: a scale tie breaks to the smaller ladder step",
       f"scale={tie_scale}")
    # 6. the refusing loader
    ok_row = {"situation": "blog", "model_name": "m",
              "model_digest": "a" * 64}
    good, _line = steer.check_row(ok_row, "a" * 64)
    ck(good, "loader: a matching digest row passes")
    bad_missing, line_missing = steer.check_row({"situation": "blog"})
    ck(not bad_missing and "digest law" in line_missing,
       "loader: a row with no digest fields is refused (one plain "
       "refusal line)")
    bad_mismatch, line_mismatch = steer.check_row(ok_row, "b" * 64)
    ck(not bad_mismatch and "does not match the running model"
       in line_mismatch,
       "loader: a digest mismatch is refused (one plain refusal line)")
    ck(steer.provenance_gaps(dict(ok_row)) != [],
       "loader: a row missing provenance fields reports the gaps")
    full_row = dict(ok_row)
    for f in steer.REQUIRED_FIELDS:
        full_row.setdefault(f, "x")
    ck(steer.provenance_gaps(full_row) == [],
       "loader: a row with every required field reports no gaps")
else:
    for name in ("math: the direction is the mean difference",
                 "math: the split law pins",
                 "math: the separability pins",
                 "math: the selection pins",
                 "loader: the refusing loader pins"):
        ck(False, name + " (voice_steer missing; red before the build)")

# 7. the pair drop law (needs the module + a fake source object)
if steer is not None:
    class DropMod:
        def zero_shot(self, text):
            return "" if "EMPTY" in text else "zero shot: " + text[:16]
        def activations(self, text, layers):
            if "NOACT" in text:
                return {}
            return {int(l): [1.0, 0.0] for l in layers}
    pairs_by_layer, drops, order = steer.build_pairs(
        DropMod(), [3, 7], [("k1", "EMPTY"), ("k2", "NOACT"),
                            ("k3", "fine"), ("k4", "fine")])
    ck(len(drops) == 2 and order == ["k3", "k4"]
       and all(len(v) == 2 for v in pairs_by_layer.values()),
       "math: a passage with no zero-shot output or a missing layer "
       "contributes no pair (one plain line each, fail-open)",
       str((len(drops), order)))
else:
    ck(False, "math: the pair drop law pin (voice_steer missing; red "
              "before the build)")

# C. B1 build end-to-end ------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    write_fake_adapter(tdp)
    write_pool(tdp / "ref", 6)
    if steer is not None:
        env = base_env(tdp)
        r = run_tool(TOOL, ["--build", "--situation", "blog"], env)
        ck(r.returncode == 0 and "built the blog vector" in r.stdout,
           "build: --build --situation blog answers exit 0 with the "
           "built line",
           f"exit={r.returncode} out={r.stdout[:200]!r} "
           f"err={r.stderr[:160]!r}")
        ck("pairs per side: 3 fit + 3 hold-out" in r.stdout
           and "minimum 3 per side" in r.stdout,
           "build: the counted pair line names the split sizes and the "
           "minimum", r.stdout[:200])
        ck("n_pos=6" in r.stdout and "n_neg=6" in r.stdout,
           "build: n_pos and n_neg print on the built line (the "
           "minimum-n reporting law)")
        ck("advisory row(s) recorded" in r.stdout
           and "the shipped gate never reads them" in r.stdout,
           "build: the advisory count line names the advisory law")
        state_file = tdp / "learned" / "state" / "voice-steer.json"
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            state = None
        ck(state is not None and len(state.get("vectors", [])) == 1,
           "build: the vector row caches in the learned-state chain")
        if state and state.get("vectors"):
            row = state["vectors"][0]
            gaps = steer.provenance_gaps(row) if steer else []
            ck(not gaps,
               "build: the cached row carries every provenance field",
               str(gaps))
            keys = {k[:16] for k in
                    (row.get("pool_doc_sha256") or [])}
            fixture_keys = {p.stem for p in
                            (tdp / "ref" / "pool").glob("*.txt")}
            ck(keys == fixture_keys,
               "build: the row's sha256 list matches the pool documents "
               "used", f"{len(keys)} vs {len(fixture_keys)}")
            ck(len(row.get("fit_doc_sha256", [])) == 3
               and len(row.get("holdout_doc_sha256", [])) == 3
               and row.get("n_fit") == 3 and row.get("n_holdout") == 3,
               "build: the split sizes store with the vector")
            ck(isinstance(row.get("direction"), list)
               and row["direction"]
               and all(isinstance(x, float) for x in row["direction"]),
               "build: the direction caches as a non-empty float list")
            try:
                stamp = datetime.datetime.fromisoformat(row["built_at"])
                rfc_ok = stamp.tzinfo is not None
            except Exception:
                rfc_ok = False
            ck(rfc_ok,
               "build: built_at parses as an RFC 3339 UTC stamp")
            ck(row.get("position_scope") in steer.POSITION_SCOPES
               and row.get("layer") in (3, 7)
               and row.get("scale") in steer.SCALE_LADDER,
               "build: layer + scale + scope come from the closed sets")
            advisory = state.get("advisory", [])
            kinds = [a.get("kind") for a in advisory]
            ck(kinds.count("scan_delta") == 3 and "drift" in kinds
               and "projection" in kinds,
               "build: the advisory rows land (paired scan deltas + the "
               "drift row + the projection row)",
               str(kinds))
            scan_rows = [a for a in advisory
                         if a.get("kind") == "scan_delta"]
            paired = all(a.get("doc_sha256") in
                         set(row.get("holdout_doc_sha256") or [])
                         for a in scan_rows)
            ck(paired,
               "build: the scan deltas pair on the hold-out pool "
               "passages (same passages, doc-keyed)")
            labels_ride = any(
                any("end of the day" in lbl
                    for lbl in a.get("without_labels", []))
                for a in scan_rows)
            ck(labels_ride,
               "build: the advisory rows carry the shipped pattern "
               "labels (no text)")
            state_text = json.dumps(state)
            ck(MARKER not in state_text
               and "In order to unlock" not in state_text,
               "build: the cached state carries no passage or generated "
               "text (numbers + digests + keys only)")
        rv = run_tool(TOOL, ["--verify"], env)
        ck(rv.returncode == 0 and "result: ok" in rv.stdout
           and "1 vector row(s) checked" in rv.stdout
           and "match the running model" in rv.stdout,
           "verify: with the runtime present every digest matches "
           "(counted lines, exit 0)",
           f"exit={rv.returncode} out={rv.stdout[:240]!r}")
        # a digest-stripped row refuses
        if state is not None:
            stripped = json.loads(state_file.read_text(encoding="utf-8"))
            del stripped["vectors"][0]["model_digest"]
            state_file.write_text(json.dumps(stripped, indent=2,
                                             sort_keys=True) + "\n",
                                  encoding="utf-8")
            rv2 = run_tool(TOOL, ["--verify"], env)
            ck(rv2.returncode == 3
               and "no model_digest field" in rv2.stdout,
               "verify: a row with no digest field is refused (exit 3, "
               "the refusal line)",
               f"exit={rv2.returncode} out={rv2.stdout[:240]!r}")
            # restore, then tamper the digest (mismatch with the runtime)
            tampered = json.loads(state_file.read_text(encoding="utf-8"))
            tampered["vectors"][0]["model_digest"] = "b" * 64
            state_file.write_text(json.dumps(tampered, indent=2,
                                             sort_keys=True) + "\n",
                                  encoding="utf-8")
            rv3 = run_tool(TOOL, ["--verify"], env)
            ck(rv3.returncode == 3
               and "does not match the running model" in rv3.stdout,
               "verify: a digest mismatch with the running model is "
               "refused (exit 3, the refusal line)",
               f"exit={rv3.returncode} out={rv3.stdout[:240]!r}")
    else:
        ck(False, "build: the B1 end-to-end pins (voice_steer missing; "
                  "red before the build)")

# minimum-n fail-open + empty situation + absent runtime
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    write_fake_adapter(tdp)
    write_pool(tdp / "ref", 2)
    if steer is not None:
        r = run_tool(TOOL, ["--build", "--situation", "blog"],
                     base_env(tdp))
        ck(r.returncode == 3 and "below the minimum of 3" in r.stdout
           and "n_pos=2" in r.stdout,
           "min-n: below 3 pairs per side nothing caches (exit 3, the "
           "line names the minimum and the n)",
           f"exit={r.returncode} out={r.stdout[:200]!r}")
        ck(not (tdp / "learned" / "state" / "voice-steer.json").is_file(),
           "min-n: the fail-open build writes no state file")
    else:
        ck(False, "min-n: the fail-open pin (voice_steer missing)")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    write_fake_adapter(tdp)
    if steer is not None:
        write_pool(tdp / "ref", 6, situation="linkedin")
        r = run_tool(TOOL, ["--build", "--situation", "blog"],
                     base_env(tdp))
        ck(r.returncode == 3 and "no pool documents" in r.stdout,
           "build: an empty situation answers exit 3 (one plain line)",
           f"exit={r.returncode} out={r.stdout[:160]!r}")
        # absent runtime: one plain skip line, nothing else
        r2 = run_tool(TOOL, ["--build", "--situation", "blog"],
                      base_env(tdp, runtime=False))
        one_line = len(r2.stdout.strip().splitlines()) == 1
        ck(r2.returncode == 3 and one_line
           and "no local runtime" in r2.stdout,
           "build: absent runtime answers exit 3 with one plain skip "
           "line (fail-open)",
           f"exit={r2.returncode} out={r2.stdout[:160]!r}")
        # closed position scope
        r3 = run_tool(TOOL, ["--build", "--situation", "blog",
                             "--position-scope", "everywhere"],
                      base_env(tdp))
        ck(r3.returncode == 2,
           "build: an unknown --position-scope answers exit 2 (the "
           "closed vocabulary)")
    else:
        ck(False, "build: the empty-situation and absent-runtime pins "
                  "(voice_steer missing)")

# D. B2 wrapper + loader ------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    write_fake_adapter(tdp)
    entry = tdp / "user_train.py"
    entry.write_text(
        "import sys, pathlib\n"
        "out = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n"
        "out.mkdir(parents=True, exist_ok=True)\n"
        "(out / 'adapter.bin').write_bytes(b'weights-by-user-run')\n",
        encoding="utf-8")
    cfg = tdp / "config.json"
    cfg.write_text(json.dumps({
        "entry": str(entry),
        "args": ["--out", str(tdp / "adapter-out")],
        "base_model": {"name": "fake-local-model",
                       "revision_digest": "a" * 64},
        "inputs": [str(tdp / "fake_adapter.py")],
        "rank": 8, "situation": "blog"}) + "\n", encoding="utf-8")
    bad_cfg = tdp / "config-nodigest.json"
    bad_cfg.write_text(json.dumps({
        "entry": str(entry),
        "base_model": {"name": "fake-local-model"}}) + "\n",
        encoding="utf-8")
    if adapter is not None:
        env = base_env(tdp)
        r = run_tool(ADAPTER_TOOL, ["--train", "--config", str(cfg)], env)
        first = r.stdout.splitlines()[0] if r.stdout.strip() else ""
        ck(r.returncode == 0
           and first.startswith(adapter.NEVER_TRAINS_LINE[:30])
           and "finished (exit 0)" in r.stdout,
           "adapter: --train prints the never-trains line first and "
           "runs the user's entry point (exit 0)",
           f"exit={r.returncode} out={r.stdout[:200]!r}")
        ck((tdp / "adapter-out" / "adapter.bin").is_file(),
           "adapter: the user's run wrote its own artifact outside the "
           "plugin")
        learned_files = [p for p in (tdp / "learned").rglob("*")
                         if p.is_file()]
        ck(all(p.suffix in (".json",) for p in learned_files),
           "adapter: no weight-shaped file lands in the learned dir "
           "(learned-state rows only)",
           str([p.name for p in learned_files]))
        r_bad = run_tool(ADAPTER_TOOL, ["--train", "--config",
                                        str(bad_cfg)], env)
        ck(r_bad.returncode == 3 and "digest law" in r_bad.stdout,
           "adapter: a config with no base-model digest refuses to run "
           "(exit 3, the digest law)",
           f"exit={r_bad.returncode} out={r_bad.stdout[:160]!r}")
        r_noent = tdp / "config-noent.json"
        r_noent.write_text(json.dumps({
            "entry": str(tdp / "absent-train.py"),
            "base_model": {"name": "m", "revision_digest": "a" * 64}}),
            encoding="utf-8")
        r2 = run_tool(ADAPTER_TOOL, ["--train", "--config",
                                     str(r_noent)], env)
        ck(r2.returncode == 3 and "absent" in r2.stdout,
           "adapter: an absent entry point refuses (one plain line, "
           "exit 3)",
           f"exit={r2.returncode} out={r2.stdout[:160]!r}")
        rreg = run_tool(ADAPTER_TOOL,
                        ["--register", "--adapter",
                         str(tdp / "adapter-out" / "adapter.bin"),
                         "--config", str(cfg)], env)
        ck(rreg.returncode == 0 and "registered the adapter row"
           in rreg.stdout,
           "adapter: --register records the local profile row (exit 0)",
           f"exit={rreg.returncode} out={rreg.stdout[:160]!r}")
        state_file = tdp / "learned" / "state" / "voice-adapters.json"
        try:
            astate = json.loads(state_file.read_text(encoding="utf-8"))
            rows = astate.get("adapters", [])
        except Exception:
            rows = []
        ck(len(rows) == 1
           and rows[0].get("base_model_digest") == "a" * 64
           and rows[0].get("rank") == 8
           and rows[0].get("situation") == "blog"
           and isinstance(rows[0].get("adapter_sha256"), str)
           and len(rows[0]["adapter_sha256"]) == 64,
           "adapter: the row carries the sha256 key + the base-model "
           "digest + rank + situation")
        rreg2 = run_tool(ADAPTER_TOOL,
                         ["--register", "--adapter",
                          str(tdp / "adapter-out" / "adapter.bin"),
                          "--config", str(cfg)], env)
        try:
            rows2 = json.loads(
                state_file.read_text(encoding="utf-8"))["adapters"]
        except Exception:
            rows2 = []
        ck(rreg2.returncode == 0 and len(rows2) == 1,
           "adapter: re-register is idempotent by the adapter sha256 "
           "(still one row)")
        rv = run_tool(ADAPTER_TOOL, ["--verify"], env)
        ck(rv.returncode == 0 and "result: ok" in rv.stdout
           and "match the running model" in rv.stdout,
           "adapter: --verify counts rows + digests (match, exit 0)",
           f"exit={rv.returncode} out={rv.stdout[:200]!r}")
        tam = json.loads(state_file.read_text(encoding="utf-8"))
        tam["adapters"][0]["base_model_digest"] = "c" * 64
        state_file.write_text(json.dumps(tam, indent=2, sort_keys=True)
                              + "\n", encoding="utf-8")
        rv2 = run_tool(ADAPTER_TOOL, ["--verify"], env)
        ck(rv2.returncode == 3
           and "does not match the running model" in rv2.stdout,
           "adapter: a base-model digest mismatch refuses (exit 3, the "
           "refusing loader law)",
           f"exit={rv2.returncode} out={rv2.stdout[:200]!r}")
    else:
        ck(False, "adapter: the B2 wrapper + loader pins (voice_adapter "
                  "missing; red before the build)")

# E. B3 decode profile ----------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    write_fake_adapter(tdp)
    if decode is not None and vt is not None:
        env = base_env(tdp)
        rp = run_tool(DECODE_TOOL, ["--write-profile"], env)
        profile_path = tdp / "learned" / "state" / \
            "voice-decode-profile.json"
        try:
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
        except Exception:
            profile = None
        ck(rp.returncode == 0 and profile is not None
           and profile.get("count") == len(vt.PATTERNS)
           and len(profile.get("bans", [])) == len(vt.PATTERNS),
           "decode: --write-profile writes the closed list (count == "
           "the shipped patterns)",
           f"exit={rp.returncode} count={profile.get('count') if profile else None} "
           f"want={len(vt.PATTERNS)}")
        got_set = {("regex", str(b.get("pattern")), str(b.get("label")))
                   for b in (profile or {}).get("bans", [])}
        want_set = {("regex", str(p), str(l))
                    for p, l in vt.PATTERNS}
        ck(got_set == want_set,
           "decode: the profile ban set equals the shipped closed list "
           "exactly (no new bans invented)")
        ck("accepted" in rp.stdout,
           "decode: the token_bans hand-off line prints with a "
           "capability-declaring runtime",
           rp.stdout[:200])
        rv = run_tool(DECODE_TOOL, ["--verify"], env)
        ck(rv.returncode == 0 and "result: ok" in rv.stdout
           and "matches the shipped list exactly" in rv.stdout,
           "decode: --verify reads the profile ok (counted lines)",
           f"exit={rv.returncode} out={rv.stdout[:200]!r}")
        tam = profile
        tam["bans"][0]["label"] = "tampered label"
        profile_path.write_text(json.dumps(tam, indent=2, sort_keys=True)
                                + "\n", encoding="utf-8")
        rv2 = run_tool(DECODE_TOOL, ["--verify"], env)
        ck(rv2.returncode == 3 and "does NOT match" in rv2.stdout,
           "decode: a tampered profile answers does-NOT-match (exit 3)",
           f"exit={rv2.returncode} out={rv2.stdout[:200]!r}")
        # fail-open: no runtime, the profile still writes
        env_nor = base_env(tdp, runtime=False)
        (tdp / "learned" / "state").mkdir(parents=True, exist_ok=True)
        rp2 = run_tool(DECODE_TOOL, ["--write-profile"], env_nor)
        ck(rp2.returncode == 0
           and "no local runtime" in rp2.stdout,
           "decode: without a runtime the profile still writes (one "
           "plain line, fail-open)",
           f"exit={rp2.returncode} out={rp2.stdout[:200]!r}")
    else:
        ck(False, "decode: the B3 profile pins (voice_decode or the "
                  "shipped register missing; red before the build)")

# F. B4 guided decode -------------------------------------------------------------------
def guide_case(tdp, mode, paragraphs):
    write_fake_adapter(tdp)
    log = tdp / "adapter-log.txt"
    text = "\n\n".join(DIRTY_TEXT for _i in range(paragraphs))
    infile = tdp / "guide-in.txt"
    infile.write_text(text, encoding="utf-8")
    env = base_env(tdp)
    env["FAKE_ADAPTER_LOG"] = str(log)
    env["FAKE_ADAPTER_MODE"] = mode
    r = run_tool(DECODE_TOOL, ["--guide", "--file", str(infile)], env)
    lines = r.stdout.splitlines()
    log_text = log.read_text(encoding="utf-8") if log.is_file() else ""
    return r, lines, log_text

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    if decode is not None:
        r, lines, log_text = guide_case(tdp, "clean", 2)
        ck(r.returncode == 0 and lines
           and lines[0].startswith("voice-decode: guided decode runs up "
                                   "to"),
           "guide: the cost line prints FIRST (before any model work, "
           "the A3/B4 shape)",
           f"exit={r.returncode} first={lines[0][:80] if lines else ''!r}")
        ck("regenerating with the violation named" in r.stdout
           and "attempt 1 of 2" in r.stdout,
           "guide: the regeneration line names the attempt against the "
           "fixed cap", r.stdout[:240])
        calls = log_text.count("call instruction=no")
        instrs = log_text.count("call instruction=yes")
        ck(calls == 2 and instrs == 2,
           "guide: paragraph-grain loop - one generate per paragraph "
           "plus one named regeneration each (convergence)",
           f"calls={calls} instrs={instrs}")
        named = [ln for ln in log_text.splitlines()
                 if ln.startswith("instruction=")]
        ck(any("register violations" in ln and "end of the day" in ln
               for ln in named),
           "guide: the regeneration instruction names the violation "
           "(the shipped label)", named[:2])
        ck("delivered 2 paragraph(s)" in r.stdout
           and "reads clean on every one" in r.stdout,
           "guide: the status line reports the delivery", r.stdout[:200])
        out_lines = [ln for ln in r.stdout.strip().splitlines() if ln]
        ck(out_lines[-1].startswith("voice-decode: delivered 2 "
                                   "paragraph(s)")
           and any("plain words" in ln for ln in out_lines[:-1]),
           "guide: the final copy rides stdout with the status line "
           "last", str(out_lines[-3:]))
    else:
        ck(False, "guide: the convergence pins (voice_decode missing; "
                  "red before the build)")
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    if decode is not None:
        r, lines, log_text = guide_case(tdp, "dirty", 1)
        instrs = log_text.count("call instruction=yes")
        ck(r.returncode == 0 and instrs == 2
           and "stopped at the fixed cap" in r.stdout,
           "guide: a permanently dirty answer stops at the fixed cap "
           "of 2 (the stop line prints, exit 0)",
           f"instrs={instrs} exit={r.returncode}")
        ck("the post-hoc gate still governs the delivery" in r.stdout,
           "guide: the stop line keeps the gate in charge")
        env = base_env(tdp, runtime=False)
        infile = tdp / "guide-in.txt"
        infile.write_text(DIRTY_TEXT, encoding="utf-8")
        r2 = run_tool(DECODE_TOOL, ["--guide", "--file", str(infile)],
                      env)
        one_line = len(r2.stdout.strip().splitlines()) == 1
        ck(r2.returncode == 3 and one_line
           and "no local runtime" in r2.stdout,
           "guide: absent runtime answers exit 3 with one plain skip "
           "line (fail-open)",
           f"exit={r2.returncode} out={r2.stdout[:160]!r}")
        r3 = subprocess.run(
            [sys.executable, "-I", str(DECODE_TOOL), "--guide"],
            capture_output=True, text=True, errors="replace",
            env=base_env(tdp), input="")
        ck(r3.returncode == 2,
           "guide: no text anywhere answers exit 2 (usage)",
           f"exit={r3.returncode}")
    else:
        ck(False, "guide: the fixed-cap and absent-runtime pins "
                  "(voice_decode missing)")

# G. the machine-bench-style probes ------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    write_fake_adapter(tdp)
    env = base_env(tdp)
    probe_file = tdp / "learned" / "state" / "voice-tierb-probe.json"
    for tool, key in ((TOOL, "voice_steer"), (ADAPTER_TOOL, "voice_adapter"),
                      (DECODE_TOOL, "voice_decode")):
        if tool is None or not tool.is_file():
            ck(False, f"probe: {key} --probe records its row (module "
                      "missing; red before the build)")
            continue
        r = run_tool(tool, ["--probe"], env)
        ck(r.returncode == 0 and "local runtime present" in r.stdout,
           f"probe: {key} --probe answers the capability line (exit 0)",
           f"exit={r.returncode} out={r.stdout[:160]!r}")
    try:
        probes = json.loads(probe_file.read_text(encoding="utf-8"))
        mods = probes.get("modules", {})
    except Exception:
        mods = {}
    ck(set(mods) == {"voice_steer", "voice_adapter", "voice_decode"}
       and all(m.get("present") is True for m in mods.values())
       and all(isinstance(m.get("caps"), dict) for m in mods.values()),
       "probe: all three machine-bench-style rows coexist in the "
       "learned-state file (present + capability bits)",
       str(sorted(mods)))
    env_nor = base_env(tdp, runtime=False)
    for tool, key in ((TOOL, "voice_steer"), (ADAPTER_TOOL, "voice_adapter"),
                      (DECODE_TOOL, "voice_decode")):
        if tool is None or not tool.is_file():
            continue
        r = run_tool(tool, ["--probe"], env_nor)
        ck(r.returncode == 0 and "bits=absent" in r.stdout,
           f"probe: {key} without a runtime records bits=absent (one "
           "skip line, exit 0)",
           f"exit={r.returncode} out={r.stdout[:160]!r}")
    try:
        mods_nor = json.loads(
            probe_file.read_text(encoding="utf-8")).get("modules", {})
    except Exception:
        mods_nor = {}
    ck(all(m.get("present") is False for m in mods_nor.values()),
       "probe: the absent-runtime rows record present: false "
       "(learned-state data only)")

# H. zero gate-path ------------------------------------------------------------------------
for fname, want in GATE_SHA.items():
    p = PLUGIN_DIR / "hooks" / fname
    ck(p.is_file() and sha(p) == want,
       f"gate-path: hooks/{fname} is byte-identical to the develop head "
       "(d320893)",
       f"got={sha(p)[:12] if p.is_file() else 'missing'} "
       f"want={want[:12]}")
    if p.is_file():
        src = p.read_text(encoding="utf-8", errors="replace")
        for token in ("voice_steer", "voice_adapter", "voice_decode",
                      "voice-tierb-probe", "VOICE_LOCAL_RUNTIME"):
            ck(token not in src,
               f"gate-path: hooks/{fname} carries no {token!r} token")
ck(VOICE_MD.is_file() and sha(VOICE_MD) == VOICE_MD_SHA,
   "gate-path: commands/voice.md is byte-identical to the develop head "
   "(the default flow does not change)",
   f"got={sha(VOICE_MD)[:12] if VOICE_MD.is_file() else 'missing'} "
   f"want={VOICE_MD_SHA[:12]}")

# I. privacy ----------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    write_fake_adapter(tdp)
    write_pool(tdp / "ref", 2)
    repo_hit = []
    for p in sorted(REPO_ROOT.rglob("*")):
        if not p.is_file() or ".git" in p.parts:
            continue
        try:
            if p.stat().st_size > 2_000_000:
                continue
            if MARKER in p.read_text(encoding="utf-8", errors="ignore"):
                repo_hit.append(str(p))
        except Exception:
            continue
    ck(not repo_hit,
       "privacy: the pool marker appears in runtime dirs only - no "
       "repo file carries it (the tree-walk pin)",
       str(repo_hit[:5]))

# J. doc pins -----------------------------------------------------------------------------------
learned_readme = (eol(LEARNED_README.read_text(encoding="utf-8"))
                  if LEARNED_README.is_file() else "")
learn_voice = (eol(LEARN_VOICE.read_text(encoding="utf-8"))
               if LEARN_VOICE.is_file() else "")
skill = eol(SKILL_MD.read_text(encoding="utf-8")) if SKILL_MD.is_file() else ""
plugin_yaml = (eol(PLUGIN_YAML.read_text(encoding="utf-8"))
               if PLUGIN_YAML.is_file() else "")
provenance = (eol(PROVENANCE.read_text(encoding="utf-8"))
              if PROVENANCE.is_file() else "")
readme = eol(README.read_text(encoding="utf-8")) if README.is_file() else ""

ck(all(s in learned_readme for s in
       ("Tier B local-runtime extras", "VOICE_LOCAL_RUNTIME",
        "content-matched-negative law", "digest-refusal law",
        "below 3 content-matched pairs per side nothing caches",
        "OWNED CONVENTION", "advisory-to-enforce",
        "zero-model, zero-network gate never", "voice-tierb-probe.json")),
   "doc: learned/README.md carries the Tier B section (opt-in law, "
   "fail-open law, digest-refusal law, minimum-n, the D2 advisory rows, "
   "the gate never reads them)",
   str([s for s in ("Tier B local-runtime extras", "VOICE_LOCAL_RUNTIME",
                    "content-matched-negative law", "digest-refusal law",
                    "below 3 content-matched pairs per side nothing caches",
                    "OWNED CONVENTION", "advisory-to-enforce",
                    "zero-model, zero-network gate never",
                    "voice-tierb-probe.json")
        if s not in learned_readme]))
ck(all(s in learn_voice for s in
       ("Tier B local-runtime extras", "VOICE_LOCAL_RUNTIME",
        "learn/voice_steer.py", "learn/voice_adapter.py",
        "learn/voice_decode.py")),
   "doc: LEARN-VOICE.md carries the Tier B pointer line")
ck(all(s in plugin_yaml for s in
       ("learn/voice_steer.py", "learn/voice_adapter.py",
        "learn/voice_decode.py")),
   "doc: plugin.yaml lists the three modules among the learn tools")
ck("Tier B local-runtime extras" in readme and "VOICE_LOCAL_RUNTIME"
   in readme,
   "doc: README.md names the extras in the plugin row")
ck(all(s in provenance for s in
       ("Tier B local-runtime extras", "OWNED CONVENTION",
        "minimum-n convention", "advisory-to-enforce",
        "byte-identical to develop")),
   "doc: PROVENANCE.md carries the Tier B row with the OWNED "
   "CONVENTION markers (the minimum-n convention + the "
   "advisory-to-enforce rule)")
ck(all(s in skill for s in
       ("VOICE_LOCAL_RUNTIME", "never trains anything and never ships "
        "weights", "content-matched steering vector")),
   "doc: SKILL.md carries the one Tier B Surface-contract bullet")
skill_bullets = [ln for ln in skill.split("\n")
                 if ln.startswith("- Tier B local-runtime extras")]
ck(len(skill_bullets) == 1,
   "doc: SKILL.md gains exactly one Tier B Surface-contract bullet",
   str(len(skill_bullets)))

# K. parity + usage -------------------------------------------------------------------------------
skill_version = re.search(r"(?m)^version: (.+)$", skill)
mj = json.loads(MARKETPLACE.read_text(encoding="utf-8")) if MARKETPLACE.is_file() else {}
pj = json.loads(PLUGIN_JSON.read_text(encoding="utf-8")) if PLUGIN_JSON.is_file() else {}
versions = {skill_version.group(1).strip() if skill_version else None,
            pj.get("version"),
            next((p.get("version") for p in mj.get("plugins", [])
                  if p.get("name") == "humanizer-voice"), None)}
ck(versions == {"1.20.0"},
   "parity: SKILL.md frontmatter == plugin.json == marketplace.json at "
   "1.20.0", str(versions))
ck("version: 1.20.0" in plugin_yaml,
   "parity: plugin.yaml carries the 1.20.0 version")
ck(CHANGELOG.is_file() and "[1.11.0]" in CHANGELOG.read_text(encoding="utf-8"),
   "parity: the changelog carries the 1.11.0 entry")
verify_src = (eol(VERIFY_PY.read_text(encoding="utf-8"))
              if VERIFY_PY.is_file() else "")
ck('"1.20.0"' in verify_src,
   "parity: the verify.py pin moves to 1.12.0")

with tempfile.TemporaryDirectory() as td:
    tdp = pathlib.Path(td)
    env = base_env(tdp)
    cases = [
        (TOOL, [], "usage: voice_steer with no verb answers exit 2"),
        (TOOL, ["--build"], "usage: voice_steer --build without "
         "--situation answers exit 2"),
        (ADAPTER_TOOL, [], "usage: voice_adapter with no verb answers "
         "exit 2"),
        (ADAPTER_TOOL, ["--train"], "usage: voice_adapter --train "
         "without --config answers exit 2"),
        (ADAPTER_TOOL, ["--register", "--config", "x"], "usage: "
         "voice_adapter --register without --adapter answers exit 2"),
        (DECODE_TOOL, [], "usage: voice_decode with no verb answers "
         "exit 2"),
        (DECODE_TOOL, ["--guide"], "usage: voice_decode --guide with no "
         "text answers exit 2"),
    ]
    for tool, args, name in cases:
        if tool is None or not tool.is_file():
            ck(False, name + " (module missing; red before the build)")
            continue
        r = subprocess.run([sys.executable, "-I", str(tool)] + args,
                           capture_output=True, text=True,
                           errors="replace", env=env, input="")
        ck(r.returncode == 2, name, f"exit={r.returncode}")

# L. real-runtime pins (SKIP-counted without a real local runtime) -------------------------------
real_raw = os.environ.get("VOICE_LOCAL_RUNTIME")
real_ok = False
real_caps = {}
if real_raw and pathlib.Path(real_raw).expanduser().is_file() \
        and steer is not None:
    try:
        mod, real_caps = steer.load_runtime()
        real_ok = mod is not None and real_caps.get("activations")
    except Exception:
        real_ok = False

REAL_PIN_NAMES = (
    "real: --build caches a vector from the machine's runtime",
    "real: --verify matches the machine's running model",
)
if real_ok:
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        (tdp / "ref" / "pool").mkdir(parents=True)
        env = {k: v for k, v in os.environ.items()
               if k not in ("VOICE_STORE_BACKEND", "VOICE_STORE_DIR")}
        env["VOICE_LEARNED_DIR"] = str(tdp / "learned")
        env["VOICE_REFERENCE_DIR"] = str(tdp / "ref")
        for i in range(6):
            text = _PARA + " Real-run passage %d stays plain." % i
            key = hashlib.sha256(text.encode("utf-8")).hexdigest()
            (tdp / "ref" / "pool" / (key[:16] + ".txt")).write_text(
                text, encoding="utf-8")
            (tdp / "ref" / "pool" / (key[:16] + ".json")).write_text(
                json.dumps({"format_version": 1, "measure_set": "1.3.0",
                            "situation": "blog", "words": 60,
                            "measures": {}}) + "\n", encoding="utf-8")
        r = run_tool(TOOL, ["--build", "--situation", "blog"], env)
        ck(r.returncode == 0 and "built the blog vector" in r.stdout,
           REAL_PIN_NAMES[0], f"exit={r.returncode} out={r.stdout[:160]!r}")
        rv = run_tool(TOOL, ["--verify"], env)
        ck(rv.returncode == 0 and "result: ok" in rv.stdout,
           REAL_PIN_NAMES[1], f"exit={rv.returncode} out={rv.stdout[:160]!r}")
else:
    for name in REAL_PIN_NAMES:
        sk(name, "no real local runtime on this machine (the "
           "VOICE_LOCAL_RUNTIME probe does not succeed)")

# the honest count --------------------------------------------------------------------------------
print(f"\ntier B contract: {len(fails)} failure(s), {len(skips)} skip(s) "
      f"(no real local runtime)")
if fails:
    print("failed checks:")
    for name in fails:
        print(f"  - {name}")
sys.exit(1 if fails else 0)
