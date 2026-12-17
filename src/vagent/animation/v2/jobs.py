"""Schedule an independently reproducible shot. The cache is shared across episodes."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from functools import lru_cache

from .cache import CURLY, HERE, fingerprint, image_key, record, save, valid

# Explicit dependency graph keeps unrelated adapters and mixes out of the image key.
BASE = ("cache", "asset_loader", "assets", "measure", "blender_job")
RIG = (
    "kit",
    "cast",
    "studio",
    "feather",
    "felt",
    "film_stage",
    "ep01_slice",
    "water_scene",
    "reversal",
    "reunion",
)
SCENES = {
    "studio_pose": (),
    "performance_demo": ("performance", "acting"),
    "physics_demo": ("physics", "contact"),
    "rebound": ("physics", "contact", "performance", "acting", "timing"),
    "polish": ("physics", "performance", "acting", "support", "contact"),
    "guest": ("physics", "performance", "acting", "timing", "visitors"),
}


@lru_cache
def engine():
    return subprocess.check_output(
        ["blender", "--version"], stderr=subprocess.DEVNULL, text=True
    ).splitlines()[0]


def visuals(scene):
    """Blender receives no mix events. Changes to camera or acting still invalidate the shot."""
    if "plan" not in scene:
        return scene
    return dict(scene, plan={k: v for k, v in scene["plan"].items() if k != "audio"})


def sources_for(adapter):
    return [HERE / (n + ".py") for n in (*BASE, adapter, *SCENES[adapter])] + [
        CURLY / (n + ".py") for n in RIG
    ]


def measured(folder, frame, key, width):
    path, jpg = record(folder, frame)
    if path.is_symlink() or jpg.exists():
        return False
    try:
        row = json.loads(path.read_text())
        return (
            row["frame"] == frame
            and row["key"] == key
            and row["sha256"] is None
            and row["size"] == [width, width * 16 // 9]
            and isinstance(row["measurement"], dict)
            and row["metrics_hash"] == fingerprint(row["measurement"])
        )
    except (ValueError, OSError, TypeError, KeyError):
        return False


def draw(root: Path, scene: dict, *, width: int, samples=3, indices=None, measure_only=False, threads=7):
    from .assets import verify

    root = root.resolve()
    library = root / "library"
    lock = verify(library)
    if scene["adapter"] not in SCENES or type(scene["frames"]) != int or scene["frames"] <= 0:
        raise ValueError("Unknown or empty shot")
    if width % 9 or not 90 <= width <= 2160 or not 1 <= samples <= 128:
        raise ValueError("Invalid sampling profile")
    for asset in scene.get("requires", []):
        if asset not in lock["ids"]:
            raise ValueError(f"Missing asset {asset}")
    scene = visuals(scene)
    sources = sources_for(scene["adapter"])
    complete = measured if measure_only else valid
    options = dict(width=width, samples=samples, measure_only=measure_only, engine=engine())
    key = image_key(scene, lock["digest"], options, sources)
    folder = root / "build" / "cache" / key
    folder.mkdir(parents=True, exist_ok=True)
    ticks = list(range(scene["frames"])) if indices is None else sorted(set(indices))
    if not ticks or ticks[0] < 0 or ticks[-1] >= scene["frames"]:
        raise ValueError("Out of range frame")
    missing = [f for f in ticks if not complete(folder, f, key, width)]
    if not (folder / "binding.json").is_file() and not missing:
        missing = [ticks[0]]
    if missing:
        job = dict(
            key=key,
            lock=lock["digest"],
            library=str(library),
            folder=str(folder),
            scene=scene,
            indices=missing,
            **options,
        )
        save(folder / "job.json", job)
        with (folder / "blender.log").open("a") as log:
            print(
                f"{scene['adapter']} {width}px, {len(missing)}/{len(ticks)} frames queued, {folder}",
                flush=True,
            )
            run = subprocess.run(
                [
                    "blender",
                    "-b",
                    "--factory-startup",
                    "--disable-autoexec",
                    "-t",
                    str(threads),
                    "--python-exit-code",
                    "3",
                    "-P",
                    str(HERE / "blender_job.py"),
                    "--",
                    str(folder / "job.json"),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        if run.returncode:
            raise RuntimeError((folder / "blender.log").read_text()[-1600:])
    if any(not complete(folder, f, key, width) for f in ticks):
        raise ValueError(f"Output validation failed in {folder}")
    binding = json.loads((folder / "binding.json").read_text())
    if binding["digest"] != lock["digest"]:
        raise ValueError("Unexpected character version")
    images = [] if measure_only else [record(folder, f)[1] for f in ticks]
    rows = [json.loads(record(folder, f)[0].read_text())["measurement"] for f in ticks]
    return (
        images,
        rows,
        dict(
            key=key,
            adapter=scene["adapter"],
            profile=options,
            frames=ticks,
            requested=len(missing),
            binding=binding,
        ),
    )
