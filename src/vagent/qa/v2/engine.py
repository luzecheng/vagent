"""Read-only Critic V2. The report distinguishes applicability from evidence."""
from __future__ import annotations

from pathlib import Path
from time import perf_counter

import numpy as np

from ...animation.v2.cache import fingerprint
from .checks import check, speech, technical
from .events import Intent, evaluate, from_board
from .media import decode, frame_signals, runs
from .project import load, movie_at, read
from .routing import select_checks
from .scene import inspect_scene


def _bind(row, media, shots):
    a, b = row.get("start_frame"), row.get("end_frame_exclusive")

    def time_at(i):
        if i is None:
            return None
        return float(media.pts[i]) if 0 <= i < len(media.pts) else media.duration

    matches = [s["id"] for s in shots if a is not None and b is not None and
               s["start_frame"] < b and s["end_frame_exclusive"] > a]
    row.update(start_time=time_at(a), end_time=time_at(b), scene_id=matches[0] if matches else None,
               scene_ids=matches, confidence=None, confidence_basis="uncalibrated",
               repair_scope={"frames": [a, b] if a is not None else None, "shots": matches})
    row.setdefault("severity", "major" if row["verdict"] in ("fail", "error") else "review")
    if row["verdict"] != "pass":
        key = [row["category"], row["type"], row.get("event_id"), a, b, row["expected"]]
        if row.get("plugin"):
            key.append(row["plugin"])
        if row.get("mark"):
            key.append(row["mark"])
        row["defect_id"] = row["category"] + "_" + fingerprint(key)[:16]


def _compare_reference(reference, media):
    original = decode(Path(reference))
    if (len(original.pts) != len(media.pts) or original.rgb.shape != media.rgb.shape
            or not np.allclose(original.pts, media.pts, rtol=0, atol=.001)):
        return [check("reference_clock", "error", "同版本画面时钟", "参考片时钟不一致",
                      {"sha256": original.sha256}, "对齐版本后再比较。")]
    delta = np.array([np.abs(a.astype(np.int16)-b).mean() for a,b in zip(original.rgb, media.rgb)])
    result = []
    for a, b in runs(delta > 12):
        result.append(check("picture_difference", "fail", "与明确指定的已验收参考画面一致",
                            "缩小后 RGB 平均绝对差超过 12",
                            {"sha256": original.sha256, "max_mae": float(delta[a:b].max()), "threshold": 12},
                            "复核该镜头，确认源场景正确后再重渲受损区间。", a, b, dimension_id=1))
    return result or [check("picture_difference", "pass", "已验收参考画面", "没有超过阈值的画面差异",
                            {"sha256": original.sha256, "max_mae": float(delta.max()), "threshold": 12},
                            "", dimension_id=1)]


def _dimensions(routes, checks):
    for row in routes:
        subset = [r for r in checks if r.get("dimension_id") == row["dimension_id"]]
        statuses = [r["verdict"] for r in subset]
        measured = any(v in ("pass", "fail", "needs_review") for v in statuses)
        row["execution"] = ("measured" if measured else "incomplete" if subset else
                            "unmeasured" if row["selected"] else "skipped")
        row["check_count"] = len(subset)
        row["verdict"] = next((v for v in ("error", "fail", "needs_review", "unknown", "pass")
                               if v in statuses), "not_applicable" if row["applicability"] == "not_applicable" else "unknown")
        row["scope"] = "configured_probes_only" if subset else None
    return routes


def audit(root: Path, video=None, intent=None, *, lang=None, asr=None, reference=None,
          required=(), plugins=()):
    started = perf_counter()
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("Missing project directory")
    if intent is None and (root / "critic_intent.json").is_file():
        intent = read(root / "critic_intent.json")
    spec = Intent.model_validate({} if intent is None else intent)
    media = decode(movie_at(root, video))
    decoded = perf_counter()
    project = load(root, media, lang)
    board_hash = next((project.sources[key] for key in ("rendered.json", "animation.json", "storyboard.json")
                       if key in project.sources), None)
    if spec.board_sha256 and spec.board_sha256 != board_hash:
        raise ValueError("Intent belongs to a different storyboard")
    spec = from_board(spec, project.board)
    tags = project.tags | spec.tags
    if spec.events:
        tags["text"] = True
    selected = set(required) | set(spec.required)
    for rule in spec.events + spec.relations:
        if rule.dimension_id:
            selected.add(rule.dimension_id)
    signals = frame_signals(media)
    routes = select_checks(tags, {"audio": media.sound is not None}, required=selected)
    checks = list(technical(project, media, spec, signals, tags))
    scene = inspect_scene(root, project.board, trusted=project.trusted)
    checks.extend(scene["findings"])
    if set(signals) & set(scene["signals"]):
        raise ValueError("Ambiguous scene and delivery signals")
    signals.update(scene["signals"])
    wrong_clock = any(r["type"] in ("fps", "pts_gap") and r["verdict"] != "pass" for r in checks)
    observations, outcomes = evaluate(spec, project.shots, signals, media)
    if wrong_clock:
        observations = {}
        for row in outcomes:
            row.update(verdict="unknown", observed="成片时钟与预期不一致，不能套用事件帧号",
                       evidence=[{"reason": "clock_mismatch"}])
    checks.extend(outcomes)
    checks.extend(speech(project, media, tags, asr))
    if reference is not None:
        checks.extend(_compare_reference(reference, media))
    extensions = []
    for plugin in plugins:
        name = getattr(plugin, "__qualname__", type(plugin).__qualname__)
        extensions.append(f"{getattr(plugin, '__module__', type(plugin).__module__)}.{name}")
        try:
            extra = list(plugin(project, media, routes))
            if any(not isinstance(r, dict) or not {"type", "category", "verdict", "expected", "observed",
                    "repair_suggestion", "evidence"} <= r.keys() or
                    r["verdict"] not in ("pass", "fail", "needs_review", "unknown", "error") or
                    not isinstance(r["evidence"], list) or not r["evidence"] or
                    r.get("event_id") is not None or r["type"] == "picture_difference"
                    for r in extra):
                raise ValueError("Invalid plugin result")
            for row in extra:
                for key in ("start_frame", "end_frame_exclusive"):
                    index = row.get(key)
                    if index is not None and (type(index) is not int or not 0 <= index <= len(media.pts)):
                        raise ValueError("Bad plugin time range")
                if (row.get("start_frame") is None) != (row.get("end_frame_exclusive") is None):
                    raise ValueError("Incomplete plugin interval")
                if row.get("start_frame") is not None and row["start_frame"] >= row["end_frame_exclusive"]:
                    raise ValueError("Empty plugin interval")
            checks.extend(dict(row, plugin=extensions[-1]) for row in extra)
        except Exception as exc:
            checks.append(dict(check("plugin", "error", "扩展检查正常执行", type(exc).__name__,
                                     {"plugin": extensions[-1]}, "隔离失败的插件后复验。"),
                               plugin=extensions[-1]))
    for row in checks:
        _bind(row, media, project.shots)
    problems = [r for r in checks if r["verdict"] != "pass"]
    _dimensions(routes, checks)
    chosen = [r for r in routes if r["selected"]]
    counts = dict(selected=len(chosen), probes_run=sum(r["check_count"] > 0 for r in chosen),
                  decided=sum(r["verdict"] in ("pass", "fail") for r in chosen))
    attention = any(r["verdict"] in ("error", "fail") for r in problems)
    missing = any(r["verdict"] == "unknown" for r in chosen)
    status = "blocked" if attention else ("review" if problems or missing else "measured")
    obligations = []
    for shot in project.shots:
        a, b = shot["start_frame"], shot["end_frame_exclusive"]
        rules = [r.id for r in spec.events if str(r.scene_id) == shot["id"] or (
            r.scene_id is None and r.start_frame < b and r.end_frame_exclusive > a)]
        obligations.append(dict(scene_id=shot["id"], window=[a, b], event_ids=rules,
                                narration=shot["source_text"], visual=shot["visual"],
                                sound=shot["sound"], emotion=shot["emotion"],
                                scope="configured_events_only" if rules else "no_authored_events"))
    return dict(schema_version="vagent.critic/2", status=status, mode="read_only", language=project.lang,
                video=media.path.name, sha256=media.sha256, media=media.info,
                sources=project.sources, delivery_bound=project.trusted,
                intent=spec.model_dump(mode="json"), intent_hash=fingerprint(spec.model_dump(mode="json")),
                input_tags=tags, shots=project.shots, shot_obligations=obligations,
                dimensions=routes, checks=checks, findings=problems, plugins=extensions,
                observations=observations, coverage=dict(dimensions=counts, scene=scene["coverage"]),
                cost=dict(decode_s=round(decoded-started, 4), elapsed_s=round(perf_counter()-started, 4),
                          remote_calls=None if extensions else 0, asr=asr),
                limitations=["pass 只适用于列出的具体测量。缺测项不能作为发行通过依据。",
                             "主机位投影不含合成遮挡。时间轴字幕未经过像素 OCR。"])


def write_report(report, folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    from ...animation.v2.cache import save
    save(folder/"report.json", report)
    lines = ["# Critic V2 · " + report["video"], "", f"审片状态 **{report['status']}**",
             "", "## 异常、缺测与复核", ""]
    for r in report["findings"]:
        start, end = r["start_time"], r["end_time"]
        stamp = f"{start:.3f}–{end:.3f} s" if start is not None and end is not None else "全片或未定位"
        lines += [f"### {stamp} · {r['type']} · {r['verdict']}", "", str(r["expected"]), "",
                  str(r["observed"]), "", r["repair_suggestion"], "",
                  "证据见 report.json 的 " + r["defect_id"], ""]
    lines += ["## 分镜和事件", "", "| 镜头 | 预期画面 | 已编排检查 |", "|---|---|---|"]
    for shot in report["shot_obligations"]:
        visual = str(shot["visual"]).replace("|", "｜").replace("\n", " ")
        events = ", ".join(shot["event_ids"]) or "尚未编排"
        lines.append(f"| {shot['scene_id']} | {visual} | {events} |")
    lines += ["", "## 维度覆盖", "", "| 领域 | 维度 | 适用性 | 执行 | 结果 | 依据 |", "|---|---|---|---|---|---|"]
    for r in report["dimensions"]:
        lines.append(f"| {r['domain']} | {r['name']} | {r['applicability']} | {r['execution']} | "
                     f"{r['verdict']} | {r['reason']} |")
    (folder/"report.md").write_text("\n".join(lines + ["", *report["limitations"], ""]), encoding="utf8")
    return folder/"report.json"
