"""Bake two editable sets and assemble them on a 30 fps Blender timeline."""
import json
from pathlib import Path
import sys

import bpy as b
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import kit
import film_stage
from bake import group_assets
from reunion import touch_crown

CUT = 1634


def timeline(s, lo, hi):
    s.frame_start, s.frame_end = lo+1, hi
    s.render.fps = 30
    s.render.fps_base = 1
    s.render.resolution_x = 1080
    s.render.resolution_y = 1920
    s.render.resolution_percentage = 100
    s.render.filepath = '//build/manual/'
    s.sync_mode = 'AUDIO_SYNC'
    s.cycles.device = 'CPU'
    s.cycles.samples = 3
    s.cycles.denoising_use_gpu = False
    s.cycles.use_animated_seed = False
    s.render.use_sequencer = False


def tracks(s):
    for ob in list(s.objects):
        if ob.type not in {'LIGHT','MESH','EMPTY','CAMERA','CURVES'}:
            continue
        yield ob, 'location'
        yield ob, 'scale'
        yield ob, 'rotation_quaternion' if ob.rotation_mode=='QUATERNION' else 'rotation_euler'
        if ob.type=='MESH' and ob.data.shape_keys:
            for key in ob.data.shape_keys.key_blocks[1:]:
                yield key, 'value'
    cam=s.camera.data
    yield cam,'lens'
    yield cam.dof,'focus_distance'
    yield cam.dof,'aperture_fstop'
    yield s.view_settings,'exposure'


def bake(s,ctx,pose):
    # Sample the procedural rig without any action influencing the next frame.
    pairs=list(tracks(s))
    channels=[len(x) if hasattr(x,'__len__') else 1 for x in (getattr(o,attr) for o,attr in pairs)]
    points=np.empty((s.frame_end-s.frame_start+1,sum(channels)),dtype='f')
    for row,f in enumerate(range(s.frame_start-1,s.frame_end)):
        pose(ctx,f/30.)
        values=[]
        for (ob,field),n in zip(pairs,channels):
            x=getattr(ob,field)
            if n==1:
                values.append(x)
            else:
                values.extend(x)
        points[row]=values
        if not row%300:print('sample',s.name,f,flush=True)
    assert np.isfinite(points).all()
    col=changes=keys=0
    for (ob,field),n in zip(pairs,channels):
        values=points[:,col:col+n]
        col+=n
        changed=np.any(values[:-1]!=values[1:],axis=1)
        if not changed.any():
            continue
        changes+=1
        # Both sides of every change are keyed. Flat runs retain their endpoints.
        frames=np.flatnonzero(np.r_[True,changed] | np.r_[changed,True])
        for i in frames:
            val=values[i]
            setattr(ob,field,tuple(val) if n>1 else float(val[0]))
            ok=ob.id_data.keyframe_insert(data_path=ob.path_from_id(field),frame=s.frame_start+int(i))
            if not ok: raise RuntimeError(ob.path_from_id(field))
        keys+=len(frames)*n
    s.frame_set(s.frame_start)
    print('baked',s.name,changes,keys,flush=True)
    return dict(start=s.frame_start,end=s.frame_end,animated_properties=changes,keys=keys)


def main(folder):
    build=folder/'build'
    shots=json.loads((build/'board.json').read_text())['shots']
    ctx=film_stage.setup()
    s=kit.S
    s.name='01 • Studio'
    timeline(s,0,CUT)
    groups=group_assets()
    film_stage.pose(ctx,0.)
    touch_crown(ctx,0,0)
    info={s.name:bake(s,ctx,film_stage.pose)}
    desk=kit.S=b.data.scenes.new('02 • Instant print')
    b.context.window.scene=desk
    import print_gag
    ctx=print_gag.setup(build/'portrait.jpg')
    timeline(desk,CUT,1800)
    info[desk.name]=bake(desk,ctx,print_gag.pose)
    master=b.data.scenes.new('00 • Curly S01E01')
    b.context.window.scene=master
    timeline(master,0,1800)
    master.render.use_sequencer=True
    # Scene strips supply linear pixels. Apply the look once, on the master.
    master.sequencer_colorspace_settings.name='Linear Rec.709'
    master.view_settings.view_transform='AgX'
    master.view_settings.look='AgX - Medium High Contrast'
    for frame in range(1615,1629):
        s.frame_set(frame)
        master.view_settings.exposure=s.view_settings.exposure
        master.keyframe_insert(data_path='view_settings.exposure',frame=frame)
    s.frame_set(1)
    seq=master.sequence_editor_create().strips
    for part in (s,desk):
        cut=seq.new_scene(part.name,part,1,part.frame_start)
        cut.scene_input='CAMERA'
        assert (cut.frame_final_start,cut.frame_final_end)==(part.frame_start,part.frame_end+1)
    mix=seq.new_sound('Music + Foley',str(build/'mix.wav'),2,1)
    mix.sound.pack()
    assert mix.frame_final_duration==1800
    for shot in shots:
        for scene in (s,master):
            scene.timeline_markers.new(f"{shot['id']:02d} • {shot['visual']}", frame=1+30*shot['start'])
    for scene in (master,desk):
        for f,name in [(1635,'吐片'),(1689,'翘角'),(1726,'停顿'),(1752,'卷起另一角')]:
            scene.timeline_markers.new(name,frame=f)
    for a in b.context.screen.areas:
        if a.type=='VIEW_3D':
            a.type='SEQUENCE_EDITOR'
            a.spaces.active.view_type='SEQUENCER_PREVIEW'
    master.frame_set(1)
    b.context.view_layer.update()
    b.context.preferences.filepaths.save_version=0
    target=folder/'Curly-S01E01.blend'
    b.ops.wm.save_as_mainfile(filepath=str(target),compress=True)
    report=dict(blend=target.name, fps=30, first_frame=1, last_frame=1800,scenes=info,
        collections={k:dict(label=v.asset_data.description,objects=len(v.objects)) for k,v in groups.items()})
    (build/'assets.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main(Path(sys.argv[sys.argv.index('--')+1]).resolve())
