"""Episode 01 — 9-Second Vertical Slice (7.0s to 16.0s -> 270 frames @ 30fps).

Tests the core comedy beat of 《卷卷照相馆 · 就差这一根！》:
  0.0 - 1.5s  (7.0 - 8.5s)  : Curly narrows left eye, tilts head right, brings glossy red comb up to Pip's curl.
  1.5 - 4.0s  (8.5 - 11.0s) : Two careful combing strokes press Pip's golden '?' curl flat; Pip's eyes follow the comb!
  4.0 - 5.05s (11.0 - 12.05s): The False Quiet — Curly pulls comb back, nods smugly; curl gives a sneaky micro-twitch!
  5.05 - 6.2s (12.05 - 13.2s): BOING! Curl snaps back with underdamped spring overshoot; Curly freezes in jaw-drop brow-pop shock!
  6.2 - 9.0s  (13.2 - 16.0s) : Deadpan disbelief vs Pip's innocent head-tilt, bright blink & happy wing flutter!

CLI usage (via Blender):
  blender -b --factory-startup -t 7 --python-exit-code 3 -P ep01_slice.py -- <project_dir> <lookdev|render|save>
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

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cast import CurlySquirrel, PipDuckling
from kit import (
    D,
    S,
    TAU,
    clamp,
    configure_cycles_metal,
    lerp,
    make_obj,
    smootherstep,
    smoothstep,
    spring_impulse,
    spring_response,
)
from studio import build_studio, update_dust_motes

DURATION_S = 9.0
FPS = 30
TOTAL_FRAMES = int(round(DURATION_S * FPS))  # 270 frames

# Shared comedic beat clock (synchronized with sound.py!)
BEAT_STROKE1_START = 1.45
BEAT_STROKE1_END = 2.55
BEAT_STROKE2_START = 2.75
BEAT_STROKE2_END = 3.95
BEAT_PULLBACK_END = 4.45
BEAT_TWITCH_START = 4.76
BEAT_BOING = 5.05
BEAT_SHOCK_LAG = 5.13  # 2-3 frame classic cartoon reaction lag!
BEAT_PIP_FLUTTER = 7.45


def blink_pulse(t: float, center: float, half_w: float = 0.085) -> float:
    d = abs(t - center)
    if d >= half_w:
        return 0.0
    u = 1.0 - d / half_w
    return u * u * (3.0 - 2.0 * u)


def setup_scene():
    for o in list(D.objects):
        D.objects.remove(o, do_unlink=True)
    for m in list(D.materials):
        D.materials.remove(m, do_unlink=True)
    for me in list(D.meshes):
        D.meshes.remove(me, do_unlink=True)

    samples = int(os.environ.get("CURLY_SAMPLES", "14"))
    native_1080 = os.environ.get("CURLY_NATIVE", "0") == "1"
    dev = configure_cycles_metal(samples=samples, native_1080=native_1080, fps=FPS)
    print(f"Curly Cycles ready | device={dev} | samples={samples} | native1080={native_1080}", flush=True)

    studio = build_studio()
    curly = CurlySquirrel(loc=(-0.155, 0.03, 0.0), yaw=0.28)
    pip = PipDuckling(loc=(0.165, 0.0, studio["stool_top_z"]), yaw=-0.24)
    curly.attach_comb(studio["comb"])
    from felt import finish
    finish()

    # Portrait 9:16 cinema camera
    cam_data = D.cameras.new("Curly_Portrait_Cam")
    cam_data.sensor_fit = "VERTICAL"
    cam_data.sensor_height = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 2.2
    cam_data.dof.aperture_blades = 8
    cam = make_obj("Cinema_Camera", cam_data)
    S.camera = cam

    return dict(studio=studio, curly=curly, pip=pip, cam=cam)


def set_camera(cam, eye: V, target: V, lens: float = 54.0, focus_pt: V | None = None):
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.focus_distance = ((focus_pt if focus_pt is not None else target) - eye).length


def evaluate_slice(ctx: dict, t: float) -> None:
    """Evaluate all character poses, physics-driven curl, eye tracking, dust, and camera at slice time t."""
    studio = ctx["studio"]
    curly: CurlySquirrel = ctx["curly"]
    pip: PipDuckling = ctx["pip"]
    cam = ctx["cam"]
    comb = studio["comb"]

    update_dust_motes(studio["motes"], t)

    # ------------------------------------------------------------------
    # 1. GOLDEN CURL PHYSICS (1.0 = proud '?', 0.05 = flattened, >1 = BOING overshoot)
    # ------------------------------------------------------------------
    if t < BEAT_STROKE1_START:
        # Proud gentle idle bobbing
        curl_amount = 1.0 + 0.035 * sin(t * 2.6)
        press_angle = 0.04 * sin(t * 2.6 - 0.5)
        curl_whip_x = 0.025 * sin(t * 1.9)
        snap_burst = 0.0
    elif t < BEAT_STROKE1_END:
        # Stroke 1: comb sweeps through, flattening halfway
        u = smootherstep(BEAT_STROKE1_START, BEAT_STROKE1_END, t)
        curl_amount = lerp(1.0, 0.38, u)
        press_angle = lerp(0.0, 0.72, u)
        curl_whip_x = 0.06 * sin(u * pi)
        snap_burst = 0.0
    elif t < BEAT_STROKE2_START:
        # Tiny partial rebound between strokes (stubborn curl!)
        u = smoothstep(BEAT_STROKE1_END, BEAT_STROKE2_START, t)
        curl_amount = lerp(0.38, 0.50, u)
        press_angle = lerp(0.72, 0.58, u)
        curl_whip_x = 0.04 * sin(u * pi * 2.0)
        snap_burst = 0.0
    elif t < BEAT_STROKE2_END:
        # Stroke 2: Curly presses firmly all the way flat!
        u = smootherstep(BEAT_STROKE2_START, BEAT_STROKE2_END, t)
        curl_amount = lerp(0.50, 0.05, u)
        press_angle = lerp(0.58, 1.18, u)
        # Subtle elastic tension shudder at end of press
        curl_whip_x = 0.03 * sin(u * pi) + 0.015 * sin(t * 36.0) * smoothstep(0.65, 1.0, u)
        snap_burst = 0.0
    elif t < BEAT_BOING:
        # THE FALSE QUIET (4.0 - 5.05s): pinned flat, then sneaky audience-only micro-twitch!
        curl_amount = 0.05
        press_angle = 1.18
        curl_whip_x = 0.0
        if t >= BEAT_TWITCH_START:
            tw = (t - BEAT_TWITCH_START) / (BEAT_BOING - BEAT_TWITCH_START)
            # Two escalating nervous elastic twitches the audience spots while Curly nods smugly!
            bump = 0.095 * (sin(tw * pi * 2.0) ** 2) * (0.45 + 0.55 * tw)
            curl_amount += bump
            press_angle -= bump * 1.45
            curl_whip_x = 0.09 * sin(tw * pi * 4.0) * tw
        snap_burst = 0.0
    else:
        # BOING!! Explosive underdamped spring-damper snap-back!
        dt = t - BEAT_BOING
        resp = spring_response(dt, freq_hz=3.6, damping=0.17)
        curl_amount = lerp(0.05, 1.0, resp) + 0.03 * sin(dt * 2.4) * smoothstep(1.2, 2.5, dt)
        press_angle = lerp(1.18, 0.0, clamp(resp, -0.35, 1.35)) + 0.035 * sin(dt * 2.4 - 0.5) * smoothstep(1.2, 2.5, dt)
        curl_whip_x = 0.42 * spring_impulse(dt, freq_hz=4.4, damping=0.22)
        snap_burst = clamp(dt / 0.34, 0.0, 1.0) if dt < 0.34 else 0.0

    # ------------------------------------------------------------------
    # 2. CURLY'S RIGHT PAW & RED COMB TRAJECTORY (World Space)
    # ------------------------------------------------------------------
    # Pose the bird first, then place the teeth against the actual moving vane.
    # Eyes are aimed after solving the wrist. This removes the dependency cycle.
    pose_pip(pip,t,curl_amount,press_angle,curl_whip_x,snap_burst)
    b.context.view_layer.update()
    crown = pip.crown_world_pos()
    # Heights of the standing, yielding and smoothed shapes, in metres.
    q = clamp((1.0-curl_amount)/.95)
    height = .137*(1-q)**2 + .050*(2*q*(1-q)) + .005*q*q
    first = smootherstep(BEAT_STROKE1_START, BEAT_STROKE1_END, t)
    second = smootherstep(BEAT_STROKE2_START, BEAT_STROKE2_END, t)
    reset = smootherstep(BEAT_STROKE1_END, BEAT_STROKE2_START,t)
    lift = .056*sin(pi*reset)
    if t < BEAT_PULLBACK_END:
        up = smootherstep(0,BEAT_STROKE1_START,t)
        away = smootherstep(BEAT_STROKE2_END,BEAT_PULLBACK_END,t)
        # Grip is offset from the centre of the combing surface by 72 mm.
        contact = crown + V((-.114 + .043*first - .043*reset + .026*second,
                             -.040 + .018*q, height+.037 + lift))
        hand_r = V((-.058,-.166,.352)).lerp(contact, up)
        hand_r.z += .079*sin(pi*up)
        hand_r.y -= .024*sin(pi*up)
        hand_r.x += .048*sin(pi*up)
        hand_r = hand_r.lerp(V((-.053,-.178,.345)),away)
        hand_r.z += .103*sin(pi*away)
        hand_r.y -= .085*sin(pi*away)
        comb_euler = (.025, -1.23*(1-up) + .035*q - .11*sin(pi*reset) - 1.175*away, .07-.16*q)
    else:
        dt = max(0,t-BEAT_SHOCK_LAG)
        jolt = spring_impulse(dt, freq_hz=5.5, damping=.28)
        settle = smootherstep(1.8,3.,dt)
        kick = smoothstep(0,.14,dt)
        hand_r = V((-.053-.021*kick+.011*settle,-.178-.02*kick,
                    .345+.056*kick+.032*jolt-.071*settle))
        comb_euler = (.025, -1.14-.20*kick+.18*settle, -.09+.12*jolt)

    # ------------------------------------------------------------------
    # 3. CURLY'S ACTING, EXPRESSION & REACTION LAG
    # ------------------------------------------------------------------
    # Signature traits: left-eye squint + right head tilt during focus;
    # proud smug nod during false quiet; explosive wide-eyed brow-pop jaw-drop at BEAT_SHOCK_LAG!
    curly_blink = blink_pulse(t, 0.85, 0.075) + blink_pulse(t, 4.18, 0.075) + blink_pulse(t, 7.65, 0.07)

    if t < BEAT_STROKE2_END:
        # Intense perfectionist focus!
        focus_in = smootherstep(0.0, 1.0, t)
        lean_x = lerp(0.015, 0.055, focus_in) + 0.04 * smoothstep(BEAT_STROKE2_START, BEAT_STROKE2_END, t)
        lean_y = lerp(0.03, 0.064, focus_in)
        body_lean = (lean_x, lean_y, 0.0)
        body_bob = 0.005 * sin(t * 2.4)
        body_squash = 1.0 - 0.015 * sin(t * 2.4)
        # Signature right head tilt (negative Y rotation tilts +Z head toward +X right!)
        head_rot = (
            lerp(-0.06, -0.15, focus_in),
            lerp(0.0, 0.20, focus_in),
            lerp(0.08, 0.24, focus_in),
        )
        squint_l = max(curly_blink, lerp(0.18, 0.68, focus_in))
        squint_r = max(curly_blink, lerp(0.08, 0.24, focus_in))
        lower_lid_l = lerp(0.15, 0.58, focus_in)
        lower_lid_r = lerp(0.10, 0.26, focus_in)
        brow_l_h = lerp(0.0, -0.010, focus_in)
        brow_r_h = lerp(0.0, 0.004, focus_in)
        brow_l_tilt = lerp(0.0, 0.28, focus_in)
        brow_r_tilt = lerp(0.0, 0.12, focus_in)
        pupil_scale = 1.0
        jaw_open = 0.0
        tongue_out = smoothstep(1.2, 1.8, t) * (1.0 - smoothstep(3.75, 4.05, t))
        ear_pin = 0.0
        tail_sway = 0.09 * sin(t * 2.2)
        tail_droop = 0.0
        tail_puff = 1.0
        left_arm_rot = (0.28, -0.42, -0.22)
        left_elbow_rot = (-0.92, 0.0, 0.42)
    elif t < BEAT_SHOCK_LAG:
        # PROUD SMUG ADMIRATION + DOUBLE NOD!
        u = smootherstep(BEAT_STROKE2_END, BEAT_PULLBACK_END, t)
        nod_t = max(0.0, t - 4.42)
        double_nod = 0.14 * sin(nod_t * pi * 3.8) * (1.0 - smoothstep(0.55, 0.72, nod_t))
        body_lean = (lerp(0.095, -0.04, u), lerp(0.064, -0.04, u), 0.0)
        body_bob = 0.012 * u + 0.008 * abs(sin(nod_t * pi * 3.8)) * (1.0 - smoothstep(0.55, 0.72, nod_t))
        body_squash = 1.0 + 0.025 * u
        head_rot = (
            lerp(-0.15, -0.06, u) + double_nod,
            lerp(0.20, -0.08, u),
            lerp(0.24, 0.16, u),
        )
        # Smug satisfied half-lids!
        squint_l = max(curly_blink, lerp(0.68, 0.58, u))
        squint_r = max(curly_blink, lerp(0.24, 0.58, u))
        lower_lid_l = lerp(0.58, 0.55, u)
        lower_lid_r = lerp(0.26, 0.55, u)
        brow_l_h = lerp(-0.010, 0.010, u)
        brow_r_h = lerp(0.004, 0.010, u)
        brow_l_tilt = lerp(0.28, -0.14, u)
        brow_r_tilt = lerp(0.12, -0.14, u)
        pupil_scale = 1.0
        jaw_open = 0.08 * u
        tongue_out = 0.0
        ear_pin = -0.12 * u
        tail_sway = 0.12 * sin(t * 4.5)
        tail_droop = -0.05 * u
        tail_puff = 1.0
        left_arm_rot = (0.22, -0.52, -0.25)
        left_elbow_rot = (-1.05, 0.0, 0.48)
    else:
        # EXPLOSIVE SHOCK DOUBLE-TAKE -> DEADPAN DISBELIEF & SIGH!
        dt = t - BEAT_SHOCK_LAG
        pop = clamp(spring_response(dt, freq_hz=4.8, damping=0.26), 0.0, 1.45)
        imp = spring_impulse(dt, freq_hz=5.4, damping=0.25)
        disbelief = smootherstep(1.9, 3.3, dt)  # Transition from full shock to deadpan "seriously?!"

        body_lean = (
            lerp(-0.04, -0.16, min(1.0, pop)) + 0.10 * disbelief,
            lerp(-0.04, -0.12, min(1.0, pop)) + 0.14 * disbelief,
            0.0,
        )
        body_bob = 0.042 * max(0.0, imp) - 0.012 * disbelief
        body_squash = 1.0 + 0.14 * imp - 0.04 * disbelief
        head_rot = (
            lerp(-0.06, -0.18, min(1.0, pop)) + 0.16 * disbelief,
            lerp(-0.08, -0.14, min(1.0, pop)) + 0.26 * disbelief,
            0.22,
        )
        # Wide-open shocked eyes (-0.18 pushes upper lids extra wide!), then deadpan half-squint at end
        shock_open = (1.0 - disbelief) * min(1.0, pop)
        squint_l = max(curly_blink, lerp(0.0, -0.22, shock_open) + 0.56 * disbelief)
        squint_r = max(curly_blink, lerp(0.0, -0.22, shock_open) + 0.16 * disbelief)
        lower_lid_l = lerp(0.0, -0.10, shock_open) + 0.35 * disbelief
        lower_lid_r = lerp(0.0, -0.10, shock_open) + 0.15 * disbelief

        # COMICAL EYEBROW POP OFF FOREHEAD!
        brow_pop = 0.042 * pop * (1.0 - 0.85 * disbelief)
        brow_l_h = brow_pop - 0.012 * disbelief
        brow_r_h = brow_pop + 0.008 * disbelief
        brow_l_tilt = -0.32 * shock_open + 0.28 * disbelief
        brow_r_tilt = -0.32 * shock_open - 0.18 * disbelief

        # Shrunk shocked pupils -> back to normal in deadpan disbelief
        pupil_scale = lerp(1.0, 0.66, shock_open)
        jaw_open = clamp(0.92 * min(1.0, pop) * (1.0 - 0.88 * disbelief), 0.0, 1.0)
        tongue_out = 0.0
        ear_pin = 0.85 * shock_open + 0.25 * disbelief
        tail_sway = 0.22 * imp + 0.04 * sin(dt * 1.5)
        tail_droop = -0.14 * shock_open + 0.26 * disbelief
        tail_puff = 1.0 + 0.11 * max(0.0, imp)
        left_arm_rot = (
            0.22 - 0.45 * shock_open + 0.30 * disbelief,
            -0.52 - 0.35 * shock_open + 0.18 * disbelief,
            -0.25,
        )
        # Keep the free hand in front of the cream belly during the recoil.
        left_elbow_rot = (-1.05 + 0.52 * shock_open - 0.35 * disbelief,
                          -.34*shock_open - .11*disbelief, .48)

    # First pose Curly (without look_target yet, or update comb first so Pip can track comb!)
    # Where does Curly look?
    if t < 6.6:
        curly_look = V((0.165, -0.01, 0.62))  # Pip's golden curl!
    elif t < 7.75:
        # Classic comic double-take down at the red comb in his own paw!
        u = smoothstep(6.6, 7.0, t) * (1.0 - smoothstep(7.45, 7.75, t))
        curly_look = V((0.165, -0.01, 0.62)).lerp(hand_r + V((0.04, 0.0, -0.01)), u)
    else:
        curly_look = V((0.165, -0.01, 0.64))  # Staring back in deadpan disbelief at Pip's proud curl!

    curly.pose(
        body_lean=body_lean,
        body_bob=body_bob,
        body_squash=body_squash,
        head_rot=head_rot,
        squint_l=squint_l,
        squint_r=squint_r,
        lower_lid_l=lower_lid_l,
        lower_lid_r=lower_lid_r,
        brow_l_h=brow_l_h,
        brow_r_h=brow_r_h,
        brow_l_tilt=brow_l_tilt,
        brow_r_tilt=brow_r_tilt,
        pupil_scale=pupil_scale,
        jaw_open=jaw_open,
        tongue_out=tongue_out,
        ear_pin=ear_pin,
        tail_sway=tail_sway,
        tail_droop=tail_droop,
        tail_puff=tail_puff,
        left_arm_rot=left_arm_rot,
        left_elbow_rot=left_elbow_rot,
        hand_r_world=hand_r,
        working_reach=smootherstep(1.39,1.96,t) * (1-smootherstep(4.12,4.38,t)),
        comb_world_euler=comb_euler,
        look_target=curly_look,
    )

    # ------------------------------------------------------------------
    comb_pos = comb.teeth_world_pos()
    ctx["ik_error_mm"] = (curly.paw_r.location - hand_r).length*1000
    # Pip's eyes smoothly follow the RED COMB during 0-4.6s, glance up at her snapping curl at 5.0-6.5s,
    # then look sweetly toward Curly & the camera!
    if t < 4.55:
        pip_look = comb_pos + V((.033*sin(2*pi*(t-1.82)/1.33), -.101, .025))
    elif t < 6.45:
        u = smoothstep(4.55, 5.10, t)
        curl_target = V((0.18, -0.04, 0.76))
        pip_look = comb_pos.lerp(curl_target, u)
    else:
        u = smootherstep(6.45, 7.10, t)
        pip_look = V((0.18, -0.04, 0.76)).lerp(V((-0.05, -0.95, 0.56)), u)

    from cast import _aim_eyeball
    for eye in pip.eyes.values():
        _aim_eyeball(eye, pip_look, max_yaw=.54, max_pitch=.61)

    # 5. PORTRAIT 9:16 CINEMA CAMERA CHOREOGRAPHY
    # ------------------------------------------------------------------
    # Cut on the comb's upward arc and return to the two-shot on the nod.
    if BEAT_STROKE1_START <= t < 4.34:
        u = smootherstep(1.45,4.27,t)
        set_camera(cam,V((.19,-1.06,.56)),V((.163,-.018,.535-.041*u)),
                   lens=73+6*u,focus_pt=V((.16,-.056,.538)))
        cam.data.dof.aperture_fstop=5.2
    else:
        u = smootherstep(0,1.45,t)
        jolt = spring_impulse(max(0,t-BEAT_BOING),5.4,.28)
        settle = smootherstep(5.55,8.8,t)
        eye = V((.036,-1.82+.084*u+.10*settle+.040*jolt,.594))
        target = V((-.021+.014*u-.004*settle,0,.47+.045*u+.02*settle+.012*jolt))
        set_camera(cam,eye,target,lens=51.0+1.5*u+1.5*settle,focus_pt=V((0,-.06,.54)))
        cam.data.dof.aperture_fstop=4.0


def pose_pip(pip,t,curl_amount,press_angle,curl_whip_x,snap_burst):
    # Pip’s head, body, eyelids and wing performance.
    # ------------------------------------------------------------------

    pip_blink = (
        blink_pulse(t, 1.15, 0.08)
        + blink_pulse(t, 4.42, 0.085)
        + blink_pulse(t, 5.28, 0.075)
        + blink_pulse(t, 7.05, 0.085)
    )

    # Gentle squash when comb presses down on her crown!
    press_squash = 0.0
    if BEAT_STROKE1_START <= t <= BEAT_STROKE1_END:
        press_squash = 0.045 * sin(smoothstep(BEAT_STROKE1_START, BEAT_STROKE1_END, t) * pi)
    elif BEAT_STROKE2_START <= t <= BEAT_STROKE2_END:
        press_squash = 0.075 * sin(smoothstep(BEAT_STROKE2_START, BEAT_STROKE2_END, t) * pi)

    # Cute recoil bounce right when the curl snaps back at BEAT_BOING!
    boing_recoil = 0.0
    if t >= BEAT_BOING:
        boing_recoil = 0.065 * spring_impulse(t - BEAT_BOING, freq_hz=4.5, damping=0.25)

    # Innocent head tilt & happy wing flutter after 6.4s!
    innocent_tilt = smootherstep(6.2, 6.85, t)
    flutter = 0.0
    bill_open = 0.08
    if t >= BEAT_PIP_FLUTTER:
        ft = t - BEAT_PIP_FLUTTER
        if ft < 0.72:
            flutter = abs(sin(ft * pi * 4.2)) * (1.0 - ft / 0.72)
            bill_open = 0.12 + 0.55 * sin(clamp(ft / 0.42, 0.0, 1.0) * pi)

    pip_body_squash = 1.0 - press_squash + boing_recoil + 0.018 * sin(t * 2.8)
    pip_body_bob = 0.004 * sin(t * 2.8) + 0.012 * max(0.0, boing_recoil) + 0.010 * flutter
    pip_head_rot = (
        0.04 * press_squash + 0.06 * sin(t * 1.4) - 0.14 * max(0.0, boing_recoil),
        -0.14 * press_squash - 0.24 * innocent_tilt,
        0.08 * sin(t * 1.2) + 0.12 * innocent_tilt,
    )

    pip.pose(
        body_bob=pip_body_bob,
        body_squash=pip_body_squash,
        body_tilt=(0.0, -0.06 * innocent_tilt, 0.0),
        head_rot=pip_head_rot,
        blink=clamp(pip_blink, 0.0, 1.0),
        happy_squint=0.35 * innocent_tilt + 0.30 * flutter,
        bill_open=bill_open,
        wing_flap=0.14 * press_squash + 0.25 * max(0.0, boing_recoil) + 0.85 * flutter,
        curl_amount=curl_amount,
        press_angle=press_angle,
        curl_whip_x=curl_whip_x,
        snap_burst=snap_burst,
        look_target=None,
    )

    # ------------------------------------------------------------------

def render_still(path: Path) -> float:
    t0 = time.monotonic()
    S.render.filepath = str(path)
    b.ops.render.render(write_still=True)
    dt = time.monotonic() - t0
    print(f"RENDERED {path.name} in {dt:.2f}s", flush=True)
    return dt


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :]
    project_dir = Path(argv[0]).resolve()
    mode = argv[1] if len(argv) > 1 else "lookdev"

    build = project_dir / "build"
    build.mkdir(parents=True, exist_ok=True)
    ctx = setup_scene()

    if mode == "lookdev":
        S.render.resolution_percentage = int(os.getenv("CURLY_PERCENT", "36"))
        look_dir = build / "lookdev"
        look_dir.mkdir(parents=True, exist_ok=True)
        # Check contact, silhouette, eye tracking and reaction timing.
        keyframes = [
            ("00_start",0),("01_lift",.55), ("01_approach_0.8s", 0.80),("01_reach",1.13),
            ("02_comb_stroke1_2.0s", 2.00),("02_skid",2.52),
            ("03_comb_flat_3.85s", 3.85), ("03_up",4.18),
            ("04_smug_twitch_4.88s", 4.88),
            ("05_pop_5.2s", 5.2),
            ("05_boing_shock_5.32s", 5.32),
            ("06_deadpan_innocent_7.70s", 7.70),
            ("07_up_1.45s", 1.47),
            ("08_end_8.9s", 8.9),
        ]
        if os.environ.get("CURLY_CHECK"):
            keyframes = [k for k in keyframes if k[0].split("_")[0] in os.environ["CURLY_CHECK"].split(",")]
        for label, t in keyframes:
            evaluate_slice(ctx, t)
            print(f"{t=} IK mm: {ctx['ik_error_mm']:.2f}")
            render_still(look_dir / f"{label}.jpg")
        return

    if mode == "render":
        import hashlib
        sources = ("kit.py","cast.py","feather.py","felt.py","studio.py","ep01_slice.py")
        version = hashlib.sha256(b"".join(Path(__file__).with_name(x).read_bytes() for x in sources)).hexdigest()
        config = dict(source=version, width=S.render.resolution_x*S.render.resolution_percentage//100,
                      height=S.render.resolution_y*S.render.resolution_percentage//100,
                      fps=FPS, samples=S.cycles.samples, engine=S.render.engine, device=S.cycles.device,
                      blender=b.app.version_string, frames=TOTAL_FRAMES)
        cache_key = hashlib.sha256(json.dumps(config).encode()).hexdigest()[:12]
        frames_dir = build / "frames" / cache_key
        frames_dir.mkdir(parents=True, exist_ok=True)
        config["directory"] = str(frames_dir.relative_to(project_dir))
        (build/"render.json").write_text(json.dumps(config,indent=2),encoding="utf-8")
        t_start = time.monotonic()
        rendered_count = 0
        for f in range(TOTAL_FRAMES):
            out = frames_dir / f"f{f:04d}.jpg"
            if out.is_file() and out.stat().st_size > 4000 and out.read_bytes().endswith(b"\xff\xd9"):
                continue
            t = f / FPS
            S.frame_set(f + 1)
            evaluate_slice(ctx, t)
            render_still(out)
            if ctx["ik_error_mm"] > .1:
                print(f"Wrist reach at {f}: {ctx['ik_error_mm']:.3f} mm", flush=True)
            rendered_count += 1
        print(
            f"DONE frames={TOTAL_FRAMES} newly_rendered={rendered_count} elapsed={time.monotonic() - t_start:.1f}s",
            flush=True,
        )
        return

    if mode == "save":
        from bake import bake
        bake(ctx, evaluate_slice, project_dir, FPS, TOTAL_FRAMES)
        return
    raise ValueError(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()
