# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2026-12-01

### Fixed

- Two artifacts that look alike but differ in one substat line were merged into a
  single cell. The hold detector now re-checks the identity band *inside* a still run
  and splits it the moment the panel actually changes, so a run of nearly identical
  artifacts no longer collapses. The same criterion replaces the old whole-band ratio
  in deduplication, which was also merging panels that differed by a single line
  (measured: two different artifacts read 0.0034 against a 0.0045 threshold).
  On the reference recording this recovers 9 cells, 90 → 99.

  The criterion is the peak concentration of changed pixels in a 12×12 window rather
  than their share of the whole band: a changed substat puts ~80–100% of one small
  window into motion, while encoder drift never exceeds ~31% of any window.

### Changed

- The reference recording's true panel count is 99 (97 artifacts + 2 materials), so
  the default 3×6 layout now produces 17 sheets instead of 15.

## [0.2.0] - 2026-12-01

First public release.

### Fixed

- A hold only needs 2 sampled frames instead of 4, so a quick scroll or a lightly
  sped-up recording no longer silently drops artifacts (the cutoff was around 10 fps
  on the reference 15 fps recording).
- Deduplication now normalises panels to a common canvas before comparing, so the same
  artifact recorded at a different window resolution is recognised. The identity band
  extends to 65% of panel height and the duplicate threshold is 0.45%, which together
  catch substat differences below the old 50% band without merging different artifacts.
- `--panel` outside the video bounds is rejected, and bad option values, missing ffmpeg,
  and failed detection exit with a short `error:` line instead of a raw traceback.
- Rerunning into an existing output directory clears stale sheets and indexes first.

### Changed

- Default layout is 3 columns × 6 cells (cell width 492), raising real per-cell pixels
  by roughly 13–29% at the same 1568px sheet limit; pages carry a footer and whole,
  untrimmed panels are marked with `*`.
- `--drop-material` now keeps numbering stable: material slots stay reserved and are
  recorded with `dropped: true` in `index.json`, so “#47” means the same artifact.
- The `--dedup-ratio` flag was removed; use `--keep-duplicates` to disable dedup.
- Install docs are split by how much you are willing to install: a no-install route
  (`uv run`, `uvx`, `uv run --no-cache`), an install route (`uv tool install .`,
  which writes `gas` to `~/.local/bin`), and a table of what each route creates
  and how to undo it. `CONTRIBUTING.md` keeps the `uv sync` route for development.

### Added

- `index.json` items carry `seconds` (hold midpoint ÷ fps) and a stable content
  `fingerprint`, so a cell can be referenced across sampling rates.
- A single-file `index.html` for browsing every cell with its number, seconds, and
  fingerprint.
- `report.json` records `suspected_misses` for suspicious overlaps when joining clips.
- README (EN/中文) and CONTRIBUTING now document the fps semantics, numbering rules,
  and the seam limitation instead of a dead clone link.
- An optional macOS double-click launcher (`launcher/`): pick or drop recordings, sheets
  land next to the recording and open in Finder. It calls whatever `gas` is on `PATH`
  and contains no machine-specific paths, so it works for anyone who installed the tool
  normally.
- A CI workflow that installs the package and exercises the CLI on Linux, macOS and
  Windows, for Python 3.9 and 3.12.

### Known gaps

- Overlapping clips can still yield one extra cell at a seam when an artifact is only
  half visible and has no complete version in the other clip; this is reported, not
  silently dropped.

## [0.1.0] - 2026-12-01

Internal milestone, never published: the tool worked, but only against one recording.

### Added

- Panel auto-detection from the saturated header bar, with `--panel` as a manual
  fallback.
- Still-frame hold detection over an ffmpeg crop pipe, at 15 fps.
- Deduplication across holds and across recordings, keyed on the identity band.
- Per-panel trimming that cuts above the lore paragraph and never into a bonus line.
- Masonry sheets with numbered cell headers, an overview thumbnail, `index.json`
  and `report.json`.
- `--columns`, `--per-sheet`, `--cell-width`, `--max-edge`, `--drop-material`.
- Bilingual README.

### Known gaps

- Verified on one 1920×1200 recording on macOS. Linux and Windows are untested.
- No test suite.
