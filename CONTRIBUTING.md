# Contributing

The most useful thing you can send is **a recording that breaks it**, or a sheet
where one cell is wrong. This tool's whole promise is that a cell is either right
or missing, never subtly wrong, so a broken cell is a real bug and worth chasing.

## Ways to help

- **A recording that produces the wrong panel, a missed artifact, or a wrong crop.**
  Trim it to a few seconds if you can; even the cropped clip is enough.
- **A sheet with a cell that should not be there**, or one that is missing.
- **Portability.** It has only been run on macOS. A report from Linux or Windows
  is new information.
- **The Chinese README**, which mirrors the English one section by section. If they
  drift apart, that is a bug.

## Reporting a bug

Include:

1. Your OS, Python version, and `ffmpeg -version` first line.
2. The line from the run output that says the detected panel rectangle. Add
   `--panel` with that rectangle and confirm it still goes wrong before you report.
3. A screenshot of the bad cell. The sheet PNG itself is fine.
4. What you expected that cell to be.

If the run crashed, the traceback is enough.

## Development

```sh
git clone <this repository> genshin-artifact-sheet
cd genshin-artifact-sheet

uv sync              # creates .venv with numpy and opencv
uv run gas --help
```

`uv sync` keeps everything inside the checkout, which is what you want while
editing. Compare with `uv tool install .` from the README, which installs an
isolated copy on `PATH` and should be re-run after you change the source.

The package lives in `src/genshin_artifact_sheet/` and has no entry point other
than `cli.py`:

| File | What lives there |
| --- | --- |
| `video.py` | ffmpeg pipe, frame iterator |
| `panel.py` | locating the detail panel in a frame |
| `detect.py` | still-frame holds, sharpness, deduplication |
| `crop.py` | deciding where to cut each panel |
| `sheet.py` | cell headers, masonry layout, page fitting |
| `cli.py` | argument parsing and the run loop |

## Ground rules

- **No OCR, ever.** The moment the tool reads a glyph it inherits the failure mode
  it was built to avoid. If you need machine-readable stats, that is a different
  project.
- **Never cut into a bonus line.** Losing a 4-piece description is worse than
  keeping ten lines of lore. When `crop.py` cannot find a clean cut, it keeps the
  whole panel; keep it that way.
- **Deduplication errs toward keeping.** Two different artifacts of the same set
  and slot differ only in a few glyphs. Dropping a real artifact is far worse than
  keeping a duplicate, so a looser threshold is not an improvement.
- **No fixed percentage crops.** Panels differ in content height by more than 30%.
  Every attempt at a fixed cut either ate a bonus or kept half the lore.

## Tests

There is no test suite yet. If you want to add one, a short recording that covers
the awkward cases is the useful fixture: a five-line 4-piece bonus, a single-line
1-piece, a panel that rests for only 2 frames, and the same artifact shown twice.

## Pull requests

One concern per pull request. If it changes layout, include a before and after
sheet. Say what you measured, not that it looks better.

## 中文

最有用的反馈是一段能让工具出错的录屏，或者一张有一格不对的成品图。这个工具的
承诺是每一格要么对、要么缺失，不会错得不明显，所以坏掉的一格是真 bug。

提 issue 时请带上：系统和 Python 版本、`ffmpeg -version` 第一行、运行输出里那句
检测到的面板矩形、坏掉那一格的截图。加 `--panel` 手动指定矩形后能复现再提，会更
好查。

代码在 `src/genshin_artifact_sheet/`，没有测试套件。想加的话，一段覆盖极端情况的
短录屏就是最好的 fixture：五行 4 件套、单行 1 件套、只停 4 帧的面板、同一件出现
两次。
