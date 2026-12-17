"""Painted paper theatre puppets for Curly's fifth short. Units relative to the head."""
import cairo
from math import cos, sin, atan2, hypot, pi
from functools import lru_cache
from contextlib import contextmanager

__all__ = ['sq','duck','cham','fly','paw']
_INK = '492b32'
_FUR = ('f8ad56','d7622d','983932')
_GOLD = ('fff9a5','ffd441','ec822a')
_GREEN = ('d7f779','78bf51','187c60')
_IVORY = ('fffce5','ffebba','efb270')
_TANGERINE = ('ffd068','fa9025','d55223')


@lru_cache(maxsize=140)
def _rgb(code):
    raw = bytes.fromhex(code.lstrip('#'))
    return tuple(b/255 for b in raw) + ((1.,) if len(raw) == 3 else ())


def _paint(c,a):
    if isinstance(a,str):
        c.set_source_rgba(*_rgb(a))
    else:
        c.set_source(a)


def _g(x,y,r,colors):
    p=cairo.RadialGradient(x,y,0,x,y,r)
    for i,col in enumerate(colors):
        p.add_color_stop_rgba(i/(len(colors)-1),*_rgb(col))
    return p


@contextmanager
def _at(c,x=0,y=0,s=1,a=0,sy=None):
    c.save()
    c.translate(x,y)
    c.rotate(a)
    if not s or sy == 0:
        c.new_path()
        c.clip()
    else:
        c.scale(s,sy if sy is not None else s)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    try:
        yield
    finally:
        c.restore()


def _fill(c,f,b,w):
    if f:
        _paint(c,f)
        c.fill_preserve()
    if b:
        _paint(c,b)
        c.set_line_width(w)
        c.stroke()
    else:
        c.new_path()


def _oval(c,x,y,w,h,f,b=None,l=3,a=0):
    if min(w,h)<=0: return
    c.save()
    c.translate(x,y)
    c.rotate(a)
    c.scale(w,h)
    c.new_sub_path()
    c.arc(0,0,1,0,2*pi)
    c.restore()
    _fill(c,f,b,l)


def _p(c,f,b,w,start,*pts):
    c.move_to(*start)
    for pt in pts:
        (c.line_to if len(pt)==2 else c.curve_to)(*pt)
    if f: c.close_path()
    _fill(c,f,b,w)


def _l(c,b,w,start,*pts):
    _p(c,None,b,w,start,*pts)


def _bow(c,x,y,s=1,red=False):
    with _at(c,x,y,s):
        col=('ffb073','ee413a','9b1c38') if red else ('66d6b4','138d87','0e515a')
        for d in (-1,1):
            with _at(c,s=d,sy=1):
                _p(c,_g(18,-12,32,col),_INK,2.4,(0,0),(21,-18,30,-21,31,-5),
                   (34,17,32,21,20,16),(12,13,6,9,0,6))
                _l(c,'32182770',2.2,(6,1),(16,-2))
                _l(c,'fffce489',2,(20,-10),(25,-12,27,-11,27,-7))
        _oval(c,0,2,9,10,_g(-4,-5,18,col),_INK,2.5)


def _eye(c,x,y,r,m,look,side,blink=0,kind='fur',brows=True):
    with _at(c,x,y,r/21):
        dx,dy=(look[0 if side<0 else 1] if isinstance(look[0],(list,tuple)) else look)
        if isinstance(blink,(tuple,list)):
            blink=blink[0 if side<0 else 1]
        dx=max(-1,min(1,dx)); dy=max(-1,min(1,dy))
        shut=m=='ouch' or blink>.91
        h=24*(1-min(.9,blink))
        brow=0
        if not shut:
            _oval(c,0,0,21,h,_g(-5,-10,37,('ffffff','fffcee','dbb3a5')),_INK,2.9)
            c.save()
            c.translate(0,0)
            c.scale(20.2,h*.955)
            c.arc(0,0,1,0,2*pi)
            c.clip()
            c.scale(1/20.2,1/(h*.955))
            size=8 if m in ('scared','shock') else 14.8
            px=dx*(20-size*.72)
            py=(dy*(23-size*.7)+1)*h/24
            iris=('925236','3c2630') if kind=='fur' else ('266464','152942')
            _oval(c,px,py,size,size*1.12,_g(px,py+size,1.6*size,iris),'3f2230',1.2)
            _oval(c,px,py-size*.08,size*.72,size*.87,'231d2e')
            _oval(c,px-size*.32,py-size*.46,size*.3,size*.32,'ffffff')
            _oval(c,px+size*.48,py+size*.28,size*.13,size*.13,'fffadc')
            if m in ('angry','smug'):
                tilt=side*(11 if m=='angry' else 2)
                _p(c,'db6c32' if kind=='fur' else 'ffc839' if kind=='duck' else '74b543',
                   _INK,2.6,(-25,-38),(25,-38),(25,-5-tilt),(-25,-5+tilt))
                brow=5
            c.restore()
        elif m=='ouch':
            _l(c,_INK,5.4,(side*16,-9),(-side*11,0),(side*14,9))
        else:
            _l(c,_INK,4.8,(-16,3),(-10,-9,10,-9,16,3))
        if brows:
            slant=side*({'angry':-10,'smug':-4,'scared':8,'sad':9}.get(m,0))
            up=-30+brow-5*(m in ('shock','scared'))-4*(m=='smug' and side==1)
            _l(c,_INK,4.5,(-13,up-slant),(-6,up-6,6,up-6,14,up+slant))


def _mouth(c,x,y,m,tooth=False,s=1):
    with _at(c,x,y,s):
        if m in ('shock','scared','smile','ouch'):
            if m=='shock':
                _oval(c,0,3,11,13,'4b2131',_INK,2.5)
                _oval(c,1,10,6,3,'f67776')
                return
            if m=='smile':
                _p(c,'621f31',_INK,3,(-23,-6),(-15,-1,15,-1,23,-6),
                   (17,23,-15,23,-23,-6))
                _oval(c,1,10,9,4,'fc7274')
            else:
                _oval(c,0,3,20,12,'5f2132',_INK,2.5)
                _oval(c,1,9,12,5,'ef6d76')
            if tooth:
                _p(c,'fffbe5',_INK,1.7,(-10,-4),(-8,6),(8,6),(10,-4))
                _l(c,'916454',1.3,(0,-3),(0,5))
        elif m=='smug':
            _l(c,_INK,3.6,(-17,0),(-4,7,16,4,24,-6))
        else:
            _l(c,_INK,3.6,(-13,4),(-7,-4,7,-4,13,4))


def _tail(c,d):
    with _at(c,s=-d,sy=1):
        _p(c,_g(108,-50,192,_FUR),_INK,4,(11,124),(111,149,180,80,176,10),
           (172,-54,118,-84,83,-72),(89,-68),(43,-67,16,-23,40,18),
           (56,54,116,51,116,13),(117,-8,99,-25,85,-16),
           (77,-10,77,6,88,8),(81,9,58,10,60,-15),
           (65,-49,137,-28,131,20),(126,72,62,87,12,72))
        _p(c,_g(64,-57,101,_IVORY),None,0,(76,-69),(37,-57,25,-17,43,17),
           (57,50,113,49,114,13),(116,-6,100,-24,85,-14),
           (79,-10,78,5,88,8),(80,9,58,10,60,-15),
           (61,-33,78,-38,94,-35),(86,-43),(108,-40),(93,-53),(111,-52))
        _l(c,'ffca75',3,(119,-59),(148,-49,168,-17,167,7))
        _l(c,'7d302b99',3,(151,51),(141,76,120,97,99,101))


def _hand(c,x,y,s,a,kind):
    with _at(c,x,y,s,a):
        col=_FUR if kind=='fur' else _GOLD if kind=='duck' else _GREEN
        if kind=='duck':
            _p(c,_g(-7,-7,38,col),_INK,2.8,(-12,7),
               (-23,-7,-13,-22,-8,-12),(-4,-30,6,-23,6,-13),
               (16,-25,22,-2,12,9),(8,17,-7,16,-12,7))
            _l(c,'c77421',1.7,(-8,-12),(-8,-7))
            _l(c,'c77421',1.7,(6,-13),(5,-8))
            _l(c,'fff9b8',2.4,(-2,-16),(-3,-8))
            return
        _p(c,_g(-7,-10,32,col),_INK,2.9,(-13,8),(-20,2,-17,-7,-12,-7),
           (-13,-15,-7,-17,-2,-14),(2,-20,10,-17,10,-11),
           (17,-11,19,-3,15,5),(12,17,-5,21,-13,8))
        _l(c,'69342d99',1.8,(-2,-14),(-3,-8))
        _l(c,'69342d99',1.8,(10,-11),(8,-7))
        _oval(c,-8,-7,3,2,'ffefc897')


def paw(c,x,y,s=1,angle=0):
    _hand(c,x,y,s,angle,'fur')


def _limb(c,x,y,tx,ty,d,col,r):
    length=hypot(tx-x,ty-y)
    k=min(29,length*.36)
    seg=((x,y),(x+k*d,y+k*.75,tx+d*k*.6,ty+k*.45,tx,ty))
    _l(c,_INK,r+5,*seg)
    _l(c,col[1],r,*seg)
    _l(c,col[0]+'75',r*.34,(x-2,y-3),
       (x+k*d-2,y+k*.75-3,tx+d*k*.6-2,ty+k*.45-3,tx-2,ty-3))


def _body(c,kind,d,feet):
    col={'fur':_FUR,'duck':_GOLD,'cham':_GREEN}[kind]
    if feet is None: feet=[(-30,145),(30,145)]
    for side,(x,y) in zip((-1,1),feet):
        _limb(c,side*20,111,x,y,side,_TANGERINE if kind=='duck' else col,12 if kind=='duck' else 22)
        if kind=='duck':
            _p(c,_g(x,y,29,_TANGERINE),_INK,3,(x-10,y-5),(x-30,y+8,x-26,y+18,x-10,y+12),
               (x-5,y+19,x+6,y+18,x+9,y+12),(x+33,y+17,x+31,y+5,x+10,y-5))
        else:
            _oval(c,x,y+2,22,12,_g(x-6,y-8,27,col),_INK,3)
            for z in [-6,2]:
                _l(c,'60372d99',1.7,(x+z+6*d,y+6),(x+z+6*d,y+12))
    _oval(c,0,92,54,49,_g(-21,65,90,col),_INK,3.6)
    _oval(c,10*d,101,35,35,_g(-8,84,62,_IVORY))
    _oval(c,3*d,68,44,16,'62212a38')


def _arms(c,kind,arms):
    if arms is None: arms=[(-54,112),(54,112)]
    col={'fur':_FUR,'duck':_GOLD,'cham':_GREEN}[kind]
    for d,(x,y) in zip((-1,1),arms):
        _limb(c,d*39,80,x,y,d,col,23 if kind=='duck' else 18)
        _hand(c,x,y,.98 if kind=='fur' else .9,atan2(x-d*39,80-y),kind)


def sq(c,x,y,s=1,*,face=1,mood='smile',look=(0,0),arms=None,angle=0,nose=None,feet=None,tail=True,blink=0):
    d=face
    with _at(c,x,y,s,angle):
        if tail: _tail(c,d or 1)
        _body(c,'fur',d,feet)
        _bow(c,5*d,77,1.03)
        for a in (-1,1):
            with _at(c,a*53,-63,1,a*.34):
                _oval(c,0,0,23,39,_g(-12,-25,64,_FUR),_INK,3.5)
                _oval(c,0,3,14,28,_g(3,21,44,('ffba84','db6854','8d3334')))
        _p(c,_g(-23,-59,139,_FUR),_INK,4,(-76,0),(-73,-40,-57,-66,-19,-68),
           (-25,-73,-26,-77,-27,-82),(-15,-74,0,-79,12,-68),
           (18,-68,19,-75,24,-75),(22,-70,21,-67,21,-65),
           (61,-57,76,-28,75,-3),(88,12,84,39,63,51),
           (35,76,-36,76,-60,51),(-84,41,-88,20,-76,0))
        _oval(c,d*13,31,61,32,_g(d*9,10,66,_IVORY))
        for q in (-1,1):
            ex=21*d+q*26
            _oval(c,d*12+q*51,25,15,8,'f2695675')
            for a in (0,5):
                _oval(c,d*21+q*(22+a),29-a*.45,1.7,1.55,'b65738')
            _eye(c,ex,-6,20.5-q*d*1.8,mood,look,q,blink)
        _mouth(c,d*29,41,mood,True,.93)
        nx,ny=nose if nose is not None else (51*d,15)
        if nose is not None and hypot(nx-51*d,ny-15)>2:
            ax,ay=33*d,18
            a=atan2(ny-ay,nx-ax)
            with _at(c,ax,ay,1,a):
                k=hypot(nx-ax,ny-ay)
                _p(c,_g(k*.4,-11,max(34,k*.77),_IVORY),_INK,2.8,
                   (0,-12),(k*.32,-6,k*.76,-7,k,-8),(k,8),
                   (k*.76,7,k*.32,6,0,12),(-12,7,-12,-8,0,-12))
                _l(c,'fffdec',2,(3,-7),(k*.5,-4,k*.75,-5,k-6,-6))
        _oval(c,nx,ny+3,16,11,'70303452')
        _p(c,_g(nx-6,ny-9,19,('945c4b','472d32','201d2a')),_INK,2,(nx-15,ny-4),
           (nx-15,ny-16,nx+15,ny-16,nx+15,ny-4),
           (nx+15,ny+6,nx+5,ny+11,nx,ny+11),
           (nx-7,ny+11,nx-15,ny+4,nx-15,ny-4))
        _oval(c,nx-5,ny-6,5.2,2.4,'fff6dfde',a=-.25)
        _arms(c,'fur',arms)


def duck(c,x,y,s=1,*,face=1,mood='smile',look=(0,0),arms=None,angle=0,feet=None,blink=0):
    d=face
    with _at(c,x,y,s,angle):
        with _at(c,s=-d if d else -1,sy=1):
            _p(c,_g(61,73,51,_GOLD),_INK,3,(24,87),(48,94,68,85,71,75),
               (77,100,64,127,30,123))
        _body(c,'duck',d,feet)
        _oval(c,0,-1,81,69,_g(-26,-47,130,_GOLD),_INK,3.8)
        _p(c,_g(-10,-94,50,_GOLD),_INK,3.1,
           (-9,-64),(-13,-82,-35,-87,-33,-103),(-32,-129,-1,-125,0,-108),
           (0,-93,-19,-95,-17,-105),(-13,-102,-8,-104,-9,-109),
           (-11,-118,-28,-113,-24,-101),(-18,-87,7,-90,10,-64))
        _oval(c,0,-63,10,5,'ffed7c')
        _l(c,'ffffc8',2,(-22,-94),(-14,-87,-7,-84,-4,-76))
        for q in (-1,1):
            _oval(c,d*12+q*51,21,15,9,'f17a538f')
            _eye(c,d*20+q*29,-6,18.6-q*d*2,mood,look,q,blink,'duck')
        with _at(c,d*32,25):
            if mood in ('shock','scared','ouch'):
                _oval(c,0,10,28,19,'d75723',_INK,3.2)
                _oval(c,0,10,21,14,'592431')
                _oval(c,0,18,14,6,'f88472')
            else:
                _oval(c,0,8,32,12,'eb7b22',_INK,3)
            _p(c,_g(0,-14,37,_TANGERINE),_INK,3,(-36,0),
               (-17,-5,-18,-16,-1,-16),(14,-16,19,-4,36,-2),
               (56,13,-55,17,-36,0))
            for a in (-1,1):_oval(c,a*7,-8,1.7,2.7,'a84528',a=-.5*a)
            _l(c,'fffdb6',2,(-26,1),(-16,-3))
        _arms(c,'duck',arms)


def _cham_body(c,d,mood,arms):
    col=_GREEN
    with _at(c,s=-d if d else -1,sy=1):
        seg=((18,113),(103,156,151,113,129,74),(111,42,65,65,81,93),
             (90,108,109,99,105,87))
        _l(c,_INK,26,*seg)
        _l(c,_g(116,65,79,col),20,*seg)
        _l(c,'d6f696',2.5,(74,123),(138,123,145,64,107,63))
    _body(c,'cham',d,None)
    for i in range(6):
        a=pi*(1.12+.15*i)
        cx=68*cos(a); cy=57*sin(a)
        _oval(c,cx,cy,11,17,'459b5d',_INK,3,a=a+pi*.5)
    _oval(c,0,4,80,64,_g(-28,-39,121,col),_INK,4)
    _oval(c,d*9,40,59,22,_g(-9,30,64,('eff8a9','d9e481','90c065')))
    for q in (-1,1):
        for i in range(3):
            _oval(c,q*(54+i*6)+d*4,31-i*4,3-i*.4,3-i*.4,'22845d99')
        ex=d*13+q*38
        _oval(c,ex,-17,33,34,_g(ex-7,-42,57,col),'265739',2.8)
        _oval(c,d*34+q*9,22,1.8,2.85,'377145')
    if mood in ('smile','smug'):
        _l(c,_INK,4,(-41+d*9,33),(-23+d*10,49,27+d*12,56,48+d*9,33))
        _l(c,'fffde0',2.2,(-20+d*10,47),(-12+d*12,51,8+d*12,53,15+d*12,52))
    else:
        _mouth(c,48*d,41,mood,s=1)
    _arms(c,'cham',arms)


def cham(c,x,y,s=1,*,face=1,mood='smile',look=(0,0),arms=None,angle=0,blink=0,camo=0):
    d=face
    with _at(c,x,y,s,angle):
        if camo<1:
            if camo>0: c.push_group()
            _cham_body(c,d,mood,arms)
            if camo>0:
                c.pop_group_to_source()
                c.paint_with_alpha(1-camo)
        for q in (-1,1):
            closed=blink[0 if q<0 else 1] if isinstance(blink,(list,tuple)) else blink
            fade=camo*min(1,max(0,(closed-.83)/.13))
            if fade>=1: continue
            if fade>0: c.push_group()
            _eye(c,d*13+q*38,-17,24-q*d*1.4,mood,look,q,closed,'cham',False)
            if fade>0:
                c.pop_group_to_source()
                c.paint_with_alpha(1-fade)


def fly(c,x,y,s=1,*,t=0,bow=False,angle=0,face=1,flap=True):
    d=face
    with _at(c,x,y,s,angle):
        for q in (-1,1):
            with _at(c,s=q,sy=1):
                for i in range(2):
                    _l(c,_INK,2.7,(5,13+i*6),(24-i*7,20+i*7),(26-i*8,32+i*4),(31-i*8,32+i*4))
                phase=sin(2*pi*t*9) if flap else 0
                with _at(c,6,10,1,(.47*phase if flap else .48)):
                    _p(c,_g(29,-18,29,('ffffffea','ccf2f6cf','9bc9d4b8')),'3d5264',2.4,
                       (0,0),(39,-60,66,-23,45,-9),(32,1,15,-2,0,0))
                    _l(c,'619ca695',1.5,(7,-4),(23,-15,33,-17,38,-20))
                    _l(c,'fffefa',2,(29,-26),(37,-30,45,-25,46,-22))
        _oval(c,-3*d,12,17,21,_g(-11,6,34,('448f91','2d5267','202338')),_INK,2.4)
        _l(c,'88cccc',2,(-12,22),(-4,25,5,26,11,22))
        _oval(c,0,-6,24,22,_g(-4,-20,31,('4d8a8e','2d475e','272336')),_INK,2.8)
        _p(c,'283b4a',_INK,2.2,(-15,-22),(-24,-26,-23,-32,-22,-34),(-16,-26),
           (-20,-32,-13,-38,-10,-39),(-8,-33,2,-38,9,-24))
        for a in (-1,1):
            cx=a*12+3*d
            _oval(c,cx,-9,13,16,_g(cx,-17,27,('ffffff','fffbd7','da9184')),_INK,2.4)
            _oval(c,cx+d*4,-7,7,10,'2b1c30')
            _oval(c,cx+d*4-2,-11,2.9,3,'ffffff')
        _l(c,'fff2cd',1.6,(d*4-6,7),(d*4-3,12,d*4+3,12,d*4+6,7))
        if bow:_bow(c,3*d,17,.41,True)
        for q in (-1,1):
            xx=24*q+(sin(15*t)*4 if flap else 0)
            yy=12+q*3*cos(18*t)
            _l(c,_INK,2.4,(14*q,15),(23*q,23),(xx,yy))
            _oval(c,xx,yy,3.5,4.1,'3d3440')
