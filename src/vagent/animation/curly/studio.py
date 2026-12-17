"""Reusable miniature vintage photo studio set & hero props for Curly's Photo Studio."""

from __future__ import annotations

import math
from math import cos, pi, sin
import bpy as b
import numpy as np
from mathutils import Vector as V

from kit import (
    D,
    S,
    TAU,
    assign_mat,
    make_box,
    make_cylinder,
    make_loft,
    make_obj,
    make_pbr_mat,
    make_sphere,
    make_wood_mat,
    rgb,
)


def build_backdrop(root):
    """Deep cinema teal seamless paper cyclorama curving smoothly into the floor."""
    mat_bg = make_pbr_mat("Studio_Teal_Cyclorama", "0B4354", rough=0.86, specular=0.14)
    # Build curved cyclorama sweep from y=0.55 to y=2.55, rising from z=-0.005 to z=3.4
    vs = []
    fs = []
    width = 6.4
    nx = 10
    profile = []
    # Flat floor lead-in
    profile.append((0.45, -0.003))
    profile.append((0.95, -0.003))
    # Smooth 90-degree cove curve (radius 0.85m)
    r = 0.85
    cy, cz = 0.95, r - 0.003
    for i in range(1, 15):
        ang = -pi * 0.5 + (pi * 0.5) * (i / 14.0)
        profile.append((cy + r * cos(ang), cz + r * sin(ang)))
    # Vertical studio wall
    profile.append((cy + r, 3.6))

    for iy, (y, z) in enumerate(profile):
        for ix in range(nx + 1):
            x = -width * 0.5 + width * (ix / nx)
            vs.append((x, y, z))
            if iy > 0 and ix > 0:
                a = iy * (nx + 1) + ix
                b_idx = a - 1
                c_idx = b_idx - (nx + 1)
                d_idx = a - (nx + 1)
                fs.append((c_idx, d_idx, a, b_idx))

    me = D.meshes.new("Studio_Cyclorama_mesh")
    me.from_pydata(vs, [], fs)
    me.polygons.foreach_set("use_smooth", np.ones(len(fs), dtype=bool))
    me.update()
    o = make_obj("Studio_Cyclorama", me, root)
    return assign_mat(o, mat_bg)


def build_floor(root):
    """Warm oiled walnut studio floorboards with subtle plank seams & specular sheen."""
    mat_wood_a = make_wood_mat("Studio_Floor_Walnut_A", "3A1F0E", "6E3D1E", scale=5.5, rough=0.31)
    mat_wood_b = make_wood_mat("Studio_Floor_Walnut_B", "321A0C", "633519", scale=6.8, rough=0.34)
    floor_grp = make_obj("Studio_Floor", None, root)
    plank_w = 0.20
    plank_len = 2.55
    plank_thick = 0.032
    for idx in range(-9, 10):
        x = idx * (plank_w + 0.0025)
        y_shift = (idx % 3) * 0.08
        m = mat_wood_a if idx % 2 == 0 else mat_wood_b
        make_box(
            f"Floor_Plank_{idx+9:02d}",
            m,
            floor_grp,
            loc=(x, -0.18 + y_shift, -plank_thick * 0.5),
            size=(plank_w, plank_len, plank_thick),
            bevel=0.0035,
        )
    return floor_grp


def build_stool(root, loc=(0.20, 0.0, 0.0), height: float = 0.255):
    """Turned walnut 3-legged miniature studio stool where guest animals pose."""
    stool = make_obj("Studio_Stool", None, root, loc=loc)
    mat_seat = make_wood_mat("Stool_Walnut_Seat", "5C3317", "9E6234", scale=7.5, rough=0.29)
    mat_leg = make_wood_mat("Stool_Walnut_Leg", "4A2711", "854F26", scale=9.0, rough=0.34)
    mat_brass = make_pbr_mat("Studio_Brushed_Brass", "D4A44A", rough=0.24, metallic=0.92)

    # Turned rounded seat cushion-disk (top exactly at z = height)
    seat_h = 0.036
    rows = [
        (height - seat_h, 0.128, 0.128, 0, 0),
        (height - seat_h + 0.007, 0.144, 0.144, 0, 0),
        (height - 0.008, 0.147, 0.147, 0, 0),
        (height - 0.002, 0.140, 0.140, 0, 0),
        (height, 0.126, 0.126, 0, 0),
    ]
    make_loft("Stool_Seat", mat_seat, rows, parent=stool, segs=36)

    # Under-apron hub
    make_cylinder(
        "Stool_Apron",
        mat_leg,
        stool,
        loc=(0.0, 0.0, height - seat_h - 0.012),
        r1=0.095,
        r2=0.105,
        depth=0.024,
        segs=28,
    )

    # 3 splayed tapered legs + brass foot ferrules
    leg_len = height - seat_h + 0.012
    for i in range(3):
        ang = pi * 0.18 + i * TAU / 3.0
        top_p = V((0.072 * cos(ang), 0.072 * sin(ang), height - seat_h + 0.004))
        bot_p = V((0.128 * cos(ang), 0.128 * sin(ang), 0.0))
        mid = (top_p + bot_p) * 0.5
        diff = top_p - bot_p
        quat = diff.to_track_quat("Z", "Y")
        leg = make_cylinder(
            f"Stool_Leg_{i}",
            mat_leg,
            stool,
            loc=mid,
            r1=0.0145,
            r2=0.021,
            depth=diff.length,
            segs=20,
        )
        leg.rotation_mode = "QUATERNION"
        leg.rotation_quaternion = quat

        # Brass ferrule cap at floor contact
        ferrule_p = bot_p + diff.normalized() * 0.012
        fer = make_cylinder(
            f"Stool_Ferrule_{i}",
            mat_brass,
            stool,
            loc=ferrule_p,
            r1=0.0155,
            r2=0.0165,
            depth=0.024,
            segs=20,
        )
        fer.rotation_mode = "QUATERNION"
        fer.rotation_quaternion = quat

    return stool


def build_vintage_camera(root, loc=(-0.34, -0.66, 0.0), yaw: float = 0.42):
    """Curly's signature teal-and-brass vintage instant camera on a wooden tripod."""
    cam_root = make_obj("Vintage_Camera_Rig", None, root, loc=loc, rot=(0.0, 0.0, yaw))
    mat_teal = make_pbr_mat("Cam_Teal_Enamel", "1D6D7A", rough=0.30, coat=0.45, coat_rough=0.14)
    mat_brass = make_pbr_mat("Cam_Brass", "CFA048", rough=0.25, metallic=0.90)
    mat_dark = make_pbr_mat("Cam_Barrel_Black", "191C21", rough=0.26, specular=0.6)
    mat_glass = make_pbr_mat("Cam_Lens_Glass", "0A1822", rough=0.03, coat=1.0, coat_rough=0.02, specular=0.95)
    mat_red = make_pbr_mat("Cam_Shutter_Red", "C92A2A", rough=0.22, coat=0.6)
    mat_wood = make_wood_mat("Cam_Tripod_Wood", "542D14", "965B2F", scale=8.0, rough=0.35)

    body_z = 0.34
    # Tripod brass collar + 3 legs
    make_cylinder("Tripod_Hub", mat_brass, cam_root, loc=(0, 0, body_z - 0.088), r1=0.034, r2=0.042, depth=0.030)
    for i in range(3):
        ang = pi * 0.5 + i * TAU / 3.0
        top_p = V((0.026 * cos(ang), 0.026 * sin(ang), body_z - 0.095))
        bot_p = V((0.125 * cos(ang), 0.125 * sin(ang), 0.0))
        diff = top_p - bot_p
        leg = make_cylinder(
            f"Tripod_Leg_{i}",
            mat_wood,
            cam_root,
            loc=(top_p + bot_p) * 0.5,
            r1=0.011,
            r2=0.015,
            depth=diff.length,
            segs=16,
        )
        leg.rotation_mode = "QUATERNION"
        leg.rotation_quaternion = diff.to_track_quat("Z", "Y")

    # Camera body facing +Y (toward the studio stage)
    make_box("Cam_Body", mat_teal, cam_root, loc=(0.0, 0.0, body_z), size=(0.175, 0.115, 0.138), bevel=0.014)
    # Brass top plate & side wind knob
    make_box("Cam_TopPlate", mat_brass, cam_root, loc=(0.0, 0.0, body_z + 0.068), size=(0.162, 0.102, 0.014), bevel=0.004)
    make_cylinder(
        "Cam_WindKnob",
        mat_brass,
        cam_root,
        loc=(0.098, 0.0, body_z + 0.01),
        r1=0.018,
        r2=0.018,
        depth=0.022,
        rot=(0.0, pi * 0.5, 0.0),
    )
    # Red shutter button
    make_cylinder("Cam_Shutter", mat_red, cam_root, loc=(-0.052, 0.01, body_z + 0.086), r1=0.018, r2=0.016, depth=0.022)
    # Front brass lens bezel & black barrel + glass element (facing +Y)
    make_cylinder(
        "Cam_LensBezel",
        mat_brass,
        cam_root,
        loc=(0.0, 0.062, body_z + 0.012),
        r1=0.044,
        r2=0.041,
        depth=0.024,
        rot=(pi * 0.5, 0.0, 0.0),
    )
    make_cylinder(
        "Cam_LensBarrel",
        mat_dark,
        cam_root,
        loc=(0.0, 0.075, body_z + 0.012),
        r1=0.036,
        r2=0.033,
        depth=0.022,
        rot=(pi * 0.5, 0.0, 0.0),
    )
    make_sphere("Cam_LensGlass", mat_glass, cam_root, loc=(0.0, 0.084, body_z + 0.012), scale=(0.028, 0.010, 0.028))
    # Rear viewfinder (visible from our portrait camera behind it)
    make_box("Cam_RearFinder", mat_brass, cam_root, loc=(0.048, -0.058, body_z + 0.036), size=(0.036, 0.016, 0.028), bevel=0.003)
    make_box("Cam_RearGlass", mat_glass, cam_root, loc=(0.048, -0.066, body_z + 0.036), size=(0.024, 0.006, 0.018))
    # Brass instant photo slot on back/front accent
    make_box("Cam_TrimSlot", mat_brass, cam_root, loc=(0.0, 0.059, body_z - 0.044), size=(0.105, 0.010, 0.022), bevel=0.002)
    return cam_root


def build_background_softbox_prop(root):
    """Out-of-focus studio softbox & vintage frame silhouette in background for authentic studio depth."""
    mat_stand = make_pbr_mat("Studio_Stand_Dark", "1C2228", rough=0.38, metallic=0.65)
    mat_diffuser = make_pbr_mat("Studio_Diffuser", "FFF4E0", rough=0.6, emit_hex="FFE4B5", emit_strength=2.6)
    prop = make_obj("BG_Studio_Softbox", None, root, loc=(-0.92, 0.92, 0.0), rot=(0.0, 0.0, -0.45))
    make_cylinder("Softbox_Pole", mat_stand, prop, loc=(0, 0, 0.65), r1=0.016, r2=0.012, depth=1.30)
    make_box("Softbox_Housing", mat_stand, prop, loc=(0.04, 0.0, 1.28), size=(0.16, 0.42, 0.42), bevel=0.015)
    make_box("Softbox_Face", mat_diffuser, prop, loc=(0.122, 0.0, 1.28), size=(0.012, 0.36, 0.36))
    return prop


class RedComb:
    """Glossy crimson-red pocket comb held by Curly.

    Local frame:
      - Origin at grip center (held in Curly's right paw).
      - Spine runs along +X (from x=-0.045 handle tail to x=+0.115 tip).
      - Teeth point along -Z (from z=-0.006 down to z=-0.042).
    """

    def __init__(self, parent=None):
        self.root = make_obj("Prop_Red_Comb", None, parent)
        self.mat = make_pbr_mat(
            "Comb_Crimson_Gloss",
            "D41F27",
            rough=0.16,
            coat=0.85,
            coat_rough=0.06,
            specular=0.65,
        )
        # Sleek curved spine bar
        make_box(
            "Comb_Spine",
            self.mat,
            self.root,
            loc=(0.038, 0.0, 0.003),
            size=(0.165, 0.011, 0.016),
            bevel=0.0035,
        )
        # Rounded grip handle end (-X side)
        make_sphere("Comb_HandleCap", self.mat, self.root, loc=(-0.045, 0.0, 0.002), scale=(0.014, 0.007, 0.011))
        # 13 tapered sleek comb teeth on the +X combing zone
        self.teeth = []
        for i in range(13):
            x = -0.002 + i * 0.0096
            t_len = 0.036 - 0.004 * abs((i - 6) / 6.0)
            tooth = make_cylinder(
                f"Comb_Tooth_{i:02d}",
                self.mat,
                self.root,
                loc=(x, 0.0, -0.004 - t_len * 0.5),
                r1=0.0014,
                r2=0.0024,
                depth=t_len,
                segs=10,
            )
            self.teeth.append(tooth)
        # Helper marker at the active center of the comb teeth (for Pip eye tracking!)
        self.tip_marker = make_obj("Comb_Teeth_Center", None, self.root, loc=(0.056, 0.0, -0.022))

    def teeth_world_pos(self) -> V:
        b.context.view_layer.update()
        return self.tip_marker.matrix_world.translation.copy()


def build_studio_lighting():
    """Warm cinematic miniature-studio lighting with crisp golden rim & deep teal depth."""
    # World ambient: very subtle warm-teal studio bounce (never washes out contrast)
    S.world = D.worlds.new("Photo_Studio_World")
    S.world.use_nodes = True
    bg = S.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = rgb("132A36")
    bg.inputs[1].default_value = 0.22

    def area_light(name, loc, target, energy, size_x, size_y, hex_col, spread_deg=85.0):
        ldata = D.lights.new(name, "AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = size_x
        ldata.size_y = size_y
        ldata.energy = energy * (1.05 if name.startswith("Rim") else 0.30)
        ldata.color = rgb(hex_col)[:3]
        if hasattr(ldata, "spread"):
            ldata.spread = math.radians(spread_deg)
        lo = make_obj(name, ldata, None, loc=loc)
        lo.rotation_euler = (V(target) - V(loc)).to_track_quat("-Z", "Y").to_euler()
        return lo

    # 1. Warm Key Softbox (front-left high — sculpts both faces & stool)
    key = area_light("Key_Softbox_Warm", (-1.15, -1.45, 1.55), (0.04, 0.0, 0.48), 92.0, 1.15, 1.35, "FFE8C8", 78.0)

    # 2. Iconic Golden Back/Rim Light (rear-left high — makes Curly's spiral tail & Pip's golden curl glow!)
    rim = area_light("Rim_Golden_Sun", (-0.95, 1.05, 1.48), (0.02, 0.02, 0.55), 145.0, 0.72, 0.85, "FFB65E", 62.0)

    # 3. Right Rim / Hair Accent (rear-right — separates Pip's right cheek & golden feather from teal wall)
    rim_r = area_light("Rim_Right_Pip", (1.05, 0.82, 1.25), (0.18, 0.0, 0.54), 68.0, 0.65, 0.75, "FFD78A", 65.0)

    # 4. Cool Studio Fill (front-right soft fill — keeps shadows colorful & clean)
    fill = area_light("Fill_Cool_Bounce", (1.45, -1.30, 0.92), (-0.05, 0.0, 0.45), 24.0, 1.5, 1.5, "8FD4EB", 105.0)

    # 5. Backdrop Pool Spot (paints a luminous teal-cyan vignette behind the characters)
    sdata = D.lights.new("Backdrop_Teal_Pool", "SPOT")
    sdata.energy = 490.0
    sdata.color = rgb("2697B5")[:3]
    sdata.spot_size = math.radians(58.0)
    sdata.spot_blend = 0.72
    sdata.shadow_soft_size = 0.25
    pool = make_obj("Backdrop_Teal_Pool", sdata, None, loc=(0.05, 0.35, 1.35))
    pool.rotation_euler = (V((0.05, 1.80, 0.62)) - pool.location).to_track_quat("-Z", "Y").to_euler()

    # 6. Dedicated subtle Eye Catchlight Bounce (front low-mid warm sparkle)
    catch = area_light("Eye_Catchlight", (-0.28, -1.25, 0.72), (0.04, 0.0, 0.54), 10.5, 0.22, 0.22, "FFF8EA", 70.0)

    return dict(key=key, rim=rim, rim_r=rim_r, fill=fill, pool=pool, catch=catch)


def build_dust_motes(root, count: int = 64):
    """Tiny glowing golden dust motes drifting lazily in the rim light beam."""
    rng = np.random.default_rng(2026)
    mat_mote = make_pbr_mat("Studio_Dust_Mote", "FFE4A8", rough=0.4, emit_hex="FFD67A", emit_strength=4.5)
    motes = []
    grp = make_obj("Studio_Dust_Motes", None, root)
    for i in range(count):
        base = V((
            float(rng.uniform(-0.55, 0.58)),
            float(rng.uniform(0.18, 0.98)),
            float(rng.uniform(0.32, 1.05)),
        ))
        r = float(rng.uniform(0.0005, 0.0015))
        phase = float(rng.uniform(0.0, TAU))
        speed = float(rng.uniform(0.35, 0.85))
        m = make_sphere(f"Dust_{i:02d}", mat_mote, grp, loc=base, scale=(r, r, r), segs=8, rings=6)
        motes.append((m, base, phase, speed))
    return motes


def update_dust_motes(motes, t: float) -> None:
    for m, base, phase, speed in motes:
        m.location = V((
            base.x + 0.025 * sin(t * speed + phase),
            base.y + 0.015 * cos(t * speed * 0.8 + phase),
            base.z + 0.022 * sin(t * speed * 0.65 + phase * 1.4),
        ))


def build_studio():
    """Construct complete reusable Curly's Photo Studio stage & return handles."""
    root = make_obj("Curlys_Photo_Studio")
    backdrop = build_backdrop(root)
    floor = build_floor(root)
    stool = build_stool(root, loc=(0.165, 0.0, 0.0), height=0.215)
    camera_prop = build_vintage_camera(root, loc=(-0.249, -0.50, 0.0), yaw=-.73)
    camera_prop.scale = (.76, .76, .76)
    softbox_prop = build_background_softbox_prop(root)
    comb = RedComb()
    lights = build_studio_lighting()
    motes = build_dust_motes(root)
    return dict(
        root=root,
        backdrop=backdrop,
        floor=floor,
        stool=stool,
        stool_top_z=0.215,
        camera_prop=camera_prop,
        softbox_prop=softbox_prop,
        comb=comb,
        lights=lights,
        motes=motes,
    )
