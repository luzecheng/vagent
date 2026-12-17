"""The two actors and the red comb. Episode-specific staging driven by a compiled beat sheet."""
from math import pi,sin
import bpy as b
from film_stage import reset, V, grip, cam, blink
from .performance import sample
from .acting import apply
from .physics import progress, anticipate, arc, ease, Physics
from .contact import press_target, vane_overlap
from .timing import current


def setup(ctx,spec):
    plan=spec['plan']
    beats=plan['beats']
    adapters={'inspect','raise_comb','flatten_feather','lift_teeth','draw_back','nod',
              'feather_spring_back','freeze','look_at_comb','wing_flutter'}
    if any(x['action'] not in adapters for x in beats):
        raise ValueError("Unknown rebound action")
    ctx['marks']={x['id']:x['start'] for x in beats}
    ctx['beat_map']={x['id']:x for x in beats}
    ctx['motion']=Physics(**spec['physics'])


def pose(ctx,spec,f):
    plan=spec['plan']
    beat=current(plan,f)
    m=ctx['marks']
    phys=ctx['motion']
    c,p=ctx['curly'],ctx['pip']
    t=f/30.
    reset(ctx,t+spec.get('start_frame',0)/plan['fps'])
    def step(start,end):
        return progress(f,m[start],m[end])
    q1=step('first','reset')
    back=step('reset','second')
    q2=step('second','release')
    forward=step('raise','first')
    withdraw=step('release','wait')
    wait=step('wait','pop')
    check=step('check','finish')
    finish=progress(f,m['finish'],plan['frames']-1)
    age=f-m['pop']
    timing=age/30.
    impulse=phys.impulse((age+1)/30.)
    tw=sin(2*pi*wait)**2*wait
    # A resisting vaned feather slips up slightly as the comb resets.
    first=.95*ctx['beat_map']['first']['intensity']
    final=.95*ctx['beat_map']['second']['intensity']
    pressed=first*q1-.115*back+(final-first+.115)*q2
    curl=1-pressed+final*phys.response((age+1)/30.)+.086*tw
    curl+=.022*sin(t*3.38)*(1-forward+finish)
    contact=beat['action']=='flatten_feather'
    lift=sin(pi*back)
    tug=sin(pi*q1)*.55+sin(pi*q2)
    flutter=sin(pi*finish)
    amazed=sin(check*pi)
    lean=forward-withdraw
    lag=phys.follow_delay_frames
    # Safe motion at the crown. The eyes lead the head during the double take.
    gaze=V((.127,-.213,.66)).lerp(V((-.05,-.91,.522)),max(check,finish))
    recoil=phys.impulse((age-1)/30)
    p.pose(body_bob=.0022*sin(t*3.1)+.006*flutter,
           body_squash=1-.03*tug+.043*recoil+.019*flutter,
           head_rot=(.025*sin(2.5*t)*(1-lean)-.046*recoil,
                     .043*tug-.19*check+.065*flutter,.04*sin(t*2.)-.12*amazed),
           blink=blink(t,m['raise']/30,(m['pop']+17)/30,(m['finish']+5)/30),
           bill_open=.18+.09*tug+.38*flutter+.16*check,
           happy_squint=.1+.18*check,wing_flap=.17+.18*tug+flutter*(.43+.23*sin(f*1.02)),
           curl_amount=curl,press_angle=1.18*max(0,1-curl),curl_whip_x=.43*impulse+.04*tug+.21*tw,
           snap_burst=max(0.,min(1.,(age+1)/10.)))
    b.context.view_layer.update()
    crown=p.crown_world_pos()
    rest=V((-.058,-.166,.352))
    hand=rest.copy()
    angles=(.025,-1.23,.07)
    pre=step('ready','raise')
    if f<m['raise']:
        hand+=V((-.022,-.005,-.035))*pre
        angles=(.025,-1.23-.18*pre,.07)
    elif f<=m['wait']:
        # The same shape-key sample drives the hand target and all 13 teeth.
        sweep=min(1.,max(0.,q1-back+q2))
        target,rot=press_target(ctx,sweep,**spec.get('brush',{}))
        hand=target
        angles=rot
        if f<m['first']:
            u=(f-m['raise'])/(m['first']-m['raise'])
            hand=V(arc(rest+V((-.022,-.005,-.035)),target,u,(.078,-.044,.056)))
            angles=tuple(a+(z-a)*forward for a,z in zip((.025,-1.41,.07),rot))
        elif f>=m['release']:
            u=(f-m['release'])/(m['wait']-m['release'])
            hand=V(arc(target,rest,u,(.004,-.041,.058)))
            angles=tuple(a+(z-a)*withdraw for a,z in zip(rot,(.025,-1.23,.07)))
        else:
            hand.z+=.041*lift
            hand.y-=.012*lift
    reaction=next(r for r in plan['tracks'] if r['character']=='squirrel')
    delay=reaction['delays']
    elapsed=f-reaction['start']
    recoil_start=elapsed-delay.get('body',0)
    shock_reach=phys.impulse((recoil_start+1)/30)
    if age>=0:
        hand+=V((-.012,-.02,.045))*shock_reach
        hand.x+=.038*amazed
        hand.z+=.018*amazed-.022*finish
        angles=(.025,-1.23-.06*amazed+.07*finish,.07-.22*amazed)
    hold=withdraw*(1-progress(f,m['pop']+18,m['check']+13))
    nod=.16*sin(pi*wait)
    eyelid=blink(t,(m['raise']+4)/30,(m['wait']-3)/30,(m['finish']+9)/30)
    pride=hold*(1-check)
    intent=forward*(1-withdraw)
    facing=V((.157,-.035,.610)).lerp(hand+V((.065,-.035,.03)),amazed)
    # Isolate the passive compensation from the delayed tail impulse. The
    # pelvis carries the base of the tail while the curl keeps its local pose.
    tail_lag=delay.get('tail',lag)
    lock_tail=age>=0 and elapsed<tail_lag
    c.pose(body_lean=(.024+.048*intent-.045*pride-.028*shock_reach,
                      .024+.055*intent-.046*pride-.045*shock_reach,0.),
           body_squash=1-.024*pre*(1-forward)+.026*hold+.013*shock_reach,
           body_bob=.0031*sin(min(t,m['pop']/30)*2.5)-.013*pre*(1-forward),
           head_rot=(-.068-.076*intent+nod+.24*amazed,.197*intent-.099*hold+.14*amazed,
                     .61+.076*intent-.61*amazed-.06*finish),
           squint_l=max(eyelid,.18+.50*intent+.34*pride+.13*finish),
           squint_r=max(eyelid,.08+.16*intent+.44*pride+.13*finish),
           lower_lid_l=.11+.42*intent+.34*hold,lower_lid_r=.11+.39*hold,
           brow_l_h=-.008*intent-.006*hold+.015*amazed,brow_r_h=.005*intent+.009*amazed,
           brow_l_tilt=.19*intent,brow_r_tilt=.18*intent,
           jaw_open=.04+.052*hold+.18*amazed+.05*finish,tongue_out=.81*intent,
           left_elbow_rot=(-.89,-.16,.40),hand_r_world=hand,comb_world_euler=angles,
           working_reach=lean,look_target=facing,tail_sway=.073*sin(min(t,(m['pop']-1)/30)*2.6))
    if lock_tail:
        c.tail_pivot.rotation_euler.x=-.6*(.024-.045)
        c.tail_pivot.rotation_euler.y=.41*.073*sin((m['pop']-1)/30*2.6)-.76*(.024-.046)
    # Use per-part ramps. In particular the jaw must not fire with the eyelids.
    groups={}
    for cue in plan['tracks']:
        state=sample(spec['performance'],cue['emotion'],f,start=cue['start'],duration=cue['duration'],
                  transition=cue['transition'],release=cue['release'],delays=cue['delays'],
                  intensity=cue['intensity'],micro=False)
        groups[cue['character']]=state['weights']
        apply(ctx,cue['character'],state,parts=cue['parts'],look=facing if cue['character']=='squirrel' else None)
    # A turn toward the actual subject precedes fine eye tracking.
    c.head_pivot.rotation_euler.z+=.29*groups['squirrel']['head']
    from cast import _aim_eyeball
    for eye in c.eyes.values():
        _aim_eyeball(eye,facing,.59,.60)
    grip(ctx)
    b.context.view_layer.update()
    comb_target=ctx['studio']['comb'].teeth_world_pos()
    see=comb_target+V((.014*sin(t*4.91),-.119,.018))
    see=see.lerp(crown+V((.04,-.15,.113)),step('release','wait'))
    see=see.lerp(gaze,check)
    for eye in p.eyes.values():
        _aim_eyeball(eye,see,.58,.61)
    # Ears and spiral lag the chest. The reaction delay belongs to this cue.
    trail=phys.impulse((elapsed-delay.get('tail',lag)+1)/30)
    c.tail_pivot.rotation_euler.y+=-.174*trail+.05*amazed
    for ear in c.ears.values():
        ear.rotation_euler.x+=.23*phys.impulse((recoil_start-lag+1)/30)
    camera=next(k['camera'] for k in reversed(plan['cameras']) if k['frame']<=f)
    if camera=='macro':
        u=step('first','wait')
        cam(ctx,(.19,-1.114,.595),(.17,-.018,.533-.036*u),71+5*u,(.168,-.04,.545),6.5)
        visible=['duck']
    else:
        u=forward
        jolt=impulse if camera=='impact' else 0.
        cam(ctx,(.036,-1.824+.081*u+.088*check+.044*jolt,.594),
            (-.02+.012*u-.005*check,0,.47+.045*u+.016*check+.012*jolt),
            51+1.5*u+1.5*check,(0,-.06,.54),4.6)
        visible=['duck','squirrel']
    incidental=None
    if not contact:
        from .measure import contact as measure_contact
        incidental=measure_contact(ctx)
    return dict(vane_teeth=vane_overlap(ctx) if contact else None,incidental=incidental,beat=beat['id'],action=beat['action'],contact=contact,grip=True,curl=curl,visible=visible,
        wrist_mm=(hand-c.paw_r.location).length*1000,groups=groups,ear=float(c.ears['L'].rotation_euler.x),
        camera=camera,look={'squirrel':list(facing),'duck':list(see)},
        emotion=reaction['emotion'] if beat['type']=='reaction' else None,
        expected=spec.get('intent') if beat['type']=='reaction' else None)
