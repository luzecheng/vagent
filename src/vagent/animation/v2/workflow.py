"""Animation Studio dispatch and resumable, local batch jobs. No network providers."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

from pydantic import BaseModel, ConfigDict, Field, model_validator
import yaml

from .cache import digest, save
from .project import Board, EXAMPLES, capture, read
from .experiments import preset
from .story import direct

from . import PHASES, STEPS


def initialize(root, source):
    """One local release, with source images for independent incremental editing."""
    edition = capture(source, root)
    base = root / "baseline"
    config = root / "config"
    config.mkdir(exist_ok=True)
    for src in sorted(EXAMPLES.iterdir()):
        if (
            src.name != "assets.json"
            and src.suffix in {".json", ".yaml"}
            and not (config / src.name).exists()
        ):
            shutil.copyfile(src, config / src.name)
    manifest = json.loads((base / "manifest.json").read_text())
    frames = base / "build/frames"
    frames.mkdir(exist_ok=True)
    for i, sha in enumerate(manifest["frames"]):
        path = frames / f"f{i:04d}.jpg"
        if not path.is_file() or digest(path) != sha:
            part = path.with_suffix(".incomplete")
            shutil.copyfile(source / "build/frames" / path.name, part)
            if digest(part) != sha:
                raise ValueError(f"Source image changed during copy at frame {i}")
            part.replace(path)
    timeline = json.loads((base / "timeline.json").read_text())
    if not (root / "animation.json").is_file():
        directions = preset(root, "intents.json")
        shots = [dict(s, emotion=m["emotion"]) for s, m in zip(timeline["shots"], directions, strict=True)]
        board = Board(
            title=timeline["title"] + " · V2",
            frames=timeline["frames"],
            shots=shots,
            asset_lock=edition["digest"],
            movie="animation_v2_optimized_60s.mp4",
            recipe="film.yaml",
        )
        save(root / "animation.json", board.model_dump())
    if not (root / "script_zh.txt").exists():
        shutil.copyfile(base / "script_zh.txt", root / "script_zh.txt")
    return prepare(root)


def prepare(root):
    board = read(root)
    intents = preset(root, "intents.json")
    shots = [
        s.model_dump(exclude_none=True) | {k: v for k, v in d.items() if k != "emotion"}
        for s, d in zip(board.shots, intents, strict=True)
    ]
    analysis = direct(
        (root / f"script_{board.lang}.txt").read_text(),
        shots,
        preset(root, "direction.json"),
        preset(root, "performance.json"),
    )
    from ...qa.motion_review import prepare as prepare_checks

    prepare_checks(root, board.model_dump(mode="json"))
    save(root / "build/script-analysis.json", analysis)
    save(root / "build/board.json", board.model_dump())
    return root / "animation.json"


def check_baseline(root):
    """Measure the archived rig directly, independent of its rendered images."""
    base = root / "baseline"
    manifest = json.loads((base / "manifest.json").read_text())
    for name in (
        "Curly-S01E01.blend",
        "animation_zh.mp4",
        "build/mix.wav",
        "build/sound.json",
        "timeline.json",
    ):
        if digest(base / name) != manifest["files"][name]:
            raise ValueError(f"Baseline checksum mismatch {name}")
    probe = root / "build/v1_contact.json"
    if not probe.exists():
        with (root / "logs/baseline-probe.log").open("w") as log:
            subprocess.run(
                [
                    "blender",
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    str(base / "Curly-S01E01.blend"),
                    "--python-exit-code",
                    "3",
                    "-P",
                    str(Path(__file__).with_name("baseline_probe.py")),
                    "--",
                    str(probe),
                ],
                check=True,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
    old = root / "animation_v1_baseline_9s.mp4"
    meta = old.with_suffix(".json")
    receipt = json.loads(meta.read_text()) if meta.is_file() else {}
    if (
        not old.is_file()
        or receipt.get("sha256") != digest(old)
        or receipt.get("source") != manifest["files"]["animation_zh.mp4"]
        or receipt.get("start_frame") != 210
        or receipt.get("exclusive_stop") != 480
    ):
        from .media import baseline

        baseline(root)
    return probe


def refresh(root):
    from .reviewer import write
    from ...qa.critic import write as audit
    from .critic import EVIDENCE

    read(root)
    for stem, (filename, phase) in EVIDENCE.items():
        if (root / filename).exists():
            audit(root, None if phase == "film" else root / (stem + ".mp4"))
    return write(root)


def run(root, phase, *, quick=False, source=None):
    root = root.resolve()
    if phase not in PHASES:
        raise ValueError("Unknown production phase")
    if phase == "init" or (phase == "all" and source is not None):
        if source is None:
            raise ValueError("Supply --source pointing at the existing S01E01 project")
        output = initialize(root, source.resolve())
        if phase == "init":
            return output
    if phase == "all":
        for step in STEPS:
            if step == "review" and quick:
                continue
            print(step, run(root, step, quick=quick), flush=True)
        return root
    prepare(root)
    if phase == "assets":
        from .assets import verify

        return verify(root / "library", read(root).asset_lock)["digest"]
    if phase == "review":
        return refresh(root)
    if quick:
        return render_part(root, phase, True)
    from .release import publish

    movie = publish(root, phase, render_part)
    if phase == "film":
        from ..publishing import write_notes

        write_notes(root)
    refresh(root)
    return movie


def render_part(root, phase, quick):
    if phase in ("emotions", "physics"):
        from .experiments import emotions, physics

        return (emotions if phase == "emotions" else physics)(root, quick)
    if phase == "timing":
        from .rhythm import timing

        return timing(root, "preview" if quick else "render") or root / "build/animation_v2_timing/plans.json"
    if phase == "slice":
        from .slice import produce
        from .comparison import compare

        if quick:
            return produce(root, True)
        check_baseline(root)
        movie = produce(root)
        compare(root)
        from .editable import export
        from .rhythm import rebound

        scene = rebound(root)
        markers = [[beat["start"], beat["id"]] for beat in scene["plan"]["beats"]]
        export(
            root,
            "Curly-V2-9s",
            [dict(start=0, end=scene["frames"], scene=scene)],
            root / "build/slice/mix.wav",
            markers,
        )
        return movie
    if phase == "film":
        from .film import produce

        movie = produce(root, quick)
    elif phase == "guest":
        from .episode import produce

        movie = produce(root, quick)
    else:
        raise ValueError("Unknown render phase")
    return movie


class BatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    folder: str = Field(min_length=1)
    phase: str
    source: str | None = None
    preview: bool = False

    @model_validator(mode="after")
    def validate_job(self):
        if self.phase not in PHASES or (self.phase == "init" and self.source is None):
            raise ValueError("Invalid batch stage or missing source")
        if self.source and self.phase not in ("init", "all"):
            raise ValueError("Only init or all can import a release")
        return self


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    jobs: list[BatchItem] = Field(min_length=1, max_length=256)


def batch(path: Path, *, quick=False, on_release=None):
    """Process independently, persisting a journal after every success or failure."""
    path = path.resolve()
    try:
        spec = Batch.model_validate(yaml.safe_load(path.read_text()))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid batch YAML {exc}") from exc
    log = path.with_suffix(".results.json")
    records = []
    for item in spec.jobs:
        entry = item.model_dump()
        entry["preview"] = quick or item.preview
        try:
            target = run(
                path.parent / item.folder,
                item.phase,
                quick=entry["preview"],
                source=path.parent / item.source if item.source else None,
            )
            entry.update(status="ok", output=str(target))
        except (
            ValueError,
            OSError,
            RuntimeError,
            KeyError,
            TypeError,
            yaml.YAMLError,
            subprocess.CalledProcessError,
        ) as exc:
            entry.update(status="failed", error=str(exc))
        records.append(entry)
        save(log, records)
    errors = []
    if any(item["status"] == "failed" for item in records):
        errors.append(f"One or more batch jobs failed. See {log}")
    if on_release is not None:
        # Archive only after the journal is durable. A delivery error must not mark a
        # finished render as a failed job or cause another render of that film.
        latest = {
            (path.parent / row["folder"]).absolute(): row["status"]
            for row in records
            if not row["preview"] and row["phase"] in ("film", "all")
        }
        for folder, status in latest.items():
            if status == "ok":
                try:
                    on_release(folder)
                except (ValueError, RuntimeError, OSError) as exc:
                    errors.append(f"Delivery failed for {folder}: {exc}")
    if errors:
        raise RuntimeError("\n".join(errors))
    return log
