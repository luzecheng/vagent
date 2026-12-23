"""Synthetic libraries only. A failed reservation must preserve resumable work."""

import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from vagent.animation import proofs, series_space as space


MIB = 1024**2
GIB = 1024**3


@pytest.fixture
def projects(tmp_path, monkeypatch):
    monkeypatch.delenv("VAGENT_SERIES_CACHE_MIB", raising=False)
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(free=8 * GIB))
    paths = [tmp_path / "Animation-Studio" / name for name in ("first", "second")]
    for project in paths:
        project.mkdir(parents=True)
    return paths


def plate(project, stage, frame, *, age=10, size=4096, **changes):
    base = space.directory(project, stage, create=True)
    jpg = base / f"{frame:06d}.jpg"
    record = jpg.with_suffix(".json")
    data = dict(frame=frame, schema="vagent-series-plate-v1", key="a"*64, sha256="b"*64)
    jpg.write_bytes(b"x" * size)
    record.write_text(json.dumps({**data, **changes}))
    for path in (jpg, record):
        os.utime(path, (age, age))
    return jpg, record


def reserve(project, *, keep, missing=1, pixels=6000, frames=2):
    return space.reserve(project, "preview", keep=keep, missing=missing, pixels=pixels, frames=frames)


def test_directory_is_read_only_until_created_and_scoped_by_project(projects, tmp_path):
    first, second = projects
    location = space.directory(first, "preview")
    assert location.parents[1] == tmp_path / ".vagent-series-plates-v1"
    assert re.fullmatch("[a-f0-9]{64}", location.parent.name)
    assert location.parent != space.directory(second, "preview").parent
    assert space.inspect_cache(first)["limit_bytes"] == 3 * GIB
    assert not location.parents[1].exists()
    assert space.directory(first, "preview", create=True) == location
    assert location.is_dir()


@pytest.mark.parametrize("component", ["root", "project", "stage"])
def test_reject_linked_cache_path(projects, tmp_path, component):
    project, other = projects
    stage = space.directory(project, "candidate")
    path = {"root": stage.parents[1], "project": stage.parent, "stage": stage}[component]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(other, target_is_directory=True)
    with pytest.raises(ValueError):
        space.directory(project, "candidate", create=True)
    assert not list(other.iterdir())


def test_reject_project_alias_and_traversal(projects, tmp_path):
    first, _ = projects
    alias = tmp_path / "alias"
    alias.symlink_to(first, target_is_directory=True)
    for project, stage in [(alias, "preview"), (first, "../preview"), (first / ".." / "first", "candidate")]:
        with pytest.raises(ValueError):
            space.directory(project, stage, create=True)
    assert not (tmp_path / ".vagent-series-plates-v1").exists()


def test_reserve_reclaims_only_oldest_needed_pair_and_preserves_active_frames(projects, monkeypatch):
    first, second = projects
    protected = plate(first, "preview", 2, age=1)
    oldest = plate(second, "preview", 2, age=2, size=64 * 1024)
    newer = plate(first, "candidate", 2, age=3, size=64 * 1024)
    initial = GIB + 17 * MIB - 1024
    blocks = {p: p.stat().st_blocks * 512 for p in (*protected, *oldest, *newer)}
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(
        free=initial + sum(size for p, size in blocks.items() if not p.exists())
    ))
    result = reserve(first, keep={2}, missing=1, pixels=MIB, frames=96)
    assert result["evicted_frames"] == 1 and result["free_bytes"] >= result["required_bytes"]
    assert all(p.is_file() for p in (*protected, *newer))
    assert not any(p.exists() for p in oldest)


def test_hot_cache_needs_only_composition_space_and_cold_failure_preserves_progress(projects, monkeypatch):
    first, second = projects
    protected = plate(first, "preview", 0)
    other = plate(second, "preview", 1)
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(free=GIB + 32 * MIB))
    assert reserve(first, keep={0}, missing=0, pixels=MIB, frames=60)["evicted_frames"] == 0
    with pytest.raises(proofs.LowSpace, match="磁盘空间"):
        reserve(first, keep={0}, missing=60, pixels=MIB, frames=60)
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(free=GIB))
    with pytest.raises(proofs.LowSpace, match="磁盘空间"):
        reserve(first, keep={0}, missing=0, pixels=MIB, frames=60)
    assert all(p.is_file() for p in (*protected, *other))


def test_hardlinked_working_plate_cannot_supply_its_bytes_twice(projects, tmp_path, monkeypatch):
    first, second = projects
    pair = plate(second, "candidate", 0, size=MIB)
    working = tmp_path / "working.jpg"
    working.hardlink_to(pair[0])
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(free=GIB))
    with pytest.raises(proofs.LowSpace, match="磁盘空间"):
        reserve(first, keep=set(), missing=0, pixels=MIB, frames=3)
    assert all(p.is_file() for p in pair)
    assert working.samefile(pair[0])


def test_actual_free_space_is_checked_after_reclaim(projects, monkeypatch):
    first, second = projects
    old = plate(second, "candidate", 1, age=1, size=MIB)
    current = plate(first, "preview", 1, age=2, size=MIB)
    # Estimate permits eviction, but an unrelated writer absorbs the freed space.
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(free=GIB))
    with pytest.raises(proofs.LowSpace, match="磁盘空间"):
        reserve(first, keep={1}, missing=0, pixels=MIB, frames=3)
    assert not any(p.exists() for p in old)
    assert all(p.exists() for p in current)


def test_statistics_do_not_open_jpegs(projects, monkeypatch):
    first, _ = projects
    jpg, record = plate(first, "candidate", 1)
    original = type(jpg).open

    def checked(path, *args, **kwargs):
        assert path.suffix != ".jpg"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(type(jpg), "open", checked)
    result = space.inspect_cache(first)
    assert result["candidate_bytes"] == jpg.stat().st_size + record.stat().st_size
    assert result["reserved_bytes"] == GIB


def test_enforce_scope_capacity_and_temporary_overage(projects, tmp_path, monkeypatch):
    first, second = projects
    active = plate(first, "preview", 1, size=MIB)
    old = plate(second, "preview", 1, size=MIB)
    sibling = plate(first, "candidate", 1)
    outside = tmp_path / "other-library" / "episode"
    outside.mkdir(parents=True)
    foreign = plate(outside, "preview", 1, size=MIB)
    monkeypatch.setenv("VAGENT_SERIES_CACHE_MIB", "1")
    before = space.inspect_cache(first)
    assert before["cache_frames"] == 3 and before["project_frames"] == 2
    assert before["preview_frames"] == before["candidate_frames"] == 1
    assert before["project_bytes"] == sum(p.stat().st_size for p in (*active, *sibling))
    report = space.enforce(first, "preview", keep={1})
    assert report["evicted_frames"] == 2 and report["cache_bytes"] > MIB
    assert not any(p.exists() for p in (*old, *sibling))
    assert all(p.is_file() for p in (*active, *foreign))
    assert space.enforce(first, "preview", keep=set())["cache_bytes"] == 0
    assert not any(p.exists() for p in active)
    assert all(p.is_file() for p in foreign)


def test_enforce_ignores_unknown_records_or_links(projects, monkeypatch):
    first, second = projects
    owned = plate(first, "preview", 0, size=MIB)
    root = owned[0].parent
    unknown = []
    for frame, changes in enumerate([dict(schema="other"), dict(sha256="bad"), dict(key="x"*64)], 1):
        unknown.extend(plate(first, "preview", frame, **changes))
    for frame, text in [(4, "bad"), (5, "[]"), (6, owned[1].read_text())]:
        jpg, record = plate(first, "preview", frame)
        record.write_text(text)
        unknown.extend([jpg, record])
    for name in ["dependencies.json", "foo.tmp", "000007.jpg", "1234567.json"]:
        path = root / name
        path.write_text("untouched")
        unknown.append(path)
    for index in (0, 1):
        pair = plate(first, "preview", 8 + index)
        path = pair[index]
        target = second / path.name
        path.rename(target)
        path.symlink_to(target)
        unknown.extend([*pair, target])
    # A linked project or stage must not turn someone else's files into cache.
    other = space.directory(second, "preview")
    other.parent.symlink_to(first, target_is_directory=True)
    for folder in (first / "preview", root.parents[1] / "other" / "preview", root.parent / "other"):
        folder.mkdir(parents=True)
        for path in owned:
            target = folder / path.name
            target.write_bytes(path.read_bytes())
            unknown.append(target)
    before = {p: p.lstat().st_ino for p in unknown}
    monkeypatch.setenv("VAGENT_SERIES_CACHE_MIB", "1")
    assert space.enforce(first, "preview", keep=set())["evicted_frames"] == 1
    assert {p: p.lstat().st_ino for p in unknown} == before


@pytest.mark.parametrize("invalid", ["0", "-1", "1.5", "bad"])
def test_invalid_limit_never_removes_anything(projects, monkeypatch, invalid):
    first, _ = projects
    pair = plate(first, "candidate", 1)
    monkeypatch.setenv("VAGENT_SERIES_CACHE_MIB", invalid)
    with pytest.raises(ValueError, match="VAGENT_SERIES_CACHE_MIB"):
        space.enforce(first, "candidate", keep=set())
    assert all(p.exists() for p in pair)


def test_access_time_during_metadata_read_is_not_file_replacement(projects, monkeypatch):
    first, _ = projects
    jpg, record = plate(first, "preview", 3)
    cached, = space._scan(record.parents[2])
    original = Path.lstat

    def after_read(path):
        # Simulate atime updates even on a noatime mount. os.utime would change ctime too.
        info = original(path)
        if path not in (jpg, record):
            return info
        _, (fields, extras) = info.__reduce__()
        return os.stat_result((*fields[:7], fields[7] + 1, *fields[8:]), {
            **extras, "st_atime": info.st_atime + 1, "st_atime_ns": info.st_atime_ns + 10**9,
        })

    monkeypatch.setattr(Path, "lstat", after_read)
    cached.remove()
    assert not (record.exists() or jpg.exists())


@pytest.mark.parametrize("replace", [0, 1])
def test_replaced_file_prevents_removal_of_both_halves(projects, replace):
    first, _ = projects
    pair = plate(first, "preview", 3)
    cached, = space._scan(pair[0].parents[2])
    target = pair[replace]
    replacement = target.with_suffix(".replacement")
    replacement.write_bytes(target.read_bytes())
    os.utime(replacement, (10, 10))
    replacement.replace(target)
    with pytest.raises(RuntimeError, match="扫描后发生变化"):
        cached.remove()
    assert all(p.exists() for p in pair)


def test_managed_enforces_quota_after_working_links_are_gone(projects, monkeypatch):
    first, _ = projects
    monkeypatch.setenv("VAGENT_SERIES_CACHE_MIB", "1")
    over = plate(first, "candidate", 3, size=MIB)
    actual = space._trim

    def check_released(*args, **kwargs):
        assert over[0].stat().st_nlink == 1
        return actual(*args, **kwargs)

    monkeypatch.setattr(space, "_trim", check_released)
    with space.managed(first, "candidate"), TemporaryDirectory(dir=first) as work:
        (Path(work) / "working.jpg").hardlink_to(over[0])
        assert over[0].stat().st_nlink == 2
    assert not any(p.exists() for p in over)


@pytest.mark.parametrize("error", [RuntimeError("render"), OSError("encode"), KeyboardInterrupt()])
def test_managed_failure_trims_only_quota_and_reraises_original(projects, monkeypatch, error):
    first, _ = projects
    monkeypatch.setenv("VAGENT_SERIES_CACHE_MIB", "1")
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    old = plate(first, "candidate", 0, size=MIB, age=1)
    with pytest.raises(type(error)) as caught:
        with space.managed(first, "candidate"), TemporaryDirectory(dir=first) as work:
            new = plate(first, "candidate", 1, age=2)
            (Path(work) / "working.jpg").hardlink_to(new[0])
            raise error
    assert caught.value is error
    assert all(p.exists() for p in new) and new[0].stat().st_nlink == 1
    assert not any(p.exists() for p in old)


def test_managed_reservation_failure_preserves_restart_points(projects, monkeypatch):
    first, _ = projects
    monkeypatch.setenv("VAGENT_SERIES_CACHE_MIB", "1")
    monkeypatch.setattr(space.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    pair = plate(first, "preview", 0, size=MIB)
    with pytest.raises(proofs.LowSpace):
        with space.managed(first, "preview"):
            reserve(first, keep={0})
    assert all(p.exists() for p in pair)


def test_managed_cleanup_error_cannot_mask_production_failure(projects, monkeypatch):
    first, _ = projects
    failure = RuntimeError("render interrupted")

    def fail(*a, **kw):
        raise OSError("failed to trim")

    monkeypatch.setattr(space, "_trim", fail)
    with pytest.raises(RuntimeError) as caught:
        with space.managed(first, "preview"):
            raise failure
    assert caught.value is failure
    assert any("failed to trim" in note for note in failure.__notes__)
