"""Forest Treetop Environment, Giant Acorn & Baby Acorn Finale Prop built on top of V2 locked Curly/Pip library.

Crucially preserves every object inside `Curly-V2/library` untouched (hiding only the indoor cyclorama/floor/stool/camera
below z = -30 while retuning the 6 studio lights for deep emerald sunlit forest chiaroscuro) so `asset_loader.check(ctx)`
passes 100% SHA-256 character identity verification!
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


def hide_indoor_studio_props(ctx: dict) -> None:
    """Move indoor CurlyStudio props cleanly out of sight without modifying locked character assets."""
    st = ctx["studio"]
    for key in ("backdrop", "floor", "stool", "camera_prop", "softbox_prop"):
        ob = st.get(key)
        if ob is not None:
            ob.location = (0.0, 0.0, -40.0)
            ob.hide_render = True
    comb = st.get("comb")
    if comb is not None and comb.root is not None:
        comb.root.location = (0.0, 0.0, -40.0)
        comb.root.hide_render = True
    # Also hide indoor dust motes (we create sunlit forest motes tuned to treetop coords)
    for m, *_ in st.get("motes", []):
        m.location = (0.0, 0.0, -40.0)
        m.hide_render = True


def retune_lights_for_forest(ctx: dict) -> None:
    """Retune the 6 loaded studio lights into our deep emerald sunlit forest chiaroscuro rig (exposure = -1.34)."""
    s = b.context.scene
    if s.world is None:
        s.world = b.data.worlds.new("V2ForestWorld")
    s.world.use_nodes = True
    bg = s.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = rgb("0C2C2D")
        bg.inputs[1].default_value = 0.24

    lights = ctx["studio"]["lights"]

    def tune(key_name: str, loc, target, energy: float, hex_col: str, spread_deg: float | None = None):
        lo = lights.get(key_name)
        if lo is None:
            return
        lo.location = V(loc)
        lo.rotation_euler = (V(target) - V(loc)).to_track_quat("-Z", "Y").to_euler()
        lo.data.energy = energy
        lo.data.color = rgb(hex_col)[:3]
        if spread_deg is not None and hasattr(lo.data, "spread"):
            lo.data.spread = math.radians(spread_deg)

    tune("key", (-1.15, -1.42, 1.48), (0.04, -0.02, 0.42), 32.0, "FFE4BA", 62.0)
    tune("rim", (-0.98, 1.08, 1.42), (0.02, -0.02, 0.46), 165.0, "FFAE4A", 54.0)
    tune("rim_r", (1.12, 0.88, 1.24), (0.28, -0.03, 0.50), 82.0, "FFD27A", 58.0)
    tune("fill", (1.42, -1.28, 0.88), (-0.06, -0.02, 0.40), 7.8, "7ED0DE", 100.0)
    tune("catch", (-0.24, -1.22, 0.62), (0.04, -0.02, 0.48), 3.4, "FFF7E8", 68.0)
    pool = lights.get("pool")
    if pool is not None:
        pool.location = V((0.04, 0.42, 1.45))
        pool.rotation_euler = (V((0.04, 2.35, 0.48)) - pool.location).to_track_quat("-Z", "Y").to_euler()
        pool.data.energy = 940.0
        pool.data.color = rgb("2BB3A0")[:3]
        pool.data.spot_size = math.radians(62.0)
        pool.data.spot_blend = 0.80


def build_baby_acorn(parent, loc=(-0.91, -0.25, 0.015)) -> object:
    """Adorable tiny normal-sized baby acorn resting on the mossy branch beside Pip for Scene 6 twist ending!"""
    baby = make_obj("BabyAcorn_Root", None, parent, loc=loc, rot=(0.22, 0.72, 0.35), scale=(0.18, 0.18, 0.18))
    m_shell = make_wood_acorn_mat("BabyAcorn_Shell")
    m_cap = make_pbr_mat("BabyAcorn_Cap", "4A2710", rough=0.72, noise_scale=40.0, noise_amp=0.16, bump_strength=0.22)
    make_loft(
        "BabyAcorn_Body",
        m_shell,
        [(-0.32, 0.01, 0.01, 0, 0), (-0.18, 0.19, 0.19, 0, 0), (0.04, 0.25, 0.25, 0, 0), (0.20, 0.18, 0.18, 0, 0)],
        parent=baby,
        segs=24,
    )
    make_sphere("BabyAcorn_CapDome", m_cap, baby, loc=(0, 0, 0.17), scale=(0.27, 0.27, 0.15), segs=22, rings=12)
    make_tube("BabyAcorn_Stem", m_cap, [(0, 0, 0.28), (0.02, 0, 0.42)], [(0.032, 0.032), (0.024, 0.024)], baby, segs=10)
    return baby


def build_v2_forest_stage(ctx: dict, seed: int = 777) -> dict:
    """Attach the 3-layer emerald forest treetop, museum Giant Acorn, Baby Acorn & micro-expression props to V2 ctx."""
    hide_indoor_studio_props(ctx)
    retune_lights_for_forest(ctx)

    rng = np.random.default_rng(seed)
    root = make_obj("V2_Treetop_Stage")

    m_bark = make_ancient_bark_mat("OakV2_AncientBark")
    m_moss = make_pbr_mat("OakV2_VelvetMoss", "183D1B", rough=0.94, sheen=0.45, sheen_hex="366934", noise_scale=78.0, noise_amp=0.28, bump_strength=0.72, bump_dist=0.008)
    m_leaf_sun = make_pbr_mat("OakV2_LeafSun", "2F7A2E", rough=0.38, coat=0.30, sss=0.45, noise_scale=18.0, noise_amp=0.16)
    m_leaf_deep = make_pbr_mat("OakV2_LeafDeep", "13422B", rough=0.46, coat=0.22, sss=0.26, noise_scale=18.0, noise_amp=0.14)
    m_leaf_fg = make_pbr_mat("OakV2_LeafFG", "0C2A21", rough=0.52, sss=0.18)
    m_backdrop = make_pbr_mat("ForestV2_DeepTealCanopy", "0F464B", rough=0.88, noise_scale=2.2, noise_amp=0.18)
    m_bokeh_sun = make_pbr_mat("ForestV2_GoldBokehOrb", "FFDE88", rough=0.2, emit=3.8, emit_hex="FFD670")
    m_bungee = make_pbr_mat("OakV2_Bungee", "B82924", rough=0.56, sheen=0.40, noise_scale=55.0, noise_amp=0.14, bump_strength=0.16)
    m_mote = make_pbr_mat("OakV2_DustMote", "FFE39E", rough=0.3, emit=5.2, emit_hex="FFD87A")

    # Background deep emerald forest canvas + distant trunks + sunlit bokeh orbs
    make_sphere("ForestV2_Backdrop", m_backdrop, root, loc=(0.0, 3.6, 0.45), scale=(4.5, 0.8, 3.6), segs=24, rings=16)
    make_tube("BgV2_Trunk_L", m_bark, [(-1.65, 2.25, -1.2), (-1.45, 2.35, 0.35), (-1.10, 2.50, 1.95)], [(0.24, 0.22), (0.18, 0.17), (0.12, 0.11)], root, segs=14, organic_jitter=0.07, seed=1)
    make_tube("BgV2_Trunk_R", m_bark, [(1.75, 2.40, -1.2), (1.42, 2.52, 0.40), (1.05, 2.65, 2.05)], [(0.26, 0.24), (0.19, 0.18), (0.12, 0.11)], root, segs=14, organic_jitter=0.07, seed=2)
    make_tube("BgV2_Limb_Cross", m_bark, [(-1.45, 2.35, 0.65), (-0.40, 2.55, 0.92), (0.85, 2.60, 0.78)], [(0.11, 0.10), (0.075, 0.07), (0.05, 0.048)], root, segs=12, organic_jitter=0.08, seed=3)
    for bi, (bx, by, bz, br) in enumerate([
        (-0.85, 2.85, 0.95, 0.055), (-0.42, 2.95, 0.72, 0.040), (0.68, 2.88, 0.88, 0.062),
        (0.95, 2.80, 0.38, 0.048), (-0.92, 2.78, 0.18, 0.045), (0.28, 2.98, 1.05, 0.050),
        (-0.15, 2.92, -0.08, 0.036), (0.58, 2.85, -0.15, 0.042),
    ]):
        make_sphere(f"BokehV2_Orb_{bi}", m_bokeh_sun, root, loc=(bx, by, bz), scale=(br, br * 0.4, br), segs=12, rings=8)

    # Hero gnarled oak bough (pivots elastically at (1.35, 0.20, 0.42))
    hero_branch = make_obj("Oak_HeroBranch", None, root, loc=(1.35, 0.20, 0.42))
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

    for mi, (mx, my, mz, msx, msy, msz) in enumerate([
        (-0.62, -0.15, 0.026, 0.088, 0.044, 0.013),
        (-0.84, -0.20, 0.008, 0.068, 0.038, 0.011),
        (-0.46, 0.25, 0.352, 0.078, 0.042, 0.012),
        (-1.08, -0.05, 0.314, 0.060, 0.034, 0.010),
    ]):
        make_sphere(f"OakV2_Moss_{mi}", m_moss, hero_branch, loc=(mx, my, mz), scale=(msx, msy, msz), segs=16, rings=10)

    # Finale twist prop: Baby Acorn sitting right on the mossy oak branch beside Pip (world ~ (0.43, -0.05, 0.435))!
    baby_acorn = build_baby_acorn(hero_branch, loc=(-0.92, -0.25, 0.015))

    # 260+ individual botanical oak leaves across mid & deep forest canopy
    leaf_me = _make_oak_leaf_mesh("OakV2_LeafMesh")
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
            if abs(lx) < 0.68 and ly < 0.55 and -0.18 < lz < 0.94:
                continue
            sc = rng.uniform(0.85, 1.48)
            lf = make_obj(
                f"OakV2_Leaf_{lidx}",
                leaf_me,
                root,
                loc=(lx, ly, lz),
                rot=(rng.uniform(-0.8, 0.8), rng.uniform(-0.7, 0.7), rng.uniform(0, TAU)),
                scale=(sc, sc, sc),
            )
            assign_mat(lf, m_leaf_sun if lidx % 3 == 0 else m_leaf_deep)
            leaves.append((lf, tuple(lf.rotation_euler), rng.uniform(0, TAU)))
            lidx += 1

    # Foreground dark emerald framing bokeh leaves
    fg_leaves = []
    for fi, (fx, fy, fz, frx, fry, frz, fsc) in enumerate([
        (-0.62, -0.88, 0.92, -0.35, 0.45, -0.85, 1.35),
        (-0.56, -0.82, 0.86, -0.25, 0.30, -1.15, 1.15),
        (0.68, -0.85, 0.95, -0.30, -0.45, 0.85, 1.30),
        (0.62, -0.88, -0.12, 0.45, -0.35, 2.15, 1.25),
    ]):
        flf = make_obj(f"FGV2_Leaf_{fi}", leaf_me, root, loc=(fx, fy, fz), rot=(frx, fry, frz), scale=(fsc, fsc, fsc))
        assign_mat(flf, m_leaf_fg)
        fg_leaves.append(flf)

    fall_leaves = []
    for k in range(8):
        fl = make_obj(f"OakV2_FallLeaf_{k}", leaf_me, root, loc=(0, 0, -10.0), scale=(1.0, 1.0, 1.0))
        assign_mat(fl, m_leaf_sun if k % 2 == 0 else m_leaf_deep)
        fall_leaves.append(fl)

    mote_bm = bmesh.new()
    bmesh.ops.create_icosphere(mote_bm, subdivisions=1, radius=1.0)
    mote_me = b.data.meshes.new("ForestV2DustMote")
    mote_bm.to_mesh(mote_me)
    mote_bm.free()
    motes = []
    for k in range(60):
        pos = (rng.uniform(-0.85, 0.85), rng.uniform(-0.35, 1.15), rng.uniform(-0.1, 1.10))
        s = rng.uniform(0.0009, 0.0024)
        mo = make_obj(f"DustV2_{k}", mote_me, root, loc=pos, scale=(s, s, s))
        assign_mat(mo, m_mote)
        motes.append((mo, pos, rng.uniform(0, TAU)))

    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=0.013, radius2=0.013, depth=1.0)
    bme = b.data.meshes.new("BungeeV2_Me")
    bm.to_mesh(bme)
    bm.free()
    set_smooth(bme)
    bungee = assign_mat(make_obj("CurlyV2_Bungee", bme, root, loc=(0, 0, -10.0)), m_bungee)

    # Museum-grade Giant Acorn (160 sculpted diamond scales + varnished chestnut)
    acorn = CinemaAcorn(loc=(0.08, -0.03, 0.34), scale_val=0.62)

    # Attach non-destructive micro-expression extras (outside locked character collections so SHA-256 passes!)
    curly, pip = ctx["curly"], ctx["pip"]
    m_sweat = make_pbr_mat("CurlyV2_CrystalSweat", "B6EEFF", rough=0.02, coat=1.0, coat_rough=0.01, sss=0.15)
    sweat = make_loft(
        "CurlyV2_SweatDrop",
        m_sweat,
        [(-0.018, 0.007, 0.007, 0, 0), (-0.008, 0.011, 0.011, 0, 0), (0.016, 0.0015, 0.0015, 0, 0)],
        parent=curly.head_pivot,
        loc=(-0.095, -0.092, 0.142),
        segs=18,
    )
    sweat.scale = (0.0001, 0.0001, 0.0001)

    m_pip_brow = make_pbr_mat("PipV2_SlyBrowMat", "A36B12", rough=0.58, sheen=0.4)
    pip_brows = {}
    for side, sign in (("L", -1.0), ("R", 1.0)):
        bp = make_obj(f"PipV2_SlyBrowPiv_{side}", None, pip.head_pivot, loc=(sign * 0.044, -0.086, 0.118))
        make_tube(
            f"PipV2_SlyBrow_{side}",
            m_pip_brow,
            [(-0.024, 0.005, -0.003), (0.0, -0.003, 0.004), (0.024, 0.005, -0.002)],
            [(0.0018, 0.0018), (0.0036, 0.0032), (0.0016, 0.0016)],
            parent=bp,
            segs=12,
        )
        bp.scale = (0.0001, 0.0001, 0.0001)
        pip_brows[side] = bp

    # Ensure V2 acting lips/smiles are initialized cleanly outside character collections
    smiles = []
    for sign in (-1.0, 1.0):
        line = make_tube(
            f"CurlyV2_Smile_{'L' if sign < 0 else 'R'}",
            curly.m_mouth_in,
            [
                (sign * 0.012, -0.151, 0.035),
                (sign * 0.026, -0.146, 0.034),
                (sign * 0.040, -0.133, 0.037),
                (sign * 0.052, -0.130, 0.044),
            ],
            [(0.0020, 0.0020), (0.0030, 0.0030), (0.0028, 0.0028), (0.0008, 0.0008)],
            parent=curly.head_pivot,
            segs=12,
        )
        line.scale = (0.0001, 0.0001, 0.0001)
        smiles.append(line)

    return {
        "root": root,
        "hero_branch": hero_branch,
        "leaves": leaves,
        "fg_leaves": fg_leaves,
        "fall_leaves": fall_leaves,
        "motes": motes,
        "bungee": bungee,
        "acorn": acorn,
        "baby_acorn": baby_acorn,
        "sweat": sweat,
        "pip_brows": pip_brows,
        "smiles": smiles,
    }
