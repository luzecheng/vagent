"""The stepping heights and cuts in the small photographer's second story."""
from math import pi,sin
from bisect import bisect_right
from pathlib import Path
import json
EDL=[
(0,'hoof','雨后，沉重的蹄子踩进水洼。两行蹄印旁留着一条银线。'),
(2.875,'bell','门铃响了，卷卷擦着镜头抬起头。'),
(4.5,'rise','视线越过蹄子、膝盖和长长的脖子。'),
(7.25,'welcome','吉吉甩甩耳朵，整好蓝领结。'),
(9.125,'extend','卷卷扶着三脚架，认真取景。'),
(10.375,'finder','腿，肚子，长脖子……'),
(14.125,'half','终于看到半张脸，吉吉却一个劲往下看。'),
(16.25,'hint','长颈鹿指了指地面。'),
(18.375,'idea','卷卷眯起左眼，想到了一个绝妙的办法。'),
(21,'seat','先垫一把圆凳，还是太低。'),
(22.875,'ladder','又来了一架木梯。'),
(24.75,'boxes','一只、两只、三只木箱！'),
(28.125,'anchor','啾啾拼命扶住摇晃的底座。'),
(29.75,'tower','广场上立起一座摄影高塔。'),
(31.625,'balance','卷卷屏住呼吸，尾巴努力保持平衡。'),
(33,'miss','刚对好焦，吉吉忽然低头。'),
(34,'sky','咔嚓，拍到一片蓝天。'),
(34.875,'crack','卷卷低头，脚下传来一声脆响。'),
(36,'fall','木箱飞散，卷卷抱紧相机。'),
(37.5,'leaves','扑通！落叶从天而降。'),
(39.625,'tiny','落叶下，系红领结的米洛向他挥手。'),
(41.625,'bend','吉吉缓缓俯身，脑袋来到米洛身旁。'),
(44,'friends','原来两位好朋友想一起拍照。'),
(45.25,'realize','卷卷看懂了她的眼神。'),
(46.25,'low','他小心地把相机放在地面。'),
(47.625,'cheek','吉吉轻轻偏过头，米洛挺起胸。'),
(49.875,'portrait','这次，两张笑脸都在画面里。'),
(52,'print','相片从相机里缓缓滑出。'),
(53.75,'memory','高个子和小个子，肩并肩。'),
(56,'climb','米洛看看照片，爬上一片叶子。'),
(57.75,'nod','卷卷十分认真地点点头。'),
(58.5,'millimeter','他轻轻调高相机，一毫米。'),
(59.25,'last','再来一张！')]
def plan():
    return dict(format='vagent.cinema.episode/1',title='卷卷照相馆 02 · 长颈鹿的半张脸',
      fps=24,duration=60,width=1280,height=720,samples=2,seed=27,
      asset_lock="5d3c4eb119fd6e6a67060cfb2d846e7ef4ba3c52582ed8ee2c6d693a0d7fc02b",
      light=dict(sun=13,sky=.56,fill=48,exposure=-.76),groom=dict(density=1,length=.0048,lay=.32),
      grade=dict(warmth=.045,bloom=.108,vignette=.086,grain=.68,droplets=0,seed=27,fps=24),
      shots=[dict(start=t,id=i,text=s) for t,i,s in EDL])
def cut(board,t):
    marks=board["shots"]
    i=bisect_right([x["start"] for x in marks],t)-1
    a=marks[i]["start"]
    b=marks[i+1]["start"] if i+1<len(marks) else board["duration"]
    return marks[i]["id"],(t-a)/(b-a)
if __name__=='__main__':
    import sys
    root=Path(sys.argv[1])
    (root/'animation.json').write_text(json.dumps(plan(),ensure_ascii=False,indent=2)+'\n')
    from vagent.qa.motion_review import prepare

    prepare(root)
    (root/'script_zh.txt').write_text('\n'.join(f'{t:06.3f}  {s}' for t,i,s in EDL))
