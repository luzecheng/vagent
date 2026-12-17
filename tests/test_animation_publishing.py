import json
from zipfile import ZipFile

import pytest

from vagent import cli
from vagent.animation.curly.posts import POSTS
from vagent.animation.publishing import write_notes
from vagent.publish.youtube import read_post


def release(root, title, **options):
    board = {"format": "vagent.cinema.episode/1", "title": "卷卷照相馆 " + title, **options}
    (root / "rendered.json").write_text(json.dumps(board))
    (root / "animation_zh.mp4").write_bytes(b"film")
    return board


@pytest.mark.parametrize("episode", [1, 2, 3, 4, 5])
def test_editorial_posts(tmp_path, episode):
    copy = POSTS[episode]
    title = f"{episode:02d} · " + copy["story"]
    if episode == 4:
        title += "（坐姿修正版）"
    release(tmp_path, title)
    (tmp_path / "animation.json").write_text("{}")  # unsaved changes to a future edit
    path = write_notes(tmp_path)
    text = path.read_text()
    assert path == tmp_path / "publish_notes.md"
    assert "坐姿修正" not in text and "待按" not in text
    assert all(s in text for s in ("## 抖音", "## 小红书", "#卷卷照相馆", copy["cover"], copy["question"]))
    assert copy["douyin_title"] != copy["red_title"]
    yt = read_post(text)
    assert yt.title.startswith(copy["youtube_title"]) and yt.title.endswith(f"{episode:02d}")
    assert len(yt.tags) >= 4 and "#CurlysPhotoStudio" in yt.description
    assert yt.description.startswith(copy["youtube_body"])
    assert copy["red_title"] not in yt.description


def test_cli_batch_local_only(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "load_env_file", lambda: pytest.fail("must stay offline"))
    v2 = tmp_path / "V2"
    v2.mkdir()
    release(tmp_path, "· 就差这一根！", format="vagent.curly.episode/1")
    release(v2, "· 就差这一根！ · V2", format="vagent.animation/2", movie="optimized.mp4")
    (v2 / "optimized.mp4").write_bytes(b"film")
    assert cli.main(["animation", "notes", str(tmp_path), str(v2)]) == 0
    assert "animation_zh.mp4" in (tmp_path / "publish_notes.md").read_text()
    assert "optimized.mp4" in (v2 / "publish_notes.md").read_text()


def test_draft_never_replaces_release(tmp_path):
    release(tmp_path, "04 · 到底谁在眨眼？")
    final = write_notes(tmp_path)
    original = final.read_bytes()
    board = dict(format="vagent.cinema.episode/1", title="卷卷照相馆 05 · 一张空照片（动态分镜）",
                 production="animatic", episode=5)
    (tmp_path / "animation.json").write_text(json.dumps(board))
    (tmp_path / "preview.mp4").write_bytes(b"draft")
    draft = write_notes(tmp_path, draft=True)
    assert draft.name == "publish_notes_draft.md" and "动态分镜草稿" in draft.read_text()
    assert "Chameleon" in draft.read_text()
    assert final.read_bytes() == original


def test_future_episode_override_and_hand_edits(tmp_path):
    release(tmp_path, "06 · 寄错的信", shots=[{"text": "信封自己跳了起来。"}])
    path = write_notes(tmp_path)
    assert "信封自己跳了起来。" in path.read_text() and "待按" in path.read_text()
    post = dict(POSTS[1], story="寄错的信", red_title="这封信会跳舞", youtube_title="A Dancing Letter")
    (tmp_path / "publish_copy.json").write_text(json.dumps(post))
    assert "这封信会跳舞" in write_notes(tmp_path).read_text()
    assert "待按" not in path.read_text() and "A Dancing Letter" in read_post(path.read_text()).title
    before = path.stat().st_mtime_ns
    assert write_notes(tmp_path).stat().st_mtime_ns == before
    edit = path.read_text().replace("会跳舞", "在跳舞")
    path.write_text(edit)
    assert write_notes(tmp_path).read_text() == edit


@pytest.mark.parametrize("options", [
    dict(episode=3), dict(format="vagent.curly/1"), dict(production="animatic"),
    dict(movie="../external.mp4"), dict(movie="preview.mp4"), dict(movie="missing.mp4")
])
def test_skip_non_release_or_wrong_episode(tmp_path, options):
    release(tmp_path, "04 · 到底谁在眨眼？", **options)
    with pytest.raises(ValueError):
        write_notes(tmp_path)
    assert not (tmp_path / "publish_notes.md").exists()


def test_reject_wrong_custom_copy_and_symlinks(tmp_path):
    release(tmp_path, "04 · 到底谁在眨眼？")
    custom = tmp_path / "publish_copy.json"
    custom.write_text(json.dumps(POSTS[2]))
    with pytest.raises(ValueError, match="story"):
        write_notes(tmp_path)
    (tmp_path / "publish_notes.md").symlink_to(custom)
    with pytest.raises(ValueError, match="symlink"):
        write_notes(tmp_path)


def test_pack_creates_and_checksums_notes(tmp_path, monkeypatch):
    from vagent.animation.cinema_ep2 import workflow

    board = release(tmp_path, "02 · 长颈鹿的半张脸", shots=[])
    monkeypatch.setattr(workflow, "verify", lambda root: None)
    monkeypatch.setattr(workflow, "board_at", lambda root: board)
    (tmp_path / "build").mkdir()
    for name in ("animation.json script_zh.txt HalfFace.blend review.json portrait.jpg shots.jpg "
                 "studio.html build/cover.jpg build/board.json build/frame-0001.jpg build/mix.wav "
                 "build/sound.json build/poses.json build/take.json build/readback.json "
                 "build/retake.json 制作说明.md").split():
        (tmp_path / name).write_text("fixture")
    with ZipFile(workflow._zip(tmp_path)) as z:
        assert z.read("HalfFace/publish_notes.md") == (tmp_path / "publish_notes.md").read_bytes()
        assert b"  publish_notes.md\n" in z.read("HalfFace/SHA256SUMS")


def test_gallery_recovers_new_episode_and_keeps_drafts_separate(tmp_path):
    from vagent.animation.viewer import library

    for name in ("release", "draft"):
        root = tmp_path / name
        (root / "build").mkdir(parents=True)
        (root / "studio.html").write_text("review")
        board = dict(format="vagent.cinema.episode/1", title="卷卷照相馆 06 · 寄错的信",
                     duration=60, fps=24, shots=[dict(id="one", start=0, text="信封自己跳了起来。")])
        for path in ("animation.json", "build/board.json"):
            (root / path).write_text(json.dumps(board))
        if name == "release":
            (root / "rendered.json").write_text(json.dumps(board))
            (root / "animation_zh.mp4").write_bytes(b"master")
        else:
            (root / "preview.mp4").write_bytes(b"preview")
            write_notes(root, draft=True)
    gallery = library(tmp_path).read_text()
    assert "release/publish_notes.md" in gallery and "draft/publish_notes_draft.md" in gallery
    assert "信封自己跳了起来。" in (tmp_path / "release/publish_notes.md").read_text()
    assert not (tmp_path / "draft/publish_notes.md").exists()
