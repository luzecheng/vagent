"""Tests for 4-Mode Director Layout (editorial / sky_stage / ted_closeup / holo_split) & 3D HoloPanel."""
from __future__ import annotations

import types
from pathlib import Path

from robotfilm.fast_compose import build_fast3d_ffmpeg_cmd, build_sky_enable_expr
from robotfilm.speech_driver import LAYOUT_MODES, build_speech_plan, normalize_layout_mode
from robotfilm.three_actor import ENGINE_DIR, engine_fingerprint


def test_normalize_layout_mode_aliases():
    assert set(LAYOUT_MODES) == {"editorial", "sky_stage", "ted_closeup", "holo_split"}
    assert normalize_layout_mode("mode_a") == "editorial"
    assert normalize_layout_mode("full-screen") == "editorial"
    assert normalize_layout_mode("mode_b") == "sky_stage"
    assert normalize_layout_mode("mode_c") == "ted_closeup"
    assert normalize_layout_mode("mode_d") == "holo_split"
    assert normalize_layout_mode("over_the_shoulder") == "holo_split"
    assert normalize_layout_mode("unknown") is None


def test_build_speech_plan_auto_assigns_all_four_layout_modes():
    tl = {
        "duration": 24.0,
        "cover": {"title": "比特币正在加速抗量子升级"},
        "shots": [
            {
                "id": 1,
                "start": 0.0,
                "end": 4.0,
                "act": "开场钩子",
                "narration": "九名比特币核心开发者罕见联手，但他们说现在根本没有攻击。",
                "highlight": ["罕见联手"],
            },
            {
                "id": 2,
                "start": 4.0,
                "end": 10.0,
                "act": "三大方向",
                "narration": "主要包括三个方面：第一，引入后量子数字签名。",
                "diagram_zh": {"kind": "triad_sort", "labels": ["新签名", "网络验证"]},
            },
            {
                "id": 3,
                "start": 10.0,
                "end": 17.0,
                "act": "冷静边界",
                "narration": "明年1月底的目标是完成提案草案，并不是完成主网升级。",
                "diagram_zh": {"kind": "comparison_split", "labels": ["提案草案", "非主网升级"]},
            },
            {
                "id": 4,
                "start": 17.0,
                "end": 24.0,
                "act": "灵魂金句",
                "narration": "一个系统的长期安全，取决于当外部威胁变化时能否及时完成自我升级。",
                "quote": "长期安全取决于能否及时完成自我升级。",
            },
        ],
    }
    beats = types.SimpleNamespace(
        THREE3D_LAYOUT_MODES=True,
        BEATS={
            1: {"pose": "stand", "mood": "tension"},
            2: {"pose": "explain", "mood": "clarity"},
            3: {"pose": "compare", "mood": "warm"},
            4: {"pose": "heart", "mood": "warm"},
        },
    )

    plan = build_speech_plan(None, tl, beats, fps=30, has_sky_overlay=True, fast_hook=True)
    assert plan["multi_layout_enabled"] is True
    modes = [s["layout_mode"] for s in plan["shots"]]
    assert modes == ["editorial", "sky_stage", "holo_split", "ted_closeup"]

    # Mode A has editorial card
    assert plan["shots"][0]["editorial_card"]["headline"] == "比特币正在加速抗量子升级"
    # Mode D has structured holo_card with compare labels
    holo = plan["shots"][2]["holo_card"]
    assert holo["kind"] == "compare"
    assert holo["left_label"] == "提案草案"
    assert holo["right_label"] == "非主网升级"
    # Mode C has floating quote & medium framing
    assert plan["shots"][3]["framing"] == "medium"
    assert "自我升级" in plan["shots"][3]["floating_quote"]
    assert len(plan["layout_segments"]) == 4


def test_fast_compose_sky_enable_hides_during_editorial_and_holo_split(tmp_path: Path):
    segs = [
        {"mode": "editorial", "start": 0.0, "end": 4.0},
        {"mode": "sky_stage", "start": 4.0, "end": 10.0},
        {"mode": "holo_split", "start": 10.0, "end": 17.0},
        {"mode": "ted_closeup", "start": 17.0, "end": 24.0},
    ]
    expr = build_sky_enable_expr(segs)
    # Guard margins (+0.55s after editorial/holo exit, -0.25s before holo entry) prevent 2D/3D crossfade flashes
    assert expr == "between(t,4.550,9.750)+between(t,17.550,24.000)"
    assert build_sky_enable_expr(segs, exit_guard_s=0.0, enter_guard_s=0.0) == "between(t,4.000,10.000)+between(t,17.000,24.000)"

    # When all segments are sky_stage, enable expr is None (legacy behavior)
    assert build_sky_enable_expr([{"mode": "sky_stage", "start": 0.0, "end": 10.0}]) is None

    stage_mp4 = tmp_path / "stage.mp4"
    sky_mov = tmp_path / "sky.mov"
    ed_png = tmp_path / "evidence.png"
    audio = tmp_path / "voice.wav"
    for p in (stage_mp4, sky_mov, ed_png, audio):
        p.write_bytes(b"stub")

    segs_with_asset = [
        {"mode": "editorial", "start": 0.0, "end": 4.0, "editorial_asset": str(ed_png), "pip_mode": "corner_circle"},
        *segs[1:],
    ]
    cmd, _ = build_fast3d_ffmpeg_cmd(
        stage_mp4=stage_mp4,
        audio_wav=audio,
        out_mp4=tmp_path / "out.mp4",
        width=1080,
        height=1920,
        fps=30,
        expected_frames=720,
        duration=24.0,
        sky_overlay={"video": str(sky_mov), "x": 40, "y": 385, "width": 1000, "height": 600, "alpha": 1.0},
        layout_segments=segs_with_asset,
        use_videotoolbox=False,
    )
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "enable='between(t,4.550,9.750)+between(t,17.550,24.000)'" in fc
    assert "[ed_ov_0]" in fc
    assert "[pip_ov_1]" in fc


def test_holo_panel_js_present_and_fingerprinted():
    assert (ENGINE_DIR / "holo_panel.js").is_file()
    fp = engine_fingerprint()
    assert len(fp) == 16
