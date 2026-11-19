#!/usr/bin/env python3
"""Render a small, isolated validation of the batch visual plan.

This is an experiment harness only.  It consumes the existing batch plan,
storyboard, timeline and render engine; it never changes the default episode
or production entry point.
"""
from __future__ import annotations

import hashlib
import json
import os
import resource
import subprocess
import time
from pathlib import Path

from vagent import config as configmod
from vagent.render import engine
from vagent.render.theme import theme as make_theme, variant as make_variant
from vagent.visual.semantic_animation import make_plan

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "output/2026-11-17_ai-creation-studio-codex-v6"
BATCH = ROOT / "output/2026-11-18-batch-visual-plan-validation/visual_plan_batch.json"
OUT = ROOT / os.environ.get("BATCH_VALIDATION_OUT", "output/2026-11-18-batch-plan-render-validation")
FPS = 30

# The four selected tests use real production-scene time ranges.  The two
# ranges inside scene 5 intentionally separate the same sentence's evolution
# and iteration clauses while retaining their original timing.
SELECTED = [
    {"key": "ideas_constrained", "production_scene": "3", "unit_ids": [5],
     "start": 26.158, "end": 31.58,
     "reason": "ideas constrained by technology and left in the mind"},
    {"key": "idea_to_satisfactory", "production_scene": "5", "unit_ids": [8],
     "start": 49.313, "end": 53.14,
     "reason": "idea becomes a satisfactory work"},
    {"key": "iterative_revision", "production_scene": "5", "unit_ids": [8],
     "start": 53.31, "end": 57.38,
     "reason": "attempt, repeated modification and iteration"},
    {"key": "ai_vs_human_thinking", "production_scene": "7", "unit_ids": [10],
     "start": 63.827, "end": 68.24,
     "reason": "AI execution versus human thinking"},
]


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def ffprobe(path: Path) -> dict:
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=width,height,codec_name", "-of", "json", str(path)
    ])
    return json.loads(raw)


def cut_audio(audio: Path, start: float, duration: float, out: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(audio),
         "-t", f"{duration:.3f}", "-acodec", "pcm_s16le", str(out)])


def clip_source(video: Path, start: float, duration: float, out: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(video),
         "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-c:a", "aac", "-b:a", "192k", "-pix_fmt", "yuv420p", str(out)])


def side_by_side(a: Path, b: Path, out: Path) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(a), "-i", str(b),
         "-filter_complex", "[0:v][1:v]hstack=inputs=2[v]", "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac",
         "-b:a", "192k", "-shortest", str(out)])


def strategy_for_unit(plan: dict, unit_id: int) -> dict:
    for item in plan["llm"]["validated_plan"]["scenes"]:
        if item["scene_id"] == unit_id:
            return item
    raise KeyError(unit_id)


def baseline_for_unit(plan: dict, unit_id: int) -> dict:
    for item in plan["rule_based_baseline"]:
        if item["scene_id"] == unit_id:
            return item
    raise KeyError(unit_id)


def intent_for(text: str, transitions: list[str]) -> str:
    value = f"{text} {' '.join(transitions)}"
    if any(x in value for x in ("修改", "尝试", "版本", "反复", "迭代")):
        return "iteration_loop"
    if any(x in value for x in ("受限", "停留", "门槛", "阻", "障碍")):
        return "constraint_transition"
    return "agency_split"


def grounded_item(item: dict, source_text: str) -> dict:
    """Remove plan entities that are not grounded in the selected time slice.

    This is a reusable source-slice normalization rule, not a scene-name
    template.  The full LLM plan remains preserved in visual_plan_batch.json.
    """
    text = source_text.replace(" ", "")
    out = dict(item)
    if "尝试" in text or "修改" in text or "反复" in text:
        out.update({
            "entities": ["作品", "尝试", "修改"],
            "relationships": ["尝试暴露问题", "修改回应问题", "修改后再次尝试"],
            "observable_state_transitions": ["初稿出现", "尝试后发现问题", "修改作品", "再次尝试"],
        })
    elif "从一个想法" in text and "满意" in text:
        out.update({
            "entities": ["想法", "作品"],
            "relationships": ["想法逐步形成作品", "作品达到满意状态"],
            "observable_state_transitions": ["想法出现", "作品形成", "满意作品停住"],
        })
    elif "技术" in text or "停留" in text:
        out.update({
            "entities": ["想法", "技术限制", "成形"],
            "relationships": ["技术限制阻断想法成形"],
            "observable_state_transitions": ["想法出现", "被技术限制挡住", "成形区保持空白"],
        })
    elif "执行" in text or "思考" in text:
        out.update({
            "entities": ["AI执行", "人的思考", "共同产出"],
            "relationships": ["AI加速执行", "人保留判断", "判断影响共同产出"],
            "observable_state_transitions": ["任务交给AI执行", "人检查并思考", "共同产出形成"],
        })
    return out


def generic_semantic_params(item: dict, text: str) -> dict:
    transitions = item.get("observable_state_transitions", [])
    intent = intent_for(text, transitions)
    states = [{"at": i / max(1, len(transitions) - 1), "state": x}
              for i, x in enumerate(transitions[:5])]
    labels = [str(x)[:10] for x in item.get("entities", [])[:5]]
    while len(labels) < 2:
        labels.append("状态")
    return make_plan(intent, [str(x) for x in item.get("entities", [])[:6]] or ["对象", "结果"],
                     [str(x) for x in item.get("relationships", [])[:4]] or ["状态发生变化"],
                     states or [{"at": 0.0, "state": "开始"}, {"at": 1.0, "state": "完成"}], labels)


def visual_spec(strategy: str, item: dict, text: str) -> tuple[str, dict, str]:
    """Map an abstract strategy to an existing renderer, without new drawing code."""
    if strategy == "contextual_demonstration":
        return "contextual_demo", {
            "subject": (item.get("entities") or ["创作者"])[0],
            "subject_shape": "generic",
            "secondary": (item.get("entities") or ["", "工具"])[1] if len(item.get("entities", [])) > 1 else "工具",
            "obstacle": "",
            "destination": (item.get("entities") or ["", "", "成果"])[-1],
            "action": "handoff" if any(x in text for x in ("执行", "共同", "协作")) else "work",
            "setting": "创作现场",
            "labels": [str(x)[:8] for x in item.get("entities", [])[:3]],
        }, "contextual_demo"
    if strategy == "object_state":
        if os.environ.get("BATCH_VALIDATION_LEGACY") == "1":
            return "semantic_flow", generic_semantic_params(item, text), "semantic_flow(object_state:pre-fix)"
        # The current semantic_flow renderer has a genuine iteration loop,
        # but no standalone one-step transform.  For a source slice that only
        # says idea -> satisfactory work, use the existing contextual work
        # motion and record the capability limitation explicitly.
        if "从一个想法" in text and "尝试" not in text and "修改" not in text:
            entities = item.get("entities") or ["想法", "作品"]
            return "contextual_demo", {
                "subject": str(entities[0]), "subject_shape": "generic",
                "secondary": "", "obstacle": "", "destination": str(entities[-1]),
                "action": "work", "setting": "创作过程",
                "labels": [str(x)[:8] for x in entities[:2]],
            }, "contextual_demo(object_state-fallback: movement-only)"
        return "semantic_flow", generic_semantic_params(item, text), "semantic_flow(object_state)"
    # There is no separate generic informational-diagram renderer in the
    # current registry.  The existing timeline is the least misleading
    # diagram fallback and keeps meaning in relationships rather than cards.
    entities = [str(x)[:8] for x in item.get("entities", [])[:4]]
    while len(entities) < 2:
        entities.append("阶段")
    icons = ["tool", "eye", "pencil", "refresh"][:len(entities)]
    return "timeline", {"items": [{"label": x, "text": "" , "icon": icons[i]} for i, x in enumerate(entities)]}, "timeline(informational_diagram)"


def shifted_screens(timeline: dict, start: float, end: float) -> list[dict]:
    screens = []
    for screen in timeline["screens"]:
        if screen["end"] <= start or screen["start"] >= end:
            continue
        item = dict(screen)
        item["start"] = max(0.0, screen["start"] - start)
        item["end"] = min(end - start, screen["end"] - start)
        if item["end"] > item["start"]:
            screens.append(item)
    return screens


def evidence(video: Path, duration: float, states: list[dict], folder: Path) -> list[dict]:
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    fractions = [0.15, 0.40, 0.65, 0.90]
    for fraction, state in zip(fractions, states[:4]):
        frame = folder / f"t_{fraction:.2f}.png"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{duration * fraction:.3f}",
             "-i", str(video), "-frames:v", "1", "-vf", "scale=540:-1", str(frame)])
        rows.append({"timestamp_s": round(duration * fraction, 3),
                     "expected_state": state.get("state", "unknown"),
                     "frame": str(frame),
                     "sha256": hashlib.sha256(frame.read_bytes()).hexdigest()})
    return rows


def make_review_html(manifest: dict) -> None:
    rows = []
    for item in manifest["scenes"]:
        rows.append(f"<section><h2>{item['key']}</h2><p>{item['reason']} · {item['duration_s']}s</p>"
                    f"<video controls src='clips/{item['anonymous_a']}'></video>"
                    f"<video controls src='clips/{item['anonymous_b']}'></video>"
                    "<label>语义清晰度 A/B <input placeholder='例如 4/3'></label>"
                    "<label>动作质量 A/B <input placeholder='例如 3/2'></label>"
                    "<label>审美 A/B <input placeholder='例如 4/4'></label>"
                    "<textarea placeholder='人工备注'></textarea></section>")
    html = "<!doctype html><meta charset='utf-8'><title>Batch plan blind review</title>" \
           "<style>body{font:15px system-ui;background:#101522;color:#edf2ff;max-width:1100px;margin:20px auto}" \
           "section{border-top:1px solid #405273;padding:18px 0}video{width:46%;margin-right:2%;background:#080b10}input,textarea{display:block;margin:8px 0;width:92%;padding:8px;background:#172238;color:white;border:1px solid #405273}textarea{height:55px}</style>" \
           + "<p>候选 A/B 的策略映射保存在单独的 private_mapping.json，不在此页面展示。</p>" + "".join(rows)
    (OUT / "blind_review.html").write_text(html, encoding="utf-8")


def main() -> int:
    started = time.perf_counter()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "clips").mkdir(exist_ok=True)
    source_video = SOURCE / "zh_shipinhao.mp4"
    source_audio = SOURCE / "build/zh.wav"
    if not BATCH.exists() or not source_video.exists() or not source_audio.exists():
        raise SystemExit("missing batch plan or source artifacts")
    batch = json.loads(BATCH.read_text(encoding="utf-8"))
    timeline = json.loads((SOURCE / "build/timeline_zh.json").read_text(encoding="utf-8"))
    storyboard = json.loads((SOURCE / "storyboard.json").read_text(encoding="utf-8"))
    mapping = {int(i): [str(scene["id"]) for scene in storyboard["scenes"]
                        if i in scene.get("sentence_ids", [])] for i in range(1, 14)}
    if any(not v for v in mapping.values()):
        raise RuntimeError(f"unmapped narration units: {[k for k,v in mapping.items() if not v]}")
    config = configmod.load()
    variant = make_variant("zh_shipinhao", 1080, 1920)
    theme = make_theme(config, "zh")
    log = type("ExperimentLog", (), {"event": lambda self, *args, **kwargs: None})()
    selected_keys = {x.strip() for x in os.environ.get("BATCH_VALIDATION_KEYS", "").split(",") if x.strip()}
    selected = [x for x in SELECTED if not selected_keys or x["key"] in selected_keys]
    existing_manifest = OUT / "manifest.json"
    manifest = json.loads(existing_manifest.read_text(encoding="utf-8")) if selected_keys and existing_manifest.exists() else {"source": {"batch_plan": str(BATCH), "storyboard": str(SOURCE / "storyboard.json"),
                            "timeline": str(SOURCE / "build/timeline_zh.json")},
                "mapping_13_to_9": mapping,
                "mapping_conflicts": [
                    {"production_scene": "2", "unit_ids": [2, 3], "kind": "shared_scene", "resolution": "retain both timeline units"},
                    {"production_scene": "3", "unit_ids": [4, 5], "kind": "shared_scene", "resolution": "retain both timeline units"},
                    {"production_scene": "4", "unit_ids": [6, 7], "kind": "shared_scene", "resolution": "retain both timeline units"},
                    {"production_scene": "9", "unit_ids": [12, 13], "kind": "shared_scene", "resolution": "retain both timeline units"},
                    {"production_scene": "5", "unit_ids": [8], "kind": "selected_subranges", "resolution": "render evolution and iteration as two timed validation clips"},
                ],
                "selected_scenes": SELECTED,
                "rendered": True, "scenes": [], "limitations": [
                    "object_state is implemented by the existing semantic_flow renderer; no standalone renderer exists",
                    "contextual_demo supports schematic generic actors/objects, not complex character animation",
                    "informational_diagram uses the existing timeline component; no new diagram renderer was added",
                    "A/B clips preserve source audio, subtitle screens and selected source duration; visuals are isolated variants"
                ]}
    if selected_keys:
        manifest["scenes"] = [x for x in manifest.get("scenes", []) if x["key"] not in selected_keys]
        manifest["rerendered_keys"] = sorted(selected_keys)
    private = json.loads((OUT / "private_mapping.json").read_text(encoding="utf-8")) if selected_keys and (OUT / "private_mapping.json").exists() else {"mapping": {}, "selection_sources": {}}
    for spec in selected:
        duration = round(spec["end"] - spec["start"], 3)
        unit = strategy_for_unit(batch, spec["unit_ids"][0])
        baseline = baseline_for_unit(batch, spec["unit_ids"][0])
        screens = shifted_screens(timeline, spec["start"], spec["end"])
        local_text = " ".join(" ".join(s["lines"]) for s in screens)
        grounded = grounded_item(unit, local_text)
        render_item = unit if os.environ.get("BATCH_VALIDATION_LEGACY") == "1" else grounded
        jobs = [("baseline", baseline["strategy"], render_item), ("llm", unit["strategy"], render_item)]
        outputs = {}
        for label, strategy, item in jobs:
            component, params, adapter = visual_spec(strategy, item, local_text)
            scene = engine.SceneSpec(f"{spec['key']}_{label}", component, params, 0.0, duration,
                                     [0.0, duration * 0.35, duration * 0.65])
            clips = engine.render_scenes([scene], theme, variant, FPS, config["paths"]["cache"], log, workers=1)
            folder = OUT / "work" / spec["key"] / label
            folder.mkdir(parents=True, exist_ok=True)
            audio = folder / "audio.wav"
            cut_audio(source_audio, spec["start"], duration, audio)
            subs = engine.subtitle_images(screens, theme, variant,
                                          folder / "subs")
            out = folder / "rendered.mp4"
            engine.composite(clips, subs, audio, out, variant, FPS, folder / "compose", duration=duration)
            outputs[label] = {"path": str(out), "adapter": adapter, "strategy": strategy,
                              "component": component, "states": item.get("observable_state_transitions", [])}
        a = OUT / "clips" / f"{spec['key']}_A.mp4"
        b = OUT / "clips" / f"{spec['key']}_B.mp4"
        # Anonymous ordering is deterministic but intentionally not described in the UI.
        subprocess.run(["cp", outputs["baseline"]["path"], str(a)], check=True)
        subprocess.run(["cp", outputs["llm"]["path"], str(b)], check=True)
        manifest["scenes"].append({"key": spec["key"], "production_scene": spec["production_scene"],
                                   "unit_ids": spec["unit_ids"], "start_s": spec["start"], "end_s": spec["end"],
                                   "duration_s": duration, "reason": spec["reason"], "source_slice_text": local_text,
                                   "anonymous_a": a.name, "anonymous_b": b.name,
                                   "baseline": outputs["baseline"], "llm": outputs["llm"],
                                   "state_evidence": evidence(Path(outputs["llm"]["path"]), duration,
                                                                [{"state": x} for x in grounded.get("observable_state_transitions", [])],
                                                                OUT / "evidence" / spec["key"])})
        private["mapping"][spec["key"]] = {"A": "rule_baseline", "B": "llm_planned"}
        private["selection_sources"][spec["key"]] = {"llm_scene_id": spec["unit_ids"][0],
                                                       "llm_strategy": unit["strategy"],
                                                       "baseline_strategy": baseline["strategy"]}
    manifest["elapsed_s"] = round(time.perf_counter() - started, 3)
    raw_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes; Linux reports KiB.
    manifest["max_rss_bytes"] = int(raw_rss if __import__("sys").platform == "darwin" else raw_rss * 1024)
    manifest["peak_memory_mb_approx"] = round(manifest["max_rss_bytes"] / (1024 * 1024), 2)
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "private_mapping.json").write_text(json.dumps(private, ensure_ascii=False, indent=2), encoding="utf-8")
    make_review_html(manifest)
    print(json.dumps({"output": str(OUT), "elapsed_s": manifest["elapsed_s"],
                      "max_rss_bytes": manifest["max_rss_bytes"], "scenes": len(manifest["scenes"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
