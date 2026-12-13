"""Unit tests for Stage 2 structured 3D background world_state schema & timeline builder."""
from __future__ import annotations

import json
import types
from pathlib import Path

from robotfilm.speech_driver import (
    WORLD_CAMERA_RIGS,
    WORLD_LIGHTING_STATES,
    build_speech_plan,
    normalize_camera_rig,
    normalize_lighting_state,
)
from robotfilm.three_actor import compute_cache_key


def _sample_btc_timeline() -> dict:
    return {
        "duration": 24.0,
        "lang": "zh",
        "title": "比特币量子逃生舱",
        "shots": [
            {
                "id": 1,
                "start": 0.0,
                "end": 5.0,
                "narration": "12月8日，10位比特币开发者联合提出了一套新提案。",
            },
            {
                "id": 2,
                "start": 5.0,
                "end": 10.5,
                "narration": "第一套锁采用P-521椭圆曲线，第二套锁采用后量子数字签名安全通道。",
            },
            {
                "id": 3,
                "start": 10.5,
                "end": 16.5,
                "narration": "万一未来量子计算机真的撬开了传统密码学的锁，旧通道就会失效带来巨大风险。",
            },
            {
                "id": 4,
                "start": 16.5,
                "end": 20.0,
                "narration": "开发者准备给比特币装上量子逃生舱，升级保护资产安全。",
            },
            {
                "id": 5,
                "start": 20.0,
                "end": 24.0,
                "narration": "这是一项面向未来的冷静长期主义工程。",
                "quote": "提前为未来留好逃生通道。",
            },
        ],
    }


def test_normalize_world_state_enums_and_aliases():
    assert WORLD_LIGHTING_STATES == (
        "establish_cool",
        "tension_amber",
        "revelation_gold",
        "resolve_calm",
    )
    assert WORLD_CAMERA_RIGS == (
        "wide_establish",
        "orbit_drift",
        "dolly_focus",
        "low_hero",
    )

    assert normalize_lighting_state("establish_cool") == "establish_cool"
    assert normalize_lighting_state("cool") == "establish_cool"
    assert normalize_lighting_state("TENSION") == "tension_amber"
    assert normalize_lighting_state("amber") == "tension_amber"
    assert normalize_lighting_state("gold") == "revelation_gold"
    assert normalize_lighting_state("warm") == "resolve_calm"
    assert normalize_lighting_state("nonexistent") is None

    assert normalize_camera_rig("wide") == "wide_establish"
    assert normalize_camera_rig("orbit-drift") == "orbit_drift"
    assert normalize_camera_rig("push") == "dolly_focus"
    assert normalize_camera_rig("hero") == "low_hero"
    assert normalize_camera_rig("invalid") is None


def test_build_speech_plan_auto_derives_four_lighting_states_and_contiguity():
    tl = _sample_btc_timeline()
    plan = build_speech_plan(None, tl, beats_mod=None, fps=30, has_sky_overlay=True)

    assert plan["world_theme"] == "quantum_vault"
    wt = plan["world_timeline"]
    assert len(wt) >= 4

    # Strict temporal contiguity from 0.0 to duration
    assert wt[0]["start"] == 0.0
    assert wt[-1]["end"] == 24.0
    assert wt[0]["transition_s"] == 0.0
    for a, b in zip(wt, wt[1:]):
        assert a["end"] == b["start"]
        assert b["transition_s"] >= 0.2

    # All 4 lighting states are represented naturally across the BTC arc
    shot_lights = [s["world_state"]["lighting_state"] for s in plan["shots"]]
    assert shot_lights[0] == "establish_cool"
    assert "revelation_gold" in shot_lights
    assert "tension_amber" in shot_lights
    assert shot_lights[-1] == "resolve_calm"

    # Camera rigs are valid and closing uses low_hero
    shot_rigs = [s["world_state"]["camera_rig"] for s in plan["shots"]]
    assert all(r in WORLD_CAMERA_RIGS for r in shot_rigs)
    assert shot_rigs[0] == "wide_establish"
    assert shot_rigs[-1] == "low_hero"

    # Sky-stage shots automatically carry sky_safe_dim protection
    for s in plan["shots"]:
        ws = s["world_state"]
        assert ws["sky_safe_dim"] == 0.72


def test_world_state_override_priority_and_clamping():
    tl = {
        "duration": 12.0,
        "lang": "zh",
        "shots": [
            {"id": 1, "start": 0.0, "end": 4.0, "narration": "开场镜头"},
            {"id": 2, "start": 4.2, "end": 8.0, "narration": "中间讲解"},  # intentional 0.2s gap
            {"id": 3, "start": 8.0, "end": 11.5, "narration": "结尾总结"},  # intentional 0.5s tail shortfall
        ],
    }
    beats = types.SimpleNamespace(
        THREE3D_WORLD_THEME="quantum_vault",
        THREE3D_WORLD_STATES={
            1: "tension_amber",
            2: {"lighting_state": "revelation_gold", "camera_rig": "orbit_drift", "atmosphere": 1.1},
            3: {"lighting_state": "resolve_calm", "camera_rig": "low_hero"},
        },
        BEATS={
            # Per-beat dict overrides episode-level THREE3D_WORLD_STATES
            1: {
                "world_state": {
                    "lighting_state": "establish_cool",
                    "atmosphere": 9.9,     # clamped to 1.6
                    "depth_motion": 0.01,  # clamped to 0.4
                    "sky_safe_dim": -0.5,  # clamped to 0.0
                }
            },
            # Flat beat keys override world_state dict
            2: {
                "world_state": {"lighting_state": "tension_amber"},
                "lighting_state": "gold",
                "camera_rig": "push",
                "world_transition_s": 5.0,  # clamped to <= seg_dur * 0.48
            },
        },
    )

    plan = build_speech_plan(None, tl, beats_mod=beats, fps=30, has_sky_overlay=True)
    ws0 = plan["shots"][0]["world_state"]
    ws1 = plan["shots"][1]["world_state"]
    ws2 = plan["shots"][2]["world_state"]

    assert ws0["lighting_state"] == "establish_cool"
    assert ws0["atmosphere"] == 1.6
    assert ws0["depth_motion"] == 0.4
    assert ws0["sky_safe_dim"] == 0.0

    assert ws1["lighting_state"] == "revelation_gold"
    assert ws1["camera_rig"] == "dolly_focus"
    assert 0.2 <= ws1["transition_s"] <= 2.5

    assert ws2["lighting_state"] == "resolve_calm"
    assert ws2["camera_rig"] == "low_hero"

    # Contiguity heals both the 0.2s mid-gap and the 0.5s tail shortfall
    wt = plan["world_timeline"]
    assert wt[0]["start"] == 0.0
    assert wt[-1]["end"] == 12.0
    for a, b in zip(wt, wt[1:]):
        assert a["end"] == b["start"]


def test_world_timeline_merges_identical_adjacent_states_and_respects_layout_sky_dim():
    tl = {
        "duration": 15.0,
        "lang": "zh",
        "shots": [
            {"id": 1, "start": 0.0, "end": 4.0, "narration": "全屏开场钩子"},
            {"id": 2, "start": 4.0, "end": 9.0, "narration": "第一机制"},
            {"id": 3, "start": 9.0, "end": 15.0, "narration": "继续同一机制"},
        ],
    }
    same_state = {
        "lighting_state": "revelation_gold",
        "camera_rig": "orbit_drift",
        "atmosphere": 1.05,
        "depth_motion": 1.12,
    }
    beats = types.SimpleNamespace(
        THREE3D_LAYOUT_MODES=True,
        BEATS={
            1: {"layout_mode": "editorial"},
            2: {"layout_mode": "sky_stage", "world_state": same_state},
            3: {"layout_mode": "sky_stage", "world_state": same_state},
        },
    )

    plan = build_speech_plan(None, tl, beats_mod=beats, fps=30, has_sky_overlay=True)
    # Shot 1 (editorial) has sky_safe_dim == 0.0; Shots 2 & 3 (sky_stage) merge into one segment
    assert plan["shots"][0]["world_state"]["sky_safe_dim"] == 0.0
    assert plan["shots"][1]["world_state"]["sky_safe_dim"] == 0.72
    wt = plan["world_timeline"]
    assert len(wt) == 2
    assert wt[0]["shot_ids"] == [1]
    assert wt[1]["shot_ids"] == [2, 3]
    assert wt[1]["start"] == 4.0
    assert wt[1]["end"] == 15.0


def test_cache_key_changes_when_world_state_changes():
    tl = _sample_btc_timeline()
    plan_a = build_speech_plan(None, tl, beats_mod=None, fps=30)
    beats_b = types.SimpleNamespace(
        THREE3D_WORLD_STATES={2: {"lighting_state": "tension_amber", "camera_rig": "low_hero"}}
    )
    plan_b = build_speech_plan(None, tl, beats_mod=beats_b, fps=30)

    key_a = compute_cache_key(plan_a, 1080, 1920, 30)
    key_b = compute_cache_key(plan_b, 1080, 1920, 30)
    assert key_a != key_b
    # Plan must serialize cleanly to UTF-8 JSON
    dumped = json.dumps(plan_a, ensure_ascii=False)
    assert "world_timeline" in dumped


def test_world_spec_background_only_decouples_actor_and_locks_framing():
    tl = _sample_btc_timeline()
    plan = build_speech_plan(
        None,
        tl,
        beats_mod=None,
        fps=30,
        has_sky_overlay=True,
        background_only=True,
        world_spec={
            "depth": {"shadow_lift": 0.12, "floor_reflection": 1.25, "fog_strength": 1.15},
            "camera": {"curve": "sine", "motion_scale": 0.85, "breath_amp": 0.05, "transition_s": 1.5},
            "lighting": {"transition_s": 1.6, "pillar_smooth_s": 1.4},
        },
    )
    ws = plan["world_spec"]
    assert ws["background_only"] is True
    assert ws["show_actor"] is False
    assert ws["camera"]["lock_framing"] is True
    assert ws["camera"]["curve"] == "sine"
    assert ws["depth"]["shadow_lift"] == 0.12
    assert ws["depth"]["floor_reflection"] == 1.25
    assert ws["lighting"]["transition_s"] == 1.6

    # Background-only mode suppresses walk-in/pacing/auto_closeups so no sudden second-half zoom jump occurs
    assert plan["walk_in_enabled"] is False
    assert plan["pace_enabled"] is False
    assert all(s["framing"] == "stage" for s in plan["shots"])


def test_temporal_stability_qa_detects_jump_black_crush_overexposure_and_auto_adjusts():
    import numpy as np
    from robotfilm.three_actor import adjust_world_spec_for_stability
    from vagent.qa.look_metrics import evaluate_frames_stability

    # 1. Smooth dark-blue gradient sequence -> PASS
    smooth_frames = [
        np.full((160, 90, 3), [18 + i, 36 + i, 68 + i], dtype=np.uint8)
        for i in range(10)
    ]
    ok_rep = evaluate_frames_stability(smooth_frames, sample_fps=6.0)
    assert ok_rep["ok"] is True
    assert ok_rep["issues"] == []

    # 2. Sudden cut jump + flicker spike -> FAIL & recommends transition/motion adjustments
    jump_frames = [np.full((160, 90, 3), [20, 40, 72], dtype=np.uint8) for _ in range(5)]
    jump_frames.append(np.full((160, 90, 3), [140, 60, 40], dtype=np.uint8))
    jump_frames.extend([np.full((160, 90, 3), [22, 42, 74], dtype=np.uint8) for _ in range(4)])
    jump_rep = evaluate_frames_stability(jump_frames, sample_fps=6.0)
    assert jump_rep["ok"] is False
    codes = {i["code"] for i in jump_rep["issues"]}
    assert "adjacent_jump" in codes
    assert "flicker_spike" in codes

    # 3. Dead black crush -> FAIL & recommends shadow_lift increase
    black_frames = [np.full((160, 90, 3), [1, 1, 2], dtype=np.uint8) for _ in range(4)]
    black_rep = evaluate_frames_stability(black_frames, sample_fps=6.0)
    assert black_rep["ok"] is False
    assert any(i["code"] == "black_crush" for i in black_rep["issues"])
    assert "shadow_lift_delta" in black_rep["recommended_adjustments"]

    # 4. Overexposure -> FAIL & recommends sky_safe_dim + rim_highlight reduction
    white_frames = [np.full((160, 90, 3), [254, 254, 254], dtype=np.uint8) for _ in range(4)]
    white_rep = evaluate_frames_stability(white_frames, sample_fps=6.0)
    assert white_rep["ok"] is False
    w_codes = {i["code"] for i in white_rep["issues"]}
    assert "overexposure" in w_codes
    assert "sky_overbright" in w_codes

    # 5. Auto-repair mutates a clean copy of plan with bounded World Spec parameters
    plan = build_speech_plan(None, _sample_btc_timeline(), fps=30, background_only=True)
    combined_rep = {
        "recommended_adjustments": {
            **jump_rep["recommended_adjustments"],
            **black_rep["recommended_adjustments"],
            **white_rep["recommended_adjustments"],
        }
    }
    repaired, notes = adjust_world_spec_for_stability(plan, combined_rep)
    assert notes
    assert repaired["world_spec"]["camera"]["motion_scale"] < plan["world_spec"]["camera"]["motion_scale"]
    assert repaired["world_spec"]["lighting"]["transition_s"] > plan["world_spec"]["lighting"]["transition_s"]
    assert repaired["world_spec"]["depth"]["shadow_lift"] > plan["world_spec"]["depth"]["shadow_lift"]
    assert repaired["world_spec"]["depth"]["rim_highlight"] < plan["world_spec"]["depth"]["rim_highlight"]


def test_fast_compose_layered_actor_and_sky_z_order(tmp_path: Path):
    from robotfilm.fast_compose import build_fast3d_ffmpeg_cmd

    bg_mp4 = tmp_path / "world_bg_3d.mp4"
    sky_mov = tmp_path / "sky_zh.mov"
    audio_wav = tmp_path / "voice.wav"
    sub_ffconcat = tmp_path / "subs.ffconcat"
    frames_dir = tmp_path / "actor_frames"
    frames_dir.mkdir()
    for p in (bg_mp4, sky_mov, audio_wav, sub_ffconcat):
        p.write_bytes(b"stub")

    # 1. Default z_order="below_sky": 3D BG -> Transparent Actor (ROI positioned) -> Sky Stage -> Subtitles
    cmd, _ = build_fast3d_ffmpeg_cmd(
        stage_mp4=bg_mp4,
        audio_wav=audio_wav,
        out_mp4=tmp_path / "out_decoupled.mp4",
        width=1080,
        height=1920,
        fps=30,
        expected_frames=360,
        duration=12.0,
        actor_overlay={
            "frames_dir": str(frames_dir),
            "pattern": "frame_%05d.png",
            "fps": 30,
            "roi": {"x": 0, "y": 768, "w": 1080, "h": 816, "full_w": 1080, "full_h": 1920},
            "z_order": "below_sky",
        },
        sky_overlay={"video": str(sky_mov), "x": 40, "y": 385, "width": 1000, "height": 600},
        subtitle_info={"ffconcat": str(sub_ffconcat), "unique_cues": 4, "sub_y0": 1190},
        use_videotoolbox=False,
    )
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "[0:v][act_ov]overlay=0:768" in fc
    assert "[v_act][sky_ov]overlay=40:385" in fc
    assert "[v_sky][sub_ov]overlay=0:1190" in fc
    assert fc.index("[v_act]") < fc.index("[v_sky]") < fc.index("[v_sub]")

    # 2. Optional z_order="above_sky" with transparent video actor overlay
    actor_mov = tmp_path / "actor_alpha.mov"
    actor_mov.write_bytes(b"stub")
    cmd2, _ = build_fast3d_ffmpeg_cmd(
        stage_mp4=bg_mp4,
        audio_wav=audio_wav,
        out_mp4=tmp_path / "out_above.mp4",
        width=1080,
        height=1920,
        fps=30,
        expected_frames=360,
        duration=12.0,
        actor_overlay={"video": str(actor_mov), "x": 0, "y": 0, "z_order": "above_sky"},
        sky_overlay={"video": str(sky_mov), "x": 40, "y": 385, "width": 1000, "height": 600},
        subtitle_info={"ffconcat": str(sub_ffconcat), "unique_cues": 4, "sub_y0": 1190},
        use_videotoolbox=False,
    )
    fc2 = cmd2[cmd2.index("-filter_complex") + 1]
    assert "[0:v][sky_ov]overlay=40:385" in fc2
    assert "[v_sky][act_ov]overlay=0:0" in fc2
    assert "[v_act][sub_ov]overlay=0:1190" in fc2


def test_macro_warroom_world_spec_and_four_state_arc():
    tl = {
        "duration": 12.0,
        "lang": "zh",
        "title": "美元周期与全球供应链地缘博弈",
        "shots": [
            {"id": 1, "start": 0.0, "end": 3.0, "narration": "地缘政治与全球供应链沙盘格局正在重塑。"},
            {"id": 2, "start": 3.0, "end": 6.0, "narration": "关键在于美元周期与大宗商品结算通道的升级方案。"},
            {"id": 3, "start": 6.0, "end": 9.0, "narration": "万一关税贸易战与制裁冲击航运命脉，将引发巨大危机与风险。"},
            {"id": 4, "start": 9.0, "end": 12.0, "narration": "长期资产配置需要冷静看清底层周期规律。"},
        ],
    }
    plan = build_speech_plan(None, tl, beats_mod=None, fps=30, background_only=True)
    assert plan["world_theme"] == "macro_warroom"
    assert plan["world_spec"]["theme"] == "macro_warroom"
    assert plan["world_spec"]["background_only"] is True
    assert plan["world_spec"]["show_actor"] is False
    assert plan["world_spec"]["camera"]["lock_framing"] is True
    lights = [s["world_state"]["lighting_state"] for s in plan["shots"]]
    assert lights == ["establish_cool", "revelation_gold", "tension_amber", "resolve_calm"]


def test_stability_qa_detects_static_dead_screen_noop_lighting_and_calibrated_flicker():
    import numpy as np
    from vagent.qa.look_metrics import evaluate_frames_stability

    # 1. Identical frozen frames -> static_dead_screen FAIL
    frozen = [np.full((160, 90, 3), [14, 34, 58], dtype=np.uint8) for _ in range(8)]
    rep_static = evaluate_frames_stability(frozen, sample_fps=6.0)
    assert rep_static["ok"] is False
    assert any(i["code"] == "static_dead_screen" for i in rep_static["issues"])

    # 2. Gentle motion with 2 distinct lighting_states in world_timeline but ZERO cross-act RGB shift -> lighting_state_noop FAIL
    wt = [
        {"start": 0.0, "end": 2.0, "lighting_state": "establish_cool", "transition_s": 0.0},
        {"start": 2.0, "end": 4.0, "lighting_state": "tension_amber", "transition_s": 0.5},
    ]
    # Subtle oscillating motion (not static) but same average color in Act 1 and Act 2
    noop_frames = []
    for idx in range(24):
        fr = np.full((160, 90, 3), [16, 36, 62], dtype=np.uint8)
        fr[(idx * 5) % 140 : (idx * 5) % 140 + 12, :, :] = [26, 52, 84]
        noop_frames.append(fr)
    rep_noop = evaluate_frames_stability(noop_frames, sample_fps=6.0, world_timeline=wt)
    assert rep_noop["ok"] is False
    assert any(i["code"] == "lighting_state_noop" for i in rep_noop["issues"])
    assert rep_noop["metrics"]["distinct_lighting_states"] == 2

    # 3. Real cross-act evolution with silky 0.022 max transition delta on a long steady clip -> PASS (calibrated floor=0.028)
    long_frames = []
    for idx in range(36):
        if idx < 18:
            c = [16, 36, 62]
        elif idx == 18:
            c = [22, 34, 57]  # ~0.020 smooth transition step
        elif idx == 19:
            c = [28, 32, 52]
        else:
            c = [34, 30, 47]
        fr = np.full((160, 90, 3), c, dtype=np.uint8)
        # Tiny gentle ambient drift so frames aren't frozen
        fr[10:20, (idx * 2) % 70 : (idx * 2) % 70 + 10, :] = [50, 70, 95]
        long_frames.append(fr)
    rep_long = evaluate_frames_stability(long_frames, sample_fps=6.0, world_timeline=wt)
    assert rep_long["ok"] is True
    assert rep_long["metrics"]["max_act_color_delta"] >= 0.05


def test_preflight_gate7_surfaces_world_bg_stability_and_sky_washed_out(tmp_path: Path):
    import cairo
    from robotfilm.robot_story import run_visual_preflight_gates

    # Create cached stability_report.json with a hard error + advisory warning
    cache_dir = tmp_path / "robot2" / "three3d_bg_cache_zh" / "abc123_q92"
    cache_dir.mkdir(parents=True)
    (cache_dir / "stability_report.json").write_text(
        json.dumps({
            "ok": False,
            "issues": [
                {"code": "adjacent_jump", "at_sec": 3.2, "message": "帧突变"},
                {"code": "lighting_state_noop", "at_sec": 8.0, "message": "跨幕无变化"},
            ],
            "metrics": {"max_step_delta": 0.062},
        }),
        encoding="utf-8",
    )

    class _MiniFilm:
        W = 540
        H = 960
        u = 0.5
        portrait = True
        ground = 680.0
        world = None
        ep = None
        svg_diagrams = False
        sky_overlay = {"video": "dummy.mov", "x": 20, "y": 192, "width": 500, "height": 300}
        shots = [{"id": 1, "start": 0.0, "end": 6.0, "subs": []}]
        tl = {"duration": 6.0, "shots": shots}
        def draw(self, cr, ts):
            pass
        def _sky_overlay_rect(self):
            return (20.0, 192.0, 500.0, 300.0, 0.5, 0.5)
        def _sky_overlay_cover_window(self):
            return (0.0, 0.3)
        def _is_artifact_focus(self, sid):
            return False
        def moon_xy(self, t=0.0):
            return (460.0, 80.0, 24.0)
        def shot_at(self, t):
            return 0
        def view_trav(self, t):
            return 0.0
        def robot_x(self, t):
            return 270.0
        def camera(self, t):
            return (1.0, 270.0, 480.0)
        def tilt(self, t):
            return 0.0

    # Bright washed-out surface in sky band triggers BG_SKY_WASHED_OUT warning
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 540, 960)
    cr = cairo.Context(surf)
    cr.set_source_rgb(0.75, 0.80, 0.85)
    cr.paint()

    rep = run_visual_preflight_gates(
        _MiniFilm(),
        [("01_body", "Body", 2.0)],
        tmp_path,
        "zh",
        surfaces={"01_body": surf},
    )
    assert rep["ok"] is False
    assert rep["world_bg_stability"] is not None
    err_codes = {e["code"] for e in rep["errors"]}
    warn_codes = {w["code"] for w in rep["warnings"]}
    assert "BG_STABILITY_ADJACENT_JUMP" in err_codes
    assert "BG_STABILITY_LIGHTING_STATE_NOOP" in warn_codes
    assert "BG_SKY_WASHED_OUT" in warn_codes


def test_all_ten_world_themes_support_3d_world_spec_and_js_presets():
    from robotfilm.speech_driver import WORLD_LIGHTING_STATES
    from vagent.orchestrator import WORLD_THEMES

    assert len(WORLD_THEMES) == 10
    tl = {
        "duration": 12.0,
        "lang": "zh",
        "title": "全主题 3D 世界背景测试",
        "shots": [
            {"id": 1, "start": 0.0, "end": 3.0, "narration": "先看清底层架构与核心背景。"},
            {"id": 2, "start": 3.0, "end": 6.0, "narration": "关键突破在于升级方案与真实原理。"},
            {"id": 3, "start": 6.0, "end": 9.0, "narration": "万一发生极端风险与系统冲击危机。"},
            {"id": 4, "start": 9.0, "end": 12.0, "narration": "最终回归长期稳健的理性认知。"},
        ],
    }
    import types
    for theme in WORLD_THEMES:
        beats = types.SimpleNamespace(THREE3D_WORLD_THEME=theme)
        plan = build_speech_plan(None, tl, beats_mod=beats, fps=30, background_only=True)
        assert plan["world_theme"] == theme
        assert plan["world_spec"]["theme"] == theme
        assert plan["world_spec"]["background_only"] is True
        assert plan["world_spec"]["show_actor"] is False
        assert plan["world_spec"]["camera"]["lock_framing"] is True
        lights = [s["world_state"]["lighting_state"] for s in plan["shots"]]
        assert set(lights) == set(WORLD_LIGHTING_STATES)

    # Verify all 10 JS themes declare 4-state lighting presets & world lighting driver hooks
    repo_root = Path(__file__).resolve().parents[1]
    themes_js = (repo_root / "three_robot" / "engine" / "world_themes.js").read_text(encoding="utf-8")
    stage_js = (repo_root / "three_robot" / "engine" / "stage_world.js").read_text(encoding="utf-8")
    for preset_name in [
        "QUANTUM_LIGHTING_PRESETS",
        "RAINY_LIGHTING_PRESETS",
        "MORNING_METROPOLIS_PRESETS",
        "ATELIER_LIGHTING_PRESETS",
        "EDITORIAL_LIGHTING_PRESETS",
        "WARROOM_LIGHTING_PRESETS",
        "ZEN_LIGHTING_PRESETS",
        "BIO_LIGHTING_PRESETS",
    ]:
        assert preset_name in themes_js, f"Missing {preset_name} in world_themes.js"
    assert "createObservatory" in stage_js
    assert "createMorningMetropolisStage3D" in stage_js
    assert "FOREST_WORLD_PRESETS" in stage_js
    assert "uSkySafeDim" in themes_js and "uSkySafeDim" in stage_js
    assert "createWorldLightingDriver" in themes_js and "createWorldLightingDriver" in stage_js





