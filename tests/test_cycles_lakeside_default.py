"""Regression tests for explicit 100% Blender Cycles lakeside cinema pipeline (`ACTOR = 'cycles_lakeside'`)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from robotfilm.blender_cycles_episode import (
    build_semantic_gesture_timeline,
    classify_semantic_gesture,
    detect_black_water_frames,
    prepare_cycles_lakeside_stage,
)
from robotfilm.fast_compose import build_fast3d_ffmpeg_cmd
from vagent.episode.director import generate_manim_sky_script
from vagent.episode.scaffold import scaffold_episode


def test_explicit_cycles_lakeside_episode_passes_strict_check(tmp_path: Path):
    script = (
        "未来玩游戏，你可能不再需要下载一个已经设计好的世界。\n\n"
        "你只需要告诉人工智能，它就能生成一个持续交互的世界。\n\n"
        "从生成一张图片，到生成一个能够持续运行的世界，这是一次重要跃迁。\n"
    )
    ep_dir = tmp_path / "cycles_default_ep"
    res = scaffold_episode(script, ep_dir, actor="cycles_lakeside")
    assert res["check_ok"] is True
    assert res["check_errors"] == 0

    beats_txt = (ep_dir / "robot2/beats.py").read_text(encoding="utf-8")
    assert 'ACTOR = "cycles_lakeside"' in beats_txt
    assert "CYCLES_LAKESIDE = {" in beats_txt
    assert "MANIM_SKY_FRAMELESS = True" in beats_txt
    assert "SUBTITLE_Y = 0.818" in beats_txt


def test_director_frameless_manim_script_starts_after_hook_with_zero_gray_panel(tmp_path: Path):
    tl = {
        "duration": 42.0,
        "shots": [
            {"id": 1, "start": 0.0, "end": 10.0, "narration": "测试第一句。"},
            {"id": 2, "start": 10.0, "end": 26.0, "narration": "测试第二句。"},
            {"id": 3, "start": 26.0, "end": 42.0, "narration": "测试第三句收尾金句。"},
        ],
    }
    res = generate_manim_sky_script(tmp_path, tl, lang="zh", title="测试标题", frameless=True)
    src = Path(res["path"]).read_text(encoding="utf-8")
    assert 'style="frameless"' in src
    assert "at=5.95" in src


def test_fast3d_ffmpeg_cmd_supports_opening_headline_overlay(tmp_path: Path):
    stage = tmp_path / "stage.mp4"
    audio = tmp_path / "audio.wav"
    hl = tmp_path / "headline.mov"
    out = tmp_path / "out.mp4"
    for p in (stage, audio, hl):
        p.write_bytes(b"0" * 16)

    cmd, _codec = build_fast3d_ffmpeg_cmd(
        stage_mp4=stage,
        audio_wav=audio,
        out_mp4=out,
        width=1080,
        height=1920,
        fps=30,
        expected_frames=300,
        duration=10.0,
        opening_headline_overlay={"path": str(hl), "duration": 4.55},
        use_videotoolbox=False,
    )
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "overlay=0:0:enable='between(t,0,4.550)'" in fc


def test_prepare_cycles_lakeside_stage_cache_hit_skips_blender(tmp_path: Path):
    voice = tmp_path / "voice.wav"
    voice.write_bytes(b"RIFFdemo_voice_bytes")
    tl = {"duration": 20.0, "shots": [{"id": 1, "start": 0.0, "end": 20.0}], "cover": {"title": "Test"}}
    beats = SimpleNamespace(CYCLES_LAKESIDE={"opening_headline": False})

    gesture_cues = build_semantic_gesture_timeline(tl, clip_start=0.0, hook_duration=4.5, total_duration=20.0)
    gesture_sha = hashlib.sha256(
        json.dumps(gesture_cues, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    voice_sha = hashlib.sha256(voice.read_bytes()).hexdigest()[:16]
    cache_key = hashlib.sha256(
        json.dumps(
            {
                "v": 4,
                "voice_sha": voice_sha,
                "gesture_sha": gesture_sha,
                "clip_start": 0.0,
                "total_dur": 20.0,
                "out": [1080, 1920, 30],
                "render": [540, 960, 16, 8],
                "hook": [4.5, 5, "zen_ink_pavilion"],
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:14]
    cdir = tmp_path / "robot2/cycles_stage_cache_zh"
    cdir.mkdir(parents=True)
    mp4 = cdir / f"cycles_{cache_key}.mp4"
    sfx = cdir / f"cycles_{cache_key}.sfx.wav"
    mp4.write_bytes(b"0" * 300_000)
    sfx.write_bytes(b"RIFFsfx")

    res = prepare_cycles_lakeside_stage(tmp_path, tl, beats, "zh", 1080, 1920, voice, fps=30, clip_start=0.0, duration=20.0)
    assert res["mp4"] == mp4
    assert res["sfx_wav"] == sfx
    assert res["hook_duration"] == 4.5


def test_classify_semantic_gesture_zh_and_en_acting_cues():
    assert classify_semantic_gesture("给我创造一座未来城市") == "sky_point_right"
    assert classify_semantic_gesture("我想驾驶飞行汽车，在城市上空自由探索") == "sky_sweep_arc"
    assert classify_semantic_gesture("人工智能就可能生成一个能够与之互动的世界") == "open_world_palms"
    assert classify_semantic_gesture("当你转过身再回头") == "look_back_check"
    assert classify_semantic_gesture("当你推动一个物体") == "push_physics"
    assert classify_semantic_gesture("过去的人工智能生成文字") == "count_sequence"
    assert classify_semantic_gesture("从生成一张图片") == "compare_left_right"
    assert classify_semantic_gesture("这里真正困难的") == "think_ponder"
    assert classify_semantic_gesture("这是一次重要跃迁") == "heart_sincere"
    assert classify_semantic_gesture("你只需要告诉人工智能") == "conversational_left"
    # English parity
    assert classify_semantic_gesture("Create a future city in the sky") == "sky_point_right"
    assert classify_semantic_gesture("An interactive world model") == "open_world_palms"
    assert classify_semantic_gesture("When you turn around and look back") == "look_back_check"
    assert classify_semantic_gesture("Push an object with real physics") == "push_physics"


def test_build_semantic_gesture_timeline_merges_arcs_and_steps_sequences():
    tl = {
        "duration": 40.0,
        "shots": [
            {
                "id": 1,
                "start": 0.0,
                "end": 18.0,
                "subs": [
                    {"start": 0.5, "end": 4.0, "text": "开场钩子跳过"},
                    {"start": 6.0, "end": 8.5, "text": "给我创造一座未来城市"},
                    {"start": 8.6, "end": 11.0, "text": "人工智能生成一个能够与之互动的世界"},
                    {"start": 11.1, "end": 13.0, "text": "过去的人工智能生成文字"},
                    {"start": 13.1, "end": 15.0, "text": "后来能够生成图片"},
                    {"start": 15.1, "end": 17.5, "text": "再后来能够生成视频"},
                ],
            },
            {
                "id": 2,
                "start": 18.0,
                "end": 36.0,
                "subs": [
                    {"start": 18.0, "end": 21.0, "text": "当你转过身再回头"},
                    {"start": 21.1, "end": 24.0, "text": "刚才那栋建筑依然存在"},
                    {"start": 24.1, "end": 27.0, "text": "当你推动一个物体"},
                    {"start": 27.1, "end": 30.0, "text": "它会按照合理的物理规律运动"},
                ],
            },
        ],
    }
    cues = build_semantic_gesture_timeline(tl, clip_start=0.0, hook_duration=4.5, total_duration=40.0)
    gestures = [c["gesture"] for c in cues]
    assert gestures == [
        "sky_point_right",
        "open_world_palms",
        "count_sequence",
        "count_sequence",
        "count_sequence",
        "look_back_check",
        "push_physics",
    ]
    # Sequence steps increment 0 -> 1 -> 2 across Text -> Image -> Video
    assert [c["step"] for c in cues[2:5]] == [0, 1, 2]
    # Two-line paired physical arcs merged cleanly into single continuous spans
    assert cues[5]["start"] == 18.0 and cues[5]["end"] == 24.0
    assert cues[6]["start"] == 24.1 and cues[6]["end"] == 30.0


def test_detect_black_water_frames_and_persistent_data_disabled(tmp_path: Path):
    from PIL import Image

    # Healthy bright lake frame vs corrupted pitch-black water frame
    ok_img = Image.new("RGB", (540, 960), (165, 175, 190))
    ok_img.save(tmp_path / "frame_00000.jpg")
    bad_img = Image.new("RGB", (540, 960), (165, 175, 190))
    # Black out the right lake-reflection band (matching Blender 5.3 persistent_data water glitch)
    for y in range(int(960 * 0.50), 960):
        for x in range(int(540 * 0.50), 540):
            bad_img.putpixel((x, y), (0, 0, 0))
    bad_img.save(tmp_path / "frame_00001.jpg")

    bad = detect_black_water_frames(tmp_path, [0, 1], min_luma=22.0)
    assert len(bad) == 1
    assert bad[0][0] == 1
    assert bad[0][1] < 5.0

    # Guard against re-introducing Blender 5.x persistent_data=True shader-cache corruption
    src = Path("robotfilm/blender_cycles_episode.py").read_text(encoding="utf-8")
    assert "use_persistent = False" in src
    assert "use_persistent = True" not in src


def test_cover_artwork_handles_static_and_animated_titles(tmp_path, monkeypatch):
    from robotfilm import fast_compose

    commands = []
    monkeypatch.setattr(fast_compose.subprocess, "run", lambda cmd, check: commands.append(cmd))
    stage = tmp_path / "stage.mp4"
    title = tmp_path / "title.mov"
    title.touch()
    cover = tmp_path / "cover.png"
    fast_compose.extract_cover_artwork(stage, None, cover)
    fast_compose.extract_cover_artwork(stage, {"path": title}, cover)
    fast_compose.extract_cover_artwork(stage, {"path": title, "artwork_time": 1.25}, cover)
    plain, still, animated = commands
    assert plain.count("-i") == 1
    assert still.count("-i") == 2 and "-ss" not in still
    offset = animated.index("-ss")
    assert animated[offset:offset+4] == ["-ss", "1.25", "-i", str(title)]


def test_cycles_lakeside_manim_sky_overlay_defaults_clear_top_ui(tmp_path: Path):
    from robotfilm.manim_selector import prepare_sky_overlay

    mov = tmp_path / "sky.mov"
    mov.write_bytes(b"0" * 16)
    beats = SimpleNamespace(
        ACTOR="cycles_lakeside",
        MANIM_SKY_OVERLAY={"zh": {"video": str(mov)}},
    )
    ov = prepare_sky_overlay(tmp_path, beats, "zh", fps=20)
    assert ov is not None
    assert ov["y"] == 265.0
    assert ov["height"] == 560.0

    director_src = Path("src/vagent/episode/director.py").read_text(encoding="utf-8")
    assert "sky_y = 265 if is_cycles else 385" in director_src
    assert "sky_h = 560 if is_cycles else 600" in director_src
