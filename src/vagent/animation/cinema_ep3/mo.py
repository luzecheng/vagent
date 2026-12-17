"""Mo the three-toed sloth. Metres, Z up, looking down -Y.

After v2.asset_loader.load(), call build(ctx) once. Bake transforms and
each value in rig["keys"]. The appendable collection includes the grip
marker, all felt fibres, scarf and facial pose targets.
"""

from math import cos, sin, pi, sqrt

import bpy
import numpy as np
from mathutils import Euler, Vector as V

from felt import wool
from kit import (
    add_subsurf,
    assign_mat,
    clamp,
    make_capsule,
    make_eyelid_shell,
    make_loft,
    make_obj,
    make_pbr_mat,
    make_sphere,
    make_stylized_coat_mat,
    make_tube_along_points,
    set_smooth,
)
from v2.visitors import _collect


def _palette():
    mats = {
        k: make_stylized_coat_mat("Mo_" + k, value)
        for k, value in {
            "Back": "897265",
            "Belly": "BC9C7A",
            "Palm": "634639",
            "Toffee": "B48766",
            "Face": "FFE0B0",
            "Mask": "684439",
            "Lid": "805747",
            "Brow": "412523",
            "Blush": "EA9467",
            "Silk": "15A39C",
            "Mint": "7BDDBC",
            "Pine": "087A75",
        }.items()
    }
    mats.update(
        Nose=make_pbr_mat("Mo_Nose", "372224", rough=0.35, coat=0.13),
        Lip=make_pbr_mat("Mo_Cavity", "471620", rough=0.7, specular=0.1),
        Tongue=make_pbr_mat("Mo_Tongue", "F47D70", rough=0.65),
        Sclera=make_pbr_mat("Mo_Sclera", "FFF5D9", rough=0.29),
        Iris=make_pbr_mat("Mo_Amber", "935128", rough=0.23, coat=0.46),
        Ink=make_pbr_mat("Mo_Ink", "1B1117", rough=0.21, coat=0.35),
        Gold=make_pbr_mat("Mo_Stud", "FFB237", metallic=0.65),
        Claw=make_pbr_mat("Mo_Horn", "FFE1AE", rough=0.48),
        Glint=make_pbr_mat("Mo_Shine", "FFFFFF", emit_hex="FFFFFF", emit_strength=0.80),
    )
    return mats


def _tube(parent, name, mat, pts, radii):
    return add_subsurf(
        make_tube_along_points("Mo_" + name, mat, pts, [(r, r) for r in radii], parent=parent, segs=10), 1
    )


def _surface(name, mat, parent, vertices, faces):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    set_smooth(mesh)
    return assign_mat(make_obj(name, mesh, parent), mat)


def _skin(x, z):
    """Cheek surface. Markings follow its curvature instead of flat discs."""
    return -0.064 - 0.114 * sqrt(max(0.001, 1 - (x / 0.164) ** 2 - (z / 0.133) ** 2))


def _patch(head, mat, sign, side, fur):
    # Swept eye markings taper at the outer corners of the face.
    verts, faces = [], []
    rings, sides = 12, 48
    for i in range(rings + 1):
        r = 0.001 if i == 0 else i / rings
        for j in range(sides):
            u = r * cos(2 * pi * j / sides)
            v = r * sin(2 * pi * j / sides)
            x = 0.092 + 0.061 * u
            z = 0.008 - 0.030 * u + 0.046 * v * (1 - 0.24 * u)
            verts.append((sign * x, _skin(x, z) - 0.006 - 0.003 * (1 - r * r), z))
            if i:
                a = (i - 1) * sides + j
                b = (i - 1) * sides + (j + 1) % sides
                ids = (a, a + sides, b + sides, b)
                faces.append(ids if sign == 1 else ids[::-1])
    faces.append(tuple(range(sides))[::sign])
    ob = _surface("Mo_Mask" + side, mat["Mask"], head, verts, faces)
    # Hem the outside edge into the underlying pile.
    hem = ob.modifiers.new("Turned edge", "SOLIDIFY")
    hem.thickness = 0.009
    hem.offset = -1
    bevel = ob.modifiers.new("Soft border", "BEVEL")
    bevel.width = 0.003
    bevel.segments = 3
    fur.append((ob, 1750, 0.0032))


def _mouth(rig, mat):
    """A widening smile and tongue, sampled on the curved muzzle."""
    head = rig["head"]
    for name, material, rows in [("Grin", "Lip", 8), ("Tongue", "Tongue", 5)]:

        def form(joy):
            verts = []
            for i in range(41):
                u = (i - 20) / 20
                x = u * (0.042 + 0.027 * joy)
                curve = max(0.001, sqrt(1 - u * u))
                top = -0.056 + 0.004 * joy + (0.002 + 0.016 * joy) * u * u + 0.003 * curve
                bottom = -0.056 - 0.036 * joy + (0.002 + 0.056 * joy) * u * u - 0.004 * curve
                for j in range(rows):
                    k = j / (rows - 1)
                    depth = 0.006
                    if material == "Tongue":
                        k *= max(0.0, 1 - u * u * 2.3) * 0.43 * joy
                        depth += 0.0013
                    z = bottom + (top - bottom) * k
                    verts.append((x, _skin(x, z) - depth, z))
            return verts

        faces = [(i, i + rows, i + rows + 1, i + 1) for i in range(40 * rows) if (i + 1) % rows]
        ob = _surface("Mo_" + name, mat[material], head, form(0), faces)
        ob.shape_key_add(name="Basis")
        for i in range(1, 4):
            key = ob.shape_key_add(name="Smile_%d" % i, from_mix=False)
            key.data.foreach_set("co", np.array(form(i / 3), "f").ravel())
            rig["keys"].append(key)


def _head(rig, mat, fur):
    head = rig["head"]
    crown = make_sphere("Mo_Crown", mat["Back"], head, scale=(0.191, 0.155, 0.159), segs=56, rings=40)
    skin = make_sphere("Mo_Face", mat["Face"], head, (0, -0.064, 0), (0.164, 0.114, 0.133), segs=64, rings=48)
    fur.extend([(crown, 17400, 0.0095), (skin, 9500, 0.0043)])
    rig["tuft"] = tuft = make_obj("Mo_Breeze", parent=head, loc=(-0.009, -0.005, 0.137))
    for i in range(3):
        x = (i - 1) * 0.024
        h = [0.036, 0.046, 0.032][i]
        lock = _tube(
            tuft,
            "Cowlick%d" % i,
            mat["Back"],
            [(x, 0, 0), (x, -0.008, 0.014), (x + 0.008, -0.02, h * 0.82), (x + 0.033, -0.027, h)],
            [0.012, 0.020, 0.013, 0.0008],
        )
        fur.append((lock, 560, 0.005))

    rig["eyes"] = []
    for sign, side in [(-1, "L"), (1, "R")]:
        _patch(head, mat, sign, side, fur)
        socket = make_obj("Mo_Socket" + side, parent=head, loc=(0.070 * sign, -0.154, 0.019))
        look = make_obj("Mo_Look" + side, parent=socket)
        make_sphere("Mo_White" + side, mat["Sclera"], socket, scale=(0.032,) * 3)
        make_sphere("Mo_Iris" + side, mat["Iris"], look, (0, -0.025, 0), (0.023, 0.010, 0.025))
        make_sphere("Mo_Pupil" + side, mat["Ink"], look, (0, -0.0305, 0), (0.0185, 0.006, 0.020))
        for i, (x, z, r) in enumerate([(-0.007, 0.008, 0.0048), (0.007, -0.004, 0.002)]):
            make_sphere(
                "Mo_Glint%d" % i + side,
                mat["Glint"],
                look,
                (x, -0.0357, z),
                (r, 0.32 * r, r),
                segs=14,
                rings=10,
            )
        lids = [
            make_eyelid_shell("Mo_Lid%d" % i + side, mat["Lid"], socket, 0.0395, upper=not i)
            for i in range(2)
        ]
        brow = _tube(
            head,
            "Brow" + side,
            mat["Brow"],
            [
                (-0.020, 0, 0),
                (-0.010, -0.002, 0.005),
                (0, -0.003, 0.006),
                (0.014, 0, 0.004),
                (0.021, 0.002, 0),
            ],
            [0.001, 0.005, 0.0055, 0.004, 0.001],
        )
        rig["eyes"].append((look, *lids, brow))
        x, z = 0.095, -0.047
        make_sphere(
            "Mo_Cheek" + side,
            mat["Blush"],
            head,
            (sign * x, _skin(x, z) - 0.001, z),
            (0.019, 0.005, 0.010),
            (0.39, 0, 0.50 * sign),
        )
        for i, (x, z) in enumerate([(0.082, -0.036), (0.096, -0.042), (0.087, -0.05)]):
            make_sphere(
                "Mo_Freckle%d" % i + side,
                mat["Toffee"],
                head,
                (sign * x, _skin(x, z) - 0.006, z),
                (0.003,) * 3,
                segs=12,
                rings=8,
            )
    nose = make_sphere("Mo_Nose", mat["Nose"], head, (0, -0.178, -0.013), (0.036, 0.022, 0.022))
    for point in nose.data.vertices:
        point.co.x *= 1 + 0.24 * point.co.z
    for sign in (-1, 1):
        make_sphere(
            "Mo_Nostril",
            mat["Ink"],
            head,
            (0.014 * sign, -0.197, -0.019),
            (0.0065, 0.002, 0.0038),
            (0, -0.3 * sign, 0.13 * sign),
        )
    _mouth(rig, mat)


def _body(rig, mat, fur):
    root, body = rig["root"], rig["body"]
    fur.append(
        (make_sphere("Mo_Torso", mat["Back"], body, (0, 0.002, 0.098), (0.140, 0.126, 0.167)), 12300, 0.008)
    )
    fur.append(
        (make_sphere("Mo_Belly", mat["Belly"], body, (0, -0.054, 0.087), (0.112, 0.090, 0.123)), 6400, 0.005)
    )
    # The knotted silk neckerchief has a separate flutter channel.
    scarf = make_obj("Mo_Neckerchief", parent=body, loc=(0, 0, 0.191))
    make_sphere("Mo_Collar", mat["Silk"], scarf, (0, -0.016, 0.004), (0.145, 0.137, 0.044), (0, -0.082, 0))
    make_sphere("Mo_Piping", mat["Mint"], scarf, (0, -0.018, -0.009), (0.141, 0.133, 0.036), (0, -0.082, 0))
    make_sphere("Mo_Knot", mat["Pine"], scarf, (-0.074, -0.134, -0.017), (0.035, 0.030, 0.028))
    make_sphere("Mo_Stud", mat["Gold"], scarf, (-0.074, -0.163, -0.018), (0.010, 0.005, 0.010))
    rig["ends"] = ends = make_obj("Mo_Flutter", parent=scarf, loc=(-0.073, -0.139, -0.023))
    for j in range(2):
        ob = make_loft(
            "Mo_ScarfEnd%d" % j,
            mat[["Pine", "Silk"][j]],
            [
                (0, 0.012, 0.006, 0, 0),
                (0.022, 0.023, 0.007, 0, 0.004),
                (0.068, 0.027, 0.007, 0, -0.004),
                (0.090, 0.002, 0.002, 0.009, 0),
            ],
            parent=ends,
            rot=(0.13 * j, pi - 0.21 + j * 0.68, 0.18),
        )
        add_subsurf(ob, 2)
    rig["arms"] = []
    for sign, side in [(-1, "L"), (1, "R")]:
        fur.append(
            (
                make_sphere(
                    "Mo_Haunch" + side, mat["Back"], root, (0.068 * sign, 0.002, 0.096), (0.062, 0.072, 0.083)
                ),
                2400,
                0.006,
            )
        )
        foot = make_sphere(
            "Mo_Foot" + side, mat["Palm"], root, (0.072 * sign, -0.034, 0.037), (0.059, 0.080, 0.037)
        )
        fur.append((foot, 1300, 0.003))
        upper = make_capsule("Mo_Upper" + side, mat["Back"], root, radius=0.047, length=0.120)
        lower = make_capsule("Mo_Fore" + side, mat["Back"], root, radius=0.043, length=0.120)
        wrist = make_obj("Mo_Wrist" + side, parent=root)
        palm = make_sphere("Mo_Palm" + side, mat["Palm"], wrist, scale=(0.041, 0.036, 0.045))
        fur.extend([(upper, 2400, 0.007), (lower, 2150, 0.007), (palm, 1080, 0.004)])
        for j in range(-1, 2):
            x = j * 0.019
            _tube(
                root,
                "Toe" + side,
                mat["Claw"],
                [
                    (x + 0.072 * sign, -0.092, 0.036),
                    (x + 0.072 * sign, -0.113, 0.036),
                    (x + 0.072 * sign, -0.127, 0.025),
                    (x + 0.072 * sign, -0.127, 0.011),
                ],
                [0.009, 0.010, 0.006, 0.002],
            )
            _tube(
                wrist,
                "Hook" + side,
                mat["Claw"],
                [
                    (x, -0.009, -0.016),
                    (x, -0.020, -0.033),
                    (x, -0.021, -0.051),
                    (x, -0.012, -0.059),
                    (x, 0.004, -0.059),
                ],
                [0.009, 0.009, 0.007, 0.005, 0.0018],
            )
        rig["arms"].append((upper, lower, wrist))
        if sign == 1:
            rig["hand"] = make_obj("Mo_Grip", parent=wrist, loc=(0, 0, -0.059))


def build(ctx):
    if "mo" in ctx:
        return ctx["mo"]
    root = make_obj("Mo_Root")
    root["asset_id"] = "character.sloth"
    body = make_obj("Mo_Waist", parent=root, loc=(0, 0, 0.116))
    rig = dict(root=root, body=body, head=make_obj("Mo_Head", parent=body), keys=[])
    fur, mat = [], _palette()
    _body(rig, mat, fur)
    _head(rig, mat, fur)
    bpy.context.view_layer.update()
    rng = np.random.default_rng(3303)
    for ob, count, length in fur:
        wool(ob, rng, count, length)
    _collect(root)
    ctx["mo"] = rig
    pose(rig, (0, 0, 0))
    return rig


def _bone(ob, start, end):
    delta = end - start
    ob.location = start
    ob.rotation_euler = V((0, 0, 1)).rotation_difference(delta).to_euler()
    ob.scale = (1.0, 1.0, delta.length / 0.120)


def pose(r, xyz, yaw=0.0, tilt=0.0, smile=0.0, blink=0.0, spread=0.0, reach=0.0, lean=0.0, gaze=0.0, t=0.0):
    """Sweep arms open with spread. At reach=.5 the hand offers a greeting.
    At reach=1, spread=0 the finger marker
    is (.165, -.245, .011) in root space. A forward lean of .85 suits a pickup.
    """
    if len(xyz) != 3 or not np.isfinite([*xyz, yaw, tilt, smile, blink, spread, reach, lean, gaze, t]).all():
        raise ValueError("Mo expects finite pose controls and a 3D stance point")
    smile, blink, spread, reach = map(clamp, (smile, blink, spread, reach))
    gaze = clamp(gaze, -1.0, 1.0)
    root, body, head = r["root"], r["body"], r["head"]
    root.location = xyz
    root.rotation_euler = (Euler((0, tilt, 0)).to_matrix() @ Euler((0, 0, yaw)).to_matrix()).to_euler()
    body.rotation_euler.x = lean
    body.location.z = 0.116 + 0.0025 * sin(2.7 * t)
    head.location = (0, -0.011, 0.354 + 0.003 * smile)
    head.rotation_euler = (
        -0.50 * lean + 0.19 * reach - 0.08 * smile + 0.014 * sin(2.7 * t),
        0.022 * sin(1.7 * t) + 0.063 * smile,
        0.14 * gaze,
    )
    r["tuft"].rotation_euler = (
        0.04 * sin(2.5 * t) + 0.22 * spread,
        -0.16 * smile + 0.19 * spread * sin(7 * t),
        0,
    )
    r["ends"].rotation_euler = (
        0.04 * sin(2.7 * t) - 0.19 * spread,
        0.06 * sin(2 * t) + 0.79 * spread,
        0.11 * spread * sin(10 * t),
    )
    for i, key in enumerate(r["keys"]):
        key.value = max(0.0, 1 - abs(smile * 3 - i % 3 - 1))
    for sign, (look, upper, lower, brow), (arm, fore, hand) in zip(
        (-1, 1), r["eyes"], r["arms"], strict=True
    ):
        look.rotation_euler = (0.18 * reach - 0.09 * spread, 0, 0.30 * gaze - 0.031 * sign)
        upper.rotation_euler.x = -(0.46 + 0.83 * smile + 0.18 * spread) * (1 - blink) + 0.018 * blink
        lower.rotation_euler.x = (0.93 - 0.18 * smile) * (1 - blink) - 0.018 * blink
        bx, bz = 0.056, 0.074 + 0.012 * smile - 0.004 * blink
        brow.location = (sign * bx, _skin(bx, bz) - 0.002, bz)
        brow.rotation_euler = (0, 0.17 * sign * (1 - smile), 0.33 * sign)
        pick = reach if sign == 1 else 0.0
        shoulder = body.location + body.rotation_euler.to_matrix() @ V((sign * 0.115, -0.005, 0.167))
        elbow = V((sign * 0.179, -0.038 - 0.105 * lean, 0.178))
        palm = V((sign * 0.131, -0.136 - 0.119 * lean, 0.109 + 0.006 * sin(2.7 * t + sign)))
        elbow = elbow.lerp(V((0.206, -0.152, 0.164)), pick)
        palm = palm.lerp(V((0.165, -0.245, 0.070)), pick)
        # Extend the palm first, then turn the claws down to pick up an item.
        offer = 4 * pick * (1 - pick)
        elbow += offer * V((0.008, -0.043, 0.052 - 0.045 * lean))
        palm += offer * V((0.017, -0.082, 0.139 - 0.109 * lean))
        elbow = elbow.lerp(shoulder + V((sign * 0.148, -0.018, 0.044 + 0.009 * sin(5 * t))), spread)
        palm = palm.lerp(shoulder + V((sign * 0.292, -0.029, 0.121 + 0.023 * sin(5 * t))), spread)
        _bone(arm, shoulder, elbow)
        _bone(fore, elbow, palm)
        hand.location = palm
        hand.rotation_euler = (-1.24 * offer * (1 - spread), -sign * spread * 1.98, 0)
    bpy.context.view_layer.update()
    return head.matrix_world.translation.copy()
