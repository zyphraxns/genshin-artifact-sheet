<h1 align="center">genshin-artifact-sheet</h1>

<p align="center">
Turn a screen recording of your Genshin Impact artifact inventory into numbered PNG sheets.<br>
Nothing is read, so nothing can be misread.
</p>

<p align="center">
  <img src="docs/sheet-page.png" alt="An output sheet: six numbered artifact detail panels in a 3-column grid, page 1 of 15" width="880">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.9%2B-blue.svg" alt="Python 3.9 or newer"></a>
  <a href="https://github.com/zyphraxns/genshin-artifact-sheet/actions/workflows/ci.yml"><img src="https://github.com/zyphraxns/genshin-artifact-sheet/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="README.zh-CN.md">中文说明</a>
</p>

---

[What you get](#what-you-get) · [Why not OCR](#why-not-ocr) · [How it works](#how-it-works) · [Install](#install) · [Usage](#usage) · [Options](#options) · [Limitations](#limitations)

## What you get

One recording of a 99-entry inventory came out as 17 sheets like the one above — 97
artifacts and 2 enhancement materials. Every cell carries a number in the order the
entries appeared, so two people can talk about "#47" and mean the same thing.

<p align="center">
  <img src="docs/sheet-overview.png" alt="Sheet thumbnails in a grid: 17 pages covering the whole 99-entry recording at a glance" width="880">
</p>

Next to the sheets, the output directory holds:

- `overview.png`: every sheet as a thumbnail, so one glance shows whether something
  is missing
- `index.json`: for each cell its number, seconds into the source video, a stable
  content fingerprint, and whether it was trimmed; `report.json` also records
  `suspected_misses` when overlaps look suspicious
- `index.html`: a single self-contained page to browse every cell with its number and
  fingerprint (no external JS/CSS)
- `report.json`: the detected panel rectangle, how many holds were found, how many
  duplicates were dropped, how long it took

Each cell keeps the main stat, every substat, the set name, and both the 2-piece and
4-piece bonus. The lore paragraph under the bonuses is cut, because it takes up half
the panel and says nothing about the build.

## Why not OCR

Existing artifact scanners work the same way: find the text, transcribe it, hand you
JSON. That is the right shape for a tool that feeds an optimizer website. It also
means one misread digit silently corrupts an artifact, and you usually find out long
after the fact, if at all.

This tool never reads. It finds the detail panel, crops the region that carries the
numbers, and arranges the crops into a picture. A wrong digit cannot appear, because
no digit is interpreted: the pixels are the data.

| Tool | Input | Output | Reads game text |
| --- | --- | --- | --- |
| genshin-artifact-sheet | screen recording | numbered PNG sheets | no |
| Artiscan | screen recording | JSON for Genshin Optimizer | yes |
| yas | live screen or video | JSON | yes |
| Inventory Kamera | game capture | JSON | yes |
| Amenoma | screenshots | JSON | yes |
| genshin-artifact-collage-maker | manual screenshots | PNG collage | no |

The trade is on purpose: you get something a person or a multimodal model can read
directly, and you give up machine-readable stats. If you need numbers in a database,
use one of the OCR tools above.

## How it works

1. **Locate the panel.** The detail panel is the only wide, saturated header bar in
   the right half of the frame. Its horizontal extent gives the panel width; the
   height follows from the game's fixed panel aspect ratio. Calibration votes this
   rectangle over about 25 evenly spaced frames.
2. **Find the holds.** Only the panel rectangle is piped out of ffmpeg, at 15 fps.
   Two consecutive frames count as still when their mean absolute difference is at
   most 1.5, and a run of at least 2 still frames is a hold. A resting artifact
   usually shows up as 6 to 8 still frames (0.4 to 0.5 s at 15 fps), so the threshold
   is low enough to catch a quick scroll that barely pauses. The floor is counted in
   frames, not seconds — see the fps note under Limitations. The sharpest frame in
   the run wins.
3. **Drop duplicates.** Two panels are the same artifact when less than 0.45% of the
   pixels in their identity band differ by more than 30 gray levels. The identity
   band is the main stat, rarity, level badge and substats, the top 15% to 65% of the
   panel height. Panels recorded at different resolutions are first normalised to a
   common canvas, so a duplicate still matches across window-size changes. One display
   of an artifact is pixel-identical to the next; two different artifacts of the same
   set and slot always differ on a substat glyph. A cheap 123×240 gate skips the
   full-resolution comparison for obviously different panels.
4. **Trim each panel.** The cut is decided per panel, never by a fixed percentage.
   Find the green set-name line, then the first body line that is flush left, which
   is the lore paragraph, and cut just above it.
5. **Lay out.** Fixed columns, ragged rows, short cells leave white space below.

## Install

Nothing is on PyPI, so every route starts from a checkout:

```sh
git clone https://github.com/zyphraxns/genshin-artifact-sheet
cd genshin-artifact-sheet
```

### Try it without installing anything

If you want to see the output before letting a tool onto your `PATH`:

```sh
uv run gas recording.mp4 -o out
```

`uv run` builds the environment inside the checkout (a `.venv/` folder) and runs
`gas` from there. Nothing is added to your `PATH`, nothing is installed system-wide,
and deleting the folder undoes all of it. The only cost is that you have to be in that
folder, or point at it:

```sh
uv run --project /path/to/genshin-artifact-sheet gas recording.mp4 -o out
```

`uvx` is the same idea for a single command, without keeping even a `.venv`:

```sh
uvx --from . gas recording.mp4 -o out
```

Both `uv run` and `uvx` still fill `uv`'s download cache (`uv cache dir` prints where),
because otherwise the ~30 MB of numpy and opencv wheels would be fetched again every
time. If you want a run that touches nothing at all, add `--no-cache` — it downloads
to a temporary directory that is discarded when the command exits:

```sh
uv run --no-cache gas recording.mp4 -o out
```

### Install it so `gas` works from anywhere

```sh
uv tool install .
gas recording.mp4 -o out
```

This puts the `gas` executable in `~/.local/bin` and a private environment for numpy
and opencv under `~/.local/share/uv/tools/`. Your system Python is untouched, and uv
keeps its own download cache alongside them. If `~/.local/bin` is not on your `PATH`
yet, uv prints the one command that fixes it (`uv tool update-shell`).

**It is reversible.** `uv tool uninstall genshin-artifact-sheet` removes the
executable and the environment. The single thing it cannot undo is your shell profile,
and that only changes if you run `uv tool update-shell` yourself.

### What each route writes, and how to undo it

| Route | What it creates | Undo |
| --- | --- | --- |
| `uv run gas ...` | `.venv/` inside the checkout | delete the checkout |
| `uvx --from . gas ...` | a cached build, no executable | `uv cache clean` |
| `uv tool install .` | `~/.local/bin/gas` and a private env | `uv tool uninstall <name>` |
| `pipx install .` | `~/.local/bin/gas` and a private env | `pipx uninstall <name>` |
| `pip install --user .` | your user site-packages | `pip uninstall <name>` |
| `pip install -e .` | user site-packages, editable | `pip uninstall <name>` |

`<name>` is `genshin-artifact-sheet`, and `python -m site --user-site` prints the
site-packages directory.

If even `$HOME` is off limits, install into a throwaway directory and point
`PYTHONPATH` at it — no `PATH` entry, no site-packages, nothing to uninstall:

```sh
python -m pip install --target /tmp/gas-vendor .
PYTHONPATH=/tmp/gas-vendor python -m genshin_artifact_sheet recording.mp4 -o out
```

Every route needs ffmpeg on `PATH`: `brew install ffmpeg` on macOS,
`apt install ffmpeg` on Debian and Ubuntu.

## Usage

```sh
gas recording.mp4 -o out
```

Several recordings become one continuous numbered series:

```sh
gas day1.mp4 day2.mp4 -o out
```

Output defaults to `out/` relative to where you run it: `artifacts_NN.png` sheets,
an `overview.png` contact sheet of them, `index.json`, `index.html`, and
`report.json`.

### macOS: double-click launcher (optional)

If you would rather pick the recording in a dialog than type a command, drop the
shortcut on your Desktop:

```sh
./launcher/install-macos-launcher.sh
```

Then double-click **Genshin Artifact Sheets** (or drop recordings onto it). Files go
to `<recording>-sheets` next to the recording and open in Finder when the run ends.
It is a thin wrapper around `gas` and contains no machine-specific paths, so it works
on any Mac that installed the tool the normal way. Because it calls `gas` from your
`PATH`, it is for the install route; the `uv run` and `uvx` routes above never put
`gas` there.

### Recording tips

**The one that matters: open every artifact.** The tool watches the detail panel on
the right, and that panel only changes when you select an artifact — clicking it is
what puts the main stat, substats and set bonus on screen. Scrolling the grid without
selecting anything leaves the same panel in place the whole time, so the run finds one
artifact instead of ninety. Go through them one at a time, letting each detail panel
finish drawing before you move to the next.

- Keep a window size you will keep using. The panel is detected automatically, but a
  stable window avoids surprises.
- Work down the list in one direction. Do not skip around, and do not come back later.
- Let each detail panel rest for about half a second before selecting the next one.
- Keep the artifact detail panel open on the right. The grid alone is not enough.
- 1600×900 or larger is recommended.

### Sorting and filtering

Sort and filter in game before you record. The tool keeps the order the panels appear
in and does not sort afterwards.

## Options

| Option | Default | What it does |
| --- | --- | --- |
| `videos...` | required | one or more screen recordings |
| `-o, --out` | `out` | output directory |
| `--panel X,Y,W,H` | detected | panel rectangle, for when auto-detection picks the wrong box |
| `--fps` | 15 | sampling rate (see Limitations; below ~10 will miss artifacts) |
| `--columns` | 3 | columns per sheet |
| `--per-sheet` | 6 | cells per sheet |
| `--cell-width` | 492 | cell width in pixels |
| `--max-edge` | 1568 | downscale a sheet so its longer side fits this |
| `--keep-duplicates` | off | disable deduplication (the dedup threshold is fixed at 0.45%) |
| `--keep-material`, `--drop-material` | keep | include or skip enhancement material panels |
| `--no-overview` | off | skip `overview.png` |

## Limitations

- The panel is located from geometry, so an unusual UI scale or a hand-edited HUD may
  need `--panel`. Every run prints the rectangle it detected; and a `--panel` outside
  the video bounds is now rejected outright instead of silently cropping the wrong area.
- Panels keep the order they appear in. If the recording scrolls back and forth,
  deduplication keeps the first occurrence.
- **`--fps` is a sampling rate, not a timer.** A hold must last at least 2 sampled
  frames; at low sampling rates a brief pause can disappear. On the reference 15 fps
  recording the cutoff sits around 10 fps — below that, artifacts are silently missed.
  Sped-up recordings need a higher `--fps` (e.g. 30) to compensate. The `seconds` field
  in `index.json` is computed with the fps you passed, so pass the real sampling rate.
- **Numbering is stable across `--drop-material`.** Material panels keep their number
  slot and appear in `index.json` with `dropped: true`; the surviving artifacts keep
  the same numbers as a `--keep-material` run. `seconds` is the midpoint of the hold
  (start + length/2) divided by fps, so it is close to but not exactly `frame / fps`.
- Deduplication is strict on purpose, and now also works across window resolutions.
  Two different artifacts of the same set and slot differ only in a few glyphs, so
  dropping a real artifact is much worse than keeping a duplicate. If multiple
  recordings overlap at a seam, a partly-seen artifact there may produce one extra
  cell: the seam is handled by a time-boundary rule, but a half hold that has no
  complete version in the other recording can still slip through. `report.json`
  records `suspected_misses` for such overlaps; check the overview sheet when joining
  clips.
- The lore text is cut deliberately; a cell kept whole because its content filled the
  frame is marked with `*` and `untrimmed: true` in `index.json`.
- Tested end to end on macOS with one 1920×1200 recording captured through GeForce NOW.
  CI installs the package and runs the CLI on Linux, macOS and Windows, but a real
  recording has only been through the macOS run, so the geometry on other platforms is
  unproven. A report from Linux or Windows is genuinely new information.

## License

MIT. See [LICENSE](LICENSE).

Bug reports and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) says
what is useful to send and which rules the code depends on.
