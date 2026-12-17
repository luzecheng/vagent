"""Offline shot navigator and editable shooting board for Curly's second episode."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Shot(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    start: float = Field(ge=0, allow_inf_nan=False)
    text: str


class ScreenBoard(BaseModel):
    """Validate only the fields used for playback. Keep the full production JSON intact."""

    format: Literal["vagent.cinema.episode/1"]
    title: str
    duration: float = Field(gt=0, allow_inf_nan=False)
    fps: int = Field(gt=0)
    shots: list[Shot] = Field(min_length=1)

    @property
    def lang(self):
        return "zh"

    @property
    def marks(self):
        return [round(shot.start * self.fps) for shot in self.shots]

    @model_validator(mode="after")
    def validate_order(self):
        marks = self.marks
        if marks[0] or marks != sorted(set(marks)) or marks[-1] >= round(self.duration * self.fps):
            raise ValueError("Expected ordered shot marks within the film, starting at frame zero")
        return self


def write_page(root: Path, board: dict, report: dict, *, episode=2, chapters=None, scene="HalfFace.blend") -> Path:
    info = ScreenBoard.model_validate(board)
    preview = report["preview"]
    name = "preview.mp4" if preview else "animation_zh.mp4"
    if report["file"] != name or info.fps != report["fps"] or round(info.duration * info.fps) != report["frames"]:
        raise ValueError("Movie and shot board disagree")
    meta = {key: report[key] for key in ("file", "preview", "frames", "internal_render_resolution")}
    prefix = "build/preview_" if preview else ""
    meta.update(cover="build/preview_cover.jpg" if preview else "build/cover.jpg",
                sheet=prefix + "shots.jpg", review=prefix + "review.json")
    if chapters is not None:
        meta["chapters"] = chapters
    data = json.dumps({"board": board, "marks": info.marks, **meta}, ensure_ascii=False, allow_nan=False)
    # Insert the raw JSON only in a JS expression. Never construct markup from user edits.
    template = PAGE.replace("第 02 集", f"第 {int(episode):02d} 集").replace("HalfFace.blend", escape(scene))
    head, tail = template.split("__DATA__")
    text = head.replace("__TITLE__", escape(info.title)) + data.replace("<", "\\u003c") + tail
    target = root / ("preview.html" if preview else "studio.html")
    files = [target]
    if preview and not ((root / "animation_zh.mp4").is_file() and (root / "rendered.json").is_file()):
        files.append(root / "studio.html")
    for file in files:
        with NamedTemporaryFile("w", encoding="utf-8", dir=root, delete=False) as tmp:
            tmp.write(text)
        Path(tmp.name).replace(file)
    return target


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; media-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>__TITLE__ · Vagent Cinema</title>
<style>
:root{color-scheme:dark;--ink:#f9f2e3;--still:#a7bcb4;--mint:#98d8c3;--gold:#ffca85;--line:#344946;--dark:#101c1b}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(ellipse 65% 430px at 10% 0,#253330,transparent),#0a1415;color:var(--ink);font:15px/1.6 system-ui,-apple-system,"PingFang SC",sans-serif}
main{width:min(94%,1500px);margin:auto;padding:22px 0 50px}
header,nav,.row,footer,.controls,.links,.identity{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
header,.row,nav,footer{justify-content:space-between}
header{padding:0 0 13px;border-bottom:1px solid var(--line);color:var(--mint);font-size:13px;letter-spacing:.09em}
svg{color:var(--gold);width:31px;height:31px}
h1{font-size:clamp(23px,2.8vw,40px);letter-spacing:-.045em;line-height:1.25;margin:0}
.intro{padding:22px 0}
a{text-decoration:none;color:var(--mint)}
a:hover{text-decoration:underline}
small,footer,p,#message{color:var(--still);font-size:13px}
#playfile,#save{padding:9px 17px;border-radius:8px;border:0;background:var(--gold);color:#111d1e;font-weight:650}
#playfile:hover,#save:hover{filter:brightness(1.09);text-decoration:none}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(290px,28%);gap:22px}
section{min-width:0}
video{width:100%;display:block;aspect-ratio:16/9;object-fit:contain;background:black;border-radius:11px}
#now{padding:12px 0 0;align-items:baseline}
#note{max-width:100%;overflow-wrap:anywhere;flex:1 1 240px}
#num{color:var(--mint);font-weight:600}
output,.mono,time{font:13px/1.6 ui-monospace,Menlo,monospace;color:var(--gold);font-variant-numeric:tabular-nums}
input,select,button{accent-color:var(--gold);font:inherit}
button,select{cursor:pointer;color:var(--ink);border:1px solid var(--line);background:#1c2c2a;border-radius:8px;padding:8px 13px}
button:hover,select:hover{border-color:var(--mint)}
:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
#seek{width:100%;display:block;margin:11px 0 7px;cursor:pointer}
nav{padding:6px 0 12px;font-size:14px}
label{cursor:pointer}
.controls{gap:8px}
#acts{display:flex;gap:5px;flex-wrap:wrap}
#acts button{flex:1;white-space:nowrap;background:transparent;color:var(--still);font-size:13px;padding:6px 10px}
#acts button[aria-current=true]{background:#263a35;border-color:#578675;color:var(--mint)}
#acts:not(:empty){margin:3px 0 12px}
aside{background:var(--dark);border:1px solid #253b36;border-radius:12px;display:flex;flex-direction:column;min-height:0}
h2{font-size:17px;margin:0}
aside .row{padding:13px 15px;border-bottom:1px solid var(--line)}
#shots{height:0;flex:1 0 0;overflow-y:auto;overscroll-behavior:contain;scrollbar-color:#45605a transparent;padding:5px}
#shots button{display:grid;grid-template-columns:35% 1fr;align-items:center;width:100%;gap:12px;margin:4px 0;text-align:left;background:transparent;border-color:transparent;padding:9px}
#shots button:hover{background:#213532}
#shots button[aria-current=true]{border-color:#9f845c;background:#302f26}
#shots img{display:block;width:100%;aspect-ratio:16/9;border-radius:5px;object-fit:cover;background:#233431}
#shots span{font-size:13px;line-height:1.45;overflow-wrap:anywhere}
time{display:block;font-size:12px;padding-bottom:4px}
.links{font-size:14px;margin-top:14px;gap:20px;border-top:1px solid var(--line);padding-top:14px}
details{margin-top:22px;background:var(--dark);border-radius:10px;padding:15px 18px}
summary{font-weight:600;cursor:pointer}
textarea{font:14px/1.6 ui-monospace,monospace;color:var(--ink);background:#0a1415;width:100%;height:330px;border:1px solid var(--line);border-radius:8px;padding:12px;resize:vertical}
details .row{margin-top:10px}
footer{margin-top:20px}
@media(max-width:900px){
 main{padding-top:12px}.layout{grid-template-columns:1fr;gap:18px}.intro{padding:16px 0}
 #shots{display:flex;flex:auto;height:auto;overflow:auto;scroll-snap-type:x proximity}
 #shots button{display:flex;align-items:start;flex-direction:column;flex:0 0 min(43vw,225px);gap:7px;scroll-snap-align:start}
 #shots span{font-size:12px}button,select{padding:7px 10px}.links{gap:16px}
}
@media(max-width:550px){header{gap:4px;font-size:12px}.identity{gap:8px}#playfile{font-size:13px;padding:6px 10px}.row{gap:8px}}
</style></head>
<body><main>
<header><div class="identity">
<svg viewBox="0 0 34 34" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true">
<rect x="2" y="9" width="30" height="21" rx="5"/><path d="M9 9l3-5h9l3 5m2 5h2"/>
<circle cx="16" cy="19" r="7"/><path d="M16 12c8 1 5 11-1 9-4-1-2-7 2-4"/>
</svg><strong>VAGENT　/　CINEMA</strong></div>
<span id="meta"></span></header>
<div class="row intro"><h1>__TITLE__</h1><a id="playfile">打开影片 ↗</a></div>
<div class="layout">
<section>
<video id="screen" playsinline controls preload="metadata" aria-label="影片"></video>
<div class="row" id="now"><span id="num"></span><span id="note"></span><output id="pos" aria-live="off"></output></div>
<input type="range" min="0" step="1" value="0" aria-label="逐帧定位" id="seek">
<nav><div class="controls">
<button id="prev">← 上一帧</button><button id="next">下一帧 →</button>
</div><div class="controls">
<label><input type="checkbox" id="loop"> 单镜循环</label>
<select id="rate" aria-label="播放速度"><option value=".25">0.25 ×</option><option value=".5">0.5 ×</option><option value="1" selected>1 ×</option></select>
</div></nav>
<div id="acts" role="group" aria-label="分幕定位"></div>
<small>点击画格定位镜头　·　方向键逐帧　·　空格播放或暂停</small>
<div class="links">
<a id="sheet">分镜总览 ↗</a><a id="review">验收报告 ↗</a><a href="HalfFace.blend" download>Blender 工程 ↓</a>
</div></section>
<aside><div class="row"><h2>镜头表</h2><span id="count" class="mono"></span></div>
<div id="shots" aria-label="选择镜头"></div></aside>
</div>
<details><summary>编辑拍摄参数</summary>
<p>可修改片名、镜头说明与调色参数，导出 JSON 后在本机重新合成。动作、运镜和切点已保存在 Blender 工程中，需在工程副本里调整。导出不会改动原片。</p>
<textarea id="editor" spellcheck="false" aria-label="拍摄配置 JSON"></textarea>
<div class="row"><span id="message" role="status"></span>
<div class="controls"><button id="reset">恢复原参数</button><button id="save">导出 animation.json</button></div></div>
</details>
<footer><span>卷卷照相馆　/　第 02 集　·　无对白</span><span>Vagent Animation Studio</span></footer>
</main>
<script>
'use strict';
const data=__DATA__;
const $=id=>document.getElementById(id), video=$('screen'), board=data.board;
const fps=board.fps, marks=data.marks, shots=board.shots, last=data.frames-1;
video.poster=data.cover;
$('sheet').href=data.sheet;
$('review').href=data.review;
video.src=$('playfile').href=data.file;
const pad=(n,width=2)=>String(n).padStart(width,'0');
const stamp=f=>pad(Math.floor(f/(60*fps)))+':'+pad(Math.floor(f/fps)%60)+':'+pad(f%fps);
$('meta').textContent=[data.preview?'预览':'成片',data.internal_render_resolution,fps+' FPS',data.frames+' 帧'].join('　·　');
$('count').textContent=shots.length+' 镜';
$('seek').max=last;
let current=-1, frame=0;
const chapters=data.chapters||[['hoof','来客'],['extend','取景'],['seat','高塔'],['fall','意外'],['low','合影'],['climb','彩蛋']];
const acts=[];
for(const [key,label] of chapters){
 const i=shots.findIndex(s=>s.id===key);
 if(i<0)continue;
 const b=document.createElement('button');
 b.textContent=pad(acts.length+1)+' '+label;
 b.onclick=()=>seek(marks[i]);
 $('acts').append(b);
 acts.push({i,b});
}
const buttons=shots.map((shot,k)=>{
 const button=document.createElement('button'), thumb=document.createElement('img');
 thumb.alt='';thumb.src='build/thumbs/'+shot.id+'.jpg';
 const label=document.createElement('span'), when=document.createElement('time');
 when.textContent=pad(k+1)+'　'+stamp(marks[k]);
 label.append(when,shot.text);
 button.append(thumb,label);
 button.onclick=()=>seek(marks[k]);
 $('shots').append(button);
 return button;
});
function scrollToShot(button){
 const rail=$('shots'), box=rail.getBoundingClientRect(), item=button.getBoundingClientRect();
 if(item.top<box.top||item.bottom>box.bottom)rail.scrollTop+=item.top-box.top-(box.height-item.height)/2;
 if(item.left<box.left||item.right>box.right)rail.scrollLeft+=item.left-box.left-(box.width-item.width)/2;
}
function show(f){
 frame=Math.min(last,Math.max(0,f));
 $('seek').value=frame;
 $('pos').textContent=stamp(frame)+'　F'+pad(frame,4);
 let k=0;
 while(k+1<marks.length && frame>=marks[k+1])k++;
 if(k===current)return;
 if(current>=0)buttons[current].removeAttribute('aria-current');
 current=k;
 buttons[k].setAttribute('aria-current','true');
 acts.forEach(({i,b},j)=>b.setAttribute('aria-current',String(k>=i&&k<(acts[j+1]?.i??marks.length))));
 $('num').textContent='镜 '+pad(k+1);
 $('note').textContent=shots[k].text;
 scrollToShot(buttons[k]);
}
function seek(f){
 video.pause();
 show(f);
 video.currentTime=(frame+.25)/fps;
}
function sync(){
 if(!video.seeking){
  const f=Math.floor(video.currentTime*fps+.001);
  if($('loop').checked&&!video.paused && f>=(marks[current+1]??data.frames)){
   video.currentTime=(marks[current]+.25)/fps;
   show(marks[current]);
  }else if(f!==frame)show(f);
 }
}
let raf=0;
function tick(){sync();if(!video.paused)raf=requestAnimationFrame(tick)}
video.onplay=()=>{cancelAnimationFrame(raf);tick()};
video.onpause=()=>{cancelAnimationFrame(raf);sync()};
video.onseeked=sync;
video.onended=()=>{
 if($('loop').checked){seek(marks[current]);video.play()}
};
$('seek').oninput=e=>seek(+e.target.value);
$('prev').onclick=()=>seek(frame-1);
$('next').onclick=()=>seek(frame+1);
$('rate').onchange=e=>video.playbackRate=+e.target.value;
document.addEventListener('keydown',e=>{
 if(e.altKey||e.ctrlKey||e.metaKey||e.target.matches('textarea,select,input,video,summary'))return;
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
  e.preventDefault();seek(frame+(e.key==='ArrowRight'?1:-1));
 }else if(e.key===' '&&!e.target.matches('button,a')){
  e.preventDefault();video.paused?video.play():video.pause();
 }
});
function restore(){
 $('editor').value=JSON.stringify(board,null,2);
 $('message').textContent='';
}
$('reset').onclick=restore;
$('save').onclick=()=>{
 try{
  const cfg=JSON.parse($('editor').value);
  if(cfg?.format!==board.format||!Array.isArray(cfg.shots)||!cfg.shots.length)throw Error('请保留工程格式和镜头表。');
  if(!(Number.isInteger(cfg.fps)&&cfg.fps>0&&Number.isFinite(cfg.duration)&&cfg.duration>0))throw Error('请检查时长和帧率。');
  let prev=-1;
  cfg.shots.forEach((s,i)=>{
   const f=Math.round(s.start*cfg.fps);
   if(!Number.isFinite(s.start)||(i===0&&s.start!==0)||f<=prev||f>=Math.round(cfg.duration*cfg.fps))throw Error('镜头需从第 0 秒开始，按时间递增并落在影片内。');
   if(typeof s.text!=='string'||typeof s.id!=='string'||!/^[a-z0-9_]+$/.test(s.id))throw Error('请检查第 '+(i+1)+' 镜的编号和说明。');
   prev=f;
  });
  const link=document.createElement('a');
  link.download='animation.json';
  link.href=URL.createObjectURL(new Blob([JSON.stringify(cfg,null,2)],{type:'application/json'}));
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);
  $('message').textContent='已请求下载参数副本。';
 }catch(error){$('message').textContent=error.message}
};
restore();
show(0);
</script></body></html>"""
