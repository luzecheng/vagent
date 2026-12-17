"""Movie-Grade 2.0 Treetop World & Museum-Craft Giant Acorn (designed to beat Curly's Photo Studio).

Upgrades over v1 & over Curly's flat studio backdrop:
  1. Exact 6-Light sculptural chiaroscuro rig (`exposure = -1.34`, deep emerald forest ambient `#09211F`,
     narrow dappled warm-gold Key Softbox, intense honey-gold Back/Rim Light illuminating 115k wool hairs,
     Right Pip Rim Light, cool emerald Fill, glowing Canopy Pool Spot, and dedicated Eye Catchlight!).
  2. True 3-Layer Cinematic Forest Depth:
     - Foreground bokeh dark-emerald oak leaves softly framing corners (real cinema depth!)
     - Midground gnarled moss-tufted ancient oak boughs (`make_ancient_bark_mat` + velvety moss)
     - Deep emerald-teal forest background with 260+ individual angled botanical oak leaves & warm golden bokeh orbs
       (ZERO bright lime-green plastic spheres!).
  3. Museum-Grade Hero Giant Acorn:
     - Varnished deep caramel-chestnut shell + 160 tightly-tiled flattened diamond imbricated wood scales + beveled rim collar
     - Subtle studio-grade golden dust motes (NO blocky white cross planks!).
"""

from __future__ import annotations

import math
from math import cos, pi, sin, sqrt
import bpy as b
import bmesh
import numpy as np
from mathutils import Vector as V

from cinema_kit import (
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


def _make_oak_leaf_mesh(name: str):
    """Sculpted lobed botanical oak leaf curved gracefully along its midrib."""
    vs = [
        (0.00, 0.00, 0.00),
        (-0.024, 0.032, 0.007),
        (0.024, 0.032, 0.007),
        (-0.014, 0.056, 0.011),
        (0.014, 0.056, 0.011),
        (-0.038, 0.090, 0.014),
        (0.038, 0.090, 0.014),
        (-0.020, 0.118, 0.011),
        (0.020, 0.118, 0.011),
        (-0.030, 0.148, 0.005),
        (0.030, 0.148, 0.005),
        (0.00, 0.182, -0.008),
        (0.00, 0.062, 0.004),
        (0.00, 0.118, 0.006),
    ]
    fs = [
        (0, 1, 12), (0, 12, 2),
        (1, 3, 12), (2, 12, 4),
        (3, 5, 13, 12), (4, 12, 13, 6),
        (5, 7, 13), (6, 13, 8),
        (7, 9, 11, 13), (8, 13, 11, 10),
    ]
    me = b.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    set_smooth(me)
    me.update()
    return me


def _make_diamond_scale_mesh(name: str):
    """Flattened imbricated diamond wooden scale (replaces round chocolate-drop bumps!)."""
    vs = [
        (0.0, 0.010, -0.022),   # bottom tip overlapping lower row
        (-0.022, 0.002, 0.002),  # left wing
        (0.022, 0.002, 0.002),   # right wing
        (0.0, -0.004, 0.024),    # top root tucked under upper row
        (0.0, 0.014, 0.000),     # raised center ridge
        (0.0, -0.008, 0.000),    # back face center
    ]
    fs = [
        (0, 4, 1), (0, 2, 4), (4, 3, 1), (4, 2, 3),
        (5, 1, 0), (5, 0, 2), (5, 3, 1), (5, 2, 3),
    ]
    me = b.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    set_smooth(me)
    me.update()
    return me


class CinemaAcorn:
    """Museum-grade Giant Acorn: varnished deep caramel chestnut + 160 tiled diamond walnut scales."""

    def __init__(self, loc=(0.08, -0.03, 0.34), scale_val: float = 0.62):
        self.base_loc = V(loc)
        self.root = make_obj("Acorn_Root", None, None, loc=loc, scale=(scale_val, scale_val, scale_val))
        self.m_shell = make_wood_acorn_mat("AcornC_HeroShell_v2")
        self.m_cap = make_pbr_mat("AcornC_CapBase_v2", "3C200C", rough=0.74, noise_scale=38.0, noise_amp=0.18, bump_strength=0.28)
        self.m_scale = make_pbr_mat("AcornC_CapScale_v2", "5A3316", rough=0.62, coat=0.18, noise_scale=32.0, noise_amp=0.14, bump_strength=0.18)
        self.m_rim = make_pbr_mat("AcornC_CapRim_v2", "492710", rough=0.66, coat=0.14, noise_scale=36.0, noise_amp=0.14)
        self.m_stem = make_ancient_bark_mat("AcornC_Stem_v2")
        self.m_mote = make_pbr_mat("AcornC_SparkMote", "FFE49E", rough=0.2, emit=6.5, emit_hex="FFD878")

        self.nut = make_obj("Acorn_Nut", None, self.root)
        # Sculpted tapered glossy acorn body with crisp apical tip
        body = make_loft(
            "Acorn_Body",
            self.m_shell,
            [
                (-0.345, 0.004, 0.004, 0, 0),
                (-0.312, 0.042, 0.042, 0, 0),
                (-0.235, 0.158, 0.158, 0, 0),
                (-0.115, 0.242, 0.242, 0, 0),
                (0.025, 0.262, 0.262, 0, 0),
                (0.135, 0.248, 0.248, 0, 0),
                (0.215, 0.182, 0.182, 0, 0),
            ],
            parent=self.nut,
            segs=40,
        )
        add_subsurf(body, 2)

        # Dark walnut cap dome + sculpted rolled rim collar
        cap_dome = make_sphere("Acorn_CapDome", self.m_cap, self.nut, loc=(0, 0, 0.172), scale=(0.278, 0.278, 0.156), segs=36, rings=20)
        add_subsurf(cap_dome, 1)
        rim_pts = [(0.268 * cos(k * TAU / 40), 0.268 * sin(k * TAU / 40), 0.118) for k in range(41)]
        make_tube("Acorn_CapRim", self.m_rim, rim_pts, [(0.022, 0.018)] * 41, self.nut, segs=12)

        # 160 tightly-tiled flattened diamond wooden scales arranged in botanical Fibonacci rings!
        scale_me = _make_diamond_scale_mesh("Acorn_DiamondScaleUnit")
        golden = pi * (3.0 - sqrt(5.0))
        n_scales = 160
        for k in range(n_scales):
            u = (k + 0.5) / n_scales
            phi = lerp(0.06, pi * 0.45, u)
            th = k * golden
            r_xy = 0.277 * cos(phi)
            z = 0.172 + 0.155 * sin(phi) - 0.026
            sc_f = lerp(1.22, 0.72, u)
            sc_obj = make_obj(
                f"Acorn_Scale_{k}",
                scale_me,
                self.nut,
                loc=(r_xy * cos(th), r_xy * sin(th), z),
                rot=(0.55 * (1.0 - u), 0.0, th + pi / 2),
                scale=(sc_f, sc_f, sc_f),
            )
            assign_mat(sc_obj, self.m_scale)

        # Gnarled woody stem (fractures cleanly at snap_point on BEAT_SNAP!)
        self.stem_lower = make_tube(
            "Acorn_StemLower",
            self.m_stem,
            [(0, 0, 0.305), (0.008, 0, 0.36), (0.015, 0, 0.405)],
            [(0.036, 0.034), (0.028, 0.027), (0.025, 0.024)],
            self.nut,
            segs=14,
            organic_jitter=0.06,
        )
        stub_z = loc[2] + 0.405 * scale_val
        self.snap_point = V((loc[0] + 0.015 * scale_val, loc[1], stub_z))
        self.stem_stub = make_tube(
            "Acorn_StemStub",
            self.m_stem,
            [(self.snap_point.x, self.snap_point.y, stub_z), (self.snap_point.x + 0.025, self.snap_point.y + 0.01, stub_z + 0.095)],
            [(0.016, 0.015), (0.013, 0.013)],
            None,
            segs=14,
            organic_jitter=0.06,
        )

        # Flying wood splinters triggered on BEAT_SNAP
        self.splinters = []
        for k in range(8):
            sp = make_sphere(f"Acorn_Splinter_{k}", self.m_stem, None, loc=(loc[0], loc[1], -10.0), scale=(0.011, 0.004, 0.003), segs=8, rings=6)
            self.splinters.append(sp)

        # Refined pinpoint cinema glint dust around glossy acorn highlight (NO chunky '+' planks!)
        self.sparkle = make_obj("Acorn_Sparkle", None, self.root, loc=(-0.18, -0.22, 0.06), scale=(0.001, 0.001, 0.001))
        for si, (sx, sy, sz, sr) in enumerate([
            (0.0, 0.0, 0.0, 0.010),
            (-0.045, -0.02, 0.055, 0.005),
            (0.035, -0.01, -0.045, 0.0045),
            (-0.025, 0.01, -0.065, 0.004),
            (0.055, -0.02, 0.040, 0.0055),
        ]):
            make_sphere(f"Acorn_SpMote_{si}", self.m_mote, self.sparkle, loc=(sx, sy, sz), scale=(sr, sr, sr), segs=10, rings=8)


def _build_forest_6light_rig():
    """Exact 6-light sculptural chiaroscuro rig inspired by Curly's Photo Studio, tuned for an enchanted sunlit forest."""
    s = b.context.scene
    w = b.data.worlds.new("DeepEmeraldForestWorld")
    s.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = rgb("0C2C2D")  # luminous deep emerald-teal forest ambient
    bg.inputs[1].default_value = 0.24

    def area_light(name, loc, target, energy, sx, sy, hex_col, spread_deg=72.0):
        ld = b.data.lights.new(name, "AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = rgb(hex_col)[:3]
        if hasattr(ld, "spread"):
            ld.spread = math.radians(spread_deg)
        lo = make_obj(name, ld, None, loc=loc)
        lo.rotation_euler = (V(target) - V(loc)).to_track_quat("-Z", "Y").to_euler()
        return lo

    # 1. Warm Dappled Forest Sunbeam Key (front-left high — carves sculptural faces & glossy acorn!)
    key = area_light("Key_Forest_Sunbeam", (-1.15, -1.42, 1.48), (0.04, -0.02, 0.42), 32.0, 0.95, 1.15, "FFE4BA", 62.0)

    # 2. Intense Honey-Gold Back/Rim Light (rear-left high — makes all 115k wool hairs & golden '?' curl GLOW!)
    rim_l = area_light("Rim_Golden_Sun", (-0.98, 1.08, 1.42), (0.02, -0.02, 0.46), 165.0, 0.68, 0.80, "FFAE4A", 54.0)

    # 3. Right Rim Hair Accent (rear-right — cleanly separates Pip's right cheek & curl from dark forest!)
    rim_r = area_light("Rim_Right_Pip", (1.12, 0.88, 1.24), (0.28, -0.03, 0.50), 82.0, 0.62, 0.72, "FFD27A", 58.0)

    # 4. Cool Emerald-Teal Bounce Fill (front-right — keeps shadows colorful & plush, zero black crush)
    fill = area_light("Fill_Emerald_Bounce", (1.42, -1.28, 0.88), (-0.06, -0.02, 0.40), 7.8, 1.5, 1.5, "7ED0DE", 100.0)

    # 5. Deep Forest Clearing Light Pool Spot (luminous sunlit emerald-teal canopy glow!)
    sp = b.data.lights.new("Canopy_Pool_Spot", "SPOT")
    sp.energy = 920.0
    sp.color = rgb("2BB3A0")[:3]
    sp.spot_size = math.radians(62.0)
    sp.spot_blend = 0.80
    sp.shadow_soft_size = 0.30
    pool = make_obj("Canopy_Pool_Spot", sp, None, loc=(0.04, 0.42, 1.45))
    pool.rotation_euler = (V((0.04, 2.35, 0.48)) - pool.location).to_track_quat("-Z", "Y").to_euler()

    # 6. Dedicated Pinpoint Eye Catchlight Bounce (front warm sparkle on glossy corneas!)
    catch = area_light("Eye_Catchlight", (-0.24, -1.22, 0.62), (0.04, -0.02, 0.48), 3.4, 0.20, 0.20, "FFF7E8", 68.0)

    return dict(key=key, rim_l=rim_l, rim_r=rim_r, fill=fill, pool=pool, catch=catch)


def build_treetop_world(rng: np.random.Generator) -> dict:
    """Three-layer theatrical forest treetop (foreground bokeh leaves + mossy gnarled oak + deep emerald forest canopy)."""
    lights = _build_forest_6light_rig()
    root = make_obj("Treetop_World_v2")

    m_bark = make_ancient_bark_mat("OakC_AncientBark")
    m_moss = make_pbr_mat("OakC_VelvetMoss", "183D1B", rough=0.94, sheen=0.45, sheen_hex="366934", noise_scale=78.0, noise_amp=0.28, bump_strength=0.72, bump_dist=0.008)
    m_leaf_sun = make_pbr_mat("OakC_LeafSun_v2", "2F7A2E", rough=0.38, coat=0.30, sss=0.45, noise_scale=18.0, noise_amp=0.16)
    m_leaf_deep = make_pbr_mat("OakC_LeafDeep_v2", "13422B", rough=0.46, coat=0.22, sss=0.26, noise_scale=18.0, noise_amp=0.14)
    m_leaf_fg = make_pbr_mat("OakC_LeafFG_v2", "0C2A21", rough=0.52, sss=0.18)
    m_backdrop = make_pbr_mat("Forest_DeepTealCanopy", "0F464B", rough=0.88, noise_scale=2.2, noise_amp=0.18)
    m_bokeh_sun = make_pbr_mat("Forest_GoldBokehOrb", "FFDE88", rough=0.2, emit=3.6, emit_hex="FFD670")
    m_bungee = make_pbr_mat("OakC_Bungee_v2", "B82924", rough=0.56, sheen=0.40, noise_scale=55.0, noise_amp=0.14, bump_strength=0.16)
    m_mote = make_pbr_mat("OakC_DustMote_v2", "FFE39E", rough=0.3, emit=5.2, emit_hex="FFD87A")

    # LAYER 3 (BACKGROUND): Deep curved emerald-teal forest canvas + distant gnarled silhouettes + warm bokeh orbs!
    make_sphere("Forest_DeepBackdrop", m_backdrop, root, loc=(0.0, 3.6, 0.45), scale=(4.5, 0.8, 3.6), segs=24, rings=16)
    # Distant out-of-focus oak trunks framing left & right background
    make_tube("Bg_Trunk_L", m_bark, [(-1.65, 2.25, -1.2), (-1.45, 2.35, 0.35), (-1.10, 2.50, 1.95)], [(0.24, 0.22), (0.18, 0.17), (0.12, 0.11)], root, segs=14, organic_jitter=0.07, seed=1)
    make_tube("Bg_Trunk_R", m_bark, [(1.75, 2.40, -1.2), (1.42, 2.52, 0.40), (1.05, 2.65, 2.05)], [(0.26, 0.24), (0.19, 0.18), (0.12, 0.11)], root, segs=14, organic_jitter=0.07, seed=2)
    make_tube("Bg_Limb_Cross", m_bark, [(-1.45, 2.35, 0.65), (-0.40, 2.55, 0.92), (0.85, 2.60, 0.78)], [(0.11, 0.10), (0.075, 0.07), (0.05, 0.048)], root, segs=12, organic_jitter=0.08, seed=3)

    # Soft distant sunlit canopy bokeh orbs (cinematic golden depth circles through distant leaves!)
    for bi, (bx, by, bz, br) in enumerate([
        (-0.85, 2.85, 0.95, 0.055), (-0.42, 2.95, 0.72, 0.040), (0.68, 2.88, 0.88, 0.062),
        (0.95, 2.80, 0.38, 0.048), (-0.92, 2.78, 0.18, 0.045), (0.28, 2.98, 1.05, 0.050),
        (-0.15, 2.92, -0.08, 0.036), (0.58, 2.85, -0.15, 0.042),
    ]):
        make_sphere(f"Bokeh_SunOrb_{bi}", m_bokeh_sun, root, loc=(bx, by, bz), scale=(br, br * 0.4, br), segs=12, rings=8)

    # LAYER 2 (MIDGROUND HERO): Gnarled ancient oak boughs with organic bark jitter & velvety moss tufts!
    hero_branch = make_obj("Oak_HeroBranch", None, root, loc=(1.35, 0.20, 0.42))
    # Lower perch bough cleanly UNDER Pip's feet at world (0.33, -0.04, 0.415) -> tapers cleanly at x=0.16!
    make_tube(
        "Oak_PipPerchLimb",
        m_bark,
        [(0.0, 0.0, 0.0), (-0.34, -0.10, -0.01), (-0.68, -0.19, -0.03), (-0.98, -0.24, -0.05), (-1.18, -0.24, -0.06)],
        [(0.125, 0.115), (0.098, 0.090), (0.076, 0.072), (0.056, 0.052), (0.030, 0.028)],
        hero_branch,
        segs=24,
        organic_jitter=0.055,
        seed=10,
    )
    # Upper acorn-hanging bough curving cleanly BEHIND Pip (y=+0.26) then arching forward over Giant Acorn!
    make_tube(
        "Oak_UpperAcornBough",
        m_bark,
        [(-0.18, 0.08, 0.02), (-0.52, 0.27, 0.31), (-0.94, 0.16, 0.34), (-1.27, -0.22, 0.26), (-1.62, -0.16, 0.34)],
        [(0.098, 0.092), (0.074, 0.070), (0.060, 0.056), (0.044, 0.041), (0.022, 0.020)],
        hero_branch,
        segs=22,
        organic_jitter=0.06,
        seed=12,
    )
    make_tube("Oak_TwigTop", m_bark, [(-0.45, 0.25, 0.30), (-0.18, 0.42, 0.72), (0.18, 0.60, 1.05)], [(0.050, 0.046), (0.032, 0.030), (0.015, 0.014)], hero_branch, segs=14, organic_jitter=0.06, seed=14)

    # Subtle low-profile dark velvet moss tucked organically into the bark contours!
    for mi, (mx, my, mz, msx, msy, msz) in enumerate([
        (-0.62, -0.15, 0.026, 0.088, 0.044, 0.013),
        (-0.84, -0.20, 0.008, 0.068, 0.038, 0.011),
        (-0.46, 0.25, 0.352, 0.078, 0.042, 0.012),
        (-1.08, -0.05, 0.314, 0.060, 0.034, 0.010),
    ]):
        make_sphere(f"Oak_Moss_{mi}", m_moss, hero_branch, loc=(mx, my, mz), scale=(msx, msy, msz), segs=16, rings=10)

    # 260+ Individual angled botanical oak leaves across mid & deep forest layers (ZERO round spheres!)
    leaf_me = _make_oak_leaf_mesh("Oak_LeafMesh_v2")
    leaves = []
    clusters = [
        (0.88, 0.32, 0.96, 0.56, 36),
        (1.26, 0.58, 0.78, 0.66, 32),
        (-0.82, 0.52, 1.04, 0.62, 36),
        (-1.32, 0.34, 0.68, 0.58, 30),
        (0.10, 1.48, 1.02, 0.98, 48),
        (-0.95, 1.85, 0.32, 0.95, 40),
        (0.95, 1.88, 0.28, 0.95, 40),
        (0.0, 2.05, -0.15, 1.15, 42),
    ]
    lidx = 0
    for cx, cy, cz, rad, count in clusters:
        for _ in range(count):
            ang = rng.uniform(0, TAU)
            r = rad * (rng.uniform(0.15, 1.0) ** 0.6)
            lx = cx + r * cos(ang)
            ly = cy + r * sin(ang) * 0.65
            lz = cz + rng.uniform(-rad * 0.55, rad * 0.55)
            # Keep hero sightline window crystal clear!
            if abs(lx) < 0.66 and ly < 0.55 and -0.15 < lz < 0.92:
                continue
            sc = rng.uniform(0.85, 1.48)
            lf = make_obj(
                f"Oak_Leaf_{lidx}",
                leaf_me,
                root,
                loc=(lx, ly, lz),
                rot=(rng.uniform(-0.8, 0.8), rng.uniform(-0.7, 0.7), rng.uniform(0, TAU)),
                scale=(sc, sc, sc),
            )
            assign_mat(lf, m_leaf_sun if lidx % 3 == 0 else m_leaf_deep)
            leaves.append((lf, tuple(lf.rotation_euler), rng.uniform(0, TAU)))
            lidx += 1

    # LAYER 1 (FOREGROUND BOKEH FRAMING): Dark emerald leaves tucked into outer corners for true cinema depth!
    fg_leaves = []
    for fi, (fx, fy, fz, frx, fry, frz, fsc) in enumerate([
        (-0.62, -0.88, 0.92, -0.35, 0.45, -0.85, 1.35),
        (-0.56, -0.82, 0.86, -0.25, 0.30, -1.15, 1.15),
        (0.68, -0.85, 0.95, -0.30, -0.45, 0.85, 1.30),
        (0.62, -0.88, -0.12, 0.45, -0.35, 2.15, 1.25),
    ]):
        flf = make_obj(f"FG_BokehLeaf_{fi}", leaf_me, root, loc=(fx, fy, fz), rot=(frx, fry, frz), scale=(fsc, fsc, fsc))
        assign_mat(flf, m_leaf_fg)
        fg_leaves.append(flf)

    # 8 loose falling oak leaves for the plummet beat
    fall_leaves = []
    for k in range(8):
        fl = make_obj(f"Oak_FallLeaf_{k}", leaf_me, root, loc=(0, 0, -10.0), scale=(1.0, 1.0, 1.0))
        assign_mat(fl, m_leaf_sun if k % 2 == 0 else m_leaf_deep)
        fall_leaves.append(fl)

    # 60 ultra-fine golden studio dust motes drifting lazily in the honey rim light (like Curly's studio!)
    mote_bm = bmesh.new()
    bmesh.ops.create_icosphere(mote_bm, subdivisions=1, radius=1.0)
    mote_me = b.data.meshes.new("ForestDustMote")
    mote_bm.to_mesh(mote_me)
    mote_bm.free()
    motes = []
    for k in range(60):
        pos = (rng.uniform(-0.85, 0.85), rng.uniform(-0.35, 1.15), rng.uniform(-0.1, 1.10))
        s = rng.uniform(0.0009, 0.0024)  # ultra-delicate pinpoint golden dust!
        mo = make_obj(f"Dust_{k}", mote_me, root, loc=pos, scale=(s, s, s))
        assign_mat(mo, m_mote)
        motes.append((mo, pos, rng.uniform(0, TAU)))

    # Woven crimson bungee cord
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=0.013, radius2=0.013, depth=1.0)
    bme = b.data.meshes.new("Bungee_Me_v2")
    bm.to_mesh(bme)
    bm.free()
    set_smooth(bme)
    bungee = assign_mat(make_obj("Curly_Bungee", bme, root, loc=(0, 0, -10.0)), m_bungee)

    return {
        "root": root,
        "lights": lights,
        "hero_branch": hero_branch,
        "leaves": leaves,
        "fg_leaves": fg_leaves,
        "fall_leaves": fall_leaves,
        "motes": motes,
        "bungee": bungee,
    }
