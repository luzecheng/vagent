"""Revision tests use a short known waveform and the normal story timeline writer."""
from argparse import Namespace
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

from story import narrate, render
from vagent.episode import audio_repair
from vagent.tts.base import SR, Speech, proportional_timings


@pytest.fixture
def episode(tmp_path, monkeypatch):
    folder = tmp_path / "source"
    (folder / "robot2").mkdir(parents=True)
    (folder / "robot2/beats.py").write_text("PROPS = []\n", encoding="utf-8")
    source = folder / "script_zh.txt"
    source.write_text("保持好奇。继续练习。", encoding="utf-8")
    board = {"title": "练习", "script": str(source), "shots": [
        {"id": 1, "scene": "walk", "narration": "保持好奇。"},
        {"id": 2, "scene": "walk", "narration": "继续练习。"},
    ]}
    (folder / "storyboard.json").write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    config = audio_repair.configmod.load({"paths": {"cache": str(tmp_path / "cache")}})
    monkeypatch.setattr(audio_repair.configmod, "load", lambda: config)
    monkeypatch.setattr(narrate, "get_provider", lambda *_: object())
    monkeypatch.setattr(narrate, "listen", lambda *args, **kwargs: [])
    monkeypatch.setattr(render, "contact_sheet", lambda *args, **kwargs: None)
    calls = []

    def synth(provider, text, lang, voice, speed, cache, *, instruct, refresh=False):
        calls.append((text, refresh))
        level, length = (0.25, 2.0) if refresh else (0.125, 1.6)
        w = np.full(round(length * SR), level, np.float32)
        return Speech(w, proportional_timings(text, lang, 0, length), True, "fixture")

    monkeypatch.setattr(narrate, "_synth_cached", synth)
    render.render_language(folder, board, "zh", Namespace(only=None, portrait=False, draft=False, stills=True))
    calls.clear()
    return folder, calls


def test_repair_by_time_resynthesizes_only_one_sentence_and_renders(tmp_path, monkeypatch, episode):
    source, calls = episode
    original = json.loads((source / "timeline.json").read_text())
    voice = (source / "build/voice.wav").read_bytes()
    at = original["sentences"][1]["start_sample"] / SR + 0.5

    def render_robot(args, **kwargs):
        stage = Path(args[3])
        assert args[-2:] == ["--lang", "zh"]
        assert json.loads((stage / "timeline.json").read_text())["duration"] > original["duration"]
        movie = stage / "robot2/robot2_portrait.mp4"
        movie.write_bytes(b"new render")
        (stage / "run_manifest.json").write_text(json.dumps({"outputs": {str(movie): "hash"}}))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(audio_repair.subprocess, "run", render_robot)
    out = audio_repair.repair(source, "zh", shot=None, at=at, output=tmp_path / "revision")
    assert calls == [("继续练习。", True)]
    movie = out / "robot2/robot2_portrait.mp4"
    assert movie.read_bytes() == b"new render"
    assert str(movie) in json.loads((out / "run_manifest.json").read_text())["outputs"]
    assert (source / "build/voice.wav").read_bytes() == voice
    new_timeline = json.loads((out / "timeline.json").read_text())
    old_audio, _ = sf.read(source / "build/voice.wav", dtype="int16")
    new_audio, _ = sf.read(out / "build/voice.wav", dtype="int16")
    before, after = original["sentences"][0], new_timeline["sentences"][0]
    np.testing.assert_array_equal(old_audio[before["start_sample"]:before["end_sample"]],
                                  new_audio[after["start_sample"]:after["end_sample"]])


def test_failed_render_leaves_no_partial_revision(tmp_path, monkeypatch, episode):
    import subprocess

    source, _ = episode
    old_timeline = (source / "timeline.json").read_bytes()

    def fail(args, **kwargs):
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(audio_repair.subprocess, "run", fail)
    dest = tmp_path / "revision"
    with pytest.raises(subprocess.CalledProcessError):
        audio_repair.repair(source, "zh", shot=1, at=None, output=dest)
    assert not dest.exists()
    assert (source / "timeline.json").read_bytes() == old_timeline
    assert not list(tmp_path.glob(".vagent-repair-*"))
