"""Picture timing, stereo movement and the audible pauses in episode four."""

import json

import numpy as np
import pytest
from scipy.io import wavfile

from vagent.animation.cinema_ep2 import music as instruments
from vagent.animation.cinema_ep4 import music


@pytest.fixture(scope="module", params=("local", "portable"))
def master(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("copycat")
    with pytest.MonkeyPatch.context() as patch:
        if request.param == "portable":
            patch.setattr(instruments, "_voice", lambda part, midi: None)
        report = music.build(root)
    if request.param == "portable":
        assert report["instrument_bank"] == "synth"
    assert report == json.loads((root / "build/sound.json").read_text())
    sr, pcm = wavfile.read(root / "build/mix.wav")
    assert sr == report["sample_rate"] == 48000
    assert pcm.dtype == np.int16
    return report, pcm.astype(np.float32) / 32768


def test_stereo_master(master):
    report, pcm = master
    assert pcm.shape == (2880000, 2)
    assert report["duration"] == 60 and report["fps"] == 24 and report["channels"] == 2
    assert report["samples"] == len(pcm) == report["duration"] * report["sample_rate"]
    assert not pcm[[0, -1]].any()
    assert .5 < report["peak"] == np.abs(pcm).max() < .70
    assert -17.6 < report["lufs"] < -15.5
    assert .25 < np.corrcoef(pcm.T)[0, 1] < .98
    assert {v.split("/")[-1] for v in report["voices"]} == {
        "horn", "short", "pipe", "strings", "flute", "reed"
    }


def test_echo_and_shutter_frames(master):
    report, _ = master
    frames = {c["sound"]: c["frame"] for c in report["cues"]}
    assert list(frames.values()) == sorted(set(frames.values()))
    assert [f for name, f in frames.items() if name.startswith("shutter_")] == [144, 240, 1092, 1371]
    for cue in report["cues"]:
        assert report["events"][cue["sound"]] == cue["time"]
        assert cue["sample"] == round(cue["time"] * 48000) == cue["frame"] * 2000
    for i, frame in enumerate((264, 288, 306, 321, 333, 342, 351, 357), 1):
        assert frames[f"wink_{i}"] == frame
        assert frames[f"wink_{i}_copy"] == frame + 3
    for key in ("blink", "left", "right"):
        assert frames[key + "_copy"] - frames[key] == 9
    assert [frames[k] for k in ("music_stop", "look_down", "hold", "fall", "crash", "inverted")] == [
        1302, 1320, 1341, 1353, 1365, 1424
    ]


def test_direction_and_impacts(master):
    report, pcm = master
    at = {c["sound"]: c["sample"] for c in report["cues"]}
    for j in range(6):
        start = at[f"slide_{j+1}"]
        energy = np.mean(pcm[start:start+4800]**2, axis=0)
        # Leftward slides start on the right. The second pass runs the other way.
        assert energy[1-j%2] > 1.35 * energy[j%2]
    for name in ("faint", "seat", "crate", "basket", "hop", "land", "flight", "jump",
                 "fall", "crash", "inverted", "shutter_left", "shutter_right", "shutter_open",
                 "shutter_final"):
        n = at[name]
        assert np.mean(pcm[n:n+2000]**2) > 1.5 * np.mean(pcm[n-2000:n]**2), name


def test_midair_stop_and_hold(master):
    report, pcm = master
    at = {c["sound"]: c["sample"] for c in report["cues"]}
    stop, down, hold, fall = (at[k] for k in ("music_stop", "look_down", "hold", "fall"))
    # The room remains audible. A single hinge creak separates the two rests.
    room = np.mean(pcm[stop+4800:down]**2)
    assert 0 < room < .15 * np.mean(pcm[stop-4800:stop]**2)
    assert np.mean(pcm[down:down+4800]**2) > 5 * room
    assert 0 < np.mean(pcm[hold:fall]**2) < .03 * np.mean(pcm[fall:fall+4800]**2)
