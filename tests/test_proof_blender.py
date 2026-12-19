"""Check same-frame proofs using Blender's own scene and camera evaluation."""

import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

from vagent.animation import proof_blender as proof


@pytest.mark.parametrize("projection", ["ORTHO", "PERSP"])
def test_patch_is_relative_and_scoped_on_render_error(projection):
    data = SimpleNamespace(
        type=projection, lens=50.0, ortho_scale=4.0, shift_x=0.1, shift_y=-0.1, animation_data=None
    )
    initial = vars(data).copy()
    scene = SimpleNamespace(
        camera=SimpleNamespace(type="CAMERA", data=data), view_settings=SimpleNamespace(exposure=-0.3)
    )
    patch = dict(lens=1.25, shift_x=0.02, shift_y=0.04, exposure=0.2)
    with pytest.raises(RuntimeError):
        with proof.camera_patch(scene, patch):
            assert data.ortho_scale == (3.2 if projection == "ORTHO" else 4.0)
            assert data.lens == (62.5 if projection == "PERSP" else 50.0)
            assert data.shift_x == pytest.approx(0.12)
            assert data.shift_y == pytest.approx(-0.06)
            assert scene.view_settings.exposure == pytest.approx(-0.1)
            raise RuntimeError("interrupted")
    assert vars(data) == initial and scene.view_settings.exposure == -0.3


def test_reject_invalid_jobs_before_writing(tmp_path):
    scene = SimpleNamespace(frame_start=1, frame_end=3)
    base = dict(frames=[0, 2], width=160, height=90, output=str(tmp_path))
    assert proof._validate(scene, base) == tmp_path
    for bad in (
        dict(frames=[]),
        dict(frames=[True]),
        dict(frames=[1, 1]),
        dict(frames=[3]),
        dict(frames=[-1]),
        dict(total_frames=4),
        dict(output="relative"),
        dict(width=0),
        dict(patch={"script": "print(1)"}),
        dict(patch={"lens": 0}),
        dict(patch={"shift_x": float("nan")}),
        dict(patch={"exposure": True}),
    ):
        with pytest.raises(ValueError):
            proof._validate(scene, {**base, **bad})
    (tmp_path / "f000000_wire.png").touch()
    with pytest.raises(ValueError, match="empty"):
        proof._validate(scene, base)
    assert not (tmp_path / "f000000_wire.png").read_bytes()


_SCENE = """
import bpy, sys
from math import pi

scene = bpy.context.scene
scene.frame_end = 2
scene.render.engine = "CYCLES"
scene.cycles.samples = 4
scene.cycles.use_denoising = False
scene.cycles.seed = 37
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
cube = bpy.data.objects["Cube"]
cube.scale = (0.6, 0.6, 0.6)
material = bpy.data.materials.new("Red")
material.use_nodes = True
material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (1.0, 0.001, 0.001, 1)
cube.data.materials.clear()
cube.data.materials.append(material)
bpy.data.objects["Light"].location = (0, -4, 3)
for index, kind in enumerate(["PERSP", "ORTHO"], 1):
    bpy.ops.object.camera_add(location=(0.75 if index == 1 else -0.75, -6, 0), rotation=(pi/2, 0, 0))
    camera = bpy.context.object
    camera.data.type = kind
    camera.data.lens = 38
    camera.data.ortho_scale = 6
    # A lens keyframe would cancel an in-place edit during bpy.ops.render.render.
    camera.data.keyframe_insert("lens" if index == 1 else "ortho_scale", frame=index)
    scene.timeline_markers.new(kind, frame=index).camera = camera
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""


def test_three_real_passes_perspective_and_ortho_cut(tmp_path):
    binary = shutil.which("blender")
    if not binary:
        pytest.skip("Blender unavailable")
    command = [binary, "-b", "--factory-startup", "--disable-autoexec"]
    scene = tmp_path / "scene.blend"

    def run(*args):
        result = subprocess.run([*command, *args], capture_output=True, text=True, timeout=90)
        assert result.returncode == 0, result.stdout + result.stderr

    run("--python-exit-code", "1", "--python-expr", _SCENE, "--", scene)
    source = scene.read_bytes()

    def render(name, frames, patch):
        output = tmp_path / name
        output.mkdir()
        job = tmp_path / f"{name}.json"
        job.write_text(
            json.dumps(
                dict(
                    frames=frames,
                    width=160,
                    height=90,
                    output=str(output),
                    patch=patch,
                    profile=None,
                    total_frames=2,
                )
            )
        )
        run(scene, "-t", "2", "--python-exit-code", "1", "-P", proof.__file__, "--", job)
        images = {}
        for n in frames:
            for layer in ("wire", "clay", "final"):
                with Image.open(output / f"f{n:06d}_{layer}.png") as img:
                    assert img.size == (160, 90) and img.mode == "RGB"
                    images[n, layer] = np.asarray(img, dtype=np.int16)
        return images

    reference = render("reference", [0, 1], {})
    replay = render("replay", [1, 0], {})
    close = render("close", [0, 1], {"lens": 1.3})
    assert scene.read_bytes() == source
    for key, pixels in reference.items():
        assert np.abs(pixels - replay[key]).mean() < 0.05
        assert np.abs(pixels - close[key]).mean() > 1
    for n in (0, 1):
        wire, clay, final = (reference[n, kind] for kind in ("wire", "clay", "final"))
        red = final[:, :, 0] - final[:, :, 1] > 50
        assert red.sum() > 500
        center = np.nonzero(red)[1].mean()
        assert center < 75 if n == 0 else center > 85
        assert np.abs(clay[:, :, 0] - clay[:, :, 1])[red].mean() < 8
        # The mesh has edges inside the red surface, including the tessellation diagonal.
        assert np.ptp(wire[:, :, 2][red]) > 100
        assert np.abs(wire - clay).mean() > 2
