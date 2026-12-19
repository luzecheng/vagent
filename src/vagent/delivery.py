"""Local final delivery. Keep working paths intact for Blender, queues and follow-up edits."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

PUBLIC = "视频成品"
ARCHIVE = "制作工程"
LANGS = {"zh": "中文版", "en": "英文版"}
MOVIES = {
    "zh": ("animation_zh.mp4", "robot2/robot2_portrait.mp4", "robot2_portrait.mp4",
           "dialogue_portrait.mp4", "grace_portrait.mp4", "grace_zh/grace_portrait.mp4",
           "story_portrait.mp4", "story_landscape.mp4", "zh_shipinhao.mp4"),
    "en": ("animation_en.mp4", "robot2/robot2_en_portrait.mp4", "robot2_en_portrait.mp4",
           "robot2/robot2_en_landscape.mp4", "robot2_en_landscape.mp4", "dialogue_en_portrait.mp4",
           "grace_en_portrait.mp4", "grace_en/grace_en_portrait.mp4",
           "story_en_portrait.mp4", "story_en_landscape.mp4", "en_x_9x16.mp4"),
}
# Only named renderer byproducts. Some proof/ and cache/ trees contain the only scene
# simulation, speech plans or textures. Unknown files stay with the editable project.
_LOG = re.compile(r"build/(?:series/)?(?:bake|render|preview|encode|frames|proof|bench|production|"
                  r"candidate|preflight|contact|reopen|release|check|finish|rush|measure|floor)\.log")
_CACHE = re.compile(r"robot2/(?:three3d(?:_stage)?|manim)_cache_(?:zh|en)/(?:[\w-]+/)*"
                    r"(?:frame[_-]?)?[0-9]{4,9}\.(?:png|jpe?g|webp)")
_INTERMEDIATE = re.compile(r"(?:^|[_.-])(?:candidate|preview|test|draft|pilot|animatic|temp|tmp|sample|"
                           r"highlight|stills|timeline|demo)(?:[_.-]|$)", re.I)


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _inside(root, name):
    """No symlink traversal, including components of non-existing destinations."""
    path = root / name
    if not path.is_relative_to(root) or ".." in path.parts:
        raise ValueError(f"路径超出当前目录 {path}")
    cur = root
    for part in path.relative_to(root).parts:
        cur = cur / part
        if cur.is_symlink():
            raise ValueError(f"跳过符号链接，未清理 {cur}")
    return path


def _doc(root, name):
    f = _inside(root, name)
    if not f.exists():
        return {}
    data = json.loads(f.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"无效的项目文件 {f}")
    return data


def _part(text):
    name = re.sub(r'[/\\:*?"<>|\x00-\x1f]+', "-", str(text)).strip(" .")[:72]
    if not name or name in (PUBLIC, ARCHIVE):
        raise ValueError("需要独立的作品名")
    return name


def _paths(project, board, label):
    base = next((d for d in project.parents if d.name == "output"), project.parent)
    if base.name == "Animation-Studio":
        base = base.parent
    if project.name in {"output", "Animation-Studio", "build", "robot2"} or (
        {PUBLIC, ARCHIVE} & set(project.parts)
    ) or project == Path.home() or (project / "series.json").exists():
        raise ValueError("请仅指定本次完成的单集工程")
    relative = project.relative_to(base)
    # Prefer the shared source title so English and Chinese editions sit together.
    name = board.get("title") or project.name
    number = board.get("episode") or board.get("episode_number")
    series = board.get("series")
    if project.name.startswith("WildHeart-") and number:
        series = "荒野之心"
        catalog = Path(__file__).resolve().parents[2] / "examples/animation/wildheart"
        if str(number).isdecimal():
            name = _doc(catalog, f"{int(number):02}.json").get("title") or name
    curly = re.match(r"^卷卷照相馆\s*(\d*)\s*·\s*", str(name))
    if curly:
        series = "卷卷照相馆"
        number = number or curly[1]
        name = name[curly.end():]
    if number and str(number).isdecimal():
        season = int(board.get("season") or 1)
        group = Path(_part(series or project.parent.name))
        if season > 1:
            group /= f"第{season:02}季"
        group /= f"第{int(number):02}集 {_part(name)}"
    else:
        group = Path(_part(project.name))
    if label:
        group /= _part(label)
    return _inside(base, Path(PUBLIC) / group), _inside(base, Path(ARCHIVE) / relative)


def write_generated_notes(project, text, *, source):
    """Refresh only an unedited file produced by this renderer."""
    project = Path(project)
    if project.is_symlink():
        raise ValueError(f"需要实际的单集项目目录 {project}")
    target = _inside(project, "publish_notes.md")
    stamp = _inside(project, f"build/{source}_publish_notes.sha256")
    if target.exists() and (not stamp.is_file() or stamp.read_text().strip() != _digest(target)):
        return target
    data = text.encode("utf-8")
    stamp.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=project) as tmp:
        stage = Path(tmp) / target.name
        stage.write_bytes(data)
        stage.replace(target)
        stage.write_text(hashlib.sha256(data).hexdigest(), encoding="ascii")
        stage.replace(stamp)
    return target


def read_notes(project, lang):
    path = _inside(project, f"publish_notes_{lang}.md")
    specific = path.exists()
    if not specific:
        path = _inside(project, "publish_notes.md")
    if not path.is_file():
        raise ValueError(f"缺少正式发布文案 {path}")
    text = path.read_text(encoding="utf-8-sig")
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()
    if not body or any(s in body for s in ("待按本集剧情审校", "勿作成片发布")) or re.match(
        r"^#*\s*(?:草稿|待补充|DRAFT\b|TODO\b)", body, re.I
    ):
        raise ValueError(f"需要完整的正式文案 {path}")
    if not specific:
        # Split only the two sections produced by episode.director. Preserve curated platform copy.
        split = re.split(r"(?m)^## (中文版（视频号 / 小红书 / 抖音）|English Version \(YouTube Shorts / X\))\s*$", text)
        if len(split) == 5 and split[1].startswith("中文") and split[3].startswith("English"):
            idx = 1 if lang == "zh" else 3
            if not split[idx+1].strip():
                raise ValueError(f"{path} 缺少 {LANGS[lang]}文案")
            text = "# " + split[idx] + "\n\n" + split[idx+1].strip() + "\n"
    return text.encode("utf-8")


def _check_movie(path, review):
    if (not path.is_file() or not path.stat().st_size or path.suffix.lower() != ".mp4"
            or _INTERMEDIATE.search(path.name) or "预览" in path.name or "试片" in path.name):
        raise ValueError(f"需要正式 MP4 {path}")
    if review.get("file") and review["file"] != path.name:
        raise ValueError(f"审片记录与成片不一致 {path}")
    if "bytes" in review and review["bytes"] != path.stat().st_size:
        raise ValueError(f"成片大小与审片记录不一致 {path}")
    spec = review.get("spec")
    expected = review.get("sha256") or (spec.get("sha256") if isinstance(spec, dict) else None)
    if expected and expected != _digest(path):
        raise ValueError(f"成片校验值与审片记录不一致 {path}")
    source = ["-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(path)]
    try:
        info = json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", *source, "-select_streams", "V:0",
             "-show_entries", "stream=width,height:format=duration", "-of", "json"]))
        duration = float(info["format"]["duration"])
        if not info["streams"] or not math.isfinite(duration) or duration <= 0:
            raise ValueError
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", *source,
                        "-map", "0:V:0", "-map", "0:a?", "-f", "null", "-"], check=True)
    except (subprocess.CalledProcessError, KeyError, ValueError, TypeError) as exc:
        raise ValueError(f"成片无法完整解码 {path}") from exc


def _select(project, movies):
    from .animation.series import needs_editorial

    rendered = _doc(project, "rendered.json")
    source = _doc(project, "animation.json")
    editorial = needs_editorial(source) or needs_editorial(rendered)
    if editorial and (source != rendered or not rendered):
        raise ValueError("整集评审要求当前分镜和成片分镜一致")
    review = _doc(project, "review.json")
    motion = _doc(project, "build/motion_review.json")
    failed = ("fail", "failed", "blocked", "draft", "rejected")
    if (review.get("preview") or review.get("decoded") is False or review.get("fully_decoded") is False
            or review.get("passed") is False or review.get("status") in failed or review.get("motion") in failed
            or motion.get("status") in failed
            or rendered.get("production") == "animatic"):
        raise ValueError("预演或未通过检查的项目不能归档")
    if movies is None:
        movies = {}
        named = review.get("file") or rendered.get("movie")
        if named:
            if not isinstance(named, str):
                raise ValueError("成片记录中的文件名无效")
            lang = review.get("lang") or rendered.get("lang") or ("en" if "_en." in named else "zh")
            movies[lang] = Path(named)
        else:
            for lang, names in MOVIES.items():
                matches = [p for p in names if (project / p).is_file()]
                if len(matches) > 1:
                    raise ValueError(f"存在多个版本，请用 --{lang} 指定本次成片")
                if matches:
                    movies[lang] = matches[0]
    if not movies or not set(movies) <= LANGS.keys():
        raise ValueError("未找到已完成的单集成片")
    result = {}
    for lang, name in movies.items():
        p = _inside(project, name)
        relative = p.relative_to(project)
        if p.name.startswith(".") or relative.parent.as_posix() not in (".", "robot2", "grace_zh", "grace_en"):
            raise ValueError(f"不能交付临时目录中的文件 {p}")
        if any(relative.as_posix() in options for other, options in MOVIES.items() if other != lang):
            raise ValueError(f"成片语言与{LANGS[lang]}不符 {p}")
        copy = read_notes(project, lang)
        if editorial:
            from .animation.editorial import require
            require(project, rendered, "final", movie=p)
        _check_movie(p, review)
        result[lang] = {"视频.mp4": p, "发布文案.md": copy}
    return result


def _temporary(relative):
    s = relative.as_posix()
    return (relative.parent.name == "__pycache__" and relative.suffix == ".pyc"
            or bool(_LOG.fullmatch(s) or _CACHE.fullmatch(s))
            or s in {"build/zh/mix_temp.wav", "build/en/mix_temp.wav"})


def _inventory(project):
    keep, temp = {}, {}
    for root, dirs, files in os.walk(project, onerror=_fail):
        base = Path(root)
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "venv")]
        for name in dirs + files:
            path = base / name
            if path.is_symlink():
                raise ValueError(f"工程引用了符号链接，未移动文件 {path}")
        for name in files:
            path = base / name
            if name.startswith(".") or path.suffix.lower() in {".key", ".pem", ".p12"}:
                continue
            if not path.is_file():
                raise ValueError(f"无法安全归档 {path}")
            rel = path.relative_to(project)
            stat = path.stat()
            stamp = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
            if _temporary(rel):
                temp[path] = stamp
            else:
                keep[rel.as_posix()] = stamp
    return keep, temp


def _fail(error):
    raise error


def _copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(src, bytes):
        dest.write_bytes(src)
    elif sys.platform == "darwin" and src.stat().st_size > 8_000_000:
        # APFS copy-on-write. Editing or removing either copy cannot alter the other.
        subprocess.run(["/bin/cp", "-c", str(src), str(dest)], check=True)
    else:
        shutil.copy2(src, dest)


def _matches(dest, hashes):
    if dest.is_symlink():
        raise ValueError(f"拒绝覆盖软链接 {dest}")
    if not dest.is_dir():
        return False
    current = set()
    for root, dirs, files in os.walk(dest, onerror=_fail):
        if any((Path(root)/n).is_symlink() for n in dirs + files):
            raise ValueError(f"归档目录中有符号链接 {dest}")
        current.update((Path(root)/f).relative_to(dest).as_posix() for f in files if f != ".DS_Store")
    return current == hashes.keys() and all(
        (dest / k).is_file() and _digest(dest / k) == v for k, v in hashes.items()
    )


def _install(target, files, hashes):
    """Re-use identical deliveries. Never replace hand edits or earlier cuts."""
    dest = target
    counter = 1
    while dest.exists() or dest.is_symlink():
        if _matches(dest, hashes):
            return dest
        counter += 1
        dest = target.with_name(f"{target.name} ({counter})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".delivery-", dir=dest.parent) as staging:
        stage = Path(staging) / "ready"
        for name, source in files.items():
            _copy(source, stage / name)
        if not _matches(stage, hashes):
            raise ValueError(f"副本校验未通过，保留原工程 {dest}")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        stage.rename(dest)
    return dest


def _trash(paths):
    tool = shutil.which("trash")
    if not tool:
        print("未找到系统废纸篓工具，已保留临时文件。", file=sys.stderr)
        return
    for i in range(0, len(paths), 100):
        try:
            subprocess.run([tool, *map(str, paths[i:i+100])], check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise OSError("已完成归档。移至废纸篓失败，请检查剩余的临时文件。") from exc


def finalize(folder, *, movies=None, label=None, dry_run=False, cleanup=True):
    """Archive exactly one finished project and return its public language folders."""
    project = Path(folder).expanduser()
    if project.is_symlink() or not project.is_dir():
        raise ValueError(f"需要实际的单集项目目录 {project}")
    project = project.resolve()
    board = _doc(project, "animation.json") or _doc(project, "storyboard.json")
    board.update(_doc(project, "rendered.json"))
    public, archive = _paths(project, board, label)
    # A parent folder without episode copy must never trigger a recursive scan.
    if not any(_inside(project, name).is_file() for name in
               ("publish_notes.md", "publish_notes_zh.md", "publish_notes_en.md")):
        raise ValueError(f"缺少正式发布文案 {project}")
    initial = _inventory(project)
    editions = _select(project, movies)
    files, temp = initial
    print(f"工程归档 → {archive}，共 {len(files)} 个文件")
    if dry_run:
        for lang, pair in editions.items():
            print(f"{pair['视频.mp4'].name} → {public / LANGS[lang]}")
        for item in sorted(temp) if cleanup else []:
            print("将移至废纸篓", item.relative_to(project))
        return [public / LANGS[lang] for lang in editions]

    sources = {name: project / name for name in files}
    hashes = {name: _digest(src) for name, src in sources.items()}
    if _inventory(project) != initial:
        raise ValueError("验收期间工程发生变化，已停止归档，请复核成片后重试")
    backup = _install(archive, sources, hashes)
    outputs = []
    for lang, pair in editions.items():
        expected = {"视频.mp4": hashes[pair["视频.mp4"].relative_to(project).as_posix()],
                    "发布文案.md": hashlib.sha256(pair["发布文案.md"]).hexdigest()}
        outputs.append(_install(public / LANGS[lang], pair, expected))
    if _inventory(project) != initial:
        raise ValueError("归档期间工程发生变化，已保留临时文件，请复核成片后重试")
    print(f"已校验工程副本 {backup}")
    for dest in outputs:
        print(f"视频与发布文案 {dest}")
    if cleanup and temp:
        _trash(sorted(temp))
    return outputs
