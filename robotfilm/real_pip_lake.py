"""Procedural twilight lake for the portrait knowledge stage, sampled in seconds."""

from functools import lru_cache
from math import cos, pi, sin, tanh
from random import Random
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFilter
from scipy.ndimage import map_coordinates

W, H = 1080, 1920
HORIZON = 1230
WATER = H - HORIZON


def _cubic_noise(samples, width, height):
    """Resample a small noise texture with the pilot's cubic kernel and clamped edges."""

    def resize_axis(values, size):
        # Pixel centers line up at half a sample on each grid.
        pos = ((np.arange(size) + 0.5) * values.shape[0] / size - 0.5).astype(np.float32)
        first = np.floor(pos).astype(np.int32)
        t = pos - first.astype(np.float32)
        a = -0.75
        left = ((a * (1 + t) - 5 * a) * (1 + t) + 8 * a) * (1 + t) - 4 * a
        mid = ((a + 2) * t - (a + 3)) * t * t + 1
        right = ((a + 2) * (1 - t) - (a + 3)) * (1 - t) * (1 - t) + 1
        weights = (left, mid, right, 1 - left - mid - right)
        result = np.zeros((size, values.shape[1]), dtype=np.float32)
        for offset, weight in enumerate(weights, -1):
            result += weight[:, None] * values[np.clip(first + offset, 0, values.shape[0] - 1)]
        return result

    return resize_axis(resize_axis(samples.T, width).T, height)


def _reflection(image, x, y):
    """Interpolate on the 1/32-pixel grid used for the original water displacement."""
    pixels = np.asarray(image)
    coords = np.stack((y, x))
    np.rint(coords * 32, out=coords)
    coords /= 32
    sample = np.empty((*x.shape, 3), np.uint8)
    for channel in range(3):
        map_coordinates(
            pixels[:, :, channel], coords, output=sample[:, :, channel], order=1, mode="nearest", prefilter=False
        )
    return Image.fromarray(sample)


class _Layers(NamedTuple):
    sky: Image.Image
    mountains: Image.Image
    clouds: Image.Image
    sun: Image.Image
    lights: list[tuple[int, int, float]]
    foreground: Image.Image
    water: Image.Image
    reflection_alpha: Image.Image
    shimmer: Image.Image
    shade: Image.Image
    shade_alpha: Image.Image
    offsets: tuple[np.ndarray, ...]
    glints: list[tuple[float, float, float, float]]


def _palette(s):
    return ImageColor.getrgb("#" + s)


def _grad(h, stops, w=W):
    yy, colors = zip(*stops)
    out = np.column_stack([np.interp(np.arange(h), yy, q) for q in zip(*[_palette(c) for c in colors])])
    return Image.fromarray(np.uint8(out[:, None, :])).resize((w, h))


def _blurmask(img, blur):
    return img.filter(ImageFilter.GaussianBlur(blur))


def _ridgeline(npgen, points, amount=5, interval=5):
    a, b = zip(*points)
    xs = np.arange(0, W + interval, interval)
    y = np.interp(xs, a, b)
    for size in [42, 16, 6]:
        knots = np.arange(0, W + size, size)
        y += np.interp(xs, knots, npgen.normal(0, amount, size=len(knots)))
        amount *= 0.55
    return [(int(x), int(i)) for x, i in zip(xs, y)]


def _fir(rng, d, x, y, h, color, light=None):
    w = 0.19 * h
    d.line((x, y, x, y - h), color, max(1, int(h * 0.024)))
    for i in range(10):
        a = i * 0.084
        yy = y - h * (1 - a)
        e = w * (0.22 + 0.91 * a)
        for side in [-1, 1]:
            r = side * e * rng.uniform(0.8, 1.2)
            tip = yy + h * rng.uniform(0.116, 0.21)
            d.polygon(
                [
                    (x, yy),
                    (x + r * 0.48, yy + h * 0.09),
                    (x + r, tip),
                    (x + r * 0.43, tip - h * 0.027),
                    (x + r * 0.67, tip + h * 0.019),
                    (x, yy + h * 0.165),
                ],
                color,
            )
            if light and side == (1 if x < 540 else -1) and i % 2 == 0:
                d.polygon(
                    [(x, yy), (x + r * 0.55, yy + h * 0.093), (x + r, tip), (x + r * 0.35, yy + h * 0.099)], light
                )


def _banks(rng, npgen):
    out = Image.new("RGBA", (W, HORIZON))
    draw = ImageDraw.Draw(out)

    def hill(pts, col, amt=4, trees=0):
        r = _ridgeline(npgen, pts, amt)
        draw.polygon(r + [(W, HORIZON), (-1, HORIZON)], "#" + col)
        if trees:
            for x, y in r:
                _fir(rng, draw, x, y + 4, rng.uniform(0.28, 1.16) * trees, "#" + col)

    hill(
        [(0, 653), (112, 571), (302, 784), (492, 723), (653, 848), (859, 691), (976, 723), (1080, 618)],
        "bd8493",
        7,
    )
    # Reflected violet shadows and warm snow on the last sunlit faces.
    for side in (0, 1):

        def face(pts, color):
            draw.polygon([(W - x if side else x, y + side * 127) for x, y in pts], "#" + color)

        face(
            [
                (0, 550),
                (50, 502),
                (68, 519),
                (89, 491),
                (133, 569),
                (154, 560),
                (190, 622),
                (246, 659),
                (383, 919),
                (413, HORIZON),
                (0, HORIZON),
            ],
            "716490",
        )
        face(
            [
                (0, 552),
                (50, 502),
                (65, 522),
                (89, 491),
                (136, 574),
                (154, 560),
                (198, 637),
                (261, 682),
                (308, 791),
                (183, 673),
                (136, 640),
                (115, 607),
                (106, 620),
                (75, 541),
                (36, 580),
                (43, 554),
                (0, 593),
            ],
            "ffbf98",
        )
        face(
            [
                (0, 552),
                (50, 502),
                (69, 522),
                (89, 491),
                (76, 530),
                (80, 548),
                (63, 535),
                (38, 562),
                (40, 545),
                (0, 583),
            ],
            "fff0ca",
        )
        face(
            [
                (88, 494),
                (73, 552),
                (84, 577),
                (56, 550),
                (23, 621),
                (35, 615),
                (0, 715),
                (0, 581),
                (38, 554),
                (45, 556),
                (61, 532),
                (69, 536),
            ],
            "ac91ad",
        )
        face([(93, 517), (119, 609), (94, 568), (78, 581), (74, 550), (69, 563), (76, 528), (89, 492)], "f4967c")
        face([(154, 560), (193, 626), (161, 603), (166, 623), (149, 601), (129, 622)], "ffe8bc")
        face(
            [(0, 631), (18, 644), (43, 717), (77, 751), (107, 816), (188, 882), (329, 1040), (0, HORIZON)],
            "575581",
        )
        face(
            [(57, 640), (72, 677), (100, 706), (123, 768), (179, 818), (135, 799), (88, 712), (76, 710)], "917695"
        )
    hill(
        [
            (0, 794),
            (114, 856),
            (204, 849),
            (326, 949),
            (446, 972),
            (680, 961),
            (788, 880),
            (938, 868),
            (1080, 788),
        ],
        "8a7193",
        6,
    )
    hill(
        [
            (0, 874),
            (86, 924),
            (195, 956),
            (344, 1022),
            (532, 1031),
            (674, 1017),
            (865, 977),
            (968, 909),
            (1080, 860),
        ],
        "565681",
        4,
        10,
    )
    hill([(0, 953), (197, 1034), (422, 1117), (615, 1119), (943, 1029), (1080, 962)], "394a6a", 3, 18)
    hill(
        [(0, 1032), (156, 1094), (282, 1148), (474, 1181), (600, 1188), (709, 1161), (884, 1115), (1080, 1034)],
        "1c3a54",
        2,
        42,
    )
    hill(
        [(0, 1127), (150, 1161), (210, 1159), (489, 1202), (669, 1193), (861, 1157), (955, 1167), (1080, 1085)],
        "102e40",
        3,
        37,
    )
    # A strip of low mist separates the distant pine forests.
    for y in [853, 986, 1055, 1145, 1193]:
        a = Image.new("L", (W, HORIZON))
        ImageDraw.Draw(a).ellipse((-380, y - 22, W + 380, y + 54), 65)
        out.paste("#ffc298", (0, 0, W, HORIZON), _blurmask(a, 20))
    lights = []

    def house(x, y, w, h, tower=False):
        hh = h * (0.9 if tower else 0.37)
        wall = rng.choice(["#744854", "#bb6652", "#884c4a", "#ea995d"])
        draw.rectangle((x, y - h, x + w, y), fill=wall)
        draw.polygon(
            [
                (x + w * 0.64, y - h),
                (x + w * 0.84, y - h - hh * 0.75),
                (x + w, y - h),
                (x + w, y),
                (x + w * 0.65, y),
            ],
            "#543746",
        )
        draw.polygon(
            [
                (x - 3, y - h + 1),
                (x + 0.21 * w, y - h - hh),
                (x + 0.81 * w, y - h - hh),
                (x + 0.66 * w, y - h + 1),
            ],
            "#32324c",
        )
        draw.line(
            (x - 3, y - h, x + 0.21 * w, y - h - hh, x + 0.81 * w, y - h - hh, x + w + 1, y - h), "#ef9961", 2
        )
        if tower:
            draw.polygon([(x - 4, y - h + 3), (x + w * 0.5, y - h - hh), (x + w + 4, y - h + 3)], "#182e42")
            draw.line((x + w * 0.5, y - h - hh - 8, x + w * 0.5, y - h - hh + 4), "#181f34", 2)
        for z in [0.23, 0.54, 0.81]:
            for hh1 in range(6, int(h) - 1, 10):
                if rng.random() < 0.63:
                    px = x + int(w * z)
                    py = y - int(h) + hh1
                    draw.rectangle((px - 1, py - 2, px + 1, py + 2), "#ffe495")
                    lights.append((px, py, rng.random() * 6.28))

    for x in range(40, 1046, 25):
        if 380 < x < 641 or 816 < x < 862:
            continue
        house(
            x, round(1202 - 22 * abs(540 - x) / 540 + rng.random() * 8), rng.randint(19, 34), rng.randint(10, 24)
        )
    house(233, 1197, 19, 58, True)
    for x in range(12, 1080, 32):
        if 380 < x < 653 or 798 < x < 883:
            continue
        house(x, rng.randint(1212, 1221), rng.randint(22, 42), rng.randint(17, 35))
    hill([(0, 1211), (156, 1215), (346, 1220), (510, 1225), (737, 1220), (911, 1218), (1080, 1209)], "112d3b", 1)
    for x in [0, 75, 127, 180, 312, 753, 905, 1000, 1069, 1075]:
        _fir(rng, draw, x, 1222, rng.randint(42, 94), "#102836", "#245260")
    return out, lights


def _clouds(npgen, width, height):
    # Long illuminated banks of cloud with wind-sheared edges.
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    n = np.zeros((height, width), np.float32)
    for f, a in [(1, 1), (2, 0.49), (4, 0.245), (8, 0.12), (16, 0.067), (32, 0.034)]:
        n += a * _cubic_noise(npgen.standard_normal((10 * f, 7 * f), dtype=np.float32), width, height)
    n += 0.25 * np.sin(30 * y)
    alpha = np.uint8(np.clip((n - 0.25) * 1.2, 0, 1) * (np.maximum(0, np.sin(y * pi)) ** 1.5) * 172)
    a = _grad(
        height, [(0, "5482a4"), (223, "c494af"), (358, "f09388"), (425, "ffc183"), (height, "ffe09a")], width
    )
    edge = np.clip((n - np.roll(n, -13, 0)) * 1.25, 0, 1) * 0.76
    a.paste("#ffdfb4", (0, 0, width, height), Image.fromarray(np.uint8(255 * edge)))
    a.putalpha(Image.fromarray(alpha))
    return a


def _near(rng):
    out = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(out)
    for side in [0, 1]:

        def point(x, y):
            return (W - x if side else x, y + 54 * side)

        for x, y, h in [(5, 1430, 493), (36, 1407, 347), (78, 1376, 207), (119, 1340, 136), (158, 1308, 71)]:
            _fir(rng, d, *point(x, y), h, "#0a2735", "#255262")
        d.polygon(
            [
                point(x, y)
                for x, y in [
                    (0, 1227),
                    (59, 1245),
                    (134, 1267),
                    (176, 1291),
                    (215, 1303),
                    (192, 1312),
                    (44, 1321),
                    (112, 1355),
                    (0, 1442),
                ]
            ],
            "#0b2635",
        )
        for x, y, h in [(23, 1830, 465), (70, 1848, 237), (154, 1884, 186), (205, 1896, 99)]:
            _fir(rng, d, *point(x, y), h, "#081c2b", "#143e4d")
        d.polygon(
            [
                point(x, y)
                for x, y in [(0, 1708), (84, 1784), (215, 1828), (328, 1884), (657, 1924), (678, 1930), (0, 1930)]
            ],
            "#081d27",
        )
        for i in range(355):
            x = rng.randrange(490)
            y = rng.randint(1780, 1940) + int(0.29 * x) + side * 16
            h = rng.randint(18, 85)
            z = rng.randrange(-28, 29)
            c = rng.choice(["#122f37", "#21505a", "#2a6261", "#193946", "#123544", "#0a2434"])
            d.polygon(
                [
                    (x if not side else W - x, y),
                    (x + 5 if not side else W - x - 5, y),
                    (x + z if not side else W - x - z, y - h),
                ],
                c,
            )
            if i % 7 == 0:
                r = rng.randint(2, 5)
                xx = x + z if not side else W - x - z
                d.ellipse(
                    (xx - r, y - h - r, xx + r, y - h + r),
                    rng.choice(["#fbb764", "#d87342", "#ef8f51", "#ffe7ac"]),
                )
    return out


@lru_cache(1)
def _layers() -> _Layers:
    """Build the static artwork only on first use. Keep the seed local to this scene."""
    rng = Random(184)
    npgen = np.random.default_rng(184)
    sky = _grad(
        HORIZON,
        [
            (0, "091e39"),
            (145, "143958"),
            (255, "245478"),
            (362, "5085a4"),
            (459, "f1a28d"),
            (620, "ffca8f"),
            (837, "ffddab"),
            (HORIZON, "bd87a5"),
        ],
    )
    y, x = np.ogrid[:HORIZON, :W]
    rr = ((x - 906) / 353) ** 2 + ((y - 474) / 213) ** 2
    sky.paste("#ffbd65", (0, 0, W, HORIZON), Image.fromarray(np.uint8(199 * np.exp(-rr))))
    ss = ImageDraw.Draw(sky)
    for _ in range(125):
        xx = rng.randrange(W)
        yy = rng.randrange(270)
        ss.ellipse((xx, yy, xx + 1, yy + 1), rng.choice(["#899886", "#7da6c8", "#bac4c4"]))
    hills, lights = _banks(rng, npgen)
    vapor = _clouds(npgen, 1700, 590)
    solar = Image.new("RGBA", (324, 324))
    y, x = np.ogrid[-162:162, -162:162]
    solar.paste("#ffdd84", (0, 0, 324, 324), Image.fromarray(np.uint8(235 * np.exp(-(x * x + y * y) / 5200))))
    ImageDraw.Draw(solar).ellipse((109, 109, 215, 215), "#fff4bd")
    foreground = _near(rng)
    line = _grad(WATER, [(0, "ea9480"), (175, "58577e"), (426, "265377"), (630, "265170"), (WATER, "10354c")])
    y, x = np.indices((WATER, W), dtype=np.float32)
    noise = _cubic_noise(npgen.standard_normal((282, 19), dtype=np.float32), W, WATER)
    ambient = np.uint8(np.clip(6 + np.sin(y * 0.19 + x * 0.009) * 5 + noise * 8, 0, 28))
    line.paste("#ffc4ad", (0, 0, W, WATER), Image.fromarray(ambient))
    map_y = HORIZON - 1 - y * 0.96
    rate = y / WATER
    alpha = np.uint8(np.clip(0.84 - 0.68 * rate, 0, 1) * 255)
    shimmer = Image.new("RGBA", (W, WATER))
    sd = ImageDraw.Draw(shimmer)
    for i in range(900):
        x1 = rng.randrange(W)
        y1 = rng.randrange(WATER)
        w1 = rng.randrange(3, 42)
        sd.line(
            (x1, y1, x1 + w1, y1),
            rng.choice([(253, 202, 159, 42), (119, 196, 219, 62), (6, 29, 57, 71)]),
            1 + int(y1 > 400),
        )
    shade = Image.new("RGB", (W, WATER), "#07182c")
    opacity = Image.fromarray(
        np.uint8(
            np.interp(np.arange(WATER), [0, 53, 134, 245, 380, 460, 560, WATER], [0, 25, 136, 168, 151, 87, 6, 45])
        )[:, None]
    ).resize((W, WATER))
    offsets = (x, map_y, noise * (1.4 + rate * 11), x * 0.019 + y * 0.29, x * 0.008 - y * 0.112, rate)
    glints = [
        (rng.uniform(0, WATER), rng.uniform(0.1, 6.28), rng.gauss(0, 1), rng.uniform(0.24, 1)) for _ in range(750)
    ]
    return _Layers(
        sky,
        hills,
        vapor,
        solar,
        lights,
        foreground,
        line,
        Image.fromarray(alpha),
        shimmer,
        shade,
        opacity,
        offsets,
        glints,
    )


def _cloud_offset(t, span):
    # Allow longer lessons to drift back through the texture, easing at either end.
    x = abs((550 - 6.25 * t + span) % (2 * span) - span)
    margin = 20
    if x < margin:
        return (x + margin) ** 2 / (4 * margin)
    if x > span - margin:
        return span - (span - x + margin) ** 2 / (4 * margin)
    return x


def paint(t: float) -> Image.Image:
    """Return an independent 1080×1920 RGB frame at the given time in seconds."""
    scene = _layers()
    top = scene.sky.copy()
    sunx = 906 + int(38 * sin(t * 0.022))
    # Keep the sun above the ridge on longer episodes.
    sun_time = t if t <= 88 else 88 + 62 * tanh((t - 88) / 62)
    top.paste(scene.sun, (sunx - 162, 256 + round(0.95 * sun_time)), scene.sun)
    left = _cloud_offset(t, scene.clouds.width - W)
    drift = int(left)
    veil = Image.blend(
        scene.clouds.crop((drift, 0, drift + W, 590)),
        scene.clouds.crop((drift + 1, 0, drift + W + 1, 590)),
        left - drift,
    )
    top.paste(veil, (0, 50), veil)
    d = ImageDraw.Draw(top)
    for i, (dx, dy) in enumerate([(0, 0), (48, -15), (94, 9), (133, 21), (158, 1), (214, 23)]):
        x = -240 + (t * 37) % 1660 + dx
        y = 366 + int(21 * sin(t * 0.49) + dy + 12 * sin(t * 0.64 + i))
        v = sin(t * 6.4 + i * 0.67)
        a = 11 + i % 3 * 2
        d.line(
            [
                (x - a, y - 3 - v * 6),
                (x - a * 0.42, y - 4 - v * 4),
                (x, y),
                (x + a * 0.48, y - 4 - v * 4),
                (x + a, y - 3 - v * 6),
            ],
            "#2e3d53",
            3,
        )
    top.paste(scene.mountains, (0, 0), scene.mountains)
    for x, y, r in scene.lights[::4]:
        if sin(t * 0.96 + r) > 0.3:
            d.ellipse((x - 2, y - 2, x + 2, y + 2), "#fff1a4")
    # Screen-space displacement of the reflected, already animated sky and village.
    x, mirror_y, noise, phase1, phase2, depth = scene.offsets
    q = np.sin(phase1 + t * 2.36) + np.sin(phase2 + t * 1.85) * 0.83
    dx = x + noise * (1 + q * 0.46) + q * 1.8
    dy = mirror_y + noise * (0.7 + q * 0.34) + (1.4 + 5 * depth) * q
    sample = _reflection(top, dx, dy)
    lake = scene.water.copy()
    lake.paste(sample, (0, 0), scene.reflection_alpha)
    lake.paste(scene.shimmer, (0, 0), scene.shimmer)
    water = ImageDraw.Draw(lake, "RGBA")
    for j, (y, phi, xx, size) in enumerate(scene.glints):
        v = 0.5 + 0.5 * sin(t * 2.2 + phi)
        xx = (sunx - 50 - y * 0.23 if j % 3 else 267 + y * 0.11) + (16 + y * 0.17) * xx + sin(t * 1.9 + phi) * 12
        w = (8 + 0.053 * y) * v * size
        if w < 1.5:
            continue
        water.line((xx - w, y, xx + w, y), (255, 204 + int(35 * v), 137, int(198 * size * v)), 1 + int(y / 265))
    lake.paste(scene.shade, (0, 0), scene.shade_alpha)
    im = Image.new("RGB", (W, H))
    im.paste(top, (0, 0))
    im.paste(lake, (0, HORIZON))
    im.paste(scene.foreground, (0, 0), scene.foreground)
    d = ImageDraw.Draw(im, "RGBA")
    for i in range(48):
        x = round((37 + i * 71) % 300 + 15 * sin(i + t * 0.53))
        y = round(1630 + (i * 79) % 300 + 18 * sin(0.78 * t + i * 0.4))
        if i % 2:
            x = W - x
        f = 0.5 + 0.5 * cos(i * 6.55 + 1.46 * t)
        d.ellipse((x - 5, y - 5, x + 5, y + 5), (255, 184, 67, int(f * 37)))
        d.ellipse((x - 2, y - 2, x + 2, y + 2), (255, 229, 117, int(f * 235)))
    return im
