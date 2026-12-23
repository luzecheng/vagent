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


def review_movie(folder, movie, lang):
    from vagent.qa.video_review import run_video_review_loop

    class Review:
        name = "gemini"

        def watch(self, movie, **kwargs):
            return dict(verdict="pass", audio_sync_ok=True, motion_smooth_ok=True, flaws=[])

    run_video_review_loop(folder, movie=movie, lang=lang, adapter=Review())


@pytest.fixture
def episode(tmp_path, monkeypatch, film):
    root = tmp_path / "output/Animation-Studio/WildHeart-S01E02-Cinema-EN"
    write(root / "animation.json", json.dumps(dict(series="Wild Heart", episode=2, title="The Crow")))
    write(root / "review.json", json.dumps(dict(file="animation_en.mp4", fully_decoded=True)))
    write(root / "publish_notes.md", "Why won't Ink let Ash cross the bridge?")
    write(root / "build/render.log")
    (root / "animation_en.mp4").write_bytes(film)
    review_movie(root, root / "animation_en.mp4", "en")
    monkeypatch.setattr(delivery, "_trash", lambda paths: pytest.fail(f"Unexpected cleanup {paths}"))
    return root


def test_archive_before_scoped_cleanup_and_safe_retry(tmp_path, episode, film, monkeypatch):
    base = tmp_path / "output"
    public = base / "视频成品/荒野之心/第02集 乌鸦的警告/英文版"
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
        assert (public / "视频.mp4").read_bytes() == film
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
    # Animation-Studio projects stay in place without creating a duplicate under 制作工程.
    assert not (base / "制作工程").exists()
    for path in junk:
        assert not path.exists()
    for rel in protected:
        assert (episode / rel).is_file()
    (episode / "animation_en.mp4").write_bytes(b"changed")
    assert (public / "视频.mp4").read_bytes() == film


def test_real_cli_plan_and_no_clean(episode, tmp_path):
    script = Path(__file__).resolve().parents[1] / "skill/make-video/clean_output.py"
    args = [sys.executable, str(script), str(episode), "--label", "第二版"]
    result = subprocess.run(args, capture_output=True, text=True, check=True)
    assert "build/render.log" in result.stdout
    assert not (tmp_path / "output/视频成品").exists()
    assert not (tmp_path / "output/制作工程").exists()
    subprocess.run([*args, "--go", "--no-clean"], check=True)
    assert (tmp_path / "output/视频成品/荒野之心/第02集 乌鸦的警告/第二版/英文版/视频.mp4").is_file()
    assert (episode / "build/render.log").is_file()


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


@pytest.mark.parametrize("failure", ["corrupt-delivery", "interrupted-delivery", "changed-working-file"])
def test_failed_delivery_keeps_working_files_and_can_resume(episode, monkeypatch, failure):
    copy = delivery._copy

    def interrupted(src, dest):
        if failure == "corrupt-delivery" and dest.name == "视频.mp4":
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
    review_movie(chinese, chinese / "animation_zh.mp4", "zh")
    zh, = delivery.finalize(chinese)
    assert zh.parent == en.parent and zh.parent.name == "第02集 乌鸦的警告"
    assert (zh / "发布文案.md").read_text() == "中文发布文案"
    assert (en / "发布文案.md").read_text() == "Only for English"


@pytest.fixture
def wild_pair(tmp_path, film):
    studio = tmp_path / "output/Animation-Studio"
    zh = studio / "S02E03-WildHeart-Cinema"
    en = zh.with_name(zh.name + "-EN")
    for root, lang, notes in [(zh, "zh", "# 林间\n\n谁在敲门？\n"), (en, "en", "# The Woods\n\nWho knocked?\n")]:
        board = dict(series="荒野之心", season=2, episode=3, title="林间")
        if lang == "en":
            board["lang"] = lang
        write(root / "animation.json", json.dumps(board))
        write(root / "publish_notes.md", notes)
        movie = root / f"animation_{lang}.mp4"
        # An empty MP4 free box makes the two tracks distinguishable.
        movie.write_bytes(film if lang == "zh" else film + b"\x00\x00\x00\x08free")
        write(root / "review.json", json.dumps(dict(file=movie.name, lang=lang)))
        review_movie(root, movie, lang)
    return zh, en, tmp_path / "output/视频成品/荒野之心/第02季/第03集 林间"


def test_wildheart_shared_delivery_from_either_project(wild_pair):
    zh, en, public = wild_pair
    assert delivery.finalize(zh, dry_run=True) == [public]
    assert not public.exists()
    assert delivery.finalize(en, movies={"en": en / "animation_en.mp4"}) == [public]
    assert delivery.finalize(zh) == [public]
    assert list(public.parent.iterdir()) == [public]
    assert {p.name for p in public.iterdir()} == {"中文版.mp4", "英文版.mp4", "发布文案.md"}
    assert (public / "中文版.mp4").read_bytes() == (zh / "animation_zh.mp4").read_bytes()
    assert (public / "英文版.mp4").read_bytes() == (en / "animation_en.mp4").read_bytes()
    notes = public / "发布文案.md"
    assert notes.read_text() == "# 林间\n\n谁在敲门？\n\n---\n\n# The Woods\n\nWho knocked?\n"
    notes.write_text("手改文案")
    assert delivery.finalize(en) == [public.with_name("第03集 林间 (2)")]
    assert notes.read_text() == "手改文案"


def test_wildheart_automatic_delivery_waits_for_both_reviews(wild_pair, monkeypatch):
    from vagent.animation.cli import _deliver
    from vagent.qa import video_review

    zh, en, public = wild_pair
    for root in (zh, en):
        shutil.copyfile(root / "animation.json", root / "rendered.json")
    monkeypatch.setattr(video_review, "ensure_video_review", lambda *a, **kw: dict(
        status="passed", consecutive_clean_passes=2, clean_passes_required=2, md_path="review.md"))
    report = en / "build/video_review_en.json"
    saved = report.rename(en / "pending.json")
    _deliver(zh)
    assert not public.exists()
    saved.rename(report)
    _deliver(en)
    assert {p.name for p in public.iterdir()} == {"中文版.mp4", "英文版.mp4", "发布文案.md"}


@pytest.mark.parametrize("issue", ["episode", "notes", "review", "lock"])
def test_wildheart_checks_both_projects_before_delivery(wild_pair, issue):
    zh, en, public = wild_pair
    if issue == "episode":
        board = json.loads((en / "animation.json").read_text())
        write(en / "animation.json", json.dumps(dict(board, episode=4)))
    elif issue == "notes":
        write(en / "publish_notes.md", "# DRAFT")
    elif issue == "review":
        write(en / "build/video_review_en.json", "{}")
    if issue == "lock":
        with delivery.review_lock(en), pytest.raises(ValueError, match="已有审片"):
            delivery.finalize(zh)
    else:
        with pytest.raises(ValueError):
            delivery.finalize(zh)
    assert not public.parent.exists()


@pytest.mark.parametrize("shared", [False, True])
def test_bilingual_episode_flat_package_preserves_copy_and_prior_edits(tmp_path, film, shared):
    root = tmp_path / "output/制作工程/第2集"
    public = tmp_path / "output/视频成品/第2集"
    movies = {"en": "robot2/robot2_en_portrait.mp4", "zh": "robot2/robot2_portrait.mp4"}
    (root / "robot2").mkdir(parents=True)
    english = film + b"\x00\x00\x00\x08free"
    for lang, rel in movies.items():
        (root / rel).write_bytes(english if lang == "en" else film)
        review_movie(root, root / rel, lang)
    if shared:
        expected = "# 共用说明\n\n## 中文版（视频号 / 小红书 / 抖音）\n中文标题\n\n## English Version (YouTube Shorts / X)\nEnglish title\n"
        write(root / "publish_notes.md", expected)
    else:
        write(root / "publish_notes_zh.md", "# 中文标题\n")
        write(root / "publish_notes_en.md", "# English title\n")
        expected = "# 中文标题\n\n---\n\n# English title\n"
    assert delivery.finalize(root, movies=movies, dry_run=True) == [public]
    assert not public.exists()
    for _ in range(2):
        assert delivery.finalize(root, movies=movies, cleanup=False) == [public]
    assert {p.name for p in public.iterdir()} == {"中文版.mp4", "英文版.mp4", "发布文案.md"}
    assert (public / "中文版.mp4").read_bytes() == film
    assert (public / "英文版.mp4").read_bytes() == english
    assert (public / "发布文案.md").read_text() == expected
    # A later explicit single-language export must leave this bilingual package intact.
    single, = delivery.finalize(root, movies={"zh": movies["zh"]}, cleanup=False)
    assert (single / "视频.mp4").read_bytes() == film
    assert {p.name for p in public.iterdir()} == {"中文版.mp4", "英文版.mp4", "发布文案.md"}
    assert delivery.finalize(root, movies=movies, cleanup=False) == [public]
    write(public / "发布文案.md", "手动编辑")
    assert delivery.finalize(root, movies=movies, cleanup=False) == [public.with_name("第2集 (2)")]
    assert (public / "发布文案.md").read_text() == "手动编辑"
