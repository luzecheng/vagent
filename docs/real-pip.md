# 单人知识讲解

新建单人讲解、评论和资讯视频时，vagent 以内容画面为主。两版各用独立的音轨、时间线和字幕。

| 版本 | 旁白 | 画面 |
| --- | --- | --- |
| 中文 | 本机克隆本人声音 | MuseTalk 逐帧同步口型。左下角实拍小圆窗从首帧到最后一帧一直显示，停顿时也不消失。字幕排在圆窗旁。 |
| 英文 | 本地 Kokoro 男声 | 全片不显示头像或圆框，字幕利用整行宽度居中。无需加载人像资产包。 |

原有动画、角色对话及明确选择的机器人舞台沿用各自配置。

## 日常制作

在 vagent 根目录操作。下面给出中文单集的检查步骤。双语项目也要单独检查英文版。

```sh
.venv/bin/vagent episode scaffold --text "快递为什么能隔日到？包裹先到分拨中心，再按路线分拣。" --title "包裹的路线" --out output/my-lesson
.venv/bin/python -m story.render output/my-lesson --lang zh --stills --tts final
.venv/bin/python -m robotfilm.robot_story output/my-lesson --lang zh --qa-frames
.venv/bin/python -m robotfilm.robot_story output/my-lesson --lang zh --preview
.venv/bin/python -m robotfilm.robot_story output/my-lesson --lang zh
```

普通脚手架和自动导演都使用 `real_pip`。正式制作仍需完成语音、主画面和[成片审查](video-review.md)。先按手机大小看，再复看字头、停顿和句尾。不要把私人声画发送给未经授权的外部审片服务。

- `storyboard.json` 的 `presenter_voice` 为 `{"zh": "personal_clone", "en": "kokoro"}`。中文在本机使用 Qwen3-TTS 和 03 版参考录音。英文默认使用 Kokoro v1.0 的 `am_michael`，旧工程重新配音时也按语言区分。语音默认提前留 0.25 秒，结束留 0.5 秒，可在分镜里用 `lead_in_s`、`tail_s` 调整。语音生成失败会给出错误。
- 主画面从片头开始。默认内容脚本可按主题精修，也可在 `robot2/beats.py` 指定 `SKY_OVERLAY = {"zh": {"video": "art/main.mp4"}}` 使用自己的主画面。主画面需要覆盖旁白时长。缺少主画面时停止合成。

## 插画与湖景

沿用第二集《同样两小时，为什么有人能做十条视频？》的构图。画幅为 1080×1920，帧率为 25。插画根据新分镜重新设计，把主要动作放在字幕上方。标题用暖白字和朱红色笔触，场景转折可沿用翻页。两版按各自旁白安排动作和字幕。

新建工程的 `background` 默认为 `alpine_lake`。横幅插画下方会自动铺上动态湖景，云层和水面按时间推进。自带完整竖屏构图的主画面保留原背景。自行绘制全屏舞台时可用 `robotfilm.real_pip_lake.paint(t)` 获取第 `t` 秒的湖景，再叠加插画。已经处理好下方字幕对比度的舞台可设置 `"caption_shade": false`。

## 出镜设置

脚手架会在 `robot2/beats.py` 写入以下配置。常规双语制作无需手动设置出镜参数。

```python
ACTOR = "real_pip"
REAL_PIP = {
    "pack": "presenter_46s_v1",
    "background": "alpine_lake",
    "presence": {"zh": "always", "en": "off"},
    "lip_sync": {"zh": "musetalk", "en": "off"},
    "hide": [],
    "repair": [],
}
```

`presence` 可以按语言分别设置，也可以用一个字符串同时指定两版。旧项目缺少这个字段时继续使用 `cutaways`。按语言配置时，未指定的语言也沿用 `cutaways`。

- `always` 让中文实拍圆窗全程常驻，1080 像素宽的画面中直径为 302 像素。旧的 `hide` 记录不会让圆窗消失。长片可以多次使用同一段素材，出镜保持连续。
- `off` 关闭头像和口型修复，字幕自动全宽居中。英文版只需自己的内容画面与旁白。
- `cutaways` 保留旧的选段和避让规则，包括片头、片尾和停顿在内，至少 90% 的帧显示圆窗。只有该模式会使用 `hide`。例如 `"hide": {"zh": ["2.1"]}` 请求在镜头 2 第一条字幕期间隐藏圆窗。超过可隐藏帧数时，计划以 `manual_hide_limited` 标记部分执行的请求。

## 口型同步与复核

中文默认使用 `lip_sync = "musetalk"` 和 `presence = "always"`。程序先从连续实拍镜头中选择底片，再用中文旁白驱动 MuseTalk。处理范围从第一帧到最后一帧，包含片头、字幕间隙、停顿和片尾。保持实拍头部动作和原配音，检查嘴部边缘、闭唇和句末停顿。缺少模型或生成帧时停止合成。

只有需要局部重绘时才改为 `"lip_sync": {"zh": "repair", "en": "off"}`。例如 `"repair": {"zh": ["3.2"]}` 只处理镜头 3 的第 2 条字幕。整数表示整镜头。旧工程缺少 `lip_sync` 时沿用原有修复清单。`lip_sync = "off"` 可保留原实拍口型。英文的 `presence = "off"` 会跳过整个人像处理流程。

修改后复跑画面检查及渲染，无需重配音。预检静帧仍展示原实拍，口型以带声预览和成片为准。核对各版的 `build/real_pip_zh/` 和 `build/real_pip_en/` 目录。

- `plan.json` 记录字幕时间和每帧对应的素材编号。`-1` 表示该帧只显示内容。
- `render_report.json` 记录模式、总帧数、出镜帧数与修复帧数。例如两版各 450 帧，按新默认设置，中文的 `visible_frames` 和 `repaired_frames` 均应为 450，英文两项均应为 0。审看英文版时也要确认没有残留圆框或为头像预留的空位。

## 成品目录

中英文各完成两轮带声审片，核对 `publish_notes_zh.md` 和 `publish_notes_en.md` 或一份共用的 `publish_notes.md`，然后运行 `.venv/bin/python skill/make-video/clean_output.py <工程目录> --go`。每集直接交付三个文件，发布文案中文在前、英文在后。可编辑的独立工程保存在 `vagent/output/制作工程/<项目名>/`。

```text
vagent/output/视频成品/<项目名>/
├── 中文版.mp4
├── 英文版.mp4
└── 发布文案.md
```

## 本机资产

- 中文版使用的画面包位于 `~/musetalk-lab/avatar_packs/presenter_46s_v1`。原片共 1,168 帧，25 帧/秒。锁定从 790 到 1167 的 378 帧连续镜头（15.12 秒），采用包内固定裁切，检查字幕安全边界。首次测量口型在本地 CPU 运行，可重建的开合数据缓存在 `~/.cache/vagent/real_pip`。
- 中文版直接使用本机独立环境中的 MuseTalk 1.5，读取相同源帧的 VAE 编码和 BiSeNet 遮罩，优先使用 FP16 权重。英文版无需加载模型。
- 中文克隆声音的参考资料目录为 `~/musetalk-lab/voice_packs/presenter_03`，包含参考音频、对应文字、模型和 MLX 环境。可用 `VAGENT_PERSONAL_VOICE_DIR` 或 `VAGENT_PERSONAL_VOICE_PYTHON` 指向本机其他安装路径。永久音色包缺失时停止配音，防止自动选用旧试验音色。素材不要提交到代码仓库。
- 要制作机器人版，可在新建时明确选择 `--actor cycles_lakeside`。旧版双语圆窗渲染入口已退役。保留旧工程的原始分镜和成片，需要改版时从原稿新建 `real_pip` 工程。
