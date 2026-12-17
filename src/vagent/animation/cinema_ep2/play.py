"""Local-only render worker. Supports checked frame resume and an optional Metal device."""
from pathlib import Path
import bpy, time, sys, hashlib, json
args=sys.argv[sys.argv.index('--')+1:]
folder=Path(args[0]).resolve()
folder.mkdir(parents=True,exist_ok=True)
width,samples=int(args[1]),int(args[2])
sc=bpy.context.scene
if args[3]=='metal':
    p=bpy.context.preferences.addons['cycles'].preferences
    p.compute_device_type='METAL'
    p.refresh_devices()
    if not any(d.type=='METAL' for d in p.devices): raise RuntimeError('Metal not available')
    for d in p.devices: d.use=(d.type=='METAL')
    sc.cycles.device='GPU'
else: sc.cycles.device='CPU'
sc.render.use_motion_blur=False
sc.render.resolution_x=width
sc.render.resolution_y=width*9//16
# Flush transient Cycles state between views. Keep the on-disk SHA-256 cache.
sc.render.use_persistent_data=False
sc.cycles.samples=samples
sc.cycles.denoising_use_gpu=False
def batch():
    for span in args[4:] or ['0:'+str(sc.frame_end)]:
        if ':' not in span:yield int(span)
        else:yield from range(*[int(i) for i in span.split(':')])
for i in batch():
    plate=folder/f'f{i:04}.jpg'
    sha=plate.with_suffix('.sha256')
    if plate.exists() and sha.exists() and hashlib.sha256(plate.read_bytes()).hexdigest()==sha.read_text().strip():continue
    start=time.monotonic()
    sc.frame_set(i+1)
    tmp=folder/('.'+plate.name)
    sc.render.filepath=str(tmp)
    bpy.ops.render.render(write_still=True)
    tmp.replace(plate)
    sha.write_text(hashlib.sha256(plate.read_bytes()).hexdigest())
    print("FRAME",i,round(time.monotonic()-start,3),flush=True)
