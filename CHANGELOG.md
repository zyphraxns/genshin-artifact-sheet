# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-01

First release.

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
