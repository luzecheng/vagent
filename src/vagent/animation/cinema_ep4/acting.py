"""Performance for the three actors. Evaluate directly at any frame."""

from math import sin, cos, pi
import bpy
import numpy as np
from mathutils import Vector as V
from cinema_v31 import rig
from cinema_v3.players import segment
from . import owl, stage
from .block import actions, STOOL, E, R, B, G, chair, BUMPER, ride_leg, SEAT_TOP, RIDE_Z


def build_legs(ctx):
    """Add the upper legs to this take only, before collecting animation channels."""
    from kit import make_capsule
    from felt import wool

    thighs = ctx["thighs"] = [
        make_capsule("Curly_Thigh_" + s, ctx["curly"].m_fur, radius=0.041, length=0.15)
        for s in "LR"
    ]
    bpy.context.view_layer.update()
    rng = np.random.default_rng(404)
    for thigh in thighs:
        wool(thigh, rng, 2600, 0.0048)


def legs(ctx, a, t, feet, air, speed):
    c = ctx["curly"]
    bend = a["bend"]
    if not bend:
        # Fold the extra segments inside the pelvis for the original standing rig.
        for thigh in ctx["thighs"]:
            thigh.location = c.pelvis.matrix_world.translation
            thigh.rotation_euler = (0, 0, 0)
            thigh.scale = (0.001,) * 3
        rig.legs(c, feet, air)
        return

    origin = c.root.matrix_world.translation
    for j, (name, side) in enumerate(zip("LR", (-1, 1))):
        knee_mark, foot_mark, reach = ride_leg(t, side, speed)
        foot = bpy.data.objects["Curly_Foot_" + name]
        calf = bpy.data.objects["Curly_Leg_" + name]
        thigh = ctx["thighs"][j]
        hip = c.pelvis.matrix_world @ V((side * 0.061, 0, 0.018))
        # The chest tilts and squashes independently of the seated hips.
        hip = hip.lerp(origin + V((side * 0.056, -0.022, SEAT_TOP + 0.047 - RIDE_Z)), bend)
        knee = hip.lerp(origin + V(knee_mark), bend)
        feet[j] = feet[j].lerp(origin + V(foot_mark), bend)
        foot.location = c.root.matrix_world.inverted() @ feet[j]
        yaw = side * 0.14 * (1 - reach) - reach * pi / 2
        foot.rotation_euler = (
            air * 0.46 * (1 - bend),
            side * air * 0.22 * (1 - bend),
            (1 - bend) * side * (0.1 + 0.35 * air) + bend * (yaw - c.root.rotation_euler.z),
        )
        segment(thigh, hip, knee, 0.15)
        thigh.scale.x = thigh.scale.y = 1.08 * min(1, 3 * bend)
        # The compressed calf has a shorter end cap. Keep it inside the heel
        # while the foot rotates to brace against the screen.
        ankle = feet[j] + V((0, 0, 0.042 - 0.012 * reach))
        direction = (knee - ankle).normalized()
        heel = ankle + (0.029 - 0.018 * reach) * bend * direction
        segment(calf, heel, knee - 0.021 * bend * direction, 0.122)


def guest(ctx, t, a):
    face = G(t, 20.1, 20.6, 29.87, 30.43)
    glance = G(t, 28.4, 29.8, 34.81, 35.82)
    move = chair(t - 0.08)
    shake = G(t, 8.29, 8.48, 8.96, 9.27) * sin(22 * t)
    tilt = -0.46 * G(t, 3.85, 4.08, 4.32, 4.57) + 0.088 * sin(t * 3.4)
    tilt += 0.32 * (move + 0.84) * face + 0.21 * R(t, 30) - 0.09 * shake
    tilt += pi * G(t, 35.19, 36.73, 39.95, 40.58) + 0.12 * R(t, 36.73)
    tilt -= pi * E(t, 59, 59.57) + 0.22 * R(t, 59.57)
    yaw = -0.37 + 0.31 * G(t, 27.95, 28.84, 41.86, 43.23)
    turn = -0.16 * G(t, 0, 1, 4.25, 4.57) + shake * 0.31 + 0.65 * glance + face * (move - 0.4) * 0.26
    turn += -0.12 * G(t, 43.57, 44.06, 47.44, 47.87) + 0.29 * G(t, 55.26, 56.85, 58.83, 59.1)
    tongue = G(t, 37.89, 38.06, 38.65, 38.9)
    bow = (
        B(t, 1.58, 0.231)
        + 0.48 * B(t, 2.79, 0.21)
        + 0.42 * G(t, 54.8, 55.51, 56.89, 57.15)
        + 0.21 * B(t, 59.13, 0.15)
    )
    smile = 0.47 * G(t, 43.78, 44.27, 47.7, 48.13) + 0.35 * G(t, 51.68, 51.93, 52.37, 52.77)
    wing_l, wing_r = a["owl_wings"]
    h = owl.pose(
        ctx["owl"],
        (*STOOL[:2], a["owl_z"]),
        yaw=yaw,
        turn=turn,
        tilt=tilt,
        bow=bow,
        left=a["owl_eyes"][0],
        right=a["owl_eyes"][1],
        wing_l=wing_l,
        wing_r=wing_r,
        flap=a["flap"],
        open_beak=0.045 + smile + 0.33 * B(t, 30.15, 0.4),
        tongue=tongue,
        gaze=-0.52 + 0.49 * G(t, 43, 43.84, 47.6, 48.13) + 0.99 * glance + 0.33 * face * (move + 0.7),
        t=t,
    )
    k = G(t, 2.54, 2.78, 2.99, 3.19)
    # Fold both wrists in toward the bow, then let the tie spring back.
    for j, wing in enumerate(ctx["owl"]["wings"]):
        wing.rotation_euler.x -= 1.12 * k
        wing.rotation_euler.y += (2 * j - 1) * 1.06 * k
    ctx["owl"]["tie"].rotation_euler.y += 0.30 * R(t, 2.76, 3, 3.2)
    return h


def assistant(ctx, t, a, head):
    p = ctx["pip"]
    wob = sin(6.1 * (t - 10.75) + 2.55 * max(0, t - 11) ** 2) * G(t, 10.6, 11, 15.5, 15.84)
    tipped = G(t, 15.5, 15.81, 16.87, 17.19)
    bump = max(B(t, 45.5, 0.107), B(t, 57.125, 0.115))
    gasp = G(t, 56.8, 56.943, 57.26, 57.55)
    x = -0.078 - 0.264 * E(t, 17.12, 17.91) - 0.036 * E(t, 18.81, 19.16)
    y = -0.134 - 0.12 * E(t, 16.94, 17.84)
    z = 0.002 - 0.034 * tipped + 0.051 * B(t, 17.14, 0.098) + 0.086 * B(t, 56.979, 0.099)
    yaw = -0.22 + 0.68 * G(t, 18.75, 19.37, 57.33, 57.59)
    rot = (
        0.31 * wob
        + 1.552 * tipped
        + 0.16 * R(t, 15.81)
        + 0.22 * R(t, 17.19)
        - 0.22 * R(t, 44.53)
        - 0.22 * gasp
    )
    rig.place(p.root, (x, y, z), yaw, rot, 0.13)
    for wing in p.wings.values():
        wing.scale = (1, 1, 1)
    p.pose(
        body_tilt=(-0.17 * gasp, 0.046 * sin(5 * t), 0),
        body_squash=1 - 0.16 * bump + 0.056 * R(t, 15.79),
        head_rot=(
            -0.24 - 0.18 * gasp,
            0.12 * wob + 0.118 * sin(4 * t),
            0.78 * wob + 0.5 * sin(4 * t) * G(t, 1, 1.65, 4.27, 5.24),
        ),
        blink=max(
            tipped,
            bump,
            0.7 * B(t, 44.53, 0.077),
            B(t, 5.95, 0.063),
            B(t, 10, 0.061),
            B(t, 19, 0.056),
            B(t, 30.04, 0.069),
        ),
        bill_open=0.18 + 0.56 * abs(wob) + 0.78 * gasp + 0.48 * B(t, 44.65, 0.27),
        wing_flap=0.18 + 0.6 * abs(wob) + 0.65 * tipped,
        curl_whip_x=0.16 * sin(5 * t) + 0.54 * wob + 0.55 * R(t, 44.58),
        look_target=head if t < 49 else V((0.1, 0.4, 1.14)),
    )
    if 15.52 <= t <= 17.22:
        fold = G(t, 15.62, 15.9, 16.97, 17.2)
        p.wings["R"].rotation_euler.y = (1 - fold) * p.wings["R"].rotation_euler.y + 0.18 * fold
        p.wings["L"].rotation_euler.y = (1 - 0.86 * fold) * p.wings["L"].rotation_euler.y
    bpy.context.view_layer.update()
    if 10.5 <= t <= 17.3:
        # Roll over the actual web/wing support point. Never pivot through the floor.
        if "sole" not in ctx:
            ctx["sole"] = []
            for ob in p.root.children_recursive:
                if ob.type != "MESH" or ob.hide_render or not ob.data.vertices:
                    continue
                co = np.empty(3 * len(ob.data.vertices), "f")
                ob.data.vertices.foreach_get("co", co)
                ctx["sole"].append((ob, co.reshape(-1, 3)))
        low = min(
            (v @ np.array(ob.matrix_world[2][:3])).min() + ob.matrix_world.translation.z
            for ob, v in ctx["sole"]
        )
        p.root.location.z += 0.001 + 0.051 * B(t, 17.14, 0.098) - low
        bpy.context.view_layer.update()
    duck = p.head_pivot.matrix_world @ V((0, -0.04, 0.047))
    g = ctx["props"]
    # Curly detaches the red bulb from its hook and passes it into Pip's wings.
    parked = g["socket"].matrix_world.translation + V((-0.044, -0.013, -0.11))
    pickup = G(t, 17.86, 18.2, 18.55, 18.9)
    where = parked.lerp(p.root.matrix_world @ V((0, -0.144, 0.153)), E(t, 18.04, 18.63))
    where.z += 0.021 * sin(pi * E(t, 18.04, 18.63))
    where.x -= 0.109 * sin(pi * E(t, 18.04, 18.63))
    stage.cord(g, where, bump)
    targets = []
    for j, s in enumerate("LR"):
        if t < 18.19:
            continue
        wing = p.wings[s]
        reach = E(t, 18.19, 18.59)
        tip = wing.matrix_world @ V(((2 * j - 1) * 0.022, 0.01, -0.078))
        point = where + V((((0.056 - 0.023 * bump) * (2 * j - 1)), 0, -0.007))
        targets.append((*rig.wing_to(p, s, tip.lerp(point, reach), 1.1), point))
    return duck, where, targets, pickup


def pose(ctx, t, settings):
    a = actions(t, settings)
    stage.move(ctx, a, t)
    ow = guest(ctx, t, a)
    c = ctx["curly"]
    x, y, z = a["x"], a["y"], a["z"]
    chairing = a["seat"]
    tumble = G(t, 27.87, 28.17, 30.09, 30.34)
    upside = G(t, 29.84, 30.19, 40.49, 41.12)
    kick = G(t, 30.54, 30.98, 32.87, 33.63)
    peek = G(t, 33.16, 33.73, 40.31, 40.71)
    run = G(t, 42.43, 42.61, 43.27, 43.47)
    whoosh = G(t, 26.44, 27.12, 27.94, 28.4)
    nod = B(t, 1.04, 0.19)
    wink = G(t, 4.42, 4.89, 6.31, 6.73) + G(t, 8.54, 8.94, 10.28, 10.8)
    no = G(t, 7.84, 8.03, 8.54, 8.78) * sin(21 * t)
    frustrated = G(t, 10.81, 11.22, 15.97, 16.62)
    stuck = G(t, 27.01, 27.38, 30.54, 31.28)
    press = G(t, 43.06, 43.47, 45.64, 46.17)
    had_idea = B(t, 39.61, 0.32)
    tongue = G(t, 37.36, 37.51, 37.84, 38.06)
    windup = B(t, 19.20, 0.103) + B(t, 26.47, 0.161) + B(t, 53.48, 0.149)
    spin = E(t, 47.71, 48.85)
    cheer = G(t, 47.55, 47.91, 48.68, 48.97)
    airborne = G(t, 53.58, 53.90, 56.75, 56.91)
    down = G(t, 54.91, 55.61, 56.39, 56.54)
    panic = max(stuck, G(t, 55.12, 55.63, 57.29, 57.58), 0.93 * B(t, 30.09, 0.24))
    jerk = R(t, 19.75) + R(t, 41.5) + R(t, 48.91) + R(t, 56.875)
    speed = (chair(t + 0.034) - chair(t - 0.034)) / 0.068
    slide = chairing * speed
    shake = sin(26 * t) * G(t, 41.87, 42.12, 42.42, 42.67)
    reflex = 0.41 * B(t, 21.46, 0.22) - 0.32 * B(t, 23.03, 0.216)
    pull = G(t, 17.46, 17.83, 18.73, 19.12)
    yaw = (
        0.48
        + 0.62 * wink
        - 0.38 * G(t, 10.81, 11.09, 16.96, 17.45)
        - 0.39 * chairing
        - 0.42 * G(t, 27.95, 28.37, 42.13, 42.59)
        - 1.32 * run
        + 0.11 * pull
    )
    yaw += spin * 2 * pi - 0.50 * E(t, 47.61, 48.92) - 0.16 * down
    crash = E(t, 56.78, 57.0)
    rig.place(c.root, (x, y, z), yaw, a["roll"])
    lean = (
        0.39 * nod
        - 0.32 * whoosh
        + 0.17 * windup
        + 0.21 * pull
        + 0.38 * down
        + 1.345 * crash
        + 0.32 * B(t, 41.48, 0.28)
        + 0.071 * wink
    )
    sway = 0.03 * sin(t * 3) - 0.063 * slide + 0.17 * shake + reflex + 0.16 * windup - 0.21 * whoosh
    gaze = ow.lerp(V((0.05, -0.45, -0.25)), max(pull, down, B(t, 16.35, 0.74)))
    if 29.6 < t < 42.5:
        gaze = V((x - 0.46, y - 1.3, 0.46))
    if 10.875 < t < 15.5:
        gaze = V((x + 0.3, -1.2, 0.62))
    tilt = (
        0.44 * G(t, 3.26, 3.54, 4.08, 4.41)
        + 0.28 * R(t, 3.52)
        + 0.19 * wink
        + 0.11 * frustrated * (a["lids"][0] - a["lids"][1])
        + 0.23 * had_idea
    )
    pitch = (
        -0.076
        + 0.37 * nod
        + 0.55 * down
        - 0.13 * airborne
        + 0.21 * pull
        - 0.13 * had_idea
        - 0.15 * cheer
        - 0.23 * stuck
        + 0.41 * B(t, 16.27, 0.53)
        - 0.56 * crash
    )
    insist = press + 0.37 * panic
    c.pose(
        body_lean=(lean, sway, 0.09 * shake),
        body_bob=0.004 * sin(5 * t) - 0.064 * windup - 0.024 * jerk + 0.015 * run * sin(35 * t),
        body_squash=1
        - 0.14 * windup
        - 0.11 * jerk
        + 0.112 * tumble
        + 0.045 * airborne
        - 0.13 * B(t, 56.95, 0.096),
        head_rot=(
            pitch,
            tilt + 0.078 * sin(4 * t) + 0.29 * shake,
            0.25 + 0.66 * wink + 0.64 * no + 0.61 * chairing - 0.32 * peek - 0.16 * down,
        ),
        squint_l=max(a["lids"][0], 0.78 * abs(shake)),
        squint_r=max(a["lids"][1], 0.78 * abs(shake)),
        lower_lid_l=0.07,
        lower_lid_r=0.07,
        brow_l_h=0.022 * insist + 0.019 * had_idea + 0.006 * sin(5 * t),
        brow_r_h=0.021 * insist + 0.016 * had_idea - 0.005 * sin(5 * t),
        brow_l_tilt=0.39 * frustrated + 0.21 * wink,
        brow_r_tilt=0.37 * frustrated,
        pupil_scale=1.08 - 0.28 * insist - 0.24 * had_idea,
        jaw_open=min(
            1,
            0.086
            + 0.81 * tongue
            + 0.28 * frustrated
            + 0.86 * panic
            + 0.61 * had_idea
            + 0.51 * cheer
            + 0.19 * airborne
            + 0.25 * abs(shake),
        ),
        tongue_out=tongue,
        ear_pin=0.07 + 0.49 * panic + 0.31 * abs(shake) + 0.19 * tumble,
        look_target=gaze,
    )
    if chairing:
        low = min((c.torso.matrix_world @ v.co).z for v in c.torso.data.vertices)
        c.pelvis.location.z += chairing * (SEAT_TOP + 0.001 + z - RIDE_Z - low)
        bpy.context.view_layer.update()
    rig.secondary(
        ctx, tumble + 0.24 * slide + run, jerk + 0.72 * R(t, 30), 0.35 * sin(3 * t) + 0.28 * slide + shake
    )
    c.tongue.location = (-0.032 + 0.019 * tongue, -0.145 - 0.027 * tongue, 0.028 - 0.024 * tongue)
    c.tongue.scale *= 1 + 1.03 * tongue
    tie = max(G(t, 1.98, 2.24, 2.54, 2.91), G(t, 42.24, 42.41, 42.55, 42.79))
    c.bowtie.rotation_euler.y += 0.27 * tie * sin(20 * t)
    head = c.head_pivot.matrix_world @ V((0, -0.048, 0.076))
    duck, where, joins, pickup = assistant(ctx, t, a, head)
    feet, hands = [], []
    air = max(
        tumble, upside, airborne, cheer, G(t, 19.22, 19.35, 19.69, 19.83), G(t, 40.5, 40.63, 41.4, 41.57)
    )
    for j, s in enumerate((-1, 1)):
        dance = sin(19 * t + j * pi)
        leg = c.root.matrix_world @ V(
            (
                s * (0.064 + 0.075 * tumble + 0.055 * upside + 0.04 * airborne),
                -0.02 + 0.049 * airborne + 0.078 * dance * kick,
                0.002 + air * (0.042 + 0.049 * dance) + 0.096 * run * max(0, dance) + 0.06 * kick * dance,
            )
        )
        leg.x += run * 0.152 * cos(19 * t + j * pi)
        feet.append(leg)
        hand = c.pelvis.matrix_world @ V((s * 0.151, -0.105, 0.074 + 0.014 * sin(5 * t + j)))
        hand = hand.lerp(c.torso.matrix_world @ V((s * 0.051, -0.127, 0.248 + 0.009 * sin(t * 17 + j))), tie)
        if j == 1:
            hand = hand.lerp(ctx["button"].matrix_world.translation + V((0, 0, 0.032)), wink)
        else:
            hand = hand.lerp(where + V((-0.047, -0.009, 0.018)), G(t, 17.68, 18.02, 18.63, 18.93))
        hand = hand.lerp(c.head_pivot.matrix_world @ V((s * 0.114, -0.121, 0.113)), press)
        stretch = max(
            0.64 * chairing, tumble, cheer, airborne, a["hands"][j], 0.84 * G(t, 40.4, 40.91, 41.5, 41.98)
        )
        hand = hand.lerp(
            c.pelvis.matrix_world
            @ V(
                (
                    s * (0.327 - 0.059 * abs(a["wave"])),
                    -0.054 + 0.075 * dance * tumble,
                    0.195 + 0.184 * a["wave"] + 0.168 * tumble * dance + 0.169 * cheer + 0.167 * a["fall"],
                )
            ),
            stretch,
        )
        hand += V((0.108 * run * dance, 0, 0.132 * run + 0.115 * shake * s))
        hands.append(hand)
    legs(ctx, a, t, feet, air, speed)
    rig.arms(c, hands, max(air, chairing))
    # Aim the tip toward the assistant only for the signal, then let it swing out.
    signal = G(t, 44.19, 44.53, 44.58, 44.93)
    angle = -0.79 + 0.094 * sin(3.72 * t) + 0.63 * R(t, 30) - 0.14 * slide + 0.46 * R(t, 41.51) + 0.42 * shake
    angle += 1.49 * G(t, 41.44, 41.83, 43.05, 43.43)
    if 20 < t < 28:
        angle = max(angle, -(x - BUMPER - 0.282) / 0.61)
    angle += 0.76 * G(t, 48.84, 49.18, 53.68, 54.3)
    angle += 1.34 * upside + 0.5 * tumble + 0.31 * airborne + 0.73 * E(t, 56.55, 56.98)
    tilt = -0.23 - 0.19 * run - 0.28 * cheer
    anchor = None
    if signal:
        start = c.pelvis.matrix_world @ c.tail_pivot.location
        anchor = (start + V((-0.34, 0.12, 0.336))).lerp(duck + V((0.055, 0.106, 0.248)), signal)
        anchor.y += 0.30 * sin(pi * signal)
        anchor.z += 0.144 * sin(pi * signal)
    rig.tail(ctx, angle, 0.84 + 0.29 * E(t, 56.65, 57.09), tilt, anchor, ground=not upside)
    bpy.context.view_layer.update()
    gap = max(((ob.matrix_world @ tip - target).length for ob, tip, target in joins), default=0)
    return dict(
        a,
        head=head,
        duck=duck,
        owl=ow,
        bulb=where,
        body=c.pelvis.matrix_world.translation.copy(),
        tail=c.tail_pivot.matrix_world @ V((0, 0.05, 0.557)),
        grip=gap,
        feet=[list(p) for p in feet],
    )
