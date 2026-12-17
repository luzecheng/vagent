import json
import subprocess

import pytest
import soundfile as sf

from vagent.animation.curly import production, project, sound
from vagent.cli import main


def test_pilot_routing_and_clock(tmp_path, monkeypatch):
    project.build(tmp_path)
    seen = []
    monkeypatch.setattr(production, "pilot", lambda folder: seen.append(folder))
    assert main(["animation", "pilot", str(tmp_path)]) == 0
    assert seen == [tmp_path.resolve()]
    assert main(["animation", "render", str(tmp_path)]) == 1
    assert [s.id for s in production._validate_board(tmp_path).shots] == [3, 4]
    board = tmp_path / "animation.json"
    data = json.loads(board.read_text())
    data["shots"][0]["end"] = 13
    board.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="03 and 04"):
        production._validate_board(tmp_path)


def test_foley_library(tmp_path):
    cues = sound.render(tmp_path)["cues"]
    assert len({cue["asset"] for cue in cues}) == 17
    for cue in cues:
        file = sf.info(tmp_path / cue["asset"])
        assert file.channels == 1 and file.samplerate == 48000
        assert file.frames == cue["samples"]


def test_do_not_replace_video_when_encode_fails(tmp_path, monkeypatch):
    project.build(tmp_path)
    from PIL import Image
    image = Image.new("RGB", (1080,1920))
    image.paste("red", (0,0,500,900))
    image.save(tmp_path/"f0000.jpg")
    movie = tmp_path/"animation_zh.mp4"
    movie.write_bytes(b"previous video")
    def fail(*args):
        raise subprocess.CalledProcessError(1, "ffmpeg")
    monkeypatch.setattr(production, "_run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        production._encode(tmp_path, production._validate_board(tmp_path), tmp_path,{})
    assert movie.read_bytes()==b"previous video"


def test_incomplete_render_is_not_reused(tmp_path):
    project.build(tmp_path)
    assert not production._cache(tmp_path)
    (tmp_path/"build/render.json").write_text('{"source":"outdated"}')
    assert not production._cache(tmp_path)
