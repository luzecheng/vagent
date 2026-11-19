#!/usr/bin/env python3
"""Render three generic semantic-animation A/B clips from an existing episode.

This is an experiment harness, not a production-pipeline change: it reuses the
existing SceneSpec, component renderer, subtitle renderer and episode audio.
"""
from __future__ import annotations

import json
import resource
import shutil
import subprocess
import time
from pathlib import Path

from vagent import config as configmod
from vagent.render import engine
from vagent.render.theme import theme as make_theme, variant as make_variant
from vagent.visual.semantic_animation import make_plan

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "output/2026-11-17_ai-creation-studio-codex-v6"
OUT = ROOT / "output/2026-11-18_semantic-ab-experiment"
FPS = 30

SCENES = {
    "technology_constraint": {
        "scene_id": "3", "start": 19.94, "end": 32.26,
        "source_text": "但真正开始创造，才发现事情没有想象中那么简单。以前，我们受限于技术，很多想法只能停留在脑海里。",
        "plan": make_plan("constraint_transition", ["idea", "technology_barrier", "creation_surface"],
                         ["idea blocked by technology", "blocked idea redirects into creation"],
                         [{"at": 0.0, "state": "idea exists"}, {"at": 0.45, "state": "blocked"},
                          {"at": 0.8, "state": "redirected to making"}], ["脑海里的想法", "技术限制", "开始创造"]),
    },
    "iteration_revision": {
        "scene_id": "5", "start": 49.10, "end": 58.27,
        "source_text": "从一个想法，到一件真正满意的作品，中间依然需要不断尝试、反复修改。",
        "plan": make_plan("iteration_loop", ["draft", "tool", "revised_work"],
                         ["draft enters attempt", "attempt produces revision", "revision loops back"],
                         [{"at": 0.0, "state": "draft"}, {"at": 0.42, "state": "attempt"},
                          {"at": 0.72, "state": "revision"}, {"at": 0.9, "state": "satisfaction"}], ["想法", "尝试与修改", "满意作品"]),
    },
    "ai_human_agency": {
        "scene_id": "7", "start": 63.66, "end": 69.47,
        "source_text": "AI 可以加速执行，却不能替我们完成所有思考。",
        "plan": make_plan("agency_split", ["ai_execution", "human_thinking", "creative_output"],
                         ["AI accelerates execution", "human evaluates and thinks", "decision becomes output"],
                         [{"at": 0.0, "state": "execution"}, {"at": 0.48, "state": "human judgment"},
                          {"at": 0.82, "state": "shared creation"}], ["AI 执行", "人的思考", "共同创造"]),
    },
}


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def cut_video(source: Path, start: float, duration: float, out: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(source),
         "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-c:a", "aac", "-b:a", "192k", "-pix_fmt", "yuv420p", str(out)])


def side_by_side(original: Path, improved: Path, out: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(original), "-i", str(improved),
         "-filter_complex", "[0:v][1:v]hstack=inputs=2[v]", "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "192k",
         "-shortest", str(out)])


def main() -> int:
    started = time.perf_counter()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "plans").mkdir(exist_ok=True)
    (OUT / "original").mkdir(exist_ok=True)
    (OUT / "improved").mkdir(exist_ok=True)
    (OUT / "paired").mkdir(exist_ok=True)
    source_video = SOURCE / "zh_shipinhao.mp4"
    audio = SOURCE / "build/zh.wav"
    if not source_video.exists() or not audio.exists():
        raise SystemExit(f"missing source artifacts: {source_video} or {audio}")

    config = configmod.load()
    variant = make_variant("zh_shipinhao", 1080, 1920)
    theme = make_theme(config, "zh")
    log = type("ExperimentLog", (), {"event": lambda self, *args, **kwargs: None})()
    evidence = []
    for name, spec in SCENES.items():
        duration = spec["end"] - spec["start"]
        (OUT / "plans" / f"{name}.json").write_text(json.dumps({"scene_id": spec["scene_id"],
            "timestamp": [spec["start"], spec["end"]], "source_text": spec["source_text"],
            "semantic_plan": spec["plan"]}, ensure_ascii=False, indent=2), encoding="utf-8")
        original = OUT / "original" / f"{name}.mp4"
        cut_video(source_video, spec["start"], duration, original)

        params = spec["plan"]
        scene = engine.SceneSpec(spec["scene_id"], "semantic_flow", params, 0.0, duration,
                                 [0.0, duration * 0.35, duration * 0.65])
        clips = engine.render_scenes([scene], theme, variant, FPS, config["paths"]["cache"], log, workers=1)
        # Keep the original timeline's subtitle text and timing, shifted to the clip.
        timeline = json.loads((SOURCE / "build/timeline_zh.json").read_text(encoding="utf-8"))
        screens = [dict(s) for s in timeline["screens"] if s["end"] > spec["start"] and s["start"] < spec["end"]]
        for screen in screens:
            screen["start"] = max(0.0, screen["start"] - spec["start"])
            screen["end"] = min(duration, screen["end"] - spec["start"])
        improved = OUT / "improved" / f"{name}.mp4"
        audio_cut = OUT / "improved" / f"{name}.wav"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{spec['start']:.3f}", "-i", str(audio),
             "-t", f"{duration:.3f}", "-acodec", "pcm_s16le", str(audio_cut)])
        subs = engine.subtitle_images(screens, theme, variant, OUT / "improved" / f"subs_{name}")
        engine.composite(clips, subs, audio_cut, improved, variant, FPS,
                         OUT / "improved" / f"compose_{name}", duration=duration)
        paired = OUT / "paired" / f"{name}_original_vs_improved.mp4"
        side_by_side(original, improved, paired)
        evidence.append({"name": name, "scene_id": spec["scene_id"], "start": spec["start"], "end": spec["end"],
                         "duration": round(duration, 3), "original": str(original), "improved": str(improved),
                         "paired": str(paired), "voice_and_subtitles": "same source cut and same subtitle screens"})

    manifest = {"source": str(source_video), "source_storyboard": str(SOURCE / "storyboard.json"),
                "source_diagram_plan": str(SOURCE / "robot2/review/diagram_plan_zh.json"),
                "renderer": "vagent.render.engine + semantic_flow component", "fps": FPS,
                "experiment_elapsed_s": round(time.perf_counter() - started, 3),
                "max_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "scenes": evidence,
                "limitations": ["paired output is 2160x1920 for direct comparison", "visual quality was not VLM-scored",
                                "machine has 8GB RAM; task requested 16GB target"]}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
