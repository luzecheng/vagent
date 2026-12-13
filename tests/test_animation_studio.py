"""Offline studio tests. No GPU, speech model or network required."""

import json
import re
from types import SimpleNamespace

import numpy as np
import pytest
from pydantic import ValidationError

from vagent.animation import render, timeline
from vagent.animation.board import Board, plan_story
from vagent.animation.viewer import write_viewer
from vagent.cli import main
from vagent.tts.base import SR, Speech, Unit, text_units


def test_english_story_preserves_words_and_assigns_quotes():
    script = """# A walk

A little fox named Milo was walking through a forest.
“Beep! Help!”
Milo found a robot. Its wheel was broken.
“Can you help me?” asked the robot.
“Of course!” said Milo.
Milo used a round piece of wood to fix the wheel.
It rolled forward, turned around, and jumped with joy.
“We are different,” said Milo, “but we're still friends.”
Together they watched the sunset."""
    board = plan_story(script)
    assert board.title == "A walk" and board.animal == "fox" and board.lang == "en"
    assert " ".join(s.text for s in board.shots) == " ".join(script.split()[3:])
    assert [s.speaker for s in board.shots if s.speaker != "narrator"] == [
        "robot",
        "robot",
        "animal",
        "animal",
        "animal",
    ]
    lines = [dict(**s.model_dump(), start=i + 3, end=i + 3.7) for i, s in enumerate(board.shots)]
    timeline._timeline_states(lines)
    assert lines[0]["subject"] == "animal"
    assert lines[1]["wheel"] == "broken"
    jump = next(s for s in lines if s["action"] == "jump")
    assert jump["turnBefore"] and jump["rollBefore"] and jump["wheel"] == "wood"
    assert lines[-1]["camera"] == "reverse"
    assert lines[-1]["world"] == "sunset"


def test_dialogue_and_narration_are_distinct_from_performance():
    board = plan_story("小兔说：“你好！”\n机器人：你好！\n月光下，小兔笑着点了点头。")
    assert board.lang == "zh" and board.animal == "rabbit"
    assert [s.speaker for s in board.shots] == ["narrator", "animal", "robot", "narrator"]
    assert board.shots[1].text == "“你好！”"
    s = board.shots[-1]
    assert (s.performer, s.camera, s.action, s.world) == ("animal", "animal", "nod", "moonlight")


def test_action_inference_not_tied_to_one_script():
    a = plan_story("Bear: Hello!\nA little bear and a robot crossed a meadow.\nThe robot spun.")
    assert a.shots[0].speaker == "animal" and a.animal == "bear"
    assert a.shots[-1].world == "meadow" and a.shots[-1].action == "spin"
    assert plan_story("Oliver: I fixed the clock.").shots[0].action != "repair"
    assert plan_story("This is a story.").notes
    with pytest.raises(ValueError):
        plan_story(" \n ")


def test_project_validation_and_safe_rerun(tmp_path):
    src, out = tmp_path / "story.txt", tmp_path / "studio"
    src.write_text("Robot: “Beep! Beep!”\nOliver: Hello.")
    args = ["animation", "scaffold", str(src), "--out", str(out)]
    assert main(args) == 0
    original = (out / "animation.json").read_text()
    assert main(args) == 1
    assert (out / "animation.json").read_text() == original
    data = json.loads(original)
    assert data["shots"][0]["text"] == "“Beep! Beep!”"
    data["shots"][0]["pause"] = -1
    with pytest.raises(ValidationError):
        Board.model_validate(data)
    data["shots"][0].update(pause=0.4, subject="animal")
    with pytest.raises(ValidationError):
        Board.model_validate(data)


def test_assets_match_editable_viewer_choices(capsys):
    assert main(["animation", "assets"]) == 0
    assets = json.loads(capsys.readouterr().out)
    assert {"fox", "rabbit", "bear"} <= set(assets["animal"])
    assert {"repair", "point", "spin", "walk"} <= set(assets["action"])
    assert render.STAGE.is_file() and render.STORYBOOK_RENDERER.is_file()


def test_viewer_treats_scripts_as_text(tmp_path):
    board = plan_story("Robot: Hello.", title="</script><script>alert(1)</script>")
    write_viewer(board, tmp_path, [1, 3, 5])
    html = (tmp_path / "studio.html").read_text()
    assert "<script>alert(1)" not in html
    data = json.loads(re.search('id="payload">(.*?)</script>', html)[1])
    assert data["board"]["title"] == board.title


def test_timing_reuse_and_srt(tmp_path, monkeypatch):
    board = plan_story("Fox: We can go on another adventure together tomorrow!\nRobot: Beep!")
    (tmp_path / "models").mkdir()
    for name in timeline.MODELS["v1.0"]:
        (tmp_path / "models" / name).touch()
    calls = []

    def synth(text, lang, voice, speed):
        calls.append(voice)
        words = text_units(text, lang)
        units = [Unit(w, i / len(words), (i + 1) / len(words)) for i, w in enumerate(words)]
        return Speech(0.22 * np.sin(2 * np.pi * 440 * np.arange(SR) / SR), units, True, "test")

    monkeypatch.setattr(timeline, "PROJECT", tmp_path)
    monkeypatch.setattr(
        timeline, "get_provider", lambda *args: SimpleNamespace(synth=synth, cache_identity=lambda: {})
    )
    plan = timeline.prepare(board, tmp_path)
    assert len(calls) == 2
    assert len(plan["mouth"]) == plan["frames"]
    assert len(plan["subs"]) >= 3
    assert "00:00:03,000 -->" in timeline.subtitles(plan)
    assert all(a["end"] <= b["start"] for a, b in zip(plan["subs"], plan["subs"][1:]))
    board.shots[0].pause += 1
    board.shots[0].camera = "two"
    updated = timeline.prepare(board, tmp_path)
    assert len(calls) == 2 and updated["frames"] == plan["frames"] + 30
    board.voices["robot"].speed = 0.98
    timeline.prepare(board, tmp_path)
    assert len(calls) == 3


def test_render_failure_does_not_replace_previous_video(tmp_path, monkeypatch):
    board = plan_story("A bear smiled.")
    (tmp_path / "build").mkdir()
    video = tmp_path / "animation_en.mp4"
    video.write_bytes(b"previous")
    monkeypatch.setattr(render, "prepare", lambda *a: {"duration": 12})
    monkeypatch.setattr(render, "_preview", lambda *a: [1, 3, 10])
    monkeypatch.setattr(render, "mix", lambda *a: None)

    def fail(*args, **kwargs):
        raise RuntimeError("test")

    monkeypatch.setattr(render, "_webgl", fail)
    with pytest.raises(RuntimeError):
        render.produce(board, tmp_path)
    assert video.read_bytes() == b"previous"


def test_editor_import_is_explicit(tmp_path, monkeypatch):
    original = plan_story("Robot: Hello.")
    path = tmp_path / "animation.json"
    path.write_text(original.model_dump_json())
    changed = tmp_path / "edit.json"
    alternate = original.model_copy(update={"title": "A second try"})
    changed.write_text(alternate.model_dump_json())
    args = []

    def produce(board, folder, preview, workers):
        args.append((board.title, preview))
        return folder

    monkeypatch.setattr(render, "produce", produce)
    assert main(["animation", "preview", str(tmp_path), "--board", str(changed)]) == 0
    assert args == [("A second try", True)]
    assert Board.model_validate_json(path.read_text()) == original


def test_library_indexes_drafts_and_protects_other_sites(tmp_path):
    project = tmp_path / "A #1"
    (project / "build").mkdir(parents=True)
    board = plan_story("A fox smiled.", title="<sunny>")
    for name in ("animation.json", "build/board.json"):
        (project / name).write_text(board.model_dump_json())
    write_viewer(board, project, [1, 3, 5])
    args = ["animation", "library", str(tmp_path)]
    assert main(args) == 0
    index = tmp_path / "index.html"
    assert "A%20%231/studio.html" in index.read_text()
    assert "&lt;sunny&gt;" in index.read_text() and ".mp4" not in index.read_text()
    (project / "rendered.json").write_text(board.model_dump_json())
    (project / "animation_en.mp4").touch()
    assert main(args) == 0
    assert "A%20%231/animation_en.mp4" in index.read_text()
    index.write_text("another site")
    assert main(args) == 1
    assert index.read_text() == "another site"


def test_bedroom_project_uses_the_family_cast_and_bundled_stage(tmp_path, monkeypatch):
    from vagent.animation.family import read_board

    doc = {
        "format": "vagent.family/1",
        "title": "The Lamp",
        "voices": {
            role: {"voice": voice, "speed": 1, "pitch": 1}
            for role, voice in zip(("narrator", "mom", "ming"), ("am_michael", "af_heart", "am_liam"))
        },
        "shots": [
            dict(text="Look! A shadow.", speaker="ming", performer="ming", mood="curious",
                 camera="shadow", action="point", phrases=["Look!", "A shadow."])
        ],
    }
    board = read_board(json.dumps(doc))
    write_viewer(board, tmp_path, [1, 3, 5])
    html = (tmp_path / "studio.html").read_text()
    payload = json.loads(re.search('id="payload">(.*?)</script>', html)[1])
    assert payload["choices"]["speaker"] == ["narrator", "mom", "ming"]
    assert "experiment" in payload["choices"]["camera"]
    calls = []
    monkeypatch.setattr(render, "_node", lambda: "node")
    monkeypatch.setattr(render, "_run", lambda *args: calls.append(args))
    render._webgl(tmp_path / "preview.mp4", board, 1, qa=True)
    stage = calls[0][3]
    assert stage.name == "bedroom.html" and stage.exists() and stage.with_suffix(".js").exists()
    shot = board.shots[0]
    assert len(timeline._captions(shot, "en", [0, .7, .8], 0, 2)) == 2
    shot.text = "A new line."
    assert timeline._captions(shot, "en", [], 0, 2)[0]["text"] == shot.text
    del doc["voices"]["ming"]
    with pytest.raises(ValidationError):
        read_board(json.dumps(doc))


def test_animation_export_contains_visible_and_embedded_cover(tmp_path, monkeypatch):
    import shutil
    import subprocess

    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        pytest.skip("FFmpeg tools unavailable")
    board = plan_story("A fox smiled.")
    build = tmp_path / "build"
    build.mkdir()
    plan = dict(frames=12, duration=.4, lines=[{"exact": True}], subs=[])
    monkeypatch.setattr(render, "prepare", lambda *_: plan)
    monkeypatch.setattr(render, "_preview", lambda *_: [0, .2, .35])

    def stage(path, *args, **kwargs):
        render._run("ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=1080x1920:rate=30", "-frames:v", 12,
                    "-c:v", "libx264", "-preset", "ultrafast", path)

    def sound(plan, folder):
        render._run("ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000", "-t", "0.4", folder / "mix.wav")

    monkeypatch.setattr(render, "_webgl", stage)
    monkeypatch.setattr(render, "mix", sound)
    movie = render.produce(board, tmp_path)
    assert not (tmp_path / "cover.jpg").exists()
    assert json.loads((tmp_path / "review.json").read_text())["embedded_cover"]
    cover = build / "cover.jpg"
    attached = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(movie), "-map", "0:v:1",
        "-c", "copy", "-f", "image2pipe", "-",
    ])
    render._first_frame(movie, tmp_path / "first.jpg")
    assert attached == cover.read_bytes() == (tmp_path / "first.jpg").read_bytes()
    streams = render._probe(movie)
    monkeypatch.setattr(render, "_probe", lambda _: [
        s for s in streams if not s["disposition"]["attached_pic"]
    ])
    with pytest.raises(ValueError, match="embedded"):
        render.verify(movie, plan)
