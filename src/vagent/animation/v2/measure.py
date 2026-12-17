"""World-space measurements from evaluated Blender geometry, independent of cue values."""
from math import degrees
import bpy as b
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree


def vec(x):
    return [round(float(v),6) for v in x]


def tree(ob, graph):
    obj=ob.evaluated_get(graph)
    return BVHTree.FromPolygons([obj.matrix_world@v.co for v in obj.data.vertices],
        [p.vertices[:] for p in obj.data.polygons])


def contact(ctx):
    """Distance to the actual deformed mesh, sampled at nine points along each tooth."""
    g=b.context.evaluated_depsgraph_get()
    hair=tree(ctx['pip'].feather.obj,g)
    head=tree(b.data.objects["Pip_Head"],g)
    tooth_meshes=[tree(ob,g) for ob in ctx['studio']['comb'].teeth]
    inside=sum(bool(head.overlap(other)) for other in tooth_meshes)
    intersections=sum(bool(hair.overlap(other)) for other in tooth_meshes)
    matrix=ctx['comb'].matrix_world
    d=min(hair.find_nearest(matrix@V((-.002+i*.0096,0,-.004-(.036-.004*abs(i-6)/6)*j/8)))[3]
          for i in range(13) for j in range(9))
    return dict(tooth_axis_mm=round(d*1000,4),feather_teeth=intersections,head_teeth=inside)


def sample(ctx, signals):
    s=b.context.scene
    c,p=ctx['curly'],ctx['pip']
    objs=b.data.objects
    feet={}
    faces={}
    for name,role,actor,level in [('Curly','squirrel',c,0.),('Pip','duck',p,ctx['studio']['stool_top_z'])]:
        eye_points=[]
        for side in 'LR':
            pad=objs[f"Curly_FootPad_{side}" if role=='squirrel' else f"Pip_Toe_{side}_0.0"]
            base=pad.matrix_world
            z=min((base@v.co).z for v in pad.data.vertices)-level
            feet[f"{role}_{side}"]=vec([base.translation.x*1000,base.translation.y*1000,z*1000])
            eye=actor.eyes[side].matrix_world
            pt=world_to_camera_view(s,s.camera,eye.translation)
            item={'screen':vec(pt),'direction':vec(eye.to_3x3()@V((0,-1,0)))}
            gaze=signals.get('look',{}).get(role)
            if gaze is not None:
                item['error_deg']=round(degrees(V(item['direction']).angle(V(gaze)-eye.translation,0.0)),2)
            eye_points.append(item)
        faces[role]=eye_points
    data=dict(feet_mm=feet, eyes=faces, paw=vec(c.paw_r.matrix_world.translation),
        head=vec(c.head_pivot.matrix_world.translation),curl=round(p.feather.keys[1].value,5),
        brow_mm=round(c.brows['L'][0].location.z*1000,4), jaw=round(c.jaw.rotation_euler.x,5),
        eyelid=round(c.lids_u['L'].rotation_euler.x,5), lean=vec(c.pelvis.rotation_euler),
        tail=vec(c.tail_pivot.rotation_euler), lens=round(s.camera.data.lens,2),
        iris=round(c.pupils['L'].scale.x,6),signals=signals)
    if signals.get('grip'):
        data['grip_mm']=round((ctx['comb'].matrix_world.translation-c.comb_socket.matrix_world.translation).length*1000,5)
    if signals.get('contact'):
        data.update(contact(ctx))
    return data
