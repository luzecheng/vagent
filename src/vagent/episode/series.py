"""Local, resumable queue for numbered scripts. One renderer at a time on the GPU."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from .director import REPO_ROOT, run_autonomous_director
from .scaffold import saved_actor, slugify_title

HEADER = re.compile(
    r"(?im)^[ \t#*]*(?:第[ \t]*(\d+|[一二三四五六七八九]?十[一二三四五六七八九]?|[一二三四五六七八九])[ \t]*集|(?:episode|ep\.?)[ \t]*(\d+))[ \t]*[：:–—-][ \t]*(.+?)\s*$"
)


def parse_series(text):
    matches = list(HEADER.finditer(text))
    if not matches:
        raise ValueError("请用“第1集：标题”或“Episode 1: Title”分隔各集")
    episodes = {}
    for i, match in enumerate(matches):
        token = match[1] or match[2]
        if token.isdecimal():
            num = int(token)
        else:
            digits = "零一二三四五六七八九"
            tens, sep, ones = token.partition("十")
            num = (10 * digits.index(tens or "一") + digits.index(ones)) if sep else digits.index(token)
        title, _, subtitle = match[3].strip("* ").partition("——")
        body = text[match.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
        if num in episodes or not title.strip() or not body or num < 1:
            raise ValueError(f"第 {num} 集编号重复、无效或缺少标题、正文")
        episodes[num] = dict(number=num, title=title.strip(), subtitle=subtitle.strip(), text=body)
    return episodes


def _save(path, state):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _complete(folder, lang):
    tag = "" if lang == "zh" else "_en"
    for root in (folder / "robot2", folder):
        meta = root / "derivatives" / f"highlight_meta_{lang}.json"
        film = root / f"robot2{tag}_portrait.mp4"
        if not meta.is_file() or not film.is_file():
            continue
        try:
            data = json.loads(meta.read_text())
            if (meta.parent / data["source_mp4"]).resolve() != film.resolve() or len(data["covers"]) != 2:
                continue
            files = [film, *(meta.parent / p for p in [data["highlight_mp4"], *data["covers"]])]
            if all(p.is_file() and p.stat().st_size > 0 for p in files):
                return str(film.relative_to(folder))
        except (ValueError, KeyError, TypeError, OSError):
            continue
    return None


def run_series(text, root, *, langs=("zh", "en"), english=None, retries=1, plan=False, archive=False):
    zh = parse_series(text)
    en = parse_series(english) if english else {}
    if en and en.keys() != zh.keys():
        raise ValueError("中英文稿的分集编号不一致")
    if retries < 0:
        raise ValueError("重试次数不能为负数")
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".series.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state_file = root / "series.json"
        state = json.loads(state_file.read_text()) if state_file.is_file() else {"jobs": {}}
        jobs = state["jobs"]
        queue = []
        requested = {}
        inputs = state.setdefault("scripts", {})
        for n, item in zh.items():
            signature = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
            if inputs.setdefault(str(n), signature) != signature:
                raise ValueError(f"第 {n} 集文稿有变化，请使用新的输出目录保留原版")
            folder = root / f'{n:02d}_{slugify_title(item["title"])}'
            en_text = f'# {en[n]["title"]}\n\n{en[n]["text"]}' if en else None
            for lang in langs:
                key = f"{n:02d}_{lang}"
                digest = hashlib.sha256(
                    json.dumps([item, en_text if lang == "en" else None], sort_keys=True).encode()
                ).hexdigest()
                if key in jobs and jobs[key]["input"] != digest:
                    raise ValueError(f"{key} 文稿有变化，请使用新的输出目录保留原版")
                if folder.exists() and not any(j["folder"] == folder.name for j in jobs.values()):
                    raise ValueError(f"已有目录不属于本队列，停止覆盖 {folder}")
                job = jobs.setdefault(
                    key,
                    dict(
                        folder=folder.name, lang=lang, input=digest, status="pending", attempts=0, errors=[]
                    ),
                )
                requested.setdefault(folder, []).append(job)
                if job["status"] == "done":
                    verified = _complete(folder, lang)
                    if verified:
                        job["video"] = verified
                        continue
                    job["status"] = "pending"
                queue.append((key, job, folder, item, en_text))
        _save(state_file, state)
        if plan:
            return state

        def archive_episode(folder):
            group = requested[folder]
            if not all(j["status"] == "done" for j in group):
                return
            if not archive and not any(j.get("delivery_pending") for j in group):
                return
            if folder.is_symlink() or folder.resolve().parent != root:
                raise ValueError(f"无法归档目录 {folder}")
            movies = {j["lang"]: folder / j["video"] for j in group}
            if not (folder / "publish_notes.md").exists() and not any(
                (folder / f"publish_notes_{lang}.md").exists() for lang in movies
            ):
                # Pre-delivery queues did not always have copy. Preserve their
                # explicit --archive promotion without running project cleanup.
                legacy_langs = {j["lang"] for j in jobs.values() if j["folder"] == folder.name}
                if archive and legacy_langs == movies.keys() and any(p.parent != folder for p in movies.values()):
                    from ..delivery import promote_robot

                    promote_robot(folder, movies)
                    for job in group:
                        job["video"] = _complete(folder, job["lang"])
                        if not job["video"]:
                            raise ValueError(f"归档后文件校验失败 {folder}")
                    _save(state_file, state)
                print(f"未整理成品，缺少发布文案 {folder}", file=sys.stderr)
                return
            from ..delivery import finalize
            from ..qa.review_evidence import review_options
            from ..qa.video_review import ensure_video_review

            # A review outage must not retry synthesis or rerender a completed episode.
            # Explicit re-archives verify stored evidence in finalize without rewatching old episodes.
            for job in group:
                if not job.get("delivery_pending"):
                    continue
                lang = job["lang"]
                ensure_video_review(
                    folder, movies[lang], lang,
                    auto_fix=True, agent_fix=os.environ.get("VAGENT_VIDEO_REVIEW_AGENT_FIX") == "1",
                    **review_options(),
                )

            # Keep delivery outside the rendering retry budget. A failed copy
            # leaves the completed jobs pending only for delivery on resume.
            deliveries = finalize(folder, movies=movies)
            state.setdefault("deliveries", {})[folder.name] = [str(p) for p in deliveries]
            for job in group:
                job.pop("delivery_pending", None)
            _save(state_file, state)

        # Retry interrupted deliveries and support --archive on a finished queue.
        for folder in requested:
            archive_episode(folder)

        for key, job, folder, item, en_text in queue:
            lang = job["lang"]
            for _ in range(1 + retries):
                job.update(status="running", attempts=job["attempts"] + 1)
                _save(state_file, state)
                print(f"[{key}] attempt {job['attempts']}", flush=True)
                try:
                    run_autonomous_director(
                        item["text"],
                        folder,
                        title=item["title"],
                        langs=(lang,),
                        en_script_text=en_text,
                        series_item=item,
                        actor=saved_actor(folder),
                    )
                    video = _complete(folder, lang)
                    if not video:
                        raise RuntimeError("未找到该语言的完整成片、短片和两张封面")
                    job.update(status="done", video=video, delivery_pending=True)
                except Exception as exc:
                    job.update(status="failed")
                    job["errors"].append(str(exc)[-1500:])
                    print(f"[{key}] {exc}", file=sys.stderr, flush=True)
                _save(state_file, state)
                if job["status"] == "done":
                    break
            archive_episode(folder)
        from robotfilm.final_review import similar_scenes
        from .review_page import write_page

        entries = []
        signatures = {}
        for key, job in jobs.items():
            if job["status"] != "done":
                continue
            lang = job["lang"]
            episode = root / job["folder"]
            report = episode / f"robot2/review/final_{lang}.json"
            meta = (episode / job["video"]).parent / "derivatives" / f"highlight_meta_{lang}.json"
            if meta.is_file():
                entries.append(
                    (job["folder"], lang, meta, report.with_suffix(".jpg"), episode / f"字幕_{lang}.srt")
                )
            if report.is_file():
                data = json.loads(report.read_text())
                job["warnings"] = data["warnings"]
                peers = signatures.setdefault(lang, {})
                job["similar_to"] = [other for other, ref in peers.items() if similar_scenes(data, ref)]
                peers[key] = data
        _save(state_file, state)
        if entries:
            write_page(root, entries)
        return state
