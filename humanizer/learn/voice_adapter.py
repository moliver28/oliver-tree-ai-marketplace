#!/usr/bin/env python3
"""voice_adapter.py: the B2 low-rank style-adapter wrapper + loader of the
humanizer plugin (Tier B local-runtime extra, issue #174; opt-in EXTRA,
default OFF).

The law of this module, stated once: the plugin NEVER trains anything
and NEVER ships weights. What ships is (a) the TRAINING WRAPPER, a CLI
that validates the user's own training config, checks the digest-keyed
metadata, and shells out to the USER's own training entry point as a
child process; and (b) the LOADER, which registers a trained adapter as
a local profile row in the learned-state chain beside the steering
vectors and refuses rows whose base-model digest does not match the
running model (the AM-04 digest law on a new artifact class, the same
refusing-loader shape as learn/voice_steer.py). The adapter file itself
stays wherever the user's training run wrote it; this module stores a
row ABOUT it (path, sha256, base model, rank, situation, stamp), never
the weights. Nothing model-shaped enters the repo, the payload, CI, or
a test.

The user's training config (JSON; every required field checked before
anything runs):

    {"entry": "<path to the user's training script>",
     "args": ["--epochs", "3"],            (optional)
     "interpreter": "<python to run>",     (optional; default: the
                                            running interpreter)
     "base_model": {"name": "<local model name>",
                    "revision_digest": "<sha256 hex>"},
     "inputs": ["<path>", ...],            (each must exist)
     "rank": 8,                            (optional)
     "situation": "blog"}                  (optional)

The wrapper refuses a config with no base-model name or revision
digest: an adapter trained against an unkeyed base model can never be
checked by the loader, so nothing registers or runs without the key.
The plugin writes no weights anywhere: the wrapper's only writes are
the learned-state rows this module owns (the register row and the
machine-bench-style probe row).

The local runtime is ANY hooks-capable backend, capability-probed,
never named in code as a hard dependency: the user points the
VOICE_LOCAL_RUNTIME env key at an adapter module (a path to a .py
file); see the adapter contract in learn/voice_steer.py. An unset key,
an absent file, or a broken import is one fail-open event: one plain
skip line, exit code 3, nothing else changes (the pdf_text.py
lazy-import pattern).

CLI (one verb per call, one plain line per result, exit 0 done / 2 bad
usage / 3 nothing usable):
    --train --config FILE     validate, print the never-trains line,
                              then run the USER's entry point as a
                              child process (the child's exit code
                              decides this tool's exit code).
    --register --adapter FILE --config FILE
                              register the trained adapter as a local
                              profile row (idempotent by the adapter
                              file's sha256).
    --status                  rows, digests, the capability line.
    --verify                  counted: rows in = rows out, every
                              base-model digest present, every
                              provenance field present; with a runtime
                              present, every digest matches it.
    --probe                   record the probed capability bits in the
                              machine-bench-style row
                              (state/voice-tierb-probe.json).

Privacy law: pool text never enters this module; the config and the
adapter stay user-local; the rows are learned-state data under
<learned-dir>/state/ (VOICE_LEARNED_DIR moves the dir). Standard
library only at module scope; the runtime adapter loads lazily in the
one runtime branch.
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # humanizer/learn/
PLUGIN_DIR = HERE.parent                        # humanizer/

RUNTIME_ENV = "VOICE_LOCAL_RUNTIME"
FORMAT_VERSION = 1
PROBE_KEY = "voice_adapter"
NEVER_TRAINS_LINE = ("voice-adapter: the plugin never trains anything "
                     "and never ships weights; this wrapper only runs "
                     "your own training entry point.")

REQUIRED_CONFIG = ("entry", "base_model")
REQUIRED_ROW = ("adapter_sha256", "base_model_name", "base_model_digest",
                "registered_at")


# ---- paths (the established env-knob chain) ----------------------------------


def learned_dir():
    """Per-user learned-artifact directory (VOICE_LEARNED_DIR moves it),
    the same contract as voice_store.py learned_dir()."""
    return Path(os.environ.get("VOICE_LEARNED_DIR", PLUGIN_DIR / "learned"))


def state_path():
    """The learned-state chain file for the adapter profile rows."""
    return learned_dir() / "state" / "voice-adapters.json"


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
        return None, ("voice-adapter: no local runtime is configured (set "
                      "%s to an adapter module); the loader cannot check "
                      "the running model." % env_key)
    path = Path(raw).expanduser()
    if not path.is_file():
        return None, ("voice-adapter: the runtime adapter file is absent "
                      "(%s); the loader cannot check the running model."
                      % path)
    try:
        spec = importlib.util.spec_from_file_location(
            "voice_local_runtime_adapter", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:
        return None, ("voice-adapter: the runtime adapter did not load "
                      "(%r); the loader cannot check the running model."
                      % (repr(e)[:80],))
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


# ---- the config (the user's own training inputs) -------------------------------


def read_config(path):
    """(config dict, error line). A missing or broken config is one
    plain line, never a traceback."""
    p = Path(str(path)).expanduser()
    if not p.is_file():
        return None, "voice-adapter: the config file is absent (%s)." % p
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return None, ("voice-adapter: the config did not parse (%r)."
                      % (repr(e)[:80],))
    if not isinstance(data, dict):
        return None, "voice-adapter: the config is not a JSON object."
    return data, None


def validate_config(data):
    """The wrapper's validation law. Returns (ok, line): every required
    field present, the base model digest-keyed (AM-04), the entry point
    and every input on disk. One plain line per refusal."""
    for field in REQUIRED_CONFIG:
        if field not in data:
            return False, ("voice-adapter: the config carries no %r field "
                           "(required)." % field)
    base = data.get("base_model")
    if not isinstance(base, dict):
        return False, ("voice-adapter: the config carries no base_model "
                       "object; nothing registers or runs without the "
                       "model key (the digest law).")
    for field in ("name", "revision_digest"):
        val = base.get(field)
        if not isinstance(val, str) or not val:
            return False, ("voice-adapter: the base_model object carries "
                           "no %s field; nothing registers or runs "
                           "without the model key (the digest law)."
                           % field)
    entry = Path(str(data["entry"])).expanduser()
    if not entry.is_file():
        return False, ("voice-adapter: the training entry point is absent "
                       "(%s)." % entry)
    inputs = data.get("inputs") or []
    if not isinstance(inputs, list):
        return False, "voice-adapter: the config inputs field is not a list."
    for item in inputs:
        if not Path(str(item)).expanduser().exists():
            return False, ("voice-adapter: the config names an absent "
                           "input (%s)." % item)
    return True, ""


# ---- the wrapper (validate, then shell out; the plugin never trains) ------------


def train_from_config(config_path):
    """--train: validate, print the never-trains line, run the user's
    entry point as a child process. Returns (exit_code, lines). The
    plugin writes no weights anywhere."""
    data, line = read_config(config_path)
    if data is None:
        return 3, [line]
    ok, line = validate_config(data)
    if not ok:
        return 3, [line]
    entry = Path(str(data["entry"])).expanduser()
    args = [str(a) for a in (data.get("args") or [])]
    interpreter = data.get("interpreter") or sys.executable
    lines = [NEVER_TRAINS_LINE,
             "voice-adapter: running the user's entry point (%s) with %d "
             "arg(s)." % (entry, len(args))]
    try:
        done = subprocess.run([str(interpreter), str(entry)] + args,
                              capture_output=True, text=True, errors="replace")
    except Exception as e:
        lines.append("voice-adapter: the training entry point did not run "
                     "(%r)." % (repr(e)[:80],))
        return 3, lines
    if done.returncode == 0:
        lines.append("voice-adapter: the training entry point finished "
                     "(exit 0); the adapter file stays wherever your run "
                     "wrote it.")
        return 0, lines
    err = (done.stderr or done.stdout or "").strip().splitlines()
    lines.append("voice-adapter: the training entry point failed (exit "
                 "%d)%s." % (done.returncode,
                             (": " + err[0][:120]) if err else ""))
    return 3, lines


# ---- the loader (register + the refusing checks) --------------------------------


def adapter_sha(path):
    """The full sha256 over the adapter file's bytes (the row key)."""
    return hashlib.sha256(Path(str(path)).expanduser().read_bytes()).hexdigest()


def check_row(row, running_digest=None):
    """The refusing loader law (the voice_steer.py shape): a row with no
    base-model digest fields is refused outright; with a running digest
    given, a mismatch is refused too. Returns (ok, line)."""
    if not isinstance(row, dict):
        return False, "voice-adapter: refused a row that is not an object."
    for field in ("base_model_name", "base_model_digest"):
        val = row.get(field)
        if not isinstance(val, str) or not val:
            return False, ("voice-adapter: refused the adapter row with "
                           "no %s field (the digest law)." % field)
    if running_digest is not None and \
            row["base_model_digest"] != running_digest:
        return False, ("voice-adapter: refused the adapter row (base "
                       "model digest %s does not match the running "
                       "model %s)."
                       % (row["base_model_digest"][:12],
                          str(running_digest)[:12]))
    return True, ""


def read_state():
    """The adapter profile rows (a missing or broken file reads empty;
    nothing here deletes data)."""
    empty = {"format_version": FORMAT_VERSION, "adapters": []}
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
    except Exception:
        return empty
    if not isinstance(data, dict):
        return empty
    if not isinstance(data.get("adapters"), list):
        data["adapters"] = []
    return data


def write_state(data):
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def register_adapter(adapter_path, config_path):
    """--register: the trained adapter becomes a local profile row in
    the learned-state chain (beside the steering vectors). Idempotent
    by the adapter file's sha256. Returns (exit_code, lines)."""
    apath = Path(str(adapter_path)).expanduser()
    if not apath.is_file():
        return 3, ["voice-adapter: the adapter file is absent (%s)."
                   % apath]
    data, line = read_config(config_path)
    if data is None:
        return 3, [line]
    base = data.get("base_model")
    if not isinstance(base, dict) or not isinstance(base.get("name"), str) \
            or not base.get("name") \
            or not isinstance(base.get("revision_digest"), str) \
            or not base.get("revision_digest"):
        return 3, ["voice-adapter: the config carries no base_model name "
                   "or revision_digest; the row refuses to register "
                   "without the model key (the digest law)."]
    row = {
        "format_version": FORMAT_VERSION,
        "adapter_sha256": adapter_sha(apath),
        "adapter_path": str(apath),
        "base_model_name": base["name"],
        "base_model_digest": base["revision_digest"],
        "rank": data.get("rank"),
        "situation": data.get("situation"),
        "registered_at": _utcnow(),
    }
    state = read_state()
    state["adapters"] = [r for r in state["adapters"]
                         if r.get("adapter_sha256") != row["adapter_sha256"]]
    state["adapters"].append(row)
    write_state(state)
    return 0, ["voice-adapter: registered the adapter row (sha256 %s, "
               "base model %s digest %s, situation %s); learned-state "
               "data only."
               % (row["adapter_sha256"][:12], row["base_model_name"],
                  row["base_model_digest"][:12], row["situation"])]


# ---- status / verify ------------------------------------------------------------


def status_lines():
    """The --status lines (rows, digests, the capability line)."""
    lines = ["voice-adapter status:", "state: %s" % state_path()]
    state = read_state()
    rows = state["adapters"]
    lines.append("adapters: %d" % len(rows))
    for row in rows:
        ok, _refusal = check_row(row)
        mark = "ok" if ok else "REFUSED (no digest fields)"
        lines.append("  sha256 %s | base model %s digest %s | rank %s "
                     "situation %s | registered %s | %s"
                     % (str(row.get("adapter_sha256", ""))[:12],
                        row.get("base_model_name", "?"),
                        str(row.get("base_model_digest", ""))[:12],
                        row.get("rank"), row.get("situation"),
                        row.get("registered_at", "?"), mark))
    lines.append(NEVER_TRAINS_LINE)
    mod, caps = load_runtime()
    if mod is None:
        lines.append("voice-adapter: no local runtime is configured (%s "
                     "unset or absent); the loader cannot check the "
                     "running model." % RUNTIME_ENV)
    else:
        bits = ", ".join("%s=%s" % (k, "yes" if caps.get(k) else "no")
                         for k in sorted(caps))
        lines.append("voice-adapter: local runtime present (%s)."
                     % (bits or "no bits declared"))
    return lines


def verify_state():
    """The counted --verify: rows in = rows out, every base-model digest
    present, every provenance field present; with a runtime present,
    every digest must match it (a mismatch is a refusal, exit 3).
    Returns (exit_code, lines)."""
    state = read_state()
    rows = state["adapters"]
    n = len(rows)
    running_digest = None
    matched = None
    mod, _caps = load_runtime()
    if mod is not None:
        try:
            info = mod.model_info() or {}
            running_digest = info.get("revision_digest")
        except Exception:
            running_digest = None
        if not (isinstance(running_digest, str) and running_digest):
            running_digest = None
    prov_ok = 0
    digest_ok = 0
    refusals = []
    for row in rows:
        if isinstance(row, dict) and all(f in row for f in REQUIRED_ROW):
            prov_ok += 1
        ok, refusal = check_row(row, running_digest)
        if ok:
            digest_ok += 1
        else:
            refusals.append(refusal)
        if running_digest is not None and \
                row.get("base_model_digest") == running_digest:
            matched = (matched or 0) + 1
    ok = (prov_ok == n) and (digest_ok == n)
    lines = ["voice-adapter verify: %d adapter row(s) checked" % n,
             "provenance: %d of %d rows carry every required field"
             % (prov_ok, n),
             "digests: %d of %d rows carry the base-model key"
             % (digest_ok, n)]
    if running_digest is not None:
        lines.append("running model: %d of %d rows match the running "
                     "model digest %s"
                     % (matched or 0, n, str(running_digest)[:12]))
    lines.append("result: %s" % ("ok" if ok else "NOT ok"))
    lines.extend(refusals)
    return (0 if ok else 3), lines


# ---- the CLI ----------------------------------------------------------------------


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="voice_adapter.py",
        description="The B2 adapter wrapper + loader: validate the "
                    "user's own training config and shell out to the "
                    "user's entry point; register and check the trained "
                    "adapter as a local profile row (the plugin never "
                    "trains and never ships weights).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--train", dest="do_train", action="store_true",
                       help="validate --config and run the USER's own "
                            "training entry point (the plugin never "
                            "trains)")
    group.add_argument("--register", dest="do_register", action="store_true",
                       help="register the trained adapter as a local "
                            "profile row")
    group.add_argument("--status", dest="do_status", action="store_true",
                       help="rows, digests, the capability line")
    group.add_argument("--verify", dest="do_verify", action="store_true",
                       help="counted rows + provenance + digest checks")
    group.add_argument("--probe", dest="do_probe", action="store_true",
                       help="record the probed capability bits")
    parser.add_argument("--config", dest="config", default=None,
                        help="the user's training config (JSON)")
    parser.add_argument("--adapter", dest="adapter", default=None,
                        help="the trained adapter file")
    args = parser.parse_args(argv)
    if not (args.do_train or args.do_register or args.do_status
            or args.do_verify or args.do_probe):
        print("usage: pick one verb: --train --config FILE | --register "
              "--adapter FILE --config FILE | --status | --verify | "
              "--probe", file=sys.stderr)
        return 2
    if args.do_probe:
        mod, caps = load_runtime()
        write_probe_row(mod, caps)
        if mod is None:
            print("voice-adapter: no local runtime configured; the probe "
                  "row records bits=absent (fail-open).")
        else:
            bits = ", ".join("%s=%s" % (k, "yes" if caps.get(k) else "no")
                             for k in sorted(caps))
            print("voice-adapter: local runtime present (%s); the probe "
                  "row recorded it." % (bits or "no bits declared"))
        return 0
    if args.do_status:
        for line in status_lines():
            print(line)
        return 0
    if args.do_verify:
        code, lines = verify_state()
        for line in lines:
            print(line)
        return code
    if args.do_train:
        if not args.config:
            print("usage: --train needs --config FILE", file=sys.stderr)
            return 2
        code, lines = train_from_config(args.config)
        for line in lines:
            print(line)
        return code
    if not (args.config and args.adapter):
        print("usage: --register needs --adapter FILE and --config FILE",
              file=sys.stderr)
        return 2
    code, lines = register_adapter(args.adapter, args.config)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
