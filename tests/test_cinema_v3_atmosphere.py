import math

import numpy as np
import pytest

from vagent.animation.cinema_v3.atmosphere import _layout


def test_particle_layers_are_independent_and_repeatable():
    rain = _layout({"rain": 28}, 27)
    all_layers = _layout({"rain": 28, "snow": 7, "smoke": 2}, 27)
    assert len(all_layers) == 28 + 7 + 2*3
    assert rain == all_layers[:28]
    assert _layout({}, 27) == []
    assert rain != _layout({"rain": 28}, 28)
    for p in all_layers:
        a = p.pose(1.5)
        p.pose(7.6)
        assert a == p.pose(1.5)
        assert np.isfinite(a).all()
        assert a[0][1] > .35


def test_atmosphere_falls_or_rises_and_recycles_out_of_view():
    for p in _layout({"rain": 7, "snow": 6, "smoke": 2}, 213):
        start = (math.ceil(p.phase) - p.phase) * p.period
        z1, z2 = (p.pose(start + u*p.period)[0][2] for u in (.25, .65))
        assert (z2 > z1) == (p.kind == "smoke")
        for dt in (-1/24, 0., 1/24):
            scale = p.pose(start + dt)[2]
            assert max(scale[:2]) < .00001


@pytest.mark.parametrize("invalid", [-1, 2.0, "3", True])
def test_atmosphere_rejects_bad_counts(invalid):
    with pytest.raises(ValueError, match="snow"):
        _layout({"snow": invalid}, 12)
