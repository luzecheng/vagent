# vagent · 本地代码驱动短视频 Agent

[English](README.md) · 中文

给一段中文文稿，在本地生成中文（视频号）和英文（X / Shorts）两个 9:16 竖屏成片，外加逐字对齐字幕、封面、发布文案和自动检查报告。**只在本地输出文件，从不上传或发布。**

> **[单人知识讲解默认流程](docs/real-pip.md)** 中文版用本人克隆声音，左下角实拍圆窗从首帧到片尾一直显示。英文版用本地 Kokoro 配音，字幕全宽居中，全片不显示头像，也无需人像资产包。插画舞台搭配动态湖景，MuseTalk 为中文全片同步口型。每集的 `中文版.mp4`、`英文版.mp4` 和一份双语 `发布文案.md` 直接放在同一文件夹中。

显式选用机器人舞台时，讲解使用第一版《机器人如何学会做饭》的豆包「渊博小叔 2.0」。中文和英文使用同一音色和各自的语气指令。正式合成需要已登录的火山引擎 `speech-cli`，会将待合成的旁白文字和语气指令发给豆包。程序会先检查免费额度，无法确认额度充足时停止。使用 `--tts fast` 可在本地试听草稿，使用 `--draft` 可跳过语音合成。

## VAgent Studio 导演工作台

双击 [VAgent Studio.command](VAgent%20Studio.command)，或运行 `.venv/bin/vagent studio desk output --open`。在同一页面查看知识片、动画和双人对话。可以试放摄影方案、编辑单镜、连线、登记经验、对比版本和合成候选片。所有修订保存在项目的隐藏目录，保留原始分镜和影片。参阅[工作台、任务与 Agent 接口](docs/studio-desk.md)。

## 机器人公共动作库

湖边 3D 机器人默认[根据中英文讲稿和配音选择动作](docs/robot-motions.md#语义驱动讲解)。运行 `.venv/bin/vagent motion preview output/项目目录 --lang zh` 可以在渲染前检查每句话对应的手势和重音。

[电光踏拍动作索引与使用方法](docs/robot-motions.md)收录了 16 个可复用的八拍动作。运行 `.venv/bin/vagent motion list` 查看动作，或用 `.venv/bin/vagent motion plan pulse_glide pulse_spin --bpm 120` 生成编舞。

## VAgent Animation Studio · 3D 动画工作室

macOS 可选 [Metal 程序化动画](docs/metal-animation.md)。用 `vagent animation scaffold --engine metal --out output/Animation-Studio/MyStarCore --auto` 生成双镜头示例和预演，支持镜头级返修与断点续渲。

[动画工作室](docs/animation-studio.md) 与机器人知识视频并列。给一篇中文或英文故事，生成可编辑的分镜、角色配音、字幕和全屏 3D 竖屏短片。安装完成后在 VAgent 根目录运行。

```bash
.venv/bin/vagent animation scaffold examples/animation/moonlight.zh.txt --out output/Animation-Studio/Moonlight --auto
.venv/bin/vagent animation library
```

用浏览器打开 `output/Animation-Studio/index.html`，可以播放成片或进入分镜编辑页。

## X 参考视频

用 `.venv/bin/vagent x download '帖子链接'` 导入单个帖子中的视频，或用 `.venv/bin/vagent x download --batch links.txt` 批量导入。MP4 和来源记录保存在 `references/x/`，重复素材自动去重。[安装、画质选择与批处理说明](docs/x-download.md)

## 需要什么

- macOS（安装脚本用 Homebrew；Apple 芯片或 Intel 均可）
- Python 3.11–3.13（安装脚本会自动挑选，没有就用 Homebrew 装 3.12）
- 任一本地 Coding Agent（[Claude Code](https://claude.com/claude-code) / Codex / Antigravity，均共享 [skill/make-video/SKILL.md](skill/make-video/SKILL.md) 同一份硬规范）
- Manim（用于渲染月下透明天空舞台 `1000×600 @ 30fps`）
- 约 3 GB 硬盘空间（Kokoro 配音模型、Whisper 回听模型；可选 CosyVoice 2 约 5 GB）

## 安装

```bash
git clone https://github.com/luzecheng/vagent.git
cd vagent
./install.sh                    # ffmpeg、Inter / Noto Sans CJK SC 字体、Python 环境、Kokoro 模型、Whisper、/make-video
./install.sh --with-cosyvoice   # 可选：CosyVoice 中文引擎（约 5 GB，很慢，见下文）
.venv/bin/vagent doctor         # 检查依赖
```

试一下：

```bash
.venv/bin/vagent run tests/fixtures/small_habits.txt
```

机器相关的设置写在 `.env`（不进版本库），例如 Claude 命令行需要走的代理：

```
VAGENT_CLAUDE_PROXY=http://127.0.0.1:7890
```

分镜与英文意译通过本机已登录的 Claude Code 命令行调用，不需要 API key。

## 使用

三种入口，做的事情完全一样（共用同一条流水线）：

### 1. Claude Code 里说一句

```
/make-video 把这篇做成视频：……（贴文稿）
```

Claude 会把文稿原样存到 `scripts/`，在后台运行，结束后用大白话告诉你 report.md 里需要注意什么。需要你决定的事情（例如稿件超长）它会先问你。

### 2. 收件箱（inbox）文件夹

```bash
vagent watch           # 一直开着：往 inbox/ 放 .txt / .md 文稿，自动出片（Ctrl+C 停止）
vagent watch --once    # 只处理现在 inbox 里的文稿，处理完退出
```

| 位置 | 含义 |
|---|---|
| `inbox/` | 把文稿放这里（文件名会成为输出文件夹名，中文可以） |
| `inbox/processing/` | 正在做的 |
| `inbox/done/` | 做完了，成片在 `output/YYYY-MM-DD_<文件名>/` |
| `inbox/paused/` | 需要你决定：看输出文件夹里的 `questions.md` |
| `inbox/failed/` | 出错了：原因在 `inbox/STATUS.md` 和输出文件夹的 `run.log.jsonl` |
| `inbox/STATUS.md` | 最近每篇文稿的结果和位置 |

每篇文稿在独立进程里做：一篇暂停或出错不影响其他文稿。还没写完（文件大小还在变）的文件会等下一轮再处理。

文稿开头可以写设置（没有命令行时用；命令行参数优先）：

```
---
allow_long: true     # 超过 140 秒也完整制作
landscape: true      # 另出英文 16:9 横屏版
disclaimer: on       # 强制加（off = 强制不加）免责声明
---
正文……
```

正文中单独一行 `---` 表示分集：每集各出一套成片，放在 `part1/`、`part2/` …

### 3. 命令行

```bash
vagent run script.txt                       # 文稿文件
vagent run --text "文稿内容"                 # 直接给文字
cat script.txt | vagent run -               # 从 stdin 读
vagent run script.txt --stage audio         # 只做配音 + 字幕（第 ① 阶段）
vagent run script.txt --allow-long          # 超过 140 秒也照常制作，不暂停
vagent run script.txt --disclaimer on|off   # 强制加 / 不加免责声明
vagent check output/<文件夹>                 # 对已有成片重新跑全部检查、重写 report.md（有必须处理的问题时退出码为 1）
vagent audition                             # 中文音色盲听样本
vagent doctor                               # 检查依赖、字体、模型、inbox、/make-video 是否就绪
```

### 额外的画面规划入口（样片）

```bash
vagent visual scripts/xxx.txt --out output/visual_x --seconds 25
```

同一入口输出 `visual_plan.json`（旁白编号、表达意图、组件、内容、动画触发点）和 20–30 秒 `sample.mp4`；
`visual_plan_bound.json` 记录触发点绑定到实际配音时间后的结果。默认使用 `config/local.yaml` 的音色，
快速视觉验证可加 `--tts kokoro`。

结果在 `output/YYYY-MM-DD_<slug>/`：

| 文件 | 内容 |
|---|---|
| `zh_shipinhao.mp4` | 中文版，1080×1920，30fps，H.264 + AAC，中文字幕烧录 |
| `en_x_9x16.mp4` | 英文版，同规格，英文字幕烧录 |
| `en_x_16x9.mp4` | 可选（`--landscape` 或配置 `video.landscape_16x9: true`） |
| `zh.srt`、`en.srt` | 字幕文件 |
| `cover_zh.png`（3:4）、`cover_en.png`（9:16） | 封面。成片开头会先显示封面约 0.5 秒（平台默认用第一帧当缩略图），封面图也嵌在视频文件里当预览图；在 `config/default.yaml` 把 `video.cover_intro_s` 设为 0 可关闭片头封面 |
| `publish_notes.md` | 视频号标题（≤16 字）、简介、话题；X 推文（≤280，按 X 规则计数） |
| `script_zh_final.md`、`script_en_final.md`、`storyboard.json` | 终稿与分镜 |
| `report.md` | 制作报告：最上面是「需要你重点看的地方」（🔴 必须处理 / 🟡 请看一眼），其后是各项检查明细 |
| `contact_sheet_<版本>.png` | 关键帧总览：每个场景一帧，快速扫一眼画面 |
| `build/` | 中间文件：配音、时间轴、混音、回听检查等 |

需要你决定的事情（例如稿件超长）会写进 `questions.md`，任务暂停。**从不自动发布。**

### 出片前自检（机器人版）

机器人版在配音和渲染之前，先检查这一期的输入：

```bash
.venv/bin/vagent episode check output/YYYY-MM-DD_<name> --phase pre-tts
```

- 退出码 `0`：没有必须修的问题（可能有 🟡 提醒）；`1`：有 🔴 必须修；`2`：文件夹或 `storyboard.json` 读不了。
- `--json` 给机器读；`--phase pre-render` 在配音后连时间轴和配音文件一起查。
- 校验器只读，不写文件：检查 storyboard 字段、旁白是否逐字等于原稿、数据红线、镜头 id、机器人姿态与时间轴；无道具模式（`PROPS = []`）直接放行，无需九宫格道具图。

### 月下 Manim 语义组件库（`robotfilm/manim_kit.py`）

为了避免每次手写坐标偏移并保证不同 Agent 出片一致，`robotfilm/manim_kit.py` 提供经过像素校验的 `1000×600` 透明舞台基类（`SkyStageScene`）和 9 种常用逻辑母题积木：
`build_compare_gauges`、`build_ratio_ruin_bar`、`build_two_axis_quadrant`、`build_selective_filter`、`build_checklist_cards`、`build_fork_stress_test`、`build_repeated_game_tracks`、`build_dual_pillars_banner`、`build_three_step_loop`。

### 可选本地 CosyVoice 配音的固定种子与 Whisper 自愈重录

- `config/local.yaml` 中为 CosyVoice 2 锁定随机种子（默认 `seed: 42`），避免 `instruct2` 情绪指令模式下音色飘移。
- 每次合成单句后，若 Whisper 自动回听误差高于阈值（默认 `15%`，如偶发吞字/口吃），系统自动用相邻种子（`seed+1`、`seed+2`、`seed+3`）在热进程内重试并保留误差最低的一版入缓存（可通过 `VAGENT_TTS_ASR_RETRY=0` 关闭）。

### 画面与声音

- 分镜：Claude 从 15 个场景组件中为每句话挑选并填参数，经 schema 和语义校验（开头 3 秒钩子、每句恰好覆盖一次、不连用、数据红线），不通过自动重试。
- 免责声明：关键词规则 + 内容分类，投资 / 加密 / 理财类才在片尾显示 brand.yaml 里的免责文案并附在发布文案中；`--disclaimer on|off` 可强制。
- 混音：人声与成片响度 -16 LUFS。默认**不加背景音乐**；在 `config/default.yaml` 里把 `audio.music` 改成 `true` 可加回程序合成的背景音乐（每篇稿件调式不同，有人声时自动压低，首尾淡入淡出）。
- 字幕与文字全部在安全区内；视频号版本额外避开右侧与底部按钮区。超出画面区的场景会自动缩小字号。

### 自动检查（写进 report.md）

| 检查 | 内容 |
|---|---|
| 时长 | 目标 60–120 秒；英文超过 X 非会员上限 2:20 为 🔴，接近时 🟡；偏长时 Claude 给出删减建议（只建议，不改稿） |
| 规格 | 分辨率、30fps、H.264/yuv420p + AAC、音画轨等长 |
| 音画同步 | 每屏字幕都落在对应句子的发音时间内，首尾对齐，无重叠 |
| 安全区 | 画面文字、字幕、封面全部在安全区内；视频号版额外避开右侧和底部按钮 |
| 缺字 | 所有画面文字、字幕、封面逐字检查字体是否能显示（避免豆腐块） |
| 声音 | 成片响度 -16±1 LUFS、真峰值 ≤ -1 dBTP、无削波、配音中无超过 2 秒的静音 |
| 合规 | 规则扫描保证收益、价格预测、买卖指令、诱导话术；投资 / 加密类再由 Claude 逐句复核。只标出，不改原文 |
| 其他 | 中文口播微调清单、Whisper 回听可能读错的句子、免责声明判断理由、本次自动修正过的地方、分镜表 |

## 配置

四层，后者覆盖前者：`config/default.yaml` → `brand.yaml` → `config/local.yaml` → 命令行参数。

- `brand.yaml`：颜色、字体、水印、免责声明文案、音色、默认时长范围
- `config/default.yaml`：时长规则（目标 60–120 秒，硬上限 140 秒，最多加速 1.1 倍）、背景音乐开关、片头封面时长、停顿、字幕每行字数、LLM 设置
- `config/local.yaml`（可选，不进版本库）：只属于这台电脑的设置，例如改用 CosyVoice 音色

## 配音

每句单独合成再拼接，句间按标点留停顿；Kokoro 直接给出逐音素时长，所以中文每个字、英文每个词都有精确时间，字幕按真实时间切换。
每次配音后用 Whisper 把每句话转回文字和原稿比对（`build/asr_check.md`），自动标出可能读错、漏读的句子。

| 语言 | 默认 | 说明 |
|---|---|---|
| 英文 | Kokoro v1.0 · am_michael | 本地，约 2 秒合成一句 |
| 中文 | Kokoro v1.1-zh · zm_010 | 本地，约 1–2 秒合成一句 |
| 中文（可选） | CosyVoice-300M-SFT · 中文男 | 先 `./install.sh --with-cosyvoice`，再在 `config/local.yaml` 写 `tts: {zh: {provider: cosyvoice, model: cosyvoice-300m-sft, voice: "sft:中文男"}}`。必须跑在 CPU（Apple 芯片的 GPU 上会输出噪声 / 错字），2 分钟配音约 10 分钟，时间轴由 Whisper 对齐得到 |

换引擎：实现 `vagent.tts.base.Provider`（`synth()` 返回音频和逐字/逐词时间），在 `vagent/tts/__init__.py` 注册，然后在配置里改 `tts.zh.provider`。

## 缓存与日志

- 中间产物按内容哈希缓存在 `.cache/`：同一句话、同一音色、同一语速不会重复合成。
- 每次运行写 `run.log.jsonl`（结构化日志）；失败时日志最后一条给出错误和重试方法。重跑同一命令即可，已完成的部分直接复用缓存。

## 测试

```bash
.venv/bin/python -m pytest -q tests
```

## 许可证

[MIT](LICENSE)。配音模型（Kokoro、CosyVoice）、Whisper 和字体（Inter、Noto Sans CJK）由安装脚本从各自官方渠道下载，遵循各自的许可证，本仓库不包含它们。
