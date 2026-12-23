"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const buttons = (selector, fn) => document.querySelectorAll(selector).forEach(b => b.onclick=()=>fn(b));
const token = document.querySelector('meta[name=studio]').content;
const movie=$("movie");
let projects=[], data, board, plan, qa, assets=[], models=[], current=0, tab="edit", mode="screen";
let count=0, loading=false, dirty=false, scale=1, linking=null, activeMedia="source", focused=null, epoch=0;
const shot=()=>board.shots[current];
const scope=()=>({project:$("project").value,lang:$("lang").value});
const selected=()=>({...scope(),version:data.version,source:data.source});
const base=()=>({...scope(),source:data.source,parent:data.version});
const seconds=n=>(n/board.fps).toFixed(2)+"s";
const names={character:"角色",scene:"场景",audio:"声音",action:"动作",camera:"摄影",prop:"道具",lesson:"经验"};
function report(message, warn=false) {
  $("status").textContent=message; $("status").classList.toggle("warn",warn);
}
async function api(name,args={},message="读取项目…") {
  count++; $("status").classList.add("busy"); report(message);
  try {
    const response=await fetch("/api",{method:"POST",headers:{"Content-Type":"application/json","X-Studio":token},body:JSON.stringify({name,args})});
    const result=await response.json();
    if(!response.ok) throw Error(result.error||"请求失败");
    if(count===1) report("本地工程 · 原始素材受保护");
    return result;
  } finally {
    if(--count===0) $("status").classList.remove("busy");
  }
}
window.addEventListener("unhandledrejection",e=>{e.preventDefault();report(e.reason?.message||"操作失败",true)});
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue=""}});
function abandon(){return !dirty || confirm("当前镜头的改动尚未保存。放弃这些改动？")}
function options(items, chosen) {
  return items.map(([v,t])=>'<option value="'+esc(v)+'" '+(v===chosen?"selected":"")+'>'+esc(t)+'</option>').join("");
}
async function library(preferred) {
  const [lib,list,routes]=await Promise.all([api("library"),api("assets"),api("models")]);
  projects=lib.projects;assets=list.assets;models=routes.models;
  if(!projects.length){report("作品库为空，点击新建开始。");$("newProject").showModal();return}
  const target=projects.find(x=>x.project===preferred)||projects.find(x=>x.movie)||projects[0];
  $("project").innerHTML=options(projects.map(x=>[x.project,x.title+" · "+x.count+" 镜  /  "+x.project]),target.project);
  await switchProject();
}
async function switchProject() {
  const entry=projects.find(p=>p.project===$("project").value);
  $("lang").innerHTML=options(entry.languages.map(l=>[l,l==="zh"?"中文":"英文"]));
  await load(0);
}
async function load(index=current) {
  const request=scope(), change=++epoch;
  loading=true;movie.pause();document.querySelector(".work").inert=true;
  try{
    const doc=await api("open",request);
    const ver={...request,version:doc.version,source:doc.source};
    const [direction,checks]=await Promise.all([api("proposal",ver),api("checks",ver)]);
    if(change!==epoch||JSON.stringify(request)!==JSON.stringify(scope()))return;
    data=doc;board=data.board;plan=direction;qa=checks;dirty=false;linking=null;
    focused=request;current=Math.min(index,board.shots.length-1);
    $("foot").textContent=board.fps+" fps   ·   "+board.shots.length+" 镜  ·  "+seconds(plan.frames)+"  ·  "+(data.version==="base"?"原始分镜":data.version.slice(0,8))+
      (board.unbound?"  ·  样片和时间轴不符，已分离源片":board.estimated?"  ·  估算切点":board.trim?"  ·  开场已校正 "+board.trim+"s":"");
    rail(); source(); inspector(); showMode(mode);
    if(!board.video)report("分镜工程 · 可生成动态分镜，或为每镜添加本地短片再合成");
  } catch(err){
    if(change!==epoch)return;
    if(focused){$("project").value=focused.project; $("lang").innerHTML=options(projects.find(x=>x.project===focused.project).languages.map(l=>[l,l==="zh"?"中文":"英文"]),focused.lang)}
    throw err;
  } finally {if(change===epoch){loading=false;document.querySelector(".work").inert=false}}
}
$("project").onchange=()=>{if(abandon())return switchProject();$("project").value=focused.project};
$("lang").onchange=()=>{if(abandon())return load(0);$("lang").value=focused.lang};
$("create").onclick=()=>{if(abandon())$("newProject").showModal()};
$("cancel").onclick=()=>$("newProject").close();
$("createForm").onsubmit=async e=>{
  e.preventDefault();
  const made=await api("create",{name:$("projectName").value,script:$("script").value,fps:Number($("fps").value)});
  $("newProject").close();$("createForm").reset();tab="edit";mode="screen";await library(made.project);
};
function rail(){
  $("timeline").innerHTML=board.shots.map((s,i)=>'<button class="shot '+(data.impact.changed[s.id]?"changed":"")+'" data-index="'+i+'" style="width:'+Math.min(270,Math.max(116,s.frames/board.fps*33))+'px"><span class="num">'+esc(s.id)+" · "+seconds(s.frames)+'</span><span>'+esc(s.text||s.action||"未编排")+'</span><span class="track"></span></button>').join("");
  buttons(".shot",b=>select(+b.dataset.index));mark();
}
function mark(){
  const s=shot();
  document.querySelectorAll(".shot,.node").forEach(b=>b.classList.toggle("chosen",+b.dataset.index===current));
  document.querySelector(".shot.chosen")?.scrollIntoView({inline:"nearest",block:"nearest"});
  $("now").textContent=s.id+"  /  "+(current+1)+" · "+plan.shots[current].start.toFixed(2)+"s · "+s.frames+"f";
  $("blank").textContent=movie.hidden?s.text+"\n"+plan.shots[current].performance:"";
}
function select(i){
  if(!board||i<0||i>=board.shots.length||loading||!abandon())return;
  current=i;dirty=false;mark();inspector();
  if(["preview","job"].includes(activeMedia)){source();return}
  movie.pause();movie.currentTime=activeMedia==="source"?shot().first/board.fps:plan.shots[current].start;
}
function watch(url,kind,offset=0){
  activeMedia=kind;movie.pause();movie.onloadedmetadata=null;
  movie.hidden=!url;
  if(url){
    movie.onloadedmetadata=()=>{movie.currentTime=offset};
    movie.src=url;
  }else {movie.removeAttribute("src");movie.load()}
  mark();
}
function source(){if(board)watch(data.url,"source",shot().first/board.fps)}
movie.ontimeupdate=()=>{
  if(!board||tab!=="edit"||dirty||loading||movie.paused||!["source","render","animatic"].includes(activeMedia))return;
  const t=movie.currentTime;
  const i=board.shots.findLastIndex((s,k)=>(activeMedia==="source"?s.first/board.fps:plan.shots[k].start)<=t);
  if(i>=0&&i!==current){current=i;mark();if(tab==="edit")inspector()}
};
$("prev").onclick=()=>select(current-1);$("next").onclick=()=>select(current+1);
$("mute").onclick=()=>{movie.muted=!movie.muted;$("mute").textContent=movie.muted?"取消静音":"静音"};
for(const [id,dir] of [["frameBack",-1],["frameNext",1]])$(id).onclick=()=>{
 if(board){movie.pause();movie.currentTime=(Math.round(movie.currentTime*board.fps)+dir)/board.fps}
};
$("source").onclick=()=>{source();showMode("screen")};
function showMode(k) {
  mode=k;
  for(const key of ["graph","screen","proposal"])$(key).hidden=key!==k;
  document.querySelectorAll("[data-mode]").forEach(b=>b.classList.toggle("on",b.dataset.mode===k));
  if(!board)return;
  if(k!=="screen")movie.pause();
  if(k==="graph")draw();
  if(k==="proposal"){
    $("proposal").innerHTML='<h2>'+esc(plan.title)+'</h2><p>'+esc(plan.summary)+'</p><small>'+esc(plan.review)+'</small>'+
    plan.shots.map((s,i)=>'<article class="card"><b class="accent">'+esc(s.id)+' · '+s.start.toFixed(2)+'s</b><p>'+esc(s.brief)+'</p><small>'+esc([s.bridge,s.result].filter(Boolean).join(" → "))+'</small><small class="warn">'+esc(s.checks.join(" · "))+'</small><button data-jump="'+i+'">定位镜头</button></article>').join("");
    buttons("[data-jump]",b=>{select(+b.dataset.jump);showMode("screen")});
  }
}
buttons("[data-mode]",b=>showMode(b.dataset.mode));
buttons("[data-tab]",b=>{if(!board||!abandon())return;movie.pause();dirty=false;tab=b.dataset.tab;inspector()});
function inspector(){
  document.querySelectorAll("[data-tab]").forEach(b=>b.classList.toggle("on",b.dataset.tab===tab));
  const box=$("inspector");box.scrollTop=0;
  if(tab==="edit")editor(box);
  if(tab==="assets")assetPanel(box);
  if(tab==="review")review(box);
  if(tab==="jobs")jobs(box);
}
function field(k,label,type="text",extra=""){
  const value=esc(shot()[k]);
  return '<label>'+label+(type==="area"?'<textarea data-field="'+k+'" rows="3">'+value+'</textarea>':
    '<input type="'+type+'" data-field="'+k+'" value="'+value+'" '+extra+'>')+'</label>';
}
function patch(){
 const result={};
 document.querySelectorAll("[data-field]").forEach(f=>{
  const v=f.type==="number"?Number(f.value):f.type==="checkbox"?f.checked:f.value;
  if(v!==shot()[f.dataset.field]) result[f.dataset.field]=v;
 });
 return result;
}
function summary(d){
  return "需重做 "+d.rerender.length+" 镜 · 后移或前移 "+d.retime.length+" 镜 · 总长变化 "+d.duration_delta+" 帧 · 建议复看 "+(d.review.join("、")||"无");
}
async function save(change,label,i=current){
 if(!Object.keys(change).length){report("没有改动");return}
 const context=epoch;
 const result=await api("edit",{...base(),shot:board.shots[i].id,patch:change,label},"保存新版本…");
 if(context!==epoch)return;
 dirty=false;await load(i);report(summary(result.impact));
}
async function play(operation,change){
 if(!board)return;
 const key=JSON.stringify(selected()), id=shot().id;
 const args=selected();
 if(operation==="preview"){
   args.shot=id;if(change&&Object.keys(change).length)args.patch=change;
 }else if(dirty)throw Error("请先保存改动再合成");
 const res=await api(operation,args,"正在制作本地预览或候选片…");
 if(key!==JSON.stringify(selected())||(operation==="preview"&&id!==shot().id))return;
 showMode("screen");watch(res.url,operation);
 movie.play().catch(()=>{});
 const screening=res.evolution?.run?" · 可在审片中查看本轮判断":res.evolution?.error?" · 审片未完成，"+res.evolution.error:"";
 report((res.kind==="animatic"?"走位示意 · 静音":("重做 "+res.rendered+" 镜 · 复用 "+res.reused+" 镜"))+" · "+res.frames+" 帧"+screening+" · "+res.path);
}
$("animatic").onclick=()=>play("animatic");$("render").onclick=()=>play("render");
$("handoff").onclick=async()=>{
 if(!board)return;
 if(dirty)throw Error("请先保存改动再导出");
 const r=await api("export",selected());
 report("可编辑分镜与剪辑清单已保存到 "+r.path+(r.deferred?.length?" · "+r.deferred.length+" 个原格式不支持的字段保留在清单":""));
 const link=document.createElement("a");link.href=r.url;link.textContent="下载清单";link.download="edit.json";$("status").append(link);
};
function editor(box){
 const s=shot(), d=plan.shots[current];
 box.innerHTML='<h2>镜头 '+esc(s.id)+'</h2><small>'+esc(d.performance)+'</small>'+
 field("text","镜头内容 / 旁白","area")+
 '<div class="grid">'+field("frames","总帧数","number",'min="1"')+field("hold","末尾静止帧","number",'min="0"')+
 field("zoom","放大倍数","number",'min="1" max="2" step=".01"')+field("camera","机位说明")+
 field("pan_x","水平偏移","number",'min="-1" max="1" step=".05"')+field("pan_y","垂直偏移","number",'min="-1" max="1" step=".05"')+'</div>'+
 '<div class="row"><button id="impact">影响范围</button><button id="preview">单镜预览</button><button id="save" class="primary">保存版本</button></div>'+
 '<small>裁切、偏移、变速、停顿和替换可直接预览。表演与台词写入导演分镜，需重新制作源动画或配音。</small>'+
 '<details open><summary>摄影方案</summary>'+d.variants.map((v,i)=>'<div class="card"><strong>'+esc(v.name)+'</strong><small>'+esc(v.reason)+'</small><button data-try="'+i+'">试放</button><button data-adopt="'+i+'">采用</button></div>').join("")+'</details>'+
 '<details><summary>表演与衔接</summary><div class="grid">'+Object.entries({character:"角色",scene:"场景",action:"动作",gaze:"视线",mood:"情绪",beat:"节拍",hand:"持物手",prop:"道具",bridge:"承接",result:"结果"}).map(([k,label])=>field(k,label)).join("")+'</div></details>'+
 '<details><summary>替换短片</summary>'+field("clip","项目内相对路径")+'<label><input type="checkbox" data-field="clip_audio" '+(s.clip_audio?"checked":"")+'> 使用短片声音</label></details>'+
 '<details><summary>已关联资产与依赖</summary>'+[...s.assets,...s.depends].map((id,i)=>'<button data-remove="'+i+'">'+esc(assets.find(a=>a.id===id)?.name||id)+' ×</button>').join("")+'</details>';
 box.querySelectorAll("[data-field]").forEach(f=>f.oninput=()=>{dirty=Object.keys(patch()).length>0;movie.pause()});
 $("save").onclick=()=>save(patch(),"调整 "+s.id);
 $("preview").onclick=()=>play("preview",patch());
 $("impact").onclick=async()=>{const p=patch();report(Object.keys(p).length?summary(await api("impact",{...selected(),shot:s.id,patch:p})):summary(data.impact))};
 buttons("[data-try]",b=>play("preview",{...d.variants[b.dataset.try].patch,...patch()}));
 buttons("[data-adopt]",b=>{const v=d.variants[b.dataset.adopt];return save({...v.patch,...patch()},s.id+" · "+v.name)});
 buttons("[data-remove]",b=>{const i=+b.dataset.remove;return save({...patch(),...(i<s.assets.length?{assets:s.assets.filter((_,j)=>j!==i)}:{depends:s.depends.filter((_,j)=>j!==i-s.assets.length)})},"解除关联")});
}

function assetPanel(box){
  box.innerHTML='<h2>资产中心 · '+assets.length+'</h2><div class="row"><input id="search" placeholder="搜索资产"><select id="kind">'+options([["","所有分类"],...Object.entries(names)])+'</select></div>'+
   '<details><summary>登记制作经验</summary><label>名称<input id="lessonName"></label><label>触发词，用逗号分开<input id="terms"></label><label>修复做法<textarea id="description"></textarea></label>'+
   '<label>检查字段<select id="field">'+options([["","仅提醒"],...["camera","gaze","bridge","result","action","mood","prop","character","hand","scene","frames","hold","zoom"].map(v=>[v,v])])+'</select></label>'+
   '<div class="grid"><label>下限<input type="number" id="min"></label><label>上限<input type="number" id="max"></label></div><button id="lesson">写入经验库</button></details><div id="items"></div><button id="more">显示更多</button>';
  $("lesson").onclick=async()=>{
    const lesson={name:$("lessonName").value,terms:$("terms").value,description:$("description").value};
    if($("field").value)lesson.field=$("field").value;
    for(const key of ["min","max"])if($(key).value!=="")lesson[key]=+$(key).value;
    await api("lesson",{lesson});assets=(await api("assets")).assets;await load();report("已登记经验并重新检查");
  };
  const rec=qa.recommendations[shot().id]||[];
  function show(limit=16){
    const q=$("search").value.toLowerCase(), kind=$("kind").value;
    const list=assets.filter(a=>(!kind||a.kind===kind)&&[a.name,a.description,a.source].join(" ").toLowerCase().includes(q))
      .sort((a,b)=>Number(rec.includes(b.id))-Number(rec.includes(a.id)));
    $("more").hidden=limit>=list.length;
    $("more").onclick=()=>show(limit+16);
    $("items").innerHTML=list.slice(0,limit).map((a,i)=>'<div class="card"><small class="accent">'+(rec.includes(a.id)?"本镜推荐 · ":"")+esc(names[a.kind]||a.kind)+'</small><b>'+esc(a.name)+'</b><p>'+esc(a.description)+'</p>'+
      (a.url?(a.preview_kind==="image"?'<img loading="lazy" src="'+a.url+'" alt="来源预览">':'<audio src="'+a.url+'" controls preload="none"></audio>'):"")+
      '<small>'+esc(a.source)+' · '+esc(a.version)+'</small><button data-use="'+i+'">关联到 '+esc(shot().id)+'</button></div>').join("")||"<p>无匹配资产</p>";
    buttons("[data-use]",b=>{
      const a=list[b.dataset.use];
      return save({...a.patch,assets:[...new Set([...shot().assets,a.id])]},"关联 "+a.name.slice(0,100));
    });
  }
  $("search").oninput=$("kind").onchange=()=>show();show();
}
function comparisonPanel(){
 const panel=$("cycleResult"), query=selected(), focus=shot().id;
 const valid=()=>panel.isConnected&&JSON.stringify(selected())===JSON.stringify(query);
 const start=$("evolve"), latest=$("lastCycle");
 async function inspect(previous){
   start.disabled=latest.disabled=true;
   panel.textContent=previous?"读取上次审片…":"正在核对全片并比较方案…";
   let cycle;
   try{
     const args=previous?query:{...query,goal:$("brief").value,shot:$("oneShot").checked?focus:""};
     cycle=await api(previous?"cycle":"evolve",args,"审片中…");
   }catch(error){panel.textContent=error.message;throw error}
   finally{start.disabled=latest.disabled=false}
   if(!valid())return;
   if(!cycle.run){panel.textContent="当前版本尚无审片记录";return}
   const {mode,kind,decision:d,roles,edit,before,after}=cycle;
   const judges={director:"导演",critic:"初审",editor:"剪辑",verifier:"复审"};
   const labels={recommend:"推荐复看",keep:"保留原版",revise:"建议返修",needs_review:"待核实",plan_only:"分镜建议"};
   const aim={original:"原版",candidate:"试剪版",revise:"再改一轮",abstain:"暂不选版"};
   const engine={ai:"AI 审片",partial:"部分角色返回",rules:"仅规则检查"};
   const roleCards=Object.entries(roles).map(([role,r])=>{
     const j=r.judgment, s=j?.scores;
     return '<details><summary>'+judges[role]+' · '+esc(r.backend)+'</summary><p>'+esc(r.summary)+'</p>'+
       (j?'<small>'+esc(aim[j.choice])+' · 目标 '+s.goal+' · 叙事 '+s.story+' · 构图 '+s.composition+' · 节奏 '+s.rhythm+'（满分 5）</small><p>'+esc(j.reason)+'</p><small>'+esc(j.tradeoff)+'</small>':'')+
       r.findings.map(f=>'<p>'+esc(f.shot)+' · '+esc(f.message)+'</p>').join("")+'</details>';
   }).join("");
   const issues=(label,r)=>!r?"":'<details><summary>'+label+' · '+r.frames+' 帧 · '+r.issues.length+' 条提示</summary>'+
     r.issues.map(i=>'<p>'+esc(i.shot)+' '+esc(i.message)+'</p>').join("")+'</details>';
   const ref={...query,run:cycle.run};
   panel.innerHTML='<div class="card"><strong>'+labels[d.status]+' · '+aim[d.choice]+'</strong>'+
     '<small>'+engine[mode]+' · '+(kind==="animatic"?"动态分镜":"影片")+' · '+(cycle.samples.verifier?.length||0)+' 张复核样本</small>'+
     '<p>'+esc(cycle.goal)+'</p><p>'+esc(d.reason)+'</p>'+
     (edit?'<small>'+esc(edit.shot)+' · '+esc(edit.tool)+' · '+esc(JSON.stringify(edit.patch))+'</small><p>'+esc(edit.reason)+'</p>':'')+
     (cycle.comparison?.facts||[]).map(t=>'<small>'+esc(t)+'</small>').join("")+
     '<details><summary>可选制作方式</summary>'+(cycle.comparison?.alternatives||cycle.tools||[]).map(t=>'<p>'+esc(t)+'</p>').join("")+'</details>'+
     cycle.limitations.map(t=>'<small class="warn">'+esc(t)+'</small>').join("")+
     '<div class="row"><button id="originalCut">看原版</button>'+(edit?'<button id="trialCut">看试剪版</button>':'')+'<button id="contactSheet">核对帧</button></div><div id="frameSheet"></div>'+
     roleCards+issues("原版",before)+issues("试剪版",after)+
     (edit&&cycle.portable?'<label>我的判断依据<input id="why" maxlength="1200" placeholder="例如，近景裁掉了落点"></label><div class="row"><button id="prefer">喜欢这次调整</button><button id="reject">不合适</button></div><small id="savedOpinion">反馈会影响相似镜头的提案</small>':'')+
     (d.can_adopt?'<button id="saveTrial">把试剪保存为新版本</button>':'')+
     '<small>抽帧判断有局限，未批准正式交付。</small></div>';
   function playCut(url,evidence){
     const row=evidence.shots.find(s=>s.id===(edit?.shot||focus));
     showMode("screen");watch(url,"preview",(row?.first||0)/evidence.fps);
     movie.play().catch(()=>{});
   }
   $("originalCut").onclick=()=>playCut(cycle.original_url,before);
   $("contactSheet").onclick=async()=>{
     const sheet=$("frameSheet"), result=await api("frames",ref,"提取画面证据…");
     if(sheet.isConnected)sheet.innerHTML='<a target="_blank" rel="noopener" href="'+esc(result.url)+'"><img alt="抽帧对照，点击放大" width="100%" src="'+esc(result.url)+'"></a>';
   };
   if(edit)$("trialCut").onclick=()=>playCut(cycle.url,after);
   if(d.can_adopt)$("saveTrial").onclick=async()=>{
     await api("adopt",ref,"保存试剪版本…");if(valid())await load();
   };
   async function opinion(verdict){
     const reason=$("why").value.trim();
     if(!reason){report("请先写下判断依据",true);return}
     const row=await api("feedback",{...ref,shot:edit.shot,reason,verdict});
     if(!valid())return;
     $("prefer").disabled=$("reject").disabled=true;
     $("savedOpinion").innerHTML='已记录本次偏好 <button id="undoMemory">撤销</button>';
     $("undoMemory").onclick=async()=>{
       await api("forget",{id:row.id});
       if(valid())await inspect(true);
     };
   }
   if($("prefer")){
     $("prefer").onclick=()=>opinion("accepted");
     $("reject").onclick=()=>opinion("rejected");
   }
 }
 start.onclick=()=>inspect(false);
 latest.onclick=()=>inspect(true);
}
function review(box){
 const versions=data.history.versions.slice().reverse();
 box.innerHTML='<h2>版本与审片</h2><small>'+esc(summary(data.impact))+'</small>'+
  '<label>这条片子要达到什么效果<textarea id="brief" maxlength="1000" rows="2">'+esc(plan.goal)+'</textarea></label>'+
  '<label><input type="checkbox" id="oneShot"> 优先试剪 '+esc(shot().id)+'</label>'+
  '<div class="row"><button class="primary" id="evolve">自主审片与试剪</button><button id="lastCycle">上次判断</button></div><div id="cycleResult"></div>'+
  '<label>对比版本<select id="old">'+options(versions.map(v=>[v.id,v.label+" · "+v.id.slice(0,6)]),versions[1]?.id||"base")+'</select></label>'+
  '<div class="row"><button id="compare">差异</button><button id="ab">双画面</button><button id="restore">恢复此版</button></div><div id="difference"></div>'+
  '<label>镜头 '+esc(shot().id)+' 的审看记录<textarea id="note" rows="3" placeholder="记录确实看见的动作、问题或转折"></textarea></label><button id="record">保存批注</button>'+
  data.notes.map(n=>'<div class="card">'+esc(n.shot)+' · '+esc(n.note)+'</div>').join("")+
  '<h3>连续性与经验检查</h3>'+
  [...qa.checks.map(c=>[c.id,c.message]),...qa.warnings.map(w=>[w.split(" · ")[0],w])].map(([id,t])=>{
    const i=board.shots.findIndex(s=>s.id===id);
    return '<div class="card">'+(i<0?"":'<button data-find="'+i+'">'+esc(id)+'</button> ')+esc(t)+'</div>'
  }).join("")+'<small>仅作制作提示。正式出片仍需完成原项目的审看与检查。</small>';
 comparisonPanel();
 buttons("[data-find]",b=>{select(+b.dataset.find);showMode("screen")});
 $("record").onclick=async()=>{await api("review",{...base(),shot:shot().id,note:$("note").value});await load()};
 $("compare").onclick=async()=>{
   const diffBox=$("difference");
   const d=await api("compare",{...selected(),before:$("old").value});
   diffBox.innerHTML='<div class="card">'+esc(summary(d))+'<p>'+esc(Object.entries(d.changed).map(([id,k])=>id+" · "+k.join(" / ")).join("，"))+'</p></div>';
 };
 $("restore").onclick=async()=>{await api("restore",{...base(),target:$("old").value});await load();report("已恢复为新版本，历史记录保留")};
 $("ab").onclick=async()=>{
   const diffBox=$("difference"), args={...selected(),shot:shot().id}, old=$("old").value;
   const a=await api("preview",{...args,version:old},"准备旧版…"),b=await api("preview",args,"准备当前版…");
   if(!diffBox.isConnected||old!==$("old").value)return;
   $("difference").innerHTML='<div class="grid"><div>旧版<video id="left" src="'+a.url+'" muted playsinline></video></div><div>当前<video id="right" src="'+b.url+'" muted playsinline></video></div></div><input id="compareFrame" type="range" min="0" value="0" max="'+(Math.max(a.frames,b.frames)-1)+'"><span id="frame">0 帧</span>';
   $("compareFrame").oninput=()=>{
    const n=+$("compareFrame").value;
    for(const [k,v] of [["left",a],["right",b]])$(k).currentTime=Math.min(n,v.frames-1)/v.fps;
    $("frame").textContent=n+" 帧";
   };
 };
}
function jobs(box){
 const s=shot(),context=epoch,project=scope().project;
 box.innerHTML='<h2>素材任务</h2><small>本地执行。外部模型仅可通过命令行明确授权。</small><label>任务类型<select id="task">'+options([["import","导入短片"],["previs","区间预演"],["hybrid","参考片与回片配对"],["broll","补充镜头"]])+'</select></label>'+
 '<label>模型<select id="model"></select></label><div id="params"></div><div class="row"><button id="plan">检查参数</button><button id="submit" class="primary">本地执行</button></div>'+
 '<div id="taskResult"></div><div class="row"><h3>任务记录</h3><button id="refresh">刷新</button></div><div id="ledger"></div>';
 const own=$("task");
 function form(){
  const task=$("task").value;
  const metal=task==="previs"&&board.engine==="metal";
  const routes=models.filter(m=>m.tasks.includes(task)&&(metal||m.id!=="metal"));
  const choices=routes.map(m=>[m.id,m.name+(m.remote?" · 外部":"")+(m.available?"":" · 未配置")]);
  if(!metal)choices.unshift(["auto","自动选择"]);
  $("model").innerHTML=options(choices,metal?"metal":"auto");
  $("model").onchange=metal?fields:null;
  fields();
 }
 function fields(){
  const task=$("task").value,metal=$("model").value==="metal";
  const blocked=metal&&!models.find(m=>m.id==="metal")?.available;
  $("submit").disabled=blocked;
  const source=metal?'<small>使用 animation.json 原始分镜与半分辨率画面。</small>'+
     (blocked?'<p class="warn">需要 macOS、Metal GPU、Xcode 命令行工具和 FFmpeg。</p>':""):
     '<label>项目内场景<input id="blend" value="scene.blend"></label><label><input type="checkbox" id="clay" checked> 白模预演 · 取消勾选保留材质</label>';
  $("params").innerHTML=({previs:source+'<small>当前镜头帧区间 ['+s.first+', '+s.stop+')</small>',
     import:'<label>项目内短片<input id="clip"></label>',hybrid:'<label>预演片<input id="reference"></label><label>已生成的短片<input id="clip"></label>',broll:'<label>画面说明<textarea id="prompt">'+esc(s.text)+'</textarea></label><small>本地程序化底图使用预设效果，文生视频需要外部服务。</small>'})[task];
 }
 function spec(){
   const task=$("task").value,model=$("model").value;
   const params={task,model,fps:board.fps};
   for(const id of ["blend","clip","reference","prompt"])if($(id)&&$(id).value)params[id]=$(id).value;
   if(task==="previs"){
     Object.assign(params,{first:s.first,stop:s.stop});
     if(model!=="metal")params.clay=$("clay").checked;
   }
   if(task==="broll")params.duration=Math.max(2.5,Math.min(5,s.frames/board.fps));
   return params;
 }
 function show(r){
  if(!own.isConnected||context!==epoch)return;
  $("taskResult").innerHTML='<div class="card">'+esc([r.model,r.state,r.frames+" 帧",r.cost+" 点"].join(" · "))+'<p>'+esc(r.error||r.clip||r.id)+'</p>'+
   (r.url?'<button id="playJob">播放</button><button id="useJob">替换当前镜</button>':"")+'</div>';
  if(r.url){
    $("playJob").onclick=()=>{showMode("screen");watch(r.url,"job");movie.play().catch(()=>{})};
    $("useJob").onclick=()=>save({clip:r.clip,clip_audio:false},"替换 "+shot().id);
  }
 }
 async function ledger(){
  const r=await api("ledger",{project});
  if(!own.isConnected||context!==epoch)return;
  $("ledger").innerHTML='<small>累计预留 '+r.reserved+' 点 · 估算值</small>'+
    (r.recent||[]).map(j=>'<div class="card">'+esc(j.model+" · "+j.state+" · "+j.progress+"%")+' <button data-job="'+esc(j.id)+'">查看</button>'+
    (["interrupted","failed"].includes(j.state)?'<button data-resume="'+esc(j.id)+'">恢复</button>':"")+'</div>').join("");
  for(const key of ["job","resume"])buttons("[data-"+key+"]",async b=>show(await api(key==="job"?"status":"resume",{project:scope().project,job_id:b.dataset[key]})));
 }
 $("task").onchange=form;form();
 for(const op of ["plan","submit"])$(op).onclick=async()=>{
   const args=spec();if(op==="submit")args.async=true;
   const r=await api(op,{project:scope().project,spec:args});show(r);await ledger()
 };
 $("refresh").onclick=ledger;ledger();
}
function draw(){
 const canvas=$("canvas");
 const positions=board.shots.map((s,i)=>s.position||[24+i%4*253,24+Math.floor(i/4)*194]);
 const w=Math.max(...positions.map(p=>p[0]))+246,h=Math.max(...positions.map(p=>p[1]))+180;
 canvas.style.width=w+"px";canvas.style.height=h+"px";canvas.style.transform="scale("+scale+")";
 let paths="";
 board.shots.forEach((s,i)=>{
   for(const k of new Set([i-1,...s.depends.map(id=>board.shots.findIndex(b=>b.id===id))])){
    if(k<0)continue;
    const [x,y]=positions[k], [u,v]=positions[i];
    const d=u<=x?'M '+(x+100)+' '+(y+138)+' v 22 H '+(u+100)+' V '+v:
      'M '+(x+200)+' '+(y+70)+' C '+(x+236)+' '+(y+70)+' '+(u-36)+' '+(v+70)+' '+u+' '+(v+70);
    paths+='<path d="'+d+'" stroke="'+(s.depends.includes(board.shots[k].id)?"#77e1c3":"#596b80")+'" stroke-width="2" fill="none"/>';
   }
 });
 canvas.innerHTML='<svg width="'+w+'" height="'+h+'">'+paths+'</svg>'+board.shots.map((s,i)=>'<div class="node '+(i===current?"chosen":"")+'" data-index="'+i+'" style="left:'+positions[i][0]+'px;top:'+positions[i][1]+'px"><strong>'+esc(s.id)+" · "+seconds(s.frames)+" · "+s.assets.length+' 资产</strong><p>'+esc(s.text)+'</p><button data-open="'+i+'">选中</button><button data-link="'+i+'">'+(linking===null?"连线":linking===i?"取消":"连到这里")+'</button></div>').join("");
 buttons("[data-open]",b=>{select(+b.dataset.open);draw()});
 buttons("[data-link]",b=>{
  if(!abandon())return;
  const i=+b.dataset.link;
  if(linking===null||linking===i){linking=linking===null?i:null;draw();return}
  const id=board.shots[linking].id;linking=null;
  return save({depends:[...new Set([...board.shots[i].depends,id])]},"关联前镜 "+id,i);
 });
 document.querySelectorAll(".node strong").forEach(handle=>handle.onpointerdown=e=>{
  if(dirty){report("请先保存镜头改动");return}
  const el=handle.parentNode, i=+el.dataset.index;
  const dx=e.clientX/scale-el.offsetLeft,dy=e.clientY/scale-el.offsetTop;
  handle.setPointerCapture(e.pointerId);
  handle.onpointermove=ev=>{
   el.style.left=Math.max(0,ev.clientX/scale-dx)+"px";
   el.style.top=Math.max(0,ev.clientY/scale-dy)+"px";
  };
  handle.onpointercancel=()=>{handle.onpointermove=null;draw()};
  handle.onpointerup=()=>{
    handle.onpointermove=null;
    const pos=[el.offsetLeft,el.offsetTop];
    if(pos.join()!==positions[i].join())return save({position:pos},"移动节点",i);
  };
 });
}
$("zoomIn").onclick=()=>{scale=Math.min(2,scale+.15);draw()};
$("zoomOut").onclick=()=>{scale=Math.max(.25,scale-.15);draw()};
$("focus").onclick=()=>document.querySelector(".node.chosen")?.scrollIntoView({block:"center",inline:"center"});
library();
