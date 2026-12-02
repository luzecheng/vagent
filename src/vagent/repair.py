"""Bounded surgical code-repair helpers for programmatic Manim sky scripts.

When a bespoke Manim script fails to compile or render (or overflows safe panel
bounds), blindly re-running the exact same source code will fail identically.
This module provides:
1. ``FailureContext``: structured error payload (error_kind, stderr_tail, script_path).
2. ``deterministic_manim_repair``: fast offline fixes for recurring Manim pitfalls
   (missing imports, bare ``.align_to()`` vertical drift, missing ``configure_sky_stage``).
3. ``llm_surgical_repair``: optional bounded LLM code patch via ``vagent.llm.client.structured``
   that validates syntax with ``ast.parse`` before writing, preventing broken patches.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
import re

from pydantic import BaseModel, Field


@dataclass
class FailureContext:
    tool_name: str
    error_kind: str
    error_message: str
    stderr_tail: str = ""
    script_path: Path | None = None
    attempt: int = 1


class SurgicalPatch(BaseModel):
    root_cause: str = Field(min_length=5, max_length=400)
    changes_summary: str = Field(min_length=5, max_length=400)
    fixed_source: str = Field(min_length=20)


class RepairOutcome(BaseModel):
    applied: bool
    method: str
    summary: str


def _is_valid_python(source: str) -> tuple[bool, str]:
    try:
        ast.parse(source)
        return True, ""
    except SyntaxError as exc:
        return False, f"SyntaxError line {exc.lineno}: {exc.msg}"


def _insert_import(source: str, stmt: str) -> str:
    """Insert an import/top-level statement after any shebang, module docstring, and `from __future__` imports."""
    stmt = stmt.rstrip("\n")
    lines = source.splitlines(keepends=True)
    insert_at = 0

    try:
        tree = ast.parse(source)
        body = tree.body
        idx = 0
        # Skip leading module docstring
        if (
            idx < len(body)
            and isinstance(body[idx], ast.Expr)
            and isinstance(body[idx].value, ast.Constant)
            and isinstance(body[idx].value.value, str)
        ):
            insert_at = max(insert_at, int(body[idx].end_lineno or body[idx].lineno))
            idx += 1
        # Skip all `from __future__ import ...` statements
        while (
            idx < len(body)
            and isinstance(body[idx], ast.ImportFrom)
            and body[idx].module == "__future__"
        ):
            insert_at = max(insert_at, int(body[idx].end_lineno or body[idx].lineno))
            idx += 1
    except SyntaxError:
        # Fallback line scan if the original script already has a syntax issue
        for i, line in enumerate(lines):
            s = line.strip()
            if i == 0 and s.startswith("#!"):
                insert_at = i + 1
            elif i <= 1 and re.match(r"^#.*coding[:=]\s*[-\w.]+", s):
                insert_at = i + 1
            elif s.startswith("from __future__ import"):
                insert_at = i + 1

    # Also respect shebang / encoding cookie when there is no docstring or __future__
    if insert_at == 0:
        for i in range(min(2, len(lines))):
            s = lines[i].strip()
            if (i == 0 and s.startswith("#!")) or re.match(r"^#.*coding[:=]\s*[-\w.]+", s):
                insert_at = i + 1

    before = "".join(lines[:insert_at])
    after = "".join(lines[insert_at:])
    if before and not before.endswith("\n"):
        before += "\n"
    return f"{before}{stmt}\n{after}"


def deterministic_manim_repair(ctx: FailureContext) -> RepairOutcome:
    """Apply safe, deterministic surgical fixes to a failing Manim script offline."""
    path = ctx.script_path
    if not path or not path.is_file():
        return RepairOutcome(applied=False, method="deterministic", summary="script file unavailable")

    original = path.read_text(encoding="utf-8")
    patched = original
    notes: list[str] = []
    err_blob = f"{ctx.error_message}\n{ctx.stderr_tail}"

    # 1. Missing `from manim import *` when a Manim symbol triggers NameError
    if "NameError" in err_blob and "from manim import" not in patched:
        patched = _insert_import(patched, "from manim import *")
        notes.append("injected missing `from manim import *`")

    # 2. Missing `numpy` alias (`np`) when NameError mentions 'np'
    if re.search(r"NameError.*'np'", err_blob) and "import numpy as np" not in patched:
        patched = _insert_import(patched, "import numpy as np")
        notes.append("injected missing `import numpy as np`")

    # 3. Missing `robotfilm.manim_kit` import when kit symbols are referenced
    if re.search(r"NameError.*'(?:SkyStageScene|header_pill|footer_pill|build_[a-z_]+)'", err_blob):
        if "from robotfilm.manim_kit import" not in patched:
            patched = _insert_import(patched, "from robotfilm.manim_kit import *")
            notes.append("injected missing `from robotfilm.manim_kit import *`")

    # 3b. Missing color aliases `C_BLUE` / `C_CYAN` not defined in manim_kit
    for color_name, color_hex in (("C_BLUE", "#58C8FF"), ("C_CYAN", "#58C8FF")):
        if re.search(rf"NameError.*'{color_name}'", err_blob) and not re.search(rf"^\s*{color_name}\s*=", patched, re.M):
            patched = _insert_import(patched, f'{color_name} = "{color_hex}"')
            notes.append(f"defined missing color alias `{color_name}`")

    # 4. Layout overflow fix: clamp oversized font_size constants (>34) in Text()/txt()
    if ctx.error_kind == "layout_overflow":
        def _shrink_font(m: re.Match) -> str:
            val = int(m.group(1))
            return f"font_size={max(16, int(val * 0.85))}"
        shrunk = re.sub(r"font_size\s*=\s*(\d+)", _shrink_font, patched)
        if shrunk != patched:
            patched = shrunk
            notes.append("scaled down font_size by 15% to resolve layout overflow")

    # 5. Manim FadeIn/FadeOut shift=[x, y, z] list bug (`list * -1 == []` -> broadcast ValueError)
    if ("shift_vector" in err_blob or "broadcast together with shapes" in err_blob) and re.search(r"shift\s*=\s*\[", patched):
        fixed_shift = re.sub(r"shift\s*=\s*(\[[^\]\n]+\])", r"shift=np.array(\1)", patched)
        if fixed_shift != patched:
            patched = fixed_shift
            if "import numpy as np" not in patched:
                patched = _insert_import(patched, "import numpy as np")
            notes.append("converted Python list `shift=[...]` to `np.array([...])`")

    # 6. `SkyStageScene.go(..., rate_func=...)` TypeError (rate_func belongs on individual .animate(...) calls)
    if "unexpected keyword argument 'rate_func'" in err_blob and re.search(r"\.go\([^\n]*rate_func\s*=", patched):
        fixed_go = re.sub(r"(\.go\([^\n]*?),\s*rate_func\s*=\s*[^,)\n]+", r"\1", patched)
        if fixed_go != patched:
            patched = fixed_go
            notes.append("removed unsupported `rate_func=` kwarg from `SkyStageScene.go()`")

    if patched == original:
        return RepairOutcome(applied=False, method="deterministic", summary="no deterministic fix matched error")

    ok, syn_err = _is_valid_python(patched)
    if not ok:
        return RepairOutcome(applied=False, method="deterministic", summary=f"candidate patch invalid: {syn_err}")

    path.write_text(patched, encoding="utf-8")
    return RepairOutcome(applied=True, method="deterministic", summary="; ".join(notes))


def llm_surgical_repair(ctx: FailureContext, config: dict) -> RepairOutcome:
    """Use Vagent's structured local CLI LLM to apply a minimal targeted fix to a failing script."""
    path = ctx.script_path
    if not path or not path.is_file():
        return RepairOutcome(applied=False, method="llm_surgical", summary="script file unavailable")

    from .llm.client import LLMError, structured

    original = path.read_text(encoding="utf-8")
    system = (
        "You are a surgical Manim code repair engineer for Vagent. "
        "Fix ONLY the concrete error shown in the traceback or layout report. "
        "Keep the exact scene class name, timeline sync timestamps, 1000x600 transparent stage bounds "
        "(x in [-4.5, 4.5], y in [-2.4, 2.4]), and narrative structure intact. "
        "Return complete, syntactically valid Python code in fixed_source."
    )
    user = (
        f"Tool: {ctx.tool_name}\n"
        f"Error kind: {ctx.error_kind}\n"
        f"Error message: {ctx.error_message}\n"
        f"Stderr tail:\n{ctx.stderr_tail[-1800:]}\n\n"
        f"Current Python source ({path.name}):\n```python\n{original}\n```"
    )

    def _validate(patch: SurgicalPatch) -> list[str]:
        ok, err = _is_valid_python(patch.fixed_source)
        return [] if ok else [f"fixed_source is not valid Python: {err}"]

    try:
        patch = structured(SurgicalPatch, system, user, config, validate=_validate)
    except LLMError as exc:
        return RepairOutcome(applied=False, method="llm_surgical", summary=f"LLM repair unavailable: {exc}")

    if patch.fixed_source.strip() == original.strip():
        return RepairOutcome(applied=False, method="llm_surgical", summary="LLM returned unchanged source")

    backup = path.with_suffix(path.suffix + f".bak_attempt{ctx.attempt}")
    if not backup.exists():
        backup.write_text(original, encoding="utf-8")
    path.write_text(patch.fixed_source, encoding="utf-8")
    return RepairOutcome(
        applied=True,
        method="llm_surgical",
        summary=f"{patch.root_cause} -> {patch.changes_summary}",
    )
