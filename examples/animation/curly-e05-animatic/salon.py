"""E05. Keep the blue cyclorama, red bellows and centered fly as recurring landmarks."""
from kit import *
from actors import sq,duck,cham,fly,paw
def cyclorama(c,x=15,y=0,w=1250,h=615):
    for a in [x-7,x+w+7]:
        box(c,a-7,-20,16,h+60,4,INK)
        dot(c,a,h+39,14,'#cd8951',INK,3)
    box(c,x,y,w,h-y,5,BLUE)
    box(c,x,y-12,w,26,9,'#bce3df','#405565',4)
    box(c,x,h-9,w,14,5,'#53889a')
def camera(c,x,y,s=1):
    with tr(c,x,y,s):
        for k in (-1,0,1):
            line(c,[(k*13,54),(k*95,292)],INK,23)
            line(c,[(k*13,55),(k*93,286)],'#ca8349',12)
            dot(c,k*95,292,11,INK)
        box(c,-76,37,152,29,7,'#a46a46',INK,5)
        box(c,-97,-73,110,128,15,'#7f4341',INK,5)
        box(c,-81,-58,78,97,7,'#ab6445','#d89d5c',5)
        for k in range(5):box(c,5+17*k,-54+k*4,25,96-k*8,4,'#74323a',INK,4)
        box(c,91,-40,29,68,8,'#fdc575',INK,5)
        box(c,118,-35,19,59,5,'#234c51',INK,5)
        box(c,-80,-93,38,19,4,RED,INK,4)
        dot(c,-45,-9,20,'#ffc767',INK,4)
        dot(c,-45,-9,11,'#633836')
def ticks(c,x,y,t,side=1,r=75):
    with tr(c,x,y,side):
        for a in [-.98,-.55,-.12]:
            b=1+.09*sin(t*18)
            line(c,[(r*cos(a),r*sin(a)),(1.35*r*b*cos(a),1.35*r*b*sin(a))],PAPER,9)
            line(c,[(r*cos(a),r*sin(a)),(1.35*r*b*cos(a),1.35*r*b*sin(a))],INK,4.5)
def table(c):
    paint(c,grad(0,0,600,760,'#c27852','#9d5040','#e69c65'))
    for j in range(7):
        y=128*j
        for k in range(5):
            yy=y+k*24+5
            curve(c,[(0,yy),(380,yy-27),(840,yy+24),(1280,yy)],'#ffe79226',3)
        line(c,[(0,y),(1280,y)],'#44253688',4)
        line(c,[(0,y+5),(1280,y+5)],'#ffe59970',2)
def photo(c,x,y,s=1,angle=0,content=None):
    with tr(c,x,y,s,angle):
        box(c,-402,-246,832,545,13,'#44262260')
        box(c,-416,-263,832,545,10,'#fff8df','#795344',3)
        box(c,-386,-234,772,436,3,BLUE)
        with tr(c,0,-16):
            cliprect(c,-386,-218,772,436)
            if content is None:stool(c,0,149,.95)
            else:content(c)
        box(c,-386,-234,772,436,2,None,'#492b3245',3)
def reach(c,x,y,origin,r=1.7):
    a,b=origin
    line(c,[(a,b),(x,y)],INK,32*r)
    line(c,[(a,b),(x,y)],RUST,26*r)
    line(c,[(a,b-5*r),(x,y-5*r)],'#eb9747',9*r)
    paw(c,x,y,r,math.atan2(y-b,x-a)+pi/2)
def start(c,t):
    if t<2.25:
        room(c,t)
        cyclorama(c,45,lerp(t,.50,1.25,-670,0)+0,1190,lerp(t,.5,1.25,-10,630))
        stool(c,640,540,1.7)
        cam=e(t,1.14,1.97)
        cham(c,640,268,1.7,face=0,blink=e(t,1.4,1.89),arms=[(-75,95-20*sin(t*5)),(78,51-50*sin(t*3))],camo=cam)
        finder(c);flash(c,1-abs(t-2.08)*8)
    elif t<6:
        table(c)
        dy=lerp(t,2.25,2.85,-680,0)
        val=lerp(t,3.76,4.11,0,-160)+lerp(t,4.2,4.68,0,160)+lerp(t,4.8,5.05,0,147)-lerp(t,5.18,5.62,0,165)+lerp(t,5.64,5.9,0,18)
        photo(c,640,360+dy,1,-.032)
        reach(c,243,450+dy,(-80,680+dy),2.25)
        fly(c,640+val,342+dy-.032*val+3*sin(34*t),.28,t=t,flap=False)
        a=u(t,3.5,4.48);b=u(t,4.63,5.51)
        px=(lerp(t,3.45,4.12,1020,515)+lerp(t,4.13,4.57,0,50)+lerp(t,4.67,5.09,0,282)-lerp(t,5.48,6,0,156))
        py=lerp(t,3.3,3.78,750,347)+130*e(t,4.12,4.38)-127*e(t,4.5,4.81)+163*e(t,5.06,5.4)-119*e(t,5.5,6)
        reach(c,px,py,(1160,800),2)
    elif t<9.25:
        room(c,t)
        cyclorama(c,722,5,508,596)
        stool(c,977,541,1.25)
        v=1-e(t,8.57,8.97)
        eye=1-e(t,7.37,7.71)
        cham(c,977,293,1.55,face=-1,look=((mix(.94,-1,e(t,7.51,8.0)),sin(e(t,7.54,7.99)*2*pi)),(mix(.94,-1,e(t,7.91,8.43)),-sin(e(t,7.91,8.43)*2*pi))),blink=eye,camo=v)
        sq(c,342,382,2.8,face=1,look=((1,.66),(-.41,.68)),mood='shock',arms=[(-38,128),(65,102)],blink=1-cl(abs(t-8.94)*15))
        photo(c,375,lerp(t,6,6.42,572,956),.81,.055)
        a=e(t,6,6.69);b=e(t,8.69,9.08)
        fly(c,mix(411,484,a)+240*b,525-155*a-140*sin(pi*a)-470*b,.94,t=t,flap=(a<1 or b>0))
        if 7.96<t<8.72:ticks(c,1036,225,t,1,72)
        if t>=8.75:
            a=e(t,8.75,8.93)
            tongue(c,(881,361),(mix(881,485,a),mix(361,424,a)),28*(1-a),30)
            if t<9.08:burst(c,489,419,68,sin(pi*cl((t-8.86)/.22)))
    elif t<14.25:
        room(c,t);cyclorama(c,892,0,331,551)
        stool(c,1058,555,1.14)
        cham(c,1058,371,1.14,face=-1,mood='shock',look=(-1,0),camo=.12)
        shadow(c,271,625,158,29)
        camera(c,447,438,.63)
        s=1.44;xx=268;yy=333
        r=e(t,9.25,9.97)*(1-e(t,13.25,13.25+4/24))
        f=cl((t-10.875)/2.375)
        hop=103*sin(pi*cl((f-.16)/.29))+297*e(f,.69,1)
        wob=(12*sin(t*21)+19*e(f,.51,.65)*(1-e(f,.65,.76)))*r
        n=xx+51*s+421*r;ny=yy+15*s+wob
        if t<13.59:
            q=e(t,13.25,13.55)
            tongue(c,(988,420),(mix(n,988,q),mix(ny,420,q)),45*(1-r))
        sq(c,xx,yy,s,mood='ouch' if t>13.25 else 'scared',look=(.96,.24-1.23*cl(hop/103)),arms=[(92,87),(151,88)],feet=[(-44,188),(30,188)],nose=((n-xx)/s,(ny-yy)/s))
        if t>13.52:
            bump=41*e(t,13.52,13.78)
            dot(c,xx-106,yy-47,bump,RUST,INK,4)
            if t>13.75:ticks(c,160,273,t,-1,68)
        if t<13.25:
            a=e(t,9.4,11.22)
            fly(c,lerp(t,9.4,11.24,810,573)+e(f,.69,1)*196,ny-42-210*(1-a)-hop,.78,t=t,angle=2*pi*e(f,.66,1),flap=(a<1 or hop>0))
    else:
        wall(c,t)
        x=lerp(t,14.25,15.38,750,1075)
        y=132-66*sin(t*10)
        fly(c,x,y,.76,t=t)
        h=lerp(t,14.5,15.14,112,32)
        line(c,[(624,532+h),(991,-290+h)],INK,36)
        line(c,[(624,532+h),(991,-290+h)],'#bf7045',27)
        sq(c,479,378,2.3,face=1,mood='angry',look=(.97,-.65),arms=[(-61,89),(81,(124+h)/2.3)])
        if t>15.12: ticks(c,689,506,t,1,62)
