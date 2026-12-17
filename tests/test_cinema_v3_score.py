"""Local cue scheduling, audio format and dynamics for the rain short."""
import json

import numpy as np
import pytest
from scipy.io import wavfile

from vagent.animation.cinema_v3.score import render


EVENTS = dict(steps=[i/3 for i in range(11)], stop=3.48, splash=4.55, lens=5.18,
              peek=6.45, click=7.55)


def test_stereo_and_audible_cues(tmp_path):
    path = tmp_path / "fresh" / "rain.wav"
    report = render(path, EVENTS)
    rate, samples = wavfile.read(path)
    assert rate == report["sample_rate"] == 48000
    assert samples.dtype == np.int16 and samples.shape == (384000, 2)
    data = samples.astype(float) / 32768
    assert .5 < report["peak"] == np.abs(data).max() < .8
    assert .065 < np.sqrt(np.mean(data**2)) < .16
    assert 0 < np.corrcoef(data.T)[0, 1] < .98
    assert not samples[[0, -1]].any()
    cues = json.loads(json.dumps(report))["cues"]
    assert [cue["sample"] for cue in cues[:-5]] == [i * 16000 for i in range(11)]
    for cue in cues[-5:]:
        n = cue["sample"]
        assert n == round(EVENTS[cue["sound"]] * rate)
        # A nearby transient or phrase must actually play at the recorded beat.
        assert np.linalg.norm(data[n:n+4800]) > 1.35 * np.linalg.norm(data[n-4800:n])


def test_repeatable_and_shared_final_contact(tmp_path):
    # The final gait marker sometimes lands a fraction of a sample after the stop.
    at = EVENTS["stop"]
    events = dict(EVENTS, steps=[at + 1e-15])
    one = tmp_path / "full.wav"
    two = tmp_path / "without_double_strike.wav"
    render(one, events, duration=8.125)
    render(two, dict(events, steps=[]), duration=8.125)
    assert wavfile.read(one)[1].shape == (390000, 2)
    assert one.read_bytes() == two.read_bytes()


@pytest.mark.parametrize("override", [
    {"steps": [-.1]}, {"steps": [.6, .4]}, {"stop": 4.9}, {"lens": float("nan")},
    {"click": 8.0}, {"click": 8.0 - 1e-8},
])
def test_invalid_cues_never_write_audio(tmp_path, override):
    path = tmp_path / "no.wav"
    with pytest.raises(ValueError):
        render(path, dict(EVENTS, **override))
    assert not path.exists()
