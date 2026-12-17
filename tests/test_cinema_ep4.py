"""Timing and delivery invariants of the fourth studio episode."""

from math import hypot
import json
import pytest
from vagent.animation.cinema_ep4 import block, checks, story, music, rhythm, workflow
from vagent.animation.cinema_ep2.screening import ScreenBoard
from vagent.animation.cinema_v3 import workflow as cinema


def act(n):
    return block.actions(n / 24, story.plan()["action"])


def test_board_and_routing(tmp_path, monkeypatch):
    story.init(tmp_path)
    doc = workflow.board_at(tmp_path)
    board = ScreenBoard.model_validate(doc)
    assert len(board.marks) == 45 and board.marks[-1] == 1416
    assert all(story.cut(k / 24) == (row.id, 0.0) for k, row in zip(board.marks, board.shots))
    monkeypatch.setattr(workflow, "run", lambda root, phase, library: (root, phase))
    assert cinema.run(tmp_path, "preview") == (tmp_path, "preview")
    doc["shots"][2]["start"] += 0.25
    (tmp_path / "animation.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        workflow.board_at(tmp_path)


def test_locked_portraits():
    for blink, pair in zip(story.FLASHES[:3], [(1, 0), (0, 1), (0, 0)]):
        for n in [blink - 3, blink - 1]:
            assert act(n)["owl_eyes"] == pytest.approx(pair, abs=0.001)
    assert tuple(round(v * 24) for k, v in music.MARKS.items() if k.startswith("shutter_")) == story.FLASHES


def test_three_echoes():
    for n, (src, dst, k) in zip(
        story.MIRRORS, [("owl_eyes", "lids", 0), ("owl_wings", "hands", 0), ("owl_wings", "hands", 1)]
    ):
        assert act(n)[src][k] > 0.99 and act(n)[dst][k] < 0.001
        assert act(n + 9)[dst][k] > 0.99
        assert story.cut(n / 24)[0] == story.cut((n + 9) / 24)[0] == "echo"


def test_finale_motion():
    assert all(rhythm.step_at(i, True) == 1 for i in range(1176, 1440))
    assert sum(i % rhythm.step_at(i, True) == 0 for i in range(1440)) == 656
    assert act(1287)["z"] == 0 and act(1287)["owl_z"] > 0.8
    assert act(1302)["z"] == pytest.approx(0.79, abs=0.0002)
    assert [act(n)["z"] for n in range(1341, 1354)] == pytest.approx([0.79] * 13)
    assert all(act(n)["z"] > act(n + 1)["z"] for n in range(1353, 1365))
    assert act(1365)["z"] == 0 and act(1365)["owl_z"] > 0.8
    assert story.FLASHES[-1] - 1365 == 6
    assert int(music.MARKS["print_final"] * 24) == 1383


def test_chair_stops_before_crate():
    assert block.chair(28) + 0.2 == pytest.approx(block.BOX[0] - 0.21)
    assert block.chair(28.25) < block.chair(28)
    assert act(696)["z"] > 1
    assert (act(720)["x"], act(720)["y"]) == pytest.approx(block.BASKET[:2])


def test_knees_clear_rim_during_landing_slide_and_launch():
    assert act(462)["bend"] == act(680)["bend"] == 0
    # The last fully bent frame is F673. F674 is airborne and starts to unfold.
    assert 0 < act(674)["bend"] < 1 and act(674)["z"] > block.SEAT_TOP
    for n in range(471, 674):
        a = act(n)
        assert a["bend"] == 1
        if 474 <= n <= 672:
            assert a["seat"] == 1
            assert (a["x"], a["y"]) == pytest.approx((a["chair"], block.LANE))
        for side in (-1, 1):
            knee, foot, _ = block.ride_leg(n / 24, side, 1)
            assert hypot(*knee[:2]) > block.SEAT_RADIUS + 0.04
            assert knee[2] + a["z"] > block.SEAT_TOP + 0.04
            assert foot[2] < knee[2]


def test_push_off_contacts_and_return_path():
    for n in (491, 492, 493):
        _, foot, _ = block.ride_leg(n / 24, 1, 1)
        assert (act(n)["x"] + foot[0], foot[1], foot[2] + act(n)["z"]) == pytest.approx(
            (block.chair(20.45) + 0.111, -0.225, 0.002)
        )
    for n in (636, 637, 638):
        _, foot, reach = block.ride_leg(n / 24, -1, 0)
        assert reach == 1
        assert act(n)["x"] + foot[0] - 0.082 == pytest.approx(block.BUMPER)
    for n in range(1020, 1048):
        a = act(n)
        assert hypot(a["x"] - a["chair"], a["y"] - block.LANE) > block.SEAT_RADIUS + 0.20


@pytest.mark.parametrize("frames, warnings", [(1439, 0), (1440, 1)])
def test_reject_incomplete_or_clipping_take(frames, warnings):
    rows = [dict(frame=n, id=story.cut(n / 24)[0]) for n in range(1440)]
    measured = dict(
        frames=1440,
        max_position_error_mm=0,
        rolling_stool=dict(frames=frames, warning_frames=warnings),
    )
    with pytest.raises(ValueError, match="rolling stool"):
        checks.performance(rows, measured)


def test_preview_needed_before_render(tmp_path):
    story.init(tmp_path)
    (tmp_path / "build/preview_review.json").write_text('{"preview":false}')
    with pytest.raises(ValueError, match="animatic"):
        workflow.require_preview(tmp_path, story.plan())
