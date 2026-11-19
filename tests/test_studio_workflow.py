import json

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
