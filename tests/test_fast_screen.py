"""Tests for <5ms acoustic fast-screen and pre-TTS pronunciation risk hints."""
from __future__ import annotations

import numpy as np

from vagent.audio import narration
from vagent.qa.fast_screen import acoustic_fast_screen, precheck_tts_text
from vagent.tts.base import SR


def _speech_like(duration_s: float, *, amp: float = 0.25, tail_fade: bool = True) -> np.ndarray:
    """Generate a syllabically modulated speech-like signal (RMS CV ~ 0.45)."""
    n = int(round(duration_s * SR))
    t = np.arange(n, dtype=np.float32) / SR
    carrier = np.sin(2.0 * np.pi * 160.0 * t) + 0.4 * np.sin(2.0 * np.pi * 320.0 * t)
    # 4 Hz syllabic envelope modulation between 0.2 and 1.0
    env = 0.6 + 0.4 * np.sin(2.0 * np.pi * 4.0 * t)
    wave = (amp * env * carrier).astype(np.float32)
    if tail_fade and n > int(0.08 * SR):
        fade_len = int(0.08 * SR)
        wave[-fade_len:] *= np.linspace(1.0, 0.0, fade_len, dtype=np.float32)
    return wave


def test_fast_screen_passes_healthy_chinese_take():
    text = "复利就是让过去积累的成果成为下一次增长的基础。"  # 23 Han chars
    # ~5.5s -> ~4.2 chars/s (healthy natural pace)
    wave = _speech_like(5.5)
    res = acoustic_fast_screen(wave, SR, text, "zh")
    assert res.ok is True
    assert res.reasons == []
    assert 3.5 <= res.chars_per_sec <= 5.0


def test_fast_screen_catches_silence_dead_air_speed_clipping_and_hard_cut():
    text = "今天我们来聊聊什么是真正有用的系统设计。"  # 20 Han chars

    # 1. Near-silent clip
    silent = np.zeros(SR, dtype=np.float32)
    res_silent = acoustic_fast_screen(silent, SR, text, "zh")
    assert res_silent.ok is False
    assert "near_silent_or_empty" in res_silent.reasons

    # 2. Ultra-slow hallucinated drawl (16s for 20 chars = 1.25 chars/s)
    slow = _speech_like(16.0)
    res_slow = acoustic_fast_screen(slow, SR, text, "zh")
    assert res_slow.ok is False
    assert any("speaking_rate_too_slow" in r for r in res_slow.reasons)

    # 3. Ultra-fast skipped-words clip (1.4s for 20 chars = 14.3 chars/s)
    fast = _speech_like(1.4)
    res_fast = acoustic_fast_screen(fast, SR, text, "zh")
    assert res_fast.ok is False
    assert any("speaking_rate_too_fast" in r for r in res_fast.reasons)

    # 4. Long internal dead-air freeze (2.3s silent gap mid-sentence)
    frozen = np.concatenate([_speech_like(2.0), np.zeros(int(2.3 * SR), dtype=np.float32), _speech_like(2.0)])
    res_gap = acoustic_fast_screen(frozen, SR, text, "zh")
    assert res_gap.ok is False
    assert any("long_internal_dead_air" in r for r in res_gap.reasons)

    # 5. Hard mid-phoneme cutoff at end of buffer
    cut = _speech_like(4.5, tail_fade=False)
    # Boost final 40ms right to peak to simulate abrupt truncation
    cut[-int(0.04 * SR) :] = 0.35 * np.sin(2.0 * np.pi * 180.0 * np.arange(int(0.04 * SR)) / SR)
    res_cut = acoustic_fast_screen(cut, SR, text, "zh")
    assert res_cut.ok is False
    assert "hard_trailing_cut" in res_cut.reasons

    # 6. Severe digital clipping
    clipped = np.clip(_speech_like(4.5, amp=2.0), -1.0, 1.0)
    res_clip = acoustic_fast_screen(clipped, SR, text, "zh")
    assert res_clip.ok is False
    assert any("severe_clipping" in r for r in res_clip.reasons)


def test_assess_take_fast_fails_before_invoking_whisper_asr(monkeypatch):
    def forbidden_asr(*args, **kwargs):
        raise AssertionError("Whisper ASR must NOT be called when acoustic_fast_screen fails!")

    monkeypatch.setattr(narration, "_asr_error_rate", forbidden_asr)
    dead_take = np.zeros(SR, dtype=np.float32)
    verdict = narration._assess_take(dead_take, "这是一句正常长度的中文测试旁白。", "zh", 0.15, None)
    assert verdict is not None
    assert verdict["needs_retry"] is True
    assert "near_silent_or_empty" in verdict.get("fast_screen_reasons", [])


def test_precheck_tts_text_flags_mixed_english_and_ambiguous_multipliers():
    shots = [
        {"id": 1, "narration": "真正的护城河，来自每天一点点的积累。"},
        {"id": 2, "narration": "在 AI Agent 和 LLM Harness 架构里，吞吐量提升了 3x。"},
    ]
    hints = precheck_tts_text(shots, lang="zh")
    assert len(hints) == 2
    assert all(h["shot_id"] == 2 and h["code"] == "TTS001" for h in hints)
    assert any("中英混排" in h["message"] for h in hints)
    assert any("3x" in h["message"] for h in hints)


def test_fast_screen_catches_staccato_fragmentation_and_allows_natural_pauses():
    text = (
        "人工智能真正令人兴奋的地方，不只是它能够告诉我们已经知道的答案，"
        "而是它有可能帮助我们找到那些人类还不知道的答案。"
    )  # 53 Han chars, only 2 internal commas

    # Staccato take: 8 deep 200ms silences splitting speech into 0.7-1.0s fragments
    chunks = []
    for _ in range(8):
        chunks.append(_speech_like(0.85))
        chunks.append(np.zeros(int(0.20 * SR), dtype=np.float32))
    chunks.append(_speech_like(1.0))
    staccato = np.concatenate(chunks)
    res_bad = acoustic_fast_screen(staccato, SR, text, "zh")
    assert res_bad.ok is False
    assert any("staccato_fragmentation" in r for r in res_bad.reasons)
    assert res_bad.staccato_chop_gaps >= 7

    # Healthy take: only 2 natural 240ms comma pauses matching the 2 commas in text
    healthy = np.concatenate([
        _speech_like(3.2),
        np.zeros(int(0.24 * SR), dtype=np.float32),
        _speech_like(3.4),
        np.zeros(int(0.24 * SR), dtype=np.float32),
        _speech_like(3.4),
    ])
    res_ok = acoustic_fast_screen(healthy, SR, text, "zh")
    assert res_ok.ok is True
    assert res_ok.reasons == []

    # List sentence with 5 explicit commas/enumeration pauses should NOT false-positive
    list_text = "如果把这种能力应用于医学、物理学、材料科学、生命科学，以及能源领域呢？"
    list_chunks = []
    for _ in range(5):
        list_chunks.append(_speech_like(1.1))
        list_chunks.append(np.zeros(int(0.22 * SR), dtype=np.float32))
    list_chunks.append(_speech_like(1.1))
    res_list = acoustic_fast_screen(np.concatenate(list_chunks), SR, list_text, "zh")
    assert res_list.ok is True
    assert res_list.reasons == []


def test_split_zh_clause_for_fluency_balances_long_sentence_and_skips_short():
    short = "复利就是让过去积累的成果成为下一次增长的基础。"
    assert narration._split_zh_clause_for_fluency(short) is None

    long_comma = (
        "人工智能真正令人兴奋的地方，不只是它能够告诉我们已经知道的答案，"
        "而是它有可能帮助我们找到那些人类还不知道的答案。"
    )
    res = narration._split_zh_clause_for_fluency(long_comma)
    assert res is not None
    part_a, part_b, pause_s = res
    assert part_a == "人工智能真正令人兴奋的地方，不只是它能够告诉我们已经知道的答案，"
    assert part_b == "而是它有可能帮助我们找到那些人类还不知道的答案。"
    assert pause_s == 0.22

    # Stitch helper preserves non-empty smooth audio and matches loudness
    stitched = narration._trim_and_stitch_clauses(_speech_like(3.0, amp=0.25), _speech_like(2.5, amp=0.18), pause_s)
    assert stitched.ndim == 1
    assert len(stitched) > int(5.0 * SR)


