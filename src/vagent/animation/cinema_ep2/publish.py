"""Publish only complete, fully decoded, local Cinema Episode 02 renders."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from PIL import Image,ImageDraw

from ..cinema_v3.delivery import _verify
from ..v2.media import encode_args,soundtrack_check
from ..v2.checks import pixels
from ..v2.cache import save,digest,fingerprint
from ..viewer import library
from .screening import write_page,ScreenBoard
from .story import plan
from .finish2 import EXPOSURES,film_look,overlay,snapshot

HERE=Path(__file__).resolve().parent
def read(path):return json.loads(path.read_text(encoding='utf8'))

def board_at(root):
    board=read(root/'animation.json')
    ScreenBoard.model_validate(board)
    if film_key(board)!=film_key(plan()):
        raise ValueError('The baked film has a fixed camera and event track. Restore the original shot timing or rebuild the scene.')
    return board

def film_key(board):
    base={k:v for k,v in board.items() if k not in ('title','shots','grade')}
    return fingerprint([base,[(r['id'],r['start']) for r in board['shots']]])

def plate(folder,n,step,size,board):
    n-=n%step
    path=folder/f'f{n:04d}.jpg'
    if digest(path)!=path.with_suffix('.sha256').read_text().strip():
        raise ValueError(f'Invalid frame {n}')
    with Image.open(path) as src:
        if src.size!=size:raise ValueError(f'Wrong plate size at {n}')
        return film_look(src,n,board)

def checks(root,board,movie,preview):
    width,height=(384,216) if preview else (1280,720)
    evidence=_verify(movie,(width,height),1440,24)
    sound=read(root/'build/sound.json')
    sync=soundtrack_check(movie,root/'build/mix.wav',[round(24*v) for v in sound['events'].values()],fps=24)
    if any(v is None for v in sync.values()):raise ValueError('Missing cue in mix')
    cuts=[round(s['start']*24) for s in board['shots'][1:]]
    motion=pixels(movie,1440,cuts=cuts,flashes=[n+i for n in EXPOSURES for i in range(7)],size=(128,72))
    rows=read(root/'build/poses.json')
    if [r['frame'] for r in rows]!=list(range(1440)):raise ValueError('Incomplete performance')
    def visible(row,role):
        x,y,d=row[role]
        return 0<=x<=1 and 0<=y<=1 and d>0
    together=[r for r in rows if r['id'] in ('friends','cheek','portrait','last')]
    good=sum(visible(r,'gigi') and visible(r,'milo') for r in together)
    adjustment=1000*(rows[1420]['camera_xyz'][2]-rows[1405]['camera_xyz'][2])
    gap=max(1000*r['grip'] for r in rows)
    if good!=len(together) or abs(adjustment-1)>.01 or gap>1:
        raise ValueError(f'Blocking error: {good}/{len(together)}, {adjustment} mm, grip error {gap} mm')
    saved=read(root/'build/readback.json')
    brace=[saved[r['frame']]['wing_mm'] for r in rows if r['id']=='anchor']
    lift=(saved[1420]['prop_z']-saved[1405]['prop_z'])*1000
    if len(saved)!=1440 or len(brace)!=39 or max(brace)>.1 or abs(lift-1)>.01:
        raise ValueError('Saved wing or final camera position changed')
    return dict(evidence,frames=1440,fps=24,preview=preview,file=movie.name,dialogue=False,shots=len(board['shots']),
      resolution=f'{width}x{height}',internal_render_resolution=f'{width}x{height}',internal_animation_cadence_fps=8 if preview else 24,
      renderer='Blender Cycles CPU',samples=1 if preview else board['samples'],motion=motion,photo_frame=1242,
      exposure_frames=list(EXPOSURES),final_hold=dict(exposure_source=1425 if preview else 1427,first_frame=1428,end_exclusive=1440),
      sound=sound,source_sha256=digest(root/'HalfFace.blend'),board_key=fingerprint(board),
      audio_hash=digest(root/'build/mix.wav'),
      aac_shift_samples=sync,max_abs_aac_shift_ms=max(map(abs,sync.values()))/48,
      rig=dict(measured_frames=len(rows),gigi_milo_in_frame=good,pair_frames=len(together),
         final_camera_lift_mm=lift,max_grip_target_error_mm=gap,readback_frames=len(saved),
         brace_frames=len(brace),max_wing_target_mm=max(brace)),
      manual_review=['手指、脚掌、接触阴影与镜面反射','快速俯仰和高塔坠落','喜剧停顿与拟音听感'])
def encode(root,board,tmp,preview):
    size=(384,216) if preview else (1280,720)
    step=3 if preview else 1
    folder=root/'build'/('rush' if preview else 'frames')
    thumb=tmp/'thumbs'
    thumb.mkdir()
    stills={}
    for r,end in zip(board['shots'],board['shots'][1:]+[dict(start=60)]):
        bias={'memory':.65,'print':.7,'portrait':.60,'miss':.16,'last':.86,'millimeter':.60,'rise':.2,'bend':.78,'sky':.20}.get(r['id'],.51)
        n=round(24*(r['start']*(1-bias)+end['start']*bias))
        stills[n]=r['id']
    sheet=Image.new('RGB',(4*320,9*205),'#10201f')
    draw=ImageDraw.Draw(sheet)
    photo=snapshot(plate(folder,1242,step,size,board))
    photo.save(tmp/'portrait.jpg',quality=97,subsampling=0)
    name='preview.mp4' if preview else 'animation_zh.mp4'
    movie=tmp/name
    first=plate(folder,0,step,size,board)
    first.save(tmp/'cover.jpg',quality=96,subsampling=0)
    cmd=['ffmpeg','-nostdin','-v','error','-xerror','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{size[0]}x{size[1]}',
      '-framerate','24','-i','pipe:0','-i',str(root/'build/mix.wav'),'-i',str(tmp/'cover.jpg'),'-filter:v:0',f'scale={size[0]}:{size[1]}:out_color_matrix=bt709,setsar=1',
      *encode_args(quality=15),str(movie)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        with proc.stdin as pipe:
            for n in range(1440):
                if n%step==0:current=plate(folder,n,step,size,board)
                # Keep the actual instant exposure while its flash fades.
                # Both friends are looking at the lens before the blink.
                if n==EXPOSURES[-1]-1:
                    last_picture=current.copy()
                frame=overlay((last_picture if n>=EXPOSURES[-1] else current).copy(),n,photo)
                if n in stills:
                    tile=frame.resize((320,180),Image.Resampling.LANCZOS)
                    tile.save(thumb/(stills[n]+'.jpg'),quality=92)
                    idx=list(stills).index(n)
                    x=(idx%4)*320;y=(idx//4)*205
                    sheet.paste(tile,(x,y))
                    draw.text((x+7,y+185),f'{idx+1:02}   /   {n/24:05.2f} s    {stills[n]}',fill='#ffdb9d')
                pipe.write(frame.tobytes())
                if n%144==0:print('COMPOSE',n,flush=True)
    if proc.returncode:raise RuntimeError('FFmpeg did not finish')
    draw.text((356,1712),'CURLY   /   A LITTLE HIGHER      +      VAGENT CINEMA      +      S01 E02       /       24 FPS',fill='#ffdfad')
    sheet.save(tmp/'shots.jpg',quality=94,subsampling=0)
    return movie

def publish(root,preview=False):
    root=Path(root).resolve()
    build=root/'build'
    board=board_at(root)
    with TemporaryDirectory(dir=build,prefix='.grade-') as td:
        tmp=Path(td)
        movie=encode(root,board,tmp,preview)
        report=checks(root,board,movie,preview)
        if not preview:
            from ...qa.motion_review import write_checks

            write_checks(root, board, movie=movie, candidate=movie.name)
        save(tmp/'review.json',report)
        shipped=(root/'rendered.json').exists()
        if not (preview and shipped):
            (build/'thumbs').mkdir(exist_ok=True)
            for image in (tmp/'thumbs').glob('*.jpg'):image.replace(build/'thumbs'/image.name)
            shutil.copyfile(tmp/'cover.jpg',build/'frame-0001.jpg')
            save(build/'board.json',board)
        for name in ['cover.jpg','shots.jpg','review.json','portrait.jpg']:
            dst=build/('preview_'+name) if preview else (build if name=='cover.jpg' else root)/name
            (tmp/name).replace(dst)
        movie.replace(root/movie.name)
        save(root/('build/preview_board.json' if preview else 'rendered.json'),board)
        if not preview:
            from ..publishing import write_notes

            write_notes(root)
        write_page(root,board,report)
        if root.parent.name=='Animation-Studio':library(root.parent)
    return root/movie.name

if __name__=='__main__':
    import sys
    print(publish(sys.argv[1],'--preview' in sys.argv))
