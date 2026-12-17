"""Full 16:9 Sunlit City Park World & Feature-Grade Hero Props for 《巨无霸橡果 · 大暴走与小金鱼！》.

Unified Left (-X) -> Right (+X) downhill park geography (z = 0.0 boulevard baseline):
  x = -7.2 .. -5.5 : Great Oak Tree, crash bush, grassy lawn
  x = -5.5 .. +6.4 : Winding warm sandstone cobblestone boulevard, vintage lamps, floral borders
  x = -1.2         : Classical Octagonal Marble Fountain + articulated Verdigris-Bronze Dolphin Sculpture + Mo's Bench
  x = +3.3         : Retro Cherry-Red "ACORN SODA" Vending Machine + 32 individually animated colorful soda cans
  x = +6.2 .. +7.5 : Upturned Wooden Lakeside Pier Ski-Jump Ramp
  x = +6.8 .. +24. : Shimmering Turquoise Park Lake, cattail reeds, lily pads, Mega Splash FX, rising bubbles

Hero Props (strictly outside locked character collections so `asset_loader.check(ctx)` passes 100%):
  - `SunnyYellowCap`: Sculpted sunny-yellow baseball cap with interior water disc for Act 6
  - `Goldfish`: Articulated glossy tangerine-gold fish with flowing ribbon tail & bubbles
  - `CinemaAcorn`: 160-diamond-scale Giant Acorn with centered rolling-ball pivot
"""

from __future__ import annotations

import math
from math import cos, pi, sin, sqrt
import bpy as b
import bmesh
import numpy as np
from mathutils import Vector as V

from giant_acorn_cycles.cinema_kit import (
    TAU,
    add_subsurf,
    assign_mat,
    lerp,
    make_ancient_bark_mat,
    make_loft,
    make_obj,
    make_pbr_mat,
    make_sphere,
    make_tube,
    make_wood_acorn_mat,
    rgb,
    set_smooth,
)
from giant_acorn_cycles.cinema_cast import CinemaAcorn, _make_oak_leaf_mesh


def _make_box(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), size=(1, 1, 1), bevel: float = 0.012):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, min(size) * 0.25), segments=2, affect="EDGES")
    me = b.data.meshes.new(name + "_Me")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    ob = make_obj(name, me, parent, loc=loc, rot=rot)
    assign_mat(ob, mat)
    return ob


def _make_cyl(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), r1=0.1, r2=0.1, depth=1.0, segs=24):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    me = b.data.meshes.new(name + "_Me")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    ob = make_obj(name, me, parent, loc=loc, rot=rot)
    assign_mat(ob, mat)
    return ob


def _make_torus(name: str, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), major_r=0.5, minor_r=0.04, segs=32):
    pts = [(major_r * cos(k * TAU / segs), major_r * sin(k * TAU / segs), 0.0) for k in range(segs + 1)]
    ob = make_tube(name, mat, pts, [(minor_r, minor_r)] * (segs + 1), parent=parent, segs=12)
    ob.location = loc
    ob.rotation_euler = rot
    return ob


def _make_glass_mat(name: str, hex_col="DDF5FF", rough=0.04, reflect=0.14):
    """True crystal-clear architectural glass (Transparent + Glossy mix) — never renders opaque grey at 3 spp!"""
    mat = b.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = reflect
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = rgb(hex_col)
    gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    gloss.inputs["Roughness"].default_value = rough
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(gloss.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mat.diffuse_color = rgb(hex_col)
    return mat


def _make_water_mat(name: str, hex_col="1B889E", rough=0.04, bump_scale=10.0, bump_strength=0.12):
    mat = b.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgb(hex_col)
    bsdf.inputs["Roughness"].default_value = rough
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.02
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.8
    tex = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = bump_scale
    n1.inputs["Detail"].default_value = 5.0
    n1.inputs["Roughness"].default_value = 0.45
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(tex.outputs["Object"], n1.inputs["Vector"])
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = rgb(hex_col)
    return mat


def _make_metal_can_mat(name: str, hex_col: str):
    mat = make_pbr_mat(name, hex_col, rough=0.18, coat=0.75, coat_rough=0.06, noise_scale=30.0, noise_amp=0.04)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = 0.72
    return mat


def setup_park_lighting(ctx: dict) -> dict:
    """Replace indoor studio lights with rich sunlit golden-afternoon City Park sky + warm key sun."""
    s = b.context.scene
    # Hide indoor Curly-V2 studio props & disable studio indoor lights cleanly
    st = ctx["studio"]
    for key in ("backdrop", "floor", "stool", "camera_prop", "softbox_prop"):
        ob = st.get(key)
        if ob is not None:
            ob.location = (0.0, 0.0, -50.0)
            ob.hide_render = True
    comb = st.get("comb")
    if comb is not None and comb.root is not None:
        comb.root.location = (0.0, 0.0, -50.0)
        comb.root.hide_render = True
    for m, *_ in st.get("motes", []):
        m.location = (0.0, 0.0, -50.0)
        m.hide_render = True
    for lo in st.get("lights", {}).values():
        lo.data.energy = 0.0
        lo.hide_render = True

    # Hide Curly-V2 insert extras (finder, comb, tripod, extras) without touching Curly's tie/thumb or Pip's crown!
    for key in ("finder", "comb", "tripod"):
        ob = ctx.get(key)
        if ob is not None and hasattr(ob, "location"):
            ob.location = (0.0, 0.0, -50.0)
            ob.hide_render = True
            for ch in getattr(ob, "children_recursive", []):
                ch.hide_render = True
    for ob in ctx.get("extras", []):
        if ob is not None and hasattr(ob, "location"):
            ob.location = (0.0, 0.0, -50.0)
            ob.hide_render = True
            for ch in getattr(ob, "children_recursive", []):
                ch.hide_render = True

    # Crisp Pixar sunny sky gradient (no Blender 5.3 Nishita issues!)
    if s.world is None:
        s.world = b.data.worlds.new("ParkSkyWorld")
    s.world.use_nodes = True
    nt = s.world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.92
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.00
    ramp.color_ramp.elements[0].color = rgb("FDE6BD")  # warm golden-peach horizon
    ramp.color_ramp.elements[1].position = 0.24
    ramp.color_ramp.elements[1].color = rgb("79BDE8")  # sunlit sky blue
    e2 = ramp.color_ramp.elements.new(0.62)
    e2.color = rgb("3779C4")  # rich zenith azure
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Primary Sun Lamp (warm late-afternoon sunlight casting long crisp shadows along the park!)
    sun_d = b.data.lights.new("Park_KeySun", type="SUN")
    sun_d.energy = 4.8
    sun_d.color = rgb("FFF0D2")[:3]
    sun_d.angle = math.radians(2.8)
    sun_o = b.data.objects.new("Park_KeySun", sun_d)
    b.context.scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = (math.radians(52.0), math.radians(14.0), math.radians(-38.0))

    # Secondary Golden Rim Sun (back-lit fur halo!)
    rim_d = b.data.lights.new("Park_RimSun", type="SUN")
    rim_d.energy = 1.65
    rim_d.color = rgb("FFC76E")[:3]
    rim_d.angle = math.radians(6.5)
    rim_o = b.data.objects.new("Park_RimSun", rim_d)
    b.context.scene.collection.objects.link(rim_o)
    rim_o.rotation_euler = (math.radians(64.0), math.radians(-12.0), math.radians(142.0))

    # Moving hero fill / eye catchlight (follows camera softly for crisp glossy eye sparkles!)
    catch_d = b.data.lights.new("Park_HeroCatch", type="AREA")
    catch_d.energy = 14.0
    catch_d.color = rgb("FFF7E6")[:3]
    catch_d.size = 0.85
    catch_o = b.data.objects.new("Park_HeroCatch", catch_d)
    b.context.scene.collection.objects.link(catch_o)
    catch_o.location = (0.0, -2.5, 1.5)

    return {"sun": sun_o, "rim": rim_o, "catch": catch_o, "bg": bg, "ramp": ramp}


def _build_park_tree(name: str, parent, loc, scale_v: float, m_bark, m_leaf_sun, m_leaf_deep, rng):
    tr = make_obj(name, None, parent, loc=loc, scale=(scale_v, scale_v, scale_v))
    make_tube(
        f"{name}_Trunk",
        m_bark,
        [(0, 0, 0), (0.04, 0.02, 0.95), (-0.05, 0.04, 1.95), (0.06, -0.02, 2.75)],
        [(0.24, 0.22), (0.17, 0.16), (0.12, 0.11), (0.07, 0.07)],
        parent=tr,
        segs=14,
        organic_jitter=0.06,
        seed=int(rng.integers(1, 999)),
    )
    # Sculpted multi-lobe organic foliage clusters (varied tone & rough bump — cinema stop-motion style!)
    crown_pts = [
        (0.0, 0.0, 3.05, 1.05, 0.98, 0.82, True),
        (-0.78, 0.15, 2.75, 0.78, 0.72, 0.65, False),
        (0.82, -0.10, 2.82, 0.82, 0.76, 0.68, True),
        (0.10, 0.65, 2.68, 0.76, 0.70, 0.62, False),
        (-0.32, -0.58, 2.95, 0.72, 0.68, 0.60, True),
        (0.45, 0.42, 3.42, 0.74, 0.70, 0.64, True),
    ]
    for ci, (cx, cy, cz, sx, sy, sz, is_sun) in enumerate(crown_pts):
        make_sphere(
            f"{name}_Canopy_{ci}",
            m_leaf_sun if is_sun else m_leaf_deep,
            tr,
            loc=(cx, cy, cz),
            scale=(sx, sy, sz),
            segs=16,
            rings=12,
        )
    return tr


def _build_park_bench(name: str, parent, loc, rot_z: float, m_wood, m_iron):
    bench = make_obj(name, None, parent, loc=loc, rot=(0, 0, rot_z))
    # Iron side frames & legs
    for sx in (-0.52, 0.52):
        _make_box(f"{name}_LegF_{sx}", m_iron, bench, loc=(sx, -0.18, 0.16), size=(0.04, 0.04, 0.32), bevel=0.005)
        _make_box(f"{name}_LegB_{sx}", m_iron, bench, loc=(sx, 0.18, 0.34), size=(0.04, 0.04, 0.68), bevel=0.005)
        _make_box(f"{name}_Arm_{sx}", m_iron, bench, loc=(sx, 0.0, 0.44), size=(0.045, 0.42, 0.035), bevel=0.006)
    # Warm cedar seat & backrest slats
    for si, sy in enumerate((-0.14, -0.02, 0.10)):
        _make_box(f"{name}_Seat_{si}", m_wood, bench, loc=(0.0, sy, 0.32), size=(1.22, 0.10, 0.028), bevel=0.006)
    for bi, bz in enumerate((0.46, 0.58, 0.70)):
        _make_box(f"{name}_Back_{bi}", m_wood, bench, loc=(0.0, 0.18, bz), rot=(0.14, 0, 0), size=(1.22, 0.028, 0.095), bevel=0.006)
    return bench


def _build_fountain(parent, loc=(-1.2, 0.32, 0.0)):
    """Classical Octagonal Marble Fountain + articulated Verdigris-Bronze Dolphin Sculpture + Geyser FX."""
    f_root = make_obj("Park_Fountain", None, parent, loc=loc)
    m_marble = make_pbr_mat("Fountain_Marble", "E8E0D2", rough=0.36, coat=0.22, noise_scale=12.0, noise_amp=0.10, bump_strength=0.10)
    m_bronze = make_pbr_mat("Fountain_Bronze", "3E7A6A", rough=0.34, coat=0.35, noise_scale=22.0, noise_amp=0.18, bump_strength=0.16)
    m_bronze.node_tree.nodes.get("Principled BSDF").inputs["Metallic"].default_value = 0.68
    m_water = _make_water_mat("Fountain_PoolWater", "28A9C2", rough=0.03, bump_scale=16.0, bump_strength=0.09)
    m_foam = make_pbr_mat("Fountain_WhiteFoam", "F2FBFF", rough=0.14, coat=0.85, sss=0.45, emit=0.28, emit_hex="E6F8FF")

    # Octagonal stone curb wall & stepped plinth
    _make_cyl("Fountain_BaseStep", m_marble, f_root, loc=(0, 0, 0.05), r1=1.24, r2=1.20, depth=0.10, segs=8)
    _make_cyl("Fountain_RimOuter", m_marble, f_root, loc=(0, 0, 0.24), r1=1.12, r2=1.14, depth=0.34, segs=8)
    _make_cyl("Fountain_WaterDisc", m_water, f_root, loc=(0, 0, 0.36), r1=0.98, r2=0.98, depth=0.04, segs=24)
    _make_torus("Fountain_RimLip", m_marble, f_root, loc=(0, 0, 0.41), major_r=1.05, minor_r=0.075, segs=8)

    # Central stone pedestal
    _make_cyl("Fountain_Pedestal", m_marble, f_root, loc=(0, 0, 0.56), r1=0.28, r2=0.22, depth=0.42, segs=16)

    # Articulated Bronze Dolphin / Swan Sculpture (tilts dramatically when Curly hits it!)
    sculp_piv = make_obj("Fountain_Sculpture_Pivot", None, f_root, loc=(0, 0, 0.76))
    make_loft(
        "Fountain_Bowl",
        m_marble,
        [(0.0, 0.16, 0.16, 0, 0), (0.08, 0.42, 0.42, 0, 0), (0.14, 0.46, 0.46, 0, 0), (0.16, 0.40, 0.40, 0, 0)],
        parent=sculp_piv,
        segs=24,
    )
    # Graceful curved bronze dolphin leaping out of the bowl!
    make_tube(
        "Fountain_BronzeDolphin",
        m_bronze,
        [(0.0, 0.0, 0.12), (-0.12, -0.02, 0.34), (-0.06, 0.0, 0.62), (0.10, 0.0, 0.78), (0.20, 0.0, 0.66)],
        [(0.11, 0.11), (0.12, 0.11), (0.095, 0.09), (0.075, 0.075), (0.032, 0.030)],
        parent=sculp_piv,
        segs=18,
    )
    # Sculpted tail fluke & side fins
    make_sphere("Fountain_DolphinFin_L", m_bronze, sculp_piv, loc=(-0.08, -0.11, 0.46), scale=(0.04, 0.12, 0.08), rot=(0.4, 0.2, 0.3))
    make_sphere("Fountain_DolphinFin_R", m_bronze, sculp_piv, loc=(-0.08, 0.11, 0.46), scale=(0.04, 0.12, 0.08), rot=(-0.4, 0.2, -0.3))
    make_sphere("Fountain_DolphinFluke", m_bronze, sculp_piv, loc=(0.0, 0.0, 0.16), scale=(0.18, 0.14, 0.04), rot=(0.0, 0.3, 0.0))

    # Pressurized High-Velocity Geyser Plume (scales up from 0 -> 3.2m on impact!)
    geyser = make_obj("Fountain_Geyser_Root", None, sculp_piv, loc=(0.16, 0.0, 0.72))
    make_loft(
        "Fountain_Geyser_Core",
        m_foam,
        [(0.0, 0.04, 0.04, 0, 0), (0.6, 0.11, 0.11, 0, 0), (1.5, 0.17, 0.17, 0, 0), (2.4, 0.26, 0.26, 0, 0), (2.8, 0.08, 0.08, 0, 0)],
        parent=geyser,
        segs=20,
    )
    geyser.scale = (0.0001, 0.0001, 0.0001)

    # 28 dynamic sparkling fountain water spray droplets
    spray_drops = []
    for k in range(28):
        d = make_sphere(f"Fountain_Drop_{k:02d}", m_foam, parent, loc=(0, 0, -10.0), scale=(0.04, 0.04, 0.04), segs=10, rings=8)
        spray_drops.append(d)

    return {"root": f_root, "sculpture": sculp_piv, "geyser": geyser, "drops": spray_drops}


def _build_vending_machine(parent, loc=(3.3, 0.78, 0.0)):
    """Retro Cherry-Red Park Vending Machine + 32 individually physics-animated metallic soda cans!"""
    # Pivot at bottom-rear corner so toppling backward/sideways looks heavy & grounded!
    vm_piv = make_obj("Park_Vending_Pivot", None, parent, loc=(loc[0], loc[1] + 0.32, 0.0), rot=(0, 0, -0.18))
    vm = make_obj("Park_Vending_Body", None, vm_piv, loc=(0.0, -0.32, 0.0))

    m_red = make_pbr_mat("VM_CherryRed", "C92226", rough=0.22, coat=0.72, coat_rough=0.06, noise_scale=18.0, noise_amp=0.05)
    m_cream = make_pbr_mat("VM_VintageCream", "F4EAD5", rough=0.30, coat=0.40)
    m_dark = make_pbr_mat("VM_InteriorDark", "1F2B34", rough=0.50, emit=0.35, emit_hex="DDEEFF")
    m_chrome = make_pbr_mat("VM_Chrome", "DCE2E8", rough=0.14, coat=0.8)
    m_chrome.node_tree.nodes.get("Principled BSDF").inputs["Metallic"].default_value = 0.90
    m_marquee = make_pbr_mat("VM_MarqueeGlow", "FFF3CE", rough=0.20, emit=2.6, emit_hex="FFE4A0")
    m_glass = _make_glass_mat("VM_WindowGlass", "F2FBFF", rough=0.03, reflect=0.12)

    # Recessed showcase cavity BACKPLATE (sits cleanly BEHIND the stocked shelves & 12 cans at y=-0.22!)
    _make_box("VM_Cavity", m_dark, vm, loc=(-0.09, -0.12, 0.90), size=(0.56, 0.04, 0.76), bevel=0.01)
    # Recessed showcase side/top/bottom dark trim framing the glass window
    _make_box("VM_FrameL", m_dark, vm, loc=(-0.38, -0.21, 0.90), size=(0.03, 0.16, 0.78), bevel=0.004)
    _make_box("VM_FrameR", m_dark, vm, loc=(0.20, -0.21, 0.90), size=(0.03, 0.16, 0.78), bevel=0.004)
    # Main cabinet shell sits cleanly behind the open showcase cavity (y = +0.10, depth = 0.44 -> front face at -0.12!)
    _make_box("VM_CabinetBack", m_red, vm, loc=(0.0, 0.12, 0.78), size=(0.90, 0.44, 1.52), bevel=0.035)
    _make_box("VM_CabinetBot", m_red, vm, loc=(0.0, -0.02, 0.27), size=(0.90, 0.56, 0.50), bevel=0.025)
    _make_box("VM_CabinetTop", m_red, vm, loc=(0.0, -0.02, 1.40), size=(0.90, 0.56, 0.28), bevel=0.025)
    _make_box("VM_CabinetRight", m_red, vm, loc=(0.33, -0.02, 0.90), size=(0.24, 0.56, 0.78), bevel=0.02)
    _make_box("VM_CabinetLeft", m_red, vm, loc=(-0.41, -0.02, 0.90), size=(0.08, 0.56, 0.78), bevel=0.015)
    # Glowing vintage top marquee header + retro acorn badge stripes!
    _make_box("VM_Marquee", m_marquee, vm, loc=(0.0, -0.26, 1.40), size=(0.76, 0.05, 0.16), bevel=0.012)
    _make_box("VM_MarqueeStripe", m_red, vm, loc=(0.0, -0.288, 1.40), size=(0.66, 0.012, 0.045), bevel=0.004)
    make_sphere("VM_MarqueeDot", m_marquee, vm, loc=(0.0, -0.296, 1.40), scale=(0.055, 0.012, 0.055), segs=16, rings=10)
    # Cream side trim & coin panel
    _make_box("VM_CoinPanel", m_cream, vm, loc=(0.30, -0.27, 0.88), size=(0.16, 0.04, 0.68), bevel=0.01)
    # Colorful glowing selection buttons
    btn_colors = ["E83630", "2A8CE8", "34B860", "F59B1A"]
    can_mats = [_make_metal_can_mat(f"SodaCan_Mat_{i}", hc) for i, hc in enumerate(btn_colors)]
    for bi, mat_c in enumerate(can_mats):
        _make_box(f"VM_Btn_{bi}", mat_c, vm, loc=(0.30, -0.295, 1.04 - bi * 0.09), size=(0.08, 0.025, 0.045), bevel=0.005)
    # Chrome dispenser chute at bottom
    _make_box("VM_ChuteFrame", m_chrome, vm, loc=(-0.04, -0.26, 0.28), size=(0.64, 0.08, 0.24), bevel=0.012)
    _make_box("VM_ChuteHole", m_dark, vm, loc=(-0.04, -0.285, 0.28), size=(0.54, 0.05, 0.16), bevel=0.008)
    # Shelves + static display cans inside window
    for si, sz in enumerate((0.64, 0.88, 1.12)):
        _make_box(f"VM_Shelf_{si}", m_chrome, vm, loc=(-0.09, -0.22, sz - 0.06), size=(0.54, 0.12, 0.018), bevel=0.003)
        for ci in range(4):
            _make_cyl(
                f"VM_DisplayCan_{si}_{ci}",
                can_mats[(si + ci) % 4],
                vm,
                loc=(-0.27 + ci * 0.12, -0.22, sz),
                r1=0.036,
                r2=0.036,
                depth=0.11,
                segs=14,
            )
    # Front clear glass pane
    _make_box("VM_Glass", m_glass, vm, loc=(-0.09, -0.285, 0.90), size=(0.56, 0.012, 0.76), bevel=0.002)

    # 32 individually physics-animated metallic soda cans (hidden inside chute until T_SODA_SPILL!)
    cans = []
    for k in range(32):
        c_root = make_obj(f"SodaCan_{k:02d}", None, parent, loc=(loc[0], loc[1], -10.0))
        _make_cyl(f"SodaCan_Body_{k:02d}", can_mats[k % 4], c_root, loc=(0, 0, 0), r1=0.038, r2=0.038, depth=0.122, segs=14)
        _make_cyl(f"SodaCan_Top_{k:02d}", m_chrome, c_root, loc=(0, 0, 0.061), r1=0.035, r2=0.035, depth=0.006, segs=14)
        cans.append(c_root)

    return {"pivot": vm_piv, "body": vm, "cans": cans}


def _build_pier_and_lake(parent):
    """Upturned wooden lakeside pier ski-jump ramp + shimmering park lake + Mega Splash FX + bubbles."""
    m_plank = make_pbr_mat("Pier_CedarWood", "7A4B2A", rough=0.68, noise_scale=28.0, noise_amp=0.18, bump_strength=0.28)
    m_post = make_pbr_mat("Pier_DarkPost", "4B2D18", rough=0.76, noise_scale=22.0, noise_amp=0.18, bump_strength=0.30)
    m_lake = _make_water_mat("Park_LakeWater", "167B94", rough=0.035, bump_scale=6.5, bump_strength=0.10)
    m_foam = make_pbr_mat("Lake_SplashFoam", "F5FCFF", rough=0.12, coat=0.85, sss=0.50, emit=0.30, emit_hex="E6FAFF")
    m_bubble = _make_glass_mat("Lake_BubbleGlass", "D8F6FF", rough=0.02, reflect=0.26)
    m_reed = make_pbr_mat("Lake_ReedGreen", "2F6E2E", rough=0.55, sss=0.25)
    m_cattail = make_pbr_mat("Lake_CattailBrown", "593118", rough=0.85)
    m_lily = make_pbr_mat("Lake_LilyPad", "2A7D38", rough=0.40, coat=0.25, sss=0.32)
    m_lotus = make_pbr_mat("Lake_LotusPink", "F792B4", rough=0.32, sss=0.45)

    # Pier ramp at x = +5.9 .. +7.5, angling up +12 deg so Curly launches gloriously over the lake!
    pier = make_obj("Park_PierRamp", None, parent, loc=(5.95, 0.0, 0.02))
    ramp_ang = -math.radians(12.5)  # negative Y rotation tilts +X upward!
    for i in range(11):
        px = i * 0.145
        pz = px * math.tan(math.radians(12.5))
        _make_box(f"Pier_Plank_{i:02d}", m_plank, pier, loc=(px, 0.0, pz), rot=(0, ramp_ang, 0), size=(0.128, 1.55, 0.045), bevel=0.008)
    for sx in (0.15, 0.85, 1.45):
        for sy in (-0.72, 0.72):
            _make_cyl(f"Pier_Post_{sx:.1f}_{sy:.1f}", m_post, pier, loc=(sx, sy, 0.05), r1=0.058, r2=0.054, depth=0.78, segs=12)

    # Shimmering Lake Surface (x = 6.8 .. 26.0, z = -0.18)
    lake_plane = _make_box("Park_LakeSurface", m_lake, parent, loc=(16.5, 0.0, -0.22), size=(20.0, 22.0, 0.08), bevel=0.0)
    # Stone shoreline bank slope
    m_shore = make_pbr_mat("Lake_ShoreStone", "8C8474", rough=0.78, noise_scale=16.0, noise_amp=0.22, bump_strength=0.35)
    _make_box("Lake_ShoreWall", m_shore, parent, loc=(6.72, 0.0, -0.16), rot=(0, 0.25, 0), size=(0.55, 22.0, 0.42), bevel=0.04)

    # Lakeside cattail reeds & floating lily pads for Pixar foreground/background storytelling
    for ri, (rx, ry, rz_s) in enumerate([
        (6.95, 1.35, 1.0), (7.15, 1.52, 0.85), (7.35, 1.25, 1.1),
        (7.05, -1.35, 0.95), (7.28, -1.55, 1.15), (6.90, -1.65, 0.80),
        (8.8, 2.2, 1.0), (9.2, 2.45, 1.15), (10.5, 2.8, 0.95),
    ]):
        _make_cyl(f"Reed_Stem_{ri}", m_reed, parent, loc=(rx, ry, 0.22 * rz_s), rot=(0.08, -0.06, ri), r1=0.012, r2=0.008, depth=0.95 * rz_s, segs=8)
        _make_cyl(f"Reed_Head_{ri}", m_cattail, parent, loc=(rx - 0.03, ry - 0.04, 0.56 * rz_s), rot=(0.08, -0.06, ri), r1=0.025, r2=0.022, depth=0.18, segs=10)

    for li, (lx, ly, lr, has_lotus) in enumerate([
        (8.2, 1.25, 0.24, True), (8.65, 1.55, 0.19, False), (7.85, -1.35, 0.22, True),
        (9.6, 1.85, 0.26, False), (10.2, -1.65, 0.23, True), (11.1, 0.95, 0.21, False),
    ]):
        _make_cyl(f"LilyPad_{li}", m_lily, parent, loc=(lx, ly, -0.172), r1=lr, r2=lr, depth=0.015, segs=18)
        if has_lotus:
            for pk in range(6):
                ang = pk * TAU / 6
                make_sphere(
                    f"Lotus_{li}_{pk}",
                    m_lotus,
                    parent,
                    loc=(lx + 0.04 * cos(ang), ly + 0.04 * sin(ang), -0.145),
                    scale=(0.028, 0.055, 0.022),
                    rot=(0.4, 0, ang + pi / 2),
                    segs=10,
                    rings=8,
                )

    # Mega Splash Crown + Central Column (anchored at splash center (9.65, 0.0, -0.18))
    splash_root = make_obj("Lake_MegaSplash", None, parent, loc=(9.65, 0.0, -0.18))
    splash_col = make_loft(
        "Lake_SplashColumn",
        m_foam,
        [(0.0, 0.42, 0.42, 0, 0), (0.55, 0.30, 0.30, 0, 0), (1.35, 0.36, 0.36, 0, 0), (2.15, 0.52, 0.52, 0, 0), (2.45, 0.18, 0.18, 0, 0)],
        parent=splash_root,
        segs=20,
    )
    crown = make_obj("Lake_SplashCrown", None, splash_root)
    for k in range(12):
        ang = k * TAU / 12
        make_loft(
            f"SplashPetal_{k:02d}",
            m_foam,
            [(0.0, 0.12, 0.08, 0, 0), (0.35, 0.10, 0.06, 0.16, 0), (0.78, 0.06, 0.04, 0.42, 0), (1.05, 0.02, 0.02, 0.58, 0)],
            parent=crown,
            loc=(0.28 * cos(ang), 0.28 * sin(ang), 0.0),
            rot=(0.0, 0.0, ang),
            segs=10,
        )
    splash_root.scale = (0.0001, 0.0001, 0.0001)

    # 3 expanding concentric surface ripple rings
    ripples = []
    for k in range(3):
        rp = _make_torus(f"Lake_Ripple_{k}", m_foam, parent, loc=(9.65, 0.0, -0.168), major_r=0.45, minor_r=0.024, segs=36)
        rp.scale = (0.0001, 0.0001, 0.0001)
        ripples.append(rp)

    # 36 airborne splash droplets
    splash_drops = [
        make_sphere(f"Lake_Drop_{k:02d}", m_foam, parent, loc=(9.65, 0.0, -10.0), scale=(0.055, 0.055, 0.055), segs=10, rings=8)
        for k in range(36)
    ]

    # 14 rising clear air bubbles (for acorn sinking & Curly emerging!)
    bubbles = [
        make_sphere(f"Lake_Bubble_{k:02d}", m_bubble, parent, loc=(9.65, 0.0, -10.0), scale=(0.032, 0.032, 0.032), segs=12, rings=8)
        for k in range(14)
    ]

    return {
        "pier": pier,
        "lake": lake_plane,
        "splash_root": splash_root,
        "splash_col": splash_col,
        "crown": crown,
        "ripples": ripples,
        "splash_drops": splash_drops,
        "bubbles": bubbles,
    }


def build_sunny_yellow_cap(parent) -> dict:
    """Sculpted Sunny Yellow Cap (小黄帽) with curved visor brim & interior water-bowl for the Goldfish finale!"""
    cap_root = make_obj("SunnyYellowCap_Root", None, parent, loc=(0, 0, -10.0))
    m_yellow = make_pbr_mat(
        "YellowCap_Cotton", "FFCB1F", rough=0.62, sheen=0.65, sheen_hex="FFF08A", noise_scale=75.0, noise_amp=0.08, bump_strength=0.06
    )
    m_trim = make_pbr_mat("YellowCap_RedButton", "E03A24", rough=0.35, coat=0.35)
    m_inside = make_pbr_mat("YellowCap_Lining", "D69E14", rough=0.72)
    m_cap_water = _make_water_mat("YellowCap_Water", "35C4DC", rough=0.02, bump_scale=24.0, bump_strength=0.08)

    # Hollowed dome crown (open bottom so when flipped upside-down in Act 6 it's a true water bowl!)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=1.0)
    # Remove bottom hemisphere to make a real cap shell
    to_del = [v for v in bm.verts if v.co.z < -0.08]
    bmesh.ops.delete(bm, geom=to_del, context="VERTS")
    bmesh.ops.scale(bm, vec=(0.112, 0.116, 0.084), verts=bm.verts)
    me = b.data.meshes.new("YellowCap_Dome_Me")
    bm.to_mesh(me)
    bm.free()
    set_smooth(me)
    dome = make_obj("YellowCap_Dome", me, cap_root, loc=(0.0, 0.0, 0.0))
    assign_mat(dome, m_yellow)
    mod = dome.modifiers.new("Solidify", "SOLIDIFY")
    mod.thickness = 0.008
    mod.offset = -1.0

    # Cute stitched rim band & top red button
    _make_torus("YellowCap_Band", m_inside, cap_root, loc=(0.0, 0.0, -0.004), major_r=0.111, minor_r=0.009, segs=28)
    make_sphere("YellowCap_TopBtn", m_trim, cap_root, loc=(0.0, 0.0, 0.086), scale=(0.015, 0.015, 0.008), segs=14, rings=10)

    # Curved front baseball visor brim (-Y is Curly's front face!)
    make_sphere(
        "YellowCap_Visor",
        m_yellow,
        cap_root,
        loc=(0.0, -0.105, -0.005),
        rot=(0.18, 0.0, 0.0),
        scale=(0.095, 0.082, 0.010),
        segs=24,
        rings=10,
    )

    # Shimmering interior water surface (visible when flipped upside-down holding the Goldfish!)
    cap_water = _make_cyl("YellowCap_WaterPool", m_cap_water, cap_root, loc=(0.0, 0.0, 0.022), r1=0.096, r2=0.096, depth=0.012, segs=24)
    cap_water.scale = (0.0001, 0.0001, 0.0001)

    return {"root": cap_root, "dome": dome, "water": cap_water}


def build_goldfish(parent) -> dict:
    """Adorable glossy tangerine-gold live Goldfish (活蹦乱跳小金鱼) with articulated wiggling ribbon tail!"""
    fish_root = make_obj("HeroGoldfish_Root", None, parent, loc=(0, 0, -10.0))
    m_body = make_pbr_mat("Goldfish_Body", "FF6E1A", rough=0.12, coat=0.92, coat_rough=0.03, sss=0.35, noise_scale=35.0, noise_amp=0.10)
    m_fin = make_pbr_mat("Goldfish_RibbonFin", "FFB833", rough=0.18, coat=0.60, sss=0.65)
    m_white = make_pbr_mat("Goldfish_Sclera", "FFFDF8", rough=0.12, coat=0.8)
    m_pupil = make_pbr_mat("Goldfish_Pupil", "07090D", rough=0.02, coat=1.0)
    m_bub = _make_glass_mat("Goldfish_MiniBubble", "E8FAFF", rough=0.02, reflect=0.28)

    # Plump glossy tear-drop goldfish body (+Y = tail, -Y = nose/head)
    make_loft(
        "Goldfish_Torso",
        m_body,
        [
            (-0.048, 0.005, 0.006, 0, 0),
            (-0.032, 0.020, 0.025, 0, 0),
            (-0.006, 0.027, 0.034, 0, 0),
            (0.022,  0.021, 0.028, 0, 0),
            (0.046,  0.009, 0.012, 0, 0),
        ],
        parent=fish_root,
        rot=(pi / 2, 0.0, 0.0),  # loft Z maps along +Y (head at -Y, tail at +Y!)
        segs=24,
    )
    # Flowing dorsal fin & side pectoral fins
    make_sphere("Goldfish_Dorsal", m_fin, fish_root, loc=(0.0, 0.006, 0.034), rot=(-0.35, 0, 0), scale=(0.005, 0.026, 0.018), segs=14, rings=10)
    for side, sx in (("L", -1.0), ("R", 1.0)):
        make_sphere(f"Goldfish_Pec_{side}", m_fin, fish_root, loc=(sx * 0.026, -0.006, -0.012), rot=(0.2, sx * 0.65, sx * 0.35), scale=(0.016, 0.014, 0.004), segs=12, rings=8)
        # Big bright expressive goldfish eyes!
        make_sphere(f"Goldfish_EyeW_{side}", m_white, fish_root, loc=(sx * 0.019, -0.026, 0.010), scale=(0.010, 0.011, 0.011), segs=16, rings=12)
        make_sphere(f"Goldfish_EyeP_{side}", m_pupil, fish_root, loc=(sx * 0.024, -0.031, 0.011), scale=(0.006, 0.007, 0.007), segs=14, rings=10)
    # Cute little "o" kissing lips!
    _make_torus("Goldfish_Lips", m_fin, fish_root, loc=(0.0, -0.048, -0.002), rot=(pi / 2, 0, 0), major_r=0.006, minor_r=0.003, segs=16)

    # Articulated flowing double-ribbon fantail (wiggles rapidly!)
    tail_piv = make_obj("Goldfish_Tail_Pivot", None, fish_root, loc=(0.0, 0.045, 0.0))
    make_sphere("Goldfish_TailTop", m_fin, tail_piv, loc=(0.0, 0.028, 0.014), rot=(0.45, 0, 0), scale=(0.006, 0.034, 0.018), segs=14, rings=10)
    make_sphere("Goldfish_TailBot", m_fin, tail_piv, loc=(0.0, 0.026, -0.014), rot=(-0.45, 0, 0), scale=(0.006, 0.032, 0.016), segs=14, rings=10)

    # 5 tiny sparkling bubbles popping from the Goldfish!
    fish_bubbles = [
        make_sphere(f"Goldfish_Bub_{k}", m_bub, parent, loc=(0, 0, -10.0), scale=(0.012, 0.012, 0.012), segs=10, rings=8)
        for k in range(5)
    ]

    return {"root": fish_root, "tail": tail_piv, "bubbles": fish_bubbles}


def build_city_park_stage(ctx: dict, seed: int = 77) -> dict:
    """Build the entire cohesive 16:9 Sunlit City Park world + Giant Acorn + Yellow Cap + Goldfish."""
    lights = setup_park_lighting(ctx)
    rng = np.random.default_rng(seed)
    root = make_obj("CityPark_CinemaStage")

    m_grass = make_pbr_mat("Park_LawnGrass", "3D8A34", rough=0.86, sheen=0.35, sheen_hex="78C756", noise_scale=18.0, noise_amp=0.18, bump_strength=0.22)
    m_road = make_pbr_mat("Park_CobblePath", "D4C4A4", rough=0.72, noise_scale=24.0, noise_amp=0.14, bump_strength=0.20)
    m_curb = make_pbr_mat("Park_CurbStone", "B5AA96", rough=0.68, noise_scale=16.0, noise_amp=0.12, bump_strength=0.16)
    m_bark = make_ancient_bark_mat("Park_OakBark")
    m_leaf_sun = make_pbr_mat("Park_LeafSun", "4D9C38", rough=0.52, sss=0.35, noise_scale=14.0, noise_amp=0.18, bump_strength=0.24)
    m_leaf_deep = make_pbr_mat("Park_LeafDeep", "23632C", rough=0.58, sss=0.22, noise_scale=14.0, noise_amp=0.16, bump_strength=0.24)
    m_autumn = make_pbr_mat("Park_LeafGold", "D98A2B", rough=0.54, sss=0.32, noise_scale=14.0, noise_amp=0.16, bump_strength=0.22)
    m_wood = make_pbr_mat("Park_BenchCedar", "8C522B", rough=0.58, noise_scale=24.0, noise_amp=0.16, bump_strength=0.18)
    m_iron = make_pbr_mat("Park_CastIron", "1E292B", rough=0.42, coat=0.25)
    m_iron.node_tree.nodes.get("Principled BSDF").inputs["Metallic"].default_value = 0.78
    m_lamp_glow = make_pbr_mat("Park_LampGlass", "FFF1C2", rough=0.15, emit=3.2, emit_hex="FFE39E")
    m_hill = make_pbr_mat("Park_FarHill", "3B7A46", rough=0.90, noise_scale=6.0, noise_amp=0.12)
    m_city_a = make_pbr_mat("Park_CityWarm", "DFC9AE", rough=0.78)
    m_city_b = make_pbr_mat("Park_CitySage", "B8C7BD", rough=0.78)
    m_roof = make_pbr_mat("Park_CityRoof", "A6543A", rough=0.74)

    # 1. Ground: Lush emerald park lawn + cobblestone main boulevard (x = -12 .. +6.8)
    _make_box("Park_Lawn", m_grass, root, loc=(-2.6, 0.0, -0.10), size=(19.0, 24.0, 0.20), bevel=0.0)
    _make_box("Park_Boulevard", m_road, root, loc=(-1.2, 0.0, -0.008), size=(16.0, 2.25, 0.024), bevel=0.006)
    # Stone curbstones framing north (+Y) and south (-Y) edges of boulevard
    _make_box("Park_Curb_N", m_curb, root, loc=(-1.2, 1.18, 0.032), size=(16.0, 0.14, 0.075), bevel=0.012)
    _make_box("Park_Curb_S", m_curb, root, loc=(-1.2, -1.18, 0.032), size=(16.0, 0.14, 0.075), bevel=0.012)

    # 2. Great Oak Tree & Crash Bush at x = -6.8 (Start Zone — lower profile so Curly reads clearly!)
    _build_park_tree("Park_GreatOak", root, (-7.4, 1.35, 0.0), 1.45, m_bark, m_leaf_sun, m_leaf_deep, rng)
    bush_root = make_obj("Park_CrashBush", None, root, loc=(-6.5, 0.30, 0.0))
    for bi, (bx, by, bz, sx, sy, sz) in enumerate([
        (-0.28, 0.18, 0.18, 0.44, 0.36, 0.24),
        (0.28, 0.20, 0.16, 0.40, 0.34, 0.22),
        (0.0, 0.38, 0.25, 0.48, 0.38, 0.28),
        (-0.42, 0.05, 0.14, 0.32, 0.30, 0.18),
    ]):
        make_sphere(f"CrashBush_{bi}", m_leaf_deep if bi % 2 == 0 else m_leaf_sun, bush_root, loc=(bx, by, bz), scale=(sx, sy, sz), segs=14, rings=10)

    # Dynamic burst oak leaves for bush crash & speed gusts
    leaf_me = _make_oak_leaf_mesh("Park_BurstLeafMesh")
    burst_leaves = []
    for k in range(18):
        lf = make_obj(f"Park_BurstLeaf_{k:02d}", leaf_me, root, loc=(-6.5, 0.0, -10.0), scale=(1.15, 1.15, 1.15))
        assign_mat(lf, m_leaf_sun if k % 3 != 0 else m_autumn)
        burst_leaves.append(lf)

    # 3. Park Trees, Vintage Lamp Posts, Benches & Distant Rolling Hills + European Skyline!
    tree_specs = [
        (-5.2, 3.6, 1.05, False), (-2.8, 4.4, 1.18, True), (0.8, 4.0, 1.10, False),
        (4.5, 4.3, 1.22, True), (6.4, 3.8, 0.98, False), (-8.5, -3.5, 1.15, False),
        (-3.6, -4.2, 1.02, True), (1.8, -4.4, 1.08, False), (5.5, -3.8, 0.96, True),
        (-0.5, 8.2, 1.40, False), (3.8, 8.6, 1.35, True), (8.2, 7.2, 1.25, False),
    ]
    for ti, (tx, ty, ts, is_gold) in enumerate(tree_specs):
        _build_park_tree(
            f"Park_Tree_{ti:02d}",
            root,
            (tx, ty, 0.0),
            ts,
            m_bark,
            m_autumn if is_gold else m_leaf_sun,
            m_leaf_deep,
            rng,
        )

    # Vintage cast-iron boulevard lamp posts
    for li, lx in enumerate((-4.6, 0.9, 5.2)):
        lp = make_obj(f"Park_Lamp_{li}", None, root, loc=(lx, 1.48, 0.0))
        _make_cyl(f"Lamp_Base_{li}", m_iron, lp, loc=(0, 0, 0.25), r1=0.11, r2=0.07, depth=0.50, segs=12)
        _make_cyl(f"Lamp_Pole_{li}", m_iron, lp, loc=(0, 0, 1.35), r1=0.045, r2=0.032, depth=2.0, segs=12)
        make_sphere(f"Lamp_Bulb_{li}", m_lamp_glow, lp, loc=(0, 0, 2.45), scale=(0.14, 0.14, 0.18), segs=14, rings=10)
        _make_cyl(f"Lamp_Cap_{li}", m_iron, lp, loc=(0, 0, 2.64), r1=0.18, r2=0.02, depth=0.12, segs=12)

    # Mo's Fountain Bench + Lakeside Finale Bench (so Mo gets two natural park benches!)
    _build_park_bench("Park_Bench_Fountain", root, loc=(-1.45, 1.88, 0.0), rot_z=0.12, m_wood=m_wood, m_iron=m_iron)
    _build_park_bench("Park_Bench_Lake", root, loc=(6.35, 1.92, 0.0), rot_z=-0.38, m_wood=m_wood, m_iron=m_iron)

    # Distant rolling green park hills & charming soft pastel city skyline silhouette (depth richness!)
    for hi, (hx, hy, sx, sy, sz) in enumerate([
        (-5.0, 12.5, 9.5, 4.0, 2.4), (5.5, 13.5, 10.5, 4.2, 2.7), (16.0, 14.5, 11.0, 4.5, 2.2),
    ]):
        make_sphere(f"FarHill_{hi}", m_hill, root, loc=(hx, hy, -0.6), scale=(sx, sy, sz), segs=20, rings=12)

    m_win_frame = make_pbr_mat("Park_CityWinFrame", "FAF5E8", rough=0.55)
    m_win_pane = make_pbr_mat("Park_CityWinPane", "4A6D82", rough=0.14, coat=0.75)
    for bi, (bx, by, bw, bh, is_a) in enumerate([
        (-8.0, 17.5, 2.8, 4.8, True), (-4.2, 18.0, 3.2, 5.6, False), (0.2, 18.2, 2.9, 4.4, True),
        (4.5, 18.5, 3.4, 6.0, False), (9.5, 19.0, 3.2, 5.1, True), (14.5, 19.2, 3.5, 4.6, False),
    ]):
        _make_box(f"CityBldg_{bi}", m_city_a if is_a else m_city_b, root, loc=(bx, by, bh * 0.5), size=(bw, 2.2, bh), bevel=0.08)
        _make_box(f"CityRoof_{bi}", m_roof, root, loc=(bx, by, bh + 0.22), size=(bw + 0.16, 2.35, 0.42), bevel=0.06)
        # Charming European apartment windows facing the park!
        for row_i in range(2):
            wz = bh * (0.45 + 0.28 * row_i)
            for col_i in (-0.30, 0.0, 0.30):
                wx = bx + bw * col_i
                _make_box(f"CityWinF_{bi}_{row_i}_{col_i:.1f}", m_win_frame, root, loc=(wx, by - 1.12, wz), size=(0.52, 0.06, 0.72), bevel=0.01)
                _make_box(f"CityWinP_{bi}_{row_i}_{col_i:.1f}", m_win_pane, root, loc=(wx, by - 1.15, wz), size=(0.40, 0.04, 0.58), bevel=0.005)

    # 4. Three Hero Park Landmarks!
    fountain = _build_fountain(root, loc=(-1.2, 0.34, 0.0))
    vending = _build_vending_machine(root, loc=(3.3, 0.82, 0.0))
    lake = _build_pier_and_lake(root)

    # 5. Museum-Grade Giant Acorn wrapped in a centered rolling pivot!
    # At scale_val = 0.84, acorn body radius ~ 0.23m (gloriously oversized boulder!)
    acorn_ball = make_obj("CinemaAcorn_RollPivot", None, root, loc=(-6.5, 0.0, 0.23))
    acorn = CinemaAcorn(loc=(0.0, 0.0, 0.0), scale_val=0.84)
    acorn.root.parent = acorn_ball
    acorn.root.location = (0.0, 0.0, 0.0)
    # Hide unused treetop stem stub & splinters cleanly
    acorn.stem_stub.location = (0.0, 0.0, -40.0)
    acorn.stem_stub.hide_render = True
    for sp in acorn.splinters:
        sp.location = (0.0, 0.0, -40.0)
        sp.hide_render = True
    acorn.sparkle.scale = (0.0001, 0.0001, 0.0001)

    # 6. Hero Story Props: Sunny Yellow Cap & Wiggling Goldfish!
    cap = build_sunny_yellow_cap(root)
    goldfish = build_goldfish(root)

    # 7. Curly sculpted silly-grin smile corners (outside locked character collections!)
    curly = ctx["curly"]
    smiles = []
    for sign in (-1.0, 1.0):
        line = make_tube(
            f"CurlyPark_Smile_{'L' if sign < 0 else 'R'}",
            curly.m_mouth_in,
            [
                (sign * 0.012, -0.151, 0.035),
                (sign * 0.026, -0.146, 0.035),
                (sign * 0.042, -0.132, 0.040),
                (sign * 0.056, -0.128, 0.052),
            ],
            [(0.0022, 0.0022), (0.0032, 0.0032), (0.0030, 0.0030), (0.0010, 0.0010)],
            parent=curly.head_pivot,
            segs=12,
        )
        line.scale = (0.0001, 0.0001, 0.0001)
        smiles.append(line)

    # 8. Curly wet forehead water droplets (for Act 6 wet emerge!)
    m_wet = _make_glass_mat("Curly_WetDrop", "D8F6FF", rough=0.02, reflect=0.30)
    wet_drops = []
    for wi, (wx, wy, wz) in enumerate([(-0.07, -0.11, 0.14), (0.08, -0.10, 0.13), (-0.04, -0.13, 0.08), (0.05, -0.12, 0.06)]):
        wd = make_sphere(f"Curly_WetDrop_{wi}", m_wet, curly.head_pivot, loc=(wx, wy, wz), scale=(0.0001, 0.0001, 0.0001), segs=10, rings=8)
        wet_drops.append(wd)

    return {
        "root": root,
        "lights": lights,
        "bush_root": bush_root,
        "burst_leaves": burst_leaves,
        "fountain": fountain,
        "vending": vending,
        "lake": lake,
        "acorn_ball": acorn_ball,
        "acorn": acorn,
        "cap": cap,
        "goldfish": goldfish,
        "smiles": smiles,
        "wet_drops": wet_drops,
    }
