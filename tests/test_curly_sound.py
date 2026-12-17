"""Check the silent-comedy soundtrack without importing Blender."""

import json

import numpy as np
import soundfile as sf

from vagent.animation.curly import sound


def test_stereo_mix_rebuilds_exactly(tmp_path):
    sound.render(tmp_path)
    path = tmp_path / "build/mix.wav"
    raw = path.read_bytes()
    audio, rate = sf.read(path)
    assert rate == 48_000 and audio.shape == (432_000, 2)
    assert sf.info(path).subtype == "PCM_24"
    assert 0.70 < np.max(np.abs(audio)) < 0.80
    assert 0.8 < np.corrcoef(audio.T)[0, 1] < 0.999
    sound.render(tmp_path)
    assert path.read_bytes() == raw


def test_foley_follows_blender_clock_and_leaves_false_quiet(tmp_path):
    sound.render(tmp_path)
    data = json.loads((tmp_path / "build/sound.json").read_text())
    audio, rate = sf.read(tmp_path / "build/mix.wav")
    cues = {cue["name"]: cue for cue in data["cues"]}
    clock = sound.read_clock()
    for label, beat in [
        ("stroke_1", "STROKE1_START"), ("stroke_2", "STROKE2_START"),
        ("curl_pop", "BOING"), ("brow", "SHOCK_LAG"), ("wing_1", "PIP_FLUTTER"),
    ]:
        event = cues[label]
        assert event["sample"] == round(rate * clock["BEAT_" + beat])
        assert abs(event["frame_0based"] - event["start"] * data["fps"]) <= 0.5
        assert abs(event["episode_s"] - event["start"] - 7) < 1 / rate
    pop = cues["curl_pop"]["sample"]
    assert not audio[round(clock["BEAT_TWITCH_START"] * rate):pop].any()
    assert np.max(np.abs(audio[pop:pop + rate // 30])) > 0.45
    for label in ("stroke_1", "stroke_2", "wing_1", "wing_2", "wing_3"):
        event = cues[label]
        start = event["sample"]
        mono = audio[start:start + event["samples"]].mean(axis=1)
        assert np.std(mono) > 0.02
