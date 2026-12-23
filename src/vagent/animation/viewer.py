"""Offline shot browser. Edited boards are downloaded explicitly, never run as code."""

import json
from pathlib import Path

from .board import ASSETS, Board
from .family import CHOICES, FamilyBoard, read_board


def write_viewer(board: Board | FamilyBoard, folder: Path, times, movie=None):
    choices = CHOICES if isinstance(board, FamilyBoard) else ASSETS
    if board.format == "vagent.wild/1":
        from .wild import CHOICES as choices
    payload = json.dumps(
        dict(board=board.model_dump(), choices=choices, times=times, movie=movie.name if movie else None),
        ensure_ascii=False,
    )
    safe = payload.replace("<", "\\u003c")
    (folder / "studio.html").write_text(PAGE.replace("__DATA__", safe), encoding="utf-8")


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VAgent Animation Studio</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1380px;background:#111717;color:#f5f4eb;font:15px/1.6 system-ui;padding:24px 4vw}
header,nav,.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{padding-bottom:15px;border-bottom:1px solid #33403e;letter-spacing:.05em}
small,label,p{color:#acbfba;font-size:14px}strong{color:#ffce83}
button,input,textarea,select,a{font:inherit;border:0;background:#24302f;color:inherit;padding:9px 12px;border-radius:8px;text-decoration:none}
button,a,select{cursor:pointer}button:hover,a:hover,button.active{background:#385451}
#save{background:#ffc680;color:#1a2320;font-weight:700}
main{display:grid;grid-template-columns:min(36vw,39vh) 1fr;gap:4vw;margin:26px 0}
figure{position:relative;margin:0}figure>*{width:100%;border-radius:12px;display:block}
video{aspect-ratio:9/16;background:#090f0f}
[hidden]{display:none!important}h1{font-size:clamp(22px,3vw,38px);margin:.3em 0}
section{min-width:0}textarea{resize:vertical;width:100%;color:#ffedc8;margin-top:8px;font-size:18px}
#fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(115px,1fr));gap:12px}
select,input{display:block;width:100%;margin-top:5px;color:#fff}
#strip{display:flex;gap:8px;overflow:auto;padding:6px 4px 16px}
#strip button{width:90px;flex:none;padding:5px;font-size:13px;color:#d8e5df}
#strip img{width:100%;display:block;border-radius:5px;margin-bottom:4px}
#strip .active{outline:2px solid #ffc680}
#status{font-size:14px;color:#ffce83}
@media(max-width:720px){main{grid-template-columns:1fr}figure{width:49vw;margin:auto}nav{gap:6px}}
</style>
<header><b><strong>VAGENT</strong>　Animation Studio</b>
<nav><a href="shots.jpg" target="_blank">分镜总览</a><a id="play">查看成片</a><button id="save">导出分镜 JSON</button></nav></header>
<main><figure><img id="still" alt="分镜预览"><video controls hidden playsinline></video></figure>
<section><div class="row"><small id="count"></small><nav><button id="prev">← 上一镜</button><button id="next">下一镜 →</button></nav></div>
<h1></h1><div id="strip"></div><label>台词或旁白<textarea rows="2"></textarea></label>
<div id="fields"></div>
<p id="status">画面为上次渲染的快照。改动后导出 JSON，用 animation preview 或 render 的 --board 选项载入。</p>
</section></main>
<script type="application/json" id="payload">__DATA__</script>
<script>
const q=s=>document.querySelector(s), {board,choices,times,movie}=JSON.parse(q('#payload').textContent);
const names={mom:'妈妈',ming:'小明',shadow:'墙面投影',side:'桌面侧拍',toy:'恐龙特写',experiment:'实验全景',over:'斜侧',pair:'双人近景',
 play:'玩耍',search:'寻找',think:'思考',explain:'讲解',lift:'拿起',grow:'放大',shrink:'缩小',idea:'灵光一现',reflect:'反思',compare:'比较',recall:'回忆',test:'实验',
 animal:'动物',robot:'机器人',both:'两位',narrator:'旁白',walk:'走路',run:'奔跑',nod:'点头',spin:'转圈',jump:'跳跃',call:'呼救',
 broken:'车轮损坏',repair:'装木轮',wave:'挥手',roll:'滚动',listen:'倾听',talk:'交谈',watch:'眺望',point:'指引',climb:'上坡',discover:'发现',
 forest:'森林',meadow:'草地',sunset:'日落',moonlight:'月夜',wide:'全景',two:'双人',insert:'道具特写',follow:'跟拍',reverse:'背影',
 happy:'开心',worried:'担忧',curious:'好奇',calm:'平静',fox:'狐狸',rabbit:'兔子',bear:'熊'};
const keys={speaker:'声音',subject:'出镜',performer:'动作主体',action:'动作',world:'场景',camera:'镜头',mood:'表情',animal:'全片角色',pause:'停顿（秒）'};
if(board.format==='vagent.family/1'){
 delete keys.animal;delete keys.subject;delete keys.world;keys.concept='概念';
}
if(board.format==='vagent.wild/1'){
 delete keys.animal; delete keys.subject; delete keys.performer;
 Object.assign(names,{mother:'母狼',surge:'洪峰',drink:'俯身',chase:'追蝶',nuzzle:'依偎',wipe:'拭鼻',warn:'警告',fall:'树倒',howl:'呼唤',reveal:'揭晓',storm:'风暴',after:'雨后',memory:'回忆',overcast:'阴天',flood:'洪水',dusk:'暮色'});
}
const still=i=>'build/frame-'+String(i+2).padStart(4,'0')+'.jpg';
let index=0;
q('h1').textContent=board.title;
q('#play').hidden=!movie;
if(movie)q('#play').href=movie;
const video=q('video');
if(movie){video.poster='build/cover.jpg';video.src=movie;video.hidden=false;q('#still').hidden=true}
function dirty(){q('#status').textContent='改动尚未渲染。请导出分镜 JSON，再用 --board 载入。'}
board.shots.forEach((s,i)=>{
 const b=document.createElement('button'),img=new Image();
 img.src=still(i);img.alt=s.action;b.append(img,String(i+1).padStart(2,'0')+' · '+times[i+1].toFixed(1)+'s');
 b.onclick=()=>select(i);q('#strip').append(b)
});
function select(i,seek=true){
 index=Math.max(0,Math.min(board.shots.length-1,i));
 const s=board.shots[index];
 q('#count').textContent='SHOT '+(index+1)+' / '+board.shots.length+'　·　'+board.lang.toUpperCase();
 if(movie){if(seek){video.pause();video.currentTime=times[index+1]}}else q('#still').src=still(index);
 const strip=q('#strip');Array.from(strip.children).forEach((el,i)=>el.classList.toggle('active',i===index));
 strip.scrollLeft=strip.children[index].offsetLeft-strip.firstChild.offsetLeft-strip.clientWidth/2+45;
 q('textarea').value=s.text;q('textarea').oninput=e=>{s.text=e.target.value;dirty()};
 q('#fields').replaceChildren();
 for(const [key,label] of Object.entries(keys)){
   const wrap=document.createElement('label');wrap.textContent=label;
   const model=key==='animal'?board:s;
   const input=document.createElement(key==='pause'?'input':'select');
   if(key==='pause'){input.type='number';input.min=0;input.max=8;input.step=.01}
   else for(const val of choices[key]||['animal','robot',...(key==='subject'?['both']:[])])
     input.add(new Option(names[val]||val,val));
   input.value=model[key];input.onchange=()=>{model[key]=key==='pause'?Number(input.value):input.value;dirty()};
   wrap.append(input);q('#fields').append(wrap);
 }
}
q('#prev').onclick=()=>select(index-1);q('#next').onclick=()=>select(index+1);
q('#save').onclick=()=>{
 const a=document.createElement('a');a.download='animation-edited.json';
 a.href=URL.createObjectURL(new Blob([JSON.stringify(board,null,2)],{type:'application/json'}));
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
};
select(0,false)
</script></html>"""


def library(root: Path):
    """List local projects with previews, including drafts. Preserve unrelated index files."""
    from html import escape
    from urllib.parse import quote
    import warnings
    import subprocess

    from .publishing import FORMATS, SERIES, write_notes
    from .metal import selected as metal_project

    path = root / "index.html"
    if path.is_symlink() or (path.exists() and not path.read_bytes().startswith(LIBRARY_MARK.encode())):
        raise ValueError(f"Refusing to replace an unrelated index at {path}")
    cards = []
    for folder in sorted(root.iterdir()):
        if folder.is_symlink() or not (folder / "animation.json").is_file():
            continue
        if not (folder / "studio.html").is_file():
            continue
        try:
            data = (folder / "build/board.json").read_bytes()
            doc = json.loads(data)
            kind = doc.get("format") if isinstance(doc, dict) else None
            if metal_project(doc):
                from .metal.viewer import gallery_card

                cards.append(gallery_card(folder, doc))
                continue
            if kind == "vagent.cinema.episode/1":
                from .cinema_ep2.screening import ScreenBoard
                board = ScreenBoard.model_validate(doc)
            elif kind == "vagent.cinema/3":
                from .cinema_v3.project import Recipe
                board = Recipe.model_validate(doc)
            elif kind == "vagent.animation/2":
                from .v2.project import Board as ProductionBoard
                board = ProductionBoard.model_validate(doc)
            elif kind == "vagent.curly.episode/1":
                from .curly.full_project import CurlyEpisode
                board = CurlyEpisode.model_validate(doc)
            elif kind == "vagent.curly/1":
                # Gallery only. This silent Blender project has a dedicated shot editor.
                from .curly.project import CurlyBoard
                board = CurlyBoard.model_validate(doc)
            else:
                board = read_board(data)
        except (OSError, ValueError):
            continue
        cinema = kind in ("vagent.cinema/3", "vagent.cinema.episode/1")
        silent = cinema or kind in ("vagent.animation/2", "vagent.curly/1", "vagent.curly.episode/1")
        lang = "无对白" if silent else ("中文" if board.lang == "zh" else "英文")
        prefix = quote(folder.name)
        image = "build/frame-0001.jpg"
        if kind == "vagent.cinema.episode/1" and (folder / "build/preview_cover.jpg").is_file():
            image = "build/preview_cover.jpg"
        movie = board.movie if kind == "vagent.animation/2" else f"animation_{board.lang}.mp4"
        link = ""
        if (folder / movie).is_file() and (folder / "rendered.json").is_file():
            label = "播放样片" if kind == "vagent.curly/1" else "播放成片"
            link = f'<a class="play" href="{prefix}/{movie}">▶ {label}</a>'
            if (folder / "rendered.json").read_bytes() == (folder / "build/board.json").read_bytes():
                for candidate in ("build/cover.jpg", "cover.jpg"):
                    if (folder / candidate).is_file():
                        image = candidate
                        break
            else:
                link = f'<a href="{prefix}/{movie}">播放上版成片</a>'
            if (folder / "motion_plan.json").is_file() or (folder / "build/motion_review.json").is_file():
                from ..qa.motion_review import LABELS, write_checks

                try:
                    cut = json.loads((folder / "rendered.json").read_bytes())
                    result = write_checks(folder, cut, movie=folder / movie, enforce=False)
                    if result["checks"]:
                        label = escape("动作" + LABELS[result["status"]])
                        link += f'<a href="{prefix}/build/motion_review.md">{label}</a>'
                except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                    warnings.warn(f"Cannot verify motion for {folder.name}: {exc}", stacklevel=2)
            notes = folder / "publish_notes.md"
            # Independently rendered episodes can reach the library without a Cinema hook.
            if not notes.exists() and kind in FORMATS and board.title.startswith(SERIES):
                try:
                    if (folder / movie).stat().st_size:
                        write_notes(folder)
                except (OSError, ValueError) as exc:
                    warnings.warn(f"Cannot prepare posts for {folder.name}: {exc}", stacklevel=2)
            if notes.is_file() and not notes.is_symlink():
                link += f'<a href="{prefix}/publish_notes.md">发布文案</a>'
        view_label = "逐帧审片" if cinema or kind == "vagent.animation/2" else "分镜编辑"
        if cinema and not link and (folder/"preview.mp4").is_file():
            link = f'<a class="play" href="{prefix}/preview.mp4">▶ 播放预览</a>'
            draft = folder / "publish_notes_draft.md"
            if draft.is_file() and not draft.is_symlink():
                link += f'<a href="{prefix}/publish_notes_draft.md">文案草稿</a>'
        landscape = ' style="aspect-ratio:16/9"' if cinema else ""
        unit = "个节拍" if kind == "vagent.cinema/3" else "镜"
        card = f"""<article>
        <a href="{prefix}/studio.html"><img{landscape} alt="{escape(board.title)}" src="{prefix}/{image}"></a>
        <div><small>{lang}　/　{len(board.shots)} {unit}　/　{escape(folder.name)}</small>
        <h2>{escape(board.title)}</h2>
        <nav><a href="{prefix}/studio.html">{view_label}</a>{link}</nav></div></article>"""
        cards.append((len(board.shots), card))
    if not cards:
        raise ValueError("No animation previews found. Run animation preview or render first.")
    body = "".join(card for _, card in sorted(cards, reverse=True))
    path.write_text(LIBRARY_MARK + LIBRARY + body + "</main></html>", encoding="utf-8")
    return path


LIBRARY_MARK = "<!doctype html><!-- vagent.animation.library/1 -->"
LIBRARY = """<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VAgent Animation Studio · 作品库</title>
<style>
*{box-sizing:border-box}body{background:#101816;color:#fff9e9;font:16px/1.4 system-ui;max-width:1170px;margin:auto;padding:4vh 5vw}
header{border-bottom:1px solid #354540;margin-bottom:26px}header b,small{color:#a6c8bb;letter-spacing:.1em}
h1{margin:10px 0 23px;font-size:clamp(28px,5vw,52px);letter-spacing:-.045em}span{color:#ffca85}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,265px),1fr));gap:22px}
article{background:#1b2926;overflow:hidden;border-radius:16px;display:flex;flex-direction:column}
img{width:100%;display:block;aspect-ratio:9/14;object-fit:cover;object-position:top}
div{padding:16px;display:flex;flex-direction:column;flex:1}h2{font-size:20px;line-height:1.25;margin:8px 0 19px}
nav{display:flex;gap:9px;flex-wrap:wrap;margin-top:auto}a{color:inherit;text-decoration:none}
nav a{background:#334c43;border-radius:8px;padding:10px 12px;font-size:14px;font-weight:600}
.play{background:#ffca85;color:#17211e}a:hover{filter:brightness(1.12)}
</style><header><b>本地作品库　 /　 3D 动画工作室</b>
<h1><span>VAgent</span> Animation Studio</h1></header><main>"""
