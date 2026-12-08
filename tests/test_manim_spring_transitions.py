"""Tests for Remotion-inspired Spring physics and cinematic inter-act transitions in manim_kit."""
from __future__ import annotations

import inspect
import pytest

from robotfilm import manim_kit as mk


@pytest.mark.parametrize(
    "fn",
    [mk.spring_out, mk.snappy_spring, mk.bouncy_spring, mk.gentle_spring],
)
def test_spring_presets_pin_exact_endpoints(fn):
    assert fn(0.0) == 0.0
    assert fn(-0.1) == 0.0
    assert fn(1.0) == 1.0
    assert fn(1.2) == 1.0


def test_spring_overshoot_and_clamping_physics():
    xs = [i / 200.0 for i in range(201)]
    out_peak = max(mk.spring_out(x) for x in xs)
    snap_peak = max(mk.snappy_spring(x) for x in xs)
    bounce_peak = max(mk.bouncy_spring(x) for x in xs)
    gentle_vals = [mk.gentle_spring(x) for x in xs]

    # Underdamped presets produce authentic physical overshoot
    assert 1.02 < out_peak < 1.25
    assert 1.02 < snap_peak < 1.25
    assert bounce_peak > out_peak
    # Clamped / critically damped preset never overshoots
    assert max(gentle_vals) <= 1.0
    assert min(gentle_vals) >= 0.0

    # Snappy spring rises faster than gentle spring
    assert mk.snappy_spring(0.25) > mk.gentle_spring(0.25)


def test_make_spring_handles_underdamped_critical_and_overdamped():
    under = mk.make_spring(damping=12.0, stiffness=200.0, mass=1.0)
    crit = mk.make_spring(damping=20.0, stiffness=100.0, mass=1.0)  # zeta == 1.0
    over = mk.make_spring(damping=40.0, stiffness=100.0, mass=1.0)  # zeta == 2.0
    clamped = mk.make_spring(damping=10.0, stiffness=240.0, mass=1.0, overshoot_clamping=True)

    for fn in (under, crit, over, clamped):
        assert fn(0.0) == 0.0
        assert fn(1.0) == 1.0
        mid = fn(0.5)
        assert 0.2 < mid < 1.4

    assert max(under(i / 100.0) for i in range(101)) > 1.05
    assert max(over(i / 100.0) for i in range(101)) <= 1.0 + 1e-6
    assert max(clamped(i / 100.0) for i in range(101)) <= 1.0


def test_sky_stage_scene_exposes_three_structured_inter_act_transitions():
    for method_name in ("slide_cut", "zoom_through", "wipe_reveal"):
        assert hasattr(mk.SkyStageScene, method_name)
        sig = inspect.signature(getattr(mk.SkyStageScene, method_name))
        assert "outgoing" in sig.parameters
        assert "incoming" in sig.parameters
        assert "at" in sig.parameters
        assert "run_time" in sig.parameters

    assert callable(mk.spring_pop_in)
    assert callable(mk.spring_stagger)
    assert callable(mk.spring_eval)
