# vagent V0.3：Semantic Visual Critic

## 现有能力审查

V0.2 已提供 MP4 流、音视频时长、字幕时间轴、音频电平、抽样帧相似度和 JSON/Markdown 报告。现有语义数据已经足够形成第一层 source audit：`storyboard.json` 提供旁白和视觉意图，`robot2/review/diagram_plan_*.json` 提供 concept、relation、motif、labels、actions 和 arrow policy，`scene_plan.json` 提供角色/对象连续性。

当前 SVG 并不是输出目录中的独立 `.svg` 文件。实际绘制路径在 `robotfilm/svg_diagrams.py`，图标路径来自 `src/vagent/render/icons/*.svg`，具体镜头的语义参数来自 `diagram_plan_*`。因此本轮把“SVG 源码”表示为 renderer source + diagram plan，而不是假装存在逐帧 SVG 文件。

## 模型调查与接入方案

本机检查结果：有 PyTorch，但没有 `transformers`、`ollama`、`llama_cpp` 或 OpenCLIP；仓库现有 Claude CLI 只被封装成无工具的结构化文本接口，不能在本轮安全地断言其支持图片理解。没有调用付费 API，也没有改动模型配置。

新增 `VisualModelAdapter` 协议：

* `UnavailableVisionAdapter`：默认路径，提交关键帧但返回 `unknown`。
* `JsonVisionAdapter`：只读本地审核 JSON，供人工标注、离线模型或未来本地 VLM 接入；不联网。
* 后续可增加 Ollama、llama.cpp、Transformers 或经授权的服务适配器，不改变 Critic 报告接口。

设计审计和渲染审计分开：设计审计可以确定地发现 plan 的越界、无依据箭头或语义不完整；渲染审计只有视觉模型或人工审核证据才可以判断“画面是否真的表达了概念”。

## 调用

默认只读审查：

```bash
PYTHONPATH=src .venv/bin/vagent critic <episode> \
  --video <episode>/robot2/robot2_portrait.mp4
```

离线审核结果注入（仍不调用网络）：

```bash
PYTHONPATH=src .venv/bin/vagent critic <episode> \
  --video <episode>/robot2/robot2_portrait.mp4 \
  --vision-json reviewed_judgments.json
```

评测：

```bash
PYTHONPATH=src .venv/bin/vagent critic-eval \
  <episode>/quality_critic_robot2_portrait.json \
  tests/fixtures/semantic_eval_robot2026.json \
  --out <episode>/semantic_eval_report
```

## 真实视频评测

对 `2026-11-17_高标准与创造过程/robot2_portrait.mp4` 建立了 6 个镜头人工标注和 4 对重复告警标注：

* 设计语义准确率：6/6；没有设计误报或漏报。这个指标只证明 Storyboard/diagram plan 自洽，不证明像素语义正确。
* 渲染语义覆盖率：0/6；6 条全部主动 abstain，准确率记为 N/A，而不是 0%。
* 重复告警：4/4 为误报。人工复核认为这些镜头仍有图解分阶段、角色移动、字幕推进或有意保持构图；这说明 V0.2 的像素相似度只能作为复核提示。
* 漏报：本小集没有已知的“无意义重复”样本，不能据此声称漏报率为零。

结果文件：`semantic_eval_report.json` 和 `semantic_eval_report.md`。

## 失败案例与限制

* 静态关键帧不能证明动作是否缺失；动作判断仍为 `unknown`，除非未来适配器读取连续帧并给出证据。
* 单一夜景机器人风格样本过小，不能代表实拍、人物、多角色或复杂道具场景。
* 当前没有 OCR，不能验证 MP4 中实际烧录的标签是否与 plan 一致。
* source plan 自洽可能掩盖渲染器实现错误；这正是后续视觉模型/人工逐镜头评测要覆盖的部分。
