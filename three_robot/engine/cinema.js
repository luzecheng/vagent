// Fast3D film pass. Work in scene-linear light; tone map once, before external titles and subtitles.
import * as THREE from '../node_modules/three/build/three.module.js';
import { dressSet } from './set_dressing.js';

// Key, edge, indirect floor bounce, lens diffusion, background separation.
const STOCK = {
  cloud_observatory:  [0xffddb4, 0xffb462, 0x39536b, .12, .62],
  morning_metropolis: [0xffd5a2, 0xffcf8e, 0xdcb595, .072, .60],
  rainy_metropolis:   [0x9de1ff, 0xff927b, 0x54589a, .14, .72],
  midnight_forest:    [0xaccfff, 0x82daff, 0x274362, .15, .51],
  midnight_road_real: [0xffb358, 0x9ac6ff, 0x1a1410, .00, .24],
  lakeside_pier_real: [0xffd5a0, 0xffb866, 0x261810, .00, .20],
  warm_atelier:       [0xffcf97, 0xffad55, 0x995137, .14, .60],
  zen_ink_pavilion:   [0xe0f2ea, 0xffdfaa, 0x568a89, .12, .35],
  quantum_vault:      [0xb3ddff, 0x649fff, 0x284591, .14, .47],
  bio_horizon:        [0xb8f3ff, 0x51ffcd, 0x368c85, .13, .52],
  macro_warroom:      [0xd4f1e4, 0xffc477, 0x3b674d, .10, .42],
  editorial_studio:   [0xfff5ea, 0xff5753, 0x5e3840, .056, .34],
};

function groundRig(scene, robot, key, renderer, stage) {
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  Object.assign(key.shadow.camera, {left:-2.5, right:2.5, top:2.5, bottom:-2.5, near:.25, far:18});
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.bias = -.00022;
  key.shadow.normalBias = .007;
  key.shadow.intensity = .77;
  scene.add(key.target);
  robot.root.traverse(obj => {
    if (!obj.isMesh || obj.material?.transparent) return;
    obj.castShadow = true;
    obj.receiveShadow = true;
  });
  stage.group.traverse(obj => {
    if (obj.isMesh && obj.geometry.type === 'PlaneGeometry' && obj.geometry.parameters.width >= 60 &&
        Math.abs(obj.rotation.x + Math.PI/2) < .01 && Math.abs(obj.position.y) < .01) {
      obj.receiveShadow = true;
    }
  });

  // Occlusion under each ankle fades independently as that foot leaves the ground.
  const soles = [robot.rig.legL?.ankle, robot.rig.legR?.ankle].filter(Boolean).map(ankle => {
    const material = new THREE.ShaderMaterial({
      uniforms: { strength: {value: 1} }, transparent: true, depthWrite: false,
      vertexShader: `varying vec2 p; void main(){
        p=uv*2.-1.; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
      fragmentShader: `varying vec2 p; uniform float strength; void main(){
        float d=dot(p,p);
        gl_FragColor=vec4(.003,.004,.009,strength*(.52*exp(-6.*d)+.21*exp(-3.*d))); }`,
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(.38,.58), material);
    mesh.rotation.x = -Math.PI/2;
    mesh.renderOrder = 3;
    stage.group.add(mesh);
    return {ankle,mesh};
  });
  // A broad penumbra, aligned with the key. Keeps the shadow visible on emissive decks.
  const pool = new THREE.Mesh(new THREE.PlaneGeometry(1,1),new THREE.ShaderMaterial({
    transparent:true, depthWrite:false,
    vertexShader:`varying vec2 p; void main(){p=uv;
      gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`varying vec2 p;
      void main(){
        float w=.036+.17*p.y;
        float d=(p.x-.5)/w;
        float a=exp(-d*d)*(1.-smoothstep(.64,1.,p.y))*smoothstep(.0,.12,p.y);
        gl_FragColor=vec4(.002,.004,.009,a*(.57-.14*p.y));
      }`,
  }));
  stage.group.add(pool);
  pool.renderOrder=2;
  const point = new THREE.Vector3();
  return (visible) => {
    key.target.position.set(robot.root.position.x, .7, 0);
    pool.visible=visible;
    const dx=-key.position.x/key.position.y, dz=-key.position.z/key.position.y;
    const reach=Math.min(3.8,Math.hypot(dx,dz)*1.85);
    pool.rotation.set(-Math.PI/2,0,Math.atan2(-dx,-dz));
    pool.position.set(robot.root.position.x+dx*.71,.003,robot.root.position.z+dz*.71);
    pool.scale.set(1.92,reach+.48,1);
    key.position.add(key.target.position);
    if (robot.fx.contactShadow) robot.fx.contactShadow.visible = visible;
    for (const {ankle,mesh} of soles) {
      mesh.visible = visible;
      if (!visible) continue;
      ankle.localToWorld(point.set(0,-.085,.044));
      mesh.position.set(point.x,.005,point.z);
      mesh.rotation.z = robot.root.rotation.y;
      mesh.material.uniforms.strength.value = Math.exp(-Math.max(0,point.y)*16);
    }
  };
}

function finishCeramic(robot, rim) {
  const fx = robot.fx;
  if (!fx.visorMat) return;  // authored GLB materials own their look
  robot.visorFace.cinematic = true;
  for (const material of [fx.helmetMat, fx.armorMat]) {
    material.envMapIntensity = .58;
    material.roughness = .32;
    material.clearcoat = .54;
    material.clearcoatRoughness = .24;
    material.color.setHex(0xd8e0eb);
    const u = material.userData.rimUniforms;
    u.uRimColor.value.copy(rim);
    u.uRimIntensity.value = .075;
  }
  fx.visorMat.envMapIntensity = .26;
  fx.visorMat.specularIntensity = .42;
  fx.visorMat.emissiveIntensity = 1.02;
  fx.visorMat.clearcoat = .20;
  fx.visorMat.color.setHex(0x455573);
  fx.titaniumTrimMat.roughness = .32;
  // Fine machined double bezel and a recessed dial around the pulsing power core.
  const bezel = new THREE.Mesh(new THREE.TorusGeometry(.064,.0028,8,64),fx.titaniumTrimMat);
  bezel.position.z = .006;
  fx.chestCore.add(bezel);
  const vents = new THREE.InstancedMesh(new THREE.BoxGeometry(.002,.006,.002),
    new THREE.MeshStandardMaterial({color:0x293655, roughness:.49, metalness:.65}), 24);
  const mat = new THREE.Matrix4();
  for (let i = 0; i < 24; i++) {
    const a = i*Math.PI/12;
    vents.setMatrixAt(i,mat.makeRotationZ(a).setPosition(-.058*Math.sin(a),.058*Math.cos(a),.008));
  }
  fx.chestCore.add(vents);
}

function makeLens(renderer, W, H, stock, morning, shafts) {
  if (!renderer.extensions.has('EXT_color_buffer_float')) return null;
  // Multisample both depth and color. Averaged linear-light mip levels make diffusion
  // independent of delivery resolution; sharp foreground pixels never sample the backdrop.
  const target = new THREE.WebGLRenderTarget(W,H,{
    type: THREE.HalfFloatType, samples: Math.min(4,renderer.capabilities.maxSamples),
    depthTexture: new THREE.DepthTexture(W,H,THREE.UnsignedIntType),
    generateMipmaps:true, minFilter:THREE.LinearMipmapLinearFilter,
  });
  const uniforms = {
    invVP:{value:new THREE.Matrix4()}, eye:{value:new THREE.Vector3()}, air:{value:1},
    plate:{value:target.texture}, depth:{value:target.depthTexture}, focus:{value:10},
    ranges:{value:new THREE.Vector2(.1,90)}, strength:{value:stock[4]},
    gain:{value:stock[3]}, daylight:{value:morning ? 1 : 0},
    scale:{value:H/1280}, enabled:{value:1},
  };
  const shader = new THREE.ShaderMaterial({
    defines:shafts ? {OBSERVATORY:1} : {}, uniforms, depthWrite:false, depthTest:false,
    vertexShader: `varying vec2 v; void main(){v=uv;gl_Position=vec4(position.xy,0.,1.);}`,
    fragmentShader: `
    uniform sampler2D plate, depth;
    uniform float focus, strength, gain, scale, daylight, enabled;
    uniform vec2 ranges;
    #ifdef OBSERVATORY
    uniform mat4 invVP;
    uniform vec3 eye;
    uniform float air;
    // Integrate warm in-scattering through the louvered dome up to the nearest surface.
    float shafts(vec2 uv, float z) {
      vec4 h=invVP*vec4(uv*2.-1.,z*2.-1.,1.);
      vec3 delta=h.xyz/h.w-eye;
      vec3 ray=normalize(delta);
      float start=max(0.,(eye.z-2.)/max(.01,-ray.z));
      float stop=min(length(delta),(eye.z+5.6)/max(.01,-ray.z));
      float stepSize=max(0.,stop-start)/16.;
      float jitter=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711,.005837))));
      float sum=0.;
      for(int i=0;i<16;i++){
        float s=start+(float(i)+jitter)*stepSize;
        vec3 p=eye+s*ray;
        // Intersect the light ray with two skylight openings at y=6.
        vec2 q=p.xz+(6.-p.y)*vec2(-.68,-.48);
        float slit=smoothstep(-4.91,-4.49,q.x)*(1.-smoothstep(-2.3,-1.92,q.x));
        float lattice=smoothstep(.07,.27,abs(fract((q.x+.2*q.y)*1.18)-.5));
        sum+=slit*(1.-smoothstep(-1.5,.15,p.z))*(.16+.84*lattice)*smoothstep(-6.,-4.3,q.y)*(1.-smoothstep(5.,6.,p.y))*exp(-.068*s);
      }
      return sum*stepSize*.067*air;
    }
    #endif
    varying vec2 v;
    void main(){
      vec3 sharp=textureLod(plate,v,0.).rgb;
      float z=texture2D(depth,v).x;
      float dist=ranges.x*ranges.y/(ranges.y-z*(ranges.y-ranges.x));
      float farWeight=smoothstep(.25, max(2.,focus*1.5), dist-focus);
      float defocus=max(farWeight, .55*smoothstep(.4, max(1.5,focus*.6), focus-dist));
      float lens=clamp(4.8/focus,.30,1.);
      float blur=enabled*strength*defocus;
      float lod=log2(max(1.,scale*(1.4+10.*lens)*strength));
      vec3 soft=textureLod(plate,v,lod).rgb;
      vec3 rgb=mix(sharp,soft,clamp(blur*(1.35+lens),0.,1.));
      vec3 halo=textureLod(plate,v,3.6).rgb*.6+textureLod(plate,v,5.3).rgb*.4;
      rgb+=gain*max(halo-.16,0.)*enabled;
      #ifdef OBSERVATORY
      rgb+=vec3(1.,.54,.225)*shafts(v,z);
      #endif
      // Aerial perspective and subtle lens falloff, with no filtering of the caption layer.
      rgb=mix(rgb,vec3(.54,.73,.96),.095*daylight*farWeight*enabled);
      vec2 p=(v-.5)*vec2(1.2,1.);
      rgb*=1.-.245*enabled*smoothstep(.09,.64,dot(p,p));
      gl_FragColor=vec4(max(vec3(0.),rgb),1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
      float noise=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711,.005837))));
      gl_FragColor.rgb+=(noise-.5)/255.;
    }`,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2,2),shader);
  quad.frustumCulled = false;
  const flatCamera = new THREE.OrthographicCamera();
  return (scene,camera,subject,amount,state) => {
    uniforms.focus.value = camera.position.distanceTo(subject.position)+(state.focusOffset || 0);
    if (shafts) {
      camera.updateMatrixWorld();
      uniforms.eye.value.copy(camera.position);
      uniforms.invVP.value.multiplyMatrices(camera.matrixWorld,camera.projectionMatrixInverse);
      uniforms.air.value = (state.worldState?.atmosphere ?? 1)*(1-state.modeWeights.editorial);
    }
    uniforms.ranges.value.set(camera.near,camera.far);
    uniforms.enabled.value = amount;
    renderer.setRenderTarget(target);
    renderer.render(scene,camera);
    renderer.setRenderTarget(null);
    renderer.render(quad,flatCamera);
  };
}

export function createCinema({scene, camera, renderer, stageWorld, plan, robotObj, lights, showActor, W, H}) {
  const theme = plan.world_theme === 'rainy_metropolis' && plan.world_spec?.city_mode === 'morning_clear'
    ? 'morning_metropolis' : (plan.world_theme || 'midnight_forest');
  const stock = STOCK[theme] || STOCK.midnight_forest;
  const morning = theme === 'morning_metropolis';
  const [key, edge, bounce] = stock.slice(0,3).map(v=>new THREE.Color(v));
  const {keyLight,moonRim,hemi} = lights;
  const ground = showActor ? groundRig(scene, robotObj, keyLight, renderer, stageWorld) : null;
  finishCeramic(robotObj,edge);
  const skipDress = theme === "cloud_observatory" || theme === "lakeside_golden" || theme === "lakeside_cobalt" || theme.endsWith("_real") || theme === "real_plate";
  const dress = skipDress ? () => {} : dressSet(stageWorld.group, theme);
  const initial = [keyLight, moonRim, hemi].map(l => ({
    pos:l.position.clone(), color:l.color.clone(), power:l.intensity,
  }));
  const initialBounce = hemi.groundColor.clone();
  const exposure = renderer.toneMappingExposure;
  const lens = makeLens(renderer,W,H,stock,morning,theme==="cloud_observatory");
  if (!lens) console.warn("[Three3D] Half-float unavailable, using direct lighting.");
  return {
    reset() {
      // Legacy stages may not have a world timeline. No accumulation over random seeks or workers.
      [keyLight,moonRim,hemi].forEach((light,i) => {
        light.color.copy(initial[i].color);
        light.position.copy(initial[i].pos);
        light.intensity = initial[i].power;
      });
      hemi.groundColor.copy(initialBounce);
      renderer.toneMappingExposure = exposure;
    },
    render(t,state) {
      const visible = showActor && state.modeWeights.editorial < .25;
      if (robotObj.fx.coreLight) robotObj.fx.coreLight.intensity *= .055;
      if (robotObj.fx.coreHalo) robotObj.fx.coreHalo.material.opacity *= .54;
      keyLight.color.lerp(key,.72);
      keyLight.position.x *= 1.45;
      keyLight.intensity *= .83;
      hemi.intensity *= .55;
      hemi.groundColor.lerp(bounce,.45);
      moonRim.color.lerp(edge,.76);
      moonRim.intensity *= 1.20;
      renderer.toneMappingExposure *= .90;
      if (morning) {
        keyLight.position.set(-5.2,3.8,1.6);
        moonRim.position.set(-3,2.5,-4);
        scene.fog.density *= 3.0;
        scene.fog.color.setHex(0xffd2a2);
        keyLight.intensity *= 1.65;
        hemi.groundColor.lerp(bounce,.35);
      }
      ground?.(visible);
      dress(t,state);
      if (lens) lens(scene,camera,robotObj.root,visible ? 1 : 0,state);
      else renderer.render(scene,camera);
    }
  };
}
