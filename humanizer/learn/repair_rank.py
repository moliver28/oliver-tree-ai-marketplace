#!/usr/bin/env python3
"""repair_rank.py: the /voice repair-priority ranker (issue #173 wave 2,
item 4).

When the delivery gate fails, the /voice command flow runs this ranker
once on the gate's fail JSON plus the draft text, repairs all ranked
lines in rank order in ONE targeted pass, then re-gates; the remaining
lines report as leftovers. One run = one ordered repair contract, stdout
only. The ranker is deterministic (byte-identical output for identical
inputs, no timestamps), stateless (it writes nothing anywhere, never
mkdirs), zero-model, and zero-network. It never touches the gate path:
gate.py, voice_check.py, and voice_tells.py stay byte-identical to
develop (pinned by tests/humanizer/test_repair_rank.py), and the gate's
fail JSON is read, never produced, here.

Input:
  --report FILE  the gate fail JSON (stdin when the flag is absent)
  --draft FILE   the draft text the gate failed (required)
  --offsets      additive: per ranked line, also emit the match's offset
                 and length in the draft (an "offset START+LEN" slot on
                 the rank line). WITHOUT the flag the output stays
                 byte-identical to the pre-flag ranker; WITH it, the
                 same ranking order, the same line text, and one extra
                 slot per located row. The offset locates the match for
                 the phrase-scale splice (hooks/apply_replacements.py).
                 Span derivation, first match wins: (1) an STE row's
                 (para N, sent M / para N) tag resolves the sentence or
                 paragraph span with the gate's own enumeration
                 (hooks/repair.py resolvers, loaded read-only); (2) a
                 battery-marker row: the quoted word's first whole-word
                 occurrence; (3) a humanizer 35 section row: the
                 section's unit span; the piece-total line names no
                 single region and emits no offset; (4) a located
                 pos_map match (a pattern-register or daneel row): the
                 matched span itself (the register re-run for pattern
                 rows, the near-context length law for daneel rows);
                 (5) any other located row: the span of the draft line
                 the locator found; (6) nothing locates: no offset
                 field for that row. Offsets are character offsets in
                 the UTF-8-decoded draft (the same offset space
                 apply_replacements.py splices in).

The rankable rows are the gate's own repair-contract lines: the
"- " lines of the fail JSON's "instruction" field (the gate's fix text
is the contract; the ranker only orders it). Lines tagged
" [suppressed]" never rank. The #169 findings rows that carry
"suppressed": true never rank either; when any row was skipped the
output carries one plain note with the count. A family id outside the
tier table never crashes the run: the tier component drops for that
finding with a plain note (a vector-layer hit, which carries no stable
family id, lands here).

Composite severity (OWNED CONVENTION, see PROVENANCE.md):

  composite = W_TIER * (4 - tier) + W_DELTA * delta + W_DROP * drop

  1. Family tier. A fixed documented tier table (FAMILY_TIER below)
     maps every family id the gate can emit to a tier in the closed set
     1-3. The tiers order the register's own families by how strongly
     each shapes the AI impression:
       tier 1  register and conduct families (sycophancy, signposts,
               reassurance, announcement and authority frames, chatbot
               artifacts, cliches, aphorism cycling and budget, the
               battery marker words),
       tier 2  vocabulary and clause-shape families (banned and slop
               vocabulary, negative parallelism, copula avoidance,
               filler, the STE rows S1..S6, the host rules layer),
       tier 3  surface typography (em dashes, spaced hyphens, curly
               quotes, emoji, Title Case, inline-header lists).
     The values are this marketplace's own convention, documented here,
     needing no public norm; the owner confirms them at mo-review.
  2. Classifier-score delta. Only when learned/voice-classifier.json
     exists with stored sparse n-gram weights, bias, and voice_baseline
     (the train_voice_classifier.py artifact). Both scores use the
     trainer's own scoring math, replicated minimally in this module
     (the same hashed char 3-5-gram features, the same bias + sum of
     stored weights, sigmoid, and the stored voice_baseline) and pinned
     by test against the trainer module's own functions on shared
     fixtures (the trainer is imported in the TEST only, never here).
     score(text) = p_ai(text) - voice_baseline.
     delta = score(draft) - score(draft with the finding's hit lines
     removed). No artifact or no scoreable weights: the component drops
     with one plain note (fail-open, global); an absent component never
     fabricates a value.
  3. Paragraph voice-fit drop. The battery measures the paragraphs that
     carry the finding's hit lines (learn/voice_battery.py, the report
     surface's library: stdlib, deterministic), compared against the
     user's own stored bands (<learned>/state/voice-bands.json, the
     same resolver voice_brief.py uses; the pooled base). drop = the
     mean absolute z over the battery rows the finding's family maps to
     (FAMILY_ROWS below; z units, the same shape the brief's pair
     scoring uses). No bands, an unmapped family, a row below its
     battery minimum, or no scoreable rows: the component drops with
     one note. Absent components contribute 0 to the composite.

Hit-line location (per finding, first match wins, documented): the
draft is re-scanned with the shared detection core (hooks/voice_tells.py
regex + voice-rules layers, the same functions the gate uses) and the
finding's hit string matched exactly; else a "(para N," tag names the
paragraph; else the "(near: '...')" context is searched in the draft;
else a quoted fragment of the hit label is searched. Nothing located:
the per-finding components drop with the defined note. The after-score
text removes the located draft lines.

Output shape: one ordered list, plain words. A summary line, the global
notes (one line each), then rank 1 under "Repair first" and the rest
under "Leftovers (report, do not repair this pass)". Each rank line
carries the tier, the two measured components (each omitted with its
note when absent for that finding), and the composite; the gate's own
instruction line for that finding prints verbatim below it. Descending
composite; equal composites break by gate row order (a stable sort).

Exit codes: 0 = at least one finding ranked; 2 = usage (bad flags; a
missing or unreadable --draft); 3 = nothing to rank (no unsuppressed
findings; an unreadable or non-fail report; one plain line each).

Stdlib only (argparse, hashlib, importlib.util, json, math, os, re,
sys, pathlib). The U+2014 character is banned in this repository's
output; the module's own strings never carry it (a quoted gate line can
carry the draft's own characters verbatim, as the gate prints them).
"""
import argparse
import ast as _ast
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <plugin>/learn/
PLUGIN_DIR = HERE.parent                        # <plugin>/

# ---- composite weights (OWNED CONVENTION, confirmed at mo-review) ----
W_TIER = 1.0    # per tier step (tier 1 = 3 points, tier 3 = 1 point)
W_DELTA = 3.0   # per unit of classifier delta (a full p_ai swing)
W_DROP = 1.0    # per z unit of paragraph fit drop

# ---- the tier table (OWNED CONVENTION, closed set 1-3) ----------------
# Every family id the gate can emit: the register label families (the
# voice_tells._family rule: "humanizer N", the keyword families, and the
# two full-label fallbacks), the gate-layer short ids S1..S6, the
# battery marker family, daneel (the host rules layer), and humanizer
# 11/35 (the advisory cycling family and the aphorism budget family).
FAMILY_TIER = {
    # tier 1: register and conduct families
    "humanizer 22": 1, "humanizer 25": 1, "humanizer 27": 1,
    "humanizer 28": 1, "humanizer 32": 1, "humanizer 33": 1,
    "humanizer 34": 1, "humanizer 11": 1, "humanizer 35": 1,
    "chatbot": 1, "reassurance": 1, "persuasive": 1, "blog clich\u00e9": 1,
    "signpost": 1, "slop": 1, "battery marker": 1,
    # tier 2: vocabulary and clause-shape families
    "banned": 2, "resume-slop": 2, "voice ban": 2, "negative parallelism": 2,
    "copula": 2, "filler": 2, "daneel": 2,
    "humanizer 1": 2, "humanizer 4": 2, "humanizer 8": 2, "humanizer 12": 2,
    "S1": 2, "S2": 2, "S3": 2, "S4": 2, "S5": 2, "S6": 2,
    "the 'less about X, more about Y' contrast clich\u00e9": 2,
    "'not a X, but a Y' contrast construction": 2,
    # tier 3: surface typography
    "em dash": 3, "spaced double hyphen used as a dash": 3,
    "humanizer 16": 3, "humanizer 17": 3, "humanizer 18": 3,
    "humanizer 19": 3,
}

# ---- the family-to-battery-row map (documented, partial by design) ----
# The battery rows each family plausibly moves, so the fit drop reads a
# like-for-like measure instead of the whole band. Direct mappings only:
# a family with no direct row stays out (its fit drop then drops with
# the plain note). Row ids are the battery spec's (voice_battery.SPEC).
FAMILY_ROWS = {
    "em dash": ("L1-1",),
    "spaced double hyphen used as a dash": ("L1-7",),
    "copula": ("L4-11",),
    "humanizer 8": ("L4-11",),
    "humanizer 19": ("L1-9",),
    "humanizer 18": ("L1-11",),
    "humanizer 32": ("L1-3",),
    "humanizer 22": ("L9-11",),
    "humanizer 1": ("L9-5",),
    "humanizer 4": ("L9-5",),
    "humanizer 25": ("L9-5",),
    "humanizer 34": ("L9-5",),
    "reassurance": ("L9-5",),
    "banned": ("L10-2",),
    "resume-slop": ("L10-2",),
    "slop": ("L10-2",),
    "voice ban": ("L10-2",),
    "chatbot": ("L9-12",),
    "filler": ("L5-10",),
    "S1": ("L4-1", "L4-5"),
    "S3": ("L4-10",),
    "S4": ("L5-10",),
    "S5": ("L3-4",),
    "S6": ("L2-11",),
    "battery marker": ("L10-1",),
}

# ---- the classifier feature constants (train_voice_classifier.py) ----
BUCKETS = 1 << 16
NGRAM_LO, NGRAM_HI = 3, 5
TEXT_CAP = 20000

NOTE_SUPPRESSED_ONE = "note: 1 suppressed finding skipped."
NOTE_SUPPRESSED_MANY = "note: %d suppressed findings skipped."
NOTE_NO_CLF = ("note: no voice classifier is stored; the classifier delta "
               "drops from the composite.")
NOTE_NO_BANDS = ("note: no voice bands are stored; the paragraph fit drop "
                 "drops from the composite.")
NOTE_NO_BATTERY = ("note: the battery module did not load; the paragraph "
                   "fit drop drops from the composite.")
HEAD_FIRST = "Repair first"
HEAD_LEFT = "Leftovers (report, do not repair this pass)"
NOTHING_RANKABLE = ("repair-rank: nothing to rank (no unsuppressed "
                    "findings).")
REPORT_UNREADABLE = ("repair-rank: the report is unreadable or not a gate "
                     "fail; nothing to rank.")

_NEAR_RX = re.compile(r"\(near: ('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")")
_PARA_TAG_RX = re.compile(r"\(para (\d+),")


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR overrides),
    the same contract as voice_brief.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def _load_plugin_module(name, rel):
    """One sibling plugin module by path (the gate's own importlib
    convention), or None when it cannot load (fail-open per use)."""
    try:
        spec = importlib.util.spec_from_file_location(name, PLUGIN_DIR / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


# ---------------- the gate family rule (replicated, pinned) ----------------

def family_of(hit):
    """The register family id of one gate finding: the gate adapter's own
    rule (hooks/gate.py _family_of), replicated here so the ranker never
    loads the gate. The parity test pins the two against each other on
    every embedded label hit and every gate-layer shape."""
    if re.match(r"S[1-6] ", hit):
        return hit.split(" ", 1)[0]
    if hit.startswith("battery marker"):
        return "battery marker"
    head = hit.split(" (")[0]
    if head.startswith("humanizer"):
        return " ".join(head.split()[:2])
    for kw in ("banned", "resume-slop", "chatbot", "signpost", "filler",
               "blog clich\u00e9", "persuasive", "negative parallelism",
               "copula", "reassurance", "slop", "voice ban", "daneel"):
        if head.startswith(kw):
            return kw
    return head


# ---------------- classifier score (the trainer's own math) ----------------

def _sigmoid(z):
    """Byte-identical to train_voice_classifier.py _sigmoid."""
    if z > 30.0:
        return 1.0
    if z < -30.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def _features(text):
    """Byte-identical to train_voice_classifier.py features(): hashed
    char 3-5-grams, log-scaled tf, L2-normalized; the text is lowercased,
    whitespace-collapsed, and capped. The parity test pins this against
    the trainer's own function on shared fixtures."""
    t = re.sub(r"\s+", " ", text.lower())[:TEXT_CAP]
    counts = {}
    for n in range(NGRAM_LO, NGRAM_HI + 1):
        for i in range(len(t) - n + 1):
            gram = t[i:i + n]
            idx = int(hashlib.md5(gram.encode("utf-8")).hexdigest()[:8],
                      16) % BUCKETS
            counts[idx] = counts.get(idx, 0) + 1
    vec = {i: 1.0 + math.log(c) for i, c in counts.items()}
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {i: v / norm for i, v in vec.items()}


def valid_classifier(data):
    """The artifact shape the delta component needs: sparse numeric
    weights, a numeric bias, and a numeric voice_baseline."""
    if not isinstance(data, dict):
        return False
    w = data.get("weights")
    if not isinstance(w, dict) or not w:
        return False
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
               for v in w.values()):
        return False
    return all(isinstance(data.get(k), (int, float))
               and not isinstance(data.get(k), bool)
               for k in ("bias", "voice_baseline"))


def load_classifier():
    """The stored classifier artifact, or None (absent, unreadable, or
    wrong-shaped; the component then drops with its one note)."""
    p = learned_dir() / "voice-classifier.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    return data if valid_classifier(data) else None


def clf_score(artifact, text):
    """The trainer's own score: bias + the stored weights over the
    text's n-grams, through the sigmoid, minus the stored
    voice_baseline (p_ai - baseline; the baseline cancels in a delta,
    and no max-0 clamp sits here because a clamp would erase honest
    negative swings)."""
    z = float(artifact["bias"])
    weights = artifact["weights"]
    for k, v in _features(text).items():
        wv = weights.get(str(k))
        if wv:
            z += wv * v
    return (1.0 - _sigmoid(z)) - float(artifact["voice_baseline"])


# ---------------- bands (the user's own stored measurement) ----------------

def load_bands():
    """The pooled base of the stored voice-setup bands, or None (the
    same resolver voice_brief.py uses: <learned>/state/voice-bands.json
    under the VOICE_LEARNED_DIR chain). The ranker takes no situation
    flag, so the pooled base applies."""
    p = learned_dir() / "state" / "voice-bands.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    pooled = data.get("pooled") if isinstance(data, dict) else None
    return pooled if isinstance(pooled, dict) and pooled else None


# ---------------- the draft: lines and paragraphs ----------------

def draft_lines(text):
    return text.split("\n")


def paragraph_runs(lines):
    """Maximal runs of non-blank lines (the gate's paragraph split: one
    blank-line run separates paragraphs; the S-row "(para N" tags count
    the same runs)."""
    runs, cur = [], []
    for i, ln in enumerate(lines):
        if ln.strip():
            cur.append(i)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return runs


def line_of_offset(lines, offset):
    """The draft line index that holds a byte offset."""
    return draft_text_of(lines).count("\n", 0, offset)


def draft_text_of(lines):
    return "\n".join(lines)


def _unquote_near(hit):
    """The near-context string of a hit (repr-quoted by the scanner),
    unquoted with the stdlib literal reader; None when the shape is
    absent."""
    m = _NEAR_RX.search(hit)
    if not m:
        return None
    try:
        val = _ast.literal_eval(m.group(1))
        return val if isinstance(val, str) else None
    except Exception:
        return None


def locate_hit_lines(lines, hit, pos_map, runs):
    """The draft line indices that carry one finding, first match wins:
    (1) the exact hit string in the re-scanned draft (the shared
    detection core's own offsets), (2) a "(para N," tag, (3) the near
    context searched in the draft (the scanner's truncation dots
    stripped before the search), (4) a quoted fragment of the hit label.
    None = nothing located (the components then drop with their note)."""
    if pos_map:
        pos = pos_map.get(hit)
        if pos is not None:
            return [line_of_offset(lines, pos)]
    m = _PARA_TAG_RX.search(hit)
    if m:
        n = int(m.group(1))
        if 1 <= n <= len(runs):
            return list(runs[n - 1])
    near = _unquote_near(hit)
    if near:
        for cand in _near_candidates(near):
            pos = draft_text_of(lines).find(cand)
            if pos >= 0:
                return [line_of_offset(lines, pos)]
    for frag in re.findall(r"'([^']{6,80})'", hit):
        pos = draft_text_of(lines).find(frag)
        if pos >= 0:
            return [line_of_offset(lines, pos)]
    return None


def _near_candidates(near):
    """The search candidates for one near context: as-is, then with the
    scanner's truncation dots stripped (a battery marker near carries
    literal dots at both ends; an STE near carries trailing dots)."""
    out = [near]
    stripped = near.strip()
    for cand in (stripped,
                 stripped.rstrip(".").rstrip(),
                 stripped.lstrip(".").lstrip(),
                 stripped.strip(".").strip()):
        if cand and cand not in out:
            out.append(cand)
    return out


def position_map(lines, tells_mod):
    """The exact hit -> offset map from one rescan of the draft with the
    shared detection core (the same functions the gate uses, so the hit
    strings match byte for byte). Empty on any load or scan trouble
    (the later location steps still run)."""
    out = {}
    if tells_mod is None:
        return out
    text = draft_text_of(lines)
    for fn in ("regex_hits_with_pos", "voice_rules_hits_with_pos"):
        try:
            for hit, pos in getattr(tells_mod, fn)(text):
                out.setdefault(hit, pos)
        except Exception:
            continue
    return out


# ---------------- the --offsets spans (additive, wave 5) ----------------

_NEAR_SPAN_RX = re.compile(r"\(near: ('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")\)")
_MARKER_WORD_RX = re.compile(r"battery marker word \(L10-1\) '([^']+)'")
_NEAR_WING = 25      # the scanner's own near-context wing (voice_tells.py)


def _near_repr(hit):
    """The near-context string of a hit (repr-quoted), or None."""
    m = _NEAR_SPAN_RX.search(hit)
    if not m:
        return None
    try:
        val = _ast.literal_eval(m.group(1))
        return val if isinstance(val, str) else None
    except Exception:
        return None


def _wing_len(text, pos, near):
    """The match length behind a pos_map hit, from the scanner's own
    near-context math (near = text[max(0,pos-25):end+25], both wings
    clipped at the text edges). None when the length cannot be derived."""
    try:
        left = min(_NEAR_WING, pos)
        rest = len(near) - left
        if rest > _NEAR_WING:
            cand = rest - _NEAR_WING
            if pos + cand + _NEAR_WING <= len(text) and cand >= 1:
                return cand
        cand = len(text) - pos
        return cand if cand >= 1 else None
    except Exception:
        return None


def _pattern_hit_spans(tells_mod, text):
    """{hit: (start, end)} for the pattern-register rows: one re-run of
    the compiled register, exactly the regex_hits_with_pos loop, keeping
    the match end this time."""
    out = {}
    if tells_mod is None:
        return out
    try:
        for rx, label in tells_mod.effective_rules().get("patterns") or []:
            m = rx.search(text)
            if m:
                near = text[max(0, m.start() - 25):m.end() + 25].replace("\n", " ")
                out.setdefault(f"{label} (near: {near!r})", (m.start(), m.end()))
    except Exception:
        return {}
    return out


def _rules_hit_spans(tells_mod, text):
    """{hit: (start, length)} for the voice-rules (daneel) rows: one
    re-run of the rules layer, lengths from the near-context math."""
    out = {}
    if tells_mod is None:
        return out
    try:
        for hit, pos in tells_mod.voice_rules_hits_with_pos(text):
            near = _near_repr(hit)
            length = _wing_len(text, pos, near) if near is not None else None
            if length is not None:
                out.setdefault(hit, (pos, length))
    except Exception:
        return {}
    return out


def offset_span(hit, lines, pos_map, runs, repair_mod, tells_mod,
                pat_spans, rule_spans):
    """The match span (start, length) of one ranked row, first match
    wins per the documented precedence. None = no offset field for the
    row."""
    text = draft_text_of(lines)
    try:
        if repair_mod is not None:
            if re.match(r"S[1-6] ", hit):
                span = repair_mod.resolve_s2_span(text, hit) \
                    if hit.startswith("S2 ") else repair_mod.resolve_s1_span(text, hit)
                if span is not None:
                    return (span[0], span[1] - span[0])
            m = re.search(r"battery marker word \(L10-1\) '([^']+)'", hit)
            if m:
                word = m.group(1)
                wm = re.search(r"\b%s\b" % re.escape(word), text, re.IGNORECASE)
                if wm:
                    return (wm.start(), wm.end() - wm.start())
            sec = re.search(r"aphorism budget: section '(.*)' carries", hit)
            if sec:
                for name, units in repair_mod.aphorism_sections(text):
                    if name == sec.group(1) and units:
                        return (units[0][0][0], units[-1][0][1] - units[0][0][0])
        if hit in pos_map:
            pos = pos_map[hit]
            span = pat_spans.get(hit)
            if span is not None and span[0] == pos:
                return (pos, span[1] - span[0])
            span = rule_spans.get(hit)
            if span is not None and span[0] == pos:
                return (pos, span[1])
            near = _near_repr(hit)
            length = _wing_len(text, pos, near) if near is not None else None
            if length is not None:
                return (pos, length)
        locates = locate_hit_lines(lines, hit, pos_map, runs)
        if locates:
            idx = locates[0]
            start = len("\n".join(lines[:idx])) + (1 if idx else 0)
            return (start, len(lines[idx]))
    except Exception:
        return None
    return None


# ---------------- the fit-drop component ----------------

def fit_drop(text, bands, rows, battery_mod):
    """The mean absolute z over the mapped battery rows, measured on the
    finding's paragraphs against the user's own pooled band (z units,
    the brief pair-scoring shape). None = nothing scoreable."""
    if battery_mod is None or not rows:
        return None
    try:
        acc = battery_mod.scan(text)
        vals = battery_mod.values(acc)
    except Exception:
        return None
    total, n = 0.0, 0
    for mid in rows:
        val = vals.get(mid)
        st = bands.get(mid)
        if not isinstance(st, dict):
            continue
        mean, sd = st.get("mean"), st.get("sd")
        if not (isinstance(val, (int, float))
                and not isinstance(val, bool)
                and isinstance(mean, (int, float))
                and not isinstance(mean, bool)
                and isinstance(sd, (int, float))
                and not isinstance(sd, bool) and sd > 0):
            continue
        total += abs((float(val) - float(mean)) / float(sd))
        n += 1
    return total / n if n else None


# ---------------- the report ----------------

def read_report(args, stdin):
    """The fail JSON from --report FILE or stdin, or None (anything
    unreadable, non-JSON, not an object, or not a gate fail)."""
    if args.report:
        try:
            raw = Path(args.report).expanduser().read_text(
                encoding="utf-8", errors="replace")
        except Exception:
            return None
    else:
        raw = stdin.read()
    try:
        data = json.loads(raw)
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("status") != "fail":
        return None
    if not isinstance(data.get("instruction"), str):
        return None
    return data


def contract_lines(report):
    """The report's repair contract, split for ranking:
    (rows, suppressed_hits) - rows are the unsuppressed "- " lines of
    the instruction block as (hit, gate_line) pairs in report order;
    suppressed_hits collects the distinct suppressed hit strings from
    the #169 findings rows and the " [suppressed]" tagged lines."""
    suppressed, rows = set(), []
    findings = report.get("findings")
    if isinstance(findings, list):
        for row in findings:
            if (isinstance(row, dict) and row.get("suppressed") is True
                    and isinstance(row.get("hit"), str)):
                suppressed.add(row["hit"])
    for line in report["instruction"].splitlines():
        if not line.startswith("- "):
            continue
        body = line[2:]
        if body.endswith(" [suppressed]"):
            suppressed.add(body[: -len(" [suppressed]")].split(" -> ", 1)[0])
            continue
        hit = body.split(" -> ", 1)[0] if " -> " in body else body
        rows.append((hit, line))
    return rows, suppressed


def rank(rows, lines, pos_map, runs, clf, bands, battery_mod):
    """The ordered contract: composite severity per row (tier + classifier
    delta + paragraph fit drop), descending, ties in report order."""
    draft = draft_text_of(lines)
    locates = clf is not None or (battery_mod is not None and bands is not None)
    out = []
    for hit, gate_line in rows:
        family = family_of(hit)
        tier = FAMILY_TIER.get(family)
        tier_note = None
        if tier is None:
            tier_note = ("family '%s' is not in the tier table" % family)
        line_idx = locate_hit_lines(lines, hit, pos_map, runs) \
            if locates else None
        delta = None
        delta_note = None
        if clf is not None:
            if line_idx is None:
                delta_note = "hit lines not found in the draft"
            else:
                remove = set(line_idx)
                after = draft_text_of([ln for i, ln in enumerate(lines)
                                       if i not in remove])
                delta = clf_score(clf, draft) - clf_score(clf, after)
        drop = None
        drop_note = None
        if battery_mod is not None and bands is not None:
            mapped = FAMILY_ROWS.get(family, ())
            paras = []
            if mapped and line_idx:
                located = set(line_idx)
                paras = ["\n".join(lines[i] for i in run) for run in runs
                         if any(i in located for i in run)]
            if not mapped or not paras:
                drop_note = "no scoreable battery rows"
            else:
                drop = fit_drop("\n\n".join(paras), bands, mapped,
                                battery_mod)
                if drop is None:
                    drop_note = "no scoreable battery rows"
        composite = 0.0
        if tier is not None:
            composite += W_TIER * (4 - tier)
        if delta is not None:
            composite += W_DELTA * delta
        if drop is not None:
            composite += W_DROP * drop
        out.append({"hit": hit, "gate_line": gate_line, "family": family,
                    "tier": tier, "tier_note": tier_note,
                    "delta": delta, "delta_note": delta_note,
                    "drop": drop, "drop_note": drop_note,
                    "composite": composite})
    out.sort(key=lambda r: -r["composite"])  # stable: report order on ties
    for i, row in enumerate(out):
        row["rank"] = i + 1
    return out


def _slot(value, fmt, label, note):
    if value is None:
        return "%s absent (%s)" % (label, note) if note else \
            "%s absent" % label
    shown = fmt % value
    if shown.strip("-").strip(".").strip("0") == "":
        shown = fmt % 0.0  # never print a signed zero (a tiny swing reads 0)
    return "%s %s" % (label, shown)


def render(ranked, notes, offsets=False):
    """The stdout text: the summary line, the notes, rank 1 under the
    repair-first head, the rest under the leftovers head. With offsets
    on, each located row gains one "offset START+LEN" slot (the
    additive --offsets field; the default output stays byte-identical)."""
    n = len(ranked)
    summary = ("repair contract: 1 finding ranked. "
               "Repair all ranked lines in rank order: "
               "one targeted pass, then re-gate. The rest report as "
               "leftovers." if n == 1 else
               "repair contract: %d findings ranked. "
               "Repair all ranked lines in rank order: "
               "one targeted pass, then re-gate. The rest report as "
               "leftovers." % n)
    blocks = [summary] + notes
    first = [r for r in ranked if r["rank"] == 1]
    rest = [r for r in ranked if r["rank"] != 1]
    for head, group in ((HEAD_FIRST, first), (HEAD_LEFT, rest)):
        if not group:
            continue
        chunk = [head]
        for row in group:
            slots = ["rank %d" % row["rank"]]
            if row["tier"] is not None or row["tier_note"]:
                slots.append(_slot(row["tier"], "%d", "tier",
                                   row["tier_note"]))
            if row["delta"] is not None or row["delta_note"]:
                slots.append(_slot(row["delta"], "%.3f", "classifier delta",
                                   row["delta_note"]))
            if row["drop"] is not None or row["drop_note"]:
                slots.append(_slot(row["drop"], "%.2f z", "fit drop",
                                   row["drop_note"]))
            slots.append("composite %.3f" % row["composite"])
            if offsets and row.get("offset_span"):
                slots.append("offset %d+%d" % row["offset_span"])
            chunk.append(" | ".join(slots))
            chunk.append(row["gate_line"])
        blocks.append("\n".join(chunk))
    return "\n\n".join(blocks) + "\n"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="repair_rank.py",
        description="The /voice repair-priority ranker (issue #173 wave 2, "
                    "item 4): orders the gate's repair contract by the "
                    "documented composite severity (family tier + "
                    "classifier delta + paragraph fit drop). Zero model, "
                    "zero network, zero state; stdout only.")
    parser.add_argument("--report", default=None,
                        help="the gate fail JSON (stdin when absent)")
    parser.add_argument("--draft", required=True,
                        help="the draft text the gate failed")
    parser.add_argument("--offsets", action="store_true",
                        help="additive: per ranked line, also emit the "
                             "match's offset + length in the draft")
    args = parser.parse_args(argv)

    draft_path = Path(args.draft).expanduser()
    if not draft_path.is_file():
        print("usage: --draft FILE must point to a readable draft file",
              file=sys.stderr)
        return 2
    try:
        draft = draft_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        print("usage: --draft FILE must point to a readable draft file",
              file=sys.stderr)
        return 2

    report = read_report(args, sys.stdin)
    if report is None:
        print(REPORT_UNREADABLE)
        return 3
    rows, suppressed = contract_lines(report)
    if not rows:
        print(NOTHING_RANKABLE)
        return 3

    lines = draft_lines(draft)
    runs = paragraph_runs(lines)
    clf = load_classifier()
    bands = load_bands()
    battery_mod = _load_plugin_module("repair_rank_battery",
                                      "learn/voice_battery.py")
    tells_mod = _load_plugin_module("repair_rank_tells",
                                    "hooks/voice_tells.py")
    pos_map = position_map(lines, tells_mod)

    notes = []
    if suppressed:
        k = len(suppressed)
        notes.append(NOTE_SUPPRESSED_ONE if k == 1
                     else NOTE_SUPPRESSED_MANY % k)
    if clf is None:
        notes.append(NOTE_NO_CLF)
    if bands is None:
        notes.append(NOTE_NO_BANDS)
    if battery_mod is None:
        notes.append(NOTE_NO_BATTERY)

    ranked = rank(rows, lines, pos_map, runs, clf, bands, battery_mod)
    if args.offsets:
        repair_mod = _load_plugin_module("repair_rank_repair",
                                         "hooks/repair.py")
        pat_spans = _pattern_hit_spans(tells_mod, draft)
        rule_spans = _rules_hit_spans(tells_mod, draft)
        for row in ranked:
            row["offset_span"] = offset_span(row["hit"], lines, pos_map,
                                             runs, repair_mod, tells_mod,
                                             pat_spans, rule_spans)
    sys.stdout.write(render(ranked, notes, offsets=args.offsets))
    return 0


if __name__ == "__main__":
    sys.exit(main())
