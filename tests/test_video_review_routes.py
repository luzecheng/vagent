"""Release entry points must require video review before archiving a master."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vagent import delivery
from vagent.animation import cli as animation
from vagent.animation.v2 import workflow
from vagent.episode import director, voice_review
from vagent.qa import video_review
from vagent.studio import production


@pytest.fixture
def routes(monkeypatch, tmp_path):
    monkeypatch.delenv("VAGENT_REVIEW_RENDER_ONLY", raising=False)
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "agy")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_STRICT", "0")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_AGENT_FIX", "1")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_ROUNDS", "4")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_CLEAN_PASSES", "3")
    report = dict(
        status="passed", ok=True, provider="agy", rounds=[{}, {}, {}],
        consecutive_clean_passes=3, clean_passes_required=3, md_path="review.md",
    )
    review = Mock(return_value=report)
    finalize = Mock(return_value=[tmp_path / "delivery"])
    monkeypatch.setattr(video_review, "ensure_video_review", review)
    monkeypatch.setattr(video_review, "run_video_review_loop", Mock(side_effect=AssertionError("unexpected model call")))
    monkeypatch.setattr(delivery, "finalize", finalize)
    return review, finalize


def animation_master(folder):
    folder.mkdir(exist_ok=True)
    movie = folder / "animation_en.mp4"
    movie.write_bytes(b"synthetic")
    (folder / "rendered.json").write_text(json.dumps({"lang": "en", "movie": movie.name}))
    (folder / "review.json").write_text(json.dumps({"file": movie.name, "preview": False}))
    (folder / "publish_notes.md").write_text("# Title\n\nPublish this episode.")
    return movie


@pytest.fixture
def episode(monkeypatch, tmp_path):
    board = tmp_path / "storyboard.json"
    board.write_text(json.dumps({"title": "test", "shots": [{"id": 1}]}))
    (tmp_path / "timeline.json").write_text("{}")
    movie = tmp_path / "robot2/robot2_portrait.mp4"
    movie.parent.mkdir()
    movie.write_bytes(b"synthetic")
    monkeypatch.setattr(director.configmod, "load", dict)
    monkeypatch.setattr(director, "scaffold_episode", Mock(return_value=dict(storyboard_path=board)))
    monkeypatch.setattr(director, "_run_python_module", Mock(return_value=SimpleNamespace(returncode=0)))
    monkeypatch.setattr(voice_review, "check", Mock())
    monkeypatch.setattr(director, "generate_manim_sky_script", Mock(return_value={}))
    monkeypatch.setattr(director, "run_qa_self_heal", Mock(return_value=dict(ok=True, attempts=1, repairs=[])))
    monkeypatch.setattr(director, "write_publish_notes", Mock(return_value=tmp_path / "notes"))
    monkeypatch.setattr(production, "observe", Mock(return_value=None))
    return movie


@pytest.mark.parametrize("use_llm", [True, False])
def test_director_review_failure_stops_delivery(tmp_path, monkeypatch, routes, episode, use_llm):
    review, finalize = routes
    monkeypatch.setattr(video_review, "is_real_mp4", lambda movie: True)
    review.side_effect = video_review.VideoReviewError("review required: vagent video-review")
    if use_llm:
        video_review.run_video_review_loop.side_effect = review.side_effect
    with pytest.raises(video_review.VideoReviewError, match="vagent video-review"):
        director.run_autonomous_director("sample", tmp_path, langs=("zh",), use_llm=use_llm)
    assert review.call_args.args == (tmp_path, episode, "zh")
    assert review.call_args.kwargs["allow_model"] is use_llm
    assert review.call_args.kwargs["agent_fix"] is use_llm
    finalize.assert_not_called()
    production.observe.assert_not_called()


def test_director_accepts_existing_review_without_llm(tmp_path, routes, episode):
    review, finalize = routes
    result = director.run_autonomous_director("sample", tmp_path, langs=("zh",), use_llm=False)
    review.assert_called_once()
    assert review.call_args.kwargs["allow_model"] is False
    assert result["video_review"]["zh"]["status"] == "passed"
    production.observe.assert_called_once_with(tmp_path, episode, "zh", allow_model=False)
    finalize.assert_called_once_with(tmp_path, movies={"zh": episode})


def test_director_incomplete_translation_is_not_a_release(tmp_path, routes, episode):
    review, finalize = routes
    result = director.run_autonomous_director("sample", tmp_path, use_llm=False)
    assert result["outputs"] == [str(episode)]
    assert not result["archived"]
    review.assert_not_called()
    finalize.assert_not_called()


def test_animation_disabled_provider_still_requires_evidence(tmp_path, monkeypatch, routes):
    review, finalize = routes
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "off")
    movie = animation_master(tmp_path)
    review.side_effect = video_review.VideoReviewError("missing evidence: vagent video-review")
    with pytest.raises(video_review.VideoReviewError, match="vagent video-review"):
        animation._deliver(tmp_path, movie)
    finalize.assert_not_called()
    review.side_effect = None
    animation._deliver(tmp_path, movie)
    assert review.call_args.args == (tmp_path, movie, "en")
    assert review.call_args.kwargs["provider"] == "off"
    finalize.assert_called_once_with(tmp_path, movies={"en": movie})


def test_batch_review_failure_keeps_render_and_reports_nonzero(tmp_path, monkeypatch, routes, capsys):
    review, finalize = routes
    queue = tmp_path / "jobs.yaml"
    queue.write_text("jobs:\n  - {folder: first, phase: film}\n  - {folder: second, phase: film}\n")
    monkeypatch.setattr(workflow, "run", lambda folder, *a, **kw: animation_master(folder))
    review.side_effect = [video_review.VideoReviewError("needs fix: vagent video-review"), review.return_value]
    assert animation.run(SimpleNamespace(operation="batch", manifest=queue, preview=False)) == 1
    assert "vagent video-review" in capsys.readouterr().err
    assert [row["status"] for row in json.loads(queue.with_suffix(".results.json").read_text())] == ["ok", "ok"]
    assert (tmp_path / "first/animation_en.mp4").is_file()
    assert review.call_args.kwargs["max_rounds"] == 4
    assert review.call_args.kwargs["clean_passes_required"] == 3
    second = tmp_path / "second"
    finalize.assert_called_once_with(second, movies={"en": second / "animation_en.mp4"})


def test_review_rerender_never_reviews_or_releases(tmp_path, monkeypatch, routes, episode):
    review, finalize = routes
    monkeypatch.setenv("VAGENT_REVIEW_RENDER_ONLY", "1")
    animation._deliver(tmp_path, animation_master(tmp_path))
    result = director.run_autonomous_director("sample", tmp_path, langs=("zh",))
    assert result["outputs"] == [str(episode)]
    assert not result["archived"] and not result["deliveries"]
    review.assert_not_called()
    production.observe.assert_not_called()
    finalize.assert_not_called()


@pytest.mark.parametrize("outcome", ["unavailable", "error", "needs_fix", "passed"])
def test_animation_runs_review_and_reuses_only_current_evidence(tmp_path, monkeypatch, outcome):
    """Exercise the actual loop and persisted decision, substituting only media and model I/O."""
    movie = animation_master(tmp_path)
    monkeypatch.delenv("VAGENT_REVIEW_RENDER_ONLY", raising=False)
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "agy")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_AUTO_FIX", "0")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_AGENT_FIX", "0")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_ROUNDS", "3")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_CLEAN_PASSES", "2")
    finalize = Mock()
    monkeypatch.setattr(delivery, "finalize", finalize)
    monkeypatch.setattr(video_review, "_verified_info", lambda movie: dict(duration_s=2, has_audio=True))
    watch = Mock(return_value=dict(
        verdict="pass", flaws=[], audio_sync_ok=True, motion_smooth_ok=outcome != "needs_fix",
    ))
    if outcome == "error":
        watch.side_effect = video_review.VideoReviewError("review interrupted")
    adapter = None if outcome == "unavailable" else SimpleNamespace(name="agy", watch=watch)
    select = Mock(return_value=adapter)
    monkeypatch.setattr(video_review, "resolve_video_review_adapter", select)

    if outcome == "passed":
        animation._deliver(tmp_path, movie)
        finalize.assert_called_once_with(tmp_path, movies={"en": movie})
        assert watch.call_count == 2
        monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "off")
        animation._deliver(tmp_path, movie)
        assert finalize.call_count == 2
        finalize.reset_mock()
        movie.write_bytes(b"replacement")
    with pytest.raises(video_review.VideoReviewError, match="vagent video-review"):
        animation._deliver(tmp_path, movie)
    select.assert_called_once()
    finalize.assert_not_called()
