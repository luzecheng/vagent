"""Two original felt guests for the Curly set. All rig channels bake as Blender keys."""

from math import cos, pi, sin, sqrt

import bpy
from mathutils import Vector as V
import numpy as np

from cast import _aim_eyeball
from felt import wool
from kit import (
    add_subsurf,
    assign_mat,
    make_eyelid_shell,
    make_loft,
    make_obj,
    make_pbr_mat,
    make_sphere,
    make_stylized_coat_mat,
    make_tube_along_points,
    rgb,
    set_smooth,
)


def _spots(name, frequency, *, sewn=False):
    """Fixed rest-space markings. Neither the pile nor the spots slide during a bow."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = make_stylized_coat_mat(name, "FFBC45", "FFE78F")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    if sewn:
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "Rest"
        coord = attr.outputs["Vector"]
        noise = next(n for n in nodes if n.type == "TEX_NOISE")
        noise.inputs["Scale"].default_value = 325
        links.new(coord, noise.inputs["Vector"])
    else:
        coord = next(n for n in nodes if n.type == "TEX_COORD").outputs["Generated"]
    spots = nodes.new("ShaderNodeTexVoronoi")
    spots.inputs["Scale"].default_value = frequency
    links.new(coord, spots.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    low, high = ramp.color_ramp.elements
    low.position, high.position = 0.415, 0.447
    low.color, high.color = rgb("B07965"), (1.0, 1.0, 1.0, 1.0)
    links.new(spots.outputs["Distance"], ramp.inputs["Fac"])
    color = nodes["Principled BSDF"].inputs["Base Color"]
    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    links.new(color.links[0].from_socket, mix.inputs[1])
    links.new(ramp.outputs["Color"], mix.inputs[2])
    links.new(mix.outputs["Color"], color)
    return mat


def _palette():
    wool_colors = dict(
        Gold="FFB941",
        Honey="E48B29",
        Chestnut="924022",
        Cocoa="512225",
        Milk="FFE2A0",
        Petal="F88868",
        Mint="49CDAA",
        Sea="239983",
        Lime="B3ECAB",
        Peach="FC7C55",
        Vanilla="FFE9AA",
    )
    mats = {k: make_stylized_coat_mat("Visitor_" + k, color) for k, color in wool_colors.items()}
    mats.update(
        Neck=_spots("Giraffe_NeckFelt", 15.0, sewn=True),
        Hide=_spots("Giraffe_Hide", 3.75),
        White=make_pbr_mat("Visitor_Porcelain", "FFF8E5", rough=0.23),
        Amber=make_pbr_mat("Visitor_Hazel", "733C25", rough=0.22, coat=0.4),
        Ink=make_pbr_mat("Visitor_Ink", "211721", rough=0.21, coat=0.46),
        Shine=make_pbr_mat("Visitor_Glint", "FFFFFF", emit_hex="FFFFFF", emit_strength=0.8),
    )
    return mats


def _neck_path(bend):
    """Arc-length parameterised bow. Let the middle arc lean out past the shoulder."""
    angle = 3.98 * bend
    start = np.array([0.0, -0.05, 0.32])
    if not angle:
        return np.linspace(start, [0.0, -0.05, 0.943], 49)
    end = start + 0.623 / angle * np.array([0.0, cos(angle) - 1, sin(angle)])
    shoulder = np.array([0.071 * bend**2, 0.0, 0.21 + 0.08 * bend])
    nape = np.array([0.25 * bend**3, 0.11 * sin(0.7 * pi * bend), -0.22 * cos(0.8 * pi * bend)])
    u = np.linspace(0.0, 1.0, 129)[:, None]
    straight = (1 - u) ** 2 * (1 + 2 * u) * start + u**2 * (3 - 2 * u) * end
    handles = 3 * u * (1 - u) * ((1 - u) * shoulder + u * nape)
    lo, hi = 0.0, 2.0
    for _ in range(18):
        k = (lo + hi) / 2
        path = straight + k * handles
        dist = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        if dist[-1] < 0.623:
            lo = k
        else:
            hi = k
    samples = np.linspace(0.0, dist[-1], 49)
    return np.column_stack([np.interp(samples, dist, col) for col in path.T])


def _sweep(name, parent, mat, paths, radii, sides=20):
    """Parallel transport keeps a material seam stable through the shape library."""
    rings = len(radii)
    angles = np.arange(sides) * (2 * pi / sides)
    coords = []
    for path in paths:
        tangents = [V(row).normalized() for row in np.gradient(path, axis=0)]
        prev = V((0.0, 0.0, 1.0))
        across = V((1.0, 0.0, 0.0))
        surface = []
        for pt, normal, radius in zip(path, tangents, radii, strict=True):
            across = prev.rotation_difference(normal) @ across
            prev = normal
            surface.append(
                pt
                + radius
                * (np.outer(np.cos(angles), across) + np.outer(np.sin(angles), normal.cross(across)))
            )
        coords.append(np.vstack(surface).astype("f"))
    mesh = bpy.data.meshes.new(name + "_Mesh")
    faces = []
    for i in range(rings - 1):
        for j in range(sides):
            a = i * sides + j
            b = i * sides + (j + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.extend([tuple(reversed(range(sides))), tuple(range((rings - 1) * sides, rings * sides))])
    mesh.from_pydata(coords[0].tolist(), [], faces)
    mesh.update()
    set_smooth(mesh)
    mesh.attributes.new("Rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", coords[0].ravel())
    obj = assign_mat(make_obj(name, mesh, parent), mat)
    obj.shape_key_add(name="Basis")
    keys = []
    for i, co in enumerate(coords[1:], 1):
        key = obj.shape_key_add(name=f"{name}_{i:02d}", from_mix=False)
        key.data.foreach_set("co", co.ravel())
        keys.append(key)
    return obj, keys


def _strand(name, parent, mat, pts, radii):
    return make_tube_along_points(name, mat, pts, [(r, r) for r in radii], parent=parent, segs=12)


def _eyes(prefix, head, mat, half, y, z, radius):
    pair = []
    for sign, side in [(-1, "L"), (1, "R")]:
        base = prefix + "_" + side
        socket = make_obj(base + "_Socket", parent=head, loc=(sign * half, y, z))
        pivot = make_obj(base + "_Look", parent=socket)
        r = radius
        make_sphere(base + "_Eye", mat["White"], socket, scale=(r, r, r))
        make_sphere(
            base + "_Iris", mat["Amber"], pivot, (0, -0.83 * r, 0), (0.61 * r, 0.21 * r, 0.65 * r)
        )
        make_sphere(
            base + "_Pupil", mat["Ink"], pivot, (0, -0.95 * r, 0), (0.48 * r, 0.122 * r, 0.52 * r)
        )
        for i, (dx, dz, size) in enumerate([(-0.18, 0.22, 0.142), (0.18, -0.18, 0.062)]):
            make_sphere(
                f"{base}_Catch{i}",
                mat["Shine"],
                pivot,
                (dx * r, -1.042 * r, dz * r),
                (size * r, 0.41 * size * r, size * r),
                segs=16,
                rings=10,
            )
        pair.append((socket, pivot))
    return pair


def _giraffe_face(rig, mat, fur):
    head = rig["head"]
    fur.append(
        (make_sphere("Giraffe_Crown", mat["Gold"], head, scale=(0.113, 0.103, 0.122)), 15500, 0.0045)
    )
    fur.append(
        (
            make_sphere(
                "Giraffe_Muzzle", mat["Milk"], head, (0, -0.107, -0.048), (0.094, 0.063, 0.062)
            ),
            4900,
            0.0033,
        )
    )
    rig["eyes"] = _eyes("Giraffe", head, mat, 0.045, -0.083, 0.031, 0.033)
    rig["lids"], rig["ears"], rig["brows"] = [], [], []
    for (socket, _), sign, side in zip(rig["eyes"], (-1, 1), ("L", "R"), strict=True):
        base = "Giraffe_" + side
        rig["lids"].append(
            [
                make_eyelid_shell(base + "_Lid" + str(i), mat["Gold"], socket, 0.038, upper=not i)
                for i in (0, 1)
            ]
        )
        brow = _strand(
            base + "_Brow",
            head,
            mat["Chestnut"],
            [
                (-0.022, 0, 0),
                (-0.011, -0.003, 0.005),
                (0, -0.004, 0.007),
                (0.011, -0.003, 0.006),
                (0.022, 0, 0.001),
            ],
            [0.001, 0.004, 0.0047, 0.004, 0.001],
        )
        rig["brows"].append(brow)
        make_sphere(
            base + "_Nostril",
            mat["Chestnut"],
            head,
            (0.033 * sign, -0.1645, -0.036),
            (0.009, 0.0036, 0.0063),
            (0, -0.34 * sign, 0.29 * sign),
        )
        make_sphere(
            base + "_Blush",
            mat["Petal"],
            head,
            (0.082 * sign, -0.072, -0.020),
            (0.023, 0.006, 0.011),
            (0, 0, 0.715 * sign),
        )
        for i, (x, z, r) in enumerate(
            [(0.056, -0.054, 0.0036), (0.066, -0.048, 0.003), (0.063, -0.060, 0.0023)]
        ):
            dy = 0.063 * sqrt(1 - (x / 0.094) ** 2 - ((z + 0.048) / 0.062) ** 2)
            make_sphere(
                f"{base}_Freckle{i}",
                mat["Honey"],
                head,
                (sign * x, -0.107 - dy, z),
                (r, r, r),
                segs=12,
                rings=8,
            )
        ear = make_obj(base + "_EarPivot", parent=head, loc=(0.084 * sign, -0.003, 0.058))
        rig["ears"].append(ear)
        outer = make_loft(
            base + "_Ear",
            mat["Gold"],
            [
                (0, 0.007, 0.007, 0, 0),
                (0.033, 0.029, 0.019, 0, 0),
                (0.065, 0.027, 0.017, 0, 0),
                (0.087, 0.013, 0.01, 0, 0),
                (0.098, 0.001, 0.001, 0, 0),
            ],
            parent=ear,
        )
        fur.append((add_subsurf(outer, 1), 1400, 0.0036))
        make_sphere(base + "_EarLining", mat["Petal"], ear, (0, -0.013, 0.052), (0.017, 0.0065, 0.034))
        _strand(
            base + "_Ossicone",
            head,
            mat["Honey"],
            [(0.045 * sign, 0, 0.093), (0.053 * sign, 0, 0.121), (0.061 * sign, 0, 0.153)],
            [0.018, 0.014, 0.011],
        )
        cap = make_sphere(
            base + "_Pom", mat["Chestnut"], head, (0.061 * sign, 0, 0.159), (0.021, 0.021, 0.022)
        )
        fur.append((cap, 1080, 0.004))
    for i, x in enumerate([-0.019, 0.002, 0.023]):
        tuft = _strand(
            f"Giraffe_Quiff{i}",
            head,
            mat["Chestnut"],
            [
                (x, -0.035, 0.112),
                (x + 0.012, -0.059, 0.117),
                (x + 0.008, -0.076, 0.105),
                (x - 0.008, -0.085, 0.086 + 0.006 * i),
            ],
            [0.012, 0.017, 0.011, 0.001],
        )
        fur.append((tuft, 530, 0.0033))
    u = np.linspace(-1, 1, 19)
    lips = []
    for joy in (0.0, 1.0):
        x = u * (0.027 + 0.021 * joy)
        z = -0.067 - 0.012 * joy + (0.003 + 0.016 * joy) * u**2
        y = -0.1088 - 0.063 * np.sqrt(1 - (x / 0.094) ** 2 - ((z + 0.048) / 0.062) ** 2)
        lips.append(np.column_stack([x, y, z]))
    _, (rig["smile"],) = _sweep("Giraffe_Smile", head, mat["Cocoa"], lips, 0.003 - 0.0013 * u**6, 12)


def _giraffe(rig, mat, fur):
    root = rig["giraffe"] = make_obj("Giraffe_Root", loc=(0.18, 0.08, 0))
    root["asset_id"] = "character.giraffe"
    rig["head"] = make_obj("Giraffe_Head", parent=root)
    body = make_sphere("Giraffe_Body", mat["Hide"], root, (0, 0, 0.284), (0.113, 0.147, 0.121))
    fur.append((body, 8300, 0.0043))
    make_sphere("Giraffe_Bib", mat["Milk"], root, (0, -0.09, 0.265), (0.083, 0.065, 0.09))
    rig["hooves"] = []
    for i, (x, y) in enumerate([(-0.061, -0.072), (0.061, -0.072), (-0.061, 0.075), (0.061, 0.075)]):
        _strand(
            f"Giraffe_Leg{i}",
            root,
            mat["Gold"],
            [(x, y, 0.025), (x, y, 0.134), (x, y, 0.265)],
            [0.024, 0.022, 0.035],
        )
        make_sphere(f"Giraffe_Cuff{i}", mat["Milk"], root, (x, y, 0.057), (0.025, 0.025, 0.028))
        hoof = make_loft(
            f"Giraffe_Hoof{i}",
            mat["Cocoa"],
            [
                (0.0, 0.027, 0.035, 0, 0),
                (0.007, 0.03, 0.038, 0, 0),
                (0.036, 0.028, 0.033, 0, 0.004),
                (0.045, 0.022, 0.023, 0, 0.008),
            ],
            parent=root,
            loc=(x, y - 0.008, 0),
        )
        rig["hooves"].append(hoof)
    tail = rig["tail"] = make_obj("Giraffe_Tail", parent=root, loc=(0.061, 0.097, 0.299))
    _strand(
        "Giraffe_TailCord",
        tail,
        mat["Gold"],
        [(0, 0, 0), (0.069, 0.022, 0.007), (0.09, 0.029, -0.028), (0.088, 0.03, -0.075)],
        [0.012, 0.007, 0.006, 0.005],
    )
    fur.append(
        (
            make_sphere(
                "Giraffe_Tassel", mat["Chestnut"], tail, (0.088, 0.03, -0.086), (0.014, 0.014, 0.031)
            ),
            860,
            0.004,
        )
    )
    paths = [_neck_path(i / 24) for i in range(25)]
    rig["ends"] = [V(path[-1]) for path in paths]
    u = np.linspace(0, 1, len(paths[0]))
    rig["neck"], rig["bends"] = _sweep(
        "Giraffe_Neck", root, mat["Neck"], paths, 0.044 + 0.023 * (1 - u) ** 4 + 0.008 * u**7, 28
    )
    _giraffe_face(rig, mat, fur)


def _snail(rig, mat, fur):
    root = rig["snail"] = make_obj("Snail_Root")
    root["asset_id"] = "character.snail"
    rig["sole"] = make_sphere("Snail_Sole", mat["Lime"], root, (-0.005, 0, 0.008), (0.06, 0.029, 0.008))
    fur.append(
        (
            make_sphere("Snail_Foot", mat["Mint"], root, (-0.004, 0, 0.015), (0.057, 0.028, 0.011)),
            920,
            0.0019,
        )
    )
    shell = rig["shell"] = make_obj("Snail_Shell", parent=root, loc=(-0.018, 0, 0.049))
    fur.append(
        (make_sphere("Snail_Whorl", mat["Peach"], shell, scale=(0.038, 0.032, 0.038)), 1800, 0.0021)
    )
    theta = np.linspace(0.45 * pi, 4.17 * pi, 116)
    radius = np.linspace(0.002, 0.035, len(theta))
    for side in (-1, 1):
        spiral = np.column_stack(
            [
                radius * np.cos(theta),
                side * 0.032 * np.sqrt(1 - (radius / 0.038) ** 2),
                radius * np.sin(theta),
            ]
        )
        _strand(
            "Snail_Thread" + str(side),
            shell,
            mat["Vanilla"],
            spiral,
            np.linspace(0.002, 0.0038, len(theta)),
        )
    head = rig["snail_head"] = make_obj("Snail_Head", parent=root)
    rig["stem"] = make_sphere("Snail_Stem", mat["Mint"], root)
    fur.append(
        (make_sphere("Snail_Cheeks", mat["Mint"], head, scale=(0.024, 0.021, 0.020)), 960, 0.0018)
    )
    rig["buttons"] = _eyes("Snail", head, mat, 0.013, -0.002, 0.026, 0.0116)
    for side in (-1, 1):
        x = side * 0.013
        _strand(
            "Snail_Feeler" + str(side),
            head,
            mat["Sea"],
            [(0.66 * x, 0, 0.012), (x, 0, 0.033)],
            [0.0048, 0.0035],
        )
        make_sphere(
            "Snail_Rose" + str(side),
            mat["Petal"],
            head,
            (0.015 * side, -0.016, -0.0005),
            (0.004, 0.002, 0.0028),
            (0, 0, 0.6 * side),
        )
    _strand(
        "Snail_Grin",
        head,
        mat["Cocoa"],
        [
            (-0.008, -0.020, 0),
            (-0.005, -0.0205, -0.004),
            (0, -0.0205, -0.0052),
            (0.005, -0.0205, -0.004),
            (0.008, -0.020, 0),
        ],
        [0.0007, 0.0013, 0.0014, 0.0013, 0.0007],
    )


def _collect(root):
    """Keep one self-contained, appendable collection per guest in an editable film."""
    scene = bpy.context.scene.collection
    group = bpy.data.collections.new(root["asset_id"])
    scene.children.link(group)
    group["asset_id"] = root["asset_id"]
    group["version"] = root["version"] = "1.0.0"
    for obj in [root, *root.children_recursive]:
        group.objects.link(obj)
        scene.objects.unlink(obj)


def setup(ctx):
    """Allocate both rigs once, before the timeline enumerates editable channels."""
    if "visitors" in ctx:
        return ctx["visitors"]
    rig, fur, mat = {}, [], _palette()
    _giraffe(rig, mat, fur)
    _snail(rig, mat, fur)
    bpy.context.view_layer.update()
    rng = np.random.default_rng(2704)
    for obj, count, length in fur:
        wool(obj, rng, count, length)
    for actor in ("giraffe", "snail"):
        _collect(rig[actor])
    ctx["visitors"] = rig
    pose(ctx, 0.0, 0.0, (0.12, -1.0, 0.8), 0.15, 0.0, 0.0, 0.0)
    return rig


def _center(eyes):
    a, b = (socket.matrix_world.translation for socket, _ in eyes)
    return a.lerp(b, 0.5)


def pose(ctx, bend, blink, gaze, smile, snail_x, snail_lift, t, portrait=0.):
    """Pose unit controls at time t (seconds). Return eye centres in world metres."""
    rig = ctx["visitors"]
    if len(gaze) != 3 or not np.isfinite([bend, blink, smile, snail_x, snail_lift, t, *gaze]).all():
        raise ValueError("Visitor controls and the 3D gaze target must be finite")
    bend, blink, smile, lift = (min(1.0, max(0.0, v)) for v in (bend, blink, smile, snail_lift))
    step = len(rig["bends"]) * bend
    i = min(int(step), len(rig["bends"]) - 1)
    for j, key in enumerate(rig["bends"], 1):
        key.value = max(0.0, 1 - abs(step - j))
    head = rig["head"]
    head.location = rig["ends"][i].lerp(rig["ends"][i + 1], step - i) + V(
        (0, -0.016, -0.005 + 0.002 * sin(3 * t))
    )
    head.rotation_euler = (
        0.04 + 0.31 * sin(pi * bend) - 0.085 * smile,
        0.034 * sin(2.5 * t) - 0.19 * bend,
        -0.175 + 0.13 * bend - 0.54 * portrait,
    )
    rig["tail"].rotation_euler.y = 0.19 * sin(3 * t) + 0.23 * sin(pi * bend)
    rig["smile"].value = smile
    for j, sign in enumerate((-1, 1)):
        upper, lower = rig["lids"][j]
        upper.rotation_euler.x = -1.38 * (1 - blink) + 0.035 * blink
        lower.rotation_euler.x = (1.27 - 0.26 * smile) * (1 - blink) - 0.035 * blink
        brow = rig["brows"][j]
        brow.location = (0.046 * sign, -0.066, 0.079 + 0.005 * smile - 0.008 * blink)
        brow.rotation_euler = (0, sign * (0.16 - 0.13 * smile), sign * 0.54)
        rig["ears"][j].rotation_euler = (
            0.11,
            sign * (1.06 + 0.06 * sin(4 * t + sign) + 0.18 * sin(pi * bend)),
            sign * 0.18,
        )
    rig["snail"].location = (snail_x, -0.29, 0)
    rig["shell"].rotation_euler.y = 0.065 * sin(4 * t) - 0.13 * lift
    small = rig["snail_head"]
    small.location = (0.031 + 0.005 * lift, -0.006, 0.036 + 0.023 * lift + 0.0017 * sin(5 * t))
    small.rotation_euler = (-0.065 - 0.19 * lift, -0.055 * sin(3 * t), 0.17 + 0.21 * lift - 0.88 * portrait)
    base = V((0.03, 0, 0.014))
    stem = rig["stem"]
    stem.location = (base + small.location) * 0.5
    stem.scale = (0.015, 0.016, 0.009 + 0.5 * (small.location - base).length)
    # A circular cross-section allows a single shortest rotation with no roll.
    stem.rotation_euler = V((0, 0, 1)).rotation_difference(small.location - base).to_euler()
    bpy.context.view_layer.update()
    target = _center(rig["eyes"])
    # Offset from eye height, with a soft vertical limit so a steep downward
    # glance stays distinct from a level look and visible above the muzzle.
    direction = (V(gaze) - target).normalized()
    aim = target + V(
        (
            0.94 * direction.x,
            min(-0.88, direction.y),
            direction.z * (0.19 + 0.22 * abs(direction.z) ** 3),
        )
    )
    for _, pivot in rig["eyes"]:
        _aim_eyeball(pivot, aim, 0.43, 0.36)
    for _, pivot in rig["buttons"]:
        _aim_eyeball(pivot, target.lerp(V(gaze), portrait), 0.38, 0.44)
    bpy.context.view_layer.update()
    return target, _center(rig["buttons"])
