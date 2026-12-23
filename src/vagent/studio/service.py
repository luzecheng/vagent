"""One set of versioned operations for Studio, command line and MCP."""

from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone
import json
import os

from . import projects as pr, subtitles
from ..animation.v2.cache import save, fingerprint

S = {"type": "string"}
I = {"type": "integer"}
D = {"type": "object"}
P = {"project": S, "lang": {"type": "string", "enum": ["zh", "en"]}}
V = {**P, "version": S, "source": S}
M = {**P, "parent": S, "source": S, "label": S}
TOOLS = {}


def tool(name, desc, fields=None, required=""):
    TOOLS[name] = dict(
        name=name,
        description=desc,
        inputSchema=dict(
            type="object", properties=fields or {}, required=required.split(), additionalProperties=False
        ),
    )


tool("library", "List local projects and available languages.")
tool(
    "create", "Start a new storyboard. One shot per line.", dict(name=S, script=S, fps=I), "name script"
)
tool(
    "open",
    "Read normalized shots, source fingerprint, current version and revision history.",
    V,
    "project",
)
tool(
    "impact",
    "Preview patch, downstream timing and review scope without saving.",
    {**V, "shot": S, "patch": D},
    "project shot patch",
)
tool(
    "edit",
    "Save a shot patch on the current version. Supports frames, hold, zoom, pan_x, pan_y, clip, clip_audio, text, camera, action, mood, gaze, result, bridge, assets and depends.",
    {**M, "shot": S, "patch": D},
    "project parent source shot patch",
)
tool("compare", "Compare versions. Defaults to base vs current.", {**V, "before": S}, "project")
tool(
    "restore",
    "Restore a version as a new revision without dropping history.",
    {**M, "target": S},
    "project parent source target",
)
tool(
    "proposal",
    "Director treatment, continuity checks and alternative camera/acting patches.",
    {**V, "goal": S},
    "project",
)
tool(
    "animatic",
    "Render storyboard blocking with the current timing. Returns a local preview path.",
    V,
    "project",
)
tool(
    "preview",
    "Render one shot. Optional patch previews an alternative without saving.",
    {**V, "shot": S, "patch": D},
    "project shot",
)
tool(
    "render",
    "Build an isolated review cut with cached segments and original audio timing.",
    V,
    "project",
)
tool(
    "export",
    "Write editable board, cut list, direction and checks to a local handoff folder.",
    V,
    "project",
)
tool(
    "review",
    "Record a human observation on this revision. Does not approve a master.",
    {**M, "note": S, "shot": S},
    "project parent source note",
)
tool("assets", "Find assets and production lessons in the library.", dict(query=S, kind=S), "")
tool(
    "lesson",
    "Save a regression lesson. Requires name, terms and description, optional field and min/max.",
    dict(lesson=D),
    "lesson",
)
tool("checks", "Check continuity and lessons, recommend assets per shot.", V, "project")
tool("models", "List local engines and optional model adapters.")
tool("plan", "Inspect a model job spec without running it.", dict(project=S, spec=D), "project spec")
tool(
    "submit",
    "Run a local job, e.g. task import, previs, hybrid or broll. Remote execution requires CLI.",
    dict(project=S, spec=D),
    "project spec",
)
for op in ("status", "resume"):
    tool(op, op + " a job by its ID.", dict(project=S, job_id=S), "project job_id")
tool("ledger", "Read job and budget ledger.", dict(project=S), "project")
tool(
    "evolve",
    "Direct against a goal, inspect, trial one edit and independently compare. Never releases.",
    {**V, "goal": S, "shot": S, "mode": {**S, "enum": ["auto", "rules", "ai"]}},
    "project",
)
tool("cycle", "Read the latest or a specific verified screening report.", {**V, "run": S}, "project")
tool(
    "frames",
    "Extract the labeled comparison frames for an independent visual check.",
    {**V, "run": S},
    "project run",
)
tool(
    "adopt",
    "Save the reviewed trial as a new revision. Does not release or mark human approval.",
    {**V, "run": S},
    "project source version run",
)
tool(
    "feedback",
    "Record explicit user feedback on a trial. Never use for an AI judgment.",
    {
        **V,
        "run": S,
        "shot": S,
        "reason": S,
        "verdict": {**S, "enum": ["accepted", "rejected"]},
        "scope": {**S, "enum": ["project", "series", "global"]},
    },
    "project source version run shot reason verdict",
)
tool("memories", "Read local shot preferences, AI comparisons and technical evidence.")
tool("forget", "Withdraw one learned observation by ID.", {"id": S}, "id")


def _validate(name, args):
    if name not in TOOLS or not isinstance(args, dict):
        raise ValueError("操作或参数无效")
    spec = TOOLS[name]["inputSchema"]
    if set(args) - spec["properties"].keys() or set(spec["required"]) - args.keys():
        raise ValueError("参数缺失或多余，必填字段 " + " ".join(spec["required"]))
    for k, v in args.items():
        rule = spec["properties"][k]
        if type(v) is not {"string": str, "integer": int, "object": dict}[rule["type"]] or (
            "enum" in rule and v not in rule["enum"]
        ):
            raise ValueError(f"参数无效 {k}")
    json.dumps(args, allow_nan=False)


def _review(folder, version):
    f = pr.safe(folder, f"notes-{version}.json")
    return pr.read(f) if f.exists() else []


def _inspect(board, root):
    from . import catalog, creative

    assets = catalog.collect(root)
    return dict(
        checks=catalog.checks(board, assets),
        recommendations=catalog.recommend(board, assets),
        warnings=creative.propose(board)["warnings"],
    )


def _handoff(versions, board, version, root):
    from . import creative

    out = pr.safe(versions.folder, "handoff/" + version)
    out.mkdir(parents=True, exist_ok=True)
    raw = pr.read(pr.safe(versions.project, board["source"]))
    cursor = 0
    edit = []
    deferred = []
    strict = raw.get("format") == "vagent.animation/1"
    if strict:
        from ..animation.board import Board, Shot

        Board.model_validate(raw)
    timing = any(b["frames"] != s["frames"] for b, s in zip(versions.base["shots"], board["shots"]))
    offset = board["trim"] if board["source"] == "animation.json" else 0
    flexible = (
        raw.get("format") == "vagent.studio.script/1" or raw.get("production") == "series-cinema/1"
    )
    for original, s, base in zip(raw["shots"], board["shots"], versions.base["shots"], strict=True):
        start = cursor / board["fps"]
        end = (cursor + s["frames"]) / board["fps"]
        edit.append(
            dict(
                id=s["id"],
                first=cursor,
                stop=cursor + s["frames"],
                start=start,
                end=end,
                source=[s["first"], s["stop"]],
                clip=s["clip"],
                hold=s["hold"],
            )
        )
        if timing and not strict:
            for key, value in [
                ("start", start + offset),
                ("end", end + offset),
                ("duration", end - start),
            ]:
                if key in original:
                    original[key] = value
        for k in pr.DIRECTION:
            if s[k] != base[k]:
                dest = k
                if k == "text":
                    if "narration" in original:
                        dest = "narration_en" if board["lang"] == "en" else "narration"
                    elif "visual" in original and "text" not in original:
                        dest = "visual"
                    elif board["lang"] == "en" and "text_en" in original:
                        dest = "text_en"
                elif k == "scene" and "world" in original:
                    dest = "world"
                if dest not in original and not flexible:
                    deferred.append(dict(id=s["id"], field=k))
                    continue
                if strict:
                    try:
                        Shot.model_validate({**original, dest: s[k]})
                    except ValueError:
                        deferred.append(dict(id=s["id"], field=k))
                        continue
                original[dest] = s[k]
        cursor += s["frames"]
    if timing:
        if "duration" in raw:
            raw["duration"] = cursor / board["fps"]
        if "frames" in raw:
            raw["frames"] = cursor
        if "duration" not in raw and "frames" not in raw:
            deferred.append(dict(field="timing"))
    if strict:
        Board.model_validate(raw)
    if pr.source_board(versions.project, board["lang"]) != versions.base:
        raise ValueError("分镜或影片已变化，请重新载入")
    bundle = dict(
        deferred=deferred,
        source=versions.source,
        version=version,
        board=board,
        cuts=edit,
        proposal=creative.propose(board),
        review=_review(versions.folder, version),
        **_inspect(board, root),
    )
    caption = subtitles.write(versions.project, board, pr.safe(out, "captions.srt"))
    save(pr.safe(out, board["source"]), raw)
    save(pr.safe(out, "edit.json"), bundle)
    return dict(
        path=str(out / "edit.json"),
        caption=caption,
        native=str(out / board["source"]),
        deferred=deferred,
        version=version,
        frames=cursor,
    )


def _plan_review(v, a):
    with v.lock():
        ver = v.history()["head"]
        if a["parent"] != ver or a["source"] != v.source or not 0 < len(a["note"].strip()) <= 2000:
            raise ValueError("审看记录为空、过长或版本已更新")
        if a.get("shot") and a["shot"] not in pr.index(v.get(ver)):
            raise ValueError("无效的镜头")
        _verify_clips(v.project, v.get(ver))
        if pr.source_board(v.project, v.base["lang"]) != v.base:
            raise ValueError("分镜或影片已变化，请重新载入")
        notes = _review(v.folder, ver)
        notes.append(
            dict(time=datetime.now(timezone.utc).isoformat(), shot=a.get("shot"), note=a["note"].strip())
        )
        save(pr.safe(v.folder, f"notes-{ver}.json"), notes)
    return dict(notes=notes, version=ver)


def _verify_clips(project, board, shot=None):
    for s in board["shots"]:
        if s["clip"] and (shot is None or s["id"] == shot):
            if pr.media(pr.safe(project, s["clip"]))["sha256"] != s["clip_digest"]:
                raise ValueError("候选片段已被替换，请重新选择片段后再保存版本")


def _cut(versions, board, ver, shot):
    from . import cuts

    if shot and ((not board["video"] and not pr.index(board)[shot]["clip"]) or board["estimated"]):
        from . import creative

        preview = dict(board, shots=[pr.index(board)[shot]])
        return dict(creative.animatic(preview, versions.cache), version=ver, candidate=True)
    if board["video"] and board["estimated"]:
        raise ValueError("源片缺少可靠切点，请提供带 start 的分镜或配套时间轴")
    project = versions.project
    _verify_clips(project, board, shot)
    result = cuts.render(project, board, versions.cache, shot_id=shot, preview=shot is not None)
    _verify_clips(project, board, shot)
    if pr.source_board(project, board["lang"]) != versions.base:
        raise ValueError("源片或分镜已变化，请重新载入")
    if not shot:
        result["caption"] = subtitles.write(
            project, board, versions.cache / ("captions-" + fingerprint(board) + ".srt")
        )
    result["version"] = ver
    result["impact"] = pr.diff(versions.base, board)
    result["candidate"] = True
    return result


def call(root: Path, name: str, a: dict, *, allow_remote=False, budget=0):
    _validate(name, a)
    root = Path(root).resolve(strict=True)
    if name == "library":
        return dict(projects=pr.library(root))
    if name in ("memories", "forget"):
        from . import memory

        if name == "forget":
            return memory.forget(root, a["id"])
        return dict(records=memory.history(root))
    if name == "create":
        return pr.create(root, **a)
    if name in ("lesson", "assets"):
        from . import catalog

        if name == "lesson":
            return catalog.record(root, a["lesson"])
        q = a.get("query", "").casefold()
        return dict(
            assets=[
                asset
                for asset in catalog.collect(root)
                if (not a.get("kind") or asset["kind"] == a["kind"])
                and q
                in " ".join(
                    str(asset.get(k, "")) for k in ("name", "kind", "description", "source", "id")
                ).casefold()
            ]
        )
    if name == "models":
        from . import jobs

        return dict(models=jobs.models())
    p = pr.locate(root, a["project"])
    pr.safe(p, pr.FOLDER)
    if name in ("plan", "submit", "status", "resume", "ledger"):
        from . import jobs

        pr.safe(p, f"{pr.FOLDER}/jobs")
        if name == "plan":
            return jobs.plan(p, a["spec"])
        if name == "ledger":
            return jobs.ledger(p)
        if name == "status":
            return jobs.status(p, a["job_id"])
        if name == "resume":
            return jobs.resume(p, a["job_id"], allow_remote=allow_remote, budget=budget)
        return jobs.submit(p, a["spec"], allow_remote=allow_remote, budget=budget)
    v = pr.Versions(p, a.get("lang", "zh"))
    if "source" in a and a["source"] != v.source:
        raise ValueError("原工程已变更，请重新载入")
    hist = v.history()
    ver = a.get("version", hist["head"])
    board = v.get(ver)
    if name in ("cycle", "evolve", "adopt", "feedback", "frames"):
        from . import evolution

        if name == "frames":
            return evolution.frames(v, ver, a["run"])
        if name == "cycle":
            return evolution.read(v, ver, a.get("run", ""))
        if name == "evolve":
            return evolution.run(
                root, v, ver, mode=a.get("mode", "auto"), goal=a.get("goal", ""), shot=a.get("shot", "")
            )
        return evolution.apply(root, v, ver, a, adopt=name == "adopt")
    if name == "open":
        return dict(
            board=board,
            history=hist,
            version=ver,
            source=v.source,
            notes=_review(v.folder, ver),
            impact=pr.diff(v.base, board),
        )
    if name == "review":
        return _plan_review(v, a)
    if name == "compare":
        return pr.diff(v.get(a.get("before", "base")), board)
    if name in ("edit", "restore"):
        if v.source != a["source"] or a["parent"] != hist["head"]:
            raise ValueError("工程或版本已更新，请重新加载")
        if name == "restore":
            new = v.get(a["target"])
            _verify_clips(p, new)
        else:
            new = pr.validate_patch(p, board, a["shot"], a["patch"])
        return dict(
            **v.commit(
                new,
                a["parent"],
                a.get("label", f"恢复 {a.get('target')}" if name == "restore" else f"修改 {a['shot']}"),
                previous=a.get("target"),
            ),
            impact=pr.diff(board, new),
        )
    if name == "checks":
        return _inspect(board, root)
    if name == "export":
        _verify_clips(p, board)
        return _handoff(v, board, ver, root)
    if name in ("proposal", "animatic"):
        from . import creative

        if name == "proposal":
            from . import evolution

            return evolution.proposal(root, v, board, a.get("goal", ""))
        return creative.animatic(board, v.cache)
    if "patch" in a:
        new = pr.validate_patch(p, board, a["shot"], a["patch"])
        if name == "impact":
            return pr.diff(board, new)
        board = new
    if name == "preview" and a["shot"] not in pr.index(board):
        raise ValueError("没有这个镜头")
    result = _cut(v, board, ver, a.get("shot"))
    setting = os.environ.get("VAGENT_EVOLUTION", "auto")
    if name == "render" and setting != "off":
        from . import evolution

        try:
            cycle = evolution.run(
                root, v, ver, mode="rules" if setting == "rules" else "auto", movie=result["path"]
            )
            result["evolution"] = {k: cycle[k] for k in ("run", "mode", "decision", "limitations")}
        except Exception as error:
            result["evolution"] = dict(error=str(error), status="incomplete")
    return result
