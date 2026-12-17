"""End on the paid portrait. Use the identical exposure for the print."""
from kit import *
from actors import sq,cham,fly,paw
from salon import table,photo,reach,cyclorama,ticks

def coin(c,x,y,s=1):
    with tr(c,x,y,s):
        dot(c,0,2,23,'#b56824',INK,3)
        dot(c,0,-1,22,grad(0,-22,0,21,'#fff6ab','#f7bd2c','#e08d26'),INK,2)
        dot(c,0,-1,16,None,'#b46b1d',2)
        poly(c,[(12*cos(i*pi/5-pi/2)*(1 if i%2==0 else .55),12*sin(i*pi/5-pi/2)*(1 if i%2==0 else .55)) for i in range(10)],'#fffad1','#bb681d',1.2)
        el(c,-10,-16,5,2,'#fffdf8')
def portrait(c,t):
    with tr(c,0,0):
        cliprect(c,0,0,1280,720)
        paint(c,BLUE)
        land=e(t,79.44,79.86)
        bounce=sin(pi*land)
        if land>0:
            burst(c,641,355,545,bounce)
            x=lerp(t,79.44,79.83,684,935)
            cham(c,x,372+70*bounce,2.63,face=-1,look=((-1,-.67),(.66,.94)),mood='shock',angle=.23*land,camo=1-land)
            x=lerp(t,79.44,79.82,582,303)
            y=lerp(t,79.44,79.86,-310,344)
            sq(c,x,y,2.8,face=1,look=((.68,.48),(-.43,-1)),mood='shock',angle=-.29,arms=[(-78,-49),(63,101)])
            with tr(c,x,y,2.8,-.29):
                loop=[(39,16),(77,40),(114,-25),(72,-13),(50,-1),(96,30),(91,9)]
                curve(c,loop,INK,19);curve(c,loop,PAPER,13)
                dot(c,92,11,13,INK);dot(c,87,6,3,'#ffedc9')
        v=e(t,77.0,77.93)
        ss=1.23+2.54*v
        xx=lerp(t,77,77.91,1291,679)-39*e(t,77.99,78.35)
        yy=lerp(t,77,77.9,146,363)-26*sin(pi*v)
        fly(c,xx,yy,ss,t=t,face=0,bow=t>=78.76,flap=t<78.08,angle=.11*sin(pi*e(t,78.47,79.28)))
        if 78.12<t<79.4:
            with tr(c,xx,yy,ss):
                for d in (-1,1):
                    a=e(t,78.15,78.43)*(1-e(t,78.43,78.9))
                    b=e(t,78.58,78.8)*(1-e(t,79.16,79.4))
                    p=(d*(23-16*a-14*b),14-a*47+3*b)
                    curve(c,[(d*13,15),(d*38,18),(p[0]+d*14,p[1]-4),p],INK,2.3)
                    dot(c,*p,4,'#385264',INK,1.3)
        if 79.19<t<79.43:ticks(c,661,422,t,1,57)
def print_image(c):
    with tr(c,-386,-218,772/1280):portrait(c,79.91)
def counter(c):
    box(c,-10,577,1300,164,0,grad(0,562,0,756,'#e9ab60','#cd8157','#9d5440'),INK,6)
    box(c,-1,639,1284,83,0,grad(0,641,0,720,'#803b39','#c07444'),INK,6)
    box(c,-2,652,1284,13,4,'#f6c07f',INK,3)
    for k in range(10):dot(c,66+128*k,693,5,'#fdc961',INK,2)
def register(c):
    box(c,-94,204,338,389,32,'#823d32',INK,9)
    box(c,-72,223,280,343,20,grad(0,226,0,600,'#c76d36','#983d31'),INK,6)
    box(c,104,262,110,64,12,'#edae56',INK,6)
    box(c,174,275,25,39,5,TEAL,INK,4)
    box(c,219,334,39,204,12,'#ffbd5a',INK,6)
    box(c,229,353,24,170,9,INK)
    for dx in [21,142]:
        box(c,dx,562,47,58,12,INK)
def lane(c,t):
    v=e(t,93.88,95.68)
    close=1-e(t,92.9,94.06)
    with tr(c,640,360,4.4-3.4*v+5.2*close):
        c.translate(-640-38*close,-456+94*v-21*close)
        sky(c,t)
        for d in [-1,1]:
            with tr(c,640,0,d,0,1):
                for i in range(8):
                    size=1.36*(.73**i)
                    x=67+346*size;y=294-78*size
                    dot(c,x,y,85*size,'#728858','#315c51',6)
                    dot(c,x-23*size,y-34*size,63*size,'#acc669')
                    line(c,[(x,y),(x-5,y+233*size)],'#764132',14*size)
                for i in range(7,-1,-1):
                    k=.85**i
                    x=133+260*k;y=344+108*k
                    with tr(c,x,y,k):
                        box(c,-122,-197,258,233,4,'#f8cb89',INK,4)
                        poly(c,[(-148,-192),(-18,-296),(145,-192)],'#c95737',INK,6)
                        box(c,-76,-121,76,122,7,'#45837e',INK,4)
                        box(c,39,-146,43,64,3,'#9decde',INK,3)
        poly(c,[(0,625),(537,317),(746,317),(1280,596),(1280,751),(0,751)],'#efbb75','#b46948',6)
        for j in range(9):
            y=330+5.6*j*j
            line(c,[(640-(y-292)*1.97,y),(640+(y-292)*1.97,y)],'#aa5c3b69',4)
        for j in range(22,-1,-1):
            p=1/(1+j*.43)
            xx=640+119*sin(j*.82)*min(j,1)
            y=242+197*p
            bob=sin(8*t+j*.35)
            step=sin(e(t,95.45,96.2)*pi)
            sz=1.86*p
            x=xx+8*p*step
            fy=y-25*p*step+4*p*bob
            shadow(c,x,fy+sz*62,64*sz,9*sz)
            fly(c,x,fy,sz,t=t+j*.1,bow=True,face=0,flap=True)
            coin(c,x+sz*21,fy+sz*19,sz*.62)
        for x in (0,1076):
            box(c,x,-20,204,816,0,'#743a31',INK,8)
            box(c,x+17,0,169,804,0,'#b06840','#e3a466',5)
            for y in [64,430]:box(c,x+48,y,113,285,6,'#985039',INK,7)
        box(c,0,650,1280,100,2,'#a35e3d',INK,8)
        box(c,0,655,1280,18,2,'#f7cb81',INK)
        dot(c,1131,388,26,'#efb33f',INK,6)
def draw(c,t):
    if t<80.25:
        portrait(c,t)
        finder(c)
        flash(c,1-abs(t-80)*5)
    elif t<85.75:
        room(c,t)
        floatup=e(t,80.52,81.56)
        v=e(t,81.42,82.51)
        p=e(t,82.65,83.34)
        h=e(t,83.7,84)
        moment=e(t,84.37,85.56)
        X=513-103*v
        Y=867-565*floatup
        hand=(mix(480,749,p)+147*h-63*moment,517+254*(1-floatup)-446*p+196*h-32*moment)
        left=(mix(244,666,v),mix(772-208*floatup,431,v))
        sq(c,X,Y,1.99,mood='angry' if t<84 else 'shock',look=(.98,.47-.85*p+.22*h),blink=max(0,1-abs(84.49-t)*17),arms=[])
        # Hands stay behind the print as it rises, except for the gripping fingers.
        if Y<462:
            line(c,[(X-55,Y+157),(left[0],left[1])],INK,48)
            line(c,[(X-55,Y+157),(left[0],left[1])],RUST,37)
            if t<82.47:
                line(c,[(X+61,Y+157),hand],INK,48)
                line(c,[(X+61,Y+157),hand],RUST,37)
                paw(c,*hand,2.16)
        counter(c)
        register(c)
        x=lerp(t,80.25,81.18,228,446)+460*v;y=434+27*v
        with tr(c,x,y,.57*max(.02,e(t,80.25,81.08)),-.13+.22*v, .58):
            box(c,-404,-268,811,523,6,'#fff8e1',INK,6)
            box(c,-376,-239,751,465,2,'#f6efd6','#edca9c',4)
        if t>=80.58:
            f1=e(t,80.58,80.98)
            f2=e(t,80.72,81.10)
            x1,y1=left
            ax=X-55;ay=Y+159
            yy=mix(621,554,f1)+min(y1-561,0)
            paw(c,x1,yy,2.12*f1,1.16)
            if t>=82.47:
                tx,ty=hand
                ty=mix(608,ty,f2)
                if ay<620:
                    curve(c,[(X+69,ay),(X+136,ay+26),(tx-61,ty+62),(tx,ty)],INK,48)
                    curve(c,[(X+69,ay),(X+136,ay+26),(tx-61,ty+62),(tx,ty)],RUST,36)
                paw(c,tx,ty,2.45*f2,pi+.3-2.09*moment)
        fx=lerp(t,81.1,82.65,1385,966)
        fy=lerp(t,81.11,82.65,72,286)-40*sin(pi*e(t,81.1,82.65))
        fly(c,fx,fy,1.36,bow=True,t=t,face=-1,flap=t<82.65 or t>85.19)

        if t>83.71:
            z=e(t,83.71,84)
            coin(c,mix(1007,913,z)-63*moment,mix(291,245,z)-38*moment,1.59*z)
            if t<84.26:ticks(c,928,240,t,1,60)

    elif t<88.75:
        table(c)
        v=e(t,85.75,86.03)
        photo(c,640,350,1.13,angle=.03*(1-v),content=print_image)
        reach(c,190,482,(-180,886),2.7)
        reach(c,1093,482,(1500,886),2.7)
    elif t<90.5:
        room(c,t)
        box(c,875,16,348,590,23,'#985340',INK,7)
        box(c,908,53,289,544,13,grad(0,24,0,529,'#80d8ec','#f9eebd'),INK,7)
        counter(c)
        sq(c,240,303,1.68,mood='shock',look=(1,-.02),arms=[(60,95),(159,56)])
        coin(c,510,373,1.05)
        v=u(t,88.75,90.5)
        x=650+781*v**1.47;y=353+127*sin(min(pi,5.1*v))-183*v
        photo(c,x,y,.48-.25*v,angle=.16*sin(t*16),content=print_image)
        fly(c,x,y-(.48-.25*v)*267-28,1.11-.48*v,t=t,bow=True)
    elif t<92.625:
        if t<91.57:
            room(c,t)
            h=e(t,90.5,90.98)
            sq(c,581,373+56*h,2.31,face=0,mood='scared',arms=[(-57,114-165*h),(57,114-165*h)],look=(.4,-h))
            ticks(c,750,236,t)
        else:
            sky(c,t);cloud(c,946-137*(t-91.5),252,1.27)
            box(c,52,38,1176,644,53,None,'#7d4736',191)
            box(c,53,35,1176,640,42,None,'#d58540',150)
            box(c,135,118,1010,483,31,None,'#734138',12)
            box(c,143,126,994,467,26,None,'#ebba6f',16)
    elif t<96.25:
        lane(c,t)
    else:
        wall(c,t)
        p=e(t,96.25,96.83)
        k=e(t,99.50,99.65)
        a=e(t,96.36,97.13)
        b=e(t,97.22,98.43)
        q=e(t,98.74,99.16)
        sq(c,397,343-18*q,2.26,face=1,mood='shock' if t<99.33 else 'scared',look=(.92,.15-.72*q),arms=[(mix(-69,-52,p)+83*k,mix(-34,94,p)-75*k),(mix(67,62,p),mix(-33,98,p)-83*k)])
        cham(c,914,312,2.21,face=-1,look=((-e(t,98.72,98.94),0),(-e(t,99.07,99.36),0)),arms=[(-77+15*b,134-73*a+19*b),(52-15*b,134-73*a+19*b)])
        if a>0:
            with tr(c,875,lerp(t,96.42,97.13,740,446),a,.105*sin(t*33)*(1-b)):
                pts=[(-149,0),(155,0),(20,198)]
                poly(c,pts,'#fff1d5',INK,7)
                c.move_to(*pts[0]);c.line_to(*pts[1]);c.line_to(*pts[2]);c.close_path();c.clip()
                for i in range(-6,9):
                    box(c,i*42,-9,20,250,0,'#f0324696')
                    box(c,-165,i*42,326,20,0,'#e63b4a91')
        if 98.78<t<99.43:
            ticks(c,761,217,t,-1,55)
        if t>99.61:ticks(c,545,324,t,1,78)
