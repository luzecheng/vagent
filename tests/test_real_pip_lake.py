"""Acceptance checks against the independently rendered Episode 2 alpine lake."""

import numpy as np
import pytest
from PIL import Image

from robotfilm import real_pip_lake as lake


@pytest.mark.parametrize(
    "seconds,mean,cloud,ripple",
    [
        (0.00, [110.4263, 104.2808, 109.3257], [182, 168, 129], [159, 160, 115]),
        (12.48, [110.3709, 104.2295, 109.3237], [226, 193, 159], [70, 89, 100]),
        (42.00, [109.7268, 104.0153, 109.1248], [209, 154, 143], [70, 89, 100]),
        (84.00, [109.0411, 103.6826, 108.7869], [183, 163, 133], [70, 90, 100]),
    ],
)
def test_episode_two_keyframes(seconds, mean, cloud, ripple):
    frame = lake.paint(seconds)
    assert isinstance(frame, Image.Image)
    assert frame.mode == "RGB" and frame.size == (1080, 1920)
    np.testing.assert_allclose(np.asarray(frame).mean(axis=(0, 1)), mean, atol=0.04)
    np.testing.assert_allclose(frame.getpixel((997, 359)), cloud, atol=2)
    np.testing.assert_allclose(frame.getpixel((677, 1876)), ripple, atol=2)
    assert frame.getpixel((56, 524)) == (255, 240, 202)  # Snow
    assert frame.getpixel((1026, 1247)) == (10, 39, 53)  # Foreground pine


def test_long_lesson_keeps_clouds_and_water_moving_and_supports_seeks():
    # A one-way cloud crop runs out of texture after the length of the pilot.
    first = np.array(lake.paint(600.0))
    later = np.array(lake.paint(603.0))
    assert (first[:300] != later[:300]).mean() > 0.2
    assert (first[1230:1700] != later[1230:1700]).mean() > 0.15
    assert np.array_equal(first, np.asarray(lake.paint(600.0)))
