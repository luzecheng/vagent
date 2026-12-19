"""Cycles defaults for new episodes. Importable directly by Blender without Vagent."""

from math import cos, sin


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
