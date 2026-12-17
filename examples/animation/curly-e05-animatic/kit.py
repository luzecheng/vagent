"""Common drawing and timing functions. Screen units at 1280 x 720, y down."""
import cairo, math
from contextlib import contextmanager
from functools import lru_cache
from math import sin,cos,pi,sqrt

INK='#492b32'
PAPER='#fff2ce'
TEAL='#157b76'
BLUE='#68b6d8'
PINK='#ef7292'
RED='#e74635'
RUST='#c76332'
def cl(v): return max(0,min(v,1))
def sm(v):
    v=cl(v)
    return v*v*(3-2*v)
def u(t,a,b): return cl((t-a)/(b-a))
def e(t,a,b): return sm((t-a)/(b-a))
def mix(a,b,v): return a+(b-a)*v
def lerp(t,a,b,x,y): return mix(x,y,e(t,a,b))
@lru_cache(maxsize=1024)
def rgba(v):
    h=v.lstrip('#')
    if len(h) in (3,4): h=''.join(ch*2 for ch in h)
    if len(h)==6: h+='ff'
    return tuple(x/255 for x in bytes.fromhex(h))
def src(c,col):
    if isinstance(col,str):c.set_source_rgba(*rgba(col))
    elif isinstance(col,(tuple,list)):c.set_source_rgba(*col)
    else:c.set_source(col)
def paint(c,color):
    src(c,color);c.paint()
def grad(x1,y1,x2,y2,*colors):
    p=cairo.LinearGradient(x1,y1,x2,y2)
    for i,k in enumerate(colors):p.add_color_stop_rgba(i/max(1,len(colors)-1),*rgba(k))
    return p
def path_end(c,f,o,w):
    if f is not None:
        src(c,f);c.fill_preserve()
    if o and w>0:
        c.set_line_width(w);src(c,o);c.stroke()
    c.new_path()
def el(c,x,y,rx,ry,fill,stroke=None,w=3):
    if abs(rx)<.001 or abs(ry)<.001:return
    c.new_path();c.save();c.translate(x,y);c.scale(rx,ry);c.arc(0,0,1,0,2*pi);c.restore();path_end(c,fill,stroke,w)
def dot(c,x,y,r,fill,stroke=None,w=3): el(c,x,y,r,r,fill,stroke,w)
def box(c,x,y,width,height,r,fill,stroke=None,w=3):
    if width<.001 or height<.001:return
    r=max(0,min(r,width*.5,height*.5))
    c.new_path()
    if r:
        for i,(a,b) in enumerate(((x+width-r,y+r),(x+width-r,y+height-r),(x+r,y+height-r),(x+r,y+r))):
            c.arc(a,b,r,(i-1)*pi/2,i*pi/2)
        c.close_path()
    else:c.rectangle(x,y,width,height)
    path_end(c,fill,stroke,w)
def poly(c,pts,fill,stroke=None,w=3):
    c.new_path();c.move_to(*pts[0])
    for pt in pts[1:]:c.line_to(*pt)
    c.close_path();path_end(c,fill,stroke,w)
def line(c,pts,color=INK,w=4):
    c.new_path();c.move_to(*pts[0])
    for pt in pts[1:]:c.line_to(*pt)
    path_end(c,None,color,w)
def curve(c,pts,color=INK,w=4):
    c.new_path();c.move_to(*pts[0])
    for i in range(1,len(pts)-2,3):c.curve_to(*pts[i],*pts[i+1],*pts[i+2])
    path_end(c,None,color,w)
@contextmanager
def tr(c,x=0,y=0,s=1,angle=0,sy=None):
    c.save();c.translate(x,y);c.rotate(angle)
    if sy is None:sy=s
    c.scale(s or .00001,sy or .00001)
    try:yield
    finally:c.restore()
def wall(c,t):
    paint(c,grad(30,0,130,780,'#edb576','#ffe3a7','#ffd192'))
    for x in range(-5,1360,68):
        line(c,[(x,0),(x,720)],'#af4d230d',3)
        for y in range(15+(x//68%2)*34,740,68):
            poly(c,[(x-6,y),(x,y-10),(x+6,y),(x,y+10)],'#b35e3014')
    poly(c,[(0,0),(495,0),(50,720),(0,720)],'#fff7d336')
    poly(c,[(550,0),(675,0),(230,720),(105,720)],'#ffffff23')
    for i in range(12):
        dot(c,((i*395+t*3)%1350)-30,((i*71-7*t)%800)-30,2+i%3,'#fffcec65')
def room(c,t):
    wall(c,t)
    box(c,0,477,1280,128,0,grad(0,480,0,610,'#8d523e','#bf7751'))
    for x in range(-24,1280,62):
        box(c,x,478,57,120,5,'#fabc7f30','#67393e48')
    box(c,-4,459,1292,28,3,'#854041')
    box(c,-4,460,1292,17,3,'#c57c4d')
    box(c,0,461,1280,5,1,'#f1be83')
    box(c,0,579,1280,21,0,'#753d36')
    box(c,0,595,1280,125,0,grad(0,595,0,720,'#b56845','#f6c085'))
    for x in range(-50,1430,185):
        line(c,[(x,595),(640+(x-640)*1.46,720)],'#9346395c',3)
    for y in [611,650,702]:
        line(c,[(0,y),(1280,y)],'#8c47398c',2);line(c,[(0,y+3),(1280,y+3)],'#ffe8aa80',2)
    for x,y,w,h in [(22,108,129,162),(1122,139,131,124),(1177,318,94,100)]:
        box(c,x+5,y+9,w,h,6,'#88492b38')
        box(c,x,y,w,h,6,'#a66043','#7d4737',4)
        box(c,x+7,y+7,w-14,h-14,3,'#f6c77e','#efb574')
        box(c,x+12,y+12,w-24,h-24,1,'#ffefc9')
        box(c,x+21,y+21,w-42,h-44,1,'#86bfc1')
        dot(c,x+.64*w,y+.36*h,12,'#ffde90')
        poly(c,[(x+21,y+h-23),(x+21,y+h*.6),(x+w*.52,y+h*.47),(x+w-21,y+h*.6),(x+w-21,y+h-23)],'#438d8f')
def cloud(c,x,y,s=1):
    with tr(c,x,y,s):
        for ox,oy,a,b in [(0,12,116,26),(-58,-2,41,30),(-7,-10,54,45),(54,0,40,34)]:
            el(c,ox,oy,a,b,'#fffaf0')
        el(c,24,27,76,6,'#f4e7cc')
def sky(c,t):
    paint(c,grad(0,0,0,720,'#429fca','#8edcd9','#ffe6b5'))
    for x,y,s in [(260,345,.56),(1065,408,.8),(635,88,.35),(840,585,1.5),(50,585,1.1),(-10,155,.86)]:
        cloud(c,(x+6*t+200)%1760-200,y,s)
def flash(c,v):
    if v>0:paint(c,(1,.995,.945,cl(v)))
def burst(c,x,y,r,v=1):
    if v<=0:return
    for k,col in [(1,'#ffad37'),(.77,'#fff8c3')]:
        p=[]
        for i in range(24):
            a=i*pi/12+.05
            b=(1 if i%2 else .47)*r*k*v
            p.append((x+b*cos(a),y+b*sin(a)))
        poly(c,p,col)
def shadow(c,x,y,rx,ry):
    with tr(c,x,y,rx,0,ry):
        p=cairo.RadialGradient(0,0,0,0,0,1)
        p.add_color_stop_rgba(0,.22,.05,.084,.40);p.add_color_stop_rgba(1,.24,.06,.08,0)
        dot(c,0,0,1,p)
def finder(c):
    for sx in (-1,1):
        for sy in (-1,1):
            with tr(c,640,360,sx,0,sy):
                line(c,[(502,311),(590,311),(590,228)],'#fffce2ef',6)
                line(c,[(178,131),(212,131),(212,99)],'#fffce288',3)
def cliprect(c,x,y,w,h):
    c.new_path();c.rectangle(x,y,w,h);c.clip()
def tongue(c,p,q,bow=0,w=24):
    x,y=p;a,b=q
    pts=[p,(mix(x,a,.35),mix(y,b,.35)+bow),(mix(x,a,.65),mix(y,b,.65)+bow),q]
    curve(c,pts,'#9c385b',w+6);curve(c,pts,PINK,w)
    curve(c,[(m,n-w*.18) for m,n in pts],'#ffbcbe',w*.19)
    dot(c,a,b,w*.81,PINK,'#9c385b',3);dot(c,a-w*.22,b-w*.34,w*.19,'#ffb9c7')
def stool(c,x,y,s=1):
    with tr(c,x,y,s):
        shadow(c,0,85,137,20)
        for a in [-72,0,72]:
            line(c,[(a*.8,6),(a,88)],'#663938',21)
            line(c,[(a*.8-3,7),(a-3,82)],'#c36b39',9)
        box(c,-112,-1,224,26,12,'#9e503b',INK,4)
        el(c,0,0,114,19,'#fcce82','#77383a',4)
def bulb(c,x,y,s=1,h=1):
    with tr(c,x,y,s,0,h):
        box(c,-11,-50,22,22,3,'#fbd680',INK,4)
        el(c,0,0,34,43,grad(-24,-31,24,36,'#ff9172','#eb3e2d','#a01c2a'),INK,4)
        el(c,-11,-18,7,10,'#ffdfbf')
