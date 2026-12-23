"""Automatic observation stays downstream of normal QA. No model or external renderer."""

import json
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vagent.studio import production, projects


@pytest.fixture
def runner(monkeypatch):
    mock = Mock(return_value=dict(run="r1", decision="review", mode="rules", private="omitted"))
    monkeypatch.setitem(sys.modules, "vagent.studio.evolution", SimpleNamespace(run=mock))
    monkeypatch.delenv("VAGENT_EVOLUTION", raising=False)
    return mock


@pytest.fixture
def movie(tmp_path):
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        pytest.skip("requires FFmpeg")
    folder = tmp_path / "Animation-Studio" / "test"
    folder.mkdir(parents=True)
    path = folder / "animation_en.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=160x90:r=24:d=1",
            "-c:v",
            "libx264",
            str(path),
        ],
        check=True,
    )
    (folder / "animation.json").write_text(json.dumps(dict(shots=[dict(start=0), dict(start=0.5)])))
    return path


def test_local_review_modes_and_summary(movie, tmp_path, runner, monkeypatch):
    folder = movie.parent
    summary = production.observe(folder, movie, "en")
    assert summary == dict(run="r1", decision="review", mode="rules")
    root, v, version = runner.call_args.args
    assert root == tmp_path and v.project == folder and version == "base"
    assert [s["frames"] for s in v.base["shots"]] == [12, 12]
    assert runner.call_args.kwargs == dict(mode="auto", movie=movie, shot="", goal="")
    production.observe(folder, movie, "en", allow_model=False)
    assert runner.call_args.kwargs["mode"] == "rules"
    monkeypatch.setenv("VAGENT_EVOLUTION", "rules")
    production.observe(folder, movie, "en")
    assert runner.call_args.kwargs["mode"] == "rules"
    monkeypatch.setenv("VAGENT_EVOLUTION", "off")
    assert production.observe(folder, movie, "en") is None
    assert runner.call_count == 3


def test_real_series_candidate_records_evidence_without_release(movie, monkeypatch):
    from vagent.studio import crew, evolution

    monkeypatch.setenv("VAGENT_EVOLUTION", "rules")
    monkeypatch.setattr(crew, "available", lambda: pytest.fail("rules must not probe for a model"))
    folder = movie.parent
    candidate = folder / "build/series/candidate.mp4"
    candidate.parent.mkdir(parents=True)
    movie.rename(candidate)
    before = candidate.read_bytes()
    report = production.observe(folder, candidate, "zh")
    assert report["mode"] == "rules" and report["decision"]["release"] is False
    v = projects.Versions(folder)
    cycle = evolution.read(v, "base")
    assert cycle["run"] == report["run"]
    assert cycle["before"]["frames"] == 24
    assert cycle["before"]["sha256"] == v.base["media"]["sha256"]
    assert v.history()["head"] == "base" and candidate.read_bytes() == before


def test_skip_wrong_timeline_language_and_alternative_master(movie, runner):
    folder = movie.parent
    assert production.observe(folder, movie, "zh") is None
    preview = folder / "preview.mp4"
    shutil.copyfile(movie, preview)
    assert production.observe(folder, preview, "zh") is None
    replacement = folder / "robot2_en_portrait.mp4"
    shutil.copyfile(movie, replacement)
    assert production.observe(folder, replacement, "en") is None
    timeline = folder / "timeline_en.json"
    timeline.write_text(json.dumps(dict(duration=4, shots=[dict(start=0), dict(start=0.5)])))
    assert production.observe(folder, movie, "en") is None
    timeline.unlink()
    (folder / "animation.json").write_text(json.dumps(dict(shots=[{}, {}])))
    assert production.observe(folder, movie, "en") is None
    runner.assert_not_called()


def test_skip_fake_or_untrusted_file(tmp_path, runner, monkeypatch):
    factory = Mock()
    monkeypatch.setattr(projects, "Versions", factory)
    fake = tmp_path / "animation_zh.mp4"
    fake.write_bytes(b"mock")
    assert production.observe(tmp_path, fake, "zh") is None
    outside = tmp_path / "untitled"
    outside.write_bytes(b"\x00\x00\x00\x1cftyp")
    link = tmp_path / "robot2_portrait.mp4"
    link.symlink_to(outside)
    assert production.observe(tmp_path, link, "zh") is None
    factory.assert_not_called()
    runner.assert_not_called()


def test_director_respects_qa_voice_and_no_llm(reviewed_stub_media, movie, tmp_path, runner, monkeypatch, capsys):
    from vagent import delivery
    from vagent.episode import director, voice_review

    folder = tmp_path / "episode"
    folder.mkdir()
    board = folder / "storyboard.json"
    board.write_text(json.dumps(dict(title="sample", shots=[dict(id=1, start=0)])))
    (folder / "timeline.json").write_text("{}")
    out = folder / "robot2/robot2_portrait.mp4"
    out.parent.mkdir()
    shutil.copyfile(movie, out)
    monkeypatch.setattr(director.configmod, "load", dict)
    monkeypatch.setattr(director, "scaffold_episode", lambda *a, **kw: dict(storyboard_path=board))
    monkeypatch.setattr(director, "_run_python_module", lambda *a, **kw: SimpleNamespace(returncode=0))
    monkeypatch.setattr(voice_review, "check", lambda *_: None)
    monkeypatch.setattr(director, "generate_manim_sky_script", lambda *a, **kw: {})
    check = dict(ok=False, attempts=1, repairs=[], errors=["blocked"])
    monkeypatch.setattr(director, "run_qa_self_heal", lambda *a, **kw: check)
    monkeypatch.setattr(director, "write_publish_notes", lambda *a, **kw: folder / "notes")
    finalize = Mock(return_value=[tmp_path / "delivery"])
    monkeypatch.setattr(delivery, "finalize", finalize)

    def produce(tts="final"):
        return director.run_autonomous_director("sample", folder, langs=("zh",), tts=tts, use_llm=False)

    with pytest.raises(RuntimeError, match="blocked"):
        produce()
    check["ok"] = True
    assert produce("fast")["evolution"] == {}
    runner.assert_not_called()
    finalize.assert_not_called()
    assert produce()["evolution"]["zh"]["run"] == "r1"
    assert runner.call_args.args[0] == tmp_path
    assert runner.call_args.kwargs == dict(mode="rules", movie=out, shot="", goal="")
    finalize.assert_called_once_with(folder, movies={"zh": out})

    runner.side_effect = ValueError("private message")
    result = produce()
    assert result["archived"] and result["evolution"] == {}
    assert finalize.call_count == 2
    log = capsys.readouterr().err
    assert "ValueError" in log and "private message" not in log


def test_series_preview_and_candidate_after_checks(tmp_path, monkeypatch):
    import numpy as np
    import soundfile
    from vagent.animation import refine, series_cache, series_render, series_review
    from vagent.qa import motion_review, video_review
    from vagent.qa.v2 import prop_preflight

    build = tmp_path / "build"
    build.mkdir()
    soundfile.write(build / "mix.wav", np.full((48000, 2), 0.1), 48000)
    monkeypatch.setattr(series_review, "_mux", lambda silent, wav, target, job: target.touch())
    screening = Mock(return_value={"ok": True, "status": "passed"})
    monkeypatch.setattr(video_review, "ensure_video_review", screening)
    monkeypatch.setattr(series_render, "_version", lambda *_: "stable")
    monkeypatch.setattr(series_render, "_source", lambda *_: "scene")
    monkeypatch.setattr(
        series_render, "plan",
        lambda *_: dict(frames=24, samples=list(range(24)), profile=dict(fps=24, width=1280, height=720)),
    )
    rehearsal = Mock()
    monkeypatch.setattr(refine, "automatic", rehearsal)
    monkeypatch.setattr(series_cache, "render", lambda *a, **kw: None)
    monkeypatch.setattr(series_render, "_compose", lambda folder, job, wav, temp: temp.touch())
    monkeypatch.setattr(prop_preflight, "gate", lambda *a, **kw: None)
    monkeypatch.setattr(motion_review, "prepare", lambda *a: None)
    calls = []
    monkeypatch.setattr(motion_review, "write_checks", lambda *a, **kw: calls.append("qa"))
    monkeypatch.setattr(
        production, "observe", lambda p, out, lang: calls.append((lang, out, out.is_file()))
    )
    series_render.produce(tmp_path, {}, preview=True)
    rehearsal.assert_called_once_with(tmp_path, {})
    screening.assert_not_called()
    assert not calls
    with pytest.raises(ValueError, match="静音审看"):
        series_render.produce(tmp_path, {})
    assert not calls
    series_render.record_review(tmp_path, {}, "表演可读")
    path = series_render.produce(tmp_path, {})
    assert path == build / "series/candidate.mp4"
    screening.assert_called_once()
    rehearsal.assert_called_once()
    assert calls == ["qa", ("zh", path, True)]


def test_animation_observes_only_final_output_after_existing_checks(tmp_path, monkeypatch):
    from vagent.animation import board, render, viewer
    from vagent.qa import motion_review

    plan = board.plan_story("A fox smiled.")
    (tmp_path / "build").mkdir()
    calls = []
    monkeypatch.setattr(motion_review, "prepare", lambda *a: None)
    monkeypatch.setattr(motion_review, "write_checks", lambda *a, **kw: calls.append("qa"))
    monkeypatch.setattr(viewer, "write_viewer", lambda *a: None)
    monkeypatch.setattr(render, "prepare", lambda *a: dict(duration=1, subs=[]))
    monkeypatch.setattr(render, "_preview", lambda *a: [])
    monkeypatch.setattr(render, "mix", lambda *a: None)
    monkeypatch.setattr(render, "_webgl", lambda *a, **kw: None)
    monkeypatch.setattr(render, "_first_frame", lambda stage, cover: cover.touch())
    monkeypatch.setattr(render, "_mux", lambda stage, mix, cover, temp, board: temp.touch())
    monkeypatch.setattr(render, "verify", lambda *a: {})
    monkeypatch.setattr(
        production, "observe", lambda p, out, lang: calls.append((lang, out, out.is_file()))
    )
    render.produce(plan, tmp_path, preview=True)
    assert not calls
    result = render.produce(plan, tmp_path)
    assert calls == ["qa", ("en", result, True)]
