"""Pre-render checks for one episode folder.

Read-only: this module never writes, renders or synthesizes.  It validates the
storyboard, the robot beats (statically), the timeline and the assets that the
robot path needs, and reports every problem in Chinese.

    from vagent.episode.check import check_folder, format_text
    report = check_folder(folder, phase="pre-render", strict=True)
"""
from __future__ import annotations

import json
import math
import re
import sys
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .. import config as configmod
from .beats_ast import DYNAMIC, parse as parse_beats, require_active_actor
from .spec import SPEC_VERSION, Storyboard, load_storyboard

LEVEL_ICON = {"error": "🔴", "warn": "🟡", "info": "ℹ️"}
LEVEL_ORDER = {"error": 0, "warn": 1, "info": 2}
PROMOTABLE = {"SCRIPT001"}          # --strict upgrades only warnings that block a re-render
DIAGRAM_KINDS = {"flow", "questions", "cycle", "trend", "comparison_split", "question_triad", "triad_sort"}
# Keep in sync with src/vagent/plan/schema.py DiagramModel.motif
DIAGRAM_MOTIFS = frozenset({
    "terminal_door", "computer_workshop", "chat_wall", "audio_to_text", "idea_to_tool",
    "terminal_to_tool", "task_prompt", "voice_to_app", "app_result", "price_labeled_wave",
    "order_queue", "limited_inventory", "visible_output", "value_drivers_sequence", "generic",
})
NUMBER = re.compile(r"\d+(?:[.,]\d+)?%?")
QUOTE_DROP = re.compile(r"[\s，、,。．.！!？?：:；;“”\"'’]")
STIFF_UNCONTRACTED = re.compile(
    r"\b(?:do not|does not|did not|should not|would not|could not|cannot|is not|are not|will not|we are|you are|it is|that is)\b",
    re.IGNORECASE,
)
ESSAY_TRANSITIONS = re.compile(
    r"\b(?:furthermore|moreover|therefore|consequently|in conclusion|nevertheless|additionally|in addition)\b",
    re.IGNORECASE,
)
STIFF_OPENERS = re.compile(r"^(?:of course,|in the end,|however,|meanwhile,)\s", re.IGNORECASE)
LITERAL_ORDINALS = re.compile(r"^(?:first|second|third|fourth|fifth),\s", re.IGNORECASE)


class CheckFatal(RuntimeError):
    """The folder itself cannot be checked (it does not exist)."""


@dataclass
class Issue:
    level: str          # "error" | "warn" | "info"
    code: str
    message: str
    where: str = ""


@dataclass
class Report:
    folder: Path
    phase: str
    spec_version: int
    issues: list[Issue] = field(default_factory=list)
    fatal: bool = False

    @property
    def errors(self) -> int:
        return sum(1 for issue in self.issues if issue.level == "error")

    @property
    def warnings(self) -> int:
        return sum(1 for issue in self.issues if issue.level == "warn")

    @property
    def infos(self) -> int:
        return sum(1 for issue in self.issues if issue.level == "info")

    @property
    def ok(self) -> bool:
        return self.errors == 0


def check_folder(folder: Path, phase: str = "auto", strict: bool = False,
                 langs: list[str] | None = None) -> Report:
    """Validate one episode.  ``phase``: auto | pre-tts | pre-render.  ``langs`` limits timeline checks."""
    if phase not in ("auto", "pre-tts", "pre-render"):
        raise ValueError(f"unknown phase {phase!r}")
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise CheckFatal(f"文件夹不存在：{folder}")

    report = Report(folder=folder, phase=phase, spec_version=SPEC_VERSION)
    with _repo_on_path():
        board = _check_storyboard(folder, report)
        beats_path = folder / "robot2/beats.py"
        if board is None:
            if beats_path.exists() and not (folder / "storyboard.json").exists():
                _add(report, "error", "BEATS010", "有 robot2/beats.py，但没有 storyboard.json", "robot2/beats.py")
            return _finish(report, strict)
        _check_script(board, report)
        _check_storyboard_text(board, report)
        if beats_path.exists():
            _check_beats(folder, board, beats_path, report)
        elif phase == "pre-render":
            _add(report, "error", "BEATS010", "机器人版需要 robot2/beats.py，但这个文件夹里没有", "robot2/")
        else:
            _add(report, "info", "BEATS000", "没有 robot2/beats.py：按故事版处理，跳过机器人检查", "robot2/")
        _check_timeline(folder, board, phase, report, langs)
    return _finish(report, strict)


def _finish(report: Report, strict: bool) -> Report:
    if strict:
        for issue in report.issues:
            if issue.level == "warn" and issue.code in PROMOTABLE:
                issue.level = "error"
    return report


def _add(report: Report, level: str, code: str, message: str, where: str = "") -> None:
    report.issues.append(Issue(level=level, code=code, message=message, where=where))


@contextmanager
def _repo_on_path():
    """story/ and robotfilm/ are repo-root modules; the bridge ends when the check ends."""
    root = str(configmod.PROJECT)
    added = root not in sys.path
    if added:
        sys.path.insert(0, root)
    try:
        yield
    finally:
        if added:
            try:
                sys.path.remove(root)
            except ValueError:
                pass


# ---------------------------------------------------------------- storyboard
def _check_storyboard(folder: Path, report: Report) -> Storyboard | None:
    path = folder / "storyboard.json"
    if not path.exists():
        _add(report, "error", "SB001", "缺少 storyboard.json", "storyboard.json")
        report.fatal = True
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _add(report, "error", "SB001", f"storyboard.json 读不了：{exc}", "storyboard.json")
        report.fatal = True
        return None
    if not isinstance(raw, dict):
        _add(report, "error", "SB001", "storyboard.json 的顶层必须是一个对象", "storyboard.json")
        report.fatal = True
        return None

    specific = False
    shots = raw.get("shots")
    if not isinstance(shots, list) or not shots:
        _add(report, "error", "SB002", "storyboard.json 的 shots 缺失或为空", "storyboard.json")
        specific = True
    else:
        for index, shot in enumerate(shots, 1):
            if not isinstance(shot, dict):
                _add(report, "error", "SB004", f"第 {index} 个镜头不是一个对象", "storyboard.json")
                specific = True
                continue
            if not isinstance(shot.get("id"), int) or isinstance(shot.get("id"), bool):
                _add(report, "error", "SB003", f"第 {index} 个镜头的 id 必须是整数", "storyboard.json")
                specific = True
            if not isinstance(shot.get("narration"), str):
                _add(report, "error", "SB004", f"第 {index} 个镜头缺少 narration，或它不是字符串",
                     "storyboard.json")
                specific = True
            if "params" in shot and not isinstance(shot["params"], dict):
                _add(report, "error", "SB006", f"第 {index} 个镜头的 params 必须是对象", "storyboard.json")
                specific = True

    try:
        board = load_storyboard(path)
    except ValueError as exc:
        if not specific:
            _add(report, "error", "SB001", str(exc), "storyboard.json")
        return None

    from ..qa.lessons import catalog, match_shots

    rules = catalog()
    for key, scenes in match_shots(raw, rules=rules).items():
        lesson = rules[key]
        _add(report, "info", "MOTION001", f"镜头 {', '.join(scenes)} · {lesson.prevention} "
             f"可复用 {lesson.reuse}", "storyboard.json")
    ids = [shot.id for shot in board.shots]
    duplicates = sorted({sid for sid in ids if ids.count(sid) > 1})
    if duplicates:
        _add(report, "error", "SB003", f"镜头 id 重复：{duplicates}", "storyboard.json")
    return board


def _check_script(board: Storyboard, report: Report) -> None:
    if not board.script.strip():
        _add(report, "warn", "SCRIPT001", "没有写 script 路径，无法核对旁白是否逐字等于原稿",
             "storyboard.json")
        return
    path = Path(board.script).expanduser()
    if not path.is_absolute():
        path = configmod.PROJECT / path
    if not path.exists():
        _add(report, "warn", "SCRIPT001", f"原稿路径不存在：{path}；重新渲染会失败", "storyboard.json")
        return
    try:
        from story.narrate import check_script
    except Exception as exc:  # noqa: BLE001 - the checker must not fail because the renderer is missing
        _add(report, "warn", "SCRIPT001", f"无法导入 story.narrate，跳过逐字核对：{exc}", "storyboard.json")
        return
    try:
        check_script(board.model_dump(), path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - ValueError carries the character offset
        _add(report, "error", "SCRIPT002", f"旁白和原稿不一致：{exc}", "storyboard.json")


def _check_storyboard_text(board: Storyboard, report: Report) -> None:
    names = _scene_names()
    if names is None:
        _add(report, "warn", "SB009", "无法导入 story.scenes，跳过场景名检查", "storyboard.json")
    for shot in board.shots:
        if names is not None and shot.scene not in names:
            _add(report, "error", "SB005", f"镜头 {shot.id} 的场景 {shot.scene!r} 不存在；可用：{sorted(names)}",
                 "storyboard.json")
        if not isinstance(shot.params, dict):
            _add(report, "error", "SB006", f"镜头 {shot.id} 的 params 必须是对象", "storyboard.json")
        _check_quote_and_highlight(shot, report)
        for segment in re.split(r"[，。！？；、\s]+", shot.narration):
            if len(segment) > 28:
                _add(report, "warn", "SB010",
                     f"镜头 {shot.id} 旁白含有较长未断句片段（{len(segment)}字：'{segment[:12]}...'），竖屏字幕可能排版过紧",
                     "storyboard.json")

    english = [bool(shot.narration_en.strip()) for shot in board.shots]
    if any(english) and not all(english):
        missing = [shot.id for shot, has in zip(board.shots, english) if not has]
        _add(report, "warn", "SB008", f"英文只覆盖了部分镜头；缺 narration_en 的镜头：{missing}",
             "storyboard.json")
    _check_spoken_english(board, report)
    _check_tts_risk_hints(board, report)
    _check_diagrams(board, report)
    _check_diagram_plan_freshness(report.folder, report)


def _check_tts_risk_hints(board: Storyboard, report: Report) -> None:
    """Emit advisory TTS001 hints for high-retry-risk Chinese shots before TTS synthesis."""
    from ..qa.fast_screen import precheck_tts_text

    raw_shots = [{"id": s.id, "narration": s.narration, "narration_en": s.narration_en} for s in board.shots]
    for hint in precheck_tts_text(raw_shots, lang="zh"):
        _add(report, hint["level"], hint["code"], hint["message"], "storyboard.json")


def _check_spoken_english(board: Storyboard, report: Report) -> None:
    """Warn (SB011) when English narration reads like stiff written translationese instead of spoken speech."""
    en_shots = [(shot.id, shot.narration_en.strip()) for shot in board.shots if shot.narration_en.strip()]
    if not en_shots:
        return

    uncontracted_hits: list[str] = []
    essay_hits: list[str] = []
    stiff_openers: list[int] = []
    ordinal_openers: list[int] = []
    long_shots: list[str] = []

    for sid, text in en_shots:
        for m in STIFF_UNCONTRACTED.finditer(text):
            uncontracted_hits.append(f"镜{sid}:'{m.group(0)}'")
        for m in ESSAY_TRANSITIONS.finditer(text):
            essay_hits.append(f"镜{sid}:'{m.group(0)}'")
        if STIFF_OPENERS.search(text):
            stiff_openers.append(sid)
        if LITERAL_ORDINALS.search(text):
            ordinal_openers.append(sid)
        words = re.findall(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?", text)
        if len(words) > 24:
            long_shots.append(f"镜{sid}({len(words)}词)")

    notes: list[str] = []
    if len(uncontracted_hits) >= 2:
        sample = "、".join(uncontracted_hits[:4])
        notes.append(f"未缩略书面表达较多（{sample}），建议改用 don't/doesn't/it's 等口语缩略")
    if essay_hits:
        sample = "、".join(essay_hits[:3])
        notes.append(f"含书面论文连接词（{sample}），建议改用自然口语过渡")
    if len(stiff_openers) >= 2:
        notes.append(f"多处书面直译句首（镜头 {stiff_openers[:4]}），建议改用更自然的口语起句")
    if len(ordinal_openers) >= 3:
        notes.append(f"连续出现中式直译序数词（First/Second/Third...，镜头 {ordinal_openers[:5]}），建议改用 One:/Two: 或更自然的口播节奏")
    if long_shots:
        notes.append(f"单镜英文偏长（{'、'.join(long_shots[:3])}），建议拆短到 6–16 词一口气说完")

    if notes:
        _add(report, "warn", "SB011", "英文旁白偏书面/直译：" + "；".join(notes), "storyboard.json")


def _check_quote_and_highlight(shot, report: Report) -> None:
    missing = []
    for quote, base, label in ((shot.quote, shot.narration, "quote"),
                               (shot.quote_en, shot.narration_en, "quote_en")):
        if quote and _quote_norm(quote) not in _quote_norm(base):
            missing.append(f"{label} {quote!r} 不是原话")
    pairs = [(word, shot.narration, "highlight") for word in shot.highlight]
    pairs += [(word, shot.narration_en, "highlight_en") for word in shot.highlight_en]
    for keyword, base, label in pairs:
        if keyword and _squash(keyword) not in _squash(base):
            missing.append(f"{label} 高亮词 {keyword!r} 不在对应语言的旁白里")
    if missing:
        _add(report, "warn", "SB007", f"镜头 {shot.id}：" + "；".join(missing), "storyboard.json")


def _quote_norm(text: str) -> str:
    return QUOTE_DROP.sub("", text).lower()


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


@lru_cache(maxsize=1)
def _scene_names() -> frozenset[str] | None:
    try:
        from story.scenes import NAMES
        return frozenset(NAMES)
    except Exception:  # noqa: BLE001 - a missing renderer is reported by the beat checks
        return None


# ---------------------------------------------------------------- SVG diagrams
def _check_diagrams(board: Storyboard, report: Report) -> None:
    missing = []
    for shot in board.shots:
        present = [(lang, getattr(shot, f"diagram_{lang}", None)) for lang in ("zh", "en")]
        present = [(lang, diagram) for lang, diagram in present if diagram is not None]
        if not present:
            missing.append(shot.id)
            continue
        if shot.narration_en.strip():
            have = {lang for lang, _ in present}
            for lang in {"zh", "en"} - have:
                _add(report, "warn", "SVG002",
                     f"镜头 {shot.id} 缺少 diagram_{lang}；该语言会退回关键词猜测", "storyboard.json")
        for lang, diagram in present:
            _check_one_diagram(shot, lang, diagram, report)
    if missing:
        _add(report, "warn", "SVG002",
             f"镜头 {', '.join(str(sid) for sid in missing)} 没有显式 diagram_zh/en；"
             "渲染时会退回关键词猜测", "storyboard.json")


def _check_one_diagram(shot, lang: str, diagram: Any, report: Report) -> None:
    where = f"storyboard.json 镜头 {shot.id} diagram_{lang}"
    if not isinstance(diagram, dict):
        _add(report, "error", "SVG001", f"diagram_{lang} 必须是一个对象", where)
        return
    kind = diagram.get("kind")
    if kind not in DIAGRAM_KINDS:
        _add(report, "error", "SVG001", f"kind={kind!r} 不在 {sorted(DIAGRAM_KINDS)} 里", where)
    motif = diagram.get("motif", "generic")
    if motif not in DIAGRAM_MOTIFS:
        _add(report, "warn", "SVG001", f"motif={motif!r} 不认识；渲染器会按 generic 处理", where)
    labels = diagram.get("labels")
    if not isinstance(labels, list) or not (1 <= len(labels) <= 3):
        _add(report, "error", "SVG001", "labels 必须是 1–3 条的列表", where)
        labels = []
    for label in labels:
        if not isinstance(label, str) or not label.strip() or len(label) > 12:
            _add(report, "error", "SVG001", f"label {label!r} 必须是非空、最多 12 个字符的字符串", where)
    icons = diagram.get("icons", [])
    if not isinstance(icons, list) or len(icons) > 3:
        _add(report, "error", "SVG001", "icons 必须是最多 3 个的列表", where)
        icons = []
    known = _icon_names()
    if known is None:
        if not any(issue.code == "SVG003" for issue in report.issues):
            _add(report, "warn", "SVG003", "无法导入 render.icons，跳过图标名检查", where)
    else:
        for name in icons:
            if name not in known:
                _add(report, "error", "SVG001", f"图标 {name!r} 不在仓库图标列表里", where)
    _check_diagram_numbers(shot, labels, where, report)


def _check_diagram_numbers(shot, labels: list[Any], where: str, report: Report) -> None:
    source = _source_numbers()
    if source is None:
        if not any(issue.code == "SVG003" for issue in report.issues):
            _add(report, "warn", "SVG003", "无法导入 plan.schema，跳过图解数字检查", where)
        return
    stated = source(shot.narration)
    for label in labels:
        if not isinstance(label, str):
            continue
        for number in NUMBER.findall(label):
            if _normal_number(number) not in stated:
                _add(report, "error", "SVG001",
                     f"label 里的数字 {number} 不在这个镜头的旁白里（数据红线）", where)


def _normal_number(number: str) -> str:
    return number.replace(",", "").rstrip("%")


@lru_cache(maxsize=1)
def _icon_names() -> frozenset[str] | None:
    try:
        from ..render.icons import names
        return frozenset(names())
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=1)
def _source_numbers():
    try:
        from ..plan.schema import source_numbers
        return source_numbers
    except Exception:  # noqa: BLE001 - the number check is a bonus, not a reason to fail
        return None


# ---------------------------------------------------------------- beats.py
def _check_beats(folder: Path, board: Storyboard, beats_path: Path, report: Report) -> None:
    parsed = parse_beats(beats_path)
    where = "robot2/beats.py"
    if parsed.error:
        _add(report, "error", "BEATS001", parsed.error, where)
        return
    for note in parsed.dynamic:
        _add(report, "warn", "BEATS009", note, where)
    if _pose_names() is None and any(
            isinstance(beat, dict) and isinstance(beat.get("pose"), str)
            for beat in parsed.beats.values()):
        _add(report, "warn", "BEATS009", "无法导入 robotfilm.poses，跳过姿态名检查", where)

    props = parsed.props
    if parsed.props_dynamic:
        static_props: list[str] = []
    elif props is None or len(props) == 0:
        # Prop-free episodes (PROPS = [] or omitted) are the standard mode for
        # below-the-moon Manim sky stage videos; no 9-grid props sheet is needed.
        static_props = []
    elif any(prop is DYNAMIC for prop in props):
        _add(report, "warn", "BEATS009", "PROPS 里有动态项，名称检查跳过", where)
        static_props = []
    else:
        static_props = [prop for prop in props if isinstance(prop, str)]
        if (len(props) != _prop_count() or len(static_props) != len(props)
                or len(set(static_props)) != len(static_props)
                or any(not prop.strip() for prop in static_props)):
            _add(report, "error", "BEATS002",
                 f"PROPS 要么留空 []（无道具模式），要么是 {_prop_count()} 个唯一字符串；现在是 {len(props)} 个", where)

    shot_ids = {shot.id for shot in board.shots}
    if parsed.beat_key_error:
        _add(report, "error", "BEATS003", parsed.beat_key_error, where)
    elif not parsed.beats_dynamic:
        beat_ids = set(parsed.beats)
        if beat_ids != shot_ids:
            missing = sorted(shot_ids - beat_ids)
            extra = sorted(beat_ids - shot_ids)
            _add(report, "error", "BEATS003",
                 f"BEATS 的镜头 id 和 storyboard 对不上：缺 {missing or '无'}，多 {extra or '无'}", where)

        all_keys = _station_keys(parsed.beats)
        keys_dynamic = _station_keys_dynamic(parsed.beats)
        for beat_id, beat in parsed.beats.items():
            _check_one_beat(beat_id, beat, static_props, shot_ids, all_keys, keys_dynamic, report)

    _check_flags(parsed.flags, report)
    _check_prop_roles(folder, parsed, static_props, report)
    _check_scene_logic(folder, board, parsed, report)

    if static_props and not (folder / "robot2/frames/道具图_v1.png").exists():
        _add(report, "error", "ASSET001", "beats.py 声明了 PROPS，但缺少 robot2/frames/道具图_v1.png", "robot2/frames/")
    missing = _missing_robot_assets(configmod.PROJECT)
    if missing is None:
        _add(report, "warn", "BEATS009", "无法导入 robotfilm.series_assets，跳过素材检查", where)
    elif missing:
        _add(report, "error", "ASSET002", f"机器人素材缺失：{', '.join(missing)}", "robotfilm/assets/")


def _check_one_beat(beat_id, beat, props, shot_ids, all_keys, keys_dynamic, report: Report) -> None:
    where = f"robot2/beats.py BEATS[{beat_id}]"
    if beat is DYNAMIC:
        _add(report, "warn", "BEATS009", f"BEATS[{beat_id}] 是动态写法，跳过检查", where)
        return
    if not isinstance(beat, dict):
        _add(report, "error", "BEATS004", f"BEATS[{beat_id}] 必须是一个对象", where)
        return
    for key in ("walk", "leave"):
        value = beat.get(key, 0)
        if value is DYNAMIC:
            _add(report, "warn", "BEATS009", f"{key} 是动态写法，跳过检查", where)
            continue
        if not _is_number(value):
            _add(report, "error", "BEATS004", f"{key} 必须是数字", where)
        elif value < 0:
            _add(report, "error", "BEATS004", f"{key} 不能是负数", where)

    if "gesture" in beat and beat["gesture"] is not DYNAMIC:
        from ..motions.presenter import GESTURES
        if not isinstance(beat["gesture"], str) or beat["gesture"] not in GESTURES:
            _add(report, "error", "BEATS007", f"未知讲解手势 {beat['gesture']!r}", where)
    if "auto_motion" in beat and beat["auto_motion"] is not DYNAMIC and not isinstance(beat["auto_motion"], bool):
        _add(report, "error", "BEATS004", "auto_motion 必须是布尔值", where)

    pose = beat.get("pose")
    if pose is DYNAMIC:
        _add(report, "warn", "BEATS009", "pose 是动态写法，跳过姿态检查", where)
    elif isinstance(pose, str) and not pose.startswith("bvh:"):
        names = _pose_names()
        if names is not None and pose not in names:
            _add(report, "error", "BEATS007", f"未知姿态 {pose!r}；可用：{sorted(names)}", where)

    actions = beat.get("actions", [])
    if actions is DYNAMIC:
        _add(report, "warn", "BEATS009", "actions 是动态写法，跳过检查", where)
    elif not isinstance(actions, list):
        _add(report, "error", "BEATS004", "actions 必须是列表", where)
    else:
        for index, action in enumerate(actions, 1):
            if action is DYNAMIC:
                _add(report, "warn", "BEATS009", f"actions[{index}] 是动态写法，跳过检查", where)
                continue
            if not isinstance(action, dict):
                _add(report, "error", "BEATS008", f"actions[{index}] 必须是对象", where)
                continue
            action_pose = action.get("pose")
            if isinstance(action_pose, str) and action_pose.startswith("pulse_"):
                from ..motions import LABELS
                if action_pose not in LABELS:
                    _add(report, "error", "BEATS007", f"actions[{index}] 未知舞蹈动作 {action_pose!r}", where)
            duration = action.get("duration")
            if duration is DYNAMIC:
                _add(report, "warn", "BEATS009",
                     f"actions[{index}].duration 是动态写法，跳过检查", where)
                continue
            if not _is_number(duration) or duration <= 0:
                _add(report, "error", "BEATS008", f"actions[{index}].duration 必须大于 0", where)

    stations = beat.get("stations", [])
    if stations is DYNAMIC:
        _add(report, "warn", "BEATS009", "stations 是动态写法，跳过检查", where)
    elif not isinstance(stations, (list, tuple)):
        _add(report, "error", "BEATS005", "stations 必须是列表", where)
    else:
        for index, station in enumerate(stations, 1):
            _check_station(beat_id, index, station, props, shot_ids, all_keys, keys_dynamic, report)

    front = beat.get("front")
    if front is DYNAMIC:
        _add(report, "warn", "BEATS009", "front 是动态写法，跳过正面姿态检查", where)
    elif front is not None:
        if not isinstance(front, (tuple, list)) or len(front) != 2:
            _add(report, "error", "BEATS004", "front 需要 (转身秒数, [姿态切换秒数])", where)
        else:
            at, fades = front
            if at is DYNAMIC or fades is DYNAMIC or (isinstance(fades, (tuple, list)) and DYNAMIC in fades):
                _add(report, "warn", "BEATS009", "front 的时间是动态写法，跳过时间检查", where)
            elif not _is_number(at) or at < 0 or not isinstance(fades, (tuple, list)):
                _add(report, "error", "BEATS004", "front 需要非负的转身时间和切换时间列表", where)
            elif any(not _is_number(t) or t < at for t in fades) or list(fades) != sorted(fades):
                _add(report, "error", "BEATS004", "front 的切换时间必须按顺序排列并从转身开始", where)

    hold = beat.get("hold")
    if hold is DYNAMIC:
        _add(report, "warn", "BEATS009", "hold 是动态写法，跳过检查", where)
    elif hold is not None:
        _check_hold(beat_id, hold, props, report)


def _check_station(beat_id, index, station, props, shot_ids, all_keys, keys_dynamic,
                   report: Report) -> None:
    where = f"robot2/beats.py BEATS[{beat_id}].stations[{index}]"
    if station is DYNAMIC:
        _add(report, "warn", "BEATS009", "station 是动态写法，跳过检查", where)
        return
    if not isinstance(station, (list, tuple)) or len(station) not in (3, 4):
        _add(report, "error", "BEATS005", "station 必须是 (道具名, x, 高度) 或再加选项对象", where)
        return
    name, x, height = station[:3]
    if any(value is DYNAMIC for value in (name, x, height)):
        _add(report, "warn", "BEATS009", "station 的道具/坐标是动态写法，跳过检查", where)
        return
    if not isinstance(name, str) or (props and name not in props):
        _add(report, "error", "BEATS005", f"station 的道具 {name!r} 不在 PROPS 里", where)
    if not _is_number(x) or not 0 <= x <= 1:
        _add(report, "error", "BEATS006", f"station 的 x 必须在 0–1；现在是 {x!r}", where)
    if not _is_number(height) or height <= 0:
        _add(report, "error", "BEATS006", f"station 的 height 必须大于 0；现在是 {height!r}", where)
    if len(station) < 4:
        return
    options = station[3]
    if options is DYNAMIC:
        _add(report, "warn", "BEATS009", "station 选项是动态写法，跳过检查", where)
        return
    if not isinstance(options, dict):
        _add(report, "error", "BEATS005", "station 的第 4 项必须是选项对象", where)
        return
    for key in ("out", "after", "left_at", "key"):
        if options.get(key) is DYNAMIC:
            _add(report, "warn", "BEATS009", f"station 的 {key} 是动态写法，跳过检查", where)
    out = options.get("out")
    if out is not None and out is not DYNAMIC and (
            not isinstance(out, int) or isinstance(out, bool) or out not in shot_ids):
        _add(report, "error", "BEATS011", f"station 的 out={out!r} 不是镜头 id", where)
    after = options.get("after")
    if after is not None and after is not DYNAMIC and not keys_dynamic and after not in all_keys:
        _add(report, "error", "BEATS011", f"station 的 after={after!r} 找不到同名的 station key", where)
    left_at = options.get("left_at")
    if left_at is not None and left_at is not DYNAMIC and (not _is_number(left_at) or left_at < 0):
        _add(report, "error", "BEATS006", "station 的 left_at 必须是不小于 0 的数字", where)


def _check_hold(beat_id, hold, props, report: Report) -> None:
    where = f"robot2/beats.py BEATS[{beat_id}].hold"
    if not isinstance(hold, (list, tuple)) or len(hold) != 3:
        _add(report, "error", "BEATS012", "hold 必须是 (道具名, 高度, 从第几秒开始)", where)
        return
    if any(value is DYNAMIC for value in hold):
        _add(report, "warn", "BEATS009", "hold 含动态值，跳过检查", where)
        return
    name, height, from_s = hold
    if not isinstance(name, str) or (props and name not in props):
        _add(report, "error", "BEATS012", f"hold 的道具 {name!r} 不在 PROPS 里", where)
    if not _is_number(height) or height <= 0:
        _add(report, "error", "BEATS012", "hold 的高度必须大于 0", where)
    if not _is_number(from_s) or from_s < 0:
        _add(report, "error", "BEATS012", "hold 的开始时间必须是不小于 0 的数字", where)


def _check_flags(flags: dict, report: Report) -> None:
    where = "robot2/beats.py"
    for name in ("SOLID_PROPS", "SVG_DIAGRAMS", "SUBTITLE_PANEL", "SKY_WORDS", "QUOTES", "COVER_TITLE"):
        value = flags.get(name)
        if value is not None and not isinstance(value, bool):
            _add(report, "error", "BEATS004", f"{name} 必须是 true/false", where)
    machine = flags.get("MACHINE")
    if machine is not None and machine is not DYNAMIC and not isinstance(machine, str):
        _add(report, "error", "BEATS004", "MACHINE 必须是字符串或 None", where)
    svg_props = flags.get("SVG_PROPS")
    if svg_props is not None and svg_props is not DYNAMIC:
        if not isinstance(svg_props, (list, tuple, set)) or any(not isinstance(x, str) for x in svg_props):
            _add(report, "error", "BEATS004", "SVG_PROPS 必须是字符串列表/集合", where)
    prop_roles = flags.get("PROP_ROLES")
    if prop_roles is not None and prop_roles is not DYNAMIC:
        if not isinstance(prop_roles, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                                   for k, v in prop_roles.items()):
            _add(report, "error", "PROP001", "PROP_ROLES 必须是 {道具名: 语义角色} 的字符串字典", where)
    actors = flags.get("ACTORS")
    if actors is not None and actors is not DYNAMIC:
        if not isinstance(actors, dict) or any(not isinstance(name, str) or not isinstance(spec, dict)
                                               for name, spec in actors.items()):
            _add(report, "error", "ACTOR001", "ACTORS 必须是 {角色名: 配置对象} 的字典", where)
        else:
            for name, spec in actors.items():
                scale = spec.get("scale", 1.0)
                x = spec.get("x")
                offset = spec.get("offset")
                if not _is_number(scale) or scale <= 0:
                    _add(report, "error", "ACTOR002", f"角色 {name!r} 的 scale 必须大于 0", where)
                if x is not None and (not _is_number(x) or not 0 <= x <= 1):
                    _add(report, "error", "ACTOR002", f"角色 {name!r} 的 x 必须在 0–1", where)
                if offset is not None and (not _is_number(offset) or not -1 <= offset <= 1):
                    _add(report, "error", "ACTOR002", f"角色 {name!r} 的 offset 必须在 -1–1", where)
    primary = flags.get("PRIMARY_ACTOR")
    if primary is not None and primary is not DYNAMIC and not isinstance(primary, str):
        _add(report, "error", "ACTOR001", "PRIMARY_ACTOR 必须是字符串", where)
    actor_mode = flags.get("ACTOR")
    try:
        require_active_actor(actor_mode)
    except ValueError as exc:
        _add(report, "error", "ACTOR004", str(exc), where)
    if actor_mode is not None and actor_mode is not DYNAMIC and str(actor_mode).lower() == "2d":
        _add(report, "warning", "ACTOR003",
             "beats.py 显式启用了旧版 ACTOR='2d'；新建单人知识讲解默认使用 ACTOR='real_pip'",
             where)
    full_stage = flags.get("THREE3D_FULL_STAGE")
    if full_stage is False:
        _add(report, "warning", "ACTOR003",
             "beats.py 关闭了 THREE3D_FULL_STAGE=False（会退回旧版 Cairo 背景）；默认应保持 True",
             where)


def _load_prop_plan(folder: Path) -> dict | None:
    """Read the locked zh plan; checking stays read-only and never regenerates it."""
    candidates = (folder / "robot2/review/diagram_plan_zh.json", folder / "diagram_plan.json")
    for path in candidates:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if "languages" in data:
            return data.get("languages", {}).get("zh")
        return data
    return None


def _prop_candidates(role: str, props: list[str]) -> list[str]:
    from robotfilm.diagram_planner import prop_role_candidates
    return prop_role_candidates(role, props)


def _check_prop_roles(folder: Path, parsed, props: list[str], report: Report) -> None:
    """Require every semantic role in the locked diagram plan to reach a real station."""
    plan = _load_prop_plan(folder)
    if not plan:
        return
    required: dict[int, set[str]] = {}
    for item in plan.get("plans", []):
        roles = {role for role in item.get("prop_roles", []) if isinstance(role, str) and role}
        if roles:
            required[int(item.get("shot_id"))] = roles
    required_roles = set().union(*required.values()) if required else set()
    if not required_roles:
        return
    where = "robot2/beats.py PROP_ROLES"
    mapping = parsed.flags.get("PROP_ROLES")
    if mapping is None:
        suggestions = {role: _prop_candidates(role, props) for role in sorted(required_roles)}
        _add(report, "error", "PROP002",
             f"diagram_plan 要求语义角色 {sorted(required_roles)}，但 beats.py 缺少 PROP_ROLES；"
             f"候选道具建议：{suggestions}；robot2/review/PROP_ROLES.suggestion.py 可供确认后复制", where)
        return
    if mapping is DYNAMIC or not isinstance(mapping, dict):
        _add(report, "error", "PROP002", "PROP_ROLES 是动态写法，无法确认 SVG 语义是否有对应道具", where)
        return
    for prop, role in mapping.items():
        if prop not in props:
            _add(report, "error", "PROP003", f"PROP_ROLES 的道具 {prop!r} 不在 PROPS 里", where)
    for role in sorted(required_roles):
        mapped = [prop for prop, mapped_role in mapping.items() if mapped_role == role]
        if not mapped:
            _add(report, "error", "PROP002",
                 f"语义角色 {role!r} 没有对应道具；候选道具建议：{_prop_candidates(role, props)}", where)
            continue
        if parsed.beats_dynamic:
            _add(report, "error", "PROP004", f"BEATS 动态，无法确认角色 {role!r} 的道具是否实际出现在镜头", where)
            continue
        for shot_id, roles in required.items():
            if role not in roles:
                continue
            stations = parsed.beats.get(shot_id, {}).get("stations", [])
            names = {station[0] for station in stations if isinstance(station, (list, tuple)) and station}
            if not names.intersection(mapped):
                _add(report, "error", "PROP005",
                     f"镜头 {shot_id} 的语义角色 {role!r} 映射到 {mapped}，但 stations 没有使用这些道具", where)
    _check_prop_sheet_structure(folder, props, required_roles, report)


def _check_prop_sheet_structure(folder: Path, props: list[str], required_roles: set[str], report: Report) -> None:
    """Check segmentation of the declared sheet; this is structural, not vision recognition."""
    if not required_roles:
        return
    sheet = folder / "robot2/frames/道具图_v1.png"
    if not sheet.is_file():
        return
    try:
        from robotfilm.robot_story import load_props
        load_props(sheet, None, props, solid_props=True)
    except Exception as exc:  # noqa: BLE001 - report QA failure, don't crash checker
        _add(report, "warn", "PROP006", f"道具图无法按 PROPS 切分为 {len(props)} 个独立对象：{exc}", str(sheet))


def _check_scene_logic(folder: Path, board: Storyboard, parsed, report: Report) -> None:
    """Validate the explicit story state contract when an episode supplies one."""
    from vagent.story_logic import load, validate, validate_against_beats
    plan = load(folder)
    if not plan:
        return
    if plan.get("status") != "locked":
        _add(report, "warn", "LOGIC000", "scene_plan 仍是 needs_review；渲染器不会把未确认的故事关系当成事实", "scene_plan.json")
    board_data = board.model_dump() if hasattr(board, "model_dump") else {}
    issues = validate(plan, board_data) + validate_against_beats(plan, parsed)
    for issue in issues:
        _add(report, issue.level, issue.code, issue.message, issue.where or "scene_plan.json")


def _check_diagram_plan_freshness(folder: Path, report: Report) -> None:
    from vagent.run_manifest import sha256_file
    for lang, timeline_name in (("zh", "timeline.json"), ("en", "timeline_en.json")):
        path = folder / "robot2" / "review" / f"diagram_plan_{lang}.json"
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        inputs = data.get("inputs") or {}
        if not inputs:
            _add(report, "warn", "DGRAM006", f"{lang} diagram_plan 没有输入哈希，无法确认是否对应当前 storyboard/timeline；建议重新生成", str(path))
            continue
        for label, current_path, key in (
                ("storyboard", folder / "storyboard.json", "storyboard_sha256"),
                ("timeline", folder / timeline_name, "timeline_sha256")):
            current = sha256_file(current_path)
            locked = inputs.get(key)
            if current and locked and current != locked:
                _add(report, "error", "DGRAM006", f"{lang} diagram_plan 已过期：{label} 已变化，请重新生成图解计划", str(path))


def _station_keys(beats: dict) -> set[str]:
    keys = set()
    for beat in beats.values():
        if not isinstance(beat, dict):
            continue
        stations = beat.get("stations")
        if not isinstance(stations, (list, tuple)):
            continue
        for station in stations:
            if isinstance(station, (list, tuple)) and len(station) >= 4 and isinstance(station[3], dict):
                key = station[3].get("key")
                if isinstance(key, str) and key:
                    keys.add(key)
    return keys


def _station_keys_dynamic(beats: dict) -> bool:
    for beat in beats.values():
        if beat is DYNAMIC:
            return True
        if not isinstance(beat, dict):
            continue
        stations = beat.get("stations")
        if stations is DYNAMIC:
            return True
        if not isinstance(stations, (list, tuple)):
            continue
        for station in stations:
            if station is DYNAMIC:
                return True
            if not isinstance(station, (list, tuple)) or len(station) < 4:
                continue
            options = station[3]
            if options is DYNAMIC:
                return True
            if isinstance(options, dict) and options.get("key") is DYNAMIC:
                return True
    return False


@lru_cache(maxsize=1)
def _prop_count() -> int:
    try:
        from robotfilm.series_assets import PROP_SHEET_COUNT
        return PROP_SHEET_COUNT
    except Exception:  # noqa: BLE001
        return 9


@lru_cache(maxsize=1)
def _pose_names() -> frozenset[str] | None:
    try:
        from robotfilm.poses import POSES
        return frozenset(POSES)
    except Exception:  # noqa: BLE001
        return None


def _missing_robot_assets(root: Path) -> list[str] | None:
    try:
        from robotfilm.series_assets import REQUIRED_ROBOT_ASSETS
    except Exception:  # noqa: BLE001
        return None
    return [name for name in REQUIRED_ROBOT_ASSETS if not (root / "robotfilm/assets" / name).exists()]


def _is_number(value: Any) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


# ---------------------------------------------------------------- timeline
def _check_timeline(folder: Path, board: Storyboard, phase: str, report: Report,
                    langs: list[str] | None = None) -> None:
    if langs is None:
        langs = ["zh"] + (["en"] if all(shot.narration_en.strip() for shot in board.shots) else [])
    langs = [lang for lang in langs if lang in ("zh", "en")]
    for lang in langs:
        tag = "" if lang == "zh" else "_en"
        path = folder / f"timeline{tag}.json"
        if not path.exists():
            if phase == "pre-render":
                _add(report, "error", "TL001", f"缺少 timeline{tag}.json；先跑 story.render --stills",
                     path.name)
            else:
                _add(report, "info", "TL000", f"还没有 timeline{tag}.json（配音后会生成）", path.name)
            continue
        try:
            timeline = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            _add(report, "error", "TL001", f"timeline{tag}.json 读不了：{exc}", path.name)
            continue
        if not isinstance(timeline, dict):
            _add(report, "error", "TL001", "timeline 的顶层必须是一个对象", path.name)
            continue
        _check_one_timeline(timeline, board, folder, lang, path.name, report)


def _check_one_timeline(timeline: dict, board: Storyboard, folder: Path, lang: str, name: str,
                        report: Report) -> None:
    duration = timeline.get("duration")
    if not _is_number(duration) or duration <= 0:
        _add(report, "error", "TL002", "duration 必须是大于 0 的数字", name)
        duration = 0.0
    shots = timeline.get("shots")
    if not isinstance(shots, list):
        _add(report, "error", "TL003", "shots 必须是列表", name)
        shots = []
    ids = [shot.get("id") for shot in shots if isinstance(shot, dict)]
    wanted = [shot.id for shot in board.shots]
    if ids != wanted:
        _add(report, "error", "TL003", f"镜头 id 与 storyboard 不一致：timeline {ids}，storyboard {wanted}", name)
    for shot_index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            _add(report, "error", "TL003", f"shots[{shot_index}] 必须是对象", name)
            continue
        sid = shot.get("id")
        start, end = shot.get("start"), shot.get("end")
        if not _is_number(start) or not _is_number(end):
            _add(report, "error", "TL004", f"镜头 {sid} 的 start/end 必须是数字", name)
            continue
        if end <= start:
            _add(report, "error", "TL004", f"镜头 {sid} 的 end 必须大于 start", name)
        if "subs" not in shot:
            subs = []
        else:
            subs = shot["subs"]
            if not isinstance(subs, list):
                _add(report, "error", "TL005", f"镜头 {sid} 的 subs 必须是列表", name)
                subs = []
        for sub_index, sub in enumerate(subs):
            if not isinstance(sub, dict):
                _add(report, "error", "TL005", f"镜头 {sid} 的 subs[{sub_index}] 必须是对象", name)
                continue
            sub_start, sub_end = sub.get("start"), sub.get("end")
            if not _is_number(sub_start) or not _is_number(sub_end):
                _add(report, "error", "TL005", f"镜头 {sid} 的字幕时间必须是数字", name)
            elif sub_end < sub_start or sub_start < -0.001 or (duration and sub_end > duration + 0.001):
                _add(report, "error", "TL005",
                     f"镜头 {sid} 的字幕 {sub_start}–{sub_end}s 超出 0–{duration}s 或倒序", name)
    tag = "" if lang == "zh" else "_en"
    voice = folder / "build" / f"voice{tag}.wav"
    if not voice.exists():
        _add(report, "error", "VOICE001", f"有 timeline 但缺少 build/voice{tag}.wav", "build/")
    elif timeline.get("voice_sha256"):
        from ..run_manifest import sha256_file

        if timeline["voice_sha256"] != sha256_file(voice):
            _add(report, "error", "VOICE002", "时间线和音轨来自不同的配音结果，请重新生成时间线", name)


# ---------------------------------------------------------------- output
def format_text(report: Report) -> str:
    header = f"# 出片前检查：{report.folder.name}"
    if not report.issues:
        return (f"✅ 没发现问题（{report.folder.name}，spec v{report.spec_version}，"
                f"phase {report.phase}）")
    lines = [header, ""]
    for issue in sorted(report.issues, key=lambda item: LEVEL_ORDER[item.level]):
        where = f"（{issue.where}）" if issue.where else ""
        lines.append(f"- {LEVEL_ICON[issue.level]} [{issue.code}] {issue.message}{where}")
    lines += ["", f"共 {report.errors} 个必须修，{report.warnings} 个值得看，{report.infos} 个提示"
                  f"（spec v{report.spec_version}，phase {report.phase}）"]
    return "\n".join(lines)


def format_json(report: Report) -> dict:
    return {
        "spec_version": report.spec_version,
        "folder": str(report.folder),
        "phase": report.phase,
        "fatal": report.fatal,
        "summary": {"errors": report.errors, "warnings": report.warnings, "infos": report.infos},
        "issues": [asdict(issue) for issue in report.issues],
    }
