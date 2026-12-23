"""Metal participates in the Animation Studio picture, review and delivery lifecycle."""

from __future__ import annotations

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from ...delivery import _inside
from ...qa.motion import digest, fingerprint
from ...qa.review_evidence import require_video_review
from .. import proofs, refine, series, series_cache, series_render, series_review, series_space
from ..cinema_v3.workflow import _lock
from ..v2.cache import save
from . import driver, scene


def checked_root(folder):
    root = refine._validate_project(folder)
    for name in ("build/series/preview.mp4", "build/series/preview.json", "build/series/review.json",
                 "build/cover.jpg", "build/board.json",
                 "build/mix.wav", "review.json", "studio.html", "animation_zh.mp4", "animation_en.mp4"):
        _inside(root, name)
    return root


def version(root, board):
    current = scene.validate(series.read(_inside(root, "animation.json")))
    if current != scene.validate(board):
        raise ValueError("Metal 分镜已更改，请重新预演")
    return fingerprint([current, driver.identity()])


def verify_cut(root, movie):
    """Reject a stale final even if that exact MP4 previously passed audiovisual review."""
    root = checked_root(root)
    board = scene.validate(series.read(root / "animation.json"))
    lang = board["lang"]
    path = root / f"animation_{lang}.mp4"
    receipt = series.read(root / "rendered.json")
    if (Path(movie).absolute() != path or not path.is_file() or receipt.get("movie") != path.name
            or receipt.get("movie_sha256") != digest(path) or receipt.get("version") != version(root, board)
            or any(receipt.get(k) != v for k, v in board.items())):
        raise ValueError("Metal 成片与当前分镜或渲染记录不一致，请重新渲染")
    binding = receipt.get("binding")
    if not isinstance(binding, dict):
        raise ValueError("缺少 Metal 预审记录")
    proxy = _inside(root, f"build/series/preview_audio_{lang}.mp4")
    series_review.check_unchanged(root, board, proxy, binding)
    require_video_review(root, proxy, lang, stage="preview", binding=binding)


def _keys(board, job, stage):
    # An edit to one shot must not invalidate later shots on an unchanged timeline.
    keys, spans = {}, {}
    first = 0
    engine = driver.identity()
    for shot in board["shots"]:
        stop = first + shot["frames"]
        spans[shot["id"]] = range(first, stop)
        visual = {k: v for k, v in shot.items() if k != "text"}
        token = fingerprint([engine, stage, job["profile"], first, visual])
        for n in range(first, stop):
            keys[n] = fingerprint([token, n])
        first = stop
    return keys, spans


def _plates(root, board, job, folder, stage, force_shots):
    keys, spans = _keys(board, job, stage)
    cache, _, todo, size, usage = series_cache.schedule_plates(
        root, job, folder, stage, keys, spans, force_shots=force_shots,
    )
    if todo:
        driver.draw(board, job["preview"], todo, keys, cache, folder, size, usage["reserved_bytes"])


def previs(project, work, raw, *, first, stop, width, height, fps):
    """One Studio interval using the authored clock. No preview or release receipt is issued."""
    root = checked_root(project)
    board = scene.validate(series.read(root / "animation.json"))
    if (type(first) is not int or type(stop) is not int
            or not 0 <= first < stop <= sum(s["frames"] for s in board["shots"])
            or stop - first > 3600 or fps != board["fps"]
            or any(type(d) is not int or d % 2 or not 64 <= d <= 4096 for d in (width, height))):
        raise ValueError("无效的 Metal 区间、帧率或画幅")
    with refine.production_slot(root):
        proofs.require_space(root, (stop - first) * (width * height * 2 + 4096))
        pending = list(range(first, stop))
        # This custom-sized take must not evict or overwrite approved preview plates.
        plate_dir = work / "plates"
        plate_dir.mkdir()
        view = dict(board, width=width, height=height)
        seed = fingerprint([driver.identity(), view])
        keys = {n: fingerprint([seed, n]) for n in pending}
        driver.draw(view, False, pending, keys, plate_dir, work, (width, height), 1024**3)
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-framerate", str(fps),
            "-start_number", str(first), "-i", str(work / "%06d.jpg"), "-frames:v", str(stop - first),
            "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(raw),
        ], check=True, timeout=300)


def produce(folder, board, *, preview=False, force_shots=()):
    from ...qa.motion_review import prepare, write_checks
    from ...qa.v2.prop_preflight import plan_path
    from ...studio.production import observe
    from .viewer import write_viewer

    root = checked_root(folder)
    board = scene.validate(board)
    if set(force_shots) - {s["id"] for s in board["shots"]}:
        raise ValueError("重渲镜号不在 Metal 分镜内")
    job = dict(scene.plan(board), preview=preview)
    lang = board["lang"]
    stage = "preview" if preview else "candidate"
    build = root / "build/series"
    out = build / "preview.mp4" if preview else root / f"animation_{lang}.mp4"
    with _lock(root), refine.production_slot(root):
        build.mkdir(exist_ok=True)
        source = version(root, board)
        if plan_path(root, board):
            raise ValueError("Metal 不支持 Blender 道具交互实测，请保留该工程原有的 Blender 流程")
        prepare(root, board)
        if not preview:
            proxy, binding = series_review._prepare_locked(root, board, job, source)
            series_review.require_approval(root, proxy, binding)
            series_review.check_unchanged(root, board, proxy, binding)
        with series_space.managed(root, stage), TemporaryDirectory(dir=build) as tmp:
            work = Path(tmp)
            _plates(root, board, job, work, stage, force_shots)
            pixels = board["width"] * board["height"] // (4 if preview else 1)
            proofs.require_space(root, (pixels * job["frames"] + 5) // 6)
            film = work / out.name
            series_render._compose(work, job, root / "build/mix.wav", film)
            if not preview:
                write_checks(root, board, movie=film, candidate=out.name)
                series_review.check_unchanged(root, board, proxy, binding)
            if version(root, board) != source:
                raise ValueError("Metal 渲染期间分镜或引擎已变更，已保留上一版本")
            sha = digest(film)
            film.replace(out)
            if preview:
                save(build / "preview.json", dict(version=source, movie=sha))
            else:
                save(root / "rendered.json", dict(board, movie=out.name, movie_sha256=sha,
                                                  version=source, binding=binding))
                save(root / "review.json", dict(file=out.name, sha256=sha, lang=lang, preview=False,
                                                frames=job["frames"], bytes=out.stat().st_size))
            # Do not share a mutable cover file with the plate cache.
            cover = work / f"{job['frames'] // 2:06}.jpg"
            (work / "cover.jpg").write_bytes(cover.read_bytes())
            (work / "cover.jpg").replace(root / "build/cover.jpg")
            write_viewer(root, board, out)
    if not preview:
        observe(root, out, lang)
    return out

