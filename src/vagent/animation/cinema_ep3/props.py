"""Hero props for the practical slapstick set. Units in metres, +Z up."""

import bpy
from math import pi, sin, cos
from mathutils import Vector as V
from kit import (
    make_obj as node,
    make_box as box,
    make_sphere as ball,
    make_cylinder as cyl,
    make_pbr_mat as pbr,
    make_stylized_coat_mat as felt,
    make_tube_along_points as tube,
    assign_mat,
)


def peel():
    gold = pbr("Banana · lemon", "FFCD19", rough=0.41, sss=0.018)
    pulp = pbr("Banana · pulp", "FFEB87", rough=0.55)
    tip = pbr("Banana · tip", "793318")
    root = node("Banana skin")
    for j, theta in enumerate([0.06, 2.47, 4.24]):
        leaf = node("Banana petal", parent=root, rot=(0, 0, theta))
        line = [
            (0.001, 0, 0.034),
            (0.016, 0, 0.018),
            (0.037, 0, 0.009),
            (0.07, 0, 0.006),
            (0.108, 0.01, 0.009),
            (0.132, 0.022, 0.025),
            (0.136, 0.023, 0.029),
        ]
        rad = [0.021, 0.028, 0.032, 0.028, 0.019, 0.009, 0.003]
        for i, mat in enumerate([gold, pulp]):
            tube(
                "Banana edge",
                mat,
                [(x, y, z + i * 0.004) for x, y, z in line],
                [(0.006 - i * 0.002, a * (1 - i * 0.24)) for a in rad],
                parent=leaf,
                segs=14,
            )
        for k in range(3):
            ball(
                "Freckle",
                tip,
                leaf,
                (0.066 + 0.011 * k, 0.022 - 0.002 * k, 0.009),
                (0.002, 0.0018, 0.002),
                segs=8,
                rings=6,
            )
    tube(
        "Yellow stem",
        gold,
        [(0, 0, 0.022), (0, 0, 0.058), (-0.01, 0, 0.09), (-0.029, 0, 0.113), (-0.044, 0, 0.12)],
        [(0.02, 0.021), (0.022, 0.021), (0.017, 0.016), (0.012, 0.013), (0.011, 0.01)],
        parent=root,
    )
    ball("Stem tip", tip, root, (-0.044, 0, 0.12), (0.007, 0.011, 0.011), (0, 0.47, 0))
    return root


def canvas(brass, iron, linen):
    # Radial spring surface. Hold the rim in place while the centre caves in.
    root = node("Rebound")
    cyl("Reflector pole", iron, root, (0, 0.66, 0.56), 0.025, 0.015, 1.12)
    cyl("Reflector base", iron, root, (0, 0.66, 0.026), 0.24, 0.21, 0.052)
    rim = node("Reflector rim", parent=root, loc=(0, 0, 1.22), rot=(0, 0, -0.34))
    vertices = [(0, 0, 0)]
    faces = []
    n = 48
    for ring in range(12):
        for j in range(n):
            a = 2 * pi * j / n
            r = 0.68 * (ring + 1) / 12
            i = ring * n + j + 1
            k = ring * n + (j + 1) % n + 1
            vertices.append((0, cos(a) * r, sin(a) * r))
            faces.append((0, i, k) if not ring else (i - n, i, k, k - n))
    mesh = bpy.data.meshes.new("Reflector fabric")
    mesh.from_pydata(vertices, [], faces)
    patch = assign_mat(node("Spring muslin", mesh, rim), linen)
    patch.shape_key_add(name="Rest")
    dent = patch.shape_key_add(name="Elastic dent")
    for p in dent.data:
        p.co.x = -0.38 * (1 - (p.co.length / 0.68) ** 2) ** 2
    dent.slider_min = -0.5
    line = [(0, 0.68 * cos(2 * pi * i / n), 0.68 * sin(2 * pi * i / n)) for i in range(n + 1)]
    tube("Gilded rim", brass, line, [(0.022, 0.022)] * len(line), parent=rim)
    return root, dent


def postcard(gold, ivory):
    """Painted relief carnival board. A real opening is left at head height."""
    root = node("Bathing beauty · pivot")
    sky = pbr("Lido · sky", "68CEE4")
    sea = pbr("Lido · surf", "1489AB")
    skin = pbr("Lido · bronze", "DB7D46")
    light = pbr("Lido · highlight", "FBA865")
    red = pbr("Lido · swimsuit", "CE2C29")
    leaf = pbr("Lido · palm", "158A65")
    # Background with a round opening, cut in 2D coordinates at y=0.
    verts = []
    faces = []
    for j in range(96):
        a = j * pi / 48
        x, z = cos(a), sin(a)
        d = min(0.91 / max(0.0001, abs(x)), (0.42 if z > 0 else 0.96) / max(0.0001, abs(z)))
        verts.extend([(0.201 * x, 0, 0.96 + 0.202 * z), (d * x, 0, 0.96 + d * z)])
        k = (2 * j + 2) % 192
        faces.append((2 * j, 2 * j + 1, k + 1, k))
    mesh = bpy.data.meshes.new("Painted board")
    mesh.from_pydata(verts, [], faces)
    ob = assign_mat(node("Summer day", mesh, root), sky)
    ob.modifiers.new("Card", "SOLIDIFY").thickness = 0.014
    for z in [0.024, 1.363]:
        box("Frame", gold, root, (0, -0.013, z), (1.88, 0.042, 0.045), bevel=0.009)
    for s in [-1, 1]:
        box("Frame", gold, root, (0.923 * s, -0.013, 0.694), (0.045, 0.042, 1.37), bevel=0.008)
    for col, z, h, y in [(sea, 0.302, 0.51, -0.015), (ivory, 0.123, 0.19, -0.028)]:
        box("Coastline", col, root, (0, y, z), (1.8, 0.012, h))
    ball("Sun", gold, root, (0.674, -0.03, 1.124), (0.145, 0.013, 0.145))
    for j in range(12):
        a = pi * j / 6
        ball(
            "Sunbeam",
            ivory,
            root,
            (0.674 + 0.186 * cos(a), -0.03, 1.124 + 0.186 * sin(a)),
            (0.026, 0.007, 0.009),
            (0, -a, 0),
        )
    for j in range(6):
        ball("Wave", ivory, root, (-0.75 + j * 0.30, -0.027, 0.55), (0.158, 0.006, 0.015))
    tube(
        "Palm trunk",
        skin,
        [(-0.86, -0.045, 0.136), (-0.805, -0.045, 0.68), (-0.69, -0.045, 1.07)],
        [(0.056, 0.034), (0.032, 0.024), (0.027, 0.023)],
        parent=root,
    )
    for j in range(7):
        a = j * 0.98
        ball(
            "Frond",
            leaf,
            root,
            (-0.69 + 0.10 * cos(a), -0.059, 1.07 + 0.07 * sin(a)),
            (0.144, 0.021, 0.04),
            (0, -a, 0),
        )
    ball("Body", skin, root, (0, -0.054, 0.529), (0.208, 0.038, 0.285))
    for s in [-1, 1]:
        ball("Chest", light, root, (s * 0.115, -0.092, 0.68), (0.154, 0.035, 0.092))
        ball("Deltoid", skin, root, (s * 0.259, -0.081, 0.699), (0.088, 0.034, 0.108))
        ball("Biceps", light, root, (s * 0.351, -0.077, 0.694), (0.141, 0.046, 0.095))
        ball("Arm", skin, root, (s * 0.477, -0.072, 0.774), (0.068, 0.032, 0.142), (0, -0.21 * s, 0))
        ball("Fist", light, root, (s * 0.437, -0.103, 0.903), (0.082, 0.034, 0.068))
        for j in range(3):
            ball("Abs", light, root, (s * 0.068, -0.094, 0.542 - j * 0.079), (0.068, 0.022, 0.039))
        ball("Leg", skin, root, (s * 0.112, -0.069, 0.189), (0.077, 0.032, 0.145), (0, -s * 0.13, 0))
        ball("Shoe", red, root, (s * 0.145, -0.091, 0.09), (0.093, 0.025, 0.033))
    ball("Trunks", red, root, (0, -0.111, 0.291), (0.202, 0.028, 0.084))
    box("Belt", ivory, root, (0, -0.148, 0.337), (0.332, 0.018, 0.036), bevel=0.008)
    return root


def build(ctx):
    brass = pbr("Action brass", "DA9846", rough=0.27, metallic=0.77)
    iron = pbr("Action enamel", "254452", rough=0.29, metallic=0.4)
    ivory = pbr("Muslin", "FFEAC9", rough=0.77)
    red = felt("Carmine velvet", "A20C21")
    rug = node("Flying carpet")
    box("Runner", red, rug, (0, 0, 0.008), (1.54, 0.72, 0.016), bevel=0.007)
    for s in [-1, 1]:
        for inset in [0.028, 0.057]:
            box("Piping", brass, rug, (0, s * (0.36 - inset), 0.016), (1.486, 0.012, 0.002))
            box("Piping", brass, rug, (s * (0.77 - inset), 0, 0.016), (0.012, 0.652, 0.002))
        for j in range(19):
            box("Fringe", ivory, rug, (0.794 * s, (j - 9) * 0.035, 0.006), (0.055, 0.012, 0.01), bevel=0.003)
        for j in range(8):
            box(
                "Diamond",
                ivory,
                rug,
                ((j - 3.5) * 0.17, s * 0.254, 0.016),
                (0.028, 0.028, 0.002),
                (0, 0, 0.785),
            )
    bar = node("Limbo")
    cyl("Crossbar", brass, bar, (0, 0.06, 0.641), 0.022, 0.022, 1.16, rot=(pi / 2, 0, 0))
    for y in [-0.498, 0.618]:
        cyl("Stand", iron, bar, (0, y, 0.346), 0.018, 0.014, 0.688)
        cyl("Stand", iron, bar, (0, y, 0.02), 0.134, 0.11, 0.039)
        ball("End stop", brass, bar, (0, y, 0.641), (0.041, 0.041, 0.042))
    reflect, dent = canvas(brass, iron, ivory)
    card = postcard(brass, ivory)
    lamp = node("Spare shade")
    cyl("Lamp hood", iron, lamp, (0, 0, 0.061), 0.162, 0.077, 0.122, rot=(0, 0, 0), cap=False)
    cyl("Lamp cap", brass, lamp, (0, 0, 0.135), 0.078, 0.065, 0.028)
    stool = ctx["studio"]["stool"]
    stool.parent = None
    stool.scale = (1.64, 1.64, 1.16)
    for obj in [stool, *stool.children_recursive]:
        obj.hide_render = obj.hide_viewport = False
    camera = ctx["tripod"]
    camera.parent = None
    for ob in camera.children:
        if ob.name.startswith("Tripod_"):
            ob.hide_render = ob.hide_viewport = False
        if ob.name.startswith("Cam_"):
            ob.location.z += 0.34
    camera.scale = (1.27,) * 3
    ctx["set"] = dict(
        bar=bar,
        carpet=rug,
        foil=reflect,
        dent=dent,
        card=card,
        lamp=lamp,
        stool=stool,
        camera=camera,
        skin=peel(),
        button_z=ctx["button"].location.z,
        seat=ctx["studio"]["stool_top_z"] * 1.16,
    )
