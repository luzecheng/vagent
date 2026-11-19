"""Create a review-only manifest for a rendered Studio episode."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main(folder: str) -> None:
    episode = Path(folder).resolve()
    review = episode / "review"
    frames = review / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    board = json.loads((episode / "storyboard.json").read_text(encoding="utf-8"))
    timeline = json.loads((episode / "build/timeline_zh.json").read_text(encoding="utf-8"))
    video = episode / "zh_shipinhao.mp4"
    sentences = {int(row["id"]): row for row in timeline.get("sentences", [])}
    samples = []
    for scene in board.get("scenes", []):
        ids = [int(value) for value in scene.get("sentence_ids", [])]
        rows = [sentences[i] for i in ids if i in sentences]
        if not rows:
            continue
        start, end = float(rows[0]["start"]), float(rows[-1]["end"])
        stem = f"scene_{scene['id']}"
        paths = {}
        for label, ratio in (("before", .2), ("mid", .5), ("after", .8)):
            target = frames / f"{stem}_{label}.jpg"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start + (end-start)*ratio:.3f}",
                            "-i", str(video), "-frames:v", "1", "-q:v", "4", str(target)], check=True)
            paths[label] = f"frames/{target.name}"
        samples.append({
            "sample_id": f"studio_zh_{stem}", "episode": str(episode.relative_to(ROOT)),
            "video": str(video.relative_to(ROOT)), "language": "zh", "shot_id": int(scene["id"]),
            "time": {"start": start, "mid": start + (end-start)*.5, "end": end},
            "source_narration": " ".join(str(row.get("text", "")) for row in rows),
            "storyboard": {"visual": scene.get("why") or scene.get("component", "unknown"), "component": scene.get("component")},
            "diagram_plan": scene.get("diagram_zh") or {}, "keyframes": paths,
            "model_output": {"adapter": "unavailable", "category": "visual_semantics", "status": "unknown",
                             "confidence": "unknown", "evidence": "本次 Critic 未启用视觉模型；保留 unknown。",
                             "responsible_module": "vision.adapter"},
            "human_review": {"visual_content":"", "semantic_alignment":"", "visual_repetition":"unknown",
                             "motion_issue":"unknown", "evidence":"", "confidence":"", "reviewer":""},
        })
    report = {"schema_version": "vlm-v0.4-review-episode", "mode": "read_only",
              "model": {"provider": "none", "name": "unknown"}, "sample_count": len(samples), "samples": samples,
              "evaluation": {"model_self_evaluation_is_not_accuracy": True, "human_labels_present": False,
                             "accuracy": None, "false_positives": None, "false_negatives": None}}
    (review / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(review / "report.json")


if __name__ == "__main__":
    main(sys.argv[1])
