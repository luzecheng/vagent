"""Build a read-only human-review dataset from existing rendered episodes."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

from vagent.qa.semantic import UnavailableVisionAdapter, VisualRequest


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "vlm_spike_2026-11-17"
SELECTION = [
    *[("high", i) for i in range(1, 9)],
    *[("boat", i) for i in (2, 4, 5, 6)],
]
EPISODES = {
    "high": ROOT / "output/2026-11-17_高标准与创造过程",
    "boat": ROOT / "output/2026-11-16_ben-paper-boat",
}
VIDEOS = {
    "high": "robot2/robot2_portrait.mp4",
    "boat": "robot2/robot2_en_landscape.mp4",
}


def load_episode(kind: str):
    folder = EPISODES[kind]
    board = json.loads((folder / "storyboard.json").read_text(encoding="utf-8"))
    timeline_name = "timeline_en.json" if kind == "boat" else "timeline.json"
    timeline = json.loads((folder / timeline_name).read_text(encoding="utf-8"))
    plan_path = folder / "robot2/review" / ("diagram_plan_en.json" if kind == "boat" else "diagram_plan_zh.json")
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    plans = {int(row["shot_id"]): row for row in plan.get("plans", [])}
    timed = {int(row["id"]): row for row in timeline["shots"]}
    sources = {int(row["id"]): row for row in board["shots"]}
    return folder, board, timed, sources, plans, plan_path


def frame(video: Path, time_s: float, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{time_s:.3f}", "-i", str(video),
                    "-frames:v", "1", "-q:v", "3", str(target)], check=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    samples = []
    adapter = UnavailableVisionAdapter()
    for index, (kind, shot_id) in enumerate(SELECTION, 1):
        folder, board, timed, sources, plans, plan_path = load_episode(kind)
        shot = timed[shot_id]
        source = sources[shot_id]
        start, end = float(shot["start"]), float(shot["end"])
        midpoint = start + (end - start) * 0.5
        before = start + (end - start) * 0.25
        after = start + (end - start) * 0.75
        stem = f"sample_{index:02d}_{kind}_shot{shot_id}"
        video = folder / VIDEOS[kind]
        paths = {
            "before": OUT / "frames" / f"{stem}_before.jpg",
            "mid": OUT / "frames" / f"{stem}_mid.jpg",
            "after": OUT / "frames" / f"{stem}_after.jpg",
        }
        for key, value in (("before", before), ("mid", midpoint), ("after", after)):
            frame(video, value, paths[key])
        request = VisualRequest(shot_id, midpoint, shot.get("narration"), source.get("visual"),
                                plans.get(shot_id, {}),
                                {"renderer": "robotfilm/svg_diagrams.py", "plan_path": str(plan_path),
                                 "motif": plans.get(shot_id, {}).get("motif"),
                                 "labels": plans.get(shot_id, {}).get("labels", []),
                                 "actions": plans.get(shot_id, {}).get("actions", [])},
                                [str(p.relative_to(OUT)) for p in paths.values()])
        judgment = adapter.judge(request)
        samples.append({
            "sample_id": stem, "episode": str(folder.relative_to(ROOT)), "video": str(video.relative_to(ROOT)),
            "language": "en" if kind == "boat" else "zh", "shot_id": shot_id,
            "time": {"start": start, "mid": midpoint, "end": end},
            "source_narration": shot.get("narration"),
            "storyboard": {"act": source.get("act"), "visual": source.get("visual"),
                           "quote": source.get("quote"), "diagram": source.get("diagram_en" if kind == "boat" else "diagram_zh")},
            "diagram_plan": plans.get(shot_id, {}),
            "svg_source": request.svg_source,
            "keyframes": {key: str(path.relative_to(OUT)) for key, path in paths.items()},
            "motion_evidence": "before/mid/after frames are provided; static frames cannot establish animation correctness",
            "model_output": {"adapter": adapter.name, **judgment.__dict__},
            "human_review": {
                "visual_content": "",
                "semantic_alignment": "",  # aligned | partial | mismatch | unknown
                "visual_repetition": "",   # meaningful | meaningless | unknown
                "motion_issue": "",        # supported_issue | no_issue | unknown
                "evidence": "",
                "confidence": "",           # high | medium | low
                "reviewer": "",
            },
        })
    manifest = {
        "schema_version": "vlm-spike-v0.1",
        "purpose": "human-reviewable visual understanding spike; no production changes",
        "model_audit": {
            "local_model": "none with image understanding detected",
            "installed": ["torch 2.14.1", "Pillow 13.0.0", "faster-whisper 1.2.1"],
            "missing": ["transformers", "ollama", "llama_cpp", "open_clip"],
            "configured_service": "Claude Code CLI exists, but this spike did not invoke it; current vagent wrapper is text-only and no image capability was verified.",
            "paid_api_called": False,
        },
        "selection": {"count": len(samples), "episodes": sorted({row["episode"] for row in samples})},
        "samples": samples,
        "evaluation_policy": {
            "model_self_evaluation_is_not_accuracy": True,
            "unknown_is_allowed": True,
            "motion_requires_temporal_or_human_evidence": True,
        },
    }
    (OUT / "dataset.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# VAgent Visual Understanding Spike", "", "## 使用说明", "",
             "这是人工评测模板，不是模型自评准确率。请逐条查看 before/mid/after 关键帧，结合旁白、Storyboard 和 diagram plan 填写 human_review。", "",
             "## 模型状态", "", "- 当前没有可用的本地图片理解模型。", "- 所有 model_output 均为 unknown。", "- 未调用付费或远程服务。", "",
             f"## 样本：{len(samples)} 个", "", "| 样本 | 镜头 | 旁白 | 中点帧 | 模型状态 |", "|---|---:|---|---|---|"]
    for row in samples:
        lines.append(f"| `{row['sample_id']}` | {row['shot_id']} | {row['source_narration'][:45]} | `frames/{Path(row['keyframes']['mid']).name}` | unknown |")
    lines += ["", "## 人工填写字段", "", "- `visual_content`：画面实际出现了什么。", "- `semantic_alignment`：aligned / partial / mismatch / unknown。", "- `visual_repetition`：meaningful / meaningless / unknown。", "- `motion_issue`：supported_issue / no_issue / unknown；不能从三张静态图判断时必须填 unknown。", "- `evidence`：写具体对象、时间点或前后帧差异。", "- `confidence`：high / medium / low。", ""]
    (OUT / "human_review.md").write_text("\n".join(lines), encoding="utf-8")
    (OUT / "model_outputs.json").write_text(json.dumps({"adapter": adapter.name, "outputs": [row["model_output"] for row in samples]}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(OUT / "dataset.json")
    print(OUT / "human_review.md")


if __name__ == "__main__":
    main()
