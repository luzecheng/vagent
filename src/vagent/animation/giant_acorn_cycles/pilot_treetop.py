"""Movie-Grade 2.0 Cycles Vertical Slice Pilot: 《巨无霸橡果 · 高空对决》（卷卷 × 啾啾）.

Designed to rival and surpass `Curly-S01E01` in lighting contrast, 3-layer forest depth,
sculpted micro-expressions, and cinema camera grammar (OTS, Rack Focus, Impact Camera Shake).

300 frames @ 30 fps (0.00s .. 10.00s):
  0.00 - 2.60s  Low-angle golden-hour reach: Curly hangs on his crimson bungee cord with blissful
                concentration tongue-blep, 2-bone IK paw trembling 1.5 cm from the varnished Giant Acorn.
  2.60 - 4.50s  Over-The-Shoulder (OTS) tension two-shot: Pip flutters onto the mossy gnarled oak bough,
                tilts head innocently & chirps -> Curly freezes with glistening crystal sweat drop!
  4.50 - 6.60s  Cinematic Rack Focus (f/1.8): focus shifts past blurred Curly onto Pip's mischievous
                half-lidded side-eye smirk (`Pip_SlyBrow`), connected tangerine foot hooks & SNAPS stem (5.75s)!
  6.60 - 10.00s Intimate portrait closeup + 3-frame Impact Camera Shake: Giant Acorn BONKS Curly's head (7.10s) ->
                3-frame shock lag (7.20s) + staggered one-eye blink + 0.65s Looney-Tunes hang-time ->
                plummet through swirling oak leaves -> Pip peers innocently downward in golden rim light!
"""

from __future__ import annotations

import os
import sys
import time
from math import cos, pi, sin
from pathlib import Path

import bpy as b
import numpy as np
from mathutils import Vector as V

HERE = Path(__file__).resolve().parent
CURLY_DIR = HERE.parent / "curly"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(CURLY_DIR))

from cast import CurlySquirrel, PipDuckling
from felt import finish as apply_curly_felt
from cinema_cast import CinemaAcorn, build_treetop_world
from cinema_kit import (
    TAU,
    clamp,
    configure_cycles_metal,
    lerp,
    make_loft,
    make_obj,
    make_pbr_mat,
    make_tube,
    smootherstep,
    smoothstep,
    spring_impulse,
)

DURATION_S = 10.0
FPS = 30
TOTAL_FRAMES = int(round(DURATION_S * FPS))  # 300 frames

BEAT_PIP_IN = 2.65
BEAT_PIP_LAND = 3.45
BEAT_SNAP = 5.75
BEAT_BONK = 7.10
BEAT_SHOCK_LAG = 7.20
BEAT_DROP = 7.75
BEAT_FINAL_BLINK = 9.55

# 6 Native-HD Lookdev hero frames spanning every cinema beat!
LOOKDEV_TIMES = [1.40, 3.85, 5.48, 5.82, 7.28, 9.52]


def blink_pulse(t: float, center: float, half_w: float = 0.09) -> float:
    d = abs(t - center)
    if d >= half_w:
        return 0.0
    u = 1.0 - d / half_w
    return u * u * (3.0 - 2.0 * u)


def aim_cinema_cam(
    cam,
    eye: tuple[float, float, float],
    target: tuple[float, float, float],
    *,
    lens: float = 55.0,
    fstop: float = 2.4,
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
    cam.data.dof.focus_distance = max(0.20, (fp - e_vec).length)


def place_bungee(bungee, p0: V, p1: V, radius: float = 0.012):
    diff = p1 - p0
    length = diff.length
    if length < 1e-4:
        bungee.location = (0, 0, -10.0)
        return
    bungee.location = (p0 + p1) * 0.5
    bungee.rotation_euler = diff.to_track_quat("Z", "Y").to_euler()
    bungee.scale = (radius / 0.013, radius / 0.013, length)


def attach_micro_expressions(curly: CurlySquirrel, pip: PipDuckling) -> dict:
    """Sculpted micro-expression geometry attached to Curly & Pip (surpassing Curly-S01E01!)."""
    # 1. Curly sculpted happy smile corners (blissful Shot 1!)
    smiles = []
    for sign in (-1.0, 1.0):
        line = make_tube(
            f"Curly_Smile_{'L' if sign < 0 else 'R'}",
            curly.m_mouth_in,
            [
                (sign * 0.012, -0.151, 0.035),
                (sign * 0.026, -0.146, 0.034),
                (sign * 0.040, -0.133, 0.037),
                (sign * 0.052, -0.130, 0.044),
            ],
            [(0.0020, 0.0020), (0.0030, 0.0030), (0.0028, 0.0028), (0.0008, 0.0008)],
            parent=curly.head_pivot,
            segs=12,
        )
        smiles.append(line)

    # 2. Curly glistening refractive crystal sweat drop (Shot 2 dread!)
    m_sweat = make_pbr_mat("Curly_CrystalSweat", "B6EEFF", rough=0.02, coat=1.0, coat_rough=0.01, sss=0.15)
    sweat = make_loft(
        "Curly_SweatDrop",
        m_sweat,
        [(-0.018, 0.007, 0.007, 0, 0), (-0.008, 0.011, 0.011, 0, 0), (0.016, 0.0015, 0.0015, 0, 0)],
        parent=curly.head_pivot,
        loc=(-0.095, -0.092, 0.142),
        segs=18,
    )
    sweat.scale = (0.0001, 0.0001, 0.0001)

    # 3. Pip sculpted cheeky/mischievous eyebrows (enables hilarious sly side-eye smirk before SNAP!)
    m_pip_brow = make_pbr_mat("Pip_SlyBrowMat", "A36B12", rough=0.58, sheen=0.4)
    pip_brows = {}
    for side, sign in (("L", -1.0), ("R", 1.0)):
        bp = make_obj(f"Pip_SlyBrowPiv_{side}", None, pip.head_pivot, loc=(sign * 0.044, -0.086, 0.118))
        make_tube(
            f"Pip_SlyBrow_{side}",
            m_pip_brow,
            [(-0.024, 0.005, -0.003), (0.0, -0.003, 0.004), (0.024, 0.005, -0.002)],
            [(0.0018, 0.0018), (0.0036, 0.0032), (0.0016, 0.0016)],
            parent=bp,
            segs=12,
        )
        bp.scale = (0.0001, 0.0001, 0.0001)
        pip_brows[side] = bp

    return {"smiles": smiles, "sweat": sweat, "pip_brows": pip_brows}


def eval_pilot(t: float, curly: CurlySquirrel, pip: PipDuckling, acorn: CinemaAcorn, world: dict, fx: dict, cam):
    anchor = V((-0.78, 0.14, 0.92))
    pip_foot_r = b.data.objects.get("Pip_Foot_R")
    pip_perch = V((0.33, -0.04, 0.415))

    # Ambient breeze across 260+ botanical oak leaves & drifting golden dust motes
    for lf, base_rot, ph in world["leaves"]:
        lf.rotation_euler = (base_rot[0] + 0.042 * sin(t * 2.1 + ph), base_rot[1] + 0.032 * cos(t * 1.7 + ph), base_rot[2])
    for mo, (mx, my, mz), ph in world["motes"]:
        mo.location = (mx + 0.030 * sin(t * 0.65 + ph), my + 0.018 * cos(t * 0.50 + ph), mz + 0.026 * sin(t * 0.85 + ph * 1.3))

    branch_dip = -0.040 * spring_impulse(t - BEAT_PIP_LAND, freq_hz=3.8, damping=0.26) if t >= BEAT_PIP_LAND else 0.0
    world["hero_branch"].rotation_euler = (0.0, branch_dip, 0.0)

    # Reset transient props & micro-expressions
    acorn.sparkle.scale = (0.0001, 0.0001, 0.0001)
    for sp in acorn.splinters:
        sp.location = (0.08, -0.03, -10.0)
    for fl in world["fall_leaves"]:
        fl.location = (0.0, 0.0, -10.0)
    for sm in fx["smiles"]:
        sm.scale = (0.0001, 0.0001, 0.0001)
    fx["sweat"].scale = (0.0001, 0.0001, 0.0001)
    for bp in fx["pip_brows"].values():
        bp.scale = (0.0001, 0.0001, 0.0001)
    if pip_foot_r is not None:
        pip_foot_r.location = (0.042, -0.008, 0.0)
        pip_foot_r.rotation_euler = (0.0, 0.0, 0.14)

    # Acorn hanging & snapping trajectory
    if t < BEAT_SNAP:
        sway = 0.034 * sin(t * 1.8) + 0.45 * branch_dip
        acorn.root.location = (0.08, -0.03, 0.34 + 0.45 * branch_dip)
        acorn.root.rotation_euler = (0.022 * cos(t * 1.5), sway, 0.0)
    elif t < 6.60:
        dt = t - BEAT_SNAP
        acorn.root.location = (lerp(0.08, -0.14, clamp(dt / 0.85)), lerp(-0.03, -0.10, clamp(dt / 0.85)), 0.34 - 0.5 * 3.8 * dt * dt)
        acorn.root.rotation_euler = (0.4 * dt, -1.6 * dt, 0.0)
        for k, sp in enumerate(acorn.splinters):
            ang = TAU * k / len(acorn.splinters) + 0.35
            sp.location = (acorn.snap_point.x + cos(ang) * 0.34 * dt, acorn.snap_point.y + sin(ang) * 0.22 * dt, acorn.snap_point.z + 0.30 * dt - 2.2 * dt * dt)
            sp.rotation_euler = (dt * 14.0, dt * 10.0, ang)

    # =========================================================================
    # SHOT 1 (0.00 - 2.60s): DREAMY LOW-ANGLE GOLDEN REACH (HERO CLOSEUP)
    # =========================================================================
    if t < 2.60:
        u = smootherstep(0.0, 2.60, t)
        cpos = V((lerp(-0.43, -0.31, u), -0.05, 0.02 + 0.030 * sin(t * 1.5)))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.07, 0.09, 0.72)
        tremble = 0.007 * sin(t * 16.0) * smoothstep(1.1, 2.4, t)
        hand_r = V((lerp(-0.17, -0.09, u), -0.14 + tremble, 0.37 + 0.018 * sin(t * 1.5)))
        curly.pose(
            body_lean=(0.06, 0.08, 0.0),
            body_bob=0.007 * sin(t * 2.0),
            head_rot=(-0.08, 0.08, 0.26),
            squint_l=0.28,
            squint_r=0.14,
            lower_lid_l=0.22,
            lower_lid_r=0.16,
            brow_l_h=0.008,
            brow_r_h=0.012,
            tongue_out=0.88,
            tail_sway=0.09 * sin(t * 2.2),
            hand_r_world=hand_r,
            working_reach=0.85,
            comb_world_euler=(0.0, -0.4, 0.2),
            look_target=V((0.08, -0.03, 0.34)),
        )
        for sm in fx["smiles"]:
            sm.scale = (1.0, 1.0, 1.0)
        sc = 0.85 + 0.25 * sin(t * 5.2)
        acorn.sparkle.scale = (sc, sc, sc)
        acorn.sparkle.rotation_euler = (0.0, t * 0.9, 0.0)
        place_bungee(world["bungee"], anchor, cpos + V((-0.02, 0.05, 0.22)))

        pip.root.location = (2.4, 0.35, 1.35)
        aim_cinema_cam(
            cam,
            eye=(lerp(-0.20, -0.14, u), lerp(-1.38, -1.18, u), lerp(0.30, 0.36, u)),
            target=(lerp(-0.11, -0.07, u), -0.04, 0.38),
            lens=66.0,
            fstop=2.0,
            focus_point=(-0.06, -0.04, 0.38),
        )

    # =========================================================================
    # SHOT 2 (2.60 - 4.50s): OVER-THE-SHOULDER (OTS) CINEMA TWO-SHOT!
    # =========================================================================
    elif t < 4.50:
        lt = t - 2.60
        cpos = V((-0.31, -0.05, 0.04))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.07, 0.09, 0.72)
        place_bungee(world["bungee"], anchor, cpos + V((-0.02, 0.05, 0.22)))

        gu = smootherstep(0.05, 0.85, lt)
        ppos = V((lerp(1.55, pip_perch.x, gu), lerp(0.20, pip_perch.y, gu), lerp(1.12, pip_perch.z + 0.45 * branch_dip, gu)))
        pip.root.location = ppos
        pip.root.rotation_euler = (0.12 * (1.0 - gu), 0.10 * (1.0 - gu), -0.72)
        flap = abs(sin(lt * 18.0)) * (1.0 - smoothstep(0.75, 1.05, lt))
        land_jolt = spring_impulse(t - BEAT_PIP_LAND, freq_hz=4.5, damping=0.22) if t >= BEAT_PIP_LAND else 0.0
        chirp = smoothstep(1.12, 1.30, lt) * (1.0 - smoothstep(1.42, 1.64, lt))
        pip.pose(
            body_bob=0.014 * land_jolt,
            body_squash=1.0 - 0.12 * abs(land_jolt),
            head_rot=(0.04, -0.18 * smoothstep(0.95, 1.35, lt), 0.24 * smoothstep(0.95, 1.35, lt)),
            blink=blink_pulse(t, 4.10, 0.09),
            happy_squint=0.45 * chirp,
            bill_open=0.75 * chirp,
            wing_flap=0.85 * flap + 0.35 * chirp,
            curl_amount=1.0 + 0.18 * land_jolt,
            curl_whip_x=0.22 * land_jolt,
            look_target=cpos + V((0.0, -0.05, 0.42)),
        )

        # Curly freezes in dread + glistening crystal sweat drop slides down temple!
        shock = smoothstep(0.85, 1.25, lt)
        sweat_u = smoothstep(1.10, 1.75, lt)
        curly.pose(
            body_lean=(0.06, 0.08 - 0.05 * shock, 0.0),
            head_rot=(-0.08 - 0.06 * shock, 0.06 - 0.10 * shock, 0.28 + 0.14 * shock),
            squint_l=blink_pulse(t, 3.62, 0.075),
            squint_r=blink_pulse(t, 3.62, 0.075),
            brow_l_h=lerp(0.008, 0.024, shock),
            brow_r_h=lerp(0.010, 0.026, shock),
            pupil_scale=lerp(1.0, 0.70, shock),
            jaw_open=0.28 * shock,
            tongue_out=max(0.0, 0.85 * (1.0 - shock * 1.4)),
            tail_sway=0.04 * sin(t * 2.0) * (1.0 - shock),
            hand_r_world=V((-0.09, -0.14, 0.37)),
            working_reach=0.85,
            comb_world_euler=(0.0, -0.4, 0.2),
            look_target=ppos + V((0.0, -0.02, 0.24)),
        )
        if sweat_u > 0.05:
            fx["sweat"].scale = (sweat_u, sweat_u, sweat_u)
            fx["sweat"].location = (-0.095, -0.092, lerp(0.152, 0.115, sweat_u))

        # Cinematic OTS angle widened cleanly (50mm) so Curly's stunned face + crystal sweat drop & Pip both breathe!
        aim_cinema_cam(
            cam,
            eye=(-0.44, -1.62, 0.48),
            target=(0.03, -0.04, 0.44),
            lens=50.0,
            fstop=2.5,
            focus_point=(0.22, -0.04, 0.50),
        )

    # =========================================================================
    # SHOT 3 (4.50 - 6.60s): CINEMATIC RACK FOCUS -> PIP SLY SIDE-EYE SMIRK & SNAP!
    # =========================================================================
    elif t < 6.60:
        cpos = V((-0.31, -0.05, 0.04))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.07, 0.09, 0.72)
        curly.pose(
            body_lean=(0.06, 0.03, 0.0),
            head_rot=(-0.14, -0.04, 0.40),
            brow_l_h=0.028,
            brow_r_h=0.028,
            pupil_scale=0.62,
            jaw_open=0.72 if t > BEAT_SNAP else 0.30,
            hand_r_world=V((-0.09, -0.14, 0.37)),
            working_reach=0.85,
            comb_world_euler=(0.0, -0.4, 0.2),
            look_target=acorn.snap_point,
        )
        place_bungee(world["bungee"], anchor, cpos + V((-0.02, 0.05, 0.22)))

        lift = smootherstep(4.92, 5.60, t) * (1.0 - smootherstep(5.98, 6.48, t))
        flick = smoothstep(5.66, 5.77, t) * (1.0 - smoothstep(5.80, 6.08, t))
        pip.root.location = pip_perch + V((-0.055 * lift, 0.0, 0.0))
        pip.root.rotation_euler = (0.0, 0.0, -0.82)
        if pip_foot_r is not None:
            pip_foot_r.location = (lerp(0.042, 0.018, lift) - 0.014 * flick, lerp(-0.008, -0.058, lift) - 0.025 * flick, lerp(0.0, 0.068, lift))
            pip_foot_r.rotation_euler = (1.18 * lift + 0.50 * flick, 0.0, 0.14 - 0.38 * lift)

        snap_dt = t - BEAT_SNAP
        curl_boing = spring_impulse(snap_dt, freq_hz=4.8, damping=0.22) if snap_dt > 0 else 0.0
        snap_burst = clamp(snap_dt / 0.35, 0.0, 1.0) if 0 < snap_dt < 0.35 else 0.0

        # Pip's hilarious cheeky side-eye smirk (half-lidded asymmetric squint + sculpted sly eyebrows!)
        sly = smoothstep(4.65, 5.15, t) * (1.0 - smoothstep(5.90, 6.30, t))
        for side, sign in (("L", -1.0), ("R", 1.0)):
            bp = fx["pip_brows"][side]
            bp.scale = (1.0, 1.0, 1.0) if sly > 0.05 else (0.0001, 0.0001, 0.0001)
            bp.location = (sign * 0.044, -0.087, 0.114 + (0.004 if side == "R" else -0.006) * sly)
            bp.rotation_euler = (0.0, sign * (-0.32 if side == "L" else 0.18) * sly, 0.0)

        pip.pose(
            body_tilt=(0.14 * lift, -0.18 * lift, 0.0),
            head_rot=(0.06 * lift, -0.18, 0.22),
            blink=max(blink_pulse(t, 6.32, 0.10), 0.34 * sly),  # cheeky half-lidded side-eye!
            happy_squint=max(0.28 * sly, 0.38 * smoothstep(5.80, 6.20, t)),
            wing_flap=0.25 * lift + 0.34 * abs(curl_boing),
            curl_amount=1.0 + 0.30 * curl_boing,
            curl_whip_x=0.34 * curl_boing,
            snap_burst=snap_burst,
            look_target=acorn.snap_point if t < BEAT_SNAP else V((-0.14, -0.10, 0.0)),
        )

        # Rack Focus smoothly pulls from foreground Curly -> razor-sharp onto Pip's sly eye & foot!
        rf = smootherstep(4.50, 5.15, t)
        fp = V((-0.24, -0.06, 0.42)).lerp(V((0.26, -0.04, 0.56)), rf)
        aim_cinema_cam(
            cam,
            eye=(0.14, -1.32, 0.57),
            target=(0.18, -0.04, 0.54),
            lens=70.0,
            fstop=1.8,
            focus_point=tuple(fp),
        )

    # =========================================================================
    # SHOT 4 (6.60 - 10.00s): BONK + IMPACT CAMERA SHAKE + STAGGERED BLINK -> PLUMMET -> PIP TAG!
    # =========================================================================
    else:
        pip.root.location = pip_perch
        pip.root.rotation_euler = (0.0, 0.0, -0.72)

        if t < BEAT_BONK:
            u = (t - 6.60) / (BEAT_BONK - 6.60)
            cpos = V((-0.24, -0.06, 0.02))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.0, 0.0, 0.14)
            az = lerp(1.18, 0.72, u * u)
            acorn.root.location = (-0.24, -0.06, az)
            acorn.root.rotation_euler = (0.14, -0.22, 0.0)
            curly.pose(
                head_rot=(0.28 * u, 0.0, 0.0),
                brow_l_h=0.028,
                brow_r_h=0.028,
                pupil_scale=0.55,
                jaw_open=0.85,
                ear_pin=0.45 * u,
                hand_r_world=cpos + V((0.16, -0.12, 0.24)),
                working_reach=0.0,
                look_target=V((-0.24, -0.06, az)),
            )
            place_bungee(world["bungee"], anchor, cpos + V((-0.02, 0.05, 0.22)))
            aim_cinema_cam(cam, (-0.26, -1.30, 0.42), (-0.24, -0.06, 0.43), lens=56.0, fstop=2.2, focus_point=(-0.24, -0.06, 0.43))

        elif t < BEAT_DROP:
            # BONK!! Tight comedy portrait (keeps stiff legs cleanly below frame!) + 3-frame Impact Camera Shake!
            dt = t - BEAT_BONK
            vib = spring_impulse(dt, freq_hz=8.5, damping=0.24)
            cam_shake_x = 0.022 * spring_impulse(dt, freq_hz=18.0, damping=0.35)
            cam_shake_z = 0.028 * spring_impulse(dt, freq_hz=14.0, damping=0.32)
            cam_roll = 0.045 * spring_impulse(dt, freq_hz=15.0, damping=0.35)

            lag = smoothstep(BEAT_SHOCK_LAG, BEAT_SHOCK_LAG + 0.08, t)
            cpos = V((-0.24, -0.06, 0.00 + 0.020 * vib))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.0, 0.0, 0.14)

            # Staggered comedic one-eye blink right at t=7.28s (visible in Lookdev Frame 5!)
            bl = blink_pulse(t, 7.28, 0.085)
            br = blink_pulse(t, 7.46, 0.085)
            curly.pose(
                body_squash=0.80 - 0.07 * vib,
                body_bob=-0.032,
                head_rot=(-0.05 * vib, 0.08 * vib, 0.0),
                squint_l=bl,
                squint_r=br,
                brow_l_h=0.044 * lag,
                brow_r_h=0.044 * lag,
                pupil_scale=0.45,
                jaw_open=0.25 + 0.85 * lag,
                ear_pin=0.95,
                tail_puff=1.24,
                hand_r_world=cpos + V((0.17, -0.12, 0.19 + 0.03 * lag)),
                working_reach=0.0,
                look_target=V((-0.26, -1.30, 0.42)),
            )
            acorn.root.location = (-0.24, -0.06, 0.65 + 0.04 * vib)
            acorn.root.rotation_euler = (0.08 * vib, 0.12 * vib, 0.0)
            place_bungee(world["bungee"], anchor, cpos + V((-0.02, 0.05, 0.20)))
            aim_cinema_cam(
                cam,
                (-0.26 + cam_shake_x, -1.26, 0.43 + cam_shake_z),
                (-0.24, -0.06, 0.44),
                lens=58.0,
                fstop=2.2,
                focus_point=(-0.24, -0.06, 0.42),
                roll=cam_roll,
            )

        elif t < 9.15:
            dt = t - BEAT_DROP
            z = -0.5 * 4.8 * dt * dt
            cpos = V((-0.24, -0.06, z))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.28 * dt, 0.22 * dt, 0.14)
            curly.pose(
                brow_l_h=0.040,
                brow_r_h=0.040,
                pupil_scale=0.50,
                jaw_open=1.0,
                ear_pin=0.9,
                tail_puff=1.22,
                hand_r_world=cpos + V((0.02, -0.14, 0.34)),
                working_reach=0.5,
                look_target=V((-0.26, -1.48, 0.36)),
            )
            acorn.root.location = (-0.24, -0.18, z + 0.36)
            acorn.root.rotation_euler = (0.28 * dt, 0.22 * dt, 0.0)
            world["bungee"].location = (0, 0, -10.0)
            for k, fl in enumerate(world["fall_leaves"]):
                ang = k * 1.1 + dt * 3.5
                fl.location = (-0.24 + 0.34 * cos(ang), -0.06 + 0.22 * sin(ang), 0.35 - 1.45 * dt - 0.14 * (k % 3))
                fl.rotation_euler = (dt * 4.5 + k, dt * 3.2, ang)
            aim_cinema_cam(cam, (-0.26, -1.48, 0.40), (-0.24, -0.06, lerp(0.32, -0.35, smoothstep(0.0, 1.1, dt))), lens=50.0, fstop=2.5, focus_point=(-0.24, -0.06, max(-1.2, z + 0.28)))

        else:
            # Punchline Tag: Intimate golden-rim portrait of Pip peering down innocently & blinking!
            lt = t - 9.15
            curly.root.location = (0.0, 0.0, -10.0)
            acorn.root.location = (0.0, 0.0, -10.0)
            world["bungee"].location = (0, 0, -10.0)
            pip.pose(
                head_rot=(-0.26, -0.22, 0.16),
                blink=blink_pulse(t, BEAT_FINAL_BLINK, 0.10),
                happy_squint=0.38,
                wing_flap=0.42 * abs(sin(lt * 14.0)),
                curl_amount=1.0 + 0.06 * sin(lt * 5.0),
                look_target=V((-0.24, -0.25, -0.9)),
            )
            aim_cinema_cam(cam, (0.22, -1.24, 0.68), (0.33, -0.04, 0.61), lens=72.0, fstop=1.8, focus_point=(0.33, -0.04, 0.61))


def setup_scene():
    for col in (b.data.objects, b.data.materials, b.data.meshes, b.data.hair_curves, b.data.worlds):
        for item in list(col):
            col.remove(item, do_unlink=True)

    samples = int(os.environ.get("PILOT_SAMPLES", "22"))
    res_x = int(os.environ.get("PILOT_W", "720"))
    res_y = int(os.environ.get("PILOT_H", "1280"))
    dev = configure_cycles_metal(samples=samples, res_x=res_x, res_y=res_y, fps=FPS)
    print(f"GiantAcorn v2.0 Cycles ready | device={dev} | {res_x}x{res_y} | samples={samples}", flush=True)

    rng = np.random.default_rng(777)
    world = build_treetop_world(rng)
    curly = CurlySquirrel(loc=(-0.36, -0.05, 0.02), yaw=0.72)
    pip = PipDuckling(loc=(0.33, -0.04, 0.415), yaw=-0.72)
    acorn = CinemaAcorn(loc=(0.08, -0.03, 0.34), scale_val=0.62)
    fx = attach_micro_expressions(curly, pip)

    # Apply the exact 115,000+ wool felt hair curves from 《卷卷照相馆》 (`curly/felt.py`)!
    apply_curly_felt()

    cam_d = b.data.cameras.new("Pilot_Cinema_Cam")
    cam_d.clip_start = 0.05
    cam_d.clip_end = 250.0
    cam = b.data.objects.new("Pilot_Cinema_Cam", cam_d)
    b.context.scene.collection.objects.link(cam)
    b.context.scene.camera = cam
    return curly, pip, acorn, world, fx, cam


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) < 2:
        raise SystemExit("Usage: blender -b -P pilot_treetop.py -- <project_dir> <lookdev|save|render> [start] [end]")
    project = Path(argv[0]).resolve()
    mode = argv[1]

    curly, pip, acorn, world, fx, cam = setup_scene()
    s = b.context.scene

    if mode == "save":
        eval_pilot(5.48, curly, pip, acorn, world, fx, cam)
        out = project / "GiantAcorn_Pilot_Cycles.blend"
        out.parent.mkdir(parents=True, exist_ok=True)
        b.ops.wm.save_as_mainfile(filepath=str(out))
        print(f"Saved editable Cycles v2.0 blend: {out}", flush=True)
        return

    if mode == "lookdev":
        ld = project / "build" / "lookdev_v2"
        ld.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        for idx, ts in enumerate(LOOKDEV_TIMES):
            eval_pilot(ts, curly, pip, acorn, world, fx, cam)
            s.render.filepath = str(ld / f"v2_ld_{idx:02d}_t{ts:05.2f}.jpg")
            b.ops.render.render(write_still=True)
        print(f"Cycles v2.0 Native-HD Lookdev rendered {len(LOOKDEV_TIMES)} frames in {time.time() - t0:.1f}s -> {ld}", flush=True)
        return

    if mode == "render":
        start_f = int(argv[2]) if len(argv) > 2 else 0
        end_f = int(argv[3]) if len(argv) > 3 else TOTAL_FRAMES
        frames_dir = project / "build" / "frames_v2"
        frames_dir.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        done = 0
        for f in range(start_f, end_f):
            fp = frames_dir / f"f{f:04d}.jpg"
            if fp.is_file() and fp.stat().st_size > 4000:
                continue
            eval_pilot(f / FPS, curly, pip, acorn, world, fx, cam)
            s.render.filepath = str(fp)
            b.ops.render.render(write_still=True)
            done += 1
            if done % 15 == 0:
                elapsed = time.time() - t0
                rate = done / max(0.1, elapsed)
                rem = (end_f - f - 1) / max(0.01, rate)
                print(f"[Pilot v2 {start_f}-{end_f}] frame {f}/{end_f} ({rate:.2f} fps, ~{rem:.0f}s left)", flush=True)
        print(f"Finished Cycles v2.0 Pilot [{start_f}, {end_f}) ({done} new frames) in {time.time() - t0:.1f}s", flush=True)
        return

    raise SystemExit(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
