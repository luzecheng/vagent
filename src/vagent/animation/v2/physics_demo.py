"""Three independent motion studies on the studio set."""
from math import pi,sin
import bpy as b
from film_stage import reset,V,cam,grip,scale,blink
from .contact import press_target
from .physics import Physics,anticipate,arc,progress


def pose(ctx,spec,f):
    params=Physics(**spec['physics'])
    m=spec['motion']
    t=f/30
    reset(ctx,t)
    c,p=ctx['curly'],ctx['pip']
    lift=m['takeoff']
    land=lift+m['flight_frames']
    rise=params.flight(f-lift,m['flight_frames'])
    p.root.location.z+=rise
    prep=progress(f,2,lift-5)-progress(f,lift-5,lift+1)
    take=progress(f,lift-5,lift+1)-progress(f,lift+1,land)
    hit=params.impulse((f-land)/30)
    squash=-prep+.95*take-1.51*hit
    lag=params.follow_delay_frames
    plume=params.impulse((f-lift-lag//2)/30)-params.impulse((f-land-lag//2)/30)
    q=progress(f,m['contact'],m['pressed'])
    pop=(f-m['pop']+1)/30
    curl=1-.95*q+.95*params.response(pop)
    twist=.37*plume+.46*params.impulse(pop)
    # Keep the feather rooted throughout compression and the oscillation.
    p.pose(body_squash=params.scale(squash)[2],body_bob=.0014*sin(t*4),
           head_rot=(.12*prep-.09*take,.12*plume,0),blink=blink(t, .28, .96, 3.54, 5.52),
           wing_flap=.15+.79*take+.24*hit+.33*params.impulse(pop),bill_open=.14+.6*take+.32*hit,
           curl_amount=curl,press_angle=1.18*(1-curl),curl_whip_x=twist,
           snap_burst=max(0,min(1,pop/.26)),look_target=V((.165,-.2,.638)))
    b.context.view_layer.update()
    u=progress(f,m['approach'],m['contact'])
    off=progress(f,m['pressed'],m['withdraw'])
    hand=V((-.06,-.168,.342))
    contact=m['contact']<=f<=m['pressed']
    angle=(0,-1.22,0)
    if m['approach']<=f<=m['withdraw']:
        goal,rot=press_target(ctx,q)
        a=(f-m['approach'])/(m['contact']-m['approach'])
        if off:
            a=1-(f-m['pressed'])/(m['withdraw']-m['pressed'])
        hand=V(arc(hand,goal,a,(.006,-.058,.075)))
        angle=tuple(x+(y-x)*(u-off) for x,y in zip(angle,rot))
    def turn(k):
        return .93*anticipate((k-m['turn'])/(m['stop']-m['turn']),params.anticipation)
    body=turn(f)
    trailing=params.follow(turn,f)
    impulse=params.impulse((f-m['stop']-lag)/30)
    recoil=params.impulse(pop-.15)
    # The feet support a lateral weight shift as the torso turns.
    c.pose(body_lean=(.014-.106*recoil,.078*(u-off)+.093*body,.33*body),
           head_rot=(-.16*(u-off)-.08*recoil,.14*impulse,.17-.99*body),
           tail_sway=.25*trailing+1.12*(body-trailing)+.50*impulse-.28*recoil,
           brow_l_h=.021*recoil,brow_r_h=.027*recoil,squint_l=.25-.18*recoil,squint_r=.13,
           jaw_open=.14+.25*abs(recoil),hand_r_world=hand,comb_world_euler=angle,
           working_reach=u-off,look_target=V((.16,-.04,.56+.09*(1-q))))
    c.pelvis.location.x=params.balance(body*.75,.27,.036)
    for ear in c.ears.values():
        ear.rotation_euler.x+=.36*impulse+.26*params.impulse(pop-.19)
    grip(ctx,progress(f,m['windup'],m['approach'])-progress(f,m['turn'],m['stop']))
    if f<m['windup']:
        cam(ctx,(.181,-1.385,.51),(.167,-.03,.528),65,(.17,-.061,.5),7)
        visible=['duck']
    elif m['contact']<=f<m['turn']:
        cam(ctx,(.193,-1.21,.645),(.168,-.023,.54),68,(.165,-.046,.55),6.5)
        visible=['duck']
    else:
        cam(ctx,(0,-1.805,.606),(-.019,0,.492),52,(0,-.061,.50),6)
        visible=['squirrel','duck']
    return dict(airborne=['duck'] if rise>0 else [],height_mm=rise*1000,body_scale=params.scale(squash)[2],
                grip=m['approach']<=f<=m['turn'],contact=contact,visible=visible,curl=curl,
                wrist_mm=(hand-c.paw_r.location).length*1000,body=body,follow=trailing)
