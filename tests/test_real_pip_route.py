"""New lessons show the presenter throughout Chinese editions and omit the inset in English."""
import json
import subprocess

import pytest

from vagent import cli
from vagent.episode import director, voice_review
from vagent.episode.beats_ast import parse
from vagent.episode.scaffold import scaffold_episode, select_episode_hook


TEXT = "快递为什么能隔日到？\n\n因为包裹先到分拨中心。"
TIMELINE = {"duration": 6.0, "shots": [
    {"id": 1, "start": 0.0, "end": 2.8, "narration": "快递为什么能隔日到？"},
    {"id": 2, "start": 2.8, "end": 6.0, "narration": "因为包裹先到分拨中心。"},
]}


def test_personal_scaffold(tmp_path):
    result = scaffold_episode(TEXT, tmp_path, hook_diagnose=False)
    assert result["check_ok"]
    assert json.loads((tmp_path / "storyboard.json").read_text())["presenter_voice"] == {"zh": "personal_clone", "en": "kokoro"}
    assert any("克隆" in cmd and "Kokoro" in cmd for cmd in result["next_commands"])
    flags = parse(tmp_path / "robot2/beats.py").flags
    assert flags["ACTOR"] == "real_pip"
    assert flags["REAL_PIP"] == {
        "pack": "presenter_46s_v1",
        "background": "alpine_lake",
        "presence": {"zh": "always", "en": "off"},
        "lip_sync": {"zh": "musetalk", "en": "off"},
        "hide": [],
        "repair": [],
    }
    assert not flags["MANIM_AUTO"] and not flags["FAST_HOOK"]
    assert "CYCLES_LAKESIDE" not in flags and "MUSETALK_PIP" not in flags
    for lang in ("en", "zh"):
        sky = flags["MANIM_SKY_OVERLAY"][lang]
        assert sky["fps"] == 25
        assert sky["script"] == f"robot2/manim_sky_{lang}.py"


@pytest.mark.parametrize("actor", ["cycles_lakeside", "three3d", "2d"])
def test_reselect_hook_preserves_explicit_actor(tmp_path, actor):
    scaffold_episode(TEXT, tmp_path, actor=actor)
    select_episode_hook(tmp_path, "original")
    flags = parse(tmp_path / "robot2/beats.py").flags
    assert flags["ACTOR"] == actor
    assert "REAL_PIP" not in flags
    assert "presenter_voice" not in json.loads((tmp_path / "storyboard.json").read_text())


@pytest.mark.parametrize("settings", [
    {"pack": "presenter_46s_v1", "hide": [1], "repair": [2]},
    {"presence": {"zh": "always", "en": "off"}, "lip_sync": {"zh": "off"}},
])
def test_reselect_hook_preserves_saved_presenter_policy(tmp_path, settings):
    scaffold_episode(TEXT, tmp_path)
    beats = tmp_path / "robot2/beats.py"
    beats.write_text(f'ACTOR = "real_pip"\nREAL_PIP = {settings!r}\n')
    select_episode_hook(tmp_path, "original")
    assert parse(beats).flags["REAL_PIP"] == settings


def test_old_stage_cannot_be_scaffolded(tmp_path):
    with pytest.raises(ValueError, match="已移除.*real_pip"):
        scaffold_episode(TEXT, tmp_path, actor="musetalk_pip", hook_diagnose=False)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("operation", ["hook", "resume", "check"])
def test_retired_stage_blocks_automatic_rewrites(tmp_path, operation, monkeypatch):
    from vagent.episode.check import check_folder

    scaffold_episode(TEXT, tmp_path)
    beats = tmp_path / "robot2/beats.py"
    beats.write_text('ACTOR = "musetalk_pip"\nPROPS = []\nBEATS = {1: {}, 2: {}}\n')
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    monkeypatch.setattr(director.configmod, "load", dict)
    monkeypatch.setattr(director, "_run_python_module", lambda *a, **kw: pytest.fail("started production"))
    if operation == "check":
        report = check_folder(tmp_path, phase="pre-tts")
        assert any(i.level == "error" and "已移除" in i.message and "real_pip" in i.message
                   for i in report.issues)
    else:
        with pytest.raises(ValueError, match="已移除.*real_pip"):
            if operation == "hook":
                select_episode_hook(tmp_path, "original")
            else:
                director.run_autonomous_director(
                    TEXT, tmp_path, langs=("zh",), use_llm=False, series_item=dict(number=1, subtitle="测试")
                )
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def test_reselect_hook_inherits_new_musetalk_defaults(tmp_path):
    scaffold_episode(TEXT, tmp_path)
    select_episode_hook(tmp_path, "original")
    settings = parse(tmp_path / "robot2/beats.py").flags["REAL_PIP"]
    assert settings["lip_sync"] == {"zh": "musetalk", "en": "off"}
    assert settings["background"] == "alpine_lake"
    assert settings["presence"] == {"zh": "always", "en": "off"}


def test_manual_content_starts_immediately_and_leaves_artwork_alone(tmp_path):
    scaffold_episode(TEXT, tmp_path)
    director.ensure_real_pip_content(tmp_path, TIMELINE, "zh")
    script = tmp_path / "robot2/manim_sky_zh.py"
    assert "fade_in_panel(at=0.00" in script.read_text()
    assert "self.sync_to(0.00)" in script.read_text()
    changed = dict(TIMELINE, duration=9.0)
    director.ensure_real_pip_content(tmp_path, changed, "zh")
    assert "DURATION = 9.10" in script.read_text()
    script.write_text("# bespoke\n")
    director.ensure_real_pip_content(tmp_path, TIMELINE, "zh")
    assert script.read_text() == "# bespoke\n"


def test_autonomous_director_uses_per_language_voices_and_keeps_actor(tmp_path, monkeypatch):
    calls = []
    def run(module, args, **kwargs):
        calls.append((module, args))
        if module == "story.render":
            settings = parse(tmp_path / "robot2/beats.py").flags["REAL_PIP"]
            assert settings["presence"] == {"zh": "always", "en": "off"}
            assert settings["lip_sync"] == {"zh": "musetalk", "en": "off"}
            assert settings["background"] == "alpine_lake"
            assert json.loads((tmp_path / "storyboard.json").read_text())["presenter_voice"] == {"zh": "personal_clone", "en": "kokoro"}
            (tmp_path / "timeline.json").write_text(json.dumps(TIMELINE, ensure_ascii=False))
        elif "--qa-frames" in args:
            review = tmp_path / "robot2/review"
            review.mkdir(exist_ok=True)
            (review / "qa_preflight_zh.json").write_text('{"ok": true}')
            (review / "sky_recovery_zh.json").write_text('{"degraded": false}')
        else:
            raise StopIteration("render reached")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(director, "_run_python_module", run)
    monkeypatch.setattr(voice_review, "check", lambda folder: None)
    with pytest.raises(StopIteration, match="render reached"):
        director.run_autonomous_director(TEXT, tmp_path, langs=("zh",), use_llm=False)
    assert [x[0] for x in calls] == ["story.render", "robotfilm.robot_story", "robotfilm.robot_story"]
    assert calls[0][1][-2:] == ["--tts", "final"]
    for _, args in calls[1:]:
        assert args[args.index("--actor") + 1] == "real_pip"
    assert "--no-fast-hook" in calls[-1][1]
    assert "fade_in_panel(at=0.00" in (tmp_path / "robot2/manim_sky_zh.py").read_text()


def test_short_comparison_uses_the_two_choices_once(tmp_path):
    tl = {"duration": 4.8, "shots": [{"id":1, "start":0., "end":4.8, "narration":"放弃还是坚持？"}]}
    (tmp_path/"robot2").mkdir()
    director.generate_manim_sky_script(tmp_path, tl, title="放弃，还是坚持？", content_first=True)
    src = (tmp_path/"robot2/manim_sky_zh.py").read_text()
    assert "left_label='放弃'" in src and "right_label='坚持'" in src
    assert "act_1 = build_spotlight_quote" not in src


@pytest.mark.parametrize("prior", [None, "personal_clone"])
def test_real_pip_resumed_series_assigns_english_kokoro(tmp_path, monkeypatch, prior):
    scaffold_episode(TEXT, tmp_path)
    # A previously shipped episode must keep its original cutaway behavior on resume.
    beats = tmp_path / "robot2/beats.py"
    legacy = 'ACTOR = "real_pip"\nREAL_PIP = {"pack": "presenter_46s_v1", "hide": [1], "repair": []}\n'
    beats.write_text(legacy)
    board = tmp_path / "storyboard.json"
    data = json.loads(board.read_text())
    for sh in data["shots"]:
        sh["narration_en"] = "The parcel arrives tomorrow."
    if prior:
        data["presenter_voice"] = prior
    else:
        data.pop("presenter_voice", None)
    board.write_text(json.dumps(data))

    def check_voice(module, args, **kwargs):
        assert module == "story.render"
        assert args[args.index("--lang") + 1] == "en"
        assert args[args.index("--tts") + 1] == "final"
        assert json.loads(board.read_text())["presenter_voice"] == {"zh": "personal_clone", "en": "kokoro"}
        assert beats.read_text() == legacy
        raise StopIteration("voice selected")

    monkeypatch.setattr(director, "_run_python_module", check_voice)
    with pytest.raises(StopIteration, match="voice selected"):
        director.run_autonomous_director(
            TEXT, tmp_path, langs=("en",), use_llm=False, series_item=dict(number=1, subtitle="测试")
        )


def test_episode_cli_uses_project_output_and_respects_explicit_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    output = tmp_path / "vagent/output"
    monkeypatch.setattr(cli.configmod, "load", lambda: {"paths": {"output": str(output)}})
    monkeypatch.chdir(tmp_path)
    script = tmp_path / "物流.txt"
    script.write_text("第1集：物流\n" + TEXT)
    assert cli.main(["episode", "scaffold", "--text", TEXT, "--title", "物流", "--no-hook-check"]) == 0
    board, = output.glob("*物流/storyboard.json")
    assert json.loads(board.read_text())["presenter_voice"] == {"zh": "personal_clone", "en": "kokoro"}
    assert parse(board.parent / "robot2/beats.py").flags["REAL_PIP"]["lip_sync"] == {"zh": "musetalk", "en": "off"}
    explicit = tmp_path / "其他目录"
    assert cli.main(["episode", "series", str(script), "--plan", "--out", str(explicit)]) == 0
    assert set(json.loads((explicit / "series.json").read_text())["jobs"]) == {"01_zh", "01_en"}


def test_real_pip_storyboard_selects_per_language_final_voices(tmp_path):
    from story.personal_voice import configure
    from vagent import config

    scaffold_episode(TEXT, tmp_path, hook_diagnose=False)
    board = json.loads((tmp_path / "storyboard.json").read_text())
    for shot in board["shots"]:
        shot["narration_en"] = "The parcel arrives tomorrow."
    for lang, provider in (("zh", "personal_clone"), ("en", "kokoro")):
        cfg = config.load(tts_mode="final")
        configure(cfg, tmp_path, board, lang, "final")
        assert cfg["tts"][lang]["provider"] == provider
