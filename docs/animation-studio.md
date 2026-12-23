# VAgent Animation Studio · 3D 动画工作室

原创系列默认使用[电影动画制作与剧情编排](series-direction.md)。画质沿用《卷卷照相馆》第五集三维修正版和《荒野之心》第一集横屏 Cinema 版。新集先编排动作、因果和镜头衔接，再看静音预演。下面的单集工程与通用脚手架保留各自的制作方式。

跨项目改镜和审片可用[导演工作台](studio-desk.md)。工作台生成的预览、候选片与批注独立保存，正式动画仍按系列制作手册验收。

## Metal 程序化动画

在 macOS 上可用 [Metal 引擎](metal-animation.md) 制作横屏、竖屏或方形几何短片。运行 `vagent animation scaffold --engine metal --out output/Animation-Studio/MyStarCore --auto` 可建立一份带混音的双镜头工程并生成静音预演。后续沿用 `animation direction`、`video-review`、`animation render` 和镜头缓存。已有 Blender 系列继续使用原引擎。

## 跨集复用与动作检查

用 `vagent animation checks` 查可复用的动作和检查方法。建项与预览时看 `build/motion_brief.md`。交付前按[制作经验与实测指南](production-lessons.md)核对具体剪辑。试镜和正片分别验收。

## 《卷卷照相馆》每集发布文案

每集正式 MP4 旁保留一份 `publish_notes.md`。抖音用一句话点出反差，小红书补充值得回看的细节、互动问题和封面短句，YouTube 用英文填写 Title、Tags、Description 和话题。每个平台都要有独立的标题、简介和话题，留住结尾的包袱。命令只写本地文件。

```sh
.venv/bin/vagent animation notes output/Animation-Studio/Curly-Cinema-E04-Seat
.venv/bin/vagent animation notes --draft output/Animation-Studio/Curly-Cinema-E05-Animatic
.venv/bin/vagent animation library
```

- 一次可以传入多个项目目录。正式版按 `rendered.json` 和成片文件配对。分镜用 `animation.json` 与 `preview.mp4`，另写 `publish_notes_draft.md`。
- 新集在制作时参照 [现有各集文案](../src/vagent/animation/curly/posts.py) 新增条目，或在项目目录放一个 `publish_copy.json`。后者优先，内容是单集的字段对象，保留全部字段，`story` 填纯剧名，话题用空格分隔，YouTube Tags 用英文逗号分隔。新增渲染器在成片和清单落盘后调用 `vagent.animation.publishing.write_notes(root)`，打包时收录该文件。
- 缺少专属文案时会用剧情开场起稿并标明待审校。交付前逐项对照成片，补齐中英文文案并复查。自动生成的文件可跟随文案更新，手改过的文件会保留。如需重新生成，先把手改版另存并移出原文件名。刷新作品库时也会为缺少文案的《卷卷照相馆》正式集补写文件。作品库可直接打开文案。

在 VAgent 中，`vagent animation` 制作全屏 3D 故事片，`vagent episode` 继续制作机器人知识视频。原有的 `vagent studio` 和双角色对话流程保留。工作室使用本地命令行生成内容，用浏览器打开作品库和分镜编辑页。文件保存在本机。

## Cinema 3.1 动作喜剧

[第三集制作与动作复用手册](cinema-v31.md) 涵盖跑跳、弹射、道具交互、动作跟拍、分段审片与断点渲染。第三集沿用 Cinema 的横屏无对白流程。

## Cinema 3.0 本地横屏动画

用 [Cinema 制作与归档手册](cinema-v3.md) 和 `vagent animation cinema` 制作《卷卷照相馆》的户外镜头。支持带声音的低分辨率预览、Blender 关键帧工程、断点补帧、单独调色、逐帧审片与离线归档。第一套场景提供雨后和冬日两种试光配置。

## 动物冒险连续剧

使用 [动物冒险动画制作指南](wild-adventure.md) 和 `vagent animation adventure` 从季档案与单集分镜创建工程。《荒野之心》新工程在 `cinema.json` 编排横屏镜头，沿用四足动画、毛发、森林光影和浅水场景。Three.js 有声预演与 `animation pilot` 保留用于旧竖屏工程。以下通用脚手架的动物列表和本地 Kokoro 设置适用于原有普通故事。

## 一键制作

在 VAgent 根目录执行。每一集使用新的空目录。

```bash
.venv/bin/vagent animation scaffold examples/animation/first-star.en.txt \
    --out output/Animation-Studio/FirstStar --auto
.venv/bin/vagent animation library
```

用浏览器打开 `output/Animation-Studio/index.html`。点击封面进入分镜编辑页，点击“播放成片”从片头开始播放。新增工程或重新渲染后，再执行一次 `animation library` 刷新列表。若使用其他根目录，将路径传给 `animation library`。作品库只收录直接子目录中已经生成预览或成片的动画工程。

## 先看分镜，再渲染

```bash
project=output/Animation-Studio/Moonlight
.venv/bin/vagent animation scaffold examples/animation/moonlight.zh.txt \
    --out "$project" --animal rabbit --lang zh
.venv/bin/vagent animation preview "$project"
```

1. 打开工程内的 `studio.html`。预览页显示每个镜头的静帧。完整渲染后，点击任意分镜可定位到影片中的对应时间。
2. 检查旁白与角色分配、表情、出镜人物、场景、动作、机位和停顿。修改“全片角色”会切换所有镜头中的动物。画面显示上次渲染的结果。
3. 修改后点击“导出分镜 JSON”，将下载的文件保存到工程目录。关闭页面前请先导出。再次预览和正式渲染时均传入编辑后的文件路径。

```bash
.venv/bin/vagent animation preview "$project" --board "$project/animation-edited.json"
.venv/bin/vagent animation render "$project" --board "$project/animation-edited.json"
.venv/bin/vagent animation library
```

不传 `--board` 时始终读取原始的 `animation.json`。要重现上次成片的分镜，可传入 `--board "$project/rendered.json"`。预览会更新编辑页和快照。正式渲染会在视频通过检查后替换同语言的 MP4。如需保留多个成片版本，请先另存旧版本。

## 写故事与安排镜头

- 每个工程使用一种语言。输入 UTF-8 文本，第一行可用 `#` 标记片名。中英文各有一份示例，见 [examples/animation](../examples/animation)。双语版本需要各自的文稿和工程。
- 可使用叙述句和带引号的对话。想明确指定声音时，分行写 `小兔：`、`机器人：`、`旁白：` 或 `Fox:`、`Robot:`、`Narrator:`。角色推断存在歧义时，留意命令行提示和 `animation.json` 的 `notes`。
- 工作室按规则匹配台词、动作和场景。当前每片可选狐狸、兔子、小熊中的一种，可与轮式机器人共同出镜。可选森林、草地、日落、月夜四种场景，16 种动作和 7 种机位。执行 `.venv/bin/vagent animation assets` 查看可选值。没有匹配的动作通常使用交谈表演。新物种和道具需要另做 3D 资产与相应的动画。
- `--world` 设置起始环境，后文出现日落、月光等线索时会自动切换。建议每句只写一个主要动作。要精细控制镜头顺序，可直接编辑 JSON 的 `shots` 数组。
- 每个镜头中的 `speaker` 负责发声，`subject` 控制出镜，`performer` 指定表演者。旁白可以讲述小熊指向天空的动作。修理木轮需要两位角色同时出镜。每个角色在全片复用同一套 `voices` 参数。调整镜头时可以复用已有配音。

## 工程文件

| 文件 | 用途 |
|---|---|
| `script_*.txt`、`animation.json` | 原文与初始分镜 |
| `studio.html`、`shots.jpg` | 分镜编辑与镜头总览 |
| `animation_en.mp4` 或 `animation_zh.mp4` | 1080 × 1920、30 fps、H.264 与 AAC，内嵌封面和可见字幕 |
| `captions_*.srt`、`publish_notes.md` | 外挂字幕、发布参考文案 |
| `review.json`、`rendered.json` | 上次成片的技术检查和分镜快照 |
| `build/` | 预览图、逐句配音缓存、时间轴、混音等 |

对外分享只需 MP4。首帧直接显示完整封面，在原有片头内停留 1.6 秒。MP4 也包含 JPEG 封面，供支持内嵌封面的播放器读取。作品库使用的缩略图缓存位于 `build/cover.jpg`。部分平台会自行选取预览帧。

请保留整个工程目录。渲染前会检查各镜头的采样画面，渲染后校验尺寸、帧率、总帧数、音画时长和完整解码。`review.json` 中的 `estimated_alignment` 列出语音时间点使用估算的镜头编号，从 1 开始，建议在编辑页核对这些镜头的字幕。技术检查无法判断每个动作是否完全符合剧情。

## 运行条件

使用已安装 VAgent 的 Mac、对应语言的本地 Kokoro 模型、FFmpeg 和 FFprobe、Node.js 22 及以上版本，以及安装在 `/Applications` 的 Google Chrome。首次准备 Three.js 依赖可在仓库根目录运行 `npm ci --prefix three_robot`。需要指定 Node 路径时设置 `VAGENT_NODE_BIN`。正式渲染默认使用 3 个浏览器工作进程，内存紧张时可用 `--workers 1`。
