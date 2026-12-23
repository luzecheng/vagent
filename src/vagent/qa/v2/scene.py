"""Offline scene evidence. The caller binds the reviewed MP4/board pair first.

Capture rows are evaluated transforms or projections, *not* proof of final
visibility. A cue ledger represents scheduling, never an audible onset.
"""
from __future__ import annotations

import hashlib
import json
import math
from itertools import groupby
from pathlib import Path

from ...animation.v2.cache import fingerprint


def _sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _ranges(indices):
    for _, group in groupby(enumerate(sorted(set(indices))), lambda pair: pair[1] - pair[0]):
        frames = [n for _, n in group]
        yield frames[0], frames[-1] + 1


def _flatten(name, value):
    if _number(value):
        yield name, value
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _flatten(f"{name}.{i}", v)
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _flatten(f"{name}.{k}", v)


def _curves(rows, *, projections=False):
    # Do not turn annotations, shot labels or missing measurements into actions.
    signals = {}
    for i, row in enumerate(rows):
        if not row:
            continue
        for name, value in row.items():
            if name in {"frame", "id", "signals"}:
                continue
            for key, n in _flatten(name, value):
                if key not in signals:
                    signals[key] = [None] * len(rows)
                signals[key][i] = n
            # Cinema's remaining top-level triples are camera-space points.
            if (projections and name not in {"eye", "lead", "guest", "camera_xyz"}
                    and isinstance(value, list) and len(value) == 3 and all(map(_number, value))):
                key = name + ".in_frame"
                x, y, depth = value
                if key not in signals:
                    signals[key] = [None] * len(rows)
                signals[key][i] = int(0 <= x <= 1 and 0 <= y <= 1 and depth > 0)
    return signals


class _Scene:
    def __init__(self, root, board):
        self.root = Path(root).resolve()
        self.board = board
        self.signals = {}
        self.findings = []
        self.coverage = {"pose_frames": 0, "signal_sources": {}, "sha256": {}}

    def result(self):
        return dict(signals=self.signals, findings=self.findings, coverage=self.coverage)

    def path(self, name):
        p = self.root / name
        if not p.is_relative_to(self.root) or p.resolve() != p or ".." in Path(name).parts:
            raise ValueError("Redirected evidence path")
        return p

    def read(self, name, expected=None):
        raw = self.path(name).read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        self.coverage["sha256"][name] = sha
        if expected is not None and sha != expected:
            raise ValueError(f"{name} digest mismatch")
        return json.loads(raw)

    def add(self, category, kind, verdict, expected, observed, artifact, suggestion,
            start=None, stop=None, **details):
        self.findings.append(dict(
            category=category, type=kind, verdict=verdict, expected=expected, observed=observed,
            start_frame=start, end_frame_exclusive=stop,
            evidence=[dict(artifact=artifact, **details)], repair_suggestion=suggestion,
        ))

    def capture(self, curves, source):
        if self.signals.keys() & curves.keys():
            raise ValueError("Conflicting signal names")
        self.signals.update(curves)
        self.coverage["signal_sources"].update(dict.fromkeys(curves, source))

    def interactions(self, report):
        from .prop_preflight import PLAN, REPORT, SAMPLES, bound_checks

        if not any((self.root / f).exists() for f in (PLAN, "build/" + REPORT, "build/" + SAMPLES)):
            return
        phases, issues = bound_checks(self.root, self.board, report.get("source_sha256"))
        self.coverage["interaction_phases"] = phases
        for issue in issues:
            item = dict(issue)
            item["evidence"] = [dict(issue["evidence"][0], source="build/" + SAMPLES)]
            self.findings.append(item)
        if not issues:
            self.add("action", "prop_interaction", "pass", "已声明的角色道具交互满足约束",
                     f"重新计算了 {len(phases)} 个阶段", "build/" + REPORT, "")

    def attempt(self, kind, artifact, check):
        try:
            check()
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
            absent = isinstance(exc, FileNotFoundError)
            self.add("technical", kind, "unknown" if absent else "error",
                     "证据齐全、格式正确且与当前版本匹配",
                     "缺少测量文件" if absent else f"{type(exc).__name__}: {exc}"[:230],
                     artifact, "核对拍摄版本与哈希，重新导出缺失或失效的测量。")

    def assets(self):
        library = self.path("library")
        lock = self.board.get("asset_lock")
        if lock and self.path("library/assets.lock.json").is_file():
            from ...animation.v2.assets import verify
            try:
                assets = verify(library, lock)
            except ValueError:
                self.add("character", "asset_lock", "fail", "资产库与分镜锁匹配", "资产校验失败",
                         "library/assets.lock.json", "恢复锁定的资产库并核对角色绑定。")
                return
            self.coverage["verified_asset_lock"] = assets["digest"]
        elif lock:
            self.add("character", "asset_lock", "unknown", "可独立核实公共资产版本",
                     "本项目未内嵌完整资产库，分镜锁只声明了版本", "rendered.json",
                     "提供锁定的资产库复核模型。")
        for manifest in sorted(library.glob("*/character.json")):
            relative = manifest.relative_to(self.root)
            info = self.read(str(relative))
            name = info.get("model", manifest.parent.name + ".blend")
            if not name or Path(name).name != name:
                raise ValueError("Invalid model name")
            model = self.path(relative.with_name(name))
            actual = _sha(model)
            self.coverage["sha256"][str(model.relative_to(self.root))] = actual
            self.add("character", "character_model", "pass" if actual == info["sha256"] else "fail",
                     "角色模型与本地登记摘要一致", f"{info['id']} 的模型摘要核验，仅覆盖资产文件",
                     str(relative), "恢复登记版本或重新确认资产变更。", sha256=actual,
                     expected_sha256=info["sha256"])

    def cinema(self, report):
        from ...animation.cinema_ep2.publish import film_key

        take = self.read("build/take.json")
        scene_key = take.get("scene_key", take.get("camera_key"))
        if not scene_key or film_key(self.board) != scene_key:
            raise ValueError("Shot clock or scene configuration changed")
        if report.get("board_key") and report["board_key"] != fingerprint(self.board):
            raise ValueError("Review and storyboard differ")
        sources = [k for k in take if k.endswith(".blend")]
        if not sources and take.get("scene_sha256"):
            sources = [p.name for p in self.root.glob("*.blend")]
        if len(sources) != 1:
            raise ValueError("Expected one identified Blender scene")
        scene = sources[0]
        digest = _sha(self.path(scene))
        if digest != take.get(scene, take.get("scene_sha256")) or digest != report.get("source_sha256"):
            raise ValueError("Scene does not match take and review")
        self.coverage["sha256"][scene] = digest
        poses = "build/poses.json"
        pose_digest = take.get(poses, take.get("pose_sha256"))
        if not pose_digest:
            raise ValueError("Missing pose digest")
        rows = self.read(poses, pose_digest)
        frames = report["frames"]
        fps = self.board["fps"]
        if (len(rows) != frames or frames != round(self.board["duration"] * fps)
                or report.get("fps", fps) != fps):
            raise ValueError("Different capture and release clocks")
        shots = self.board["shots"]
        starts = [round(s["start"] * fps) for s in shots] + [frames]
        if not shots or starts[0] != 0 or starts != sorted(set(starts)):
            raise ValueError("Invalid shot boundaries")
        for shot, start, stop in zip(shots, starts, starts[1:]):
            for i in range(start, stop):
                if rows[i]["frame"] != i or rows[i]["id"] != shot["id"]:
                    raise ValueError(f"Missing or reordered pose at {i}")
        self.coverage.update(frames=frames, pose_frames=frames,
                             projection_scope="main camera centres before compositing")
        self.capture(_curves(rows, projections=True), poses)
        self.attempt("rig_readback", "build/readback.json",
                     lambda: self.readback(take, report))
        if "build/support.json" in take or "support_check" in report.get("rig", {}):
            self.attempt("floor_evidence", "build/support.json", lambda: self.support(take, frames))

    def readback(self, take, report):
        source = "build/readback.json"
        if not take.get(source):
            self.add("action", "rig_readback", "unknown", "回读数据具备版本绑定",
                     "本次拍摄清单未绑定回读文件", source, "导出带摘要的回读测量。")
            return
        data = self.read(source, take[source])
        if data != report["rig"]["readback"] or data["frames"] != report["frames"]:
            raise ValueError("Readback summary differs from reviewed take")
        error = data["max_position_error_mm"]
        if not _number(error) or error < 0 or data["samples"] <= 0:
            raise ValueError("Invalid readback probe")
        self.coverage.update(readback_samples=data["samples"], readback_frames=data["frames"])
        self.add("action", "rig_readback", "fail" if error > 0.1 else "pass",
                 "回读位置最大误差不超过 0.1 mm", f"{data['samples']} 个探针，最大误差 {error:.6g} mm",
                 source, "核对绑定和烘焙后的场景。", pointer="/max_position_error_mm")
        for key, scope in data.items():
            if not isinstance(scope, dict) or "max_penetration_mm" not in scope:
                continue
            ranges = scope["ranges"]
            threshold, maximum = scope["threshold_mm"], scope["max_penetration_mm"]
            if (scope["frames"] != data["frames"] or not _number(maximum) or not _number(threshold)
                    or threshold < 0 or maximum < 0 or bool(ranges) != (maximum > threshold)
                    or any(type(n) != int for pair in ranges for n in pair)
                    or any(not 0 <= lo <= hi < data["frames"] for lo, hi in ranges)
                    or any(a[1] >= b[0] for a, b in zip(ranges, ranges[1:]))
                    or sum(hi - lo + 1 for lo, hi in ranges) != scope["warning_frames"]):
                raise ValueError("Inconsistent penetration intervals")
            for lo, hi in ranges or [(0, data["frames"] - 1)]:
                self.add("action", "surface_penetration", "fail" if ranges else "pass",
                         f"指定网格采样穿透深度不超过 {threshold} mm",
                         f"{key} 全段最大穿透 {maximum} mm。未测毛发和遮挡。", source,
                         "检查支撑面与肢体路径，并追踪插值至相邻帧。", lo, hi + 1,
                         pointer=f"/{key}", scope=scope.get("scope"), threshold_mm=threshold,
                         peak_mm=maximum)

    def support(self, take, frames):
        source = "build/support.json"
        if not take.get(source):
            self.add("action", "floor_penetration", "unknown", "地面检查绑定到当前场景",
                     "仅有历史摘要，未绑定地面测量文件", "review.json", "补充带哈希的地面检查记录。")
            return
        rows = self.read(source, take[source])
        if not isinstance(rows, list):
            raise ValueError("Missing floor measurements")
        failures = {}
        for n, depths in rows:
            if (type(n) != int or not 0 <= n < frames or n in failures or not depths
                    or not all(_number(d) for d in depths.values())):
                raise ValueError("Invalid floor measurement")
            failures[n] = depths
        self.coverage["floor_warning_frames"] = len(failures)
        for start, stop in _ranges(failures):
            self.add("action", "floor_penetration", "fail", "基础网格通过地面支撑检查",
                     f"{stop-start} 帧低于地面容差", source, "修正支撑脚或身体与地面的接触。",
                     start, stop, first=failures[start])

    def cues(self, report):
        source = "build/sound.json"
        data = self.read(source)
        if report.get("sound") is None:
            self.add("rhythm", "cue_clock", "unknown", "音效清单与影片版本绑定",
                     "历史报告未绑定音效清单", source, "核对混音和事件清单。")
            return
        if data != report["sound"]:
            raise ValueError("Cue manifest changed after review")
        rate, fps, frames = data["sample_rate"], self.board["fps"], report["frames"]
        if rate <= 0 or fps <= 0 or data["samples"] != round(frames * rate / fps):
            raise ValueError("Different capture and audio clocks")
        events = data["cues"]
        tracks = {}
        for i, cue in enumerate(events):
            sample = cue["sample"]
            frame = cue.get("frame", round(cue.get("time", 0) * fps))
            if type(frame) != int or not 0 <= frame < frames or type(sample) != int:
                raise ValueError(f"Invalid cue {i}")
            # Exact frame-based clocks and sub-frame timed ledgers coexist.
            expected = frame / fps if "frame" in cue else cue["time"]
            if (not 0 <= sample < data["samples"] or abs(sample - expected * rate) > 0.5
                    or abs(sample * fps / rate - frame) > 0.5):
                self.add("rhythm", "cue_clock", "fail", "音效帧位与采样位置一致",
                         f"第 {frame} 帧与采样点 {sample} 不符", source, "核对音效时间基与剪辑偏移。",
                         frame, frame + 1, pointer=f"/cues/{i}")
                return
            key = cue["sound"] + ".cue"
            if key not in tracks:
                tracks[key] = [0] * frames
            tracks[key][frame] = 1
        self.capture(tracks, source)
        self.coverage.update(cue_count=len(events), cue_scope="schedule only, not measured onsets")

    def animation(self):
        from ...animation.v2 import checks
        from ...animation.v2.critic import EVIDENCE

        movie = self.board["movie"]
        if not movie.endswith(".mp4") or Path(movie).name != movie:
            raise ValueError("Expected a local film")
        name, phase = EVIDENCE[Path(movie).stem]
        report = self.read(name)
        if report["format"] != "vagent.animation-review/2":
            raise ValueError("Unexpected animation review")
        evidence = report["evidence"]
        frame_count, geo = report["frames"], evidence["geometry"]
        if (evidence["frames"]["decoded"] != frame_count
                or geo["covered_frames"] + geo["unmeasured_frames"] != frame_count):
            raise ValueError("Inconsistent animation coverage")
        self.coverage.update(frames=frame_count, historical_rig_frames=geo["covered_frames"],
                             historical_unmeasured_frames=geo["unmeasured_frames"])
        directory = "build/" + phase + "/"
        jobs = self.read(directory + ("jobs.json" if phase == "film" else "job.json"))
        if "job_key" in report or report.get("measurements_sha256"):
            if (not isinstance(jobs, dict) or not report.get("job_key")
                    or jobs.get("key") != report["job_key"]):
                raise ValueError("Animation job does not match reviewed measurements")
            self.coverage["verified_job"] = report["job_key"]
        try:
            identity = checks.identity(jobs if isinstance(jobs, list) else [jobs])
            matches = identity == evidence["asset_identity"] and identity["asset_lock"] == self.board["asset_lock"]
        except ValueError:
            matches = False
        self.add("character", "asset_binding", "pass" if matches else "fail",
                 "各镜头绑定和外观指纹与发布记录一致", "绑定指纹一致" if matches else "绑定指纹不一致",
                 name, "核对资产锁、模型和镜头绑定。", pointer="/evidence/asset_identity")
        if not matches:
            return
        if report.get("measurements_sha256"):
            source = directory + "measurements.json"
            rows = self.read(source, report["measurements_sha256"])
            if len(rows) != frame_count or checks.rig(rows) != geo:
                raise ValueError("Measurements differ from release geometry")
            self.capture(_curves(rows), source)
            self.coverage["pose_frames"] = geo["covered_frames"]
        else:
            self.add("action", "pose_evidence", "unknown", "逐帧测量已绑定",
                     f"仅复用报告摘要，覆盖 {geo['covered_frames']}/{frame_count} 帧",
                     name, "补齐逐帧测量摘要与未测区间。")
        for key, kind, verdict in (
            ("head_intersections", "surface_penetration", "fail"),
            ("no_tooth_overlap", "contact_missing", "fail"),
            ("planted_slips", "foot_slip", "needs_review"),
            ("head_acceleration_over_14mm", "motion_jump", "needs_review"),
            ("gaze_over_45", "gaze", "needs_review"),
            ("eye_out_of_frame", "framing", "needs_review"),
        ):
            for first, end in _ranges(r[0] if isinstance(r, list) else r for r in geo.get(key, [])):
                self.add("action", kind, verdict, "绑定测量满足原生产门禁", f"原报告记录 {key}",
                         name, "复查对应帧的绑定、接触与成片。", first, end,
                         pointer="/evidence/geometry/" + key, source_kind="historical_summary")


def inspect_scene(root: Path, board: dict, *, trusted: bool) -> dict:
    """Inspect a caller-verified delivery. Never execute scripts in the project."""
    scene = _Scene(root, board)
    kind = board.get("format")
    if kind not in ("vagent.cinema.episode/1", "vagent.animation/2"):
        return scene.result()
    if not trusted:
        scene.add("technical", "scene_evidence", "unknown", "场景证据与当前成片绑定",
                  "版本未核实，忽略历史测量", "review.json", "核对成片、分镜和验收报告摘要。")
        return scene.result()
    scene.attempt("asset_evidence", "library", scene.assets)
    if kind == "vagent.animation/2":
        scene.attempt("scene_evidence", "review.json", scene.animation)
    else:
        def inspect_cinema():
            report = scene.read("review.json")
            scene.attempt("pose_evidence", "build/take.json", lambda: scene.cinema(report))
            scene.attempt("prop_evidence", "build/interaction_preflight.json", lambda: scene.interactions(report))
            scene.attempt("cue_evidence", "build/sound.json", lambda: scene.cues(report))

        scene.attempt("scene_evidence", "review.json", inspect_cinema)
    return scene.result()
