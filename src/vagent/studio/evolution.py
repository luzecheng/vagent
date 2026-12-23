"""One bounded direction, screening, trial and re-screening cycle per request."""

from __future__ import annotations

import base64
from pathlib import Path
import re
import subprocess
import time

from . import catalog, creative, crew, judgment, memory, projects as pr, screening
from .cuts import _input
from ..animation.v2.cache import fingerprint, save


def _project(root, v):
    return v.project.relative_to(root).as_posix()


def proposal(root, v, board, goal):
    plan = creative.propose(board)
    plan["goal"] = judgment.brief(board, goal)
    recalls = memory.recall(root, project=_project(root, v), board=board, goal=plan["goal"])
    for item in plan["shots"]:
        item["memory"] = recalls[item["id"]]
        for previous in item["memory"][:2]:
            label = {"verified": "技术复验", "ai_preferred": "AI 审美建议", "accepted": "用户偏好"}
            item["variants"].append(
                dict(
                    name=label[previous["verdict"]],
                    reason=previous["reason"],
                    patch=previous["patch"],
                    memory_id=previous["id"],
                )
            )
    return plan


def _check_source(v, board):
    from .service import _verify_clips

    _verify_clips(v.project, board)
    if pr.source_board(v.project, board["lang"]) != v.base:
        raise ValueError("审片期间源文件发生了变化，请重新载入")


def _movie(v, board, ver, kind):
    from .service import _cut

    if kind == "animatic":
        return Path(creative.animatic(board, v.cache)["path"])
    if board == v.base and board["video"]:
        return pr.safe(v.project, board["video"])
    return Path(_cut(v, board, ver, None)["path"])


def _inspect(path, board, assets, kind, audio=None):
    evidence = screening.inspect(path, dict(board, audio=False if kind == "animatic" else audio))
    evidence["issues"].extend(judgment.checks(board, assets))
    evidence["kind"] = kind
    return evidence


def _frame(path, number, fps):
    args = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-ss",
        f"{number/fps:.9f}",
        *_input(path),
        "-map",
        "0:V:0",
        "-frames:v",
        "1",
        "-vf",
        "scale=448:320:force_original_aspect_ratio=decrease",
        "-c:v",
        "mjpeg",
        "-f",
        "image2pipe",
        "pipe:1",
    ]
    try:
        data = subprocess.run(args, capture_output=True, check=True, timeout=30).stdout
    except (subprocess.SubprocessError, OSError):
        raise ValueError("提取审片样本失败") from None
    if not data:
        raise ValueError("缺少对应画面，无法审片")
    return base64.b64encode(data).decode("ascii")


def _samples(media, selected):
    """Compare corresponding moments of the same shot even after a duration change."""
    images, labels = [], []
    for version, path, evidence in media:
        rows = pr.index(evidence)
        slots = 6 // len(media)
        picks = []
        for fraction in (0.5, 0.1, 0.9, 0.3, 0.7, 0):
            for key in selected:
                row = rows[key]
                if not row["frames"]:
                    continue
                frame = row["first"] + int(row["frames"] * fraction)
                if (key, frame) not in picks:
                    picks.append((key, frame))
                if len(picks) == slots:
                    break
            if len(picks) == slots:
                break
        for key, frame in sorted(picks, key=lambda pair: pair[1]):
            images.append(_frame(path, frame, evidence["fps"]))
            labels.append(dict(shot=key, frame=frame, version=version))
    return images, labels


def _select(board, evidence, recall, focus):
    keys = list(pr.index(board))
    priority = [focus] + [i["shot"] for i in evidence["issues"]] + [k for k, v in recall.items() if v]
    priority.extend((keys[0], keys[len(keys) // 2], keys[-1]))
    chosen = list(dict.fromkeys(k for k in priority + keys if k in recall))[:9]
    return [k for k in keys if k in chosen], [k for k in chosen if k in keys]


def _consult(role, board, goal, ordered, recall, roles, evidence, media=(), selected=()):
    rows = pr.index(board)
    if media:
        # A reviewer sees the sampled pictures and measured signals. Do not let
        # suggested blocking or an earlier opinion masquerade as observed fact.
        ordered = [key for key in ordered if key in selected]
        evidence = dict(
            evidence,
            issues=[
                i for i in evidence["issues"] if not i["code"].startswith(("direction:", "lesson:"))
            ],
        )
        rows = {k: {field: rows[k][field] for field in ("id", "frames", "hold")} for k in ordered}
    context = dict(
        title=board["title"],
        fps=board["fps"],
        goal=goal,
        tools=judgment.strategies(evidence["kind"], board),
        shots=[rows[k] for k in ordered],
        evidence=evidence,
    )
    labels = []
    if role in ("director", "editor"):
        context["memory"] = {
            k: [{n: v for n, v in x.items() if n != "reason"} for x in recall[k][:2]] for k in ordered
        }
    if role == "editor":
        context["handoff"] = dict(roles)
    if media:
        context["images"], labels = _samples(media, selected)
        context["evidence"] = dict(evidence, samples=labels)
    roles[role] = crew.consult(role, context)
    return labels


def run(root, v, ver, *, mode="auto", goal="", shot="", movie=None):
    from .local_model import vision

    with vision(mode) as engine:
        return _run(root, v, ver, mode, goal, shot, movie, engine)


def _run(root, v, ver, mode, goal, shot, movie, engine):
    board = v.get(ver)
    if shot and shot not in pr.index(board):
        raise ValueError("没有这个镜头")
    _check_source(v, board)
    goal = judgment.brief(board, goal)
    kind = (
        "cut"
        if (board["video"] or all(s["clip"] for s in board["shots"])) and not board["estimated"]
        else "animatic"
    )
    if movie is not None and kind != "cut":
        raise ValueError("无法将影片与当前分镜可靠对齐")
    if mode == "ai" and not engine:
        raise ValueError("本地视觉模型未就绪，请启动已安装的 Ollama 或配置可信适配器")
    project = _project(root, v)
    assets = catalog.collect(root)
    recall = memory.recall(root, project=project, board=board, goal=goal)
    original = Path(movie) if movie is not None else _movie(v, board, ver, kind)
    before = _inspect(original, board, assets, kind, board.get("audio"))
    ordered, priority = _select(board, before, recall, shot)
    baseline = ("original", original, before)
    roles, failures, samples = {}, [], {}
    if mode == "auto" and not engine:
        failures.append("视觉模型未就绪，本次仅执行本地检测与规则试剪。")
    if engine:
        for role in ("director", "critic", "editor"):
            try:
                samples[role] = _consult(
                    role,
                    board,
                    goal,
                    ordered,
                    recall,
                    roles,
                    before,
                    [baseline] if role == "critic" else [],
                    [shot] if shot else priority[:6],
                )
            except ValueError as error:
                if mode == "ai":
                    raise
                failures.append(f"{role} · {error}")
    proposals = judgment.options(board, before, assets, roles, recall, shot)
    vetoes = memory.vetoes(root, project=project, board=board, goal=goal)
    edit, revised = judgment.trial(v.project, board, kind, shot, proposals, vetoes)
    candidate, after = None, None
    if edit:
        candidate = _movie(v, revised, ver, kind)
        after = _inspect(candidate, revised, assets, kind, before["audio"]["present"])
    if engine:
        media = [baseline]
        if edit:
            media.append(("candidate", candidate, after))
            selected = [edit["shot"]]
            if edit["shot"] not in ordered:
                ordered = [*ordered[:8], edit["shot"]]
        else:
            selected = priority
        try:
            samples["verifier"] = _consult(
                "verifier", revised, goal, ordered, recall, roles, after or before, media, selected
            )
        except ValueError as error:
            if mode == "ai":
                raise
            failures.append(f"verifier · {error}")
    decision = judgment.decide(kind, before, after, edit, roles, samples.get("verifier", []))
    initial = roles.get("critic", {}).get("judgment")
    if initial and decision["choice"] in ("original", "candidate"):
        if not judgment.supported(initial, samples["critic"]) or (
            edit and not any(sample["shot"] == edit["shot"] for sample in samples["critic"])
        ):
            decision.update(
                choice="abstain", status="needs_review", reason="初审证据不足，暂不采纳选版结论。"
            )
    portable = bool(edit) and memory.portable(board, edit["shot"], edit["patch"]) == edit["patch"]
    cycle = dict(
        source=v.source,
        version=ver,
        time=time.time_ns(),
        goal=goal,
        kind=kind,
        portable=portable,
        mode="ai" if len(roles) == 4 else "partial" if roles else "rules",
        comparison=judgment.comparison(board, revised, edit, kind),
        roles=roles,
        limitations=failures,
        samples=samples,
        before=before,
        after=after,
        edit=edit,
        decision=decision,
        memory={k: [x["id"] for x in items] for k, items in recall.items() if items},
        original=str(original.relative_to(v.project)),
        candidate=str(candidate.relative_to(v.project)) if candidate else "",
    )
    key = fingerprint(cycle)
    with v.lock():
        _verify(v, board, cycle)
        save(pr.safe(v.folder, f"cycles/{key}.json"), cycle)
        save(pr.safe(v.folder, f"cycles/latest-{ver}.json"), dict(run=key))
    result = _public(v, cycle, key)
    if portable:
        try:
            result["learned"] = _learn(root, project, board, cycle, key)
        except (OSError, ValueError) as error:
            result["limitations"].append(f"未能保存经验 · {error}")
    return result


def _learn(root, project, board, cycle, key):
    edit = cycle["edit"]
    decision = cycle["decision"]
    args = dict(
        project=project,
        board=board,
        source=cycle["source"],
        version=cycle["version"],
        shot=edit["shot"],
        patch=edit["patch"],
        evidence=key,
        goal=cycle["goal"],
    )
    events = []
    if decision["technical"] in ("verified", "failed"):
        row = memory.learn(root, **args, verdict=decision["technical"], reason=edit["reason"][:1200])
        events.append(row["id"])
    # The independent visual comparison has its own attribution, separate from the user's.
    if (
        cycle["kind"] == "cut"
        and cycle["mode"] == "ai"
        and decision["status"] in ("recommend", "keep")
        and cycle["after"]["sha256"] != cycle["before"]["sha256"]
    ):
        verdict = "ai_preferred" if decision["choice"] == "candidate" else "ai_declined"
        row = memory.learn(root, **args, verdict=verdict, reason=decision["reason"][:1200])
        events.append(row["id"])
    return events


def _verify(v, board, cycle):
    _check_source(v, board)
    for name, evidence in (("original", "before"), ("candidate", "after")):
        if cycle[name]:
            path = pr.safe(v.project, cycle[name])
            if not path.is_file() or screening.digest(path) != cycle[evidence]["sha256"]:
                raise ValueError("审片证据已更换或缺失，请重新审片")


def _public(v, cycle, key):
    result = dict(cycle, run=key, path=str(pr.safe(v.project, cycle["candidate"] or cycle["original"])))
    result["original_path"] = str(pr.safe(v.project, cycle["original"]))
    return result


def read(v, ver, key=""):
    if not key:
        index = pr.safe(v.folder, f"cycles/latest-{ver}.json")
        if not index.exists():
            return dict(run=None)
        key = pr.read(index)["run"]
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise ValueError("审片编号无效")
    file = pr.safe(v.folder, f"cycles/{key}.json")
    if not file.is_file():
        raise ValueError("当前工程没有这次审片")
    cycle = pr.read(file)
    if fingerprint(cycle) != key or cycle["source"] != v.source or cycle["version"] != ver:
        raise ValueError("审片记录与当前版本不符")
    _verify(v, v.get(ver), cycle)
    return _public(v, cycle, key)


def apply(root, v, ver, args, *, adopt):
    cycle = read(v, ver, args["run"])
    edit = cycle.get("edit")
    if not edit or not args["run"]:
        raise ValueError("没有可用的试剪方案")
    board = v.get(ver)
    if adopt:
        if not cycle["decision"]["can_adopt"]:
            raise ValueError("复验失败的方案不能采纳")
        new = pr.validate_patch(v.project, board, edit["shot"], edit["patch"])
        return v.commit(new, ver, "试剪 · " + edit["reason"][:120])
    if edit["shot"] != args["shot"]:
        raise ValueError("反馈镜头与试剪方案不符")
    return memory.learn(
        root,
        project=_project(root, v),
        board=board,
        source=v.source,
        version=ver,
        shot=edit["shot"],
        patch=edit["patch"],
        verdict=args["verdict"],
        reason=args["reason"],
        scope=args.get("scope", "series"),
        evidence=args["run"],
    )


def frames(v, ver, key):
    """Recreate the reviewer's contact sheet from the exact digest-bound inputs."""
    import tempfile

    if not key:
        raise ValueError("请指定审片编号")
    cycle = read(v, ver, key)
    media = {"original": (Path(cycle["original_path"]), cycle["before"])}
    if cycle["edit"]:
        media["candidate"] = (Path(cycle["path"]), cycle["after"])
    labels = cycle["samples"].get("verifier") or cycle["samples"].get("critic")
    if labels:
        images = [
            _frame(media[s["version"]][0], s["frame"], media[s["version"]][1]["fps"]) for s in labels
        ]
    else:
        selected = [cycle["edit"]["shot"]] if cycle["edit"] else list(pr.index(cycle["before"]))[:6]
        images, labels = _samples([(name, *pair) for name, pair in media.items()], selected)
    if not images:
        raise ValueError("没有可供核对的画面")
    data = crew._images(images, True, dict(samples=labels))[0]
    _verify(v, v.get(ver), cycle)
    dest = pr.safe(v.folder, f"cycles/{key}.jpg")
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as temp:
        temp.write(base64.b64decode(data))
    Path(temp.name).replace(dest)
    return dict(path=str(dest), samples=labels, run=key)
