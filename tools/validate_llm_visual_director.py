#!/usr/bin/env python3
"""Validate Codex strategy selection against the deterministic director.

This creates only review artifacts. It never changes the production planner.
"""
from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vagent import config as configmod
from vagent.llm.client import structured
from vagent.render import engine
from vagent.render.theme import theme as make_theme, variant as make_variant
from vagent.audio.narration import narrate, save as save_narration
from vagent.script.parse import split
from vagent.visual.director import DirectorSelection, select_strategy
from vagent.visual.semantic_animation import make_plan

OUT = ROOT / "output/2026-11-18-visual-director-llm-validation"
FPS = 30

CASES = [
    {"id": "segment_1", "script": "男孩的红纸船被石头卡住，女孩拿起长棍移开石头，两只纸船终于继续向前。",
     "semantic": {"concrete_entities": ["red paper boat", "blue paper boat", "girl", "stick", "rocks"],
                  "relations": ["boats blocked", "girl removes obstacle", "boats continue"],
                  "state_transitions": ["floating", "stuck", "obstacle removed", "moving together"],
                  "emotion": "cooperation", "setting": "stream beside a bridge", "action": "rescue and continue"}},
    {"id": "segment_2", "script": "价格的短期波动会遮住长期价值，但真实需求、稀缺性和持续产出仍在决定它能走多远。",
     "semantic": {"concrete_entities": ["price", "demand", "scarcity", "ongoing output"],
                  "relations": ["short-term noise obscures value", "factors support long-term value"],
                  "state_transitions": ["factors coexist"],
                  "emotion": "uncertainty", "setting": "", "action": ""}},
]


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def audio_for(case: dict, config: dict) -> tuple[Path, float]:
    folder = OUT / case["id"]
    folder.mkdir(parents=True, exist_ok=True)
    wav = folder / "source.wav"
    log = type("TTSLog", (), {"event": lambda self, *args, **kwargs: None})()
    narration = narrate(split(case["script"]), "zh", config, log)
    save_narration(narration, folder, "source")
    return wav, round(narration.duration, 3)


def variant_params(case: dict, strategy: str) -> tuple[str, dict]:
    if strategy == "informational_diagram":
        if case["id"] == "segment_1":
            return "cycle", {"steps": ["受阻", "移开障碍", "继续前进"], "icons": ["alert-triangle", "tool", "arrow-right"], "center": "两只纸船"}
        return "cycle", {"steps": ["价格波动", "真实需求", "长期价值"], "icons": ["chart-line", "users", "chart-bar"], "center": "稀缺性与产出"}
    if strategy == "object_state":
        if case["id"] == "segment_1":
            return "semantic_flow", make_plan("constraint_transition", ["boat", "rocks", "stream"], ["blocked", "obstacle removed", "continue"],
                [{"at": 0, "state": "floating"}, {"at": .4, "state": "stuck"}, {"at": .8, "state": "moving"}], ["纸船前进", "石头阻挡", "继续前行"])
        return "semantic_flow", make_plan("iteration_loop", ["price", "value", "output"], ["noise", "support"],
            [{"at": 0, "state": "volatile"}, {"at": .45, "state": "obscured"}, {"at": .8, "state": "durable"}], ["价格波动", "价值被遮住", "长期支撑"])
    if case["id"] == "segment_1":
        return "contextual_demo", {"subject": "红纸船", "subject_shape": "boat", "secondary": "女孩与长棍", "obstacle": "岩石", "destination": "两船继续前进", "action": "stop_detour_arrive", "setting": "桥边溪流"}
    return "contextual_demo", {"subject": "市场价格", "subject_shape": "market", "secondary": "真实需求", "obstacle": "短期噪声", "destination": "长期价值", "action": "handoff", "setting": "市场环境"}


def llm_pick(case: dict, config: dict) -> dict:
    system = ("You are a visual director selecting one existing strategy for a short portrait video. "
              "Choose only informational_diagram, object_state, or contextual_demonstration. "
              "Reason from entities, relations, state transitions, emotion and setting. "
              "Do not mention implementation details or invent unsupported capabilities.")
    user = json.dumps({"narration": case["script"], "semantic_analysis": case["semantic"],
                       "strategy_definitions": {"informational_diagram": "relations/comparisons with compact symbolic layout",
                                                "object_state": "same artifact visibly changes state through motion",
                                                "contextual_demonstration": "large scene with actors/objects performing an action"}},
                      ensure_ascii=False, indent=2)
    began = time.perf_counter()
    if os.environ.get("VAGENT_SKIP_LLM") == "1":
        return {"status": "unavailable", "error": "prior real CodexProvider attempts: sandbox initialization rejected; escalated retry timed out at 120s; no synthetic LLM choice used", "latency_s": None, "input": json.loads(user)}
    try:
        result = structured(DirectorSelection, system, user, config)
        return {"status": "ok", "strategy": result.strategy, "rationale": result.rationale,
                "tradeoffs": result.tradeoffs, "confidence": result.confidence,
                "latency_s": round(time.perf_counter() - began, 3), "input": json.loads(user)}
    except Exception as exc:
        return {"status": "unavailable", "error": str(exc),
                "latency_s": round(time.perf_counter() - began, 3), "input": json.loads(user)}


def render_case(case: dict, rule: dict, llm: dict, config: dict) -> dict:
    folder = OUT / case["id"]
    variant = make_variant("zh_shipinhao", 1080, 1920)
    theme = make_theme(config, "zh")
    log = type("ExperimentLog", (), {"event": lambda self, *args, **kwargs: None})()
    audio, duration = audio_for(case, config)
    screens = [{"start": 0, "end": duration * .38, "lines": [case["script"][:12]]},
               {"start": duration * .38, "end": duration * .72, "lines": [case["script"][12:24]]},
               {"start": duration * .72, "end": duration, "lines": [case["script"][24:]]}]
    subs = engine.subtitle_images(screens, theme, variant, folder / "subtitles")
    strategies = ["informational_diagram", "object_state", "contextual_demonstration"]
    names = ["A", "B", "C"]
    outputs = []
    for name, strategy in zip(names, strategies):
        component, params = variant_params(case, strategy)
        scene = engine.SceneSpec(f"{case['id']}_{name}", component, params, 0, duration, [0, duration * .35, duration * .65])
        clips = engine.render_scenes([scene], theme, variant, FPS, config["paths"]["cache"], log, workers=1)
        output = OUT / "blind" / f"{case['id']}_{name}.mp4"
        engine.composite(clips, subs, audio, output, variant, FPS, OUT / "compose" / f"{case['id']}_{name}", duration=duration)
        outputs.append({"anonymous_label": name, "file": str(output), "hidden_strategy": strategy,
                        "component": component, "duration_s": duration})
    return {"id": case["id"], "duration_s": duration, "audio": str(audio), "outputs": outputs,
            "rule": rule, "llm": llm}


def write_review_ui(results: list[dict]) -> None:
    rows = []
    for result in results:
        cards = []
        for item in result["outputs"]:
            rel = Path(item["file"]).relative_to(OUT)
            cards.append(f"<article><h3>候选 {item['anonymous_label']}</h3><video controls preload='metadata' src='{rel.as_posix()}'></video><label>语义清晰度 <input type='number' min='1' max='5'></label><label>运动质量 <input type='number' min='1' max='5'></label><label>审美 <input type='number' min='1' max='5'></label><textarea placeholder='备注'></textarea></article>")
        rows.append(f"<section><h2>{result['id']}</h2>{''.join(cards)}</section>")
    html = "<!doctype html><meta charset='utf-8'><title>Blind visual strategy review</title><style>body{font-family:system-ui;background:#10151d;color:#eee;max-width:1200px;margin:2rem auto}section{border-top:1px solid #556;padding:1rem 0}section{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem}h2{grid-column:1/-1}article{background:#1b2430;padding:1rem}video{width:100%;height:520px;object-fit:contain;background:#080b10}label,textarea{display:block;margin-top:.6rem;width:100%}textarea{height:60px}</style>" + ''.join(rows)
    (OUT / "blind_review.html").write_text(html, encoding="utf-8")


def main() -> int:
    began = time.perf_counter()
    for name in ("blind", "compose"):
        (OUT / name).mkdir(parents=True, exist_ok=True)
    config = configmod.load({"llm": {"provider": "codex_cli", "retries": 1, "timeout_s": 120}})
    results = []
    for case in CASES:
        rule = select_strategy(case["semantic"])
        llm = llm_pick(case, config)
        results.append(render_case(case, rule, llm, config))
    data = {"codex_cli_version": subprocess.check_output(["codex", "--version"], text=True).strip(),
            "provider": config["llm"], "cases": results,
            "elapsed_s": round(time.perf_counter() - began, 3),
            "max_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "interpretation": "two feasibility tests, not measured strategy-selection accuracy",
            "llm_selection_status": [case["llm"]["status"] for case in results]}
    (OUT / "decisions_and_outputs.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    write_review_ui(results)
    print(json.dumps({"output": str(OUT), "decisions": str(OUT / "decisions_and_outputs.json"),
                      "blind_review": str(OUT / "blind_review.html")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
