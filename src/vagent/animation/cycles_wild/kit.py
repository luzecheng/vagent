"""Small Cycles modeling helpers. Distances are in meters, +Z is up."""

import bpy as b, bmesh, numpy as np
from mathutils import Vector as V, Euler, Quaternion
from math import sin, cos, pi, sqrt, exp, atan2, acos, radians
from functools import lru_cache

S = b.context.scene
D = b.data
rng = np.random.default_rng(407)
TAU = pi * 2


def sat(x):
    return min(1.0, max(0.0, x))


def ease(a, c, t):
    u = sat((t - a) / (c - a))
    return u * u * (3 - 2 * u)


def pulse(t, a, c, d, e):
    return ease(a, c, t) * (1 - ease(d, e, t))


def rgb(c):
    return tuple((int(c[i : i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1.0,)


@lru_cache(None)
def mat(c, rough=0.68, emit=0.0, label=""):
    m = D.materials.new(label or c)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = rgb(c)
    p.inputs["Roughness"].default_value = rough
    if emit:
        p.inputs["Emission Color"].default_value = rgb(c)
        p.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = rgb(c)
    return m


def obj(name, data=None, parent=None, xyz=(0, 0, 0)):
    m = D.objects.new(name, data)
    S.collection.objects.link(m)
    if parent is not None:
        m.parent = parent
    m.location = xyz
    return m


def put(m, c):
    m.data.materials.append(mat(c) if isinstance(c, str) else c)
    return m


def mesh(name, vs, fs, c=None, parent=None, xyz=(0, 0, 0), smooth=True):
    data = D.meshes.new(name)
    data.from_pydata(vs, [], fs)
    if smooth:
        data.polygons.foreach_set("use_smooth", np.ones(len(fs), dtype=bool))
    data.update()
    m = obj(name, data, parent, xyz)
    if c:
        put(m, c)
    return m


@lru_cache(None)
def sphere(res):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=res, v_segments=max(8, res // 2), radius=1)
    geo = D.meshes.new("Ellipsoid")
    bm.to_mesh(geo)
    bm.free()
    for f in geo.polygons:
        f.use_smooth = True
    return geo


def ball(p, c, xyz, r, name="Form", res=24, rot=None):
    m = obj(name, sphere(res).copy(), p, xyz)
    m.scale = (r, r, r) if isinstance(r, (float, int)) else r
    if rot:
        m.rotation_euler = rot
    return put(m, c)


def loft(p, c, xyz, rows, name="Lock", n=20):
    vs = []
    fs = []
    for i, (z, rx, ry, dx, dy) in enumerate(rows):
        for j in range(n):
            th = j * TAU / n
            vs.append((dx + rx * cos(th), dy + ry * sin(th), z))
            if i:
                a = i * n + j
                u = i * n + (j + 1) % n
                fs.append((a - n, u - n, u, a))
    fs.extend([tuple(reversed(range(n))), tuple(range(len(vs) - n, len(vs)))])
    return mesh(name, vs, fs, c, p, xyz)


def rod(p, c, a, d, r, R=None, name="Branch", n=12):
    diff = V(d) - V(a)
    m = loft(p, c, a, [(0, r, r, 0, 0), (diff.length, R or r, R or r, 0, 0)], name, n)
    m.rotation_mode = "QUATERNION"
    m.rotation_quaternion = diff.to_track_quat("Z", "Y")
    return m


def groom(m, c, count, length, flow=(0, 0.48, -0.75), radius=0.0021):
    # Tapered native hair curves, brushed along the anatomical surface.
    scales = np.array(tuple(m.scale))
    v = rng.normal(size=(count, 3))
    v /= np.linalg.norm(v, axis=1)[:, None]
    n = v / scales
    n /= np.linalg.norm(n, axis=1)[:, None]
    f = np.broadcast_to(flow, n.shape)
    tangent = f - (f * n).sum(1)[:, None] * n
    d = 0.51 * n + tangent * 0.92 + rng.normal(0, 0.14, n.shape)
    d /= np.linalg.norm(d, axis=1)[:, None]
    t = np.array([0, 0.27, 0.67, 1])[None, :, None]
    u = length * rng.uniform(0.55, 1.37, (count, 1, 1))
    pts = (
        v[:, None, :] * scales
        - 0.005 * n[:, None, :]
        + u * (t * d[:, None, :] + 0.52 * t * (1 - t) * n[:, None, :])
    )
    h = D.hair_curves.new(m.name + " | groom")
    h.add_curves([4] * count)
    h.attributes["position"].data.foreach_set("vector", (pts / scales).astype("f").ravel())
    rad = radius / scales.mean() * rng.uniform(0.7, 1.2, (count, 1)) * np.array([1, 0.82, 0.52, 0.045])
    h.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", rad.astype("f").ravel())
    put(obj(m.name + " | strands", h, m), c)
    return m


def key(o, prop, frame):
    o.keyframe_insert(data_path=prop, frame=frame)


def save_transform(o, frame):
    key(o, "location", frame)
    key(o, "rotation_quaternion" if o.rotation_mode == "QUATERNION" else "rotation_euler", frame)
    key(o, "scale", frame)
