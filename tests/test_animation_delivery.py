"""Exercise release hooks using only temporary Animation Studio projects."""

import json

import pytest

from vagent import cli, delivery
from vagent.animation import render
from vagent.animation.cinema_v3 import workflow as cinema
from vagent.animation.v2 import workflow as v2


@pytest.fixture
def deliveries(reviewed_stub_media, monkeypatch):
    monkeypatch.setattr(cli, "load_env_file", lambda: None)
    calls = []

    def finalize(folder, *, movies):
        calls.append((folder, movies))
        return [folder.parent / "视频成品"]

    monkeypatch.setattr(delivery, "finalize", finalize)
    return calls


def release(folder, lang="zh", movie=None):
    folder.mkdir(exist_ok=True)
    board = dict(format="vagent.cinema.episode/1", title="卷卷照相馆 04 · 到底谁在眨眼？", lang=lang)
    if movie:
        board["movie"] = movie
    film = folder / (movie or f"animation_{lang}.mp4")
    film.write_bytes(b"film")
    for name in ("animation.json", "rendered.json"):
        (folder / name).write_text(json.dumps(board))
    (folder / "review.json").write_text(json.dumps({"file": film.name, "preview": False}))
    (folder / "publish_notes.md").write_text("# Title\n\nPublish this episode.")
    return film


def test_scaffold_auto_delivers_english_movie(tmp_path, monkeypatch, deliveries):
    folder = tmp_path / "english"
    script = tmp_path / "story.txt"
    script.write_text("Robot: Hello.")
    monkeypatch.setattr(render, "produce", lambda board, folder, **kw: release(folder, board.lang))
    assert cli.main(["animation", "scaffold", str(script), "--out", str(folder), "--auto"]) == 0
    assert deliveries == [(folder, {"en": folder / "animation_en.mp4"})]


def test_direct_render_only_on_master(tmp_path, monkeypatch, deliveries):
    folder = tmp_path / "english"
    release(folder, "en")
    monkeypatch.setattr(cinema, "run", lambda folder, phase: folder / "build/series/candidate.mp4")
    assert cli.main(["animation", "render", str(folder)]) == 0
    assert not deliveries
    monkeypatch.setattr(cinema, "run", lambda folder, phase: folder / "animation_en.mp4")
    assert cli.main(["animation", "preview", str(folder)]) == 0
    assert not deliveries
    assert cli.main(["animation", "render", str(folder)]) == 0
    assert deliveries == [(folder, {"en": folder / "animation_en.mp4"})]


def test_only_formal_notes_complete_a_reviewed_film(tmp_path, deliveries):
    film = release(tmp_path)
    (tmp_path / "publish_notes.md").unlink()
    (tmp_path / "preview.mp4").write_bytes(b"draft")
    args = ["animation", "notes", str(tmp_path)]
    assert cli.main([*args, "--draft"]) == 0
    assert not deliveries
    assert cli.main(args) == 0
    assert deliveries == [(tmp_path, {"zh": film})]


@pytest.mark.parametrize("copy", [None, " ", "待按本集剧情审校", "# DRAFT"])
def test_missing_or_unapproved_notes_keep_project(tmp_path, monkeypatch, deliveries, capsys, copy):
    film = release(tmp_path)
    notes = tmp_path / "publish_notes.md"
    if copy is None:
        notes.unlink()
    else:
        notes.write_text(copy)
    monkeypatch.setattr(cinema, "run", lambda *a, **kw: film)
    assert cli.main(["animation", "cinema", str(tmp_path), "--phase", "compose"]) == 0
    assert "请先补写" in capsys.readouterr().err
    assert not deliveries and film.is_file()


def test_cinema_delivery_requires_release_and_records(tmp_path, monkeypatch, deliveries):
    film = release(tmp_path)
    monkeypatch.setattr(cinema, "run", lambda *a, **kw: film)
    args = ["animation", "cinema", str(tmp_path), "--phase"]
    for phase in ("preview", "verify", "pack"):
        assert cli.main([*args, phase]) == 0
    assert not deliveries
    assert cli.main([*args, "compose"]) == 0
    assert deliveries == [(tmp_path, {"zh": film})]
    (tmp_path / "review.json").unlink()
    assert cli.main([*args, "render"]) == 0
    assert len(deliveries) == 1


def test_v2_only_final_phases(tmp_path, monkeypatch, deliveries):
    film = release(tmp_path, movie="animation_v2_optimized_60s.mp4")
    monkeypatch.setattr(v2, "run", lambda *a, **kw: film)
    args = ["animation", "v2", str(tmp_path), "--phase"]
    for phase in ("slice", "guest", "review"):
        assert cli.main([*args, phase]) == 0
    assert cli.main([*args, "film", "--preview"]) == 0
    assert not deliveries
    for phase in ("film", "all"):
        assert cli.main([*args, phase]) == 0
    assert deliveries == [(tmp_path, {"zh": film})] * 2


def test_batch_isolates_render_and_delivery_failures(tmp_path, monkeypatch, deliveries):
    name = "animation_v2_optimized_60s.mp4"
    queue = tmp_path / "series.yaml"
    queue.write_text("""jobs:
  - {folder: first, phase: film}
  - {folder: second, phase: film}
  - {folder: second, phase: all}
  - {folder: partial, phase: slice}
  - {folder: draft, phase: film, preview: true}
  - {folder: failed, phase: film}
""")

    def produce(folder, phase, **kwargs):
        if folder.name == "failed":
            raise ValueError("render failed")
        return release(folder, movie=name)

    def finalize(folder, *, movies):
        deliveries.append((folder.name, movies))
        if folder.name == "first":
            raise ValueError("archive failed")
        return [folder.parent / "视频成品"]

    monkeypatch.setattr(v2, "run", produce)
    monkeypatch.setattr(delivery, "finalize", finalize)
    assert cli.main(["animation", "batch", str(queue)]) == 1
    records = json.loads(queue.with_suffix(".results.json").read_text())
    assert [row["status"] for row in records] == ["ok"] * 5 + ["failed"]
    assert deliveries == [(f, {"zh": tmp_path / f / name}) for f in ("first", "second")]
