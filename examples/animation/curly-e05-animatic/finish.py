"""Package the silent-acting preview, check the decode and build an offline shot review."""
from pathlib import Path
import subprocess as sp
from fractions import Fraction
import json, hashlib, shutil, re, sys
from PIL import Image, ImageDraw
import numpy as np
import film
from vagent.animation.cinema_ep2.screening import write_page,ScreenBoard

root=Path(__file__).resolve().parent
build=root/'build'
old=root.parent/'Curly-Cinema-E05'
fps=24
chapters={0:'黑点',15.5:'红球',31.25:'三圈',51:'软垫',60.25:'鼻子',77:'证件照',90.5:'下一位'}
edges=[0,372,750,1356,1848,2400]
def store(p,d):
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def checksum(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def cfg():
    script=root/'script_zh.txt'
    if not script.exists(): shutil.copyfile(old/'script_zh_v3.txt',script)
    shots=[]
    for i,s in enumerate(script.read_text().splitlines()):
        begin,detail=s.split('  ',1)
        shots.append(dict(id=f's{i+1:02}',start=float(begin),text=detail))
    board=dict(format='vagent.cinema.episode/1',title='卷卷照相馆 05 · 一张空照片（动态分镜）',episode=5,
        production='animatic',duration=100,fps=fps,width=1280,height=720,shots=shots)
    assert len(shots)==64
    assert len(chapters.keys()&{q['start'] for q in shots})==7
    ScreenBoard.model_validate(board)
    store(root/'animation.json',board)
    store(build/'board.json',board)
    return board
def package():
    film.still(11.36).save(build/'preview_cover.jpg',quality=95)
    lines=[]
    for a,b in zip(edges,edges[1:]):
        name='reel_%04d_%04d.mp4'%(a,b)
        assert (build/name).exists()
        lines.extend(["file "+name,"duration %.9f"%((b-a)/fps)])
    (build/'reels.txt').write_text('\n'.join(lines)+'\n')
    sp.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i','build/reels.txt','-i','build/mix.wav','-i','build/preview_cover.jpg','-map','0:v:0','-map','1:a:0','-map','2:v:0','-c:v','copy','-disposition:v:1','attached_pic','-c:a','aac','-af','volume=-1.25dB','-b:a','192k','-ar','48000','-metadata','title=卷卷照相馆 05 · 一张空照片（动态分镜）','-movflags','+faststart','build/assembled.mp4'],cwd=root,check=True)
def verify(board):
    temp=build/'assembled.mp4'
    meta=json.loads(sp.check_output(['ffprobe','-loglevel','error','-show_streams','-of','json',str(temp)]))
    streams=meta['streams']
    video=next(i for i in streams if i['codec_type']=='video' and i['disposition']['attached_pic']==0)
    aud=next(i for i in streams if i['codec_type']=='audio')
    assert any(i['disposition']['attached_pic'] for i in streams)
    assert not any(i['codec_type']=='subtitle' for i in streams)
    assert video['width']==1280 and video['height']==720 and int(video['nb_frames'])==2400 and Fraction(video['avg_frame_rate'])==24
    assert int(aud['channels'])==2 and int(aud['sample_rate'])==48000 and float(aud['duration'])==100 and float(video['duration'])==100
    pts=sp.check_output(['ffprobe','-loglevel','error','-select_streams','v:0','-show_entries','packet=pts_time','-of','csv=p=0',str(temp)]).splitlines()
    times=sorted(float(x.strip(b',')) for x in pts if x.strip())
    assert len(times)==2400 and max(abs(v-i/24) for i,v in enumerate(times))<.00001
    marks=ScreenBoard.model_validate(board).marks+[2400]
    picks=[(a+b-1)//2 for a,b in zip(marks,marks[1:])]
    th=build/'thumbs';th.mkdir(exist_ok=True)
    w=288;h=162
    grid=Image.new('RGB',(w*8,(h+22)*8),'#11383a')
    pen=ImageDraw.Draw(grid)
    with sp.Popen(['ffmpeg','-v','error','-xerror','-i',str(temp),'-map','0:v:0','-vf',f'scale={w}:{h}','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],stdout=sp.PIPE) as proc:
        n=0;frozen=0;longest=0;black=[];prev=None
        while True:
            buf=proc.stdout.read(w*h*3)
            if not buf:break
            assert len(buf)==w*h*3
            a=np.frombuffer(buf,dtype='uint8')
            if np.mean(a)<12:black.append(n)
            if prev==buf:frozen+=1
            else:frozen=0
            longest=max(frozen,longest)
            prev=buf
            if n in picks:
                i=picks.index(n)
                rec=board['shots'][i]
                img=Image.frombytes('RGB',(w,h),buf)
                img.save(th/(rec['id']+'.jpg'),quality=92)
                x=(i%8)*w;y=(i//8)*(h+22)
                grid.paste(img,(x,y));pen.text((x+6,y+h+4),f"{i+1:02d}     {rec['start']:06.3f} s",fill='#ffdfac')
            n+=1
        assert proc.wait()==0 and n==2400 and not black
    grid.save(build/'preview_shots.jpg',quality=93)
    mono=sp.check_output(['ffmpeg','-v','error','-xerror','-i',str(temp),'-map','0:a:0','-ac','1','-ar','48000','-f','f32le','-'])
    wave=np.frombuffer(mono,dtype='<f4')
    assert 4800000<=len(wave)<=4801024 and np.isfinite(wave).all() and .01<np.max(np.abs(wave))<1
    stereo=sp.check_output(['ffmpeg','-v','error','-xerror','-i',str(temp),'-map','0:a:0','-ac','2','-ar','48000','-f','f32le','-'])
    channels=np.frombuffer(stereo,dtype='<f4').reshape(-1,2)
    assert len(channels)==len(wave) and np.max(np.abs(channels))<1
    report=dict(stereo_peak=float(np.max(np.abs(channels))),mono_peak=float(np.max(np.abs(wave))),file='preview.mp4',preview=True,frames=n,fps=24,duration=100,internal_render_resolution='1280 × 720',cadence=24,
        format='彩色二维动态分镜，非三维终片',dialogue=False,subtitles=False,codec=video['codec_name'],audio=aud['codec_name'],
        channels=2,sample_rate=48000,sound_cues=len(json.loads((build/'sound.json').read_text())['events']),
        max_consecutive_identical_thumbnails=longest,black_frames=black,shots=len(picks),chapters=len(chapters),
        visual_review='关键画格复看，动作可读性仍需首次观看者反馈',sha256=checksum(temp))
    temp.replace(root/'preview.mp4')
    store(build/'preview_review.json',report);store(root/'review.json',report)
    print(json.dumps(report,ensure_ascii=False))
    return report
def studio(board,r):
    nodes=[[s['id'],chapters[s['start']]] for s in board['shots'] if s['start'] in chapters]
    write_page(root,board,r,episode=5,chapters=nodes,scene='script_zh.txt')
    doc=(root/'studio.html').read_text()
    doc=doc.replace('Blender 工程 ↓','时间稿 ↓').replace('编辑拍摄参数','编辑分镜文字')
    doc=re.sub(r'<p>可修改片名、镜头说明.*?</p>','<p>可以修改镜头说明，导出本地 JSON 注释副本。放映中的预演保持原样。</p>',doc)
    doc=doc.replace('<body><main>','<body class="watch"><main>')
    doc=doc.replace('</style>', '''
    body.watch #now,body.watch aside,body.watch details,body.watch #acts,body.watch .layout small,body.watch .links{display:none}
    body.watch .layout{grid-template-columns:minmax(0,1fr);max-width:1100px;margin:auto}
    body.watch video{max-height:72vh;object-fit:contain}
    #switch{margin:0 0 16px;display:flex;flex-wrap:wrap;gap:10px}
    #switch button[aria-pressed=true]{background:#f4c675;color:#152c25}
    </style>''')
    doc=doc.replace('<div class="layout">','''<div id="switch"><button id="blind" aria-pressed="true">静音初看</button><button id="listen" aria-pressed="false">带声音重播</button><button id="detail" aria-pressed="false">逐镜审片</button></div><div class="layout">''')
    doc=doc.replace('<video id="screen"','<video muted id="screen"')
    doc=doc.replace('restore();\nshow(0);','''restore();
show(0);
const modes=['blind','listen','detail'];
modes.forEach(key=>$(key).onclick=()=>{
  modes.forEach(id=>$(id).setAttribute('aria-pressed',String(id===key)));
  document.body.classList.toggle('watch',key!=='detail');
  if(key==='detail'){video.pause();scrollToShot(buttons[current]);return;}
  $('loop').checked=false;video.muted=key==='blind';
  video.playbackRate=1;$('rate').value='1';seek(0);video.play().catch(()=>{});
});''')
    assert 'const modes=' in doc and 'Blender' not in doc
    for name in ('preview.html','studio.html'):(root/name).write_text(doc)
if __name__=='__main__':
    board=cfg()
    if '--page' in sys.argv:rep=json.loads((root/'review.json').read_text())
    else:
        package()
        rep=verify(board)
    studio(board,rep)
