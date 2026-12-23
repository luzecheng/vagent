"""Index known project metadata only. No .blend/script imports, media scans or remote I/O."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets

from ..motions import LABELS
from ..qa import lessons
from . import projects

_REPO = Path(__file__).resolve().parents[3]
_NUMBERS = {"zoom", "frames", "hold", "pan_x", "pan_y"}
_FIELDS = _NUMBERS | set(projects.DIRECTION)
_KIND = {"environment": "scene", "sound": "audio", "lighting": "scene"}
_ATTR = {"character": "character", "scene": "scene", "prop": "prop", "camera": "camera", "action": "action"}
_NAMES = {
    "character.squirrel": "卷卷", "character.duck": "啾啾", "prop.comb": "红梳",
    "prop.stool": "圆凳", "prop.camera": "相机", "camera.portrait": "人像镜头",
    "environment.studio": "照相馆", "lighting.studio": "照相馆灯光",
}
_ALIASES = {"jump":"跳跃", "run":"奔跑", "walk":"走路", "climb":"爬梯", "follow":"跟拍",
            "forest":"森林", "wide":"全景", "robot":"机器人", "rabbit":"兔子", "bear":"小熊",
            "fox":"狐狸", "watch":"观察", "point":"指向", "wave":"挥手", "valley":"河谷",
            "talk":"讲解", "reverse":"反打", "sunset":"日落", "moonlight":"月光"}


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def _asset(kind, name, description, source, *, origin="project", version="", tags=(), **extra):
    version = version or _digest([name, description, extra])[:12]
    return dict(id=f"{kind}-{_digest([origin, source, kind, name, version])}", kind=kind, name=name,
                description=description, source=source, preview="", origin=origin, version=version,
                tags=list(dict.fromkeys([name, *tags])), **extra)


def _file(root, relative):
    """Refuse relative escape, symbolic links and hidden names, including hidden ancestors."""
    path = Path(relative)
    if path.is_absolute() or any(part.startswith(".") for part in path.parts):
        return None
    try:
        p = projects.safe(root, relative)
        return p if p.is_file() else None
    except (ValueError, OSError):
        return None


def _doc(path):
    if not path:
        return {}
    try:
        if path.stat().st_size <= 4*1024**2:
            data = projects.read(path)
            if isinstance(data, dict):
                return data
    except (ValueError, OSError, RecursionError):
        pass
    return {}


def _pairs(obj):
    if isinstance(obj, dict):
        for k, value in obj.items():
            if isinstance(k, str) and 0 < len(k) <= 100 and isinstance(value, dict):
                yield k, value


def _registry(path, root, origin):
    doc = _doc(path)
    if doc.get("format") != "vagent.assets/2":
        return
    source = path.relative_to(root).as_posix()
    version = str(doc.get("version") or "1")
    for ref, obj in _pairs(doc.get("assets")):
        group, _, key = ref.partition(".")
        kind = _KIND.get(group, group)
        if kind not in _ATTR and kind != "audio":
            continue
        name = _NAMES.get(ref) or str(obj.get("label") or obj.get("collection") or key)
        desc = f"{doc.get('series', '')} · {ref} · {obj.get('root') or obj.get('cue') or key}"
        if obj.get("lens_mm"):
            desc += f"　{obj['lens_mm']} mm"
        patch = {_ATTR[kind]: key if kind == "camera" else name} if kind in _ATTR else {}
        asset = _asset(kind, name, desc, source, origin=origin, version=version, tags=[key, ref],
                       reference=ref, patch=patch)
        audio = obj.get("file")
        if group == "sound" and isinstance(audio, str) and Path(audio).suffix.lower() == ".wav":
            file = _file(path.parent, audio)
            if file and origin == "project":
                asset["preview"] = file.relative_to(root).as_posix()
                asset["preview_kind"] = "audio"
        yield asset
        for action, _ in _pairs(obj.get("actions")):
            yield _asset("action", f"{name} · {action}", f"{ref} · {action}", source,
                         version=version, origin=origin, patch=dict(action=action), tags=[action, _ALIASES.get(action, action)])


def _builtins(include_registry):
    if include_registry:
        yield from _registry(_file(_REPO, "examples/animation/curly-v2/assets.json"), _REPO, "builtin")
    for key, name in LABELS.items():
        yield _asset("action", name, f"机器人 · 电光踏拍 · {key} · 八拍", "src/vagent/motions/pulse.py",
                     origin="builtin", tags=[key], patch=dict(action=key))
    source = "examples/animation/curly-v2/performance.json"
    for key, item in _pairs(_doc(_file(_REPO, source)).get("presets")):
        yield _asset("action", str(item.get("label") or key), f"卷卷表演 · {key}", source,
                     origin="builtin", tags=[key], patch=dict(mood=key), version=_digest(item))
    for key, item in lessons.catalog().items():
        source = ("src/vagent/qa/lessons.py" if key in lessons.LESSONS
                  else f"config/production_lessons/{key}.json")
        yield _asset("lesson", item.title, item.prevention, source, origin="builtin", reference=key,
                     history=item.source, reuse=item.reuse, metrics=list(item.metrics))


def _project_assets(root, project):
    for name in ("continuity.json", "animation.json", "cinema.json", "storyboard.json"):
        path = _file(project, name)
        doc = _doc(path)
        if not doc:
            continue
        source = path.relative_to(root).as_posix()
        for who, desc in _pairs(doc.get("characters")):
            details = " · ".join(str(desc.get(k, "")) for k in ("look", "ability", "state") if desc.get(k))
            yield _asset("character", who, details or doc.get("series", ""), source,
                         tags=[str(desc.get("id", who))], patch=dict(character=who))
        for role, spec in _pairs(doc.get("voices")):
            voice = spec.get("voice")
            if isinstance(voice, str) and re.fullmatch(r"[\w.-]{1,100}", voice):
                yield _asset("audio", voice, f"配音 · {role} · {doc.get('lang') or ''}", source,
                             version=_digest([role, spec]), reference=role)
        if name == "continuity.json":
            current = doc.get("current")
            if isinstance(current, dict):
                for place in (current.get("from"), current.get("to")):
                    if isinstance(place, str) and 0 < len(place) < 120:
                        yield _asset("scene", place, str(doc.get("world", ""))[:220], source, patch=dict(scene=place))
            continue
        if not isinstance(doc.get("shots"), list):
            continue
        for i, shot in enumerate(doc["shots"][:1000], 1):
            if not isinstance(shot, dict):
                continue
            for kind, attr in _ATTR.items():
                value = shot.get(attr)
                if kind == "scene":
                    value = shot.get("world") or value or doc.get("scenery")
                if kind == "character":
                    value = value or doc.get("animal") or ("robot" if (project/"robot2").is_dir() else "")
                if not isinstance(value, str) or not value.strip() or len(value)>100:
                    continue
                value = value.strip()
                desc = f"{_ALIASES.get(value, value)} · {doc.get('title') or project.name} · {shot.get('id', i)}"
                yield _asset(kind, value, desc[:210], source, patch={attr:value},
                             tags=[_ALIASES.get(value, value)], version=_digest([kind,value]))


def _rule(raw):
    if not isinstance(raw, dict):
        raise ValueError("请提供经验名称、触发词和修复方法")
    result = {}
    for key, limit in (("name", 90), ("description", 1200)):
        v = raw.get(key)
        if not isinstance(v, str) or not 0 < len(v.strip()) <= limit:
            raise ValueError(f"请填写 {key}，最多 {limit} 字")
        result[key] = v.strip()
    terms = raw.get("terms")
    if isinstance(terms, str):
        terms = [t.strip() for t in re.split(r"[,，、]", terms) if t.strip()]
    if (not isinstance(terms, list) or not 1 <= len(terms) <= 40
            or any(not isinstance(t, str) or not 0 < len(t.strip()) <= 80 for t in terms)):
        raise ValueError("请填写 1 到 40 个触发词，每个词最多 80 字")
    result["terms"] = sorted(set(t.strip() for t in terms))
    field = raw.get("field") or ""
    if not isinstance(field, str) or (field and field not in _FIELDS):
        raise ValueError("未知的镜头字段")
    if field:
        result["field"] = field
    for key in ("min", "max"):
        v = raw.get(key)
        if v is None:
            continue
        if (field not in _NUMBERS or type(v) not in (float, int)
                or not -1e8 <= v <= 1e8 or not math.isfinite(v)):
            raise ValueError("检查范围仅适用于有效数字字段")
        result[key] = v
    if result.get("min", -math.inf) > result.get("max", math.inf):
        raise ValueError("最小值不能超过最大值")
    return result


@contextmanager
def _folder(root, create):
    """Pin each directory component so replacing a path with a symlink cannot redirect writes."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for name in (projects.FOLDER, "lessons"):
            if create:
                try:
                    os.mkdir(name, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _lesson(rule):
    source = f"{projects.FOLDER}/lessons/{_digest(rule)}.json"
    return _asset("lesson", rule["name"], rule["description"], source, tags=rule["terms"], rule=rule)


def record(root: Path, lesson: dict) -> dict:
    """Persist an immutable literal-trigger rule. Duplicate submissions are idempotent."""
    rule = _rule(lesson)
    asset = _lesson(rule)
    name = Path(asset["source"]).name
    with _folder(root, True) as fd:
        temp = f".{secrets.token_hex(12)}"
        stream = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(stream, "w", encoding="utf-8") as f:
                json.dump(rule, f, ensure_ascii=False, indent=2)
            try:
                os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            except FileExistsError:
                if _read_rule(fd, name) != asset:
                    raise ValueError("已有经验文件内容无效")
        finally:
            os.unlink(temp, dir_fd=fd)
    return asset


def _read_rule(fd, name):
    try:
        stream = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(stream, "rb") as file:
            rule = _rule(json.loads(file.read(32768)))
        if name == _digest(rule)+".json":
            return _lesson(rule)
    except (OSError, ValueError, RecursionError):
        return None


def _rules(root):
    try:
        with _folder(root, False) as fd:
            for name in sorted(os.listdir(fd)):
                if re.fullmatch(r"[0-9a-f]{20}\.json", name):
                    asset = _read_rule(fd, name)
                    if asset:
                        yield asset
    except (FileNotFoundError, NotADirectoryError):
        return


def _cover(root, directory):
    # These are reference sheets for the source production, not isolated asset stills.
    for name in ("shots.jpg", "animation_v2_optimized_60s.jpg", "contact_sheet_portrait.png",
                 "contact_sheet_zh.png", "cover_zh.png", "cover_en.png"):
        image = _file(directory, name)
        if image:
            return image.relative_to(root).as_posix()
    return ""


def collect(root: Path) -> list[dict]:
    """Load a library, or a single project. Limit scans to known, shallow project locations."""
    root = Path(root).resolve(strict=True)
    dirs = sorted(projects._projects(root))
    directories = list(dict.fromkeys([root, *dirs]))
    covers = {d: _cover(root, d) for d in directories}
    registered = []
    for directory in directories:
        for item in _registry(_file(directory, "library/registry.json"), root, "project"):
            if covers[directory] and item["kind"] != "audio":
                item.update(preview=covers[directory], preview_kind="image")
            registered.append(item)
    has_curly = any(a.get("reference") == "character.squirrel" for a in registered)
    assets = [*_rules(root), *_builtins(not has_curly), *registered]
    # Aggregate recurring notes, keeping all source references for provenance.
    merged = {}
    for d in dirs:
        for row in _project_assets(root, d):
            key = row["kind"], row["name"], row["version"]
            if key not in merged:
                # Adding an alphabetically earlier source must not break existing shot links.
                row["id"] = f"{row['kind']}-{_digest(['preset', *key])}"
                merged[key] = row
                row["sources"] = []
            if covers[d] and row["kind"] != "audio" and not merged[key]["preview"]:
                merged[key].update(preview=covers[d], preview_kind="image")
            sources = merged[key]["sources"]
            if row["source"] not in sources:
                sources.append(row["source"])
    assets.extend(merged.values())
    return list({a["id"]: a for a in assets}.values())


def _matches(board, assets):
    rules = lessons.catalog()
    # Studio normalizes props into the singular form. Keep it searchable by the older matcher.
    hits = lessons.match_shots({"shots": [dict(s, props=s.get("props") or s.get("prop"))
                                          for s in board["shots"]]}, rules=rules)
    shots = {s["id"]: s for s in board["shots"]}
    text = {key: " ".join(str(s.get(k) or "") for k in projects.DIRECTION).casefold()
            for key, s in shots.items()}
    prose = {key: " ".join(str(s.get(k) or "") for k in ("text","bridge","result","note")).casefold()
             for key, s in shots.items()}
    for a in assets:
        if a["kind"] == "lesson" and a.get("origin") == "builtin":
            yield a, hits.get(a["reference"], ())
            continue
        tags = a["rule"]["terms"] if a.get("rule") else a.get("tags", [a["name"]])
        tags = [x.casefold() for x in tags if x]
        if a.get("rule"):
            # User terms are literal strings. Regex syntax must stay inert.
            yield a, [key for key, body in text.items() if any(t in body for t in tags)]
            continue
        field = next(iter(a.get("patch", {})), None)
        yield a, [key for key, s in shots.items()
                  if any(t in prose[key] or (field and t == str(s.get(field, "")).casefold()) for t in tags)]


def recommend(board: dict, assets: list) -> dict:
    selected = {s["id"]: [] for s in board["shots"]}
    for a, keys in _matches(board, assets):
        for key in keys:
            if key in selected and (len(selected[key]) < 12 or a["kind"] == "lesson"):
                selected[key].append(a["id"])
    return selected


def checks(board: dict, assets: list) -> list[dict]:
    """Report missing direction and scalar limit violations. No synthetic pass for scene physics."""
    rows = {s["id"]: s for s in board["shots"]}
    issues = []
    known = {a["id"] for a in assets}
    for key, s in rows.items():
        for ref in s.get("assets", []):
            if ref not in known:
                issues.append(dict(id=key, level="warning", message=f"引用资产不可用，请检查版本 {ref}", asset_id=ref))
    for a, keys in _matches(board, assets):
        if a["kind"] != "lesson":
            continue
        rule = a.get("rule", {})
        field = rule.get("field")
        for key in keys:
            if key not in rows:
                continue
            reason = ""
            if field:
                value = rows[key].get(field)
                if value is None or (isinstance(value, str) and not value.strip()):
                    reason = f"缺少 {field}。"
                elif field in _NUMBERS:
                    if type(value) not in (int, float) or not math.isfinite(value):
                        reason = f"{field} 无效。"
                    elif value < rule.get("min", -math.inf):
                        reason = f"{field} 低于 {rule['min']}。"
                    elif value > rule.get("max", math.inf):
                        reason = f"{field} 高于 {rule['max']}。"
                if not reason:
                    continue
            issues.append(dict(id=key, level="warning" if reason else "info", asset_id=a["id"],
                               message=f"{a['name']} · {reason}{a['description']}"))
    return issues
