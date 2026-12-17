"""Performance pass. Bind the timeline's marks to puppets and hero props."""

from math import sin, cos, pi
from mathutils import Vector as V
import bpy
from cinema_v31.motion import gate as G, bump as B, ease as E, unit, ring, arc
from cinema_v31 import rig
from cinema_v3.players import blink
from . import mo
from .action import trajectory, HOOK, MARK


def guests(ctx, t, a):
    g = ctx["set"]
    stool = g["stool"]
    stool.location = (0.61, 0.44, 0) if t < 14 or 41 <= t < 50 else (0.61, 1.14, 0)
    mx, my, mz = 0.61, 0.44, g["seat"]
    yaw = -0.38 + 0.3 * E(t, 44.85, 47.7)
    roll = 0
    spread = 0.12 * B(t, 47.55, 0.32)
    reach = (
        0.5 * E(t, 50, 51.4) + 0.5 * E(t, 51.66, 52.46) - 0.5 * E(t, 52.55, 53.12) - 0.5 * E(t, 53.16, 53.71)
    )
    lean = 0.85 * G(t, 51.64, 52.43, 52.51, 53.08)
    smile = (
        0.18 * G(t, 11.81, 12.98, 13.56, 15)
        + E(t, 45.23, 47.78)
        - 0.47 * E(t, 50.13, 51.04)
        + 0.47 * E(t, 53.39, 54.13)
    )
    lids = max(G(t, 4.83, 5.72, 5.9, 6.38), B(t, 43.74, 0.12), B(t, 52.2, 0.15))
    look = -0.65 + 0.65 * E(t, 45.1, 47)
    if 14 <= t < 41:
        mx, my, mz = 3.94, 1.14, -8
        stool.location.z = -8
    if t >= 50:
        stool.location.z = -8
        mx, my, mz = 0.0, 0.04, 0.002
        yaw = 0.04
        look = 0.62 - 0.62 * E(t, 51.6, 53.8)
        mz += 0.033 * B(t, 54.04, 0.14)
        if t >= 55.375:
            mx = -3.3 * E(t, 55.375, 55.85)
            mz += 1.06 * E(t, 55.375, 55.83)
            roll = -0.72 * E(t, 55.375, 55.69)
            spread = E(t, 55.375, 55.61)
        if t >= 57.625:
            mx = -1.81 + 2.18 * E(t, 57.625, 58.83)
            my = -0.33
            mz = 0.50 + 0.105 * E(t, 57.62, 58.32)
            roll = 0.32 - 0.49 * E(t, 57.63, 58.73)
            look = 0.0
            yaw = 0.0
        if t >= 59.375:
            mz = -8
    head = mo.pose(ctx["mo"], (mx, my, mz), yaw, roll, smile, lids, spread, reach, lean, look, t)
    return head


def duck(ctx, t, a, curly):
    p = ctx["pip"]
    giggle = G(t, 10.7, 11.03, 11.65, 12.0)
    spin = E(t, 31.25, 32.2)
    clap = G(t, 38.5, 38.83, 40.46, 40.6)
    yank = a["grip"]
    x, y, z = -0.91, -0.316, 0.002
    az = 0.52
    rot = 0
    if t < 6.5:
        x, y = -0.078, 0.254
    elif t >= 59.375:
        z = -8
    elif t < 8.125:
        x, y = -1.12, -0.036
    elif t < 10.875:
        x, y = -1.39, 0.21
    elif t < 14:
        x = -0.995 - 0.167 * E(t, 10.875, 11.58)
        rot = -2 * pi * E(t, 11.0, 11.8)
        z += 0.106 * B(t, 11.42, 0.19) + 0.089 * G(t, 11.23, 11.36, 11.43, 11.55)
    elif t < 15.25:
        x = -2.12
    elif t < 16.25:
        x, y, z, az = -0.32, -0.068, 0.251, 0.08
    elif t < 27:
        x, y, z = 3.65, 0.33, -6
    elif t < 32.25:
        x = a["x"] + 0.55 + 1.08 * (1 - E(t, 27.25, 29.25)) if t < 31.25 else 2.505 + 0.18 * spin
        y = -0.046
        z = 0.003 + 0.038 * abs(sin(23 * t)) * (1 - yank) + 0.079 * sin(pi * spin)
        az = -1.01 - 6 * pi * spin
    elif t < 38:
        x, y, z = 2.25, 1.19, -6
    elif t < 50:
        x, y, az = 0.32, -0.34, -0.39
    else:
        x, y, az = -0.47 + 0.33 * E(t, 55.32, 56.0) - 0.127 * E(t, 56, 56.49), -0.313, 0.51
        z += 0.49 * 4 * unit(t, 55.375, 56.5) * (1 - unit(t, 55.375, 56.5))
        rot = 0.53 * a["transfer"]
        z += 0.013 * G(t, 56.39, 56.5, 56.542, 56.67)
    rig.place(p.root, (x, y, z), az, rot, 0.14)
    laugh = 0.44 * giggle * sin(25 * t)
    for wing in p.wings.values():
        wing.scale = (1, 1, 1)
    p.pose(
        body_tilt=(-0.2 * yank - 0.25 * giggle, 0.125 * sin(5 * t) + 0.53 * ring(t, 32.04), 0),
        body_squash=1 + 0.11 * laugh - 0.19 * B(t, 56.09, 0.11),
        head_rot=(-0.16 - 0.26 * clap - 0.35 * E(t, 56.65, 57.64), laugh * 0.52, 0),
        blink=blink(t, 2.23, 7.07, 10.93, 15.48, 28.43, 30.01, 39.23, 40.48, 42.7, 51.22, 56.04),
        happy_squint=0.81 * giggle,
        bill_open=0.22 + 0.41 * giggle + 0.26 * laugh + 0.63 * a["panic"],
        wing_flap=0.24 + 0.49 * abs(laugh) + 0.62 * a["panic"] + 0.19 * sin(6 * t),
        curl_whip_x=0.13 * sin(5 * t) + 0.34 * a["late"],
        look_target=curly if t < 56.5 else V((0.12, -1, 1.64)),
    )
    for j, s in enumerate("LR"):
        foot = bpy.data.objects["Pip_Foot_" + s]
        foot.location.y = -0.008 + 0.048 * yank * sin(32 * t + pi * j)
        foot.location.z = 0.022 * yank * max(0, cos(32 * t + pi * j))
        if clap > 0.01:
            p.wings[s].rotation_euler.x = -0.73
            p.wings[s].rotation_euler.y = (1 - 2 * j) * (0.35 + 0.83 * cos(24 * t))
    bpy.context.view_layer.update()
    return p.head_pivot.matrix_world.translation.copy() + V((0, -0.03, 0.04))


def set_pose(ctx, t, a):
    g = ctx["set"]
    cam = g["camera"]
    cam.location = (-0.058, 0, 0) if 15.25 <= t < 16.25 else (-1.008, -0.064, 0)
    cam.rotation_euler.z = 0.28 if 15.25 <= t < 16.25 else 0.93
    if 6.5 <= t < 15.25 or 16.25 <= t:
        cam.location.z = -8
    ctx["button"].location.z = g["button_z"] - 0.012 * B(t, 15.75, 0.082)
    rug = g["carpet"]
    rug.location = (
        MARK if t < 22.5 else a["x"] if t < 31.25 else 1.955 + E(t, 31.25, 31.63),
        0.0,
        0.0 if 14 <= t < 33 else -8.0,
    )
    g["bar"].location = (HOOK[0], 0, 0 if 22.375 <= t < 33 else -8)
    g["foil"].location = (-1.64, 0, 0 if 31.25 <= t < 34.125 else -8)
    g["dent"].value = a["jam"] - 0.38 * ring(t, 33, 3.2, 4.5)
    g["card"].location = (1.164, 0, 0 if 34.125 <= t < 38 else -8)
    g["card"].rotation_euler.x = 1.57 * E(t, 36.05, 36.76)
    skin = g["skin"]
    skin.rotation_euler = (0, 0, 0.11 * sin(3 * t))
    x, y, z = -0.805, -0.147, 0.001
    if t < 6.5:
        x, y, z = -0.061, 0.142, 0.137
    elif t < 7.5:
        x, y, z = arc(t, 6.73, 7.49, (-1.049, -0.144, 0.189), (-0.805, -0.147, 0.001), 0.094)
        skin.rotation_euler.y = 2 * pi * E(t, 6.73, 7.49)
    elif t < 14:
        x += 0.34 * E(t, 8.125, 8.49) - 0.19 * E(t, 8.49, 9.71)
        y -= 0.145 * E(t, 8.125, 9.0)
    elif t < 33:
        x, y, z = rug.location.x + 0.036 + 0.044 * E(t, 14, 14.63), -0.055, 0.017
    elif t < 50:
        z = -8
    else:
        x, y, z = 0.1746, -0.1982, 0.002
        if 52.45 <= t < 53.47:
            loc = ctx["mo"]["hand"].matrix_world.translation.copy()
            v = E(t, 53.07, 53.47)
            x, y, z = loc.lerp(V((0.074, -0.081, 0.001)), v)
            z = max(0.001, z - 0.009 + 0.097 * sin(v * pi))
            skin.rotation_euler.y = -0.76 * sin(pi * v)
        elif t >= 53.47:
            x, y, z = 0.074, -0.081, 0.001
        if t >= 55.375:
            x -= 3.3 * E(t, 55.375, 55.85)
        if t >= 59.375:
            u = unit(t, 59.375, 59.99)
            x, y, z = 0.12 + 0.088 * sin(6 * u), -0.39, 0.61 - 0.58 * u
            skin.rotation_euler = (2.7 * u, 6.28 * u, 0.53)
    skin.location = (x, y, z)
    skin.scale = (1, 1, 1 - 0.82 * max(B(t, 8.18, 0.12), G(t, 20.45, 20.55, 31.23, 31.36), B(t, 55.41, 0.14)))
    return skin.location.copy()


def pose(ctx, t, config):
    a = trajectory(t, config)
    c, p = ctx["curly"], ctx["pip"]
    mohead = guests(ctx, t, a)
    skin = set_pose(ctx, t, a)
    x, y, z = a["x"], a["y"], a["z"]
    hide = (
        6.5 <= t < 7.5
        or 10.875 <= t < 13
        or 15.25 <= t < 16.25
        or 43 <= t < 44
        or 45 <= t < 50
        or t >= 59.375
    )
    rig.place(c.root, (x, y, -8 if hide else z), a["yaw"], a["roll"])
    panic = a["panic"]
    run = a["run"]
    shock = a["shock"]
    late = a["late"]
    wipe = a["wipe"]
    proud = a["applaud"]
    flail = a["flail"]
    grip = a["grip"]
    face = G(t, 2.0, 3.37, 4.45, 5.02)
    idea = B(t, 13.62, 0.22)
    focus = G(t, 16.58, 17.71, 19.62, 19.97) + B(t, 21.69, 0.45)
    down = (
        0.4 * a["crouch"]
        + 0.47 * B(t, 13.08, 0.21)
        + 0.53 * G(t, 20.51, 20.94, 22.42, 22.65)
        + 0.37 * a["flop"]
    )
    look = mohead if t < 6.5 or 41 <= t < 54 else skin if down > 0.22 else V((x + 0.63, -1.69, z + 0.47))
    if 26 < t < 28.44:
        look = V(HOOK)
    if t >= 56.49:
        look = V((-0.45 + E(t, 56.51, 57.28), -1, 1.65))
    lids = max(
        blink(
            t,
            1.48,
            3.79,
            6.22,
            9.36,
            10.12,
            13.37,
            14.66,
            17.44,
            20.5,
            22.08,
            25.22,
            28.6,
            31.39,
            32.5,
            34.31,
            35.12,
            36.21,
            38.03,
            42.29,
            50.94,
            56.01,
        ),
        G(t, 38.61, 38.9, 40.01, 40.17),
        wipe * 0.95,
    )
    glance = G(t, 29.12, 29.42, 30.21, 30.48) + G(t, 30.58, 30.78, 31.07, 31.23)
    if glance:
        look = look.lerp(V((x + 0.55, -0.087, 0.221)), glance)
    c.pose(
        body_lean=(
            a["lean"],
            0.033 * sin(t * 3) + 0.45 * a["slide"] * sin(t * 17) + 0.146 * flail,
            0.082 * run * a["stride"]["swing"],
        ),
        body_bob=a["bob"],
        body_squash=a["scale"],
        head_rot=(
            -0.073
            + down
            + 0.39 * glance
            - 0.20 * proud
            - 0.31 * run
            + 0.31 * a["bend"]
            - 0.31 * E(t, 56.5, 57.52),
            0.114 * sin(t * 3) + 0.22 * focus + 0.23 * shock,
            -0.38
            - 0.51 * face
            - 0.46 * grip
            + 0.87 * glance
            - 0.34 * B(t, 26.62, 0.54)
            + 0.48 * E(t, 49.9, 51.5),
        ),
        squint_l=max(lids, 0.66 * focus),
        squint_r=max(lids, 0.23 * focus),
        lower_lid_l=0.1,
        lower_lid_r=0.1,
        brow_l_h=0.018 * panic + 0.01 * idea + 0.006 * sin(4 * t),
        brow_r_h=0.015 * panic + 0.012 * idea - 0.007 * a["flop"],
        brow_l_tilt=0.33 * focus,
        brow_r_tilt=0.31 * focus,
        pupil_scale=1.08 - 0.31 * panic,
        jaw_open=0.065
        + 0.84 * face
        + 0.87 * panic
        + 0.47 * idea
        + 0.38 * a["seat"]
        + 0.23 * run
        + 0.18 * proud,
        tongue_out=face,
        ear_pin=0.11 + 0.16 * run + 0.55 * panic + 0.59 * wipe,
        look_target=look,
    )
    speed = run + a["stunt"] + a["leap"]
    rig.secondary(
        ctx, speed, late, 0.23 * sin(3.5 * t) + a["stride"]["trail"] * run + 0.3 * flail * sin(19 * t)
    )
    head = c.head_pivot.matrix_world @ V((0, -0.048, 0.076))
    duckhead = duck(ctx, t, a, head)
    feet = []
    hands = []
    flying = max(a["stunt"], a["leap"], a["transfer"], G(t, 36.48, 36.64, 37.87, 37.99))
    for j, s in enumerate((-1, 1)):
        foot = c.root.matrix_world @ V(
            (
                s * (0.064 + 0.188 * a["split"] + 0.05 * wipe),
                -0.018 - 0.107 * a["seat"] + 0.034 * flying,
                flying * (0.086 + 0.077 * s * sin(17 * t)) + 0.042 * a["slide"] * (1 + s * sin(25 * t)),
            )
        )
        for w, gait in [(run, a["stride"]), (a["walk_weight"], a["back"])]:
            fx, lift, planted = gait["feet"][j]
            if w:
                foot = foot.lerp(V((fx, 0.056 * s, z + lift)), w)
        if 20.5 <= t < 22.5 and j:
            foot.x += 0.055 * B(t, 21.65, 0.48) * sin(t * 22)
        feet.append(foot)
        swing = a["stride"]["swing"] * run + a["back"]["swing"] * a["walk_weight"]
        spread = max(flail, G(t, 22.45, 22.71, 26.13, 26.64), a["leap"], wipe)
        h = V(
            (
                s * (0.154 + 0.157 * spread + 0.074 * proud),
                -0.121 + s * swing * 0.203 - 0.052 * face,
                0.055
                + 0.165 * spread
                + 0.082 * swing * s
                + 0.322 * proud
                + 0.249 * face
                + 0.098 * flail * sin(23 * t + s),
            )
        )
        hand = c.pelvis.matrix_world @ h
        if j:
            hand = hand.lerp(skin + V((0, 0, 0.082)), a["crouch"])
            hand = hand.lerp(mohead + V((0.253, -0.26, -0.19)), G(t, 50.23, 51.33, 51.64, 52.24))
        hand = hand.lerp(V((x + 0.348, y + s * 0.059, 0.196)), grip)
        if wipe > 0.1:
            hand.z = max(hand.z, 0.035)
        if 34.125 <= t < 36.5:
            hand.y = max(hand.y, 0.09)
            hand.z += 0.026 * sin(19 * t + s)
        if t < 4.5:
            hand = hand.lerp(
                c.head_pivot.matrix_world @ V((s * 0.097, -0.155, 0.022 + 0.018 * sin(7 * t))),
                0.98 * G(t, 0.13, 1.33, 4.07, 4.38),
            )
        if not hide and (14 <= t < 15.25 or 16.25 <= t < 19.5):
            # Lift the wrist through the swing as the torso leans into the sprint.
            clearance = 0.074 if t < 16 else 0.128
            hand.z = max(hand.z, clearance)
        hands.append(hand)
    rig.legs(c, feet, flying)
    rig.arms(c, hands, flail)
    angle = -0.66 - 0.087 * sin(3.2 * t) - 0.28 * late - 0.54 * run - 0.31 * a["bend"] - 0.21 * a["slide"]
    anchor = None
    scale = 1.0
    tilt = -0.21
    if 26 <= t < 31.25:
        anchor = HOOK
    if 31.25 <= t < 38:
        direction = 1 - 2 * E(t, 32.48, 33.21)
        angle = direction * (1.24 + 0.22 * sin(7 * t)) - 0.35 * late
        scale = 0.74 + 0.14 * sin(9 * t)
        if 34.125 <= t < 36.5:
            angle = -0.22
            scale = 0.54
    if 38 <= t < 43:
        up = G(t, 38, 38.91, 40.06, 40.5)
        angle = -0.66 + 0.642 * up + 1.85 * wipe - 0.26 * late
        scale = 1 + 0.35 * up - 0.29 * wipe
        tilt = -0.18 + 0.69 * wipe
    if t >= 50:
        angle = 0.91 + 0.121 * sin(t * 3) + 0.28 * late
        scale = 0.89
    stretch = rig.tail(ctx, angle, scale, tilt, anchor, ground=not hide)
    joins = []
    if grip > 0.99:
        for j, s in enumerate("LR"):
            joins.append((*rig.wing_to(p, s, hands[1 - j], max_width=1.09), hands[1 - j]))
    if 15.25 <= t < 16.25:
        point = ctx["button"].matrix_world.translation
        joins.append((*rig.wing_to(p, "R", point + V((0, 0, 0.073 * (1 - B(t, 15.75, 0.148))))), point))
    lamp = ctx["set"]["lamp"]
    lamp.location = (
        duckhead + V((0, 0.022, 0.069 - 0.082 * B(t, 41.32, 0.22))) if 41 <= t < 45 else (0, 0, -8)
    )
    lamp.rotation_euler = (0.08, 0.36 + 0.19 * sin(6 * t), 0.31)
    bpy.context.view_layer.update()
    return dict(
        head=head,
        body=c.pelvis.matrix_world.translation.copy(),
        duck=duckhead,
        mo=mohead,
        skin=skin,
        point=ctx["button"].matrix_world.translation.copy(),
        x=x,
        y=y,
        z=z,
        stretch=stretch,
        tether=(c.tail_pivot.matrix_world @ V((0, 0, 0.557)) - V(HOOK)).length if anchor else None,
        contact=max(((ob.matrix_world @ tip - target).length for ob, tip, target in joins), default=None),
        feet=[list(bpy.data.objects["Curly_Foot_" + s].matrix_world.translation) for s in "LR"],
    )
