"""Local music and action cue checks for A Little Higher."""
import json

import numpy as np
import pytest
from scipy.io import wavfile

from vagent.animation.cinema_ep2 import music


@pytest.fixture(scope="module")
def mastered(tmp_path_factory):
    path = tmp_path_factory.mktemp("score") / "build" / "mix.wav"
    report = music.render(path)
    rate, audio = wavfile.read(path)
    assert audio.dtype == np.int16 and rate == 48000
    assert audio.shape == (2_880_000, 2)
    return json.loads(json.dumps(report)), audio.astype(float)/32768


def test_export_format_and_dynamics(mastered):
    report, clip = mastered
    assert report["channels"] == 2
    assert report["samples"] == len(clip) == report["sample_rate"]*report["duration"]
    assert np.isfinite(clip).all() and not clip[[0, -1]].any()
    assert .5 < report["peak"] == np.abs(clip).max() < .70
    assert .3 < np.corrcoef(clip.T)[0, 1] < .98
    assert -17.2 < music._loudness(clip) < -15.5
    assert {voice.split("/")[1] for voice in report["voices"]} == {
        "reed", "short", "horn", "flute", "pipe", "strings"
    }


def test_punchlines_and_music_break(mastered):
    report, clip = mastered
    events = report["events"]
    assert list(events.values()) == sorted(events.values())
    assert [cue["time"] for cue in report["cues"] if cue["sound"].startswith("shutter")] == [
        34.30, 51.8, 59.48
    ]
    assert [events[f"box_{i}"] for i in (1, 2, 3)] == [25.55, 26.55, 27.55]
    assert events["one_mm"] == 58.83
    emphases = {
        "hoof_1", "hoof_2", "hoof_3", "door_chime", "stool", "ladder", "idea",
        "crack", "collapse", "leaf_pile", "wave", "piano", "one_mm",
        "shutter_sky", "shutter_portrait", "shutter_final"
    }
    for cue in report["cues"]:
        at = cue["sample"]
        assert at == round(events[cue["sound"]]*48000)
        if cue["sound"] in emphases:
            before = np.mean(clip[at-4800:at]**2)
            after = np.mean(clip[at:at+4800]**2)
            assert after > before*1.55, cue
    # A quiet but live street between the landing and Milo's greeting.
    rest = np.mean(clip[39*48000:40*48000]**2)
    assert 0 < rest < .08*np.mean(clip[36*48000:38*48000]**2)


def test_portable_voices_without_an_instrument_bank(monkeypatch):
    monkeypatch.setattr(music, "_voice", lambda *args: None)
    stage = music._Orchestra(1.5)
    for i, part in enumerate(["horn", "flute", "pipe", "reed", "short", "strings"]):
        stage.play(part, i*.25, 60+i*2, .24, .06, .15)
    assert all(voice.startswith("synth/") for voice in stage.voices)
    assert np.isfinite(stage.mix).all()
    assert np.all(np.std(stage.mix.reshape(6, -1), axis=1) > .003)
