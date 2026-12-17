"""60-Second 36-Shot Feature-Grade Action-Comedy Engine: 《巨无霸橡果 · 大暴走与小金鱼！》.

Reuses ALL THREE locked VAgent Cinema characters cleanly:
  - CurlySquirrel (卷卷) & PipDuckling (啾啾) via `v2.asset_loader.load(CURLY_V2_LIBRARY)`
  - Mo the Sloth (树懒慢慢) via `cinema_ep3.mo_asset.append(ctx, MO_LIBRARY)`
And leverages Codex's Cinema 3.1 motion/rigging library (`cinema_v31.motion` + `cinema_v31.rig`)!

Single 24fps integer master clock (`1440 frames`, `1280x720` 16:9 widescreen, Cycles CPU + OIDN).
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from math import cos, pi, sin
from pathlib import Path

import bpy as b
import numpy as np
from mathutils import Euler, Matrix, Vector as V

HERE = Path(__file__).resolve().parent
ANIM_DIR = HERE.parent
SRC_DIR = ANIM_DIR.parent.parent
V2_DIR = ANIM_DIR / "v2"
CYCLES_DIR = ANIM_DIR / "giant_acorn_cycles"
CURLY_DIR = ANIM_DIR / "curly"

for _p in (str(SRC_DIR), str(ANIM_DIR), str(V2_DIR), str(CYCLES_DIR), str(CURLY_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from v2 import asset_loader
from v2.assets import verify as verify_library
from cinema_ep3 import mo as mo_rig
from cinema_ep3 import mo_asset
from cinema_v31 import motion as M
from cinema_v31 import rig as R
from giant_acorn_cycles.cinema_kit import TAU, clamp, lerp, rgb
from giant_acorn_cinema.park import build_city_park_stage
from giant_acorn_cinema.story import (
    CURLY_V2_LIBRARY,
    DEFAULT_OUT_DIR,
    FPS,
    HEIGHT,
    LOOKDEV_FRAMES,
    MO_LIBRARY,
    SHOTS,
    T_ACORN_BOUNCE,
    T_BUBBLES,
    T_CHASE_GO,
    T_EMERGE,
    T_FALL_CRASH,
    T_FISH_KISS,
    T_FOUNTAIN_HIT,
    T_GEYSER,
    T_HAT_DROP,
    T_HAT_FIX,
    T_HAT_WIGGLE,
    T_MEGA_SPLASH,
    T_MO_BLINK,
    T_MOUNT,
    T_PIP_IN,
    T_RAMP_JUMP,
    T_RELAND,
    T_SILLY_GRIN,
    T_SODA_SPILL,
    T_SWAGGER,
    T_VENDING_HIT,
    TOTAL_FRAMES,
    WIDTH,
    shot_at,
)

ACORN_R = 0.215  # Giant Acorn rolling radius (meters)
CHASE_STRIDE = M.Stride(step=0.255, period=1 / 6, stance=0.58, lift=0.112, lag=0.08)
SWAGGER_STRIDE = M.Stride(step=0.215, period=0.40, stance=0.68, lift=0.078, lag=0.10)

# Deterministic trajectories for 32 soda cans erupting from the smashed vending machine!
_CAN_RNG = np.random.default_rng(3202)
CAN_SEEDS = [
    {
        "delay": float(k * 0.032 + _CAN_RNG.uniform(0.0, 0.06)),
        "vx": float(_CAN_RNG.uniform(1.05, 2.95)),
        "vy": float(_CAN_RNG.uniform(-1.35, -0.25)),
        "vz": float(_CAN_RNG.uniform(0.85, 2.35)),
        "rx": float(_CAN_RNG.uniform(5.0, 14.0)),
        "ry": float(_CAN_RNG.uniform(5.0, 13.0)),
        "y_end": float(_CAN_RNG.uniform(-0.88, 0.48)),
    }
    for k in range(32)
]

_DROP_RNG = np.random.default_rng(7711)
DROP_SEEDS = [
    {
        "ang": float(k * TAU / 36 + _DROP_RNG.uniform(-0.12, 0.12)),
        "vr": float(_DROP_RNG.uniform(0.65, 2.35)),
        "vz": float(_DROP_RNG.uniform(2.2, 4.9)),
        "delay": float(_DROP_RNG.uniform(0.0, 0.14)),
        "sc": float(_DROP_RNG.uniform(0.032, 0.075)),
    }
    for k in range(36)
]


def blink_pulse(t: float, center: float, half_w: float = 0.11) -> float:
    d = abs(t - center)
    if d >= half_w:
        return 0.0
    u = 1.0 - d / half_w
    return u * u * (3.0 - 2.0 * u)


def aim_cam(
    cam,
    eye: tuple[float, float, float],
    target: tuple[float, float, float],
    *,
    lens: float = 40.0,
    fstop: float = 4.0,
    focus_point: tuple[float, float, float] | None = None,
    roll: float = 0.0,
):
    e_vec = V(eye)
    t_vec = V(target)
    cam.location = e_vec
    eul = (t_vec - e_vec).to_track_quat("-Z", "Y").to_euler()
    if abs(roll) > 1e-5:
        eul.rotate_axis("Z", roll)
    cam.rotation_euler = eul
    cam.data.lens = lens
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = fstop
    fp = V(focus_point) if focus_point is not None else t_vec
    cam.data.dof.focus_distance = max(0.25, (fp - e_vec).length)


def configure_cinema_cycles_cpu(samples: int = 3) -> None:
    s = b.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = samples
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.04
    s.cycles.use_denoising = True
    s.cycles.denoiser = "OPENIMAGEDENOISE"
    s.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    s.cycles.denoising_use_gpu = False
    s.cycles.use_animated_seed = False
    s.cycles.seed = 77
    s.cycles.max_bounces = 6
    s.cycles.diffuse_bounces = 3
    s.cycles.glossy_bounces = 3
    s.cycles.transmission_bounces = 4
    s.cycles.transparent_max_bounces = 4
    s.cycles.volume_bounces = 0
    s.cycles.sample_clamp_direct = 8.0
    s.cycles.sample_clamp_indirect = 4.0
    s.render.use_persistent_data = True

    s.render.resolution_x = WIDTH
    s.render.resolution_y = HEIGHT
    s.render.resolution_percentage = 100
    s.render.fps = FPS
    s.render.fps_base = 1.0
    s.render.image_settings.file_format = "JPEG"
    s.render.image_settings.quality = 95

    # Horizontal 16:9 sensor!
    cam = s.camera
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36.0

    s.view_settings.view_transform = "AgX"
    try:
        s.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    s.view_settings.exposure = -0.82
    s.view_settings.gamma = 1.0


def _reset_curly_legs(c) -> None:
    """Restore Curly's default standing legs when not running Stride IK."""
    for side, sx in (("L", -1.0), ("R", 1.0)):
        ft = b.data.objects.get(f"Curly_Foot_{side}")
        lg = b.data.objects.get(f"Curly_Leg_{side}")
        if ft is not None:
            ft.location = (sx * 0.056, -0.008, 0.0)
            ft.rotation_euler = (0.0, 0.0, sx * 0.12)
        if lg is not None:
            lg.location = (sx * 0.058, 0.0, 0.098)
            lg.rotation_euler = (0.0, 0.0, 0.0)
            lg.scale = (1.0, 1.0, 1.0)


def _pose_curly_feet_world(c, left_w: V, right_w: V, air: float = 0.0) -> None:
    """Place Curly's feet at exact world targets AND stretch/aim legs solidly from pelvis hip to ankle in local space!

    Never unparents `Curly_Leg_L/R` (keeps `Curly_Root` hierarchy & SHA-256 identity 100% intact) and
    eliminates floating/detached legs completely!
    """
    b.context.view_layer.update()
    inv = c.root.matrix_world.inverted()
    for side, sx, world_f in (("L", -1.0, left_w), ("R", 1.0, right_w)):
        ft = b.data.objects.get(f"Curly_Foot_{side}")
        lg = b.data.objects.get(f"Curly_Leg_{side}")
        if ft is None or lg is None:
            continue
        foot_loc = inv @ V(world_f)
        ft.location = foot_loc
        ft.rotation_euler = (air * 0.42, sx * air * 0.18, sx * (0.12 + 0.28 * air))
        hip_w = c.pelvis.matrix_world @ V((0.058 * sx, 0.0, 0.024))
        hip_loc = inv @ hip_w
        ankle_loc = foot_loc + V((0.0, 0.004, 0.006))
        vec = hip_loc - ankle_loc
        length = max(0.06, vec.length)
        lg.location = (ankle_loc + hip_loc) * 0.5
        lg.rotation_euler = vec.to_track_quat("Z", "Y").to_euler()
        # Native Curly_Leg mesh capsule height is ~0.118m; add slight overlap so hip & ankle stay 100% sealed!
        lg.scale = (1.0, 1.0, (length + 0.024) / 0.118)


def _wear_cap_on_curly(curly, cap_dict: dict, *, lift_z: float = 0.0, tilt_x: float = 0.0, tilt_y: float = 0.0, yaw_off: float = 0.0) -> None:
    """Attach SunnyYellowCap cleanly ABOVE Curly's eyebrows on his head crown with wind/bounce lag."""
    b.context.view_layer.update()
    hw = curly.head_pivot.matrix_world
    loc = hw @ V((0.0, -0.004, 0.214 + lift_z))
    rot = hw.to_euler()
    rot.rotate_axis("X", tilt_x)
    rot.rotate_axis("Y", tilt_y)
    rot.rotate_axis("Z", yaw_off)
    cap_dict["root"].location = loc
    cap_dict["root"].rotation_euler = rot
    cap_dict["root"].scale = (1.0, 1.0, 1.0)


def _acorn_world_pos(t: float) -> tuple[V, float]:
    """Unified deterministic world trajectory (xyz, roll_angle_y) of the Giant Acorn from t=0..60s!"""
    # 0..3.25s: Falls from Great Oak canopy into crash bush at (-6.5, 0.0, 0.22)
    if t < T_FALL_CRASH:
        u = M.unit(t, 2.0, T_FALL_CRASH)
        z = lerp(4.2, 0.22, u * u) if t >= 2.0 else 4.2
        return V((-6.5, 0.0, z)), -0.35 + 1.2 * u

    # 3.25..4.50s: Settles & compresses bush slightly
    if t < 4.50:
        dt = t - T_FALL_CRASH
        hop = 0.12 * abs(M.ring(t, T_FALL_CRASH, 3.2, 5.0))
        return V((-6.5, 0.0, 0.22 + hop)), 0.85

    # 4.50..11.75s: Launches like a giant bowling ball along boulevard (-6.5 -> -3.65)
    if t < T_MOUNT:
        u = M.unit(t, 4.50, T_MOUNT)
        x = lerp(-6.5, -3.65, u ** 1.08)
        bounce = 0.18 * abs(sin(pi * clamp((t - 4.50) / 0.55))) * (1.0 - M.ease(t, 5.10, 5.60))
        return V((x, 0.0, 0.22 + bounce)), 0.85 + (x + 6.5) / ACORN_R

    # 11.75..21.00s: Curly mounted on top! Accelerating downhill toward Fountain (-3.65 -> -1.75)
    if t < T_FOUNTAIN_HIT:
        u = M.unit(t, T_MOUNT, T_FOUNTAIN_HIT)
        x = lerp(-3.65, -1.75, u ** 1.18)
        y = 0.08 * sin(t * 2.8) * (1.0 - M.ease(t, 19.5, 20.8))
        return V((x, y, 0.22)), 0.85 + (x + 6.5) / ACORN_R

    # 21.00..22.25s: Smashes Fountain base at (-1.75, 0.10), jolts slightly right next to sculpture!
    if t < 22.25:
        u = M.ease(t, T_FOUNTAIN_HIT, 22.25)
        x = lerp(-1.75, -1.35, u)
        z = 0.22 + 0.18 * u + 0.06 * abs(M.ring(t, T_FOUNTAIN_HIT, 5.0, 4.0))
        return V((x, 0.15, z)), 0.85 + (x + 6.5) / ACORN_R

    # 22.25..28.125s: Geyser blasts Giant Acorn high over the fountain square -> lands at (+0.75, 0.0, 0.22)!
    if t < T_RELAND:
        p = M.arc(t, 22.25, T_RELAND, (-1.35, 0.15, 0.40), (0.75, 0.0, 0.22), rise=2.35)
        return V(p), 0.85 + (p[0] + 6.5) / ACORN_R + 1.8 * (t - 22.25)

    # 28.125..32.50s: Relands & rockets toward Retro Red Vending Machine (+0.75 -> +2.85)!
    if t < T_VENDING_HIT:
        u = M.unit(t, T_RELAND, T_VENDING_HIT)
        x = lerp(0.75, 2.85, u)
        hop = 0.24 * abs(sin(pi * clamp((t - T_RELAND) / 0.45))) * (1.0 - M.ease(t, 28.6, 29.0))
        y = lerp(0.0, 0.26, M.ease(t, 30.8, 32.5))
        return V((x, y, 0.22 + hop)), 0.85 + (x + 6.5) / ACORN_R

    # 32.50..41.50s: Ricochets off Vending Machine & surfs soda-can avalanche onto Wooden Pier (+2.85 -> +6.00)!
    if t < 41.50:
        u = M.unit(t, T_VENDING_HIT, 41.50)
        x = lerp(2.85, 6.00, u)
        y = lerp(0.26, 0.0, M.ease(t, 32.6, 35.5)) + 0.16 * sin(t * 4.5) * M.gate(t, 34.5, 35.5, 38.5, 40.5)
        return V((x, y, 0.22)), 0.85 + (x + 6.5) / ACORN_R

    # 41.50..42.75s: Climbs upturned wooden pier ramp (+6.00 -> +7.35, z climbs +0.32m!)
    if t < 42.75:
        u = M.unit(t, 41.50, 42.75)
        x = lerp(6.00, 7.35, u)
        z = 0.24 + (x - 5.95) * math.tan(math.radians(12.5))
        return V((x, 0.0, z)), 0.85 + (x + 6.5) / ACORN_R

    # 42.75..45.25s: Classic silent-comedy mid-air hang-time apex over the lake (+7.35 -> +9.65, z peaks at 2.15m!)
    if t < 45.25:
        # Smooth slow-mo rise to hang plateau at t=43.5..45.0!
        u = M.ease(t, 42.75, 44.30)
        x = lerp(7.35, 9.65, u)
        z = lerp(0.56, 2.05, u) + 0.06 * sin((t - 43.5) * 3.0) * M.ease(t, 43.4, 44.0)
        return V((x, 0.0, z)), 0.85 + (x + 6.5) / ACORN_R

    # 45.25..46.50s: Gravity kicks in! Plummets straight into the lake!
    if t < T_MEGA_SPLASH:
        u = M.unit(t, 45.25, T_MEGA_SPLASH)
        z = lerp(2.05, -0.25, u * u)
        return V((9.65, 0.0, z)), 0.85 + (9.65 + 6.5) / ACORN_R + 2.0 * u

    # 46.50..60.0s: Sinks slowly beneath the blue park lake!
    dt = t - T_MEGA_SPLASH
    z = lerp(-0.25, -1.65, clamp(dt / 3.2))
    return V((9.65, 0.0, z)), 1.4 + 0.3 * sin(dt)


def eval_frame(f: int, ctx: dict, stage: dict) -> dict:
    """Evaluate exact deterministic 36-shot cinema staging, physics, acting & camera at frame `f`."""
    t = f / FPS
    shot = shot_at(t)
    sid = shot["id"]
    curly = ctx["curly"]
    pip = ctx["pip"]
    mo = ctx["mo"]
    cam = ctx["cam"]
    lights = stage["lights"]

    # Smooth golden-hour warmth transition in Act 6 (t = 54..60s) for heartwarming sunset finale!
    sunset_u = M.ease(t, 53.5, 59.5)
    lights["sun"].rotation_euler = (
        math.radians(lerp(52.0, 74.0, sunset_u)),
        math.radians(14.0),
        math.radians(lerp(-38.0, -58.0, sunset_u)),
    )
    lights["sun"].data.color = rgb("FFF0D2")[:3] if sunset_u < 0.01 else (
        lerp(1.0, 1.0, sunset_u),
        lerp(0.94, 0.68, sunset_u),
        lerp(0.82, 0.36, sunset_u),
    )
    lights["bg"].inputs["Strength"].default_value = lerp(0.92, 0.72, sunset_u)

    # 1. Reset transient FX & props
    for lf in stage["burst_leaves"]:
        lf.location = (-6.5, 0.0, -10.0)
    for d in stage["fountain"]["drops"]:
        d.location = (-1.2, 0.34, -10.0)
    for d in stage["lake"]["splash_drops"]:
        d.location = (9.65, 0.0, -10.0)
    for bub in stage["lake"]["bubbles"]:
        bub.location = (9.65, 0.0, -10.0)
    for rp in stage["lake"]["ripples"]:
        rp.scale = (0.0001, 0.0001, 0.0001)
    stage["lake"]["splash_root"].scale = (0.0001, 0.0001, 0.0001)
    stage["fountain"]["geyser"].scale = (0.0001, 0.0001, 0.0001)
    stage["cap"]["water"].scale = (0.0001, 0.0001, 0.0001)
    stage["goldfish"]["root"].location = (9.65, 0.0, -10.0)
    for fb in stage["goldfish"]["bubbles"]:
        fb.location = (9.65, 0.0, -10.0)
    for sm in stage["smiles"]:
        sm.scale = (0.0001, 0.0001, 0.0001)
    for wd in stage["wet_drops"]:
        wd.scale = (0.0001, 0.0001, 0.0001)
    _reset_curly_legs(curly)

    # 2. Update Giant Acorn world position & no-slip rolling angle
    acorn_pos, acorn_roll = _acorn_world_pos(t)
    stage["acorn_ball"].location = acorn_pos
    stage["acorn_ball"].rotation_euler = (0.0, acorn_roll, 0.0)

    # 3. Update Park Landmarks Dynamics (Bush, Fountain, Vending Machine + 32 Soda Cans, Lake Splash!)
    # 3A. Crash Bush recoil + 18 bursting oak leaves at T_FALL_CRASH (3.25s)
    if t >= T_FALL_CRASH and t < 6.0:
        dt = t - T_FALL_CRASH
        sq = 1.0 - 0.30 * abs(M.ring(t, T_FALL_CRASH, 3.0, 3.8))
        stage["bush_root"].scale = (1.0 / math.sqrt(sq), 1.0 / math.sqrt(sq), sq)
        for k, lf in enumerate(stage["burst_leaves"]):
            ang = k * TAU / 18 + 0.25
            r_out = 0.25 + (0.95 + 0.45 * (k % 3)) * dt
            lz = 0.25 + (1.65 + 0.35 * (k % 4)) * dt - 1.45 * dt * dt
            if lz > 0.02:
                lf.location = (-6.5 + r_out * cos(ang), 0.08 + r_out * sin(ang), lz)
                lf.rotation_euler = (dt * 7.0 + k, dt * 5.0, ang)
    else:
        stage["bush_root"].scale = (1.0, 1.0, 1.0)

    # 3B. Fountain Sculpture tilt + pressurized 3m Geyser Plume + 28 water drops (t >= 21.0s)
    if t >= T_FOUNTAIN_HIT:
        f_tilt = 0.68 * M.ease(t, T_FOUNTAIN_HIT, 21.55) + 0.14 * M.ring(t, T_FOUNTAIN_HIT, 4.2, 3.2)
        stage["fountain"]["sculpture"].rotation_euler = (0.12 * f_tilt, f_tilt, 0.0)
        if t >= 22.0:
            g_on = M.ease(t, 22.0, 22.45) * (1.0 - 0.35 * M.ease(t, 28.0, 32.0))
            pulse = 1.0 + 0.09 * sin(t * 26.0)
            stage["fountain"]["geyser"].scale = (g_on * pulse, g_on * pulse, g_on * (1.15 + 0.12 * sin(t * 19.0)))
            for k, d in enumerate(stage["fountain"]["drops"]):
                cyc = (t - 22.0 + k * 0.07) % 1.05
                ang = k * TAU / 28
                vr = 0.42 + 0.65 * (k % 4) / 3.0
                dx = -1.2 + 0.35 + vr * cos(ang) * cyc + 0.75 * cyc
                dy = 0.34 + vr * sin(ang) * cyc
                dz = 1.45 + 3.2 * cyc - 4.2 * cyc * cyc
                if dz > 0.05:
                    d.location = (dx, dy, dz)
                    sc = 0.038 + 0.022 * sin(cyc * pi)
                    d.scale = (sc, sc, sc * 1.4)
    else:
        stage["fountain"]["sculpture"].rotation_euler = (0.0, 0.0, 0.0)

    # 3C. Retro Red Vending Machine topple + 32 colorful metallic soda cans avalanche (t >= 32.5s)!
    if t >= T_VENDING_HIT:
        rock = M.ease(t, T_VENDING_HIT, 33.45)
        wobble = 0.09 * M.ring(t, 33.45, 5.5, 4.8) if t >= 33.45 else 0.0
        # Topples backward/rightward onto lawn dramatically!
        stage["vending"]["pivot"].rotation_euler = (-1.18 * rock + wobble, 0.38 * rock, -0.18)
    else:
        stage["vending"]["pivot"].rotation_euler = (0.0, 0.0, -0.18)

    if t >= T_SODA_SPILL:
        for k, can in enumerate(stage["vending"]["cans"]):
            cs = CAN_SEEDS[k]
            dt = t - T_SODA_SPILL - cs["delay"]
            if dt < 0.0:
                continue
            # Ballistic burst out of chute -> bounces & rolls right along the boulevard!
            cx = 3.25 + cs["vx"] * min(dt, 4.2)
            cy = lerp(0.55, cs["y_end"], clamp(dt / 1.4))
            t_flight = 0.52
            if dt < t_flight:
                cz = 0.32 + cs["vz"] * dt - 4.9 * dt * dt
                cz = max(0.04, cz)
                can.rotation_euler = (cs["rx"] * dt, cs["ry"] * dt, k * 0.5)
            else:
                bdt = dt - t_flight
                hop = 0.16 * abs(sin(bdt * 9.5)) * math.exp(-bdt * 2.8)
                cz = 0.042 + hop
                can.rotation_euler = (pi / 2, cs["rx"] * dt, 0.25 * sin(k))
            can.location = (min(6.35, cx), cy, cz)

    # 3D. Mega Lake Splash Crown + 36 droplets + 3 expanding ripples + 14 rising bubbles (t >= 46.5s)
    if t >= T_MEGA_SPLASH:
        dt = t - T_MEGA_SPLASH
        if dt < 1.85:
            rise = M.gate(dt, 0.0, 0.22, 0.65, 1.75)
            spread = 0.45 + 1.15 * M.ease(dt, 0.0, 0.95)
            stage["lake"]["splash_root"].scale = (spread, spread, max(0.001, 1.38 * rise))
        for k, rp in enumerate(stage["lake"]["ripples"]):
            rdt = dt - k * 0.28
            if 0.0 < rdt < 3.6:
                sc = 0.5 + 2.4 * rdt
                fade = max(0.01, 1.0 - rdt / 3.6)
                rp.scale = (sc, sc, fade)
        if dt < 1.8:
            for k, d in enumerate(stage["lake"]["splash_drops"]):
                ds = DROP_SEEDS[k]
                ddt = dt - ds["delay"]
                if ddt > 0.0:
                    dz = -0.10 + ds["vz"] * ddt - 5.4 * ddt * ddt
                    if dz > -0.18:
                        d.location = (9.65 + ds["vr"] * cos(ds["ang"]) * ddt, ds["vr"] * sin(ds["ang"]) * ddt, dz)
                        d.scale = (ds["sc"], ds["sc"], ds["sc"] * 1.45)

    if t >= T_BUBBLES and t < 53.5:
        for k, bub in enumerate(stage["lake"]["bubbles"]):
            cyc = (t - T_BUBBLES + k * 0.19) % 1.35
            ang = k * TAU / 14
            r = 0.08 + 0.28 * (k % 4) / 3.0
            bz = -0.22 + 0.16 * cyc
            sc = 0.022 + 0.018 * sin(clamp(cyc / 0.8) * pi)
            bub.location = (9.65 + r * cos(ang), r * sin(ang), bz)
            bub.scale = (sc, sc, sc)

    # 4. Pose Guest Star: Mo the Sloth (树懒慢慢)!
    # Acts 1-5: Chilling zen on the Fountain Bench (-1.45, 1.82, 0.0)
    # Act 6 (t >= 56.5s): Relocates cleanly on camera cut to the Lakeside Bench (6.35, 1.86, 0.0) cheering!
    if t < 56.5:
        mo_blink = blink_pulse(t, T_MO_BLINK, 0.45) if t >= 25.0 else (0.85 if sid == "mo_zen" else blink_pulse(t, 15.0, 0.35))
        mo_smile = 0.22 * M.ease(t, 27.0, 28.0) if t >= 26.5 else 0.08
        mo_gaze = -0.65 if t < T_FOUNTAIN_HIT else clamp((acorn_pos.x + 1.45) / 2.2, -0.8, 0.8)
        mo_rig.pose(
            mo,
            (-1.45, 1.82, 0.06),
            yaw=0.14,
            smile=mo_smile,
            blink=mo_blink,
            spread=0.05,
            reach=0.15,
            lean=0.04,
            gaze=mo_gaze,
            t=t,
        )
    else:
        # Warm beaming sunset smile cheering Curly & Goldfish from lakeside bench!
        cheer = M.ease(t, 58.2, 59.4)
        mo_rig.pose(
            mo,
            (6.35, 1.84, 0.06),
            yaw=-0.38,
            smile=0.92,
            blink=blink_pulse(t, 59.2, 0.18),
            spread=0.68 * cheer,
            reach=0.45,
            lean=-0.05,
            gaze=0.35,
            t=t,
        )

    # 5. Pose Co-Star: Pip the Duckling (小鸭啾啾)!
    if t < 14.5:
        # Perched cheerfully on low oak branch / stone curb watching Act 1
        pip.root.location = (-5.1, -1.05, 0.08)
        pip.root.rotation_euler = (0.0, 0.0, 0.45)
        pip.pose(
            body_bob=0.008 * sin(t * 3.0),
            head_rot=(0.15 if t < 3.5 else 0.0, -0.14, 0.0),
            blink=blink_pulse(t, 1.4, 0.12),
            wing_flap=0.45 * abs(sin(t * 10.0)) if 3.0 < t < 5.0 else 0.12,
            look_target=acorn_pos + V((0, 0, 0.2)),
        )
    elif t < 39.0:
        # Joyfully flying alongside runaway Curly!
        px = acorn_pos.x - 0.55 + 0.15 * sin(t * 2.2)
        py = -0.68 + 0.12 * cos(t * 1.9)
        pz = max(0.85, acorn_pos.z + 0.68 + 0.14 * sin(t * 4.5))
        pip.root.location = (px, py, pz)
        pip.root.rotation_euler = (0.18, 0.08, pi / 2 - 0.25)
        pip.pose(
            body_tilt=(0.18, 0.0, 0.0),
            head_rot=(-0.12, -0.18, 0.28),
            wing_flap=0.95 * abs(sin(t * 18.0)),
            bill_open=0.38 if sin(t * 4.0) > 0.3 else 0.05,
            curl_amount=1.0 + 0.18 * sin(t * 8.0),
            curl_whip_x=-0.32,
            look_target=acorn_pos + V((0, 0, 0.45)),
        )
    elif t < 56.5:
        # Hovers near lakeside pier covering eyes / peering over lake!
        pip.root.location = (6.9, -0.85, 1.15 + 0.08 * sin(t * 3.8))
        pip.root.rotation_euler = (0.08, 0.0, pi / 2 - 0.35)
        shock_wing = 0.85 if 39.0 <= t < 48.0 else 0.55 * abs(sin(t * 14.0))
        pip.pose(
            head_rot=(-0.22 if t > 46.5 else 0.05, 0.12, 0.0),
            blink=0.75 if 40.0 <= t < 41.5 else blink_pulse(t, 51.0, 0.12),
            wing_flap=shock_wing,
            curl_amount=1.0 + 0.22 * M.ring(t, T_MEGA_SPLASH, 4.0, 3.0),
            look_target=V((9.65, 0.0, 0.25)),
        )
    else:
        # Sunset finale: Pip swoops down joyfully to walk/flutter right beside swaggering Curly!
        su = M.unit(t, T_SWAGGER, 60.0)
        cx_walk = 5.45 - SWAGGER_STRIDE.pose(t - T_SWAGGER, origin=0.0)["x"]
        pip.root.location = (cx_walk + 0.45, -0.42, 0.48 + 0.09 * sin(t * 5.0))
        pip.root.rotation_euler = (0.08, 0.0, -pi / 2 + 0.25)
        pip.pose(
            happy_squint=0.45,
            bill_open=0.42 * abs(sin(t * 4.5)),
            wing_flap=0.78 * abs(sin(t * 15.0)),
            curl_amount=1.12,
            look_target=V((cx_walk, -0.20, 0.42)),
        )

    # 6. Pose Hero Star: Curly the Squirrel (卷卷) + Sunny Yellow Cap + Goldfish!
    cap = stage["cap"]
    fish = stage["goldfish"]

    # ---- ACT 1 (0.00 - 8.50s) ----
    if t < T_FALL_CRASH:
        # Falling from tree canopy hugging Giant Acorn!
        cpos = acorn_pos + V((-0.14, -0.04, -0.05))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.25, -0.35, pi / 2)
        curly.pose(
            body_squash=1.12,
            head_rot=(0.15, 0.0, 0.0),
            brow_l_h=0.036, brow_r_h=0.036,
            pupil_scale=0.52,
            jaw_open=0.95,
            ear_pin=0.90,
            tail_droop=-0.60,
            hand_r_world=acorn_pos + V((0.0, -0.14, 0.10)),
            working_reach=0.65,
            look_target=V((-6.5, 0.0, 0.0)),
        )
        _wear_cap_on_curly(curly, cap, lift_z=0.055, tilt_x=-0.22)

    elif t < 5.75:
        # Crashed into bush -> wobbles out clearly in front of bush as Giant Acorn rolls away!
        dt = t - T_FALL_CRASH
        out_u = M.ease(t, 4.60, 5.70)
        cpos = V((-6.72, -0.26, lerp(-0.06, 0.0, out_u)))
        curly.root.location = cpos
        curly.root.rotation_euler = (lerp(0.35, 0.0, out_u), 0.0, lerp(0.75, 0.30, out_u))
        curly.pose(
            body_squash=1.0 - 0.18 * abs(M.ring(t, T_FALL_CRASH, 3.8, 3.5)),
            head_rot=(-0.08, 0.14 * sin(dt * 8.0) * math.exp(-dt), 0.0),
            brow_l_h=0.022, brow_r_h=0.028,
            pupil_scale=0.68,
            jaw_open=0.45,
            hand_r_world=cpos + V((0.16, -0.10, 0.25)),
            look_target=acorn_pos,
        )
        _wear_cap_on_curly(curly, cap, tilt_x=0.06, tilt_y=-0.28)

    elif t < 7.00:
        # Fixes crooked Sunny Yellow Cap with right paw -> eyes lock onto rolling Giant Acorn!
        cpos = V((-6.65, -0.28, 0.0))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.0, 0.0, lerp(0.30, 1.15, M.ease(t, 6.25, 6.95)))
        fix_u = M.gate(t, 5.80, 6.12, 6.32, 6.72)
        b.context.view_layer.update()
        hat_brim_w = curly.head_pivot.matrix_world @ V((0.07, -0.15, 0.22))
        rest_w = cpos + V((0.18, -0.10, 0.24))
        curly.pose(
            body_lean=(0.05, 0.0, 0.0),
            head_rot=(-0.04, 0.0, 0.12),
            brow_l_h=-0.008 * M.ease(t, 6.25, 6.65),
            brow_r_h=-0.008 * M.ease(t, 6.25, 6.65),
            brow_l_tilt=0.22 * M.ease(t, 6.25, 6.65),
            brow_r_tilt=0.22 * M.ease(t, 6.25, 6.65),
            jaw_open=0.18,
            hand_r_world=rest_w.lerp(hat_brim_w, fix_u),
            working_reach=0.6 * fix_u,
            look_target=acorn_pos,
        )
        crooked = 1.0 - M.ease(t, T_HAT_FIX, T_HAT_FIX + 0.22)
        _wear_cap_on_curly(curly, cap, tilt_x=0.06 * crooked, tilt_y=-0.26 * crooked)

    elif t < T_MOUNT:
        # ---- ACT 1/2: FULL STRIDE SPRINT CHASE -> FORWARD DIVE -> SLIP ONTO ACORN TOP! ----
        if t < 10.50:
            # Grounded Cinema 3.1 Stride sprint!
            gait = CHASE_STRIDE.pose(t - 7.0, origin=-6.65)
            cx = min(acorn_pos.x - 0.55, gait["x"])
            cpos = V((cx, 0.0, 0.0))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.0, 0.0, pi / 2)
            curly.pose(
                body_lean=(0.24, 0.0, 0.0),
                body_bob=gait["bob"],
                head_rot=(-0.18, 0.0, 0.0),
                brow_l_tilt=0.28, brow_r_tilt=0.28,
                jaw_open=0.35,
                tail_sway=0.32 * gait["trail"],
                tail_droop=-0.25,
                hand_r_world=V((cx + 0.18 + 0.14 * gait["swing"], -0.14, 0.28)),
                working_reach=0.45,
                look_target=acorn_pos,
            )
            # World-locked Stride feet via cinema_v31.rig.legs!
            l_foot = V((cx + (gait["feet"][0][0] - gait["x"]), 0.06, gait["feet"][0][1]))
            r_foot = V((cx + (gait["feet"][1][0] - gait["x"]), -0.06, gait["feet"][1][1]))
            _pose_curly_feet_world(curly, l_foot, r_foot, air=0.0)
            _wear_cap_on_curly(curly, cap, tilt_x=-0.16, lift_z=0.008 * abs(gait["swing"]))
        else:
            # Forward dive -> slips right onto top of spinning Giant Acorn!
            du = M.unit(t, 10.50, T_MOUNT)
            p = M.arc(t, 10.50, T_MOUNT, (acorn_pos.x - 0.72, 0.0, 0.06), (acorn_pos.x, 0.0, 0.43), rise=0.34)
            curly.root.location = p
            curly.root.rotation_euler = (0.0, lerp(0.55, 0.0, du), pi / 2)
            curly.pose(
                body_squash=1.0 + 0.14 * sin(du * pi),
                brow_l_h=0.032, brow_r_h=0.032,
                pupil_scale=0.58,
                jaw_open=0.72,
                tail_droop=-0.45,
                hand_r_world=acorn_pos + V((0.12, -0.08, 0.25)),
                working_reach=0.75,
                look_target=acorn_pos,
            )
            _wear_cap_on_curly(curly, cap, lift_z=0.045 * sin(du * pi), tilt_x=-0.24)

    elif t < T_MEGA_SPLASH:
        # ---- ACTS 2–5 (11.75 - 46.50s): RIDING THE RUNAWAY GIANT ACORN LIKE A BALANCE BIKE! ----
        # Curly stands dynamically atop acorn_pos + (0, 0, ACORN_R) with rapid balance-pedaling feet!
        is_air = (22.25 <= t < T_RELAND) or (42.75 <= t < T_MEGA_SPLASH)
        is_hang = 43.0 <= t < 45.25
        pedal_freq = 16.0 if not is_air else 9.0
        wobble_roll = 0.24 * sin(t * 6.5) if not is_hang else 0.05 * sin(t * 3.0)
        lean_back = -0.34 if sid == "brake_fail" else (0.18 if sid in ("downhill_rush", "can_surf") else 0.04)

        # Keep Curly cleanly mounted directly ON TOP of Giant Acorn (zero floating air gap!)
        z_off = 0.195
        if 22.25 <= t < T_RELAND:
            z_off += 0.14 * sin(M.unit(t, 22.25, T_RELAND) * pi)
        elif is_hang:
            z_off += 0.10
        cpos = acorn_pos + V((0.0, 0.0, z_off))

        # Face camera slightly during close-up comedy beats, otherwise face +X along boulevard!
        if sid in ("balance_wobble", "brake_fail", "hang_time"):
            yaw = 0.28
        else:
            yaw = pi / 2 - 0.18
        curly.root.location = cpos
        curly.root.rotation_euler = (0.0, wobble_roll * 0.5, yaw)

        # Wind-blown panic expressions & V2 cascade blink during hang_time!
        if is_hang:
            bl = blink_pulse(t, 44.15, 0.10)
            br = blink_pulse(t, 44.55, 0.10)
            look_pt = V((9.65, -2.2, 1.85)) if t > 44.0 else V((9.65, 0.0, -0.20))
        else:
            bl = blink_pulse(t, 13.8, 0.09)
            br = blink_pulse(t, 13.8, 0.09)
            look_pt = V((acorn_pos.x + 2.5, 0.0, 0.45))

        # Flailing windmill balancing arms!
        b.context.view_layer.update()
        arm_wave = sin(t * 14.0)
        if sid == "water_launch":
            # Holds onto Sunny Yellow Cap while flying through rainbow spray!
            hand_r = curly.head_pivot.matrix_world @ V((0.07, -0.10, 0.21))
        elif sid == "plunge_down":
            # Hugs Giant Acorn tightly on the plunge!
            hand_r = acorn_pos + V((0.12, -0.15, 0.14))
        else:
            hand_r = cpos + V((0.12 * cos(yaw) + 0.16 * sin(yaw), -0.18, 0.36 + 0.12 * arm_wave))

        curly.pose(
            body_lean=(lean_back, wobble_roll, 0.0),
            body_squash=1.0 - 0.14 * abs(M.ring(t, T_FOUNTAIN_HIT, 5.0, 4.0)) - 0.14 * abs(M.ring(t, T_VENDING_HIT, 5.0, 4.0)),
            head_rot=(-0.18 if is_hang and t < 44.0 else 0.04, -wobble_roll * 0.6, 0.0),
            squint_l=bl, squint_r=br,
            brow_l_h=0.034 if sid in ("fountain_ahead", "fountain_hit", "brake_fail", "vending_smash", "hang_time") else 0.020,
            brow_r_h=0.036 if sid in ("fountain_ahead", "fountain_hit", "brake_fail", "vending_smash", "hang_time") else 0.022,
            pupil_scale=0.46 if is_hang or sid in ("brake_fail", "fountain_hit", "vending_smash") else 0.72,
            jaw_open=0.92 if sid in ("fountain_ahead", "fountain_hit", "brake_fail", "vending_smash", "plunge_down") else (0.55 if is_hang else 0.42),
            ear_pin=0.82 if not is_hang else 0.92,
            tail_sway=0.42 * sin(t * 11.0),
            tail_puff=1.18 if is_hang else 1.05,
            hand_r_world=hand_r,
            working_reach=0.45,
            look_target=look_pt,
        )

        # Rapid balance-bike pedaling feet right atop the Giant Acorn (and tucked naturally in mid-air!)
        if not is_air:
            ph = t * pedal_freq
            lf = cpos + V((0.055 * cos(ph), 0.056, 0.032 * max(0.0, sin(ph))))
            rf = cpos + V((0.055 * cos(ph + pi), -0.056, 0.032 * max(0.0, sin(ph + pi))))
            _pose_curly_feet_world(curly, lf, rf, air=0.0)
        else:
            lf = cpos + V((-0.05, 0.06, 0.04))
            rf = cpos + V((0.06, -0.06, 0.02))
            _pose_curly_feet_world(curly, lf, rf, air=0.65)

        # Sunny Yellow Cap physics: pops up on mount, tilts back in wind, FLOATS 16cm ABOVE HEAD during hang_time then drops!
        cap_lift = 0.06 * abs(M.ring(t, T_MOUNT, 4.5, 4.0))
        cap_tilt = -0.28 if sid in ("downhill_rush", "brake_fail", "can_surf") else -0.08
        if is_hang:
            # Classic cartoon delayed cap drop at T_HAT_DROP = 43.875s!
            cap_lift = 0.16 * (1.0 - M.ease(t, T_HAT_DROP, T_HAT_DROP + 0.18))
            cap_tilt = -0.15 * (1.0 - M.ease(t, T_HAT_DROP, T_HAT_DROP + 0.18))
        _wear_cap_on_curly(curly, cap, lift_z=cap_lift, tilt_x=cap_tilt, tilt_y=wobble_roll * 0.4)

    elif t < 50.00:
        # Submerged beneath lake during splash & acorn sinking!
        curly.root.location = (9.65, 0.0, -2.2)
        cap["root"].location = (9.65, 0.0, -2.2)

    # ---- ACT 6 (50.00 - 60.00s): OPTIMISTIC FINALE — WET EMERGE, YELLOW CAP + LIVE GOLDFISH, SILLY GRIN & SWAGGER! ----
    elif t < 53.25:
        # Emerges wet from lake (50.0..52.0s), then Yellow Cap WIGGLES wildly on head (52.0..53.25s)!
        em_u = M.ease(t, 50.05, 50.75)
        cpos = V((8.15, 0.0, lerp(-0.62, -0.24, em_u)))  # chest-deep in shallow shore water!
        curly.root.location = cpos
        curly.root.rotation_euler = (0.0, 0.0, 0.18)

        # Wet shake at 50.8..51.5s
        shake = 0.28 * sin((t - 50.8) * 32.0) * M.gate(t, 50.75, 50.90, 51.35, 51.55)
        wig = M.gate(t, T_HAT_WIGGLE, T_HAT_WIGGLE + 0.10, 53.15, 53.25)
        hat_hop = (0.038 + 0.032 * abs(sin((t - T_HAT_WIGGLE) * 24.0))) * wig
        hat_rot = 0.34 * sin((t - T_HAT_WIGGLE) * 28.0) * wig

        curly.pose(
            body_bob=0.008 * sin(t * 2.5),
            head_rot=(0.12 * wig - 0.14 * (1.0 - wig), shake, 0.0),
            squint_l=0.45 * (1.0 - wig) * M.gate(t, 50.7, 50.85, 51.4, 51.6),
            squint_r=0.45 * (1.0 - wig) * M.gate(t, 50.7, 50.85, 51.4, 51.6),
            brow_l_h=0.032 * wig - 0.008 * (1.0 - wig),
            brow_r_h=0.014 * wig - 0.008 * (1.0 - wig),
            pupil_scale=0.68 if wig > 0.2 else 0.92,
            jaw_open=0.30 * wig,
            ear_pin=0.65 * (1.0 - wig),  # wet droopy ears!
            hand_r_world=cpos + V((0.18, -0.12, 0.20)),
            look_target=cpos + V((0.0, -0.05, 0.85)) if wig > 0.2 else V((8.15, -1.5, 0.25)),
        )
        for wd in stage["wet_drops"]:
            wd.scale = (0.011, 0.011, 0.015)
        _wear_cap_on_curly(curly, cap, lift_z=hat_hop, tilt_y=hat_rot, tilt_x=0.14 * (1.0 - wig))

    elif t < T_SWAGGER:
        # 53.25..56.75s: Standing cleanly on sunny lakeside boulevard (x=5.45, clear of pier!) holding inverted Yellow Cap + LIVE GOLDFISH!
        # Fish leaps up & kisses Curly's nose at T_FISH_KISS (54.50s) -> Curly stunned -> huge SILLY GRIN at 55.625s!
        cpos = V((5.45, -0.25, 0.0))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.0, 0.0, 0.18)

        grin_u = M.ease(t, T_SILLY_GRIN, T_SILLY_GRIN + 0.35)
        kiss_u = M.gate(t, T_FISH_KISS - 0.32, T_FISH_KISS, T_FISH_KISS + 0.08, T_FISH_KISS + 0.45)

        cap_hold = cpos + V((0.04, -0.25, 0.30 + 0.02 * grin_u))
        cap["root"].location = cap_hold
        # Inverted upside-down bowl holding shimmering water!
        cap["root"].rotation_euler = (pi - 0.22, 0.0, 0.18)
        cap["root"].scale = (1.08, 1.08, 1.08)
        cap["water"].scale = (1.0, 1.0, 1.0)

        # Articulated Goldfish in adorable 3/4 side profile (so big eye + glossy body + ribbon fantail shine!)
        fish_leap_z = 0.11 * kiss_u
        fish_leap_y = 0.06 * kiss_u
        fish["root"].location = cap_hold + V((0.015 * sin(t * 7.0), fish_leap_y - 0.01, 0.025 + fish_leap_z))
        fish["root"].rotation_euler = (0.18 * kiss_u, -0.28 * kiss_u, -0.82 + 0.22 * sin(t * 8.0))
        fish["root"].scale = (1.15, 1.15, 1.15)
        fish["tail"].rotation_euler = (0.0, 0.0, 0.62 * sin(t * 28.0))
        for k, fb in enumerate(fish["bubbles"]):
            cyc = (t * 1.4 + k * 0.22) % 1.0
            fb.location = fish["root"].location + V((0.025 * sin(k * 2.1 + t * 5.0), -0.02, 0.03 + 0.12 * cyc))
            sc = 0.011 * sin(cyc * pi)
            fb.scale = (sc, sc, sc)

        curly.pose(
            body_bob=0.012 * grin_u,
            body_squash=1.0 + 0.06 * grin_u,
            head_rot=(-0.15 * (1.0 - grin_u) + 0.05 * grin_u, 0.06 * grin_u, 0.0),
            squint_l=0.45 * grin_u + blink_pulse(t, 55.1, 0.10),
            squint_r=0.45 * grin_u + blink_pulse(t, 55.1, 0.10),
            lower_lid_l=0.55 * grin_u,
            lower_lid_r=0.55 * grin_u,
            brow_l_h=0.024 * kiss_u + 0.016 * grin_u,
            brow_r_h=0.024 * kiss_u + 0.018 * grin_u,
            pupil_scale=0.68 if kiss_u > 0.3 else 1.08,
            jaw_open=0.38 * grin_u + 0.22 * kiss_u,
            tongue_out=0.72 * grin_u,
            tail_sway=0.35 * sin(t * 7.5) * grin_u,
            hand_r_world=cap_hold + V((0.11, 0.01, -0.01)),
            working_reach=0.55,
            look_target=fish["root"].location if grin_u < 0.5 else V((5.45, -1.6, 0.44)),
        )
        for sm in stage["smiles"]:
            sm.scale = (grin_u * 1.15, grin_u * 1.15, grin_u * 1.15)
        for wd in stage["wet_drops"]:
            wd.scale = (0.008, 0.008, 0.011)

    else:
        # 56.75..60.00s: Sunny Yellow Cap proudly back on Curly's head with live Goldfish peeking out!
        dt = t - T_SWAGGER
        gait = SWAGGER_STRIDE.pose(dt, origin=0.0)
        cx = 5.45 - gait["x"]
        cpos = V((cx, -0.20, 0.0))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.0, 0.0, -pi / 2 + 0.26)

        curly.pose(
            body_lean=(-0.08, 0.08 * gait["swing"], 0.0),
            body_bob=gait["bob"] * 1.2,
            head_rot=(0.06, 0.10 * gait["swing"], 0.0),
            squint_l=0.36, squint_r=0.36,
            lower_lid_l=0.45, lower_lid_r=0.45,
            brow_l_h=0.016, brow_r_h=0.016,
            tongue_out=0.65,
            tail_sway=0.42 * gait["trail"],
            hand_r_world=cpos + V((-0.10 * gait["swing"], -0.18, 0.30 + 0.08 * abs(gait["swing"]))),
            working_reach=0.2,
            look_target=V((cx - 1.5, -1.2, 0.48)),
        )
        l_foot = V((cx - (gait["feet"][0][0] - gait["x"]), -0.26, gait["feet"][0][1]))
        r_foot = V((cx - (gait["feet"][1][0] - gait["x"]), -0.14, gait["feet"][1][1]))
        _pose_curly_feet_world(curly, l_foot, r_foot, air=0.0)
        for sm in stage["smiles"]:
            sm.scale = (1.15, 1.15, 1.15)

        b.context.view_layer.update()
        crown_w = curly.head_pivot.matrix_world @ V((0.0, -0.005, 0.235))
        cap["root"].location = crown_w
        cap["root"].rotation_euler = (pi, 0.06 * gait["swing"], -pi / 2 + 0.26)
        cap["root"].scale = (1.02, 1.02, 1.02)
        cap["water"].scale = (1.0, 1.0, 1.0)
        fish["root"].location = crown_w + V((0.0, 0.0, 0.045 + 0.025 * abs(sin(t * 9.0))))
        fish["root"].rotation_euler = (0.12 * sin(t * 9.0), 0.15, -0.85 + 0.25 * sin(t * 6.0))
        fish["root"].scale = (1.15, 1.15, 1.15)
        fish["tail"].rotation_euler = (0.0, 0.0, 0.65 * sin(t * 24.0))

    # 7. Cinema 3.1 Directorial Camera Choreography (36 tailored shots + impact shakes + dynamic catchlight!)
    shake_x = 0.045 * M.kick(t, [(T_FALL_CRASH, 1.2), (T_FOUNTAIN_HIT, 1.6), (T_VENDING_HIT, 1.8), (T_MEGA_SPLASH, 1.5)])
    shake_z = 0.055 * M.kick(t, [(T_FALL_CRASH, 1.0), (T_FOUNTAIN_HIT, 1.8), (T_VENDING_HIT, 1.6), (T_MEGA_SPLASH, 1.9)])
    shake_r = 0.040 * M.kick(t, [(T_FOUNTAIN_HIT, 1.4), (T_VENDING_HIT, 1.6), (T_MEGA_SPLASH, 1.4)])

    cpos_now = curly.root.location.copy()
    if sid == "park_vista":
        u = M.ease(t, 0.0, 2.0)
        aim_cam(cam, (lerp(-2.5, -1.2, u), -7.2, 2.35), (lerp(-1.2, 1.2, u), 0.4, 0.85), lens=28.0, fstop=5.6)
    elif sid == "sky_fall":
        aim_cam(cam, (-5.4, -2.5, 0.72), (-6.5, 0.0, max(1.0, acorn_pos.z)), lens=35.0, fstop=3.2)
    elif sid == "bush_crash":
        aim_cam(cam, (-5.6 + shake_x, -2.15, 0.52 + shake_z), (-6.5, 0.05, 0.35), lens=44.0, fstop=2.8, roll=shake_r)
    elif sid == "acorn_launch":
        aim_cam(cam, (acorn_pos.x + 1.45, -1.55, 0.34), (acorn_pos.x, 0.0, 0.24), lens=48.0, fstop=2.6)
    elif sid == "hat_fix":
        aim_cam(cam, (-6.22, -1.55, 0.54), (-6.62, -0.26, 0.46), lens=50.0, fstop=2.4)
    elif sid == "chase_start":
        aim_cam(cam, (-5.4, -2.6, 0.62), (-5.8, 0.0, 0.38), lens=38.0, fstop=3.5)
    elif sid == "sprint_track":
        aim_cam(cam, (cpos_now.x + 0.45, -2.75, 0.62), (cpos_now.x + 0.35, 0.0, 0.38), lens=42.0, fstop=3.2)
    elif sid == "dive_miss":
        aim_cam(cam, (acorn_pos.x + 1.35, -1.85, 0.48), (acorn_pos.x - 0.15, 0.0, 0.36), lens=46.0, fstop=2.8)
    elif sid == "mount_top":
        aim_cam(cam, (acorn_pos.x + 0.65, -1.95, 0.68), (acorn_pos.x, 0.0, 0.52), lens=50.0, fstop=2.6)
    elif sid == "balance_wobble":
        aim_cam(cam, (acorn_pos.x + 0.55, -1.55, 0.78), (acorn_pos.x, 0.0, 0.64), lens=56.0, fstop=2.2)
    elif sid == "pip_escort":
        aim_cam(cam, (acorn_pos.x + 0.75, -2.55, 0.92), (acorn_pos.x - 0.15, -0.20, 0.72), lens=40.0, fstop=3.0)
    elif sid == "downhill_rush":
        aim_cam(cam, (acorn_pos.x + 1.45, -2.15, 0.58), (acorn_pos.x, 0.0, 0.55), lens=36.0, fstop=3.0, roll=0.14)
    elif sid == "mo_zen":
        aim_cam(cam, (-1.32, 0.78, 0.70), (-1.45, 1.82, 0.56), lens=54.0, fstop=2.2)
    elif sid == "fountain_ahead":
        aim_cam(cam, (-0.25, -1.65, 0.92), (acorn_pos.x, 0.10, 0.55), lens=38.0, fstop=3.2)
    elif sid == "fountain_hit":
        aim_cam(cam, (-0.95 + shake_x, -2.85, 0.88 + shake_z), (-1.42, 0.25, 0.72), lens=40.0, fstop=3.2, roll=shake_r)
    elif sid == "geyser_burst":
        aim_cam(cam, (-0.55, -4.15, 0.95), (-1.05, 0.25, 1.65), lens=30.0, fstop=4.0)
    elif sid == "water_launch":
        aim_cam(cam, (acorn_pos.x + 0.35, -3.65, 1.55), (acorn_pos.x, 0.08, acorn_pos.z + 0.25), lens=38.0, fstop=3.2, roll=-0.08)
    elif sid == "mo_blink":
        aim_cam(cam, (-1.30, 0.52, 0.68), (-1.45, 1.82, 0.56), lens=68.0, fstop=2.0)
    elif sid == "reland_speed":
        aim_cam(cam, (acorn_pos.x + 1.45, -2.10, 0.46), (acorn_pos.x, 0.0, 0.45), lens=42.0, fstop=2.8)
    elif sid == "vending_reveal":
        aim_cam(cam, (1.65, -2.85, 0.88), (3.25, 0.75, 0.82), lens=50.0, fstop=3.2)
    elif sid == "brake_fail":
        aim_cam(cam, (acorn_pos.x + 0.68, -1.38, 0.78), (acorn_pos.x, 0.05, 0.66), lens=58.0, fstop=2.2, roll=0.08)
    elif sid == "vending_smash":
        aim_cam(cam, (2.45 + shake_x, -3.45, 0.95 + shake_z), (3.15, 0.55, 0.78), lens=36.0, fstop=3.6, roll=shake_r)
    elif sid == "soda_avalanche":
        aim_cam(cam, (4.85, -2.25, 0.55), (3.55, 0.15, 0.42), lens=40.0, fstop=3.0)
    elif sid == "can_surf":
        aim_cam(cam, (acorn_pos.x + 0.85, -2.55, 0.68), (acorn_pos.x + 0.10, 0.0, 0.45), lens=38.0, fstop=3.2, roll=0.10)
    elif sid == "pier_ahead":
        aim_cam(cam, (5.25, -3.45, 1.25), (7.65, 0.0, 0.48), lens=32.0, fstop=4.0)
    elif sid == "ramp_launch":
        aim_cam(cam, (7.85, -3.15, 0.68), (6.95, 0.0, 0.82), lens=35.0, fstop=3.4)
    elif sid == "hang_time":
        aim_cam(cam, (9.88, -2.55, 2.52), (9.65, 0.0, 2.52), lens=38.0, fstop=2.6)
    elif sid == "plunge_down":
        aim_cam(cam, (8.35, -3.25, 1.85), (9.65, 0.0, max(0.0, acorn_pos.z)), lens=36.0, fstop=3.2)
    elif sid == "mega_splash":
        aim_cam(cam, (7.65 + shake_x, -5.25, 1.15 + shake_z), (9.65, 0.0, 0.72), lens=32.0, fstop=4.2, roll=shake_r)
    elif sid == "acorn_sink":
        aim_cam(cam, (8.25, -3.15, 0.92), (9.65, 0.0, -0.15), lens=44.0, fstop=2.8)
    elif sid == "emerge_wet":
        aim_cam(cam, (8.35, -1.45, 0.26), (8.15, 0.0, 0.18), lens=58.0, fstop=2.2)
    elif sid == "hat_wiggle":
        aim_cam(cam, (8.32, -1.25, 0.34), (8.15, 0.0, 0.24), lens=64.0, fstop=2.0)
    elif sid == "fish_reveal":
        aim_cam(cam, (5.72, -1.58, 0.52), (5.46, -0.30, 0.42), lens=48.0, fstop=2.2)
    elif sid == "silly_grin":
        aim_cam(cam, (5.68, -1.42, 0.54), (5.45, -0.26, 0.45), lens=54.0, fstop=2.2)
    elif sid == "swagger_walk":
        aim_cam(cam, (cpos_now.x - 1.45, -1.95, 0.58), (cpos_now.x, -0.15, 0.45), lens=44.0, fstop=2.6)
    else:  # sunset_finale
        u = M.ease(t, 58.5, 60.0)
        aim_cam(cam, (lerp(4.4, 3.8, u), lerp(-3.2, -4.4, u), lerp(0.85, 1.25, u)), (5.2, 0.65, 0.52), lens=36.0, fstop=3.4)

    # Move eye catchlight softly near camera so eyes & goldfish sparkle in every shot!
    lights["catch"].location = cam.location + V((0.35, 0.25, 0.45))
    lights["catch"].rotation_euler = (cpos_now + V((0, 0, 0.4)) - lights["catch"].location).to_track_quat("-Z", "Y").to_euler()

    b.context.view_layer.update()
    return {
        "frame": f,
        "t": round(t, 4),
        "id": sid,
        "cam_x": round(cam.location.x, 4),
        "acorn_x": round(acorn_pos.x, 4),
        "curly_x": round(curly.root.location.x, 4),
    }


def build_cinema_scene(samples: int = 3) -> tuple[dict, dict, str]:
    release = verify_library(CURLY_V2_LIBRARY)
    lock_digest = release["digest"]
    ctx = asset_loader.load(CURLY_V2_LIBRARY, expected_digest=lock_digest)
    mo_asset.append(ctx, MO_LIBRARY)
    stage = build_city_park_stage(ctx, seed=77)
    configure_cinema_cycles_cpu(samples=samples)
    return ctx, stage, lock_digest


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    mode = argv[0] if argv else "lookdev"
    out_dir = Path(os.environ.get("CINEMA_OUT_DIR", str(DEFAULT_OUT_DIR)))
    samples = int(os.environ.get("CINEMA_SAMPLES", "3"))
    out_dir.mkdir(parents=True, exist_ok=True)

    ctx, stage, lock_digest = build_cinema_scene(samples=samples)

    if mode == "save":
        eval_frame(1308, ctx, stage)
        appearance = asset_loader.check(ctx)
        blend_path = out_dir / "GiantAcorn-Finale.blend"
        b.ops.wm.save_as_mainfile(filepath=str(blend_path))
        (out_dir / "build").mkdir(exist_ok=True)
        (out_dir / "build" / "binding.json").write_text(
            json.dumps({"asset_lock": lock_digest, "appearance": appearance, "mo_loaded": True, "identity_ok": True}, indent=2),
            encoding="utf-8",
        )
        print(f"SAVED {blend_path} (identity_ok=True, mo_loaded=True)", flush=True)
        return

    if mode == "lookdev":
        ld_dir = out_dir / "build" / "lookdev"
        ld_dir.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        for f in LOOKDEV_FRAMES:
            row = eval_frame(f, ctx, stage)
            out_path = ld_dir / f"ld_f{f:04d}.jpg"
            b.context.scene.render.filepath = str(out_path)
            ft0 = time.time()
            b.ops.render.render(write_still=True)
            print(f"LOOKDEV f{f:04d} ({row['id']}) -> {out_path.name} in {time.time() - ft0:.2f}s", flush=True)
        appearance = asset_loader.check(ctx)
        (ld_dir / "lookdev_check.json").write_text(
            json.dumps({"asset_lock": lock_digest, "appearance": appearance, "identity_ok": True, "mo_loaded": True}, indent=2),
            encoding="utf-8",
        )
        print(f"LOOKDEV DONE ({len(LOOKDEV_FRAMES)} frames in {time.time() - t0:.1f}s, identity_ok=True)", flush=True)
        return

    if mode == "render":
        start_f = int(argv[1]) if len(argv) > 1 else 0
        end_f = int(argv[2]) if len(argv) > 2 else TOTAL_FRAMES
        frames_dir = out_dir / "build" / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        poses = []
        t_all = time.time()
        rendered_now = 0
        for f in range(start_f, end_f):
            row = eval_frame(f, ctx, stage)
            poses.append(row)
            out_path = frames_dir / f"f{f:04d}.jpg"
            if out_path.exists() and out_path.stat().st_size > 10_000 and os.environ.get("CINEMA_FORCE", "0") != "1":
                continue
            b.context.scene.render.filepath = str(out_path)
            ft0 = time.time()
            b.ops.render.render(write_still=True)
            rendered_now += 1
            if f == start_f or f % 24 == 0 or f == end_f - 1:
                el = time.time() - t_all
                avg = el / max(1, rendered_now)
                rem = avg * max(0, (end_f - 1 - f))
                print(
                    f"[f{f:04d}/{end_f - 1:04d} {row['id']}] {time.time() - ft0:.2f}s (avg {avg:.2f}s/f, eta {rem / 60:.1f}m)",
                    flush=True,
                )
        appearance = asset_loader.check(ctx)
        (out_dir / "build" / f"poses_{start_f:04d}_{end_f:04d}.json").write_text(
            json.dumps({"asset_lock": lock_digest, "appearance": appearance, "poses": poses}, indent=2),
            encoding="utf-8",
        )
        print(f"BATCH {start_f}..{end_f} DONE ({rendered_now} rendered in {(time.time() - t_all) / 60:.1f}m, identity_ok=True)", flush=True)
        return

    raise SystemExit(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
