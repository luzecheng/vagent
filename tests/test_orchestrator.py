"""Tests for content-driven strategy routing, tool dispatch, and failure recovery."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from vagent.cli import main as cli_main
from vagent.orchestrator import (
    FatalTaskError,
    LayoutOverflowError,
    ToolUnavailableError,
    execute_with_recovery,
    plan_episode,
    route_script,
)


def test_routes_compounding_to_curve_and_data():
    dec = route_script("长期定投靠的是复利效应。前几年看起来是线性增长，过了复利拐点之后，收益率和累计价值会呈指数曲线爆发。")
    assert dec.strategy == "curve_and_data"
    assert dec.primary_tool.name == "manim_sky_curve"
    assert dec.primary_tool.motif == "build_growth_curve"
    assert "build_growth_curve" in dec.recommended_motifs
    assert dec.fallback_tools[0].name == "manim_auto_sky"
    assert dec.fallback_tools[1].name == "cairo_native_stage"


def test_routes_teamwork_to_relationship_structure():
    dec = route_script("高效的团队协作不是所有人做同样的事，而是明确角色分工、建立上下游沟通机制与共同目标，让伙伴之间能力互补。")
    assert dec.strategy == "relationship_structure"
    assert dec.primary_tool.name == "manim_sky_structure"
    assert dec.primary_tool.motif == "build_relationship_graph"
    assert "build_relationship_graph" in dec.recommended_motifs


def test_routes_cognitive_error_to_contextual_demonstration():
    dec = route_script("当别人批评我们时，我们很容易因为情绪和语气产生认知错误；在深信不疑的场景下，确认偏误会让我们忽略反面证据。")
    assert dec.strategy == "contextual_demonstration"
    assert dec.primary_tool.name == "manim_sky_context"
    assert dec.primary_tool.motif == "build_selective_filter"
    assert "build_selective_filter" in dec.recommended_motifs


def test_routes_tech_iteration_to_state_transition():
    dec = route_script("这次技术迭代把流水线从 v1 单线程重构升级为 v2 多核并发，再到 v3 零拷贝推流，完成了系统架构的完整状态变化。")
    assert dec.strategy == "state_transition"
    assert dec.primary_tool.name == "manim_sky_state"
    assert dec.primary_tool.motif == "build_state_transition"
    assert "build_state_transition" in dec.recommended_motifs


def test_empty_script_raises_fatal_task_error():
    with pytest.raises(FatalTaskError):
        route_script("   ")


def test_execute_with_recovery_retries_transient_error_and_succeeds():
    dec = route_script("讲复利和指数增长曲线。")
    calls = []

    def flaky_primary(tool, attempt):
        calls.append((tool.name, attempt))
        if attempt == 1:
            raise LayoutOverflowError("label overflow on first try")
        return {"video": "ok.mov", "attempt": attempt}

    report = execute_with_recovery(dec, {
        dec.primary_tool.name: flaky_primary,
        "manim_auto_sky": lambda t, a: "fallback",
        "cairo_native_stage": lambda t, a: None,
    })
    assert report.final_status == "succeeded"
    assert report.degraded is False
    assert report.selected_tool == dec.primary_tool.name
    assert len(report.attempts) == 2
    assert report.attempts[0].recovery_action == "retry_same_tool"
    assert report.attempts[1].status == "succeeded"


def test_execute_with_recovery_degrades_after_primary_exhausted():
    dec = route_script("团队协作和角色分工决定了组织效率。")

    def broken_primary(tool, attempt):
        raise RuntimeError("manim render crashed")

    report = execute_with_recovery(dec, {
        dec.primary_tool.name: broken_primary,
        "manim_auto_sky": lambda t, a: "auto_sky.mov",
        "cairo_native_stage": lambda t, a: None,
    })
    assert report.final_status == "degraded"
    assert report.degraded is True
    assert report.selected_tool == "manim_auto_sky"
    assert report.artifact == "auto_sky.mov"
    assert [a.status for a in report.attempts] == ["failed", "failed", "succeeded"]


def test_execute_with_recovery_skips_retry_when_tool_unavailable():
    dec = route_script("技术迭代从 v1 演进到 v3 架构升级。")
    primary_calls = []

    def missing_binary(tool, attempt):
        primary_calls.append(attempt)
        raise ToolUnavailableError("manim not installed")

    report = execute_with_recovery(dec, {
        dec.primary_tool.name: missing_binary,
        "manim_auto_sky": lambda t, a: (_ for _ in ()).throw(ToolUnavailableError("still no manim")),
        "cairo_native_stage": lambda t, a: "native_cairo",
    })
    assert primary_calls == [1], "tool_unavailable should skip retries and degrade immediately"
    assert report.final_status == "degraded"
    assert report.selected_tool == "cairo_native_stage"
    assert report.artifact == "native_cairo"


def test_execute_with_recovery_aborts_immediately_on_fatal_error():
    dec = route_script("认知错误与确认偏误。")
    fallback_called = False

    def fatal_primary(tool, attempt):
        raise FatalTaskError("data redline violated")

    def fb(tool, attempt):
        nonlocal fallback_called
        fallback_called = True
        return "should_not_run"

    report = execute_with_recovery(dec, {
        dec.primary_tool.name: fatal_primary,
        "manim_auto_sky": fb,
        "cairo_native_stage": fb,
    })
    assert report.final_status == "aborted"
    assert report.selected_tool is None
    assert fallback_called is False
    assert report.attempts[0].recovery_action == "abort"


def test_plan_episode_and_cli_route_command(tmp_path, capsys):
    ep = tmp_path / "ep"
    ep.mkdir()
    board = {
        "title": "复利与协作",
        "shots": [
            {"id": 1, "narration": "复利是指数增长曲线，过了拐点收益会加速放大。", "visual": "增长曲线向上加速"},
            {"id": 2, "narration": "团队协作需要清晰分工与伙伴互补。", "visual": "多角色协同网络"},
        ],
    }
    (ep / "storyboard.json").write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    payload = plan_episode(ep, lang="zh")
    assert (ep / "robot2/review/orchestration_plan_zh.json").is_file()
    assert payload["shots"][0]["strategy"] == "curve_and_data"
    assert payload["shots"][1]["strategy"] == "relationship_structure"

    rc = cli_main(["route", "--text", "技术迭代从 v1 重构升级到 v3 流水线", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["episode"]["strategy"] == "state_transition"
    assert out["episode"]["primary_tool"]["name"] == "manim_sky_state"


def test_prepare_sky_overlay_degrades_gracefully_and_writes_recovery_trace(tmp_path, monkeypatch):
    from robotfilm import manim_selector

    ep = tmp_path / "ep"
    (ep / "robot2").mkdir(parents=True)
    # Deliberately point to a missing bespoke script to trigger recovery
    beats = SimpleNamespace(
        MANIM_SKY_OVERLAY={"zh": {"script": "robot2/missing_sky.py", "scene": "SkyExplainFull"}},
        MANIM_AUTO=False,
    )
    timeline = {"duration": 5.0, "shots": [{"id": 1, "start": 0.0, "end": 5.0, "narration": "技术迭代重构流水线"}]}
    storyboard = {"shots": [{"id": 1, "narration": "技术迭代重构流水线", "diagram_zh": {"kind": "flow", "title": "迭代", "labels": ["v1", "v2"]}}]}

    fake_auto_mov = ep / "robot2/manim/sky_zh/auto_fallback.mov"
    fake_auto_mov.parent.mkdir(parents=True)
    fake_auto_mov.write_bytes(b"fake-mov")

    monkeypatch.setattr(manim_selector, "_manim_bin", lambda: "/usr/bin/true")
    monkeypatch.setattr(manim_selector, "_render_auto_sky", lambda *a, **kw: fake_auto_mov)

    result = manim_selector.prepare_sky_overlay(ep, beats, "zh", timeline=timeline, storyboard=storyboard)
    assert result is not None
    assert result["video"] == fake_auto_mov
    trace = json.loads((ep / "robot2/review/sky_recovery_zh.json").read_text(encoding="utf-8"))
    assert trace["final_status"] == "degraded"
    assert trace["selected_tool"] == "manim_auto_sky"
    assert trace["strategy"] == "state_transition"


def test_multi_act_mixed_strategy_routing_within_one_script():
    mixed = (
        "面对批评时，我们很容易被对方的语气激怒而犯下认知错误。\n\n"
        "但长期来看，每天进步1%的复利效应会在拐点之后带来指数级收益曲线。\n\n"
        "而在大项目里，真正决定成败的是团队协作、角色分工和伙伴互补。\n\n"
        "通过不断的技术迭代，我们的流水线从 v1 串行重构升级到了 v3 零拷贝架构。"
    )
    dec = route_script(mixed)
    assert len(dec.acts) == 4
    assert [a.strategy for a in dec.acts] == [
        "contextual_demonstration",
        "curve_and_data",
        "relationship_structure",
        "state_transition",
    ]
    assert [a.motif for a in dec.acts] == [
        "build_selective_filter",
        "build_growth_curve",
        "build_relationship_graph",
        "build_state_transition",
    ]


def test_hybrid_llm_routing_handles_metaphors_and_falls_back_on_error(monkeypatch):
    from vagent.llm import client as llm_client
    from vagent.orchestrator import _LLMActChoice, _LLMRouteOutput

    metaphor = "一颗小雪球从山顶滚下来，起初几乎看不见变化，越到后面越势不可挡。"

    # 1. Online LLM understands the metaphor even without explicit keywords
    monkeypatch.setattr(
        llm_client,
        "structured",
        lambda *a, **kw: _LLMRouteOutput(
            primary_strategy="curve_and_data",
            confidence=0.94,
            rationale="雪球越滚越大是典型的非线性复利隐喻，适合指数增长曲线动画。",
            acts=[_LLMActChoice(act_index=1, strategy="curve_and_data", rationale="非线性累积隐喻")],
        ),
    )
    dec_llm = route_script(metaphor, mode="auto", allow_llm=True, config={"llm": {"provider": "codex_cli"}})
    assert dec_llm.routing_source == "llm_structured"
    assert dec_llm.strategy == "curve_and_data"
    assert dec_llm.primary_tool.name == "manim_sky_curve"

    # 2. When CLI LLM fails, silently falls back to offline rule heuristic
    def _boom(*a, **kw):
        raise llm_client.LLMError("offline")

    monkeypatch.setattr(llm_client, "structured", _boom)
    dec_fb = route_script(metaphor, mode="auto", allow_llm=True, config={"llm": {"provider": "codex_cli"}})
    assert dec_fb.routing_source == "rule_fallback"
    assert dec_fb.strategy == "curve_and_data"  # "雪球" still hits curve_and_data offline


def test_tool_registry_resolves_chains_and_health():
    from vagent.tools import default_registry

    reg = default_registry()
    health = reg.health_snapshot()
    assert health["cairo_native_stage"].available is True
    assert "remotion_sky_stage" in health
    state_chain = [d.name for d in reg.resolve_chain("state_transition")]
    assert state_chain == ["manim_sky_state", "broll_evidence_clip", "manim_auto_sky", "cairo_native_stage"]


def test_bounded_surgical_repair_fixes_missing_import_and_trips_circuit_breaker(tmp_path):
    from vagent.orchestrator import ToolRenderError
    from vagent.repair import deterministic_manim_repair

    # Case 1: deterministic repair injects missing `from manim import *` and succeeds on attempt 2
    bad_script = tmp_path / "manim_sky_zh.py"
    bad_script.write_text("class SkyExplainFull(Scene):\n    pass\n", encoding="utf-8")
    dec = route_script("复利指数增长曲线。")

    def _run_primary(_tool, _attempt):
        src = bad_script.read_text(encoding="utf-8")
        if "from manim import" not in src:
            raise ToolRenderError(
                "manim failed",
                stderr_tail="NameError: name 'Scene' is not defined",
                script_path=bad_script,
            )
        return "repaired.mov"

    report = execute_with_recovery(
        dec,
        {
            dec.primary_tool.name: _run_primary,
            "manim_auto_sky": lambda t, a: "fallback.mov",
            "cairo_native_stage": lambda t, a: None,
        },
        repair_fn=deterministic_manim_repair,
        script_path=bad_script,
        max_repair_rounds=2,
    )
    assert report.final_status == "succeeded"
    assert report.degraded is False
    assert report.repair_rounds_used == 1
    assert report.attempts[0].recovery_action == "surgical_repair"
    assert "from manim import *" in bad_script.read_text(encoding="utf-8")

    # Case 2: circuit breaker stops runaway repair after max_repair_rounds=2 and degrades cleanly
    from vagent.repair import RepairOutcome

    repair_calls = []

    def _useless_repair(ctx):
        repair_calls.append(ctx.attempt)
        return RepairOutcome(applied=True, method="stub", summary="tweaked line")

    report2 = execute_with_recovery(
        dec,
        {
            dec.primary_tool.name: lambda t, a: (_ for _ in ()).throw(ToolRenderError("still broken", stderr_tail="boom")),
            "manim_auto_sky": lambda t, a: "safe_auto.mov",
            "cairo_native_stage": lambda t, a: None,
        },
        repair_fn=_useless_repair,
        max_repair_rounds=2,
    )
    assert len(repair_calls) == 2, "circuit breaker must stop after max_repair_rounds=2"
    assert report2.final_status == "degraded"
    assert report2.selected_tool == "manim_auto_sky"
    assert report2.repair_rounds_used == 2


def test_act_level_motif_refinement_routes_decoupled_manim_kit_motifs():
    script = (
        "什么是复利？它不是一次性的回报，而是收益继续产生新的收益。\n\n"
        "每一轮周期里，本金产生收益后立刻再投资，形成正反馈闭环循环运转。\n\n"
        "同样一万元假设年化10%，单利 vs 复利二十年后的双曲线增长差距达到两倍以上。\n\n"
        "就像从山坡滚下的雪球，越滚越大，表面积越大粘住的新雪越多。\n\n"
        "在成长中，每天刻意练习让知识与旧经验彼此连接，形成知识网络与能力跃迁。"
    )
    dec = route_script(script)
    assert len(dec.acts) == 5
    motifs = [a.motif for a in dec.acts]
    assert motifs == [
        "build_layer_sprout",
        "build_causal_loop",
        "build_dual_curve_data",
        "build_rolling_snowball",
        "build_knowledge_network",
    ]
    assert "build_dual_curve_data" in dec.recommended_motifs
    assert "build_rolling_snowball" in dec.recommended_motifs


def test_route_a_hyperframes_distilled_motifs_branching_and_correction():
    script = (
        "假设本金1万元年化10%，单利 vs 复利三十年双曲线对比差距高达四倍。\n\n"
        "这种结构思维不仅适用于组织分工，也适用于个人成长的双重分支延伸与拆解。\n\n"
        "认知误区里，本质不只是持续积累，而是让积累本身产生新的积累。"
    )
    dec = route_script(script)
    assert len(dec.acts) == 3
    assert [a.motif for a in dec.acts] == [
        "build_dual_curve_data",
        "build_branching_tree",
        "build_cursor_correction",
    ]


def test_spatial_reflow_checklist_routes_on_action_takeaway_acts():
    script = (
        "团队协作要想减少内耗，必须先把以下三条原则变成可执行的行动清单。\n\n"
        "在关键决策场景下，做到这三点核心原则才能守住底线。"
    )
    dec = route_script(script)
    assert len(dec.acts) == 2
    assert [a.motif for a in dec.acts] == [
        "build_spatial_reflow_checklist",
        "build_spatial_reflow_checklist",
    ]


def test_distance_compress_and_recharge_breather_routing_and_sfx_resolution():
    from types import SimpleNamespace
    from robotfilm.robot_story import _resolve_sfx_events

    script = (
        "AI 迭代工具可以缩短从想法到成果的距离，但替代不了对质量的持续打磨。\n\n"
        "在持续高压情绪下，也要学会休息慢下来，让热情续航走得更远。"
    )
    dec = route_script(script)
    assert [a.motif for a in dec.acts] == [
        "build_distance_compress_meters",
        "build_recharge_breather",
    ]

    tl = {
        "duration": 15.0,
        "shots": [
            {"id": 1, "act": "a1", "start": 0.0, "end": 5.0},
            {"id": 2, "act": "a2", "start": 5.0, "end": 10.0},
            {"id": 3, "act": "a3", "start": 10.0, "end": 15.0},
        ],
    }
    auto_sfx = _resolve_sfx_events(SimpleNamespace(), tl, "zh")
    assert len(auto_sfx) == 3
    assert [e[1] for e in auto_sfx] == ["pop", "whoosh-short", "chime"]

    # Works even when shots have NO `act` or `diagram` fields at all!
    bare_tl = {
        "duration": 30.0,
        "shots": [
            {"id": 1, "start": 0.0, "end": 10.0},
            {"id": 2, "start": 10.0, "end": 22.0},
            {"id": 3, "start": 22.0, "end": 30.0},
        ],
    }
    bare_sfx = _resolve_sfx_events(SimpleNamespace(), bare_tl, "zh")
    assert len(bare_sfx) >= 3
    assert bare_sfx[-1][1] == "chime"

    custom = _resolve_sfx_events(SimpleNamespace(SFX_EVENTS={"zh": [(3.5, "click", 0.2)]}), tl, "zh")
    assert custom == [(3.5, "click", 0.2)]
    assert _resolve_sfx_events(SimpleNamespace(MICRO_SFX=False), tl, "zh") == []


def test_auto_extracts_beat_synced_sfx_from_manim_sky_script_and_normalizes_volume(tmp_path):
    from types import SimpleNamespace
    import numpy as np
    from robotfilm.robot_story import _resolve_sfx_events
    from vagent.audio.mix import _render_sfx_bed, SR

    ep = tmp_path / "ep"
    (ep / "robot2").mkdir(parents=True)
    sky = ep / "robot2/manim_sky_zh.py"
    sky.write_text(
        'self.fade_in_panel(at=1.50, run_time=0.45)\n'
        'self.sync_to(12.0)\n'
        'self.fade_out_act(grp, before_t=12.5, run_time=0.45)\n'
        'self.sync_to(15.0)\n'
        'self.play(cc["progress"].animate.set_value(1.0), run_time=4.0)\n'
        'self.sync_to(22.0)\n'
        'self.go(comp["reflow_to_dock"](), run_time=0.75)\n'
        'self.sync_to(24.0)\n'
        'self.go(comp["enter_row"](0), run_time=0.42)\n'
        'self.sync_to(26.0)\n'
        'self.go(comp["enter_row"](2), run_time=0.42)\n',
        encoding="utf-8",
    )
    beats = SimpleNamespace(MANIM_SKY_OVERLAY={"zh": {"script": "robot2/manim_sky_zh.py"}})
    tl = {"duration": 30.0, "shots": [{"id": 1, "start": 0.0, "end": 30.0}]}
    events = _resolve_sfx_events(beats, tl, "zh", folder=ep)
    names = [e[1] for e in events]
    assert "pop" in names
    assert "whoosh-short" in names
    assert "click" in names
    assert "chime" in names

    # Peak normalization + soft LPF guarantees quiet chime.mp3 reaches clear audible level (~0.186 peak at gain=0.26)
    bed, _ = _render_sfx_bed([(0.5, "chime", 0.26)], int(3.5 * SR), tmp_path / "work")
    assert float(np.max(np.abs(bed))) > 0.16


def test_visual_metaphor_first_motifs_are_registered_routed_and_sfx_extracted(tmp_path):
    from types import SimpleNamespace
    import robotfilm.manim_kit as mk
    from robotfilm.robot_story import _resolve_sfx_events

    expected = (
        "iceberg_reveal",
        "shock_yield_curve",
        "particle_sieve",
        "spotlight_defocus",
        "scale_distortion",
        "direct_vs_detour",
        "dot_matrix_budget",
        "choice_bifurcation",
        "perspective_morph",
        "balance_fulcrum",
    )
    for name in expected:
        assert name in mk.MOTIFS
        assert name in mk.METAPHOR_MOTIFS
        assert callable(getattr(mk, f"build_{name}"))

    # Act-level semantic metaphor routing (Plan A + C: concrete domain-native primitives first)
    cases = [
        ("选举会改变谁来处理问题，却不会让深层问题自动消失。", "build_iceberg_reveal"),
        ("如果财政争执引发偿付疑虑，投资者会要求更高的风险补偿，推高短期国债收益率。", "build_shock_yield_curve"),
        ("最终仍然需要通过事实、数据和实践来检验，去伪存真。", "build_particle_sieve"),
        ("专注就是让不重要的噪音和干扰全部失焦。", "build_spotlight_defocus"),
        ("很多时候你只是在灾难化想象，多年以后创伤只是一道疤痕。", "build_scale_distortion"),
        ("与其绕弯解释，不如用画面直达本质。", "build_direct_vs_detour"),
        ("人生只有四千周，珍惜有限时间。", "build_dot_matrix_budget"),
        ("人生是选择出来的，今天的选择会分叉出不同的未来路径。", "build_choice_bifurcation"),
        ("换个视角看问题，逻辑严密也不一定代表没有立场差异。", "build_perspective_morph"),
        ("借助 AI 提高效率，但保持平衡不把判断责任交给 AI。", "build_balance_fulcrum"),
    ]
    for sample, want_motif in cases:
        dec = route_script(sample)
        assert dec.acts[0].motif == want_motif, (sample, dec.acts[0].motif, want_motif)

    # Automatic Micro-SFX extraction for concrete + visual-metaphor tracker animations
    ep = tmp_path / "ep_metaphor"
    (ep / "robot2").mkdir(parents=True)
    sky = ep / "robot2/manim_sky_zh.py"
    sky.write_text(
        'self.fade_in_panel(at=1.50, run_time=0.45)\n'
        'self.sync_to(3.0)\n'
        'self.go(m0["reveal"].animate.set_value(1.0), run_time=2.2)\n'
        'self.sync_to(8.0)\n'
        'self.go(m1["shock"].animate.set_value(1.0), run_time=2.4)\n'
        'self.sync_to(14.0)\n'
        'self.go(m2["flow"].animate.set_value(1.0), run_time=2.0)\n'
        'self.sync_to(19.0)\n'
        'self.go(m3["stage"].animate.set_value(1.0), run_time=1.5)\n'
        'self.sync_to(24.0)\n'
        'self.go(m4["tilt"].animate.set_value(0.0), run_time=2.0)\n',
        encoding="utf-8",
    )
    beats = SimpleNamespace(MANIM_SKY_OVERLAY={"zh": {"script": "robot2/manim_sky_zh.py"}})
    tl = {"duration": 30.0, "shots": [{"id": 1, "start": 0.0, "end": 30.0}]}
    events = _resolve_sfx_events(beats, tl, "zh", folder=ep)
    names = [e[1] for e in events]
    assert "whoosh-short" in names
    assert "impact-bass-1" in names
    assert "chime" in names
    assert len(events) >= 6


def test_cinema_95_living_helpers_kinetic_transitions_and_sfx(tmp_path):
    from types import SimpleNamespace
    import robotfilm.manim_kit as mk
    from robotfilm.robot_story import _resolve_sfx_events

    assert callable(mk.soft_stage_backdrop)
    assert callable(mk.living_pulse_dot)
    assert callable(mk.living_beacon)
    assert callable(mk.living_sheen_sweep)
    assert callable(mk.living_ambient_dust)
    assert callable(mk.living_glow_pulse)
    assert hasattr(mk.SkyStageScene, "slide_out_act")
    assert hasattr(mk.SkyStageScene, "slide_in_act")
    assert hasattr(mk.SkyStageScene, "dive_out_act")
    assert hasattr(mk.SkyStageScene, "_pause_living_updaters")

    ep = tmp_path / "ep_cinema"
    (ep / "robot2").mkdir(parents=True)
    sky = ep / "robot2/manim_sky_zh.py"
    sky.write_text(
        'self.fade_in_panel(at=1.50, run_time=0.45, style="soft")\n'
        'self.sync_to(5.0)\n'
        'self.dive_out_act(g1, before_t=7.2)\n'
        'self.slide_in_act(g2, direction="right")\n'
        'self.sync_to(10.0)\n'
        'self.go(m["shock"].animate.set_value(1.0), run_time=2.2)\n'
        'self.slide_out_act(g2, before_t=15.0, direction="left")\n',
        encoding="utf-8",
    )
    beats = SimpleNamespace(MANIM_SKY_OVERLAY={"zh": {"script": "robot2/manim_sky_zh.py"}})
    tl = {"duration": 18.0, "shots": [{"id": 1, "start": 0.0, "end": 18.0}]}
    events = _resolve_sfx_events(beats, tl, "zh", folder=ep)
    names = [e[1] for e in events]
    assert "pop" in names
    assert "impact-bass-1" in names
    assert names.count("whoosh-short") >= 2


def test_voice_aware_micro_sfx_ducking_attenuates_during_speech(tmp_path):
    import numpy as np
    from vagent.audio.mix import _render_sfx_bed, SR

    n = int(2.5 * SR)
    events = [(0.8, "pop", 0.30)]
    silent_voice = np.zeros(n, dtype=np.float32)
    t_arr = np.arange(n, dtype=np.float32) / SR
    active_voice = (0.18 * np.sin(2 * np.pi * 220.0 * t_arr)).astype(np.float32)

    bed_quiet, _ = _render_sfx_bed(events, n, tmp_path / "q", voice=silent_voice, duck_db=3.0)
    bed_ducked, _ = _render_sfx_bed(events, n, tmp_path / "d", voice=active_voice, duck_db=3.0)
    rms_q = float(np.sqrt(np.mean(bed_quiet ** 2)))
    rms_d = float(np.sqrt(np.mean(bed_ducked ** 2)))
    assert rms_q > 0.0
    ratio = rms_d / rms_q
    # -3 dB is ~0.708; allow envelope attack tolerance in [0.62, 0.82]
    assert 0.62 <= ratio <= 0.82, f"expected ~-3dB SFX ducking during speech, got ratio={ratio:.3f}"


def test_codex_readiness_soft_default_and_shift_list_auto_repair(tmp_path):
    import inspect
    import robotfilm.manim_kit as mk
    from vagent.repair import FailureContext, deterministic_manim_repair

    # Soft borderless backdrop + ambient dust are now the out-of-the-box defaults for any agent (Codex/Claude/AGY)
    assert inspect.signature(mk.frosted_panel).parameters["style"].default == "soft"
    sig = inspect.signature(mk.SkyStageScene.fade_in_panel)
    assert sig.parameters["style"].default == "soft"
    assert sig.parameters["ambient_dust"].default is True

    # Auto-repair catches Python list `shift=[...]` in FadeIn/FadeOut automatically
    bad = tmp_path / "manim_sky_zh.py"
    bad.write_text('from manim import FadeIn\nself.play(FadeIn(mob, shift=[0.0, 0.18, 0.0]))\n', encoding="utf-8")
    ctx = FailureContext(
        tool_name="manim_sky_structure",
        error_kind="tool_render_error",
        error_message="ValueError: operands could not be broadcast together with shapes (32,3) (0,)",
        stderr_tail="faded_mobject.shift(self.shift_vector * direction_modifier)",
        script_path=bad,
    )
    res = deterministic_manim_repair(ctx)
    assert res.applied is True
    fixed = bad.read_text(encoding="utf-8")
    assert "shift=np.array([0.0, 0.18, 0.0])" in fixed
    assert "import numpy as np" in fixed






