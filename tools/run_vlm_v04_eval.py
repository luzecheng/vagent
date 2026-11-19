"""Run the local-only V0.4 vision spike over the existing 12-sample dataset."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vagent.qa.semantic import OllamaVisionAdapter, VisualRequest  # noqa: E402


def main() -> None:
    source = ROOT / "output/vlm_spike_2026-11-17/dataset.json"
    out = ROOT / "output/vlm_v04_2026-11-17"
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(source.read_text(encoding="utf-8"))
    adapter = OllamaVisionAdapter("qwen3-vl:2b-instruct")
    results = []
    for index, sample in enumerate(manifest["samples"], 1):
        print(f"[{index}/{len(manifest['samples'])}] {sample['sample_id']}", flush=True)
        frames = [str(ROOT / "output/vlm_spike_2026-11-17" / sample["keyframes"][key])
                  for key in ("before", "mid", "after")]
        request = VisualRequest(
            sample["shot_id"], sample["time"]["mid"], sample["source_narration"],
            sample["storyboard"].get("visual"), sample.get("diagram_plan", {}), sample.get("svg_source", {}), frames,
        )
        judgment = adapter.judge(request)
        results.append({**sample, "model_output": {
            "adapter": adapter.name, "model": adapter.model, **judgment.__dict__
        }, "human_review": sample.get("human_review", {})})
    output = {
        "schema_version": "vlm-v0.4-local",
        "mode": "read_only",
        "model": {"provider": "ollama-local", "name": "qwen3-vl:2b-instruct", "endpoint": "http://127.0.0.1:11434", "temperature": 0},
        "source_dataset": str(source), "sample_count": len(results), "samples": results,
        "evaluation": {
            "model_self_evaluation_is_not_accuracy": True,
            "human_labels_present": False,
            "accuracy": None, "false_positives": None, "false_negatives": None,
            "coverage_note": "模型输出覆盖率仅表示请求返回可解析比较结果，不表示正确率；需 human_review 填标后计算。",
        },
        "limitations": [
            "2B 本地模型的回答需人工复核，不能当作测量准确率。",
            "before/mid/after 关键帧只能支持可见变化证据，不能可靠证明完整动作质量。",
            "所有请求仅发送到 127.0.0.1 Ollama；没有远程或付费 API。",
        ],
    }
    (out / "report.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = ["# VAgent V0.4 Local Vision Evaluation", "", "- Model: `qwen3-vl:2b-instruct` via local Ollama", f"- Samples: {len(results)}", "- Human labels: pending; accuracy/FP/FN are intentionally N/A", "", "| Sample | Shot | Alignment status | Confidence | Evidence |", "|---|---:|---|---|---|"]
    for sample in results:
        j = sample["model_output"]
        details = j.get("details") or {}
        comparison = details.get("comparison", {})
        evidence = str(j.get("evidence", "unknown")).replace("|", "/").replace("\n", " ")[:180]
        rows.append(f"| `{sample['sample_id']}` | {sample['shot_id']} | {comparison.get('alignment', 'unknown')} / {j.get('status')} | {j.get('confidence')} | {evidence} |")
    rows += ["", "## Review policy", "", "Review each before/mid/after frame with the source narration and storyboard. Fill the existing `human_review` fields before computing accuracy, false positives or false negatives."]
    (out / "report.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
