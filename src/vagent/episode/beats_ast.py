"""Read robot2/beats.py as data, without executing it.

The episode's beats file is Python: it may define helpers, lambdas and ``fx``
callables.  This module reads module-level assignments and evaluates only the
literal container forms the beats format uses (lists, dicts, tuples, sets,
``dict(...)`` calls and negative numbers).  Anything else becomes ``DYNAMIC``
and is reported as unverifiable.  The file is never imported or executed.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class _DynamicType:
    def __repr__(self) -> str:
        return "<dynamic>"


DYNAMIC = _DynamicType()


@dataclass
class ParsedBeats:
    path: Path
    props: list[Any] | None = None
    beats: dict[Any, Any] = field(default_factory=dict)
    flags: dict[str, Any] = field(default_factory=dict)
    dynamic: list[str] = field(default_factory=list)
    error: str | None = None
    props_dynamic: bool = False
    beats_dynamic: bool = False
    beat_key_error: str | None = None


FLAG_NAMES = ("SOLID_PROPS", "MACHINE", "SVG_DIAGRAMS", "SUBTITLE_PANEL",
              "SKY_WORDS", "QUOTES", "COVER_TITLE", "SVG_PROPS", "PROP_ROLES",
              "ACTOR", "THREE3D_FULL_STAGE", "CYCLES_LAKESIDE", "MANIM_SKY_FRAMELESS",
              "REAL_PIP", "FAST_HOOK",
              "ACTORS", "PRIMARY_ACTOR", "MANIM_AUTO", "MANIM_SKY_AUTO",
              "MANIM_SKY_OVERLAY", "MANIM_DIAGRAM_FPS", "BILINGUAL_SUBTITLES",
              "STEADY_CAMERA")


def require_active_actor(actor: Any) -> None:
    """Recognize retired stages without importing their renderer or rewriting a saved project."""
    if isinstance(actor, str) and actor.strip().lower() == "musetalk_pip":
        raise ValueError("旧版 musetalk_pip 已移除。请使用 --actor real_pip 新建工程，中文全程同步口型，英文无头像。")


def parse(path: Path) -> ParsedBeats:
    """Parse one beats.py.  Never raises for a bad file: ``error`` carries the reason."""
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return ParsedBeats(path=path, error=f"{path} 读不了：{exc}")
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        return ParsedBeats(path=path, error=f"{path.name} 语法错误：第 {exc.lineno} 行，{exc.msg}")

    out = ParsedBeats(path=path)
    for node in tree.body:
        if _mutates_beats(node):
            out.beats = {}
            out.beats_dynamic = True
            out.beat_key_error = None
            out.dynamic.append("BEATS 在 update / 下标赋值 / 循环或条件里被修改，无法静态检查")
            continue
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = [node.target.id]
            value = node.value
        else:
            continue
        if value is None:
            continue
        for name in names:
            _take(out, name, value)
    return out


def _mutates_beats(node: ast.AST) -> bool:
    """True when this module-level statement can change BEATS after it is assigned."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute):
            owner = child.func.value
            if (isinstance(owner, ast.Name) and owner.id == "BEATS") or (
                    isinstance(owner, ast.Subscript) and isinstance(owner.value, ast.Name)
                    and owner.value.id == "BEATS"):
                return True
        targets = []
        if isinstance(child, ast.Assign):
            targets = child.targets
        elif isinstance(child, (ast.AnnAssign, ast.AugAssign)):
            targets = [child.target]
        elif isinstance(child, ast.Delete):
            targets = child.targets
        for target in targets:
            if (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
                    and target.value.id == "BEATS"):
                return True
            if (isinstance(target, ast.Name) and target.id == "BEATS"
                    and not isinstance(node, (ast.Assign, ast.AnnAssign))):
                return True
    return False


def _take(out: ParsedBeats, name: str, node: ast.AST) -> None:
    value, shape_ok = _literal(node)
    if name == "PROPS":
        if shape_ok and isinstance(value, list) and not _contains_dynamic(value):
            out.props = value
            out.props_dynamic = False
        else:
            out.props = None
            out.props_dynamic = True
            out.dynamic.append("PROPS 用了动态写法，无法静态检查")
    elif name == "BEATS":
        if shape_ok and isinstance(value, dict):
            bad_keys = [key for key in value if type(key) is not int]
            if bad_keys:
                out.beats = {}
                out.beats_dynamic = True
                out.beat_key_error = f"BEATS 的键必须是整数；发现 {bad_keys!r}"
            else:
                out.beats = value
                out.beats_dynamic = False
                out.beat_key_error = None
        else:
            out.beats = {}
            out.beats_dynamic = True
            out.beat_key_error = None
            out.dynamic.append("BEATS 用了动态写法，无法静态检查")
    elif name in FLAG_NAMES:
        if shape_ok and not _contains_dynamic(value):
            out.flags[name] = value
        else:
            out.flags.pop(name, None)
            out.dynamic.append(f"{name} 用了动态写法，无法静态检查")


def _contains_dynamic(value: Any) -> bool:
    if value is DYNAMIC:
        return True
    if isinstance(value, dict):
        return any(_contains_dynamic(key) or _contains_dynamic(item) for key, item in value.items())
    if isinstance(value, (list, tuple, set)):
        return any(_contains_dynamic(item) for item in value)
    return False


def _literal(node: ast.AST) -> tuple[Any, bool]:
    """Return (value, shape_ok).  Dynamic leaves become DYNAMIC; containers keep their shape."""
    if isinstance(node, ast.Constant):
        return node.value, True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values = []
        for element in node.elts:
            value, _ = _literal(element)
            values.append(value)
        if isinstance(node, ast.List):
            return values, True
        if isinstance(node, ast.Tuple):
            return tuple(values), True
        return values, True          # a set literal is only used for membership (SVG_PROPS)
    if isinstance(node, ast.Dict):
        result: dict[Any, Any] = {}
        for key_node, value_node in zip(node.keys, node.values):
            if key_node is None:                      # {**other}
                return result, False
            key, key_ok = _literal(key_node)
            if not key_ok or key is DYNAMIC:
                return result, False
            value, _ = _literal(value_node)
            result[key] = value
        return result, True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value, ok = _literal(node.operand)
        if ok and isinstance(value, (int, float)) and not isinstance(value, bool):
            return (-value if isinstance(node.op, ast.USub) else value), True
        return DYNAMIC, False
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict":
        if node.args:                                  # dict([...]) form: not used by beats
            return DYNAMIC, False
        result: dict[str, Any] = {}
        for keyword in node.keywords:
            if keyword.arg is None:                    # dict(**other)
                return result, False
            value, _ = _literal(keyword.value)
            result[keyword.arg] = value
        return result, True
    return DYNAMIC, False
