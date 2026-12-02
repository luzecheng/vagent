"""Tests for P1 (Three.js parallel ROI compositing) and P2 (Manim repair __future__ fix + episode scaffold)."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import cairo
import numpy as np
import pytest

from robotfilm.three_actor import Three3DActor, compute_cache_key, compute_stage_roi
from vagent.episode.check import check_folder
from vagent.episode.scaffold import estimate_duration_zh, scaffold_episode
from vagent.repair import FailureContext, deterministic_manim_repair


def test_compute_stage_roi_for_portrait_stage_and_skips_closeup_or_landscape(monkeypatch):
    monkeypatch.delenv("VAGENT_THREE3D_ROI", raising=False)
    stage_plan = {
        "default_framing": "stage",
        "ground_y_ratio": 0.71,
        "shots": [{"id": 1, "framing": "stage"}, {"id": 2, "framing": "stage"}],
    }
    roi = compute_stage_roi(stage_plan, 1080, 1920)
    assert roi is not None
    assert roi["x"] == 0
    assert roi["w"] == 1080
    assert 600 <= roi["y"] <= 900
    assert 650 <= roi["h"] <= 960
    assert roi["full_w"] == 1080 and roi["full_h"] == 1920

    # Closeup shot disables ROI clipping so full frame is captured
    close_plan = {**stage_plan, "shots": [{"id": 1, "framing": "stage"}, {"id": 2, "framing": "closeup"}]}
    assert compute_stage_roi(close_plan, 1080, 1920) is None

    # Landscape disables ROI clipping
    assert compute_stage_roi(stage_plan, 1920, 1080) is None

    # Cache keys stay distinct between ROI and full-frame
    assert compute_cache_key(stage_plan, 1080, 1920, 30) != compute_cache_key(stage_plan, 1080, 1920, 30, roi=roi)

    # Env opt-out works
    monkeypatch.setenv("VAGENT_THREE3D_ROI", "0")
    assert compute_stage_roi(stage_plan, 1080, 1920) is None


def test_three3d_actor_composites_roi_surface_at_exact_coordinates_and_preview_scale(tmp_path: Path):
    roi = {"x": 0, "y": 40, "w": 64, "h": 40, "full_w": 64, "full_h": 120}
    frames_dir = tmp_path / "frames"
    frames_dir.mkdir()
    (tmp_path / "render_meta.json").write_text(json.dumps({"roi": roi}), encoding="utf-8")

    # Paint a bright cyan band at local y=10..20 inside the 64x40 ROI (global y=50..60)
    src = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 40)
    sc = cairo.Context(src)
    sc.set_source_rgba(0.2, 0.9, 1.0, 1.0)
    sc.rectangle(16, 10, 32, 10)
    sc.fill()
    src.write_to_png(str(frames_dir / "frame_00000.png"))

    actor = Three3DActor(frames_dir, fps=30, width=64, height=120)
    assert actor.roi == roi

    # 1. Full resolution draw: cyan lands at global y=50..60, sky at y=15 stays transparent
    dst = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 120)
    dc = cairo.Context(dst)
    assert actor.draw(dc, 0.0, W=64, H=120) is True
    buf = np.frombuffer(dst.get_data(), dtype=np.uint8).reshape((120, 64, 4))
    assert buf[15, 32, 3] == 0      # above ROI -> untouched
    assert buf[55, 32, 3] == 255    # inside ROI painted band -> opaque
    assert buf[95, 32, 3] == 0      # below ROI -> untouched

    # 2. Half-resolution preview draw (32x60): cyan lands at y=25..30
    dst_half = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 60)
    dh = cairo.Context(dst_half)
    assert actor.draw(dh, 0.0, W=32, H=60) is True
    buf_h = np.frombuffer(dst_half.get_data(), dtype=np.uint8).reshape((60, 32, 4))
    assert buf_h[8, 16, 3] == 0
    assert buf_h[27, 16, 3] == 255
    assert buf_h[48, 16, 3] == 0


def test_deterministic_manim_repair_places_imports_after_future_and_docstring(tmp_path: Path):
    script = tmp_path / "manim_sky_zh.py"
    script.write_text(
        '"""Bespoke sky stage."""\n'
        "from __future__ import annotations\n"
        "\n"
        "from manim import *\n"
        "\n"
        "class SkyDemo(Scene):\n"
        "    def construct(self):\n"
        "        self.play(FadeIn(Text('hi'), shift=[0, 0.2, 0]))\n",
        encoding="utf-8",
    )
    ctx = FailureContext(
        tool_name="manim",
        error_kind="runtime",
        error_message="ValueError: operands could not be broadcast together with shapes (3,) (0,)",
        stderr_tail="shift_vector broadcast together with shapes",
        script_path=script,
    )
    outcome = deterministic_manim_repair(ctx)
    assert outcome.applied is True
    fixed = script.read_text(encoding="utf-8")
    ast.parse(fixed)  # MUST be valid Python (no `from __future__` SyntaxError!)
    assert fixed.index("from __future__ import annotations") < fixed.index("import numpy as np")
    assert "shift=np.array([0, 0.2, 0])" in fixed


def test_deterministic_manim_repair_fixes_missing_color_and_go_rate_func(tmp_path: Path):
    script = tmp_path / "manim_sky_en.py"
    script.write_text(
        "from __future__ import annotations\n"
        "from manim import *\n"
        "class Demo(Scene):\n"
        "    def construct(self):\n"
        "        dot = Dot(color=C_BLUE)\n"
        "        self.go(FadeIn(dot), run_time=1.0, rate_func=linear)\n",
        encoding="utf-8",
    )
    ctx1 = FailureContext(
        tool_name="manim",
        error_kind="runtime",
        error_message="NameError: name 'C_BLUE' is not defined",
        script_path=script,
    )
    res1 = deterministic_manim_repair(ctx1)
    assert res1.applied is True
    src1 = script.read_text(encoding="utf-8")
    ast.parse(src1)
    assert src1.index("from __future__ import annotations") < src1.index('C_BLUE = "#58C8FF"')

    ctx2 = FailureContext(
        tool_name="manim",
        error_kind="runtime",
        error_message="TypeError: SkyStageScene.go() got an unexpected keyword argument 'rate_func'",
        script_path=script,
    )
    res2 = deterministic_manim_repair(ctx2)
    assert res2.applied is True
    src2 = script.read_text(encoding="utf-8")
    ast.parse(src2)
    assert "rate_func=" not in src2


def test_episode_scaffold_produces_zero_error_pre_tts_storyboard_and_beats(tmp_path: Path):
    raw_script = """# 不要排场，要实用

**当你不再需要通过消费证明自己，就会发现，很多真实需求的满足成本，其实比想象中低得多。**

比如，一辆20万元的汽车，已经能够满足你的出行需求，但为了显得更有身份，你可能愿意花50万元买一辆车。

多花的30万元，究竟是在改善自己的生活，还是在改善别人对自己生活的看法？

不要排场，要实用，做一个实用主义者。
"""
    ep_dir = tmp_path / "2026-12-02_实用主义"
    res = scaffold_episode(raw_script, ep_dir, actor="three3d")
    assert res["title"] == "不要排场，要实用"
    assert res["check_ok"] is True
    assert res["check_errors"] == 0
    assert res["shots"] >= 4
    assert (ep_dir / "storyboard.json").is_file()
    assert (ep_dir / "robot2/beats.py").is_file()
    assert 'ACTOR = "three3d"' in (ep_dir / "robot2/beats.py").read_text(encoding="utf-8")

    # Verify check_folder independently confirms 0 errors (no SCRIPT002, no SVG001!)
    rep = check_folder(ep_dir, phase="pre-tts", strict=True)
    assert rep.ok is True
    assert rep.errors == 0

    # Verify duration estimator flags >90s scripts as long
    long_script = "这是一句用来测试短视频时长提醒的示例口播句子，我们要看看超长文稿是否会被及时标记。\n" * 16
    est = estimate_duration_zh(long_script)
    assert est["pacing"] == "long"
    assert est["estimated_s"] > 90.0


def test_cli_episode_scaffold_command(tmp_path: Path):
    from vagent.cli import main

    src = tmp_path / "draft.md"
    src.write_text("# 复利思维\n\n每天进步一点点，长期积累会带来惊人变化。\n\n你准备好开始了吗？\n", encoding="utf-8")
    out = tmp_path / "ep_out"
    rc = main(["episode", "scaffold", str(src), "--out", str(out), "--json"])
    assert rc == 0
    assert (out / "storyboard.json").is_file()
    assert (out / "robot2/beats.py").is_file()
