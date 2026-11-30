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
        patched = "from manim import *\n" + patched
        notes.append("injected missing `from manim import *`")

    # 2. Missing `numpy` alias (`np`) when NameError mentions 'np'
    if re.search(r"NameError.*'np'", err_blob) and "import numpy as np" not in patched:
        patched = "import numpy as np\n" + patched
        notes.append("injected missing `import numpy as np`")

    # 3. Missing `robotfilm.manim_kit` import when kit symbols are referenced
    if re.search(r"NameError.*'(?:SkyStageScene|header_pill|footer_pill|build_[a-z_]+)'", err_blob):
        if "from robotfilm.manim_kit import" not in patched:
            patched = "from robotfilm.manim_kit import *\n" + patched
            notes.append("injected missing `from robotfilm.manim_kit import *`")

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
                patched = "import numpy as np\n" + patched
            notes.append("converted Python list `shift=[...]` to `np.array([...])`")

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
