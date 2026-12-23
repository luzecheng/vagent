"""Linked Sitka spruce stands, rim-lit understory, bark and atmospheric perspective."""

from kit import *
from valley import Batch
from random import Random

pr = Random(496)
R = pr.uniform


def grain(m, a, b, scale=9, depth=0.028, stretch=(1, 1, 1)):
    tree = m.node_tree
    new = tree.nodes.new
    link = tree.links.new
    p = tree.nodes.get("Principled BSDF")
    uv = new("ShaderNodeTexCoord")
    xyz = new("ShaderNodeVectorMath")
    xyz.operation = "MULTIPLY"
    xyz.inputs[1].default_value = stretch
    link(uv.outputs["Object"], xyz.inputs[0])
    noise = new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 4
    noise.inputs["Roughness"].default_value = 0.66
    link(xyz.outputs[0], noise.inputs["Vector"])
    ramp = new("ShaderNodeValToRGB")
    for e, c, t in zip(ramp.color_ramp.elements, [a, b], [0.25, 0.74]):
        e.position = t
        e.color = rgb(c)
    link(noise.outputs[0], ramp.inputs[0])
    link(ramp.outputs[0], p.inputs["Base Color"])
    bump = new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.53
    bump.inputs["Distance"].default_value = depth
    link(noise.outputs[0], bump.inputs["Height"])
    link(bump.outputs[0], p.inputs["Normal"])
    return m


def fir(order):
    # Separate scales for the cambium, drooping primary limbs, twiglets and needle fans.
    b = Batch()
    b.tube((0, 0, -0.15), (0, 0, 1.012), 0.024, 0.002, 0, 11)
    levels = [15, 13, 12, 10][order]
    fans = [17, 14, 10, 8][order]
    for j in range(levels):
        for ii in range(6):
            h = (j + R(0.02, 0.97)) / levels
            a = ii * TAU / 6 + j * 1.28 + R(-0.2, 0.2)
            length = 0.227 * (1 - 0.92 * h**1.93) * R(0.69, 1.16)
            z = 0.145 + h * 0.868
            unit = V((cos(a), sin(a), 0))
            perp = V((-sin(a), cos(a), 0))

            def pt(u):
                return unit * (length * u) + V(
                    (0, 0, z + length * ((h * 0.53 - 0.45) * u + 0.22 * u**3))
                )

            if order <= 1:
                b.tube(pt(0), pt(0.71), 0.0043, 0.0015, 0, 4)
                b.tube(pt(0.71), pt(1), 0.0015, 0.00035, 0, 3)
            else:
                b.tube(pt(0), pt(1), 0.004, 0.0002, 0, 3)
            for l in range(fans):
                v = (l + R(0.04, 0.87)) / fans
                dir = -1 if l % 2 else 1
                root = pt(v)
                extent = (0.215 + 0.157 * (1 - v)) * length * R(0.61, 1.23)
                d = (
                    perp * (dir * (1.09 - 0.73 * v))
                    + unit * (0.36 + 0.38 * v)
                    + V((0, 0, R(-0.78, 0.06) + 0.32 * h))
                ) * extent
                tip = root + d
                col = 1 + int(R(0, 1) + 0.42 * h > 0.63) + int(R(0, 1) + 0.34 * h > 0.88)
                # folded sprays with saw-toothed edges, fanning out of each lateral stem
                norm = V((-d.y, d.x, 0)).normalized()
                up = V((0, 0, 1))
                levels2 = [5, 4, 3, 2][order]
                span = extent * [0.33, 0.38, 0.49, 0.7][order]
                off = len(b.v)
                for q in range(levels2 + 1):
                    s = q / levels2
                    c = root + d * s + up * (extent * (0.41 * s * s - 0.2 * s))
                    w = span * (1 - s**1.6)
                    b.v.extend(
                        (
                            c + up * w * 0.39,
                            c + norm * w - d * 0.21 * (1 - s),
                            c - norm * w - d * 0.14 * (1 - s),
                        )
                    )
                    k = off + 3 * q
                    if q:
                        b.f.extend([(k - 3, k - 2, k + 1, k), (k - 3, k, k + 2, k - 1)])
                        b.colors.extend([col, 1 + (col > 1)])
                    if q and order < 2:
                        for sign in [-1, 1]:
                            stem = c + norm * w * 0.24 * sign
                            end = c + norm * (w + span * 0.35) * sign + d * 0.2 + up * R(-0.005, 0.008)
                            r = len(b.v)
                            b.v.extend((stem, end, stem - d * 0.19))
                            b.f.append((r, r + 1, r + 2))
                            b.colors.append(3 + int(q == levels2))
    palette = [
        ["49362b", "10292b", "124136", "356441", "719048"],
        ["654b3b", "1b3937", "254638", "366747", "8a9a61"],
        ["465058", "1c3641", "294b51", "396156", "628077"],
        ["545565", "355166", "416277", "5a7986", "8c9d9f"],
    ][order]
    mets = [
        mat(c, 0.82, [0.064, 0.11, 0.38, 0.68][order], "Needle %d.%d" % (order, i))
        for i, c in enumerate(palette)
    ]
    if order < 2:
        grain(mets[0], "211e20", "997358", 119, 0.004, (2, 2, 0.24))
    return b.finish("Fir nursery", mets)


def ferns(parent):
    b = Batch()
    for j in range(217):
        x = R(-12, 12)
        y = R(-2.9, 2.0)
        if abs(y) < 0.83:
            continue
        height = R(0.12, 0.54)
        for f in range(7):
            a = j + f * 2.399
            v = V((cos(a), sin(a), 0))
            n = V((-sin(a), cos(a), 0))
            h = height * R(0.54, 1.3)
            p = V((x, y, -0.062))

            def stem(t):
                return p + h * (v * t * 0.94 + V((0, 0, 1.94 * t - 1.32 * t * t)))

            for k in range(9):
                t = 0.16 + k * 0.094
                base = stem(t)
                off = len(b.v)
                b.v.extend(
                    (
                        base - n * 0.004,
                        base + n * 0.004,
                        stem(t + 0.097) + n * 0.003,
                        stem(t + 0.097) - n * 0.003,
                    )
                )
                b.f.append(tuple(range(off, off + 4)))
                b.colors.append(0)
                for sign in (-1, 1):
                    tip = stem(t + 0.159) + n * (sign * h * (1.04 - t) ** 0.69 * 0.282)
                    center = base.lerp(tip, 0.5) + V((0, 0, 0.029))
                    k0 = len(b.v)
                    b.v.extend([base, center - h * v * 0.052, tip, center + h * v * 0.068])
                    b.f.append(tuple(range(k0, k0 + 4)))
                    b.colors.append(1 + (f + j) % 3)
    return b.finish("Sword fern", ["767e35", "326237", "69983c", "4d8537"], parent)


def forest(g):
    trees = [
        m for m in D.objects if m.name.startswith("Pine") and "Ridge" not in m.name and m.type == "MESH"
    ]
    prototypes = [fir(i) for i in range(4)]
    for m in prototypes:
        m.hide_render = True
        m.hide_viewport = True
    dynamic = []
    for m in trees:
        x, y, z = m.location
        order = 0 if y < 6 else 1 if y < 12 else 2 if y < 25 else 3
        m.data = prototypes[order].data
        m.scale.x *= R(0.82, 1.13)
        m.scale.y *= R(0.84, 1.11)
        m.scale.z *= R(0.91, 1.28)
        if order < 2:
            dynamic.append((m, m.rotation_euler.y, R(0, 6.28)))
    for m in list(D.objects):
        if m.name.startswith("Pine Crown Ridge"):
            m.hide_render = True
    # banks of alder and spruce saplings under the taller stands
    for j in range(45):
        x = R(3.3, 13) * (-1) ** j
        y = R(2.64, 10.32)
        m = obj("Sapling", prototypes[1].data, None, (x, y, -0.81))
        m.rotation_euler = (R(-0.12, 0.12), R(-0.2, 0.2), R(-3, 3))
        h = R(1.8, 5.4)
        m.scale = (h, h, h)
        dynamic.append((m, m.rotation_euler.y, j * 0.875))
    fern = ferns(g["bank"])
    for name, dark, light, freq, amt in [
        ("Schist", "252e35", "928779", 5, 0.052),
        ("Moss", "353823", "9cb252", 16, 0.04),
        ("191923", "0c0c14", "393343", 31, 0.011),
    ]:
        if D.materials.get(name):
            grain(D.materials[name], dark, light, freq, amt, (18, 3, 2) if name == "Moss" else (1, 1, 1))
    for name in ["663922", "543222", "4b2f22", "342319", "6b3c1f", "473230", "513328"]:
        if D.materials.get(name):
            grain(D.materials[name], "211816", "86512c", 6, 0.056, (3.4, 3.4, 0.42))
    # pollen lit by low light, distributed throughout the actual focus volume
    specs = []
    glow = mat("ffc45e", 0.55, 4, "Sun motes")
    for j in range(111):
        m = ball(None, glow, (0, 0, 0), R(0.002, 0.009), "Pollen", 8)
        m.visible_shadow = False
        specs.append((m, R(-4, 4), R(-2.2, 4), R(0.08, 3.8), j * 0.43))
    sun = obj("Sun through the canopy", D.lights.new("Late light", "SUN"))
    sun.data.angle = 0.095
    sun.rotation_euler = V((-0.64, -1, -0.58)).to_track_quat("-Z", "Y").to_euler()

    def update(t, s):
        dark = s["world"] in ["storm", "flood", "overcast"]
        dusk = s["world"] == "dusk"
        sun.data.energy = 0.62 if dark else 0.81 if dusk else 2.15
        sun.data.color = rgb("b3d2fa" if dark else "ffbf86")[:3]
        for m, rest, a in dynamic:
            m.rotation_euler.y = rest + (0.018 if dark else 0.006) * sin(t * 1.93 + a)
        for m, x, y, z, w in specs:
            m.location = (
                x + 0.32 * sin(t * 0.83 + w),
                y + 0.24 * cos(w + t),
                z + 0.38 * cos(t * 0.8 + w) if not dark else -56,
            )
        fern.rotation_euler.y = 0.006 * sin(t * 2.8)

    return update


def close_grass(parent):
    # A ragged meadow edge across the near foreground, away from the foot path.
    q = Batch()
    for i in range(2930):
        x = R(-10, 10)
        y = R(-3.5, -1.51)
        if R(0, 1) < 0.31 + 0.26 * sin(x * 2.47 + y * 4.32):
            continue
        ht = R(0.15, 0.52)
        z = -0.109 - 0.011 * (x / 4) ** 2
        for j in range(6):
            a = 2.4 * j + i
            h = ht * R(0.54, 1)
            dx = 0.56 * h * cos(a)
            dy = 0.52 * h * sin(a)
            w = R(0.007, 0.019)
            xw = w * sin(a)
            yw = -w * cos(a)
            k = len(q.v)
            q.v.extend(
                [
                    (x - xw, y - yw, z),
                    (x + xw, y + yw, z),
                    (x + 0.37 * dx + xw, y + 0.37 * dy + yw, z + 0.66 * h),
                    (x + 0.37 * dx - xw, y + 0.37 * dy - yw, z + 0.66 * h),
                    (x + dx, y + dy, z + h),
                ]
            )
            q.f.extend([(k, k + 1, k + 2, k + 3), (k + 3, k + 2, k + 4)])
            q.colors.extend([i % 3, 2 + (j % 3)])
    return q.finish("Meadow fringe", ["354425", "44592a", "728338", "8ba542", "b3ba53"], parent)
