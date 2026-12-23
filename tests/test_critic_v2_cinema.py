"""Exercise the Cinema staging contract without starting Blender or a full encode."""
from unittest.mock import Mock

from PIL import Image
import pytest

from vagent.animation.v2.cache import fingerprint
from vagent.qa.v2 import cinema_repair as cinema


def _plate(folder, n, color="red"):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"f{n:04d}.jpg"
    Image.new("RGB", (1280, 720), color).save(path)
    path.with_suffix(".sha256").write_text(cinema.digest(path))


def _setup(tmp_path, monkeypatch, episode=3):
    workflow, publish = ((cinema.ep3, cinema.publish3) if episode == 3
                         else (cinema.ep4, cinema.publish4))
    root = tmp_path.resolve() / "accepted"
    stage = tmp_path.resolve() / "candidate"
    stage.mkdir()
    board = workflow.plan()
    for name in ("animation.json", "rendered.json", "build/board.json"):
        cinema.save(root / name, board)
    for key in ("poses", "support", "readback", "sound", "timing"):
        cinema.save(root / f"build/{key}.json", [])
    for name in ("build/mix.wav", workflow.MASTER, cinema._MOVIE, "script_zh.txt", "play.py"):
        (root / name).write_bytes(b"original")
    cinema.save(root / "build/take.json", workflow.take(root, board))

    def gate(project, settings, path, preview):
        assert not preview and settings == board
        return dict(board_key=fingerprint(board), sha256=cinema.digest(path),
                    source_sha256=cinema.digest(project / workflow.MASTER),
                    audio_hash=cinema.digest(project / "build/mix.wav"))

    report = gate(root, board, root / cinema._MOVIE, False)
    cinema.save(root / "review.json", report)
    monkeypatch.setattr(cinema, "_FRAMES", 6)
    for n in range(cinema._FRAMES):
        _plate(root / "build/frames", n)
    if episode == 4:
        (root / "preview.mp4").write_bytes(b"animatic")
        cinema.save(root / "build/preview_board.json", board)
        cinema.save(root / "build/preview_review.json",
                    dict(report, preview=True, video_sha256=cinema.digest(root / "preview.mp4")))
        for n in cinema._INSERT:
            _plate(root / "build/frames_insert", n)

    def render(log, worker, args, scene):
        assert worker == workflow.WORKER and worker.name == "play.py" and root not in worker.parents
        assert scene == stage / workflow.MASTER and not scene.samefile(root / workflow.MASTER)
        assert not any((stage / "build/frames").iterdir())
        assert args[:4] == [stage / "build/frames", 1280, board["samples"], "cpu"]
        for span in args[4:]:
            for n in range(*map(int, span.split(":"))):
                _plate(args[0], n, "blue")

    def encode(project, settings, dest, preview):
        assert project == stage and settings == board and not preview
        for n in range(cinema._FRAMES):
            assert cinema._valid(stage / "build/frames", n)
        if episode == 4:
            assert all(cinema._valid(stage / "build/frames_insert", n) for n in cinema._INSERT)
        (dest / cinema._MOVIE).write_bytes(b"candidate")

    monkeypatch.setattr(workflow, "check", Mock(side_effect=gate))
    monkeypatch.setattr(workflow, "blender", Mock(side_effect=render))
    monkeypatch.setattr(publish, "encode", Mock(side_effect=encode))
    return root, stage, workflow, publish


@pytest.mark.parametrize("episode", [3, 4])
def test_rebuild_selected_and_bad_cache_only(tmp_path, monkeypatch, episode):
    root, stage, workflow, publish = _setup(tmp_path, monkeypatch, episode)
    (root / "build/frames/f0003.jpg").write_bytes(b"corrupt")
    before = {p: cinema.digest(p) for p in root.rglob("*") if p.is_file()}
    result = cinema.rerender(root, stage, [(1, 3), (2, 3), (5, 6)])
    assert result["legacy_gate"] == "pass" and result["spans"] == [[1, 4], [5, 6]]
    assert (result["rendered_frames"], result["reused_frames"]) == (4, 2)
    assert workflow.blender.call_args.args[2][4:] == ["1:4", "5:6"]
    assert publish.encode.call_count == 1 and workflow.check.call_count == 2
    assert not (stage / "play.py").exists()
    assert not list((stage / "build").glob("frames*"))
    assert cinema.read(stage / "review.json")["sha256"] == result["rendered_sha256"]
    assert all(p.stat().st_nlink == 1 for p in stage.rglob("*") if p.is_file())
    assert {p: cinema.digest(p) for p in root.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("episode,spans", [
    (3, []), (3, [(True, 1)]), (3, [(-1, 1)]), (3, [(1, 1)]), (3, [(1439, 1441)]),
    (3, [(0, 49)]), (3, [(851, 852)]), (3, [(1423, 1425)]),
    (4, [(1365, 1366)]), (4, [(143, 144)]), (4, [(1390, 1391)]),
])
def test_refuse_unsafe_spans(episode, spans):
    with pytest.raises(ValueError):
        cinema._selection(episode, spans)


@pytest.mark.parametrize("tampered", ["Quickstep.blend", "build/readback.json", "build/mix.wav",
                                      "build/take.json", "animation_zh.mp4", "build/board.json"])
def test_tampered_original_never_renders(tmp_path, monkeypatch, tampered):
    root, stage, workflow, _ = _setup(tmp_path, monkeypatch)
    (root / tampered).write_bytes(b"{}")
    with pytest.raises(ValueError):
        cinema.rerender(root, stage, [(0, 1)])
    workflow.blender.assert_not_called()
    assert not list(stage.iterdir())


def test_protected_and_large_damage_rejected(tmp_path, monkeypatch):
    root, stage, workflow, _ = _setup(tmp_path, monkeypatch, 4)
    (root / "build/frames_insert/f1365.jpg").unlink()
    with pytest.raises(ValueError, match="protected"):
        cinema.rerender(root, stage, [(0, 1)])
    monkeypatch.setattr(cinema, "_FRAMES", 60)
    with pytest.raises(ValueError, match="48 frames"):
        cinema.rerender(root, stage, [(0, 1)])
    workflow.blender.assert_not_called()


def test_no_symlinks_or_unsafe_staging(tmp_path, monkeypatch):
    root, stage, workflow, _ = _setup(tmp_path, monkeypatch)
    (root / "inside").mkdir()
    with pytest.raises(ValueError, match="outside"):
        cinema.rerender(root, root / "inside", [(0, 1)])
    link = root / "build/frames/f0000.jpg"
    link.unlink()
    link.symlink_to(link.with_name("f0001.jpg"))
    with pytest.raises(ValueError, match="Symlink"):
        cinema.rerender(root, stage, [(0, 1)])
    workflow.blender.assert_not_called()


def test_composition_error_releases_temporary_links(tmp_path, monkeypatch):
    root, stage, _, publish = _setup(tmp_path, monkeypatch)
    plate = "build/frames/f0000.jpg"

    def fail(*args):
        assert (root / plate).samefile(stage / plate)
        raise RuntimeError("encoder failed")

    publish.encode.side_effect = fail
    with pytest.raises(RuntimeError, match="encoder failed"):
        cinema.rerender(root, stage, [(1, 2)])
    assert not (stage / "review.json").exists() and not (stage / plate).exists()
    assert (root / plate).stat().st_nlink == 1


def test_stale_preview_and_failed_recheck_block_release(tmp_path, monkeypatch):
    root, stage, workflow, _ = _setup(tmp_path, monkeypatch, 4)
    (root / "preview.mp4").write_bytes(b"changed")
    with pytest.raises(ValueError, match="animatic"):
        cinema.rerender(root, stage, [(1, 2)])
    workflow.blender.assert_not_called()
    (root / "preview.mp4").write_bytes(b"animatic")
    workflow.check.side_effect = [cinema.read(root / "review.json"), ValueError("gate failed")]
    with pytest.raises(ValueError, match="gate failed"):
        cinema.rerender(root, stage, [(1, 2)])
    assert not (stage / "review.json").exists()


def test_truncated_jpeg_even_with_updated_sha_is_corrupt(tmp_path):
    _plate(tmp_path, 0)
    plate = tmp_path / "f0000.jpg"
    plate.write_bytes(plate.read_bytes()[:-500])
    plate.with_suffix(".sha256").write_text(cinema.digest(plate))
    assert not cinema._valid(tmp_path.resolve(), 0)


def test_only_supported_local_releases(tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    cinema.save(tmp_path / "project/animation.json", cinema.ep3.plan() | {"production": "cinema-3.0"})
    with pytest.raises(ValueError, match="Only Cinema"):
        cinema.rerender(tmp_path / "project", stage, [(1, 2)])


def test_missing_worker_output_cannot_fall_back_to_old_plate(tmp_path, monkeypatch):
    root, stage, workflow, publish = _setup(tmp_path, monkeypatch)
    workflow.blender.side_effect = None
    with pytest.raises(ValueError, match="did not produce"):
        cinema.rerender(root, stage, [(1, 2)])
    publish.encode.assert_not_called()
    assert not (stage / "review.json").exists()
