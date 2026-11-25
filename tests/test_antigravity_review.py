import json
import subprocess

import pytest

from vagent.antigravity_review import ReviewBridgeError, _json_from_text, episode_package, review


def test_json_from_text_accepts_fenced_or_prefixed_json():
    assert _json_from_text("log line\n```json\n{\"findings\": []}\n```") == {"findings": []}


def test_review_normalises_cli_response(monkeypatch):
    class Completed:
        returncode = 0
        stdout = json.dumps({"status": "ok", "summary": "清晰", "findings": [], "patches": []})
        stderr = ""

    seen = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["kwargs"] = kwargs
        return Completed()

    monkeypatch.setattr("vagent.antigravity_review.shutil.which", lambda _: "/usr/bin/gemini")
    monkeypatch.setattr("vagent.antigravity_review.subprocess.run", fake_run)
    result = review({"episode": "demo", "shots": []}, timeout_s=12)
    assert result["provider"] == "antigravity-cli"
    assert result["status"] == "ok"
    assert "--mode" in seen["cmd"]
    assert "plan" in seen["cmd"]
    assert "--model" not in seen["cmd"]
    assert seen["cmd"][seen["cmd"].index("--print-timeout") + 1] == "12s"
    assert "--approval-mode" not in seen["cmd"]
    assert seen["kwargs"]["timeout"] == 12
    assert seen["kwargs"]["stdin"] is subprocess.DEVNULL


def test_review_rejects_non_object_model_output(monkeypatch):
    class Completed:
        returncode = 0
        stdout = "[]"
        stderr = ""

    monkeypatch.setattr("vagent.antigravity_review.shutil.which", lambda _: "/usr/bin/gemini")
    monkeypatch.setattr("vagent.antigravity_review.subprocess.run", lambda *a, **k: Completed())
    with pytest.raises(ReviewBridgeError, match="顶层必须是对象"):
        review({"shots": []})


def test_episode_package_collects_existing_review_artifacts(tmp_path):
    episode = tmp_path / "episode"
    review_dir = episode / "robot2" / "review"
    review_dir.mkdir(parents=True)
    (episode / "storyboard.json").write_text('{"shots": [{"id": 1}]}', encoding="utf-8")
    (review_dir / "diagram_plan_zh.json").write_text('{"shots": []}', encoding="utf-8")
    package = episode_package(episode)
    assert package["storyboard"]["shots"][0]["id"] == 1
    assert package["diagram_plan"] == {"shots": []}
    assert package["language"] == "zh"


def test_local_heuristic_review_checks_labels():
    from vagent.antigravity_review import local_heuristic_review
    pkg = {
        "storyboard": {
            "shots": [
                {"id": 1, "diagram_zh": {"labels": ["A", "B"]}},
                {"id": 2, "diagram_zh": {"labels": ["A", "B", "C"]}},
            ]
        },
        "language": "zh",
    }
    result = local_heuristic_review(pkg)
    assert result["provider"] == "local-heuristic"
    assert len(result["findings"]) == 1
    assert result["findings"][0]["shot_id"] == 2
