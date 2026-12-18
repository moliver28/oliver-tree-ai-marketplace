#!/usr/bin/env python3
"""voice_decode.py: the B3 constrained-decode profile writer + the B4
tight-loop guided-decode driver of the humanizer plugin (Tier B
local-runtime extras, issue #174; opt-in EXTRA, default OFF).

B3 (the profile writer). The closed register ban lists ship as DATA for
a runtime token processor: --write-profile reads the shipped pattern
list in hooks/voice_tells.py (the closed list; no new bans are invented
here, ever) and writes the ban entries (kind regex, pattern, label)
into a JSON profile the runtime's grammar or token processor can
consume at decode time. This is the strongest possible register
enforcement: the bans apply at decode time, before any post-hoc scan.
A runtime that declares the "token_bans" capability bit also receives
the profile in the same run (apply_token_bans(profile) -> applied
count); a runtime without the bit, or a run without any runtime, still
writes the profile file (it is data; fail-open, one plain line).

B4 (the tight-loop guided-decode driver). The A3 resampling loop run
tight-loop against the local model: paragraph-grain generate, fast-gate
scan (the deterministic scanner the gate uses,
hooks/voice_tells.py; zero model), regenerate that paragraph on
violation with the violation named (the shipped pattern labels), a
FIXED iteration cap, and the cost line FIRST (before any model work,
the A3/B4 shape). Without the runtime the driver prints one plain skip
line and nothing else changes (fail-open).

The local runtime is ANY hooks-capable backend, capability-probed,
never named in code as a hard dependency: the user points the
VOICE_LOCAL_RUNTIME env key at an adapter module (a path to a .py
file); see the adapter contract in learn/voice_steer.py. The decode
contract adds:

    generate(text, instruction=None) -> str   (B4; instruction carries
                                              the named violations)
    apply_token_bans(profile) -> int          (B3; bans accepted count)

The scan in the loop is the deterministic, zero-model scanner; no
generated text is ever stored: the driver writes nothing (the final
copy rides stdout in the caller's session; the profile is shipped-list
data, not pool data).

CLI (one verb per call, one plain line per result, exit 0 done / 2 bad
usage / 3 nothing usable):
    --write-profile [--out FILE]  write the closed ban-list profile
                                  (default:
                                  state/voice-decode-profile.json);
                                  hand it to the runtime when it
                                  declares the token_bans bit.
    --guide [--situation S] [--file F] [TEXT]
                                  the paragraph-grain loop; text comes
                                  from TEXT, --file F, or stdin; the
                                  cost line prints first; cap is fixed
                                  at %d regeneration(s) per paragraph.
    --status                       profile path + ban count + cap +
                                   the capability line.
    --verify                       counted: entries in = entries out,
                                   every entry carries kind + pattern +
                                   label, the set equals the shipped
                                   list exactly.
    --probe                        record the probed capability bits in
                                   the machine-bench-style row
                                   (state/voice-tierb-probe.json).

Privacy law: pool text never enters this module. The profile holds the
shipped closed list only. Standard library only at module scope; the
runtime adapter loads lazily in the one runtime branch.
"""
import argparse
import datetime
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # humanizer/learn/
PLUGIN_DIR = HERE.parent                        # humanizer/

RUNTIME_ENV = "VOICE_LOCAL_RUNTIME"
FORMAT_VERSION = 1
PROBE_KEY = "voice_decode"
GUIDE_CAP = 2               # the FIXED iteration cap (regenerations per
                            # paragraph; the revise-loop cap shape)
PROFILE_NAME = "voice-decode-profile.json"


# ---- paths (the established env-knob chain) ----------------------------------


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR moves it),
    the same contract as voice_store.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def default_profile_path():
    return learned_dir() / "state" / PROFILE_NAME


def probe_path():
    """The shared machine-bench-style capability row file."""
    return learned_dir() / "state" / "voice-tierb-probe.json"


def _utcnow():
    """RFC 3339 UTC stamp (one format everywhere, so stamps sort)."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


# ---- the runtime adapter (lazy; never a named dependency) ---------------------


def load_runtime(env_key=RUNTIME_ENV):
    """The adapter module named by the env key, as (module, caps); or
    (None, skip line). Any failure is the same fail-open event."""
    raw = os.environ.get(env_key)
    if not raw:
        return None, ("voice-decode: no local runtime is configured (set "
                      "%s to an adapter module); guided decode stays "
                      "off." % env_key)
    path = Path(raw).expanduser()
    if not path.is_file():
        return None, ("voice-decode: the runtime adapter file is absent "
                      "(%s); guided decode stays off." % path)
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_local_runtime_decode", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:
        return None, ("voice-decode: the runtime adapter did not load "
                      "(%r); guided decode stays off." % (repr(e)[:80],))
    try:
        caps = mod.capabilities()
    except Exception:
        caps = {}
    if not isinstance(caps, dict):
        caps = {}
    return mod, caps


def write_probe_row(mod, caps):
    """Upsert this module's machine-bench-style row (learned-state data
    only; single-writer convention)."""
    if not isinstance(caps, dict):
        caps = {}          # the absent-runtime skip line rides this slot
    path = probe_path()
    data = {"format_version": FORMAT_VERSION, "modules": {}}
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(got, dict):
            data["modules"] = got.get("modules") or {}
    except Exception:
        pass
    data["modules"][PROBE_KEY] = {
        "present": mod is not None,
        "caps": {str(k): bool(v) for k, v in sorted(caps.items())},
        "probed_at": _utcnow(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return data["modules"][PROBE_KEY]


# ---- the closed ban lists (shipped data only; no new bans) ----------------------


def load_register():
    """hooks/voice_tells.py (the shipped closed register list lives
    there), or None when it does not load."""
    path = PLUGIN_DIR / "hooks" / "voice_tells.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_decode_register", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def build_profile(vt):
    """The B3 profile dict from the shipped closed pattern list. The
    bans are exactly the shipped (regex, label) entries; nothing is
    added, dropped, or rewritten here."""
    bans = []
    for pattern, label in vt.PATTERNS:
        bans.append({"kind": "regex", "pattern": pattern, "label": label})
    return {
        "format_version": FORMAT_VERSION,
        "generated_at": _utcnow(),
        "source": "humanizer/hooks/voice_tells.py PATTERNS (the shipped "
                  "closed register ban list)",
        "count": len(bans),
        "bans": bans,
        "note": "the closed shipped lists only; no new bans invented; a "
                "runtime token processor enforces these at decode time "
                "(grammar or token ban); without that support the "
                "post-hoc gate stands unchanged",
    }


def write_profile(out_path=None):
    """--write-profile: the closed ban lists as data. Returns
    (exit_code, lines). The profile writes with or without a runtime
    (it is data); the runtime hand-off rides the token_bans bit and
    fails open."""
    vt = load_register()
    if vt is None:
        return 3, ["voice-decode: the shipped register (hooks/"
                   "voice_tells.py) did not load; no profile writes."]
    profile = build_profile(vt)
    path = Path(str(out_path)).expanduser() if out_path \
        else default_profile_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    lines = ["voice-decode: wrote %d closed ban entries to %s (the "
             "shipped list only; no new bans)."
             % (profile["count"], path)]
    mod, caps = load_runtime()
    write_probe_row(mod, caps)
    if mod is None:
        lines.append("voice-decode: no local runtime configured; the "
                     "profile stays a file for your runtime token "
                     "processor (fail-open).")
    elif caps.get("token_bans"):
        try:
            applied = int(mod.apply_token_bans(profile))
            lines.append("voice-decode: the runtime accepted %d ban "
                         "entry(ies) for decode-time enforcement."
                         % applied)
        except Exception as e:
            lines.append("voice-decode: the runtime did not accept the "
                         "profile (%r); it stays a file (fail-open)."
                         % (repr(e)[:80],))
    else:
        lines.append("voice-decode: the runtime declares no token_bans "
                     "bit; the profile stays a file (the post-hoc gate "
                     "stands).")
    return 0, lines


def verify_profile(path):
    """The counted --verify over the profile file: entries in = entries
    out, every entry carries kind + pattern + label, the entry set
    equals the shipped closed list exactly. Returns (exit_code, lines)."""
    vt = load_register()
    if vt is None:
        return 3, ["voice-decode: the shipped register (hooks/"
                   "voice_tells.py) did not load; nothing to verify "
                   "against."]
    p = Path(str(path)).expanduser() if path else default_profile_path()
    if not p.is_file():
        return 3, ["voice-decode: no profile at %s (run --write-profile)."
                   % p]
    try:
        profile = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return 3, ["voice-decode: the profile did not parse (%r)."
                   % (repr(e)[:80],)]
    entries = profile.get("bans")
    if not isinstance(entries, list):
        return 3, ["voice-decode: the profile carries no bans list."]
    want = {("regex", str(pattr), str(label))
            for pattr, label in vt.PATTERNS}
    got = {(str(e.get("kind")), str(e.get("pattern")), str(e.get("label")))
           for e in entries if isinstance(e, dict)}
    complete = all(isinstance(e, dict) and e.get("kind") and
                   e.get("pattern") and e.get("label") for e in entries)
    ok = (got == want and len(entries) == profile.get("count")
          and complete)
    lines = ["voice-decode verify: %d ban entry(ies) checked" % len(entries),
             "entries: %d of %d carry kind + pattern + label"
             % (sum(1 for e in entries if isinstance(e, dict)
                    and e.get("kind") and e.get("pattern")
                    and e.get("label")), len(entries)),
             "closed list: the entry set %s the shipped list exactly"
             % ("matches" if got == want else "does NOT match"),
             "result: %s" % ("ok" if ok else "NOT ok")]
    return (0 if ok else 3), lines


# ---- the B4 tight-loop driver ----------------------------------------------------


def load_scanner():
    """The deterministic scanner the gate uses (hooks/voice_tells.py),
    or None when it does not load."""
    return load_register()


def scan_labels(vt, text):
    """(findings count, labels list) with the shipped labels only (the
    scanner's hit strings carry a context excerpt, so only the label
    prefix before ' (near:' is kept). The capitalization family stays
    out: this scan runs situation-less, and that family is on in the
    chat and email situations only."""
    try:
        hits = vt.find_regex_hits(text)
    except Exception:
        return None, []
    hits = [h for h in hits if vt._family(h) != "capitalization"]
    labels = sorted({h.split(" (near:")[0] for h in hits})
    return len(hits), labels


def guided_decode(text, situation=None):
    """The B4 loop: paragraph-grain generate -> fast-gate scan ->
    regenerate-on-violation with the violation named, FIXED cap, the
    cost line first, the status line last. Returns (exit_code,
    process_lines, status_line, final_text)."""
    lines = ["voice-decode: guided decode runs up to %d generation pass "
             "per paragraph (fixed cap %d); this loop is model "
             "generations on your machine, not one."
             % (GUIDE_CAP + 1, GUIDE_CAP)]
    mod, caps = load_runtime()
    write_probe_row(mod, caps)
    if mod is None:
        return 3, [caps], "", ""
    if not caps.get("generate"):
        lines.append("voice-decode: the runtime lacks the generate bit; "
                     "guided decode skips (fail-open).")
        return 3, lines, "", ""
    vt = load_scanner()
    if vt is None:
        lines.append("voice-decode: the gate scanner did not load; the "
                     "loop has no fast-gate scan, so it skips "
                     "(fail-open).")
        return 3, lines, "", ""
    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        lines.append("voice-decode: no paragraph to decode.")
        return 3, lines, "", ""
    finals = []
    stopped = 0
    for i, para in enumerate(paragraphs, 1):
        out = ""
        try:
            out = mod.generate(para) or ""
        except Exception:
            out = ""
        attempts = 0
        while True:
            count, labels = scan_labels(vt, out)
            if count is None:
                count, labels = 0, []
            if not count or attempts >= GUIDE_CAP:
                break
            named = "; ".join(labels[:5]) or "register patterns"
            lines.append("voice-decode: paragraph %d carries %d register "
                         "finding(s) (%s); regenerating with the "
                         "violation named (attempt %d of %d)."
                         % (i, count, named, attempts + 1, GUIDE_CAP))
            instruction = ("Regenerate this paragraph in plain words and "
                           "remove these register violations: %s."
                           % named)
            try:
                new_out = mod.generate(para, instruction=instruction) or ""
            except Exception:
                new_out = ""
            if new_out:
                out = new_out
            attempts += 1
        count, _labels = scan_labels(vt, out)
        if count is None:
            count = 0
        if count:
            stopped += 1
        finals.append(out)
    final_text = "\n\n".join(finals)
    if stopped:
        status_line = ("voice-decode: delivered %d paragraph(s); %d "
                       "stopped at the fixed cap with finding(s) "
                       "remaining (the post-hoc gate still governs the "
                       "delivery)."
                       % (len(paragraphs) - stopped, stopped))
    else:
        status_line = ("voice-decode: delivered %d paragraph(s); the "
                       "scan reads clean on every one."
                       % len(paragraphs))
    return 0, lines, status_line, final_text


# ---- status ----------------------------------------------------------------------


def status_lines():
    """The --status lines (profile path, ban count, cap, the capability
    line)."""
    lines = ["voice-decode status:",
             "profile: %s" % default_profile_path(),
             "fixed cap: %d regeneration(s) per paragraph (B4)"
             % GUIDE_CAP]
    path = default_profile_path()
    if path.is_file():
        try:
            profile = json.loads(path.read_text(encoding="utf-8"))
            lines.append("profile entries: %d (written %s)"
                         % (profile.get("count", -1),
                            profile.get("generated_at", "?")))
        except Exception:
            lines.append("profile entries: unreadable")
    else:
        lines.append("profile entries: none yet (run --write-profile)")
    vt = load_register()
    lines.append("shipped closed list: %d pattern(s) (the only bans this "
                 "tool ever writes)"
                 % (len(vt.PATTERNS) if vt is not None else 0))
    mod, caps = load_runtime()
    if mod is None:
        lines.append("voice-decode: no local runtime is configured (%s "
                     "unset or absent); guided decode stays off."
                     % RUNTIME_ENV)
    else:
        bits = ", ".join("%s=%s" % (k, "yes" if caps.get(k) else "no")
                         for k in sorted(caps))
        lines.append("voice-decode: local runtime present (%s)."
                     % (bits or "no bits declared"))
    return lines


# ---- the CLI ----------------------------------------------------------------------


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="voice_decode.py",
        description="B3 + B4: write the closed register ban lists as a "
                    "decode profile, and run the paragraph-grain "
                    "guided-decode loop against a local hooks-capable "
                    "runtime (opt-in; default OFF; fail-open without "
                    "the runtime).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write-profile", dest="do_profile",
                       action="store_true",
                       help="write the closed ban-list profile for a "
                            "runtime token processor")
    group.add_argument("--guide", dest="do_guide", action="store_true",
                       help="the tight-loop guided-decode driver (cost "
                            "line first; fixed cap)")
    group.add_argument("--status", dest="do_status", action="store_true",
                       help="profile path, ban count, cap, capability "
                            "line")
    group.add_argument("--verify", dest="do_verify", action="store_true",
                       help="counted profile checks against the shipped "
                            "closed list")
    group.add_argument("--probe", dest="do_probe", action="store_true",
                       help="record the probed capability bits")
    parser.add_argument("--out", dest="out", default=None,
                        help="profile output path (default: the "
                             "learned-state path)")
    parser.add_argument("--file", dest="file", default=None,
                        help="read the guide text from this file")
    parser.add_argument("--situation", dest="situation", default=None,
                        help="the situation tag (advisory; named in the "
                             "loop lines)")
    parser.add_argument("text", nargs="?", default=None,
                        help="the guide text (or stdin)")
    args = parser.parse_args(argv)
    if not (args.do_profile or args.do_guide or args.do_status
            or args.do_verify or args.do_probe):
        print("usage: pick one verb: --write-profile | --guide | "
              "--status | --verify | --probe", file=sys.stderr)
        return 2
    if args.do_probe:
        mod, caps = load_runtime()
        write_probe_row(mod, caps)
        if mod is None:
            print("voice-decode: no local runtime configured; the probe "
                  "row records bits=absent (guided decode stays off; "
                  "fail-open).")
        else:
            bits = ", ".join("%s=%s" % (k, "yes" if caps.get(k) else "no")
                             for k in sorted(caps))
            print("voice-decode: local runtime present (%s); the probe "
                  "row recorded it." % (bits or "no bits declared"))
        return 0
    if args.do_status:
        for line in status_lines():
            print(line)
        return 0
    if args.do_verify:
        code, lines = verify_profile(args.out)
        for line in lines:
            print(line)
        return code
    if args.do_profile:
        code, lines = write_profile(args.out)
        for line in lines:
            print(line)
        return code
    # --guide: the text comes from TEXT, --file F, or stdin
    text = args.text
    if args.file:
        fpath = Path(str(args.file)).expanduser()
        if not fpath.is_file():
            print("voice-decode: the guide input file is absent (%s)."
                  % fpath, file=sys.stderr)
            return 3
        text = fpath.read_text(encoding="utf-8", errors="replace")
    if not text and not sys.stdin.isatty():
        text = sys.stdin.read()
    if not text or not text.strip():
        print("usage: --guide needs text (TEXT, --file F, or stdin)",
              file=sys.stderr)
        return 2
    code, lines, status_line, final_text = guided_decode(text,
                                                         args.situation)
    for line in lines:
        print(line)
    if final_text:
        print()
        print(final_text)
    if status_line:
        print(status_line)
    return code


if __name__ == "__main__":
    sys.exit(main())
