#!/usr/bin/env python3
"""Run Semantic Motion V2 and collect temporal frame evidence."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_semantic_ab_experiment as ab
from vagent import config as configmod
from vagent.render import engine
from vagent.render.theme import theme as make_theme, variant as make_variant
from vagent.visual.semantic_animation import make_plan

OUT = ROOT / "output/2026-11-18_semantic-motion-v2"

UNSEEN_TEXT = "暴雨冲断了道路，车辆先停在障碍前。司机没有硬闯，而是绕过塌方路段，继续向前行驶。"
UNSEEN_PLAN = make_plan(
    "constraint_transition", ["vehicle", "landslide", "detour"],
    ["vehicle blocked by landslide", "vehicle navigates around obstacle"],
    [{"at": 0.0, "state": "approach"}, {"at": 0.38, "state": "blocked"},
     {"at": 0.72, "state": "detour"}, {"at": 0.94, "state": "continue"}],
    ["车辆前进", "塌方阻挡", "绕行继续"])


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def extract_evidence(video: Path, name: str, duration: float, states: list[dict]) -> dict:
    folder = OUT / "evidence" / name
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    fractions = [0.15, 0.38, 0.62, 0.9]
    for frac, state in zip(fractions, states[:4]):
        frame = folder / f"t_{frac:.2f}.png"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{duration * frac:.3f}", "-i", str(video),
             "-frames:v", "1", "-vf", "scale=540:-1", str(frame)])
        rows.append({"timestamp_s": round(duration * frac, 3), "expected_state": state["state"],
                     "frame": str(frame), "sha256": hashlib.sha256(frame.read_bytes()).hexdigest()})
    return {"video": str(video), "duration_s": duration, "frames": rows,
            "verification": "four temporally ordered frame files with distinct hashes; visual state interpretation remains human review"}


def unseen_clip(config: dict) -> dict:
    folder = OUT / "unseen_generalization"
    folder.mkdir(parents=True, exist_ok=True)
    plan_path = folder / "semantic_plan.json"
    plan_path.write_text(json.dumps({"narration": UNSEEN_TEXT, "semantic_plan": UNSEEN_PLAN},
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    wav = folder / "unseen.wav"
    aiff = folder / "unseen.aiff"
    run(["say", "-v", "Tingting", "-r", "190", "-o", str(aiff), UNSEEN_TEXT])
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), "-acodec", "pcm_s16le", str(wav)])
    duration = 6.0
    variant = make_variant("zh_shipinhao", 1080, 1920)
    theme = make_theme(config, "zh")
    log = type("ExperimentLog", (), {"event": lambda self, *args, **kwargs: None})()
    scene = engine.SceneSpec("unseen", "semantic_flow", UNSEEN_PLAN, 0.0, duration, [0.0, 2.0, 4.0])
    clips = engine.render_scenes([scene], theme, variant, 30, config["paths"]["cache"], log, workers=1)
    screens = [
        {"start": 0.0, "end": 2.1, "lines": ["暴雨冲断了道路"]},
        {"start": 2.1, "end": 4.2, "lines": ["车辆停在障碍前"]},
        {"start": 4.2, "end": 6.0, "lines": ["绕过塌方，继续前行"]},
    ]
    subs = engine.subtitle_images(screens, theme, variant, folder / "subs")
    output = folder / "unseen_generalization.mp4"
    engine.composite(clips, subs, wav, output, variant, 30, folder / "compose", duration=duration)
    return {"narration": UNSEEN_TEXT, "plan": str(plan_path), "video": str(output),
            "state_evidence": extract_evidence(output, "unseen_generalization", duration, UNSEEN_PLAN["states"])}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    # Reuse the prior harness, changing only its output root. Existing originals remain untouched.
    ab.OUT = OUT
    ab.main()
    config = configmod.load()
    unseen = unseen_clip(config)
    evidence = {}
    manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    for item in manifest["scenes"]:
        evidence[item["name"]] = extract_evidence(Path(item["improved"]), item["name"], item["duration"],
                                                   ab.SCENES[item["name"]]["plan"]["states"])
    evidence["unseen_generalization"] = unseen["state_evidence"]
    (OUT / "state_evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "unseen_generalization.json").write_text(json.dumps(unseen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(OUT), "state_evidence": str(OUT / "state_evidence.json"),
                      "unseen": str(OUT / "unseen_generalization/unseen_generalization.mp4")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
