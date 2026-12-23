"""Production lessons shared by storyboards, animators and delivery checks.

Text is a prompt for inspection only. A matching word can never pass or
fail a shot. The numerical measurements come from the renderer.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import re


@dataclass(frozen=True)
class Lesson:
    title: str
    source: str
    trigger: str
    prevention: str
    reuse: str
    metrics: tuple[str, ...]


# Each lesson couples a historical failure to its repair and its regression test.
# Distances are in the project's world units, angles in radians.
SOURCE = "《卷卷照相馆》S01E05《一张空照片》追逐试镜"
LESSONS = {
    "joined_prop": Lesson(
        "杆与道具头同步", SOURCE,
        r"捕[虫蝶蝇]网|捕网|抄网|网[兜圈柄沿拍杆]|网扑空|挥[网拍杆棒锤]|长柄|球拍|扫[帚把]|锤子|鱼竿|钓竿"
        r"|\b(?:(?:butterfly|fishing|insect) net|racket|racquet|broom|hammer|fishing rod|swing\w* (?:the |a )?net)\b",
        "从同一握点和方向算出杆端与道具头。检查接缝、杆长和安装角，受力弯曲单独指定时段。",
        "cinema_v31.interaction.SocketProp",
        ("joint_gap", "length_error", "angle_error"),
    ),
    "approach": Lesson(
        "先到梯前再上梯", SOURCE,
        r"梯子|梯[级顶脚架]|[上登爬扶滑]梯|[上爬登]台阶|攀登|楼梯|(?:^|\s)climb\b|\b(?:ladder|stepladder|stairs|staircase)\b",
        "用同一套梯级坐标摆放梯子和脚底。先在梯前留出身体空间，再检查每次落脚。",
        "cinema_v31.interaction.Climb",
        ("front_clearance", "foot_error"),
    ),
    "support": Lesson(
        "承重时保持原有接点和零件", SOURCE,
        r"[挂弯铜吊铁金]钩|钩[子住上]|勾住|挂[在住到上]|悬挂|悬吊|吊在|\b(?:hooks?|hooked|hangs? from|hanging|suspended)\b",
        "先让支撑物入画。让已有表面接触，受力后跟随支点。核对接触前后的零件清单。",
        "vagent.qa.motion.part_delta",
        ("contact_error", "anchor_drift", "parts_changed"),
    ),
}


DIRECTORY = Path(__file__).resolve().parents[3] / "config/production_lessons"


def catalog():
    """Load curated local additions as data only. Never execute per-project code."""
    rules = LESSONS.copy()
    for path in sorted(DIRECTORY.glob("*.json")):
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict) or path.stem in rules or not path.stem.isidentifier():
            raise ValueError(f"Invalid or duplicate production lesson {path.name}")
        attrs = ("title", "source", "prevention", "reuse")
        if not all(isinstance(data.get(k), str) and data[k].strip() for k in attrs):
            raise ValueError(f"Missing production lesson fields in {path.name}")
        for field in ("terms", "metrics"):
            items = data.get(field)
            if (not isinstance(items, list) or not items or
                    not all(isinstance(s, str) and s.strip() for s in items) or len(set(items)) != len(items)):
                raise ValueError(f"Invalid {field} in {path.name}")
        rules[path.stem] = Lesson(**{k: data[k] for k in attrs}, metrics=tuple(data["metrics"]),
                                  trigger="|".join(re.escape(s) for s in data["terms"]))
    return rules


def match_shots(board: dict, *, rules=None) -> dict[str, list[str]]:
    """Find candidates across languages and board formats, including edited shots."""
    rules = catalog() if rules is None else rules
    found: dict[str, list[str]] = {}
    for index, shot in enumerate(board.get("shots") or board.get("scenes") or [], 1):
        if not isinstance(shot, dict):
            continue
        text = " ".join(str(shot.get(key) or "") for key in (
            "text", "action", "visual", "narration", "narration_en", "direction", "props", "why",
            "bridge", "result",
        ))
        for key, item in rules.items():
            if re.search(item.trigger, text, re.IGNORECASE):
                found.setdefault(key, []).append(str(shot.get("id", index)))
    return found

