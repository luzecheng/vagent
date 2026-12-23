"""Exercise delivery through the real director and queue, with tiny local render stand-ins."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vagent import delivery
from vagent.episode import director, series, voice_review


ZH = "第1集：测试\n第一篇。"
EN = "Episode 1: Test title\nFirst story."


@pytest.fixture
def production(reviewed_stub_media, monkeypatch):
    state = SimpleNamespace(rendered=[], fail=None, finalize=Mock(wraps=delivery.finalize))

    def scaffold(script, folder, **kwargs):
        folder.mkdir(parents=True, exist_ok=True)
        board = folder / "storyboard.json"
        board.write_text(json.dumps(dict(title="测试", shots=[dict(id=1, narration=script)])))
        return dict(storyboard_path=board)

    def render(module, args, **kwargs):
        folder = Path(args[0])
        language = args[args.index("--lang") + 1]
        for lang in (("zh", "en") if language == "all" else (language,)):
            tag = "" if lang == "zh" else "_en"
            if module == "story.render":
                (folder / f"timeline{tag}.json").write_text("{}")
                continue
            assert module == "robotfilm.robot_story"
            state.rendered.append(lang)
            if state.fail == lang:
                raise RuntimeError("render failed")
            media = folder / "robot2/derivatives"
            media.mkdir(parents=True, exist_ok=True)
            movie = media.parent / f"robot2{tag}_portrait.mp4"
            movie.write_bytes(lang.encode())
            meta = dict(
                source_mp4="../" + movie.name, highlight_mp4=lang + ".mp4",
                covers=[lang + "a.png", lang + "b.png"], hook_line=f"hook {lang}",
                start=1, end=21, duration=20, full_text="script",
            )
            for name in [meta["highlight_mp4"], *meta["covers"]]:
                (media / name).write_bytes(b"media")
            (media / f"highlight_meta_{lang}.json").write_text(json.dumps(meta))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(director.configmod, "load", dict)
    monkeypatch.setattr(director, "scaffold_episode", scaffold)
    monkeypatch.setattr(director, "_align_supplied_en_script", lambda *_: dict(
        title_en="Test title", shots=[dict(id=1, narration_en="First story.", label_en="Test")]
    ))
    monkeypatch.setattr(director, "_run_python_module", render)
    monkeypatch.setattr(voice_review, "check", lambda folder: None)
    monkeypatch.setattr(director, "generate_manim_sky_script", lambda *a, **kw: {})
    monkeypatch.setattr(director, "run_qa_self_heal", lambda *a, **kw: dict(ok=True, attempts=1, repairs=[]))
    monkeypatch.setattr(delivery, "_check_movie", lambda *a: None)
    monkeypatch.setattr(delivery, "finalize", state.finalize)
    return state


def test_single_episode_automatically_delivers_only_requested_language(production, tmp_path):
    folder = tmp_path / "single"
    result = director.run_autonomous_director(ZH, folder, langs=("en",), en_script_text=EN)
    archived = tmp_path / "制作工程/single"
    orig_movie = folder / "robot2/robot2_en_portrait.mp4"
    archived_movie = archived / "robot2/robot2_en_portrait.mp4"
    production.finalize.assert_called_once_with(folder, movies={"en": orig_movie})
    assert not folder.exists() and archived.is_dir()
    assert result["archived"] and result["folder"] == str(archived)
    assert result["outputs"] == [str(archived_movie)] and archived_movie.is_file()
    public, = map(Path, result["deliveries"])
    assert sorted(p.name for p in public.iterdir()) == ["发布文案.md", "视频.mp4"]
    assert (public / "视频.mp4").read_bytes() == b"en"
    notes = archived / "publish_notes.md"
    notes.write_text("editor's own copy")
    director.write_publish_notes(archived, title_zh="改", title_en="Changed", derivatives={})
    assert notes.read_text() == "editor's own copy"


def test_previews_incomplete_translations_and_failed_renders_skip_delivery(production, tmp_path):
    director.run_autonomous_director(ZH, tmp_path / "preview", langs=("zh",), tts="fast", archive=True)
    director.run_autonomous_director(ZH, tmp_path / "fallback", use_llm=False)
    production.fail = "en"
    with pytest.raises(RuntimeError, match="render failed"):
        director.run_autonomous_director(ZH, tmp_path / "failed", en_script_text=EN)
    production.finalize.assert_not_called()


def test_director_refuses_symlinked_project_and_failed_preflight(production, tmp_path, monkeypatch):
    target = tmp_path / "real"
    target.mkdir()
    link = tmp_path / "alias"
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="单集项目目录"):
        director.run_autonomous_director(ZH, link, langs=("zh",))
    assert not list(target.iterdir())
    monkeypatch.setattr(director, "run_qa_self_heal", lambda *a, **kw: dict(
        ok=False, attempts=1, repairs=[], errors=["blocked"]
    ))
    with pytest.raises(RuntimeError, match="blocked"):
        director.run_autonomous_director(ZH, target, langs=("zh",))
    assert not production.rendered
    production.finalize.assert_not_called()


def test_series_waits_for_both_languages_and_delivers_the_correct_copy(production, tmp_path):
    series.run_series(ZH, tmp_path, english=EN, plan=True, archive=True)
    assert not production.rendered
    production.fail = "en"
    series.run_series(ZH, tmp_path, english=EN, retries=0)
    production.finalize.assert_not_called()
    production.fail = None
    state = series.run_series(ZH, tmp_path, english=EN)
    assert production.rendered == ["zh", "en", "en"]
    assert set(production.finalize.call_args.kwargs["movies"]) == {"zh", "en"}
    folder, = map(Path, state["deliveries"]["01_测试"])
    assert {p.name for p in folder.iterdir()} == {"中文版.mp4", "英文版.mp4", "发布文案.md"}
    assert (folder / "中文版.mp4").read_bytes() == b"zh"
    assert (folder / "英文版.mp4").read_bytes() == b"en"
    combined = (folder / "发布文案.md").read_text()
    zh, en = combined.split("## English Version", 1)
    assert "hook zh" in zh and "hook en" not in zh
    assert "Test title" in en and "hook en" in en and "hook zh" not in en
    series.run_series(ZH, tmp_path, english=EN)
    production.finalize.assert_called_once()


def test_series_archive_only_revisits_selected_finished_episodes(production, tmp_path, monkeypatch):
    from vagent.qa import video_review

    second = "第2集：续篇\n第二篇。"
    series.run_series(ZH + "\n" + second, tmp_path, langs=("zh",))
    production.finalize.reset_mock()
    check = Mock(side_effect=AssertionError("archive of an existing release attempted a fresh review"))
    monkeypatch.setattr(video_review, "ensure_video_review", check)
    series.run_series(second, tmp_path, langs=("zh",), archive=True)
    check.assert_not_called()
    production.finalize.assert_called_once()
    assert production.finalize.call_args.args[0] == tmp_path / "02_续篇"
    assert production.rendered == ["zh", "zh"]


def test_series_retries_failed_delivery_without_rendering_again(production, tmp_path):
    production.finalize.side_effect = OSError("copy failed")
    with pytest.raises(OSError, match="copy failed"):
        series.run_series(ZH, tmp_path, langs=("zh",), retries=3)
    job = json.loads((tmp_path / "series.json").read_text())["jobs"]["01_zh"]
    assert job["status"] == "done" and job["delivery_pending"]
    production.finalize.side_effect = None
    series.run_series(ZH, tmp_path, langs=("zh",), plan=True)
    production.finalize.assert_called_once()
    state = series.run_series(ZH, tmp_path, langs=("zh",))
    assert production.rendered == ["zh"] and production.finalize.call_count == 2
    assert "delivery_pending" not in state["jobs"]["01_zh"]


def test_series_review_outage_does_not_retry_production(production, tmp_path, monkeypatch):
    from vagent.qa import video_review

    check = Mock(side_effect=video_review.VideoReviewError("待审片"))
    monkeypatch.setattr(video_review, "ensure_video_review", check)
    with pytest.raises(video_review.VideoReviewError, match="待审片"):
        series.run_series(ZH, tmp_path, langs=("zh",), retries=3)
    assert production.rendered == ["zh"] and check.call_count == 1
    assert json.loads((tmp_path / "series.json").read_text())["jobs"]["01_zh"]["delivery_pending"]
    production.finalize.assert_not_called()
    check.side_effect = None
    series.run_series(ZH, tmp_path, langs=("zh",))
    assert production.rendered == ["zh"] and check.call_count == 2
    production.finalize.assert_called_once()
