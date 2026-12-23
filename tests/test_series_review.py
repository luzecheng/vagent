"""Local audiovisual preview approval must gate expensive series rendering."""

from hashlib import sha256
import json
import shutil
import subprocess
from unittest.mock import Mock

import numpy as np
import pytest
import soundfile as sf

from vagent.animation import series, series_render
from vagent.animation.v2.cache import save
from vagent.qa import motion_review, video_review
from vagent.qa.v2 import prop_preflight


def _hash(file):
    return sha256(file.read_bytes()).hexdigest()


def _mix(path, frequency=440, frames=48000):
    channel = np.sin(np.arange(frames) * 2 * np.pi * frequency / 48000) * 0.5
    sf.write(path, np.column_stack((channel, channel)), 48000)


@pytest.fixture
def episode(tmp_path, monkeypatch):
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        pytest.skip("requires FFmpeg")
    root = tmp_path / "第六集"
    root.mkdir()
    path = series.create(root, "wildheart", 6, title="河岸", adventure=True)
    save(root / "animation.json", dict(format="vagent.wild/1", lang="zh", episode=6, series="荒野之心"))
    board = series.read(path)
    board.update(premise="过河", duration=1)
    for i, shot in enumerate(board["shots"]):
        shot.update(start=i / 5, bridge="河水", text="过河", result="脚印")
    save(path, board)
    (root / "scene.blend").write_bytes(b"scene")
    build = root / "build/series"
    build.mkdir(parents=True)
    movie = build / "preview.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                    "testsrc2=s=640x360:r=30:d=1", "-c:v", "libx264", str(movie)], check=True)
    save(build / "preview.json", dict(version=series_render._version(root, board), movie=_hash(movie)))
    series_render.record_review(root, board, "雪角抬起前蹄，接着能看到脚印。")
    _mix(root / "build/mix.wav")
    monkeypatch.setattr(prop_preflight, "gate", lambda *a, **kw: None)
    monkeypatch.setattr(motion_review, "prepare", lambda *a: None)
    monkeypatch.setattr(series_render, "_engine", Mock())
    monkeypatch.setenv("VAGENT_EVOLUTION", "off")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "off")
    monkeypatch.delenv("VAGENT_VIDEO_REVIEW_ROUNDS", raising=False)
    monkeypatch.delenv("VAGENT_VIDEO_REVIEW_CLEAN_PASSES", raising=False)
    return root, board


def test_must_pass_before_blender_starts(episode, monkeypatch):
    root, board = episode
    series_render._engine.side_effect = AssertionError("Blender started without audiovisual approval")
    denied = Mock(side_effect=video_review.VideoReviewError("待复核"))
    monkeypatch.setattr(video_review, "ensure_video_review", denied)
    with pytest.raises(video_review.VideoReviewError, match="待复核"):
        series_render.produce(root, board)
    denied.assert_called_once()
    assert denied.call_args.kwargs["stage"] == "preview"
    assert denied.call_args.kwargs["provider"] == "off"
    assert denied.call_args.kwargs["binding"]["mix_sha256"] == _hash(root / "build/mix.wav")
    series_render._engine.assert_not_called()
    assert not (root / "build/series/candidate.mp4").exists()


def test_cached_cut_uses_current_video_and_mix(episode, monkeypatch):
    from vagent.animation import series_review

    root, board = episode
    silent = root / "build/series/preview.mp4"
    wav = root / "build/mix.wav"
    original = _hash(silent)
    mux = Mock(wraps=series_review._mux)
    monkeypatch.setattr(series_review, "_mux", mux)
    proxy, binding = series_review.prepare_preview_review(root, "zh")
    assert binding["preview_sha256"] == original
    assert binding["proxy_sha256"] == _hash(proxy)
    assert binding["mix_sha256"] == _hash(wav)
    assert json.loads(json.dumps(binding)) == binding
    assert series_review.prepare_preview_review(root, "zh") == (proxy, binding)
    mux.assert_called_once()

    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(proxy)
    ]))["streams"]
    assert [(row["codec_name"], row["codec_type"]) for row in streams] == [
        ("h264", "video"), ("aac", "audio")
    ]
    assert streams[0]["nb_frames"] == "30" and streams[0]["avg_frame_rate"] == "30/1"
    assert (streams[0]["width"], streams[0]["height"]) == (640, 360)
    assert streams[1]["sample_rate"] == "48000" and streams[1]["channels"] == 2
    assert abs(float(streams[1]["duration"]) - 1) < 1 / 30

    def video_bytes(path):
        return subprocess.check_output([
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
            "-map", "0:v:0", "-c:v", "copy", "-f", "h264", "-"
        ])

    assert video_bytes(silent) == video_bytes(proxy)
    proxy.write_bytes(b"replaced")
    assert series_review.prepare_preview_review(root, "zh") == (proxy, binding)
    assert mux.call_count == 2 and _hash(proxy) == binding["proxy_sha256"]

    _mix(wav, frequency=880)
    _, updated = series_review.prepare_preview_review(root, "zh")
    assert mux.call_count == 3
    assert updated["mix_sha256"] != binding["mix_sha256"]
    assert updated["proxy_sha256"] != binding["proxy_sha256"]
    assert updated["version"] == binding["version"]
    assert _hash(silent) == original


@pytest.mark.parametrize("bad", ["silent", "wrong-length", "nan", "source", "language", "symlink"])
def test_invalid_material_never_reaches_review(episode, bad):
    from vagent.animation import series_review

    root, board = episode
    wav = root / "build/mix.wav"
    if bad == "silent":
        _mix(wav, frequency=0)
    if bad == "wrong-length":
        _mix(wav, frames=47999)
    if bad == "nan":
        sf.write(wav, np.full((48000, 2), np.nan), 48000, subtype="FLOAT")
    if bad == "source":
        (root / "scene.blend").write_bytes(b"changed")
    if bad == "symlink":
        wav.symlink_to(wav.rename(root / "moved.wav"))
    with pytest.raises(ValueError):
        series_review.prepare_preview_review(root, "en" if bad == "language" else "zh")
    assert not (root / "build/series/preview_audio_zh.mp4").exists()


@pytest.mark.parametrize("when", ["review", "render", "compose"])
def test_midflight_mix_edit_preserves_candidate(episode, monkeypatch, when):
    root, board = episode
    monkeypatch.setattr(series_render, "_compose", Mock())
    candidate = root / "build/series/candidate.mp4"
    candidate.write_bytes(b"previous")
    previous = _hash(candidate)

    def edit_mix(*args, **kwargs):
        _mix(root / "build/mix.wav", 880)
        return dict(ok=True, status="passed")

    approval = Mock(return_value=dict(ok=True, status="passed"))
    monkeypatch.setattr(video_review, "ensure_video_review", approval)
    stages = {"review": approval, "render": series_render._engine, "compose": series_render._compose}
    stages[when].side_effect = edit_mix
    with pytest.raises(ValueError, match="重新预审"):
        series_render.produce(root, board)
    if when == "review":
        series_render._engine.assert_not_called()
    if when != "compose":
        series_render._compose.assert_not_called()
    assert _hash(candidate) == previous


def test_curly_script_requirement_survives_preview_review(tmp_path):
    from vagent.animation import series_review

    spec = series.create(tmp_path, "curly", 6, title="照片")
    board = series.read(spec)
    board.update(duration=1, premise="照片掉进了水里。")
    for i, shot in enumerate(board["shots"]):
        shot.update(start=i / 5, bridge="河水", text="过河", result="脚印")
    save(spec, board)
    (tmp_path / "scene.blend").write_bytes(b"scene")
    build = tmp_path / "build/series"
    build.mkdir(parents=True)
    movie = build / "preview.mp4"
    movie.write_bytes(b"silent")
    save(build / "preview.json", dict(version=series_render._version(tmp_path, board), movie=_hash(movie)))
    series_render.record_review(tmp_path, board, "照片掉进水里，镜头中出现涟漪。")
    with pytest.raises(ValueError, match="整集剧本待审"):
        series_review.prepare_preview_review(tmp_path, "zh")


def test_only_matching_local_approval_unlocks_render(episode, monkeypatch, capsys):
    from PIL import Image
    from vagent import cli

    root, board = episode
    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    monkeypatch.setattr(video_review, "resolve_video_review_adapter",
                        lambda **kwargs: pytest.fail("local review contacted a provider"))
    args = ["video-review", str(root), "--stage", "preview"]
    assert cli.main([*args, "--template"]) == 0
    template = json.loads(capsys.readouterr().out)
    assert template["stage"] == "preview"
    assert template["binding"]["mix_sha256"] == _hash(root / "build/mix.wav")
    assert template["movie_sha256"] == _hash(root / "build/series/preview_audio_zh.mp4")
    with pytest.raises(video_review.VideoReviewError):
        series_render.produce(root, board)
    series_render._engine.assert_not_called()
    submitted = root / "submission.json"
    observations = [
        (0.2, "彩色方块从左向右移动", "开场可以听见连续单音"),
        (0.8, "底边颜色随画面移动变化", "尾端音高保持不变直到结束"),
    ]
    for row, (at, picture, sound) in zip(template["rounds"], observations, strict=True):
        row.update(reviewer="fixture", timestamp_s=at, picture=picture, sound=sound,
                   verdict="pass", audio_sync_ok=True, motion_smooth_ok=True)
    save(submitted, template)
    assert cli.main([*args, "--submit", str(submitted)]) == 0
    assert not (root / "build/video_review_zh.json").exists()

    def render_plates(log, worker, args, **kwargs):
        for index in range(30):
            Image.new("RGB", (1280, 720), (index, 80, 100)).save(args[0].parent / f"{index:06}.jpg")

    series_render._engine.side_effect = render_plates
    candidate = series_render.produce(root, board)
    assert candidate == root / "build/series/candidate.mp4" and candidate.is_file()
    assert not (root / "animation_zh.mp4").exists()
    assert not (root / "build/video_review_zh.json").exists()
    series_render._engine.assert_called_once()
    _mix(root / "build/mix.wav", frequency=880)
    with pytest.raises(video_review.VideoReviewError):
        series_render.produce(root, board)
    assert cli.main([*args, "--submit", str(submitted)]) == 1
    series_render._engine.assert_called_once()
