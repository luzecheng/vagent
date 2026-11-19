#!/usr/bin/env python3
"""Visual Director strategy-selection experiment; isolated from production."""
from __future__ import annotations

import json
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vagent import config as configmod
from vagent.render import engine
from vagent.render.theme import theme as make_theme, variant as make_variant
from vagent.visual.director import select_strategy
from vagent.visual.semantic_animation import make_plan

SOURCE = ROOT / "output/2026-11-17_ai-creation-studio-codex-v6"
OUT = ROOT / "output/2026-11-18_visual-director-experiment"
FPS = 30

CASES = [
    {"id": "existing_technology_constraint", "start": 19.94, "end": 32.26,
     "narration": "但真正开始创造，才发现事情没有想象中那么简单。以前，我们受限于技术，很多想法只能停留在脑海里。",
     "semantic": {"concrete_entities": ["idea", "technology barrier", "creation surface"],
                  "relations": ["blocked", "navigates"], "state_transitions": ["approach", "blocked", "detour"],
                  "emotion": "frustration", "setting": "", "action": "detour"}},
    {"id": "existing_iteration_revision", "start": 49.10, "end": 58.27,
     "narration": "从一个想法，到一件真正满意的作品，中间依然需要不断尝试、反复修改。",
     "semantic": {"concrete_entities": ["draft", "tool", "revised work"],
                  "relations": ["feedback", "revision"], "state_transitions": ["draft", "failure", "revision", "improvement"],
                  "emotion": "persistence", "setting": "", "action": "revise"}},
    {"id": "existing_ai_human", "start": 63.66, "end": 69.47,
     "narration": "AI 可以加速执行，却不能替我们完成所有思考。",
     "semantic": {"concrete_entities": ["AI", "person", "artifact"],
                  "relations": ["task transfer", "judgment", "collaboration"], "state_transitions": ["execute", "judge", "output"],
                  "emotion": "deliberation", "setting": "worktable", "action": "handoff"}},
    {"id": "unseen_road_obstruction", "start": 0.0, "end": 6.0,
     "narration": "暴雨冲断了道路，车辆先停在障碍前。司机没有硬闯，而是绕过塌方路段，继续向前行驶。",
     "semantic": {"concrete_entities": ["vehicle", "landslide", "road"],
                  "relations": ["blocked", "detour", "continue"], "state_transitions": ["approach", "stop", "detour", "arrive"],
                  "emotion": "caution", "setting": "night road", "action": "detour"},
     "unseen": True},
    {"id": "unseen_value_relation", "start": 0.0, "end": 6.0,
     "narration": "一项长期价值，往往不是由单个因素决定，而是由需求、稀缺性和持续产出共同支撑。",
     "semantic": {"concrete_entities": ["demand", "scarcity", "output"],
                  "relations": ["joint support", "value"], "state_transitions": ["factors present"],
                  "emotion": "", "setting": "", "action": ""},
     "unseen": True},
]


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def cut(source: Path, start: float, duration: float, out: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(source),
         "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-c:a", "aac", "-b:a", "192k", "-pix_fmt", "yuv420p", str(out)])


def pair(left: Path, right: Path, out: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(left), "-i", str(right),
         "-filter_complex", "[0:v][1:v]hstack=inputs=2[v]", "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "192k",
         "-shortest", str(out)])


def component_for(decision: dict, case: dict) -> tuple[str, dict]:
    strategy = decision["strategy"]
    if strategy == "object_state":
        if case["id"] == "existing_technology_constraint":
            return "semantic_flow", make_plan("constraint_transition", ["idea", "barrier", "creation"],
                ["blocked", "navigates"], [{"at": 0, "state": "approach"}, {"at": .45, "state": "blocked"}, {"at": .8, "state": "detour"}], ["脑海里的想法", "技术限制", "开始创造"])
        return "semantic_flow", make_plan("iteration_loop", ["draft", "tool", "revision"],
            ["feedback", "revision"], [{"at": 0, "state": "draft"}, {"at": .4, "state": "failure"}, {"at": .7, "state": "revision"}, {"at": .9, "state": "improvement"}], ["想法", "尝试与修改", "满意作品"])
    if strategy == "contextual_demonstration":
        if case["id"] == "unseen_road_obstruction":
            return "contextual_demo", {"subject": "车辆", "obstacle": "塌方阻挡", "destination": "继续前行", "action": "stop_detour_arrive", "setting": "暴雨后的道路"}
        return "contextual_demo", {"subject": "AI执行", "secondary": "人的判断", "destination": "共同产出", "action": "handoff", "setting": "创作工作台"}
    return "cycle", {"steps": ["需求", "稀缺性", "持续产出"], "icons": ["users", "box", "chart-bar"], "center": "长期价值"}


def main() -> int:
    started = time.perf_counter()
    for sub in ("original", "selected", "paired", "unseen", "plans"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    config = configmod.load()
    theme = make_theme(config, "zh")
    variant = make_variant("zh_shipinhao", 1080, 1920)
    log = type("ExperimentLog", (), {"event": lambda self, *args, **kwargs: None})()
    timeline = json.loads((SOURCE / "build/timeline_zh.json").read_text(encoding="utf-8"))
    source_video = SOURCE / "zh_shipinhao.mp4"
    source_audio = SOURCE / "build/zh.wav"
    decisions, manifest = [], []
    for case in CASES:
        duration = case["end"] - case["start"]
        decision = select_strategy(case["semantic"])
        decisions.append({"id": case["id"], "narration": case["narration"], **decision,
                          "capability_note": "contextual_demo is schematic scene motion; complex character animation unsupported"})
        (OUT / "plans" / f"{case['id']}.json").write_text(json.dumps({"case": case, "decision": decision}, ensure_ascii=False, indent=2), encoding="utf-8")
        if case.get("unseen"):
            aiff = OUT / "unseen" / f"{case['id']}.aiff"
            audio = OUT / "unseen" / f"{case['id']}.wav"
            run(["say", "-v", "Tingting", "-r", "190", "-o", str(aiff), case["narration"]])
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), "-acodec", "pcm_s16le", str(audio)])
            screens = [{"start": 0, "end": 2, "lines": [case["narration"][:12]]}, {"start": 2, "end": 4, "lines": [case["narration"][12:24]]}, {"start": 4, "end": duration, "lines": [case["narration"][24:]]}]
            baseline_params = {"steps": ["对象", "受阻", "结果"], "icons": ["box", "alert-triangle", "circle-check"], "center": "状态"}
            baseline_component = "cycle"
        else:
            audio = OUT / "original" / f"{case['id']}.wav"
            run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{case['start']:.3f}", "-i", str(source_audio), "-t", f"{duration:.3f}", "-acodec", "pcm_s16le", str(audio)])
            original = OUT / "original" / f"{case['id']}.mp4"
            cut(source_video, case["start"], duration, original)
            screens = [dict(s) for s in timeline["screens"] if s["end"] > case["start"] and s["start"] < case["end"]]
            for s in screens:
                s["start"] = max(0.0, s["start"] - case["start"]); s["end"] = min(duration, s["end"] - case["start"])
            baseline_component = "source_original"
        chosen_component, params = component_for(decision, case)
        selected_scene = engine.SceneSpec(case["id"], chosen_component, params, 0, duration, [0, duration * .35, duration * .65])
        clips = engine.render_scenes([selected_scene], theme, variant, FPS, config["paths"]["cache"], log, workers=1)
        subs = engine.subtitle_images(screens, theme, variant, OUT / "selected" / f"subs_{case['id']}")
        selected = OUT / "selected" / f"{case['id']}.mp4"
        engine.composite(clips, subs, audio, selected, variant, FPS, OUT / "selected" / f"compose_{case['id']}", duration=duration)
        if case.get("unseen"):
            base_scene = engine.SceneSpec(f"baseline_{case['id']}", baseline_component, baseline_params, 0, duration, [0, 2, 4])
            base_clips = engine.render_scenes([base_scene], theme, variant, FPS, config["paths"]["cache"], log, workers=1)
            base = OUT / "unseen" / f"{case['id']}_baseline.mp4"
            engine.composite(base_clips, subs, audio, base, variant, FPS, OUT / "unseen" / f"compose_baseline_{case['id']}", duration=duration)
            left = base
        else:
            left = original
        paired = OUT / "paired" / f"{case['id']}_baseline_vs_selected.mp4"
        pair(left, selected, paired)
        manifest.append({"id": case["id"], "strategy": decision["strategy"], "component": chosen_component,
                         "duration": duration, "baseline": str(left), "selected": str(selected), "paired": str(paired)})
    data = {"decisions": decisions, "outputs": manifest, "elapsed_s": round(time.perf_counter() - started, 3),
            "max_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "unsupported": ["complex character acting", "photorealistic contextual scenes", "automatic VLM quality scoring"]}
    (OUT / "strategy_decisions.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
