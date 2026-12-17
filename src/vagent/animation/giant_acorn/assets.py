"""3D cast, props, materials, and sunlit city park world for 《第 1 集：巨无霸橡果》.

Coordinates: meters, Z up.
Park layout along +Y progression so cameras track the entire 2m30s comedy continuously:
  - Oak tree & sunny lawn:      (0.0,  0.0, 0.0)   [tree fork z=2.15, treetop branch z=5.2]
  - Trash can + detachable lid: (1.75, -0.55, 0.0)
  - Bench seesaw + log + rock:  (-1.85, -0.55, 0.0)
  - Fountain + bronze statue:   (0.0,  9.5, 0.0)
  - Vending machine + cans:     (2.15, 16.0, 0.0)
  - Lakeside curb + park lake:  y = 22.0 .. 34.0
"""

from __future__ import annotations

import math
from math import cos, pi, sin, sqrt
import bpy as b
import bmesh
from mathutils import Euler, Matrix, Vector as V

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


def spring_impulse(dt: float, freq: float = 4.8, damp: float = 0.24) -> float:
    if dt <= 0.0:
        return 0.0
    wn = TAU * freq
    wd = wn * sqrt(max(0.01, 1.0 - damp * damp))
    return math.exp(-damp * wn * dt) * sin(wd * dt)


def rgb(hex_str: str) -> tuple[float, float, float, float]:
    h = hex_str.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4)) + (1.0,)


def _set(node, name: str, val) -> None:
    if name in node.inputs:
        node.inputs[name].default_value = val


def make_mat(
    name: str,
    hex_col: str,
    *,
    rough: float = 0.45,
    metallic: float = 0.0,
    coat: float = 0.0,
    coat_rough: float = 0.08,
    sheen: float = 0.0,
    emit: float = 0.0,
    emit_hex: str | None = None,
    alpha: float = 1.0,
    noise_scale: float = 0.0,
    noise_amp: float = 0.14,
    bump_strength: float = 0.0,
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
        ns.inputs["Detail"].default_value = 3.0
        ns.inputs["Roughness"].default_value = 0.6
        links.new(tc.outputs["Object"], ns.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = tuple(max(0.0, c * (1.0 - noise_amp)) for c in base[:3]) + (1.0,)
        ramp.color_ramp.elements[1].position = 0.78
        ramp.color_ramp.elements[1].color = tuple(min(1.0, c * (1.0 + noise_amp)) for c in base[:3]) + (1.0,)
        links.new(ns.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        if bump_strength > 0.0:
            bmp = nodes.new("ShaderNodeBump")
            bmp.inputs["Strength"].default_value = bump_strength
            bmp.inputs["Distance"].default_value = 0.01
            links.new(ns.outputs["Fac"], bmp.inputs["Height"])
            links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        _set(bsdf, "Base Color", base)
    _set(bsdf, "Roughness", rough)
    _set(bsdf, "Metallic", metallic)
    _set(bsdf, "Coat Weight", coat)
    _set(bsdf, "Coat Roughness", coat_rough)
    _set(bsdf, "Sheen Weight", sheen)
    _set(bsdf, "Alpha", alpha)
    if emit > 0.0:
        _set(bsdf, "Emission Color", rgb(emit_hex or hex_col))
        _set(bsdf, "Emission Strength", emit)
    m.diffuse_color = base[:3] + (alpha,)
    return m


def link_obj(obj, parent=None):
    b.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def make_empty(name: str, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    o = b.data.objects.new(name, None)
    o.location = loc
    o.rotation_euler = rot
    o.scale = scale
    return link_obj(o, parent)


def make_mesh_obj(name: str, bm: bmesh.types.BMesh, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), smooth=True):
    me = b.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth and len(me.polygons):
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = b.data.objects.new(name, me)
    if mat is not None:
        o.data.materials.append(mat)
    o.location = loc
    o.rotation_euler = rot
    o.scale = scale
    return link_obj(o, parent)


def make_sphere(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), segs=20, rings=14):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    return make_mesh_obj(name, bm, mat, parent, loc, rot, scale, smooth=True)


def make_box(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), bevel=0.04):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    return make_mesh_obj(name, bm, mat, parent, loc, rot, scale, smooth=True)


def make_cyl(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), r1=0.1, r2=0.1, depth=1.0, segs=20):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    return make_mesh_obj(name, bm, mat, parent, loc, rot, (1, 1, 1), smooth=True)


def make_torus(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), major=0.2, minor=0.04, maj_seg=24, min_seg=12):
    bm = bmesh.new()
    rings = []
    for i in range(maj_seg):
        a = TAU * i / maj_seg
        ca, sa = cos(a), sin(a)
        ring = []
        for j in range(min_seg):
            c = TAU * j / min_seg
            r = major + minor * cos(c)
            v = bm.verts.new((r * ca, r * sa, minor * sin(c)))
            ring.append(v)
        rings.append(ring)
    for i in range(maj_seg):
        r0, r1 = rings[i], rings[(i + 1) % maj_seg]
        for j in range(min_seg):
            j1 = (j + 1) % min_seg
            bm.faces.new((r0[j], r1[j], r1[j1], r0[j1]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return make_mesh_obj(name, bm, mat, parent, loc, rot, (1, 1, 1), smooth=True)


def make_tube(name: str, mat, pts: list[tuple[float, float, float]], radii: list[float], parent=None, segs=14):
    bm = bmesh.new()
    vecs = [V(p) for p in pts]
    rings = []
    for idx, p in enumerate(vecs):
        if idx == 0:
            t = (vecs[1] - vecs[0]).normalized()
        elif idx == len(vecs) - 1:
            t = (vecs[-1] - vecs[-2]).normalized()
        else:
            t = (vecs[idx + 1] - vecs[idx - 1]).normalized()
        up = V((0, 0, 1)) if abs(t.z) < 0.92 else V((1, 0, 0))
        n1 = t.cross(up).normalized()
        n2 = t.cross(n1).normalized()
        r = radii[idx]
        ring = []
        for k in range(segs):
            a = TAU * k / segs
            ring.append(bm.verts.new(p + (n1 * cos(a) + n2 * sin(a)) * r))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(segs):
            k1 = (k + 1) % segs
            bm.faces.new((r0[k], r1[k], r1[k1], r0[k1]))
    # Caps
    c0 = bm.verts.new(vecs[0])
    c1 = bm.verts.new(vecs[-1])
    for k in range(segs):
        k1 = (k + 1) % segs
        bm.faces.new((c0, rings[0][k1], rings[0][k]))
        bm.faces.new((c1, rings[-1][k], rings[-1][k1]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return make_mesh_obj(name, bm, mat, parent, smooth=True)


def configure_eevee_metal(res_x=720, res_y=1280, samples=12, fps=15):
    s = b.context.scene
    s.render.engine = "BLENDER_EEVEE"
    s.eevee.taa_render_samples = samples
    if hasattr(s.eevee, "use_shadows"):
        s.eevee.use_shadows = True
    if hasattr(s.eevee, "use_raytracing"):
        s.eevee.use_raytracing = False  # crisp fast stylized look
    s.render.resolution_x = res_x
    s.render.resolution_y = res_y
    s.render.resolution_percentage = 100
    s.render.fps = fps
    s.render.image_settings.file_format = "JPEG"
    s.render.image_settings.quality = 92
    s.view_settings.view_transform = "AgX"
    try:
        s.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    s.view_settings.exposure = 0.05


# ---------------------------------------------------------------------------
# Character 1: Ali the Squirrel (阿栗)
# ---------------------------------------------------------------------------
class AliSquirrel:
    """Chubby, sunny-yellow-capped squirrel hero with squash/stretch, expressions & cap water/fish."""

    def __init__(self):
        self.root = make_empty("Ali_Root")
        self.m_fur = make_mat("Ali_Fur", "C95620", rough=0.68, sheen=0.45, noise_scale=18.0, noise_amp=0.14, bump_strength=0.14)
        self.m_fur_dark = make_mat("Ali_FurDark", "6A2A0E", rough=0.66, sheen=0.3)
        self.m_belly = make_mat("Ali_Belly", "F5DCB6", rough=0.72, sheen=0.35, noise_scale=20.0, noise_amp=0.08)
        self.m_ear_in = make_mat("Ali_EarIn", "EDAE90", rough=0.6)
        self.m_nose = make_mat("Ali_Nose", "36160A", rough=0.18, coat=0.75)
        self.m_sclera = make_mat("Ali_Sclera", "FFFDF8", rough=0.22, coat=0.25)
        self.m_iris = make_mat("Ali_Iris", "7D3E10", rough=0.08, coat=0.95)
        self.m_pupil = make_mat("Ali_Pupil", "0B090C", rough=0.04, coat=1.0)
        self.m_star = make_mat("Ali_Star", "FFD84A", rough=0.12, emit=2.6, emit_hex="FFE266")
        self.m_tooth = make_mat("Ali_Tooth", "FFFEF7", rough=0.15, coat=0.5)
        self.m_mouth = make_mat("Ali_Mouth", "451218", rough=0.55)
        self.m_tongue = make_mat("Ali_Tongue", "E86475", rough=0.28, coat=0.35)
        self.m_cap = make_mat("Ali_YellowCap", "F5C636", rough=0.62, sheen=0.35, noise_scale=30.0, noise_amp=0.07, bump_strength=0.08)
        self.m_cap_band = make_mat("Ali_YellowCapBand", "DFA920", rough=0.65)
        self.m_water = make_mat("Ali_CapWater", "7AD8F7", rough=0.06, coat=0.95, alpha=0.82)
        self.m_drool = make_mat("Ali_Drool", "BCEEFF", rough=0.04, coat=1.0, alpha=0.85)
        self.m_cheek_red = make_mat("Ali_Blush", "E8594A", rough=0.65)

        # Body pivot (center of mass at z ~ 0.25)
        self.body = make_empty("Ali_Body", self.root, loc=(0, 0, 0.24))
        self.torso = make_sphere("Ali_Torso", self.m_fur, self.body, loc=(0, 0, 0.02), scale=(0.155, 0.145, 0.175))
        self.belly = make_sphere("Ali_Belly", self.m_belly, self.body, loc=(0, -0.048, -0.005), scale=(0.125, 0.118, 0.145))

        # Legs / Feet
        self.leg_l = make_empty("Ali_Leg_L", self.body, loc=(-0.075, -0.01, -0.11))
        self.leg_r = make_empty("Ali_Leg_R", self.body, loc=(0.075, -0.01, -0.11))
        for side, leg in (("L", self.leg_l), ("R", self.leg_r)):
            make_sphere(f"Ali_Thigh_{side}", self.m_fur, leg, loc=(0, 0, -0.03), scale=(0.055, 0.058, 0.072))
            make_sphere(f"Ali_Foot_{side}", self.m_fur_dark, leg, loc=(0, -0.04, -0.105), scale=(0.042, 0.078, 0.025))

        # Arms / Paws
        self.arm_l = make_empty("Ali_Arm_L", self.body, loc=(-0.135, -0.02, 0.095))
        self.arm_r = make_empty("Ali_Arm_R", self.body, loc=(0.135, -0.02, 0.095))
        for side, sx, arm in (("L", -1.0, self.arm_l), ("R", 1.0, self.arm_r)):
            make_sphere(f"Ali_UpperArm_{side}", self.m_fur, arm, loc=(sx * 0.025, -0.025, -0.045), scale=(0.042, 0.042, 0.082), rot=(0.25, -sx * 0.25, 0))
            make_sphere(f"Ali_Paw_{side}", self.m_fur_dark, arm, loc=(sx * 0.04, -0.06, -0.11), scale=(0.036, 0.042, 0.030))

        # Big fluffy S-curve tail (multi-puff for iconic squirrel silhouette!)
        self.tail = make_empty("Ali_Tail", self.body, loc=(0, 0.11, -0.05))
        tail_pts = [
            (0.0, 0.00, 0.00),
            (0.0, 0.12, 0.06),
            (0.0, 0.23, 0.24),
            (0.0, 0.26, 0.46),
            (0.0, 0.16, 0.62),
            (0.0, 0.06, 0.56),
        ]
        tail_rad = [0.055, 0.105, 0.145, 0.168, 0.135, 0.075]
        make_tube("Ali_TailCore", self.m_fur, tail_pts, tail_rad, self.tail, segs=18)
        make_sphere("Ali_TailTip", self.m_belly, self.tail, loc=(0.0, 0.11, 0.59), scale=(0.095, 0.095, 0.085))
        make_sphere("Ali_TailFluff", self.m_fur, self.tail, loc=(0.0, 0.25, 0.36), scale=(0.165, 0.155, 0.175))

        # Head pivot (sits atop torso at z ~ 0.20)
        self.head = make_empty("Ali_Head", self.body, loc=(0, -0.015, 0.195))
        make_sphere("Ali_Cranium", self.m_fur, self.head, loc=(0, 0.01, 0.06), scale=(0.145, 0.138, 0.132))
        self.cheek_l = make_sphere("Ali_Cheek_L", self.m_belly, self.head, loc=(-0.095, -0.068, 0.015), scale=(0.074, 0.068, 0.060))
        self.cheek_r = make_sphere("Ali_Cheek_R", self.m_belly, self.head, loc=(0.095, -0.068, 0.015), scale=(0.074, 0.068, 0.060))
        make_sphere("Ali_Muzzle", self.m_belly, self.head, loc=(0, -0.115, 0.025), scale=(0.078, 0.062, 0.048))
        make_sphere("Ali_Nose", self.m_nose, self.head, loc=(0, -0.172, 0.042), scale=(0.028, 0.022, 0.020))

        # Ears
        for side, sx in (("L", -1.0), ("R", 1.0)):
            ear = make_empty(f"Ali_Ear_{side}", self.head, loc=(sx * 0.105, 0.015, 0.145), rot=(0.08, sx * 0.22, -sx * 0.12))
            make_sphere(f"Ali_EarOut_{side}", self.m_fur, ear, loc=(0, 0, 0.045), scale=(0.044, 0.026, 0.072))
            make_sphere(f"Ali_EarIn_{side}", self.m_ear_in, ear, loc=(0, -0.015, 0.042), scale=(0.028, 0.014, 0.048))

        # Eyes + eyelids + golden sparkle stars + dizzy rings
        self.eye_l = make_empty("Ali_Eye_L", self.head, loc=(-0.058, -0.108, 0.085))
        self.eye_r = make_empty("Ali_Eye_R", self.head, loc=(0.058, -0.108, 0.085))
        self.lid_l = make_empty("Ali_Lid_L", self.eye_l)
        self.lid_r = make_empty("Ali_Lid_R", self.eye_r)
        self.stars = []
        for side, eye, lid in (("L", self.eye_l, self.lid_l), ("R", self.eye_r, self.lid_r)):
            make_sphere(f"Ali_EyeWhite_{side}", self.m_sclera, eye, scale=(0.044, 0.036, 0.048))
            make_sphere(f"Ali_Iris_{side}", self.m_iris, eye, loc=(0, -0.022, 0), scale=(0.029, 0.022, 0.033))
            make_sphere(f"Ali_Pupil_{side}", self.m_pupil, eye, loc=(0, -0.032, 0), scale=(0.018, 0.016, 0.022))
            make_sphere(f"Ali_Catch_{side}", self.m_sclera, eye, loc=(0.011, -0.044, 0.015), scale=(0.009, 0.006, 0.009))
            # Eyelid cap (rotates down around X to blink/squint)
            make_sphere(f"Ali_LidCap_{side}", self.m_fur, lid, loc=(0, -0.002, 0.025), scale=(0.047, 0.040, 0.032))
            # Starry sparkle overlay (hidden by default via scale=0)
            st = make_sphere(f"Ali_Star_{side}", self.m_star, eye, loc=(0, -0.046, 0), scale=(0.001, 0.001, 0.001))
            self.stars.append(st)

        # Eyebrows
        self.brow_l = make_box("Ali_Brow_L", self.m_fur_dark, self.head, loc=(-0.062, -0.125, 0.145), scale=(0.062, 0.022, 0.016))
        self.brow_r = make_box("Ali_Brow_R", self.m_fur_dark, self.head, loc=(0.062, -0.125, 0.145), scale=(0.062, 0.022, 0.016))

        # Mouth + Buck teeth + Drool
        self.mouth = make_empty("Ali_Mouth", self.head, loc=(0, -0.142, -0.015))
        self.mouth_cav = make_sphere("Ali_MouthCav", self.m_mouth, self.mouth, scale=(0.048, 0.022, 0.026))
        make_sphere("Ali_Tongue", self.m_tongue, self.mouth, loc=(0, -0.005, -0.014), scale=(0.030, 0.018, 0.012))
        self.teeth = make_empty("Ali_Teeth", self.mouth, loc=(0, -0.018, 0.010))
        make_box("Ali_Tooth_L", self.m_tooth, self.teeth, loc=(-0.012, 0, 0), scale=(0.019, 0.010, 0.022), bevel=0.003)
        make_box("Ali_Tooth_R", self.m_tooth, self.teeth, loc=(0.012, 0, 0), scale=(0.019, 0.010, 0.022), bevel=0.003)
        self.drool = make_sphere("Ali_Drool", self.m_drool, self.head, loc=(0.036, -0.155, -0.055), scale=(0.001, 0.001, 0.001))

        # Signature Sunny-Yellow Soft Bucket Cap (小黄帽)
        self.cap = make_empty("Ali_YellowCap", self.head, loc=(0.0, 0.012, 0.165), rot=(-0.10, 0.12, 0.0))
        make_cyl("Ali_CapCrown", self.m_cap, self.cap, loc=(0, 0, 0.042), r1=0.118, r2=0.100, depth=0.082, segs=24)
        make_sphere("Ali_CapTop", self.m_cap, self.cap, loc=(0, 0, 0.075), scale=(0.102, 0.102, 0.032))
        make_cyl("Ali_CapBand", self.m_cap_band, self.cap, loc=(0, 0, 0.012), r1=0.121, r2=0.119, depth=0.020, segs=24)
        make_cyl("Ali_CapBrim", self.m_cap, self.cap, loc=(0, 0, -0.004), r1=0.162, r2=0.118, depth=0.024, segs=28)
        # Water pool inside top of cap (only shown in Act 4!)
        self.cap_water = make_cyl("Ali_CapWater", self.m_water, self.cap, loc=(0, 0, 0.082), r1=0.095, r2=0.105, depth=0.026, segs=22)
        self.cap_water.scale = (0.001, 0.001, 0.001)

        # Dizzy stars orbiting head (only shown when bonked!)
        self.dizzy_grp = make_empty("Ali_DizzyStars", self.head, loc=(0, 0, 0.28), scale=(0.001, 0.001, 0.001))
        for k in range(4):
            a = TAU * k / 4
            make_sphere(f"Ali_DizzyStar_{k}", self.m_star, self.dizzy_grp, loc=(0.16 * cos(a), 0.16 * sin(a), 0), scale=(0.026, 0.026, 0.026))

    def set_expression(self, blink_l=0.0, blink_r=0.0, mouth_open=0.25, smile=1.0, puff=0.0, starry=0.0, drool=0.0, dizzy=0.0, brow_tilt=0.0):
        # Eyelids: 0=open, 1=closed
        self.lid_l.location = (0, 0, lerp(0.024, 0.001, blink_l))
        self.lid_l.scale = (1.0, 1.0, lerp(0.55, 1.65, blink_l))
        self.lid_r.location = (0, 0, lerp(0.024, 0.001, blink_r))
        self.lid_r.scale = (1.0, 1.0, lerp(0.55, 1.65, blink_r))
        # Cheeks puff
        c_sc = 1.0 + 0.42 * puff
        self.cheek_l.scale = (0.074 * c_sc, 0.068 * c_sc, 0.060 * c_sc)
        self.cheek_r.scale = (0.074 * c_sc, 0.068 * c_sc, 0.060 * c_sc)
        # Mouth & big goofy buck teeth
        self.mouth_cav.scale = (0.048 * (0.85 + 0.55 * smile), 0.022, 0.015 + 0.048 * mouth_open)
        self.teeth.scale = (1.0 + 0.25 * smile, 1.0, 1.0 + 0.35 * smile)
        # Starry eyes
        st_s = 0.001 if starry < 0.05 else 0.026 * starry
        for st in self.stars:
            st.scale = (st_s, st_s * 0.4, st_s)
        # Drool
        if drool > 0.05:
            self.drool.scale = (0.014, 0.014, 0.048 * drool)
            self.drool.location = (0.036, -0.155, -0.028 - 0.035 * drool)
        else:
            self.drool.scale = (0.001, 0.001, 0.001)
        # Dizzy stars
        if dizzy > 0.05:
            self.dizzy_grp.scale = (dizzy, dizzy, dizzy)
        else:
            self.dizzy_grp.scale = (0.001, 0.001, 0.001)
        # Eyebrows
        self.brow_l.rotation_euler = (0.0, brow_tilt, 0.0)
        self.brow_r.rotation_euler = (0.0, -brow_tilt, 0.0)


# ---------------------------------------------------------------------------
# Character 2: Deadpan Pigeon (高冷鸽)
# ---------------------------------------------------------------------------
class DeadpanPigeon:
    """Plump pear-shaped slate-grey/white city pigeon with permanently half-lidded deadpan eyes."""

    def __init__(self):
        self.root = make_empty("Pigeon_Root")
        self.m_grey = make_mat("Pig_Grey", "788492", rough=0.62, sheen=0.35, noise_scale=24.0, noise_amp=0.08)
        self.m_white = make_mat("Pig_White", "EEF1F5", rough=0.65, sheen=0.3)
        self.m_neck = make_mat("Pig_Iridescent", "2D7D6D", rough=0.35, metallic=0.25, sheen=0.7)
        self.m_dark = make_mat("Pig_WingBar", "3A424D", rough=0.58)
        self.m_beak = make_mat("Pig_Beak", "3D4047", rough=0.35, coat=0.4)
        self.m_foot = make_mat("Pig_Foot", "D95858", rough=0.45)
        self.m_eye = make_mat("Pig_Eye", "F7F5ED", rough=0.18, coat=0.3)
        self.m_pupil = make_mat("Pig_Pupil", "0B0B0D", rough=0.05, coat=1.0)

        self.body = make_empty("Pig_Body", self.root, loc=(0, 0, 0.22))
        # Plump pear-shaped torso + crisp white belly
        make_sphere("Pig_Torso", self.m_grey, self.body, loc=(0, 0.02, 0.02), scale=(0.135, 0.165, 0.145), rot=(0.22, 0, 0))
        make_sphere("Pig_Belly", self.m_white, self.body, loc=(0, -0.02, -0.03), scale=(0.125, 0.135, 0.115))
        make_cyl("Pig_NeckRing", self.m_neck, self.body, loc=(0, -0.03, 0.135), r1=0.088, r2=0.068, depth=0.085)
        make_box("Pig_Tail", self.m_dark, self.body, loc=(0, 0.20, -0.04), scale=(0.11, 0.18, 0.025), rot=(-0.22, 0, 0), bevel=0.008)

        # Wings
        self.wing_l = make_empty("Pig_Wing_L", self.body, loc=(-0.125, 0.01, 0.05))
        self.wing_r = make_empty("Pig_Wing_R", self.body, loc=(0.125, 0.01, 0.05))
        for side, sx, w in (("L", -1.0, self.wing_l), ("R", 1.0, self.wing_r)):
            make_sphere(f"Pig_WingMesh_{side}", self.m_grey, w, loc=(sx * 0.02, 0.04, -0.02), scale=(0.045, 0.165, 0.105), rot=(0.15, sx * 0.12, 0))
            make_box(f"Pig_WingStripe_{side}", self.m_dark, w, loc=(sx * 0.052, 0.08, -0.02), scale=(0.016, 0.12, 0.032), bevel=0.004)
            make_sphere(f"Pig_WingTip_{side}", self.m_white, w, loc=(sx * 0.035, 0.14, -0.04), scale=(0.026, 0.075, 0.048))

        # Head + Deadpan half-lidded eyes
        self.head = make_empty("Pig_Head", self.body, loc=(0, -0.045, 0.205))
        make_sphere("Pig_HeadMesh", self.m_grey, self.head, loc=(0, 0, 0.02), scale=(0.076, 0.082, 0.078))
        make_cyl("Pig_BeakMesh", self.m_beak, self.head, loc=(0, -0.095, 0.008), rot=(pi / 2 + 0.12, 0, 0), r1=0.022, r2=0.004, depth=0.068)
        make_sphere("Pig_Cere", self.m_white, self.head, loc=(0, -0.072, 0.022), scale=(0.024, 0.016, 0.014))

        self.lids = []
        for side, sx in (("L", -1.0), ("R", 1.0)):
            eye = make_empty(f"Pig_Eye_{side}", self.head, loc=(sx * 0.048, -0.052, 0.035))
            make_sphere(f"Pig_EyeW_{side}", self.m_eye, eye, scale=(0.025, 0.022, 0.025))
            make_sphere(f"Pig_EyeP_{side}", self.m_pupil, eye, loc=(sx * 0.006, -0.018, -0.003), scale=(0.012, 0.010, 0.012))
            # Heavy half-lidded deadpan eyelid!
            lid = make_box(f"Pig_Lid_{side}", self.m_grey, eye, loc=(0, -0.005, 0.014), scale=(0.056, 0.046, 0.026), bevel=0.006)
            self.lids.append(lid)

        # Articulated coral-red feet (right foot lifts casually to snap acorn stem!)
        self.foot_l = make_empty("Pig_Foot_L", self.body, loc=(-0.055, -0.01, -0.115))
        self.foot_r = make_empty("Pig_Foot_R", self.body, loc=(0.055, -0.01, -0.115))
        for side, ft in (("L", self.foot_l), ("R", self.foot_r)):
            make_cyl(f"Pig_Shin_{side}", self.m_foot, ft, loc=(0, 0, -0.045), r1=0.012, r2=0.012, depth=0.095)
            for ti, ang in enumerate((-0.42, 0.0, 0.42)):
                make_cyl(f"Pig_Toe_{side}_{ti}", self.m_foot, ft, loc=(sin(ang) * 0.032, -cos(ang) * 0.032, -0.095), rot=(pi / 2, 0, ang), r1=0.008, r2=0.005, depth=0.068)

    def set_blink(self, closed: float):
        for lid in self.lids:
            lid.location.z = lerp(0.013, 0.001, closed)
            lid.scale.z = lerp(0.026, 0.052, closed)


# ---------------------------------------------------------------------------
# Hero Props: Giant Acorn, Pond Fish, Trash Can + Lid, Seesaw Bench + Boulder
# ---------------------------------------------------------------------------
class GiantAcorn:
    """Oversized glossy golden-amber acorn (bigger than Ali's head!) with detachable stem & glow."""

    def __init__(self):
        self.root = make_empty("GiantAcorn_Root")
        self.m_shell = make_mat("Acorn_Shell", "D4781A", rough=0.12, coat=1.0, coat_rough=0.03, noise_scale=10.0, noise_amp=0.14)
        self.m_cap = make_mat("Acorn_Cap", "6E4320", rough=0.72, noise_scale=35.0, noise_amp=0.16, bump_strength=0.25)
        self.m_stem = make_mat("Acorn_Stem", "4F2F16", rough=0.78)
        self.m_glow = make_mat("Acorn_Glow", "FFF088", rough=0.15, emit=5.0, emit_hex="FFF299", alpha=0.85)

        # Nut body (radius ~0.27m -> truly giant compared to Ali's 0.14m head!)
        self.nut = make_empty("Acorn_Nut", self.root)
        make_sphere("Acorn_Body", self.m_shell, self.nut, loc=(0, 0, -0.03), scale=(0.255, 0.255, 0.305))
        make_cyl("Acorn_Tip", self.m_shell, self.nut, loc=(0, 0, -0.34), r1=0.05, r2=0.004, depth=0.075)
        # Textured beret cap
        make_sphere("Acorn_CapDome", self.m_cap, self.nut, loc=(0, 0, 0.165), scale=(0.278, 0.278, 0.165))
        make_torus("Acorn_CapRim", self.m_cap, self.nut, loc=(0, 0, 0.095), major=0.255, minor=0.038)
        # Stem
        self.stem = make_tube("Acorn_StemMesh", self.m_stem, [(0, 0, 0.30), (0.02, 0, 0.40), (0.07, 0.02, 0.48)], [0.034, 0.028, 0.022], self.nut)
        # Sleek golden star-glint (shown when hanging in sunlight!)
        self.sparkle = make_empty("Acorn_Sparkle", self.root, loc=(-0.18, -0.23, 0.08), scale=(0.001, 0.001, 0.001))
        make_sphere("Acorn_RayCore", self.m_glow, self.sparkle, scale=(0.032, 0.012, 0.032))
        make_sphere("Acorn_RayH", self.m_glow, self.sparkle, scale=(0.24, 0.008, 0.015))
        make_sphere("Acorn_RayV", self.m_glow, self.sparkle, scale=(0.015, 0.008, 0.24))


class PondFish:
    """Lively vibrant orange-and-silver pond fish for Act 4 finale inside Ali's yellow cap."""

    def __init__(self):
        self.root = make_empty("Fish_Root", scale=(0.001, 0.001, 0.001))
        self.m_body = make_mat("Fish_Orange", "FF6D24", rough=0.14, coat=0.95, coat_rough=0.04)
        self.m_belly = make_mat("Fish_Silver", "F5F7FA", rough=0.18, metallic=0.25, coat=0.8)
        self.m_fin = make_mat("Fish_Fin", "FFA447", rough=0.22, alpha=0.88)
        self.m_eye = make_mat("Fish_Eye", "FFFFFF", rough=0.1)
        self.m_pup = make_mat("Fish_Pupil", "0B0B0D", rough=0.05)

        make_sphere("Fish_Torso", self.m_body, self.root, scale=(0.032, 0.078, 0.044))
        make_sphere("Fish_Belly", self.m_belly, self.root, loc=(0, -0.005, -0.015), scale=(0.026, 0.062, 0.028))
        self.tail = make_empty("Fish_Tail", self.root, loc=(0, 0.072, 0))
        make_box("Fish_TailTop", self.m_fin, self.tail, loc=(0, 0.032, 0.018), rot=(0.42, 0, 0), scale=(0.008, 0.055, 0.035), bevel=0.002)
        make_box("Fish_TailBot", self.m_fin, self.tail, loc=(0, 0.032, -0.018), rot=(-0.42, 0, 0), scale=(0.008, 0.055, 0.035), bevel=0.002)
        make_box("Fish_Dorsal", self.m_fin, self.root, loc=(0, 0.005, 0.044), rot=(-0.35, 0, 0), scale=(0.008, 0.052, 0.028), bevel=0.002)
        for sx in (-1.0, 1.0):
            make_sphere(f"Fish_Eye_{sx}", self.m_eye, self.root, loc=(sx * 0.024, -0.045, 0.012), scale=(0.012, 0.014, 0.014))
            make_sphere(f"Fish_Pup_{sx}", self.m_pup, self.root, loc=(sx * 0.030, -0.048, 0.012), scale=(0.007, 0.008, 0.008))


# ---------------------------------------------------------------------------
# Full Sunlit City Park World & All Interactive Props
# ---------------------------------------------------------------------------
def build_park_world() -> dict:
    # World Sky: sunny vibrant blue-to-warm-horizon daylight
    world = b.data.worlds.new("ParkSky")
    b.context.scene.world = world
    world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links
    wn.clear()
    tc = wn.new("ShaderNodeTexCoord")
    sep = wn.new("ShaderNodeSeparateXYZ")
    ramp = wn.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = rgb("D8F0FF")
    e1 = ramp.color_ramp.elements.new(0.18)
    e1.color = rgb("7AC5FA")
    ramp.color_ramp.elements[2].position = 0.72
    ramp.color_ramp.elements[2].color = rgb("2D7DD2")
    bg = wn.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.15
    out = wn.new("ShaderNodeOutputWorld")
    wl.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wl.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wl.new(ramp.outputs["Color"], bg.inputs["Color"])
    wl.new(bg.outputs["Background"], out.inputs["Surface"])

    # Warm afternoon Sun light + soft sky fill
    sun_d = b.data.lights.new("Sun_Main", type="SUN")
    sun_d.energy = 4.2
    sun_d.color = (1.0, 0.94, 0.82)
    sun_d.angle = 0.06
    sun_o = b.data.objects.new("Sun_Main", sun_d)
    sun_o.rotation_euler = (0.72, 0.25, -0.68)
    link_obj(sun_o)

    rim_d = b.data.lights.new("Sun_Fill", type="SUN")
    rim_d.energy = 0.95
    rim_d.color = (0.76, 0.90, 1.0)
    rim_o = b.data.objects.new("Sun_Fill", rim_d)
    rim_o.rotation_euler = (1.1, -0.4, 2.2)
    link_obj(rim_o)

    # Materials
    m_grass = make_mat("Park_Grass", "5CB84B", rough=0.82, noise_scale=1.6, noise_amp=0.14)
    m_grass_d = make_mat("Park_GrassDark", "3E8E3A", rough=0.85, noise_scale=2.2, noise_amp=0.12)
    m_path = make_mat("Park_Path", "DFD4BE", rough=0.84, noise_scale=4.0, noise_amp=0.08)
    m_bark = make_mat("Park_Bark", "6B4429", rough=0.86, noise_scale=8.0, noise_amp=0.18, bump_strength=0.22)
    m_leaf1 = make_mat("Park_Leaf1", "46A844", rough=0.68, noise_scale=4.0, noise_amp=0.12)
    m_leaf2 = make_mat("Park_Leaf2", "6CC44A", rough=0.66, noise_scale=5.0, noise_amp=0.12)
    m_metal = make_mat("Park_Metal", "9AA6B0", rough=0.34, metallic=0.72)
    m_trash = make_mat("Park_TrashGreen", "4D8265", rough=0.42, metallic=0.35)
    m_wood = make_mat("Park_BenchWood", "B87039", rough=0.72, noise_scale=10.0, noise_amp=0.1)
    m_iron = make_mat("Park_Iron", "2D343B", rough=0.45, metallic=0.65)
    m_stone = make_mat("Park_Stone", "B8B5AA", rough=0.82, noise_scale=6.0, noise_amp=0.14)
    m_boulder = make_mat("Park_Boulder", "8B8D91", rough=0.85, noise_scale=5.0, noise_amp=0.16)
    m_bronze = make_mat("Park_Bronze", "5E9683", rough=0.36, metallic=0.58)
    m_water = make_mat("Park_Water", "35A8DC", rough=0.07, coat=0.95, alpha=0.88)
    m_splash = make_mat("Park_Splash", "DCF5FF", rough=0.08, coat=0.9, emit=0.35, emit_hex="DDF6FF", alpha=0.88)
    m_vm_red = make_mat("Park_VMRed", "D93B3B", rough=0.25, coat=0.6)
    m_vm_glass = make_mat("Park_VMGlass", "BCEBFF", rough=0.08, coat=0.9, emit=0.45, emit_hex="D4F3FF")
    m_bungee = make_mat("Park_Bungee", "FF5247", rough=0.5)
    m_banana = make_mat("Park_Banana", "F7D633", rough=0.45)
    m_cloud = make_mat("Park_Cloud", "FFFFFF", rough=0.95, emit=0.25, emit_hex="FFFFFF")
    m_city = make_mat("Park_City", "99B6D1", rough=0.75)

    world_root = make_empty("Park_World")

    # Ground lawn (z=0) & stone park pathway leading from oak tree -> fountain -> vending machine -> lake
    make_box("Park_LawnMain", m_grass, world_root, loc=(0, 8.0, -0.25), scale=(44.0, 32.0, 0.5), bevel=0.0)
    make_box("Park_PathMain", m_path, world_root, loc=(0, 11.2, -0.02), scale=(2.8, 22.0, 0.06), bevel=0.01)
    # Gentle hill mounds & distant park bushes for cozy depth
    for i, (bx, by, bs) in enumerate([(-8, 4, 2.2), (8, 5, 2.5), (-9, 14, 2.8), (9, 13, 2.4), (-6, -6, 2.0), (7, -5, 2.2)]):
        make_sphere(f"Park_Bush_{i}", m_grass_d if i % 2 else m_leaf1, world_root, loc=(bx, by, bs * 0.35), scale=(bs * 1.3, bs * 1.1, bs * 0.7))
    # Fluffy clouds & stylized distant city skyline
    for i, (cx, cy, cz, cs) in enumerate([(-8, 36, 12, 2.2), (4, 40, 14, 2.8), (14, 34, 11, 2.0), (-15, 28, 10, 1.9)]):
        cl = make_empty(f"Cloud_{i}", world_root, loc=(cx, cy, cz))
        make_sphere(f"CloudA_{i}", m_cloud, cl, scale=(cs * 1.5, cs * 0.9, cs * 0.7))
        make_sphere(f"CloudB_{i}", m_cloud, cl, loc=(cs, 0, -0.2), scale=(cs, cs * 0.7, cs * 0.55))
        make_sphere(f"CloudC_{i}", m_cloud, cl, loc=(-cs, 0, -0.25), scale=(cs * 0.95, cs * 0.7, cs * 0.5))
    for i, (sx, sy, sw, sh) in enumerate([(-16, 44, 3.2, 9.0), (-11, 46, 2.8, 12.5), (-6, 48, 3.6, 8.0), (8, 47, 3.2, 11.5), (14, 45, 3.5, 9.5), (19, 44, 2.8, 7.5)]):
        make_box(f"CityBldg_{i}", m_city, world_root, loc=(sx, sy, sh * 0.5 - 0.5), scale=(sw, sw, sh), bevel=0.05)

    # Wildflowers on opening lawn
    flower_cols = [make_mat(f"Flw_{i}", c, rough=0.5, emit=0.15) for i, c in enumerate(["FFE047", "FF85A1", "FFFFFF"])]
    for i, (fx, fy) in enumerate([(-1.2, -1.8), (-0.7, -2.1), (0.8, -1.9), (1.3, -1.4), (-1.5, -0.9), (0.4, -2.5), (-0.2, -2.8)]):
        make_sphere(f"Flower_{i}", flower_cols[i % 3], world_root, loc=(fx, fy, 0.05), scale=(0.06, 0.06, 0.035))

    # 1. MONUMENTAL OAK TREE at (0, 0.65, 0) with clear V-SHAPED FORK at z=2.15 & high branch at z=5.35
    tree = make_empty("Park_OakTree", world_root, loc=(0.0, 0.65, 0.0))
    # Trunk base up to fork
    make_tube("Oak_Trunk", m_bark, [(0, 0, -0.1), (0, 0, 1.0), (0, 0, 2.05)], [0.52, 0.42, 0.36], tree, segs=18)
    # Left & right V-fork limbs (narrow V-gap centered at (0, 0.65, 2.18) so Ali gets wedged cleanly!)
    make_tube("Oak_ForkL", m_bark, [(-0.08, 0, 1.95), (-0.34, 0, 2.65), (-0.85, 0.1, 3.85), (-1.35, 0.2, 4.9)], [0.24, 0.19, 0.15, 0.10], tree, segs=14)
    make_tube("Oak_ForkR", m_bark, [(0.08, 0, 1.95), (0.34, 0, 2.65), (0.75, -0.05, 4.15), (0.55, -0.35, 5.45), (0.05, -0.65, 5.55)], [0.24, 0.20, 0.15, 0.11, 0.07], tree, segs=14)
    # Lush stylized oak canopy puffs (kept open around fork z=2.15 and around hero acorn branch (0.05, 0.0, 5.55)!)
    canopy_puffs = [
        (-1.6, 0.4, 5.2, 1.35, m_leaf1), (1.4, 0.5, 5.4, 1.45, m_leaf2),
        (0.0, 1.2, 6.2, 1.75, m_leaf1), (-0.9, 0.9, 6.4, 1.35, m_leaf2),
        (0.9, 0.9, 6.3, 1.40, m_leaf1), (-1.9, -0.2, 4.4, 1.05, m_leaf2),
        (1.9, 0.0, 4.6, 1.10, m_leaf1), (0.0, 0.7, 7.0, 1.40, m_leaf2),
    ]
    for idx, (px, py, pz, pr, pm) in enumerate(canopy_puffs):
        make_sphere(f"Oak_Canopy_{idx}", pm, tree, loc=(px, py, pz), scale=(pr * 1.15, pr, pr * 0.85))

    # 2. TRASH CAN + DETACHABLE LID + BANANA PEEL at (1.75, -0.55, 0)
    trash = make_empty("Park_TrashCan", world_root, loc=(1.75, -0.55, 0.0))
    make_cyl("Trash_Body", m_trash, trash, loc=(0, 0, 0.42), r1=0.28, r2=0.33, depth=0.84, segs=22)
    make_torus("Trash_Rim", m_metal, trash, loc=(0, 0, 0.84), major=0.33, minor=0.025)
    # Independent flying trash lid (world coordinates so it can fly onto Ali's head!)
    trash_lid = make_empty("Park_TrashLid", world_root, loc=(1.75, -0.55, 0.88))
    make_cyl("TrashLid_Disk", m_metal, trash_lid, loc=(0, 0, 0.02), r1=0.35, r2=0.31, depth=0.06, segs=24)
    make_torus("TrashLid_Handle", m_iron, trash_lid, loc=(0, 0, 0.07), rot=(pi / 2, 0, 0), major=0.06, minor=0.014)
    # Banana peel prop (hidden until Round 2 start)
    banana = make_empty("Park_BananaPeel", world_root, loc=(1.75, -0.55, 0.95), scale=(0.001, 0.001, 0.001))
    for k in range(3):
        a = TAU * k / 3
        make_box(f"Banana_{k}", m_banana, banana, loc=(0.07 * cos(a), 0.07 * sin(a), -0.02), rot=(0.55 * sin(a), -0.55 * cos(a), a), scale=(0.12, 0.04, 0.015), bevel=0.004)

    # 3. PARK BENCH SEESAW + LOG FULCRUM + BOULDER at (-1.85, -0.55, 0)
    log_pivot = make_cyl("Seesaw_Log", m_bark, world_root, loc=(-1.35, -0.55, 0.16), rot=(pi / 2, 0, 0), r1=0.16, r2=0.15, depth=0.85, segs=16)
    bench = make_empty("Park_Bench", world_root, loc=(-1.35, -0.55, 0.34))
    for i, sy in enumerate((-0.18, 0.0, 0.18)):
        make_box(f"Bench_Slat_{i}", m_wood, bench, loc=(0, sy, 0.03), scale=(2.2, 0.14, 0.05), bevel=0.01)
    for sx in (-0.85, 0.85):
        make_box(f"Bench_Leg_{sx}", m_iron, bench, loc=(sx, 0, -0.15), scale=(0.08, 0.48, 0.32), bevel=0.01)
    boulder = make_sphere("Seesaw_Boulder", m_boulder, world_root, loc=(-2.35, -0.55, 0.28), scale=(0.30, 0.28, 0.26))

    # 4. BUNGEE CORD (stretched between upper branch and Ali in Round 3)
    bungee = make_cyl("Park_Bungee", m_bungee, world_root, loc=(0, 0, -5.0), r1=0.022, r2=0.022, depth=1.0, segs=10)

    # 5. PARK FOUNTAIN & TOPPLING STATUE + WATER JET at (0.0, 11.2, 0.0)
    fountain = make_empty("Park_Fountain", world_root, loc=(0.0, 11.2, 0.0))
    make_cyl("Fnt_BasinRim", m_stone, fountain, loc=(0, 0, 0.30), r1=1.75, r2=1.82, depth=0.60, segs=28)
    make_cyl("Fnt_Water", m_water, fountain, loc=(0, 0, 0.50), r1=1.60, r2=1.60, depth=0.14, segs=26)
    make_cyl("Fnt_Pedestal", m_stone, fountain, loc=(0, 0, 0.85), r1=0.42, r2=0.35, depth=0.90, segs=20)
    statue = make_empty("Fnt_Statue", fountain, loc=(0, 0, 1.30))
    make_cyl("Fnt_StatBody", m_bronze, statue, loc=(0, 0, 0.45), r1=0.22, r2=0.16, depth=0.90, segs=18)
    make_sphere("Fnt_StatHead", m_bronze, statue, loc=(0, 0, 1.05), scale=(0.17, 0.17, 0.19))
    make_box("Fnt_StatWingL", m_bronze, statue, loc=(-0.28, 0.08, 0.65), rot=(0.2, -0.45, 0.2), scale=(0.38, 0.08, 0.52), bevel=0.02)
    make_box("Fnt_StatWingR", m_bronze, statue, loc=(0.28, 0.08, 0.65), rot=(0.2, 0.45, -0.2), scale=(0.38, 0.08, 0.52), bevel=0.02)
    water_jet = make_empty("Fnt_WaterJet", fountain, loc=(0, 0, 1.25), scale=(0.001, 0.001, 0.001))
    make_cyl("Fnt_JetCol", m_splash, water_jet, loc=(0, 0, 2.2), r1=0.12, r2=0.26, depth=4.4, segs=16)
    make_sphere("Fnt_JetCrown", m_splash, water_jet, loc=(0, 0, 4.4), scale=(0.65, 0.65, 0.45))

    # 6. VENDING MACHINE + 12 EXPLODING SODA CANS at (2.15, 16.0, 0.0)
    vm = make_empty("Park_VendingMachine", world_root, loc=(1.85, 16.0, 0.0), rot=(0, 0, -0.25))
    make_box("VM_Body", m_vm_red, vm, loc=(0, 0, 1.05), scale=(1.15, 0.78, 2.10), bevel=0.05)
    make_box("VM_Glass", m_vm_glass, vm, loc=(-0.08, -0.38, 1.25), scale=(0.74, 0.04, 1.18), bevel=0.01)
    make_box("VM_Slot", m_iron, vm, loc=(0, -0.38, 0.38), scale=(0.82, 0.06, 0.34), bevel=0.01)
    can_mats = [make_mat(f"Can_{i}", c, rough=0.22, metallic=0.55) for i, c in enumerate(["FF4242", "33A8FF", "FFD43B", "45D47A"])]
    cans = []
    for i in range(12):
        c = make_cyl(f"SodaCan_{i}", can_mats[i % 4], world_root, loc=(1.85, 16.0, -5.0), r1=0.048, r2=0.048, depth=0.145, segs=14)
        cans.append(c)

    # 7. LAKESIDE CURB, PARK LAKE, GIANT SPLASH & UNDERWATER BED at y=22..36
    make_box("Lake_Curb", m_stone, world_root, loc=(0, 22.2, 0.16), scale=(18.0, 0.55, 0.36), bevel=0.04)
    make_box("Lake_Ramp", m_path, world_root, loc=(0, 21.7, 0.12), rot=(0.24, 0, 0), scale=(2.8, 1.1, 0.16), bevel=0.02)
    make_box("Lake_WaterSurface", m_water, world_root, loc=(0, 30.0, -0.28), scale=(44.0, 16.0, 0.12), bevel=0.0)
    m_lake_deep = make_mat("Lake_Deep", "1B4E6B", rough=0.85)
    make_box("Lake_Bed", make_mat("Lake_Sand", "265A73", rough=0.9), world_root, loc=(0, 30.0, -3.2), scale=(44.0, 16.0, 0.3), bevel=0.0)
    # Underwater deep-blue backdrop walls so underwater camera never sees sky horizon!
    make_box("Lake_BackWall", m_lake_deep, world_root, loc=(0, 33.5, -1.75), scale=(44.0, 0.4, 3.2), bevel=0.0)
    make_box("Lake_SideWallR", m_lake_deep, world_root, loc=(6.5, 27.5, -1.75), scale=(0.4, 14.0, 3.2), bevel=0.0)
    # Lakeside sunny bank on right (x=6..14, y=22..29) for Act 4 exit strut!
    make_box("Lake_ExitBank", m_grass, world_root, loc=(9.0, 25.0, -0.10), scale=(12.0, 10.0, 0.45), bevel=0.05)

    # Giant Mushroom Splash + Expanding Ripples + Underwater Bubbles
    splash = make_empty("Lake_GiantSplash", world_root, loc=(0, 25.6, -0.28), scale=(0.001, 0.001, 0.001))
    make_cyl("Splash_Stem", m_splash, splash, loc=(0, 0, 1.5), r1=0.45, r2=0.85, depth=3.0, segs=18)
    make_sphere("Splash_Cap", m_splash, splash, loc=(0, 0, 3.0), scale=(1.55, 1.55, 0.72))
    for k in range(8):
        a = TAU * k / 8
        make_sphere(f"Splash_Drop_{k}", m_splash, splash, loc=(1.55 * cos(a), 1.55 * sin(a), 2.2 + 0.5 * (k % 2)), scale=(0.24, 0.24, 0.32))

    ripple1 = make_torus("Lake_Ripple1", m_splash, world_root, loc=(0, 25.6, -0.20), major=0.45, minor=0.03)
    ripple2 = make_torus("Lake_Ripple2", m_splash, world_root, loc=(0, 25.6, -0.20), major=0.85, minor=0.025)
    ripple1.scale = (0.001, 0.001, 0.001)
    ripple2.scale = (0.001, 0.001, 0.001)

    bubbles = []
    for k in range(6):
        bub = make_sphere(f"Lake_Bubble_{k}", m_splash, world_root, loc=(0, 25.6, -5.0), scale=(0.06, 0.06, 0.06))
        bubbles.append(bub)

    return {
        "world": world_root,
        "tree": tree,
        "trash": trash,
        "trash_lid": trash_lid,
        "banana": banana,
        "bench": bench,
        "log_pivot": log_pivot,
        "boulder": boulder,
        "bungee": bungee,
        "fountain": fountain,
        "statue": statue,
        "water_jet": water_jet,
        "vm": vm,
        "cans": cans,
        "splash": splash,
        "ripples": (ripple1, ripple2),
        "bubbles": bubbles,
    }
