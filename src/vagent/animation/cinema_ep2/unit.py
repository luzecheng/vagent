"""Blender stage and framing pass. Generate review plates or bake a portable animation."""
import json,sys,time
from pathlib import Path
import bpy as b
import numpy as np
from mathutils import Vector as V
from math import sin,pi,cos
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v2 import asset_loader
from cinema_v3 import players,blender_job
from cinema_v3.movement import pulse as P, ring, ease as E
from cinema_ep2 import story,cast2,tower,avenue

def shoot(cam,id,u,t,a,g,s):
    head,camprop,duck=a['head'],a['camera'],a['duck']
    blend=E(u,0,1)
    # aim, horizontal field at the subject, lens, horizontal and vertical view slopes, f-stop
    def view(pt,width,lens=54,dx=.08,dz=.026,stop=2.05,focus=None,roll=0.):
        aim=V(pt)
        vec=V((dx,-1,dz)).normalized()
        eye=aim+vec*width*lens/36
        cam.location=eye
        cam.rotation_euler=(-vec).to_track_quat('-Z','Y').to_euler()
        cam.rotation_euler.rotate_axis('Z',roll)
        cam.data.lens=lens
        cam.data.dof.focus_distance=(eye-(V(focus) if focus is not None else aim)).dot(vec)
        cam.data.dof.aperture_fstop=stop
    if id=='hoof':
        view((.442+.092*u,.465-.32*u,.162+.065*u),1.42-.38*u,44,-.47+.08*u,-.065,3.7)
    elif id=='bell':view(head.lerp(camprop,.63-.49*blend),.68+.34*blend,48,.44,.08,2.7)
    elif id=='rise':
        v=E(u,0,1)
        view((.764,.218,.23+2.17*v),1.63+.21*sin(pi*u)+.46*v,40,-.43+.31*u,-.12-.11*sin(pi*u),3.4)
    elif id=='welcome':view(g+V((-.05,-.11,.023)),2.01-.12*u,59,-.44+.09*u,-.048,3.3)
    elif id=='extend':view(head.lerp(camprop,.5),1.44-.34*u,47,.62,.052,3.1)
    elif id=='finder':
        z=.229+sum(d*E(t,k-.42,k+.18)+.048*ring(t,k,2.5,5) for k,d in [(11.35,.56),(13,.87)])
        view((.785,.168,z),1.42-.14*u,56,-.23,0.,4.)
    elif id=='half':
        view((.79,.08,1.94+.365*E(t,14.33,14.98)-.15*E(t,15.4,15.84)),1.08,64,-.30,0,4.2)
    elif id=='hint':view(g+V((-.06,-.14,-.079)),1.72+.24*blend,58,-.33,.08,3.4)
    elif id=='idea':view(head+V((.044,-.021,.002)),.91-.25*blend,63,.32,.05,2.85)
    elif id=='seat':view((-1.258,0,.468+.052*blend),2.42+.116*u,46,.41,.025,3.1)
    elif id=='ladder':view((-1.22,0,.94),3.82+.29*u,44,.235,-.095,3.48)
    elif id=='boxes':view((-1.22,.05,1.08+.462*blend),4.45+1.99*blend,42,.15,-.166,4.3)
    elif id=='anchor':view(duck+V((.08,-.03,.041)),.906+.15*u,53,.365,.042,2.9)
    elif id=='tower':view((-.242,0,1.484),6.98-.51*u,40,-.235+.3*u,-.165,4.)
    elif id=='balance':view(head.lerp(camprop,.42),1.8-.43*blend,53,.34,-.217,3.27,roll=.035*sin(6*t))
    elif id=='miss':view((.732,.154,2.42),1.61,61,-.3,-.01,4)
    elif id=='sky':view((.17,13.7,17.27),8.96,46,-.15,-.92,5.,roll=.08-.045*u)
    elif id=='crack':view(head.lerp(camprop,.27),1.36-.47*blend,51,.45,-.064,2.6,roll=.081*E(t,35.33,35.71))
    elif id=='fall':view((-.94,-.13,1.70-.76*E(u,.68,1)),6.96-2.71*E(u,.72,1),42,.18+.05*u,-.108+.15*u,4.44,roll=.06*sin(u*pi))
    elif id=='leaves':view((-.698,-.702,.28+.38*(1-E(t,37.5,37.85))),2.54-1.17*blend,52,.24,.026,3.)
    elif id=='tiny':view(s+V((-.034,-.008,.011)),.498-.149*u,63,-.21,.114,6.5)
    elif id=='bend':
        v=E(t,41.93,43.96)
        view(g+V((-.08,-.09,-.107*(1-v))),2.64-.44*v,43,-.32+.2*v,-.172+.16*v,3.62)
    elif id in ('friends','cheek','portrait','last'):
        w={'friends':2.03,'cheek':1.94,'portrait':1.87,'last':1.82}[id]
        view((.439,-.659,.398),w-.12*u,58,-.11+.09*u,.016,4.84,focus=(.425,-.825,.283))
    elif id=='realize':view(head+V((.063,-.02,.018)),.896-.14*u,52,.53,.03,3.12)
    elif id=='low':view((-.58,-.858,.231-.026*blend),1.254-.201*blend,47,.59,.082,3.94)
    elif id in ('print','memory'):view((-.456,-.91,.16),.847+.28*blend,49,.92,.07,3.56)
    elif id=='climb':view((.076+.075*u,-.877,.089),.54-.09*u,57,.086,.154,6.84)
    elif id=='nod':view(head+V((.03,-.032,.032)),.764,62,.6,.194,3.48)
    elif id=='millimeter':view(camprop+V((.039,-.023,-.017)),.302-.04*u,61,1.25,.008,7.91)
    else:raise RuntimeError(id)

def main():
    args=sys.argv[sys.argv.index('--')+1:]
    root,library=map(lambda x:Path(x).resolve(),args[:2])
    mode=args[2]
    board=json.loads((root/'animation.json').read_text())
    ctx=asset_loader.load(library,board['asset_lock'])
    players.setup(ctx,board)
    sc=blender_job.configure(board,board['width'],board['samples'])
    sc.render.use_motion_blur=False
    cast2.setup(ctx)
    gear=tower.setup()
    cam=avenue.build(ctx,board)
    b.context.view_layer.update()
    bake=mode=='bake'
    if bake:
        from cinema_ep2 import record
        rec=record.Capture(ctx)
        frames=range(1440)
    else:
        out=root/'build'/mode
        out.mkdir(parents=True,exist_ok=True)
        sc.render.resolution_x=int(args[3]);sc.render.resolution_y=int(args[3])*9//16
        sc.cycles.samples=int(args[4])
        frames=[round(24*float(t)) for t in args[5:]] or [round((row['start']*.5+end*.5)*24) for row,end in zip(board['shots'],[r['start'] for r in board['shots'][1:]]+[60])]
    for n in frames:
        t=n/24
        id,u=story.cut(board,t)
        base=tower.pose(gear,t)
        g,s=cast2.guests(ctx,t)
        actors=cast2.actors(ctx,t,base,g,s)
        avenue.weather(ctx,t,n+1,bake)
        shoot(cam,id,u,t,actors,g,s)
        b.context.view_layer.update()
        if bake:
            rec.add(n,id,actors,g,s)
            if ctx['brace_error'] is not None:
                rec.rows[-1]['wing_error_mm']=ctx['brace_error']*1000
            if n%72==0:print('pose',n,id,flush=True)
        else:
            dest=out/f'f{n:04}.jpg'
            print('pose',n,id,*(list(map(lambda x:round(x,3),pt)) for pt in (g,s,actors['head'],actors['camera'])),flush=True)
            sc.render.filepath=str(dest)
            b.ops.render.render(write_still=True)
    asset_loader.check(ctx)
    if bake:rec.save(root,board)

if __name__=='__main__':main()
