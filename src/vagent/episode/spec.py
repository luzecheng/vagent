"""The input contract for one episode: storyboard.json and robot2/beats.py.

These models are a checklist, not a second source of truth: the files the user
edits stay storyboard.json and beats.py.  ``extra="allow"`` keeps scene-specific
and future fields; the fields the renderer actually reads are enforced.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

SPEC_VERSION = 1


class Shot(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: StrictInt
    narration: str
    scene: str
    act: str = ""
    speaker: str = ""
    narration_en: str = ""
    quote: str = ""
    quote_en: str = ""
    highlight: list[str] = Field(default_factory=list)
    highlight_en: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    visual: str = ""
    hold: float = 0.0


class Storyboard(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str = ""
    script: str = ""
    format: str = ""
    cast: dict[str, Any] = Field(default_factory=dict)
    scenery: bool = False
    shots: list[Shot] = Field(min_length=1)


class Beat(BaseModel):
    """One shot's robot direction.  ``pose`` stays ``Any``: beats may pass a named
    pose, a pose dict, or a callable.  The checker validates the named form."""

    model_config = ConfigDict(extra="allow")

    walk: float = 0.0
    leave: float = 0.0
    enter: bool = False
    still_open: bool = False
    pose: Any = None
    actions: list[dict[str, Any]] = Field(default_factory=list)
    stations: list[Any] = Field(default_factory=list)


class Beats(BaseModel):
    model_config = ConfigDict(extra="allow")

    props: list[str]
    beats: dict[int, Beat]
    flags: dict[str, Any] = Field(default_factory=dict)


_TYPE_ZH = {
    "missing": "缺少字段",
    "string_type": "必须是字符串",
    "int_type": "必须是整数",
    "int_parsing": "必须是整数",
    "float_type": "必须是数字",
    "float_parsing": "必须是数字",
    "bool_type": "必须是 true/false",
    "list_type": "必须是列表",
    "dict_type": "必须是对象",
    "model_attributes_type": "必须是对象",
    "too_short": "至少要有 1 项",
}


def _describe(exc: ValidationError) -> str:
    rows = []
    for err in exc.errors()[:8]:
        loc = ".".join(str(x) for x in err["loc"]) or "顶层"
        text = _TYPE_ZH.get(err["type"])
        rows.append(f"{loc}：{text}" if text else f"{loc}：格式不对")
    return "；".join(rows)


def load_storyboard(path: Path) -> Storyboard:
    """Read and validate one storyboard.json; every failure is a Chinese ValueError."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"{path.name} 读不了：{exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path.name} 不是合法 JSON：第 {exc.lineno} 行第 {exc.colno} 列，{exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} 的顶层必须是一个对象")
    try:
        return Storyboard.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"{path.name} 字段不对：{_describe(exc)}") from exc
