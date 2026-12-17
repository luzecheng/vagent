"""E05 • Three laps past the very same cuckoo clock, and the catch."""
from kit import *
from actors import sq, duck, paw
from netgag import bag, fan, bolt

HONEY='#ffc553'
WOOD='#994336'
CREAM='#ffeac2'

def pulse(t,a,b,d):
    return e(t,a,b)*(1-e(t,b,d))

def tic(c,x,y,size,t):
    with tr(c,x,y,size):
        # Deep sill, carved wood inlaid with brass and enamel
        box(c,-152,-108,344,400,34,'#762c2734')
        poly(c,[(-205,-82),(-1,-219),(198,-90),(145,0),(-145,0)],WOOD,INK,5)
        swing=.146*sin(6.28*(t-34))
        with tr(c,0,261,1,swing):
            line(c,[(0,0),(0,115)],INK,14)
            line(c,[(0,0),(0,115)],HONEY,7)
            dot(c,0,112,32,HONEY,INK,4);dot(c,0,112,20,'#ed9636',WOOD,3)
            dot(c,-5,105,7,'#fffad6')
        for i in (-1,1):
            line(c,[(106*i,256),(106*i,327)],INK,4)
            el(c,106*i,332,12,27,'#884236',INK,4)
            for yy in range(320,348,8):
                line(c,[(106*i-9,yy),(106*i+9,yy)],'#c37743',3)
        box(c,-166,-113,332,381,24,grad(-170,0,170,0,'#aa5536','#ea9051','#9c442e'),INK,6)
        for i in (-1,1):
            box(c,127*i-13,-112,26,345,12,'#b05534',WOOD,3)
            for j in range(5):
                with tr(c,127*i,-50+54*j):
                    poly(c,[(0,-16),(9,0),(0,16),(-9,0)],HONEY,WOOD,2)
        line(c,[(-196,-85),(0,-218),(196,-85)],INK,48)
        line(c,[(-196,-85),(0,-218),(196,-85)],'#3e6664',38)
        line(c,[(-196,-90),(0,-223),(196,-90)],'#228679',21)
        line(c,[(-196,-92),(0,-227),(196,-92)],'#98dec0',4)
        for n in range(6):
            a=n*pi/3
            dot(c,15*cos(a),-155+15*sin(a),11,CREAM,WOOD,2)
        dot(c,0,-155,10,HONEY,INK,3)
        box(c,-172,236,344,27,10,WOOD,INK,5)
        box(c,-180,232,360,14,6,'#ffc16b',INK,4)
        dot(c,0,166,109,TEAL,INK,7);dot(c,0,166,97,HONEY,INK,4)
        dot(c,0,166,88,CREAM,WOOD,3)
        with tr(c,0,166):
            for j in range(12):
                with tr(c,0,0,1,j*pi/6):
                    line(c,[(0,-78),(0,-60 if j%3==0 else -70)],'#624039',6)
            # One minute to noon.
            for a,L,w,col in [(-.032,42,13,TEAL),(-.124*(1-e(t,33.79,33.94)),58,6,INK)]:
                with tr(c,0,0,1,a):
                    line(c,[(0,16),(0,-L)],col,w)
            dot(c,0,0,11,RED,INK,3)
        box(c,-105,-95,210,157,40,'#411f2d',INK,5)
        op=max(pulse(t,33.92,34.045,37.6) if t<34.045 else 1-e(t,35.1,35.47),
               e(t,39.91,40.04)*(1-e(t,43.83,44.12)),.69*e(t,45.25,45.66)+.31*e(t,50.4,50.56))
        for i in (-1,1):
            with tr(c,105*i,0,i*(1-1.57*op),0,1):
                box(c,-103,-90,103,148,12,grad(0,-85,0,66,'#34a599','#20726c'),INK,5)
                box(c,-88,-76,73,117,9,None,'#87c9a1',3)
                for k in (-1,1):
                    box(c,-24,-24+45*k,25,13,4,HONEY,INK,3)
                dot(c,-83,-14,8,HONEY,INK,3)
        box(c,-119,49,238,15,5,'#ffc676',INK,4)

def coil(c,x1,y1,x2,y2):
    pts=[(mix(x1,x2,i/45),mix(y1,y2,i/45)+12*sin(i*pi/3)) for i in range(46)]
    line(c,pts,INK,9);line(c,pts,'#9fa59a',3)

def bird(c,x,y,t):
    bent=t>=40.16
    angry=t>43
    with tr(c,x,y,1,.093*sin(t*31)*pulse(t,40,40.22,40.68)):
        poly(c,[(24,-14),(98,-47),(86,-7),(108,-1),(20,20)],'#4e8a89',INK,5)
        el(c,7,8,64,46,grad(0,-44,0,64,'#46bbb2','#15656c'),INK,5)
        el(c,-9,22,40,30,CREAM)
        for n in (-1,0,1):
            with tr(c,-26,-45,1,.62+n*.54):
                el(c,0,-17,10,19,'#de6950',INK,4)
        dot(c,-28,-9,51,grad(-40,-53,-26,45,'#fff1c8','#e49961'),INK,5)
        if not bent:
            poly(c,[(-72,-15),(-133,6),(-69,11)],'#ffb324',INK,4)
        else:
            # The beak becomes a little brass horn.
            p=[(-71,0),(-170,56),(-76,75),(-113,17)]
            curve(c,p,INK,22);curve(c,p,HONEY,14)
            poly(c,[(-108,27),(-115,10),(-147,8),(-120,41)],'#ffbb31',INK,3)
            with tr(c,-133,25,1,-.69):
                el(c,0,0,11,24,HONEY,INK,4)
                el(c,-3,0,6,16,'#793927')
            if 41.14<t<41.6:
                for i in (-1,0,1):
                    line(c,[(-159,23+i*21),(-174-u(t,41.14,41.6)*12,22+i*39)],INK,4)
        dot(c,-49,-19,19,'#fffbec',INK,3)
        dot(c,-55,-18+(6 if bent and not angry else 0),10,INK)
        dot(c,-59,-23,3,'#fffbef')
        line(c,[(-66,-28 if angry else -42),(-27,-48 if angry else -40)],INK,6)
        el(c,-25,14,14,8,'#ea7754')
        with tr(c,38,2,1,.16):
            el(c,0,0,34,23,'#24546b',INK,4)
            for dx in (-17,-6,5):
                curve(c,[(dx,-10),(dx-5,0),(dx-4,4),(dx+8,12)],'#68b3b2',3)
        dot(c,0,27,5,'#ffbc53',INK,2)

def glove(c,x,y,scale,t):
    with tr(c,x,y,scale,-.2 if t<50 else .32):
        box(c,5,-40,72,78,10,'#bc2941',INK,6)
        box(c,28,-39,21,76,2,'#ffdda9',INK,3)
        el(c,-28,0,75,62,grad(-64,-63,-10,53,'#ff7664','#eb2f35','#9c1d34'),INK,6)
        curve(c,[(-83,-15),(-77,-37),(-54,-46),(-31,-44)],'#ffc1a0',7)
        el(c,-6,36,39,25,'#d32436',INK,5)
        for i in (-1,0,1):line(c,[(28,16*i-4),(47,16*i+3)],INK,3)
        if 45.32<t<47.25:
            stretch=86*pulse(t,45.94,46.49,47.2)
            q=(38+stretch,-50-stretch*.56)
            line(c,[(40,0),q],'#fff1be',7)
            curve(c,[(164,-10),(174,-76),(140,-50),q],INK,23)
            curve(c,[(164,-10),(174,-76),(140,-50),q],'#287782',18)
            with tr(c,38+stretch,-50-stretch*.56,1,.8):
                el(c,0,0,18,29,'#25969a',INK,4)
                for k in (-1,1):line(c,[(9*k,9),(9*k,25)],'#155a66',3)

def apparatus(c,t):
    tic(c,962,261,1,t)
    if 34<t<35.38 or 39.99<t<43.94:
        a=(e(t,34,34.115)*(1-e(t,35.085,35.35)) if t<37 else e(t,39.99,40.115)*(1-e(t,43.65,43.94)))
        x=962-211*a+56*pulse(t,40.1,40.23,40.56)
        coil(c,966,264,x,262)
        bird(c,x,265,t)
    if t>=45.38:
        reach=e(t,45.38,45.95)
        fire=u(t,50.5,50.667)**1.25
        x=962-170*reach+58*pulse(t,49.99,50.5,50.655)-212*fire
        y=263+62*pulse(t,50.2,50.49,50.66)-50*fire
        coil(c,961,252,x+15,y)
        glove(c,x,y,max(.02,reach)*(1+.37*fire),t)

def streaks(c,t):
    for n in range(24):
        y=(n*127)%740
        x=((237*n-891*t)%1620)-250
        line(c,[(x,y),(x+50+23*(n%7),y)],'#fff8d378',4+n%4*2)

def sling(c,x,y,s,t,back=0,mood='scared',nose=None,turn=False,rope=True,drawbag=True):
    with tr(c,x,y,s):
        if rope:
            for dx in (-112,112):
                line(c,[(-179,-760),(-47,-207),(dx,-105)],'#6a3c32',8)
                line(c,[(-179,-760),(-47,-207),(dx,-105)],'#e1a560',4)
        if drawbag: bag(c,0,0,1,0,True)
        # The body rolls into the net while the net stays vertical.
        flip=back
        hx=-53*flip
        hy=-19*flip
        if flip>.6:
            peek=e(t,49.57,49.87)
            a=-.72+.45*peek
            with tr(c,hx,hy,1,a):
                sq(c,0,0,1,face=-1,mood=mood,look=(1,-.3) if t>49.63 else (-.78,.15),
                   arms=[(-62,62),(31,84)],feet=[(-60,119),(-20,119)],tail=False)
                if t>=49.87:
                    for xeye in (-47,5):
                        dot(c,xeye+12,-10,8,'#aa1d31',INK,1)
                        dot(c,xeye+10,-13,2,'#ffe4ce')
            # Rust-colored haunch visible above the net.
            el(c,63,39,64,67,grad(28,-17,45,106,'#ffab5e','#dd6a33','#ab4326'),INK,4)
            curve(c,[(111,13),(96,15),(87,24),(88,41)],'#863726',3)
            el(c,51,-7,21,7,'#ffe59f83')
            arm=0
            if 47.25<=t<50.6:
                arm=max(pulse(t,a,a+.12,a+.28) for a in (47.84,48.52))
                px,py=76,-74+56*arm
                curve(c,[(-35,18),(-4,10),(12,-84+50*arm),(px,py)],INK,23)
                curve(c,[(-35,18),(-4,10),(12,-84+50*arm),(px,py)],'#da6b33',16)
                paw(c,px,py,1.21,.43)
                if arm>.6:
                    line(c,[(96,-27),(112,-39)],INK,3)
                    line(c,[(103,-17),(126,-18)],INK,3)
        else:
            sq(c,hx,hy,1,face=1,mood=mood,look=(.9,-.28),nose=nose,tail=False,
               arms=[(31,20),(68,18)] if turn else [(-92,42),(87,43)])
        if drawbag: bag(c,0,0,1,0,False)

def lap(c,t,n):
    wall(c,t)
    if n==1:
        apparatus(c,t)
        a=34.1
        x=-167+709*min(1,u(t,33.25,a))**.85
        y=281-20*sin(pi*u(t,33.25,a))
        rebound=u(t,a,34.67)
        x-=700*rebound**1.25
        y+=425*rebound**2
        stretch=1-e(t,34.986,35.15)
        dx,dy=(620-x)/1.27,(271-y)/1.27
        nose=(mix(51,dx,stretch),mix(15,dy,stretch)) if t>34.05 else None
        sling(c,x,y,1.27,t,mood='ouch' if t>34.055 else 'scared',nose=nose)
        burst(c,623,270,112,pulse(t,34.04,34.14,34.38))
    if n==2:
        x=-240+710*u(t,39.25,40.115)
        x+=40*pulse(t,40.08,40.18,40.35)-821*u(t,40.19,40.69)**1.37
        y=215+32*u(t,39.25,40.12)+192*u(t,40.2,40.69)
        sling(c,x,y,1.34,t,1,'smug')
        apparatus(c,t)
        burst(c,639,267,95,pulse(t,40.045,40.13,40.36))
    if n==3:
        x=101+359*u(t,49.25,50.51)
        y=216+29*u(t,49.25,50.51)
        k=pulse(t,49.82,50.28,50.51)
        if 50.28<t<50.46:k=1
        if t>=50.46:k=0
        cx,cy=x-95,y-38
        z=1+3.4*k
        with tr(c,mix(cx,640,k),mix(cy,360,k),z):
            with tr(c,-cx,-cy):
                sling(c,x,y,1.34,t,1,'smug' if t<49.66 else 'shock')
                apparatus(c,t)
        burst(c,533,248,250,pulse(t,50.55,50.69,51.03))
        flash(c,.74*pulse(t,50.55,50.64,50.8))

def cushion(c,x,y,s=1):
    with tr(c,x,y,s):
        shadow(c,0,62,249,26)
        box(c,-243,-53,486,115,53,grad(0,-55,0,64,'#7ccab6','#2a9685','#085d59'),INK,5)
        for i in (-1,1):
            poly(c,[(216*i,-24),(248*i,-56),(238*i,-16),(224*i,2)],'#70c6ad',INK,3)
            poly(c,[(220*i,21),(247*i,56),(207*i,43)],'#24826f',INK,3)
        box(c,-229,-39,458,86,38,None,'#ffdda0',3)
        for n in range(-2,3):
            x=n*86
            line(c,[(x-15,-10),(x,0),(x+12,15)],'#27736f',4)
            dot(c,x,1,8,'#154f50');dot(c,x,2,6,HONEY)

def start_fan(c,t):
    wall(c,t)
    # Fan and clock are shown together before cutting to the clock insert.
    tic(c,1138,304,.58,t)
    a=u(t,31.25,33.25)
    phase=2.31*a*a
    pull=45*(1-e(t,31.33,31.85))
    fan(c,740,160,1,phase,pull=pull)
    hook_x=740-320*cos(phase)
    hook_y=205-43*sin(phase)
    lean=-.57*e(t,31.8,33.25)
    with tr(c,hook_x,hook_y,1,lean):
        sling(c,0,108,1,t,mood='shock',rope=False)
    if t<31.65:
        tongue(c,(1060,829),(lerp(t,31.25,31.65,740,1060),lerp(t,31.25,31.65,510,829)),7)
    if t>32:
        for k in [-1,0,1]:
            a=e(t,32,32.84)
            line(c,[(hook_x-160+k*10,hook_y+145+27*k),(hook_x-160-125*a,hook_y+147+27*k)],'#fff7d5ba',8)

def screw(c,x,y,s,a):
    with tr(c,x,y,s,a):
        box(c,-6,3,12,28,4,'#d48037',INK,2)
        for i in range(3):line(c,[(-7,12+i*6),(7,8+i*6)],INK,2)
        bolt(c,0,0,11)

def duckbolt(c,t):
    wall(c,t)
    first=t<40
    hit=35.95 if first else 42.454
    d=t-hit
    k=e(t,41.67,41.96)*(1-e(t,42.1,42.3)) if not first else 0
    x=498
    y=438
    sc=2.21
    w=31+16*pulse(t,hit,hit+.1,hit+.32)
    look=1-e(d,.14,.55)
    duck(c,x,y,sc,face=1,look=(look,-1+.97*look),mood='shock',
         arms=[(mix(-75,21,k),mix(80,36,k)),(137,w)],blink=k*.6)
    if not first:screw(c,x+sc*111,y+sc*(w-17),1.41,-1.16)
    sx=x+sc*137
    sy=y+sc*(w-19)-445*(1-cl((d+.25)/.25)**2)
    screw(c,sx,sy,1.72,(1.5 if first else -1.4)+2.5*u(-d,0,.29))
    if abs(d)<.14:
        for dx in [-1,0,1]:line(c,[(sx+dx*34,sy-53+abs(dx)*13),(sx+dx*55,sy-83+abs(dx)*13)],INK,5)

def mount(c,t,count):
    wall(c,t)
    box(c,0,106,1280,262,15,grad(0,106,0,368,'#a34e37','#d58450','#ae5d2f'),INK,7)
    with tr(c,640+4*sin(t*35),255,5.2):
        fan(c,0,118,1,sin(t*3),count=count,cord=False)
        for n in [-45,45][:3-count]:
            dot(c,n,0,9,'#104343',INK,1)
        if count==1:
            p=e(t,42.94,43.49)
            with tr(c,0,-4*p,1+p*.24,pi*3*p):
                bolt(c,0,0,10)
            for dx in (-1,1):
                line(c,[(18*dx,-7),(25*dx,-12)],'#fff1ae',2)

def bring_pad(c,t):
    room(c,t)
    p=e(t,43.5,44.56)
    x=602-305*p
    shadow(c,x,620,137,21)
    box(c,928,508,435,100,26,WOOD,INK,5)
    box(c,922,452,494,73,24,'#d6905e',INK,5)
    duck(c,x,412+9*sin(t*19),1.24,face=-1,mood='scared',look=(.55,-.82),
         arms=[(71,87),(94,121)],feet=[(-56-12*sin(16*t),146),(32+12*sin(16*t),146)])
    with tr(c,x+378,495+p*40,1,-.17+p*.29):
        cushion(c,0,0,1.11)
    with tr(c,248,76,.58):
        apparatus(c,t)

def receive(c,t):
    if t<52.25:
        wall(c,t)
        d=t-51.35
        dy=25*pulse(t,51.3,51.4,51.64)
        with tr(c,640,490+dy,2.35):
            cushion(c,0,0)
        screw(c,634,316+dy-495*(1-cl((d+.31)/.31)**2),2.95,lerp(t,51.12,51.78,3.25,-1.51))
        return
    room(c,t)
    y=400+10*sin(t*26)*pulse(t,53.45,53.8,54.15)-13*e(t,54.11,54.65)
    reach=e(t,54.12,54.65)
    h=174-26*reach
    op=e(t,55.02,55.43)
    shadow(c,640,632,203,27)
    duck(c,640,y-12*op,1.5,face=0,look=(.77*op,-op),mood='shock' if op>.2 else 'scared',blink=(1-op,1-e(t,55.38,55.82)),
         arms=[(-112,(h-y+80)/1.5),(112,(h-y+80)/1.5)],
         feet=[(-67+7*sin(33*t)*(1-op),144+8*op),(61,146+8*op)])
    cushion(c,640,h,1.45)
    screw(c,639,h-88,1.03,-1.52)
    if t>=54.75:
        p=u(t,54.75,56.5)
        xx=902+44*sin(2*pi*p)-67*p
        yy=h+23-181*p
        with tr(c,xx,yy,.1+1.52*e(p,0,.25),-.73+.6*cos(p*pi*2)):
            el(c,0,0,12,34,'#fff9e9','#b57d4b',1.6)
            curve(c,[(-2,-20),(1,-8),(4,25),(-4,50)],'#c79773',2.3)
            for j in [-1,1]:line(c,[(0,10),(8*j,-2)],'#e7d0a9',2)

def draw(c,t):
    c.save()
    c.set_line_cap(cairo.LINE_CAP_ROUND);c.set_line_join(cairo.LINE_JOIN_ROUND)
    if t<33.25:
        start_fan(c,t)
    elif t<35.625:
        lap(c,t,1)
    elif t<36.61:
        duckbolt(c,t)
    elif t<37.25:
        mount(c,t,2)
    elif t<39.25:
        wall(c,t);streaks(c,t)
        p=e(t,38.14,39.07)
        with tr(c,604+123*p,312+24*sin(4*t),1.68,.1+.07*sin(t*9)+.13*sin(2*pi*p)):
            line(c,[(-66,-300),(0,-203),(110,-106)],'#a67645',6)
            line(c,[(0,-203),(-110,-106)],'#a67645',6)
            bag(c,0,0,rear=True)
            with tr(c,0,20,1,-2*pi*p):
                sling(c,0,-20,1-.32*sin(pi*p),t,p,'scared' if p<.6 else 'smug',turn=True,rope=False,drawbag=False)
            bag(c,0,0)
    elif t<40.625:
        lap(c,t,2)
    elif t<41.60:
        wall(c,t)
        with tr(c,640,342,2.48):
            with tr(c,-724,-261):
                apparatus(c,t)
    elif t<42.86:
        duckbolt(c,t)
    elif t<43.5:
        mount(c,t,1)
    elif t<44.55:
        bring_pad(c,t)
    elif t<47.25:
        wall(c,t)
        with tr(c,632,322,1.87+e(t,44.6,46.94)*.36):
            with tr(c,-834,-253):
                apparatus(c,t)
    elif t<49.25:
        wall(c,t);streaks(c,t)
        sling(c,553+63*(t-47.25),337+9*sin(8*t),1.97,t,1,'smug')
    elif t<51.0:
        lap(c,t,3)
    else:
        receive(c,t)
    c.restore()
