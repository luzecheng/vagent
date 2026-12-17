"""Silent, timed editorial cues for the two failed/successful pictures and the coda."""
import math
from functools import lru_cache
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
from ..cinema_v3.movement import ease,ring
from ..cinema_v3.finish import process

EXPOSURES=(823,1243,1428)
def film_look(frame,n,board):
    return Image.fromarray(process(np.asarray(frame.convert("RGB")),n/24,board['grade'],lens_time=100))

@lru_cache(maxsize=4)
def marks(size):
    w,h=size
    glass=Image.new("RGBA",size)
    d=ImageDraw.Draw(glass)
    ivory=(255,246,220,219)
    s=max(1,w//490)
    for x in [-1,1]:
        for y in [-1,1]:
            a=w*(.5+x*.432)
            b=h*(.5+y*.405)
            d.line([(a-x*.049*w,b),(a,b),(a,b-y*.074*h)],ivory,s)
    for k in [-1,1]:
        d.line([(w*(.5+k*.04),h*.5),(w*(.5+k*.018),h*.5)],ivory,s)
        d.line([(w*.5,h*(.5+k*.067)),(w*.5,h*(.5+k*.035))],ivory,s)
    r=w*.042
    d.ellipse((w*.5-r,h*.5-r,w*.5+r,h*.5+r),outline=(255,247,229,110),width=s)
    return glass

def snapshot(source):
    w,h=source.size
    border=round(w*.027)
    paper=Image.new('RGB',(w+2*border,h+4*border),'#fff5de')
    paper.paste(source,(border,border))
    d=ImageDraw.Draw(paper)
    d.rectangle((border,border,w+border-1,h+border-1),outline='#ab8255',width=max(1,w//620))
    # A small embossed twin-lens stamp in the white margin.
    x=paper.width/2
    y=paper.height-border*1.48
    ink='#b6894f'
    for sign in (-1,1):
        x0=x+sign*border*.4
        d.ellipse((x0-.4*border,y-.4*border,x0+.4*border,y+.4*border),outline=ink,width=max(1,w//520))
    return paper

def overlay(frame,n,portrait):
    w,h=frame.size
    t=n/24.
    if 249<=n<390 or 792<=n<824 or 1197<=n<1244:
        opacity=1.-ease(t,51.24,51.65)
        if opacity:
            mask=marks(frame.size)
            frame.paste(mask,(0,0),mask)
    # The tangible instant print is cut out from the actual exposure.
    if 52.27<=t<56:
        rise=ease(t,52.28,53.5)
        settle=ease(t,53.16,54.34)
        w0=.117+.579*settle+.025*ease(t,54.31,56)
        h0=w0*portrait.height/portrait.width
        pw=round(w*w0)
        ph=round(w*h0)
        lens_x=.562+.027*rise
        lens_y=.752-.029*rise
        cx=lens_x*(1-settle)+.50*settle
        cy=(lens_y+.5*ph/h-rise*.017)*(1-settle)+.49*settle
        im=portrait.resize((pw,ph),Image.Resampling.LANCZOS)
        if rise<1:
            im=im.crop((0,int(ph*(1-rise)),pw,ph))
        if im.height>0:
            turn=2.4+2.8*ring(t,54.29,1.36,3.5)-4.1*settle
            im=im.convert('RGBA').rotate(turn,Image.Resampling.BICUBIC,expand=True)
            if settle>0:
                frame=frame.filter(ImageFilter.GaussianBlur(w*.010*settle))
                frame=Image.blend(frame,Image.new('RGB',frame.size,'#151825'),.42*settle)
            x=int(w*cx-im.width/2); y=int(h*cy-im.height/2-(1-rise)*ph/2)
            sm=Image.new('L',frame.size)
            sm.paste(im.getchannel('A').point(lambda x:x*.46),(x+int(w*.009*settle),y+int(w*.013*settle)))
            frame.paste((26,17,14),(0,0,w,h),sm.filter(ImageFilter.GaussianBlur(max(.7,w*.008*settle))))
            frame.paste(im,(x,y),im)
    if 58.5<=t<59.25:
        # A rack of brass reference ticks in the extreme macro insert.
        u=ease(t,58.73,58.85)
        d=ImageDraw.Draw(frame)
        for i in range(-3,5):
            yc=(.55+i*.068)*h
            d.line((w*.083,yc,w*(.108 if i%2 else .123),yc),fill='#fae5b9',width=max(1,w//520))
        yc=(.55-.068*u)*h
        d.polygon([(w*.133,yc),(w*.15,yc-.016*h),(w*.15,yc+.016*h)],'#ffb242')
    for f in EXPOSURES:
        if 0<=n-f<7:
            lift=.92*math.exp(-(n-f)/1.48)
            frame=Image.blend(frame,Image.new('RGB',frame.size,'#fff7e7'),lift)
    return frame
