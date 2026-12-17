"""The second attempt, with two atomiser strokes and a flying water bead."""
from film_stage import *
from cast import _solve_2bone_ik, _aim_eyeball


def left_paw(c,goal,rot=(0,0,0),pole=(-.28,-.095,-.12)):
    # Set both FK joints to an anatomical two-link solution in torso coordinates.
    b.context.view_layer.update()
    sh=c.shoulder_l.location.copy()
    target=c.torso.matrix_world.inverted()@V(goal)
    elbow,paw=_solve_2bone_ik(sh,target,c.l_arm_len1,c.l_arm_len2,sh+V(pole))
    a=(elbow-sh).to_track_quat('-Z','Y')
    d=(paw-elbow).to_track_quat('-Z','Y')
    c.shoulder_l.rotation_euler=a.to_euler()
    c.elbow_l.rotation_euler=(a.inverted()@d).to_euler()
    c.paw_l.rotation_euler=(d.inverted()@c.torso.matrix_world.to_quaternion().inverted()@Euler(rot).to_quaternion()).to_euler()
    b.context.view_layer.update()
    return world(c.paw_l)


def add(ctx):
    liquid=make_pbr_mat('Aqua droplet','42BFEE',rough=.12,coat=.82,coat_rough=.06,metallic=.28,emit_hex='3CB8DB',emit_strength=.25)
    sparkle=make_pbr_mat('Dew glint','EDFFFF',emit_hex='DFFFFF',emit_strength=2.42)
    brass=make_pbr_mat('Atomiser collar','E8AC43',metallic=.68,rough=.24)
    jade=make_pbr_mat('Atomiser enamel','038B97',coat=.61,rough=.27)
    ivory=make_pbr_mat('Atomiser cream','FFE3A8',rough=.34)
    bottle=make_obj('Atomiser')
    body=make_loft('Atomiser reservoir',jade,[
        (z,r,r,0,0) for z,r in ((-.071,.030),(-.066,.039),(-.056,.044),(-.027,.043),
        (-.005,.034),(.006,.020),(.021,.019))],parent=bottle,segs=36)
    make_cylinder('Atomiser base',brass,bottle,loc=(0,0,-.066),r1=.038,r2=.04,depth=.006)
    make_cylinder('Atomiser neck',brass,bottle,loc=(0,0,.019),r1=.021,r2=.021,depth=.021)
    make_cylinder('Atomiser tube',ivory,bottle,loc=(0,0,.034),r1=.013,r2=.013,depth=.018)
    pump=make_obj('Pump',None,bottle,loc=(0,0,.051))
    make_box('Atomiser trigger',ivory,pump,loc=(.009,0,0),size=(.077,.034,.027),bevel=.008)
    make_cylinder('Atomiser nozzle',brass,pump,loc=(.047,0,0),r1=.012,r2=.01,depth=.019,rot=(0,pi/2,0))
    make_sphere('Water label',ivory,bottle,loc=(0,-.041,-.037),scale=(.019,.004,.019))
    make_loft('Water emblem',liquid,[(-.048,.004,.003,0,-.046),(-.043,.009,.003,0,-.046),(-.036,.008,.003,0,-.046),(-.022,.0001,.001,0,-.046)],parent=bottle)
    ctx['bottle'],ctx['pump']=bottle,pump
    ctx['mist']=[make_sphere('Fine mist',sparkle if i%3==0 else liquid,segs=10,rings=6) for i in range(29)]
    ctx['dew']=[make_sphere('Comb droplets',liquid,segs=16,rings=10) for i in range(6)]
    drop=make_obj("Flying bead")
    make_sphere("Bead",liquid,drop,scale=(.013,.012,.014))
    make_sphere("Bead star",sparkle,drop,loc=(-.0055,-.010,.007),scale=(.0037,.002,.0033))
    make_sphere("Bead bounce",sparkle,drop,loc=(.0045,-.010,-.005),scale=(.0015,.002,.0016))
    ctx['drop']=drop
    ctx['extras'].extend([bottle,drop,*ctx['mist'],*ctx['dew']])


def spray(ctx,t):
    c=ctx['curly']
    up=gate(t,16.19,17.15,18.09,18.77)
    pump=sum(gate(t,k-.10,k,k+.055,k+.19) for k in (17.28,17.91))
    pos=left_paw(c,(-.242+.044*up,-.114-.081*up,.195+.17*up-.007*pump),rot=(.21,.3,.05))
    bottle=ctx['bottle']
    bottle.location=pos + V((.014,.019,-.019))
    scale(bottle,1.07*gate(t,16.3,16.68,18.14,18.60))
    bottle.rotation_euler.y=.13-.27*up+.068*pump
    ctx['pump'].location.z=.051-.010*pump
    b.context.view_layer.update()
    src=world(ctx['pump'],(.058,0,0))
    target=world(ctx['comb'],(.064,0,-.02))
    for i,drop in enumerate(ctx['mist']):
        u=(t-(17.28 if t<17.82 else 17.91)-(i%8)*.019)/.22
        if 0<u<1:
            drop.location=src.lerp(target,u)+V((.012*sin(i*4),.024*sin(i*6.6),.07*cos(i*9.7)-.04*u))*u
            r=(.00145+.00155*(i%4)/3)*sin(pi*u)**.56
            drop.scale=(r*1.67,r,r)


def wet(ctx,t):
    c,p=ctx['curly'],ctx['pip']
    k=ease(t,18.62,20.48)
    release=ease(t,20.48,21.08)
    pre=gate(t,22.4,23.42,23.52,23.83)
    pop=t-23.52
    bonk=t-23.83
    snap=spring_response(pop,3.82,.217)
    shock=min(1.,spring_response(bonk,4.33,.25))
    wobble=spring_impulse(bonk,4.3,.22)
    curl=1-.95*k+.95*snap+.025*sin(t*3.04)*(1-k)
    grip_up=ease(t,16.21,17.12)
    approach=ease(t,18.07,18.65)
    mist=gate(t,17.2,17.41,18.42,18.95)
    p.pose(body_bob=.003*sin(3*t),body_squash=1-.068*sin(k*pi)+.035*spring_impulse(pop),
           head_rot=(.026*cos(t*3),-.155*(1-grip_up)+.055*sin(4*t)*(1-approach),.07*cos(3*t)),
           bill_open=.11+.45*gate(t,23.51,23.77,24.36,24.79),
           happy_squint=.12+.3*mist,wing_flap=.15+.17*sin(6*t)*mist+.32*shock,
           blink=blink(t,16.65,17.69,18.12,20.54,22.32,23.68,25.14),
           curl_amount=curl,press_angle=1.18*(1-curl),
           curl_whip_x=.38*spring_impulse(pop),snap_burst=clamp(pop/.31))
    crown=p.crown_world_pos()
    contact=crown+V((-.12+.052*k,-.037+.012*k,.037+.137*(1-k)**2+.10*k*(1-k)+.005*k*k))
    paw=V((-.063,-.198,.33)).lerp(V((-.006,-.203,.31)),grip_up)
    paw=paw.lerp(contact,approach)
    paw.y-=.063*sin(pi*approach)
    paw.z+=.079*sin(pi*approach)
    paw=paw.lerp(V((-.055,-.18,.264)),release)
    paw.z+=.083*sin(pi*release)
    paw.y-=.066*sin(pi*release)
    angle=lerp(-1.16,-1.41,grip_up)*(1-approach)+.048*k-1.335*release
    bl=blink(t,16.45,18.02,20.73,21.86,23.83,25.4)
    intense=gate(t,18.0,18.8,20.47,20.95)
    proud=gate(t,21.09,21.78,23.46,23.72)
    c.pose(body_lean=(.04+.078*pre-.129*shock,.035+.072*intense+.15*pre-.081*shock,0),
           body_squash=1+.032*wobble,body_bob=.004*sin(t*2.34)-.018*pre+.017*wobble,
           head_rot=(.11*(1-approach)-.096*intense-.13*shock-.10*wobble,.15*intense+.185*pre-.051*shock,
                     .05+.23*intense+.28*pre-.32*shock),
           squint_l=max(bl,.43*(1-shock)+.28*intense+.18*proud),
           squint_r=max(bl,.16*(1-shock)+.37*proud),
           lower_lid_l=.25*(1-shock),lower_lid_r=.21*(1-shock),
           brow_l_h=-.01*intense+.027*shock+.027*wobble,brow_r_h=.007+.033*shock+.013*wobble,
           brow_l_tilt=.21*(1-shock)-.25*shock,brow_r_tilt=.18-.45*shock,
           jaw_open=.04+.64*shock+.12*pre,pupil_scale=1-.26*shock,
           tongue_out=.55*intense,ear_pin=.44*shock,tail_sway=.084*sin(t*3)-.13*wobble,
           left_elbow_rot=(-.9,-.19,.37),hand_r_world=paw,comb_world_euler=(.02,angle,.06-.09*k),
           working_reach=gate(t,18.29,18.84,20.55,21.),look_target=V((.055,-.25,.429)).lerp(crown+V((0,0,.03)),approach))
    grip(ctx)
    b.context.view_layer.update()
    if t<18.64:
        spray(ctx,t)
    for idx,bead in enumerate(ctx['dew']):
        u=gate(t,17.44+.04*idx,17.63+.04*idx,19.21+.14*idx,19.64+.14*idx)
        if u:
            bead.location=world(ctx['comb'],(.011+idx*.0192,-.0035,-.031-.005*sin(t*4+idx)))
            bead.scale=(.004*u,.004*u,.006*u)
    nose=world(D.objects['Curly_Nose'],(.12,-1.06,.26))
    cross=ease(t,23.91,24.47)
    for side,sign in [('L',1),('R',-1)]:
        eye=c.eyes[side]
        eye.rotation_euler.z=lerp(eye.rotation_euler.z,.61*sign,cross)
        eye.rotation_euler.x=lerp(eye.rotation_euler.x,.39,cross)
        _aim_eyeball(p.eyes[side],world(ctx['comb'],(.053,0,-.018)).lerp(crown+V((0,0,.05)),release).lerp(nose,ease(t,23.45,24.05)),.56,.56)
    bead=ctx['drop']
    flight=clamp(pop/.31)
    start=crown+V((.033,-.015,.021))
    # Parabolic arc terminating on the animated nose.
    bead.location=start.lerp(nose,flight)+V((0,-.07,.174))*(4*flight*(1-flight))
    sz=1.24*ease(t,19.97,20.69)
    bead.scale=(sz*(1+.29*wobble),sz,sz*(1-.28*wobble))
    if t<18.33:
        u=ease(t,16,18.35)
        cam(ctx,(-.069,-1.43+.065*u,.505),(-.080,-.155,.422+.012*u),65+4*u,(-.09,-.173,.42),6)
    elif t<21.13:
        u=ease(t,18.45,21.10)
        cam(ctx,(.232,-1.19,.635),(.172,-.024,.53-.053*u),76+6*u,(.165,-.04,.544),6)
    elif t<23.8:
        u=ease(t,21.12,23.36)
        cam(ctx,(.102,-1.69+.134*u,.625),(.037+.047*u,-.035,.493+.039*u),52+4.1*u,(.062,-.084,.571),5.8)
    else:
        u=ease(t,23.8,25.96)
        cam(ctx,(-.08,-1.245+.095*u,.555),(-.135,-.058,.548),69+8*u,(-.12,-.105,.559),6)
