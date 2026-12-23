"""Real, short FFmpeg and Blender samples. No provider requests or account files."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import shutil
import subprocess
import sys
import time

import pytest

from vagent.studio import jobs

ffmpeg = pytest.mark.skipif(not all(shutil.which(s) for s in ("ffmpeg", "ffprobe")),
                            reason="FFmpeg is required")
BROLL = {"task": "broll", "width": 96, "height": 64, "duration": 3, "fps": 8}


def clip(path, color):
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi",
        "-i", f"color={color}:s=96x64:r=8:d=1", "-f", "lavfi", "-i",
        "sine=d=1", "-c:v", "libx264", "-c:a", "aac", str(path)
    ], check=True)


def test_routes_are_read_only(tmp_path):
    assert jobs.plan(tmp_path, BROLL)["model"] == "procedural"
    request = dict(BROLL, model="kling3", prompt="lake", cost=4)
    paid = jobs.plan(tmp_path, request)
    assert paid["remote"]
    assert jobs.plan(tmp_path, {**request, "cost": 3, "async": True})["id"] == paid["id"]
    assert jobs.ledger(tmp_path)["reserved"] == 0
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("extra", [
    {"task": "other"}, {"cost": True}, {"duration": float("nan")}, {"width": 11},
    {"width": 3840, "height": 3840, "fps": 60}, {"model": "blender"},
    {"model": "reference"}, {"model": "veo3", "cost": 4}, {"async": 1},
    {"allow_remote": True}, {"budget": 4}, {"task": "hybrid", "model": "wan_local"},
])
def test_bad_spec(tmp_path, extra):
    with pytest.raises(ValueError):
        jobs.submit(tmp_path, {**BROLL, **extra})
    assert not list(tmp_path.iterdir())


def test_reject_escape_and_symlinks(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    outside = tmp_path / "other.mp4"
    outside.write_bytes(b"invalid")
    (project/"bad.mp4").symlink_to(outside)
    for rel in ("../other.mp4", str(outside), "bad.mp4", "https://example.invalid/movie.mp4"):
        with pytest.raises(ValueError):
            jobs.plan(project, dict(task="import", clip=rel))
    (project/".vagent-studio").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError):
        jobs.ledger(project)
    with pytest.raises(ValueError):
        jobs.status(project, "../foo")


@ffmpeg
def test_async_local_repair_and_unchanged_source(tmp_path):
    row = jobs.submit(tmp_path, {**BROLL, "async": True})
    assert row["state"] == "running"
    for _ in range(200):
        item = jobs.status(tmp_path, row["id"])
        if item["state"] != "running":
            break
        time.sleep(.05)
    assert item["state"] == "done" and item["media"]["frames"] == 24
    assert jobs.submit(tmp_path, BROLL) == item
    file = Path(item["path"])
    file.write_bytes(b"truncated")
    assert jobs.status(tmp_path, row["id"])["state"] == "failed"
    assert jobs.resume(tmp_path, row["id"])["state"] == "done"
    record = file.parent/"job.json"
    job = json.loads(record.read_text())
    record.write_text(json.dumps(dict(job, state="running")))
    assert jobs.status(tmp_path, row["id"])["state"] == "interrupted"
    assert jobs.resume(tmp_path, row["id"])["progress"] == 100
    history = jobs.ledger(tmp_path)
    assert not history["jobs"]
    assert history["recent"][0]["clip"] == item["clip"]


@ffmpeg
@pytest.mark.parametrize("damage", ["truncated", "missing"])
def test_ledger_hides_damaged_clip_until_repaired(tmp_path, damage):
    clip(tmp_path / "source.mp4", "blue")
    job = jobs.submit(tmp_path, dict(task="import", clip="source.mp4"))
    movie = Path(job["path"])
    if damage == "truncated":
        movie.write_bytes(b"truncated")
    else:
        movie.rename(movie.with_suffix(".bak"))

    summary = jobs.ledger(tmp_path)["recent"][0]
    assert summary["state"] == jobs.status(tmp_path, job["id"])["state"] == "failed"
    assert "clip" not in summary
    assert jobs.resume(tmp_path, job["id"])["state"] == "done"
    repaired = jobs.ledger(tmp_path)["recent"][0]
    assert repaired["state"] == "done" and repaired["clip"] == job["clip"]


def test_ledger_only_checks_recent_outputs(tmp_path, monkeypatch):
    checked = []
    for index in range(51):
        key = f"{index:064x}"
        folder = tmp_path / ".vagent-studio" / "jobs" / key
        folder.mkdir(parents=True)
        row = dict(id=key, state="done", cost=0, progress=100, model="local_clip",
                   updated=index, sha256="fixture")
        (folder / "job.json").write_text(json.dumps(row))
        (folder / "clip.mp4").write_bytes(b"clip")

    def digest(movie):
        checked.append(movie.parent.name)
        return "fixture"

    monkeypatch.setattr(jobs, "_digest", digest)
    recent = jobs.ledger(tmp_path)["recent"]
    assert [row["updated"] for row in recent] == list(range(50, 0, -1))
    assert sorted(checked) == sorted(row["id"] for row in recent)


@pytest.mark.parametrize("remote, expected", [(False, "interrupted"), (True, "uncertain")])
def test_duplicate_submit_after_worker_exit(tmp_path, monkeypatch, remote, expected):
    routes = jobs.models()
    monkeypatch.setattr(jobs, "models", lambda: [dict(m, available=True) for m in routes])
    spec = dict(BROLL, model="seedance", prompt="sky", cost=3) if remote else BROLL
    kwargs = dict(allow_remote=True, budget=3) if remote else {}
    key = jobs.plan(tmp_path, spec)["id"]

    def crash(*args):
        raise RuntimeError("worker exited")

    monkeypatch.setattr(jobs, "_run", crash)
    with pytest.raises(RuntimeError, match="worker exited"):
        jobs.submit(tmp_path, spec, **kwargs)
    monkeypatch.setattr(jobs, "_dispatch", lambda *args: pytest.fail("duplicate dispatch"))
    assert jobs.status(tmp_path, key)["state"] == expected
    for asynchronous in (False, True):
        result = jobs.submit(tmp_path, {**spec, "async": asynchronous}, **kwargs)
        assert result["id"] == key and result["state"] == expected
    assert jobs.ledger(tmp_path)["reserved"] == (3 if remote else 0)


@ffmpeg
def test_offline_pairing_and_source_hash(tmp_path):
    src = tmp_path/"original.mp4"
    clip(src, "blue")
    clip(tmp_path/"render.mp4", "red")
    src_bytes = src.read_bytes()
    spec = dict(task="hybrid", reference=src.name, clip="render.mp4")
    job = jobs.submit(tmp_path, spec)
    assert job["model"] == "local_clip"
    assert job["state"] == "done" and job["media"]["frames"] == 8
    assert Path(job["path"]) == tmp_path/job["clip"]
    assert src.read_bytes() == src_bytes
    with pytest.raises(ValueError, match="input|reference"):
        jobs.plan(tmp_path, dict(spec, clip=src.name))
    clip(tmp_path/"render.mp4", "green")
    assert job["id"] != jobs.plan(tmp_path, spec)["id"]
    normalized = jobs.submit(tmp_path, dict(task="import", clip=src.name, fps=24))
    assert normalized["media"]["frames"] == 24


@ffmpeg
def test_real_previs_and_hybrid_shot(tmp_path):
    blender = jobs._blender()
    if not blender:
        pytest.skip("Requires Blender")
    path = tmp_path/"scene.blend"
    subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec", "--offline-mode",
                    "--python-exit-code", "3", "--python-expr",
                    f"import bpy;bpy.ops.wm.save_as_mainfile(filepath={str(path)!r})"],
                   timeout=60, check=True, capture_output=True)
    spec = dict(task="previs", first=1, stop=4, blend=path.name, width=96, height=64, fps=24)
    row = jobs.submit(tmp_path, spec)
    assert row["state"] == "done" and row["media"]["frames"] == 3
    assert row["spec"]["clay"] and row["model"] == "blender"
    clip(tmp_path/"render.mp4", "red")
    result = jobs.submit(tmp_path, dict(task="hybrid", reference=row["clip"], clip="render.mp4"))
    assert result["state"] == "done" and result["frames"] == 3
    assert result["sources"]["reference"] == row["sha256"]
    assert result["sha256"] != row["sha256"]
    (tmp_path/"build").mkdir()
    (tmp_path/"build/anim.pc2").write_text("changed")
    assert jobs.plan(tmp_path, spec)["id"] != row["id"]


@ffmpeg
def test_adapter_receives_reference_once_queries_status_and_reserves(tmp_path, monkeypatch):
    clip(tmp_path/"ref.mp4", "blue")
    clip(tmp_path/"generated.mp4", "green")
    adapter = tmp_path/"adapter"
    adapter.write_text(
        f"#!{sys.executable}\n"
        "import json, sys, shutil, pathlib\n"
        "a=json.load(sys.stdin)\n"
        "ref=pathlib.Path(a['reference'])\n"
        "assert ref.is_file() and a['cost']==3\n"
        "with (ref.parent/'ops').open('a') as f: print(a['operation'], a['id'], file=f)\n"
        "if a['operation']=='submit': sys.exit(75)\n"
        "shutil.copyfile(ref.parent/'generated.mp4',a['output'])\n")
    adapter.chmod(0o700)
    monkeypatch.setenv("VAGENT_REFERENCE_ADAPTER", str(adapter))
    spec = dict(task="hybrid", reference="ref.mp4", prompt="sunrise", cost=3)
    for kwargs in ({}, {"allow_remote": True, "budget": 2}, {"allow_remote": True, "budget": True}):
        with pytest.raises(ValueError):
            jobs.submit(tmp_path, spec, **kwargs)
    assert not (tmp_path/"ops").exists()
    row = jobs.submit(tmp_path, spec, allow_remote=True, budget=5)
    assert row["state"] == "pending"
    assert jobs.submit(tmp_path, spec, allow_remote=True, budget=5)["id"] == row["id"]
    with pytest.raises(ValueError):
        jobs.resume(tmp_path, row["id"])
    assert jobs.resume(tmp_path, row["id"], allow_remote=True, budget=5)["state"] == "done"
    with pytest.raises(ValueError, match="budget"):
        jobs.submit(tmp_path, dict(spec, prompt="different"), allow_remote=True, budget=5)
    assert jobs.ledger(tmp_path)["reserved"] == 3
    assert (tmp_path/"ops").read_text().splitlines() == ["submit "+row["id"], "status "+row["id"]]


@ffmpeg
def test_uncertain_remote_never_rebilled(tmp_path, monkeypatch):
    calls = []

    def timeout(spec, path):
        calls.append(spec["prompt"])
        raise TimeoutError("private provider response")

    monkeypatch.setattr(jobs, "_broll", timeout)
    original = jobs.models()
    monkeypatch.setattr(jobs, "models", lambda: [dict(m, available=True) for m in original])
    spec = dict(BROLL, model="seedance", prompt="lake", cost=3)

    def run(prompt):
        try:
            return jobs.submit(tmp_path, dict(spec, prompt=prompt), allow_remote=True, budget=5)
        except ValueError as e:
            assert "budget" in str(e)
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = [r for r in pool.map(run, ["river", "lake", "lake", "river"]) if r]
    assert len(rows) == 2 and len(calls) == 1 and rows[0] == rows[1]
    assert rows[0]["state"] == "uncertain"
    assert "private" not in json.dumps(rows[0])
    assert jobs.ledger(tmp_path)["reserved"] == 3
    with pytest.raises(ValueError, match="Resubmission"):
        jobs.resume(tmp_path, rows[0]["id"], allow_remote=True, budget=5)
    assert len(calls) == 1


@ffmpeg
def test_installed_cli_can_find_broll_and_return_clip(tmp_path):
    cli = Path(sys.executable).with_name("vagent")
    if not cli.is_file():
        pytest.skip("Install the editable console entry point to run this test")

    def call(op, **kwargs):
        result = subprocess.check_output(
            [str(cli), "studio", "call", str(tmp_path), op, json.dumps(kwargs)], timeout=30)
        return json.loads(result)

    call("create", name="Test", script="test shot")
    submitted = call("submit", project="Test", spec={**BROLL, "async": True})
    for _ in range(35):
        row = call("status", project="Test", job_id=submitted["id"])
        if row["state"] != "running":
            break
        time.sleep(.15)
    assert row["state"] == "done"
    assert call("ledger", project="Test")["recent"][0]["clip"] == row["clip"]
    current = call("open", project="Test")
    shot = current["board"]["shots"][0]["id"]
    changed = call("edit", project="Test", source=current["source"], parent=current["version"],
                   shot=shot, patch={"clip": row["clip"]})
    assert changed["impact"]["changed"][shot]
