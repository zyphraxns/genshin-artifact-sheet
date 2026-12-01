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
git clone https://github.com/zyphraxns/genshin-artifact-sheet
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

CI runs on Linux, macOS and Windows for Python 3.9 and 3.12, and checks only that the
package installs, imports, and that the CLI starts and fails cleanly:

- `gas --version`, `gas --help`
- a missing input file prints `error: ...` and exits 1, with no traceback

That is the whole automation, on purpose. The behaviour that actually matters is
geometric, and a fixture recording would be a multi-megabyte binary in the repository
for a test that is slow and flaky on a shared runner. If you want to add a real suite,
a short clip covering the awkward cases is the useful fixture: a five-line 4-piece
bonus, a single-line 1-piece, a panel that rests for only 2 frames, and the same
artifact shown twice.

## Pull requests

One concern per pull request. If it changes layout, include a before and after
sheet. Say what you measured, not that it looks better.

## 中文

最有用的反馈是一段能让工具出错的录屏，或者一张有一格不对的成品图。这个工具的
承诺是每一格要么对、要么缺失，不会错得不明显，所以坏掉的一格是真 bug。

提 issue 时请带上：系统和 Python 版本、`ffmpeg -version` 第一行、运行输出里那句
检测到的面板矩形、坏掉那一格的截图。加 `--panel` 手动指定矩形后能复现再提，会更
好查。

代码在 `src/genshin_artifact_sheet/`。CI 在 Linux / macOS / Windows 上、Python 3.9 与
3.12 各跑一遍，只验证装得上、导得进、`gas --version` 和 `gas --help` 能跑、缺文件时
输出 `error:` 而不是 traceback。真正要紧的那些行为是几何相关的，拿一段录屏当 fixture
意味着往仓库里塞几十兆二进制、换一个又慢又容易在共享 runner 上抖的测试，所以没做。
想加的话，一段覆盖极端情况的短录屏就是最好的起手式：五行 4 件套、单行 1 件套、只停
2 帧的面板、同一件出现两次。
