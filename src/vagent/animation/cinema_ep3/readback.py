"""Reload the actual Blender project; recompute projection-independent constraints."""

from pathlib import Path
import sys, json, bpy
from mathutils import Vector as V

root = Path(sys.argv[-1]).resolve()
sc = bpy.context.scene
rows = json.loads((root / "build/poses.json").read_text())
obs = bpy.data.objects
err = []


def loc(name):
    return obs[name].matrix_world.translation


for i, r in enumerate(rows):
    sc.frame_set(i + 1)
    for xyz, key in [
        (loc("Mo_Head"), "guest"),
        (loc("Curly_Pelvis"), "lead"),
        (sc.camera.matrix_world.translation, "eye"),
    ]:
        err.append((xyz - V(r[key])).length)
    for j, s in enumerate("LR"):
        err.append((loc("Curly_Foot_" + s) - V(r["feet"][j])).length)
    if r["tether"] is not None:
        err.append((obs["Curly_Tail_Pivot"].matrix_world @ V((0, 0, 0.557)) - V((0.31, 0.035, 0.641))).length)
if len(rows) != 1440 or max(err) > 0.0001:
    raise ValueError((len(rows), max(err), err.index(max(err))))
info = dict(
    frames=len(rows),
    samples=len(err),
    max_position_error_mm=1000 * max(err),
    markers=len(sc.timeline_markers),
    packed_images=sum(bool(im.packed_file) for im in bpy.data.images),
)
(root / "build/readback.json").write_text(json.dumps(info, indent=2))
print("VERIFIED", info)
