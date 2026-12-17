"""Four instant prints from the take. The shutter closes before the flash."""

from math import exp
from PIL import Image
from ..cinema_ep2.finish2 import marks
from ..cinema_ep3.finish import card
from ..cinema_v31.motion import ease, ring
from ..cinema_v31.optics import tracking_shutter
from .story import FLASHES

ENDS = (189, 261, 1143, 1416)


def edit(frame, n, rows, photos, grade):
    if rows[n]["id"] in ("glide", "reverse", "brake", "launch", "escape", "shake"):
        frame = tracking_shutter(frame, rows, n, grade.get("tracking", 0.9))
    if rows[n]["id"] in ("wink", "other", "portrait"):
        glass = marks(frame.size)
        frame.paste(glass, (0, 0), glass)
    for i, (first, end) in enumerate(zip(FLASHES, ENDS)):
        if first <= n < end:
            age = n - first
            if i == 3 and age < 12:
                if age < 6:
                    frame = Image.blend(
                        frame, Image.new("RGB", frame.size, "#fff9e6"), 0.48 * exp(-age / 1.35)
                    )
                break
            if i == 3:
                age -= 12
            u = ease(age, 0, 9 if i == 3 else 12)
            turn = (2 if i % 2 == 0 else -2.2) * u + 1.14 * ring(age / 24, 0, 2, 6)
            frame = card(frame, photos[i], 1.06 - 0.284 * u + 0.026 * age / (end - first), turn)
            if age < 7 and i != 3:
                frame = Image.blend(frame, Image.new("RGB", frame.size, "#fff9e6"), 0.91 * exp(-age / 1.51))
            break
    return frame
