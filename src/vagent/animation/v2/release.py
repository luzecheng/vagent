"""Local candidate releases. Only the recoverable render cache is shared while rendering."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .cache import digest, save


def _files(folder):
    for current, dirs, files in os.walk(folder, followlinks=False):
        for name in files:
            item = Path(current) / name
            if not item.is_symlink():
                yield item.relative_to(folder)


def _promote(root, stage, before):
    pending = []
    for rel in _files(stage):
        if rel in before and digest(stage / rel) == before[rel]:
            continue
        dest = root / rel
        if dest.is_symlink() or dest.resolve() != dest or (dest.exists() and not dest.is_file()):
            raise ValueError(f"Cannot replace a redirected or non-file destination {rel}")
        pending.append(rel)
    # Publish the film after its sidecars. On filesystem errors restore all
    # earlier names, including the previous edit, soundtrack and evidence.
    changed = []
    with TemporaryDirectory(dir=root / "build") as backup:
        backup = Path(backup)
        try:
            for rel in sorted(pending, key=lambda p: p.suffix == ".mp4"):
                dest = root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.is_file():
                    old = backup / rel
                    old.parent.mkdir(parents=True, exist_ok=True)
                    os.link(dest, old)
                (stage / rel).replace(dest)
                changed.append(rel)
        except BaseException:
            for rel in reversed(changed):
                if (backup / rel).exists():
                    (backup / rel).replace(root / rel)
                else:
                    (root / rel).replace(stage / rel)
            raise


def _copy_inputs(root, stage, phase):
    for name in ("config", "library", "baseline", "build/cache"):
        src = root / name
        if name == "build/cache":
            src.mkdir(exist_ok=True)
        if src.is_dir():
            (stage / name).symlink_to(src.resolve(), target_is_directory=True)
    names = [
        "animation.json",
        "script_zh.txt",
        "script_en.txt",
        "build/script-analysis.json",
        "build/board.json",
        "build/v1_contact.json",
    ]
    if phase in ("slice", "film"):
        names.extend(["animation_v1_baseline_9s.mp4", "animation_v1_baseline_9s.json"])
    if phase == "film":
        names.extend(["animation_v2_optimized_9s.mp4", "animation_v2_qa_report.json"])
        if (root / "build/slice").is_dir():
            shutil.copytree(root / "build/slice", stage / "build/slice")
    if phase == "guest":
        names.append("build/film/jobs.json")
    for item in names:
        if (root / item).is_file():
            (stage / item).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / item, stage / item)
    return {rel: digest(stage / rel) for rel in _files(stage)}


def publish(root, phase, render):
    from .critic import critique

    root = Path(root).resolve()
    with TemporaryDirectory(prefix="candidate-", dir=root / "build") as tmp:
        stage = Path(tmp)
        (stage / "build").mkdir()
        (stage / "logs").mkdir()
        before = _copy_inputs(root, stage, phase)
        try:
            movie = render(stage, phase, False)
            if movie.parent != stage or not movie.is_file():
                raise ValueError("Candidate not found")
            if phase in ("slice", "film", "guest"):
                assessment = critique(stage, movie)
                hard = [x for x in assessment["findings"] if x["status"] == "verified"]
                if hard:
                    raise ValueError(f"Deterministic acceptance failed: {hard}")
            if phase == "film" and (root / "motion_plan.json").is_file():
                import json
                from ...qa.motion_review import write_checks

                board = json.loads((stage / "animation.json").read_bytes())
                write_checks(root, board, movie=movie, candidate=movie.name)
            _promote(root, stage, before)
        except Exception as exc:
            save(root / "logs" / f"{phase}-last-failure.json", dict(phase=phase, error=str(exc)))
            raise
    return root / movie.name
