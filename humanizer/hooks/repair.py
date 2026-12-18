#!/usr/bin/env python3
"""repair.py: the deterministic mechanical repair pass for the /voice flow
(wave 5). Mechanical fixes first, the model only for residuals.

When the delivery gate fails, the /voice flow runs this script once on the
gate's fail JSON plus the draft text BEFORE any model pass. The named
families split two ways, and the split is the point:

  mechanical (this script, zero inference)
    S1 long sentences (the STE S1 rule, hooks/gate.py:127): split at an
      existing punctuation boundary only - em-dash, semicolon, colon, or
      a comma directly before a coordinating conjunction
      (and/but/so/or/yet/nor). Candidates rank most-balanced-halves
      first, leftmost wins ties; every fragment must land at 20 words or
      fewer; over-long fragments recurse on their own boundaries. The
      boundary maps to a period (em-dash, semicolon, and colon each
      become ". "; the conjunction-comma becomes ". " and the kept
      conjunction opens the second fragment, capitalized like any second
      fragment's first word). Nothing drops; no word is invented.
      Digit-adjacent punctuation never splits (10:30, 5-10 are numeral
      joins, not clause boundaries).
    S2 long paragraphs (the STE S2 rule, hooks/gate.py:128, in the
      fast-core unit law: a unit is a sentence; a heading line or a
      list-item line is ONE unit and is never split): insert paragraph
      breaks at the unit boundaries that best balance the unit counts
      (leftmost wins ties) until every paragraph holds 3 units or fewer.
    battery marker words (GATE_MARKERS, learn/voice_battery_core.py:46):
      delete every whole-word occurrence of the named marker whose
      sentence stays grammatical without it - the quick mechanical check
      is that the occurrence is not its sentence's only verb-form token
      and the containing line is not a heading. No synonym is invented
      (no-invented-terms law).
    humanizer 35 aphorism budget (learn/voice_battery_core.py:327): from
      the over-budget section (or, for the piece-total line, from the
      end of the piece, sections walked in reverse), delete whole
      kicker-shape sentences from the END until the named budget holds;
      a kicker that contains protected material is skipped and left for
      the model. The budget numbers come from the line itself, so a
      learned budget override governs here too.

  model-residual (this script never touches them; the flow hands the
  named lines to the model after the mechanical pass)
    S3 passive voice and S5 -ing chains: the shipped rules read
      "rewrite active" (hooks/gate.py:129) and "convert to main verbs"
      (hooks/gate.py:131); both need actor naming or morphological
      inversion, which no byte-safe closed-form edit delivers.
      Passive-voice lines are the same S3 family. The char-count
      families (em-dash, en-dash, "--", "?", "!", ";", ":", "(", "...")
      are voice calls. S4, S6, and every pattern-register, daneel, and
      humanizer 11 line stay model work this wave. The PR body carries
      the family-coverage table with measured counts from the frozen
      re-run scans.

Safety laws this script enforces on every candidate edit:

  INTERNAL RE-CHECK LAW: for each candidate edit set the script re-runs
  the mechanical counters (hooks/gate.py ste_hits, the fast core, and
  the aphorism budget) on the projected text and rejects any candidate
  that would create or net-increase ANY mechanical-family hit against
  the original draft - an S1 split that pushes a paragraph past 3 units,
  a split that leaves two passive constructions where the gate's
  per-sentence rule counted one, a split fragment that mints a fresh
  kicker shape. No edit may net-increase any family count; no candidate
  survives, the line reports model-residual. The re-check reads the
  embedded budget constants (a learned budget override moves the named
  line's law above, never the re-check's baseline).

  PROTECTED-SPANS LAW: no mechanical law deletes or rewrites through
  protected material (numbers, quantities, links, bold spans, code spans
  and fenced code blocks, headings, citations). The shapes and their
  scan order are preserve.py's own (the compiled RE_* constants load
  from hooks/preserve.py, one source of truth); preserve.py stays the
  external guard in the flow, this law is the internal second lock.

Protocol position (the shipped flow): gate fail -> repair.py (this
pass) -> re-scan -> only the residual named lines go to the model under
the repair-all-named law -> the model returns phrase replacements ->
hooks/apply_replacements.py splices them byte-exactly -> preserve.py
guards the result. The mechanical fix pass is not a revision; the
revision cap counts model passes only (issue #164).

Usage:
  python -I repair.py --report <fail.json> --draft <draft.txt> [--out <path>]

  --report  the gate fail JSON (status "fail"; the "- " lines of its
            instruction block are the named lines). Required.
  --draft   the draft text the gate failed. Required.
  --out     where the repaired copy lands. Default: in place, over the
            draft (keeping a pre-repair copy is the caller's job; the
            flow keeps one before every pass, same as today).

Output (stdout, plain lines, deterministic, no timestamps):
  repair: "<draft>" (N named lines)
  fixed <n> mechanically; <c> cleared by an earlier edit; <r> left for the model
  - fixed: <the gate's own instruction line, verbatim>
  - cleared: <...>    (an earlier mechanical edit this pass resolved it)
  - residual: <...>   (model work: no safe mechanical law, or none applied)
  - suppressed: <...> (suppressed lines never repair)
  wrote: "<out path>"
Each gate line prints under exactly one head. With no edit applied the
script still writes the draft unchanged (byte-identical) and lists every
named line as residual.

Exit codes: 0 = at least one mechanical fix applied; 3 = zero mechanical
fixes available for every named line (all model-residual), or no named
lines; 2 = usage or input error (missing/unreadable files, a report that
is not a gate fail JSON, an unwritable --out).

Byte discipline: the draft is read and written with newline="" (EOL
preserved byte-for-byte) and encoding utf-8 (errors="replace"; an
undecodable byte becomes U+FFFD on read, the same convention as every
hook in this plugin). Same input bytes give the same output bytes: the
script is deterministic, keeps no state, touches nothing but the
draft/--out file, spends zero model tokens, and never runs the gate
(the gate module loads read-only for its counters, exactly the way the
gate itself loads voice_tells).

Fail-closed posture: when the detector layers (gate.py counters,
voice_battery_core, preserve.py shapes) cannot load, NO edit is applied
- every named line reports residual and the exit is 3 - because the
re-check law cannot run. A safety re-check fails closed; delivery never
depends on this script.

Stdlib only (argparse, importlib.util, json, os, re, sys, pathlib).
"""
import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))          # <plugin>/hooks/

MAX_S1_WORDS = 20            # the STE S1 rule (gate.py S1_MAX_WORDS)
MAX_S2_UNITS = 3             # the STE S2 rule (gate.py S2_MAX_SENT)

# The U+2014 em-dash, spelled indirectly so this module's own strings stay
# clean of the character the register bans in shipped output.
EM_DASH = chr(0x2014)

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
HEADING_LINE = re.compile(r"^#{1,6}\s+")
ITEM_LINE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
WORD_RE = re.compile(r"[A-Za-z0-9']+")


def _load(rel_name, uniq, sub=""):
    """One plugin module by explicit path (the house importlib pattern,
    the shape gate.py uses for voice_tells and voice_battery_core). None
    on any load trouble (the caller fails closed)."""
    path = os.path.join(HERE, sub, rel_name)
    if not os.path.isfile(path):
        return None
    try:
        spec = importlib.util.spec_from_file_location(uniq, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


GATE = _load("gate.py", "voice_repair_gate")
CORE = _load("voice_battery_core.py", "voice_repair_core",
             sub=os.path.join("..", "learn"))
PRESERVE = _load("preserve.py", "voice_repair_preserve")

LAYERS_OK = GATE is not None and CORE is not None and PRESERVE is not None


# ---------------- text io (EOL-preserving, utf-8) ----------------

def read_text(path):
    with Path(path).open("r", encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def write_text(path, text):
    with Path(path).open("w", encoding="utf-8", errors="replace", newline="") as f:
        f.write(text)


# ---------------- counters (the internal re-check law) ----------------

def ste_family_counts(text):
    """Per-STE-family hit counts (S1..S6) from the gate's own scanner."""
    counts = {}
    for hit in GATE.ste_hits(text):
        fam = hit.split(" ", 1)[0]
        counts[fam] = counts.get(fam, 0) + 1
    return counts


def counters(text):
    """The full mechanical-counter snapshot: STE family counts, fast-core
    families (long sentences, long paragraphs, passive, marker words, the
    counted characters), and the aphorism budget lines. Every comparison
    the re-check law makes reads this snapshot."""
    fc = CORE.fast_core(text)
    aph = CORE.aphorism_budget_hits(text)
    return {
        "ste": ste_family_counts(text),
        "long_sentences": fc["long_sentences"],
        "long_paragraphs": fc["long_paragraphs"],
        "passive_sentences": fc["passive_sentences"],
        "marker_counts": fc["marker_counts"],
        "chars": fc["chars"],
        "aph_lines": aph,
    }


_H35_SEC_COUNT_RX = re.compile(r"section '(.*)' carries (\d+) kicker shapes")
_H35_PIECE_COUNT_RX = re.compile(r"the piece carries (\d+) kicker shapes")


def aph_signature(lines):
    """The budget-line snapshot in count form: how many section lines and
    piece lines fire, the named piece total, and the highest named count
    per section name. The comparison works in counts, never in line
    text: a budget line whose count drops is a DIFFERENT string (3
    kickers to 2), and the re-check law must read that as progress, not
    as a new hit."""
    sec_lines = 0
    piece_lines = 0
    piece_total = 0
    sec_max = {}
    for line in lines:
        mp = _H35_PIECE_COUNT_RX.search(line)
        if mp:
            piece_lines += 1
            piece_total = max(piece_total, int(mp.group(1)))
            continue
        ms = _H35_SEC_COUNT_RX.search(line)
        if ms:
            sec_lines += 1
            name = ms.group(1)
            n = int(ms.group(2))
            if n > sec_max.get(name, 0):
                sec_max[name] = n
    return {"sec_lines": sec_lines, "piece_lines": piece_lines,
            "piece_total": piece_total, "sec_max": sec_max}


def counters_ok(base, proj):
    """The re-check law: no mechanical-family count may rise against the
    original draft snapshot."""
    for fam, n in proj["ste"].items():
        if n > base["ste"].get(fam, 0):
            return False
    for key in ("long_sentences", "long_paragraphs", "passive_sentences"):
        if proj[key] > base[key]:
            return False
    for w, n in proj["marker_counts"].items():
        if n > base["marker_counts"].get(w, 0):
            return False
    for c, n in proj["chars"].items():
        if n > base["chars"].get(c, 0):
            return False
    bs = aph_signature(base["aph_lines"])
    ps = aph_signature(proj["aph_lines"])
    if ps["sec_lines"] > bs["sec_lines"] or ps["piece_lines"] > bs["piece_lines"]:
        return False
    if ps["piece_total"] > bs["piece_total"]:
        return False
    for name, n in ps["sec_max"].items():
        if n > bs["sec_max"].get(name, 0):
            return False
    return True


# ---------------- edits (spans on the original draft) ----------------

class EditSet:
    """Accepted candidate edits as (start, end, replacement) spans on the
    original draft text, non-overlapping by construction, applied
    right-to-left."""

    def __init__(self, original):
        self.original = original
        self.edits = []

    def fits(self, start, end):
        """The span overlaps no accepted edit (a shared edge is fine)."""
        for s, e, _r in self.edits:
            if start < e and end > s:
                return False
        return True

    def add(self, start, end, replacement):
        if not self.fits(start, end):
            return False
        self.edits.append((start, end, replacement))
        return True

    def rebuild(self):
        """The projected text: accepted edits applied right-to-left."""
        out = self.original
        for s, e, r in sorted(self.edits, key=lambda t: t[0], reverse=True):
            out = out[:s] + r + out[e:]
        return out

    def map_offset(self, offset):
        """Where an original offset sits after the accepted edits (used to
        re-derive a named line's target on the projected text). An offset
        inside an accepted span has no image: None."""
        delta = 0
        for s, e, r in sorted(self.edits, key=lambda t: t[0]):
            if offset >= e:
                delta += len(r) - (e - s)
            elif offset >= s:
                return None
        return offset + delta


# ---------------- protected spans (preserve.py shapes) ----------------

def protected_spans(text):
    """The protected-material spans of one text state: preserve.py's own
    shapes and scan order (fenced blocks first, then code spans, links,
    both citation shapes removed from the work text, bold spans and
    heading lines kept whole, quantities before bare numbers). Every
    blank replaces text with same-length spaces, so work-text offsets
    are original offsets throughout."""
    spans = []

    def scan(rx, keep):
        out = []
        last = 0
        for m in rx.finditer(work[0]):
            out.append(work[0][last:m.start()])
            if keep:
                out.append(work[0][m.start():m.end()])
            else:
                out.append(" " * (m.end() - m.start()))
            spans.append((m.start(), m.end()))
            last = m.end()
        out.append(work[0][last:])
        work[0] = "".join(out)

    work = [text]
    scan(PRESERVE.RE_FENCE, False)
    scan(PRESERVE.RE_CODE, False)
    scan(PRESERVE.RE_LINK, False)
    scan(PRESERVE.RE_CIT_BRACKET, False)
    scan(PRESERVE.RE_CIT_PAREN, False)
    scan(PRESERVE.RE_BOLD, True)
    scan(PRESERVE.RE_HEADING, True)
    scan(PRESERVE.RE_QTY, False)
    scan(PRESERVE.RE_NUMBER, False)
    return spans


def spans_hit(spans, start, end):
    """True when [start, end) intersects any protected span."""
    for s, e in spans:
        if start < e and end > s:
            return True
    return False


# ---------------- paragraph / sentence enumeration ----------------
# Two mirrors of hooks/gate.py ste_hits(), both span-tracking:
#   paragraph_runs + gate_sentences resolve the gate's own (para N,
#   sent M) tags - every line's sentence chunks count, heading and item
#   lines included (the gate scans their text for S1/S3/S5);
#   paragraph_units is the fast-core unit view for the S2 law - a
#   heading or item line is ONE unit, prose lines split into sentences.
# Paragraphs are maximal blank-line runs, the gate's own split.

def paragraph_runs(text):
    """[(start, end)] of the maximal non-blank-line runs."""
    runs = []
    start = None
    stop = None
    i = 0
    n = len(text)
    while i < n:
        nl = text.find("\n", i)
        line_end = n if nl < 0 else nl
        if text[i:line_end].strip():
            if start is None:
                start = i
            stop = line_end
        elif start is not None:
            runs.append((start, stop))
            start = None
        if nl < 0:
            break
        i = nl + 1
    if start is not None:
        runs.append((start, stop))
    return runs


def sentence_spans(line, line_start):
    """The sentence spans of one line, split on the shared SENT_SPLIT
    shape (a separator match bounds each sentence); whitespace-only
    chunks sit out, exactly as the gate's split does."""
    out = []
    pos = 0
    seps = [m for m in SENT_SPLIT.finditer(line)]
    bounds = []
    for m in seps:
        bounds.append((pos, m.start()))
        pos = m.end()
    bounds.append((pos, len(line)))
    for s, e in bounds:
        if line[s:e].strip():
            out.append((line_start + s, line_start + e))
    return out


def gate_sentences(text, start, end):
    """The gate's own sentence enumeration of one paragraph run with
    spans and kinds (heading / item / sentence): every line's chunks
    count, in line order, the way ste_hits builds its sent list."""
    out = []
    i = start
    while i <= end:
        nl = text.find("\n", i, end + 1)
        line_end = end + 1 if nl < 0 else nl
        if i < line_end:
            line = text[i:line_end]
            if line.strip():
                kind = ("heading" if HEADING_LINE.match(line)
                        else "item" if ITEM_LINE.match(line) else "sentence")
                for s, e in sentence_spans(line, i):
                    out.append((s, e, kind))
        if nl < 0:
            break
        i = nl + 1
    return out


def paragraph_units(text, start, end):
    """The fast-core units of one paragraph run: a heading line or a
    list-item line is ONE unit; a prose line splits into sentence units.
    Returns [(ustart, uend)] in text order."""
    out = []
    i = start
    while i <= end:
        nl = text.find("\n", i, end + 1)
        line_end = end + 1 if nl < 0 else nl
        if i < line_end:
            line = text[i:line_end]
            if line.strip():
                if HEADING_LINE.match(line) or ITEM_LINE.match(line):
                    out.append((i, line_end))
                else:
                    out.extend(sentence_spans(line, i))
        if nl < 0:
            break
        i = nl + 1
    return out


def line_of_pos(text, pos):
    """The full line holding `pos`, with its span."""
    ls = text.rfind("\n", 0, pos) + 1
    le = text.find("\n", pos)
    if le < 0:
        le = len(text)
    return ls, le


def is_heading_line(text, pos):
    ls, le = line_of_pos(text, pos)
    return bool(HEADING_LINE.match(text[ls:le]))


# ---------------- word helpers ----------------

def _wc(text):
    """Word count with the shared tokenizer shape ([A-Za-z0-9']+)."""
    return len(WORD_RE.findall(text))


# ---------------- the S1 split law ----------------

_S1_CONJ_RX = re.compile(r",[ \t]+(and|but|so|or|yet|nor)[ \t]+")


def s1_boundaries(sent):
    """The candidate split boundaries of one sentence, each as
    (pos, kind): em-dash, semicolon, colon (semicolon and colon must sit
    before whitespace), and a comma directly before a coordinating
    conjunction. Digit-adjacent punctuation never splits: the boundary
    must be a clause boundary, not a numeral join (10:30, 5-10)."""
    out = []
    for m in re.finditer(re.escape(EM_DASH), sent):
        p = m.start()
        before = sent[p - 1] if p > 0 else ""
        after = sent[p + 1] if p + 1 < len(sent) else ""
        if before.isdigit() or after.isdigit():
            continue
        out.append((p, "dash"))
    for m in re.finditer(r";[ \t]", sent):
        out.append((m.start(), "semi"))
    for m in re.finditer(r":[ \t]", sent):
        p = m.start()
        after = sent[m.end()] if m.end() < len(sent) else ""
        if (p > 0 and sent[p - 1].isdigit()) or after.isdigit():
            continue
        out.append((p, "colon"))
    for m in _S1_CONJ_RX.finditer(sent):
        out.append((m.start(), "conj"))
    return out


def s1_protected_fragments(text, start, end, protect):
    """The S1 split under the law with the protected-spans law enforced
    at every boundary: pick the most-balanced boundary (leftmost wins
    ties), split, recurse on any fragment still over 20 words; a
    boundary whose recursion dead-ends falls to the next candidate; a
    boundary whose replaced bytes touch protected material dies with the
    candidate; none left, None (the line stays model-residual). Every
    fragment lands at 20 words or fewer; the boundary maps to a period;
    the second fragment's first word capitalizes."""
    def rec(off, frag):
        if _wc(frag) <= MAX_S1_WORDS:
            return [frag]
        bounds = s1_boundaries(frag)
        bounds.sort(key=lambda b: (abs(_wc(frag[:b[0]]) - _wc(frag[b[0]:])), b[0]))
        for b in bounds:
            pos = b[0]
            right_raw_full = frag[pos + 1:]
            left_core = frag[:pos].rstrip()
            right_raw = right_raw_full.lstrip()
            if not _wc(left_core) or not _wc(right_raw):
                continue
            right_off = off + pos + 1 + (len(right_raw_full) - len(right_raw))
            cap_idx = None
            for i, ch in enumerate(right_raw):
                if ch.isalpha():
                    cap_idx = i
                    break
            replaced_end = right_off if cap_idx is None else right_off + cap_idx + 1
            if spans_hit(protect, off + pos, replaced_end):
                continue
            left_pieces = rec(off, frag[:pos])
            if left_pieces is None:
                continue
            right_pieces = rec(right_off, right_raw)
            if right_pieces is None:
                continue
            left_pieces[-1] = left_pieces[-1].rstrip() + "."
            first = right_pieces[0]
            for i, ch in enumerate(first):
                if ch.isalpha():
                    right_pieces[0] = first[:i] + ch.upper() + first[i + 1:]
                    break
            return left_pieces + right_pieces
        return None

    return rec(start, text[start:end])


def s1_join(fragments):
    return " ".join(fragments)


def _only_punct_delta(before, after):
    """True when after == before with only the split punctuation swapped
    for periods and casing adjusted at fragment starts (the S1 law's
    allowed delta: no word added, none dropped)."""
    bw = [w.lower() for w in WORD_RE.findall(before)]
    aw = [w.lower() for w in WORD_RE.findall(after)]
    return bw == aw


# ---------------- the h35 kicker law ----------------

def aphorism_sections(text):
    """The aphorism sections with sentence spans, mirroring
    learn/voice_battery_core.py _aph_units (headings name sections; a
    heading line or list item stays out of the sentence units) so the
    shape detector (CORE.aphorism_shapes) reads the same sentences the
    gate's budget check reads. Returns [(name, [(span, sent)])]."""
    sections = []
    name = "(opening)"
    units = []
    i = 0
    n = len(text)
    while i <= n:
        nl = text.find("\n", i, n + 1)
        line_end = n + 1 if nl < 0 else nl
        if i < line_end:
            line = text[i:line_end]
            stripped = line.strip()
            if stripped:
                if CORE._APH_HEAD.match(stripped):
                    if units:
                        sections.append((name, units))
                    name = re.sub(r"^#{1,6}\s+", "", stripped)[:40]
                    units = []
                elif not CORE._APH_ITEM.match(stripped):
                    for s, e in sentence_spans(line, i):
                        units.append(((s, e), text[s:e]))
        if nl < 0:
            break
        i = nl + 1
    if units or not sections:
        sections.append((name, units))
    return sections


def kickers_of(units):
    """[(span, sent)] of the kicker-shape sentences, detector = the
    battery's own aphorism_shapes."""
    shapes = CORE.aphorism_shapes([s for _sp, s in units])
    return [units[i] for i, _shape in shapes]


def delete_end(text, start, end):
    """The exclusive end of one whole-sentence deletion: the sentence plus
    one adjacent trailing space when one exists, else one preceding
    space."""
    if end < len(text) and text[end] == " ":
        return end + 1
    if start > 0 and text[start - 1] in " \t":
        return end
    return end


def _walk_end_deletions(text, scope, protect, budget):
    """The shared end-walk: whole kicker sentences from the END of the
    scope until the budget holds, counting only real deletions against
    the budget; a kicker carrying protected material is skipped and left
    for the model (it never counts toward the budget)."""
    edits = []
    excess = len(scope) - budget
    deleted = 0
    for span, _sent in reversed(scope):
        if deleted >= excess:
            break
        s, e = span
        end2 = delete_end(text, s, e)
        if spans_hit(protect, s, end2):
            continue
        edits.append((s, end2, ""))
        deleted += 1
    return edits


def h35_section_edits(text, protect, name, budget):
    """Deletions for one over-budget NAMED section: whole kicker-shape
    sentences from the END of the section until the budget holds; a
    kicker carrying protected material is skipped and left for the
    model. Every same-named section processed on its own count (a name
    can repeat)."""
    edits = []
    for sname, units in aphorism_sections(text):
        if sname != name:
            continue
        kept = kickers_of(units)
        if len(kept) > budget:
            edits.extend(_walk_end_deletions(text, kept, protect, budget))
    return edits


def h35_piece_edits(text, protect, budget):
    """Deletions for the piece-total line: whole kicker-shape sentences
    from the END of the piece (sections walked in reverse, each section
    from its own end) until the piece total holds the budget."""
    scope = []
    for _name, units in aphorism_sections(text):
        scope.extend(kickers_of(units))
    return _walk_end_deletions(text, scope, protect, budget)


# ---------------- verb-form check (battery-marker grammar law) ----------------

def verb_tokens(sentence):
    """The verb-form tokens of one sentence under the quick mechanical
    check: the battery's closed verb frames (VERB_FRAMES + _FRAG_AUX)
    plus -ed / -ing forms, with the gate's noun -ing block list
    (gate.py S5_NON_PARTICIPLES) sitting out."""
    frames = set(CORE.VERB_FRAMES) | set(CORE._FRAG_AUX)
    nouns = GATE.S5_NON_PARTICIPLES
    out = []
    for w in WORD_RE.findall(sentence):
        wl = w.lower()
        if wl in frames or wl.endswith("ed") or (wl.endswith("ing") and wl not in nouns):
            out.append(wl)
    return out


def marker_edit_ok(text, start, end):
    """The grammar law for one marker occurrence: the containing line is
    not a heading, and the occurrence is not its sentence's only
    verb-form token."""
    if is_heading_line(text, start):
        return False
    ls, le = line_of_pos(text, start)
    sentence = text[ls:le]
    for s, e in sentence_spans(text[ls:le], ls):
        if s <= start < e:
            sentence = text[s:e]
            break
    verbs = verb_tokens(sentence)
    word = text[start:end].lower()
    return verbs.count(word) < len(verbs)


# ---------------- the named-line contract ----------------

def contract_lines(report):
    """The named lines of the fail JSON's instruction block:
    [(hit, gate_line, suppressed)] in report order. The same contract
    repair_rank.py ranks."""
    rows = []
    for line in report["instruction"].splitlines():
        if not line.startswith("- "):
            continue
        body = line[2:]
        if body.endswith(" [suppressed]"):
            hit = body[: -len(" [suppressed]")].split(" -> ", 1)[0]
            rows.append((hit, line, True))
            continue
        hit = body.split(" -> ", 1)[0] if " -> " in body else body
        rows.append((hit, line, False))
    return rows


_PARA_SENT_RX = re.compile(r"\(para (\d+), sent (\d+) near:")
_PARA_RX = re.compile(r"\(para (\d+) near:")
_MARKER_RX = re.compile(r"battery marker word \(L10-1\) '([^']+)'")
_H35_SECTION_RX = re.compile(
    r"aphorism budget: section '(.*)' carries \d+ kicker shapes "
    r"\(budget: at most (\d+) per section\)")
_H35_PIECE_RX = re.compile(
    r"aphorism budget: the piece carries \d+ kicker shapes "
    r"\(budget: at most (\d+) per piece\)")


def resolve_s1_span(text, hit):
    """The over-long sentence's span and kind from the (para N, sent M)
    tag, resolved with the gate's own enumeration, or None."""
    m = _PARA_SENT_RX.search(hit)
    if not m:
        return None
    pi, si = int(m.group(1)), int(m.group(2))
    runs = paragraph_runs(text)
    if not (1 <= pi <= len(runs)):
        return None
    start, end = runs[pi - 1]
    sents = gate_sentences(text, start, end)
    if not (1 <= si <= len(sents)):
        return None
    s, e, kind = sents[si - 1]
    return (s, e, kind)


def resolve_s2_span(text, hit):
    """The over-long paragraph's run span from the (para N) tag, or None."""
    m = _PARA_RX.search(hit)
    if not m:
        return None
    pi = int(m.group(1))
    runs = paragraph_runs(text)
    if not (1 <= pi <= len(runs)):
        return None
    return runs[pi - 1]


# ---------------- the S2 paragraph-break law ----------------

def s2_breaks(units, lo, hi):
    """Break decision for units[lo:hi]: the gap indexes (relative to lo)
    that split the range into groups of MAX_S2_UNITS or fewer, best
    balance first with leftmost ties, recursing on over-long sides, or
    None."""
    count = hi - lo
    if count <= MAX_S2_UNITS:
        return []
    gaps = []
    for k in range(count - 1):
        gaps.append((abs((k + 1) - (count - k - 1)), k))
    gaps.sort()
    for _bal, k in gaps:
        left = s2_breaks(units, lo, lo + k + 1)
        right = s2_breaks(units, lo + k + 1, hi)
        if left is not None and right is not None:
            return [k] + [g + lo for g in left] + [g + k + 1 for g in right]
    return None


def s2_gap_edits(text, protect, run_span):
    """The paragraph-break edits for one over-long run: at every chosen
    unit gap the inter-unit whitespace becomes one blank line. Headings
    and items never split (they are whole units); an insertion whose
    point or gap touches protected material kills the candidate set."""
    start, end = run_span
    units = paragraph_units(text, start, end)
    if len(units) <= MAX_S2_UNITS:
        return None
    breaks = s2_breaks(units, 0, len(units))
    if not breaks:
        return None
    edits = []
    for k in breaks:
        u_end = units[k][1]
        nxt = units[k + 1][0]
        if not text[u_end:nxt].strip():
            if spans_hit(protect, u_end, nxt):
                return None
            edits.append((u_end, nxt, "\n\n"))
        else:
            return None
    return edits


# ---------------- marker deletions ----------------

def marker_edits(text, protect, word):
    """The battery-marker deletion set: every whole-word occurrence whose
    grammar check and protected-span check hold; the word span plus one
    adjacent space goes (the following space when one exists, else the
    preceding one)."""
    edits = []
    rx = re.compile(r"\b%s\b" % re.escape(word), re.IGNORECASE)
    for m in rx.finditer(text):
        s, e = m.start(), m.end()
        if spans_hit(protect, s, e):
            continue
        if not marker_edit_ok(text, s, e):
            continue
        if e < len(text) and text[e] == " ":
            span = (s, e + 1)
        elif s > 0 and text[s - 1] in " \t":
            span = (s - 1, e)
        else:
            span = (s, e)
        if spans_hit(protect, span[0], span[1]):
            continue
        edits.append((span[0], span[1], ""))
    return edits


# ---------------- the per-line engine ----------------

def try_line(hit, edits, base, original):
    """One named line through its family law. Returns fixed / cleared /
    residual. Every accepted candidate passes the protected-span law and
    the re-check law against the original counters."""
    protect = protected_spans(original)

    def accept(cands):
        """Try one candidate set under both safety laws; True when
        accepted (the edits land in `edits`). An empty candidate set is
        never a fix: no edit, no acceptance."""
        if not cands:
            return False
        test = EditSet(original)
        test.edits = list(edits.edits)
        for c in cands:
            if not test.add(*c):
                return False
        if not counters_ok(base, counters(test.rebuild())):
            return False
        edits.edits = test.edits
        return True

    # The families with a mechanical law this wave:
    is_s1 = hit.startswith("S1 ")
    is_s2 = hit.startswith("S2 ")
    is_marker = hit.startswith("battery marker")
    is_h35 = hit.startswith("humanizer 35")
    if not (is_s1 or is_s2 or is_marker or is_h35):
        return "residual"

    if is_s1:
        span = resolve_s1_span(original, hit)
        if span is None:
            return "residual"
        if span[2] != "sentence":
            return "residual"          # heading/item text: protected or unit law
        m0 = edits.map_offset(span[0])
        m1 = edits.map_offset(span[1])
        proj = edits.rebuild()
        if m0 is not None and m1 is not None and m1 <= len(proj) \
                and _wc(proj[m0:m1]) <= MAX_S1_WORDS:
            return "cleared"
        sent = original[span[0]:span[1]]
        pieces = s1_protected_fragments(original, span[0], span[1], protect)
        if pieces is None:
            return "residual"
        joined = s1_join(pieces)
        if joined == sent or not _only_punct_delta(sent, joined):
            return "residual"
        if accept([(span[0], span[1], joined)]):
            return "fixed"
        return "residual"

    if is_s2:
        run_span = resolve_s2_span(original, hit)
        if run_span is None:
            return "residual"
        m0 = edits.map_offset(run_span[0])
        m1 = edits.map_offset(run_span[1])
        proj = edits.rebuild()
        if m0 is not None and m1 is not None and m1 <= len(proj) \
                and len(paragraph_units(proj, m0, m1)) <= MAX_S2_UNITS:
            return "cleared"
        cands = s2_gap_edits(original, protect, run_span)
        if not cands:
            return "residual"
        if accept(cands):
            return "fixed"
        return "residual"

    m = _MARKER_RX.search(hit)
    if m:
        word = m.group(1)
        rx = re.compile(r"\b%s\b" % re.escape(word), re.IGNORECASE)
        if not rx.search(edits.rebuild()):
            return "cleared"
        cands = marker_edits(original, protect, word)
        if accept(cands):
            return "fixed"
        return "residual"

    # humanizer 35: section line first, then the piece-total line.
    sec = _H35_SECTION_RX.search(hit)
    pie = _H35_PIECE_RX.search(hit)
    if not (sec or pie):
        return "residual"   # an unmatchable marker/h35 shape: fail closed
    proj = edits.rebuild()
    if sec:
        name, budget = sec.group(1), int(sec.group(2))
        over = any(sname == name and len(kickers_of(units)) > budget
                   for sname, units in aphorism_sections(proj))
        if not over:
            return "cleared"
        cands = h35_section_edits(original, protect, name, budget)
    else:
        budget = int(pie.group(1))
        total = sum(len(kickers_of(units))
                    for _n, units in aphorism_sections(proj))
        if total <= budget:
            return "cleared"
        cands = h35_piece_edits(original, protect, budget)
    if accept(cands):
        return "fixed"
    return "residual"


def process(report, draft):
    """The whole pass: parse the contract, run each named line through its
    family law, return (final_text, outcomes). outcomes is
    [(tag, index, gate_line)] with tag in fixed / cleared / residual /
    suppressed."""
    rows = contract_lines(report)
    base = counters(draft) if LAYERS_OK else None
    edits = EditSet(draft)
    outcomes = []
    for idx, (hit, gate_line, suppressed) in enumerate(rows):
        if suppressed or not LAYERS_OK:
            outcomes.append(("suppressed" if suppressed else "residual",
                             idx, gate_line))
            continue
        outcomes.append((try_line(hit, edits, base, draft), idx, gate_line))
    final = edits.rebuild() if edits.edits else draft
    return final, outcomes


# ---------------- cli ----------------

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="repair.py",
        description="The deterministic mechanical repair pass: clears the "
                    "mechanical families of the gate's named lines with "
                    "zero inference; the residuals go to the model.")
    parser.add_argument("--report", required=True, help="the gate fail JSON")
    parser.add_argument("--draft", required=True,
                        help="the draft text the gate failed")
    parser.add_argument("--out", default=None,
                        help="output path (default: in place over the draft)")
    args = parser.parse_args(argv)

    try:
        raw = Path(args.report).expanduser().read_text(
            encoding="utf-8", errors="replace")
        report = json.loads(raw)
    except Exception:
        print("usage: --report FILE must be a readable gate fail JSON",
              file=sys.stderr)
        return 2
    if not isinstance(report, dict) or report.get("status") != "fail" \
            or not isinstance(report.get("instruction"), str):
        print("usage: --report FILE must be a gate fail JSON "
              '(status "fail" with an instruction block)', file=sys.stderr)
        return 2
    draft_path = Path(args.draft).expanduser()
    if not draft_path.is_file():
        print("usage: --draft FILE must point to a readable draft file",
              file=sys.stderr)
        return 2
    try:
        draft = read_text(str(draft_path))
    except Exception:
        print("usage: --draft FILE must point to a readable draft file",
              file=sys.stderr)
        return 2
    out_path = Path(args.out).expanduser() if args.out else draft_path
    if not out_path.parent.is_dir():
        print("usage: --out FILE must land in an existing directory",
              file=sys.stderr)
        return 2

    if not LAYERS_OK:
        print("repair: detector layers unavailable; no mechanical edit "
              "applied (fail-closed)", file=sys.stderr)

    final, outcomes = process(report, draft)
    try:
        write_text(str(out_path), final)
    except Exception:
        print("usage: cannot write %s" % out_path, file=sys.stderr)
        return 2

    n_fixed = sum(1 for t, _i, _l in outcomes if t == "fixed")
    n_cleared = sum(1 for t, _i, _l in outcomes if t == "cleared")
    print('repair: "%s" (%d named lines)' % (str(draft_path), len(outcomes)))
    print("fixed %d mechanically; %d cleared by an earlier edit; "
          "%d left for the model" % (n_fixed, n_cleared,
                                     len(outcomes) - n_fixed - n_cleared))
    order = {"fixed": 0, "cleared": 1, "residual": 2, "suppressed": 3}
    for tag, _i, line in sorted(outcomes, key=lambda t: (order[t[0]], t[1])):
        print("- %s: %s" % (tag, line))
    print('wrote: "%s"' % out_path)
    return 0 if n_fixed else 3


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass
    sys.exit(main())
