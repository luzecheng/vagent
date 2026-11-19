#!/usr/bin/env python3
"""Local A/B experiment for a genuine artifact-form transformation."""
from __future__ import annotations

import hashlib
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
CURRENT_A = ROOT / "output/2026-11-18-batch-plan-render-validation/clips/idea_to_satisfactory_B.mp4"
OUT = ROOT / "output/2026-11-18-object-state-transform-experiment"
START, END = 49.313, 53.140
FPS = 30


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def screens_for(timeline: dict) -> list[dict]:
    out = []
    for screen in timeline["screens"]:
        if screen["end"] <= START or screen["start"] >= END:
            continue
        item = dict(screen)
        item["start"] = max(0.0, screen["start"] - START)
        item["end"] = min(END - START, screen["end"] - START)
        if item["end"] > item["start"]:
            out.append(item)
    return out


def artifact_plan() -> dict:
    plan = make_plan(
        "iteration_loop",
        ["作品", "结构", "布局"],
        ["初稿暴露结构问题", "结构修订改善作品", "同一作品进入满意状态"],
        [{"at": 0.0, "state": "draft"}, {"at": 0.30, "state": "deficiency_identified"},
         {"at": 0.48, "state": "structural_revision"}, {"at": 0.82, "state": "improved_version"}],
        ["作品", "尝试", "修改"],
    )
    plan["artifact_state"] = {
        "identity": "同一份作品",
        "initial_form": {"shape": "document", "layout": "single_column", "width": 330,
                          "height": 220, "header_ratio": 0.22, "image_ratio": 0.22, "columns": 1},
        "target_form": {"shape": "document", "layout": "balanced_split", "width": 390,
                         "height": 250, "header_ratio": 0.28, "image_ratio": 0.42, "columns": 2},
        "transitions": [
            {"at": 0.0, "state": "draft", "change": "single-column crowded composition"},
            {"at": 0.30, "state": "deficiency_identified", "change": "crowded structure marked"},
            {"at": 0.48, "state": "structural_revision", "change": "same document reflows into split layout"},
            {"at": 0.82, "state": "improved_version", "change": "balanced composition remains visible"},
        ],
    }
    return plan


def extract_evidence(video: Path, duration: float, folder: Path) -> list[dict]:
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for fraction in (0.15, 0.36, 0.60, 0.86):
        frame = folder / f"t_{fraction:.2f}.png"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{duration * fraction:.3f}",
             "-i", str(video), "-frames:v", "1", "-vf", "scale=540:-1", str(frame)])
        rows.append({"fraction": fraction, "timestamp_s": round(duration * fraction, 3),
                     "frame": str(frame), "sha256": hashlib.sha256(frame.read_bytes()).hexdigest()})
    return rows


def main() -> int:
    started = time.perf_counter()
    duration = round(END - START, 3)
    if not CURRENT_A.exists():
        raise SystemExit(f"missing current movement-only clip: {CURRENT_A}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "clips").mkdir(exist_ok=True)
    (OUT / "evidence").mkdir(exist_ok=True)
    shutil.copy2(CURRENT_A, OUT / "clips" / "A_movement_only.mp4")

    config = configmod.load()
    variant = make_variant("zh_shipinhao", 1080, 1920)
    theme = make_theme(config, "zh")
    timeline = json.loads((SOURCE / "build/timeline_zh.json").read_text(encoding="utf-8"))
    audio_src = SOURCE / "build/zh.wav"
    work = OUT / "work"
    work.mkdir(exist_ok=True)
    audio = work / "audio.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(START), "-i", str(audio_src),
         "-t", str(duration), "-acodec", "pcm_s16le", str(audio)])
    log = type("ExperimentLog", (), {"event": lambda self, *args, **kwargs: None})()
    scene = engine.SceneSpec("artifact_transform", "semantic_flow", artifact_plan(), 0.0, duration,
                             [0.0, duration * 0.30, duration * 0.48, duration * 0.82])
    clips = engine.render_scenes([scene], theme, variant, FPS, config["paths"]["cache"], log, workers=1)
    subs = engine.subtitle_images(screens_for(timeline), theme, variant, work / "subs")
    improved = OUT / "clips" / "B_shape_transform.mp4"
    engine.composite(clips, subs, audio, improved, variant, FPS, work / "compose", duration=duration)
    paired = OUT / "clips" / "AB_side_by_side.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(OUT / "clips" / "A_movement_only.mp4"),
         "-i", str(improved), "-filter_complex", "[0:v][1:v]hstack=inputs=2[v]", "-map", "[v]",
         "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
         "-c:a", "aac", "-b:a", "192k", "-shortest", str(paired)])
    manifest = {
        "source_narration": "从一个想法，到一件真正满意的作品",
        "source_range_s": [START, END], "script_and_subtitles_unchanged": True,
        "artifact_state": artifact_plan()["artifact_state"],
        "A": {"path": str(OUT / "clips" / "A_movement_only.mp4"), "description": "existing movement-only fallback"},
        "B": {"path": str(improved), "description": "same document morphs from crowded single-column to balanced split layout"},
        "paired": str(paired),
        "evidence": extract_evidence(improved, duration, OUT / "evidence" / "B_shape_transform"),
        "A_evidence": extract_evidence(OUT / "clips" / "A_movement_only.mp4", duration, OUT / "evidence" / "A_movement_only"),
        "runtime_s": round(time.perf_counter() - started, 3),
        "max_rss_bytes": int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),
        "peak_memory_mb_approx": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024), 2),
        "tests": "artifact model validation and existing visual tests",
        "limitations": [
            "The artifact is a generic document-like work object, not a narrated poster; no unsupported poster/title objects are added.",
            "The transformation is genuine composition/layout change, but not pixel-level real design software editing.",
            "A movement-only A cannot prove the quality of the final work; B makes the structural change observable."
        ]
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(OUT), "runtime_s": manifest["runtime_s"],
                      "peak_memory_mb": manifest["peak_memory_mb_approx"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
