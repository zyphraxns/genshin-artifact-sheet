<h1 align="center">genshin-artifact-sheet</h1>

<p align="center">
把原神圣遗物背包的录屏变成带编号的 PNG 拼图。<br>
不读文字，就不会读错。
</p>

<p align="center">
  <img src="docs/sheet-page.png" alt="一张输出的成品页：四列网格里排着八个圣遗物详情面板，每格顶部有编号" width="880">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT 许可证"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.9%2B-blue.svg" alt="Python 3.9 或更新"></a>
  <a href="README.md">English</a>
</p>

---

[产物](#产物) · [为什么不用 OCR](#为什么不用-ocr) · [怎么做的](#怎么做的) · [安装](#安装) · [用法](#用法) · [参数](#参数) · [已知限制](#已知限制)

## 产物

一次 90 件的录屏，出来是 12 张像上面这样的页。每格带编号，按圣遗物出现的顺序排，
两个人可以说「#47」指的是同一件。

<p align="center">
  <img src="docs/sheet-overview.png" alt="十二张成品页的缩略图排成网格，90 件圣遗物一屏看完" width="880">
</p>

除了这些页，输出目录里还有：

- `overview.png`：每张页的缩略总览，一眼看出有没有漏
- `index.json`：每格来自哪个视频、哪一帧
- `report.json`：检测到的面板矩形、找到多少次停留、去掉多少重复、耗时多少

每一格完整保留主词条、全部副词条、套装名，以及 2 件套和 4 件套效果。套装效果下面
那段剧情描述裁掉了，因为它占掉半个面板，和强度无关。

## 为什么不用 OCR

现有的圣遗物扫描器做法都一样：找文字、转成文本、给你 JSON。如果目的是喂给配装
计算器，这个形状是对的。代价是错一个字符就静默毁掉一件圣遗物，而你通常在很久
以后才发现，也可能永远发现不了。

这个工具不读。它找到详情面板，裁下带数值的那块区域，把裁片排成一张图。错误的
数字不可能出现，因为没有任何数字被解释过：像素本身就是数据。

| 工具 | 输入 | 输出 | 是否读游戏文字 |
| --- | --- | --- | --- |
| genshin-artifact-sheet | 录屏 | 带编号的 PNG 拼图 | 不读 |
| Artiscan | 录屏 | 给 Genshin Optimizer 的 JSON | 读 |
| yas | 实时画面或视频 | JSON | 读 |
| Inventory Kamera | 游戏抓屏 | JSON | 读 |
| Amenoma | 截图 | JSON | 读 |
| genshin-artifact-collage-maker | 手动截图 | PNG 拼图 | 不读 |

取舍是故意的：你拿到的是人或者多模态模型能直接读的东西，代价是没有机器可读的
属性。要进数据库的数字，用上面那几个 OCR 工具。

## 怎么做的

1. **定位面板。** 详情面板是画面右半边唯一一条宽的、高饱和标题条。它的水平跨度
   就是面板宽度，高度由游戏固定的面板长宽比推出。标定时在约 25 帧上投票取中位数。
2. **找停留。** 只把面板矩形从 ffmpeg 里流出来，15 fps。相邻两帧的面板区平均绝对
   差不超过 1.5 算静止，连续静止至少 4 帧（0.27 秒）算一次停留。正常的停留通常是
   6 到 8 帧（0.4 到 0.5 秒），门槛压低是为了接住滚得快、几乎没停的那种录屏。段内
   取最清晰的一帧。
3. **去重。** 两块面板的「身份带」里，灰度差超过 30 级的像素占比低于 0.6%，就判成
   同一件。身份带指主词条、星级、等级徽章和副词条，即面板高度的 15% 到 50%。同一
   次显示是逐像素一致的；同一套装同一部位的两件不同圣遗物，一定会在某个副词条字形
   上有差异。先用 123×240 的粗比较跳过明显不同的面板，只对候选做全分辨率比对。
4. **逐件裁切。** 裁切点按每一件单独算，不用固定百分比。先找绿色的套装名行，再找
   第一条齐左的正文行，那就是剧情描述，裁在它上面。
5. **排版。** 固定列数，参差行高，短的格子下面留白。

## 安装

```sh
git clone https://github.com/zyphraxns/genshin-artifact-sheet.git
cd genshin-artifact-sheet
uv run gas --help
```

`uv` 会在第一次运行时建好环境、装好 numpy 和 opencv。不想用 uv 就
`python -m pip install -e .`，之后直接调用 `gas`。

`PATH` 里要有 ffmpeg：macOS 用 `brew install ffmpeg`，Debian 和 Ubuntu 用
`apt install ffmpeg`。

## 用法

```sh
uv run gas recording.mp4 -o out
```

多个录屏合并成一套连续编号：

```sh
uv run gas day1.mp4 day2.mp4 -o out
```

### 录制建议

- 用一个以后不打算改的窗口大小。面板会自动定位，但稳定的窗口少踩坑。
- 匀速滚动，每件停约半秒。
- 右边要开着圣遗物详情面板，只有格子不够。
- 建议 1600×900 或更大。

### 排序和筛选

录之前先在游戏里排好序、筛好。工具保留面板出现的顺序，录完不再排序。

## 参数

| 参数 | 默认 | 作用 |
| --- | --- | --- |
| `videos...` | 必填 | 一个或多个录屏 |
| `-o, --out` | `out` | 输出目录 |
| `--panel X,Y,W,H` | 自动检测 | 面板矩形，自动检测框错时手动指定 |
| `--fps` | 15 | 采样帧率 |
| `--columns` | 4 | 每张几列 |
| `--per-sheet` | 8 | 每张几格 |
| `--cell-width` | 460 | 每格宽度（像素） |
| `--max-edge` | 1568 | 整页长边超过此值时缩放 |
| `--dedup-ratio` | 0.006 | 差异像素占比阈值，低于它算同一件 |
| `--keep-duplicates` | 关 | 关掉去重 |
| `--keep-material`、`--drop-material` | 保留 | 保留或跳过强化材料面板 |
| `--no-overview` | 关 | 不生成 `overview.png` |

## 已知限制

- 面板是按几何特征定位的，特殊的 UI 缩放或改过的 HUD 可能需要 `--panel`。每次
  运行都会打印检测到的矩形，成品不对先看它。
- 面板按出现顺序排列。录屏来回滚时，去重保留第一次出现的那件。
- 去重是刻意严格的。同一套装同一部位的两件不同圣遗物，差别只在几个字形上；漏掉
  一件真圣遗物比多留一件重复糟糕得多。
- 剧情描述是故意裁掉的。想保留就把 `crop.py` 里的 `CUT_MARGIN` 调大，改成按固定
  百分比裁。
- 只在 macOS 上、用一份 GeForce NOW 录的 1920×1200 视频验证过。代码不依赖系统，
  Linux 和 Windows 应该也能跑，但还没人试过。

## 许可

MIT，见 [LICENSE](LICENSE)。

欢迎提 issue 和 pull request。[CONTRIBUTING.md](CONTRIBUTING.md) 写了什么信息有用，
以及代码里哪几条规则不能动。
