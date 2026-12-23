"""Authored interaction obligations. All frame intervals are zero-based [start, stop)."""
from __future__ import annotations

from math import hypot, isclose
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Vector = tuple[float, float, float]


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class Mark(Spec):
    object: str = Field(min_length=1)
    mesh: str | None = Field(default=None, min_length=1)
    point: Vector = (0., 0., 0.)
    axis: Vector = (0., 0., 1.)

    @model_validator(mode="after")
    def usable(self):
        if hypot(*self.axis) < 1e-8:
            raise ValueError("Zero local axis")
        return self


class Phase(Spec):
    shot: str = Field(min_length=1)
    start: int = Field(ge=0, strict=True)
    stop: int = Field(gt=0, strict=True)
    state: Literal["held", "handoff", "flight", "rest", "touch"]
    hands: list[str] = Field(default_factory=list)
    direction: Vector | None = None
    angle_deg: float | None = Field(default=None, ge=0, lt=180)
    floor_z: float | None = None
    floor_tolerance: float | None = Field(default=None, ge=0)
    min_travel: float | None = Field(default=None, gt=0)
    max_drift: float | None = Field(default=None, ge=0)
    in_frame: bool = False
    require_intersection: bool = False

    @model_validator(mode="after")
    def conditions(self):
        if self.start >= self.stop:
            raise ValueError("Empty time window")
        count = {"held": 1, "handoff": 2, "rest": 0, "flight": 0, "touch": 1}[self.state]
        if len(self.hands) != count or len(set(self.hands)) != count:
            raise ValueError(f"{self.state} requires {count} distinct hand marks")
        if self.require_intersection and not self.hands:
            raise ValueError("Mesh contact requires named hand marks")
        if (self.direction is None) != (self.angle_deg is None) or (
                self.direction is not None and hypot(*self.direction) < 1e-8):
            raise ValueError("Use a nonzero direction and an angular tolerance together")
        if self.state == "rest":
            if None in (self.floor_z, self.floor_tolerance, self.max_drift):
                raise ValueError("Rest needs a support plane, tolerance and allowed drift")
        elif any(v is not None for v in (self.floor_z, self.floor_tolerance, self.max_drift)):
            raise ValueError("Support constraints only apply to rest")
        if (self.state == "flight") != (self.min_travel is not None):
            raise ValueError("Only flight requires min_travel")
        return self


class Track(Spec):
    prop: str = Field(min_length=1)
    candidates: list[str] = Field(min_length=1)
    grip_tolerance: float = Field(gt=0)
    max_step: float = Field(gt=0)
    phases: list[Phase] = Field(min_length=1)

    @model_validator(mode="after")
    def transitions(self):
        if len(set(self.candidates)) != len(self.candidates):
            raise ValueError("Repeated candidate")
        for i, phase in enumerate(self.phases):
            if not set(phase.hands) <= set(self.candidates):
                raise ValueError("Undeclared hand")
            prev = self.phases[i-1] if i else None
            if prev and prev.stop != phase.start:
                raise ValueError(f"{self.prop} has a gap or overlap at F{phase.start}")
            if prev and prev.state == phase.state == "held" and prev.hands != phase.hands:
                raise ValueError(f"Owner changed at F{phase.start} without handoff, flight or rest")
            if prev and (prev.state == "touch") != (phase.state == "touch"):
                raise ValueError("A momentary touch cannot bridge a change of owner")
            if phase.state == "handoff":
                if not prev or i + 1 == len(self.phases):
                    raise ValueError("A handoff needs both endpoints")
                nxt = self.phases[i+1]
                if prev.state != "held" or nxt.state != "held" or phase.hands != prev.hands + nxt.hands:
                    raise ValueError("A handoff needs the previous and next owner in order")
        return self


class Plan(Spec):
    version: Literal[1]
    scene: str = Field(min_length=1)
    fps: float = Field(gt=0)
    frames: int = Field(gt=0, strict=True)
    marks: dict[str, Mark] = Field(min_length=1)
    tracks: list[Track] = Field(min_length=1)

    @model_validator(mode="after")
    def bindings(self):
        if Path(self.scene).name != self.scene or not self.scene.endswith(".blend"):
            raise ValueError("Expected a local .blend file name")
        props = [track.prop for track in self.tracks]
        if len(set(props)) != len(props) or len({self.marks[p].object for p in props if p in self.marks}) != len(props):
            raise ValueError("Use one continuous track per declared prop")
        held = {}
        for track in self.tracks:
            keys = [track.prop, *track.candidates]
            if not set(keys) <= self.marks.keys() or any(not k.strip() for k in keys):
                raise ValueError("Missing mark binding")
            if len({self.marks[k].object for k in keys}) != len(keys):
                raise ValueError("Grip and hand marks need independent objects")
            if track.phases[-1].stop > self.frames:
                raise ValueError("Track exceeds scene length")
            for phase in track.phases:
                if phase.require_intersection and not all(self.marks[k].mesh for k in (track.prop, *phase.hands)):
                    raise ValueError("Specify both witness meshes for an intersection check")
                for name in phase.hands:
                    hand = self.marks[name].object
                    for start, end in held.get(hand, []):
                        if phase.start < end and phase.stop > start:
                            raise ValueError(f"{hand} assigned to two props simultaneously")
                    held.setdefault(hand, []).append((phase.start, phase.stop))
        return self

    def check_board(self, board):
        if not isclose(float(board["fps"]), self.fps, abs_tol=1e-6):
            raise ValueError("Different board and scene fps")
        if "duration" in board and not isclose(board["duration"] * self.fps, self.frames, abs_tol=1e-4):
            raise ValueError("Different board and scene duration")
        if board.get("frames", self.frames) != self.frames:
            raise ValueError("Different board frame count")
        shots = board["shots"]
        ids = [str(s.get("id", i)) for i, s in enumerate(shots, 1)]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Expected distinct shot ids")
        starts = [round(s["start"]*self.fps) for s in shots] + [self.frames]
        if starts[0] != 0 or starts != sorted(set(starts)):
            raise ValueError("Shot clock must start at zero and increase")
        windows = {}
        for i, (shot, key) in enumerate(zip(shots, ids)):
            end = round(shot["end"]*self.fps) if "end" in shot else starts[i+1]
            if not starts[i] < end <= starts[i+1]:
                raise ValueError("Invalid shot end")
            windows[key] = (starts[i], end)
        for track in self.tracks:
            for phase in track.phases:
                a, b = windows.get(phase.shot, (0, 0))
                if not a <= phase.start < phase.stop <= b:
                    raise ValueError(f"F{phase.start}–{phase.stop} outside shot {phase.shot}")
        return windows

    def request(self):
        indices = sorted({n for t in self.tracks for p in t.phases for n in range(p.start, p.stop)})
        contacts = [dict(prop=t.prop, hand=hand, start=p.start, stop=p.stop)
                    for t in self.tracks for p in t.phases if p.require_intersection for hand in p.hands]
        return dict(fps=self.fps, frames=self.frames, indices=indices, contacts=contacts,
                    marks={k: v.model_dump(mode="json") for k, v in self.marks.items()})
