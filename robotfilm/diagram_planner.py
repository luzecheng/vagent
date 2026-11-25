"""Semantic planning and review for Robot SVG diagrams.

The planner is deliberately deterministic and cheap.  Storyboard generation may
use an LLM, but SVG rendering must receive an explicit semantic contract before
it draws anything.  The contract records what a diagram means, which objects
carry that meaning, when they appear, and whether arrows are justified.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from vagent.run_manifest import sha256_file

PROP_ROLE_ALIASES = {
    "price_asset": ("coin", "chart", "price", "gold", "market"),
    "demand_order": ("order", "queue", "user", "cart", "package", "box", "shopping"),
    "scarcity_stock": ("stock", "inventory", "warehouse", "shelf", "box", "limited"),
    "value_output": ("factory", "product", "output", "machine", "train", "medicine", "chip", "ai"),
}


@dataclass
class DiagramIntent:
    shot_id: int
    start: float
    end: float
    narration: str
    enabled: bool
    concept: str = ""
    relation: str = ""
    objects: list[str] = field(default_factory=list)
    prop_roles: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    kind: str = "flow"
    motif: str = "generic"
    icons: list[str] = field(default_factory=list)
    arrow_policy: str = "none"
    reason: str = ""
    reveal_at: float = 0.15
    hold_until: float = 0.2
    keyword_windows: list[list[float]] = field(default_factory=list)
    focus_index: int | None = None
    layout: dict[str, Any] = field(default_factory=lambda: {
        "x": 0.56, "width": 0.34, "safe_right": 0.94, "label_max_chars": 12,
    })


@dataclass
class DiagramReview:
    ok: bool
    issues: list[dict[str, str]] = field(default_factory=list)


_PRICE = ("资产价格", "价格", "市场", "上涨", "下跌", "波动", "恐慌", "利率", "周期", "危机")
_DEMAND = ("需求", "订单", "排队", "用户", "愿意使用", "愿意付费")
_SCARCITY = ("稀缺", "有限", "供给不足")
_OUTPUT = ("生产能力", "生产", "创造价值", "价值创造", "持续创造", "产出", "增长", "提高效率", "推出新产品", "创新成长")
_QUESTION = ("为什么", "敢不敢", "能不能", "是否", "是不是", "什么时候", "问题")


def correct_motif(raw: str, src: dict[str, Any], labels: list[str], lang: str = "zh") -> str:
    """Correct a visually plausible but semantically wrong generated motif."""
    motif = str(raw or "generic")
    source = " ".join([
        str(src.get("narration_en" if lang == "en" else "narration", "")),
        str(src.get("visual", "")),
        str(src.get("quote_en" if lang == "en" else "quote", "")),
        " ".join(labels),
    ]).lower()
    # FDE is a concrete integration story. Route its generic storyboard
    # diagrams to object/relationship drawings instead of decorative waves.
    fde_cues = ("fde", "forward deployed", "前沿部署", "技术能力", "业务流程",
                "技术研发", "产品开发", "业务落地", "真实业务", "业务结果", "银行系统", "贷款审核",
                "技术越先进", "连接技术", "应用场景")
    if motif in {"generic", "cycle"} and any(cue in source for cue in fde_cues):
        if any(cue in source for cue in ("反馈", "循环", "cycle", "feedback")):
            return "fde_loop"
        if any(cue in source for cue in ("区别", "传统", "compare", "类比")):
            return "fde_compare"
        if any(cue in source for cue in ("价值", "不等于", "gap", "生产力")):
            return "fde_gap"
        return "fde_pipeline"
    if motif != "audio_to_text":
        return motif
    audio_cues = ("录音", "音频", "声音", "麦克风", "audio", "voice", "microphone", "sound")
    terminal_cues = ("终端", "命令行", "cli", "terminal", "code", "代码", "工具", "tool")
    if any(cue in source for cue in terminal_cues) and not any(cue in source for cue in audio_cues):
        return "terminal_to_tool"
    return motif


def _has(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in words)


def _subs(shot: dict[str, Any], start: float) -> list[dict[str, Any]]:
    out = []
    for sub in shot.get("subs") or []:
        text = str(sub.get("text") or sub.get("content") or "")
        if not text:
            continue
        sub_start = float(sub.get("start", start)) - start
        sub_end = float(sub.get("end", sub.get("stop", start))) - start
        out.append({"start": round(max(0.0, sub_start), 3),
                    "end": round(max(0.0, sub_end), 3), "text": text})
    return out


def _action(text: str, start: float, end: float, action: str, label: str) -> dict[str, Any]:
    return {"start": round(max(0.0, start), 3), "end": round(max(start, end), 3),
            "action": action, "label": label}


def _intent(shot: dict[str, Any], source: dict[str, Any] | None, index: int, lang: str = "zh") -> DiagramIntent:
    sid = int(shot.get("id", index + 1))
    start = float(shot.get("start", 0.0))
    end = float(shot.get("end", start + 1.0))
    narration = str(shot.get("narration") or "")
    src = source or {}
    text = " ".join((narration, str(src.get("act") or ""), str(src.get("visual") or "")))
    subs = _subs(shot, start)
    base = dict(src.get(f"diagram_{lang}") or src.get("diagram")
                or shot.get(f"diagram_{lang}") or shot.get("diagram") or {})
    labels = [str(x).strip() for x in base.get("labels", []) if str(x).strip()]
    hits = [sub for sub in subs if any(label and label in sub["text"] for label in labels)]
    if hits:
        # Keep the semantic layer aligned to the spoken subtitle window.  A
        # small visual fade is handled by the renderer; shifting the plan
        # itself earlier makes diagrams appear before the claim is spoken.
        keyword_windows = [[max(0.0, sub["start"]), min(end - start, sub["end"])] for sub in hits]
        reveal_at = max(0.15, keyword_windows[0][0])
        hold_until = max(0.2, keyword_windows[-1][1])
    else:
        keyword_windows = []
        reveal_at = max(0.15, subs[0]["start"]) if subs else 0.15
        hold_until = max(0.2, subs[-1]["end"]) if subs else max(0.2, end - start)
    motif = correct_motif(str(base.get("motif") or "generic"),
                          {**src, "narration": narration}, labels, lang)
    raw_kind = str(base.get("kind") or "flow")
    label_limit = 3
    intent = DiagramIntent(sid, start, end, narration, True, labels=labels[:label_limit],
                           kind=raw_kind, motif=motif,
                           icons=list(base.get("icons") or []),
                           focus_index=(int(base["focus_index"]) if base.get("focus_index") is not None else None),
                           reveal_at=reveal_at, hold_until=hold_until,
                           keyword_windows=keyword_windows)

    if base and (labels or base.get("kind")):
        intent.concept = labels[0] if labels else "镜头关键词"
        intent.relation = str(base.get("emphasis") or "关键词提示")
        intent.objects = list(intent.icons) or [f"{intent.labels[0] if intent.labels else '关键词'}卡片"]
        count = max(1, len(intent.labels))
        duration = end - start
        intent.actions = [_action("", duration * i / count, duration * (i + 1) / count, "reveal", label)
                          for i, label in enumerate(intent.labels)]
        intent.reason = "沿用 storyboard 的显式图解；保留语义计划以便全片复核"
        return intent

    if _has(text, _DEMAND) and (_has(text, _SCARCITY) or _has(text, _OUTPUT)):
        intent.concept = "长期价值的驱动因素"
        intent.relation = "并列因素；按旁白顺序出现，不表示需求导致稀缺性"
        intent.objects = ["订单队列", "有限库存", "可见产出"]
        intent.prop_roles = ["demand_order", "scarcity_stock", "value_output"]
        intent.labels = ["需求", "稀缺性", "持续创造"]
        intent.actions = [_action("", 0.0, 0.0, "order_queue", "需求"),
                          _action("", 0.0, 0.0, "limited_inventory", "稀缺性"),
                          _action("", 0.0, 0.0, "visible_output", "持续创造")]
        def first_after(words: tuple[str, ...], after: float) -> float | None:
            hits = [s["start"] for s in subs if any(word in s["text"] for word in words)
                    and s["start"] >= after + 0.05]
            return min(hits) if hits else None
        demand_at = next((s["start"] for s in subs if "需求" in s["text"]), 0.0)
        scarcity_at = first_after(("稀缺性", "生产能力"), demand_at)
        if scarcity_at is None:
            scarcity_at = max(demand_at + 0.35, (end - start) * 0.42)
        output_at = first_after(("持续创造", "创造或承载", "创造价值"), scarcity_at)
        if output_at is None:
            output_at = max(scarcity_at + 0.35, (end - start) * 0.68)
        starts = [demand_at, scarcity_at, output_at]
        intent.actions = [_action("", starts[0], starts[1], "order_queue", "需求"),
                          _action("", starts[1], starts[2], "limited_inventory", "稀缺性"),
                          _action("", starts[2], end - start, "visible_output", "持续创造")]
        intent.kind, intent.motif, intent.arrow_policy = "flow", "value_drivers_sequence", "none"
        intent.reason = "多个并列因素，禁止用箭头制造文案没有依据的因果关系"
        intent.layout["label_max_chars"] = 6
        return intent

    if _has(text, _OUTPUT) and not _has(text, ("短期市场", "价格变化", "恐慌下跌")):
        intent.concept, intent.relation = "持续创造或承载价值", "输入转为可见产出"
        intent.objects, intent.labels = ["输入线", "产出块"], ["持续创造"]
        intent.prop_roles = ["value_output"]
        intent.kind, intent.motif, intent.arrow_policy = "flow", "visible_output", "explicit"
        intent.actions = [_action("", 0.0, end - start, "output", "持续创造")]
        intent.reason = "把企业成长、效率和新产品落到可见产出，而不是抽象的上升箭头"
        return intent

    if _has(text, _PRICE):
        intent.concept = "短期价格受情绪与事件冲击而波动"
        intent.relation = "冲击影响价格；只显示价格线，不推断长期价值"
        intent.objects = ["带标签的波动线"]
        intent.prop_roles = ["price_asset"]
        intent.labels = ["价格波动"] + (["恐慌下跌"] if "恐慌" in text or "下跌" in text else [])
        intent.kind, intent.motif, intent.arrow_policy = "trend", "price_labeled_wave", "none"
        intent.actions = [_action("", 0.0, end - start, "wave", intent.labels[0])]
        intent.reason = "价格线本身表达波动，避免用泛化上升图标代替资产价格"
        return intent

    if _has(text, _DEMAND):
        intent.concept, intent.relation = "需求", "独立概念，不连接到下一个因素"
        intent.objects, intent.labels = ["订单卡片", "排队"], ["需求"]
        intent.prop_roles = ["demand_order"]
        intent.kind, intent.motif, intent.arrow_policy = "flow", "order_queue", "none"
        intent.actions = [_action("", 0.0, end - start, "queue", "需求")]
        return intent

    if _has(text, _SCARCITY):
        intent.concept, intent.relation = "稀缺性", "有限库存表达供给边界"
        intent.objects, intent.labels = ["库存格", "空位"], ["稀缺性"]
        intent.prop_roles = ["scarcity_stock"]
        intent.kind, intent.motif, intent.arrow_policy = "flow", "limited_inventory", "none"
        intent.actions = [_action("", 0.0, end - start, "inventory", "稀缺性")]
        return intent

    if _has(text, _OUTPUT):
        intent.concept, intent.relation = "持续创造或承载价值", "输入转为可见产出"
        intent.objects, intent.labels = ["输入线", "产出块"], ["持续创造"]
        intent.prop_roles = ["value_output"]
        intent.kind, intent.motif, intent.arrow_policy = "flow", "visible_output", "explicit"
        intent.actions = [_action("", 0.0, end - start, "output", "持续创造")]
        intent.reason = "只有从输入到产出的关系有文案依据时才使用单向箭头"
        return intent

    if _has(text, _QUESTION):
        intent.concept, intent.relation = "问题或不确定性", "连续提问"
        intent.objects, intent.labels = ["问题标记"], labels or ["问题"]
        intent.kind, intent.motif, intent.arrow_policy = "questions", "generic", "none"
        intent.actions = [_action("", 0.0, end - start, "reveal_questions", intent.labels[0])]
        return intent

    if all(word in text for word in ("尝试", "修改", "学习")):
        intent.concept, intent.relation = "反复尝试、修改、学习", "循环"
        intent.objects = ["尝试", "修改", "学习"]
        intent.labels = ["尝试", "修改", "学习"]
        intent.kind, intent.motif, intent.arrow_policy = "cycle", "generic", "none"
        duration = end - start
        intent.actions = [_action("", 0.0, duration / 3, "try", "尝试"),
                          _action("", duration / 3, 2 * duration / 3, "revise", "修改"),
                          _action("", 2 * duration / 3, duration, "learn", "学习")]
        intent.reason = "旁白明确是反复尝试、修改、学习的循环"
        return intent

    if not labels and not src.get(f"diagram_{lang}") and not src.get("diagram"):
        intent.enabled = False
        intent.reason = "旁白没有稳定的具体对象或关系，避免为了有图而生成误导图解"
        return intent
    intent.concept = labels[0] if labels else "镜头关键词"
    intent.relation = str(base.get("emphasis") or "关键词提示")
    intent.objects = list(intent.icons) or [f"{intent.labels[0] if intent.labels else '关键词'}卡片"]
    intent.actions = [_action("", 0.0, end - start, "reveal", intent.labels[0] if intent.labels else "关键词")]
    intent.reason = "沿用已有显式图解，但保留语义计划以便全片复核"
    return intent


def _segments(timeline: dict[str, Any], storyboard: dict[str, Any] | None, lang: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Accept both Robot shot timelines and the vagent sentence/scene timeline."""
    if timeline.get("shots"):
        return list(timeline["shots"]), list((storyboard or {}).get("shots", []))
    board = storyboard or {}
    scenes = list(board.get("scenes", []))
    timing = list(board.get("timing", {}).get(lang, []))
    sentences = {int(s.get("id")): s for s in timeline.get("sentences", []) if s.get("id") is not None}
    screens = timeline.get("screens", [])
    segments: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    for index, timed in enumerate(timing):
        scene = scenes[index] if index < len(scenes) else {}
        ids = [int(x) for x in scene.get("sentence_ids", [])]
        start = float(timed.get("start", min((sentences[i].get("start", 0) for i in ids), default=0)))
        end = float(timed.get("end", max((sentences[i].get("end", start + 1) for i in ids), default=start + 1)))
        narration = " ".join(str(sentences[i].get("text", "")) for i in ids if i in sentences)
        subs = [s for s in screens if float(s.get("end", s.get("stop", 0))) >= start
                and float(s.get("start", 0)) <= end]
        segments.append({"id": index + 1, "start": start, "end": end,
                         "narration": narration, "subs": subs})
        sources.append(scene)
    return segments, sources


def plan(timeline: dict[str, Any], storyboard: dict[str, Any] | None = None,
         lang: str = "zh", full_script: str = "") -> dict[str, Any]:
    """Create a JSON-safe plan from full text plus timed narration segments."""
    segments, sources = _segments(timeline, storyboard, lang)
    source_by_id = {int(s.get("id")): s for s in sources
                    if isinstance(s.get("id"), int) and not isinstance(s.get("id"), bool)}
    intents = [_intent(shot, (source_by_id.get(int(shot.get("id", i + 1)))
                        if source_by_id else (sources[i] if i < len(sources) else None)), i, lang)
               for i, shot in enumerate(segments)]
    review = review_plan(intents)
    return {"version": 1, "lang": lang, "full_script": full_script,
            "plans": [asdict(item) for item in intents],
            "review": asdict(review)}


def review_plan(items: list[DiagramIntent]) -> DiagramReview:
    issues: list[dict[str, str]] = []
    meanings: dict[str, set[str]] = {}
    for item in items:
        if not item.enabled:
            continue
        for obj in item.objects:
            meanings.setdefault(obj, set()).add(item.concept)
        layout = item.layout
        if float(layout.get("x", 0)) + float(layout.get("width", 0)) > float(layout.get("safe_right", 1)):
            issues.append({"level": "error", "code": "DGRAM003",
                           "message": f"镜头 {item.shot_id} 图解区域可能越过安全右边界"})
        max_chars = int(layout.get("label_max_chars", 12))
        for label in item.labels:
            if len(label) > max_chars:
                issues.append({"level": "warn", "code": "DGRAM004",
                               "message": f"镜头 {item.shot_id} 标签“{label}”超过 {max_chars} 字"})
        relation = item.relation
        if item.arrow_policy == "explicit" and not any(word in relation for word in ("影响", "转为", "导致", "经过", "从", "到", "因果")):
            issues.append({"level": "warn", "code": "DGRAM002",
                           "message": f"镜头 {item.shot_id} 使用箭头，但概念关系没有文案依据"})
    for obj, concepts in meanings.items():
        if len(concepts) > 1:
            issues.append({"level": "warn", "code": "DGRAM001",
                           "message": f"对象“{obj}”在全片承担多个含义：{'、'.join(sorted(concepts))}"})
    return DiagramReview(not any(i["level"] == "error" for i in issues), issues)


def write_for_episode(folder: Path, timelines: dict[str, dict[str, Any]], storyboard: dict[str, Any],
                      full_script: str = "") -> dict[str, Any]:
    """Write the reusable plan and review artifacts without rendering or TTS."""
    root = Path(folder)
    output: dict[str, Any] = {"version": 1, "languages": {}}
    review_dir = root / "robot2" / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    for lang, timeline in timelines.items():
        data = plan(timeline, storyboard, lang, full_script)
        data["inputs"] = {
            "storyboard_sha256": sha256_file(root / "storyboard.json"),
            "timeline_sha256": sha256_file(root / ("timeline_en.json" if lang == "en" else "timeline.json")),
        }
        output["languages"][lang] = data
        (review_dir / f"diagram_plan_{lang}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "diagram_plan.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    issues = [issue for data in output["languages"].values() for issue in data["review"]["issues"]]
    lines = ["# 图解规划复核", "", f"- 语言：{', '.join(output['languages'])}",
             f"- 复核结果：{'通过' if not any(i['level'] == 'error' for i in issues) else '有错误'}", ""]
    if issues:
        lines += [f"- [{i['level']}] {i['code']}：{i['message']}" for i in issues]
    else:
        lines.append("- 未发现安全边界错误、无依据箭头或跨镜头对象语义漂移。")
    (review_dir / "diagram_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def prop_role_candidates(role: str, props: list[str]) -> list[str]:
    """Return name-based candidates only; this is a suggestion, never semantic proof."""
    words = PROP_ROLE_ALIASES.get(role, (role,))
    return [prop for prop in props if any(word in prop.lower() for word in words)]


def suggest_prop_roles(plan_data: dict[str, Any], props: list[str]) -> dict[str, Any]:
    """Build an explicit reviewable PROP_ROLES suggestion from a locked plan."""
    required = sorted({role for item in plan_data.get("plans", [])
                       for role in item.get("prop_roles", []) if isinstance(role, str) and role})
    candidates = {role: prop_role_candidates(role, props) for role in required}
    mapping = {role: values[0] for role, values in candidates.items() if len(values) == 1}
    return {"required_roles": required, "candidates": candidates, "suggested_mapping": mapping,
            "unresolved": {role: values for role, values in candidates.items() if len(values) != 1}}


def write_prop_roles_suggestion(folder: Path, props: list[str] | None = None) -> Path | None:
    """Write a suggestion artifact without editing beats.py."""
    root = Path(folder)
    plan_path = root / "robot2" / "review" / "diagram_plan_zh.json"
    if not plan_path.is_file():
        plan_path = root / "diagram_plan.json"
    if not plan_path.is_file():
        return None
    try:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
        if "languages" in data:
            data = data.get("languages", {}).get("zh") or {}
        if props is None:
            from vagent.episode.beats_ast import parse
            parsed = parse(root / "robot2" / "beats.py")
            props = list(parsed.props) if isinstance(parsed.props, (list, tuple)) else []
        suggestion = suggest_prop_roles(data, list(props))
    except (OSError, json.JSONDecodeError, SyntaxError, ValueError):
        return None
    review_dir = root / "robot2" / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    out = review_dir / "PROP_ROLES.suggestion.json"
    out.write_text(json.dumps({"version": 1, **suggestion}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# PROP_ROLES 建议", "", "# 这是候选映射，不会自动修改 beats.py。请确认语义后复制。", "PROP_ROLES = {"]
    lines += [f"    {role!r}: {prop!r}," for role, prop in suggestion["suggested_mapping"].items()]
    lines += ["}", ""]
    (review_dir / "PROP_ROLES.suggestion.py").write_text("\n".join(lines), encoding="utf-8")
    return out


def renderer_plans(timeline: dict[str, Any], storyboard: dict[str, Any] | None,
                   lang: str = "zh", artifact: dict[str, Any] | None = None) -> dict[int, dict[str, Any]]:
    data = artifact or plan(timeline, storyboard, lang)
    out: dict[int, dict[str, Any]] = {}
    for item in data.get("plans", []):
        if not item.get("enabled", True):
            continue
        labels = item.get("labels") or []
        kind = item.get("kind", "flow")
        label_limit = 3
        out[int(item["shot_id"])] = {
            "kind": kind, "motif": item.get("motif", "generic"),
            "labels": labels[:label_limit], "icons": (item.get("icons") or [])[:3],
            "color": (0.96, 0.98, 1.0),
            "reveal_at": float(item.get("reveal_at", 0.15)),
            "hold_until": max(0.2, float(item.get("hold_until",
                        float(item.get("end", 1)) - float(item.get("start", 0))))),
            "keyword_windows": item.get("keyword_windows") or [],
            "phase_starts": [a["start"] for a in item.get("actions", [])],
            "concept": item.get("concept", ""), "relation": item.get("relation", ""),
            "arrow_policy": item.get("arrow_policy", "none"),
            "focus_index": item.get("focus_index"),
            "prop_roles": item.get("prop_roles", []),
        }
    return out


def _script_segments(text: str, seconds: float = 4.0) -> dict[str, Any]:
    paragraphs = [p.strip() for p in re.split(r"(?<=[。！？!?])\s*|\n\s*\n", text) if p.strip()]
    shots = []
    at = 0.0
    for index, paragraph in enumerate(paragraphs, 1):
        end = at + seconds
        shots.append({"id": index, "start": at, "end": end, "narration": paragraph,
                      "subs": [{"start": at, "end": end, "text": paragraph}]})
        at = end
    return {"duration": at, "shots": shots}


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Plan and review Robot SVG diagram semantics")
    parser.add_argument("folder", nargs="?", help="episode folder containing storyboard.json and timeline.json")
    parser.add_argument("--script", help="new script text file; creates timed paragraph segments")
    parser.add_argument("--out", help="output JSON path for standalone planning")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh")
    args = parser.parse_args(argv)
    if not args.folder and not args.script:
        parser.error("give an episode folder or --script")
    if args.script:
        path = Path(args.script)
        text = path.read_text(encoding="utf-8")
        data = plan(_script_segments(text), None, args.lang, text)
        target = Path(args.out) if args.out else path.with_suffix(".diagram_plan.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(target)
        print(json.dumps(data["review"], ensure_ascii=False))
        return 0 if data["review"]["ok"] else 1
    folder = Path(args.folder)
    board = json.loads((folder / "storyboard.json").read_text(encoding="utf-8"))
    timeline_path = folder / ("timeline_en.json" if args.lang == "en" else "timeline.json")
    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    output = write_for_episode(folder, {args.lang: timeline}, board,
                               full_script=str(board.get("script", "")))
    print(folder / "diagram_plan.json")
    return 0 if output["languages"][args.lang]["review"]["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
