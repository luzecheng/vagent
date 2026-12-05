"""Tests for dual-engine SKY_OVERLAY (hyperframes + manim) and HFKit physical motion/transitions."""
from __future__ import annotations

import types
from pathlib import Path

from robotfilm.hf_sky_stage import build_hf_sky_html, recommend_sky_engine
from robotfilm.manim_selector import prepare_sky_overlay


def _sample_timeline() -> dict:
    return {
        "duration": 26.0,
        "shots": [
            {
                "id": 1, "act": "紧急信号", "start": 0.0, "end": 6.0,
                "narration": "九名比特币资深开发者联合发表声明，将后量子数字签名列为最高优先级。",
                "highlight": ["最高优先级"],
                "diagram_zh": {"kind": "flow", "labels": ["12月3日", "9名开发者"]},
            },
            {
                "id": 2, "act": "三大方向", "start": 6.0, "end": 10.0,
                "narration": "第一，引入后量子数字签名，不再单独依赖椭圆曲线密码学。",
                "diagram_zh": {"kind": "triad_sort", "labels": ["后量子签名"]},
            },
            {
                "id": 3, "act": "三大方向", "start": 10.0, "end": 14.0,
                "narration": "第二，让比特币网络具备验证新签名的能力。",
                "diagram_zh": {"kind": "triad_sort", "labels": ["网络验证"]},
            },
            {
                "id": 4, "act": "冷静边界", "start": 14.0, "end": 20.0,
                "narration": "明年1月底的目标是完成提案草案，并不是完成主网升级。",
                "diagram_zh": {"kind": "comparison_split", "labels": ["提案草案", "非主网升级"]},
            },
            {
                "id": 5, "act": "金句收尾", "start": 20.0, "end": 26.0,
                "narration": "一个系统的长期安全，取决于外部威胁变化时能否及时自我升级。",
                "quote": "长期安全，取决于威胁变化时能否及时自我升级。",
            },
        ],
    }


def test_recommend_sky_engine_splits_modern_ui_and_math_fables():
    assert recommend_sky_engine("主要包括三个方面：第一引入新签名，对比提案草案和主网升级") == "hyperframes"
    assert recommend_sky_engine("这是一则小鸟对抗狂风与老猫头鹰的寓言故事，同时画一条复利曲线和冰山") == "manim"
    assert recommend_sky_engine("任意文本", explicit="manim") == "manim"
    assert recommend_sky_engine("任意文本", explicit="hyperframes") == "hyperframes"


def test_build_hf_sky_html_wires_physics_and_all_three_modern_transitions():
    tl = _sample_timeline()
    src = build_hf_sky_html(tl, None, "zh", transition_style="hybrid")
    assert "/kit/gsap.min.js" in src
    assert "/kit/hf-motion-kit.js" in src
    assert "background: transparent" in src
    assert "enterWithAnticipation" in src
    assert "followThroughStagger" in src
    assert "morphContainerTransition" in src
    assert "whipPanBlurTransition" in src
    assert "matchCutTransition" in src
    assert "highlighterSweep" in src
    assert "window.__seek" in src
    assert "提案草案" in src
    assert "非主网升级" in src


def test_prepare_sky_overlay_routes_hyperframes_engine(tmp_path: Path, monkeypatch):
    fake_mov = tmp_path / "robot2" / "hf_sky" / "sky_zh" / "HFSky_mock.mov"
    fake_mov.parent.mkdir(parents=True, exist_ok=True)
    fake_mov.write_bytes(b"fake-alpha-mov" * 120)

    captured: dict = {}

    def fake_render(*, html_path, cache_dir, duration, fps, width, height):
        captured["html_path"] = html_path
        captured["duration"] = duration
        captured["fps"] = fps
        captured["size"] = (width, height)
        assert Path(html_path).is_file()
        return fake_mov

    monkeypatch.setattr("robotfilm.hf_sky_stage.render_hf_sky_overlay", fake_render)

    beats = types.SimpleNamespace(
        SKY_OVERLAY={
            "zh": {
                "engine": "hyperframes",
                "fps": 30,
                "x": 40,
                "y": 385,
                "width": 1000,
                "height": 600,
            }
        }
    )
    res = prepare_sky_overlay(tmp_path, beats, "zh", fps=30, timeline=_sample_timeline())
    assert res is not None
    assert res["engine"] == "hyperframes"
    assert res["video"] == fake_mov
    assert captured["size"] == (1000, 600)
    assert captured["fps"] == 30
