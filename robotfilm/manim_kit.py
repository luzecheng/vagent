"""Pixel-verified semantic Manim component kit for Vagent's below-the-moon sky stage.

Every component is calibrated to the exact portrait overlay geometry:
- Canvas: 1000x600 transparent RGBA (`frame_width=10.0, frame_height=6.0`, 30fps)
- Placement: x=40, y=385 (cleanly below the moon, above the pine hills and robot)
- Frosted glass panel: 9.56 x 5.56 (`x in [-4.78, 4.78]`, `y in [-2.78, 2.78]`)
- Safe content bounds: `x in [-4.45, 4.45]`, `y in [-2.40, 2.45]`

All text labels enforce `max_w` clamping and explicit `(x, y)` positioning so
different AI agents (Antigravity, Codex, Claude Code) produce crisp, aligned,
overflow-free animations on the first render.
"""
from __future__ import annotations

STAGE_PIXEL_WIDTH = 1000
STAGE_PIXEL_HEIGHT = 600
STAGE_FRAME_WIDTH = 10.0
STAGE_FRAME_HEIGHT = 6.0
STAGE_FPS = 30
STAGE_OVERLAY_X = 40
STAGE_OVERLAY_Y = 385

FONT = "Noto Sans CJK SC"

C_RED = "#FF5A6E"
C_MINT = "#34E8B8"
C_GOLD = "#FFD166"
C_WHITE = "#F4F7FB"
C_MUTED = "#B6C7E2"
C_PANEL = "#091126"
C_CARD = "#101B36"
C_BORDER = "#4E6899"

MOTIFS = (
    "compare_gauges",
    "ratio_ruin_bar",
    "two_axis_quadrant",
    "selective_filter",
    "checklist_cards",
    "fork_stress_test",
    "repeated_game_tracks",
    "dual_pillars_banner",
    "three_step_loop",
    "growth_curve",
    "relationship_graph",
    "state_transition",
    "layer_sprout",
    "causal_loop",
    "dual_curve_data",
    "rolling_snowball",
    "knowledge_network",
    "foundation_plinth",
    "branching_tree",
    "cursor_correction",
    "spatial_reflow_checklist",
    "distance_compress_meters",
    "recharge_breather",
    "spotlight_defocus",
    "scale_distortion",
    "direct_vs_detour",
    "dot_matrix_budget",
    "choice_bifurcation",
    "perspective_morph",
    "balance_fulcrum",
    "iceberg_reveal",
    "shock_yield_curve",
    "particle_sieve",
    "spotlight_quote",
    "breaking_ceiling",
    "flywheel_loop",
    "one_way_trapdoor",
    "quantum_interference",
    "qkd_eavesdrop",
    "lattice_shield",
    "pipeline_stages",
)

# Concrete visual-metaphor & physical-mechanism primitives (domain-native, never generic label-slapping)
METAPHOR_MOTIFS = (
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
    "rolling_snowball",
    "dual_curve_data",
    "causal_loop",
    "one_way_trapdoor",
    "quantum_interference",
    "qkd_eavesdrop",
    "lattice_shield",
    "pipeline_stages",
)

import math
import random

try:
    import numpy as np  # type: ignore
    from manim import (  # type: ignore
        AnimationGroup,
        Arc,
        Arrow,
        Axes,
        BLACK,
        BOLD,
        Circle,
        Create,
        DOWN,
        DashedLine,
        Dot,
        DoubleArrow,
        Ellipse,
        FadeIn,
        FadeOut,
        LEFT,
        LaggedStart,
        Line,
        NORMAL,
        ORIGIN,
        Polygon,
        RIGHT,
        RoundedRectangle,
        Scene,
        Text,
        Transform,
        UP,
        VGroup,
        VMobject,
        ValueTracker,
        always_redraw,
        config,
        rate_functions,
    )

    HAS_MANIM = True
except ImportError:  # pragma: no cover - allows importing constants from vagent's non-manim venv
    HAS_MANIM = False
    np = None  # type: ignore
    Scene = object  # type: ignore
    BOLD = "BOLD"
    NORMAL = "NORMAL"


def configure_sky_stage(fps: int = STAGE_FPS) -> None:
    """Apply Vagent's standard 1000x600 transparent Manim render configuration."""
    if not HAS_MANIM:
        raise RuntimeError("manim is required to configure the sky stage")
    config.pixel_width = STAGE_PIXEL_WIDTH
    config.pixel_height = STAGE_PIXEL_HEIGHT
    config.frame_width = STAGE_FRAME_WIDTH
    config.frame_height = STAGE_FRAME_HEIGHT
    config.frame_rate = int(fps)
    config.transparent = True


# ---------------------------------------------------------------------------
# Remotion-Inspired Spring Physics Engine (`spring(damping, stiffness, mass)`)
# ---------------------------------------------------------------------------

def _raw_spring_response(
    tau: float,
    *,
    damping: float = 17.5,
    stiffness: float = 210.0,
    mass: float = 1.0,
) -> float:
    """Analytical damped harmonic oscillator solution x(tau) from 0 -> 1 with zero initial velocity."""
    if tau <= 0.0:
        return 0.0
    m = max(1e-4, float(mass))
    k = max(1e-4, float(stiffness))
    c = max(0.0, float(damping))
    w0 = math.sqrt(k / m)
    zeta = c / (2.0 * math.sqrt(k * m))
    if zeta < 1.0 - 1e-6:
        wd = w0 * math.sqrt(1.0 - zeta * zeta)
        env = math.exp(-zeta * w0 * tau)
        return 1.0 - env * (math.cos(wd * tau) + (zeta / math.sqrt(1.0 - zeta * zeta)) * math.sin(wd * tau))
    if zeta <= 1.0 + 1e-6:
        env = math.exp(-w0 * tau)
        return 1.0 - env * (1.0 + w0 * tau)
    sq = math.sqrt(zeta * zeta - 1.0)
    r1 = -w0 * (zeta - sq)
    r2 = -w0 * (zeta + sq)
    return 1.0 - (r2 * math.exp(r1 * tau) - r1 * math.exp(r2 * tau)) / (r2 - r1)


def spring_eval(
    t: float,
    *,
    damping: float = 17.5,
    stiffness: float = 210.0,
    mass: float = 1.0,
    overshoot_clamping: bool = False,
    settle_s: float | None = None,
) -> float:
    """Evaluate a normalized ``t in [0, 1]`` Remotion-style spring curve with exact endpoint pinning."""
    u = float(t)
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return 1.0
    m = max(1e-4, float(mass))
    k = max(1e-4, float(stiffness))
    c = max(0.0, float(damping))
    w0 = math.sqrt(k / m)
    zeta = c / (2.0 * math.sqrt(k * m))
    if settle_s is None:
        # Auto settle horizon so the spring completes its natural overshoot & settles gracefully by t=1
        eff_decay = max(1.8, min(zeta, 1.0) * w0)
        horizon = max(0.45, min(1.35, 5.4 / eff_decay))
    else:
        horizon = max(0.15, float(settle_s))

    raw = _raw_spring_response(u * horizon, damping=c, stiffness=k, mass=m)
    raw_end = _raw_spring_response(horizon, damping=c, stiffness=k, mass=m)
    val = raw + (1.0 - raw_end) * (u ** 3)
    if overshoot_clamping:
        return max(0.0, min(1.0, val))
    return val


def make_spring(
    *,
    damping: float = 17.5,
    stiffness: float = 210.0,
    mass: float = 1.0,
    overshoot_clamping: bool = False,
    settle_s: float | None = None,
):
    """Create a Manim-compatible ``rate_func(t)`` with Remotion-grade damped spring physics.

    Example::
        my_spring = make_spring(damping=14, stiffness=220, mass=1.0)
        self.go(FadeIn(card, scale=0.84, rate_func=my_spring), run_time=0.65)
    """
    def _rate(t: float) -> float:
        return spring_eval(
            t,
            damping=damping,
            stiffness=stiffness,
            mass=mass,
            overshoot_clamping=overshoot_clamping,
            settle_s=settle_s,
        )

    _rate.__name__ = f"spring_d{damping:g}_k{stiffness:g}_m{mass:g}"
    return _rate


# Ready-to-use physical spring presets (analogous to Remotion's spring configs)
spring_out = make_spring(damping=17.5, stiffness=210.0, mass=1.0, settle_s=0.78)
snappy_spring = make_spring(damping=22.0, stiffness=380.0, mass=0.85, settle_s=0.62)
bouncy_spring = make_spring(damping=12.0, stiffness=220.0, mass=1.0, settle_s=0.95)
gentle_spring = make_spring(damping=24.0, stiffness=144.0, mass=1.0, overshoot_clamping=True, settle_s=0.85)


def spring_pop_in(
    mob,
    *,
    scale_from: float = 0.80,
    shift=None,
    rate_func=None,
):
    """Pop any node, badge, or data card into place with crisp Remotion-style spring overshoot."""
    rf = rate_func or snappy_spring
    if shift is not None:
        return FadeIn(mob, scale=float(scale_from), shift=shift, rate_func=rf)
    return FadeIn(mob, scale=float(scale_from), rate_func=rf)


def spring_stagger(
    mobs,
    *,
    lag_ratio: float = 0.14,
    scale_from: float = 0.82,
    shift=None,
    rate_func=None,
):
    """Staggered Remotion-style spring pop-in across a list/VGroup of cards, nodes, or milestones."""
    rf = rate_func or snappy_spring
    items = list(mobs) if not hasattr(mobs, "submobjects") else (list(mobs.submobjects) or [mobs])
    anims = [spring_pop_in(m, scale_from=scale_from, shift=shift, rate_func=rf) for m in items]
    return LaggedStart(*anims, lag_ratio=float(lag_ratio))


def txt(s: str, size: float = 24, color: str = C_WHITE, weight=BOLD, max_w: float | None = None):
    """Render bold legible text clamped to ``max_w`` so it never overflows cards."""
    m = Text(str(s), font=FONT, font_size=size, color=color, weight=weight)
    if max_w is not None and m.width > max_w and m.width > 0:
        m.scale(max_w / m.width)
    return m


def pill(
    s: str,
    size: float = 20,
    color: str = C_WHITE,
    fill: str = C_CARD,
    fill_opacity: float = 0.90,
    stroke: str = C_BORDER,
    stroke_width: float = 2.2,
    px: float = 0.26,
    py: float = 0.13,
    max_w: float | None = None,
):
    """Auto-sized rounded badge with centered text clamped within ``max_w``."""
    inner = (max_w - px * 2) if max_w is not None else None
    label = txt(s, size=size, color=color, weight=BOLD, max_w=inner)
    box = RoundedRectangle(
        width=label.width + px * 2,
        height=label.height + py * 2,
        corner_radius=0.14,
        fill_color=fill,
        fill_opacity=fill_opacity,
        stroke_color=stroke,
        stroke_width=stroke_width,
    )
    label.move_to(box.get_center())
    return VGroup(box, label)


def header_pill(s: str, color: str = C_GOLD, size: float = 23, max_w: float = 8.6):
    """Standard top-of-panel act title pill at y=2.22."""
    return pill(s, size=size, color=color, stroke=color, max_w=max_w).move_to([0, 2.22, 0])


def footer_pill(
    s: str,
    color: str = C_GOLD,
    fill: str = "#18203B",
    size: float = 20,
    max_w: float = 8.6,
    y: float = -2.06,
    sheen: bool = True,
):
    """Standard bottom-of-panel takeaway ribbon with optional Keynote-style metallic gold sheen."""
    p = pill(s, size=size, color=color, fill=fill, stroke=color, max_w=max_w).move_to([0, y, 0])
    if sheen and HAS_MANIM:
        p.add(living_sheen_sweep(p[0], color=color, period=4.2, opacity=0.22))
    return p


def soft_bloom(mob, color: str = C_GOLD, *, inner_scale: float = 2.6, outer_scale: float = 5.0,
               inner_opacity: float = 0.22, outer_opacity: float = 0.08):
    """Wrap any stroked VMobject with a 2-layer AE-style Deep Glow halo (zero runtime updater cost)."""
    base_w = max(1.5, float(getattr(mob, "stroke_width", 3.0) or 3.0))
    outer = mob.copy().set_fill(opacity=0.0).set_stroke(color=color, width=base_w * outer_scale, opacity=outer_opacity)
    inner = mob.copy().set_fill(opacity=0.0).set_stroke(color=color, width=base_w * inner_scale, opacity=inner_opacity)
    return VGroup(outer, inner, mob)


def _make_clock() -> tuple:
    """Return ``(clock_mob, state)`` whose ``state['t']`` advances deterministically by ``dt`` every frame."""
    state = {"t": 0.0}
    clock_mob = VMobject()

    def _tick(_m, dt):
        state["t"] += float(dt)

    clock_mob.add_updater(_tick)
    return clock_mob, state


def living_pulse_dot(
    start,
    end,
    *,
    color: str = C_GOLD,
    speed: float = 0.55,
    phase: float = 0.0,
    radius: float = 0.055,
):
    """Zero-allocation glowing signal bead continuously gliding from ``start`` to ``end`` during holds."""
    p0 = np.array([float(start[0]), float(start[1]), 0.0])
    p1 = np.array([float(end[0]), float(end[1]), 0.0])
    halo = Circle(radius=radius * 2.3, fill_color=color, fill_opacity=0.0, stroke_width=0).move_to(p0)
    core = Dot(p0, radius=radius, color=color, fill_opacity=0.0)
    grp = VGroup(halo, core).set_z_index(12)
    st = {"t": 0.0}

    def _step(_m, dt):
        st["t"] += float(dt)
        f = (st["t"] * float(speed) + float(phase)) % 1.0
        pos = p0 + (p1 - p0) * f
        env = math.sin(f * math.pi)
        halo.move_to(pos)
        core.move_to(pos)
        halo.set_fill(opacity=0.24 * env)
        core.set_fill(opacity=0.92 * env)

    _step(grp, 0.0)
    grp.add_updater(_step)
    grp._is_living_fx = True
    return grp


def living_beacon(
    pos,
    *,
    color: str = C_RED,
    phase: float = 0.0,
    radius: float = 0.085,
    freq: float = 3.2,
):
    """Zero-allocation breathing pulse beacon (expanding sonar ring + crisp core dot)."""
    p = np.array([float(pos[0]), float(pos[1]), 0.0])
    base_r = max(0.05, float(radius) * 1.65)
    ring = Circle(
        radius=base_r,
        stroke_color=color,
        stroke_width=2.0,
        stroke_opacity=0.55,
        fill_opacity=0.0,
    ).move_to(p)
    core = Dot(p, radius=float(radius), color=color, fill_opacity=0.95)
    grp = VGroup(ring, core).set_z_index(12)
    st = {"t": 0.0}

    def _step(_m, dt):
        st["t"] += float(dt)
        pulse = 0.5 + 0.5 * math.sin(st["t"] * float(freq) + float(phase))
        target_d = 2.0 * (base_r + base_r * 0.95 * pulse)
        if ring.width > 1e-4:
            ring.scale(target_d / ring.width)
        ring.move_to(p)
        ring.set_stroke(opacity=0.68 * (1.0 - 0.68 * pulse))

    _step(grp, 0.0)
    grp.add_updater(_step)
    grp._is_living_fx = True
    return grp


def living_sheen_sweep(
    target_rect,
    *,
    color: str = C_GOLD,
    period: float = 4.2,
    width: float = 0.52,
    opacity: float = 0.20,
    phase: float = 0.12,
):
    """Zero-allocation Keynote-style tilted metallic light ribbon gliding cleanly across ``target_rect``."""
    x_l = float(target_rect.get_left()[0])
    x_r = float(target_rect.get_right()[0])
    y_b = float(target_rect.get_bottom()[1])
    y_t = float(target_rect.get_top()[1])
    h = max(0.20, y_t - y_b)
    w_box = max(0.80, x_r - x_l)
    inset_y = min(0.07, h * 0.12)
    band_w = min(float(width), w_box * 0.16)
    slant = min(0.26, h * 0.30)
    pad_x = min(0.32, w_box * 0.08) + band_w * 0.5 + slant * 0.5
    x_start = x_l + pad_x
    x_end = max(x_start + 0.10, x_r - pad_x)
    cy = 0.5 * (y_b + y_t)

    ribbon = Polygon(
        np.array([-band_w * 0.5 - slant * 0.5, y_b + inset_y, 0.0]),
        np.array([band_w * 0.5 - slant * 0.5, y_b + inset_y, 0.0]),
        np.array([band_w * 0.5 + slant * 0.5, y_t - inset_y, 0.0]),
        np.array([-band_w * 0.5 + slant * 0.5, y_t - inset_y, 0.0]),
        fill_color=color,
        fill_opacity=0.0,
        stroke_width=0,
    ).set_z_index(14)
    st = {"t": 0.0}

    def _step(_m, dt):
        st["t"] += float(dt)
        u = (st["t"] / max(1.2, float(period)) + float(phase)) % 1.0
        sweep_frac = 0.30
        if u < sweep_frac:
            f = rate_functions.smooth(u / sweep_frac)
            cx_now = x_start + (x_end - x_start) * f
            ribbon.move_to([cx_now, cy, 0.0])
            ribbon.set_fill(opacity=float(opacity) * (math.sin(f * math.pi) ** 1.35))
        else:
            ribbon.set_fill(opacity=0.0)

    _step(ribbon, 0.0)
    ribbon.add_updater(_step)
    ribbon._is_living_fx = True
    return ribbon


def living_ambient_dust(count: int = 9, seed: int = 42):
    """Zero-allocation stage-level star-dust motes drifting softly so no frame ever feels dead."""
    rng = random.Random(int(seed))
    palette = (C_GOLD, "#93C5FD", C_MINT, C_WHITE)
    dots = VGroup()
    specs = []
    for i in range(max(1, int(count))):
        x0 = rng.uniform(-4.35, 4.35)
        y0 = rng.uniform(-2.40, 2.40)
        vy = rng.uniform(0.08, 0.16)
        amp = rng.uniform(0.08, 0.22)
        freq = rng.uniform(0.45, 0.95)
        ph = rng.uniform(0.0, math.tau)
        rad = rng.uniform(0.018, 0.036)
        max_op = rng.uniform(0.14, 0.28)
        col = palette[i % len(palette)]
        d = Dot([x0, y0, 0.0], radius=rad, color=col, fill_opacity=max_op * 0.5)
        dots.add(d)
        specs.append((d, x0, y0, vy, amp, freq, ph, max_op))
    dots.set_z_index(1)
    st = {"t": 0.0}

    def _step(_m, dt):
        st["t"] += float(dt)
        t = st["t"]
        for d, x0, y0, vy, amp, freq, ph, max_op in specs:
            y = ((y0 + t * vy + 2.45) % 4.90) - 2.45
            x = x0 + amp * math.sin(t * freq + ph)
            # Smooth vertical edge fade + gentle twinkle so motes never pop in/out
            edge_env = math.sin(((y + 2.45) / 4.90) * math.pi)
            twinkle = 0.62 + 0.38 * math.sin(t * (freq * 2.1) + ph)
            d.move_to([x, y, 0.0])
            d.set_fill(opacity=max_op * edge_env * twinkle)

    _step(dots, 0.0)
    dots.add_updater(_step)
    dots._is_living_fx = True
    return dots


def living_glow_pulse(
    mobject,
    *,
    min_op: float = 0.58,
    max_op: float = 1.0,
    freq: float = 2.2,
    phase: float = 0.0,
    stroke_only: bool = False,
):
    """Attach a zero-allocation breathing opacity pulse directly to an existing Mobject."""
    st = {"t": 0.0}

    def _step(m, dt):
        st["t"] += float(dt)
        op = float(min_op) + (float(max_op) - float(min_op)) * (0.5 + 0.5 * math.sin(st["t"] * float(freq) + float(phase)))
        if stroke_only:
            m.set_stroke(opacity=op)
        else:
            m.set_fill(opacity=op)

    mobject.add_updater(_step)
    mobject._is_living_fx = True
    return mobject


def soft_stage_backdrop():
    """Silky feathered borderless midnight aura that melts seamlessly into the starry night sky (no hard box edge)."""
    layers = VGroup()
    steps = 14
    for i in range(steps):
        f = i / float(steps - 1)  # 0.0 = widest outer feather, 1.0 = inner core
        w = 9.85 - 1.75 * f
        h = 5.85 - 1.75 * f
        cr = 0.98 - 0.42 * f
        # Gentle per-layer alpha that compounds smoothly to ~0.64 in the center without visible ring steps
        op = 0.042 + 0.048 * (f ** 1.2)
        layers.add(RoundedRectangle(
            width=w, height=h, corner_radius=cr,
            fill_color=C_PANEL, fill_opacity=op, stroke_width=0,
        ))
    return layers.set_z_index(0)


def crisp_txt(s: str, *, size: int = 20, color: str = C_WHITE, max_w: float = 8.4, weight: str = "BOLD") -> VGroup:
    """Frameless luminous sky typography with subtle dark outer halo (zero gray box needed over dusk sky)."""
    halo = "#040A18"
    bg = Text(s, font=FONT, font_size=size, color=halo, weight=weight)
    bg.set_stroke(color=halo, width=7, opacity=0.88)
    fg = Text(s, font=FONT, font_size=size, color=color, weight=weight)
    g = VGroup(bg, fg)
    if g.width > max_w:
        g.scale(max_w / g.width)
    return g


def frosted_panel(style: str = "soft"):
    """Standard 9.56x5.56 midnight backdrop (``style='frameless'``/``'none'`` transparent empty group, ``style='soft'`` aura, ``style='card'`` box)."""
    if str(style).lower() in ("frameless", "none", "transparent"):
        return VGroup()
    if str(style).lower() in ("soft", "borderless", "vignette"):
        return soft_stage_backdrop()
    return RoundedRectangle(
        width=9.56,
        height=5.56,
        corner_radius=0.28,
        fill_color=C_PANEL,
        fill_opacity=0.78,
        stroke_color=C_BORDER,
        stroke_width=2.0,
        stroke_opacity=0.72,
    )


class SkyStageScene(Scene):
    """Base Scene with exact timeline sync helpers, kinetic transitions, ambient dust, and midnight glass/soft stages."""

    def setup(self):
        self._t = 0.0
        self._ambient_dust = None

    def go(self, *anims, run_time: float = 0.5, **kwargs):
        rt = max(0.05, float(run_time))
        self.play(*anims, run_time=rt, **kwargs)
        self._t += rt

    def sync_to(self, target_t: float):
        dt = float(target_t) - self._t
        if dt > 0.04:
            self.wait(dt)
            self._t += dt

    def fade_in_panel(
        self,
        at: float = 1.50,
        run_time: float = 0.45,
        style: str = "soft",
        ambient_dust: bool = True,
    ):
        panel = frosted_panel(style=style)
        self.sync_to(at)
        if len(panel) > 0 or not isinstance(panel, VGroup):
            self.go(FadeIn(panel), run_time=run_time)
        if ambient_dust:
            self._ambient_dust = living_ambient_dust()
            self.add(self._ambient_dust)
        return panel

    @staticmethod
    def _pause_living_updaters(group) -> None:
        """Freeze pure-living opacity/position updaters right before FadeOut so exits never flicker or fight alpha."""
        seen = set()
        stack = [group]
        while stack:
            m = stack.pop()
            if id(m) in seen:
                continue
            seen.add(id(m))
            if getattr(m, "_is_living_fx", False):
                try:
                    m.clear_updaters()
                except Exception:
                    pass
            subs = getattr(m, "submobjects", None)
            if subs:
                stack.extend(subs)

    def _detach_group(self, group) -> None:
        self.remove(group, *list(group.submobjects))
        seen = set()
        stack = [group]
        while stack:
            m = stack.pop()
            if id(m) in seen:
                continue
            seen.add(id(m))
            try:
                m.clear_updaters()
            except Exception:
                pass
            subs = getattr(m, "submobjects", None)
            if subs:
                stack.extend(subs)

    def fade_out_act(self, group, before_t: float, run_time: float = 0.45):
        self.sync_to(max(self._t, float(before_t) - run_time))
        self._pause_living_updaters(group)
        self.go(FadeOut(group), run_time=run_time)
        self._detach_group(group)

    @staticmethod
    def _resolve_dir(direction, default_name: str):
        if direction is None:
            direction = default_name
        if isinstance(direction, str):
            mapping = {"left": LEFT, "right": RIGHT, "up": UP, "down": DOWN}
            return mapping.get(direction.strip().lower(), mapping[default_name])
        return direction

    def slide_out_act(self, group, before_t: float, direction="left", run_time: float = 0.44):
        """Kinetic lateral slide-out + subtle scale-down transition (pairs cleanly with ``whoosh-short``)."""
        vec = self._resolve_dir(direction, "left")
        self.sync_to(max(self._t, float(before_t) - run_time))
        self._pause_living_updaters(group)
        self.go(
            FadeOut(group, shift=vec * 0.55, scale=0.94, rate_func=rate_functions.ease_in_cubic),
            run_time=run_time,
        )
        self._detach_group(group)

    def slide_in_act(self, group, from_dir="right", run_time: float = 0.50, *, direction=None):
        """Kinetic lateral slide-in with smooth deceleration."""
        vec = self._resolve_dir(direction if direction is not None else from_dir, "right")
        self.go(
            FadeIn(group, shift=-vec * 0.48, scale=0.96, rate_func=rate_functions.ease_out_cubic),
            run_time=run_time,
        )

    def dive_out_act(self, group, before_t: float, run_time: float = 0.46):
        """Depth-dive exit (subtle scale-up + upward lift fade, ideal before diving into an iceberg or detail view)."""
        self.sync_to(max(self._t, float(before_t) - run_time))
        self._pause_living_updaters(group)
        self.go(
            FadeOut(group, shift=UP * 0.45, scale=1.08, rate_func=rate_functions.ease_in_cubic),
            run_time=run_time,
        )
        self._detach_group(group)

    # ── Structured Cinematic Inter-Act Transitions (Remotion <TransitionSeries>-inspired) ──

    @staticmethod
    def _extract_act_group(obj):
        """Accept either a VGroup/VMobject or a ``build_*`` act dict (returning its ``all`` group)."""
        if obj is None:
            return None
        if isinstance(obj, dict):
            return obj.get("all") or obj.get("static")
        return obj

    @staticmethod
    def _extract_enter_targets(obj):
        """Split a ``build_*`` act dict into ``(static_mob, dynamic_mob)`` so ``always_redraw`` never fights shifts."""
        if obj is None:
            return None, None
        if isinstance(obj, dict):
            if "static" in obj or "dynamic" in obj:
                return obj.get("static"), obj.get("dynamic")
            return obj.get("all"), None
        return obj, None

    def _sync_transition_at(self, at: float | None, run_time: float) -> None:
        if at is not None:
            self.sync_to(max(self._t, float(at) - float(run_time) * 0.5))

    def slide_cut(
        self,
        outgoing,
        incoming,
        *,
        at: float | None = None,
        direction="left",
        run_time: float = 0.58,
        distance: float = 2.4,
        rate_func=None,
    ):
        """Simultaneous lateral push-pull cut between acts with Remotion spring overshoot.

        ``outgoing`` glides cleanly out along ``direction`` while ``incoming`` springs in from
        the opposite edge in the same coherent camera-pan direction. Accepts either VGroups or
        ``build_*`` act dicts directly.
        """
        rt = max(0.20, float(run_time))
        vec = self._resolve_dir(direction, "left")
        out_grp = self._extract_act_group(outgoing)
        in_static, in_dyn = self._extract_enter_targets(incoming)
        rf = rate_func or snappy_spring

        self._sync_transition_at(at, rt)
        out_rf = rate_functions.squish_rate_func(rate_functions.ease_in_cubic, 0.0, 0.44)
        in_rf = rate_functions.squish_rate_func(rf, 0.30, 1.0)
        dyn_rf = rate_functions.squish_rate_func(gentle_spring, 0.38, 1.0)
        anims = []
        if out_grp is not None:
            self._pause_living_updaters(out_grp)
            anims.append(
                FadeOut(out_grp, shift=vec * float(distance), scale=0.92, rate_func=out_rf)
            )
        if in_static is not None:
            anims.append(
                FadeIn(in_static, shift=vec * float(distance), scale=0.94, rate_func=in_rf)
            )
        if in_dyn is not None:
            anims.append(FadeIn(in_dyn, rate_func=dyn_rf))
        if anims:
            self.go(*anims, run_time=rt)
        if out_grp is not None:
            self._detach_group(out_grp)

    def zoom_through(
        self,
        outgoing,
        incoming,
        *,
        at: float | None = None,
        run_time: float = 0.62,
        zoom_out_scale: float = 1.42,
        zoom_in_scale: float = 0.72,
        rate_func=None,
    ):
        """Camera-dive transition: ``outgoing`` zooms past the lens while ``incoming`` springs up from depth."""
        rt = max(0.22, float(run_time))
        out_grp = self._extract_act_group(outgoing)
        in_static, in_dyn = self._extract_enter_targets(incoming)
        rf = rate_func or spring_out

        self._sync_transition_at(at, rt)
        out_rf = rate_functions.squish_rate_func(rate_functions.ease_in_cubic, 0.0, 0.42)
        in_rf = rate_functions.squish_rate_func(rf, 0.30, 1.0)
        dyn_rf = rate_functions.squish_rate_func(gentle_spring, 0.38, 1.0)
        anims = []
        if out_grp is not None:
            self._pause_living_updaters(out_grp)
            anims.append(
                FadeOut(out_grp, scale=float(zoom_out_scale), rate_func=out_rf)
            )
        if in_static is not None:
            anims.append(
                FadeIn(in_static, scale=float(zoom_in_scale), rate_func=in_rf)
            )
        if in_dyn is not None:
            anims.append(FadeIn(in_dyn, rate_func=dyn_rf))
        if anims:
            self.go(*anims, run_time=rt)
        if out_grp is not None:
            self._detach_group(out_grp)

    def wipe_reveal(
        self,
        outgoing,
        incoming,
        *,
        at: float | None = None,
        direction="right",
        run_time: float = 0.64,
        beam_color: str = C_GOLD,
        rate_func=None,
    ):
        """Luminous light-beam sweep transition: a glowing energy bar wipes across the stage to unveil ``incoming``."""
        rt = max(0.24, float(run_time))
        dir_key = direction.strip().lower() if isinstance(direction, str) else "right"
        vec = self._resolve_dir(direction, "right")
        out_grp = self._extract_act_group(outgoing)
        in_static, in_dyn = self._extract_enter_targets(incoming)
        rf = rate_func or spring_out

        if dir_key in {"up", "down"}:
            y0, y1 = (-2.65, 2.65) if dir_key == "up" else (2.65, -2.65)
            core = Line([-4.68, y0, 0], [4.68, y0, 0], stroke_color=C_WHITE, stroke_width=3.6)
            end_pos = np.array([0.0, y1, 0.0])
        else:
            x0, x1 = (-4.82, 4.82) if dir_key != "left" else (4.82, -4.82)
            core = Line([x0, -2.55, 0], [x0, 2.55, 0], stroke_color=C_WHITE, stroke_width=3.6)
            end_pos = np.array([x1, 0.0, 0.0])
        beam = soft_bloom(
            core,
            color=beam_color,
            inner_scale=3.2,
            outer_scale=7.5,
            inner_opacity=0.42,
            outer_opacity=0.16,
        ).set_z_index(25)

        self._sync_transition_at(at, rt)
        out_rf = rate_functions.squish_rate_func(rate_functions.ease_in_quad, 0.0, 0.42)
        in_rf = rate_functions.squish_rate_func(rf, 0.34, 1.0)
        dyn_rf = rate_functions.squish_rate_func(gentle_spring, 0.42, 1.0)
        self.add(beam)
        anims = [beam.animate(rate_func=rate_functions.ease_in_out_cubic).move_to(end_pos)]
        if out_grp is not None:
            self._pause_living_updaters(out_grp)
            anims.append(
                FadeOut(out_grp, shift=vec * 0.65, rate_func=out_rf)
            )
        if in_static is not None:
            anims.append(
                FadeIn(in_static, shift=vec * 0.45, scale=0.96, rate_func=in_rf)
            )
        if in_dyn is not None:
            anims.append(FadeIn(in_dyn, rate_func=dyn_rf))
        self.go(*anims, run_time=rt)
        self.remove(beam)
        if out_grp is not None:
            self._detach_group(out_grp)


# ---------------------------------------------------------------------------
# Pixel-Verified Semantic Motif Builders
# ---------------------------------------------------------------------------

def build_compare_gauges(
    *,
    left_tag: str,
    left_ratio: float,
    left_title: str,
    left_note: str,
    right_tag: str,
    right_ratio: float,
    right_title: str,
    right_note: str,
    center_symbol: str = "≠",
    left_color: str = C_RED,
    right_color: str = C_MINT,
    center_color: str = C_GOLD,
) -> dict:
    """Two side-by-side comparison cards with centered horizontal fill gauges."""
    l_ratio = max(0.08, min(1.0, float(left_ratio)))
    r_ratio = max(0.08, min(1.0, float(right_ratio)))
    track_w, pad = 2.70, 0.04
    max_fill = track_w - pad * 2

    def _side(cx: float, tag: str, ratio: float, title: str, note: str, col: str, bg_fill: str, tag_fill: str):
        box = RoundedRectangle(
            width=3.55, height=2.95, corner_radius=0.20,
            fill_color=bg_fill, fill_opacity=0.76, stroke_color=col, stroke_width=2.4,
        ).move_to([cx, 0.08, 0])
        t_pill = pill(tag, size=20, color=col, fill=tag_fill, stroke=col, px=0.22, py=0.09, max_w=3.1).move_to([cx, 1.15, 0])
        track = RoundedRectangle(
            width=track_w, height=0.42, corner_radius=0.12,
            fill_color="#172036", fill_opacity=0.95, stroke_color=C_BORDER, stroke_width=1.4,
        ).move_to([cx, 0.28, 0])
        fill_w = max(0.24, max_fill * ratio)
        bar = RoundedRectangle(
            width=fill_w, height=0.34, corner_radius=0.10,
            fill_color=col, fill_opacity=0.92, stroke_width=0,
        ).move_to([track.get_left()[0] + pad + fill_w / 2, track.get_y(), 0])
        sub = txt(title, size=21, color=C_WHITE, max_w=3.15).move_to([cx, -0.45, 0])
        nt = txt(note, size=18, color=col, weight=NORMAL, max_w=3.15).move_to([cx, -0.96, 0])
        return {"box": box, "tag": t_pill, "track": track, "bar": bar, "title": sub, "note": nt}

    left = _side(-2.45, left_tag, l_ratio, left_title, left_note, left_color, "#2A1220", "#1E0E1A")
    right = _side(2.45, right_tag, r_ratio, right_title, right_note, right_color, "#0E2528", "#0B1E22")
    ring = Circle(
        radius=0.46, fill_color="#231D10", fill_opacity=0.96, stroke_color=center_color, stroke_width=3.0
    ).move_to([0, 0.12, 0])
    sym = txt(center_symbol, size=40, color=center_color).move_to(ring.get_center())
    all_group = VGroup(*left.values(), *right.values(), ring, sym)
    return {"left": left, "right": right, "ring": ring, "symbol": sym, "all": all_group}


def build_ratio_ruin_bar(
    *,
    win_label: str,
    ruin_label: str,
    win_share: float = 0.88,
    left_card_top: str,
    left_card_main: str,
    right_card_top: str,
    right_card_sub: str,
) -> dict:
    """Asymmetric probability split bar highlighting a small catastrophic sliver."""
    bar_frame = RoundedRectangle(
        width=8.60, height=1.18, corner_radius=0.16,
        fill_color="#121D35", fill_opacity=0.95, stroke_color=C_BORDER, stroke_width=2.0,
    ).move_to([0, 0.72, 0])
    inner_w = 8.38
    gap = 0.08
    share = max(0.65, min(0.91, float(win_share)))
    w_win = inner_w * share - gap / 2
    w_ruin = inner_w * (1.0 - share) - gap / 2
    left_x = bar_frame.get_left()[0] + 0.11
    right_x = bar_frame.get_right()[0] - 0.11

    win_bar = RoundedRectangle(
        width=w_win, height=0.96, corner_radius=0.12,
        fill_color=C_MINT, fill_opacity=0.86, stroke_width=0,
    ).move_to([left_x + w_win / 2, bar_frame.get_y(), 0])
    win_txt = txt(win_label, size=23, color="#06141A", max_w=w_win - 0.3).move_to(win_bar.get_center())

    ruin_bar = RoundedRectangle(
        width=w_ruin, height=0.96, corner_radius=0.10,
        fill_color=C_RED, fill_opacity=0.96, stroke_width=0,
    ).move_to([right_x - w_ruin / 2, bar_frame.get_y(), 0])
    ruin_txt = txt(ruin_label, size=21, color=C_WHITE, max_w=w_ruin - 0.12).move_to(ruin_bar.get_center())

    drop_arrow = Arrow([ruin_bar.get_x(), 0.10, 0], [2.40, -0.78, 0], color=C_RED, stroke_width=3.8, buff=0)
    ruin_card = RoundedRectangle(
        width=4.65, height=1.36, corner_radius=0.18,
        fill_color="#2D101B", fill_opacity=0.92, stroke_color=C_RED, stroke_width=2.8,
    ).move_to([1.85, -1.52, 0])
    ruin_t1 = txt(right_card_top, size=22, color=C_RED, max_w=4.3).move_to([1.85, -1.24, 0])
    ruin_t2 = txt(right_card_sub, size=18, color=C_WHITE, weight=NORMAL, max_w=4.3).move_to([1.85, -1.78, 0])

    caution_card = RoundedRectangle(
        width=3.45, height=1.36, corner_radius=0.18,
        fill_color="#241D10", fill_opacity=0.90, stroke_color=C_GOLD, stroke_width=2.6,
    ).move_to([-2.55, -1.52, 0])
    caution_t1 = txt(left_card_top, size=19, color=C_MUTED, weight=NORMAL, max_w=3.1).move_to([-2.55, -1.24, 0])
    caution_t2 = txt(left_card_main, size=24, color=C_GOLD, max_w=3.1).move_to([-2.55, -1.78, 0])

    all_group = VGroup(
        bar_frame, win_bar, win_txt, ruin_bar, ruin_txt, drop_arrow,
        ruin_card, ruin_t1, ruin_t2, caution_card, caution_t1, caution_t2,
    )
    return {
        "frame": bar_frame,
        "win_bar": win_bar,
        "win_txt": win_txt,
        "ruin_bar": ruin_bar,
        "ruin_txt": ruin_txt,
        "drop_arrow": drop_arrow,
        "ruin_card": VGroup(ruin_card, ruin_t1, ruin_t2),
        "caution_card": VGroup(caution_card, caution_t1, caution_t2),
        "all": all_group,
    }


def build_two_axis_quadrant(
    *,
    top_label: str,
    bottom_label: str,
    left_label: str,
    right_label: str,
    quadrant: str = "BR",
    quad_title: str = "",
    quad_sub: str = "",
    quad_color: str = C_MINT,
) -> dict:
    """2D orthogonal axis decomposition with one highlighted quadrant callout."""
    x_axis = Arrow([-3.90, 0.0, 0], [3.90, 0.0, 0], color=C_MINT, stroke_width=3.2, buff=0)
    x_axis_l = Arrow([0.0, 0.0, 0], [-3.90, 0.0, 0], color=C_MINT, stroke_width=3.2, buff=0)
    y_axis = Arrow([0.0, -1.65, 0], [0.0, 1.65, 0], color=C_GOLD, stroke_width=3.2, buff=0)
    y_axis_d = Arrow([0.0, 0.0, 0], [0.0, -1.65, 0], color=C_GOLD, stroke_width=3.2, buff=0)
    origin = Dot([0, 0, 0], radius=0.08, color=C_WHITE)

    p_top = pill(top_label, size=18, color=C_GOLD, stroke=C_GOLD, max_w=3.8).move_to([0, 1.98, 0])
    p_bot = pill(bottom_label, size=18, color=C_RED, stroke=C_RED, max_w=3.8).move_to([0, -2.02, 0])
    p_left = pill(left_label, size=18, color=C_RED, stroke=C_RED, max_w=2.4).move_to([-3.25, -0.45, 0])
    p_right = pill(right_label, size=18, color=C_MINT, stroke=C_MINT, max_w=2.4).move_to([3.25, 0.45, 0])

    q_centers = {"TR": [2.05, 0.88, 0], "TL": [-2.05, 0.88, 0], "BR": [2.05, -0.88, 0], "BL": [-2.05, -0.88, 0]}
    q_pos = q_centers.get(quadrant.upper(), q_centers["BR"])
    q_box = RoundedRectangle(
        width=3.60, height=1.36, corner_radius=0.18,
        fill_color="#0D2528" if quad_color == C_MINT else "#2A1220",
        fill_opacity=0.82, stroke_color=quad_color, stroke_width=2.6,
    ).move_to(q_pos)
    qt = txt(quad_title, size=24, color=quad_color, max_w=3.3).move_to([q_pos[0], q_pos[1] + 0.22, 0])
    qs = txt(quad_sub, size=18, color=C_WHITE, weight=NORMAL, max_w=3.3).move_to([q_pos[0], q_pos[1] - 0.28, 0])
    quad_group = VGroup(q_box, qt, qs)

    axes_group = VGroup(x_axis, x_axis_l, y_axis, y_axis_d, origin, p_top, p_bot, p_left, p_right)
    return {"axes": axes_group, "quadrant": quad_group, "all": VGroup(axes_group, quad_group)}


def build_selective_filter(
    *,
    gate_title: str,
    gate_sub: str,
    core_title: str,
    core_sub: str,
    support_label: str,
    conflict_label: str,
    pass_caption: str,
    reject_caption: str,
) -> dict:
    """Selective cognitive filter: supporting evidence passes, conflicting bounces."""
    gate = RoundedRectangle(
        width=1.82, height=2.95, corner_radius=0.22,
        fill_color="#281628", fill_opacity=0.82, stroke_color=C_GOLD, stroke_width=2.6,
    ).move_to([-0.25, 0.05, 0])
    gate_t1 = txt(gate_title, size=21, color=C_GOLD, max_w=1.62).move_to([-0.25, 0.55, 0])
    gate_t2 = txt(gate_sub, size=18, color=C_MUTED, weight=NORMAL, max_w=1.62).move_to([-0.25, 0.05, 0])
    gate_slot = DashedLine([-0.25, -0.38, 0], [-0.25, -1.16, 0], color=C_RED, stroke_width=2.5)

    core = Circle(
        radius=1.08, fill_color="#122830", fill_opacity=0.85, stroke_color=C_MINT, stroke_width=3.0
    ).move_to([3.05, 0.15, 0])
    core_t1 = txt(core_title, size=22, color=C_WHITE, max_w=1.85).move_to([3.05, 0.35, 0])
    core_t2 = txt(core_sub, size=17, color=C_MINT, weight=NORMAL, max_w=1.85).move_to([3.05, -0.18, 0])

    in_sup = pill(support_label, size=19, color=C_MINT, fill="#0D2528", stroke=C_MINT, max_w=2.3).move_to([-3.35, 0.90, 0])
    in_con = pill(conflict_label, size=19, color=C_RED, fill="#2A111C", stroke=C_RED, max_w=2.3).move_to([-3.35, -0.78, 0])

    pass_arr = Arrow([-2.22, 0.90, 0], [1.90, 0.60, 0], color=C_MINT, stroke_width=3.6, buff=0)
    pass_dot = Dot([-2.22, 0.90, 0], radius=0.13, color=C_MINT)
    pass_lbl = txt(pass_caption, size=18, color=C_MINT, max_w=1.8).move_to([1.38, 1.18, 0])

    hit_line = Line([-2.22, -0.78, 0], [-1.20, -0.78, 0], color=C_RED, stroke_width=3.6)
    bounce_arr = Arrow([-1.20, -0.78, 0], [-2.00, -1.52, 0], color=C_RED, stroke_width=3.2, buff=0)
    con_dot = Dot([-2.22, -0.78, 0], radius=0.13, color=C_RED)
    con_lbl = txt(reject_caption, size=18, color=C_RED, max_w=2.1).move_to([-3.16, -1.52, 0])

    base = VGroup(gate, gate_t1, gate_t2, gate_slot, core, core_t1, core_t2)
    support = VGroup(in_sup, pass_arr, pass_dot, pass_lbl)
    conflict = VGroup(in_con, hit_line, bounce_arr, con_dot, con_lbl)
    return {
        "base": base,
        "support": support,
        "conflict": conflict,
        "pass_dot": pass_dot,
        "pass_target": [2.05, 0.55, 0],
        "con_dot": con_dot,
        "hit_point": [-1.20, -0.78, 0],
        "bounce_target": [-2.00, -1.52, 0],
        "bounce_arr": bounce_arr,
        "con_lbl": con_lbl,
        "hit_line": hit_line,
        "in_con": in_con,
        "all": VGroup(base, support, conflict),
    }


def build_checklist_cards(
    items: list[tuple[str, str, str, str]],
    y_positions: tuple[float, ...] = (1.00, -0.36, -1.72),
    badge_size: float = 18,
    body_size: float = 21,
) -> dict:
    """Stacked horizontal numbered cards with guaranteed per-row vertical centering."""
    cards = []
    dim_cards = []
    for (num, tag, body, col), y in zip(items, y_positions):
        bg = RoundedRectangle(
            width=8.70, height=1.18, corner_radius=0.18,
            fill_color=C_CARD, fill_opacity=0.88, stroke_color=col, stroke_width=2.4,
        ).move_to([0, y, 0])
        badge = pill(f"{num} · {tag}", size=badge_size, color=col, fill="#0D1830", stroke=col, px=0.20, py=0.09, max_w=2.45)
        badge.move_to([bg.get_left()[0] + 0.24 + badge.width / 2, y, 0])
        body_max_w = bg.get_right()[0] - badge.get_right()[0] - 0.50
        qtxt = txt(body, size=body_size, color=C_WHITE, max_w=body_max_w).next_to(badge, RIGHT, buff=0.26)
        qtxt.set_y(y)
        card = VGroup(bg, badge, qtxt)
        cards.append(card)
        dim_cards.append(card.copy().set_opacity(0.22))
    return {"cards": cards, "dim_cards": dim_cards, "all": VGroup(*cards)}


def build_fork_stress_test(
    *,
    hub_title: str,
    hub_body: str,
    hub_note: str,
    top_title: str,
    top_body: str,
    bot_title: str,
    bot_body: str,
    top_color: str = C_MINT,
    bot_color: str = C_GOLD,
) -> dict:
    """Left stress-test hub branching into two right-hand outcome cards."""
    hub = RoundedRectangle(
        width=2.90, height=2.25, corner_radius=0.22,
        fill_color="#16213E", fill_opacity=0.92, stroke_color=C_GOLD, stroke_width=2.8,
    ).move_to([-2.84, 0.05, 0])
    hub_t1 = txt(hub_title, size=22, color=C_GOLD, max_w=2.55).move_to([-2.84, 0.58, 0])
    hub_t2 = txt(hub_body, size=19, color=C_WHITE, weight=NORMAL, max_w=2.55).move_to([-2.84, 0.05, 0])
    hub_no = txt(hub_note, size=17, color=C_MUTED, weight=NORMAL, max_w=2.55).move_to([-2.84, -0.58, 0])

    top_arr = Arrow([-1.34, 0.45, 0], [0.35, 1.00, 0], color=top_color, stroke_width=3.6, buff=0)
    top_card = RoundedRectangle(
        width=4.05, height=1.48, corner_radius=0.20,
        fill_color="#0D2629", fill_opacity=0.88, stroke_color=top_color, stroke_width=2.6,
    ).move_to([2.45, 1.00, 0])
    top_t1 = txt(top_title, size=21, color=top_color, max_w=3.7).move_to([2.45, 1.32, 0])
    top_t2 = txt(top_body, size=18, color=C_WHITE, weight=NORMAL, max_w=3.7).move_to([2.45, 0.72, 0])

    bot_arr = Arrow([-1.34, -0.35, 0], [0.35, -0.95, 0], color=bot_color, stroke_width=3.6, buff=0)
    bot_card = RoundedRectangle(
        width=4.05, height=1.48, corner_radius=0.20,
        fill_color="#2A1D12", fill_opacity=0.88, stroke_color=bot_color, stroke_width=2.6,
    ).move_to([2.45, -0.95, 0])
    bot_t1 = txt(bot_title, size=21, color=bot_color, max_w=3.7).move_to([2.45, -0.63, 0])
    bot_t2 = txt(bot_body, size=18, color=C_WHITE, weight=NORMAL, max_w=3.7).move_to([2.45, -1.23, 0])

    hub_grp = VGroup(hub, hub_t1, hub_t2, hub_no)
    top_pulse = living_pulse_dot([-1.34, 0.45, 0], [0.30, 0.98, 0], color=top_color, speed=0.55, phase=0.0)
    bot_pulse = living_pulse_dot([-1.34, -0.35, 0], [0.30, -0.93, 0], color=bot_color, speed=0.55, phase=0.45)
    top_grp = VGroup(top_arr, top_card, top_t1, top_t2, top_pulse)
    bot_grp = VGroup(bot_arr, bot_card, bot_t1, bot_t2, bot_pulse)
    return {"hub": hub_grp, "top": top_grp, "bottom": bot_grp, "all": VGroup(hub_grp, top_grp, bot_grp)}


def build_repeated_game_tracks(
    *,
    stay_tag: str,
    stay_steps: list[str],
    ko_tag: str,
    ko_node_label: str,
    ghost_labels: tuple[str, str],
) -> dict:
    """Upper multi-round compounding track vs lower knockout flatline track."""
    row_a_tag = pill(stay_tag, size=18, color=C_MINT, fill="#0D2528", stroke=C_MINT, px=0.18, py=0.09, max_w=1.65).move_to([-3.52, 0.88, 0])
    xs = [-1.75, 0.0, 1.75, 3.55][:len(stay_steps)]
    nodes, arrows = [], []
    for i, (x, lb) in enumerate(zip(xs, stay_steps)):
        col = C_GOLD if i >= 2 else C_MINT
        nd = pill(lb, size=17, color=col, fill="#0D2129", stroke=col, px=0.15, py=0.10, max_w=1.40).move_to([x, 0.88, 0])
        nodes.append(nd)
        if i + 1 < len(xs):
            arrows.append(Arrow([x + 0.66, 0.88, 0], [xs[i + 1] - 0.66, 0.88, 0], color=C_MINT, stroke_width=3.0, buff=0))

    row_b_tag = pill(ko_tag, size=17, color=C_RED, fill="#2A111C", stroke=C_RED, px=0.17, py=0.09, max_w=1.65).move_to([-3.52, -0.78, 0])
    ko_node = pill(ko_node_label, size=18, color=C_RED, fill="#2E101C", stroke=C_RED, px=0.18, py=0.10, max_w=1.9).move_to([-1.65, -0.78, 0])
    dead_line = DashedLine([-0.68, -0.78, 0], [3.95, -0.78, 0], color=C_BORDER, stroke_width=2.4)
    g1 = pill(ghost_labels[0], size=17, color=C_MUTED, fill="#111829", stroke=C_BORDER, px=0.16, py=0.09, max_w=1.9).move_to([0.55, -0.78, 0]).set_opacity(0.42)
    g2 = pill(ghost_labels[1], size=17, color=C_MUTED, fill="#111829", stroke=C_BORDER, px=0.16, py=0.09, max_w=1.9).move_to([2.85, -0.78, 0]).set_opacity(0.42)

    stay_grp = VGroup(row_a_tag, *nodes, *arrows)
    ko_grp = VGroup(row_b_tag, ko_node, dead_line, g1, g2)
    return {
        "stay_tag": row_a_tag,
        "stay_nodes": nodes,
        "stay_arrows": arrows,
        "ko_tag": row_b_tag,
        "ko_node": ko_node,
        "dead_line": dead_line,
        "ghosts": VGroup(g1, g2),
        "all": VGroup(stay_grp, ko_grp),
    }


def build_dual_pillars_banner(
    *,
    left_title: str,
    left_body: str,
    right_title: str,
    right_body: str,
    connector: str = "×",
    contrast_left: str | None = None,
    contrast_right: str | None = None,
    banner_text: str | None = None,
) -> dict:
    """Two side-by-side pillars + optional contrast row + bottom golden thesis banner."""
    p1 = RoundedRectangle(
        width=4.05, height=1.52, corner_radius=0.20,
        fill_color="#251F10", fill_opacity=0.88, stroke_color=C_GOLD, stroke_width=2.6,
    ).move_to([-2.26, 0.72, 0])
    p1_t1 = txt(left_title, size=22, color=C_GOLD, max_w=3.7).move_to([-2.26, 1.02, 0])
    p1_t2 = txt(left_body, size=18, color=C_WHITE, weight=NORMAL, max_w=3.7).move_to([-2.26, 0.42, 0])

    p2 = RoundedRectangle(
        width=4.05, height=1.52, corner_radius=0.20,
        fill_color="#0D2528", fill_opacity=0.88, stroke_color=C_MINT, stroke_width=2.6,
    ).move_to([2.26, 0.72, 0])
    p2_t1 = txt(right_title, size=22, color=C_MINT, max_w=3.7).move_to([2.26, 1.02, 0])
    p2_t2 = txt(right_body, size=18, color=C_WHITE, weight=NORMAL, max_w=3.7).move_to([2.26, 0.42, 0])

    mid = txt(connector, size=30, color=C_WHITE).move_to([0, 0.72, 0])
    # Built-in living overhead energy bridge connecting the two pillars
    p_fwd = living_pulse_dot([-2.15, 1.58, 0], [2.15, 1.58, 0], color=C_GOLD, speed=0.42, phase=0.0)
    p_rev = living_pulse_dot([2.15, 1.58, 0], [-2.15, 1.58, 0], color=C_MINT, speed=0.42, phase=0.5)
    connector_grp = VGroup(mid, p_fwd, p_rev)
    parts = [p1, p1_t1, p1_t2, connector_grp, p2, p2_t1, p2_t2]

    contrast_grp = None
    if contrast_left and contrast_right:
        cl = pill(contrast_left, size=18, color=C_MUTED, fill="#121B31", stroke=C_BORDER, max_w=3.7).move_to([-2.32, -0.68, 0])
        ca = Arrow([-0.42, -0.68, 0], [0.22, -0.68, 0], color=C_GOLD, stroke_width=3.2, buff=0)
        cr = pill(contrast_right, size=18, color=C_RED, fill="#2A121D", stroke=C_RED, max_w=3.7).move_to([2.22, -0.68, 0])
        contrast_grp = VGroup(cl, ca, cr)
        parts.extend([cl, ca, cr])

    banner_grp = None
    if banner_text:
        bg = RoundedRectangle(
            width=8.65, height=1.08, corner_radius=0.20,
            fill_color="#231D10", fill_opacity=0.94, stroke_color=C_GOLD, stroke_width=3.0,
        ).move_to([0, -1.92, 0])
        bt = txt(banner_text, size=23, color=C_GOLD, max_w=8.2).move_to(bg.get_center())
        sheen = living_sheen_sweep(bg, color=C_GOLD, period=4.0, width=0.68, opacity=0.22)
        banner_grp = VGroup(bg, bt, sheen)
        parts.extend([bg, bt, sheen])

    return {
        "left_pillar": VGroup(p1, p1_t1, p1_t2),
        "right_pillar": VGroup(p2, p2_t1, p2_t2),
        "connector": connector_grp,
        "contrast": contrast_grp,
        "banner": banner_grp,
        "all": VGroup(*parts),
    }


def build_three_step_loop(
    *,
    title: str,
    steps: tuple[str, str, str],
    y_title: float = -0.96,
    y_nodes: float = -1.78,
) -> dict:
    """Bottom 3-step self-correction / flywheel sequence."""
    lbl = txt(title, size=20, color=C_GOLD, max_w=8.6).move_to([0, y_title, 0])
    n1 = pill(steps[0], size=20, color=C_MINT, fill="#0D2429", stroke=C_MINT, max_w=2.4).move_to([-3.05, y_nodes, 0])
    n2 = pill(steps[1], size=20, color=C_GOLD, fill="#241D10", stroke=C_GOLD, max_w=2.4).move_to([0.0, y_nodes, 0])
    n3 = pill(steps[2], size=20, color=C_MINT, fill="#0D2429", stroke=C_MINT, max_w=2.4).move_to([3.05, y_nodes, 0])
    a1 = Arrow([-1.86, y_nodes, 0], [-1.18, y_nodes, 0], color=C_GOLD, stroke_width=3.2, buff=0)
    a2 = Arrow([1.18, y_nodes, 0], [1.86, y_nodes, 0], color=C_GOLD, stroke_width=3.2, buff=0)
    return {
        "title": lbl,
        "nodes": [n1, n2, n3],
        "arrows": [a1, a2],
        "all": VGroup(lbl, n1, a1, n2, a2, n3),
    }


def build_growth_curve(
    *,
    x_label: str = "时间",
    y_label: str = "累计价值",
    exp_label: str = "复利增长",
    lin_label: str = "线性增长",
    inflection_label: str = "复利拐点",
) -> dict:
    """Exponential compounding curve vs linear baseline with inflection callout."""
    axes = Axes(
        x_range=[0, 10, 2],
        y_range=[0, 10, 2],
        x_length=6.80,
        y_length=3.05,
        tips=False,
        axis_config={"color": C_BORDER, "stroke_width": 2.4, "include_numbers": False},
    ).move_to([-0.25, -0.05, 0])
    x_lbl = txt(x_label, size=17, color=C_MUTED, weight=NORMAL, max_w=2.0).move_to([axes.get_right()[0] - 0.35, axes.get_bottom()[1] - 0.30, 0])
    y_lbl = txt(y_label, size=17, color=C_MUTED, weight=NORMAL, max_w=2.2).move_to([axes.get_left()[0] + 0.55, axes.get_top()[1] + 0.25, 0])

    lin_curve = axes.plot(lambda x: 0.48 * x + 0.6, x_range=[0.2, 9.6], color=C_MUTED, stroke_width=2.8)
    exp_curve = axes.plot(lambda x: 0.55 * (1.335 ** x), x_range=[0.2, 9.6], color=C_MINT, stroke_width=4.2)

    inf_pt = axes.c2p(6.4, 0.55 * (1.335 ** 6.4))
    inf_dot = living_beacon(inf_pt, color=C_GOLD, radius=0.095, freq=2.8)
    inf_pill = pill(inflection_label, size=17, color=C_GOLD, fill="#241D10", stroke=C_GOLD, px=0.18, py=0.08, max_w=2.4).move_to([inf_pt[0] - 1.55, inf_pt[1] + 0.42, 0])
    inf_arr = Arrow([inf_pill.get_right()[0] + 0.05, inf_pill.get_y(), 0], [inf_pt[0] - 0.14, inf_pt[1] + 0.04, 0], color=C_GOLD, stroke_width=2.6, buff=0)

    tip_pt = axes.c2p(9.6, 0.55 * (1.335 ** 9.6))
    tip_beacon = living_beacon(tip_pt, color=C_MINT, radius=0.075, phase=1.4, freq=3.0)
    exp_tag = pill(exp_label, size=17, color=C_MINT, fill="#0D2528", stroke=C_MINT, px=0.16, py=0.08, max_w=2.0).move_to([3.45, 1.32, 0])
    lin_tag = pill(lin_label, size=16, color=C_MUTED, fill="#121B31", stroke=C_BORDER, px=0.16, py=0.08, max_w=2.0).move_to([3.45, -0.10, 0])

    all_group = VGroup(axes, x_lbl, y_lbl, lin_curve, exp_curve, tip_beacon, inf_dot, inf_pill, inf_arr, exp_tag, lin_tag)
    return {
        "axes": VGroup(axes, x_lbl, y_lbl),
        "linear": VGroup(lin_curve, lin_tag),
        "exponential": VGroup(exp_curve, tip_beacon, exp_tag),
        "inflection": VGroup(inf_dot, inf_pill, inf_arr),
        "all": all_group,
    }


def build_relationship_graph(
    *,
    hub_title: str,
    hub_sub: str,
    nodes: list[tuple[str, str, str]],
) -> dict:
    """Team collaboration / system topology graph: central hub + 3 surrounding role nodes."""
    hub = RoundedRectangle(
        width=2.55, height=1.22, corner_radius=0.20,
        fill_color="#231D10", fill_opacity=0.92, stroke_color=C_GOLD, stroke_width=2.8,
    ).move_to([0.0, 0.05, 0])
    ht1 = txt(hub_title, size=21, color=C_GOLD, max_w=2.25).move_to([0.0, 0.28, 0])
    ht2 = txt(hub_sub, size=16, color=C_WHITE, weight=NORMAL, max_w=2.25).move_to([0.0, -0.22, 0])
    hub_grp = VGroup(hub, ht1, ht2)

    # 3 balanced anchor positions strictly within panel safe bounds
    anchors = [(-3.05, 0.92), (3.05, 0.92), (0.0, -1.68)]
    role_groups = []
    links = []
    for (title, role_sub, col), (nx, ny) in zip(nodes[:3], anchors):
        card = RoundedRectangle(
            width=2.45, height=1.10, corner_radius=0.18,
            fill_color=C_CARD, fill_opacity=0.90, stroke_color=col, stroke_width=2.4,
        ).move_to([nx, ny, 0])
        rt1 = txt(title, size=19, color=col, max_w=2.15).move_to([nx, ny + 0.22, 0])
        rt2 = txt(role_sub, size=15, color=C_WHITE, weight=NORMAL, max_w=2.15).move_to([nx, ny - 0.22, 0])
        role_groups.append(VGroup(card, rt1, rt2))
        if ny > 0:
            p_start = [hub.get_left()[0] if nx < 0 else hub.get_right()[0], 0.35, 0]
            p_end = [card.get_right()[0] if nx < 0 else card.get_left()[0], ny - 0.12, 0]
        else:
            p_start = [0.0, hub.get_bottom()[1], 0]
            p_end = [0.0, card.get_top()[1], 0]
        da = DoubleArrow(p_start, p_end, color=col, stroke_width=2.8, buff=0.08, tip_length=0.16)
        pulse = living_pulse_dot(p_start, p_end, color=col, speed=0.52, phase=len(links) * 0.33, radius=0.05)
        links.append(VGroup(da, pulse))

    all_group = VGroup(hub_grp, *links, *role_groups)
    return {"hub": hub_grp, "nodes": role_groups, "links": links, "all": all_group}


def build_state_transition(
    *,
    stages: list[tuple[str, str, str, str]],
    transition_labels: list[str] | None = None,
) -> dict:
    """Technical iteration / state machine progression across 3 horizontal stages."""
    xs = [-3.05, 0.0, 3.05][:len(stages)]
    stage_groups = []
    arrows = []
    t_labels = list(transition_labels or [])

    for i, ((badge_txt, title, detail, col), x) in enumerate(zip(stages[:3], xs)):
        bg = RoundedRectangle(
            width=2.42, height=2.35, corner_radius=0.20,
            fill_color="#0D2528" if col == C_MINT else ("#251F10" if col == C_GOLD else "#1B162C"),
            fill_opacity=0.88, stroke_color=col, stroke_width=2.6,
        ).move_to([x, -0.05, 0])
        bd = pill(badge_txt, size=16, color=col, fill="#0D1830", stroke=col, px=0.16, py=0.07, max_w=2.0).move_to([x, 0.72, 0])
        t1 = txt(title, size=20, color=C_WHITE, max_w=2.12).move_to([x, 0.04, 0])
        t2 = txt(detail, size=16, color=C_MUTED, weight=NORMAL, max_w=2.12).move_to([x, -0.62, 0])
        stage_groups.append(VGroup(bg, bd, t1, t2))
        if i + 1 < len(xs):
            arr = Arrow([x + 1.26, -0.05, 0], [xs[i + 1] - 1.26, -0.05, 0], color=C_GOLD, stroke_width=3.2, buff=0)
            if i < len(t_labels) and t_labels[i]:
                tl = txt(t_labels[i], size=15, color=C_GOLD, max_w=0.95).move_to([(x + xs[i + 1]) / 2, 0.28, 0])
                arrows.append(VGroup(arr, tl))
            else:
                arrows.append(arr)

    all_group = VGroup(*stage_groups, *arrows)
    return {"stages": stage_groups, "arrows": arrows, "all": all_group}


# ---------------------------------------------------------------------------
# Decoupled Data-Driven & Physics Semantic Motifs (1000x600 Sky Stage)
# ---------------------------------------------------------------------------

def _fmt_metric(val: float, prefix: str = "", suffix: str = "", decimals: int = 0) -> str:
    if decimals <= 0:
        return f"{prefix}{round(val):,}{suffix}"
    return f"{prefix}{val:,.{decimals}f}{suffix}"


def build_layer_sprout(
    *,
    base_label: str = "初始起点",
    base_value: str = "¥10,000",
    myth_label: str = "一次性拿走",
    myth_value: str = "+¥1,000 停止",
    layer1_label: str = "第1层新产出",
    layer1_value: str = "+¥1,000",
    layer2_label: str = "衍生新产出",
    layer2_value: str = "+¥100",
    layer2_note: str = "自我放大启动",
    disclaimer: str = "",
    base_color: str = "#3B82F6",
    layer1_color: str = C_GOLD,
    layer2_color: str = C_MINT,
) -> dict:
    """Definition motif: base monolith + struck-through myth + 2-level cascading derivation."""
    base_box = RoundedRectangle(
        width=3.55, height=1.08, corner_radius=0.16,
        fill_color="#122446", fill_opacity=0.92, stroke_color=base_color, stroke_width=2.6,
    ).move_to([-2.32, 1.06, 0])
    b_t1 = txt(base_label, size=18, color=C_MUTED, weight=NORMAL, max_w=3.2).move_to([-2.32, 1.32, 0])
    b_t2 = txt(base_value, size=28, color=C_WHITE, max_w=3.2).move_to([-2.32, 0.84, 0])
    base_grp = VGroup(base_box, b_t1, b_t2)

    myth_box = RoundedRectangle(
        width=3.50, height=1.00, corner_radius=0.14,
        fill_color="#26131D", fill_opacity=0.78, stroke_color=C_RED, stroke_width=2.2,
    ).move_to([2.25, 1.06, 0])
    m_t1 = txt(myth_label, size=18, color=C_MUTED, weight=NORMAL, max_w=3.15).move_to([2.25, 1.30, 0])
    m_t2 = txt(myth_value, size=22, color=C_RED, max_w=3.15).move_to([2.25, 0.84, 0])
    strike = Line([0.72, 0.72, 0], [3.78, 1.40, 0], color=C_RED, stroke_width=4.5)
    myth_grp = VGroup(myth_box, m_t1, m_t2)

    arrow1 = Arrow([-2.85, 0.50, 0], [-2.85, 0.14, 0], color=layer1_color, stroke_width=3.6, buff=0)
    l1_box = RoundedRectangle(
        width=4.55, height=0.96, corner_radius=0.16,
        fill_color="#261E0D", fill_opacity=0.92, stroke_color=layer1_color, stroke_width=2.6,
    ).move_to([-1.58, -0.34, 0])
    l1_t1 = txt(layer1_label, size=18, color=layer1_color, max_w=4.15).move_to([-1.58, -0.10, 0])
    l1_t2 = txt(layer1_value, size=26, color=C_WHITE, max_w=4.15).move_to([-1.58, -0.54, 0])
    l1_grp = VGroup(l1_box, l1_t1, l1_t2)

    arrow2 = Arrow([-2.15, -0.84, 0], [-2.15, -1.14, 0], color=layer2_color, stroke_width=3.6, buff=0)
    l2_box = RoundedRectangle(
        width=6.90, height=0.96, corner_radius=0.16,
        fill_color="#0B2428", fill_opacity=0.94, stroke_color=layer2_color, stroke_width=2.8,
    ).move_to([-0.25, -1.62, 0])
    l2_t1 = txt(layer2_label, size=18, color=layer2_color, max_w=6.4).move_to([-0.25, -1.38, 0])
    l2_t2 = txt(f"{layer2_value}  ·  {layer2_note}", size=24, color=C_WHITE, max_w=6.4).move_to([-0.25, -1.82, 0])
    l2_grp = VGroup(l2_box, l2_t1, l2_t2)

    parts = [base_grp, myth_grp, strike, arrow1, l1_grp, arrow2, l2_grp]
    disc_mob = None
    if disclaimer:
        disc_mob = txt(disclaimer, size=15, color=C_MUTED, weight=NORMAL, max_w=8.4).move_to([0.0, -2.30, 0])
        parts.append(disc_mob)

    return {
        "base": base_grp,
        "myth": myth_grp,
        "strike": strike,
        "arrow1": arrow1,
        "layer1": l1_grp,
        "arrow2": arrow2,
        "layer2": l2_grp,
        "disclaimer": disc_mob,
        "all": VGroup(*parts),
    }


def build_causal_loop(
    *,
    stations: tuple[str, str, str, str] = ("① 本金", "② 收益", "③ 再投资", "④ 新本金"),
    rounds: int = 3,
    base_value: float = 10000.0,
    rate: float = 0.10,
    value_prefix: str = "¥",
    value_suffix: str = "",
    value_decimals: int = 0,
    disclaimer: str = "",
    round_fmt: str = "第 {n} 轮",
    done_label: str = "加速完成",
    core_color: str = C_MINT,
    accent_color: str = C_GOLD,
) -> dict:
    """4-station positive-feedback loop with orbiting capsule and expanding central core.

    Animate by playing ``turns.animate.set_value(rounds)``.
    """
    cx, cy = 0.0, -0.10
    track = RoundedRectangle(
        width=5.40, height=3.15, corner_radius=0.95,
        stroke_color=C_BORDER, stroke_width=6.0, fill_opacity=0.0,
    ).move_to([cx, cy, 0])

    st_pos = [
        [cx, cy + 1.56, 0],
        [cx + 3.22, cy, 0],
        [cx, cy - 1.56, 0],
        [cx - 3.22, cy, 0],
    ]
    st_cols = [C_MINT, accent_color, accent_color, C_MINT]
    station_pills = VGroup(*[
        pill(lbl, size=18, color=col, fill=C_CARD, stroke=col, px=0.20, py=0.09, max_w=2.05).move_to(pos)
        for lbl, col, pos in zip(stations[:4], st_cols, st_pos)
    ])

    n_rounds = max(1, int(rounds))
    turns = ValueTracker(0.0)

    # Pre-build core snapshots per discrete (completed, disp_round) state -> ZERO per-frame Pango overhead (10x faster!)
    core_cache: dict[tuple[int, int], VGroup] = {}

    def _get_core_template(completed: int, disp_round: int) -> VGroup:
        key = (completed, disp_round)
        cached = core_cache.get(key)
        if cached is not None:
            return cached
        val = base_value * ((1.0 + rate) ** completed)
        next_idx = min(n_rounds, disp_round)
        delta = base_value * ((1.0 + rate) ** next_idx) - base_value * ((1.0 + rate) ** max(0, next_idx - 1))
        rad = 0.90 * (0.90 + 0.08 * completed)
        ring = Circle(
            radius=rad, fill_color="#0D1933", fill_opacity=0.96,
            stroke_color=accent_color if completed >= 1 else core_color, stroke_width=4.5,
        ).move_to([cx, cy, 0])
        r_lbl = txt(
            done_label if completed >= n_rounds else round_fmt.format(n=disp_round),
            size=16, color=accent_color, max_w=rad * 1.75,
        ).move_to([cx, cy + 0.42, 0])
        v_lbl = txt(
            _fmt_metric(val, value_prefix, value_suffix, value_decimals),
            size=24, color=C_WHITE, max_w=rad * 1.80,
        ).move_to([cx, cy + 0.02, 0])
        d_lbl = txt(
            "+" + _fmt_metric(delta, value_prefix, value_suffix, value_decimals),
            size=16, color=core_color, max_w=rad * 1.70,
        ).move_to([cx, cy - 0.40, 0])
        tpl = VGroup(ring, r_lbl, v_lbl, d_lbl)
        core_cache[key] = tpl
        return tpl

    def _build_core():
        t = float(turns.get_value())
        completed = min(n_rounds, int(t + 0.15))
        disp_round = min(n_rounds, int(t) + 1)
        return _get_core_template(completed, disp_round).copy()

    # Zero-allocation orbiting capsule with automatic slow idle cruise during holds (never freezes!)
    cap_outer = Circle(radius=0.16, fill_color=accent_color, fill_opacity=1.0, stroke_color=C_PANEL, stroke_width=3.0)
    cap_inner = Dot(radius=0.05, color=C_WHITE)
    capsule = VGroup(cap_outer, cap_inner).set_z_index(12)
    cap_st = {"last_turns": float(turns.get_value()), "idle": 0.0}

    def _step_capsule(m, dt):
        cur_tv = float(turns.get_value())
        if abs(cur_tv - cap_st["last_turns"]) < 1e-4:
            # Gentle continuous idle cruise (~0.10 laps/sec) whenever turns holds steady
            cap_st["idle"] += float(dt) * 0.10
        cap_st["last_turns"] = cur_tv
        alpha = (0.125 - (cur_tv + cap_st["idle"])) % 1.0
        m.move_to(track.point_from_proportion(alpha))

    _step_capsule(capsule, 0.0)
    capsule.add_updater(_step_capsule)
    capsule._is_living_fx = True

    core = always_redraw(_build_core)

    static_parts = [track, station_pills]
    disc_mob = None
    if disclaimer:
        disc_mob = txt(disclaimer, size=15, color=C_MUTED, weight=NORMAL, max_w=8.4).move_to([0.0, -2.30, 0])
        static_parts.append(disc_mob)

    return {
        "track": track,
        "stations": station_pills,
        "core": core,
        "capsule": capsule,
        "turns": turns,
        "disclaimer": disc_mob,
        "static": VGroup(*static_parts),
        "dynamic": VGroup(core, capsule),
        "all": VGroup(*static_parts, core, capsule),
    }


def build_dual_curve_data(
    *,
    x_max: float = 20.0,
    x_unit: str = "年",
    y_max: float = 72000.0,
    y_ticks: list[tuple[float, str]] | None = None,
    series_a_fn=None,
    series_b_fn=None,
    series_a_label: str = "单利余额",
    series_b_label: str = "复利余额",
    series_a_mark: str = "单利直线",
    series_b_mark: str = "复利抬头",
    series_a_color: str = "#60A5FA",
    series_b_color: str = C_GOLD,
    value_prefix: str = "¥",
    value_suffix: str = "",
    value_decimals: int = 0,
    ratio_badge_text: str | None = None,
    early_zone_ratio: float | None = 0.25,
    early_zone_label: str = "",
    disclaimer: str = "*假设本金¥10,000 · 假设年化10%（示例）",
    x_counter_fmt: str | None = None,
) -> dict:
    """Data-driven two-series growth chart with live shaded gap area, early-zone band, and synced counters.

    Animate by playing ``tracker_a.animate.set_value(x_max)`` then
    ``tracker_b.animate.set_value(x_max)``.
    """
    xm = max(1.0, float(x_max))
    ym = max(1.0, float(y_max))
    fa = series_a_fn or (lambda x: 10000.0 * (1.0 + 0.10 * x))
    fb = series_b_fn or (lambda x: 10000.0 * (1.10 ** x))
    ticks = y_ticks if y_ticks is not None else [(10000, "1万"), (30000, "3万"), (50000, "5万"), (70000, "7万")]

    axes = Axes(
        x_range=[0, xm, xm / 2.0],
        y_range=[0, ym, ym / 4.0],
        x_length=4.75,
        y_length=3.05,
        tips=False,
        axis_config={"color": C_BORDER, "stroke_width": 2.4, "include_numbers": False},
    ).move_to([-1.25, -0.04, 0])

    grid = VGroup()
    for yv, ylbl in ticks:
        pl, pr = axes.c2p(0, float(yv)), axes.c2p(xm, float(yv))
        grid.add(Line(pl, pr, stroke_color=C_BORDER, stroke_width=1.2, stroke_opacity=0.35))
        grid.add(txt(ylbl, size=15, color=C_MUTED, weight=NORMAL, max_w=0.68).next_to(pl, LEFT, buff=0.10))
    for xv in (0, xm / 2.0, xm):
        xlbl = f"{int(round(xv))}{x_unit}"
        grid.add(txt(xlbl, size=15, color=C_MUTED, weight=NORMAL, max_w=0.90).next_to(axes.c2p(xv, 0), DOWN, buff=0.12))

    early_band = VGroup()
    if early_zone_ratio is not None and 0.05 <= float(early_zone_ratio) <= 0.55:
        ex = xm * float(early_zone_ratio)
        p_bl = axes.c2p(0, 0)
        p_br = axes.c2p(ex, 0)
        p_tr = axes.c2p(ex, ym)
        p_tl = axes.c2p(0, ym)
        band_poly = Polygon(
            p_bl, p_br, p_tr, p_tl,
            fill_color=series_a_color, fill_opacity=0.13, stroke_width=0,
        )
        band_edge = DashedLine(p_br, p_tr, color=series_a_color, stroke_width=1.4, stroke_opacity=0.45, dash_length=0.08)
        early_band.add(band_poly, band_edge)
        if early_zone_label:
            e_lbl = txt(early_zone_label, size=14, color=series_a_color, weight=NORMAL, max_w=abs(p_br[0] - p_bl[0]) - 0.12)
            e_lbl.move_to([(p_bl[0] + p_br[0]) / 2.0, p_bl[1] + (p_tr[1] - p_bl[1]) * 0.56, 0])
            early_band.add(e_lbl)

    tracker_a = ValueTracker(xm * 0.005)
    tracker_b = ValueTracker(xm * 0.005)

    curve_a = always_redraw(
        lambda: axes.plot(fa, x_range=[0, max(xm * 0.005, float(tracker_a.get_value()))], color=series_a_color, stroke_width=4.0)
    )
    dot_a = always_redraw(
        lambda: Dot(axes.c2p(float(tracker_a.get_value()), fa(float(tracker_a.get_value()))), radius=0.075, color=series_a_color)
    )

    curve_b = always_redraw(
        lambda: axes.plot(fb, x_range=[0, max(xm * 0.005, float(tracker_b.get_value()))], color=series_b_color, stroke_width=4.8)
        if float(tracker_b.get_value()) > xm * 0.006
        else VGroup()
    )
    gap_area = always_redraw(
        lambda: axes.get_area(
            axes.plot(fb, x_range=[0, float(tracker_b.get_value())]),
            x_range=[0, float(tracker_b.get_value())],
            bounded_graph=axes.plot(fa, x_range=[0, float(tracker_b.get_value())]),
            color=series_b_color,
            opacity=0.26,
        )
        if float(tracker_b.get_value()) > xm * 0.015
        else VGroup()
    )
    # Zero-allocation pulsing tip beacon on series_b (active once tracker_b starts moving)
    b_halo = Circle(radius=0.18, fill_color=series_b_color, fill_opacity=0.0, stroke_width=0)
    b_core = Dot(axes.c2p(0, fb(0)), radius=0.09, color=series_b_color, fill_opacity=0.0)
    dot_b = VGroup(b_halo, b_core).set_z_index(12)
    b_st = {"t": 0.0}

    def _step_dot_b(_m, dt):
        b_st["t"] += float(dt)
        tb = float(tracker_b.get_value())
        if tb > xm * 0.006:
            pos = axes.c2p(tb, fb(tb))
            pulse = 0.5 + 0.5 * math.sin(b_st["t"] * 3.6)
            target_d = 2.0 * (0.14 + 0.12 * pulse)
            if b_halo.width > 1e-4:
                b_halo.scale(target_d / b_halo.width)
            b_halo.move_to(pos).set_fill(opacity=0.30 * (1.0 - 0.55 * pulse))
            b_core.move_to(pos).set_fill(opacity=1.0)
        else:
            b_halo.set_fill(opacity=0.0)
            b_core.set_fill(opacity=0.0)

    _step_dot_b(dot_b, 0.0)
    dot_b.add_updater(_step_dot_b)
    dot_b._is_living_fx = True

    # Static/dynamic split for live metric cards -> pre-build static frames & cache text by formatted string
    cx_card = 2.98
    box_a_tpl = RoundedRectangle(width=2.55, height=1.12, corner_radius=0.16, fill_color=C_CARD, fill_opacity=0.92, stroke_color=series_a_color, stroke_width=2.2).move_to([cx_card, 0.28, 0])
    la_tpl = txt(series_a_label, size=16, color=series_a_color, max_w=2.25).move_to([cx_card, 0.56, 0])
    box_b_tpl = RoundedRectangle(width=2.55, height=1.18, corner_radius=0.16, fill_color="#1D1A0E", fill_opacity=0.95, stroke_color=series_b_color, stroke_width=2.6).move_to([cx_card, -1.02, 0])
    lb_tpl = txt(series_b_label, size=16, color=series_b_color, max_w=2.25).move_to([cx_card, -0.72, 0])
    card_frame_tpl = VGroup(box_a_tpl, la_tpl, box_b_tpl, lb_tpl)
    yr_cache: dict[int, VGroup] = {}
    val_cache: dict[tuple[str, float], VMobject] = {}

    def _build_cards():
        ta = float(tracker_a.get_value())
        tb = float(tracker_b.get_value())
        cur_x = int(round(max(ta, tb)))
        va = fa(max(ta, tb))
        vb = fb(tb if tb > xm * 0.006 else 0.0)

        yr_pill = yr_cache.get(cur_x)
        if yr_pill is None:
            counter_lbl = (x_counter_fmt or f"第 {{x}} {x_unit}").format(x=cur_x)
            yr_pill = pill(counter_lbl, size=19, color=C_WHITE, fill="#162342", stroke=C_BORDER, px=0.22, py=0.09, max_w=2.45).move_to([cx_card, 1.32, 0])
            yr_cache[cur_x] = yr_pill

        sa = _fmt_metric(va, value_prefix, value_suffix, value_decimals)
        sb = _fmt_metric(vb, value_prefix, value_suffix, value_decimals)
        ka, kb = (sa, 0.05), (sb, -1.24)
        val_a = val_cache.get(ka)
        if val_a is None:
            val_a = txt(sa, size=24, color=C_WHITE, max_w=2.28).move_to([cx_card, 0.05, 0])
            val_cache[ka] = val_a
        val_b = val_cache.get(kb)
        if val_b is None:
            val_b = txt(sb, size=24, color=C_WHITE, max_w=2.28).move_to([cx_card, -1.24, 0])
            val_cache[kb] = val_b

        return VGroup(yr_pill.copy(), card_frame_tpl.copy(), val_a.copy(), val_b.copy())

    live_cards = always_redraw(_build_cards)

    end_a, end_b = fa(xm), fb(xm)
    ratio = end_b / end_a if end_a > 0 else 1.0
    r_text = ratio_badge_text or f"{int(round(xm))}{x_unit}差距 {ratio:.2f}倍"
    ratio_badge = pill(r_text, size=17, color=series_b_color, fill="#241D10", stroke=series_b_color, px=0.18, py=0.08, max_w=2.75).move_to(axes.c2p(xm * 0.34, ym * 0.87))
    mark_a = txt(series_a_mark, size=17, color=series_a_color, max_w=1.8).move_to(axes.c2p(xm * 0.72, max(ym * 0.08, fa(xm * 0.72) - ym * 0.15)))
    mark_b = txt(series_b_mark, size=17, color=series_b_color, max_w=1.8).move_to(axes.c2p(xm * 0.56, min(ym * 0.72, fb(xm * 0.62) + ym * 0.09)))
    gap_line = DashedLine(axes.c2p(xm, end_a), axes.c2p(xm, end_b), color=series_b_color, stroke_width=2.8, dash_length=0.10)

    disc_mob = txt(disclaimer, size=15, color=C_MUTED, weight=NORMAL, max_w=8.4).move_to([0.0, -2.26, 0])

    static_grp = VGroup(axes, grid, disc_mob)
    dynamic_grp = VGroup(gap_area, curve_a, dot_a, curve_b, dot_b, live_cards)
    callouts_grp = VGroup(early_band, gap_line, mark_a, mark_b, ratio_badge)
    return {
        "axes": axes,
        "grid": grid,
        "early_band": early_band,
        "tracker_a": tracker_a,
        "tracker_b": tracker_b,
        "curve_a": curve_a,
        "curve_b": curve_b,
        "gap_area": gap_area,
        "dot_a": dot_a,
        "dot_b": dot_b,
        "live_cards": live_cards,
        "gap_line": gap_line,
        "mark_a": mark_a,
        "mark_b": mark_b,
        "ratio_badge": ratio_badge,
        "disclaimer": disc_mob,
        "static": static_grp,
        "dynamic": dynamic_grp,
        "callouts": callouts_grp,
        "all": VGroup(static_grp, dynamic_grp, callouts_grp),
    }


def build_rolling_snowball(
    *,
    meter_label: str = "雪球累积规模",
    end_multiplier: float = 6.73,
    total_laps: int = 20,
    stages: tuple[str, str, str] = ("微小起点", "表面扩大", "加速滚大"),
    footer_text: str = "表面积放大 → 每滚一圈粘住更多新雪",
    seed: int = 202604,
    core_color: str = "#3B82F6",
    accent_color: str = C_GOLD,
) -> dict:
    """Physics rolling snowball along an alpine slope with exponential radius growth.

    Animate by playing ``progress.animate.set_value(1.0)`` with ``rate_functions.ease_in_quad``.
    """
    p0 = np.array([-4.30, 1.18, 0.0])
    p1 = np.array([4.30, -1.96, 0.0])
    vec = p1 - p0
    slope_len = float(np.linalg.norm(vec))
    u_tan = vec / slope_len
    n_up = np.array([-u_tan[1], u_tan[0], 0.0])
    if n_up[1] < 0:
        n_up = -n_up
    slope_angle = math.atan2(vec[1], vec[0])

    slope_mass = Polygon(
        p0, p1, np.array([4.30, -2.35, 0.0]), np.array([-4.30, -2.35, 0.0]),
        fill_color="#14223B", fill_opacity=0.88, stroke_width=0,
    )
    slope_crust = Line(p0, p1, stroke_color="#E2E8F0", stroke_width=5.0)
    ticks = VGroup(*[
        Line(p0 + u_tan * (slope_len * f), p0 + u_tan * (slope_len * f) - n_up * 0.16, stroke_color=C_BORDER, stroke_width=2.0)
        for f in (0.18, 0.38, 0.58, 0.78)
    ])

    rng = random.Random(int(seed))
    flake_specs = [
        (rng.random(), 0.30 + rng.random() * 0.72, 0.12 + rng.random() * 0.45, 0.028 + rng.random() * 0.032, i % 3 == 0)
        for i in range(12)
    ]

    progress = ValueTracker(0.0)
    s0, s1 = slope_len * 0.12, slope_len * 0.80
    r_min, r_max = 0.18, 0.68
    end_m = max(1.5, float(end_multiplier))
    laps = max(2, int(total_laps))

    def _build_ball():
        u = max(0.0, min(1.0, float(progress.get_value())))
        s = s0 + (s1 - s0) * u
        mult = end_m ** u
        norm_g = (mult - 1.0) / (end_m - 1.0)
        rad = r_min + (r_max - r_min) * (norm_g ** 0.78)
        contact = p0 + u_tan * s
        center = contact + n_up * rad
        roll_ang = -(s - s0) / (0.5 * (r_min + rad))

        trail = Line(p0 + u_tan * s0, contact, stroke_color=accent_color, stroke_width=5.5)
        shadow = Ellipse(
            width=rad * 1.40, height=max(0.06, rad * 0.24),
            fill_color=BLACK, fill_opacity=0.48, stroke_width=0,
        ).rotate(slope_angle).move_to(contact - n_up * 0.02)

        ball = VGroup(
            Circle(radius=rad, fill_color=C_WHITE, fill_opacity=1.0, stroke_color=C_MUTED, stroke_width=2.5),
            Arc(radius=rad * 0.74, start_angle=0.2, angle=4.2, stroke_color=C_MINT, stroke_width=2.8),
            Circle(radius=rad * 0.50, fill_color="#DCE7F7", fill_opacity=1.0, stroke_color=accent_color, stroke_width=3.0),
            Circle(radius=rad * 0.24, fill_color=core_color, fill_opacity=1.0, stroke_width=0),
            Dot([rad * 0.36, rad * 0.40, 0], radius=max(0.02, rad * 0.07), color="#475569"),
            Dot([-rad * 0.42, -rad * 0.30, 0], radius=max(0.018, rad * 0.06), color=accent_color),
        ).rotate(roll_ang, about_point=ORIGIN).move_to(center)

        spray = VGroup()
        if u > 0.03:
            for phase, spread, lift, fr, is_gold in flake_specs:
                lt = (u * 5.0 + phase) % 1.0
                pos = contact - u_tan * (lt * spread * (0.4 + u)) + n_up * (lt * lift * (0.4 + u))
                op = math.sin(lt * math.pi) * (0.35 + 0.55 * u)
                spray.add(Dot(pos, radius=fr, color=accent_color if is_gold else C_WHITE, fill_opacity=op))
        return VGroup(trail, shadow, spray, ball)

    def _build_meter():
        u = max(0.0, min(1.0, float(progress.get_value())))
        mult = end_m ** u
        lap = max(1, int(round(1 + u * (laps - 1))))
        st = stages[0] if u < 0.3 else (stages[1] if u < 0.72 else stages[-1])
        box = RoundedRectangle(
            width=3.15, height=1.22, corner_radius=0.16,
            fill_color=C_CARD, fill_opacity=0.92, stroke_color=C_BORDER, stroke_width=2.0,
        ).move_to([2.72, 1.18, 0])
        t1 = txt(meter_label, size=15, color=C_MUTED, weight=NORMAL, max_w=2.8).move_to([2.72, 1.54, 0])
        t2 = txt(f"{mult:.1f}×", size=32, color=accent_color, max_w=2.8).move_to([2.72, 1.14, 0])
        t3 = txt(f"第 {lap} 圈 · {st}", size=15, color=C_MINT, weight=NORMAL, max_w=2.8).move_to([2.72, 0.74, 0])
        return VGroup(box, t1, t2, t3)

    snowball_sys = always_redraw(_build_ball)
    meter = always_redraw(_build_meter)
    footer = txt(footer_text, size=18, color=C_MUTED, max_w=5.6).move_to([-1.45, -2.06, 0])

    static_grp = VGroup(slope_mass, slope_crust, ticks)
    dynamic_grp = VGroup(snowball_sys, meter)
    return {
        "slope": static_grp,
        "snowball": snowball_sys,
        "meter": meter,
        "footer": footer,
        "progress": progress,
        "static": static_grp,
        "dynamic": dynamic_grp,
        "all": VGroup(static_grp, dynamic_grp, footer),
    }


def build_knowledge_network(
    *,
    habits: list[tuple[str, str]] | None = None,
    tiers: tuple[str, str, str] = ("单点输入", "跨界互联", "长期跃迁壁垒"),
    tier_label: str = "能力层级",
    counter_unit: str = "连接数",
    summit_label: str = "跨界跃迁",
) -> dict:
    """Micro-habits feeding a combinatorial interconnected knowledge graph and mastery bar.

    Animate by playing ``progress.animate.set_value(1.0)``.
    """
    items = habits or [("+1 页", "每日阅读"), ("+1 次", "深度思考"), ("+1 项", "刻意练习")]
    habit_cards = VGroup()
    for idx, (k_txt, name) in enumerate(items[:3]):
        y = 0.92 - idx * 1.05
        col = C_GOLD if idx == 2 else C_MINT
        bg = RoundedRectangle(width=2.45, height=0.88, corner_radius=0.14, fill_color=C_CARD, fill_opacity=0.92, stroke_color=col, stroke_width=2.2).move_to([-3.05, y, 0])
        t1 = txt(k_txt, size=16, color=col, max_w=2.15).move_to([-3.05, y + 0.18, 0])
        t2 = txt(name, size=19, color=C_WHITE, max_w=2.15).move_to([-3.05, y - 0.18, 0])
        habit_cards.add(VGroup(bg, t1, t2))

    graph_box = RoundedRectangle(
        width=5.65, height=2.55, corner_radius=0.16,
        fill_color="#0D172E", fill_opacity=0.92, stroke_color=C_BORDER, stroke_width=2.0,
    ).move_to([1.42, -0.58, 0])

    pts = [
        np.array([-0.75, -1.45, 0]), np.array([1.42, -1.45, 0]), np.array([3.58, -1.45, 0]),
        np.array([0.15, -0.62, 0]), np.array([1.42, -0.72, 0]), np.array([2.68, -0.62, 0]),
        np.array([0.42, 0.08, 0]), np.array([2.42, 0.08, 0]), np.array([1.42, 0.02, 0]),
    ]
    pairs = [
        (i, j)
        for i in range(len(pts))
        for j in range(i + 1, len(pts))
        if float(np.linalg.norm(pts[i] - pts[j])) < 2.65
    ]

    progress = ValueTracker(0.0)
    summit_cache: dict[tuple[str, int, bool], VGroup] = {}

    def _build_summit():
        u = max(0.0, min(1.0, float(progress.get_value())))
        connected = sum(1 for k in range(len(pairs)) if u > 0.12 + (k / max(1, len(pairs))) * 0.72)
        st = tiers[0] if u < 0.33 else (tiers[1] if u < 0.72 else tiers[-1])
        gold_on = u > 0.65
        key = (st, connected, gold_on)
        tpl = summit_cache.get(key)
        if tpl is None:
            bg = RoundedRectangle(
                width=5.65, height=0.84, corner_radius=0.14,
                fill_color="#18223C", fill_opacity=0.95,
                stroke_color=C_GOLD if gold_on else C_BORDER, stroke_width=2.4,
            ).move_to([1.42, 1.24, 0])
            left_t = txt(f"{tier_label} · {st}", size=20, color=C_WHITE, max_w=3.75).move_to([0.62, 1.24, 0])
            right_t = txt(f"{connected} {counter_unit}", size=20, color=C_GOLD, max_w=1.55).move_to([3.35, 1.24, 0])
            tpl = VGroup(bg, left_t, right_t)
            summit_cache[key] = tpl
        return tpl.copy()

    def _build_graph():
        u = max(0.0, min(1.0, float(progress.get_value())))
        g = VGroup()
        for idx, (i, j) in enumerate(pairs):
            s_at = 0.12 + (idx / max(1, len(pairs))) * 0.72
            ep = max(0.0, min(1.0, (u - s_at) / 0.14))
            if ep > 0.01:
                end_pt = pts[i] + (pts[j] - pts[i]) * ep
                g.add(Line(pts[i], end_pt, stroke_color=C_GOLD if j >= 6 else "#60A5FA", stroke_width=2.6 if j == 8 else 1.8, stroke_opacity=0.82))
        for i, pt in enumerate(pts):
            op = max(0.0, min(1.0, u * len(pts) - i))
            if op > 0.01:
                col = C_GOLD if i >= 6 else C_MINT
                g.add(Dot(pt, radius=0.14 if i == 8 else 0.10, color=col, fill_opacity=op))
        return g

    # Living summit sonar pulse + 2 living signal beads active once graph connects
    summit_halo = Circle(radius=0.22, stroke_color=C_GOLD, stroke_width=2.2, stroke_opacity=0.0, fill_opacity=0.0).move_to(pts[8]).set_z_index(12)
    kn_st = {"t": 0.0}

    def _step_summit_halo(m, dt):
        kn_st["t"] += float(dt)
        u = float(progress.get_value())
        if u > 0.78:
            p = 0.5 + 0.5 * math.sin(kn_st["t"] * 3.0)
            target_d = 2.0 * (0.18 + 0.22 * p)
            if m.width > 1e-4:
                m.scale(target_d / m.width)
            m.move_to(pts[8]).set_stroke(opacity=0.72 * (1.0 - 0.65 * p) * min(1.0, (u - 0.78) / 0.20))
        else:
            m.set_stroke(opacity=0.0)

    summit_halo.add_updater(_step_summit_halo)
    summit_halo._is_living_fx = True

    summit_bar = always_redraw(_build_summit)
    graph = always_redraw(_build_graph)
    summit_tag = txt(summit_label, size=18, color=C_GOLD, max_w=2.4).move_to([1.42, 0.46, 0])

    return {
        "habits": habit_cards,
        "graph_box": graph_box,
        "summit_bar": summit_bar,
        "graph": graph,
        "summit_tag": summit_tag,
        "progress": progress,
        "static": VGroup(habit_cards, graph_box),
        "dynamic": VGroup(summit_bar, graph, summit_halo),
        "all": VGroup(habit_cards, graph_box, summit_bar, graph, summit_halo, summit_tag),
    }


def build_foundation_plinth(
    *,
    quote_en: str = "Today's progress becomes the foundation for tomorrow's growth.",
    quote_cn: str = "今天的每一步积累，都是明天成长的基石",
    strata: list[tuple[str, str, str]] | None = None,
    disclaimer: str = "",
) -> dict:
    """Stepped architectural foundation plinth carrying the closing quote and companion line."""
    q_en = txt(quote_en, size=24, color=C_GOLD, max_w=8.45).move_to([0.0, 1.32, 0])
    q_cn = txt(quote_cn, size=22, color=C_WHITE, max_w=8.20).move_to([0.0, 0.72, 0])

    default_strata = [
        ("明日跃迁 · 长期复利", C_GOLD, "#121826"),
        ("知识连接 · 技能滚雪球", "#D97706", C_WHITE),
        ("收益回流 · 持续再投入", "#2563EB", C_WHITE),
        ("今日微小进步 · 起点基石", "#16233E", C_MUTED),
    ]
    rows = strata or default_strata
    widths = [4.8, 5.9, 7.0, 8.1]
    layers = []
    for idx, (label, bg_col, fg_col) in enumerate(rows[:4]):
        w = widths[idx]
        y = 0.02 - idx * 0.56
        bg = RoundedRectangle(
            width=w, height=0.44, corner_radius=0.10,
            fill_color=bg_col, fill_opacity=0.95,
            stroke_color=C_BORDER if idx == 3 else bg_col, stroke_width=1.8,
        ).move_to([0.0, y, 0])
        lb = txt(label, size=18, color=fg_col, max_w=w - 0.5).move_to([0.0, y, 0])
        layers.append(VGroup(bg, lb))

    parts = [q_en, q_cn, *layers]
    disc_mob = None
    if disclaimer:
        disc_mob = txt(disclaimer, size=15, color=C_MUTED, weight=NORMAL, max_w=8.4).move_to([0.0, -2.24, 0])
        parts.append(disc_mob)

    return {
        "quote_en": q_en,
        "quote_cn": q_cn,
        "layers": layers,
        "disclaimer": disc_mob,
        "all": VGroup(*parts),
    }


def build_branching_tree(
    *,
    root_label: str = "复利思维的双重场景",
    left_branch: str = "财富积累",
    right_branch: str = "个人成长",
    leaves: list[tuple[str, str, str]] | None = None,
    focus_side: str = "right",
    root_color: str = C_GOLD,
    focus_color: str = C_MINT,
    dim_color: str = C_BORDER,
) -> dict:
    """Orthogonal branching concept tree with focused path highlight and stacked insight leaves.

    Distilled from HyperFrames' ``decision-tree`` pattern for Vagent's 1000x600 sky stage.
    Animate progressively: ``root`` -> ``elbow_dim`` + ``dim_branch`` -> ``elbow_focus``
    + ``focus_branch`` -> ``stem`` -> ``leaves[0]`` -> ``leaves[1]``.
    """
    focus_right = str(focus_side).lower() != "left"
    lx, rx = -2.28, 2.28
    root_y = 1.44
    elbow_y = 0.96
    branch_y = 0.46

    root_pill = pill(
        root_label, size=20, color=root_color, fill="#241D10", stroke=root_color,
        px=0.28, py=0.11, max_w=5.2,
    ).move_to([0.0, root_y, 0])

    r_bot = root_pill.get_bottom()[1]
    left_col = dim_color if focus_right else focus_color
    right_col = focus_color if focus_right else dim_color

    def _elbow_path(target_x: float, target_top_y: float, col: str, sw: float):
        vm = VMobject(stroke_color=col, stroke_width=sw)
        vm.set_points_as_corners([
            np.array([0.0, r_bot, 0.0]),
            np.array([0.0, elbow_y, 0.0]),
            np.array([target_x, elbow_y, 0.0]),
            np.array([target_x, target_top_y, 0.0]),
        ])
        return vm

    l_pill = pill(
        left_branch, size=19,
        color=C_MUTED if focus_right else focus_color,
        fill="#121B31" if focus_right else "#0D2528",
        stroke=left_col, px=0.34, py=0.11, max_w=3.3,
    ).move_to([lx, branch_y, 0])
    r_pill = pill(
        right_branch, size=19,
        color=focus_color if focus_right else C_MUTED,
        fill="#0D2528" if focus_right else "#121B31",
        stroke=right_col, px=0.34, py=0.11, max_w=3.3,
    ).move_to([rx, branch_y, 0])

    if focus_right:
        l_pill.set_opacity(0.62)
    else:
        r_pill.set_opacity(0.62)

    l_elbow = _elbow_path(lx, l_pill.get_top()[1], left_col, 2.4 if focus_right else 3.8)
    r_elbow = _elbow_path(rx, r_pill.get_top()[1], right_col, 3.8 if focus_right else 2.4)

    dim_branch = l_pill if focus_right else r_pill
    focus_branch = r_pill if focus_right else l_pill
    elbow_dim = l_elbow if focus_right else r_elbow
    elbow_focus = r_elbow if focus_right else l_elbow

    fx = rx if focus_right else lx
    stem_p0 = [fx, focus_branch.get_bottom()[1], 0]
    stem_p1 = [fx, -0.14, 0]
    stem_line = Line(stem_p0, stem_p1, color=focus_color, stroke_width=3.6)
    stem_pulse = living_pulse_dot(stem_p0, stem_p1, color=focus_color, speed=0.72, radius=0.05)
    stem = VGroup(stem_line, stem_pulse)

    default_leaves = [
        ("知识复利 · 理解力叠加", "今日知识 → 理解明天更复杂的知识", "#60A5FA"),
        ("技能复利 · 产出价值放大", "今日技能 → 创造未来更有价值的成果", C_GOLD),
    ]
    leaf_items = list(leaves or default_leaves)[:2]
    leaf_ys = [-0.62, -1.72]
    leaf_groups = []
    leaf_connectors = []
    for idx, ((tag_txt, body_txt, col), y) in enumerate(zip(leaf_items, leaf_ys)):
        bg = RoundedRectangle(
            width=8.10, height=0.92, corner_radius=0.16,
            fill_color=C_CARD, fill_opacity=0.94, stroke_color=col, stroke_width=2.4,
        ).move_to([0.0, y, 0])
        bar = RoundedRectangle(
            width=0.10, height=0.66, corner_radius=0.05,
            fill_color=col, fill_opacity=1.0, stroke_width=0,
        ).move_to([bg.get_left()[0] + 0.22, y, 0])
        living_glow_pulse(bar, min_op=0.60, max_op=1.0, freq=2.2, phase=idx * 1.1)
        t_tag = txt(tag_txt, size=17, color=col, max_w=7.3).move_to([0.0, y + 0.20, 0])
        t_tag.align_to(bar, LEFT).shift(RIGHT * 0.24)
        t_body = txt(body_txt, size=20, color=C_WHITE, max_w=7.3).move_to([0.0, y - 0.18, 0])
        t_body.align_to(bar, LEFT).shift(RIGHT * 0.24)
        leaf_groups.append(VGroup(bg, bar, t_tag, t_body))
        if idx == 1:
            c_p0 = [0.0, leaf_ys[0] - 0.46, 0]
            c_p1 = [0.0, leaf_ys[1] + 0.46, 0]
            conn = VGroup(
                Line(c_p0, c_p1, color=col, stroke_width=3.2),
                living_pulse_dot(c_p0, c_p1, color=col, speed=0.80, phase=0.35, radius=0.048),
            )
            leaf_connectors.append(conn)

    all_parts = [root_pill, elbow_dim, dim_branch, elbow_focus, focus_branch, stem, *leaf_connectors, *leaf_groups]
    return {
        "root": root_pill,
        "elbow_dim": elbow_dim,
        "elbow_focus": elbow_focus,
        "dim_branch": dim_branch,
        "focus_branch": focus_branch,
        "stem": stem,
        "leaf_connectors": leaf_connectors,
        "leaves": leaf_groups,
        "all": VGroup(*all_parts),
    }


def build_cursor_correction(
    *,
    card_tag: str = "复利的真正本质",
    wrong_text: str = "只是持续积累",
    right_text: str = "让积累本身产生新的积累",
    cursor_label: str = "本质",
    sub_note: str = "打破表层误解，抓住底层正反馈驱动力",
    accent_color: str = C_GOLD,
    error_color: str = C_RED,
    confirm_color: str = C_MINT,
) -> dict:
    """Seek-safe live cursor correction beat: red squiggle -> delete -> retype -> green confirm.

    Distilled from HyperFrames' ``decision-tree`` cursor edit pattern for Vagent's 1000x600 sky stage.
    Animate by playing ``progress.animate.set_value(1.0)`` with ``rate_functions.linear``.
    """
    card_w, card_h, cy = 8.15, 2.50, 0.16
    base_card = RoundedRectangle(
        width=card_w, height=card_h, corner_radius=0.20,
        fill_color=C_CARD, fill_opacity=0.94, stroke_color=C_BORDER, stroke_width=2.6,
    ).move_to([0.0, cy, 0])
    tag_mob = txt(card_tag, size=19, color=accent_color, max_w=7.4).move_to([0.0, cy + 0.78, 0])
    note_mob = txt(sub_note, size=18, color=C_MUTED, weight=NORMAL, max_w=8.2).move_to([0.0, -1.76, 0])

    # Pre-compute uniform text scale from the unscaled wider string so character size never jumps mid-edit
    probe_wrong = txt(wrong_text, size=34, color=C_WHITE, max_w=None)
    probe_right = txt(right_text, size=34, color=C_WHITE, max_w=None)
    target_scale = min(
        1.0,
        7.20 / max(probe_wrong.width, probe_right.width, 1e-6),
    )
    text_y = cy - 0.10

    progress = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    # Pre-build cursor, checkmark, and text cache -> eliminates 95% of per-frame Pango SVG parsing!
    _cursor_arrow = Polygon(
        np.array([0.0, 0.0, 0.0]),
        np.array([0.0, -0.34, 0.0]),
        np.array([0.11, -0.24, 0.0]),
        np.array([0.24, -0.25, 0.0]),
        fill_color=C_WHITE, fill_opacity=1.0,
        stroke_color=C_PANEL, stroke_width=2.0,
    )
    _cursor_badge = pill(
        cursor_label, size=16, color="#0B1324", fill=accent_color,
        fill_opacity=1.0, stroke=accent_color, px=0.14, py=0.06, max_w=1.5,
    )
    _cursor_badge.next_to(_cursor_arrow, RIGHT, buff=0.04).shift(DOWN * 0.14)
    _cursor_tpl = VGroup(_cursor_arrow, _cursor_badge)
    _chk_tpl = txt("✓", size=24, color="#06141A")
    _text_cache: dict[tuple[str, str], VMobject] = {}

    def _get_text_mob(disp: str, t_col: str):
        key = (disp, t_col)
        cached = _text_cache.get(key)
        if cached is None:
            cached = Text(disp, font=FONT, font_size=34, color=t_col, weight=BOLD).scale(target_scale)
            cached.move_to([0.0, text_y, 0])
            _text_cache[key] = cached
        return cached.copy()

    def _make_squiggle(x_left: float, x_right: float, y: float, opacity: float):
        span = max(0.30, x_right - x_left)
        n_seg = max(8, int(span * 7))
        pts = [
            np.array([
                x_left + span * (i / n_seg),
                y + (0.045 if i % 2 == 0 else -0.045),
                0.0,
            ])
            for i in range(n_seg + 1)
        ]
        sq = VMobject(stroke_color=error_color, stroke_width=3.2, stroke_opacity=opacity)
        sq.set_points_as_corners(pts)
        return sq

    def _make_cursor(x: float, y: float, opacity: float):
        cur = _cursor_tpl.copy().move_to([x, y, 0], aligned_edge=UP + LEFT)
        if opacity < 0.99:
            cur.set_opacity(opacity)
        return cur

    def _build_dynamic():
        u = max(0.0, min(1.0, float(progress.get_value())))
        t = clk["t"]
        g = VGroup()

        # Selection border: blue during editing, mint with gentle breathing when confirmed
        if u > 0.16:
            border_col = confirm_color if u >= 0.84 else "#38BDF8"
            border_op = min(1.0, (u - 0.16) / 0.10)
            if u >= 0.95:
                border_op *= 0.84 + 0.16 * math.sin(t * 2.4)
            sel = RoundedRectangle(
                width=card_w + 0.12, height=card_h + 0.12, corner_radius=0.22,
                fill_opacity=0.0, stroke_color=border_col, stroke_width=3.4, stroke_opacity=border_op,
            ).move_to([0.0, cy, 0])
            g.add(sel)

        # Text state transitions across [0..1]
        show_caret = False
        if u < 0.22:
            disp = wrong_text
            t_col = "#FCA5A5"
            sq_op = 1.0
        elif u < 0.38:
            del_p = (u - 0.22) / 0.16
            keep = max(0, int(round(len(wrong_text) * (1.0 - del_p))))
            disp = wrong_text[:keep]
            t_col = "#FCA5A5"
            sq_op = max(0.0, 1.0 - del_p * 2.0)
            show_caret = True
        elif u < 0.82:
            type_p = (u - 0.38) / 0.44
            show_n = max(1, int(round(len(right_text) * type_p)))
            disp = right_text[:show_n]
            t_col = C_WHITE
            sq_op = 0.0
            show_caret = True
        else:
            disp = right_text
            t_col = C_WHITE
            sq_op = 0.0
            show_caret = True  # Living blinking editor caret during post-confirm holds!

        text_right_x = 0.0
        if disp:
            t_mob = _get_text_mob(disp, t_col)
            g.add(t_mob)
            text_right_x = t_mob.get_right()[0]
            if sq_op > 0.02:
                g.add(_make_squiggle(t_mob.get_left()[0], t_mob.get_right()[0], t_mob.get_bottom()[1] - 0.10, sq_op))
        else:
            text_right_x = 0.0

        if show_caret:
            caret_op = 1.0 if u < 0.82 else (0.18 + 0.82 * (0.5 + 0.5 * math.sin(t * 5.2)))
            caret_col = "#38BDF8" if u < 0.82 else confirm_color
            caret = Line(
                [text_right_x + 0.10, text_y + 0.25, 0],
                [text_right_x + 0.10, text_y - 0.25, 0],
                color=caret_col, stroke_width=3.2, stroke_opacity=caret_op,
            )
            g.add(caret)

        # Pointer swoops from lower-right outside card -> editing position -> parks cleanly lower-right inside card
        start_x, start_y = 3.45, -1.35
        edit_x, edit_y = min(3.15, max(1.65, text_right_x + 0.22)), text_y - 0.12
        park_x, park_y = 2.68, cy - 0.62
        if u < 0.22:
            e = rate_functions.ease_out_cubic(u / 0.22)
            cx_pos = start_x + (edit_x - start_x) * e
            cy_pos = start_y + (edit_y - start_y) * e
            c_op = min(1.0, u / 0.08)
        elif u < 0.82:
            cx_pos, cy_pos, c_op = edit_x, edit_y, 1.0
        else:
            e = rate_functions.ease_out_cubic((u - 0.82) / 0.18)
            cx_pos = edit_x + (park_x - edit_x) * e
            cy_pos = edit_y + (park_y - edit_y) * e
            c_op = 1.0
        if c_op > 0.02:
            g.add(_make_cursor(cx_pos, cy_pos, c_op))

        # Green confirm checkmark badge pops in at top-right corner with subtle living sonar ring
        if u >= 0.84:
            pop = rate_functions.ease_out_back(min(1.0, (u - 0.84) / 0.14))
            rad = max(0.05, 0.30 * pop)
            chk_pos = np.array([card_w / 2.0 - 0.06, cy + card_h / 2.0 - 0.04, 0])
            if u >= 0.96:
                beat = 0.5 + 0.5 * math.sin(t * 2.8)
                g.add(Circle(
                    radius=0.32 + 0.14 * beat,
                    stroke_color=confirm_color, stroke_width=2.0,
                    stroke_opacity=0.55 * (1.0 - 0.68 * beat), fill_opacity=0.0,
                ).move_to(chk_pos))
            c_ring = Circle(
                radius=rad, fill_color=confirm_color, fill_opacity=1.0,
                stroke_color=C_PANEL, stroke_width=3.0,
            ).move_to(chk_pos)
            chk = _chk_tpl.copy().scale(max(0.2, pop)).move_to(chk_pos)
            g.add(c_ring, chk)

        return g

    dynamic = VGroup(clock_mob, always_redraw(_build_dynamic).set_z_index(10))
    static_grp = VGroup(base_card, tag_mob, note_mob).set_z_index(1)
    return {
        "card": base_card,
        "tag": tag_mob,
        "note": note_mob,
        "dynamic": dynamic,
        "progress": progress,
        "static": static_grp,
        "all": VGroup(static_grp, dynamic),
    }


def build_spatial_reflow_checklist(
    *,
    kicker: str = "CORE THESIS · 核心总结",
    hero_title: str = "核心观点总览",
    hero_sub: str = "从底层逻辑到可执行动作",
    dock_badge: str = "核心拆解",
    items: list[tuple[str, ...]] | None = None,
    hero_color: str = C_GOLD,
) -> dict:
    """Living spatial-reflow checklist: centered thesis morphs into a top dock bar as 3 spotlighted rows connect via a glowing spine.

    Distilled from HyperFrames' ``product-promo`` living-canvas pattern and calibrated to Vagent's 1000x600 sky stage.

    Typical usage inside ``SkyStageScene``::

        comp = build_spatial_reflow_checklist(...)
        self.add(comp["backdrop"])
        self.go(comp["enter_hero"](), run_time=0.85)
        self.sync_to(t_reflow)
        self.go(comp["reflow_to_dock"](), run_time=0.88)
        for i in range(len(comp["rows"])):
            self.sync_to(row_ts[i])
            self.go(comp["enter_row"](i), run_time=0.50)
            self.go(comp["spotlight_row"](i), run_time=0.46)
        self.sync_to(t_unify)
        self.go(comp["unify_rows"](), run_time=0.48)
        self.fade_out_act(comp["all"], before_t=t_end)
    """
    # 1. Subtle micro dot-matrix grid + velvety 22-step ambient halo (zero banding)
    grid = VGroup()
    for x in np.linspace(-4.35, 4.35, 22):
        for y in np.linspace(-2.35, 2.35, 13):
            grid.add(Dot([x, y, 0.0], radius=0.014, color="#64748B", fill_opacity=0.22))

    halo = VGroup()
    steps = 22
    for i in range(steps, 0, -1):
        f = i / float(steps)
        halo.add(
            Circle(
                radius=2.8 * f,
                fill_color=hero_color,
                fill_opacity=0.022 * ((1.0 - f * 0.85) ** 1.4),
                stroke_width=0,
            )
        )
    halo.move_to([0.0, 0.08, 0.0])

    # 2. Centered Hero Thesis Card
    hero_box = RoundedRectangle(
        width=7.80,
        height=2.18,
        corner_radius=0.24,
        fill_color="#121D38",
        fill_opacity=0.94,
        stroke_color=hero_color,
        stroke_width=3.0,
    ).move_to([0.0, 0.08, 0.0])
    hero_glint = Line(
        [-2.4, 1.16, 0.0],
        [2.4, 1.16, 0.0],
        stroke_color="#FFF3C4",
        stroke_width=2.2,
        stroke_opacity=0.75,
    )
    hero_kicker = txt(kicker, size=16, color=hero_color, max_w=6.8).move_to([0.0, 0.74, 0.0])
    hero_title_mob = txt(hero_title, size=40, color=C_WHITE, max_w=7.2).move_to([0.0, 0.14, 0.0])
    hero_sub_mob = txt(hero_sub, size=22, color=C_MUTED, weight=NORMAL, max_w=6.8).move_to([0.0, -0.48, 0.0])

    # 3. Target Full-Width Top Dock Bar (true architectural reflow, flush with lower cards)
    dock_y = 1.84
    dock_w = 8.46
    dock_h = 0.88
    dock_box = RoundedRectangle(
        width=dock_w,
        height=dock_h,
        corner_radius=0.18,
        fill_color="#131E3A",
        fill_opacity=0.96,
        stroke_color=hero_color,
        stroke_width=2.6,
    ).move_to([0.0, dock_y, 0.0])
    dock_title = txt(hero_title, size=25, color=C_WHITE, max_w=5.2)
    dock_title.move_to([dock_box.get_left()[0] + 0.36 + dock_title.width / 2, dock_y, 0.0])
    dock_badge_mob = pill(
        dock_badge,
        size=16,
        color="#0B1324",
        fill=hero_color,
        stroke=hero_color,
        px=0.20,
        py=0.07,
        max_w=2.2,
    )
    dock_badge_mob.move_to([dock_box.get_right()[0] - 0.28 - dock_badge_mob.width / 2, dock_y, 0.0])
    dock_glint = Line(
        [-3.2, dock_y + dock_h / 2 - 0.01, 0.0],
        [3.2, dock_y + dock_h / 2 - 0.01, 0.0],
        stroke_color="#FFF3C4",
        stroke_width=2.0,
        stroke_opacity=0.65,
    )

    # 4. Three Connected Spotlight Checklist Rows + Vertical Energy Spine
    default_items = [
        ("01", "选对有长期价值的方向", "方向不对，时间越久偏离越远", "#38BDF8"),
        ("02", "持续投入，不断积累", "让上一轮产出滚进下一轮基数", C_MINT),
        ("03", "让时间放大你的努力", "前期蓄势，后期迎来指数拐点", C_GOLD),
    ]
    raw_items = list(items or default_items)[:3]
    rail_x = -3.76
    card_cx = 0.42
    card_w = 7.62
    card_h = 0.90
    ys = [0.56, -0.54, -1.64][:len(raw_items)]
    bg_fills = ["#101C36", "#0E2030", "#201A0F"]

    rows: list[dict] = []
    prev_y = dock_y - dock_h / 2
    for idx, (entry, y) in enumerate(zip(raw_items, ys)):
        if len(entry) >= 4:
            num, headline, detail, accent = entry[0], entry[1], entry[2], entry[3]
        elif len(entry) == 3:
            num, headline, detail, accent = entry[0], entry[1], "", entry[2]
        else:
            num, headline, detail, accent = f"0{idx + 1}", entry[0], "", C_GOLD if idx == 2 else C_MINT

        bg_fill = bg_fills[min(idx, len(bg_fills) - 1)]
        seg = Line(
            [rail_x, prev_y, 0.0],
            [rail_x, y + 0.26, 0.0],
            stroke_color=accent,
            stroke_width=3.6,
        )
        node_ring = Circle(
            radius=0.25,
            fill_color="#0D162B",
            fill_opacity=1.0,
            stroke_color=accent,
            stroke_width=3.0,
        ).move_to([rail_x, y, 0.0])
        node_txt = txt(str(num), size=16, color=accent, max_w=0.40).move_to([rail_x, y, 0.0])
        node = VGroup(node_ring, node_txt)

        bg = RoundedRectangle(
            width=card_w,
            height=card_h,
            corner_radius=0.16,
            fill_color=bg_fill,
            fill_opacity=0.95,
            stroke_color=accent,
            stroke_width=2.8,
        ).move_to([card_cx, y, 0.0])
        left_bar = RoundedRectangle(
            width=0.09,
            height=0.60,
            corner_radius=0.04,
            fill_color=accent,
            fill_opacity=1.0,
            stroke_width=0,
        ).move_to([bg.get_left()[0] + 0.20, y, 0.0])
        living_glow_pulse(left_bar, min_op=0.62, max_op=1.0, freq=2.2, phase=idx * 0.8)

        if detail:
            t_main = txt(headline, size=23, color=C_WHITE, max_w=5.8)
            t_main.move_to([0.0, y + 0.16, 0.0]).align_to(left_bar, LEFT).shift(RIGHT * 0.26)
            t_sub = txt(detail, size=15, color=C_MUTED, weight=NORMAL, max_w=5.8)
            t_sub.move_to([0.0, y - 0.20, 0.0]).align_to(left_bar, LEFT).shift(RIGHT * 0.26)
            card_core = VGroup(bg, left_bar, t_main, t_sub)
        else:
            t_main = txt(headline, size=24, color=C_WHITE, max_w=5.8)
            t_main.move_to([0.0, y, 0.0]).align_to(left_bar, LEFT).shift(RIGHT * 0.26)
            card_core = VGroup(bg, left_bar, t_main)

        chk_center = np.array([bg.get_right()[0] - 0.44, y, 0.0])
        chk_col = C_GOLD if idx == len(raw_items) - 1 else C_MINT
        chk_ring = Circle(
            radius=0.23,
            fill_color="#092723" if chk_col == C_MINT else "#221A0C",
            fill_opacity=0.95,
            stroke_color=chk_col,
            stroke_width=2.6,
        ).move_to(chk_center)
        chk_tick = VMobject(stroke_color=chk_col, stroke_width=3.6, stroke_opacity=1.0)
        chk_tick.set_points_as_corners([
            np.array([chk_center[0] - 0.10, chk_center[1] - 0.01, 0.0]),
            np.array([chk_center[0] - 0.02, chk_center[1] - 0.09, 0.0]),
            np.array([chk_center[0] + 0.12, chk_center[1] + 0.09, 0.0]),
        ])
        chk = VGroup(chk_ring, chk_tick).set_z_index(12)
        card_core.set_z_index(4)

        sheen = Polygon(
            [bg.get_left()[0] + 0.10, y - card_h / 2 + 0.04, 0.0],
            [bg.get_left()[0] + 0.55, y - card_h / 2 + 0.04, 0.0],
            [bg.get_left()[0] + 0.90, y + card_h / 2 - 0.04, 0.0],
            [bg.get_left()[0] + 0.45, y + card_h / 2 - 0.04, 0.0],
            fill_color=C_WHITE,
            fill_opacity=0.14,
            stroke_width=0,
        ).set_z_index(14)

        row_all = VGroup(seg, node, card_core, chk)
        rows.append({
            "seg": seg,
            "node": node,
            "card_core": card_core,
            "check": chk,
            "sheen": sheen,
            "card_w": card_w,
            "all": row_all,
        })
        prev_y = y - 0.26

    # Ergonomic animation factories preserving exact timeline sync control
    def _enter_hero():
        return LaggedStart(
            FadeIn(hero_box, scale=0.90),
            FadeIn(hero_glint, shift=RIGHT * 0.4),
            FadeIn(hero_kicker, shift=UP * 0.14),
            FadeIn(hero_title_mob, shift=UP * 0.18),
            FadeIn(hero_sub_mob, shift=UP * 0.14),
            lag_ratio=0.12,
        )

    def _reflow_to_dock():
        return AnimationGroup(
            Transform(hero_box, dock_box),
            Transform(hero_title_mob, dock_title),
            Transform(hero_glint, dock_glint),
            FadeOut(hero_kicker, shift=UP * 0.25),
            FadeOut(hero_sub_mob, shift=RIGHT * 0.4),
            FadeIn(dock_badge_mob, shift=LEFT * 0.35),
            halo.animate.scale(0.65).move_to([0.0, dock_y, 0.0]),
            rate_func=rate_functions.ease_in_out_cubic,
        )

    def _enter_row(idx: int):
        row = rows[idx]
        anims = [
            Create(row["seg"], run_time=0.26),
            FadeIn(row["node"], scale=0.6, run_time=0.28),
            FadeIn(row["card_core"], shift=LEFT * 0.30, run_time=0.42, rate_func=rate_functions.ease_out_back),
        ]
        if idx > 0:
            prev = rows[idx - 1]
            anims.extend([
                prev["card_core"].animate.set_opacity(0.55).scale(1.0 / 1.02),
                prev["check"][0].animate.set_opacity(0.55),
                prev["check"][1].animate.set_stroke(opacity=0.55),
            ])
        return AnimationGroup(*anims, lag_ratio=0.10)

    def _spotlight_row(idx: int):
        row = rows[idx]
        return AnimationGroup(
            row["card_core"].animate.scale(1.02),
            Create(row["check"][0], run_time=0.26),
            Create(row["check"][1], run_time=0.24),
            FadeOut(row["sheen"], shift=RIGHT * (row["card_w"] - 1.05), run_time=0.44),
            rate_func=rate_functions.ease_out_cubic,
        )

    def _unify_rows():
        anims = []
        for idx, row in enumerate(rows):
            if idx < len(rows) - 1:
                anims.extend([
                    row["card_core"].animate.set_opacity(1.0),
                    row["check"][0].animate.set_opacity(1.0),
                    row["check"][1].animate.set_stroke(opacity=1.0),
                ])
            else:
                anims.append(row["card_core"].animate.scale(1.0 / 1.02))
        return AnimationGroup(*anims, rate_func=rate_functions.ease_out_cubic)

    backdrop = VGroup(grid, halo)
    docked_all = VGroup(backdrop, hero_box, hero_glint, hero_title_mob, dock_badge_mob, *[r["all"] for r in rows])
    return {
        "backdrop": backdrop,
        "grid": grid,
        "halo": halo,
        "hero_box": hero_box,
        "hero_glint": hero_glint,
        "hero_kicker": hero_kicker,
        "hero_title": hero_title_mob,
        "hero_sub": hero_sub_mob,
        "dock_box": dock_box,
        "dock_glint": dock_glint,
        "dock_title": dock_title,
        "dock_badge": dock_badge_mob,
        "rows": rows,
        "enter_hero": _enter_hero,
        "reflow_to_dock": _reflow_to_dock,
        "enter_row": _enter_row,
        "spotlight_row": _spotlight_row,
        "unify_rows": _unify_rows,
        "all": docked_all,
    }


def build_distance_compress_meters(
    *,
    left_node: str = "想法",
    right_node: str = "成果",
    accel_label: str = "AI 加速",
    before_status: str = "传统链路",
    after_status: str = "距离大幅缩短 ↓",
    card_tag: str = "AI 无法替代的核心投入",
    meters: list[tuple[str, float, str]] | None = None,
    accel_color: str = "#38BDF8",
    right_color: str = C_MINT,
    card_color: str = C_GOLD,
) -> dict:
    """Two-tier craft motif: upper animated distance-compression bridge + lower live human effort meters.

    Animate by playing:
    - ``compress.animate.set_value(1.0)`` (pulls ``left_node`` & ``right_node`` closer around ``accel_label``)
    - ``meter1.animate.set_value(target1)`` and ``meter2.animate.set_value(target2)``
    """
    m_specs = list(meters or [
        ("时间与注意力投入", 92.0, C_MINT),
        ("对质量的持续追求", 100.0, C_GOLD),
    ])[:2]

    # Upper sub-panel: animated distance compression (y: 0.25..1.85)
    top_box = RoundedRectangle(
        width=8.40,
        height=1.62,
        corner_radius=0.18,
        fill_color="#111C35",
        fill_opacity=0.92,
        stroke_color=C_BORDER,
        stroke_width=2.2,
    ).move_to([0.0, 0.96, 0.0])

    # Lower sub-panel: irreplaceable human craft meters (y: -2.20..-0.14)
    bot_box = RoundedRectangle(
        width=8.40,
        height=2.04,
        corner_radius=0.18,
        fill_color="#0D162B",
        fill_opacity=0.96,
        stroke_color=card_color,
        stroke_width=2.6,
    ).move_to([0.0, -1.16, 0.0])
    bot_tag = txt(card_tag, size=18, color=card_color, max_w=7.8).move_to([0.0, -0.44, 0.0])

    compress = ValueTracker(0.0)
    meter1 = ValueTracker(0.0)
    meter2 = ValueTracker(0.0)

    def _build_top_dynamic():
        u = max(0.0, min(1.0, float(compress.get_value())))
        cy = 0.78
        shift = u * 1.38
        lx = -3.12 + shift
        rx = 3.12 - shift

        status_col = right_color if u > 0.55 else C_MUTED
        status_str = after_status if u > 0.55 else before_status
        st_lbl = txt(status_str, size=17, color=status_col, max_w=3.2).move_to([2.45, 1.48, 0.0])
        pair_lbl = txt(f"{left_node} → {right_node}", size=17, color=accel_color, max_w=3.2).move_to([-2.65, 1.48, 0.0])

        bridge = DashedLine(
            [lx + 0.84, cy, 0.0],
            [rx - 0.84, cy, 0.0],
            color=accel_color if u > 0.30 else C_BORDER,
            stroke_width=3.6,
            dash_length=0.12,
        )
        n_left = pill(
            left_node, size=20, color=C_WHITE, fill="#16294E", stroke=accel_color,
            px=0.28, py=0.11, max_w=1.80,
        ).move_to([lx, cy, 0.0])
        n_right = pill(
            right_node, size=20, color="#06141A", fill=right_color, stroke=right_color,
            px=0.28, py=0.11, max_w=1.80,
        ).move_to([rx, cy, 0.0])

        g = VGroup(pair_lbl, st_lbl, bridge, n_left, n_right)
        if u > 0.04:
            ap = pill(
                accel_label, size=18, color="#081122", fill=accel_color, stroke=accel_color,
                px=0.22, py=0.09, max_w=1.95,
            ).scale(0.84 + 0.16 * min(1.0, u / 0.25)).move_to([0.0, cy, 0.0])
            g.add(ap)
        return g

    def _build_meters_dynamic():
        g = VGroup()
        track_w = 7.60
        row_ys = [-1.02, -1.78]
        vals = [float(meter1.get_value()), float(meter2.get_value())]
        for (lbl, _target, col), y, val in zip(m_specs, row_ys, vals):
            pct = max(0.0, min(100.0, val))
            t_lbl = txt(lbl, size=18, color=C_WHITE, max_w=5.6)
            t_lbl.move_to([0.0, y + 0.22, 0.0]).align_to(bot_box, LEFT).shift(RIGHT * 0.40)
            t_pct = txt(f"{int(round(pct))}%", size=19, color=col, max_w=1.4)
            t_pct.move_to([0.0, y + 0.22, 0.0]).align_to(bot_box, RIGHT).shift(LEFT * 0.40)

            track = RoundedRectangle(
                width=track_w, height=0.24, corner_radius=0.10,
                fill_color="#1A2744", fill_opacity=0.95, stroke_color=C_BORDER, stroke_width=1.2,
            ).move_to([0.0, y - 0.12, 0.0])
            g.add(t_lbl, t_pct, track)
            if pct > 1.0:
                fw = max(0.18, (track_w - 0.06) * (pct / 100.0))
                bar = RoundedRectangle(
                    width=fw, height=0.18, corner_radius=0.08,
                    fill_color=col, fill_opacity=0.95, stroke_width=0,
                ).move_to([track.get_left()[0] + 0.03 + fw / 2.0, y - 0.12, 0.0])
                g.add(bar)
        return g

    top_dyn = always_redraw(_build_top_dynamic).set_z_index(10)
    bot_dyn = always_redraw(_build_meters_dynamic).set_z_index(10)
    static_grp = VGroup(top_box, bot_box, bot_tag).set_z_index(1)
    dynamic_grp = VGroup(top_dyn, bot_dyn).set_z_index(10)
    return {
        "top_box": top_box,
        "bot_box": bot_box,
        "bot_tag": bot_tag,
        "compress": compress,
        "meter1": meter1,
        "meter2": meter2,
        "top_dynamic": top_dyn,
        "meters_dynamic": bot_dyn,
        "static": static_grp,
        "dynamic": dynamic_grp,
        "all": VGroup(static_grp, dynamic_grp),
    }


def build_recharge_breather(
    *,
    center_label: str = "慢下来",
    charge_label: str = "热情续航能量",
    start_pct: float = 42.0,
    end_pct: float = 100.0,
    sub_note: str = "休息不是停滞，而是让热爱走得更远",
    ring_color: str = C_MINT,
    accent_color: str = C_GOLD,
) -> dict:
    """Serene breathing interlude: pulsing concentric rings on left + live recharge meter card on right.

    Animate by playing ``breath.animate.set_value(1.5)`` and ``charge.animate.set_value(end_pct)``.
    """
    cx, cy = -2.28, 0.12
    card_cx = 1.92
    card_box = RoundedRectangle(
        width=4.55,
        height=2.36,
        corner_radius=0.20,
        fill_color=C_CARD,
        fill_opacity=0.94,
        stroke_color=ring_color,
        stroke_width=2.6,
    ).move_to([card_cx, cy, 0.0])

    c_lbl = txt(charge_label, size=20, color=C_WHITE, max_w=4.0).move_to([card_cx, cy + 0.72, 0.0])
    note_mob = txt(sub_note, size=18, color=C_MUTED, weight=NORMAL, max_w=8.4).move_to([0.0, -1.88, 0.0])

    breath = ValueTracker(0.0)
    charge = ValueTracker(float(start_pct))

    def _build_rings():
        phase = float(breath.get_value())
        pulse = 0.5 - 0.5 * math.cos(phase * 2.0 * math.pi)  # smooth 0..1..0 breath wave
        r_outer = Circle(
            radius=1.32 + 0.22 * pulse,
            fill_color=ring_color, fill_opacity=0.06 + 0.04 * pulse,
            stroke_color=ring_color, stroke_width=2.0, stroke_opacity=0.28 + 0.18 * pulse,
        ).move_to([cx, cy, 0.0])
        r_mid = Circle(
            radius=0.96 + 0.14 * pulse,
            fill_color=ring_color, fill_opacity=0.10 + 0.06 * pulse,
            stroke_color=ring_color, stroke_width=2.6, stroke_opacity=0.52 + 0.22 * pulse,
        ).move_to([cx, cy, 0.0])
        r_core = Circle(
            radius=0.62,
            fill_color="#092723", fill_opacity=0.98,
            stroke_color=ring_color, stroke_width=3.2,
        ).move_to([cx, cy, 0.0])
        lbl = txt(center_label, size=22, color="#ECFDF5", max_w=1.08).move_to([cx, cy, 0.0])
        return VGroup(r_outer, r_mid, r_core, lbl)

    def _build_charge():
        pct = max(0.0, min(100.0, float(charge.get_value())))
        val_col = accent_color if pct >= 95.0 else ring_color
        pct_txt = txt(f"{int(round(pct))}%", size=38, color=val_col, max_w=2.4).move_to([card_cx, cy + 0.04, 0.0])

        track_w = 3.85
        track = RoundedRectangle(
            width=track_w, height=0.32, corner_radius=0.14,
            fill_color="#0B1324", fill_opacity=0.96, stroke_color=C_BORDER, stroke_width=1.4,
        ).move_to([card_cx, cy - 0.66, 0.0])
        g = VGroup(pct_txt, track)
        if pct > 1.0:
            fw = max(0.22, (track_w - 0.08) * (pct / 100.0))
            bar = RoundedRectangle(
                width=fw, height=0.24, corner_radius=0.11,
                fill_color=val_col, fill_opacity=0.95, stroke_width=0,
            ).move_to([track.get_left()[0] + 0.04 + fw / 2.0, cy - 0.66, 0.0])
            g.add(bar)
        return g

    rings_dyn = always_redraw(_build_rings).set_z_index(10)
    charge_dyn = always_redraw(_build_charge).set_z_index(10)
    static_grp = VGroup(card_box, c_lbl, note_mob).set_z_index(1)
    dynamic_grp = VGroup(rings_dyn, charge_dyn).set_z_index(10)
    return {
        "card": card_box,
        "label": c_lbl,
        "note": note_mob,
        "breath": breath,
        "charge": charge,
        "rings": rings_dyn,
        "charge_bar": charge_dyn,
        "static": static_grp,
        "dynamic": dynamic_grp,
        "all": VGroup(static_grp, dynamic_grp),
    }


# ---------------------------------------------------------------------------
# Visual-Metaphor-First Primitives (Zero-Sentence / Mute-Text-Test Motifs)
# Every primitive conveys its semantics via geometry, proportion, and motion
# with at most 2–4 ultra-short anchor labels (never sentences inside boxes).
# ---------------------------------------------------------------------------

def build_spotlight_defocus(
    *,
    noise_label: str = "分心",
    focus_label: str = "专注",
    accent_color: str = C_GOLD,
    core_color: str = C_MINT,
    seed: int = 202611,
) -> dict:
    """Optical defocus metaphor: noisy surrounding clutter fades out until only one sharp golden target remains.

    Animate by playing ``focus.animate.set_value(1.0)`` (0.0 = noisy/distracted, 1.0 = laser focused).
    """
    rng = random.Random(int(seed))
    # Precompute deterministic peripheral distractors strictly outside the central focal window
    clutter: list[tuple[str, float, float, float, float]] = []
    for _ in range(44):
        x = rng.uniform(-4.15, 4.15)
        y = rng.uniform(-2.05, 1.85)
        if abs(x) < 1.68 and abs(y - 0.02) < 1.05:
            continue
        kind = rng.choice(["bar", "dot", "ring", "tick"])
        w = rng.uniform(0.18, 0.72)
        h = rng.uniform(0.06, 0.24)
        clutter.append((kind, x, y, w, h))

    focus = ValueTracker(0.0)

    def _build_dynamic():
        u = max(0.0, min(1.0, float(focus.get_value())))
        e = rate_functions.ease_in_out_cubic(u)
        g = VGroup()

        # 1. Peripheral noise field (crisp & distracting at u=0 -> soft faded ghost at u=1)
        noise_op = max(0.04, 0.62 * (1.0 - 0.90 * e))
        # Subtle stadium/banner noise lines across upper edge
        for row_y in (1.72, 1.46, -1.86):
            g.add(Line([-4.10, row_y, 0.0], [4.10, row_y, 0.0], stroke_color="#64748B", stroke_width=1.4, stroke_opacity=noise_op * 0.55))
        for kind, x, y, w, h in clutter:
            if kind == "bar":
                g.add(RoundedRectangle(
                    width=w, height=h, corner_radius=0.03,
                    fill_color="#94A3B8", fill_opacity=noise_op * 0.42,
                    stroke_color="#94A3B8", stroke_width=1.2, stroke_opacity=noise_op * 0.85,
                ).move_to([x, y, 0.0]))
            elif kind == "dot":
                g.add(Dot([x, y, 0.0], radius=0.045 + 0.03 * e, color="#94A3B8", fill_opacity=noise_op * 0.80))
            elif kind == "ring":
                g.add(Circle(
                    radius=0.14 + 0.04 * e, fill_opacity=0.0,
                    stroke_color="#64748B", stroke_width=1.4, stroke_opacity=noise_op * 0.75,
                ).move_to([x, y, 0.0]))
            else:
                g.add(Line([x - w * 0.35, y, 0.0], [x + w * 0.35, y, 0.0], stroke_color="#CBD5E1", stroke_width=1.6, stroke_opacity=noise_op * 0.72))

        # 2. Central optical viewfinder / goalframe + luminous core orb
        cy = 0.02
        fw, fh = 3.10 - 0.20 * e, 1.82 - 0.10 * e
        # Soft ambient glow behind focal target
        for k, rad in enumerate((1.55, 1.12, 0.72)):
            g.add(Circle(
                radius=rad, fill_color=accent_color,
                fill_opacity=(0.035 + 0.055 * e) * (k + 1) / 3.0,
                stroke_width=0,
            ).move_to([0.0, cy, 0.0]))

        # Open golden goalframe / focal aperture (top + left + right + subtle bottom ticks)
        frame_col = accent_color if e > 0.25 else "#94A3B8"
        frame_sw = 2.4 + 2.4 * e
        frame_op = 0.48 + 0.52 * e
        p_bl = np.array([-fw / 2, cy - fh / 2, 0.0])
        p_tl = np.array([-fw / 2, cy + fh / 2, 0.0])
        p_tr = np.array([fw / 2, cy + fh / 2, 0.0])
        p_br = np.array([fw / 2, cy - fh / 2, 0.0])
        goal = VMobject(stroke_color=frame_col, stroke_width=frame_sw, stroke_opacity=frame_op)
        goal.set_points_as_corners([p_bl, p_tl, p_tr, p_br])
        g.add(goal)

        # Corner optical lock brackets
        blen = 0.28
        for sx, sy in ((-1, 1), (1, 1), (-1, -1), (1, -1)):
            cx0, cy0 = sx * (fw / 2 + 0.14), cy + sy * (fh / 2 + 0.14)
            brk = VMobject(stroke_color=accent_color, stroke_width=2.6, stroke_opacity=0.20 + 0.80 * e)
            brk.set_points_as_corners([
                np.array([cx0 - sx * blen, cy0, 0.0]),
                np.array([cx0, cy0, 0.0]),
                np.array([cx0, cy0 - sy * blen, 0.0]),
            ])
            g.add(brk)

        # Focal core orb (ball / signal) at lower-center of frame
        orb_y = cy - fh * 0.24
        g.add(Circle(
            radius=0.18 + 0.03 * e, fill_color=core_color if e > 0.45 else C_WHITE,
            fill_opacity=0.85 + 0.15 * e, stroke_color=accent_color, stroke_width=2.6,
        ).move_to([0.0, orb_y, 0.0]))

        # Minimal 2-word anchor label crossfading from noise_label -> focus_label
        if u < 0.45:
            lbl = txt(noise_label, size=32, color="#E2E8F0", max_w=2.5).move_to([0.0, cy + 0.22, 0.0])
            lbl.set_opacity(max(0.0, 1.0 - u / 0.45))
            g.add(lbl)
        if u > 0.35:
            lbl2 = txt(focus_label, size=34, color=accent_color, max_w=2.6).move_to([0.0, cy + 0.22, 0.0])
            lbl2.set_opacity(min(1.0, (u - 0.35) / 0.35))
            g.add(lbl2)

        return g

    dyn = always_redraw(_build_dynamic).set_z_index(10)
    return {"focus": focus, "progress": focus, "dynamic": dyn, "all": dyn}


def build_scale_distortion(
    *,
    mode: str = "halo",
    core_label: str = "现实",
    outer_label: str = "灾难化想象",
    observer_label: str = "",
    left_label: str = "此刻感受",
    right_label: str = "多年以后",
    scar_label: str = "一道疤痕",
    core_color: str = C_MINT,
    outer_color: str = C_RED,
    tree_color: str = "#F5E6C8",
) -> dict:
    """Proportion & scale metaphor in two modes:

    - ``mode="halo"``: tiny crisp reality dot vs giant pulsing concentric dashed explosion rings (catastrophizing / risk blast radius).
    - ``mode="growth"``: split frame comparing a thin sapling with a huge notch vs a towering grown tree where that exact notch is a tiny glowing scar.

    Animate by playing ``expand.animate.set_value(1.0)`` (or ``grow`` / ``progress``).
    """
    tracker = ValueTracker(0.0)
    use_growth = str(mode).lower() == "growth"

    if not use_growth:
        def _build_halo():
            u = max(0.0, min(1.0, float(tracker.get_value())))
            e = rate_functions.ease_out_cubic(u)
            g = VGroup()

            cx, cy = (0.95, -0.05) if observer_label else (0.0, -0.08)
            if observer_label:
                ox = -3.15
                g.add(Line([ox + 0.38, cy, 0.0], [cx - 0.16, cy, 0.0], stroke_color=C_BORDER, stroke_width=2.0, stroke_opacity=0.65))
                obs_ring = Circle(radius=0.34, fill_color=C_CARD, fill_opacity=0.95, stroke_color=C_MUTED, stroke_width=2.2).move_to([ox, cy, 0.0])
                obs_dot = Dot([ox, cy, 0.0], radius=0.09, color=C_WHITE)
                obs_txt = txt(observer_label, size=18, color=C_MUTED, max_w=1.8).move_to([ox, cy - 0.62, 0.0])
                g.add(obs_ring, obs_dot, obs_txt)

            # Giant expanding concentric dashed rings around the tiny core
            if e > 0.02:
                for ring_i, (base_r, n_seg, op_scale, sw) in enumerate((
                    (0.72, 16, 0.78, 2.6),
                    (1.20, 22, 0.56, 2.2),
                    (1.68, 28, 0.38, 1.8),
                    (2.08, 34, 0.24, 1.5),
                )):
                    rad = 0.20 + (base_r - 0.20) * e
                    rot = u * (0.45 if ring_i % 2 == 0 else -0.35)
                    # Translucent tint fill on innermost two rings
                    if ring_i < 2:
                        g.add(Circle(
                            radius=rad, fill_color=outer_color,
                            fill_opacity=0.055 * e * (2 - ring_i), stroke_width=0,
                        ).move_to([cx, cy, 0.0]))
                    seg_ang = (2.0 * math.pi) / n_seg
                    for k in range(n_seg):
                        a0 = k * seg_ang + rot
                        g.add(Arc(
                            radius=rad, start_angle=a0, angle=seg_ang * 0.52,
                            arc_center=np.array([cx, cy, 0.0]),
                            stroke_color=outer_color, stroke_width=sw, stroke_opacity=op_scale * e,
                        ))
                o_lbl = txt(outer_label, size=22, color=outer_color, max_w=3.8).move_to([cx, cy + 2.26, 0.0])
                o_lbl.set_opacity(min(1.0, e * 1.4))
                g.add(o_lbl)

            # Tiny crisp reality dot at center (stays tiny to dramatize 10x proportion gap!)
            g.add(Circle(radius=0.22, fill_color=core_color, fill_opacity=0.22, stroke_width=0).move_to([cx, cy, 0.0]))
            g.add(Dot([cx, cy, 0.0], radius=0.11, color=core_color))
            c_lbl = txt(core_label, size=18, color=C_WHITE, max_w=2.4).move_to([cx, cy - 0.38, 0.0])
            g.add(c_lbl)
            return g

        dyn = always_redraw(_build_halo).set_z_index(10)
        return {"expand": tracker, "grow": tracker, "progress": tracker, "dynamic": dyn, "all": dyn}

    # Mode = "growth": Split Sapling (huge notch) vs Towering Tree (tiny glowing ember scar)
    def _build_growth():
        u = max(0.0, min(1.0, float(tracker.get_value())))
        e = rate_functions.ease_out_cubic(u)
        g = VGroup()

        lx, rx = -2.25, 1.95
        ground_y = -1.52

        # Clean editorial split divider + ground baseline
        g.add(Line([-0.28, -2.05, 0.0], [-0.28, 2.00, 0.0], stroke_color=C_BORDER, stroke_width=1.6, stroke_opacity=0.45))
        g.add(Line([-4.15, ground_y, 0.0], [4.15, ground_y, 0.0], stroke_color=C_BORDER, stroke_width=1.6, stroke_opacity=0.45))

        # Left side: thin curved sapling with huge glowing notch taking up 75% of trunk
        sap = VMobject(stroke_color=tree_color, stroke_width=9.0, stroke_opacity=0.88)
        sap.set_points_smoothly([
            np.array([lx - 0.10, ground_y, 0.0]),
            np.array([lx - 0.08, ground_y + 1.05, 0.0]),
            np.array([lx + 0.16, ground_y + 1.78, 0.0]),
            np.array([lx + 0.72, ground_y + 1.38, 0.0]),
            np.array([lx + 1.02, ground_y + 0.62, 0.0]),
        ])
        g.add(sap)
        # Huge notch cut out of the thin sapling at y = ground_y + 0.88
        scar_y = ground_y + 0.88
        g.add(Ellipse(width=0.22, height=0.34, fill_color=C_PANEL, fill_opacity=1.0, stroke_color=outer_color, stroke_width=2.6).move_to([lx - 0.04, scar_y, 0.0]))
        g.add(txt(left_label, size=20, color=C_MUTED, max_w=3.2).move_to([lx + 0.15, -1.98, 0.0]))

        # Right side: towering thick tree growing via e (0 -> 1)
        trunk_h = 0.65 + 1.28 * e
        trunk_w = 0.22 + 0.44 * e
        trunk_pts = [
            np.array([rx - trunk_w * 0.62, ground_y, 0.0]),
            np.array([rx - trunk_w * 0.45, ground_y + trunk_h, 0.0]),
            np.array([rx + trunk_w * 0.45, ground_y + trunk_h, 0.0]),
            np.array([rx + trunk_w * 0.62, ground_y, 0.0]),
        ]
        g.add(Polygon(*trunk_pts, fill_color=tree_color, fill_opacity=0.92, stroke_width=0))

        # Procedural organic crown branches blooming cleanly inside top safe margin
        if e > 0.18:
            b_e = min(1.0, (e - 0.18) / 0.82)
            crown_y = ground_y + trunk_h - 0.05
            branch_specs = [
                (-1.52, 0.96, 5.8), (-1.12, 1.14, 5.0), (-0.64, 1.28, 4.8),
                (-0.14, 1.34, 4.6), (0.36, 1.30, 4.8), (0.84, 1.18, 5.0),
                (1.30, 1.00, 5.4), (1.64, 0.80, 4.8),
            ]
            for dx, dy, sw in branch_specs:
                p0 = np.array([rx + dx * 0.08, crown_y, 0.0])
                pm = np.array([rx + dx * 0.52 * b_e, crown_y + dy * 0.56 * b_e, 0.0])
                p1 = np.array([rx + dx * b_e, crown_y + dy * b_e, 0.0])
                br = VMobject(stroke_color=tree_color, stroke_width=sw * (0.4 + 0.6 * b_e), stroke_opacity=0.88)
                br.set_points_smoothly([p0, pm, p1])
                g.add(br)
                # Secondary twigs
                if b_e > 0.45:
                    tw_e = (b_e - 0.45) / 0.55
                    for side in (-1, 1):
                        tp = p1 + np.array([side * 0.26 * tw_e, 0.22 * tw_e, 0.0])
                        g.add(Line(pm * 0.35 + p1 * 0.65, tp, stroke_color=tree_color, stroke_width=2.2, stroke_opacity=0.72 * tw_e))

        # The EXACT same scar now looks tiny inside the massive trunk!
        g.add(Ellipse(width=0.14, height=0.22, fill_color=outer_color, fill_opacity=0.92, stroke_color=C_GOLD, stroke_width=1.8).move_to([rx, scar_y, 0.0]))
        if e > 0.55:
            s_op = min(1.0, (e - 0.55) / 0.35)
            g.add(Line([rx - 0.14, scar_y, 0.0], [rx - 0.85, scar_y, 0.0], stroke_color=outer_color, stroke_width=1.8, stroke_opacity=s_op))
            s_lbl = txt(scar_label, size=17, color=outer_color, max_w=1.6).move_to([rx - 1.32, scar_y, 0.0])
            s_lbl.set_opacity(s_op)
            g.add(s_lbl)

        g.add(txt(right_label, size=20, color=C_GOLD, max_w=3.2).move_to([rx, -1.98, 0.0]))
        return g

    dyn = always_redraw(_build_growth).set_z_index(10)
    return {"expand": tracker, "grow": tracker, "progress": tracker, "dynamic": dyn, "all": dyn}


def build_direct_vs_detour(
    *,
    start_label: str = "你",
    end_label: str = "观众",
    direct_label: str = "画面 · 直达",
    detour_label: str = "绕弯解释",
    beam_color: str = C_GOLD,
    end_color: str = C_MINT,
) -> dict:
    """Tangled meandering detour curves vs one luminous straight beam striking the target with ripples.

    Animate by playing ``beam.animate.set_value(1.0)``.
    """
    sx, ex, cy = -3.45, 3.45, -0.05
    # Precompute 3 subtle tangled detour curves between start & end
    detours = VGroup()
    specs = [
        (1.38, 1.5, 0.0, 0.34),
        (-1.18, 2.0, 0.6, 0.28),
        (0.82, 2.5, -0.4, 0.22),
    ]
    for amp, freq, phase, op in specs:
        pts = [
            np.array([
                sx + (ex - sx) * (i / 36.0),
                cy + math.sin(math.pi * (i / 36.0)) * amp * math.sin(freq * math.pi * (i / 36.0) + phase),
                0.0,
            ])
            for i in range(37)
        ]
        curve = VMobject(stroke_color="#64748B", stroke_width=1.8, stroke_opacity=op)
        curve.set_points_smoothly(pts)
        detours.add(curve)

    start_dot = VGroup(
        Circle(radius=0.18, fill_color=beam_color, fill_opacity=0.22, stroke_width=0).move_to([sx, cy, 0.0]),
        Dot([sx, cy, 0.0], radius=0.09, color=C_WHITE),
        txt(start_label, size=19, color=C_MUTED, max_w=1.8).move_to([sx, cy - 0.44, 0.0]),
    )
    end_dot = VGroup(
        Circle(radius=0.18, fill_color=end_color, fill_opacity=0.22, stroke_width=0).move_to([ex, cy, 0.0]),
        Dot([ex, cy, 0.0], radius=0.09, color=end_color),
        txt(end_label, size=19, color=C_WHITE, max_w=1.8).move_to([ex, cy - 0.44, 0.0]),
    )
    static_parts = [detours, start_dot, end_dot]
    if detour_label:
        static_parts.append(txt(detour_label, size=16, color="#64748B", weight=NORMAL, max_w=3.2).move_to([0.0, cy - 1.56, 0.0]))
    static_grp = VGroup(*static_parts).set_z_index(1)

    beam = ValueTracker(0.0)

    def _build_beam():
        u = max(0.0, min(1.0, float(beam.get_value())))
        g = VGroup()
        if u <= 0.01:
            return g
        travel = min(1.0, u / 0.72)
        e_t = rate_functions.ease_out_cubic(travel)
        cur_x = sx + (ex - sx) * e_t
        # Outer luminous glow + crisp inner beam
        g.add(Line([sx, cy, 0.0], [cur_x, cy, 0.0], stroke_color=beam_color, stroke_width=12.0, stroke_opacity=0.18))
        g.add(Line([sx, cy, 0.0], [cur_x, cy, 0.0], stroke_color=beam_color, stroke_width=4.2, stroke_opacity=0.98))
        g.add(Dot([cur_x, cy, 0.0], radius=0.09, color=C_WHITE))

        # Direct anchor badge fades in cleanly above the beam
        if u > 0.28:
            b_op = min(1.0, (u - 0.28) / 0.30)
            badge = txt(direct_label, size=26, color=beam_color, max_w=5.2).move_to([0.0, cy + 0.74, 0.0])
            badge.set_opacity(b_op)
            g.add(badge)

        # Target concentric impact ripples once the beam strikes end_dot
        if u > 0.70:
            imp = min(1.0, (u - 0.70) / 0.30)
            for idx, max_r in enumerate((0.46, 0.88, 1.32)):
                rad = 0.16 + (max_r - 0.16) * rate_functions.ease_out_cubic(imp)
                op = (0.85 - idx * 0.24) * (1.0 - 0.35 * imp)
                g.add(Circle(
                    radius=rad, fill_opacity=0.0,
                    stroke_color=beam_color if idx == 0 else end_color,
                    stroke_width=2.4 - idx * 0.5, stroke_opacity=max(0.08, op),
                ).move_to([ex, cy, 0.0]))
        return g

    dyn = always_redraw(_build_beam).set_z_index(10)
    return {
        "beam": beam,
        "progress": beam,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_dot_matrix_budget(
    *,
    title_label: str = "人生只有四千周",
    cols: int = 26,
    rows: int = 12,
    total_units: int = 4000,
    unit: str = "周",
    status_fn=None,
    dot_color: str = "#FDE68A",
    cut_color: str = C_GOLD,
    spent_color: str = "#334155",
) -> dict:
    """High-density luminous dot matrix swept top-to-bottom by a glowing cut-line showing finite remaining budget.

    Animate by playing ``spent.animate.set_value(0.62)``.
    """
    n_cols = max(8, min(32, int(cols)))
    n_rows = max(5, min(16, int(rows)))
    xs = np.linspace(-3.55, 3.55, n_cols)
    ys = np.linspace(1.48, -1.78, n_rows)  # top to bottom
    top_y, bot_y = float(ys[0]) + 0.18, float(ys[-1]) - 0.18

    title_mob = txt(title_label, size=24, color=C_WHITE, max_w=7.6).move_to([0.0, 2.06, 0.0])
    frame_box = RoundedRectangle(
        width=7.65, height=3.68, corner_radius=0.16,
        fill_color="#0A1224", fill_opacity=0.65, stroke_color=C_BORDER, stroke_width=1.4, stroke_opacity=0.45,
    ).move_to([0.0, -0.15, 0.0])
    static_grp = VGroup(frame_box, title_mob).set_z_index(1)

    spent = ValueTracker(0.0)

    def _default_status(ratio: float) -> str:
        rem = max(0, int(round(total_units * (1.0 - ratio))))
        return f"剩余 {rem:,} {unit}"

    fmt_fn = status_fn or _default_status

    def _build_matrix():
        r = max(0.0, min(1.0, float(spent.get_value())))
        cut_y = top_y - r * (top_y - bot_y)
        g = VGroup()

        for y in ys:
            is_spent = y > cut_y
            col = spent_color if is_spent else dot_color
            op = 0.20 if is_spent else 0.88
            rad = 0.036 if is_spent else 0.044
            for x in xs:
                g.add(Dot([x, y, 0.0], radius=rad, color=col, fill_opacity=op))

        if r > 0.01:
            g.add(Line([-3.82, cut_y, 0.0], [3.82, cut_y, 0.0], stroke_color=cut_color, stroke_width=8.0, stroke_opacity=0.18))
            g.add(Line([-3.82, cut_y, 0.0], [3.82, cut_y, 0.0], stroke_color=cut_color, stroke_width=2.6, stroke_opacity=0.96))
            badge_y = max(-1.55, min(1.38, cut_y - 0.24 if r < 0.82 else cut_y + 0.28))
            badge = pill(
                str(fmt_fn(r)), size=18, color=cut_color, fill="#19160E",
                stroke=cut_color, px=0.22, py=0.08, max_w=3.4,
            )
            badge.move_to([3.72 - badge.width / 2.0, badge_y, 0.0])
            g.add(badge)
        return g

    dyn = always_redraw(_build_matrix).set_z_index(10)
    return {
        "spent": spent,
        "progress": spent,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_choice_bifurcation(
    *,
    past_label: str = "过去",
    now_label: str = "今天",
    future_label: str = "未来",
    chosen_label: str = "",
    chosen_color: str = C_GOLD,
    dim_color: str = "#64748B",
) -> dict:
    """Settled past path reaching 'today' pivot, exploding into a multi-level future branching fan with one chosen golden route.

    Animate by playing ``progress.animate.set_value(1.0)``.
    """
    px0, now_x, end_x = -3.95, -1.05, 3.85

    # Build deterministic 3-level organic branching fan rightward from (now_x, 0)
    # Level 1 -> Level 2 -> Level 3 y-targets
    x1 = now_x + (end_x - now_x) * 0.34
    x2 = now_x + (end_x - now_x) * 0.68
    x3 = end_x

    l1_ys = [0.78, 0.02, -0.78]
    l2_map = {
        0: [1.30, 0.86, 0.46],
        1: [0.30, -0.02, -0.34],
        2: [-0.50, -0.88, -1.30],
    }
    l3_offsets = [0.18, -0.18]

    # Highlighted golden path indices: l1=0 (upper-mid) -> l2=1 (y=0.86) -> l3=0 (y=1.04)
    chosen_l1, chosen_l2, chosen_l3 = 0, 1, 0

    def _s_curve(p0, p1):
        xm = (p0[0] + p1[0]) * 0.5
        return [
            np.array([p0[0], p0[1], 0.0]),
            np.array([xm, p0[1], 0.0]),
            np.array([xm, p1[1], 0.0]),
            np.array([p1[0], p1[1], 0.0]),
        ]

    past_pts = [
        np.array([px0, 0.56, 0.0]),
        np.array([px0 + 0.95, -0.48, 0.0]),
        np.array([px0 + 1.95, -0.22, 0.0]),
        np.array([now_x, 0.0, 0.0]),
    ]

    # Safe-slot static labels (strictly inside y in [-1.68, +1.68], never colliding with header/footer pills!)
    # Pre-built ONCE outside always_redraw -> ~6x faster render!
    static_parts = [
        DashedLine([now_x, -1.52, 0.0], [now_x, 1.52, 0.0], color=C_BORDER, stroke_width=1.4, stroke_opacity=0.45, dash_length=0.08),
    ]
    if past_label:
        static_parts.append(txt(past_label, size=16, color=C_MUTED, weight=NORMAL, max_w=2.0).move_to([(px0 + now_x) * 0.5, -1.66, 0.0]))
    if now_label:
        static_parts.append(txt(now_label, size=18, color=chosen_color, max_w=2.0).move_to([now_x, 1.68, 0.0]))
    if future_label:
        static_parts.append(txt(future_label, size=16, color=C_MUTED, weight=NORMAL, max_w=2.2).move_to([(now_x + end_x) * 0.5, -1.66, 0.0]))
    static_grp = VGroup(*static_parts).set_z_index(1)

    chosen_lbl_tpl = txt(chosen_label, size=17, color=chosen_color, max_w=3.2) if chosen_label else None
    progress = ValueTracker(0.0)

    def _build_dynamic():
        u = max(0.0, min(1.0, float(progress.get_value())))
        g = VGroup()

        # Phase 1 (0..0.32): past line arriving at 'today'
        p_t = min(1.0, u / 0.32) if u > 0 else 0.0
        past_vm = VMobject(stroke_color=chosen_color, stroke_width=3.6, stroke_opacity=0.92)
        past_vm.set_points_smoothly(past_pts)
        if p_t > 0.02:
            past_vm.pointwise_become_partial(past_vm, 0.0, rate_functions.ease_out_cubic(p_t))
            g.add(soft_bloom(past_vm, chosen_color, inner_opacity=0.18, outer_opacity=0.06))

        # Phase 2 (0.30..0.82): branching fan expands tier by tier
        fan_t = max(0.0, min(1.0, (u - 0.30) / 0.50))
        focus_t = max(0.0, min(1.0, (u - 0.74) / 0.26))
        dim_op = 0.66 - 0.22 * focus_t

        chosen_tip = None
        if fan_t > 0.01:
            t1 = min(1.0, fan_t / 0.36)
            t2 = max(0.0, min(1.0, (fan_t - 0.32) / 0.36))
            t3 = max(0.0, min(1.0, (fan_t - 0.64) / 0.36))

            for i, y1 in enumerate(l1_ys):
                is_c1 = (i == chosen_l1)
                c1 = VMobject(
                    stroke_color=chosen_color if (is_c1 and focus_t > 0.05) else dim_color,
                    stroke_width=(2.4 + 2.4 * focus_t) if is_c1 else 2.1,
                    stroke_opacity=(0.72 + 0.28 * focus_t) if is_c1 else dim_op,
                )
                c1.set_points_smoothly(_s_curve((now_x, 0.0), (x1, y1)))
                c1.pointwise_become_partial(c1, 0.0, rate_functions.ease_out_cubic(t1))
                g.add(soft_bloom(c1, chosen_color, inner_opacity=0.16 * focus_t, outer_opacity=0.05 * focus_t) if (is_c1 and focus_t > 0.1) else c1)

                if t2 > 0.01:
                    for j, y2 in enumerate(l2_map[i]):
                        is_c2 = is_c1 and (j == chosen_l2)
                        c2 = VMobject(
                            stroke_color=chosen_color if (is_c2 and focus_t > 0.05) else dim_color,
                            stroke_width=(2.2 + 2.4 * focus_t) if is_c2 else 1.8,
                            stroke_opacity=(0.68 + 0.32 * focus_t) if is_c2 else dim_op * 0.92,
                        )
                        c2.set_points_smoothly(_s_curve((x1, y1), (x2, y2)))
                        c2.pointwise_become_partial(c2, 0.0, rate_functions.ease_out_cubic(t2))
                        g.add(soft_bloom(c2, chosen_color, inner_opacity=0.16 * focus_t, outer_opacity=0.05 * focus_t) if (is_c2 and focus_t > 0.1) else c2)

                        if t3 > 0.01:
                            for k, dy3 in enumerate(l3_offsets):
                                y3 = max(-1.46, min(1.46, y2 + dy3))
                                is_c3 = is_c2 and (k == chosen_l3)
                                c3 = VMobject(
                                    stroke_color=chosen_color if (is_c3 and focus_t > 0.05) else dim_color,
                                    stroke_width=(2.0 + 2.6 * focus_t) if is_c3 else 1.5,
                                    stroke_opacity=(0.66 + 0.34 * focus_t) if is_c3 else dim_op * 0.85,
                                )
                                c3.set_points_smoothly(_s_curve((x2, y2), (x3, y3)))
                                c3.pointwise_become_partial(c3, 0.0, rate_functions.ease_out_cubic(t3))
                                g.add(c3)
                                if is_c3:
                                    chosen_tip = (x3, y3)

        # Glowing pivot node at 'today'
        if p_t >= 0.90:
            g.add(Circle(radius=0.20, fill_color=chosen_color, fill_opacity=0.25, stroke_width=0).move_to([now_x, 0.0, 0.0]))
            g.add(Dot([now_x, 0.0, 0.0], radius=0.095, color=C_WHITE))

        # Glowing chosen endpoint dot + optional short anchor label
        if chosen_tip and focus_t > 0.15:
            tx, ty = chosen_tip
            g.add(Circle(radius=0.22 * focus_t, fill_color=chosen_color, fill_opacity=0.28 * focus_t, stroke_width=0).move_to([tx, ty, 0.0]))
            g.add(Dot([tx, ty, 0.0], radius=0.09, color=chosen_color, fill_opacity=focus_t))
            if chosen_lbl_tpl is not None:
                cl = chosen_lbl_tpl.copy().move_to([tx - 1.30, min(1.56, ty + 0.36), 0.0])
                cl.set_opacity(focus_t)
                g.add(cl)

        return g

    dyn_curves = always_redraw(_build_dynamic).set_z_index(10)
    combined = VGroup(static_grp, dyn_curves)
    return {"progress": progress, "static": static_grp, "dynamic": combined, "all": combined}


def build_perspective_morph(
    *,
    labels: tuple[str, str, str] = ("正面", "侧面", "俯视"),
    n_particles: int = 150,
    particle_color: str = "#FDE68A",
    accent_color: str = C_GOLD,
    seed: int = 202612,
) -> dict:
    """3D-inspired golden particle cloud morphing smoothly between Square (0.0) -> Triangle (1.0) -> Circle (2.0).

    Proves visually that the same object looks completely different from different angles.
    Animate by playing ``stage.animate.set_value(1.0)`` then ``stage.animate.set_value(2.0)``.
    """
    rng = random.Random(int(seed))
    count = max(80, min(220, int(n_particles)))
    cy = 0.34

    # Precompute matched 2D coordinates for all 3 orthographic projections
    sq_pts: list[tuple[float, float]] = []
    tri_pts: list[tuple[float, float]] = []
    cir_pts: list[tuple[float, float]] = []
    sizes: list[float] = []

    half_s = 1.24
    tri_r = 1.48
    tri_verts = [
        (0.0, cy + tri_r * 0.92),
        (-tri_r * 0.94, cy - tri_r * 0.68),
        (tri_r * 0.94, cy - tri_r * 0.68),
    ]
    cir_r = 1.26

    for i in range(count):
        on_edge = i < int(count * 0.48)
        sizes.append(0.032 if on_edge else rng.uniform(0.020, 0.030))

        # 1. Square projection
        if on_edge:
            side = i % 4
            t = rng.random() * 2.0 - 1.0
            if side == 0:
                sx, sy = t * half_s, half_s
            elif side == 1:
                sx, sy = half_s, t * half_s
            elif side == 2:
                sx, sy = t * half_s, -half_s
            else:
                sx, sy = -half_s, t * half_s
            sx += rng.uniform(-0.04, 0.04)
            sy += rng.uniform(-0.04, 0.04)
        else:
            sx = rng.uniform(-half_s * 0.94, half_s * 0.94)
            sy = rng.uniform(-half_s * 0.94, half_s * 0.94)
        sq_pts.append((sx, cy + sy))

        # 2. Triangle projection
        if on_edge:
            e_idx = i % 3
            a, b = tri_verts[e_idx], tri_verts[(e_idx + 1) % 3]
            f = rng.random()
            tx = a[0] + (b[0] - a[0]) * f + rng.uniform(-0.03, 0.03)
            ty = a[1] + (b[1] - a[1]) * f + rng.uniform(-0.03, 0.03)
        else:
            r1, r2 = math.sqrt(rng.random()), rng.random()
            a, b, c = tri_verts
            tx = (1 - r1) * a[0] + (r1 * (1 - r2)) * b[0] + (r1 * r2) * c[0]
            ty = (1 - r1) * a[1] + (r1 * (1 - r2)) * b[1] + (r1 * r2) * c[1]
        tri_pts.append((tx, ty))

        # 3. Circle projection (with subtle center meridian just like cylinder-wedge top view)
        if on_edge:
            if i % 8 == 0:
                cx_p = rng.uniform(-0.03, 0.03)
                cy_p = cy + rng.uniform(-cir_r * 0.95, cir_r * 0.95)
            else:
                ang = rng.uniform(0.0, 2.0 * math.pi)
                rr = cir_r + rng.uniform(-0.04, 0.04)
                cx_p = math.cos(ang) * rr
                cy_p = cy + math.sin(ang) * rr
        else:
            ang = rng.uniform(0.0, 2.0 * math.pi)
            rr = cir_r * math.sqrt(rng.random()) * 0.95
            cx_p = math.cos(ang) * rr
            cy_p = cy + math.sin(ang) * rr
        cir_pts.append((cx_p, cy_p))

    stage = ValueTracker(0.0)
    lbls = (labels[0], labels[1], labels[2])

    def _build_morph():
        s = max(0.0, min(2.0, float(stage.get_value())))
        g = VGroup()

        if s <= 1.0:
            t = rate_functions.ease_in_out_cubic(s)
            src, dst = sq_pts, tri_pts
            swirl = math.sin(s * math.pi)
        else:
            t = rate_functions.ease_in_out_cubic(s - 1.0)
            src, dst = tri_pts, cir_pts
            swirl = math.sin((s - 1.0) * math.pi)

        # Crisp faint outline fading in when settled near each projection
        for idx, dist in ((0, abs(s - 0.0)), (1, abs(s - 1.0)), (2, abs(s - 2.0))):
            if dist < 0.28:
                o_op = 0.55 * (1.0 - dist / 0.28)
                if idx == 0:
                    g.add(RoundedRectangle(
                        width=half_s * 2.0, height=half_s * 2.0, corner_radius=0.04,
                        fill_opacity=0.0, stroke_color=accent_color, stroke_width=2.0, stroke_opacity=o_op,
                    ).move_to([0.0, cy, 0.0]))
                elif idx == 1:
                    g.add(Polygon(
                        *[np.array([vx, vy, 0.0]) for vx, vy in tri_verts],
                        fill_opacity=0.0, stroke_color=accent_color, stroke_width=2.0, stroke_opacity=o_op,
                    ))
                else:
                    g.add(Circle(
                        radius=cir_r, fill_opacity=0.0,
                        stroke_color=accent_color, stroke_width=2.0, stroke_opacity=o_op,
                    ).move_to([0.0, cy, 0.0]))
                    g.add(Line([0.0, cy - cir_r, 0.0], [0.0, cy + cir_r, 0.0], stroke_color=accent_color, stroke_width=1.6, stroke_opacity=o_op * 0.7))

        # Shimmering 3D-feel particle cloud
        for i in range(count):
            x = src[i][0] + (dst[i][0] - src[i][0]) * t + 0.16 * swirl * math.sin(i * 0.7)
            y = src[i][1] + (dst[i][1] - src[i][1]) * t + 0.08 * swirl * math.cos(i * 0.5)
            g.add(Dot([x, y, 0.0], radius=sizes[i], color=particle_color, fill_opacity=0.82 if i % 2 == 0 else 0.58))

        # Bottom 3-icon perspective switcher (□ / △ / ○)
        active = int(round(s))
        bar_y = -1.68
        xs_bar = [-1.85, 0.0, 1.85]
        for idx, (bx, lb) in enumerate(zip(xs_bar, lbls)):
            is_act = (idx == active)
            col = accent_color if is_act else "#64748B"
            sw = 2.8 if is_act else 1.8
            if idx == 0:
                ico = RoundedRectangle(width=0.34, height=0.34, corner_radius=0.03, fill_opacity=0.0, stroke_color=col, stroke_width=sw).move_to([bx, bar_y, 0.0])
            elif idx == 1:
                ico = Polygon(
                    np.array([bx, bar_y + 0.19, 0.0]),
                    np.array([bx - 0.19, bar_y - 0.15, 0.0]),
                    np.array([bx + 0.19, bar_y - 0.15, 0.0]),
                    fill_opacity=0.0, stroke_color=col, stroke_width=sw,
                )
            else:
                ico = Circle(radius=0.17, fill_opacity=0.0, stroke_color=col, stroke_width=sw).move_to([bx, bar_y, 0.0])
            t_lb = txt(lb, size=17, color=col, max_w=1.55).move_to([bx, bar_y - 0.42, 0.0])
            g.add(ico, t_lb)

        return g

    dyn = always_redraw(_build_morph).set_z_index(10)
    return {"stage": stage, "progress": stage, "dynamic": dyn, "all": dyn}


def build_balance_fulcrum(
    *,
    left_label: str = "AI 提效",
    right_label: str = "人的判断",
    base_label: str = "",
    left_color: str = C_GOLD,
    right_color: str = C_MINT,
    initial_tilt: float = -0.65,
) -> dict:
    """Minimal glowing physical fulcrum/seesaw tilting smoothly into balanced equilibrium.

    ``tilt`` in ``[-1.0, 1.0]`` (negative tips left down, positive tips right down, ``0.0`` = locked equilibrium).
    Animate by playing ``tilt.animate.set_value(0.0)``.
    """
    pivot = np.array([0.0, -0.48, 0.0])
    fulcrum = Polygon(
        pivot,
        np.array([-0.55, -1.48, 0.0]),
        np.array([0.55, -1.48, 0.0]),
        fill_color="#121E3A", fill_opacity=0.92, stroke_color=C_BORDER, stroke_width=2.4,
    )
    ground = Line([-3.40, -1.48, 0.0], [3.40, -1.48, 0.0], stroke_color=C_BORDER, stroke_width=1.8, stroke_opacity=0.55)
    static_parts = [ground, fulcrum]
    if base_label:
        # Placed at y=-1.68 (safe slot cleanly above footer_pill at y=-2.06)
        static_parts.append(txt(base_label, size=18, color=C_GOLD, max_w=7.6).move_to([0.0, -1.68, 0.0]))
    static_grp = VGroup(*static_parts).set_z_index(1)

    tilt = ValueTracker(float(initial_tilt))
    clock_mob, clk = _make_clock()
    # Pre-build labels ONCE outside always_redraw -> eliminates 60 Pango parses/sec!
    l_lbl_tpl = txt(left_label, size=20, color=left_color, max_w=2.6)
    r_lbl_tpl = txt(right_label, size=20, color=right_color, max_w=2.6)

    def _build_beam():
        tv = max(-1.0, min(1.0, float(tilt.get_value())))
        balanced = abs(tv) < 0.06
        # Gentle physical buoyancy micro-sway (~±1.1°) when settled in equilibrium
        sway = 0.019 * math.sin(clk["t"] * 1.9) if balanced else 0.0
        ang = tv * 0.24 + sway  # radians (~14 degrees max tilt)
        half_len = 2.95
        dx = math.cos(ang) * half_len
        dy = math.sin(ang) * half_len
        p_l = pivot + np.array([-dx, -dy, 0.0])
        p_r = pivot + np.array([dx, dy, 0.0])

        beam_col = C_GOLD if balanced else C_WHITE
        g = VGroup()

        # Subtle horizon level guide when near balance
        if balanced:
            g.add(DashedLine([-3.55, pivot[1], 0.0], [3.55, pivot[1], 0.0], color=C_GOLD, stroke_width=1.4, stroke_opacity=0.45, dash_length=0.10))

        g.add(Line(p_l, p_r, stroke_color=beam_col, stroke_width=5.2))
        g.add(Circle(radius=0.13, fill_color=beam_col, fill_opacity=1.0, stroke_color=C_PANEL, stroke_width=2.4).move_to(pivot))

        # Left glowing weight orb + pre-built label
        l_orb_c = p_l + np.array([0.0, 0.52, 0.0])
        g.add(Line(p_l, l_orb_c - np.array([0.0, 0.34, 0.0]), stroke_color=left_color, stroke_width=2.4))
        g.add(Circle(radius=0.50, fill_color=left_color, fill_opacity=0.16, stroke_width=0).move_to(l_orb_c))
        g.add(Circle(radius=0.34, fill_color="#231B0D", fill_opacity=0.96, stroke_color=left_color, stroke_width=3.0).move_to(l_orb_c))
        g.add(l_lbl_tpl.copy().move_to(l_orb_c + np.array([0.0, 0.68, 0.0])))

        # Right glowing weight orb + pre-built label
        r_orb_c = p_r + np.array([0.0, 0.52, 0.0])
        g.add(Line(p_r, r_orb_c - np.array([0.0, 0.34, 0.0]), stroke_color=right_color, stroke_width=2.4))
        g.add(Circle(radius=0.50, fill_color=right_color, fill_opacity=0.16, stroke_width=0).move_to(r_orb_c))
        g.add(Circle(radius=0.34, fill_color="#0A2326", fill_opacity=0.96, stroke_color=right_color, stroke_width=3.0).move_to(r_orb_c))
        g.add(r_lbl_tpl.copy().move_to(r_orb_c + np.array([0.0, 0.68, 0.0])))
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_beam).set_z_index(10))
    return {
        "tilt": tilt,
        "progress": tilt,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


# ---------------------------------------------------------------------------
# Plan C: High-Semantics Concrete Domain Primitives (Zero Generic Label-Slapping)
# Every primitive has an immediately recognizable 0.1s physical/domain shape:
#   - build_iceberg_reveal: 15% surface tip vs 85% submerged faceted iceberg strata
#   - build_shock_yield_curve: external shock bolt spiking a financial yield/risk curve red
#   - build_particle_sieve: 24 streaming particles filtered by a golden reality mesh
# ---------------------------------------------------------------------------

def build_iceberg_reveal(
    *,
    surface_label: str = "选举换人",
    surface_sub: str = "表面变化",
    waterline_label: str = "水面之下",
    layers: list[tuple[str, str]] | None = None,
    tip_color: str = C_GOLD,
    water_color: str = "#38BDF8",
) -> dict:
    """Iconic Iceberg metaphor: small glowing tip above water (15%) vs massive faceted submerged mass (85%) lighting up in 3 strata.

    Animate by playing ``reveal.animate.set_value(1.0)`` (0.0 = only surface tip visible, 1.0 = all 3 submerged strata illuminated).
    """
    strata = list(layers or [
        ("债务压力", C_RED),
        ("财富与价值观分歧", C_GOLD),
        ("地缘 · 气候 · 技术挑战", "#38BDF8"),
    ])[:3]

    water_y = 0.68
    cx = -1.15  # Shift iceberg slightly left so right-hand depth callouts sit cleanly with zero crowding

    # Deep ocean tint below waterline inside safe bounds
    ocean_bg = RoundedRectangle(
        width=8.60, height=2.92, corner_radius=0.16,
        fill_color="#071A2F", fill_opacity=0.58, stroke_width=0,
    ).move_to([0.0, water_y - 1.46, 0.0])

    # Above-water static callout tags
    tip_tag = pill(surface_label, size=20, color=tip_color, fill="#1E180B", stroke=tip_color, px=0.22, py=0.09, max_w=3.2)
    tip_tag.move_to([2.35, 1.54, 0.0])
    tip_leader = Line([cx + 0.45, 1.48, 0.0], [tip_tag.get_left()[0] - 0.08, 1.54, 0.0], color=tip_color, stroke_width=2.2)
    tip_sub_mob = txt(surface_sub, size=15, color=C_MUTED, weight=NORMAL, max_w=2.8).move_to([2.35, 1.06, 0.0]) if surface_sub else VGroup()
    wl_lbl = txt(waterline_label, size=15, color=water_color, weight=NORMAL, max_w=2.2).move_to([-3.60, water_y + 0.24, 0.0])

    static_grp = VGroup(ocean_bg, tip_leader, tip_tag, tip_sub_mob, wl_lbl).set_z_index(2)

    reveal = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    # Three massive crystalline submerged facets spanning y in [0.68 -> -2.06]
    stratum_polys = [
        [
            (cx - 0.96, water_y), (cx + 1.04, water_y),
            (cx + 1.88, -0.22), (cx - 1.98, -0.22),
        ],
        [
            (cx - 1.98, -0.22), (cx + 1.88, -0.22),
            (cx + 1.52, -1.16), (cx - 1.66, -1.16),
        ],
        [
            (cx - 1.66, -1.16), (cx + 1.52, -1.16),
            (cx + 0.25, -2.06), (cx - 0.38, -2.00),
        ],
    ]
    call_ys = [0.22, -0.68, -1.58]
    # Pre-build stratum callout pill templates ONCE -> eliminates 90 Pango parses/sec during holds!
    stratum_pill_tpls = [
        pill(lbl, size=19, color=col, fill="#0D192E", stroke=col, px=0.20, py=0.08, max_w=3.2).move_to([2.48, cy, 0.0])
        for (lbl, col), cy in zip(strata, call_ys)
    ]

    def _build_submerged():
        u = max(0.0, min(1.0, float(reveal.get_value())))
        t = clk["t"]
        bob = 0.032 * math.sin(t * 1.45)  # Living vertical ocean buoyancy bob
        g = VGroup()

        # Living sunlit tip floating gently with the submerged crystal
        tip_left = Polygon(
            np.array([cx - 0.96, water_y + bob, 0.0]),
            np.array([cx - 0.06, 2.02 + bob, 0.0]),
            np.array([cx + 0.14, water_y + bob, 0.0]),
            fill_color="#FEF3C7", fill_opacity=0.92, stroke_color=tip_color, stroke_width=2.2,
        )
        tip_right = Polygon(
            np.array([cx + 0.14, water_y + bob, 0.0]),
            np.array([cx - 0.06, 2.02 + bob, 0.0]),
            np.array([cx + 1.04, water_y + bob, 0.0]),
            fill_color="#D97706", fill_opacity=0.72, stroke_color=tip_color, stroke_width=2.2,
        )
        g.add(tip_left, tip_right)

        # Subtle ghost outline of entire submerged iceberg
        full_hull = Polygon(
            np.array([cx - 0.96, water_y + bob, 0.0]),
            np.array([cx + 1.04, water_y + bob, 0.0]),
            np.array([cx + 1.88, -0.22 + bob, 0.0]),
            np.array([cx + 1.52, -1.16 + bob, 0.0]),
            np.array([cx + 0.25, -2.06 + bob, 0.0]),
            np.array([cx - 0.38, -2.00 + bob, 0.0]),
            np.array([cx - 1.66, -1.16 + bob, 0.0]),
            np.array([cx - 1.98, -0.22 + bob, 0.0]),
            fill_color="#0D2847", fill_opacity=0.35 + 0.32 * u,
            stroke_color=water_color, stroke_width=2.0, stroke_opacity=0.30 + 0.55 * u,
        )
        g.add(full_hull)
        g.add(Line([cx + 0.14, water_y + bob, 0.0], [cx + 0.02, -2.02 + bob, 0.0], stroke_color=water_color, stroke_width=1.6, stroke_opacity=0.25 + 0.35 * u))

        # Progressively illuminate each depth stratum + right-hand callout pill
        n = len(strata)
        for idx, ((lbl, col), pts, cy) in enumerate(zip(strata, stratum_polys, call_ys)):
            t0 = idx / float(n)
            t1 = (idx + 0.85) / float(n)
            lu = max(0.0, min(1.0, (u - t0) / max(0.05, t1 - t0)))
            if lu <= 0.02:
                continue
            e = rate_functions.ease_out_cubic(lu)
            shimmer = 0.03 * math.sin(t * 2.0 + idx * 1.4)
            poly = Polygon(
                *[np.array([px, py + bob, 0.0]) for px, py in pts],
                fill_color=col, fill_opacity=max(0.05, (0.22 + shimmer) * e),
                stroke_color=col, stroke_width=2.6, stroke_opacity=0.88 * e,
            )
            g.add(poly)

            edge_x = max(px for px, _ in pts)
            c_pill = stratum_pill_tpls[idx].copy()
            c_pill.set_opacity(e)
            ldr = Line([edge_x + 0.05, cy + bob * 0.5, 0.0], [c_pill.get_left()[0] - 0.06, cy, 0.0], color=col, stroke_width=2.2, stroke_opacity=e)
            dot = Dot([edge_x, cy + bob * 0.5, 0.0], radius=0.07, color=col, fill_opacity=e)
            g.add(ldr, dot, c_pill)

        # Living shimmering ocean waterline drawn cleanly across the ice boundary
        w_pts = [
            np.array([-4.30 + 8.60 * (i / 36.0), water_y + 0.04 * math.sin(i * 0.62 - t * 2.2), 0.0])
            for i in range(37)
        ]
        water_glow = VMobject(stroke_color=water_color, stroke_width=9.0, stroke_opacity=0.18)
        water_glow.set_points_smoothly(w_pts)
        waterline = VMobject(stroke_color=water_color, stroke_width=3.2, stroke_opacity=0.90)
        waterline.set_points_smoothly(w_pts)
        g.add(water_glow, waterline)
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_submerged).set_z_index(10))
    return {
        "reveal": reveal,
        "progress": reveal,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_shock_yield_curve(
    *,
    y_label: str = "短期国债收益率",
    x_label: str = "时间",
    baseline_label: str = "平稳区间",
    shock_label: str = "政治对抗 · 偿付疑虑",
    spike_label: str = "风险溢价飙升 ↑",
    base_color: str = C_MINT,
    shock_color: str = C_RED,
    accent_color: str = C_GOLD,
) -> dict:
    """Domain-native financial/macro shock transmission chart: calm flat baseline struck by a political/risk shock, spiking crimson upward.

    Animate by playing ``shock.animate.set_value(0.42)`` (calm baseline) then ``shock.animate.set_value(1.0)`` (shock impact + red yield spike).
    """
    axes = Axes(
        x_range=[0, 10, 2],
        y_range=[0, 10, 2.5],
        x_length=7.40,
        y_length=3.35,
        tips=False,
        axis_config={"color": C_BORDER, "stroke_width": 2.6, "include_numbers": False},
    ).move_to([0.15, -0.24, 0.0])

    grid = VGroup()
    for yv in (2.5, 5.0, 7.5, 10.0):
        grid.add(DashedLine(axes.c2p(0, yv), axes.c2p(10, yv), color=C_BORDER, stroke_width=1.2, stroke_opacity=0.38, dash_length=0.09))

    yl = txt(y_label, size=17, color=C_MUTED, max_w=2.35)
    yl.move_to([axes.get_left()[0] + yl.width / 2.0, axes.get_top()[1] + 0.36, 0.0])
    xl = txt(x_label, size=16, color=C_MUTED, weight=NORMAL, max_w=2.0).move_to([axes.get_right()[0] - 0.32, axes.get_bottom()[1] - 0.28, 0.0])
    static_grp = VGroup(axes, grid, yl, xl).set_z_index(2)

    shock_x = 4.2

    def _yield_fn(x: float) -> float:
        if x <= shock_x:
            return 2.6 + 0.22 * math.sin(x * 1.4)
        dx = x - shock_x
        # Sharp risk-premium surge with realistic jitter
        surge = 5.4 * (1.0 - math.exp(-dx * 0.68)) + 0.32 * math.sin(dx * 3.1)
        return min(9.4, 2.6 + surge)

    shock = ValueTracker(0.02)
    clock_mob, clk = _make_clock()
    # Pre-build text/pill templates ONCE outside always_redraw -> eliminates 90 Pango parses/sec!
    p_top_ref = axes.c2p(shock_x, 9.8)
    b_lbl_tpl = txt(baseline_label, size=17, color=base_color, max_w=2.6).move_to(axes.c2p(2.0, 1.4))
    s_pill_tpl = pill(shock_label, size=17, color=shock_color, fill="#2B111A", stroke=shock_color, px=0.18, py=0.08, max_w=3.2).move_to([p_top_ref[0] + 0.25, p_top_ref[1] + 0.34, 0.0])
    sp_pill_tpl = pill(spike_label, size=19, color=accent_color, fill="#2A1318", stroke=shock_color, px=0.22, py=0.09, max_w=3.2).move_to(axes.c2p(7.6, 9.2))

    def _build_curve():
        u = max(0.02, min(1.0, float(shock.get_value())))
        t = clk["t"]
        cur_x = u * 9.6
        g = VGroup()

        # Segment 1: calm baseline up to min(cur_x, shock_x)
        x_base_end = min(cur_x, shock_x)
        if x_base_end > 0.12:
            c_base = axes.plot(_yield_fn, x_range=[0.05, x_base_end], color=base_color, stroke_width=4.4)
            g.add(c_base, b_lbl_tpl.copy())

        # Shock impact marker at x = shock_x once reached
        if cur_x >= shock_x - 0.15:
            imp = min(1.0, (cur_x - (shock_x - 0.15)) / 0.85)
            p_hit = axes.c2p(shock_x, _yield_fn(shock_x))
            p_top = p_top_ref
            g.add(DashedLine(axes.c2p(shock_x, 0), p_top, color=shock_color, stroke_width=2.2, stroke_opacity=0.65 * imp, dash_length=0.08))
            arr = Arrow([p_top[0], p_top[1] - 0.08, 0.0], [p_hit[0], p_hit[1] + 0.14, 0.0], color=shock_color, stroke_width=3.6, buff=0)
            arr.set_opacity(imp)
            s_pill = s_pill_tpl.copy().set_opacity(imp)
            g.add(arr, s_pill)
            pulse_r = 0.04 * math.sin(t * 3.8)
            for r_k in (0.18, 0.36):
                g.add(Circle(radius=max(0.06, (r_k + pulse_r) * imp), fill_opacity=0.0, stroke_color=shock_color, stroke_width=2.0, stroke_opacity=0.75 * imp).move_to(p_hit))

        # Segment 2: spiking crimson curve + translucent shaded crimson risk-premium area + live Bloomberg pulse
        if cur_x > shock_x + 0.08:
            def _live_fn(x: float) -> float:
                base_v = _yield_fn(x)
                if x > shock_x + 0.5:
                    w = min(1.0, (x - shock_x) / 5.4)
                    return min(9.5, base_v + 0.11 * w * math.sin(t * 3.2 - x * 0.7))
                return base_v

            c_spike = axes.plot(_live_fn, x_range=[shock_x, cur_x], color=shock_color, stroke_width=5.2)
            area = axes.get_area(c_spike, x_range=[shock_x, cur_x], color=shock_color, opacity=0.24)
            g.add(area, c_spike)

            tip = axes.c2p(cur_x, _live_fn(cur_x))
            beat = 0.5 + 0.5 * math.sin(t * 4.4)
            g.add(Circle(radius=0.19 + 0.14 * beat, fill_color=shock_color, fill_opacity=0.30 - 0.14 * beat, stroke_width=0).move_to(tip))
            g.add(Dot(tip, radius=0.10, color=shock_color))

            if cur_x > shock_x + 1.8:
                sp_op = min(1.0, (cur_x - (shock_x + 1.8)) / 1.4)
                g.add(sp_pill_tpl.copy().set_opacity(sp_op))
        else:
            tip = axes.c2p(cur_x, _yield_fn(cur_x))
            g.add(Dot(tip, radius=0.09, color=base_color))

        return g

    dyn = VGroup(clock_mob, always_redraw(_build_curve).set_z_index(10))
    return {
        "shock": shock,
        "progress": shock,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_particle_sieve(
    *,
    input_label: str = "海量观点 / 推演",
    sieve_label: str = "事实 · 数据 · 实践",
    output_label: str = "可靠结论",
    reject_label: str = "未经证实 ✗",
    pass_label: str = "检验通过 ✓",
    sieve_color: str = C_GOLD,
    pass_color: str = C_MINT,
    reject_color: str = C_RED,
    seed: int = 202615,
) -> dict:
    """Physical particle-sieve filter: 24 streaming particles hit a golden vertical mesh — 16 red/hollow noise particles deflect away while 8 mint verified particles pass through into a glowing core.

    Animate by playing ``flow.animate.set_value(1.0)``.
    """
    rng = random.Random(int(seed))
    sieve_x = -0.10
    core_pos = np.array([2.95, 0.0, 0.0])

    # Golden vertical sieve mesh (two crisp rails + horizontal filter bars)
    mesh = VGroup(
        RoundedRectangle(
            width=0.56, height=3.30, corner_radius=0.14,
            fill_color="#1D190D", fill_opacity=0.78, stroke_color=sieve_color, stroke_width=2.6,
        ).move_to([sieve_x, 0.0, 0.0]),
    )
    for y_slot in np.linspace(-1.32, 1.32, 9):
        mesh.add(Line([sieve_x - 0.24, y_slot, 0.0], [sieve_x + 0.24, y_slot, 0.0], stroke_color=sieve_color, stroke_width=1.8, stroke_opacity=0.65))

    sieve_tag = pill(sieve_label, size=18, color=sieve_color, fill="#1E180C", stroke=sieve_color, px=0.20, py=0.08, max_w=3.4)
    sieve_tag.move_to([sieve_x, 2.04, 0.0])
    in_tag = txt(input_label, size=18, color=C_MUTED, max_w=2.8).move_to([-2.90, 1.88, 0.0])
    rej_tag = txt(reject_label, size=17, color=reject_color, max_w=2.6).move_to([-2.40, -1.96, 0.0])
    pass_tag = txt(pass_label, size=17, color=pass_color, max_w=2.6).move_to([2.95, -1.56, 0.0])

    static_grp = VGroup(mesh, sieve_tag, in_tag, rej_tag, pass_tag).set_z_index(4)

    # Precompute 30 deterministic continuous-stream particles: 10 verified (pass), 20 noise (bounce)
    particles: list[dict] = []
    for i in range(30):
        is_valid = (i % 3 == 0)
        y0 = rng.uniform(-1.32, 1.32)
        x0 = -4.05
        phase = (i / 30.0) + rng.uniform(-0.02, 0.02)
        bounce_dy = rng.uniform(-1.15, -0.35) if y0 >= 0.0 else rng.uniform(-0.85, -0.25)
        bounce_dx = rng.uniform(-1.95, -0.80)
        particles.append({
            "valid": is_valid,
            "x0": x0,
            "y0": y0,
            "phase": phase % 1.0,
            "bdx": bounce_dx,
            "bdy": bounce_dy,
            "r": 0.090 if is_valid else rng.uniform(0.062, 0.082),
        })

    flow = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    def _build_flow():
        u = max(0.0, min(1.0, float(flow.get_value())))
        t = clk["t"]
        g = VGroup()
        hit_x = sieve_x - 0.34

        for p in particles:
            # Continuous living stream even during wait()/sync_to() holds
            lu = (u * 1.45 + t * 0.24 + p["phase"]) % 1.0
            if p["valid"]:
                if lu < 0.46:
                    f = lu / 0.46
                    px = p["x0"] + (hit_x - p["x0"]) * f
                    py = p["y0"]
                    tx = max(p["x0"], px - 0.38)
                    ty = py
                else:
                    f = rate_functions.ease_in_out_cubic((lu - 0.46) / 0.54)
                    px = hit_x + (core_pos[0] - hit_x) * f
                    py = p["y0"] * (1.0 - f) + core_pos[1] * f
                    f_prev = max(0.0, f - 0.14)
                    tx = hit_x + (core_pos[0] - hit_x) * f_prev
                    ty = p["y0"] * (1.0 - f_prev) + core_pos[1] * f_prev
                fade_end = 1.0 if lu < 0.90 else max(0.0, (1.0 - lu) / 0.10)
                g.add(Line([tx, ty, 0.0], [px, py, 0.0], stroke_color=pass_color, stroke_width=2.6, stroke_opacity=0.45 * fade_end))
                g.add(Circle(radius=p["r"] * 1.9, fill_color=pass_color, fill_opacity=0.22 * fade_end, stroke_width=0).move_to([px, py, 0.0]))
                g.add(Dot([px, py, 0.0], radius=p["r"], color=pass_color, fill_opacity=0.96 * fade_end))
            else:
                if lu < 0.46:
                    f = lu / 0.46
                    px = p["x0"] + (hit_x - p["x0"]) * f
                    py = p["y0"]
                    op = 0.88
                else:
                    f = rate_functions.ease_out_cubic((lu - 0.46) / 0.54)
                    px = hit_x + p["bdx"] * f
                    py = max(-1.72, p["y0"] + p["bdy"] * f)
                    op = max(0.18, 0.88 * (1.0 - 0.72 * f))
                g.add(Circle(
                    radius=p["r"], fill_color=reject_color, fill_opacity=0.30 * op,
                    stroke_color=reject_color, stroke_width=2.2, stroke_opacity=op,
                ).move_to([px, py, 0.0]))

        # Collector core breathes gently once charged
        charge = min(1.0, u * 1.15)
        breath = 0.035 * math.sin(t * 2.6) * charge
        core_r = 0.80 + 0.24 * charge + breath
        g.add(Circle(radius=core_r + 0.30 * charge, fill_color=pass_color, fill_opacity=0.16 * charge, stroke_width=0).move_to(core_pos))
        g.add(Circle(
            radius=core_r, fill_color="#0A2429", fill_opacity=0.95,
            stroke_color=pass_color, stroke_width=2.8 + 1.8 * charge,
        ).move_to(core_pos))
        g.add(txt(output_label, size=20, color=C_WHITE, max_w=core_r * 1.72).move_to(core_pos))
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_flow).set_z_index(10))
    return {
        "flow": flow,
        "progress": flow,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


# ---------------------------------------------------------------------------
# Cinema Hero Motifs (v3): Spotlight Quote, Breaking Ceiling, Conceptual Flywheel
# All strictly obey safe content bounds y in [-1.72, +1.72] (clear of header/footer pills)
# and use zero-allocation living updaters + soft_bloom Deep Glow.
# ---------------------------------------------------------------------------

def build_spotlight_quote(
    *,
    quote_lines: list[str] | tuple[str, ...] = ("不要让过去接受的教育，", "成为未来探索世界的边界。"),
    kicker: str = "CORE INSIGHT · 核心金句",
    highlight_idx: int = -1,
    accent_color: str = C_GOLD,
    sub_note: str = "",
) -> dict:
    """Cinema manifesto beat for an episode's single soul quote.

    Features a warm radial spotlight aura, frosted eyebrow kicker pill, large staggered
    quote typography (highlighting ``highlight_idx`` in glowing gold), and a blooming
    under-stroke sweep with Keynote sheen.
    """
    lines_in = [str(x).strip() for x in quote_lines if str(x).strip()][:3] or ["Core Insight"]
    hi = highlight_idx if highlight_idx >= 0 else len(lines_in) - 1

    # Soft multi-ring spotlight aura centered behind the quote
    aura = VGroup(
        Circle(radius=2.35, fill_color=accent_color, fill_opacity=0.055, stroke_width=0),
        Circle(radius=1.55, fill_color=accent_color, fill_opacity=0.075, stroke_width=0),
        Circle(radius=0.90, fill_color=accent_color, fill_opacity=0.06, stroke_width=0),
    ).move_to([0.0, 0.05, 0.0]).set_z_index(1)

    kicker_mob = pill(kicker, size=18, color=accent_color, stroke=accent_color, max_w=6.4).move_to([0.0, 1.55, 0.0]).set_z_index(5)
    if HAS_MANIM:
        kicker_mob.add(living_sheen_sweep(kicker_mob[0], color=accent_color, period=3.8, opacity=0.22))

    # Opening / closing subtle quotation marks
    open_q = txt("“", size=54, color=accent_color, max_w=0.8).set_opacity(0.32).move_to([-4.05, 0.72, 0.0]).set_z_index(3)
    close_q = txt("”", size=54, color=accent_color, max_w=0.8).set_opacity(0.32).move_to([4.05, -0.78, 0.0]).set_z_index(3)

    line_mobs = []
    n = len(lines_in)
    line_step = 0.74 if n <= 2 else 0.62
    y_start = (n - 1) * line_step * 0.5 + 0.06
    for idx, line_s in enumerate(lines_in):
        is_hi = idx == hi
        fsize = 34 if n <= 2 else 30
        mob = txt(line_s, size=fsize, color=accent_color if is_hi else C_WHITE, max_w=8.2)
        mob.move_to([0.0, y_start - idx * line_step, 0.0]).set_z_index(6)
        line_mobs.append(mob)

    lines_grp = VGroup(*line_mobs)
    last_y = line_mobs[-1].get_bottom()[1] - 0.24
    bar_w = min(6.2, max(2.8, line_mobs[-1].width * 0.86))
    raw_line = Line([-bar_w * 0.5, last_y, 0.0], [bar_w * 0.5, last_y, 0.0], stroke_color=accent_color, stroke_width=3.2)
    underline = soft_bloom(raw_line, accent_color, inner_opacity=0.26, outer_opacity=0.09).set_z_index(5)

    sub_mob = (
        txt(sub_note, size=18, color=C_MUTED, weight=NORMAL, max_w=7.6).move_to([0.0, last_y - 0.42, 0.0]).set_z_index(5)
        if sub_note
        else VGroup()
    )

    living_glow_pulse(aura[1], min_op=0.045, max_op=0.105, freq=1.9)
    all_grp = VGroup(aura, open_q, close_q, kicker_mob, lines_grp, underline, sub_mob)

    def _enter():
        anims = [
            FadeIn(aura, scale=0.88),
            FadeIn(kicker_mob, shift=DOWN * 0.14),
            FadeIn(open_q),
            FadeIn(close_q),
            LaggedStart(*(FadeIn(m, shift=UP * 0.18) for m in line_mobs), lag_ratio=0.35),
            FadeIn(underline, shift=RIGHT * 0.15),
        ]
        if sub_note:
            anims.append(FadeIn(sub_mob, shift=UP * 0.10))
        return AnimationGroup(*anims)

    return {
        "aura": aura,
        "kicker": kicker_mob,
        "lines": line_mobs,
        "underline": underline,
        "sub_note": sub_mob,
        "enter": _enter,
        "all": all_grp,
    }


def build_breaking_ceiling(
    *,
    ceiling_label: str = "过去划定的边界",
    core_label: str = "AI + 持续行动",
    above_label: str = "无限可能的新空间",
    barrier_color: str = C_RED,
    light_color: str = C_MINT,
    burst_color: str = C_GOLD,
) -> dict:
    """Concrete 1:1 visual metaphor for breaking through a glass ceiling or self-imposed limit.

    Animate ``progress.animate.set_value(0.48)`` (core rises and cracks the glass barrier)
    then ``progress.animate.set_value(1.0)`` (barrier shatters outward, glowing beams and
    ``above_label`` illuminate cleanly). Zero Pango calls inside ``always_redraw``.
    """
    bar_y = 0.22
    bar_w = 7.40

    # Pre-build ALL text once outside always_redraw for 6x render speed
    ceil_lbl = txt(ceiling_label, size=18, color=barrier_color, max_w=4.4).move_to([2.15, bar_y + 0.34, 0.0]).set_z_index(6)
    core_lbl = txt(core_label, size=16, color=C_WHITE, max_w=1.08)
    above_lbl = txt(above_label, size=24, color=burst_color, max_w=6.8).move_to([0.0, 1.46, 0.0])

    # Subtle lower-zone reference floor
    floor_line = DashedLine([-3.8, -1.55, 0.0], [3.8, -1.55, 0.0], color=C_BORDER, stroke_width=1.4, stroke_opacity=0.40, dash_length=0.10)
    static_grp = VGroup(floor_line).set_z_index(1)

    progress = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    # Deterministic shard geometry for shattering glass segments
    shard_specs = [
        (-3.10, -2.15, -0.55, 0.32, 0.22),
        (-2.10, -1.05, -0.82, 0.58, -0.35),
        (-1.00, -0.05, -0.45, 0.92, 0.52),
        (0.05, 1.00, 0.45, 0.95, -0.48),
        (1.05, 2.10, 0.85, 0.62, 0.38),
        (2.15, 3.10, 0.58, 0.30, -0.24),
    ]
    crack_rays = [
        ([0.0, bar_y, 0.0], [-0.55, bar_y + 0.18, 0.0]),
        ([0.0, bar_y, 0.0], [0.48, bar_y + 0.16, 0.0]),
        ([0.0, bar_y, 0.0], [-0.88, bar_y - 0.14, 0.0]),
        ([0.0, bar_y, 0.0], [0.82, bar_y - 0.12, 0.0]),
        ([0.0, bar_y, 0.0], [-0.24, bar_y + 0.24, 0.0]),
        ([0.0, bar_y, 0.0], [0.22, bar_y - 0.22, 0.0]),
    ]

    def _build_dynamic():
        u = max(0.0, min(1.0, float(progress.get_value())))
        t = clk["t"]
        g = VGroup()

        # Phase 1 (0..0.46): core rises from y=-1.18 up to impact y=bar_y-0.36
        # Phase 2 (0.46..1.0): barrier shatters, core ascends into open gold-mint sky
        rise_k = min(1.0, u / 0.46)
        shatter_k = max(0.0, min(1.0, (u - 0.46) / 0.54))
        shatter_ease = rate_functions.ease_out_cubic(shatter_k)

        if shatter_k <= 0.01:
            cy = -1.18 + rate_functions.ease_out_cubic(rise_k) * (bar_y - 0.56 - (-1.18))
        else:
            cy = (bar_y - 0.56) + shatter_ease * 0.72 + 0.035 * math.sin(t * 2.4)

        # Ceiling glass barrier (intact -> cracked -> shattered drifting shards)
        if shatter_k <= 0.02:
            bar_rect = RoundedRectangle(
                corner_radius=0.06, width=bar_w, height=0.16,
                fill_color=barrier_color, fill_opacity=0.22,
                stroke_color=barrier_color, stroke_width=2.6,
            ).move_to([0.0, bar_y, 0.0])
            g.add(soft_bloom(bar_rect, barrier_color, inner_opacity=0.16, outer_opacity=0.05))
            g.add(ceil_lbl.copy())
            # Stress cracks appear as core approaches impact (rise_k > 0.65)
            crack_k = max(0.0, min(1.0, (rise_k - 0.62) / 0.38))
            if crack_k > 0.02:
                for p0, p1 in crack_rays:
                    end_p = [p0[0] + (p1[0] - p0[0]) * crack_k, p0[1] + (p1[1] - p0[1]) * crack_k, 0.0]
                    g.add(Line(p0, end_p, stroke_color=C_WHITE, stroke_width=2.0, stroke_opacity=0.85 * crack_k))
        else:
            shard_op = max(0.0, 1.0 - shatter_ease * 0.88)
            if shard_op > 0.02:
                for x0, x1, vx, vy, rot in shard_specs:
                    cx_s = (x0 + x1) * 0.5 + vx * shatter_ease * 1.15
                    cy_s = bar_y + vy * shatter_ease * 0.85
                    seg = RoundedRectangle(
                        corner_radius=0.04, width=(x1 - x0) * 0.92, height=0.13,
                        fill_color=barrier_color, fill_opacity=0.24 * shard_op,
                        stroke_color=barrier_color, stroke_width=2.0, stroke_opacity=shard_op,
                    ).move_to([cx_s, cy_s, 0.0]).rotate(rot * shatter_ease)
                    g.add(seg)
            c_fade = max(0.0, 1.0 - shatter_ease * 2.2)
            if c_fade > 0.02:
                g.add(ceil_lbl.copy().set_opacity(c_fade))

            # Radiant light beams bursting upward through the shattered opening
            for ang_deg in (-38, -20, -6, 8, 22, 40):
                rad = math.radians(ang_deg)
                length = (1.15 + 0.55 * shatter_ease) * (0.94 + 0.06 * math.sin(t * 2.8 + ang_deg))
                p_end = [math.sin(rad) * length * 1.45, bar_y - 0.10 + math.cos(rad) * length, 0.0]
                ray = Line([0.0, bar_y - 0.10, 0.0], p_end, stroke_color=burst_color, stroke_width=2.2, stroke_opacity=0.26 * shatter_ease)
                g.add(ray)

            # Illuminated crown label in the newly opened sky
            if shatter_ease > 0.25:
                al_op = min(1.0, (shatter_ease - 0.25) / 0.55)
                al = above_lbl.copy().set_opacity(al_op)
                al.move_to([0.0, 1.32 + 0.14 * al_op, 0.0])
                g.add(al)

        # Rising luminous core orb (soft bloom + breathing halo)
        core_col = light_color if shatter_k < 0.35 else burst_color
        orb_r = 0.58 + 0.05 * shatter_ease + 0.015 * math.sin(t * 3.0)
        g.add(Circle(radius=orb_r * 1.85, fill_color=core_col, fill_opacity=0.14 + 0.08 * shatter_ease, stroke_width=0).move_to([0.0, cy, 0.0]))
        g.add(Circle(radius=orb_r * 1.32, fill_color=core_col, fill_opacity=0.22, stroke_width=0).move_to([0.0, cy, 0.0]))
        g.add(Circle(
            radius=orb_r, fill_color="#0A1E2B", fill_opacity=0.96,
            stroke_color=core_col, stroke_width=3.2,
        ).move_to([0.0, cy, 0.0]))
        g.add(core_lbl.copy().move_to([0.0, cy, 0.0]))
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_dynamic).set_z_index(10))
    return {
        "progress": progress,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_flywheel_loop(
    *,
    stations: tuple[str, str, str, str] = ("① 学习", "② 实践", "③ 创造", "④ 发现"),
    core_label: str = "正反馈飞轮",
    core_color: str = C_MINT,
    accent_color: str = C_GOLD,
) -> dict:
    """Zero-fake-number conceptual 4-station luminous flywheel with twin orbiting comet pulses.

    Ideal for learning/creation/habit cycles where no arbitrary dollar amounts belong.
    Strictly fits inside safe vertical band y in [-1.68, +1.68].
    """
    radius = 1.24
    center = np.array([0.0, 0.0, 0.0])
    angles_deg = (90.0, 0.0, -90.0, 180.0)  # Top, Right, Bottom, Left (clockwise)
    pos_offsets = (
        np.array([0.0, 1.36, 0.0]),
        np.array([2.65, 0.0, 0.0]),
        np.array([0.0, -1.36, 0.0]),
        np.array([-2.65, 0.0, 0.0]),
    )

    ring_raw = Circle(radius=radius, stroke_color=core_color, stroke_width=3.0, stroke_opacity=0.82).move_to(center)
    ring = soft_bloom(ring_raw, core_color, inner_opacity=0.22, outer_opacity=0.07).set_z_index(2)

    # 4 subtle directional arrowheads on the ring quadrants (45°, -45°, -135°, 135°)
    chevs = VGroup()
    for deg in (45, -45, -135, 135):
        rad = math.radians(deg)
        px = radius * math.cos(rad)
        py = radius * math.sin(rad)
        # Clockwise tangent angle
        tang = rad - math.pi / 2.0
        tri = Polygon(
            np.array([0.0, 0.09, 0.0]),
            np.array([-0.075, -0.06, 0.0]),
            np.array([0.075, -0.06, 0.0]),
            fill_color=accent_color, fill_opacity=0.85, stroke_width=0,
        )
        tri.rotate(tang - math.pi / 2.0).move_to([px, py, 0.0])
        chevs.add(tri)
    chevs.set_z_index(4)

    # Central breathing core badge
    core_halo = Circle(radius=0.76, fill_color=core_color, fill_opacity=0.14, stroke_width=0).move_to(center)
    core_disc = Circle(radius=0.58, fill_color="#0B1D2E", fill_opacity=0.96, stroke_color=core_color, stroke_width=2.8).move_to(center)
    core_txt = txt(core_label, size=18, color=C_WHITE, max_w=1.05).move_to(center)
    living_glow_pulse(core_halo, min_op=0.10, max_op=0.24, freq=2.2)
    core = VGroup(core_halo, core_disc, core_txt).set_z_index(6)

    # 4 station cards + connecting ticks to the ring
    station_mobs = []
    connectors = VGroup()
    colors = (core_color, accent_color, core_color, accent_color)
    for idx, (label_s, pos, col, deg) in enumerate(zip(stations[:4], pos_offsets, colors, angles_deg)):
        card = pill(label_s, size=20, color=col, fill=C_CARD, stroke=col, max_w=2.4).move_to(pos).set_z_index(7)
        station_mobs.append(card)
        rad = math.radians(deg)
        ring_pt = np.array([radius * math.cos(rad), radius * math.sin(rad), 0.0])
        if idx in (1, 3):  # right / left cards connect horizontally to the ring
            edge_pt = card.get_left() if idx == 1 else card.get_right()
            connectors.add(Line(ring_pt, edge_pt, stroke_color=col, stroke_width=2.2, stroke_opacity=0.65))
    connectors.set_z_index(3)

    # Twin zero-allocation orbiting comet pulses along the circular ring
    clock_mob, clk = _make_clock()
    speed = ValueTracker(0.55)  # revolutions per second

    pulses = VGroup()
    for phase_off, p_col in ((0.0, accent_color), (0.5, core_color)):
        halo = Circle(radius=0.16, fill_color=p_col, fill_opacity=0.28, stroke_width=0)
        dot = Dot(radius=0.068, color=C_WHITE)
        pair = VGroup(halo, dot)
        pair._phase = phase_off  # type: ignore[attr-defined]

        def _orbit(m, dt, ph=phase_off):
            ang = math.pi / 2.0 - (clk["t"] * max(0.15, float(speed.get_value())) + ph) * math.tau
            m.move_to([radius * math.cos(ang), radius * math.sin(ang), 0.0])

        pair.add_updater(_orbit)
        pulses.add(pair)
    pulses.set_z_index(9)

    static_grp = VGroup(ring, chevs, connectors, core, *station_mobs)
    dyn_grp = VGroup(clock_mob, pulses)
    return {
        "ring": ring,
        "core": core,
        "stations": station_mobs,
        "speed": speed,
        "static": static_grp,
        "dynamic": dyn_grp,
        "all": VGroup(static_grp, dyn_grp),
    }


def build_one_way_trapdoor(
    *,
    title: str = "单向函数 · 公钥密码基础",
    input_label: str = "明文 / 私钥",
    output_label: str = "密文 / 公钥",
    forward_label: str = "正向计算：极易 ✓",
    reverse_label: str = "反向求解：极难 ✗",
    accent_color: str = C_MINT,
    warn_color: str = C_RED,
) -> dict:
    """Animated one-way cryptographic trapdoor: fast green forward lock vs blocked red reverse wall.

    Strictly bounded inside x in [-4.2, +4.2], y in [-1.95, +2.05], zero Pango inside always_redraw.
    """
    hdr = pill(title, size=18, color=C_GOLD, fill=C_CARD, stroke=C_GOLD, max_w=5.2).move_to([0.0, 1.82, 0]).set_z_index(8)

    # Left input node & right cryptographic padlock node
    l_box = RoundedRectangle(
        width=1.85, height=1.22, corner_radius=0.18,
        fill_color="#0D2234", fill_opacity=0.94, stroke_color=accent_color, stroke_width=2.4,
    ).move_to([-3.22, -0.08, 0])
    l_txt = txt(input_label, size=18, color=C_WHITE, max_w=1.65).move_to([-3.22, -0.08, 0])

    r_box = RoundedRectangle(
        width=1.85, height=1.22, corner_radius=0.18,
        fill_color="#1D1934", fill_opacity=0.94, stroke_color=C_GOLD, stroke_width=2.4,
    ).move_to([3.22, -0.08, 0])
    # Vector padlock icon inside right node (top half)
    shackle = Arc(radius=0.15, start_angle=0.0, angle=math.pi, stroke_color=C_GOLD, stroke_width=3.0).move_to([3.22, 0.20, 0])
    lock_body = RoundedRectangle(
        width=0.38, height=0.28, corner_radius=0.05,
        fill_color=C_GOLD, fill_opacity=0.90, stroke_width=0,
    ).move_to([3.22, 0.03, 0])
    keyhole = Dot(radius=0.04, color="#0B1328").move_to([3.22, 0.03, 0])
    r_txt = txt(output_label, size=17, color=C_WHITE, max_w=1.65).move_to([3.22, -0.36, 0])

    # Top forward track (smooth high-speed mint channel)
    fwd_y = 0.72
    fwd_line = Line([-2.22, fwd_y, 0], [2.22, fwd_y, 0], stroke_color=accent_color, stroke_width=3.0, stroke_opacity=0.75)
    fwd_tip = Polygon(
        np.array([2.28, fwd_y, 0]), np.array([2.08, fwd_y + 0.11, 0]), np.array([2.08, fwd_y - 0.11, 0]),
        fill_color=accent_color, fill_opacity=0.95, stroke_width=0,
    )
    fwd_lbl = txt(forward_label, size=17, color=accent_color, max_w=3.8).move_to([0.0, 1.12, 0])

    # Bottom reverse track (coral dashed line + 3 mathematical barrier walls)
    rev_y = -0.90
    rev_line = DashedLine([2.22, rev_y, 0], [-2.22, rev_y, 0], dash_length=0.14, stroke_color=warn_color, stroke_width=2.4, stroke_opacity=0.55)
    rev_lbl = txt(reverse_label, size=17, color=warn_color, max_w=3.8).move_to([0.0, -1.52, 0])

    walls = VGroup()
    wall_xs = (0.65, 0.0, -0.65)
    for wx in wall_xs:
        w_bar = RoundedRectangle(
            width=0.14, height=0.74, corner_radius=0.04,
            fill_color=warn_color, fill_opacity=0.32, stroke_color=warn_color, stroke_width=2.0,
        ).move_to([wx, rev_y, 0])
        walls.add(w_bar)

    static_grp = VGroup(hdr, l_box, l_txt, r_box, shackle, lock_body, keyhole, r_txt, fwd_line, fwd_tip, fwd_lbl, rev_line, walls, rev_lbl).set_z_index(4)

    progress = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    def _build_dyn() -> VGroup:
        p = max(0.0, min(1.0, float(progress.get_value())))
        t = clk["t"]
        g = VGroup()
        # Continuous smooth green data packets zipping left -> right
        for k in range(3):
            u = (t * 0.65 + k / 3.0) % 1.0
            fx = -2.15 + 4.25 * u
            g.add(Circle(radius=0.16, fill_color=accent_color, fill_opacity=0.24, stroke_width=0).move_to([fx, fwd_y, 0]))
            g.add(Dot(radius=0.07, color=C_WHITE).move_to([fx, fwd_y, 0]))

        # Reverse attempt red probe slamming into the first math barrier and recoiling
        if p > 0.08:
            cycle = (t * 0.90) % 1.0
            if cycle < 0.52:
                # Approach wall from right (x=2.12 -> x=0.80)
                k_in = cycle / 0.52
                rx = 2.12 - (2.12 - 0.82) * (k_in ** 1.3)
                g.add(Circle(radius=0.16, fill_color=warn_color, fill_opacity=0.28, stroke_width=0).move_to([rx, rev_y, 0]))
                g.add(Dot(radius=0.07, color=warn_color).move_to([rx, rev_y, 0]))
            else:
                # Impact shockwave + bounce back
                k_out = (cycle - 0.52) / 0.48
                rx = 0.82 + 0.55 * math.sin(k_out * math.pi * 0.5)
                ring_r = 0.12 + 0.42 * k_out
                ring_op = max(0.0, 0.78 * (1.0 - k_out))
                g.add(Circle(radius=ring_r, stroke_color=warn_color, stroke_width=2.4, stroke_opacity=ring_op).move_to([0.74, rev_y, 0]))
                g.add(Dot(radius=0.065, color=warn_color, fill_opacity=max(0.2, 1.0 - k_out)).move_to([rx, rev_y, 0]))
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_dyn).set_z_index(10))
    return {
        "progress": progress,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_quantum_interference(
    *,
    title: str = "经典穷举  VS  量子叠加干涉",
    classical_label: str = "经典比特：逐个排队试错",
    quantum_label: str = "量子叠加 · 纠缠 · 干涉",
    target_label: str = "正确解放大",
    accent_color: str = "#38BDF8",
    gold_color: str = C_GOLD,
) -> dict:
    """Classical sequential bit search vs quantum superposition wave interference amplifying the target solution."""
    hdr = pill(title, size=18, color=gold_color, fill=C_CARD, stroke=gold_color, max_w=5.6).move_to([0.0, 1.92, 0]).set_z_index(8)

    # Upper lane: classical sequential 0/1 cells
    c_lbl = txt(classical_label, size=16, color=C_MUTED, max_w=4.4).move_to([-1.85, 1.32, 0])
    n_cells = 8
    cell_xs = [(-3.15 + i * 0.90) for i in range(n_cells)]
    cell_y = 0.82
    cells = VGroup()
    bits = ("0", "1", "0", "0", "1", "1", "0", "1")
    for cx, b in zip(cell_xs, bits):
        box = RoundedRectangle(
            width=0.68, height=0.52, corner_radius=0.08,
            fill_color="#0F1C36", fill_opacity=0.92, stroke_color=C_BORDER, stroke_width=1.6,
        ).move_to([cx, cell_y, 0])
        bt = txt(b, size=16, color=C_MUTED, max_w=0.4).move_to([cx, cell_y, 0])
        cells.add(box, bt)

    # Divider line
    div = DashedLine([-4.05, 0.25, 0], [4.05, 0.25, 0], dash_length=0.14, stroke_color=C_BORDER, stroke_width=1.4, stroke_opacity=0.45)

    # Lower lane: quantum wave baseline + target callout
    q_lbl = txt(quantum_label, size=16, color=accent_color, max_w=4.8).move_to([-1.75, -0.08, 0])
    base_y = -1.18
    q_axis = Line([-3.85, base_y, 0], [3.85, base_y, 0], stroke_color=C_BORDER, stroke_width=1.4, stroke_opacity=0.45)
    t_badge = pill(target_label, size=15, color=gold_color, fill="#1E180B", stroke=gold_color, max_w=2.3).move_to([0.85, -0.10, 0]).set_z_index(9)

    static_grp = VGroup(hdr, c_lbl, cells, div, q_lbl, q_axis, t_badge).set_z_index(4)

    progress = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    def _wave_mob(xs, ys, col, sw, op):
        pts = [np.array([float(x), float(y), 0.0]) for x, y in zip(xs, ys)]
        m = VMobject(stroke_color=col, stroke_width=sw, stroke_opacity=op)
        m.set_points_smoothly(pts)
        return m

    def _build_dyn() -> VGroup:
        p = max(0.0, min(1.0, float(progress.get_value())))
        t = clk["t"]
        g = VGroup()

        # Classical slow sequential cursor stepping cell by cell
        cur_idx = int((t * 1.45) % n_cells)
        cx = cell_xs[cur_idx]
        g.add(
            RoundedRectangle(
                width=0.74, height=0.58, corner_radius=0.09,
                fill_color=C_RED, fill_opacity=0.22, stroke_color=C_RED, stroke_width=2.6,
            ).move_to([cx, cell_y, 0])
        )

        # Quantum superposition: 3 interfering phase waves + constructive interference spike at x=0.85
        xs = np.linspace(-3.80, 3.80, 72)
        target_x = 0.85
        w1 = base_y + (0.28 * (1.0 - 0.55 * p)) * np.sin(2.4 * xs - t * 3.1)
        w2 = base_y + (0.24 * (1.0 - 0.55 * p)) * np.sin(3.6 * xs + t * 2.5 + 1.1)
        g.add(_wave_mob(xs, w1, accent_color, 2.0, 0.55))
        g.add(_wave_mob(xs, w2, "#A78BFA", 1.8, 0.48))

        # Constructive interference envelope: noise cancels while target peak rockets upward
        gauss = np.exp(-((xs - target_x) ** 2) / (2.0 * (0.42 ** 2)))
        ripple = (0.26 * (1.0 - 0.72 * p)) * np.sin(2.9 * xs - t * 2.8)
        peak_h = (0.22 + 0.92 * p) * (1.0 + 0.06 * math.sin(t * 4.5))
        w_sum = base_y + ripple + peak_h * gauss
        g.add(_wave_mob(xs, w_sum, gold_color, 3.4, 0.95))

        if p > 0.20:
            peak_y = base_y + peak_h
            g.add(Circle(radius=0.18 + 0.08 * p, fill_color=gold_color, fill_opacity=0.26 * p, stroke_width=0).move_to([target_x, peak_y, 0]))
            g.add(Dot(radius=0.075, color=C_WHITE).move_to([target_x, peak_y, 0]))
            # Subtle vertical guide beam into target peak
            g.add(DashedLine([target_x, base_y, 0], [target_x, peak_y, 0], dash_length=0.08, stroke_color=gold_color, stroke_width=1.6, stroke_opacity=0.55 * p))
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_dyn).set_z_index(10))
    return {
        "progress": progress,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_qkd_eavesdrop(
    *,
    title: str = "量子密码学 · QKD 窃听检测",
    sender_label: str = "发送方 Alice",
    receiver_label: str = "接收方 Bob",
    eve_label: str = "窃听拦截",
    alert_label: str = "量子态受扰 · 发现窃听！",
    channel_color: str = "#38BDF8",
    warn_color: str = C_RED,
) -> dict:
    """Quantum Key Distribution channel showing polarized photons turning red & alarming upon eavesdropping."""
    hdr = pill(title, size=18, color=C_MINT, fill=C_CARD, stroke=C_MINT, max_w=5.4).move_to([0.0, 1.88, 0]).set_z_index(8)

    ch_y = -0.35
    s_box = RoundedRectangle(
        width=1.82, height=1.08, corner_radius=0.18,
        fill_color="#0D2234", fill_opacity=0.94, stroke_color=channel_color, stroke_width=2.4,
    ).move_to([-3.26, ch_y, 0])
    s_txt = txt(sender_label, size=17, color=C_WHITE, max_w=1.62).move_to([-3.26, ch_y, 0])

    r_box = RoundedRectangle(
        width=1.82, height=1.08, corner_radius=0.18,
        fill_color="#0D2234", fill_opacity=0.94, stroke_color=C_MINT, stroke_width=2.4,
    ).move_to([3.26, ch_y, 0])
    r_txt = txt(receiver_label, size=17, color=C_WHITE, max_w=1.62).move_to([3.26, ch_y, 0])

    fiber_outer = Line([-2.32, ch_y, 0], [2.32, ch_y, 0], stroke_color=channel_color, stroke_width=8.0, stroke_opacity=0.16)
    fiber_core = Line([-2.32, ch_y, 0], [2.32, ch_y, 0], stroke_color=channel_color, stroke_width=2.2, stroke_opacity=0.72)

    eve_badge = pill(eve_label, size=16, color=warn_color, fill="#2A1018", stroke=warn_color, max_w=2.4).move_to([0.0, 0.92, 0]).set_z_index(8)
    alert_pill = pill(alert_label, size=16, color=C_GOLD, fill="#24150E", stroke=warn_color, max_w=5.4).move_to([0.0, -1.48, 0]).set_z_index(8)

    static_grp = VGroup(hdr, s_box, s_txt, r_box, r_txt, fiber_outer, fiber_core, eve_badge, alert_pill).set_z_index(4)

    intrude = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    def _build_dyn() -> VGroup:
        k = max(0.0, min(1.0, float(intrude.get_value())))
        t = clk["t"]
        g = VGroup()

        # Eavesdropper probe descending toward fiber midpoint as intrude 0 -> 1
        if k > 0.02:
            probe_top = 0.62
            probe_bot = probe_top - (probe_top - (ch_y + 0.06)) * k
            g.add(Line([0.0, probe_top, 0], [0.0, probe_bot, 0], stroke_color=warn_color, stroke_width=3.2, stroke_opacity=0.92))
            g.add(Dot(radius=0.08, color=warn_color).move_to([0.0, probe_bot, 0]))

        # Polarized photons flowing left -> right along quantum channel
        n_photons = 6
        for i in range(n_photons):
            u = (t * 0.42 + i / float(n_photons)) % 1.0
            px = -2.20 + 4.40 * u
            disturbed = k > 0.65 and px >= 0.0
            p_col = warn_color if disturbed else channel_color
            py = ch_y + (0.12 * math.sin(t * 22.0 + i * 2.1) if disturbed else 0.0)
            g.add(Circle(radius=0.14, fill_color=p_col, fill_opacity=0.25, stroke_width=0).move_to([px, py, 0]))
            g.add(Dot(radius=0.055, color=C_WHITE if not disturbed else warn_color).move_to([px, py, 0]))
            # Polarization angle tick
            ang = (i * 0.785) + (math.sin(t * 16.0 + i) * 1.1 if disturbed else 0.0)
            dx, dy = 0.13 * math.cos(ang), 0.13 * math.sin(ang)
            g.add(Line([px - dx, py - dy, 0], [px + dx, py + dy, 0], stroke_color=p_col, stroke_width=2.2))

        # Alarm ripples at midpoint and receiver once eavesdropper touches the fiber
        if k > 0.68:
            pulse_u = (t * 1.4) % 1.0
            r_rad = 0.16 + 0.52 * pulse_u
            r_op = max(0.0, 0.80 * (1.0 - pulse_u))
            g.add(Circle(radius=r_rad, stroke_color=warn_color, stroke_width=2.4, stroke_opacity=r_op).move_to([0.0, ch_y, 0]))
            g.add(Circle(radius=0.55 + 0.35 * pulse_u, stroke_color=warn_color, stroke_width=2.2, stroke_opacity=r_op * 0.85).move_to([3.26, ch_y, 0]))

        return g

    dyn = VGroup(clock_mob, always_redraw(_build_dyn).set_z_index(10))
    return {
        "intrude": intrude,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_lattice_shield(
    *,
    title: str = "后量子密码学 · 抗量子数学护盾",
    classic_label: str = "经典算力攻击",
    quantum_label: str = "量子算法攻击",
    shield_label: str = "新数学难题晶格护盾",
    asset_label: str = "BTC · ETH 资产安全",
    shield_color: str = C_MINT,
    warn_color: str = C_RED,
) -> dict:
    """Post-quantum geometric lattice barrier deflecting both classical and quantum attack beams."""
    hdr = pill(title, size=18, color=C_GOLD, fill=C_CARD, stroke=C_GOLD, max_w=5.8).move_to([0.0, 1.90, 0]).set_z_index(8)

    # Two attack emitters on the left
    c_src = pill(classic_label, size=15, color="#38BDF8", fill="#0E1D34", stroke="#38BDF8", max_w=2.4).move_to([-3.05, 0.72, 0])
    q_src = pill(quantum_label, size=15, color=warn_color, fill="#2A1018", stroke=warn_color, max_w=2.4).move_to([-3.05, -0.72, 0])

    # Central geometric lattice shield (3x4 connected hexagonal/diamond lattice nodes)
    sx = 0.25
    lattice = VGroup()
    node_pts: list[np.ndarray] = []
    for row in range(4):
        ny = 0.92 - row * 0.62
        for col_i in (-1, 0, 1):
            nx = sx + col_i * 0.34 + (0.14 if row % 2 == 1 else -0.06)
            node_pts.append(np.array([nx, ny, 0.0]))
    for i in range(len(node_pts)):
        for j in range(i + 1, len(node_pts)):
            if np.linalg.norm(node_pts[i] - node_pts[j]) <= 0.78:
                lattice.add(Line(node_pts[i], node_pts[j], stroke_color=shield_color, stroke_width=1.8, stroke_opacity=0.58))
    for pt in node_pts:
        lattice.add(Dot(radius=0.055, color=shield_color).move_to(pt))

    shield_frame = RoundedRectangle(
        width=1.32, height=2.32, corner_radius=0.28,
        fill_color=shield_color, fill_opacity=0.10, stroke_color=shield_color, stroke_width=2.6,
    ).move_to([sx, 0.0, 0])
    s_lbl = txt(shield_label, size=15, color=shield_color, max_w=3.2).move_to([sx, -1.52, 0])

    # Protected asset core on the right
    a_halo = Circle(radius=0.92, fill_color=C_GOLD, fill_opacity=0.12, stroke_width=0).move_to([3.05, 0.0, 0])
    a_box = RoundedRectangle(
        width=1.95, height=1.22, corner_radius=0.20,
        fill_color="#1E180B", fill_opacity=0.95, stroke_color=C_GOLD, stroke_width=2.6,
    ).move_to([3.05, 0.0, 0])
    a_txt = txt(asset_label, size=16, color=C_GOLD, max_w=1.75).move_to([3.05, 0.0, 0])
    living_glow_pulse(a_halo, min_op=0.08, max_op=0.22, freq=2.0)

    static_grp = VGroup(hdr, c_src, q_src, shield_frame, lattice, s_lbl, a_halo, a_box, a_txt).set_z_index(4)

    attack = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    def _build_dyn() -> VGroup:
        k = max(0.0, min(1.0, float(attack.get_value())))
        t = clk["t"]
        g = VGroup()
        if k <= 0.02:
            return g

        impact_x = sx - 0.66
        beams = (
            (0.72, "#38BDF8", 1.0),
            (-0.72, warn_color, -1.0),
        )
        for by, bcol, dir_y in beams:
            u = (t * 0.95 + (0.0 if dir_y > 0 else 0.45)) % 1.0
            if u < 0.55:
                # Incoming beam pulse traveling right toward shield
                f = u / 0.55
                px = -1.85 + (impact_x - (-1.85)) * f
                g.add(Line([max(-1.85, px - 0.42), by, 0], [px, by, 0], stroke_color=bcol, stroke_width=3.6, stroke_opacity=0.92))
                g.add(Dot(radius=0.07, color=C_WHITE).move_to([px, by, 0]))
            else:
                # Deflected spark + damped-spring shield recoil & ripple
                f = (u - 0.55) / 0.45
                sp = spring_eval(f, damping=14.0, stiffness=340.0, mass=0.75, settle_s=0.45)
                recoil_dx = (1.0 - sp) * 0.13
                r_op = max(0.0, 0.88 * (1.0 - f))
                g.add(
                    RoundedRectangle(
                        width=1.32, height=2.32, corner_radius=0.28,
                        fill_opacity=0.0, stroke_color=shield_color, stroke_width=3.8, stroke_opacity=r_op * 0.65,
                    ).move_to([sx + recoil_dx, 0.0, 0])
                )
                g.add(
                    Circle(
                        radius=max(0.06, 0.08 + 0.34 * sp),
                        stroke_color=shield_color, stroke_width=2.6, stroke_opacity=r_op,
                    ).move_to([impact_x + recoil_dx, by, 0])
                )
                dx = impact_x - 0.72 * sp
                dy = by + dir_y * 0.54 * sp
                g.add(Line([impact_x + recoil_dx, by, 0], [dx, dy, 0], stroke_color=bcol, stroke_width=2.4, stroke_opacity=r_op))
                g.add(Dot(radius=0.055, color=bcol, fill_opacity=r_op).move_to([dx, dy, 0]))
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_dyn).set_z_index(10))
    return {
        "attack": attack,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }


def build_pipeline_stages(
    *,
    title: str = "后量子安全升级路线",
    subtitle: str = "从算法研究到资产迁移，每一步都需要时间",
    stages: tuple[str, ...] = ("算法研究", "技术验证", "系统兼容", "协议升级", "资产迁移"),
    accent_color: str = C_GOLD,
    active_color: str = C_MINT,
) -> dict:
    """Multi-stage horizontal engineering pipeline with animated glowing progress pulse lighting each milestone."""
    items = list(stages[:5]) if stages else ["Stage 1", "Stage 2", "Stage 3"]
    n = len(items)
    hdr = pill(title, size=18, color=accent_color, fill=C_CARD, stroke=accent_color, max_w=5.6).move_to([0.0, 1.72, 0]).set_z_index(8)
    sub = txt(subtitle, size=16, color=C_MUTED, max_w=7.6).move_to([0.0, -1.48, 0]).set_z_index(8)

    y_rail = -0.15
    y_track = y_rail + 0.62
    xs = np.linspace(-3.45, 3.45, n) if n > 1 else [0.0]
    card_w = min(1.55, 7.6 / max(1, n) - 0.22)

    base_rail = Line([float(xs[0]), y_track, 0], [float(xs[-1]), y_track, 0], stroke_color=C_BORDER, stroke_width=4.0, stroke_opacity=0.45)

    nodes_grp = VGroup()
    for idx, (nx, lbl) in enumerate(zip(xs, items)):
        nx_f = float(nx)
        box = RoundedRectangle(
            width=card_w, height=1.18, corner_radius=0.16,
            fill_color=C_CARD, fill_opacity=0.94, stroke_color=C_BORDER, stroke_width=2.0,
        ).move_to([nx_f, y_rail, 0])
        num_dot = Circle(radius=0.19, fill_color="#0D1D36", fill_opacity=0.98, stroke_color=accent_color, stroke_width=2.0).move_to([nx_f, y_track, 0])
        num_txt = txt(f"{idx + 1}", size=14, color=accent_color, max_w=0.3).move_to([nx_f, y_track, 0])
        lbl_txt = txt(lbl, size=16, color=C_WHITE, max_w=card_w - 0.16).move_to([nx_f, y_rail - 0.08, 0])
        nodes_grp.add(box, num_dot, num_txt, lbl_txt)

    static_grp = VGroup(hdr, base_rail, nodes_grp, sub).set_z_index(4)

    progress = ValueTracker(0.0)
    clock_mob, clk = _make_clock()

    def _build_dyn() -> VGroup:
        p = max(0.0, min(1.0, float(progress.get_value())))
        t = clk["t"]
        g = VGroup()
        x0, x1 = float(xs[0]), float(xs[-1])
        cur_x = x0 + (x1 - x0) * p

        if cur_x > x0 + 0.02:
            g.add(Line([x0, y_track, 0], [cur_x, y_track, 0], stroke_color=active_color, stroke_width=4.6, stroke_opacity=0.92))

        for idx, nx in enumerate(xs):
            nx_f = float(nx)
            thresh = idx / max(1, n - 1)
            if p + 0.02 >= thresh:
                is_head = abs(p - thresh) <= (0.55 / max(1, n - 1))
                col = accent_color if is_head else active_color
                g.add(
                    RoundedRectangle(
                        width=card_w + 0.04, height=1.22, corner_radius=0.17,
                        fill_opacity=0.0, stroke_color=col, stroke_width=2.8 if is_head else 2.2,
                    ).move_to([nx_f, y_rail, 0])
                )
                if is_head:
                    pulse_r = 0.24 + 0.06 * math.sin(t * 4.8)
                    g.add(Circle(radius=pulse_r, stroke_color=accent_color, stroke_width=2.0, stroke_opacity=0.72).move_to([nx_f, y_track, 0]))

        # Leading glowing comet gliding cleanly along the upper milestone track
        g.add(Circle(radius=0.18, fill_color=accent_color, fill_opacity=0.28, stroke_width=0).move_to([cur_x, y_track, 0]))
        g.add(Dot(radius=0.075, color=C_WHITE).move_to([cur_x, y_track, 0]))
        return g

    dyn = VGroup(clock_mob, always_redraw(_build_dyn).set_z_index(10))
    return {
        "progress": progress,
        "static": static_grp,
        "dynamic": dyn,
        "all": VGroup(static_grp, dyn),
    }




