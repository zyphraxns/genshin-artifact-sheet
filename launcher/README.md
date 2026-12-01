# Launcher (optional, macOS)

A double-click wrapper around the `gas` command, for people who would rather
pick a recording in a dialog than type a command.

It contains **no machine-specific paths**: it calls whatever `gas` is on your
`PATH`, so it works the same on any machine that installed the tool the normal
way.

## Install

Install the tool itself first, then drop the launcher on your Desktop:

```sh
uv tool install .          # makes `gas` available on PATH
./launcher/install-macos-launcher.sh   # optional: Desktop shortcut
```

The launcher resolves `gas` through `PATH`, so it only works with an install route
that puts it there. `uv run gas` and `uvx --from . gas` deliberately do not, and the
launcher says `gas is not on your PATH` if you try.

Nothing here edits your `PATH` or your shell profile. Re-running the script is
safe; it overwrites the Desktop copy.

## Use

- Double-click **Genshin Artifact Sheets**, pick one or more recordings, and the
  sheets appear in `<recording>-sheets` next to the first recording, then open in
  Finder.
- Drop recordings onto the launcher icon to skip the picker. Several files become
  one continuous numbered series, in the order you drop them.

## Why a terminal window stays open

The launcher is a `.command` file, so macOS runs it in Terminal. A run takes
roughly 10-25 s, and the terminal is where the error text lands if something
goes wrong - closing it instantly would hide that.

`osascript` and `.command` are the only macOS-specific pieces; the `gas` command
itself is plain Python and runs anywhere.
