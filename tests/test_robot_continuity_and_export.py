"""Tests for Robot continuity preflight, artifact_focus safeguard, BT.709 export, and ffprobe verification."""
from __future__ import annotations

import json
import math
import subprocess
import types
from pathlib import Path

import cairo
import numpy as np
import pytest

from robotfilm.robot_story import (
    BT709_FFMPEG_FLAGS,
    BT709_VF,
    Film,
    check_film_continuity,
    draw_safe_area_overlay,
    verify_mp4_output,
)


def _make_minimal_film(tmp_path: Path, *, shots=None, beats_map=None, sky_overlay=None, svg_diagrams=False):
    ep = tmp_path / "ep"
    (ep / "robot2").mkdir(parents=True, exist_ok=True)
    shots = shots or [
        {"id": 1, "start": 0.0, "end": 2.5, "voice_end": 2.3, "quote": "", "subs": []},
        {"id": 2, "start": 2.5, "end": 5.0, "voice_end": 4.8, "quote": "", "subs": []},
    ]
    tl = {"shots": shots, "duration": float(shots[-1]["end"])}
    (ep / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")
    beats = types.SimpleNamespace(
        BEATS=beats_map or {
            1: {"walk": 1.0, "actions": [{"pose": "think", "duration": 1.2}]},
            2: {"walk": 1.0, "actions": [{"pose": "nod", "duration": 1.2}]},
        },
        PROPS=[],
        SOLID_PROPS=False,
        MACHINE=None,
        MANIM_AUTO=False,
        SVG_DIAGRAMS=svg_diagrams,
        STEADY_CAMERA=True,
    )
    film = Film(ep, tl, 1080, 1920, beats, "zh", svg_diagrams=svg_diagrams)
    if sky_overlay is not None:
        film.sky_overlay = sky_overlay
    return film


def test_manim_sky_stage_prevents_artifact_focus_hiding_robot(tmp_path):
    film = _make_minimal_film(tmp_path, sky_overlay={"video": tmp_path / "dummy.mov", "x": 40, "y": 385})
    # Simulate Visual Director misclassifying shot 2 as artifact_focus
    film.director_dispatch[2] = {
        "strategy": "object_state",
        "visibility": {"robot": False, "legacy_fx": False, "story_state": False, "background_decoration": False},
    }
    assert film._is_artifact_focus(2) is False

    # Legacy mode (no sky_overlay) still honors artifact_focus
    film.sky_overlay = None
    assert film._is_artifact_focus(2) is True

    # Explicit opt-in override still works even with sky_overlay
    film.sky_overlay = {"video": tmp_path / "dummy.mov", "x": 40, "y": 385}
    film.ep.ALLOW_ARTIFACT_FOCUS_HIDE_ROBOT = True
    assert film._is_artifact_focus(2) is True


def test_check_film_continuity_passes_clean_episode(tmp_path):
    film = _make_minimal_film(tmp_path)
    result = check_film_continuity(film, sample_fps=10.0)
    assert result["ok"] is True
    assert result["errors"] == []
    assert result["samples_checked"] >= 50


def test_check_film_continuity_catches_bad_timeline_and_teleports(tmp_path):
    film = _make_minimal_film(tmp_path)
    film.shots[1]["start"] = 6.0  # start > end (5.0)
    res_bad_tl = check_film_continuity(film)
    assert res_bad_tl["ok"] is False
    assert any(e["code"] == "TIMELINE_NON_MONOTONIC" for e in res_bad_tl["errors"])

    # Simulate a sudden mid-film robot horizontal teleport
    clean = _make_minimal_film(tmp_path)
    orig_rx = clean.robot_x
    clean.robot_x = lambda t: (orig_rx(t) + 350.0) if t >= 2.5 else orig_rx(t)
    res_tp = check_film_continuity(clean)
    assert res_tp["ok"] is False
    assert any(e["code"] == "ROBOT_TELEPORT" for e in res_tp["errors"])

    # Simulate NaN coordinate
    clean2 = _make_minimal_film(tmp_path)
    clean2.robot_x = lambda t: math.nan if t >= 2.0 else orig_rx(t)
    res_nan = check_film_continuity(clean2)
    assert res_nan["ok"] is False
    assert any(e["code"] == "CONTINUITY_NAN" for e in res_nan["errors"])


def test_bt709_encode_and_verify_mp4_output(tmp_path):
    out = tmp_path / "bt709_test.mp4"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=0x101830:s=1080x1920:r=30:d=1",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=1",
            "-vf", BT709_VF,
            "-c:v", "libx264", "-profile:v", "high", "-preset", "ultrafast",
            "-crf", "23", "-pix_fmt", "yuv420p", *BT709_FFMPEG_FLAGS,
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            str(out),
        ],
        check=True,
    )
    meta = verify_mp4_output(out, expected_frames=30, expected_size=(1080, 1920), require_audio=True, require_bt709=True)
    assert meta["frames"] == 30
    assert (meta["width"], meta["height"]) == (1080, 1920)
    assert meta["color_space"] == "bt709"
    assert meta["has_audio"] is True

    # Frame-count mismatch must raise loudly
    with pytest.raises(RuntimeError, match="frame-count mismatch"):
        verify_mp4_output(out, expected_frames=90, expected_size=(1080, 1920))

    # Resolution mismatch must raise loudly
    with pytest.raises(RuntimeError, match="resolution mismatch"):
        verify_mp4_output(out, expected_frames=30, expected_size=(1920, 1080))


def test_draw_safe_area_overlay_marks_universal_safe_box():
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 1920)
    cr = cairo.Context(surf)
    draw_safe_area_overlay(cr, 1080, 1920)
    surf.flush()
    arr = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape((1920, 1080, 4))
    # Top occlusion band should be tinted; center of safe box stays transparent
    assert arr[100, 540, 3] > 0
    assert arr[700, 540, 3] == 0
