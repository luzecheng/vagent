"""From vagent run .venv/bin/python output/Animation-Studio/Curly-Cinema-E05-Animatic/film.py"""
import cairo,sys,subprocess,time,hashlib,json,os
from pathlib import Path
from PIL import Image,ImageDraw
import importlib
root=Path(__file__).resolve().parent
build=root/'build'
def raster(t,width=1280):
    h=width*9//16
    surf=cairo.ImageSurface(cairo.FORMAT_RGB24,width,h)
    c=cairo.Context(surf);c.scale(width/1280,h/720)
    c.set_line_join(cairo.LINE_JOIN_ROUND);c.set_line_cap(cairo.LINE_CAP_ROUND)
    if t<15.5: fn=importlib.import_module('salon').start
    elif t<31.25: fn=importlib.import_module('netgag').draw
    elif t<56.5: fn=importlib.import_module('clockgag').draw
    elif t<77: fn=importlib.import_module('rescue').draw
    else: fn=importlib.import_module('finale').draw
    fn(c,t);surf.flush()
    return surf
def still(t,w=1280):
    s=raster(t,w)
    return Image.frombytes('RGB',(s.get_width(),s.get_height()),bytes(s.get_data()),'raw','BGRX')
def sheet(times,file,w=352,cols=4):
    h=w*9//16
    out=Image.new('RGB',(cols*w,((len(times)+cols-1)//cols)*(h+18)),'#183132')
    d=ImageDraw.Draw(out)
    for i,t in enumerate(times):
        x=i%cols*w;y=i//cols*(h+18)
        out.paste(still(t,w),(x,y))
        d.text((x+6,y+h+2),'%02d    %07.3f s'%(i+1,t),fill='#fff2ca')
    out.save(file,quality=92)
def render(a,b):
    dest=build/('reel_%04d_%04d.mp4'%(a,b))
    tmp=dest.with_suffix('.working.mp4')
    start=time.monotonic()
    with subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr0','-s','1280x720','-r','24','-i','pipe:0','-an','-c:v','libx264','-crf','15','-preset','veryfast','-pix_fmt','yuv420p','-threads','4','-g','24','-keyint_min','12','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-vf','scale=out_color_matrix=bt709:out_range=tv',str(tmp)],stdin=subprocess.PIPE) as p:
        for n in range(a,b):
            surf=raster(n/24)
            p.stdin.write(surf.get_data())
        p.stdin.close()
        if p.wait():raise RuntimeError('encode failed')
    tmp.replace(dest)
    print(dest.name,b-a,round(time.monotonic()-start,2),'s',flush=True)
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='sheet':
        sheet([float(t) for t in sys.argv[3:]],build/(sys.argv[2]+'.jpg'))
    elif len(sys.argv)>1:render(round(float(sys.argv[1])*24),round(float(sys.argv[2])*24))
    else:
        a=[0,372,750,1356,1848,2400]
        for f,g in zip(a,a[1:]):render(f,g)
