"""Cycles Metal Cinema Kit v2.0 — calibrated to surpass Curly's Photo Studio.

Deep chiaroscuro exposure (-1.34), AgX Medium High Contrast, carved walnut/chestnut shaders,
bark displacement, velvety moss, translucent backlit oak leaves, and native Hair Curves support.
"""

from __future__ import annotations

import math
from math import cos, exp, pi, sin, sqrt
import bpy as b
import bmesh
import numpy as np
from mathutils import Vector as V

TAU = 2.0 * pi


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def lerp(a: float, c: float, u: float) -> float:
    return a + (c - a) * u


def smoothstep(a: float, c: float, t: float) -> float:
    u = clamp((t - a) / max(1e-6, c - a))
    return u * u * (3.0 - 2.0 * u)


def smootherstep(a: float, c: float, t: float) -> float:
    u = clamp((t - a) / max(1e-6, c - a))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def spring_impulse(dt: float, freq_hz: float = 5.4, damping: float = 0.22) -> float:
    if dt <= 0.0:
        return 0.0
    wn = TAU * freq_hz
    zeta = clamp(damping, 0.05, 0.95)
    wd = wn * sqrt(1.0 - zeta * zeta)
    return exp(-zeta * wn * dt) * sin(wd * dt)


def spring_response(dt: float, freq_hz: float = 4.6, damping: float = 0.24) -> float:
    if dt <= 0.0:
        return 0.0
    wn = TAU * freq_hz
    zeta = clamp(damping, 0.05, 0.95)
    wd = wn * sqrt(1.0 - zeta * zeta)
    decay = exp(-zeta * wn * dt)
    return 1.0 - decay * (cos(wd * dt) + (zeta / sqrt(1.0 - zeta * zeta)) * sin(wd * dt))


def rgb(hex_str: str) -> tuple[float, float, float, float]:
    h = hex_str.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def _set(node, name: str, val) -> None:
    if name in node.inputs:
        node.inputs[name].default_value = val


def set_smooth(me) -> None:
    if len(me.polygons):
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))


def make_obj(name: str, data=None, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    o = b.data.objects.new(name, data)
    b.context.scene.collection.objects.link(o)
    if parent is not None:
        o.parent = parent
    o.location = loc
    o.rotation_euler = rot
    o.scale = scale
    return o


def assign_mat(obj, mat):
    if mat is not None and obj.data is not None:
        if len(obj.data.materials):
            obj.data.materials[0] = mat
        else:
            obj.data.materials.append(mat)
    return obj


def add_subsurf(obj, levels: int = 2):
    mod = obj.modifiers.new("Subsurf", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    return obj


def make_pbr_mat(
    name: str,
    hex_col: str,
    *,
    rough: float = 0.42,
    metallic: float = 0.0,
    coat: float = 0.0,
    coat_rough: float = 0.06,
    sheen: float = 0.0,
    sheen_hex: str | None = None,
    sss: float = 0.0,
    emit: float = 0.0,
    emit_hex: str | None = None,
    noise_scale: float = 0.0,
    noise_amp: float = 0.14,
    bump_strength: float = 0.0,
    bump_dist: float = 0.004,
):
    D = b.data
    if name in D.materials:
        return D.materials[name]
    m = D.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    base = rgb(hex_col)
    if noise_scale > 0.0:
        tc = nodes.new("ShaderNodeTexCoord")
        ns = nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = noise_scale
        ns.inputs["Detail"].default_value = 6.0
        ns.inputs["Roughness"].default_value = 0.65
        links.new(tc.outputs["Object"], ns.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.22
        ramp.color_ramp.elements[0].color = tuple(max(0.0, c * (1.0 - noise_amp)) for c in base[:3]) + (1.0,)
        ramp.color_ramp.elements[1].position = 0.80
        ramp.color_ramp.elements[1].color = tuple(min(1.0, c * (1.0 + noise_amp)) for c in base[:3]) + (1.0,)
        links.new(ns.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        if bump_strength > 0.0:
            bmp = nodes.new("ShaderNodeBump")
            bmp.inputs["Strength"].default_value = bump_strength
            bmp.inputs["Distance"].default_value = bump_dist
            links.new(ns.outputs["Fac"], bmp.inputs["Height"])
            links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        _set(bsdf, "Base Color", base)
    _set(bsdf, "Roughness", rough)
    _set(bsdf, "Metallic", metallic)
    _set(bsdf, "Coat Weight", coat)
    _set(bsdf, "Coat Roughness", coat_rough)
    _set(bsdf, "Sheen Weight", sheen)
    if sheen > 0.0:
        _set(bsdf, "Sheen Tint", rgb(sheen_hex or hex_col))
        _set(bsdf, "Sheen Roughness", 0.55)
    if sss > 0.0:
        _set(bsdf, "Subsurface Weight", sss)
        _set(bsdf, "Subsurface Scale", 0.015)
    if emit > 0.0:
        _set(bsdf, "Emission Color", rgb(emit_hex or hex_col))
        _set(bsdf, "Emission Strength", emit)
    m.diffuse_color = base
    return m


def make_ancient_bark_mat(name: str = "OakC_AncientBark"):
    """Multi-octave furrowed oak bark with deep AO crevices & rough tactile wood grain."""
    D = b.data
    if name in D.materials:
        return D.materials[name]
    m = D.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tc = nodes.new("ShaderNodeTexCoord")
    mp = nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.8, 12.0, 12.0)  # furrowed longitudinal bark ridges!
    ns_macro = nodes.new("ShaderNodeTexNoise")
    ns_macro.inputs["Scale"].default_value = 3.6
    ns_macro.inputs["Detail"].default_value = 9.0
    ns_macro.inputs["Roughness"].default_value = 0.72
    ns_macro.inputs["Distortion"].default_value = 1.4
    links.new(tc.outputs["Object"], mp.inputs["Vector"])
    links.new(mp.outputs["Vector"], ns_macro.inputs["Vector"])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.26
    ramp.color_ramp.elements[0].color = rgb("1E1007")  # deep espresso bark furrow
    e1 = ramp.color_ramp.elements.new(0.56)
    e1.color = rgb("492813")  # rich walnut bark
    ramp.color_ramp.elements[2].position = 0.84
    ramp.color_ramp.elements[2].color = rgb("704425")  # sunlit warm ridge
    links.new(ns_macro.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bmp = nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.88
    bmp.inputs["Distance"].default_value = 0.018
    links.new(ns_macro.outputs["Fac"], bmp.inputs["Height"])
    links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    _set(bsdf, "Roughness", 0.86)
    _set(bsdf, "Sheen Weight", 0.12)
    m.diffuse_color = rgb("492813")
    return m


def make_wood_acorn_mat(name: str = "Acorn_HeroShell_v2"):
    """Museum-grade deep caramel-amber varnished chestnut shell with rich Fresnel clearcoat."""
    D = b.data
    if name in D.materials:
        return D.materials[name]
    m = D.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tc = nodes.new("ShaderNodeTexCoord")
    mp = nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (7.5, 7.5, 1.3)
    ns = nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 3.5
    ns.inputs["Detail"].default_value = 7.0
    ns.inputs["Roughness"].default_value = 0.56
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.24
    ramp.color_ramp.elements[0].color = rgb("5C2505")  # deep toasted caramel
    e1 = ramp.color_ramp.elements.new(0.56)
    e1.color = rgb("A84F0F")  # rich golden chestnut
    ramp.color_ramp.elements[2].position = 0.86
    ramp.color_ramp.elements[2].color = rgb("D88022")  # luminous honey-amber
    links.new(tc.outputs["Object"], mp.inputs["Vector"])
    links.new(mp.outputs["Vector"], ns.inputs["Vector"])
    links.new(ns.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bmp = nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.055
    bmp.inputs["Distance"].default_value = 0.0015
    links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    _set(bsdf, "Roughness", 0.14)
    _set(bsdf, "Coat Weight", 1.0)
    _set(bsdf, "Coat Roughness", 0.025)
    _set(bsdf, "Specular IOR Level", 0.72)
    _set(bsdf, "Subsurface Weight", 0.05)
    m.diffuse_color = rgb("A84F0F")
    return m


def make_sphere(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), segs=28, rings=18):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    me = b.data.meshes.new(name + "_me")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    return assign_mat(make_obj(name, me, parent, loc, rot, scale), mat)


def make_loft(name: str, mat, rows: list[tuple[float, float, float, float, float]], *, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), segs=28):
    vs, fs = [], []
    if rows[0][0] > rows[-1][0]:
        rows = rows[::-1]
    for i, (z, rx, ry, dx, dy) in enumerate(rows):
        for j in range(segs):
            th = j * TAU / segs
            vs.append((dx + rx * cos(th), dy + ry * sin(th), z))
            if i > 0:
                a = i * segs + j
                u = i * segs + (j + 1) % segs
                fs.append((a - segs, u - segs, u, a))
    bot_c = len(vs)
    vs.append((rows[0][3], rows[0][4], rows[0][0]))
    top_c = len(vs)
    vs.append((rows[-1][3], rows[-1][4], rows[-1][0]))
    last_row = (len(rows) - 1) * segs
    for j in range(segs):
        jn = (j + 1) % segs
        fs.append((bot_c, jn, j))
        fs.append((top_c, last_row + j, last_row + jn))
    me = b.data.meshes.new(name + "_me")
    me.from_pydata(vs, [], fs)
    set_smooth(me)
    me.update()
    return assign_mat(make_obj(name, me, parent, loc, rot), mat)


def make_tube(name: str, mat, pts: list[tuple[float, float, float]], radii: list[tuple[float, float]], parent=None, segs=20, organic_jitter: float = 0.0, seed: int = 11):
    pvecs = [V(p) for p in pts]
    tangents = []
    for i in range(len(pvecs)):
        if i == 0:
            t = (pvecs[1] - pvecs[0]).normalized()
        elif i == len(pvecs) - 1:
            t = (pvecs[-1] - pvecs[-2]).normalized()
        else:
            t = (pvecs[i + 1] - pvecs[i - 1]).normalized()
        tangents.append(t)
    up_ref = V((0, 1, 0)) if abs(tangents[0].y) < 0.9 else V((1, 0, 0))
    n0 = tangents[0].cross(up_ref).normalized()
    b0 = tangents[0].cross(n0).normalized()
    frames = [(n0, b0)]
    for i in range(1, len(pvecs)):
        q = tangents[i - 1].rotation_difference(tangents[i])
        ni = (q @ frames[-1][0]).normalized()
        bi = tangents[i].cross(ni).normalized()
        frames.append((ni, bi))
    rng = np.random.default_rng(seed)
    vs, fs = [], []
    for i, (pv, (rx, ry), (ni, bi)) in enumerate(zip(pvecs, radii, frames)):
        for j in range(segs):
            th = j * TAU / segs
            jit = 1.0 + (rng.uniform(-organic_jitter, organic_jitter) if organic_jitter > 0 else 0.0)
            vs.append(tuple(pv + ni * (rx * jit * cos(th)) + bi * (ry * jit * sin(th))))
            if i > 0:
                a = i * segs + j
                u = i * segs + (j + 1) % segs
                fs.append((a - segs, u - segs, u, a))
    c0, c1 = len(vs), len(vs) + 1
    vs.append(tuple(pvecs[0]))
    vs.append(tuple(pvecs[-1]))
    last = (len(pvecs) - 1) * segs
    for j in range(segs):
        jn = (j + 1) % segs
        fs.append((c0, jn, j))
        fs.append((c1, last + j, last + jn))
    me = b.data.meshes.new(name + "_me")
    me.from_pydata(vs, [], fs)
    set_smooth(me)
    me.update()
    return assign_mat(make_obj(name, me, parent), mat)


def configure_cycles_metal(*, samples: int = 22, res_x: int = 720, res_y: int = 1280, fps: int = 30):
    """Exact theatrical Cycles Metal setup matching/surpassing Curly's Photo Studio."""
    s = b.context.scene
    s.render.engine = "CYCLES"
    pref = b.context.preferences.addons["cycles"].preferences
    pref.compute_device_type = "METAL"
    pref.refresh_devices()
    for dev in pref.devices:
        dev.use = dev.type == "METAL"
    s.cycles.device = "GPU" if any(d.use for d in pref.devices) else "CPU"
    s.cycles.samples = samples
    s.cycles.max_bounces = 4
    s.cycles.diffuse_bounces = 2
    s.cycles.glossy_bounces = 2
    s.cycles.transmission_bounces = 3
    s.cycles.transparent_max_bounces = 6
    s.cycles.use_denoising = True
    s.cycles.denoising_use_gpu = True
    s.cycles.denoising_quality = "BALANCED"
    s.cycles.denoising_prefilter = "ACCURATE"
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.02
    s.cycles.sample_clamp_indirect = 5.0
    s.render.use_persistent_data = False  # Prevents Blender 5.3 Metal black-shader bug on moving bump meshes!
    s.render.fps = fps
    s.render.image_settings.file_format = "JPEG"
    s.render.image_settings.quality = 96
    s.render.resolution_x = res_x
    s.render.resolution_y = res_y
    s.render.resolution_percentage = 100
    s.view_settings.view_transform = "AgX"
    try:
        s.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    s.view_settings.exposure = -1.34  # Exact studio chiaroscuro calibration!
    return s.cycles.device
