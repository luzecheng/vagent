// Every sample is a pure function of episode time. Workers can seek in any order.
import * as T from 'three';
import {buildStage} from './stage.js';

const plan = await (await fetch('/plan.json')).json();
const {
  renderer,scene,cam,sun,rim,fill,
  forest,vista,groundMat,path,sky,clouds,tree,motes,moth,wings,
  fox,body,fs,head,tail,eyes,ears,arms,legs,brows,jaw,
  bot,bs,bh,cab,antenna,beacon,boteyes,happy,botarms,hole,mouth,wheels,log,broken,
} = buildStage(plan.animal);
const {sin,cos,abs,min,max,PI}=Math;
const V=(...args)=>new T.Vector3(...args);
const C=hex=>new T.Color(hex);
const mix=(a,b,u)=>a+(b-a)*u;
const clamp=u=>min(1,max(0,u));
function ease(a,b,t){
  const u=clamp((t-a)/(b-a));
  return u*u*(3-2*u);
}
const title=document.querySelector('#title'),end=document.querySelector('#end');
const cc=document.querySelector('#cc'),fade=document.querySelector('#fade');
document.documentElement.lang=plan.lang;
title.textContent=plan.title;
end.textContent=plan.lang==='zh'?'剧终':'The End';
await document.fonts.ready;
for(let size=10;size>=3 && title.offsetHeight>innerHeight*.31;size-=.5) title.style.fontSize=size+'vw';

function world(s,t){
  const night=s.world==='moonlight', dusk=s.world==='sunset';
  forest.visible=s.world==='forest';
  vista.visible=!forest.visible;
  tree.visible=!['walk','run','climb'].includes(s.action);
  tree.position.set(-2.21,0,-.96);
  path.visible=!night&&!dusk;
  sky.material.uniforms.dusk.value=Number(dusk);
  sky.material.uniforms.night.value=Number(night);
  clouds.visible=!night;
  clouds.position.x=.77*sin(t*.18);
  groundMat.color.setHex(night?0x314169:dusk?0x566552:0x93bf56);
  scene.fog.color.setHex(night?0x3e3978:dusk?0xff9778:0xffe9a9);
  scene.fog.density=forest.visible?.061:.022;
  sun.color.setHex(night?0xa8cfff:dusk?0xffb18d:0xffe4b2);
  sun.intensity=night?1.32:dusk?1.68:2.32;
  rim.intensity=dusk||night?4.13:2.94;
  rim.color.setHex(night?0xa8dfff:0xffcf76);
  fill.intensity=night?.86:dusk?1.12:1.42;
  fill.color.setHex(night?0xbabbff:dusk?0xffdfdf:0xeefbff);
  motes.position.set(.37*sin(t*.69),.39*cos(t*.895),0);
}

// The wheel changes ownership only after the fitting. Solve paw reach in shoulder space.
function wheel(s,u,spin){
  const fix=s.action==='repair';
  const lift=ease(.16,.40,u),fit=ease(.45,.79,u);
  wheels[0].rotation.z=spin;
  wheels[1].rotation.z=-spin;
  wheels[1].visible=s.wheel==='normal';
  broken.visible=bot.visible && s.wheel==='broken' && (!fix||u<.89);
  broken.position.copy(bot.position).add(V(.43,.071,.60));
  log.visible=bot.visible && (fix||s.wheel==='wood');
  if(fix && u<.79){
    const axle=wheels[1].getWorldPosition(V());
    log.position.set(-.258+.136*lift,.087+.525*lift,1.022-.132*lift).lerp(axle,fit);
    log.rotation.set(-1.5*(1-lift),.16*lift+.19*fit,-.25*lift+1.81*fit);
  }else if(log.visible){
    log.position.copy(wheels[1].getWorldPosition(V()));
    log.quaternion.copy(wheels[1].getWorldQuaternion(new T.Quaternion()));
    log.rotateZ(1.56-spin);
  }
  for(let i=0;i<2;i++){
    const arm=arms[i];
    arm.scale.y=1;
    const grip=fix?ease(.04,.2,u)*(1-ease(i?.8:.46,i?.92:.58,u)):0;
    if(!grip) continue;
    const goal=log.position.clone().add(V(i?-.212:.16,.04,i?.112:-.125));
    const direction=body.worldToLocal(goal).sub(arm.position);
    arm.scale.y=mix(1,min(1.55,direction.length()/.35),grip);
    arm.quaternion.slerp(new T.Quaternion().setFromUnitVectors(V(0,-1,0),direction.normalize()),grip);
  }
}

function perform(s,t,u,speech){
  const a=s.action;
  const E=(b,c)=>ease(b,c,u),pulse=(b,c,d)=>E(b,c)*(1-E(c,d));
  const walk=['climb','walk','run'].includes(a), fix=a==='repair', reverse=s.camera==='reverse';
  const animal=s.performer==='animal', alone=s.subject!=='both';
  const roll=a==='roll'||s.rollBefore, turn=a==='spin'||s.turnBefore;
  const animTime=Math.min(t,s.until)-s.cut;
  const travel=walk?((animTime*(a==='run'?1.24:.82))%18)-5:0;
  const phase=animTime*(a==='run'?9.65:7.15);
  const jumpTime=clamp((u-(s.turnBefore?.61:.23))/(s.turnBefore?.29:.54));
  const jump=a==='jump'?4*jumpTime*(1-jumpTime):0;
  const leap=animal?jump:0, hop=animal?0:jump;
  const twist=turn?2*PI*(s.turnBefore?E(.31,.62):E(.11,.87)):0;
  const nod=a==='nod'?.34*(pulse(.18,.32,.48)+pulse(.51,.67,.86)):0;
  const glance=a==='listen'||s.mood==='curious'?pulse(.04,.42,.95):0;
  const point=a==='point'?E(.1,.51)*(1-E(.83,1)):0;
  const wave=a==='wave'||s.speaker!=='narrator'?pulse(.01,.36,.95):0;
  const crouch=fix?pulse(.02,.19,.46)+pulse(.46,.78,.99):0;
  const lift=fix?E(.08,.25)*(1-E(.78,.99)):0;
  const lean=.61*crouch-(fix?.35*pulse(.43,.78,.99):0);
  const fx=travel+(alone?0:-.87)+.38*lift+(fix?.23*pulse(.45,.79,.96):0);
  const fz=.03+.4*lift+(fix?.41*pulse(.45,.79,.96):0);
  const delta=roll?.94*E(.04,s.rollBefore?.33:.81):0;
  const rx=travel+(alone?0:.65), rz=-.08+delta;
  fox.visible=fs.visible=s.subject!=='robot';
  bot.visible=bs.visible=s.subject!=='animal';
  fox.position.set(fx,.58*leap,fz);
  fox.rotation.y=(reverse?2.97:walk?1.10:alone?.41:.79)+(animal?twist:0);
  fs.position.set(fx,0,fz);fs.scale.setScalar(1-.29*leap);
  body.position.y=.59+.01*sin(t*3.59)+walk*.041*abs(sin(phase))-.151*crouch;
  body.rotation.set(lean+.04*walk,.045*sin(phase)*walk,.027*cos(t*2.7)+.046*walk*sin(phase));
  tail.rotation.set(.32+.27*sin(3.43*t)+.35*wave,.36*sin(3.52*t)+.26,-.16);
  const look=reverse||point?-.22:s.wheel==='broken'?.16:.028;
  head.rotation.set(look+(animal?nod:0)+.03*sin(t*3.82)-.19*lean,
    -.14+.14*sin(t*2.3)+.23*glance,.055*sin(t*2.26)+.21*glance+.07*speech.animal);
  jaw.scale.y=.009+.047*speech.animal;
  jaw.position.y=-.204-.018*speech.animal;
  const blink=offset=>1-.96*Math.pow(max(0,cos(t*2.04+offset)),154);
  const slump=s.wheel==='broken'?1-(fix?E(.66,.79):0):0;
  const joy=s.mood==='happy'||hop>.02;
  bot.position.set(rx,.66*hop,rz);
  bot.rotation.y=(reverse?-2.96:walk?1.39:fix?-.77-.45*E(.46,.78):roll?.09:alone?-.26:-.68)+(animal?0:twist);
  bs.position.set(rx,0,rz);bs.scale.setScalar(1-.29*hop);
  cab.rotation.z=-.25*slump+.028*sin(5.2*t)+.054*hop;
  cab.position.y=.285-.073*slump+.006*cos(5*t);
  cab.scale.y=1-(a==='jump'&&!animal?.116*(pulse(.04,.19,.28)+pulse(.76,.89,1)):0);
  bh.rotation.set(-.1+(animal?0:nod)-.21*point+.045*sin(3.7*t),.134*sin(t*2.41),.086*sin(t*2.5)+.18*glance);
  antenna.rotation.z=.14*sin(t*4.18)+.23*hop+.16*speech.robot;
  beacon.material.emissive.setHex(0xff4015);
  beacon.material.emissiveIntensity=a==='call'?2+2*sin(t*14):.21;
  for(let i=0;i<2;i++){
    const sign=i?1:-1;
    legs[i].rotation.x=sign*.48*walk*sin(phase);
    legs[i].position.y=.407+walk*(.124*max(0,sign*cos(phase))-.041*sin(phase)**2)+leap*.075;
    legs[i].rotation.z=-sign*.14*crouch;
    eyes[i].scale.y=blink(.26);
    const angle=plan.animal==='rabbit'?.16:.39;
    ears[i].rotation.set(.085*cos(4*t+i)+.22*glance,.1*sign,-sign*(angle+.06*sin(4.1*t)+.22*slump));
    brows[i].position.y=.038*glance+.027*speech.animal;
    const reach=animal?wave+point:0;
    arms[i].rotation.set(-.2+sign*walk*.55*sin(phase)-1.38*lift-.38*reach,0,
      sign*(.14+.075*sin(3.1*t)+reach*(i?1.87+.24*sin(t*10):.54)+leap*2));
    boteyes[i].visible=!joy;happy[i].visible=joy;
    boteyes[i].scale.y=.069*blink(2.7);
    boteyes[i].position.x=.16*sign+.017*sin(3.4*t);boteyes[i].position.y=.034+.03*point;
    botarms[i].rotation.set(-.35-.25*sin(t*4+i)-.66*speech.robot,0,
      sign*(.34+.061*sin(t*3)+(!animal?point*(i?2.05:.9)+wave*(i?1.25:.31):0)+hop*1.87+(i&&fix?1.5:0)));
  }
  hole.scale.y=.004+.048*speech.robot;
  hole.position.y=-.008-.014*speech.robot;
  mouth.scale.y=slump>.6?-1:1;
  wheel(s,u,(travel+delta)/.28);
  moth.visible=fox.visible&&(walk||s.butterfly);
  moth.position.set(fx+.77+.42*sin(t*2.19),1.92+.23*cos(t*3.42)+.27*sin(t*2.19),-.15+.44*sin(t));
  wings.forEach((w,i)=>w.rotation.y=(i?1:-1)*sin(t*33)*1.11);
}

function camera(s,u,t){
  const f=fox.position,r=bot.position;
  let x=fox.visible&&bot.visible?(f.x+r.x)*.5:fox.visible?f.x:r.x;
  let y=1.08,z=0,d=7.94-.46*u,yaw=.07*sin(t*.5),elev=.073;
  switch(s.camera){
    case 'animal': x=f.x+.06;y=1.30;z=f.z;d=4.25-.34*u;yaw=.39;break;
    case 'robot': x=r.x;y=.95;z=r.z;d=4.33-.38*u;yaw=-.32;break;
    case 'insert': x=r.x+.27;y=.36;z=r.z+.32;d=3.2-.24*u;yaw=.17;elev=.27;break;
    case 'follow': d=s.subject==='both'?8.85:6.64;yaw=.35+.14*sin(.57*t);elev=.127;break;
    case 'wide': d=8.52;y=1.23;z=.28;break;
    case 'reverse': x=.04;y=1.85;d=8.25+1.48*u;elev=-.05;yaw=0;break;
    case 'two':
      if(s.action==='repair'){
        if(u<.45){x=-.271;y=.83;z=.34;d=5.27-.45*u;elev=.32;yaw=.33;}
        else{x=.37+.26*ease(.46,.92,u);y=.46;z=.36;d=3.99-.69*u;elev=.29;yaw=.036;}
      }
  }
  const finish=ease(plan.duration-plan.outro-.1,plan.duration-1.62,t);
  const intro=max(finish,1-ease(plan.intro-.37,plan.intro+.42,t));
  d=mix(d,9.35,intro);y=mix(y,1.56,intro);
  yaw=mix(yaw,.08,intro);
  if(s.subject==='both') x=mix(x,(f.x+r.x)/2,intro);
  cam.position.set(x+d*sin(yaw),y+d*elev,z+d*cos(yaw));cam.lookAt(x,y,z);
  if(s.action==='climb')cam.rotateZ(-.14);
  sky.position.copy(cam.position);
  sun.target.position.set(x,0,0);sun.position.set(x-4,7.72,3.5);
}

function frame(t){
  // Use the fully lit title pose from frame zero, inside the existing intro.
  t = Math.max(t, plan.coverTime ?? 1.6);
  const s=plan.lines.find(line=>line.until>t)??plan.lines.at(-1);
  const u=clamp((t-s.start)/(s.until-s.start));
  const speech={animal:0,robot:0};
  if(t>=s.start && t<s.end) speech[s.speaker]=plan.mouth[Math.floor(t*plan.fps)]||0;
  const sub=plan.subs.find(c=>t>=c.start&&t<c.end);
  title.style.opacity=ease(.2,.9,t)*(1-ease(plan.intro-.48,plan.intro,t));
  end.style.opacity=ease(plan.duration-2.7,plan.duration-1.89,t);
  fade.style.opacity=1-ease(0,.42,t)+ease(plan.duration-.84,plan.duration,t);
  cc.textContent=sub?.text||'';
  cc.style.color=sub?.speaker==='animal'?'#ffdf8d':sub?.speaker==='robot'?'#a5ffff':'#fff';
  world(s,t);
  perform(s,t,u,speech);
  camera(s,u,t);
  renderer.render(scene,cam);
}
window.__seek=t=>frame(plan.qa?plan.qa[Math.min(plan.qa.length-1,Math.round(t*10))]:t);
window.__seek(0);
window.__ready=true;
