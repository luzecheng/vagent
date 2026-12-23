# VAgent 动物冒险动画制作

续写《荒野之心》先读[四季规划与续写指南](../examples/animation/wildheart/README.md)，再对照当季原稿和上一集结尾。跨季时也要核对上一季的最后一集。

《荒野之心》默认沿用[第一集横屏 Cinema 版](../output/Animation-Studio/WildHeart-S01E01-Cinema/studio.html)的画质。原生 1280×720，30 fps。新工程用 `animation adventure` 读取季档案与编号分镜，保留 `animation.json` 的台词和 `continuity.json` 的前后集状态，在 `cinema.json` 单独编排镜头。按照[剧情和渲染手册](series-direction.md)完成预演、审看与制作。第一集的镜数、片长和遇险事件只属于第一集。

## 新集的双语交付

《荒野之心》每集默认制作中文版和英文版，两版均为横屏 1280×720、30 fps。即使只说“制作下一集”，也按两版交付。用户另有指定时按当次要求执行。

- `animation adventure` 建立中文分镜，中文版沿用现有中文配音。另建同集的 `-EN` 工程，英文旁白和全部角色对白只用本地 Kokoro，离线合成，不自动切换到云端。英文选声参考第二季第一集英文工程 `output/Animation-Studio/S02E01-WildHeart-Cinema-EN/src/record.py` 中的 `CAST`。
- 两版共用本集无字幕画面，分别制作对应语言的片头、片尾、字幕和发布文案。按镜头调整英文台词，保留配乐、环境声和动作音效的时机。
- 两版分别完成[音画审片](video-review.md)后，在 `output/视频成品/荒野之心/` 的同一集目录直接放 `中文版.mp4`、`英文版.mp4` 和一份 `发布文案.md`。中文文案在前，英文在后，用分隔线隔开。保留两边工程中的原始文案。
- 两个工程放在 `output/Animation-Studio/` 下，英文工程名为中文工程名加 `-EN`。两边的系列名、季、集与中文片名保持一致。两版就绪后执行一次 `.venv/bin/python skill/make-video/clean_output.py "$project" --go`，指定其中任一工程即可。只处理本集，保留历史交付目录。

## 复做旧竖屏版

在 VAgent 主目录运行。首次创建时需要一个空目录。已有工程直接从预览步骤开始。下面用单独的复做目录，避免改动首集。

```bash
project=output/Animation-Studio/WildHeart-S01E01-revision
.venv/bin/vagent animation adventure examples/animation/wildheart/season.json --episode 1 --out "$project" --legacy-portrait
.venv/bin/vagent animation preview "$project"
.venv/bin/vagent animation pilot "$project" --workers 3
.venv/bin/vagent animation render "$project" --workers 3
.venv/bin/vagent animation library
```

创建工程不会生成语音。预览、动作选段和正式渲染共享同一目录的语音缓存。使用火山引擎 speech-cli 的标准豆包音色，未缓存的台词与语气指令会发给语音服务。每次新合成前会检查项目 default 的免费额度，无法确认时停止。只改画面请在原工程导出分镜 JSON，然后使用 `preview`、`pilot` 或 `render` 的 `--board 文件名` 参数。不要另建目录后再期待命中原工程的缓存。保留整个 build 目录。

## 旧竖屏版分镜与正式制作

`vagent.wild/1` 的 `preview` 和 `pilot` 用 Three.js 预演，`render` 调用 Blender Cycles，并沿用同一份分镜、台词、动作标记和声音时间轴。两套模型及灯光分别实现，检查最终构图请看 Cycles 帧。旧预演片如需保留，请用独立工程目录。普通故事、家庭故事及机器人视频的渲染方式不变。

- 首集使用 Apple Silicon、Blender 5.3、Metal，依赖 Blender 自带的 Python 与 NumPy。用 `VAGENT_BLENDER` 指定可执行文件。合成使用 ffmpeg 和 macOS 宋体、黑体，必要时用 `VAGENT_WILD_FONT` 指向已安装的中文字体文件。
- [角色](../src/vagent/animation/cycles_wild/cast.py) 由骨骼控制分件模型。每只狼 28 根骨骼，四肢用两段式求解器，眼眉、嘴、耳朵和尾巴可调。原生毛发曲线随骨骼运动，未计算单根毛发动力学。
- [场景](../src/vagent/animation/cycles_wild/scene.py) 与 [河谷](../src/vagent/animation/cycles_wild/valley.py) 在每个采样时间重新求姿态。[浅水模型](../src/vagent/animation/cycles_wild/river.py) 按二维网格求水深和速度，叠加浪尖、漂木与重力飞沫。倒树使用加速和阻尼回弹曲线。雨丝在合成阶段添加。
- 本机首集审片参数为 540×960、每像素 3 个采样、Cycles 降噪。追蝶、警告、奔跑和倒树逐帧计算，其他镜头一拍二，切镜处重新开始。合成时以 Lanczos 放大画面，在 1080×1920 画布上排版字幕、片名和下集悬念，导出 30 fps。可用 `WILD_SAMPLES` 增加渲染采样数。加 `WILD_NATIVE=1` 可将 Cycles 渲染切换到原生 1080×1920。这两个设置都会启用独立的帧缓存，原生整集耗时未实测。
- 保留 `build/frames` 用于续渲。时间轴、渲染源码和采样数相同才复用已完成的帧。已生成的 `WildHeart.blend` 与 `build/river.pc2`、`build/spray.pc2` 应一起移动。工程包含镜头标记、骨骼动画、灯光、相机和水面点缓存。Blender 中可调为原生 1080×1920 重渲。点缓存只存顶点，不含实时泡沫属性。正式版渲染通过脚本构建场景，手动改动请另存副本。字幕、雨丝和声音由 VAgent 后期合成。
- 正片文件为 `animation_zh.mp4`。同时保留 `studio.html`、`shots.jpg`、`review.json`、`captions_zh.srt` 以及时间轴和混音。首集的 `cycles-pilot.mp4` 是从正式渲染缓存截取的动作检查片段。

## 新故事如何复用

1. 复制 [季档案](../examples/animation/wildheart/season.json) 和 [首集分镜](../examples/animation/wildheart/01.json) 到新的故事目录。季档案按集记下起点、终点、伙伴、转折、下集要接住的事件、片尾悬念和亲子讨论。集号连续、上一集终点等于下一集起点、伙伴均有角色条目。程序检查这些结构，创作者仍需判断因果与情绪。
2. 以两位数集号命名分镜文件，例如 `02.json`。设置 series、season、arc、episode、title、theme、question 和 hook，与季档案一致。创建工程会保存本集及上集的状态到 continuity.json。只有剧本而缺少分镜时，系统会停止。后九集的[角色标注稿](../examples/animation/wildheart/scripts.md)用于编写分镜。
3. 每镜给出 text、speaker、world、action、mood、camera、pause。对白和旁白分别占一镜。相邻同说话人可以连读，take_end 控制收束，pause 只给动作和反应留时间。对白用词级时间戳切字幕，并核对实际波形尾端。按角色、文字、指令和语速缓存。亲子问题只写入发布文案。片尾展示 hook。
4. 横屏工程先检查 `cinema.json` 中每次切镜是否交代地形、危险方向与角色的应对。装配好场景后静音审看，重点看支撑脚、遮挡、前进方向和视线。再听有声候选，核对口型、字幕与声画同步。旧版 `pilot` 只在独立竖屏目录运行。
5. 完成分集后期后看 review.json 及实际影片。复核编码、封面、总帧数、音画时长、完整解码、字幕文本和采样帧笔画、逐镜声音时差，并记录主体区域的画面变化。采样检测无法理解故事，也不能证明每一帧都无穿模。首集另用本机语音识别回听，记录在 build/listen.json。

## 首集可用范围

| 部分 | 已实现 | 文件 |
| --- | --- | --- |
| 角色 | 灰风、母狼、墨羽的灌木窥视形态，耳、眉眼、嘴、尾、四肢可动 | [cast.js](../three_robot/engine/animation/wild/cast.js) |
| 环境 | 暖色森林、阴天、风暴、洪水、雨后、回忆、暮色。洪峰使用动态网格、着色器与漂浮物 | [world.js](../three_robot/engine/animation/wild/world.js) |
| 表演 | 追蝶、奔跑、倒树受阻、攀坡、呼唤、依偎、拭鼻等 14 种动作与 11 种机位 | [play.js](../three_robot/engine/animation/wild/play.js) |
| 配音 | 中文旁白渊博小叔 2.0，母狼 VV 2.0。只在首集验证，未使用个人音色 | [wild.py](../src/vagent/animation/wild.py) |
| 声场 | 程序配乐、雨、水流、风、脚步、木头冲击、幼狼呼唤与回声 | [wild_score.py](../src/vagent/animation/wild_score.py) |

表格中的 JS 组件用于快速预演。正式制作使用上文对应的 Blender 组件。墨羽飞行、断桥坍塌、木牙和雪角的造型及各自表演尚待独立试镜。灰风在首集只有呼唤声，未锁定说话音色。

后续制作先复核模型比例、眼神、足部接触与洪水可读性，确认后再给角色和场景做版本标记。现有机器人知识视频、普通动画和家庭故事继续使用各自原流程。
