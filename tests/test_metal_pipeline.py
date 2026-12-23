"""Offline integration tests. Replace only the GPU worker, with real JPEG and FFmpeg I/O."""
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import numpy as np
from PIL import Image
import pytest
import soundfile

from vagent import cli, delivery
from vagent.animation import series, series_render, series_review, series_space
from vagent.animation.metal import driver, pipeline, project
from vagent.animation.v2.cache import save
from vagent.qa import video_review
from vagent.qa.review_evidence import VideoReviewError


def board():
    return dict(format="vagent.metal/1", title="Northern Lights", width=192, height=320, fps=24,
                shots=[dict(id="rise", frames=4, objects=[dict(kind="sphere")]),
                       dict(id="turn", frames=8, objects=[dict(kind="glass")])])


def mix(path, frequency=300):
    t = np.arange(24000) / 48000
    wave = .12 * np.sin(2 * np.pi * frequency * t)
    soundfile.write(path, np.stack([wave, wave], axis=1), 48000)


@pytest.fixture
def film(tmp_path, monkeypatch):
    if not all(shutil.which(command) for command in ("ffmpeg", "ffprobe")):
        pytest.skip("FFmpeg required")
    root = tmp_path / "Animation-Studio" / "test"
    config = tmp_path / "take.json"
    save(config, board())
    track = tmp_path / "mix.wav"
    mix(track)
    monkeypatch.setenv("VAGENT_EVOLUTION", "off")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "off")
    monkeypatch.setattr(cli, "load_env_file", Mock(side_effect=AssertionError("must stay local")))
    assert cli.main(["animation", "scaffold", str(config), "--out", str(root),
                     "--engine", "metal", "--mix", str(track)]) == 0
    calls = []
    monkeypatch.setattr(driver, "_compile", lambda binary: None)

    def render(binary, data, folder, pending, commit):
        payload = [json.loads(line) for line in data.read_text().splitlines()]
        assert [r["frame"] for r in payload] == list(pending)
        calls.append(list(pending))
        for row in payload:
            n = row["frame"]
            image = Image.new("RGB", (row["width"], row["height"]), (120, n * 15, 30))
            image.save(folder / f"{n:06}.jpg")
            commit(n)

    monkeypatch.setattr(driver, "_run", render)
    return root, calls


def test_example_is_editable_and_never_overwrites(tmp_path, monkeypatch):
    root = tmp_path / "sample"
    monkeypatch.setattr(cli, "load_env_file", Mock(side_effect=AssertionError("read .env")))
    args = ["animation", "scaffold", "--engine", "metal", "--out", str(root)]
    assert cli.main(args) == 0
    assert cli.main(["animation", "direction", str(root)]) == 0
    data = series.read(root / "animation.json")
    assert [s["id"] for s in data["shots"]] == ["drop", "orbit"]
    assert soundfile.info(root / "build/mix.wav").frames == 192000
    assert cli.main(args) == 1
    assert series.read(root / "animation.json") == data


def test_reject_engine_override_for_other_projects(tmp_path, monkeypatch):
    save(tmp_path / "animation.json", {"format": "vagent.wild/1"})
    monkeypatch.setattr(cli, "load_env_file", Mock(side_effect=AssertionError("unexpected env")))
    assert cli.main(["animation", "preview", str(tmp_path), "--engine", "metal"]) == 1
    assert not (tmp_path / "build").exists()


def test_missing_gpu_is_actionable(tmp_path, monkeypatch):
    monkeypatch.setattr(driver.sys, "platform", "linux")
    with pytest.raises(RuntimeError, match="macOS"):
        driver._compile(tmp_path / "test")


def test_real_cli_resume_and_repair(film, monkeypatch):
    root, calls = film
    run = driver._run

    def interrupted(binary, data, folder, pending, commit):
        data.write_text("\n".join(data.read_text().splitlines()[:3]))
        run(binary, data, folder, pending[:3], commit)
        raise RuntimeError("interrupted after three images")

    cmd = ["animation", "preview", str(root)]
    monkeypatch.setattr(driver, "_run", interrupted)
    assert cli.main(cmd) == 1
    assert not (root / "build/series/preview.mp4").exists()
    assert series_space.inspect_cache(root)["preview_frames"] == 3
    monkeypatch.setattr(driver, "_run", run)
    assert cli.main(cmd) == 0
    assert calls == [[0, 1, 2], list(range(3, 12))]
    assert cli.main(cmd) == 0
    assert len(calls) == 2
    assert cli.main(cmd + ["--rerender-shot", "turn"]) == 0
    assert calls[-1] == list(range(4, 12))
    assert cli.main(cmd + ["--rerender-shot", "absent"]) == 1
    cache = series_space.directory(root, "preview")
    (cache / "000002.jpg").write_bytes(b"broken")
    assert cli.main(cmd) == 0
    assert calls[-1] == [2]
    config = board()
    config["shots"][0]["objects"][0]["color"] = "#159aff"
    save(root / "animation.json", config)
    assert cli.main(cmd) == 0
    assert calls[-1] == [0, 1, 2, 3]
    assert cli.main(["animation", "direction", str(root), "--review", "光球转向"]) == 0
    assert cli.main(["video-review", str(root), "--stage", "preview", "--lang", "zh", "--template"]) == 0
    assert (root / "build/series/preview_audio_zh.mp4").is_file()


def test_preview_and_final_are_separate_and_fail_closed(film, monkeypatch):
    root, calls = film
    edit = board()
    with pytest.raises(ValueError, match="预演"):
        pipeline.produce(root, edit)
    preview = pipeline.produce(root, edit, preview=True)
    with pytest.raises(ValueError, match="静音"):
        pipeline.produce(root, edit)
    series_render.record_review(root, edit, "看见转向")
    with pytest.raises(VideoReviewError):
        pipeline.produce(root, edit)
    assert calls == [list(range(12))]
    denied = Mock(side_effect=VideoReviewError("changed audio"))
    monkeypatch.setattr(video_review, "ensure_video_review", denied)
    with pytest.raises(VideoReviewError, match="changed audio"):
        pipeline.produce(root, edit)
    binding = denied.call_args.kwargs["binding"]
    assert denied.call_args.kwargs["stage"] == "preview"
    assert binding["mix_sha256"] == pipeline.digest(root / "build/mix.wav")
    monkeypatch.setattr(video_review, "ensure_video_review", Mock(return_value=dict(status="passed", ok=True)))
    movie = pipeline.produce(root, edit)
    assert movie == root / "animation_zh.mp4"
    assert calls == [list(range(12)), list(range(12))]
    assert series_space.inspect_cache(root)["candidate_frames"] == 12
    for file, dimensions, audio in [(preview, (96, 160), 0), (movie, (192, 320), 1)]:
        streams = json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(file)]))["streams"]
        assert len(streams) == 1 + audio
        assert (streams[0]["width"], streams[0]["height"]) == dimensions
        assert (streams[0]["nb_frames"], streams[0]["avg_frame_rate"]) == ("12", "24/1")
    (root / "publish_notes.md").write_text("Northern Lights")
    monkeypatch.setattr(pipeline, "require_video_review", Mock(return_value={}))
    pipeline.verify_cut(root, movie)
    with pytest.raises(ValueError, match="审片"):
        delivery._select(root, None)
    mix(root / "build/mix.wav", 450)
    with pytest.raises(ValueError, match="变"):
        pipeline.verify_cut(root, movie)
    monkeypatch.setattr(video_review, "ensure_video_review", denied)
    with pytest.raises(VideoReviewError):
        pipeline.produce(root, edit)
    assert denied.call_args.kwargs["binding"]["mix_sha256"] != binding["mix_sha256"]
    edit["shots"][1]["objects"][0]["kind"] = "box"
    save(root / "animation.json", edit)
    with pytest.raises(ValueError, match="预演"):
        pipeline.produce(root, edit)
    assert len(calls) == 2


def test_edit_while_drawing_never_replaces_old_cut(film, monkeypatch):
    root, _ = film
    edit = board()
    preview = pipeline.produce(root, edit, preview=True)
    original = preview.read_bytes()
    run = driver._run

    def changed(*args):
        run(*args)
        save(root / "animation.json", dict(edit, title="Changed"))

    monkeypatch.setattr(driver, "_run", changed)
    with pytest.raises(ValueError, match="分镜"):
        pipeline.produce(root, edit, preview=True, force_shots=["turn"])
    assert preview.read_bytes() == original


def test_wrong_mix_or_unsafe_build(film, tmp_path):
    root, _ = film
    other = tmp_path / "new"
    wav = tmp_path / "short.wav"
    soundfile.write(wav, np.zeros((2400, 2)), 48000)
    with pytest.raises(ValueError, match="混音"):
        project.scaffold(other, mix=wav)
    assert not other.exists()
    (root / "build/series").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="符号链接"):
        pipeline.produce(root, board(), preview=True)


def test_public_renderer_and_studio_use_the_same_timeline(film, tmp_path):
    from vagent.animation import render
    root, calls = film
    render.produce(board(), root, preview=True)
    work = tmp_path / "interval"
    work.mkdir()
    raw = work / "source.mp4"
    pipeline.previs(root, work, raw, first=3, stop=6, width=96, height=160, fps=24)
    assert calls == [list(range(12)), [3, 4, 5]]
    probe = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(raw)]))
    assert len(probe["streams"]) == 1
    assert probe["streams"][0]["nb_frames"] == "3"
    assert series_space.inspect_cache(root)["preview_frames"] == 12
    assert not (root / "build/series/review.json").exists()


def test_missing_or_out_of_order_gpu_results_cannot_be_checkpointed(tmp_path, monkeypatch):
    from io import StringIO
    from unittest.mock import MagicMock

    worker = MagicMock()
    worker.__enter__.return_value = worker
    worker.stdout = StringIO("4\n6\n")
    monkeypatch.setattr(driver.subprocess, "Popen", lambda *args, **kw: worker)
    committed = []
    with pytest.raises(RuntimeError, match="帧号"):
        driver._run(tmp_path / "worker", tmp_path / "input", tmp_path, [4, 5], committed.append)
    assert committed == [4]
    worker.kill.assert_called_once()
    worker.stdout = StringIO("4\n")
    worker.wait.return_value = 0
    with pytest.raises(RuntimeError, match="中断"):
        driver._run(tmp_path / "worker", tmp_path / "input", tmp_path, [4, 5], committed.append)

