/**
 * Topic-Adaptive 3D World Themes for Vagent's Fast3D Stage Engine:
 *   - `quantum_vault`    : Deep-space blue-gold quantum lattice + volumetric light pillars + mirrored glass floor
 *   - `rainy_metropolis` : Rainy midnight rooftop + bokeh neon skyscrapers + falling rain streaks + wet reflections
 *   - `warm_atelier`     : Warm amber sunset colonnade & library silhouettes + volumetric sunbeams + golden dust motes
 *   - `editorial_studio` : Minimalist monochrome + crimson Apple Keynote / Vox studio + overhead softboxes + matte reflections
 *   - `macro_warroom`    : Obsidian-emerald & amber-gold geopolitical radar warroom + rotating wireframe globe + sweep floor
 *   - `zen_ink_pavilion` : Eastern sumi-e ink mountain silhouettes + Xuan-paper mist + distant pavilion + mirror lake ripples
 *   - `bio_horizon`      : Crisp ice-white & bio-mint glass cleanroom dome + Tyndall overhead rays + floating helix particles
 *
 * (`midnight_forest` lives in stage_world.js as the classic upgraded baseline.)
 */
import * as THREE from '../node_modules/three/build/three.module.js';

function clamp01(x) {
  return Math.max(0, Math.min(1, x));
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function makeRadialSpriteTexture(stops, size = 256) {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  for (const [offset, color] of stops) g.addColorStop(offset, color);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createSkyBackdrop(topHex, midHex, lowHex) {
  const skyUniforms = {
    uTop: { value: new THREE.Color(topHex) },
    uMid: { value: new THREE.Color(midHex) },
    uLow: { value: new THREE.Color(lowHex) },
  };
  const skyMat = new THREE.ShaderMaterial({
    uniforms: skyUniforms,
    depthWrite: false,
    fog: false,
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uTop;
      uniform vec3 uMid;
      uniform vec3 uLow;
      varying vec2 vUv;
      void main() {
        float y = clamp(vUv.y, 0.0, 1.0);
        vec3 col = y > 0.50
          ? mix(uMid, uTop, smoothstep(0.50, 0.96, y))
          : mix(uLow, uMid, smoothstep(0.06, 0.50, y));
        gl_FragColor = vec4(col, 1.0);
        #include <colorspace_fragment>
      }
    `,
  });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(92, 54), skyMat);
  mesh.position.set(0, 8.8, -32);
  return { mesh, uniforms: skyUniforms };
}

function createBokehLayer(stageGroup, colorA, colorB, seed = 2027) {
  const bokehGroup = new THREE.Group();
  const texA = makeRadialSpriteTexture([
    [0.0, colorA[0]],
    [0.55, colorA[1]],
    [0.84, colorA[2]],
    [1.0, 'rgba(0,0,0,0)'],
  ], 128);
  const texB = makeRadialSpriteTexture([
    [0.0, colorB[0]],
    [0.55, colorB[1]],
    [0.84, colorB[2]],
    [1.0, 'rgba(0,0,0,0)'],
  ], 128);
  const rng = mulberry32(seed);
  const sprites = [];
  for (let i = 0; i < 14; i++) {
    const sm = new THREE.SpriteMaterial({
      map: i % 2 === 0 ? texA : texB,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      fog: false,
    });
    const sp = new THREE.Sprite(sm);
    const sz = 0.78 + rng() * 1.45;
    sp.scale.set(sz, sz, 1);
    const bx = (rng() - 0.5) * 6.8;
    const by = 0.65 + rng() * 3.4;
    const bz = -3.4 - rng() * 5.0;
    sp.position.set(bx, by, bz);
    bokehGroup.add(sp);
    sprites.push({ sp, bx, by, bz, ph: rng() * Math.PI * 2, spd: 0.35 + rng() * 0.45 });
  }
  const veilMat = new THREE.MeshBasicMaterial({
    color: 0x050a18,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
    fog: false,
  });
  const veil = new THREE.Mesh(new THREE.PlaneGeometry(36, 22), veilMat);
  veil.position.set(0, 3.5, -2.2);
  bokehGroup.add(veil);
  stageGroup.add(bokehGroup);

  return function updateBokeh(t, bokehStrength) {
    const bk = clamp01(bokehStrength || 0);
    veilMat.opacity = bk * 0.42;
    for (let i = 0; i < sprites.length; i++) {
      const b = sprites[i];
      b.sp.visible = bk > 0.01;
      if (bk > 0.01) {
        b.sp.position.x = b.bx + Math.sin(t * b.spd + b.ph) * 0.22;
        b.sp.position.y = b.by + Math.cos(t * b.spd * 0.8 + b.ph) * 0.16;
        b.sp.material.opacity = bk * (0.50 + 0.18 * Math.sin(t * 1.4 + b.ph));
      }
    }
  };
}

// ============================================================================
// THEME 1: `quantum_vault` — Deep-space blue-gold lattice + light pillars + mirrored glass floor
// ============================================================================
function makeQuantumFloorTextures() {
  const size = 512;
  const colC = document.createElement('canvas');
  colC.width = size;
  colC.height = size;
  const ctx = colC.getContext('2d');

  const roughC = document.createElement('canvas');
  roughC.width = size;
  roughC.height = size;
  const rctx = roughC.getContext('2d');

  ctx.fillStyle = '#060d1e';
  ctx.fillRect(0, 0, size, size);
  rctx.fillStyle = '#262626'; // glossy obsidian glass mirror floor (~0.15 roughness)
  rctx.fillRect(0, 0, size, size);

  // Precision blue-gold circuit grid
  const step = size / 4;
  ctx.strokeStyle = 'rgba(56, 189, 248, 0.22)';
  ctx.lineWidth = 2;
  for (let p = 0; p <= size; p += step) {
    ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, size); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(size, p); ctx.stroke();
  }
  // Fine gold diagonal lattice accents & intersection nodes
  ctx.strokeStyle = 'rgba(255, 209, 102, 0.12)';
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.moveTo(0, 0); ctx.lineTo(size, size);
  ctx.moveTo(size, 0); ctx.lineTo(0, size);
  ctx.stroke();

  for (let gx = 0; gx <= size; gx += step) {
    for (let gy = 0; gy <= size; gy += step) {
      ctx.beginPath();
      ctx.arc(gx, gy, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(255, 209, 102, 0.55)';
      ctx.fill();
    }
  }

  const map = new THREE.CanvasTexture(colC);
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(22, 14);
  map.anisotropy = 8;
  map.colorSpace = THREE.SRGBColorSpace;

  const roughnessMap = new THREE.CanvasTexture(roughC);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.repeat.set(16, 10);
  return { map, roughnessMap };
}

export function createQuantumVaultStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  scene.fog = new THREE.FogExp2(0x050d20, 0.022);

  // 1. Deep-space blue-gold sky dome
  const sky = createSkyBackdrop(0x030816, 0x091d42, 0x172b4e);
  stageGroup.add(sky.mesh);

  // 2. Crisp quantum starfield
  const starRng = mulberry32(31415);
  const starCount = 260;
  const starPos = new Float32Array(starCount * 3);
  for (let i = 0; i < starCount; i++) {
    starPos[i * 3 + 0] = (starRng() - 0.5) * 44;
    starPos[i * 3 + 1] = 2.5 + starRng() * 16.5;
    starPos[i * 3 + 2] = -28 - starRng() * 3;
  }
  const starGeo = new THREE.BufferGeometry();
  starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
  const starMat = new THREE.PointsMaterial({
    color: 0xbde6ff,
    size: 0.11,
    transparent: true,
    opacity: 0.80,
    depthWrite: false,
    fog: false,
  });
  stageGroup.add(new THREE.Points(starGeo, starMat));

  // 3. Distant Giant Blue-Gold Quantum Polyhedron Lattice (slow orbital rotation!)
  const vaultCoreGroup = new THREE.Group();
  vaultCoreGroup.position.set(0, 3.0, -14.5);
  const outerRing = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(3.2, 1)),
    new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.34 })
  );
  const innerGold = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.OctahedronGeometry(1.75, 0)),
    new THREE.LineBasicMaterial({ color: 0xffd166, transparent: true, opacity: 0.62 })
  );
  const coreGlow = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 214, 110, 0.55)'],
      [0.35, 'rgba(56, 189, 248, 0.24)'],
      [1.0, 'rgba(10, 30, 75, 0.0)'],
    ]),
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    fog: false,
  }));
  coreGlow.scale.set(6.5, 6.5, 1);
  vaultCoreGroup.add(outerRing, innerGold, coreGlow);
  stageGroup.add(vaultCoreGroup);

  // 4. Floating Volumetric Blue-Gold Light Pillars + Wireframe Monoliths along depth corridor
  const pillarMatShader = (hex) => new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uColor: { value: new THREE.Color(hex) },
      uTime: { value: 0.0 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uTime;
      varying vec2 vUv;
      void main() {
        float h = pow(sin(vUv.x * 3.14159265), 2.2);
        float v = smoothstep(0.0, 0.14, vUv.y) * smoothstep(1.0, 0.22, vUv.y);
        float scan = 0.80 + 0.20 * sin(vUv.y * 18.0 - uTime * 2.2);
        gl_FragColor = vec4(uColor, h * v * scan * 0.34);
      }
    `,
  });

  const pillarGroup = new THREE.Group();
  const pillars = [];
  const pillarCoords = [
    [-2.5, -3.2, 0x38bdf8], [2.5, -3.2, 0xffd166],
    [-3.8, -6.5, 0xffd166], [3.8, -6.5, 0x38bdf8],
    [-5.2, -10.5, 0x38bdf8], [5.2, -10.5, 0xffd166],
    [-1.7, -8.8, 0x34e8b8], [1.7, -8.8, 0x38bdf8],
  ];
  for (let i = 0; i < pillarCoords.length; i++) {
    const [px, pz, hex] = pillarCoords[i];
    const pMat = pillarMatShader(hex);
    const beam = new THREE.Mesh(new THREE.PlaneGeometry(0.55, 7.6), pMat);
    beam.position.set(px, 3.8, pz);
    pillarGroup.add(beam);

    // Floating wireframe diamond crystal hovering inside each light pillar
    const crystal = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.OctahedronGeometry(0.28, 0)),
      new THREE.LineBasicMaterial({ color: hex, transparent: true, opacity: 0.85 })
    );
    crystal.position.set(px, 1.85 + (i % 3) * 0.55, pz);
    pillarGroup.add(crystal);

    // Base reflection ring on mirror floor
    const baseRing = new THREE.Mesh(
      new THREE.RingGeometry(0.26, 0.36, 24),
      new THREE.MeshBasicMaterial({ color: hex, transparent: true, opacity: 0.45, side: THREE.DoubleSide })
    );
    baseRing.rotation.x = -Math.PI * 0.5;
    baseRing.position.set(px, 0.008, pz);
    pillarGroup.add(baseRing);

    pillars.push({ beam, crystal, pMat, baseY: crystal.position.y, ph: i * 1.1 });
  }
  stageGroup.add(pillarGroup);

  // 5. High-Reflectance Mirrored Obsidian Glass Floor
  const { map: floorMap, roughnessMap: floorRough } = makeQuantumFloorTextures();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    roughnessMap: floorRough,
    roughness: 0.22,
    metalness: 0.58,
    envMapIntensity: 0.95,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 32), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  stageGroup.add(floor);

  // Dual cyan-gold reflection halo under robot
  const robotFloorGlow = new THREE.Mesh(
    new THREE.PlaneGeometry(1.5, 2.6),
    new THREE.MeshBasicMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(56, 189, 248, 0.42)'],
        [0.42, 'rgba(255, 209, 102, 0.16)'],
        [1.0, 'rgba(8, 24, 60, 0.0)'],
      ]),
      transparent: true,
      opacity: 0.82,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  robotFloorGlow.rotation.x = -Math.PI * 0.5;
  robotFloorGlow.position.set(0, 0.006, 0.35);
  stageGroup.add(robotFloorGlow);

  // 6. Rising Quantum Photons
  const pRng = mulberry32(991);
  const pCount = 48;
  const pPos = new Float32Array(pCount * 3);
  const pBase = [];
  for (let i = 0; i < pCount; i++) {
    const bx = (pRng() - 0.5) * 10.0;
    const by = pRng() * 5.5;
    const bz = -1.2 - pRng() * 9.0;
    pBase.push({ bx, by, bz, sp: 0.35 + pRng() * 0.55 });
    pPos[i * 3] = bx; pPos[i * 3 + 1] = by; pPos[i * 3 + 2] = bz;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
  const photons = new THREE.Points(pGeo, new THREE.PointsMaterial({
    size: 0.13,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 226, 130, 1.0)'],
      [0.5, 'rgba(56, 189, 248, 0.55)'],
      [1.0, 'rgba(0,0,0,0)'],
    ], 64),
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  }));
  stageGroup.add(photons);

  // 7. Real 3D Cyan + Gold Accent PointLights on robot
  const lightCyan = new THREE.PointLight(0x38bdf8, 3.4, 9.5, 1.5);
  lightCyan.position.set(-2.3, 2.5, 1.2);
  const lightGold = new THREE.PointLight(0xffd166, 3.0, 9.5, 1.5);
  lightGold.position.set(2.4, 2.8, 0.8);
  scene.add(lightCyan, lightGold);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 214, 110, 0.36)', 'rgba(255, 196, 85, 0.16)', 'rgba(255, 214, 110, 0.24)'],
    ['rgba(56, 189, 248, 0.36)', 'rgba(30, 150, 235, 0.15)', 'rgba(56, 189, 248, 0.24)'],
    4096
  );

  function update({ t, cx = 0, rx = 0, mouth = 0, bokehStrength = 0.0 }) {
    vaultCoreGroup.rotation.y = t * 0.12 + cx * 0.06;
    vaultCoreGroup.rotation.x = Math.sin(t * 0.22) * 0.14;
    innerGold.rotation.y = -t * 0.28;
    innerGold.rotation.z = t * 0.18;

    pillarGroup.position.x = -((cx * 0.35) % 8.0);
    for (const p of pillars) {
      p.pMat.uniforms.uTime.value = t;
      p.crystal.rotation.y = t * 0.75 + p.ph;
      p.crystal.position.y = p.baseY + Math.sin(t * 1.5 + p.ph) * 0.16;
    }

    floorMap.offset.x = cx * (22 / 80);
    floorRough.offset.x = cx * (16 / 80);
    robotFloorGlow.position.x = rx - cx;
    robotFloorGlow.material.opacity = 0.65 + 0.24 * mouth;

    const arr = pGeo.attributes.position.array;
    for (let i = 0; i < pCount; i++) {
      const b = pBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * 0.8 + i) * 0.10;
      arr[i * 3 + 1] = ((b.by + t * b.sp) % 5.8);
    }
    pGeo.attributes.position.needsUpdate = true;
    starMat.opacity = 0.74 + 0.10 * Math.sin(t * 1.4);
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// ============================================================================
// THEME 2: `rainy_metropolis` — Rainy rooftop + neon skyscraper skyline + falling rain + wet floor
// ============================================================================
function makeBuildingWindowTexture(seed, accentHex) {
  const w = 256;
  const h = 512;
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d');
  const rng = mulberry32(seed);

  ctx.fillStyle = '#090e1d';
  ctx.fillRect(0, 0, w, h);

  const cols = 10;
  const rows = 28;
  const cw = w / cols;
  const rh = h / rows;
  for (let r = 1; r < rows - 1; r++) {
    const floorLit = rng() > 0.28;
    for (let col = 1; col < cols - 1; col++) {
      if (!floorLit && rng() > 0.18) continue;
      if (rng() > 0.52) {
        const warm = rng() > 0.35;
        ctx.fillStyle = warm
          ? `rgba(255, ${198 + Math.floor(rng() * 38)}, ${120 + Math.floor(rng() * 50)}, ${0.42 + rng() * 0.45})`
          : `rgba(120, ${200 + Math.floor(rng() * 45)}, 255, ${0.35 + rng() * 0.45})`;
        ctx.fillRect(col * cw + 3, r * rh + 4, cw - 6, rh - 7);
      }
    }
  }
  // Vertical neon accent stripe along one edge of skyscraper
  ctx.fillStyle = accentHex;
  ctx.fillRect(6, 18, 4, h - 36);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeWetRooftopTextures() {
  const size = 512;
  const colC = document.createElement('canvas');
  colC.width = size;
  colC.height = size;
  const ctx = colC.getContext('2d');
  const roughC = document.createElement('canvas');
  roughC.width = size;
  roughC.height = size;
  const rctx = roughC.getContext('2d');

  ctx.fillStyle = '#0c1018';
  ctx.fillRect(0, 0, size, size);
  rctx.fillStyle = '#323232';
  rctx.fillRect(0, 0, size, size);

  const rng = mulberry32(808);
  // Concrete rooftop tiles
  ctx.strokeStyle = 'rgba(130, 155, 195, 0.11)';
  ctx.lineWidth = 2;
  for (let p = 0; p <= size; p += 128) {
    ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, size); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(size, p); ctx.stroke();
  }
  // Glossy neon-reflecting rain puddles
  for (let i = 0; i < 42; i++) {
    const x = rng() * size;
    const y = rng() * size;
    const r = 20 + rng() * 56;
    const g = rctx.createRadialGradient(x, y, 2, x, y, r);
    g.addColorStop(0, 'rgba(12, 12, 12, 0.90)');
    g.addColorStop(1, 'rgba(80, 80, 80, 0.0)');
    rctx.fillStyle = g;
    rctx.beginPath();
    rctx.arc(x, y, r, 0, Math.PI * 2);
    rctx.fill();
  }

  const map = new THREE.CanvasTexture(colC);
  map.wrapS = THREE.RepeatWrapping; map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(22, 14);
  map.colorSpace = THREE.SRGBColorSpace;
  const roughnessMap = new THREE.CanvasTexture(roughC);
  roughnessMap.wrapS = THREE.RepeatWrapping; roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.repeat.set(16, 10);
  return { map, roughnessMap };
}

export function createRainyMetropolisStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  scene.fog = new THREE.FogExp2(0x0d1326, 0.026);

  // 1. Moody rainy neon metropolis sky
  const sky = createSkyBackdrop(0x060914, 0x151e3a, 0x332444);
  stageGroup.add(sky.mesh);

  // 2. Two-Layer 3D Neon Skyscraper Skylines (Far & Mid parallax!)
  const farCity = new THREE.Group();
  const midCity = new THREE.Group();
  const rng = mulberry32(2049);
  const neonColors = ['#38bdf8', '#ff5a6e', '#ffd166', '#a855f7'];
  const beacons = [];

  for (let layer = 0; layer < 2; layer++) {
    const targetGrp = layer === 0 ? farCity : midCity;
    const zBase = layer === 0 ? -19.5 : -11.8;
    const count = layer === 0 ? 18 : 14;
    for (let i = 0; i < count; i++) {
      const bw = (layer === 0 ? 1.5 : 1.2) + rng() * 1.4;
      const bh = (layer === 0 ? 3.2 : 2.2) + rng() * (layer === 0 ? 4.8 : 3.2);
      const bx = (i - count * 0.5) * (layer === 0 ? 2.5 : 2.2) + (rng() - 0.5) * 0.7;
      const accent = neonColors[i % neonColors.length];
      const tex = makeBuildingWindowTexture(100 + layer * 100 + i, accent);
      const bMat = new THREE.MeshStandardMaterial({
        map: tex,
        emissiveMap: tex,
        emissive: new THREE.Color(0xffffff),
        emissiveIntensity: layer === 0 ? 0.55 : 0.78,
        roughness: 0.7,
      });
      const bMesh = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, 1.4), bMat);
      bMesh.position.set(bx, bh * 0.5 - 0.1, zBase - rng() * 2.5);
      targetGrp.add(bMesh);

      if (bh > 4.2) {
        const bDot = new THREE.Sprite(new THREE.SpriteMaterial({
          map: makeRadialSpriteTexture([
            [0.0, 'rgba(255, 85, 105, 1.0)'],
            [0.45, 'rgba(255, 65, 90, 0.38)'],
            [1.0, 'rgba(255, 40, 70, 0.0)'],
          ], 64),
          transparent: true,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }));
        bDot.scale.set(0.32, 0.32, 1);
        bDot.position.set(bx, bh + 0.08, bMesh.position.z + 0.72);
        targetGrp.add(bDot);
        beacons.push({ sp: bDot, ph: i * 0.9 });
      }
    }
  }
  stageGroup.add(farCity, midCity);

  // Soft neon city haze mist along horizon
  const hazeMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      varying vec2 vUv;
      void main() {
        float h = exp(-pow((vUv.y - 0.25) / 0.25, 2.0));
        vec3 col = mix(vec3(0.18, 0.48, 0.82), vec3(0.76, 0.30, 0.48), vUv.x);
        gl_FragColor = vec4(col, h * 0.28);
      }
    `,
  });
  const haze = new THREE.Mesh(new THREE.PlaneGeometry(54, 5.5), hazeMat);
  haze.position.set(0, 1.4, -9.2);
  stageGroup.add(haze);

  // 3. Rooftop Parapet Rail + Wet Reflective Floor + Neon Puddle Glows
  const rail = new THREE.Mesh(
    new THREE.BoxGeometry(64, 0.14, 0.18),
    new THREE.MeshStandardMaterial({ color: 0x1e2638, roughness: 0.45, metalness: 0.65 })
  );
  rail.position.set(0, 0.42, -3.1);
  stageGroup.add(rail);

  const { map: floorMap, roughnessMap: floorRough } = makeWetRooftopTextures();
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(80, 28),
    new THREE.MeshStandardMaterial({
      map: floorMap,
      roughnessMap: floorRough,
      roughness: 0.28,
      metalness: 0.35,
      envMapIntensity: 0.85,
    })
  );
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  stageGroup.add(floor);

  // Warm amber + cyan neon reflections shimmering on wet rooftop floor
  const puddleA = new THREE.Mesh(
    new THREE.PlaneGeometry(2.8, 4.2),
    new THREE.MeshBasicMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(255, 165, 90, 0.30)'],
        [0.5, 'rgba(255, 95, 120, 0.12)'],
        [1.0, 'rgba(0,0,0,0)'],
      ]),
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    })
  );
  puddleA.rotation.x = -Math.PI * 0.5;
  puddleA.position.set(1.65, 0.006, -0.35);

  const puddleB = new THREE.Mesh(
    new THREE.PlaneGeometry(2.6, 4.2),
    new THREE.MeshBasicMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(56, 189, 248, 0.34)'],
        [0.5, 'rgba(90, 140, 255, 0.12)'],
        [1.0, 'rgba(0,0,0,0)'],
      ]),
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    })
  );
  puddleB.rotation.x = -Math.PI * 0.5;
  puddleB.position.set(-1.55, 0.006, 0.25);
  stageGroup.add(puddleA, puddleB);

  // 4. Live Slanted Falling Rain Streaks
  const rainCount = 140;
  const rainRng = mulberry32(555);
  const rainData = [];
  const rainPositions = new Float32Array(rainCount * 6);
  for (let i = 0; i < rainCount; i++) {
    rainData.push({
      x: (rainRng() - 0.5) * 12.0,
      y: rainRng() * 8.0,
      z: -4.5 + rainRng() * 6.5,
      len: 0.24 + rainRng() * 0.22,
      spd: 6.2 + rainRng() * 2.8,
    });
  }
  const rainGeo = new THREE.BufferGeometry();
  rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPositions, 3));
  const rainLines = new THREE.LineSegments(
    rainGeo,
    new THREE.LineBasicMaterial({ color: 0xaad8ff, transparent: true, opacity: 0.28, depthWrite: false })
  );
  stageGroup.add(rainLines);

  // Dual cyber-noir rooftop rim lights (cyan left, warm neon amber-coral right)
  const cityCyan = new THREE.PointLight(0x4fc3ff, 3.6, 10.0, 1.5);
  cityCyan.position.set(-2.5, 2.6, 1.4);
  const cityWarm = new THREE.PointLight(0xff8c6b, 3.2, 10.0, 1.5);
  cityWarm.position.set(2.5, 2.4, 1.0);
  scene.add(cityCyan, cityWarm);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 120, 145, 0.36)', 'rgba(255, 165, 100, 0.18)', 'rgba(255, 120, 145, 0.24)'],
    ['rgba(75, 200, 255, 0.36)', 'rgba(130, 110, 255, 0.16)', 'rgba(75, 200, 255, 0.24)'],
    8088
  );

  function update({ t, cx = 0, rx = 0, mouth = 0, bokehStrength = 0.0 }) {
    farCity.position.x = -((cx * 0.16) % 16.0);
    midCity.position.x = -((cx * 0.34) % 14.0);
    floorMap.offset.x = cx * (22 / 80);
    floorRough.offset.x = cx * (16 / 80);

    for (const b of beacons) {
      b.sp.material.opacity = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 2.6 + b.ph));
    }

    const pos = rainGeo.attributes.position.array;
    for (let i = 0; i < rainCount; i++) {
      const r = rainData[i];
      const y = ((r.y - t * r.spd) % 8.2 + 8.2) % 8.2;
      const x = r.x - (8.2 - y) * 0.06;
      pos[i * 6 + 0] = x;
      pos[i * 6 + 1] = y;
      pos[i * 6 + 2] = r.z;
      pos[i * 6 + 3] = x + 0.025;
      pos[i * 6 + 4] = y + r.len;
      pos[i * 6 + 5] = r.z;
    }
    rainGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// ============================================================================
// THEME 3: `warm_atelier` — Warm amber sunset colonnade & library + volumetric sunbeams + golden dust
// ============================================================================
function makeWarmWoodFloorTextures() {
  const size = 512;
  const colC = document.createElement('canvas');
  colC.width = size; colC.height = size;
  const ctx = colC.getContext('2d');

  ctx.fillStyle = '#241714';
  ctx.fillRect(0, 0, size, size);

  const rng = mulberry32(1984);
  const plankH = 64;
  for (let y = 0; y < size; y += plankH) {
    const shade = 26 + Math.floor(rng() * 14);
    ctx.fillStyle = `rgb(${shade + 14}, ${shade}, ${Math.max(12, shade - 6)})`;
    ctx.fillRect(0, y + 1, size, plankH - 2);
    // Subtle wood grain streaks
    ctx.strokeStyle = 'rgba(255, 200, 140, 0.06)';
    ctx.lineWidth = 1;
    for (let g = 0; g < 6; g++) {
      const gy = y + 8 + rng() * (plankH - 16);
      ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(size, gy); ctx.stroke();
    }
    // Plank vertical seam
    const sx = Math.floor(rng() * size);
    ctx.fillStyle = 'rgba(10, 6, 5, 0.45)';
    ctx.fillRect(sx, y, 2, plankH);
  }
  const map = new THREE.CanvasTexture(colC);
  map.wrapS = THREE.RepeatWrapping; map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(20, 12);
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

function makeBookshelfTexture(seed = 42) {
  const w = 256; const h = 384;
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d');
  const rng = mulberry32(seed);

  ctx.fillStyle = '#1b110f';
  ctx.fillRect(0, 0, w, h);

  const palette = ['#5c3224', '#7a452b', '#44322b', '#8d5b34', '#38292b', '#a8743c'];
  for (let shelf = 0; shelf < 6; shelf++) {
    const sy = 20 + shelf * 60;
    // Warm recessed shelf glow
    const g = ctx.createLinearGradient(0, sy, 0, sy + 52);
    g.addColorStop(0, 'rgba(255, 185, 105, 0.16)');
    g.addColorStop(1, 'rgba(0, 0, 0, 0.0)');
    ctx.fillStyle = g;
    ctx.fillRect(10, sy, w - 20, 50);

    let bx = 14;
    while (bx < w - 22) {
      const bw = 8 + Math.floor(rng() * 14);
      const bh = 30 + Math.floor(rng() * 18);
      ctx.fillStyle = palette[Math.floor(rng() * palette.length)];
      ctx.fillRect(bx, sy + 50 - bh, bw - 2, bh);
      bx += bw;
    }
    ctx.fillStyle = '#331e18';
    ctx.fillRect(6, sy + 50, w - 12, 6);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function createWarmAtelierStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  scene.fog = new THREE.FogExp2(0x231514, 0.022);

  // 1. Warm amber dusk / sunset study sky
  const sky = createSkyBackdrop(0x1b121c, 0x4b2928, 0x9b5d39);
  stageGroup.add(sky.mesh);

  // Soft golden low sunset orb in upper-right sky
  const sunGlow = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 240, 200, 0.92)'],
      [0.24, 'rgba(255, 200, 125, 0.45)'],
      [0.62, 'rgba(235, 130, 72, 0.14)'],
      [1.0, 'rgba(120, 50, 30, 0.0)'],
    ]),
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    fog: false,
  }));
  sunGlow.scale.set(6.2, 6.2, 1);
  sunGlow.position.set(3.2, 6.2, -26.0);
  stageGroup.add(sunGlow);

  // 2. Classical Warm Walnut Colonnade & Warm-Lit Bookshelf Niches
  const colonnade = new THREE.Group();
  const pillarMat = new THREE.MeshStandardMaterial({ color: 0x33201b, roughness: 0.72, metalness: 0.08 });
  const shelfTex = makeBookshelfTexture(73);
  const shelfMat = new THREE.MeshStandardMaterial({
    map: shelfTex,
    emissiveMap: shelfTex,
    emissive: new THREE.Color(0xffb468),
    emissiveIntensity: 0.42,
    roughness: 0.85,
  });

  for (let i = -3; i <= 3; i++) {
    // Offset columns by half a bay so the robot standing at x=0 is framed cleanly between two columns!
    const px = (i + 0.5) * 3.1;
    // Tall classical column
    const col = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 5.4, 12), pillarMat);
    col.position.set(px, 2.7, -5.2);
    colonnade.add(col);
    // Warm recessed bookshelf panel centered between columns
    if (i < 3) {
      const panel = new THREE.Mesh(new THREE.PlaneGeometry(2.65, 3.6), shelfMat);
      panel.position.set(px + 1.55, 1.85, -6.2);
      colonnade.add(panel);
    }
    // Warm amber wall sconce glow on every pillar
    const sconce = new THREE.Sprite(new THREE.SpriteMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(255, 232, 175, 0.92)'],
        [0.35, 'rgba(255, 178, 95, 0.36)'],
        [1.0, 'rgba(180, 90, 40, 0.0)'],
      ], 128),
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    }));
    sconce.scale.set(1.4, 1.4, 1);
    sconce.position.set(px, 2.35, -4.9);
    colonnade.add(sconce);
  }
  stageGroup.add(colonnade);

  // 3. Diagonal Volumetric Golden Sunbeams (God Rays across the atelier)
  const rayMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: { uTime: { value: 0.0 } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      varying vec2 vUv;
      void main() {
        float w = pow(sin(vUv.x * 3.14159265), 2.4);
        float l = smoothstep(0.0, 0.20, vUv.y) * smoothstep(1.0, 0.15, vUv.y);
        float breathe = 0.85 + 0.15 * sin(uTime * 1.1 + vUv.x * 4.0);
        gl_FragColor = vec4(1.0, 0.80, 0.48, w * l * breathe * 0.26);
      }
    `,
  });
  const raysGroup = new THREE.Group();
  for (const rx of [-2.2, 0.2, 2.6]) {
    const ray = new THREE.Mesh(new THREE.PlaneGeometry(1.75, 9.0), rayMat);
    ray.position.set(rx, 3.8, -3.5);
    ray.rotation.z = -0.36;
    raysGroup.add(ray);
  }
  stageGroup.add(raysGroup);

  // 4. Warm Walnut Atelier Floor + Golden Floor Glow
  const floorMap = makeWarmWoodFloorTextures();
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(80, 28),
    new THREE.MeshStandardMaterial({
      map: floorMap,
      roughness: 0.44,
      metalness: 0.12,
      envMapIntensity: 0.55,
    })
  );
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  stageGroup.add(floor);

  const warmFloorGlow = new THREE.Mesh(
    new THREE.PlaneGeometry(2.4, 3.0),
    new THREE.MeshBasicMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(255, 200, 122, 0.30)'],
        [0.5, 'rgba(220, 138, 70, 0.10)'],
        [1.0, 'rgba(0,0,0,0)'],
      ]),
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    })
  );
  warmFloorGlow.rotation.x = -Math.PI * 0.5;
  warmFloorGlow.position.set(0, 0.006, 0.2);
  stageGroup.add(warmFloorGlow);

  // 5. Floating Golden Dust Motes inside sunbeams
  const dRng = mulberry32(3030);
  const dCount = 64;
  const dPos = new Float32Array(dCount * 3);
  const dBase = [];
  for (let i = 0; i < dCount; i++) {
    const bx = (dRng() - 0.5) * 9.0;
    const by = 0.4 + dRng() * 4.5;
    const bz = -3.8 + dRng() * 5.2;
    dBase.push({ bx, by, bz, sp: 0.35 + dRng() * 0.55, ph: dRng() * Math.PI * 2 });
    dPos[i * 3] = bx; dPos[i * 3 + 1] = by; dPos[i * 3 + 2] = bz;
  }
  const dGeo = new THREE.BufferGeometry();
  dGeo.setAttribute('position', new THREE.BufferAttribute(dPos, 3));
  const dust = new THREE.Points(dGeo, new THREE.PointsMaterial({
    size: 0.10,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 240, 195, 1.0)'],
      [0.45, 'rgba(255, 196, 110, 0.55)'],
      [1.0, 'rgba(255, 160, 80, 0.0)'],
    ], 64),
    transparent: true,
    opacity: 0.85,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  }));
  stageGroup.add(dust);

  // Warm amber key & sunset rim PointLights on robot
  const amberKey = new THREE.PointLight(0xffcb84, 3.8, 10.0, 1.45);
  amberKey.position.set(2.4, 3.0, 1.6);
  const softFill = new THREE.PointLight(0xffe4be, 2.2, 9.0, 1.5);
  softFill.position.set(-2.2, 2.2, 1.8);
  scene.add(amberKey, softFill);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 214, 130, 0.40)', 'rgba(245, 165, 85, 0.20)', 'rgba(255, 214, 130, 0.28)'],
    ['rgba(255, 238, 195, 0.34)', 'rgba(235, 145, 95, 0.16)', 'rgba(255, 224, 165, 0.24)'],
    7077
  );

  function update({ t, cx = 0, rx = 0, mouth = 0, bokehStrength = 0.0 }) {
    colonnade.position.x = -((cx * 0.32) % 3.1);
    raysGroup.position.x = -((cx * 0.18) % 2.4);
    rayMat.uniforms.uTime.value = t;
    floorMap.offset.x = cx * (20 / 80);
    warmFloorGlow.position.x = rx - cx;
    warmFloorGlow.material.opacity = 0.65 + 0.18 * mouth;

    const arr = dGeo.attributes.position.array;
    for (let i = 0; i < dCount; i++) {
      const b = dBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp + b.ph) * 0.18;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.7 + b.ph) * 0.14;
    }
    dGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// =============================================================================
// THEME 5: EDITORIAL STUDIO (极简黑白红演播厅 / Apple Keynote + Vox 杂志风)
// =============================================================================
function makeEditorialStudioFloorTexture() {
  const s = 512;
  const c = document.createElement('canvas');
  c.width = s; c.height = s;
  const ctx = c.getContext('2d');
  const rng = mulberry32(4101);

  ctx.fillStyle = '#14151a';
  ctx.fillRect(0, 0, s, s);

  // Subtle architectural poured concrete micro-grain
  for (let i = 0; i < 4200; i++) {
    const x = rng() * s;
    const y = rng() * s;
    const v = 22 + Math.floor(rng() * 18);
    ctx.fillStyle = `rgba(${v}, ${v + 1}, ${v + 4}, 0.24)`;
    ctx.fillRect(x, y, 2, 2);
  }

  // Hairline architectural tile grid
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.055)';
  ctx.lineWidth = 1;
  for (let x = 0; x <= s; x += 64) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, s); ctx.stroke();
  }
  for (let y = 0; y <= s; y += 64) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(s, y); ctx.stroke();
  }
  // Signature restrained editorial crimson micro-rule
  ctx.strokeStyle = 'rgba(225, 29, 72, 0.26)';
  ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(0, s * 0.5); ctx.lineTo(s, s * 0.5); ctx.stroke();

  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(18, 7);
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

export function createEditorialStudioStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  scene.fog = new THREE.FogExp2(0x14161c, 0.020);

  // 1. Matte graphite-charcoal cyclorama backdrop (clean gallery contrast for typography)
  const sky = createSkyBackdrop(0x0d0e12, 0x1a1c22, 0x2b2e36);
  stageGroup.add(sky.mesh);

  // 2. Overhead Suspended Softbox Light Array + Subtle Downward Volumetric Cones
  const rigGroup = new THREE.Group();
  const housingMat = new THREE.MeshStandardMaterial({ color: 0x18191e, roughness: 0.45, metalness: 0.6 });
  const diffuserMat = new THREE.MeshBasicMaterial({ color: 0xfaf7f2 });
  const coneMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: { uTime: { value: 0.0 } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      varying vec2 vUv;
      void main() {
        float w = pow(sin(vUv.x * 3.14159265), 1.9);
        float v = smoothstep(0.0, 0.35, vUv.y) * smoothstep(1.0, 0.12, vUv.y);
        float breathe = 0.90 + 0.10 * sin(uTime * 0.8 + vUv.x * 3.0);
        gl_FragColor = vec4(0.98, 0.96, 0.92, w * v * breathe * 0.13);
      }
    `,
  });

  for (const bx of [-2.8, 0.0, 2.8]) {
    const housing = new THREE.Mesh(new THREE.BoxGeometry(1.85, 0.12, 0.72), housingMat);
    housing.position.set(bx, 5.8, -3.2);
    rigGroup.add(housing);

    const diffuser = new THREE.Mesh(new THREE.PlaneGeometry(1.72, 0.58), diffuserMat);
    diffuser.rotation.x = Math.PI * 0.5;
    diffuser.position.set(bx, 5.73, -3.2);
    rigGroup.add(diffuser);

    const glow = new THREE.Sprite(new THREE.SpriteMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(255, 250, 242, 0.60)'],
        [0.45, 'rgba(225, 230, 240, 0.18)'],
        [1.0, 'rgba(0, 0, 0, 0.0)'],
      ], 128),
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    glow.scale.set(2.9, 1.4, 1);
    glow.position.set(bx, 5.55, -3.2);
    rigGroup.add(glow);

    const cone = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 6.2), coneMat);
    cone.position.set(bx, 2.8, -3.4);
    rigGroup.add(cone);
  }

  // Architectural matte acoustic slats flanking left/right only (center stays gallery-pure)
  const slatMat = new THREE.MeshStandardMaterial({ color: 0x1e2028, roughness: 0.72, metalness: 0.18 });
  const crimsonMat = new THREE.MeshBasicMaterial({ color: 0xe11d48 });
  for (const side of [-1, 1]) {
    for (let k = 0; k < 5; k++) {
      const slat = new THREE.Mesh(new THREE.BoxGeometry(0.18, 5.6, 0.14), slatMat);
      slat.position.set(side * (2.95 + k * 0.52), 2.8, -6.4);
      rigGroup.add(slat);
    }
    // Signature editorial crimson vertical architectural hairline
    const vStrip = new THREE.Mesh(new THREE.BoxGeometry(0.032, 4.8, 0.05), crimsonMat);
    vStrip.position.set(side * 2.62, 2.4, -6.2);
    rigGroup.add(vStrip);
  }
  // Signature crisp crimson horizon plinth strip
  const horizonBar = new THREE.Mesh(new THREE.BoxGeometry(22, 0.036, 0.08), crimsonMat);
  horizonBar.position.set(0, 0.06, -6.1);
  rigGroup.add(horizonBar);
  const crimsonHalo = new THREE.Mesh(
    new THREE.PlaneGeometry(22, 0.65),
    new THREE.MeshBasicMaterial({
      color: 0xe11d48,
      transparent: true,
      opacity: 0.14,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  crimsonHalo.position.set(0, 0.24, -6.05);
  rigGroup.add(crimsonHalo);
  stageGroup.add(rigGroup);

  // 3. Minimalist Matte-Gloss Studio Floor + Circular Softbox Pool
  const floorMap = makeEditorialStudioFloorTexture();
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(80, 28),
    new THREE.MeshStandardMaterial({
      map: floorMap,
      roughness: 0.44,
      metalness: 0.18,
      envMapIntensity: 0.72,
    })
  );
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  stageGroup.add(floor);

  const keyPool = new THREE.Mesh(
    new THREE.PlaneGeometry(2.8, 3.2),
    new THREE.MeshBasicMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(255, 250, 245, 0.24)'],
        [0.52, 'rgba(225, 29, 72, 0.07)'],
        [1.0, 'rgba(0,0,0,0)'],
      ]),
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    })
  );
  keyPool.rotation.x = -Math.PI * 0.5;
  keyPool.position.set(0, 0.006, 0.2);
  stageGroup.add(keyPool);

  // 4. Subtle monochrome studio air dust (restrained editorial grain feel)
  const rng = mulberry32(4109);
  const pCount = 42;
  const pPos = new Float32Array(pCount * 3);
  const pBase = [];
  for (let i = 0; i < pCount; i++) {
    const bx = (rng() - 0.5) * 8.5;
    const by = 0.5 + rng() * 4.6;
    const bz = -4.2 + rng() * 5.4;
    pBase.push({ bx, by, bz, sp: 0.25 + rng() * 0.35, ph: rng() * Math.PI * 2 });
    pPos[i * 3] = bx; pPos[i * 3 + 1] = by; pPos[i * 3 + 2] = bz;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
  const specks = new THREE.Points(pGeo, new THREE.PointsMaterial({
    size: 0.065,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 255, 255, 0.9)'],
      [0.5, 'rgba(220, 224, 232, 0.35)'],
      [1.0, 'rgba(255, 255, 255, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  stageGroup.add(specks);

  // Crisp 3-point Keynote studio lighting (positioned to avoid harsh floor specular hotspots)
  const studioKey = new THREE.PointLight(0xfff6eb, 3.8, 12.0, 1.45);
  studioKey.position.set(2.4, 3.8, 2.2);
  const coolFill = new THREE.PointLight(0xdce8ff, 2.0, 11.0, 1.5);
  coolFill.position.set(-2.6, 3.2, 2.0);
  const crimsonRim = new THREE.PointLight(0xf43f5e, 1.35, 11.0, 1.55);
  crimsonRim.position.set(0.0, 3.2, -4.4);
  scene.add(studioKey, coolFill, crimsonRim);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 250, 245, 0.34)', 'rgba(200, 205, 215, 0.16)', 'rgba(255, 255, 255, 0.24)'],
    ['rgba(244, 63, 94, 0.36)', 'rgba(225, 29, 72, 0.16)', 'rgba(251, 113, 133, 0.22)'],
    8101
  );

  function update({ t, cx = 0, rx = 0, mouth = 0, bokehStrength = 0.0 }) {
    rigGroup.position.x = -((cx * 0.22) % 2.8);
    coneMat.uniforms.uTime.value = t;
    floorMap.offset.x = cx * (18 / 80);
    keyPool.position.x = rx - cx;
    keyPool.material.opacity = 0.72 + 0.18 * mouth;
    crimsonHalo.material.opacity = 0.12 + 0.04 * Math.sin(t * 1.4);

    const arr = pGeo.attributes.position.array;
    for (let i = 0; i < pCount; i++) {
      const b = pBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp + b.ph) * 0.14;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.7 + b.ph) * 0.10;
    }
    pGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// =============================================================================
// THEME 6: MACRO WARROOM (地缘宏观沙盘 / 华尔街数据中枢)
// =============================================================================
function makeWarroomFloorTexture() {
  const s = 512;
  const c = document.createElement('canvas');
  c.width = s; c.height = s;
  const ctx = c.getContext('2d');

  ctx.fillStyle = '#040d0a';
  ctx.fillRect(0, 0, s, s);

  // Subtle emerald tactical coordinate grid
  ctx.strokeStyle = 'rgba(16, 185, 129, 0.16)';
  ctx.lineWidth = 1;
  for (let i = 0; i <= s; i += 64) {
    ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, s); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(s, i); ctx.stroke();
  }
  // Amber major grid crosshairs
  ctx.strokeStyle = 'rgba(245, 158, 11, 0.34)';
  ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(s, 0); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, s); ctx.stroke();
  ctx.fillStyle = 'rgba(251, 191, 36, 0.65)';
  ctx.fillRect(0, 0, 5, 5);

  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(22, 8);
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

function makeWarroomTelemetryArcTexture() {
  const w = 256; const h = 512;
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d');
  const rng = mulberry32(5202);

  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = 'rgba(6, 28, 22, 0.36)';
  ctx.fillRect(0, 0, w, h);

  // Horizontal emerald scanlines + amber telemetry ticks
  for (let y = 12; y < h; y += 16) {
    ctx.fillStyle = 'rgba(16, 185, 129, 0.14)';
    ctx.fillRect(10, y, w - 20, 1.5);
    if (rng() > 0.45) {
      const bw = 24 + rng() * (w * 0.55);
      ctx.fillStyle = rng() > 0.72 ? 'rgba(245, 158, 11, 0.52)' : 'rgba(52, 211, 153, 0.34)';
      ctx.fillRect(16, y - 5, bw, 4);
    }
  }
  ctx.strokeStyle = 'rgba(245, 158, 11, 0.42)';
  ctx.lineWidth = 2;
  ctx.strokeRect(4, 4, w - 8, h - 8);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function createMacroWarroomStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  scene.fog = new THREE.FogExp2(0x05110d, 0.022);

  // 1. Deep obsidian-emerald strategic command sky
  const sky = createSkyBackdrop(0x030a08, 0x091d17, 0x123026);
  stageGroup.add(sky.mesh);

  // 2. Suspended Geopolitical Wireframe Globe + Dual Amber Orbital Rings
  const globeGroup = new THREE.Group();
  globeGroup.position.set(0, 3.15, -7.8);

  const globeGeo = new THREE.SphereGeometry(2.55, 24, 16);
  const globeWire = new THREE.LineSegments(
    new THREE.WireframeGeometry(globeGeo),
    new THREE.LineBasicMaterial({ color: 0x10b981, transparent: true, opacity: 0.24 })
  );
  globeGroup.add(globeWire);

  // Subtle dark emerald inner core so globe reads with 3D depth
  const globeCore = new THREE.Mesh(
    new THREE.SphereGeometry(2.48, 24, 16),
    new THREE.MeshBasicMaterial({ color: 0x051812, transparent: true, opacity: 0.42 })
  );
  globeGroup.add(globeCore);

  // Amber-gold equatorial & polar strategic orbits
  const ringMatA = new THREE.MeshBasicMaterial({
    color: 0xf59e0b, transparent: true, opacity: 0.55, side: THREE.DoubleSide,
  });
  const eqRing = new THREE.Mesh(new THREE.RingGeometry(2.85, 2.91, 72), ringMatA);
  eqRing.rotation.x = Math.PI * 0.44;
  eqRing.rotation.y = 0.22;
  globeGroup.add(eqRing);

  const ringMatB = new THREE.MeshBasicMaterial({
    color: 0x34d399, transparent: true, opacity: 0.36, side: THREE.DoubleSide,
  });
  const orbitRingB = new THREE.Mesh(new THREE.RingGeometry(3.22, 3.26, 72), ringMatB);
  orbitRingB.rotation.x = Math.PI * 0.56;
  orbitRingB.rotation.z = -0.35;
  globeGroup.add(orbitRingB);

  // Strategic glowing hub beacons on the globe surface
  const bRng = mulberry32(5252);
  const beaconMat = new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 240, 175, 1.0)'],
      [0.45, 'rgba(245, 158, 11, 0.65)'],
      [1.0, 'rgba(245, 158, 11, 0.0)'],
    ], 64),
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  for (let i = 0; i < 16; i++) {
    const phi = Math.acos(2 * bRng() - 1);
    const theta = bRng() * Math.PI * 2;
    const sp = new THREE.Sprite(beaconMat);
    sp.scale.set(0.24, 0.24, 1);
    sp.position.set(
      2.57 * Math.sin(phi) * Math.cos(theta),
      2.57 * Math.cos(phi),
      2.57 * Math.sin(phi) * Math.sin(theta)
    );
    globeGroup.add(sp);
  }
  stageGroup.add(globeGroup);

  // 3. Curved Flanking Tactical Telemetry Arc Screens
  const arcTex = makeWarroomTelemetryArcTexture();
  const arcMat = new THREE.MeshBasicMaterial({
    map: arcTex,
    transparent: true,
    opacity: 0.62,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const arcsGroup = new THREE.Group();
  for (const side of [-1, 1]) {
    const panel = new THREE.Mesh(new THREE.PlaneGeometry(2.1, 4.2), arcMat);
    panel.position.set(side * 3.45, 2.45, -5.4);
    panel.rotation.y = -side * 0.42;
    arcsGroup.add(panel);
  }
  stageGroup.add(arcsGroup);

  // 4. Strategic Sandtable Floor + Live Rotating Amber/Emerald Radar Sweep
  const floorMap = makeWarroomFloorTexture();
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(80, 28),
    new THREE.MeshStandardMaterial({
      map: floorMap,
      roughness: 0.42,
      metalness: 0.28,
      envMapIntensity: 0.75,
    })
  );
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  stageGroup.add(floor);

  const radarMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: { uTime: { value: 0.0 } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      varying vec2 vUv;
      void main() {
        vec2 p = (vUv - 0.5) * 2.0;
        float r = length(p);
        if (r > 1.0) discard;
        float rings = smoothstep(0.025, 0.0, abs(fract(r * 3.0) - 0.5)) * 0.28;
        float ang = atan(p.y, p.x);
        float sweep = mod(ang - uTime * 0.65, 6.2831853);
        float beam = exp(-sweep * 4.2) * (1.0 - r * 0.35) * 0.34;
        vec3 col = mix(vec3(0.06, 0.72, 0.50), vec3(0.96, 0.65, 0.12), smoothstep(0.4, 0.95, r));
        float edgeFade = smoothstep(1.0, 0.72, r);
        gl_FragColor = vec4(col, (rings + beam) * edgeFade);
      }
    `,
  });
  const radarDisc = new THREE.Mesh(new THREE.PlaneGeometry(6.8, 6.8), radarMat);
  radarDisc.rotation.x = -Math.PI * 0.5;
  radarDisc.position.set(0, 0.008, -0.4);
  stageGroup.add(radarDisc);

  // 5. Floating Amber & Emerald Telemetry Motes
  const mRng = mulberry32(5299);
  const mCount = 54;
  const mPos = new Float32Array(mCount * 3);
  const mBase = [];
  for (let i = 0; i < mCount; i++) {
    const bx = (mRng() - 0.5) * 9.2;
    const by = 0.4 + mRng() * 4.8;
    const bz = -4.5 + mRng() * 5.6;
    mBase.push({ bx, by, bz, sp: 0.3 + mRng() * 0.45, ph: mRng() * Math.PI * 2 });
    mPos[i * 3] = bx; mPos[i * 3 + 1] = by; mPos[i * 3 + 2] = bz;
  }
  const mGeo = new THREE.BufferGeometry();
  mGeo.setAttribute('position', new THREE.BufferAttribute(mPos, 3));
  const motes = new THREE.Points(mGeo, new THREE.PointsMaterial({
    size: 0.09,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 224, 130, 1.0)'],
      [0.5, 'rgba(16, 185, 129, 0.55)'],
      [1.0, 'rgba(0, 0, 0, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.82, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  stageGroup.add(motes);

  // Strategic Amber Key + Emerald Tactical Rim Lights
  const amberKey = new THREE.PointLight(0xffcb6b, 3.6, 11.5, 1.45);
  amberKey.position.set(2.6, 3.6, 2.0);
  const emeraldRim = new THREE.PointLight(0x34d399, 2.4, 12.0, 1.5);
  emeraldRim.position.set(-3.4, 3.4, -3.8);
  scene.add(amberKey, emeraldRim);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(245, 158, 11, 0.42)', 'rgba(217, 119, 6, 0.18)', 'rgba(251, 191, 36, 0.28)'],
    ['rgba(52, 211, 153, 0.38)', 'rgba(16, 185, 129, 0.18)', 'rgba(110, 231, 183, 0.24)'],
    8202
  );

  function update({ t, cx = 0, rx = 0, mouth = 0, bokehStrength = 0.0 }) {
    globeGroup.rotation.y = t * 0.16;
    globeGroup.rotation.x = 0.18 + Math.sin(t * 0.32) * 0.05;
    eqRing.rotation.z = t * 0.22;
    orbitRingB.rotation.z = -0.35 - t * 0.15;
    arcsGroup.position.x = -((cx * 0.18) % 2.4);
    floorMap.offset.x = cx * (22 / 80);
    radarMat.uniforms.uTime.value = t;
    radarDisc.position.x = (rx - cx) * 0.5;
    amberKey.intensity = 3.5 + 0.4 * mouth;

    const arr = mGeo.attributes.position.array;
    for (let i = 0; i < mCount; i++) {
      const b = mBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp + b.ph) * 0.18;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.8 + b.ph) * 0.14;
    }
    mGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// =============================================================================
// THEME 7: ZEN INK PAVILION (东方水墨禅境 / 新中式留白)
// =============================================================================
function makeInkMountainTexture(seed, topHex, botRgba, withPavilion = false) {
  const w = 1024; const h = 384;
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d');
  const rng = mulberry32(seed);

  ctx.clearRect(0, 0, w, h);
  const pts = [];
  const p1 = rng() * Math.PI * 2;
  const p2 = rng() * Math.PI * 2;
  const p3 = rng() * Math.PI * 2;
  for (let x = 0; x <= w; x += 8) {
    const nx = x / w;
    // Keep center valley slightly lower for refined classical negative space (留白)
    const valley = 1.0 - 0.34 * Math.exp(-Math.pow((nx - 0.5) / 0.22, 2));
    const ridge =
      0.34 * Math.sin(nx * Math.PI * 3.1 + p1) +
      0.20 * Math.sin(nx * Math.PI * 7.3 + p2) +
      0.10 * Math.cos(nx * Math.PI * 13.0 + p3);
    const y = h * (0.46 - ridge * 0.34 * valley);
    pts.push([x, Math.max(36, Math.min(h - 30, y))]);
  }

  const grad = ctx.createLinearGradient(0, 40, 0, h);
  grad.addColorStop(0.0, topHex);
  grad.addColorStop(0.68, botRgba);
  grad.addColorStop(1.0, 'rgba(38, 48, 54, 0.0)');

  ctx.beginPath();
  ctx.moveTo(0, h);
  for (const [x, y] of pts) ctx.lineTo(x, y);
  ctx.lineTo(w, h);
  ctx.closePath();
  ctx.fillStyle = grad;
  ctx.fill();

  // Delicate ink-wash ridge highlight stroke
  ctx.beginPath();
  for (let i = 0; i < pts.length; i++) {
    const [x, y] = pts[i];
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.strokeStyle = 'rgba(220, 232, 228, 0.16)';
  ctx.lineWidth = 2;
  ctx.stroke();

  // Optional distant classical Chinese pavilion silhouette placed cleanly inside 9:16 portrait frustum
  if (withPavilion) {
    const idx = Math.floor(pts.length * 0.59);
    const [px, py] = pts[idx];
    ctx.fillStyle = topHex;
    // Upturned double-eave roof silhouette
    ctx.beginPath();
    ctx.moveTo(px - 34, py - 10);
    ctx.quadraticCurveTo(px, py - 28, px + 34, py - 10);
    ctx.lineTo(px + 24, py - 5);
    ctx.lineTo(px - 24, py - 5);
    ctx.closePath();
    ctx.fill();
    // Upper tier roof
    ctx.beginPath();
    ctx.moveTo(px - 22, py - 21);
    ctx.quadraticCurveTo(px, py - 38, px + 22, py - 21);
    ctx.closePath();
    ctx.fill();
    // Slender pillars
    ctx.fillRect(px - 14, py - 6, 3, 14);
    ctx.fillRect(px + 11, py - 6, 3, 14);
    // Warm tiny lantern dot inside pavilion
    ctx.fillStyle = 'rgba(255, 226, 158, 0.92)';
    ctx.beginPath();
    ctx.arc(px, py - 1, 3.0, 0, Math.PI * 2);
    ctx.fill();
  }

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeZenLakeFloorTexture() {
  const s = 512;
  const c = document.createElement('canvas');
  c.width = s; c.height = s;
  const ctx = c.getContext('2d');
  const rng = mulberry32(6303);

  ctx.fillStyle = '#0d1519';
  ctx.fillRect(0, 0, s, s);

  // Subtle horizontal ink-water silk shimmer lines
  for (let i = 0; i < 160; i++) {
    const x = rng() * s;
    const y = rng() * s;
    const len = 32 + rng() * 110;
    ctx.fillStyle = `rgba(182, 206, 202, ${0.02 + rng() * 0.045})`;
    ctx.fillRect(x, y, len, 1.5);
  }
  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(16, 6);
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

export function createZenInkPavilionStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  scene.fog = new THREE.FogExp2(0x1f282d, 0.019);

  // 1. Xuan-paper twilight ink-wash sky gradient (luminous mist horizon, deep calm sky above)
  const sky = createSkyBackdrop(0x131b20, 0x2a383e, 0x5c6f72);
  stageGroup.add(sky.mesh);

  // Pale ivory-jade ink moon halo in upper right
  const moonHalo = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(248, 244, 232, 0.94)'],
      [0.20, 'rgba(232, 236, 224, 0.52)'],
      [0.52, 'rgba(168, 198, 190, 0.16)'],
      [1.0, 'rgba(80, 100, 105, 0.0)'],
    ]),
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false,
  }));
  moonHalo.scale.set(4.8, 4.8, 1);
  moonHalo.position.set(2.9, 5.9, -25.0);
  stageGroup.add(moonHalo);

  // 2. Three Parallax Layers of Sumi-e Ink Mountains + Distant Pavilion Silhouette
  const mountainLayers = [];
  const layerSpecs = [
    { z: -20.5, y: 3.1, w: 34, h: 9.2, seed: 611, top: 'rgba(38, 49, 55, 0.72)', bot: 'rgba(56, 70, 76, 0.32)', pav: false, par: 0.06 },
    { z: -13.5, y: 2.3, w: 26, h: 7.4, seed: 622, top: 'rgba(24, 34, 40, 0.88)', bot: 'rgba(38, 50, 56, 0.42)', pav: true, par: 0.12 },
    { z: -8.2, y: 1.55, w: 20, h: 5.4, seed: 633, top: 'rgba(15, 23, 28, 0.95)', bot: 'rgba(24, 34, 40, 0.46)', pav: false, par: 0.20 },
  ];
  for (const sp of layerSpecs) {
    const tex = makeInkMountainTexture(sp.seed, sp.top, sp.bot, sp.pav);
    const mesh = new THREE.Mesh(
      new THREE.PlaneGeometry(sp.w, sp.h),
      new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false })
    );
    mesh.position.set(0, sp.y, sp.z);
    stageGroup.add(mesh);
    mountainLayers.push({ mesh, par: sp.par });
  }

  // 3. Drifting Xuan-Paper Valley Mist Ribbons
  const mistTex = makeRadialSpriteTexture([
    [0.0, 'rgba(225, 234, 230, 0.24)'],
    [0.5, 'rgba(176, 198, 195, 0.10)'],
    [1.0, 'rgba(100, 120, 125, 0.0)'],
  ], 128);
  const mistSprites = [];
  for (let i = 0; i < 6; i++) {
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({
      map: mistTex, transparent: true, depthWrite: false, opacity: 0.55,
    }));
    sp.scale.set(9.5 + (i % 3) * 3.0, 2.2, 1);
    const bx = (i - 2.5) * 4.2;
    const by = 0.95 + (i % 2) * 0.75;
    const bz = -7.0 - (i % 3) * 4.2;
    sp.position.set(bx, by, bz);
    stageGroup.add(sp);
    mistSprites.push({ sp, bx, spd: 0.14 + (i % 3) * 0.05 });
  }

  // 4. Mirror Lake Floor + Animated Concentric Water Ripples (湖面镜水涟漪)
  const floorMap = makeZenLakeFloorTexture();
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(80, 28),
    new THREE.MeshStandardMaterial({
      map: floorMap,
      roughness: 0.36,
      metalness: 0.34,
      envMapIntensity: 0.80,
    })
  );
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  stageGroup.add(floor);

  const rippleMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: { uTime: { value: 0.0 } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      varying vec2 vUv;
      void main() {
        vec2 p = (vUv - 0.5) * 2.0;
        float r = length(p);
        if (r > 1.0) discard;
        float wave = sin(r * 22.0 - uTime * 2.4);
        float ring = smoothstep(0.84, 1.0, wave) * (1.0 - r);
        float softPool = exp(-r * r * 3.2) * 0.16;
        vec3 col = vec3(0.78, 0.89, 0.86);
        gl_FragColor = vec4(col, (ring * 0.24 + softPool) * smoothstep(1.0, 0.55, r));
      }
    `,
  });
  const rippleDisc = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 5.6), rippleMat);
  rippleDisc.rotation.x = -Math.PI * 0.5;
  rippleDisc.position.set(0, 0.008, 0.15);
  stageGroup.add(rippleDisc);

  // 5. Gentle Floating Pale-Jade Ink Fireflies
  const jRng = mulberry32(6363);
  const jCount = 46;
  const jPos = new Float32Array(jCount * 3);
  const jBase = [];
  for (let i = 0; i < jCount; i++) {
    const bx = (jRng() - 0.5) * 9.0;
    const by = 0.45 + jRng() * 4.5;
    const bz = -4.2 + jRng() * 5.2;
    jBase.push({ bx, by, bz, sp: 0.26 + jRng() * 0.36, ph: jRng() * Math.PI * 2 });
    jPos[i * 3] = bx; jPos[i * 3 + 1] = by; jPos[i * 3 + 2] = bz;
  }
  const jGeo = new THREE.BufferGeometry();
  jGeo.setAttribute('position', new THREE.BufferAttribute(jPos, 3));
  const motes = new THREE.Points(jGeo, new THREE.PointsMaterial({
    size: 0.085,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(248, 245, 232, 0.95)'],
      [0.5, 'rgba(167, 215, 197, 0.45)'],
      [1.0, 'rgba(120, 160, 150, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.78, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  stageGroup.add(motes);

  // Serene Moonlit Ivory Key + Celadon Jade Rim Lights
  const ivoryKey = new THREE.PointLight(0xfff4e0, 3.6, 11.5, 1.45);
  ivoryKey.position.set(2.6, 3.6, 2.0);
  const jadeRim = new THREE.PointLight(0xa7d7c5, 2.2, 12.0, 1.5);
  jadeRim.position.set(-3.4, 3.4, -3.8);
  scene.add(ivoryKey, jadeRim);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(248, 244, 230, 0.36)', 'rgba(204, 218, 212, 0.16)', 'rgba(242, 238, 224, 0.24)'],
    ['rgba(167, 215, 197, 0.34)', 'rgba(116, 172, 158, 0.16)', 'rgba(190, 228, 214, 0.22)'],
    8303
  );

  function update({ t, cx = 0, rx = 0, mouth = 0, bokehStrength = 0.0 }) {
    for (const ml of mountainLayers) {
      ml.mesh.position.x = -cx * ml.par;
    }
    for (const ms of mistSprites) {
      ms.sp.position.x = ms.bx + Math.sin(t * ms.spd) * 1.4 - cx * 0.12;
    }
    floorMap.offset.x = cx * (16 / 80);
    rippleMat.uniforms.uTime.value = t;
    rippleDisc.position.x = rx - cx;
    ivoryKey.intensity = 3.5 + 0.3 * mouth;

    const arr = jGeo.attributes.position.array;
    for (let i = 0; i < jCount; i++) {
      const b = jBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp + b.ph) * 0.20;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.65 + b.ph) * 0.14;
    }
    jGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// =============================================================================
// THEME 8: BIO HORIZON (洁净科研实验室 / 生命科学光感)
// =============================================================================
function makeBioLabFloorTexture() {
  const s = 512;
  const c = document.createElement('canvas');
  c.width = s; c.height = s;
  const ctx = c.getContext('2d');

  ctx.fillStyle = '#0c1e28';
  ctx.fillRect(0, 0, s, s);

  // Subtle translucent bio-hex micro-lattice on cleanroom floor
  ctx.strokeStyle = 'rgba(94, 234, 212, 0.15)';
  ctx.lineWidth = 1.1;
  const r = 32;
  const dx = r * 1.5;
  const dy = r * Math.sqrt(3);
  for (let row = -1; row <= Math.ceil(s / dy) + 1; row++) {
    for (let col = -1; col <= Math.ceil(s / dx) + 1; col++) {
      const cx = col * dx;
      const cy = row * dy + (col % 2 === 0 ? 0 : dy * 0.5);
      ctx.beginPath();
      for (let k = 0; k < 6; k++) {
        const a = (Math.PI / 3) * k;
        const px = cx + r * Math.cos(a);
        const py = cy + r * Math.sin(a);
        if (k === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.stroke();
    }
  }
  // Subtle organic laboratory bio-hex lattice without vertical seam line
  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(16, 6);
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

export function createBioHorizonStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  scene.fog = new THREE.FogExp2(0x102835, 0.018);

  // 1. Crisp Nordic ice-teal glass dome sky (luminous cleanroom tone with strong UI contrast)
  const sky = createSkyBackdrop(0x091a24, 0x133646, 0x245c6e);
  stageGroup.add(sky.mesh);

  // Overhead skylight dome zenith glow
  const domeGlow = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(235, 252, 255, 0.85)'],
      [0.32, 'rgba(94, 234, 212, 0.34)'],
      [0.70, 'rgba(34, 140, 165, 0.10)'],
      [1.0, 'rgba(0, 0, 0, 0.0)'],
    ]),
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false,
  }));
  domeGlow.scale.set(11.0, 5.2, 1);
  domeGlow.position.set(0, 6.8, -14.0);
  stageGroup.add(domeGlow);

  // 2. Cleanroom Translucent Glass Dome Ribs (framing depth cleanly on left/right/top)
  const archesGroup = new THREE.Group();
  const ribMat = new THREE.MeshStandardMaterial({
    color: 0xd9f2f7,
    emissive: 0x38bdf8,
    emissiveIntensity: 0.18,
    roughness: 0.25,
    metalness: 0.55,
  });
  const glassBandMat = new THREE.MeshBasicMaterial({
    color: 0x99f6e4,
    transparent: true,
    opacity: 0.09,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  for (const az of [-5.2, -9.0, -12.8]) {
    const arch = new THREE.Mesh(new THREE.TorusGeometry(4.6, 0.065, 10, 48, Math.PI), ribMat);
    arch.position.set(0, 0.2, az);
    archesGroup.add(arch);

    const glassArc = new THREE.Mesh(new THREE.RingGeometry(4.45, 4.72, 48, 1, 0, Math.PI), glassBandMat);
    glassArc.position.set(0, 0.2, az);
    archesGroup.add(glassArc);
  }
  stageGroup.add(archesGroup);

  // 3. Soft Overhead Ice-White & Bio-Mint Tyndall Light Shafts (柔和丁达尔顶光)
  const tyndallMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: { uTime: { value: 0.0 } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      varying vec2 vUv;
      void main() {
        float w = pow(sin(vUv.x * 3.14159265), 2.2);
        float l = smoothstep(0.0, 0.22, vUv.y) * smoothstep(1.0, 0.12, vUv.y);
        float pulse = 0.86 + 0.14 * sin(uTime * 0.9 + vUv.x * 3.5);
        vec3 col = mix(vec3(0.37, 0.92, 0.83), vec3(0.92, 0.98, 1.0), vUv.y);
        gl_FragColor = vec4(col, w * l * pulse * 0.20);
      }
    `,
  });
  const raysGroup = new THREE.Group();
  for (const rx of [-2.4, 0.0, 2.4]) {
    const shaft = new THREE.Mesh(new THREE.PlaneGeometry(1.9, 9.2), tyndallMat);
    shaft.position.set(rx, 4.1, -4.2);
    shaft.rotation.z = -0.18;
    raysGroup.add(shaft);
  }
  stageGroup.add(raysGroup);

  // 4. Twin Floating Double-Helix Micro-Particle Strands (漂浮螺旋微粒)
  const hCount = 96;
  const hPos = new Float32Array(hCount * 3);
  const hMeta = [];
  for (let i = 0; i < hCount; i++) {
    const side = i < hCount / 2 ? -1 : 1;
    const strand = i % 2;
    const idx = Math.floor((i % (hCount / 2)) / 2);
    const y = 0.45 + idx * 0.24;
    const phase = idx * 0.48 + strand * Math.PI;
    hMeta.push({ side, y, phase, radius: 0.42, baseX: side * 2.05, baseZ: -6.2 });
    hPos[i * 3] = side * 2.05; hPos[i * 3 + 1] = y; hPos[i * 3 + 2] = -6.2;
  }
  const hGeo = new THREE.BufferGeometry();
  hGeo.setAttribute('position', new THREE.BufferAttribute(hPos, 3));
  const helixPts = new THREE.Points(hGeo, new THREE.PointsMaterial({
    size: 0.12,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(240, 255, 255, 1.0)'],
      [0.45, 'rgba(94, 234, 212, 0.68)'],
      [1.0, 'rgba(56, 189, 248, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.88, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  stageGroup.add(helixPts);

  // 5. Frosted Cleanroom Glass Floor + Soft Bio-Cyan Key Pool
  const floorMap = makeBioLabFloorTexture();
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(80, 28),
    new THREE.MeshStandardMaterial({
      map: floorMap,
      roughness: 0.38,
      metalness: 0.26,
      envMapIntensity: 0.80,
    })
  );
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  stageGroup.add(floor);

  const labFloorGlow = new THREE.Mesh(
    new THREE.PlaneGeometry(3.0, 3.2),
    new THREE.MeshBasicMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(224, 252, 255, 0.30)'],
        [0.48, 'rgba(94, 234, 212, 0.14)'],
        [1.0, 'rgba(0,0,0,0)'],
      ]),
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    })
  );
  labFloorGlow.rotation.x = -Math.PI * 0.5;
  labFloorGlow.position.set(0, 0.006, 0.2);
  stageGroup.add(labFloorGlow);

  // Clinical Daylight-White Key + Bio-Mint Cyan Rim Lights
  const bioKey = new THREE.PointLight(0xf0fbff, 3.8, 11.5, 1.42);
  bioKey.position.set(2.4, 3.7, 2.1);
  const mintRim = new THREE.PointLight(0x5eead4, 2.4, 12.0, 1.48);
  mintRim.position.set(-3.4, 3.4, -3.8);
  scene.add(bioKey, mintRim);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(235, 252, 255, 0.42)', 'rgba(125, 211, 252, 0.18)', 'rgba(224, 242, 254, 0.28)'],
    ['rgba(94, 234, 212, 0.40)', 'rgba(45, 212, 191, 0.18)', 'rgba(153, 246, 228, 0.26)'],
    8404
  );

  function update({ t, cx = 0, rx = 0, mouth = 0, bokehStrength = 0.0 }) {
    archesGroup.position.x = -((cx * 0.24) % 3.2);
    raysGroup.position.x = -((cx * 0.14) % 2.4);
    tyndallMat.uniforms.uTime.value = t;
    floorMap.offset.x = cx * (16 / 80);
    labFloorGlow.position.x = rx - cx;
    labFloorGlow.material.opacity = 0.72 + 0.18 * mouth;

    const arr = hGeo.attributes.position.array;
    for (let i = 0; i < hCount; i++) {
      const m = hMeta[i];
      const ang = m.phase + t * 0.9 * m.side;
      arr[i * 3 + 0] = m.baseX + Math.cos(ang) * m.radius - cx * 0.16;
      arr[i * 3 + 1] = m.y + Math.sin(t * 0.55 + m.phase) * 0.08;
      arr[i * 3 + 2] = m.baseZ + Math.sin(ang) * m.radius;
    }
    hGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}
