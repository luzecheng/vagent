"""Lens choices for the 44 shots. Width is the horizontal field at the subject."""

import bpy
from mathutils import Vector as V
from math import sin, pi
from cinema_v31.motion import ease as E, kick


def camera():
    scene = bpy.context.scene
    obj = bpy.data.objects.new("Quickstep · dolly", bpy.data.cameras.new("Salon · Vista"))
    scene.collection.objects.link(obj)
    obj.data.sensor_fit = "HORIZONTAL"
    obj.data.sensor_width = 36
    obj.data.clip_start = 0.012
    obj.data.dof.use_dof = True
    obj.data.dof.aperture_blades = 8
    scene.camera = obj
    return obj


HITS = [
    (8.125, 0.019),
    (10.125, 0.048),
    (20.5, 0.022),
    (22.5, 0.019),
    (26, 0.038),
    (31.25, 0.04),
    (32.5, 0.03),
    (33, 0.025),
    (34.25, 0.043),
    (38, 0.022),
    (40.5, 0.048),
    (55.5, 0.019),
    (56, 0.038),
    (56.83, 0.02),
    (57.26, 0.03),
    (59.5, 0.042),
]


def shoot(cam, i, u, t, a, shake):
    h, d, m, k = a["head"], a["duck"], a["mo"], a["skin"]
    x, y, z = a["x"], a["y"], a["z"]
    mid = V((x, y, z + 0.38))

    def view(point, w, lens=50, dx=0.1, dz=0.045, stop=3.4, roll=0.0, focus=None):
        aim = V(point)
        hit = kick(t, HITS) * shake
        aim += V((0.34 * hit * w, 0, hit * w))
        v = V((dx, -1, dz)).normalized()
        eye = aim + v * w * lens / 36
        if eye.z < 0.045:
            eye.z = 0.045
        cam.location = eye
        cam.rotation_euler = (aim - eye).to_track_quat("-Z", "Y").to_euler()
        cam.rotation_euler.rotate_axis("Z", roll + hit * 0.43)
        cam.data.lens = lens
        cam.data.dof.focus_distance = (eye - (V(focus) if focus is not None else aim)).dot(
            (eye - aim).normalized()
        )
        cam.data.dof.aperture_fstop = stop

    if i == "sitting":
        view((-0.089, 0.05, 0.492), 2.96 - 0.62 * u, 48, 0.16 - 0.24 * u, 0.052, 6.0)
    elif i == "cheese":
        view(h + V((0.02, -0.038, -0.025)), 1.22 - 0.26 * u, 56, 0.32, 0.07)
    elif i in ("deadpan", "dimple", "still", "smile", "print"):
        w = {"deadpan": 1.01, "dimple": 0.72, "still": 1.38, "smile": 1.25 - 0.49 * u, "print": 0.83}[i]
        view(m + V((-0.019, -0.126, -0.023)), w, 61, -0.23 + 0.16 * E(t, 45, 48), 0.061, 4.4)
    elif i == "snack":
        view(d.lerp(k, 0.37), 0.764 + 0.1 * u, 52, 0.37, 0.17, 4.8)
    elif i == "beware":
        view((-0.712, -0.134, 0.116), 0.758 - 0.16 * u, 52, -0.346, 0.053, 4.6)
    elif i in ("skid", "thump"):
        view((x - 0.065, y, 0.41), 2.04 - 0.112 * u, 44, 0.15 if i == "skid" else -0.24, 0.034, 4.7)
    elif i == "giggles":
        view((-1.065, -0.32, 0.219), 0.96, 49, 0.16, 0.061)
    elif i == "idea":
        view(h + V((0, -0.04, -0.024)), 0.92 - 0.21 * u, 58, 0.38, 0.08)
    elif i == "mark":
        view((-0.969, -0.056, 0.184), 0.881 + 0.10 * u, 52, 0.61, 0.33, 4.9)
    elif i == "switch":
        view(a["point"].lerp(d, 0.43), 0.702 - 0.093 * u, 52, 0.17, 0.26, 5.0)
    elif i == "windup":
        view((x + 0.13, 0, 0.399), 1.99 + 0.35 * u, 40, 0.63, 0.027, 4.4)
    elif i == "dash":
        view(mid + V((0.027, 0, 0.038)), 1.976 - 0.157 * u, 34, 0.39 - 0.30 * u, -0.177, 4.2, -0.043)
    elif i == "vault":
        view(
            (x + 0.043, 0, 0.601 + 0.32 * sin(pi * u)),
            2.95 - 0.19 * u,
            42,
            0.16,
            -0.18,
            4.3,
            0.045 * sin(pi * u),
        )
    elif i == "sticky":
        view((x + 0.034, -0.041, 0.171), 0.873 - 0.208 * u, 51, -0.36, 0.13, 5.1)
    elif i == "surf":
        view((x + 0.16, 0, 0.419), 2.21 + 0.17 * u, 40, 0.24, -0.085, 4.0, -0.05 * u)
    elif i == "limbo":
        view((x + 0.006, -0.015, 0.377), 2.07 - 0.12 * u, 46, -0.32 + 0.41 * u, 0.014, 4.9, 0.027)
    elif i == "snag":
        view((0.684, 0.003, 0.496), 1.87 - 0.22 * u, 50, 0.45, 0.11, 5.2)
    elif i == "tether":
        view(((x + 0.48) / 2, 0, 0.41), 2.09 + 0.92 * u, 47, 0.09, 0.14, 5.0)
    elif i == "help":
        view((x + 0.29, -0.031, 0.362), 1.62 - 0.09 * u, 51, 0.31, 0.089, 4.1)
    elif i == "strain":
        view(h.lerp(d, 0.46), 1.166 - 0.19 * u, 53, 0.39, 0.094, 4.2, 0.057)
    elif i == "release":
        view(
            (0.69 - 1.43 * u, 0.033, 0.739 + 0.276 * sin(pi * u)),
            5.61 - 1.77 * u,
            38,
            0.048,
            -0.057,
            6.4,
            0.051 * sin(pi * u),
        )
    elif i == "dent":
        view((-1.637, 0, 1.22), 2.69 - 0.33 * u, 46, 0.51, 0.053, 4.3)
    elif i == "rebound":
        view(mid, 2.37 + 0.11 * u, 43, -0.26, 0.019, 4.0, 0.082 * sin(u * pi))
    elif i == "rip":
        view((1.153, 0, 0.906), 1.6 + 0.42 * u, 46, -0.133, 0.015, 5.1)
    elif i == "strongman":
        view((1.164, -0.1, 0.73), 2.84 - 0.144 * u, 55, 0.025, 0.014, 5.2)
    elif i == "topple":
        view((1.06, -0.143, 0.71), 3.33, 39, 0.62, 0.22, 5.5)
    elif i == "somersault":
        view(mid + V((-0.074, 0, -0.08)), 2.786 - 0.35 * u, 40, -0.17, 0.021, 4.6, -0.082 * sin(u * pi))
    elif i == "salute":
        view((-0.342, -0.32, 0.55), 2.456 + 0.23 * u, 44, -0.18, -0.043, 5.2)
    elif i == "pancake":
        view(
            (-0.37, -0.32, 0.635 - 0.316 * E(t, 40.29, 40.74)),
            2.63 - 1.01 * E(t, 40.3, 40.86),
            42,
            0.084,
            0.015,
            5.6,
        )
    elif i == "wreck":
        view((-0.201, -0.322, 0.255 + 0.155 * u), 1.61 + 0.20 * u, 47, 0.14, 0.096, 4.8)
    elif i == "deflate":
        view(h + V((0, -0.018, -0.07)), 1.23 - 0.22 * u, 54, 0.42, 0.05)
    elif i == "thanks":
        view((0.283, -0.135, 0.376), 1.79 - 0.19 * u, 49, -0.19, 0.108, 5.2)
    elif i == "reach":
        view(k + V((0.006, 0.015, 0.137)), 0.898 - 0.13 * u, 53, 0.84, 0.20, 5.4)
    elif i == "challenge":
        view((0.017, -0.087, 0.359), 1.61 - 0.073 * u, 48, 0.31, 0.17, 4.7)
    elif i == "horror":
        view((0.029, -0.251, 0.401), 1.745 - 0.24 * u, 46, -0.093, 0.06, 5.3)
    elif i == "dive":
        view((-0.068, -0.18, 0.56), 2.34 + 0.29 * u, 42, 0.018, 0.04, 5.2)
    elif i == "listen":
        view((0.031, -0.295, 0.388), 1.597 - 0.185 * u, 50, 0.23, 0.027, 4.7)
    elif i == "hero":
        view((0.048, -0.321, 0.655), 2.79 - 0.079 * u, 52, 0.037, 0.034, 5.3)
    elif i == "button":
        view((0.135, -0.376, 0.278), 1.147, 50, 0.22, 0.06)
    else:
        raise ValueError(i)
