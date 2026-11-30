"""The robot walking in side view: a cut-out puppet from a side parts sheet, with its own walk cycle.

Differences from puppet.py (the first try):
- parts are drawn the way the character sheet looks on black: outlines solid, the dark inside of each plate
  partly see-through, so the robot reads as white glowing lines, not as dark solid shapes; the far arm and leg
  are the same lines, a little dimmer;
- the arm length is set in code: with the arms hanging, the fingertips end at the middle of the thigh (the
  parts are stretched or shortened along their length only, never made thinner);
- the walk is eight key poses (contact, down, passing, up, then the same with the legs swapped), blended with
  smooth steps.  The lowest foot is put on the ground every frame, so the body rises at "passing" and dips at
  "down" by itself, and the ground scrolls exactly as fast as the planted foot moves back: the feet don't slide.

Side parts sheet: top row head, torso; bottom row upper arm, forearm, hand, thigh, shin, foot (all facing right,
limbs vertical with the end nearer the body on top) — tests/robot-puppet/prompts/04_侧面零件图.txt.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import cairo
import numpy as np
from PIL import Image
from scipy import ndimage

from .puppet import ICE, _cap, _surface

SIDE = ["head", "torso", "upper", "fore", "hand", "thigh", "shin", "foot"]
KEYS = ("lean", "head", "ua_f", "la_f", "ua_b", "la_b", "th_f", "sh_f", "th_b", "sh_b", "ft_f", "ft_b")


@dataclass
class Part:
    surf: cairo.ImageSurface
    dim: cairo.ImageSurface
    top: tuple
    bottom: tuple
    w: int
    h: int
    sole: tuple = ()               # (heel, toe) points of the sole, foot part only

    @property
    def length(self):
        return math.dist(self.top, self.bottom)


def cutout(rgb: np.ndarray, label_mask: np.ndarray | None = None, inside=0.62):
    """Alpha for a drawing on black: 1 on the bright lines and their glow, `inside` on the dark inside of the
    filled silhouette (a little of the world shows through, like the character sheet on black), 0 outside."""
    lum = rgb.max(2)
    solid = ndimage.binary_fill_holes(ndimage.binary_closing(lum > 22, iterations=4))
    if label_mask is not None:
        solid &= label_mask
    line = np.clip(lum / 140.0, 0, 1)
    soft = ndimage.gaussian_filter(solid.astype(np.float32), 1.0)
    near = ndimage.binary_dilation(solid, iterations=10) if label_mask is None else label_mask
    return np.maximum(soft * (inside + (1 - inside) * line), line * near).clip(0, 1)


def load_side_parts(sheet: Path) -> dict[str, Part]:
    a = np.asarray(Image.open(sheet).convert("RGB")).astype(np.float32)
    lum = a.max(2)
    solid = ndimage.binary_fill_holes(ndimage.binary_closing(lum > 22, iterations=4))
    lab, _ = ndimage.label(ndimage.binary_dilation(solid, iterations=6))
    boxes = [(sl, i) for i, sl in enumerate(ndimage.find_objects(lab), 1)
             if (sl[0].stop - sl[0].start) * (sl[1].stop - sl[1].start) > 2000]
    if len(boxes) != len(SIDE):
        raise ValueError(f"side parts sheet: found {len(boxes)} parts, expected {len(SIDE)}")
    mid = a.shape[0] / 2
    rows = [sorted([b for b in boxes if (b[0][0].start + b[0][0].stop) / 2 < mid], key=lambda b: b[0][1].start),
            sorted([b for b in boxes if (b[0][0].start + b[0][0].stop) / 2 >= mid], key=lambda b: b[0][1].start)]
    parts = {}
    for name, (sl, i) in zip(SIDE, rows[0] + rows[1]):
        pad = 10
        y0, y1 = max(0, sl[0].start - pad), min(a.shape[0], sl[0].stop + pad)
        x0, x1 = max(0, sl[1].start - pad), min(a.shape[1], sl[1].stop + pad)
        mine = lab[y0:y1, x0:x1] == i
        m = (solid & (lab == i))[y0:y1, x0:x1]
        rgb = a[y0:y1, x0:x1]
        alpha = cutout(rgb, mine)
        sole = ()
        if name == "foot":
            ys, xs = np.where(m)
            low = ys >= ys.max() - 6
            sole = ((float(xs[low].min()), float(ys.max())), (float(xs[low].max()), float(ys.max())))
        parts[name] = Part(_surface(rgb, alpha), _surface(rgb * 0.62, alpha * 0.85), _cap(m, True), _cap(m, False),
                           x1 - x0, y1 - y0, sole)
    return parts


# ---------- the walk ----------
def _key(lean, ua_f, la_f, ua_b, la_b, th_f, sh_f, th_b, sh_b, ft_f, ft_b):
    return dict(lean=lean, head=0, ua_f=ua_f, la_f=la_f, ua_b=ua_b, la_b=la_b,
                th_f=th_f, sh_f=sh_f, th_b=th_b, sh_b=sh_b, ft_f=ft_f, ft_b=ft_b)


# Angles in degrees from straight down, positive = forward (the way the robot faces); ft = foot tip (positive =
# heel up, toe down).  "f" is the near limb.  Arms swing against the leg on the same side.
HALF = [
    _key(4, -16, -8, 16, 28, 22, 19, -18, -29, -8, 20),     # 1 contact: near heel down in front, far toe behind
    _key(5, -10, -2, 10, 20, 16, 2, -16, -46, 0, 34),       # 2 down: near foot flat, knee bent, far heel up
    _key(4, 0, 6, 0, 10, 0, -4, 20, -46, 0, 18),            # 3 passing: far leg lifted, knee bent, swinging by
    _key(4, 10, 20, -10, -2, -11, -13, 27, 10, 14, -4),     # 4 up: far leg reaching forward, near on its toes
]


def _swap(k):
    s = dict(k)
    for a, b in (("ua_f", "ua_b"), ("la_f", "la_b"), ("th_f", "th_b"), ("sh_f", "sh_b"), ("ft_f", "ft_b")):
        s[a], s[b] = k[b], k[a]
    return s


CYCLE = HALF + [_swap(k) for k in HALF]
STAND = _key(2, 2, 6, -2, 2, 2, 0, -2, -2, 0, 0)
PERIOD = 1.15          # seconds per full cycle (two steps)


def blend(a: dict, b: dict, k: float) -> dict:
    out = {key: a[key] + (b[key] - a[key]) * k for key in KEYS}
    ja, jb = float(a.get("jump", 0.0)), float(b.get("jump", 0.0))
    if ja != 0.0 or jb != 0.0:
        out["jump"] = ja + (jb - ja) * k
    if b.get("flip") if k >= 0.5 else a.get("flip"):
        out["flip"] = True
    return out


def _ease_back_out(k: float, overshoot: float = 0.14) -> float:
    """Smooth cubic ease-out with subtle Disney spring overshoot (returns 0 at 0, 1 at 1)."""
    k = max(0.0, min(1.0, float(k)))
    # Smoothstep base + damped overshoot hump peaking near k=0.72 and vanishing cleanly at 0 and 1
    base = k * k * (3.0 - 2.0 * k)
    bump = overshoot * math.sin(math.pi * (k ** 1.35)) * (k ** 1.2)
    return base + bump


_CORE_KEYS = ("lean", "th_f", "sh_f", "th_b", "sh_b", "ft_f", "ft_b")
_UPPER_KEYS = ("ua_f", "ua_b")
_FOLLOW_KEYS = ("la_f", "la_b", "head")


def blend_elastic(a: dict, b: dict, k: float, *, overshoot: float = 0.14) -> dict:
    """Disney 12-principles transition: core leads, upper arms follow, forearms & head lag + spring settle."""
    k = max(0.0, min(1.0, float(k)))
    if k <= 0.0:
        return dict(a)
    if k >= 1.0:
        return dict(b)
    kc = _ease_back_out(min(1.0, k * 1.16), overshoot=overshoot * 0.55)
    ku = _ease_back_out(k, overshoot=overshoot)
    kf = _ease_back_out(max(0.0, (k - 0.12) / 0.88), overshoot=overshoot * 1.25)
    out = {}
    for key in _CORE_KEYS:
        out[key] = a[key] + (b[key] - a[key]) * kc
    for key in _UPPER_KEYS:
        out[key] = a[key] + (b[key] - a[key]) * ku
    for key in _FOLLOW_KEYS:
        out[key] = a[key] + (b[key] - a[key]) * kf
    ja, jb = float(a.get("jump", 0.0)), float(b.get("jump", 0.0))
    if ja != 0.0 or jb != 0.0:
        out["jump"] = max(0.0, ja + (jb - ja) * (k * k * (3.0 - 2.0 * k)))
    if b.get("flip") if k >= 0.5 else a.get("flip"):
        out["flip"] = True
    return out


def with_idle_life(q: dict, t: float, *, weight: float = 1.0) -> dict:
    """Add subtle physiological breathing and elastic micro-sway so the robot never looks frozen."""
    if weight <= 0.0:
        return q
    out = dict(q)
    breath = math.sin(t * 1.95)
    sway = math.sin(t * 1.15 + 0.8)
    out["lean"] = out["lean"] + 0.85 * breath * weight
    out["head"] = out["head"] + (1.35 * sway - 0.55 * breath) * weight
    out["ua_f"] = out["ua_f"] + 1.4 * breath * weight
    out["la_f"] = out["la_f"] + 2.1 * math.sin(t * 1.95 - 0.55) * weight
    out["ua_b"] = out["ua_b"] - 1.1 * breath * weight
    out["la_b"] = out["la_b"] - 1.6 * math.sin(t * 1.95 - 0.55) * weight
    # Gentle knee buoyancy when standing on ground (never bends straight legs stiffly)
    knee = 1.3 * (0.5 + 0.5 * breath) * weight
    out["th_f"] = out["th_f"] + knee
    out["sh_f"] = out["sh_f"] - 2.2 * knee
    out["th_b"] = out["th_b"] + knee * 0.7
    out["sh_b"] = out["sh_b"] - 1.6 * knee
    return out


def walk_pose(t: float) -> dict:
    f = (t / PERIOD % 1.0) * len(CYCLE)
    i = int(f)
    k = f - i
    k = k * k * (3 - 2 * k)
    return blend(CYCLE[i], CYCLE[(i + 1) % len(CYCLE)], k)


class Walker:
    def __init__(self, parts: dict[str, Part], finger_at=0.5):
        self.p = parts
        P = parts
        self.thigh, self.shin = P["thigh"].length, P["shin"].length
        self.torso = P["torso"].length
        self.foot_h = P["foot"].h - P["foot"].top[1] - 10
        self.head_len = P["head"].length
        # arms: shoulder sits 12% below the top of the torso; fingertips at `finger_at` of the thigh, arms hanging
        shoulder_drop = self.torso * 0.88
        reach = shoulder_drop + self.thigh * finger_at
        natural = P["upper"].length + P["fore"].length + P["hand"].length
        self.arm_k = reach / natural
        self.upper, self.fore = P["upper"].length * self.arm_k, P["fore"].length * self.arm_k
        self.hand = P["hand"].length * self.arm_k
        self.stand_h = self.thigh + self.shin + self.foot_h + self.torso + P["head"].h * 0.97

    def solve(self, q):
        lean = math.radians(q["lean"])
        up = (math.sin(lean), -math.cos(lean))
        neck = (self.torso * up[0], self.torso * up[1])
        sh = (neck[0] - up[0] * self.torso * 0.12, neck[1] - up[1] * self.torso * 0.12)

        def chain(o, segs):
            pts = [o]
            x, y = o
            for length, ang in segs:
                r = math.radians(ang)
                x += length * math.sin(r)
                y += length * math.cos(r)
                pts.append((x, y))
            return pts
        arm = lambda s: chain(sh, [(self.upper, q["ua_" + s]), (self.fore, q["la_" + s])])
        leg = lambda s: chain((0.0, 0.0), [(self.thigh, q["th_" + s]), (self.shin, q["sh_" + s])])
        legs = {s: leg(s) for s in "fb"}
        # the lowest point of each foot: its heel or toe, with the foot turned by ft about the ankle
        foot = self.p["foot"]
        ax, ay = foot.top

        def low(side):
            r = math.radians(q["ft_" + side])
            ankle = legs[side][-1]
            return max(ankle[1] + (px - ax) * math.sin(r) + (py - ay) * math.cos(r) for px, py in foot.sole)
        sole = {s: low(s) for s in "fb"}
        ground = max(sole.values())
        jump_px = max(0.0, float(q.get("jump", 0.0))) * self.stand_h
        move = lambda p: (p[0], p[1] - ground - jump_px)
        return {"neck": move(neck), "hip": move((0.0, 0.0)), "sh": move(sh), "q": q,
                "arm_f": [move(p) for p in arm("f")], "arm_b": [move(p) for p in arm("b")],
                "leg_f": [move(p) for p in legs["f"]], "leg_b": [move(p) for p in legs["b"]],
                "support": "f" if sole["f"] >= sole["b"] else "b"}

    def _place(self, cr, part, a, b, width_k, dim=False, alpha=1.0):
        """Part from a to b: stretched along its length to fit, scaled across by width_k."""
        ang = math.atan2(b[0] - a[0], b[1] - a[1])
        along = math.dist(a, b) / part.length
        cr.save()
        cr.translate(*a)
        cr.rotate(-ang)
        cr.scale(width_k, along)
        cr.translate(-part.top[0], -part.top[1])
        cr.set_source_surface(part.dim if dim else part.surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint_with_alpha(alpha)
        cr.restore()

    def _hang(self, cr, part, at, ang, k, dim=False, alpha=1.0):
        cr.save()
        cr.translate(*at)
        cr.rotate(-math.radians(ang))
        cr.scale(k, k)
        cr.translate(-part.top[0], -part.top[1])
        cr.set_source_surface(part.dim if dim else part.surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint_with_alpha(alpha)
        cr.restore()

    def _joint(self, cr, c, r, dim=False, alpha=1.0):
        x, y = c
        d = 0.6 if dim else 1.0
        g = cairo.RadialGradient(x, y, 0, x, y, r * 1.5)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.9 * d * alpha)
        g.add_color_stop_rgba(0.3, *ICE, 0.85 * d * alpha)
        g.add_color_stop_rgba(0.65, *ICE, 0.25 * d * alpha)
        g.add_color_stop_rgba(1, *ICE, 0)
        cr.set_source(g)
        cr.arc(x, y, r * 1.5, 0, 2 * math.pi)
        cr.fill()
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.set_line_width(r * 0.18)
        cr.set_source_rgba(0.9, 0.95, 1.0, 0.75 * d * alpha)
        cr.stroke()

    def scale_for(self, height):
        return height / self.stand_h

    def _draw_visor_eye(self, cr, neck, top, hd: float, s: float, alpha: float,
                        t: float, expression: str) -> None:
        """Luminous WALL-E/Eve style visor eye with natural deterministic blinking and mood expressions."""
        if alpha <= 0.02:
            return
        hlen = self.head_len * s
        # Forward vector (facing right) and up vector along the head's tilt
        up_x, up_y = math.sin(hd), -math.cos(hd)
        fwd_x, fwd_y = math.cos(hd), math.sin(hd)
        # Eye sits neatly inside the front dark visor slit of the side-profile head
        ex = neck[0] + up_x * (hlen * 0.56) + fwd_x * (hlen * 0.34)
        ey = neck[1] + up_y * (hlen * 0.56) + fwd_y * (hlen * 0.34)

        # Deterministic natural blink every 4.1s (140ms crisp blink)
        bp = t % 4.1
        if bp < 0.07:
            open_k = 1.0 - (bp / 0.07)
        elif bp < 0.14:
            open_k = (bp - 0.07) / 0.07
        else:
            open_k = 1.0
        open_k = max(0.08, open_k * open_k * (3.0 - 2.0 * open_k))

        if expression == "warm":
            col = (0.48, 0.98, 0.86)
        elif expression == "tension":
            col = (1.0, 0.80, 0.48)
        elif expression == "think":
            col = (0.62, 0.92, 1.0)
        else:
            col = (0.58, 0.95, 1.0)

        # Soft visor eye bloom halo
        halo_r = hlen * 0.19
        rg = cairo.RadialGradient(ex, ey, 0, ex, ey, halo_r)
        rg.add_color_stop_rgba(0.0, *col, 0.42 * alpha)
        rg.add_color_stop_rgba(0.45, *col, 0.14 * alpha)
        rg.add_color_stop_rgba(1.0, *col, 0.0)
        cr.set_source(rg)
        cr.arc(ex, ey, halo_r, 0, 2 * math.pi)
        cr.fill()

        cr.save()
        cr.translate(ex, ey)
        cr.rotate(hd)
        rx = hlen * 0.056
        ry = hlen * 0.078 * open_k
        if expression == "warm" and open_k > 0.45:
            # Happy upward crescent arc eye
            cr.set_line_width(max(1.5, hlen * 0.030))
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.set_source_rgba(*col, 0.95 * alpha)
            cr.arc(0, hlen * 0.02, hlen * 0.068, math.pi * 1.15, math.pi * 1.85)
            cr.stroke()
            cr.set_line_width(max(0.9, hlen * 0.015))
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.85 * alpha)
            cr.arc(0, hlen * 0.02, hlen * 0.068, math.pi * 1.22, math.pi * 1.78)
            cr.stroke()
        elif expression == "tension":
            # Focused narrow slit eye
            cr.scale(1.25, max(0.28, 0.45 * open_k))
            cr.arc(0, 0, rx, 0, 2 * math.pi)
            cr.set_source_rgba(*col, 0.95 * alpha)
            cr.fill()
            cr.arc(0, 0, rx * 0.55, 0, 2 * math.pi)
            cr.set_source_rgba(1.0, 0.98, 0.92, 0.9 * alpha)
            cr.fill()
        else:
            # Luminous oval eye (slightly narrowed when thinking)
            scale_y = 0.72 if expression == "think" else 1.0
            cr.scale(1.0, max(0.16, (ry / max(1e-6, rx)) * scale_y))
            cr.arc(0, 0, rx, 0, 2 * math.pi)
            cr.set_source_rgba(*col, 0.95 * alpha)
            cr.fill()
            cr.arc(-rx * 0.12, -rx * 0.15, rx * 0.52, 0, 2 * math.pi)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.92 * alpha)
            cr.fill()
        cr.restore()

        # Subtle pulsing thought micro-dots ahead of the brow during think/reflect poses
        if expression == "think":
            for k in range(2):
                pulse = 0.45 + 0.55 * math.sin(t * 3.4 - k * 1.1)
                dx = ex + fwd_x * (hlen * (0.28 + k * 0.15)) + up_x * (hlen * (0.24 + k * 0.12))
                dy = ey + fwd_y * (hlen * (0.28 + k * 0.15)) + up_y * (hlen * (0.24 + k * 0.12))
                dr = hlen * (0.022 + k * 0.008)
                cr.arc(dx, dy, dr, 0, 2 * math.pi)
                cr.set_source_rgba(0.82, 0.94, 1.0, 0.55 * pulse * alpha)
                cr.fill()

    def _draw_rim_glow(self, cr, top, sh, s: float, alpha: float,
                       rim_rgb: tuple[float, float, float] | None) -> None:
        """Soft top-down moonlight / sky-stage rim aura integrating the robot into the night world."""
        if alpha <= 0.02:
            return
        r, g, b = rim_rgb if rim_rgb is not None else (0.66, 0.86, 1.0)
        rad = self.head_len * s * 1.35
        cx = top[0] * 0.68 + sh[0] * 0.32
        cy = top[1] * 0.72 + sh[1] * 0.28
        rg = cairo.RadialGradient(cx, cy, rad * 0.12, cx, cy, rad)
        rg.add_color_stop_rgba(0.0, r, g, b, 0.16 * alpha)
        rg.add_color_stop_rgba(0.5, r, g, b, 0.06 * alpha)
        rg.add_color_stop_rgba(1.0, r, g, b, 0.0)
        cr.set_source(rg)
        cr.arc(cx, cy, rad, 0, 2 * math.pi)
        cr.fill()

    def draw(self, cr, x, ground, q, height, alpha=1.0, *, t: float = 0.0,
             expression: str = "calm", rim_rgb: tuple[float, float, float] | None = None,
             show_eye: bool = True):
        s = self.scale_for(height)
        j = self.solve(q)
        to = lambda p: (x + p[0] * s, ground + p[1] * s)
        P = self.p
        rj = P["upper"].w * s * 0.17

        def arm(side, dim):
            a, b, c = [to(p) for p in j["arm_" + side]]
            self._place(cr, P["upper"], a, b, s, dim, alpha)
            self._place(cr, P["fore"], b, c, s, dim, alpha)
            d = (c[0] - b[0], c[1] - b[1])
            n = math.hypot(*d) or 1
            end = (c[0] + d[0] / n * self.hand * s, c[1] + d[1] / n * self.hand * s)
            self._place(cr, P["hand"], c, end, s, dim, alpha)
            for p, k in ((a, 1.1), (b, 0.9), (c, 0.8)):
                self._joint(cr, p, rj * k, dim, alpha)

        def leg(side, dim):
            a, b, c = [to(p) for p in j["leg_" + side]]
            self._place(cr, P["thigh"], a, b, s, dim, alpha)
            self._place(cr, P["shin"], b, c, s, dim, alpha)
            self._hang(cr, P["foot"], c, -q["ft_" + side], s, dim, alpha)   # positive ft: toe down
            for p, k in ((a, 1.1), (b, 1.0), (c, 0.85)):
                self._joint(cr, p, rj * k, dim, alpha)

        neck, hip, sh = to(j["neck"]), to(j["hip"]), to(j["sh"])
        hd = math.radians(q["lean"] + q.get("head", 0))
        top = (neck[0] + math.sin(hd) * self.head_len * s, neck[1] - math.cos(hd) * self.head_len * s)
        if show_eye:
            self._draw_rim_glow(cr, top, sh, s, alpha, rim_rgb)
        arm("b", True)
        leg("b", True)
        self._place(cr, P["torso"], neck, hip, s, False, alpha)
        self._place(cr, P["head"], top, neck, s, False, alpha)
        if show_eye:
            self._draw_visor_eye(cr, neck, top, hd, s, alpha, t, expression)
        leg("f", False)
        arm("f", False)
        return {k: (to(v) if isinstance(v, tuple) else [to(p) for p in v] if isinstance(v, list) else v)
                for k, v in j.items()}
