"""Whole-episode editorial reviews, distinct from technical QC and Studio shot selection."""

from __future__ import annotations

from bisect import bisect_right
from copy import deepcopy
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..qa.motion import digest, fingerprint
from . import series, series_render
from .story_signals import signals
from .v2.cache import save

ROLES = ("story", "viewer")
LABELS = {"script": "整集剧本", "preview": "静音预演", "final": "成片"}
QUESTIONS = {
    "hook": "观众最先想知道什么？预期会发生什么？",
    "turns": "哪两件事先后改变了角色的处境、选择或关系？拿掉中间一段，结局还会一样吗？",
    "payoff": "哪一拍打破预期或兑现情感？观众可能为何没笑或没被打动？",
    "return": "本集解决了什么？哪个人物、关系或新问题值得下集再看？不强加悬念。",
    "novelty": "和前几集最像哪里？只替换道具还能讲通吗？",
    "alternative": "比较另一种人物决定、代价或结局。变焦和拉时长不算剧情方案。",
    "change": "最薄弱的地方在哪里？具体怎样重写、重演或保留？",
}
Verdict = Literal["advance", "rewrite", "uncertain"]


def _detail(value):
    if not isinstance(value, str) or len(value) > 1000:
        raise ValueError("需要一条具体观察")
    text = re.sub(r"[\W_]", "", value).casefold()
    if len(text) < 6 or len(set(text)) < 4 or text in ("等待填写具体内容", "没有任何问题", "观众一定会笑"):
        raise ValueError("请写出具体可见的因果，不能只写通过")
    return value.strip()


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Moment(_Strict):
    shot: str
    why: str

    _why = field_validator("why")(_detail)


class Vote(_Strict):
    verdict: Verdict
    hook: Moment
    turns: list[Moment] = Field(min_length=2, max_length=2)
    payoff: Moment
    return_: Moment = Field(alias="return")
    novelty: str
    alternative: str
    change: str

    _reason = field_validator("novelty", "alternative", "change")(_detail)


class Observation(_Strict):
    frame: int = Field(ge=0)
    why: str

    _why = field_validator("why")(_detail)


class Viewing(_Strict):
    verdict: Verdict
    hook: Observation
    turns: list[Observation] = Field(min_length=2, max_length=2)
    payoff: Observation
    return_: Observation = Field(alias="return")
    change: str
    sound: Observation | None = None

    _change = field_validator("change")(_detail)


def _normal(text):
    return re.sub(r"[\W_\d]", "", text).casefold()


def _different(texts):
    keys = [_normal(s) for s in texts]
    if len(set(keys)) != len(keys):
        raise ValueError("多项理由重复，无法证明有独立的情节变化")


def _validate(vote, board, stage):
    """A citation must exist. Its interpretation is still the reviewer's opinion."""
    evidence = [vote.hook, *vote.turns, vote.payoff, vote.return_]
    texts = [a.why for a in evidence] + [vote.change]
    rows = board["shots"]
    if stage == "script":
        ids = [s["id"] for s in rows]
        if any(a.shot not in ids for a in evidence):
            raise ValueError("引用了剧本之外的镜头")
        positions = [ids.index(a.shot) for a in evidence]
        beats = [rows[i]["beat"] for i in positions]
        texts.extend((vote.novelty, vote.alternative))
    else:
        if (stage == "final") != (vote.sound is not None):
            raise ValueError("静音预演不评声音，终审需给实际听到的声音及对应帧")
        if vote.sound:
            evidence.append(vote.sound)
            texts.append(vote.sound.why)
        positions = [a.frame for a in evidence]
        if max(positions) >= round(board["duration"] * board["fps"]):
            raise ValueError("引用超出本片范围的帧")
        starts = [round(s["start"] * board["fps"]) for s in rows]
        beats = [rows[bisect_right(starts, f) - 1]["beat"] for f in positions]
    if vote.verdict == "advance":
        _different(texts)
        a, b, c, d = positions[:4]
        arc = list(series.ARCS[board["mode"]])
        if not (a < b < c < d and beats[:4] == arc):
            raise ValueError("请依次举证 " + " → ".join(arc) + "，别把同一段的两次切镜当转折")


def _copied(vote, board):
    original = {_normal(s[key]) for s in board["shots"] for key in ("text", "result")}
    lines = [_normal(p.why) for p in [vote.hook, *vote.turns, vote.payoff, vote.return_]]
    return bool(set(lines) & original) or len(set(lines)) != len(lines)


def _location(root, stage):
    from ..delivery import _inside

    return _inside(root, f"build/editorial/{stage}.json")


def _record(root, stage, report):
    """Keep the reasons for a rewrite when a new cut or a second opinion supersedes it."""
    from ..delivery import _inside

    target = _location(root, stage)
    if target.exists():
        prior = series.read(target)
        if prior == report:
            return
        history = _inside(root, f"build/editorial/history/{stage}-{fingerprint(prior)}.json")
        if not history.exists():
            save(history, prior)
    save(target, report)


def _binding(root, board, stage, evidence, movie=None):
    # Chain each decision to the exact evidence and preceding decisions.
    inputs = dict(policy=1, stage=stage, board=fingerprint(board), context=fingerprint(evidence))
    if stage == "preview":
        inputs["script"] = require(root, board, "script", evidence=evidence)
        version = series_render._version(root, board)
        series_render._reviewed(root, version)
        inputs["silent"] = digest(root / "build/series/review.json")
    if stage == "final":
        inputs["preview"] = require(root, board, "preview", evidence=evidence)
        if series.read(root / "rendered.json") != board:
            raise ValueError("成片分镜与当前剧本不一致，请核对改动并重新审看")
        from ..delivery import _inside

        review = series.read(root / "review.json")
        file = review.get("file")
        if not isinstance(file, str) or Path(file).name != file or not file.endswith(".mp4"):
            raise ValueError("缺少正式成片验收记录")
        film = _inside(root, file)
        if movie is not None and film.resolve() != movie.resolve():
            raise ValueError("本次交付的文件与整集审片版本不符")
        if not film.is_file() or review.get("preview") or review.get("decoded") is not True:
            raise ValueError("必须先对正式成片做完整解码验收")
        inputs["master"] = digest(film)
        if review.get("sha256") != inputs["master"]:
            raise ValueError("成片与技术验收版本不一致")
        series_render.verify_video(film, board, round(board["duration"] * board["fps"]))
    return fingerprint(inputs)


def _explicit_short(board):
    edition = board.get("edition", "episode")
    if edition not in ("episode", "short"):
        raise ValueError("未知篇幅类型")
    if edition == "short":
        request = board.get("short_request")
        if not isinstance(request, str) or not request.strip():
            raise ValueError("短篇请保留用户明确要求的原话，普通续集按正片评审")


def _assess(record, board, stage, evidence, version):
    if record.get("version") != version:
        raise ValueError("评审版本过期，请依据当前分镜、历史和影片重新审看")
    if stage != "script":
        view = Viewing.model_validate(record.get("viewing"))
        _validate(view, board, stage)
        if view.verdict == "advance" and _copied(view, board):
            return "uncertain", ["缺少实际画面观察，请对照分镜描述与可见的差别。"]
        return view.verdict, [view.change]
    results = []
    for role in ROLES:
        vote = Vote.model_validate(record.get(role))
        _validate(vote, board, stage)
        results.append(vote)
    notes = [v.change for v in results]
    if any(_copied(v, board) for v in results):
        return "uncertain", ["评语照抄了分镜。请说明哪项预期被改变，为什么值得继续看。"]
    if any(getattr(results[0], k) == getattr(results[1], k) for k in ("alternative", "change", "turns")):
        return "uncertain", ["两份意见缺少独立比较，先换一个视角复审"]
    if all(v.verdict == "rewrite" for v in results):
        return "rewrite", notes
    if any(v.verdict != "advance" for v in results):
        return "uncertain", ["意见不一致或证据不足，请对照人物选择与可见后果复审。", *notes]
    replies = record.get("responses", {})
    if not isinstance(replies, dict) or replies.keys() - {r["code"] for r in evidence["risks"]}:
        raise ValueError("需逐项回应剧本风险")
    missing = []
    for risk in evidence["risks"]:
        code = risk["code"]
        if code not in replies:
            missing.append(risk["reason"] + risk["action"])
            continue
        ref = Moment.model_validate(replies[code])
        if ref.shot not in [s["id"] for s in board["shots"]]:
            raise ValueError("风险说明需引用真实镜头")
        if _normal(ref.why) in {
            _normal(risk["reason"]),
            _normal(risk["action"]),
            *(_normal(s[k]) for s in board["shots"] for k in ("text", "result")),
        }:
            missing.append("请解释保留这个镜头的理由，照抄风险或分镜无法消除疑问。")
    if missing:
        return "uncertain", missing
    _different([v["why"] for v in replies.values()])
    return "advance", notes


def _decision(record, board, stage, evidence, version, source):
    try:
        return _assess(record, board, stage, evidence, version)
    except ValueError as exc:
        if source != "local_ai" or record.get("version") != version:
            raise
        return "uncertain", ["模型引证不完整，需独立复审。 " + str(exc)[:240]]


def require(root, board, stage, *, movie=None, evidence=None):
    """Recompute the verdict from the saved observations, never trust a cached 'pass'."""
    if not series.needs_editorial(board):
        return
    series.plan(board)
    _explicit_short(board)
    if evidence is None:
        evidence = signals(root, board)
    version = _binding(root, board, stage, evidence, movie)
    path = _location(root, stage)
    hint = f"{LABELS[stage]}待审。运行 vagent animation editorial {root} --stage {stage}"
    if not path.exists():
        raise ValueError(hint)
    saved = series.read(path)
    record = saved.get("review")
    if not isinstance(record, dict):
        raise ValueError(hint)
    status, notes = _decision(record, board, stage, evidence, version, saved.get("source"))
    if status != "advance":
        raise ValueError(hint + "。 " + " ".join(notes))
    return fingerprint(record)


def _form(stage, version, evidence):
    form = {"version": version}

    def point():
        return {"shot": "", "why": ""} if stage == "script" else {"frame": None, "why": ""}

    fields = {
        "verdict": "uncertain",
        "hook": point(),
        "turns": [point(), point()],
        "payoff": point(),
        "return": point(),
        "change": "",
    }
    if stage == "script":
        for role in ROLES:
            form[role] = dict(deepcopy(fields), novelty="", alternative="")
        form["responses"] = {s["code"]: point() for s in evidence["risks"]}
    else:
        form["viewing"] = fields
        if stage == "final":
            fields["sound"] = point()
    return form


def _ai(board, evidence):
    from ..studio.local_model import vision
    from .story_model import critique

    with vision("auto") as available:
        if not available:
            raise ValueError("本地模型不可用，保留待审。可由独立创作评审填写 --template")
        return {role: critique(board, evidence, role) for role in ROLES}


def evaluate(root, stage="script", *, ai=False, submit=None, template=False):
    """By default read only. Never manufacture a viewer reaction or a film observation."""
    if stage not in LABELS:
        raise ValueError("未知评审阶段")
    board = series.read(root / "animation.json")
    if not series.needs_editorial(board):
        raise ValueError("整集评审当前适用于《卷卷照相馆》系列 Cinema 分镜")
    series.plan(board)
    _explicit_short(board)
    evidence = signals(root, board)
    version = _binding(root, board, stage, evidence)
    if template:
        return _form(stage, version, evidence)
    target = _location(root, stage)
    report = dict(
        stage=stage,
        version=version,
        title=board["title"],
        **evidence,
        questions=QUESTIONS,
        status="needs_review",
        notes=[],
    )
    if ai and stage != "script":
        raise ValueError("本地模型只预评剧本。请由审片代理看完当前影片再提交带帧号的观察")
    # Running the same draft repeatedly must not turn a negative vote into a pass.
    saved = series.read(target) if target.exists() and submit is None else {}
    cached = saved.get("review")
    current = isinstance(cached, dict) and cached.get("version") == version
    if ai and not current:
        try:
            record = dict(version=version, **_ai(board, evidence))
        except (ValueError, OSError, RuntimeError) as exc:
            report["notes"] = [str(exc)]
            return report
        source = "local_ai"
    elif submit is not None:
        record = series.read(submit)
        source = "submitted"
    elif target.exists():
        record, source = cached, saved.get("source")
        if not current:
            report["notes"] = ["已有评审过期，请重审当前版本"]
            return report
    else:
        return report
    verdict, notes = _decision(record, board, stage, evidence, version, source)
    report.update(
        status="needs_review" if verdict == "uncertain" else verdict,
        notes=notes,
        review=record,
        source=source,
    )
    if (ai and not current) or submit is not None:
        if series.read(root / "animation.json") != board or version != _binding(
            root, board, stage, signals(root, board)
        ):
            raise ValueError("评审期间作品或历史发生变化，请重新评审")
        _record(root, stage, report)
    return report


def before_preview(root, board):
    """Use an existing judgment or request one fresh local opinion pair per draft."""
    if not series.needs_editorial(board):
        return
    report = evaluate(root)
    if "review" not in report:
        report = evaluate(root, ai=True)
    if report["status"] != "advance":
        raise ValueError("整集剧本待审，预演前先处理以下问题。\n" + summary(report))
    require(root, board, "script")


def summary(report):
    label = {"advance": "可进入下一阶段", "needs_review": "待复审", "rewrite": "退回修改"}
    lines = [f"{LABELS[report['stage']]} · {label[report['status']]} · 模型意见不代表观众反馈"]
    for risk in report["risks"]:
        lines.append(" ".join((risk["reason"], risk["action"])))
    review = report.get("review", {})
    for role, title in (("story", "编剧"), ("viewer", "首看观众")):
        entry = review.get(role)
        if isinstance(entry, dict):
            lines.append(f"{title} · {entry.get('verdict', 'uncertain')}")
            turns = entry.get("turns")
            points = [("预期", entry.get("hook"))]
            if isinstance(turns, list):
                points.extend(("变化", p) for p in turns[:2])
            points.extend((("兑现", entry.get("payoff")), ("追看", entry.get("return"))))
            for label_, point in points:
                if isinstance(point, dict):
                    lines.append(f"  {label_} · {point.get('shot', '')}  {point.get('why', '')}")
            for key, title_ in (("novelty", "新意"), ("alternative", "备选"), ("change", "处理")):
                if isinstance(entry.get(key), str):
                    lines.append(f"  {title_} · {entry[key]}")
    lines.extend(note for note in report["notes"] if not any(note in line for line in lines))
    if not review and report["stage"] == "script":
        lines.append("先比较两种剧情走向，再用 animation editorial PROJECT --ai 独立审稿。")
    return "\n".join(lines)
