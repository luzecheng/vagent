"""Blender entry point and atomic per-frame handoff. Only standard library imports here."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

SCHEMA = "vagent-series-plate-v1"


def checkpoint(cache, frame, key, jpg):
    """Only commit a plate once the render and its camera context have succeeded."""
    dest = cache / f"{frame:06}.jpg"
    meta = dest.with_suffix(".json")
    if jpg.is_symlink() or dest.is_symlink() or meta.is_symlink() or cache.resolve() != cache:
        raise ValueError("底片缓存不允许符号链接")
    data = jpg.read_bytes()
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError(f"第 {frame} 帧 JPEG 不完整")
    row = dict(schema=SCHEMA, frame=frame, key=key, sha256=hashlib.sha256(data).hexdigest())
    # Replacement order is significant. A crash between the two commits must
    # leave either the same image or a checksum mismatch on the next open.
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        stage = Path(temp) / dest.name
        os.link(jpg, stage)
        record = stage.with_suffix(".json")
        record.write_text(json.dumps(row), encoding="utf-8")
        stage.replace(dest)
        record.replace(meta)


def inspect_scene(manifest):
    import bpy

    # Ignore Blender's bundled brush catalogue. It is unrelated to baked geometry.
    bundled = Path(bpy.utils.resource_path("LOCAL")) / "datafiles/assets/brushes"
    paths = set()
    for name in bpy.utils.blend_paths(absolute=True, packed=False):
        path = Path(name)
        # Blender can save its built-in brush as a relative reference. Moving
        # the whole episode then leaves that unused catalogue path dangling.
        if path.is_relative_to(bundled) or (
            path.parts[-4:-1] == ("datafiles", "assets", "brushes")
            and not path.exists() and (bundled / path.name).is_file()
        ):
            continue
        if name:
            paths.add(str(path))
    dynamic = any(im.source in ("SEQUENCE", "TILED") and not im.packed_file for im in bpy.data.images)
    version = bpy.app.build_hash.decode("ascii", "replace")
    with manifest.open("x", encoding="utf-8") as stream:
        json.dump(dict(paths=sorted(paths), dynamic=dynamic, build=version,
                       device=bpy.context.scene.cycles.device), stream)


def render(path):
    import bpy

    job = json.loads(path.read_bytes())
    config = job["checkpoint"]
    cache = Path(config["directory"])
    (path.parent / "worker-started").touch()
    with Path(bpy.data.filepath).open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != config["scene_sha256"]:
            raise ValueError("载入时场景版本已变更")
    # Projects may pin their own series_plates.py and camera implementation.
    # Keep their configure/install_stage, absolute frame seeking and patch checks.
    main = runpy.run_path(config["worker"])["main"]
    patch_camera = main.__globals__["camera_patch"]

    @contextmanager
    def checked_camera(scene, patch):
        n = scene.frame_current - 1
        if shutil.disk_usage(cache).free < config["floor"]:
            raise RuntimeError("底片渲染期间磁盘余量不足，已保留续渲进度")
        with patch_camera(scene, patch):
            yield
        if scene.frame_current != n + 1:
            raise ValueError(f"拍摄期间切换了帧号 {n}")
        checkpoint(cache, n, config["keys"][str(n)], path.parent / f"{n:06}.jpg")

    main.__globals__["camera_patch"] = checked_camera
    main(path)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    if args[0] == "inspect":
        inspect_scene(Path(args[1]))
    else:
        render(Path(args[0]))
