"""Local Cinema V3 packaging checks on small synthetic frames, never on the project library."""
from hashlib import sha256
import json
import shutil
import subprocess

import numpy as np
from PIL import Image
import pytest

from vagent.animation.cinema_v3 import delivery


@pytest.fixture
def film(tmp_path):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("Local FFmpeg and ffprobe required for integration tests")
    frames = tmp_path / "plates"
    frames.mkdir()
    cfg = {"duration": 8, "fps": 24, "seed": 40, "gait": {"steps": 13},
           "events": {"stop": 3.48, "splash": 4.55, "lens": 5.18, "peek": 6.45, "click": 7.55},
           "shots": [{"start": s} for s in (0, 3.1, 4.55, 6.45)]}
    for i in range(192):
        Image.new("RGB", (160, 90), (110, 80 + i // 6, 48)).save(frames / f"f{i:04d}.jpg")
    return tmp_path / "test screening", frames, cfg


def test_final_and_native_preview_are_separate(film):
    root, plates, cfg = film
    report = delivery.deliver(root, plates, cfg)
    movie = root / "animation_zh.mp4"
    assert report == json.loads((root / "review.json").read_text())
    assert report["frames"] == 192 and report["fps"] == 24
    assert report["duration"] == report["audio_duration"] == 8
    assert report["internal_render_resolution"] == "160x90"
    assert report["output_resolution"] == "1280x720"
    assert report["internal_animation_cadence_fps"] == 24
    assert report["decoded"] and not report["black_frames"]
    assert report["video_codec"] == "h264" and report["audio"] == "aac"
    assert report["audio_channels"] == 2 and report["sample_rate"] == 48000
    assert report["sound"]["samples"] == 384000 and report["sound"]["peak"] > .05
    assert report["sha256"] == sha256(movie.read_bytes()).hexdigest()
    assert report["embedded_cover"] and report["keyframes"][0] == 0
    cover = root / "build" / "cover.jpg"
    assert cover.read_bytes() == (root / "build" / "frame-0001.jpg").read_bytes()
    assert cover.read_bytes() == subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(movie), "-map", "0:v:1", "-c", "copy", "-f", "mjpeg", "-",
    ])
    with Image.open(cover) as im:
        assert im.size == (1280, 720)
    with Image.open(root / "shots.jpg") as sheet:
        assert sheet.width > sheet.height
    originals = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    cfg["grade"] = {"grain": 0}
    preview = delivery.deliver(root, plates, cfg, preview=True)
    assert preview["preview"] and preview["output_resolution"] == "160x90"
    assert preview == json.loads((root / "build" / "preview_review.json").read_text())
    for name in ("cover.jpg", "frame-0001.jpg", "mix.wav", "shots.jpg"):
        assert (root / "build" / f"preview_{name}").is_file()
    assert all(p.read_bytes() == data for p, data in originals.items())

    # The nearest output frame flashes, then decays smoothly through the shutter return.
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(root / "preview.mp4"),
                                   "-map", "0:V:0", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
    levels = np.frombuffer(raw, np.uint8).reshape((192, 90, 160)).mean(axis=(1, 2))
    mark = round(cfg["events"]["click"] * cfg["fps"])
    assert np.argmax(levels) == preview["flash_frame"] == mark
    assert levels[mark] > levels[mark+1] > levels[mark+3] > levels[mark-1]


@pytest.mark.parametrize("fault", ["missing", "black_at_flash", "resized", "failed_verification"])
def test_damaged_or_incomplete_batch_preserves_old_export(film, fault, monkeypatch):
    root, plates, cfg = film
    root.mkdir()
    out = root / "animation_zh.mp4"
    report = root / "review.json"
    out.write_bytes(b"previous film")
    report.write_text("previous report")
    # Compress the failure case to one second. The success case exercises all 192 frames.
    cfg["duration"] = 1
    cfg["events"] = {key: value / 8 for key, value in cfg["events"].items()}
    for shot in cfg["shots"]:
        shot["start"] /= 8
    shutter = round(cfg["events"]["click"] * cfg["fps"])
    path = plates / f"f{shutter:04d}.jpg"
    if fault == "missing":
        path.unlink()
    elif fault == "black_at_flash":
        Image.new("RGB", (160, 90)).save(path)
    elif fault == "resized":
        Image.new("RGB", (128, 72), "gray").save(path)
    else:
        def reject(*args):
            raise ValueError("Decoder found damage")
        monkeypatch.setattr(delivery, "_verify", reject)

    with pytest.raises((FileNotFoundError, ValueError)):
        delivery.deliver(root, plates, cfg)
    assert out.read_bytes() == b"previous film" and report.read_text() == "previous report"
    assert not list(root.rglob(".deliver-*"))
    assert not (root / "build" / "cover.jpg").exists()


def test_non_integral_frame_count_rejected_before_writes(tmp_path):
    with pytest.raises(ValueError, match="whole number"):
        delivery.deliver(tmp_path, tmp_path, {"duration": .73, "fps": 24})
    assert not list(tmp_path.iterdir())


def test_explicit_output_requires_native_resolution(film):
    root, plates, cfg = film
    cfg.update(width=1280,height=720)
    with pytest.raises(ValueError, match="native plates"):
        delivery.deliver(root, plates, cfg)
    cfg.update(width=160,height=90)
    assert delivery.deliver(root, plates, cfg)["output_resolution"] == "160x90"
