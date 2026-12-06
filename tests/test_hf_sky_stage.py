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


def test_four_new_hf_master_templates_auto_route_and_harmonize_all_eight_themes():
    from robotfilm.hf_sky_stage import HF_MASTER_TEMPLATES, WORLD_THEME_HF_PALETTES
    from vagent.orchestrator import WORLD_THEMES

    for tmpl in ("data_dashboard", "timeline_stepper", "dossier_card", "causal_flywheel"):
        assert tmpl in HF_MASTER_TEMPLATES
    assert set(WORLD_THEME_HF_PALETTES) == set(WORLD_THEMES)

    tl = {
        "duration": 24.0,
        "shots": [
            {
                "id": 1, "act": "链上数据", "start": 0.0, "end": 5.0,
                "narration": "过去12小时监测到P2PK资产累计支出从9000枚增加到11250枚，逐笔链上追踪10300枚。",
                "diagram_zh": {"kind": "flow", "labels": ["基线", "12h累计", "追踪样本"]},
            },
            {
                "id": 2, "act": "路线演进", "start": 5.0, "end": 10.0,
                "narration": "2024年理论研究阶段起步，2025年代码实现路线图落地，2026年测试网络演进完成。",
                "diagram_zh": {"kind": "flow", "labels": ["理论研究", "代码实现", "测试网络"]},
            },
            {
                "id": 3, "act": "机构档案", "start": 10.0, "end": 15.0,
                "narration": "OpenAI与Anthropic实验室联合发表声明，宣布发现密码学弱点。",
                "diagram_zh": {"kind": "flow", "labels": ["OpenAI", "AI实验室"]},
            },
            {
                "id": 4, "act": "飞轮闭环", "start": 15.0, "end": 20.0,
                "narration": "识别风险、组织资源、持续迭代，形成越挫越强的安全正反馈飞轮闭环。",
                "diagram_zh": {"kind": "flow", "labels": ["识别风险", "组织资源", "持续迭代"]},
            },
            {
                "id": 5, "act": "事实漏斗", "start": 20.0, "end": 24.0,
                "narration": "通过系统漏斗层层过滤市场噪音，风险传导链条一目了然。",
                "diagram_zh": {"kind": "funnel", "labels": ["过滤噪音", "核验曲线", "锁定证据"]},
            },
        ],
    }
    src = build_hf_sky_html(tl, None, "zh", world_theme="editorial_studio")
    assert '"template": "data_dashboard"' in src
    assert '"template": "timeline_stepper"' in src
    assert '"template": "dossier_card"' in src
    assert '"template": "causal_flywheel"' in src
    assert "hf-dash-kpi" in src
    assert "hf-tl-rail-svg" in src
    assert "hf-dossier-stamp" in src
    assert "hf-flywheel-stage" in src
    assert "hf-funnel-tier" in src
    assert "#F43F5E" in src  # editorial_studio crimson theme accent harmonization
