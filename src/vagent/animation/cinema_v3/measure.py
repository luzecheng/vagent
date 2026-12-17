"""Read back world-space contacts from the saved animation inside Blender."""
import json
from pathlib import Path
import sys
import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


def vertices(obj):
    data = np.empty(3 * len(obj.data.vertices), dtype='f')
    obj.data.vertices.foreach_get("co", data)
    return data.reshape(-1,3)


def verify(dest):
    scene = bpy.context.scene
    objects = bpy.data.objects
    rest = {name: vertices(objects[name]) for name in
            ("Curly_FootPad_L","Curly_FootPad_R","Curly_Leg_L","Curly_Leg_R","Curly_Tail_Main")}
    prop = objects["Vintage_Camera_Rig"]
    rows = []

    def bottom(name):
        z = np.asarray(objects[name].matrix_world[2])
        return float(np.min(rest[name] @ z[:3]) + z[3])

    for frame in range(scene.frame_start, scene.frame_end+1):
        scene.frame_set(frame)
        def screen(name):
            return list(world_to_camera_view(scene, scene.camera, objects[name].matrix_world.translation))
        gaps = []
        for key, sign in (("L",-1),("R",1)):
            handle = prop.matrix_world @ Vector((-.094*sign,.005,.01))
            gaps.append((objects["Curly_Paw_"+key].matrix_world.translation - handle).length)
        rows.append({
            "frame": frame-1,
            "pads": [bottom("Curly_FootPad_"+s) for s in "LR"],
            "calves": [bottom("Curly_Leg_"+s) for s in "LR"],
            "feet": [list(objects["Curly_Foot_"+s].matrix_world.translation) for s in "LR"],
            "grip": max(gaps),
            "tail": bottom("Curly_Tail_Main"),
            "head": screen("Curly_Head_Pivot"),
            "duck": screen("Pip_Head_Pivot"),
            "lens_mm": scene.camera.data.lens,
            "focus_m": scene.camera.data.dof.focus_distance,
        })
    Path(dest).write_text(json.dumps(rows, separators=(',',':')))
    print("Read",len(rows),"frames; min calf",min(min(r['calves']) for r in rows),
          "min pad",min(min(r['pads']) for r in rows),"grip error",max(r['grip'] for r in rows))


if __name__ == "__main__":
    verify(sys.argv[-1])
