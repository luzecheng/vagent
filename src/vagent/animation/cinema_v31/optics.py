"""A short horizontal tracking shutter at frame edges, measured from actual camera travel."""

from functools import lru_cache
import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter1d


@lru_cache(maxsize=4)
def edge_mask(width, height):
    x, y = np.meshgrid(np.linspace(-1, 1, width), np.linspace(-1, 1, height))
    v = np.clip((x * x + 0.31 * y * y - 0.136) * 1.16, 0.0, 1.0)
    return Image.fromarray((231 * v * v * (3 - 2 * v)).astype("uint8"))


def tracking_shutter(frame, rows, index, strength):
    if index <= 0 or rows[index]["id"] != rows[index - 1]["id"] or not strength:
        return frame
    dx = abs(rows[index]["eye"][0] - rows[index - 1]["eye"][0])
    samples = 2 * round(min(frame.width * 0.008, dx * frame.width * 0.087 * strength)) + 1
    if samples < 3:
        return frame
    streaks = uniform_filter1d(np.asarray(frame), samples, axis=1, mode="reflect")
    return Image.composite(Image.fromarray(streaks), frame, edge_mask(*frame.size))
