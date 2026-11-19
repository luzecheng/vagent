"""Small, renderer-independent visual director for Robot episodes.

The director turns storyboard intent and existing beat metadata into an
auditable shot plan. It does not invent a renderer; actual motion remains the
responsibility of ``robotfilm.robot_story`` and is unknown until frames are reviewed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

STRATEGIES = {"informational_diagram", "object_state", "contextual_demonstration"}
_STATE_WORDS = re.compile(r"逐渐|随后|出现|加入|汇聚|变成|减少|增加|恢复|下跌|上升|循环|稳定|熄灭|升起|改变")
_CONTEXT_WORDS = re.compile(r"机器人|走向|经过|沿着|停下|打开|观察|面对|旁边|远处|桌面|工作台")


class DirectorSelection(BaseModel):
    strategy: Literal["informational_diagram", "object_state", "contextual_demonstration"]
    rationale: str = Field(min_length=20, max_length=800)
    tradeoffs: list[str] = Field(min_length=1, max_length=4)
    confidence: float = Field(ge=0, le=1)


class DirectorShot(BaseModel):
    shot_id: int
    source_text: str
    intent: str
    strategy: Literal["informational_diagram", "object_state", "contextual_demonstration"]
    primary_subject: str
    entities: list[str] = Field(default_factory=list)
    observable_change: list[str] = Field(default_factory=list)
    transition_reason: str
    rationale: str
    recommended_camera: Literal["full", "medium", "close"]
    composition: dict[str, Any]
    repetition_risk: Literal["low", "medium", "high"]
    actual_motion: Literal["planned", "unknown"] = "unknown"


class VisualDirectorPlan(BaseModel):
    version: int = 1
    language: str
    aspect: str
    source: str = "storyboard + existing beats"
    shots: list[DirectorShot]
    warnings: list[str] = Field(default_factory=list)


def _fx_name(beat: dict[str, Any]) -> str:
    fx = beat.get("fx")
    return getattr(fx, "__name__", "") if fx else ""


def _entities(beat: dict[str, Any]) -> list[str]:
    names = []
    for station in beat.get("stations", []) or []:
        if station and station[0] not in names:
            names.append(str(station[0]))
    return names


def _signals(shot: dict[str, Any], beat: dict[str, Any]) -> dict[str, Any]:
    visual = str(shot.get("visual", ""))
    diagram = shot.get("diagram_zh") or shot.get("diagram_en") or {}
    entities = _entities(beat)
    transitions = bool(_STATE_WORDS.search(visual)) or bool(
        any(any(k in (station[3] if len(station) > 3 and isinstance(station[3], dict) else {})
                for k in ("taken", "out", "windows", "in_at", "out_at"))
                for station in beat.get("stations", []) or []))
    context = bool(_CONTEXT_WORDS.search(visual))
    return {"visual": visual, "kind": diagram.get("kind", ""),
            "labels": list(diagram.get("labels", []) or []), "entities": entities,
            "transitions": transitions, "context": context,
            "actions": [str(a.get("pose", "")) for a in beat.get("actions", []) or []],
            "fx": _fx_name(beat)}


def _choose(shot: dict[str, Any], beat: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    s = _signals(shot, beat)
    if s["transitions"] and (s["entities"] or s["actions"]):
        strategy = "object_state"
        rationale = "旁白与现有视觉描述包含可观察的状态变化，且已有道具/动作可承载同一对象的变化。"
    elif s["context"] and len(s["entities"]) >= 2:
        strategy = "contextual_demonstration"
        rationale = "画面包含具体对象、空间关系和角色行为，情境演示比独立图标更能表达关系。"
    else:
        strategy = "informational_diagram"
        rationale = "当前意图主要是关系、比较或趋势，信息图解可以压缩信息而不增加无关场景。"
    return strategy, rationale, s


def _camera(strategy: str, previous: str | None, aspect: str) -> str:
    # In portrait, full is reserved for an explicit spatial demonstration;
    # otherwise the vertical canvas turns sky/ground into empty padding.
    if aspect == "9:16":
        return "close" if strategy == "informational_diagram" else "medium"
    if strategy == "contextual_demonstration":
        preferred = "full"
    elif strategy == "object_state":
        preferred = "medium"
    else:
        preferred = "medium"
    return {"full": "medium", "medium": "close", "close": "full"}[preferred] if preferred == previous else preferred


def build_plan(board: dict[str, Any], beats: Any, lang: str = "zh") -> VisualDirectorPlan:
    """Build a plan from existing episode inputs; no model call and no topic rules."""
    aspect = "9:16" if lang == "zh" else "16:9"
    rows: list[DirectorShot] = []
    warnings: list[str] = []
    previous_signature = None
    previous_strategy = None
    previous_camera = None
    beat_map = getattr(beats, "BEATS", {}) or {}
    for index, shot in enumerate(board.get("shots", []), 1):
        sid = int(shot.get("id", index))
        beat = beat_map.get(sid, beat_map.get(str(sid), {})) or {}
        strategy, rationale, signals = _choose(shot, beat)
        entities = signals["entities"]
        primary = entities[0] if entities else (signals["labels"][0] if signals["labels"] else "narration")
        changes = []
        if signals["transitions"]:
            changes.append("同一主对象发生状态或阶段变化")
        if signals["actions"]:
            changes.append("机器人动作序列：" + "→".join(a for a in signals["actions"] if a))
        if signals["fx"]:
            changes.append("现有效果层：" + signals["fx"])
        if not changes:
            changes.append("静态强调：旁白承担结论，画面只保持关系清晰")
        camera = _camera(strategy, previous_camera, aspect)
        signature = (strategy, primary, tuple(entities))
        risk = "high" if signature == previous_signature else ("medium" if strategy == previous_strategy else "low")
        if risk == "high":
            warnings.append(f"shot {sid}: 与上一镜头共享策略、主对象和道具集合，需人工确认是否重复")
        rows.append(DirectorShot(
            shot_id=sid,
            source_text=str(shot.get("narration", "")),
            intent=str(shot.get("act", "")),
            strategy=strategy,
            primary_subject=primary,
            entities=entities,
            observable_change=changes,
            transition_reason=("开场建立语境" if not rows else
                               "切换到新的叙事目标" if strategy != previous_strategy else
                               "延续主题但更换状态或证据"),
            rationale=rationale,
            recommended_camera=camera,
            composition={"aspect": aspect, "safe_margin": 0.06 if lang == "zh" else 0.04,
                         "subtitle_zone": "bottom_20_percent", "focus": primary,
                         "max_primary_objects": 1, "max_supporting_objects": 3},
            repetition_risk=risk,
        ))
        previous_signature, previous_strategy, previous_camera = signature, strategy, camera
    return VisualDirectorPlan(language=lang, aspect=aspect, shots=rows, warnings=warnings)


def write_plan(path: Path, plan: VisualDirectorPlan, board: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"plan": plan.model_dump(), "storyboard_shots": len(board.get("shots", []))}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def build_and_write(folder: Path, beats: Any, lang: str) -> Path | None:
    board_path = folder / "storyboard.json"
    if not board_path.is_file():
        return None
    board = json.loads(board_path.read_text(encoding="utf-8"))
    return write_plan(folder / "robot2" / "review" / f"visual_director_plan_{lang}.json",
                      build_plan(board, beats, lang), board)


def select_strategy(spec: dict[str, Any]) -> dict[str, Any]:
    """Backward-compatible advisory selector used by the Visual Director experiment."""
    concrete = len(spec.get("concrete_entities", []))
    relations = set(spec.get("relations", []))
    states = len(spec.get("state_transitions", []))
    emotion = bool(spec.get("emotion"))
    context = bool(spec.get("setting"))
    if context and concrete >= 2 and (emotion or spec.get("action")):
        strategy = "contextual_demonstration"
        rationale = "concrete actors/objects plus setting or action benefit from a scaled scene"
    elif states >= 3 and concrete >= 2:
        strategy = "object_state"
        rationale = "multiple state transitions require the same artifact to move and change"
    else:
        strategy = "informational_diagram"
        rationale = "the dominant meaning is a relation or comparison with few concrete state changes"
    return {"strategy": strategy, "rationale": rationale,
            "signals": {"concrete_entities": concrete, "relations": sorted(relations),
                        "state_transitions": states, "emotion": emotion, "setting": context}}
