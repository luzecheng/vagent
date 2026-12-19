"""Exercise the shot refinement loop offline, including PNG evidence and saved decisions."""

from contextlib import contextmanager
from pathlib import Path
import time
from types import SimpleNamespace

from PIL import Image
import pytest

from vagent.animation import proofs, refine, series, series_render
from vagent.animation.v2.cache import save
from vagent.studio import crew, local_model, visual_memory, visual_team


def _project(tmp_path, key="curly"):
    project = tmp_path / "Animation-Studio" / key
    path = series.create(project, key, 11, title="追帽子")
    board = series.read(path)
    board.update(duration=1, premise="帽子被风吹走，伙伴们伸手拦住它。")
    for i, shot in enumerate(board["shots"]):
        shot.update(
            start=i * 3 / board["fps"],
            bridge="接住画右飞来的帽子",
            motion="quiet",
            text=["风吹起帽檐", "伸手去抓", "两人一起伸手", "帽子落在手上"][i],
            result=["帽子飞起", "扑空", "两只手接触", "相视而笑"][i],
        )
    save(path, board)
    (project / "scene.blend").write_bytes(b"first scene")
    return project, board


@pytest.fixture
def studio(monkeypatch):
    """Substitute only Blender and model inference. Keep the real comparison and memory."""
    state = SimpleNamespace(
        available=True,
        calls=[],
        votes=["candidate", "candidate"],
        performance="keep",
        camera="revise",
        degrade=False,
        serving=False,
    )

    @contextmanager
    def vision(mode):
        assert mode == "auto" and not state.serving
        state.serving = True
        try:
            yield state.available
        finally:
            state.serving = False

    def render(project, directory, job, shot, frames, width, patch, remaining):
        assert remaining() > 0 and not state.serving
        output = directory / "plates"
        output.mkdir(parents=True)
        rows = []
        for frame in frames:
            row = dict(frame=frame, shot=shot)
            for i, layer in enumerate(proofs.LAYERS):
                image = Image.new("RGB", (width, width * 9 // 16), "#303030")
                x = frame + round(80 * patch.get("lens", 1))
                if not (state.degrade and patch and layer == "final"):
                    image.paste((200, 200, 180 + i * 20), (x, 30, x + 90, 150))
                row[layer] = output / f"f{frame:06d}_{layer}.png"
                image.save(row[layer])
            rows.append(row)
        return rows

    def inspect(role, *, samples, goal, memory, focus, baseline=None, reverse=None):
        assert state.serving
        state.calls.append((role, focus, reverse, memory))
        verdict, patch = "keep", {}
        if role == "verifier":
            assert not memory
            assert [(s["shot"], s["frame"]) for s in samples] == [(b["shot"], b["frame"]) for b in baseline]
            verdict = state.votes[int(reverse)]
            if verdict == "timeout":
                raise TimeoutError()
        elif role == "camera" and state.camera == "revise":
            verdict, patch = "revise", {"lens": 0.95}
        elif role == "performance" and samples[0]["clay"].parent.parent.name != "take-00":
            verdict = state.performance
        return dict(
            role=role,
            layer=focus,
            frame=samples[0]["frame"],
            verdict=verdict,
            patch=patch,
            finding="帽子靠近画面的右边缘。",
            reason="需要看清帽檐与手掌之间的间隙。",
        )

    monkeypatch.setattr(proofs, "render", render)
    monkeypatch.setattr(local_model, "vision", vision)
    monkeypatch.setattr(proofs.shutil, "disk_usage", lambda p: SimpleNamespace(free=8 * 1024**3))
    monkeypatch.setattr(visual_team, "inspect", inspect)
    return state


def test_improvement_rechecks_geometry_and_performance_before_activation(tmp_path, studio):
    project, board = _project(tmp_path)
    version = series_render._version(project, board)
    report = refine.run(project, frames=[6, 8], width=320, rounds=1, activate=True)
    assert report["status"] == "improved" and report["activated"]
    assert report["best"] == "take-01" and report["shot"] == "s03"
    assert [(role, layer, order) for role, layer, order, _ in studio.calls] == [
        ("geometry", "wire", None),
        ("performance", "clay", None),
        ("camera", "final", None),
        ("verifier", "final", False),
        ("verifier", "final", True),
        ("geometry", "wire", None),
        ("performance", "clay", None),
    ]
    assert [d["frame"] for d in report["takes"][1]["differences"]] == [6, 8]
    gallery = Path(report["gallery"])
    assert gallery.is_file() and series.read(gallery.with_name("report.json")) == report
    assert (project / "scene.blend").read_bytes() == b"first scene"
    assert refine.adjustments(project, board, report["source"]) == {"s03": {"lens": 0.95}}
    assert series_render._version(project, board) != version
    (project / "scene.blend").write_bytes(b"restaged")
    assert refine.adjustments(project, board, series_render._source(project, board)) == {}


def test_next_round_builds_on_accepted_take_without_implicit_activation(tmp_path, studio):
    project, _ = _project(tmp_path)
    report = refine.run(project, frames=[7], width=320, rounds=2)
    original, first, second = report["takes"]
    assert first["against"] == original["name"]
    assert second["against"] == first["name"]
    assert first["patch"] == {"lens": 0.95} and second["patch"] == {"lens": 0.9025}
    assert report["best"] == second["name"] and report["status"] == "improved"
    assert not report["activated"] and not (project / refine.ACTIVE).exists()


@pytest.mark.parametrize("problem", ["split", "performance", "timeout", "contrast"])
def test_inconclusive_or_degraded_take_preserves_original(tmp_path, studio, problem):
    project, _ = _project(tmp_path)
    if problem == "split":
        studio.votes[1] = "baseline"
    elif problem == "performance":
        studio.performance = "uncertain"
    elif problem == "timeout":
        studio.votes[1] = "timeout"
    else:
        studio.degrade = True
    report = refine.run(project, frames=[7], width=320, rounds=1, activate=True)
    assert report["status"] == "needs_review" and report["best"] == "take-00"
    assert not report["activated"] and not (project / refine.ACTIVE).exists()
    assert not any(r["source"] == "verifier" for r in visual_memory.history(tmp_path))
    trial = report["takes"][1]
    if problem == "contrast":
        assert trial["differences"][0]["veto"] and not trial["reviews"]
    elif problem == "timeout":
        assert "预算" in report["stop"] and report["phases"][-1]["phase"] == "verifier"
    else:
        assert trial["outcome"] == "unresolved"


def test_rejected_trial_becomes_one_failure_hint_and_never_a_blind_vote(tmp_path, studio):
    project, _ = _project(tmp_path)
    studio.votes = ["baseline", "baseline"]
    first = refine.run(project, frames=[7], width=320, rounds=1, activate=True)
    failures = [r for r in visual_memory.history(tmp_path) if r["category"] == "failure"]
    assert len(failures) == 1 and failures[0]["outcome"] == "rejected"
    assert failures[0]["id"] in first["learned"] and not first["activated"]
    studio.calls.clear()
    second = refine.run(project, frames=[7], width=320, rounds=1)
    assert failures[0]["id"] in second["recall"]
    assert any(failures[0]["finding"] in note for note in studio.calls[0][3])
    assert all(not memory for role, _, _, memory in studio.calls if role == "verifier")
    assert len([r for r in visual_memory.history(tmp_path) if r["category"] == "failure"]) == 1


def test_same_shot_and_same_exposure_for_held_frames(tmp_path, studio):
    project, _ = _project(tmp_path, "wildheart")
    with pytest.raises(ValueError, match="同一次返修"):
        refine.run(project, frames=[5, 6], width=320)
    report = refine.run(project, frames=[3, 4, 5], mode="proof", width=320, trial={"lens": 1.05})
    assert report["shot"] == "s02" and report["requested"] == [3, 4, 5]
    assert report["frames"] == [3, 5]
    assert [[s["frame"] for s in take["samples"]] for take in report["takes"]] == [[3, 5], [3, 5]]
    assert not studio.calls and not report["activated"] and not visual_memory.history(tmp_path)


def test_wrong_frame_from_renderer_stops_before_review(tmp_path, studio, monkeypatch):
    project, _ = _project(tmp_path)
    render = proofs.render

    def offset(*args, **kwargs):
        rows = render(*args, **kwargs)
        rows[0]["frame"] += 1
        return rows

    monkeypatch.setattr(proofs, "render", offset)
    report = refine.run(project, frames=[6], width=320, activate=True)
    assert report["status"] == "needs_review" and not report["activated"]
    assert not studio.calls and not report["takes"]


def test_changed_evidence_blocks_writeback_and_learning(tmp_path, studio, monkeypatch):
    project, _ = _project(tmp_path)
    inspect = visual_team.inspect

    def replace_plate(role, **kwargs):
        opinion = inspect(role, **kwargs)
        if role == "verifier" and kwargs["reverse"]:
            kwargs["samples"][0]["wire"].write_bytes(b"changed")
        return opinion

    monkeypatch.setattr(visual_team, "inspect", replace_plate)
    with pytest.raises(ValueError, match="证据已变更"):
        refine.run(project, frames=[7], width=320, rounds=1, activate=True)
    assert not (project / refine.ACTIVE).exists() and not visual_memory.history(tmp_path)


def test_no_model_cannot_approve_a_director_trial(tmp_path, studio):
    project, _ = _project(tmp_path)
    studio.available = False
    report = refine.run(project, frames=[7], width=320, trial={"lens": 0.95}, activate=True)
    assert report["status"] == "needs_review" and not report["ai"]
    assert not studio.calls and not report["activated"] and not visual_memory.history(tmp_path)


def test_retry_unavailable_then_reuse_only_intact_evidence(tmp_path, studio, monkeypatch):
    project, board = _project(tmp_path)
    monkeypatch.setenv("VAGENT_EVOLUTION", "auto")
    studio.available = False
    refine.automatic(project, board)
    marker = project / refine.ROOT / "automatic.json"
    assert not marker.exists()
    studio.available = True
    refine.automatic(project, board)
    first = series.read(marker)
    assert first["status"] == "improved"
    studio.calls.clear()
    refine.automatic(project, board)
    assert not studio.calls
    folder = marker.parent / first["run"]
    next(folder.glob("take-00/plates/*_wire.png")).write_bytes(b"corrupt")
    studio.camera = "keep"
    refine.automatic(project, board)
    assert studio.calls and series.read(marker)["run"] != first["run"]


def test_clear_and_explicit_choice_survive_automatic_preview(tmp_path, studio, monkeypatch):
    project, board = _project(tmp_path)
    monkeypatch.setenv("VAGENT_EVOLUTION", "auto")
    result = refine.run(project, frames=[7], width=320, rounds=1, activate=True)
    assert result["activated"]
    studio.calls.clear()
    refine.automatic(project, board)
    assert not studio.calls
    assert not refine.clear(project, "s03")["patches"]
    refine.automatic(project, board)
    assert not studio.calls and not refine.adjustments(project, board, result["source"])
    (project / "scene.blend").write_bytes(b"new shot")
    refine.automatic(project, board)
    assert studio.calls


def test_interrupted_blind_review_leaves_checkpoint_without_activation(tmp_path, studio, monkeypatch):
    project, board = _project(tmp_path)
    original = visual_team.inspect

    def stop(role, **kwargs):
        if role == "verifier" and kwargs["reverse"]:
            raise KeyboardInterrupt()
        return original(role, **kwargs)

    monkeypatch.setattr(visual_team, "inspect", stop)
    with pytest.raises(KeyboardInterrupt):
        refine.run(project, frames=[7], width=320, activate=True)
    path = next((project / refine.ROOT).glob("*/report.json"))
    checkpoint = series.read(path)
    assert checkpoint["status"] == "running" and checkpoint["pending"] == "verifier"
    assert len(checkpoint["takes"][1]["reviews"]) == 1
    proofs.verify(path.parent, checkpoint)
    assert not studio.serving and not (project / refine.ACTIVE).exists()
    assert not visual_memory.history(tmp_path)
    monkeypatch.setattr(visual_team, "inspect", original)
    monkeypatch.setattr(proofs, "render", lambda *args: pytest.fail("unexpected re-render"))
    studio.votes = ["baseline", "baseline"]
    result = refine.run(project, frames=[7], width=320, rounds=1, activate=True, resume=checkpoint["run"])
    assert result["run"] != checkpoint["run"] and series.read(path) == checkpoint
    assert all(t["recovered"] for t in result["takes"])
    assert not result["activated"] and result["takes"][1]["outcome"] == "rejected"
    assert [v["verdict"] for v in result["takes"][1]["reviews"]] == ["baseline", "baseline"]


@pytest.mark.parametrize("change", ["source", "frame", "width", "image"])
def test_recovery_refuses_unrelated_proofs(tmp_path, studio, change):
    project, _ = _project(tmp_path)
    previous = refine.run(project, frames=[7], width=320, mode="proof")
    if change == "source":
        (project / "scene.blend").write_bytes(b"replacement")
    if change == "image":
        next(Path(previous["gallery"]).parent.glob("take-00/plates/*_wire.png")).write_bytes(b"edited")
    result = refine.run(
        project,
        frames=[6 if change == "frame" else 7],
        width=480 if change == "width" else 320,
        resume=previous["run"],
        activate=True,
    )
    assert result["status"] == "needs_review" and not result["activated"] and not studio.calls
    assert result["warnings"] and not result["takes"]
    with pytest.raises(ValueError, match="运行编号"):
        refine.run(project, resume="../other")


def test_low_space_blocks_automatic_preview_and_keeps_evidence(tmp_path, studio, monkeypatch):
    project, board = _project(tmp_path)
    monkeypatch.setenv("VAGENT_EVOLUTION", "auto")
    monkeypatch.setattr(proofs.shutil, "disk_usage", lambda p: SimpleNamespace(free=1500 * 1024**2))
    with pytest.raises(proofs.LowSpace, match="磁盘空间"):
        refine.automatic(project, board)
    path = next((project / refine.ROOT).glob("*/report.json"))
    report = series.read(path)
    assert report["status"] == "needs_review" and report["low_space"] and not studio.calls
    assert not (path.parent.parent / "automatic.json").exists()
    assert not (project / refine.ACTIVE).exists()


def test_shared_library_prevents_overlapping_shoots(tmp_path, studio):
    project, _ = _project(tmp_path)
    other, _ = _project(tmp_path, "wildheart")
    with refine.production_slot(project):
        with pytest.raises(RuntimeError, match="同一作品库"):
            refine.run(other, frames=[7], width=320)
    assert not studio.calls
    assert refine.run(other, frames=[7], width=320, mode="proof")["status"] == "proof"


def test_model_startup_wait_respects_the_shot_deadline(monkeypatch):
    monkeypatch.delenv("VAGENT_CREW_START", raising=False)
    monkeypatch.delenv("VAGENT_CREW_ADAPTER", raising=False)
    with local_model._lock, crew.until(time.monotonic() + 0.03):
        with pytest.raises(TimeoutError), local_model.vision("auto"):
            pytest.fail("unexpected model startup")
    assert crew._timeout(5) == 5


def test_preview_passes_only_the_chosen_shot_and_requires_new_review(tmp_path, studio, monkeypatch):
    from vagent.animation import editorial

    project, board = _project(tmp_path)
    monkeypatch.setenv("VAGENT_EVOLUTION", "auto")
    monkeypatch.setattr(editorial, "before_preview", lambda *a: None)
    jobs = []
    monkeypatch.setattr(
        series_render, "_engine", lambda log, worker, args, **kw: jobs.append(series.read(args[0]))
    )
    monkeypatch.setattr(
        series_render, "_compose", lambda folder, job, wav, movie: movie.write_bytes(b"preview")
    )
    series_render.produce(project, board, preview=True)
    assert jobs[0]["adjustments"] == [{"start": 6, "end": 9, "patch": {"lens": 0.9025}}]
    version = series_render._version(project, board)
    series_render.record_review(project, board, "看清了帽子落在两只手上。")
    series_render._reviewed(project, version)
    refine.clear(project)
    with pytest.raises(ValueError, match="静音预演"):
        series_render._reviewed(project, series_render._version(project, board))


def test_gallery_keeps_user_titles_and_directions_as_text(tmp_path, studio):
    project, _ = _project(tmp_path)
    report = refine.run(project, frames=[6], width=320, goal="<script>run()</script>", rounds=1)
    gallery = Path(report["gallery"]).read_text()
    assert "<script>" not in gallery and "&lt;script&gt;" in gallery
    assert "平均像素差" in gallery and "换位盲审" in gallery and "试改获选" in gallery
