"""Local release and cleanup, using small real MP4s and an isolated Trash."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from vagent import delivery


@pytest.fixture(scope="module")
def film(tmp_path_factory):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("video tools required")
    path = tmp_path_factory.mktemp("film") / "film.mp4"
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error",
        "-f", "lavfi", "-i", "color=c=navy:s=64x48:r=15:d=0.2",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.2",
        "-c:v", "mpeg4", "-c:a", "aac", str(path),
    ], check=True)
    return path.read_bytes()


def write(path, data="asset"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    return path


@pytest.fixture
def episode(tmp_path, monkeypatch, film):
    root = tmp_path / "output/Animation-Studio/WildHeart-S01E02-Cinema-EN"
    write(root / "animation.json", json.dumps(dict(series="Wild Heart", episode=2, title="The Crow")))
    write(root / "review.json", json.dumps(dict(file="animation_en.mp4", fully_decoded=True)))
    write(root / "publish_notes.md", "Why won't Ink let Ash cross the bridge?")
    write(root / "build/render.log")
    (root / "animation_en.mp4").write_bytes(film)
    monkeypatch.setattr(delivery, "_trash", lambda paths: pytest.fail(f"Unexpected cleanup {paths}"))
    return root


def test_archive_before_scoped_cleanup_and_safe_retry(tmp_path, episode, film, monkeypatch):
    base = tmp_path / "output"
    public = base / "视频成品/荒野之心/第02集 乌鸦的警告/英文版"
    archive = base / "制作工程" / episode.relative_to(base)
    other = write(episode.parent / "previous/build/render.log")
    protected = ["src/story.py", "build/proof/coat.pc2", "build/frames/00001.png",
                 "build/takes/dialogue.wav", "build/mix.wav", "build/timeline.json",
                 "scene.blend", "build/series/candidate.mp4", "custom.log", "build/soil/dam.npy"]
    for rel in protected:
        write(episode / rel)
    junk = [episode / "build/render.log", write(episode / "src/__pycache__/tts.pyc")]
    write(episode / ".local-config")
    trashed = []

    def recycle(paths):
        assert (public / "视频.mp4").read_bytes() == (archive / "animation_en.mp4").read_bytes() == film
        assert (public / "发布文案.md").read_bytes() == (episode / "publish_notes.md").read_bytes()
        for p in paths:
            trashed.append(p)
            p.rename(tmp_path / p.name)

    monkeypatch.setattr(delivery, "_trash", recycle)
    assert delivery.finalize(episode) == [public]
    assert delivery.finalize(episode) == [public]
    assert set(trashed) == set(junk) and other.is_file()
    assert {p.name for p in public.iterdir()} == {"视频.mp4", "发布文案.md"}
    assert list(public.parent.iterdir()) == [public]
    assert list(archive.parent.iterdir()) == [archive]
    assert not (archive / ".local-config").exists()
    for path in junk:
        assert not path.exists() and not (archive / path.relative_to(episode)).exists()
    for rel in protected:
        assert (episode / rel).read_bytes() == (archive / rel).read_bytes()
    (episode / "animation_en.mp4").write_bytes(b"changed")
    assert (archive / "animation_en.mp4").read_bytes() == (public / "视频.mp4").read_bytes() == film


def test_hand_edits_survive_working_project_and_delivery_retries(episode):
    note = episode / "publish_notes.md"
    note.unlink()
    for text in ["first", "second"]:
        delivery.write_generated_notes(episode, text, source="animation")
        assert note.read_text() == text
    note.write_text("editor's final cut")
    delivery.write_generated_notes(episode, "third", source="animation")
    assert note.read_text() == "editor's final cut"
    original, = delivery.finalize(episode, cleanup=False)
    (original / "发布文案.md").write_text("edited on delivery")
    second, = delivery.finalize(episode, cleanup=False)
    assert (original / "发布文案.md").read_text() == "edited on delivery"
    assert second.name == "英文版 (2)" and (second / "发布文案.md").read_text() == note.read_text()
    assert delivery.finalize(episode, cleanup=False) == [second]


@pytest.mark.parametrize("issue", [
    "missing", "draft", "empty", "bad-media", "bad-hash", "preview", "motion", "language",
    "candidate", "symlink", "outside", "output-link", "incomplete",
])
def test_invalid_projects_stop_before_install(episode, tmp_path, issue):
    notes = episode / "publish_notes.md"
    movie = episode / "animation_en.mp4"
    movies = None
    if issue == "missing":
        notes.unlink()
    elif issue in ("draft", "empty"):
        notes.write_text("# DRAFT" if issue == "draft" else "<!-- only a stamp -->")
    elif issue == "bad-media":
        movie.write_bytes(b"not an mp4")
    elif issue == "bad-hash":
        write(episode / "review.json", json.dumps({"spec": {"sha256": "bad"}}))
    elif issue == "preview":
        write(episode / "review.json", json.dumps({"preview": True}))
    elif issue == "motion":
        write(episode / "build/motion_review.json", json.dumps({"status": "fail"}))
    elif issue == "language":
        movies = {"zh": movie}
    elif issue == "candidate":
        movies = {"en": movie.rename(episode / "candidate.mp4")}
        write(episode / "review.json", "{}")
    elif issue == "symlink":
        (episode / "build/cache").symlink_to(tmp_path, target_is_directory=True)
    elif issue == "outside":
        movies = {"en": movie.rename(tmp_path / movie.name)}
    elif issue == "output-link":
        (tmp_path / "output/视频成品").symlink_to(tmp_path, target_is_directory=True)
    elif issue == "incomplete":
        write(episode / "review.json", "{}")
        movies = {"en": movie, "zh": "animation_zh.mp4"}
    with pytest.raises(ValueError):
        delivery.finalize(episode, movies=movies)
    assert not (tmp_path / "output/制作工程").exists()
    assert (episode / "build/render.log").is_file()


@pytest.mark.parametrize("failure", ["corrupt-archive", "interrupted-delivery", "changed-working-file"])
def test_failed_delivery_keeps_working_files_and_can_resume(episode, monkeypatch, failure):
    copy = delivery._copy

    def interrupted(src, dest):
        if failure == "corrupt-archive" and dest.name == "animation_en.mp4":
            dest.parent.mkdir(parents=True, exist_ok=True)
            return dest.write_bytes(b"corrupt")
        if failure == "interrupted-delivery" and dest.name == "发布文案.md":
            raise OSError("disk full")
        if failure == "changed-working-file" and dest.name == "视频.mp4":
            write(episode / "build/render.log", "new data")
        return copy(src, dest)

    monkeypatch.setattr(delivery, "_copy", interrupted)
    with pytest.raises((ValueError, OSError)):
        delivery.finalize(episode)
    assert (episode / "build/render.log").is_file()
    assert not list(episode.parents[1].rglob(".delivery-*"))
    monkeypatch.setattr(delivery, "_copy", copy)
    public, = delivery.finalize(episode, cleanup=False)
    assert public.name == "英文版"


def test_no_trash_tool_keeps_temporary_file(tmp_path, monkeypatch):
    path = write(tmp_path / "render.log")
    monkeypatch.setattr(shutil, "which", lambda _: None)
    delivery._trash([path])
    assert path.is_file()


def test_parent_folders_are_rejected_before_scanning(episode, monkeypatch):
    monkeypatch.setattr(delivery, "_inventory", lambda _: pytest.fail("scanned previous projects"))
    for parent in (episode.parent, episode.parents[1], episode.parents[2]):
        with pytest.raises(ValueError):
            delivery.finalize(parent)


def test_language_specific_copy_and_shared_series_name(episode, film):
    write(episode / "publish_notes_en.md", "Only for English")
    write(episode / "rendered.json", json.dumps({"lang": "en", "movie": "animation_en.mp4"}))
    en, = delivery.finalize(episode, cleanup=False)
    chinese = episode.with_name("WildHeart-S01E02-Cinema-Doubao")
    write(chinese / "animation.json", json.dumps({"episode": 2, "title": "乌鸦的警告（豆包配音）"}))
    write(chinese / "publish_notes_zh.md", "中文发布文案")
    (chinese / "animation_zh.mp4").write_bytes(film)
    zh, = delivery.finalize(chinese)
    assert zh.parent == en.parent and zh.parent.name == "第02集 乌鸦的警告"
    assert (zh / "发布文案.md").read_text() == "中文发布文案"
    assert (en / "发布文案.md").read_text() == "Only for English"
