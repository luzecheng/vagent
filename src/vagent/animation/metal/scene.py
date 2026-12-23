"""Data-only Metal direction, evaluated at zero-based frames on each shot's timeline."""
from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FORMAT = "vagent.metal/1"
Scalar = Annotated[float, Field(ge=-1e7, le=1e7)]
Positive = Annotated[float, Field(ge=0, le=1e7)]
Unit = Annotated[float, Field(ge=0, le=1)]
Vector = Annotated[list[Scalar], Field(min_length=3, max_length=3)]
Dimension = Annotated[int, Field(ge=128, le=4096, multiple_of=4)]


class _Spec(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class _Track(_Spec):
    keyframes: list[dict] = []

    @model_validator(mode="after")
    def _check_keys(self):
        if not self.keyframes:
            return self
        base = self.model_dump(exclude={"keyframes", "repeat"})
        last = -1
        for key in self.keyframes:
            at = key.get("frame")
            if type(at) is not int or at <= last:
                raise ValueError("keyframes.frame must increase from zero or later")
            last = at
            if key.get("ease", "linear") not in ("linear", "smooth", "hold"):
                raise ValueError("ease must be linear, smooth or hold")
            fields = key.keys() - {"frame", "ease"}
            if not fields or not fields <= base.keys() - {"kind"}:
                raise ValueError(f"invalid keyframe fields at frame {at}")
            # Validate changed fields with exactly the same constraints as static values.
            values = type(self).model_validate({**base, **{k: key[k] for k in fields}})
            for k in fields:
                key[k] = getattr(values, k)
                base[k] = key[k]
        return self


class _Camera(_Track):
    eye: Vector = [0, 1, 6]
    target: Vector = [0, 1, 0]
    width: float = Field(default=6, gt=1e-6, le=1e7)
    tilt: Scalar = 0
    dof: Positive = .1


class _Light(_Track):
    warmth: Unit = .5
    fog: Positive = .03
    sky: Positive = .6
    exposure: Positive = .75
    key: Vector = [-.4, .8, .6]
    lamp: Vector = [0, 2, 0]
    power: Positive = .3


class _Repeat(_Spec):
    count: int = Field(default=1, ge=1, le=4096)
    step: Vector = [0, 0, 0]
    turn: Vector = [0, 0, 0]
    delay: int = Field(default=0, ge=0, le=999999)
    radius: Positive = 0
    phase: Scalar = 0
    spin: Scalar = 0


class _Object(_Track):
    kind: Literal["box", "glass", "sphere", "cylinder", "ground", "flare", "shadow"]
    position: Vector = [0, 0, 0]
    rotation: Vector = [0, 0, 0]
    size: list[Positive] = Field(default=[1, 1, 1], min_length=3, max_length=3)
    color: str = Field(default="#ffbb33", pattern=r"^#[a-fA-F0-9]{6}$")
    metallic: Unit = .5
    emission: Positive = .1
    opacity: Unit = 1
    repeat: _Repeat = Field(default_factory=_Repeat)


class _Shot(_Spec):
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    frames: int = Field(ge=1, le=1000000)
    text: str = ""
    camera: _Camera = Field(default_factory=_Camera)
    light: _Light = Field(default_factory=_Light)
    objects: list[_Object] = Field(min_length=1, max_length=4096)

    @model_validator(mode="after")
    def _check_tracks(self):
        if sum(o.repeat.count for o in self.objects) > 4096:
            raise ValueError("too many instances in this shot")
        for track in (self.camera, self.light, *self.objects):
            if track.keyframes and track.keyframes[-1]["frame"] >= self.frames:
                raise ValueError("keyframe outside the shot")
        return self


class _Board(_Spec):
    format: Literal["vagent.metal/1"]
    engine: Literal["metal"] = "metal"
    title: str = Field(min_length=1, max_length=120)
    lang: Literal["en", "zh"] = "zh"
    width: Dimension = 1280
    height: Dimension = 720
    fps: int = 30
    shots: list[_Shot] = Field(min_length=1)


def validate(board: dict) -> dict:
    """Return plain JSON, with defaults filled in, or raise ValueError."""
    spec = _Board.model_validate(board)
    if spec.fps not in (24, 25, 30, 48, 50, 60):
        raise ValueError("unsupported Metal frame rate")
    if len({s.id for s in spec.shots}) != len(spec.shots):
        raise ValueError("shot ids must be unique")
    if sum(s.frames for s in spec.shots) > 1000000:
        raise ValueError("the renderer supports up to 1,000,000 frames")
    result = spec.model_dump(mode="json")
    for shot in result["shots"]:
        _lighting_and_camera(shot, 0)
    return result


def plan(board: dict) -> dict:
    count = sum(shot["frames"] for shot in board["shots"])
    return {"frames": count, "samples": list(range(count)),
            "profile": {k: board[k] for k in ("width", "height", "fps")}}


def _mix(a, b, t):
    if isinstance(a, list):
        return [x + (y - x) * t for x, y in zip(a, b)]
    if isinstance(a, str):  # Only #RRGGBB is animatable.
        rgb = [int(_mix(int(a[i:i+2], 16), int(b[i:i+2], 16), t) + .5) for i in (1, 3, 5)]
        return "#" + bytes(rgb).hex()
    return a + (b - a) * t


def _sample(track, n):
    """Interpolate each keyed channel independently. Ease belongs to the incoming key."""
    values = {k: v for k, v in track.items() if k not in ("keyframes", "repeat")}
    start, done = {}, set()
    for key in track["keyframes"]:
        end = key["frame"]
        for k, value in key.items():
            if k in ("frame", "ease") or k in done:
                continue
            if end <= n:
                values[k], start[k] = value, end
                continue
            begin = start.get(k, 0)
            t = (n - begin) / (end - begin)
            if key.get("ease") == "smooth":
                t = t * t * (3 - 2 * t)
            if key.get("ease") != "hold":
                values[k] = _mix(values[k], value, t)
            done.add(k)
    return values


def _lighting_and_camera(shot, n):
    camera, light = _sample(shot["camera"], n), _sample(shot["light"], n)
    if math.dist(camera["eye"], camera["target"]) <= 1e-6 or math.hypot(*light["key"]) <= 1e-6:
        raise ValueError(f"degenerate camera or light direction in {shot['id']} at frame {n}")
    return camera, light


def _instances(track, n, fps):
    repeat = track["repeat"]
    for i in range(repeat["count"]):
        local = max(0, n - i * repeat["delay"])
        obj = _sample(track, local)
        angle = repeat["phase"] + math.tau * i / repeat["count"] + repeat["spin"] * local / fps
        orbit = (math.cos(angle) * repeat["radius"], 0, math.sin(angle) * repeat["radius"])
        obj["position"] = [p + i * s + r for p, s, r in zip(obj["position"], repeat["step"], orbit)]
        obj["rotation"] = [a + i * b for a, b in zip(obj["rotation"], repeat["turn"])]
        if max(abs(x) for x in obj["position"] + obj["rotation"]) > 1e7:
            raise ValueError("instance transform outside Metal coordinate range")
        yield obj


def frame(board: dict, n: int, *, preview=False) -> dict:
    """Evaluate one frame in a validated board. Preview changes only the pixel dimensions."""
    if type(n) is not int or n < 0:
        raise ValueError("expected a nonnegative frame index")
    local = n
    for shot in board["shots"]:
        if local < shot["frames"]:
            camera, light = _lighting_and_camera(shot, local)
            scale = 2 if preview else 1
            return dict(width=board["width"] // scale, height=board["height"] // scale,
                        fps=board["fps"], frame=n, camera=camera, light=light,
                        objects=[item for obj in shot["objects"] for item in _instances(obj, local, board["fps"])])
        local -= shot["frames"]
    raise ValueError("frame outside the timeline")
