"""Local silent cut and native Cycles picture review. Episode finishing stays separate."""
from __future__ import annotations

from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .cinema_v3.workflow import _engine, _lock
from .series import cinema_edit, plan, read
from ..qa.motion import digest, fingerprint
from .v2.cache import save

WORKER = Path(__file__).with_name("series_plates.py")


def _source(root, board):
    scene = root / "scene.blend"
    if not scene.is_file():
        raise ValueError("请先按本集分镜装配角色、动作和镜头，保存为 scene.blend")
    doc = read(root / "animation.json")
    if cinema_edit(root, doc) != board:
        raise ValueError("本集分镜已变更，请重新检查")
    caches = {p.name: digest(p) for p in (root / "build").glob("*.pc2")}
    return fingerprint([doc, board, plan(board), caches, digest(scene), digest(WORKER),
                        digest(WORKER.with_name("series_blender.py")),
                        digest(WORKER.with_name("proof_blender.py"))])


def _version(root, board):
    from .refine import adjustments

    source = _source(root, board)
    return fingerprint([source, adjustments(root, board, source)])


def _preview(root, version):
    build = root / "build/series"
    cut = build / "preview.mp4"
    path = build / "preview.json"
    movie = digest(cut) if cut.is_file() else None
    if not movie or not path.is_file() or read(path) != dict(version=version, movie=movie):
        raise ValueError("缺少匹配的静音预演，或分镜、场景已改变，请重新 animation preview")
    return movie


def record_review(root, board, note):
    """Store an editor's observation, never infer a reaction from metadata."""
    if not note.strip():
        raise ValueError("请记录静音审看时看懂的因果、表演或笑点")
    with _lock(root):
        version = _version(root, board)
        movie = _preview(root, version)
        save(root / "build/series/review.json", dict(version=version, movie=movie, note=note.strip()))


def _reviewed(root, version):
    movie = _preview(root, version)
    path = root / "build/series/review.json"
    review = read(path) if path.is_file() else {}
    if review.get("version") != version or review.get("movie") != movie or not review.get("note"):
        raise ValueError("请静音审看本次预演，修改不清楚的段落，通过后用 animation direction PROJECT --review 记录")


def verify_video(movie, look, frames, *, preview=False):
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(movie)
    ]))["streams"]
    video = [s for s in streams if s["codec_type"] == "video" and not s["disposition"]["attached_pic"]]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    scale = 2 if preview else 1
    if len(video) != 1 or (video[0]["width"], video[0]["height"]) != (
        look["width"] // scale, look["height"] // scale
    ) or video[0]["codec_name"] != "h264" or Fraction(video[0]["avg_frame_rate"]) != look["fps"] or (
        int(video[0].get("nb_frames", 0)) != frames
    ):
        raise ValueError("画幅、帧率、帧数或编码偏离制作规格")
    if preview:
        if audio:
            raise ValueError("静音预演意外包含音轨")
    elif (len(audio) != 1 or audio[0]["codec_name"] != "aac" or audio[0]["channels"] != 2
          or audio[0]["sample_rate"] != "48000"
          or abs(float(audio[0]["duration"]) - frames / look["fps"]) > 1 / look["fps"]):
        raise ValueError("请检查 48 kHz 双声道混音长度和格式")


def _compose(folder, job, wav, movie):
    from PIL import Image

    look = job["profile"]
    scale = 2 if job["preview"] else 1
    for i, n in enumerate(job["samples"]):
        plate = folder / f"{n:06}.jpg"
        with Image.open(plate) as im:
            if im.size != (look["width"] // scale, look["height"] // scale):
                raise ValueError(f"Unexpected native plate size at frame {n}")
            im.verify()
        end = job["samples"][i+1] if i+1 < len(job["samples"]) else job["frames"]
        for hold in range(n+1, end):
            os.link(plate, folder / f"{hold:06}.jpg")
    audio = [] if job["preview"] else ["-i", str(wav), "-c:a", "aac", "-b:a", "192k"]
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-framerate", str(look["fps"]),
                    "-i", str(folder / "%06d.jpg"), *audio, "-c:v", "libx264", "-crf", "15",
                    "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-pix_fmt", "yuv420p",
                    "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709",
                    "-movflags", "+faststart", str(movie)], check=True)
    verify_video(movie, look, job["frames"], preview=job["preview"])


def produce(root, board, *, preview=False):
    from .editorial import before_preview, require
    from . import proofs, refine

    job = dict(plan(board), preview=preview)
    build = root / "build/series"
    wav = root / "build/mix.wav"
    with _lock(root), refine.production_slot(root):
        version = _version(root, board)
        if not preview:
            _reviewed(root, version)
            require(root, board, "preview")
            import soundfile as sf

            if not wav.is_file():
                raise ValueError("请提供本集 48 kHz 双声道 build/mix.wav")
            info = sf.info(wav)
            if (info.channels, info.samplerate, info.frames) != (
                2, 48000, job["frames"] * 48000 // job["profile"]["fps"]
            ):
                raise ValueError("混音长度、声道或采样率与本集不符")
        else:
            before_preview(root, board)
        if preview:
            refine.automatic(root, board)
            version = _version(root, board)
        changes = refine.adjustments(root, board, _source(root, board))
        if changes:
            job["adjustments"] = [dict(start=a, end=b, patch=changes[k])
                                  for k, (a, b) in proofs.windows(board).items() if k in changes]
        build.mkdir(exist_ok=True)
        name = "preview" if preview else "candidate"
        out = build / f"{name}.mp4"
        # Estimate temporary JPEG plates and the encoded movie separately from the trial budget.
        pixels = job["profile"]["width"] * job["profile"]["height"] // (4 if preview else 1)
        proofs.require_space(root, pixels * len(job["samples"]))
        with TemporaryDirectory(dir=build) as work:
            folder = Path(work)
            path = folder / "job.json"
            save(path, job)
            _engine(build / f"{name}.log", WORKER, [path], blend=root / "scene.blend")
            temp = folder / out.name
            _compose(folder, job, wav, temp)
            if version != _version(root, board):
                raise ValueError("渲染期间分镜或场景发生变化，请重试")
            temp.replace(out)
            save(build / f"{name}.json", dict(version=version, movie=digest(out)))
    return out
