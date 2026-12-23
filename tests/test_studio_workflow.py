import json

import pytest

from vagent.studio.workflow import StudioRunner


def test_studio_workflow_records_state_and_resumes(tmp_path):
    calls = []

    def producer(text, out):
        calls.append("produce")
        (out / "clip.mp4").write_bytes(b"mp4")

    def critic(out, videos):
        calls.append("critic")
        (out / "quality_critic_clip.json").write_text("{}", encoding="utf-8")

    first = StudioRunner(tmp_path, max_retries=1).run("短稿。", producer, critic)
    assert first.status == "complete"
    assert calls == ["produce", "critic"]
    second = StudioRunner(tmp_path, max_retries=1).run("短稿。", producer, critic)
    assert second.status == "complete"
    assert calls == ["produce", "critic"]
    state = json.loads((tmp_path / "studio_state.json").read_text())
    assert state["attempts"] == {"produce": 1, "critic": 1}


def test_studio_retries_once_and_records_error(tmp_path):
    attempts = []

    def producer(text, out):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("transient")
        (out / "clip.mp4").write_bytes(b"mp4")

    def critic(out, videos):
        (out / "quality_critic_clip.json").write_text("{}", encoding="utf-8")

    task = StudioRunner(tmp_path, max_retries=1).run("短稿。", producer, critic)
    assert task.status == "complete"
    assert len(task.errors) == 1
    assert task.errors[0]["stage"] == "produce"


def test_drafts_never_count_as_production(tmp_path):
    cache = tmp_path / ".vagent-studio" / "zh" / "cache"
    cache.mkdir(parents=True)
    (cache / "cut.mp4").write_bytes(b"draft")
    seen = []

    def review(out, videos):
        seen.extend(videos)
        (out / "quality_critic_clip.json").write_text("{}")

    task = StudioRunner(tmp_path).run("稿件", lambda text, out: (out / "clip.mp4").write_bytes(b"film"), review)
    assert seen == [tmp_path / "clip.mp4"]
    assert "clip.mp4" in task.artifacts and not any(".vagent-studio" in p for p in task.artifacts)


def _recording_stages(calls):
    def produce(text, out):
        calls.append("produce")
        (out / "clip.mp4").write_text(text)

    def review(out, videos):
        calls.append("critic")
        assert videos == [out / "clip.mp4"]
        (out / "quality_critic_clip.json").write_text(json.dumps({"source": videos[0].read_text()}))

    return produce, review


def test_new_script_does_not_reuse_other_scripts_video_or_review(tmp_path):
    calls = []
    stages = _recording_stages(calls)
    first = StudioRunner(tmp_path).run("A", *stages)
    second = StudioRunner(tmp_path).run("B", *stages)
    assert first.task_id != second.task_id and second.status == "complete"
    assert calls == ["produce", "critic", "produce", "critic"]
    assert (tmp_path / "clip.mp4").read_text() == "B"
    assert json.loads((tmp_path / "quality_critic_clip.json").read_text()) == {"source": "B"}


@pytest.mark.parametrize("filename,expected", [
    ("clip.mp4", ["produce", "critic"]),
    ("quality_critic_clip.json", ["critic"]),
])
@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_repair_only_invalidated_stages_even_without_retry_budget(tmp_path, filename, expected, damage):
    calls = []
    stages = _recording_stages(calls)
    runner = StudioRunner(tmp_path, max_retries=0)
    runner.run("A", *stages)
    for _ in range(2):
        calls.clear()
        path = tmp_path / filename
        if damage == "missing":
            path.unlink()
        else:
            path.write_text("B" if filename.endswith(".mp4") else '{"source": "B"}')
        task = runner.run("A", *stages)
        assert calls == expected
        assert task.completed == ["produce", "critic"] and task.status == "complete"
        assert (tmp_path / "clip.mp4").read_text() == "A"
        assert json.loads((tmp_path / "quality_critic_clip.json").read_text()) == {"source": "A"}


def test_unrelated_clips_and_reports_do_not_satisfy_a_stage(tmp_path):
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "cover.mp4").write_bytes(b"cover")
    (tmp_path / "old.mp4").write_bytes(b"other")
    (tmp_path / "quality_critic_old.json").write_text("{}")
    calls = []
    task = StudioRunner(tmp_path).run("A", *_recording_stages(calls))
    assert calls == ["produce", "critic"] and task.status == "complete"
    assert "old.mp4" not in task.artifacts and "quality_critic_old.json" not in task.artifacts
    assert (tmp_path / "old.mp4").read_bytes() == b"other"


@pytest.mark.parametrize("missing", ["produce", "critic"])
def test_no_op_stage_cannot_claim_previous_outputs(tmp_path, missing):
    produce, critic = _recording_stages([])
    runner = StudioRunner(tmp_path, max_retries=0)
    runner.run("A", produce, critic)
    with pytest.raises(FileNotFoundError):
        runner.run("B", (lambda *_: None) if missing == "produce" else produce,
                   (lambda *_: None) if missing == "critic" else critic)
    state = json.loads((tmp_path / "studio_state.json").read_text())
    assert state["status"] == "failed" and state["current_stage"] == missing


def test_partial_outputs_from_failed_stage_do_not_bypass_retry_limit(tmp_path):
    calls = []

    def fail(text, out):
        calls.append(text)
        (out / "clip.mp4").write_bytes(b"partial")
        raise RuntimeError("render failed")

    runner = StudioRunner(tmp_path, max_retries=0)
    with pytest.raises(RuntimeError, match="render failed"):
        runner.run("A", fail, lambda *_: None)
    with pytest.raises(RuntimeError, match="exhausted retries"):
        runner.run("A", fail, lambda *_: None)
    assert calls == ["A"]
    assert json.loads((tmp_path / "studio_state.json").read_text())["status"] == "failed"


def test_reports_cover_every_final_in_each_part(tmp_path):
    def produce(text, out):
        for name in ("part1", "part2"):
            folder = out / name
            folder.mkdir()
            (folder / "en.mp4").write_bytes(b"en")
            (folder / "zh.mp4").write_bytes(b"zh")

    reviewed = []

    def review(folder, videos):
        reviewed.append(folder.name)
        assert [v.name for v in videos] == ["en.mp4", "zh.mp4"]
        for video in videos:
            (folder / f"quality_critic_{video.stem}.json").write_text("{}")
            (folder / f"quality_critic_{video.stem}.md").write_text("Reviewed")

    runner = StudioRunner(tmp_path)
    runner.run("A", produce, review)
    runner.run("A", produce, review)
    assert reviewed == ["part1", "part2"]
    (tmp_path / "part2" / "quality_critic_zh.md").unlink()
    runner.run("A", produce, review)
    assert reviewed == ["part1", "part2"] * 2


def test_matching_legacy_task_without_output_hashes_is_rebuilt_once(tmp_path):
    calls = []
    stages = _recording_stages(calls)
    runner = StudioRunner(tmp_path, max_retries=0)
    runner.run("script", *stages)
    state = json.loads(runner.state_path.read_text())
    del state["stage_outputs"]
    runner.state_path.write_text(json.dumps(state))
    runner.run("script", *stages)
    runner.run("script", *stages)
    assert calls == ["produce", "critic"] * 2
