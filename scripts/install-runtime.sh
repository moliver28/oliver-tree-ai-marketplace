#!/bin/sh
# install-runtime.sh: one-command install/update of the humanizer runtime layer
# (Hermes-style agent host). Idempotent: safe to re-run on every plugin update.
# Replaces the old multi-step manual wiring with three fast steps:
#   1. make sure the marketplace repo is present (shallow clone on first install)
#   2. copy the hash-checked scanner mirror + delegate shims into the hooks dir
#      (timestamped backups of anything overwritten; the runtime-owned
#      voice-gate.py is never overwritten, only bootstrapped-if-absent is out of
#      scope here: see hooks/HOOKS.md)
#   3. run the dirty-block / clean-pass probes and print the wiring stanza
#
# Env overrides: REPO_DIR (default ~/ai-marketplace), HOOKS_DIR (default
# ~/.hermes/agent-hooks). Exit 0 = probes passed, exit 1 = probe mismatch.

set -u
REPO_DIR="${REPO_DIR:-$HOME/ai-marketplace}"
HOOKS_DIR="${HOOKS_DIR:-$HOME/.hermes/agent-hooks}"
LEARNED_DIR="${VOICE_LEARNED_DIR:-$HOME/.hermes/state/humanizer-learned}"

# 1. repo presence (shallow clone keeps first installs quick)
if [ ! -f "$REPO_DIR/humanizer/hooks/voice_tells.py" ]; then
  echo "install-runtime: cloning moliver28/oliver-tree-ai-marketplace (shallow) -> $REPO_DIR"
  gh repo clone moliver28/oliver-tree-ai-marketplace "$REPO_DIR" -- --depth 1 \
    || { echo "install-runtime: clone failed; set REPO_DIR to an existing checkout"; exit 1; }
fi

mkdir -p "$HOOKS_DIR" "$LEARNED_DIR"
STAMP="$(date +%Y%m%dT%H%M%S)"
BACKUPS="$HOME/.hermes/cache/scratch/backup-runtime-$STAMP"

backup() {  # backup <target> : keep the pre-overwrite copy, never clobber silently
  if [ -f "$1" ]; then
    mkdir -p "$BACKUPS"
    cp "$1" "$BACKUPS/$(basename "$1")"
  fi
}

# 2. mirror + shims (single source of truth stays the repo plugin)
for f in voice_check.py voice_tells.py; do
  src="$REPO_DIR/humanizer/hooks/$f"
  dst="$HOOKS_DIR/$f"
  [ -f "$src" ] || { echo "install-runtime: missing $src"; exit 1; }
  if [ -f "$dst" ] && cmp -s "$src" "$dst"; then continue; fi
  backup "$dst"
  cp "$src" "$dst"
  echo "install-runtime: copied ${f%.py}.py mirror"
done

make_shim() {  # make_shim <name> <plugin-rel-dir> <plugin-script>
  name="$1"; reldir="$2"; script="$3"
  dst="$HOOKS_DIR/$name"
  body="#!/usr/bin/env python3
\"\"\"Runtime shim (installed by scripts/install-runtime.sh): delegate to the
marketplace humanizer plugin. The repo is the single source of truth.\"\"\"
import os, sys, runpy
from pathlib import Path

PLUGIN = Path(\"$REPO_DIR/humanizer\")
os.environ.setdefault(\"VOICE_LEARNED_DIR\", \"$LEARNED_DIR\")

if not (PLUGIN / \"$reldir\" / \"$script\").is_file():
    print(\"$name: humanizer plugin not found at\", PLUGIN, file=sys.stderr)
    raise SystemExit(2)

runpy.run_path(str(PLUGIN / \"$reldir\" / \"$script\"), run_name=\"__main__\")
"
  tmp="$(mktemp)"
  printf '%s\n' "$body" > "$tmp"
  if [ -f "$dst" ] && cmp -s "$tmp" "$dst"; then rm "$tmp"; return 0; fi
  backup "$dst"
  mv "$tmp" "$dst"
  echo "install-runtime: wrote shim $name -> $script"
}

make_shim voice-check.py "hooks" "voice_check.py"
make_shim voice-vector-build.py "learn" "voice_vector_build.py" 2>/dev/null || true

# 3. probes: dirty text must fail, clean text must pass (byte-identical contract)
PROBE_DIR="$(mktemp -d)"
printf '%s\n' "Our new solution leverages synergies to unlock stakeholder value and drive impactful outcomes." > "$PROBE_DIR/dirty.txt"
printf '%s\n' "The study finished Friday. Users dropped off at step two of checkout. Next step: a five-user test on step two." > "$PROBE_DIR/clean.txt"

if python3 "$HOOKS_DIR/voice-check.py" --file "$PROBE_DIR/dirty.txt" >/dev/null 2>&1; then
  echo "install-runtime: PROBE FAILED - dirty text passed the scanner"; exit 1
fi
if ! python3 "$HOOKS_DIR/voice-check.py" --file "$PROBE_DIR/clean.txt" >/dev/null 2>&1; then
  echo "install-runtime: PROBE FAILED - clean text did not pass"; exit 1
fi
rm -rf "$PROBE_DIR"

echo "install-runtime: probes pass (dirty blocks, clean passes)"
echo ""
echo "Wiring (if the host has none yet): point the pre-send/pre-write hooks at"
echo "  $HOOKS_DIR/voice-check.py   (standalone scans, render markers)"
echo "and the config-side gate at $HOOKS_DIR/voice-gate.py per hooks/HOOKS.md."
echo "Voice-rules layer (optional): DANEEL_RULES_YAML -> a named-regex YAML;"
echo "learn artifacts resolve at $LEARNED_DIR (VOICE_LEARNED_DIR)."
