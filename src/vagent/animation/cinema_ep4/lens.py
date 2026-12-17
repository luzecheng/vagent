"""Lens choices for the salon. Width is the horizontal field at the subject."""

import bpy
from mathutils import Vector as V
from math import sin, pi
from cinema_v31.motion import ease as E, kick


def camera():
    scene = bpy.context.scene
    obj = bpy.data.objects.new("Wink · dolly", bpy.data.cameras.new("Salon · Vista"))
    scene.collection.objects.link(obj)
    obj.data.sensor_fit = "HORIZONTAL"
    obj.data.sensor_width = 36
    obj.data.clip_start = 0.012
    obj.data.dof.use_dof = True
    obj.data.dof.aperture_blades = 8
    scene.camera = obj
    return obj


HITS = [
    (15.81, 0.021),
    (19.75, 0.014),
    (26.51, 0.021),
    (28, 0.048),
    (30, 0.044),
    (41.5, 0.025),
    (48.91, 0.018),
    (56.875, 0.022),
]


def shoot(cam, i, u, t, a, shake):
    h, d, m, k = a["head"], a["duck"], a["owl"], a["bulb"]
    x, y, z = a["x"], a["y"], a["z"]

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

    if i == "salon":
        view((0.048, 0.09, 0.458), 2.86 - 0.62 * E(u, 0, 1), 47, 0.12 - 0.21 * u, 0.151, 6)
    elif i in ("tie", "tilt", "duel"):
        view((-0.039, 0.2, 0.554), 1.85 - 0.15 * u, 54, 0.08, 0.056, 9)
    elif i in ("finder", "switch"):
        view(h + V((0.057, 0.031, -0.043)), 0.83 - 0.15 * u, 56, 1.06, 0.25, 4, focus=h)
    elif i in ("wink", "other", "portrait", "keeper", "proof", "pair"):
        view(m + V((0, 0, -0.046)), 1.026 - 0.118 * u, 61, -0.52, 0.06, 5)
    elif i in ("spinning", "flop"):
        view((-0.038, -0.138, 0.175), 0.76 - 0.04 * u, 53, 0.16, 0.036, 4.8)
    elif i == "idea":
        view((-0.52, -0.27, 0.475), 2.22, 49, 0.24, 0.18, 6.2)
    elif i == "seat":
        view((-0.58, -0.45, 0.47), 2.57, 49, 0.38, 0.15, 6.2)
    elif i == "handoff":
        view((-0.402, -0.232, 0.261), 1.023 - 0.12 * u, 47, -0.22, 0.35, 7, focus=k)
    elif i in ("glide", "reverse"):
        view((x, -0.77, 0.45), 2.33 - 0.19 * u, 44, 0.46 - 0.32 * u, 0.076, 6)
    elif i in ("watch", "track", "teaseowl", "copy", "invert"):
        view(m + V((0, 0, -0.032)), 1.13 - 0.15 * u, 46, -0.18 if t < 28 else 0.04, 0.065, 6)
    elif i == "rally":
        view((-0.767, -0.42, 0.471), 3.68 - 0.32 * u, 44, 0.145, 0.22, 8)
    elif i == "push":
        view((-1.79, -0.765, 0.466), 2.16, 37, 0.56, 0.018, 6, 0.07)
    elif i == "brake":
        view((0.46 * x + 0.23, -0.74, 0.42), max(1.88, 1.89 - x), 41, 0.27, 0.052, 6, -0.046)
    elif i == "launch":
        view((x + 0.147, -0.77, z + 0.348), 2.70 + 0.51 * u, 41, 0.14, 0.064, 6, -0.073 * sin(u * pi))
    elif i == "dive":
        view((2, -0.77, 0.598 + 0.41 * (1 - E(t, 29.38, 30))), 2.53 - 0.27 * u, 47, -0.24, 0.115, 6)
    elif i == "kick":
        view((2.03, -0.77, 0.557), 2.22 - 0.26 * u, 45, 0.16, 0.21, 5)
    elif i == "peek":
        view((2.02, -0.901, 0.515), 1.43 - 0.36 * u, 51, -0.25, 0.155, 6)
    elif i in ("tease", "lightbulb"):
        view(h + V((0, 0, 0.03)), 0.866 - 0.125 * u, 49, -0.03, 0.16, 5)
    elif i == "escape":
        view((1.54, -0.8, 0.77 + 0.31 * sin(pi * u)), 3.06, 42, 0.19, 0.059, 6)
    elif i == "shake":
        run = E(t, 42.43, 42.74)
        view((x, -0.81 - 0.33 * run, 0.43), 1.77 + 0.43 * run, 51, 0.18, 0.114, 6)
    elif i == "wide":
        cross = 1 - E(t, 43.09, 43.66)
        view(
            (-0.064, 0.105 - 0.52 * cross, 0.498 - 0.095 * cross),
            2.64 - 0.48 * u + 0.52 * cross,
            50, -0.08, 0.079, 7,
        )
    elif i == "signal":
        view((-0.439, -0.23, 0.349), 1.48 - 0.17 * u, 51, -0.22, 0.21, 5.7)
    elif i == "dance":
        view((-0.048, 0.18, 0.593), 2.59 - 0.26 * u, 52, -0.12, 0.043, 7)
    elif i == "echo":
        view((-0.113, 0.49, 0.554), 2.42 + 0.092 * u, 58, -0.47, 0.26, 8)
    elif i == "flight":
        view(
            (-0.127, 0.47, 0.53 + 0.422 * E(t, 52.68, 54.25)), 2.54 + 0.72 * E(u, 0, 0.74), 49, -0.47, 0.25, 7
        )
    elif i in ("silence", "drop"):
        view((-0.12, 0.49, 1.192), 2.55, 53, -0.16, 0.034, 7)
    elif i == "squeeze":
        view(d + V((0.04, 0, -0.044)), 0.77, 47, 0.5, 0.12, 6)
    elif i in ("curl", "print"):
        view((-0.07, 0.49, 1.298), 2.42, 55, -0.21, 0.048, 7)
    elif i == "again":
        view(m + V((0, 0, -0.009)), 1.125 - 0.193 * u, 54, -0.33, 0.026, 5)
    else:
        raise KeyError(i)
