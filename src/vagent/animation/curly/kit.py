"""Cycles helpers for Curly’s Photo Studio. Metres, Z up, camera toward +Y."""
from __future__ import annotations

import math
from math import atan2, cos, exp, pi, sin, sqrt
import bpy as b
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector as V

S = b.context.scene
D = b.data
TAU = pi * 2.0


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def smoothstep(a: float, c: float, t: float) -> float:
    u = clamp((t - a) / max(1e-6, c - a))
    return u * u * (3.0 - 2.0 * u)


def smootherstep(a: float, c: float, t: float) -> float:
    u = clamp((t - a) / max(1e-6, c - a))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def lerp(a: float, c: float, u: float) -> float:
    return a + (c - a) * u


def spring_response(dt: float, freq_hz: float = 4.2, damping: float = 0.22) -> float:
    """Underdamped unit step response (0 -> 1 with crisp comedic overshoot)."""
    if dt <= 0.0:
        return 0.0
    wn = TAU * freq_hz
    zeta = clamp(damping, 0.05, 0.95)
    wd = wn * sqrt(1.0 - zeta * zeta)
    decay = exp(-zeta * wn * dt)
    return 1.0 - decay * (cos(wd * dt) + (zeta / sqrt(1.0 - zeta * zeta)) * sin(wd * dt))


def spring_impulse(dt: float, freq_hz: float = 5.0, damping: float = 0.25) -> float:
    """Underdamped impulse oscillation peaking shortly after dt=0 then decaying to 0."""
    if dt <= 0.0:
        return 0.0
    wn = TAU * freq_hz
    zeta = clamp(damping, 0.05, 0.95)
    wd = wn * sqrt(1.0 - zeta * zeta)
    return exp(-zeta * wn * dt) * sin(wd * dt)


def rgb(hex_str: str) -> tuple[float, float, float, float]:
    h = hex_str.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def _set_input(node, name: str, val) -> None:
    if name in node.inputs:
        node.inputs[name].default_value = val


def make_stylized_coat_mat(
    name: str,
    base_hex: str,
    rim_hex: str | None = None,
    *,
    rough: float = 0.52,
    sheen: float = 0.35,
    sss: float = 0.14,
    bump_scale: float = 85.0,
    bump_strength: float = 0.035,
    specular: float = 0.38,
):
    """Matte felt with fixed local fibre noise. Spheres have unit mesh radii."""
    if name in D.materials:
        return D.materials[name]
    m = D.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tex = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = bump_scale * .82
    noise.inputs["Detail"].default_value = 2.0
    noise.inputs["Roughness"].default_value = .68
    links.new(tex.outputs["Generated"], noise.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = .22
    ramp.color_ramp.elements[0].color = tuple(x*.54 for x in rgb(base_hex)[:3])+(1.,)
    ramp.color_ramp.elements[1].position = .74
    ramp.color_ramp.elements[1].color = tuple(x*1.15 for x in rgb(base_hex)[:3])+(1.,)
    links.new(noise.outputs["Fac"],ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"],bsdf.inputs["Base Color"])
    _set_input(bsdf, "Roughness", min(.94,rough+.37))
    _set_input(bsdf, "Specular IOR Level", specular*.32)
    _set_input(bsdf, "Sheen Weight", sheen*.68)
    _set_input(bsdf, "Sheen Roughness", .60)
    _set_input(bsdf, "Sheen Tint", rgb(rim_hex or base_hex))
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .37
    bump.inputs["Distance"].default_value = .0016
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    m.diffuse_color = rgb(base_hex)
    return m


def make_pbr_mat(
    name: str,
    base_hex: str,
    *,
    rough: float = 0.35,
    metallic: float = 0.0,
    coat: float = 0.0,
    coat_rough: float = 0.08,
    sss: float = 0.0,
    specular: float = 0.5,
    emit_hex: str | None = None,
    emit_strength: float = 0.0,
):
    if name in D.materials:
        return D.materials[name]
    m = D.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgb(base_hex)
    _set_input(bsdf, "Roughness", rough)
    _set_input(bsdf, "Metallic", metallic)
    _set_input(bsdf, "Specular IOR Level", specular)
    _set_input(bsdf, "Coat Weight", coat)
    _set_input(bsdf, "Coat Roughness", coat_rough)
    _set_input(bsdf, "Subsurface Weight", sss)
    _set_input(bsdf, "Subsurface Scale", 0.012)
    if emit_hex and emit_strength > 0:
        _set_input(bsdf, "Emission Color", rgb(emit_hex))
        _set_input(bsdf, "Emission Strength", emit_strength)
    m.diffuse_color = rgb(base_hex)
    return m


def make_wood_mat(name: str, dark_hex: str, light_hex: str, *, scale: float = 6.0, rough: float = 0.36):
    if name in D.materials:
        return D.materials[name]
    m = D.materials.new(name)
    m.use_nodes = True
    tree = m.node_tree
    nodes = tree.nodes
    links = tree.links
    bsdf = nodes.get("Principled BSDF")

    tex = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.8, 12.0, 2.0)
    links.new(tex.outputs["Object"], mapping.inputs["Vector"])

    wave = nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = scale
    wave.inputs["Distortion"].default_value = 7.8
    wave.inputs["Detail"].default_value = 4.0
    wave.inputs["Detail Scale"].default_value = 2.0
    links.new(mapping.outputs["Vector"], wave.inputs["Vector"])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.22
    ramp.color_ramp.elements[0].color = rgb(dark_hex)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = rgb(light_hex)
    links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.09
    bump.inputs["Distance"].default_value = 0.0005
    links.new(wave.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Roughness", rough)
    _set_input(bsdf, "Coat Weight", 0.07)
    _set_input(bsdf, "Coat Roughness", 0.49)
    _set_input(bsdf, "Roughness", .54)
    m.diffuse_color = rgb(light_hex)
    return m


def make_obj(name: str, data=None, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    o = D.objects.new(name, data)
    S.collection.objects.link(o)
    if parent is not None:
        o.parent = parent
    o.location = loc
    o.rotation_euler = rot
    o.scale = scale
    return o


def assign_mat(o, mat):
    if o.data.materials:
        o.data.materials[0] = mat
    else:
        o.data.materials.append(mat)
    return o


def add_subsurf(o, levels: int = 2):
    mod = o.modifiers.new("Subsurf", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    return o


def set_smooth(mesh_data) -> None:
    if len(mesh_data.polygons) > 0:
        mesh_data.polygons.foreach_set("use_smooth", np.ones(len(mesh_data.polygons), dtype=bool))


def make_sphere(name: str, mat, parent=None, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), segs: int = 32, rings: int = 20):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    me = D.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    o = make_obj(name, me, parent, loc, rot, scale)
    return assign_mat(o, mat)


def make_box(name: str, mat, parent=None, loc=(0, 0, 0), size=(1, 1, 1), rot=(0, 0, 0), bevel: float = 0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=V(size), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3, affect="EDGES")
    me = D.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    o = make_obj(name, me, parent, loc, rot)
    return assign_mat(o, mat)


def make_cylinder(name: str, mat, parent=None, loc=(0, 0, 0), r1: float = 0.1, r2: float = 0.1, depth: float = 0.5, segs: int = 28, rot=(0, 0, 0), cap: bool = True):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=cap,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=r2,
        depth=depth,
    )
    me = D.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    o = make_obj(name, me, parent, loc, rot)
    return assign_mat(o, mat)


def make_capsule(name: str, mat, parent=None, loc=(0, 0, 0), radius: float = 0.05, length: float = 0.2, rot=(0, 0, 0), segs: int = 24):
    """Smooth pill/capsule centered along Z from z=0 to z=length (or shifted via loc)."""
    rows = []
    hemi_steps = 6
    for i in range(hemi_steps):
        ang = -pi * 0.5 + (pi * 0.5) * (i / hemi_steps)
        r = max(1e-4, radius * cos(ang))
        z = radius * sin(ang)
        rows.append((z, r, r, 0.0, 0.0))
    rows.append((0.0, radius, radius, 0.0, 0.0))
    rows.append((length, radius, radius, 0.0, 0.0))
    for i in range(1, hemi_steps + 1):
        ang = (pi * 0.5) * (i / hemi_steps)
        r = max(1e-4, radius * cos(ang))
        z = length + radius * sin(ang)
        rows.append((z, r, r, 0.0, 0.0))
    return make_loft(name, mat, rows, parent=parent, loc=loc, rot=rot, segs=segs)


def make_loft(name: str, mat, rows: list[tuple[float, float, float, float, float]], *, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), segs: int = 28):
    """Loft elliptical cross-sections (z, rx, ry, cx, cy) into a smooth closed mesh."""
    vs = []
    fs = []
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
    # Cap bottom and top with center vertex fan
    bot_c = len(vs)
    vs.append((rows[0][3], rows[0][4], rows[0][0]))
    top_c = len(vs)
    vs.append((rows[-1][3], rows[-1][4], rows[-1][0]))
    last_row = (len(rows) - 1) * segs
    for j in range(segs):
        jn = (j + 1) % segs
        fs.append((bot_c, jn, j))
        fs.append((top_c, last_row + j, last_row + jn))
    me = D.meshes.new(name + "_mesh")
    me.from_pydata(vs, [], fs)
    set_smooth(me)
    me.update()
    o = make_obj(name, me, parent, loc, rot)
    return assign_mat(o, mat)


def make_tube_along_points(
    name: str,
    mat,
    pts: list[tuple[float, float, float]],
    radii: list[tuple[float, float]],
    *,
    parent=None,
    segs: int = 20,
    cap: bool = True,
):
    """Build a smooth swept elliptical tube along a 3D polyline with parallel-transport frames."""
    n_pts = len(pts)
    pvecs = [V(p) for p in pts]
    tangents = []
    for i in range(n_pts):
        if i == 0:
            t = (pvecs[1] - pvecs[0]).normalized()
        elif i == n_pts - 1:
            t = (pvecs[-1] - pvecs[-2]).normalized()
        else:
            t = (pvecs[i + 1] - pvecs[i - 1]).normalized()
        tangents.append(t)

    # Parallel transport frame
    up_ref = V((0.0, 1.0, 0.0)) if abs(tangents[0].y) < 0.9 else V((1.0, 0.0, 0.0))
    n0 = tangents[0].cross(up_ref).normalized()
    b0 = tangents[0].cross(n0).normalized()
    frames = [(n0, b0)]
    for i in range(1, n_pts):
        t_prev = tangents[i - 1]
        t_curr = tangents[i]
        rot_q = t_prev.rotation_difference(t_curr)
        ni = (rot_q @ frames[-1][0]).normalized()
        bi = t_curr.cross(ni).normalized()
        frames.append((ni, bi))

    vs = []
    fs = []
    for i, (pv, (rx, ry), (ni, bi)) in enumerate(zip(pvecs, radii, frames)):
        for j in range(segs):
            th = j * TAU / segs
            offset = ni * (rx * cos(th)) + bi * (ry * sin(th))
            vs.append(tuple(pv + offset))
            if i > 0:
                a = i * segs + j
                u = i * segs + (j + 1) % segs
                fs.append((a - segs, u - segs, u, a))
    if cap:
        c0 = len(vs)
        vs.append(tuple(pvecs[0]))
        c1 = len(vs)
        vs.append(tuple(pvecs[-1]))
        last = (n_pts - 1) * segs
        for j in range(segs):
            jn = (j + 1) % segs
            fs.append((c0, jn, j))
            fs.append((c1, last + j, last + jn))

    me = D.meshes.new(name + "_mesh")
    me.from_pydata(vs, [], fs)
    set_smooth(me)
    me.update()
    o = make_obj(name, me, parent)
    return assign_mat(o, mat)


def make_eyelid_shell(name: str, mat, parent, radius: float, *, upper: bool = True, segs: int = 24):
    """Smooth spherical dome shell covering either the upper or lower hemisphere of an eye."""
    bm = bmesh.new()
    rings = 10
    verts_grid = []
    # Latitudes: upper covers phi from 0 to +pi/2, lower covers -pi/2 to 0
    phi0, phi1 = (0.0, pi * 0.5) if upper else (-pi * 0.5, 0.0)
    # Build shell across front/top/sides (theta around Z, facing -Y)
    for r in range(rings + 1):
        u = r / rings
        phi = lerp(phi0, phi1, u)
        cp = cos(phi)
        sp = sin(phi)
        row = []
        for s in range(segs):
            th = s * TAU / segs
            v = bm.verts.new((radius * cp * cos(th), radius * cp * sin(th), radius * sp))
            row.append(v)
        verts_grid.append(row)
    for r in range(rings):
        for s in range(segs):
            sn = (s + 1) % segs
            v1 = verts_grid[r][s]
            v2 = verts_grid[r][sn]
            v3 = verts_grid[r + 1][sn]
            v4 = verts_grid[r + 1][s]
            try:
                bm.faces.new((v1, v2, v3, v4))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = D.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    o = make_obj(name, me, parent)
    # Give eyelid subtle thickness via Solidify modifier
    sol = o.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = radius * 0.044
    sol.offset = 1.0
    return assign_mat(o, mat)


def configure_cycles_metal(
    *,
    samples: int = 16,
    native_1080: bool = False,
    fps: int = 30,
):
    """Configure Blender 5.3 Cycles Metal GPU with AgX cinema color management."""
    S.render.engine = "CYCLES"
    pref = b.context.preferences.addons["cycles"].preferences
    pref.compute_device_type = "METAL"
    pref.refresh_devices()
    for dev in pref.devices:
        dev.use = dev.type == "METAL"
    S.cycles.device = "GPU" if any(d.use for d in pref.devices) else "CPU"
    S.cycles.samples = samples
    S.cycles.max_bounces = 2
    S.cycles.diffuse_bounces = 1
    S.cycles.glossy_bounces = 2
    S.cycles.transmission_bounces = 2
    S.cycles.transparent_max_bounces = 4
    S.cycles.use_denoising = True
    S.cycles.denoising_use_gpu = True
    S.cycles.denoising_quality = "BALANCED"
    S.cycles.denoising_prefilter = "ACCURATE"
    S.cycles.use_adaptive_sampling = True
    S.cycles.adaptive_threshold = 0.025
    S.cycles.sample_clamp_indirect = 5.0
    S.render.use_persistent_data = True
    S.render.fps = fps
    S.render.image_settings.file_format = "JPEG"
    S.render.image_settings.quality = 96
    S.render.resolution_x = 1080
    S.render.resolution_y = 1920
    S.render.resolution_percentage = 100 if native_1080 else 50
    S.view_settings.view_transform = "AgX"
    S.view_settings.look = "AgX - Medium High Contrast"
    S.view_settings.exposure = -1.34
    return S.cycles.device
