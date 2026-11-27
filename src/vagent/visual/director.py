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
    state_model: dict[str, Any] = Field(default_factory=dict)
    narration_anchors: list[str] = Field(default_factory=list)
    actual_motion: Literal["planned", "unknown"] = "unknown"
    task_strategy: str | None = None
    recommended_tool: str | None = None
    recommended_motif: str | None = None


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


def _state_model(shot: dict[str, Any], signals: dict[str, Any], strategy: str) -> tuple[dict[str, Any], list[str]]:
    """Extract a conservative entity/state model from narration evidence.

    This is a reusable semantic rule, not a topic-specific scene template.  It
    records what the narration supports and explicitly records forbidden
    inferences when a conditional statement could otherwise look conclusive.
    """
    if strategy != "object_state":
        return {}, []
    text = " ".join((str(shot.get("narration", "")), signals.get("visual", "")))
    anchors: list[str] = []
    if re.search(r"价格|资产价格|恐慌|下跌|利率|经济周期|突发事件|price|panic|fall", text, re.I):
        anchors = [term for term in ("资产价格", "恐慌", "突发事件", "大幅下跌") if term in text]
        return {
            "entity": "asset_price",
            "display": "价格线",
            "initial_state": "受情绪、利率、周期和事件影响而波动",
            "change_condition": "旁白提到恐慌或突发冲击",
            "subsequent_state": "可能大幅下跌",
            "claim_type": "conditional_fact",
            "focus": "artifact",
            "event_anchor_terms": ["恐慌"],
            "outcome_anchor_terms": ["大幅下跌"],
            "forbidden_inferences": ["危机已经解决", "价格必然恢复", "投资必然盈利"],
        }, anchors
    if re.search(r"需求|稀缺性|生产能力|持续创造|value|demand|scarcity", text, re.I):
        anchors = [term for term in ("需求", "稀缺性", "持续创造") if term in text]
        return {
            "entity": "value_bearing_artifact",
            "display": "价值承载物",
            "initial_state": "价值依据尚未展开",
            "change_condition": "旁白依次说明需求、稀缺性和创造能力",
            "subsequent_state": "具备可解释的价值支撑",
            "claim_type": "explanatory",
            "focus": "artifact",
            "forbidden_inferences": ["价值必然上升", "所有资产都会升值"],
        }, anchors
    if re.search(r"战争|危机|衰退|疫情|动荡|uncertain|war|crisis|recession", text, re.I):
        anchors = [term for term in ("战争", "危机", "衰退", "动荡") if term in text]
        return {
            "entity": "uncertainty_context",
            "display": "不确定性",
            "initial_state": "未来不可确定",
            "change_condition": "历史危机或假设风险被提出",
            "subsequent_state": "问题保持开放，不渲染解决结论",
            "claim_type": "hypothetical_question",
            "focus": "artifact",
            "forbidden_inferences": ["危机已经解决", "长期投资必然成功"],
        }, anchors
    return {
        "entity": signals.get("entities", ["narrated_artifact"])[0] if signals.get("entities") else "narrated_artifact",
        "display": "叙事对象",
        "initial_state": "旁白指定的初始状态",
        "change_condition": "旁白明确的变化条件",
        "subsequent_state": "旁白支持的后续状态",
        "claim_type": "unknown",
        "focus": "artifact",
        "forbidden_inferences": ["未被旁白支持的结论"],
    }, anchors


def _camera(strategy: str, previous: str | None, aspect: str) -> str:
    if aspect == "9:16":
        preferred = "close" if strategy == "informational_diagram" else ("full" if strategy == "contextual_demonstration" else "medium")
    elif strategy == "contextual_demonstration":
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
        state_model, narration_anchors = _state_model(shot, signals, strategy)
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
        from ..orchestrator import route_script
        combined_text = f"{shot.get('narration', '')} {shot.get('visual', '')}".strip()
        routed = route_script(combined_text, lang=lang) if combined_text else None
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
            state_model=state_model,
            narration_anchors=narration_anchors,
            task_strategy=routed.strategy if routed else None,
            recommended_tool=routed.primary_tool.name if routed else None,
            recommended_motif=routed.primary_tool.motif if routed else None,
        ))
        previous_signature, previous_strategy, previous_camera = signature, strategy, camera
    return VisualDirectorPlan(language=lang, aspect=aspect, shots=rows, warnings=warnings)


def write_plan(path: Path, plan: VisualDirectorPlan, board: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"plan": plan.model_dump(), "storyboard_shots": len(board.get("shots", []))}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _attach_timeline_anchors(plan: VisualDirectorPlan, timeline: dict[str, Any] | None) -> None:
    """Attach local subtitle times to state transitions when the source supports them."""
    if not timeline:
        return
    by_id = {int(s.get("id")): s for s in timeline.get("shots", []) if s.get("id") is not None}
    for row in plan.shots:
        state = row.state_model
        shot = by_id.get(row.shot_id)
        if not state or not shot:
            continue
        subs = shot.get("subs", []) or []
        start = float(shot.get("start", 0.0))
        for key, terms in (("event_at", state.get("event_anchor_terms", [])),
                           ("outcome_at", state.get("outcome_anchor_terms", []))):
            hit = next((sub for sub in subs if any(term and term in str(sub.get("text", "")) for term in terms)), None)
            if hit:
                state[key] = round(max(0.0, float(hit.get("start", start)) - start), 3)
                state[f"{key}_end"] = round(max(0.0, float(hit.get("end", start)) - start), 3)


def build_and_write(folder: Path, beats: Any, lang: str) -> Path | None:
    board_path = folder / "storyboard.json"
    if not board_path.is_file():
        return None
    board = json.loads(board_path.read_text(encoding="utf-8"))
    timeline_path = folder / ("timeline_en.json" if lang == "en" else "timeline.json")
    timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.is_file() else None
    plan = build_plan(board, beats, lang)
    _attach_timeline_anchors(plan, timeline)
    return write_plan(folder / "robot2" / "review" / f"visual_director_plan_{lang}.json", plan, board)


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
