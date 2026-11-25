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
