"""Local MP4 packaging. Verify a temporary copy before publishing it."""

from __future__ import annotations
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import subprocess

import numpy as np
from PIL import Image
import soundfile as sf
from scipy.signal import correlate

from ..render import _probe, verify
from .cache import digest, save

FPS = 30
SR = 48000
SPF = SR // FPS


def run(*args):
    subprocess.run([str(x) for x in args], check=True)


def encode_args(art=2, quality=16):
    return [
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map",
        f"{art}:v:0",
        "-c:v:0",
        "libx264",
        "-preset",
        "fast",
        "-threads:v:0",
        "5",
        "-g",
        "30",
        "-crf",
        str(quality),
        "-pix_fmt:v:0",
        "yuv420p",
        "-color_primaries:v:0",
        "bt709",
        "-color_trc:v:0",
        "bt709",
        "-colorspace:v:0",
        "bt709",
        "-c:v:1",
        "copy",
        "-disposition:v:1",
        "attached_pic",
        "-c:a",
        "aac",
        "-b:a",
        "224k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-metadata:s:a:0",
        "language=zxx",
        "-movflags",
        "+faststart",
    ]


def inspect(video, count):
    report = verify(video, dict(duration=count / FPS, frames=count, subs=[], lines=[]))
    streams = _probe(video)
    pic = next(s for s in streams if s["codec_name"] == "h264")
    audio = next(s for s in streams if s["codec_type"] == "audio")
    if (
        pic["avg_frame_rate"] != "30/1"
        or audio["codec_name"] != "aac"
        or audio["channels"] != 2
        or int(audio["sample_rate"]) != SR
        or any(abs(float(s["duration"]) - count / FPS) > 0.002 for s in (pic, audio))
    ):
        raise ValueError("Unexpected film clock or soundtrack")
    return {
        **report,
        "sha256": digest(video),
        "encoding": "H.264 1080x1920p30 / AAC 48000 stereo",
        "bytes": video.stat().st_size,
    }


def match_audio(wave, window):
    """Normalized correlation. Do not reward a louder cycle of a fading pitched sound."""
    w = np.asarray(wave, dtype=np.float64)
    y = np.asarray(window, dtype=np.float64)
    n = len(w)
    if len(y) < n or not n or not np.isfinite(w).all() or not np.isfinite(y).all():
        raise ValueError("Missing or non-finite audio samples")
    w = w - w.mean()
    if np.linalg.norm(w) < 1.0e-5:
        raise ValueError("Cannot match a constant signal")

    def rolling(v):
        cumulative = np.r_[0.0, np.cumsum(v)]
        return cumulative[n:] - cumulative[:-n]

    norm = np.sqrt(np.maximum(1.0e-18, rolling(y * y) - rolling(y) ** 2 / n)) * np.linalg.norm(w)
    similarity = correlate(y, w, mode="valid", method="fft") / norm
    offset = int(similarity.argmax())
    if similarity[offset] < 0.85:
        raise ValueError(f"Audio mismatch, normalized correlation {similarity[offset]:.3f}")
    return offset


def soundtrack_check(video, wav, frames, *, fps=FPS):
    pcm, rate = sf.read(wav, dtype="float32")
    if rate != SR or pcm.ndim != 2 or pcm.shape[1] != 2:
        raise ValueError("Expected a 48 kHz stereo mix")
    decoded = np.frombuffer(
        subprocess.check_output(
            ["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-map", "0:a:0", "-f", "f32le", "-"]
        ),
        dtype="<f4",
    ).reshape(-1, 2)
    result = {}
    for f in sorted(set(frames)):
        first = max(1024, min(round(f * SR / fps) - 1500, len(pcm) - 9024))
        wave = pcm[first : first + 8000].mean(axis=1)
        if np.max(np.abs(wave)) < 1.0e-4:
            result[str(f)] = None
            continue
        match = decoded[first - 1024 : first + 9024].mean(axis=1)
        lag = match_audio(wave, match) - 1024
        result[str(f)] = lag
        if abs(lag) > 48:
            raise ValueError(f"AAC shift at {f}: {lag} samples")
    return result


def encode(frames, wav, target, *, cover_frame=0, cues=(), quality=16):
    count = len(frames)
    if sf.info(wav).frames != count * SPF:
        raise ValueError("Mix and animation lengths differ")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as d:
        d = Path(d)
        movie = d / "new.mp4"
        for idx, src in enumerate(frames):
            (d / f"{idx:05}.jpg").symlink_to(Path(src).resolve())
        cover = d / "cover.jpg"
        with Image.open(frames[cover_frame]) as still:
            still.resize((1080, 1920), Image.Resampling.LANCZOS).save(cover, quality=96)
        run(
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-framerate",
            30,
            "-start_number",
            0,
            "-i",
            d / "%05d.jpg",
            "-i",
            wav,
            "-i",
            cover,
            "-filter:v:0",
            "scale=1080:1920:flags=lanczos:in_range=full:out_range=tv:"
            "in_color_matrix=bt601:out_color_matrix=bt709,setsar=1,format=yuv420p",
            *encode_args(quality=quality),
            movie,
        )
        report = inspect(movie, count)
        report["aac_offset_samples"] = soundtrack_check(movie, wav, cues)
        movie.replace(target)
        cover.replace(target.with_suffix(".jpg"))
    save(target.with_suffix(".json"), report)
    return report


def baseline(folder):
    """Slice the actual approved movie, not the separately encoded motion study."""
    source = folder / "baseline/animation_zh.mp4"
    dst = folder / "animation_v1_baseline_9s.mp4"
    with TemporaryDirectory(dir=folder / "build") as tmp:
        tmp = Path(tmp)
        cover = tmp / "first.jpg"
        movie = tmp / "clip.mp4"
        run(
            "ffmpeg", "-v", "error", "-ss", 7, "-i", source, "-map", "0:V:0", "-frames:v", 1, "-q:v", 2, cover
        )
        run(
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            source,
            "-i",
            source,
            "-i",
            cover,
            "-filter:v:0",
            "trim=start_frame=210:end_frame=480,setpts=PTS-STARTPTS",
            "-filter:a:0",
            "atrim=start_sample=336000:end_sample=768000,asetpts=PTS-STARTPTS",
            *encode_args(quality=14),
            movie,
        )
        report = inspect(movie, 270)
        report.update(source=digest(source), start_frame=210, exclusive_stop=480)
        movie.replace(dst)
        save(dst.with_suffix(".json"), report)
    return dst
