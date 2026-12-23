"""Portable Cinema project, original character release and native ungraded plates."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from ..v2.assets import verify as verify_assets
from .project import HERE, REPO

PROJECT = ("animation.json", "AfterRain.blend", "animation_zh.mp4", "rendered.json",
           "review.json", "studio.html", "shots.jpg", "build/cover.jpg", "build/frame-0001.jpg",
           "build/mix.wav", "build/bake.json", "build/contacts.json", "build/board.json",
           "build/poses/scene.json", "build/frames/manifest.json")


def _files(root, board, library):
    """Use an explicit list so private workstation state is never part of a handoff."""
    from ...qa.v2.prop_preflight import archive_files
    for name in (*PROJECT, *archive_files(root)):
        yield root, name, "project"
    for frame in range(board.frames):
        for ext in ("jpg", "sha256"):
            yield root, f"build/frames/f{frame:04d}.{ext}", "project"
        yield root, f"build/poses/f{frame:04d}.json", "project"
    lock = json.loads((library / "assets.lock.json").read_text())
    for name in ("assets.lock.json", *sorted(lock["files"])):
        yield library, name, "library"
    for script in sorted(HERE.glob("*.py")):
        yield HERE, script.name, "source/cinema_v3"
    for name in ("docs/cinema-v3.md", "examples/animation/cinema-v3/after-rain.json",
                 "examples/animation/cinema-v3/winter.json"):
        yield REPO, name, "source"


def package(root: Path, board, library: Path):
    verify_assets(library, board.asset_lock)
    hashes = {}
    with TemporaryDirectory(dir=root/"build",prefix=".pack-") as scratch:
        tmp = Path(scratch) / "Cinema.zip"
        with ZipFile(tmp, "w", ZIP_DEFLATED, compresslevel=1) as output:
            for parent, name, group in _files(root, board, library):
                path = parent / name
                if path.resolve() != path or not path.is_file() or not path.is_relative_to(parent):
                    raise ValueError(f"Unexpected or missing file {name}")
                key = group + "/" + name
                data = path.read_bytes()
                hashes[key] = hashlib.sha256(data).hexdigest()
                output.writestr(key, data)
            output.writestr("SHA256SUMS", "".join(f"{sha}  {key}\n" for key, sha in hashes.items()))
        with ZipFile(tmp) as archive:
            for key, sha in hashes.items():
                if hashlib.sha256(archive.read(key)).hexdigest() != sha:
                    raise ValueError(f"Damaged archive member {key}")
        edition = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()[:12]
        target = root / f"Cinema-{edition}.zip"
        tmp.replace(target)
    return target
