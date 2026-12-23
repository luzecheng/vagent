"""File-bound evidence shared by review, pre-render checks and local delivery."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
from tempfile import NamedTemporaryFile
from typing import Any

from .motion import digest, fingerprint

SCHEMA_VERSION = "vagent-video-review-v2"
PROVIDERS = {"gemini", "openai", "agy", "recorded"}


class VideoReviewError(RuntimeError):
    """The current video has no usable review decision."""


def review_options():
    """One policy for production, explicit reviews, local forms and direct delivery."""
    try:
        required = int(os.environ.get("VAGENT_VIDEO_REVIEW_CLEAN_PASSES", "2"))
        maximum = int(os.environ.get("VAGENT_VIDEO_REVIEW_ROUNDS", str(max(3, required))))
    except ValueError as exc:
        raise VideoReviewError("审片轮次配置必须是整数") from exc
    if not 2 <= required <= maximum:
        raise VideoReviewError("至少需要连续两轮审片，最大轮次不得小于通过轮次")
    return dict(provider=os.environ.get("VAGENT_VIDEO_REVIEW", "auto").strip().lower(),
                max_rounds=maximum, clean_passes_required=required)


def _load_review_json(text: str) -> Any:
    """Reject duplicate keys and non-JSON constants, including in nested reviews."""
    def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("重复字段")
        return obj

    def invalid_constant(value: str) -> None:
        raise ValueError(f"非法常量 {value}")

    return json.loads(text, object_pairs_hook=unique_fields, parse_constant=invalid_constant)


def report_paths(folder, lang, stage="final", *, replay=False):
    from ..delivery import _inside

    if lang not in {"zh", "en"} or stage not in {"preview", "final"}:
        raise VideoReviewError("审片语言或阶段无效")
    base = "robot2/review" if (folder / "robot2").is_dir() else "build"
    prefix = "video_review" if stage == "final" else "preview_review"
    if replay:
        prefix += "_replay"
    path = _inside(folder, f"{base}/{prefix}_{lang}.json")
    return path, _inside(folder, path.with_suffix(".md"))


def command(folder, movie, lang, stage):
    argv = ["vagent", "video-review", str(folder), "--lang", lang]
    if stage == "preview":
        argv.extend(["--stage", "preview"])
    else:
        argv.extend(["--video", str(movie)])
    return shlex.join(argv)


@contextmanager
def review_lock(project):
    """Exclude other reviews and delivery while a project's decision is changing."""
    # A directory fd avoids leaving extra files in the editable project.
    fd = os.open(project, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise VideoReviewError("该工程已有审片或交付任务正在执行，请稍后重试") from exc
        yield
    finally:
        os.close(fd)


def _write(path, text):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as dst:
        dst.write(text)
    Path(dst.name).replace(path)


def persist(report, markdown):
    """The JSON is authoritative. Invalidate an earlier pass before any new attempt."""
    path = Path(report["json_path"])
    data = dict(report, record_sha256=fingerprint(report))
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if not report["ok"]:
        _write(path, text)
    _write(Path(report["md_path"]), markdown)
    if report["ok"]:
        _write(path, text)


def require_video_review(folder, movie, lang, *, stage="final", binding=None, minimum=2):
    """Read-only. Never call a service, create a report or rely on a status alone."""
    folder, movie = Path(folder), Path(movie)
    path, _ = report_paths(folder, lang, stage)
    hint = command(folder, movie, lang, stage)
    minimum = max(minimum, review_options()["clean_passes_required"])
    try:
        data = _load_review_json(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError
        seal = data.pop("record_sha256", None)
        rounds = data.get("rounds")
        required = data.get("clean_passes_required")
        count = data.get("consecutive_clean_passes")
        if not (
            seal == fingerprint(data)
            and data.get("schema_version") == SCHEMA_VERSION
            and data.get("status") == "passed" and data.get("ok") is True
            and data.get("lang") == lang and data.get("stage") == stage
            and data.get("binding") == binding and data.get("provider") in PROVIDERS
            and type(required) is int and required >= 2 and type(count) is int
            and isinstance(rounds, list) and max(minimum, required) <= count <= len(rounds)
            and data["video_info"]["has_audio"] is True
            and data["video_info"]["duration_s"] > 0
            and movie.is_file() and not movie.is_symlink()
            and data.get("movie_sha256") == digest(movie)
        ):
            raise ValueError
        for index in range(len(rounds) - count, len(rounds)):
            row = rounds[index]
            if not (
                isinstance(row, dict) and row.get("round") == index + 1
                and row.get("verdict") == "pass" and row.get("flaws") == []
                and row.get("audio_sync_ok") is True and row.get("motion_smooth_ok") is True
                and row.get("movie_sha256") == data["movie_sha256"]
                and row.get("repairs_applied") == [] and row.get("rerendered") is False
            ):
                raise ValueError
        return data
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise VideoReviewError(f"未找到当前版本连续 {minimum} 轮通过的有效带声审片记录。请运行 {hint}") from exc


def shot_review_guidance(round_index):
    """Give local and model reviewers the same checks, with a different focus on each viewing."""
    focus = ("本轮重点看因果和信息揭晓的顺序。" if round_index % 2
             else "本轮重点看接触、支撑和构图，复查上一轮的可疑片段。")
    return focus + (
        "每轮都要完整审听，按画面实际内容检查以下细节。"
        "跨镜头追踪同一物体，对照接触前、受力时和分离后的画面，确认动作确实导致了结果。"
        "转身时看支撑脚、迈步和落脚，留意脚或蹄钉在原地而身体整体旋转、滑步或穿模。"
        "沿画幅四边检查意外黑边、露底和切头。回看揭晓之前的镜头，检查关键物体是否提前入镜，区分有意伏笔。"
        "关键动作要慢放或逐帧复看，记录具体时间和可见变化。"
        "若抽帧或遮挡导致关键动作无法确认，填 fix，标明待复核的时段和原因，不猜测画外发生的事。"
    )


def template(movie, lang, stage, binding, count=2):
    """A local reviewer records one time-coded sound and image observation per viewing."""
    return dict(
        movie_sha256=digest(movie), lang=lang, stage=stage, binding=binding,
        rounds=[dict(watch_for=shot_review_guidance(i), reviewer="", timestamp_s=None,
                     picture="", sound="", verdict="", audio_sync_ok=None, motion_smooth_ok=None,
                     flaws=[]) for i in range(1, count + 1)],
    )


class RecordedReview:
    """Independent observations submitted by the production team, never generic replay data."""

    name = "recorded"
    model = None

    def __init__(self, path, report):
        raw = _load_review_json(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or any(
            key not in raw or raw[key] != report[key] for key in ("movie_sha256", "lang", "stage", "binding")
        ):
            raise VideoReviewError("提交的审片表与当前影片、语言或阶段不匹配")
        self.rows = raw.get("rounds")
        if not isinstance(self.rows, list) or not self.rows:
            raise VideoReviewError("请提交完整的逐轮审片观察")
        self.observations = set()

    def watch(self, movie, *, round_index, duration_s, **kwargs):
        if round_index > len(self.rows):
            raise VideoReviewError("独立审片记录不足，请实际复看后再提交")
        row = self.rows[round_index - 1]
        if not isinstance(row, dict) or not isinstance(row.get("reviewer"), str) or not row["reviewer"].strip():
            raise VideoReviewError("缺少审片人或审片 Agent 名称")
        at = row.get("timestamp_s")
        if type(at) not in (float, int) or not 0 <= at < duration_s:
            raise VideoReviewError("请引用本片内的观察时间点")
        for key in ("picture", "sound"):
            text = row.get(key)
            if not isinstance(text, str):
                raise VideoReviewError("请逐轮记录具体的画面与声音观察")
            marker = re.sub(r"[\W_\d]+", "", text).casefold()
            if len(marker) < 6 or marker in self.observations:
                raise VideoReviewError("请逐轮记录独立的画面与声音观察，不可复制上轮结论")
            self.observations.add(marker)
        return dict(row, summary=f"{row['reviewer']} @ {at}s · {row['picture']} · {row['sound']}")
