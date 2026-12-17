"""Augment the locked studio puppets with a second coat and world-space contact targets."""
from math import sin, cos, pi
import bpy as b
import numpy as np
from mathutils import Vector as V, Euler
from .movement import walk, mix, ease, pulse, ring


def groom(settings, seed):
    # The plies follow the limb surface. Only touch *new* guides, never the V2 curves.
    from felt import wool
    rng = np.random.default_rng(seed)
    count = 0
    for side in 'LR':
        for name in ('Curly_Leg_', 'Curly_UpperArm_', 'Curly_Forearm_', 'Curly_FootPad_'):
            ob = b.data.objects[name+side+('_Mesh' if side=='R' and name in ('Curly_UpperArm_', 'Curly_Forearm_') else '')]
            n = round((1100 if 'Foot' in name else 2350) * settings['density'])
            if n < 1:
                continue
            wool(ob,rng,n, settings['length']*(.48 if 'Foot' in name else 1.))
            ob_hair = b.data.objects[ob.name+' • wool']
            pos = ob_hair.data.attributes['position'].data
            a = np.empty((n,4,3),dtype='f')
            pos.foreach_get('vector',a.ravel())
            a[:,:,2] -= settings['length']*settings['lay']*np.linspace(0,1,4)**2/ob.scale.z
            pos.foreach_set('vector',a.ravel())
            count += n
    return count


def setup(ctx, cfg):
    D=b.data
    # Keep only the released cast and the handheld part of the studio camera.
    for ob in list(D.objects):
        if not any(co.name in ('Curly','Pip') for co in ob.users_collection):
            ob.hide_render=True
            ob.hide_viewport=True
    c=ctx['curly']
    prop=ctx['tripod']
    prop.parent=c.torso
    prop.hide_render=prop.hide_viewport=False
    z=D.objects['Cam_Body'].location.z
    for ob in prop.children:
        if ob.name.startswith('Cam_'):
            ob.location.z -= z
            ob.hide_render=ob.hide_viewport=False
    for o in c.upper_r,c.fore_r,c.paw_r,c.shoulder_l,c.elbow_l,c.paw_l:
        o.parent=None
        o.rotation_mode='XYZ'
    for s in 'LR':
        D.objects['Curly_Leg_'+s].parent=None
    b.context.view_layer.update()
    ctx['extra_curves']=groom(cfg['groom'],cfg['seed'])
    ctx['moving']=[ob for ob in D.objects if not ob.hide_render and ob.type!='CURVES']
    tail=D.objects['Curly_Tail_Main']
    ctx['tail_points']=np.array([tuple(v.co) for v in tail.data.vertices])
    ctx['curly'].tail_pivot.rotation_mode='QUATERNION'


def segment(o, start, end, length, reverse=False):
    delta=end-start
    o.location=start
    o.rotation_euler=delta.to_track_quat('-Z' if reverse else 'Z','Y').to_euler()
    o.scale=(1.08,1.08,delta.length/length)


def blink(t,*centers):
    return max(pulse(t,c,.056) for c in centers)


def perform(ctx,cfg,t):
    D=b.data
    c,p=ctx['curly'],ctx['pip']
    g=walk(t,cfg)
    evt=cfg['events']
    brake,hit,peek,click=(evt[k] for k in ('stop','splash','peek','click'))
    alert=ease(t,brake-.57,brake-.1)
    down=ease(t,brake-.22,brake+.47)
    surprise=ease(t,hit+.04,hit+.24)*(1-ease(t,hit+.38,hit+.82))
    aim=ease(t,peek-.34,click-.24)
    w=g['weight']
    nod=ring(t,brake+.08,2.2,4.4)
    c.root.location=(g['x'],w*.014,.002)
    yaw=1.29-.68*ease(t,brake-.42,brake+.32)+.61*aim
    c.root.rotation_euler.z=yaw+.052*g['roll']
    lids=blink(t,.79,2.27,brake+.05,hit+.28,click+.06)
    c.pose(body_lean=(.14*g['run']-.14*g['brake']+.16*nod+.12*down-.18*surprise,
                      -.062*w+.05*down, .045*g['roll']),
           body_bob=g['bob'], body_squash=g['squash'],
           head_rot=(-.08+.13*alert+.23*down-.24*surprise-.07*nod,
                     -.12*down+.044*w,-.36-.04*g['run']-.58*surprise+.43*aim),
           squint_l=lids+.18*aim, squint_r=lids, lower_lid_l=.085,lower_lid_r=.085,
           brow_l_h=.006*alert+.017*surprise, brow_r_h=-.003*down+.016*surprise,
           brow_l_tilt=.17*down, brow_r_tilt=.28*down, pupil_scale=1.09-.23*surprise,
           jaw_open=.07+.2*g['run']+.43*alert*(1-down)+.9*surprise+.18*aim,
           ear_pin=.08+.18*g['swing']+.68*g['brake']+.6*surprise,
           look_target=V((g['x']+1.1-.91*down,-.76,.42-.43*down+.18*aim)))
    pelvis=c.pelvis.matrix_world
    for i,s in enumerate('LR'):
        x,y,lift=g['feet'][i]
        foot=D.objects['Curly_Foot_'+s]
        world=V((x,y,.001+lift))
        foot.location=c.root.matrix_world.inverted() @ world
        foot.rotation_euler=(lift*2,0,1.47-c.root.rotation_euler.z+(.08 if i else -.08))
        hip=pelvis @ V((-.061 if i==0 else .061,0,.018))
        leg=D.objects['Curly_Leg_'+s]
        # The calf has a hemisphere at each end. Changing length also scales the
        # lower cap. Solve its lowest support point against the sole every pose.
        ankle=world+V((0,0,.05))
        for _ in range(5):
            segment(leg,ankle,hip,.122)
            row=leg.rotation_euler.to_matrix()[2]
            radius=.037*sum((v*k)**2 for v,k in zip(row,leg.scale))**.5
            ankle.z=world.z+.008+radius
        segment(leg,ankle,hip,.122)
    # Swing in the viewer's plane. Limit the low point using actual tail mesh samples.
    sweep=ease(t,hit-.61,hit)*(1-ease(t,hit,hit+.79))
    angle=.53+.084*g['trail']+.065*g['swing']-.33*pulse(t,brake+.2,.31)
    angle=mix(angle,1.556,sweep)+.19*ring(t,hit+.74,1.6,3.3)
    center=pelvis @ c.tail_pivot.location
    def orient(a):
        return Euler((-.26,-a,.38-.24*sweep+.12*g['roll'])).to_quaternion()
    def height(a):
        return center.z + (ctx['tail_points']@np.array(orient(a).to_matrix()[2])).min()
    if height(angle)<-.004:
        lo,hi=.8,angle
        for _ in range(12):
            mid=(lo+hi)*.5
            if height(mid)>-.004: lo=mid
            else: hi=mid
        angle=lo
    c.tail_pivot.rotation_quaternion=pelvis.to_quaternion().inverted() @ orient(angle)
    c.tail_pivot.scale=tuple(1./s for s in pelvis.to_scale())
    prop=ctx['tripod']
    prop.location=(0,-.182,.128+.079*aim+.012*g['trail']-.017*g['brake'])
    prop.rotation_euler=(.04-.12*nod+.34*aim,.035*g['swing'],pi-.13)
    prop.scale=(1.07,)*3
    b.context.view_layer.update()
    targets=[]
    for s,sign in (('L',-1),('R',1)):
        left=s=='L'
        start=c.torso.matrix_world @ V((.082*sign,-.009,.211))
        hand=prop.matrix_world @ V((-.094*sign,.005,.01))
        elbow=(start+hand)*.5 + c.root.matrix_world.to_quaternion() @ V((.059*sign,.011,-.039))
        upper,fore,paw=(c.shoulder_l,c.elbow_l,c.paw_l) if left else (c.upper_r,c.fore_r,c.paw_r)
        segment(upper,start,elbow,.125 if left else .163,left)
        segment(fore,elbow,hand,.125 if left else .163,left)
        paw.location=hand
        paw.rotation_euler=c.root.rotation_euler
        targets.append((paw,hand))
    # Pip hops into view. His reflection reaches the lens before his face.
    u=ease(t,peek-1.44,peek-.34)
    land=ring(t,peek-.34,3.2,7.)
    p.root.location=(1.72-1.225*u,-.072,.002+.085*sin(u*pi)-.007*land)
    p.root.rotation_euler.z=-.45+.39*u-.57*ease(t,click,click+.42)
    p.pose(body_tilt=(.06+.125*sin(u*pi),.085*land,0),body_squash=1-.15*land,
           head_rot=(.23-.33*ease(t,peek,peek+.48),.17*sin(3*t)+.045,0),
           blink=blink(t,peek+.13,click+.04),bill_open=.2+.56*ease(t,peek,peek+.5),
           wing_flap=.12+.55*sin(pi*u)+.32*pulse(t,click-.1,.25),
           curl_whip_x=.59*land+.085*sin(t*5), look_target=V((-.08,-1,.32)))
    b.context.view_layer.update()
    gaps=[(ob.matrix_world.translation-target).length for ob,target in targets]
    soles=[tuple(D.objects['Curly_Foot_'+s].matrix_world.translation) for s in "LR"]
    m=c.tail_pivot.matrix_world
    pts=ctx['tail_points']@np.array(m.to_3x3()).T+np.array(m.translation)
    return dict(x=g['x'],feet=g['feet'],tail=pts[pts[:,2].argmin()].tolist(),grip=max(gaps), soles=soles)
