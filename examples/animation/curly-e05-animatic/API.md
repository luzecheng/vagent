# 卷卷照相馆 05 · 画面预演

从 vagent 根目录用 .venv/bin/python 运行。时间 t 全片绝对秒，设计坐标 1280x720，左上(0,0)。不加任何文字或字幕。用 pycairo 矢量绘制有温度的绘本喜剧分镜，厚薄线、体积渐变、高光、遮挡、投影、跟随动作。粗轮廓深棕 #492B32，室内奶油暖黄、深青、红铜木头，窗外薄荷蓝，重点红色，低干扰。全片按 24fps。
## kit.py
from kit import *  # 自带 cairo, math, sin, cos, pi, sqrt
cl(v)  # 0..1
sm(v) # smoothstep 0..1
u(t,a,b) # cl((t-a)/(b-a))
e(t,a,b) # sm(u(t,a,b))
mix(a,b,v)
lerp(t,a,b,x,y) # mix(x,y,e(t,a,b))
hex strings with or without # or #rrggbbaa, or cairo.Pattern. None for no fill
INK='#492b32', PAPER='#fff2ce', TEAL='#157b76', BLUE='#68b6d8', PINK='#ef7292', RED='#e74635', RUST='#c76332'
paint(c,color)
grad(x1,y1,x2,y2,*colors) # returns linear gradient
el(c,x,y,rx,ry,fill,stroke=None,w=3)
dot(c,x,y,r,fill,stroke=None,w=3)
box(c,x,y,width,height,r,fill,stroke=None,w=3) # top left
poly(c,[(x,y),...],fill,stroke=None,w=3)
line(c,[(x,y),...],color=INK,w=4)
curve(c,[(x,y),(cx,cy),(cx,cy),(x,y)],color=INK,w=4)
with tr(c,x=0,y=0,s=1,angle=0,sy=None): # translate then rotate radians then scale y defaults s
room(c,t) # full frame, warm salon background, uncluttered middle, wall edges w/bg photos, floor at 596. use for medium, wide shots. Draw BLUE cloth yourself.
wall(c,t) # wall only warm light w subtle wall pattern, no floor
sky(c,t) # blue sky w slow distant clouds
cloud(c,x,y,s=1) # white cloud width 230 height 90, centered
flash(c,v) # white layer opacity v
burst(c,x,y,r,v=1) # comic starlike burst
shadow(c,x,y,rx,ry) # soft ground shadow
finder(c) # translucent cream corners & little brackets
## actors.py (from actors import *)
sq(c,x,y,s=1,*,face=1,mood='smile',look=(0,0),arms=None,angle=0,nose=None,feet=None,tail=True,blink=0)
duck(c,x,y,s=1,*,face=1,mood='smile',look=(0,0),arms=None,angle=0,feet=None,blink=0)
cham(c,x,y,s=1,*,face=1,mood='smile',look=(0,0),arms=None,angle=0,blink=0,camo=0)
fly(c,x,y,s=1,*,t=0,bow=False,angle=0,face=1,flap=True)
paw(c,x,y,s=1,angle=0) # free squirrel paw centered, radius 15
Animals anchored x,y at HEAD CENTER. face=1 slightly facing right (default), -1 facing left, 0 front. Natural width head 164 height 145 without ears. Ankles y+145, feet sole y+160. squirrel ears to y-102. Big curled tail to back. angle in radians. face changes only appearance, not argument coordinates. arms=[(lx,ly),(rx,ry)] in scaled actor-local units from head center, screen left then right (EXCLUDING scale, angle); feet same. nose=(x,y) tip of stretched nose in same scaled local units, normally at (51*face,15); tongue touches point (51*face+10*face,43) from chameleon. look=(dx,dy) screen units +/-1. mood in smile,shock,angry,scared,smug,ouch,sad. blink=0-1 shut. camo=0 green to 1 BLUE silhouette fully merged with blue backdrop except eyes, closed eyes vanish at 1. fly head+body ~60x70 with translucent wings total width 110, centered x,y. t animation. All functions draw into c and restore state.
## scene modules
draw(c,t) renders one complete opaque frame, absolute seconds. Frame 0-2399. Script ../Curly-Cinema-E05/script_zh_v3.txt. draw fan, net etc with your own shapes as needed.
