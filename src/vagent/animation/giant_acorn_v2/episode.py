"""V2 Full Short Film Episode Engine: 《巨无霸橡果 · 高空对决 · V2》（24.0s / 720 frames @ 30 fps）.

Reuses Codex's locked `Curly-V2/library` characters (CurlySquirrel 卷卷 & PipDuckling 啾啾)
via `v2.asset_loader.load()` with strict SHA-256 identity verification (`asset_loader.check(ctx)`).

Single integer 30fps master clock shared with `sound.py`, `production.py`, and V2 QA:
  S01 (f   0..119,  0.00- 4.00s,  720x1280): Treetop discovery -> Curly adjusts bowtie & puffs chest
  S02 (f 120..239,  4.00- 8.00s,  720x1280): Bungee swing apex -> dreamy slow-mo reach + tongue blep
  S03 (f 240..359,  8.00-12.00s,  720x1280): Pip flutters onto mossy oak limb -> OTS standoff + sweat drop
  S04 (f 360..509, 12.00-17.00s,  720x1280): f/1.8 Rack Focus -> sly side-eye -> tease tap -> 22f hold -> SNAP
  S05 (f 510..629, 17.00-21.00s, 1080x1920): Native-1080p BONK + 5-part cascade lag (+2/+4/+6/+8/+12f) -> plummet
  S06 (f 630..719, 21.00-24.00s,  720x1280): Pip peers down -> discovers tiny Baby Acorn -> happy tap finale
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
from mathutils import Vector as V

HERE = Path(__file__).resolve().parent
ANIM_DIR = HERE.parent
V2_DIR = ANIM_DIR / "v2"
CYCLES_DIR = ANIM_DIR / "giant_acorn_cycles"
CURLY_DIR = ANIM_DIR / "curly"

for _p in (str(ANIM_DIR), str(V2_DIR), str(CYCLES_DIR), str(CURLY_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from v2 import asset_loader
from v2.assets import verify as verify_library
from giant_acorn_cycles.cinema_kit import TAU, clamp, lerp, smootherstep, smoothstep, spring_impulse
from giant_acorn_v2.clock import (
    BEAT_BABY_SPOT,
    BEAT_BABY_TAP,
    BEAT_BLINK_L,
    BEAT_BLINK_R,
    BEAT_BONK,
    BEAT_BOWTIE,
    BEAT_CHEST,
    BEAT_CHIRP,
    BEAT_CRASH,
    BEAT_CURL_END,
    BEAT_DROP,
    BEAT_FINAL_BLINK,
    BEAT_HOLD_END,
    BEAT_HOLD_START,
    BEAT_LOOKUP,
    BEAT_PIP_IN,
    BEAT_PIP_LAND,
    BEAT_PIP_PEEK,
    BEAT_REACH,
    BEAT_SLY,
    BEAT_SNAP,
    BEAT_SPARKLE,
    BEAT_SWEAT,
    BEAT_SWING,
    BEAT_TEASE,
    CASCADE_BODY_F,
    CASCADE_BROW_F,
    CASCADE_EYE_F,
    CASCADE_MOUTH_F,
    CASCADE_TAIL_F,
    CURLY_V2_LIBRARY,
    DEFAULT_OUT_DIR,
    DURATION_S,
    FPS,
    LOOKDEV_FRAMES,
    SCENES,
    TOTAL_FRAMES,
)
from giant_acorn_v2.world import build_v2_forest_stage

# Anchor points
BUNGEE_ANCHOR = V((-0.78, 0.14, 0.92))
# Pip perches cleanly on top of Oak_PipPerchLimb (zero root slip once landed!)
PIP_PERCH = V((0.305, -0.042, 0.414))


def blink_pulse_f(f: float, center_f: float, half_w_f: float = 2.6) -> float:
    d = abs(f - center_f)
    if d >= half_w_f:
        return 0.0
    u = 1.0 - d / half_w_f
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
        bungee.location = (0.0, 0.0, -10.0)
        return
    bungee.location = (p0 + p1) * 0.5
    bungee.rotation_euler = diff.to_track_quat("Z", "Y").to_euler()
    bungee.scale = (radius / 0.013, radius / 0.013, length)


def hide_film_stage_extras(ctx: dict) -> None:
    """Hide ONLY Curly-V2's indoor photo-studio insert props (finder, comb, tripod, extras).

    NEVER hide `tie` (Curly's teal bowtie), `thumb` (Curly's right thumb), or `crown` (Pip's golden '?' curl)!
    """
    for key in ("finder", "comb", "tripod"):
        ob = ctx.get(key)
        if ob is not None and hasattr(ob, "location"):
            ob.location = (0.0, 0.0, -45.0)
            ob.hide_render = True
            for ch in getattr(ob, "children_recursive", []):
                ch.hide_render = True
    for ob in ctx.get("extras", []):
        if ob is not None and hasattr(ob, "location"):
            ob.location = (0.0, 0.0, -45.0)
            ob.hide_render = True
            for ch in getattr(ob, "children_recursive", []):
                ch.hide_render = True


def configure_v2_cycles_cpu(samples: int = 4, res: tuple[int, int] = (720, 1280)) -> None:
    """Configure V2 Cycles CPU + OpenImageDenoise + persistent data (fast & immune to Metal black-shader bug)."""
    s = b.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = samples
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.035
    s.cycles.use_denoising = True
    s.cycles.denoiser = "OPENIMAGEDENOISE"
    s.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    s.cycles.denoising_use_gpu = False
    s.cycles.use_animated_seed = False
    s.cycles.seed = 42
    s.cycles.max_bounces = 6
    s.cycles.diffuse_bounces = 3
    s.cycles.glossy_bounces = 3
    s.cycles.transmission_bounces = 4
    s.cycles.transparent_max_bounces = 4
    s.cycles.volume_bounces = 0
    s.cycles.sample_clamp_direct = 8.0
    s.cycles.sample_clamp_indirect = 4.0
    s.render.use_persistent_data = True

    s.render.resolution_x = res[0]
    s.render.resolution_y = res[1]
    s.render.resolution_percentage = 100
    s.render.fps = FPS
    s.render.fps_base = 1.0
    s.render.image_settings.file_format = "JPEG"
    s.render.image_settings.quality = 95

    s.view_settings.view_transform = "AgX"
    try:
        s.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    s.view_settings.exposure = -1.34
    s.view_settings.gamma = 1.0


def set_scene_resolution_for_frame(f: int) -> tuple[int, int]:
    """Native 1080x1920 for hero climax S05 (f 510..629); native 720x1280 for S01..S04 & S06."""
    res = (1080, 1920) if 510 <= f < 630 else (720, 1280)
    s = b.context.scene
    if s.render.resolution_x != res[0] or s.render.resolution_y != res[1]:
        s.render.resolution_x = res[0]
        s.render.resolution_y = res[1]
    return res


def _pose_pip_kick_foot(pip, pip_foot_r, lift: float, flick: float, target_world: V) -> None:
    """Keep Pip_Foot_L 100% anchored on mossy branch while extending Pip_Foot_R toward acorn rim cleanly!"""
    if pip_foot_r is None:
        return
    base_loc = V((0.042, -0.008, 0.0))
    if lift <= 1e-4 and flick <= 1e-4:
        pip_foot_r.location = base_loc
        pip_foot_r.rotation_euler = (0.0, 0.0, 0.14)
        return
    b.context.view_layer.update()
    inv = pip.root.matrix_world.inverted()
    tgt_local = inv @ target_world
    # Clamp foot excursion strictly within anatomical duck-leg reach (<= 0.095m from hip/ankle root)
    delta = tgt_local - base_loc
    max_reach = 0.088
    if delta.length > max_reach:
        delta = delta.normalized() * max_reach
    u = clamp(lift + 0.35 * flick)
    # Curved anticipation lift arc
    arc_z = 0.022 * sin(clamp(lift, 0.0, 1.0) * pi)
    pip_foot_r.location = base_loc + delta * u + V((0.0, 0.0, arc_z))
    pip_foot_r.rotation_euler = (1.12 * lift + 0.48 * flick, 0.0, 0.14 - 0.32 * lift)


def eval_frame(f: int, ctx: dict, stage: dict) -> dict:
    """Evaluate exact deterministic pose, camera & physics at integer frame `f` (0..719)."""
    t = f / FPS
    curly = ctx["curly"]
    pip = ctx["pip"]
    cam = ctx["cam"]
    acorn = stage["acorn"]
    baby_acorn = stage["baby_acorn"]
    pip_foot_r = b.data.objects.get("Pip_Foot_R")
    pip_foot_l = b.data.objects.get("Pip_Foot_L")

    # 1. Ambient forest breeze (260+ oak leaves & 60 sunlit golden dust motes)
    for lf, base_rot, ph in stage["leaves"]:
        lf.rotation_euler = (
            base_rot[0] + 0.038 * sin(t * 2.0 + ph),
            base_rot[1] + 0.028 * cos(t * 1.65 + ph),
            base_rot[2],
        )
    for mo, (mx, my, mz), ph in stage["motes"]:
        mo.location = (
            mx + 0.028 * sin(t * 0.62 + ph),
            my + 0.016 * cos(t * 0.48 + ph),
            mz + 0.024 * sin(t * 0.80 + ph * 1.3),
        )

    # Elastic oak bough recoil when Pip lands at BEAT_PIP_LAND
    land_dt = (f - BEAT_PIP_LAND) / FPS
    branch_dip = -0.038 * spring_impulse(land_dt, freq_hz=3.8, damping=0.26) if f >= BEAT_PIP_LAND else 0.0
    stage["hero_branch"].rotation_euler = (0.0, branch_dip, 0.0)
    # Branch displacement at PIP_PERCH (distance ~1.05m from hero_branch pivot at x=1.35)
    perch_dz = 1.05 * math.sin(branch_dip)  # exact lever arm so Pip's left foot rides branch surface!
    perch_now = V((PIP_PERCH.x, PIP_PERCH.y, PIP_PERCH.z - perch_dz))

    # 2. Reset transient props & micro-expressions
    acorn.sparkle.scale = (0.0001, 0.0001, 0.0001)
    for sp in acorn.splinters:
        sp.location = (0.08, -0.03, -10.0)
    for fl in stage["fall_leaves"]:
        fl.location = (0.0, 0.0, -10.0)
    for sm in stage["smiles"]:
        sm.scale = (0.0001, 0.0001, 0.0001)
    stage["sweat"].scale = (0.0001, 0.0001, 0.0001)
    for bp in stage["pip_brows"].values():
        bp.scale = (0.0001, 0.0001, 0.0001)
    if pip_foot_r is not None:
        pip_foot_r.location = (0.042, -0.008, 0.0)
        pip_foot_r.rotation_euler = (0.0, 0.0, 0.14)
    if pip_foot_l is not None:
        pip_foot_l.location = (-0.042, -0.008, 0.0)
        pip_foot_l.rotation_euler = (0.0, 0.0, -0.14)

    # Baby Acorn resting calmly on branch until Scene 6 tap bounce
    baby_tap_dt = (f - BEAT_BABY_TAP) / FPS
    baby_hop = 0.026 * abs(spring_impulse(baby_tap_dt, freq_hz=5.5, damping=0.28)) if f >= BEAT_BABY_TAP else 0.0
    baby_roll = 0.35 + (0.45 * spring_impulse(baby_tap_dt, freq_hz=4.0, damping=0.25) if f >= BEAT_BABY_TAP else 0.0)
    baby_acorn.location = (-0.92, -0.25, 0.015 + baby_hop)
    baby_acorn.rotation_euler = (0.22, 0.72, baby_roll)

    # 3. Giant Acorn physics (hanging -> tease wobble -> SNAP & fall -> BONK & plummet)
    tease_dt = (f - BEAT_TEASE) / FPS
    tease_wobble = 0.24 * spring_impulse(tease_dt, freq_hz=3.2, damping=0.24) if BEAT_TEASE <= f < BEAT_SNAP else 0.0
    if f < BEAT_SNAP:
        sway = 0.030 * sin(t * 1.75) - 0.55 * perch_dz + tease_wobble
        acorn.root.location = (0.08, -0.03, 0.34 - perch_dz)
        acorn.root.rotation_euler = (0.020 * cos(t * 1.45), sway, 0.0)
    elif f < 510:
        dt = (f - BEAT_SNAP) / FPS
        acorn.root.location = (
            lerp(0.08, -0.16, clamp(dt / 0.85)),
            lerp(-0.03, -0.10, clamp(dt / 0.85)),
            0.34 - 0.5 * 3.9 * dt * dt,
        )
        acorn.root.rotation_euler = (0.45 * dt, -1.75 * dt, 0.0)
        for k, sp in enumerate(acorn.splinters):
            ang = TAU * k / len(acorn.splinters) + 0.35
            sp.location = (
                acorn.snap_point.x + cos(ang) * 0.36 * dt,
                acorn.snap_point.y + sin(ang) * 0.24 * dt,
                acorn.snap_point.z + 0.32 * dt - 2.3 * dt * dt,
            )
            sp.rotation_euler = (dt * 15.0, dt * 11.0, ang)

    # Track exact channels for V2 QA verification
    qa_channels: dict = {}

    # =========================================================================
    # S01 (f 0..119, 0.00-4.00s): TREETOP DISCOVERY & CURLY BOWTIE PREP
    # =========================================================================
    if f < 120:
        pip.root.location = (2.6, 0.45, 1.45)
        pip.pose(look_target=V((0.0, 0.0, 0.3)))

        # Sunlit golden sparkle shimmer on the Giant Acorn
        sc = 0.72 + 0.34 * sin(t * 4.8)
        acorn.sparkle.scale = (sc, sc, sc)
        acorn.sparkle.rotation_euler = (0.0, t * 0.85, 0.0)

        # Curly perched lower on his crimson bungee cord, beaming up & straightening his teal bowtie!
        cpos = V((-0.46, -0.08, -0.10 + 0.016 * sin(t * 1.8)))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.05, 0.04, 0.44)
        place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.22)))

        bowtie_u = smoothstep(64, 76, f) * (1.0 - smoothstep(82, 96, f))
        chest_u = smoothstep(92, 102, f) * (1.0 - smoothstep(108, 118, f))
        hand_rest = cpos + V((0.15, -0.12, 0.22))
        hand_tie = cpos + V((0.05, -0.15, 0.295))
        hand_chest = cpos + V((0.06, -0.16, 0.26))
        hand_r = hand_rest.lerp(hand_tie, bowtie_u).lerp(hand_chest, chest_u)

        curly.pose(
            body_lean=(-0.05 - 0.05 * chest_u, 0.04, 0.0),
            body_bob=0.008 * sin(t * 2.4) + 0.014 * chest_u,
            body_squash=1.0 + 0.06 * chest_u,
            head_rot=(0.18, 0.04, 0.14),
            squint_l=max(blink_pulse_f(f, 82, 2.4), 0.16 * chest_u),
            squint_r=max(blink_pulse_f(f, 82, 2.4), 0.16 * chest_u),
            lower_lid_l=0.22,
            lower_lid_r=0.22,
            brow_l_h=0.014 + 0.006 * chest_u,
            brow_r_h=0.016 + 0.006 * chest_u,
            pupil_scale=1.08,
            tail_sway=0.14 * sin(t * 3.0),
            hand_r_world=hand_r,
            working_reach=0.25 + 0.35 * bowtie_u,
            comb_world_euler=(0.0, -0.25, 0.15),
            look_target=V((0.08, -0.03, 0.34)),
        )
        for sm in stage["smiles"]:
            sm.scale = (1.0, 1.0, 1.0)

        if f < 56:
            # Shot 1A (0..55): Majestic forest glide revealing sunlit Giant Acorn through bokeh leaves
            u = smootherstep(0, 55, f)
            aim_cinema_cam(
                cam,
                eye=(lerp(0.18, 0.02, u), lerp(-1.58, -1.16, u), lerp(0.50, 0.40, u)),
                target=(0.06, -0.03, 0.37),
                lens=62.0,
                fstop=2.2,
                focus_point=(0.08, -0.03, 0.34),
            )
        else:
            # Shot 1B (56..119): Tilt/cut onto Curly below gazing up starry-eyed & adjusting his teal bowtie!
            u = smootherstep(56, 119, f)
            aim_cinema_cam(
                cam,
                eye=(lerp(-0.42, -0.34, u), lerp(-1.24, -1.14, u), lerp(0.28, 0.33, u)),
                target=(-0.39, -0.06, 0.32),
                lens=58.0,
                fstop=2.2,
                focus_point=tuple(cpos + V((0.0, -0.08, 0.35))),
            )

    # =========================================================================
    # S02 (f 120..239, 4.00-8.00s): BUNGEE SWING APEX -> DREAMY SLOW-MO REACH
    # =========================================================================
    elif f < 240:
        pip.root.location = (2.6, 0.45, 1.45)
        pip.pose(look_target=V((0.0, 0.0, 0.3)))

        sc = 0.85 + 0.25 * sin(t * 5.2)
        acorn.sparkle.scale = (sc, sc, sc)
        acorn.sparkle.rotation_euler = (0.0, t * 0.9, 0.0)

        if f < 164:
            # Anticipation dip (120..132) -> joyful bungee swing arc up to apex (132..164)!
            dip = smoothstep(120, 130, f) * (1.0 - smoothstep(130, 138, f))
            sw = smootherstep(132, 163, f)
            arc_x = lerp(-0.56, -0.39, sw)
            arc_z = lerp(-0.10, 0.03, sw) - 0.045 * dip + 0.055 * sin(sw * pi)
            cpos = V((arc_x, -0.06, arc_z))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.08 + 0.06 * sin(sw * pi), 0.14 * (1.0 - sw) + 0.08, lerp(0.55, 0.72, sw))
            hand_r = cpos + V((lerp(0.16, 0.24, sw), -0.10, lerp(0.24, 0.35, sw)))
            curly.pose(
                body_lean=(0.08, 0.10 - 0.04 * sw, 0.0),
                body_squash=1.0 - 0.12 * dip + 0.09 * sin(sw * pi),
                head_rot=(-0.06, 0.06, 0.22),
                brow_l_h=0.012,
                brow_r_h=0.014,
                ear_pin=0.35 * sin(sw * pi),
                tail_sway=-0.22 * sin(sw * pi),
                hand_r_world=hand_r,
                working_reach=lerp(0.35, 0.82, sw),
                comb_world_euler=(0.0, -0.35, 0.20),
                look_target=V((0.08, -0.03, 0.34)),
            )
            for sm in stage["smiles"]:
                sm.scale = (1.0, 1.0, 1.0)
            place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.22)))
            aim_cinema_cam(
                cam,
                eye=(lerp(-0.26, -0.18, sw), lerp(-1.52, -1.36, sw), lerp(0.24, 0.32, sw)),
                target=(lerp(-0.18, -0.11, sw), -0.05, lerp(0.30, 0.38, sw)),
                lens=56.0,
                fstop=2.2,
                focus_point=(-0.10, -0.04, 0.36),
            )
        else:
            # Dreamy golden-hour slow-mo reach (f 164..239): 1.5 cm from Giant Acorn, tongue blep!
            u = smootherstep(164, 239, f)
            cpos = V((lerp(-0.39, -0.31, u), -0.05, 0.03 + 0.022 * sin(t * 1.5)))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.07, 0.09, 0.72)
            tremble = 0.007 * sin(t * 17.0) * smoothstep(186, 232, f)
            hand_r = V((lerp(-0.16, -0.085, u), -0.14 + tremble, 0.365 + 0.016 * sin(t * 1.5)))
            curly.pose(
                body_lean=(0.06, 0.08, 0.0),
                body_bob=0.007 * sin(t * 2.0),
                head_rot=(-0.08, 0.08, 0.26),
                squint_l=max(0.26, blink_pulse_f(f, 206, 2.5)),
                squint_r=max(0.14, blink_pulse_f(f, 206, 2.5)),
                lower_lid_l=0.22,
                lower_lid_r=0.16,
                brow_l_h=0.008,
                brow_r_h=0.012,
                tongue_out=0.90,
                tail_sway=0.09 * sin(t * 2.2),
                hand_r_world=hand_r,
                working_reach=0.85,
                comb_world_euler=(0.0, -0.4, 0.2),
                look_target=V((0.08, -0.03, 0.34)),
            )
            for sm in stage["smiles"]:
                sm.scale = (1.0, 1.0, 1.0)
            place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.22)))
            aim_cinema_cam(
                cam,
                eye=(lerp(-0.18, -0.13, u), lerp(-1.36, -1.16, u), lerp(0.32, 0.37, u)),
                target=(lerp(-0.11, -0.07, u), -0.04, 0.38),
                lens=66.0,
                fstop=2.0,
                focus_point=(-0.06, -0.04, 0.38),
            )

    # =========================================================================
    # S03 (f 240..359, 8.00-12.00s): PIP FLUTTERS IN -> OTS STANDOFF + SWEAT DROP
    # =========================================================================
    elif f < 360:
        cpos = V((-0.31, -0.05, 0.04))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.07, 0.09, 0.72)
        place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.22)))

        gu = smootherstep(BEAT_PIP_IN, BEAT_PIP_LAND, f)
        ppos = V((
            lerp(1.52, perch_now.x, gu),
            lerp(0.22, perch_now.y, gu),
            lerp(1.14, perch_now.z, gu) + 0.06 * sin(gu * pi),
        ))
        pip.root.location = ppos
        pip.root.rotation_euler = (0.14 * (1.0 - gu), 0.12 * (1.0 - gu), -0.76)

        flap = abs(sin((f - BEAT_PIP_IN) * 0.62)) * (1.0 - smoothstep(BEAT_PIP_LAND - 3, BEAT_PIP_LAND + 8, f))
        land_jolt = spring_impulse(land_dt, freq_hz=4.5, damping=0.22) if f >= BEAT_PIP_LAND else 0.0
        chirp = smoothstep(298, 305, f) * (1.0 - smoothstep(310, 319, f))
        tilt_u = smoothstep(288, 306, f)
        pip.pose(
            body_bob=0.015 * land_jolt,
            body_squash=1.0 - 0.13 * abs(land_jolt),
            head_rot=(0.04, -0.20 * tilt_u, 0.26 * tilt_u),
            blink=blink_pulse_f(f, 338, 2.5),
            happy_squint=0.46 * chirp,
            bill_open=0.78 * chirp,
            wing_flap=0.88 * flap + 0.36 * chirp,
            curl_amount=1.0 + 0.20 * land_jolt,
            curl_whip_x=0.24 * land_jolt,
            look_target=cpos + V((0.0, -0.05, 0.42)),
        )

        # Curly freezes in dread as Pip lands & chirps; crystal sweat drop slides down temple!
        shock = smoothstep(BEAT_PIP_LAND - 2, BEAT_PIP_LAND + 14, f)
        sweat_u = smoothstep(314, 344, f)
        curly.pose(
            body_lean=(0.06, 0.08 - 0.05 * shock, 0.0),
            head_rot=(-0.08 - 0.06 * shock, 0.06 - 0.10 * shock, 0.28 + 0.14 * shock),
            squint_l=blink_pulse_f(f, 294, 2.2),
            squint_r=blink_pulse_f(f, 294, 2.2),
            brow_l_h=lerp(0.008, 0.025, shock),
            brow_r_h=lerp(0.010, 0.027, shock),
            pupil_scale=lerp(1.0, 0.68, shock),
            jaw_open=0.30 * shock,
            tongue_out=max(0.0, 0.85 * (1.0 - shock * 1.4)),
            tail_sway=0.04 * sin(t * 2.0) * (1.0 - shock),
            hand_r_world=V((-0.085, -0.14, 0.365)),
            working_reach=0.85,
            comb_world_euler=(0.0, -0.4, 0.2),
            look_target=ppos + V((0.0, -0.02, 0.24)),
        )
        if sweat_u > 0.04:
            stage["sweat"].scale = (sweat_u, sweat_u, sweat_u)
            stage["sweat"].location = (-0.095, -0.092, lerp(0.154, 0.114, sweat_u))

        aim_cinema_cam(
            cam,
            eye=(-0.44, -1.62, 0.48),
            target=(0.03, -0.04, 0.44),
            lens=50.0,
            fstop=2.5,
            focus_point=(0.22, -0.04, 0.50),
        )

    # =========================================================================
    # S04 (f 360..509, 12.00-17.00s): RACK FOCUS -> SLY SMIRK -> TEASE -> 22f HOLD -> SNAP!
    # =========================================================================
    elif f < 510:
        cpos = V((-0.31, -0.05, 0.04))
        curly.root.location = cpos
        curly.root.rotation_euler = (0.07, 0.09, 0.72)
        tease_panic = smoothstep(412, 417, f) * (1.0 - smoothstep(426, 438, f))
        snap_panic = smoothstep(BEAT_SNAP, BEAT_SNAP + 4, f)
        curly.pose(
            body_lean=(0.06, 0.03 - 0.04 * tease_panic, 0.0),
            head_rot=(-0.14, -0.04, 0.40),
            brow_l_h=0.028 + 0.012 * max(tease_panic, snap_panic),
            brow_r_h=0.028 + 0.012 * max(tease_panic, snap_panic),
            pupil_scale=0.62 - 0.14 * max(tease_panic, snap_panic),
            jaw_open=0.30 + 0.35 * tease_panic + 0.55 * snap_panic,
            hand_r_world=V((-0.085, -0.14, 0.365)),
            working_reach=0.85,
            comb_world_euler=(0.0, -0.4, 0.2),
            look_target=acorn.snap_point,
        )
        place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.22)))

        # Pip stays 100% ROOT-LOCKED on mossy oak limb (0.0 mm support-foot slip!)
        pip.root.location = perch_now
        pip.root.rotation_euler = (0.0, 0.0, -0.88)

        # Two-beat comedic foot action:
        # 1) Double-Take Tease tap at BEAT_TEASE (f=412) -> withdraws cleanly during 22-frame hold (425..447)
        # 2) Casual lethal flick at BEAT_SNAP (f=465) -> snaps brittle acorn stem!
        tease_lift = smootherstep(394, 410, f) * (1.0 - smootherstep(414, 425, f))
        tease_flick = smoothstep(409, 412, f) * (1.0 - smoothstep(413, 418, f))
        snap_lift = smootherstep(447, 462, f) * (1.0 - smootherstep(473, 492, f))
        snap_flick = smoothstep(461, 465, f) * (1.0 - smoothstep(466, 474, f))
        lift = max(tease_lift, snap_lift)
        flick = max(tease_flick, snap_flick)

        # Contact point right on Giant Acorn's upper walnut rim facing Pip!
        acorn_rim_target = V((0.238, -0.048, 0.456))
        _pose_pip_kick_foot(pip, pip_foot_r, lift, flick, acorn_rim_target)

        # Cheeky half-lidded side-eye smirk + sculpted sly eyebrows (including glancing at Curly during 22f hold!)
        sly = smoothstep(366, 382, f) * (1.0 - smoothstep(486, 502, f))
        for side, sign in (("L", -1.0), ("R", 1.0)):
            bp = stage["pip_brows"][side]
            bp.scale = (1.0, 1.0, 1.0) if sly > 0.05 else (0.0001, 0.0001, 0.0001)
            bp.location = (sign * 0.044, -0.087, 0.114 + (0.004 if side == "R" else -0.006) * sly)
            bp.rotation_euler = (0.0, sign * (-0.32 if side == "L" else 0.18) * sly, 0.0)

        hold_glance = smoothstep(426, 432, f) * (1.0 - smoothstep(441, 447, f))
        snap_dt = (f - BEAT_SNAP) / FPS
        curl_boing = spring_impulse(snap_dt, freq_hz=4.8, damping=0.22) if f >= BEAT_SNAP else 0.0
        snap_burst = clamp(snap_dt / 0.35, 0.0, 1.0) if 0.0 < snap_dt < 0.35 else 0.0

        look_pt = acorn_rim_target
        if hold_glance > 0.5:
            look_pt = cpos + V((0.0, -0.04, 0.42))  # Cheeky glance down at panicking Curly during 22f hold!
        elif f >= BEAT_SNAP:
            look_pt = V((-0.14, -0.10, 0.05))

        pip.pose(
            body_tilt=(0.15 * lift, -0.22 * lift, 0.0),
            head_rot=(0.06 * lift, -0.18 + 0.10 * hold_glance, 0.22 - 0.16 * hold_glance),
            blink=max(blink_pulse_f(f, 436, 2.4), blink_pulse_f(f, 496, 2.6), 0.34 * sly),
            happy_squint=max(0.28 * sly, 0.40 * smoothstep(468, 482, f)),
            wing_flap=0.26 * lift + 0.36 * abs(curl_boing),
            curl_amount=1.0 + 0.32 * curl_boing,
            curl_whip_x=0.36 * curl_boing,
            snap_burst=snap_burst,
            look_target=look_pt,
        )

        # f/1.8 Cinema Rack Focus pulling cleanly from blurred Curly -> razor-sharp Pip!
        rf = smootherstep(360, 384, f)
        fp = V((-0.24, -0.06, 0.42)).lerp(V((0.25, -0.04, 0.55)), rf)
        aim_cinema_cam(
            cam,
            eye=(0.14, -1.32, 0.56),
            target=(0.17, -0.04, 0.53),
            lens=70.0,
            fstop=1.8,
            focus_point=tuple(fp),
        )

    # =========================================================================
    # S05 (f 510..629, 17.00-21.00s, NATIVE 1080x1920 HERO!):
    # BONK + 3-FRAME CAMERA SHAKE + V2 5-PART CASCADE LAG (+2/+4/+6/+8/+12f) -> PLUMMET!
    # =========================================================================
    elif f < 630:
        pip.root.location = perch_now
        pip.root.rotation_euler = (0.0, 0.0, -0.76)
        pip.pose(head_rot=(-0.18, 0.0, 0.0), look_target=V((-0.24, -0.06, -0.4)))

        if f < BEAT_BONK:
            # Incoming Giant Acorn! Curly looks straight up, shrinking pupils
            u = (f - 510) / (BEAT_BONK - 510)
            cpos = V((-0.24, -0.06, 0.02))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.0, 0.0, 0.14)
            az = lerp(1.24, 0.72, u * u)
            acorn.root.location = (-0.24, -0.06, az)
            acorn.root.rotation_euler = (0.14, -0.22, 0.0)
            curly.pose(
                head_rot=(0.30 * u, 0.0, 0.0),
                brow_l_h=0.012,
                brow_r_h=0.012,
                pupil_scale=0.95,
                jaw_open=0.20,
                ear_pin=0.20 * u,
                body_squash=1.0,
                tail_puff=1.0,
                tail_sway=0.0,
                hand_r_world=cpos + V((0.16, -0.12, 0.24)),
                working_reach=0.0,
                look_target=V((-0.24, -0.06, az)),
            )
            place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.22)))
            aim_cinema_cam(
                cam,
                (-0.26, -1.28, 0.47),
                (-0.24, -0.06, 0.48),
                lens=56.0,
                fstop=2.2,
                focus_point=(-0.24, -0.06, 0.46),
            )

        elif f < BEAT_DROP:
            # BONK!! Exact V2 5-Part Cascade Lag (0 -> +2 -> +4 -> +6 -> +8 -> +12 frames)
            dt = (f - BEAT_BONK) / FPS
            impact_vib = spring_impulse(dt, freq_hz=8.5, damping=0.24)
            # Crisp 3-frame Impact Camera Shake
            cam_shake_x = 0.024 * spring_impulse(dt, freq_hz=18.0, damping=0.35)
            cam_shake_z = 0.030 * spring_impulse(dt, freq_hz=14.0, damping=0.32)
            cam_roll = 0.048 * spring_impulse(dt, freq_hz=15.0, damping=0.35)

            # Strict step-onset ramps for mathematically measurable V2 5-Part Cascade Lag!
            eye_u = smoothstep(CASCADE_EYE_F - 0.01, CASCADE_EYE_F + 2.5, f)       # starts at +2f (536)
            brow_u = smoothstep(CASCADE_BROW_F - 0.01, CASCADE_BROW_F + 3.0, f)    # starts at +4f (538)
            mouth_u = smoothstep(CASCADE_MOUTH_F - 0.01, CASCADE_MOUTH_F + 3.5, f) # starts at +6f (540)
            body_u = smoothstep(CASCADE_BODY_F - 0.01, CASCADE_BODY_F + 3.5, f)    # starts at +8f (542)
            tail_u = smoothstep(CASCADE_TAIL_F - 0.01, CASCADE_TAIL_F + 4.0, f)    # starts at +12f (546)

            cpos = V((-0.24, -0.06, 0.02 - 0.022 * body_u + 0.014 * impact_vib))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.0, 0.0, 0.14)

            bl = blink_pulse_f(f, BEAT_BLINK_L, 2.3)
            br = blink_pulse_f(f, BEAT_BLINK_R, 2.3)

            body_squash = lerp(1.0, 0.78, body_u) - 0.05 * body_u * impact_vib
            body_bob = -0.036 * body_u
            pupil_scale = lerp(0.95, 0.42, eye_u)
            brow_h = lerp(0.012, 0.048, brow_u)
            jaw_open = lerp(0.20, 1.05, mouth_u)
            tail_puff = lerp(1.0, 1.28, tail_u)
            tail_sway = 0.32 * tail_u * sin((f - CASCADE_TAIL_F) * 0.55) if f >= CASCADE_TAIL_F else 0.0

            curly.pose(
                body_squash=body_squash,
                body_bob=body_bob,
                head_rot=(-0.06 * impact_vib, 0.08 * impact_vib, 0.0),
                squint_l=bl,
                squint_r=br,
                brow_l_h=brow_h,
                brow_r_h=brow_h,
                pupil_scale=pupil_scale,
                jaw_open=jaw_open,
                ear_pin=0.30 + 0.65 * brow_u,
                tail_puff=tail_puff,
                tail_sway=tail_sway,
                hand_r_world=cpos + V((0.17, -0.12, 0.21 + 0.03 * mouth_u)),
                working_reach=0.0,
                look_target=V((-0.26, -1.26, 0.43)),
            )
            acorn.root.location = (-0.24, -0.06, 0.66 + 0.04 * impact_vib)
            acorn.root.rotation_euler = (0.08 * impact_vib, 0.12 * impact_vib, 0.0)
            place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.20)))

            qa_channels = {
                "pupil_scale": round(pupil_scale, 4),
                "brow_h": round(brow_h, 5),
                "jaw_open": round(jaw_open, 4),
                "body_squash": round(body_squash, 4),
                "tail_puff": round(tail_puff, 4),
            }

            aim_cinema_cam(
                cam,
                (-0.26 + cam_shake_x, -1.26, 0.48 + cam_shake_z),
                (-0.24, -0.06, 0.49),
                lens=56.0,
                fstop=2.2,
                focus_point=(-0.24, -0.06, 0.45),
                roll=cam_roll,
            )

        else:
            # PLUMMET!! Curly hugs Giant Acorn & drops through swirling golden oak leaves!
            dt = (f - BEAT_DROP) / FPS
            drop_y = 0.5 * 5.2 * dt * dt
            cpos = V((-0.24, -0.06, -drop_y))
            curly.root.location = cpos
            curly.root.rotation_euler = (0.14 * dt, 0.10 * dt, 0.14)
            curly.pose(
                body_squash=1.18,
                head_rot=(0.14, 0.0, 0.0),
                brow_l_h=0.046,
                brow_r_h=0.046,
                pupil_scale=0.45,
                jaw_open=1.0,
                ear_pin=0.95,
                tail_droop=-0.65,
                hand_r_world=cpos + V((0.06, -0.14, 0.46)),
                working_reach=0.6,
                look_target=V((-0.26, -1.28, 0.42)),
            )
            acorn.root.location = (-0.24, -0.08, 0.62 - drop_y)
            acorn.root.rotation_euler = (0.3 * dt, 0.4 * dt, 0.0)
            if dt < 1.1:
                place_bungee(stage["bungee"], BUNGEE_ANCHOR, cpos + V((-0.02, 0.05, 0.20)), radius=max(0.005, 0.011 - 0.005 * dt))
            else:
                stage["bungee"].location = (0.0, 0.0, -10.0)

            for k, fl in enumerate(stage["fall_leaves"]):
                fl.location = (
                    -0.24 + 0.30 * sin(dt * 3.8 + k * 0.9),
                    -0.14 + 0.14 * cos(dt * 3.2 + k),
                    0.98 - (dt * 0.68 + k * 0.09) % 1.4,
                )
                fl.rotation_euler = (dt * 4.5 + k, dt * 3.2 + k * 0.7, k)

            pan_z = lerp(0.44, 0.24, clamp(dt / 0.85))
            aim_cinema_cam(
                cam,
                (-0.26, -1.28, 0.44),
                (-0.24, -0.06, pan_z),
                lens=58.0,
                fstop=2.2,
                focus_point=(-0.24, -0.06, pan_z),
            )

    # =========================================================================
    # S06 (f 630..719, 21.00-24.00s): FINALE TWIST — PIP SPOTS & TAPS BABY ACORN!
    # =========================================================================
    else:
        curly.root.location = (-0.24, -0.06, -6.0)
        acorn.root.location = (-0.24, -0.06, -6.0)
        stage["bungee"].location = (0.0, 0.0, -10.0)

        pip.root.location = perch_now
        pip.root.rotation_euler = (0.0, 0.0, -0.15)

        # World position of the tiny Baby Acorn resting right beside Pip on the mossy branch
        b.context.view_layer.update()
        baby_w = baby_acorn.matrix_world.translation.copy()

        # Phase A (630..658): Peers innocently down into the emerald canopy after Curly
        # Phase B (659..684): Notices tiny Baby Acorn beside foot & leans right for joyful beak tap at f=678!
        # Phase C (685..719): Proud golden curl bounce + happy warm blink finale!
        spot_u = smootherstep(BEAT_BABY_SPOT - 4, BEAT_BABY_SPOT + 10, f)
        tap_u = smoothstep(BEAT_BABY_TAP - 5, BEAT_BABY_TAP, f) * (1.0 - smoothstep(BEAT_BABY_TAP + 1, BEAT_BABY_TAP + 9, f))
        happy_u = smoothstep(BEAT_BABY_TAP, BEAT_BABY_TAP + 12, f)

        peek_flap = smoothstep(636, 642, f) * (1.0 - smoothstep(646, 654, f))
        end_dt = (f - BEAT_CURL_END) / FPS
        end_boing = spring_impulse(end_dt, freq_hz=4.5, damping=0.24) if f >= BEAT_CURL_END else 0.0
        end_burst = clamp(end_dt / 0.35, 0.0, 1.0) if 0.0 < end_dt < 0.35 else 0.0

        look_pt = V((-0.18, -0.12, -0.55)).lerp(baby_w, spot_u)
        if f >= 694:
            look_pt = baby_w.lerp(V((0.36, -1.08, 0.62)), smoothstep(694, 706, f))

        pip.pose(
            body_bob=0.008 * sin(t * 2.5) - 0.012 * tap_u,
            body_squash=1.0 - 0.08 * tap_u + 0.06 * abs(end_boing),
            body_tilt=(0.14 * (1.0 - spot_u) + 0.24 * tap_u, 0.16 * spot_u, 0.30 * spot_u),
            head_rot=(
                lerp(-0.22, -0.32, spot_u) - 0.16 * tap_u + 0.36 * smoothstep(688, 704, f),
                lerp(0.10, -0.14, spot_u) + 0.12 * happy_u,
                lerp(-0.25, 0.56, spot_u) - 0.36 * smoothstep(688, 704, f),
            ),
            blink=blink_pulse_f(f, BEAT_FINAL_BLINK, 2.8),
            happy_squint=0.35 * spot_u + 0.38 * happy_u,
            bill_open=0.55 * tap_u + 0.28 * happy_u,
            wing_flap=0.45 * peek_flap + 0.55 * tap_u + 0.38 * abs(end_boing),
            curl_amount=1.0 + 0.28 * end_boing,
            curl_whip_x=0.30 * end_boing,
            snap_burst=end_burst,
            look_target=look_pt,
        )

        # Camera frames Pip (with full golden '?' curl!) + entire gleaming Baby Acorn on mossy branch!
        u = smootherstep(630, 710, f)
        aim_cinema_cam(
            cam,
            eye=(lerp(0.32, 0.38, u), lerp(-1.20, -1.12, u), lerp(0.62, 0.58, u)),
            target=(lerp(0.32, 0.37, u), -0.05, lerp(0.55, 0.52, u)),
            lens=58.0,
            fstop=1.9,
            focus_point=(0.36, -0.05, 0.52),
        )

    b.context.view_layer.update()
    return qa_channels


def measure_frame(f: int, ctx: dict, stage: dict, qa_channels: dict) -> dict:
    """Measure real world-space physical grounding & contact metrics for V2 QA verification."""
    pip_foot_l = b.data.objects.get("Pip_Foot_L")
    pip_foot_r = b.data.objects.get("Pip_Foot_R")
    acorn_rim_target = V((0.238, -0.048, 0.456))
    rec: dict = {"frame": f, "t": round(f / FPS, 4)}
    if pip_foot_l is not None:
        fl_w = pip_foot_l.matrix_world.translation
        rec["pip_foot_l_xyz"] = [round(fl_w.x, 5), round(fl_w.y, 5), round(fl_w.z, 5)]
    if pip_foot_r is not None:
        fr_w = pip_foot_r.matrix_world.translation
        # Toe tip extends ~0.044m along local -Y of Pip_Foot_R
        toe_w = pip_foot_r.matrix_world @ V((0.0, -0.044, 0.008))
        rec["pip_toe_r_to_acorn_mm"] = round((toe_w - acorn_rim_target).length * 1000.0, 2)
    if qa_channels:
        rec["cascade"] = qa_channels
    return rec


def build_v2_scene() -> tuple[dict, dict, str]:
    """Load Codex's locked Curly-V2 assets, verify lock digest, and build the V2 forest stage."""
    release = verify_library(CURLY_V2_LIBRARY)
    lock_digest = release["digest"]
    ctx = asset_loader.load(CURLY_V2_LIBRARY, expected_digest=lock_digest)
    hide_film_stage_extras(ctx)
    stage = build_v2_forest_stage(ctx, seed=777)
    configure_v2_cycles_cpu(samples=4, res=(720, 1280))
    return ctx, stage, lock_digest


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    mode = argv[0] if argv else "lookdev"
    out_dir = Path(os.environ.get("V2_OUT_DIR", str(DEFAULT_OUT_DIR)))
    out_dir.mkdir(parents=True, exist_ok=True)

    ctx, stage, lock_digest = build_v2_scene()

    if mode == "save":
        eval_frame(546, ctx, stage)
        appearance = asset_loader.check(ctx)
        blend_path = out_dir / "GiantAcorn-V2-S01E01.blend"
        b.ops.wm.save_as_mainfile(filepath=str(blend_path))
        (out_dir / "build").mkdir(exist_ok=True)
        (out_dir / "build" / "binding.json").write_text(
            json.dumps({"asset_lock": lock_digest, "appearance": appearance, "identity_ok": True}, indent=2),
            encoding="utf-8",
        )
        print(f"SAVED {blend_path} (identity_ok=True, lock={lock_digest[:12]})", flush=True)
        return

    if mode == "lookdev":
        ld_dir = out_dir / "build" / "lookdev"
        ld_dir.mkdir(parents=True, exist_ok=True)
        metrics = []
        t0 = time.time()
        for f in LOOKDEV_FRAMES:
            res = set_scene_resolution_for_frame(f)
            ch = eval_frame(f, ctx, stage)
            m = measure_frame(f, ctx, stage, ch)
            metrics.append(m)
            out_path = ld_dir / f"ld_f{f:04d}.jpg"
            b.context.scene.render.filepath = str(out_path)
            ft0 = time.time()
            b.ops.render.render(write_still=True)
            print(
                f"LOOKDEV f{f:04d} ({res[0]}x{res[1]}) -> {out_path.name} in {time.time() - ft0:.2f}s "
                f"| toe_dist={m.get('pip_toe_r_to_acorn_mm')}mm",
                flush=True,
            )
        appearance = asset_loader.check(ctx)
        (ld_dir / "lookdev_metrics.json").write_text(
            json.dumps({"asset_lock": lock_digest, "appearance": appearance, "metrics": metrics}, indent=2),
            encoding="utf-8",
        )
        print(f"LOOKDEV DONE ({len(LOOKDEV_FRAMES)} frames in {time.time() - t0:.1f}s, identity_ok=True)", flush=True)
        return

    if mode == "render":
        start_f = int(argv[1]) if len(argv) > 1 else 0
        end_f = int(argv[2]) if len(argv) > 2 else TOTAL_FRAMES
        samples = int(os.environ.get("V2_SAMPLES", "4"))
        configure_v2_cycles_cpu(samples=samples, res=(720, 1280))

        frames_dir = out_dir / "build" / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        metrics_path = out_dir / "build" / f"metrics_{start_f:04d}_{end_f:04d}.json"
        metrics = []

        t_all = time.time()
        rendered_now = 0
        for f in range(start_f, end_f):
            out_path = frames_dir / f"f{f:04d}.jpg"
            ch = eval_frame(f, ctx, stage)
            metrics.append(measure_frame(f, ctx, stage, ch))
            if out_path.exists() and out_path.stat().st_size > 12_000 and os.environ.get("V2_FORCE", "0") != "1":
                continue
            res = set_scene_resolution_for_frame(f)
            b.context.scene.render.filepath = str(out_path)
            ft0 = time.time()
            b.ops.render.render(write_still=True)
            rendered_now += 1
            if f == start_f or f % 15 == 0 or f == end_f - 1:
                elapsed = time.time() - t_all
                avg = elapsed / max(1, rendered_now)
                rem = avg * max(0, (end_f - 1 - f))
                print(
                    f"[f{f:04d}/{end_f - 1:04d}] {res[0]}x{res[1]} {time.time() - ft0:.2f}s "
                    f"(avg {avg:.2f}s/f, eta {rem / 60:.1f}m)",
                    flush=True,
                )

        appearance = asset_loader.check(ctx)
        metrics_path.write_text(
            json.dumps({"asset_lock": lock_digest, "appearance": appearance, "metrics": metrics}, indent=2),
            encoding="utf-8",
        )
        print(
            f"RENDER BATCH {start_f}..{end_f} DONE ({rendered_now} rendered in {(time.time() - t_all) / 60:.1f}m, identity_ok=True)",
            flush=True,
        )
        return

    raise SystemExit(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
