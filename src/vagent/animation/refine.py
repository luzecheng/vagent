"""Budgeted shot rehearsal. Only verified camera deltas can reach a series preview."""

from __future__ import annotations

from bisect import bisect_right
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import uuid4

from ..delivery import _inside
from ..qa.motion import digest, fingerprint
from ..studio import crew, local_model, visual_memory, visual_team
from . import proofs, series
from .cinema_v3.workflow import _lock
from .v2.cache import save

ACTIVE = "build/series/visual-adjustments.json"
ROOT = "build/visual"
DEFAULT_GOAL = "让人物意图、动作起落和道具接触清晰可见，保留角色造型、空间与光线风格。"


class Budget:
    def __init__(self, seconds):
        if type(seconds) is not int or not 1 <= seconds <= 10800:
            raise ValueError("试拍时间预算为 1 至 10800 秒")
        self.started = time.monotonic()
        self.deadline = self.started + seconds
        self.seconds = seconds
        self.costs = []
        self.checkpoint = None

    def left(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("试拍预算已用完")
        return left

    def call(self, phase, fn, *args, **kwargs):
        self.left()
        if self.checkpoint:
            self.checkpoint(phase)
        start = time.monotonic()
        try:
            result = fn(*args, **kwargs)
            self.left()
            return result
        finally:
            self.costs.append(dict(phase=phase, seconds=round(time.monotonic() - start, 3)))


def library(project):
    return project.parent.parent if project.parent.name == "Animation-Studio" else project.parent


@contextmanager
def production_slot(project):
    """Serialize series rendering and visual reviews across episodes in one library."""
    fd = os.open(library(project.resolve()), os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("同一作品库正在试拍或渲染其他分集，请稍后再试") from exc
        yield
    finally:
        os.close(fd)


def _validate_project(project):
    project = Path(project).absolute()
    if project.is_symlink() or not project.is_dir():
        raise ValueError("需要实际分集工程目录")
    project = project.resolve()
    for path in (
        "animation.json",
        "cinema.json",
        "continuity.json",
        "rendered.json",
        "scene.blend",
        "build/.cinema.lock",
        ROOT,
        ACTIVE,
    ):
        _inside(project, path)
    return project


def adjustments(project, board, source):
    """Read only this exact scene's active, shot-local overrides."""
    path = _inside(project, ACTIVE)
    if not path.exists():
        return {}
    data = series.read(path)
    if data.get("source") != source:
        return {}
    patches = data.get("patches")
    if not isinstance(patches, dict) or patches.keys() - proofs.windows(board).keys():
        raise ValueError("本集镜头修正记录无效")
    if data.get("digest") != fingerprint([source, patches]):
        raise ValueError("镜头修正记录已改变，请重新试拍或清除")
    return {k: proofs.normalize(v) for k, v in patches.items()}


def _activate(project, source, patches, *, manual):
    save(
        _inside(project, ACTIVE),
        dict(source=source, patches=patches, digest=fingerprint([source, patches])),
    )
    if manual:
        # An explicit activation or rollback must survive the next automatic preview.
        save(
            _inside(project, ROOT + "/automatic.json"),
            dict(version=fingerprint([source, patches]), mode="manual", status="locked"),
        )


def clear(project, shot=""):
    from .series_render import _source

    project = _validate_project(project)
    with _lock(project):
        board = series.cinema_edit(project, series.read(project / "animation.json"))
        source = _source(project, board)
        patches = {}
        if shot:
            patches = adjustments(project, board, source)
            if shot not in patches:
                raise ValueError("此镜没有已启用的调整")
            del patches[shot]
        _activate(project, source, patches, manual=True)
        return dict(status="reset", patches=patches)


def _alternative(best, reviews, samples, trial, tried):
    options = []
    if trial:
        options.append(("director", trial))
    camera = reviews.get("camera", {})
    if camera.get("verdict") == "revise" and camera.get("patch"):
        options.append(("camera", camera["patch"]))
    # A visual hypothesis for comparison, never a passing opinion.
    if camera.get("verdict") != "keep":
        stats = [row["stats"] for row in samples]
        if min(s["luma"] for s in stats) < 55:
            options.append(("shadows", {"exposure": 0.25}))
        if max(s["luma"] for s in stats) > 200:
            options.append(("highlights", {"exposure": -0.25}))
        options.append(("headroom", {"lens": 0.96}))
    for origin, patch in options:
        candidate = proofs.combine(best, patch)
        if candidate != best and fingerprint(candidate) not in tried:
            return origin, candidate
    return None


def _capture(budget, folder, project, job, report, patch, origin, against=""):
    name = f'take-{len(report["takes"]):02d}'
    rows = None
    if report["resume"]:
        previous = _inside(project, f'{ROOT}/{report["resume"]}/report.json')
        saved = series.read(previous)
        if saved.get("run") != report["resume"] or not isinstance(saved.get("takes"), list):
            raise ValueError("找不到匹配的试拍记录")
        proofs.verify(previous.parent, saved)
        rows = budget.call("recover", proofs.recover, previous.parent, saved, report, patch, folder / name)
    recovered = rows is not None
    if not recovered:
        rows = budget.call(
            "render",
            proofs.render,
            project,
            folder / name,
            job,
            report["shot"],
            report["frames"],
            report["width"],
            patch,
            budget.left,
        )
    if [(r["shot"], r["frame"]) for r in rows] != [(report["shot"], n) for n in report["frames"]]:
        raise ValueError("试拍未覆盖指定的镜头和时刻")
    item = dict(
        name=name,
        patch=patch,
        origin=origin,
        against=against,
        reviews=[],
        recovered=recovered,
        samples=proofs.describe(rows, report["width"]),
        decision="未决" if against else "起始版本",
    )
    report["takes"].append(item)
    budget.checkpoint("review")
    return item, rows


def _read_team(budget, take, rows, goal, notes):
    opinions = {v["role"]: v for v in take["reviews"] if v["role"] != "verifier"}
    for role, layer in (("geometry", "wire"), ("performance", "clay"), ("camera", "final")):
        if role in opinions:
            continue
        opinion = budget.call(
            role, visual_team.inspect, role, samples=rows, goal=goal, memory=notes, focus=layer
        )
        take["reviews"].append(opinion)
        opinions[role] = opinion
    return opinions


def _judge(budget, old, new, take, goal, roles):
    changes = proofs.compare(old, new)
    take["differences"] = changes
    if any(d["veto"] for d in changes):
        return "rejected", "画面退化，保留上一版"
    if max(d["mean_delta"] for d in changes) < 0.1:
        return "unchanged", "未检测到实质画面变化"
    for reverse in (False, True):
        opinion = budget.call(
            "verifier",
            visual_team.inspect,
            "verifier",
            samples=new,
            baseline=old,
            goal=goal,
            memory=[],
            reverse=reverse,
            focus="final",
        )
        take["reviews"].append(dict(opinion, reverse=reverse))
    votes = [r["verdict"] for r in take["reviews"] if r["role"] == "verifier"]
    if votes == ["baseline", "baseline"]:
        return "rejected", "两次盲审都选择原版"
    if votes != ["candidate", "candidate"]:
        return "unresolved", "交换位置后没有一致选择试改版"
    if (
        any(roles[k]["verdict"] != "keep" for k in ("performance", "geometry"))
        or roles["camera"]["verdict"] == "uncertain"
    ):
        return "unresolved", "构图、几何或表演仍有疑问，交由导演复核"
    # Compare the preferred take to the production goal without showing the old votes.
    for role, layer in (("geometry", "wire"), ("performance", "clay")):
        check = budget.call(role, visual_team.inspect, role, samples=new, goal=goal, memory=[], focus=layer)
        take["reviews"].append(check)
        if check["verdict"] != "keep":
            return "unresolved", "试改后的形体、表演和接触仍需复核"
    return "improved", "两次盲审均选试改版，表演复核通过"


@contextmanager
def _review_session(project, budget):
    """Keep a temporary model process alive only during review, never during a render."""
    budget.left()
    proofs.require_space(project, 1024**3)
    with local_model.vision("auto") as available:
        budget.left()
        yield available


def _cycle(project, folder, job, report, budget, notes, trial):
    goal = report["goal"]
    best, baseline = _capture(budget, folder, project, job, report, report["initial"], "original")
    tried = {fingerprint(best["patch"])}
    report["best"] = best["name"]
    if report["mode"] == "auto":
        with _review_session(project, budget) as enabled:
            report["ai"] = enabled
            if enabled:
                opinions = _read_team(budget, best, baseline, goal, notes)
    if not report["ai"]:
        if trial:
            proposal = proofs.combine(best["patch"], trial)
            item, rows = _capture(budget, folder, project, job, report, proposal, "director", best["name"])
            item.update(differences=proofs.compare(baseline, rows), decision="供导演对照，未做 AI 评审")
        report.update(
            status="proof" if report["mode"] == "proof" else "needs_review",
            stop="仅三层试拍" if report["mode"] == "proof" else "本地视觉模型不可用，保留原版",
        )
        return
    misses = 0
    for turn in range(report["rounds"]):
        if turn and budget.left() < sum(c["seconds"] for c in budget.costs if c["phase"] == "render") / (
            turn + 1
        ):
            report["stop"] = "剩余预算不足以再试拍一版"
            break
        choice = _alternative(best["patch"], opinions, best["samples"], trial if not turn else None, tried)
        if not choice:
            if all(d["verdict"] == "keep" for d in opinions.values()):
                report["status"] = "improved" if report["best"] != "take-00" else "keep"
                report["stop"] = "三位审片角色均建议保留"
            else:
                report["stop"] = "缺少新的安全调整，保留已有画面并复核"
            break
        origin, patch = choice
        tried.add(fingerprint(patch))
        take, rows = _capture(budget, folder, project, job, report, patch, origin, best["name"])
        with _review_session(project, budget) as enabled:
            if not enabled:
                report.update(status="needs_review", stop="视觉模型中途不可用，未采纳试改")
                return
            result, reason = _judge(budget, baseline, rows, take, goal, opinions)
            take.update(outcome=result, decision=reason)
            if result == "improved" and turn + 1 < report["rounds"]:
                opinions = _read_team(budget, take, rows, goal, notes)
                if opinions["camera"]["verdict"] == "uncertain":
                    report.update(status="needs_review", stop="摄影复查仍有疑问，未采纳试改")
                    return
        if result == "improved":
            best, baseline = take, rows
            report.update(best=take["name"], status="improved")
            misses = 0
        else:
            misses += 1
        if misses >= 2 or result == "unchanged":
            report["stop"] = "未取得进一步改善，停止试拍"
            break
    else:
        report["stop"] = "达到返修轮数上限"


def _learn(root, project, board, context, report):
    # Each saved observation links to the exact pixels. A tie is not a preference.
    for take in report["takes"]:
        for vote in take["reviews"]:
            role = vote["role"]
            if vote.get("invalid") or vote["verdict"] in ("uncertain", "tie") or vote.get("reverse"):
                continue
            if role == "verifier":
                outcome = take.get("outcome")
                if outcome not in ("rejected", "improved"):
                    continue
                category = "style" if outcome == "improved" else "failure"
            else:
                # Positive descriptions from an unresolved review can contain
                # imagined contacts. Keep them in the report, out of future briefs.
                if vote["verdict"] == "keep" and (
                    report["status"] == "needs_review" or take["name"] != report["best"]
                ):
                    continue
                category = "performance" if role == "performance" else "style"
                outcome = "unresolved"
            previous = next((t["samples"] for t in report["takes"] if t["name"] == take["against"]), [])
            evidence = fingerprint([report["source"], take["samples"], previous, vote["layer"]])
            try:
                row = visual_memory.remember(
                    root,
                    series=board["series"],
                    project=project,
                    shot=report["shot"],
                    category=category,
                    outcome=outcome,
                    finding=vote["finding"],
                    reason=vote["reason"],
                    evidence=evidence,
                    frame=vote["frame"],
                    patch=take["patch"],
                    source=role,
                    context=context,
                )
                report["learned"].append(row["id"])
            except (OSError, ValueError):
                report["warnings"].append("视觉记忆未写入，当前评审仍保留")
                return


def run(
    project,
    *,
    shot="",
    frames=None,
    goal="",
    mode="auto",
    rounds=2,
    seconds=180,
    width=640,
    trial=None,
    activate=False,
    resume="",
):
    project = _validate_project(project)
    with _lock(project), production_slot(project):
        board = series.cinema_edit(project, series.read(project / "animation.json"))
        return _run(
            project,
            board,
            shot=shot,
            frames=frames,
            goal=goal,
            mode=mode,
            rounds=rounds,
            seconds=seconds,
            width=width,
            trial=trial,
            activate=activate,
            manual=True,
            resume=resume,
        )


def _run(
    project,
    board,
    *,
    shot="",
    frames=None,
    goal="",
    mode="auto",
    rounds=2,
    seconds=180,
    width=640,
    trial=None,
    activate=False,
    manual=False,
    resume="",
):
    from .series_render import _source

    budget = Budget(seconds)
    if mode not in ("auto", "proof") or type(rounds) is not int or not 1 <= rounds <= 5:
        raise ValueError("返修模式为 auto 或 proof，轮数为 1 至 5")
    if width not in (320, 480, 640, 960, 1280) or not isinstance(goal, str) or len(goal) > 600:
        raise ValueError("试拍宽度或目标无效")
    if mode == "proof" and activate:
        raise ValueError("单纯试拍不能自动采纳")
    if not isinstance(resume, str) or (resume and not re.fullmatch("[0-9a-f]{32}", resume)):
        raise ValueError("恢复试拍需要原报告的 32 位运行编号")
    trial = proofs.normalize({} if trial is None else trial)
    job = series.plan(board)
    shot, wanted = proofs.select(board, shot, frames)
    samples = job["samples"]
    actual = sorted({samples[bisect_right(samples, n) - 1] for n in wanted})
    context = next(row for row in board["shots"] if row["id"] == shot)
    source = _source(project, board)
    patches = adjustments(project, board, source)
    root = library(project)
    relative = project.relative_to(root).as_posix()
    folder = _inside(project, f"{ROOT}/{uuid4().hex}")
    report = dict(
        schema=1,
        run=folder.name,
        resume=resume,
        source=source,
        series=board["series"],
        title=board["title"],
        shot=shot,
        fps=board["fps"],
        frames=actual,
        requested=wanted,
        goal=goal.strip() or DEFAULT_GOAL,
        initial=patches.get(shot, {}),
        width=width,
        seconds=seconds,
        rounds=rounds,
        mode=mode,
        status="needs_review",
        best="",
        stop="",
        takes=[],
        learned=[],
        recall=[],
        warnings=[],
        activated=False,
        phases=budget.costs,
        ai=False,
    )
    folder.mkdir(parents=True)

    def checkpoint(phase):
        # Atomic snapshots retain the last complete proofs and votes after a hard stop.
        save(
            folder / "report.json",
            dict(
                report, status="running", pending=phase, elapsed=round(time.monotonic() - budget.started, 3)
            ),
        )

    budget.checkpoint = checkpoint
    notes = []
    if mode != "proof":
        try:
            for row in visual_memory.recall(
                root, series=board["series"], project=relative, shot=shot, context=context
            ):
                report["recall"].append(row["id"])
                notes.append(
                    f'{row["category"]} / {row["outcome"]} · {row["finding"]} {row["reason"]}'[:160]
                )
        except (OSError, ValueError):
            report["warnings"].append("视觉记忆不可读，暂时不引用历史")
    try:
        with crew.until(budget.deadline):
            _cycle(project, folder, job, report, budget, notes, trial)
        budget.left()
    except proofs.LowSpace as e:
        report.update(stop=str(e), status="needs_review", low_space=True)
    except (subprocess.TimeoutExpired, TimeoutError):
        report.update(stop="时间预算已用完", status="needs_review")
    except (ValueError, RuntimeError, OSError) as e:
        report.update(
            stop=(
                "时间预算已用完"
                if time.monotonic() >= budget.deadline
                else f"试拍或审片未完成（{type(e).__name__}）"
            ),
            status="needs_review",
        )
        if isinstance(e, ValueError):
            report["warnings"].append(str(e)[:160])
    if source != _source(project, board) or patches != adjustments(project, board, source):
        raise ValueError("返修期间场景或已采纳的镜头发生改变，拒绝写回")
    proofs.verify(folder, report)
    if report["ai"]:
        _learn(root, relative, board, context, report)
    report["elapsed"] = round(time.monotonic() - budget.started, 3)
    report["warnings"] = list(dict.fromkeys(report["warnings"]))
    report["gallery"] = str(folder / "index.html")
    proofs.gallery(folder, report)
    save(folder / "report.json", report)
    if activate and report["status"] == "improved" and report["best"]:
        chosen = next(t for t in report["takes"] if t["name"] == report["best"])
        if chosen.get("outcome") != "improved":
            raise ValueError("试改缺少复核证据")
        patches[shot] = proofs.normalize(chosen["patch"])
        _activate(project, source, patches, manual=manual)
        report["activated"] = True
        save(folder / "report.json", report)
    return report


def _reusable(project, prior, version, mode):
    if prior.get("version") != version:
        return False
    if prior.get("mode") == "manual" and prior.get("status") == "locked":
        return True
    run = prior.get("run")
    if (
        prior.get("mode") != mode
        or prior.get("status") not in ("improved", "keep", "proof")
        or not isinstance(run, str)
        or not re.fullmatch("[0-9a-f]{32}", run)
    ):
        return False
    try:
        path = _inside(project, f"{ROOT}/{run}/report.json")
        if not path.is_file() or digest(path) != prior.get("digest"):
            return False
        report = series.read(path)
        if report.get("run") != run or report.get("status") != prior["status"] or not report.get("takes"):
            return False
        proofs.verify(path.parent, report)
        return True
    except (ValueError, OSError, KeyError, TypeError):
        return False


def automatic(project, board):
    """Inside the production lock, rehearse one critical shot before a full preview."""
    from .series_render import _version

    mode = os.environ.get("VAGENT_EVOLUTION", "auto").lower().strip()
    if mode == "off":
        return
    project = _validate_project(project)
    mode = "auto" if mode == "auto" else "proof"
    marker = _inside(project, ROOT + "/automatic.json")
    current = _version(project, board)
    if marker.exists():
        prior = series.read(marker)
        if _reusable(project, prior, current, mode):
            print(f'[同帧试拍] 沿用 {prior.get("run","")} · {prior.get("status","")}', file=sys.stderr)
            return
    report = _run(project, board, mode=mode, activate=mode == "auto")
    print(
        f'[同帧试拍] {report["shot"]} · {report["status"]} · {report["stop"]} · {report["gallery"]}',
        file=sys.stderr,
    )
    if report.get("low_space"):
        raise proofs.LowSpace(report["stop"])
    if report["takes"] and report["status"] in ("improved", "keep", "proof"):
        path = _inside(project, f'{ROOT}/{report["run"]}/report.json')
        save(
            marker,
            dict(
                version=_version(project, board),
                mode=mode,
                run=report["run"],
                status=report["status"],
                digest=digest(path),
            ),
        )


def register(actions):
    parser = actions.add_parser("refine", help="同帧三层试拍、AI 审片与局部返修")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--shot", default="", help="镜头 ID，默认选择收尾前最后一次升级或决定")
    parser.add_argument("--frames", type=int, nargs="+", help="同一镜头内 1 至 6 个零基帧号")
    parser.add_argument(
        "--mode", choices=("auto", "proof"), default="auto", help="proof 仅渲染，不调用模型"
    )
    parser.add_argument("--goal", default="", help="描述观众需要看清的内容")
    parser.add_argument("--width", type=int, choices=(320, 480, 640, 960, 1280), default=640)
    parser.add_argument("--rounds", type=int, default=2, help="最多试改次数（1 至 5）")
    parser.add_argument("--seconds", type=int, default=180, help="本镜审片和返修总预算，单位秒")
    parser.add_argument("--trial", help="首轮试改的相对摄影参数 JSON")
    parser.add_argument(
        "--resume", default="", metavar="RUN_ID", help="核对上次试拍，复用同参数画面并重新审片"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--activate", action="store_true", help="仅将复核通过的改动用于下次预演")
    group.add_argument("--clear", action="store_true", help="撤销指定镜头或本集全部摄影调整")
    group.add_argument("--history", action="store_true", help="查看同一制作库的视觉记忆")
    group.add_argument("--forget", metavar="ID", help="删除指定的视觉记忆")
    parser.add_argument("--json", action="store_true")


def command(args):
    p = _validate_project(args.folder)
    if args.history or args.forget is not None:
        result = (
            visual_memory.history(library(p))
            if args.history
            else visual_memory.forget(library(p), args.forget)
        )
    elif args.clear:
        result = clear(p, args.shot)
    else:
        result = run(
            p,
            shot=args.shot,
            frames=args.frames,
            goal=args.goal,
            mode=args.mode,
            rounds=args.rounds,
            seconds=args.seconds,
            width=args.width,
            trial=json.loads(args.trial) if args.trial else None,
            activate=args.activate,
            resume=args.resume,
        )
        if not args.json:
            label = {
                "needs_review": "待复核",
                "improved": "有改进",
                "keep": "保留原版",
                "proof": "只做试拍",
            }
            print(
                f'{result["shot"]} · {label[result["status"]]} · {result["stop"]} · '
                f'{result["elapsed"]}/{result["seconds"]} 秒'
            )
            for item in result["takes"]:
                print(f'{item["name"]} · {item["decision"]} · {item["patch"]}')
                for vote in item["reviews"]:
                    print(
                        f'  {vote["role"]} · 第 {vote["frame"]} 帧 · {vote["layer"]} · '
                        f'{vote["finding"]} {vote["reason"]}'
                    )
            for msg in result["warnings"]:
                print(msg, file=sys.stderr)
            if result["activated"]:
                print("已用于下一次预演，请重新审看。")
            print(result["gallery"])
            return int(result["status"] == "needs_review")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(isinstance(result, dict) and result.get("status") == "needs_review")
