"""Read existing productions without executing them. Edits live in immutable sidecars."""

from __future__ import annotations

import copy
import fcntl
import functools
import hashlib
import json
import math
import re
import subprocess
import time
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path

from ..animation.metal import selected as metal_project
from ..animation.v2.cache import fingerprint, save

SOURCES = ("cinema.json", "animation.json", "storyboard.json", "rendered.json")
DIRECTION = (
    "text",
    "action",
    "mood",
    "camera",
    "gaze",
    "result",
    "bridge",
    "beat",
    "character",
    "scene",
    "prop",
    "hand",
    "emotion",
    "note",
)
EDIT = ("frames", "hold", "zoom", "pan_x", "pan_y", "clip", "clip_audio")
EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}
FOLDER = ".vagent-studio"


def safe(root: Path, name: str) -> Path:
    """No links in managed storage or references. Resolve only project relative names."""
    path = Path(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or any(t.startswith(".") and t != FOLDER for t in path.parts)
    ):
        raise ValueError("路径必须位于所选项目内")
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("不支持符号链接")
    return current


def read(path):
    if path.is_symlink() or path.stat().st_size > 32 * 1024**2:
        raise ValueError(f"不支持的文件 {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _projects(root):
    if any((root / n).is_file() for n in SOURCES):
        yield root
        return
    for base in (root, root / "Animation-Studio"):
        if not base.is_dir() or base.is_symlink():
            continue
        for p in base.iterdir():
            if p.name.startswith(".") or p.is_symlink() or not p.is_dir():
                continue
            if any((p / n).is_file() and not (p / n).is_symlink() for n in SOURCES):
                yield p


def videos(lang):
    prefix = "robot2" if lang == "zh" else "robot2_en"
    return (
        f"animation_{lang}.mp4",
        f"{prefix}_portrait.mp4",
        f"robot2/{prefix}_portrait.mp4",
        f"robot2/{prefix}_landscape.mp4",
        f"{prefix}_landscape.mp4",
        "zh_shipinhao.mp4" if lang == "zh" else "en_x_9x16.mp4",
        f"dialogue_{lang}.mp4",
        "dialogue_portrait.mp4" if lang == "zh" else "dialogue_en_portrait.mp4",
        *(
            ("build/series/candidate.mp4", "animation_v2_optimized_60s.mp4", "preview.mp4")
            if lang == "zh"
            else ()
        ),
    )


def library(root):
    rows = []
    for p in _projects(root):
        try:
            source = next(safe(p, n) for n in SOURCES if (p / n).is_file())
            doc = read(source)
            if not isinstance(doc, dict) or not isinstance(doc.get("shots"), list) or not doc["shots"]:
                continue
            if metal_project(doc):
                lang = doc.get("lang", "zh")
                if lang not in ("zh", "en"):
                    continue
                langs = [lang] if safe(p, f"animation_{lang}.mp4").is_file() else []
            else:
                langs = [lang for lang in ("zh", "en") if any((p / m).is_file() for m in videos(lang))]
            rows.append(
                dict(
                    project=p.relative_to(root).as_posix(),
                    title=str(doc.get("title") or p.name),
                    kind=source.stem,
                    count=len(doc["shots"]),
                    languages=langs or [doc.get("lang") if doc.get("lang") in ("en", "zh") else "zh"],
                    movie=bool(langs),
                    modified=source.stat().st_mtime_ns,
                )
            )
        except (OSError, ValueError, TypeError):
            continue
    return sorted(rows, key=lambda row: (-row["modified"], row["project"]))


def locate(root, project):
    path = safe(root, project)
    if path not in _projects(root):
        raise ValueError("项目未收录")
    return path


def create(root, name, script, fps=24):
    if not isinstance(name, str) or not re.fullmatch(r"[\w -]{1,90}", name) or not name.strip():
        raise ValueError("请使用中英文、数字、空格或短横线命名")
    lines = [s.strip() for s in script.splitlines() if s.strip()]
    if not 1 <= len(lines) <= 500 or any(len(s) > 2000 for s in lines) or fps not in (24, 25, 30, 60):
        raise ValueError("每行一个镜头，最多 500 镜，每镜最多 2000 字。帧率支持 24、25、30、60")
    if any((root / n).is_file() for n in SOURCES):
        raise ValueError("请在作品库目录下新建项目")
    p = safe(root, name)
    p.mkdir()
    shots, start = [], 0
    for index, line in enumerate(lines):
        shots.append(dict(id=f"s{index+1:03}", text=line, start=start / fps))
        start += round(fps * max(2, min(15, len(line) / 5)))
    save(
        p / "storyboard.json",
        dict(format="vagent.studio.script/1", title=name, fps=fps, duration=start / fps, shots=shots),
    )
    return dict(project=name, count=len(shots))


@functools.lru_cache(maxsize=64)
def _media(path, identity):
    """Cache a digest for the lifetime of this file identity, including ctime."""
    import os

    with path.open("rb") as file:
        sha = hashlib.file_digest(file, "sha256").hexdigest()
        if os.fstat(file.fileno()).st_ctime_ns != identity[2]:
            raise ValueError("影片正在写入")
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm",
            "-select_streams",
            "V:0",
            "-show_entries",
            "stream=width,height,avg_frame_rate,nb_frames,duration:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        timeout=30,
    )
    if probe.returncode:
        raise ValueError(f"影片不可读 {path.name}")
    info = json.loads(probe.stdout)
    if not info.get("streams"):
        raise ValueError("未找到画面轨")
    stream = info["streams"][0]
    rate = Fraction(stream["avg_frame_rate"])
    if rate.denominator != 1 or not 1 <= rate <= 120:
        raise ValueError("当前镜头剪辑要求整数恒定帧率")
    count = int(
        stream.get("nb_frames")
        or round(float(stream.get("duration") or info["format"]["duration"]) * rate)
    )
    return dict(fps=int(rate), width=stream["width"], height=stream["height"], count=count, sha256=sha)


def media(path):
    st = path.stat()
    return _media(path, (st.st_ino, st.st_size, st.st_ctime_ns, st.st_mtime_ns))


def _metal_source(p, raw, lang):
    """Bind a master only to its saved cut. The authored frames are authoritative."""
    from ..animation.metal.scene import validate

    board = validate(raw)
    if board["lang"] != lang:
        raise ValueError("所选语言与 Metal 分镜不匹配")
    fps = board["fps"]
    rows, frames = [], 0
    for shot in board["shots"]:
        rows.append(dict(shot, start=frames / fps))
        frames += shot["frames"]
    source = dict(board, shots=rows, frames=frames)
    movie = f"animation_{lang}.mp4"
    path = safe(p, movie)
    if not path.is_file():
        return source, "", {}, ""
    saved = safe(p, "rendered.json")
    cut = read(saved) if saved.is_file() else {}
    if not isinstance(cut, dict) or cut.get("movie") != movie or any(
        cut.get(k) != v for k, v in board.items()
    ):
        return source, "", {}, movie
    info = media(path)
    if (
        info["count"] != frames or cut.get("movie_sha256") != info["sha256"]
        or any(info[k] != board[k] for k in ("fps", "width", "height"))
    ):
        return source, "", {}, movie
    return source, movie, info, ""


def source_board(p: Path, lang: str):
    if lang not in ("zh", "en"):
        raise ValueError("无效的语言")
    name = next(n for n in SOURCES if (p / n).is_file())
    source = read(safe(p, name))
    metal = metal_project(source)
    if metal:
        source, video, info, unbound = _metal_source(p, source, lang)
    rows = source.get("shots")
    if not isinstance(rows, list) or not rows or not all(isinstance(x, dict) for x in rows):
        raise ValueError("缺少可用分镜")
    if not metal:
        video = next((n for n in videos(lang) if (p / n).is_file()), "")
        info = media(safe(p, video)) if video else {}
        unbound = ""
    tl = {}
    if not metal and name != "cinema.json":
        opts = ["timeline_en.json" if lang == "en" else "timeline.json", "build/timeline.json"]
        for opt in opts:
            if (p / opt).is_file():
                candidate = read(safe(p, opt))
                if isinstance(candidate, dict) and candidate.get("lang", lang) == lang:
                    tl = candidate
                    break
    timed = tl.get("shots") or tl.get("lines") or []
    fps = int(info.get("fps") or source.get("fps") or tl.get("fps") or 30)
    if not 1 <= fps <= 120:
        raise ValueError("帧率无效")
    starts = [s.get("start") for s in rows]
    if timed and source.get("episode_start") is not None and len(timed) != len(rows):
        tl, timed = {}, []
    if len(timed) == len(rows) and all(
        str(x.get("id", i)) == str(y.get("id", i)) or "id" not in y
        for i, (x, y) in enumerate(zip(rows, timed))
    ):
        starts = [s.get("cut", s.get("start")) for s in timed]
    total = (
        info.get("count")
        or tl.get("frames")
        or source.get("frames")
        or round(float(tl.get("duration") or source.get("duration") or 0) * fps)
    )
    estimated = not all(type(x) in (int, float) and math.isfinite(x) for x in starts)
    trim = 0.0
    # FAST_HOOK cuts leading silence. Confirm the trim against the shipped subtitle clock.
    subtitle = safe(p, f"字幕_{lang}.srt")
    if video and timed and not estimated and subtitle.is_file():
        subs = timed[0].get("subs") or []
        with subtitle.open(encoding="utf-8-sig") as stream:
            match = re.search(r"(\d+):(\d+):(\d+),(\d+) -->", stream.read(500))
        if subs and match:
            h, m, sec, ms = map(int, match.groups())
            offset = round(float(subs[0]["start"]) - (3600 * h + 60 * m + sec + ms / 1000), 3)
            if 0 < offset < 10 and abs(float(tl.get("duration", 0)) - offset - total / fps) < 0.2:
                trim = offset
                starts = [max(0, t - trim) for t in starts]
    if len(rows) == 1 and info:
        starts, estimated = [0], False
    if (
        not estimated
        and info
        and starts[0] > 0
        and rows[-1].get("end")
        and abs((rows[-1]["end"] - starts[0]) * fps - total) <= 1
    ):
        trim = starts[0]
        starts = [x - trim for x in starts]
    if info and not trim and video.startswith("robot2") and timed and not estimated:
        # Older renders have no SRT. Accept a fast hook only on a matching frame clock.
        sub = timed[0].get("subs") or []
        if sub and tl.get("duration"):
            hook = round(float(sub[0]["start"]) - 0.28, 3)
            if 0.1 < hook < 10 and abs(tl["duration"] - hook - total / fps) <= 1 / fps:
                trim = hook
                starts = [max(0, t - hook) for t in starts]
    if info and tl.get("duration") and abs(tl["duration"] - trim - total / fps) > max(0.5, 2 / fps):
        unbound, video, info = video, "", {}
        total = round(tl["duration"] * fps)
    if estimated:
        total = total or 3 * fps * len(rows)
        cuts = [round(i * total / len(rows)) for i in range(len(rows))]
    else:
        cuts = [round(x * fps) for x in starts]
        if not total:
            total = cuts[-1] + round(float(rows[-1].get("duration") or 3) * fps)
            estimated = True
    cuts[0] = 0
    cuts.append(total)
    if any(a >= b for a, b in zip(cuts, cuts[1:])):
        raise ValueError("镜头时间不递增或超出片长，请检查时间轴")
    shots, ids = [], set()
    for i, raw in enumerate(rows):
        key = str(raw.get("id") if raw.get("id") is not None else f"s{i+1:03}")
        if key in ids or not key or len(key) > 150:
            raise ValueError(f"镜头编号无效或重复 {key}")
        ids.add(key)
        text = (raw.get("narration_en") or raw.get("text_en")) if lang == "en" else None
        text = (
            text
            or raw.get("text")
            or raw.get("narration")
            or raw.get("visual")
            or raw.get("prompt")
            or ""
        )
        s = {k: str(raw.get(k) or "") for k in DIRECTION}
        s.update(
            id=key,
            text=str(text),
            first=cuts[i],
            stop=cuts[i + 1],
            frames=cuts[i + 1] - cuts[i],
            zoom=1.0,
            pan_x=0.0,
            pan_y=0.0,
            hold=0,
            clip="",
            clip_audio=False,
            character=s["character"]
            or str(raw.get("performer") or raw.get("subject") or raw.get("speaker") or ""),
            scene=s["scene"] or str(raw.get("world") or ""),
            assets=[],
            depends=[],
            position=None,
        )
        for flag in ("allow_hold", "allow_black"):
            if raw.get(flag) is True:
                s[flag] = True
        shots.append(s)
    title = (source.get("title_en") if lang == "en" else "") or source.get("title") or p.name
    continuity = safe(p, "continuity.json")
    caption = next(
        (f for f in [f"字幕_{lang}.srt", f"captions_{lang}.srt", f"{lang}.srt"] if safe(p, f).is_file()),
        "",
    )
    if caption and (p / caption).stat().st_size > 8 * 1024**2:
        raise ValueError("字幕文件过大")
    captions_hash = hashlib.sha256((p / caption).read_bytes()).hexdigest() if caption else ""
    context = read(continuity) if continuity.is_file() else {}
    return dict(
        caption=caption,
        **({"engine": "metal"} if metal else {}),
        captions_hash=captions_hash,
        **({"audio": source["audio"]} if type(source.get("audio")) is bool else {}),
        continuity=context,
        unbound=unbound,
        format="vagent.studio/1",
        source=name,
        lang=lang,
        title=str(title),
        premise=str(source.get("premise") or source.get("theme") or ""),
        mode=str(source.get("mode") or ""),
        series=str(source.get("series") or ""),
        source_digest=fingerprint([source, tl, context]),
        fps=fps,
        video=video,
        trim=trim,
        media=info,
        estimated=estimated,
        shots=shots,
    )


def index(board):
    return {s["id"]: s for s in board["shots"]}


def validate_patch(p, board, shot_id, patch):
    if not isinstance(patch, dict) or not patch:
        raise ValueError("请提供镜头修改内容")
    result = copy.deepcopy(board)
    lookup = index(result)
    if shot_id not in lookup:
        raise ValueError("找不到镜头")
    s = lookup[shot_id]
    for k, v in patch.items():
        if k in DIRECTION:
            ok = isinstance(v, str) and len(v) <= 4000
        elif k in ("frames", "hold"):
            ok = type(v) is int and 0 <= v <= board["fps"] * 3600
        elif k in ("zoom", "pan_x", "pan_y"):
            ok = type(v) in (int, float) and (1 <= v <= 2 if k == "zoom" else -1 <= v <= 1)
        elif k in ("assets", "depends"):
            ok = (
                isinstance(v, list)
                and len(v) <= 200
                and all(isinstance(x, str) and 0 < len(x) <= 256 for x in v)
            )
            if ok:
                v = list(dict.fromkeys(v))
                if k == "depends" and not set(v).issubset(list(lookup)[: list(lookup).index(shot_id)]):
                    raise ValueError("镜头只能依赖在时间线上更早的镜头")
        elif k == "position":
            ok = v is None or (
                isinstance(v, list)
                and len(v) == 2
                and all(type(x) is int and 0 <= x <= 100000 for x in v)
            )
        elif k == "clip":
            ok = isinstance(v, str)
            if ok and v:
                path = safe(p, v)
                if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
                    raise ValueError("请指定项目内的候选视频")
                s["clip_digest"] = media(path)["sha256"]
            else:
                s.pop("clip_digest", None)
        elif k == "clip_audio":
            ok = isinstance(v, bool)
        else:
            raise ValueError(f"不可编辑字段 {k}")
        if not ok:
            raise ValueError(f"字段 {k} 无效")
        s[k] = v
    if s["frames"] <= s["hold"] or (s["clip_audio"] and not s["clip"]):
        raise ValueError("总帧数必须大于定格帧数，使用替换音轨需先选择片段")
    return result


def diff(a, b):
    changed, rerender, review, retime, dependents = {}, [], set(), [], set()
    delta = 0
    old = index(a)
    affected = set()
    for i, s in enumerate(b["shots"]):
        key = s["id"]
        before = old[key]
        if delta:
            retime.append(dict(id=key, shift=delta))
        fields = sorted(k for k in s.keys() | before.keys() if before.get(k) != s.get(k))
        if fields:
            changed[key] = fields
        if set(fields).intersection(EDIT) or "clip_digest" in fields:
            rerender.append(key)
        if set(fields) - {"position"} or set(s["depends"]) & affected:
            affected.add(key)
            if not set(fields) - {"position"}:
                dependents.add(key)
            review.update(t["id"] for t in b["shots"][max(0, i - 1) : i + 2])
        delta += s["frames"] - before["frames"]
    return dict(
        changed=changed,
        rerender=rerender,
        retime=retime,
        duration_delta=delta,
        review=sorted(review),
        dependents=sorted(dependents),
        direction_only=[
            key
            for key, fields in changed.items()
            if set(fields) & set(DIRECTION) and not set(fields) & set(EDIT)
        ],
        tracks=["画面", "声音", "字幕时间", "动作检查"] if retime or delta else [],
    )


class Versions:
    """A new source fingerprint starts a fresh history. Older histories stay on disk."""

    def __init__(self, project, lang="zh"):
        self.project = project
        self.base = source_board(project, lang)
        self.source = fingerprint(self.base)
        self.folder = safe(project, f"{FOLDER}/{lang}/{self.source}")
        self.file = safe(self.folder, "history.json")
        self.cache = safe(project, f"{FOLDER}/{lang}/cache")

    @contextmanager
    def lock(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        with safe(self.folder, "lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def history(self):
        if self.file.exists():
            return read(self.file)
        return dict(head="base", versions=[dict(id="base", label="原始分镜", parent=None, time=0)])

    def get(self, version=None):
        version = self.history()["head"] if version is None else version
        if version == "base":
            return self.base
        if not re.fullmatch("[0-9a-f]{24}", version):
            raise ValueError("版本号无效")
        record = read(safe(self.folder, version + ".json"))
        if fingerprint(record)[:24] != version or record["source"] != self.source:
            raise ValueError("分镜版本校验失败")
        return record["board"]

    def commit(self, board, parent, label, *, previous=None):
        if not isinstance(label, str) or len(label) > 160:
            raise ValueError("版本备注最多 160 字")
        with self.lock():
            history = self.history()
            if parent != history["head"] or self.base != source_board(self.project, self.base["lang"]):
                raise ValueError("项目已更新，请重新加载后再保存")
            if board == self.get(parent):
                return dict(version=parent, unchanged=True)
            stamp = time.time_ns()
            record = dict(source=self.source, board=board, parent=parent, time=stamp)
            key = fingerprint(record)[:24]
            save(safe(self.folder, key + ".json"), record)
            history["head"] = key
            history["versions"].append(
                dict(id=key, label=label or "分镜修改", parent=parent, time=stamp, restored=previous)
            )
            save(self.file, history)
            return dict(version=key, unchanged=False)
