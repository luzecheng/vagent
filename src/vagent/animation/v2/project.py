"""V2 board and reproducible V1 capture. Keep prior releases outside writable targets."""

from __future__ import annotations
import json
from pathlib import Path
import shutil
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Literal

from .cache import digest, save
from .assets import verify, register

FORMAT = "vagent.animation/2"
EXAMPLES = Path(__file__).resolve().parents[4] / "examples" / "animation" / "curly-v2"


class Direction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: int
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    visual: str = Field(min_length=1)
    sound: str
    notes: str = ""
    emotion: str | None = None


class Board(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["vagent.animation/2"] = FORMAT
    title: str = Field(min_length=1, max_length=130)
    lang: Literal["zh", "en"] = "zh"
    dialogue: Literal[False] = False
    fps: Literal[30] = 30
    frames: int = Field(gt=0)
    asset_lock: str = Field(pattern=r"^[0-9a-f]{64}$")
    shots: list[Direction] = Field(min_length=1)
    movie: str = Field(pattern=r"^[A-Za-z0-9_-]+\.mp4$")
    recipe: str = Field(pattern=r"^[A-Za-z0-9_-]+\.yaml$")

    @model_validator(mode="after")
    def timeline(self):
        stop = 0
        for i, shot in enumerate(self.shots, 1):
            if shot.id != i or abs(shot.start - stop) > 1.0e-7 or shot.end <= shot.start:
                raise ValueError("Shot timeline must be sequential and contiguous")
            stop = shot.end
        if abs(stop * self.fps - self.frames) > 1.0e-6:
            raise ValueError("Shot clock does not cover the film")
        return self


def capture(old: Path, root: Path):
    """Take byte copies for rollback and record the 1800 source frames for reuse."""
    old, root = old.resolve(), root.resolve()
    if old == root or old in root.parents or root in old.parents:
        raise ValueError("Supply independent V1 and V2 folders")
    base = root / "baseline"
    if root.exists() and any(root.iterdir()) and not (base / "manifest.json").exists():
        raise ValueError("Destination must be empty or contain a previous capture")
    items = [
        old / name
        for name in (
            "animation_zh.mp4",
            "Curly-S01E01.blend",
            "timeline.json",
            "animation.json",
            "build/portrait.jpg",
            "build/mix.wav",
            "build/sound.json",
            "script_zh.txt",
            "review.json",
            "season.json",
            "build/assets.json",
        )
    ]
    items += sorted(f for f in (old / "assets").rglob("*") if f.is_file())
    items += list((old / "source/curly").glob("*.py"))
    manifest = dict(
        files={str(f.relative_to(old)): digest(f) for f in items},
        frames=[digest(old / f"build/frames/f{i:04d}.jpg") for i in range(1800)],
    )
    if json.loads((old / "review.json").read_text())["sha256"] != manifest["files"]["animation_zh.mp4"]:
        raise ValueError("V1 film changed since review")
    index = base / "manifest.json"
    if index.exists() and json.loads(index.read_text()) != manifest:
        raise ValueError("Baseline is immutable. Use a new project.")
    # Save the intended checksums before any large copy, so an interrupted
    # import can resume with the same source. Never overwrite a rollback file.
    if not index.exists():
        save(index, manifest)
    for name, sha in manifest["files"].items():
        path = base / name
        if not path.exists():
            path.parent.mkdir(exist_ok=True, parents=True)
            tmp = path.with_suffix(path.suffix + ".copying")
            if tmp.is_symlink():
                raise ValueError("Unexpected symbolic link in baseline")
            shutil.copyfile(old / name, tmp)
            if digest(tmp) != sha:
                raise ValueError("Original changed during backup")
            tmp.replace(path)
        if digest(path) != sha:
            raise ValueError(f"Rollback copy differs: {name}")
    (root / "logs").mkdir(exist_ok=True)
    (root / "build").mkdir(exist_ok=True)
    lock = register(base, root / "library")
    return lock


def read(root: Path):
    doc = Board.model_validate_json((root / "animation.json").read_bytes())
    verify(root / "library", doc.asset_lock)
    return doc
