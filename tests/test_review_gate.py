"""Regression tests for the delivery boundary, using real audio/video and no live models."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

from vagent import cli, delivery
from vagent.qa import review_evidence as evidence, video_review as review

PASS = dict(verdict="pass", flaws=[], audio_sync_ok=True, motion_smooth_ok=True)


def generate(path, *, color="blue", audio="sine=frequency=440"):
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
               f"color={color}:s=96x64:r=24"]
    if audio:
        command += ["-f", "lavfi", "-i", audio, "-c:a", "aac"]
    subprocess.run([*command, "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


@pytest.fixture
def project(tmp_path, monkeypatch):
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        pytest.skip("requires FFmpeg")
    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW", "off")
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_STRICT", "0")
    monkeypatch.delenv("VAGENT_REVIEW_RENDER_ONLY", raising=False)
    root = tmp_path / "output/Animation-Studio/demo"
    root.mkdir(parents=True)
    generate(root / "animation_zh.mp4")
    (root / "animation.json").write_text('{"title":"test"}')
    (root / "publish_notes.md").write_text("正式发布文案")
    return root


def submit(root, capsys, lang="zh", change=None):
    args = ["video-review", str(root), "--lang", lang]
    capsys.readouterr()
    assert cli.main([*args, "--template"]) == 0
    form = json.loads(capsys.readouterr().out)
    rows = form["rounds"]
    assert len(rows) == 2
    for row, (ts, image, sound) in zip(rows, [
        (0.1, "蓝色背景铺满整个画面", "开头出现连续的单音"),
        (0.8, "片尾没有额外画面或黑边", "末尾音高平稳且未中断"),
    ], strict=True):
        row.update(**PASS, reviewer="tester", timestamp_s=ts, picture=image, sound=sound)
    if change:
        change(form)
    path = root / "observations.json"
    path.write_text(json.dumps(form))
    return cli.main([*args, "--submit", str(path)])


def blocked(root):
    with pytest.raises(ValueError, match="video-review"):
        delivery.finalize(root)
    assert not (root.parents[1] / "视频成品").exists()


def test_offline_replay_is_never_delivery_evidence(project, capsys):
    root = project
    blocked(root)
    assert not (root / "build").exists()
    replay = root / "fixture.json"
    replay.write_text(json.dumps([PASS, PASS]))
    assert cli.main(["video-review", str(root), "--review-json", str(replay)]) == 0
    assert "仅供离线" in capsys.readouterr().out
    assert (root / "build/video_review_replay_zh.json").is_file()
    blocked(root)
    assert submit(root, capsys) == 0
    assert review.ensure_video_review(root, root / "animation_zh.mp4", "zh", allow_model=False)["ok"]
    dest, = delivery.finalize(root)
    assert (dest / "视频.mp4").read_bytes() == (root / "animation_zh.mp4").read_bytes()


@pytest.mark.parametrize("change", [
    lambda f: f.update(movie_sha256="0"*64),
    lambda f: f.update(lang="en"),
    lambda f: f.update(stage="preview"),
    lambda f: f["rounds"].pop(),
    lambda f: f["rounds"].__setitem__(1, f["rounds"][0]),
    lambda f: f["rounds"][1].update(timestamp_s=99),
    lambda f: f["rounds"][0].update(sound=""),
    lambda f: f["rounds"][1].update(audio_sync_ok=False),
    lambda f: f["rounds"][1].update(verdict="fix"),
])
def test_incomplete_or_contradictory_observations_never_release(project, capsys, change):
    assert submit(project, capsys, change=change) != 0
    blocked(project)


def test_changed_master_and_edited_report_are_rejected(project, capsys):
    movie = project / "animation_zh.mp4"
    assert submit(project, capsys) == 0
    original = movie.read_bytes()
    generate(movie, color="red")
    blocked(project)
    movie.write_bytes(original)
    record = project / "build/video_review_zh.json"
    data = json.loads(record.read_text())
    data["rounds"][1]["motion_smooth_ok"] = False
    record.write_text(json.dumps(data))
    blocked(project)


def test_language_checks_are_all_or_nothing(project, capsys):
    shutil.copyfile(project / "animation_zh.mp4", project / "animation_en.mp4")
    assert submit(project, capsys) == 0
    blocked(project)
    shutil.copyfile(project / "build/video_review_zh.json", project / "build/video_review_en.json")
    blocked(project)
    assert submit(project, capsys, lang="en") == 0
    folder, = delivery.finalize(project)
    assert {p.name for p in folder.iterdir()} == {"中文版.mp4", "英文版.mp4", "发布文案.md"}


@pytest.mark.parametrize("audio", [None, "anullsrc=r=48000:cl=stereo"])
def test_missing_or_silent_soundtrack_cannot_count_as_reviewed(project, audio):
    generate(project / "animation_zh.mp4", audio=audio)
    adapter = SimpleNamespace(name="gemini", watch=lambda *a, **k: pytest.fail("unexpected provider"))
    with pytest.raises(review.VideoReviewError, match="音轨"):
        review.run_video_review_loop(project, adapter=adapter)
    blocked(project)


@pytest.mark.parametrize("failure", ["exception", "unavailable", "corrupt", "changed", "no-rerender"])
def test_recheck_failure_replaces_earlier_success(project, capsys, failure):
    assert submit(project, capsys) == 0
    movie = project / "animation_zh.mp4"
    assert delivery.finalize(project, dry_run=True)
    calls = []

    def inspect(path, **kwargs):
        calls.append(kwargs["round_index"])
        if failure == "exception":
            raise RuntimeError("synthetic outage")
        if failure == "changed":
            generate(path, color="red")
        if failure == "corrupt":
            return {}
        return dict(PASS, verdict="fix", flaws=[
            dict(timestamp_s=0.2, problem="bad audio", fix="align", severity="high")
        ])

    adapter = SimpleNamespace(name="gemini", watch=inspect)
    if failure == "unavailable":
        assert review.run_video_review_loop(project, provider="off")["status"] == "unavailable"
    elif failure == "no-rerender":
        result = review.run_video_review_loop(
            project, adapter=adapter, auto_fix=True, rerender=False,
            repair_fn=lambda *a: [dict(file="config", setting="gain", value=1, reason="mix")])
        assert result["status"] == "needs_fix" and calls == [1]
    else:
        with pytest.raises(review.VideoReviewError):
            review.run_video_review_loop(project, adapter=adapter)
        assert calls == [1]
    assert movie.is_file()
    report = json.loads((project / "build/video_review_zh.json").read_text())
    assert not report["ok"] and report["status"] != "passed"
    assert "synthetic outage" not in str(report)
    blocked(project)


def test_repair_requires_two_fresh_approvals(project):
    movie = project / "animation_zh.mp4"
    responses = iter([PASS, dict(PASS, verdict="fix", flaws=[
        dict(timestamp_s=0.1, problem="wrong frame", fix="rerender", severity="high")
    ]), PASS, PASS])
    adapter = SimpleNamespace(name="gemini", watch=lambda *a, **k: next(responses))

    def redo(folder, path, lang):
        generate(path, color="red")
        return path

    report = review.run_video_review_loop(
        project, adapter=adapter, auto_fix=True, max_rounds=4, rerender_fn=redo,
        repair_fn=lambda *a: [dict(file="scene", setting="color", value="red", reason="wrong frame")])
    hashes = [r["movie_sha256"] for r in report["rounds"]]
    assert hashes[0] == hashes[1] != hashes[2] == hashes[3]
    assert evidence.require_video_review(project, movie, "zh")["consecutive_clean_passes"] == 2
    assert delivery.finalize(project, dry_run=True)


def test_cleanup_command_cannot_bypass_missing_approval(project):
    script = Path(__file__).resolve().parents[1] / "skill/make-video/clean_output.py"
    for flags in ([], ["--go"], ["--go", "--no-clean"]):
        run = subprocess.run([sys.executable, str(script), str(project), *flags], capture_output=True, text=True)
        assert run.returncode != 0 and "video-review" in run.stderr
    assert not (project.parents[1] / "视频成品").exists()


def test_large_proxy_preserves_frame_clock_and_sound(project):
    movie = project / "animation_zh.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i",
                    "testsrc2=s=128x96:r=30", "-f", "lavfi", "-i", "sine=frequency=600", "-t", "3",
                    "-c:v", "libx264", "-c:a", "aac", str(movie)], check=True)
    proxy = review.prepare_review_proxy(movie, project, max_bytes=1)
    assert proxy != movie
    streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                                  "-of", "json", str(proxy)]))["streams"]
    assert streams[0]["nb_frames"] == "90" and streams[0]["avg_frame_rate"] == "30/1"
    assert streams[1]["codec_type"] == "audio" and abs(float(streams[1]["duration"]) - 3) < 0.04


def test_repair_threshold_never_silently_changes_low_priority_items(project):
    result = review.run_video_review_loop(
        project, auto_fix=True, min_severity="critical",
        adapter=SimpleNamespace(name="gemini", watch=lambda *a, **kw: dict(PASS, verdict="fix", flaws=[
            dict(timestamp_s=0.2, severity="low", problem="caption", fix="move")])),
        repair_fn=lambda *a: pytest.fail("below automatic repair threshold"))
    assert result["status"] == "needs_fix"
    blocked(project)


def test_higher_minimum_applies_to_templates_and_direct_delivery(project, capsys, monkeypatch):
    assert submit(project, capsys) == 0
    capsys.readouterr()
    monkeypatch.setenv("VAGENT_VIDEO_REVIEW_CLEAN_PASSES", "3")
    blocked(project)
    assert cli.main(["video-review", str(project), "--template"]) == 0
    template = json.loads(capsys.readouterr().out)
    assert len(template["rounds"]) == 3
    assert cli.main(["video-review", str(project), "--template", "--clean-passes", "2"]) != 0


def test_active_review_excludes_delivery_and_another_review(project, capsys):
    assert submit(project, capsys) == 0
    with evidence.review_lock(project):
        with pytest.raises(ValueError, match="正在执行"):
            delivery.finalize(project)
        with pytest.raises(evidence.VideoReviewError, match="正在执行"):
            review.run_video_review_loop(project, provider="off")
    assert not (project.parents[1] / "视频成品").exists()
    assert delivery.finalize(project, dry_run=True)


@pytest.mark.parametrize("stage", ["preview", "final"])
def test_local_review_has_shot_checks_for_both_viewings(project, stage):
    rows = evidence.template(project / "animation_zh.mp4", "zh", stage, None)["rounds"]
    for row in rows:
        for detail in ("同一物体", "落脚", "黑边", "切头", "提前入镜", "无法确认"):
            assert detail in row["watch_for"]
    assert rows[0]["watch_for"] != rows[1]["watch_for"]


@pytest.mark.parametrize(("category", "problem", "fix"), [
    ("action_logic", "被推开的石块没有压住蹄子", "在推石前展示卡住蹄子的同一块石头"),
    ("foot_contact", "身体转了半圈，四只脚没有挪动", "让支撑脚承重，其他脚依次迈步"),
    ("reveal", "主角发现洞口前，背景已露出洞口", "揭晓前调整遮挡和机位"),
    ("framing", "角色转头时被意外切头", "跟随动作抬高机位"),
    ("visual_glitch", "画面底部出现黑边", "补齐地面覆盖"),
])
def test_visible_staging_problem_overrides_smooth_pass(project, capsys, category, problem, fix):
    # Simulate a reviewer marking playback smooth while still reporting a visible flaw.
    def flag(form):
        form["rounds"][1]["flaws"] = [dict(timestamp_s=0.8, category=category, problem=problem, fix=fix)]

    assert submit(project, capsys, change=flag) == 2
    report = json.loads((project / "build/video_review_zh.json").read_text())
    assert report["status"] == "needs_fix" and report["consecutive_clean_passes"] == 0
    assert report["rounds"][-1]["flaws"][0]["category"] == category
    blocked(project)


@pytest.mark.parametrize("option", ["--auto-fix", "--agent-fix"])
def test_offline_replay_cannot_repair_production(project, option):
    replay = project / "fixture.json"
    replay.write_text(json.dumps([PASS, PASS]))
    assert cli.main(["video-review", str(project), "--review-json", str(replay), option]) == 1
    assert not (project / "build").exists()


def test_declared_motion_measurements_must_match_the_approved_edit(project, capsys):
    from vagent.qa import motion

    movie = project / "animation_zh.mp4"
    board = dict(shots=[dict(id="a", text="举起球拍")], fps=24)
    metrics = {key: dict(limit=1, ranges=[[0, 24]]) for key in ("joint_gap", "angle_error", "length_error")}
    plan = dict(version=1, fps=24, frames=24,
                checks=[dict(id="racket", lesson="joined_prop", shots=["a"], metrics=metrics)])
    (project / "animation.json").write_text(json.dumps(board))
    (project / "motion_plan.json").write_text(json.dumps(plan))
    assert submit(project, capsys) == 0
    (project / "build/motion_review.json").write_text('{"status":"pass"}')
    with pytest.raises(ValueError, match="动作实测"):
        delivery.finalize(project, dry_run=True)
    signals = dict(racket={key: [0] * 24 for key in metrics})
    motion.record(project, board, plan, movie, signals, frames=24, fps=24)
    assert delivery.finalize(project, dry_run=True)
    generate(movie, audio="sine=frequency=880")
    assert submit(project, capsys) == 0
    with pytest.raises(ValueError, match="动作实测"):
        delivery.finalize(project, dry_run=True)
