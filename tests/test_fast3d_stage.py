from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import cairo

from robotfilm.derivatives import pick_best_highlight_window, render_ctr_cover_variants
from robotfilm.fast_compose import (
    BT709_FFMPEG_FLAGS,
    build_fast3d_ffmpeg_cmd,
    render_cover_overlay,
    render_subtitle_stream,
)
from robotfilm.speech_driver import build_speech_plan, extract_semantic_cues
from robotfilm.three_actor import ENGINE_DIR, engine_fingerprint


class _StubFilm:
    """Minimal Film-compatible stub exercising render_cover_overlay & render_subtitle_stream."""

    def __init__(self, *, with_quote: bool = False):
        self.W = 1080
        self.H = 1920
        self.show_cover = True
        self.show_quotes = True
        self.secondary_timeline = None
        self.shots = [
            {
                "id": 1,
                "start": 0.0,
                "end": 5.0,
                "quote": "Do practical work." if with_quote else None,
                "quote_at": 2.0 if with_quote else None,
                "subs": [
                    {"start": 1.6, "end": 3.2, "text": "First subtitle line"},
                    {"start": 3.4, "end": 4.8, "text": "Second subtitle line"},
                ],
            },
            {
                "id": 2,
                "start": 5.0,
                "end": 8.0,
                "subs": [
                    {"start": 5.2, "end": 7.6, "text": "Third subtitle line"},
                ],
            },
        ]
        self.tl = {
            "duration": 8.0,
            "cover": {"title": "Test Cover Title", "subtitle": "A crisp subtitle"},
            "shots": self.shots,
        }
        self.cover_calls = 0
        self.word_calls: list[tuple[int, float, bool]] = []

    def shot_at(self, t: float) -> int:
        for idx, sh in enumerate(self.shots):
            if t < sh["end"]:
                return idx
        return len(self.shots) - 1

    def _cover(self, cr: cairo.Context, t: float) -> None:
        self.cover_calls += 1
        cr.set_source_rgba(1.0, 0.85, 0.3, 0.9)
        cr.rectangle(100, 120, 400, 120)
        cr.fill()

    def _words(self, cr: cairo.Context, i: int, t: float) -> None:
        self.word_calls.append((i, round(t, 3), self.show_cover))
        cr.set_source_rgba(0.05, 0.08, 0.16, 0.72)
        cr.rectangle(80, 1480, 920, 110)
        cr.fill()


def test_engine_fingerprint_includes_stage_world():
    stage_world = ENGINE_DIR / "stage_world.js"
    assert stage_world.is_file()
    fp = engine_fingerprint()
    assert len(fp) == 16
    assert fp == engine_fingerprint()


def test_render_cover_overlay_and_clip_skip(tmp_path: Path):
    film = _StubFilm()
    out_png = tmp_path / "cover_overlay.png"
    info = render_cover_overlay(film, out_png, clip_start=0.0)
    assert info is not None
    assert out_png.is_file()
    assert film.cover_calls == 1
    assert info["end"] > info["fade_start"] >= 0.0
    assert info["fade_dur"] > 0.0

    # Clip starting after cover end must skip cover generation
    skipped = render_cover_overlay(film, tmp_path / "cover_skip.png", clip_start=info["end"] + 0.5)
    assert skipped is None


def test_render_subtitle_stream_frame_exact_and_tight_strip(tmp_path: Path):
    film = _StubFilm(with_quote=False)
    info = render_subtitle_stream(film, tmp_path / "subs", duration=8.0, fps=30)

    # Without quotes/corners, uses a tight lower strip (saves >60% overlay pixels)
    assert info["sub_y0"] > 1000
    assert info["sub_y0"] + info["sub_h"] == 1920
    assert info["unique_cues"] == 3
    assert info["n_frames"] == 240
    # Cover must stay disabled while rendering subtitle strips and restored afterward
    assert all(show_cov is False for _, _, show_cov in film.word_calls)
    assert film.show_cover is True

    # Contiguous frame coverage from 0..n_frames with zero drift
    segs = info["segments"]
    assert segs[0]["f0"] == 0
    assert segs[-1]["f1"] == 240
    for a, b in zip(segs, segs[1:]):
        assert a["f1"] == b["f0"]

    text = info["ffconcat"].read_text(encoding="utf-8")
    assert text.startswith("ffconcat version 1.0\n")
    assert text.count("duration ") == len(segs)
    # Final file repeated once for FFmpeg concat demuxer
    assert text.count("file '") == len(segs) + 1


def test_render_subtitle_stream_full_canvas_when_quotes_present(tmp_path: Path):
    film = _StubFilm(with_quote=True)
    info = render_subtitle_stream(film, tmp_path / "subs_q", duration=8.0, fps=30)
    assert info["sub_y0"] == 0
    assert info["sub_h"] == 1920


def test_build_fast3d_ffmpeg_cmd_vt_and_x264(tmp_path: Path):
    stage = tmp_path / "stage.mp4"
    audio = tmp_path / "audio.wav"
    sky = tmp_path / "sky.mov"
    cov = tmp_path / "cov.png"
    subs = tmp_path / "subs.ffconcat"
    for p in (stage, audio, sky, cov, subs):
        p.write_bytes(b"stub")

    out = tmp_path / "out.mp4"
    cmd_vt, codec_vt = build_fast3d_ffmpeg_cmd(
        stage_mp4=stage,
        audio_wav=audio,
        out_mp4=out,
        width=1080,
        height=1920,
        fps=30,
        expected_frames=450,
        duration=15.0,
        sky_overlay={"video": sky, "x": 60, "y": 385, "width": 960, "height": 600, "alpha": 1.0},
        sky_fade_in=(1.1, 0.45),
        cover_info={"path": cov, "fade_start": 0.75, "fade_dur": 0.8, "end": 1.55},
        subtitle_info={"ffconcat": subs, "sub_y0": 1190, "unique_cues": 4},
        closing_fade=True,
        use_videotoolbox=True,
    )
    assert codec_vt == "h264_videotoolbox"
    assert "h264_videotoolbox" in cmd_vt
    assert "-frames:v" in cmd_vt and "450" in cmd_vt
    for flag in BT709_FFMPEG_FLAGS:
        assert flag in cmd_vt
    fc = cmd_vt[cmd_vt.index("-filter_complex") + 1]
    assert "overlay=60:385" in fc
    assert "overlay=0:0" in fc
    assert "overlay=0:1190" in fc
    assert "fade=t=out:st=14.350:d=0.650:color=#04060E" in fc

    cmd_x264, codec_x264 = build_fast3d_ffmpeg_cmd(
        stage_mp4=stage,
        audio_wav=audio,
        out_mp4=out,
        width=1080,
        height=1920,
        fps=30,
        expected_frames=450,
        duration=15.0,
        use_videotoolbox=False,
    )
    assert codec_x264 == "libx264"
    assert "libx264" in cmd_x264


def test_semantic_cues_bilingual_compare_think_and_sky():
    shots = [
        {
            "id": 1,
            "start": 0.0,
            "end": 12.0,
            "diagram_zh": {"title": "对比图"},
            "subs": [
                {"start": 2.0, "end": 4.2, "text": "先看 20 万 vs 50 万的真实差距"},
                {"start": 5.0, "end": 7.0, "text": "现在问自己一个问题：到底值不值？"},
                {"start": 8.0, "end": 10.5, "text": "你看上方画面里的曲线结构"},
            ],
        },
        {
            "id": 2,
            "start": 12.0,
            "end": 18.0,
            "subs": [
                {"start": 12.5, "end": 14.8, "text": "Why settle for a flat cutout instead of live 3D?"},
                {"start": 15.4, "end": 17.5, "text": "Honestly, practical execution matters most."},
            ],
        },
    ]
    cues = extract_semantic_cues(shots, duration=18.0, has_sky_overlay=True, cover_end=1.55)
    kinds = [c["kind"] for c in cues]
    assert "compare_ab" in kinds
    assert "think_temple" in kinds
    assert "sky_guide" in kinds
    assert "heart_sincere" in kinds
    # Cues must stay sorted and non-overlapping
    for a, b in zip(cues, cues[1:]):
        assert a["t_end"] <= b["t_start"] + 1e-6


def test_always_forward_stage_track_and_stop_marks():
    tl = {
        "duration": 22.0,
        "shots": [
            {"id": 1, "start": 0.0, "end": 5.0, "subs": [{"start": 1.8, "end": 4.5, "text": "Opening hook"}]},
            {"id": 2, "start": 5.0, "end": 10.5, "subs": [{"start": 5.5, "end": 9.8, "text": "Compare 20万 vs 50万"}]},
            {"id": 3, "start": 10.5, "end": 16.0, "subs": [{"start": 11.0, "end": 15.2, "text": "Ask yourself why?"}]},
            {"id": 4, "start": 16.0, "end": 22.0, "subs": [{"start": 16.5, "end": 21.0, "text": "Closing thought"}]},
        ],
    }
    plan = build_speech_plan(None, tl, fps=30, width=1080, height=1920, has_sky_overlay=True)
    assert plan["version"] == 6
    assert len(plan["stop_marks"]) >= 2
    assert len(plan["semantic_cues"]) >= 2
    # Every walk segment must advance strictly forward (+1), never walking backward!
    for seg in plan["walk_segments"]:
        assert seg["dir"] == 1
        assert seg["x1"] > seg["x0"]
    # Stage track rx must be monotonically non-decreasing
    rxs = [f["rx"] for f in plan["stage_track"]]
    for a, b in zip(rxs, rxs[1:]):
        assert b >= a - 1e-4


def test_fast_hook_mode_instant_center_stage_and_snappy_cover(tmp_path: Path):
    tl = {
        "duration": 18.0,
        "shots": [
            {"id": 1, "start": 0.0, "end": 6.0, "subs": [{"start": 0.28, "end": 3.5, "text": "不要排场，只要实用！"}]},
            {"id": 2, "start": 6.0, "end": 12.0, "subs": [{"start": 6.2, "end": 10.5, "text": "20万 vs 50万差在哪里？"}]},
            {"id": 3, "start": 12.0, "end": 18.0, "subs": [{"start": 12.4, "end": 17.0, "text": "记住这个原则。"}]},
        ],
    }
    plan = build_speech_plan(None, tl, fps=30, width=1080, height=1920, has_sky_overlay=True, fast_hook=True)
    assert plan["fast_hook"] is True
    assert plan["walk_in_enabled"] is False
    assert plan["cover_end"] == 0.78
    # Protagonist starts immediately center-stage facing viewer at t=0 (zero 2s walk-in delay!)
    assert plan["stage_track"][0]["rx"] == 0.0
    assert plan["stage_track"][0]["prof"] == 0.0

    film = _StubFilm()
    cov = render_cover_overlay(film, tmp_path / "cov_fast.png", clip_start=1.25, fast_hook=True)
    assert cov is not None
    assert cov["fade_start"] == 0.38
    assert cov["fade_dur"] == 0.40
    assert cov["end"] == 0.78


def test_pick_best_highlight_window_selects_viral_contrast_segment():
    tl = {
        "duration": 62.0,
        "cover": {"title": "不要排场，要实用"},
        "shots": [
            {
                "id": 1, "start": 0.0, "end": 20.0,
                "subs": [
                    {"start": 1.6, "end": 7.0, "text": "今天我们随便聊一聊日常办公的小观察。"},
                    {"start": 7.2, "end": 13.0, "text": "很多团队每天都在开会讨论流程细节。"},
                    {"start": 13.2, "end": 19.5, "text": "下面我们慢慢展开今天的几个案例。"},
                ],
            },
            {
                "id": 2, "start": 20.0, "end": 41.0,
                "quote": "不要排场，要实用",
                "subs": [
                    {"start": 20.2, "end": 26.5, "text": "先问自己一个问题：20万 vs 50万的真实差距在哪？"},
                    {"start": 26.8, "end": 33.5, "text": "其实真相很反常识，不是预算不够，而是把钱全花在排场上了。"},
                    {"start": 33.8, "end": 39.8, "text": "真正把产出翻倍的，从来不是排场，而是实用！"},
                ],
            },
            {
                "id": 3, "start": 41.0, "end": 62.0,
                "subs": [
                    {"start": 41.5, "end": 48.0, "text": "感谢你看到这里，下期我们继续分享。"},
                    {"start": 48.5, "end": 58.0, "text": "如果你有其他想法欢迎留言交流。"},
                ],
            },
        ],
    }
    win = pick_best_highlight_window(tl, min_s=15.0, max_s=25.0)
    assert 15.0 <= win["duration"] <= 25.0
    # Must pick Shot 2 (the high-impact contrast & question segment ~20s-40s!)
    assert 19.5 <= win["start"] <= 21.0
    assert 39.0 <= win["end"] <= 41.0
    assert "20万" in win["full_text"] or "实用" in win["full_text"]


def test_render_ctr_cover_variants_creates_two_1080x1920_pngs(tmp_path: Path):
    base = tmp_path / "base.png"
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.11, 0.24)
    cr.paint()
    surf.write_to_png(str(base))

    tl = {
        "duration": 95.0,
        "cover": {"title": "不要排场，要实用", "subtitle": "为什么 90% 的投入都打水漂了？"},
        "shots": [],
    }
    covers = render_ctr_cover_variants(
        base,
        tl,
        tmp_path / "deriv",
        lang="zh",
        highlight_meta={"hook_line": "其实真相很反常识：真正把产出翻倍的是实用"},
    )
    assert len(covers) == 2
    for p in covers:
        assert p.is_file()
        loaded = cairo.ImageSurface.create_from_png(str(p))
        assert (loaded.get_width(), loaded.get_height()) == (1080, 1920)
