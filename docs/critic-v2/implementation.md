# Critic V2 · 离线审片与局部修复

新增[角色与道具交互预检](prop-preflight.md)。现可在正式出帧前检查指定手部、握持方向、网格接触、交接和释放。下文保留首轮成片验收范围。

2026-12-18 · [改动前审计](README.md) · [架构](design.md) · [HAVE 逐项对应](have.md) · [验收方案](evaluation.md) · [本轮实测记录](validation.json)

**已验证的闭环是同一版影片的局部画面损坏恢复。** 第三集副本的第 800 帧被人为替换为黑帧。系统定位到 33.333–33.375 秒，用 Blender 重算一帧，沿用 1,439 帧，再编码全片。两次独立运行产生相同的候选 MP4 摘要。两次旧门禁都通过，原片 SHA-256 保持不变。候选仍有三项待复核。自动修改剧本、重做表演、重新混音和自动上线均未启用。

## 三项核心设计

| 环节 | 实现 | 证据不足时 |
|---|---|---|
| HAVE 分层评价 | [routing.py](../../src/vagent/qa/v2/routing.py) 按视频、音频、音画一致性、输入条件一致性组织 25 个维度。按创作要求、实际音轨、指定事件和必查编号确定适用项。交付规格、资产绑定及物理检查可单独报告。 | 同时给出适用性、选中依据、执行情况和判定。未选中、未测量、未知和通过分开记录。没有安装或调用 HAVE 模型。 |
| 程序化场景证据 | [project.py](../../src/vagent/qa/v2/project.py) 读取交付分镜、语种和时间轴。[scene.py](../../src/vagent/qa/v2/scene.py) 验证版本、变换、绑定、回读和轨迹。[media.py](../../src/vagent/qa/v2/media.py) 读取最终 MP4 的所有主视频帧、PTS 和首条音轨。[events.py](../../src/vagent/qa/v2/events.py) 核对预期与实测。 | 成片与验收记录不符时隔离历史场景数据。缺少测量、数据过期或只有排程记录时，保留缺测或报错。 |
| 自动修复闭环 | [repair.py](../../src/vagent/qa/v2/repair.py) 生成任务并冻结预期。[cinema_repair.py](../../src/vagent/qa/v2/cinema_repair.py) 调用现有工作流，隔离重渲、复用底片、重新编码、跑旧门禁和 V2 复验。 | 参考版本不明、时钟不符、不可安全局部处理或检查范围缩小时停止。原片不动，候选留档，须人工决定交付。 |

[engine.py](../../src/vagent/qa/v2/engine.py) 汇总技术、语义、动作、角色、叙事和节奏六类结果。[checks.py](../../src/vagent/qa/v2/checks.py) 提供技术和音轨回听检查。Python 可通过 `audit(..., plugins=[...])` 注册受信任的本地函数，参数为项目、已解码媒体、维度清单，返回检查行。插件报错保留其他结果。外部插件目前只能人工复验，自动修复会拒绝该任务。

旧 `critic`、`critic-eval`、动画发布和 Studio 入口保留。修复了旧版 [critic.py](../../src/vagent/qa/critic.py) 的语言、帧区间和无视频流处理，[semantic.py](../../src/vagent/qa/semantic.py) 的镜号与判断方向，以及 [eval.py](../../src/vagent/qa/eval.py) 的标签泄漏和混淆矩阵。重放 6 个双语项目的 73 个英文镜头，全部取到对应英文旁白。这只验证了文本归属。新入口在 [cli.py](../../src/vagent/cli.py) 注册，[命令实现](../../src/vagent/qa/v2/cli.py) 不加载环境文件。生产流程没有新增强制发布条件。

## 从项目根运行

使用工程现有 Python 环境、FFmpeg 和 ffprobe。普通检查不启动 Blender，不调用付费接口。省略 `--out` 时自动创建项目同级 `Critic-V2` 下的唯一目录。指定目录必须尚未存在。以下示例复用本机项目，仓库检出不包含生产媒体。

```sh
g=output/Animation-Studio
.venv/bin/vagent critic-v2 "$g/Curly-V2" \
  --video "$g/Curly-V2/animation_v2_optimized_9s.mp4" \
  --intent examples/critic-v2/slice.json
.venv/bin/vagent critic-v2 "$g/Curly-Cinema-E03" --intent examples/critic-v2/ep03.json
.venv/bin/vagent critic-v2 "$g/Curly-Cinema-E04-Seat" --intent examples/critic-v2/ep04.json
.venv/bin/vagent critic-v2 output/2026-12-14_十年后他还记得你 \
  --video output/2026-12-14_十年后他还记得你/robot2_portrait.mp4 --lang zh --asr base
```

`--asr` 只读取本机已有的 faster-whisper 模型。默认不开启。对旁白按整片和镜头比对转录，低于 0.70 或 0.45 分别提示复核。阈值是工程初值。无对白影片未转录或没有辨出词句时仍保留待听审。`--strict` 在有阻断、疑问或选中的项目未能判定时返回 1。默认只要报告生成成功就返回 0。执行错误返回 2，已执行但未验证通过的候选返回 1。`measured` 只表示当前配置能够判定，不能代替发布许可。

读取 `report.md` 审片，`report.json` 查单项证据，`plan.json` 看任务。报告含媒体摘要、分镜来源、事件、实测起止帧、时间戳、告警、处置建议、维度覆盖和耗时。`confidence` 在未完成概率校准前为 `null`。恢复任务在 `before/` 保存首轮证据，`attempts.json` 保存预算、尝试和复验差异，`candidate-N/qa/` 保存候选检查。质量评价与修复目标分别判定。

## 新剧集如何写检查

1. 在分镜阶段明确每个事件的角色、动作、时窗、允许例外和可独立观察的证据。按分镜给出阈值，避免从当前的表演曲线反推预期。已支持读入镜头的 `critic_events` 与顶层 `critic_relations`，也可在独立的 `critic_intent.json` 或 `--intent` 文件中定义。内嵌检查与外部检查冲突时拒绝运行。
2. 同步维护 `fps`、`board_sha256` 和 `tags`。摘要针对交付版分镜的原始字节，有 `rendered.json` 时优先使用。`required` 可固定 HAVE 编号。时间区间以零起始帧表示，包含开始帧，不含结束帧。`scene_id` 可引用分镜时窗。多个镜头共同涉及的事件用全片帧号。
3. `report.json` 的 `coverage.scene.signal_sources` 列出当次实测轨迹来源。支持 `above`、`below`、相对首帧的 `rise`、`fall` 和容差内 `stable`，可限制连续时长和单帧最大变化。关系按起始帧或左事件结束边界测时差。`allow_black`、`allow_hold` 标注计划黑场和静帧。颜色区域使用归一化左上角与右下角坐标。`audio.rms` 是解码混音的逐帧均方根值。
4. 无事件配置时仍提取分镜、旁白、画面和声音要求。`shot_obligations` 标出哪些镜头缺少可执行规则。当前无法可靠地把任意自然语言自动转换为物理判据。只有人工确认的规则才能给出这部分结论。

可按[第一集局部](../../examples/critic-v2/slice.json)、[第三集](../../examples/critic-v2/ep03.json)和[第四集](../../examples/critic-v2/ep04.json)编写新的配置。下面的通用示例要求某对象上升后两帧内出现混音突增，制作项目须实际导出对应位置曲线。

```json
{
  "fps": 24,
  "tags": {"audio": true, "timed_event": true},
  "events": [
    {"id":"lift","signal":"lead.2","op":"rise","threshold":0.5,"min_frames":3,
     "start_frame":100,"end_frame_exclusive":124,"dimension_id":22},
    {"id":"accent","signal":"audio.rms","op":"rise","threshold":0.04,
     "start_frame":100,"end_frame_exclusive":126,"dimension_id":23}
  ],
  "relations": [
    {"id":"sync","left":"lift","right":"accent","category":"rhythm",
     "min_delay":0,"max_delay":2,"dimension_id":19}
  ]
}
```

## 复现修复

只对已核实的本机 Cinema 3.1 第三、四集工程开放。需要同一磁盘、已验收母版、原始工程、有效帧缓存和 Blender。第一次先仅提供 `--reference` 对照同一剪辑。指定 `--repair` 时会自动以项目母版为参考。必须另外提供受损副本。下例使用本次留存的副本。

```sh
.venv/bin/vagent critic-v2 output/Animation-Studio/Curly-Cinema-E03 \
  --video output/Critic-V2/inputs/damage.mp4 \
  --intent examples/critic-v2/ep03.json --repair --max-attempts 2
```

以缩小到 96×54 或 54×96 后的逐帧 RGB 平均绝对差大于 12 定位明显差异。黑帧本身只触发复核。照片复用、独立插镜和超出 48 帧的修复会被拒绝。渲染只复用经核验的场景、混音和底片。执行协议按单个运行目录限制尝试次数，默认 1，最多 2。仅在超时、中断类 I/O 错误时重试。复验拒绝后不会重复执行同一方案。中途退出留下的日志供排查，未实现跨目录的全局预算或断点续跑。

## 实测与验收边界

| 样本 | 结果 | 结论范围 |
|---|---|---|
| 第一集 9 秒、第三集和第四集原片 | 270 + 1,440 + 1,440 帧。39 个事件、19 条关系均符合配置。每片选中 10 个维度，4 个有检查记录，3 个在已有判据范围内可判定。 | 第一集回弹 F154，眼、眉、嘴、身体、尾巴依次在 F156、158、160、162、166 响应。第三集反向 F791、混音突增 F792。第四集三次模仿均延迟 9 帧，落地和混音突增均在 F1365。 |
| 实片测量数据的内存故障 | 7 种均检出 | 卷毛冻结、梳齿离开、下颌延后、混音延后、反弹消失、模仿抢拍、落地瞬移。验证判据对测量变化的敏感性。 |
| 实际讲解片的音轨变体 | 原旁白匹配率 96.8%，错配降至 7.2%，无音轨与整轨静音分别检出。 | 原片与变体都存在时长、字幕超界告警。原旁白也出现个别镜头低匹配，需听审。 |
| 八类受控 MP4 | 48 例，44 份不同媒体，16 个注入缺陷全检出，32 个对照无目标误报。目标规则准确率、精确率和召回率 100%，误报率 0%，起点平均绝对误差 0 帧。192 秒素材检测约 9.12 秒。 | 两种布局，正常、异常、合法干扰各一组。预先指定区域颜色、时序及能量。缺失状态按预定窗口起点计，关系按右事件起点计。旁白与画面测试用事先标注的可见对象。未获得独立留出集的开放场景准确率。 |
| 局部重渲 | 两次修复及复验分别约 122 秒、146 秒，不含首次检测。候选全片与母版缩略画面的逐帧平均绝对差最大约 0.43。 | 原工程不动。完整资产版本、第三集地面测量的摘要绑定和无对白听审仍待核实。第四集只验证了预检、证据和模拟执行，未实跑整片修复。 |

成片中人物是不是同一角色、道具是否一直握在正确的手里、隐藏表面是否接触、某个声音的真实来源、情绪和剧情美感仍需要更完整的测量或人工复核。摄影机中心点投影不能证明物体未被遮挡。混音能量无法识别具体音效。字幕时间核对未覆盖画面 OCR。下一轮应按母片划分独立留出集，补充对象可见性、角色与道具所有权及分轨声音证据，再决定哪些规则适合自动阻断。

本轮 511 项自动化测试全部通过，其中原有质检 123 项、动画 276 项、V2 专项 112 项。测试文件和用时见[验证记录](validation.json)。复跑受控诊断时，使用新目录保留旧结果。无本地动画素材时实际剧集回放测试会跳过。未配旁白目录时，语义样本按 `script_only` 记录。

```sh
PYTHONPATH=src:. .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_critic_v2*.py
PYTHONPATH=src:. .venv/bin/python tools/critic_v2_benchmark.py \
  --out output/Critic-V2/benchmark-next --narration-root output
```

本机证据位于 `output/Critic-V2/` 下的 `slice`、`ep03`、`ep04`、`voice-final`、`benchmark-02`、`ep03-repair-02` 和 `tests`。后者包含自动化回归日志。`ep03-repair-02/frames.png` 的上排是受损副本，下排是修复结果，从左到右为 F799、800、801。最终比较记录为 `ep03-repair-02/recheck/comparison.json`。
