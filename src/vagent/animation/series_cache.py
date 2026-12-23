"""Verified native series plates, independent of audio, archive and final approval."""
from __future__ import annotations

from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from ..qa.motion import digest, fingerprint
from . import plate_worker, series_space
from .proofs import windows
from .v2.cache import save

WRAPPER = Path(plate_worker.__file__).resolve()


@lru_cache(maxsize=12)
def _inspect(scene, scene_hash, executable, wrapper_hash):
    """Only inventory external references. Never evaluate a project's Python scripts."""
    from .cinema_v3.workflow import _engine

    with scene.open("rb") as stream:
        header = stream.read(7)
    if not header.startswith((b"BLENDER", b"\x28\xb5\x2f\xfd", b"\x1f\x8b")):
        # Non-native render drivers have no Blender datablocks to enumerate.
        return dict(paths=[], device="external", build=executable, dynamic=False)
    with TemporaryDirectory() as tmp:
        manifest = Path(tmp) / "references.json"
        try:
            _engine(Path(tmp) / "inspect.log", WRAPPER, ["inspect", manifest], blend=scene)
        except RuntimeError as exc:
            raise RuntimeError(f"无法读取场景依赖，请检查 Blender 和 {scene.name}") from exc
        return json.loads(manifest.read_bytes())


def _inventory(root, scene_hash, scene_name):
    binary = shutil.which("blender")
    executable = (os.path.realpath(binary), os.stat(binary).st_mtime_ns) if binary else ()
    return _inspect(root / scene_name, scene_hash, executable, digest(WRAPPER))


def references(root, scene_hash, scene_name="scene.blend"):
    """Rehash assets even when the .blend path and file size have not changed."""
    info = _inventory(root, scene_hash, scene_name)
    assets = {}
    reusable = not info["dynamic"]
    for name in info["paths"]:
        path = Path(name)
        if path.suffix.lower() == ".wav":
            # The baked scene can still point to the assembly workstation's audio.
            # The real mix is bound separately by series_review before encoding.
            continue
        if path.parent == root / "build" and path.suffix == ".pc2":
            continue  # The pre-existing version includes these.
        if (not path.is_absolute() or path.name.startswith(".env") or not path.is_file()
                or path.resolve().name.startswith(".env")
                or path.suffix.lower() not in {
                    ".blend", ".pc2", ".abc", ".mdd", ".vdb", ".hdr", ".exr", ".png",
                    ".jpg", ".jpeg", ".tif", ".tiff", ".tga", ".webp", ".ttf", ".otf",
                    ".bmp", ".svg", ".mov", ".mp4", ".ies", ".bin"}):
            reusable = False
            continue
        assets[name] = digest(path)
    return assets, (info["build"], info["device"]), reusable


def with_legacy_audio(root, items):
    """Read existing v1 receipts from workers that included WAVs in the scene hash."""
    tracks = {}
    for name in _inventory(root, items[4], "scene.blend")["paths"]:
        path = Path(name)
        if path.suffix.lower() != ".wav":
            continue
        if (not path.is_absolute() or path.name.startswith(".env") or not path.is_file()
                or path.resolve().name.startswith(".env")):
            return None
        tracks[name] = digest(path)
    if not tracks:
        return None
    if isinstance(items[-1], dict):
        return [*items[:-1], {**items[-1], **tracks}]
    return [*items, tracks]


def bind_shots(project, shots, filename):
    """Validate the entire proposed edit before replacing the project binding."""
    from ..delivery import _inside
    from . import refine, series, series_render
    from .cinema_v3.workflow import _lock

    root = refine._validate_project(project)
    with _lock(root), refine.production_slot(root):
        board = series.cinema_edit(root, series.read(root / "animation.json"))
        series.plan(board)
        path = _inside(root, "shot_scenes.json")
        base = digest(root / "scene.blend")
        data = series.read(path) if path.exists() else {"shots": {}}
        mapping = data.get("shots")
        if not isinstance(mapping, dict):
            raise ValueError("shot_scenes.json 缺少镜头映射")
        if not shots or set(shots) - windows(board).keys():
            raise ValueError("修订镜号不在本集分镜内")
        if filename is None:
            for shot in shots:
                mapping.pop(shot, None)
        if not mapping:
            data["base_sha256"] = base
        if filename is not None:
            mapping.update(dict.fromkeys(shots, filename))
        updated = shot_scenes(root, board, base, data=data)
        carry = {}
        if (root / refine.ACTIVE).is_file():
            try:
                items, _, _, previous = series_render._source_parts(root, board)
            except (ValueError, OSError, RuntimeError):
                # Clearing an obsolete or missing scene must still be possible.
                if filename is not None:
                    raise
            else:
                if previous != updated:
                    source = series_render._picture_source(items, previous)
                    patches = refine.adjustments(root, board, source)
                    carry = {k: v for k, v in patches.items() if previous.get(k) == updated.get(k)}
        save(path, data)
        if carry:
            refine._activate(root, series_render._picture_source(items, updated), carry, manual=False)


def shot_scenes(root, board, scene_hash, *, data=None):
    """A complete, alternate .blend may replace only the explicitly listed shot windows."""
    from ..delivery import _inside
    from ..qa.v2.prop_preflight import plan_path
    from .series import read

    if data is None:
        path = _inside(root, "shot_scenes.json")
        if not path.exists():
            return {}
        data = read(path)
    mapping = data.get("shots")
    if mapping == {}:
        return {}
    if data.get("base_sha256") != scene_hash:
        raise ValueError("镜头修订与主场景版本不匹配，请先核对 scene.blend")
    if not isinstance(mapping, dict) or mapping.keys() - windows(board).keys():
        raise ValueError("shot_scenes.json 含无效镜号")
    if mapping and plan_path(root, board):
        raise ValueError("道具交互实测绑定单个场景，请在主场景修订并重新实测")
    result = {}
    inspected = {}
    for shot, name in mapping.items():
        if (not isinstance(name, str) or Path(name).name != name or not name.endswith(".blend")
                or name == "scene.blend" or name.startswith(".") or not _inside(root, name).is_file()):
            raise ValueError(f"镜头 {shot} 需要工程根目录中的独立 .blend 文件")
        if name not in inspected:
            sha = digest(root / name)
            assets, renderer, reusable = references(root, sha, name)
            if not reusable:
                raise ValueError(f"镜头 {shot} 存在无法核对的外部资源，请先打包或烘焙资源")
            inspected[name] = dict(name=name, sha256=sha, assets=assets, renderer=renderer)
        result[shot] = inspected[name]
    return result


def plate_keys(root, board, job, changes, *, legacy=False):
    from .series_render import _source_parts

    items, renderer, reusable, scenes = _source_parts(root, board)
    if legacy:
        items = with_legacy_audio(root, items)
        if items is None:
            return None
    # Edits to a single shot are local only with identical baked geometry, timing,
    # sampling cadence, render settings, external dependencies and worker code.
    common = [{k: v for k, v in doc.items() if k != "shots"} for doc in items[:2]]
    base = fingerprint([plate_worker.SCHEMA, common, items[2:], renderer,
                        job["preview"], digest(WRAPPER)])
    spans = windows(board)
    by_shot = {}
    keys = {}
    for shot in board["shots"]:
        name = shot["id"]
        a, b = spans[name]
        key = fingerprint([base, shot, a, b, changes.get(name, {}), scenes.get(name)])
        by_shot[name] = [n for n in job["samples"] if a <= n < b]
        for n in by_shot[name]:
            keys[n] = fingerprint([key, n])
    if list(keys) != job["samples"]:
        raise ValueError("镜头采样与分镜不一致")
    return keys, by_shot, reusable, scenes, items[4]


def _valid_image(jpg, size):
    from PIL import Image

    try:
        if jpg.is_symlink() or not jpg.is_file():
            return False
        with Image.open(jpg) as im:
            if im.format != "JPEG" or im.size != size:
                return False
            im.load()
        return True
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        return False


def valid(cache, n, key, size):
    jpg = cache / f"{n:06}.jpg"
    record = jpg.with_suffix(".json")
    if jpg.is_symlink() or record.is_symlink():
        raise ValueError("底片或校验记录不能是符号链接")
    try:
        if not record.is_file() or record.stat().st_size > 65536 or not jpg.is_file():
            return False
        row = json.loads(record.read_bytes())
        return (isinstance(row, dict) and row.get("schema") == plate_worker.SCHEMA
                and row.get("frame") == n and row.get("key") == key
                and row.get("sha256") == digest(jpg) and _valid_image(jpg, size))
    except (OSError, ValueError, RecursionError):
        return False


def schedule_plates(root, job, folder, stage, keys, by_shot, *, force_shots=(), reusable=True,
                    legacy=None):
    """Reserve disk and link only matching plates. Both native backends share the same budget."""
    cache = series_space.directory(root, stage, create=True)
    if cache.stat().st_dev != folder.stat().st_dev:
        raise ValueError("底片缓存与工程需位于同一磁盘")
    scale = 2 if job["preview"] else 1
    size = tuple(job["profile"][k] // scale for k in ("width", "height"))
    hits = set()
    legacy_keys = None
    for shot, samples in by_shot.items():
        for n in samples:
            if not reusable or shot in force_shots:
                continue
            if valid(cache, n, keys[n], size):
                hits.add(n)
                continue
            if legacy is None or not (cache / f"{n:06}.json").is_file():
                continue
            if legacy_keys is None:
                prior = legacy()
                legacy_keys = prior[0] if prior else {}
            if legacy_keys and valid(cache, n, legacy_keys[n], size):
                hits.add(n)
    todo = [n for n in job["samples"] if n not in hits]
    usage = series_space.reserve(root, stage, keep=hits, missing=len(todo),
                                 pixels=size[0] * size[1], frames=job["frames"])
    for n in hits:
        file = cache / f"{n:06}.jpg"
        os.link(file, folder / file.name)
    schedule = dict(stage=stage, samples=len(keys), reused=len(hits), missing=len(todo),
                    evicted=usage["evicted_frames"], cacheable=reusable,
                    shots={k: dict(reused=sum(n in hits for n in v), total=len(v))
                           for k, v in by_shot.items()})
    save(folder.parent / f"{stage}_cache.json", schedule)
    print(f"[{stage}] 底片复用 {len(hits)}/{len(keys)}，待渲 {len(todo)}，"
          f"回收 {usage['evicted_frames']} 张", file=sys.stderr, flush=True)
    return cache, hits, todo, size, usage


def render(root, board, job, changes, folder, stage, worker, engine, *, force_shots=()):
    """Link verified hits and ask the worker for only missing absolute samples."""
    inputs = plate_keys(root, board, job, changes)
    keys, by_shot, reusable, scenes, base_sha = inputs
    cache, hits, todo, size, usage = schedule_plates(
        root, job, folder, stage, keys, by_shot, force_shots=force_shots, reusable=reusable,
        legacy=lambda: plate_keys(root, board, job, changes, legacy=True),
    )
    groups = {}
    for shot, samples in by_shot.items():
        data = scenes.get(shot, dict(name="scene.blend", sha256=base_sha))
        groups.setdefault((data["name"], data["sha256"]), []).extend(n for n in samples if n not in hits)
    if not todo:
        return
    try:
        for (name, sha), pending in groups.items():
            if pending:
                _draw(root / name, sha, pending, keys, cache, folder, worker, engine,
                      stage, job, size, usage, reusable)
    finally:
        # Revalidate even after a worker error. Otherwise a change while Blender
        # opens the file could put version B's images under version A's keys.
        try:
            stable = inputs == plate_keys(root, board, job, changes)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            stable = False
        if not stable:
            for n in todo:
                jpg = cache / f"{n:06}.jpg"
                source = folder / jpg.name
                if (cache.resolve() == cache and not jpg.is_symlink() and source.is_file()
                        and jpg.is_file() and source.samefile(jpg)):
                    jpg.with_suffix(".json").unlink(missing_ok=True)
                    jpg.unlink()
    if not stable:
        raise ValueError("渲染期间分镜或场景发生变化，已撤销本次新增底片，请重新预审")


def _draw(scene, sha, todo, keys, cache, folder, worker, engine, stage, job, size, usage, reusable):
    path = folder / "job.json"
    log = folder.parent / f"{stage}.log"
    if not reusable:
        print("存在无法核对的外部依赖，本次完整渲染且不保存底片。", file=sys.stderr)
        save(path, dict(job, samples=todo))
        engine(log, worker, [path], blend=scene)
        return
    config = dict(worker=str(worker.resolve()), directory=str(cache), scene_sha256=sha,
                  floor=usage["reserved_bytes"], keys={str(n): keys[n] for n in todo})
    save(path, dict(job, samples=todo, checkpoint=config))
    try:
        engine(log, WRAPPER, [path], blend=scene)
    finally:
        # Standalone drivers that write complete plates without Blender's callback.
        # Never salvage a Blender frame that failed the post-render camera check.
        if not (folder / "worker-started").exists():
            for n in todo:
                jpg = folder / f"{n:06}.jpg"
                if _valid_image(jpg, size):
                    plate_worker.checkpoint(cache, n, keys[n], jpg)
    if (folder / "worker-started").exists():
        for n in todo:
            if not valid(cache, n, keys[n], size):
                raise RuntimeError(f"第 {n} 帧底片未完整写入，已保留其他帧，请续渲")
