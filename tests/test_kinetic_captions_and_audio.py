"""Tests for Module 6: Word-Synced Kinetic Captions & 3-Track Cinema Sound Design."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from robotfilm.fast_compose import (
    align_caption_tokens,
    caption_spring_ease,
    classify_caption_style,
    compute_moving_pill_box,
    is_numeric_punch_token,
    render_subtitle_stream,
    tokenize_caption_text,
)
from vagent.audio.foley import (
    ROOM_TONE_THEMES,
    SEMANTIC_FOLEY_NAMES,
    SR,
    build_breath_vacuum_envelope,
    ensure_foley_library,
    synthesize_room_tone,
)
from vagent.audio.mix import mix


class _MockKineticFilm:
    W = 1080
    H = 1920
    u = 1.0
    portrait = True
    lang = "zh"
    show_cover = True
    show_quotes = False
    subtitle_panel = True
    secondary_timeline = None

    def __init__(self) -> None:
        self.shots = [
            {
                "id": 1,
                "start": 0.0,
                "end": 3.0,
                "quote": None,
                "highlight": ["后量子"],
                "subs": [
                    {"text": "12月3日比特币加速抗量子升级", "start": 0.1, "end": 2.8},
                ],
            },
            {
                "id": 2,
                "start": 3.0,
                "end": 6.0,
                "quote": "一个系统的长期安全，取决于它能否及时完成自我升级。",
                "quote_at": 3.2,
                "highlight": [],
                "subs": [
                    {"text": "取决于它能否及时完成自我升级", "start": 3.2, "end": 5.8},
                ],
            },
        ]
        self.tl = {
            "sample_rate": 48000,
            "sentences": [
                {
                    "id": 1,
                    "shot_ids": [1],
                    "start_sample": 4800,  # 0.1s
                    "units": [
                        {"text": "十", "start": 0.00, "end": 0.15},
                        {"text": "二", "start": 0.15, "end": 0.30},
                        {"text": "月", "start": 0.30, "end": 0.45},
                        {"text": "三", "start": 0.45, "end": 0.65},
                        {"text": "日", "start": 0.65, "end": 0.85},
                        {"text": "比", "start": 0.90, "end": 1.10},
                        {"text": "特", "start": 1.10, "end": 1.30},
                        {"text": "币", "start": 1.30, "end": 1.50},
                        {"text": "加", "start": 1.55, "end": 1.75},
                        {"text": "速", "start": 1.75, "end": 1.95},
                        {"text": "抗", "start": 2.00, "end": 2.20},
                        {"text": "量", "start": 2.20, "end": 2.40},
                        {"text": "子", "start": 2.40, "end": 2.55},
                        {"text": "升", "start": 2.55, "end": 2.65},
                        {"text": "级", "start": 2.65, "end": 2.70},
                    ],
                },
                {
                    "id": 2,
                    "shot_ids": [2],
                    "start_sample": 153600,  # 3.2s
                    "units": [
                        {"text": ch, "start": i * 0.18, "end": (i + 1) * 0.18}
                        for i, ch in enumerate("取决于它能否及时完成自我升级")
                    ],
                },
            ],
        }

    def shot_at(self, t: float) -> int:
        return 0 if t < 3.0 else 1


class TestKineticCaptions:
    def test_tokenizes_zh_dates_and_en_words_cleanly(self):
        zh_toks = tokenize_caption_text("他们计划在2027年1月底前提出方案", lang="zh")
        assert any("2027年1月底" in t for t in zh_toks)
        assert is_numeric_punch_token("2027年1月底")
        assert is_numeric_punch_token("12月3日")

        en_toks = tokenize_caption_text("Bitcoin developers target January 2027.", lang="en")
        assert [t.strip() for t in en_toks] == ["Bitcoin", "developers", "target", "January", "2027."]

    def test_classifies_standard_vs_numeric_vs_quote_hero(self):
        assert classify_caption_style({"quote": None}, "他们计划在2027年1月底前") == "numeric_hero"
        assert classify_caption_style({"quote": None}, "面对近期市场对密码学安全的担忧") == "standard"
        assert (
            classify_caption_style(
                {"quote": "一个系统的长期安全，不仅取决于它今天有多安全"},
                "不仅取决于它今天有多安全",
            )
            == "quote_hero"
        )

    def test_static_borderless_subtitles_are_default(self, tmp_path: Path):
        film = _MockKineticFilm()
        film.subtitle_panel = False
        film._words = lambda cr, shot_idx, t_mid: None
        info = render_subtitle_stream(film, tmp_path / "static_subs", duration=6.0, fps=30)
        assert info["kinetic"] is False
        assert info["unique_cues"] == 2
        assert info["ffconcat"].is_file()

    def test_aligns_whisper_units_and_renders_kinetic_png_stream(self, tmp_path: Path):
        film = _MockKineticFilm()
        toks = align_caption_tokens(film, 0, film.shots[0]["subs"][0], clip_start=0.0)
        assert len(toks) >= 3
        assert toks[0]["start"] == 0.1
        assert toks[-1]["end"] == 2.8
        for a, b in zip(toks, toks[1:]):
            assert a["end"] <= b["start"] + 1e-4

        info = render_subtitle_stream(film, tmp_path / "ksubs", duration=6.0, fps=30, kinetic_captions=True)
        assert info["kinetic"] is True
        # Multiple distinct word-highlighted PNGs generated for 2 cues
        assert info["unique_cues"] >= 6
        assert info["ffconcat"].is_file()
        segs = info["segments"]
        assert segs[0]["f0"] == 0 and segs[-1]["f1"] == 180

    def test_caption_spring_ease_and_moving_pill_glide(self, tmp_path: Path):
        assert caption_spring_ease(0.0) == 0.0
        assert caption_spring_ease(1.0) == 1.0
        peak = max(caption_spring_ease(i / 100.0) for i in range(101))
        assert 1.03 < peak < 1.22

        prev_sl = {"cx": 200.0, "cy": 1400.0, "adv": 80.0, "size": 54.0}
        cur_sl = {"cx": 360.0, "cy": 1400.0, "adv": 140.0, "size": 54.0}
        x0, _, w0, _ = compute_moving_pill_box(cur_sl, prev_sl, 0.0, pad_x=14.0, pad_y=8.0)
        x_glide, _, w_glide, _ = compute_moving_pill_box(cur_sl, prev_sl, 0.12, pad_x=14.0, pad_y=8.0)
        x_peak, _, w_peak, _ = compute_moving_pill_box(cur_sl, prev_sl, 0.35, pad_x=14.0, pad_y=8.0)
        x1, _, w1, _ = compute_moving_pill_box(cur_sl, prev_sl, 1.0, pad_x=14.0, pad_y=8.0)
        # Pill glides rightward, briefly overshoots with spring physics, and settles cleanly at cur_sl
        assert (x0 + w0 * 0.5) < (x_glide + w_glide * 0.5) < (x1 + w1 * 0.5)
        assert (x_peak + w_peak * 0.5) > (x1 + w1 * 0.5)
        assert w0 < w_glide < w1 < w_peak

        # New row pops smoothly open in place
        row2_sl = {"cx": 360.0, "cy": 1480.0, "adv": 140.0, "size": 54.0}
        _, _, w_pop0, _ = compute_moving_pill_box(row2_sl, prev_sl, 0.0, pad_x=14.0, pad_y=8.0)
        _, _, w_pop1, _ = compute_moving_pill_box(row2_sl, prev_sl, 1.0, pad_x=14.0, pad_y=8.0)
        assert w_pop0 < w_pop1

        # Moving-pill mode emits richer multi-phase spring frames than classic mode
        film_mp = _MockKineticFilm()
        info_mp = render_subtitle_stream(film_mp, tmp_path / "mp", duration=6.0, fps=30, kinetic_captions=True)
        film_cl = _MockKineticFilm()
        film_cl.ep = type("Ep", (), {"KINETIC_CAPTION_STYLE": "classic"})()
        info_cl = render_subtitle_stream(film_cl, tmp_path / "cl", duration=6.0, fps=30, kinetic_captions=True)
        assert info_mp["unique_cues"] > info_cl["unique_cues"]


class TestCinemaThreeTrackAudio:
    def test_foley_library_assets_exist_and_are_valid_stereo(self):
        sfx_dir = Path("/Users/luzhongliang/vagent/robotfilm/sfx")
        paths = ensure_foley_library(sfx_dir)
        for name in SEMANTIC_FOLEY_NAMES:
            p = paths[name]
            assert p.is_file() and p.stat().st_size > 4096
            data, sr = sf.read(p, dtype="float32")
            assert sr == SR
            assert data.ndim == 2 and data.shape[1] == 2
            assert float(np.max(np.abs(data))) > 0.25

    def test_room_tone_themes_are_melody_free_and_non_silent(self):
        for theme in ROOM_TONE_THEMES:
            buf = synthesize_room_tone(2.5, world_theme=theme, seed=19, sr=SR)
            assert buf.shape == (int(2.5 * SR), 2)
            rms = float(np.sqrt(np.mean(buf ** 2)))
            assert 0.01 < rms < 0.45
            # Check in-band spectral crest: broadband room tone must not have a dominant musical pitch spike
            spec = np.abs(np.fft.rfft(buf[:, 0].astype(np.float64)))
            active_bins = spec[spec > float(np.max(spec)) * 0.05]
            assert len(active_bins) >= 400, f"{theme} room tone bandwidth too narrow ({len(active_bins)} bins)"
            inband_crest = float(np.max(active_bins) / (np.median(active_bins) + 1e-12))
            assert inband_crest < 18.0, f"{theme} room tone looks too tonal (inband_crest={inband_crest:.1f})"

    def test_breath_vacuum_drops_gain_by_18db_for_250ms(self):
        n = 4 * SR
        env = build_breath_vacuum_envelope(n, [2.0], sr=SR, pre_s=0.25, depth_db=18.0)
        # Before vacuum (1.0s): unity gain
        assert float(env[int(1.0 * SR)]) > 0.99
        # Inside 0.25s pre-quote vacuum (1.88s): attenuated ~ -18 dB (~0.126)
        assert float(env[int(1.88 * SR)]) < 0.16
        # After release (2.15s): restored to unity gain
        assert float(env[int(2.15 * SR)]) > 0.99

    def test_mix_three_track_broadcast_foley_room_tone_and_vacuum(self, tmp_path: Path):
        # Create a 4-second speech-like modulated voice test signal
        dur = 4.0
        n = int(dur * SR)
        t = np.linspace(0.0, dur, n, dtype=np.float32)
        rng = np.random.default_rng(7)
        voice = (
            0.18 * np.sin(2.0 * np.pi * 190.0 * t)
            + 0.08 * np.sin(2.0 * np.pi * 520.0 * t)
            + 0.03 * rng.standard_normal(n).astype(np.float32)
        ) * (0.5 + 0.5 * np.sin(2.0 * np.pi * 2.5 * t))
        # Leave a brief pause right around 2.8-3.0s before quote
        voice[int(2.75 * SR):int(3.0 * SR)] *= 0.05
        voice_wav = tmp_path / "voice.wav"
        sf.write(voice_wav, voice, SR)

        out, stats = mix(
            voice_wav,
            dur,
            19,
            tmp_path / "mix_work",
            music=False,
            sfx_events=[
                (0.05, "sub_drop", 0.24),
                (0.90, "paper_turn", 0.22),
                (1.60, "highlighter_sweep", 0.20),
                (2.20, "glass_tap", 0.20),
                (3.05, "key_tap", 0.20),
            ],
            broadcast_polish=True,
            room_tone="quantum_vault",
            breath_vacuums=[3.0],
        )
        assert out.is_file()
        assert abs(stats["final_lufs"] - (-16.0)) <= 1.0
        assert stats["music_lufs"] is None  # strictly no melody BGM
        assert stats["room_tone_theme"] == "quantum_vault"
        assert stats["room_tone_lufs"] is not None
        assert -37.0 <= stats["room_tone_lufs"] <= -26.0
        assert stats["sfx_count"] == 5
        assert stats["breath_vacuum_count"] == 1
        assert stats["broadcast_polish"] is True
