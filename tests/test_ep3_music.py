"""Frame sync and the actual sound of episode three, with and without the local sampler."""
import json

import numpy as np
import pytest
from scipy.io import wavfile

from vagent.animation.cinema_ep2 import music as instruments
from vagent.animation.cinema_ep3 import music, story


@pytest.fixture(scope="module", params=("local", "portable"))
def master(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("quickstep")
    with pytest.MonkeyPatch.context() as patch:
        if request.param == "portable":
            patch.setattr(instruments, "_voice", lambda part, midi: None)
        report = music.build(root)
    if request.param == "portable":
        assert report["instrument_bank"] == "synth"
    assert report == json.loads((root/"build/sound.json").read_text())
    rate, pcm = wavfile.read(root/"build/mix.wav")
    assert pcm.dtype == np.int16 and rate == 48000
    return report, pcm.astype(np.float32) / 32768


def test_master(master):
    report, clip = master
    assert clip.shape == (2880000, 2)
    assert report["duration"] == 60 and report["channels"] == 2
    assert report["samples"] == report["duration"] * report["sample_rate"] == len(clip)
    assert np.isfinite(clip).all() and not clip[[0, -1]].any()
    assert .50 < report["peak"] == np.abs(clip).max() < .70
    assert -17.6 < report["lufs"] < -15.5
    assert .25 < np.corrcoef(clip.T)[0, 1] < .98
    assert {v.split("/")[1] for v in report["voices"]} == {
        "flute", "horn", "pipe", "reed", "short", "strings"
    }


def test_sync():
    fps = story.plan()["fps"]
    assert fps == music.FPS == 24 and story.plan()["duration"] == music.DURATION
    assert tuple(round(sec*fps) for name, sec in music.MARKS.items()
                 if name.startswith("shutter_")) == story.FLASHES
    contacts = [round(sec*fps) for name, sec in music.MARKS.items() if name.startswith("step_")]
    stride = round(story.plan()["action"]["stride"]["period"]*fps)
    assert contacts == list(range(18*fps, int(19.5*fps), stride))


def test_impact_transients_and_rests(master):
    report, clip = master
    at = {c["sound"]: c["sample"] for c in report["cues"]}
    assert list(at.values()) == sorted(set(at.values()))
    for cue in report["cues"]:
        assert cue["sample"] == round(cue["time"]*48000) == 2000*cue["frame"]
        assert report["events"][cue["sound"]] == cue["time"]
    for name in ("slip", "sit", "touchdown", "rug", "hook", "launch", "canvas",
                 "bounce", "board", "landing", "splat", "dash", "collision",
                 "off_left", "off_right", "off_high", "crash"):
        n = at[name]
        assert np.mean(clip[n:n+4800]**2) > 2*np.mean(clip[n-4800:n]**2), name
    for name in ("launch", "off_left"):
        n = at[name]
        # Air remains in the room on the last eight frames of the comedy hold.
        assert 0 < np.mean(clip[n-16000:n]**2) < .06*np.mean(clip[n:n+4800]**2)
    for name, channel in (("off_left", 0), ("off_right", 1)):
        n = at[name]
        energy = np.mean(clip[n:n+4800]**2, axis=0)
        assert energy[channel] > 4*energy[1-channel]
