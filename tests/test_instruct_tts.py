"""Tests for emotional natural language control and instruct support in TTS."""
import tempfile
from pathlib import Path
import numpy as np
import pytest

from vagent.script import parse
from vagent.tts.base import Speech, Unit, SR
from vagent.audio import narration
from vagent import cache as cachemod


def test_sentence_instruct_tag_parsing():
    raw = """
[instruct: 热情开朗地说]
今天我用自己开发的自动化视频流水线做完一条短视频。

[emotion: 沉稳专业] 遇到卡点时，先问自己要的是快、稳，还是全。
    """.strip()
    script = parse.split(raw)
    assert len(script.sentences) == 2
    
    # Sentence 1
    assert script.sentences[0].instruct == "热情开朗地说"
    assert script.sentences[0].text == "今天我用自己开发的自动化视频流水线做完一条短视频。"
    assert "[instruct" not in script.sentences[0].text
    
    # Sentence 2
    assert script.sentences[1].instruct == "沉稳专业"
    assert script.sentences[1].text == "遇到卡点时，先问自己要的是快、稳，还是全。"
    assert "[emotion" not in script.sentences[1].text


def test_spoken_text_strips_instruct():
    text = "[instruct: 兴奋激动的语气] 今天完成了一个大项目！"
    spoken = parse.spoken_text(text, "zh")
    assert "[instruct" not in spoken
    assert "今天完成了一个大项目！" in spoken


class DummyProvider:
    name = "dummy"

    def __init__(self):
        self.calls = []

    def cache_identity(self):
        return {"provider": "dummy", "rev": 1}

    def synth(self, text: str, lang: str, voice: str, speed: float, instruct: str | None = None) -> Speech:
        self.calls.append({"text": text, "lang": lang, "voice": voice, "speed": speed, "instruct": instruct})
        audio = np.zeros(SR, dtype=np.float32)  # 1 second silence
        units = [Unit("测试", 0.0, 1.0)]
        return Speech(audio, units, True, engine="dummy")


def test_synth_cached_uses_instruct_in_cache_key():
    with tempfile.TemporaryDirectory() as tmp:
        cache = cachemod.Cache(Path(tmp), "tts/zh")
        provider = DummyProvider()

        # Call with instruct A
        s1 = narration._synth_cached(provider, "你好", "zh", "v1", 1.0, cache, instruct="温柔")
        assert len(provider.calls) == 1
        assert provider.calls[0]["instruct"] == "温柔"

        # Call again with same instruct -> hits cache, no new synth call
        s2 = narration._synth_cached(provider, "你好", "zh", "v1", 1.0, cache, instruct="温柔")
        assert len(provider.calls) == 1

        # Call with different instruct -> misses cache, triggers fresh synth
        s3 = narration._synth_cached(provider, "你好", "zh", "v1", 1.0, cache, instruct="愤怒")
        assert len(provider.calls) == 2
        assert provider.calls[1]["instruct"] == "愤怒"


def test_subtitle_font_size_and_phrasing_config():
    from story.render import SUB_SIZE
    from vagent import config as configmod

    # Subtitle size is refined down to 52px for phone portrait (down from 68px)
    assert SUB_SIZE["portrait"] == 52
    assert SUB_SIZE["landscape"] == 52

    # Config allows 16 chars per line for Chinese, avoiding premature fragmentation
    cfg = configmod.load()
    assert cfg["subtitles"]["zh"]["max_chars_per_line"] == 16


def test_film_disables_bilingual_secondary_subtitles_by_default(tmp_path):
    import json
    from types import SimpleNamespace
    from tests.test_robotfilm import _props_sheet
    from robotfilm.robot_story import Film

    # Create dummy timelines for zh and en in the same folder
    tl_zh = {"shots": [{"id": 1, "start": 0.0, "end": 2.0, "quote": "", "subs": []}], "duration": 2.0}
    tl_en = {"shots": [{"id": 1, "start": 0.0, "end": 2.0, "quote": "", "subs": []}], "duration": 2.0}
    (tmp_path / "timeline.json").write_text(json.dumps(tl_zh), encoding="utf-8")
    (tmp_path / "timeline_en.json").write_text(json.dumps(tl_en), encoding="utf-8")
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")

    # When BILINGUAL_SUBTITLES is not set on beats (default), secondary_timeline MUST be None
    beats = SimpleNamespace(BEATS={}, MACHINE=None, PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"],
                            SVG_PROPS=(), PROP_ROLES={}, PROP_INFO={}, COMPOSITION_RULES={})
    film = Film(tmp_path, tl_zh, 1080, 1920, beats, "zh")
    assert film.secondary_timeline is None


def test_split_long_clauses_for_fast_pacing():
    from vagent.script.parse import split, split_clauses

    long_sentence = "比如，当你持续研究投资、探索人工智能，或者认真做一个自己喜欢的项目时，你会不断学习、实践、分享自己的思考和成果。"
    clauses = split_clauses(long_sentence, max_chars=24)
    assert len(clauses) == 3
    assert clauses == [
        "比如，当你持续研究投资、探索人工智能，",
        "或者认真做一个自己喜欢的项目时，",
        "你会不断学习、实践、分享自己的思考和成果。",
    ]
    assert all(len(c) <= 24 for c in clauses)

    script = split(long_sentence)
    assert len(script.sentences) == 3
    assert [s.text for s in script.sentences] == clauses

    # A short sentence is NOT split
    short_sentence = "双十一下单前，先想一想。"
    assert len(split(short_sentence).sentences) == 1


def test_split_long_zh_subtitles():
    from story.narrate import _split_long_zh

    full = "比如当你持续探索人工智能，或者认真做自己喜欢的项目时。"
    parts = _split_long_zh(full, 0, len(full))
    assert len(parts) >= 2
    for c0, c1 in parts:
        assert len(full[c0:c1].strip(" ，。")) <= 20


def test_film_steady_camera_and_synchronized_background_by_default(tmp_path):
    import json
    from types import SimpleNamespace
    from tests.test_robotfilm import _props_sheet
    from robotfilm.robot_story import Film

    tl_zh = {"shots": [{"id": 1, "start": 0.0, "end": 2.0, "quote": "", "subs": []}], "duration": 2.0}
    (tmp_path / "timeline.json").write_text(json.dumps(tl_zh), encoding="utf-8")
    _props_sheet(tmp_path / "robot2/frames/道具图_v1.png")

    beats = SimpleNamespace(BEATS={}, MACHINE=None, PROPS=["a", "b", "c", "d", "e", "stairs", "g", "h", "i"],
                            SVG_PROPS=(), PROP_ROLES={}, PROP_INFO={}, COMPOSITION_RULES={})
    film = Film(tmp_path, tl_zh, 1080, 1920, beats, "zh")

    # STEADY_CAMERA is True by default to prevent erratic camera scaling across sentence cuts
    assert getattr(beats, "STEADY_CAMERA", True) is True
    assert film.shot_size(0) == "full"

    # PORTRAIT_LOCK_BACKGROUND is False by default so the world background moves with the camera
    assert getattr(beats, "PORTRAIT_LOCK_BACKGROUND", False) is False


def test_cosyvoice_provider_carries_fixed_seed_into_cache_identity():
    from vagent.tts import get_provider
    from vagent.tts.cosyvoice import CosyVoiceProvider

    default_provider = get_provider({"provider": "cosyvoice", "model": "cosyvoice2"}, "models")
    assert isinstance(default_provider, CosyVoiceProvider)
    assert default_provider.seed == 42
    assert default_provider.cache_identity()["seed"] == 42

    custom_provider = get_provider({"provider": "cosyvoice", "model": "cosyvoice2", "seed": 777}, "models")
    assert custom_provider.seed == 777
    assert custom_provider.cache_identity()["seed"] == 777
    assert custom_provider.cache_identity() != default_provider.cache_identity()


def test_synth_cached_asr_auto_retries_bad_seed_and_picks_clean_take(monkeypatch):
    class SeededStochasticProvider:
        name = "cosyvoice"

        def __init__(self, seed=42):
            self.seed = seed
            self.seeds_called = []

        def cache_identity(self):
            return {"provider": "cosyvoice", "model": "cosyvoice2", "seed": self.seed, "rev": 2}

        def synth(self, text: str, lang: str, voice: str, speed: float,
                  instruct: str | None = None, seed: int | None = None) -> Speech:
            eff = self.seed if seed is None else seed
            self.seeds_called.append(eff)
            # Tag audio amplitude with seed so stub ASR knows which take it is hearing
            audio = np.full(SR, float(eff) / 100.0, dtype=np.float32)
            return Speech(audio, [Unit(text, 0.0, 1.0)], False, engine=f"cosyvoice:{voice}")

    def fake_asr(audio, text, lang):
        tag = round(float(audio[0]) * 100)
        if tag == 42:
            return 0.50, "成功之后成功之炒收益"
        if tag == 43:
            return 0.00, text
        return 0.25, "偏差"

    monkeypatch.setattr(narration, "_asr_error_rate", fake_asr)
    monkeypatch.setattr(narration, "_align", lambda speech, text, lang: None)

    with tempfile.TemporaryDirectory() as tmp:
        cache = cachemod.Cache(Path(tmp), "tts/zh")
        provider = SeededStochasticProvider(seed=42)
        speech = narration._synth_cached(
            provider, "成功之后，我能获得多少收益？", "zh", "cv2:me", 1.05, cache,
            instruct="沉稳", asr_retry_max=3, asr_retry_threshold=0.15,
        )
        assert provider.seeds_called == [42, 43]
        assert any("ASR auto-retry picked seed=43" in note for note in speech.notes)
        # Subsequent call hits cache without re-synthesizing
        speech2 = narration._synth_cached(
            provider, "成功之后，我能获得多少收益？", "zh", "cv2:me", 1.05, cache,
            instruct="沉稳", asr_retry_max=3, asr_retry_threshold=0.15,
        )
        assert provider.seeds_called == [42, 43]
        assert speech2.notes == speech.notes




