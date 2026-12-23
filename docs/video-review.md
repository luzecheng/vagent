# 新片审片与交付

新片按语言验收。每轮检查完整画面和声音，记录问题发生时间、具体表现和改法。同一版本连续两轮通过才可进入下一步。既有交付目录保持原样，系统不会遍历历史成片。将来主动重新交付某个工程时，检查范围仅限本次指定的版本。

## 每轮看什么

预审和终审都要看完全片并听完声音。第一轮重点看动作因果和揭晓顺序，第二轮重点看接触、支撑和构图。两轮都检查音画同步、字幕、声音、画面和动作。本地表单的 `watch_for` 提示本轮重点，实际观察写进 `picture` 和 `sound`。

| 检查项 | 怎样复看 |
|---|---|
| 动作因果 `action_logic` | 跟踪同一物体。以推石解困为例，先看哪块石头卡住蹄子，再看推的是否是那一块，最后看移开后蹄子怎样抽出。 |
| 脚步支撑 `foot_contact` | 慢放转身动作，看哪只脚承重、哪只脚抬起、落在哪里。留意四蹄固定而身体整体旋转、脚底打滑和穿模。 |
| 揭晓时机 `reveal` | 找到角色发现目标的镜头，再往前查背景和画面边缘。区分有意伏笔与机位意外暴露了后面的答案。 |
| 构图与穿帮 `framing`、`visual_glitch` | 从动作开始看到结束，检查四边是否露底、出现黑边或意外切掉头部。 |

关键动作先看连续片段，再逐帧核对接触前、受力时和分离后。发现问题时记录时间点、可见证据和改法。若抽帧或遮挡使关键因果无法判断，标记 `fix` 并说明需要复看的片段。表单和提示能引导审片，实际观察仍取决于审片人或模型能否看清这些帧。

## 横屏系列在高清渲染前审片

《荒野之心》《卷卷照相馆》先按[系列制作说明](series-direction.md)检查静音预演，完成已有的分镜、表演和剧情审核。准备与分镜等长的 48 kHz 双声道 `build/mix.wav`。下列命令中的 `$project` 表示当前单集工程，英文版用 `--lang en`。

```sh
.venv/bin/vagent video-review "$project" --stage preview --lang zh
.venv/bin/vagent animation render "$project"
```

预审把原预演画面和当前混音合成为 `build/series/preview_audio_zh.mp4`，保留原静音预演。审核记录在 `build/preview_review_zh.json` 与同名 Markdown。直接运行正式渲染时也会检查，已有匹配报告时会复用。预演、分镜版本、场景、混音、静音审看记录或绑定的样片变化后需要重新审看。预审发现问题时先改工程、更新预演或混音，再审新版。

正式渲染得到的候选片留在工程里。后期加入字幕、调色、配音或特效后，仍需审听最终导出的正片。其余没有标准预演和混音输入的路线在交付前直接审正片。

## 正片交付

```sh
.venv/bin/vagent video-review "$project" --lang zh
.venv/bin/vagent video-review "$project" --lang en
.venv/bin/python skill/make-video/clean_output.py "$project" --go
```

只执行实际制作的语言。若文件名非标准或同语言有多个版本，审片时用 `--video` 指向准确的 MP4，交付时用 `--zh` 或 `--en` 指定相对于工程的相同文件。动画和自主导演的自动交付入口会先检查已有凭据，必要时调用配置的审片后端。手工整理命令只核验凭据，不会发起审片。所有语言都通过才开始写入成品目录。已有技术验收、动作检查、独立剧情审片和发布文案要求仍然有效。

报告写在工程 `build/video_review_zh.json` 或 Robot 工程 `robot2/review/video_review_zh.json`，另有同名 Markdown。报告记录语言、文件摘要、服务和每轮结论。预演记录、旧版无摘要报告、离线回放和其他语言的报告均不能放行正片。重审开始后旧结论即失效。缺少音轨、全静音、后端异常、输出不完整或返回矛盾都会停止交付。修片后必须重渲并对新文件重新累计通过轮次。使用 `--auto-fix` 可对支持的正片尝试返修。需要改工程脚本时才显式使用 `--agent-fix`。

## 本地审看与外部服务

使用外部后端会将视频或带声代理交给对应服务。只在已获授权时使用。设置 `VAGENT_VIDEO_REVIEW=off` 可关闭自动调用，已核验的当前版本报告仍可使用。自动模式依次查找已配置的 Gemini 和 OpenAI，请求失败时停止。只有明确指定 `--provider agy` 或 `VAGENT_VIDEO_REVIEW=agy` 才使用 agy 审片。关闭严格模式也无法跳过交付检查。

同一工程的审片与交付互斥。系列队列中断后会保留已渲染的文件，恢复时继续审核待交付的语言。重新归档已完成的集数只核验现有记录。工程若有 `motion_plan.json`，交付时还会核对动作实测数据是否对应当前分镜、测量计划和成片。

如果在本地由制作人员或具备音视频能力的制作 Agent 审看，先生成与影片绑定的表单。下面以中文终版为例。预审时两个命令都加 `--stage preview`，使用独立文件名。

```sh
.venv/bin/vagent video-review "$project" --lang zh --template > "$project/review-zh-observations.json"
# 两次完整审看，填好每轮记录后再提交。
.venv/bin/vagent video-review "$project" --lang zh --submit "$project/review-zh-observations.json"
```

保留生成的摘要和阶段。每轮填写审片人或 Agent 名称 `reviewer`、观察秒数 `timestamp_s`、可见画面 `picture`、听到的声音 `sound`、结论 `verdict`（pass 或 fix）、音画同步 `audio_sync_ok`、动作流畅 `motion_smooth_ok` 两个布尔值。问题写入 `flaws` 数组，每项至少提供 `timestamp_s`、`problem` 和 `fix`。通过时问题数组为空。两轮分别记录具体且不同的观察。没有听到音轨时不要签署通过。系统能核对记录与影片的一致性，实际审看由提交人负责。

`--review-json` 仅供开发测试回放，写入单独的 replay 报告。通过回放无法交付。独立审片命令成功返回 0，需返修或轮数未达要求返回 2，服务不可用、资料错误等返回 1。
