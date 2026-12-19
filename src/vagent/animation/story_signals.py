"""Offline evidence for Curly's story editors. Nothing here rates audience enjoyment."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unicodedata


_SERIES = "卷卷照相馆"
_REFERENCE = 60  # The existing full-length E02–04 cuts. A comparison, not a target score.


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _key(value):
    # Numbering a repeat or changing punctuation is weak evidence of a new outcome.
    value = unicodedata.normalize("NFKC", _text(value)).casefold()
    value = re.sub(r"第[一二三四五六七八九十百\d]+[次遍回]", "", value)
    return re.sub(r"[\W_\d]", "", value)


def _paper_portrait(shots):
    opening = " ".join(_text(s.get("text")) + _text(s.get("result")) for s in shots[:2])
    last = _text(shots[-1].get("text"))
    body = "".join(_text(s.get("text")) for s in shots)
    return bool(
        "取景" in opening
        and "卷卷" in body
        and re.search("啾啾|小鸭", body)
        and "相纸" in last
        and "桌" in last
    )


def _history(root, board):
    """Read only sibling cut records. Prefer the named reference over other finished edits."""
    cuts = {}
    if not root.parent.is_dir():
        return []
    for folder in sorted(root.parent.iterdir()):
        if folder == root or folder.is_symlink():
            continue
        if not folder.name.startswith(("Curly-", _SERIES)) and root.parent.name != "Animation-Studio":
            continue
        path = folder / "rendered.json"
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
                continue
            prior = json.loads(path.read_bytes())
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(prior, dict) or prior.get("production") == "animatic" or prior.get("preview"):
            continue
        title = _text(prior.get("title"))
        legacy = re.match(r"^卷卷照相馆\s*(\d{1,6})\s*·", title)
        if prior.get("series") != _SERIES and not (legacy and "series" not in prior):
            continue
        episode = prior.get("episode", int(legacy[1]) if legacy else None)
        shots = prior.get("shots")
        if type(episode) is not int or not 0 < episode < board["episode"]:
            continue
        if (
            not isinstance(shots, list)
            or not shots
            or not all(isinstance(s, dict) and _text(s.get("text")) for s in shots)
        ):
            continue
        if episode not in cuts or folder.name == board.get("reference"):
            cuts[episode] = dict(prior, episode=episode)
    return [cuts[n] for n in sorted(cuts, reverse=True)[:5]]


def _summary(prior):
    shots = prior["shots"]
    turn = next(
        (s for s in reversed(shots) if s.get("beat") in ("escalation", "choice")), shots[len(shots) // 2]
    )
    return dict(
        episode=prior["episode"],
        title=_text(prior.get("title"))[:60],
        premise=(_text(prior.get("premise")) or shots[0]["text"])[:100],
        turn=turn["text"][:72],
        ending=(_text(shots[-1].get("result")) or shots[-1]["text"])[:60],
    )


def signals(root: Path, board: dict) -> dict:
    """Diagnose a structurally valid shot board. Refer only to its own shot ids in risks."""
    if board.get("series") != _SERIES:
        return dict(history=[], risks=[], facts={})
    shots, duration = board["shots"], board["duration"]
    previous = _history(root, board)
    history = [_summary(old) for old in previous]
    risks = []

    def warn(code, reason, action, rows=()):
        risks.append(dict(code=code, reason=reason, action=action, shots=[s["id"] for s in rows]))

    if board.get("edition") != "short" and duration < _REFERENCE:
        warn(
            "short_episode",
            f"正片计划 {duration:g} 秒，低于第 2 至 4 集的 {_REFERENCE} 秒。",
            "核对是否把短篇当作正片。先补足困境、改变做法和意外后果，避免拉慢动作凑时长。",
        )

    ends = [s["start"] for s in shots[1:]] + [duration]
    seen, repeats, stalls, turns = {}, [], [], []
    new_turn = False
    repeated_seconds = 0
    for shot, end in zip(shots, ends):
        key = _key(shot["result"])
        span = end - shot["start"]
        if shot["beat"] in ("escalation", "choice"):
            turns.append(shot)
            if key and key not in seen and key != _key(shot["text"]):
                new_turn = True
        if key in seen:
            repeats.append(shot)
            repeated_seconds += span
        else:
            seen[key] = shot
        if span >= max(10, 0.2 * duration):
            stalls.append(shot)
    if repeats:
        first = seen[_key(repeats[0]["result"])]
        warn(
            "repeated_result",
            f"去掉标点和编号后，{len(repeats)} 镜重复先前的结果，如「{first['result'][:36]}」。",
            "保留有意的呼应，写清第二次尝试改变了谁的处境、信息或选择。",
            [first, *repeats[:5]],
        )
    if stalls or repeated_seconds >= 0.25 * duration:
        reason = (
            f"{stalls[0]['id']} 单镜占用至少 10 秒且不低于全片五分之一。"
            if stalls
            else f"与前文结果重复的镜头占用 {repeated_seconds:g} 秒。"
        )
        warn(
            "padding",
            reason,
            "复核长镜内的连续变化，删除只为延长时长的停顿或重复。",
            (stalls or repeats)[:5],
        )

    if turns and not new_turn:
        warn(
            "weak_turn",
            "升级或选择段的每个结果都复述动作、重复此前结果或缺少内容。",
            "让角色换一种做法，并展示它引出的新麻烦、代价或关系变化。",
            turns[:5],
        )

    portrait = _paper_portrait(shots)
    matches = [item["episode"] for item, old in zip(history, previous) if _paper_portrait(old["shots"])]
    if portrait and len(matches) >= 2:
        warn(
            "repeated_pattern",
            f"与第 {'、'.join(map(str, matches))} 集同为取景开场、卷卷和小鸭登场、相纸落桌收尾。",
            "比较中段的意外和角色选择。试写拿掉相纸后的结尾，看本集仍有哪些独特后果。",
            [shots[0], shots[-1]],
        )

    premise = _key(board.get("premise"))
    outcomes = set(seen) - {""}
    actions = {_key(s["text"]) for s in shots} - {""}
    for item, prior in zip(history, previous):
        shared = outcomes & {_key(s.get("result")) for s in prior["shots"]}
        copied = actions & {_key(s["text"]) for s in prior["shots"]}
        if premise and premise == _key(prior.get("premise")):
            reason = "一句话梗概相同"
        elif len(shared) >= max(2, len(outcomes) * 0.6):
            reason = f"重合 {len(shared)}/{len(outcomes)} 种结果"
        elif len(copied) >= max(2, len(actions) * 0.6):
            reason = f"重合 {len(copied)}/{len(actions)} 种动作描述"
        else:
            continue
        warn(
            "reused_story",
            f"与第 {item['episode']} 集{reason}。",
            "对照原故事，为主角换一个难题或改变解决办法及其代价。",
            [s for s in shots if _key(s["result"]) in shared or _key(s["text"]) in copied][:5],
        )
        break
    facts = dict(
        duration=duration,
        reference_seconds=_REFERENCE,
        distinct_results=len(outcomes),
        repeated_seconds=round(repeated_seconds, 3),
        paper_portrait=portrait,
    )
    return dict(history=history, risks=risks, facts=facts)
