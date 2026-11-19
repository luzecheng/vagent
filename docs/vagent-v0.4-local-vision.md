# VAgent V0.4：Real Local Vision Model Integration

## 结论

本机是 Apple M1、8GB 内存，当前数据卷约 17GiB 可用。选择最小的 Ollama `qwen3-vl:2b-instruct`；没有尝试 4B/8B。Ollama 以 Metal 在 `127.0.0.1:11434` 运行，模型占用约 1.9GB。MLX-VLM 保留为后续备选。

模型和本地运行时依据：[Ollama Qwen3-VL](https://ollama.com/library/qwen3-vl%3A2b-instruct)、[MLX-VLM](https://github.com/Blaizzy/mlx-vlm)。

## 真实证据

* `ollama list`：`qwen3-vl:2b-instruct`，1.9GB，模型 ID `afc393e3572c`。
* Ollama 日志：Apple M1 / Metal，推理服务监听 `127.0.0.1:11434`。
* 单张真实关键帧 smoke test 成功：模型输出了机器人、画架、画作、灯、山、月亮、星星、箭头和中文标签。这证明图片确实进入本地视觉模型；不证明语义准确率。
* 评估集：12 个真实镜头，来自高标准稿 8 个镜头和 Ben 纸船稿 4 个镜头；每个样本有 before/mid/after 三张可复核帧、旁白、Storyboard、diagram plan 和 SVG renderer 来源。

## 接入方式

```bash
PYTHONPATH=src .venv/bin/vagent critic <episode> \
  --video <episode>/robot2/robot2_portrait.mp4 \
  --vision-ollama qwen3-vl:2b-instruct
```

评测命令：

```bash
PYTHONPATH=src python tools/run_vlm_v04_eval.py
```

适配器先独立描述可见内容，再把中点帧、旁白、Storyboard 和 diagram plan 交给比较提示。所有提示词、原始响应、模型名、端点和帧路径都写入 `report.json`。无效 JSON、HTTP 400 或无法由静态帧证明的判断均保留 `unknown`。

## 结果

结果见 [report.json](../output/vlm_v04_2026-11-17/report.json) 和 [report.md](../output/vlm_v04_2026-11-17/report.md)。12 个样本中 4 个返回可解析的比较结果，模型输出覆盖率 4/12（33.33%）；8 个因 HTTP 400 或模型 JSON 不完整保留 unknown。人工标签尚未填写，因此准确率、误报、漏报均为 N/A，而不是 0。

模型输出不能替代人工标注。请在样本的 `human_review` 中填写 visual content、semantic alignment、visual repetition、motion issue、evidence 和 confidence 后，再运行现有评测接口。

## 限制与下一步

本机 Ollama 对一次请求携带多张图返回 HTTP 400，因此比较请求只发送中点帧；before/mid/after 仍保留给人工审查，动作字段不能据此声称已完成视频动作理解。2B 模型还偶发输出格式不完整的 JSON，适配器按 unknown 处理而不猜测。

未调用付费 API、远程服务或生产渲染管线；没有自动修复、远程推送或生产分支修改。下一步应先人工标注这 12 个样本，统计真实准确率、误报和漏报，再增加逐帧单图请求或确认多图兼容后扩大到 20 个含多角色和连续动作的场景。
