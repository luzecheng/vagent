"""Curly's portrait salon. Meter scale, Z up, floor contact at z=0.

Build after players.setup(). One Cycles studio with a clear runway between the
front of the set and y=1.45. No camera, shot timing or external images.
"""

from math import cos, sin, pi, tau
from random import Random
from pathlib import Path

import bpy
from mathutils import Vector
from kit import make_obj, make_pbr_mat, rgb
from cinema_v3.lane import _Set, _foliage, _planter

BAYS = (-4.39, -1.74, 1.52, 4.21)


def _materials():
    result = {}

    def paint(name, color, rough=0.48, metal=0.0, glow=0.0):
        mat = make_pbr_mat(
            "Salon · " + name,
            color,
            rough=rough,
            metallic=metal,
            emit_hex=color if glow else None,
            emit_strength=glow,
        )
        if glow:
            # Lit backgrounds should not enter the Cycles direct light sampler.
            mat.cycles.emission_sampling = "NONE"
        result[name] = mat
        return mat

    paint("plaster", "326161")
    paint("panel", "17373C", 0.32)
    paint("bead", "2D5151", 0.39)
    paint("jamb", "223E3C", 0.27)
    paint("rim", "F1C276", 0.27, 0.74, 0.067)
    paint("brass", "BD762F", 0.34, 0.68)
    paint("ink", "2C1B18")
    paint("wood", "744126", 0.29)
    paint("gilt", "F6D69D", 0.42, 0.06)
    paint("vellum", "D2A273", 0.51)
    paint("walnut", "38231C", 0.31)
    paint("twill", "762F27", 0.87)
    paint("black", "20252B", 0.37, 0.64)
    paint("opal", "FFAB48", 0.35, 0.0, 6.1)
    paint("shade", "FFAD50", 0.51, 0.0, 1.4)
    paint("wick", "FFDC97", 0.32, 0.0, 10.5)
    paint("pot", "AD5E39")
    paint("slate", "382723")
    paint("blond", "F3A953")
    paint("fern", "54843C")
    paint("bud", "B7AC41")
    paint("leaf", "2C5B37")
    paint("milk", "FFD6A3", glow=0.2)
    paint("rose", "FF6741", glow=0.27)

    for i, (lo, hi) in enumerate(
        (
            ("80482E", "BE8351"),
            ("7B442C", "CB8F58"),
            ("71422B", "BA794A"),
            ("844734", "CF9160"),
            ("78422E", "AB7144"),
        )
    ):
        mat = paint("oak" + str(i), hi, 0.257 + i * 0.012)
        nt = mat.node_tree
        parts = nt.nodes
        surf = parts["Principled BSDF"]
        surf.inputs["Coat Weight"].default_value = 0.26
        surf.inputs["Coat Roughness"].default_value = 0.19
        coords = parts.new("ShaderNodeTexCoord")
        scale = parts.new("ShaderNodeVectorMath")
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = (4.75, 89.0, 20.0)
        noise = parts.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 1.0
        noise.inputs["Detail"].default_value = 3.5
        noise.inputs["Distortion"].default_value = 0.23
        ramp = parts.new("ShaderNodeValToRGB")
        a, b = ramp.color_ramp.elements
        a.position, a.color = 0.31, tuple(0.56 * c for c in rgb(lo)[:3]) + (1.0,)
        b.position, b.color = 0.71, tuple(0.819 * c for c in rgb(hi)[:3]) + (1.0,)
        bump = parts.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = 0.00037
        bump.inputs["Strength"].default_value = 0.21
        for j, node in enumerate((coords, scale, noise, ramp, bump)):
            node.location = (-1130 + 190 * j, 100 if node != bump else -190)
        nt.links.new(coords.outputs["Object"], scale.inputs[0])
        nt.links.new(scale.outputs["Vector"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(ramp.outputs["Color"], surf.inputs["Base Color"])
        nt.links.new(bump.outputs["Normal"], surf.inputs["Normal"])
    return result


def _oak(g, rng):
    # Slightly rounded edges pick up the light at floor-level camera angles.
    g.block("ink", 0, -2.4, -0.028, 12.0, 10.0, 0.03)
    for row in range(64):
        y = 2.4 - row * 0.15
        u = -5.9 - rng.uniform(0, 1.12)
        while u < 5.67:
            v = u + rng.uniform(0.81, 1.45)
            points = [
                (x, y + dy, z)
                for m, z in ((0.0008, -0.014), (0.0008, -0.0013), (0.002, 0.0))
                for x, dy in (
                    (u + m, -0.075 + m),
                    (v - m, -0.075 + m),
                    (v - m, 0.075 - m),
                    (u + m, 0.075 - m),
                )
            ]
            faces = [(8, 9, 10, 11)]
            for k in (0, 4):
                for i in range(4):
                    j = (i + 1) % 4
                    faces.append((k + i, k + j, k + j + 4, k + i + 4))
            g.shape("oak" + str(rng.randrange(5)), points, faces)
            u = v
    g.commit("Salon · Satin oak")


def _window(g, x):
    # The open panes are cut through the wall. Real mullions cast shadows.
    w = 0.858
    for d in (-1, 1):
        q = x + d * w
        g.block("jamb", q, 2.385, 1.58, 0.084, 0.19, 2.18)
        g.block("bead", q + 0.052 * d, 2.291, 1.58, 0.046, 0.033, 2.21)
        g.block("rim", q - 0.031 * d, 2.281, 1.58, 0.01, 0.012, 2.19)
        for z, r in ((0.625, 0.128), (0.68, 0.105), (2.52, 0.104), (2.59, 0.148)):
            g.block("bead", q, 2.314, z, r, 0.162, 0.051)
        # A gathered velvet curtain, attached to its rod and drawn to one side.
        pts = []
        faces = []
        for j in range(25):
            u = j / 24
            span = 0.094 + 0.30 * abs(u - 0.305) ** 1.31
            for i in range(29):
                t = i / 28
                r = sin(8 * pi * t + u * 0.53)
                pts.append(
                    (
                        x + d * (w + 0.051 - (t - 0.12) * span),
                        2.168 + 0.19 * span * r - 0.018 * cos(u * 6.0),
                        0.155 + u * 2.74 + 0.031 * r * (1 - u) ** 10,
                    )
                )
                if j and i:
                    k = j * 29 + i
                    faces.append((k - 30, k - 29, k, k - 1))
        g.shape("twill", pts, faces)
        g.rod("brass", (q, 2.17, 0.947), (q, 2.17, 0.991), 0.083, 0.069, 20)
        g.rod("rim", (q, 2.17, 0.956), (q, 2.17, 0.967), 0.084, 0.08, 20)
        g.rod("rim", (q, 2.099, 0.951), (q + d * 0.028, 2.101, 0.812), 0.007)
        g.rod("rim", (q + d * 0.028, 2.101, 0.816), (q + d * 0.028, 2.101, 0.751), 0.012, 0.026, 10)
    for i in (-1, 0, 1):
        g.block("jamb", x + i * w * 0.5, 2.39, 1.603, 0.037 if i == 0 else 0.023, 0.081, 1.995)
    for z in (1.292, 1.931, 2.56):
        g.block("jamb", x, 2.38, z, 2 * w, 0.099, 0.027 if z < 2.5 else 0.071)
    for mat, z, t, d in (
        ("wood", 0.578, 0.096, 0.262),
        ("rim", 0.612, 0.012, 0.27),
        ("panel", 2.608, 0.062, 0.227),
        ("rim", 2.635, 0.013, 0.22),
    ):
        g.block(mat, x, 2.357, z, 2 * w + 0.19, d, t)
    for a in range(-2, 2):
        mid = x + (a + 0.5) * w * 0.5
        g.arch("jamb", mid, 2.361, 2.36, 0.196, 0.018)
        g.rod("jamb", (mid, 2.377, 1.938), (mid, 2.377, 2.55), 0.008)
        g.ball("brass", (mid, 2.35, 2.17), 0.032)
    g.rod("brass", (x - 1.0, 2.14, 2.89), (x + 1.0, 2.14, 2.89), 0.016, n=12)
    for d in (-1, 1):
        g.ball("rim", (x + d, 2.14, 2.89), 0.035, 10, 6)


def _walls(g):
    g.block("panel", 0, 2.42, 0.284, 11.4, 0.20, 0.58)
    g.block("plaster", 0, 2.46, 3.55, 11.4, 0.17, 1.94)
    for x in (-5.655, 5.655):
        g.block("plaster", x * 1.65, 1.54, 2.126, 7.36, 0.145, 4.27)
        g.block("panel", x, 1.962, 0.30, 0.12, 1.02, 0.607)
        g.block("plaster", x, 1.962, 2.5, 0.12, 1.02, 3.8)
    for z, m, d, t in (
        (0.056, "walnut", 0.168, 0.108),
        (0.111, "wood", 0.161, 0.021),
        (0.131, "rim", 0.156, 0.007),
        (0.53, "wood", 0.125, 0.032),
        (0.562, "rim", 0.136, 0.013),
        (0.593, "walnut", 0.153, 0.031),
        (3.652, "bead", 0.168, 0.065),
        (3.724, "rim", 0.188, 0.017),
    ):
        g.block(m, 0, 2.311, z, 11.36, d, t)
    g.block("bead", 0, 2.335, 2.589, 11.36, 0.092, 0.078)
    g.block("brass", 0, 2.297, 2.558, 11.36, 0.045, 0.012)
    for i in range(28):
        px = (i - 13.5) * 0.4
        g.block("bead", px, 2.301, 0.31, 0.343, 0.05, 0.318)
        g.block("panel", px, 2.282, 0.31, 0.313, 0.036, 0.281)
        g.block("bead", px, 2.268, 0.31, 0.258, 0.023, 0.223)
        g.block("panel", px, 2.26, 0.31, 0.236, 0.020, 0.207)
    left = -5.67
    for x in BAYS:
        edge = x - 0.85
        g.block("plaster", 0.5 * (edge + left), 2.46, 1.58, edge - left, 0.17, 2.022)
        _window(g, x)
        left = x + 0.85
    g.block("plaster", 0.5 * (5.67 + left), 2.46, 1.58, 5.67 - left, 0.17, 2.022)
    g.commit("Salon · Panelled walls and velvet drapes")


def _garden(g, rng):
    # Autumn canopy beyond the windows. Trees remain far enough from the
    # acting marks to allow the key to reach the stage underneath the crowns.
    for x in (-10.2, -7.62, -5.28, -2.77, 0.02, 2.79, 5.13, 7.77, 10.2):
        y = rng.uniform(4.15, 5.9)
        pos = Vector((x, y, rng.uniform(1.02, 1.63)))
        g.rod("walnut", (x - 0.071, y, -0.15), pos, 0.089, 0.062)
        for i in range(7):
            angle = tau * i / 7
            p = pos + Vector(
                (cos(angle) * rng.uniform(0.5, 1.08), sin(angle) * 0.28, rng.uniform(0.22, 0.88))
            )
            g.rod("walnut", pos, p, 0.04, 0.009)
            _foliage(g, rng, p, 0.42, 0.3, 0.358, 72, 0.171)
    for i in range(23):
        x = -18.15 + i * 1.65
        h = rng.uniform(1.16, 2.21)
        g.block("vellum", x, 10.0, (h - 3) / 2, 1.63, 0.6, h + 3)
        g.block("wood", x, 9.7, h - 0.017, 1.67, 0.12, 0.09)
        g.block("gilt", x, 9.647, h - 0.076, 1.67, 0.14, 0.028)
        g.block("gilt", x, 9.646, h - 0.881, 1.67, 0.18, 0.057)
        g.block("wood", x - 0.51, 9.808, h + 0.104, 0.148, 0.213, 0.289)
        g.block("gilt", x - 0.51, 9.803, h + 0.243, 0.191, 0.224, 0.044)
        for d in (-1, 1):
            for row in range(2):
                u = x + d * 0.361
                z = h - 0.47 - 0.811 * row
                g.block("plaster", u, 9.673, z, 0.385, 0.12, 0.57)
                g.block("gilt", u, 9.57, z - 0.265, 0.47, 0.093, 0.057)
                g.block("gilt", u, 9.57, z, 0.025, 0.095, 0.571)
                g.block("gilt", u, 9.57, z + 0.094, 0.387, 0.093, 0.02)
                g.block("wood", u, 9.57, z + 0.284, 0.471, 0.15, 0.049)
                g.block("wood", u + 0.256, 9.58, z + 0.018, 0.091, 0.062, 0.47)
                g.block("wood", u - 0.256, 9.58, z + 0.018, 0.091, 0.062, 0.47)
    g.commit("Salon · Avenue")
    avenue = g.collection.objects["Salon · Avenue"]
    for k, col, strength in (
        ("leaf", "B98B58", 0.6),
        ("fern", "EF952B", 0.95),
        ("bud", "FFDE62", 1.43),
        ("walnut", "A2613C", 0.33),
        ("vellum", "DBB592", 0.76),
        ("wood", "B36C40", 0.51),
        ("gilt", "FFE9B6", 0.83),
        ("plaster", "748992", 0.64),
    ):
        coat = make_pbr_mat("Salon · Autumn " + k, col, rough=0.7, emit_hex=col, emit_strength=strength)
        coat.cycles.emission_sampling = "NONE"
        ix = avenue.data.materials.find(g.materials[k].name)
        if ix >= 0:
            avenue.data.materials[ix] = coat


def _album(g, archive, x, z, w, h, subject):
    """Pack a small in-world print. An empty archive gets a silhouette."""
    path = (
        archive
        / {"pair": "portrait.jpg", "pip": "build/thumbs/anchor.jpg", "curly": "build/thumbs/idea.jpg"}[
            subject
        ]
    )
    if not path.is_file():
        return False
    image = bpy.data.images.load(str(path))
    image.pack()
    image.filepath = "//album/" + subject + ".jpg"
    mat = make_pbr_mat("Salon · Print " + subject, "FFF0CE", rough=0.42)
    nt = mat.node_tree
    photo = nt.nodes.new("ShaderNodeTexImage")
    photo.image = image
    photo.location = (-490, 240)
    sepia = nt.nodes.new("ShaderNodeHueSaturation")
    sepia.inputs["Saturation"].default_value = 0.56
    sepia.location = (-236, 240)
    nt.links.new(photo.outputs["Color"], sepia.inputs["Color"])
    nt.links.new(sepia.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    mesh = bpy.data.meshes.new("Salon · Print " + subject)
    w *= 0.404
    h *= 0.39
    aspect = image.size[0] / image.size[1]
    hu = min(0.5, 0.5 * w / (h * aspect))
    hv = min(0.5, 0.5 * h * aspect / w)
    coords = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    mesh.from_pydata([(x + i * w, 2.228, z + j * h) for i, j in coords], [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new(name="Print")
    for index, (i, j) in enumerate(coords):
        uv.uv[index].vector = (0.5 + i * hu, 0.5 + j * hv)
    mesh.materials.append(mat)
    g.collection.objects.link(bpy.data.objects.new(mesh.name, mesh))
    return True


def _print(g, archive, x, z, w, h, subject):
    """Framed albumen prints in the silhouette style of a portrait salon."""
    for i, (rim, m) in enumerate(
        (
            (0.0, "walnut"),
            (0.017, "brass"),
            (0.033, "rim"),
            (0.052, "walnut"),
            (0.064, "gilt"),
            (0.097, "vellum"),
        )
    ):
        g.block(m, x, 2.316 - i * 0.012, z, w * (1 - 2 * rim), 0.049, h - 2 * rim * w)
    if _album(g, archive, x, z, w, h, subject):
        return

    def disc(a, b, r, layer=0, m="ink"):
        y = 2.22 - layer * 0.002
        g.rod(m, (x + w * a, y, z + w * b), (x + w * a, y - 0.004, z + w * b), w * r, n=28)

    if subject == "pip":
        disc(0.01, 0.006, 0.207)
        disc(0.149, -0.035, 0.094)
        disc(-0.043, 0.206, 0.056)
        disc(0.007, 0.252, 0.052)
        disc(0.033, 0.239, 0.038, 3, "vellum")
        disc(0.06, 0.044, 0.02, 3, "gilt")
        disc(-0.112, -0.167, 0.105)
    elif subject == "curly":
        disc(0.086, 0.027, 0.181)
        disc(0.205, 0.001, 0.081)
        for a in (-0.033, 0.132):
            disc(a, 0.183, 0.058)
        disc(-0.181, -0.015, 0.12)
        disc(-0.181, -0.015, 0.068, 3, "vellum")
        disc(-0.203, -0.025, 0.041, 6)
        disc(0.037, -0.161, 0.106)
        disc(0.148, 0.069, 0.016, 3, "gilt")
    else:
        disc(0.102, 0.174, 0.118)
        disc(0.185, 0.132, 0.071)
        for a in (0.047, 0.133):
            disc(a, 0.326, 0.019)
            g.block("ink", x + a * w, 2.217, z + 0.28 * w, 0.02 * w, 0.004, 0.086 * w)
        disc(-0.013, 0.222, 0.054)
        disc(0.153, 0.192, 0.014, 3, "gilt")
        g.rod(
            "ink",
            (x - 0.125 * w, 2.225, z - 0.287 * w),
            (x + 0.068 * w, 2.225, z + 0.18 * w),
            0.107 * w,
            0.05 * w,
        )
        disc(-0.104, -0.271, 0.111)
        disc(0.135, -0.257, 0.065)
        disc(0.135, -0.257, 0.037, 3, "vellum")
        disc(0.15, -0.264, 0.025, 5)
        disc(0.212, -0.286, 0.051)


def _cabinet(g, x):
    y = 1.986
    g.block("walnut", x, y, 0.268, 0.873, 0.414, 0.392)
    for d in (-1, 1):
        for c in (-1, 1):
            g.rod(
                "wood", (x + d * 0.36, y + c * 0.15, 0), (x + d * 0.36, y + c * 0.15, 0.089), 0.027, 0.043, 12
            )
        for j in range(3):
            z = 0.154 + 0.113 * j
            px = x + d * 0.201
            g.block("wood", px, y - 0.213, z, 0.392, 0.031, 0.107)
            g.block("walnut", px, y - 0.229, z, 0.356, 0.012, 0.085)
            g.block("brass", px, y - 0.241, z, 0.067, 0.013, 0.019)
            g.ball("rim", (px, y - 0.253, z), 0.014)
    g.block("brass", x, y, 0.456, 0.89, 0.431, 0.019)
    g.block("wood", x, y, 0.482, 0.92, 0.44, 0.039)
    for i in range(3):
        zz = 0.545 + 0.082 * i
        u = x - 0.185 + 0.012 * i
        g.block(("panel", "twill", "vellum")[i], u, y, zz, 0.306, 0.209, 0.081)
        g.block("brass", u, y - 0.106, zz, 0.061, 0.012, 0.026)
        g.block("gilt", u, y - 0.113, zz, 0.045, 0.005, 0.016)
        g.block("walnut", u, y, zz + 0.036, 0.315, 0.219, 0.011)


def _lamp(g, x, y, h):
    # A tripod with a black flared steel reflector and a warm diffusion disc.
    for i in range(3):
        a = tau * i / 3
        dx, dy = 0.268 * cos(a), 0.268 * sin(a)
        g.rod("wood", (x + dx, y + dy, 0.014), (x, y, h * 0.546), 0.018, 0.029)
        g.rod("brass", (x + dx, y + dy, 0), (x + 0.92 * dx, y + 0.92 * dy, 0.066), 0.021, 0.023)
    g.rod("brass", (x, y, h * 0.479), (x, y, h), 0.014)
    for z in (0.54, 0.75, 0.939):
        g.rod("black", (x, y, h * z), (x, y, h * z + 0.03), 0.032)
    center = Vector((x, y, h + 0.041))
    direction = Vector((0.63 if x < 0 else -0.63, -1.0, -0.29)).normalized()
    for m, a, b, r, R in (
        ("black", -0.115, 0.043, 0.067, 0.096),
        ("brass", -0.061, -0.044, 0.086, 0.087),
        ("black", 0.04, 0.157, 0.095, 0.163),
        ("rim", 0.157, 0.167, 0.163, 0.163),
        ("opal", 0.167, 0.172, 0.143, 0.143),
        ("wick", 0.172, 0.173, 0.086, 0.086),
    ):
        g.rod(m, center + direction * a, center + direction * b, r, R, n=32)


def _dress(g, rng, archive):
    _print(g, archive, -0.13, 1.55, 0.783, 0.567 if (archive / "portrait.jpg").is_file() else 0.899, "pair")
    _print(g, archive, -3.051, 1.24, 0.51, 0.398, "pip")
    _print(g, archive, 2.872, 1.58, 0.516, 0.409, "curly")
    for px in (-0.678, 0.45, -3.058, 2.87):
        z = 1.429 if -0.8 < px < 0.8 else (1.76 if px < 0 else 0.986)
        y = 2.16
        g.block("walnut", px, 2.316, z - 0.071, 0.087, 0.081, 0.255)
        g.rod("brass", (px, 2.315, z - 0.124), (px, y, z - 0.124), 0.017)
        g.rod("brass", (px, y, z - 0.124), (px, y, z - 0.048), 0.017, 0.068)
        g.ball("opal", (px, y, z), 0.061, 12, 7)
        g.rod("shade", (px, y, z - 0.034), (px, y, z + 0.043), 0.136, 0.059, 18)
        g.rod("brass", (px, y, z - 0.036), (px, y, z - 0.029), 0.138, 0.134, 18)
        g.ball("wick", (px, y, z + 0.044), 0.021)
        _light(
            "Sconce", "POINT", (px, 2.14, z - 0.115), (px, 2.32, z - 0.23), (1.0, 0.437, 0.099), 2.75, 0.088
        )
    _cabinet(g, -2.87)
    _cabinet(g, 3.69)
    for px, py, scale in ((-2.21, 2.03, 0.82), (-4.94, 1.98, 1.275), (1.22, 1.981, 0.76), (4.68, 2.0, 1.19)):
        _planter(g, rng, px, py, scale)
    _lamp(g, -3.946, 1.862, 1.023)
    _lamp(g, 2.472, 1.853, 1.193)
    g.commit("Salon · Portraits, tripods and print chests")


def _light(name, kind, xyz, aim, color, power, size):
    lamp = bpy.data.lights.new("Salon · " + name, kind)
    lamp.color = color
    lamp.energy = power
    if kind == "SUN":
        lamp.angle = size
    elif kind == "POINT":
        lamp.shadow_soft_size = size
    else:
        lamp.shape = "DISK"
        lamp.size = size
    ob = make_obj("Salon · " + name, lamp, loc=xyz)
    ob.rotation_euler = (Vector(aim) - Vector(xyz)).to_track_quat("-Z", "Y").to_euler()
    if xyz[1] > 0 and kind != "SUN":
        ob.visible_glossy = False


def _light_rig(light):
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new("Salon · Skylight")
    sc.world.use_nodes = True
    nt = sc.world.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeMixRGB")
    path = nt.nodes.new("ShaderNodeLightPath")
    sky.inputs[1].default_value = (0.59, 0.77, 1.0, 1.0)
    sky.inputs[2].default_value = (1.88, 3.11, 4.32, 1.0)
    nt.links.new(path.outputs["Is Camera Ray"], sky.inputs[0])
    nt.links.new(sky.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = light["sky"]
    _light(
        "Afternoon", "SUN", (-1.468, 2.4, 1.542), (0, 0, 0), (1.0, 0.673, 0.392), light["sun"] * 1.51, 0.029
    )
    for i, x in enumerate((-3.5, 0.0, 3.5)):
        _light(
            "Velvet bounce " + str(i),
            "AREA",
            (x + 0.71, -2.25, 2.035),
            (x, 0.03, 0.312),
            (1.0, 0.936, 0.86),
            light["fill"] * 1.78,
            1.93,
        )
        _light(
            "Honey rim " + str(i),
            "AREA",
            (x - 0.79, 1.5, 1.55),
            (x, 0.0, 0.318),
            (1.0, 0.568, 0.257),
            light["fill"] * 2.65,
            0.856,
        )


def build(ctx, board):
    rng = Random(board["seed"])
    group = bpy.data.collections.new("Cinema · Curly’s portrait salon")
    bpy.context.scene.collection.children.link(group)
    g = _Set(group, _materials())
    _oak(g, rng)
    _walls(g)
    _garden(g, rng)
    previous = Path(__file__).resolve().parents[4] / "output/Animation-Studio/Curly-Cinema-E02"
    _dress(g, rng, Path(board.get("album", previous)))
    _light_rig(board["light"])
