"""Plan shot checks from past fixes. Verify only observed, version-bound motion."""
from __future__ import annotations

import json
import math
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..animation.v2.cache import save
from .lessons import catalog, match_shots
from .motion import digest, fingerprint


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Window(Spec):
    limit: float = Field(ge=0)
    ranges: list[list[int]] = Field(min_length=1)


class Check(Spec):
    id: str = Field(min_length=1)
    lesson: str
    shots: list[str] = Field(min_length=1)
    metrics: dict[str, Window]


class Plan(Spec):
    version: int
    frames: int = Field(gt=0)
    fps: float = Field(gt=0)
    checks: list[Check] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_ranges(self):
        if self.version != 1 or len({c.id for c in self.checks}) != len(self.checks):
            raise ValueError("Expected motion plan v1 and unique check IDs")
        rules = catalog()
        for c in self.checks:
            if c.lesson not in rules or set(c.metrics) != set(rules[c.lesson].metrics):
                raise ValueError(f"Unknown lesson or missing measurement in {c.id}")
            for name, metric in c.metrics.items():
                if name == "parts_changed" and metric.limit != 0:
                    raise ValueError("Compare a fixed set of structural parts")
                end = 0
                for span in metric.ranges:
                    if len(span) != 2 or not end <= span[0] < span[1] <= self.frames:
                        raise ValueError(f"Invalid or overlapping range {span} in {c.id}.{name}")
                    end = span[1]
            if c.lesson == "approach":
                if c.metrics["front_clearance"].ranges[-1][1] > c.metrics["foot_error"].ranges[0][0]:
                    raise ValueError("Approach must precede foot contacts")
        return self


def _json(path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError(f"Expected an object in {path}")
    return data


def _clock(movie):
    command = ["ffprobe", "-v", "error", "-select_streams", "V:0", "-show_entries",
               "stream=avg_frame_rate,nb_frames", "-of", "json", str(movie.resolve())]
    result = json.loads(subprocess.check_output(command))
    try:
        row = result["streams"][0]
        return int(row["nb_frames"]), float(Fraction(row["avg_frame_rate"]))
    except (KeyError, ValueError, IndexError, ZeroDivisionError) as exc:
        raise ValueError(f"Missing frame count or frame rate in {movie}") from exc


def _samples(root, board, raw_plan, plan, movie):
    path = root / "build/motion_samples.json"
    if not path.is_file() or not movie or not movie.is_file():
        return {}, "缺少影片或实测数据", None
    data = _json(path)
    sha = digest(movie)
    if (data.get("version") != 1 or data.get("board_sha256") != fingerprint(board)
            or data.get("plan_sha256") != fingerprint(raw_plan) or data.get("movie_sha256") != sha):
        return {}, "影片、分镜或检查要求已变更，需重新测量", sha
    frames, fps = _clock(movie)
    if (frames != plan.frames or not math.isclose(fps, plan.fps, rel_tol=1e-6)
            or data.get("frames") != frames or data.get("fps") != plan.fps):
        return {}, "影片和实测数据的帧数或帧率不符", sha
    signals = data.get("signals")
    if not isinstance(signals, dict):
        return {}, "缺少实测数据", sha
    return signals, "", sha


def _inspect(c, signals, frames):
    """No averaging over contacts. Even a single bad frame is significant."""
    findings, coverage = [], {}
    for metric, spec in c.metrics.items():
        values = signals.get(metric) if isinstance(signals, dict) else None
        if not isinstance(values, list) or len(values) != frames:
            findings.append(dict(metric=metric, status="unknown", reason="缺少完整帧序列"))
            continue
        missing, bad = [], []
        for start, stop in spec.ranges:
            for i in range(start, stop):
                value = values[i]
                if type(value) not in (int, float) or not math.isfinite(value):
                    missing.append(i)
                elif (value < spec.limit if metric == "front_clearance" else not 0 <= value <= spec.limit):
                    bad.append(i)
        if not missing:
            worst = min if metric == "front_clearance" else max
            coverage[metric] = dict(count=sum(b - a for a, b in spec.ranges),
                                    worst=worst(worst(values[a:b]) for a, b in spec.ranges),
                                    limit=spec.limit)
        for indices, status, reason in ((bad, "fail", "超出允许范围"), (missing, "unknown", "缺少实测")):
            if indices:
                n = indices[0]
                findings.append(dict(metric=metric, status=status, reason=reason, frame=n,
                                     count=len(indices), value=values[n] if status == "fail" else None,
                                     limit=spec.limit))
    return findings, coverage


def _verdict(rows):
    if not rows:
        return "not_matched"
    return next((state for state in ("fail", "unknown") if any(r["status"] == state for r in rows)), "pass")


def review(root, board, *, movie=None):
    root = Path(root)
    rules = catalog()
    pending = match_shots(board, rules=rules)
    declared = root / "motion_plan.json"
    rows = []
    sha = None
    if not declared.is_file() and (root / "build/motion_samples.json").exists():
        raise ValueError("Found motion samples without motion_plan.json. Restore the shot requirements.")
    if declared.is_file():
        raw = _json(declared)
        plan = Plan.model_validate(raw)
        known = {str(s.get("id", i)) for i, s in enumerate(board.get("shots", []), 1)}
        if len(known) != len(board.get("shots", [])):
            raise ValueError("Motion checks require distinct shot IDs")
        if board.get("fps") and not math.isclose(float(board["fps"]), plan.fps, rel_tol=1e-6):
            raise ValueError("Board and motion plan fps differ")
        signals, reason, sha = _samples(root, board, raw, plan, movie)
        for c in plan.checks:
            if not set(c.shots) <= known:
                raise ValueError(f"Motion check {c.id} references missing shots")
            if reason:
                issues, coverage = [dict(status="unknown", reason=reason)], {}
            else:
                issues, coverage = _inspect(c, signals.get(c.id), plan.frames)
            rows.append(dict(id=c.id, lesson=c.lesson, shots=c.shots, measured=len(coverage) == len(c.metrics),
                             coverage=coverage, status=_verdict(issues) if issues else "pass", findings=issues))
            pending[c.lesson] = [s for s in pending.get(c.lesson, []) if s not in c.shots]
    for key, shots in pending.items():
        if shots:
            rows.append(dict(id=None, lesson=key, shots=shots, status="unknown", measured=False,
                             findings=[dict(status="unknown", reason="分镜提示，需核对画面")]))
    for r in rows:
        lesson = rules[r["lesson"]]
        r.update(title=lesson.title, reuse=lesson.reuse, prevention=lesson.prevention, source=lesson.source)
    return dict(version=1, status=_verdict(rows), checks=rows, board_sha256=fingerprint(board),
                movie=movie.name if movie else None, movie_sha256=sha)


LABELS = {"unknown": "待复核", "fail": "异常", "pass": "实测通过", "not_matched": "未匹配已登记的动作"}


METRIC_NAMES = {
    "joint_gap": "杆端与接头间隙", "length_error": "刚性段杆长误差", "angle_error": "安装角误差（弧度）",
    "front_clearance": "梯前净距", "foot_error": "脚底落点偏差", "parts_changed": "增减的零件数",
    "contact_error": "承重接触距离误差", "anchor_drift": "相对支点的滑移量",
}


def _summary(report):
    lines = ["# 动作检查 · " + LABELS[report["status"]], "",
             report["movie"] or "制作前检查", "",
             "仅核对已登记的动作和时段。分镜提示需看画面，缺少测量的镜头不计为通过。"]
    for row in report["checks"]:
        lines.extend(["", f"## {row['title']} · {LABELS[row['status']]}", "",
                      "涉及镜头 " + "、".join(row["shots"]), "", row["prevention"],
                      "", f"可复用 `{row['reuse']}`　来源 {row['source']}"])
        for metric, values in row.get("coverage", {}).items():
            op = "最低要求" if metric == "front_clearance" else "允许上限"
            measure = "最小" if metric == "front_clearance" else "最大"
            lines.append(f"- {METRIC_NAMES.get(metric, metric)}　{values['count']} 帧，{measure}值 {values['worst']:.5g}，{op} {values['limit']:.5g}")
        for finding in row["findings"]:
            detail = finding.get("metric", "")
            detail = METRIC_NAMES.get(detail, detail)
            if "frame" in finding:
                detail += f"　从第 {finding['frame']} 帧起共 {finding['count']} 帧"
            lines.append(f"- {finding['reason']}　{detail}")
    return "\n".join(lines) + "\n"


def write_checks(root, board, *, movie=None, strict=False, enforce=True, candidate=None, alternate=False):
    """Keep planning separate from final-cut evidence. Never edit the board."""
    root = Path(root)
    report = review(root, board, movie=movie)
    name = "motion_review" if movie else "motion_brief"
    if alternate and movie:
        name = "motion_inspection"
    incomplete = any(r["id"] and r["status"] != "pass" for r in report["checks"])
    if candidate:
        report["movie"] = candidate
        if incomplete:
            # The caller's staging directory expires on return. Preserve an
            # unverified edit separately from the previously delivered cut.
            import shutil
            from tempfile import NamedTemporaryFile

            name = "motion_candidate"
            folder = root / "build"
            folder.mkdir(exist_ok=True)
            with NamedTemporaryFile(dir=folder, delete=False) as tmp, movie.open("rb") as src:
                shutil.copyfileobj(src, tmp)
            report["movie"] = name + ".mp4"
            Path(tmp.name).replace(folder / report["movie"])
    base = root / "build" / name
    report["file"] = f"build/{name}.md"
    save(base.with_suffix(".json"), report)
    md = base.with_suffix(".md")
    if md.is_symlink():
        raise ValueError(f"Refusing symlink {md}")
    md.write_text(_summary(report), encoding="utf-8")
    if (movie and enforce and incomplete) or (strict and report["status"] != "pass"):
        raise ValueError(f"动作检查{LABELS[report['status']]}，见 {md}")
    return report


def prepare(root, board=None):
    """Use the active edit and keep the last delivery report intact."""
    if board is None:
        board = _json(Path(root) / "animation.json")
    report = write_checks(root, board)
    if any(row["lesson"] == "prop_handling" for row in report["checks"]) or (Path(root)/"interaction_plan.json").exists():
        from .v2.prop_preflight import brief

        props = brief(root, board)
        if props and props["unplanned_shots"]:
            print("尚未编排道具交互的候选镜头 " + "、".join(props["unplanned_shots"]), file=sys.stderr)
    if report["checks"]:
        titles = "、".join(r["title"] for r in report["checks"])
        print(f"本次动作检查涵盖{titles}，见 {Path(root) / 'build/motion_brief.md'}", file=sys.stderr)
    return report


def check_project(root, *, video=None, board_path=None, strict=False):
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Missing project {root}")
    alternate = video is not None or board_path is not None
    if board_path is None:
        board_path = next((root / f for f in ("rendered.json", "cinema.json", "animation.json", "storyboard.json")
                           if (root / f).is_file()), None)
        if board_path is None:
            raise ValueError(f"Missing board in {root}")
    board = _json(board_path)
    if video is None and not alternate:
        name = board.get("movie") or "animation_" + board.get("lang", "zh") + ".mp4"
        if not isinstance(name, str) or Path(name).name != name or not name.endswith(".mp4"):
            raise ValueError("Expected a local movie name")
        if (root / name).is_file():
            video = root / name
    elif video is not None and not video.is_file():
        raise ValueError(f"Missing movie {video}")
    return write_checks(root, board, movie=video, strict=strict, alternate=alternate)

