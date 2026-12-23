"""Small actual decodes for per-shot screening. No network or project writes."""

import copy
import hashlib
import json
import shutil
import subprocess

import pytest

from vagent.studio import screening

ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="requires FFmpeg"
)


def board(*frames, fps=24):
    # The source first/stop and the current cut can differ after editorial retiming.
    return dict(
        fps=fps,
        shots=[dict(id=f"s{i}", first=900, stop=1100, frames=n) for i, n in enumerate(frames, 1)],
    )


def encode(path, video, audio=None, *, options=()):
    command = ["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", video]
    if audio:
        command.extend(["-f", "lavfi", "-i", audio, "-c:a", "aac"])
    subprocess.run(
        [
            *command,
            *options,
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-crf",
            "0",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    return path


@ffmpeg
def test_real_full_cut_clock_and_motion(tmp_path):
    path = encode(
        tmp_path / "电影 样本.mp4",
        "testsrc2=s=160x90:r=24:d=1[a];color=black:s=160x90:r=24:d=1[b];"
        "color=white:s=160x90:r=24:d=1[c];[a][b][c]concat=n=3:v=1:a=0",
        "sine=frequency=440:sample_rate=48000:d=3",
        options=["-r", "24"],
    )
    original = hashlib.sha256(path.read_bytes()).hexdigest()
    plan = board(24, 24, 24)
    before = copy.deepcopy(plan)
    report = screening.inspect(path, plan)
    json.dumps(report, allow_nan=False)
    assert original == report["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert plan == before and report["frames"] == 72 and report["fps"] == 24
    assert report["duration"] == pytest.approx(3, abs=0.001)
    assert report["audio"]["present"] and report["audio"]["peak"] > 0.08
    assert report["audio"]["duration"] == pytest.approx(3, abs=0.025)
    moving, dark, still = report["shots"]
    assert moving["audio_rms"] > 0.05 and moving["motion_peak"] > moving["motion_mean"] > 0
    assert 0 < moving["peak_frame"] < 24
    assert dark["black_frames"] == 24 and dark["frozen_frames"] == 0
    assert still["motion_mean"] < 0.01 and still["peak_frame"] is None
    assert [(i["code"], i["shot"], i["first"], i["stop"], i["level"]) for i in report["issues"]] == [
        ("black_frame", "s2", 24, 48, "warning"),
        ("frozen_frames", "s3", 49, 72, "warning"),
    ]

    plan["shots"][1]["allow_black"] = True
    plan["shots"][2]["hold"] = 17
    assert screening.inspect(path, plan)["issues"] == []


@ffmpeg
def test_silent_animatic_and_missing_track(tmp_path):
    path = encode(tmp_path / "silent.mp4", "testsrc2=s=120x90:r=30:d=1")
    plan = board(30, fps=30)
    report = screening.inspect(path, plan)
    assert report["audio"]["present"] is False and report["shots"][0]["audio_rms"] is None
    assert not report["issues"]
    plan["audio"] = True
    assert [i["code"] for i in screening.inspect(path, plan)["issues"]] == ["missing_audio"]


@ffmpeg
def test_silence_and_wrong_length_audio(tmp_path):
    path = encode(
        tmp_path / "mute.mp4", "testsrc2=s=160x90:r=24:d=1", "anullsrc=r=48000:cl=stereo:d=0.5"
    )
    result = screening.inspect(path, board(12, 12))
    assert result["audio"]["peak"] == 0.0
    assert {i["code"]: i["level"] for i in result["issues"]} == {
        "av_duration": "error",
        "silent_track": "warning",
    }
    json.dumps(result, allow_nan=False)


@ffmpeg
def test_audio_offset_and_stereo_phase(tmp_path):
    path = encode(
        tmp_path / "stereo.mp4",
        "testsrc2=s=160x90:r=24:d=1",
        "aevalsrc=0.15*sin(440*2*PI*t)|-0.15*sin(440*2*PI*t):d=0.75:s=48000",
        options=["-af", "asetpts=PTS+0.25/TB"],
    )
    report = screening.inspect(path, board(24))
    assert report["audio"]["channels"] == 2
    assert report["audio"]["offset"] > 0.2 and report["shots"][0]["audio_rms"] > 0.05
    assert [i["code"] for i in report["issues"]] == ["av_offset"]


@ffmpeg
def test_unknown_frame_and_clock_mismatch(tmp_path):
    path = encode(tmp_path / "short.mp4", "testsrc2=s=160x90:r=30:d=1")
    report = screening.inspect(path, board(24, 12, 12))
    assert {i["code"] for i in report["issues"]} == {"fps", "frame_count", "duration"}
    assert all(i["level"] == "error" for i in report["issues"])
    assert [s["frames"] for s in report["shots"]] == [24, 6, 0]
    assert report["shots"][-1]["motion_mean"] is None


@ffmpeg
def test_nonuniform_clock_does_not_pass_as_cfr(tmp_path):
    path = encode(
        tmp_path / "variable.mp4",
        "testsrc2=s=160x90:r=24:d=1",
        options=["-vf", "select=not(eq(n\\,8))", "-fps_mode", "vfr"],
    )
    report = screening.inspect(path, board(24))
    assert report["frames"] == 23 and "pts_gap" in {i["code"] for i in report["issues"]}


@pytest.mark.parametrize(
    "spec",
    [
        None,
        board(0),
        board(True),
        board(1, fps=24.5),
        board(24, fps=-1),
        board(200000),
        dict(fps=24, shots=[dict(id="a", frames=1, hold=1)]),
        dict(fps=24, shots=[dict(id="a", frames=1)] * 2),
    ],
)
def test_reject_invalid_board_before_decode(tmp_path, spec):
    with pytest.raises(ValueError):
        screening.inspect(tmp_path / "missing", spec)


@ffmpeg
def test_disallow_symlinks_disguised_playlists_and_replaced_media(tmp_path, monkeypatch):
    path = encode(tmp_path / "real.mp4", "testsrc2=s=160x90:r=24:d=1")
    link = tmp_path / "link.mp4"
    link.symlink_to(path)
    fake = tmp_path / "fake.mp4"
    fake.write_text("#EXTM3U\nreal.mp4")
    for file in (link, fake):
        with pytest.raises(ValueError):
            screening.inspect(file, board(24))
    digests = iter(["original", "changed"])
    monkeypatch.setattr(screening, "digest", lambda _: next(digests))
    with pytest.raises(ValueError, match="变化"):
        screening.inspect(path, board(24))
