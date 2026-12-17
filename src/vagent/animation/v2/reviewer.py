"""Portable frame review for the Curly V2 series, including partial deliveries.

The embedded manifest contains frame numbers on the zero-based 30 fps clock.
All video URLs are relative and selected from the project's known output names.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

HEADER = "<!doctype html><!-- vagent.animation-review/2 -->"
SOURCES = (
    ("v1", "V1 基准", "animation_v1_baseline_9s"),
    ("v2", "V2 优化", "animation_v2_optimized_9s"),
    ("first", "第一集", "animation_v2_optimized_60s"),
    ("second", "第二集试片", "animation_v2_episode02"),
    ("emotions", "15 种情绪", "animation_v2_emotions"),
    ("physics", "动作物理", "animation_v2_physics"),
    ("timing", "三种节奏", "animation_v2_timing"),
    ("comparison", "合成对比", "animation_v1_v2_comparison"),
)
BEATS = {
    "ready": "卷卷观察卷毛",
    "raise": "举起红梳",
    "first": "第一梳 · 轻压",
    "reset": "抬梳蓄力",
    "second": "第二梳 · 压平",
    "release": "梳子离开",
    "wait": "点头与停顿",
    "pop": "卷毛回弹",
    "react": "愣住",
    "check": "再看一眼红梳",
    "finish": "啾啾扑翅",
}
PARTS = {
    "eyes": "睁眼",
    "brows": "眉毛弹起",
    "mouth": "张嘴",
    "head": "抬头",
    "body": "身体后仰",
    "tail": "尾巴跟随",
}
SOUNDS = {
    "lift": "拨弦",
    "lift_2": "举梳",
    "stroke_1": "第一梳",
    "stroke_2": "第二梳",
    "accent": "重音",
    "accent_2": "第二次重音",
    "release": "收梳",
    "curl_pop": "回弹声",
    "brow": "挑眉",
    "head_tilt": "歪头",
    "double_take": "二次反应",
    "wing_1": "扑翅一",
    "wing_2": "扑翅二",
    "answer": "木琴回应",
    "deadpan": "收尾",
}
CAMERAS = {"pair": "双人景", "macro": "卷毛特写", "impact": "回弹镜头"}
MANUAL = {
    "character_identity": "角色形象",
    "interpenetration": "穿插",
    "ground_contact": "脚底接触",
    "hand_prop_contact": "握持",
    "gaze": "视线",
    "emotion_intent": "情绪",
    "motion": "动作",
    "frame_jump": "跳帧",
    "comedy_hold": "停顿",
    "sound_action": "声音",
    "composition": "构图",
}


def _read(path):
    if not path.is_file():
        return {}
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"Invalid review data in {path.name}")
    return obj


def _markers(plan):
    events = []
    for beat in plan.get("beats", []):
        label = BEATS.get(beat["id"], beat.get("action") or beat["type"])
        events.append([beat["start"], "动作", label])
    for track in plan.get("tracks", []):
        if track["character"] == "squirrel":
            for part, delay in track["delays"].items():
                events.append([track["start"] + delay, "反应", "卷卷 · " + PARTS.get(part, part)])
        elif track["character"] == "duck":
            events.append(
                [
                    track["start"],
                    "反应",
                    "啾啾 · " + ("若无其事" if track["emotion"] == "neutral" else track["emotion"]),
                ]
            )
    for cue in plan.get("audio", []):
        events.append([cue["frame"], "声音", SOUNDS.get(cue["sound"], cue["sound"])])
    for cue in plan.get("cameras", []):
        events.append([cue["frame"], "机位", CAMERAS.get(cue["camera"], cue["camera"])])
    return sorted(events, key=lambda event: event[0])


def _review_marks(qa):
    """Surface flagged frames separately from authored beats, including coincident flags."""
    evidence = qa.get("evidence", {})
    geometry = evidence.get("geometry", {})
    groups = {
        "head_intersections": "梳齿与头部交叠",
        "no_tooth_overlap": "未检测到齿毛交叠",
        "planted_slips": "支撑脚移位",
        "gaze_over_45": "视线偏差",
        "eye_out_of_frame": "眼睛出框",
        "head_acceleration_over_14mm": "头部加速度",
        "annotation_mismatches": "情绪标记不符",
    }
    events = [
        (item[0] if isinstance(item, list) else item, label)
        for key, label in groups.items()
        for item in geometry.get(key, [])
    ]
    events += [(f, "画面变化") for f in evidence.get("frames", {}).get("jump_candidates", [])]
    return [[f, "复核", label] for f, label in sorted(set(events))]


def _manifest(root):
    plan = _read(root / "build/slice/plan.json").get("plan", {})
    start = _read(root / "animation_v1_baseline_9s.json").get("start_frame", 210)
    shots = _read(root / "baseline/timeline.json").get("shots", [])
    qa = _read(root / "animation_v2_qa_report.json")
    reels, short = [], []
    for key, label, stem in SOURCES:
        movie = root / (stem + ".mp4")
        if not movie.is_file() or not movie.stat().st_size:
            continue
        meta = _read(movie.with_suffix(".json"))
        track = {"id": key, "title": label, "src": movie.name}
        if key in ("v1", "v2"):
            short.append(track)
            continue
        markers = [[row[0], "段落", row[1]] for row in meta.get("labels", [])]
        default = None
        if key == "first":
            default = 1800
            markers = [
                [round(s["start"] * 30), "分镜", str(s["id"]).zfill(2) + " · " + s["visual"]] for s in shots
            ] or markers
        elif key == "comparison":
            default = 270
            markers = _markers(plan) or markers
        elif key == "second" and not markers and isinstance(meta.get("shots"), list):
            markers = [[round(s["start"] * 30), "分镜", s["visual"]] for s in meta["shots"]]
        reels.append(
            {
                "id": key,
                "title": label,
                "sources": [track],
                "frames": meta.get("frames", default),
                "markers": markers,
            }
        )
    if short:
        reels.insert(
            0,
            {
                "id": "slice",
                "title": "9 秒对照" if len(short) == 2 else "9 秒选段",
                "sources": short,
                "frames": 270,
                "markers": _markers(plan) if short[-1]["id"] == "v2" else [],
            },
        )
    reports = {
        "slice": "animation_v2_qa_report.json",
        "first": "animation_v2_full_qa.json",
        "second": "animation_v2_episode02_qa.json",
    }
    for reel in reels:
        report = reports.get(reel["id"])
        if report and (root / report).is_file() and reel["sources"][-1]["id"] != "v1":
            reel["report"] = report
            reel["markers"].extend(_review_marks(_read(root / report)))
            reel["markers"].sort(key=lambda e: e[0])
        total = reel["frames"]
        if total is not None and (type(total) is not int or total <= 0):
            raise ValueError("Invalid clip length")
        for f, _, label in reel["markers"]:
            if type(f) is not int or f < 0 or (total and f >= total) or not isinstance(label, str):
                raise ValueError("Invalid clip marker")
    # Keep only measurements that appear on the page. Never infer a pass from missing data.
    result = qa.get("acceptance", {})
    frames = qa.get("evidence", {}).get("frames", {})
    geometry = qa.get("evidence", {}).get("geometry", {})
    evidence = dict(
        measures=result,
        baseline=qa.get("baseline", {}),
        decoded=frames.get("decoded"),
        errors=qa.get("spec", {}).get("aac_offset_samples", {}),
        detected={
            k: len(geometry[k])
            for k in ("gaze_over_45", "eye_out_of_frame", "planted_slips")
            if k in geometry
        },
        manual=[
            [MANUAL.get(x["category"], x["category"]), x["evidence"]] for x in qa.get("manual_review", [])
        ],
    )
    return dict(reels=reels, start=start, evidence=evidence, parts=PARTS, report=bool(qa))


def write(root: Path) -> Path:
    """Refresh the offline review and the Animation Studio entrypoint atomically per file."""
    root = Path(root)
    pages = (root / "animation_v2_review.html", root / "studio.html")
    for page in pages:
        if page.is_symlink() or (page.exists() and not page.read_bytes().startswith(HEADER.encode())):
            raise ValueError(f"Refusing to replace an unrelated review page at {page}")
    payload = json.dumps(_manifest(root), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    content = (HEADER + PAGE.replace("__DATA__", payload.replace("<", "\\u003c"))).encode()
    for page in pages:
        if page.exists() and page.read_bytes() == content:
            continue
        with NamedTemporaryFile(dir=root, delete=False) as tmp:
            tmp.write(content)
        Path(tmp.name).replace(page)
    return pages[0]


PAGE = r"""<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>卷卷照相馆 · V2 审片室</title>
<style>
:root{--ink:#152f31;--paper:#f6f4ed;--quiet:#506766;--panel:#fffcf6;--edge:#dbded5;--pine:#185e56;--gold:#ffcd66;--muted:#bfd1cf}
*{box-sizing:border-box}
html{font:15px/1.5 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:var(--paper);color:var(--ink)}
body,h1,h2,h3,figure,p{margin:0}
body{margin:auto;width:min(1152px,94%);padding-bottom:40px}
button,a,select,input,textarea{font:inherit}
button,a,select{cursor:pointer;transition:background .15s}
button{color:inherit;border:0;background:none;padding:7px 11px;border-radius:8px}
button:disabled{cursor:default;opacity:.45}
select{padding:6px;border:1px solid #466362;border-radius:8px;background:inherit;color:inherit}
a{color:var(--pine);text-underline-offset:4px}
button:focus-visible,select:focus-visible,input:focus-visible,textarea:focus-visible,a:focus-visible{outline:3px solid #ed9743;outline-offset:1px}
[hidden]{display:none!important}
.row{display:flex;align-items:center;gap:10px}
.wrap{flex-wrap:wrap}
.between{justify-content:space-between}
.mono,time{font:500 13px/1.5 ui-monospace,SFMono-Regular,monospace;font-variant-numeric:tabular-nums}
.eyebrow{font:700 11px/1.5 system-ui;letter-spacing:.16em;color:var(--pine)}
.muted,small{font-size:13px;color:var(--quiet)}
header{padding:18px 0 13px;border-bottom:1px solid var(--edge)}
header strong{font-size:17px;white-space:nowrap}
header svg{width:36px;color:var(--pine)}
header a{text-decoration:none;font-weight:650;font-size:14px}
h1{font:700 clamp(23px,2.3vw,32px)/1.35 Georgia,"Songti SC",serif}
h2{font-size:19px}
h3{font-size:15px}
#heading{margin:15px 0}
nav{gap:4px!important;flex-wrap:wrap}
nav button{color:var(--quiet);font-size:14px;font-weight:600}
nav button:hover,.tab:hover,.mark:hover,.note:hover{background:#f1ede2}
nav button[aria-pressed=true],.primary{background:var(--pine);color:white}
main{display:grid;grid-template-columns:minmax(0,1.87fr) minmax(330px,1fr);gap:18px;align-items:stretch}
#screen{padding:15px;background:#10292d;border-radius:20px;color:white;min-width:0}
#deck{display:flex;justify-content:center;gap:10px}
figure{width:min(100%,clamp(230px,31.5vh,350px));min-width:0}
figcaption{font-weight:600;padding:0 3px 8px;color:#d7e7e5;font-size:13px}
figcaption span{color:var(--gold);font-size:12px}
video{cursor:pointer;display:block;background:#081619;border-radius:10px;aspect-ratio:9/16;object-fit:contain;width:100%}
#screen a{color:var(--gold)}
#screen small{color:var(--muted)}
#progress{display:block;width:100%;height:19px;margin:9px 0;accent-color:var(--gold)}
#toolbar{justify-content:center;gap:6px}
#toolbar button,#toolbar select{font-weight:650;padding:8px 11px;background:#223f43;border:0}
#toolbar button:hover{background:#37595a}
#toolbar #play{background:var(--gold);color:#193732;min-width:78px}
#toolbar option{color:white;background:#193732}
#clock{color:var(--gold);font-size:14px;padding-top:11px}
#elapsed{color:#e8edeb}
#notice{color:#ffdfac;font-size:13px}
.side,.evidence{border:1px solid var(--edge);background:var(--panel);border-radius:20px;min-width:0;overflow:hidden}
.side{display:flex;flex-direction:column;min-height:380px;contain:size}
.tabs{border-bottom:1px solid var(--edge);padding:0 14px;gap:20px}
.tab{font-weight:690;padding:17px 0 12px;border-radius:0;border-bottom:3px solid transparent;color:var(--quiet)}
.tab[aria-selected=true]{color:var(--pine);border-color:var(--pine)}
#markers,#comments{flex:1;display:flex;flex-direction:column;min-height:0}
#filters{gap:4px;padding:12px}
#filters button{font-size:13px;font-weight:600;padding:6px 10px;color:var(--quiet)}
#filters button[aria-pressed=true]{background:#dcece3;color:var(--pine)}
#events,#entries{overflow:auto;min-height:192px;height:0;flex:1;scrollbar-color:#a5bebb transparent;scrollbar-width:thin}
.mark,.note{width:100%;border-radius:0;text-align:left;padding:11px 15px;border-top:1px solid #eeece5;gap:12px}
.mark time,.note time{font-weight:650;color:var(--pine);white-space:nowrap}
.mark span{flex:1}
.mark small{font-size:12px}
.mark[aria-current=true]{background:#feefc8;box-shadow:inset 4px 0 #eda33c}
#markerHint,#commentHint,#noteStatus,.pad{padding:12px 16px}
#markerHint{border-top:1px solid var(--edge)}
#comments textarea{color:var(--ink);background:white;width:100%;border:1px solid #a1b6ad;padding:10px;border-radius:10px;resize:vertical;min-height:76px;margin:8px 0}
#comments .actions button{font-size:13px;font-weight:600}
#entries{min-height:118px}
#entries button{padding:0;text-align:left}
.note p{overflow-wrap:anywhere;white-space:pre-wrap;font-size:14px}
.note>button:first-child{flex:1;min-width:0}
.note .remove{color:#a43e25}
#links{margin:11px 0 18px;font-size:13px;column-gap:16px}
.evidence{padding:22px}
#cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:16px 0}
.stat{background:#eaf0e9;border-radius:12px;padding:14px}
.stat strong{font-size:clamp(19px,2vw,28px);font-weight:660;color:var(--pine);display:block;margin:4px 0}
#delays>span{border-radius:8px;background:#f8ebcd;padding:8px 11px;font-size:14px}
details{border-top:1px solid var(--edge);padding-top:14px;margin-top:14px}
summary{font-weight:680;cursor:pointer}
#manual{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:24px}
#manual p{font-size:14px;padding:10px 0;color:var(--quiet)}
#manual b{color:var(--ink);margin-right:8px}
footer{text-align:center;margin:22px 0}
@media(max-width:1040px){#heading{align-items:flex-start;flex-direction:column}.eyebrow{display:none}#toolbar{flex-wrap:wrap}}
@media(max-width:840px){main{grid-template-columns:1fr}.side{height:420px}#cards{grid-template-columns:1fr 1fr}
  figure{width:min(100%,clamp(220px,31vh,300px))}#toolbar button,#toolbar select{font-size:14px;padding:9px}
  .evidence{padding:16px}#manual{grid-template-columns:1fr}}
@media(max-width:540px){body{width:95%}header{padding:11px 3px}header strong{font-size:15px}header svg{width:30px}
  #heading{gap:9px;margin:11px 0}#screen{padding:10px}#deck{gap:7px}
  #toolbar{gap:4px}#toolbar button,#toolbar select{padding:9px 6px;font-size:13px}#toolbar #play{min-width:54px}
  #filters{padding:9px}nav button,#filters button{padding:6px 8px;font-size:13px}
  .stat{padding:10px}#cards{gap:8px}.stat strong{font-size:18px}.mono,#clock{font-size:12px}
  #links small,footer{display:none}#links{margin:5px 0 12px}#comments .actions button{padding:8px}
  .evidence h2{font-size:17px}.tab{padding-top:13px}#markerHint{font-size:12px}}
</style>
<header class="row between">
  <div class="row"><svg viewBox="0 0 40 34" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true">
  <path d="M3 11Q3 7 7 7H11L15 3H25L29 7H33Q37 7 37 11V27Q37 31 33 31H7Q3 31 3 27Z"/>
  <path d="M20 19C20 15 26 17 24 21C21 26 13 23 13 18C13 8 28 9 28 19Q28 25 22 26"/><path d="M7 12H11"/></svg>
  <strong>卷卷照相馆</strong><span class="eyebrow">CURLY’S PHOTO STUDIO</span></div>
  <a href="#evidence">检测与复核 ↓</a>
</header>
<div id="heading" class="row between">
  <h1 id="title">动作审片室</h1>
  <nav id="switch" class="row" aria-label="切换影片"></nav>
</div>
<main>
  <section id="screen" aria-label="视频播放器">
    <div id="deck"></div>
    <div id="clock" class="row between mono"><span id="frame"></span><span id="elapsed"></span></div>
    <input id="progress" type="range" min="0" step="1" value="0" aria-label="跳转到帧">
    <div id="toolbar" class="row">
      <button id="prev" title="上一帧（左方向键）">‹ 上帧</button>
      <button id="play" title="播放或暂停（空格键）">▶ 播放</button>
      <button id="next" title="下一帧（右方向键）">下帧 ›</button>
      <select id="rate" aria-label="播放速度"><option value="0.25">0.25×</option><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="1.5">1.5×</option></select>
      <select id="audio" aria-label="监听声轨"></select>
    </div>
    <p id="notice" role="status"></p>
  </section>
  <aside class="side">
    <div class="row tabs">
      <button class="tab" id="showMarks" aria-selected="true">关键动作</button>
      <button class="tab" id="showNotes" aria-selected="false">审片备注 <span id="count">0</span></button>
    </div>
    <section id="markers">
      <div class="row wrap" id="filters"></div><div id="events"></div>
      <p class="muted" id="markerHint"></p>
    </section>
    <section id="comments" hidden>
      <div class="pad">
        <label for="draft" id="anchor"></label>
        <textarea id="draft" maxlength="2000" placeholder="记下动作、表情或音效的修改意见"></textarea>
        <div class="row between wrap actions">
          <button id="add" class="primary">标记此帧</button>
          <div><button id="load">导入 JSON</button><button id="save">导出 JSON</button></div>
        </div>
        <input type="file" id="choose" accept=".json,application/json" hidden>
      </div>
      <div id="entries"></div><p id="noteStatus" class="muted" role="status">关闭页面前请导出备注。</p>
    </section>
  </aside>
</main>
<div id="links" class="row wrap"></div>
<section class="evidence" id="evidence">
  <div class="row between wrap"><h2>9 秒选段 · 检测与复核</h2><a id="qaLink" hidden>打开检测报告 ↗</a></div>
  <div id="cards"></div><div class="row wrap" id="delays"></div>
  <p class="muted" id="explain"></p>
  <details hidden><summary>需要人工观看的项目</summary><div id="manual"></div></details>
</section>
<footer class="muted">Space 播放或暂停　·　← → 逐帧　·　所有帧号从 0 开始　·　30 fps</footer>
<script id="manifest" type="application/json">__DATA__</script>
<script>
'use strict';
const el=id=>document.getElementById(id), model=JSON.parse(el('manifest').textContent);
const reels=model.reels, fps=30;
const node=(tag,text,cls)=>{
  const item=document.createElement(tag);
  if(text!==undefined) item.textContent=text;
  if(cls) item.className=cls;
  return item;
};
const button=(text,action,cls)=>{
  const item=node('button',text,cls);
  item.onclick=action;
  return item;
};
const frameLabel=n=>'F'+String(n).padStart(3,'0');
const pad=n=>String(n).padStart(2,'0');
const stamp=n=>[Math.floor(n/1800),Math.floor(n/30)%60,n%30].map(pad).join('∶');
const clamp=(x,lo,hi)=>Math.min(hi,Math.max(lo,x));
let active, videos=[], frame=0, playing=false, raf, sequence=0, filter, highlighted;
const sound=el('audio'), speed=el('rate');
const leader=()=>videos.find(v=>!v.muted)||videos.at(-1);
const mediaFrame=()=>Math.floor(leader().currentTime*fps+1e-6);
const last=()=>active.frames-1;
const setMessage=text=>{el('notice').textContent=text};
function paint(f){
  frame=clamp(f,0,last());
  el('progress').value=frame;
  el('frame').textContent=frameLabel(frame)+' / '+last();
  el('elapsed').textContent=stamp(frame)+(active.id==='slice'?'  ·  正片 '+stamp(model.start+frame):'');
  el('anchor').textContent=active.title+'  ·  '+frameLabel(frame);
  const list=el('events'), rows=[...list.children];
  const position=rows.filter(b=>Number(b.dataset.frame)<=frame).at(-1)?.dataset.frame;
  const row=rows.find(b=>position!==undefined&&b.dataset.frame===position);
  if(row!==highlighted){
    if(highlighted) highlighted.setAttribute('aria-current','false');
    highlighted=row;
    if(row){
      row.setAttribute('aria-current','true');
      if(playing&&!list.matches(':hover')){
        const top=row.getBoundingClientRect().top-list.getBoundingClientRect().top;
        if(top<0||top+row.clientHeight>list.clientHeight)list.scrollTop+=top-list.clientHeight/3;
      }
    }
  }
}
function stop(){
  sequence++;
  playing=false;
  cancelAnimationFrame(raf);
  videos.forEach(v=>v.pause());
  el('play').textContent='▶ 播放';
}
function seek(f){
  if(!active.frames)return;
  stop();
  paint(f);
  // Stay inside the frame's presentation interval even on subframe time bases.
  for(const v of videos) if(v.readyState>=1) v.currentTime=(frame+.35)/fps;
}
function tick(){
  if(!playing) return;
  const main=leader(), t=main.currentTime;
  paint(mediaFrame());
  for(const v of videos){
    if(v===main || v.seeking || v.ended) continue;
    const drift=t-v.currentTime;
    // Repeated seeks force a long GOP decode on both streams. Correct small
    // drift on the muted follower without disturbing the monitored soundtrack.
    const base=Number(speed.value);
    if(Math.abs(drift)>.20) v.currentTime=t;
    else {
      const adjusted=base*(1+(Math.abs(drift)<.007 ? 0 : clamp(drift*3,-.14,.14)));
      if(Math.abs(adjusted-v.playbackRate)>.005) v.playbackRate=adjusted;
    }
  }
  raf=requestAnimationFrame(tick);
}
function toggle(){
  if(!active?.frames) return;
  if(playing){seek(mediaFrame());return}
  if(frame===last()) seek(0);
  setMessage('');
  const run=++sequence;
  playing=true;
  el('play').textContent='Ⅱ 暂停';
  videos.forEach(v=>{v.playbackRate=Number(speed.value)});
  Promise.all(videos.map(v=>v.play())).then(()=>{
    if(run===sequence) tick();
  }).catch(()=>{
    if(run!==sequence) return;
    stop();setMessage('浏览器无法播放此片。可打开下方的本地 MP4 链接。');
  });
}
function audio(){
  videos.forEach(v=>{
    v.muted=v.id!==sound.value;
    v.playbackRate=Number(speed.value);
    el('sound-'+v.id).textContent=v.muted?'':'● 监听';
  });
}
function marks(category){
  filter=category;
  const list=el('events'), box=el('filters');
  box.replaceChildren();list.replaceChildren();
  const categories=[...new Set(active.markers.map(m=>m[1]))];
  if(categories.length>1){
    for(const name of ['全部',...categories]){
      const btn=button(name,()=>marks(name));
      btn.setAttribute('aria-pressed',name===filter);
      box.append(btn);
    }
  }
  box.hidden=categories.length<=1;
  const visible=active.markers.filter(m=>m[1]===filter||filter==='全部');
  for(const [f,kind,name] of visible){
    const btn=button('',()=>{
      seek(f);
      if(el('deck').getBoundingClientRect().bottom<100) el('screen').scrollIntoView({block:'nearest'});
    },'mark row');
    btn.dataset.frame=f;
    btn.append(node('time',frameLabel(f)),node('span',name),node('small',kind));
    list.append(btn);
  }
  if(!visible.length) list.append(node('p','这段影片暂无分段标记，可使用进度条逐帧审阅。','muted pad'));
  el('markerHint').textContent=active.id==='slice'&&active.sources.length===2 ?
      '按 V2 编排定位，V1 同步显示相同帧号。':'选择一行跳到对应帧，按空格播放。';
  list.scrollTop=0;
  if(active.frames) paint(frame);
}
function switchTab(notes){
  el('showMarks').setAttribute('aria-selected',!notes);
  el('showNotes').setAttribute('aria-selected',notes);
  el('markers').hidden=notes;
  el('comments').hidden=!notes;
}
function controls(ready){
  for(const id of ['prev','next','play','add','progress']) el(id).disabled=!ready;
}
function openReel(reel){
  stop();
  active=reel; frame=0;
  controls(false);
  el('frame').textContent=el('elapsed').textContent='';
  el('title').textContent=reel.id==='slice'?'就差这一根！':reel.title;
  setMessage('');
  for(const btn of el('switch').children) btn.setAttribute('aria-pressed',btn.dataset.reel===reel.id);
  el('deck').replaceChildren();sound.replaceChildren();el('links').replaceChildren();
  switchTab(false);marks('全部');
  const pair=reel.sources.length>1;
  videos=reel.sources.map(({id,title,src})=>{
    const v=node('video'), figure=node('figure'), cap=node('figcaption',title,'row between');
    const badge=node('span');
    badge.id='sound-'+id;
    cap.append(badge);
    v.id=id;v.playsInline=true;v.preload='auto';v.muted=true;
    v.setAttribute('aria-label',title);
    v.onclick=toggle;
    v.onloadedmetadata=()=>{
      if(!videos.includes(v))return;
      const count=Math.round(v.duration*fps);
      if(!active.frames)active.frames=count;
      if(!videos.every(item=>item.readyState>=1))return;
      if(!videos.every(item=>Math.round(item.duration*fps)===active.frames)){
        stop();setMessage('视频时长与帧表有差异，请检查版本。');return;
      }
      controls(true);el('progress').max=last();seek(frame);
    };
    v.onerror=()=>{if(videos.includes(v)){stop();controls(false);setMessage('视频读取失败，请检查同目录下的 '+src)}};
    v.onended=()=>{if(playing&&videos.includes(v)) seek(last())};
    v.src=src;
    figure.append(cap,v);
    el('deck').append(figure);
    sound.add(new Option(pair?title.split(' ')[0]+' 声音':'原声',id));
    const link=node('a','打开'+title+' ↗');
    link.href=src;link.target='_blank';link.rel='noopener';el('links').append(link);
    return v;
  });
  sound.add(new Option('静音','mute'));
  sound.value=reel.sources.at(-1).id;
  audio();
  if(reel.report){
    const report=node('a','本片检测报告 ↗');report.href=reel.report;
    report.target='_blank';report.rel='noopener';el('links').append(report);
  }
  el('links').append(node('small',pair?'同步对照　·　30 fps　·　从第 0 帧起算':'30 fps　·　从第 0 帧起算'));
}
el('progress').oninput=e=>seek(Number(e.target.value));
el('prev').onclick=()=>seek(frame-1);
el('next').onclick=()=>seek(frame+1);
el('play').onclick=toggle;
speed.onchange=audio;sound.onchange=audio;
el('showMarks').onclick=()=>switchTab(false);
el('showNotes').onclick=()=>{if(playing)seek(mediaFrame());switchTab(true)};
document.addEventListener('keydown',e=>{
  if(e.altKey||e.metaKey||e.ctrlKey||e.target.matches('textarea,input,select')||el('play').disabled)return;
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
    e.preventDefault();seek(frame+(e.key==='ArrowRight'?1:-1));
  }else if(e.code==='Space'&&!e.target.matches('a,summary')){
    e.preventDefault();toggle();
  }
});
const notes=[], draft=el('draft'), statusText=el('noteStatus');
const nameOf=id=>reels.find(r=>r.id===id);
let dirty=false;
function drawNotes(){
  dirty=true;
  const box=el('entries');box.replaceChildren();
  el('count').textContent=notes.length;
  notes.forEach((note,i)=>{
    const reel=nameOf(note.reel);
    const row=node('div',undefined,'row note');
    const action=button('',()=>{
      if(active!==reel) {openReel(reel);switchTab(true)}
      seek(note.frame);
    });
    action.append(node('time',reel.title+' · '+frameLabel(note.frame)),node('p',note.text));
    const remove=button('移除',()=>{notes.splice(i,1);drawNotes();statusText.textContent='已移除。请重新导出备注。'},'remove');
    row.append(action,remove);box.append(row);
  });
}
el('add').onclick=()=>{
  const text=draft.value.trim();
  if(!text||notes.length>=500){statusText.textContent=text?'最多可保存 500 条备注。':'请先填写备注。';return}
  if(playing)seek(mediaFrame());
  notes.unshift({reel:active.id,frame,text});
  draft.value='';drawNotes();
  statusText.textContent='已标记此帧。离开前请导出 JSON。';
};
const notesFormat='vagent.animation-notes/2';
el('save').onclick=()=>{
  const data={format:notesFormat,fps,notes};
  const link=node('a');
  if(draft.value.trim()){
    statusText.textContent='请先标记当前帧或清空草稿，再导出备注。';return;
  }
  link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  link.download='curly-v2-notes.json';link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  dirty=false;
  statusText.textContent='已请求导出 '+notes.length+' 条备注。';
};
el('load').onclick=()=>el('choose').click();
el('choose').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file)return;
  try{
    if(file.size>5000000)throw Error();
    const data=JSON.parse(await file.text());
    if(data.format!==notesFormat||data.fps!==fps||!Array.isArray(data.notes)||data.notes.length>500)throw Error();
    const added=[];
    for(const note of data.notes){
      const reel=nameOf(note.reel);
      if(!reel||!reel.frames||!Number.isInteger(note.frame)||note.frame<0||note.frame>=reel.frames||
         typeof note.text!=='string'||!note.text.trim()||note.text.length>2000)throw Error();
      const {frame,text}=note;
      if(![...notes,...added].some(n=>n.reel===reel.id&&n.frame===frame&&n.text===text)){
        added.push({reel:reel.id,frame,text});
      }
    }
    if(notes.length+added.length>500)throw Error();
    notes.push(...added);drawNotes();statusText.textContent='已合并 '+added.length+' 条新备注。';
  }catch{statusText.textContent='导入失败。请检查版本、影片、帧号与备注内容。'}
};
window.addEventListener('beforeunload',e=>{if(dirty||draft.value.trim()){e.preventDefault();e.returnValue=''}});
function evidence(){
  const {measures:m,baseline:b,manual,decoded,errors,detected}=model.evidence;
  const cards=el('cards'),chips=el('delays');
  if(!model.report){
    cards.hidden=true;
    el('explain').textContent='当前目录尚无选段检测报告，待渲染后重新生成审片页。';
    return;
  }
  const link=el('qaLink');link.href='animation_v2_qa_report.json';link.target='_blank';link.rel='noopener';link.hidden=false;
  const stat=(name,value,note)=>{
    const card=node('div',undefined,'stat');
    card.append(node('small',name),node('strong',value),node('small',note));cards.append(card);
  };
  const mm=x=>Number.isFinite(x)?x.toFixed(2)+' mm':'未测量';
  if(m.contact_frames){
    stat('V1 · 梳齿距离中位数',mm(b.median_tooth_axis_mm),b.frames?'基准 '+b.frames+' 帧':'缺少基准');
    stat('V2 · 梳齿距离中位数',mm(m.median_tooth_axis_mm),'接触段 '+m.contact_frames+' 帧');
  }
  if(m.hold_frames)stat('喜剧停顿',m.hold_frames+' 帧',(m.hold_frames/fps).toFixed(2)+' 秒');
  const offsets=Object.values(errors).filter(Number.isFinite);
  if(offsets.length)stat('音轨编码偏移上限',Math.max(...offsets.map(Math.abs))+' 采样点','已抽查 '+offsets.length+' 处');
  if(Number.isInteger(m.cue_frame)){
    chips.append(node('b','回弹 '+frameLabel(m.cue_frame)));
    for(const [part,n] of Object.entries(m.measured_delays||{})){
      const label=model.parts[part]||part;
      chips.append(node('span',label+(Number.isFinite(n)?' +'+n+' 帧':' 未测得')));
    }
  }
  const gates=Object.values(m.gates||{});
  const texts=['梳齿距离按梳齿轴采样点到变形羽毛表面的最短距离统计。'];
  if(decoded)texts.push('实际解码 '+decoded+' 帧。');
  if(gates.length)texts.push('动作检测通过 '+gates.filter(Boolean).length+' / '+gates.length+' 项。');
  if('planted_slips' in detected)texts.push('脚底滑动候选 '+detected.planted_slips+' 处。');
  if('eye_out_of_frame' in detected)texts.push('眼睛出框候选 '+detected.eye_out_of_frame+' 处。');
  if('gaze_over_45' in detected)texts.push('目光偏差超过 45° 的候选 '+detected.gaze_over_45+' 处。');
  el('explain').textContent=texts.join(' ');
  el('explain').style.marginTop='14px';
  if(manual.length)el('manual').parentElement.hidden=false;
  for(const [label,line] of manual){
    const p=node('p');p.append(node('b',label),line);el('manual').append(p);
  }
}
for(const reel of reels){
  const btn=button(reel.title,()=>openReel(reel));
  btn.dataset.reel=reel.id;el('switch').append(btn);
}
if(reels.length)openReel(reels[0]);
else{controls(false);setMessage('当前目录没有完成的视频。重新生成审片页后即可播放。')}
evidence();
</script></html>
"""
