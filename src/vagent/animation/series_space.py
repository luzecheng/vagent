"""Library-wide plate storage. Mutating calls run under refine.production_slot."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat

from ..delivery import _inside
from . import refine
from .proofs import LowSpace

_ROOT = ".vagent-series-plates-v1"
_STAGES = ("preview", "candidate")
_HEX = re.compile("[0-9a-f]{64}")
_RECORD = re.compile(r"[0-9]{6}\.json")
_FLOOR = 1024**3


def directory(project, stage, *, create=False) -> Path:
    """Resolve the private, versioned cache without following any project or cache link."""
    project = Path(project).absolute()
    if stage not in _STAGES or ".." in project.parts:
        raise ValueError("底片缓存工程或阶段无效")
    if project.resolve() != project or not project.is_dir():
        raise ValueError("底片缓存需要实际工程目录，不能使用符号链接")
    name = sha256(os.fsencode(project)).hexdigest()
    folder = _inside(refine.library(project), Path(_ROOT) / name / stage)
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def _limit():
    value = os.environ.get("VAGENT_SERIES_CACHE_MIB", "3072")
    if not re.fullmatch("[0-9]+", value) or int(value) <= 0:
        raise ValueError("VAGENT_SERIES_CACHE_MIB 必须为正整数")
    return int(value) * 1024**2


def _identity(info):
    # Reading a record can advance its access time during our own scan.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


@dataclass(frozen=True)
class _Plate:
    record: Path
    frame: int
    meta: os.stat_result
    image: os.stat_result

    @property
    def size(self):
        return self.meta.st_size + self.image.st_size

    @property
    def reclaimable(self):
        # A working hard link keeps its blocks allocated until composition finishes.
        return sum(s.st_blocks * 512 for s in (self.meta, self.image) if s.st_nlink == 1)

    @property
    def modified(self):
        return max(self.meta.st_mtime_ns, self.image.st_mtime_ns)

    def remove(self):
        # Recheck identity and links after sorting, before touching either file.
        jpg = self.record.with_suffix(".jpg")
        if (self.record.parent.resolve() != self.record.parent
                or _identity(self.record.lstat()) != _identity(self.meta)
                or _identity(jpg.lstat()) != _identity(self.image)):
            raise RuntimeError(f"底片缓存扫描后发生变化，已停止清理 {self.record}")
        self.record.unlink()
        jpg.unlink()


def _scan(root):
    """Read only small metadata files, never decode or hash the JPEGs."""
    if not root.is_dir():
        return
    for project in os.scandir(root):
        if not _HEX.fullmatch(project.name) or not project.is_dir(follow_symlinks=False):
            continue
        for mode in os.scandir(project.path):
            if mode.name not in _STAGES or not mode.is_dir(follow_symlinks=False):
                continue
            for entry in os.scandir(mode.path):
                if not _RECORD.fullmatch(entry.name) or not entry.is_file(follow_symlinks=False):
                    continue
                path = Path(entry.path)
                frame = int(path.stem)
                try:
                    meta = entry.stat(follow_symlinks=False)
                    image = path.with_suffix(".jpg").lstat()
                    if (not stat.S_ISREG(image.st_mode) or image.st_size == 0
                            or meta.st_size > 65536 or meta.st_nlink != 1):
                        continue
                    row = json.loads(path.read_bytes())
                except (OSError, ValueError, RecursionError):
                    continue
                if (isinstance(row, dict) and row.get("schema") == "vagent-series-plate-v1"
                        and type(row.get("frame")) is int and row["frame"] == frame
                        and all(isinstance(row.get(k), str) and _HEX.fullmatch(row[k])
                                for k in ("key", "sha256"))):
                    yield _Plate(path, frame, meta, image)


def _report(folder, plates, limit, free):
    root = folder.parents[1]
    report = dict(root=str(root), limit_bytes=limit, free_bytes=free, reserved_bytes=_FLOOR,
                  cache_bytes=sum(p.size for p in plates), cache_frames=len(plates),
                  project_bytes=0, project_frames=0, preview_bytes=0, preview_frames=0,
                  candidate_bytes=0, candidate_frames=0)
    for plate in plates:
        stage = plate.record.parent
        if stage.parent == folder.parent:
            report["project_bytes"] += plate.size
            report["project_frames"] += 1
            report[stage.name + "_bytes"] += plate.size
            report[stage.name + "_frames"] += 1
    return report


def inspect_cache(project) -> dict:
    """Report only complete, owned pairs. Inspection never creates a cache."""
    folder = directory(project, "preview")
    return _report(folder, list(_scan(folder.parents[1])), _limit(), shutil.disk_usage(project).free)


def _trim(project, stage, keep, *, required, apply_limit):
    folder = directory(project, stage)
    limit = _limit()
    plates = list(_scan(folder.parents[1]))
    free = shutil.disk_usage(project).free
    excess = sum(p.size for p in plates) - limit if apply_limit else 0
    deficit = required - free
    candidates = [p for p in plates if p.record.parent != folder or p.frame not in keep]

    def insufficient():
        need_mib = (required - free + 1024**2 - 1) // 1024**2
        return LowSpace(f"磁盘空间不足，需要 {required/1024**3:.2f} GiB 可用空间"
                        f"（含 1 GiB 余量），还需腾出约 {need_mib} MiB")

    # Do not destroy useful restart points when even clearing everything would fail.
    if deficit > 0 and sum(p.reclaimable for p in candidates) < deficit:
        raise insufficient()
    removed = set()
    evicted = released = 0
    if excess > 0 or deficit > 0:
        for plate in sorted(candidates, key=lambda p: p.modified):
            if evicted >= excess and released >= deficit:
                break
            plate.remove()
            removed.add(plate.record)
            evicted += plate.size
            released += plate.reclaimable
        # Filesystem sharing, snapshots and concurrent writes can reduce actual gains.
        free = shutil.disk_usage(project).free
        if free < required:
            raise insufficient()
    remaining = [p for p in plates if p.record not in removed]
    return dict(_report(folder, remaining, limit, free), required_bytes=required,
                evicted_bytes=evicted, evicted_frames=len(removed))


def reserve(project, stage, *, keep: set[int], missing: int, pixels: int, frames: int) -> dict:
    """Reserve only new JPEGs and the full encoded movie. Working plates are linked."""
    if any(type(n) is not int or n < 0 for n in (missing, pixels, frames)) or not pixels or not frames:
        raise ValueError("底片数量、画幅或成片帧数无效")
    # Allow one byte per pixel per missing JPEG, its record, and 1/6 byte per
    # pixel per output frame for the encoded film, including held frames.
    required = _FLOOR + missing * (pixels + 4096) + (frames * pixels + 5) // 6
    return _trim(project, stage, keep, required=required, apply_limit=False)


def enforce(project, stage, *, keep: set[int]) -> dict:
    """Enforce the actual library budget. Pass an empty keep set after composing."""
    return _trim(project, stage, keep, required=_FLOOR, apply_limit=True)


@contextmanager
def managed(project, stage):
    """Enter before the working directory so its hard links disappear before trimming."""
    try:
        yield
    except LowSpace:
        # A failed reservation must leave existing restart points intact.
        raise
    except BaseException as failure:
        try:
            _trim(project, stage, keep=set(), required=0, apply_limit=True)
        except BaseException as cleanup:
            failure.add_note(f"底片缓存清理失败：{cleanup}")
        raise
    else:
        enforce(project, stage, keep=set())
