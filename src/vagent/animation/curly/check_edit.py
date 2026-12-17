"""Open the saved .blend in a clean Blender, without executing any embedded code."""
import json
from pathlib import Path
import bpy as b
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

s = b.context.scene
d = b.data
base = Path(d.filepath).parent
expect = json.loads((base/"build/assets.json").read_text())
assert (s.frame_start, s.frame_end, s.render.fps)==(1,270,30)
for k,c in expect["collections"].items():
    assert len(d.collections[k].objects) == c["objects"]
assert len(s.timeline_markers)==8 and len(s.sequence_editor.strips)==1
sound = s.sequence_editor.strips[0]
assert sound.sound.packed_file and sound.frame_final_duration==270
assert sound.frame_start == 1
assert len(d.hair_curves)>5

def pos(name):
    return d.objects[name].matrix_world.translation.copy()

def screen(point):
    return world_to_camera_view(s,s.camera,point)

def check():
    fur = d.objects["Pip_Curl_Feather"]
    records = []
    shots = []
    for f in range(1,271):
        s.frame_set(f)
        camera = s.camera.data
        close = camera.lens > 70
        if not shots or shots[-1]["close"]!=close:
            shots.append(dict(frame=f,close=close))
        sockets = ["Pip_EyeSocket_L","Pip_EyeSocket_R"]
        if not close:
            sockets += ["Curly_EyeSocket_L","Curly_EyeSocket_R"]
        for name in sockets:
            x,y,z = screen(pos(name))
            assert .015 < x < .985 and .035 < y < .965 and z>0, (f,name,x,y,z)
        # Evaluate animated shape keys at a sample of the outer vane rings.
        obj = fur.evaluated_get(b.context.evaluated_depsgraph_get())
        points = [obj.matrix_world @ obj.data.vertices[i].co for i in range(0,1414,14)]
        top = max(points,key=lambda p:p.z)
        if not close:
            assert all(.01 < screen(p).x < .99 and .012 < screen(p).y < .99 for p in points), f
        root = pos('Pip_Curl_Root')
        brow = d.objects['Curly_Brow_L'].location.z
        eye = d.objects['Pip_EyePivot_L'].rotation_euler.x
        records.append({"frame":f,"vane_mm":round((top.z-root.z)*1000,3),
                        "brow_mm":round(brow*1000,3),"eye_pitch":round(eye,4),
                        "lens":round(camera.lens,3),"focus":round(camera.dof.focus_distance,4)})
    assert [q['frame'] for q in shots]==[1,45,132],shots
    assert records[1]['vane_mm']>100
    assert records[119]['vane_mm']<16 and records[150]['vane_mm']<20
    assert records[156]['vane_mm']>records[1]['vane_mm'] and records[156]['brow_mm']>records[151]['brow_mm']
    assert records[72]['eye_pitch']<-.25
    return dict(frame_count=len(records),packed_sound=True,angles=shots,measurements=records)

result = check()
(base/"build"/"checked-edit.json").write_text(json.dumps(result,indent=2))
print({k:v for k,v in result.items() if k!='measurements'})
print([result['measurements'][n] for n in [0,58,119,151,152,154,156,179,269]])
