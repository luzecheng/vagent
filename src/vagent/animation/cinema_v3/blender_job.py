"""Run in a fresh Blender. Both random-access look development and keyframed playback."""
import json, sys, time
from pathlib import Path
import bpy as b
from mathutils import Vector as V

ANIM=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ANIM))
from v2 import asset_loader
from cinema_v3 import lane, optics, players, water, atmosphere


def configure(cfg, width, samples):
    sc=b.context.scene
    r=sc.render
    r.engine='CYCLES'
    cy=sc.cycles
    cy.device='CPU'
    cy.samples=samples
    cy.max_bounces=3
    cy.diffuse_bounces=1
    cy.glossy_bounces=2
    cy.transparent_max_bounces=4
    cy.use_adaptive_sampling=False
    cy.use_denoising=True
    cy.denoiser='OPENIMAGEDENOISE'
    cy.denoising_input_passes='RGB_ALBEDO_NORMAL'
    cy.denoising_use_gpu=False
    cy.denoising_quality='BALANCED'
    cy.denoising_prefilter='FAST'
    cy.sample_clamp_indirect=3.
    cy.use_animated_seed=False
    r.use_motion_blur=False
    r.use_persistent_data=True
    r.resolution_percentage=100
    r.resolution_x=width
    r.resolution_y=round(width*cfg['height']/cfg['width'])
    r.fps=cfg['fps']
    sc.frame_start=1
    sc.frame_end=round(cfg['duration']*cfg['fps'])
    r.image_settings.file_format='JPEG'
    r.image_settings.quality=97
    sc.view_settings.view_transform='AgX'
    sc.view_settings.look='AgX - Medium High Contrast'
    sc.view_settings.exposure=cfg['light']['exposure']
    return sc


def setup(cfg,library,width,samples):
    ctx=asset_loader.load(library,expected_digest=cfg.get('asset_lock'))
    players.setup(ctx,cfg)
    sc=configure(cfg,width,samples)
    actor=players.perform(ctx,cfg,cfg['events']['splash'])
    stats=lane.build(cfg['seed'])
    rain=atmosphere.build(cfg['weather'],cfg['seed'])
    cam=optics.setup(cfg)
    pool=water.Water(cfg,actor['tail'])
    ctx.update(scene=sc,cam=cam,atmosphere=rain,pool=pool)
    ctx['moving']+=[cam,*pool.objects,*rain.objects]
    ctx['report']=dict(contact=actor['tail'],stage=stats,weather=rain.stats,
                       groom=ctx['extra_curves'],digest=ctx['assets']['digest'])
    print('STAGE',ctx['report'],flush=True)
    return ctx


def pose(ctx,cfg,index,bake):
    f=index+1
    t=index/cfg['fps']
    # Do not evaluate existing animation while recording new keys.
    if not bake: ctx['scene'].frame_set(f)
    state=players.perform(ctx,cfg,t)
    state['optics']=optics.shoot(ctx['cam'],t,cfg,state)
    ctx['pool'].pose(t,f,bake)
    ctx['atmosphere'].pose(t)
    b.context.view_layer.update()
    if bake:
        for ob in ctx['moving']:
            rot='rotation_quaternion' if ob.rotation_mode=='QUATERNION' else 'rotation_euler'
            for path in ('location',rot,'scale'):
                ob.keyframe_insert(path,frame=f,group='Cinema')
        data=ctx['cam'].data
        for path in ('lens','dof.focus_distance','dof.aperture_fstop'):
            data.keyframe_insert(path,frame=f)
        for key in ctx['pip'].feather.keys: key.keyframe_insert('value',frame=f)
    return state


def main():
    args=sys.argv[sys.argv.index('--')+1:]
    folder,library,dest=map(lambda x:Path(x).resolve(),args[:3])
    width,samples=map(int,args[3:5])
    dest.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((folder/'animation.json').read_text())
    ctx=setup(cfg,library,width,samples)
    sc=ctx['scene']
    report=ctx['report']
    bake=args[5]=='bake'
    frames=range(sc.frame_end) if args[5] in ['all','bake'] else map(int,args[5:])
    for n in frames:
        now=time.monotonic()
        path=dest/f'f{n:04}.jpg'
        if not bake and args[5]=='all' and path.exists() and path.stat().st_size>1200:
            continue
        record=pose(ctx,cfg,n,bake)
        if not bake:
            tmp=dest/f'.f{n:04}.jpg'
            sc.render.filepath=str(tmp)
            b.ops.render.render(write_still=True)
            tmp.replace(path)
        if not bake or n%24==0: print('SHOT',n,round(time.monotonic()-now,2),record,flush=True)
        (dest/f'f{n:04}.json').write_text(json.dumps(record))
    report['appearance']=asset_loader.check(ctx)
    (dest/'scene.json').write_text(json.dumps(report,indent=2))
    if bake:
        sc.render.use_motion_blur=bool(cfg['camera']['shutter'])
        sc.render.motion_blur_shutter=cfg['camera']['shutter']
        sc.render.filepath='//build/manual/'
        sc.frame_set(1)
        b.context.preferences.filepaths.save_version=0
        b.ops.wm.save_as_mainfile(filepath=str(folder/'AfterRain.blend'),compress=True)

if __name__=='__main__': main()
