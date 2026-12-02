"""Tests for CosyVoice warm-worker residency, prompt acoustic caching, global sentence cache, and fast zh TTS channel."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from vagent import cache as cachemod
from vagent import config as configmod
from vagent.audio import narration
from vagent.tts import warm_worker
from vagent.tts.base import SR, Speech, Unit


def test_warm_worker_key_is_shared_across_log_paths_and_idle_values(tmp_path):
    worker = tmp_path / "engines" / "dummy_worker.py"
    worker.parent.mkdir(parents=True)
    worker.write_text("x = 1\n", encoding="utf-8")

    r1 = warm_worker.worker_root(sys.executable, worker, "cosyvoice2")
    r2 = warm_worker.worker_root(sys.executable, worker, "cosyvoice2")
    assert r1 == r2

    # Different model gets a separate worker root
    r3 = warm_worker.worker_root(sys.executable, worker, "cosyvoice-300m-sft")
    assert r3 != r1


def test_warm_worker_status_and_stop(tmp_path):
    engines = tmp_path / "engines"
    engines.mkdir()
    worker = engines / "fake_residency_worker.py"
    worker.write_text(
        """import os
NUM_THREADS = 2
class torch:
    set_num_threads = staticmethod(lambda _: None)
def synth(payload):
    return {"ok": True, "pid": os.getpid(), "action": payload.get("action", "synth")}
""",
        encoding="utf-8",
    )
    assert warm_worker.status(sys.executable, worker, "fake")["running"] is False

    reply1 = warm_worker.exchange(sys.executable, worker, tmp_path / "a.log", "fake", {"action": "ping"}, 10, 30)
    reply2 = warm_worker.exchange(sys.executable, worker, tmp_path / "b.log", "fake", {"action": "ping"}, 10, 60)
    assert reply1["pid"] == reply2["pid"]

    st = warm_worker.status(sys.executable, worker, "fake")
    assert st["running"] is True
    assert st["pid"] == reply1["pid"]
    assert st["requests_served"] >= 2

    assert warm_worker.stop(sys.executable, worker, "fake") is True
    assert warm_worker.status(sys.executable, worker, "fake")["running"] is False


def test_global_sentence_cache_hits_unchanged_lines_and_only_resynths_edited_line(tmp_path):
    class CountingProvider:
        name = "counting"

        def __init__(self):
            self.calls: list[str] = []

        def cache_identity(self):
            return {"provider": "counting", "model": "v1", "rev": 1}

        def synth(self, text: str, lang: str, voice: str, speed: float, instruct: str | None = None) -> Speech:
            self.calls.append(text)
            audio = np.full(int(0.5 * SR), 0.1, dtype=np.float32)
            return Speech(audio, [Unit(text, 0.0, 0.5)], True, engine=f"counting:{voice}")

    cache = cachemod.Cache(tmp_path, "tts/zh")
    provider = CountingProvider()
    lines = ["不要排场，要实用。", "真实需求通常有一个满足点。", "做一个实用主义者。"]

    first = [narration._synth_cached(provider, line, "zh", "cv2:me", 1.05, cache, instruct="沉稳") for line in lines]
    assert len(provider.calls) == 3
    assert all(not sp.from_cache for sp in first)

    # Re-run after editing ONLY sentence #2: sentences #1 and #3 hit cache in ~0s!
    edited = ["不要排场，要实用。", "真实需求其实很容易被满足。", "做一个实用主义者。"]
    second = [narration._synth_cached(provider, line, "zh", "cv2:me", 1.05, cache, instruct="沉稳") for line in edited]
    assert [sp.from_cache for sp in second] == [True, False, True]
    assert len(provider.calls) == 4
    assert provider.calls[-1] == "真实需求其实很容易被满足。"

    stats = narration.cache_stats(tmp_path)
    assert stats["total_sentences"] == 4
    assert stats["by_lang"]["zh"]["sentences"] == 4
    assert stats["by_lang"]["zh"]["engines"]["counting:cv2:me"] == 4


def test_global_cache_invalidates_when_prompt_wav_is_updated(tmp_path, monkeypatch):
    prompts = tmp_path / "engines" / "prompts"
    prompts.mkdir(parents=True)
    prompt_wav = prompts / "testvoice.wav"
    prompt_wav.write_bytes(b"old-prompt")
    old_ts = time.time() - 120
    os.utime(prompt_wav, (old_ts, old_ts))
    monkeypatch.setattr(narration, "PROJECT", tmp_path)

    class StubProvider:
        name = "cosyvoice"

        def __init__(self):
            self.n = 0

        def cache_identity(self):
            return {"provider": "cosyvoice", "model": "cosyvoice2", "seed": 42, "rev": 2}

        def synth(self, text, lang, voice, speed, instruct=None):
            self.n += 1
            return Speech(np.full(int(0.2 * SR), 0.1 * self.n, dtype=np.float32), [Unit(text, 0.0, 0.2)], True, engine=f"cosyvoice:{voice}")

    cache = cachemod.Cache(tmp_path, "tts/zh")
    prov = StubProvider()
    s1 = narration._synth_cached(prov, "测试音色更新。", "zh", "cv2:testvoice", 1.05, cache, instruct="沉稳")
    assert s1.from_cache is False
    assert prov.n == 1

    # Unchanged prompt -> cache hit
    s2 = narration._synth_cached(prov, "测试音色更新。", "zh", "cv2:testvoice", 1.05, cache, instruct="沉稳")
    assert s2.from_cache is True
    assert prov.n == 1

    # Touch prompt_wav into the future -> cache invalidates and re-synthesizes
    new_ts = time.time() + 10
    os.utime(prompt_wav, (new_ts, new_ts))
    s3 = narration._synth_cached(prov, "测试音色更新。", "zh", "cv2:testvoice", 1.05, cache, instruct="沉稳")
    assert s3.from_cache is False
    assert prov.n == 2


def test_tts_mode_switches_cleanly_between_fast_kokoro_and_final_cosyvoice(monkeypatch):
    monkeypatch.delenv("VAGENT_TTS_MODE", raising=False)
    monkeypatch.delenv("VAGENT_ZH_TTS", raising=False)

    cfg_fast = configmod.load(tts_mode="fast")
    assert cfg_fast["tts"]["zh"]["provider"] == "kokoro"
    assert cfg_fast["tts"]["zh"]["model"] == "v1.1-zh"
    assert cfg_fast["tts"]["zh_mode"] == "fast"
    # English voice stays untouched
    assert cfg_fast["tts"]["en"]["provider"] == "kokoro"

    cfg_final = configmod.load(tts_mode="cosyvoice")
    assert cfg_final["tts"]["zh"]["provider"] == "cosyvoice"
    assert cfg_final["tts"]["zh_mode"] == "final"

    # Env var VAGENT_TTS_MODE=fast activates fast channel when mode is 'config'
    monkeypatch.setenv("VAGENT_TTS_MODE", "fast")
    cfg_env = configmod.load()
    assert cfg_env["tts"]["zh"]["provider"] == "kokoro"
    assert cfg_env["tts"]["zh_mode"] == "fast"


def test_fast_and_final_engines_never_collide_in_global_cache():
    from vagent.tts.cosyvoice import CosyVoiceProvider
    from vagent.tts.kokoro import KokoroProvider

    fast = KokoroProvider(configmod.PROJECT / "models", "v1.1-zh")
    final = CosyVoiceProvider(model="cosyvoice2", seed=42)
    d_fast = narration._cache_digest(fast, "不要排场，要实用。", "zh", "zm_010", 1.05, "")
    d_final = narration._cache_digest(final, "不要排场，要实用。", "zh", "cv2:me", 1.05, "请用沉稳且富有感染力的语调表达")
    assert d_fast != d_final


def test_cli_tts_status_and_cache_commands():
    from vagent.cli import main

    assert main(["tts", "status", "--json"]) == 0
    assert main(["tts", "cache", "--json"]) == 0
