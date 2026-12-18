#!/usr/bin/env python3
"""User-authored voice rules (issue #247, humanizer 1.19.0).

The user states a personal rule in words ("a power verb to start every
line item in a resume"); one authoring model pass (/voice rule add)
translates the sentence into a structured rule and saves it to the user's
own learned-state file ``rules.yaml``. This module is the scan-side half:
it loads the rules and evaluates them deterministically at gate time, so
enforcement costs ZERO per-scan model tokens - the model runs at
authoring time only.

Storage: ``<learned-dir>/rules.yaml`` (the learned-dir chain shared with
every learn tool: ``VOICE_LEARNED_DIR``, then
``CLAUDE_PLUGIN_DATA/learned``, then the plugin default). The file never
ships and never commits; it lives in the user's data dir. Shape (extends
the DANEEL_RULES_YAML rules shape with the fields below)::

    rules:
      power-verb-start:
        message: "start every line item with a power verb"
        effect: require          # require | avoid | rate_max
        pattern: "^[A-Z][a-z]+ed\\\\b"
        scope: line_item         # line_item | sentence | paragraph | document
        level: block             # block | advise   (block gates; advise never)
        when: {profile: resume}  # optional binding; keys profile, situation
        max: 1                   # required when effect is rate_max
        allowlist: ["Spearheaded"]   # optional (daneel shape); avoid/rate_max only
        cost_ms: 0.4             # recorded at save time by the cost guard
        added: "2026-12-17"
        source: "a power verb to start every line item in a resume"

Pattern semantics are the daneel layer's, byte for byte: case-insensitive
by default, a literal ``(?-i)`` prefix turns it off, and a multi-line
pattern compiles with re.VERBOSE.

Enforcement (evaluate()):
- ``require``: every unit in scope must match the pattern; misses report
  the first 3 units plus one count line.
- ``avoid``: the daneel behavior - one finding per rule, first match wins.
- ``rate_max``: count matches per scope unit; a unit over ``max`` is one
  finding per rule.
- ``level: block`` joins the hard-finding law: user block lines cap at
  five per scan; overflow becomes one line ``+N more (see /voice rule
  list)``. ``level: advise`` never gates: its rows ride the gate JSON's
  additive ``user_rules_advise`` key only.

Cost guard (measure_rule_cost): at save time the authoring CLI measures
the rule's match work on a deterministic 5 KB sample; a rule over the
3.0 ms per-rule budget (32 rules x 3 ms stays under the about-100 ms
perception line even on a full board) is rejected at authoring.

Fail-open: an invalid rule is skipped at scan time (one stderr/log line,
never a gate crash); an absent or unreadable rules file means the layer
is off and the gate row is byte-identical to the pre-1.19.0 shape.

Zero-network, zero-model, stdlib + PyYAML (lazy import, the daneel
layer's posture). No state file: the rules file is read once per scan,
stateless like the daneel YAML layer.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

RULES_FILE = "rules.yaml"

MAX_RULES = 32          # the rule board cap (save-time)
COST_BUDGET_MS = 3.0    # per-rule scan budget on the 5 KB sample (save-time)
SAMPLE_BYTES = 5 * 1024

EFFECTS = ("require", "avoid", "rate_max")
SCOPES = ("line_item", "sentence", "paragraph", "document")
LEVELS = ("block", "advise")

_SCOPE_NAMES = {"line_item": "line item", "sentence": "sentence",
                "paragraph": "paragraph", "document": "document"}

# The user block lines cap: five findings, then one overflow line.
BLOCK_LINE_CAP = 5

# Bullet / numbered line item (markdown bullets and numbered items; the
# same item shapes the resume profile's exemptions read: the gate's
# ste_hits bullet convention plus numbered items). The pattern matches the
# ITEM TEXT (the marker is stripped), so "start every line item with..."
# anchors at the item's first word.
_ITEM_RX = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+(.*)$", re.MULTILINE)

# Sentence chunking is the gate's own ste_hits convention: per non-empty
# line, split after sentence enders.
_SENT_SPLIT_RX = re.compile(r"(?<=[.!?])\s+")


# ---------------------------------------------------------------- sample ----

def _sample_text():
    """The deterministic 5 KB cost-guard sample: synthetic ASCII prose,
    bullets, numbered items and headings repeated to SAMPLE_BYTES. No
    corpus text, no user data, byte-identical every run."""
    para = ("The team shipped the report on time and the review passed "
            "with no open findings. We measured the latency at twelve "
            "milliseconds and the sample held at five kilobytes. ")
    bullet = "- Led the research study across three sites and delivered the findings deck\n"
    numbered = "2. Drafted the summary, then circulated the plan for review\n"
    heading = "## Study notes\n\n"
    block = heading + para + "\n" + bullet + bullet + numbered + "\n" + para + para + "\n"
    out = []
    n = 0
    while n < SAMPLE_BYTES:
        out.append(block)
        n += len(block)
    return "".join(out)[:SAMPLE_BYTES + len(block)]


SAMPLE = _sample_text()


# ------------------------------------------------------------ validation ----

def _compile_pattern(pattern):
    """The daneel layer's compile semantics, verbatim: IGNORECASE by
    default, ``(?-i)`` disables it, newline patterns compile VERBOSE.
    Returns the compiled regex or raises re.error."""
    flags = re.VERBOSE if "\n" in pattern else 0
    if "(?-i)" not in pattern:
        flags |= re.IGNORECASE
    return re.compile(pattern.replace("(?-i)", ""), flags)


def validate_rule(rid, rule):
    """Validate one rule entry. Returns (normalized, None) or
    (None, "one-line reason"). The SAME validator runs at authoring
    (reject with the line) and at scan time (skip with the line) - the
    two sides cannot drift."""
    if not isinstance(rid, str) or not rid.strip():
        return None, "rule id must be a non-empty string"
    if not isinstance(rule, dict):
        return None, f"rule {rid!r} is not a mapping"
    effect = rule.get("effect")
    if effect not in EFFECTS:
        return None, (f"rule {rid!r}: effect must be one of "
                      f"{', '.join(EFFECTS)}")
    pattern = rule.get("pattern")
    if not isinstance(pattern, str) or not pattern.strip():
        return None, f"rule {rid!r}: pattern must be a non-empty string"
    try:
        rx = _compile_pattern(pattern)
    except re.error as e:
        return None, f"rule {rid!r}: pattern does not compile ({e})"
    scope = rule.get("scope", "document")
    if scope not in SCOPES:
        return None, (f"rule {rid!r}: scope must be one of "
                      f"{', '.join(SCOPES)}")
    level = rule.get("level", "block")
    if level not in LEVELS:
        return None, f"rule {rid!r}: level must be one of {', '.join(LEVELS)}"
    message = rule.get("message")
    if not isinstance(message, str) or not message.strip() or "\n" in message:
        return None, f"rule {rid!r}: message must be one non-empty line"
    rmax = rule.get("max")
    if effect == "rate_max":
        if not isinstance(rmax, int) or isinstance(rmax, bool) or rmax < 1:
            return None, f"rule {rid!r}: effect rate_max needs an integer max >= 1"
    elif rmax is not None and not isinstance(rmax, int):
        return None, f"rule {rid!r}: max must be an integer"
    when = rule.get("when")
    when_n = {}
    if when is not None:
        if not isinstance(when, dict):
            return None, f"rule {rid!r}: when must be a mapping of profile/situation"
        for k, v in when.items():
            if k not in ("profile", "situation"):
                return None, f"rule {rid!r}: when keys are profile and situation only"
            if not isinstance(v, str) or not v.strip() or "\n" in v:
                return None, f"rule {rid!r}: when.{k} must be one non-empty string"
            when_n[k] = v
    allow = rule.get("allowlist")
    allow_n = []
    if allow is not None:
        if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
            return None, f"rule {rid!r}: allowlist must be a list of strings"
        if effect == "require":
            return None, (f"rule {rid!r}: allowlist applies to avoid and "
                          "rate_max counts only")
        allow_n = allow
    return {"effect": effect, "rx": rx, "pattern-raw": pattern, "scope": scope,
            "level": level, "message": message.strip(), "max": rmax,
            "when": when_n, "allowlist": allow_n}, None


def load_rules(learned_dir, on_skip=None):
    """Read + validate the user's rules.yaml. Returns the list of
    (rid, normalized) that fires this install. Absent file = [] (the
    layer is off, silent). Unreadable/wrong-shaped file = [] with one
    stderr line (fail-open). An invalid RULE is skipped with one line
    through on_skip(reason), never a crash."""
    path = Path(learned_dir) / RULES_FILE
    if not path.is_file():
        return []
    try:
        import yaml
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as e:
        if on_skip:
            on_skip(f"rules.yaml unreadable ({e.__class__.__name__}); "
                    "user rules are off for this scan")
        return []
    rules = doc.get("rules") if isinstance(doc, dict) else None
    if not isinstance(rules, dict):
        if on_skip:
            on_skip("rules.yaml carries no rules map; user rules are off "
                    "for this scan")
        return []
    if len(rules) > MAX_RULES:
        if on_skip:
            on_skip(f"rules.yaml holds {len(rules)} rules (max {MAX_RULES}); "
                    "user rules are off for this scan")
        return []
    out = []
    for rid, rule in rules.items():
        normalized, err = validate_rule(rid, rule)
        if err:
            if on_skip:
                on_skip(err + "; rule skipped")
            continue
        out.append((rid, normalized))
    return out


# ----------------------------------------------------------------- units ----

def _units(text, scope):
    """The scope's unit list. line_item = markdown bullet/numbered item
    text (marker stripped); sentence = the gate's ste chunking; paragraph
    = blank-line split; document = the whole text as one unit."""
    if scope == "document":
        return [text]
    if scope == "paragraph":
        return [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    if scope == "line_item":
        return [m.group(1) for m in _ITEM_RX.finditer(text)]
    sents = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        for s in _SENT_SPLIT_RX.split(line):
            if s.strip():
                sents.append(s.strip())
    return sents


def _near(text, start, end):
    """The daneel near-context shape: 25 characters each side, newlines
    flattened."""
    return text[max(0, start - 25):end + 25].replace("\n", " ")


def _allowlisted(token, allowlist):
    t = token.strip()
    return any(t == a for a in allowlist)


def _matches(rx, unit, allowlist):
    """Match count per unit with the allowlist token exemption; returns
    (count, first (start, end, token) or None) in the UNIT's offset space."""
    n = 0
    first = None
    for m in rx.finditer(unit):
        token = m.group(0)
        if allowlist and _allowlisted(token, allowlist):
            continue
        n += 1
        if first is None:
            first = (m.start(), m.end(), token)
    return n, first


def _fires(rule_when, profile, situation):
    if not rule_when:
        return True
    p = rule_when.get("profile")
    s = rule_when.get("situation")
    return ((p is None or p == profile)
            and (s is None or s == situation))


def _rule_lines(rid, rule, text):
    """One rule's finding lines against the text (effect semantics).
    Returns the line list (possibly empty)."""
    units = _units(text, rule["scope"])
    name = _SCOPE_NAMES[rule["scope"]]
    effect = rule["effect"]
    lines = []
    if effect == "require":
        misses = [u for u in units if not rule["rx"].search(u)]
        total = len(units)
        if misses:
            if len(misses) == 1:
                # one miss reads as exactly one block line: the count and
                # the named unit together
                lines.append(f"user rule: {rule['message']} - "
                             f"1 of {total} {name}s missing "
                             f"(missing: '{misses[0][:60]}')")
            else:
                # misses report the first 3 units plus one count line
                for u in misses[:3]:
                    lines.append(f"user rule: {rule['message']} "
                                 f"(missing: '{u[:60]}')")
                lines.append(f"user rule: {rule['message']} - "
                             f"{len(misses)} of {total} {name}s missing")
        return lines
    if effect == "avoid":
        for u in units:
            n, first = _matches(rule["rx"], u, rule["allowlist"])
            if n:
                start, end, _tok = first
                lines.append(f"user rule: {rule['message']} "
                             f"(near: '{_near(u, start, end)!s}')")
                break  # daneel behavior: one report per rule, first match
        return lines
    # rate_max: one finding per rule on the first breaching unit
    for u in units:
        n, first = _matches(rule["rx"], u, rule["allowlist"])
        if n > rule["max"]:
            start, _end, _tok = first
            lines.append(f"user rule: {rule['message']} ({n} in one {name}, "
                         f"max {rule['max']}; near: '{_near(u, start, start + 12)!s}')")
            break
    return lines


def evaluate(rules, text, profile="public", situation="public"):
    """Evaluate the rule list against the text. Returns
    {"block": [hit lines], "advise": [lines]}. Block lines cap at
    BLOCK_LINE_CAP with one ``+N more`` overflow line; advise lines are
    returned untruncated (they ride the JSON advisory key, never the
    instruction)."""
    block, advise = [], []
    for _rid, rule in rules:
        if not _fires(rule["when"], profile, situation):
            continue
        lines = _rule_lines(_rid, rule, text)
        (block if rule["level"] == "block" else advise).extend(lines)
    overflow = 0
    if len(block) > BLOCK_LINE_CAP:
        overflow = len(block) - BLOCK_LINE_CAP
        block = block[:BLOCK_LINE_CAP]
        block.append(f"user rules: +{overflow} more (see /voice rule list)")
    return {"block": block, "advise": advise}


# ------------------------------------------------------------ cost guard ----

MEASURE_TIMEOUT_S = 2.0   # the measurement window for one cost rep


def _measure_rep(rule, sample):
    """One timed rep of the rule's match work over the sample's units
    (child-side; see measure_rule_cost). Returns milliseconds."""
    units = _units(sample, rule["scope"])
    rx = rule["rx"]
    allow = rule["allowlist"]
    effect = rule["effect"]
    rmax = rule["max"]
    t0 = time.perf_counter()
    if effect == "require":
        misses = 0
        for u in units:
            if not rx.search(u):
                misses += 1
    elif effect == "avoid":
        for u in units:
            n, _f = _matches(rx, u, allow)
            if n:
                break
    else:  # rate_max
        for u in units:
            n, _f = _matches(rx, u, allow)
            if n > rmax:
                break
    return (time.perf_counter() - t0) * 1000.0


def measure_rule_cost(rule, sample=None):
    """The rule's own match work per scan, in milliseconds, measured as
    one timed rep on the deterministic 5 KB sample (unit building is
    shared per-scan cost and stays out of the per-rule number).

    The rep runs in a short-lived child process bounded by the
    MEASURE_TIMEOUT_S wall-clock window: a pattern stuck in catastrophic
    backtracking would hold the GIL forever inside one interpreter (a
    thread cannot preempt C-level re matching), so the measurement is
    spawned and killed on timeout instead. A rule that blows the window
    reads as window-bound cost - far over the per-rule budget - so
    authoring rejects it without hanging. Raises RuntimeError when the
    measurement itself cannot run (the authoring CLI turns that into one
    rejected: line). The authoring CLI calls this before every save; the
    value is recorded on the rule as cost_ms."""
    payload = json.dumps({
        "effect": rule["effect"], "pattern": rule["pattern-raw"],
        "scope": rule["scope"], "max": rule["max"],
        "allowlist": rule["allowlist"],
        "sample": SAMPLE if sample is None else sample,
    })
    try:
        proc = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "--measure-rep"],
            input=payload, capture_output=True, text=True,
            timeout=MEASURE_TIMEOUT_S + 1.0)
    except subprocess.TimeoutExpired:
        return MEASURE_TIMEOUT_S * 1000.0
    except Exception as e:
        raise RuntimeError(f"cost measurement unavailable "
                           f"({e.__class__.__name__})") from e
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError("cost measurement failed")
    try:
        return float(proc.stdout.strip())
    except ValueError as e:
        raise RuntimeError("cost measurement unreadable") from e


def rules_path(learned_dir):
    """The rules file path inside the learned dir (shared by the gate
    layer and the authoring CLI)."""
    return Path(learned_dir) / RULES_FILE


# ---------------------------------------------------------------- __main__ ----
# The cost guard's child mode only: --measure-rep reads one JSON payload
# (the raw rule fields + the sample) on stdin and prints one float (ms).
# It exists so measure_rule_cost can bound a catastrophic pattern: the rep
# runs in a killable child process, never in the authoring interpreter.

if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--measure-rep":
        try:
            payload = json.loads(sys.stdin.read())
            _rx = _compile_pattern(payload["pattern"])
            _ms = _measure_rep({"scope": payload["scope"], "rx": _rx,
                                "allowlist": payload["allowlist"],
                                "effect": payload["effect"],
                                "max": payload["max"]},
                               payload["sample"])
            print(repr(_ms))
        except Exception as _e:
            print(f"measure-rep failed: {_e}", file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    print("usage: user_rules.py --measure-rep < payload.json (child mode "
          "of the cost guard; the authoring CLI is learn/voice_rule.py)",
          file=sys.stderr)
    sys.exit(2)
