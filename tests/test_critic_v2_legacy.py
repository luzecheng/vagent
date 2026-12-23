"""Legacy critic regressions, including a real low-frame-rate boundary and missing picture."""

import json
import shutil
import subprocess

import pytest

from vagent.qa import critic, semantic
from vagent.qa.eval import evaluate, markdown


def test_gold_flip_does_not_change_a_prediction():
    comparison = {"comparison": {"alignment": "mismatch"}}
    report = {"semantic_audit": {"render_judgments": [
        {"shot_id": 1, "status": "verified", "details": comparison},
    ], "design_findings": []}}
    results = [evaluate(report, {"cases": [{"shot_id": 1, "expected": label, "design_expected": label}]})
               for label in ("aligned", "mismatch")]
    assert [r["case_results"][0]["predicted_render"] for r in results] == ["mismatch", "mismatch"]
    assert [r["render_semantics"]["accuracy_on_scored"] for r in results] == [0, 1]
    assert results[0]["render_semantics"]["false_positive"] == 1
    assert results[1]["design_semantics"]["false_negative"] == 1
    assert results[1]["design_semantics"]["false_positive"] == 0


def test_review_unknown_or_missing_alignment_does_not_score():
    report = {"semantic_audit": {"render_judgments": [
        {"shot_id": 1, "status": "verified"},
        {"shot_id": 2, "status": "needs_review", "alignment": "mismatch"},
        {"shot_id": 3, "status": "verified", "alignment": "partial"},
        {"shot_id": 4, "status": "verified", "alignment": "aligned"},
        {"shot_id": 5, "status": "verified", "alignment": "mismatch"},
    ], "design_findings": [], "design_covered_shots": []}}
    dataset = {"cases": [{"shot_id": i, "expected": "mismatch", "design_expected": "aligned"}
                         for i in range(1, 6)]}
    result = evaluate(report, dataset)
    render = result["render_semantics"]
    assert render["abstained"] == 3 and render["false_negative"] == 1
    assert render["recall"] == .5 and render["end_to_end_recall"] == .2
    assert render["false_positive_rate"] is None
    assert result["design_semantics"]["accuracy"] is None
    assert "N/A" in markdown(result)


def test_language_token_en_and_english_only_fallback(tmp_path):
    zh = tmp_path / "timeline.json"
    en = tmp_path / "timeline_en.json"
    zh.write_text('{"lang":"zh"}')
    assert critic._timeline(tmp_path, tmp_path / "scene_presentation.mp4")[0] == "zh"
    with pytest.raises(FileNotFoundError):
        critic._timeline(tmp_path, tmp_path / "lesson_en_portrait.mp4")
    en.write_text('{"lang":"en"}')
    assert critic._timeline(tmp_path, tmp_path / "lesson_EN_portrait.mp4")[:2] == ("en", en)
    assert critic._timeline(tmp_path, tmp_path / "scene.mp4", "en")[1] == en
    zh.unlink()
    assert critic._timeline(tmp_path, tmp_path / "route_b_threejs_webgl.mp4")[:2] == ("en", en)


def test_shot_language_and_explicit_source_priority():
    board = {"shots": [{"id": 1, "narration": "一", "narration_en": "One"}, {"id": 2, "narration": "二"}]}
    timeline = {"shots": [{"id": "1", "narration": "changed"}, {"id": "2", "narration": "Two"}]}
    shots = critic._shots(board, timeline, "en")
    assert [s["source_text"] for s in shots] == ["One", "Two"]
    assert [s["source_text"] for s in critic._shots(board, timeline, "zh")] == ["一", "二"]


def test_design_issue_uses_exact_shot_id():
    issues = [{"message": "镜头 10 缺图"}, {"message": "镜头 11 缺图"},
              {"shot_id": "1", "message": "镜头 10"}]
    findings = semantic.design_findings([{"id": 1}, {"id": 10}], {"review": {"issues": issues}}, None)
    assert [f["shot_id"] for f in findings] == [10, None, 1]


def test_ollama_preserves_alignment_and_reports_the_actual_frame(monkeypatch):
    adapter = semantic.OllamaVisionAdapter("fixture")
    results = iter([("", {"visible_objects": ["chair"]}), ("", {"alignment": "mismatch"})])
    monkeypatch.setattr(adapter, "_call", lambda *_: next(results))
    decision = adapter.judge(semantic.VisualRequest(1, 1., "table", "", {}, {}, ["first", "last"]))
    assert decision.alignment == "mismatch"
    assert decision.details["evaluated_frame"] == "last"


def _media(path, *args):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("Needs ffmpeg and ffprobe")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", *args, str(path)], check=True)


def test_english_only_movie_timestamps_do_not_cross_cut(tmp_path):
    movie = tmp_path / "lesson_en.mp4"
    _media(movie, "-i", "testsrc2=s=64x64:r=4:d=2", "-c:v", "libx264")
    shots = [{"id": 1, "start": 0, "end": 1, "narration": "One"},
             {"id": 2, "start": 1, "end": 2, "narration": "Two"}]
    (tmp_path / "storyboard.json").write_text(json.dumps({"shots": shots}))
    timeline = tmp_path / "timeline_en.json"
    timeline.write_text(json.dumps({"shots": shots, "duration": 2, "lang": "en"}))
    reviews = tmp_path / "reviewed.json"
    reviews.write_text(json.dumps({"judgments": [{"shot_id": 1, "status": "verified", "alignment": "mismatch"}]}))
    report = critic.critique(tmp_path, movie, vision_json=reviews)
    assert report["language"] == "en" and report["inputs"]["timeline"] == str(timeline.resolve())
    first, second = report["semantic_audit"]["render_judgments"]
    assert first["alignment"] == "mismatch" and second["alignment"] == "unknown"
    assert first["frame_times_s"] == [.25, .75] and first["timestamp_s"] == .75
    assert second["frame_times_s"] == [1.25, 1.75] and second["timestamp_s"] == 1.75
    assert not set(first["frame_paths"]) & set(second["frame_paths"])
    assert "mismatch" in critic.markdown(report)

    # First request at 0.125s lands at 0.25s. The second lands exactly on a cut.
    shots[0]["end"] = shots[1]["start"] = .5
    timeline.write_text(json.dumps({"shots": shots, "duration": 2, "lang": "en"}))
    first, second = critic.critique(tmp_path, movie)["semantic_audit"]["render_judgments"]
    assert first["frame_times_s"] == [.25]
    assert second["frame_times_s"][0] == .5


def test_audio_only_clip_omits_frame_analysis(tmp_path):
    movie = tmp_path / "audio.mp4"
    _media(movie, "-i", "sine=duration=1", "-c:a", "aac")
    (tmp_path / "storyboard.json").write_text('{"shots":[{"id":1,"start":0,"end":1}]}')
    (tmp_path / "timeline.json").write_text('{"duration":1}')
    report = critic.critique(tmp_path, movie)
    assert "file_integrity" in {f["category"] for f in report["findings"]}
    assert "frame_similarity" not in report["deterministic_checks"]["checks_run"]
    assert report["semantic_audit"]["render_judgments"][0]["timestamp_s"] is None
    assert critic._video_stream({"streams": [{"codec_type": "video", "disposition": {"attached_pic": 1}}]}) is None
