"""Recreate damaged Cinema 3.1 plates from an accepted, immutable local take."""
from __future__ import annotations

from contextlib import ExitStack, redirect_stdout
from pathlib import Path
import os
import shutil

from PIL import Image

from ...animation.cinema_ep2.publish import read
from ...animation.cinema_ep3 import publish as publish3, workflow as ep3
from ...animation.cinema_ep4 import publish as publish4, workflow as ep4
from ...animation.cinema_ep4.finish import ENDS
from ...animation.v2.cache import save
from .media import digest
from .prop_preflight import has_history


_FRAMES = 1440
_MAX_REPAIR = 48  # At most two seconds including damaged cache entries.
_INSERT = range(1365, 1383)
_MOVIE = "animation_zh.mp4"


def _local(root, name):
    path = root / name
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f"Symlink in Cinema evidence: {name}")
    return path


def _valid(folder, n):
    plate = _local(folder, f"f{n:04d}.jpg")
    sha = _local(folder, f"f{n:04d}.sha256")
    if not plate.is_file() or not sha.is_file():
        return False
    try:
        if sha.read_text(encoding="ascii").strip() != digest(plate):
            return False
        with Image.open(plate, formats=["JPEG"]) as image:
            if image.size != (1280, 720):
                return False
            # JPEG.verify() accepts truncated pixel data if the header is intact.
            image.load()
    except (OSError, ValueError, SyntaxError):
        return False
    return True


def _ranges(indices):
    result = []
    for n in sorted(indices):
        if result and result[-1][1] == n:
            result[-1][1] += 1
        else:
            result.append([n, n + 1])
    return result


def _selection(episode, spans):
    if not spans:
        raise ValueError("No repair requested")
    selected = set()
    for a, b in spans:
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= _FRAMES:
            raise ValueError("Expected zero-based, half-open frame intervals")
        selected.update(range(a, b))
    # finish.edit reuses the pre-flash plate in later frames. The insert has
    # a separate camera and worker. Neither can be fixed as an isolated plate.
    flashes, ends = (publish3.FLASHES, (864, 1200, 1425)) if episode == 3 else (publish4.FLASHES, ENDS)
    protected = {n for first, end in zip(flashes, ends, strict=True) for n in range(first - 1, end)}
    if episode == 4:
        protected.update(_INSERT)
    if selected & protected:
        raise ValueError("Insert or photo dependency requires manual repair")
    if len(selected) > _MAX_REPAIR:
        raise ValueError(f"Repair exceeds {_MAX_REPAIR} frames")
    return selected, protected


def _sources(root, workflow):
    names = ["animation.json", "rendered.json", workflow.MASTER, "build/board.json",
             "build/poses.json", "build/readback.json", "build/support.json", "build/take.json",
             "build/mix.wav", "build/sound.json", "build/timing.json"]
    if workflow is ep4:
        names.extend(["preview.mp4", "build/preview_board.json", "build/preview_review.json"])
    guest = "Hulu" if workflow is ep4 else "Mo"
    if _local(root, f"library/{guest}/character.json").is_file():
        names.extend([f"library/{guest}/character.json", f"library/{guest}/{guest}.blend"])
    if _local(root, "script_zh.txt").is_file():
        names.append("script_zh.txt")
    if _local(root, "interaction_plan.json").is_file():
        names.append("interaction_plan.json")
    elif has_history(root):
        raise ValueError("Missing interaction plan for a previously measured take")
    return {name: digest(_local(root, name)) for name in [*names, "review.json", _MOVIE]}


def rerender(root: Path, stage: Path, spans: list[tuple[int, int]]) -> dict:
    """Render zero-based [start, stop) ranges. The caller owns an empty sibling stage."""
    if root.is_symlink() or stage.is_symlink():
        raise ValueError("Use real project and staging directories")
    root, stage = root.resolve(strict=True), stage.resolve(strict=True)
    if stage.is_relative_to(root) or any(stage.iterdir()) or stage.stat().st_dev != root.stat().st_dev:
        raise ValueError("Stage must be empty, outside the project and on the same volume")
    spec = read(_local(root, "animation.json"))
    episode = spec.get("episode")
    if (spec.get("production") != "cinema-3.1" or spec.get("format") != "vagent.cinema.episode/1"
            or type(episode) is not int or episode not in (3, 4)):
        raise ValueError("Only Cinema 3.1 episodes 3 and 4 support plate repair")
    workflow, publish = (ep3, publish3) if episode == 3 else (ep4, publish4)
    selected, protected = _selection(episode, spans)
    sources = _sources(root, workflow)
    board = workflow.board_at(root)
    if read(root / "build/board.json") != board:
        raise ValueError("Stale build board")
    # Re-run the existing release gate, including the worker and E04 animatic.
    workflow.verify(root, board)
    original = read(root / "review.json")
    if (original["sha256"] != sources[_MOVIE] or original["source_sha256"] != sources[workflow.MASTER]
            or original["audio_hash"] != sources["build/mix.wav"]):
        raise ValueError("Original release changed")

    plates = {"frames": range(_FRAMES)}
    if episode == 4:
        plates["frames_insert"] = _INSERT
    for name, frames in plates.items():
        folder = _local(root, "build/" + name)
        for n in frames:
            if not _valid(folder, n):
                if n in protected:
                    raise ValueError(f"Invalid protected plate {name}/{n}")
                selected.add(n)
                if len(selected) > _MAX_REPAIR:
                    raise ValueError(f"Damaged cache expands repair beyond {_MAX_REPAIR} frames")
    for name, sha in sources.items():
        if name in ("review.json", _MOVIE):
            continue
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
        if digest(target) != sha:
            raise ValueError(f"Changed during staging: {name}")
    workflow.validate(stage, board)
    # Restoration of archived masters preserves their original obligations.
    if "interaction_plan.json" in sources:
        from .prop_preflight import gate

        gate(stage, board, workflow.MASTER)
    if episode == 4:
        ep4.require_preview(stage, board)

    intervals = _ranges(selected)
    build = stage / "build"
    with ExitStack() as cleanup:
        for name in plates:
            (build / name).mkdir()
            cleanup.callback(shutil.rmtree, build / name)
        # Blender sees only independent files, never a writable source link.
        args = [build / "frames", 1280, board["samples"], "cpu", *(f"{a}:{b}" for a, b in intervals)]
        workflow.blender(build / "frames.log", workflow.WORKER, args, stage / workflow.MASTER)
        if any(not _valid(build / "frames", n) for n in selected):
            raise ValueError("Blender did not produce all requested plates")
        # The compositor reads and checks hashes again. Remove links even on failure.
        for name, frames in plates.items():
            for n in frames:
                if n not in selected:
                    for suffix in ("jpg", "sha256"):
                        key = f"build/{name}/f{n:04d}.{suffix}"
                        os.link(_local(root, key), stage / key)
        with (build / "compose.log").open("w", encoding="utf-8") as log, redirect_stdout(log):
            publish.encode(stage, board, stage, False)

    workflow.validate(stage, board)
    report = workflow.check(stage, board, stage / _MOVIE, False)
    if (report["source_sha256"] != original["source_sha256"] or report["audio_hash"] != original["audio_hash"]
            or report["board_key"] != original["board_key"] or report["sha256"] != digest(stage / _MOVIE)
            or any(digest(stage / name) != sha for name, sha in sources.items()
                   if name not in ("review.json", _MOVIE))
            or _sources(root, workflow) != sources):
        raise ValueError("Take, mix, board or source changed during repair")
    save(stage / "review.json", report)
    return dict(rendered_frames=len(selected), reused_frames=_FRAMES - len(selected), spans=intervals,
                legacy_gate="pass", source_sha256=original["sha256"], rendered_sha256=report["sha256"])
