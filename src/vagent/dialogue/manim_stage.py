"""Full-screen portrait (1080x1920) Manim stage for pure-dialogue story videos.

No 3D world, no 3D robot models:
- Full 9:16 portrait canvas (`frame_width=9.0, frame_height=16.0, fps=30`, opaque backdrop)
- Top voice-turn indicator (`y = +6.55`): minimalist dual-speaker pills + live 5-bar waveform
  highlighting only whoever is currently speaking (zero character avatars needed)
- Center story canvas (`x in [-4.1, +4.1], y in [-3.0, +5.4]`): 8.2 x 8.4 unobstructed stage
  for bespoke Manim storytelling & concept illustrations
- Bottom subtitle safe zone (`y in [-7.2, -3.6]`): kept cleanly dark & uncluttered for crisp
  speaker-badged borderless subtitles burned by `vagent.dialogue.render`.
"""
from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path
from typing import Any

import numpy as np
from manim import (
    Circle,
    DashedLine,
    Dot,
    FadeIn,
    FadeOut,
    Line,
    Rectangle,
    RoundedRectangle,
    Scene,
    VGroup,
    always_redraw,
    config,
    rate_functions,
    LEFT,
    RIGHT,
    UP,
    DOWN,
)

from robotfilm.manim_kit import (
    C_BORDER,
    C_CARD,
    C_GOLD,
    C_MINT,
    C_MUTED,
    C_WHITE,
    gentle_spring,
    pill,
    snappy_spring,
    soft_bloom,
    spring_out,
    txt,
)

PORTRAIT_PIXEL_WIDTH = 1080
PORTRAIT_PIXEL_HEIGHT = 1920
PORTRAIT_FRAME_WIDTH = 9.0
PORTRAIT_FRAME_HEIGHT = 16.0
PORTRAIT_FPS = 30

# Clean deep storybook-midnight palette (no 3D world needed)
BG_TOP = "#0A1226"
BG_CORE = "#0D1730"
BG_BOTTOM = "#070C18"
C_MOM = "#FFD166"
C_SON = "#38BDF8"


def configure_portrait_dialogue(fps: int = PORTRAIT_FPS) -> None:
    """Configure Manim for full-screen 1080x1920 opaque portrait rendering."""
    config.pixel_width = PORTRAIT_PIXEL_WIDTH
    config.pixel_height = PORTRAIT_PIXEL_HEIGHT
    config.frame_width = PORTRAIT_FRAME_WIDTH
    config.frame_height = PORTRAIT_FRAME_HEIGHT
    config.frame_rate = int(fps)
    config.transparent = False
    config.background_color = BG_BOTTOM


def load_dialogue_timeline(ep_dir: Path, lang: str = "zh") -> dict[str, Any]:
    fname = "timeline_en.json" if lang == "en" else "timeline.json"
    p = ep_dir / fname
    return json.loads(p.read_text(encoding="utf-8"))


def _make_clock():
    clk = {"t": 0.0}
    mob = Dot(radius=0.001, fill_opacity=0.0, stroke_opacity=0.0).move_to([99.0, 99.0, 0.0])

    def _tick(_m, dt):
        clk["t"] += float(dt)

    mob.add_updater(_tick)
    return mob, clk


def _build_storybook_backdrop(theme: str = "night") -> VGroup:
    """Silky multi-layer deep gradient backdrop with subtle warm/cool ambient radial aura."""
    if theme == "warm":
        base_col, halo1_col, halo2_col = "#12101B", "#3B2848", "#2B2118"
    elif theme == "slate":
        base_col, halo1_col, halo2_col = "#0B1320", "#162A45", "#102332"
    else:
        base_col, halo1_col, halo2_col = "#080E1C", "#132347", "#1B1636"

    bg = Rectangle(width=9.6, height=16.6, fill_color=base_col, fill_opacity=1.0, stroke_width=0).set_z_index(-20)
    # Soft concentric ambient glow centered on the story canvas (y = +1.3)
    glows = VGroup()
    for r, op, col in (
        (5.6, 0.14, halo1_col),
        (4.2, 0.16, halo1_col),
        (3.0, 0.14, halo2_col),
        (1.9, 0.10, halo2_col),
    ):
        glows.add(Circle(radius=r, fill_color=col, fill_opacity=op, stroke_width=0).move_to([0.0, 1.35, 0]))
    glows.set_z_index(-18)

    # Subtle lower fade band anchoring the bottom subtitle safe zone
    sub_band = Rectangle(width=9.6, height=4.8, fill_color="#050811", fill_opacity=0.58, stroke_width=0).move_to([0.0, -5.8, 0]).set_z_index(-16)
    divider = Line([-3.7, -3.42, 0], [3.7, -3.42, 0], stroke_color=C_BORDER, stroke_width=1.2, stroke_opacity=0.22).set_z_index(-15)
    return VGroup(bg, glows, sub_band, divider)


def _build_ambient_stars(count: int = 18, seed: int = 2026) -> VGroup:
    rng = random.Random(seed)
    clock_mob, clk = _make_clock()
    pts = [
        (
            rng.uniform(-4.1, 4.1),
            rng.uniform(-2.6, 5.8),
            rng.uniform(0.018, 0.042),
            rng.uniform(0.6, 1.8),
            rng.uniform(0.0, math.tau),
            C_GOLD if i % 3 == 0 else C_WHITE,
        )
        for i in range(count)
    ]

    def _draw() -> VGroup:
        t = clk["t"]
        g = VGroup()
        for x0, y0, rad, freq, ph, col in pts:
            op = 0.12 + 0.24 * (0.5 + 0.5 * math.sin(t * freq + ph))
            y = y0 + 0.08 * math.sin(t * 0.35 + ph)
            g.add(Dot(radius=rad, color=col, fill_opacity=op).move_to([x0, y, 0]))
        return g

    return VGroup(clock_mob, always_redraw(_draw).set_z_index(-14))


def _build_speaker_voice_bar(timeline: dict[str, Any], *, lang: str = "zh", time_offset: float = 0.0) -> VGroup:
    """Minimalist top dual-speaker indicator: lights up & pulses 5 voice bars only for active speaker."""
    cast = timeline.get("cast") or {}
    shots = timeline.get("shots") or []
    # Display the two dialogue characters in the top voice bar (exclude optional 'narrator')
    spk_ids = [k for k in cast.keys() if k != "narrator"][:2]
    if len(spk_ids) < 2:
        seen = []
        for s in shots:
            sp = s.get("speaker")
            if sp and sp != "narrator" and sp not in seen:
                seen.append(sp)
        spk_ids = (seen + ["mom", "son"])[:2]

    left_id, right_id = spk_ids[0], spk_ids[1]
    left_info = cast.get(left_id) or {"label": "妈妈", "label_en": "Mom", "color": C_MOM, "bg_color": "#2A2110"}
    right_info = cast.get(right_id) or {"label": "儿子", "label_en": "Son", "color": C_SON, "bg_color": "#0D2438"}

    y_bar = 6.55
    x_l, x_r = -1.95, 1.95
    l_col = str(left_info.get("color", C_MOM))
    r_col = str(right_info.get("color", C_SON))
    l_lbl = str(left_info.get("label_en" if lang == "en" else "label", left_id))
    r_lbl = str(right_info.get("label_en" if lang == "en" else "label", right_id))

    l_box = RoundedRectangle(width=2.55, height=0.72, corner_radius=0.36, fill_color="#0E172A", fill_opacity=0.88, stroke_color=C_BORDER, stroke_width=1.6).move_to([x_l, y_bar, 0])
    r_box = RoundedRectangle(width=2.55, height=0.72, corner_radius=0.36, fill_color="#0E172A", fill_opacity=0.88, stroke_color=C_BORDER, stroke_width=1.6).move_to([x_r, y_bar, 0])
    l_dot = Dot(radius=0.085, color=l_col).move_to([x_l - 0.88, y_bar, 0])
    r_dot = Dot(radius=0.085, color=r_col).move_to([x_r - 0.88, y_bar, 0])
    l_txt = txt(l_lbl, size=18, color=C_WHITE, max_w=1.15).move_to([x_l - 0.20, y_bar, 0])
    r_txt = txt(r_lbl, size=18, color=C_WHITE, max_w=1.15).move_to([x_r - 0.20, y_bar, 0])
    link = DashedLine([x_l + 1.35, y_bar, 0], [x_r - 1.35, y_bar, 0], dash_length=0.10, stroke_color=C_BORDER, stroke_width=1.6, stroke_opacity=0.45)

    static_bar = VGroup(link, l_box, r_box, l_dot, r_dot, l_txt, r_txt).set_z_index(12)

    # Active windows: (start, voice_end, speaker_id)
    windows = [
        (float(s.get("start", 0.0)), float(s.get("voice_end", s.get("end", 0.0))), str(s.get("speaker", "")))
        for s in shots
    ]
    clock_mob, clk = _make_clock()

    def _draw_active() -> VGroup:
        t = clk["t"] + float(time_offset)
        active = ""
        for t0, t1, sp in windows:
            if t0 <= t <= t1 + 0.08:
                active = sp
                break
        g = VGroup()
        for sp_id, cx, col in ((left_id, x_l, l_col), (right_id, x_r, r_col)):
            is_on = (active == sp_id)
            if is_on:
                g.add(
                    RoundedRectangle(
                        width=2.62, height=0.78, corner_radius=0.39,
                        fill_color=col, fill_opacity=0.12,
                        stroke_color=col, stroke_width=2.8, stroke_opacity=0.95,
                    ).move_to([cx, y_bar, 0])
                )
            # 5 tiny voice bars on the right half of each speaker pill
            for b_idx in range(5):
                bx = cx + 0.48 + b_idx * 0.13
                if is_on:
                    amp = 0.10 + 0.18 * (0.5 + 0.5 * math.sin(t * 11.5 + b_idx * 1.35))
                    op = 0.95
                else:
                    amp = 0.045
                    op = 0.25
                g.add(Line([bx, y_bar - amp, 0], [bx, y_bar + amp, 0], stroke_color=col, stroke_width=3.2, stroke_opacity=op))
        return g

    return VGroup(static_bar, clock_mob, always_redraw(_draw_active).set_z_index(14))


class PortraitDialogueScene(Scene):
    """Base Scene for 1080x1920 pure-dialogue full-screen Manim story videos."""

    def setup(self):
        self._t = 0.0

    def go(self, *anims, run_time: float = 0.5, **kwargs):
        rt = max(0.05, float(run_time))
        self.play(*anims, run_time=rt, **kwargs)
        self._t += rt

    def sync_to(self, target_t: float):
        dt = float(target_t) - self._t
        if dt > 0.04:
            self.wait(dt)
            self._t += dt

    def setup_dialogue_stage(
        self,
        timeline: dict[str, Any],
        *,
        lang: str = "zh",
        theme: str = "night",
        show_voice_bar: bool = True,
        show_stars: bool = True,
        time_offset: float = 0.0,
    ) -> VGroup:
        """Install the full-screen portrait backdrop, ambient dust, and live dual-speaker top bar."""
        bg = _build_storybook_backdrop(theme=theme)
        self.add(bg)
        extras = [bg]
        if show_stars:
            stars = _build_ambient_stars()
            self.add(stars)
            extras.append(stars)
        if show_voice_bar:
            bar = _build_speaker_voice_bar(timeline, lang=lang, time_offset=time_offset)
            self.add(bar)
            extras.append(bar)
        return VGroup(*extras)

    @staticmethod
    def _clear_all_updaters(group) -> None:
        stack = [group]
        seen = set()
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

    def transition_act(self, outgoing, incoming, *, at: float | None = None, direction=LEFT, run_time: float = 0.55):
        """Clean lateral push-pull cut between center-stage story acts."""
        if at is not None:
            self.sync_to(max(self._t, float(at) - run_time * 0.45))
        anims = []
        if outgoing is not None:
            self._clear_all_updaters(outgoing)
            anims.append(FadeOut(outgoing, shift=direction * 1.4, scale=0.94, rate_func=rate_functions.ease_in_cubic))
        if incoming is not None:
            in_static = incoming.get("static") if isinstance(incoming, dict) else incoming
            in_dyn = incoming.get("dynamic") if isinstance(incoming, dict) else None
            if in_static is not None:
                anims.append(FadeIn(in_static, shift=direction * 1.4, scale=0.94, rate_func=spring_out))
            if in_dyn is not None:
                anims.append(FadeIn(in_dyn, rate_func=gentle_spring))
        if anims:
            self.go(*anims, run_time=run_time)
        if outgoing is not None:
            self.remove(outgoing, *list(getattr(outgoing, "submobjects", [])))


class AutoDialogueScene(PortraitDialogueScene):
    """Default zero-config portrait dialogue scene when no bespoke Manim illustrations are authored yet.

    Automatically detects Route B Hybrid mode (`VAGENT_DIALOGUE_MODE` / `VAGENT_DIALOGUE_SPLIT_SHOT`
    or `storyboard.json`'s `hybrid_split_shot`): when active, renders Part 2 starting at local `t=0`
    with `time_offset=split_t` so the top dual-speaker voice bar stays locked to the full episode audio.
    """

    EPISODE_DIR: Path = Path(".")
    LANG: str = "zh"

    def _resolve_split_shot_id(self, tl: dict[str, Any]) -> int | None:
        env_mode = os.environ.get("VAGENT_DIALOGUE_MODE", "").strip().lower()
        if env_mode == "manim":
            return None
        env_split = os.environ.get("VAGENT_DIALOGUE_SPLIT_SHOT", "").strip()
        if env_split:
            try:
                return int(env_split)
            except ValueError:
                pass
        if tl.get("hybrid_split_shot") is not None:
            return int(tl["hybrid_split_shot"])
        sb_path = self.EPISODE_DIR / "storyboard.json"
        if sb_path.is_file():
            try:
                sb = json.loads(sb_path.read_text(encoding="utf-8"))
                spec = sb.get("storybook_3d")
                if isinstance(spec, dict) and spec.get("enabled", True) is False:
                    return None
                val = sb.get("hybrid_split_shot")
                if val is None and isinstance(spec, dict):
                    val = spec.get("split_shot")
                if val is not None:
                    return int(val)
            except Exception:
                pass
        return None

    def construct(self):
        tl = load_dialogue_timeline(self.EPISODE_DIR, self.LANG)
        cast = tl.get("cast") or {}
        all_shots = tl.get("shots") or []
        total_dur = float(tl.get("duration", 10.0))

        split_id = self._resolve_split_shot_id(tl)
        time_offset = 0.0
        shots = all_shots
        if split_id is not None:
            split_shot = next((s for s in all_shots if int(s.get("id", -1)) == split_id), None)
            if split_shot is not None:
                time_offset = max(0.0, float(split_shot.get("start", 0.0)))
                part2 = [s for s in all_shots if int(s.get("id", -1)) >= split_id]
                if part2:
                    shots = part2

        local_dur = max(1.0, total_dur - time_offset)
        self.setup_dialogue_stage(
            tl,
            lang=self.LANG,
            theme="night",
            show_voice_bar=True,
            show_stars=True,
            time_offset=time_offset,
        )

        # Group consecutive shots by act into clean visual storytelling rings
        acts: list[tuple[str, list[dict[str, Any]]]] = []
        for s in shots:
            act_name = str(s.get("act") or "Story")
            if not acts or acts[-1][0] != act_name:
                acts.append((act_name, [s]))
            else:
                acts[-1][1].append(s)

        prev_grp = None
        for idx, (act_name, act_shots) in enumerate(acts):
            t0_local = max(0.0, float(act_shots[0].get("start", 0.0)) - time_offset)
            spk = str(act_shots[0].get("speaker", "mom"))
            col = str((cast.get(spk) or {}).get("color", C_GOLD))
            hdr = pill(act_name, size=20, color=col, fill=C_CARD, stroke=col, max_w=6.2).move_to([0.0, 4.65, 0])
            ring1 = Circle(radius=2.15, stroke_color=col, stroke_width=2.6, stroke_opacity=0.65).move_to([0.0, 1.10, 0])
            ring2 = Circle(radius=1.45, stroke_color=C_MINT if idx % 2 else C_GOLD, stroke_width=2.0, stroke_opacity=0.55).move_to([0.0, 1.10, 0])
            clock_mob, clk = _make_clock()

            def _make_dyn(c_ref=clk, accent=col):
                def _draw() -> VGroup:
                    t = c_ref["t"]
                    g = VGroup()
                    for k in range(6):
                        ang = t * 0.55 + k * math.tau / 6.0
                        px = 2.15 * math.cos(ang)
                        py = 1.10 + 2.15 * math.sin(ang)
                        g.add(Dot(radius=0.08, color=accent, fill_opacity=0.85).move_to([px, py, 0]))
                    r_pulse = 0.65 + 0.22 * math.sin(t * 2.4)
                    g.add(Circle(radius=r_pulse, fill_color=accent, fill_opacity=0.14, stroke_color=accent, stroke_width=2.2).move_to([0.0, 1.10, 0]))
                    return g
                return always_redraw(_draw)

            static_grp = VGroup(hdr, ring1, ring2)
            dyn_grp = VGroup(clock_mob, _make_dyn())
            act_obj = {"static": static_grp, "dynamic": dyn_grp, "all": VGroup(static_grp, dyn_grp)}
            self.transition_act(prev_grp, act_obj, at=max(0.15, t0_local), direction=LEFT, run_time=0.55)
            prev_grp = act_obj["all"]

        self.sync_to(max(self._t + 0.2, local_dur - 0.5))
        if prev_grp is not None:
            self._clear_all_updaters(prev_grp)
            self.go(FadeOut(prev_grp), run_time=0.45)
        self.sync_to(local_dur)
