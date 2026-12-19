"""Local, reversible AI observations with their frame and evidence identifiers.

These are hints for subsequent visual inspections. They cannot approve a film,
apply a patch, or contribute votes to the Studio user preference store.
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
import unicodedata

from ..animation.v2.cache import fingerprint

_MAX_ROWS = 512
_MAX_BYTES = 8 * 1024**2
_FILE = "records.json"
_HEX = re.compile("[0-9a-f]{64}")
_RANGES = {
    "lens": (0.9, 1.12),
    "shift_x": (-0.045, 0.045),
    "shift_y": (-0.045, 0.045),
    "exposure": (-0.6, 0.6),
}
_PRIVATE = re.compile(
    r"(?:https?|file|data|blob|ftp|ssh):|www\.|@|\.env\b|(?:[a-z]:|~)[/\\]|"
    r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b|[a-z0-9-]+\.(?:lan|internal|local|corp|intranet)\b|"
    r"api[-_ ]?key|authorization|password|passwd|bearer\s|cookie|secret|token|private[-_ ]?key|"
    r"密码|密钥|令牌|凭证|sk-[a-z0-9_-]{8,}|[a-z0-9_+=-]{48,}",
    re.I,
)
_ERROR = re.compile(
    r"^error\b|\berror:|\b(?:exception|traceback|timeout|timed out|unavailable|failed to load|missing image)\b|"
    r"无法(?:读取|加载|获取|查看)(?:画面|帧|图像|图片|模型)|"
    r"(?:模型|接口|服务|渲染|截图|调用|审片)(?:报错|失败|超时|不可用)|缺少(?:图片|证据|图像)",
    re.I,
)
# Match a small vocabulary across episodes. Raw scene and dialogue text is never stored.
_CUES = {
    "wide": r"\bwide\b|全景|远景",
    "close": r"\bclose|特写|近景",
    "tracking": r"tracking|follow|跟拍|追逐",
    "portrait": r"portrait|肖像|合影|合照",
    "backlight": r"backlit|backlight|逆光|轮廓光",
    "warm": r"\bwarm|暖色|暖光|暖调",
    "cool": r"\bcool|冷色|冷光|冷调",
    "dark": r"night|low[- ]key|夜|暗光",
    "water": r"\brain|\briver|water|雨|河|水面",
    "felt": r"felt|毛毡|绒毛",
    "run": r"\brun|chase|奔跑|冲刺",
    "jump": r"jump|leap|跳|腾空",
    "contact": r"grip|touch|contact|接过|抓住|握住|触碰|接触",
    "gaze": r"gaze|look|回头|看向|对视|视线",
    "reaction": r"react|blink|surpris|眨眼|惊讶|愣住|反应",
    "choice": r"choice|改变主意|选择",
    "setup": r"setup|铺垫",
    "attempt": r"attempt|初次尝试",
    "escalation": r"escalation|升级",
    "obstacle": r"obstacle|受阻",
    "goal": r"\bgoal\b|目标",
    "payoff": r"payoff|收尾|落点",
}


def _tags(context) -> list[str]:
    if isinstance(context, dict):
        fields = ("beat", "action", "text", "result", "camera", "style", "scene", "mood", "gaze")
        context = " ".join(context[k][:1000] for k in fields if isinstance(context.get(k), str))
    if not context:
        return []
    if not isinstance(context, str):
        raise ValueError("请提供镜头说明或分镜")
    text = context[:10000].casefold()
    return sorted(key for key, pattern in _CUES.items() if re.search(pattern, text))


def _text(value, limit, *, project=False, note=False):
    if not isinstance(value, str) or len(value) > (4096 if note else limit):
        raise ValueError("视觉记忆字段无效或过长")
    value = value.strip()
    if note:
        value = " ".join(value.split())
    checked = unicodedata.normalize("NFKC", value)
    if (
        not value
        or any(unicodedata.category(c).startswith("C") for c in checked)
        or _PRIVATE.search(checked)
        or "\\" in checked
        or ("/" in checked and not project)
        or (project and (checked.startswith("/") or ".." in checked.split("/")))
    ):
        raise ValueError("视觉记忆字段含路径、敏感信息或无效内容")
    if note and _ERROR.search(checked):
        raise ValueError("运行错误不能作为视觉观察")
    return value[:limit].rstrip()


def _scope(series, project, shot):
    return dict(
        series="" if series == "" else _text(series, 150),
        project=_text(project, 512, project=True),
        shot=_text(shot, 150),
    )


def _series_key(series: str) -> str:
    key = series.strip("《》").casefold()
    return {"卷卷照相馆": "curly", "荒野之心": "wildheart"}.get(key, key)


def _event(*, series, project, shot, category, outcome, evidence, frame, patch, source):
    if (
        category not in ("style", "performance", "failure")
        or outcome not in ("improved", "rejected", "unresolved")
        or source not in ("visual_review", "camera", "geometry", "performance", "verifier")
        or type(frame) is not int
        or not 0 <= frame < 2**31
        or not isinstance(evidence, str)
        or not _HEX.fullmatch(evidence.lower())
        or not isinstance(patch, dict)
    ):
        raise ValueError("视觉经验需要有效的来源、结论、帧号和证据指纹")
    clean = {}
    for name, value in patch.items():
        if name not in _RANGES or type(value) not in (float, int):
            raise ValueError("仅能记录镜头与曝光参数")
        low, high = _RANGES[name]
        if not low <= value <= high:
            raise ValueError("视觉记忆参数超出修正范围")
        clean[name] = float(value)
    return dict(
        **_scope(series, project, shot),
        category=category,
        outcome=outcome,
        source=source,
        origin="ai",
        evidence=evidence.lower(),
        frame=frame,
        patch=clean,
    )


@contextmanager
def _storage(root, write=False):
    """Pin and lock the directory so concurrent review workers share an atomic history."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in (".vagent-studio", "visual-memory"):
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
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield fd
    finally:
        os.close(fd)


def _load(fd):
    if fd is None:
        return []
    try:
        handle = os.open(_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return []
    with os.fdopen(handle, "rb") as stream:
        info = os.fstat(handle)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _MAX_BYTES:
            raise ValueError("视觉记忆文件无效或过大")
        try:
            doc = json.loads(stream.read(_MAX_BYTES + 1))
        except (ValueError, RecursionError):
            raise ValueError("视觉记忆文件损坏，保留原记录") from None
    rows = doc.get("rows") if isinstance(doc, dict) else None
    if (
        not isinstance(rows, list)
        or len(rows) > _MAX_ROWS
        or doc.get("schema") != 1
        or doc.get("digest") != fingerprint(rows)
    ):
        raise ValueError("视觉记忆文件校验失败，保留原记录")
    for row in rows:
        try:
            fields = {
                k: v
                for k, v in row.items()
                if k not in ("id", "time", "tags", "finding", "reason", "origin")
            }
            event = _event(**fields)
            if (
                fields != {k: event[k] for k in fields}
                or row["origin"] != "ai"
                or row["id"] != fingerprint(event)
                or type(row["time"]) is not int
                or not isinstance(row["tags"], list)
                or row["tags"] != sorted(set(row["tags"]) & _CUES.keys())
                or any(row[k] != _text(row[k], 500, note=True) for k in ("finding", "reason"))
            ):
                raise ValueError("无效的视觉经验")
        except (AttributeError, KeyError, TypeError, ValueError):
            raise ValueError("视觉记忆格式无效，保留原记录") from None
    return rows


def _save(fd, rows):
    data = json.dumps(
        dict(schema=1, rows=rows, digest=fingerprint(rows)),
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    if len(data) > _MAX_BYTES:
        raise ValueError("视觉记忆文件超出上限")
    tmp = "." + secrets.token_hex(16)
    handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, _FILE, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        try:
            os.unlink(tmp, dir_fd=fd)
        except FileNotFoundError:
            pass


def remember(
    root: Path,
    *,
    series: str,
    project: str,
    shot: str,
    category: str,
    outcome: str,
    finding: str,
    reason: str,
    evidence: str,
    frame: int,
    patch: dict,
    source: str = "visual_review",
    context=None,
) -> dict:
    """Keep one evidenced observation. Rephrasing a review never adds votes."""
    event = _event(
        series=series,
        project=project,
        shot=shot,
        category=category,
        outcome=outcome,
        evidence=evidence,
        frame=frame,
        patch=patch,
        source=source,
    )
    row = dict(
        event,
        id=fingerprint(event),
        finding=_text(finding, 500, note=True),
        reason=_text(reason, 500, note=True),
        tags=_tags(context),
        time=time_ns(),
    )
    with _storage(root, True) as fd:
        rows = _load(fd)
        for old in rows:
            if old["id"] == row["id"]:
                return old
        _save(fd, [*rows, row][-_MAX_ROWS:])
    return row


def history(root: Path) -> list[dict]:
    """Return newest first, without creating a directory on first read."""
    with _storage(root) as fd:
        return _load(fd)[::-1]


def forget(root: Path, record_id: str) -> dict:
    if not isinstance(record_id, str) or not _HEX.fullmatch(record_id):
        raise ValueError("视觉记忆编号无效")
    with _storage(root, True) as fd:
        rows = _load(fd)
        keep = [r for r in rows if r["id"] != record_id]
        if len(rows) != len(keep):
            _save(fd, keep)
    return dict(id=record_id, forgotten=len(keep) < len(rows))


def recall(root: Path, *, series: str, project: str, shot: str, limit=5, context=None) -> list[dict]:
    """Rank same-shot evidence, then transferable scene cues, then series history."""
    if type(limit) is not int or limit < 0:
        raise ValueError("视觉记忆召回数量无效")
    scope = _scope(series, project, shot)
    cues = set(_tags(context))
    ranked = []
    for row in history(root):
        if _series_key(row["series"]) != _series_key(scope["series"]):
            continue
        local = row["project"] == scope["project"]
        if not local and not scope["series"]:
            continue
        exact = local and row["shot"] == scope["shot"]
        overlap = len(cues.intersection(row["tags"]))
        if not exact and cues and row["tags"] and not overlap:
            continue
        ranked.append(((exact, overlap, local), row))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [row for _, row in ranked[:limit]]
