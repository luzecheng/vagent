"""Build the offline Curly S01E01 review desk, without invoking Blender or TTS.

Run python -m vagent.animation.curly.project PROJECT after the 9-second export.
The gallery snapshot describes the clip. timeline.json covers the entire episode.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Verbatim shot table in the supplied brief. Times are half-open on the episode clock.
PLAN = (
    (0, 3, "卷毛特写，快门突然停住", "叮"),
    (3, 7, "松鼠皱眉，掏出梳子", "拨弦声"),
    (7, 12, "小鸭眼珠跟随梳子", "沙沙声"),
    (12, 16, "卷毛弹回，松鼠震惊", "啵"),
    (16, 21, "喷水重新梳理", "呲"),
    (21, 26, "水珠弹到鼻尖", "啵、嗒"),
    (26, 31, "小鸭发现大尾巴", "低音提示"),
    (31, 36, "小鸭模仿摄影师", "搞怪拨弦"),
    (36, 41, "尾巴回弹，卷毛消失", "嘣、扑"),
    (41, 46, "小鸭失落，松鼠反思", "音乐暂停"),
    (46, 53, "松鼠重新帮小鸭卷毛", "温暖音乐"),
    (53, 60, "合影及照片翘角彩蛋", "快门声"),
)
MARKERS = {
    "BEAT_STROKE1_START": "第一梳",
    "BEAT_STROKE2_START": "第二梳",
    "BEAT_PULLBACK_END": "收梳",
    "BEAT_TWITCH_START": "微颤",
    "BEAT_BOING": "回弹",
    "BEAT_SHOCK_LAG": "震惊",
    "BEAT_PIP_FLUTTER": "扑翅",
}
HEADER = "<!doctype html><!-- vagent.curly.studio/1 -->"


class Shot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: int
    start: int
    end: int
    visual: str = Field(min_length=1, max_length=500)
    sound: str = Field(min_length=1, max_length=500)
    notes: str = Field(max_length=4000)


class CurlyBoard(BaseModel):
    """Silent clip metadata read by the gallery alone, never by the speech pipeline."""

    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["vagent.curly/1"] = "vagent.curly/1"
    title: str = Field(min_length=1, max_length=120)
    lang: Literal["zh"] = "zh"  # editor language and filename convention
    dialogue: Literal[False] = False
    timeline: Literal["timeline.json"] = "timeline.json"
    episode_start: int = 7
    episode_end: int = 16
    fps: int = 30
    shots: list[Shot] = Field(min_length=1)


def storyboard():
    return {
        "format": "vagent.curly.timeline/1",
        "title": "卷卷照相馆 · 就差这一根！",
        "source": "根据用户正文第五节的分镜表重建",
        "fps": 30,
        "duration": 60,
        "sample": {"start": 7, "end": 16, "file": "animation_zh.mp4"},
        "shots": [
            Shot(id=i, start=a, end=b, visual=v, sound=s, notes="").model_dump()
            for i, (a, b, v, s) in enumerate(PLAN, start=1)
        ],
    }


def load_timeline(path: Path):
    original = storyboard()
    if path.is_symlink():
        raise ValueError(f"Expected a project-local timeline: {path}")
    if not path.exists():
        return original
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("shots"), list):
        raise ValueError(f"Unrecognised timeline, left untouched: {path}")
    shots = [Shot.model_validate(s) for s in data["shots"]]
    if (data | {"shots": original["shots"]}) != original or [
        (s.id, s.start, s.end) for s in shots
    ] != [(i, a, b) for i, (a, b, *_) in enumerate(PLAN, 1)]:
        raise ValueError(f"Different timeline or timing, left untouched: {path}")
    return data


def build(folder: Path) -> Path:
    from .sound import read_clock

    if (folder / "build").is_symlink():
        raise ValueError("Expected a project-local build directory")
    (folder / "build").mkdir(parents=True, exist_ok=True)
    timeline = folder / "timeline.json"
    page = folder / "studio.html"
    data = load_timeline(timeline)
    start, end = data["sample"]["start"], data["sample"]["end"]
    clock = read_clock()
    if (clock["DURATION_S"], clock["FPS"]) != (end - start, data["fps"]):
        raise ValueError("Scene and storyboard clocks disagree")
    markers = [(label, math.ceil(clock[key] * data["fps"])) for key, label in MARKERS.items()]
    # Keep original rendered directions separate from user edits to the episode plan.
    clip = CurlyBoard(
        title="卷卷照相馆 · 就差这一根！｜9 秒动作测试",
        episode_start=start,
        episode_end=end,
        fps=data["fps"],
        shots=[s for s in storyboard()["shots"] if start <= s["start"] < end],
    )
    snapshot = clip.model_dump_json(indent=2)
    outputs = [folder / "animation.json", folder / "build/board.json"]
    movie = folder / data["sample"]["file"]
    if movie.is_file() and movie.stat().st_size:
        outputs.append(folder / "rendered.json")
    for path in outputs + [timeline, page]:
        if path.is_symlink():
            raise ValueError(f"Refusing to write through a symlink: {path}")
    for path in outputs:
        if path.exists() and path.read_text(encoding="utf-8") != snapshot:
            raise ValueError(f"Existing board left untouched: {path}")
    if page.exists() and not page.read_bytes().startswith(HEADER.encode()):
        raise ValueError(f"Existing review page left untouched: {page}")
    if not timeline.exists():
        timeline.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for path in outputs:
        if not path.exists():
            path.write_text(snapshot, encoding="utf-8")
    payload = json.dumps({"plan": data, "markers": markers}, ensure_ascii=False).replace("<", "\\u003c")
    html = HEADER + PAGE.replace("__DATA__", payload)
    if (folder/"assets.html").exists():
        html = html.replace('<div class="links">','<div class="links"><a href="assets.html">资产与拟音</a>')
    page.write_text(html, encoding="utf-8")
    return page


PAGE = r"""<html lang="zh-CN">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>卷卷照相馆 · 就差这一根！｜动作审片</title>
<style>
:root{--ink:#183f39;--muted:#61716a;--gold:#ffcf68;--paper:#fffdf7;--line:#deddd0;--rust:#9e3e22}
*{box-sizing:border-box}
body{margin:auto;padding:24px 4vw 50px;max-width:1180px;color:var(--ink);font:15px/1.52 system-ui,"PingFang SC",sans-serif;background:#f5f0e4}
header,.row,.tools,.brand,.links{display:flex;align-items:center;gap:10px}
header,.row{justify-content:space-between}
header{padding-bottom:20px;border-bottom:1px solid #d6d3c6;margin-bottom:22px;flex-wrap:wrap}
.brand{gap:15px}
.brand svg{width:56px;flex:none}
h1,h2,p{margin:0}
h1{font:700 clamp(24px,3vw,34px)/1.4 "Songti SC","Noto Serif SC",serif}
h2{font-size:17px}
small,.hint{font-size:13px;color:var(--muted)}
.kicker{font-weight:700;letter-spacing:.095em;color:var(--rust);font-size:12px}
button,select,a,input,textarea{font:inherit;color:inherit}
button,select,a{text-decoration:none;border:1px solid var(--line);background:var(--paper);border-radius:10px;padding:8px 13px;cursor:pointer;font-weight:600;font-size:14px}
button:hover,select:hover,a:hover{filter:brightness(.94)}
:focus-visible{outline:3px solid #da822c;outline-offset:2px}
.primary{background:var(--ink);color:white;border-color:var(--ink)}
main{display:grid;grid-template-columns:minmax(300px,.84fr) minmax(360px,1.16fr);align-items:start;gap:24px}
aside{position:sticky;top:12px;padding:16px;border-radius:20px;background:var(--ink);color:#fffbf4;box-shadow:0 16px 35px #263a3014}
aside small{color:#bfd5cd}
aside b{color:var(--gold)}
video{display:block;aspect-ratio:9/16;width:min(100%,max(178px,calc((100dvh - 375px)*.5625)));border-radius:10px;object-fit:contain;background:#0d221d;margin:12px auto}
aside button,aside select{background:#28574d;border-color:#3e695e;color:#fff;font-size:13px;padding:7px 10px}
#play{background:var(--gold);color:var(--ink);border-color:var(--gold)}
#cursor{accent-color:var(--gold);width:100%;cursor:pointer;margin:12px 0}
#frame{font:600 14px ui-monospace,monospace}
#markers{display:flex;gap:5px;flex-wrap:wrap;margin-top:13px}
#markers button{font-size:13px;padding:5px 8px;border-radius:8px}
#markers button[aria-pressed=true]{border-color:var(--gold);color:var(--gold)}
.card{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:18px;margin-bottom:15px}
#editor{border-top:4px solid #ce6743}
#editor label{display:block;margin-top:10px;font-weight:600;font-size:13px}
input[type=text],textarea{display:block;width:100%;margin-top:4px;background:#faf8f0;border:1px solid var(--line);border-radius:8px;padding:8px;font-weight:400;font-size:15px}
textarea{resize:vertical}
.fields{display:grid;grid-template-columns:2fr 1fr;gap:10px}
.hint{margin-top:10px}
#status{font-size:13px;color:var(--rust);min-height:1.52em}
#rows{margin-top:10px}
.shot{width:100%;display:grid;grid-template-columns:28px 65px minmax(0,1fr) auto;gap:8px;padding:10px 8px;text-align:left;align-items:center;border:0;border-top:1px solid #ebe8dc;border-radius:0;background:transparent;font-weight:500}
.shot:hover{background:#fff4d5}
.shot[aria-pressed=true]{background:#ffe5a5;border-radius:9px;font-weight:700}
.shot .text{overflow-wrap:anywhere}
.shot time{font:13px ui-monospace,monospace}
.shot .id{font-size:12px;color:var(--muted)}
.shot .badge{font-size:12px;color:var(--muted)}
.shot.sample .badge{font-weight:700;color:var(--rust)}
#bar{display:flex;gap:3px;margin:14px 0 5px}
#bar span{height:8px;background:#d9ded2;border-radius:2px}
#bar .sample{background:#d26c43}
#bar .selected{background:var(--ink)}
.links{flex-wrap:wrap;justify-content:flex-end}
.links a{background:none;border:none;text-decoration:underline;padding:3px;font-size:13px}
@media(max-height:675px){aside{position:static}}
@media(max-width:1020px){#markers button{padding:5px 5px}}
@media(max-width:775px){
body{padding:14px}
header{gap:16px;margin-bottom:14px}
main{display:block}
aside{position:static;margin-bottom:16px}
.card{padding:14px}
video{width:min(100%,max(180px,29dvh))}
.brand svg{width:43px}
.shot{grid-template-columns:20px 54px minmax(0,1fr) auto;gap:5px;padding:10px 3px}
.shot time{font-size:12px}
.row,.tools{gap:6px;flex-wrap:wrap}
}
</style>
<header>
  <div class="brand">
    <svg viewBox="0 0 60 60" aria-hidden="true">
      <rect width="60" height="60" rx="17" fill="#183f39"/>
      <path d="M12 20h7l4-5h14l4 5h7a3 3 0 0 1 3 3v19a3 3 0 0 1-3 3H12a3 3 0 0 1-3-3V23a3 3 0 0 1 3-3Z" fill="#ffcf68"/>
      <circle cx="45" cy="25" r="2.5" fill="#ad482d"/><path d="M30 32c2-2 4 1 2 3-4 3-9-2-6-6 4-6 13-1 11 5-3 10-17 7-17-2 0-7 5-10 10-10" stroke="#183f39" fill="none" stroke-width="2.8" stroke-linecap="round"/>
    </svg>
    <div><div class="kicker">卷卷照相馆　/　S01 E01</div><h1>就差这一根！</h1></div>
  </div>
  <div class="tools">
    <input hidden type="file" id="file" accept=".json,application/json">
    <button id="import">导入分镜</button><button class="primary" id="export">导出分镜 JSON</button>
  </div>
</header>
<main>
  <aside aria-label="动作样片">
    <div class="row"><b>9 秒动作测试</b><small>正片 07–16 秒 · 30 fps · 无对白</small></div>
    <video id="video" preload="metadata" controls playsinline poster="build/cover.jpg" src="animation_zh.mp4"></video>
    <div class="row"><span id="frame"></span><small id="time"></small></div>
    <input id="cursor" type="range" aria-label="样片帧" min="0" step="1" value="0">
    <div class="row">
      <button id="prev" title="左方向键">上一帧</button>
      <button id="play">播放</button>
      <button id="next" title="右方向键">下一帧</button>
      <select id="rate" aria-label="播放速度">
        <option value=".25">0.25×</option><option value=".5">0.5×</option>
        <option value="1" selected>1×</option>
      </select>
    </div>
    <div id="markers" aria-label="动作起点"></div>
    <small id="error" role="alert"></small>
  </aside>
  <section>
    <div class="card" id="editor">
      <div class="row"><h2 id="selected"></h2><small id="kind"></small></div>
      <div class="fields">
        <label>画面<input type="text" maxlength="500" id="visual"></label>
        <label>声音<input type="text" maxlength="500" id="sound"></label>
      </div>
      <label>审片备注<textarea id="notes" maxlength="4000" rows="2" placeholder="例如，卷毛弹起后，卷卷的反应可以再慢两帧。"></textarea></label>
      <p class="hint">修改只保存在当前页。导出后可重新导入，画面和声音的文字修改不会改变样片。</p>
      <div id="status" role="status"></div>
    </div>
    <div class="card">
      <div class="row"><h2>全片分镜</h2><small>60 秒　/　12 镜</small></div>
      <div id="bar" aria-hidden="true"></div>
      <p class="hint">根据正文分镜表重建。第 03、04 镜可定位到样片，其他镜头可编辑策划。</p>
      <div id="rows"></div>
    </div>
    <div class="links"><a href="shots.jpg">查看关键帧</a><a href="animation_zh.mp4">打开样片</a></div>
  </section>
</main>
<script type="application/json" id="payload">__DATA__</script>
<script>
'use strict';
const el=id=>document.getElementById(id);
const {plan,markers}=JSON.parse(el('payload').textContent);
const {sample,fps,shots}=plan, frames=(sample.end-sample.start)*fps, video=el('video');
const inSample=s=>s.start>=sample.start && s.end<=sample.end;
const activeShot=f=>shots.findIndex(s=>s.start*fps<=f+sample.start*fps && f+sample.start*fps<s.end*fps);
const pad=n=>String(n).padStart(2,'0');
const fields=['visual','sound','notes'];
const rows=[], bars=[], cues=[];
let selected=-1, current=0, dirty=false, pending=null;
el('cursor').max=frames-1;
function cell(parent,tag,cls,text){
  const child=document.createElement(tag);
  child.className=cls;
  child.textContent=text;
  parent.append(child);
  return child;
}
function status(text){el('status').textContent=text}
function refresh(i){
  const s=shots[i];
  rows[i].querySelector('.text').textContent=s.visual;
  rows[i].querySelector('.badge').textContent=(s.notes.trim()?'✎  ':'')+(inSample(s)?'样片':'策划');
}
function select(i){
  if(i===selected) return;
  selected=i;
  const s=shots[i];
  rows.forEach((row,j)=>{
    row.setAttribute('aria-pressed',j===i);
    bars[j].classList.toggle('selected',j===i);
  });
  el('selected').textContent='第 '+pad(s.id)+' 镜　'+pad(s.start)+'–'+pad(s.end)+' 秒';
  el('kind').textContent=inSample(s)?'动作样片':'策划中 · 无对应视频';
  for(const key of fields) el(key).value=s[key];
}
shots.forEach((s,i)=>{
  const bar=cell(el('bar'),'span',inSample(s)?'sample':'','');
  bar.style.flex=s.end-s.start;
  bars.push(bar);
  const row=cell(el('rows'),'button',inSample(s)?'shot sample':'shot','');
  cell(row,'span','id',pad(s.id));
  cell(row,'time','',pad(s.start)+'–'+pad(s.end)+'s');
  cell(row,'span','text','');
  cell(row,'span','badge','');
  row.onclick=()=>{
    if(inSample(s)) seek((s.start-sample.start)*fps);
    else {video.pause(); pending=null; select(i)}
    if(matchMedia('(max-width:775px)').matches) el(inSample(s)?'video':'editor').scrollIntoView({block:'start'});
  };
  rows.push(row);
  refresh(i);
});
for(const [name,f] of markers){
  const cue=cell(el('markers'),'button','',name);
  cue.title='第 '+(f+1)+' 帧';
  cue.onclick=()=>seek(f);
  cues.push(cue);
}
function show(f,follow=true){
  current=Math.min(frames-1,Math.max(0,f));
  el('frame').textContent='帧 '+String(current+1).padStart(3,'0')+' / '+frames;
  el('time').textContent='正片 '+(sample.start+current/fps).toFixed(2)+' s';
  el('cursor').value=current;
  cues.forEach((button,i)=>button.setAttribute('aria-pressed',current===markers[i][1]));
  if(follow) select(activeShot(current));
}
function seek(f){
  video.pause();
  show(f);
  if(video.readyState===0){pending=current;return}
  // The midpoint avoids boundary rounding into a neighbouring frame.
  video.currentTime=(current+0.5)/fps;
}
function sync(){
  show(Math.floor(video.currentTime*fps+1e-6),!video.paused || video.ended);
}
function tick(){
  sync();
  if(!video.paused)requestAnimationFrame(tick);
}
el('cursor').oninput=e=>seek(Number(e.target.value));
el('prev').onclick=()=>seek(current-1);
el('next').onclick=()=>seek(current+1);
el('rate').onchange=e=>video.playbackRate=Number(e.target.value);
el('play').onclick=()=>video.paused?video.play().catch(()=>el('error').textContent='暂时无法播放，请检查本地样片。'):video.pause();
video.onloadedmetadata=()=>{if(pending!==null){seek(pending);pending=null}};
video.onplay=()=>{el('play').textContent='暂停';tick()};
video.onpause=()=>{el('play').textContent='播放'};
video.onseeked=()=>{
  const f=Math.floor(video.currentTime*fps+1e-6);
  if(!video.seeking && f!==current)show(f);
};
video.onended=()=>{el('play').textContent='重播';sync()};
video.onerror=()=>{el('error').textContent='未能加载样片。请保留同目录下的 animation_zh.mp4。'};
if(video.error) video.onerror();
document.addEventListener('keydown',e=>{
  if(e.target.matches('input,textarea,select,video') || e.metaKey || e.ctrlKey || e.altKey)return;
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();seek(current+(e.key==='ArrowLeft'?-1:1))}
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
  const fail=()=>{throw new Error('请选择本页导出的 12 镜 JSON，保留原时码及样片区间。')};
  if(!doc||!Array.isArray(doc.shots)||doc.shots.length!==shots.length)fail();
  for(const key of ['format','title','source','duration','fps'])if(doc[key]!==plan[key])fail();
  for(const key of ['file','start','end'])if(doc.sample?.[key]!==sample[key])fail();
  doc.shots.forEach((s,i)=>{
    for(const key of ['id','start','end'])if(s?.[key]!==shots[i][key])fail();
    for(const key of fields){
      if(typeof s[key]!=='string'||s[key].length>el(key).maxLength)fail();
      if(key!=='notes' && !s[key].trim())throw new Error('请填写第 '+pad(s.id)+' 镜的画面和声音。');
    }
  });
}
el('import').onclick=()=>el('file').click();
el('file').onchange=async e=>{
  const file=e.target.files[0];
  if(!file)return;
  e.target.value='';
  try{
    if(file.size>1024*1024)throw new Error('分镜文件不能超过 1 MB。');
    const doc=JSON.parse(await file.text());
    validate(doc);
    if(dirty&&!confirm('导入会替换本页未导出的修改。继续导入吗？'))return;
    doc.shots.forEach((s,i)=>{
      for(const key of fields) shots[i][key]=s[key];
      refresh(i);
    });
    const saved=selected;
    selected=-1;
    select(saved);
    dirty=false;
    status('已导入 '+file.name);
  }catch(err){status(err instanceof SyntaxError?'文件不是有效的 JSON。':err.message)}
};
el('export').onclick=()=>{
  try{ validate(plan) }catch(err){status(err.message);return}
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(plan,null,2)+'\n'],{type:'application/json'}));
  a.download='Curly-S01E01-timeline.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  dirty=false;
  status('已请求下载。下次打开本页可导入此文件。');
};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
show(0);
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    print(build(parser.parse_args().project.resolve()))
