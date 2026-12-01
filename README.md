# genshin-artifact-sheet

Turn a screen recording of the Genshin Impact artifact inventory into clean,
numbered PNG sheets — **no OCR, no JSON parsing of game text**.

[中文说明](README.zh-CN.md)

## Why

Artifact scanners read the screen with OCR: they locate the detail panel by
finding text, then transcribe every line into a JSON build file. That works
until one character is misread — a `7` taken for a `1`, `HP` taken for `MP` —
and the whole artifact is silently wrong.

This tool does the opposite. It never tries to understand the text. It finds
one artifact panel, crops the part that matters, and arranges many of those
crops into a picture. Wrong-reading is structurally impossible, because
nothing is read: the pixels are the data.

The output is meant to be:

- **sent to a person** — one image, numbers on every cell, scroll and read;
- **handed to a multimodal model** — the text stays at full resolution instead
  of being transcribed into a lossy intermediary.

## What it produces

- `artifacts_00.png`, `artifacts_01.png`, … — 4 columns, 8 panels per sheet,
  one row per group of four, numbered `#1`, `#2`, …
- `overview.png` — every sheet as a thumbnail, for a quick glance
- `index.json` — the order, source video and frame of every cell
- `report.json` — what was detected, how many duplicates were dropped, timing

Each cell keeps **main stat, every substat, the set name, and both the 2-piece
and 4-piece bonus**. The flavour text (the lore paragraph under the bonuses) is
trimmed away, because it takes half the panel and says nothing about the build.

## How it works

1. **Locate the panel.** The detail panel is the only wide, saturated header bar
   in the right half of the frame. Its horizontal extent is the panel width; the
   height follows from the game's fixed panel aspect ratio. Calibration votes
   this rectangle over ~25 evenly spaced frames.
2. **Find the holds.** Only the panel rectangle is piped out of ffmpeg at 15 fps.
   Two consecutive frames are "still" when their mean absolute difference is at
   most 1.5; a run of at least 4 still frames (0.27 s) is a hold. A resting
   artifact typically shows up as 6-8 still frames (0.4-0.5 s); the threshold is
   low because a quick scroll can rest for less. The sharpest frame inside the
   run wins.
3. **Drop duplicates.** Two panels count as the same artifact when less than
   0.6 % of the pixels in their identity band — main stat, rarity, level badge,
   substats, 15 % to 50 % of the panel height — differ by more than 30 gray
   levels. The same display reproduces pixel-for-pixel; two different artifacts
   of the same set and slot always differ on a substat glyph. A cheap 123×240
   gate skips the full-resolution comparison for obviously different panels.
4. **Trim each panel.** The cut is decided per panel, not by a percentage: find
   the green set-name line, then the first body line that is flush left — that
   is the flavour paragraph — and cut just above it.
5. **Lay out.** Fixed columns, ragged rows, short cells leave white space.

## Requirements

- Python 3.9+
- numpy, opencv-python-headless (installed automatically by `uv`)
- `ffmpeg` on `PATH` (`brew install ffmpeg`)

## Usage

```sh
uv run gas recording.mp4 -o out
```

Several recordings merge into one numbered series:

```sh
uv run gas day1.mp4 day2.mp4 -o out
```

### Recording tips

- Use a window size you will keep; the panel is auto-detected, but a stable
  window avoids surprises.
- Scroll steadily and let each artifact rest for about half a second.
- The panel must be open on the right — this is the artifact detail view, not
  the grid alone.
- Recording at 1600×900 or larger is recommended.

### Sorting and filtering

Sort or filter the inventory in game *before* recording. The tool keeps the
order the panels appear in; it does not sort afterwards.

## Options

```
--panel X,Y,W,H     panel rectangle; detected automatically when omitted
--fps 15            sampling rate
--columns 4         columns per sheet
--per-sheet 8       cells per sheet
--cell-width 460    cell width in pixels
--max-edge 1568     downscale a sheet so its longer side fits this
--dedup-ratio 0.006 share of differing pixels under which two panels are the same artifact
--keep-duplicates   disable deduplication
--drop-material     skip enhancement material panels
--no-overview       skip overview.png
```

## Limitations

- The panel is located geometrically, so an unusual UI scale or a custom HUD
  layout may need `--panel`. The rectangle is printed on every run — check it
  if the first sheet looks wrong.
- Panels are ordered by appearance. If the recording scrolls back and forth,
  deduplication keeps the first occurrence.
- Deduplication is deliberately strict. Two different artifacts of the same set
  and slot differ only on a few glyphs, and it is far worse to drop a real
  artifact than to keep a duplicate.
- The flavor text is removed on purpose. If you want it, set
  `CUT_MARGIN` in `crop.py` to a large value and cut at a fixed percentage
  instead.
- Nothing is transcribed. If you need machine-readable stats, this is the wrong
  tool — use an OCR scanner.

## License

MIT. See [LICENSE](LICENSE).
