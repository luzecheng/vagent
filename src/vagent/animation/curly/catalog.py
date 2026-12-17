"""Write the pilot's browsable and portable offline collection catalogue."""
import html
import json
from pathlib import Path


NAMES = {
    "lift":"举梳拨弦", "stroke_1":"第一梳 · 轻扫", "stroke_2":"第二梳 · 压平",
    "accent":"梳齿重音", "release":"收梳木琴", "curl_pop":"卷毛回弹", "brow":"眉毛弹起",
    "head_tilt":"啾啾歪头", "double_take":"低头看梳子", "wing_1":"扑翅 ①", "wing_2":"扑翅 ②",
    "wing_3":"扑翅 ③", "answer":"啾啾回应", "deadpan":"卷卷愣住",
}


def build(folder: Path):
    def read(name):
        return json.loads((folder/name).read_text(encoding='utf8'))
    score = read("build/sound.json")
    clips = score["cues"]
    full = score.get('duration') == 60
    edit = 'Curly-S01E01.blend' if full else 'CurlySlice.blend'
    timing = '60 秒正片' if full else '9 秒样片'
    stills = '正片二十帧' if full else '样片十二帧'
    actions = '梳毛、水珠、尾巴回弹、合影和相纸翘角' if full else '两次梳理、回弹和震惊'
    groups = read("assets/collections.json")
    episodes = read("season.json")["episodes"] if (folder/"season.json").is_file() else []
    art = "source/卷尾松鼠摄影师与螺旋羽毛小鸭.png"
    artlink = (f'<figure><a href="{art}"><img src="{art}" alt="松鼠、小鸭与道具设计图"></a><figcaption>原始角色与道具设计　·　点击放大</figcaption></figure>'
               if (folder/art).is_file() else "")
    quote = html.escape
    objects = "".join(f'<li><div><b>{quote(key)}</b><small>{quote(groups[key]["name"])}</small></div>'
                      f'<code>{quote(groups[key]["roots"][0])}</code></li>'
                      for key in ("Curly","Pip","Comb","InstantCamera","Stool","Studio","ShotCamera"))
    buttons = "".join(
        f'<button data-src="{quote(c["asset"])}" aria-pressed="false">'
        f'<span>{i+1:02d}　{quote(c.get("label") or NAMES[c["name"]])}</span><small>{c["start"]:.2f} s</small></button>'
        for i,c in enumerate(clips))
    rows = "".join(f'<li><div><b>{int(e["id"]):02d}　{quote(e["title"])}</b>'
                   f'<small>{quote(e["gag"])}</small></div><code>{quote(e["status"])}</code></li>' for e in episodes)
    body = f'''<header><span>CURLY’S PHOTO STUDIO　/　01</span><a href="studio.html">返回审片页 ↗</a></header>
    <main><h1>卷卷照相馆</h1><p>第一季　·　角色、道具与拟音</p>
    <article><section><h2>可复用的三维资产</h2><p>在 Blender 里选择「文件 → 追加」，打开资产库中的 Collection，按下列名称导入。每个集合都已解除与其他集合的父子关系，保留材质与造型。</p>
    <nav><a href="assets/CurlyStudio.blend" download>↓ 资产库</a> <a href="{edit}" download>↓ 带动作的工程</a></nav>
    <ul>{objects}</ul></section><aside>{artlink}
    <h2>试播集的动作</h2><p>打开带动作的工程，按时间标记查看{actions}。啾啾的金色羽毛在 Pip_Curl_Feather 上，形态键 Yield 控制弯曲，Smooth 控制压平。</p>
    <p>资产库里的红梳可以单独交给啾啾。卷卷的握点是 Curly_Comb_Socket，梳齿中心是 Comb_Teeth_Center。</p>
    <a href="shots.jpg">查看{stills} ↗</a></aside></article>
    <section><h2>拟音与配乐</h2><p>点击试听单个声音。时间取自 {timing}。单音是 48 kHz 的单声道干声，混音包含声像、响度和房间反射。</p>
    <audio id="player" controls preload="none" src="build/mix.wav"></audio>
    <div class="sounds">{buttons}</div>
    <nav><a href="build/mix.wav" download>↓ 立体声混音</a><a href="build/sound.json" download>↓ 音效时间表</a></nav></section>
    {('<section><h2>第一季选题</h2><ul>'+rows+'</ul></section>') if rows else ''}
    </main>'''
    page = folder/'assets.html'
    page.write_text(HEAD+body+SCRIPT,encoding="utf8")
    return page


HEAD="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>卷卷照相馆 · 资产库</title><style>
*{box-sizing:border-box}body{background:#f6f0e3;color:#113e39;font:16px/1.65 system-ui,"PingFang SC",sans-serif;margin:auto;width:min(92vw,1030px)}
header,li,button{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{font-size:14px;padding:24px 0;border-bottom:1px solid #bfc8b8;font-weight:650}
main{padding:26px 0 60px}header span{letter-spacing:.11em}a{color:#9c3d18;text-underline-offset:4px}
h1{font:700 clamp(36px,6vw,60px)/1.25 'Songti SC',serif;margin:0}h2{font-size:22px;margin:0 0 12px}
p{margin:8px 0 15px}article{display:grid;grid-template-columns:1.15fr 1fr;gap:18px}
section,aside{min-width:0;padding:24px;background:#fffdf7;border-radius:18px;margin:0 0 18px}
figure,ul{margin:0;padding:0}figure{margin-bottom:20px}img,audio{width:100%;border-radius:12px}
li{padding:12px 0;border-bottom:1px solid #eee7d8;flex-wrap:wrap}li:last-child{border:0}
small,figcaption,code{display:block;color:#53645e;font-size:14px}code{font-size:12px;color:#9c3d18}
nav{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}nav a{background:#174842;color:#fff;padding:8px 14px;text-decoration:none;border-radius:10px}
.sounds{display:grid;grid-template-columns:repeat(auto-fit,minmax(242px,1fr));gap:8px;margin:12px 0}
button{font:inherit;font-size:15px;cursor:pointer;background:#f9f3e8;border:1px solid #ece1cd;color:#173b32;padding:12px;border-radius:10px}
button:hover,button[aria-pressed=true]{background:#ffcf68}button small{font-variant-numeric:tabular-nums}
@media(max-width:820px){article{display:block}section,aside{padding:16px}header{font-size:12px;flex-wrap:wrap}}
</style>"""
SCRIPT="""<script>
const audio=document.querySelector('audio'),keys=document.querySelectorAll('button');
function off(){for(const k of keys) k.setAttribute('aria-pressed','false')}
for(const k of keys)k.onclick=()=>{off();k.setAttribute('aria-pressed','true');audio.src=k.dataset.src;audio.play().catch(off)}
audio.onended=off;
</script></html>"""
