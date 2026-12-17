"""Isolated Blender worker. Inputs are data. Only bundled scene adapters may run."""
import importlib
import json
import sys
from pathlib import Path
import time

import bpy as b

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent),str(HERE.parent/'curly')]
from v2.cache import record, save, digest, fingerprint, valid
from v2.measure import sample
import asset_loader


def main(job):
    spec=job['scene']
    if spec['adapter'] not in {'studio_pose','performance_demo','physics_demo','rebound','polish','guest'}:
        raise ValueError('Unknown animation adapter')
    adapter=importlib.import_module('v2.'+spec['adapter'])
    library=Path(job['library'])
    ctx=asset_loader.load(library)
    if ctx['assets']['digest']!=job['lock']:
        raise ValueError('Asset version changed while queued')
    s=b.context.scene
    s.render.engine='CYCLES'
    s.cycles.device='CPU'
    s.cycles.samples=job['samples']
    s.cycles.use_denoising=True
    s.cycles.denoising_use_gpu=False
    s.cycles.use_animated_seed=False
    s.render.use_persistent_data=True
    w=job['width']
    s.render.resolution_x=w
    s.render.resolution_y=w*16//9
    s.render.resolution_percentage=100
    s.render.fps=30
    s.render.fps_base=1
    s.render.image_settings.file_format='JPEG'
    s.render.image_settings.quality=97
    s.frame_end=spec['frames']
    folder=Path(job['folder'])
    if hasattr(adapter,'setup'):
        adapter.setup(ctx,spec)
    lighting=spec.get('lighting',{})
    for name,scale in lighting.items():
        if not 0<scale<=4 or b.data.objects[name].type!='LIGHT':
            raise ValueError('Invalid light adjustment')
        b.data.objects[name].data.energy*=scale
    for f in job['indices']:
        start=time.monotonic()
        path,jpg=record(folder,f)
        if valid(folder,f,job['key'],w):continue
        s.frame_set(f+1)
        signals=adapter.pose(ctx,spec,f) or {}
        b.context.view_layer.update()
        metrics=sample(ctx,signals)
        if not job.get('measure_only'):
            temp=jpg.with_suffix('.partial.jpg')
            s.render.filepath=str(temp)
            b.ops.render.render(write_still=True)
            temp.replace(jpg)
        save(path,dict(frame=f,key=job['key'],size=[w,w*16//9],asset_lock=job['lock'],
                       sha256=digest(jpg) if not job.get('measure_only') else None,
                       measurement=metrics,metrics_hash=fingerprint(metrics)))
        if f%10==0: print('V2',f,round(time.monotonic()-start,2),flush=True)
    save(folder/'binding.json',dict(assets=ctx['assets']['ids'],digest=job['lock'],
        appearance=asset_loader.check(ctx),engine=b.app.version_string))


if __name__=='__main__':
    main(json.loads(Path(sys.argv[-1]).read_text()))
