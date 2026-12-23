"""Default stage selection for new episodes and archived projects."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from robotfilm.robot_story import _resolve_actor, main as render_main
from vagent.cli import main
from vagent.episode.beats_ast import parse


def test_episode_cli_starts_new_lessons_with_real_pip(tmp_path, monkeypatch):
    monkeypatch.setattr("vagent.cli.load_env_file", lambda: None)
    episode = tmp_path / "kitchen"
    status = main(["episode", "scaffold", "--text", "一个机器人想学会做饭，需要练习多少次？",
                   "--out", str(episode), "--no-llm", "--no-hook-check"])
    assert status == 0
    flags = parse(episode / "robot2/beats.py").flags
    assert flags["ACTOR"] == "real_pip"
    assert flags["REAL_PIP"]["pack"] == "presenter_46s_v1"
    assert flags["REAL_PIP"]["presence"] == {"zh": "always", "en": "off"}
    assert flags["MANIM_SKY_FRAMELESS"] is True
    assert _resolve_actor("auto", SimpleNamespace(ACTOR="real_pip")) == "real_pip"


def test_episode_cli_preserves_explicit_cycles_hook(tmp_path, monkeypatch):
    monkeypatch.setattr("vagent.cli.load_env_file", lambda: None)
    episode = tmp_path / "cycles"
    assert main(["episode", "scaffold", "--text", "一个机器人想学会做饭，需要练习多少次？",
                 "--out", str(episode), "--actor", "cycles_lakeside", "--no-llm", "--no-hook-check"]) == 0
    flags = parse(episode / "robot2/beats.py").flags
    assert flags["ACTOR"] == "cycles_lakeside"
    assert flags["CYCLES_LAKESIDE"]["hook_duration"] == 4.5
    assert flags["CYCLES_LAKESIDE"]["skips"] == 5
    assert flags["MANIM_SKY_FRAMELESS"] is True


def test_auto_uses_lakeside_with_or_without_archived_actor():
    for saved in (None, "three3d", "2d", "cycles_lakeside"):
        beats = SimpleNamespace(ACTOR=saved) if saved else SimpleNamespace()
        assert _resolve_actor("auto", beats) == "cycles_lakeside"


def test_explicit_stage_remains_available():
    for actor in ("real_pip", "cycles_lakeside", "three3d", "2d"):
        assert _resolve_actor(actor, SimpleNamespace(ACTOR="cycles_lakeside")) == actor


@pytest.mark.parametrize("entry,args", [
    (main, ["episode", "scaffold"]),
    (main, ["episode", "select-hook"]),
    (render_main, []),
])
def test_only_current_stages_are_offered(entry, args, monkeypatch, capsys):
    monkeypatch.setattr("vagent.cli.load_env_file", lambda: None)
    with pytest.raises(SystemExit) as exc:
        entry([*args, "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "real_pip" in help_text and "musetalk_pip" not in help_text
    assert "--musetalk-" not in help_text


def test_retired_stage_cannot_fall_back_or_write_render_artifacts(tmp_path, capsys):
    beats = tmp_path / "robot2/beats.py"
    beats.parent.mkdir()
    beats.write_text('ACTOR = "musetalk_pip"\nMUSETALK_PIP = {"diameter": 310}\n')
    with pytest.raises(ValueError, match="已移除.*real_pip"):
        _resolve_actor("auto", SimpleNamespace(ACTOR="musetalk_pip"))
    with pytest.raises(SystemExit) as exc:
        render_main([str(tmp_path), "--qa-frames"])
    assert exc.value.code == 2
    assert "real_pip" in capsys.readouterr().err
    assert list(beats.parent.iterdir()) == [beats]
    assert parse(beats).flags == {"ACTOR": "musetalk_pip"}


def test_agent_default_matches_make_video():
    repo = Path(__file__).resolve().parents[1]
    for path in ("AGENTS.md", "skill/make-video/SKILL.md", "skill/make-video/references/robot.md"):
        instructions = (repo / path).read_text(encoding="utf-8")
        assert 'ACTOR = "real_pip"' in instructions
        assert 'REAL_PIP["presence"] = {"zh": "always", "en": "off"}' in instructions
        assert 'REAL_PIP["lip_sync"] = {"zh": "musetalk", "en": "off"}' in instructions
        assert 'REAL_PIP["background"] = "alpine_lake"' in instructions
        assert "musetalk_pip" not in instructions
        assert 'ACTOR = "three3d"' not in instructions
