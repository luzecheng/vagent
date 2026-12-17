"""Save unkeyed collections with no cross-collection parent dependencies."""
import json
import sys
from pathlib import Path
import bpy as b
from mathutils import Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ep01_slice import setup_scene, set_camera
from bake import group_assets


def build(folder):
    ctx = setup_scene()
    studio, cam = ctx["studio"], ctx["cam"]
    # Free the comb from Curly's hand. Each prop gets its own origin.
    comb = studio["comb"].root
    comb.parent = None
    comb.location = (0.,-.19,.044)
    for ob in (studio["stool"], studio["camera_prop"]):
        ob.parent = None
    ctx["curly"].pose(hand_r_world=Vector((-.049,-.071,.16)),
                      look_target=Vector((0,-1.5,.58)))
    ctx["pip"].pose(look_target=Vector((0,-1.5,.48)))
    set_camera(cam,Vector((.036,-1.84,.594)),Vector((-.032,0,.459)),lens=50.)
    groups = group_assets()
    b.context.view_layer.update()
    for name,group in groups.items():
        for ob in group.objects:
            if ob.parent is not None:
                assert ob.parent.name in group.objects, (ob.name,ob.parent.name)
            assert not ob.animation_data
        roots = [ob for ob in group.objects if not ob.parent]
        if name in ("Pip","Curly","Comb","Stool","InstantCamera"):
            main = next((ob for ob in roots if ob.name in ('Pip_Root','Curly_Root')),roots[0])
            for ob in roots:
                if ob != main:
                    m = ob.matrix_world.copy()
                    ob.parent = main
                    ob.matrix_world = m
            group.instance_offset = main.location
    for area in b.context.screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
            area.spaces.active.shading.color_type='MATERIAL'
    a = folder / 'assets'
    a.mkdir(exist_ok=True)
    path = a/'CurlyStudio.blend'
    b.ops.wm.save_as_mainfile(filepath=str(path),compress=True)
    b.ops.wm.open_mainfile(filepath=str(path),use_scripts=False)
    assert not b.data.actions and not b.data.sounds
    info = {}
    for c in b.data.collections:
        if not c.asset_data:
            continue
        for o in c.objects:
            assert not o.parent or o.parent.name in c.objects
        info[c.name]=dict(name=c.asset_data.description,objects=len(c.objects),
                          roots=[o.name for o in c.objects if not o.parent])
    assert len(info)==7
    (a/'collections.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(info,ensure_ascii=False))

if __name__=='__main__':
    build(Path(sys.argv[sys.argv.index("--")+1]).resolve())
