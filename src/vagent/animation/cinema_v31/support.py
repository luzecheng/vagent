"""Blender preflight: evaluate body and limb vertices against the studio floor."""

from pathlib import Path
import json, sys, bpy
import numpy as np
from itertools import groupby


def measure():
    actors = ("Curly_", "Pip_", "Mo_", "Hulu_")
    meshes = []
    for ob in bpy.context.scene.objects:
        if not ob.name.startswith(actors) or ob.type != "MESH" or ob.hide_render:
            continue
        xyz = np.empty(3 * len(ob.data.vertices), dtype="f")
        ob.data.vertices.foreach_get("co", xyz)
        if len(xyz):
            meshes.append((ob, xyz.reshape(-1, 3)))
    rows = []
    for i in range(bpy.context.scene.frame_end):
        bpy.context.scene.frame_set(1 + i)
        bad = {}
        for ob, xyz in meshes:
            m = ob.matrix_world
            if not -1 < m.translation.z < 0.7:
                continue
            lo = float((xyz @ np.asarray(m[2][:3])).min() + m.translation.z)
            if lo < -0.003:
                bad[ob.name] = round(lo * 1000, 3)
        if bad:
            rows.append([i, bad])
    return rows


if __name__ == "__main__":
    out = Path(sys.argv[-1])
    rows = measure()
    out.write_text(json.dumps(rows))
    for key, items in groupby(enumerate(rows), key=lambda v: v[1][0] - v[0]):
        group = [v[1] for v in items]
        print(group[0][0], group[-1][0], min((z, k, n) for n, r in group for k, z in r.items()), flush=True)
