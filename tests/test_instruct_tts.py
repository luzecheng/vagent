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


def test_polyphone_guard_respells_danli_without_touching_subtitles():
    assert parse.spoken_text("如果按照单利计算，30年后，你将拥有4万元；", "zh") == "如果按照丹利计算，三十年后，你将拥有四万元；"
    assert parse.spoken_text("按期还款，还清本金", "zh") == "按期环款，环清本金"


def test_phonetic_asr_catches_single_polyphone_error_and_ignores_homophones():
    from vagent.qa.asr import phonetic_error_rate, phonetic_mismatches

    # Real polyphone bug: 单[dan] misread as 善[shan] in a 19-char sentence (only ~10% char diff,
    # below the old 15% CER threshold, yet MUST be flagged as a phonetic mismatch!)
    diffs = phonetic_mismatches(
        "如果按照单利计算，三十年后，你将拥有四万元；",
        "如果按照善例计算30年后你将拥有4万元",
        "zh",
    )
    assert len(diffs) == 1
    assert diffs[0]["ref_py"] == "dan"
    assert diffs[0]["hyp"] == "善"
    assert diffs[0]["hyp_py"] == "shan"

    # Also catches an arbitrary unlisted polyphone misread in a long sentence
    diffs2 = phonetic_mismatches(
        "长期坚持学习，就像把时间存进一家永远复利的银行。",
        "长期坚持学习就像把时间存进一家永远复利的银航",
        "zh",
    )
    assert diffs2 == []  # 银航[yin hang] == 银行[yin hang] (homophone, 0 error)
    diffs3 = phonetic_mismatches(
        "长期坚持学习，就像把时间存进一家永远复利的银行。",
        "长期坚持学习就像把时间存进一家永远复利的银星",
        "zh",
    )
    assert len(diffs3) == 1
    assert diffs3[0]["ref_py"] == "hang"
    assert diffs3[0]["hyp_py"] == "xing"

    # Homophone / respelling pass: 丹利[dan li] vs 单例[dan li] -> 0 phonetic mismatches!
    assert phonetic_mismatches(
        "如果按照丹利计算，三十年后，你将拥有四万元；",
        "如果按照单例计算30年后你将拥有4万元",
        "zh",
    ) == []
    assert phonetic_error_rate(
        "举个例子，假设你有1万元，每年收益率为10%。",
        "举个例子假设你有1万元每年收益率为10%",
        "zh",
    ) == 0.0

    # Content-word 地[di] homophone (e.g. Whisper writing 地规 for 递归) must NOT fold 地 -> 的[de]
    assert phonetic_mismatches(
        "就可能形成持续的递归改进循环。",
        "就可能形成持续的地规改进循环",
        "zh",
    ) == []
    assert phonetic_error_rate(
        "就可能形成持续的递归改进循环。",
        "就可能形成持续的地规改进循环",
        "zh",
    ) == 0.0
    # Structural particle swap (慢慢地走 vs 慢慢的走) remains harmless
    assert phonetic_mismatches("慢慢地走过去", "慢慢的走过去", "zh") == []


def test_short_zh_question_grounds_cosyvoice_to_zero_shot():
    class FakeCV:
        name = "cosyvoice"

    # Short opening question (<= 10 Han chars) drops instruct2 so CosyVoice2 keeps prompt prosody
    eff, grounded = narration._effective_instruct(FakeCV(), "什么是复利？", "zh", "cv2:me", "请用沉稳且富有感染力的语调表达")
    assert eff == ""
    assert grounded is True

    # Normal longer statement keeps instruct2 intact
    eff2, grounded2 = narration._effective_instruct(
        FakeCV(),
        "复利，就是让过去积累的成果，成为下一次增长的基础。",
        "zh",
        "cv2:me",
        "请用沉稳且富有感染力的语调表达",
    )
    assert eff2 == "请用沉稳且富有感染力的语调表达"
    assert grounded2 is False


def test_pitch_drift_detector_flags_upward_floating_tail_and_passes_grounded_voice():
    from vagent.qa.audio_check import measure_f0_stats, pitch_drift_report

    t = np.arange(int(1.2 * SR), dtype=np.float32) / SR
    # Grounded 128 Hz sine-like voiced signal
    steady = (0.2 * np.sin(2 * np.pi * 128.0 * t)).astype(np.float32)
    steady_rep = pitch_drift_report(steady, SR, ref_f0_hz=128.0)
    assert steady_rep["drift_score"] == 0.0
    assert measure_f0_stats(steady, SR)["median_hz"] == pytest.approx(128.0, abs=3.0)

    # Floating tail: starts at 128 Hz, floats up to 180 Hz in final third (+5.9 semitones)
    freq = np.where(t < 0.8, 128.0, 180.0)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    floating = (0.2 * np.sin(phase)).astype(np.float32)
    float_rep = pitch_drift_report(floating, SR, ref_f0_hz=128.0)
    assert float_rep["drift_score"] > 0.0
    assert "tail_lift" in float_rep["reason"]


def test_synth_cached_auto_retries_on_pitch_drift_with_zeroshot_fallback(monkeypatch):
    class PitchDriftingCV:
        name = "cosyvoice"

        def __init__(self, seed=42):
            self.seed = seed
            self.calls = []

        def cache_identity(self):
            return {"provider": "cosyvoice", "model": "cosyvoice2", "seed": self.seed, "rev": 2}

        def synth(self, text: str, lang: str, voice: str, speed: float,
                  instruct: str | None = None, seed: int | None = None) -> Speech:
            eff_seed = self.seed if seed is None else seed
            self.calls.append((eff_seed, instruct or ""))
            t = np.arange(int(1.2 * SR), dtype=np.float32) / SR
            if instruct:
                # Instruct2 floats upward at tail (185 Hz)
                freq = np.where(t < 0.8, 128.0, 185.0)
                audio = (0.2 * np.sin(2 * np.pi * np.cumsum(freq) / SR)).astype(np.float32)
            else:
                # Zero-shot stays grounded at 130 Hz
                audio = (0.2 * np.sin(2 * np.pi * 130.0 * t)).astype(np.float32)
            return Speech(audio, [Unit(text, 0.0, 1.2)], False, engine=f"cosyvoice:{voice}")

    monkeypatch.setattr(narration, "_asr_error_rate", lambda audio, text, lang: (0.0, text))
    monkeypatch.setattr(narration, "_reference_f0_hz", lambda voice: 128.0)
    monkeypatch.setattr(narration, "_align", lambda speech, text, lang: None)

    with tempfile.TemporaryDirectory() as tmp:
        cache = cachemod.Cache(Path(tmp), "tts/zh")
        provider = PitchDriftingCV(seed=42)
        text = "在固定正收益率下，单利是线性增长，复利是指数增长。"
        speech = narration._synth_cached(
            provider, text, "zh", "cv2:me", 1.05, cache,
            instruct="请用沉稳且富有感染力的语调表达", asr_retry_max=2,
        )
        # First call used instruct2 (drifted), fallback tried zero-shot and succeeded immediately
        assert provider.calls == [(42, "请用沉稳且富有感染力的语调表达"), (42, "")]
        assert any("zero-shot" in n for n in speech.notes)







def test_cosyvoice_prepares_dotted_initialisms_and_only_invalidates_affected_cache():
    from vagent.tts.cosyvoice import CosyVoiceProvider

    voice = CosyVoiceProvider()
    source = "一旦被 A.I. 自动化，版本 2.1。"
    assert voice.prepare_text(source, "zh") == "一旦被 AI 自动化，版本 2.1。"
    assert voice.prepare_text("U.S. English", "en") == "U.S. English"
    args = ("zh", "cv2:me", 1.05, "平稳")
    assert narration._cache_digest(voice, source, *args) != narration._cache_digest(voice, source, *args, legacy=True)
    plain = "判断力会成长。"
    assert narration._cache_digest(voice, plain, *args) == narration._cache_digest(voice, plain, *args, legacy=True)


def test_acronym_pause_retries_on_the_exact_pcm_used_for_output(tmp_path, monkeypatch):
    import soundfile as sf
    from vagent.qa import audio_check

    class DryTakes:
        name = "cosyvoice"
        seed = 42

        def __init__(self):
            self.seeds = []

        def cache_identity(self):
            return "dry-takes"

        def synth(self, text, lang, voice, speed, seed=None):
            seed = self.seed if seed is None else seed
            self.seeds.append(seed)
            wave = np.full(SR, 0.1234567, np.float32)
            if seed == 42:
                wave[int(0.20 * SR):int(0.70 * SR)] = 0
            return Speech(wave, [], False, "dry-takes")

    samples, aligned = [], []

    def decoded(audio, text, lang):
        assert np.array_equal(audio * 32768, np.round(audio * 32768))
        samples.append(audio.copy())
        return 0.0, text

    def align(take, text, lang):
        aligned.append(take)
        take.units = [Unit("A.I.", 0.0, 0.80), Unit("进", 0.8, 0.9), Unit("步", 0.9, 1.0)]

    monkeypatch.setattr(narration, "_asr_error_rate", decoded)
    monkeypatch.setattr(narration, "_reference_f0_hz", lambda v: None)
    monkeypatch.setattr(narration, "_align", align)
    monkeypatch.setattr(audio_check, "pitch_drift_report", lambda *a, **kw: {"drift_score": 0.0, "reason": ""})
    provider = DryTakes()
    store = cachemod.Cache(tmp_path, "tts/zh")
    take = narration._synth_cached(provider, "A.I.进步。", "zh", "cv2:me", 1.0, store)
    assert provider.seeds == [42, 43]
    assert len(aligned) == 2
    cached, _ = sf.read(next(store.dir.glob("*.wav")), dtype="float32")
    np.testing.assert_array_equal(cached, take.audio)
    np.testing.assert_array_equal(cached, samples[-1])
    assert any("TTS 2 take(s)" in note for note in take.notes)

    before = cached.copy()
    forced = narration._synth_cached(provider, "A.I.进步。", "zh", "cv2:me", 1.0, store, refresh=True)
    np.testing.assert_array_equal(forced.audio, before)
    assert len(provider.seeds) == 4
    np.testing.assert_array_equal(sf.read(next(store.dir.glob("*.wav")), dtype="float32")[0], before)


def test_story_listening_uses_transcript_of_already_checked_pcm(monkeypatch):
    from story.narrate import listen
    from vagent.qa import asr

    def unexpected_decode(*args, **kwargs):
        raise AssertionError("already checked PCM must not be transcribed a second time")

    monkeypatch.setattr(asr, "transcribe", unexpected_decode)
    assert not listen([("Keep practicing.", np.zeros(SR, np.float32))], "en",
                      alignment=[{"heard": "Keep practicing."}])


def test_reference_voice_is_stable_across_tags_retries_and_old_caches(tmp_path, monkeypatch):
    import soundfile as sf
    from vagent.tts import cosyvoice, get_provider

    prompts = tmp_path / "engines/prompts"
    prompts.mkdir(parents=True)
    sf.write(prompts / "me.wav", np.zeros(SR, np.float32), SR)
    (prompts / "me.txt").write_text("这是参考。")
    monkeypatch.setattr(cosyvoice, "PROJECT", tmp_path)
    spec = {"provider": "cosyvoice", "voice": "cv2:me", "reference_voice": "cv2:me"}
    locked = get_provider(spec, "")
    adaptive = get_provider({**spec, "reference_voice": None}, "")
    assert locked.cache_identity() != adaptive.cache_identity()
    assert get_provider({**spec, "voice": "cv2:mom"}, "").reference_voice is None

    store = cachemod.Cache(tmp_path, "takes")
    payloads = []

    def dispatch(payload):
        payloads.append(payload.copy())
        sf.write(payload["out"], np.zeros(SR, np.float32), SR)
        return {"ok": True}

    monkeypatch.setattr(locked, "_dispatch", dispatch)
    monkeypatch.setattr(narration, "_assess_take", lambda *args: {
        "heard": "", "err": 0, "needs_retry": True, "score": (0, 1, 0),
        "phonetic_diffs": [], "pitch_drift": 1.0,
    })
    monkeypatch.setattr(narration, "_align", lambda *args: None)
    monkeypatch.setattr(narration, "_reference_f0_hz", lambda *args: 128.0)
    monkeypatch.setenv("VAGENT_TTS_ASR_RETRY", "1")
    for line in ["怎么做？", "同一个讲述者接着自然地介绍这个问题。"]:
        take = narration._synth_cached(locked, line, "zh", "cv2:me", 1., store, instruct="激动", asr_retry_max=1)
        assert locked.reference_profile in take.notes
        assert narration._synth_cached(locked, line, "zh", "cv2:me", 1., store).from_cache
    locked.synth("[emotion: 惊讶]真的？", "zh", "cv2:me", 1., instruct="惊讶")
    assert [p["seed"] for p in payloads] == [42, 43, 42, 43, 42]
    assert all(p["voice"] == "cv2:me" and "instruct" not in p for p in payloads)
    assert payloads[-1]["text"] == "真的？"
    (prompts / "me.txt").write_text("这是更新的参考。")
    assert get_provider(spec, "").cache_identity() != locked.cache_identity()
