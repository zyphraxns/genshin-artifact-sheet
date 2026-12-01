#!/bin/bash
# Genshin Artifact Sheets - double-click launcher (macOS).
#
# Double-click and pick recordings in the dialog, or drop recordings onto this
# file to skip the dialog. Sheets land in "<recording>-sheets" next to the first
# recording, and that folder opens in Finder when the run finishes.
#
# Requires `gas` on PATH - see the Install section of the README
# (`uv tool install .`, or `pipx install .`).
set -u

# Finder-launched windows may not have a login shell environment, so make sure
# the usual install locations are reachable regardless of how this started.
export PATH="$HOME/.local/bin:$HOME/bin:/opt/homebrew/bin:/usr/local/bin:/opt/local/bin:$PATH"

pause_and_exit() {
  printf '\n%s\n' "$1" >&2
  printf '\nPress any key to close this window.\n'
  read -r -n 1 -s || true
  exit 1
}

if ! command -v gas >/dev/null 2>&1; then
  pause_and_exit "error: gas is not on your PATH. Install it first, e.g.  uv tool install ."
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  pause_and_exit "error: ffmpeg is not installed. Install it with:  brew install ffmpeg"
fi

videos=()
dropped_any=0
if [ "$#" -gt 0 ]; then
  dropped_any=1
  for dropped in "$@"; do
    if [ -f "$dropped" ]; then
      videos+=("$dropped")
    else
      pause_and_exit "error: not a file: $dropped"
    fi
  done
fi

if [ "${#videos[@]}" -eq 0 ] && [ "$dropped_any" -eq 0 ]; then
  picked="$(osascript <<'APPLESCRIPT' 2>/dev/null
set theFiles to choose file with prompt "Choose your inventory recording (select several to merge them in order)" with multiple selections allowed
set out to ""
repeat with f in theFiles
  set out to out & POSIX path of f & linefeed
end repeat
return out
APPLESCRIPT
  )" || pause_and_exit "No recording chosen - nothing to do."
  while IFS= read -r line; do
    if [ -n "$line" ] && [ -f "$line" ]; then
      videos+=("$line")
    fi
  done <<< "$picked"
fi

if [ "${#videos[@]}" -eq 0 ]; then
  pause_and_exit "No recording chosen - nothing to do."
fi

first="${videos[0]}"
stem="$(basename "$first")"
stem="${stem%.*}"
OUT="$(dirname "$first")/${stem}-sheets"

printf 'Recording(s): %d\n' "${#videos[@]}"
printf 'Output:       %s\n\n' "$OUT"

gas "${videos[@]}" -o "$OUT"
status=$?

if [ "$status" -ne 0 ]; then
  pause_and_exit "gas exited with status $status - the message above says why." \
    "report.json in the output folder carries the details."
fi

open "$OUT" 2>/dev/null || true
printf '\nDone - sheets are in %s\n' "$OUT"
printf 'Open index.html in that folder to browse the same set in a browser.\n'
printf '\nPress any key to close this window.\n'
read -r -n 1 -s || true
