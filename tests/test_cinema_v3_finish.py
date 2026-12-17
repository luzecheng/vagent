"""CPU tests for Cinema V3 display grading and localized wet-lens optics."""
import numpy as np
import pytest

from vagent.animation.cinema_v3.finish import process

# Each effect can be switched off while preserving a pixel-exact input.
OFF = dict(warmth=0, bloom=0, vignette=0, grain=0, droplets=0)


def _plate():
    y, x = np.indices((216, 384))
    return np.stack([x % 256, y, 128 + 79 * np.sin(x * .86)], axis=-1).astype(np.uint8)


def test_bypass_and_input_contract():
    plate = _plate()
    for settings in (OFF, {"enabled": False}):
        out = process(plate, 5.3, settings)
        assert not np.shares_memory(plate, out)
        np.testing.assert_array_equal(out, plate)
    with pytest.raises(ValueError, match="uint8 RGB"):
        process(plate / 255, 0., {})
    with pytest.raises(ValueError, match="uint8 RGB"):
        process(plate[..., 0], 0., {})


def test_midtone_warmth_preserves_black_and_white_and_vignette_favors_center():
    neutral = np.full((135, 240, 3), 128, dtype=np.uint8)
    neutral[0, :2] = [[0, 0, 0], [255, 255, 255]]
    graded = process(neutral, 0., {**OFF, "warmth": .04})
    np.testing.assert_array_equal(graded[0, :2], neutral[0, :2])
    r, g, b = graded[64, 120]
    assert 132 > r > g > b > 124
    darkened = process(neutral, 0., {**OFF, "vignette": .07})
    assert darkened[64, 120, 0] == 128
    assert 116 < darkened[-1, -1, 0] < 128


def test_bloom_is_localized_around_highlights():
    plate = np.zeros((216, 384, 3), np.uint8)
    plate[80:120, 128:160] = 255
    result = process(plate, 1., {**OFF, "bloom": .12})
    assert 0 < result[100, 161, 0] < 24
    assert result[100, 140, 0] == 255
    assert not result[0].any()


def test_grain_is_repeatable_across_random_access_and_channels():
    mid = np.full((216, 384, 3), 128, np.uint8)
    settings = {**OFF, "grain": .7, "fps": 30, "seed": 3}
    frame = process(mid, 2., settings)
    other = process(mid, 2. + 1 / 30, settings)
    assert not np.array_equal(frame, other)
    np.testing.assert_array_equal(frame, process(mid, 2., settings))
    np.testing.assert_array_equal(frame[..., 0], frame[..., 2])
    assert .65 < frame.std() < .85


def test_lens_event_is_seekable_local_and_slides_down_the_frame():
    plate = _plate()
    settings = {**OFF, "droplets": .9, "drop_duration": 1., "drop_radius": .05,
                "drop_center": [.54, .45], "satellites": False}
    for t in (.9, 2., 3.):
        np.testing.assert_array_equal(process(plate, t, settings, lens_time=1.), plate)
    np.testing.assert_array_equal(process(plate, 1.25, settings, lens_time=None), plate)
    early = process(plate, 1.23, settings, lens_time=1.)
    late = process(plate, 1.8, settings, lens_time=1.)
    ey, ex = np.nonzero(np.any(early != plate, axis=2))
    ly, lx = np.nonzero(np.any(late != plate, axis=2))
    assert abs(ex.mean() / 384 - .54) < .02 and abs(ey.mean() / 216 - .45) < .02
    assert np.ptp(ex) < 32 and np.ptp(ey) < 32
    assert ly.mean() - ey.mean() > 55 and abs(lx.mean() - ex.mean()) < 12
    flat = process(plate, 1.23, {**settings, "refraction": 0}, lens_time=1.)
    assert np.count_nonzero(flat != early) > 120
    np.testing.assert_array_equal(plate, _plate())


@pytest.mark.parametrize("center", [(0, 0), (1, 1), (-.5, .2)])
def test_cropped_drops_do_not_wrap_at_the_image_boundary(center):
    plate = _plate()
    result = process(plate, 5.46, {**OFF, "droplets": 1., "drop_center": center, "satellites": False})
    np.testing.assert_array_equal(result[50:-50, 50:-50], plate[50:-50, 50:-50])
