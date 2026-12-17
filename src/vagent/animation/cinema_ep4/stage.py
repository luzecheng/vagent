"""Working shutter line, the rolling chair, travel stop, and loose down."""

from math import cos, sin, atan2, pi
from mathutils import Vector as V
import bpy
from kit import make_cylinder as tube, make_box as box, make_sphere as ball, make_obj, make_pbr_mat
from . import furniture
from .block import STOOL, TRIPOD, BOX, BASKET, BUMPER, LANE, E, R, G, B


def build(ctx):
    stool = ctx["studio"]["stool"]
    stool.parent = None
    stool.scale = (1.64, 1.64, 1.16)
    stool.location = (*STOOL[:2], 0)
    for ob in [stool, *stool.children_recursive]:
        ob.hide_render = ob.hide_viewport = False
    camera = ctx["tripod"]
    camera.parent = None
    for ob in camera.children:
        if ob.name.startswith("Tripod_"):
            ob.hide_render = ob.hide_viewport = False
        if ob.name.startswith("Cam_"):
            ob.location.z += 0.34
    camera.scale = (1.51,) * 3
    camera.location = TRIPOD
    camera.rotation_euler = (0, 0, -atan2(STOOL[0] - TRIPOD[0], STOOL[1] - TRIPOD[1]))
    dark = make_pbr_mat("Rubber · India", "25171D", rough=0.56)
    gold = make_pbr_mat("Line · brass", "F7B444", metallic=0.71, rough=0.28)
    red = make_pbr_mat("Shutter · poppy", "D81916", rough=0.32)
    wood = make_pbr_mat("Panel · mahogany", "5D2C21")
    g = ctx["props"] = furniture.build(ctx)
    g["basket"].location = BASKET
    g["box"].location = BOX
    wall = make_obj("Concertina screen", loc=(BUMPER, LANE, 0))
    for s in (-1, 0, 1):
        box("Screen", wood, wall, (-0.058, s * 0.51, 1.04), (0.116, 0.507, 2.08), bevel=0.018)
        box("Trim", gold, wall, (0, s * 0.51, 0.144), (0.009, 0.495, 0.022), bevel=0.003)
        for j in (-1, 1):
            box("Trim", gold, wall, (0, s * 0.51 + j * 0.23, 1.079), (0.009, 0.007, 1.784), bevel=0.003)
    for y, m, r, z in [
        (-0.069, dark, 0.024, 0.395),
        (-0.086, gold, 0.026, 0.395),
        (-0.092, dark, 0.019, 0.395),
    ]:
        tube("Finder", m, camera, (0.048, y, z), r, r, 0.012, rot=(pi / 2, 0, 0))
    g["socket"] = make_obj("Shutter socket", parent=camera, loc=(0.084, -0.031, 0.34))
    tube("Jack", gold, g["socket"], (0, 0, 0), 0.013, 0.013, 0.031, rot=(0, pi / 2, 0))
    bulb = g["bulb"] = make_obj("Air shutter · squeeze")
    g["red"] = ball("Red rubber", red, bulb, (0, 0, 0), (0.061, 0.049, 0.074))
    tube("Nozzle", gold, bulb, (0, 0, -0.072), 0.015, 0.026, 0.031)
    tube("Joint", dark, bulb, (0, 0, -0.096), 0.009, 0.014, 0.025)
    g["hose"] = [tube("Hose", dark, None, (0, 0, 0), 0.005, 0.005, 1, segs=10) for j in range(28)]
    g["button"] = ctx["button"].location.z


def cord(g, where, squeeze):
    g["bulb"].location = where
    g["red"].scale = (0.061 - 0.023 * squeeze, 0.049 + 0.009 * squeeze, 0.074 + 0.006 * squeeze)
    start = g["socket"].matrix_world.translation.copy()
    end = V(where) - V((0, 0, 0.104))
    # Sample a slack U from the attached brass jack to the nozzle.
    prev = start
    for j, ob in enumerate(g["hose"]):
        u = (j + 1) / len(g["hose"])
        point = start.lerp(end, u)
        point.x += 0.21 * sin(pi * u)
        point.y -= 0.048 * sin(pi * u)
        point.z = max(0.008, point.z - 0.213 * sin(pi * u))
        delta = point - prev
        ob.location = (point + prev) / 2
        ob.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
        ob.scale.z = delta.length + 0.002
        prev = point


def move(ctx, a, t):
    g = ctx["props"]
    g["chair"].location = (a["chair"], LANE, 0)
    for ob in g["wheels"]:
        ob.rotation_euler.y = (a["chair"] + 0.82) / g["radius"]
    g["box"].rotation_euler.y = 0.05 * R(t, 28, 4)
    g["box"].location = V(BOX) + V((0.05 * E(t, 28, 28.31), 0, 0.21 * abs(sin(g["box"].rotation_euler.y))))
    ctx["button"].location.z = g["button"] - 0.012 * max(B(t, 6, 0.082), B(t, 10, 0.082))
    for j, ob in enumerate(g["plumes"]):
        s = t - 30 - 0.04 * (j % 5)
        if s < 0:
            ob.location = (0, 0, -8)
            ob.rotation_euler = (0, 0, 0)
            continue
        az = j * 2.39996
        hang = 2.3 + 0.37 * (j % 9)
        u = min(1, s / hang)
        w = (1 - u) ** 2
        dist = (0.55 + 0.123 * (j % 7)) * (1 - (1 - u) ** 3)
        h = 0.4 * (1 - u) + (0.92 + 0.115 * (j % 6)) * (1 - (1 - u) ** 11) * w + 0.039
        dx = 0.117 * sin(6 * s + az) * w
        ob.location = V(BASKET) + V((cos(az) * dist + dx, sin(az) * dist, h))
        ob.rotation_euler = (
            0.8 * sin(az + 6 * s) * w,
            pi / 2 + 1.2 * sin(az + 4 * s) * (1 - u),
            az + 2.8 * u,
        )
