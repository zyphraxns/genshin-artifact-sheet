<h1 align="center">genshin-artifact-sheet</h1>

<p align="center">
Turn a screen recording of your Genshin Impact artifact inventory into numbered PNG sheets.<br>
Nothing is read, so nothing can be misread.
</p>

<p align="center">
  <img src="docs/sheet-page.png" alt="One output sheet: eight artifact detail panels in a four-column grid, each with a numbered header" width="880">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.9%2B-blue.svg" alt="Python 3.9 or newer"></a>
  <a href="README.zh-CN.md">中文说明</a>
</p>

---

[What you get](#what-you-get) · [Why not OCR](#why-not-ocr) · [How it works](#how-it-works) · [Install](#install) · [Usage](#usage) · [Options](#options) · [Limitations](#limitations)

## What you get

One recording of 90 artifacts came out as 12 sheets like the one above. Every cell
carries a number in the order the artifacts appeared, so two people can talk about
"#47" and mean the same thing.

<p align="center">
  <img src="docs/sheet-overview.png" alt="Twelve sheet thumbnails in a grid: the whole 90-artifact recording seen at once" width="880">
</p>

Next to the sheets, the output directory holds:

- `overview.png`: every sheet as a thumbnail, so one glance shows whether something is missing
- `index.json`: the source video and frame number behind each cell
- `report.json`: the detected panel rectangle, how many holds were found, how many duplicates were dropped, how long it took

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
   most 1.5, and a run of at least 4 still frames (0.27 s) is a hold. A resting
   artifact usually shows up as 6 to 8 still frames (0.4 to 0.5 s), so the threshold
   is low enough to catch a quick scroll that barely pauses. The sharpest frame in
   the run wins.
3. **Drop duplicates.** Two panels are the same artifact when less than 0.6% of the
   pixels in their identity band differ by more than 30 gray levels. The identity
   band is the main stat, rarity, level badge and substats, the top 15% to 50% of the
   panel height. One display of an artifact is pixel-identical to the next; two
   different artifacts of the same set and slot always differ on a substat glyph. A
   cheap 123×240 gate skips the full-resolution comparison for obviously different
   panels.
4. **Trim each panel.** The cut is decided per panel, never by a fixed percentage.
   Find the green set-name line, then the first body line that is flush left, which
   is the lore paragraph, and cut just above it.
5. **Lay out.** Fixed columns, ragged rows, short cells leave white space below.

## Install

```sh
git clone https://github.com/zyphraxns/genshin-artifact-sheet.git
cd genshin-artifact-sheet
uv run gas --help
```

`uv` creates the environment and installs numpy and opencv on the first run. Without
uv, use `python -m pip install -e .` and then call `gas` directly.

ffmpeg has to be on `PATH`: `brew install ffmpeg` on macOS, `apt install ffmpeg` on
Debian and Ubuntu.

## Usage

```sh
uv run gas recording.mp4 -o out
```

Several recordings become one continuous numbered series:

```sh
uv run gas day1.mp4 day2.mp4 -o out
```

### Recording tips

- Keep a window size you will keep using. The panel is detected automatically, but a
  stable window avoids surprises.
- Scroll steadily and let each artifact rest for about half a second.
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
| `--fps` | 15 | sampling rate |
| `--columns` | 4 | columns per sheet |
| `--per-sheet` | 8 | cells per sheet |
| `--cell-width` | 460 | cell width in pixels |
| `--max-edge` | 1568 | downscale a sheet so its longer side fits this |
| `--dedup-ratio` | 0.006 | share of strongly differing pixels under which two panels count as the same artifact |
| `--keep-duplicates` | off | disable deduplication |
| `--keep-material`, `--drop-material` | keep | include or skip enhancement material panels |
| `--no-overview` | off | skip `overview.png` |

## Limitations

- The panel is located from geometry, so an unusual UI scale or a hand-edited HUD may
  need `--panel`. Every run prints the rectangle it detected; check that first if the
  sheets look wrong.
- Panels keep the order they appear in. If the recording scrolls back and forth,
  deduplication keeps the first occurrence.
- Deduplication is strict on purpose. Two different artifacts of the same set and slot
  differ only in a few glyphs, and dropping a real artifact is much worse than keeping
  a duplicate.
- The lore text is cut deliberately. To keep it, raise `CUT_MARGIN` in `crop.py` and
  cut at a fixed percentage instead.
- Tested on macOS with one 1920×1200 recording captured through GeForce NOW. Linux and
  Windows should work, since nothing here depends on the OS, but nobody has tried yet.

## License

MIT. See [LICENSE](LICENSE).

Bug reports and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) says
what is useful to send and which rules the code depends on.
