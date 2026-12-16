#!/usr/bin/env python3
"""voice_battery_core.py: the gate-path fast core of the measurement battery.

hooks/gate.py lazy-imports THIS module, never the full battery: the full
module builds the closed lists of all 79 measures and its import cost sits
outside the gate's latency budget (D6a). This file holds only what the fast
core needs, so a cold import stays near the 3 ms bar:

- the shared tokenizer constants (byte-identical to build_voice_profile.py,
  which stays the single source of truth; a sync pin lives in
  tests/humanizer/test_voice_battery.py),
- the marker words of L10-1 (Reinhart et al. 2024, Table 1; "tapestry" stays
  out: the pattern register already bans it, and two families must not name
  the same word in one repair contract),
- fast_core(): one shared pass over token loop, sentence block, paragraph
  block, and character counts (no diversity index, no profile distance).

Wave H-C (2026-11-27) adds the three detection-method signal functions of
the method menu, next to the fast core: chunk_content_sets() (method A1,
the content-word side of the chunk-pair divergence for family 11),
aphorism_shapes() + aphorism_budget_hits() (method B4, the mechanical
enforcement of the skill's own kicker budget for family 35), and
compression_profile() (method B2, advisory). Detector thresholds and
bands are never constants here: they load from the learned-state chain
at scan time (issue #5 data contract; absent state = advisory only).

Wave 6 (athena ruling 2026-12-07, R-V1 + R-F1, APPROVE WITH CONDITIONS)
adds the two per-paragraph advisory stylometry rows: word_variety_lines()
(the MATTR-50 floor row) and function_rate_lines() (the stop-list share
ceiling row). LEARNED-BANDS-ONLY (AM-17): an absent or invalid band
suppresses the row entirely; there are no embedded defaults. The rows
are advisory signals, never fail lines, and their paragraph numbering is
the AM-19 law: non-empty PARA_SPLIT chunks, the same numbering as the
S-row "(para N" tags.

The gate reads the marker hits only. A battery finding reports as its own
per-break fail line, under the at most 7 reported lines per pass, and the
pass line stays byte-identical (token law, MAINTENANCE.md). Standard library only.
"""
import math
import re
import zlib

# Tokenizer constants: byte-identical copies of build_voice_profile.py (the
# single source of truth). The sync pin in test_voice_battery.py fails the
# build if the two drift.
WORD_RE = re.compile(r"[A-Za-z0-9']+", re.UNICODE)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
PARA_SPLIT = re.compile(r"\n\s*\n")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")
ITEM_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+(.*)$")
# The re-check's conservative superset of the gate's participle-true S3
# detector (hooks/gate.py S3_PASSIVE + S3_NON_PARTICIPLES; sync target
# gate.py): it may flag non-participle tails the gate spares, never fewer.
PASSIVE_RE = re.compile(r"\b(is|are|was|were|be|been|being)\s+\w+(?:ed|en)\b", re.IGNORECASE)

MACHINE = ("amidst cacophony camaraderie continuation fleeting grapple ignite intricate palpable pang prioritize "
           "reminder rut shoutout solace tapestry unease unravel vibrant waft underscore").split()
GATE_MARKERS = frozenset(w for w in MACHINE if w != "tapestry")

# The battery measure-set version (finding AM-15): the gate's instrument
# stamp carries it beside the rule-set version, so a paired pre/post scan can
# prove the same measure set ran on both sides. It mirrors BATTERY_VERSION in
# learn/voice_battery.py (the single source of truth; the sync pin lives in
# tests/humanizer/test_improvement_report.py). This module stays the gate-path
# copy: the gate never imports the full battery (D6a latency law).
BATTERY_MEASURE_SET_VERSION = "1.3.0"


def fast_core(text):
    """The fast core in one pass: token loop (marker words), sentence block,
    paragraph block, character counts. Returns raw counters; the gate turns
    each marker hit into its own per-break fail line (at most 7 reported
    lines per pass)."""
    toks = [w.lower() for w in WORD_RE.findall(text)]
    present = sorted(set(w for w in toks if w in GATE_MARKERS))
    n_long_sent = 0
    n_pass = 0
    n_sents = 0
    n_long_para = 0
    n_paras = 0
    for p in PARA_SPLIT.split(text):
        p = p.strip()
        if not p:
            continue
        n_paras += 1
        para_units = 0
        for line in p.split("\n"):
            line = line.strip()
            if not line:
                continue
            if HEADING_RE.match(line) or ITEM_RE.match(line):
                para_units += 1
                continue
            for s in SENT_SPLIT.split(line):
                if not s.strip():
                    continue
                n_sents += 1
                para_units += 1
                wc = len(WORD_RE.findall(s))
                if wc > 20:
                    n_long_sent += 1
                if PASSIVE_RE.search(s):
                    n_pass += 1
        if para_units > 3:
            n_long_para += 1
    chars = {}
    for mark in ("\u2014", "\u2013", "--", "?", "!", ";", ":", "(", "..."):
        chars[mark] = text.count(mark)
    return {
        "marker_counts": dict((w, toks.count(w)) for w in present),
        "n": len(toks), "ns": n_sents, "np": n_paras,
        "long_sentences": n_long_sent,
        "long_paragraphs": n_long_para,
        "passive_sentences": n_pass,
        "chars": chars,
    }


# ---- wave H-C signal methods (2026-11-27, method menu A1 / B4 / B2) ----
# The gate consumes these through hooks/gate.py and the report through
# voice_battery_report.py. Thresholds and bands are never constants here:
# they load from the learned-state chain at scan time (issue #5 data
# contract; absent state = advisory only, no fail line).

# Content-word stop list: byte-identical copy of build_voice_profile.py
# STOPWORDS (the single source of truth; the sync pin in
# tests/humanizer/test_voice_battery.py fails the build if the two drift).
STOPWORDS = frozenset("""a an the and or but nor so yet if then than that this these those there
here of in on at by for with from to into over under between against before after during
is are was were be been being am do does did have has had will would can could should may
might must not no nor as it its it's they them their you your we our us he she his her
i me my mine what which who whom whose when where why how all any both each few more most
other some such only own same too very just also about above below up down out off again
once because while until unless since after before""".split())

# Verb frame list for the imperative shape: byte-identical copy of
# voice_battery.py VERBS (103 words; R1 list with its own PROVENANCE row).
VERBS = ("is are was were be been being am do does did has have had shows show uses use needs need gives give takes "
         "take makes make finds find keeps keep holds hold moves move reads read writes write tests test tracks "
         "track cuts cut adds add opens open closes close checks check compares compare measures measure covers "
         "cover limits limit reduces reduce raises raise drives drive supports support explains explain records "
         "record avoids avoid runs run builds build sends send brings bring kept gets get puts put sees "
         "see says said tells tell thinks think knows know wants want goes go comes come").split()

# Imperative frame list (owned selection, R0): the common bare-form verbs a
# short kicker imperative opens with ("Ship it.", "Trust the reader."). The
# determiner rule does the precision work ("Set the timeout." names its
# object with a determiner and never counts); this closed list only has to
# cover the frame words. Not copied from any shipped list; PROVENANCE row
# documents it.
IMPERATIVE_VERBS = ("act add ask be become begin believe build buy choose come cut decide do "
                    "drop end expect fail feel fight find finish fix focus follow forget get give "
                    "go grow handle hear help hold hope keep know launch lead learn leave let "
                    "listen live look lose make manage mark measure meet move need notice offer "
                    "open pay pick plan play point practice prefer prepare present press "
                    "produce protect prove provide pull push raise reach realize receive "
                    "reduce refuse remember remove repeat replace reply report require rest "
                    "return review risk run save say seek sell send serve set settle share "
                    "ship show simplify sit sleep solve speak spend split spread stand start "
                    "stay step stop study succeed support suppose survive take talk teach "
                    "tell tend test think throw track train transform travel treat trust try "
                    "turn understand use value view wait walk want warn watch welcome win "
                    "wish work worry write").split()

VERB_FRAMES = frozenset(VERBS) | frozenset(IMPERATIVE_VERBS)

CHUNK_SIZE = 1200   # vector_pass chunk size (hooks/voice_tells.py _chunks default)
CHUNK_CAP = 12      # vector_pass chunk cap (same module)

ZLIB_LEVEL = 6                  # method menu B2: per-paragraph zlib level 6
APHORISM_MAX_WORDS = 12         # the short-kicker word cap (about 12 words)
APHORISM_MAX_PER_SECTION = 1    # README: max one kicker per section
APHORISM_MAX_PER_PIECE = 3      # README: two to three per piece
# wave G6: these constants are the embedded defaults only. The learned-state
# 'aphorism' band (a budget-override band; see resolve_budget) replaces them
# at scan time when the user approved its numbers.

_FRAG_AUX = frozenset(
    "is are was were be been being am do does did has have had will would can "
    "could should may might must shall".split())
_SUBJ_OPENERS = frozenset(
    "the a an this that these those my our your his her its their i we you it "
    "they he she one some any every each another both".split())
_DETERMINERS = re.compile(
    r"\b(?:the|a|an|my|our|your|his|her|its|their|this|that|these|those)\b", re.IGNORECASE)
_COPULA_RX = re.compile(r"\b(?:is|are|was|were|am|been|being|be)\b", re.IGNORECASE)
_COLON_KICKER = re.compile(r":\s*[^.:!?\n]{2,80}[.!?]*\s*$")
_PAST_FORM = re.compile(r"\w+ed\b", re.IGNORECASE)
_APH_ITEM = re.compile(r"^(?:[-*+]|\d+[.)])\s+", re.UNICODE)
_APH_HEAD = re.compile(r"^#{1,6}\s+", re.UNICODE)
_APH_LABEL = re.compile(r"^[A-Z][\w ]+:", re.UNICODE)
_APH_CONJ = frozenset("and or but so because which that while when if then since "
                      "although though whereas".split())


def _chunks(text, size=CHUNK_SIZE, cap=CHUNK_CAP):
    """Byte-identical mirror of hooks/voice_tells.py _chunks (paragraph-
    boundary chunks), so chunk_content_sets aligns exactly with the
    vector_pass chunk boundaries; the sync pin in
    tests/humanizer/test_hc_methods.py compares the two on fixture texts."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    paras = [p for p in text.split("\n\n") if p.strip()]
    out, cur = [], ""
    for p in paras:
        if len(cur) + len(p) > size and cur:
            out.append(cur)
            cur = ""
        cur += ("\n\n" if cur else "") + p
    if cur:
        out.append(cur)
    return out[:cap]


def chunk_content_sets(text):
    """Per-chunk frozenset of content words (tokens outside the shared stop
    list), aligned exactly with the vector_pass chunk boundaries (the
    mirrored _chunks above). Rides the fast-core tokenizer constants: no
    new pass, no new embed calls (method menu A1)."""
    return [frozenset(w for w in (t.lower() for t in WORD_RE.findall(chunk))
                      if w not in STOPWORDS)
            for chunk in _chunks(text)]


def compression_profile(text):
    """Per-paragraph zlib compression profile (method menu B2): ratio =
    compressed/plain bytes at zlib level 6, reported as the whole-text
    ratio plus the sample standard deviation of the per-paragraph ratios.
    Advisory only: the gate carries it as an advisory field when the
    learned state has compression bands, never as a fail line."""
    paras = [p for p in PARA_SPLIT.split(text) if p.strip()]
    ratios = []
    plain_total = 0
    comp_total = 0
    for p in paras:
        raw = p.encode("utf-8", "replace")
        packed = zlib.compress(raw, ZLIB_LEVEL)
        plain_total += len(raw)
        comp_total += len(packed)
        if raw:
            ratios.append(len(packed) / float(len(raw)))
    mu = sum(ratios) / len(ratios) if ratios else 0.0
    sd = (sum((x - mu) ** 2 for x in ratios) / (len(ratios) - 1)) ** 0.5 if len(ratios) > 1 else 0.0
    return {"ratio": round(comp_total / float(plain_total), 4) if plain_total else 0.0,
            "sd": round(sd, 4), "paragraphs": len(paras)}


def _aph_units(text, profile):
    """Section split for the aphorism budget: markdown headings name the
    sections; the text before the first heading is one section. Heading
    lines and bullet or numbered list items stay out of the sentence
    units (they are structure, not prose); under the resume profile the
    labeled category lines stay out too (the existing ATS exemption)."""
    sections = []
    name, units = ("(opening)", [])
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if _APH_HEAD.match(stripped):
            if units:
                sections.append((name, units))
            name, units = (re.sub(r"^#{1,6}\s+", "", stripped)[:40], [])
            continue
        if _APH_ITEM.match(stripped):
            continue
        if profile == "resume" and _APH_LABEL.match(stripped):
            continue
        units.extend(s.strip() for s in SENT_SPLIT.split(stripped) if s.strip())
    if units or not sections:
        sections.append((name, units))
    return sections


def _aph_shape(s):
    """The one shape hit of a sentence, checked colon-kicker first, then
    imperative, copular definition, fragment; None when none matches.
    Heuristics, precision first: the budget rule (at most one kicker per
    section) absorbs the single-shape false positives that remain.
    Antithesis ("not X but Y") is never counted here: the pattern register
    already carries it as negative parallelism, and two families must not
    name the same tell in one repair contract (the tapestry precedent)."""
    words = [w.lower() for w in WORD_RE.findall(s)]
    wc = len(words)
    if not wc or wc > APHORISM_MAX_WORDS:
        return None
    first = words[0]
    if _COLON_KICKER.search(s) and "," not in s.split(":")[-1]:
        return "colon-kicker"
    if first in VERB_FRAMES and first not in _SUBJ_OPENERS and not _DETERMINERS.search(s):
        return "imperative"
    copulas = _COPULA_RX.findall(s)
    head = s.split(copulas[0] if copulas else "", 1)[0] if copulas else ""
    if len(copulas) == 1 and len(head.split()) <= 3 and not _DETERMINERS.search(head):
        return "copular-definition"
    if (first not in VERB_FRAMES and first not in _APH_CONJ and first not in _SUBJ_OPENERS
            and not any(w in _FRAG_AUX for w in words) and not _PAST_FORM.search(s)
            and s.rstrip().endswith(".")):
        return "fragment"
    return None


def aphorism_shapes(sents):
    """The kicker-shape hits of a sentence list (method menu B4): returns
    [(index, shape)] with at most one shape per sentence."""
    return [(i, shape) for i, s in enumerate(sents) if (shape := _aph_shape(s))]


def aphorism_section_counts(text, profile="public"):
    """[(section name, kicker count)] per section of the piece, for the
    budget check and the report row."""
    return [(name, len(aphorism_shapes(sents))) for name, sents in _aph_units(text, profile)]


def resolve_budget(band):
    """The effective family-35 budget from one learned-state band dict
    (wave G6): keys 'max_per_section' and 'max_per_piece'; a key applies
    only when it is a whole number of at least 1 (booleans never count),
    and every other case keeps the embedded budget constants. Returns
    (max_per_section, max_per_piece). The band is the ONLY band kind the
    gate maps into a fail line (a budget override), which is why a
    refreshed value lands behind the explicit approval step in
    hooks/harvest.py instead of updating silently."""
    per_section = APHORISM_MAX_PER_SECTION
    per_piece = APHORISM_MAX_PER_PIECE
    if isinstance(band, dict):
        v = band.get("max_per_section")
        if (isinstance(v, int) and not isinstance(v, bool) and v >= 1) \
                or (isinstance(v, float) and v.is_integer() and float(v) >= 1.0):
            per_section = int(v)
        v = band.get("max_per_piece")
        if (isinstance(v, int) and not isinstance(v, bool) and v >= 1) \
                or (isinstance(v, float) and v.is_integer() and float(v) >= 1.0):
            per_piece = int(v)
    return per_section, per_piece


def aphorism_budget_hits(text, profile="public", budgets=None):
    """Family-35 budget fail lines: one line per over-budget section, then
    the piece line when the total passes the per-piece budget. The lines
    name the section and the count, never an AI accusation. Exemptions
    follow the existing precedents: --profile resume (labeled lines and
    list items stay out of the count) and the situational table (the
    'humanizer 35' family is off in the chat and email situations).
    budgets (wave G6): the learned-state 'aphorism' band dict (a budget
    override, the only band kind that feeds a fail line); resolved with
    resolve_budget, so absent or invalid entries keep the embedded
    constants and the lines stay byte-identical."""
    per_section, per_piece = resolve_budget(budgets if isinstance(budgets, dict) else None)
    hits = []
    total = 0
    for name, sents in _aph_units(text, profile):
        n = len(aphorism_shapes(sents))
        total += n
        if n > per_section:
            hits.append("humanizer 35 aphorism budget: section '%s' carries %d kicker shapes "
                        "(budget: at most %d per section)"
                        % (name, n, per_section))
    if total > per_piece:
        hits.append("humanizer 35 aphorism budget: the piece carries %d kicker shapes "
                    "(budget: at most %d per piece)" % (total, per_piece))
    return hits


# ---- wave 6 per-paragraph advisory stylometry rows (R-V1 + R-F1) ----
# athena ruling 2026-12-07, sections 2-6: APPROVE WITH CONDITIONS. Advisory
# signals only: the gate carries their lines as the ONE additive JSON key
# "advisory_lines" (absent when no band binds or nothing fires); they never
# enter reported, instruction, findings, or _family_of, and they never
# change pass/fail. LEARNED-BANDS-ONLY (AM-17): the pool has zero short-form
# documents, so no embedded default band ships; an absent or invalid band
# suppresses the row entirely. Promotion is the owner gate
# (hooks/harvest.py --approve-bands, k >= 10 to bind).

# MATTR window: byte-identical copy of voice_battery.py MATTR_WINDOW (the
# single source of truth; the sync pin in test_advisory_rows.py fails the
# build if the two drift). Window 50 (Kendro et al. 2025, Method section).
MATTR_WINDOW = 50

# The paragraph prose minimum of both rows (ruling sections 2-3): below one
# window the MATTR measure degenerates toward whole-text TTR (Covington &
# McFall 2010, registry S22), so such paragraphs get NO line - absent,
# never 0.0. A stored band min_tokens below 50 never relaxes this floor
# (consumer-side validation: the band is refused instead).
ADVISORY_MIN_TOKENS = 50

# k >= 10 TO BIND (ruling section 3): a band whose stored paragraph count
# is below 10 is display-only in the harvest report and never binds at
# scan time; the consumer refuses it here in addition to the promotion
# filter. Coverage honesty: 95-percent coverage needs k = 59 (Wilks), so a
# bound band says "learned from your pool", never "covers 95 percent".


def _mattr(toks, win=MATTR_WINDOW):
    """MATTR (Kendro et al. 2025, Method section: the moving-window type-
    token ratio, window 50): the mean type-token ratio over the sliding
    window positions."""
    if not toks:
        return 0.0
    if len(toks) < win:
        return len(set(toks)) / float(len(toks))
    c = {}
    for w in toks[:win]:
        c[w] = c.get(w, 0) + 1
    total = len(c)
    for i in range(win, len(toks)):
        old = toks[i - win]
        c[old] -= 1
        if not c[old]:
            del c[old]
        w = toks[i]
        c[w] = c.get(w, 0) + 1
        total += len(c)
    return total / (float(len(toks) - win + 1) * win)


def _band_number(band, key):
    """One validated band number: a finite int/float that is not a bool.
    None otherwise. The loader passes NaN through (float("nan") is a
    float), so the consumer re-checks finiteness here (math.isfinite);
    booleans never survive the loader, but a direct call may carry one."""
    if not isinstance(band, dict):
        return None
    v = band.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if not math.isfinite(v):
        return None
    return float(v)


def _advisory_para_tokens(text, profile="public"):
    """[(index, prose tokens)] over the non-empty PARA_SPLIT chunks (AM-19:
    the index counts these chunks 1..N - the same numbering as the S-row
    "(para N" tags and repair_rank.paragraph_runs; NOT _aph_units, whose
    section numbering shifts when heading-only runs exist). Within a chunk
    only prose lines count: heading lines, list items, and (under the
    resume profile) ATS labeled lines are exempt (the _aph_units-style
    exemptions). Tokens are lowercased WORD_RE finds - the fast-core
    tokenizer stream."""
    out = []
    idx = 0
    for chunk in PARA_SPLIT.split(text):
        chunk = chunk.strip()
        if not chunk:
            continue
        idx += 1
        lines = []
        for line in chunk.split("\n"):
            line = line.strip()
            if not line:
                continue
            if HEADING_RE.match(line) or ITEM_RE.match(line):
                continue
            if profile == "resume" and _APH_LABEL.match(line):
                continue
            lines.append(line)
        out.append((idx, [w.lower() for w in WORD_RE.findall("\n".join(lines))]))
    return out


def word_variety_lines(text, band, profile="public"):
    """R-V1 (athena wave-6 ruling): the per-paragraph word-variety floor
    row. One advisory line per paragraph whose MATTR (window 50) is STRICTLY
    below the band floor. Returns [(paragraph index, line)]; the gate
    merges both rows, orders lowest paragraph index first, and caps the
    scan at 5 lines.

    Instrument: the pinned MATTR-50 of voice_battery.py (the byte-identical
    _mattr mirror above; sync-pinned by test). Provenance caveat, mandatory
    (Bestgen 2025): MATTR weighting is position-dependent; MATTR-as-
    overall-score is questioned, MATTR-as-local-fluctuation measure is
    called excellent. This row reads a local unit against the author's own
    per-paragraph distribution - the same estimator on both band and scan
    sides - which sits on the supported side. The row is advisory only and
    never becomes a fail line at this grain.

    Band law (learned-bands-only, AM-17): the band dict must carry a valid
    finite "floor" with 0 < floor < 1, "min_tokens" >= 50 (a smaller stored
    value never relaxes the ruled floor - it refuses the band), and
    "k" >= 10 to bind; any other case returns [] (no line, no computation).
    The floor is learned from the user's own pool (say "learned floor from
    your own pool", never "certified bound")."""
    floor = _band_number(band, "floor")
    if floor is None or not 0.0 < floor < 1.0:
        return []
    min_tokens = _band_number(band, "min_tokens")
    if min_tokens is None or min_tokens < ADVISORY_MIN_TOKENS:
        return []
    k = _band_number(band, "k")
    if k is None or k < 10.0:
        return []
    out = []
    for idx, toks in _advisory_para_tokens(text, profile):
        if len(toks) < min_tokens:
            continue
        m = _mattr(toks)
        if m < floor:
            out.append((idx, "advisory: para %d word variety %.2f is below "
                        "your floor %.2f (MATTR, window 50, %d words)"
                        % (idx, m, floor, len(toks))))
    return out


def function_rate_lines(text, band, profile="public"):
    """R-F1 (athena wave-6 ruling): the per-paragraph function-word-rate
    ceiling row. One advisory line per paragraph whose stop-list share over
    the pinned STOPWORDS is STRICTLY above the band ceiling. Same return
    shape, paragraph numbering, minimum, cap, and suppression law as
    word_variety_lines (with "ceiling" in place of "floor").

    Construct caveat, mandatory: STOPWORDS is the shared 119-word stop
    list, not a curated most-frequent-word attribution list, so the
    construct is stop-list share over the shared list; the band is
    pool-derived with the identical list on both sides, so the construct
    is self-consistent. Register and topic shift the rate (situation
    buckets partially absorb this; the line prints against the band that
    resolved for this scan's situation). Token granularity is coarse at
    this n: advisory only, never a fail line. The ceiling is learned from
    the user's own pool, never a certified bound."""
    if not isinstance(band, dict):
        return []
    ceiling = _band_number(band, "ceiling")
    if ceiling is None or not 0.0 < ceiling < 1.0:
        return []
    min_tokens = _band_number(band, "min_tokens")
    if min_tokens is None or min_tokens < ADVISORY_MIN_TOKENS:
        return []
    k = _band_number(band, "k")
    if k is None or k < 10.0:
        return []
    out = []
    for idx, toks in _advisory_para_tokens(text, profile):
        if len(toks) < min_tokens:
            continue
        n_stop = sum(1 for t in toks if t in STOPWORDS)
        rate = n_stop / float(len(toks))
        if rate > ceiling:
            out.append((idx, "advisory: para %d function-word share %.2f is "
                        "above your ceiling %.2f (%d of %d words on your"
                        " stop list)" % (idx, rate, ceiling, n_stop, len(toks))))
    return out
