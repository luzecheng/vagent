"""Numerical evidence for rigged shots. Unknowns stay visible to reviewers."""

from __future__ import annotations
import math
from statistics import median
import subprocess

import numpy as np


MANUAL = {
    "character_identity": "核对轮廓、毛毡观感、大小比例及表情变化时的身份稳定性。",
    "interpenetration": "检查梳柄、手掌、尾巴、羽毛和凳子边缘的遮挡或穿插。梳齿网格检测仅覆盖指定的接触帧。",
    "ground_contact": "核查重心、落脚可信度及允许的转身。足底代理点不能代表整只脚。",
    "hand_prop_contact": "检查握力、滑动与交接。握点距离反映绑定精度。",
    "gaze": "确认视线目标容易被观众读懂，侧视、眯眼和斗鸡眼的夸张程度合适。",
    "emotion_intent": "静音观看。检查观众能否说出角色的意图和情绪变化。",
    "motion": "复核急停、缓入、惯性和跨镜头的动作连贯性。",
    "frame_jump": "复核检测到的画面变化，区分闪光、预期切镜和意外突跳。",
    "comedy_hold": "比较三个节奏版本的停顿，判断哪版最能制造期待。",
    "sound_action": "试听拟音与视觉触点的主观同步感，包含动作余音。",
    "composition": "确认角色面部、卷毛和关键道具无遮挡，留意竖屏裁切。",
}


def pixels(movie, frames, cuts=(), flashes=(), *, size=(72, 128)):
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(movie),
            "-map",
            "0:V:0",
            "-vf",
            f"scale={size[0]}:{size[1]}:flags=area,format=gray",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    raster = np.frombuffer(raw, np.uint8).reshape(-1, size[0] * size[1])
    if len(raster) != frames:
        raise ValueError("Decoded frame count differs from the timeline")
    flat = [int(f) for f in np.flatnonzero(raster.std(axis=1) < 6) if f not in flashes]
    deltas = np.abs(np.diff(raster.astype(np.int16), axis=0)).mean(axis=1)
    spikes = [
        int(i + 1)
        for i in np.flatnonzero(deltas > 19)
        if i + 1 not in cuts and i + 1 not in flashes and i not in flashes
    ]
    longest = int(max(np.diff(np.r_[-1, np.flatnonzero(deltas > 0), len(deltas)])))
    if flat or longest > 10:
        raise ValueError(f"Blank or frozen video: {flat[:8]}, longest {longest}")
    return dict(
        decoded=frames,
        unexpected_flat=flat,
        max_identical_thumbnails=longest,
        jump_candidates=spikes,
        threshold_luma=19,
        known_cuts=sorted(cuts),
        flash_window=sorted(flashes),
    )


def bounds(values):
    if not values:
        return None
    return dict(
        samples=len(values),
        min=round(min(values), 5),
        median=round(median(values), 5),
        max=round(max(values), 5),
    )


def rig(rows):
    """Measure supplied poses, in mm and degrees. Never extrapolate to unsampled frames."""
    foot = []
    slips = []
    gaze = []
    gaze_alert = []
    off = []
    speeds = []
    jerks = []
    touch = []
    grips = []
    head = []
    miss = []
    unknown = 0
    intent = []
    intent_count = 0
    for f, r in enumerate(rows):
        if not r:
            unknown += 1
            continue
        sig = r["signals"]
        if "tooth_axis_mm" in r:
            touch.append(r["tooth_axis_mm"])
            if r["head_teeth"]:
                head.append(f)
            if not r["feather_teeth"]:
                miss.append(f)
        if "grip_mm" in r:
            grips.append(r["grip_mm"])
        previous = rows[f - 1] if f else None
        for role, pos in r["feet_mm"].items():
            if role.rsplit("_", 1)[0] in sig.get("airborne", []) or role in sig.get("swing", []):
                continue
            foot.append(pos[2])
            if (
                previous
                and abs(pos[2]) <= 1.5
                and role not in previous["signals"].get("swing", [])
                and role.rsplit("_", 1)[0] not in previous["signals"].get("airborne", [])
            ):
                old = previous["feet_mm"][role]
                if abs(old[2]) <= 1.5 and math.dist(pos[:2], old[:2]) > 1.5:
                    slips.append([f, role, round(math.dist(pos[:2], old[:2]), 2)])
        for role, eyes in r["eyes"].items():
            for eye in eyes:
                if "error_deg" in eye:
                    gaze.append(eye["error_deg"])
                    if eye["error_deg"] > 45:
                        gaze_alert.append([f, role])
                if role in sig.get("visible", []):
                    x, y, z = eye["screen"]
                    if not (0.02 < x < 0.98 and 0.02 < y < 0.98 and z > 0):
                        off.append([f, role])
        if previous:
            speeds.append(math.dist(previous["head"], r["head"]) * 1000)
            if f >= 2 and rows[f - 2]:
                dd = (
                    math.sqrt(
                        sum(
                            (x - 2 * y + z) ** 2
                            for x, y, z in zip(r["head"], previous["head"], rows[f - 2]["head"])
                        )
                    )
                    * 1000
                )
                if dd > 14:
                    jerks.append([f, round(dd, 3)])
        if sig.get("expected"):
            intent_count += 1
            if sig.get("emotion") != sig["expected"]:
                intent.append(f)
    return dict(
        covered_frames=len(rows) - unknown,
        unmeasured_frames=unknown,
        foot_height_mm=bounds(foot),
        planted_slips=slips,
        foot_plane_tolerance_mm=1.5,
        slip_limit_mm_per_frame=1.5,
        gaze_deg=bounds(gaze),
        gaze_over_45=gaze_alert,
        eye_out_of_frame=off,
        head_motion_mm_per_frame=bounds(speeds),
        head_acceleration_over_14mm=jerks,
        grip_mm=bounds(grips),
        tooth_axis_mm=bounds(touch),
        tooth_axes_over_5mm=sum(x > 5 for x in touch),
        head_intersections=head,
        no_tooth_overlap=miss,
        intent_annotation_frames=intent_count,
        annotation_mismatches=intent,
    )


def identity(jobs):
    if not jobs:
        raise ValueError("No asset evidence")
    first = jobs[0]["binding"]
    if not first.get("appearance") or not first.get("digest"):
        raise ValueError("Unverified character identity")
    if any(
        j["binding"]["digest"] != first["digest"] or j["binding"]["appearance"] != first["appearance"]
        for j in jobs
    ):
        raise ValueError("Asset lock or appearance changed between shots")
    return dict(asset_lock=first["digest"], appearance=first["appearance"], jobs_compared=len(jobs))


def review(movie, rows, jobs, label, cuts=(), flashes=()):
    return dict(
        format="vagent.animation-review/2",
        subject=label,
        frames=len(rows),
        evidence=dict(
            asset_identity=identity(jobs), geometry=rig(rows), frames=pixels(movie, len(rows), cuts, flashes)
        ),
        manual_review=[dict(category=k, status="needs_review", evidence=v) for k, v in MANUAL.items()],
    )
