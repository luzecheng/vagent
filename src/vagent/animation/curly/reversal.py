"""The comb changes hands. Tail inertia, the guest's imitation and the change of heart."""
from film_stage import *
from water_scene import left_paw
from cast import _aim_eyeball
from mathutils import Quaternion


def details(ctx):
    p,c=ctx['pip'],ctx['curly']
    ctx['arches']=[]
    for sign in (-1.,1.):
        # Brow and smile lines are actual sculpted arcs, local to the moving faces.
        line=make_tube_along_points('Pip_Worry',c.m_brow,
            [(.029*x,-.008*(1-x*x),.006*(1-x*x)) for x in (-1.,-.6,0,.6,1.)],
            [(r,r) for r in (.001,.003,.004,.003,.001)],parent=p.head_pivot,segs=12)
        line.location=(.044*sign,-.086,.117)
        line.rotation_euler.y=sign*.39
        ctx['arches'].append(line)
    cheeks=[]
    for sign in (-1,1):
        line=make_tube_along_points('Curly_Smile',c.m_mouth_in,
            [(sign*x,y,z) for x,y,z in ((.012,-.151,.035),(.025,-.146,.033),(.038,-.133,.035),(.049,-.13,.039),(.058,-.132,.048))],
            [(r,r) for r in (.002,.003,.003,.0028,.0006)],parent=c.head_pivot,segs=14)
        cheeks.append(line)
    ctx['smiles']=cheeks
    ctx['extras'].extend(ctx['arches']+cheeks)


def wing(ctx,target,amount=1.,side='L'):
    """Place the end of a flexible wing on a prop or on Pip's crown."""
    p=ctx['pip']
    ob=p.wings[side]
    b.context.view_layer.update()
    original=ob.rotation_euler.to_quaternion()
    ray=V((-.022 if side=='L' else .022,.010,-.078))
    local=p.body_pivot.matrix_world.inverted()@V(target)-ob.location
    q=ray.rotation_difference(local)
    ob.rotation_euler=original.slerp(q,amount).to_euler()
    stretch=lerp(1.,local.length/ray.length,amount)
    ob.scale=(1,1,stretch)
    b.context.view_layer.update()
    return world(ob,ray)


def aim_pip(p,target):
    for eye in p.eyes.values():_aim_eyeball(eye,V(target),.54,.58)


def comb_at(ctx,handle,angles):
    ob=ctx['comb']
    scale(ob)
    ob.rotation_euler=angles
    ob.location=V(handle)+Euler(angles).to_matrix()@V((.060,0,.004))


def reversal(ctx,t):
    c,p=ctx['curly'],ctx['pip']
    wipe=gate(t,26.03,26.62,27.10,27.68)
    put=ease(t,26.20,27.12)
    turn=gate(t,27.19,28.69,36.30,37.17)
    pivot=gate(t,27.19,28.69,37.09,37.76)
    discover=gate(t,27.5,28.48,38.,39.4)
    mimic=gate(t,31.00,31.89,33.41,33.94)
    reach=gate(t,32.82,33.38,37.16,37.60)
    take=ease(t,33.38,34.69)
    wind=ease(t,34.7,37.11)
    startle=gate(t,36.17,36.74,38.13,39.81)
    launch=t-37.13
    sweep=gate(t,37.11,37.37,37.45,37.97)
    spring=spring_impulse(t-37.94,2.48,.235)
    contact=t-37.38
    flatten=ease(t,37.303,37.43)
    win=ease(t,39.47,40.72)
    flick=gate(t,38.94,39.23,39.26,39.55)
    flutter=gate(t,37.14,37.42,37.77,38.15)
    c.root.rotation_euler.z=.28-1.39*pivot
    c.root.location.x=-.155-.030*pivot
    home=V((-.055,-.18,.264))
    setdown=V((.084,-.097,.228))
    palm=home.lerp(setdown,put)
    palm.z+=.044*sin(pi*put)
    back=ease(t,27.14,28.82)
    palm=palm.lerp(V((-.137,-.157,.285)),back)
    palm.x-=.079*turn
    palm.z+=.132*startle+.048*spring_impulse(launch,4,.21)
    palm=palm.lerp(V((-.039,-.175,.362)),win)
    cbl=blink(t,26.57,27.47,29.35,31.03,32.79,34.09,36.10,37.48,38.82,40.28)
    scan=gate(t,36.12,36.89,37.11,37.77)
    c.pose(body_bob=.005*sin(t*3)+.027*max(0,spring_impulse(launch,4,.22))+.011*win,
           body_squash=1-.02*turn+.066*spring_impulse(launch,4,.29),
           body_lean=(.07*wipe-.06*startle,.065*put*(1-back)-.047*turn-.068*startle,.04*turn),
           head_rot=(-.13*(1-put)+.067*wipe+.04*turn-.115*startle,.17*wipe+.12*scan-.09*startle,
                     -.31*(1-put)-.20*turn+1.98*scan+.22*startle),
           squint_l=max(cbl,.73*wipe+.36*turn*(1-scan)+.32*win),
           squint_r=max(cbl,.76*wipe+.26*turn*(1-scan)+.33*win),
           lower_lid_l=.22*turn+.24*win,lower_lid_r=.32*turn+.24*win,
           brow_l_h=.027*(1-put)-.011*wipe+.035*startle+.007*win,
           brow_r_h=.032*(1-put)+.015*scan+.033*startle+.007*win,
           brow_l_tilt=.2*turn-.23*startle,brow_r_tilt=.22*turn-.21*startle,
           pupil_scale=1-.28*startle,jaw_open=.59*(1-put)+.83*startle+.15*win,
           ear_pin=.78*startle+.13*turn,
           left_elbow_rot=(-.89,-.16,.40),hand_r_world=palm,
           comb_world_euler=(pi*.5*put,-1.29*(1-put),0),
           look_target=V((-.52,-.15,.38)).lerp(V((.16,-.02,.59)),max(scan,startle,win)))
    b.context.view_layer.update()
    nose=world(D.objects['Curly_Nose'],(.12,-1.06,.26))
    if t<27.69:
        for side,sign in [('L',1),('R',-1)]:
            eye=c.eyes[side]
            eye.rotation_euler.z=lerp(.61*sign,eye.rotation_euler.z,put)
            eye.rotation_euler.x=lerp(.39,eye.rotation_euler.x,put)
        rest=world(c.paw_l)
        dst=nose+V((-.056+.11*ease(t,26.54,27.07),-.014,.01))
        left_paw(c,rest.lerp(dst,wipe),(.16,.5*wipe,.1))
        ctx['drop'].location=nose
        scale(ctx['drop'],1.24*(1-ease(t,26.52,26.93)))

    # The spiral follows through after the body turns. Its tip is pushed back,
    # winds up, rolls over Pip's crown and springs back with damped oscillation.
    yaw=gate(t,27.40,28.86,37.12,38.72)
    lean=ease(t,34.66,37.09)*(1-ease(t,37.11,37.40))
    taut=gate(t,34.7,36.98,37.09,37.36)
    angle=.245*yaw-.103*lean+.332*sweep-.154*spring+.028*sin(t*3.6)+.11*spring_impulse(t-28.25,1.8,.3)
    roll=.105*yaw+.25*sweep
    rot=Euler((roll,angle,.13*yaw-.09*lean)).to_quaternion()
    c.tail_pivot.rotation_euler=(c.pelvis.matrix_world.to_quaternion().inverted()@rot).to_euler()
    c.tail_pivot.scale=(1-.26*taut+.084*spring,1-.13*taut,1-.19*taut+.109*sweep-.07*spring)
    bounce=spring_impulse(contact,3.55,.21)
    up=gate(t,33.41,34.66,37.13,37.65)
    lift=gate(t,28.12,28.65,29.30,29.86)
    pbl=blink(t,26.6,27.84,29.95,30.85,32.86,35.21,37.33,38.72,40.27)
    p.pose(body_bob=.004*sin(t*3.12)+.012*up,body_squash=1+.026*up-.108*bounce-.04*flutter,
           body_tilt=(0,-.065*up,0),
           head_rot=(.021*sin(t*2.7)-.16*lift+.16*gate(t,32.73,33.31,33.46,33.97),
                     -.092*discover+.29*gate(t,31.79,32.36,32.97,33.6)+.095*sin(t*3.2)*(1-discover),
                     -.14*discover-.22*up),
           blink=max(pbl,.93*gate(t,37.295,37.38,37.83,38.32)),
           happy_squint=.14+.21*lift,bill_open=.17+.45*lift+.21*up+.26*flutter,
           wing_flap=.12+.56*flutter+.4*up,
           curl_amount=1+.025*sin(3*t)-.95*flatten+.12*flick,
           press_angle=1.18*flatten,curl_whip_x=.07*sin(3.5*t)-.32*bounce)
    if mimic>0:
        p.lids_u['L'].rotation_euler.x+=.96*mimic
        p.lids_l['L'].rotation_euler.x-=.95*mimic
        p.lids_u['R'].rotation_euler.x+=.32*mimic
        for ob in ctx['arches']:scale(ob,mimic)
    if t<27.12:
        grip(ctx)
    else:
        target=setdown.lerp(V((.058,-.089,.443)),take)
        target.x-=.016*sin(take*pi)+.007*wind
        target.y-=.04*sin(take*pi)
        target.z+=.024*sin(take*pi)-.009*wind
        handle=target
        tip=wing(ctx,target,reach) if reach>0 else target
        if reach>=.999:handle=tip
        fall=clamp(launch/1.02)
        if launch>=0:
            handle=V((.051,-.089,.434)).lerp(setdown,fall)
            handle.z-=.045*sin(pi*fall)
            handle.z+=.029*abs(spring_impulse(t-38.15,4,.32))
            handle.x-=.040*sin(pi*fall)
            handle.y-=.066*sin(pi*fall)
        angles=(pi*.5+pi*.5*(take-fall),
                4.13*take+.25*wind-1.22*ease(t,37.12,37.54)-3.16*ease(t,37.55,38.10),
                -.26*sin(pi*take)-.52*sin(pi*fall))
        comb_at(ctx,handle,angles)
    b.context.view_layer.update()
    crest=p.crown_world_pos()
    watch=V((.0,-.066,.716))
    look=V((-.14,-.14,.53)).lerp(watch,discover)
    look=look.lerp(crest+V((.028,-.065,.11)),gate(t,29.14,29.5,30.0,30.31))
    look=look.lerp(V((.108,-.138,.238)),gate(t,32.60,33.10,33.55,34.08))
    look=look.lerp(crest+V((.026,-.09,.10)),ease(t,37.15,38.28))
    aim_pip(p,look)
    if t<28.26:
        wide(ctx,ease(t,26,28.26),-.026)
    elif t<30.93:
        u=ease(t,28.26,30.92)
        cam(ctx,(.098,-1.47+.17*u,.718),(.074,-.018,.563),56+3*u,(.04,-.04,.6),6.5)
    elif t<33.04:
        cam(ctx,(.126,-1.04,.512),(.163,-.037,.5),64+4*ease(t,30.95,33),(.15,-.063,.45),6)
    elif t<36.23:
        u=ease(t,33,36.22)
        cam(ctx,(.127,-1.65+.12*u,.663),(.015,-.012,.432+.05*u),54+3*u,(.036,-.061,.54),6.5)
    else:
        u=gate(t,36.22,37.08,37.18,37.57)
        j=spring_impulse(launch,5.6,.27)
        cam(ctx,(.035,-1.89+.094*u+.031*j,.603),(-.027,0,.48+.012*j),51+u,(0,-.06,.526),5.1)
