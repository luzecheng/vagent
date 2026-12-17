"""Grade Cinema V3 RGB frames, mux a stereo score and check the local export."""
from __future__ import annotations

from fractions import Fraction
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from ..render import _probe
from ..v2.cache import digest, save
from ..v2.media import encode_args
from .finish import process
from .movement import clock
from .score import SR, render


def _plate(path, size, index, fps, grade, events):
    with Image.open(path) as im:
        if im.size != size:
            raise ValueError(f"Frame {index} changed dimensions from {size} to {im.size}")
        plate = np.asarray(im.convert("RGB"))
    # Reject a missing render even when the shutter flash could hide it.
    if plate[::4, ::4].mean() < 4 and np.percentile(plate, 95) < 8:
        raise ValueError(f"Black source frame {index} at {path}")
    rgb = process(plate, index / fps, grade, lens_time=events["lens"])
    age = (index - round(events["click"] * fps)) / fps
    if grade.get("enabled", True) and 0 <= age < .28:
        strength = grade.get("flash", .61) * math.exp(-age / .066)
        rgb = np.rint(rgb + (255 - rgb) * min(1., max(0., strength))).astype(np.uint8)
    return rgb


def _keyframes(count, fps, events, shots):
    times = [s["start"] for s in shots]
    times.extend([events["stop"], events["splash"] + .09, events["lens"] + .24,
                  events["peek"] + .24, events["click"] - .12, events["click"]])
    key = {0, count - 1}
    key.update(min(count - 1, max(0, round(t * fps))) for t in times)
    # Fill the largest remaining intervals. A fast insert cannot crowd out the opening.
    while len(key) < min(12, count):
        frames = sorted(key)
        a, z = max(zip(frames, frames[1:]), key=lambda pair: pair[1] - pair[0])
        key.add((a + z) // 2)
    return sorted(key)


def _encode(stage, paths, size, target, fps, grade, events, keyframes):
    cover = stage / "cover.jpg"
    video = stage / "movie.mp4"
    first = _plate(paths[0], size, 0, fps, grade, events)
    Image.fromarray(first).resize(target, Image.Resampling.LANCZOS).save(cover, quality=96, subsampling=0)
    shutil.copyfile(cover, stage / "frame-0001.jpg")
    cols = min(3, len(keyframes))
    sheet = Image.new("RGB", (cols * 400, math.ceil(len(keyframes) / cols) * 248), "#12191b")
    draw = ImageDraw.Draw(sheet)
    # Stream RGB directly into the single lossy encoding step. No intermediate JPEG pass.
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-f", "rawvideo",
        "-pixel_format", "rgb24", "-video_size", f"{size[0]}x{size[1]}", "-framerate", str(fps),
        "-i", "pipe:0", "-i", str(stage / "mix.wav"), "-i", str(cover),
        "-filter:v:0", f"scale={target[0]}:{target[1]}:flags=lanczos:out_color_matrix=bt709,setsar=1",
        *encode_args(quality=15), str(video),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        with encoder.stdin as pipe:
            for i, path in enumerate(paths):
                rgb = first if i == 0 else _plate(path, size, i, fps, grade, events)
                if i in keyframes:
                    row, col = divmod(keyframes.index(i), cols)
                    x, y = col * 400, row * 248
                    tile = Image.fromarray(rgb).resize((400, 225), Image.Resampling.LANCZOS)
                    sheet.paste(tile, (x, y))
                    draw.text((x + 9, y + 230), f"F{i:04d}    {i/fps:.3f} s", fill="#ffe4b8")
                pipe.write(rgb.tobytes())
    if encoder.returncode:
        raise subprocess.CalledProcessError(encoder.returncode, cmd)
    sheet.save(stage / "shots.jpg", quality=93, subsampling=0)
    return video


def _verify(video, target, count, fps):
    streams = _probe(video)
    art = [s for s in streams if s["disposition"]["attached_pic"]]
    if len(art) != 1 or (art[0]["codec_name"], art[0]["width"], art[0]["height"]) != ("mjpeg", *target):
        raise ValueError("Expected one full-size embedded JPEG cover")
    picture, = [s for s in streams if s["codec_type"] == "video" and s not in art]
    audio, = [s for s in streams if s["codec_type"] == "audio"]
    if ((picture["codec_name"], picture["width"], picture["height"]) != ("h264", *target)
            or int(picture["nb_frames"]) != count or Fraction(picture["avg_frame_rate"]) != fps):
        raise ValueError("Unexpected video dimensions, clock, codec or frame count")
    if (audio["codec_name"], audio["channels"], int(audio["sample_rate"])) != ("aac", 2, SR):
        raise ValueError("Expected 48 kHz stereo AAC")
    if any(abs(float(s["duration"]) - count / fps) > .002 for s in (picture, audio)):
        raise ValueError("Video or audio differs from the requested duration")
    # Decode both streams. Only a luma thumbnail of each decoded picture is kept.
    raw = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(video),
        "-map", "0:V:0", "-vf", "scale=128:72:flags=area,format=gray",
        "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1",
        "-map", "0:a:0", "-f", "null", "-",
    ])
    if len(raw) != count * 128 * 72:
        raise ValueError("Unexpected decoded picture count")
    luma = np.frombuffer(raw, dtype=np.uint8).reshape(count, -1)
    means = luma.mean(axis=1)
    black = np.flatnonzero((means < 4) & (np.percentile(luma, 95, axis=1) < 8)).tolist()
    if black:
        raise ValueError(f"Black frames after encoding: {black}")
    return {
        "decoded": True, "black_frames": black, "min_mean_luma": round(float(means.min()), 3),
        "max_mean_luma": round(float(means.max()), 3), "embedded_cover": True,
        "video_codec": picture["codec_name"], "audio": audio["codec_name"],
        "audio_channels": audio["channels"], "sample_rate": int(audio["sample_rate"]),
        "duration": float(picture["duration"]), "audio_duration": float(audio["duration"]),
        "bytes": video.stat().st_size, "sha256": digest(video),
    }


def deliver(root: Path, frames: Path, cfg: dict, *, preview=False) -> dict:
    """Verify a staged MP4 before replacing previous deliverables. Preview files are isolated."""
    fps, duration = cfg["fps"], cfg["duration"]
    count = round(fps * duration)
    if fps <= 0 or count < 1 or abs(fps * duration - count) > 1e-6:
        raise ValueError("Expected a positive whole number of frames")
    paths = [Path(frames) / f"f{i:04d}.jpg" for i in range(count)]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    with Image.open(paths[0]) as im:
        size = im.size
    target = size if preview else (cfg.get("width", 1280), cfg.get("height", 720))
    if not preview and "width" in cfg and size != target:
        raise ValueError(f"Expected native plates of {target}, got {size}")
    if any(side % 2 for side in target) or abs(size[0] / size[1] - 16/9) > .02:
        raise ValueError(f"Expected widescreen input and even output dimensions, got {size} -> {target}")
    events = clock(cfg)
    grade = {"seed": cfg.get("seed", 27), **cfg.get("grade", {}), "fps": fps}
    keyframes = _keyframes(count, fps, events, cfg.get("shots", []))
    movie = "preview.mp4" if preview else "animation_zh.mp4"
    build = Path(root) / "build"
    build.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=build, prefix=".deliver-") as tmp:
        stage = Path(tmp)
        sound = render(stage / "mix.wav", events, duration)
        video = _encode(stage, paths, size, target, fps, grade, events, keyframes)
        report = {
            "file": movie, "preview": preview, "frames": count, "fps": fps,
            "width": target[0], "height": target[1], "internal_render_resolution": f"{size[0]}x{size[1]}",
            "internal_animation_cadence_fps": fps, "output_resolution": f"{target[0]}x{target[1]}",
            "grade": grade, "sound": sound, "flash_frame": round(events["click"] * fps),
            "keyframes": keyframes, "dialogue": False, **_verify(video, target, count, fps),
        }
        save(stage / "review.json", report)
        for name in ("cover.jpg", "frame-0001.jpg", "mix.wav", "shots.jpg", "review.json"):
            folder = root if name in ("shots.jpg", "review.json") else build
            dst = build / f"preview_{name}" if preview else Path(folder) / name
            (stage / name).replace(dst)
        video.replace(Path(root) / movie)
        return report
