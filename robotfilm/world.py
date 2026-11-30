"""The robot's world: a night landscape in the robot's own style — dark blue-black silhouettes with thin white
outlines (no green, no grain), a dark ground in perspective with faint receding lines and a soft sheen, stars, the
moon, and the street lamps of story/scenery.py.

Everything scrolls with `travel` (px the camera has moved): far ridge, near ridge with pines, ground lines and
lamps at different speeds, so walking reads as moving through the place.  The horizon (the robot's ground line)
is at HORIZON of the frame height.
"""
from __future__ import annotations

import math
import random
from contextlib import contextmanager
from types import SimpleNamespace

import cairo

from story.scenery import Scenery

HORIZON = 0.68
LAMP_POOL = (0.98, 0.9, 0.72)       # warm lamp light on the ground
FIREFLY = (1.0, 0.95, 0.6)


WIDE = (1.0, 0.0, 0.0)              # the camera at rest: screen = a + z * point with z 1, a 0


def layer_camera(cam, depth):
    """The camera as seen by a layer at `depth` (1 = where the robot stands, toward 0 = far away): it zooms only
    `depth` of the way, about the same point, so the point the camera pushes in on stays put in every layer."""
    z, ax, ay = cam
    if depth >= 1:
        return cam
    if abs(1 - z) < 1e-9:
        return (1.0, ax * depth, ay * depth)
    fx, fy = ax / (1 - z), ay / (1 - z)
    zd = 1 + (z - 1) * depth
    return (zd, fx * (1 - zd), fy * (1 - zd))


@contextmanager
def _through(cr, cam, depth):
    z, ax, ay = layer_camera(cam, depth)
    cr.save()
    cr.translate(ax, ay)
    cr.scale(z, z)
    try:
        yield
    finally:
        cr.restore()


def soft_ellipse(cr, cx, cy, rx, ry, rgb, a):
    """A flat, soft-edged ellipse of colour fading out from its centre (shadows, pools of light, glows)."""
    if a <= 0 or rx <= 0 or ry <= 0:
        return
    cr.save()
    cr.translate(cx, cy)
    cr.scale(1, ry / rx)
    g = cairo.RadialGradient(0, 0, 0, 0, 0, rx)
    g.add_color_stop_rgba(0, *rgb, a)
    g.add_color_stop_rgba(0.5, *rgb, a * 0.5)
    g.add_color_stop_rgba(1, *rgb, 0)
    cr.set_source(g)
    cr.arc(0, 0, rx, 0, 2 * math.pi)
    cr.fill()
    cr.restore()
# palettes: "night" is the original blue-black world; "color" is the user's favourite city night in colour.
PALETTES = {
    "night": dict(sky_top=(0.027, 0.039, 0.075), sky_mid=None, sky_low=(0.055, 0.075, 0.13),
                  stars=[(1, 1, 1)], moon=(0.93, 0.95, 1.0), moon_glow=(0.85, 0.9, 1.0),
                  far=(0.045, 0.06, 0.105), near=(0.025, 0.035, 0.065), pine=None,
                  far_line=(1, 1, 1), near_line=(1, 1, 1), pine_line=(1, 1, 1),
                  ground_top=(0.04, 0.055, 0.09), ground_low=(0.008, 0.012, 0.022), sheen=(0.6, 0.75, 1.0),
                  grid=(0.75, 0.88, 1.0)),
    # the user's favourite night (their photo of a city night sky): deep navy sky, a little lighter low down,
    # big soft clouds lit from below to a warm grey-white with blue-grey shading, only a few stars; green hills.
    # The robot stays white; the props are drawn in colour.
    "color": dict(sky_top=(0.06, 0.08, 0.19), sky_mid=(0.12, 0.15, 0.31), sky_low=(0.24, 0.27, 0.42),
                  stars=[(1, 1, 1), (1.0, 0.97, 0.88)], star_share=0.25,
                  moon=(1.0, 0.98, 0.92), moon_glow=(0.85, 0.88, 1.0),
                  clouds=dict(light=(0.88, 0.86, 0.88), shade=(0.36, 0.38, 0.48), cover=0.50, edge=0.16, seed=7),
                  far=(0.15, 0.17, 0.30), near=(0.05, 0.13, 0.11), pine=(0.07, 0.21, 0.14),
                  far_line=(0.70, 0.74, 0.90), near_line=(0.55, 0.82, 0.66), pine_line=(0.58, 0.86, 0.62),
                  lamp_pool=0.22, fireflies=26, ground_top=(0.07, 0.08, 0.10), ground_low=(0.015, 0.018, 0.03), sheen=(1.0, 0.82, 0.55),
                  grid=(0.80, 0.82, 0.90)),
    # dusk: warm twilight and sunset glow, violet-indigo sky down to coral amber, golden sheen on ground.
    "dusk": dict(sky_top=(0.10, 0.08, 0.22), sky_mid=(0.32, 0.18, 0.28), sky_low=(0.46, 0.28, 0.26),
                 stars=[(1.0, 0.95, 0.85), (1.0, 0.88, 0.75)], star_share=0.15,
                 moon=(1.0, 0.94, 0.86), moon_glow=(0.95, 0.82, 0.70),
                 clouds=dict(light=(0.92, 0.82, 0.78), shade=(0.42, 0.30, 0.38), cover=0.45, edge=0.16, seed=7),
                 far=(0.24, 0.16, 0.26), near=(0.14, 0.12, 0.16), pine=(0.18, 0.16, 0.18),
                 far_line=(0.82, 0.68, 0.65), near_line=(0.72, 0.60, 0.58), pine_line=(0.75, 0.62, 0.60),
                 lamp_pool=0.30, fireflies=35, ground_top=(0.10, 0.08, 0.10), ground_low=(0.025, 0.02, 0.03),
                 sheen=(1.0, 0.78, 0.45), grid=(0.85, 0.75, 0.75)),
}


def _cloud_layer(w: int, h: int, u: float, cc: dict) -> cairo.ImageSurface:
    """Clouds as a texture, seamless left to right: fractal noise (octaves of smooth random bumps, stretched
    sideways and slanted a little, like windswept clouds), cut by `cover` (more = more sky covered) with an `edge`
    band (smaller = crisper edges, fibrous where the noise is fine).  Thick parts are lit warm grey-white, thin parts
    blue-grey; the clouds thin out toward the top of the frame and toward the hills."""
    import numpy as np
    from scipy import ndimage
    rnd = np.random.default_rng(cc.get("seed", 7))
    sw, sh = w // 2, h // 2                                  # build at half size, scale up when painting
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    dens = np.zeros((sh, sw), np.float32)
    fine = np.zeros((sh, sw), np.float32)                    # the small octaves alone: texture inside the clouds
    amp, total, ftotal = 1.0, 0.0, 0.0
    for k, cells_x in enumerate((5, 11, 23, 47, 95, 190)):   # coarse shapes down to fine fibres
        cells_y = max(2, int(cells_x * sh / sw * 2.4))       # fewer cells across = stretched sideways
        grid = rnd.random((cells_y, cells_x)).astype(np.float32)
        gx = xx / sw * cells_x + (yy / sh) * cells_x * 0.08  # a slight slant
        gy = yy / sh * cells_y
        n = ndimage.map_coordinates(grid, [gy, gx], order=3, mode="grid-wrap")
        dens += amp * n
        total += amp
        if k >= 2:
            fine += amp * n
            ftotal += amp
        amp *= 0.55
    dens /= total
    fine = np.clip((fine / ftotal - 0.5) * 2.2 + 0.5, 0, 1)
    dens = (dens - dens.mean()) / (dens.std() * 3.2) + 0.5  # spread to about 0..1
    band = np.clip((yy / sh - 0.04) / 0.18, 0, 1) * np.clip((0.92 - yy / sh) / 0.30, 0, 1)
    dens = dens * (0.55 + 0.45 * band) - (1 - band) * 0.25
    lo = 1.0 - cc["cover"]
    alpha = np.clip((dens - lo) / cc["edge"], 0, 1)
    alpha = alpha * alpha * (3 - 2 * alpha)
    thick = np.clip((dens - lo) / 0.35, 0, 1)
    lit = np.clip(0.25 + 0.55 * thick + 0.45 * (fine - 0.5), 0, 1)[..., None]   # thick, bumpy parts catch the light
    rgb = np.array(cc["shade"], np.float32) * (1 - lit) + np.array(cc["light"], np.float32) * lit
    a = (alpha * cc.get("opacity", 0.8) * (0.45 + 0.55 * fine) * (0.6 + 0.4 * thick))[..., None]   # thin, see-through
    img = np.dstack([(rgb * a)[..., ::-1], a]) * 255         # premultiplied BGRA for cairo
    small = cairo.ImageSurface.create_for_data(np.ascontiguousarray(img.astype(np.uint8)), cairo.FORMAT_ARGB32,
                                               sw, sh)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    cr.scale(w / sw, h / sh)
    cr.set_source_surface(small, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.get_source().set_extend(cairo.EXTEND_PAD)
    cr.paint()
    return surf


class World:
    def __init__(self, W: int, H: int, seed: int = 19, palette: str = "night", minimal: bool = False):
        self.W, self.H = W, H
        self.c = PALETTES[palette]
        self.minimal = minimal
        self.u = min(W, H) / 1080
        self.horizon = H * HORIZON
        self.s = 1.9 * self.u if H > W else 1.5 * self.u          # same prop scale as the story world
        # In portrait mode, keep roadside streetlamp poles cleanly below the Manim sky stage bottom (y=985*u)
        self.roadside_s = (
            min(self.s, max(0.95 * self.u, (self.horizon - 1004 * self.u) / 260.0))
            if H > W
            else self.s
        )
        rnd = random.Random(seed)
        span = W * 3
        self.stars = [(rnd.uniform(0, span), rnd.uniform(0, self.horizon * 0.85), rnd.uniform(0.6, 1.8) * self.u,
                       rnd.uniform(0, 6.3)) for _ in range(260)]
        self.far = self._ridge(rnd, 0.20, 0.30, 0.09, 26)
        self.near = self._ridge(rnd, 0.06, 0.13, 0.30, 18)
        self.pines = [(rnd.uniform(0, 1), rnd.uniform(0.6, 1.3)) for _ in range(120)]
        self.clouds = _cloud_layer(W * 3, int(self.horizon), self.u, self.c["clouds"]) if self.c.get("clouds") else None
        self.props = Scenery(SimpleNamespace(W=W), seed)
        fr = random.Random(seed + 7)                # fireflies over the grass: (x, height above the horizon, phase)
        self.fireflies = [(fr.uniform(0, span), fr.uniform(20, 260) * self.u, fr.uniform(0, 6.3)) for _ in range(80)]

    def _ridge(self, rnd, lo, hi, speed, n):
        """A looping ridge line: n points over one repeat (3 frame widths), heights as fractions of the frame."""
        pts = [rnd.uniform(lo, hi) for _ in range(n)]
        return {"h": pts, "speed": speed}

    def _ridge_y(self, ridge, X):
        """Height of a ridge (px above the horizon) at world x X; smoothstep-interpolated, looping."""
        span, h = self.W * 3, ridge["h"]
        f = (X % span) / span * len(h)
        i = int(f)
        k = f - i
        k = k * k * (3.0 - 2.0 * k)
        return (h[i] * (1.0 - k) + h[(i + 1) % len(h)] * k) * self.H

    def moon_disc(self):
        return self.W * 0.72, self.horizon * 0.22, 34 * self.u

    def draw(
        self,
        cr,
        travel: float,
        t: float,
        cam=WIDE,
        mode: str = "default",
        mood_tint: tuple[float, float, float, float] | None = None,
    ) -> None:
        """The world through the camera `cam` (z, ax, ay): far layers follow its push-ins only a little (sky 0.1,
        far ridge 0.3, near ridge 0.55, fireflies 0.75), the ground and everything on it fully, as a real lens
        moving closer sees it -- the sky does not rush at you.

        ``mood_tint`` is an optional ``(r, g, b, alpha)`` emotional sky wash that gently tints the night sky
        and horizon glow (e.g. subtle crimson-violet for risk/tension, warm amber for consensus/clarity) while
        keeping stars, moon, clouds, hills, and foreground subjects razor-crisp.
        """
        W, H, hz, u = self.W, self.H, self.horizon, self.u
        c = self.c
        g = cairo.LinearGradient(0, 0, 0, hz)
        g.add_color_stop_rgb(0, *c["sky_top"])
        if c["sky_mid"]:                       # the dusk glow sits just above the far ridge, where it shows
            g.add_color_stop_rgb(0.30, *c["sky_mid"])
            g.add_color_stop_rgb(0.58, *c["sky_low"])
        g.add_color_stop_rgb(1, *c["sky_low"])
        cr.set_source(g)
        cr.rectangle(0, -H, W, 3 * H)          # beyond the frame too: a tilted camera never shows an edge
        cr.fill()
        if mood_tint is not None and len(mood_tint) == 4 and float(mood_tint[3]) > 0.002:
            mr, mg, mb, ma = (
                float(mood_tint[0]),
                float(mood_tint[1]),
                float(mood_tint[2]),
                max(0.0, min(0.35, float(mood_tint[3]))),
            )
            mg_grad = cairo.LinearGradient(0, 0, 0, hz * 1.08)
            mg_grad.add_color_stop_rgba(0.0, mr, mg, mb, ma * 0.42)
            mg_grad.add_color_stop_rgba(0.55, mr, mg, mb, ma * 0.85)
            mg_grad.add_color_stop_rgba(0.92, mr, mg, mb, ma * 1.12)
            mg_grad.add_color_stop_rgba(1.0, mr, mg, mb, 0.0)
            cr.set_source(mg_grad)
            cr.rectangle(0, -H, W, hz * 1.08 + H)
            cr.fill()
        with _through(cr, cam, 0.1):
            share = c.get("star_share", 1.0)
            for n, (x, y, r, ph) in enumerate(self.stars if not self.minimal else self.stars[:36]):
                sx = (x - travel * 0.03) % (W * 3)
                if sx < W and (n % 100) < share * 100:
                    tw = 0.5 + 0.5 * math.sin(t * 1.7 + ph)
                    a = 0.35 + 0.35 * tw
                    a *= 1 - 0.7 * min(1.0, max(0.0, y / hz - 0.3) / 0.3) if c["sky_mid"] else 1   # fainter in the dusk glow
                    star_rgb = c["stars"][n % len(c["stars"])]
                    cr.arc(sx, y, r, 0, 2 * math.pi)
                    cr.set_source_rgba(*star_rgb, a)
                    cr.fill()
                    # Subtle 4-point sparkle on a few bright upper-sky stars (strictly above Manim sky stage)
                    if not self.minimal and y < hz * 0.27 and r >= 1.25 * u and (n % 4 == 0):
                        arm = r * (3.0 + 1.5 * tw)
                        cr.set_source_rgba(*star_rgb, a * 0.58)
                        cr.set_line_width(0.95 * u)
                        cr.move_to(sx - arm, y)
                        cr.line_to(sx + arm, y)
                        cr.move_to(sx, y - arm)
                        cr.line_to(sx, y + arm)
                        cr.stroke()
            if not self.minimal:
                mx, my, radius = self.moon_disc()
                mg = c["moon_glow"]
                halo_r = radius * 3.85
                rg = cairo.RadialGradient(mx, my, radius * 0.85, mx, my, halo_r)
                rg.add_color_stop_rgba(0.00, *mg, 0.24)
                rg.add_color_stop_rgba(0.24, *mg, 0.14)
                rg.add_color_stop_rgba(0.55, *mg, 0.055)
                rg.add_color_stop_rgba(0.82, *mg, 0.015)
                rg.add_color_stop_rgba(1.00, *mg, 0.0)
                cr.set_source(rg)
                cr.arc(mx, my, halo_r, 0, 2 * math.pi)
                cr.fill()
                cr.arc(mx, my, radius, 0, 2 * math.pi)
                cr.set_source_rgba(*c["moon"], 0.95)
                cr.fill()
            if self.clouds is not None and not self.minimal:
                self._clouds(cr, travel, t, c["clouds"])
            self._story_state(cr, mode, t)
        if not self.minimal:
            with _through(cr, cam, 0.3):
                self._layer(cr, self.far, travel, c["far"], c["far_line"], 0.18, pines=False)
            with _through(cr, cam, 0.42):
                self._valley_mist(cr, mood_tint)
            with _through(cr, cam, 0.55):
                self._layer(cr, self.near, travel, c["near"], c["near_line"], 0.32, pines=True)
        if c.get("fireflies") and not self.minimal:
            with _through(cr, cam, 0.75):
                self._fireflies(cr, travel, t, c["fireflies"])
        with _through(cr, cam, 1.0):
            self._ground(cr, travel, mood_tint=mood_tint)
            if c.get("lamp_pool"):
                self._lamp_pools(cr, travel, c["lamp_pool"])
            if not self.minimal:
                st = SimpleNamespace(W=W, horizon=hz, s=self.roadside_s, cam=SimpleNamespace(travel=travel))
                self.props.roadside(cr, st, t, 1.0)

    def _story_state(self, cr, mode: str, t: float) -> None:
        """A restrained semantic layer behind the hills, changing the place with the narration."""
        if mode == "chat":
            self._bubble(cr, self.W * 0.20, self.H * 0.25, self.W * 0.24, self.H * 0.11, 0.0)
            self._bubble(cr, self.W * 0.58, self.H * 0.34, self.W * 0.27, self.H * 0.12, 1.0)
        elif mode == "workshop":
            cx, cy = self.W * 0.50, self.H * 0.30
            for k in range(4, 0, -1):
                cr.arc(cx, cy, (45 + k * 28) * self.u, 0, 2 * math.pi)
                cr.set_source_rgba(1.0, 0.68, 0.30, 0.025)
                cr.fill()
            cr.set_source_rgba(0.95, 0.72, 0.32, 0.30)
            cr.set_line_width(3 * self.u)
            cr.move_to(self.W * 0.28, self.H * 0.40)
            cr.line_to(self.W * 0.72, self.H * 0.40)
            cr.stroke()
            for x in (0.34, 0.50, 0.66):
                cr.arc(self.W * x, self.H * 0.40, 8 * self.u, 0, 2 * math.pi)
                cr.fill()
        elif mode == "terminal":
            x, y, w, h = self.W * 0.57, self.H * 0.14, self.W * 0.30, self.H * 0.18
            cr.set_source_rgba(0.02, 0.04, 0.10, 0.64)
            cr.rectangle(x, y, w, h)
            cr.fill()
            cr.set_source_rgba(1.0, 0.48, 0.24, 0.72)
            cr.set_line_width(3 * self.u)
            cr.rectangle(x, y, w, h)
            cr.stroke()
            for k, frac in enumerate((0.68, 0.48, 0.76, 0.36)):
                yy = y + h * (0.24 + k * 0.16)
                cr.move_to(x + w * 0.10, yy)
                cr.line_to(x + w * (0.10 + frac * 0.78), yy)
                cr.stroke()
            if int(t * 3) % 2 == 0:
                cr.rectangle(x + w * 0.10, y + h * 0.82, 8 * self.u, 3 * self.u)
                cr.fill()
        elif mode == "create":
            cx, cy = self.W * 0.55, self.H * 0.27
            cr.set_source_rgba(1.0, 0.72, 0.30, 0.22)
            cr.set_line_width(3 * self.u)
            for k in range(8):
                a = t * 0.25 + k * math.tau / 8
                cr.move_to(cx + math.cos(a) * 48 * self.u, cy + math.sin(a) * 48 * self.u)
                cr.line_to(cx + math.cos(a) * 92 * self.u, cy + math.sin(a) * 92 * self.u)
                cr.stroke()
            cr.arc(cx, cy, 34 * self.u, 0, 2 * math.pi)
            cr.fill()

    def _bubble(self, cr, x, y, w, h, side):
        cr.set_source_rgba(0.70, 0.82, 1.0, 0.10)
        cr.rectangle(x, y, w, h)
        cr.fill()
        cr.set_source_rgba(0.70, 0.86, 1.0, 0.55)
        cr.set_line_width(3 * self.u)
        cr.rectangle(x, y, w, h)
        cr.stroke()
        for k, frac in enumerate((0.70, 0.46, 0.58)):
            yy = y + h * (0.28 + k * 0.22)
            cr.move_to(x + w * 0.12, yy)
            cr.line_to(x + w * (0.12 + frac * 0.78), yy)
            cr.stroke()

    def _fireflies(self, cr, travel, t, n):
        """A few warm points of light drifting and blinking over the grass, in front of the hills."""
        span, u = self.W * 3, self.u
        for k, (x, up, ph) in enumerate(self.fireflies[:n]):
            sx = (x - travel * 0.6 + 24 * u * math.sin(t * 0.5 + ph)) % span
            if sx > self.W + 20 * u:
                continue
            y = self.horizon - up + 12 * u * math.sin(t * 0.7 + ph * 2)
            a = (0.5 + 0.5 * math.sin(t * 1.8 + ph * 3)) ** 2
            soft_ellipse(cr, sx, y, 9 * u, 9 * u, FIREFLY, 0.45 * a)
            soft_ellipse(cr, sx, y, 2.2 * u, 2.2 * u, FIREFLY, 0.95 * a)

    def _lamp_pools(self, cr, travel, a):
        """A soft circle of lamp light on the ground under each street lamp's head (the colour night)."""
        for wx in self.props.lamps:
            for x in self.props._on_screen(wx, travel, self.W, 100):
                soft_ellipse(cr, x + 34 * self.roadside_s, self.horizon + 6 * self.u, 70 * self.s, 11 * self.s, LAMP_POOL, a)

    def _clouds(self, cr, travel, t, cc):
        """The cloud texture, drifting left and scrolling a little with the walk; it wraps every 3 frame widths."""
        span = self.W * 3
        off = (travel * 0.06 + t * 5 * self.u) % span
        for x in (-off, span - off):
            if x < self.W and x + span > 0:
                cr.set_source_surface(self.clouds, x, 0)
                cr.paint()

    def _valley_mist(self, cr, mood_tint=None):
        """Soft layered atmospheric valley mist sitting between the far and near mountain ridges."""
        W, H, hz, u = self.W, self.H, self.horizon, self.u
        # Cool moonlit mist base (warmer in dusk palette), gently echoing active emotional sky mood_tint
        base_r, base_g, base_b = self.c["sky_low"]
        mr = min(1.0, base_r * 1.15 + 0.24)
        mg = min(1.0, base_g * 1.15 + 0.26)
        mb = min(1.0, base_b * 1.15 + 0.30)
        if mood_tint is not None and len(mood_tint) == 4 and float(mood_tint[3]) > 0.002:
            w = min(0.45, float(mood_tint[3]) * 2.2)
            mr = mr * (1.0 - w) + float(mood_tint[0]) * w
            mg = mg * (1.0 - w) + float(mood_tint[1]) * w
            mb = mb * (1.0 - w) + float(mood_tint[2]) * w
        top_y = hz - 0.26 * H
        bot_y = hz + 14 * u
        grad = cairo.LinearGradient(0, top_y, 0, bot_y)
        grad.add_color_stop_rgba(0.00, mr, mg, mb, 0.0)
        grad.add_color_stop_rgba(0.42, mr, mg, mb, 0.09)
        grad.add_color_stop_rgba(0.76, mr, mg, mb, 0.16)
        grad.add_color_stop_rgba(1.00, mr, mg, mb, 0.04)
        cr.set_source(grad)
        cr.rectangle(-W * 0.2, top_y, W * 1.4, bot_y - top_y)
        cr.fill()

    def _draw_pine(self, cr, x: float, y: float, h: float, fill, rim, line_a: float) -> None:
        """3-tier organic evergreen pine silhouette with subtle moonlit right-edge rim."""
        u = self.u
        # 3 layered bough tiers (crown, mid, base) with slight organic droop
        tiers = [
            (0.00, 0.38, 0.16),  # top spire
            (0.24, 0.68, 0.27),  # middle boughs
            (0.52, 0.96, 0.37),  # wide lower boughs
        ]
        cr.set_source_rgb(*fill)
        for top_f, bot_f, half_w in tiers:
            ty = y - h * (1.0 - top_f)
            by = y - h * (1.0 - bot_f)
            bw = h * half_w
            cr.move_to(x, ty)
            cr.line_to(x - bw, by)
            cr.line_to(x - bw * 0.28, by - h * 0.03)
            cr.line_to(x + bw * 0.28, by - h * 0.03)
            cr.line_to(x + bw, by)
            cr.close_path()
            cr.fill()
        # Subtle trunk anchor blending into the hill crest
        tw = max(1.6 * u, h * 0.055)
        cr.rectangle(x - tw * 0.5, y - h * 0.12, tw, h * 0.15 + 2.0)
        cr.fill()
        # Delicate right-side moonlit rim (moon sits at x = 0.72*W) instead of harsh full triangle outline
        cr.set_line_width(1.15 * u)
        cr.set_source_rgba(*rim, line_a * 0.52)
        for top_f, bot_f, half_w in tiers:
            ty = y - h * (1.0 - top_f)
            by = y - h * (1.0 - bot_f)
            bw = h * half_w
            cr.move_to(x + 0.5 * u, ty + 1.0 * u)
            cr.line_to(x + bw * 0.96, by - 0.5 * u)
            cr.stroke()

    def _layer(self, cr, ridge, travel, fill, line, line_a, pines):
        W, hz, u = self.W, self.horizon, self.u
        off = travel * ridge["speed"]
        xs = [x * 6 for x in range(int(W / 6) + 2)]
        top = [(x, hz - self._ridge_y(ridge, x + off)) for x in xs]
        min_y = min(p[1] for p in top)
        cr.move_to(0, self.H)                  # down to the bottom of the frame: the ground covers the rest, and
        for p in top:                          # layers zoomed by different amounts never leave a gap between them
            cr.line_to(*p)
        cr.line_to(W, self.H)
        cr.close_path()
        # Subtle vertical depth gradient from moonlit crest into deep valley base
        r_g = cairo.LinearGradient(0, min_y, 0, hz + 20 * u)
        r_g.add_color_stop_rgb(0.0, min(1.0, fill[0] * 1.18 + 0.015), min(1.0, fill[1] * 1.15 + 0.015), min(1.0, fill[2] * 1.18 + 0.02))
        r_g.add_color_stop_rgb(0.65, *fill)
        r_g.add_color_stop_rgb(1.0, fill[0] * 0.72, fill[1] * 0.74, fill[2] * 0.78)
        cr.set_source(r_g)
        cr.fill()
        if pines:   # 3-tier pine silhouettes standing along the ridge
            span = W * 3
            pine_fill = self.c["pine"] or fill
            pine_rim = self.c["pine_line"]
            for f, size in self.pines:
                X = f * span
                x = (X - off) % span
                if -40 * u < x < W + 40 * u:
                    y = hz - self._ridge_y(ridge, X) + 5 * u
                    h = 54 * u * size
                    self._draw_pine(cr, x, y, h, pine_fill, pine_rim, line_a)
        cr.move_to(*top[0])
        for p in top[1:]:
            cr.line_to(*p)
        cr.set_line_width(1.35 * u)
        cr.set_source_rgba(*line, line_a * 0.78)
        cr.stroke()

    def _ground(self, cr, travel, mood_tint=None):
        W, H, hz, u, c = self.W, self.H, self.horizon, self.u, self.c
        g = cairo.LinearGradient(0, hz, 0, H)
        g.add_color_stop_rgb(0, *c["ground_top"])
        g.add_color_stop_rgb(1, *c["ground_low"])
        cr.set_source(g)
        cr.rectangle(0, hz, W, 2 * H - hz)     # past the bottom: room for a camera tilted down
        cr.fill()
        # Soft wet-night-road reflection sheen below the horizon, gently tinted by active mood_tint
        sheen_rgb = list(c["sheen"])
        if mood_tint is not None and len(mood_tint) == 4 and float(mood_tint[3]) > 0.002:
            mw = min(0.55, float(mood_tint[3]) * 2.6)
            sheen_rgb = [sheen_rgb[k] * (1.0 - mw) + float(mood_tint[k]) * mw for k in range(3)]
        cr.save()
        cr.translate(W * 0.5, hz)
        cr.scale(1, 0.24)                                   # a flat ellipse: no hard edges
        sh = cairo.RadialGradient(0, 0, 0, 0, 0, W * 0.62)
        sh.add_color_stop_rgba(0, *sheen_rgb, 0.14)
        sh.add_color_stop_rgba(0.55, *sheen_rgb, 0.05)
        sh.add_color_stop_rgba(1, *sheen_rgb, 0)
        cr.set_source(sh)
        cr.rectangle(-W, 0, 2 * W, W)
        cr.fill()
        cr.restore()
        # Subtle moonlit reflection column on wet asphalt beneath the moon (x = 0.72*W)
        if not self.minimal:
            mx = W * 0.72
            cr.save()
            cr.translate(mx, hz + 6 * u)
            cr.scale(1, 0.30)
            mg = cairo.RadialGradient(0, 0, 0, 0, 0, W * 0.24)
            mg.add_color_stop_rgba(0, *c["moon_glow"], 0.085)
            mg.add_color_stop_rgba(0.55, *c["moon_glow"], 0.025)
            mg.add_color_stop_rgba(1, *c["moon_glow"], 0.0)
            cr.set_source(mg)
            cr.rectangle(-W * 0.3, 0, W * 0.6, W * 0.35)
            cr.fill()
            cr.restore()
        # Restrained receding asphalt lines toward the vanishing point (subtle architectural depth, not sci-fi neon)
        vp = W * 0.5
        spacing = 140 * u
        first = -((travel % spacing))
        x = first - W
        while x < W * 2:
            cr.move_to(vp + (x - vp) * 0.06, hz)
            cr.line_to(x + (x - vp) * 1.2, H)
            x += spacing
        cr.set_line_width(1.1 * u)
        cr.set_source_rgba(*c["grid"], 0.036)
        cr.stroke()
        # Cross lines, closer together toward the horizon
        for k in range(1, 9):
            y = hz + (H - hz) * (k / 9) ** 2.2
            cr.move_to(0, y)
            cr.line_to(W, y)
        cr.set_source_rgba(*c["grid"], 0.026)
        cr.stroke()
        cr.move_to(0, hz)
        cr.line_to(W, hz)
        cr.set_line_width(1.5 * u)
        cr.set_source_rgba(1, 1, 1, 0.26)
        cr.stroke()


class StoryWorld:
    """The 「一笔」 story world (story/stage.py): night sky with stars and moon, forested mountains in layers,
    street lamps and benches — with the same interface as World (horizon, draw(cr, travel, t))."""

    PORTRAIT_HORIZON = 0.755       # the portrait story world's ground sits at 64%: lower it, mountains larger

    def __init__(self, W: int, H: int, seed: int = 19):
        from story.stage import Stage
        self.W, self.H = W, H
        self.st = Stage(W, H, seed=seed, scenery=True)
        # portrait: the whole world is scaled up about the top centre so the ground line comes down to
        # PORTRAIT_HORIZON; mountains, trees and lamps grow by the same factor (taller next to the robot)
        self.k = self.PORTRAIT_HORIZON * H / self.st.horizon if H > W else 1.0
        self.horizon = self.st.horizon * self.k
        self.s = self.st.s * self.k

    def draw(self, cr, travel: float, t: float, cam=WIDE) -> None:
        with _through(cr, cam, 1.0):
            self._draw(cr, travel, t)

    def _draw(self, cr, travel: float, t: float) -> None:
        from story.stage import Camera
        self.st.cam = Camera(travel=travel / self.k)   # on screen the ground still moves exactly `travel` px
        self.st.t = t
        cr.save()
        cr.translate(self.W / 2, 0)
        cr.scale(self.k, self.k)
        cr.translate(-self.W / 2, 0)
        self.st.draw_world(cr, t)
        cr.restore()
