"""Exercise series plate reuse with a temporary cut and real JPEGs, offline."""
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
import pytest

from vagent.animation import proofs, refine, series, series_render, series_review
from vagent.animation.v2.cache import save
from vagent.qa import motion_review
from vagent.qa.v2 import prop_preflight


# Quiet shots hold for two frames, including after cuts at 3 and 9. The run is on ones.
SAMPLES = [0, 2, 3, 5, 6, 7, 8, 9, 11]
TIMELINE = [0, 0, 2, 3, 3, 5, 6, 7, 8, 9, 9, 11, 11]


@pytest.fixture
def episode(tmp_path, monkeypatch):
    root = tmp_path / "Animation-Studio" / "crossing"
    path = series.create(root, "wildheart", 7, title="过河")
    board = series.read(path)
    board.update(duration=13 / 30, premise="小鹿跳过溪流。")
    for index, shot in enumerate(board["shots"]):
        shot.update(start=index * 3 / 30, motion="quiet", bridge="河岸", text="起跳", result="落地")
    board["shots"][2]["action"] = "run"
    save(path, board)
    (root / "scene.blend").write_bytes(b"scene-A")
    (root / "build").mkdir()
    (root / "build/walk.pc2").write_bytes(b"pose-A")
    monkeypatch.setenv("VAGENT_EVOLUTION", "off")
    monkeypatch.setattr(motion_review, "prepare", lambda *a: None)
    monkeypatch.setattr(prop_preflight, "gate", lambda *a, **kw: None)
    monkeypatch.setattr(proofs.shutil, "disk_usage", lambda p: SimpleNamespace(free=50 * 1024**3))
    state = SimpleNamespace(root=root, board=board, calls=[], stop_after=None, compositions=[],
                            compose=series_render._compose)

    def engine(log, worker, args, **kwargs):
        job = series.read(args[0])
        state.calls.append(job["samples"])
        size = (640, 360) if job["preview"] else (1280, 720)
        for count, frame in enumerate(job["samples"], 1):
            output = args[0].parent / f"{frame:06}.jpg"
            level = frame * 10
            Image.new("RGB", size, (level,) * 3).save(output, quality=100)
            if count == state.stop_after:
                raise RuntimeError("simulated interruption")

    def compose(folder, job, wav, movie):
        assert job["samples"] == SAMPLES
        assert job["frames"] == len(TIMELINE)
        for frame in SAMPLES:
            with Image.open(folder / f"{frame:06}.jpg") as plate:
                assert plate.size == ((640, 360) if job["preview"] else (1280, 720))
                assert plate.getpixel((0, 0)) == (frame * 10,) * 3
        state.compositions.append(job["samples"])
        movie.write_bytes(b"assembled cut")

    monkeypatch.setattr(series_render, "_engine", engine)
    monkeypatch.setattr(series_render, "_compose", compose)
    return state


def test_resume_only_unfinished_samples_and_reassemble_complete_cut(episode):
    ep = episode
    ep.stop_after = 3
    with pytest.raises(RuntimeError, match="simulated interruption"):
        series_render.produce(ep.root, ep.board, preview=True)
    assert not ep.compositions
    assert not (ep.root / "build/series/preview.mp4").exists()
    ep.stop_after = None
    movie = series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, [5, 6, 7, 8, 9, 11]]
    assert ep.compositions == [SAMPLES] and movie.is_file()


def test_resume_preserves_held_frames_at_odd_cuts_and_tail(episode, monkeypatch):
    ep = episode
    rendered = []

    def encode(cmd, **kwargs):
        assert cmd[0] == "ffmpeg"
        folder = Path(cmd[cmd.index("-i") + 1]).parent
        for file in sorted(folder.glob("*.jpg")):
            assert file.name == f"{len(rendered):06}.jpg"
            with Image.open(file) as image:
                rendered.append(image.getpixel((0, 0))[0] // 10)
        Path(cmd[-1]).write_bytes(b"encoded")

    monkeypatch.setattr(series_render, "_compose", ep.compose)
    monkeypatch.setattr(series_render, "subprocess", SimpleNamespace(run=encode))
    monkeypatch.setattr(series_render, "verify_video", lambda *a, **kw: None)
    ep.stop_after = 8
    with pytest.raises(RuntimeError, match="simulated interruption"):
        series_render.produce(ep.root, ep.board, preview=True)
    ep.stop_after = None
    series_render.produce(ep.root, ep.board, preview=True)
    assert rendered == TIMELINE
    assert ep.calls == [SAMPLES, [11]]


def test_identical_preview_skips_the_engine_even_when_movie_is_missing(episode):
    ep = episode
    movie = series_render.produce(ep.root, ep.board, preview=True)
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES]
    movie.unlink()
    assert series_render.produce(ep.root, ep.board, preview=True).is_file()
    assert ep.calls == [SAMPLES]


def test_camera_refinement_redraws_only_the_changed_shot(episode):
    ep = episode
    series_render.produce(ep.root, ep.board, preview=True)
    source = series_render._source(ep.root, ep.board)
    refine._activate(ep.root, source, {"s02": {"lens": 0.95}}, manual=True)
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, [3, 5]]
    refine._activate(ep.root, source, {"s02": {"lens": 0.95}, "s03": {"exposure": 0.1}}, manual=True)
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, [3, 5], [6, 7, 8]]


@pytest.mark.parametrize("source", ["scene.blend", "build/walk.pc2"])
def test_source_replacement_invalidates_the_whole_cut(episode, source):
    ep = episode
    series_render.produce(ep.root, ep.board, preview=True)
    original = ep.root / source
    original.write_bytes(original.read_bytes()[:-1] + b"B")
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, SAMPLES]
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, SAMPLES]


@pytest.mark.parametrize("damage", ["jpg", "json", "wrong-frame"])
def test_damaged_cache_redraws_only_affected_frame(episode, tmp_path, damage):
    from vagent.animation import series_space

    ep = episode
    root = ep.root.resolve()
    library = refine.library(root)
    assert library == tmp_path.resolve()
    cache = series_space.directory(root, "preview").resolve()
    assert cache.is_relative_to(library / ".vagent-series-plates-v1")
    assert not cache.is_relative_to(root)
    series_render.produce(ep.root, ep.board, preview=True)
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES]
    damaged = cache / ("000005.json" if damage == "json" else "000005.jpg")
    assert damaged.is_file()
    damaged.write_bytes((cache / "000003.jpg").read_bytes() if damage == "wrong-frame" else b"truncated")
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, [5]]


def test_preview_and_full_resolution_use_separate_plates(episode, monkeypatch):
    from vagent.studio import production

    ep = episode
    preview = series_render.produce(ep.root, ep.board, preview=True)
    monkeypatch.setattr(series_review, "_prepare_locked", lambda *a: (preview, {"lang": "zh"}))
    monkeypatch.setattr(series_review, "require_approval", lambda *a: None)
    monkeypatch.setattr(series_review, "check_unchanged", lambda *a: None)
    monkeypatch.setattr(motion_review, "write_checks", lambda *a, **kw: None)
    monkeypatch.setattr(production, "observe", lambda *a: None)
    series_render.produce(ep.root, ep.board)
    assert ep.calls == [SAMPLES, SAMPLES]
    series_render.produce(ep.root, ep.board, preview=True)
    series_render.produce(ep.root, ep.board)
    assert ep.calls == [SAMPLES, SAMPLES]


def test_scoped_geometry_revision_and_revert(episode, monkeypatch):
    ep = episode
    driver = series_render._engine
    scenes = []

    def capture(*a, blend):
        scenes.append(blend.name)
        driver(*a, blend=blend)

    monkeypatch.setattr(series_render, "_engine", capture)
    series_render.produce(ep.root, ep.board, preview=True)
    previous = series_render._version(ep.root, ep.board)
    overlay = ep.root / "turn.blend"
    overlay.write_bytes(b"changed turn")
    from hashlib import sha256

    config = ep.root / "shot_scenes.json"
    save(config, dict(base_sha256=sha256(b"scene-A").hexdigest(), shots={"s02": overlay.name}))
    assert series_render._version(ep.root, ep.board) != previous
    series_render.produce(ep.root, ep.board, preview=True)
    overlay.write_bytes(b"another turn")
    series_render.produce(ep.root, ep.board, preview=True)
    config.unlink()
    series_render.produce(ep.root, ep.board, preview=True)
    assert scenes == ["scene.blend", "turn.blend", "turn.blend", "scene.blend"]
    assert ep.calls == [SAMPLES, [3, 5], [3, 5], [3, 5]]


def test_stale_shot_scene_cannot_render(episode):
    ep = episode
    save(ep.root / "shot_scenes.json", dict(base_sha256="0" * 64, shots={"s02": "wrong.blend"}))
    with pytest.raises(ValueError, match="主场景"):
        series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == []


def test_cli_selects_one_shot_and_cache_is_read_only(episode, monkeypatch, capsys):
    from vagent import cli
    import json

    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    p = str(episode.root)
    assert cli.main(["animation", "cache", p, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["cache_frames"] == 0
    assert not (episode.root.parent.parent / ".vagent-series-plates-v1").exists()
    series_render.produce(episode.root, episode.board, preview=True)
    assert cli.main(["animation", "preview", p, "--rerender-shot", "s03"]) == 0
    assert episode.calls == [SAMPLES, [6, 7, 8]]
    assert cli.main(["animation", "preview", p, "--rerender-shot", "typo"]) == 1
    assert episode.calls == [SAMPLES, [6, 7, 8]]
    capsys.readouterr()
    assert cli.main(["animation", "cache", p, "--trim", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["preview_frames"] == len(SAMPLES)


@pytest.mark.parametrize("interrupt", [False, True])
def test_change_during_render_does_not_poison_an_earlier_version(episode, monkeypatch, interrupt):
    ep = episode
    scene = ep.root / "scene.blend"
    driver = series_render._engine

    def change_input(*args, **kwargs):
        scene.write_bytes(b"scene-B")
        driver(*args, **kwargs)

    ep.stop_after = 2 if interrupt else None
    monkeypatch.setattr(series_render, "_engine", change_input)
    with pytest.raises((ValueError, RuntimeError)):
        series_render.produce(ep.root, ep.board, preview=True)
    scene.write_bytes(b"scene-A")
    ep.stop_after = None
    monkeypatch.setattr(series_render, "_engine", driver)
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, SAMPLES]


def test_shot_specific_proof_uses_the_same_geometry(episode, monkeypatch):
    from hashlib import sha256
    import subprocess

    ep = episode
    (ep.root / 'other.blend').write_bytes(b"corrected framing")
    save(ep.root / "shot_scenes.json",
         dict(base_sha256=sha256(b"scene-A").hexdigest(), shots={"s02": "other.blend"}))
    paths = []

    def stop(command, **kwargs):
        paths.append(Path(command[command.index("--disable-autoexec") + 1]).name)
        raise RuntimeError("synthetic proof")

    monkeypatch.setattr(subprocess, "run", stop)
    for shot, frame in (("s01", 0), ("s02", 3)):
        with pytest.raises(RuntimeError, match="synthetic proof"):
            proofs.render(ep.root, ep.root / shot, series.plan(ep.board), shot, [frame], 320, {}, lambda: 10)
    assert paths == ["scene.blend", "other.blend"]


def test_shot_binding_command_limits_geometry_changes_and_preserves_source(episode, monkeypatch):
    from vagent import cli

    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    ep = episode
    local = ep.root / "hero.blend"
    local.write_bytes(b"shot version")
    series_render.produce(ep.root, ep.board, preview=True)
    cmd = ["animation", "shot-scene", str(ep.root), "--shot", "s02"]
    assert cli.main([*cmd, "--file", "../escape.blend"]) == 1
    assert not (ep.root / "shot_scenes.json").exists()
    assert cli.main([*cmd, "--file", "hero.blend"]) == 0
    series_render.produce(ep.root, ep.board, preview=True)
    assert cli.main([*cmd, "--clear"]) == 0
    series_render.produce(ep.root, ep.board, preview=True)
    assert local.read_bytes() == b"shot version"
    assert ep.calls == [SAMPLES, [3, 5], [3, 5]]


def test_external_asset_edit_changes_both_cache_and_review(episode, monkeypatch):
    from vagent.animation import series_cache

    ep = episode
    tex = ep.root / "surface.jpg"
    tex.write_bytes(b"texture1")
    monkeypatch.setattr(series_cache, "_inspect",
                        lambda *a: dict(paths=[str(tex)], dynamic=False, build="native", device="CPU"))
    series_render.produce(ep.root, ep.board, preview=True)
    series_render.record_review(ep.root, ep.board, "这次能看到河面上清楚的涟漪。")
    tex.write_bytes(b"texture2")
    with pytest.raises(ValueError, match="预演"):
        series_render._reviewed(ep.root, series_render._version(ep.root, ep.board))
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, SAMPLES]


def test_blender_audio_reference_is_not_a_silent_plate_dependency(episode, monkeypatch):
    from vagent.animation import series_cache

    ep = episode
    track = ep.root.parent / "mix.wav"  # Blender may still reference the assembly workspace.
    track.write_bytes(b"first mix")
    monkeypatch.setattr(series_cache, "_inspect",
                        lambda *a: dict(paths=[str(track)], dynamic=False, build="native", device="CPU"))
    series_render.produce(ep.root, ep.board, preview=True)
    series_render.record_review(ep.root, ep.board, "鹿落在石头上。")
    track.write_bytes(b"other mix")
    series_render._reviewed(ep.root, series_render._version(ep.root, ep.board))
    series_render.produce(ep.root, ep.board, preview=True)
    track.unlink()
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES]


def test_shot_binding_keeps_camera_work_on_untouched_shots(episode):
    from vagent.animation import series_cache

    ep = episode
    (ep.root / "hero.blend").write_bytes(b"new pose")
    source = series_render._source(ep.root, ep.board)
    refine._activate(ep.root, source, {"s01": {"lens": 0.9}, "s02": {"exposure": 0.2}}, manual=True)
    series_render.produce(ep.root, ep.board, preview=True)
    series_cache.bind_shots(ep.root, ["s02"], "hero.blend")
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, [3, 5]]
    current = series_render._source(ep.root, ep.board)
    assert refine.adjustments(ep.root, ep.board, current) == {"s01": {"lens": 0.9}}


def test_inflight_wav_receipts_do_not_mask_picture_changes(episode, monkeypatch):
    from vagent.animation import series_cache
    from vagent.qa.motion import digest

    ep = episode
    track = ep.root.parent / "mix.wav"
    track.write_bytes(b"assembly")
    # Simulate the previous inventory format from an already running worker.
    with monkeypatch.context() as old:
        old.setattr(series_cache, "references",
                    lambda *a: ({str(track): digest(track)}, ("native", "CPU"), True))
        series_render.produce(ep.root, ep.board, preview=True)
    monkeypatch.setattr(series_cache, "_inspect",
                        lambda *a: dict(paths=[str(track)], dynamic=False, build="native", device="CPU"))
    series_render.record_review(ep.root, ep.board, "落地时机对得上。")
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES]
    (ep.root / "scene.blend").write_bytes(b"scene-B")
    with pytest.raises(ValueError, match="预演"):
        series_render._reviewed(ep.root, series_render._version(ep.root, ep.board))
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [SAMPLES, SAMPLES]


def test_camera_failure_after_jpeg_write_does_not_checkpoint_the_bad_frame(episode, monkeypatch):
    import sys
    from vagent.animation import plate_worker, series_space

    ep = episode
    mock = ep.root / "camera.py"
    mock.write_text("""
from contextlib import contextmanager
import json
from types import SimpleNamespace
from PIL import Image

@contextmanager
def camera_patch(scene, patch):
    yield
    if scene.frame_current == 13 and scene.stop:
        raise RuntimeError("camera changed after exposure")

def main(path):
    for n in json.loads(path.read_bytes())["samples"]:
        scene = SimpleNamespace(frame_current=n+1, stop=(path.parents[1] / "stop").exists())
        with camera_patch(scene, {}):
            Image.new("RGB", (640, 360), (n, n, n)).save(path.parent / f"{n:06}.jpg")
""")
    monkeypatch.setitem(sys.modules, "bpy", SimpleNamespace(data=SimpleNamespace(filepath=ep.root / "scene.blend")))
    monkeypatch.setattr(series_render, "WORKER", mock)
    for name in ("proof_blender.py", "series_blender.py"):
        (ep.root / name).touch()

    def driver(log, worker, args, **kwargs):
        ep.calls.append(series.read(args[0])["samples"])
        plate_worker.render(args[0])

    monkeypatch.setattr(series_render, "_engine", driver)
    monkeypatch.setattr(series_render, "_compose", lambda folder, job, wav, movie: movie.write_bytes(b"cut"))
    ep.board["duration"] = 1
    for index, shot in enumerate(ep.board["shots"]):
        shot.update(start=index / 4, action="run")
    save(ep.root / "animation.json", ep.board)
    stop = ep.root / "build/series/stop"
    stop.parent.mkdir()
    stop.touch()
    with pytest.raises(RuntimeError, match="camera changed after exposure"):
        series_render.produce(ep.root, ep.board, preview=True)
    assert series_space.inspect_cache(ep.root)["preview_frames"] == 12
    stop.unlink()
    series_render.produce(ep.root, ep.board, preview=True)
    assert ep.calls == [list(range(30)), list(range(12, 30))]
