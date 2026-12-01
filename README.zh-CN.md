<h1 align="center">genshin-artifact-sheet</h1>

<p align="center">
把原神圣遗物背包的录屏变成带编号的 PNG 拼图。<br>
不读文字，就不会读错。
</p>

<p align="center">
  <img src="docs/sheet-page.png" alt="一张输出的成品页：三列网格里排着六个圣遗物详情面板，每格顶部有编号，页脚写着第几页" width="880">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT 许可证"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.9%2B-blue.svg" alt="Python 3.9 或更新"></a>
  <a href="https://github.com/zyphraxns/genshin-artifact-sheet/actions/workflows/ci.yml"><img src="https://github.com/zyphraxns/genshin-artifact-sheet/actions/workflows/ci.yml/badge.svg" alt="CI 状态"></a>
  <a href="README.md">English</a>
</p>

---

[产物](#产物) · [为什么不用 OCR](#为什么不用-ocr) · [怎么做的](#怎么做的) · [安装](#安装) · [用法](#用法) · [参数](#参数) · [已知限制](#已知限制)

## 产物

一次 90 个条目的背包录屏，出来是 15 张像上面这样的页——其中 88 件圣遗物、2 件强化
材料。每格带编号，按条目出现的顺序排，两个人可以说「#47」指的是同一件。

<p align="center">
  <img src="docs/sheet-overview.png" alt="成品页的缩略图排成网格，15 页共 90 个条目一屏看完" width="880">
</p>

除了这些页，输出目录里还有：

- `overview.png`：每张页的缩略总览，一眼看出有没有漏
- `index.json`：每格的编号、来自视频第几秒、稳定的内容指纹、是否被整块保留；
  `report.json` 还会在重叠可疑时记 `suspected_misses`
- `index.html`：单文件索引页，打开就能按编号和指纹浏览每一格（无外部 JS/CSS）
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
   差不超过 1.5 算静止，连续静止至少 2 帧算一次停留。正常的停留通常是 6 到 8 帧
   （15 fps 下 0.4 到 0.5 秒），门槛压低是为了接住滚得快、几乎没停的那种录屏。
   注意门槛按帧计、不按秒计（见下面的「已知限制」）。段内取最清晰的一帧。
3. **去重。** 两块面板的「身份带」里，灰度差超过 30 级的像素占比低于 0.45%，就判成
   同一件。身份带指主词条、星级、等级徽章和副词条，即面板高度的 15% 到 65%。不同
   分辨率下录到的面板会先归一化到同一画布，所以改窗口大小后重复件仍能对上。同一
   次显示是逐像素一致的；同一套装同一部位的两件不同圣遗物，一定会在某个副词条字形
   上有差异。先用 123×240 的粗比较跳过明显不同的面板，只对候选做全分辨率比对。
4. **逐件裁切。** 裁切点按每一件单独算，不用固定百分比。先找绿色的套装名行，再找
   第一条齐左的正文行，那就是剧情描述，裁在它上面。
5. **排版。** 固定列数，参差行高，短的格子下面留白。

## 安装

这个包还没发到 PyPI，所以每条路都是从 clone 开始：

```sh
git clone https://github.com/zyphraxns/genshin-artifact-sheet
cd genshin-artifact-sheet
```

### 什么都不装，先试一下

只想先看看输出什么样、不想让任何东西进 `PATH` 的话：

```sh
uv run gas recording.mp4 -o out
```

`uv run` 会在 checkout 里建一个 `.venv/`，从那里跑 `gas`。`PATH` 不动，也不会往
系统里装东西，把文件夹删掉就等于全部撤销。代价是你得待在这个目录里，或者指明它在哪：

```sh
uv run --project /path/to/genshin-artifact-sheet gas recording.mp4 -o out
```

`uvx` 是同一思路的单次版，连 `.venv` 都不留：

```sh
uvx --from . gas recording.mp4 -o out
```

`uv run` 和 `uvx` 都会往 uv 的下载缓存里写东西（路径用 `uv cache dir` 看），否则
那约 30MB 的 numpy 和 opencv 安装包每次都得重下一遍。想要「一点都不留」，加
`--no-cache`：它下到临时目录，命令一结束就丢：

```sh
uv run --no-cache gas recording.mp4 -o out
```

### 装成 `gas` 随处可用

```sh
uv tool install .
gas recording.mp4 -o out
```

它会在 `~/.local/bin` 放一个 `gas` 可执行文件，在 `~/.local/share/uv/tools/` 下建一个
给 numpy、opencv 用的私有环境，另外还有 uv 自己的下载缓存。系统自带的 Python 完全
不动。如果 `~/.local/bin` 还不在 `PATH` 里，uv 会把该敲的那一条命令
（`uv tool update-shell`）打印出来。

**这一步是可逆的。** `uv tool uninstall genshin-artifact-sheet` 会把可执行文件和私有
环境一起删掉。唯一撤不回来的是你的 shell 配置文件——而那只有在你亲自跑
`uv tool update-shell` 时才会被改动。

### 每条路各写了什么、怎么撤

| 装法 | 写了什么 | 怎么撤 |
| --- | --- | --- |
| `uv run gas ...` | checkout 里的 `.venv/` | 删掉 checkout |
| `uvx --from . gas ...` | 一份缓存，无任何可执行文件 | `uv cache clean` |
| `uv tool install .` | `~/.local/bin/gas` 和一个私有环境 | `uv tool uninstall <name>` |
| `pipx install .` | `~/.local/bin/gas` 和一个私有环境 | `pipx uninstall <name>` |
| `pip install --user .` | 你的 user site-packages | `pip uninstall <name>` |
| `pip install -e .` | 同上，但是可编辑安装 | `pip uninstall <name>` |

`<name>` 就是 `genshin-artifact-sheet`；user site-packages 在哪儿，可以用
`python -m site --user-site` 打印出来。

如果连 `$HOME` 都不想让碰，可以装进一个临时目录、用 `PYTHONPATH` 指过去——不碰
`PATH`、不碰 site-packages、也就没有要卸载的东西：

```sh
python -m pip install --target /tmp/gas-vendor .
PYTHONPATH=/tmp/gas-vendor python -m genshin_artifact_sheet recording.mp4 -o out
```

不管走哪条路，`PATH` 里都要有 ffmpeg：macOS 用 `brew install ffmpeg`，Debian 和
Ubuntu 用 `apt install ffmpeg`。

## 用法

```sh
gas recording.mp4 -o out
```

多个录屏合并成一套连续编号：

```sh
gas day1.mp4 day2.mp4 -o out
```

不指定 `-o` 时默认输出到当前目录下的 `out/`：`artifacts_NN.png` 拼图、
`overview.png` 总览、`index.json`、`index.html`、`report.json`。

### macOS：双击启动器（可选）

不想敲命令的话，把快捷方式放到桌面：

```sh
./launcher/install-macos-launcher.sh
```

之后双击桌面上的 **Genshin Artifact Sheets**（或者把录屏拖到它上面）。产物会落在
录屏同目录的 `<录屏名>-sheets`，跑完自动打开 Finder。它只是 `gas` 外面的一层
壳，里面没有任何本机专属路径，别人按正常方式装好工具后也能直接用。因为它调的是
`PATH` 上的 `gas`，所以只适用于「装成随处可用」那条路；上面 `uv run` 和 `uvx`
两条路都不会把 `gas` 放进 `PATH`。

### 录制建议

**最关键的一条：每一件都要点开。** 工具看的是右边的详情面板——点一下某件圣遗物，
右边才会显示它的主词条、副词条和套装效果。只滚左边的格子、不点开的话，右边的
面板一直是同一件，工具只会认出一件（或者一件都没有）。所以要一件一件点过去，
每件让详情面板完整显示出来再点下一件。

- 用一个以后不打算改的窗口大小。面板会自动定位，但稳定的窗口少踩坑。
- 匀速往下点，中间不要跳着点，也不要点完再回头。
- 每件让详情面板停稳约半秒，再点下一件。
- 右边要开着圣遗物详情面板，只有左边的格子不够。
- 建议 1600×900 或更大。

### 排序和筛选

录之前先在游戏里排好序、筛好。工具保留面板出现的顺序，录完不再排序。

## 参数

| 参数 | 默认 | 作用 |
| --- | --- | --- |
| `videos...` | 必填 | 一个或多个录屏 |
| `-o, --out` | `out` | 输出目录 |
| `--panel X,Y,W,H` | 自动检测 | 面板矩形，自动检测框错时手动指定 |
| `--fps` | 15 | 采样帧率（见「已知限制」；低于约 10 会漏件） |
| `--columns` | 3 | 每张几列 |
| `--per-sheet` | 6 | 每张几格 |
| `--cell-width` | 492 | 每格宽度（像素） |
| `--max-edge` | 1568 | 整页长边超过此值时缩放 |
| `--keep-duplicates` | 关 | 关掉去重（差异阈值固定为 0.45%） |
| `--keep-material`、`--drop-material` | 保留 | 保留或跳过强化材料面板 |
| `--no-overview` | 关 | 不生成 `overview.png` |

## 已知限制

- 面板是按几何特征定位的，特殊的 UI 缩放或改过的 HUD 可能需要 `--panel`。每次
  运行都会打印检测到的矩形；给定的 `--panel` 若超出视频边界，现在会直接报错拒绝，
  不再静默裁到错误区域。
- 面板按出现顺序排列。录屏来回滚时，去重保留第一次出现的那件。
- **`--fps` 是采样率，不是计时器。** 一次停留至少要采到 2 帧才算数；采样率太低时，
  一闪而过的停留会消失。参考录屏在 15 fps 下临界值约为 10 fps——低于它就会静默
  漏件。加速录屏要把 `--fps` 调高（比如 30）来补偿。`index.json` 里的 `seconds`
  用你传入的 fps 换算，所以请填真实采样率。
- **编号在 `--drop-material` 前后保持稳定。** 材料面板保留编号空位，并在 index.json
  里标 `dropped: true`；剩下的圣遗物编号与 `--keep-material` 时完全一致。`seconds`
  取停留中点（起点 + 长度/2）再除以 fps，接近但不严格等于 `frame / fps`。
- 去重刻意严格，现在也支持跨分辨率。同一套装同一部位的两件不同圣遗物，差别只在
  几个字形上；漏掉一件真圣遗物比多留一件重复糟糕得多。若多段录屏在接缝处重叠，
  那里只露了一半的圣遗物可能多出一格：接缝按时间边界处理，但另一段没有完整版本时
  半格仍可能漏过。`report.json` 会记 `suspected_misses`，拼视频时请看总览页核对。
- 剧情描述是故意裁掉的；因内容撑满面板而整块保留的格子会带 `*` 标记，并在
  `index.json` 里标 `untrimmed: true`。
- 端到端只在 macOS 上、用一份 GeForce NOW 录的 1920×1200 视频验证过。CI 会在
  Linux / macOS / Windows 上安装并跑一遍 CLI，但真实录屏只走过 macOS，所以其他平台
  上的几何结果未经验证。来自 Linux 或 Windows 的报告确实是新信息。

## 许可

MIT，见 [LICENSE](LICENSE)。

欢迎提 issue 和 pull request。[CONTRIBUTING.md](CONTRIBUTING.md) 写了什么信息有用，
以及代码里哪几条规则不能动。
