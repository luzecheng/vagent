"""Run image-setting checks offline and exercise the stage in Blender when installed."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace


def test_configure_preserves_device_and_episode_timeline():
    import pytest
    from vagent.animation.series import profile
    from vagent.animation.series_blender import configure

    render = SimpleNamespace(image_settings=SimpleNamespace(), filepath="stage/")
    cycles = SimpleNamespace(device="GPU")
    scene = SimpleNamespace(
        render=render, cycles=cycles, view_settings=SimpleNamespace(), frame_start=12, frame_end=750
    )
    with pytest.raises(ValueError):
        configure(scene, {"id": "unknown"})
    assert not hasattr(render, "engine")
    for series, fps, exposure, bounces, glossy, quality in (
        ("curly", 24, -0.39, 3, 2, "BALANCED"),
        ("wildheart", 30, 0, 1, 1, "FAST"),
    ):
        p = profile(series)
        configure(scene, p, preview=True)
        assert render.resolution_percentage == 50
        assert configure(scene, p) is scene
        assert render.resolution_percentage == 100
        assert (render.resolution_x, render.resolution_y, render.fps) == (1280, 720, fps)
        assert (render.engine, render.image_settings.quality) == ("CYCLES", 96)
        assert cycles.device == "GPU" and cycles.use_denoising
        assert (cycles.max_bounces, cycles.glossy_bounces, cycles.samples) == (bounces, glossy, 2)
        assert cycles.denoising_quality == quality
        assert scene.view_settings.exposure == exposure
        assert (scene.frame_start, scene.frame_end, render.filepath) == (12, 750, "stage/")


def test_stages_in_blender():
    import pytest
    from vagent.animation.series import profile

    blender = shutil.which("blender")
    if not blender:
        pytest.skip("Blender is unavailable")
    looks = [profile("curly"), profile("wildheart")]
    args = [blender, "-b", "--factory-startup", "--python-exit-code", "3"]
    args += ["-P", str(Path(__file__).resolve()), "--", json.dumps(looks)]
    run = subprocess.run(args, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0 and "Stages verified" in run.stdout, run.stdout + run.stderr


if __name__ == "__main__":
    import bpy

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/vagent/animation"))
    from series_blender import configure, install_stage

    for p in json.loads(sys.argv[-1]):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        configure(scene, p)
        cam = install_stage(scene, p)
        camera_type = "ORTHO" if p["id"] == "curly" else "PERSP"
        assert cam == scene.camera and cam.data.type == camera_type
        assert cam.data.dof.use_dof == (p["id"] == "wildheart")
        lights = [obj.data for obj in scene.objects if obj.type == "LIGHT"]
        assert len(lights) == 3 and all(light.shape == "DISK" for light in lights)
        world = scene.world
        assert world and world.node_tree.nodes.get("Background")
        lights[0].energy = 71
        cam.data.lens = 45
        scene.camera = None
        assert install_stage(scene, p) == cam
        assert lights[0].energy == 71 and cam.data.lens == 45
        assert scene.world == world and len(scene.objects) == 4
    print("Stages verified")
