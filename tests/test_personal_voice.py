"""Offline checks for the 03 voice, its episode selection and the trusted local cache."""
import json

import numpy as np
import pytest

from story import narrate, personal_voice
from vagent import config
from vagent.episode.audio_repair import _takes
from vagent.tts import get_provider
from vagent.tts.base import Speech, SR, proportional_timings


def board():
    return {"shots": [{"id": 1, "scene": "hero", "narration": "今天聊什么？", "narration_en": "How does this work?"}]}


def setup_episode(root, actor="real_pip"):
    (root / "robot2").mkdir(exist_ok=True)
    (root / "robot2/beats.py").write_text(f'ACTOR = "{actor}"\nraise RuntimeError("never run a beats file")\n')
    cfg = config.load()
    cfg["paths"]["cache"] = str(root / "cache")
    return cfg


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_personal_voice_selected_but_never_for_cast_or_explicit_local_modes(tmp_path, lang, monkeypatch):
    monkeypatch.delenv("VAGENT_TTS_MODE", raising=False)
    monkeypatch.delenv("VAGENT_ZH_TTS", raising=False)
    cfg = setup_episode(tmp_path)
    sb = board()
    personal_voice.configure(cfg, tmp_path, sb, lang, "final")
    assert cfg["tts"][lang]["provider"] == ("personal_clone" if lang == "zh" else "kokoro")
    assert cfg["tts"][lang]["voice"] == ("presenter_03" if lang == "zh" else "am_michael")
    assert personal_voice.selected(tmp_path, sb, "config")
    for mode in ("fast", "kokoro", "cosyvoice"):
        assert not personal_voice.selected(tmp_path, sb, mode)
    assert not personal_voice.selected(tmp_path, {**sb, "cast": {"A": {}}}, "final")
    assert not personal_voice.selected(tmp_path, {"shots": [{"speaker": "A"}]}, "final")
    cfg = setup_episode(tmp_path, "cycles_lakeside")
    personal_voice.configure(cfg, tmp_path, sb, lang, "final")
    assert cfg["tts"][lang]["provider"] == "doubao"
    sb["presenter_voice"] = "personal_clone"
    assert personal_voice.selected(tmp_path, sb, "final")
    monkeypatch.setenv("VAGENT_TTS_MODE", "fast")
    assert not personal_voice.selected(tmp_path, sb, "config")


def test_no_model_never_falls_back_to_doubao(tmp_path, monkeypatch):
    cfg = setup_episode(tmp_path)
    monkeypatch.setenv("VAGENT_PERSONAL_VOICE_DIR", str(tmp_path))
    personal_voice.configure(cfg, tmp_path, board(), "zh", "final")
    with pytest.raises(FileNotFoundError, match="本人克隆音色"):
        narrate.narrate(board(), cfg)


def fake_assets(root, monkeypatch):
    monkeypatch.setenv("VAGENT_PERSONAL_VOICE_DIR", str(root))
    monkeypatch.delenv("VAGENT_PERSONAL_VOICE_PYTHON", raising=False)
    for name in [".venv/bin/python", "ref.wav", "ref.txt", *[f"{personal_voice.MODEL}/{filename}" for filename in
            ["model.safetensors", "speech_tokenizer/model.safetensors", "config.json", "vocab.json"]]]:
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"fixture")


def test_cache_and_sentence_repair_track_reference_changes(tmp_path, monkeypatch):
    lang = "zh"
    cfg = setup_episode(tmp_path)
    fake_assets(tmp_path / "voice", monkeypatch)
    personal_voice.configure(cfg, tmp_path, board(), lang, "final")
    spec = cfg["tts"][lang]
    assert isinstance(get_provider(spec, ""), personal_voice.PersonalCloneProvider)
    calls = []

    def synth(self, text, lang, voice, speed, **_):
        calls.append(text)
        y = np.sin(np.arange(SR) * .1).astype(np.float32) * .15
        return Speech(y, proportional_timings(text, lang, 0, 1), True, "personal_clone", [self.voice_stamp])

    monkeypatch.setattr(personal_voice.PersonalCloneProvider, "synth", synth)
    old, first = narrate.narrate(board(), cfg, lang=lang)
    cached, second = narrate.narrate(board(), cfg, lang=lang)
    assert second["tts_engine"]["mode"] == "final" and second["tts_cache"]["hits"] == 1
    assert first["shots"][0]["subs"] and first["sentences"][0]["engine"] == "personal_clone"
    assert first["sentences"][0]["start_sample"] == SR // 4
    assert len(old) == SR * 7 // 4
    np.testing.assert_array_equal(old, cached)
    (tmp_path / "voice/ref.wav").write_bytes(b"new reference")
    _, third = narrate.narrate(board(), cfg, lang=lang)
    assert third["tts_cache"]["misses"] == 1 and len(calls) == 2
    stamp = first["sentences"][0]["notes"]
    bad = Speech(np.ones(SR), [], True, "personal_clone", stamp)
    _, last = narrate.narrate(board(), cfg, lang=lang, reuse={1: bad})
    assert last["tts_cache"]["reused"] == 0 and len(calls) == 3


def test_repair_rejects_other_voice(tmp_path):
    cfg = setup_episode(tmp_path)
    (tmp_path / "timeline.json").write_text('{"tts_engine":{"provider":"doubao"}}')
    with pytest.raises(ValueError, match="避免混用音色"):
        _takes(tmp_path, board(), "zh", cfg)


def test_alignment_prefers_local_models(monkeypatch):
    import faster_whisper.utils
    from vagent.subtitles.align import _alignment_model

    installed = {"large-v3-turbo"}

    def available(size, local_files_only):
        assert local_files_only
        if size not in installed:
            raise FileNotFoundError()
        return "local"

    monkeypatch.setattr(faster_whisper.utils, "download_model", available)
    assert _alignment_model() == "large-v3-turbo"
    installed.add("small")
    assert _alignment_model() == "small"


def test_pack_preference_and_runtime_error_are_local(tmp_path, monkeypatch):
    current, previous = tmp_path / "permanent", tmp_path / "trial"
    fake_assets(previous, monkeypatch)
    # Explicit paths still work. A missing permanent voice must never choose a trial clip automatically.
    assert personal_voice.PersonalCloneProvider().root == previous.resolve()
    monkeypatch.setattr(personal_voice, "LEGACY_DIR", previous, raising=False)
    monkeypatch.setattr(personal_voice, "DEFAULT_DIR", current)
    monkeypatch.delenv("VAGENT_PERSONAL_VOICE_DIR")
    with pytest.raises(FileNotFoundError, match="permanent"):
        personal_voice.PersonalCloneProvider()
    fake_assets(current, monkeypatch)
    monkeypatch.delenv("VAGENT_PERSONAL_VOICE_DIR")
    p = personal_voice.PersonalCloneProvider()
    assert p.root == current.resolve()

    def stop(*_args, **_kwargs):
        raise OSError("MLX unavailable")

    monkeypatch.setattr(personal_voice.subprocess, "Popen", stop)
    with pytest.raises(RuntimeError, match="MLX unavailable"):
        p.synth("你好。", "zh", personal_voice.VOICE, 1.)
    assert p.work is None and p.proc is None

@pytest.mark.parametrize("mapping", ["personal_clone", {"zh": "personal_clone", "en": "kokoro"}])
def test_english_local_cache_and_repair_are_distinct_from_clone(tmp_path, monkeypatch, mapping):
    from vagent.tts.kokoro import KokoroProvider
    from vagent.tts import doubao

    cfg = setup_episode(tmp_path)
    sb = dict(board(), presenter_voice=mapping)
    cfg["tts"]["en"] = {"provider": "doubao", "model": "cloud", "voice": "previous"}
    personal_voice.configure(cfg, tmp_path, sb, "en", "final")
    spec = cfg["tts"]["en"]
    assert (spec["provider"], spec["voice"], spec["model"], spec["speed"]) == ("kokoro", "am_michael", "v1.0", 1.)
    personal_voice.configure(cfg, tmp_path, sb, "zh", "final")
    assert cfg["tts"]["zh"]["provider"] == "personal_clone"

    def forbidden(*args, **kwargs):
        pytest.fail("English must not access the personal voice or cloud TTS")

    monkeypatch.setattr(personal_voice, "PersonalCloneProvider", forbidden)
    monkeypatch.setattr(doubao, "DoubaoProvider", forbidden)
    calls = []

    def synth(self, text, lang, voice, speed, **_):
        calls.append((text, lang, voice, speed))
        y = np.sin(np.arange(SR) * .1).astype(np.float32) * .15
        return Speech(y, proportional_timings(text, lang, 0, 1), True, "kokoro-v1.0:am_michael")

    monkeypatch.setattr(KokoroProvider, "synth", synth)
    old, first = narrate.narrate(sb, cfg, lang="en")
    cached, second = narrate.narrate(sb, cfg, lang="en")
    assert len(calls) == 1 and calls[0][1:] == ("en", "am_michael", 1.)
    assert second["tts_engine"]["mode"] == "final" and second["tts_cache"]["hits"] == 1
    assert first["shots"][0]["subs"] and first["sentences"][0]["start_sample"] == SR // 4
    assert len(old) == SR * 7 // 4
    np.testing.assert_array_equal(old, cached)
    meta_path, = (tmp_path / "cache/tts/en").glob("*.json")
    meta = json.loads(meta_path.read_text())
    meta["engine"] = "personal_clone"
    meta_path.write_text(json.dumps(meta))
    _, repaired_cache = narrate.narrate(sb, cfg, lang="en")
    assert repaired_cache["tts_cache"]["hits"] == 0 and len(calls) == 2
    assert repaired_cache["sentences"][0]["engine"] == "kokoro-v1.0:am_michael"
    bad = Speech(np.ones(SR), [], True, "personal_clone")
    _, new = narrate.narrate(sb, cfg, lang="en", reuse={1: bad})
    assert new["tts_cache"]["reused"] == 0 and len(calls) == 3
    (tmp_path / "build").mkdir()
    narrate.save(old, tmp_path / "build/voice_en.wav")
    first.pop("_spoken")
    path = tmp_path / "timeline_en.json"
    path.write_text(json.dumps(first))
    _, _, reuse = _takes(tmp_path, sb, "en", cfg)
    assert reuse[1].engine == "kokoro-v1.0:am_michael"
    first["sentences"][0]["engine"] = "personal_clone"
    path.write_text(json.dumps(first))
    with pytest.raises(ValueError, match="混用音色"):
        _takes(tmp_path, sb, "en", cfg)


def test_repair_rejects_old_english_clone_before_loading_audio(tmp_path):
    cfg = setup_episode(tmp_path)
    (tmp_path / "timeline_en.json").write_text(json.dumps({"tts_engine": {
        "provider": "personal_clone", "voice": "presenter_03", "model": "Qwen3-TTS-12Hz-0.6B-Base-4bit"}}))
    with pytest.raises(ValueError, match="避免混用音色"):
        _takes(tmp_path, board(), "en", cfg)

def test_respects_other_kokoro_voice_and_explicit_cast(tmp_path):
    cfg = setup_episode(tmp_path)
    cfg["tts"]["en"] = {"provider": "kokoro", "model": "v1.0", "voice": "af_heart", "speed": 1.1}
    personal_voice.configure(cfg, tmp_path, board(), "en", "final")
    assert cfg["tts"]["en"]["voice"] == "af_heart"
    assert cfg["tts"]["en"]["speed"] == 1.1
    dialog = dict(board(), cast={"A": {}}, presenter_voice={"zh": "personal_clone", "en": "kokoro"})
    cfg["tts"]["en"] = {"provider": "explicit_cast"}
    personal_voice.configure(cfg, tmp_path, dialog, "en", "final")
    assert cfg["tts"]["en"] == {"provider": "explicit_cast"}
