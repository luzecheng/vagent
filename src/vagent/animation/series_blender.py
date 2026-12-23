"""Cycles defaults and look-dev lighting rigs for new episodes. Importable directly by Blender without Vagent."""

from math import cos, radians, sin


def _clamp(value, lo, hi):
    return max(lo, min(hi, float(value)))


def _spherical_pos(target, azimuth_deg, elevation_deg, radius):
    """Convert camera-relative azimuth/elevation (deg) into Blender world XYZ around target.

    Convention: camera looks toward +Y from -Y, so azimuth=0 is front (-Y),
    negative azimuth is camera-left (-X), positive azimuth is camera-right (+X),
    +-180 is backlight (+Y).
    """
    az = radians(float(azimuth_deg))
    el = radians(_clamp(elevation_deg, 5.0, 85.0))
    horiz = float(radius) * cos(el)
    return (
        target[0] + horiz * sin(az),
        target[1] - horiz * cos(az),
        target[2] + float(radius) * sin(el),
    )


def apply_lookdev(scene, spec, *, target=None, radius=4.5):
    """Apply a structured look-dev lighting & DOF spec (direction, color temp, DOF) to Blender.

    Strictly adjusts lights, world background, camera DOF and exposure. Never loads or binds
    any reference image as a texture or material node.
    """
    if not isinstance(spec, dict):
        return scene
    import bpy
    from mathutils import Vector

    stage_target = tuple(target) if target is not None else tuple(spec.get("stage_target") or (0.0, 0.0, 1.0))

    def _aim_object(obj, loc):
        obj.location = loc
        obj.rotation_euler = (Vector(stage_target) - obj.location).to_track_quat("-Z", "Y").to_euler()

    existing_lights = [obj for obj in scene.objects if obj.type == "LIGHT"]
    role_slots = [
        ("key_light", ("LookDev · Key", ("Window", "Softbox · sky", "Key"))),
        ("fill_light", ("LookDev · Fill", ("Bounce", "Eye light", "Fill"))),
        ("rim_light", ("LookDev · Rim", ("Hair rim", "Rim · sun", "Rim"))),
    ]
    used = set()
    for idx, (slot, (default_name, match_names)) in enumerate(role_slots):
        cfg = spec.get(slot)
        if not isinstance(cfg, dict):
            continue
        obj = next(
            (o for o in existing_lights if o.name not in used and any(m.lower() in o.name.lower() for m in match_names)),
            None,
        )
        if obj is None and idx < len(existing_lights):
            cand = existing_lights[idx]
            if cand.name not in used:
                obj = cand
        if obj is None:
            data = bpy.data.lights.new(default_name, "AREA")
            data.shape = "DISK"
            obj = bpy.data.objects.new(default_name, data)
            scene.collection.objects.link(obj)
        used.add(obj.name)
        lamp = obj.data
        if lamp.type == "AREA":
            lamp.shape = "DISK"
            if "size" in cfg:
                lamp.size = _clamp(cfg["size"], 0.2, 10.0)
        if "energy" in cfg:
            lamp.energy = _clamp(cfg["energy"], 10.0, 3000.0)
        rgb = cfg.get("rgb_linear")
        if isinstance(rgb, (list, tuple)) and len(rgb) == 3:
            lamp.color = tuple(_clamp(c, 0.0, 1.0) for c in rgb)
        if "azimuth_deg" in cfg and "elevation_deg" in cfg:
            r = _clamp(cfg.get("distance", radius), 1.5, 16.0)
            _aim_object(obj, _spherical_pos(stage_target, cfg["azimuth_deg"], cfg["elevation_deg"], r))

    world_cfg = spec.get("world")
    if isinstance(world_cfg, dict):
        if scene.world is None:
            scene.world = bpy.data.worlds.new("LookDev · World")
        scene.world.use_nodes = True
        bg = scene.world.node_tree.nodes.get("Background")
        if bg is not None:
            rgb = world_cfg.get("rgb_linear")
            if isinstance(rgb, (list, tuple)) and len(rgb) == 3:
                bg.inputs["Color"].default_value = (*(_clamp(c, 0.0, 1.0) for c in rgb), 1.0)
            if "strength" in world_cfg:
                bg.inputs["Strength"].default_value = _clamp(world_cfg["strength"], 0.05, 3.0)

    dof_cfg = spec.get("camera_dof")
    cam = scene.camera
    if isinstance(dof_cfg, dict) and cam is not None and cam.data is not None:
        if "lens_mm" in dof_cfg and cam.data.type == "PERSP":
            cam.data.lens = _clamp(dof_cfg["lens_mm"], 18.0, 135.0)
        if "use_dof" in dof_cfg:
            cam.data.dof.use_dof = bool(dof_cfg["use_dof"])
        if "aperture_fstop" in dof_cfg:
            cam.data.dof.aperture_fstop = _clamp(dof_cfg["aperture_fstop"], 1.2, 16.0)
        if "aperture_blades" in dof_cfg:
            cam.data.dof.aperture_blades = int(_clamp(dof_cfg["aperture_blades"], 5, 12))
        if "focus_distance" in dof_cfg and float(dof_cfg["focus_distance"]) > 0.2:
            cam.data.dof.focus_distance = _clamp(dof_cfg["focus_distance"], 0.5, 50.0)

    cm_cfg = spec.get("color_management")
    if isinstance(cm_cfg, dict):
        if "exposure" in cm_cfg:
            scene.view_settings.exposure = _clamp(cm_cfg["exposure"], -2.5, 2.0)
        if cm_cfg.get("look"):
            try:
                scene.view_settings.look = str(cm_cfg["look"])
            except (TypeError, ValueError):
                pass
    return scene


def _is_curly(profile):
    if profile["id"] not in ("curly", "wildheart"):
        raise ValueError(f"Unknown series profile: {profile['id']}")
    return profile["id"] == "curly"


def configure(scene, profile, *, preview=False):
    """Set image formation only. Keep the host device, frame range and output path."""
    curly = _is_curly(profile)
    r = scene.render
    r.engine = "CYCLES"
    r.resolution_x, r.resolution_y = profile["width"], profile["height"]
    r.resolution_percentage = 50 if preview else 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.fps, r.fps_base = profile["fps"], 1.0
    r.use_motion_blur = False
    r.use_persistent_data = True
    r.image_settings.file_format = "JPEG"
    r.image_settings.quality = 96

    cy = scene.cycles
    cy.samples = profile["samples"]
    cy.max_bounces = 3 if curly else 1
    cy.diffuse_bounces = 1
    cy.glossy_bounces = 2 if curly else 1
    cy.transparent_max_bounces = 4 if curly else 8
    cy.sample_clamp_indirect = 3
    cy.use_animated_seed = False
    cy.use_adaptive_sampling = False
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    cy.denoising_use_gpu = cy.device == "GPU"
    cy.denoising_quality = "BALANCED" if curly else "FAST"
    cy.denoising_prefilter = "FAST"

    view = scene.view_settings
    view.view_transform = "AgX"
    view.look = "AgX - Medium High Contrast"
    view.exposure = profile["exposure"]
    return scene


def _linear(hex_color):
    # The valley's palette was authored with a 2.2 transfer curve.
    return tuple((v / 255) ** 2.2 for v in bytes.fromhex(hex_color))


_STUDIO = (
    ("Window", (-0.66, -2.16, 3.42), 250, 2.55, (1, 0.855, 0.665)),
    ("Bounce", (3.29, -2.62, 1.59), 118, 2.31, (0.72, 0.88, 1)),
    ("Hair rim", (2.09, 0.77, 2.61), 221, 1.88, (1, 0.75, 0.40)),
)
_VALLEY = (
    ("Softbox · sky", (-3, -4, 6), 480, 4.6, _linear("ffe1b4")),
    ("Rim · sun", (2, 3.2, 4.4), 1150, 2.7, _linear("ffac65")),
    ("Eye light", (2, -4, 2.5), 138, 3, _linear("c6e4ff")),
)


def install_stage(scene, profile):
    """Fill absent world, light rig and camera independently. Return the active camera."""
    curly = _is_curly(profile)
    import bpy
    from mathutils import Vector

    def aim(data, location, target):
        obj = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    if scene.world is None:
        world = bpy.data.worlds.new("Soft sky · gold bounce" if curly else "Twilight air")
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        color = (0.77, 0.835, 0.99) if curly else _linear("c1ddff")
        bg.inputs["Color"].default_value = (*color, 1)
        bg.inputs["Strength"].default_value = 0.48 if curly else 0.68
        scene.world = world

    if not any(obj.type == "LIGHT" for obj in scene.objects):
        target = (1.29, 0, 0.74) if curly else (0, 0, 1)
        for name, location, power, size, color in _STUDIO if curly else _VALLEY:
            lamp = bpy.data.lights.new(name, "AREA")
            lamp.shape = "DISK"
            lamp.energy, lamp.size, lamp.color = power, size, color
            aim(lamp, location, target)

    if scene.camera is None:
        scene.camera = next((obj for obj in scene.objects if obj.type == "CAMERA"), None)
    if scene.camera is None:
        data = bpy.data.cameras.new("Atelier" if curly else "Valley · widescreen")
        if curly:
            data.type, data.ortho_scale = "ORTHO", 2.56
            target = Vector((1.28, 0, 0.72))
            eye = target + Vector((0, -10 * cos(0.055), 10 * sin(0.055)))
        else:
            data.sensor_fit, data.sensor_height, data.lens = "VERTICAL", 36, 50
            eye, target = (0, -5.8, 1.29), (0, 0, 1.27)
            data.dof.use_dof = True
            data.dof.aperture_fstop, data.dof.aperture_blades = 1.55, 8
            data.dof.focus_distance = (Vector((0, -0.64, 1.38)) - Vector(eye)).length
        scene.camera = aim(data, eye, target)
    return scene.camera
