#!/bin/bash
# install-macos-launcher.sh - put a double-click launcher on the Desktop.
#
# macOS only, and entirely optional: the launcher is just a convenience wrapper
# around the `gas` command, which you install separately (uv tool install . /
# pipx install .). Nothing here touches your PATH or your shell profile.
#
# Safe to re-run: the Desktop file is overwritten in place.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
SOURCE="$HERE/Genshin Artifact Sheets.command"
TARGET="$HOME/Desktop/Genshin Artifact Sheets.command"

if [ ! -d "$HOME/Desktop" ]; then
  printf 'error: no ~/Desktop on this machine\n' >&2
  exit 1
fi

cp "$SOURCE" "$TARGET"
chmod +x "$TARGET"

printf 'launcher: %s\n' "$TARGET"

if ! command -v gas >/dev/null 2>&1; then
  printf '\nnote: gas is not on your PATH yet. Install it with:\n  uv tool install .\n'
fi

printf '\nDone. Double-click "Genshin Artifact Sheets" on your Desktop.\n'
