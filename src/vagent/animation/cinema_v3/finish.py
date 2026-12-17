"""Display-referred finishing for AgX/sRGB frames. All operations are local and seekable."""
from __future__ import annotations

from functools import lru_cache
import math

import numpy as np
from PIL import Image, ImageFilter
from scipy.ndimage import gaussian_filter, map_coordinates


@lru_cache(maxsize=2)
def _edge(h, w):
    """Squared optical falloff, normalized to one at the corners."""
    y = np.linspace(-1, 1, h, dtype=np.float32)
    x = np.linspace(-1, 1, w, dtype=np.float32)
    return ((x**2 + y[:, None]**2) * .5)**2


def _glow(rgb):
    """Diffuse the bright part of the image at two scales on a smaller buffer."""
    h, w = rgb.shape[:2]
    small = Image.fromarray(rgb).resize((max(1, w // 4), max(1, h // 4)), Image.Resampling.BOX)
    light = np.asarray(small, dtype=np.float32)
    key = np.clip((light @ np.array([.213, .715, .072], np.float32) - 164) / 91, 0, 1)
    bright = Image.fromarray((light * (key**2)[..., None]).astype(np.uint8))
    glow = Image.blend(bright.filter(ImageFilter.GaussianBlur(h / 320)),
                       bright.filter(ImageFilter.GaussianBlur(h / 72)), .42)
    return np.asarray(glow.resize((w, h), Image.Resampling.BILINEAR))


def _drop(frame, u, x, y, radius, opacity, bend, travel):
    """Project a sliding spherical cap onto a small patch of the current RGB plate."""
    h, w = frame.shape[:2]
    # Brief adhesion, a damped wobble from impact, then accelerating slip.
    fall = max(0, (u - .17) / .83)**2
    wobble = .17 * math.exp(-8 * u) * math.sin(26 * u)
    cx = w * x + radius * (.20 * math.sin(u * 8) + .38 * fall)
    cy = h * (y + travel * fall)
    rx = max(1, radius * (1 + wobble - fall * .14))
    ry = max(1, radius * (1 - wobble + fall * .82))
    # Keep all sampling and softening local even for droplets crossing the frame edge.
    pad = math.ceil(2.3 * max(rx, ry))
    x0, x1 = max(0, int(cx) - pad), min(w, int(cx) + pad + 1)
    y0, y1 = max(0, int(cy) - pad), min(h, int(cy) + pad + 1)
    if x1 <= x0 or y1 <= y0:
        return
    patch = frame[y0:y1, x0:x1]
    dx = (np.arange(x0, x1, dtype=np.float32) - cx) / rx
    dy = (np.arange(y0, y1, dtype=np.float32)[:, None] - cy) / ry
    nx = (dx + .055 * dy) / np.maximum(.6, 1 + (.11 + .16 * fall) * dy)
    d2 = nx**2 + dy**2
    # Approximate a water/air interface with a convex profile, strongest at its rim.
    nz = np.sqrt(np.clip(1 - d2, 0, 1))
    scale = 1 - bend * (.32 + 1.35 * (1 - nz)**2)
    coords = np.stack([cy - y0 + dy * ry * scale, cx - x0 + dx * rx * scale])
    glass = np.stack([map_coordinates(c, coords, order=1, mode="reflect")
                      for c in patch.transpose(2, 0, 1)], axis=-1)
    # The sun is above and to camera left. Add a soft glint plus a lower caustic.
    fresnel = .02 + .98 * (1 - nz)**5
    shine = np.exp(-((nx + .44)**2 * 22 + (dy + .70)**2 * 85))
    rim = np.exp(-((d2 - .79) / .17)**2)
    caustic = rim * np.clip(dy + .25 * nx, 0, 1)**3
    glass *= (1 - .27 * rim - .28 * fresnel)[..., None]
    glass += (shine * .95 + caustic * .72 + fresnel * .46)[..., None] * np.array([248, 231, 196], np.float32)
    # Blur the premultiplied difference so no rectangular patch edges are visible.
    delta = (glass - patch) * np.clip((1 - d2) * 12, 0, 1)[..., None]
    blur = max(.55, radius * (.046 + .115 * (1 - u)**4 + .070 * fall))
    patch += opacity * gaussian_filter(delta, (blur, blur, 0), mode="nearest")


def _water(frame, t, settings, lens_time):
    strength = float(settings.get("droplets", .89))
    duration = float(settings.get("drop_duration", 1.06))
    if not strength or duration <= 0 or lens_time is None:
        return
    u = (t - lens_time) / duration
    if not 0 <= u < 1:
        return
    x, y = settings.get("drop_center", (.54, .45))
    radius = frame.shape[0] * settings.get("drop_radius", .05)
    if radius <= 0:
        return
    bend = settings.get("refraction", 1.)
    # Satellites wet the lens edge and slide more slowly than the heavy central drop.
    drops = [(x, y, 1., .63)]
    if settings.get("satellites", True):
        drops.extend([(.146, .24, .34, .14), (.175, .222, .16, .06), (.866, .65, .26, .085)])
    for px, py, size, travel in drops:
        fade = min(1., (.99 - u) / .24) * min(1., .30 + u * 11)
        _drop(frame, u, px, py, radius * size, strength * max(0., fade), bend, travel)


def process(rgb, t, settings, lens_time=5.18):
    """Return a new H×W×3 uint8 RGB frame at time t in seconds.

    Pass {} for defaults or enabled=False for a pixel-exact bypass. Set any
    strength to zero to disable it. Warmth operates in midtones, bloom and
    vignette are fractions, grain is the standard deviation in 8-bit levels.
    Droplet center uses fractions of width and height, radius uses height,
    duration uses seconds. Refraction controls the bend, satellites toggles
    the three small beads. Supply a fixed seed and fps for repeatable grain.
    """
    rgb = np.asarray(rgb)
    if rgb.ndim != 3 or rgb.shape[-1] != 3 or rgb.dtype != np.uint8:
        raise ValueError("Expected H×W×3 uint8 RGB after AgX")
    if not settings.get("enabled", True):
        return rgb.copy()
    frame = rgb.astype(np.float32)
    warmth = settings.get("warmth", .038)
    bloom = settings.get("bloom", .105)
    vignette = settings.get("vignette", .07)
    grain = settings.get("grain", .73)
    if warmth:
        # A bounded curve leaves the display transform's toe and shoulder intact.
        for plane, gain in ((frame[..., 0], warmth), (frame[..., 2], -.78 * warmth)):
            plane += gain * plane * (1 - plane / 255)
    if bloom:
        frame += _glow(rgb) * (bloom / 255 * (255 - frame))
    _water(frame, t, settings, lens_time)
    if vignette:
        frame *= (1 - vignette * _edge(*rgb.shape[:2]))[..., None]
    if grain:
        number = round(t * settings.get("fps", 24))
        rng = np.random.default_rng([settings.get("seed", 27), number])
        frame += rng.standard_normal((*rgb.shape[:2], 1), dtype=np.float32) * grain
    np.clip(frame, 0, 255, out=frame)
    return np.rint(frame, out=frame).astype(np.uint8)
