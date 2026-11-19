"""Explicit story-logic contract shared by storyboard and Robot beats.

When present, this contract is the source of truth for actor/object ownership
and continuity; prose such as visual is explanation, not executable direction.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1


@dataclass(frozen=True)
class LogicIssue:
    level: str
    code: str
    message: str
    where: str = ""


def _issue(level: str, code: str, message: str, where: str = "") -> LogicIssue:
    return LogicIssue(level, code, message, where)


def skeleton_from_storyboard(storyboard: dict[str, Any]) -> dict[str, Any]:
    """Create a reviewable, intentionally incomplete plan from a storyboard."""
    shots = []
    for shot in storyboard.get("shots", []):
        shots.append({"id": shot.get("id"), "location": "", "actors": {}, "objects": {},
                      "events": [], "continuity": {}})
    return {"version": SCHEMA_VERSION, "status": "needs_review", "actors": {}, "objects": {},
            "locations": [], "shots": shots}


def load(folder: Path) -> dict[str, Any] | None:
    """Load the locked scene plan, preferring the review artifact."""
    folder = Path(folder)
    for path in (folder / "robot2/review/scene_plan.json", folder / "scene_plan.json"):
        if not path.is_file():
            continue
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
    return None


def write_for_episode(folder: Path, storyboard: dict[str, Any]) -> Path:
    """Write an explicit plan if supplied, otherwise a visible review skeleton."""
    root = Path(folder)
    raw = storyboard.get("scene_logic") or storyboard.get("scene_plan")
    plan = dict(raw) if isinstance(raw, dict) else skeleton_from_storyboard(storyboard)
    plan.setdefault("version", SCHEMA_VERSION)
    plan.setdefault("status", "locked" if raw else "needs_review")
    review = root / "robot2/review"
    review.mkdir(parents=True, exist_ok=True)
    path = review / "scene_plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def validate(plan: dict[str, Any], storyboard: dict[str, Any] | None = None) -> list[LogicIssue]:
    """Validate references and state transitions without guessing missing meaning."""
    issues: list[LogicIssue] = []
    where = "scene_plan.json"
    if plan.get("version") != SCHEMA_VERSION:
        issues.append(_issue("error", "LOGIC001", f"scene plan version 必须是 {SCHEMA_VERSION}", where))
    actors = plan.get("actors", {})
    objects = plan.get("objects", {})
    shots = plan.get("shots", [])
    if not isinstance(actors, dict):
        issues.append(_issue("error", "LOGIC002", "actors 必须是对象", where))
        actors = {}
    if not isinstance(objects, dict):
        issues.append(_issue("error", "LOGIC002", "objects 必须是对象", where))
        objects = {}
    if not isinstance(shots, list):
        issues.append(_issue("error", "LOGIC002", "shots 必须是列表", where))
        shots = []
    wanted = {shot.get("id") for shot in (storyboard or {}).get("shots", [])}
    seen: set[Any] = set()
    previous: dict[str, str | None] = {}
    for index, shot in enumerate(shots, 1):
        sid = shot.get("id") if isinstance(shot, dict) else None
        shot_where = f"{where} shots[{index}]"
        if sid in seen:
            issues.append(_issue("error", "LOGIC003", f"镜头 id 重复：{sid}", shot_where))
        seen.add(sid)
        if wanted and sid not in wanted:
            issues.append(_issue("error", "LOGIC003", f"镜头 {sid} 不在 storyboard 中", shot_where))
        if not isinstance(shot, dict):
            issues.append(_issue("error", "LOGIC002", "镜头必须是对象", shot_where))
            continue
        actor_states = shot.get("actors", {}) or {}
        object_states = shot.get("objects", {}) or {}
        events = shot.get("events", []) or []
        for actor, state in actor_states.items():
            if actor not in actors:
                issues.append(_issue("error", "LOGIC004", f"镜头引用了未声明角色 {actor!r}", shot_where))
            if not isinstance(state, dict):
                issues.append(_issue("error", "LOGIC005", f"角色 {actor!r} 的镜头状态必须是对象", shot_where))
                continue
            relation = state.get("relation")
            target = state.get("relative_to")
            if relation and target not in actors:
                issues.append(_issue("error", "LOGIC004", f"角色 {actor!r} 的 relative_to {target!r} 未声明", shot_where))
        for obj, state in object_states.items():
            if obj not in objects:
                issues.append(_issue("error", "LOGIC004", f"镜头引用了未声明道具 {obj!r}", shot_where))
            if not isinstance(state, dict):
                issues.append(_issue("error", "LOGIC005", f"道具 {obj!r} 的镜头状态必须是对象", shot_where))
        if not isinstance(events, list):
            issues.append(_issue("error", "LOGIC005", "events 必须是列表", shot_where))
            events = []
        for event_index, event in enumerate(events, 1):
            event_where = f"{shot_where}.events[{event_index}]"
            if not isinstance(event, dict):
                issues.append(_issue("error", "LOGIC005", "事件必须是对象", event_where))
                continue
            actor = event.get("actor")
            obj = event.get("object")
            if actor not in actors:
                issues.append(_issue("error", "LOGIC004", f"事件角色 {actor!r} 未声明", event_where))
            if obj is not None and obj not in objects:
                issues.append(_issue("error", "LOGIC004", f"事件道具 {obj!r} 未声明", event_where))
            action = event.get("action")
            if not isinstance(action, str) or not action:
                issues.append(_issue("error", "LOGIC005", "事件缺少 action", event_where))
        _check_state_transitions(shot, object_states, previous, issues, shot_where)
        for obj, state in object_states.items():
            if isinstance(state, dict):
                previous[obj] = state.get("owner")
    if wanted and seen != wanted:
        issues.append(_issue("error", "LOGIC003", f"scene plan 与 storyboard 镜头不一致：缺 {sorted(wanted - seen)}，多 {sorted(seen - wanted)}", where))
    return issues


def _check_state_transitions(shot: dict[str, Any], states: dict[str, Any], previous: dict[str, str | None],
                             issues: list[LogicIssue], where: str) -> None:
    for obj, state in states.items():
        if not isinstance(state, dict):
            continue
        owner = state.get("owner")
        before = state.get("before")
        if before == "in_hand" and not previous.get(obj):
            issues.append(_issue("error", "LOGIC006", f"道具 {obj!r} 声明从手中开始，但前一状态没有 owner", where))
        if owner and owner not in (shot.get("actors") or {}):
            issues.append(_issue("error", "LOGIC006", f"道具 {obj!r} 的 owner {owner!r} 不在本镜头可见角色中", where))


def validate_against_beats(plan: dict[str, Any], beats_module: Any) -> list[LogicIssue]:
    """Check executable beats against ownership, position and motion rules."""
    issues: list[LogicIssue] = []
    flags = getattr(beats_module, "flags", {}) or {}
    declared = getattr(beats_module, "ACTORS", None) or flags.get("ACTORS", {}) or {}
    primary = getattr(beats_module, "PRIMARY_ACTOR", None) or flags.get("PRIMARY_ACTOR", "ben")
    beats = getattr(beats_module, "BEATS", None)
    if beats is None:
        beats = getattr(beats_module, "beats", {}) or {}
    for shot in plan.get("shots", []):
        sid = shot.get("id")
        beat = beats.get(sid, {}) if isinstance(beats, dict) else {}
        actor_cmds = beat.get("actors", {}) if isinstance(beat, dict) else {}
        actor_states = shot.get("actors", {}) or {}
        for actor in actor_states:
            if actor not in declared and actor != primary:
                issues.append(_issue("error", "LOGIC007", f"角色 {actor!r} 没有 ACTORS 配置", f"BEATS[{sid}]"))
        for actor, state in actor_states.items():
            if not isinstance(state, dict):
                continue
            command = actor_cmds.get(actor, {}) if isinstance(actor_cmds, dict) else {}
            if state.get("visible", True) is False:
                continue
            relation = state.get("relation")
            target = state.get("relative_to")
            if relation == "ahead_of" and target == primary:
                offset = command.get("offset", declared.get(actor, {}).get("offset", 0))
                if not isinstance(offset, (int, float)) or offset <= 0:
                    issues.append(_issue("error", "LOGIC008", f"角色 {actor!r} 应在 {target!r} 前方，但 offset 不为正", f"BEATS[{sid}]"))
            held = state.get("held_prop")
            if held and not _holds(command, held):
                issues.append(_issue("error", "LOGIC009", f"角色 {actor!r} 应持有 {held!r}，但 beats 没有对应 hold", f"BEATS[{sid}]"))
            moving = _beat_moves(beat) if actor == primary else bool(
                command.get("move") or command.get("walk") or _has_walk(command.get("actions")))
            if state.get("moving") and not moving:
                issues.append(_issue("error", "LOGIC010", f"角色 {actor!r} 应移动，但没有 move/walk 动作", f"BEATS[{sid}]"))
        together = (shot.get("continuity") or {}).get("move_together", [])
        if together:
            for actor in together:
                if actor == primary:
                    moving = _beat_moves(beat)
                else:
                    cmd = actor_cmds.get(actor, {}) if isinstance(actor_cmds, dict) else {}
                    moving = bool(cmd.get("move") or cmd.get("walk") or _has_walk(cmd.get("actions")))
                if not moving:
                    issues.append(_issue("error", "LOGIC010", f"move_together 角色 {actor!r} 没有连续移动动作", f"BEATS[{sid}]"))
    return issues


def _holds(command: dict[str, Any], name: str) -> bool:
    hold = command.get("hold")
    return isinstance(hold, (list, tuple)) and bool(hold) and hold[0] == name


def _has_walk(actions: Any) -> bool:
    return isinstance(actions, list) and any(isinstance(a, dict) and a.get("walk") for a in actions)


def _beat_moves(beat: Any) -> bool:
    return isinstance(beat, dict) and (bool(beat.get("walk")) or _has_walk(beat.get("actions")))
