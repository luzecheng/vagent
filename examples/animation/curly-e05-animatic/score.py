"""Curly E05 cue track. Entirely original, deterministic local synthesis at 48 kHz.
All times use absolute picture seconds. Rerun with .venv/bin/python from vagent.
"""
from pathlib import Path
import json
import wave
import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parent / 'build'
SR = 48000
DURATION = 100
TAU = 2*np.pi
sin = np.sin


def time(n):
    return np.arange(round(SR*n))/SR


def shape(t, values):
    return np.interp(t,np.linspace(0,t[-1],len(values)),values)


def freq(x):
    return TAU*np.cumsum(x)/SR


def env(t,attack=.01,release=.05):
    return np.minimum(np.minimum(t/attack,(t[-1]-t)/release),1).clip(0,1)


def windnoise(t,lo,hi):
    z=signal.sosfilt(signal.butter(2,(lo,hi),fs=SR,btype='bandpass',output='sos'),
                     rng.standard_normal(len(t)))
    return z/(np.std(z)*2.7)


def post(at,x,gain,pan=0):
    start=round(at*SR)
    n=min(len(x),SR*DURATION-start)
    assert start>=0 and n>0
    pos=np.asarray(pan)
    if pos.ndim>0: pos=pos[:n]
    mix[start:start+n,0]+=x[:n]*gain*np.sqrt(.5-.5*pos)
    mix[start:start+n,1]+=x[:n]*gain*np.sqrt(.5+.5*pos)


def cue(at,label):
    notes.append(dict(time=round(at,6),frame=round(at*24),sample=round(at*SR),event=label))


def slide(at,dur,values,g=.16,p=0,wobble=0):
    t=time(dur)
    a=freq(shape(t,values)*(1+wobble*sin(TAU*11*t)))
    x=sin(a)+.18*sin(a*2)+.12*sin(a*3)
    post(at,x*env(t,dur*.16,dur*.35),g,p)


def hiss(at,dur,lo=260,hi=3200,g=.09,p=0):
    t=time(dur)
    post(at,windnoise(t,lo,hi)*env(t,dur*.07,dur*.25),g,p)


def swish(at,dur=.22,g=.23,d=1):
    t=time(dur)
    a=sin(np.pi*t/t[-1])**2
    b=windnoise(t,140,1520)+.49*windnoise(t,1200,4300)
    post(at,(b+.28*sin(freq(265+200*a)))*a,g,d*(t/dur-.5))


def hit(at,hz=178,g=.35,p=0,dur=.16):
    t=time(dur)
    a=freq(hz*(1+1.72*np.exp(-t*150)))
    tap=windnoise(t,370,3800)*np.exp(-t*92)
    body=(sin(a)+.42*sin(1.48*a)+.21*sin(2.57*a))*np.exp(-5*t/dur)
    post(at,(tap+body)*env(t,.0018,.01),g,p)


def pop(at,g=.34,p=0):
    t=time(.145)
    a=freq(272+800*np.exp(-t*65)-116*np.exp(-t*1200))
    post(at,(sin(a)+.15*sin(a*2))*env(t,.003,.01)*np.exp(-t*29),g,p)
    hit(at+.01,136,g*.43,p,.083)


def bell(at,hz,g=.2,p=0,dur=.74):
    t=time(dur)
    x=sum(a*sin(TAU*t*hz*r)*np.exp(-b*t/dur) for a,r,b in
          [(1,1,4),(.35,2.015,5),(.15,2.63,7),(.085,4.06,13)])
    post(at,x*env(t,.0012,.015),g,p)
    hit(at,490,g*.5,p,.065)


def lock(at,second,label):
    for i,m in enumerate((at,second)):
        cue(m,'瞄准 · '+label+' '+str(i+1))
        swish(m-.088,.086,.072)
        hit(m,500+i*120,.27,.22*(i*2-1),.054)
        hit(m+.028,263,.19,0,.066)
        bell(m+.012,[798,1094][i],.068,0,.13)


def shutter(at):
    cue(at,'机械快门')
    for dt,f,g in [(0,257,.32),(.027,184,.22),(.097,439,.245),(.145,155,.23)]:
        hit(at+dt,f,g,dur=.075)
    hiss(at,.073,1350,5030,.21)
    hiss(at+.098,.081,1350,4850,.26)
    bell(at+.02,1108,.115,-.1,.54)


def tongue(at,end,p):
    cue(at,'弹舌')
    swish(at,end-at,.32,p)
    slide(at,end-at,[432,912,580,210],.2)
    cue(end,'吸附')
    pop(end,.46,.35*p)
    slide(end+.015,.112,[720,465,292],.106,.35*p)


def buzz(at,dur,f=210,g=.08,p=0):
    t=time(dur)
    speed=f*(1+.09*sin(37*t)+.12*sin(13*t)+.15*sin(2.9*t))
    a=freq(speed)
    x=sum(sin(a*i)/i**.9 for i in range(1,9))+.22*windnoise(t,500,1250)
    post(at,x*env(t,.046,.09)*(.82+.18*sin(79*t)),g,p+.16*sin(8*t))


def stretch(at,dur,start=214,stop=670):
    cue(at,'橡皮筋拉伸')
    slide(at,dur,[start,start*1.15,stop*.7,stop],.095,0,.069)
    hiss(at,dur,700,1780,.064)


def wind(at,dur,g,curve):
    t=time(dur)
    v=shape(t,curve)*env(t,.12,.08)
    for p in [-.65,.65]:
        x=windnoise(t,85,600)+.42*windnoise(t,800,2450)
        post(at,x*v,g,p)


def fan(at,dur,curve):
    t=time(dur)
    v=shape(t,curve)
    a=freq(5.5+9*v)
    x=(.42+.58*sin(a)**2)*windnoise(t,158,965)
    x+=.36*sin(a*8)*(.64+.36*sin(a*2.5))+.21*sin(a*16)
    post(at,x*env(t,.12,.11)*v,.20,.16*sin(.48*a))


def pluck(at,n,velocity=1,dur=.39,p=0):
    f=440*2**((n-69)/12)
    t=time(dur)
    a=freq(f*(1+.021*np.exp(-t*96)+.001*sin(TAU*6*t)))
    x=sum(vol*sin(a*r)*np.exp(-t*b/dur) for r,vol,b in [
        (1,.85,4.3),(2.002,.48,5),(3.005,.34,7.8),(4.02,.094,12),(5.05,.073,18)])
    x+=.1*windnoise(t,800,3200)*np.exp(-t*150)
    post(at,x*env(t,.003,.03),.117*velocity,p)


def phrase(t,step,pattern,velocity=.8):
    for idx,note in enumerate(pattern):
        if note is None: continue
        for i,n in enumerate(note if isinstance(note,tuple) else [note]):
            bass=n<53
            pluck(t+step*idx+i*.013,n,velocity*(1.24 if bass else .84),
                  min(step*2.1,.65) if bass else min(step*1.6,.49),-.27 if bass else .22)


def strings():
    cue(.03,'主题 · 小跑')
    motif=[(43,71),None,74,67,69,71,(50,66),None]
    phrase(.03,.24,motif,.95)
    phrase(2.64,.23,[43,None,(59,62),None,50])
    phrase(4.19,.108,[69,71,74,76],.67)
    phrase(5.16,.11,[76,74,71,69,None,71,67],.65)
    phrase(6.58,.215,[50,62,(66,69)])
    phrase(10.16,.29,[45,64,None,45],.68)
    phrase(11.47,.24,[52,None,64,None,57,None,72],.59)
    cue(14.31,'追赶 · 断奏')
    phrase(14.31,.185,[47,None,66,69,71,74,73,76,74,71,69,66,47,None,(62,66),None,47,None,54],.84)
    phrase(19.31,.17,[62,59,57,54,None,None,50,52,55,57,59,61,65],.7)
    phrase(21.78,.33,[42,None,(57,61),None,42,47,None,54],.68)
    phrase(25.85,.178,[50,59,62,68,None,50,56,62],.75)
    cue(31.34,'三圈 · 回旋')
    for a in (31.34,37.34):
        phrase(a,.22,[43,59,62,67,50,(60,64),None,47,62,66,69,71],.77)
    phrase(35.32,.26,[38,None,(62,66),None,45],.63)
    phrase(42.7,.22,[43,None,46,47,48,50,None,54],.7)
    phrase(45.16,.28,[46,58,None,64,None,58,None,(57,62)],.76)
    phrase(49.4,.21,[(37,49),(38,50),(39,51),(40,52)],.82)
    cue(54.78,'羽毛 · 上行')
    phrase(54.78,.24,[64,None,67,71,74,None,79],.56)
    phrase(56.51,.28,[(43,59,67),None,None,50,59,None,67,71,74,None,79,None,50],.84)
    phrase(62.75,.33,[55,59,None,62,67,None,None,54,59,62,None,66,69],.67)
    phrase(68.32,.26,[(43,59,62),None,67,None,50,62],.75)
    phrase(70.69,.195,[40,52,54,55,58,59,61,63,66,67,69,71,72,74],.68)
    cue(77.34,'证件照 · 小跑再现')
    phrase(77.34,.25,motif,.72)
    phrase(81.22,.22,[52,59,64,None,(59,66),None,47,None,50,54,57],.7)
    phrase(85.77,.29,[(43,59,67),None,71,None,74,71,76,74,(48,72),None,67,64,None,62,59],.84)
    phrase(93.99,.201,[43,55,59,62,(50,66),69,71,None,47,57,61,(50,66),None,62,71,69],.67)
    phrase(97.52,.23,[43,None,50,None,59],.67)


def first():
    cue(.5,'背景布滑下')
    swish(.51,.67,.119)
    hit(1.21,139,.17)
    slide(1.22,.64,[425,596,690,1031],.057,.2,.04)
    shutter(2.08333333333)
    cue(2.27,'出片')
    hiss(2.26,.52,490,2940,.165)
    hit(2.804,202,.16)
    for t in (3.76,4.8):
        cue(t,'擦黑点')
        swish(t,.276,.16,-1 if t<4 else 1)
        for i in range(5):hit(t+.39+i*.085,670+(i%2)*128,.076,0,.04)
    cue(6,'飞上鼻尖')
    buzz(6,.71,226,.083,-.21)
    hit(6.69,362,.142)
    lock(7.69,8.205,'鼻子')
    buzz(8.67,.39,287,.07,-.09)
    tongue(8.75,8.93,-1)
    stretch(9.25,.83)
    buzz(9.44,1.66,194,.056,.12)
    cue(11.24,'跳板')
    hit(11.244,152,.19)
    slide(11.26,.38,[144,354,326,208],.145,0,.09)
    hit(11.945,117,.22)
    slide(12.32,.77,[183,151,290,564,796],.126)
    buzz(12.53,.6,239,.063,.16)
    cue(13.25,'鼻子回弹')
    pop(13.25,.32)
    hit(13.412,131,.39)
    hiss(13.41,.074,720,3100,.24)
    slide(13.54,.24,[182,250,670,491],.159,-.27)
    hit(15.1,217,.31)
    buzz(14.28,2.94,222,.072,.19)
    for n,t in enumerate((15.52,16.0,16.49)):
        cue(t,'挥网')
        swish(t,.375,.276,1 if n%2==0 else -1)
    for i in range(5):hit(17.05+.16*i,209+16*i,.146,-.3,.1)
    swish(18.763,.28,.23)
    cue(19.035,'网沿挂钩')
    hit(19.035,291,.287)
    bell(19.04,711,.117,.05,.35)
    buzz(19.049,.493,269,.08)
    slide(19.07,.672,[603,629,518,271,170],.114,-.26,.067)
    for t in (19.78,20.139):swish(t,.149,.139)
    cue(20.45,'翻进网兜')
    swish(20.45,.66,.19)
    hit(21.205,109,.35)
    hiss(21.145,.412,540,2274,.21)
    slide(21.25,.596,[125,256,197,183,230,155],.107,-.29,.09)
    buzz(22.064,.83,228,.074,.06)
    hit(22.907,389,.112)
    lock(24.81,25.875,'红球')
    buzz(26.45,.59,252,.068)
    tongue(26.61,26.90,-1)
    stretch(27.18,1.29,186,395)
    cue(28.58,'轻托 · 留白')
    buzz(29.01,.75,241,.036,.12)
    cue(30.75,'开关')
    hit(30.75,636,.38,0,.064)
    hit(30.791,207,.30,0,.085)


def turns():
    cue(31.25,'吊扇启动')
    hit(31.25,121,.23)
    pop(31.39,.23,.22)
    fan(31.275,12.5,[.08,.36,.57,.44,.24,.51,.4,.55,.21,.28])
    swish(32.42,.62,.19)
    hit(33.9,260,.15,.2)
    cue(34.04,'布谷')
    slide(34.02,.17,[797,861,870,848],.17,.29)
    slide(34.2,.246,[683,673,653],.15,.29)
    hit(34.102,314,.327)
    stretch(34.16,.67,312,661)
    pop(35.003,.32,-.04)
    swish(34.98,.18,.26,-1)
    hit(35.305,96,.287,-.43,.28)
    for at in (35.95,42.454):
        cue(at,'铜螺丝')
        bell(at,1360,.208,.17)
        bell(at+.062,1040,.093,.24,.26)
    hiss(36.63,.45,232,1237,.121)
    swish(38.2,.75,.197)
    swish(39.53,.61,.17)
    cue(40.04,'半声布谷')
    slide(40.006,.126,[797,871,955],.179,.31)
    hit(40.125,108,.525,0,.33)
    hiss(40.11,.104,240,2300,.21)
    slide(40.195,.37,[330,201,171,146],.195,0,.1)
    cue(41.14,'弯嘴学鸭叫')
    t=time(.337)
    a=freq(shape(t,[280,365,433,474,407,318,307])*(1+.025*sin(97*t)))
    x=sum(.91**i*sin(a*i) for i in range(1,7))
    post(41.14,np.tanh(x)*env(t,.018,.067),.234,.16)
    hit(41.94,464,.119)
    for i in range(4):hit(43.0+.11*i,288+i*40,.098,.2,.061)
    cue(43.54,'拖软垫')
    hiss(43.54,.99,210,1761,.152)
    hit(43.99,177,.289,.25)
    cue(44.09,'钟门上紧发条')
    for i in range(10):
        hit(44.09+i*.175-i*i*.0048,340+36*i,.154,.225,.066)
    slide(45.29,.436,[468,334,307],.084,.14,.051)
    cue(45.94,'拉紧拳套')
    hiss(45.943,.53,690,3767,.112)
    slide(45.96,.52,[363,518,660,580],.099,.2,.018)
    hit(46.49,150,.225)
    swish(46.49,.37,.135,-1)
    for at,f in [(47.35,659),(47.535,782),(47.852,880),(48.06,797)]:
        slide(at,.24,[.93*f,f,f,f*.98],.079,-.16,.012)
    for at in (47.962,48.64):
        cue(at,'拍屁股')
        hit(at,176,.312,-.07,.14)
        hiss(at,.09,430,3215,.158,-.06)
    cue(49.71,'瞳孔里一片红')
    slide(49.72,.47,[273,441,826,935],.087)
    swish(50.468,.237,.37,-1)
    cue(50.625,'上勾拳')
    hit(50.625,69,.54,.025,.445)
    hit(50.64,163,.278,-.1,.202)
    hiss(50.624,.245,107,2315,.29)
    cue(51.35,'最后一颗螺丝落在软垫上')
    hit(51.35,169,.172)
    bell(51.38,1309,.071,.1,.3)
    hiss(51.33,.24,224,1680,.116)
    cue(52.28,'举垫等待 · 留白')
    for i in range(4):hit(53.593+.086*i,185+35*i,.046,0,.053)
    hiss(54.155,.49,410,1430,.06)
    slide(54.861,1.14,[578,589,670,814,1078],.029,.38,.013)


def sky():
    cue(56.5,'吊扇升空')
    fan(56.498,3.85,[.82,.79,.64,.5,.46,.64,.31,.23])
    wind(56.54,5.32,.09,[.22,.37,.61,.96,.44,.23,.12])
    lock(61.11,61.63,'救援')
    hit(62.014,191,.25)
    wind(62.421,4.91,.082,[.07,.81,.52,.25,.22,.47])
    bell(64.31,1046,.076,.1,.35)
    cue(65.204,'主动伸出鼻子')
    slide(65.26,.614,[215,386,434],.083)
    slide(66.43,.68,[387,470,577,624],.102,0,.037)
    tongue(67.50,67.821,1)
    fan(68.012,5.919,[.21,.44,.32,.4,.59,.71,.5])
    stretch(69.79,1.84,179,523)
    for i in range(5): hit(71.5+.153*i,232+i*9,.11,-.3,.105)
    hiss(72.3,.188,580,2414,.12)
    slide(73.12,.59,[178,229,366,756],.131,.22,.05)
    cue(73.755,'拔出网兜')
    pop(73.755,.51)
    hit(73.772,84,.355,0,.284)
    slide(73.806,.401,[526,711,943],.12,.24)
    cue(74.25,'垂直俯冲')
    wind(74.18,2.82,.36,[.02,.27,.44,.49,.65,.81,.99,1])
    t=time(2.726)
    a=freq(shape(t,[1162,714,456,341,196,129])*(1+.014*sin(TAU*13*t)))
    post(74.255,sin(a)*env(t,.18,.07),.102,.2*sin(5*t))
    cue(77,'静场')


def finale():
    buzz(77.104,.734,230,.037,.04)
    hiss(77.956,.244,936,3122,.092)
    bell(79.094,1319,.086,.03,.296)
    swish(79.491,.271,.24)
    cue(79.75,'撞成一团')
    hit(79.75,112,.453,.08,.282)
    hiss(79.748,.135,380,2265,.211)
    shutter(80.0)
    hiss(80.273,.607,311,2966,.142)
    for at in (80.706,80.873):hit(at,185,.155,-.2)
    hiss(81.27,.463,586,2873,.097)
    buzz(81.92,.665,214,.063)
    swish(82.661,.41,.23)
    swish(83.769,.234,.272)
    cue(84,'硬币')
    bell(84,984,.325,dur=1.31)
    bell(84.038,1244,.144,.15,.852)
    hiss(85.552,.293,530,3160,.142)
    cue(85.75,'翻开照片')
    bell(85.766,1318,.116,.16,1.35)
    bell(85.906,1568,.077,.08,1.12)
    hiss(88.859,.518,143,1884,.151)
    buzz(88.924,1.556,265,.066,.4)
    cue(90.5,'熟悉的轰鸣')
    fan(90.5,2.567,[.09,.72,.88,.59,.21])
    for i in range(5):
        buzz(91.05+.081*i,5.288-.081*i,168+i*17,.021,.25*i-.5)
    swish(92.571,.421,.226)
    for at,pan in [(92.98,-.22),(93.566,.26)]:bell(at,986,.136,pan,.56)
    cue(94.006,'队伍')
    swish(94.006,.886,.131)
    for i in range(8):
        hit(95.42+.058*i,198+18*i,.115,i*.12-.48,.082)
    cue(96.51,'餐巾')
    hiss(96.51,.342,320,3920,.183)
    hit(96.695,216,.168,0,.095)
    hiss(97.07,.53,629,2696,.109)
    hiss(97.966,.391,361,2202,.095)
    lock(98.75,99.184,'门口')
    cue(99.611,'捂鼻')
    hit(99.611,154,.367)
    hiss(99.611,.073,400,2455,.235)
    pluck(99.63,43,1.6,.35)
    pluck(99.65,55,1.09,.332)


def build():
    global rng,mix,notes
    rng=np.random.default_rng(1361)
    mix=np.zeros((SR*DURATION,2),np.float32)
    notes=[]
    strings()
    first()
    turns()
    sky()
    finale()
    # Early returns only, so the held silences do not get masked.
    for delay,amt in [(.061,.068),(.037,.082),(.021,.052)]:
        i=int(delay*SR)
        mix[i:]+=mix[:-i,::-1]*amt
    mix[:]=signal.sosfilt(signal.butter(2,38,btype='high',fs=SR,output='sos'),mix,axis=0)
    # Leave headroom for the AAC delivery encode and limit saturated transients.
    mix[:]=.814*np.tanh(mix*2.25)
    mix[-1200:]*=np.linspace(1,0,1200).reshape(-1,1)
    pcm=np.rint(mix*32767).astype('<i2')
    ROOT.mkdir(exist_ok=True)
    wav=ROOT/'mix.wav'
    with wave.open(str(wav),'wb') as out:
        out.setparams((2,2,SR,len(pcm),'NONE','not compressed'))
        out.writeframes(pcm.tobytes())
    db=lambda a:round(float(20*np.log10(a)),2)
    info=dict(episode=5,kind='无对白分镜预演 · 原创合成拟音与拨奏',fps=24,rate=SR,channels=2,
              duration=DURATION,samples=len(pcm),peak_dbfs=db(abs(mix).max()),
              rms_dbfs=db(np.sqrt((mix**2).mean())),events=sorted(notes,key=lambda x:x['sample']))
    (ROOT/'sound.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
    print(wav,info['samples'],info['peak_dbfs'],info['rms_dbfs'],len(notes))


if __name__=='__main__':
    build()
