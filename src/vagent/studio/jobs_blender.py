"""Run inside a factory-started offline Blender process, never from a project script."""
import json
from pathlib import Path
import sys


def render(work: Path) -> None:
    import bpy

    spec = json.loads((work / "request.json").read_text())
    scene = bpy.context.scene
    first, stop = spec["first"], spec["stop"]
    if first + 1 < scene.frame_start or stop > scene.frame_end:
        raise ValueError("Shot exceeds the baked scene range")
    render = scene.render
    render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    render.use_compositing = False
    render.use_sequencer = False
    render.use_multiview = False
    render.use_motion_blur = False
    render.use_file_extension = True
    render.use_stamp = False
    render.use_border = False
    render.film_transparent = False
    render.resolution_percentage = 100
    render.resolution_x, render.resolution_y = spec["width"], spec["height"]
    render.image_settings.file_format = "JPEG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.quality = 92
    if spec["clay"]:
        world = bpy.data.worlds.new("Preview world")
        world.color = (0.55, 0.55, 0.55)
        scene.world = world
        neutral = bpy.data.materials.new("White model")
        neutral.diffuse_color = (0.73, 0.73, 0.73, 1)
        neutral.roughness = 0.8
        for layer in scene.view_layers:
            layer.material_override = neutral
        for obj in scene.objects:
            if obj.type == "LIGHT":
                obj.hide_render = True
        light = bpy.data.lights.new("Key light", "SUN")
        light.energy = 2.4
        obj = bpy.data.objects.new("Preview key", light)
        scene.collection.objects.link(obj)
        obj.rotation_euler = (0.8, 0.2, -0.6)
    for index, frame in enumerate(range(first + 1, stop + 1)):
        scene.frame_set(frame)
        if scene.camera is None:
            raise ValueError("A camera is required for a shot preview")
        render.filepath = str(work / f"{index:06d}.jpg")
        bpy.ops.render.render(write_still=True)
        (work / "progress").write_text(str(index + 1))


if __name__ == "__main__":
    render(Path(sys.argv[sys.argv.index("--") + 1]))
