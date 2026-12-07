"""Tests for 4-Mode Director Layout (editorial / sky_stage / ted_closeup / holo_split) & 3D HoloPanel."""
from __future__ import annotations

import types
from pathlib import Path

from robotfilm.fast_compose import build_fast3d_ffmpeg_cmd, build_sky_enable_expr
from robotfilm.speech_driver import LAYOUT_MODES, build_speech_plan, normalize_layout_mode
from robotfilm.three_actor import ENGINE_DIR, compute_stage_roi, engine_fingerprint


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


def test_mechanism_shots_stay_in_sky_stage_and_holo_split_is_capped_and_non_consecutive():
    """Sci-tech mechanism shots keep sky_stage; auto holo_split is capped (<=20%) and never back-to-back."""
    shots = [
        {"id": 1, "start": 0.0, "end": 5.0, "act": "开场", "narration": "密码学保护着互联网支付和比特币。"},
        {"id": 2, "start": 5.0, "end": 11.0, "act": "单向函数", "narration": "就像一道数学题，正向计算非常容易，但反向求解却极其困难。"},
        {"id": 3, "start": 11.0, "end": 18.0, "act": "量子叠加", "narration": "量子计算利用量子叠加、纠缠和干涉，采用不同的计算方式求解难题。"},
        {"id": 4, "start": 18.0, "end": 24.0, "act": "对比1", "narration": "但是很多人误以为这只是速度变快，其实完全不同。", "diagram_zh": {"kind": "comparison_split", "labels": ["传统速度", "全新机制"]}},
        {"id": 5, "start": 24.0, "end": 30.0, "act": "对比2", "narration": "然而两条路线并非替代关系，而是各自解决不同场景。", "diagram_zh": {"kind": "comparison_split", "labels": ["通信加密", "算法护盾"]}},
        {"id": 6, "start": 30.0, "end": 37.0, "act": "QKD", "narration": "量子密钥分发可以帮助通信双方发现窃听行为。"},
        {"id": 7, "start": 37.0, "end": 44.0, "act": "后量子", "narration": "后量子密码学基于晶格等数学难题建立新的安全体系。"},
        {"id": 8, "start": 44.0, "end": 50.0, "act": "对比3", "narration": "但是有了新算法不等于完成升级，而不是立刻生效。", "diagram_zh": {"kind": "comparison_split", "labels": ["算法发布", "全网落地"]}},
        {"id": 9, "start": 50.0, "end": 57.0, "act": "迁移管道", "narration": "从算法研究到协议升级和资产迁移，每一步都需要时间。"},
        {"id": 10, "start": 57.0, "end": 64.0, "act": "对比4", "narration": "所以既不应该忽视风险，也不应该把未来风险当成今天。", "diagram_zh": {"kind": "comparison_split", "labels": ["不忽视", "不恐慌"]}},
        {"id": 11, "start": 64.0, "end": 72.0, "act": "结尾", "narration": "安全技术的进化速度，能否赶在威胁到来之前。", "quote": "安全进化能否赶在威胁之前。"},
    ]
    tl = {"duration": 72.0, "cover": {"title": "量子计算与密码学"}, "shots": shots}
    beats = types.SimpleNamespace(
        THREE3D_LAYOUT_MODES=True,
        BEATS={
            1: {"pose": "stand", "mood": "clarity"},
            2: {"pose": "compare", "mood": "clarity"},
            3: {"pose": "explain", "mood": "tension"},
            4: {"pose": "compare", "mood": "warm"},
            5: {"pose": "compare", "mood": "warm"},
            6: {"pose": "explain", "mood": "clarity"},
            7: {"pose": "explain", "mood": "clarity"},
            8: {"pose": "compare", "mood": "tension"},
            9: {"pose": "explain", "mood": "clarity"},
            10: {"pose": "compare", "mood": "warm"},
            11: {"pose": "heart", "mood": "warm"},
        },
    )

    plan = build_speech_plan(None, tl, beats, fps=30, has_sky_overlay=True, fast_hook=True)
    modes = {s["id"]: s["layout_mode"] for s in plan["shots"]}
    # Core mechanism shots (2, 3, 6, 7, 9) must stay in sky_stage
    for sid in (2, 3, 6, 7, 9):
        assert modes[sid] == "sky_stage", f"Mechanism shot {sid} should stay sky_stage, got {modes[sid]}"
    # Auto holo_split count capped at <= max(1, min(3, round(11 * 0.20))) == 2
    holo_ids = [s["id"] for s in plan["shots"] if s["layout_mode"] == "holo_split"]
    assert len(holo_ids) <= 2, f"Expected <=2 auto holo_split shots, got {holo_ids}"
    # Never consecutive auto holo_split
    for a, b in zip(holo_ids, holo_ids[1:]):
        assert b - a > 1, f"Consecutive auto holo_split shots detected: {holo_ids}"


def test_manim_kit_registers_five_scitech_mechanism_builders():
    kit_src = (Path(__file__).resolve().parent.parent / "robotfilm" / "manim_kit.py").read_text(encoding="utf-8")
    for fn_name in (
        "def build_one_way_trapdoor(",
        "def build_quantum_interference(",
        "def build_qkd_eavesdrop(",
        "def build_lattice_shield(",
        "def build_pipeline_stages(",
    ):
        assert fn_name in kit_src, f"Missing {fn_name} in manim_kit.py"
    for motif_key in (
        '"one_way_trapdoor"',
        '"quantum_interference"',
        '"qkd_eavesdrop"',
        '"lattice_shield"',
        '"pipeline_stages"',
    ):
        assert motif_key in kit_src, f"Missing MOTIFS entry {motif_key} in manim_kit.py"


def test_compute_stage_roi_disabled_when_editorial_mode_present():
    plan_with_ed = {
        "default_framing": "stage",
        "ground_y_ratio": 0.70,
        "shots": [
            {"id": 1, "framing": "stage", "layout_mode": "editorial"},
            {"id": 2, "framing": "stage", "layout_mode": "sky_stage"},
        ],
    }
    assert compute_stage_roi(plan_with_ed, 1080, 1920) is None

    plan_sky_only = {
        "default_framing": "stage",
        "ground_y_ratio": 0.70,
        "shots": [
            {"id": 1, "framing": "stage", "layout_mode": "sky_stage"},
        ],
    }
    roi = compute_stage_roi(plan_sky_only, 1080, 1920)
    assert roi is not None and roi["y"] > 0
