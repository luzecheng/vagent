"""Compare independently captured world marks with a frozen interaction plan."""
from __future__ import annotations

from collections import defaultdict
from itertools import groupby
from math import acos, degrees, dist, hypot, isclose, isfinite

from ..motion import fingerprint

FIXES = {
    "missing_mark": "核对物体、网格、绑定和时间基，重新回读该镜头。",
    "mesh_gap": "指定的两张网格未相交，核对实际握持位置和接触面。",
    "missing_contact": "缺少指定网格的接触测量，恢复见证网格后复验。",
    "disabled": "检查渲染开关、物体缩放和可渲染网格。",
    "off_camera": "调整机位或握点位置，并复核遮挡。",
    "wrong_holder": "让指定手部带动道具，解除错误角色或另一只手的绑定。",
    "grip_gap": "将局部握点对齐到指定手部锚点，检查父级变换和约束。",
    "extra_holder": "解除未计划的接触，双手交接请明确编排交接时段。",
    "orientation": "检查局部有向轴，调整握持角度，离手后再翻转。",
    "jump": "从前一帧的道具位置连续起步，检查切换父级时的世界坐标。",
    "no_release": "释放父级约束，确认道具在飞行阶段确实脱手。",
    "no_travel": "补足离手到落点之间的运动。",
    "support_height": "核对支撑面高度和道具底部原点，消除悬浮或穿入。",
    "support_drift": "落地后将道具固定在支撑位置，另行编排滑动时段。",
}


def _angle(v, w):
    cosine = sum(x*y for x, y in zip(v, w)) / (hypot(*v)*hypot(*w))
    return degrees(acos(max(-1., min(1., cosine))))


def _valid(mark):
    return (isinstance(mark, dict) and all(type(mark.get(k)) is bool for k in ("enabled", "in_frame"))
            and all(isinstance(mark.get(key), (tuple, list)) and len(mark[key]) == 3
                    and all(type(c) in (int, float) and isfinite(c) for c in mark[key])
                    for key in ("position", "origin", "axis"))
            and (not mark["enabled"] or isclose(hypot(*mark["axis"]), 1., abs_tol=1e-5)))


def _intervals(faults):
    for (kind, mark), records in faults.items():
        for _, group in groupby(enumerate(records), key=lambda item: item[1][0]-item[0]):
            run = [value for _, value in group]
            yield kind, mark, run[0][0], run[-1][0]+1, run[0][1]


def evaluate(plan, data):
    if data["frames"] != plan.frames or not isclose(data["fps"], plan.fps, rel_tol=1e-6):
        raise ValueError("Wrong interaction clock")
    samples = data["samples"]
    indices = [s["frame"] for s in samples]
    if any(type(i) is not int for i in indices) or indices != plan.request()["indices"]:
        raise ValueError("Missing, duplicated or reordered interaction frames")
    rows = {r["frame"]: r for r in samples}
    phases, findings = [], []
    for track in plan.tracks:
        previous, last_shot, last_state = None, None, None
        prop = track.prop
        for phase in track.phases:
            faults = defaultdict(list)
            stats = defaultdict(list)
            baseline = None
            first, stop = phase.start, phase.stop
            expected = phase.model_dump(mode="json", exclude_none=True)
            expected.update(prop=prop, grip_tolerance=track.grip_tolerance, max_step=track.max_step)

            def issue(code, key, **observed):
                faults[code, key].append((n, observed))

            for n in range(first, stop):
                row = rows[n]
                marks = row["marks"]
                need = [prop] + (track.candidates if phase.state != "rest" else [])
                missing = [k for k in need if not _valid(marks.get(k))]
                if missing:
                    for k in missing:
                        issue("missing_mark", k, reason=row.get("errors", {}).get(k, "invalid mark"))
                    previous = None
                    continue
                item = marks[prop]
                for key in (prop, *phase.hands):
                    if not marks[key]["enabled"]:
                        issue("disabled", key, enabled=False)
                    elif phase.in_frame and not marks[key]["in_frame"]:
                        issue("off_camera", key, in_frame=False)
                if not item["enabled"]:
                    previous = None
                    continue
                origin = item["origin"]
                if baseline is None:
                    baseline = origin
                # A hard cut may re-block an unchanged pose. Never exempt the
                # release, handoff, landing or catch merely because it spans a cut.
                if previous is not None and (last_shot == phase.shot or last_state != phase.state
                                             or phase.state == "flight"):
                    step = dist(origin, previous)
                    stats["step"].append(step)
                    if step > track.max_step:
                        issue("jump", prop, step=step, previous=previous, current=origin)
                previous, last_shot, last_state = origin, phase.shot, phase.state
                if phase.direction is not None:
                    angle = _angle(item["axis"], phase.direction)
                    stats["angle_deg"].append(angle)
                    if angle > phase.angle_deg + 1e-5:
                        issue("orientation", prop, angle_deg=angle, axis=item["axis"])
                if phase.state == "rest":
                    error = origin[2] - phase.floor_z
                    drift = dist(baseline, origin)
                    stats["height_error"].append(abs(error))
                    stats["drift"].append(drift)
                    if abs(error) > phase.floor_tolerance:
                        issue("support_height", prop, signed_error=error, origin=origin)
                    if drift > phase.max_drift:
                        issue("support_drift", prop, drift=drift, origin=origin)
                    continue
                gaps = {k: dist(marks[k]["position"], item["position"])
                        for k in track.candidates if marks[k]["enabled"]}
                touching = {k for k, d in gaps.items() if d <= track.grip_tolerance}
                if phase.state == "flight":
                    stats["travel"].append(dist(baseline, origin))
                    if touching:
                        issue("no_release", prop, touching=sorted(touching), gaps=gaps)
                    continue
                others = touching - set(phase.hands)
                absent = set(phase.hands) - touching
                for key in phase.hands:
                    if key in gaps:
                        stats["gap." + key].append(gaps[key])
                    if phase.require_intersection:
                        contact = row.get("contacts", {}).get(prop, {}).get(key)
                        if type(contact) is not bool:
                            issue("missing_contact", key, intersection=None)
                        elif not contact and key in touching:
                            issue("mesh_gap", key, intersection=False, gap=gaps[key])
                detail = dict(gaps=gaps, touching=sorted(touching), position=item["position"])
                if absent and others:
                    issue("wrong_holder", prop, **detail)
                elif absent:
                    issue("grip_gap", prop, **detail)
                elif others:
                    issue("extra_holder", prop, **detail)
            if phase.state == "flight" and len(stats["travel"]) == stop-first:
                if max(stats["travel"]) < phase.min_travel:
                    faults["no_travel", prop] = [(f, dict(max_travel=max(stats["travel"]))) for f in range(first, stop)]
            verdicts = set()
            for kind, mark, a, b, observation in _intervals(faults):
                verdict = "unknown" if kind in ("missing_mark", "missing_contact") else "fail"
                verdicts.add(verdict)
                key = fingerprint([prop, mark, phase.shot, kind, a, b])[:16]
                findings.append(dict(
                    defect_id=f"prop_{key}", category="action", type=kind, severity="major",
                    verdict=verdict, scene_id=phase.shot, scene_ids=[phase.shot], prop=prop, mark=mark,
                    start_frame=a, end_frame_exclusive=b, start_time=a/plan.fps, end_time=b/plan.fps,
                    expected=expected, observed=observation, confidence=None, confidence_basis="uncalibrated",
                    evidence=[dict(source="interaction_samples.json", frame=a, mark=mark)],
                    repair_scope=dict(shots=[phase.shot], frames=[a,b]), repair_suggestion=FIXES[kind]))
            status = "fail" if "fail" in verdicts else ("unknown" if verdicts else "pass")
            phases.append(dict(**expected, verdict=status, maxima={k:max(v) for k,v in stats.items() if v}))
    return phases, sorted(findings, key=lambda r: (r["start_frame"], r["type"]))
