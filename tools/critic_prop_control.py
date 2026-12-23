"""Create an E03 control in a fresh folder. No render or production file writes.

blender -b --factory-startup --disable-autoexec output/Animation-Studio/Curly-Cinema-E03/Quickstep.blend \
  --python-exit-code 3 -P tools/critic_prop_control.py -- --out /private/tmp/prop-control-new
"""
from __future__ import annotations

import argparse
from hashlib import file_digest
from math import pi, sin, sqrt
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Vector

TIP = Vector((.022, .01, -.078))
GRIP = Vector((0, 0, .058))
LAST_HELD = 161
REST = 166
LAND = 180


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def bake(scene, wing, peel, fault):
    # Press the grip into the right wing in its own moving shoulder space.
    # Only the scratch copy gets this small reach and release.
    scene.frame_set(LAND + 1)
    landing = peel.location.copy()
    final_rotation = peel.rotation_euler.copy()
    # Preserve unmodified channels even where the source uses sparse keys.
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    for path in ("location", "rotation_euler"):
        peel.keyframe_insert(data_path=path, frame=LAND + 1)
    release = {}
    for frame in range(LAST_HELD + 1, REST + 1):
        scene.frame_set(frame + 1)
        release[frame] = wing.scale.copy(), wing.rotation_euler.to_quaternion()
    for path in ("rotation_euler", "scale"):
        wing.keyframe_insert(data_path=path, frame=REST + 1)
    # Rotate petals away from the body. The handle points straight down.
    hold = Euler((0, pi, 1.36), "XYZ")
    for frame in range(LAND):
        scene.frame_set(frame + 1)
        if frame < REST:
            reach = min(1., (REST - frame) / (REST - LAST_HELD))
            reach = reach * reach * (3 - 2 * reach)
            target = Vector((.093, -.071, .009 + .008 * sin(frame / 9)))
            tip = TIP.copy()
            tip.z = -sqrt(target.length_squared - tip.x**2 - tip.y**2)
            scale = Vector((1., 1., tip.z / TIP.z))
            aim = tip.rotation_difference(target)
            native_scale, native_aim = release.get(frame, (scale, aim))
            wing.scale = native_scale.lerp(scale, reach)
            wing.rotation_euler = native_aim.slerp(aim, reach).to_euler()
            for path in ("rotation_euler", "scale"):
                wing.keyframe_insert(data_path=path, frame=frame + 1)
            bpy.context.view_layer.update()

        if frame <= LAST_HELD:
            anchor = wing.matrix_world @ TIP
            # Counterfactuals begin at the cut, with a continuous throw to
            # the same landing. They do not change the opening or the board.
            if frame >= 156:
                if fault == "wrong-hand":
                    other = scene.objects["Pip_WingPivot_L"]
                    anchor = other.matrix_world @ Vector((-TIP.x, TIP.y, TIP.z))
                elif fault == "upright":
                    hold = Euler((0, 0, 1.36), "XYZ")
                elif fault == "detached":
                    anchor.x += .060
            peel.rotation_euler = hold
            start = anchor - hold.to_matrix() @ GRIP
            peel.location = start
        else:
            t = (frame - LAST_HELD) / (LAND - LAST_HELD)
            u = t * t * (3 - 2 * t)
            peel.location = start.lerp(landing, t) + Vector((0, 0, .52 * t * (1 - t)))
            peel.rotation_euler = tuple(a + (b - a) * u for a, b in zip(hold, final_rotation))
        for path in ("location", "rotation_euler"):
            peel.keyframe_insert(data_path=path, frame=frame + 1)


def main():
    if "--disable-autoexec" not in sys.argv or not bpy.app.background:
        raise ValueError("Run headless with --disable-autoexec")
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True, help="new folder outside production")
    parser.add_argument("--fault", choices=("wrong-hand", "upright", "detached"),
                        help="inject one fault into the snack hold for negative tests")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    source = Path(bpy.data.filepath).resolve(strict=True)
    out = args.out.resolve()
    if source.name != "Quickstep.blend" or out.is_relative_to(source.parent):
        raise ValueError("Use the E03 master and a separate output folder")
    scene = bpy.context.scene
    if scene.frame_start != 1 or scene.frame_end != 1440 or scene.render.fps != 24:
        raise ValueError("Unexpected source clock")
    original = digest(source)
    out.mkdir(parents=True)
    target = out / source.name
    wing = scene.objects["Pip_WingPivot_R"]
    peel = scene.objects["Banana skin"]
    bake(scene, wing, peel, args.fault)
    scene.frame_set(1)
    saved = bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True, compress=True)
    if "FINISHED" not in saved or not target.is_file():
        raise RuntimeError("Failed to write the control")
    if digest(source) != original:
        raise RuntimeError("Source changed")
    print("CONTROL", target)


if __name__ == "__main__":
    main()
