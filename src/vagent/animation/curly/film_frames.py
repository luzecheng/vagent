"""Render selected or contiguous 30 fps frames, using a separate set for the final print."""
import argparse
import sys
import time
from pathlib import Path
import bpy as b

sys.path.insert(0,str(Path(__file__).resolve().parent))


def setup(folder,part):
    if part=='print':
        import print_gag
        return print_gag,print_gag.setup(folder/'build'/'portrait.jpg')
    import film_stage
    return film_stage,film_stage.setup()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('take')
    p.add_argument('--part',default='main')
    p.add_argument('--frames',type=int,nargs='+')
    p.add_argument('--span',type=int,nargs=2)
    p.add_argument('--width',type=int,default=720)
    p.add_argument('--samples',type=int,default=3)
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    folder=args.folder.resolve()
    module,ctx=setup(folder,args.part)
    dest=folder/'build'/args.take
    dest.mkdir(exist_ok=True,parents=True)
    s=b.context.scene
    s.render.engine='CYCLES'
    s.cycles.device='CPU'
    s.cycles.samples=args.samples
    s.cycles.use_denoising=True
    s.cycles.denoising_use_gpu=False
    s.cycles.use_animated_seed=False
    s.render.use_persistent_data=True
    s.render.resolution_x=args.width
    s.render.resolution_y=round(args.width*16/9)
    s.render.resolution_percentage=100
    s.render.image_settings.file_format='JPEG'
    s.render.image_settings.quality=97
    s.render.fps=30
    s.frame_end=1800
    for f in (args.frames if args.frames else range(*args.span)):
        target=dest/f'f{f:04d}.jpg'
        if target.exists() and target.stat().st_size>4000 and target.read_bytes().endswith(b'\xff\xd9'):
            continue
        t=time.monotonic()
        s.frame_set(f+1)
        module.pose(ctx,f/30)
        s.render.filepath=str(target)
        b.ops.render.render(write_still=True)
        print(f'{f:04d} | {time.monotonic()-t:.2f}s',flush=True)


if __name__=='__main__':
    main()
