#!/usr/bin/env python3
"""Delivery gate adapter for the /voice plugin.

Contract (token economy):
- Deterministic scan only (regex tell scan from hooks/voice_tells.py + an ASD-STE100 layer + the battery fast core of learn/voice_battery_core.py). Zero LLM tokens to evaluate.
- Surfaces: --surface public (default: tell scan + STE) or --surface chat (STE always enforced; the onboarding STE row decides whether public mode also carries STE).
- PASS: emit {"status": "pass", "tokens_to_model": 0} and stop. The model is never re-engaged.
- FAIL: emit the violated pattern labels (one line each, at most 7) with nearby context, plus one instruction
  block: patch in place, do not regenerate, do not re-emit the full text. One fix line per distinct pattern.
- DOMAIN CLASSES (issue #163; additive, flag-only): one pre-scan pass tags every pattern finding with a
  domain class (code / quote / syntax / prose). The class is REPORTED, never used to skip or re-weight:
  the fail JSON gains a "findings" array of {"hit", "domain"} objects (the domain key last), and each
  pattern fix line carries a trailing "[domain: X]" tag. String findings stay byte-identical otherwise.
- EM-DASH ALLOWANCES (issue #168; default profile, scan layer): the pattern register's em-dash entry
  carries two formatting-use exemptions in hooks/voice_tells.py (every caller that rides the regex
  layer - this gate, voice_check.py, the host adapters - so hook and checker cannot drift): a
  bullet-label separator (a bullet line whose dash ends a short label before a non-empty value, like
  "- Status <em dash> Ready"; label side at most 24 characters and 2 words, no sentence-ending
  punctuation) and an em-dash-only Markdown table cell (the cell trims to the dash alone) do not flag.
  Everything else stays governed: a dash inside a bullet body sentence, a dash around words in a
  table cell, a dash in code or inline code, and a second dash after an allowed label-value pair.
  The single em-dash entry reports the first governed dash, so prose findings outside the two shapes
  stay byte-identical to the pre-#168 gate.
- MODE (issue #164): the VOICE_GATE_MODE env key sets the findings posture for this pass. Exactly
  three values, default warn:
    warn    findings raised once. The default; byte-identical to the pre-mode gate.
    improve the /voice revise-loop mode. It resolves to warn HERE (findings raised once per scan);
            the loop and its mass-aware revision cap live in the command flow with hooks/revise.py,
            never in this hook. Zero model tokens on the gate path either way.
    skip    findings suppressed for this pass. The scan still runs; the gate answers exit 0 with
            {"status": "skip", "hit_count": N, ...}: a skipped pass is visibly a skipped pass,
            never a fake clean pass. This hook only; voice_check.py ignores the key, so a skipped
            pass can never mint the clean-scan render marker.
  Any other value (unset, empty, unknown) reads warn.
- STYLE-EMBEDDING EXTRA (opt-in, 1.16.0, default OFF): the VOICE_STYLE_EMBED
  env key enables the style-match advisory field. OFF (unset, empty, any
  other value): the gate row is byte-identical to the pre-extra gate and
  hooks/style_embed.py is never loaded - the onnx stack never imports.
  ON: the scan adds one additive advisory key "style_match" ({top, cosine,
  ms}) after the four-scan measure set; the first enabled call installs the
  plugin-managed venv, the three pinned wheels, and the int8 model bundle
  into a user-writable cache dir (one-time setup cost, off the draft
  budget; idempotent re-runs skip completed steps), then answers from the
  open session (about 15-27 ms per query). Any failure (no network, no
  wheel, denied write, missing model) skips the field with the reason on
  the log channel - the gate never breaks. Advisory only: never changes
  pass/fail, never enters the improvement block. Signal caveat stands:
  latency PASS is not signal PASS on this corpus; adoption is the owner's
  call after a STEL-class benchmark.
- FILE EXCEPTIONS (issue #169): the VOICE_GATE_EXCEPTIONS env key names a
  small JSON file, {"family": ["glob", ...], ..., "all": ["glob", ...]}: one
  family name (or the "all" catch-all) maps to glob patterns. When the scanned
  path matches a glob (stdlib fnmatch on the OS-native path form), the named
  families' findings are suppressed FOR THAT FILE. Suppressed findings NEVER
  vanish: they appear in the JSON with "suppressed": true (in the fail JSON's
  findings array; a fail whose every finding is suppressed becomes a PASS that
  visibly carries the suppressed rows and a suppressed_count - never a fake
  clean pass), and the fail decision counts only unsuppressed hits. In the
  human instruction the suppressed lines stay, tagged " [suppressed]"; the
  pass line gains nothing (a "(N suppressed)" note lives in the JSON only, as
  suppressed_count). The scanned path arrives with --file FILE (the CLI file
  mode; a hook adapter passes the path through the same flag; stdin still
  carries the text when it carries any). In stdin mode (no path), suppression
  does not apply. With the key unset or empty the gate is byte-identical to
  the pre-exceptions gate; a broken or unreadable file warns once on stderr
  and runs without exceptions (fail-open); a family name that names no
  registered family is a config error (one stderr line, exit 2). No default
  exceptions ship: the mechanism only. voice_check.py ignores this key: the
  render-marker contract is not waivable by the exceptions file.
- USER RULES (issue #247; 1.19.0): the user's own learned/rules.yaml,
  authored in words via /voice rule add (ONE authoring model pass), is
  evaluated here deterministically (hooks/user_rules.py) - zero per-scan
  model tokens. require = every unit in scope must match (misses report
  first 3 + one count line); avoid = the daneel behavior (one finding per
  rule); rate_max = count per scope unit, one finding on breach. Scopes:
  line_item (markdown bullet/numbered items), sentence, paragraph,
  document. level block joins the hard-finding law (user block lines cap
  at five, then one "+N more (see /voice rule list)" line); level advise
  never gates (additive "user_rules_advise" JSON key only). A rule's own
  "when" binding (profile, situation) is its filter; the layer runs after
  the situation table on purpose. Fail-open: an invalid rule is skipped
  (logged), an unreadable rules file turns the layer off, and with no
  rules file every row is byte-identical to the pre-1.19.0 gate. The
  rules.yaml digest rides learned_digests when the file exists, so a rule
  change between paired scans voids the pair. Precedence (#244
  semantics): HUMANIZER_HOOKS=off / the OFF file stop the adapter before
  any scan incl. user rules; mute lets the scan run and record while a
  user-rule deny becomes a bare allow.
- INSTRUMENT STAMP (finding AM-15; 1.13.0): every scan output row (pass, fail,
  skip) carries an additive "instrument" object: ruleset_version (the plugin
  manifest version, the shipped rule set's version), battery_version (the
  battery measure-set version from learn/voice_battery_core.py), learned_digests
  (cheap sha256 file digests of the learned-state files the scan consults: the
  runtime rules state, the classifier artifact, the exemplar vectors, the
  calibration table, and the clean-corpus centroid; the literal string "none"
  when no learned-state file is loaded; the embed cache is excluded - it is a
  derived cache keyed by content hash and never changes a number), plus
  surface, situation, and profile. From two scan rows alone one can prove
  instrument invariance (same rule set, same measure set, same learned state)
  or detect a change. This is the hard precondition for the paired improvement
  report below: a rule-set or learned-state change between the two scans voids
  the pair (measurement invariance). The stamp is additive JSON on the machine
  channel; it never changes pass/fail and it never changes delivered text.
- TOO-SHORT FLOOR (ruling P3, 2026-12-05): the improvement report binds the
  CLAIM layer only. The floor is the constant 5 words, counted with the gate
  tokenizer ([A-Za-z0-9']+) over the whole output (all sentences summed, not
  per sentence). The gate keeps scanning, repairing, and answering every text
  unchanged: nothing is refused, pass/fail never reads the floor, and sub-floor
  runs still log raw counts (logging is not claiming). Wherever the improvement
  report would claim a delta on a sub-floor text, it emits the exact line
  "too short to measure: N words < 5" instead. Declared limit: non-Latin
  scripts read 0 tokens under this tokenizer and get the same honest line (a
  known English-facing limit; owned convention).
- PAIRED IMPROVEMENT REPORT (rulings P1+P4, 2026-12-05; --pair-from FILE):
  FILE is the turn's first gate fail JSON as the flow saved it. When this scan
  is a CLEAN pass (status pass, no hits, no suppressed-only pass) and the pair
  file is a valid gate fail JSON, the passing row carries an additive
  "improvement" object reporting the paired event deltas in the APPROVED
  GRAMMAR ONLY. The ruling's section 3 claim-grammar tables, verbatim:

  Allowed at n=1 (event claims; exact integers or booleans from the paired scans)

  | Claim form | Example shape | Source row |
  |---|---|---|
  | Gate outcome flip | "gate now passes" / "fail → pass" | gate exit 4 → 0 |
  | Repair hits to zero | "repair hits: 6 → 0" | `hit_count` (untruncated) |
  | Named-row count deltas | "3 marker-word tells removed"; "S6 intensifier hits: 2 → 0"; "S1 long sentences: 1 → 0"; "passive markers: 1 → 0" | fast-core and STE counts |
  | Family-35 budget deltas [audit-gated, AM-13] | "kickers: 2 → 1 (budget 1 per section)" | family-35 counts |
  | The combined improvement claim | "k tells removed (families: ...); gate now passes" | the n=1 primary form |
  | Honest no-change rows | "no change on rows X, Y" | measured, did not move |

  Forbidden at n=1

  | Claim form | Why forbidden |
  |---|---|
  | Averages, rates, percentages ("improves X by Y percent"; "0.5 tells on average") | population statistics; need k outputs and a floor |
  | Any corpus-row value for one output (MATTR, TTR, contraction rate, variability ratios, MMD) | P2; rows read absent below their minimums; MMD is a two-sample test |
  | Classifier or p_ai or "reads more human" claims | advisory-only in 1.1.0; uncalibrated; `voice_delta` field name-collided (AM-14) |
  | "The system improves text" / "typically" / "always" | effectiveness claim; pooled only |
  | Any claim about a future output | nothing measured |

  (The ruling's third table, Pooled-only, governs the A/B path, never this
  per-output block.) Deltas read hit_count and family_counts - never
  `reported`, which is budget-truncated (AM-12). Family-35 rows carry the
  audit-gated label and stay descriptive until the owner hand-audit passes
  (AM-13). Advisory fields (p_ai, voice_delta - which is the classifier swing,
  not Burrows' Delta, AM-14) never appear in the block. A pair whose instrument
  stamps differ, or whose pre-scan row carries no stamp, is void: the block
  says so and reports no deltas. An unreadable pair file warns once on stderr
  and the gate answers normally without a block (fail-open; the scan outcome
  never depends on the pair file). Pooled claims need the ruled floors and
  live outside this hook.
- ERROR (scan unavailable): fail-open: every layer degrades, the gate emits the normal pass line and exits 0 (deliver); a usage problem exits 2 with a stderr line.

Advisory signals (v1.1.0, issue #127 Tiers 1+2; zero model tokens; both
surfaces; every step fails open, so absent artifacts simply mean absent fields):
- "voice_fit": mean cosine of the rewrite chunks to the user's clean-corpus
  centroid, computed inside the vector layer's single embedding pass when the
  per-user artifacts are present. Never changes pass/fail.
- "source_fidelity" (--source FILE): cosine of the source text embedding to
  the rewrite document embedding (source-context-only rule, mechanical). The
  source embedding is disk-cached, hash-keyed and bounded
  (learned/embed-cache.json, max 64 entries): a repeated /voice run on the
  same draft does not re-embed the source (ruling 1, issue #127).
- "p_ai" / "voice_delta": trained char n-gram authorship classifier
  (learn/train_voice_classifier.py) when learned/voice-classifier.json exists.
  Advisory only in 1.1.0: the classifier NEVER blocks delivery by itself;
  threshold action comes after the owner reviews score distributions.
- "advisory_lines" (wave 6; athena ruling 2026-12-07, learned-bands-only
  AM-17): at most 5 per-paragraph stylometry advisory lines (the MATTR-50
  word-variety floor row R-V1 and the stop-list share ceiling row R-F1,
  computed in learn/voice_battery_core.py), present only when a valid
  learned band (k >= 10) resolves for this scan's situation and something
  fires. Advisory data only: never a fail line, never in reported,
  instruction, findings, or _family_of; pass/fail and every existing byte
  of the row are unchanged.

ASD-STE100 layer (simplified-technical-English checks, keep rules minimal and mechanical):
S1 sentence length: no sentence over 20 words.
S2 paragraph length: no paragraph over 3 sentences.
S3 passive voice: forms of be followed by a past participle (heuristic on -ed/-en) get flagged; rewrite active.
S4 inflated verb chains: "is used to/it should be noted/in order to" style filler flagged with a plain-verb fix.
S5 -ing chains: two or more present participles in one sentence; convert to main verbs.
S6 approved-word discipline: flag the classic banned adverbs/vague intensifiers (e.g. "very", "really", "basically") and undefined pronoun-style references ("this/these" with no noun within 3 words).

Usage: python3 gate.py [--surface chat|public] [--source FILE] [--file FILE] [--pair-from FAIL-JSON] < <text-file>; or point a pre-delivery hook at it.
Exit codes: 0 pass/error, 4 fail (instruction block on stdout), 2 usage.
"""
import fnmatch, hashlib, json, os, re, importlib.util, sys
from pathlib import Path
from time import perf_counter

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "voice_tells", os.path.join(_HERE, "voice_tells.py"))
tells = importlib.util.module_from_spec(_spec)
try:
    _spec.loader.exec_module(tells)  # loaded once per process; main() fails open if this failed
    _TELLS_OK = True
except Exception:
    _TELLS_OK = False

# User-authored voice rules layer (issue #247, 1.19.0): hooks/user_rules.py
# loads + evaluates the user's learned/rules.yaml. Fail-open like every
# layer: an unloadable module turns the layer off, never a gate error.
_uspec = importlib.util.spec_from_file_location(
    "user_rules", os.path.join(_HERE, "user_rules.py"))
urules = importlib.util.module_from_spec(_uspec)
try:
    _uspec.loader.exec_module(urules)
    _URULES_OK = True
except Exception:
    _URULES_OK = False

# One line per break, at most 7 reported lines: the short-text A/B wave
# (k=40, raw 0/40 -> final 13/40) showed family grouping named one break per
# family per pass while the failing L2 drafts carry 6-11 breaks, so two
# passes could not clear them.
MAX_PATTERNS = 7

# Gate mode (issue #164): the findings posture for this pass. One env key,
# exactly three values, default warn. improve resolves to warn here (the
# revise loop lives in the command flow with hooks/revise.py, never in this
# hook); skip suppresses the findings for the pass and answers honestly
# (status skip with the suppressed count, never a fake clean pass).
GATE_MODE_ENV = "VOICE_GATE_MODE"
GATE_MODES = ("warn", "improve", "skip")
DEFAULT_GATE_MODE = "warn"

# Too-short floor (ruling P3, 2026-12-05): the constant 5 words, counted with
# the gate tokenizer over the whole output (all sentences summed, not per
# sentence). It binds the CLAIM layer only (the improvement report); the scan,
# the repair contract, and the answer never read it, and sub-floor runs still
# log raw counts (logging is not claiming). Non-Latin scripts read 0 tokens
# under this tokenizer and get the same honest line (owned convention).
TOO_SHORT_FLOOR = 5
# The gate word tokenizer: the same pattern ste_hits() counts per sentence,
# here applied over the whole output for the floor count and the fail row's
# "words" field.
WORD_TOKEN_RX = re.compile(r"[A-Za-z0-9']+")


def gate_mode():
    """The findings posture for this pass (VOICE_GATE_MODE, issue #164).
    warn = findings raised once (default, byte-identical). improve = the
    command flow's revise-loop mode; it resolves to warn here. skip =
    findings suppressed for this pass; the output says so (status skip).
    Unset, empty, or unknown values read warn."""
    value = os.environ.get(GATE_MODE_ENV, "").strip().lower()
    return value if value in GATE_MODES else DEFAULT_GATE_MODE

# File exceptions (issue #169): one env knob on the established surface
# (VOICE_GATE_VECTOR / VOICE_GATE_LOG / VOICE_LEARNED_DIR / VOICE_GATE_MODE).
# VOICE_GATE_EXCEPTIONS names a small JSON file; one family name (or the
# "all" catch-all) maps to a list of glob patterns; a matching path
# suppresses the named families for that file. Stateless config read per
# run; no default exceptions ship (the mechanism only).
EXCEPTIONS_ENV = "VOICE_GATE_EXCEPTIONS"


def _family_of(hit):
    """The register family id of one gate finding: the situational table's
    ids (voice_tells._family) for the pattern, daneel and aphorism rows,
    plus the gate-only layers' short ids (the ASD-STE100 rows S1..S6 and
    the battery marker rows, whose raw heads carry variable text)."""
    if _TELLS_OK:
        try:
            if re.match(r"S[1-6] ", hit):
                return hit.split(" ", 1)[0]
            if hit.startswith("battery marker"):
                return "battery marker"
            return tells._family(hit)
        except Exception:
            pass
    return hit.split(" (")[0]


def _weave(hits, cap):
    """One hit per family per round (families in first-appearance order),
    until cap lines. Keeps every family at least one named line per pass,
    so tail families (battery marker, humanizer 35) are named even when
    STE mass exceeds the 7-line cap (2026-12-06 diagnosis: h35 20 raw
    hits never named on L4)."""
    queues = {}
    for h in hits:
        queues.setdefault(_family_of(h), []).append(h)
    fams = list(queues)  # dict insertion order = family first-appearance order
    out = []
    rnd = 0
    while len(out) < cap:
        moved = False
        for f in fams:
            if len(out) >= cap:
                break
            q = queues[f]
            if rnd < len(q):
                out.append(q[rnd])
                moved = True
        if not moved:
            break
        rnd += 1
    return out


def _registered_families():
    """The family ids the register can produce at this run (the config
    validation set): the STE tags, the battery marker family, the two
    gap-register families (humanizer 11 advisory, humanizer 35 budget),
    the voice-rules layer family, and every label family of the effective
    pattern register (embedded + learned state). Vector-layer hits carry
    no stable family id: they are not addressable by name, and only the
    'all' catch-all suppresses them."""
    fams = {"S1", "S2", "S3", "S4", "S5", "S6", "battery marker", "daneel",
            "humanizer 11", "humanizer 35",
            # the user-authored voice rules layer (issue #247): the finding
            # family and the +N overflow line
            "user rule", "user rules"}
    if _TELLS_OK:
        try:
            for _rx, label in tells.effective_rules().get("patterns") or []:
                fams.add(tells._family(label))
        except Exception:
            pass
    return fams


def _glob_match(globs, norm_path):
    """One fnmatch pass per glob on the OS-native path form: both the path
    and the glob go through os.path.normcase, so matching is
    case-insensitive on Windows and case-sensitive elsewhere, and either
    slash separator works on Windows. '*' crosses separators, so subtree
    globs read '**/dir/*.md'."""
    try:
        return any(fnmatch.fnmatch(norm_path, os.path.normcase(g))
                   for g in globs if isinstance(g, str))
    except Exception:
        return False


def _load_exceptions():
    """Read + validate the VOICE_GATE_EXCEPTIONS file once per run.
    Returns (cfg, note, fatal): cfg None + note None = key unset (silent,
    byte-identical default); cfg None + note str = unreadable or wrong
    shape (one stderr warn, the default posture, fail-open); cfg None +
    fatal str = a family name that names no registered family (a config
    error, exit 2); cfg dict = {"families": {name: [glob...]},
    "all": [glob...]}."""
    raw_key = os.environ.get(EXCEPTIONS_ENV, "").strip()
    if not raw_key:
        return None, None, None
    try:
        obj = json.loads(Path(raw_key).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        return None, (f"{EXCEPTIONS_ENV} unreadable ({e.__class__.__name__}); "
                      "running without exceptions"), None
    if not isinstance(obj, dict):
        return None, (f"{EXCEPTIONS_ENV} is not a JSON object; "
                      "running without exceptions"), None
    reg = None
    fams = {}
    for key, val in obj.items():
        globs = val if (isinstance(val, list)
                        and all(isinstance(g, str) for g in val)) else None
        if globs is None:
            return None, (f"{EXCEPTIONS_ENV} entry {key!r} is not a list of "
                          "glob strings; running without exceptions"), None
        if key == "all":
            continue
        if reg is None:
            reg = _registered_families()
        if key not in reg:
            return None, None, f"{EXCEPTIONS_ENV} names no registered family: {key!r}"
        fams[key] = globs
    return {"families": fams, "all": obj.get("all", [])}, None, None


def _sup_row(hit, dom, fam):
    """One suppressed finding row: visible, family-tagged, suppressed true.
    The domain class rides along when the row carries one (issue #163);
    the key order is hit, [domain], family, suppressed."""
    row = {"hit": hit}
    d = dom.get(hit)
    if d:
        row["domain"] = d
    row["family"] = fam
    row["suppressed"] = True
    return row

# ---- instrument stamp (finding AM-15; rulings P1/P3/P4, 2026-12-05) ----

_plugin_version_cache = {"key": None, "value": None}
_digest_cache = {}

# Baked-in fallback (issue #248 H7): the manifest .claude-plugin/plugin.json is
# the version-of-record, but a second harness without that manifest must not
# lose the ruleset_version stamp. When the manifest is absent or unreadable the
# stamp reads this release constant instead of "unknown" - the manifest wins
# whenever it parses.
_FALLBACK_PLUGIN_VERSION = "1.25.2"


def _plugin_version():
    """The shipped rule set's version: the plugin manifest version
    (.claude-plugin/plugin.json; the version-parity center that verify.py and
    the contract suites pin). Cached per (path, mtime_ns, size). Falls back to
    the baked-in release constant when the manifest is absent or unreadable
    (issue #248 H7): a stamp field never fails the scan and never reads
    "unknown"."""
    p = Path(_HERE).parent / ".claude-plugin" / "plugin.json"
    try:
        info = p.stat()
        key = (str(p), info.st_mtime_ns, info.st_size)
    except OSError:
        key = (str(p), None, None)
    if _plugin_version_cache["key"] == key:
        return _plugin_version_cache["value"]
    value = _FALLBACK_PLUGIN_VERSION
    try:
        v = json.loads(p.read_text(encoding="utf-8")).get("version")
        if isinstance(v, str) and v:
            value = v
    except Exception:
        value = _FALLBACK_PLUGIN_VERSION
    _plugin_version_cache["key"], _plugin_version_cache["value"] = key, value
    return value


def _file_digest(path):
    """One cheap sha256 file digest, cached per (path, mtime_ns, size): the
    stat gate means an unchanged file is never re-read, so repeat calls in one
    process stay free and the gate's timing caps hold. None = absent/unreadable
    (the file contributes no digest)."""
    p = Path(path)
    try:
        info = p.stat()
        key = (str(p), info.st_mtime_ns, info.st_size)
    except OSError:
        return None
    if key in _digest_cache:
        return _digest_cache[key]
    try:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
    except Exception:
        return None
    _digest_cache[key] = h
    return h


def _learned_digests():
    """sha256 digests of the learned-state files the scan consults (finding
    AM-15), keyed by file NAME (never by path: rows and logs must not carry
    machine paths). Lookup order mirrors the loaders: the runtime rules state
    (voice_tells.state_path), the classifier artifact, the exemplar vectors
    (plugin copy first, then the legacy state path, like _load_vectors), the
    calibration table, and the clean-corpus centroid. The embed cache is
    excluded on purpose: it is a derived cache keyed by content hash and never
    changes a number, so its bounded eviction must not void an honest pair.
    Returns {} when no learned-state file exists; the caller renders the
    literal "none" for that case."""
    if not _TELLS_OK:
        return {}
    named = [("voice-rules.json", tells.state_path()),
             ("rules.yaml", tells.learned_dir() / "rules.yaml"),
             ("voice-classifier.json", tells.learned_dir() / "voice-classifier.json"),
             ("voice-tells-vectors.json", tells.CACHE_PATH),
             ("voice-tells-vectors.json", tells.LEGACY_VEC_PATH),
             ("voice-tells-calibration.json", tells.CAL_PATH),
             ("voice-centroid.json", tells.CENTROID_PATH)]
    out = {}
    for name, p in named:
        if name in out:
            continue  # first hit in the loaders' lookup order wins
        d = _file_digest(p)
        if d:
            out[name] = d
    return out


def _instrument_stamp(surface, situation, battery_mod=None):
    """The instrument stamp for this scan (finding AM-15): the additive
    "instrument" object on every output row (pass, fail, skip). In-memory work
    and cached file digests only, so the gate's timing caps hold. From two
    stamped rows one can prove instrument invariance (same rule set, same
    measure set, same learned state, same surface/situation/profile) or detect
    a change: the hard precondition for the paired improvement report (ruling
    P1 condition 1)."""
    battery_version = "unknown"
    if battery_mod is not None:
        battery_version = str(getattr(battery_mod, "BATTERY_MEASURE_SET_VERSION", "unknown"))
    inst = {
        "ruleset_version": _plugin_version(),
        "battery_version": battery_version,
        "learned_digests": _learned_digests() or "none",
        "surface": surface,
        "situation": situation,
        "profile": profile,
    }
    # Voice-rules layer honesty note (issue #248 H1): a broken or unreadable
    # rules file (or a missing PyYAML) is a visible error, not a silent pass.
    # The key appears ONLY when the last load attempt failed, so healthy
    # scans stay byte-identical (additive-only law).
    if _TELLS_OK and getattr(tells, "VOICE_RULES_LAST_ERROR", None):
        inst["voice_rules"] = "error"
    return {"instrument": inst}


def _family_counts(hits):
    """Untruncated per-family hit counts over the kept (unsuppressed) hits
    (finding AM-12: the improvement report reads counts, never the
    budget-truncated `reported` lines). The sum equals the fail row's
    hit_count. Sparse: a family with no hits carries no row."""
    counts = {}
    for h in hits:
        key = _family_of(h)
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _read_pair_file(path_text):
    """The turn's first gate fail JSON from --pair-from FILE, or None on any
    problem (unreadable, non-JSON, not an object, not a fail, no positive
    whole-number hit_count; the same validation law as hooks/revise.py).
    None means no improvement block; the caller warns once on stderr. The scan
    outcome never depends on the pair file (fail-open, like the exceptions
    config)."""
    try:
        raw = Path(path_text).expanduser().read_text(encoding="utf-8", errors="replace")
        obj = json.loads(raw)
    except Exception:
        return None
    if not isinstance(obj, dict) or obj.get("status") != "fail":
        return None
    hc = obj.get("hit_count")
    if not isinstance(hc, int) or isinstance(hc, bool) or hc < 1:
        return None
    return obj


def _pair_too_short(n):
    """The ruling P3 honest line, exact form: the floor binds the claim, so a
    sub-floor text carries this line instead of any delta."""
    return {"too_short": "too short to measure: %d words < %d" % (n, TOO_SHORT_FLOOR)}


def _improvement_block(pre, stamp, post_words, post_counts):
    """The paired improvement block (rulings P1+P4, 2026-12-05): the paired
    event deltas of one turn's first fail scan and this clean pass, in the
    APPROVED GRAMMAR ONLY (the ruling section 3 tables quoted verbatim in the
    module docstring). Event integers and the arrow forms only: no averages,
    rates, or percentages; no corpus-row values for one output (MATTR, TTR,
    contraction rate, variability ratios, MMD; a per-output report renders such
    rows absent below their row minimums - they never appear in this block);
    no classifier or advisory fields (p_ai, voice_delta - the classifier swing,
    not Burrows' Delta, AM-14); no effectiveness or future-output wording (P4).
    Deltas read hit_count and family_counts, never the budget-truncated
    `reported` (AM-12). Family-35 deltas carry the audit-gated label until the
    owner hand-audit passes (AM-13). Check order: the floor (P3) first - below
    five words on either side no measurement is possible - then instrument
    invariance (P1 condition 1), then the event deltas."""
    if not isinstance(post_words, int) or isinstance(post_words, bool) \
            or post_words < TOO_SHORT_FLOOR:
        return _pair_too_short(post_words if isinstance(post_words, int) else 0)
    pre_stamp = pre.get("instrument")
    if not isinstance(pre_stamp, dict) or pre_stamp != stamp.get("instrument"):
        # Measurement invariance (ruling P1 condition 1): a rule-set,
        # measure-set, or learned-state change between the two scans voids the
        # pair. A pre-stamp row (no instrument object) voids the same way.
        return {"void": "instrument changed between scans; the pair is void"}
    pre_words = pre.get("words")
    if not isinstance(pre_words, int) or isinstance(pre_words, bool) \
            or pre_words < TOO_SHORT_FLOOR:
        return _pair_too_short(pre_words if isinstance(pre_words, int) else 0)
    pre_counts = pre.get("family_counts")
    if not isinstance(pre_counts, dict):
        pre_counts = {}
    rows = {}
    no_change = []
    fam35 = None
    for fam in sorted(pre_counts):
        before = pre_counts[fam]
        after = post_counts.get(fam, 0)
        if before == after:
            no_change.append(fam)
        elif fam == "humanizer 35":
            fam35 = "%d \u2192 %d" % (before, after)
        else:
            rows[fam] = "%d \u2192 %d" % (before, after)
    block = {
        "gate": "fail \u2192 pass",
        "repair_hits": "%d \u2192 %d" % (pre.get("hit_count", 0), sum(post_counts.values())),
    }
    if rows:
        block["rows"] = rows
    if no_change:
        block["no_change"] = "no change on rows " + ", ".join(no_change)
    if fam35:
        block["family_35"] = {"hits": fam35,
                              "note": "audit-gated (AM-13): descriptive until the owner hand-audit passes"}
    return block

FIX_HINT = (
    ("em dash", "Replace with comma, period, colon, or parentheses in place."),
    ("spaced double hyphen", "Same rewrite as an em dash."),
    ("negative parallelism", 'Delete the "not just X" frame; state the second half only.'),
    ("less about", "State the 'more about' half only."),
    ("copula", 'serves as/stands as/functions as -> "is" in place.'),
    ("testament", "Cut the inflation; state the concrete fact."),
    ("pivotal|landscape", "Cut the significance inflation; state the concrete fact."),
    ("not just", "See negative parallelism."),
    ("battery marker", "Delete the marker word or state the concrete fact in its place."),
    ("humanizer 22", "Delete the praise line; open with the substantive point."),
    ("humanizer 25", "Cut the uplift; state the concrete next fact or plan."),
    ("humanizer 27", "Delete the authority frame; state the ordinary point plainly."),
    ("humanizer 28", "Delete the announcement; do the thing instead of naming it."),
    ("humanizer 32", "Replace the question with the point it was going to make."),
    ("humanizer 33", "Delete the opener; start the sentence with its subject."),
    ("humanizer 34", "Cut the reassurance clause; the point stands without it."),
    ("aphorism", "Keep at most one kicker per section (at most three per piece); rewrite the extra kickers as plain sentences."),
    ("humanizer 19", "Swap curly quotes for straight quotes."),
    ("humanizer 16", "Fold the bullet into a sentence listing the items."),
    ("humanizer 17", "Lowercase the heading words (sentence case) except the first."),
    ("humanizer 18", "Delete the emoji."),
    ("humanizer 12", "List the real items instead of the from-X-to-Y sweep."),
    ("user rules: +", "See /voice rule list for the remaining user-rule findings."),
    ("user rule", "Patch per the user's stated rule; the message names the repair."),
    ("daneel", "Patch per the stated voice rule; the message names the repair."),
)

S1_MAX_WORDS = 20
S2_MAX_SENT = 3
profile = "public"  # public | resume (ATS exemptions, humanizer-skill condition profiles; set in main())
S6_ADVERBS = r"\b(very|really|basically|actually|literally|definitely|certainly)\b"
S4_FILLER = r"\b(in order to|it should be noted that|it is important to note that|is used to)\b"
S3_PASSIVE = r"\b(is|are|was|were|be|been|being)\s+\w+(?:ed|en)\b"
S5_NON_PARTICIPLES = frozenset((
    "anything", "building", "booking", "ceiling", "cooling", "during",
    "everything", "fitting", "flooring", "heating", "loading", "listening",
    "morning", "nothing", "pairing", "printing", "recycling", "shipping",
    "spring", "thing", "wedding",
))
S3_NON_PARTICIPLES = frozenset((
    "eighteen", "eleven", "fifteen", "fourteen", "nineteen", "often", "open",
    "seven", "seventeen", "sixteen", "ten", "then", "thirteen", "when",
))

def ste_hits(text):
    hits = []
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    for pi, para in enumerate(paras):
        # Line-aware splitting: bullets, headings, and labeled lines are their own
        # units so profiles can exempt them per the humanizer skill's condition
        # profiles; prose lines still split into sentences normally.
        sents = []
        unit_flags = []  # True when the unit is a heading/bullet, not a paragraph sentence
        bullet_lines = 0
        for line in para.splitlines():
            if not line.strip():
                continue
            is_bh = bool(re.match(r"\s*(#{1,6}\s|[-*\u2022]\s)", line))
            if re.match(r"\s*[-*\u2022]\s", line):
                bullet_lines += 1
            chunks = re.split(r"(?<=[.!?])\s+", line.strip())
            for s in chunks:
                if s.strip():
                    sents.append(s.strip())
                    unit_flags.append(is_bh)
        bullet_para = bullet_lines >= 2 or (bullet_lines >= 1 and len(sents) <= bullet_lines + 1)
        # Headings and bullet list items are not paragraph sentences: they sit
        # out of the S2 count on every surface; S1/S3/S5 still scan their text.
        s2_sent_count = len([f for f in unit_flags if not f])
        if s2_sent_count > S2_MAX_SENT and not (profile == "resume" and bullet_para):
            hits.append(f"S2 paragraph has {s2_sent_count} sentences (max {S2_MAX_SENT}) (para {pi+1} near: '"
                        + para.strip()[:60].replace(chr(10), ' ') + "...')")
        for si, s in enumerate(sents):
            wc = len(re.findall(r"[A-Za-z0-9']+", s))
            # ATS profile: bullets and labeled section lines are exempt from S1
            # length (subjectless fragments are the resume convention); the S3
            # passive heuristic reads "was standardized" as passive when it is a
            # parser-required ownership verb.
            bullet_or_label = bool(re.match(r"\s*[-*\u2022]\s|^[A-Z][\w ]+:", s))
            exempt = profile == "resume" and bullet_or_label
            if wc > S1_MAX_WORDS and not exempt:
                hits.append(f"S1 sentence over {S1_MAX_WORDS} words ({wc}) (para {pi+1}, sent {si+1} near: '"
                            + s[:60] + "...')")
            # S5 counts present participles only (S5_NON_PARTICIPLES = noun/function-word
            # -ing forms; 2026-12-06 diagnosis: 40 of 66 visible tokens were noun/function uses).
            if sum(1 for t in re.findall(r"\b\w+ing\b", s) if t.lower() not in S5_NON_PARTICIPLES) >= 2:
                hits.append(f"S5 two or more -ing forms in one sentence (para {pi+1}, sent {si+1} near: '"
                            + s[:60] + "...')")
            if exempt:
                continue
            for rx, tag, fixnote in (
                (S3_PASSIVE, "S3 passive voice", "S3 passive voice detected: rewrite the clause active at that spot."),
                (S4_FILLER, "S4 filler verb chain", "S4 filler: use the plain verb directly."),
                (S6_ADVERBS, "S6 vague intensifier", "S6 delete the vague intensifier or state the degree concretely."),
            ):
                for m in re.finditer(rx, s, re.IGNORECASE):
                    # S3 passive needs a participle tail (S3_NON_PARTICIPLES); 'is when'/'is open' are not passive.
                    if rx is S3_PASSIVE and m.group(0).split()[-1].lower() in S3_NON_PARTICIPLES:
                        continue
                    hits.append(f"{tag} (para {pi+1}, sent {si+1} near: '..." + s[max(0,m.start()-15):m.end()+15] + "...') [fix: " + fixnote + "]")
                    break
            if re.search(r"\b(this|these)\s+(?![a-z])", s):
                hits.append(f"S6 dangling 'this/these' with no noun after it (para {pi+1}, sent {si+1} near: '"
                            + s[:50] + "...')")
    return hits

def fix_line(hit, domain=None):
    line = f"- {hit} -> "
    suffix = f" [domain: {domain}]" if domain else ""
    low = hit.lower()
    for needle, hint in FIX_HINT:
        if needle in low:
            return line + hint + suffix
    for prefix, hint in (
        ("s1", "Split the sentence at the natural clause; keep both halves under 20 words."),
        ("s2", "Split the paragraph into one sentence per idea."),
        ("s3", "Rewrite the clause active: name the actor as subject."),
        ("s4", "Use the plain verb directly; delete the filler frame."),
        ("s5", "Convert -ing constructions to main verbs in separate clauses."),
        ("s6", "Delete the intensifier, or attach a noun to this/these."),
    ):
        if low.startswith(prefix):
            return line + hint + suffix
    return line + "Rewrite that phrase plainly, in the profile's voice, same length intent." + suffix

def _log_gate(event, detail):
    """Gate-side JSONL event via the shared sink (no-op when the scanner
    module itself failed to load)."""
    if _TELLS_OK:
        try:
            tells._log_vec(event, detail)
        except Exception:
            pass

def _budget_band():
    """The learned-state 'aphorism' band (wave G6), the ONLY band kind that
    can change a fail line (a budget override: max_per_section /
    max_per_piece). Absent scanner module, absent band, or loader trouble
    all read {} -> the embedded constants apply (byte-identical lines)."""
    if not _TELLS_OK:
        return {}
    try:
        return (tells.effective_rules().get("bands") or {}).get("aphorism") or {}
    except Exception:
        return {}


def _battery_layer(raw):
    """Battery fast core (v1.2.0) plus the family-35 aphorism budget
    (wave H-C): lazy-import learn/voice_battery_core.py (the small
    gate-path module; the full battery sits outside the gate's latency
    budget) and run its fast core: token loop, sentence block, paragraph
    block, character counts in one pass (no diversity index, no profile
    distance). The gate turns only the L10-1 marker-word hits into gate
    hits, one line per distinct word; the report cap (at most
    MAX_PATTERNS lines, one per break) bounds the total, and the pass
    line stays byte-identical. The aphorism budget lines follow the same
    per-break law:
    the mechanical counter enforces the skill's own budget (max one kicker
    per section, at most three per piece), with the learned-state
    'aphorism' band as the budget override after the user approves the
    refreshed numbers (wave G6, hooks/harvest.py --approve-bands); the
    line names the section and the count, never an AI accusation;
    --profile resume and the situational table keep their existing
    exemptions. Fail-open: an unavailable battery layer means no battery
    hits, never a gate error.
    Returns (marker_hits, aphorism_hits, module_or_None)."""
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_battery_gate", os.path.join(_HERE, "..", "learn", "voice_battery_core.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        fc = mod.fast_core(raw)
    except Exception:
        return [], [], None
    hits = []
    for word in sorted(fc["marker_counts"]):
        m = re.search(r"\b%s\b" % re.escape(word), raw, re.IGNORECASE)
        near = raw[max(0, m.start() - 20):m.end() + 20].replace(chr(10), " ") if m else word
        hits.append("battery marker word (L10-1) '%s' (near: '...%s...')" % (word, near))
    aph = []
    try:
        aph = mod.aphorism_budget_hits(raw, profile, budgets=_budget_band())
    except Exception:
        aph = []
    return hits, aph, mod

def _classifier_score(text):
    """Advisory authorship score from learn/train_voice_classifier.py when its
    artifact exists; None otherwise (fail-open, logged like the vector layer).
    The module is loaded per call (cheap, stdlib defs only) so an artifact that
    appears mid-process is picked up; load errors are sticky per call, never
    fatal. Advisory only: the classifier never changes pass/fail in 1.1.0."""
    if not _TELLS_OK:
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_classifier_gate", os.path.join(_HERE, "..", "learn", "train_voice_classifier.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not hasattr(mod, "score"):
            return None
        return mod.score(text)
    except Exception as e:
        _log_gate("classifier_skip", {"err": repr(e)})
        return None

STYLE_EMBED_ENV = "VOICE_STYLE_EMBED"
_STYLE_TRUE = ("1", "on", "true", "yes")


_gm_cache = {}


def _gate_measures_mod():
    """hooks/gate_measures.py loaded once per process (the module is static
    code; the per-call loads of the classifier layer exist for its artifact,
    which this module does not read). A load error returns None and the
    measure layers fail open."""
    mod = _gm_cache.get("mod")
    if mod is None:
        try:
            spec = importlib.util.spec_from_file_location(
                "gate_measures_gate", os.path.join(_HERE, "gate_measures.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _gm_cache["mod"] = mod
        except Exception as e:
            _log_gate("measures_skip", {"err": repr(e)})
            return None
    return mod


def _gate_measures(raw):
    """The integrated four-scan measure set from hooks/gate_measures.py,
    one additive advisory dict (or None when the layer is unavailable -
    fail-open, the battery-layer precedent). Values round for the row:
    mattr/drop 4 decimals, politeness and concreteness 2, coverage 1,
    wall-clock 2. Counts stay exact. Absent values drop their key."""
    try:
        mod = _gate_measures_mod()
        if mod is None:
            return None
        r = mod.integrated_scan(text=raw)
        out = {}
        if r["pairs"]:
            out["pairs"] = [[p[0], p[1], round(p[2], 4), p[3]] for p in r["pairs"]]
        if r["repeats"] is not None:
            out["repeats"] = r["repeats"]
        if r["mattr"] is not None:
            out["mattr"] = round(r["mattr"], 4)
        if r["drop"] is not None:
            out["drop"] = round(r["drop"], 4)
        if r["polite"] is not None:
            out["polite"] = round(r["polite"], 2)
        if r["strat"]:
            out["strat"] = {str(k): v for k, v in sorted(r["strat"].items())}
        if r["conc_mean"] is not None:
            out["conc_mean"] = round(r["conc_mean"], 2)
        if r["conc_cov"] is not None:
            out["conc_cov"] = round(r["conc_cov"], 1)
        if r["conc_n"] != (0, 0):
            out["conc_n"] = list(r["conc_n"])
        # ms_* stay out of the row: wall-clock is instrumentation, not a
        # draft measurement, and a timing value would break the gate's
        # byte-identity pins. The budget proof lives in the contract suite
        # and the per-call timing in the module's own return dict.
        return out
    except Exception as e:
        _log_gate("measures_skip", {"err": repr(e)})
        return None


def _style_enabled():
    """The style-embedding extra runs only when its env key reads a true
    value; the default gate never loads the module (byte-identical row)."""
    return os.environ.get(STYLE_EMBED_ENV, "").strip().lower() in _STYLE_TRUE


def _style_signal(text):
    """Advisory style-match field from hooks/style_embed.py when the extra
    is enabled; None (no key) otherwise. The extra lazy-imports the onnx
    stack only on an enabled call and installs itself into a user-writable
    cache on first enable (one-time setup cost, off the draft budget);
    every failure skips the field with the reason on the log channel and
    the scan answers without it. Advisory only: never changes pass/fail,
    never enters the improvement block."""
    try:
        spec = importlib.util.spec_from_file_location(
            "style_embed_gate", os.path.join(_HERE, "style_embed.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.style_signal(text, log=lambda d: _log_gate("style_skip", {"err": d}))
    except Exception as e:
        _log_gate("style_skip", {"err": repr(e)})
        return None

def _advisory_band(bands, name, situation):
    """Band resolution at scan time (wave-6 ruling section 3): the
    per-situation band "name@situation" first, else the bare "name",
    else None (the advisory row is suppressed entirely - learned-bands-
    only, AM-17; there are no embedded defaults)."""
    band = bands.get("%s@%s" % (name, situation))
    if band is None:
        band = bands.get(name)
    return band if isinstance(band, dict) else None


def _advisory_signals(raw, source_path, battery_mod=None, situation="public",
                      profile="public"):
    """Zero-token advisory fields for the gate JSON (both surfaces). Every
    step fails open: absent artifacts or no embedder -> absent fields.
    Wave H-C adds two band-gated advisory fields (they appear only when the
    learned state carries the matching bands, so the pass line stays
    byte-identical while uncalibrated; neither ever changes pass/fail):
    cycling_pairs (family 11, chunk-pair divergence on the existing chunk
    vectors and content sets) and compression_profile (family support,
    per-paragraph zlib profile).
    Wave 6 adds the two per-paragraph stylometry rows as the ONE additive
    key "advisory_lines" (absent when no band binds or nothing fires):
    word_variety_lines (the MATTR-50 floor row) and function_rate_lines
    (the stop-list share ceiling row) from learn/voice_battery_core.py,
    resolved against the scan's situation (the @situation band first, then
    the bare band). Learned-bands-only (AM-17): an absent or invalid band
    suppresses the key entirely. The lines ride pass, fail, and skip rows,
    never enter reported/instruction/findings/_family_of, and never change
    pass/fail. At most 5 lines per scan, lowest paragraph index first
    (within one paragraph the word-variety row precedes the function-rate
    row)."""
    if not _TELLS_OK:
        return {}
    advisory = {}
    try:
        vp = tells.vector_pass(raw)
    except Exception as e:
        vp = None
        _log_gate("vec_skip", {"err": repr(e)})
    if vp and vp.get("active"):
        fit = vp.get("voice_fit")
        if fit is not None:
            advisory["voice_fit"] = round(fit, 3)
        if source_path and vp.get("doc_vec") and vp.get("backend"):
            try:
                source_text = Path(source_path).expanduser().read_text(encoding="utf-8", errors="replace")
                svec = tells.embed_source_cached(source_text, vp["backend"])
            except Exception as e:
                svec = None
                _log_gate("vec_skip", {"err": f"source read: {e!r}"})
            if svec:
                advisory["source_fidelity"] = round(tells._cosine(svec, vp["doc_vec"]), 3)
    cs = _classifier_score(raw)
    if cs:
        advisory["p_ai"] = cs["p_ai"]
        advisory["voice_delta"] = cs["voice_delta"]
    try:
        bands = (tells.effective_rules().get("bands") or {})
        if battery_mod is not None and bands.get("compression"):
            advisory["compression_profile"] = battery_mod.compression_profile(raw)
        if battery_mod is not None and vp and vp.get("active") and bands.get("cycling"):
            pairs = tells.cycling_signals(vp, battery_mod.chunk_content_sets(raw))
            if pairs:
                chunks = tells._chunks(raw)
                i = pairs[0]["pair"]
                preview = (chunks[i][:60] + " | " + chunks[i + 1][:60]) if len(chunks) >= i + 2 else ""
                advisory["cycling_pairs"] = {"count": len(pairs), "first": pairs[0],
                                             "preview": preview}
    except Exception as e:
        _log_gate("vec_skip", {"err": f"hc advisory: {e!r}"})
    # Wave 6 advisory rows: fail-open, own try block (a row failure never
    # touches the H-C fields above, and no failure here ever fails the
    # scan - the _battery_layer precedent).
    try:
        bands = (tells.effective_rules().get("bands") or {})
        rows = []
        if battery_mod is not None:
            wband = _advisory_band(bands, "word_variety", situation)
            if wband is not None:
                rows.extend(battery_mod.word_variety_lines(raw, wband, profile))
            fband = _advisory_band(bands, "function_rate", situation)
            if fband is not None:
                rows.extend(battery_mod.function_rate_lines(raw, fband, profile))
        if rows:
            rows.sort(key=lambda t: t[0])  # lowest paragraph index first
            advisory["advisory_lines"] = [line for _idx, line in rows[:5]]
    except Exception as e:
        _log_gate("vec_skip", {"err": f"advisory rows: {e!r}"})
    return advisory

# Runtime gate deadline (issue #248 H6, P3): VOICE_GATE_DEADLINE_MS, default
# OFF (unset/empty/non-numeric = no check, byte-identical rows). When set,
# the wall-clock spent is checked BETWEEN the advisory layers (the four-scan
# measure block, the linguist rows, the vector/classifier advisory signals,
# the style extra): past the deadline those optional layers are skipped and
# the row carries the additive "deadline" note {"ms", "at"} naming where the
# budget ran out. The mandatory layers (regex register, STE, battery,
# voice-rules, user rules) always run - they are the cheap core, and a scan
# without them is not the gate. Fail-open: the deadline never changes
# pass/fail and never errors; the note is honest instrumentation. The same
# env key makes the ONNX availability path refuse an in-scan model download
# (voice_tells._ensure_model_files; H9).
DEADLINE_ENV = "VOICE_GATE_DEADLINE_MS"


def _deadline_ms():
    raw = os.environ.get(DEADLINE_ENV, "").strip()
    if not raw:
        return None
    try:
        v = float(raw)
    except ValueError:
        return None
    return v if v > 0 else None


def main():
    global profile
    argv = sys.argv[1:]
    surface = "public"
    source_path = None
    if "--surface" in argv:
        i = argv.index("--surface"); surface = argv[i+1] if i+1 < len(argv) and argv[i+1] in ("chat", "public") else "public"
        argv = [a for j, a in enumerate(argv) if j not in (i, i+1)]
    if "--profile" in argv:
        i = argv.index("--profile"); profile = argv[i+1] if i+1 < len(argv) and argv[i+1] in ("public", "resume") else "public"
        argv = [a for j, a in enumerate(argv) if j not in (i, i+1)]
    situation = "public"
    if "--situation" in argv:
        i = argv.index("--situation"); situation = argv[i+1] if i+1 < len(argv) else "public"
        argv = [a for j, a in enumerate(argv) if j not in (i, i+1)]
    if "--source" in argv:
        i = argv.index("--source")
        source_path = argv[i+1] if i+1 < len(argv) else None
        argv = [a for j, a in enumerate(argv) if j not in (i, i+1)]
        if not source_path or not Path(source_path).expanduser().is_file():
            print("usage: --source FILE must point to a readable source text file", file=sys.stderr)
            return 2
    # --file FILE (issue #169): the scanned path. It is the text source when
    # stdin carries nothing, and the path the exceptions file matches against
    # (a hook adapter passes the target path through the same flag).
    scanned_path = None
    if "--file" in argv:
        i = argv.index("--file"); scanned_path = argv[i+1] if i+1 < len(argv) else None
        argv = [a for j, a in enumerate(argv) if j not in (i, i+1)]
        if not scanned_path or not Path(scanned_path).expanduser().is_file():
            print("usage: --file FILE must point to a readable text file", file=sys.stderr)
            return 2
    # --pair-from FILE (rulings P1+P4, 2026-12-05): the turn's first gate fail
    # JSON, as the command flow saved it. The flag only enriches a CLEAN pass
    # with the paired improvement report; the scan outcome never depends on it.
    # An unreadable or invalid file warns once on stderr and the gate answers
    # normally without a block (fail-open, the exceptions-file precedent).
    pair_path = None
    if "--pair-from" in argv:
        i = argv.index("--pair-from"); pair_path = argv[i+1] if i+1 < len(argv) else None
        argv = [a for j, a in enumerate(argv) if j not in (i, i+1)]
    raw = sys.stdin.read()
    if not raw.strip() and scanned_path:
        try:
            raw = Path(scanned_path).expanduser().read_text(encoding="utf-8", errors="replace")
        except Exception:
            raw = ""
    if not raw.strip():
        print("usage: pipe text to stdin", file=sys.stderr); return 2
    # File exceptions (issue #169): one stateless config read per run, before
    # the scan. A config error exits 2 in every mode; an unreadable file warns
    # once on stderr and runs without exceptions (fail-open). The suppression
    # itself applies only when the scanned path is known (stdin mode: never).
    exc_cfg, exc_note, exc_fatal = _load_exceptions()
    if exc_fatal:
        print(f"usage: {exc_fatal}", file=sys.stderr)
        return 2
    if exc_note:
        print(f"voice gate: {exc_note}", file=sys.stderr)
    scan_norm = None
    if scanned_path:
        try:
            scan_norm = os.path.normcase(str(Path(scanned_path).expanduser().resolve()))
        except Exception:
            scan_norm = os.path.normcase(str(scanned_path))
    # One scan pass per layer. The domain intervals build once per document
    # (issue #163); a classification miss degrades to untagged findings, so
    # the scan itself never fails on its own tagging.
    domains = None
    try:
        domains = tells.domain_intervals(raw)
    except Exception:
        domains = None
    try:
        # --situation runs the full register then filters per the situational
        # table (chat/email keep conduct families, drop formatting/marketing).
        pat_hits = [] if (surface == "chat" and situation == "public") else tells.regex_hits_with_pos(raw)
    except Exception:
        pat_hits = []
    hits = [h for h, _pos in pat_hits]
    dom = ({h: tells.domain_class(pos, domains) for h, pos in pat_hits}
           if domains else {})
    if profile == "resume":
        # ATS profile (humanizer skill, document-type condition logic): labeled
        # category lines (pattern 16) and Title Case sections/titles (pattern 17)
        # are parser convention, not tells.
        try:
            hits = [h for h in hits if "humanizer 16" not in h and "humanizer 17" not in h]
        except Exception:
            pass
    # STE always enforced, both surfaces.
    try:
        hits = list(hits) + ste_hits(raw)
    except Exception:
        pass
    # battery fast core (L10-1 marker words) + aphorism budget (family 35),
    # both surfaces; their hits report as per-break lines like every other
    # hit (one line per distinct marker word, one line per over-budget
    # section), and the pass line stays byte-identical.
    battery_hits, aphorism_hits, battery_mod = _battery_layer(raw)
    hits = list(hits) + battery_hits + aphorism_hits
    # Voice-rules layer (daneel_style_rules.yaml adapter): the local voice rules
    # and anti-patterns ride on top of the humanizer scan, one source of truth.
    try:
        daneel = tells.voice_rules_hits_with_pos(raw)
        hits = list(hits) + [h for h, _pos in daneel]
        if domains is not None:
            dom.update({h: tells.domain_class(pos, domains) for h, pos in daneel})
    except Exception:
        pass
    if domains is not None:
        hits = [h for h in hits if not (tells._family(h) == "capitalization" and dom.get(h) == "code")]
    advisory = {}
    if situation != "public" or any(tells._family(h) == "capitalization" for h in hits):
        try:
            hits = tells.situation_filter(hits, situation)
        except KeyError as e:
            print(f"usage: {e.args[0]}", file=sys.stderr)
            return 2
        advisory["situation"] = situation
    # User-authored voice rules (issue #247, 1.19.0): the user's own
    # learned/rules.yaml evaluated deterministically (hooks/user_rules.py;
    # zero per-scan model tokens - the model ran once at authoring time).
    # The layer sits AFTER the situation filter on purpose: a rule's own
    # `when` binding (profile, situation) is its filter, not the family
    # table, so a chat/email scan cannot silently drop a user rule. Block
    # lines join the hits here (before the skip branch and the exceptions
    # partition: skip counts them, exceptions can suppress them); advise
    # rows ride the additive "user_rules_advise" JSON key and never gate.
    # Fail-open: any layer error is logged and changes nothing; with no
    # rules file every row stays byte-identical to the pre-1.19.0 gate.
    if _URULES_OK:
        try:
            _ur = urules.evaluate(
                urules.load_rules(tells.learned_dir(),
                                  lambda reason: _log_gate(
                                      "user_rule_skip", {"reason": reason})),
                raw, profile, situation)
            if _ur["block"]:
                hits = list(hits) + _ur["block"]
            if _ur["advise"]:
                advisory["user_rules_advise"] = _ur["advise"]
        except Exception as _ure:
            try:
                _log_gate("user_rule_error", str(_ure)[:120])
            except Exception:
                pass
    # The four-scan measure set (1.16.0, Task A): politeness depth 2,
    # adjacent-pair overlap, MATTR-50 drop, concreteness - one additive
    # advisory key "measures" on every row (pass, fail, skip). The scans
    # run after the battery fast core on the same text with the battery's
    # sentence boundaries; together they budget at or under 20 ms per draft
    # (measured: worst fixture draft about 0.6 ms, 659-post median about
    # 0.27 ms). Every value is a number or the key drops out (absent is
    # never a silent 0.0). Fail-open: an unavailable measure layer means no
    # measures key, never a gate error.
    # Runtime deadline (issue #248 H6): checked between the advisory layers
    # below; past it the remaining optional layers are skipped and the row
    # carries the honest "deadline" note. Default off (byte-identical).
    _t0 = perf_counter()
    _dl = _deadline_ms()
    _dl_hit = []

    def _past_deadline(layer):
        if _dl is None or _dl_hit:
            return bool(_dl_hit)
        if (perf_counter() - _t0) * 1000.0 > _dl:
            _dl_hit.append(layer)
            return True
        return False

    if not _past_deadline("measures"):
        ms = _gate_measures(raw)
        if ms is not None:
            advisory["measures"] = ms
    # Linguist advisory rows (issue #249, 1.20.0): the eight bench-proven
    # single-tell measurements from hooks/gate_measures.py (pointer openers,
    # opener monotony, stock-phrase reuse, guarded tricolon, sentence-rhythm
    # burstiness B, epistemic-modal hedge rate, possessive of-rate, and the
    # per-situation coordinator-openers dial). Bands are embedded pooled
    # constants; learned per-situation bands supersede when present. Fired
    # rows ride the ONE additive "advisory_measures" key (user-words finding
    # lines, at most eight) and never block, never gate, never enter
    # findings or the improvement block. Absent when nothing fires, so the
    # healthy rows stay byte-identical (additive-only law). Fail-open.
    if not _past_deadline("linguist"):
        try:
            gm = _gate_measures_mod()
            if gm is not None:
                ling_bands = {}
                if _TELLS_OK:
                    try:
                        ling_bands = (tells.effective_rules().get("bands") or {})
                    except Exception:
                        ling_bands = {}
                ling_rows = gm.linguist_scan(text=raw, bands=ling_bands,
                                             situation=situation)
                if ling_rows:
                    advisory["advisory_measures"] = ling_rows
        except Exception as _le:
            _log_gate("measures_skip", {"err": "linguist: %r" % (_le,)})
    if _dl_hit:
        advisory["deadline"] = {"ms": _dl, "at": _dl_hit[0]}
    if not _past_deadline("signals"):
        advisory.update(_advisory_signals(raw, source_path, battery_mod,
                                          situation, profile))
    # Style-embedding extra (opt-in, default OFF): one additive advisory key
    # on an enabled call; with the key unset the row is byte-identical to the
    # pre-extra gate and the extra's module is never loaded (gate-modes law).
    if not _past_deadline("style") and _style_enabled():
        style = _style_signal(raw)
        if style is not None:
            advisory["style_match"] = style
    # Instrument stamp (AM-15) + whole-output word count (P3 floor law): both
    # computed once per scan, in-memory + cached file digests, so the timing
    # caps hold. The stamp rides every row; the word count rides the fail row
    # (the improvement report reads it from the pair file on the pass side).
    stamp = _instrument_stamp(surface, situation, battery_mod)
    n_words = len(WORD_TOKEN_RX.findall(raw))
    # Mode branch (issue #164): skip suppresses the findings for this pass.
    # The scan still ran; the count rides the honest skip JSON (never a fake
    # clean pass, no instruction, no findings). warn and improve fall through
    # to the unchanged pass/fail path below, byte-identical.
    if gate_mode() == "skip":
        print(json.dumps({"status": "skip", "surface": surface,
                          "hit_count": len(hits), "tokens_to_model": 0,
                          **stamp, **advisory}))
        return 0
    # File-exceptions partition (issue #169): a family-level filter on the
    # findings list; the scan itself is untouched. Only a known path under a
    # matching glob suppresses; suppressed findings stay visible (the rows
    # carry "suppressed": true) and the fail decision counts only the
    # unsuppressed hits.
    sup_all = False
    sup_set = set()
    suppressing = False
    if exc_cfg is not None and scan_norm is not None:
        if exc_cfg["all"] and _glob_match(exc_cfg["all"], scan_norm):
            sup_all = suppressing = True
        else:
            sup_set = {n for n, gl in exc_cfg["families"].items()
                       if gl and _glob_match(gl, scan_norm)}
            suppressing = bool(sup_set)
    sup_hits, kept_hits, sup_keys = [], hits, set()
    if suppressing:
        sup_hits = [h for h in hits if sup_all or _family_of(h) in sup_set]
        sup_keys = set(sup_hits)
        kept_hits = [h for h in hits if h not in sup_keys]
    if not hits:
        # Clean pass. With --pair-from, the row carries the paired improvement
        # report (P1/P4): the additive block only; the delivered answer never
        # changes and the scan outcome never reads the pair file.
        row = {"status": "pass", "surface": surface, "tokens_to_model": 0,
               **stamp, **advisory}
        if pair_path:
            pre = _read_pair_file(pair_path)
            if pre is None:
                print("voice gate: --pair-from %s is not a readable gate fail JSON; "
                      "no improvement report" % pair_path, file=sys.stderr)
            else:
                row["improvement"] = _improvement_block(pre, stamp, n_words, {})
        print(json.dumps(row)); return 0
    if suppressing and not kept_hits:
        # A fail whose every finding is suppressed is a PASS that visibly
        # carries the suppressed rows (never a fake clean pass): the count
        # note lives in the JSON only (suppressed_count), never on a human
        # pass line. No improvement report here: the rows did not move, they
        # are suppressed, so no paired delta may claim them.
        rows = [_sup_row(h, dom, _family_of(h)) for h in sup_hits]
        print(json.dumps({"status": "pass", "surface": surface,
                          "tokens_to_model": 0, **stamp, **advisory,
                          "suppressed_count": len(sup_hits), "findings": rows}))
        return 0
    reported = _weave(hits, MAX_PATTERNS)
    # Suppressed findings keep their instruction lines, visibly tagged; an
    # unsuppressed line is byte-identical to the pre-exceptions line.
    lines = [fix_line(h, dom.get(h)) + (" [suppressed]" if h in sup_keys else "")
             for h in reported]
    instruction = (
        "REPAIR, DO NOT REWRITE. "
        "Patch each named break in place; keep voice, length, and all other text identical. "
        "Do not paste the full text back unless the surface forces one final copy.\n"
        + "\n".join(lines))
    out = {
        "status": "fail", "surface": surface, "hit_count": len(kept_hits),
        "reported": len(reported), "instruction_char_budget": 900,
        "instruction": instruction, **stamp,
        # The pairing fields (P1/P4): the whole-output word count (the P3
        # floor reads it on the pass side) and the untruncated per-family
        # counts (AM-12; the sum equals hit_count). Additive machine-channel
        # keys; `reported` stays the budget-truncated line count.
        "words": n_words, "family_counts": _family_counts(kept_hits),
        **advisory,
    }
    if sup_hits:
        out["suppressed_count"] = len(sup_hits)
        out["findings"] = ([{"hit": h, "domain": d} for h, d in dom.items()
                            if h not in sup_keys]
                           + [_sup_row(h, dom, _family_of(h)) for h in sup_hits])
    else:
        out["findings"] = [{"hit": h, "domain": d} for h, d in dom.items()]
    print(json.dumps(out))
    return 4

if __name__ == "__main__":
    sys.exit(main())
