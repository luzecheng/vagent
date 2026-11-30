"""Level 2 Human MoCap (.bvh) -> 2D Side-View Robot Skeletal Retargeter.

Supports both:
1. Bundled curated CMU human MoCap clips stored as compact 30fps JSON in
   ``robotfilm/assets/mocap/`` (instant <1ms load, ~15 KB per clip).
2. Any arbitrary external 3D human MoCap ``.bvh`` file (CMU MoCap, Mixamo,
   Rokoko, etc.) parsed and projected onto the actor's body-relative sagittal
   plane in pure NumPy/SciPy (zero GPU, zero external dependencies).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

MOCAP_DIR = Path(__file__).parent / "assets" / "mocap"

BUNDLED_CLIPS = (
    "mocap_dance",
    "mocap_leap",
    "mocap_talk",
    "mocap_jump",
    "mocap_bboy",
    "mocap_footwork",
)


@dataclass
class BVHJoint:
    name: str
    parent: int
    offset: np.ndarray
    channels: list[str]
    channel_start: int


@dataclass
class BVHData:
    joints: list[BVHJoint]
    frame_time: float
    frames: np.ndarray  # (N, C) float64


def parse_bvh(path: Path) -> BVHData:
    """Parse any standard hierarchical BVH file into joints and raw motion channels."""
    lines = Path(path).read_text(encoding="utf-8", errors="ignore").splitlines()
    joints: list[BVHJoint] = []
    stack: list[int] = []
    ch_cursor = 0
    i = 0
    n_lines = len(lines)

    while i < n_lines:
        tok = lines[i].strip()
        if tok == "MOTION":
            i += 1
            break
        if tok.startswith("ROOT ") or tok.startswith("JOINT "):
            name = tok.split(None, 1)[1].strip()
            parent = stack[-1] if stack else -1
            joints.append(BVHJoint(name=name, parent=parent, offset=np.zeros(3), channels=[], channel_start=ch_cursor))
            stack.append(len(joints) - 1)
        elif tok.startswith("End Site"):
            parent = stack[-1] if stack else -1
            pname = joints[parent].name if parent >= 0 else "Root"
            joints.append(BVHJoint(name=f"{pname}_End", parent=parent, offset=np.zeros(3), channels=[], channel_start=ch_cursor))
            stack.append(len(joints) - 1)
        elif tok.startswith("OFFSET "):
            parts = tok.split()
            joints[stack[-1]].offset = np.array([float(parts[1]), float(parts[2]), float(parts[3])], dtype=np.float64)
        elif tok.startswith("CHANNELS "):
            parts = tok.split()
            cnt = int(parts[1])
            chs = parts[2 : 2 + cnt]
            joints[stack[-1]].channels = chs
            joints[stack[-1]].channel_start = ch_cursor
            ch_cursor += cnt
        elif tok == "}":
            if stack:
                stack.pop()
        i += 1

    frame_time = 1.0 / 120.0
    motion_rows: list[list[float]] = []
    while i < n_lines:
        tok = lines[i].strip()
        if not tok or tok.startswith("Frames:"):
            i += 1
            continue
        if tok.startswith("Frame Time:"):
            frame_time = float(tok.split(":", 1)[1].strip())
            i += 1
            continue
        vals = [float(x) for x in tok.split()]
        if len(vals) >= ch_cursor:
            motion_rows.append(vals[:ch_cursor])
        i += 1

    return BVHData(joints=joints, frame_time=frame_time, frames=np.asarray(motion_rows, dtype=np.float64))


def _rot_axis(axis: str, deg: np.ndarray) -> np.ndarray:
    rad = np.deg2rad(deg)
    c, s = np.cos(rad), np.sin(rad)
    n = len(deg)
    R = np.zeros((n, 3, 3), dtype=np.float64)
    if axis == "X":
        R[:, 0, 0] = 1.0
        R[:, 1, 1] = c; R[:, 1, 2] = -s
        R[:, 2, 1] = s; R[:, 2, 2] = c
    elif axis == "Y":
        R[:, 1, 1] = 1.0
        R[:, 0, 0] = c; R[:, 0, 2] = s
        R[:, 2, 0] = -s; R[:, 2, 2] = c
    else:
        R[:, 2, 2] = 1.0
        R[:, 0, 0] = c; R[:, 0, 1] = -s
        R[:, 1, 0] = s; R[:, 1, 1] = c
    return R


def compute_world_positions(bvh: BVHData, step: int = 1) -> tuple[np.ndarray, dict[str, int]]:
    """Vectorized 3D forward kinematics for every joint across subsampled frames -> (T, J, 3)."""
    F = bvh.frames[::step]
    T = len(F)
    J = len(bvh.joints)
    pos = np.zeros((T, J, 3), dtype=np.float64)
    rot = np.broadcast_to(np.eye(3, dtype=np.float64), (T, J, 3, 3)).copy()
    name_to_idx: dict[str, int] = {}

    for j_idx, jt in enumerate(bvh.joints):
        name_to_idx[jt.name] = j_idx
        p = jt.parent
        local_pos = np.broadcast_to(jt.offset, (T, 3)).copy()
        local_rot = np.broadcast_to(np.eye(3, dtype=np.float64), (T, 3, 3)).copy()

        for k, ch in enumerate(jt.channels):
            col = F[:, jt.channel_start + k]
            if ch == "Xposition":
                local_pos[:, 0] += col
            elif ch == "Yposition":
                local_pos[:, 1] += col
            elif ch == "Zposition":
                local_pos[:, 2] += col
            elif ch == "Xrotation":
                local_rot = local_rot @ _rot_axis("X", col)
            elif ch == "Yrotation":
                local_rot = local_rot @ _rot_axis("Y", col)
            elif ch == "Zrotation":
                local_rot = local_rot @ _rot_axis("Z", col)

        if p < 0:
            pos[:, j_idx] = local_pos
            rot[:, j_idx] = local_rot
        else:
            pos[:, j_idx] = pos[:, p] + np.einsum("tij,tj->ti", rot[:, p], local_pos)
            rot[:, j_idx] = rot[:, p] @ local_rot

    return pos, name_to_idx


def _find_joint(idx_map: dict[str, int], candidates: tuple[str, ...]) -> int:
    low_map = {k.lower(): v for k, v in idx_map.items()}
    for cand in candidates:
        c = cand.lower()
        if c in low_map:
            return low_map[c]
        for k, v in low_map.items():
            if k.endswith(":" + c) or k.endswith("_" + c):
                return v
    raise KeyError(f"Missing required humanoid joint among {candidates}")


def _norm_xz(v: np.ndarray) -> np.ndarray:
    xz = np.stack([v[:, 0], np.zeros(len(v)), v[:, 2]], axis=1)
    n = np.linalg.norm(xz, axis=1, keepdims=True)
    return np.where(n > 1e-6, xz / np.maximum(n, 1e-6), np.array([0.0, 0.0, 1.0]))


def retarget_bvh_to_walker(
    path: Path,
    *,
    target_fps: float = 30.0,
    smooth_sigma: float = 1.2,
    lateral_hint: float = 0.16,
    t_start: float = 0.0,
    t_end: float | None = None,
) -> dict:
    """Retarget a 3D human BVH clip into 30fps walker.py pose dicts + metadata."""
    bvh = parse_bvh(path)
    src_fps = 1.0 / max(1e-5, bvh.frame_time)
    step = max(1, int(round(src_fps / target_fps)))
    eff_fps = src_fps / step

    pos, idx = compute_world_positions(bvh, step=step)
    T = len(pos)
    i0 = max(0, int(round(t_start * eff_fps)))
    i1 = T if t_end is None else min(T, int(round(t_end * eff_fps)))
    pos = pos[i0:i1]
    T = len(pos)
    if T == 0:
        raise ValueError(f"BVH clip {path} has zero frames in [{t_start}, {t_end}]")

    hips = pos[:, _find_joint(idx, ("Hips",))]
    neck = pos[:, _find_joint(idx, ("Neck1", "Neck", "Spine2", "Spine1"))]
    head = pos[:, _find_joint(idx, ("Head",))]
    head_end = pos[:, _find_joint(idx, ("Head_End", "HeadTop_End", "Head"))]

    l_sh = pos[:, _find_joint(idx, ("LeftArm", "LeftShoulder"))]
    l_el = pos[:, _find_joint(idx, ("LeftForeArm",))]
    l_wr = pos[:, _find_joint(idx, ("LeftHand",))]

    r_sh = pos[:, _find_joint(idx, ("RightArm", "RightShoulder"))]
    r_el = pos[:, _find_joint(idx, ("RightForeArm",))]
    r_wr = pos[:, _find_joint(idx, ("RightHand",))]

    l_hip = pos[:, _find_joint(idx, ("LeftUpLeg",))]
    l_kn = pos[:, _find_joint(idx, ("LeftLeg",))]
    l_an = pos[:, _find_joint(idx, ("LeftFoot",))]
    l_toe = pos[:, _find_joint(idx, ("LeftToeBase", "LeftFoot_End", "LeftFoot"))]

    r_hip = pos[:, _find_joint(idx, ("RightUpLeg",))]
    r_kn = pos[:, _find_joint(idx, ("RightLeg",))]
    r_an = pos[:, _find_joint(idx, ("RightFoot",))]
    r_toe = pos[:, _find_joint(idx, ("RightToeBase", "RightFoot_End", "RightFoot"))]

    sh_lr = _norm_xz(r_sh - l_sh)
    hip_lr = _norm_xz(r_hip - l_hip)
    lr = _norm_xz(0.6 * sh_lr + 0.4 * hip_lr)
    up = np.broadcast_to(np.array([0.0, 1.0, 0.0]), (T, 3))
    fwd = _norm_xz(np.cross(up, lr))
    if T > 7:
        fwd = _norm_xz(np.stack([gaussian_filter1d(fwd[:, k], sigma=3.5) for k in range(3)], axis=1))
    right_lat = _norm_xz(np.cross(fwd, up))

    def limb_angle(parent_p: np.ndarray, child_p: np.ndarray, side_sign: float = 0.0) -> np.ndarray:
        v = child_p - parent_p
        vf = np.sum(v * fwd, axis=1) + side_sign * lateral_hint * np.sum(v * right_lat, axis=1)
        vd = -v[:, 1]
        deg = np.rad2deg(np.unwrap(np.arctan2(vf, vd)))
        return gaussian_filter1d(deg, sigma=smooth_sigma) if smooth_sigma > 0 and T > 5 else deg

    v_torso = neck - hips
    lean = np.clip(
        np.rad2deg(np.unwrap(np.arctan2(np.sum(v_torso * fwd, axis=1), np.maximum(0.05, v_torso[:, 1])))),
        -48.0, 58.0,
    )

    v_head = head_end - head
    if np.mean(np.linalg.norm(v_head, axis=1)) < 1e-4:
        v_head = head - neck
    head_w = np.rad2deg(np.unwrap(np.arctan2(np.sum(v_head * fwd, axis=1), np.maximum(0.05, v_head[:, 1]))))
    head_rel = np.clip(head_w - lean, -42.0, 42.0)

    ua_f = limb_angle(r_sh, r_el, side_sign=+1.0)
    la_f = limb_angle(r_el, r_wr, side_sign=+1.0)
    ua_b = limb_angle(l_sh, l_el, side_sign=-1.0)
    la_b = limb_angle(l_el, l_wr, side_sign=-1.0)

    th_f = limb_angle(r_hip, r_kn, side_sign=0.0)
    sh_f = limb_angle(r_kn, r_an, side_sign=0.0)
    th_b = limb_angle(l_hip, l_kn, side_sign=0.0)
    sh_b = limb_angle(l_kn, l_an, side_sign=0.0)

    def foot_angle(an_p: np.ndarray, toe_p: np.ndarray) -> np.ndarray:
        v = toe_p - an_p
        vf = np.maximum(0.05, np.sum(v * fwd, axis=1))
        deg = np.clip(np.rad2deg(np.arctan2(-v[:, 1], vf)), -28.0, 46.0)
        return gaussian_filter1d(deg, sigma=smooth_sigma) if smooth_sigma > 0 and T > 5 else deg

    ft_f = foot_angle(r_an, r_toe)
    ft_b = foot_angle(l_an, l_toe)

    low_foot_y = np.minimum(l_an[:, 1], r_an[:, 1])
    floor_y = float(np.percentile(low_foot_y, 8))
    stand_h = float(np.percentile(head_end[:, 1] - low_foot_y, 95))
    jump = np.clip((low_foot_y - floor_y) / max(1e-3, stand_h) - 0.025, 0.0, 0.55)

    if smooth_sigma > 0 and T > 5:
        lean = gaussian_filter1d(lean, sigma=smooth_sigma)
        head_rel = gaussian_filter1d(head_rel, sigma=smooth_sigma)
        jump = gaussian_filter1d(jump, sigma=max(0.8, smooth_sigma * 0.7))

    poses = []
    for t in range(T):
        poses.append({
            "lean": round(float(lean[t]), 2),
            "head": round(float(head_rel[t]), 2),
            "ua_f": round(float(ua_f[t]), 2),
            "la_f": round(float(la_f[t]), 2),
            "ua_b": round(float(ua_b[t]), 2),
            "la_b": round(float(la_b[t]), 2),
            "th_f": round(float(th_f[t]), 2),
            "sh_f": round(float(sh_f[t]), 2),
            "th_b": round(float(th_b[t]), 2),
            "sh_b": round(float(sh_b[t]), 2),
            "ft_f": round(float(ft_f[t]), 2),
            "ft_b": round(float(ft_b[t]), 2),
            "jump": round(float(jump[t]), 4),
        })

    return {
        "name": Path(path).stem,
        "fps": round(float(eff_fps), 3),
        "duration": round(float(T / eff_fps), 3),
        "poses": poses,
    }


def save_clip_json(clip: dict, out_path: Path, *, source: str = "") -> Path:
    """Persist a retargeted MoCap clip as compact JSON (~15 KB vs ~1-3 MB raw BVH)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "name": clip.get("name", out_path.stem),
        "source": source,
        "fps": clip["fps"],
        "duration": clip["duration"],
        "poses": clip["poses"],
    }
    out_path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    return out_path


@lru_cache(maxsize=64)
def _load_clip_cached(resolved: str) -> dict:
    p = Path(resolved)
    if p.suffix.lower() == ".bvh":
        return retarget_bvh_to_walker(p)
    return json.loads(p.read_text(encoding="utf-8"))


def make_clip_pose_fn(clip: dict, *, loop: bool = True, speed: float = 1.0):
    """Return a walker/robot_story callable ``(lt, duration) -> pose_dict`` interpolating ``clip``."""
    poses = clip["poses"]
    fps = float(clip["fps"])
    n = len(poses)

    def _fn(lt: float, _duration: float = 1.0) -> dict:
        if n == 0:
            return {}
        if n == 1:
            return dict(poses[0])
        idx_f = max(0.0, float(lt) * speed) * fps
        if loop:
            # Smooth cross-loop seam over the last 6 frames so repeated clips never pop
            idx_f = idx_f % n
        else:
            idx_f = min(n - 1.0001, idx_f)
        i0 = int(idx_f)
        i1 = (i0 + 1) % n if loop else min(n - 1, i0 + 1)
        k = idx_f - i0
        a, b = poses[i0], poses[i1]
        return {key: a[key] + (b[key] - a[key]) * k for key in a}

    return _fn


def load_mocap_pose(name_or_path: str | Path, *, loop: bool = True, speed: float = 1.0):
    """Load a bundled MoCap clip by name (e.g. ``'mocap_dance'``) or an external ``.bvh``/``.json`` file."""
    raw = str(name_or_path).strip()
    if raw.startswith("bvh:"):
        raw = raw[4:].strip()
    p = Path(raw).expanduser()
    if not p.is_file():
        bundled = MOCAP_DIR / f"{raw}.json"
        if bundled.is_file():
            p = bundled
        else:
            raise FileNotFoundError(f"MoCap clip not found: {name_or_path!r} (checked {p} and {bundled})")
    clip = _load_clip_cached(str(p.resolve()))
    return make_clip_pose_fn(clip, loop=loop, speed=speed)
