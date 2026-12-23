"""Event contracts are inputs from production. Do not infer obligations from poses."""
from __future__ import annotations

from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .media import runs

Category = Literal["action", "technical", "rhythm", "character", "semantic", "narrative"]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(min_length=1)
    category: Category = "action"
    type: str = "event"
    expected: str = ""
    dimension_id: int | None = Field(default=None, ge=1, le=25)
    repair_suggestion: str = ""
    severity: Literal["major", "minor", "critical"] = "major"


class Event(Rule):
    scene_id: str | int | None = None
    start_frame: int | None = Field(None, ge=0)
    end_frame_exclusive: int | None = Field(None, ge=1)
    signal: str = Field(min_length=1)
    roi: tuple[float, float, float, float] = (0, 0, 1, 1)
    op: Literal["above", "below", "rise", "fall", "stable"] = "above"
    threshold: float
    min_frames: int = Field(default=1, gt=0)
    max_frames: int | None = Field(default=None, gt=0)
    max_step: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check(self):
        x, y, u, v = self.roi
        if not (0 <= x < u <= 1 and 0 <= y < v <= 1):
            raise ValueError("ROI must be normalized xyxy")
        if self.max_frames is not None and self.max_frames < self.min_frames:
            raise ValueError("Inverted hold range")
        if self.op in ("rise", "fall") and self.threshold <= 0:
            raise ValueError("Expected positive movement")
        if self.op == "stable" and self.threshold < 0:
            raise ValueError("Negative stability tolerance")
        if self.scene_id is None and (self.start_frame is None or self.end_frame_exclusive is None):
            raise ValueError("Each event requires a shot or explicit frame range")
        if self.roi != (0, 0, 1, 1) and self.signal not in COLOR:
            raise ValueError("ROI is defined only for local colour probes")
        return self


class Relation(Rule):
    category: Category = "narrative"
    type: str = "event_order"
    left: str
    right: str
    min_delay: int = 0
    max_delay: int | None = None
    anchor: Literal["start", "end"] = "start"


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tags: dict = Field(default_factory=dict)
    required: list[int] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)
    fps: float | None = Field(None, gt=0, allow_inf_nan=False)
    board_sha256: str | None = None
    allow_black: list[tuple[int, int]] = Field(default_factory=list)
    allow_hold: list[tuple[int, int]] = Field(default_factory=list)

    @model_validator(mode="after")
    def references(self):
        ids = {e.id for e in self.events}
        all_rules = self.events + self.relations
        if len({r.id for r in all_rules}) != len(all_rules):
            raise ValueError("Duplicate rule id")
        for r in self.relations:
            if r.left == r.right or not {r.left, r.right} <= ids:
                raise ValueError(f"Bad event reference in {r.id}")
            if r.max_delay is not None and r.max_delay < r.min_delay:
                raise ValueError("Inverted delay range")
        for i, j in self.allow_black + self.allow_hold:
            if not 0 <= i < j:
                raise ValueError("Invalid exception range")
        return self


COLOR = {"pixels.red": 0, "pixels.green": 1, "pixels.blue": 2}


def from_board(spec: Intent, board: dict) -> Intent:
    """Merge authored shot obligations without allowing a sidecar to erase them.

    Replaying an already expanded contract during repair must be idempotent.
    Never turn the observed pose or cue log into the expected event.
    """
    embedded = []
    for shot in board.get("shots") or board.get("scenes", []):
        for row in shot.get("critic_events", []):
            if "scene_id" in row and str(row["scene_id"]) != str(shot["id"]):
                raise ValueError("Embedded event belongs to a different shot")
            embedded.append(Event.model_validate({**row, "scene_id": str(shot["id"])}))
    relations = [Relation.model_validate(row) for row in board.get("critic_relations", [])]
    if not embedded and not relations:
        return spec
    data = spec.model_dump()
    for key, rules in (("events", embedded), ("relations", relations)):
        existing = {r["id"]: r for r in data[key]}
        for rule in rules:
            if rule.id in existing:
                if existing[rule.id] != rule.model_dump():
                    raise ValueError(f"Conflicting obligation {rule.id}")
            else:
                data[key].append(rule.model_dump())
    return Intent.model_validate(data)


def window(e, shots):
    shot = None
    if e.scene_id is not None:
        shot = next((s for s in shots if s["id"] == str(e.scene_id)), None)
        if not shot:
            raise ValueError(f"Unknown shot {e.scene_id}")
    a = e.start_frame if e.start_frame is not None else shot["start_frame"]
    b = e.end_frame_exclusive if e.end_frame_exclusive is not None else shot["end_frame_exclusive"]
    if a >= b or (shot and not shot["start_frame"] <= a < b <= shot["end_frame_exclusive"]):
        raise ValueError(f"Event {e.id} outside its shot")
    return a, b


def samples(e, a, b, signals, rgb):
    if e.signal in COLOR:
        h, w = rgb.shape[1:3]
        x, y, u, v = e.roi
        block = rgb[a:b, int(y*h):int(np.ceil(v*h)), int(x*w):int(np.ceil(u*w))]
        channel = COLOR[e.signal]
        c = block[..., channel].astype(np.int16)
        others = np.maximum(block[..., (channel+1) % 3], block[..., (channel+2) % 3])
        return (c - others > 40).mean(axis=(1, 2))
    if e.signal not in signals:
        return None
    return np.asarray(signals[e.signal][a:b], dtype=float)


def evaluate(intent, shots, signals, media):
    observed, results = {}, []

    def emit(rule, status, a, b, message, details):
        results.append(dict(category=rule.category, type=rule.type, verdict=status,
                            event_id=rule.id, dimension_id=rule.dimension_id,
                            severity=rule.severity, start_frame=a, end_frame_exclusive=b,
                            expected=rule.expected or rule.id, observed=message, evidence=[details],
                            repair_suggestion=rule.repair_suggestion or "核对事件轨迹、时钟和相邻镜头，再局部复验。"))

    for e in intent.events:
        a, b = window(e, shots)
        detail = dict(signal=e.signal, op=e.op, threshold=e.threshold, window=[a, b],
                      roi=list(e.roi) if e.signal in COLOR else None, min_frames=e.min_frames,
                      max_frames=e.max_frames, max_step=e.max_step)
        y = samples(e, a, b, signals, media.rgb)
        if (y is None or y.shape != (b-a,) or not np.isfinite(y).all()
                or b > len(media.pts) or e.signal.endswith(".cue")):
            emit(e, "unknown", a, b, "实测信号不可用、不完整或仅有计划值", detail)
            continue
        detail.update(min=float(y.min()), max=float(y.max()), first=float(y[0]), last=float(y[-1]))
        mask = {"above": y > e.threshold, "below": y < e.threshold,
                "rise": y - y[0] >= e.threshold, "fall": y[0] - y >= e.threshold,
                "stable": abs(y - y[0]) <= e.threshold}[e.op]
        spans = runs(mask)
        good = [(i, j) for i, j in spans if j-i >= e.min_frames]
        detail["longest"] = max((j-i for i, j in spans), default=0)
        if not good:
            emit(e, "fail", a, b, f"未达到事件条件，最长连续 {detail['longest']} 帧", detail)
            continue
        i, j = good[0]
        detail["matched"] = [a+i, a+j]
        if e.max_step is not None:
            steps = np.flatnonzero(np.abs(np.diff(y)) > e.max_step)
            if len(steps):
                pos = int(steps[0]) + 1
                detail["step"] = float(y[pos] - y[pos-1])
                emit(e, "fail", a+pos-1, a+pos+1, "运动突变超出允许的帧间位移", detail)
                continue
        if e.max_frames is not None and detail["longest"] > e.max_frames:
            i, j = next((u, v) for u, v in good if v-u > e.max_frames)
            detail["matched"] = [a+i, a+j]
            emit(e, "fail", a+i, a+j, f"连续 {j-i} 帧，超出允许时长", detail)
            continue
        observed[e.id] = dict(start_frame=a+i, end_frame_exclusive=a+j, signal=e.signal)
        emit(e, "pass", a+i, a+j, f"连续满足条件 {j-i} 帧", detail)

    for r in intent.relations:
        left, right = observed.get(r.left), observed.get(r.right)
        ev = dict(left=r.left, right=r.right, min_delay=r.min_delay, max_delay=r.max_delay, anchor=r.anchor)
        if not left or not right:
            emit(r, "unknown", None, None, "缺少独立测得的事件，无法判断关系", ev)
            continue
        onset = left["start_frame" if r.anchor == "start" else "end_frame_exclusive"]
        delay = right["start_frame"] - onset
        ev.update(measured_delay_frames=delay, left_frame=onset, right_frame=right["start_frame"])
        ok = delay >= r.min_delay and (r.max_delay is None or delay <= r.max_delay)
        emit(r, "pass" if ok else "fail", right["start_frame"], right["end_frame_exclusive"],
             f"右事件相对左事件延迟 {delay} 帧", ev)
    return observed, results
