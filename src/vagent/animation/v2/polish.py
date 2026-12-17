"""Studio inserts. Retain original blocking, lens, set, and level of detail."""
from math import sin, pi
import bpy
from kit import spring_impulse
from film_stage import pose as source_pose
from .acting import apply
from .performance import sample
from .physics import Physics, progress
from .contact import press_target, vane_overlap
from .support import plant


class Brushing:
    """Decorate the arm target before the source pose's IK and attached droplets."""
    def __init__(self,ctx,params,frame):
        self._c=ctx['curly']
        self._ctx=ctx
        self._frame=frame
        self._params=params

    def __getattr__(self,key):
        return getattr(self._c,key)

    def pose(self,**args):
        m=self._params
        f=self._frame
        weight=progress(f,m['approach'],m['first'])-progress(f,m['last'],m['release'])
        q=progress(f,m['first'],m['last'])
        target,angles=press_target(self._ctx,q,compression_mm=m['compression_mm'],sweep_mm=m['sweep_mm'])
        args['hand_r_world']=args['hand_r_world'].lerp(target,weight)
        args['hand_r_world'].z+=.025*sin(pi*weight)
        args['comb_world_euler']=[a+(b-a)*weight for a,b in zip(args['comb_world_euler'],angles)]
        args['working_reach']+=weight*(1-args['working_reach'])
        self._c.pose(**args)
        self.wrist=(args['hand_r_world']-self._c.paw_r.location).length*1000


def pose(ctx,spec,f):
    frame=spec['start_frame']+f
    cue=spec['motion']
    c,p=ctx['curly'],ctx['pip']
    c.head_pivot.location.z=.278
    p.head_pivot.location.z=.154
    signals={'visible':cue.get('visible',[]),'swing':[]}
    if 'brush' in cue:
        brush=cue['brush']
        proxy=Brushing(ctx,brush,frame)
        source_pose(dict(ctx,curly=proxy),frame/30)
        contact=brush['first']<=frame<=brush['last']
        signals.update(grip=True,contact=contact,wrist_mm=proxy.wrist,
                       vane_teeth=vane_overlap(ctx) if contact else None)
    else:
        source_pose(ctx,frame/30)
    for name,steps in cue.get('steps',{}).items():
        height=plant(name,c if name=='squirrel' else p,frame,steps)
        signals['swing'].extend(name+'_'+k for k,h in height.items() if h>1.e-7)
    for r in cue.get('acting',[]):
        role=r['character']
        state=sample(spec['performance'],r['emotion'],frame,
            start=r['start'],duration=r['duration'],transition=r['transition'],release=r['release'],
            intensity=r['intensity'],delays=r.get('delays'),micro=False)
        apply(ctx,role,state,parts=r['parts'])
        if max(state['weights'].values())>0:
            signals.update(expected=r['intent'],emotion=state['emotion'])
    physics=Physics(**spec['physics'])
    if 'recoil' in cue:
        # Re-time the abrupt lift carried by the legacy pelvis and torso scale.
        pulse=cue['recoil']
        t=frame/30.-pulse['at_s']
        old=.027*max(0.,spring_impulse(t,4,.22))+.278*.066*spring_impulse(t,4,.29)
        new=pulse['amplitude_m']*physics.impulse(t*pulse['speed'])
        c.pelvis.location.z+=(new-old)*pulse['weight']
    for kick in cue.get('impulses',[]):
        age=frame-kick['frame']-kick.get('delay',physics.follow_delay_frames)
        pulse=physics.impulse(age/30)*progress(spec['frames']-1-f,0,9)
        c.tail_pivot.rotation_euler.y+=kick['tail']*pulse
        for ear in c.ears.values():
            ear.rotation_euler.x+=kick['ears']*pulse
    bpy.context.view_layer.update()
    return signals
