"""Small decoded deliveries and the production-independent V2 gate."""
from copy import deepcopy
import json
import shutil
import subprocess

import pytest

from vagent import cli
from vagent.qa.v2 import engine, repair
from vagent.qa.v2.events import Intent, from_board
from vagent.qa.v2.media import digest
from vagent.qa.v2.project import read


def save(path, obj):
    path.write_text(json.dumps(obj), encoding="utf8")


def clip(path, damaged=False, audio=True):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Requires FFmpeg")
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
           "color=red:size=96x54:rate=12:duration=1"]
    if audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=sample_rate=16000:d=1", "-c:a", "aac"]
    if damaged:
        cmd += ["-vf", "drawbox=c=black:t=fill:enable='eq(n,5)'"]
    subprocess.run([*cmd, "-c:v", "libx264", "-pix_fmt", "yuv420p", path], check=True)


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    root = tmp_path_factory.mktemp("review")
    clip(root/"clean.mp4")
    clip(root/"bad.mp4", damaged=True)
    clip(root/"mute.mp4", audio=False)
    return root


def board():
    return dict(movie="animation_zh.mp4", fps=12, width=96, height=54, duration=1,
                shots=[dict(id="a", start=0, text="red light", critic_events=[
                    dict(id="red", signal="pixels.red", threshold=.8, min_frames=6, dimension_id=22)]),
                       dict(id="b", start=.5, text="second light", critic_events=[
                           dict(id="next", signal="pixels.red", threshold=.8, min_frames=6)])],
                critic_relations=[dict(id="delay", left="red", right="next", min_delay=6, max_delay=6)])


@pytest.fixture
def project(tmp_path, files):
    root = tmp_path/"original"
    root.mkdir()
    shutil.copyfile(files/"clean.mp4", root/"animation_zh.mp4")
    save(root/"rendered.json", board())
    save(root/"review.json", {"sha256": digest(root/"animation_zh.mp4")})
    return root


def targets(report, name):
    return [r for r in report["checks"] if r["type"] == name]


def test_inline_obligations_are_independent_and_idempotent():
    full = from_board(Intent(), board())
    assert full.events[1].scene_id == "b"
    assert from_board(full, board()) == full
    full.events[0].threshold = .2
    with pytest.raises(ValueError, match="Conflicting"):
        from_board(full, board())


def test_delivery_and_shot_mapping(project, files):
    r = engine.audit(project, files/"bad.mp4", reference=project/"animation_zh.mp4")
    assert r["status"] == "blocked" and not r["delivery_bound"]
    assert len(r["dimensions"]) == 25 and r["dimensions"][1]["verdict"] == "unknown"
    assert r["shot_obligations"][0]["event_ids"] == ["red"]
    delta, = targets(r, "picture_difference")
    assert delta["repair_scope"] == {"frames": [5, 6], "shots": ["a"]}
    assert delta["start_time"] == pytest.approx(5/12, abs=1e-6)
    assert delta["confidence"] is None and delta["evidence"][0]["max_mae"] > 12
    assert [x["verdict"] for x in targets(r, "event")] == ["fail", "pass"]
    assert targets(r, "event_order")[0]["verdict"] == "unknown"
    tasks = repair.plan(r)["tasks"]
    assert [t["intervals"] for t in tasks if t["action"] == "restore_plates"] == [[[5, 6]]]
    assert targets(r, "silent_track") and targets(r, "delivery_binding")
    assert targets(engine.audit(project, files/"mute.mp4"), "missing_audio")


def test_missing_observations_and_clock_drift(project):
    event = dict(id="jump", scene_id="a", signal="jump.cue", threshold=.5, dimension_id=19)
    report = engine.audit(project, intent={"events": [event]})
    assert report["delivery_bound"] and "jump" not in report["observations"]
    assert report["dimensions"][18]["execution"] == "incomplete"
    assert targets(report, "event_order")[0]["verdict"] == "pass"
    with pytest.raises(ValueError, match="clock"):
        engine.audit(project, intent={"fps": 30})
    save(project/"rendered.json", dict(board(), fps=24))
    report = engine.audit(project)
    assert not report["observations"]
    assert all(r["verdict"] == "unknown" for r in targets(report, "event"))
    with pytest.raises(ValueError, match="different storyboard"):
        engine.audit(project, intent={"board_sha256": "00"*32})


def test_plugin_failures_do_not_erase_results(project):
    def crash(*args):
        raise RuntimeError("private exception context")
    report = engine.audit(project, plugins=[crash, lambda *args: [{}]])
    assert [r["verdict"] for r in targets(report, "plugin")] == ["error", "error"]
    assert len(report["observations"]) == 2 and targets(report, "silent_track")
    assert "private exception" not in json.dumps(report)
    assert len(report["plugins"]) == 2
    with pytest.raises(ValueError, match="plugins"):
        repair.repair(project, project.parent/"rerun", report)


def test_cli_read_only_and_strict(monkeypatch, project, tmp_path):
    monkeypatch.setattr(cli, "load_env_file", lambda: pytest.fail("No environment file access"))
    out = tmp_path/"run"
    argv = ["critic-v2", str(project), "--out", str(out)]
    assert cli.main([*argv, "--strict"]) == 1
    assert read(out/"report.json")["status"] == "blocked"
    assert (out/"report.md").exists() and read(out/"plan.json")["auto_promote"] is False
    assert cli.main(argv) == 2
    assert cli.main(["critic-v2", str(project), "--repair"]) == 2
    assert cli.main(["critic-v2", str(project), "--out", str(tmp_path/"log")]) == 0


def test_retry_policy_and_immutable_master(project, files, tmp_path):
    source = project/"animation_zh.mp4"
    old = digest(source)
    report = engine.audit(project, files/"bad.mp4", reference=source)

    def timeout(root, stage, spans):
        assert spans == [(5, 6)] and stage.parent == tmp_path/"runs"
        raise TimeoutError("retry")

    result = repair.repair(project, tmp_path/"runs", report, max_attempts=2, executor=timeout)
    assert len(result["attempts"]) == 2 and result["status"] == "failed"
    assert not result["promoted"] and old == digest(source)
    with pytest.raises(ValueError, match="journal"):
        repair.repair(project, tmp_path/"runs", report)
    with pytest.raises(ValueError, match="outside"):
        repair.repair(project, project/"runs", report)
    with pytest.raises(ValueError, match="Maximum"):
        repair.repair(project, tmp_path/"other", report, max_attempts=3)
    with pytest.raises(ValueError, match="master"):
        repair._target_spans(report, "changed")


def test_candidate_requires_positive_recheck_and_same_sources(project, files):
    master = project/"animation_zh.mp4"
    before = engine.audit(project, files/"bad.mp4", reference=master)
    after = engine.audit(project, reference=master)
    assert "candidate_gate" in repair.compare(before, after)["reasons"]
    # Remove simulated defects, then isolate the independent comparison safeguards.
    after["checks"] = [r for r in after["checks"] if r["verdict"] == "pass"]
    after["findings"] = []
    assert "prior_failure_not_rechecked" in repair.compare(before, after)["reasons"]
    before["checks"] = [r for r in before["checks"] if r["type"] != "silent_track"]
    assert repair.compare(before, after)["repair_verified"]
    assert not repair.compare(dict(before, plugins=["custom"]), after)["repair_verified"]
    changed = deepcopy(after)
    changed["sources"]["rendered.json"] = "other"
    changed["checks"] = [r for r in changed["checks"] if not r.get("event_id")]
    targets(changed, "picture_difference")[0]["evidence"][0]["sha256"] = "changed"
    rejected = repair.compare(before, changed)
    assert {"events_not_verified", "missing_picture_recheck", "changed_sources"} <= set(rejected["reasons"])


@pytest.mark.parametrize("data", [
    dict(events=[dict(id="a", signal="p", threshold=0, op="rise", scene_id=1)]),
    dict(events=[dict(id="a", signal="p", threshold=0, roi=[1,0,0,1], scene_id=1)]),
    dict(relations=[dict(id="b", left="a", right="a")]),
    dict(allow_hold=[[3, 2]]),
])
def test_malformed_contract(data):
    with pytest.raises(ValueError):
        Intent.model_validate(data)
