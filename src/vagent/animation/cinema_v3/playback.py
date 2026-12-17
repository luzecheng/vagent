"""Re-render a selected range of frames from a saved, animated .blend without external caches."""
import sys, hashlib, time
from pathlib import Path
import bpy

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    args=sys.argv[sys.argv.index('--')+1:]
    sc=bpy.context.scene
    dest=Path(args[0]).resolve()
    dest.mkdir(parents=True,exist_ok=True)
    sc.render.resolution_x=int(args[1])
    sc.render.resolution_y=round(int(args[1])*9/16)
    sc.cycles.samples=int(args[2])
    if args[3]=='still':
        sc.render.use_motion_blur=False
    frames=map(int,args[4:]) if args[4:] else range(sc.frame_end)
    for i in frames:
        path=dest/f'f{i:04d}.jpg'
        checksum=path.with_suffix('.sha256')
        if (not path.is_symlink() and path.is_file() and checksum.is_file()
                and sha(path)==checksum.read_text().strip()):
            continue
        now=time.monotonic()
        tmp=dest/f'.f{i:04d}.jpg'
        sc.frame_set(i+1)
        sc.render.filepath=str(tmp)
        bpy.ops.render.render(write_still=True)
        tmp.replace(path)
        checksum.write_text(sha(path))
        print('PLATE',i,round(time.monotonic()-now,2),flush=True)

if __name__=='__main__': main()
