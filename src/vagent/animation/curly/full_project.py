"""Build the local, language-free Curly S01E01 episode board and review page."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .project import PLAN, Shot, storyboard

FORMAT = "vagent.curly.episode/1"
HEADER = "<!doctype html><!-- vagent.curly.episode.studio/1 -->"
# Centiseconds on the episode clock, including the two separate photo beats.
CUES = (("卷毛弹回", 1205), ("水珠", 2383), ("尾巴回弹", 3713), ("快门", 5388), ("翘角", 5625))


class CurlyEpisode(BaseModel):
    """A full episode has a fixed frame clock. Prose and notes are reviewable."""

    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["vagent.curly.episode/1"] = FORMAT
    title: str = Field(min_length=1, max_length=120)
    lang: Literal["zh"] = "zh"  # interface and local filename only
    dialogue: Literal[False] = False
    source: str
    fps: Literal[30] = 30
    duration: Literal[60] = 60
    frames: Literal[1800] = 1800
    shots: list[Shot]

    @model_validator(mode="after")
    def check_cut(self):
        if [(s.id, s.start, s.end) for s in self.shots] != [
            (i, start, end) for i, (start, end, *_) in enumerate(PLAN, 1)
        ]:
            raise ValueError("Keep all 12 shots and the original S01E01 timing")
        if any(not s.visual.strip() or not s.sound.strip() for s in self.shots):
            raise ValueError("Each shot needs a visual and sound direction")
        return self


def episode() -> CurlyEpisode:
    # Both cuts share the same verbatim twelve-shot plan and source attribution.
    data = storyboard()
    return CurlyEpisode(title=data["title"], source=data["source"], shots=data["shots"])


def build(folder: Path) -> Path:
    """Keep review notes in timeline.json separate from the immutable render board."""
    board = episode()
    timeline = folder / "timeline.json"
    page = folder / "studio.html"
    build_dir = folder / "build"
    movie = folder / "animation_zh.mp4"
    outputs = [folder / "animation.json", build_dir / "board.json"]
    if movie.is_file() and movie.stat().st_size:
        outputs.append(folder / "rendered.json")
    for path in [build_dir, timeline, page, movie, *outputs]:
        if path.is_symlink():
            raise ValueError(f"Refusing a redirected project path: {path}")
    if page.exists() and not page.read_bytes().startswith(HEADER.encode()):
        raise ValueError(f"Existing review page left untouched: {page}")
    snapshot = board.model_dump_json(indent=2)
    for path in outputs:
        if path.exists() and path.read_text(encoding="utf-8") != snapshot:
            raise ValueError(f"Existing board left untouched: {path}")
    data = board.model_dump()
    if timeline.exists():
        data = json.loads(timeline.read_text(encoding="utf-8-sig"))
        CurlyEpisode.model_validate(data)
        if data | {"shots": board.model_dump()["shots"]} != board.model_dump():
            raise ValueError("The existing timeline belongs to a different episode")

    markers = [(name, (tick * board.fps + 99) // 100) for name, tick in CUES]
    payload = json.dumps({"plan": data, "markers": markers}, ensure_ascii=False).replace("<", "\\u003c")
    build_dir.mkdir(parents=True, exist_ok=True)
    for path in [*outputs, timeline]:
        if not path.exists():
            path.write_text(snapshot, encoding="utf-8")
    links = "".join(
        f'<a href="{file}" download>{label}</a>'
        for file, label in (("Curly-S01E01.blend", "动画工程"), ("assets/CurlyStudio.blend", "三维资产"))
        if (folder / file).is_file()
    )
    if (folder / "assets.html").is_file():
        links += '<a href="assets.html">角色与声音库</a>'
    page.write_text(HEADER + PAGE.replace("__LINKS__", links).replace("__DATA__", payload), encoding="utf-8")
    return page


PAGE = r"""<html lang="zh-CN">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>卷卷照相馆 · 就差这一根！｜全片审阅</title>
<style>
:root{--ink:#193f39;--note:#586c65;--gold:#ffcd70;--cream:#f6f1e6;--paper:#fffefa;--rule:#dedfcf;--red:#9e4626}
*{box-sizing:border-box}body,h1,h2,p{margin:0}
body{max-width:1190px;margin:auto;padding:20px 4vw 46px;background:var(--cream);color:var(--ink);font:15px/1.5 system-ui,'PingFang SC',sans-serif}
header,.brand,nav,.line,.controls,.links{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
header,.line,.controls{justify-content:space-between}
header{border-bottom:1px solid #d5d5c7;margin-bottom:18px;padding-bottom:16px}
.brand svg{width:50px;flex:none}.brand{gap:14px}
h1{font:700 clamp(23px,3vw,32px)/1.35 'Songti SC',serif}h2{font-size:17px}
.brand b{font-size:12px;letter-spacing:.09em;color:var(--red)}
button,a,select,input,textarea{font:inherit;color:inherit}
button,a,select{border-radius:10px;border:1px solid var(--rule);font-weight:600;cursor:pointer;text-decoration:none;background:var(--paper);padding:8px 12px;font-size:14px}
button:hover,a:hover,select:hover{filter:brightness(.96)}
:focus-visible{outline:3px solid #e18a43;outline-offset:2px}
#export{color:#fff;background:var(--ink);border-color:var(--ink)}
main{display:grid;grid-template-columns:minmax(324px,.87fr) minmax(370px,1.13fr);gap:22px;align-items:start}
aside{position:sticky;top:12px;background:var(--ink);color:#fffdf4;padding:16px;border-radius:19px}
aside b{color:var(--gold)}
small,.hint{font-size:13px;color:var(--note)}
aside small{color:#c3dcd2}
video{display:block;margin:11px auto;aspect-ratio:9/16;width:min(100%,clamp(210px,calc((100dvh - 307px)*.5625),400px));background:#0d2722;border-radius:9px;object-fit:contain}
aside button,aside select{font-size:13px;padding:7px 10px;color:inherit;border-color:#4c716a;background:#29574f}
.controls{flex-wrap:nowrap;gap:5px}
#play{background:var(--gold);color:var(--ink);border-color:var(--gold);flex:1}
#time,#frame,.shot time,.id{font:14px ui-monospace,monospace;font-variant-numeric:tabular-nums}
#cursor{display:block;width:100%;cursor:pointer;accent-color:var(--gold);margin:12px auto}
#markers{display:flex;gap:5px;flex-wrap:wrap;margin-top:12px}
#markers button{font-size:12px;padding:5px 8px}
#markers [aria-pressed=true]{color:var(--gold);border-color:var(--gold)}
#notice:not(:empty){display:block;color:#ffe9ab;margin-top:10px}
section{min-width:0}.card{background:var(--paper);border:1px solid var(--rule);border-radius:16px;padding:16px 18px;margin-bottom:14px}
#editor{border-top:4px solid #c26541}
label{display:block;font-weight:600;font-size:13px;margin-top:9px}
input[type=text],textarea{display:block;padding:7px 9px;width:100%;margin-top:4px;border:1px solid var(--rule);border-radius:8px;background:#faf8f1;font-size:15px;font-weight:400}
textarea{resize:vertical;min-height:58px}
.fields{display:grid;grid-template-columns:2fr 1fr;gap:10px}
.hint{margin:8px 0 0}
#status{color:var(--red);font-size:13px}
#track{display:flex;gap:3px;margin:13px 0 10px}
#track button{background:#d2ddd3;min-width:0;height:11px;padding:0;border:0;border-radius:3px}
#track [aria-pressed=true]{background:#c26541}
.shot{display:grid;width:100%;align-items:center;grid-template-columns:26px 72px minmax(0,1fr) 20px;gap:8px;border-radius:0;border:0;border-top:1px solid #ebe8dd;padding:8px 9px;text-align:left;font-weight:500}
.shot .text{overflow-wrap:anywhere}.shot time,.id{font-size:13px;color:var(--note)}
.shot[aria-pressed=true]{background:#ffe6aa;font-weight:700;border-radius:8px}
.flag{color:var(--red)}
.links{justify-content:flex-end}.links a{font-size:13px;padding:4px;text-decoration:underline;border:0;background:none}
@media(max-height:655px){aside{position:static}}
@media(max-width:810px){
body{padding:15px}main{display:block}aside{position:static;margin-bottom:14px;padding:13px}
header{margin-bottom:14px}.brand svg{width:42px}button,a{font-size:13px;padding:7px 10px}
.card{padding:13px}video{width:min(100%,max(184px,32dvh))}
.shot{grid-template-columns:20px 60px minmax(0,1fr) 16px;gap:4px;padding:9px 4px}
#markers button{padding:5px 6px}.controls button,.controls select{padding:7px 5px}
.shot time,.id{font-size:12px}
}
</style>
<header>
 <div class="brand">
  <svg viewBox="0 0 60 60" aria-hidden="true">
   <rect width="60" height="60" rx="16" fill="#193f39"/>
   <path d="M12 20h7l4-5h14l4 5h7a3 3 0 0 1 3 3v19a3 3 0 0 1-3 3H12a3 3 0 0 1-3-3V23a3 3 0 0 1 3-3Z" fill="#ffcd70"/>
   <circle cx="45" cy="25" r="2.5" fill="#ad482d"/><path d="M30 32c2-2 4 1 2 3-4 3-9-2-6-6 4-6 13-1 11 5-3 10-17 7-17-2 0-7 5-10 10-10" stroke="#193f39" fill="none" stroke-width="2.8" stroke-linecap="round"/>
  </svg>
  <div><b>卷卷照相馆　/　第一季 · 01</b><h1>就差这一根！</h1></div>
 </div>
 <nav>
  <input hidden type="file" id="file" accept=".json,application/json">
  <button id="import">导入分镜</button><button id="export">导出分镜 JSON</button>
 </nav>
</header>
<main>
 <aside aria-label="影片播放">
  <div class="line"><b>全片审阅</b><small>无对白　·　60 秒　·　30 fps</small></div>
  <video id="video" preload="metadata" controls playsinline poster="build/cover.jpg" src="animation_zh.mp4"></video>
  <div class="line"><span id="frame"></span><span id="time" title="分、秒、帧"></span></div>
  <input type="range" id="cursor" aria-label="影片帧" min="0" step="1" value="0">
  <div class="controls">
   <button id="prev" title="左方向键">上一帧</button>
   <button id="play" title="空格键">播放</button>
   <button id="next" title="右方向键">下一帧</button>
   <select id="rate" aria-label="播放速度"><option value=".25">0.25×</option><option value=".5">0.5×</option><option value="1" selected>1×</option></select>
  </div>
  <div id="markers" aria-label="关键动作"></div>
  <small id="notice" role="alert"></small>
 </aside>
 <section>
  <div class="card" id="editor">
   <div class="line"><h2 id="selected"></h2><small id="range"></small></div>
   <div class="fields">
    <label>画面<input id="visual" type="text" maxlength="500"></label>
    <label>声音<input id="sound" type="text" maxlength="500"></label>
   </div>
   <label>审片备注<textarea id="notes" maxlength="4000" rows="2" placeholder="记录这个镜头的动作、节奏或声音问题"></textarea></label>
   <p class="hint">修改仅用于审片。请在关闭前导出 JSON，重新打开后可再导入。</p>
   <div id="status" role="status"></div>
  </div>
  <div class="card">
   <div class="line"><h2>全片分镜</h2><small>点击跳转　/　共 12 镜</small></div>
   <div id="track" aria-label="分镜时间轴"></div>
   <div id="rows"></div>
   <p class="hint">分镜依据创作正文中的时间表重建，时码固定。</p>
  </div>
  <div class="links">__LINKS__<a href="shots.jpg">查看关键帧</a><a href="animation_zh.mp4">打开成片</a></div>
 </section>
</main>
<script type="application/json" id="payload">__DATA__</script>
<script>
'use strict';
const el=id=>document.getElementById(id);
const {plan,markers}=JSON.parse(el('payload').textContent);
const {fps,frames,shots}=plan, video=el('video');
const pad=(n,d=2)=>String(n).padStart(d,'0');
const fields=['visual','sound','notes'];
const rows=[], bars=[], cues=[];
let selected=-1,current=0,pending=null,dirty=false,tick=0;
el('cursor').max=frames-1;
function cell(parent,tag,cls,text){
  const item=document.createElement(tag);
  item.className=cls;
  item.textContent=text;
  parent.append(item);
  return item;
}
function status(text){el('status').textContent=text}
function refresh(i){
  rows[i].querySelector('.text').textContent=shots[i].visual;
  rows[i].querySelector('.flag').textContent=shots[i].notes.trim()?'✎':'';
}
function select(i){
  if(selected===i)return;
  selected=i;
  const s=shots[i];
  rows.forEach((row,j)=>{
    row.setAttribute('aria-pressed',i===j);
    bars[j].setAttribute('aria-pressed',i===j);
  });
  el('selected').textContent='第 '+pad(s.id)+' 镜　'+pad(s.start)+'–'+pad(s.end)+' 秒';
  el('range').textContent='帧 '+(s.start*fps+1)+'–'+s.end*fps;
  for(const key of fields)el(key).value=s[key];
}
shots.forEach((s,i)=>{
  const bar=cell(el('track'),'button','','');
  bar.style.flex=s.end-s.start;
  bar.title='第 '+pad(s.id)+' 镜';
  bar.setAttribute('aria-label',bar.title);
  bar.onclick=()=>seek(s.start*fps);
  bars.push(bar);
  const row=cell(el('rows'),'button','shot','');
  cell(row,'span','id',pad(s.id));
  cell(row,'time','',pad(s.start)+'–'+pad(s.end)+' s');
  cell(row,'span','text','');
  cell(row,'span','flag','');
  row.onclick=()=>{
    seek(s.start*fps);
    if(matchMedia('(max-width:810px)').matches)el('video').scrollIntoView({block:'start'});
  };
  rows.push(row);
  refresh(i);
});
for(const [name,f] of markers){
  const button=cell(el('markers'),'button','',name);
  button.title='第 '+(f+1)+' 帧';
  button.onclick=()=>seek(f);
  cues.push(button);
}
function show(f){
  current=Math.max(0,Math.min(frames-1,f));
  const seconds=Math.floor(current/fps);
  el('frame').textContent='帧 '+pad(current+1,4)+' / '+frames;
  el('time').textContent=[Math.floor(seconds/60),seconds%60,current%fps].map(n=>pad(n)).join(':');
  el('cursor').value=current;
  select(shots.findIndex(s=>current<fps*s.end));
  cues.forEach((cue,i)=>cue.setAttribute('aria-pressed',current===markers[i][1]));
}
function seek(f){
  video.pause();
  if(f<0||f>=frames)return;
  show(f);
  if(!video.readyState){pending=current;return}
  video.currentTime=(current+.5)/fps;
}
function sync(){
  if(!video.seeking)show(Math.floor(video.currentTime*fps+1e-6));
  if(!video.paused&&!video.ended)tick=requestAnimationFrame(sync);
}
function play(){
  if(video.paused)video.play().catch(()=>el('notice').textContent='无法播放，请检查本地视频。');
  else video.pause();
}
el('cursor').oninput=e=>seek(Number(e.target.value));
el('prev').onclick=()=>seek(current-1);
el('next').onclick=()=>seek(current+1);
el('play').onclick=play;
el('rate').onchange=e=>video.playbackRate=Number(e.target.value);
video.onloadedmetadata=()=>{
  if(Math.abs(video.duration-plan.duration)>.03)el('notice').textContent='这个文件的时长与 60 秒的分镜不符。';
  if(pending!==null){seek(pending);pending=null}
};
video.onplay=()=>{el('play').textContent='暂停';cancelAnimationFrame(tick);sync()};
video.onpause=()=>{el('play').textContent='播放';cancelAnimationFrame(tick)};
video.onseeked=()=>{if(!video.seeking)show(Math.floor(video.currentTime*fps+1e-6))};
video.onended=()=>{el('play').textContent='重播';show(frames-1)};
video.onerror=()=>el('notice').textContent='请将 animation_zh.mp4 与审片页放在同一目录中。';
if(video.error)video.onerror();
document.addEventListener('keydown',e=>{
  if(e.target.matches('input,textarea,video,select')||e.altKey||e.ctrlKey||e.metaKey)return;
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
    e.preventDefault();
    seek(current+(e.key==='ArrowLeft'?-1:1));
  }else if(e.key===' '&&!e.target.matches('button,a')){e.preventDefault();play()}
});
for(const key of fields){
  el(key).onfocus=()=>video.pause();
  el(key).oninput=()=>{
    shots[selected][key]=el(key).value;
    refresh(selected);
    dirty=true;
    status('有未导出的修改');
  };
}
function validate(doc){
  function fail(){throw new Error('请导入本页导出的 12 镜 JSON，并保留原时码。')}
  if(!doc||!Array.isArray(doc.shots)||doc.shots.length!==shots.length)fail();
  for(const key of Object.keys(plan))if(key!=='shots'&&doc[key]!==plan[key])fail();
  doc.shots.forEach((s,i)=>{
    for(const key of ['id','start','end'])if(s?.[key]!==shots[i][key])fail();
    for(const key of fields){
      if(typeof s[key]!=='string'||s[key].length>el(key).maxLength)fail();
      if(key!=='notes'&&!s[key].trim())throw new Error('请填写第 '+pad(s.id)+' 镜的画面与声音。');
    }
  });
}
el('import').onclick=()=>el('file').click();
el('file').onchange=async e=>{
  const f=e.target.files[0];
  if(!f)return;
  e.target.value='';
  try{
    if(f.size>1024*1024)throw new Error('分镜文件不能超过 1 MB。');
    const doc=JSON.parse(await f.text());
    validate(doc);
    if(dirty&&!confirm('导入会替换本页未导出的修改。继续吗？'))return;
    doc.shots.forEach((s,i)=>{
      for(const key of fields)shots[i][key]=s[key];
      refresh(i);
    });
    const previous=selected;
    selected=-1;
    select(previous);
    dirty=false;
    status('已导入 '+f.name);
  }catch(err){status(err instanceof SyntaxError?'请检查 JSON 文件格式。':err.message)}
};
el('export').onclick=()=>{
  try{validate(plan)}catch(err){status(err.message);return}
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(plan,null,2)+'\n'],{type:'application/json'}));
  a.download='Curly-S01E01-episode.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  dirty=false;
  status('已请求下载。重新打开本页后可导入此文件。');
};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
show(0);
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    print(build(parser.parse_args().project.resolve()))
