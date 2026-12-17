"""Clock validation, recovery and optional on-machine Blender round trip."""
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
import wave

import pytest

from vagent.animation.v2 import editable


def track(tmp_path, frames=6):
    path = tmp_path / "track.wav"
    with wave.open(str(path), "wb") as sound:
        sound.setparams((2, 3, 48000, 0, "NONE", "not compressed"))
        sound.writeframes(b"\x04\x01\x01" * 2 * 1600 * frames)
    return path


def part(a=0, z=6, adapter="studio_pose", **kw):
    return dict(start=a, end=z, scene=dict(adapter=adapter, **kw))


def test_validate_scene_clock_and_markers(tmp_path):
    segments = [part(0, 3, start=210), part(3, 6, "print", start=1780)]
    markers = [[0, "准备"], [3, "相纸"], [5, "收尾"]]
    assert editable._validate("check", segments, markers, track(tmp_path)) == 6
    with pytest.raises(ValueError, match="WAV"):
        editable._validate("check", segments, markers, track(tmp_path, 5))


@pytest.mark.parametrize("segments", [
    [], [part(1, 7)], [part(0, 2), part(3, 6)], [part(0, 3), part(2, 6)],
    [part(0, 6, "guest"), part(6, 7)], [part(0, 6, "print")],
    [part(0, 2), part(2, 5, "print"), part(5, 6)], [part(adapter="arbitrary_module")],
    [part(frames=5)], [part(0, 0)]])
def test_unsupported_or_ambiguous_segments(tmp_path, segments):
    with pytest.raises(ValueError):
        editable._validate("edit", segments, [], track(tmp_path))


@pytest.mark.parametrize("stem,markers", [
    ("../old", []), ("bad/stem", []), ("", []), ("safe", [[6, "past the end"]]),
    ("safe", [[.5, "fraction"]]), ("safe", [[0, "字"*22]])])
def test_reject_invalid_names_and_markers(tmp_path, stem, markers):
    with pytest.raises(ValueError):
        editable._validate(stem, [part()], markers, track(tmp_path))


def test_failed_reopen_preserves_previous_edit(tmp_path, monkeypatch):
    target = tmp_path / "hero.blend"
    target.write_bytes(b"untouched")
    history = tmp_path / "build/editable/hero.json"
    history.parent.mkdir(parents=True)
    history.write_text("{}")
    monkeypatch.setattr(editable, "verify", lambda _: {"digest": "a"*64})
    calls = []

    def blender(args, **kwargs):
        assert "--disable-autoexec" in args and "-f" not in args
        calls.append(args)
        if len(calls) == 1:
            (Path(args[-1]) / "candidate.blend").write_bytes(b"unchecked")
        return SimpleNamespace(returncode=0 if len(calls) == 1 else 3)

    monkeypatch.setattr(editable.subprocess, "run", blender)
    with pytest.raises(RuntimeError, match="bake_check"):
        editable.export(tmp_path, "hero", [part()], track(tmp_path), [])
    assert len(calls) == 2
    assert target.read_bytes() == b"untouched" and history.read_text() == "{}"


def test_operational_round_trip_with_print_when_assets_available(tmp_path):
    source = Path("output/Animation-Studio/Curly-V2")
    portrait = Path("baseline/build/portrait.jpg")
    if not (shutil.which("blender") and (source / portrait).exists() and (source / "library").is_dir()):
        pytest.skip("Optional integration requires Blender and the local edition")
    shutil.copytree(source / "library", tmp_path / "library")
    (tmp_path / portrait).parent.mkdir(parents=True)
    shutil.copyfile(source / portrait, tmp_path / portrait)
    segments = [part(0, 4, start=1275), part(4, 11, start=1616, lighting={"Key_Softbox_Warm": .87}),
                part(11, 17, "print", start=1760)]
    movie = editable.export(tmp_path, "setup", segments, track(tmp_path, 17), [[0, "摸头"], [11, "相纸"]])
    info = json.loads((tmp_path / "build/editable/setup.json").read_text())
    assert info["verified"] and info["packed_audio"] and info["packed_photo"]
    assert info["frames"] == 17 and info["max_sample_error"] < 1.e-4
    assert info["sha256"] == editable.digest(movie)
    assert [(s["start"], s["end"]) for s in info["scenes"].values()] == [(1, 11), (12, 17)]
