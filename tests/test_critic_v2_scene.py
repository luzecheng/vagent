"""Evidence probes use a tiny, anonymous capture, never a real episode folder."""
from __future__ import annotations

import hashlib
import json

import pytest

from vagent.animation.cinema_ep2.publish import film_key
from vagent.animation.v2.cache import fingerprint
from vagent.qa.v2.scene import inspect_scene


def save(root, relative, data):
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    target.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def load(root, name):
    return json.loads((root / name).read_bytes())


def capture(root, *, penetration=False):
    board = dict(format="vagent.cinema.episode/1", shots=[dict(id="a", start=0), dict(id="b", start=0.5)],
                 fps=6, duration=1)
    rows = [dict(frame=i, id="a" if i < 3 else "b", lead=[1, 2, i / 8],
                 tool=[i / 4, 0.5, 1], arms=[0, 1], touch=None if i < 3 else 0,
                 feet=[[0, 0, 0], [1, 0, 0]]) for i in range(6)]
    scope = dict(frames=6, warning_frames=3 if penetration else 0, threshold_mm=2,
                 max_penetration_mm=5 if penetration else 0, ranges=[[1, 2], [5, 5]] if penetration else [])
    measured = dict(frames=6, samples=30, max_position_error_mm=0.05, bench=scope)
    audio = dict(sample_rate=48000, samples=48000, cues=[dict(sound="bounce", sample=24000, frame=3)])
    take = {"Stage.blend": save(root, "Stage.blend", b"scene"), "scene_key": film_key(board)}
    for name, values in (("poses", rows), ("readback", measured), ("support", [])):
        asset = f"build/{name}.json"
        take[asset] = save(root, asset, values)
    save(root, "build/take.json", take)
    save(root, "build/sound.json", audio)
    save(root, "review.json", dict(board_key=fingerprint(board), frames=6, fps=6, sound=audio,
                                  source_sha256=take["Stage.blend"], rig=dict(readback=measured)))
    return board


def issues(result, kind):
    return [f for f in result["findings"] if f["type"] == kind]


def test_capture_distinguishes_camera_space_from_world_and_cue(tmp_path):
    board = capture(tmp_path)
    result = inspect_scene(tmp_path, board, trusted=True)
    curves = result["signals"]
    assert curves["touch"] == [None] * 3 + [0] * 3
    assert curves["lead.2"] == [n / 8 for n in range(6)]
    assert "lead.in_frame" not in curves
    assert curves["feet.0.2"] == [0] * 6
    assert curves["tool.in_frame"] == [1] * 5 + [0]
    assert curves["bounce.cue"] == [0, 0, 0, 1, 0, 0]
    assert result["coverage"]["signal_sources"]["bounce.cue"] == "build/sound.json"
    assert all(row["verdict"] == "pass" for row in result["findings"])
    assert result["coverage"]["pose_frames"] == 6
    assert result["coverage"]["readback_samples"] == 30
    json.dumps(result, allow_nan=False)


def test_geometry_findings_retain_every_interval(tmp_path):
    board = capture(tmp_path, penetration=True)
    take = load(tmp_path, "build/take.json")
    name = "build/support.json"
    take[name] = save(tmp_path, name, [[1, {"toe": -8.1}], [2, {"toe": -5.0}], [4, {"leg": -5.0}]])
    save(tmp_path, "build/take.json", take)
    result = inspect_scene(tmp_path, board, trusted=True)
    for kind, expected in (("surface_penetration", [(1, 3), (5, 6)]), ("floor_penetration", [(1, 3), (4, 5)])):
        items = issues(result, kind)
        assert [(x["start_frame"], x["end_frame_exclusive"]) for x in items] == expected
        assert all(x["verdict"] == "fail" and x["evidence"] for x in items)


def test_outdated_shot_or_missing_evidence_does_not_imply_pass(tmp_path):
    board = capture(tmp_path)
    result = inspect_scene(tmp_path, board, trusted=False)
    assert not result["signals"] and result["findings"][0]["verdict"] == "unknown"
    board["shots"][1]["start"] = 0.75
    result = inspect_scene(tmp_path, board, trusted=True)
    assert "lead.2" not in result["signals"]
    assert issues(result, "pose_evidence")[0]["verdict"] == "error"
    assert inspect_scene(tmp_path, {"format": "other"}, trusted=True)["findings"] == []


@pytest.mark.parametrize("corruption", ["bad_digest", "out_of_order", "wrong_shot", "missing", "redirected"])
def test_damaged_pose_ledger(tmp_path, corruption):
    root = tmp_path / "project"
    board = capture(root)
    name = "build/poses.json"
    poses = load(root, name)
    if corruption == "missing":
        (root / name).unlink()
    elif corruption == "redirected":
        (root / name).rename(tmp_path / "other.json")
        (root / name).symlink_to(tmp_path / "other.json")
    else:
        if corruption == "wrong_shot":
            poses[2]["id"] = "b"
        else:
            poses[3], poses[4] = poses[4], poses[3]
        digest = save(root, name, poses)
        if corruption != "bad_digest":
            take = load(root, "build/take.json")
            take[name] = digest
            save(root, "build/take.json", take)
    result = inspect_scene(root, board, trusted=True)
    assert not result["coverage"]["pose_frames"] and "touch" not in result["signals"]
    assert issues(result, "pose_evidence")[0]["verdict"] == ("unknown" if corruption == "missing" else "error")


def test_sound_and_picture_clocks_come_from_different_records(tmp_path):
    board = capture(tmp_path)
    sound = load(tmp_path, "build/sound.json")
    sound["cues"][0]["frame"] = 4
    save(tmp_path, "build/sound.json", sound)
    mismatch = inspect_scene(tmp_path, board, trusted=True)
    assert issues(mismatch, "cue_evidence")[0]["verdict"] == "error"
    report = load(tmp_path, "review.json")
    report["sound"] = sound
    save(tmp_path, "review.json", report)
    wrong = inspect_scene(tmp_path, board, trusted=True)
    assert issues(wrong, "cue_clock")[0]["start_frame"] == 4
    assert "bounce.cue" not in wrong["signals"] and "lead.2" in wrong["signals"]


def test_asset_integrity_does_not_depend_on_role_name(tmp_path):
    board = capture(tmp_path)
    path = "library/guest/guest.blend"
    digest = save(tmp_path, path, b"model")
    save(tmp_path, "library/guest/character.json", dict(id="character.fawn", sha256=digest))
    assert issues(inspect_scene(tmp_path, board, trusted=True), "character_model")[0]["verdict"] == "pass"
    save(tmp_path, path, b"another model")
    assert issues(inspect_scene(tmp_path, board, trusted=True), "character_model")[0]["verdict"] == "fail"


def test_v2_archive_summary_never_becomes_a_curve(tmp_path):
    board = dict(format="vagent.animation/2", asset_lock="lock", movie="animation_v2_optimized_60s.mp4")
    binding = dict(digest="lock", appearance={"character.bird": "coat-a"})
    save(tmp_path, "build/film/jobs.json", [dict(binding=binding)])
    geom = dict(covered_frames=2, unmeasured_frames=3, planted_slips=[[1, "toe"], [2, "toe"]])
    identity = dict(asset_lock="lock", appearance=binding["appearance"], jobs_compared=1)
    report = dict(format="vagent.animation-review/2", frames=5,
                  evidence=dict(frames=dict(decoded=5), geometry=geom, asset_identity=identity))
    save(tmp_path, "animation_v2_full_qa.json", report)
    result = inspect_scene(tmp_path, board, trusted=True)
    assert not result["signals"] and result["coverage"]["historical_rig_frames"] == 2
    assert issues(result, "pose_evidence")[0]["verdict"] == "unknown"
    assert issues(result, "foot_slip")[0]["end_frame_exclusive"] == 3
    binding["appearance"]["character.bird"] = "coat-b"
    save(tmp_path, "build/film/jobs.json", [dict(binding=binding)])
    assert issues(inspect_scene(tmp_path, board, trusted=True), "asset_binding")[0]["verdict"] == "fail"


def test_reject_replaced_job_before_consuming_measurements(tmp_path):
    board = dict(format="vagent.animation/2", movie="animation_v2_optimized_9s.mp4")
    save(tmp_path, "build/slice/job.json", dict(key="replacement"))
    save(tmp_path, "animation_v2_qa_report.json", dict(
        format="vagent.animation-review/2", job_key="approved", frames=1,
        evidence=dict(frames=dict(decoded=1), geometry=dict(covered_frames=1, unmeasured_frames=0))))
    result = inspect_scene(tmp_path, board, trusted=True)
    assert not result["signals"] and result["coverage"]["pose_frames"] == 0
    assert issues(result, "scene_evidence")[0]["verdict"] == "error"
