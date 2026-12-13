import * as T from '/three_nm/three/build/three.module.js';
import {RoundedBoxGeometry} from '/three_nm/three/examples/jsm/geometries/RoundedBoxGeometry.js';
export function buildStage(animal) {
const W=innerWidth,H=innerHeight,renderer=new T.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:true});
renderer.setSize(W,H);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.13;
document.body.prepend(renderer.domElement);
const scene=new T.Scene(), cam=new T.PerspectiveCamera(38,W/H,.04,85);
const {PI,sin,cos,max,min,abs,pow}=Math,tau=PI*2,V=(...a)=>new T.Vector3(...a),C=x=>new T.Color(x);
let seed=391;const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
const clamp=x=>min(1,max(0,x)),lerp=(a,b,k)=>a+(b-a)*k, S=(a,b,t)=>{let u=clamp((t-a)/(b-a));return u*u*(3-2*u)};
const G=(p,x=0,y=0,z=0)=>{let g=new T.Group();p.add(g);g.position.set(x,y,z);return g};
const mat=(color,roughness=.72,metalness=0)=>new T.MeshStandardMaterial({color,roughness,metalness});
const flat=color=>new T.MeshBasicMaterial({color,toneMapped:false});
const unit=new T.SphereGeometry(1,32,22);
function mesh(p,geo,m,x=0,y=0,z=0){let a=new T.Mesh(geo,m);a.position.set(x,y,z);p.add(a);a.castShadow=a.receiveShadow=true;return a}
function ball(p,m,x,y,z,w,h=w,d=w){let a=mesh(p,unit,m,x,y,z);a.scale.set(w,h,d);return a}
function box(p,m,x,y,z,w,h,d,r=.04){return mesh(p,new RoundedBoxGeometry(w,h,d,4,r),m,x,y,z)}
function curve(p,m,pts,r){return mesh(p,new T.TubeGeometry(new T.CatmullRomCurve3(pts.map(a=>V(...a))),24,r,9),m)}
function disk(p,m,x,y,z,r,d){const a=mesh(p,new T.CylinderGeometry(r,r,d,64),m,x,y,z);a.rotation.x=PI/2;return a}
function tor(p,m,x,y,z,r,d){return mesh(p,new T.TorusGeometry(r,d,12,56),m,x,y,z)}
function spindle(p,m,profile,x,y,z){return mesh(p,new T.LatheGeometry(profile.map(v=>new T.Vector2(...v)),40),m,x,y,z)}
const cream=mat(0xffedcc),fur=mat(0xe86621),orange=mat(0xff8327),paw=mat(0x552e2e),pink=mat(0xfb8f70),nose=mat(0x261c28,.33),pupil=mat(0x15131e,.24),iris=mat(0x77422c,.33),white=flat(0xfff9e9),teal=mat(0x008781),gold=mat(0xffae29,.31,.28),steel=mat(0x62748a,.29,.53),ink=mat(0x172539,.35,.23),shell=mat(0xffedbf,.27,.12),screen=mat(0x061b2d,.19,.24),led=flat(0x8cfff9),red=mat(0xe44a36,.3),wood=mat(0xd18b44),bark=mat(0x87412e),oak=mat(0xffd890);
const sun=new T.DirectionalLight(0xffe1a0,3.1), fill=new T.HemisphereLight(0xfff7ea,0xabb782,1.7),rim=new T.DirectionalLight(0xffcf76,3.5);
scene.add(sun,sun.target,fill,rim);rim.position.set(3,4,-4);
sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-5,right:5,bottom:-5,top:5,near:.2,far:28});sun.shadow.camera.updateProjectionMatrix();sun.shadow.bias=-.00028;sun.shadow.normalBias=.009;
function shadow(r){
 let g=G(scene);let cv=document.createElement('canvas');cv.width=cv.height=128;
 let ctx=cv.getContext('2d'),d=ctx.createRadialGradient(64,64,0,64,64,64);d.addColorStop(0,'rgba(40,14,23,.65)');d.addColorStop(.5,'rgba(33,13,20,.31)');d.addColorStop(1,'rgba(38,7,9,0)');ctx.fillStyle=d;ctx.fillRect(0,0,128,128);
 let a=mesh(g,new T.PlaneGeometry(2*r,1.3*r),new T.MeshBasicMaterial({map:new T.CanvasTexture(cv),transparent:true,depthWrite:false}),0,.012,0);a.rotation.x=-PI/2;a.castShadow=false;return g
}
const fox=G(scene),fs=shadow(.69),body=G(fox,0,.59),head=G(body,0,.72,.045),tail=G(body,0,-.10,-.22);
ball(body,fur,0,.017,0,.325,.45,.295);ball(body,cream,0,-.032,.128,.25,.348,.19);
ball(head,orange,0,0,0,.567,.462,.464);
let ears=[],eyes=[],brows=[],legs=[],arms=[];
for(const s of [-1,1]){
 let ear=G(head,s*.34,.30,-.07);ears.push(ear);
 let profile=[[0,-.105],[.161,-.066],[.197,.026],[.189,.114],[.139,.26],[.061,.401],[.02,.429],[0,.431]];
 spindle(ear,paw,profile,0,0,0).scale.z=.67;
 spindle(ear,fur,profile,0,-.025,.02).scale.set(1,.91,.69);
 spindle(ear,pink,profile,0,.003,.073).scale.set(.64,.72,.55);
 ball(head,cream,s*.274,-.139,.254,.275,.18,.184).rotation.z=s*.31;
 ball(head,cream,s*.375,-.115,.212,.23,.114,.126).rotation.z=s*.35;
 const eye=G(head,s*.216,.028,.421);eyes.push(eye);eye.rotation.y=s*.32;
 ball(eye,iris,0,0,0,.078,.098,.043); ball(eye,pupil,0,.011,.009,.071,.086,.042);
 ball(eye,white,-.019,.048,.046,.019);ball(eye,white,.029,-.017,.05,.008);
 brows.push(curve(head,paw,[[s*.164,.185,.408],[s*.218,.20,.378],[s*.282,.182,.352]],.014));
 const leg=G(fox,.135*s,.407,0);legs.push(leg);
 ball(leg,fur,0,-.09,0,.127,.187,.125);
 ball(leg,paw,0,-.258,.001,.098,.132,.104);ball(leg,paw,0,-.318,.048,.111,.088,.156);
 const arm=G(body,.253*s,.173,.008);arms.push(arm);
 ball(arm,fur,0,-.132,.012,.108,.19,.114);ball(arm,paw,0,-.321,.032,.092,.144,.101);
}
ball(head,cream,0,-.132,.399,.254,.159,.177);
ball(head,nose,0,-.072,.569,.082,.055,.051);ball(head,white,-.022,-.054,.612,.012,.007,.009);
const jaw=ball(head,paw,0,-.20,.551,.064,.024,.014);
const smile=curve(head,paw,[[-.097,-.163,.556],[0,-.194,.571],[.097,-.163,.556]],.009);
for(let s of [-1,1]) for(let j=0;j<3;j++) ball(head,bark,s*(.126+.026*j),-.124+.015*(j%2),.541-.009*j,.006);
for(let j=0;j<3;j++)ball(head,orange,(j-1)*.06,.421,.07,.055,.098,.081).rotation.z=-.62;
tor(body,teal,0,.305,0,.278,.069).rotation.x=PI/2;
ball(body,teal,-.18,.267,.24,.095,.106,.064);
ball(body,teal,-.258,.162,.24,.065,.19,.044).rotation.z=-.55;
ball(body,gold,0,.272,.320,.047);
const brush=G(tail);brush.rotation.x=-.9;
spindle(brush,fur,[[0,-.05],[.12,.08],[.197,.26],[.229,.47],[.196,.65],[0,.655]],0,0,0);
spindle(brush,cream,[[0,.638],[.198,.646],[.17,.735],[.116,.814],[.06,.894],[0,.99]],0,0,0);
// Preserve all joint names so the same motion clips work across species.
if (animal !== 'fox') {
  const rabbit=animal==='rabbit';
  fur.color.setHex(rabbit?0xe8dacf:0x93532d);
  orange.color.setHex(rabbit?0xfff3e1:0xac6335);
  paw.color.setHex(rabbit?0xe1bdae:0x633c2b);
  jaw.material=nose;
  teal.color.setHex(rabbit?0xc24862:0x2780ad);
  brush.visible=false;
  ball(tail,rabbit?cream:fur,0,.04,-.13,.136);
  for (const [i,ear] of ears.entries()) {
    ear.clear();
    ear.position.set((i?1:-1)*(rabbit?.21:.368),.309,-.048);
    ball(ear,fur,0,rabbit?.257:.046,0,rabbit?.129:.172,rabbit?.37:.168,.10);
    ball(ear,pink,0,rabbit?.268:.062,.044,rabbit?.084:.108,rabbit?.279:.105,.071);
  }
}
const bot=G(scene),bs=shadow(.67),cab=G(bot,0,.28),bh=G(cab,0,.807,0),antenna=G(bh,0,.33,0);
box(cab,gold,0,.244,0,.63,.513,.48,.127);
box(cab,shell,0,.258,.028,.58,.452,.482,.124);
ball(cab,steel,0,.54,0,.158,.129,.148);
disk(cab,teal,0,.269,.28,.109,.029); disk(cab,led,0,.269,.298,.066,.012);
box(bh,shell,0,0,0,.924,.628,.648,.203);
box(bh,ink,0,-.008,.176,.881,.532,.345,.161);
box(bh,screen,0,-.004,.21,.844,.484,.313,.144);
ball(antenna,steel,0,.061,0,.022,.13,.022);const beacon=ball(antenna,red,0,.18,0,.072);
let boteyes=[],botarms=[],wheels=[],happy=[];
for(const s of [-1,1]){
 ball(bh,gold,s*.451,.003,-.014,.091,.169,.164);
 ball(bh,teal,s*.518,.003,-.014,.037,.102,.101);
 const eye=ball(bh,led,s*.161,.034,.373,.044,.072,.018);boteyes.push(eye);
 happy.push(curve(bh,led,[[s*.16-.058,.019,.381],[s*.16,.066,.381],[s*.16+.058,.019,.381]],.015));
 ball(bh,flat(0xff907c),s*.25,-.06,.36,.046,.014,.012);
 const arm=G(cab,s*.33,.36,0);botarms.push(arm);
 ball(arm,steel,0,0,0,.093);ball(arm,steel,0,-.142,0,.055,.156,.055);
 ball(arm,teal,0,-.207,0,.076);box(arm,shell,0,-.307,.008,.14,.164,.147,.058);
 ball(arm,gold,0,-.42,.006,.091,.101,.096);
 for(let j=-1;j<2;j++)ball(arm,steel,.046*j,-.50,.023,.024,.061,.03);
 let wheel=G(cab,.376*s,0,0);wheels.push(wheel);wheel.rotation.y=s*PI/2;
 tor(wheel,ink,0,0,0,.211,.072);disk(wheel,steel,0,0,.009,.194,.10);disk(wheel,gold,0,0,.068,.148,.032);disk(wheel,teal,0,0,.09,.059,.03);
 for(let i=0;i<6;i++)disk(wheel,steel,.11*sin(i*tau/6),.11*cos(i*tau/6),.09,.019,.014);
}
const mouth=G(bh,0,-.117,.373);
curve(mouth,led,[[-.082,.022,0],[0,-.008,.01],[.082,.022,0]],.011);
const hole=ball(mouth,led,0,0,.003,.036,.025,.007);
const axle=mesh(cab,new T.CylinderGeometry(.056,.056,.895,20),steel);axle.rotation.z=PI/2;
const log=G(scene);
disk(log,bark,0,0,0,.282,.132);
for(let s of [-1,1]){
 disk(log,oak,0,0,.067*s,.254,.01);
 for(let r of [.055,.112,.178,.211])tor(log,wood,.012,-.014,.074*s,r,.005);
 disk(log,bark,0,0,.075*s,.039,.012);
 curve(log,wood,[[.064,.184,.076*s],[.06,.125,.076*s],[.092,.096,.076*s]],.006);
}
const broken=G(scene);
for(const a of [0,2.82]){
 const piece=mesh(broken,new T.TorusGeometry(.212,.068,10,38,2.36),ink);piece.rotation.z=a;
}
disk(broken,steel,0,0,0,.105,.082);disk(broken,gold,0,0,.05,.064,.018);
broken.rotation.x=-1.42;broken.rotation.z=-.7;


// Meadow, rolling hills and sunlit woodland.
const forest=G(scene), vista=G(scene),meadow=G(scene);
const sky=mesh(scene,new T.SphereGeometry(54,48,40),new T.ShaderMaterial({
 side:T.BackSide,depthWrite:false,uniforms:{night:{value:0},dusk:{value:0}},
 vertexShader:`varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
 fragmentShader:`varying vec3 d;uniform float dusk,night;
 void main(){vec3 p=normalize(d);float y=p.y;
 vec3 noon=mix(vec3(1.,.965,.76),vec3(.23,.72,.91),smoothstep(-.08,.42,y));
 vec3 eve=mix(vec3(1.,.63,.25),vec3(.98,.30,.35),smoothstep(0.,.24,y));
 eve=mix(eve,vec3(.18,.135,.365),smoothstep(.21,.52,y));
 float r=length(p- normalize(vec3(.014,.099,-1.)));
 eve=mix(eve,vec3(1.,.98,.68),1.-smoothstep(.076,.078,r));
 eve+=vec3(.35,.21,.04)*exp(-r*7.);
 vec3 moon=mix(vec3(.48,.37,.64),vec3(.026,.068,.24),smoothstep(-.09,.27,y));
 vec2 uv=p.xy/max(.01,-p.z);
 vec2 cell=uv*95.;
 float seed=fract(sin(dot(floor(cell),vec2(51.3,71.8)))*4509.25);
 moon+=vec3(.8,.92,1.)*step(.924,seed)*exp(-36.*dot(fract(cell)-.5,fract(cell)-.5));
 moon+=vec3(.44,.57,.86)*exp(-r*18.);
 moon=mix(moon,vec3(.98,.98,.84),1.-smoothstep(.048,.049,r));
 gl_FragColor=vec4(mix(mix(noon,eve,dusk),moon,night),1.);}`
}));sky.castShadow=false;
const groundMat=mat(0x91bb59);
const floor=mesh(meadow,new T.PlaneGeometry(60,45),groundMat,0,-.008,12);floor.rotation.x=-PI/2;floor.castShadow=false;
const path=mesh(meadow,new T.PlaneGeometry(55,2.33,110,1),mat(0xeeb87a),0,.001,0);path.rotation.x=-PI/2;path.castShadow=false;
for (const mat of [path.material,groundMat]){
 mat.onBeforeCompile=shader=>{
  shader.vertexShader='varying vec3 land;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nland=(modelMatrix*vec4(position,1.)).xyz;');
  shader.fragmentShader='varying vec3 land;\n'+shader.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>
   float a=land.x+.32*land.z;
   float b=land.z+.31*sin(land.x*4.);
   float shade=sin(a*2.1)*cos(b*2.78)+.44*sin(a*5.+b*2.)-.22*cos(10.*a-b);
   diffuseColor.rgb*=mix(vec3(.52,.61,.64),vec3(1.,.99,.93),smoothstep(-.82,.58,shade));`);
 }
}
const att=path.geometry.attributes.position;
for(let i=0;i<att.count;i++)att.setY(i,att.getY(i)+sin(att.getX(i)*1.3)*.12+rand()*.15);
function batch(p,geo,arr,cast=false,material=mat(0xffffff)){
 const b=new T.InstancedMesh(geo,material,arr.length),o=new T.Object3D();let k=0;
 for(const [x,y,z,w,h,d,col,rz=0,rx=0,ry=0] of arr){
  o.position.set(x,y,z);o.scale.set(w,h,d);o.rotation.set(rx,ry,rz);o.updateMatrix();b.setMatrixAt(k,o.matrix);b.setColorAt(k++,C(col));
 }
 b.castShadow=cast;b.receiveShadow=true;p.add(b);return b;
}
const pick=a=>a[Math.floor(rand()*a.length)];
const bushes=[],trunks=[],leaves=[],blades=[],petals=[],pebbles=[],stems=[],ridges=[],pine=[],cloud=[],shade=[];
const low=new T.SphereGeometry(1,10,7), cyl=new T.CylinderGeometry(.72,1,1,12),leafGeo=new T.SphereGeometry(1,15,11);
for(let i=0;i<156;i++){
 let z=-2.6-rand()*17,x=rand()*42-21,w=.125+rand()*.39,h=5+rand()*6;
 if(z>-5 && abs(x)<2.9)continue;
 let c=pick([0x8c5448,0x643d3b,0x583945,0xa5623a]);
 trunks.push([x,h/2,z,w,h,w,c,(rand()-.5)*.13]);
 for(let j=0;j<4;j++){
 let s=j%2?1:-1;trunks.push([x+s*.48,2.85+j*.74,z,w*.34,1.69,w*.32,c,-s*.77]);
 }
 for(let j=0;j<7;j++){
 let r=1+rand()*1.7;leaves.push([x+rand()*3-1.5,4.25+rand()*3,z+rand()*3-1.5,r,r*.69,r,pick([0x266948,0x409552,0x9bc63e,0x78ad36,0xabc548])]);
 }
}
for(let i=0;i<275;i++){
 let x=rand()*34-17,z=-2.02-rand()*9,r=.25+rand()*.94;
 bushes.push([x,r*.15,z,r*1.2,r,r,pick([0x459354,0x397e4f,0x74b83e,0x2f7857,0x9dbb36])]);
}
for(let i=0;i<1350;i++){
 let x=rand()*26-13,z=(rand()<.5?-1:1)*(1.04+rand()*2.55),h=.07+rand()*.25;
 const c=pick([0x839d28,0x639a2c,0x79ac33,0xb8ce47,0x477f37]);
 for(let j=0;j<5;j++)blades.push([x+rand()*.14,.39*h,z+rand()*.16,.021+rand()*.019,h*(.8+rand()*.75),.017,c,(rand()-.5)*1.6,rand()-.5]);
 if(i%5===0){
  const y=.14+rand()*.27,f=pick([0xfffbdc,0xffca2b,0xff9479,0xfffed6,0xbca9ff]);
  stems.push([x,y*.5,z,.009,y,.009,0x47762a]);
  for(let j=0;j<5;j++)petals.push([x+.048*sin(j*tau/5),y+.04*cos(j*tau/5),z-.01-.032*cos(j*tau/5),.034,.046,.025,f,-j*tau/5,-.44]);
  petals.push([x,y,z+.008,.035,.032,.029,0xff920b]);
 }
}
for(let i=0;i<295;i++){
 let x=rand()*26-13,z=(rand()-.5)*2.6,r=rand()*.043+.01;
 pebbles.push([x,0,z,r*1.6,.016,r, pick([0xffd993,0xdb9958,0xe8a66f,0xf9ce87])]);
}
for(let j=0;j<4;j++)for(let i=-7;i<=7;i++){
 let x=i*3+rand()*2,r=3+rand()*6,y=(2.6-j*.44)*(.5+rand()*.74)-2.5;
 ridges.push([x,y-3,-26+j*5,r,4,r*.48,[0xb4829e,0x805e91,0x58507e,0x384069][j]]);
}
for(let i=0;i<105;i++){
 let x=rand()*36-18,h=.7+rand()*2.27,z=-7-rand()*4;
 for(let j=0;j<3;j++)pine.push([x,-1.12+h*j*.21,z,h*(.29-j*.045),h*.61,h*(.29-j*.045),0x283855]);
}
for(let i=0;i<39;i++){
 let x=(rand()<.5?-1:1)*(6.5+rand()*15),z=-25-rand()*7;
 cloud.push([x,3.1+rand()*9,z,1+rand()*5,.046+rand()*.165,.35,0xffbf93]);
}
batch(forest,cyl,trunks);batch(forest,leafGeo,leaves);batch(forest,leafGeo,bushes);
batch(meadow,new T.ConeGeometry(1,1,4),blades);batch(meadow,low,petals);batch(meadow,cyl,stems);batch(meadow,low,pebbles);
batch(vista,leafGeo,ridges,false,flat(0xffffff));batch(vista,new T.ConeGeometry(1,1,7),pine,false,flat(0xffffff));
const clouds=batch(vista,low,cloud,false,flat(0xffffff));
const tree=G(forest,-.51,0,.11);
const base=spindle(tree,bark,[[.84,0],[.582,.32],[.488,.71],[.467,2.9],[.356,5.5],[.32,8]],0,0,0);
const bark2=mat(0x9e5637);
for(let j=0;j<14;j++){
 let ang=j*tau/14,r=.454;
 curve(tree,j%2?bark2:bark,[[.81*cos(ang),.02,.81*sin(ang)],[.554*cos(ang),.32,.554*sin(ang)],[r*cos(ang),1.27,r*sin(ang)],[r*cos(ang+.07),2.66,r*sin(ang+.07)],[.33*cos(ang),5,.33*sin(ang)]],.042+rand()*.037)
}
for(let s of [-1,1]){
 curve(tree,bark,[[0,2.54,0],[s*.57,3.38,0],[s*1.75,3.91,-.18],[s*2.16,4.55,-.4]],.159);
 for(let i=0;i<5;i++)ball(tree,mat(pick([0x669734,0x91ba30,0x80ae3a])),s*(1.4+rand()),4.15+rand(),-.2+rand()*.5,1.35,.83,1.1).castShadow=false;
}
for(let i=0;i<9;i++){
 let s=i%2?1:-1,x=-.4+s*(.72+rand()*.56),z=-.44+rand()*.18;
 ball(forest,cream,x,.132,z,.048,.126,.048);
 ball(forest,red,x,.25,z,.139,.09,.14);
 ball(forest,cream,x+.044,.293,z+.11,.021);
}
const motes=batch(scene,low,Array.from({length:240},()=>[rand()*23-11,rand()*5,rand()*-6+.72,.008,.008,.008,0xffef9b]),false,flat(0xffffff));
const moth=G(scene),wings=[];
for(let s of [-1,1]){
 let w=G(moth);wings.push(w);
 ball(w,mat(0x28beff),.081*s,.026,0,.09,.074,.022);
 ball(w,mat(0x2461be),.047*s,-.066,0,.049,.055,.013);
 ball(w,white,.11*s,.045,.018,.022);
}
ball(moth,ink,0,0,0,.014,.082,.013);
const rays=G(forest);
for(let i=0;i<8;i++){
 let m=new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,
 vertexShader:`varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
 fragmentShader:`varying vec2 v;void main(){float f=sin(3.14159*v.x)*sin(3.14159*v.y);gl_FragColor=vec4(1.,.78,.32, .082*f*f);}`});
 const shaft=mesh(rays,new T.PlaneGeometry(i%2?1.34:.46,9),m,i*2.12-9,2.92,-1.72-i*.28);shaft.rotation.z=-.54;shaft.castShadow=false;
}
scene.fog=new T.FogExp2(0xffefba,.087);


return {
  renderer,scene,cam,sun,rim,fill,
  forest,vista,groundMat,path,sky,clouds,tree,motes,moth,wings,
  fox,body,fs,head,tail,eyes,ears,arms,legs,brows,jaw,
  bot,bs,bh,cab,antenna,beacon,boteyes,happy,botarms,hole,mouth,wheels,log,broken,
};
}
