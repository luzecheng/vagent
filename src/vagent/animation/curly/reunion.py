"""A pause, a different use for the comb and a portrait with two curls."""
from film_stage import *
from reversal import wing, aim_pip


def touch_crown(ctx,amount,t):
    # The folded wing opens into an arch around the side of the head.
    # Preserve the same mesh and shoulder at the two extremes.
    p=ctx['pip']
    ob=p.wings['R']
    mesh=D.objects['Pip_Wing_R']
    if not mesh.data.shape_keys:
        basis=mesh.shape_key_add(name='Rest')
        arch=mesh.shape_key_add(name='Touch crown')
        bends=[(.062,.215,-.024,1.3),(.124,.179,-.028,.58),(.130,.064,-.023,-.19),(.074,0,.004,-.72)]
        for i,v in enumerate(arch.data):
            row=i//18 if i<72 else 3*(i-72)
            x,z,y,angle=bends[row]
            co=basis.data[i].co
            offset=co.x-(.022,.018,.010,0)[row]
            v.co=(.074-x+offset*cos(angle),y+co.y-(.014,.008,.004,.004)[row],-z+offset*sin(angle))
    mesh.data.shape_keys.key_blocks['Touch crown'].value=amount
    for hairs in mesh.children:
        scale(hairs,1-ease(amount,0,.04))
    current=ob.rotation_euler
    ob.rotation_euler=(current.x*(1-amount),lerp(current.y,-pi+.054*sin(t*16),amount),current.z*(1-amount))


def reunion(ctx,t):
    c,p=ctx['curly'],ctx['pip']
    bravo=gate(t,40.89,41.21,42.72,43.93)
    check=gate(t,41.78,42.33,42.91,43.55)
    crestfallen=gate(t,42.68,43.68,46.57,48.62)
    frown=gate(t,42.55,43.19,48.66,49.97)
    concerned=gate(t,43.09,44.19,45.65,46.49)
    glance=gate(t,44.21,44.82,45.11,45.71)
    idea=gate(t,45.19,45.56,46.02,46.37)
    reach=ease(t,45.74,46.3)
    lift=ease(t,46.3,47.08)
    flip=ease(t,46.79,47.4)
    near=ease(t,47.1,47.67)
    q=ease(t,47.6,49.92)
    away=ease(t,49.9,50.64)
    work=near-away
    relief=ease(t,49.83,50.52)
    invite=gate(t,51.1,51.63,52.62,53.2)
    pull=ease(t,51.72,52.73)
    sit=ease(t,52.55,53.24)
    held=min(t,53.86)
    bounce=spring_impulse(held-52.69,2.78,.31)
    wave=gate(held,50.16,50.64,51.24,51.64)
    # Settle next to each other for a photograph, keeping both spirals clear.
    c.root.location.x+=.074*pull-.016*bounce+.028*work
    c.root.rotation_euler.z=.28-.24*pull+.14*work
    p.root.location.x-=.026*pull
    p.root.rotation_euler.z=-.24+.21*pull
    p.pose(body_bob=.004*sin(3.1*held)-.012*crestfallen+.016*wave+.012*bounce,
           body_squash=1-.08*crestfallen+.033*relief+.019*bounce,
           body_tilt=(.04*crestfallen,-.13*invite+.02*pull,0),
           head_rot=(.02*sin(held*3.8)+.203*crestfallen-.116*check-.12*invite-.03*pull,
                     -.02+.072*sin(3.12*held)*(1-near)+.226*check-.16*crestfallen-.15*invite-.10*pull,
                     -.15*check-.16*invite+.08*pull),
           blink=blink(t,41.62,42.75,43.92,45.88,47.52,49.93,51.06,52.53),
           bill_open=.165*(1-frown)+.22*check+.50*relief+.13*wave,
           happy_squint=.12*(1-frown)+.40*relief+.18*sit+.24*wave,
           wing_flap=.12*(1-crestfallen)+wave*(.57+.26*sin(held*18))+.48*pull+.22*bounce,
           press_angle=1.18*(1-q),curl_amount=.05+.95*q+.15*spring_impulse(t-49.91,2.9,.26),
           curl_whip_x=.09*sin(t*3.5)*(1-near)+.17*bounce+.21*spring_impulse(t-49.91,3.15,.22))
    for ob in ctx['arches']:scale(ob,frown)
    b.context.view_layer.update()
    crown=p.crown_world_pos()
    touch_crown(ctx,check,t)

    # Rotate the tool in the hand. Hold the toothed end, lift the vane from
    # underneath, then roll the smooth, round cap around its growing arc.
    setdown=V((.084,-.097,.228))
    rest=V((-.039,-.175,.362+.046*bravo-.112*concerned))
    rest.x+=.035*bravo
    rest.z+=.025*spring_impulse(t-41.12,3.8,.27)
    ang=(pi*.5*(1-lift)-.085*work+.44*sin(q*TAU),
         -1.56*lift-1.33*flip+.22*work-.32*sin(q*TAU)-.91*away,.09*lift+.02*q)
    r=Euler(ang).to_matrix()
    end=crown+V((.049+.035*sin(pi*q)-.017*q,-.021-.007*sin(pi*q),.005+.092*q-.016*sin(TAU*q)))
    hand=rest.lerp(setdown,reach).lerp(V((-.025,-.193,.411)),lift)
    hand.y-=.044*sin(pi*reach)
    hand.z+=.025*sin(pi*reach)
    catch=lerp(-.06,.101,flip)
    hand=hand.lerp(end+r@V((.146,0,-.002)),near)
    hand.z+=.057*sin(pi*near)
    hand=hand.lerp(V((-.078,-.178,.231)),away)
    hand.z+=.055*sin(pi*away)
    hand.x-=.105*sin(pi*away)
    hand.y-=.112*sin(pi*away)
    hand=hand.lerp(V((.02,-.124,.355)),ease(t,50.74,51.63))
    hand=hand.lerp(V((.052,-.075,.315)),pull)
    hand=hand.lerp(V((.10,.041,.365)),sit)
    watch=V((.166,-.108,.489)).lerp(V((-.09,.097,.745)),glance)
    watch=watch.lerp(setdown,reach-lift).lerp(end,near-away)
    watch=watch.lerp(V((0,-1.47,.534)),sit)
    bl=blink(t,41.75,42.97,44.22,45.84,47.22,49.86,51.32,52.68)
    pin=gate(t,45.65,46.29,46.39,47.04)
    smile=(1-ease(t,42.98,43.72))+relief
    c.pose(body_bob=.004*sin(held*3)+.011*bravo-.032*pin-.051*pull+.015*bounce,
           body_squash=1-.035*concerned+.035*idea-.059*pull,
           body_lean=(.029*concerned+.155*pin,.13*pin+.12*work+.055*pull,0),
           head_rot=(.014+.106*concerned-.29*glance+.22*pin-.132*work-.029*pull,
                     .089*bravo-.19*concerned+.15*idea+.091*work+.18*pull,
                     .12*bravo+.237*concerned-1.27*glance+.3*work-.17*pull),
           squint_l=max(bl,.10+.23*smile+.26*work-.081*idea),
           squint_r=max(bl,.11+.22*smile+.097*work-.09*idea),
           lower_lid_l=.28*smile,lower_lid_r=.28*smile,
           brow_l_h=.008*smile+.008*concerned+.022*idea-.007*work,
           brow_r_h=.007*smile+.014*concerned+.017*idea+.009*work,
           brow_l_tilt=.38*concerned-.17*work,brow_r_tilt=.38*concerned+.19*work,
           jaw_open=.15*smile+.09*bravo+.145*idea+.33*relief,
           ear_pin=.35*concerned,pupil_scale=1+.09*smile,tail_sway=.065*sin(held*3.2)-.19*glance-.21*pull,
           left_elbow_rot=(-.89,-.16,.40),hand_r_world=hand,comb_world_euler=(0,-1.57*bravo,.17*bravo),
           look_target=watch,working_reach=gate(t,47.18,47.62,49.96,50.56))
    for ob in ctx['smiles']:scale(ob,smile)
    th=ctx['thumb']
    th.scale=(.009+.019*bravo,.013+.003*bravo,.008+.0075*bravo)
    th.location=(-.018+.052*bravo,-.019+.012*bravo,-.013-.011*bravo)
    th.rotation_euler.y=.35*bravo
    b.context.view_layer.update()
    comb=ctx['comb']
    scale(comb,1-ease(t,50.46,50.74))
    comb.rotation_euler=ang
    held_at=world(c.paw_r) if t>=46.30 else setdown
    comb.location=held_at-r@V((catch,0,-.004))
    if invite:
        wing(ctx,world(c.paw_r),invite)
    look=V((.182,-.085,.681)).lerp(V((.135,-.286,.248)),crestfallen)
    look=look.lerp(end,work).lerp(V((-.107,-.099,.505)),relief)
    look=look.lerp(V((.01,-1.60,.52)),sit)
    aim_pip(p,look)
    if t<41.84:
        cam(ctx,(.008,-1.59,.56),(-.026,-.056,.464),55,(0,-.118,.49),6)
    elif t<44.12:
        u=ease(t,41.84,44.12)
        cam(ctx,(.188,-1.02+.079*u,.52),(.163,-.046,.451-.034*u),68+3*u,(.165,-.079,.462),6.8)
    elif t<45.78:
        cam(ctx,(-.116,-1.577,.62),(-.149,-.024,.583),65+3*idea,(-.123,-.068,.542),7.8)
    elif t<47.42:
        u=ease(t,45.79,47.4)
        cam(ctx,(.052,-1.574,.592),(.01,-.046,.39+.077*u),56+2*u,(.037,-.094,.445),5.6)
    elif t<50.47:
        u=ease(t,47.49,50.16)
        cam(ctx,(.202,-1.109,.636),(.151,-.022,.493+.051*u),73+4*u,(.173,-.041,.55),7.)
    else:
        u=ease(held,51.89,53.34)
        cam(ctx,(.04,-1.83+.201*u,.594),(-.022+.024*u,-.01,.468+.013*u),52+1.5*u,(0,-.090,.458),8.)
        scale(ctx['tripod'],.76*(1-u))
        S.view_settings.exposure=-1.34+9.35*gate(t,53.84,53.89,53.933,54.18)
