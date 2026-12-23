"""Compose Blender plates on their original 30 Hz clock. Keep captions at delivery resolution."""

from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .frames import PILOT, exposure, folder, pilot

W, H = 1080, 1920
INK = (10, 18, 32)
CREAM = (255, 248, 221)
GOLD = (255, 218, 140)


@lru_cache(None)
def font(size, serif=False):
    name = "Supplemental/Songti.ttc" if serif else "STHeiti Medium.ttc"
    return ImageFont.truetype(os.getenv("VAGENT_WILD_FONT", f"/System/Library/Fonts/{name}"), size)


def lettering(draw, text, y, size, color, serif=False):
    while draw.textlength(text, font=font(size, serif)) > 922:
        size -= 1
    f = font(size, serif)
    for dy, c, stroke in [(4, INK, 4), (0, color, 3)]:
        draw.text((540, y + dy), text, font=f, anchor="mm", fill=c, stroke_width=stroke, stroke_fill=INK)


def title(frame, plan, opening, alpha):
    band = Image.new("RGBA", (W, 560))
    draw = ImageDraw.Draw(band)
    for y in range(560):
        draw.line((0, y, W, y), fill=(*INK, int(174 * (1 - (y / 560) ** 2) ** 2)))
    if opening:
        lettering(draw, f"第{plan['season']}季   ·   {plan['arc']}", 148, 39, GOLD)
        lettering(draw, " ".join(plan["series"]), 293, 142, CREAM, True)
        lettering(draw, f"第 {plan['episode']:02d} 集    {plan['title']}", 440, 54, CREAM, True)
    else:
        lettering(draw, "下  集  悬  念", 206, 42, GOLD)
        lettering(draw, plan["hook"], 323, 82, CREAM, True)
    yy = 148 if opening else 206
    for k in [-1, 1]:
        x = 540 + k * 236
        draw.line((x, yy, x + k * 99, yy), fill=GOLD, width=2)
        draw.polygon([(x - 8, yy), (x, yy - 8), (x + 8, yy), (x, yy + 8)], fill=GOLD)
    if alpha < 1:
        band.putalpha(band.getchannel("A").point(lambda z: int(z * alpha)))
    frame.paste(band, (0, 0), band)


@lru_cache(None)
def edge():
    y, x = np.mgrid[-1:1:320j, -1:1:180j]
    return Image.fromarray(
        (np.clip(0.19 * (x * x + y * y) ** 1.6, 0, 0.47) * 232).astype("uint8")
    ).resize((W, H))


# Rain is an animated overlay. Gravity, wind, depth and shutter length differ by drop.
drops = np.random.default_rng(1023).random((390, 5))


def rain(frame, t, strength):
    d = ImageDraw.Draw(frame, "RGBA")
    for a, b, c, q, r in drops:
        u = (b + t * (0.85 + 0.54 * c)) % 1
        y = -84 + 2110 * (0.85 * u + 0.15 * u * u)
        x = (a * 1280 - 175 * u - 57 * t) % 1280 - 100
        dy = (16 + 52 * q) * (0.85 + 0.3 * u)
        d.line(
            (x, y, x - dy * 0.094, y + dy),
            fill=(196, 223, 248, int(strength * (22 + 77 * r))),
            width=1 + int(3 * q**2),
        )


def paint(img, i, plan):
    t = i / 30
    frame = img.convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    frame.paste((6, 16, 36), (0, 0, W, H), edge())
    storm = next(line for line in plan["lines"] if line["until"] > t)
    if storm["world"] == "storm" or storm["action"] == "climb":
        u = (t - storm["start"]) / (storm["until"] - storm["start"])
        rain(
            frame,
            t,
            (
                1 - u * u
                if storm["action"] == "climb"
                else min(1, 0.36 + u * 4) if storm["action"] == "surge" else 1
            ),
        )
    if t < 2.55:
        title(frame, plan, True, min(1, (2.55 - t) * 3))
    elif plan["duration"] - t < 2.65:
        title(frame, plan, False, min(1, (2.65 - plan["duration"] + t) * 3))
    for s in plan["subs"]:
        if s["start"] <= t < s["end"]:
            lettering(
                ImageDraw.Draw(frame), s["text"], 1626, 55, CREAM if s["speaker"] == "narrator" else GOLD
            )
            break
    return frame


def compose(project, plan, *, test=False):
    build = project / "build"
    plates = folder(build, plan)
    if not plates.is_dir():
        raise FileNotFoundError(plates)
    stage = build / ("selects.mp4" if test else "timeline.mp4")
    times = [1.6] + [(l["start"] + l["end"]) / 2 for l in plan["lines"]] + [plan["duration"] - 1.42]
    picks = {round(t * 30): j for j, t in enumerate(times)}
    sheet = Image.new("RGB", (900, 320 * ((len(times) + 4) // 5)))
    count = 0
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1080x1920",
        "-r",
        "30",
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-threads",
        "5",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(stage),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for i, span in exposure(plan):
                selected = [k for k in range(i, i + span) if not test or pilot(k)]
                if not selected:
                    continue
                with Image.open(plates / ("f%04d.jpg" % i)) as img:
                    frame = paint(img, i, plan)
                buf = frame.tobytes()
                for k in selected:
                    if k in picks and not test:
                        j = picks[k]
                        frame.resize((540, 960)).save(build / f"frame-{j+1:04}.jpg", quality=95)
                        sheet.paste(frame.resize((180, 320)), (180 * (j % 5), 320 * (j // 5)))
                    proc.stdin.write(buf)
                    count += 1
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Film composition failed")
    if test:
        import soundfile as sf

        audio, rate = sf.read(build / "mix.wav")
        assert count == sum(b - a for a, b in PILOT)
        cuts = np.concatenate([audio[a * rate // 30 : b * rate // 30] for a, b in PILOT])
        sf.write(build / "selects.wav", cuts, rate)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(stage),
                "-i",
                str(build / "selects.wav"),
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(project / "cycles-pilot.mp4"),
            ],
            check=True,
        )
    else:
        assert count == plan["frames"]
        sheet.save(project / "shots.jpg", quality=93)
    return times


def run_blender(project, mode):
    binary = os.getenv("VAGENT_BLENDER") or shutil.which("blender") or "/opt/homebrew/bin/blender"
    script = Path(__file__).with_name("scene.py")
    print("Cycles", mode, project, flush=True)
    subprocess.run(
        [
            binary,
            "-b",
            "--factory-startup",
            "-t",
            "7",
            "--python-exit-code",
            "3",
            "-P",
            str(script),
            "--",
            str(project),
            mode,
        ],
        check=True,
    )


def render_stage(project, plan):
    build = project / "build"
    plates = folder(build, plan)
    samples = list(exposure(plan))
    if not all((plates / f"f{i:04}.jpg").is_file() for i, _ in samples):
        run_blender(project, "full")
    # A previous export can be kept open while a new cut is rendering.
    if (
        not (project / "WildHeart.blend").exists()
        or not (build / "editor.ready").exists()
        or (build / "editor.ready").read_text() != plates.name
        or not all((build / f"{name}.pc2").exists() for name in ("river", "spray"))
    ):
        run_blender(project, "save")
        (build / "editor.ready").write_text(plates.name)
    times = compose(project, plan)
    return times, dict(
        renderer="Blender Cycles",
        samples_per_pixel=int(os.environ.get("WILD_SAMPLES", "3")),
        rendered_size=[1080, 1920] if os.getenv("WILD_NATIVE") == "1" else [540, 960],
        composite_size=[1080, 1920],
        fps=30,
        rendered_plates=len(samples),
        exposure_frames=[
            1 if s["action"] in ("chase", "run", "fall", "warn") else 2 for s in plan["lines"]
        ],
        cache=plates.name,
        water="2D shallow water + surface turbulence + ballistic spray",
    )
