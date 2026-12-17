"""Hulu, the owlet. Z up, looking down -Y, metres, pivot between the feet.

Build once after v2.asset_loader.load. The unkeyed guest collection includes
its fibres. Every pose is absolute, so cuts can be sampled in any order.
"""

from math import cos, pi, sin, sqrt

import bpy
import numpy as np

from felt import wool
from kit import (
    add_subsurf,
    clamp,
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
    cloth = {
        "Bark": "57302B",
        "Chestnut": "884932",
        "Ginger": "B26A40",
        "Toffee": "D49557",
        "Down": "F3CA90",
        "Vanilla": "FFE7BD",
        "Blush": "F19867",
        "Brow": "482229",
        "Wine": "92233B",
        "Ribbon": "C8394C",
        "Hem": "EB6166",
    }
    return {
        **{k: make_stylized_coat_mat("Hulu_" + k, v) for k, v in cloth.items()},
        "Brass": make_pbr_mat("Hulu_Brass", "FFBC55", metallic=0.58, rough=0.24),
        "Beak": make_pbr_mat("Hulu_Beak", "FFA032", rough=0.38, coat=0.14),
        "Feet": make_pbr_mat("Hulu_Feet", "EB6B23", rough=0.53),
        "Horn": make_pbr_mat("Hulu_Horn", "FFD279", rough=0.46),
        "Mouth": make_pbr_mat("Hulu_Mouth", "521224", rough=0.65),
        "Tongue": make_pbr_mat("Hulu_Tongue", "FF5266", rough=0.36, coat=0.23),
        "Ink": make_pbr_mat("Hulu_Ink", "211321", rough=0.21, coat=0.38),
        "Glint": make_pbr_mat("Hulu_Glint", "FFFDF0", emit_hex="FFFDF0", emit_strength=0.82),
        "Honey": make_pbr_mat("Hulu_Honey", "FFC449", rough=0.33, coat=0.31),
        "Gold": make_pbr_mat("Hulu_Gold", "ED8F20", rough=0.33, coat=0.32),
        "Amber": make_pbr_mat("Hulu_Amber", "B55218", rough=0.33, coat=0.32),
    }


def _tuft(parent, name, mat, pts, radii):
    tube = make_tube_along_points("Hulu_" + name, mat, pts, [(r, r) for r in radii], parent=parent, segs=12)
    return add_subsurf(tube, 1)


def _iris(look, side, mat):
    """Lay radial amber flecks on a spherical cap just inside the lid sweep."""
    segments = 96
    verts, faces, swatches = [], [], []
    # Darken the under-brow side and concentrate the gold in the lower half.
    for i, radius in enumerate((0.043, 0.047, 0.052, 0.059, 0.062, 0.065)):
        for j in range(segments):
            a = j * 2 * pi / segments
            verts.append((radius * cos(a), -sqrt(0.068**2 - radius**2), radius * sin(a)))
            if i:
                k = i * segments + j
                q = i * segments + (j + 1) % segments
                faces.append((k - segments, k, q, q - segments))
                shade = (1, 2, 2, 1, 0)[i - 1]
                shade += int(sin(a) < -0.25) - int(sin(a) > 0.35) - int((j * 43) % 13 < 4)
                swatches.append(max(0, min(2, shade)))
    mesh = bpy.data.meshes.new("Hulu_Iris" + side)
    mesh.from_pydata(verts, [], faces)
    set_smooth(mesh)
    mesh.update()
    make_obj(mesh.name, mesh, look)
    for name in ("Amber", "Gold", "Honey"):
        mesh.materials.append(mat[name])
    mesh.polygons.foreach_set("material_index", swatches)
    # The dark sphere is the limbal ring. Its front also forms the pupil.
    make_sphere("Hulu_Eye" + side, mat["Ink"], look, scale=(0.0675,) * 3, segs=56, rings=40)
    for j, (x, z, r) in enumerate([(-0.017, 0.023, 0.011), (0.018, -0.013, 0.0048)]):
        y = -sqrt(0.068**2 - x * x - z * z)
        make_sphere(
            f"Hulu_Glint{side}{j}",
            mat["Glint"],
            look,
            (x, y, z),
            (r, 0.0023, r),
            (-0.36 if not j else 0.19, 0, -0.25 if not j else 0.26),
            segs=20,
            rings=12,
        )


def _disc(rig, mat, fur, s, side):
    head = rig["head"]
    for name, shade, x, y, z, scale, count in [
        ("Ruff", "Ginger", 0.085, -0.081, -0.003, (0.121, 0.093, 0.143), 4100),
        ("Cheek", "Vanilla", 0.084, -0.097, -0.010, (0.114, 0.092, 0.130), 5800),
        ("Ring", "Down", 0.084, -0.143, 0.004, (0.094, 0.056, 0.094), 2100),
        ("Socket", "Bark", 0.084, -0.159, 0.004, (0.082, 0.047, 0.082), 1400),
    ]:
        disc = make_sphere("Hulu_" + name + side, mat[shade], head, (x * s, y, z), scale, segs=48, rings=32)
        fur.append((disc, count, 0.0035))
    socket = make_obj("Hulu_Look" + side, parent=head, loc=(0.084 * s, -0.167, 0.004))
    look = make_obj("Hulu_Pupil" + side, parent=socket)
    _iris(look, side, mat)
    upper, lower = [
        make_eyelid_shell(
            "Hulu_Lid" + side + str(i),
            mat["Toffee" if i else "Ginger"],
            socket,
            0.073 - i * 0.0009,
            upper=not i,
            segs=48,
        )
        for i in range(2)
    ]
    # Keep a dark, arched eyelash visible on a closed eye at storyboard scale.
    fringe = [(0.076 * cos(a), -0.076 * sin(a), 0) for a in np.linspace(0.48, pi - 0.48, 13)]
    _tuft(upper, "Lash" + side, mat["Brow"], fringe, [0.001, 0.004] + [0.005] * 9 + [0.004, 0.001])
    brow = _tuft(
        head,
        "Brow" + side,
        mat["Brow"],
        [
            (s * x, y, z)
            for x, y, z in [
                (-0.051, 0.005, -0.008),
                (-0.029, -0.006, 0.015),
                (0.003, -0.010, 0.019),
                (0.034, -0.002, 0.015),
                (0.063, 0.023, 0.021),
            ]
        ],
        [0.003, 0.011, 0.012, 0.010, 0.001],
    )
    rig["eyes"].append((look, upper, lower, brow))
    for i, (x, z, size) in enumerate([(0.135, -0.077, 0.017), (0.115, -0.089, 0.009)]):
        y = -0.097 - 0.092 * sqrt(1 - ((x - 0.084) / 0.114) ** 2 - ((z + 0.010) / 0.130) ** 2)
        make_sphere(
            f"Hulu_Freckle{side}{i}",
            mat["Blush"],
            head,
            (s * x, y, z),
            (size, 0.004, 0.007),
            (0.58, -0.18 * s, 0.41 * s),
            segs=20,
            rings=12,
        )
    for i, (shade, x, y, high) in enumerate(
        [("Bark", 0.120, 0.015, 0.206), ("Chestnut", 0.139, 0.014, 0.165), ("Toffee", 0.124, -0.013, 0.185)]
    ):
        plume = _tuft(
            head,
            f"Plume{side}{i}",
            mat[shade],
            [
                (s * x, y, 0.079),
                (s * (x + 0.011), y, 0.122),
                (s * (x + 0.042), y + 0.002, high - 0.030),
                (s * (x + 0.074), y + 0.019, high),
            ],
            [0.026, 0.058, 0.028, 0.001] if i != 2 else [0.011, 0.034, 0.020, 0.001],
        )
        fur.append((plume, 1300 if i != 2 else 700, 0.006))


def _bill(rig, mat):
    head = rig["head"]
    # Taper the mandibles and hook the tip of the upper beak down.
    for name, shade, rows in [
        (
            "Bill",
            "Beak",
            [
                (0.025, 0.005, 0.004, 0, 0.009),
                (0.016, 0.024, 0.026, 0, 0.005),
                (0.002, 0.034, 0.041, 0, 0.003),
                (-0.007, 0.027, 0.031, 0, -0.006),
                (-0.024, 0.003, 0.003, 0, -0.034),
            ],
        ),
        (
            "Jaw",
            "Feet",
            [
                (0.002, 0.028, 0.029, 0, 0),
                (-0.008, 0.026, 0.031, 0, -0.001),
                (-0.022, 0.008, 0.011, 0, -0.009),
                (-0.023, 0.003, 0.006, 0, -0.009),
            ],
        ),
    ]:
        rig[name] = add_subsurf(
            make_loft("Hulu_" + name, mat[shade], rows, parent=head, loc=(0, -0.191, -0.047)), 2
        )
    rig["mouth"] = make_sphere("Hulu_Mouth", mat["Mouth"], head, (0, -0.193, -0.056))
    rig["tongue"] = make_obj("Hulu_Tongue", parent=head)
    make_sphere("Hulu_Tip", mat["Tongue"], rig["tongue"], scale=(0.022, 0.019, 0.031))
    make_sphere(
        "Hulu_Dimple",
        mat["Ribbon"],
        rig["tongue"],
        (0, -0.018, 0.007),
        (0.0014, 0.002, 0.012),
        segs=16,
        rings=12,
    )


def _wing(rig, mat, fur, s, side):
    """Two overlapping rows of flight feathers, with a hinged fan at the wrist."""
    wing = make_obj("Hulu_Wing" + side, parent=rig["body"], loc=(s * 0.130, 0.011, 0.160))
    rig["wings"].append(wing)
    wrist = make_obj("Hulu_Wrist" + side, parent=wing, loc=(s * 0.025, 0, -0.090))
    rig["wrists"].append(wrist)
    shoulder = make_sphere(
        "Hulu_Shoulder" + side, mat["Chestnut"], wing, (s * 0.023, -0.003, -0.058), (0.060, 0.090, 0.116)
    )
    fur.append((shoulder, 3600, 0.0065))
    for row, lengths in enumerate(((0.195, 0.248, 0.266, 0.251, 0.212), (0.107, 0.140, 0.136, 0.114))):
        for i, length in enumerate(lengths):
            offset = i - (len(lengths) - 1) / 2
            shade = (("Bark", "Chestnut"), ("Ginger", "Toffee"))[row][i % 2]
            feather = make_sphere(
                f"Hulu_Quill{side}{row}{i}",
                mat[shade],
                wrist,
                (
                    s * (0.014 - 0.036 * row + offset * 0.010),
                    -0.014 - 0.031 * row + 0.006 * offset,
                    -0.43 * length,
                ),
                (0.031, 0.024, 0.57 * length),
                (0.11 * offset, -s * 0.20 * offset, 0),
                segs=24,
                rings=18,
            )
            for v in feather.data.vertices:
                v.co.x *= 1 + 0.20 * v.co.z
            rig["feathers"].append((feather, s, offset))
            fur.append((feather, 580, 0.004))


def _body(rig, mat, fur):
    body = rig["body"]
    for name, shade, loc, scale, count, length in [
        ("Body", "Chestnut", (0, 0.008, 0.106), (0.154, 0.146, 0.164), 13100, 0.009),
        ("Bib", "Down", (0, -0.047, 0.091), (0.127, 0.113, 0.142), 6200, 0.005),
    ]:
        ob = make_sphere("Hulu_" + name, mat[shade], body, loc, scale, segs=48, rings=36)
        fur.append((ob, count, length))
    # Two rows of scallops follow the curvature of the soft belly.
    for row, count in enumerate((3, 2)):
        for i in range(count):
            x = (i - (count - 1) * 0.5) * 0.058
            z = 0.087 - row * 0.047
            pts = []
            for u in (-1, -0.5, 0, 0.5, 1):
                px, pz = x + u * 0.021, z + 0.013 * abs(u)
                py = -0.047 - 0.113 * sqrt(1 - (px / 0.127) ** 2 - ((pz - 0.091) / 0.142) ** 2)
                pts.append((px, py - 0.002, pz))
            _tuft(body, f"Chevron{row}{i}", mat["Ginger"], pts, [0.001, 0.005, 0.008, 0.005, 0.001])
    bow = rig["tie"] = make_obj("Hulu_Tie", parent=body, loc=(0, -0.152, 0.159))
    make_sphere("Hulu_Knot", mat["Wine"], bow, (0, -0.011, 0), (0.024, 0.021, 0.023))
    make_sphere("Hulu_Pin", mat["Brass"], bow, (0, -0.030, 0), (0.010, 0.006, 0.010))
    for s, side in [(-1, "L"), (1, "R")]:
        loop = make_loft(
            "Hulu_Loop" + side,
            mat["Ribbon"],
            [
                (0, 0.010, 0.011, 0, 0),
                (0.026, 0.016, 0.016, 0, 0),
                (0.063, 0.038, 0.020, 0, 0.004),
                (0.079, 0.037, 0.020, 0, 0.009),
                (0.083, 0.004, 0.003, 0, 0.009),
            ],
            parent=bow,
            rot=(0, s * pi / 2, 0),
        )
        add_subsurf(loop, 2)
        for j in (-1, 1):
            _tuft(
                bow,
                "Fold" + side,
                mat["Wine" if j == -1 else "Hem"],
                [(s * 0.017, -0.013, 0), (s * 0.041, -0.017, 0.005 * j), (s * 0.065, -0.013, 0.017 * j)],
                [0.001, 0.003, 0.001],
            )
        _wing(rig, mat, fur, s, side)
        foot = make_obj("Hulu_Foot" + side, parent=rig["root"], loc=(s * 0.064, -0.018, 0))
        make_sphere("Hulu_Heel" + side, mat["Feet"], foot, (0, 0, 0.035), (0.038, 0.049, 0.035))
        for j in (-1, 0, 1):
            y = -0.058 + abs(j) * 0.011
            make_sphere(
                f"Hulu_Toe{side}{j}",
                mat["Beak"],
                foot,
                (0.028 * j, y, 0.021),
                (0.018, 0.050, 0.021),
                (0, 0, 0.18 * j),
                segs=20,
                rings=16,
            )
            _tuft(
                foot,
                "Claw" + side,
                mat["Horn"],
                [(0.034 * j, y - 0.033, 0.023), (0.037 * j, y - 0.047, 0.023), (0.040 * j, y - 0.055, 0.005)],
                [0.008, 0.010, 0.001],
            )


def build(ctx):
    if "owl" in ctx:
        return ctx["owl"]
    root = make_obj("Hulu_Root")
    root["asset_id"] = "character.owl"
    body = make_obj("Hulu_Breast", parent=root, loc=(0, 0, 0.095))
    head = make_obj("Hulu_Head", parent=body, loc=(0, -0.011, 0.355))
    rig = dict(root=root, body=body, head=head, eyes=[], wings=[], wrists=[], feathers=[], keys=[])
    mat, fur = _palette(), []
    _body(rig, mat, fur)
    fur.append(
        (
            make_sphere("Hulu_Crown", mat["Chestnut"], head, scale=(0.213, 0.168, 0.179), segs=56, rings=40),
            19800,
            0.0095,
        )
    )
    for s, side in [(-1, "L"), (1, "R")]:
        _disc(rig, mat, fur, s, side)
    _bill(rig, mat)
    bpy.context.view_layer.update()
    rng = np.random.default_rng(4404)
    for ob, count, length in fur:
        wool(ob, rng, count, length)
    _collect(root)
    pose(rig, (0, 0, 0))
    ctx["owl"] = rig
    return rig


def pose(
    r,
    xyz,
    yaw=0.0,
    turn=0.0,
    tilt=0.0,
    bow=0.0,
    left=0.0,
    right=0.0,
    wing_l=0.0,
    wing_r=0.0,
    flap=0.0,
    open_beak=0.0,
    tongue=0.0,
    gaze=0.0,
    t=0.0,
):
    """Yaw, head turn and local roll in radians. Left/right mean screen sides
    when facing camera, 1 closes the lid. Flap and gaze are signed, time in seconds.
    Return the current head centre in world space.
    """
    controls = [*xyz, yaw, turn, tilt, bow, left, right, wing_l, wing_r, flap, open_beak, tongue, gaze, t]
    if len(xyz) != 3 or not np.isfinite(controls).all():
        raise ValueError("Hulu expects a 3D origin and finite pose controls")
    bow, left, right, wing_l, wing_r, tongue = map(clamp, (bow, left, right, wing_l, wing_r, tongue))
    gape = max(clamp(open_beak), tongue * 0.93)
    flap, gaze = clamp(flap, -1, 1), clamp(gaze, -1, 1)
    root, body, head = r["root"], r["body"], r["head"]
    root.location = xyz
    root.rotation_euler.z = yaw
    body.rotation_euler.x = 0.45 * bow
    body.location.z = 0.095 + 0.002 * sin(3.1 * t)
    head.rotation_euler = (0.23 * bow - 0.045 * gape, tilt, turn)
    r["tie"].rotation_euler.y = 0.018 * sin(3.1 * t) + 0.09 * flap * (wing_l + wing_r)
    r["Bill"].rotation_euler.x = -0.48 * gape
    r["Jaw"].rotation_euler.x = 0.82 * gape
    r["mouth"].scale = (0.026, 0.023, 0.002 + 0.022 * gape)
    r["tongue"].location = (0, -0.194 - 0.042 * tongue, -0.052 - 0.027 * tongue)
    r["tongue"].scale = (max(0.001, tongue),) * 3
    for s, (look, upper, lower, brow), blink in zip((-1, 1), r["eyes"], (left, right), strict=True):
        look.rotation_euler = (-0.025, 0, 0.33 * gaze - 0.052 * s)
        upper.rotation_euler.x = -1.36 + 1.26 * blink
        lower.rotation_euler.x = 1.39 - 1.56 * blink
        brow.location = (s * 0.083, -0.158 - 0.010 * blink, 0.095 - 0.013 * blink + 0.006 * gape)
        brow.rotation_euler.y = s * (0.26 * blink - 0.09 * gape)
    for s, wing, wrist, spread in zip((-1, 1), r["wings"], r["wrists"], (wing_l, wing_r), strict=True):
        wing.scale.z = 0.54 + 0.46 * spread
        wing.rotation_euler = (0.11 * (1 - spread), -s * (0.076 + spread * (pi / 2 - 0.076 + 0.54 * flap)), 0)
        wrist.rotation_euler.y = s * (0.084 * (1 - spread) + 0.23 * spread * flap)
    for feather, s, offset in r["feathers"]:
        spread = wing_l if s < 0 else wing_r
        feather.rotation_euler.y = -s * (0.035 + 0.165 * spread) * offset
    bpy.context.view_layer.update()
    return head.matrix_world.translation.copy()
