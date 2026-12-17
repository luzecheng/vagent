"""Free-standing salon props. Metres, floor at z=0, travel along X.

The stool's wheel pivots are in chair space, spin on local Y. Plumes are
unparented with a root at the quill. Nothing here sets keyframes.
"""

from math import cos, pi, sin, tau
from random import Random

import bpy
from .block import SEAT_RADIUS, SEAT_TOP
from kit import (
    make_box as box,
    make_loft as loft,
    make_obj as node,
    make_pbr_mat as pbr,
    make_sphere as ball,
    make_stylized_coat_mat as felt,
    make_tube_along_points as tube,
    make_wood_mat,
    set_smooth,
)

RADIUS = 0.038


def _trim(parent, name, mat, z, rx, ry, thickness):
    pts = [(rx * cos(tau * i / 72), ry * sin(tau * i / 72), z) for i in range(73)]
    tube(name, mat, pts, [(thickness, thickness)] * len(pts), parent=parent, segs=8)


def _chair(brass, gold, walnut, black):
    stool = node("Portrait stool · floor")
    leather = pbr("Stool · billiard green", "1B705C", rough=0.42, coat=0.23, coat_rough=0.33)
    cord = pbr("Stool · green welting", "37917C", rough=0.37)
    wheels = []

    def turn(name, mat, profile, parent=stool, rot=(0, 0, 0)):
        loft(name, mat, [(z, r, r, 0, 0) for z, r in profile], parent=parent, rot=rot, segs=48)

    turn(
        "Turned pedestal",
        walnut,
        [
            (0.083, 0.034),
            (0.09, 0.043),
            (0.106, 0.045),
            (0.114, 0.042),
            (0.122, 0.028),
            (0.136, 0.022),
            (0.15, 0.03),
            (0.161, 0.068),
            (0.165, 0.132),
            (0.171, 0.151),
            (0.179, 0.157),
            (0.19, 0.155),
            (0.195, 0.145),
        ],
    )
    for z, r in ((0.093, 0.044), (0.119, 0.036), (0.152, 0.041), (0.176, 0.156), (0.19, 0.155)):
        _trim(stool, "Gilt inlay", brass, z, r, r, 0.0025)
    turn(
        "Upholstered seat",
        leather,
        [
            (0.19, 0.141),
            (0.194, 0.151),
            (0.199, 0.158),
            (0.208, SEAT_RADIUS),
            (0.224, SEAT_RADIUS),
            (0.231, 0.16),
            (0.238, 0.152),
            (0.243, 0.135),
            (SEAT_TOP, 0.109),
        ],
    )
    _trim(stool, "Piping", cord, 0.23, 0.16, 0.16, 0.0025)
    for i in range(28):
        a = tau * i / 28
        ball("Tack", gold, stool, (0.162 * cos(a), 0.162 * sin(a), 0.21), (0.0032,) * 3, segs=10, rings=6)

    # Splay the front pair so the back pair remain visible from the runway.
    for s in (-1, 1):
        for side in (-1, 1):
            x, y = side * (0.116 if s < 0 else 0.083), s * 0.095
            tube(
                "Curved foot",
                walnut,
                [(0, 0, 0.098), (0.49 * x, 0.49 * y, 0.109), (0.84 * x, 0.84 * y, 0.107), (x, y, 0.089)],
                [(0.021, 0.021), (0.017, 0.017), (0.015, 0.015), (0.014, 0.014)],
                parent=stool,
                segs=12,
            )
            box("Caster bridge", brass, stool, (x, y, 0.085), (0.033, 0.058, 0.014), bevel=0.005)
            for j in (-1, 1):
                box(
                    "Caster fork", brass, stool, (x, y + j * 0.024, 0.062), (0.018, 0.007, 0.054), bevel=0.003
                )
            wheel = node("Caster axle", parent=stool, loc=(x, y, RADIUS))
            wheels.append(wheel)
            turn(
                "Rubber wheel",
                black,
                [
                    (-0.017, 0.03),
                    (-0.015, 0.035),
                    (-0.01, RADIUS),
                    (0.01, RADIUS),
                    (0.015, 0.035),
                    (0.017, 0.03),
                ],
                wheel,
                (pi / 2, 0, 0),
            )
            turn(
                "Brass hub",
                gold,
                [
                    (-0.028, 0.006),
                    (-0.027, 0.008),
                    (-0.02, 0.009),
                    (-0.019, 0.023),
                    (-0.017, 0.027),
                    (0.017, 0.027),
                    (0.019, 0.023),
                    (0.02, 0.009),
                    (0.027, 0.008),
                    (0.028, 0.006),
                ],
                wheel,
                (pi / 2, 0, 0),
            )
            for j in range(5):
                a = tau * j / 5
                ball(
                    "Hub recess",
                    walnut,
                    wheel,
                    (0.016 * cos(a), -0.0195, 0.016 * sin(a)),
                    (0.0047, 0.0015, 0.0047),
                    segs=12,
                    rings=6,
                )
    return stool, wheels


def _case(brass, gold, walnut, black):
    root = node("Travel camera case · floor")
    leather = pbr("Case · oxblood", "843D27", rough=0.45, coat=0.17, coat_rough=0.46)
    belt = pbr("Case · leather trim", "482520", rough=0.51)
    linen = felt("Case · canvas", "B76939", bump_scale=115)
    box("Trunk", linen, root, (0, 0, 0.106), (0.398, 0.337, 0.198), bevel=0.019)
    box("Cover", leather, root, (0, 0, 0.246), (0.405, 0.332, 0.082), bevel=0.016)
    box("Wood edging", walnut, root, (0, 0, 0.015), (0.41, 0.338, 0.03), bevel=0.011)
    box("Lid seam", brass, root, (0, 0, 0.206), (0.406, 0.335, 0.008), bevel=0.003)
    for s in (-1, 1):
        # Two closed leather belts with catches and wraparound corner protectors.
        x = s * 0.128
        box("Harness", belt, root, (x, 0, 0.145), (0.039, 0.343, 0.29), bevel=0.009)
        box("Catch", brass, root, (x, -0.173, 0.205), (0.05, 0.009, 0.072), bevel=0.004)
        box("Catch tab", gold, root, (x, -0.178, 0.208), (0.023, 0.004, 0.042), bevel=0.002)
        ball("Rivet", black, root, (x, -0.179, 0.197), (0.004, 0.001, 0.004), segs=12, rings=8)
        for y in (-0.152, 0.157):
            for z in (0.019, 0.271):
                box("Brass corner", brass, root, (s * 0.188, y, z), (0.044, 0.046, 0.038), bevel=0.011)
        box("Handle hinge", gold, root, (s * 0.061, -0.17, 0.15), (0.025, 0.014, 0.034), bevel=0.006)
    points = [
        (-0.061, -0.17, 0.15),
        (-0.055, -0.172, 0.114),
        (-0.043, -0.172, 0.107),
        (0, -0.172, 0.104),
        (0.043, -0.172, 0.107),
        (0.055, -0.172, 0.114),
        (0.061, -0.17, 0.15),
    ]
    tube("Leather handle", belt, points, [(0.008, 0.008)] * len(points), parent=root, segs=12)
    return root


def _basket():
    root = node("Costume hamper · floor")
    cane = [pbr("Wicker · " + c, c, rough=0.62) for c in ("95522D", "CC8247", "E0A158", "BF7539")]
    loft("Woven base", cane[0], [(0, 0.267, 0.209, 0, 0), (0.02, 0.28, 0.216, 0, 0)], parent=root, segs=64)
    # Alternate over and under each upright. Batch all the weft in one mesh.
    vertices, faces, slots = [], [], []
    spokes, rows = 40, 22
    for j in range(spokes):
        a = tau * j / spokes
        pts = [(0.274 * cos(a), 0.211 * sin(a), 0.009), (0.324 * cos(a), 0.249 * sin(a), 0.371)]
        tube("Willow stake", cane[0], pts, [(0.006, 0.006)] * 2, parent=root, segs=7)
    samples = spokes * 4
    for i in range(rows):
        start = len(vertices)
        z = 0.016 + 0.351 * i / (rows - 1)
        t = (z - 0.009) / 0.362
        for j in range(samples):
            a = tau * j / samples
            weave = 0.007 * cos(spokes * a / 2 + i * pi)
            for k in range(8):
                angle = tau * k / 8
                d = weave + 0.004 * cos(angle)
                vertices.append(
                    (
                        (0.274 + 0.05 * t + d) * cos(a),
                        (0.211 + 0.038 * t + d) * sin(a),
                        z + 0.0088 * sin(angle),
                    )
                )
                p = start + 8 * j
                q = start + 8 * ((j + 1) % samples)
                h = (k + 1) % 8
                faces.append((p + k, q + k, q + h, p + h))
                slots.append((1, 3, 1, 2, 1, 3)[i % 6])
    mesh = bpy.data.meshes.new("Over-under weave")
    mesh.from_pydata(vertices, [], faces)
    for mat in cane:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", slots)
    set_smooth(mesh)
    mesh.update()
    node("Woven willow", mesh, root)
    _trim(root, "Heel", cane[0], 0.011, 0.275, 0.211, 0.011)
    _trim(root, "Bound lip", cane[1], 0.369, 0.324, 0.249, 0.016)
    _trim(root, "Lip cord", cane[2], 0.376, 0.337, 0.262, 0.003)
    return root


def _feather(index, color, ivory):
    """Cupped, bowed vanes with staggered slits and a raised pale shaft."""
    vane = felt("Boa · " + color, color, sheen=0.77, sss=0.035, bump_scale=60)
    vertices, faces, slots = [], [], []
    # Different notches on either side and soft longitudinal ridges.
    for j in range(33):
        t = j / 32
        w = 0.19 * sin(pi * t) ** 0.65 * (0.54 + 0.73 * t)
        cx = (0.05 if index % 2 else -0.05) * t * t
        cy = -0.12 * t * t
        for k, u in enumerate((-1, -0.54, -0.046, 0.046, 0.54, 1)):
            offset = (j + 5 * index + k * 3) % 11
            reach = 0.53 if abs(u) == 1 and offset == 3 else 1
            x = u * w * reach
            z = t + 0.58 * abs(x) * (1 - t)
            vertices.append((cx + x, cy + 0.32 * abs(x) + 0.23 * t * x, z))
            if j and k:
                p = len(vertices) - 1
                faces.append((p - 7, p - 6, p, p - 1))
                slots.append(int(k == 3))
    mesh = bpy.data.meshes.new("Boa vane · " + color)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(vane)
    mesh.materials.append(ivory)
    mesh.polygons.foreach_set("material_index", slots)
    set_smooth(mesh)
    mesh.update()
    return mesh


def _boa(root):
    rng = Random(414)
    ivory = pbr("Boa · pale quill", "FFE7AD", rough=0.66)
    palette = ("1DAFA9", "48C6D9", "F45458", "FF9545", "C45589", "884AB6")
    vanes = [_feather(i, c, ivory) for i, c in enumerate(palette)]

    # Plush centre of the boa rests on the wicker, with matching sections
    # of plumes curling out and down over the sides of the hamper.
    def anchor(a, r, z):
        return ((r + 0.075) * cos(a), r * sin(a), z + 0.006 * sin(4 * a))

    for i in range(6):
        path = [anchor(tau * (i + j / 16) / 6, 0.245, 0.389) for j in range(17)]
        tube(
            "Fluffy boa",
            vanes[2 * (i % 3)].materials[0],
            path,
            [(0.021, 0.023)] * len(path),
            parent=root,
            segs=12,
        )

    for layer, (angle, radius, height) in enumerate(
        ((0.29, 0.227, 0.362), (0.96, 0.236, 0.385), (1.81, 0.248, 0.394), (2.61, 0.265, 0.39))
    ):
        for i in range(54):
            a = tau * (i + layer * 0.39 + rng.uniform(-0.31, 0.31)) / 54
            length = rng.uniform(0.105, 0.168) * (1 + 0.23 * sin(a))
            if layer == 3:
                length *= 1.36 if abs(cos(a)) > 0.75 else 1.04
            spread = angle + rng.uniform(-0.26, 0.26)
            pos = anchor(a, radius, height)
            yaw = a + pi / 2 + rng.uniform(-0.46, 0.46)
            color = (2 * (i // 9) + rng.randrange(2)) % len(vanes)
            node("Marabou", vanes[color], root, pos, (spread, rng.uniform(-0.34, 0.34), yaw), (length,) * 3)
    plumes = []
    for i in range(24):
        length = rng.uniform(0.096, 0.184)
        plume = node(f"Loose plume {i+1:02}", vanes[i % len(vanes)], loc=(0, 0, -8), scale=(length,) * 3)
        plumes.append(plume)
    return plumes


def build(ctx):
    brass = pbr("Fixtures · aged brass", "CB8133", rough=0.33, metallic=0.74)
    gold = pbr("Fixtures · gilt", "FCD083", rough=0.27, metallic=0.68)
    walnut = make_wood_mat("Fixtures · walnut", "391F19", "8D5031", scale=4)
    black = pbr("Fixtures · rubber", "1A2024", rough=0.54)
    chair, wheels = _chair(brass, gold, walnut, black)
    basket = _basket()
    return dict(
        chair=chair,
        wheels=wheels,
        radius=RADIUS,
        box=_case(brass, gold, walnut, black),
        basket=basket,
        plumes=_boa(basket),
    )
