"""Build two local-only diagram-planner validation episodes.

The script uses the same diagram planner and Robot renderer as production.  It
does not publish or alter an existing episode; it creates disposable validation
folders under output/diagram_validation.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/diagram_validation"
TEMPLATE = ROOT / "output/2026-11-16_财富为何增长"
import sys
sys.path.insert(0, str(ROOT))
from robotfilm.diagram_planner import plan


def _copy_template(folder: Path) -> None:
    (folder / "robot2/frames").mkdir(parents=True, exist_ok=True)
    (folder / "build").mkdir(exist_ok=True)
    shutil.copy2(TEMPLATE / "robot2/beats.py", folder / "robot2/beats.py")
    shutil.copy2(TEMPLATE / "robot2/frames/道具图_v1.png", folder / "robot2/frames/道具图_v1.png")


def _limit_beats(folder: Path, expression: str) -> None:
    path = folder / "robot2/beats.py"
    text = path.read_text(encoding="utf-8")
    if expression == "k in (5, 6)":
        text = re.sub(r', \{"out": 7\}', "", text)
    path.write_text(text + f"\nBEATS = {{k: v for k, v in BEATS.items() if {expression}}}\n",
                    encoding="utf-8")


def _write(folder: Path, board: dict, timeline: dict, plan_data: dict) -> None:
    (folder / "storyboard.json").write_text(json.dumps(board, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    review = folder / "robot2/review"
    review.mkdir(parents=True, exist_ok=True)
    (review / "diagram_plan_zh.json").write_text(json.dumps(plan_data, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "diagram_plan.json").write_text(json.dumps({"version": 1, "languages": {"zh": plan_data}},
                                                           ensure_ascii=False, indent=2), encoding="utf-8")


def investment_sample() -> Path:
    folder = OUT / "investment_planner_sample"
    if folder.exists():
        shutil.rmtree(folder)
    _copy_template(folder)
    _limit_beats(folder, "k in (5, 6)")
    board = json.loads((TEMPLATE / "storyboard.json").read_text(encoding="utf-8"))
    timeline = json.loads((TEMPLATE / "timeline.json").read_text(encoding="utf-8"))
    selected = [s for s in timeline["shots"] if int(s["id"]) in (5, 6)]
    old_start = float(selected[0]["start"])
    for shot in selected:
        shift = old_start
        shot["start"] = round(float(shot["start"]) - shift, 3)
        shot["end"] = round(float(shot["end"]) - shift, 3)
        for sub in shot.get("subs", []):
            sub["start"] = round(float(sub["start"]) - shift, 3)
            sub["end"] = round(float(sub["end"]) - shift, 3)
    timeline = {"duration": selected[-1]["end"], "shots": selected}
    board["shots"] = [s for s in board["shots"] if int(s["id"]) in (5, 6)]
    script_path = folder / "script_zh.txt"
    script_path.write_text("\n".join(s["narration"] for s in board["shots"]) + "\n", encoding="utf-8")
    board["script"] = str(script_path)
    for shot in timeline["shots"]:
        for sub in shot.get("subs", []):
            sub["end"] = min(float(sub["end"]), float(timeline["duration"]))
    data = plan(timeline, board, "zh", "\n".join(s["narration"] for s in board["shots"]))
    _write(folder, board, timeline, data)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "60", "-i", str(TEMPLATE / "build/voice.wav"),
                    "-t", str(timeline["duration"]), "-ar", "24000", "-ac", "1", str(folder / "build/voice.wav")], check=True)
    return folder


def new_script_sample() -> Path:
    folder = OUT / "new_script_planner_sample"
    if folder.exists():
        shutil.rmtree(folder)
    _copy_template(folder)
    _limit_beats(folder, "k <= 9")
    script_path = ROOT / "scripts/投资收益来自价值创造.txt"
    text = script_path.read_text(encoding="utf-8")
    paragraphs = [p.strip() for p in text.replace("\r", "").splitlines() if p.strip()]
    # The planner CLI uses sentence segments; keep the same deterministic input here.
    import re
    segments = [p.strip() for p in re.split(r"(?<=[。！？!?])\s*|\n\s*\n", text) if p.strip()]
    shots = []
    for i, narration in enumerate(segments, 1):
        start, end = (i - 1) * 4.0, i * 4.0
        shots.append({"id": i, "start": start, "end": end, "narration": narration,
                      "subs": [{"start": start, "end": end, "text": narration}]})
    timeline = {"duration": len(shots) * 4.0, "shots": shots}
    data = plan(timeline, None, "zh", text)
    board_shots = []
    for item, shot in zip(data["plans"], shots):
        board_shots.append({"id": shot["id"], "act": item["concept"], "narration": shot["narration"],
                            "scene": "walk", "quote": (item["labels"] or [""])[0],
                            "highlight": item["labels"],
                            "diagram_zh": {"kind": item["kind"], "motif": item["motif"],
                                            "labels": item["labels"] or ["问题"], "icons": item["icons"]},
                            "visual": "、".join(item["objects"])})
    board = {"title": "投资收益来自价值创造", "script": str(folder / "script_zh.txt"), "shots": board_shots}
    (folder / "script_zh.txt").write_text("\n".join(s["narration"] for s in shots) + "\n", encoding="utf-8")
    _write(folder, board, timeline, data)
    aiff = folder / "build/voice.aiff"
    subprocess.run(["say", "-v", "Tingting", "-r", "150", "-f", str(script_path), "-o", str(aiff)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(aiff), "-ar", "24000", "-ac", "1",
                    str(folder / "build/voice.wav")], check=True)
    aiff.unlink(missing_ok=True)
    # Some managed macOS sessions expose the Chinese voice but return an empty
    # AIFF.  Keep the visual validation reproducible with a low-level tone; do
    # not mislabel it as a narration QA result.
    if (folder / "build/voice.wav").stat().st_size < 1000:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                        "-i", f"sine=frequency=220:sample_rate=24000:duration={timeline['duration']}",
                        "-af", "volume=0.02", "-ac", "1", str(folder / "build/voice.wav")], check=True)
    return folder


if __name__ == "__main__":
    for path in (investment_sample(), new_script_sample()):
        print(path)
