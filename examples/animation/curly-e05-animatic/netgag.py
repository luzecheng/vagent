"""The fan trap, 15.5–31.25. World axes are in the 1280×720 layout frame."""
from kit import *

GOLD='#ffc95e'
EDGE='#623c39'

def bolt(c,x,y,r=10):
    with tr(c,x,y,r/10):
        dot(c,0,1,11.5,'#633c37')
        dot(c,0,0,9.5,grad(-3,-9,5,8,'#fff6a7',GOLD,'#b56135'))
        line(c,[(-5,4),(5,-4)],'#a64b29',3)
        dot(c,-3,-5,1.8,'#fffeed')

def ball(c,x,y,r=29):
    with tr(c,x,y,r/29):
        dot(c,0,0,29,grad(-8,-24,16,30,'#ffb076','#ff3c32','#cb2636','#9c283b'),INK,3)
        el(c,-11,-12,6,8,'#ffedd4')
        dot(c,-2,-18,2,'#fff6ef')
        curve(c,[(21,-6),(27,7),(14,21),(3,22)],'#ff9b5e88',2)

def thread(c,x,y,b,r=29):
    line(c,[(x,y),(x,b-r+4)],EDGE,6)
    line(c,[(x-1,y),(x-1,b-r+4)],'#f5ce85',2)
    box(c,x-r*.32,b-1.3*r,r*.64,.48*r,r*.1,GOLD,EDGE,2)

def fan(c,x,y,s=1,phase=0,count=3,pull=0,cord=True,mount=True):
    """X,Y at fan hub. Hook tangent at (-320 cos(phi),45-43 sin(phi))."""
    with tr(c,x,y,s):
        if mount:
            box(c,-12,-118,24,108,7,grad(-12,0,12,0,'#864832','#fcd074','#7e3930'),INK,4)
            box(c,-76,-138,152,40,12,grad(0,-138,0,-98,'#50bcb4','#126765'),INK,4)
            box(c,-21,-98,42,15,5,'#bf8757',INK,3)
            for bx in [-45,45,0][3-count:]:
                bolt(c,bx,-118)
        if cord:
            thread(c,0,20,305+pull)
            for j in range(5):
                el(c,0,60+j*(6+pull*.12),9,4,'#e7ac54',EDGE,2)
            ball(c,0,305+pull)
        # Two broad copper paddles. Radial silhouette shortens through the turn.
        def blade(k):
            dx,dy=k*320*cos(phase),k*43*sin(phase)
            d=math.hypot(dx,dy)
            with tr(c,0,0,1,math.atan2(dy,dx)):
                pts=[(0,-10),(d*.32,-12),(d*.78,-24),(d-8,-22),(d+6,-17),(d+10,4),(d-6,14),(d*.75,18),(d*.3,10),(0,10)]
                poly(c,pts,grad(0,-23,0,20,'#ffd287','#d27a3f','#a64b34'),INK,4)
                line(c,[(d*.29,-6),(d*.72,-15),(d-6,-14)],'#ffe29a',4)
                line(c,[(d*.7,7),(d*.88,5)],'#a45132',2)
                if d>115:
                    poly(c,[(d-39,-22),(d-21,-22),(d-22,14),(d-42,15)],'#16817e',EDGE,2)
                    dot(c,d-31,-4,4,GOLD)
            if k==-1:
                pts=[(dx,1+dy),(dx+3,19+dy),(dx+4,22+dy),(dx-8,33+dy),(dx-21,53+dy),(dx+19,61+dy),(dx+17,32+dy)]
                curve(c,pts,EDGE,14);curve(c,pts,'#e79535',8)
                curve(c,[(xx-1,yy-2) for xx,yy in pts],'#ffdd82',3)
                dot(c,dx,dy+1,7,GOLD,EDGE,3)
        for k in [-1,1]: blade(k)
        el(c,0,-10,61,27,grad(0,-40,0,25,'#6cc6b5','#126d70','#0b5557'),INK,5)
        box(c,-60,-9,120,24,9,grad(-65,0,54,0,'#833f2f','#fed16d','#ac5d37'),INK,4)
        for i in range(-3,4):
            box(c,i*13-3,-2,6,10,2,INK)
        el(c,0,17,49,17,'#166c6a',INK,4)
        el(c,0,31,23,10,'#e69943',INK,3)
        dot(c,-33,-20,6,'#bcf7dc')

def _shape(c):
    c.new_path(); c.move_to(-128,-108)
    c.curve_to(-112,-46,-167,17,-109,102)
    c.curve_to(-71,172,78,170,112,98)
    c.curve_to(150,38,117,-39,128,-108)
    c.close_path()

def bag(c,x,y,s=1,angle=0,rear=False):
    """Two halves of a pale linen bag. Call rear first, draw the actor, then the mesh."""
    with tr(c,x,y,s,angle):
        _shape(c)
        if rear:
            path_end(c,grad(0,-105,0,150,'#aae0cc9d','#55a69b70','#347b76a3'),'#325a59',4)
            el(c,0,-108,129,15,'#31797688','#38776c',6)
            return
        c.save();c.clip()
        for i in range(-6,7):
            for slope in (-1,1):
                pts=[(i*48-137*slope,-122),(i*53-49*slope,-28),(i*48+62*slope,83),(i*39+119*slope,157)]
                curve(c,pts,'#482f331f',5.5)
                curve(c,pts,'#fff5d87e',3)
        c.restore()
        _shape(c);path_end(c,None,'#345757',5)
        curve(c,[(-129,-108),(-74,-87),(74,-87),(129,-108)],INK,13)
        curve(c,[(-129,-108),(-74,-87),(74,-87),(129,-108)],'#25968e',8)
        curve(c,[(-129,-111),(-74,-90),(74,-90),(129,-111)],'#aee6cb',2)
        for dx in (-124,124):dot(c,dx,-107,7,GOLD,INK,2)

import actors as A

def _v(t,*keys):
    for (a,x),(b,y) in zip(keys,keys[1:]):
        if t<b:return lerp(t,a,b,x,y)
    return keys[-1][1]

def _rod(c,p,q):
    line(c,[p,q],INK,17);line(c,[p,q],'#be7046',11)
    line(c,[(p[0],p[1]-2),(q[0],q[1]-2)],'#ffa768',3)

def _streak(c,x,y,v=1,a=0):
    if v<=0:return
    with tr(c,x,y,v,a):
        for i in (-1,0,1):
            line(c,[(-19,18*i),(-59+abs(i)*16,29*i)],'#fff7d7',5)

def _swat(c,t):
    room(c,t)
    # Three quicker, higher clears. Camera tracks the fly with a diagonal sweep.
    k=_v(t,(15.5,0),(15.88,1),(16.28,-1),(16.58,1),(16.91,.2))
    x=592+170*k
    y=386-14*abs(sin((t-15.5)*12))-184*e(t,16.60,17)
    shadow(c,x,617,160,25)
    la=(k*61-21,51-58*e(t,16.50,17))
    ra=(k*66+28,51-67*e(t,16.5,17))
    A.sq(c,x,y,1.44,face=k,mood='angry',arms=[la,ra],look=(k,-.7),feet=[(-33+19*sin(25*t),147),(26-22*sin(25*t),145)])
    a=_v(t,(15.5,-.45),(15.79,1.1),(15.9,1.18),(16.27,-1.19),(16.32,-1.14),(16.63,1.08),(16.9,.071))
    with tr(c,x+ra[0]*1.44,y+ra[1]*1.44,1.05,a):
        _rod(c,(0,26),(0,-225))
        A.paw(c,0,0,1.33)
        with tr(c,0,-259,.75,0,.50):
            bag(c,0,0,rear=True);bag(c,0,0)
        _streak(c,-114,-224,.84,-.3)
    fx=_v(t,(15.5,724),(15.8,1120),(16.22,136),(16.34,156),(16.61,1110),(16.84,746),(17,635))
    fy=_v(t,(15.5,292),(15.78,178),(16,85),(16.21,230),(16.45,133),(16.62,182),(17,-40))
    _streak(c,fx-18,fy,.8,-.15)
    A.fly(c,fx,fy,.93,t=t,face=-1 if 15.8<t<16.31 else 1,angle=.24*sin(18*t))

def _ladder(c,x):
    with tr(c,x,430):
        for side in [-1,1]:
            for dx in (-50,50):
                p,q=(dx,0),(dx+side*76,349)
                line(c,[p,q],EDGE,22);line(c,[p,q],'#b86f40' if side<0 else '#db9150',15)
                line(c,[(a-3,b) for a,b in [p,q]],'#ffd781',3)
        for j in range(1,5):
            box(c,-48-j*14,j*67,114,13,3,'#bf7a4b',EDGE,3)
        box(c,-89,-9,178,24,8,'#e9984a',EDGE,4)
        line(c,[(-82,-3),(82,-3)],'#ffda96',4)
        for dx in (-60,60): bolt(c,dx,5,6)

def _ceil(c,t):
    box(c,281,-125,861,230,21,'#c28354',EDGE,5)
    box(c,294,-105,835,193,10,'#f5c783',EDGE,4)
    box(c,307,-115,809,191,5,grad(0,-100,0,72,'#579ad1','#96e5e0'),EDGE,4)
    cloud(c,412+12*(t-17),28,.54)
    poly(c,[(318,105),(1081,105),(1240,720),(560,720)],'#fffad739')
    for i in [147,1232]:
        box(c,i-18,-112,36,224,8,'#c48358','#975635',4)
        line(c,[(i-11,-5),(i-11,93)],'#f3c287',4)
    fan(c,740,160)

def _hoop(c,x,y,s,a,h):
    # Top of a handheld net; the thin rod is foreshortened when released.
    with tr(c,x,y,s,a):
        with tr(c,-126,0,1,-1.44*h):
            _rod(c,(0,0),(-132,0))
            box(c,-154,-10,40,20,6,TEAL,INK,3)
        bag(c,0,108,rear=True)

def _catch(c,t):
    wall(c,t)
    z=_v(t,(17,1),(19.04,1.08),(20.77,.96),(21.50,1.28))
    with tr(c,629-z*595,336-z*321+50*sin(pi*u(t,20.33,21.48)),z):
        _ceil(c,t)
        kick=e(t,19.05,19.9)
        _ladder(c,185-392*kick)
        if .01<kick<.99:_streak(c,304-kick*392,431,.85,pi)
        lift=e(t,18.75,19.05);p=u(t,20.42,21.32)
        env=sin(pi*p)
        jump=sm(p)
        ang=-.50*(1-lift)+.10*sin((t-19.1)*11)*e(t,19.08,19.19)*(1-jump)
        nx=mix(453,420,lift)
        ny=lerp(t,17.15,18.5,521,304)-99*lift
        release=e(t,19.34,19.97)
        _hoop(c,nx,ny,1,ang,release)
        sx=185+24*lift+211*jump
        climb=e(t,17,18.03)
        sy=lerp(t,17,18.03,536,261)+7*sin(climb*7*pi)*(1-climb)+2*lift+50*jump-116*env
        m='angry' if t<19.10 else 'shock' if t<20.55 else 'scared'
        step=sin((t-19.70)*16)*28*e(t,19.65,19.8)*(1-jump)+29*sin(climb*4*pi)
        look=(1,-.62) if t<19.42 else (0,1) if t<20.77 else (1,0)
        if t<19.31:
            # Align the visible paw to the handle rather than cutting from net to net.
            wx,wy=nx-170*cos(ang),ny-170*sin(ang)
            arm=[(-60,77),((wx-sx)/.99,(wy-sy)/.99)]
        else:
            extend=e(t,19.31,19.62)*(1-e(t,20.4,20.57))
            # The wrist follows the oscillating rim until he lets go to flip.
            gx=nx-sx-124*cos(ang)
            gy=ny-sy-124*sin(ang)
            arm=[(-82-10*sin(17*t),27+12*cos(17*t)),(mix(75,gx+.06*gy,extend),mix(38+10*sin(17*t),gy-.06*gx,extend))]
        a=.06*lift*(1-jump)+2*pi*jump
        A.sq(c,sx,sy,1-.13*jump,face=1,mood=m,look=look,feet=[(-29,146+step),(27,148-step)],arms=arm,angle=a,tail=p<.59)
        if t<19.31:
            # Repaint the grip against the paw on top of the shoulder.
            _rod(c,(wx+42*cos(ang),wy+42*sin(ang)),(wx-70*cos(ang),wy-70*sin(ang)))
            A.paw(c,wx,wy,1.04)
        with tr(c,nx,ny,1,ang):
            bag(c,0,108)
        fx=_v(t,(17,630),(17.8,420),(18.92,420),(19.15,444),(19.67,472),(20.35,614),(21.5,561))
        fy=_v(t,(17,33),(17.8,164),(18.88,164),(19.14,262),(19.64,327),(20.2,218),(21.5,291))
        A.fly(c,fx,fy,.59,face=-1,t=t,flap=t<17.8 or t>=18.88)
        if 19.06<=t<19.38: _streak(c,442,fy-25,.68,1.33)
        if 20.45<t<21.16:
            # Short tapered swoop marks follow the spin, away from the eyes.
            for r in (108,121):
                a0=2*pi*jump+.52
                pts=[(sx+r*cos(a0-j*.1),sy+r*sin(a0-j*.1)) for j in range(9)]
                line(c,pts,'#fff9d093',4)

def _scan(c,t):
    # Travel from the red ball up the pull cord, then back down.
    wall(c,t)
    zoom=_v(t,(21.5,2.33),(23,1.43),(23.65,1.87),(24.52,1.6),(24.75,1.6))
    cx=_v(t,(21.5,482),(21.93,486),(22.93,595),(23.69,696),(24.49,585))
    cy=_v(t,(21.5,308),(22,308),(23,353),(23.64,215),(23.89,215),(24.49,361))
    gaze=_v(t,(21.5,-.19),(23,.75),(23.56,-.91),(23.98,-.91),(24.64,.78))
    with tr(c,640-zoom*cx,360-zoom*cy,zoom):
        _ceil(c,t)
        a=.135*sin((t-21.5)*8)*math.exp(-2.7*(t-21.5))
        with tr(c,420,205,1,a):
            bag(c,0,108,rear=True)
            A.sq(c,0,108,.88,look=(1,gaze),mood='angry' if t<22.85 else 'shock',tail=False)
            bag(c,0,108)
        fx=lerp(t,22.07,22.90,560,740)
        fy=291+123*e(t,22.07,22.9)-46*sin(pi*e(t,22.07,22.9))+6*sin(17*t)*(1-e(t,22,22.7))
        A.fly(c,fx,fy,.65,t=t,face=-1,flap=t<22.91)

def _target(c,t):
    wall(c,t)
    if t<25.60:
        with tr(c,450,328,2.88):
            bag(c,0,0,rear=True)
            A.sq(c,0,0,.93,face=1,look=(1,.73),mood='scared',angle=.19*sin((t-24.75)*25),tail=False,
                 arms=[(-85,7+18*sin(t*28)),(78,21+12*cos(t*28))])
            bag(c,0,0)
        thread(c,1008,-6,441,79);ball(c,1008,441,79)
        A.fly(c,1008,307,1.65,t=t,flap=False,face=-1)
        _streak(c,196,297,1.44,.08)
    else:
        box(c,612,-6,670,800,12,BLUE)
        thread(c,264,-6,315,78); ball(c,264,315,78)
        A.fly(c,264,178,1.7,t=t,face=-1,flap=False)
        snap=e(t,25.66,25.93)
        A.cham(c,897,353,3.42,face=-1,look=(-snap,1-snap*1.48),mood='smile' if snap<.5 else 'shock',blink=1-snap)
        if .97 < snap and t<26.33:
            for ax,ay in [(590,83),(690,47),(514,147)]:
                line(c,[(ax,ay),(ax+(ax-823)*.19,ay+(ay-302)*.13)],INK,9)

def _catchball(c,t):
    wall(c,t)
    box(c,810,-31,479,768,29,BLUE)
    # Medium two-shot keeps both eyelines on the same point across the reverse.
    pull=e(t,26.92,27.54); tremor=sin(58*t)*e(t,27.44,28)
    bx,by=642+tremor,310+98*pull-29*e(t,27.47,27.99)+2*tremor
    thread(c,bx,-11,by,49)
    for j in range(6):
        el(c,bx,18+j*(11+13*pull),17,6,'#f5bc56',EDGE,3)
    stool(c,1031,696,1.42)
    shadow(c,1050,697,145,12)
    A.cham(c,1031,435,1.64,face=-1,mood='shock',look=(-1,-.75),angle=.013*tremor)
    sx,sy=259+55*e(t,26.5,27.5),310+4*tremor
    z=1.83
    bag(c,sx,sy,z,rear=True)
    A.sq(c,sx,sy,z*.89,face=1,mood='scared' if t<27.47 else 'ouch' if t<28.12 else 'shock',
         look=(1,.25),tail=False,arms=[],angle=-.1)
    bag(c,sx,sy,z)
    q=e(t,26.61,26.902)
    if q>0:
        tongue(c,(956,504),(mix(956,bx+29,q),mix(504,by+24,q)),-47,35)
    ball(c,bx,by,49)
    if q>.98:
        _loop(c,bx,by,49)
    for side in [-1,1]:
        # The top paw tries to block her line of sight. Both slip under the knob.
        r=e(t,26.5,26.85)
        scoot=e(t,26.9,27.56)
        tx=mix(380,537,r)+mix(0,bx-537+side*29,scoot)
        ty=mix(456,310+side*111,r)
        ty=mix(ty,by+48+side*6,scoot)
        if side>0: tx+=15*(1-scoot)
        pts=[(sx+9+68*side,sy+132),(sx+72*side,sy+237),(tx-61,ty+90),(tx,ty)]
        curve(c,pts,INK,39);curve(c,pts,'#d76b36',29)
        A.paw(c,tx,ty,1.6,side*.58)
    if t>28.11:
        for i in [0,1]:
            with tr(c,142+i*37,225-62*i,1,.56):
                el(c,0,0,8,15,'#8bdadc','#296b82',2)
                dot(c,-3,-5,3,'#fffde2')
    A.fly(c,642+74*sin(e(t,26.62,28.6)*pi),226-112*e(t,26.58,26.94)+20*e(t,27.19,28.49),.92,t=t,face=-1,flap=t>=26.58)
    if q>0 and q<1:_streak(c,bx+110,by+20,.81,.61)

def _loop(c,x,y,r):
    with tr(c,x,y,r/49):
        p=[(-48,-2),(-55,37),(27,47),(49,5)]
        curve(c,p,'#9c385b',21);curve(c,p,PINK,15)
        curve(c,[(-43,2),(-42,11),(-36,16),(-28,20)],'#ffa5a5',4)

def _toe(c,t):
    # All attention on the last half inch. No added symbols or lettering.
    if t>=31.108:
        wall(c,t)
        with tr(c,569,392,4):
            bag(c,0,0,rear=True)
            A.sq(c,0,0,.97,face=1,mood='shock',blink=1-e(t,31.018,31.165),look=(1,-.13),tail=False)
            bag(c,0,0)
        return
    wall(c,t)
    v=e(t,29,30.72)
    drop=e(t,30.713,30.9)
    bx,by=661,441+117*drop
    thread(c,bx,-10,by,148)
    tongue(c,(1351,675),(bx+77,by+60),-67,75)
    ball(c,bx,by,148);_loop(c,bx,by,148)
    for k in [-1,1]:
        xx,yy=bx+93*k+2*sin(32*t+k*3),by+157+4*sin(47*t+k)
        xx+=k*151*drop; yy+=81*drop
        line(c,[(xx-180,822),(xx,yy)],INK,100)
        line(c,[(xx-180,822),(xx,yy)],'#d76b36',79)
        A.paw(c,xx,yy,4.7,k*.26)
    fx=874-71*v+173*drop; fy=109+64*v+sin(t*8)*3-61*drop
    endx=bx+134-62*v+178*drop;endy=mix(mix(fy+90,by-126,v),fy+71,drop)
    leg=[(fx-18,fy+39),(fx-34,fy+98),(endx+36,endy-49),(endx,endy-3)]
    curve(c,leg,'#3b2733',8)
    el(c,endx-5,endy-4,10,5,INK)
    A.fly(c,fx,fy,2.27,t=t,face=-1)
    if drop>0:
        for k in [-1,1]:
            _streak(c,bx+k*191,by-57,1.16,pi if k>0 else 0)

def draw(c,t):
    c.save()
    try:
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        if t<17:_swat(c,t)
        elif t<21.5:_catch(c,t)
        elif t<24.75:_scan(c,t)
        elif t<26.5:_target(c,t)
        elif t<29:_catchball(c,t)
        else:_toe(c,t)
    finally:
        c.restore()
