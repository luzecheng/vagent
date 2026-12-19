"""Offline regressions for series selection, legibility and silent cut review."""
import pytest

from vagent.animation import series
from vagent.animation.cinema_v3 import workflow
from vagent.animation.v2.cache import digest, save
from vagent.cli import main

def staged(root, key="curly", mode=None):
    path = series.create(root, key, 6, title="滚起来了", mode=mode)
    board = series.read(path)
    board.update(premise="卷卷试图停下滚轮，自己反而被卷走。", duration=1)
    for n, shot in enumerate(board["shots"]):
        shot.update(start=(n * 3) / board["fps"], bridge="接滚轮右移的方向",
                    text=["滚轮冲出", "卷卷伸手", "抱住滚轮", "卷卷滚出门"][n],
                    result=["地毯卷起", "扑空", "脚离地", "啾啾鼓掌"][n])
    save(path, board)
    return board


def test_curly_cli_defaults_and_no_overwrite(tmp_path):
    args = ["animation", "series", "curly", "--episode", "6", "--title", "照相机", "--out", str(tmp_path)]
    assert main(args) == 0
    board = series.read(tmp_path / "animation.json")
    assert board["title"] == "卷卷照相馆 06 · 照相机"
    assert board["mode"] == "gag" and board["fps"] == 24
    assert [s["beat"] for s in board["shots"]] == ["setup", "attempt", "escalation", "payoff"]
    assert main(["animation", "direction", str(tmp_path)]) == 1
    assert main(args) == 1
    assert not (tmp_path / "build").exists()


def test_explicit_story_and_variable_length(tmp_path):
    board = staged(tmp_path, mode="story")
    assert [s["beat"] for s in board["shots"]] == ["goal", "obstacle", "choice", "payoff"]
    board["shots"].insert(2, dict(board["shots"][1], id="look", start=4/24))
    assert series.plan(board)["samples"] == list(range(24))


@pytest.mark.parametrize("field,value,error", [
    ("bridge", " ", "bridge"), ("text", "", "text"), ("result", "", "result"),
    ("beat", "payoff", "因果"), ("start", .01, "一帧"), ("id", "s01", "重复"),
])
def test_defects_precede_blender(tmp_path, field, value, error):
    board = staged(tmp_path)
    board["shots"][1][field] = value
    save(tmp_path / "animation.json", board)
    with pytest.raises(ValueError, match=error):
        workflow.run(tmp_path, "render")
    assert not (tmp_path / "build").exists()
