#!/usr/bin/env bash
# file-query skill installer/updater for end users.
# Copies the skill into your agent skills dir. Idempotent; re-run any time to update.
# Usage: ./install.sh [dest]   (default dest: ~/.zcode/skills/file-query)
set -euo pipefail

src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="${1:-$HOME/.zcode/skills/file-query}"
mkdir -p "$dest/references" "$dest/scripts"
dest="$(cd "$dest" && pwd)"

if [ "$src" = "$dest" ]; then
  echo "source = destination ($src): already the latest copy, nothing to do."
  exit 0
fi

# Dir copies so future files ship automatically; tool-verification.md is repo-side
# evidence per the owner ruling 2026-12-15 and is deliberately NOT installed.
for f in "$src"/references/*; do
  [ "$(basename "$f")" = "tool-verification.md" ] && continue
  cp -f "$f" "$dest/references/"
done
cp -f "$src"/scripts/* "$dest/scripts/"
cp -f "$src/SKILL.md" "$dest/SKILL.md"
cp -f "$src/install.sh" "$dest/install.sh"

echo "installed file-query skill -> $dest"
echo "update path: re-run this script, or pull the repo and re-run, any time."
