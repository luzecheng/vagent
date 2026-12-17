"""Curly's Photo Studio, S01E01. All shot times are on the 60 s master clock."""
from math import pi, sin, cos
from pathlib import Path
import bpy as b
from mathutils import Vector as V, Euler
from ep01_slice import setup_scene, evaluate_slice, set_camera, blink_pulse
from cast import _aim_eyeball, _solve_2bone_ik
from kit import (S, D, TAU, make_obj, make_pbr_mat, make_box, make_sphere, make_cylinder,
                 make_loft, make_tube_along_points, clamp, smootherstep, lerp, spring_response, spring_impulse)
from studio import update_dust_motes


def ease(t,a,z):
    return smootherstep(a,z,t)


def gate(t,a,b,c,d):
    return ease(t,a,b)*(1-ease(t,c,d))


def blink(t,*beats):
    return max((blink_pulse(t,k,.114) for k in beats),default=0.)


def scale(ob,x=1.):
    ob.scale=(x,x,x)


def cam(ctx,eye,target,lens,focus=None,stop=4.5):
    o=ctx['cam']
    set_camera(o,V(eye),V(target),lens,V(focus) if focus is not None else None)
    o.data.dof.aperture_fstop=stop


def wide(ctx,u=0,x=-.017,z=.478):
    cam(ctx,(.032-.04*u,-1.84+.126*u,.612),(x,0,z+.019*u),51+u,(0,-.065,.51))


def grip(ctx,amount=1.):
    comb=ctx['studio']['comb'].root
    b.context.view_layer.update()
    m=ctx['curly'].comb_socket.matrix_world
    comb.location=m.translation
    comb.rotation_euler=m.to_euler('XYZ')
    scale(comb,amount)


def world(ob,pt=(0,0,0)):
    return ob.matrix_world@V(pt)


def props(ctx):
    # Framing marks in the vintage viewfinder.
    lens=make_obj("Viewfinder",None,ctx['cam'],loc=(0,0,-.7))
    ivory=make_pbr_mat("Finder_Ivory","F7E3AB",emit_hex="FFEAC0",emit_strength=3.)
    for i in [-1,1]:
        for j in [-1,1]:
            make_box("FinderRail",ivory,lens,(i*.070,j*.118,0),(.024,.0017,.0005))
            make_box("FinderRail",ivory,lens,(i*.081,j*.107,0),(.0017,.024,.0005))
    ctx['finder']=lens
    ctx['comb']=ctx['studio']['comb'].root
    ctx['comb'].parent=None
    ctx['tie']=ctx['curly'].bowtie
    ctx['button']=D.objects['Cam_Shutter']
    ctx['tripod']=ctx['studio']['camera_prop']
    ctx['thumb']=D.objects["Curly_Thumb_R"]
    ctx['crown']=ctx['pip'].curl_root
    ctx['extras']=[]
    from water_scene import add
    add(ctx)
    from reversal import details
    details(ctx)
    return ctx


def setup():
    return props(setup_scene())


def reset(ctx,t):
    c,p=ctx['curly'],ctx['pip']
    c.paw_l.rotation_euler=(0,0,0)
    update_dust_motes(ctx['studio']['motes'],t)
    ctx['tie'].rotation_euler=(0,0,0)
    ctx['button'].location.z=.426
    ctx['thumb'].scale=(.009,.013,.008)
    ctx['thumb'].location=(-.018,-.019,-.013)
    ctx['thumb'].rotation_euler=(0,0,0)
    tripod=ctx['tripod']
    tripod.location=(-.249,-.50,0)
    tripod.rotation_euler.z=-.73
    scale(tripod,.76)
    c.root.location=(-.155,.03,0)
    c.root.rotation_euler.z=.28
    if t<41 and D.objects['Pip_Wing_R'].data.shape_keys:
        D.objects['Pip_Wing_R'].data.shape_keys.key_blocks['Touch crown'].value=0.
        for ob in D.objects['Pip_Wing_R'].children:scale(ob)
    p.root.location=(.165,0,.215)
    p.root.rotation_euler.z=-.24
    scale(ctx['finder'],0)
    scale(ctx['comb'],0)
    for ob in ctx['extras']: scale(ob,0)
    for wing in p.wings.values():scale(wing)
    for o in c.eyes.values():o.rotation_euler=(0,0,0)
    for o in p.eyes.values():o.rotation_euler=(0,0,0)
    S.view_settings.exposure=-1.34


def opening(ctx,t):
    c,p=ctx['curly'],ctx['pip']
    spring=spring_impulse(t-1.23,2.7,.22)+.7*spring_impulse(t-2.09,3.3,.23)
    p.pose(body_bob=.003*sin(t*3.1),body_squash=1+.021*sin(3*t),
           head_rot=(-.068+.056*sin(3.15*t),-.12*sin(2.1*t)-.14*spring,.10*sin(2.3*t)),
           blink=blink(t,.78,2.25,4.96,6.28),bill_open=.15+.47*gate(t,.13,.46,1.3,1.65),
           happy_squint=.22*gate(t,0,.5,1.32,1.7),wing_flap=.23+.12*sin(3*t),
           curl_amount=1+.11*spring,curl_whip_x=.48*spring,
           look_target=V((-.235,-.65,.44)).lerp(V((-.036,-.25,.49)),ease(t,3.35,4.44)))
    focus=gate(t,3.64,4.62,6.32,7)
    pull=ease(t,5.36,6.39)
    drop=ease(t,4.76,5.45)
    nod=gate(t,3.1,3.51,3.60,4.1)
    bl=blink(t,2.75,3.87,5.15,6.61)
    x=gate(t,2.68,3.38,3.66,4.43)
    palm=V((-.083,-.25,.404+.056*ease(t,2.36,2.77)))
    palm=palm.lerp(V((-.122,-.119,.419)),x)
    palm=palm.lerp(V((-.047,-.121,.382)),ease(t,3.68,4.48))
    palm=palm.lerp(V((-.066,.008,.235)),drop)
    palm=palm.lerp(V((-.058,-.166,.352)),pull)
    palm.x+=.065*sin(pull*pi)
    palm.z+=.049*sin(pull*pi)
    angle=lerp(.9,-1.23,ease(t,5.36,6.20))-.20*spring_impulse(t-6.12,3,.25)
    c.pose(body_bob=.003*sin(t*2.8)-.008*nod,
           body_lean=(.05+.032*nod,.027+.035*focus,0),
           head_rot=(.055+.126*nod-.122*focus,.21*focus-.09*nod,.08+.27*focus),
           squint_l=max(bl,.13+.61*focus),squint_r=max(bl,.07+.23*focus),
           lower_lid_l=.37*focus,lower_lid_r=.24*focus,
           brow_l_h=.008-.018*focus,brow_r_h=.009+.006*focus,
           brow_l_tilt=-.2*focus,brow_r_tilt=-.19*focus,
           tail_sway=.07*sin(2*t),left_elbow_rot=(-.87,-.13,.35),
           jaw_open=.14*gate(t,1.2,1.65,2.6,3.15),hand_r_world=palm,
           comb_world_euler=(.025,angle,.07),look_target=V((.165,-.036,.626-.28*nod)))
    ctx['tie'].rotation_euler.y=.34*(1-ease(t,3.34,3.68))+.13*spring_impulse(t-3.53,3,.28)
    ctx['button'].location.z-=.008*gate(t,.34,.50,2.11,2.44)
    if t<2.3:
        u=ease(t,.65,2.22)
        cam(ctx,(.12,-1.02+.14*u,.56+.046*u),(.177+.017*u,-.02,.506+.060*u),70+3*u,(.164,-.049,.574),22)
        scale(ctx['finder'],.86-.07*u+.02*spring)
    elif t<4.3:
        tripod=ctx['tripod']
        tripod.location=(-.136,-.257,0)
        tripod.rotation_euler.z=-2.65
        scale(tripod,.85)
        u=ease(t,2.3,4.3)
        cam(ctx,(-.01,-1.52,.58),(-.108,-.06,.47+.033*u),74+3.5*u,(-.09,-.152,.502),6)
    else:
        u=ease(t,4.3,7.)
        wide(ctx,1-u)
    grip(ctx,ease(t,5.41,5.68))


def pose(ctx,t):
    reset(ctx,t)
    if t<7:
        opening(ctx,t)
    elif t<16:
        comb=ctx['comb']
        comb.parent=ctx['curly'].comb_socket
        comb.location=(0,0,0);comb.rotation_euler=(0,0,0);scale(comb)
        evaluate_slice(ctx,t-7.)
        grip_location=ctx['curly'].comb_socket.matrix_world.copy()
        comb.parent=None
        comb.location=grip_location.translation
        comb.rotation_euler=grip_location.to_euler()
    elif t<26:
        from water_scene import wet
        wet(ctx,t)
    elif t<41:
        from reversal import reversal
        reversal(ctx,t)
    elif t<1634/30.:
        from reunion import reunion
        reunion(ctx,t)
    else:
        raise ValueError(t)
    b.context.view_layer.update()
