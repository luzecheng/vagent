"""The valley is built in depth so the camera can move between the firs."""

from kit import *
from river import X, Y, Flood, sample
import random

r = random.Random(97)
R = r.uniform


def surfaces(label, c, shade=0.7):
    m = mat(c, shade, 0.0, label)
    tree = m.node_tree
    p = tree.nodes.get("Principled BSDF")
    topo = tree.nodes.new("ShaderNodeTexNoise")
    topo.inputs["Scale"].default_value = 18
    topo.inputs["Detail"].default_value = 4
    tex = tree.nodes.new("ShaderNodeTexCoord")
    tree.links.new(tex.outputs["Object"], topo.inputs["Vector"])
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.32
    bump.inputs["Distance"].default_value = 0.027
    tree.links.new(topo.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def emissive(name, col, strength=1):
    m = D.materials.new(name)
    m.use_nodes = True
    g = m.node_tree
    e = g.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = rgb(col)
    e.inputs[1].default_value = strength
    g.links.new(e.outputs[0], g.nodes["Material Output"].inputs["Surface"])
    return m, e


class Batch:
    def __init__(self):
        self.v = []
        self.f = []
        self.colors = []

    def tube(self, a, d, r0, r1, c, n=6):
        a = V(a)
        d = V(d)
        rot = (d - a).to_track_quat("Z", "Y").to_matrix()
        h = len(self.v)
        for o, w in [(a, r0), (d, r1)]:
            for j in range(n):
                self.v.append(o + rot @ V((w * cos(TAU * j / n), w * sin(TAU * j / n), 0)))
        for j in range(n):
            k = h + (j + 1) % n
            self.f.append((h + j, k, k + n, h + j + n))
            self.colors.append(c)

    def finish(self, name, palette, p=None, smooth=False):
        m = mesh(name, self.v, self.f, None, p, smooth=smooth)
        for c in palette:
            put(m, c)
        m.data.polygons.foreach_set("material_index", np.array(self.colors, "i"))
        return m


def pine(far=False):
    batch = Batch()
    batch.tube((0, 0, -0.09), (0, 0, 0.97), 0.024, 0.006, 0, 9)
    layers = 8 if not far else 6
    for j in range(layers):
        z = 0.23 + 0.73 * j / layers
        w = 0.226 * (1.0 - 0.84 * j / layers)
        if not far:
            for i in range(8):
                a = i * TAU / 8 + j * 1.21
                tip = w * R(0.84, 1.22)
                q = R(-0.04, 0.012)

                def at(f, dz):
                    return (tip * cos(a) * f, tip * sin(a) * f, z + q * f + dz)

                batch.tube(at(0.04, 0.093), at(1.02, 0), 0.043, 0.001, 1 + int(j > 4), 5)
                batch.tube(at(0.4, 0.095), at(0.87, 0.023), 0.04, 0.002, 2 + int(j > 4), 5)
        else:
            batch.tube((0, 0, z), (0, 0, z + 0.245), w, 0.003, 1 + int(j > 2), 8)
        if not far:
            batch.tube((0, 0, z), (0, 0, z + 0.254), w * 0.73, 0.003, 1 + int(j > 3), 9)
    return batch


def foliage(scene):
    for j in range(4):
        far = j > 1
        mats = [
            mat(c, 0.87, 0.0 if not far else 0.40)
            for c in (
                ["564136", "132f30", "22453c", "456747"]
                if j == 0
                else (
                    ["553933", "142d35", "1c3e3e", "416657"]
                    if j == 1
                    else (
                        ["485666", "284353", "375366", "517873"]
                        if j == 2
                        else ["646576", "51687d", "627b91", "77929b"]
                    )
                )
            )
        ]
        first = pine(far).finish("Pines", mats)
        for i in range([24, 31, 93, 108][j]):
            sign = (-1) ** i
            if not far:
                x = sign * R(3.95, 22)
                y = R(2.92, 11.64)
                if i < 2:
                    x = sign * (3.68 + j * 1.83)
                    y = 4.65
                if i in (2, 3):
                    x = sign * R(10.3, 12.2)
                    y = 1.89
                z = R(-2.4, -1.2)
                h = R(5.7, 12.8)
            else:
                x = R(-32, 32)
                y = R(11.8, 25.9) if j == 2 else R(26, 40)
                if abs(x) < 6 and y < 24:
                    x += sign * 6.5
                z = -2.4 if abs(x) < 6 else R(-1.8, 1.22)
                h = R(4.8, 13.4) + abs(x) * 0.225
            m = first if i == 0 else obj("Pine", first.data)
            m.location = (x, y, z)
            m.scale = (h, h, h)
            m.rotation_euler = (R(-0.043, 0.043), R(-0.081, 0.081), i * 1.1)
            if far:
                m.visible_shadow = False
    # Serrated overlapping ridgelines with snowcaps.
    for j in range(3):
        hills = Batch()
        for i in range(18):
            x = -55 + i * 6.8
            d = 36 + 9 * j + R(-3, 3)
            h = R(10, 17) + j * 3.2
            rad = R(6, 11)
            end = (x + R(-3, 3), d, h)
            hills.tube((x, d, -2.9), end, rad, 0.021, 0, 8)
            if j:
                hills.tube(tuple(V(end).lerp(V((x, d, -2.9)), 0.22)), end, rad * 0.23, 0.08, 1, 8)
        m = hills.finish(
            "Pine Crown Ridge",
            [
                mat(c, 0.91, 0.28)
                for c in [["475570", "a5aabd"], ["64738a", "bec4cb"], ["788897", "eddae0"]][j]
            ],
        )
        m.visible_shadow = False


def meadow():
    bank = obj("Valley floor")
    soil = surfaces("Moss", "567132")
    ball(bank, soil, (0, -1.27, -0.335), (25, 3.71, 0.34), "River bank", 64)
    ball(bank, soil, (0, -3.18, -0.499), (28, 4.1, 0.46), "River bank", 48)
    blade = Batch()
    petal = Batch()
    for i in range(5600):
        x = R(-14, 14)
        y = R(-3.33, 1.68)
        z = -0.026 - 0.032 * abs(y)
        if abs(y) < 0.49 and r.random() < 0.81:
            continue
        h = R(0.068, 0.36) * min(1, 0.4 + abs(y))
        a = i * 2.4
        for j in range(3):
            b = a + 2.1 * j
            blade.tube(
                (x, y, z),
                (x + h * 0.35 * sin(b), y + h * 0.33 * cos(b), z + h * R(0.58, 1)),
                0.017,
                0.0005,
                r.randrange(4),
                3,
            )
        if i % 13 == 0 and abs(y) > 0.74:
            for j in range(5):
                q = j * 1.256
                petal.tube(
                    (x, y, z + h),
                    (x + 0.066 * sin(q), y + 0.066 * cos(q), z + h + 0.03),
                    0.026,
                    0.015,
                    i % 4,
                    4,
                )
            petal.tube((x, y, z + h), (x, y, z + h + 0.038), 0.025, 0.014, 2, 5)
    blades = blade.finish("Meadow | sedges", ["506121", "85922e", "a7be52", "456031"], bank)
    flowers = petal.finish("Meadow | buttercups", ["eedeb4", "b082d3", "ffb526", "ec7955"], bank)
    rock = surfaces("Schist", "64616a", 0.64)
    geo = bmesh.new()
    bmesh.ops.create_icosphere(geo, subdivisions=2, radius=1)
    for v in geo.verts:
        v.co *= R(0.83, 1.15)
    base = D.meshes.new("Schist")
    geo.to_mesh(base)
    geo.free()
    base.materials.append(rock)
    for i in range(270):
        x = R(-15, 15)
        y = R(1.53, 2.97) if i < 224 else R(-2.83, -1.77)
        h = R(0.077, 0.55)
        m = obj("River pebble", base, bank, (x, y, -0.254 if i < 224 else -0.203))
        m.scale = (1.28 * h, h, 0.71 * h)
        m.rotation_euler.z = i
    cliff = obj("High ground")
    slab = loft(
        cliff,
        rock,
        (0, 0, 0),
        [
            (-4, 4.4, 3.95, 0, 0),
            (-0.73, 3.49, 2.99, 0, 0.18),
            (-0.109, 3.24, 2.51, 0.127, 0),
            (-0.012, 2.92, 2.25, 0, 0),
        ],
        "Outcrop",
        13,
    )
    for f in slab.data.polygons:
        f.use_smooth = False
    for i in range(47):
        a = i * 0.731
        h = R(0.31, 0.96)
        m = obj("Cliff face", base, cliff, (3.23 * sin(a), 2.75 * cos(a), -h * 0.87))
        m.scale = (h, h, h)
        m.rotation_euler.z = a
    for k in (-1, 1):
        m = obj("Cliff fern", blades.data, cliff, (k * 2.02, 0, 0))
        m.scale = (0.05, 0.539, 0.83)
        for i in range(44):
            m = obj("Lava", base, None, (k * R(5.4, 16), R(4, 20), -2.48))
            h = R(1.69, 4.3)
            m.scale = (h, h, h)
            m.rotation_euler.z = i
    return bank, blades, flowers, cliff


def sky():
    m, e = emissive("Painted sky", "ffb776")
    g = m.node_tree
    tc = g.nodes.new("ShaderNodeNewGeometry")
    xyz = g.nodes.new("ShaderNodeSeparateXYZ")
    g.links.new(tc.outputs["Position"], xyz.inputs[0])
    scale = g.nodes.new("ShaderNodeMapRange")
    scale.inputs[1].default_value = 2
    scale.inputs[2].default_value = 44
    g.links.new(xyz.outputs["Z"], scale.inputs[0])
    noise = g.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.118
    noise.inputs["Detail"].default_value = 5
    g.links.new(tc.outputs["Position"], noise.inputs[0])
    blend = g.nodes.new("ShaderNodeMath")
    blend.operation = "MULTIPLY_ADD"
    g.links.new(noise.outputs["Fac"], blend.inputs[0])
    blend.inputs[1].default_value = 0.42
    g.links.new(scale.outputs[0], blend.inputs[2])
    ramp = g.nodes.new("ShaderNodeValToRGB")
    g.links.new(blend.outputs[0], ramp.inputs[0])
    g.links.new(ramp.outputs[0], e.inputs[0])
    ramp.color_ramp.elements[0].position = 0.27
    ramp.color_ramp.elements.new(0.61)
    panel = mesh(
        "Atmosphere",
        [(-160, 81, -80), (160, 81, -80), (160, 81, 110), (-160, 81, 110)],
        [(0, 1, 2, 3)],
        m,
    )
    panel.visible_shadow = False
    panel.visible_diffuse = False
    sunmat, orb = emissive("Evening sun", "ffdc94", 5.1)
    disk = ball(None, sunmat, (7.4, 64, 18.2), 3.7, "Setting sun", 48)
    disk.visible_shadow = False
    disk.visible_diffuse = False
    return ramp.color_ramp.elements, disk


class Torrent:
    def __init__(self, build):
        self.sim = Flood(build / "dam.npy")
        self.pos = np.stack([X, Y, np.zeros_like(Y)], axis=-1).astype("f")
        idx = np.arange(X.size).reshape(X.shape)[:-1, :-1].flatten()[:, None] + np.array(
            [0, 1, X.shape[1] + 1, X.shape[1]]
        )
        water = surfaces("Current", "225f68", 0.195)
        tree = water.node_tree
        shader = tree.nodes["Principled BSDF"]
        shader.inputs["IOR"].default_value = 1.43
        c = tree.nodes.new("ShaderNodeAttribute")
        c.attribute_name = "Aeration"
        blend = tree.nodes.new("ShaderNodeMixRGB")
        self.tint = blend.inputs[1]
        blend.inputs[2].default_value = rgb("deb588")
        tree.links.new(c.outputs["Fac"], blend.inputs[0])
        tree.links.new(blend.outputs[0], shader.inputs["Base Color"])
        self.river = mesh("Blackstone • surface", self.pos.reshape(-1, 3), idx, water)
        self.attr = self.river.data.attributes.new("Aeration", "FLOAT", "POINT")
        self.logs = []
        for j in range(42):
            m = obj("Debris")
            if j % 3 == 0:
                ball(m, "52494a", (0, 0, 0), (0.48, 0.33, 0.43), "Stone", 10)
            else:
                rod(m, "663922", (-1.54, 0, 0), (1.54, 0, 0), 0.137, 0.198)
                rod(m, "c78f55", (1.54, 0, 0), (1.562, 0, 0), 0.19, 0.19)
                rod(m, "543222", (0.14, 0, 0), (0.67, 0.162, 0.56), 0.103, 0.028)
            m.scale = (R(0.34, 1),) * 3
            self.logs.append(m)
        self.drop = Batch()
        self.size = 1590
        for i in range(self.size):
            self.drop.tube((0, 0, 0), (0, 0, 0.1), 0.02, 0.01, 0, 3)
        self.spray = self.drop.finish("Spindrift", ["f9eedb"], smooth=True)
        self.dots = np.array(
            [
                [0.94, 0, -1],
                [-0.47, 0.82, -1],
                [-0.47, -0.82, -1],
                [0.21, 0, 1],
                [-0.1, 0.17, 1],
                [-0.1, -0.17, 1],
            ]
        )
        self.factors = rng.uniform(size=(self.size, 5))

    def move(self, t, u, s):
        rush = s["action"] == "surge"
        torrent = s["world"] == "storm"
        late = s["world"] in ("after", "dusk", "flood")
        mode = 1 if rush else 0.67 if torrent else 0.16 if late else 0
        phase = (
            (0.035 + u * 0.56 if s["camera"] == "river" else 0.16 + u * 0.33)
            if rush
            else 0.49 + 0.25 * u
        )
        stage = -0.735 if rush else -1.12 if torrent else -1.13 if late else -0.295
        self.tint.default_value = rgb("875032" if rush or torrent else "355f79" if late else "126971")
        offset = -2.7 if rush else 5.51 if not late else 3.4
        self.river.location.y = offset
        h, white, l = self.sim.step(t, phase, mode, stage)
        if not rush:
            # Keep the river behind the dry shore.
            h = np.where(Y + offset < 2.4, np.minimum(h, -0.19), h)
        self.pos[:, :, 1] = Y
        if s["action"] == "climb" or (s["action"] == "watch" and s["camera"] in ("behind", "vista")):
            self.tint.default_value = rgb("387994")
            self.pos[:, :, 1] = Y + np.minimum(Y, 0) * 3.1
            h = (
                0.22 * (h + 0.94)
                - 1.155
                + 0.088 * np.sin(4.1 * Y + 0.61 * X + t * 3)
                + 0.042 * np.sin(7.3 * Y + X * 1.21 + t * 3.7)
                + 0.053 * np.cos(X * 3.14 + 2.71 * Y + 3.91 * t)
            )
            white = np.clip((h + 1.09) * 6, 0, 0.85)
        self.pos[:, :, 2] = h
        geo = self.river.data
        geo.vertices.foreach_set("co", self.pos.ravel())
        self.attr.data.foreach_set(
            "value",
            (
                white
                * (0.52 + 0.40 * np.sin(X * 4.8 + Y * 5.1 + 3 * t) ** 2)
                * np.clip(0.68 + h * 0.22, 0.47, 1.0)
            )
            .astype("f")
            .ravel(),
        )
        geo.update()
        for i, (m, (x, y, w)) in enumerate(zip(self.logs, l)):
            m.location = (
                x,
                y + offset,
                (
                    sample(h, x, y) + 0.106
                    if (torrent or rush) and y >= -3.9 and (rush or y + offset > 1.74)
                    else -18
                ),
            )
            m.rotation_euler = (w * 0.14, 0.32 * sin(4 * t + i), i + sin(t + i) + w * 0.41)
        # Ballistic spindrift. Each cohort inherits the velocity of its launch cell.
        q = self.factors
        f = (t * 1.31 + q[:, 0]) % 1
        dt = 0.83 * f
        x = 13.5 * (q[:, 1] - 0.5)
        y = np.clip(26 - phase * 7 * 6.57, 1.1, 25) + 5 * (q[:, 2] - 0.5)
        z0 = sample(h, x, y)
        center = np.stack(
            [
                x + dt * (q[:, 3] - 0.5) * 1.15,
                y + offset - dt * 2.7,
                z0 + dt * (2.4 + q[:, 4] * 3.7) - 4.905 * dt * dt,
            ],
            axis=1,
        )
        rad = ((1 - f) * (0.011 + q[:, 3] * 0.054))[:, None, None]
        if not (rush or torrent):
            center[:, 2] -= 20
        pts = center[:, None, :] + rad * self.dots
        self.spray.data.vertices.foreach_set("co", pts.astype("f").ravel())
        self.spray.data.update()
