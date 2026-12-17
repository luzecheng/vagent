"""Reload the actual Blender project; recompute projection-independent constraints."""

from pathlib import Path
import sys, json, bpy
from mathutils import Vector as V

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cinema_ep4.seat_check import SeatCheck

root = Path(sys.argv[-1]).resolve()
sc = bpy.context.scene
rows = json.loads((root / "build/poses.json").read_text())
obs = bpy.data.objects
err = []
seat = SeatCheck()


def loc(name):
    return obs[name].matrix_world.translation


for i, r in enumerate(rows):
    sc.frame_set(i + 1)
    seat.sample(i)
    for xyz, key in [
        (loc("Hulu_Head"), "guest"),
        (obs["Curly_Head_Pivot"].matrix_world @ V((0, -0.048, 0.076)), "lead"),
        (sc.camera.matrix_world.translation, "eye"),
    ]:
        err.append((xyz - V(r[key])).length)
    for j, s in enumerate("LR"):
        err.append((loc("Curly_Foot_" + s) - V(r["feet"][j])).length)
if len(rows) != 1440 or max(err) > 0.0001:
    raise ValueError((len(rows), max(err), err.index(max(err))))
info = dict(
    frames=len(rows),
    samples=len(err),
    max_position_error_mm=1000 * max(err),
    markers=len(sc.timeline_markers),
    packed_images=sum(bool(im.packed_file) for im in bpy.data.images),
    rolling_stool=seat.report(),
)
(root / "build/readback.json").write_text(json.dumps(info, indent=2))
print("VERIFIED", info)
