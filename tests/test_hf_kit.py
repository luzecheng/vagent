"""Tests for bespoke HTML5 + CSS + GSAP `robotfilm.hf_kit` & dual-engine sky routing."""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from robotfilm.hf_kit import HF_KIT_COMPONENTS, HF_LOTTIE_PRESETS, HF_TRANSITIONS, HFStageBuilder, resolve_lottie_spec
from robotfilm.hf_sky_stage import KIT_DIR, RENDER_HF_SKY_SCRIPT, recommend_sky_engine


def test_hf_stage_builder_renders_all_seven_components_and_four_transitions(tmp_path: Path):
    b = HFStageBuilder(lang="zh", duration=28.0, world_theme="macro_warroom")
    (
        b.act_finance_dashboard(
            1.5, 6.0,
            kicker="财报数据",
            title="核心盈利能力持续扩张",
            kpis=[
                {"label": "营收同比", "value": 42.8, "suffix": "%", "decimals": 1, "delta": "+14.2%", "up": True},
                {"label": "自由现金流", "value": 128, "prefix": "$", "suffix": "B", "delta": "+21%", "up": True},
                {"label": "负债率", "value": 18.4, "suffix": "%", "decimals": 1, "delta": "-3.1%", "up": True},
            ],
            series=[("2021", 42), ("2022", 61), ("2023", 89), ("2024", 128)],
            series_unit="B",
            caption="真实数据点驱动的 SVG 曲线与数值滚动计数",
            transition="morph",
        )
        .act_news_spotlight(
            6.0, 10.5,
            kicker="新闻聚焦",
            publication="FINANCIAL BRIEF",
            date="2026-12-08",
            headline="全球头部机构加速布局抗量子与 AI 基础设施",
            body="最新行业报告指出，真正拉开差距的不是短期热点，而是持续投入底层安全与算力效率的长期执行力。",
            highlight_phrase="持续投入底层安全与算力效率",
            takeaway="荧光笔划线聚焦核心论据，视觉一目了然",
            transition="wipe",
        )
        .act_code_terminal(
            10.5, 15.0,
            kicker="代码执行",
            title="双引擎自动路由与渲染管线",
            filename="vagent/sky_router.py",
            lines=[
                "from robotfilm.hf_kit import HFStageBuilder",
                "engine = recommend_sky_engine(script_text)",
                "# GPU Metal parallel capture via render_hf_sky.mjs",
                "mov = builder.render('robot2/hf_sky_zh.html', cache_dir)",
            ],
            active_lines=(2, 4),
            output_left="✓ 45 passed · Metal GPU 48 fps",
            output_right="0.0s drift",
            transition="whip",
        )
        .act_social_ui_card(
            15.0, 19.5,
            kicker="产品与社交界面",
            author="Vagent Studio",
            handle="@vagent_ai",
            timestamp="2m ago",
            body="双引擎正式上线：硬核机理走 Manim，现代数据看板与产品界面走 HTML5 + GSAP 弹性动画。",
            highlight_phrase="双引擎正式上线",
            toast="实时反馈：开场 3 秒留存与视觉清晰度大幅提升",
            stats=[
                {"icon": "♥", "label": "Likes", "to": 12840},
                {"icon": "↻", "label": "Reposts", "to": 3420},
                {"icon": "⚡", "label": "FPS", "to": 60},
            ],
            transition="match",
        )
        .act_lottie_spotlight(
            17.0, 19.5,
            kicker="LOTTIE 矢量微动效",
            title="AE 级矢量动画按帧精确驱动",
            lottie="shield_pulse",
            subtitle="零随机抖动，支持任意 LottieFiles JSON",
            bullets=["goToAndStop 精确同步", "离线零依赖秒级渲染"],
            transition="wipe",
        )
        .act_timeline_rail(
            19.5, 22.5,
            kicker="演进路线",
            title="四阶段落地周期",
            stages=[("01", "研究", "算法验证"), ("02", "标准", "协议定稿"), ("03", "测试", "兼容灰度"), ("04", "迁移", "资产切换")],
            transition="morph",
        )
        .act_split_compare(
            22.5, 25.5,
            kicker="核心对比",
            title="双引擎分工优势",
            left_tag="MANIM",
            left_title="科学机理",
            left_points=["量子干涉", "晶格护盾"],
            right_tag="HF_KIT",
            right_title="现代 UI",
            right_points=["财报看板", "新闻划线"],
            transition="whip",
        )
        .act_closing_quote(
            25.5, 28.0,
            kicker="CORE TAKEAWAY",
            quote="让每一幕画面都匹配最适合它的渲染引擎。",
            sub_note="Manim × HTML5/GSAP Dual-Engine Stage",
            transition="morph",
        )
    )

    out_html = b.write_html(tmp_path / "hf_sky_zh.html")
    assert out_html.is_file()
    src = out_html.read_text(encoding="utf-8")

    # Verify all 7 components & seek-safe runtime hooks exist
    for comp in HF_KIT_COMPONENTS:
        assert f'"component": "{comp}"' in src
    for tr in HF_TRANSITIONS:
        assert f'"transition": "{tr}"' in src
    assert "window.__seek" in src
    assert "window.__ready = true" in src
    assert "HFKit.animateCountUp" in src
    assert "HFKit.beamWipeTransition" in src
    assert 'backgroundSize: "100% 100%"' in src
    assert "is-active" in src
    assert "hf-news-hl " in src
    assert "hf-fin-delta up" in src
    assert "hf-ui-verified" in src


def test_dual_engine_routing_separates_stem_mechanisms_from_modern_ui_dashboards():
    # Hard STEM / cryptography / quantum / math / fable -> Manim
    assert recommend_sky_engine("量子计算利用量子叠加、纠缠和干涉破解公钥密码学，后量子晶格护盾保护资产") == "manim"
    assert recommend_sky_engine("Quantum computing uses superposition and interference to break public-key cryptography; lattice math defends it") == "manim"
    assert recommend_sky_engine("小鸟对抗狂风与老猫头鹰的寓言，配合复利曲线与冰山模型") == "manim"

    # Financial dashboards / news / code / social & product UI -> HyperFrames (HTML5 + GSAP)
    assert recommend_sky_engine("最新财报营收与利润率指标看板显示趋势加速，同时拆解三点新闻报道与产品界面数据") == "hyperframes"
    assert recommend_sky_engine("Earnings dashboard metrics, headline report spotlight, code terminal demo, and product UI timeline") == "hyperframes"


def test_lottie_runtime_presets_and_external_json_inlining(tmp_path: Path):
    # Bundled offline player & all 6 built-in Lottie presets are present and valid Bodymovin JSON
    assert (KIT_DIR / "lottie.min.js").is_file()
    for name in HF_LOTTIE_PRESETS:
        p = KIT_DIR / "lottie" / f"{name}.json"
        assert p.is_file(), f"Missing built-in Lottie preset: {p}"
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["v"] and data["fr"] > 0 and data["op"] > data["ip"] and data["layers"]
        spec = resolve_lottie_spec(name)
        assert spec is not None and spec["path"] == f"/kit/lottie/{name}.json"

    # External AE/LottieFiles JSON file is safely inlined as animationData
    ext = tmp_path / "custom_ae.json"
    sample = {"v": "5.7.4", "fr": 30, "ip": 0, "op": 60, "w": 200, "h": 200, "layers": []}
    ext.write_text(json.dumps(sample), encoding="utf-8")
    ext_spec = resolve_lottie_spec(ext, loop=False, playback_rate=1.5)
    assert ext_spec is not None and ext_spec["animationData"] == sample
    assert ext_spec["loop"] is False and ext_spec["playbackRate"] == 1.5

    with pytest.raises(FileNotFoundError):
        resolve_lottie_spec("nonexistent_lottie_preset")

    # Verify HTML output wires lottie.min.js + HFKit.mountLottie + __hfSeekLotties
    b = HFStageBuilder(lang="zh", duration=8.0, world_theme="quantum_vault")
    b.act_finance_dashboard(
        1.0, 4.0,
        kicker="DATA", title="KPI",
        kpis=[{"label": "Growth", "value": 42}],
        series=[("Q1", 10), ("Q2", 42)],
        lottie="coin_orbit",
    ).act_lottie_spotlight(
        4.0, 8.0,
        kicker="SHIELD", title="Quantum Defense",
        lottie=ext,
        bullets=["Deterministic frame sync"],
    )
    html_src = b.build_html()
    assert '/kit/lottie.min.js' in html_src
    assert 'HFKit.mountLottie' in html_src
    assert '__hfSeekLotties' in html_src
    assert '/kit/lottie/coin_orbit.json' in html_src

    # Verify render_hf_sky.mjs waits for Lottie ready and mixes Lottie frame signatures into dedup
    mjs = RENDER_HF_SKY_SCRIPT.read_text(encoding="utf-8")
    assert "__hfLottiePending" in mjs
    assert "__hfLottieFrameSig" in mjs
    assert "__hfSeekLotties" in mjs
