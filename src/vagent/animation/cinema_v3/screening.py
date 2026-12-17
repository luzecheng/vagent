"""Self-contained local viewer. Markers are in frames; no network or background tasks."""
from __future__ import annotations
import json
from html import escape


def write_page(root,board,report,*,filename="studio.html"):
    payload = {"board":board.model_dump(), "video":report["file"], "frames":report["frames"],
               "preview":report["preview"], "capture":report["internal_render_resolution"],
               "stats":report["rig"], "sync":report["max_abs_aac_shift_ms"]}
    text=json.dumps(payload, ensure_ascii=False).replace("<","\\u003c")
    page=PAGE.replace("__TITLE__",escape(board.title)).replace("__PAYLOAD__",text)
    tmp = root/".studio.html.tmp"
    tmp.write_text(page,encoding="utf-8")
    tmp.replace(root/filename)


PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__ · Vagent Cinema</title>
<style>
:root{color-scheme:dark;--ink:#f6edda;--dull:#abbdb8;--mint:#91d7ca;--gold:#ffc78b;--line:#334844}
*{box-sizing:border-box}body{margin:0;background:#0b1515;color:var(--ink);font:15px/1.6 system-ui,-apple-system,"PingFang SC",sans-serif}
main{width:min(1380px,94%);margin:auto;padding:18px 0 48px}header,nav,.flex{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{letter-spacing:.12em;padding:0 0 16px;border-bottom:1px solid var(--line);color:var(--mint);font-size:13px}
h1{font-size:clamp(25px,3vw,42px);margin:19px 0 20px;letter-spacing:-.04em}
a{color:var(--mint);text-decoration:none}a:hover{text-decoration:underline}
b{color:var(--gold)}small,footer{color:var(--dull);font-size:13px}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(285px,28%);gap:24px;align-items:start}
video{width:100%;display:block;border-radius:10px;aspect-ratio:16/9;background:black;object-fit:contain}
aside{background:#132221;border-radius:12px;padding:18px}h2{font-size:18px;margin:0 0 10px}
button,select,input{font:inherit;color:inherit;accent-color:var(--gold)}button,select{cursor:pointer;background:#20332f;border:1px solid #39504b;border-radius:8px;padding:7px 13px}
button:hover,button:focus-visible,button.active{background:#304943;border-color:var(--mint)}
aside button{display:block;width:100%;text-align:left;border-color:transparent;background:transparent;border-bottom:1px solid var(--line);padding:11px 9px;font-size:14px}
aside button b{display:block;font:13px/1.7 ui-monospace,monospace;letter-spacing:.04em}
nav{padding:12px 0}nav output{color:var(--gold);font:15px ui-monospace,monospace}
#seek{width:100%;margin:14px 0 0}
table{border-collapse:collapse;width:100%;margin:18px 0 6px}td{padding:10px 0;border-top:1px solid var(--line);font-size:14px}
td:nth-child(2){text-align:right;color:var(--mint);font-variant-numeric:tabular-nums}
details{border:1px solid var(--line);padding:16px;border-radius:10px;margin-top:18px}
summary{cursor:pointer;font-weight:650}p{color:var(--dull)}
textarea{width:100%;height:270px;font:14px/1.6 ui-monospace,monospace;background:#081010;color:#dce8e3;border:1px solid var(--line);border-radius:8px;padding:15px}
footer{margin-top:22px}#save{background:var(--gold);color:#142521;font-weight:700}
@media(max-width:850px){.layout{grid-template-columns:1fr;gap:10px}main{width:93%}button,select{padding:6px 9px}nav{gap:5px}}
</style></head>
<body><main>
<header><strong>VAGENT　/　CINEMA　3.0</strong><span id="meta"></span></header>
<div class="flex"><h1>__TITLE__</h1><a id="movie">直接播放 MP4 ↗</a></div>
<div class="layout"><section><video id="screen" controls playsinline preload="metadata"></video>
<input type="range" min="0" step="1" value="0" id="seek" aria-label="画面帧">
<nav><div><button id="prev">← 上一帧</button> <button id="next">下一帧 →</button></div>
<output id="pos"></output>
<select id="rate" aria-label="速度"><option value=".25">0.25 ×</option><option value=".5">0.5 ×</option><option selected value="1">1 ×</option></select>
<label><input type="checkbox" id="loop"> 循环</label></nav>
<div class="flex"><small>方向键逐帧 · 空格播放 / 暂停</small><span id="files"></span></div></section>
<aside><h2>镜头节拍</h2><div id="beats"></div>
<table id="stats"></table><small>握点和脚垫按三维坐标测量。表情、接触观感与倒影清晰度请结合画面判断。</small></aside></div>
<details><summary>编辑工程参数</summary>
<p>此处修改只影响导出的副本。在工程外保存原参数后，将新文件放入工程目录替换 animation.json。调整 grade 可用 compose 重新合成，场景与动作改动需要重新渲染。</p>
<textarea spellcheck="false" id="editor" aria-label="配置 JSON"></textarea>
<div class="flex"><small id="message"></small><button id="save">导出 animation.json</button></div></details>
<footer>本地原创短片 · Blender Cycles / AgX · 立体声拟音合成 · 无对白</footer>
</main><script>
const data=__PAYLOAD__;
const B=data.board,$=id=>document.getElementById(id),v=$('screen'),F=B.fps,last=data.frames-1;
const prefix=data.preview?'build/preview_':'';
v.poster=data.preview?'build/preview_cover.jpg':'build/cover.jpg';
v.src=$('movie').href=data.video;
$('meta').textContent=[data.preview?'预览':'成片',data.capture,F+' FPS',data.frames+' 帧'].join('　·　');
for(const [path,label] of [[prefix+'shots.jpg','看分镜'],[prefix+'review.json','验收报告'],['AfterRain.blend','Blender 工程']]){
 const a=document.createElement('a');a.href=path;a.textContent=label;$('files').append(a,'　');
}
const marks=B.shots.map(s=>Math.round(s.start*F)),buttons=[];
function show(i){
 $('seek').value=i;
 $('pos').textContent='F'+String(i).padStart(3,'0')+' / '+last+'   '+(i/F).toFixed(2)+' s';
 buttons.forEach((button,k)=>button.classList.toggle('active',i>=marks[k]&&i<(marks[k+1]??last+1)));
}
function seek(i){v.pause();i=Math.min(last,Math.max(0,i));v.currentTime=(i+.1)/F;show(i)}
B.shots.forEach((s,k)=>{
 const button=document.createElement('button'),label=document.createElement('b');
 label.textContent='F'+String(marks[k]).padStart(3,'0')+'    '+s.start.toFixed(2)+' s';
 button.append(label,s.text);button.onclick=()=>seek(marks[k]);buttons.push(button);$('beats').append(button);
});
$('seek').max=last;$('seek').oninput=e=>seek(+e.target.value);
$('rate').onchange=e=>v.playbackRate=+e.target.value;$('loop').onchange=e=>v.loop=e.target.checked;
$('prev').onclick=()=>seek(+$('seek').value-1);$('next').onclick=()=>seek(+$('seek').value+1);
v.ontimeupdate=()=>show(Math.min(last,Math.floor(v.currentTime*F+.001)));
document.addEventListener('keydown',e=>{
 if(e.target.matches('textarea,select,input,button,video,summary'))return;
 if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();seek(+$('seek').value+(e.key==='ArrowLeft'?-1:1))}
 if(e.key===' '){e.preventDefault();v.paused?v.play():v.pause()}
});
for(const [label,val] of [['触水帧','F'+data.stats.lowest_tail_frame],['落脚最大位移',data.stats.max_planted_drift_mm.toFixed(3)+' mm'],['握点最大误差',data.stats.max_grip_target_error_mm.toFixed(3)+' mm'],['音轨偏移',data.sync.toFixed(3)+' ms']]){
 const row=$('stats').insertRow();row.insertCell().textContent=label;row.insertCell().textContent=val;
}
$('editor').value=JSON.stringify(B,null,2);
$('save').onclick=()=>{
 try {
  const cfg=JSON.parse($('editor').value);
  if(cfg.format!==B.format)throw Error('请保留工程格式');
  const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(cfg,null,2)],{type:'application/json'}));
  link.download='animation.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);
  $('message').textContent='已请求下载副本。参数范围将在本地渲染前校验。';
 }catch(err){$('message').textContent=err.message}
};
show(0);
</script></body></html>"""
