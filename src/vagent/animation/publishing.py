"""Offline publishing sidecars for Curly's Photo Studio. No platform access."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from ..publish.youtube import PublishError, read_post
from .curly.posts import POSTS

SERIES = "卷卷照相馆"
FORMATS = {"vagent.cinema.episode/1", "vagent.curly.episode/1", "vagent.animation/2"}
FIELDS = frozenset(POSTS[1])


def _read(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a local file: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected an object in {path}")
    return data


def _episode(board):
    title = board.get("title", "")
    match = re.fullmatch(r"卷卷照相馆\s*(\d*)\s*·\s*(.+)", title)
    if not match or board.get("format") not in FORMATS:
        raise ValueError(f"Not a Curly episode: {title}")
    story = re.sub(r"\s*(?:·\s*V\d+(?:\.\d+)*|（坐姿修正版）|（动态分镜）)$", "", match[2]).strip()
    number = board.get("episode") or match[1]
    if not number and story == POSTS[1]["story"]:
        number = 1  # The original film and its V2 remaster predate numbered titles.
    if not str(number).isdecimal() or int(number) < 1 or (match[1] and int(match[1]) != int(number)):
        raise ValueError(f"Missing or conflicting episode number: {title}")
    return int(number), story


def _copy(root, board, number, story):
    custom = root / "publish_copy.json"
    if custom.exists() or custom.is_symlink():
        post = _read(custom)
        if post.get("story") != story or any(
            not isinstance(post.get(k), str) or not post[k].strip() for k in FIELDS
        ):
            raise ValueError(f"Check story and all publication fields in {custom}")
        return post, False
    if POSTS.get(number, {}).get("story") == story:
        return POSTS[number], False

    # Keep an unedited new production usable offline, without guessing the ending.
    opening = " ".join(s.get("text") or s.get("visual", "") for s in board.get("shots", [])[:2])
    intro = board.get("synopsis") or opening.strip() or f"今天卷卷要拍的这张照片，题目叫《{story}》。"
    return dict(
        story=story, douyin_title=story, douyin_body=intro, douyin_topics="松鼠卷卷 动物喜剧",
        red_title=f"卷卷照相馆｜{story}", red_body=intro, red_topics="无对白动画 亲子共看",
        cover=story, question="你最想把哪个瞬间洗成照片？",
        youtube_title=board.get("title_en") or f"Photo of the Day #{number:02d}",
        youtube_body=board.get("synopsis_en") or (
            "Join Curly the squirrel for a new portrait session in this wordless animated comedy. "
            "Which moment would you keep as a photograph?"
        ),
        youtube_tags="squirrel, animal comedy, wordless animation", youtube_topics="AnimalComedy",
    ), True


def _topics(words):
    return " ".join(dict.fromkeys("#" + w.lstrip("#") for w in words.split() if w.strip("#")))


def _markdown(number, movie, post, draft, needs_review):
    status = "动态分镜草稿，勿作成片发布" if draft else "成片"
    if needs_review:
        status += " · 待按本集剧情审校中英文文案"
    text = f"""# 《卷卷照相馆》第 {number:02d} 集 · {post['story']}

{status}　{movie}

## 抖音

**标题**

{post['douyin_title']}

**内容简介**

{post['douyin_body']}

**话题**

{_topics('卷卷照相馆 原创动画 ' + post['douyin_topics'])}

## 小红书

**标题**

{post['red_title']}

**正文**

{post['red_body']}

{post['question']}

**话题**

{_topics('卷卷照相馆 ' + post['red_topics'])}

**封面短句**

{post['cover']}

## YouTube（English）
Title: {post['youtube_title']} | Curly's Photo Studio Ep. {number:02d}
Tags: Curly's Photo Studio, animated short, {post['youtube_tags']}
Description:
{post['youtube_body']}

{_topics('CurlysPhotoStudio Animation ' + post['youtube_topics'])}
"""
    try:
        read_post(text)
    except PublishError as exc:
        raise ValueError(str(exc)) from exc
    return text.encode("utf-8")


def _stamp(body):
    return f"<!-- vagent-publish {hashlib.sha256(body).hexdigest()} -->\n".encode()


def write_notes(root: Path, *, draft: bool = False) -> Path:
    """Bind copy to the released edit. Preserve hand edits and never promote previews."""
    root = Path(root)
    board = _read(root / ("animation.json" if draft else "rendered.json"))
    number, story = _episode(board)
    if not draft and board.get("production") == "animatic":
        raise ValueError("Use --draft for an animatic")
    movie = "preview.mp4" if draft else board.get("movie", "animation_zh.mp4")
    if not isinstance(movie, str) or not re.fullmatch(r"[\w-]+\.mp4", movie) or (
        not draft and movie == "preview.mp4"
    ):
        raise ValueError(f"Invalid episode movie: {movie}")
    video = root / movie
    if video.is_symlink() or not video.is_file() or not video.stat().st_size:
        raise ValueError(f"Episode video missing: {video}")
    from ..qa.motion_review import write_checks

    write_checks(root, board, movie=None if draft else video)
    target = root / ("publish_notes_draft.md" if draft else "publish_notes.md")
    if target.is_symlink():
        raise ValueError(f"Refusing symlink: {target}")
    original = target.read_bytes() if target.exists() else None
    if original is not None:
        header, _, body = original.partition(b"\n")
        if header + b"\n" != _stamp(body):
            return target  # An editor owns this file.
    post, review = _copy(root, board, number, story)
    body = _markdown(number, movie, post, draft, review)
    data = _stamp(body) + body
    if data != original:
        with NamedTemporaryFile(dir=root, delete=False) as tmp:
            tmp.write(data)
        temp = Path(tmp.name)
        try:
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    return target
