"""Unit tests for Vagent's Three.js 3D talking actor pipeline (speech_driver & three_actor)."""
from __future__ import annotations

import math
import types
import wave
from pathlib import Path

import cairo
import numpy as np
import pytest

from robotfilm.speech_driver import ARCHETYPES, build_speech_plan, extract_acoustic_frames
from robotfilm.three_actor import ENGINE_DIR, Three3DActor, compute_cache_key, engine_fingerprint


def _write_test_wav(path: Path, duration: float = 4.0, sr: int = 24000) -> Path:
    t = np.linspace(0.0, duration, int(duration * sr), endpoint=False, dtype=np.float32)
    # Two clear spoken bursts (0.5..1.6s and 2.3..3.5s) separated by silence
    env = ((t >= 0.5) & (t <= 1.6)).astype(np.float32) * 0.65 + ((t >= 2.3) & (t <= 3.5)).astype(np.float32) * 0.85
    sig = env * (0.6 * np.sin(2 * math.pi * 260 * t) + 0.3 * np.sin(2 * math.pi * 1200 * t) + 0.1 * np.sin(2 * math.pi * 3200 * t))
    pcm = np.clip(sig * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


def test_extract_acoustic_frames_detects_speech_and_silence(tmp_path: Path) -> None:
    wav_path = _write_test_wav(tmp_path / "voice.wav", duration=4.0)
    frames, peaks = extract_acoustic_frames(wav_path, duration=4.0, fps=30)

    assert len(frames) == 120
    # Silence at start (0.1s) vs active burst (1.0s) vs pause (1.95s)
    assert frames[3]["mouth"] < 0.12
    assert frames[30]["mouth"] > 0.45
    assert frames[30]["speaking"] > 0.70
    assert frames[58]["mouth"] < 0.15
    assert len(frames[30]["bands"]) == 7
    assert len(peaks) >= 1


def test_build_speech_plan_maps_six_archetypes_deterministically(tmp_path: Path) -> None:
    wav_path = _write_test_wav(tmp_path / "voice.wav", duration=24.0)
    tl = {
        "duration": 24.0,
        "shots": [
            {"id": 1, "start": 0.0, "end": 4.0, "text": "Hook intro"},
            {"id": 2, "start": 4.0, "end": 8.0, "text": "Why does it fail?"},
            {"id": 3, "start": 8.0, "end": 12.0, "text": "First, understand the logic."},
            {"id": 4, "start": 12.0, "end": 16.0, "text": "Look at the diagram above."},
            {"id": 5, "start": 16.0, "end": 20.0, "text": "Deep core belief."},
            {"id": 6, "start": 20.0, "end": 24.0, "text": "Final takeaway."},
        ],
    }
    beats = types.SimpleNamespace(
        BEATS=[
            {"pose": "stand", "mood": "calm"},
            {"pose": "shrug", "mood": "tension"},
            {"pose": "explain", "mood": "calm"},
            {"pose": "look_up", "mood": "calm"},
            {"pose": "heart", "mood": "warm"},
            {"pose": "wave", "mood": "warm"},
        ]
    )

    plan_a = build_speech_plan(wav_path, tl, beats, fps=30, has_sky_overlay=True)
    plan_b = build_speech_plan(wav_path, tl, beats, fps=30, has_sky_overlay=True)
    assert plan_a == plan_b  # 100% deterministic

    mapped = [s["archetype"] for s in plan_a["shots"]]
    assert mapped == [
        "hook_direct",
        "empathy_shrug",
        "enumerate_123",
        "present_sky",
        "chest_sincere",
        "confident_closer",
    ]
    assert set(mapped) == set(ARCHETYPES)
    assert plan_a["shots"][3]["gaze"] == "sky_checkin"
    assert plan_a["default_framing"] == "stage"
    assert plan_a["walk_in_enabled"] is True
    assert plan_a["pace_enabled"] is True
    assert len(plan_a["walk_segments"]) >= 2

    # Every walk segment must be a calm human stroll (avg <= 0.90 m/s, never running!) with integer steps
    for seg in plan_a["walk_segments"]:
        dist = abs(seg["x1"] - seg["x0"])
        dur = seg["t1"] - seg["t0"]
        assert seg["steps"] in (2, 3, 4)
        assert dist / dur <= 0.90, f"walk segment too fast: {dist/dur:.2f} m/s"

    # Camera stays anchored at x=0 during walk-in, then smoothly tracks robot_world_x
    track = plan_a["stage_track"]
    assert len(track) == plan_a["n_frames"]
    assert track[0]["rx"] < -1.2 and abs(track[0]["cx"]) < 1e-4
    # Last frame is calmly planted (walk == 0)
    assert track[-1]["walk"] == 0.0
    assert len(plan_a["blinks"]) >= 3


def test_three3d_actor_draws_rgba_frame_and_cache_key_stable(tmp_path: Path) -> None:
    # Create a tiny valid RGBA PNG frame
    src = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 64)
    sc = cairo.Context(src)
    sc.set_source_rgba(0.2, 0.8, 1.0, 0.9)
    sc.rectangle(16, 16, 32, 32)
    sc.fill()
    frame_path = tmp_path / "frame_00015.png"
    src.write_to_png(str(frame_path))

    actor = Three3DActor(tmp_path, fps=30, width=64, height=64)
    dst = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 64)
    dc = cairo.Context(dst)
    assert actor.draw(dc, 0.5) is True

    buf = np.frombuffer(dst.get_data(), dtype=np.uint8).reshape((64, 64, 4))
    assert buf[32, 32, 3] > 200  # alpha painted
    assert buf[4, 4, 3] == 0     # outside remains transparent

    # Cache key stability & engine fingerprint check
    assert (ENGINE_DIR / "render_actor.mjs").is_file()
    assert (ENGINE_DIR / "glb_loader.js").is_file()
    fp = engine_fingerprint()
    assert len(fp) == 16
    k1 = compute_cache_key({"fps": 30, "duration": 2.0}, 1080, 1920, 30)
    k2 = compute_cache_key({"duration": 2.0, "fps": 30}, 1080, 1920, 30)
    assert k1 == k2


def test_p5_auto_medium_push_in_and_glb_model_wiring(tmp_path: Path) -> None:
    wav_path = _write_test_wav(tmp_path / "voice.wav", duration=20.0)
    glb_path = tmp_path / "custom_robot.glb"
    glb_path.write_bytes(b"glTF-dummy-bytes")
    tl = {
        "duration": 20.0,
        "shots": [
            {"id": 1, "start": 0.0, "end": 4.0, "text": "Opening hook"},
            {"id": 2, "start": 4.0, "end": 8.0, "text": "Walk and explain"},
            {"id": 3, "start": 8.0, "end": 12.0, "text": "Deep core belief", "quote": "Core belief"},
            {"id": 4, "start": 12.0, "end": 16.0, "text": "Second example"},
            {"id": 5, "start": 16.0, "end": 20.0, "text": "Final takeaway", "quote": "Takeaway"},
        ],
    }
    beats_on = types.SimpleNamespace(
        BEATS={i: {"pose": "explain", "mood": "calm"} for i in range(1, 6)},
        THREE3D_CLOSEUPS=True,
        THREE3D_GLB_MODEL="custom_robot.glb",
    )
    plan_on = build_speech_plan(wav_path, tl, beats_on, fps=30, has_sky_overlay=True, episode_folder=tmp_path)
    assert plan_on["shots"][-1]["framing"] == "medium"
    assert plan_on["shots"][2]["framing"] == "medium"
    assert plan_on["glb_model"] == str(glb_path.resolve())
    # Verify GLB content changes invalidate cache key
    k_before = compute_cache_key(plan_on, 1080, 1920, 30)
    glb_path.write_bytes(b"glTF-updated-bytes-v2")
    k_after = compute_cache_key(plan_on, 1080, 1920, 30)
    assert k_before != k_after

    # Opting out of auto closeups keeps every shot in stage framing
    beats_off = types.SimpleNamespace(
        BEATS={i: {"pose": "explain", "mood": "calm"} for i in range(1, 6)},
        THREE3D_CLOSEUPS=False,
    )
    plan_off = build_speech_plan(wav_path, tl, beats_off, fps=30, has_sky_overlay=True)
    assert all(s["framing"] == "stage" for s in plan_off["shots"])
