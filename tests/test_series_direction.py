"""Offline regressions for series selection, legibility and silent cut review."""
from pathlib import Path

import pytest

from vagent.animation import series, series_render, wild
from vagent.animation.cinema_v3 import workflow
from vagent.animation.v2.cache import digest, save
from vagent.cli import main

SEASON = Path(__file__).resolve().parents[1] / "examples/animation/wildheart/season.json"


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


def test_handoff_in_bridge_and_result_triggers_existing_prop_review(tmp_path):
    from vagent.qa.lessons import match_shots

    shots = [{"id": "cut", "bridge": "小鸭从画左接过梳子"},
             {"id": "end", "result": "松鼠按下快门"}]
    assert match_shots({"shots": shots})["prop_handling"] == ["cut", "end"]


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


def test_wildheart_default_and_explicit_legacy(tmp_path):
    root = tmp_path / "landscape"
    path = wild.start_episode(SEASON, 1, root)
    dialogue = series.read(path)
    board = series.cinema_edit(root, dialogue)
    assert board["source"] == "animation.json" and board["mode"] == "story"
    assert (board["width"], board["height"], board["fps"]) == (1280, 720, 30)
    assert len(dialogue["shots"]) == 18 and not (root / "build").exists()
    (root / "cinema.json").rename(root / "cinema.old")
    with pytest.raises(ValueError, match="cinema.json"):
        series.cinema_edit(root, dialogue)
    path = wild.start_episode(SEASON, 1, tmp_path / "portrait", legacy_portrait=True)
    assert series.cinema_edit(path.parent, dialogue) == dialogue


def test_quiet_exposure_restarts_at_cut_and_fast_motion_wins(tmp_path):
    board = staged(tmp_path, "wildheart")
    for shot in board["shots"]:
        shot["motion"] = "quiet"
    board["shots"][1]["action"] = "run"
    assert series.plan(board)["samples"][:9] == [0, 2, 3, 4, 5, 6, 8, 9, 11]
    board["height"] = 1920
    with pytest.raises(ValueError, match="height"):
        series.plan(board)


@pytest.mark.parametrize("episode,production", [(5, "cinema-3.1"), (5, "animatic"), (10, None), (None, None)])
def test_older_cinema_does_not_guess_an_episode(tmp_path, episode, production):
    save(tmp_path / "animation.json", dict(format=series.FORMAT, episode=episode, production=production))
    with pytest.raises(ValueError, match="animation series"):
        workflow.run(tmp_path, "render")
    assert not (tmp_path / "build").exists()


@pytest.mark.parametrize("ep", [2, 3, 4])
def test_locked_legacy_routes(tmp_path, ep, monkeypatch):
    from importlib import import_module

    package = f"vagent.animation.cinema_ep{ep}"
    plan = import_module(package + ".story").plan()
    save(tmp_path / "animation.json", plan)
    monkeypatch.setattr(import_module(package + ".workflow"), "run", lambda *args, **kwargs: ep)
    assert workflow.run(tmp_path, "preview") == ep


def test_protect_wildheart_directors_cut(tmp_path):
    from vagent.animation.render import produce

    path = wild.start_episode(SEASON, 1, tmp_path, legacy_portrait=True)
    save(tmp_path / "rendered.json", dict(format=series.FORMAT, series="荒野之心"))
    board = wild.WildBoard.model_validate_json(path.read_bytes())
    with pytest.raises(ValueError, match="独立横屏"):
        produce(board, tmp_path)
    with pytest.raises(ValueError, match="混音"):
        wild.pilot(board, tmp_path)
    assert not (tmp_path / "build").exists()


@pytest.mark.parametrize("changed", ["shot", "scene", "movie", "water"])
def test_silent_review_is_bound_to_the_current_version(tmp_path, changed):
    board = staged(tmp_path)
    scene = tmp_path / "scene.blend"
    scene.write_bytes(b"test scene")
    version = series_render._version(tmp_path, board)
    build = tmp_path / "build/series"
    build.mkdir(parents=True)
    movie = build / "preview.mp4"
    movie.write_bytes(b"mock cut")
    save(build / "preview.json", dict(version=version, movie=digest(movie)))
    with pytest.raises(ValueError, match="静音审看"):
        series_render.produce(tmp_path, board)
    assert main(["animation", "direction", str(tmp_path), "--review", "滚轮先动，抱住以后脚才离地"]) == 0
    series_render._reviewed(tmp_path, version)
    if changed == "shot":
        board["shots"][1]["result"] = "跳上去"
        save(tmp_path / "animation.json", board)
    elif changed == "scene":
        scene.write_bytes(b"changed")
    elif changed == "water":
        (tmp_path / "build/river.pc2").write_bytes(b"new water simulation")
    else:
        movie.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="静音预演"):
        series_render.produce(tmp_path, board)
