// Cloud Observatory. Procedural, meter-scale assets; each worker builds the same scene.
import * as T from '../node_modules/three/build/three.module.js';
import { ATELIER_LIGHTING_PRESETS, createWorldLightingDriver } from './world_themes.js';

const tau = Math.PI * 2;
function mesh(parent, geometry, material, x=0, y=0, z=0) {
  const obj = new T.Mesh(geometry,material);
  obj.position.set(x,y,z);
  parent.add(obj);
  return obj;
}
function ring(root,mat,r,tube,y=0,z=0) {
  return mesh(root,new T.TorusGeometry(r,tube,12,192),mat,0,y,z);
}
function turn(root,mat,profile,x,z) {
  return mesh(root,new T.LatheGeometry(profile.map(p=>new T.Vector2(...p)),96),mat,x,0,z);
}
function array(root,geo,mat,n,place) {
  const batch=new T.InstancedMesh(geo,mat,n);
  const pose=new T.Object3D();
  for(let i=0;i<n;i++){
    place(pose,i,i*tau/n);
    pose.updateMatrix();
    batch.setMatrixAt(i,pose.matrix);
  }
  root.add(batch);
  return batch;
}

// Tileable mineral field. RGB albedo, microsurface roughness and relief share the same veins.
function stoneMaps(random) {
  const size=512, rgb=new Uint8Array(size*size*4), relief=new Uint8Array(rgb.length);
  const noise=Float32Array.from({length:size*size},random);
  function sample(x,y,n) {
    x*=n;y*=n;
    const i=Math.floor(x), j=Math.floor(y), f=x-i, g=y-j;
    const at=(u,v)=>noise[(u&(n-1))+size*(v&(n-1))];
    return (1-g)*((1-f)*at(i,j)+f*at(i+1,j))+g*((1-f)*at(i,j+1)+f*at(i+1,j+1));
  }
  for(let i=0;i<size*size;i++){
    const x=(i%size)/size,y=Math.floor(i/size)/size;
    let v=0;
    for(let n=4;n<=256;n*=2) v+=(sample(x,y,n)-.5)*4/n;
    const stria=Math.abs(Math.sin(tau*(x*2+y+v*.72)));
    const vein=Math.exp(-35*stria)+.17*Math.exp(-6*stria);
    const c=36+v*28+vein*64+noise[i]*9;
    rgb.set([.57*c,c,1.16*c,255],i*4);
    relief.set([100+30*v+noise[i]*8,170+60*v+32*vein,0,255],i*4);
  }
  function map(data) {
    const m=new T.DataTexture(data,size,size);
    m.wrapS=m.wrapT=T.RepeatWrapping;
    m.minFilter=T.LinearMipmapLinearFilter;m.magFilter=T.LinearFilter;m.generateMipmaps=true;
    m.repeat.set(19,19);m.anisotropy=4;m.needsUpdate=true;
    return m;
  }
  const color=map(rgb);color.colorSpace=T.SRGBColorSpace;
  return {map:color,roughnessMap:map(relief)};
}

function horizon(root) {
  const sky=new T.ShaderMaterial({
    side:T.BackSide, depthWrite:false,
    uniforms:{clock:{value:0},dim:{value:0}},
    vertexShader:`varying vec3 ray;
      void main(){ray=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`uniform float clock,dim; varying vec3 ray;
    float hash(vec2 p){vec3 v=fract(p.xyx*vec3(.103,.097,.109));v+=dot(v,v.yzx+33.3);return fract((v.x+v.y)*v.z);}
    float noise(vec2 p){
      vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
      return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
    }
    float fbm(vec2 p){
      float n=0.,a=.54;
      for(int i=0;i<6;i++){n+=noise(p)*a;p=mat2(1.64,-1.21,1.21,1.64)*p+3.4;a*=.51;}
      return n;
    }
    void main(){
      vec3 d=normalize(ray);
      vec2 uv=d.xy/max(.12,-d.z);
      float h=uv.y, x=uv.x;
      float r=length(uv-vec2(-.104,.079));
      vec3 gold=vec3(1.,.47,.17);
      vec3 c=mix(vec3(1.25,.47,.19),vec3(.145,.24,.39),smoothstep(-.04,.145,h));
      c=mix(c,vec3(.003,.017,.058),smoothstep(.095,.275,h));
      vec2 star=uv*280.;
      c+=smoothstep(.17,.26,h)*step(.976,hash(floor(star)))*2.*exp(-80.*dot(fract(star)-.5,fract(star)-.5));
      c+=gold*(1.6*exp(-r*16.)+2.1*exp(-r*63.)+6.*(1.-smoothstep(.015,.016,r)));
      for(int i=0;i<3;i++) {
        float k=float(i);
        float top=.016-.026*k+.094*(fbm(vec2(x*15.,k*19.2))-.44);
        c=mix(c,mix(vec3(.54,.263,.177),vec3(.027,.078,.135),.38*k+.18)+gold*.45*exp(-r*11.),1.-smoothstep(top,top+.001,h));
      }
      vec2 p=vec2(x*16.+clock*.035,h*55.);
      float field=fbm(p);
      float density=1.-smoothstep(-.04,.016,h-.062*(field-.5));
      vec3 cloud=mix(vec3(.07,.148,.23),vec3(1.,.62,.36),smoothstep(.29,.68,field));
      cloud+=gold*exp(-r*8.)*smoothstep(.47,.62,field);
      c=mix(c,cloud,density);
      c*=1.-dim*.68*smoothstep(-.018,.041,h);
      gl_FragColor=vec4(c,1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`
  });
  const dome=mesh(root,new T.SphereGeometry(58,80,40),sky);
  dome.renderOrder=-10;
  return dome;
}

function instrument(parent,bronze,brass,light) {
  const wheel=new T.Group();parent.add(wheel);
  wheel.position.set(0,2.95,-6.55);
  // Turned bronze bezel with a brass vernier and twelve enamel hour stones.
  for(const [r,d] of [[3.22,.11],[3.37,.038],[3.04,.028],[2.72,.019]]) ring(wheel,d>.05?bronze:brass,r,d);
  array(wheel,new T.BoxGeometry(),brass,360,(p,i,a)=>{
    p.position.set(-2.89*Math.sin(a),2.89*Math.cos(a),0);
    p.rotation.z=a;p.scale.set(i%5?.009:.023,i%5?.062:i%15?.155:.258,.028);
  });
  array(wheel,new T.OctahedronGeometry(.086),light,12,(p,i,a)=>{
    p.position.set(-3.22*Math.sin(a),3.22*Math.cos(a),.105);
    p.rotation.z=a;p.scale.set(.64,1.5,1);
  });
  const orbit=new T.Group();wheel.add(orbit);
  orbit.rotation.x=1.05; orbit.rotation.z=.32;
  ring(orbit,brass,2.58,.015);
  ring(orbit,bronze,2.49,.021);
  const planet=mesh(orbit,new T.SphereGeometry(.245,64,40),brass,2.58);
  ring(planet,brass,.364,.012).rotation.x=.5;
  mesh(orbit,new T.SphereGeometry(.097,40,24),light,-2.58);
  return t=>{
    wheel.rotation.z=.12+t*.013;
    orbit.rotation.z=.36+t*.093;
    orbit.rotation.y=-.36+.18*Math.sin(t*.12);
  };
}

export function createObservatory(scene,plan) {
  const group=new T.Group();
  let seed=48673;
  const random=()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296);
  const mat=(color,metalness,roughness)=>new T.MeshStandardMaterial({color,metalness,roughness});
  const bronze=mat(0x825134,.81,.33), brass=mat(0xf5b863,.87,.24), enamel=mat(0x174053,.48,.24);
  const light=new T.MeshStandardMaterial({color:0xffca76,emissive:0xff9c42,emissiveIntensity:2.8});
  const maps=stoneMaps(random);
  const stone=new T.MeshPhysicalMaterial({...maps,roughness:.5,metalness:.23,clearcoat:.42,
    clearcoatRoughness:.31,bumpMap:maps.roughnessMap,bumpScale:.012});
  const dome=horizon(group);
  const deck=new T.Group();group.add(deck);
  const floor=mesh(deck,new T.PlaneGeometry(64,64),stone);
  floor.rotation.x=-Math.PI/2;floor.receiveShadow=true;
  floor.position.z=26.25;
  for(const y of [.09,.52,.61]) {
    mesh(group,new T.BoxGeometry(30,y===.09?.18:.036,.12),y===.52?brass:bronze,0,y,-5.63);
  }
  array(group,new T.CylinderGeometry(.018,.032,.46,12),brass,45,(p,i)=>{
    p.position.set((i-22)*.34,.35,-5.63);
  });
  const compass=new T.Group();deck.add(compass);compass.rotation.x=-Math.PI/2;
  for(const r of [1.25,1.29,2.06,2.28,3.4,3.48,4.8]) ring(compass,brass,r,.009);
  array(compass,new T.BoxGeometry(),brass,180,(p,i,a)=>{
    p.rotation.z=a;p.position.set(-2.17*Math.sin(a),2.17*Math.cos(a),.002);
    p.scale.set(.012,i%5?.055:.18,.003);
  });
  for(const side of [-1,1]){
    for(let i=0;i<3;i++){
      const x=side*(2.19+i*.61), z=-2.2-2.1*i;
      turn(group,bronze,[[.43,0],[.43,.13],[.35,.2],[.33,.42],[.26,.54],[.228,.7],[.22,5.7],[.32,5.91],[.43,6.01],[.43,6.5]],x,z);
      turn(group,enamel,[[.256,.71],[.245,2.48],[.235,5.64]],x,z);
      for(const y of [.14,.44,.62,.7,5.66,5.78,5.9]) {
        const band=ring(group,brass,y<.5?.358:.267,.028,y,z);band.position.x=x;band.rotation.x=Math.PI/2;
      }
      array(group,new T.CylinderGeometry(.012,.017,4.91,8),brass,20,(p,j,a)=>{
        p.position.set(x+.25*Math.cos(a),3.18,z+.25*Math.sin(a));
      });
      const sconce=mesh(group,new T.CylinderGeometry(.045,.045,.78,32),light,x,1.59,z+.33);
      for(const y of [-.43,.43]) mesh(sconce,new T.SphereGeometry(.093,24,16),brass,0,y);
    }
  }
  for(const r of [2.21,2.34,2.82,2.94,3.55]) {
    const arch=mesh(group,new T.TorusGeometry(r,.066,16,160,Math.PI),brass,0,4.32,5.3-r*3.4);
    arch.rotation.y=.015;
  }
  for(const side of [-1,1]) {
    mesh(group,new T.BoxGeometry(2.2,4,10),enamel,side*3.06,8.13,-4.5);
    for(const y of [6.09,6.21,6.52]) mesh(group,new T.BoxGeometry(2.34,.055,10),brass,side*3.05,y,-4.5);
  }
  for(const r of [2.14,2.26,2.45]) {
    mesh(group,new T.TorusGeometry(r,.065,16,128,Math.PI),brass,0,6.07,-2.2);
  }
  const move=instrument(group,bronze,brass,light);
  const dust=array(group,new T.IcosahedronGeometry(.004),light,440,p=>{
    p.position.set(random()*9-4.5,random()*6,random()*8-6);p.scale.setScalar(.36+random());
  });
  scene.fog=new T.FogExp2(0x765356,.035);
  const presets=Object.fromEntries(Object.entries(ATELIER_LIGHTING_PRESETS).map(([k,p])=>[k,{
    ...p, hemiSky:new T.Color(0x92beef),hemiGround:new T.Color(0x5c4953),
    keyPos:new T.Vector3(-3.3,4,2.5),rimPos:new T.Vector3(-3.2,3,-4.8),
    fog:new T.Color(0x415578),fogDensity:.028, exposure:p.exposure*.94,
  }]));
  const driver=createWorldLightingDriver(presets,{scene});
  return {group,
    // Static irradiance and rough reflections from the actual room. Reinject the first
    // filtered cube into the second capture for a second indirect bounce.
    captureLight(renderer,actor){
      if(plan.cinematic===false) return;
      const visible=actor.visible;
      actor.visible=false;dust.visible=false;
      const pmrem=new T.PMREMGenerator(renderer);
      const cube=new T.WebGLCubeRenderTarget(256,{
        type:renderer.extensions.has('EXT_color_buffer_float')?T.HalfFloatType:T.UnsignedByteType,
      });
      const probe=new T.CubeCamera(.08,80,cube);
      probe.position.set(0,1.38,0);
      let previous;
      try {
        scene.environment=null;
        for(let pass=0;pass<2;pass++){
          probe.update(renderer,scene);
          const next=pmrem.fromCubemap(cube.texture);
          scene.environment=next.texture;
          previous?.dispose();previous=next;
        }
      } finally {
        actor.visible=visible;dust.visible=true;
        pmrem.dispose();cube.dispose();
      }
    },
    update(args){
      const {t,cx,camera}=args;
      const s=driver.apply(args);
      dome.position.copy(camera.position);
      dome.material.uniforms.clock.value=t;
      dome.material.uniforms.dim.value=s.skyDim;
      deck.position.x=-cx;
      move(t);
      dust.position.set(Math.sin(t*.25)*.25,Math.sin(t*.42)*.24,0);
    }
  };
}
