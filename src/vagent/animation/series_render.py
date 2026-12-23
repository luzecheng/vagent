"""Local silent cut and native Cycles picture review. Episode finishing stays separate."""
from __future__ import annotations

from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .cinema_v3.workflow import _engine, _lock
from .metal import selected as is_metal
from .series import cinema_edit, plan, read
from ..qa.motion import digest, fingerprint
from .v2.cache import save

WORKER = Path(__file__).with_name("series_plates.py")


def _source_parts(root, board):
    from .series_cache import references, shot_scenes

    scene = root / "scene.blend"
    if not scene.is_file():
        raise ValueError("请先按本集分镜装配角色、动作和镜头，保存为 scene.blend")
    doc = read(root / "animation.json")
    if cinema_edit(root, doc) != board:
        raise ValueError("本集分镜已变更，请重新检查")
    from .lookdev import LOOKDEV_REL, SPEC_NAME, load_active_lookdev

    caches = {p.name: digest(p) for p in (root / "build").glob("*.pc2")}
    scene_sha = digest(scene)
    items = [doc, board, plan(board), caches, scene_sha, digest(WORKER),
             digest(WORKER.with_name("series_blender.py")),
             digest(WORKER.with_name("proof_blender.py"))]
    if load_active_lookdev(root) is not None:
        items.append(digest(root / LOOKDEV_REL / SPEC_NAME))
    assets, renderer, reusable = references(root, scene_sha)
    if assets:
        items.append(assets)
    return items, renderer, reusable, shot_scenes(root, board, scene_sha)


def _picture_source(items, scenes):
    return fingerprint([*items, scenes] if scenes else items)


def _source(root, board):
    items, _, _, scenes = _source_parts(root, board)
    return _picture_source(items, scenes)


def _version(root, board):
    if is_metal(board):
        from .metal.pipeline import version
        return version(root, board)
    from .refine import adjustments

    source = _source(root, board)
    return fingerprint([source, adjustments(root, board, source)])


def _legacy_preview(root, version, recorded):
    """Accept an in-flight silent cut only when the sole difference was a WAV reference."""
    if is_metal(read(root / "animation.json")):
        return False
    from .series_cache import with_legacy_audio

    board = cinema_edit(root, read(root / "animation.json"))
    items, _, _, scenes = _source_parts(root, board)
    if scenes or version != fingerprint([fingerprint(items), {}]):
        return False
    prior = with_legacy_audio(root, items)
    return bool(prior and recorded == fingerprint([fingerprint(prior), {}]))


def _preview(root, version):
    build = root / "build/series"
    cut = build / "preview.mp4"
    path = build / "preview.json"
    movie = digest(cut) if cut.is_file() else None
    receipt = read(path) if path.is_file() else {}
    if (not movie or receipt.keys() != {"version", "movie"} or receipt["movie"] != movie
            or (receipt["version"] != version and not _legacy_preview(root, version, receipt["version"]))):
        raise ValueError("缺少匹配的静音预演，或分镜、场景已改变，请重新 animation preview")
    return movie


def record_review(root, board, note):
    """Store an editor's observation, never infer a reaction from metadata."""
    if not note.strip():
        raise ValueError("请记录静音审看时看懂的因果、表演或笑点")
    if is_metal(board):
        from .metal.pipeline import checked_root
        root = checked_root(root)
    with _lock(root):
        version = _version(root, board)
        movie = _preview(root, version)
        save(root / "build/series/review.json", dict(version=version, movie=movie, note=note.strip()))


def _reviewed(root, version):
    movie = _preview(root, version)
    path = root / "build/series/review.json"
    review = read(path) if path.is_file() else {}
    if (review.get("version") != version or review.get("movie") != movie
            or not isinstance(review.get("note"), str) or not review["note"].strip()):
        raise ValueError("请静音审看本次预演，修改不清楚的段落，通过后用 animation direction PROJECT --review 记录")
    return movie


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
            im.load()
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


def produce(root, board, *, preview=False, force_shots=()):
    from .editorial import before_preview
    from . import proofs, refine, series_cache, series_review, series_space
    from ..qa.motion_review import prepare, write_checks
    from ..qa.v2.prop_preflight import gate

    if is_metal(board):
        from .metal.pipeline import produce as produce_metal
        return produce_metal(root, board, preview=preview, force_shots=force_shots)
    root = refine._validate_project(root)
    job = dict(plan(board), preview=preview)
    if force_shots and set(force_shots) - proofs.windows(board).keys():
        raise ValueError("重渲镜号不在本集分镜内")
    build = root / "build/series"
    wav = root / "build/mix.wav"
    with _lock(root), refine.production_slot(root):
        version = _version(root, board)
        prepare(root, board)
        if preview:
            before_preview(root, board)
        else:
            proxy, binding = series_review._prepare_locked(root, board, job, version)
        gate(root, board, "scene.blend", preview=preview)
        if preview:
            refine.automatic(root, board)
            version = _version(root, board)
        else:
            series_review.require_approval(root, proxy, binding)
        changes = refine.adjustments(root, board, _source(root, board))
        if changes:
            job["adjustments"] = [dict(start=a, end=b, patch=changes[k])
                                  for k, (a, b) in proofs.windows(board).items() if k in changes]
        from .lookdev import load_active_lookdev

        active_lookdev = load_active_lookdev(root)
        if active_lookdev is not None:
            job["lookdev"] = active_lookdev
        build.mkdir(exist_ok=True)
        name = "preview" if preview else "candidate"
        out = build / f"{name}.mp4"
        with series_space.managed(root, name), TemporaryDirectory(dir=build) as work:
            folder = Path(work)
            if not preview:
                series_review.check_unchanged(root, board, proxy, binding)
            series_cache.render(root, board, job, changes, folder, name, WORKER, _engine, force_shots=force_shots)
            if not preview:
                series_review.check_unchanged(root, board, proxy, binding)
            pixels = job["profile"]["width"] * job["profile"]["height"] // (4 if preview else 1)
            proofs.require_space(root, (pixels * job["frames"] + 5) // 6)
            temp = folder / out.name
            _compose(folder, job, wav, temp)
            if preview and version != _version(root, board):
                raise ValueError("渲染期间分镜或场景发生变化，请重试")
            if not preview:
                series_review.check_unchanged(root, board, proxy, binding)
                write_checks(root, board, movie=temp, alternate=True, candidate="build/series/candidate.mp4")
            temp.replace(out)
            save(build / f"{name}.json", dict(version=version, movie=digest(out)))
    if not preview:
        from ..studio.production import observe

        observe(root, out, binding["lang"])
    return out
