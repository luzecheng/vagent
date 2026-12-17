"""Release-bound checks, command routing, batch recovery and shot cache contracts."""

import json
from copy import deepcopy
from pathlib import Path
import shutil

import pytest
import yaml

from vagent.animation.v2 import checks, critic, workflow, rhythm
from vagent.animation.v2.cache import record, save, fingerprint, valid
from vagent.animation.v2.jobs import measured, visuals, sources_for
from vagent.animation.v2.project import EXAMPLES
from vagent.qa import critic as main


def test_camera_and_timing_are_visual_dependencies_but_mix_is_independent(tmp_path):
    scene = rhythm.rebound(tmp_path)
    assert "timing.py" in [p.name for p in sources_for(scene["adapter"])]
    assert scene["start_frame"] == 210 and scene["frames"] == 270
    edit = deepcopy(scene)
    edit["plan"]["audio"][0]["gain"] = 0.025
    assert visuals(scene) == visuals(edit)
    edit["plan"]["cameras"][1]["frame"] += 1
    assert visuals(scene) != visuals(edit)


def test_measurement_cache_cannot_supply_missing_pixels(tmp_path):
    path, image = record(tmp_path, 4)
    item = dict(frame=4, key="abc", size=[90, 160], sha256=None, measurement={}, metrics_hash=fingerprint({}))
    save(path, item)
    assert measured(tmp_path, 4, "abc", 90)
    assert not valid(tmp_path, 4, "abc", 90)
    save(path, dict(item, measurement={"id": 1}))
    assert not measured(tmp_path, 4, "abc", 90)


def test_whole_track_delay_preserves_relative_reaction_and_sound(tmp_path):
    s = yaml.safe_load((EXAMPLES / "rebound.yaml").read_text())
    pop = next(b for b in s["comedy_sequence"]["beats"] if b["id"] == "pop")
    pop["reactions"][0]["delay_frames"] = 3
    (tmp_path / "config").mkdir()
    (tmp_path / "config/rebound.yaml").write_text(yaml.safe_dump(s))
    plan = rhythm.rebound(tmp_path)["plan"]
    track = next(t for t in plan["tracks"] if t["character"] == "squirrel")
    cues = {x["sound"]: x["frame"] for x in plan["audio"]}
    assert track["start"] == cues["curl_pop"] + 3
    assert track["start"] + track["delays"]["brows"] == cues["brow"]


def test_batch_order_isolation_and_journal(tmp_path, monkeypatch):
    jobs = tmp_path / "queue.yaml"
    jobs.write_text("jobs:\n - {folder: one, phase: assets}\n - {folder: two, phase: slice}")
    calls = []

    def fake(folder, phase, **opts):
        calls.append((folder.name, phase, opts["quick"]))
        if folder.name == "one":
            raise ValueError("one has a bad asset")
        return folder / "ok"

    monkeypatch.setattr(workflow, "run", fake)
    with pytest.raises(RuntimeError):
        workflow.batch(jobs, quick=True)
    assert calls == [("one", "assets", True), ("two", "slice", True)]
    assert [r["status"] for r in json.loads((tmp_path / "queue.results.json").read_text())] == [
        "failed",
        "ok",
    ]
    jobs.write_text("jobs:\n - {folder: one, phase: arbitrary_command}")
    with pytest.raises(ValueError):
        workflow.batch(jobs)
    assert len(calls) == 2


def test_no_v1_self_overwrite(tmp_path):
    from vagent.animation.v2.project import capture

    for dest in [tmp_path, tmp_path / "nested", tmp_path.parent]:
        with pytest.raises(ValueError, match="independent"):
            capture(tmp_path, dest)


def test_critic_rejects_mismatched_video_and_classifies_measurements(tmp_path, monkeypatch):
    save(tmp_path / "animation.json", {"format": "vagent.animation/2"})
    name = "animation_v2_optimized_9s.mp4"
    movie = tmp_path / name
    movie.write_bytes(b"new release")
    monkeypatch.setattr(critic, "read", lambda folder: type("Board", (), dict(movie=name, asset_lock="lock")))
    monkeypatch.setattr(critic, "inspect", lambda movie, n: dict(sha256="changed"))
    report = dict(
        format="vagent.animation-review/2",
        frames=270,
        spec=dict(sha256="old", aac_offset_samples={"20": 0}),
        evidence=dict(
            asset_identity={"asset_lock": "lock"},
            geometry=checks.rig([]),
            frames=dict(decoded=270, jump_candidates=[]),
        ),
    )
    save(tmp_path / "animation_v2_qa_report.json", report)
    with pytest.raises(ValueError, match="Stale QA"):
        main.critique(tmp_path)
    ledger = dict(cues=[dict(frame=20, sample=32000, sound="pop")])
    assert critic.findings(report, ledger) == []
    report["evidence"]["geometry"].update(
        no_tooth_overlap=[2],
        head_intersections=[5],
        gaze_over_45=[[4, "duck"]],
        planted_slips=[[8, "squirrel_L", 3.3]],
        annotation_mismatches=[33],
        eye_out_of_frame=[[24, "duck"]],
        head_acceleration_over_14mm=[[15, 22]],
    )
    report["evidence"]["frames"]["jump_candidates"] = [17]
    report["holds"] = [dict(hold_frames=78)]
    ledger["cues"][0]["sample"] += 85
    alerts = {f["category"]: f for f in critic.findings(report, ledger)}
    assert alerts["interpenetration"]["status"] == "verified"
    assert alerts["gaze"]["status"] == "needs_review"
    assert set(alerts) == set(checks.MANUAL) - {"character_identity"}


def test_swing_phase_is_not_a_slide():
    rows = [
        dict(signals=s, feet_mm={"squirrel_R": [x, 0, z]}, eyes={}, head=[0, 0, 0])
        for s, x, z in [({}, 0, 0), ({"swing": ["squirrel_R"]}, 3, 8), ({}, 9, 0)]
    ]
    info = checks.rig(rows)
    assert info["foot_height_mm"]["samples"] == 2 and info["planted_slips"] == []


@pytest.mark.skipif(not shutil.which("blender"), reason="local Blender required")
def test_recover_one_corrupt_frame_only(tmp_path):
    source = Path("output/Animation-Studio/Curly-V2/library")
    if not source.exists():
        pytest.skip("registered library required")
    from vagent.animation.v2.jobs import draw

    shutil.copytree(source, tmp_path / "library")
    scene = rhythm.rebound(tmp_path)

    def run():
        return draw(tmp_path, scene, width=90, samples=1, indices=[44, 60, 118], threads=2)

    files, original, job = run()
    assert job["requested"] == 3
    assert run()[-1]["requested"] == 0
    files[1].write_bytes(b"truncated")
    _, resumed, job = run()
    assert job["requested"] == 1 and original == resumed
    assert all(x["signals"]["vane_teeth"] for x in resumed)


def test_audio_alignment_is_independent_of_changing_volume():
    import numpy as np
    from vagent.animation.v2.media import match_audio

    t = np.arange(10100)
    signal = np.exp(-t / 1600) * np.sin(t * 0.133 + 0.00000085 * t * t)
    assert match_audio(signal[1031:9031], signal) == 1031
    with pytest.raises(ValueError, match="mismatch"):
        match_audio(signal[1031:9031], np.random.default_rng(211).normal(size=10100))
