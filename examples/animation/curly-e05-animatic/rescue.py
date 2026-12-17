"""Cuckoo-clock uppercut into the flight. A long, unbroken nose decision."""
from kit import *
from actors import sq,duck,cham,paw
from salon import ticks,cyclorama,camera
from netgag import fan,bag

def roof(c,y):
    with tr(c,0,y):
        poly(c,[(-100,240),(245,30),(955,30),(1390,240),(1390,540),(-100,540)],'#ffdda3',INK,6)
        poly(c,[(-75,246),(193,4),(1042,4),(1370,246)],'#a64537',INK,9)
        for i in range(5):
            h=49*i;w=51*i
            for x in range(220-w,1080+w,92):
                box(c,x,h,89,44,9,grad(x,h,x,h+49,'#b94835','#e67842','#f59155'),'#863c35',4)
        box(c,390,62,490,142,13,'#317c79',INK,7)
        box(c,409,84,452,99,9,'#442936','#89ae95',4)
        for x in [100,360,620,880,1140]: box(c,x-72,310,144,150,35,'#5c898c',INK,7)
        box(c,-10,239,1300,19,3,TEAL,INK,6)
def rider(c,x,y,s,phase):
    fan(c,x,y,s,phase,mount=False)
    aa=x-320*s*cos(phase);bb=y+s*(45-43*sin(phase))
    with tr(c,aa,bb,s,.34*sin(phase)):
        line(c,[(0,0),(-104,55),(96,55),(0,0)],INK,4)
        bag(c,0,162,rear=True)
        sq(c,0,162,.86,face=0,mood='scared',look=(.1,1),arms=[(-82,-41),(84,-17)],tail=False)
        bag(c,0,162)
def room_top(c,t,z):
    # Looking through the roof aperture at the landing site.
    paint(c,'#b85142')
    with tr(c,640,360,z):
        c.translate(-640,-360)
        for i in range(-20,26):
            for j in range(-12,15):
                x=i*126+61*(j%2);y=j*92
                if -200<x<1510 and -110<y<820: continue
                box(c,x,y,122,87,19,grad(0,y,0,y+95,'#b34436','#ed7946','#ff9a65'),'#983632',6)
        box(c,-190,-112,1660,944,16,TEAL,INK,9);box(c,-156,-84,1592,890,20,'#f2b774',INK,6)
        with tr(c,0,0):
            cliprect(c,-130,-65,1540,850)
            paint(c,'#ce8855')
            for y in range(-72,850,85):line(c,[(-208,y),(1518,y)],'#b7734b',3)
            box(c,229,-87,850,703,20,BLUE,INK,6)
            box(c,201,-14,899,42,15,'#9ed5d9',INK,5)
            el(c,640,360,277,217,'#d98046',INK,6)
            el(c,640,349,277,211,'#ffe1a3',INK,5)
            cham(c,640,327,1.57,face=0,look=((.75-1.25*e(t,60.9,61.36),-.4),(-.8+1.24*e(t,61.3,61.77),-.4)),mood='shock' if t>74 else 'smile',arms=[(-110,52),(110,52)])
            if t<63:
                duck(c,274,418,1.31,mood='scared',look=(.8,-1),arms=[(-51,82),(104,-61-43*sin(t*11))])
                if t>61.1: ticks(c,777,199,t,1,55)
            else:
                tongue(c,(640,397),(640,910),0,23)
            if t>60.8:
                for i in [-1,1]:
                    a=e(t,60.8,61.6)
                    if t<62:line(c,[(640+134*i,228),(640+163*i,208-22*a)],PAPER,9)

def draw(c,t):
    sky(c,t)
    if t<58.75:
        v=u(t,56.5,58.75)
        roof(c,465+101*v)
        rider(c,649+92*v,222-147*v,.99-.24*v,t*6)
        for x in (378,974):
            for j in range(3):
                y=(t*350+j*35)%114
                curve(c,[(x-50,199+y),(x-41,236+y),(x+19,225+y),(x+20,245+y)],'#ffffee91',4)
    elif t<60.25:
        a=e(t,58.75,60.25)
        with tr(c,650+31*sin(t*6),318+13*cos(t*7),2.2-.19*a,.08*sin(t*6)):
            bag(c,0,0,rear=True)
            sq(c,0,0,.99,face=1,look=(.5,1),mood='scared',arms=[(-87,-80+48*sin(t*13)),(102,12)],tail=False)
            bag(c,0,0)
        line(c,[(491,0),(519,91)],INK,7);line(c,[(790,0),(760,89)],INK,7)
    elif t<62:
        room_top(c,t,lerp(t,60.25,61.86,.64,1.13))
    elif t<71.5:
        d=sin(t*4)
        z=2.1-.40*e(t,67.6,68.32)-.15*e(t,69.93,71.45)
        cx=484+7*d;cy=310+7*cos(t*5)-62*e(t,69.75,71.55)

        guard=1-e(t,64.98,65.43)
        give=e(t,65.2,65.95); tug=e(t,66.38,67.21)
        stretch=e(t,69.77,71.5)
        nx=51+58*give+53*tug+93*stretch;ny=15+24*give+6*tug+62*stretch
        if t<65.2: gaze=(lerp(t,62.58,64.09,1,-.7)+1.46*e(t,64.12,64.71),.27+.73*e(t,62.6,63.54))
        else: gaze=(.86,.63)
        mood=('scared' if t<63.02 else 'shock' if t<64.62 else 'angry' if t<67.85 else 'smile' if t<70.16 else 'scared')
        a=e(t,65.74,66.45)*(1-e(t,67.25,67.61))
        L=(mix(-68,28,guard),mix(82,25,guard))
        R=(mix(mix(91,nx-9,a),60,guard),mix(mix(61,ny+9,a),18,guard))
        thumb=e(t,68.18,68.56)
        if thumb:L=(-70-21*thumb,82-105*thumb+stretch*38)
        with tr(c,cx,cy,z):
            line(c,[(-30,-241),(-121,-106)],INK,3)
            line(c,[(-30,-241),(118,-106)],INK,3)
            bag(c,0,0,rear=True)
            sq(c,0,0,face=1,mood=mood,tail=False,nose=(nx,ny),arms=[L,R],look=gaze,blink=max(0,1-abs(t-64.69)*12,1-abs(t-67.89)*10))
            # The mesh is under the chin so his eyes and hands stay readable.
            with tr(c,0,0):
                cliprect(c,-200,84,396,101);bag(c,0,0)
            curve(c,[(-118,-100),(-156,-92),(-148,86),(-99,115)],'#326662',6)
            if thumb>0:
                x,y=L
                line(c,[(x-4,y-6),(x-9+stretch*21,y-30*thumb+stretch*18)],INK,15)
                line(c,[(x-4,y-6),(x-9+stretch*21,y-30*thumb+stretch*18)],RUST,10)
                paw(c,x,y,.79)
        if 62.4<t<64.62:
            cloud(c,lerp(t,62.4,64.62,1508,-230),lerp(t,62.4,64.62,467,697),1.54)
        if 64.2<t<64.8:ticks(c,671,358,t,1,64)
        if t>=67.5:
            w=e(t,67.5,67.82)
            tongue(c,(1014,799),(mix(1014,cx+nx*z,w),mix(794,cy+ny*z,w)),20,42)
            if 67.7<t<68.03:burst(c,cx+nx*z,cy+ny*z,119,sin((t-67.7)*pi/.33))
    elif t<72.96:
        room(c,t);cyclorama(c,631,1,587,537)
        camera(c,264,330,.98)
        x=lerp(t,71.5,72.38,547,376)
        k=e(t,72.48,72.93)
        duck(c,x,404,1.36,face=1,look=(.73,-.95),arms=[(-36,39),(60,61)])
        curve(c,[(278,351),(346,718),(581,685),(x+54,453)],INK,8)
        bulb(c,x+54,458,.84)
        box(c,627,568,551,183,13,'#965037',INK,6)
        box(c,604,537,592,51,16,'#f6b76a',INK,6)
        y=281+22*k;xx=927+33*k
        cham(c,xx,y,1.65,face=-1,look=(-.26,-.95),mood='angry',arms=[(-123,159-14*k),(114,159-14*k)])
        tongue(c,(xx-84,y+71),(565+7*sin(44*t),-26),70,34)
        if k>.67:ticks(c,1012,400,t,1)
    elif t<74.25:
        # The brass hook holds ONE edge, so the hoop tips before he clears it.
        tilt=.28+2.29*e(t,72.97,73.74)
        leave=u(t,73.72,74.25)
        cx=689-160*leave; cy=237-208*leave
        fan(c,cx+294,cy-48,.92,0,cord=True,mount=False)
        with tr(c,cx,cy,1.43,tilt):
            c.translate(125,107)
            line(c,[(-127,-108),(-119,-103)],INK,9)
            bag(c,0,0,rear=True)
            ox=45+27*e(t,72.98,73.63)+105*leave
            oy=-12-81*e(t,73,73.71)-453*leave**1.4
            tx=ox+56; ty=oy-79+78*leave
            # Convert the bottom edge of frame to rotating hoop coordinates.
            wx=(873-cx)/1.43;wy=(960-cy)/1.43
            tongue(c,(tx,ty),(wx*cos(tilt)+wy*sin(tilt)-125,wy*cos(tilt)-wx*sin(tilt)-107),0,16)
            sq(c,ox,oy,.89,face=1,mood='shock',nose=((tx-ox)/.89,(ty-oy)/.89),arms=[(-70,43),(74,39)],tail=leave>.36)
            bag(c,0,0)
            if .01<leave<.54:
                for x,y in [(-68,-135),(125,-118),(-84,-216)]:
                    line(c,[(x,y),(x+24,y-50)],PAPER,6)
                burst(c,10,-115,63,1-leave*1.82)
    elif t<75.75:
        v=u(t,74.25,75.75)
        for i in range(30):
            x=i*193%1377;y=(110*i-t*1480)%968
            line(c,[(x,y),(x,y-50-i*5)],'#ffffdeb0',2+i%3)
        z=1.13+1.51*v
        with tr(c,635,366,z,pi+.2*sin(t*8)):
            sq(c,0,0,1,face=0,look=(0,-.88),mood='scared',arms=[(-91+24*sin(18*t),29),(92-19*sin(18*t),30)])
            tongue(c,(0,12),(0,-396),3,15)
    else:
        k=u(t,75.75,77)
        room_top(c,t,.24+1.91*k**2)
