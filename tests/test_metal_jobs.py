"""The half-open interval [23, 26) crosses the first cut and must yield exactly three frames."""
import hashlib
import json
import shutil
import subprocess

import pytest

from vagent.animation.metal import driver, pipeline
from vagent.studio import jobs

REQUEST = dict(task="previs", model="metal", first=23, stop=26)


@pytest.fixture
def folder(tmp_path):
    doc = dict(format="vagent.metal/1", engine="metal", title="Test", width=320, height=180, fps=30,
               shots=[dict(id="a", frames=24, objects=[dict(kind="glass")]),
                      dict(id="b", frames=12, objects=[dict(kind="sphere")])])
    (tmp_path / "animation.json").write_text(json.dumps(doc))
    return tmp_path


def test_metal_plan_local_binds_sources_and_clock(folder, monkeypatch):
    route = next(m for m in jobs.models() if m["id"] == "metal")
    assert route["tasks"] == ["previs"] and not route["remote"]
    row = jobs.plan(folder, REQUEST)
    assert row["frames"] == 3 and row["duration"] == .1 and row["cost"] == 0
    assert row["spec"] == dict(REQUEST, width=160, height=90, fps=30)
    source = folder / "animation.json"
    assert row["sources"]["animation.json"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert row["sources"]["engine"] == driver.identity()
    source.write_text(source.read_text().replace("sphere", "box"))
    updated = jobs.plan(folder, REQUEST)
    assert row["id"] != updated["id"]
    monkeypatch.setattr(driver, "identity", lambda: "another driver")
    assert jobs.plan(folder, REQUEST)["id"] != updated["id"]
    assert not (folder / ".vagent-studio").exists()


@pytest.mark.parametrize("bad", [
    {"fps": 24}, {"width": 63}, {"height": 97}, {"height": 4098}, {"cost": 1}, {"first": -1},
    {"stop": 37}, {"stop": 23}, {"stop": True}, {"blend": "scene.blend"}, {"clay": False},
    {"task": "broll"}, {"animation": "foreign.json"},
])
def test_invalid_metal_job(folder, bad):
    with pytest.raises(ValueError):
        jobs.plan(folder, {**REQUEST, **bad})


def test_blender_is_still_default_for_explicit_blend_and_not_metal(folder):
    (folder / "scene.blend").write_bytes(b"sample")
    spec = dict(task="previs", blend="scene.blend", stop=3)
    assert jobs.plan(folder, spec)["model"] == "blender"
    (folder / "animation.json").write_text('{"format":"vagent.animation/2"}')
    with pytest.raises(ValueError):
        jobs.plan(folder, REQUEST)
    (folder / "animation.json").rename(folder / "other.json")
    (folder / "animation.json").symlink_to(folder / "other.json")
    with pytest.raises(ValueError):
        jobs.plan(folder, REQUEST)


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="requires FFmpeg")
@pytest.mark.parametrize("change", ["none", "wrong_length", "modified"])
def test_dispatch_exact_range_without_normalizing_or_charging(folder, monkeypatch, change):
    routes = jobs.models()
    monkeypatch.setattr(jobs, "models", lambda: [dict(m, available=True) for m in routes])
    calls = []

    def draw(project, work, raw, **params):
        calls.append((project, params))
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=160x90:r=30", "-frames:v", "2" if change=="wrong_length" else "3",
                        "-c:v", "libx264", str(raw)], check=True)
        if change=="modified":
            p = project / "animation.json"
            p.write_text(p.read_text().replace("sphere", "cylinder"))

    monkeypatch.setattr(pipeline, "previs", draw)
    monkeypatch.setattr(jobs, "_normalize", lambda *args: pytest.fail("must keep exact frames"))
    row = jobs.submit(folder, REQUEST)
    assert calls == [(folder, dict(first=23, stop=26, width=160, height=90, fps=30))]
    assert jobs.ledger(folder)["reserved"] == 0
    if change == "none":
        assert row["state"] == "done" and row["media"]["frames"] == 3
        assert jobs.submit(folder, REQUEST)["id"] == row["id"] and len(calls) == 1
    else:
        assert row["state"] == "failed" and "clip" not in row


def test_unavailable_metal_never_falls_back(folder, monkeypatch):
    routes = jobs.models()
    monkeypatch.setattr(jobs, "models", lambda: [dict(m, available=False) for m in routes])
    with pytest.raises(ValueError, match="Metal GPU"):
        jobs.submit(folder, REQUEST)
    assert not (folder / ".vagent-studio").exists()


def test_service_detects_metal_board_and_local_route(folder):
    from vagent.studio.service import call
    assert call(folder, "open", dict(project="."))["board"]["engine"] == "metal"
    result = call(folder, "plan", dict(project=".", spec=REQUEST))
    assert result["frames"] == 3 and result["remote"] is False

def test_progress_counts_only_complete_interval_records(folder):
    row = jobs.plan(folder, REQUEST)
    path = jobs._folder(folder, row["id"])
    with jobs._lock(path):
        jobs.save(path / "job.json", dict(row, state="running", work="running"))
        plates = path / "running/plates"
        plates.mkdir(parents=True)
        (plates / "000023.json").write_text("{}")
        (plates / "000024.jpg").write_bytes(b"incomplete")
        assert jobs.status(folder, row["id"])["progress"] == 31

