"""Judge a comparison against the brief. Technical success never supplies taste scores."""

from __future__ import annotations

from collections import Counter
from math import ceil, floor
import re

from . import catalog, creative, projects as pr


def brief(board, goal=""):
    if len(goal) > 1000:
        raise ValueError("创作目标最多 1000 字")
    if goal.strip():
        return goal.strip()
    if board.get("premise", "").strip():
        return board["premise"].strip()[:1000]
    if board["video"].startswith("robot2"):
        return "让观众能复述核心观点。图解、手势和口播要对应，字幕清楚，保留理解时间。"
    if "卷卷" in board["title"] or board["series"].casefold() == "curly":
        return "无声也能看清动作的原因、接触点、意外后果与反应，保住喜剧节奏。"
    return "让观众看懂人物意图、动作和后果。主体清楚，构图服务叙事，节奏留出理解时间。"


def strategies(kind, board):
    if kind == "animatic":
        return ["动态分镜试演时长和走位，不能验证最终表演", "重写或重新调度，解决动机和因果缺口"]
    options = [
        "保留原剪辑，避免无收益的变速与裁切",
        "本地剪辑调整取景或节奏，不能补拍缺失动作",
        "返回原工程重排表演或补镜，适合关键动作缺失，需独立制作",
    ]
    if board["video"] and any(s["clip"] for s in board["shots"]):
        options.append("撤回损坏的替换镜头，恢复底片和原声")
    return options


def comparison(board, revised, edit, kind):
    """Explain the measurable cost of a design choice independently of model ratings."""
    if not edit:
        return dict(method="保留当前版本", facts=[], alternatives=strategies(kind, board))
    key = edit["shot"]
    row, new = pr.index(board)[key], pr.index(revised)[key]
    facts = []
    if row["zoom"] != new["zoom"]:
        # Linear magnification versus retained source area before pixel rounding.
        retained = [100 / s["zoom"] ** 2 for s in (row, new)]
        facts.append(
            f"放大倍率 {row['zoom']:.2f} → {new['zoom']:.2f}，"
            f"理论取景面积约占底片的 {retained[0]:.1f}% → {retained[1]:.1f}%。"
        )
    if any(row[k] != new[k] for k in ("pan_x", "pan_y")):
        facts.append("取景中心有偏移，请对照画面边缘、视线和动作落点。")
    if row["frames"] != new["frames"] or row["hold"] != new["hold"]:
        facts.append(
            f"镜头总长 {row['frames']} → {new['frames']} 帧，末尾定格 {row['hold']} → {new['hold']} 帧。"
        )
        if kind == "cut":
            facts.append("核对变速后的动作、语气和字幕同步。定格段不沿用原声。")
    if row["clip"] != new["clip"]:
        facts.append("底片替代了外接片段，请复核原表演是否仍满足本次目标。")
    return dict(method=edit["tool"], facts=facts, alternatives=strategies(kind, board))


def checks(board, assets):
    plan = creative.propose(board)
    warnings = [
        dict(shot=s["id"], code="direction:" + msg, level="note", message=msg)
        for s in plan["shots"]
        for msg in s["checks"]
    ]
    warnings.extend(
        dict(shot=c["id"], code="lesson:" + c["asset_id"], level="warning", message=c["message"])
        for c in catalog.checks(board, assets)
        if c["level"] == "warning"
    )
    return warnings


def options(board, evidence, assets, roles, memory, focus):
    """One change per trial, so that the later verdict is attributable."""
    shots = pr.index(board)
    rules = {a["id"]: a["rule"] for a in assets if a.get("rule")}
    for issue in evidence["issues"]:
        key, code = issue["shot"], issue["code"]
        if key not in shots or (focus and focus != key):
            continue
        row = shots[key]
        patch = {}
        if code == "black_frame" and row["clip"] and board["video"]:
            patch = dict(clip="", clip_audio=False)
        elif code.startswith("lesson:"):
            rule = rules.get(code.partition(":")[2], {})
            field = rule.get("field")
            if field in ("hold", "frames", "zoom", "pan_x", "pan_y"):
                value = row[field]
                if value < rule.get("min", value):
                    patch[field] = ceil(rule["min"]) if field in ("hold", "frames") else rule["min"]
                elif value > rule.get("max", value):
                    patch[field] = floor(rule["max"]) if field in ("hold", "frames") else rule["max"]
        elif code.startswith("direction:动作不足"):
            patch = dict(frames=ceil(board["fps"] * 0.35) + row["hold"])
        if patch:
            yield dict(shot=key, patch=patch, reason=issue["message"], origin="check", target=code)
    for name in ("editor", "director"):
        for proposal in roles.get(name, {}).get("patches", []):
            yield dict(proposal, origin=name)
    for key, rows in memory.items():
        for row in rows:
            if not row["technical"]:
                yield dict(
                    shot=key,
                    patch=row["patch"],
                    reason=row["reason"],
                    origin="memory",
                    memory_id=row["id"],
                )
    # A competing framing gives the independent reviewer a real alternative, even if
    # the editor requested no changes. Do not spend a render on this in rules mode.
    if roles.get("critic") and roles.get("editor"):
        for item in creative.propose(board)["shots"]:
            if item["id"] == focus or (
                not focus and item["cue"] in ("reaction", "impact", "contact", "jump")
            ):
                choice = item["variants"][1]
                yield dict(
                    shot=item["id"], patch=choice["patch"], reason=choice["reason"], origin="alternative"
                )


def trial(project, board, kind, focus, proposals, vetoes):
    for proposal in proposals:
        key = proposal["shot"]
        if focus and key != focus:
            continue
        row = pr.index(board)[key]
        fields = {"frames", "hold", "zoom", "pan_x", "pan_y"}
        if proposal.get("target") == "black_frame":
            fields.update(("clip", "clip_audio"))
        patch = {k: v for k, v in proposal["patch"].items() if k in fields and v != row.get(k)}
        if not patch or (set(patch) <= {"pan_x", "pan_y"} and row["zoom"] == 1):
            continue
        if any(
            all(patch.get(k, row.get(k)) == v for k, v in blocked.items())
            for blocked in vetoes.get(key, [])
            if patch.keys() & blocked.keys()
        ):
            continue
        if abs(patch.get("frames", row["frames"]) - row["frames"]) > board["fps"]:
            continue
        try:
            revised = pr.validate_patch(project, board, key, patch)
        except ValueError:
            continue
        return (
            dict(proposal, patch=patch, tool="动态分镜" if kind == "animatic" else "本地剪辑"),
            revised,
        )
    return None, board


def _issues(evidence):
    issues = Counter()
    for x in evidence["issues"]:
        key = x["shot"], x["code"], x["level"]
        issues[key] += 1
        if x["code"] in ("black_frame", "frozen_frames"):
            issues[(*key, "frames")] += x.get("stop", 0) - x.get("first", 0)
    return issues


def supported(opinion, samples):
    """Discard circular rationales and references outside the frame evidence."""
    reason, cost = opinion["reason"].strip(), opinion["tradeoff"].strip()
    frames = {s["frame"] for s in samples}
    for text in (reason, cost):
        if re.search(r"(.{12,}).*?\1", text):
            return False
        for a, b in re.findall(r"(?:第\s*)?(\d+)\s*帧|\bframe\s*#?(\d+)", text, re.I):
            if int(a or b) not in frames:
                return False
    return reason != cost


def decide(kind, before, after, edit, roles, samples):
    """Fail closed on regressions, missing evidence, or conflicting recommendations."""
    result = dict(
        choice="abstain",
        status="needs_review",
        reason="证据不足，暂不判断审美优劣。",
        technical="unchanged",
        can_adopt=False,
        release=False,
    )
    current = after or before
    if edit:
        target = edit.get("target")
        fixed = target and not any(
            i["code"] == target and i["shot"] == edit["shot"] for i in after["issues"]
        )
        worse = _issues(after) - _issues(before)
        if (
            worse
            or (target and not fixed)
            or (before["audio"]["present"] and not after["audio"]["present"])
        ):
            return dict(
                result,
                status="revise",
                choice="revise",
                technical="failed",
                reason="试剪引入新问题或未解决目标问题，保留原版。",
            )
        result.update(technical="verified" if fixed else "stable", can_adopt=True)
        if fixed:
            result["reason"] = "复验确认目标问题已消除，仍需判断这次调整对叙事和表演的影响。"
    if any(i["level"] == "error" for i in current["issues"]):
        return dict(
            result,
            status="revise",
            choice="revise",
            can_adopt=False,
            reason="存在未解决的解码、音画或时间轴错误。",
        )
    critic = roles.get("critic", {}).get("judgment")
    judge = roles.get("verifier", {}).get("judgment")
    if not judge or not critic or not samples:
        return result
    choice = judge["choice"]
    if choice == "abstain":
        return dict(result, reason=judge["reason"])
    if not supported(judge, samples):
        return dict(result, reason="复审理由重复或引用了样本以外的帧，无法据此选版。")
    if choice == "revise":
        return dict(result, status="revise", choice=choice, reason=judge["reason"])
    if edit:
        pairs = {s["version"] for s in samples if s["shot"] == edit["shot"]}
        if pairs != {"original", "candidate"}:
            return result
    elif choice != "original":
        return result
    scores = judge["scores"]
    if min(scores.values()) < 3 or scores["goal"] < 4:
        return dict(
            result,
            status="revise",
            choice="revise",
            reason="目标契合度或单项质量不足。" + judge["reason"],
        )
    if critic["choice"] == "abstain":
        return dict(result, reason="初审无法给出可靠判断，需补充画面或上下文。")
    selected = before if choice == "original" else current
    if any(i["level"] in ("error", "warning") for i in selected["issues"]):
        return dict(result, reason="仍有技术或制作提醒待核实。" + judge["reason"])
    if choice == "candidate" and scores["goal"] < critic["scores"]["goal"]:
        return dict(result, reason="候选在核心创作目标上的评分下降，保留两版供复核。")
    if choice == "original" and critic["choice"] == "revise":
        return dict(result, reason="两轮审片意见不一致，保留争议。" + judge["reason"])
    if choice == "original" and edit:
        return dict(result, status="keep", choice=choice, reason=judge["reason"])
    status = "plan_only" if kind == "animatic" else "recommend"
    return dict(result, status=status, choice=choice, reason=judge["reason"])
