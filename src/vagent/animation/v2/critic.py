"""Critic for silent Blender productions. Only use evidence bound to the reviewed MP4."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

from .checks import MANUAL
from .media import inspect, soundtrack_check
from .project import read

EVIDENCE = {
    "animation_v2_optimized_9s": ("animation_v2_qa_report.json", "slice"),
    "animation_v2_optimized_60s": ("animation_v2_full_qa.json", "film"),
    "animation_v2_episode02": ("animation_v2_episode02_qa.json", "guest"),
}


def findings(report, ledger, limits=(4, 45)):
    """Only a violated geometric or timing constraint is a verified technical issue."""
    from ...qa.critic import Finding

    result = []

    def flag(category, note, frames=(), *, definite=False):
        first = frames[0] if frames else None
        if isinstance(first, list):
            first = first[0]
        if frames:
            note += f"，{len(frames)} 处，首帧 {first}"
        result.append(
            asdict(
                Finding(
                    None if first is None else round(first / 30, 4),
                    None,
                    category,
                    "verified" if definite else "needs_review",
                    note,
                    "high" if definite else "medium",
                    "animation.v2." + category,
                )
            )
        )

    evidence = report["evidence"]
    geo = evidence["geometry"]
    for key, category, note, definite in [
        ("head_intersections", "interpenetration", "梳齿三角面与头部相交", True),
        ("no_tooth_overlap", "hand_prop_contact", "指定接触帧无齿毛网格交叠", True),
        ("planted_slips", "ground_contact", "足底支撑点单帧位移超过阈值", False),
        ("gaze_over_45", "gaze", "眼部朝向与目标夹角超过 45°", False),
        ("annotation_mismatches", "emotion_intent", "表演标签与分镜指令不符", True),
        ("head_acceleration_over_14mm", "motion", "头部二阶差分超过 14 mm", False),
        ("eye_out_of_frame", "composition", "指定入镜眼部离开安全区域", False),
    ]:
        if geo[key]:
            flag(category, note, geo[key], definite=definite)
    if geo["grip_mm"] and geo["grip_mm"]["max"] > 0.2:
        flag("hand_prop_contact", "手掌绑定偏差超过 0.2 mm", definite=True)
    foot = geo["foot_height_mm"]
    if foot and max(abs(foot["min"]), abs(foot["max"])) > geo["foot_plane_tolerance_mm"]:
        flag("ground_contact", "支撑脚底高度超出地平面容差")
    jumps = evidence["frames"]["jump_candidates"]
    if jumps:
        flag("frame_jump", "相邻帧亮度差异常，需复核是否为计划切镜", jumps)
    accept = report.get("acceptance", {})
    for key, valid in accept.get("gates", {}).items():
        if not valid:
            flag("acceptance", f"未达到动作约束 {key}", definite=True)
    for h in report.get("holds", [accept] if "hold_frames" in accept else []):
        if not limits[0] <= h["hold_frames"] <= limits[1]:
            flag("comedy_hold", f"停顿 {h['hold_frames']} 帧，超出建议范围 {limits}")
    offsets = report["spec"]["aac_offset_samples"]
    if not offsets or any(lag is None for lag in offsets.values()):
        flag("sound_action", "部分音频窗口缺少可相关的信号")
    if any(abs(lag) > 48 for lag in offsets.values() if lag is not None):
        flag("sound_action", "音轨偏差大于 1 ms", definite=True)
    errors = [
        cue["frame"]
        for cue in ledger["cues"]
        if not 0 <= cue["frame"] < report["frames"]
        or abs(cue["sample"] - cue["frame"] * 1600) > (800 if cue.get("archived") else 0)
    ]
    schedule = {(c["sound"], c["frame"]) for c in ledger["cues"]}
    errors += [f for name, f in accept.get("sound_frames", {}).items() if (name, f) not in schedule]
    if errors:
        flag("sound_action", "动作事件与混音采样位置不一致", sorted(set(errors)), definite=True)
    return result


def critique(folder: Path, video: Path | None):
    folder = Path(folder).resolve()
    board = read(folder)
    movie = (video or folder / board.movie).resolve()
    if movie.parent != folder or movie.stem not in EVIDENCE or movie.suffix != ".mp4":
        raise ValueError("Select a reviewed V2 episode or the 9 s optimized study in this folder")
    filename, phase = EVIDENCE[movie.stem]
    report = json.loads((folder / filename).read_text())
    spec = inspect(movie, report["frames"])
    if (
        report["format"] != "vagent.animation-review/2"
        or spec["sha256"] != report["spec"]["sha256"]
        or report["evidence"]["asset_identity"]["asset_lock"] != board.asset_lock
        or report["frames"] != report["evidence"]["frames"]["decoded"]
    ):
        raise ValueError("Stale QA report, film or asset lock. Rebuild this phase before reviewing.")
    base = folder / "build" / phase
    from .cache import digest

    if "mix_sha256" in report and report["mix_sha256"] != digest(base / "mix.wav"):
        raise ValueError("Mix changed since review")
    ledger = json.loads((base / "sound.json").read_text())
    if ledger["samples"] != report["frames"] * 1600:
        raise ValueError("Mix duration differs from animation")
    times = [int(f) for f in report["spec"]["aac_offset_samples"]]
    offsets = soundtrack_check(movie, base / "mix.wav", times)
    if offsets != report["spec"]["aac_offset_samples"]:
        raise ValueError("Audio evidence no longer matches encoded film")
    data = report["evidence"]
    checks = dict(
        video_duration_s=spec["duration"],
        checks_run=list(MANUAL),
        sha256=spec["sha256"],
        aac_offset_samples=offsets,
        **data,
    )
    return dict(
        schema_version="animation-critic/2",
        mode="read_only",
        video=str(movie),
        language="zxx",
        inputs=dict(evidence=filename),
        deterministic_checks=checks,
        findings=findings(report, ledger),
        unverified_judgments=report["manual_review"],
        limitations=[
            "未调用视觉模型。身份指纹在装载时测量，动作测量仅覆盖重算镜头或独立探针。",
            "足底、视线和接触采用代理测量，镜头内其余表面和遮挡需目检。音频互相关验证转码偏移。",
        ],
    )


def markdown(report):
    evidence = report["deterministic_checks"]
    geo = evidence["geometry"]
    lines = [
        "# 无对白动画审片记录",
        "",
        f"影片 `{Path(report['video']).name}`",
        f"解码 {evidence['frames']['decoded']} 帧，测量绑定 {geo['covered_frames']} 帧，"
        f"另有 {geo['unmeasured_frames']} 帧无绑定测量。",
        "",
        "## 自动检查和待核实信号",
        "",
    ]
    for f in report["findings"]:
        lines.append(f"- {f['status']} · {f['category']} · {f['evidence']}")
    if not report["findings"]:
        lines.append("在本次测量范围内未触发数值告警。")
    lines.extend(["", "## 仍需视觉或人工判断", ""])
    lines.extend(f"- [ ] {r['category']} · {r['evidence']}" for r in report["unverified_judgments"])
    return "\n".join(lines + ["", *report["limitations"], ""])
