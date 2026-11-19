"""General visual plan: numbered sentences -> intent shots -> components -> triggers.

The plan is renderer-agnostic.  A binder maps each shot's trigger sentences to
the real times in the narration timeline, then reuses the existing SceneSpec,
component renderer and subtitle screens.
"""
from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from ..plan.schema import source_numbers
from ..render.components import CompareCards, Dialogue, Punchline, Timeline
from ..render.engine import SceneSpec

LEAD = 0.15
HAN = re.compile(r"[一-鿿]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)?%?")

COMPONENTS = {
    "dialogue": Dialogue,
    "compare_cards": CompareCards,
    "timeline": Timeline,
    "narrator": Punchline,
}
RENDERED = {
    "dialogue": "dialogue",
    "compare_cards": "compare_cards",
    "timeline": "timeline",
    "narrator": "punchline",       # the narrator shot is the large kinetic text card
}


class Trigger(BaseModel):
    sentence_id: int
    target: str = ""
    action: Literal["show", "highlight", "tick"] = "show"


class PlanShot(BaseModel):
    id: int
    sentences: list[int] = Field(min_length=1)
    intent: str
    component: Literal["dialogue", "compare_cards", "timeline", "narrator", "continue"]
    content: dict[str, Any] = Field(default_factory=dict)
    triggers: list[Trigger] = Field(default_factory=list)
    continues: int | None = None


class VisualPlan(BaseModel):
    title: str = ""
    summary: str = ""
    shots: list[PlanShot] = Field(min_length=1)


def problems(plan: VisualPlan, sentences: dict[int, str]) -> list[str]:
    """Semantic checks fed back to the planner on a retry."""
    out: list[str] = []
    ids = sorted(sentences)
    covered = [i for shot in plan.shots for i in shot.sentences]
    if covered != ids:
        missing = sorted(set(ids) - set(covered))
        extra = sorted(set(covered) - set(ids))
        dupes = sorted({i for i in covered if covered.count(i) > 1})
        message = "shots 必须按顺序、不重复地覆盖全部旁白编号"
        if missing:
            message += f"；缺 {missing}"
        if extra:
            message += f"；多 {extra}"
        if dupes:
            message += f"；重复 {dupes}"
        out.append(message)
    shot_ids = [shot.id for shot in plan.shots]
    if len(set(shot_ids)) != len(shot_ids):
        out.append(f"shot id 必须唯一；现在是 {shot_ids}")

    last_visual: PlanShot | None = None
    for shot in plan.shots:
        if shot.sentences != list(range(shot.sentences[0], shot.sentences[0] + len(shot.sentences))):
            out.append(f"镜头 {shot.id}: sentences 必须是连续编号")
        if not shot.intent.strip():
            out.append(f"镜头 {shot.id}: intent 不能为空")
        if shot.component == "continue":
            if last_visual is None:
                out.append(f"镜头 {shot.id}: 第一个镜头不能是 continue")
            else:
                if shot.continues is not None and shot.continues != last_visual.id:
                    out.append(f"镜头 {shot.id}: continue 应指向当前镜头 {last_visual.id}")
                if shot.content:
                    out.append(f"镜头 {shot.id}: continue 不应该有 content")
                if shot.triggers and any(t.sentence_id not in shot.sentences for t in shot.triggers):
                    out.append(f"镜头 {shot.id}: continue 的触发点必须属于这个镜头的 sentences")
            continue
        last_visual = shot
        model = COMPONENTS[shot.component]
        try:
            content = model.model_validate(shot.content)
        except ValidationError as exc:
            rows = "；".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:4])
            out.append(f"镜头 {shot.id} {shot.component} 的 content 不合法：{rows}")
            continue
        if shot.triggers:
            tids = [t.sentence_id for t in shot.triggers]
            if any(tid not in shot.sentences for tid in tids):
                out.append(f"镜头 {shot.id}: 触发点的 sentence_id 必须属于这个镜头的 sentences")
            if tids != sorted(tids):
                out.append(f"镜头 {shot.id}: 触发点必须按旁白顺序排列")
            expected = _expected_triggers(shot, content)
            if expected is not None and len(tids) != expected:
                out.append(f"镜头 {shot.id} {shot.component}: 需要 {expected} 个触发点，现在 {len(tids)} 个")
        texts = " ".join(_texts(shot.content))
        if texts and not HAN.search(texts):
            out.append(f"镜头 {shot.id}: 画面文字需要使用中文")
        source = "".join(sentences.get(i, "") for i in shot.sentences)
        stated = source_numbers(source)
        for number in _numbers(shot.content):
            if _normal(number) not in stated:
                out.append(f"镜头 {shot.id}: 数字 {number} 不在这个镜头的旁白里（数据红线）")
    return out


def _expected_triggers(shot: PlanShot, content) -> int | None:
    if shot.component == "dialogue":
        return len(content.lines)
    if shot.component == "compare_cards":
        return 2
    if shot.component == "timeline":
        return len(content.items)
    if shot.component == "narrator":
        return 1
    return None


def merge_continues(plan: VisualPlan) -> VisualPlan:
    """Fold every continue shot into the visual shot it continues."""
    shots: list[PlanShot] = []
    for shot in plan.shots:
        if shot.component == "continue":
            if not shots:
                raise ValueError("continue 不能是第一个镜头")
            previous = shots[-1].model_copy(deep=True)
            previous.sentences = [*previous.sentences, *shot.sentences]
            previous.triggers = [*previous.triggers, *shot.triggers]
            shots[-1] = previous
        else:
            shots.append(shot.model_copy(deep=True))
    return VisualPlan(title=plan.title, summary=plan.summary, shots=shots)


def to_scene_specs(plan: VisualPlan, timeline: dict) -> list[SceneSpec]:
    """Bind trigger sentence ids to the real narration times and build classic SceneSpecs.

    When several visual parts share one sentence, successive parts use that sentence's
    successive subtitle screens, so the second line/item appears with its clause, not at
    the sentence's first word.
    """
    plan = merge_continues(plan)
    sentences = {int(s["id"]): s for s in timeline.get("sentences", [])}
    screens: dict[int, list[dict]] = {}
    for screen in timeline.get("screens", []):
        sentence_id = screen.get("sentence_id")
        if sentence_id is not None:
            screens.setdefault(int(sentence_id), []).append(screen)
    starts: list[float] = []
    for index, shot in enumerate(plan.shots):
        first = sentences.get(shot.sentences[0])
        if first is None:
            raise ValueError(f"timeline 里没有旁白 {shot.sentences[0]}")
        starts.append(0.0 if index == 0 else max(0.0, float(first["clip_start"]) - LEAD))
    specs: list[SceneSpec] = []
    for index, shot in enumerate(plan.shots):
        start = starts[index]
        end = starts[index + 1] if index + 1 < len(starts) else float(timeline["duration"])
        if end <= start:
            end = start + 0.5
        trigger_ids = [t.sentence_id for t in shot.triggers] or [shot.sentences[0]]
        used: dict[int, int] = {}
        reveals = []
        for sentence_id in trigger_ids:
            sentence = sentences.get(sentence_id)
            if sentence is None:
                raise ValueError(f"timeline 里没有旁白 {sentence_id}")
            chunk_index = used.get(sentence_id, 0)
            used[sentence_id] = chunk_index + 1
            chunks = screens.get(sentence_id, [])
            at = float(chunks[min(chunk_index, len(chunks) - 1)]["start"]) if chunks else float(sentence["start"])
            reveals.append(max(start, at - 0.1))
        specs.append(SceneSpec(f"s{shot.id}", RENDERED[shot.component], shot.content,
                               round(start, 3), round(end, 3), [round(r, 3) for r in reveals]))
    for current, following in zip(specs, specs[1:]):
        following.start = current.end
        following.reveals = [max(following.start, r) for r in following.reveals]
    return specs


def bound_plan(plan: VisualPlan, specs: list[SceneSpec], timeline: dict) -> dict:
    """JSON-safe record of what was actually drawn and when."""
    plan = merge_continues(plan)
    sentences = {int(s["id"]): s for s in timeline.get("sentences", [])}
    rows = []
    for shot, spec in zip(plan.shots, specs):
        triggers = []
        for index, trigger in enumerate(shot.triggers):
            if trigger.sentence_id not in sentences:
                continue
            at = (spec.reveals[index] + 0.1 if index < len(spec.reveals)
                  else float(sentences[trigger.sentence_id]["start"]))
            triggers.append({"sentence_id": trigger.sentence_id, "target": trigger.target,
                             "action": trigger.action, "at": round(at, 3)})
        rows.append({
            "id": shot.id,
            "sentences": shot.sentences,
            "intent": shot.intent,
            "component": shot.component,
            "start": round(spec.start, 3),
            "end": round(spec.end, 3),
            "reveals": [round(r, 3) for r in spec.reveals],
            "triggers": triggers,
        })
    return {"version": 1, "duration": round(specs[-1].end if specs else 0.0, 3), "shots": rows}


def write_plan(path, plan: VisualPlan, script) -> None:
    data = {
        "version": 1,
        "script": script.text,
        "narration": [{"id": s.id, "text": s.text} for s in script.sentences],
        "plan": plan.model_dump(),
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _texts(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for key, item in value.items() if key not in ("icon", "icons", "layout")
                for t in _texts(item)]
    if isinstance(value, list):
        return [t for item in value for t in _texts(item)]
    return []


def _numbers(value) -> list[str]:
    found: list[str] = []
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        found.append(f"{value:g}")
    elif isinstance(value, dict):
        for key, item in value.items():
            if key in ("icon", "icons", "layout"):
                continue
            found.extend(_numbers(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_numbers(item))
    elif isinstance(value, str):
        found.extend(NUMBER.findall(value))
    return found


def _normal(number: str) -> str:
    return number.replace(",", "").rstrip("%")
