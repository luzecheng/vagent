"""World-space limb contacts and delayed hair response on the studio's V2 puppets."""

from math import sin, cos, pi
import bpy
import numpy as np
from mathutils import Vector as V, Euler
from cinema_v3.players import segment
from .motion import squash, ring


def coat(ctx):
    # The crown is independent of the skull, so the tuft can trail fast reversals.
    from kit import make_obj, make_loft
    from felt import wool

    c = ctx["curly"]
    pivot = ctx["crest"] = make_obj("Curly · wind", parent=c.head_pivot, loc=(0, 0, 0.204))
    locks = []
    for i in range(-1, 2):
        locks.append(
            make_loft(
                "Curly · flyaway",
                c.m_fur,
                [
                    (-0.026, 0.022, 0.024, 0, 0),
                    (0.003, 0.023, 0.023, 0, 0.004),
                    (0.026, 0.017, 0.019, 0.002, 0.012),
                    (0.043, 0.009, 0.01, 0.008, 0.023),
                    (0.055, 0.001, 0.001, 0.015, 0.036),
                ],
                parent=pivot,
                loc=(i * 0.029, 0.012, -abs(i) * 0.011),
                rot=(0, i * 0.32 - 0.24, 0),
                segs=12,
            )
        )
    bpy.context.view_layer.update()
    rng = np.random.default_rng(113)
    for lock in locks:
        wool(lock, rng, 520, 0.006)


def secondary(ctx, wind, shock, cycle):
    c = ctx["curly"]
    ctx["crest"].rotation_euler = (-0.57 * wind + 0.23 * shock, 0.24 * cycle + 0.2 * shock, 0)
    c.bowtie.rotation_euler = (0.22 * wind, 0.19 * cycle + 0.47 * shock, 0.12 * shock)
    for s, i in zip("LR", (-1, 1)):
        c.ears[s].rotation_euler.x += 0.17 * shock + 0.084 * i * cycle


def place(root, xyz, yaw, roll, pivot=0.34):
    turn = Euler((0.0, roll, 0.0)).to_matrix()
    center = V((0.0, 0.0, pivot))
    root.rotation_euler = (turn @ Euler((0.0, 0.0, yaw)).to_matrix()).to_euler()
    root.location = V(xyz) + center - turn @ center


def legs(c, world_feet, air):
    dims = []
    for j, (s, side) in enumerate(zip("LR", (-1, 1))):
        ob = bpy.data.objects["Curly_Foot_" + s]
        world = V(world_feet[j])
        ob.location = c.root.matrix_world.inverted() @ world
        ob.rotation_euler = (air * 0.46, side * air * 0.22, side * (0.1 + 0.35 * air))
        hip = c.pelvis.matrix_world @ V((0.061 * side, 0, 0.018))
        leg = bpy.data.objects["Curly_Leg_" + s]
        base = world + c.root.matrix_world.to_quaternion() @ V((0, 0.008, 0.044))
        if air < 0.01:
            for _ in range(5):
                segment(leg, base, hip, 0.122)
                row = leg.rotation_euler.to_matrix()[2]
                base.z = world.z + 0.006 + 0.037 * sum((v * k) ** 2 for v, k in zip(row, leg.scale)) ** 0.5
        segment(leg, base, hip, 0.122)
        dims.append((hip - base).length)
    return dims


def arms(c, hands, fling=0.0):
    for i, side in enumerate((-1, 1)):
        start = c.torso.matrix_world @ V((0.082 * side, -0.009, 0.211))
        hand = V(hands[i])
        elbow = (start + hand) * 0.5 + c.root.matrix_world.to_quaternion() @ V(
            (0.052 * side, 0.023, -0.041 + 0.062 * fling)
        )
        upper, lower, paw = (c.shoulder_l, c.elbow_l, c.paw_l) if not i else (c.upper_r, c.fore_r, c.paw_r)
        for ob, a, b in [(upper, start, elbow), (lower, elbow, hand)]:
            segment(ob, a, b, 0.125 if not i else 0.163, not i)
        paw.location = hand
        paw.rotation_euler = c.root.rotation_euler


def wing_to(duck, side, point, max_width=None):
    wing = duck.wings[side]
    tip = V((0.022 if side == "R" else -0.022, 0.01, -0.078))
    target = wing.parent.matrix_world.inverted() @ V(point) - wing.location
    width = target.length / tip.length
    if max_width is not None and width > max_width:
        # Keep the original elbow width and extend only the length of the feathers.
        width = max_width
        depth = (target.length_squared - width**2 * (tip.x**2 + tip.y**2)) ** 0.5 / abs(tip.z)
        scaled = V((tip.x * width, tip.y * width, tip.z * depth))
        wing.rotation_euler = scaled.rotation_difference(target).to_euler()
        wing.scale = (width, width, depth)
    else:
        wing.rotation_euler = tip.rotation_difference(target).to_euler()
        wing.scale = (width,) * 3
    return wing, tip


def tail(ctx, angle, scale=1.0, tilt=-0.19, anchor=None, ground=True, zrot=0.24):
    """Aim a spiral around a tether. Respect its mesh floor even during overshoot."""
    c = ctx["curly"]
    ob = c.tail_pivot
    parent = c.pelvis.matrix_world
    base = parent @ ob.location
    q = Euler((tilt, angle, zrot)).to_quaternion()
    stretch = 1.0
    if anchor is not None:
        delta = V(anchor) - base
        q = V((0, 0, 1)).rotation_difference(delta)
        stretch = delta.length / (0.557 * scale)
    inverse = parent.to_quaternion().inverted()

    def apply():
        ob.rotation_quaternion = inverse @ q
        r = ob.rotation_quaternion.to_matrix()
        local = parent.to_3x3() @ r
        ob.scale = tuple(
            scale * k / max(1e-6, local.col[i].length) for i, k in enumerate(squash(stretch, 0.65))
        )
        return np.array((local[2][0] * ob.scale.x, local[2][1] * ob.scale.y, local[2][2] * ob.scale.z))

    row = apply()
    if ground and anchor is None and base.z + (ctx["tail_points"] @ row).min() < 0.002:
        orig = q.copy()
        neutral = Euler((-0.18, 0.0, 0.24)).to_quaternion()
        lo, hi = 0.0, 1.0
        for _ in range(9):
            mid = (lo + hi) / 2
            q = neutral.slerp(orig, mid)
            if base.z + (ctx["tail_points"] @ apply()).min() > 0.002:
                lo = mid
            else:
                hi = mid
        q = neutral.slerp(orig, lo)
        row = apply()
    if anchor is not None:
        # Correct for nonuniform pelvis squash in the full parent transform.
        d = parent.inverted() @ V(anchor) - ob.location
        ob.rotation_quaternion = V((0, 0, 1)).rotation_difference(d)
        ob.scale.z = d.length / 0.557
    return stretch
