"""Compare evaluated poses across takes built from identical assets, sets and lighting.

This check is for blocking changes. Materials, meshing, lighting or render changes
require a fresh render. Generated hair is pinned by the seed and the cast check.
"""

import bpy
import hashlib
from pathlib import Path
import sys, json, numpy as np

scene = bpy.context.scene
objects = sorted(
    [ob for ob in scene.objects if not ob.hide_render and ob.type != "CURVES"], key=lambda ob: ob.name
)
morphs = sorted([(key.name, k.name, k) for key in bpy.data.shape_keys for k in list(key.key_blocks)[1:]])
lens = scene.camera.data
hashes = []
for n in range(scene.frame_end):
    scene.frame_set(n + 1)
    channels = np.array([tuple(v for row in ob.matrix_world for v in row) for ob in objects], dtype="<f")
    values = np.array(
        [lens.lens, lens.dof.focus_distance, lens.dof.aperture_fstop] + [k.value for _, _, k in morphs],
        dtype="<f",
    )
    hashes.append(hashlib.sha256(channels.tobytes() + values.tobytes()).hexdigest())
Path(sys.argv[-1]).write_text(
    json.dumps(dict(objects=[ob.name for ob in objects], keys=[(i, j) for i, j, _ in morphs], hashes=hashes))
)
