"""Render exact-time geometry, lighting and surface proofs in a disposable Blender process."""

from contextlib import contextmanager
import json
from math import isclose, isfinite
from pathlib import Path
import sys


def _check_patch(patch):
    if not isinstance(patch, dict) or patch.keys() - {"lens", "shift_x", "shift_y", "exposure"}:
        raise ValueError("Unknown camera correction")
    if any(type(v) not in (int, float) or not isfinite(v) for v in patch.values()):
        raise ValueError("Camera corrections must be finite numbers")
    if patch.get("lens", 1) <= 0:
        raise ValueError("Lens multiplier must be positive")


@contextmanager
def camera_patch(scene, patch):
    """Apply a relative correction to the active camera *after* seeking the frame."""
    _check_patch(patch)
    if not patch:
        yield
        return
    camera = scene.camera
    if camera is None or camera.type != "CAMERA" or camera.data.type not in ("PERSP", "ORTHO"):
        raise ValueError("Camera correction needs an active perspective or orthographic camera")
    original = camera.data
    data = original
    view = scene.view_settings
    changes = []

    def adjust(target, name, value):
        changes.append((target, name, getattr(target, name), value))
        setattr(target, name, value)
        if not isclose(getattr(target, name), value, rel_tol=1e-6, abs_tol=1e-7):
            raise ValueError(f"Camera correction outside Blender's range for {name}")

    try:
        # Blender re-evaluates camera F-curves during render, silently replacing a
        # lens edit. Freeze only the evaluated camera data for this exposure.
        if patch.keys() - {"exposure"} and original.animation_data is not None:
            data = original.copy()
            data.animation_data_clear()
            camera.data = data
        if "lens" in patch:
            if data.type == "ORTHO":
                adjust(data, "ortho_scale", data.ortho_scale / patch["lens"])
            else:
                adjust(data, "lens", data.lens * patch["lens"])
        for name in ("shift_x", "shift_y"):
            if name in patch:
                adjust(data, name, getattr(data, name) + patch[name])
        if "exposure" in patch:
            adjust(view, "exposure", view.exposure + patch["exposure"])
        yield
        for target, name, _, value in changes:
            if not isclose(getattr(target, name), value, rel_tol=1e-6, abs_tol=1e-7):
                raise ValueError(f"Blender overrode the requested {name} correction")
    finally:
        for target, name, old, _ in reversed(changes):
            setattr(target, name, old)
        if data is not original:
            import bpy

            camera.data = original
            bpy.data.cameras.remove(data)


def _material(bpy, kind):
    material = bpy.data.materials.new(f"Proof · {kind}")
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    if kind == "wire":
        # Cycles evaluates the real triangulated surface at each shading point.
        edges = tree.nodes.new("ShaderNodeWireframe")
        edges.use_pixel_size = True
        edges.inputs["Size"].default_value = 0.8
        palette = tree.nodes.new("ShaderNodeMixRGB")
        palette.inputs[1].default_value = (0.008, 0.022, 0.044, 1)
        palette.inputs[2].default_value = (0.42, 0.85, 1.0, 1)
        tree.links.new(edges.outputs[0], palette.inputs[0])
        shader = tree.nodes.new("ShaderNodeEmission")
        tree.links.new(palette.outputs[0], shader.inputs["Color"])
    else:
        shader = tree.nodes.new("ShaderNodeBsdfDiffuse")
        shader.inputs["Color"].default_value = (0.73, 0.73, 0.73, 1)
    tree.links.new(shader.outputs[0], output.inputs["Surface"])
    return material


def _validate(scene, job):
    total = job.get("total_frames", scene.frame_end)
    if type(total) is not int or scene.frame_start != 1 or total != scene.frame_end:
        raise ValueError(f"Expected Blender timeline 1–{total}")
    frames = job["frames"]
    if (
        not isinstance(frames, list)
        or not frames
        or any(type(n) is not int or not 0 <= n < total for n in frames)
        or len(set(frames)) != len(frames)
    ):
        raise ValueError("Expected distinct zero-based frames within the scene")
    if any(type(job[key]) is not int or not 4 <= job[key] <= 16384 for key in ("width", "height")):
        raise ValueError("Invalid proof image size")
    _check_patch(job.get("patch", {}))
    path = Path(job["output"])
    if not path.is_absolute() or path.is_symlink() or not path.is_dir() or any(path.iterdir()):
        raise ValueError("Expected an empty absolute proof directory")
    return path


def main(job):
    import bpy

    scene = bpy.context.scene
    output = _validate(scene, job)
    layers = [layer for layer in scene.view_layers if layer.use]
    render = scene.render
    if len(layers) != 1 or render.use_multiview or render.use_border:
        raise ValueError("Proofs require one active full-frame view layer")
    layer = layers[0]
    if job.get("profile") is not None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from series_blender import configure, install_stage

        configure(scene, job["profile"])
        install_stage(scene, job["profile"])
    else:
        render.engine = "CYCLES"
        scene.cycles.samples = min(4, scene.cycles.samples)
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.use_animated_seed = False
        render.use_motion_blur = False
    # Each pass changes all materials. Release its Cycles scene before the next pass.
    render.use_persistent_data = False
    render.resolution_x, render.resolution_y = job["width"], job["height"]
    render.resolution_percentage = 100
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "8"
    render.use_stamp = False
    # Render only the 3D scene. Never activate file-output nodes or the strip editor.
    render.use_compositing = render.use_sequencer = False
    render.use_file_extension = True
    cy = scene.cycles
    seed, denoise = cy.seed, cy.use_denoising
    passes = (
        ("wire", _material(bpy, "wire")),
        ("clay", _material(bpy, "clay")),
        ("final", layer.material_override),
    )
    # Keep cache warm-up and simulation order identical for the same frame set.
    for n in sorted(job["frames"]):
        scene.frame_set(n + 1)
        if scene.camera is None:
            raise ValueError(f"No active camera for frame {n}")
        with camera_patch(scene, job.get("patch", {})):
            for kind, material in passes:
                layer.material_override = material
                cy.seed = seed
                cy.use_denoising = denoise and kind != "wire"
                path = output / f"f{n:06d}_{kind}.png"
                render.filepath = str(path)
                status = bpy.ops.render.render(write_still=True)
                if "FINISHED" not in status or not path.is_file() or cy.seed != seed:
                    raise RuntimeError(f"Unreliable proof for frame {n} ({kind})")


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_bytes()))
