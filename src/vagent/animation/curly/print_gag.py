"""The instant print, filmed on the walnut counter. Pose uses the episode clock.

The emulsion is a packed photograph. The corners roll in opposite directions
about diagonal tangents, using additive shape keys on disjoint areas of the
same sheet. All motion is local TRS, shape-key weights and camera focal length.
"""

from __future__ import annotations

from math import pi, sin, cos, sqrt
from pathlib import Path

import bpy
from mathutils import Vector
import numpy as np

from kit import (
    D,
    S,
    assign_mat,
    configure_cycles_metal,
    make_box,
    make_capsule,
    make_cylinder,
    make_obj,
    make_pbr_mat,
    make_sphere,
    make_stylized_coat_mat,
    rgb,
    set_smooth,
    smootherstep,
    smoothstep,
    spring_impulse,
    lerp,
)
from felt import wool


def _desk():
    wood = make_pbr_mat("Print_Walnut", "80502C", rough=0.50, coat=0.12, coat_rough=0.35)
    nt = wood.node_tree
    coord = nt.nodes.new("ShaderNodeTexCoord")
    scale = nt.nodes.new("ShaderNodeVectorMath")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = (10, 200, 30)
    nt.links.new(coord.outputs["Object"], scale.inputs[0])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.9
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Distortion"].default_value = 0.38
    nt.links.new(scale.outputs[0], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = rgb("5B2C14")
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = rgb("C1763B")
    nt.links.new(noise.outputs["Fac"], ramp.inputs[0])
    bsdf = nt.nodes["Principled BSDF"]
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.0003
    bump.inputs["Strength"].default_value = 0.24
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    for i in range(-2, 4):
        make_box(
            f"Walnut_Board_{i}",
            wood,
            loc=(i * 0.051, 0.016 + i * 0.118, -0.009),
            size=(0.89, 0.1178, 0.018),
            bevel=0.00045,
        )
    make_box(
        "Walnut_Core", make_pbr_mat("Dark_Seams", "231109"), loc=(0, 0.045, -0.028), size=(0.8, 0.78, 0.02)
    )


def _instant_camera():
    """The face and eject rollers of the same teal and brass studio camera."""
    camera = make_obj("InstantCamera_Insert", loc=(0, 0.104, 0))
    teal = make_pbr_mat("Print_Enamel", "1D6D7A", rough=0.30, coat=0.45, coat_rough=0.14)
    brass = make_pbr_mat("Print_Brass", "D8A440", rough=0.26, metallic=0.85)
    rubber = make_pbr_mat("Print_Rubber", "17191B", rough=0.35)
    glass = make_pbr_mat("Print_Optics", "0A2436", rough=0.22, coat=0.41, coat_rough=0.21)
    ruby = make_pbr_mat("Print_Button", "BA1919", rough=0.22, coat=0.57)

    def block(name, mat, xyz, size, bevel):
        return make_box(name, mat, camera, xyz, size, bevel=bevel)

    def disk(name, mat, x, y, z, r, d):
        return make_cylinder(name, mat, camera, (x, y, z), r, r, d, segs=80, rot=(pi / 2, 0, 0))

    # The case extends behind the rollers so the paper can physically slide out.
    block("UpperCase", teal, (0, 0.094, 0.073), (0.175, 0.188, 0.127), 0.009)
    block("TopSeam", brass, (0, 0.094, 0.136), (0.165, 0.18, 0.004), 0.0012)
    block("LowerCase", teal, (0, 0.094, 0.002), (0.17, 0.187, 0.004), 0.0013)
    for side in (-1, 1):
        block("Roller_Housing", teal, (0.074 * side, 0.015, 0.012), (0.024, 0.029, 0.020), 0.004)
        block("Slot_End", brass, (0.061 * side, -0.002, 0.008), (0.006, 0.009, 0.015), 0.0017)
        disk("Case_Fastener", brass, 0.068 * side, -0.001, 0.039, 0.0038, 0.003)
        block("Screw_Head", rubber, (0.068 * side, -0.00255, 0.039), (0.004, 0.0004, 0.00075), 0.00016)
    block("Print_Aperture", rubber, (0, 0.0025, 0.0075), (0.121, 0.003, 0.010), 0.0008)
    block("Slot_Top", brass, (0, -0.002, 0.014), (0.124, 0.009, 0.008), 0.002)
    block("Slot_Base", brass, (0, -0.002, 0.0022), (0.124, 0.009, 0.0039), 0.0013)
    for name, mat, y, r, d in [
        ("Barrel", rubber, -0.002, 0.046, 0.009),
        ("Lens_Ring", brass, -0.007, 0.044, 0.009),
        ("Lens_Black", rubber, -0.012, 0.038, 0.009),
        ("Lens_Line", brass, -0.017, 0.034, 0.002),
        ("Inner_Barrel", rubber, -0.018, 0.032, 0.002),
        ("Glass_Rim", glass, -0.0195, 0.028, 0.002),
    ]:
        disk(name, mat, 0, y, 0.078, r, d)
    make_sphere("Lens_Glass", glass, camera, (0, -0.019, 0.078), (0.027, 0.007, 0.027))
    block("Finder_Rim", brass, (-0.062, -0.002, 0.107), (0.030, 0.008, 0.021), 0.003)
    block("Finder_Glass", glass, (-0.062, -0.006, 0.107), (0.023, 0.003, 0.015), 0.001)
    make_cylinder("Shutter_Base", brass, camera, (0.053, 0.027, 0.139), 0.018, 0.018, 0.009)
    make_cylinder("Shutter", ruby, camera, (0.053, 0.027, 0.147), 0.015, 0.014, 0.010)
    # Knurled metal focus ring catches the light when the view tilts down.
    for i in range(56):
        a = i * 2 * pi / 56
        rib = block(
            "Barrel_Rib",
            rubber,
            (0.036 * cos(a), -0.016, 0.078 + 0.036 * sin(a)),
            (0.0028, 0.0022, 0.00082),
            0.0003,
        )
        rib.rotation_euler.y = -a
    return camera


def _emulsion(photo: Path):
    mat = make_pbr_mat("Print_Emulsion", "FFFFFF", rough=0.60, specular=0.065)
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(photo.resolve()), check_existing=False)
    tex.image.pack()
    tex.extension = "EXTEND"
    # Preserve the original black point through a second AgX transform.
    contrast = nt.nodes.new("ShaderNodeGamma")
    contrast.inputs["Gamma"].default_value = 1.115
    nt.links.new(tex.outputs["Color"], contrast.inputs["Color"])
    bsdf = nt.nodes["Principled BSDF"]
    nt.links.new(contrast.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(contrast.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.86
    if hasattr(mat.cycles, "emission_sampling"):
        mat.cycles.emission_sampling = "NONE"
    return mat


W, H = 0.051, 0.083
CURL = 0.044
STEPS = 9


def _sheet(photo):
    stock = make_pbr_mat("Print_Matte", "FFF2DC", rough=0.56, specular=0.19)
    back = make_pbr_mat("Print_Reverse", "F8D7A0", rough=0.62, specular=0.16)
    # Keep every image edge exactly coincident with a row of vertices. Extra
    # resolution is concentrated at the two corners where the paper bends.
    u = np.unique(np.round(np.r_[np.linspace(-W, W, 99), -0.045, 0.045], 7))
    v = np.unique(np.round(np.r_[np.linspace(-H, 0.035, 12), np.linspace(0.035, H, 58), -0.064, 0.077], 7))
    xx, yy = np.meshgrid(u, v)
    vertices = np.column_stack((xx.ravel(), yy.ravel(), np.zeros(xx.size)))
    indices = np.arange(xx.size).reshape(xx.shape)[:-1, :-1].ravel()
    quads = np.stack([indices, indices + 1, indices + 1 + len(u), indices + len(u)], axis=1)
    mesh = D.meshes.new("InstantFilm")
    mesh.from_pydata(vertices.tolist(), [], quads.tolist())
    set_smooth(mesh)
    sheet = assign_mat(make_obj("Photo_Paper", mesh), stock)
    mesh.materials.append(_emulsion(photo))
    mesh.materials.append(back)
    mesh.materials.append(back)
    centers = vertices[quads].mean(axis=1)
    printed = (abs(centers[:, 0]) < 0.045) & (centers[:, 1] < 0.077) & (centers[:, 1] > -0.064)
    mesh.polygons.foreach_set("material_index", printed.astype("i"))
    uv = mesh.uv_layers.new(name="Print")
    # Keep horizontal extent. Trim 9.8% at the feet and 2.1% above the head.
    coords = vertices[quads.ravel(), :2].copy()
    coords[:, 0] = coords[:, 0] / 0.090 + 0.5
    coords[:, 1] = (coords[:, 1] + 0.064) / 0.160 + 0.098
    uv.data.foreach_set("uv", coords.astype("f").ravel())
    mesh.update()
    sheet.shape_key_add(name="Flat")
    curves = {}
    for side, label in [(-1, "Left"), (1, "Right")]:
        # Cylindrical bending conserves arc length. Each side owns just one
        # triangular region, so the two sets of shape keys do not interfere.
        s = np.maximum(0.0, (CURL - (W - side * vertices[:, 0]) - (H - vertices[:, 1])) / sqrt(2))
        keys = []
        for i in range(1, STEPS + 1):
            radius = CURL / sqrt(2) / (5.22 * i / STEPS)
            theta = s / radius
            dx = (radius * np.sin(theta) - s) / sqrt(2)
            bent = vertices + np.column_stack((side * dx, dx, radius * (1 - np.cos(theta))))
            key = sheet.shape_key_add(name=f"{label}_Roll_{i:02}")
            key.data.foreach_set("co", bent.astype("f").ravel())
            keys.append(key)
        curves[side] = keys
    thick = sheet.modifiers.new("Card thickness", "SOLIDIFY")
    thick.thickness = 0.00053
    thick.offset = -1
    thick.material_offset = 2
    thick.material_offset_rim = 2
    return sheet, curves


def _paw():
    """A chestnut sleeve and four articulated espresso fingers, index pointing."""
    fur = make_stylized_coat_mat("Print_Chestnut", "BC4B1B", "ED8543", bump_scale=116)
    dark = make_stylized_coat_mat("Print_Cocoa", "5F2D15", "97512C", bump_scale=44, sheen=0.65)
    root = make_obj("Curly_Print_Gesture")
    arm = make_capsule(
        "Curly_Print_Arm", fur, root, (0.005, 0.049, 0), radius=0.016, length=0.189, rot=(-pi / 2, 0, 0)
    )
    palm = make_sphere("Curly_Print_Palm", dark, root, (0.006, 0.034, 0), (0.019, 0.021, 0.014))
    tip = make_obj("Curly_Print_Index", None, root, (0, 0.024, 0))
    finger = make_sphere("Curly_Print_Fingertip", dark, tip, (0, -0.013, 0), (0.0067, 0.017, 0.0067))
    fingers = []
    for x, y in [(0.011, 0.020), (0.020, 0.025), (-0.009, 0.027)]:
        fingers.append(
            make_sphere(
                "Curly_Print_Finger", dark, root, (x, y, -0.003), (0.006, 0.013, 0.007), rot=(0.18, 0, x * 7)
            )
        )
    bpy.context.view_layer.update()
    rng = np.random.default_rng(6025)
    for obj, count in [(arm, 3800), (palm, 2250), (finger, 740), *((f, 420) for f in fingers)]:
        wool(obj, rng, count, 0.00155 if obj is arm else 0.00082)
    return root, tip


def _light():
    S.world = D.worlds.new("Print_Room")
    S.world.use_nodes = True
    ambient = S.world.node_tree.nodes["Background"]
    ambient.inputs[0].default_value = rgb("85B0B3")
    ambient.inputs[1].default_value = 0.44

    def area(name, point, size, power, tint):
        data = D.lights.new(name, "AREA")
        data.shape = "DISK"
        data.size = size
        data.energy = power
        data.color = rgb(tint)[:3]
        lamp = make_obj(name, data, loc=point)
        lamp.rotation_euler = (Vector((0, 0.032, 0.015)) - lamp.location).to_track_quat("-Z", "Y").to_euler()

    area("Print_Softbox", (-0.27, -0.17, 0.39), 0.28, 5.6, "FFEDD3")
    area("Print_Rim", (0.24, 0.045, 0.25), 0.115, 2.3, "FFC583")
    area("Print_Fill", (0.035, -0.21, 0.23), 0.32, 1.1, "B8EAFF")
    area("Print_Header", (0.085, 0.066, 0.31), 0.095, 1.2, "FFC887")


def setup(photo: Path):
    """Build this insert in the active factory scene and embed its photograph."""
    for obj in list(S.objects):
        D.objects.remove(obj, do_unlink=True)
    configure_cycles_metal(fps=30)
    _desk()
    backdrop = make_pbr_mat("Print_TealBackdrop", "082837", rough=0.88, specular=0.15)
    make_box("Print_Seamless", backdrop, loc=(0, 0.56, 0.24), size=(1.45, 0.01, 0.84))
    _instant_camera()
    _light()
    sheet, keys = _sheet(Path(photo))
    paw, tip = _paw()
    camera = D.cameras.new("Counter_Closeup")
    camera.sensor_fit = "VERTICAL"
    camera.sensor_height = 36.0
    cam = make_obj("Print_Camera", camera)
    S.camera = cam
    ctx = dict(cam=cam, sheet=sheet, keys=keys, paw=paw, tip=tip)
    pose(ctx, 54.46)
    return ctx


def _bend(keys, q):
    for i, k in enumerate(keys, 1):
        k.value = max(0.0, 1 - abs(i - min(1, max(0, q)) * STEPS))


def _crest(paper, side, q):
    """A real point on the curling edge. Follow the tip until it coils under."""
    a = max(0.00001, q * 5.22)
    radius = CURL / sqrt(2) / a
    h = radius * (1 - cos(min(a, pi)))
    inset = 0.5 * CURL - radius * sin(min(a, pi)) / sqrt(2)
    p = Vector((side * (W - inset), H - inset, h))
    return paper.location + paper.rotation_euler.to_matrix() @ p


def _fingertip(paw, tip):
    """Lowest point on the rotated fingertip ellipsoid, in world-space axes."""
    root = paw.rotation_euler.to_matrix()
    rotation = root @ tip.rotation_euler.to_matrix()
    center = root @ tip.location + rotation @ Vector((0, -0.013, 0))
    axis = rotation.transposed() @ Vector((0, 0, 1))
    radii = (0.0067, 0.017, 0.0067)
    normal = Vector([a * r for a, r in zip(axis, radii)]).normalized()
    offset = Vector([n * r for n, r in zip(normal, radii)])
    return center - rotation @ offset


def pose(ctx, t):
    """Absolute episode time, seconds. No dependencies on previous frames."""
    feed = smoothstep(54.48, 55.91, t)
    slide = smootherstep(55.49, 56.00, t)
    flutter = spring_impulse(t - 55.80, 6.5, 0.19)
    paper = ctx["sheet"]
    paper.location = (
        0.0005 * sin(19 * t) * feed * (1 - feed),
        0.184 * (1 - feed) - 0.003 * slide,
        0.0068 - 0.00605 * slide + 0.00018 * flutter,
    )
    paper.rotation_euler = (0.021 * sin(feed * pi), 0.0, -0.024 * slide + 0.004 * flutter)
    r = smoothstep(56.11, 56.54, t)
    r = r * (0.946 + 0.064 * spring_impulse(t - 56.54, 3.8, 0.18))
    l = smoothstep(58.36, 59.21, t)
    l = l * (0.946 + 0.070 * spring_impulse(t - 59.21, 3.9, 0.19))
    # The first corner answers the little tug on the second one.
    r += 0.048 * spring_impulse(t - 59.19, 4.1, 0.22)
    _bend(ctx["keys"][1], r)
    _bend(ctx["keys"][-1], l)

    # The index hovers above the raised corner, checks itself, floats to the
    # other side and hooks the second edge with the pad of the finger.
    reach = smootherstep(56.93, 57.51, t)
    hesitate = smootherstep(57.51, 57.78, t)
    change = smootherstep(57.83, 58.31, t)
    withdraw = smootherstep(59.13, 59.57, t)
    linger = sin(smoothstep(57.51, 57.91, t) * pi)
    lift = sin(change * pi)
    paw = ctx["paw"]
    paw.rotation_euler = (
        0.77 + 0.55 * lift + 0.06 * hesitate,
        0.06 - 0.16 * l,
        -1.17 + 2.43 * change - 0.063 * linger + 0.015 * l,
    )
    tip = ctx["tip"]
    tip.rotation_euler.x = 0.055 * reach - 0.164 * linger + 0.19 * sin(pi * l)
    first = _crest(paper, 1, r) + Vector((0.003, 0.001, 0.004 + 0.006 * hesitate + 0.003 * linger))
    second = _crest(paper, -1, l) + Vector((-0.003 + 0.0018 * l, 0.0008, 0.00035))
    point = Vector((0.106, 0.039, 0.075)).lerp(first, reach)
    point = point.lerp(second, change)
    point.z += 0.056 * lift
    point.y -= 0.038 * lift
    point += Vector((-0.088, 0.003, 0.075)) * withdraw
    paw.location = point - _fingertip(paw, tip)
    # Track the photograph onto the table, then settle in a symmetric framing.
    tilt = smootherstep(54.49, 55.96, t)
    finish = smootherstep(56.08, 59.94, t)
    eye = Vector((0.018, -0.213, 0.188)).lerp(Vector((0.004, -0.115, 0.320)), tilt)
    target = Vector((0, 0.093, 0.060)).lerp(Vector((-0.002, 0.010, 0.003)), tilt)
    target.y -= 0.008 * finish
    eye.x -= 0.004 * finish
    cam = ctx["cam"]
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lerp(47.0, 50.1, tilt) + 2.1 * finish
