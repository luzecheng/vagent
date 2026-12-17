"""Acting and prop blocking. All distances in metres, Z up, facing -Y."""
import bpy as b
import numpy as np
from math import pi,cos,sin
from mathutils import Vector as V,Euler
from v2 import visitors
from kit import make_sphere as ball,make_obj,make_loft,make_stylized_coat_mat as felt, make_cylinder
from cinema_v3.movement import mix,ease as E,pulse as P,ring
from cinema_v3.players import blink,segment

def bow(name,root,pos,size,col):
    m=felt(name+' satin',col)
    base=make_obj(name,parent=root,loc=pos,scale=(size,)*3)
    ball(name+' button',m,base,(0,-.005,0),(.014,.014,.015))
    for s in [-1,1]:
        make_loft(name+' velvet',m,[(0,.005,.005,0,0),(.008,.011,.014,0,0),(.032,.015,.025,0,0),(.042,.014,.024,0,0),(.047,.005,.016,0,0)],parent=base,loc=(s*.004,0,0),rot=(0,s*pi/2,-.19*s))
    return base

def setup(ctx):
    # Add a final resting bow to the original guest library, keeping the last
    # vertebra attached to the skull at each intermediate pose.
    rest=visitors._neck_path
    def path(bend):
        p=rest(bend)
        u=np.linspace(0.,1.,len(p))
        p[:,2]-=.077*bend**6*u**2*(3-2*u)
        return p
    visitors._neck_path=path
    try:r=visitors.setup(ctx)
    finally:visitors._neck_path=rest
    g=r['giraffe']; g.scale=(2.62,)*3
    r['ribbon']=bow('Cornflower',g,(0,-.118,.362),1.23,'62B4D5')
    r['smallbow']=bow('Cherries',r['snail_head'],(0,-.013,-.016),.265,'D33221')
    r['snail'].scale=(1.70,)*3
    # warm cream body and walnut shell
    for name,col in [('Mint','FFE5A1'),('Lime','EBAD59'),('Sea','CCA060'),('Peach','AD4726'),('Vanilla','FFD483')]:
        mat=felt('Milo '+name,col)
        for ob in r['snail'].children_recursive:
            if ob.type=='MESH' and ob.active_material and ob.active_material.name=='Visitor_'+name:
                ob.active_material=mat
    r['wave']=make_obj('Milo wave',parent=r['snail_head'],loc=(-.015,0,-.01))
    ball('Milo mitten',b.data.materials['Milo Mint'],r['wave'],(-.008,0,.002),(.011,.006,.005))
    r['legs']=[]
    for i,hoof in enumerate(r['hooves']):
        x,y,z=hoof.location
        pivot=make_obj('Step',parent=g,loc=(x,y,.265))
        for item in [hoof,b.data.objects[f'Giraffe_Leg{i}'],b.data.objects[f'Giraffe_Cuff{i}']]:
            item.parent=pivot
            item.location-=pivot.location
        r['legs'].append(pivot)
    c=ctx['curly']
    cam=ctx['tripod']
    cam.parent=None
    stand=ctx['stand']=make_obj('Tripod stand')
    for i in range(3):
        ob=b.data.objects[f'Tripod_Leg_{i}']
        ob.hide_render=ob.hide_viewport=False
        ob.parent=stand
    ctx['hub']=b.data.objects['Tripod_Hub']
    ctx['hub'].hide_render=ctx['hub'].hide_viewport=False
    ctx['hub'].parent=stand
    ctx['pillar']=make_cylinder('Rising column',b.data.materials['Cam_Brass'],stand,loc=(0,0,.245),depth=.1,r1=.012,r2=.011)
    ctx['presshome']=ctx['button'].location.z
    ctx['cloth']=ball('Silk cloth',felt('Cloth','FAD283'),cam,(0,.095,.012),(.052,.016,.05))
    for s in 'LR':
        leg=b.data.objects['Curly_Leg_'+s]
        leg.parent=b.data.objects['Curly_Foot_'+s]
        leg.location=(0,.012,.04)
        leg.rotation_euler=(.1,.08 if s=='L' else -.08,0)
    return r

def guests(ctx,t):
    r=ctx['visitors']; g=r['giraffe']
    g.location=(.83,.35+.65*(1-E(t,0,2.44)),.001)
    g.rotation_euler.z=-.32
    for i,ob in enumerate(r['legs']):
        phase=(t-[.52,1.42,1.42,.52][i])*pi/.91
        ob.rotation_euler.x=-.24*sin(phase)* (1-E(t,2.25,2.55))
        ob.location.z=.265+.041*max(0,-sin(phase))**2*(1-E(t,2.30,2.55))
    tip=.21*P(t,17.40,.52)+.14*P(t,15.55,.38)+.075*P(t,19.5,.5)
    dip=E(t,33.15,33.97)*(1-E(t,35.0,37.6))
    rest=E(t,41.93,43.96)
    bend=min(1,.055+.019*sin(t*2)+tip+.63*dip)*(1-rest)+rest*(.965+.035*E(t,47.9,49.13))
    if t<2.8:bend=.04
    eye=(.03,-.89,.085) if t>41.6 or tip>.06 or dip>.2 else (-1.0,-.4,.49+2.13*E(t,21,28))
    if t>49:eye=(.15,-2.6,.35)
    smile=.56+.39*P(t,7.8,.69)-.4*P(t,17.,1.1)+.44*E(t,43.7,45)
    glance=blink(t,5.4,7.48,8.89,11.0,14.66,15.71,17.82,22.9,27.8,31.28,33.38,39.8,43.25,44.72,48.17,49.22,52.14,55.01,57.4,59.96)
    climb=E(t,56.09,57.41)
    awake=.24+.52*E(t,39.64,40.15)+.19*sin(4*t)+.15*climb
    visitors.pose(ctx,bend,glance,eye,smile,.013,awake,t)
    r['snail'].location=(-.089+.121*E(t,39,44)+.123*climb,-.93,.001+.003*E(t,56.8,57.3))
    if t<38:r['snail'].location.z=-6
    r['snail_head'].rotation_euler.z+=-.68*(1-E(t,41.3,42.2))+.19*sin(5*t)*P(t,40.6,.49)-.42*E(t,48.72,50.14)
    r['wave'].rotation_euler.y=.12+P(t,40.64,.61)*(1.27+.56*sin(21*t))
    head=r['head']
    head.rotation_euler.z+=.11*sin(2*t)+.16*rest
    head.rotation_euler.x+=.08*P(t,8.56,.38)
    head.rotation_euler.y+=.10*sin(4*t)*P(t,8.5,.5)-.13*P(t,48.93,.46)
    r['ribbon'].rotation_euler.y=.08*sin(3*t)+.32*ring(t,8.23,2.6,3.1)
    for j,ear in enumerate(r['ears']):
        ear.rotation_euler.y+=(-1)**j*(.21*ring(t,7.72+j*.18,3,4)+.24*ring(t,44.29+j*.14,3,4))
    b.context.view_layer.update()
    return head.matrix_world.translation.copy(),r['snail_head'].matrix_world.translation.copy()

def actors(ctx,t,base,gigi,milo):
    c,p=ctx['curly'],ctx['pip'];cam=ctx['tripod']
    x,y,z,tilt=base
    fall=E(t,36,37.8)
    if t>=36:
        u=min(1.,(t-36)/1.8)
        x=mix(x,-.927,u)+.29*sin(u*pi)
        y=-.665*E(t,36,37.7)
        z=z*(1-u*u)+.14*sin(2*u*pi)+.085*abs(ring(t,37.8,2,4))
        tilt=tilt*(1-u)+.51*sin(u*2*pi)
    down=E(t,37.53,37.97)
    lay=.82*down+.51*E(t,46.24,46.84)
    stress=P(t,35.78,.29)+.86*P(t,36.47,.49)
    sway=sin((t-29)*4.3)*E(t,28.64,30.37)*(1-E(t,35.2,36.1))
    jump=sum(ring(t,v,2.7,6.4) for v in (9.7,11.35,13.,14.75,21.6,23.65,25.55,26.55,27.55,35.41,37.8))
    ah=P(t,4.12,.45)+P(t,20.48,.35)+P(t,40.45,.44)+P(t,45.72,.30)
    up=E(t,3.18,4.2)*(1-E(t,17.89,18.49))+.85*P(t,19.97,.4)+.72*E(t,21,22)*(1-E(t,24,28))
    focus=.73*P(t,19.32,.50)+.65*P(t,32.64,.51)+.56*P(t,51.72,.39)
    lookdown=P(t,35.57,.332)+.84*E(t,37.58,38.9)*(1-E(t,42,43))
    z+=.002+.075*E(t,46.25,46.88)
    c.root.location=(x,y,z)
    yaw=1.07+.14*sin(2*t)-.39*P(t,19.41,.91)-.57*P(t,35.58,.51)+.27*down
    c.root.rotation_euler=Euler((0,tilt,0)).to_matrix().__matmul__(Euler((0,0,yaw)).to_matrix()).to_euler()
    lids=max(blink(t,3.13,4.17,9.34,16.9,18.76,20.28,22.63,24.3,26.66,29.2,31.76,34.43,35.55,39.8,41.49,45.53,46.58,48.6,51.93,54.83,57.92,59.61),E(t,37.19,37.6)*(1-E(t,38.71,39.28)))
    lean=.073+.073*jump-.18*ah-.16*up+.14*stress+.07*sway+lay
    aim=gigi if t>=3.23 and t<34.51 else V((x+.22,y-.18,z+.26))
    if t>37.5:aim=milo if t<42.5 or t>56 else gigi
    if 18.375<=t<20.32:aim=V((x+.36,y-1,z+.43))
    headx=-.12-.44*up+.56*lookdown+.33*P(t,58.12,.134)-.23*P(t,57.91,.14)-lay*.96+.11*stress
    c.pose(body_lean=(lean,.06*sin(3*t)+.04*jump,.035*sin(4.34*t)),
       body_bob=.005*sin(t*4)-.023*jump+.014*ah,body_squash=1-.066*jump+.085*ah-.11*P(t,37.8,.18),
       head_rot=(headx,.12*sin(t*2.92)+.21*focus,-.55+.31*up+.25*down-.34*stress),
       squint_l=max(lids,focus),squint_r=max(lids,.28*focus),lower_lid_l=.11,lower_lid_r=.11,
       brow_l_h=.011*(ah+stress)+.005*sin(4*t),brow_r_h=.014*(ah+stress),
       brow_l_tilt=.23*focus,brow_r_tilt=.32*focus,pupil_scale=1.05-.20*(ah+stress),
       jaw_open=.07+.79*ah+.25*up+.80*stress+.12*jump+.14*down,
       ear_pin=.06+.17*sin(t*3.1)+.55*stress+.67*P(t,37.91,.36),look_target=aim)
    tail=Euler((-.21,-.47-.15*sin(3*t)-.35*jump-.19*sway-.27*down,.32-.18*sway+.15*sin(2.61*t))).to_quaternion()
    c.tail_pivot.rotation_quaternion=c.pelvis.matrix_world.to_quaternion().inverted()@tail
    c.tail_pivot.scale=tuple(1/v for v in c.pelvis.matrix_world.to_scale())
    lift=sum(E(t,sec-.39,sec)+.1*ring(t,sec,3.,6.) for sec in [9.7,11.35,13,14.75])
    h=.315+.052*lift*(1-E(t,17.78,18.78))+.031*jump+.088*P(t,32.8,.72)
    aimcam=.035+.33*up-.15*lookdown+.044*sway
    pos=c.root.matrix_world@V((0,-.221,h))
    if t>37.5:
        pos=pos.lerp(V((-.51,-.897,.257+.022*sin(t*3))),down)
        pos=pos.lerp(V((-.421,-.918,.085+.001*E(t,58.72,58.86))),E(t,46.25,46.88))
    cam.location=pos
    cam.rotation_euler=(aimcam*(1-down),.02*sin(4*t)*(1-down),yaw-pi-.22+.20*down)
    cam.scale=(1.07,)*3
    ctx['button'].location.z=ctx['presshome']-.012*max(P(t,k,.078) for k in (34.3,51.8,59.48))
    cloth=ctx['cloth']
    cloth.location=(.025*sin(13*t),.095,.015+.028*cos(13*t))
    cloth.scale=tuple(a*(1-E(t,3.08,3.57)) for a in (.046,.016,.041))
    stand=ctx['stand'];stand.location=(pos.x,pos.y,0 if t<20.96 else -8)
    ctx['pillar'].location.z=.222+.5*(pos.z-.306)
    ctx['pillar'].scale.z=max(.2,(pos.z-.285)*10)
    ctx['hub'].location.z=pos.z-.087
    b.context.view_layer.update()
    gaps=[]
    for s,sign in [('L',-1),('R',1)]:
        start=c.torso.matrix_world@V((.082*sign,-.009,.211))
        hand=cam.matrix_world@V((-.094*sign,.005,.01))
        if t<3.58 and s=='R':hand=hand.lerp(cloth.matrix_world.translation,1-E(t,3.1,3.58))
        elbow=start.lerp(hand,.5)+c.root.matrix_world.to_quaternion()@V((.048*sign,.013,-.047))
        left=s=='L'
        upper,fore,paw=(c.shoulder_l,c.elbow_l,c.paw_l) if left else (c.upper_r,c.fore_r,c.paw_r)
        segment(upper,start,elbow,.125 if left else .163,left)
        segment(fore,elbow,hand,.125 if left else .163,left)
        paw.location=hand
        paw.rotation_euler=c.root.rotation_euler
        gaps.append((paw,hand))
    rush=E(t,23.51,28.16)
    p.root.rotation_euler.z=.66-.19*E(t,28,29.9)+.44*P(t,36.2,.32)
    p.root.location=(-1.76+.175*rush-1.8*E(t,35.39,36.43),-.25,.002+.035*abs(sin(13*t))*(E(t,35.32,35.46)-E(t,36.4,36.53)))
    p.pose(body_tilt=(-.10-.04*rush+.084*jump,.12*sway,0),head_rot=(-.30*rush,.16*sin(4*t),.04),
          bill_open=.2+.56*rush+.17*sway,blink=blink(t,22.35,25.6,27.8,28.6,30.15,35.46),
          wing_flap=.21+.41*rush+.19*sin(t*7),curl_whip_x=.26*jump+.14*sin(t*5),look_target=c.head_pivot.matrix_world.translation)
    if 28.125<=t<29.75:
        # Brace the feather tips against the left cheek of the lowest case.
        p.root.location=(-1.577,-.167,.002)
        p.root.rotation_euler.z=.04
        p.body_pivot.rotation_euler.y=.048*sin(t*6.4)
        p.head_pivot.rotation_euler.z=.35+.19*sin(t*5.6)
        p.head_pivot.rotation_euler.x=-.15-.11*P(t,28.42,.21)
        b.context.view_layer.update()
        from cast import _aim_eyeball
        for eye in p.eyes.values():
            _aim_eyeball(eye,V((-1.15,-1.12,.66+.16*sin(t*5.68))),.33,.29)
        wing=p.wings['R']
        pivot=wing.parent.matrix_world
        point=b.data.objects['Tower · Spare lenses'].matrix_world@V((-.243,-.149,-.005))
        local=pivot.inverted()@point-wing.location
        tip=V((.022,.01,-.078))
        wing.rotation_euler=tip.rotation_difference(local).to_euler()
        wing.scale=(local.length/tip.length,)*3
        b.context.view_layer.update()
        ctx['brace_error']=(wing.matrix_world@tip-point).length
    else:
        p.wings['R'].scale=(1.,)*3
        ctx['brace_error']=None
    b.context.view_layer.update()
    return dict(head=c.head_pivot.matrix_world.translation.copy()+V((0,-.056,.081)),camera=pos,duck=p.head_pivot.matrix_world.translation.copy(),
        grip=max((pawn.matrix_world.translation-h).length for pawn,h in gaps))
