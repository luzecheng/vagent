// Add geometry to the actual stage, in metres, leaving a clear track down the middle.
import * as T from '../node_modules/three/build/three.module.js';

function randomSource(seed) {
  return () => ((seed = Math.imul(seed, 1664525) + 1013904223 >>> 0) / 4294967296);
}
function add(parent, geometry, material, x, y, z) {
  const obj = new T.Mesh(geometry, material);
  obj.position.set(x,y,z);
  parent.add(obj);
  return obj;
}
const box = (parent, mat, w,h,d,x,y,z) => add(parent,new T.BoxGeometry(w,h,d),mat,x,y,z);
const finish = (color,metalness=.12,roughness=.5) => new T.MeshStandardMaterial({color,metalness,roughness});
const lamp = (color,power) => new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(power)});
const uvVertex = `varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;

function dawn(root,rand) {
  // Infinite-looking layers of sunlit cirrus. The sun sits behind the geometry of the skyline.
  const bytes = Uint8Array.from({length:256*256},()=>rand()*256);
  const noise = new T.DataTexture(bytes,256,256,T.RedFormat);
  noise.wrapS = noise.wrapT = T.RepeatWrapping;
  noise.minFilter = noise.magFilter = T.LinearFilter;
  noise.needsUpdate = true;
  const sky = new T.ShaderMaterial({
    depthWrite:false, uniforms:{clock:{value:0},noiseMap:{value:noise}},
    vertexShader: uvVertex, fragmentShader:`
    varying vec2 v;
    uniform float clock;
    uniform sampler2D noiseMap;
    float clouds(vec2 p) {
      float a=.54, s=0.;
      for(int i=0;i<6;i++) {
        s+=a*texture2D(noiseMap,p/256.).r;
        p = mat2(1.82,.87,-.87,1.82)*p;
        a*=.5;
      }
      return s;
    }
    void main(){
      vec2 p = (v-.5)*vec2(90.,54.)+vec2(0.,7.);
      float h = smoothstep(1.,18.,p.y);
      vec3 col = mix(vec3(2.,1.14,.54),vec3(.085,.41,.94),pow(h,.54));
      vec2 q=p-vec2(-2.4,6.7);
      float r=length(q);
      float n=clouds(vec2(p.x*.38+clock*.018,p.y*1.25+.19*p.x)+18.);
      float veil=smoothstep(.42,.77,n);
      col=mix(col, mix(vec3(2.1,1.48,.98),vec3(.76,.93,1.4),h),veil*.83);
      col+=vec3(1.,.52,.18)*(1.7*exp(-r*.38)+.35*exp(-abs(q.y)*1.2));
      col+=vec3(1.,.81,.47)*(9.*smoothstep(.0,.12,max(0.,.53-r))+2.1*exp(-r*1.6));
      gl_FragColor=vec4(col,1.);
    }`,
  });
  const screen = add(root,new T.PlaneGeometry(90,54),sky,0,7,-31);
  screen.renderOrder = 1;
  return t => { sky.uniforms.clock.value=t; };
}

function plant(parent, x,z, size, rand, warm) {
  const vase = new T.Group();
  vase.position.set(x,0,z);
  vase.scale.setScalar(size);
  parent.add(vase);
  const contact=new T.MeshBasicMaterial({color:0x0c0809, transparent:true, opacity:.28,depthWrite:false});
  const pad=add(vase,new T.CircleGeometry(.225,32),contact,.04,.006,0);
  pad.rotation.x=-Math.PI/2;
  pad.scale.x=1.35;
  const clay=finish(warm ? 0x93401d : 0x365666,.2,.36);
  const trim=finish(0xe2ae69,.67,.24);
  add(vase,new T.CylinderGeometry(.235,.16,.42,36),clay,0,.21,0).castShadow = true;
  add(vase,new T.CylinderGeometry(.227,.232,.022,36),trim,0,.416,0);
  add(vase,new T.CylinderGeometry(.196,.196,.016,36),finish(0x322121),0,.43,0);
  add(vase,new T.CylinderGeometry(.162,.165,.038,36),trim,0,.023,0);
  const points=[],colors=[],indices=[];
  for (let i=0;i<52;i++) {
    const a=i*2.39996;
    const s=i/52;
    const height=(.95-s*.68)*(.69+.44*rand());
    const spread=.1+.49*s;
    const width=.045+.07*rand();
    const c=new T.Color(0x135649).lerp(new T.Color(0x94b945),rand()*.68);
    const offset=points.length/3;
    for (let j=0;j<=9;j++) {
      const t=j/9, w=width*Math.pow(Math.sin(Math.PI*t),.74);
      for(const side of [-1,0,1]) {
        const r=.08*s+spread*t*t;
        points.push(Math.cos(a)*r-Math.sin(a)*w*side, .43+height*t-.34*s*t*t*t-Math.abs(side)*w*.25,
          Math.sin(a)*r+Math.cos(a)*w*side);
        const tone=(.36+.86*t)*(side===0 ? 1.25 : 1);
        colors.push(c.r*tone,c.g*tone,c.b*tone);
      }
      if(j<9) for(let l=0;l<2;l++) {
        const n=offset+j*3+l;
        indices.push(n,n+1,n+3,n+1,n+4,n+3);
      }
    }
  }
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(points,3));
  g.setAttribute('color',new T.Float32BufferAttribute(colors,3));
  g.setIndex(indices);
  g.computeVertexNormals();
  const leaves=add(vase,g,new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide,roughness:.51}),0,0,0);
  leaves.castShadow=true;
  return leaves;
}

function terrace(root, morning, rand, updates) {
  if(morning) updates.push(dawn(root,rand));
  const rail=finish(morning ? 0x97704a : 0x314661,.78,.27);
  const light=lamp(morning ? 0xffde98 : 0x72cdfa,morning ? 1.4 : 2.1);
  const glass = new T.MeshPhysicalMaterial({
    color:morning ? 0x639cba : 0x326597, transparent:true, opacity:.22, depthWrite:false,
    roughness:.16, metalness:.22, clearcoat:.55,
  });
  box(root,rail,22,.047,.072,0,.86,-3.12);
  box(root,light,22,.009,.012,0,.878,-3.08);
  box(root,glass,22,.40,.016,0,.65,-3.12);
  for (let i=-6;i<=6;i++) box(root,rail,.032,.42,.05,1.66*i+.82,.65,-3.1);
  const garden = new T.Group();
  root.add(garden);
  if (morning) {
    const left=plant(garden,-1.97,-1.72,1.08,rand,false);
    const right=plant(garden,2.06,-1.86,.82,rand,false);
    updates.push((t,st)=>{
      garden.position.x=-Math.sin(st.st.cx*.7)*.27;
      left.rotation.z=Math.sin(t*1.44)*.027;
      right.rotation.z=Math.sin(t*1.44-.74)*.023;
    });
  }
  // Slanting morning light pools or wet, broken ribbons of reflected city lights.
  const sheen = new T.ShaderMaterial({
    uniforms:{clock:{value:0}}, transparent:true, depthWrite:false,
    blending:T.AdditiveBlending, vertexShader:uvVertex,
    defines:morning ? {DAWN:1} : {},
    fragmentShader:`varying vec2 v;uniform float clock;
    void main(){
      vec2 p=(v-.5)*vec2(22.,14.);
      #ifdef DAWN
        float u=p.y+.40*p.x+.26;
        float strip=1.-smoothstep(.6,1.15,abs(u));
        float rail=sin(u*4.3)*.5+.5;
        gl_FragColor=vec4(1.,.47,.15,.14*strip*(.6+.4*rail));
      #else
        float ripple=sin(270.*p.y+sin(p.x*49.+clock)*.34)*.026 + .07*sin(41.*p.y+5.3*p.x);
        float d=p.x+ripple;
        vec3 col=vec3(.14,.45,1.)*exp(-abs(d+1.17)*4.)+vec3(1.,.24,.17)*exp(-abs(d-1.15)*4.7);
        float fleck=.68+.14*sin(120.*p.y)+.18*sin(p.y*280.+p.x);
        gl_FragColor=vec4(col,.40*fleck*smoothstep(-5.,1.5,p.y));
      #endif
    }`,
  });
  const tile=add(root,new T.PlaneGeometry(22,14),sheen,0,.002,4);
  tile.rotation.x=-Math.PI/2;
  updates.push(t=>{sheen.uniforms.clock.value=t;});
}

export function dressSet(root, theme) {
  const rand=randomSource(847),updates=[];
  if (theme.endsWith('_metropolis')) terrace(root,theme==='morning_metropolis',rand,updates);
  else if(theme==='midnight_forest') grove(root,rand,updates);
  else if(theme==='warm_atelier') library(root,rand,updates);
  else if(theme==='zen_ink_pavilion') blossom(root,rand,updates);
  else installations(root,theme,rand,updates);
  return (t,state) => {for(const update of updates) update(t,state);};
}

function batch(root, shape, material, items) {
  if (!items.length) return;
  const group = new T.InstancedMesh(shape,material,items.length);
  const pose = new T.Object3D();
  items.forEach(([x,y,z,w,h,d,angle=0,tint],i)=>{
    pose.position.set(x,y,z);
    pose.rotation.z=angle;
    pose.scale.set(w,h,d);
    pose.updateMatrix();
    group.setMatrixAt(i,pose.matrix);
    if(tint) group.setColorAt(i,tint);
  });
  root.add(group);
  return group;
}

function fireflies(root, count, rand, color, updates) {
  const geometry=new T.BufferGeometry();
  const pos=Array.from({length:count},()=>[(rand()-.5)*12,rand()*5,-1-rand()*7]);
  const attr=new T.Float32BufferAttribute(pos.flat(),3);
  geometry.setAttribute('position',attr);
  const mat=new T.ShaderMaterial({
    transparent:true,depthWrite:false,blending:T.AdditiveBlending,
    uniforms:{time:{value:0},tint:{value:new T.Color(color)}},
    vertexShader:`uniform float time; varying float brightness;
      void main(){
        float ph=position.x*8.+position.y;
        vec3 p=position + vec3(.16*sin(.62*time+ph),.14*cos(.87*time+ph),.1*sin(time+ph));
        gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
        brightness=.55+.45*sin(time*1.7+ph);
        gl_PointSize=clamp(135./gl_Position.w,4.,26.)*(.55+.7*brightness);
      }`,
    fragmentShader:`uniform vec3 tint;varying float brightness;
      void main(){vec2 p=2.*gl_PointCoord-1.;float r=dot(p,p);
        gl_FragColor=vec4(tint*2.,brightness*(exp(-r*7.)*.35+exp(-r*50.)));}`,
  });
  const motes=new T.Points(geometry,mat);
  motes.frustumCulled=false;
  root.add(motes);
  updates.push(t=>{mat.uniforms.time.value=t;});
}

function grove(root, rand, updates) {
  for(let row=0;row<3;row++) {
    const forest=new T.Group();
    root.add(forest);
    const bunches=[],trunks=[];
    for(let i=0;i<46;i++) {
      const x=(i-23)*.62+rand()*.5;
      const z=-4.1-row*2.3-rand()*1.4;
      const h=.69+row*.42+Math.min(1,Math.abs(x)/3.3)*rand()*2.9;
      const base=-.3+.26*Math.sin(x*1.6+row);
      trunks.push([x,base+.48*h,z,.027*h,h,.027*h]);
      const hue=new T.Color(0x092321).lerp(new T.Color(0x214358),row*.22+rand()*.3);
      for(let j=0;j<12;j++) {
        const k=j/12, r=h*(.050+.17*(1-k))*(1+rand()*.22);
        bunches.push([x,base+h*(.29+.68*k),z,r,h*(.18-.071*k),r,(rand()-.5)*.13,
          hue.clone().multiplyScalar(.66+.78*k+.29*rand())]);
      }
    }
    batch(forest,new T.CylinderGeometry(.6,1,1,5),finish(0x201721),trunks);
    // Scallop the branches rather than stacking smooth cones.
    const cone=new T.ConeGeometry(1,1,26,2);
    const p=cone.attributes.position;
    for(let j=0;j<p.count;j++) {
      const f=.72+.34*rand();
      p.setXYZ(j,p.getX(j)*f,p.getY(j)+rand()*.22,p.getZ(j)*f);
    }
    cone.computeVertexNormals();
    batch(forest,cone,new T.MeshStandardMaterial({roughness:.95,flatShading:true}),bunches);
    updates.push((t,st)=>{forest.position.x=-st.st.cx*(.51-row*.09);});
  }
  fireflies(root,116,rand,0xffc464,updates);
}

function library(root,rand,updates) {
  const wood=finish(0x4c2218,.13,.36),gold=finish(0xd78e47,.64,.26);
  const light=lamp(0xffca72,3.6);
  const windows=new T.Group();
  root.add(windows);
  const panes = new T.ShaderMaterial({
    vertexShader:uvVertex,fragmentShader:`varying vec2 v;
      void main(){
        vec3 c=mix(vec3(3.,1.03,.17),vec3(.18,.24,.46),smoothstep(.1,.95,v.y));
        c+=vec3(2.,.69,.16)*exp(-8.*length(v-vec2(.72,.44)));
        gl_FragColor=vec4(c,1.);
      }`,
  });
  box(windows,wood,27,4,.28,0,5.65,-6.45);
  for(let i=-2;i<=2;i++){
    const x=i*3.1;
    const arch=new T.CircleGeometry(1.30,64,0,Math.PI);
    add(windows,arch,panes,x,3.72,-6.10);
    const band=new T.TorusGeometry(1.31,.07,8,48,Math.PI);
    add(windows,band,wood,x,3.72,-6.05);
    add(windows,new T.TorusGeometry(.59,.02,8,32,Math.PI),gold,x,3.72,-6.01);
    for(let j=1;j<=7;j++) {
      const a=j*Math.PI/8;
      box(windows,wood,.03,1.31,.05,x+.65*Math.cos(a),3.72+.65*Math.sin(a),-6.01).rotation.z=a-Math.PI/2;
    }
    box(windows,wood,3.1,.14,.3,x,3.68,-6.0);
    box(windows,light,2.55,.013,.06,x,3.59,-6.01);
    for(let j=0;j<5;j++) box(windows,wood,2.73,.055,.19,x,.11+j*.70,-6.03);
  }
  updates.push((t,st)=>{windows.position.x=-((st.st.cx*.32)%3.1);});
  for (const s of [-1,1]) {
    const x=s*1.92, h=s>0 ? 3.25 : 3.82;
    add(root,new T.CylinderGeometry(.012,.012,7,10),gold,x,h+3.5,-2.2);
    add(root,new T.CylinderGeometry(.11,.29,.225,32,1,true),gold,x,h,-2.2);
    add(root,new T.SphereGeometry(.114,22,16),light,x,h-.115,-2.2);
  }
  plant(root,-1.94,-1.4,1.26,rand,true);
}

function blossom(root,rand,updates){
  const wood=finish(0x221d25,.19,.79);
  const blooms=[];
  const tree=new T.Group();
  root.add(tree);
  function branch(x,y,z,len,a,r,depth) {
    const path=[new T.Vector3(x,y,z)];
    for(let step=0;step<5;step++) {
      a+=(rand()-.47)*.48;
      x+=Math.cos(a)*len*.2;y+=Math.sin(a)*len*.2;z+=(rand()-.5)*.09;
      path.push(new T.Vector3(x,y,z));
      if(depth>0 && step%2===0) branch(x,y,z,len*(.38+rand()*.28),a+(step===2 ? -.72 : .63),r*.52,depth-1);
      if(depth===0) for(let i=0;i<5;i++) {
        const size=.016+rand()*.042;
        blooms.push([x+(rand()-.5)*.23,y+(rand()-.5)*.18,z+rand()*.22,size,size*.76,size,rand()*3.14,
          new T.Color(0xea7786).lerp(new T.Color(0xffe9c8),rand())]);
      }
    }
    add(tree,new T.TubeGeometry(new T.CatmullRomCurve3(path),9,r,6,false),wood,0,0,0);
  }
  branch(-3.82,3.46,-2.66,2.45,.33,.058,3);
  batch(tree,new T.IcosahedronGeometry(1,0),new T.MeshStandardMaterial({emissive:0x43151e}),blooms);
  updates.push(t=>{tree.rotation.z=.007*Math.sin(t*.9);});
  const sun=lamp(0xffdfab,2.18);
  add(root,new T.SphereGeometry(.58,42,24),sun,2.85,5.85,-24.95);
  const falls = batch(root,new T.IcosahedronGeometry(1,0),finish(0xfba391),
    Array.from({length:28},()=>[0,0,0,1,1,1]));
  falls.frustumCulled=false;
  const m=new T.Object3D();
  updates.push(t=>{
    for(let i=0;i<28;i++){
      const u=(i*2.177+t*(.05+.001*(i%7)))%1;
      m.position.set(-3.3+(i%9)*.42+u*2.35+.25*Math.sin(t+i),4.3-u*4.3,-1-i%5);
      m.rotation.set(1.9*t+i,.38,t+i);
      m.scale.set(.023,.009,.013);
      m.updateMatrix();falls.setMatrixAt(i,m.matrix);
    }
    falls.instanceMatrix.needsUpdate=true;
  });
}

function installations(root,theme,rand,updates) {
  const steel=finish(0x2d4258,.81,.28);
  const color = {quantum_vault:0x51c9ff,macro_warroom:0xffb147,editorial_studio:0xff4b37,bio_horizon:0x71ffe7}[theme];
  const neon=lamp(color,1.95);
  if (theme==='bio_horizon') {
    const helix = new T.Group();
    root.add(helix);
    const beads=[];
    for(let s of [-1,1]) {
      const pts=[];
      for(let i=0;i<=90;i++){
        const a=i*.19, x=s*.68*Math.cos(a), y=i*.065-2.92,z=s*.68*Math.sin(a);
        pts.push(new T.Vector3(x,y,z));
        if(i%3===0){
          beads.push([x,y,z,.072,.072,.072,0,new T.Color(s>0 ? 0x70ffd4 : 0xff9762)]);
          if(s>0) box(helix,steel,1.32,.025,.025,0,y,0).rotation.y=-a;
        }
      }
      add(helix,new T.TubeGeometry(new T.CatmullRomCurve3(pts),110,.022,6),neon,0,0,0);
    }
    batch(helix,new T.SphereGeometry(1,12,8),lamp(0xffffff,1.65),beads);
    helix.position.set(-1.94,2.64,-4.8);
    helix.rotation.z=-.25;
    updates.push(t=>{helix.rotation.y=t*.19;});
    fireflies(root,110,rand,0x6dffde,updates);
  } else if (theme==='editorial_studio') {
    const slats=[];
    for(let s of [-1,1]) for(let i=0;i<32;i++) slats.push([s*(1.46+i*.078),2.5,-4.3+.04*i,.044,5,.095]);
    batch(root,new T.BoxGeometry(),finish(0x55545b,.48,.36),slats);
    for (let s of [-1,1]) box(root,neon,.022,5,.04,1.44*s,2.5,-4.23);
  } else {
    // Fine graduated scales on an instrument ring, orbiting behind the explainer area.
    const hub=new T.Group();
    root.add(hub);
    hub.position.set(0,2.74,-5.8);
    const ticks=[];
    for(let i=0;i<180;i++) {
      const a=Math.PI*i/90;
      ticks.push([-Math.sin(a)*2.56,Math.cos(a)*2.56,0,.012,i%5===0 ? .118 : .036,.01,a]);
    }
    batch(hub,new T.BoxGeometry(),neon,ticks);
    hub.rotation.x=theme==='macro_warroom'?1.12:.36;
    updates.push(t=>{hub.rotation.z=t*.044;});
  }
}
