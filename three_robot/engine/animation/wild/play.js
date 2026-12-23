import * as T from 'three';
import {V,group,ball,mesh,rod,tapered,wolf,raven,pulse,ease,clamp} from './cast.js';
import {landscape} from './world.js';
const {cos,sin,PI,max,min,abs}=Math;
const plan=await (await fetch('/plan.json')).json();
const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
renderer.setSize(innerWidth,innerHeight);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);
const scene=new T.Scene(),cam=new T.PerspectiveCamera(39,innerWidth/innerHeight,.032,144);
const environment=landscape(scene);
const ash=wolf(scene),mum=wolf(scene,true),ink=raven(scene);
for(let m of [ash.root,mum.root,ink])m.traverse(o=>{if(o.isMesh&&!o.material.transparent)o.castShadow=true});
const $=id=>document.getElementById(id);
$('meta').textContent='第'+('一二三四五六七八九'[plan.season-1]||plan.season)+'季　·　'+plan.arc; $('name').textContent=plan.series;$('ep').textContent=String(plan.episode).padStart(2,'0')+'　'+plan.title;
$('next').textContent=plan.hook;
const butterfly=group(scene),wings=[];
for(let k of [-1,1]){
 const wing=group(butterfly);wings.push([wing,k]);
 for(let j=0;j<2;j++){
  let a=ball(wing,0x462039,k*.099,.079-j*.131,0,.103,.126-j*.057,.017);a.rotation.z=-k*.59;
  let b=ball(wing,0xff9d16,k*.098,.079-j*.131,0,.085,.105-j*.054,.021);b.rotation.z=-k*.59;
  ball(wing,0xffe681,k*.151,.135-j*.169,.018,.025,.019,.014)
 }
}
ball(butterfly,0x241932,0,0,0,.019,.113,.019);
const fall=group(scene),log=group(fall);
tapered(log,0x593929,0,3.6,0,.18,.34,7.2,14);
for(let j=0;j<18;j++){
 let theta=j*2.4;
 rod(log,j%2?0x6f4630:0x432822,[.323*cos(theta),.1,.323*sin(theta)],[.18*cos(theta),7,.18*sin(theta)],.033,.012);
 if(j%2&&j!==9&&j!==11&&j!==5&&j!==7)rod(log,0x422723,[0,j*.26+1.9,0],[cos(theta)*1.4,j*.26+2.6,sin(theta)*1.7],.117,.046)
}
for(let j=0;j<4;j++)tapered(log,0x23443a,0,11.2+j*.88,0,0,1.2-.26*j,2,13);
log.traverse(m=>m.castShadow=true);
const shrub=group(scene),leaves=[];
for(let j=0;j<10;j++){
 const x=cos(j*2.4)*1.17,z=.54+.16*sin(j*2.6),b=group(shrub,x,0,z);
 leaves.push([b,x]);
 rod(b,0x373140,[0,0,0],[x*.17,1.59,0],.036,.017);
 for(let i=0;i<12;i++){
  let k=i%2?1:-1;
  let m=ball(b,[0x11483e,0x306649,0x234458,0x396b55,0x547e55][(i*j+1)%5],x*.018*i+k*.144,.15+i*.133,sin(i*4)*.097,.211,.092,.077,true);
  m.rotation.z=k*.45;m.rotation.x=-.31
 }
}
const giant=group(scene);
for(let k of [-1,1]){
 let b=group(giant,k*2.35,0,-.63);
 tapered(b,0x332931,0,3,0,.17,.45,8);
 for(let i=0;i<13;i++){
  let y=2.55+i*.28;
  rod(b,0x352930,[0,y,0],[-k*1.55,y+.53,.35],.153,.043);
  for(let j=0;j<5;j++)ball(b,i%2?0x143334:0x204842,-k*(.25+.4*j),y+j*.157,.2,.43,.31,.52,true)
 }
}
function frame(t){
 const s=plan.lines.find(v=>v.until>t)||plan.lines.at(-1),a=s.action;
 let begin=s===plan.lines[0]?0:s.start,elapsed=t-begin,u=clamp(elapsed/(s.until-begin)),v=ease(0,1,u);
 let run=a==='run'||a==='chase'||a==='fall', walking=a==='walk'||a==='climb',motion=run||walking;
 let movingTime=a==='fall'?min(elapsed,.77):elapsed;
 let x=(a==='fall'?-4.66:0)+ (motion?(movingTime-(a==='fall'?0:(s.until-begin)/2))*(run?(a==='chase'?3.81:4.7):.95):0);
 if(a==='climb')x=0;
 if(a==='fall')x=min(-1.06,x);
 const behind=s.camera==='behind'||s.camera==='vista';
 const wet=s.world==='storm'||s.world==='flood';
 let aim=a==='chase'?1.43:run?1.50:walking?1.22:behind?2.91:a==='howl'?.73:.19;
 let Y=.01,z=0;
 if(a==='fall')aim=1.27-.33*ease(.19,.47,u);
 if(a==='climb'){aim=3.09;z=2.51-3.18*ease(0,.67,u);Y=.014+.18*(.64-z)}
 if(a==='nuzzle'){x=-.77;aim=.62;z=.28}
 ash.root.visible=!['surge','warn','reveal'].includes(a);
 ash.root.position.set(x,Y,z);ash.root.rotation.set(a==="climb"?.178:0,aim,0);
 ash.pose(t,a==='fall'&&x>=-1.06||a==='climb'&&u>.58?'listen':a,s.mood,u,0);
 if(a==='nuzzle')ash.head.rotation.x=-.38*ease(.21,.5,u);
 if(a==='watch'&&behind)ash.head.rotation.y=.63*sin(3*u);
 if(a==='walk')ash.root.rotation.y=1.49;
 mum.root.visible=a==='warn'||a==='nuzzle';
 mum.root.position.set(a==='warn'?0:.95,0,a==='warn'?0:.02);
 mum.root.rotation.y=a==='warn'?-.27:-.63;
 mum.pose(t+.86,a,s.mood,u,a==='warn'?plan.mouth[Math.floor(t*30)]||0:0);
 if(a==='nuzzle'){mum.head.rotation.x=.11+.36*pulse(u,.14,.43,.69,.94);mum.head.rotation.z=-.17}
 if(a==='warn')mum.head.rotation.x=-.11-.12*sin(t*6);
 butterfly.visible=a==='chase'||a==='drink';
 butterfly.position.set(x+1.52,1.38+.36*sin(t*5),.19+.45*sin(t*2.6));
 if(a==='drink')butterfly.position.set(-.72+.22*sin(t*2),1.25+.29*cos(t*3),.61);
 for(let [wing,k] of wings)wing.rotation.y=k*1.26*sin(t*30);
 fall.visible=a==='fall';fall.position.set(.76,.30,-3.08);fall.rotation.y=.39;
 fall.rotation.x=1.55*ease(.02,.45,u)+.053*pulse(u,.45,.47,.49,.56);
 fall.rotation.z=-.085;
 ink.visible=shrub.visible=a==='reveal';
 giant.visible=['drink','nuzzle','reveal'].includes(a);
 let reveal=ease(.38,.62,u);
 ink.position.set(.02,.61+.066*reveal+.012*sin(t*4),-.09);ink.rotation.y=.11*sin(4*u);ink.rotation.z=-.082*cos(t*1.53);
 for(let [b,bx] of leaves){
  b.rotation.z=-Math.sign(bx)*(.046+.35*reveal)+.06*cos(t*28+bx)*pulse(u,.16,.26,.32,.52);
  b.position.y=(-.57*reveal-.088)*max(0,1-abs(bx)*2)
 }
 function look(eye,at,lens=39){
  cam.position.set(...eye);cam.fov=lens;cam.updateProjectionMatrix();
  let shake=wet?(a==='surge'?.041:.017):0;
  if(a==='fall')shake+=.104*pulse(u,.41,.446,.48,.61);
  cam.position.y+=shake*sin(t*27);
  cam.lookAt(...at);cam.rotateZ(shake*.46*cos(t*33))
 }
 switch(s.camera){
 case 'portrait':
  if(a==='warn')look([-.73+.29*v,1.62,6.38-.48*v],[0,1.55,.48],38);
  else look([-.98+1.61*v,1.1+.27*v,6.76-v*1.38],[0,1.61-.48*v,.11],38);
  break;
 case 'close':look([.64-1.42*v,1.26+.28*v,4.65-.26*v],[.015,1.385,.55],38);break;
 case 'track':look([x+2.41-1.47*v,1.48-.66*v,run?8.44:7.82],[x+.47,1.13,0],run?42:44);break;
 case 'wide':look([x*.48-.83,2.12+1.49*v,10.38-.61*v],[x*.51+.27,1.19,-.07],43);break;
 case 'ridge':look([-.94,.76,7.85-1.21*v],[0,2.67-1.28*v,0],46);break;
 case 'river':look([.04+v*.57,2.45+v,.8+v*3.8],[.03,1.75,-8+5*v],47);break;
 case 'vista':look([-1.65+1.85*v,6.3+1.82*v,10.55-1.1*v],[0,-1.03,-5.19],45);break;
 case 'behind':look([1.29-2.17*v,2.2+6.16*v,8.48+3.12*v],[0,1.63-2.98*v,-1.6-3.31*v],42);break;
 case 'profile':look([-1.04-.25*v,1.05+v*.78,6.89-1.06*v],[.27,1.28,.31],40);break;
 case 'pair':look([.075-.31*v,1.5+.24*v,8.01-.62*v],[0,1.32,.22],40);break;
 case 'bush':look([.28-.26*v,1.15,6.65-3.17*reveal],[0,1.16,0],40);break
 }
 environment(s,t,u,cam,x);
 $('card').style.opacity=1-ease(2.22,2.84,t);
 $('card').style.transform='translateY('+(-1*min(3,t))+'%)';
 let sub=plan.subs.find(z=>z.start<=t&&z.end>t);
 $('cc').textContent=sub?.text||'';$('cc').style.color=sub?.speaker==='mother'?'#ffda87':'#fffdf4';
 $('end').style.opacity=ease(plan.duration-2.94,plan.duration-2.22,t);
 $('shade').style.opacity=.8*ease(plan.duration-.66,plan.duration,t);
 const grade=s.world==='memory'?'#ffac4830':wet?'#152d560f':'transparent';
 $('grade').style.backgroundColor=grade;
 renderer.render(scene,cam);
}
window.__seek=t=>frame(plan.qa?plan.qa[min(plan.qa.length-1,Math.round(t*(plan.qaFps||10)))]:t);
window.__seek(0);window.__ready=true;
