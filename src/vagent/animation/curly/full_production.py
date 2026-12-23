"""Render, mix and check the fixed 60 s S01E01 board using local assets."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from . import full_project, score60
from .production import _blender, _run

# Frame ranges use a zero-based, exclusive out point. Blender's timeline starts at 1.
RANGES = ((0, 210, 720, "main"), (210, 480, 1080, "main"),
          (480, 1230, 720, "main"), (1230, 1634, 720, "main"), (1634, 1800, 720, "print"))
STILLS = [31, 103, 183, 286, 370, 528, 666, 733, 886, 960,
          1056, 1122, 1236, 1305, 1348, 1481, 1615, 1668, 1726, 1799]


def _frame_ok(path: Path, width: int) -> bool:
    if not path.is_file():
        return False
    if path.is_symlink():
        raise ValueError(f"Cannot use a redirected frame {path}")
    try:
        with Image.open(path) as frame:
            if frame.format != "JPEG" or frame.size != (width, width*16//9):
                return False
        with path.open("rb") as src:
            src.seek(-2, 2)
            return src.read() == b"\xff\xd9"
    except OSError:
        return False


def _frames(folder):
    build = folder / "build"
    frames = build / "frames"
    if frames.is_symlink():
        raise ValueError("Expected a local frame directory")
    frames.mkdir(exist_ok=True)
    portrait = build / "portrait.jpg"
    if not _frame_ok(portrait, 1080):
        _blender("film_frames.py", folder, "hero", "--width", 1080, "--samples", 8, "--frames", 1615)
        shutil.copyfile(build / "hero/f1615.jpg", portrait)
    for start, stop, width, stage in RANGES:
        def missing():
            return [i for i in range(start, stop) if not _frame_ok(frames/f"f{i:04d}.jpg", width)]
        needed = missing()
        if needed:
            _blender("film_frames.py", folder, "frames", "--width", width, "--samples", 3,
                     "--part", stage, "--frames", *needed)
            if failed := missing():
                raise ValueError(f"Invalid frame {failed[0]} after rendering")
    return frames


def _audio_check(movie, mix):
    import soundfile as sf
    from scipy.signal import correlate
    pcm, rate = sf.read(mix, dtype="float32")
    if rate != 48000 or pcm.shape != (2880000, 2):
        raise ValueError("Expected a 60 s, 48 kHz stereo master")
    data = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-i", str(movie),
                                    "-map", "0:a:0", "-f", "f32le", "-"])
    decoded = np.frombuffer(data, "<f4").reshape(-1, 2)
    if len(decoded) < len(pcm) or len(decoded) - len(pcm) >= 1024:
        raise ValueError("Unexpected decoded AAC length")
    offsets = {}
    for t in (.50, 12.05, 17.28, 23.83, 37.13, 42.31, 49.92, 53.88, 56.25, 58.36):
        start = round((t-.06)*rate)
        src = pcm[start:start+9600].mean(axis=1)
        copy = decoded[start-1024:start+9600+1024].mean(axis=1)
        lag = int(correlate(copy, src, mode="valid", method="fft").argmax()) - 1024
        if abs(lag) > 48:
            raise ValueError(f"Audio mismatch at {t}s ({lag} samples)")
        offsets[str(t)] = lag
    return offsets


def _inspect(movie, work):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-i", str(movie),
        "-map", "0:V:0", "-vf", "scale=72:128:flags=area,format=gray", "-f", "rawvideo", "-"])
    images = np.frombuffer(raw, np.uint8).reshape(-1, 72*128)
    if len(images) != 1800 or min(images.mean(axis=1)) < 5:
        raise ValueError("Blank or missing frames")
    flat = np.flatnonzero(images.std(axis=1) < 6)
    if any(f not in range(1616,1621) for f in flat):
        raise ValueError(f"Unexpected flat image near {flat.tolist()}")
    still = np.all(images[1:] == images[:-1], axis=1)
    longest = max(np.diff(np.r_[-1, np.flatnonzero(~still), len(still)]))
    if longest > 10:
        raise ValueError("Unexpected frozen shot")
    selection = "+".join(f"eq(n\\,{f})" for f in STILLS)
    _run("ffmpeg", "-v", "error", "-xerror", "-i", movie, "-map", "0:V:0", "-vf",
         f"select={selection},scale=270:480:flags=lanczos,tile=5x4:padding=4:margin=4:color=0x102027",
         "-frames:v", 1, "-q:v", 2, work/"shots.jpg")
    return dict(decoded_frames=len(images), flat_frames=flat.tolist(),
                max_identical_thumbnails=int(longest), storyboard_frames=STILLS)


def _encode(folder, board, frames):
    from ..render import verify, _probe

    build = folder/"build"
    out = folder/"animation_zh.mp4"
    mix = build/"mix.wav"
    plan = dict(duration=60., frames=1800, subs=[], lines=[{"exact":True} for _ in board.shots])
    with TemporaryDirectory(dir=build) as temp:
        work = Path(temp)
        movie = work/"candidate.mp4"
        cover = work/"cover.jpg"
        shutil.copyfile(build/"portrait.jpg", cover)
        _run("ffmpeg", "-v", "error", "-xerror", "-framerate", 30, "-start_number", 0, "-i", frames/"f%04d.jpg",
             "-i", mix, "-i", cover, "-map", "0:v:0", "-map", "1:a:0", "-map", "2:v:0",
             "-filter:v:0", "scale=1080:1920:flags=lanczos:in_range=full:out_range=tv:"
             "in_color_matrix=bt601:out_color_matrix=bt709,setsar=1,format=yuv420p",
             "-c:v:0", "libx264", "-preset", "fast", "-crf", 16, "-g", 30, "-threads:v:0", 5,
             "-color_primaries:v:0", "bt709", "-color_trc:v:0", "bt709", "-colorspace:v:0", "bt709",
             "-c:a", "aac", "-ar", 48000, "-b:a", "224k", "-metadata:s:a:0", "language=zxx",
             "-c:v:1", "copy", "-disposition:v:1", "attached_pic",
             "-metadata", f"title={board.title}", "-movflags", "+faststart", movie)
        report = verify(movie, plan)
        streams = _probe(movie)
        audio = next(s for s in streams if s["codec_type"] == "audio")
        if (audio["codec_name"], audio["channels"], audio["sample_rate"]) != ("aac", 2, "48000"):
            raise ValueError("Expected 48 kHz stereo AAC")
        if float(audio["duration"]) != 60.:
            raise ValueError(f"Unexpected audio duration {audio['duration']}")
        report.update(_inspect(movie, work))
        report.update(width=1080, height=1920, fps=30, dialogue=False, sound_rate=48000, channels=2,
                      sound="build/sound.json", audio_offset_samples=_audio_check(movie, mix),
                      sha256=hashlib.sha256(movie.read_bytes()).hexdigest(),
                      source=[dict(start_frame=a, end_exclusive=z, width=w, height=w*16//9, stage=stage)
                              for a,z,w,stage in RANGES])
        from ...qa.motion_review import write_checks

        write_checks(folder, board.model_dump(mode="json"), movie=movie, candidate=out.name)
        movie.replace(out)
        cover.replace(build/"cover.jpg")
        (work/"shots.jpg").replace(folder/"shots.jpg")
        (folder/"review.json").write_text(json.dumps(report, indent=2)+"\n")
    return out


def render(folder: Path) -> Path:
    folder = folder.resolve()
    board = full_project.CurlyEpisode.model_validate_json((folder/"animation.json").read_bytes())
    full_project.build(folder)
    if not all((folder/"build"/p).is_file() for p in ("mix.wav", "sound.json")):
        score60.render(folder)
    frames = _frames(folder)
    edit = folder/"Curly-S01E01.blend"
    if not edit.is_file():
        _blender("film_edit.py", folder)
    _blender("verify_film_edit.py", edit=edit)
    movie = _encode(folder, board, frames)
    if (folder/"assets/collections.json").is_file():
        from . import catalog
        catalog.build(folder)
    full_project.build(folder)
    from ..publishing import write_notes

    write_notes(folder)
    return movie
