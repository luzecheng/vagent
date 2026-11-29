"""Declarative Tool Registry with live health checks and strategy capability matching.

Tools declare what narrative strategies they serve, what verified motifs they
expose, which fallback tool comes next, and how to verify their local runtime
dependencies.  Adding a new heterogeneous renderer (e.g. Remotion, HTML/CSS
cards, or B-roll capture) requires registering one ``ToolAdapter`` here instead
of scattering ``if/else`` branches across the orchestrator.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
from typing import Callable, Literal

from pydantic import BaseModel, Field

EngineKind = Literal["manim", "cairo", "remotion", "hyperframes", "broll", "tts"]


class ToolHealth(BaseModel):
    name: str
    engine: EngineKind
    available: bool
    detail: str = ""


class ToolDescriptor(BaseModel):
    name: str
    engine: EngineKind
    kind: Literal["manim_bespoke", "manim_auto", "cairo_stage", "remotion_stage", "hyperframes_stage", "broll", "tts"]
    strategies: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    fallback_to: list[str] = Field(default_factory=list)
    cost_tier: Literal["free_local", "cpu_heavy", "llm_assisted"] = "free_local"
    description: str = ""


@dataclass
class ToolAdapter:
    descriptor: ToolDescriptor
    health_check: Callable[[], ToolHealth] = field(default=lambda: ToolHealth(name="unknown", engine="cairo", available=True))


def _manim_bin() -> str | None:
    configured = os.environ.get("MANIM_BIN")
    candidates = [configured] if configured else []
    candidates.extend([
        "/Users/luzhongliang/manim_project/.venv/bin/manim",
        shutil.which("manim"),
    ])
    for cand in candidates:
        if cand and Path(cand).is_file() and os.access(cand, os.X_OK):
            return cand
    return None


def _check_manim(name: str) -> ToolHealth:
    path = _manim_bin()
    return ToolHealth(
        name=name,
        engine="manim",
        available=bool(path),
        detail=path or "manim binary not found in MANIM_BIN, ~/manim_project/.venv, or PATH",
    )


def _check_ffmpeg(name: str, engine: EngineKind = "broll") -> ToolHealth:
    path = shutil.which("ffmpeg")
    return ToolHealth(
        name=name,
        engine=engine,
        available=bool(path),
        detail=path or "ffmpeg not found in PATH",
    )


def _check_remotion(name: str) -> ToolHealth:
    npx = shutil.which("npx")
    remotion_dir = os.environ.get("VAGENT_REMOTION_DIR", "").strip()
    available = bool(npx and remotion_dir and Path(remotion_dir).is_dir())
    detail = remotion_dir if available else "optional heterogeneous backend (set VAGENT_REMOTION_DIR to enable)"
    return ToolHealth(name=name, engine="remotion", available=available, detail=detail)


def _check_hyperframes(name: str) -> ToolHealth:
    node = shutil.which("node")
    env_cli = os.environ.get("VAGENT_HYPERFRAMES_CLI", "").strip()
    plugin_cli = Path.home() / ".gemini/antigravity-cli/skills/hyperframes/scripts/plugin-cli.mjs"
    hf_bin = shutil.which("hyperframes")
    if env_cli and Path(env_cli).expanduser().is_file():
        return ToolHealth(name=name, engine="hyperframes", available=True, detail=env_cli)
    if node and plugin_cli.is_file():
        return ToolHealth(name=name, engine="hyperframes", available=True, detail=str(plugin_cli))
    if hf_bin:
        return ToolHealth(name=name, engine="hyperframes", available=True, detail=hf_bin)
    return ToolHealth(
        name=name,
        engine="hyperframes",
        available=False,
        detail="optional ～GRACE backend (install hyperframes CLI or set VAGENT_HYPERFRAMES_CLI)",
    )


class ToolRegistry:
    """Central registry of visual/rendering tools with health inspection and chain resolution."""

    def __init__(self) -> None:
        self._adapters: dict[str, ToolAdapter] = {}

    def register(self, adapter: ToolAdapter) -> None:
        self._adapters[adapter.descriptor.name] = adapter

    def get(self, name: str) -> ToolAdapter | None:
        return self._adapters.get(name)

    def descriptors(self) -> list[ToolDescriptor]:
        return [a.descriptor for a in self._adapters.values()]

    def health_snapshot(self) -> dict[str, ToolHealth]:
        return {name: adapter.health_check() for name, adapter in self._adapters.items()}

    def primary_for_strategy(self, strategy: str) -> ToolDescriptor:
        for adapter in self._adapters.values():
            desc = adapter.descriptor
            if desc.kind == "manim_bespoke" and strategy in desc.strategies:
                return desc
        for adapter in self._adapters.values():
            if strategy in adapter.descriptor.strategies:
                return adapter.descriptor
        return self._adapters["cairo_native_stage"].descriptor

    def resolve_chain(self, strategy: str, preferred_primary: str | None = None) -> list[ToolDescriptor]:
        """Return ordered [primary, fallback1, fallback2, ...] descriptors for ``strategy``."""
        primary = (
            self._adapters[preferred_primary].descriptor
            if preferred_primary and preferred_primary in self._adapters
            else self.primary_for_strategy(strategy)
        )
        chain: list[ToolDescriptor] = [primary]
        seen = {primary.name}
        queue = list(primary.fallback_to)
        while queue:
            nxt = queue.pop(0)
            if nxt in seen or nxt not in self._adapters:
                continue
            seen.add(nxt)
            desc = self._adapters[nxt].descriptor
            chain.append(desc)
            queue.extend(desc.fallback_to)
        return chain


def default_registry() -> ToolRegistry:
    """Build Vagent's standard local-first ToolRegistry."""
    reg = ToolRegistry()

    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="manim_sky_curve",
            engine="manim",
            kind="manim_bespoke",
            strategies=["curve_and_data"],
            motifs=[
                "build_growth_curve",
                "build_shock_yield_curve",
                "build_dual_curve_data",
                "build_rolling_snowball",
                "build_dot_matrix_budget",
                "build_scale_distortion",
                "build_layer_sprout",
                "build_cursor_correction",
                "build_ratio_ruin_bar",
                "build_compare_gauges",
            ],
            fallback_to=["manim_auto_sky", "cairo_native_stage"],
            cost_tier="free_local",
            description="Manim 冲击拉升收益率曲线、数据驱动双曲线对比、滚雪球累积类比、有限点阵消逝与比例风险条动画（1000×600 高对比月下舞台）",
        ),
        health_check=lambda: _check_manim("manim_sky_curve"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="manim_sky_structure",
            engine="manim",
            kind="manim_bespoke",
            strategies=["relationship_structure"],
            motifs=[
                "build_relationship_graph",
                "build_iceberg_reveal",
                "build_choice_bifurcation",
                "build_balance_fulcrum",
                "build_branching_tree",
                "build_spatial_reflow_checklist",
                "build_perspective_morph",
                "build_knowledge_network",
                "build_foundation_plinth",
                "build_two_axis_quadrant",
                "build_dual_pillars_banner",
            ],
            fallback_to=["manim_auto_sky", "cairo_native_stage"],
            cost_tier="free_local",
            description="Manim 冰山潜行结构、选择分叉扇面、物理平衡天平、节点拓扑关系网、分支树与灵动空间回流清单",
        ),
        health_check=lambda: _check_manim("manim_sky_structure"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="manim_sky_context",
            engine="manim",
            kind="manim_bespoke",
            strategies=["contextual_demonstration"],
            motifs=[
                "build_selective_filter",
                "build_iceberg_reveal",
                "build_particle_sieve",
                "build_shock_yield_curve",
                "build_spotlight_defocus",
                "build_scale_distortion",
                "build_perspective_morph",
                "build_direct_vs_detour",
                "build_dot_matrix_budget",
                "build_choice_bifurcation",
                "build_balance_fulcrum",
                "build_cursor_correction",
                "build_spatial_reflow_checklist",
                "build_recharge_breather",
                "build_fork_stress_test",
                "build_checklist_cards",
            ],
            fallback_to=["manim_auto_sky", "cairo_native_stage"],
            cost_tier="free_local",
            description="Manim 黄金混编引擎（冰山潜行、粒子筛网、冲击拉升曲线、光学失焦、空间回流清单与光标改写，严禁无语义抽象贴标签）",
        ),
        health_check=lambda: _check_manim("manim_sky_context"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="manim_sky_state",
            engine="manim",
            kind="manim_bespoke",
            strategies=["state_transition"],
            motifs=[
                "build_state_transition",
                "build_shock_yield_curve",
                "build_iceberg_reveal",
                "build_particle_sieve",
                "build_direct_vs_detour",
                "build_choice_bifurcation",
                "build_causal_loop",
                "build_distance_compress_meters",
                "build_spatial_reflow_checklist",
                "build_three_step_loop",
                "build_repeated_game_tracks",
            ],
            fallback_to=["broll_evidence_clip", "manim_auto_sky", "cairo_native_stage"],
            cost_tier="free_local",
            description="Manim 状态机迁移、四站正反馈因果闭环与版本迭代演进动画",
        ),
        health_check=lambda: _check_manim("manim_sky_state"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="broll_evidence_clip",
            engine="broll",
            kind="broll",
            strategies=["state_transition", "curve_and_data"],
            motifs=["terminal_capture", "pytest_green", "cpu_probe"],
            fallback_to=["manim_auto_sky", "cairo_native_stage"],
            cost_tier="free_local",
            description="真实终端/测试/性能 B-roll 片段叠加（robotfilm/broll.py）",
        ),
        health_check=lambda: _check_ffmpeg("broll_evidence_clip", "broll"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="hyperframes_stage",
            engine="hyperframes",
            kind="hyperframes_stage",
            strategies=["curve_and_data", "relationship_structure", "contextual_demonstration", "state_transition"],
            motifs=[
                "editorialClipReveal",
                "comboBarTrendChart",
                "branchingTreeReveal",
                "cursorCorrectionBeat",
                "spatialReflowStage",
                "seamBlurExit",
                "bindCaptions",
            ],
            fallback_to=["manim_auto_sky", "cairo_native_stage"],
            cost_tier="free_local",
            description="可选 ～GRACE 全屏编辑风/杂志科普后端（HyperFrames + HFKit，1080×1920，与 Vagent 共享配音与发布流）",
        ),
        health_check=lambda: _check_hyperframes("hyperframes_stage"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="remotion_sky_stage",
            engine="remotion",
            kind="remotion_stage",
            strategies=["curve_and_data", "relationship_structure"],
            motifs=["react_data_card", "ui_flow"],
            fallback_to=["manim_auto_sky", "cairo_native_stage"],
            cost_tier="free_local",
            description="可选异构扩展：Remotion React 透明数据/UI 叠加层（设置 VAGENT_REMOTION_DIR 启用）",
        ),
        health_check=lambda: _check_remotion("remotion_sky_stage"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="manim_auto_sky",
            engine="manim",
            kind="manim_auto",
            strategies=["curve_and_data", "relationship_structure", "contextual_demonstration", "state_transition"],
            motifs=["AutoSkyExplain"],
            fallback_to=["cairo_native_stage"],
            cost_tier="free_local",
            description="确定性安全兜底模板（AutoSkyExplain），定制 Manim 失败时自动接管",
        ),
        health_check=lambda: _check_manim("manim_auto_sky"),
    ))
    reg.register(ToolAdapter(
        descriptor=ToolDescriptor(
            name="cairo_native_stage",
            engine="cairo",
            kind="cairo_stage",
            strategies=["curve_and_data", "relationship_structure", "contextual_demonstration", "state_transition"],
            motifs=[],
            fallback_to=[],
            cost_tier="free_local",
            description="本地原生 Cairo 机器人夜路舞台与字幕层（永不依赖外部渲染器，最终安全底线）",
        ),
        health_check=lambda: ToolHealth(name="cairo_native_stage", engine="cairo", available=True, detail="built-in Cairo"),
    ))
    return reg
