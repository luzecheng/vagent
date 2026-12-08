"""Generate 6 high-detail sculpted architectural PBR skyscraper .glb models via Blender 5.3.

Each .glb asset uses genuine 3D architectural geometry (beveled mullions, recessed window bays,
visible glowing interior office floors behind translucent reflective glass, stepped setbacks,
diagrid exoskeletons, structural trusses, rooftop mechanical penthouses, HVAC units, helipads,
broadcast spires) exported as clean glTF 2.0 (.glb) files under:
    three_robot/assets/rainy_city/

Any external Sketchfab / KitBash3D / Blender .glb skyscraper can also be dropped into the same
folder and listed in manifest.json — Vagent's GLTFLoader auto-normalizes scale and lighting!
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector

OUT_DIR = Path(__file__).resolve().parents[1] / "assets" / "rainy_city"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_pbr_mat(
    name: str,
    base_color: tuple[float, float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.5,
    emission_color: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission_color
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND" if hasattr(mat, "blend_method") else "HASHED"
    return mat


def make_palette(seed: int):
    rng = random.Random(seed)
    return {
        "concrete": make_pbr_mat("arch_concrete", (0.032, 0.042, 0.068, 1.0), metallic=0.18, roughness=0.68),
        "stone": make_pbr_mat("arch_stone", (0.045, 0.055, 0.082, 1.0), metallic=0.26, roughness=0.58),
        "steel": make_pbr_mat("arch_steel", (0.060, 0.082, 0.125, 1.0), metallic=0.84, roughness=0.28),
        "dark_steel": make_pbr_mat("arch_dark_steel", (0.025, 0.034, 0.054, 1.0), metallic=0.80, roughness=0.34),
        "glass": make_pbr_mat(
            "curtain_glass",
            (0.014, 0.028, 0.056, 1.0),
            metallic=0.45,
            roughness=0.10,
            alpha=0.62,
        ),
        "glass_solid": make_pbr_mat(
            "curtain_glass_solid",
            (0.016, 0.032, 0.064, 1.0),
            metallic=0.62,
            roughness=0.11,
        ),
        "interior_warm": make_pbr_mat(
            "win_interior_warm",
            (0.28, 0.18, 0.08, 1.0),
            metallic=0.0,
            roughness=0.9,
            emission_color=(1.0, 0.64, 0.26, 1.0),
            emission_strength=0.72 + rng.uniform(0.0, 0.18),
        ),
        "interior_gold": make_pbr_mat(
            "win_interior_gold",
            (0.26, 0.20, 0.11, 1.0),
            metallic=0.0,
            roughness=0.9,
            emission_color=(1.0, 0.76, 0.40, 1.0),
            emission_strength=0.62,
        ),
        "interior_cool": make_pbr_mat(
            "win_interior_cool",
            (0.09, 0.20, 0.30, 1.0),
            metallic=0.0,
            roughness=0.9,
            emission_color=(0.24, 0.68, 0.98, 1.0),
            emission_strength=0.64,
        ),
        "interior_dim": make_pbr_mat(
            "win_interior_dim",
            (0.012, 0.018, 0.034, 1.0),
            metallic=0.1,
            roughness=0.85,
        ),
        "neon_primary": make_pbr_mat(
            "neon_primary_trim",
            (0.18, 0.68, 0.96, 1.0),
            metallic=0.1,
            roughness=0.2,
            emission_color=(0.18, 0.68, 0.96, 1.0),
            emission_strength=1.55,
        ),
        "neon_secondary": make_pbr_mat(
            "neon_secondary_trim",
            (0.96, 0.32, 0.44, 1.0),
            metallic=0.1,
            roughness=0.2,
            emission_color=(0.96, 0.32, 0.44, 1.0),
            emission_strength=1.45,
        ),
        "beacon_red": make_pbr_mat(
            "beacon_red_light",
            (1.0, 0.18, 0.25, 1.0),
            metallic=0.0,
            roughness=0.2,
            emission_color=(1.0, 0.16, 0.22, 1.0),
            emission_strength=3.2,
        ),
    }


def add_box(
    bm: bmesh.types.BMesh,
    size: tuple[float, float, float],
    center: tuple[float, float, float],
    mat_idx: int = 0,
    rot_z: float = 0.0,
    rot_x: float = 0.0,
    rot_y: float = 0.0,
    bevel: float = 0.0,
) -> None:
    sx, sy, sz = size
    cx, cy, cz = center
    mat = (
        Matrix.Translation((cx, cy, cz))
        @ Matrix.Rotation(rot_z, 4, "Z")
        @ Matrix.Rotation(rot_y, 4, "Y")
        @ Matrix.Rotation(rot_x, 4, "X")
        @ Matrix.Diagonal((sx, sy, sz, 1.0))
    )
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat, calc_uvs=True)
    verts = ret["verts"]
    vset = set(verts)
    faces = [f for f in bm.faces if all(v in vset for v in f.verts)]
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        b_res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            segments=1,
            affect="EDGES",
            clamp_overlap=True,
        )
        new_faces = b_res.get("faces", [])
        for f in faces + new_faces:
            if f.is_valid:
                f.material_index = mat_idx
    else:
        for f in faces:
            f.material_index = mat_idx


def add_cyl(
    bm: bmesh.types.BMesh,
    r1: float,
    r2: float,
    depth: float,
    center: tuple[float, float, float],
    segments: int = 12,
    mat_idx: int = 0,
    rot_x: float = 0.0,
    rot_y: float = 0.0,
    rot_z: float = 0.0,
) -> None:
    cx, cy, cz = center
    mat = (
        Matrix.Translation((cx, cy, cz))
        @ Matrix.Rotation(rot_z, 4, "Z")
        @ Matrix.Rotation(rot_y, 4, "Y")
        @ Matrix.Rotation(rot_x, 4, "X")
    )
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=r1,
        radius2=r2,
        depth=depth,
        matrix=mat,
    )
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def add_curtain_wall_tier(
    bm: bmesh.types.BMesh,
    mats: dict[str, int],
    rng: random.Random,
    *,
    w: float,
    d: float,
    z_bot: float,
    z_top: float,
    floors: int,
    bays_x: int,
    bays_y: int,
    cx: float = 0.0,
    cy: float = 0.0,
    mullion_w: float = 0.055,
    slab_h: float = 0.075,
    fin_depth: float = 0.09,
    frame_mat_key: str = "steel",
    mech_floors: tuple[int, ...] = (),
) -> None:
    """Build genuine 3D recessed glass curtain wall with physical mullions, floor slabs, and glowing interior rooms!"""
    total_h = z_top - z_bot
    fh = total_h / max(1, floors)
    m_frame = mats[frame_mat_key]
    m_dark = mats["dark_steel"]
    m_glass = mats["glass_solid"]

    # 1. Inner dark structural core (recessed behind windows so unlit bays have real 3D shadow depth!)
    inset = 0.14
    add_box(bm, (max(0.2, w - inset * 2.2), max(0.2, d - inset * 2.2), total_h), (cx, cy, z_bot + total_h * 0.5), mats["interior_dim"])

    # 2. Physical 3D horizontal concrete/aluminum floor slabs (projecting outward for raking rim light!)
    for fl in range(floors + 1):
        zf = z_bot + fl * fh
        is_cornice = (fl == 0 or fl == floors or fl in mech_floors)
        extra = 0.07 if is_cornice else 0.025
        sh = slab_h * (1.45 if is_cornice else 1.0)
        add_box(bm, (w + extra * 2, d + extra * 2, sh), (cx, cy, zf), m_frame)

    # 3. Physical 3D vertical perimeter mullions / architectural fins on all 4 facades
    for ix in range(bays_x + 1):
        x = cx - w * 0.5 + (w * ix / bays_x)
        is_corner = (ix == 0 or ix == bays_x)
        mw = mullion_w * (1.65 if is_corner else 1.0)
        fd = fin_depth * (1.45 if is_corner else 1.0)
        for sy in (-1.0, 1.0):
            add_box(bm, (mw, fd, total_h), (x, cy + sy * (d * 0.5 + fd * 0.15), z_bot + total_h * 0.5), m_frame)

    for iy in range(1, bays_y):
        y = cy - d * 0.5 + (d * iy / bays_y)
        for sx in (-1.0, 1.0):
            add_box(bm, (fin_depth, mullion_w, total_h), (cx + sx * (w * 0.5 + fin_depth * 0.15), y, z_bot + total_h * 0.5), m_frame)

    # 4. Individual 3D recessed window panes & glowing interior office bays
    bay_w = w / bays_x
    bay_d = d / bays_y
    win_h = max(0.06, fh - slab_h * 1.15)
    for fl in range(floors):
        zc = z_bot + (fl + 0.5) * fh
        if fl in mech_floors:
            # Mechanical refuge floor with recessed dark steel louver bars
            add_box(bm, (w - 0.04, d - 0.04, win_h), (cx, cy, zc), m_dark)
            continue

        floor_lit = rng.random() > 0.24
        warm_bias = rng.random() > 0.40

        # Front (-Y) and Back (+Y) facades
        for sy in (-1.0, 1.0):
            suite_lit = floor_lit and rng.random() > 0.35
            run = rng.randint(2, 4)
            for ix in range(bays_x):
                if run <= 0:
                    suite_lit = floor_lit and rng.random() > 0.45
                    run = rng.randint(2, 4)
                run -= 1
                xc = cx - w * 0.5 + (ix + 0.5) * bay_w
                yc_glass = cy + sy * (d * 0.5 - 0.045)
                if suite_lit and rng.random() > 0.15:
                    if warm_bias and rng.random() > 0.18:
                        m_win = mats["interior_warm"] if rng.random() > 0.35 else mats["interior_gold"]
                    else:
                        m_win = mats["interior_cool"]
                    # Glowing recessed room plane sits slightly behind glass mullion frame
                    add_box(bm, (bay_w - mullion_w * 1.25, 0.025, win_h * 0.88), (xc, yc_glass, zc), m_win)
                else:
                    # Dark reflective architectural glass pane
                    add_box(bm, (bay_w - mullion_w * 1.1, 0.025, win_h * 0.94), (xc, yc_glass, zc), m_glass)

        # Left (-X) and Right (+X) facades (CRITICAL for real 3D side-wall perspective!)
        for sx in (-1.0, 1.0):
            suite_lit = floor_lit and rng.random() > 0.38
            run = rng.randint(2, 4)
            for iy in range(bays_y):
                if run <= 0:
                    suite_lit = floor_lit and rng.random() > 0.45
                    run = rng.randint(2, 4)
                run -= 1
                yc = cy - d * 0.5 + (iy + 0.5) * bay_d
                xc_glass = cx + sx * (w * 0.5 - 0.045)
                if suite_lit and rng.random() > 0.15:
                    if warm_bias and rng.random() > 0.20:
                        m_win = mats["interior_warm"] if rng.random() > 0.35 else mats["interior_gold"]
                    else:
                        m_win = mats["interior_cool"]
                    add_box(bm, (0.025, bay_d - mullion_w * 1.25, win_h * 0.88), (xc_glass, yc, zc), m_win)
                else:
                    add_box(bm, (0.025, bay_d - mullion_w * 1.1, win_h * 0.94), (xc_glass, yc, zc), m_glass)


def add_rooftop_details(
    bm: bmesh.types.BMesh,
    mats: dict[str, int],
    rng: random.Random,
    *,
    w: float,
    d: float,
    z_top: float,
    cx: float = 0.0,
    cy: float = 0.0,
    with_spire: bool = True,
    with_helipad: bool = False,
) -> None:
    """Add real 3D rooftop parapet walls, mechanical penthouse, HVAC fans, water tanks, and broadcast spire."""
    m_conc = mats["concrete"]
    m_steel = mats["steel"]
    m_dark = mats["dark_steel"]
    m_neon = mats["neon_primary"]
    m_red = mats["beacon_red"]

    # Roof deck slab
    add_box(bm, (w, d, 0.08), (cx, cy, z_top + 0.04), m_conc)

    # 4 perimeter parapet walls
    ph, pt = 0.18, 0.07
    add_box(bm, (w, pt, ph), (cx, cy - d * 0.5 + pt * 0.5, z_top + ph * 0.5), m_conc)
    add_box(bm, (w, pt, ph), (cx, cy + d * 0.5 - pt * 0.5, z_top + ph * 0.5), m_conc)
    add_box(bm, (pt, d, ph), (cx - w * 0.5 + pt * 0.5, cy, z_top + ph * 0.5), m_conc)
    add_box(bm, (pt, d, ph), (cx + w * 0.5 - pt * 0.5, cy, z_top + ph * 0.5), m_conc)

    if with_helipad:
        add_cyl(bm, min(w, d) * 0.38, min(w, d) * 0.40, 0.12, (cx, cy, z_top + 0.16), 20, m_steel)
        add_cyl(bm, min(w, d) * 0.34, min(w, d) * 0.34, 0.03, (cx, cy, z_top + 0.23), 20, m_neon)
    else:
        # Mechanical penthouse with louver frame
        pw, pd, ph2 = w * 0.46, d * 0.44, 0.44 + rng.uniform(0.0, 0.28)
        px = cx + rng.uniform(-0.12, 0.12) * w
        py = cy + rng.uniform(-0.12, 0.12) * d
        add_box(bm, (pw, pd, ph2), (px, py, z_top + 0.08 + ph2 * 0.5), m_conc, bevel=0.03)
        add_box(bm, (pw + 0.06, pd + 0.06, 0.05), (px, py, z_top + 0.08 + ph2), m_steel)

        # Twin cylindrical HVAC chiller towers + steel exhaust duct
        for side in (-1.0, 1.0):
            add_cyl(bm, 0.14, 0.14, 0.26, (cx + side * w * 0.26, cy - d * 0.22, z_top + 0.21), 12, m_steel)
            add_cyl(bm, 0.10, 0.10, 0.05, (cx + side * w * 0.26, cy - d * 0.22, z_top + 0.36), 12, m_dark)

    if with_spire:
        # Tapered lattice-style broadcast mast + twin crossbars + red aviation beacon
        sh = 1.35 + rng.uniform(0.2, 0.9)
        add_cyl(bm, 0.14, 0.08, 0.42, (cx, cy, z_top + 0.48), 8, m_steel)
        add_cyl(bm, 0.065, 0.016, sh, (cx, cy, z_top + 0.69 + sh * 0.5), 8, m_steel)
        add_box(bm, (0.48, 0.03, 0.03), (cx, cy, z_top + 0.69 + sh * 0.55), m_steel)
        add_box(bm, (0.03, 0.48, 0.03), (cx, cy, z_top + 0.69 + sh * 0.55), m_steel)
        add_cyl(bm, 0.055, 0.055, 0.10, (cx, cy, z_top + 0.72 + sh), 10, m_red)


def apply_architectural_uvs(bm: bmesh.types.BMesh, window_mat_indices: set[int]) -> None:
    """Assign clean [0..1] per-bay UVs to recessed windows and triplanar rain-aligned UVs to walls."""
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        is_win = f.material_index in window_mat_indices
        if is_win:
            # Map each individual window bay cleanly to u in [0,1], v in [0,1] (v=1 top ceiling, v=0 sill)
            coords = []
            for loop in f.loops:
                co = loop.vert.co
                if ax >= ay and ax >= az:
                    u, v = co.y, co.z
                elif ay >= ax and ay >= az:
                    u, v = co.x, co.z
                else:
                    u, v = co.x, co.y
                coords.append((u, v))
            us = [c[0] for c in coords]
            vs = [c[1] for c in coords]
            umin, umax = min(us), max(us)
            vmin, vmax = min(vs), max(vs)
            du = max(1e-4, umax - umin)
            dv = max(1e-4, vmax - vmin)
            for loop, (u, v) in zip(f.loops, coords):
                loop[uv_layer].uv = ((u - umin) / du, (v - vmin) / dv)
        else:
            # Triplanar architectural box UV (world Z always maps to V so vertical rain streaks flow down)
            scale = 0.55
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    loop[uv_layer].uv = (co.x * scale, co.y * scale)
                elif ax >= ay:
                    loop[uv_layer].uv = (co.y * scale, co.z * scale)
                else:
                    loop[uv_layer].uv = (co.x * scale, co.z * scale)


def finalize_and_export(name: str, bm: bmesh.types.BMesh, palette: dict[str, bpy.types.Material]) -> dict:
    bm.normal_update()
    win_indices = {
        idx for idx, key in enumerate(palette.keys())
        if key in ("interior_warm", "interior_gold", "interior_cool")
    }
    apply_architectural_uvs(bm, win_indices)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for mat in palette.values():
        obj.data.materials.append(mat)

    # Rotate Z-up Blender coordinates cleanly handled by glTF exporter (export_yup=True)
    out_path = OUT_DIR / f"{name}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=False,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    tri_count = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
    return {
        "file": out_path.name,
        "name": name,
        "triangles": tri_count,
        "bytes": out_path.stat().st_size,
    }


def build_tower_01_diagrid() -> dict:
    """Chamfered Diagrid Glass Landmark Tower with real 3D diagonal steel exoskeleton."""
    clear_scene()
    palette = make_palette(101)
    mats = {k: idx for idx, k in enumerate(palette.keys())}
    rng = random.Random(101)
    bm = bmesh.new()

    # Broad sculpted granite podium (0..1.4)
    add_box(bm, (3.2, 3.0, 1.3), (0, 0, 0.65), mats["stone"], bevel=0.06)
    add_curtain_wall_tier(bm, mats, rng, w=2.95, d=2.75, z_bot=0.1, z_top=1.35, floors=3, bays_x=7, bays_y=6, frame_mat_key="steel")

    # Main chamfered glass tower (1.35..7.6)
    add_curtain_wall_tier(
        bm, mats, rng, w=2.55, d=2.45, z_bot=1.35, z_top=7.55,
        floors=16, bays_x=6, bays_y=6, frame_mat_key="steel", mech_floors=(7, 13),
    )

    # Real 3D Diagonal Steel Exoskeleton Ribs across front & sides!
    n_diag = 5
    z0, z1 = 1.4, 7.5
    seg_h = (z1 - z0) / n_diag
    for i in range(n_diag):
        zm = z0 + (i + 0.5) * seg_h
        for sy in (-1.0, 1.0):
            for dir_s in (-1.0, 1.0):
                add_box(bm, (0.08, 0.08, seg_h * 1.48), (0, sy * 1.28, zm), mats["steel"], rot_y=dir_s * 0.72)
        for sx in (-1.0, 1.0):
            for dir_s in (-1.0, 1.0):
                add_box(bm, (0.08, 0.08, seg_h * 1.48), (sx * 1.33, 0, zm), mats["steel"], rot_x=dir_s * 0.72)

    # Illuminated recessed setback crown (7.55..9.2)
    add_curtain_wall_tier(bm, mats, rng, w=1.95, d=1.88, z_bot=7.55, z_top=9.15, floors=4, bays_x=5, bays_y=5, frame_mat_key="steel")
    add_box(bm, (2.06, 1.98, 0.08), (0, 0, 9.18), mats["neon_primary"])
    add_rooftop_details(bm, mats, rng, w=1.95, d=1.88, z_top=9.20, with_spire=True)
    return finalize_and_export("tower_01_diagrid", bm, palette)


def build_tower_02_setback_artdeco() -> dict:
    """Manhattan Art-Deco 3-Tier Stepped Setback Tower with fluted stone pilasters & lantern crown."""
    clear_scene()
    palette = make_palette(202)
    mats = {k: idx for idx, k in enumerate(palette.keys())}
    rng = random.Random(202)
    bm = bmesh.new()

    # Tier 1: Wide classical base (0..4.6)
    add_curtain_wall_tier(
        bm, mats, rng, w=2.95, d=2.70, z_bot=0.0, z_top=4.60,
        floors=12, bays_x=7, bays_y=6, fin_depth=0.14, frame_mat_key="stone", mech_floors=(6,),
    )
    add_box(bm, (3.06, 2.82, 0.06), (0, 0, 4.64), mats["neon_secondary"])

    # Tier 2: Recessed middle shaft (4.6..7.4)
    add_curtain_wall_tier(
        bm, mats, rng, w=2.25, d=2.08, z_bot=4.60, z_top=7.40,
        floors=8, bays_x=5, bays_y=5, fin_depth=0.13, frame_mat_key="stone",
    )
    add_box(bm, (2.34, 2.18, 0.06), (0, 0, 7.43), mats["neon_primary"])

    # Tier 3: Upper setback lantern crown (7.4..9.4)
    add_curtain_wall_tier(
        bm, mats, rng, w=1.55, d=1.48, z_bot=7.40, z_top=9.35,
        floors=5, bays_x=4, bays_y=4, fin_depth=0.12, frame_mat_key="steel",
    )
    add_box(bm, (1.64, 1.56, 0.07), (0, 0, 9.38), mats["neon_primary"])
    add_rooftop_details(bm, mats, rng, w=1.55, d=1.48, z_top=9.40, with_spire=True)
    return finalize_and_export("tower_02_setback_artdeco", bm, palette)


def build_tower_03_cantilever_cyber() -> dict:
    """Neo-Tokyo Cantilevered Skyscraper with recessed sky-garden terrace, blade sign & helipad."""
    clear_scene()
    palette = make_palette(303)
    mats = {k: idx for idx, k in enumerate(palette.keys())}
    rng = random.Random(303)
    bm = bmesh.new()

    # Lower shaft (0..4.2)
    add_curtain_wall_tier(
        bm, mats, rng, w=2.65, d=2.55, z_bot=0.0, z_top=4.20,
        floors=11, bays_x=6, bays_y=6, frame_mat_key="dark_steel",
    )
    # Recessed illuminated sky-terrace cutout (4.2..4.85) with mega-corner columns
    add_box(bm, (1.85, 1.80, 0.65), (0, 0, 4.52), mats["interior_warm"])
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box(bm, (0.26, 0.26, 0.72), (sx * 1.18, sy * 1.14, 4.52), mats["steel"])
    add_box(bm, (2.76, 2.66, 0.07), (0, 0, 4.86), mats["neon_primary"])

    # Offset cantilevered upper tower (4.85..8.5)
    add_curtain_wall_tier(
        bm, mats, rng, w=2.40, d=2.30, z_bot=4.85, z_top=8.50,
        floors=10, bays_x=6, bays_y=5, cx=0.14, frame_mat_key="steel", mech_floors=(5,),
    )

    # Protruding 3D sculpted vertical neon blade sign mounted on steel truss brackets
    sign_x = 1.62
    add_box(bm, (0.18, 0.26, 3.2), (sign_x, -0.75, 6.2), mats["dark_steel"], bevel=0.02)
    add_box(bm, (0.08, 0.30, 2.95), (sign_x + 0.06, -0.75, 6.2), mats["neon_secondary"])
    for bz in (5.0, 6.2, 7.4):
        add_box(bm, (0.42, 0.07, 0.07), (sign_x - 0.22, -0.75, bz), mats["steel"])

    add_rooftop_details(bm, mats, rng, w=2.40, d=2.30, z_top=8.52, cx=0.14, with_spire=False, with_helipad=True)
    return finalize_and_export("tower_03_cantilever_cyber", bm, palette)


def build_tower_04_slanted_shard() -> dict:
    """Slanted-Crown Modern Glass Financial Tower with dramatic beveled glass atrium crest."""
    clear_scene()
    palette = make_palette(404)
    mats = {k: idx for idx, k in enumerate(palette.keys())}
    rng = random.Random(404)
    bm = bmesh.new()

    # Main vertical tower (0..7.2)
    add_curtain_wall_tier(
        bm, mats, rng, w=2.50, d=2.40, z_bot=0.0, z_top=7.20,
        floors=18, bays_x=6, bays_y=6, fin_depth=0.11, frame_mat_key="steel", mech_floors=(6, 13),
    )

    # Sculpted slanted architectural crown atrium (7.2..9.4)
    crown_h = 2.15
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, 7.2 + crown_h * 0.5)) @ Matrix.Diagonal((2.46, 2.36, crown_h, 1.0)))
    vset = set(ret["verts"])
    for v in ret["verts"]:
        if v.co.z > 8.2 and v.co.x > 0:
            v.co.z -= crown_h * 0.76
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mats["glass_solid"]

    # Glowing steel structural ribs along the slanted crown roof!
    for iy in (-1.05, -0.35, 0.35, 1.05):
        add_box(bm, (2.68, 0.075, 0.09), (0, iy, 8.58), mats["steel"], rot_y=0.58)
    # Luminous glowing spine along the high crest edge
    add_box(bm, (0.09, 2.42, 0.09), (-1.20, 0, 9.34), mats["neon_primary"])
    # Subtle glowing atrium floor beneath slanted glass
    add_box(bm, (1.85, 1.80, 0.14), (-0.15, 0, 7.45), mats["interior_gold"])
    # Aviation beacon at peak
    add_cyl(bm, 0.035, 0.015, 0.95, (-1.12, 0, 9.82), 8, mats["steel"])
    add_cyl(bm, 0.055, 0.055, 0.10, (-1.12, 0, 10.32), 10, mats["beacon_red"])
    return finalize_and_export("tower_04_slanted_shard", bm, palette)


def build_tower_05_twin_skybridge() -> dict:
    """Twin-Tower Corporate Complex linked by a double-deck steel-truss glowing glass skybridge."""
    clear_scene()
    palette = make_palette(505)
    mats = {k: idx for idx, k in enumerate(palette.keys())}
    rng = random.Random(505)
    bm = bmesh.new()

    # Left & Right asymmetric chamfered towers
    add_curtain_wall_tier(
        bm, mats, rng, w=1.55, d=1.85, z_bot=0.0, z_top=8.60,
        floors=20, bays_x=4, bays_y=4, cx=-1.15, frame_mat_key="steel", mech_floors=(9,),
    )
    add_curtain_wall_tier(
        bm, mats, rng, w=1.55, d=1.85, z_bot=0.0, z_top=7.50,
        floors=17, bays_x=4, bays_y=4, cx=1.15, frame_mat_key="steel", mech_floors=(9,),
    )

    # Double-deck glowing glass skybridge + diagonal structural steel truss bracing!
    bz = 5.35
    add_box(bm, (1.10, 0.95, 0.62), (0, 0, bz), mats["interior_warm"])
    add_box(bm, (1.16, 1.04, 0.08), (0, 0, bz + 0.34), mats["steel"])
    add_box(bm, (1.16, 1.04, 0.08), (0, 0, bz - 0.34), mats["steel"])
    add_box(bm, (1.05, 1.08, 0.06), (0, 0, bz - 0.38), mats["neon_primary"])
    for sy in (-0.52, 0.52):
        for dx in (-0.30, 0.30):
            add_box(bm, (0.05, 0.05, 0.78), (dx, sy, bz), mats["steel"], rot_y=0.68)
            add_box(bm, (0.05, 0.05, 0.78), (dx, sy, bz), mats["steel"], rot_y=-0.68)

    add_box(bm, (1.62, 1.92, 0.06), (-1.15, 0, 8.63), mats["neon_primary"])
    add_box(bm, (1.62, 1.92, 0.06), (1.15, 0, 7.53), mats["neon_secondary"])
    add_rooftop_details(bm, mats, rng, w=1.55, d=1.85, z_top=8.64, cx=-1.15, with_spire=True)
    add_rooftop_details(bm, mats, rng, w=1.55, d=1.85, z_top=7.54, cx=1.15, with_spire=False)
    return finalize_and_export("tower_05_twin_skybridge", bm, palette)


def build_tower_06_brutalist_noir() -> dict:
    """Blade-Runner Brutalist Concrete & Recessed Ribbon-Glass Megastructure with exterior elevator tube."""
    clear_scene()
    palette = make_palette(606)
    mats = {k: idx for idx, k in enumerate(palette.keys())}
    rng = random.Random(606)
    bm = bmesh.new()

    # Heavy tapered concrete lower podium (0..2.2)
    add_box(bm, (3.25, 3.05, 2.2), (0, 0, 1.1), mats["concrete"], bevel=0.07)
    add_curtain_wall_tier(bm, mats, rng, w=2.95, d=2.80, z_bot=0.2, z_top=2.1, floors=4, bays_x=6, bays_y=6, frame_mat_key="concrete")

    # Main brutalist body with deep cantilevered horizontal concrete brow ledges (2.2..7.8)
    add_curtain_wall_tier(
        bm, mats, rng, w=2.75, d=2.60, z_bot=2.20, z_top=7.80,
        floors=14, bays_x=7, bays_y=6, slab_h=0.12, fin_depth=0.14, frame_mat_key="concrete", mech_floors=(5, 11),
    )

    # Exterior glass-and-steel vertical express elevator core shaft on side!
    add_box(bm, (0.48, 0.54, 7.4), (-1.52, -0.55, 3.7), mats["dark_steel"], bevel=0.03)
    add_box(bm, (0.14, 0.36, 7.0), (-1.72, -0.55, 3.7), mats["neon_primary"])
    add_box(bm, (0.36, 0.42, 0.45), (-1.56, -0.55, 4.9), mats["interior_warm"])

    # Heavy industrial rooftop gantry frame + glowing horizontal crown bar
    add_box(bm, (2.82, 2.66, 0.08), (0, 0, 7.86), mats["neon_secondary"])
    add_rooftop_details(bm, mats, rng, w=2.75, d=2.60, z_top=7.88, with_spire=True)
    return finalize_and_export("tower_06_brutalist_noir", bm, palette)


def main() -> None:
    builders = [
        build_tower_01_diagrid,
        build_tower_02_setback_artdeco,
        build_tower_03_cantilever_cyber,
        build_tower_04_slanted_shard,
        build_tower_05_twin_skybridge,
        build_tower_06_brutalist_noir,
    ]
    manifest = {"version": 1, "license": "CC0-1.0 / project-generated", "buildings": []}
    for fn in builders:
        info = fn()
        manifest["buildings"].append(info)
        print(f"Exported {info['file']}: {info['triangles']} tris, {info['bytes'] / 1024:.1f} KB", flush=True)

    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {manifest_path}", flush=True)


if __name__ == "__main__":
    main()
