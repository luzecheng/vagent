#!/usr/bin/env python3
"""One-call whole-script visual planning validation, without rendering."""
from __future__ import annotations

import json
import resource
import subprocess
import sys
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vagent import config as configmod
from vagent.llm.client import structured
from vagent.visual.director import select_strategy

SOURCE = ROOT / "output/2026-11-17_ai-creation-studio-codex-v6"
OUT = ROOT / "output/2026-11-18-batch-visual-plan-validation"


class PlannedScene(BaseModel):
    scene_id: int
    narration: str = Field(min_length=1, max_length=120)
    strategy: Literal["informational_diagram", "object_state", "contextual_demonstration"]
    core_semantic_intent: str = Field(min_length=4, max_length=160)
    entities: list[str] = Field(min_length=1, max_length=8)
    relationships: list[str] = Field(min_length=1, max_length=6)
    observable_state_transitions: list[str] = Field(min_length=1, max_length=6)
    rationale: str = Field(min_length=20, max_length=300)
    confidence: float = Field(ge=0, le=1)
    pacing_role: Literal["opening", "build", "contrast", "development", "turn", "resolution"]


class BatchVisualPlan(BaseModel):
    scenes: list[PlannedScene] = Field(min_length=10, max_length=20)
    variety_notes: list[str] = Field(min_length=2, max_length=8)
    whole_script_rationale: str = Field(min_length=30, max_length=500)


def deterministic_semantics(sentence: dict, scene: dict) -> dict:
    diagram = scene.get("diagram_zh") or {}
    labels = diagram.get("labels") or []
    component = scene.get("component", "")
    states = scene.get("reveal_on") or scene.get("sentence_ids") or [sentence["id"]]
    relation_by_component = {
        "hook": ["contrast between easier creation and difficult excellence"],
        "dialogue": ["desire is ahead of actual creative process"],
        "strike": ["technical limits constrain an idea"],
        "compare_cards": ["access to tools differs from quality of result"],
        "cycle": ["attempt feeds revision"],
        "checklist": ["multiple qualities jointly support judgment"],
        "choice_consequence": ["execution and thinking have different roles"],
        "balance": ["low starting point and high standard coexist"],
        "punchline": ["creative output connects to creator identity"],
    }
    transitions = [f"sentence {sid} becomes visible" for sid in states]
    if component in {"cycle", "strike", "choice_consequence", "balance"}:
        transitions += ["visual state changes after the spoken turn"]
    return {"concrete_entities": labels or [component], "relations": relation_by_component.get(component, ["narration develops a claim"]),
            "state_transitions": transitions, "emotion": "", "setting": "" if component not in {"dialogue"} else "creative workspace",
            "action": "state change" if len(transitions) > 1 else "explain relation"}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    board = json.loads((SOURCE / "storyboard.json").read_text(encoding="utf-8"))
    timeline = json.loads((SOURCE / "build/timeline_zh.json").read_text(encoding="utf-8"))
    board_by_sentence = {sid: scene for scene in board["scenes"] for sid in scene["sentence_ids"]}
    units = []
    baselines = []
    for sentence in timeline["sentences"]:
        scene = board_by_sentence[sentence["id"]]
        semantic = deterministic_semantics(sentence, scene)
        rule = select_strategy(semantic)
        units.append({"scene_id": sentence["id"], "narration": sentence["text"], "semantic_input": semantic,
                      "existing_storyboard_component": scene.get("component"), "existing_diagram": scene.get("diagram_zh"),
                      "rule_based_baseline": rule})
        baselines.append({"scene_id": sentence["id"], "strategy": rule["strategy"], "rationale": rule["rationale"],
                          "signals": rule["signals"]})
    user = json.dumps({"script_units": units, "planning_rules": {
        "scene_count": "one plan item per supplied narration unit, keep 10-20 items",
        "strategy_definitions": {"informational_diagram": "relations, comparisons and abstract dependencies",
                                 "object_state": "same entity visibly changes through observable motion",
                                 "contextual_demonstration": "large concrete scene with actors/objects performing an action"},
        "requirements": ["avoid repeating one strategy when another expresses the meaning better",
                          "preserve narration order", "use confidence as uncertainty, not certainty"]}}, ensure_ascii=False, indent=2)
    system = ("You are a visual director planning a full short video in one pass. "
              "Return only the supplied JSON schema. Plan one scene for every script unit. "
              "Choose only the three allowed strategies. Use semantic relations, entities, observable state changes, "
              "emotion and context. Consider pacing and repetition across the whole plan. "
              "Do not refer to candidate A/B/C, human review, reviewer preferences, or any hidden mapping.")
    config = configmod.load({"llm": {"provider": "codex_cli", "retries": 1, "timeout_s": 240,
                                      "codex_ignore_user_config": True}})
    raw = []
    began = time.perf_counter()
    try:
        plan = structured(BatchVisualPlan, system, user, config, capture=raw.append)
        llm_result = {"status": "ok", "validated_plan": plan.model_dump(),
                      "original_model_output": raw[-1] if raw else plan.model_dump(),
                      "latency_s": round(time.perf_counter() - began, 3)}
    except Exception as exc:
        llm_result = {"status": "unavailable", "error": str(exc),
                      "latency_s": round(time.perf_counter() - began, 3), "original_model_output": raw[-1] if raw else None}
    output = {"source_script": str(SOURCE / "script_zh.txt"), "source_storyboard": str(SOURCE / "storyboard.json"),
              "source_timeline": str(SOURCE / "build/timeline_zh.json"), "provider": config["llm"],
              "codex_cli_version": subprocess.check_output(["codex", "--version"], text=True).strip(),
              "invocation_count": 1, "llm": llm_result, "rule_based_baseline": baselines,
              "script_units": units, "blind_review": {"status": "pending_human_validation",
                  "ui": str(ROOT / "output/2026-11-18-visual-director-llm-validation/blind_review.html"),
                  "human_labels_included": False},
              "rendered": False, "max_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    (OUT / "visual_plan_batch.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(OUT / "visual_plan_batch.json"), "status": llm_result["status"],
                      "latency_s": llm_result["latency_s"]}, ensure_ascii=False))
    return 0 if llm_result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
