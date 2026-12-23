"""Exercise the full loop with actual decoded media and independent role responses."""

from pathlib import Path
import shutil
import subprocess

import pytest

from vagent.studio import crew, projects as pr, service, screening, judgment


pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg required")


def _clip(file, black=False, sound=False):
    src = "color=c=black" if black else "testsrc2"
    src += (":size" if black else "=size") + "=192x108:r=24:d=1"
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", src]
    if sound:
        cmd.extend(["-f", "lavfi", "-i", "sine=frequency=430:sample_rate=48000:d=1"])
    subprocess.run([*cmd, "-c:v", "libx264", str(file)], check=True)


@pytest.fixture
def film(tmp_path, monkeypatch):
    monkeypatch.setattr(crew, "available", lambda: False)
    monkeypatch.setenv("VAGENT_CREW_START", "off")
    monkeypatch.setenv("VAGENT_EVOLUTION", "rules")
    p = tmp_path / "Curly-E01"
    p.mkdir()
    pr.save(
        p / "animation.json",
        dict(
            title="照片",
            series="curly",
            fps=24,
            duration=1,
            shots=[dict(id="s1", start=0, text="他跳起来，发现黑点", action="jump", beat="payoff")],
        ),
    )
    _clip(p / "animation_zh.mp4", sound=True)
    return p


def op(p, name, **params):
    return service.call(p.parent, name, dict(project=p.name, **params))


def args(result):
    return {k: result[k] for k in ("source", "version", "run")}


def _crew(monkeypatch, choice="candidate", goal=5):
    seen = {}
    monkeypatch.setattr(crew, "available", lambda: True)

    def answer(role, context):
        seen[role] = context
        opinion = None
        if role in ("critic", "verifier"):
            assert context["images"] and "handoff" not in context and "memory" not in context
            opinion = dict(
                choice=(
                    ("original" if choice == "original" else "revise") if role == "critic" else choice
                ),
                reason="照片边缘与黑点同时可见",
                tradeoff="牺牲了背景",
                scores=dict(goal=4 if role == "critic" else goal, story=4, composition=5, rhythm=4),
            )
        patches = [dict(shot="s1", patch=dict(zoom=1.18), reason="看清黑点")] if role == "editor" else []
        return dict(
            summary=role,
            patches=patches,
            findings=[],
            judgment=opinion,
            image_count=len(context.get("images", [])),
            backend="test",
        )

    monkeypatch.setattr(crew, "consult", answer)
    return seen


def episode_two(p):
    other = p.with_name("Curly-E02")
    other.mkdir()
    shutil.copyfile(p / "animation.json", other / "animation.json")
    return other


def test_independent_trial_goal_memory_feedback_and_adopt(film, monkeypatch):
    seen = _crew(monkeypatch)
    source = film / "animation_zh.mp4"
    original = screening.digest(source)
    r = op(film, "evolve", mode="ai", goal="看清黑点")
    assert list(seen) == ["director", "critic", "editor", "verifier"]
    assert list(seen["editor"]["handoff"]) == ["director", "critic"]
    assert all(c["goal"] == "看清黑点" and c["tools"] for c in seen.values())
    assert {s["version"] for s in r["samples"]["verifier"]} == {"original", "candidate"}
    assert r["decision"]["choice"] == "candidate" and r["decision"]["status"] == "recommend"
    assert r["before"]["sha256"] == original != r["after"]["sha256"]
    assert r["after"]["audio"]["present"] and not r["decision"]["release"]
    assert op(film, "cycle")["run"] == r["run"]
    assert op(film, "open")["version"] == "base" and screening.digest(source) == original
    other = episode_two(film)

    def recall(goal):
        return op(other, "proposal", goal=goal)["shots"][0]["memory"]

    assert recall("看清黑点")[0]["origin"] == "ai" and not recall("突出动作")
    assert op(other, "evolve", goal="看清黑点", mode="rules")["edit"]["origin"] == "memory"
    with pytest.raises(ValueError):
        op(film, "feedback", **args(r), shot="s1", reason="invalid", verdict="ai_preferred")
    feedback = op(film, "feedback", **args(r), shot="s1", reason="希望保留全景", verdict="rejected")
    assert feedback["origin"] == "human" and not recall("看清黑点")
    assert service.call(film.parent, "forget", {"id": feedback["id"]})["forgotten"]
    assert recall("看清黑点")
    new = op(film, "adopt", **args(r))
    assert new["version"] != "base" and op(film, "open")["board"]["shots"][0]["zoom"] == 1.18
    with pytest.raises(ValueError, match="更新"):
        op(film, "adopt", **args(r))
    assert screening.digest(source) == original


@pytest.mark.parametrize(
    "choice,goal,status",
    [
        ("original", 5, "keep"),
        ("revise", 4, "revise"),
        ("candidate", 2, "revise"),
        ("abstain", 5, "needs_review"),
    ],
)
def test_judgment_can_reject_real_trial(film, monkeypatch, choice, goal, status):
    _crew(monkeypatch, choice, goal)
    r = op(film, "evolve", mode="ai")
    assert r["decision"]["status"] == status
    assert r["decision"]["technical"] == "stable"
    rows = service.call(film.parent, "memories", {})["records"]
    assert [x["verdict"] for x in rows] == (["ai_declined"] if choice == "original" else [])


def test_automatic_recover_black_clip_no_fake_approval(film):
    _clip(film / "bad.mp4", black=True)
    initial = op(film, "open")
    current = op(
        film, "edit", source=initial["source"], parent="base", shot="s1", patch={"clip": "bad.mp4"}
    )
    render = op(film, "render")
    r = op(film, "cycle")
    assert render["evolution"]["run"] == r["run"]
    assert r["mode"] == "rules" and r["decision"]["technical"] == "verified"
    assert r["before"]["shots"][0]["black_frames"] == 24 and r["after"]["shots"][0]["black_frames"] == 0
    assert r["decision"]["choice"] == "abstain" and not r["decision"]["release"]
    assert op(film, "open")["version"] == current["version"]
    assert not service.call(film.parent, "memories", {})["records"]
    shutil.copy(film / "animation_zh.mp4", film / "bad.mp4")
    with pytest.raises(ValueError, match="替换"):
        op(film, "adopt", **args(r))


def test_technical_learning_and_receipt_integrity(film):
    service.call(
        film.parent,
        "lesson",
        dict(lesson=dict(name="拍黑点", terms=["黑点"], field="zoom", min=1.12, description="突出细节")),
    )
    r = op(film, "evolve")
    assert r["limitations"] and r["decision"]["technical"] == "verified"
    assert r["edit"]["patch"] == dict(zoom=1.12) and r["learned"]
    assert op(film, "proposal")["shots"][0]["memory"][0]["technical"]
    Path(r["path"]).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="证据"):
        op(film, "adopt", **args(r))
    with pytest.raises(ValueError):
        op(film, "cycle", run="../outside")
    with pytest.raises(ValueError, match="视觉模型"):
        op(film, "evolve", mode="ai")


def test_plan_repair_never_claims_release(tmp_path):
    p = tmp_path / "plan"
    p.mkdir()
    pr.save(
        p / "storyboard.json",
        dict(
            title="弹跳",
            fps=24,
            duration=1,
            shots=[dict(id="s1", start=0, text="跳起"), dict(id="s2", start=0.25, text="静止")],
        ),
    )
    r = op(p, "evolve", mode="rules")
    assert r["kind"] == "animatic" and not r["before"]["audio"]["present"]
    assert r["edit"]["patch"] == dict(frames=9)
    assert r["after"]["frames"] == r["before"]["frames"] + 3
    assert r["decision"]["technical"] == "verified" and not r["decision"]["release"]


def test_failure_cannot_hide_a_new_defect():
    issue = dict(shot="s1", code="black_frame", level="warning")
    before = dict(audio={"present": True}, issues=[issue])
    edit = dict(shot="s1", target="black_frame")
    for after in [
        before,
        dict(audio={"present": False}, issues=[]),
        dict(audio={"present": True}, issues=[dict(issue, shot="s2")]),
    ]:
        d = judgment.decide("cut", before, after, edit, {}, [])
        assert d["technical"] == "failed" and not d["can_adopt"]


def test_rationale_must_fit_the_actual_frames():
    labels = [{"frame": 95}, {"frame": 117}, {"frame": 138}]
    for reason, cost in [
        ("第4帧黑点离开了", "照片更清楚"),
        ("照片被裁切", "照片被裁切"),
        ("原片的边缘完整而且可以辨认，原片的边缘完整而且可以辨认", "黑点略小"),
    ]:
        assert not judgment.supported(dict(reason=reason, tradeoff=cost), labels)
    assert judgment.supported(dict(reason="第138帧能看清相纸四边", tradeoff="黑点更小"), labels)


def test_reject_conflict_and_prior_failure():
    edit = dict(shot="s", patch={"zoom": 1.1})
    samples = [dict(shot="s", version=k, frame=0) for k in ("original", "candidate")]
    base = dict(audio={"present": False}, issues=[])
    error = dict(shot="", code="missing_audio", level="error")
    broken = dict(base, issues=[error])
    d = judgment.decide("cut", broken, broken, edit, {}, samples)
    assert not d["can_adopt"] and d["technical"] != "failed"

    def opinion(choice):
        return dict(
            judgment=dict(choice=choice, reason="边缘完整", tradeoff="黑点较小", scores={"goal": 5})
        )

    for initial, final in [("abstain", "candidate"), ("revise", "original")]:
        result = judgment.decide(
            "cut", base, base, edit, dict(critic=opinion(initial), verifier=opinion(final)), samples
        )
        assert result["choice"] == "abstain"
    r = judgment.decide(
        "cut",
        broken,
        base,
        edit,
        dict(critic=opinion("original"), verifier=opinion("original")),
        samples,
    )
    assert r["choice"] == "abstain"


def test_failed_parameter_is_not_repeated(film, monkeypatch):
    _crew(monkeypatch, choice="original")
    first = op(film, "evolve", mode="ai")
    second = op(film, "evolve", mode="ai")
    assert first["edit"]["patch"] == dict(zoom=1.18)
    assert not second["edit"] or second["edit"]["patch"].get("zoom") != 1.18
    sheet = op(film, "frames", run=first["run"])
    assert Path(sheet["path"]).read_bytes()[:2] == b"\xff\xd8"
    assert sheet["samples"] == first["samples"]["verifier"]
    times = [s["frame"] for s in sheet["samples"] if s["version"] == "original"]
    assert times == sorted(times)


def test_auto_server_lifetime(monkeypatch):
    from unittest.mock import Mock
    from vagent.studio import local_model

    monkeypatch.delenv("VAGENT_CREW_ADAPTER", raising=False)
    monkeypatch.delenv("VAGENT_CREW_START", raising=False)
    monkeypatch.setattr(crew, "available", Mock(side_effect=[False, True, True]))
    monkeypatch.setattr(local_model, "_installed", lambda: "/test/ollama")
    server = Mock()
    server.poll.return_value = None
    factory = Mock(return_value=server)
    monkeypatch.setattr(local_model.subprocess, "Popen", factory)
    with pytest.raises(RuntimeError):
        with local_model.vision("auto") as enabled:
            assert enabled
            raise RuntimeError("stop")
    assert factory.call_args.kwargs["env"]["OLLAMA_NO_CLOUD"] == "1"
    assert factory.call_args.kwargs["env"]["OLLAMA_HOST"] == "127.0.0.1:11434"
    server.terminate.assert_called_once()
    with local_model.vision("ai") as enabled:
        assert enabled
    factory.assert_called_once()
