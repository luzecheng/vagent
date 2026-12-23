"""Offline reel and picture-clock regressions with actual encoded media."""
import hashlib
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from vagent.studio import cuts

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                                reason="requires FFmpeg")


def _movie(path, *, fps=24, hz=None, width=160, style="20+N"):
    args = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
            f"color=black:size={width}x90:r={fps}:d=4,geq=lum='{style}':cb=128:cr=128"]
    if hz:
        args += ["-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=48000:duration=4",
                 "-c:a", "aac"]
    subprocess.run([*args, "-c:v", "libx264", "-crf", "0", str(path)], check=True)
    return path


def _read(out, audio=False):
    args = (["-ac", "1", "-f", "f32le"] if audio
            else ["-vf", "extractplanes=y", "-f", "rawvideo"])
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", out["path"], *args, "-"])
    if audio:
        return np.frombuffer(raw, dtype=np.float32)
    images = np.frombuffer(raw, dtype=np.uint8).reshape(-1, out["height"], out["width"])
    assert len(images) == out["frames"]
    return images[:, 0, 0].astype(int)


@pytest.mark.parametrize("fps", [24, 30])
def test_frame_exact_cut_local_edit_and_cache_recovery(tmp_path, fps):
    movie = _movie(tmp_path / "原片.mp4", fps=fps)
    original = movie.read_bytes()
    cache = tmp_path / "build"
    board = dict(video=movie.name, fps=fps, shots=[
        dict(id="a", first=0, stop=23), dict(id="b", first=23, stop=57),
        dict(id="c", first=57, stop=4 * fps)])
    baseline = cuts.render(tmp_path, board, cache)
    assert baseline["rendered"] == 3 and not baseline["audio"]
    np.testing.assert_array_equal(_read(baseline), 20 + np.arange(4 * fps))
    board["shots"][1].update(frames=22, hold=5)
    changed = cuts.render(tmp_path, board, cache)
    assert (changed["reused"], changed["rendered"]) == (2, 1)
    assert changed["path"] != baseline["path"]
    np.testing.assert_array_equal(_read(changed),
                                  np.r_[20:43, 43:77:2, [75]*5, 77:20+fps*4])
    board["shots"][1]["text"] = "只改导演文字，无须重新编码"
    assert cuts.render(tmp_path, board, cache)["cached"]
    Path(changed["path"]).write_bytes(b"broken")
    repaired = cuts.render(tmp_path, board, cache)
    assert repaired["reused"] == 3 and not repaired["cached"]
    assert _read(repaired)[-1] == 19 + fps * 4
    for reel in cache.glob("shot-*.mov"):
        reel.write_bytes(b"broken")
    single = cuts.render(tmp_path, board, cache, shot_id="b")
    assert single["rendered"] == 1 and single["frames"] == 22
    assert _read(single)[-1] == 75
    assert movie.read_bytes() == original


def test_audio_replacement_freeze_and_mix_with_silent_clip(tmp_path):
    movie = _movie(tmp_path / "original.mp4", hz=440)
    clip = _movie(tmp_path / "alternate.mov", hz=875, fps=30, style="200")
    cache = tmp_path / "cache"
    first = dict(id="a", first=12, stop=36, frames=36, hold=12, clip=clip.name)
    board = dict(video=movie.name, fps=24, shots=[first, dict(id="b", first=66, stop=90)])
    for use_audio, frequency in ((False, 440), (True, 875)):
        first["clip_audio"] = use_audio
        out = cuts.render(tmp_path, board, cache)
        assert out["reused"] == int(use_audio)
        assert out["duration"] == 2.5 and out["audio"]
        np.testing.assert_array_equal(_read(out), np.r_[[200]*36, 86:110])
        samples = _read(out, audio=True)
        assert np.argmax(abs(np.fft.rfft(samples[:48000]))) == frequency
        assert np.max(abs(samples[49000:71000])) < .001
        assert np.argmax(abs(np.fft.rfft(samples[72000:120000]))) == 440
    board["video"] = _movie(tmp_path / "silent.mp4").name
    mixed = cuts.render(tmp_path, board, cache)
    assert mixed["audio"] and np.max(abs(_read(mixed, audio=True)[73000:119000])) < .001


def test_camera_variant_and_short_preview(tmp_path):
    movie = _movie(tmp_path / "wide.mp4", width=800, style="20+X/5")
    cache = tmp_path / "cache"
    shot = dict(id=3, first=0, stop=4, frames=1, zoom=2, pan_x=-1)
    board = dict(video=movie.name, fps=24, shots=[shot])
    left = cuts.render(tmp_path, board, cache, shot_id="3", preview=True)
    assert left["width"] == 640 and left["frames"] == 1
    shot["pan_x"] = 1
    right = cuts.render(tmp_path, board, cache, shot_id="3", preview=True)
    assert right["path"] != left["path"]
    assert _read(right)[0] > _read(left)[0] + 50
    full = cuts.render(tmp_path, board, cache)
    assert full["width"] == 800 and full["rendered"] == 1


def test_bad_or_untrusted_inputs_are_never_published(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    source = _movie(project / "video.mp4")
    cache = project / "build"
    (project / "bad.mp4").write_text("#EXTM3U\nhttps://example.invalid/movie.mp4")
    (project / "outside.mp4").symlink_to(tmp_path / "external.mp4")
    (tmp_path / "external.mp4").write_bytes(source.read_bytes())
    shot = dict(id="1", first=0, stop=24)
    board = dict(video="video.mp4", shots=[shot], fps=24)
    for path in ("outside.mp4", "../external.mp4", str(source), "bad.mp4", ".hidden"):
        with pytest.raises(ValueError):
            cuts.render(project, {**board, "video": path}, cache)
    for patch in ({"clip": "outside.mp4"}, {"clip_audio": True, "clip": "video.mp4"},
                  {"zoom": float("nan")}, {"hold": 24}, {"frames": True}, {"stop": 97},
                  {"pan_y": 2}, {"first": -1}, {"clip": []}, {"id": []}, {"clip": "video.mp4", "clip_digest": "stale"}):
        with pytest.raises(ValueError):
            cuts.render(project, {**board, "shots": [dict(shot, **patch)]}, cache)
    with pytest.raises(ValueError):
        cuts.render(project, {**board, "shots": [shot, shot]}, cache)
    with pytest.raises(ValueError):
        cuts.render(project, board, cache, shot_id="other")
    with pytest.raises(ValueError):
        cuts.render(project, {**board, "media": {"sha256": hashlib.sha256(b"old").hexdigest()}}, cache)
    assert not cache.exists()


def test_script_only_project_can_preview_one_clip_then_edit_without_a_master(tmp_path):
    root = tmp_path / "项目 ' 测试"
    root.mkdir()
    alt = _movie(root / "尝试.mp4", hz=660, fps=30)
    board = dict(fps=24, video="", shots=[
        dict(id="a", first=0, stop=48),
        dict(id="b", first=48, stop=72, clip=alt.name, clip_audio=True)])
    cache = root / "缓存"
    out = cuts.render(root, board, cache, shot_id="b", preview=True)
    assert out["rendered"] == 1 and out["audio"] and out["frames"] == 24
    with pytest.raises(ValueError, match="镜头 a"):
        cuts.render(root, board, cache)
    board["shots"][0]["clip"] = alt.name
    out = cuts.render(root, board, cache)
    assert out["frames"] == 72 and out["audio"]
    samples = _read(out, audio=True)
    assert np.max(abs(samples[:95000])) < .001
    assert np.argmax(abs(np.fft.rfft(samples[96000:144000]))) == 660


def test_low_disk_and_media_change_do_not_publish_bad_reels(tmp_path, monkeypatch):
    movie = _movie(tmp_path / "video.mp4")
    board = dict(video=movie.name, fps=24, shots=[dict(id=1, first=0, stop=18)])
    cache = tmp_path / "cache"
    with monkeypatch.context() as patch:
        patch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=45))
        with pytest.raises(ValueError, match="缓存空间不足"):
            cuts.render(tmp_path, board, cache)
    assert not list(cache.iterdir())
    real = cuts._reel

    def changed(*args):
        real(*args)
        movie.touch()

    monkeypatch.setattr(cuts, "_reel", changed)
    with pytest.raises(ValueError, match="素材正在变化"):
        cuts.render(tmp_path, board, cache)
    assert not list(cache.iterdir())
