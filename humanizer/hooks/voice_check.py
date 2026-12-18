#!/usr/bin/env python3
"""voice-check.py: standalone zero-AI-tells scanner feeding the render gate.

Usage: python3 voice-check.py [--json] <file> [more files...]
- Exits 0 clean: writes the voice-pass marker into the learned-state dir
  (voice_tells.voice_pass_marker; VOICE_LEARNED_DIR relocates it; issue #171
  moved it out of the user content folders).
- Exits 1 with the offending lines when banned patterns hit.
- --json: one JSON object per position-bearing pattern finding instead of the
  human lines, shaped {"hit": ..., "domain": code|quote|syntax|prose} with
  "domain" appended last (issue #163; additive, flag-only: the class is
  reported, never skipped). Exit codes and the marker behavior are unchanged.
  The vector layer's per-chunk hits carry no document offset, so they stay in
  the human lines and the exit count, not in the --json stream.

Rules live in voice_tells.py next to this file (the shared detection core),
so the hook (gate.py) and the standalone scanner can never drift apart.
"""
import importlib.util, json, os, sys
from datetime import datetime, timezone
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "voice_tells_mod", Path(__file__).resolve().parent / "voice_tells.py")
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)


def main():
    args = sys.argv[1:]
    as_json = "--json" in args
    files = [a for a in args if not a.startswith("-")]
    if not files:
        print("usage: voice-check.py [--json] <file> ...")
        return 2
    total_bad = 0
    for f in files:
        p = Path(f).expanduser()
        if not p.exists():
            print(f"MISSING: {p}")
            total_bad += 1
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        # One pass per layer through the shared helpers (scan() uses the same
        # ones, so the surfaces cannot drift). String findings stay
        # byte-identical; each pattern finding gains its domain class
        # (issue #163, additive, flag-only: reported, never skipped).
        try:
            rx = _m.regex_hits_with_pos(text)
        except Exception:
            rx = []
        try:
            daneel = _m.voice_rules_hits_with_pos(text)
        except Exception:
            daneel = []
        domains = _m.domain_intervals(text)
        dom = {h: _m.domain_class(pos, domains) for h, pos in rx}
        dom.update({h: _m.domain_class(pos, domains) for h, pos in daneel})
        findings = ([{"hit": h, "domain": dom[h]} for h, _pos in rx]
                    + [{"hit": h, "domain": dom[h]} for h, _pos in daneel])
        hits = [h for h, _pos in rx]
        if len(text) > 40:
            hits.extend(_m.find_vector_hits(text))
        hits.extend(h for h, _pos in daneel)
        marker = _m.voice_pass_marker(p)
        if hits:
            total_bad += len(hits)
            if as_json:
                for fd in findings:
                    print(json.dumps(fd))
            else:
                print(f"FAIL {p}: {len(hits)} banned pattern(s)")
                for h in hits:
                    d = dom.get(h)
                    print(f"  - {h}" + (f" [domain: {d}]" if d else ""))
            try:
                marker.unlink()
            except FileNotFoundError:
                pass
        else:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(datetime.now(timezone.utc).isoformat() + "\n")
            print(f"PASS {p} (marker {marker.name})")
    return 1 if total_bad else 0

if __name__ == "__main__":
    sys.exit(main())
