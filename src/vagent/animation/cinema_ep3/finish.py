"""Three photographic punchlines. Use the pre-flash exposures and the actual colour pass."""

from math import exp
from PIL import Image, ImageFilter
from ..cinema_ep2.finish2 import marks, snapshot
from ..cinema_v31.motion import ease, ring
from ..cinema_v31.optics import tracking_shutter
from .story import FLASHES


def card(frame, picture, scale, angle):
    size = (int(frame.width * scale), int(frame.width * scale * picture.height / picture.width))
    printout = (
        picture.resize(size, Image.Resampling.LANCZOS)
        .convert("RGBA")
        .rotate(angle, Image.Resampling.BICUBIC, expand=True)
    )
    w, h = frame.size
    x = (w - printout.width) // 2
    y = (h - printout.height) // 2
    frame = frame.filter(ImageFilter.GaussianBlur(w * 0.009))
    frame = Image.blend(frame, Image.new("RGB", frame.size, "#16151c"), 0.46)
    shade = Image.new("L", frame.size)
    shade.paste(printout.getchannel("A").point(lambda v: v * 0.52), (x + w // 96, y + h // 75))
    frame.paste((20, 15, 10), (0, 0, w, h), shade.filter(ImageFilter.GaussianBlur(w * 0.006)))
    frame.paste(printout, (x, y), printout)
    return frame


def edit(frame, n, rows, photos, grade):
    if rows[n]["id"] in ("dash", "windup", "surf", "release", "rebound", "somersault"):
        frame = tracking_shutter(frame, rows, n, grade.get("tracking", 1.0))
    if 834 <= n < 852 or 1121 <= n < 1152:
        glass = marks(frame.size)
        frame.paste(glass, (0, 0), glass)
    for i, (first, end) in enumerate(zip(FLASHES, (864, 1200, 1425))):
        if first <= n < end:
            delta = n - first
            u = ease(delta, 0, 10)
            turn = (1.6 if i % 2 == 0 else -2.2) * u + 1.15 * ring(delta / 24, 0, 2, 6)
            frame = card(frame, photos[i], 1.10 - 0.318 * u + 0.014 * delta / (end - first), turn)
            if delta < 7:
                frame = Image.blend(frame, Image.new("RGB", frame.size, "#fff9e6"), 0.89 * exp(-delta / 1.42))
            break
    if n >= 1425:
        frame = Image.blend(frame, Image.new("RGB", frame.size, "#0b1016"), 0.36 + 0.50 * ease(n, 1435, 1440))
    return frame
