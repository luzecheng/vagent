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
)

try:
    from manim import (  # type: ignore
        Arrow,
        Axes,
        BOLD,
        Circle,
        DashedLine,
        Dot,
        DoubleArrow,
        FadeIn,
        FadeOut,
        LEFT,
        Line,
        NORMAL,
        RIGHT,
        RoundedRectangle,
        Scene,
        Text,
        VGroup,
        config,
    )

    HAS_MANIM = True
except ImportError:  # pragma: no cover - allows importing constants from vagent's non-manim venv
    HAS_MANIM = False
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
    y: float = -2.02,
):
    """Standard bottom-of-panel takeaway ribbon."""
    return pill(s, size=size, color=color, fill=fill, stroke=color, max_w=max_w).move_to([0, y, 0])


def frosted_panel():
    """Standard 9.56x5.56 frosted midnight glass backdrop."""
    return RoundedRectangle(
        width=9.56,
        height=5.56,
        corner_radius=0.28,
        fill_color=C_PANEL,
        fill_opacity=0.54,
        stroke_color=C_BORDER,
        stroke_width=1.8,
        stroke_opacity=0.55,
    )


class SkyStageScene(Scene):
    """Base Scene with exact timeline sync helpers and standard frosted panel."""

    def setup(self):
        self._t = 0.0

    def go(self, *anims, run_time: float = 0.5):
        rt = max(0.05, float(run_time))
        self.play(*anims, run_time=rt)
        self._t += rt

    def sync_to(self, target_t: float):
        dt = float(target_t) - self._t
        if dt > 0.04:
            self.wait(dt)
            self._t += dt

    def fade_in_panel(self, at: float = 1.50, run_time: float = 0.45):
        panel = frosted_panel()
        self.sync_to(at)
        self.go(FadeIn(panel), run_time=run_time)
        return panel

    def fade_out_act(self, group, before_t: float, run_time: float = 0.45):
        self.sync_to(max(self._t, float(before_t) - run_time))
        self.go(FadeOut(group), run_time=run_time)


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
    top_grp = VGroup(top_arr, top_card, top_t1, top_t2)
    bot_grp = VGroup(bot_arr, bot_card, bot_t1, bot_t2)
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
    parts = [p1, p1_t1, p1_t2, mid, p2, p2_t1, p2_t2]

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
        banner_grp = VGroup(bg, bt)
        parts.extend([bg, bt])

    return {
        "left_pillar": VGroup(p1, p1_t1, p1_t2),
        "right_pillar": VGroup(p2, p2_t1, p2_t2),
        "connector": mid,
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
    inf_dot = Dot(inf_pt, radius=0.11, color=C_GOLD)
    inf_pill = pill(inflection_label, size=17, color=C_GOLD, fill="#241D10", stroke=C_GOLD, px=0.18, py=0.08, max_w=2.4).move_to([inf_pt[0] - 1.55, inf_pt[1] + 0.42, 0])
    inf_arr = Arrow([inf_pill.get_right()[0] + 0.05, inf_pill.get_y(), 0], [inf_pt[0] - 0.12, inf_pt[1] + 0.04, 0], color=C_GOLD, stroke_width=2.6, buff=0)

    exp_tag = pill(exp_label, size=17, color=C_MINT, fill="#0D2528", stroke=C_MINT, px=0.16, py=0.08, max_w=2.0).move_to([3.45, 1.32, 0])
    lin_tag = pill(lin_label, size=16, color=C_MUTED, fill="#121B31", stroke=C_BORDER, px=0.16, py=0.08, max_w=2.0).move_to([3.45, -0.10, 0])

    all_group = VGroup(axes, x_lbl, y_lbl, lin_curve, exp_curve, inf_dot, inf_pill, inf_arr, exp_tag, lin_tag)
    return {
        "axes": VGroup(axes, x_lbl, y_lbl),
        "linear": VGroup(lin_curve, lin_tag),
        "exponential": VGroup(exp_curve, exp_tag),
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
        links.append(DoubleArrow(p_start, p_end, color=col, stroke_width=2.8, buff=0.08, tip_length=0.16))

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

