"""Shallow-water driven surface, capillary detail, crest ejecta and entrained foam."""

from kit import *
from river import X, Y, DX, NX, NY


def geometry(w):
    # Interpolate the moving solution on a denser surface. Keep the particle phase
    # tied to the flow rather than moving the source with an arbitrary sine wave.
    w.river.hide_render = True
    w.spray.hide_render = True
    hx, hy = np.meshgrid(np.linspace(-9.3, 9.3, 286, dtype="f"), np.linspace(-4, 30.8, 466, dtype="f"))
    pos = np.stack([hx, hy, np.zeros_like(hx)], axis=2)
    n = hx.shape[1]
    faces = np.arange(hx.size).reshape(hx.shape)[:-1, :-1].ravel()[:, None] + np.array([0, 1, n + 1, n])
    material = mat("5b4334", 0.138, 0, "Silt, foam and sky")
    tree = material.node_tree
    new = tree.nodes.new
    link = tree.links.new
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Coat Weight"].default_value = 0.44
    bsdf.inputs["Coat Roughness"].default_value = 0.096
    attr = new("ShaderNodeAttribute")
    attr.attribute_name = "breakers"
    xyz = new("ShaderNodeTexCoord")
    offset = new("ShaderNodeVectorMath")
    offset.operation = "ADD"
    link(xyz.outputs["Object"], offset.inputs[0])
    texture = new("ShaderNodeTexNoise")
    texture.inputs["Scale"].default_value = 4.3
    texture.inputs["Detail"].default_value = 5.0
    texture.inputs["Roughness"].default_value = 0.68
    link(offset.outputs[0], texture.inputs[0])
    mix = new("ShaderNodeMath")
    mix.operation = "MULTIPLY_ADD"
    link(texture.outputs[0], mix.inputs[0])
    mix.inputs[1].default_value = 1.47
    link(attr.outputs["Fac"], mix.inputs[2])
    ramp = new("ShaderNodeMapRange")
    ramp.inputs[1].default_value = 1.195
    ramp.inputs[2].default_value = 1.545
    link(mix.outputs[0], ramp.inputs[0])
    color = new("ShaderNodeMixRGB")
    color.inputs[1].default_value = rgb("614838")
    color.inputs[2].default_value = rgb("e1dacf")
    link(ramp.outputs[0], color.inputs[0])
    link(color.outputs[0], bsdf.inputs["Base Color"])
    rough = new("ShaderNodeMath")
    rough.operation = "MULTIPLY_ADD"
    link(ramp.outputs[0], rough.inputs[0])
    rough.inputs[1].default_value = 0.54
    rough.inputs[2].default_value = 0.095
    link(rough.outputs[0], bsdf.inputs["Roughness"])
    bump = new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.46
    bump.inputs["Distance"].default_value = 0.064
    link(texture.outputs[0], bump.inputs["Height"])
    link(bump.outputs[0], bsdf.inputs["Normal"])
    link(bump.outputs[0], bsdf.inputs["Coat Normal"])
    river = mesh("Whitewater • front", pos.reshape(-1, 3), faces, material)
    foam = river.data.attributes.new("breakers", "FLOAT", "POINT")
    # Rounded droplets. Vary speed, flight time and size within each group.
    r = np.random.default_rng(9077)
    N = 12600
    template = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0], [0, 0, -1]], "f")
    facets = np.array(
        [(j, i, 1 + i % 4) if j == 0 else (j, 1 + i % 4, i) for j in (0, 5) for i in range(1, 5)]
    )
    ix = facets[None, :, :] + np.arange(N)[:, None, None] * 6
    spray = mesh(
        "Crest • ballistic drops",
        np.zeros((N * 6, 3), "f"),
        ix.reshape(-1, 3),
        mat("e1edf1", 0.19, 0.26, "Spray light"),
    )
    spray.visible_shadow = False
    seed = r.random((N, 8), dtype="f")
    start = r.random((N // 7, 5), dtype="f")

    def sample(field):
        tx = hx / DX + NX / 2
        ty = (hy + 4) / DX
        u = tx.astype("i")
        v = ty.astype("i")
        x = tx - u
        y = ty - v
        return (
            (1 - x) * ((1 - y) * field[v, u] + y * field[v + 1, u])
            + x * ((1 - y) * field[v, u + 1] + y * field[v + 1, u + 1])
        ).astype("f")

    def update(t, s):
        active = s["action"] == "surge"
        river.hide_render = spray.hide_render = not active
        w.river.hide_render = active
        w.spray.hide_render = active
        if not active:
            return
        river.location.y = spray.location.y = w.river.location.y
        u = sat((t - s["start"]) / (s["until"] - s["start"]))
        phase = 0.035 + u * 0.56 if s["camera"] == "river" else 0.16 + u * 0.33
        tau = phase * 6.95
        i = tau * 20
        j = int(i)
        a = w.sim.history[j] * (1 - i + j) + w.sim.history[j + 1] * (i - j)
        base = sample(w.pos[:, :, 2])
        froth = sample(a[:, :, 3])
        speed = sample(a[:, :, 2])
        # Fractal chop with anisotropy along the direction of travel.
        sweep = hy + tau * 4.93 + 0.24 * np.sin(hx * 2.75 + tau * 2.3)
        chip = (
            0.058 * np.sin(8.72 * sweep + 4.82 * hx + 2.05 * np.sin(5.7 * hx - 2 * tau))
            + 0.052 * np.cos(8.7 * hx - 7.23 * sweep + 1.9 * np.cos(hy * 2.9 + tau * 11.3))
            + 0.034 * np.sin(18.7 * hx + 8.5 * sweep + 2.1 * np.sin(5.7 * hy + tau * 18.3))
            + 0.021 * np.sin(27 * sweep + 7 * hx) * np.cos(19.1 * hx - 17.1 * sweep)
        )
        power = np.clip(0.14 - 0.19 * speed + 0.65 * froth, 0.15, 1.0)
        depth = sample(a[:, :, 0])
        base = 0.38 * base + 0.62 * (depth - 1.2)
        stirring = np.sin(2.3 * hx + 1.6 * sweep + 0.84 * np.sin(hx * 5 + tau * 6.1))
        h = base + power * (1.03 * chip + 0.102 * stirring)
        pos[:, :, 0] = hx + 0.034 * power * np.sin(sweep * 5 + hx * 4)
        pos[:, :, 1] = hy - 0.056 * power * np.cos(4.2 * sweep + 2.5 * hx + stirring)
        pos[:, :, 2] = h
        dy, dx = np.gradient(base)
        aer = (
            np.clip(
                froth * 0.41
                + 0.92 * np.hypot(dy, dx)
                + np.clip((base - 0.73) * 0.16, 0, 0.2)
                + 1.46 * chip
                + 0.087 * stirring
                + 0.059 * np.sin(hx * 14 + 2 * sweep),
                0,
                0.85,
            )
            * power
        )
        river.data.vertices.foreach_set("co", pos.ravel())
        foam.data.foreach_set("value", aer.astype("f").ravel())
        river.data.update()
        offset.inputs[1].default_value = (tau * 0.18, tau * 4.64, 0.09 * tau)
        # Launch groups from the computed hydraulic jump at their birth time.
        birth = np.repeat(start, 7, axis=0)
        age = (tau + 0.78 * birth[:, 0] + seed[:, 0] * 0.038) % 0.78
        when = np.maximum((tau - age) * 20, 0).astype("i")
        x = (birth[:, 1] - 0.5) * 12 + (seed[:, 1] - 0.5) * 0.24
        col = (x / DX + NX / 2).astype("i")
        crest = np.argmax(w.sim.history[:, :, :, 0] > 1.14, axis=1)
        row = np.clip(crest[when, col] + (birth[:, 2] * 10).astype("i"), 2, NY - 1)
        y = row * DX - 4.0
        source = w.sim.history[when, row, col]
        vx = source[:, 1] + (birth[:, 3] - 0.5) * 2.1 + 1.6 * (seed[:, 2] - 0.5)
        vy = source[:, 2] * 1.02 - 0.96 * seed[:, 3]
        vz = 1.6 + birth[:, 4] ** 2 * 3 + 1.3 * seed[:, 4]
        z = source[:, 0] - 0.74 + age * (vz - 4.905 * age)
        center = np.column_stack([x + vx * age, y + vy * age, z])
        radius = (0.0011 + 0.013 * seed[:, 5] ** 3) * np.sin(np.pi * age / 0.78) ** 0.42
        pts = template[None, :, :] * radius[:, None, None]
        pts[:, :, 2] *= (1 + seed[:, 6] * 1.4)[:, None]
        pts[:, :, 1] -= pts[:, :, 2] * 0.4
        spray.data.vertices.foreach_set("co", (center[:, None, :] + pts).astype("f").ravel())
        spray.data.update()
        for number, m in enumerate(w.logs):
            if number % 5 == 1:
                m.location.z = -19
            if m.location.z > -10:
                k = min(465, max(0, round((m.location.y - w.river.location.y + 4) * 465 / 34.8)))
                l = min(285, max(0, round((m.location.x + 9.3) * 285 / 18.6)))
                m.location.z = float(h[k, l]) + 0.035
            m.rotation_euler.y *= 0.6

    return update
