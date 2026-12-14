/**
 * Full 3D Midnight Cinema Stage for Vagent's Three.js Engine (Plan 2).
 *
 * Replaces 2D CPU/Cairo background painting with a unified real-time WebGL 3D world:
 *   - Mood-reactive midnight sky dome (calm indigo / tension slate-violet / clarity sapphire / warm twilight)
 *   - Luminous full moon with soft multi-layer radial halo + twinkling starfield + drifting backlit clouds
 *   - Multi-depth 3D parallax mountain ridges, glowing valley mist & layered pine forests
 *   - Wet-asphalt reflective stage road with perspective grid & specular lamp/core sheen
 *   - True 3D roadside streetlamps with additive volumetric light cones AND live moving PointLights
 *     that cast warm golden rim/fill highlights onto the 3D robot as it walks past!
 *   - Subtle drifting golden fireflies & soft cinema edge vignette
 */
import { createObservatory } from './observatory.js';
import { createLakesideWorldStage3D } from './lakeside_world.js';
import { createRealPlateStage3D, isRealPlateTheme } from './real_plate_world.js';
import * as THREE from '../node_modules/three/build/three.module.js';
import {
  createBioHorizonStage3D,
  createDepthHazeCurtains,
  createEditorialStudioStage3D,
  createMacroWarroomStage3D,
  createMorningMetropolisStage3D,
  createQuantumVaultStage3D,
  createRainyMetropolisStage3D,
  createWarmAtelierStage3D,
  createWorldLightingDriver,
  createZenInkPavilionStage3D,
  lerpColorOklch,
} from './world_themes.js';

function lerp(a, b, t) {
  return a + (b - a) * t;
}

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

function makeCloudTexture(seed = 7) {
  const w = 1024;
  const h = 512;
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d');
  const rng = mulberry32(seed);
  ctx.clearRect(0, 0, w, h);

  // Soft windswept multi-lobe nocturnal clouds lit warmly from below
  for (let i = 0; i < 46; i++) {
    const cx = rng() * w;
    const cy = h * (0.20 + rng() * 0.56);
    const rx = 86 + rng() * 190;
    const ry = 28 + rng() * 64;
    const alpha = 0.045 + rng() * 0.095;
    const warm = rng() > 0.45;
    const drawPuff = (ox) => {
      ctx.save();
      ctx.translate(cx + ox, cy);
      ctx.scale(1, ry / rx);
      const g = ctx.createRadialGradient(0, -rx * 0.12, rx * 0.08, 0, 0, rx);
      if (warm) {
        g.addColorStop(0.0, `rgba(214, 212, 232, ${alpha * 1.35})`);
        g.addColorStop(0.45, `rgba(132, 144, 182, ${alpha * 0.85})`);
        g.addColorStop(1.0, 'rgba(68, 80, 124, 0.0)');
      } else {
        g.addColorStop(0.0, `rgba(170, 184, 218, ${alpha * 1.15})`);
        g.addColorStop(0.5, `rgba(92, 106, 146, ${alpha * 0.65})`);
        g.addColorStop(1.0, 'rgba(54, 66, 104, 0.0)');
      }
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(0, 0, rx, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    };
    drawPuff(0);
    if (cx - rx < 0) drawPuff(w);
    if (cx + rx > w) drawPuff(-w);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeAsphaltTextures() {
  const size = 512;
  const colCanvas = document.createElement('canvas');
  colCanvas.width = size;
  colCanvas.height = size;
  const cctx = colCanvas.getContext('2d');

  const roughCanvas = document.createElement('canvas');
  roughCanvas.width = size;
  roughCanvas.height = size;
  const rctx = roughCanvas.getContext('2d');

  // Deep midnight wet-asphalt base with fine road grain + subtle luminous perspective grid
  cctx.fillStyle = '#0c101b';
  cctx.fillRect(0, 0, size, size);

  rctx.fillStyle = '#484848'; // wet glossy patches (~0.28 roughness)
  rctx.fillRect(0, 0, size, size);

  const rng = mulberry32(404);
  for (let i = 0; i < 2400; i++) {
    const x = rng() * size;
    const y = rng() * size;
    const r = 1 + rng() * 2.5;
    const v = 10 + Math.floor(rng() * 14);
    cctx.fillStyle = `rgb(${v}, ${v + 4}, ${v + 12})`;
    cctx.fillRect(x, y, r, r);
  }
  // Damp puddle streaks with lower roughness for gorgeous streetlamp specular reflections!
  for (let i = 0; i < 36; i++) {
    const x = rng() * size;
    const y = rng() * size;
    const rx = 28 + rng() * 75;
    const ry = 10 + rng() * 26;
    const g = rctx.createRadialGradient(x, y, 2, x, y, rx);
    g.addColorStop(0, 'rgba(26, 26, 26, 0.75)');
    g.addColorStop(1, 'rgba(95, 95, 95, 0.0)');
    rctx.save();
    rctx.translate(x, y);
    rctx.scale(1, ry / rx);
    rctx.fillStyle = g;
    rctx.beginPath();
    rctx.arc(0, 0, rx, 0, Math.PI * 2);
    rctx.fill();
    rctx.restore();
  }

  // Subtle architectural stage grid lines (matching world.py perspective grid)
  cctx.strokeStyle = 'rgba(145, 178, 224, 0.085)';
  cctx.lineWidth = 1.5;
  const step = size / 4;
  for (let p = 0; p <= size; p += step) {
    cctx.beginPath();
    cctx.moveTo(p, 0);
    cctx.lineTo(p, size);
    cctx.stroke();
    cctx.beginPath();
    cctx.moveTo(0, p);
    cctx.lineTo(size, p);
    cctx.stroke();
  }

  const map = new THREE.CanvasTexture(colCanvas);
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(22, 14);
  map.anisotropy = 8;
  map.colorSpace = THREE.SRGBColorSpace;

  const roughnessMap = new THREE.CanvasTexture(roughCanvas);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.repeat.set(16, 10);
  roughnessMap.anisotropy = 4;

  return { map, roughnessMap };
}

function buildMountainRibbon({
  width = 84,
  baseY = -0.3,
  minH = 1.6,
  maxH = 4.6,
  segments = 180,
  seed = 19,
  ridgeStyle = 'alpine',
  topHex = 0x262f58,
  bottomHex = 0x3b4472,
  rimHex = 0x9aa9dc,
  rimBand = 0.08,
  rimStrength = 0.55,
}) {
  const rng = mulberry32(seed);
  const pts = [];
  const f1 = (ridgeStyle === 'rolling' ? 0.26 : 0.16) + rng() * 0.07;
  const f2 = (ridgeStyle === 'rolling' ? 0.54 : 0.42) + rng() * 0.16;
  const f3 = 0.96 + rng() * 0.30;
  const f4 = 2.10 + rng() * 0.55;
  const p1 = rng() * Math.PI * 2;
  const p2 = rng() * Math.PI * 2;
  const p3 = rng() * Math.PI * 2;
  const p4 = rng() * Math.PI * 2;

  const ridgeH = (x) => {
    if (ridgeStyle === 'alpine') {
      // Smoothly rounded ridged multifractal: natural alpine peaks & crags without polygonal corners
      const s1 = Math.sin(x * f1 + p1);
      const s2 = Math.sin(x * f2 + p2);
      const s3 = Math.sin(x * f3 + p3);
      const r1 = 1.0 - Math.sqrt(s1 * s1 + 0.035);
      const r2 = 1.0 - Math.sqrt(s2 * s2 + 0.045);
      const r3 = 1.0 - Math.sqrt(s3 * s3 + 0.055);
      const r4 = 0.5 + 0.5 * Math.sin(x * f4 + p4);
      const shaped = Math.pow(clamp01(r1), 1.3) * 0.52 + Math.pow(clamp01(r2), 1.35) * 0.28 + Math.pow(clamp01(r3), 1.3) * 0.13 + r4 * 0.07;
      return baseY + lerp(minH, maxH, clamp01(shaped));
    }
    const wv =
      0.56 * Math.sin(x * f1 + p1) +
      0.28 * Math.sin(x * f2 + p2) +
      0.16 * Math.sin(x * f3 + p3);
    return baseY + lerp(minH, maxH, 0.5 + 0.5 * wv);
  };

  // Build strip geometry with exact per-vertex UV: v=1 along crest, v=0 at valley base
  const positions = [];
  const uvs = [];
  const indices = [];
  for (let i = 0; i <= segments; i++) {
    const u = i / segments;
    const x = (u - 0.5) * width;
    const yTop = ridgeH(x);
    pts.push(new THREE.Vector3(x, yTop, 0.04));

    positions.push(x, baseY, 0);
    uvs.push(u, 0.0);
    positions.push(x, yTop, 0);
    uvs.push(u, 1.0);

    if (i < segments) {
      const a = i * 2;
      const b = a + 1;
      const c = a + 2;
      const d = a + 3;
      indices.push(a, c, b, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);

  const uniforms = {
    uTop: { value: new THREE.Color(topHex) },
    uBottom: { value: new THREE.Color(bottomHex) },
    uRim: { value: new THREE.Color(rimHex) },
    uRimBand: { value: rimBand },
    uRimStrength: { value: rimStrength },
    uTint: { value: new THREE.Color(0xffffff) },
  };
  const mat = new THREE.ShaderMaterial({
    uniforms,
    depthWrite: true,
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
      uniform vec3 uBottom;
      uniform vec3 uRim;
      uniform float uRimBand;
      uniform float uRimStrength;
      uniform vec3 uTint;
      varying vec2 vUv;
      void main() {
        float y = clamp(vUv.y, 0.0, 1.0);
        // Atmospheric gradient: lighter misty valley base -> crisp rich mountain silhouette -> moonlit rim crest
        vec3 col = mix(uBottom, uTop, smoothstep(0.05, 0.78, y));
        float crest = smoothstep(1.0 - uRimBand, 1.0, y);
        float edgeGlow = pow(crest, 2.2) * uRimStrength;
        col = mix(col, uRim, edgeGlow);
        col *= uTint;
        gl_FragColor = vec4(col, 1.0);
        #include <colorspace_fragment>
      }
    `,
  });

  const group = new THREE.Group();
  const mesh = new THREE.Mesh(geo, mat);
  group.add(mesh);

  // Thin crisp moonlit silhouette contour right on the ridge peak
  const rimGeo = new THREE.BufferGeometry().setFromPoints(pts);
  const rimLine = new THREE.Line(
    rimGeo,
    new THREE.LineBasicMaterial({ color: rimHex, transparent: true, opacity: rimStrength * 0.85, fog: false })
  );
  group.add(rimLine);
  return { group, pts, uniforms };
}

function buildPineForest(pts, zOffset, seed = 91) {
  const rng = mulberry32(seed);
  const group = new THREE.Group();
  const darkPineMat = new THREE.MeshBasicMaterial({ color: 0x0b261b, fog: true });
  const midPineMat = new THREE.MeshBasicMaterial({ color: 0x113626, fog: true });
  const rimMat = new THREE.MeshBasicMaterial({ color: 0x2a6a4a, transparent: true, opacity: 0.42 });

  // Two lush overlapping rows of sculpted 3-tier pines along the rolling hills
  for (let row = 0; row < 2; row++) {
    const mat = row === 0 ? darkPineMat : midPineMat;
    const zRow = zOffset + (row === 0 ? -0.45 : 0.25);
    for (let i = 1; i < pts.length - 1; i++) {
      if (rng() < (row === 0 ? 0.30 : 0.22)) continue;
      const p = pts[i];
      const h = (row === 0 ? 0.42 : 0.36) + rng() * (row === 0 ? 0.56 : 0.46);
      const r = h * (0.24 + rng() * 0.08);
      const tree = new THREE.Group();
      tree.position.set(p.x + (rng() - 0.5) * 0.42, p.y - 0.10 - row * 0.06, zRow + (rng() - 0.5) * 0.35);

      const c1 = new THREE.Mesh(new THREE.ConeGeometry(r, h * 0.56, 5), mat);
      c1.position.y = h * 0.26;
      const c2 = new THREE.Mesh(new THREE.ConeGeometry(r * 0.76, h * 0.50, 5), mat);
      c2.position.y = h * 0.56;
      const c3 = new THREE.Mesh(new THREE.ConeGeometry(r * 0.50, h * 0.44, 5), rimMat);
      c3.position.y = h * 0.82;
      tree.add(c1, c2, c3);
      group.add(tree);
    }
  }
  return group;
}

function buildStreetLamp(haloTex, poolTex) {
  const lamp = new THREE.Group();
  const poleMat = new THREE.MeshStandardMaterial({
    color: 0x9aa9c2,
    metalness: 0.75,
    roughness: 0.32,
  });

  // Pole height gracefully clears the robot's head while staying well below the portrait Manim sky panel!
  const poleH = 2.38;
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.032, poleH, 10), poleMat);
  pole.position.y = poleH * 0.5;
  lamp.add(pole);

  const baseFoot = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.075, 0.08, 12), poleMat);
  baseFoot.position.y = 0.04;
  lamp.add(baseFoot);

  // Curved gooseneck arm extending toward the road (+X / +Z)
  const curve = new THREE.QuadraticBezierCurve3(
    new THREE.Vector3(0, poleH, 0),
    new THREE.Vector3(0.18, poleH + 0.30, 0.08),
    new THREE.Vector3(0.42, poleH + 0.10, 0.18)
  );
  const neck = new THREE.Mesh(new THREE.TubeGeometry(curve, 14, 0.018, 8, false), poleMat);
  lamp.add(neck);

  // Lantern hood + glowing warm bulb
  const bulbPos = new THREE.Vector3(0.42, poleH + 0.05, 0.18);
  const hood = new THREE.Mesh(
    new THREE.ConeGeometry(0.10, 0.07, 12),
    new THREE.MeshStandardMaterial({ color: 0x3b485e, metalness: 0.8, roughness: 0.3 })
  );
  hood.position.set(bulbPos.x, bulbPos.y + 0.055, bulbPos.z);
  lamp.add(hood);

  const bulb = new THREE.Mesh(
    new THREE.SphereGeometry(0.055, 14, 14),
    new THREE.MeshBasicMaterial({ color: 0xfff3d4 })
  );
  bulb.position.copy(bulbPos);
  lamp.add(bulb);

  // Soft golden radial halo around lantern
  const halo = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: haloTex,
      color: 0xffdf9e,
      transparent: true,
      opacity: 0.88,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  halo.position.copy(bulbPos);
  halo.scale.set(1.05, 1.05, 1);
  lamp.add(halo);

  // Volumetric additive light cone falling onto the wet road
  const coneH = bulbPos.y - 0.02;
  const coneGeo = new THREE.ConeGeometry(1.05, coneH, 24, 1, true);
  const coneMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uColor: { value: new THREE.Color(0xffe0a3) },
      uIntensity: { value: 0.17 },
    },
    vertexShader: `
      varying vec2 vUv;
      varying vec3 vNormalView;
      varying vec3 vViewPos;
      void main() {
        vUv = uv;
        vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
        vViewPos = -mvPos.xyz;
        vNormalView = normalize(normalMatrix * normal);
        gl_Position = projectionMatrix * mvPos;
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uIntensity;
      varying vec2 vUv;
      varying vec3 vNormalView;
      varying vec3 vViewPos;
      void main() {
        float edge = pow(abs(dot(normalize(vNormalView), normalize(vViewPos))), 1.35);
        float vertical = smoothstep(0.0, 0.25, vUv.y) * pow(max(0.0, vUv.y), 1.15);
        float a = edge * vertical * uIntensity;
        gl_FragColor = vec4(uColor, a);
      }
    `,
  });
  const cone = new THREE.Mesh(coneGeo, coneMat);
  cone.position.set(bulbPos.x, coneH * 0.5, bulbPos.z);
  lamp.add(cone);

  // Warm pool of light on the wet asphalt directly under the lamp
  const pool = new THREE.Mesh(
    new THREE.PlaneGeometry(2.6, 1.65),
    new THREE.MeshBasicMaterial({
      map: poolTex,
      color: 0xffd996,
      transparent: true,
      opacity: 0.42,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  pool.rotation.x = -Math.PI * 0.5;
  pool.position.set(bulbPos.x, 0.006, bulbPos.z);
  lamp.add(pool);

  return { group: lamp, bulbOffset: bulbPos, halo, coneMat };
}

const MOOD_PRESETS = {
  // Matched directly to Vagent's beloved world.py "color" twilight night palette in proper sRGB!
  calm: {
    skyTop: new THREE.Color(0x111738),
    skyMid: new THREE.Color(0x232b59),
    skyLow: new THREE.Color(0x444b78),
    fog: new THREE.Color(0x28305c),
    mist: new THREE.Color(0x7c8cc4),
    lampTint: new THREE.Color(0xffdfa3),
  },
  engaged: {
    skyTop: new THREE.Color(0x12193d),
    skyMid: new THREE.Color(0x262f61),
    skyLow: new THREE.Color(0x495080),
    fog: new THREE.Color(0x2b3464),
    mist: new THREE.Color(0x8295cc),
    lampTint: new THREE.Color(0xffe1a6),
  },
  empathy: {
    skyTop: new THREE.Color(0x181538),
    skyMid: new THREE.Color(0x302558),
    skyLow: new THREE.Color(0x554275),
    fog: new THREE.Color(0x322758),
    mist: new THREE.Color(0x957db8),
    lampTint: new THREE.Color(0xffcfa0),
  },
  tension: {
    skyTop: new THREE.Color(0x171333),
    skyMid: new THREE.Color(0x332252),
    skyLow: new THREE.Color(0x593c6c),
    fog: new THREE.Color(0x342454),
    mist: new THREE.Color(0x9a74a8),
    lampTint: new THREE.Color(0xffca96),
  },
  think: {
    skyTop: new THREE.Color(0x0f1a3e),
    skyMid: new THREE.Color(0x1f3666),
    skyLow: new THREE.Color(0x3d5c8c),
    fog: new THREE.Color(0x243d6b),
    mist: new THREE.Color(0x7aa9d8),
    lampTint: new THREE.Color(0xffe8ba),
  },
  clarity: {
    skyTop: new THREE.Color(0x0f1d42),
    skyMid: new THREE.Color(0x213c6e),
    skyLow: new THREE.Color(0x416496),
    fog: new THREE.Color(0x264372),
    mist: new THREE.Color(0x82b8e2),
    lampTint: new THREE.Color(0xffebc2),
  },
  happy: {
    skyTop: new THREE.Color(0x161a3e),
    skyMid: new THREE.Color(0x322d60),
    skyLow: new THREE.Color(0x63507c),
    fog: new THREE.Color(0x383262),
    mist: new THREE.Color(0xb490b0),
    lampTint: new THREE.Color(0xffdf94),
  },
  warm: {
    skyTop: new THREE.Color(0x181b40),
    skyMid: new THREE.Color(0x372e62),
    skyLow: new THREE.Color(0x6c5478),
    fog: new THREE.Color(0x3d3464),
    mist: new THREE.Color(0xc298b2),
    lampTint: new THREE.Color(0xffd888),
  },
};

const FOREST_WORLD_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x0b102c),
    skyMid: new THREE.Color(0x1d2552),
    skyLow: new THREE.Color(0x3c4373),
    fog: new THREE.Color(0x1c2548),
    fogDensity: 0.020,
    primary: new THREE.Color(0xffdda0),
    secondary: new THREE.Color(0xa6c4ff),
    accent: new THREE.Color(0x9fb4dc),
    cloudLight: new THREE.Color(0xdbe0f4),
    cloudShade: new THREE.Color(0x4c5884),
    hemiSky: new THREE.Color(0xc2d4ff),
    hemiGround: new THREE.Color(0x131932),
    hemiInt: 1.08,
    keyColor: new THREE.Color(0xf0f4ff),
    keyInt: 2.15,
    keyPos: new THREE.Vector3(-2.4, 4.2, 3.8),
    rimColor: new THREE.Color(0xa8c8ff),
    rimInt: 3.15,
    rimPos: new THREE.Vector3(2.8, 4.4, -3.2),
    fillColor: new THREE.Color(0xffd28a),
    fillInt: 0.65,
    exposure: 1.08,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x131336),
    skyMid: new THREE.Color(0x2f295c),
    skyLow: new THREE.Color(0x5b4973),
    fog: new THREE.Color(0x2d2854),
    fogDensity: 0.019,
    primary: new THREE.Color(0xffe094),
    secondary: new THREE.Color(0xd4ccff),
    accent: new THREE.Color(0xc8a4c2),
    cloudLight: new THREE.Color(0xf2e4df),
    cloudShade: new THREE.Color(0x635084),
    hemiSky: new THREE.Color(0xffe9c2),
    hemiGround: new THREE.Color(0x1f1b38),
    hemiInt: 1.22,
    keyColor: new THREE.Color(0xfff5de),
    keyInt: 2.45,
    keyPos: new THREE.Vector3(-1.8, 4.6, 4.0),
    rimColor: new THREE.Color(0xffd88a),
    rimInt: 3.45,
    rimPos: new THREE.Vector3(2.4, 4.6, -2.9),
    fillColor: new THREE.Color(0xffc978),
    fillInt: 0.82,
    exposure: 1.15,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x140f2c),
    skyMid: new THREE.Color(0x2f214c),
    skyLow: new THREE.Color(0x573b62),
    fog: new THREE.Color(0x2a1f45),
    fogDensity: 0.022,
    primary: new THREE.Color(0xffb86c),
    secondary: new THREE.Color(0x8fa8f0),
    accent: new THREE.Color(0xb88ea8),
    cloudLight: new THREE.Color(0xe6d2da),
    cloudShade: new THREE.Color(0x5a406e),
    hemiSky: new THREE.Color(0xf0ceb8),
    hemiGround: new THREE.Color(0x1e1633),
    hemiInt: 1.06,
    keyColor: new THREE.Color(0xffe8d6),
    keyInt: 2.20,
    keyPos: new THREE.Vector3(-3.0, 3.8, 3.4),
    rimColor: new THREE.Color(0xffa960),
    rimInt: 3.55,
    rimPos: new THREE.Vector3(3.1, 3.9, -2.5),
    fillColor: new THREE.Color(0xff9c58),
    fillInt: 0.78,
    exposure: 1.09,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x0a1430),
    skyMid: new THREE.Color(0x1a315d),
    skyLow: new THREE.Color(0x36527e),
    fog: new THREE.Color(0x192d54),
    fogDensity: 0.018,
    primary: new THREE.Color(0xffdfa6),
    secondary: new THREE.Color(0x93d4ff),
    accent: new THREE.Color(0x98bee6),
    cloudLight: new THREE.Color(0xdde8f8),
    cloudShade: new THREE.Color(0x44608c),
    hemiSky: new THREE.Color(0xc8e4ff),
    hemiGround: new THREE.Color(0x12223d),
    hemiInt: 1.16,
    keyColor: new THREE.Color(0xf2f8ff),
    keyInt: 2.22,
    keyPos: new THREE.Vector3(-2.1, 4.2, 4.0),
    rimColor: new THREE.Color(0x93c5fd),
    rimInt: 3.05,
    rimPos: new THREE.Vector3(2.5, 4.3, -3.1),
    fillColor: new THREE.Color(0xffd690),
    fillInt: 0.62,
    exposure: 1.11,
  },
};

export function createMidnightStage3D(scene, plan, renderer = null) {
  const theme = String((plan && plan.world_theme) || 'midnight_forest').toLowerCase();
  if (theme === 'lakeside_golden' || theme === 'lakeside_cobalt') {
    return createLakesideWorldStage3D(scene, plan, renderer);
  }
  if (isRealPlateTheme(theme)) {
    return createRealPlateStage3D(scene, plan, renderer);
  }
  if (theme === 'cloud_observatory') return createObservatory(scene, plan);
  if (theme === 'quantum_vault') {
    return createQuantumVaultStage3D(scene, plan);
  }
  if (theme === 'rainy_metropolis') {
    return createRainyMetropolisStage3D(scene, plan);
  }
  if (theme === 'morning_metropolis') {
    return createMorningMetropolisStage3D(scene, plan);
  }
  if (theme === 'warm_atelier') {
    return createWarmAtelierStage3D(scene, plan);
  }
  if (theme === 'editorial_studio') {
    return createEditorialStudioStage3D(scene, plan);
  }
  if (theme === 'macro_warroom') {
    return createMacroWarroomStage3D(scene, plan);
  }
  if (theme === 'zen_ink_pavilion') {
    return createZenInkPavilionStage3D(scene, plan);
  }
  if (theme === 'bio_horizon') {
    return createBioHorizonStage3D(scene, plan);
  }
  const isPortrait = (plan.height || 1920) > (plan.width || 1080);
  const stageGroup = new THREE.Group();
  stageGroup.name = 'VagentMidnightStage3D';
  scene.add(stageGroup);

  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // Subtle atmospheric depth fog matching the midnight horizon
  scene.fog = new THREE.FogExp2(0x1d2546, 0.022);

  // 1. Sky Backdrop Plane (shader gradient with smooth mood tinting + sky-stage readability veil)
  const skyUniforms = {
    uTop: { value: MOOD_PRESETS.calm.skyTop.clone() },
    uMid: { value: MOOD_PRESETS.calm.skyMid.clone() },
    uLow: { value: MOOD_PRESETS.calm.skyLow.clone() },
    uSkySafeDim: { value: 0.0 },
  };
  const skyMat = new THREE.ShaderMaterial({
    depthWrite: false,
    fog: false,
    uniforms: skyUniforms,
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
      uniform float uSkySafeDim;
      varying vec2 vUv;
      void main() {
        // Horizon sits near vUv.y ~ 0.42; top of portrait screen near vUv.y ~ 0.92
        float h = clamp((vUv.y - 0.36) / 0.56, 0.0, 1.0);
        vec3 col = h < 0.48
          ? mix(uLow, uMid, smoothstep(0.0, 0.48, h))
          : mix(uMid, uTop, smoothstep(0.48, 1.0, h));
        // Subtle horizon twilight glow right behind the mountain silhouette
        float horizonGlow = exp(-pow(abs((h - 0.06) / 0.14), 2.0)) * 0.14;
        col += uLow * horizonGlow;
        // Portrait sky-stage readability guard (keeps y=385..985 cards & captions crisp)
        float safeBand = smoothstep(0.24, 0.44, h) * (1.0 - smoothstep(0.68, 0.88, h));
        col *= (1.0 - clamp(uSkySafeDim, 0.0, 1.0) * 0.24 * safeBand);
        // Subtle 1-LSB deterministic dithering prevents 8-bit sky gradient banding
        float dither = (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;
        gl_FragColor = vec4(col + vec3(dither), 1.0);
        #include <colorspace_fragment>
      }
    `,
  });
  const skyPlane = new THREE.Mesh(new THREE.PlaneGeometry(90, 34), skyMat);
  skyPlane.position.set(0, 3.0, -34);
  farGroup.add(skyPlane);
  const skyHandle = { mesh: skyPlane, uniforms: skyUniforms };

  // 2. Twinkling Starfield (soft circular star orbs, zero blocky square pixels)
  const starRng = mulberry32(101);
  const starCount = 130;
  const starPos = new Float32Array(starCount * 3);
  const starColors = new Float32Array(starCount * 3);
  for (let i = 0; i < starCount; i++) {
    starPos[i * 3 + 0] = (starRng() - 0.5) * 28;
    starPos[i * 3 + 1] = 3.6 + starRng() * 12.2;
    starPos[i * 3 + 2] = -31.5;
    const warm = starRng() > 0.65;
    const br = 0.55 + starRng() * 0.45;
    starColors[i * 3 + 0] = br;
    starColors[i * 3 + 1] = warm ? br * 0.96 : br;
    starColors[i * 3 + 2] = warm ? br * 0.86 : br;
  }
  const starGeo = new THREE.BufferGeometry();
  starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
  starGeo.setAttribute('color', new THREE.BufferAttribute(starColors, 3));
  const starTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 1.0)'],
    [0.35, 'rgba(235, 244, 255, 0.72)'],
    [0.75, 'rgba(190, 215, 255, 0.16)'],
    [1.0, 'rgba(160, 195, 255, 0.0)'],
  ], 64);
  const starMat = new THREE.PointsMaterial({
    size: 0.24,
    map: starTex,
    vertexColors: true,
    transparent: true,
    opacity: 0.85,
    blending: THREE.AdditiveBlending,
    fog: false,
    depthWrite: false,
  });
  const stars = new THREE.Points(starGeo, starMat);
  farGroup.add(stars);

  // 3. Full Moon + Soft Multi-Layer Lunar Halo (upper-right matching world.py)
  const moonHaloTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 251, 238, 0.92)'],
    [0.24, 'rgba(220, 228, 255, 0.36)'],
    [0.58, 'rgba(180, 198, 245, 0.10)'],
    [1.0, 'rgba(150, 175, 235, 0.0)'],
  ]);
  const moonGroup = new THREE.Group();
  moonGroup.position.set(isPortrait ? 3.55 : 8.5, isPortrait ? 11.4 : 9.4, -30.0);
  const moonDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.64, 40),
    new THREE.MeshBasicMaterial({ color: 0xfbf4df, fog: false })
  );
  const moonHalo = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: moonHaloTex,
      transparent: true,
      opacity: 0.92,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      fog: false,
    })
  );
  moonHalo.scale.set(5.4, 5.4, 1);
  moonHalo.position.z = -0.1;
  moonGroup.add(moonDisc, moonHalo);
  farGroup.add(moonGroup);

  // 4. Crisp 6-Octave Procedural fBm Moonlit Nocturnal Clouds (GPU shader, zero blur/banding)
  const cloudUniforms = {
    uShift: { value: 0.0 },
    uLight: { value: new THREE.Color(0xe2e0ec) },
    uShade: { value: new THREE.Color(0x525a82) },
  };
  const cloudMat = new THREE.ShaderMaterial({
    uniforms: cloudUniforms,
    transparent: true,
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
      uniform float uShift;
      uniform vec3 uLight;
      uniform vec3 uShade;
      varying vec2 vUv;
      float hash(vec2 p) {
        return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
      }
      float vnoise(vec2 p) {
        vec2 i = floor(p);
        vec2 f = fract(p);
        vec2 u = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
          mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
          u.y
        );
      }
      float fbm(vec2 p) {
        float v = 0.0;
        float a = 0.52;
        for (int i = 0; i < 5; i++) {
          v += a * vnoise(p);
          p = p * 2.04 + vec2(13.7, 7.3);
          a *= 0.52;
        }
        return v;
      }
      void main() {
        vec2 p = vec2((vUv.x + uShift) * 7.5 + vUv.y * 0.45, vUv.y * 3.8);
        float n = fbm(p);
        float fine = fbm(p * 2.6 + vec2(4.2, 9.1));
        // Fade cleanly near top and bottom of cloud band
        float vMask = smoothstep(0.02, 0.24, vUv.y) * smoothstep(0.98, 0.68, vUv.y);
        float density = n * vMask;
        float alpha = smoothstep(0.42, 0.72, density) * (0.45 + 0.55 * fine) * 0.48;
        float lit = clamp(0.22 + 0.65 * smoothstep(0.42, 0.78, density) + 0.35 * (fine - 0.5), 0.0, 1.0);
        vec3 col = mix(uShade, uLight, lit);
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }
    `,
  });
  const cloudPlane = new THREE.Mesh(new THREE.PlaneGeometry(56, 15.5), cloudMat);
  cloudPlane.position.set(0, isPortrait ? 9.2 : 7.8, -27.5);
  farGroup.add(cloudPlane);

  const hazeLayers = createDepthHazeCurtains(farGroup, [
    { z: -24.5, y: 2.3, w: 38, h: 7.2, color: 0x26315e, baseAlpha: 0.22 },
    { z: -14.8, y: 1.5, w: 28, h: 4.8, color: 0x202c54, baseAlpha: 0.16 },
  ]);

  // 5. Three-Layer Atmospheric Mountain Ranges + Valley Mist + Dense Layered Pine Forest
  const farMtn = buildMountainRibbon({
    width: 96,
    baseY: -0.2,
    minH: 1.9,
    maxH: 5.1,
    segments: 420,
    seed: 19,
    ridgeStyle: 'alpine',
    topHex: 0x262d57,
    bottomHex: 0x424b7d,
    rimHex: 0xb2c0f2,
    rimBand: 0.036,
    rimStrength: 0.30,
  });
  farMtn.group.position.set(0, 0, -23.0);
  farGroup.add(farMtn.group);

  // Mid-distance mountain ridge for clear 3-layer alpine depth
  const midMtn = buildMountainRibbon({
    width: 82,
    baseY: -0.2,
    minH: 1.15,
    maxH: 3.35,
    segments: 360,
    seed: 37,
    ridgeStyle: 'alpine',
    topHex: 0x1a2346,
    bottomHex: 0x303d69,
    rimHex: 0x869cd4,
    rimBand: 0.032,
    rimStrength: 0.26,
  });
  midMtn.group.position.set(0, 0, -16.2);
  midGroup.add(midMtn.group);

  // Luminous atmospheric valley mist separating mountains from the near pine hills
  const mistMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    uniforms: {
      uColor: { value: MOOD_PRESETS.calm.mist.clone() },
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
      varying vec2 vUv;
      void main() {
        float h = exp(-pow(abs((vUv.y - 0.34) / 0.24), 2.0));
        gl_FragColor = vec4(uColor, h * 0.32);
        #include <colorspace_fragment>
      }
    `,
  });
  const mistBand = new THREE.Mesh(new THREE.PlaneGeometry(60, 5.2), mistMat);
  mistBand.position.set(0, 1.35, -13.2);
  midGroup.add(mistBand);

  const nearHills = buildMountainRibbon({
    width: 68,
    baseY: -0.2,
    minH: 0.58,
    maxH: 2.05,
    segments: 260,
    seed: 53,
    ridgeStyle: 'rolling',
    topHex: 0x133025,
    bottomHex: 0x0a1c17,
    rimHex: 0x6cb58b,
    rimBand: 0.035,
    rimStrength: 0.28,
  });
  nearHills.group.position.set(0, 0, -10.5);
  midGroup.add(nearHills.group);

  if (plan.cinematic === false) nearHills.group.add(buildPineForest(nearHills.pts, 0.15, 91));

  // 6. Wet Asphalt Stage Road (soft broad cinema wet-asphalt reflection without harsh pinpoint glare)
  const { map: roadMap, roughnessMap: roadRough } = makeAsphaltTextures();
  const roadMat = new THREE.MeshStandardMaterial({
    map: roadMap,
    roughnessMap: roadRough,
    roughness: 0.68,
    metalness: 0.24,
    envMapIntensity: 0.55,
    emissive: 0x10172b,
    emissiveIntensity: 0.25,
  });
  const road = new THREE.Mesh(new THREE.PlaneGeometry(80, 28), roadMat);
  road.rotation.x = -Math.PI * 0.5;
  road.position.set(0, 0, 2.5);
  midGroup.add(road);

  // Subtle horizon curb line separating road & pine hills
  const curb = new THREE.Mesh(
    new THREE.PlaneGeometry(80, 0.06),
    new THREE.MeshBasicMaterial({ color: 0x4e5c78, transparent: true, opacity: 0.35 })
  );
  curb.rotation.x = -Math.PI * 0.5;
  curb.position.set(0, 0.003, -2.55);
  midGroup.add(curb);

  // Soft cyan wet-road reflection glow right underneath the robot's feet (moves 1:1 with robot!)
  const robotReflectTex = makeRadialSpriteTexture([
    [0.0, 'rgba(90, 215, 255, 0.26)'],
    [0.45, 'rgba(65, 175, 240, 0.10)'],
    [1.0, 'rgba(30, 90, 160, 0.0)'],
  ]);
  const robotFloorGlow = new THREE.Mesh(
    new THREE.PlaneGeometry(1.15, 2.4),
    new THREE.MeshBasicMaterial({
      map: robotReflectTex,
      transparent: true,
      opacity: 0.72,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  robotFloorGlow.rotation.x = -Math.PI * 0.5;
  robotFloorGlow.position.set(0, 0.005, 0.42);
  midGroup.add(robotFloorGlow);

  // 7. True 3D Roadside Streetlamps + 2 Live Moving PointLights that bathe the robot in warm light!
  const lampHaloTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 248, 224, 0.95)'],
    [0.25, 'rgba(255, 218, 145, 0.45)'],
    [0.6, 'rgba(255, 192, 105, 0.12)'],
    [1.0, 'rgba(255, 180, 90, 0.0)'],
  ]);
  const lampPoolTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 224, 152, 0.85)'],
    [0.45, 'rgba(255, 198, 118, 0.34)'],
    [1.0, 'rgba(255, 180, 95, 0.0)'],
  ]);

  const LAMP_SPACING = 7.2;
  const lampSlots = [-2, -1, 0, 1, 2];
  const lamps = lampSlots.map(() => {
    const l = buildStreetLamp(lampHaloTex, lampPoolTex);
    l.group.position.z = -1.65;
    midGroup.add(l.group);
    return l;
  });

  // Two real 3D warm PointLights bound to the 2 lamps closest to the robot -> true warm rim on helmet/armor!
  const lampLights = [0, 1].map(() => {
    const pl = new THREE.PointLight(0xffdca0, 4.2, 8.5, 1.55);
    scene.add(pl);
    return pl;
  });

  // 8. Drifting Golden Fireflies near the pine roadside
  const ffRng = mulberry32(777);
  const ffCount = 26;
  const ffBase = [];
  const ffPos = new Float32Array(ffCount * 3);
  for (let i = 0; i < ffCount; i++) {
    const bx = (ffRng() - 0.5) * 16.0;
    const by = 0.25 + ffRng() * 1.85;
    const bz = -1.2 - ffRng() * 4.5;
    ffBase.push({ bx, by, bz, sp: 0.6 + ffRng() * 1.1, ph: ffRng() * Math.PI * 2 });
    ffPos[i * 3 + 0] = bx;
    ffPos[i * 3 + 1] = by;
    ffPos[i * 3 + 2] = bz;
  }
  const ffGeo = new THREE.BufferGeometry();
  ffGeo.setAttribute('position', new THREE.BufferAttribute(ffPos, 3));
  const ffTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 248, 185, 1.0)'],
    [0.4, 'rgba(255, 225, 120, 0.55)'],
    [1.0, 'rgba(255, 200, 90, 0.0)'],
  ], 64);
  const ffMat = new THREE.PointsMaterial({
    size: 0.14,
    map: ffTex,
    transparent: true,
    opacity: 0.82,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const fireflies = new THREE.Points(ffGeo, ffMat);
  nearGroup.add(fireflies);

  // 9. Mode C (`ted_closeup`) Shallow-DOF Cinematic Bokeh Orbs + Background Softening Veil
  const bokehGroup = new THREE.Group();
  const bokehTexGold = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 224, 150, 0.34)'],
    [0.55, 'rgba(255, 200, 118, 0.16)'],
    [0.82, 'rgba(255, 188, 100, 0.22)'],
    [1.0, 'rgba(255, 180, 90, 0.0)'],
  ], 128);
  const bokehTexCyan = makeRadialSpriteTexture([
    [0.0, 'rgba(130, 215, 255, 0.30)'],
    [0.55, 'rgba(90, 180, 245, 0.14)'],
    [0.84, 'rgba(110, 200, 255, 0.20)'],
    [1.0, 'rgba(70, 150, 230, 0.0)'],
  ], 128);
  const bokehRng = mulberry32(2027);
  const bokehSprites = [];
  for (let i = 0; i < 14; i++) {
    const warm = i % 2 === 0;
    const sm = new THREE.SpriteMaterial({
      map: warm ? bokehTexGold : bokehTexCyan,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      fog: false,
    });
    const sp = new THREE.Sprite(sm);
    const sz = 0.75 + bokehRng() * 1.45;
    sp.scale.set(sz, sz, 1);
    const bx = (bokehRng() - 0.5) * 6.8;
    const by = 0.55 + bokehRng() * 3.4;
    const bz = -3.4 - bokehRng() * 5.2;
    sp.position.set(bx, by, bz);
    bokehGroup.add(sp);
    bokehSprites.push({ sp, bx, by, bz, ph: bokehRng() * Math.PI * 2, spd: 0.35 + bokehRng() * 0.45 });
  }
  // Subtle depth-separation dimming veil behind robot during Mode C closeups
  const dofVeilMat = new THREE.MeshBasicMaterial({
    color: 0x050a18,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
    fog: false,
  });
  const dofVeil = new THREE.Mesh(new THREE.PlaneGeometry(36, 22), dofVeilMat);
  dofVeil.position.set(0, 3.5, -2.2);
  bokehGroup.add(dofVeil);
  stageGroup.add(bokehGroup);

  // Smooth mood color state (legacy fallback) + 4-state world lighting driver
  const curTop = MOOD_PRESETS.calm.skyTop.clone();
  const curMid = MOOD_PRESETS.calm.skyMid.clone();
  const curLow = MOOD_PRESETS.calm.skyLow.clone();
  const curFog = MOOD_PRESETS.calm.fog.clone();
  const curMist = MOOD_PRESETS.calm.mist.clone();
  const curLamp = MOOD_PRESETS.calm.lampTint.clone();
  const cCloudLight = new THREE.Color();
  const cCloudShade = new THREE.Color();
  const lightingDriver = createWorldLightingDriver(FOREST_WORLD_PRESETS, {
    scene,
    sky: skyHandle,
    hazeLayers,
    floorMat: roadMat,
  });

  // Deterministic lamp placement helper: guarantees no vertical lamp pole ever lands behind
  // the robot's head/shoulders at ANY speaking stop mark (`plan.stop_marks`)!
  const stopMarks = Array.isArray(plan.stop_marks) && plan.stop_marks.length > 0 ? plan.stop_marks : [0];
  const minDistToMarks = (candX) => {
    let best = Infinity;
    for (const m of stopMarks) best = Math.min(best, Math.abs(candX - m));
    return best;
  };
  function resolveLampWorldX(cellIdx) {
    let x = cellIdx * LAMP_SPACING + 1.55;
    if (minDistToMarks(x) >= 1.25) return x;
    // Try clean side-third offsets around the cell and pick the candidate maximizing clearance from ALL stop marks
    let bestX = x;
    let bestClear = minDistToMarks(x);
    for (const delta of [1.5, -1.5, 2.2, -2.2, 2.9, -2.9]) {
      const cand = x + delta;
      const cl = minDistToMarks(cand);
      if (cl > bestClear) {
        bestClear = cl;
        bestX = cand;
      }
      if (bestClear >= 1.45) break;
    }
    return bestX;
  }

  function update({
    t,
    cx = 0,
    rx = 0,
    mouth = 0,
    prevMood = 'calm',
    curMood = 'calm',
    moodMix = 1.0,
    bokehStrength = 0.0,
    worldState = null,
    worldSpec = null,
    showActor = true,
    lights = null,
    renderer = null,
  }) {
    // 1. World-state 4-act Oklch lighting (when world_timeline active) OR legacy mood presets
    let depthM = 1.0;
    let lampGain = 1.0;
    let nearInt = 1.0;
    if (worldState && worldState.active) {
      const st = lightingDriver.apply({ worldState, worldSpec, showActor, lights, renderer });
      nearGroup.visible = st.nearInt > 0.02;
      midGroup.visible = st.midInt > 0.02;
      farGroup.visible = st.farInt > 0.02;
      depthM = st.depthM;
      nearInt = st.nearInt;
      lampGain = 0.86 + 0.14 * st.atm;

      curMist.copy(st.cAccent);
      curLamp.copy(st.cPrimary);
      mistMat.uniforms.uColor.value.copy(curMist);
      lerpColorOklch(cCloudLight, st.pA.cloudLight, st.pB.cloudLight, st.k);
      lerpColorOklch(cCloudShade, st.pA.cloudShade, st.pB.cloudShade, st.k);
      cloudUniforms.uLight.value.copy(cCloudLight);
      cloudUniforms.uShade.value.copy(cCloudShade);
      roadMat.roughness = Math.max(0.46, Math.min(0.80, 0.68 - (st.floorReflGain - 1.0) * 0.14));
      moonHalo.material.opacity = clamp01(0.92 - st.skyDim * 0.22);
    } else {
      const mA = MOOD_PRESETS[prevMood] || MOOD_PRESETS.calm;
      const mB = MOOD_PRESETS[curMood] || MOOD_PRESETS.calm;
      const k = clamp01(moodMix);
      curTop.copy(mA.skyTop).lerp(mB.skyTop, k);
      curMid.copy(mA.skyMid).lerp(mB.skyMid, k);
      curLow.copy(mA.skyLow).lerp(mB.skyLow, k);
      curFog.copy(mA.fog).lerp(mB.fog, k);
      curMist.copy(mA.mist).lerp(mB.mist, k);
      curLamp.copy(mA.lampTint).lerp(mB.lampTint, k);

      skyUniforms.uTop.value.copy(curTop);
      skyUniforms.uMid.value.copy(curMid);
      skyUniforms.uLow.value.copy(curLow);
      skyUniforms.uSkySafeDim.value = 0.0;
      scene.fog.color.copy(curFog);
      mistMat.uniforms.uColor.value.copy(curMist);
      for (const hl of hazeLayers) {
        hl.mat.color.copy(curFog);
        hl.mat.opacity = hl.baseAlpha * 0.45;
      }
    }

    // 2. Parallax scrolling locked 1:1 to Steadicam `cx`!
    cloudUniforms.uShift.value = cx * 0.008 + t * 0.0032 * depthM;
    farMtn.group.position.x = -((cx * 0.14) % 28);
    midMtn.group.position.x = -((cx * 0.26) % 24);
    nearHills.group.position.x = -((cx * 0.42) % 20);
    roadMap.offset.x = cx * (22 / 80);
    roadRough.offset.x = cx * (16 / 80);

    // 3. Position 3D streetlamps around `cx` & bind the 2 nearest live PointLights
    const baseCell = Math.floor((cx + 0.5) / LAMP_SPACING);
    const lampWorldPositions = [];
    for (let i = 0; i < lamps.length; i++) {
      const worldX = resolveLampWorldX(baseCell + lampSlots[i]);
      const screenX = worldX - cx;
      lamps[i].group.position.x = screenX;
      lamps[i].halo.material.color.copy(curLamp);
      lamps[i].coneMat.uniforms.uColor.value.copy(curLamp);
      const pulse = 0.94 + 0.06 * Math.sin(t * 2.1 * depthM + i * 1.7);
      lamps[i].halo.scale.set(1.05 * pulse, 1.05 * pulse, 1);
      lampWorldPositions.push({
        dist: Math.abs(screenX - (rx - cx)),
        x: screenX + lamps[i].bulbOffset.x,
        y: lamps[i].bulbOffset.y,
        z: lamps[i].group.position.z + lamps[i].bulbOffset.z,
      });
    }
    lampWorldPositions.sort((a, b) => a.dist - b.dist);
    for (let li = 0; li < lampLights.length; li++) {
      const target = lampWorldPositions[li];
      lampLights[li].position.set(target.x, target.y, target.z + 0.35);
      lampLights[li].color.copy(curLamp);
      lampLights[li].intensity = (3.3 + 0.32 * Math.sin(t * 2.4 * depthM + li)) * lampGain;
    }

    // 4. Wet-asphalt cyan glow reflection tracks right under the robot's feet!
    robotFloorGlow.visible = Boolean(showActor);
    robotFloorGlow.position.x = rx - cx;
    robotFloorGlow.material.opacity = 0.56 + 0.24 * mouth;

    // 5. Gentle fireflies drift
    ffMat.opacity = clamp01(0.82 * nearInt);
    const posArr = ffGeo.attributes.position.array;
    for (let i = 0; i < ffCount; i++) {
      const f = ffBase[i];
      const rel = (((f.bx - cx * 0.72 + 8.0) % 16.0) + 16.0) % 16.0 - 8.0;
      posArr[i * 3 + 0] = rel + Math.sin(t * f.sp * depthM + f.ph) * 0.22;
      posArr[i * 3 + 1] = f.by + Math.cos(t * f.sp * 0.8 * depthM + f.ph) * 0.14;
      posArr[i * 3 + 2] = f.bz;
    }
    ffGeo.attributes.position.needsUpdate = true;

    // Subtle star twinkle
    starMat.opacity = 0.72 + 0.10 * Math.sin(t * 1.3);

    // 6. Mode C Shallow-DOF Bokeh & Background Separation
    const bk = clamp01(bokehStrength);
    dofVeilMat.opacity = bk * 0.42;
    for (let i = 0; i < bokehSprites.length; i++) {
      const b = bokehSprites[i];
      b.sp.visible = bk > 0.01;
      if (bk > 0.01) {
        b.sp.position.x = b.bx + Math.sin(t * b.spd + b.ph) * 0.22;
        b.sp.position.y = b.by + Math.cos(t * b.spd * 0.8 + b.ph) * 0.16;
        b.sp.material.opacity = bk * (0.48 + 0.18 * Math.sin(t * 1.4 + b.ph));
      }
    }
  }

  return { group: stageGroup, update };
}
