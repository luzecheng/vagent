"""Checks for the complete episode's reusable sounds and action sync."""
import hashlib
import json

import numpy as np
import pytest
import soundfile as sf

from vagent.animation.curly import score60, sound


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("curly-score60")
    report = score60.render(root)
    assert report == json.loads((root / "build/sound.json").read_text(encoding="utf8"))
    return root, report


def test_full_mix_and_exact_pilot_splice(project, tmp_path):
    root, sheet = project
    audio, rate = sf.read(root / "build/mix.wav", dtype="float32")
    assert rate == sheet["rate"] == 48000
    assert audio.shape == (60 * rate, 2)
    assert sheet["samples_per_channel"] == len(audio)
    assert sf.info(root / "build/mix.wav").subtype == "PCM_24"
    assert np.max(np.abs(audio)) < .76
    assert .75 < np.corrcoef(audio.T)[0, 1] < .999
    sound.render(tmp_path)
    pilot, _ = sf.read(tmp_path / "build/mix.wav", dtype="float32")
    np.testing.assert_array_equal(audio[7 * rate:16 * rate], pilot)
    mono = audio.mean(axis=1)
    assert mono[41 * rate:46 * rate].std() < mono[46 * rate:51 * rate].std() * .5
    assert abs(mono[-1]) < 1.e-6


def test_story_beats_and_dry_assets(project):
    root, sheet = project
    cues = sheet["cues"]
    assert [c["sample"] for c in cues] == sorted(c["sample"] for c in cues)
    assert len({c["asset"] for c in cues}) == len(cues)
    for c in cues:
        sample = sf.info(root / c["asset"])
        assert (sample.channels, sample.frames, sample.samplerate) == (1, c["samples"], 48000)
        assert 0 <= c["sample"] < c["sample"] + c["samples"] <= sheet["samples_per_channel"]
        assert abs(c["frame_0based"] - 30 * c["start"]) <= .500001
        if c["kind"] == "music":
            assert c["start"] >= 46 or c["sample"] + c["samples"] <= 41 * 48000
    actions = {c["name"]: c for c in cues}
    for name, sec in {
        "half_press": .5, "focus_ding": 1.22, "curl_pop": 12.05, "brow": 12.13,
        "spray_1": 17.28, "spray_2": 17.91, "tick_1": 21.62, "tick_2": 22.62,
        "wet_pop": 23.52, "nose_hit": 23.83, "mimic_squint": 31.65,
        "tail_boom": 37.13, "tail_hit": 37.38, "warmth": 46, "restore_curl": 47.6,
        "shutter": 53.88, "print": 54.46, "right_corner": 56.25,
        "left_corner": 58.36, "button": 59.48,
    }.items():
        cue = actions[name]
        assert cue["start"] == cue["episode_s"] == sec
        assert cue["sample"] == round(sec * 48000)


def test_deterministic_rebuild(project, tmp_path):
    root, report = project
    assert score60.render(tmp_path) == report
    for file in ["build/mix.wav", "build/sound.json", *(c["asset"] for c in report["cues"])]:
        assert hashlib.sha256((root / file).read_bytes()).digest() == hashlib.sha256(
            (tmp_path / file).read_bytes()).digest()
