#!/usr/bin/env python3
"""Contextual-review notes store for the /voice flow (issue #166).

Once-then-remember/apply, per the owner ruling of 2026-11-28. On first
use per situation/profile pair, the /voice command flow's own model turn
distills the five advisory sections (meaning, evidence, coherence,
narrative, voice dimensions) and this helper stores them as one plain
markdown artifact. Every later /voice run for the same pair applies the
stored notes mechanically: the flow reads them with --show and uses them
as rewrite instruction context. No review model pass happens again for
that pair. The notes are advisory forever: they never gate, never block,
and never enter the delivery gate's verdict path; the gate JSON never
carries them (hooks/gate.py never reads this directory).

Zero model tokens: this script is deterministic file work. The helper
never calls a model; the distillation pass is the command flow's own
model turn (instruction text in commands/voice.md), not a plugin code
path. Before that one distillation turn, the flow prints the disclosure
line (DISCLOSURE below, exact wording pinned by the contract suite).

State: one artifact per situation key,
<learned-dir>/contextual/<situation-key>.md (the VOICE_LEARNED_DIR chain
moves it; tests relocate it). The artifact is the only state; reads are
stateless. The header carries the situation and profile as given plus
the UTC stored stamp and the disclosure stamp. The pair key is
situation + profile: the situation key names the file, the profile rides
in the header. A profile change reads not-stored, so the next run is a
distillation run. The notes never expire silently: nothing removes them
except --forget (an explicit user step; --refresh = forget + distill
again, same disclosure).

Artifact shape (plain markdown, validated on --save):
  header: title, situation, profile, stored (UTC), disclosure
  body: the five sections in canonical order, each 3-6 bullet lines
  (bullets start with "- "; no other prose line inside a section)

Commands (one per run):
  --save    --situation S --profile P [--file F | notes on stdin]
            validate the five-section shape, write the artifact.
  --show    --situation S --profile P; print the stored artifact
            verbatim. Exit 1 = nothing stored for this pair.
  --status  --situation S --profile P; one line: stored for this pair
            (+ stored UTC date) / not stored for this pair.
  --forget  --situation S; remove the artifact (an explicit user step).

Exit codes: 0 ok, 1 not stored (--show), 2 usage or shape error (one
stderr line). Stdlib only (argparse, datetime, os, re, sys, pathlib).
"""
import argparse
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <plugin>/learn/
PLUGIN_DIR = HERE.parent                        # <plugin>/

# Exact provider-disclosure wording; printed by the flow before the one
# distillation turn and stamped inside the stored artifact.
DISCLOSURE = ("Contextual review: this step sends the draft text to "
              "the session model provider.")

SECTION_NAMES = ("Meaning", "Evidence", "Coherence", "Narrative",
                 "Voice dimensions")
MIN_BULLETS = 3
MAX_BULLETS = 6
_HEADER_RE = re.compile(
    r"^##\s+(" + "|".join(n.lower() for n in SECTION_NAMES) + r")\s*$",
    re.IGNORECASE)


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR overrides),
    the same contract as hooks/revise.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def context_dir():
    """The stored-notes directory under the learned-state dir."""
    return learned_dir() / "contextual"


def situation_key(situation):
    """The situation slug: lowercase, every non-alphanumeric run becomes
    one hyphen, edge hyphens stripped. Empty input stays empty (the
    caller answers a usage error)."""
    s = situation.strip().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def artifact_path(situation):
    return context_dir() / f"{situation_key(situation)}.md"


def validate_body(text):
    """Validate the five-section notes body; return the normalized body
    (canonical section order, canonical headers, rebuilt bullets). Raise
    ValueError with one plain reason on any shape problem."""
    sections = {}
    current = None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = _HEADER_RE.match(line.strip())
        if m:
            current = next(n for n in SECTION_NAMES
                           if n.lower() == m.group(1).lower())
            if current in sections:
                raise ValueError(f"the {current} section appears twice")
            sections[current] = []
            continue
        if current is None:
            if line.strip():
                raise ValueError("text appears before the first section "
                                 "header")
            continue
        if not line.strip():
            continue
        if not line.strip().startswith("- "):
            raise ValueError(f"the {current} section carries a non-bullet "
                             f"line: {line.strip()[:60]!r}")
        sections[current].append(line.strip()[2:].strip())
    missing = [n for n in SECTION_NAMES if n not in sections]
    if missing:
        raise ValueError("missing section(s): " + ", ".join(missing))
    for name in SECTION_NAMES:
        count = len(sections[name])
        if not MIN_BULLETS <= count <= MAX_BULLETS:
            raise ValueError(f"the {name} section carries {count} bullets "
                             f"({MIN_BULLETS} to {MAX_BULLETS} required)")
    out = []
    for name in SECTION_NAMES:
        out.append(f"## {name}")
        out.extend(f"- {b}" for b in sections[name])
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def read_artifact(situation):
    """The stored artifact text, or None (absent or unreadable)."""
    p = artifact_path(situation)
    if not p.is_file():
        return None
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return None


def header_value(artifact, key):
    """One header line's value (the artifact's second block, before the
    first blank line), or None."""
    for line in artifact.splitlines():
        if line.strip() == "":
            break
        if line.startswith(f"{key}:"):
            return line.split(":", 1)[1].strip()
    return None


def pair_matches(artifact, profile):
    """The pair-key rule: the stored profile must equal the asked
    profile; anything else (including a missing header) reads as a
    mismatch."""
    stored = header_value(artifact, "profile")
    return stored is not None and stored == profile.strip()


def save_notes(situation, profile, body):
    """Validate and store the artifact atomically (the plugin's write
    convention); return the one-line result."""
    normalized = validate_body(body)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = [
        "# Contextual review notes (advisory; never gates)",
        f"situation: {situation.strip()}",
        f"profile: {profile.strip()}",
        f"stored: {stamp}",
        f"disclosure: {DISCLOSURE}",
        "",
    ]
    p = artifact_path(situation)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".md.tmp")
    tmp.write_text("\n".join(header) + "\n" + normalized, encoding="utf-8")
    os.replace(tmp, p)
    return (f"notes: stored contextual/{p.name} (5 advisory sections; "
            f"advisory only, never gates)")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        description="Contextual-review notes store for the /voice flow "
                    "(issue #166; once-then-remember/apply).")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--save", action="store_true",
                       help="validate and store the notes (a file with "
                            "--file, else stdin)")
    group.add_argument("--show", action="store_true",
                       help="print the stored artifact verbatim")
    group.add_argument("--status", action="store_true",
                       help="one line: stored for this pair / not stored")
    group.add_argument("--forget", action="store_true",
                       help="remove the stored artifact (explicit step)")
    parser.add_argument("--situation", default="",
                        help="the situation name (the slug names the file)")
    parser.add_argument("--profile", default="",
                        help="the profile name (the pair key's other half)")
    parser.add_argument("--file", default=None,
                        help="read the notes body from this file instead "
                             "of stdin (--save only)")
    args = parser.parse_args(argv)

    key = situation_key(args.situation)
    if not key:
        print("usage: --situation is required (a non-empty situation name)",
              file=sys.stderr)
        return 2

    if args.save:
        if not args.profile.strip():
            print("usage: --save needs --profile (the pair key's other "
                  "half)", file=sys.stderr)
            return 2
        try:
            if args.file is not None:
                body = Path(args.file).read_text(encoding="utf-8")
            else:
                body = sys.stdin.read()
        except Exception as e:
            print(f"usage: the notes input is unreadable ({e!r})",
                  file=sys.stderr)
            return 2
        try:
            print(save_notes(args.situation, args.profile, body))
        except ValueError as e:
            print(f"usage: the notes shape is wrong: {e}", file=sys.stderr)
            return 2
        return 0

    if args.show:
        artifact = read_artifact(args.situation)
        if artifact is None or not pair_matches(artifact, args.profile):
            print(f"notes: nothing stored for situation '{key}' profile "
                  f"'{args.profile.strip()}'", file=sys.stderr)
            return 1
        sys.stdout.write(artifact)
        return 0

    if args.status:
        artifact = read_artifact(args.situation)
        if artifact is not None and pair_matches(artifact, args.profile):
            stored = header_value(artifact, "stored") or "unknown date"
            print(f"notes: stored for this situation/profile pair "
                  f"(stored {stored})")
        else:
            print("notes: not stored for this situation/profile pair")
        return 0

    # --forget: an explicit user step; a stale profile still removes the
    # stale artifact (the pair changed, the old notes are outdated).
    p = artifact_path(args.situation)
    if p.is_file():
        p.unlink()
        print(f"notes: forgot (contextual/{p.name} removed)")
    else:
        print(f"notes: nothing to forget for situation '{key}'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
