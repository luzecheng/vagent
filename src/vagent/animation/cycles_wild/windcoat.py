"""Root-pinned guard hair. Damped bending response to gusts and stride inertia."""

from kit import *


def upgrade(m, c, count, length, flow=(0, 0.48, -0.75), radius=0.0021):
    import kit

    if not m.name.startswith(("Ash", "Mother")):
        return kit.groom(m, c, count, length, flow, radius)
    return kit.groom(m, c, int(count * 1.82), length * 1.19, flow, 0.00134)


def hair_material(h):
    m = h.materials[0].copy()
    h.materials[0] = m
    tree = m.node_tree
    new = tree.nodes.new
    link = tree.links.new
    p = tree.nodes["Principled BSDF"]
    c = tuple(p.inputs["Base Color"].default_value)
    info = new("ShaderNodeHairInfo")
    tint = new("ShaderNodeMixRGB")
    link(info.outputs["Random"], tint.inputs[0])
    tint.inputs[1].default_value = tuple(x * 0.39 for x in c[:3]) + (1.0,)
    tint.inputs[2].default_value = tuple(min(1, x * 1.5) for x in c[:3]) + (1.0,)
    stem = new("ShaderNodeMixRGB")
    stem.blend_type = "MULTIPLY"
    link(info.outputs["Intercept"], stem.inputs[0])
    link(tint.outputs[0], stem.inputs[1])
    stem.inputs[2].default_value = (1.34, 1.3, 1.26, 1)
    link(stem.outputs[0], p.inputs["Base Color"])
    p.inputs["Sheen Weight"].default_value = 0.23
    p.inputs["Roughness"].default_value = 0.53


def prepare(g):
    groups = []
    for rig in (g["ash"].rig, g["mum"].rig):
        for m in rig.children_recursive:
            if m.type != "CURVES":
                continue
            h = m.data
            hair_material(h)
            a = np.empty(len(h.points) * 3, "f")
            h.attributes["position"].data.foreach_get("vector", a)
            scale = np.array(m.parent.scale, dtype="f")
            p = a.reshape(-1, 4, 3) * scale
            root = p[:, 0, :]
            n = root / (scale**2)
            n /= np.maximum(1e-6, np.linalg.norm(n, axis=1, keepdims=True))
            uv = root @ np.array([17.0, 9.0, 4.0], "f")
            deltas = p[:, 1:] - p[:, :-1]
            length = np.linalg.norm(deltas, axis=2, keepdims=True)
            groups.append((rig, m, p, scale, n, uv, deltas, length))
    # Sample the damped oscillator impulse response over the preceding 0.48 seconds.
    # No frame state is needed when re-rendering an isolated frame or a resumed range.
    dt = np.arange(0, 0.48, 1 / 120)
    weight = np.exp(-10 * dt) * np.sin(23 * dt)
    weight = weight / weight.sum()

    def apply(t, s):
        storm = s["world"] == "storm"
        stride = 2.28 if s["action"] in ("run", "fall") else 1.85 if s["action"] == "chase" else 0
        phase = t - dt
        amp = 0.65 if storm else 0.31
        wind = amp * (0.86 + 0.52 * np.sin(5 * phase) + 0.29 * np.cos(13 * phase)) + 0.11 * np.sin(
            22 * phase
        )
        impulse = 0.41 * np.sin(stride * TAU * phase) if stride else 0.05 * np.cos(2 * phase)
        gust = float(weight @ wind)
        bounce = float(weight @ impulse)
        for rig, m, p, scale, n, uv, delta, length in groups:
            if rig.location.z < -10:
                continue
            a = rig.rotation_euler.z
            vec = np.array(
                [gust * cos(a), (0.43 if stride else 0.12) - gust * sin(a), bounce - 0.10], dtype="f"
            )
            # Bend along the surface and let longer tufts trail behind their shorter neighbours.
            f = vec - (n @ vec)[:, None] * n
            f *= ((0.74 + 0.36 * np.sin(uv - 9.3 * t)) * np.minimum(1.15, length.sum(1).ravel() * 15))[
                :, None
            ]
            out = np.empty_like(p)
            out[:, 0] = p[:, 0]
            for k in range(3):
                d = delta[:, k] + length[:, k] * f * (0.17 + 0.46 * k)
                out[:, k + 1] = out[:, k] + d * (
                    length[:, k] / np.maximum(1e-8, np.linalg.norm(d, axis=1, keepdims=True))
                )
            m.data.attributes["position"].data.foreach_set("vector", (out / scale).ravel())
            m.data.update_tag()

    return apply


def details(g):
    from kit import groom

    for rig in [g["ash"].rig, g["mum"].rig]:
        for m in list(rig.children_recursive):
            name = m.name.split(".")[0]
            if name in ["Thigh", "Shin", "Hock", "Paw", "Expression", "Muzzle"]:
                groom(
                    m,
                    m.data.materials[0].name,
                    1130 if name != "Expression" else 390,
                    0.026 if name != "Expression" else 0.013,
                    (0, 0.36, -0.86),
                    0.00104,
                )
            if name == "Catch light":
                m.location.y += 0.009
                m.scale *= 0.81
            if name == "Spark":
                m.location.y += 0.008
            if name not in ("Ear shell", "Rose velvet"):
                continue
            # Sample the tapered ear's triangles in proportion to their physical area.
            m.data.calc_loop_triangles()
            vs = np.array([tuple(v.co) for v in m.data.vertices])
            tri = vs[np.array([tuple(t.vertices) for t in m.data.loop_triangles])]
            normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            area = np.linalg.norm(normal, axis=1)
            count = 4130 if name == "Ear shell" else 1900
            ix = rng.choice(len(tri), count, p=area / area.sum())
            p = (tri[ix] * rng.dirichlet([1, 1, 1], size=count)[:, :, None]).sum(axis=1)
            norm = normal[ix] / np.maximum(area[ix, None], 1e-9)
            l = rng.uniform(0.014, 0.039, (count, 1))
            if name == "Rose velvet":
                l *= 0.67
            v = norm * 0.68 + np.array([[0, 0.14, 0.82]]) + rng.normal(0, 0.186, p.shape)
            coeff = np.array([0, 0.26, 0.71, 1])[None, :, None]
            pt = p[:, None, :] + (v * l)[:, None, :] * coeff - 0.002 * norm[:, None, :]
            h = D.hair_curves.new("Pinna • down")
            h.add_curves([4] * count)
            h.attributes["position"].data.foreach_set("vector", pt.astype("f").ravel())
            rad = rng.uniform(0.00073, 0.00144, (count, 1)) * np.array([1, 0.86, 0.47, 0.07])
            h.attributes.new("radius", "FLOAT", "POINT").data.foreach_set(
                "value", rad.astype("f").ravel()
            )
            put(obj("Ear • guard hairs", h, m), "515668" if name == "Ear shell" else "f3b598")
