"""Bake the episode's evaluated channels, preserving distinct camera poses on both sides of each cut."""
from pathlib import Path
import json
import numpy as np
import bpy
from bpy_extras.object_utils import world_to_camera_view

class Capture:
    def __init__(self,ctx):
        self.ch=[]
        self.cam=ctx['cam']
        for ob in bpy.context.scene.objects:
            if ob.hide_render or ob.type in {'CURVES','LIGHT'}:continue
            for attr in ('location','rotation_quaternion' if ob.rotation_mode=='QUATERNION' else 'rotation_euler','scale'):
                self.ch.append((ob,attr,ob,attr,[]))
        for attr in ('lens','dof.focus_distance','dof.aperture_fstop'):
            base=self.cam.data
            self.ch.append((base,attr,base.dof if '.' in attr else base,attr.rsplit('.',1)[-1],[]))
        r=ctx['visitors']
        for key in [*r['bends'],r['smile'],*ctx['pip'].feather.keys]:
            self.ch.append((key.id_data,key.path_from_id('value'),key,'value',[]))
        self.rows=[]

    def add(self,n,shot,actors,g,s):
        for owner,path,ob,attr,values in self.ch:
            v=getattr(ob,attr)
            values.append(tuple(v) if not isinstance(v,float) else v)
        def screen(pt):return [round(x,5) for x in world_to_camera_view(bpy.context.scene,self.cam,pt)]
        self.rows.append(dict(frame=n,id=shot,curly=screen(actors['head']),duck=screen(actors['duck']),gigi=screen(g),milo=screen(s),camera=screen(actors['camera']),camera_xyz=list(actors['camera']),grip=actors['grip']))

    def save(self,root,board):
        frames=np.arange(1,len(self.rows)+1)
        sc=bpy.context.scene
        for owner,path,ob,attr,values in self.ch:
            for j,col in enumerate(np.asarray(values,dtype='f').reshape(len(frames),-1).T):
                if np.all(col==col[0]):continue
                diff=np.diff(col)!=0
                take=np.r_[True,diff]|np.r_[diff,True]
                anim=owner.animation_data_create()
                if not anim.action:anim.action=bpy.data.actions.new(owner.name+' · Half Face')
                fc=anim.action.fcurve_ensure_for_datablock(owner,path,index=j)
                pts=fc.keyframe_points
                pts.add(int(take.sum()))
                pts.foreach_set('co',np.column_stack((frames[take],col[take])).astype('f').ravel())
                pts.foreach_set('interpolation',np.full(len(pts),bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value,'i'))
                fc.update()
        for row in board['shots']:
            sc.timeline_markers.new(row['id']+' · '+row['text'],frame=1+round(row['start']*board['fps']))
        sc.frame_set(1)
        sc.render.filepath='//build/manual/'
        (root/'build/poses.json').write_text(json.dumps(self.rows))
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(root/'HalfFace.blend'),compress=True)
