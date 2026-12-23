"""Reversible shot preferences and technical observations in the local Studio library.

Human preferences, goal-specific AI judgments and technical results are separate
sources of evidence. Recalling an edit never constitutes production approval.
"""

from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
from time import time_ns

from ..animation.v2.cache import fingerprint
from . import creative, projects

_ORIGIN = {
    "accepted": "human",
    "rejected": "human",
    "ai_preferred": "ai",
    "ai_declined": "ai",
    "verified": "technical",
    "failed": "technical",
}
_PRIORITY = {"technical": 0, "ai": 1, "human": 2}
_SCOPES = {"global": 1, "series": 2, "project": 3}
_CHOICES = {
    "camera": "wide medium close follow reverse two animal robot insert portrait full "
    "tracking static 全景 中景 特写 近景 远景 跟拍 固定 反打",
    "mood": "calm happy worried curious surprised shocked angry sad excited scared relieved "
    "focused neutral alert joy afraid serious nervous confused 专注 平静 担心 好奇 高兴 "
    "惊讶 开心 震惊 难过 紧张 警惕 害怕 生气 放松 疑惑",
    "gaze": "left right up down forward camera audience target prop partner 画左 画右 左 右 "
    "前方 上方 下方 看向镜头 镜头 观众 动作目标 道具 对方 落点",
    "action": "talk walk listen call discover broken wave repair roll spin jump climb point "
    "watch nod run look pause blink react turn 停顿 回头 眨眼 点头 跳跃 观察 走路 奔跑",
}
_ENUM = {key: frozenset(values.split()) for key, values in _CHOICES.items()}
_FILENAME = "records.json"
_LIMIT = 32 * 1024**2


def _string(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\0" in value:
        raise ValueError("记忆字段为空、过长或含非法字符")
    return value


def _reason(board, reason):
    """A reviewer may quote a line when explaining an edit. Keep the quote out of future episodes."""
    note = _string(reason, 1200)
    lines = {str(s.get("text") or "").strip() for s in board["shots"]}
    for line in sorted(lines, key=len, reverse=True):
        if line and line in note:
            note = note.replace(line, "…")
    return note


def _series(project, board):
    series = str(board.get("series") or "").strip().casefold()
    title = str(board.get("title") or "").strip().lstrip("《").casefold()
    name = Path(project).name.casefold()
    for key, prefix in (("curly", "卷卷照相馆"), ("wildheart", "荒野之心")):
        if (
            series.replace(" ", "") in (key, prefix)
            or title.startswith(prefix)
            or name.startswith(key + "-")
        ):
            return key
    if str(board.get("video") or "").startswith("robot2") or name.startswith("robot2-"):
        return "robot2"
    return series


def _shot(board, shot):
    if isinstance(shot, dict):
        return shot
    matches = [s for s in board["shots"] if s.get("id") == shot]
    if len(matches) != 1:
        raise ValueError("镜头不存在或编号重复")
    return matches[0]


def _clock(board, s):
    fps, frames = board.get("fps"), s.get("frames")
    if (
        type(fps) is not int
        or not 1 <= fps <= 120
        or type(frames) is not int
        or not 1 <= frames <= fps * 3600
    ):
        raise ValueError("需要有效的镜头帧率与帧数")
    return fps, frames


def portable(board: dict, shot: str | dict, patch: dict) -> dict:
    """Keep only bounded absolute settings. Freeform prose, media and dependencies stay local."""
    s = _shot(board, shot)
    fps, frames = _clock(board, s)
    if not isinstance(patch, dict):
        raise ValueError("修改内容必须是对象")
    out = {}
    for key, value in patch.items():
        if key in _ENUM and isinstance(value, str) and value in _ENUM[key]:
            out[key] = value
        elif key in ("zoom", "pan_x", "pan_y") and type(value) in (float, int):
            if 1 <= value <= 1.5 if key == "zoom" else -0.5 <= value <= 0.5:
                out[key] = float(value)
        elif key == "hold" and type(value) is int and 0 <= value <= fps:
            out[key] = value
        elif (
            key == "frames"
            and type(value) is int
            and 0 < value <= fps * 3600
            and abs(value - frames) <= min(fps, frames // 2)
        ):
            out[key] = value
    if out.get("hold", s.get("hold", 0)) >= out.get("frames", frames) or any(
        key in patch and key not in out for key in ("hold", "frames")
    ):
        out.pop("hold", None)
        out.pop("frames", None)
    return out


def _context(board, s, series):
    """Never retain narration or free-text direction as matching features."""
    fps, frames = _clock(board, s)
    beat = str(s.get("beat") or "").strip().casefold()
    action = str(s.get("action") or "").strip().casefold()
    cue = creative._cue(s, presenter=series == "robot2")[0]
    return dict(
        fps=fps,
        frames=frames,
        beat=fingerprint(beat) if beat else "",
        action=fingerprint(action) if action else "",
        cue=cue,
        side=creative._side(s),
    )


@contextmanager
def _storage(root: Path, write: bool):
    """Pin the directory and serialize writers. Readers get one atomic snapshot."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in (projects.FOLDER, "memory"):
            if write:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                if write:
                    raise
                yield None
                return
            os.close(fd)
            fd = child
        # records.json is atomically replaced. Lock its stable parent descriptor
        # so concurrent first writes need no separately created lock file.
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield fd
    finally:
        os.close(fd)


def _load(fd):
    if fd is None:
        return []
    try:
        handle = os.open(_FILENAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return []
    with os.fdopen(handle, "rb") as stream:
        meta = os.fstat(handle)
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_size > _LIMIT:
            raise ValueError("记忆文件无效或过大")
        doc = json.load(stream)
    rows = doc.get("rows") if isinstance(doc, dict) else None
    if not isinstance(rows, list) or doc.get("schema") != 1 or doc.get("digest") != fingerprint(rows):
        raise ValueError("记忆文件校验失败，未覆盖原记录")
    for row in rows:
        # Upgrade pre-AI records in memory without changing their IDs or writing on reads.
        if not isinstance(row, dict) or not isinstance(row.get("verdict"), str):
            raise ValueError("记忆反馈无效")
        origin = _ORIGIN.get(row["verdict"])
        if (
            not origin
            or row.setdefault("origin", origin) != origin
            or row.get("technical") is not (origin == "technical")
        ):
            raise ValueError("记忆反馈来源无效")
    return rows


def _save(fd, rows):
    data = json.dumps(
        dict(schema=1, rows=rows, digest=fingerprint(rows)),
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    if len(data) > _LIMIT:
        raise ValueError("记忆文件已满，请归档或撤销旧记录")
    tmp = "." + secrets.token_hex(16)
    handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, _FILENAME, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        try:
            os.unlink(tmp, dir_fd=fd)
        except FileNotFoundError:
            pass


def learn(
    root: Path,
    *,
    project: str,
    board: dict,
    source: str,
    version: str,
    shot: str,
    patch: dict,
    verdict: str,
    reason: str,
    evidence: str,
    scope: str = "series",
    goal: str = "",
) -> dict:
    """Record one attributable event. Pass the board from before the edit."""
    if (
        not isinstance(verdict, str)
        or verdict not in _ORIGIN
        or not isinstance(scope, str)
        or scope not in _SCOPES
    ):
        raise ValueError("反馈类型或记忆范围无效")
    origin = _ORIGIN[verdict]
    _string(project, 512)
    if Path(project).is_absolute() or ".." in Path(project).parts:
        raise ValueError("需要作品库内的项目名称")
    lang = board.get("lang")
    if lang not in ("zh", "en"):
        raise ValueError("请指定语言")
    _string(shot, 150)
    s = _shot(board, shot)
    clean = portable(board, s, patch)
    if not clean or clean != patch:
        raise ValueError("仅允许可复用的镜头参数")
    series = _series(project, board)
    if scope == "series" and not series:
        scope = "project"
    event = dict(
        project=project,
        lang=lang,
        series=series,
        scope=scope,
        source=_string(source, 256),
        version=_string(version, 256),
        shot=shot,
        patch=clean,
        verdict=verdict,
    )
    if origin == "ai":
        event["goal_hash"] = fingerprint(_string(goal, 1000).strip())
    # A replay of the same edit cannot acquire extra votes by changing the explanation.
    row = dict(
        event,
        id=fingerprint(event),
        origin=origin,
        technical=origin == "technical",
        reason=_reason(board, reason),
        evidence=_string(evidence, 1024),
        match=_context(board, s, series),
        time=time_ns(),
    )
    with _storage(root, True) as fd:
        rows = _load(fd)
        for other in rows:
            if other["id"] == row["id"]:
                return other
        _save(fd, [*rows, row])
    return row


def history(root: Path) -> list[dict]:
    """Newest first. No directories are created by read operations."""
    with _storage(root, False) as fd:
        return _load(fd)[::-1]


def forget(root: Path, record_id: str) -> dict:
    if not isinstance(record_id, str) or not re.fullmatch("[0-9a-f]{64}", record_id):
        raise ValueError("记忆编号无效")
    with _storage(root, True) as fd:
        rows = _load(fd)
        keep = [r for r in rows if r["id"] != record_id]
        changed = len(keep) < len(rows)
        if changed:
            _save(fd, keep)
    return dict(id=record_id, forgotten=changed)


def _match(row, project, series, s, current):
    prev = row["match"]
    if row["scope"] == "series" and (not series or row["series"] != series):
        return False
    if row["scope"] == "project" and row["project"] != project:
        return False
    if prev["beat"] != current["beat"] or prev["action"] != current["action"]:
        return False
    if not prev["action"] and prev["cue"] != current["cue"]:
        return False
    if not prev["beat"] and not prev["action"] and prev["cue"] == "observe":
        # No identifiable dramatic context, so keep even a global hint tied to this shot.
        if (project, s["id"]) != (row["project"], row["shot"]):
            return False
    if row["technical"] and (prev["fps"], prev["frames"]) != (current["fps"], current["frames"]):
        return False
    return True


def _overlap(a, b):
    return any(a[k] != b[k] for k in a.keys() & b.keys())


def _shot_feedback(rows, project, board, series, shot):
    now = _context(board, shot, series)
    positive, veto, accepted = [], [], []
    for r in rows:
        if not _match(r, project, series, shot, now):
            continue
        patch = r["patch"].copy()
        prev = r["match"]
        if (prev["fps"], prev["frames"]) != (now["fps"], now["frames"]):
            patch.pop("frames", None)
            patch.pop("hold", None)
        if prev["side"] != now["side"]:
            patch.pop("pan_x", None)
            patch.pop("gaze", None)
        patch = portable(board, shot, patch)
        if not patch:
            continue
        if r["verdict"] in ("failed", "rejected", "ai_declined"):
            # Failed technical checks and human rejection apply to every source.
            veto.append((patch, r["verdict"] == "ai_declined"))
            continue
        positive.append((r, patch))
        if r["verdict"] == "accepted":
            accepted.append(patch)
    # An approval must cover all the declined settings, not just one shared key.
    veto = [
        (patch, ai)
        for patch, ai in veto
        if not ai or not any(patch.items() <= approval.items() for approval in accepted)
    ]
    return positive, veto


def _suggestions(shot, positives, veto):
    positive = {}
    for r, patch in positives:
        rank = (_PRIORITY[r["origin"]], _SCOPES[r["scope"]])
        key = rank, fingerprint(patch)
        if key not in positive:
            positive[key] = dict(
                id=r["id"],
                verdict=r["verdict"],
                technical=r["technical"],
                reason=r["reason"],
                patch=patch,
                votes=0,
                origin=r["origin"],
            )
        positive[key]["votes"] += 1
    allowed = []
    for (rank, _), item in positive.items():
        patch = item["patch"]
        if any(
            patch.keys() & v.keys() and not _overlap(patch, v)
            for v, ai_only in veto
            if not (ai_only and item["origin"] == "human")
        ):
            continue
        # Repetition can only break ties within the same origin and scope.
        item["score"] = 100 * rank[0] + 10 * rank[1] + min(9, item["votes"])
        allowed.append(item)
    # A preference already satisfied still outranks incompatible suggestions.
    return [
        a
        for a in sorted(allowed, key=lambda x: -x["score"])
        if any(shot.get(k) != v for k, v in a["patch"].items())
        and not any(
            b is not a
            and b["score"] >= a["score"]
            and (a["patch"] == b["patch"] or _overlap(a["patch"], b["patch"]))
            for b in allowed
        )
    ]


def _feedback(root, project, board, goal):
    if not isinstance(goal, str):
        raise ValueError("创作目标必须是文本")
    goal_hash = fingerprint(_string(goal, 1000).strip()) if goal.strip() else None
    rows = [
        r
        for r in history(root)
        if r["lang"] == board["lang"]
        and (r["origin"] != "ai" or (goal_hash and r.get("goal_hash") == goal_hash))
    ]
    series = _series(project, board)
    for shot in board["shots"]:
        yield shot, _shot_feedback(rows, project, board, series, shot)


def recall(root: Path, *, project: str, board: dict, goal: str = "") -> dict[str, list[dict]]:
    """Suggest absolute edits; never apply them, approve a cut or execute project code."""
    return {
        shot["id"]: _suggestions(shot, *feedback)
        for shot, feedback in _feedback(root, project, board, goal)
    }


def vetoes(root: Path, *, project: str, board: dict, goal: str = "") -> dict[str, list[dict]]:
    """Return only the settings to avoid retrying automatically, without reviewer comments."""
    result = {}
    for shot, (_, veto) in _feedback(root, project, board, goal):
        unique = {frozenset(patch.items()): patch for patch, _ in veto}
        result[shot["id"]] = list(unique.values())
    return result
