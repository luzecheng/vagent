import * as T from 'three';
import {V,mesh,group,ball,rod,tapered,clamp,ease,pulse} from './cast.js';
const {sin,cos,PI,abs,max,min}=Math;
export function landscape(scene){
 let seed=9412;
 const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
 const R=(a,b)=>a+(b-a)*rand(),pick=a=>a[Math.floor(rand()*a.length)];
 // The same ridge silhouette anchors the home valley, flashback and flooded valley.
 const skyUniforms={hi:{value:new T.Color()},lo:{value:new T.Color()},sun:{value:new T.Color()},t:{value:0},cloud:{value:0}};
 const sky=mesh(scene,new T.SphereGeometry(108,48,32),new T.ShaderMaterial({
 side:T.BackSide,depthWrite:false,uniforms:skyUniforms,
 vertexShader:`varying vec3 ray;
 void main(){ray=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
 fragmentShader:`
 uniform vec3 hi,lo,sun; uniform float t,cloud;varying vec3 ray;
 float hash(vec2 p){return fract(1e4*sin(dot(p,vec2(11.1,33.7))));}
 float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1)),f.x),f.y);}
 void main(){vec3 d=normalize(ray);float y=max(.0,d.y);vec3 col=mix(lo,hi,smoothstep(-.01,.56,y));
 float r=distance(d,normalize(vec3(.16,.214,-1)));
 vec2 v=d.xz/max(.052,d.y+.04)*1.8+vec2(t*.026,0.);
 float f=n(v)*.50+n(v*2.2)*.25+n(v*4.8)*.15+n(v*10.3)*.10;
 col+=sun*(.24*exp(-r*4.)+1.6*exp(-r*19.)+1.5*(1.-smoothstep(.044,.046,r)));
 col=mix(col,mix(lo*.79,hi*.53,smoothstep(.37,.72,f)),smoothstep(.41,.62,f+cloud*.135)*smoothstep(.01,.14,y)*(.6+.35*cloud));
 gl_FragColor=vec4(col,1.);
 #include <colorspace_fragment>
 }`}),0,0,0);
 sky.renderOrder=-5;
 const fog=scene.fog=new T.FogExp2(0xffcd99,.052);
 const amb=new T.HemisphereLight(0xffedd6,0x947e85,1.65);scene.add(amb);
 const sun=new T.DirectionalLight(0xffecbc,2.6);sun.position.set(-4.2,7,3);scene.add(sun);
 sun.castShadow=true;sun.shadow.mapSize.set(1536,1536);
 Object.assign(sun.shadow.camera,{left:-8,right:8,top:7,bottom:-7,near:.5,far:32});
 sun.shadow.normalBias=.013;sun.shadow.bias=-.00045;
 const rim=new T.DirectionalLight(0xffc370,3.18);rim.position.set(2,4,-5);scene.add(rim);
 const fill=new T.DirectionalLight(0xc8ebff,.67);fill.position.set(2,1,5);scene.add(fill);
 const dummy=new T.Object3D();
 function many(p,geo,arr,material=new T.MeshStandardMaterial({roughness:1,flatShading:true})){
  let m=new T.InstancedMesh(geo,material,arr.length);
  arr.forEach(([x,y,z,w,h,d,c,rx,ry,rz],i)=>{
   dummy.position.set(x,y,z);dummy.scale.set(w,h,d);dummy.rotation.set(rx||0,ry||0,rz||0);
   dummy.updateMatrix();m.setMatrixAt(i,dummy.matrix);m.setColorAt(i,new T.Color(c));
  });
  m.receiveShadow=true;p.add(m);return m
 }
 const gem=new T.DodecahedronGeometry(1,0),crag=new T.IcosahedronGeometry(1,0);
 const peaks=[],snow=[],ridge=[];
 for(let j=0;j<3;j++)for(let i=-7;i<=7;i++){
  let x=i*6+R(-1.6,1.6),z=-30-j*9,h=R(6.2,11.6)+j*1.55,w=R(5,10);
  peaks.push([x,h/2-2,z,w,h,w*.7,pick([0x414565,0x535871,0x544d64]),0,i,0]);
  if(h>9)snow.push([x,h*.889-2,z,w*.23,h*.24,w*.163,0xe3e8f4,0,i,0])
 }
 many(scene,new T.ConeGeometry(1,1,7),[...peaks,...snow]);
 for(let i=0;i<160;i++){
  let x=R(-30,30),z=R(-30,-13),y=R(1,4)+abs(x)*.23;
  ridge.push([x,-1.8,z,R(3,6),y,R(3,4),pick([0x223849,0x394957,0x454552]),.17*i,.19*i,.13])
 }
 many(scene,gem,ridge);
 let pine=[],trunks=[],tops=[];
 function tree(x,y,z,h,far=false){
  let lean=R(-.06,.06),w=R(.143,.208)*h,k=far?3:6;
  trunks.push([x,y+h*.45,z,h*.024,h*.91,h*.024,0x533532,0,rand(),lean]);
  let bases=pick([[0x133237,0x1b4540,0x245449,0x316757,0x458263,0x76a364],[0x14263a,0x193444,0x164547,0x1b5552,0x387369,0x638e72]]);
  for(let j=0;j<k;j++){
   let u=j/k,Y=h*(.38+u*.57),a=w*(1-.66*u);
   pine.push([x-lean*Y,y+Y,z,a,h*(.43-u*.2),a,bases[Math.floor(u*6)],0,j*3.6,lean]);
   if(!far)for(let l=0;l<6;l++){
    let b=l*PI/3+j*.6,r=a*.53;
    tops.push([x-lean*Y+r*cos(b),y+Y-.096*h,z+r*sin(b),a*.55,h*(.091-u*.04),a*.43,bases[j],-.18*sin(b),-b,.23*cos(b)])
   }
  }
 }
 for(let i=0;i<220;i++){
  let x=R(-29,29),z=R(-26,-13);tree(x,R(-1.9,-.87),z,R(2.1,5.3)+abs(x)*.128,true)
 }
 for(let k of [-1,1])for(let j=0;j<41;j++){
  let x=k*R(5.2,23),z=R(-12,-5.5);
  tree(x,-1.6,z,R(4.8,9))
 }
 for(let k of [-1,1])for(let i=0;i<7;i++)tree(k*(3.22+i*1.78),-.67,-2.2-R(.1,1),R(3.8,8.4));
 many(scene,new T.CylinderGeometry(.56,1,1,7),trunks);
 // Scalloped, layered fir boughs
 const canopy=new T.CylinderGeometry(.023,1,1,32,3);
 const attr=canopy.attributes.position;
 for(let n=0;n<attr.count;n++){
  const x=attr.getX(n),z=attr.getZ(n),y=attr.getY(n),a=Math.atan2(z,x),j=.5-y;
  const k=1+.24*cos(8*a)*j+.081*sin(13*a)-.27*sin(3.14*j);
  attr.setXYZ(n,k*x,y-.09*j*j*cos(8*a),z*k)
 }
 canopy.computeVertexNormals();
 many(scene,canopy,pine);
 many(scene,crag,tops);
 const bank=group(scene);
 const soil=mesh(bank,new T.BoxGeometry(40,1.6,8.8),0x496444,0,-.802,2.97);soil.receiveShadow=true;
 const rocks=[],grass=[],bloom=[];
 for(let i=0;i<525;i++){
  let x=R(-17,17),z=i<347?R(-2.5,-1.38):R(2.4,4.32);
  let w=R(.12,.76),y=R(-.42,-.16);
  rocks.push([x,y,z,w,w*R(.51,.94),w*.74,pick([0x61575b,0x545963,0x677475,0x76665a]),i,0,i*.43])
 }
 for(let i=0;i<3400;i++){
  let x=R(-14,14),z=R(-1.41,4.4);
  let h=R(.044,.33)*(abs(z)<.62?.18:1);
  grass.push([x,.25*h,z,.033,h,.029,pick([0x74954a,0x3c742e,0x8baf57,0x537846,0xa2b467]),R(-.4,.4),x,R(-.5,.5)]);
  if(i%13===0&&abs(z)>.77){
   let tint=pick([0xffdd81,0xff9f3d,0xfbc0af,0xa9b7ff,0xffecb2]);
   for(let j=0;j<5;j++)bloom.push([x+.033*cos(j*1.256),h*.72,z+.033*sin(j*1.256),.036,.025,.033,tint,i,j,0])
  }
 }
 many(bank,gem,rocks).castShadow=true;
 const blades=many(bank,new T.ConeGeometry(1,1.5,4),grass);
 const flowers=many(bank,crag,bloom);
 let stones=[];
 for(let i=0;i<330;i++){
  let x=R(-14,14),z=R(-.75,.75);
  stones.push([x,0,z,R(.018,.145),.015,R(.02,.097),pick([0xa29a68,0x938f6c,0x77844e]),0,i])
 }
 many(bank,gem,stones);
 const ledge=group(scene);
 let slab=mesh(ledge,new T.CylinderGeometry(2.6,3.2,2.8,10),0x565565,0,-1.42,.64);slab.receiveShadow=true;
 for(let i=0;i<62;i++){
  let a=i*PI/31;
  mesh(ledge,gem,pick([0x4d5159,0x6d6c6b,0x818084,0x525569]),2.58*cos(a),R(-1.5,-.42),.64+2.48*sin(a)).scale.set(R(.43,.92),.63,.74)
 }
 const moss=many(ledge,new T.ConeGeometry(1,1.3,5),grass.slice(0,900).map(r=>[r[0]*.145,.04,r[2]*.67,.042,r[4]*.69,.036,0x678678,0,0,r[9]]));
 const geo=new T.PlaneGeometry(54,40,290,225);geo.rotateX(-PI/2);
 const uni={time:{value:0},wave:{value:0},height0:{value:0},front:{value:0},foam:{value:new T.Color()},deep:{value:new T.Color()},lightC:{value:new T.Color()}};
 const water=mesh(scene,geo,new T.ShaderMaterial({side:T.DoubleSide,uniforms:uni,fog:true,
 vertexShader:`uniform float time,front,wave,height0;varying vec3 pos;varying float crest;
 void main(){vec3 p=position;float x=p.x,z=p.z-13.,t=time;
 float q=z-front+.26*sin(x*1.56+t*1.7)+.08*sin(x*3.13+t*4.);
 float ridge=1.-smoothstep(-1.7,2.1,q);
 float w=.28*sin(z*2.-t*5.+x)+.21*cos(x*3.1+z*1.4+t*4.)+.11*sin(x*4.+t*6.-z*4.);
 crest=exp(-q*q*.46);
 p.y=height0+.035*cos(4.*x+z*2.-t*3.)+.026*sin(z*8.-t*4.+x*2.)+
 wave*(ridge*1.6+crest*.99+w*(.32+.69*ridge+.28*crest));
 pos=vec3(x,p.y,z);
 gl_Position=projectionMatrix*viewMatrix*vec4(pos,1.);}`,
 fragmentShader:`varying vec3 pos;varying float crest;
 uniform vec3 foam,deep,lightC;uniform float time,wave;
 float n(vec2 p){return sin(p.x*4.+sin(p.y*4.6))*.45+.35*sin(p.y*5.-p.x*2.)+.2*sin(p.x*9.+p.y*7.);}
 void main(){vec2 p=pos.xz;float t=time;
 float d=length(cameraPosition-pos);
 vec3 N=normalize(cross(dFdx(pos),dFdy(pos)));
 vec3 v=normalize(cameraPosition-pos);
 float f=pow(1.-clamp(abs(dot(N,v)),.0,1.),3.);
 vec2 uv=p+vec2(t*.23,-t*(.68+wave*2.7));
 float rip=n(uv*.71)+.42*n(uv*1.93);
 float streak=sin(p.y*21.+sin(p.x*4.+p.y*3.+t)*2.-t*4.);
 float a=.29+.37*f+.21*N.y+.07*rip+.04*streak;
 vec3 col=mix(deep,lightC,clamp(a,0.,1.));
 float wr=n(uv*4.28)+.56*n(uv*7.52)+.37*n(uv*10.94);
 float white=smoothstep(.54,1.06,rip*.51+.24*streak+.34*wr+.74*wave*crest);
 col+=foam*(.043+.042*wr+.036*streak+.036*rip);
 col=mix(col,foam,white*(.68+.31*wave));
 float shine=pow(max(0.,dot(reflect(-v,N),normalize(vec3(.16,.34,-1)))),8.);
 col+=foam*(shine*.48+.12*f);
 col=mix(col,lightC,smoothstep(7.,42.,d)*.57);
 gl_FragColor=vec4(col,1.);
 #include <colorspace_fragment>
 }`}),0,0,0);water.material.fog=false;water.frustumCulled=false;
 const debris=[];
 for(let i=0;i<37;i++){
  let obj=group(scene);debris.push([obj,R(-6,6),R(-3.6,1.5),R(.3,.89),R(0,PI*2)]);
  if(i%3===0)mesh(obj,gem,0x574946,0,0,0).scale.set(.57,.51,.84);
  else{
   tapered(obj,0x553328,0,0,0,.17,.245,2.85,9);
   tapered(obj,0xc18c5e,0,1.43,0,.15,.15,.03,9);
   rod(obj,0x64432f,[0,.11,0],[.58,.83,0],.107,.038);
   rod(obj,0x502e23,[0,-.58,0],[-.56,-.16,.12],.097,.056)
  }
 }
 const spray=many(scene,crag,Array.from({length:980},()=>[0,0,0,1,1,1,pick([0xfff6e0,0xd4efff,0xe7dbc1])]));
 spray.frustumCulled=false;
 const rainPts=[];
 for(let i=0;i<3200;i++){
  let x=R(-11,11),y=R(-6,13),z=R(-9,6);rainPts.push(x,y,z,x-.057,y-.206,z+.01)
 }
 const rain=new T.LineSegments(new T.BufferGeometry().setAttribute("position",new T.Float32BufferAttribute(rainPts,3)),
   new T.LineBasicMaterial({transparent:true,color:0xd5edff,opacity:.37,depthWrite:false}));
 scene.add(rain);
 const spots=[];
 for(let i=0;i<490;i++)spots.push(R(-15,15),R(-1,9),R(-9,2.6));
 const motes=new T.Points(new T.BufferGeometry().setAttribute("position",new T.Float32BufferAttribute(spots,3)),new T.PointsMaterial({color:0xffdf89,size:.035,transparent:true,opacity:.87}));scene.add(motes);
 const hues={
  sunset:[0x436397,0xffc393,0xffbd6f,0xfbd39c,0x0a4860,0x77d7ce,0xffecc4],
  overcast:[0x303651,0xc6b6ab,0x735946,0xa4b4bd,0x153652,0x77acae,0xe6f3ec],
  storm:[0x0b132c,0x718390,0x242334,0x8095ae,0x332529,0xaa835f,0xeee2cd],
  flood:[0x18253e,0x899cab,0x5e4957,0x92aabb,0x2c2833,0x8c7666,0xffe8c4],
  after:[0x344d83,0xffbe91,0xff9141,0xcab0a8,0x1d3550,0x8f9fad,0xffe8c0],
  memory:[0x6386b5,0xffcc82,0xffd18e,0xffd6ad,0x245c63,0x6abcad,0xffecb9],
  dusk:[0x172150,0xb8818a,0xe08350,0x8c83a5,0x152343,0x666693,0xd5e3fa]};
 function animate(s,t,u,cam,x){
  const {world:w,action:a}=s,late=['after','flood','dusk'].includes(w),wet=w==='storm'||w==='flood',surge=a==='surge';
  let [h,l,r,f,d,g,j]=hues[w];sky.position.copy(cam.position);
  for(let [k,c] of Object.entries({hi:h,lo:l,sun:r}))skyUniforms[k].value.set(c);
  skyUniforms.cloud.value=wet?1:w==='overcast'?.85:0;skyUniforms.t.value=t*(wet?2.7:1);
  fog.color.set(f);fog.density=(wet?.049:.033)+(s.camera==='close'?.026:0);
  amb.color.set(wet?0xb8d4ff:w==='dusk'?0xa5bbff:0xfff2e2);
  amb.intensity=wet?1.16:1.48;
  sun.position.set(x-4,8,3);sun.target.position.set(x,0,0);
  sun.target.updateMatrixWorld();
  sun.color.set(wet?0xc3dcff:w==='dusk'?0xffbc8f:0xffe3bd);sun.intensity=wet?1.34:w==='dusk'?1.41:2.55;
  rim.color.set(wet?0x9ad6ff:w==='dusk'?0xff9078:0xffc075);rim.intensity=w==='memory'?4.75:3.22;
  if(wet)amb.intensity+=2.33*pulse(u,.148,.162,.173,.205);
  uni.time.value=t;uni.deep.value.set(d);uni.lightC.value.set(g);uni.foam.value.set(j);
  let front=surge?-14.9+17*ease(-.09,1.22,u):a==='run'||a==='fall'?-4.5+u*1.3:-6.3;
  uni.wave.value=wet?(a==='climb'?.24:1):0;uni.front.value=front;
  uni.height0.value=late&&!surge?-1.12:wet?-.68:-.35;
  bank.visible=!late&&!surge;ledge.visible=late&&!surge;
  ledge.position.x=0;ledge.rotation.x=a==='climb'?.178:0;ledge.position.y=a==='climb'?.114:0;
  blades.position.x=.046*sin(3.4*t);flowers.position.x=.074*sin(3.4*t);
  moss.position.x=.03*sin(3*t);
  for(let [m,mx,mz,k,b] of debris){
   m.visible=wet&&a!=='climb';m.position.set(mx+.62*sin(t*1.7+b),.67+.32*sin(t*4+b)-.23*mz,front+mz);
   m.rotation.set(1.12+sin(t+b)*.36,b+t*.73,b+t*.84);m.scale.setScalar(k)
  }
  spray.visible=wet&&a!=='climb';
  if(spray.visible){
   for(let i=0;i<spray.count;i++){
    let k=(t*1.67+i*.3819)%1,xx=sin(86.02*i)*7.4;
    let sz=(.012+.039*abs(sin(943*i)))*(1-k*.68);
    dummy.position.set(xx+.43*k,1.29+sin(xx*3+t)*.27+k*(1-k)*(3.8+5.5*sin(i*9.54)),front+.73*cos(i*36)+k*1.17);
    dummy.scale.set(sz,sz*1.53,sz);dummy.updateMatrix();spray.setMatrixAt(i,dummy.matrix)
   }
   spray.instanceMatrix.needsUpdate=true
  }
  rain.visible=wet;rain.position.set(x-(t*3.25)%1.43,-(t*13)%3.2,0);rain.material.opacity=a==='climb'?.24*(1-u):.32;
  motes.visible=!wet;motes.position.set(.54*sin(t),.34*cos(t*1.5),.22*cos(t))
 }
 return animate
}
