"""Regressions from episode five. No Blender, network, MP4 or production folder required."""
import json
from pathlib import Path

import pytest

from vagent import cli
from vagent.animation.cli import scaffold
from vagent.qa import lessons, motion, motion_review as qa


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/animation/interaction"


def put(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def take(tmp_path, monkeypatch):
    board = json.loads((EXAMPLE / "animation.json").read_bytes())
    plan = json.loads((EXAMPLE / "motion_plan.json").read_bytes())
    put(tmp_path / "animation.json", board)
    put(tmp_path / "motion_plan.json", plan)
    movie = tmp_path / board["movie"]
    movie.write_bytes(b"measured study")
    monkeypatch.setattr(qa, "_clock", lambda path: (276, 24))
    signals = {c["id"]: {k: [100 if k == "front_clearance" else 0] * 276
                         for k in c["metrics"]} for c in plan["checks"]}
    motion.record(tmp_path, board, plan, movie, signals, frames=276, fps=24)
    return board, plan, movie, signals


def test_editor_automatically_gets_related_actions(tmp_path):
    script = tmp_path / "story.txt"
    script.write_text("The rabbit held a broom. A fox climbed the ladder. A coat hung on a hook.")
    root = tmp_path / "episode"
    scaffold(script, root)
    plan = json.loads((root / "build/motion_brief.json").read_bytes())
    assert plan["status"] == "unknown"
    assert [r["lesson"] for r in plan["checks"]] == ["joined_prop", "approach", "support"]
    assert "SocketProp" in (root / "build/motion_brief.md").read_text()
    assert not (root / "build/motion_review.json").exists()
    assert qa.prepare(root, dict(shots=[dict(text="The rain stopped.")]))["status"] == "not_matched"


def test_curated_lesson_is_picked_up_by_next_board_without_a_new_release(tmp_path, monkeypatch):
    monkeypatch.setattr(lessons, "DIRECTORY", tmp_path)
    board = dict(shots=[dict(id="scene01", text="门闩松了。")])
    assert not lessons.match_shots(board)
    put(tmp_path / "latch.json", dict(title="闩与锁孔", source="上集", terms=["门闩"],
        prevention="锁住后门板停止", reuse="latch.pose", metrics=["latch_gap"]))
    assert lessons.match_shots(board) == {"latch": ["scene01"]}
    put(tmp_path / "support.json", {})
    with pytest.raises(ValueError, match="duplicate"):
        lessons.catalog()


def test_real_lesson_discovery():
    shots = [dict(text="卷卷坐上滑椅，随后弹射出去。", id="chair")]
    found = lessons.match_shots(dict(shots=shots))
    assert found["rebound"] == found["seated"] == ["chair"]
    assert lessons.match_shots(dict(shots=[dict(id=42, narration="杆端连接着捕虫网。")])) == {
        "joined_prop": ["42"]}


def test_check_and_cli_are_offline(take, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "load_env_file", lambda: pytest.fail("offline"))
    assert cli.main(["animation", "checks"]) == 0
    assert cli.main(["animation", "checks", str(tmp_path), "--strict"]) == 0
    report = json.loads((tmp_path / "build/motion_review.json").read_bytes())
    assert report["status"] == "pass" and len(report["checks"]) == 3
    assert all(r["measured"] for r in report["checks"])
    assert report["movie_sha256"] == motion.digest(take[2])


@pytest.mark.parametrize(("item","metric","index","bad"), [
    ("net", "joint_gap", 26, 3), ("net", "angle_error", 45, .02),
    ("net", "length_error", 64, 7), ("ladder", "front_clearance", 62, -4),
    ("ladder", "foot_error", 75, 30), ("hook", "contact_error", 130, 5),
    ("hook", "anchor_drift", 231, 12),
    ("hook", "parts_changed", 129, motion.part_delta(["rim","hook"], ["rim","hook","pin42"])),
])
def test_single_bad_frame_is_reported_and_stops_delivery(tmp_path, take, item, metric, index, bad):
    board, plan, movie, signals = take
    signals[item][metric][index] = bad
    motion.record(tmp_path, board, plan, movie, signals, frames=276, fps=24)
    with pytest.raises(ValueError, match="异常"):
        qa.check_project(tmp_path)
    report = json.loads((tmp_path / "build/motion_review.json").read_bytes())
    row = next(c for c in report["checks"] if c["id"] == item)
    assert row["status"] == "fail"
    assert row["findings"][0]["frame"] == index
    assert row["findings"][0]["count"] == 1


def test_flex_is_allowed_but_joint_must_stay_attached(tmp_path, take):
    board, plan, movie, signals = take
    signals["net"]["length_error"][190] = 25
    motion.record(tmp_path, board, plan, movie, signals, frames=276, fps=24)
    assert qa.check_project(tmp_path)["status"] == "pass"
    assert motion.part_delta(["grip","rim"], ["grip","grip"]) == 2


@pytest.mark.parametrize("change", ["movie","plan","board","rate","duration","missing","nan","truncated","null"])
def test_different_edit_or_incomplete_evidence_cannot_pass(tmp_path, take, monkeypatch, change):
    board, plan, movie, signals = take
    if change == "movie":
        movie.write_bytes(b"other edit")
    if change == "plan":
        plan["checks"][0]["metrics"]["joint_gap"]["limit"] = 1
        put(tmp_path / "motion_plan.json", plan)
    if change == "board":
        put(tmp_path / "rendered.json", dict(board, title="new cut"))
    if change in ("rate", "duration"):
        monkeypatch.setattr(qa, "_clock", lambda _: (276, 25) if change == "rate" else (2400, 24))
    if change in ("missing","nan","truncated","null"):
        path = tmp_path / "build/motion_samples.json"
        data = json.loads(path.read_bytes())
        samples = data["signals"]["net"]
        if change == "missing":
            del samples["joint_gap"]
        elif change == "truncated":
            samples["joint_gap"].pop()
        else:
            samples["joint_gap"][19] = float("nan") if change == "nan" else None
        put(path, data)
    with pytest.raises(ValueError, match="待复核"):
        qa.check_project(tmp_path, strict=True)


def test_candidate_preserves_previous_master_and_report(tmp_path, take):
    board, _, master, _ = take
    qa.check_project(tmp_path)
    prev = (tmp_path / "build/motion_review.json").read_bytes()
    new = tmp_path / "new.mp4"
    new.write_bytes(b"unverified")
    with pytest.raises(ValueError, match="motion_candidate"):
        qa.write_checks(tmp_path, board, movie=new, candidate=master.name)
    assert (tmp_path / "build/motion_candidate.mp4").read_bytes() == new.read_bytes()
    assert master.read_bytes() == b"measured study"
    assert (tmp_path / "build/motion_review.json").read_bytes() == prev


def test_shot_hints_never_pass_without_measurements(tmp_path):
    board = dict(shots=[dict(text="卷卷把一把扫帚挂在钩子上。")])
    put(tmp_path / "animation.json", board)
    assert qa.check_project(tmp_path)["status"] == "unknown"
    with pytest.raises(ValueError):
        qa.check_project(tmp_path, strict=True)


def test_reversed_phases_and_omitted_constraint_rejected(take):
    _, plan, _, _ = take
    metrics = plan["checks"][1]["metrics"]
    metrics["front_clearance"]["ranges"] = [[75,78]]
    with pytest.raises(ValueError, match="precede"):
        qa.Plan.model_validate(plan)
    metrics.pop("foot_error")
    with pytest.raises(ValueError, match="missing measurement"):
        qa.Plan.model_validate(plan)


def test_physical_readback_on_another_prop_and_support():
    import math

    # A perpendicular racket turned to the opposite side is still 90 degrees
    # away in unsigned angle. The signed measurement must catch the flip.
    pos = ((0, 0, 1), (3, 0, 1), (3, 0, 1))
    spec = dict(rest_length=3, rest_angle=math.pi / 2)
    good = motion.socket_errors(*pos, (0, 1), **spec)
    assert not any(good.values())
    bad = motion.socket_errors(*pos, (0, -1), **spec)
    assert bad["angle_error"] == math.pi
    assert motion.front_clearance([(9, 1), (7, 3)], (6, 2), (3, 0), margin=2) == -1
    moving = motion.support_errors((9, 6), (10, 6), rest_offset=(-1, 0), contact_distance=1)
    assert moving == {"anchor_drift": 0., "contact_error": 0.}
    with pytest.raises(ValueError):
        motion.socket_errors(*pos, (0, 0), **spec)


def test_orphaned_measurements_cannot_drop_a_check(take, tmp_path):
    (tmp_path / "motion_plan.json").rename(tmp_path / "old-plan.json")
    with pytest.raises(ValueError, match="Restore"):
        qa.check_project(tmp_path)


def test_explicit_edits_have_their_own_report(tmp_path, take):
    board, _, _, _ = take
    qa.check_project(tmp_path)
    delivery = tmp_path / "build/motion_review.json"
    before = delivery.read_bytes()
    edit = tmp_path / "edit.json"
    put(edit, dict(board, title="new cut"))
    assert qa.check_project(tmp_path, board_path=edit)["file"] == "build/motion_brief.md"
    alternate = tmp_path / "alternate.mp4"
    alternate.write_bytes(b"another cut")
    with pytest.raises(ValueError, match="motion_inspection"):
        qa.check_project(tmp_path, video=alternate)
    assert delivery.read_bytes() == before

