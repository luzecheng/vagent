import * as T from 'three';
import {RoundedBoxGeometry} from '/three_nm/three/examples/jsm/geometries/RoundedBoxGeometry.js';

const plan=await (await fetch('/plan.json')).json();
const {sin,cos,PI,max,min,pow}=Math, V=(...a)=>new T.Vector3(...a);
let seed=182;function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
const clamp=x=>min(1,max(0,x)), mix=(a,b,u)=>a+(b-a)*u;
function ease(a,b,t){let u=clamp((t-a)/(b-a));return u*u*(3-2*u)}
const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
renderer.setSize(innerWidth,innerHeight);
renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.14;
document.body.prepend(renderer.domElement);
const scene=new T.Scene(),cam=new T.PerspectiveCamera(39,innerWidth/innerHeight,.035,40);
scene.background=new T.Color(0x172745);
const mat=(color,r=.62,m=0)=>new T.MeshStandardMaterial({color,roughness:r,metalness:m});
const lit=color=>new T.MeshBasicMaterial({color,toneMapped:false});
function place(p,n,x,y,z){p.add(n);n.position.set(x,y,z);return n}
const group=(p,x=0,y=0,z=0)=>place(p,new T.Group(),x,y,z);
const mesh=(p,g,c,x,y,z)=>place(p,new T.Mesh(g,c.isMaterial?c:mat(c)),x,y,z);
const sphere=new T.SphereGeometry(1,28,20);
function oval(p,c,x,y,z,w,h=w,d=w){let n=mesh(p,sphere,c,x,y,z);n.scale.set(w,h,d);return n}
function box(p,c,x,y,z,w,h,d,r=0){return mesh(p,r?new RoundedBoxGeometry(w,h,d,2,r):new T.BoxGeometry(w,h,d),c,x,y,z)}
function cyl(p,c,x,y,z,r1,r2,h){return mesh(p,new T.CylinderGeometry(r1,r2,h,32),c,x,y,z)}
function stroke(p,c,a,r){return mesh(p,new T.TubeGeometry(new T.CatmullRomCurve3(a.map(v=>V(...v))),20,r,10,false),c,0,0,0)}
function star(p,c,x,y,z,s){
 const sh=new T.Shape();for(let i=0;i<10;i++){let r=(i%2?.53:1)*s,a=PI*i/5;sh[i?'lineTo':'moveTo'](r*sin(a),r*cos(a))}
 sh.closePath();return mesh(p,new T.ExtrudeGeometry(sh,{depth:s*.14,bevelThickness:s*.045,bevelSize:s*.045,bevelSegments:2}),c,x,y,z)}
function radial(){
 let el=document.createElement('canvas');el.width=el.height=128;
 let ct=el.getContext('2d'),g=ct.createRadialGradient(64,64,0,64,64,64);
 g.addColorStop(0,'white');g.addColorStop(.35,'rgba(255,255,255,.39)');g.addColorStop(1,'rgba(255,255,255,0)');
 ct.fillStyle=g;ct.fillRect(0,0,128,128);return new T.CanvasTexture(el)}
const soft=radial();
function halo(p,x,y,z,s,c=0xffb441,opacity=.58){
 let sp=place(p,new T.Sprite(new T.SpriteMaterial({map:soft,color:c,blending:T.AdditiveBlending,opacity,transparent:true,depthWrite:false})),x,y,z);
 sp.scale.setScalar(s);return sp}
function shade(p,x,y,z,w,d,str=.7){
 let n=mesh(p,new T.PlaneGeometry(w,d),new T.MeshBasicMaterial({color:0x1b0d29,map:soft,opacity:str,transparent:true,depthWrite:false}),x,y,z);
 n.rotation.x=-PI/2;return n}
const brass=mat(0xee9e43,.32,.45),gold=mat(0xffb632,.37),pine=mat(0x105162),cream=mat(0xffe8bf),wood=mat(0x995033),dark=mat(0x45283c),white=lit(0xfff8df),glow=lit(0xffe697);
const room=group(scene);
const wall=box(room,0x686986,0,2.9,-2.47,14,8,.14);wall.receiveShadow=true;
box(room,wood,0,-.07,0,14,.14,11);
box(room,pine,0,.42,-2.34,12,.84,.1);
for(let i=-12;i<=12;i++) box(room,0x2b6471,i*.37,.39,-2.27,.055,.78,.04);
box(room,wood,0,.82,-2.27,12,.086,.18,.02);
box(room,brass,0,.76,-2.25,12,.02,.18);
for(let i=0;i<82;i++){
 let x=rand()*9-4.5,y=1+rand()*4;
 if(Math.abs(x)<1.9 && y<3.8)continue;
 star(room,0xf3b765,x,y,-2.386,.02+rand()*.034).rotation.z=rand()
}
const string=[];
for(let i=0;i<=36;i++){
 const x=(i-18)*.265,y=4.58-.6*cos(x*1.37);
 string.push([x,y,-2.14]);
 if(i%2===0){
 cyl(room,dark,x,y-.041,-2.14,.02,.02,.1);
 oval(room,glow,x,y-.12,-2.14,.052,.07,.052);halo(room,x,y-.12,-2.09,.55);
 }}
stroke(room,dark,string,.012);
const moon=group(room,-2.75,2.68,-2.31);
oval(moon,lit(0x243a79),0,0,0,.9,.9,.04);
mesh(moon,new T.TorusGeometry(.9,.085,12,52),wood,0,0,0);
mesh(moon,new T.TorusGeometry(.81,.015,12,52),brass,0,0,.035);
oval(moon,glow,-.19,.25,.041,.25,.25,.015);
halo(moon,-.2,.24,.08,.93,0xffebba);
for(let i=0;i<31;i++){let a=rand()*6.28,r=rand()*.79;oval(moon,white,r*cos(a),r*sin(a),.05,.006+rand()*.011)}
box(moon,wood,0,0,.097,.057,1.78,.052);box(moon,wood,0,-.164,.09,1.7,.05,.08);
const bed=group(room,-2.65,0,-.39);
box(bed,wood,0,.38,0,1.85,.52,3.54,.13);
box(bed,wood,0,.86,-1.61,1.94,1.44,.17,.15);
box(bed,cream,0,.73,0,1.87,.28,3.41,.11);
box(bed,0xffd787,0,.97,-1.18,1.41,.35,.77,.17).rotation.x=.26;
box(bed,0x3274ad,0,.78,.55,1.97,.37,2.62,.17);
for(let i=0;i<6;i++)box(bed,0x61afb6,0,.79,-.49+i*.4,1.984,.37,.065,.032);
const palette=[0xf05b45,0xfab242,0x288c8d,0xffd8a5,0x53629a];
for(let j=0;j<3;j++){
 let y=1.07+j*1.16;
 box(room,wood,2.92,y,-2.05,1.8,.082,.54,.023);
 for(let i=0;i<9;i++){let h=.28+rand()*.34,x=2.24+i*.153;
 box(room,palette[(i+j)%5],x,y+.038+h/2,-2.11,.136,h,.32,.018);
 box(room,brass,x,y+.14,-1.943,.13,.024,.02)}
}
for(let k of [-1,1]){let p=group(room,4.65*k,2.5,0);p.rotation.y=PI/2;box(p,0x395076,0,0,0,10,6,.08)}
const desk=group(scene);
box(desk,wood,.219,.787,-.66,2.052,.145,3.15,.045);
box(desk,0xffbb75,.219,.852,-.66,2.062,.038,3.15,.018);
for(let x of [-.706,1.02])for(let z of [-1.9,.58]) cyl(desk,wood,x,.37,z,.075,.056,.75);
for(let i=0;i<25;i++)box(desk,0xe49c64,rand()*1.984,.8715,-.73,.006,.001,rand()*2.9).position.x-=.77;
for(let i=0;i<3;i++){
 let b=group(desk,.89,.913+i*.091,-1.65);b.rotation.y=.16*i;
 box(b,palette[i],0,0,0,.54,.086,.62,.013);box(b,cream,-.008,0,.012,.53,.052,.62,.01)}
for(let [x,z,c] of [[-.59,-1.62,1],[.85,.5,2],[.57,.62,0],[.92,.22,1]]){
 let b=group(desk,x,.981,z);b.rotation.y=x*2;
 box(b,palette[c],0,0,0,.214,.214,.214,.02);star(b,cream,0,0,.108,.07);shade(desk,x,.874,z,.42,.4)}
const lamp=group(desk,-.16,.88,.72);
shade(lamp,0,-.005,0,.68,.6);
cyl(lamp,pine,0,.036,0,.19,.222,.08);cyl(lamp,brass,0,.077,0,.158,.185,.019);
stroke(lamp,brass,[[-.15,.06,0],[-.24,.21,.093],[-.16,.36,.139],[.006,.31,.138]],.032);
const shadeHead=group(lamp,0,.201,0);shadeHead.rotation.x=-1.204;
cyl(shadeHead,pine,0,-.06,0,.222,.09,.24);cyl(shadeHead,brass,0,.059,0,.224,.222,.023);
cyl(shadeHead,glow,0,.073,0,.206,.206,.012);
oval(shadeHead,white,0,.102,0,.091);halo(shadeHead,0,.16,0,.62);
const source=V(-.16,1.018,.67);
const spot=place(scene,new T.SpotLight(0xffc27b,15,8,.736,.67,0),...source.toArray());
spot.target=group(scene,.1,2.26,-2.4);spot.castShadow=true;
spot.shadow.mapSize.set(1536,1536);spot.shadow.camera.near=.09;spot.shadow.bias=-.0004;
spot.shadow.radius=3;
scene.add(new T.HemisphereLight(0xffe7e1,0xce91b4,.69));
place(scene,new T.DirectionalLight(0x99bdff,.85),-4,6,2);
place(scene,new T.PointLight(0xffcb8c,13,7,1.65),.1,2.9,3.4);
place(scene,new T.PointLight(0xffaa61,1.63,3.4,1.6),-.08,1.68,.44);
place(scene,new T.PointLight(0x82cbff,9,4.3,2),-2.02,2.39,-.1);
place(scene,new T.PointLight(0xff9555,12,5,2),2.06,2.78,.29);

// The lamp projects the actual toy mesh onto the wall. The toy keeps a constant scale.
const toy=group(scene),mint=mat(0x00735d,.51),lightMint=mat(0x12ae80,.56),amber=mat(0xff8c32,.44);
const toyBase=box(toy,0xd98c48,0,-.086,0,.79,.17,.366,.057);
box(toy,0xffce73,0,-.014,0,.793,.036,.37,.018);
oval(toy,mint,0,.2,0,.199,.16,.127);oval(toy,lightMint,.072,.172,0,.139,.117,.133);
oval(toy,mint,.115,.306,0,.11,.16,.094).rotation.z=-.42;
oval(toy,mint,.167,.404,0,.156,.137,.137);
oval(toy,lightMint,.281,.375,0,.119,.077,.119);
for(let s of [-1,1]){
 let ear=cyl(toy,mint,.148+s*.084,.547,s*.055,.006,.062,.192);
 ear.rotation.z=-s*.35;
 oval(toy,gold,.148+s*.084,.537,s*.091,.022,.05,.014).rotation.z=-s*.35;
 oval(toy,dark,.335,.414,s*.069,.013,.012,.011);
 oval(toy,cream,.222,.443,s*.118,.037,.044,.017);
 oval(toy,0x151931,.231,.442,s*.132,.027,.032,.009);
 oval(toy,white,.242,.458,s*.141,.009);
 stroke(toy,dark,[[.253,.357,s*.115],[.289,.346,s*.111],[.339,.35,s*.092]],.004);
 for(let x of [-.099,.09]){
 oval(toy,mint,x,.094,s*.074,.073,.108,.068);oval(toy,mint,x+.022,.034,s*.083,.09,.041,.069)}
 for(let j=0;j<3;j++)oval(toy,gold,-.09+.053*j,.233+.024*sin(j*2),s*.122,.015)
}
for(let j=0;j<32;j++){
 let a=j/31,r=.093-.073*a;
 oval(toy,mint,-.124-.382*a,.18-.054*sin(a*PI)+.097*a**4,0,r*1.16,r,r)}
for(let j=0;j<6;j++){
 let a=j/5;let n=cyl(toy,amber,.043-.362*a,.364-.188*pow(a,1.37),0,.004,.048-.02*a,.105-.038*a);n.rotation.z=.43
}
toy.traverse(n=>{if(n.isMesh)n.castShadow=true});
let toyShade=shade(scene,0,.876,0,1.3,.7,.9);
const pile=group(scene,0,0,1.95);
cyl(pile,wood,0,.674,0,.88,.88,.095);
cyl(pile,brass,0,.638,0,.884,.884,.014);
cyl(pile,pine,0,.33,0,.16,.23,.59);
for(let j=0;j<6;j++){
 let x=[-.31,-.045,.172,.25,-.069,-.052][j],z=[.131,0,.028,.23,0,0][j],y=j<4?0:j-3;
 let b=box(pile,palette[j%5],x,.813+y*.18,z,.178,.178,.178,.019);b.rotation.y=j*.31;star(b,cream,0,0,.09,.055);shade(pile,x,.726,z,.38,.34)}
const beamDust=new T.BufferGeometry(),points=[];
for(let i=0;i<330;i++)points.push(rand()*4-2,rand()*3.5+.45,rand()*3-2.1);
beamDust.setAttribute('position',new T.Float32BufferAttribute(points,3));
const motes=new T.Points(beamDust,new T.PointsMaterial({color:0xffeba6,map:soft,transparent:true,opacity:.7,depthWrite:false,size:.021}));scene.add(motes);

function person(mom){
 const p=group(scene),skin=mat(mom?0xffb486:0xf8a070,.56),hair=mat(mom?0x351727:0x201a2a,.56),
 fringe=mat(mom?0x492039:0x302137,.48),shirt=mat(mom?0xd14a56:0xf6a11d,.71),rib=mat(mom?0xff9677:0xffcf4c),
 pants=mat(mom?0x393456:0x0c6481),lip=mat(0x932f31),iris=mat(0x673227,.28),ink=mat(0x140b19,.28);
 const torso=group(p,0,.91,0),head=group(torso,0,.579,.014);
 for(let s of [-1,1]){
    oval(p,pants,s*.122,.39,0,.128,.406,.15);
    oval(p,rib,s*.122,.085,.058,.147,.093,.202);
 }
 oval(torso,pants,0,-.135,0,.249,.19,.175);
 oval(torso,shirt,0,.044,0,.277,.346,.205);
 oval(torso,rib,0,-.13,0,.259,.055,.198);
 cyl(torso,skin,0,.302,0,.116,.089,.17);
 if(mom){
   oval(torso,cream,0,.124,.154,.142,.217,.056);
   for(let s of [-1,1])stroke(torso,rib,[[s*.145,.29,.04],[s*.128,.18,.16],[s*.09,-.11,.19]],.017);
   stroke(torso,brass,[[-.12,.264,.12],[0,.131,.216],[.12,.264,.12]],.005);
   oval(torso,gold,0,.135,.222,.022,.027,.013);
 }else{
   oval(torso,rib,0,.254,-.083,.303,.118,.232);
   star(torso,cream,0,.026,.208,.109);
   for(let s of [-1,1])stroke(torso,cream,[[s*.1,.262,.136],[s*.095,.206,.184],[s*.118,.12,.197]],.009)
 }
 // Deliberately rounded cheeks and layered cap, with articulated eyes, brows and jaw.
 const scale=mom?.945:1;head.scale.setScalar(scale);
 oval(head,skin,0,-.011,0,.378,.383,.357);
 oval(head,hair,0,.101,-.073,.409,.388,.369);
 if(mom){
   oval(head,hair,0,-.055,-.232,.377,.429,.231);
   oval(head,hair,.039,.442,-.213,.235,.212,.227);
   oval(head,fringe,.07,.491,-.165,.204,.159,.177);
   oval(head,brass,.04,.366,-.201,.217,.04,.218);
   for(let s of [-1,1]){
     let a=oval(head,s<0?hair:fringe,s*.214,.24,.192,.223,.149,.123);
     a.rotation.z=-s*.66;
     oval(head,hair,s*.343,.081,.088,.058,.209,.114).rotation.z=s*.088;
     oval(head,brass,s*.381,-.12,.062,.031);oval(head,cream,s*.381,-.153,.061,.026,.035,.026);
   }
   star(head,gold,.273,.231,.328,.049).rotation.z=.4;
 }else{
   for(let j=0;j<7;j++){
     let x=(j-3)*.101;
     let a=oval(head,j%3?hair:fringe,x,.292-.072*Math.abs(x)*3+.03*sin(j*3.4),.268-.147*(x/.31)**2,.092,.165,.088);
     a.rotation.z=-.76+.19*cos(j*1.6)
   }
   oval(head,hair,-.102,.446,-.01,.193,.051,.08).rotation.z=-.35;
   oval(head,fringe,.044,.444,0,.14,.042,.071).rotation.z=.52
 }
 const eyes=[];
 for(let s of [-1,1]){
   oval(head,skin,s*.361,-.06,0,.076,.091,.059);
   oval(head,0xe17864,s*.375,-.058,.045,.041,.056,.019);
   let cheek=oval(head,new T.MeshBasicMaterial({color:0xfa6557,transparent:true,opacity:.23}),s*.219,-.125,.273,.057,.026,.009);cheek.rotation.y=s*.66;
   let e=group(head,s*.147,-.02,.319);e.rotation.y=s*.35;
   oval(e,cream,0,0,0,.082,.095,.036);
   const pupil=group(e,0,0,.031);
   oval(pupil,iris,0,0,0,.06,.078,.019);
   oval(pupil,ink,0,.009,.011,.049,.062,.019);
   oval(pupil,white,-.018,.039,.031,.019,.019,.008);oval(pupil,white,.022,-.02,.029,.008);
   stroke(e,hair,[[-.075,.036,.012],[0,.092,.006],[.075,.041,.012]],mom?.009:.006);
   if(mom)stroke(e,ink,[[s*.045,.077,.016],[s*.08,.066,.017],[s*.094,.078,.017]],.007);
   let brow=group(head,s*.143,.112,.317);brow.rotation.y=s*.39;
   stroke(brow,hair,[[-.065,-.004,0],[0,.012,.01],[.061,0,.001]],mom?.011:.015);
   eyes.push({s,e,pupil,brow})
 }
 oval(head,skin,0,-.102,.353,.039,.028,.032);
 const jaw=group(head,0,-.191,.319);jaw.rotation.x=.28;
 oval(jaw,0x571929,0,0,0,.069,.046,.016);oval(jaw,0xff7378,0,-.021,.012,.042,.018,.007);
 oval(jaw,cream,0,.022,.009,.055,.013,.007);
 const smile=stroke(head,lip,[[-.079,-.179,.319],[0,-.206,.318],[.079,-.179,.319]],.008);
 const arms=[];
 for(let s of [-1,1]){
    let upper=oval(p,shirt,0,0,0,1),lower=oval(p,shirt,0,0,0,1),cuff=oval(p,rib,0,0,0,1);
    let hand=group(p);
    oval(hand,skin,0,0,0,.074,.09,.058);
    oval(hand,skin,-s*.059,.013,.038,.039,.059,.033).rotation.z=s*.49;
    for(let i=0;i<3;i++)oval(hand,skin,(i-1)*.037,.063,0,.029,.054-.007*Math.abs(i-1),.047);
    let finger=oval(hand,skin,-s*.036,.12,0,.027,.083,.035);
    arms.push({s,upper,lower,cuff,hand,finger})
 }
 return {p,head,torso,mom,eyes,jaw,smile,arms}
}
const boy=person(false),mother=person(true);
const up=V(0,1,0);
function segment(n,a,b,r){
 let v=b.clone().sub(a);n.position.copy(a).lerp(b,.5);n.scale.set(r,v.length()*.5+r*.67,r);n.quaternion.setFromUnitVectors(up,v.normalize())
}

function perform(A,s,t,u,i,mode,contact){
 const {p,head,torso,eyes,jaw,smile,mom,arms}=A;
 const id=mom?'mom':'ming',dir=mom?-1:1,act=s.action;
 let active=s.performer===id,speaking=s.speaker===id;
 const breath=sin(t*3.33+dir),beat=sin(t*5.1+dir);
 const say=speaking&&t>=s.start&&t<s.end;
 const pos=t*plan.fps;
 const m= say ? (.22*(plan.mouth[Math.floor(pos)-1]||0)+.54*(plan.mouth[Math.floor(pos)]||0)+.24*(plan.mouth[Math.floor(pos)+1]||0)):0;
 const anxious=s.mood==='worried'&&!mom,happy=s.mood==='happy'||mom,curious=s.mood==='curious';
 const experiment=mode==='experiment',atDesk=experiment||mode==='side';
 p.visible=mode==='cast'||mode==='over'||(atDesk&&!mom);
 const scl=mom?1.226:1.025;
 p.scale.setScalar(scl);p.position.set(-dir*.527,0,1.48+(mom?-.077:.03));
 if(mode==='over'){p.position.set(-dir*1.06,0,.714);p.rotation.y=dir*1.55}
 if(atDesk)p.position.set(-1.049,0,clamp((toy.position.z+1.5)/1.65)*1.15-1.16);
 p.rotation.y=dir*(mode==='over'?2.48:atDesk?1.14:.31+.037*breath);
 const finalPose=t>plan.duration-plan.outro-.68;
 const bump=active&&act==='idea'?.087*sin(PI*ease(.02,.49,u)):0;
 torso.position.y=.91+.009*breath+bump;
 torso.rotation.z=dir*.016*sin(t*2.68+dir)+dir*.022;
 const lean=act==='think'||act==='recall'||act==='reflect';
 const motion=sin(PI*ease(0,1,u));
 let turn=atDesk?.012:dir*(.14+.1*sin(t*1.92)+.12*motion);
 if(act==='search')turn=dir*(.4*cos(u*PI*2)-.18);
 if(lean&&active)turn=-dir*.3*motion;
 if(s.camera===id)turn*=.48;
 head.rotation.y=turn;
 head.rotation.z=dir*((curious?.085:.03)+.048*sin(t*2.85)+.07*(active&&lean?1:0));
 head.rotation.x=(atDesk?.175:mom?.117:-.103)+.048*sin(t*3.12)+.06*m;
 if(active&&act==='nod')head.rotation.x+=.146*sin(4*PI*u)*motion;
 if(act==='play'){
    head.rotation.x=.26*ease(2.58,3.46,t)+.045*beat;
    if(!mom){
      head.rotation.y-=1.195*ease(5.96,6.99,t);
      head.rotation.x-=.57*ease(5.96,6.99,t);
    }
 }
 if(atDesk&&['grow','shrink','test'].includes(act)){
    head.rotation.y+=.536*(act==="shrink"?1:ease(0,.41,u));
    head.rotation.x-=.522*(act==="shrink"?1:ease(.04,.42,u));
 }
 if(t<3||finalPose){head.rotation.y=-dir*.29+.141;head.rotation.x=.056;head.rotation.z=-dir*.081}
 if(active&&act==='point')head.rotation.x=-.16;
 const blink=(t+dir*.377+4+.157*sin(t*1.28))%3.17;
 for(const {s:sign,e,pupil,brow} of eyes){
   e.scale.y=(anxious?1.13:1)*(1-.966*pow(max(0,1-Math.abs(blink-.11)/.106),1.15));
   pupil.position.x=(lean&&active?-.012:.012)*dir-sign*.004+.006*beat;
   pupil.position.y=act==='play'||atDesk?-.012:(anxious||lean?.011:.001);
   brow.position.y=.108+(anxious?.024:0)+(curious&&sign===1?.019:0)+m*.014+.005*breath;
   brow.rotation.z=sign*(anxious?-.35:curious?.15:-.035)
 }
 const open=anxious||m>.052||(!happy&&curious&&!finalPose&&speaking);
 smile.visible=!open;jaw.visible=open;
 jaw.scale.set((anxious?.59:1)*(.79+.38*m),.28+.8*m+(anxious?.44:0),1);
 p.updateMatrixWorld(true);
 for(const {s:sign,upper,lower,cuff,hand,finger} of arms){
   const inside=sign===dir;
   const shoulder=V(sign*.197,.91+.177+bump,0);
   const target=V(sign*.324,.748+.023*breath,.113);
   const emph=sin(PI*ease(.01,.862,u));
   let extend=false,twist=-sign*2.4,reach=false;
   if(act==='play'&&inside){target.set(sign*(.28+.085*beat),.91+.06*breath,.405);twist=-sign*1.76}
   if(finalPose&&inside){target.set(sign*.26,.925,.24);twist=-sign*1.34}
   if(!finalPose&&(active||speaking)&&inside&&act!=='play'&&!atDesk){
     target.set(sign*(.295+.043*beat),1.066+.117*emph+.034*beat,.316);
     twist=-sign*(.79+.44*emph);
     if(act==='point'||act==='idea'){target.set(sign*.311,1.29+.097*emph,.323);extend=true;twist=-sign*.43}
     if(lean){target.set(sign*.287,1.355+.014*beat,.337);extend=true;twist=sign*.32}
   }
   if(active&&act==='explain'&&inside&&!atDesk&&!finalPose){target.y+=.053*sin(t*4);twist+=.42*beat;target.z+=.037*breath}
   if(active&&act==='idea'&&!inside){target.set(sign*.348,1.206+.168*emph,.249);twist=-sign*.63}
   if(atDesk&&!mom&&sign===-1&&contact>0){
     reach=true;
     const dest=p.worldToLocal(toy.localToWorld(V(-.27,.08,-.065)));
     target.lerp(dest,contact);twist=sign*1.4
   }
   let elbow=shoulder.clone().lerp(target,.51);
   elbow.y-=.128;elbow.x+=sign*.078;
   if(reach)elbow.y+=.052;
   segment(upper,shoulder,elbow,.091);
   segment(lower,elbow,target,.08);
   segment(cuff,elbow.clone().lerp(target,.72),target.clone().lerp(elbow,.16),.083);
   hand.position.copy(target);hand.rotation.z=twist;finger.visible=extend
 }
}
const markerMat=new T.MeshBasicMaterial({color:0xffea87,transparent:true,depthWrite:false,toneMapped:false});
const marker=mesh(scene,new T.TorusGeometry(1,.028,8,64),markerMat,0,0,-2.349);
const get=id=>document.getElementById(id);
const cc=get('cc'),title=get('title'),fade=get('fade'),end=get('end'),label=get('label'),word=get('word');
const parts=plan.title.split(' — ');
get('headline').textContent=parts[0];get('subtitle').textContent=parts[1]||'';
function look(x,y,z,d,yaw=0,el=0){
 cam.position.set(x+d*sin(yaw),y+d*el,z+d*cos(yaw));cam.lookAt(x,y,z)
}
function frame(t){
  // Use the fully lit title pose from frame zero, inside the existing intro.
  t = Math.max(t, plan.coverTime ?? 1.6);
 const s=plan.lines.find(l=>l.until>t)??plan.lines.at(-1);
 const i=plan.lines.indexOf(s),u=clamp((t-s.start)/(s.until-s.start)),q=ease(0,1,u);
 const intro=t<plan.intro,final=t>=plan.duration-plan.outro;
 const past=plan.lines.slice(0,i).map(l=>l.action);
 const memory=!!s.concept&&['shadow','side','toy','experiment'].includes(s.camera);
 let z=past.includes('shrink')?-1.515:-.432,h=0,contact=0;
 if(memory)z=-.432;
 if(s.action==='lift'){z=mix(-.432,-.197,ease(.31,1,u));h=.066*ease(.27,.57,u);contact=ease(.02,.32,u)}
 if(s.action==='grow'){z=mix(-.197,-.03,ease(0,.88,u));h=.066;contact=1}
 if(s.action==='shrink'){z=mix(-.03,-1.515,ease(.02,.88,u));h=.066*(1-ease(.48,.86,u));contact=1-ease(.85,1,u)}
 if(s.action==='test'){z=-1.515+1.485*sin(PI*ease(0,.97,u));contact=1}
 toy.position.set(-.16+.092*(.67-z),1.05+h,z);toy.updateMatrixWorld(true);
 toyShade.position.x=toy.position.x;toyShade.position.z=z;
 let mode='cast',c=s.camera;
 if(intro||final)c='wide';
 switch(c){
 case 'wide':look(0,1.76,1.4,6.45-.42*q+(final?.53:0),.245+.029*sin(t*.62),-.083);break;
 case 'two':look(.04,1.533,1.42,5.68-.348*q,-.066+.095*q,.028);break;
 case 'pair':look(.024,1.599,1.45,4.95-.086*q,.194-.099*q,.008);break;
 case 'mom':look(.49,1.803,1.45,2.97-.28*q,-.165+.079*q,.013);break;
 case 'ming':look(-.472,1.487,1.503,2.863-.289*q,.141-.099*q,.035);break;
 case 'shadow':mode='wall';look(.036,2.199,-2.4,8.76-.67*q,.077-.083*q,.02);break;
 case 'toy':mode='toy';look(toy.position.x-.062,1.284+h,z,2.94-.31*q,.76+.32*q,.175);break;
 case 'side':mode='side';look(-.31,1.375,-.252,4.92-.43*q,.91-.117*q,.228);break;
 case 'experiment':mode='experiment';look(-.013,1.84,-1.57,10.59,.096,.061);break;
 case 'over':mode='over';look(-.05,1.563,-.31,6.97-.79*q,.079-.106*q,.18);break;
 }
 if(mode==='over'&&q>.43){
   mode='toy';look(toy.position.x-.056,1.35,z,3.68-.68*q,.52+.16*q,.21)
 }
 desk.visible=mode!=='wall';toy.visible=mode!=='wall';toyShade.visible=desk.visible;pile.visible=mode==='cast';
 if(mode==='wall'){toy.visible=true;cam.near=cam.position.z+1.94}else cam.near=.035;
 cam.updateProjectionMatrix();
 marker.visible=c==='shadow'&&(s.action==='point'||!!s.concept);
 if(marker.visible){
   const tail=u>.574&&s.action==='point',cycle=tail?(u-.574)/.426:u/(s.concept?1:.574);
   marker.position.set(tail?-1.043:.66,tail?1.63:2.507,-2.36);
   const r=(tail?.58:.536)+cycle*.093;
   marker.scale.set(r,tail?r*.78:r,1);
   markerMat.opacity=ease(.088,.29,cycle)*(1-ease(.71,.977,cycle))*.895;
 }
 perform(boy,s,t,u,i,mode,contact);perform(mother,s,t,u,i,mode,contact);
 motes.position.y=.09*sin(t*.72);motes.rotation.y=.079*sin(t*.29);
 let sub=plan.subs.find(v=>t>=v.start&&t<v.end);
 cc.textContent=sub?.text||'';cc.style.color=sub?.speaker==='mom'?'#ffe5ad':sub?.speaker==='ming'?'#b4f6ff':'#fff8f3';
 title.style.opacity=ease(.1,.62,t)*(1-ease(2.57,3,t));end.style.opacity=ease(plan.duration-2.88,plan.duration-2.26,t);
 let opacity=s.concept?ease(.1,.54,u)*(1-ease(.91,1,u)):0;
 word.textContent=s.concept||'';
 label.style.opacity=opacity;label.style.transform='translateY('+((1-opacity)*-1.77)+'vh)';
 fade.style.opacity=1-ease(0,.44,t)+ease(plan.duration-.82,plan.duration,t);
 renderer.render(scene,cam)
}
window.__seek=t=>frame(plan.qa?plan.qa[Math.min(plan.qa.length-1,Math.round(t*10))]:t);
window.__seek(0);
window.__ready=true;
