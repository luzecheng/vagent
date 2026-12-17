"""Curly clip indexing, preservation and offline review data."""

import json
import re

import pytest

from vagent.animation.board import plan_story
from vagent.animation.curly.project import CurlyBoard, build
from vagent.animation.viewer import library, write_viewer


def test_two_review_shots_on_full_episode_clock(tmp_path):
    page = build(tmp_path)
    plan = json.loads((tmp_path / "timeline.json").read_text())
    shots = plan["shots"]
    assert len(shots) == 12 and shots[0]["start"] == 0 and shots[-1]["end"] == 60
    assert all(a["end"] == b["start"] for a, b in zip(shots, shots[1:]))
    board = CurlyBoard.model_validate_json((tmp_path / "animation.json").read_text())
    assert [s.model_dump() for s in board.shots] == shots[2:4]
    assert not board.dialogue
    assert (board.episode_end - board.episode_start) * board.fps == 270
    assert not (tmp_path / "rendered.json").exists()
    payload = json.loads(re.search('id="payload">(.*?)</script>', page.read_text())[1])
    assert payload["plan"] == plan
    cues = dict(payload["markers"])
    assert 0 < cues["第一梳"] < cues["第二梳"] < cues["回弹"] < cues["震惊"] < cues["扑翅"] < 270


def test_gallery_coexists_with_standard_board(tmp_path):
    story = tmp_path / "story"
    (story / "build").mkdir(parents=True)
    board = plan_story("A fox smiled.", title="A fox")
    for name in ("animation.json", "build/board.json", "rendered.json"):
        (story / name).write_text(board.model_dump_json())
    write_viewer(board, story, [0])
    (story / "animation_en.mp4").touch()
    clip = tmp_path / "Curly #1"
    build(clip)
    movie = clip / "animation_zh.mp4"
    movie.write_bytes(b"placeholder for indexing only")
    cover = clip / "build/cover.jpg"
    cover.write_bytes(b"art")
    build(clip)
    index = library(tmp_path).read_text()
    assert "Curly%20%231/studio.html" in index and "Curly%20%231/build/cover.jpg" in index
    assert "无对白" in index and "2 镜" in index and "Curly%20%231/animation_zh.mp4" in index
    assert "播放样片" in index and "播放成片" in index and "story/animation_en.mp4" in index
    assert (clip / "build/board.json").read_bytes() == (clip / "rendered.json").read_bytes()
    assert cover.read_bytes() == b"art" and movie.read_bytes() == b"placeholder for indexing only"
    (clip / "build/board.json").write_text('{"format":"vagent.curly/1","shots":[]}')
    assert "Curly" not in library(tmp_path).read_text()


def test_imported_notes_are_preserved_and_inert(tmp_path):
    page = build(tmp_path)
    timeline = tmp_path / "timeline.json"
    plan = json.loads(timeline.read_text())
    note = "</script><script>alert(1)</script>"
    plan["shots"][2]["notes"] = note
    content = json.dumps(plan, ensure_ascii=False)
    timeline.write_text(content)
    build(tmp_path)
    assert content == timeline.read_text()
    html = page.read_text()
    assert note not in html
    payload = json.loads(re.search('id="payload">(.*?)</script>', html)[1])
    assert payload["plan"]["shots"][2]["notes"] == note
    assert all(url not in html for url in ("http:", "https:"))


@pytest.mark.parametrize("name", ["timeline.json", "studio.html", "build/board.json", "animation.json"])
def test_refuses_to_clobber_unrelated_material(tmp_path, name):
    path = tmp_path / name
    path.parent.mkdir(exist_ok=True)
    path.write_text("original")
    with pytest.raises(ValueError):
        build(tmp_path)
    assert path.read_text() == "original"
    assert not (tmp_path / "rendered.json").exists()
