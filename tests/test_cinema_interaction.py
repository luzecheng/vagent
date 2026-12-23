"""Contact regressions from the E05 chase and different staging for a new shot."""

from dataclasses import replace
from math import atan2, dist, hypot, pi, sin

import pytest

from vagent.animation.cinema_v31.interaction import Climb, SocketProp


NET = SocketProp(length=hypot(104, 196), angle=atan2(104, 196), radius=130, depth=36)
LADDER = Climb(
    origin=(206, -50),
    yaw=0.74,
    start=((-180, 605, 284), (-116, 605, 300)),
    rungs=5,
    rise=92,
    run=44,
    rung=(33.5, 65),
    top=(31, 27),
    half_width=29,
    lift=18,
)


@pytest.mark.parametrize("prop", [NET, SocketProp(length=0.71, radius=0.08, angle=-0.4, depth=-0.1)])
def test_grip_drives_one_rigid_assembly_in_either_direction(prop):
    grip = (21, -12, 9)
    for angle in (-2.1, -0.53, 0.8, 2.9, -1.2):
        end, centre, tilt = prop.from_grip(grip, angle)
        assert tilt - angle == pytest.approx(prop.angle)
        assert dist(centre, end) == pytest.approx(prop.radius)
        assert dist(end, grip) == pytest.approx(hypot(prop.length, prop.depth))
        assert prop.socket(centre, tilt) == pytest.approx(end)
        path, near, far = prop.shaft_path(end, tilt)
        assert path[0] == end
        assert path[-1] == pytest.approx(grip)
        assert tuple((a + b) / 2 for a, b in zip(near, far)) == pytest.approx(grip)


def test_switching_to_hook_preserves_the_existing_socket():
    end, centre, tilt = NET.from_grip((284, -44, 89), -NET.angle)
    assert centre == (610, -148, 53)
    assert NET.socket(centre, tilt) == end == (480, -148, 53)
    path, near, far = NET.shaft_path(end, tilt, flex=1.42)
    assert path[0] == end
    assert path[-1] == pytest.approx((405.7752152184842, 41.701120587245384, 89))
    assert near == pytest.approx((398.96828235739895, 14.851574911061817, 84.5))
    assert far == pytest.approx((417.21600722167284, 66.92691524930837, 93.5))


@pytest.mark.parametrize("flex", [-1.42, 0, 0.0000001, 1.42])
def test_bend_is_a_constant_length_arc_with_uniform_depth(flex):
    end = (40, 2, 51)
    n = 36
    path, _, _ = NET.shaft_path(end, 0.34, flex, segments=n)
    assert len(path) == n + 1
    chord = NET.length / n if not flex else 2 * NET.length * sin(flex / (2 * n)) / flex
    for a, b in zip(path, path[1:]):
        assert dist(a[:2], b[:2]) == pytest.approx(chord)
        assert b[2] - a[2] == pytest.approx(NET.depth / n)


def test_chase_stops_in_front_then_leads_with_one_foot():
    assert LADDER.beats == 7
    for side, sole in zip((-1, 1), LADDER.start):
        assert LADDER.striding(side, -1) == sole
        assert LADDER.striding(side, 0) == sole
    assert LADDER.striding(1, 0.3) == LADDER.start[1]
    assert LADDER.striding(-1, 0.3)[1] < LADDER.start[0][1]
    assert LADDER.striding(-1, 1) == pytest.approx((-7.587643017179403, 493.5, 140.90918980071638))
    assert LADDER.striding(-1, 2.5) == pytest.approx(
        (38.28146967435488, 294.65584992603607, 90.67412410343522)
    )


@pytest.mark.parametrize("rungs,lead", [(1, 1), (4, 1), (5, -1)])
def test_foot_targets_follow_the_same_rotated_steps_and_finish_together(rungs, lead):
    climb = replace(LADDER, rungs=rungs, lead=lead, yaw=pi / 2, origin=(300, 40))
    # Access out of order, as during random frame review and parallel rendering.
    for beat in reversed(range(1, climb.beats + 1)):
        side = lead if beat % 2 else -lead
        j = rungs + 1 - beat
        y, out = (33.5 + 92 * j, 65 + 44 * j) if j > 0 else (31, 27)
        mark = (300 - out, y, 40 + side * 29)
        assert climb.striding(side, beat) == pytest.approx(mark)
        assert climb.striding(side, beat + 0.2) == pytest.approx(mark)
    for side in (-1, 1):
        assert climb.striding(side, climb.beats) == pytest.approx(climb.stair(side * 29, 31, 27))


def test_reject_start_between_the_rails_even_if_its_screen_position_looks_clear():
    inside = LADDER.stair(0, 605, 150)
    with pytest.raises(ValueError, match="in front"):
        replace(LADDER, start=(LADDER.start[0], inside))


@pytest.mark.parametrize(
    "changes", [dict(rungs=0), dict(lead=0), dict(stance=2), dict(rise=-1), dict(yaw=float("nan"))]
)
def test_invalid_gait_fails_before_the_first_frame(changes):
    with pytest.raises(ValueError):
        replace(LADDER, **changes)


def test_invalid_prop_fails_before_sampling():
    with pytest.raises(ValueError):
        SocketProp(length=0)
    with pytest.raises(ValueError):
        NET.shaft_path((0, 0, 0), 0, segments=0)
    with pytest.raises(ValueError):
        NET.shaft_path((0, 0, 0), 0, flex=float("inf"))
