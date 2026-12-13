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
import { GLTFLoader } from '../node_modules/three/examples/jsm/loaders/GLTFLoader.js';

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
    uSkySafeDim: { value: 0.0 },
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
      uniform float uSkySafeDim;
      varying vec2 vUv;
      void main() {
        float y = clamp(vUv.y, 0.0, 1.0);
        vec3 col = y > 0.50
          ? mix(uMid, uTop, smoothstep(0.50, 0.96, y))
          : mix(uLow, uMid, smoothstep(0.06, 0.50, y));
        // Soft readability veil over upper-middle sky-stage band (y ~ 385..985) when sky overlay is active
        float band = smoothstep(0.32, 0.50, y) * smoothstep(0.88, 0.68, y);
        col *= (1.0 - band * clamp(uSkySafeDim, 0.0, 1.0) * 0.32);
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

  ctx.fillStyle = '#0d172c';
  ctx.fillRect(0, 0, size, size);
  rctx.fillStyle = '#242424'; // glossy obsidian glass mirror floor (~0.14 roughness)
  rctx.fillRect(0, 0, size, size);

  // Subtle metallic tile sheen gradient so dark obsidian never crushes to flat dead black
  const tileGrad = ctx.createLinearGradient(0, 0, size, size);
  tileGrad.addColorStop(0.0, 'rgba(30, 62, 108, 0.16)');
  tileGrad.addColorStop(0.5, 'rgba(14, 28, 56, 0.04)');
  tileGrad.addColorStop(1.0, 'rgba(42, 78, 128, 0.14)');
  ctx.fillStyle = tileGrad;
  ctx.fillRect(0, 0, size, size);

  // Precision blue-gold circuit grid
  const step = size / 4;
  ctx.strokeStyle = 'rgba(72, 198, 255, 0.28)';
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

const QUANTUM_LIGHTING_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x03091a),
    skyMid: new THREE.Color(0x0a2148),
    skyLow: new THREE.Color(0x163966),
    fog: new THREE.Color(0x061229),
    fogDensity: 0.022,
    primary: new THREE.Color(0x38bdf8),
    secondary: new THREE.Color(0x93c5fd),
    archTrim: new THREE.Color(0x38bdf8),
    pillarGain: 0.34,
    railGain: 0.52,
    coreOpacity: 0.58,
    hemiSky: new THREE.Color(0x9ed8ff),
    hemiGround: new THREE.Color(0x0c1a36),
    hemiInt: 1.15,
    keyColor: new THREE.Color(0xe8f4ff),
    keyInt: 2.25,
    keyPos: new THREE.Vector3(-2.6, 3.8, 4.0),
    rimColor: new THREE.Color(0x38bdf8),
    rimInt: 3.45,
    rimPos: new THREE.Vector3(2.8, 4.2, -2.6),
    fillColor: new THREE.Color(0x60a5fa),
    fillInt: 0.36,
    exposure: 1.12,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x13080e),
    skyMid: new THREE.Color(0x2e1518),
    skyLow: new THREE.Color(0x52231c),
    fog: new THREE.Color(0x210e12),
    fogDensity: 0.025,
    primary: new THREE.Color(0xff7838),
    secondary: new THREE.Color(0xff4769),
    archTrim: new THREE.Color(0xff6b35),
    pillarGain: 0.46,
    railGain: 0.72,
    coreOpacity: 0.68,
    hemiSky: new THREE.Color(0xffbfa0),
    hemiGround: new THREE.Color(0x210a14),
    hemiInt: 1.04,
    keyColor: new THREE.Color(0xffe4d4),
    keyInt: 2.15,
    keyPos: new THREE.Vector3(-3.5, 3.1, 3.3),
    rimColor: new THREE.Color(0xff7838),
    rimInt: 4.15,
    rimPos: new THREE.Vector3(3.3, 3.5, -2.1),
    fillColor: new THREE.Color(0xff5a36),
    fillInt: 0.92,
    exposure: 1.10,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x040b1d),
    skyMid: new THREE.Color(0x10254a),
    skyLow: new THREE.Color(0x2d3e57),
    fog: new THREE.Color(0x091933),
    fogDensity: 0.020,
    primary: new THREE.Color(0xffd166),
    secondary: new THREE.Color(0x38bdf8),
    archTrim: new THREE.Color(0xffd166),
    pillarGain: 0.44,
    railGain: 0.68,
    coreOpacity: 0.72,
    hemiSky: new THREE.Color(0xffe9b8),
    hemiGround: new THREE.Color(0x101d34),
    hemiInt: 1.26,
    keyColor: new THREE.Color(0xfff6e0),
    keyInt: 2.48,
    keyPos: new THREE.Vector3(-1.8, 4.4, 4.2),
    rimColor: new THREE.Color(0xffd166),
    rimInt: 4.05,
    rimPos: new THREE.Vector3(2.2, 4.6, -2.5),
    fillColor: new THREE.Color(0xffd166),
    fillInt: 0.82,
    exposure: 1.18,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x040a18),
    skyMid: new THREE.Color(0x0c1e3c),
    skyLow: new THREE.Color(0x1b3352),
    fog: new THREE.Color(0x071326),
    fogDensity: 0.017,
    primary: new THREE.Color(0x67e8f9),
    secondary: new THREE.Color(0xfcd34d),
    archTrim: new THREE.Color(0x7dd3fc),
    pillarGain: 0.29,
    railGain: 0.44,
    coreOpacity: 0.50,
    hemiSky: new THREE.Color(0xc4e4ff),
    hemiGround: new THREE.Color(0x0d182b),
    hemiInt: 1.18,
    keyColor: new THREE.Color(0xf4f8ff),
    keyInt: 2.22,
    keyPos: new THREE.Vector3(-2.2, 3.9, 4.1),
    rimColor: new THREE.Color(0x93c5fd),
    rimInt: 3.15,
    rimPos: new THREE.Vector3(2.4, 4.0, -2.8),
    fillColor: new THREE.Color(0xfcd34d),
    fillInt: 0.52,
    exposure: 1.13,
  },
};

function lerpNum(a, b, k) {
  return a + (b - a) * k;
}

// Perceptual Oklab / Oklch color interpolation (preserves lightness & chroma across warm<->cool transitions,
// avoiding muddy desaturated purple-grey midpoints that happen with naive linear RGB blending).
function _linToOklab(r, g, b) {
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
  ];
}

export function lerpColorOklch(out, cA, cB, k) {
  const t = clamp01(k);
  if (t <= 0.0) return out.copy(cA);
  if (t >= 1.0) return out.copy(cB);
  const [La, aa, ba] = _linToOklab(cA.r, cA.g, cA.b);
  const [Lb, ab, bb] = _linToOklab(cB.r, cB.g, cB.b);
  const Ca = Math.hypot(aa, ba);
  const Cb = Math.hypot(ab, bb);
  const L = lerpNum(La, Lb, t);
  let a;
  let b;
  // Use polar Oklch when both endpoints have meaningful chroma; fall back cleanly to Oklab near neutrals
  if (Ca > 0.004 && Cb > 0.004) {
    const ha = Math.atan2(ba, aa);
    const hb = Math.atan2(bb, ab);
    let dh = hb - ha;
    if (dh > Math.PI) dh -= Math.PI * 2;
    if (dh < -Math.PI) dh += Math.PI * 2;
    const h = ha + dh * t;
    const C = lerpNum(Ca, Cb, t);
    a = C * Math.cos(h);
    b = C * Math.sin(h);
  } else {
    a = lerpNum(aa, ab, t);
    b = lerpNum(ba, bb, t);
  }
  const l_ = L + 0.3963377774 * a + 0.2158037573 * b;
  const m_ = L - 0.1055613458 * a - 0.0638541728 * b;
  const s_ = L - 0.0894841775 * a - 1.2914855480 * b;
  const l3 = l_ * l_ * l_;
  const m3 = m_ * m_ * m_;
  const s3 = s_ * s_ * s_;
  out.setRGB(
    clamp01(+4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3),
    clamp01(-1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3),
    clamp01(-0.0041960863 * l3 - 0.7034186147 * m3 + 1.7076147010 * s3)
  );
  return out;
}

export function createDepthHazeCurtains(parentGroup, specs) {
  const hazeTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 0.86)'],
    [0.52, 'rgba(255, 255, 255, 0.34)'],
    [1.0, 'rgba(255, 255, 255, 0.0)'],
  ], 256);
  const layers = [];
  for (const hs of specs) {
    const hMat = new THREE.MeshBasicMaterial({
      map: hazeTex,
      color: hs.color || 0x102038,
      transparent: true,
      opacity: hs.baseAlpha,
      blending: THREE.NormalBlending,
      depthWrite: false,
      fog: false,
    });
    const hPlane = new THREE.Mesh(new THREE.PlaneGeometry(hs.w, hs.h), hMat);
    hPlane.position.set(0, hs.y, hs.z);
    parentGroup.add(hPlane);
    layers.push({ mesh: hPlane, mat: hMat, baseAlpha: hs.baseAlpha });
  }
  return layers;
}

export function createWorldLightingDriver(presets, { scene, sky = null, hazeLayers = [], floorMat = null }) {
  const cTop = new THREE.Color();
  const cMid = new THREE.Color();
  const cLow = new THREE.Color();
  const cFog = new THREE.Color();
  const cPrimary = new THREE.Color();
  const cSecondary = new THREE.Color();
  const cAccent = new THREE.Color();
  const cPillarPrimary = new THREE.Color();
  const cPillarSecondary = new THREE.Color();
  const cPillarAccent = new THREE.Color();
  const cHemiSky = new THREE.Color();
  const cHemiGnd = new THREE.Color();
  const cKey = new THREE.Color();
  const cRim = new THREE.Color();
  const cFill = new THREE.Color();
  const cLift = new THREE.Color();
  const vKeyPos = new THREE.Vector3();
  const vRimPos = new THREE.Vector3();

  return {
    apply({ worldState = null, worldSpec = null, showActor = true, lights = null, renderer = null }) {
      const ws = worldState || {
        prevLighting: 'establish_cool',
        curLighting: 'establish_cool',
        blend: 1.0,
        pillarBlend: 1.0,
        atmosphere: 0.9,
        depthMotion: 0.95,
        skySafeDim: 0.72,
      };
      const dSpec = (worldSpec && worldSpec.depth) ? worldSpec.depth : {};
      const nearInt = Math.max(0.0, Math.min(2.0, Number(dSpec.near_intensity ?? 1.0)));
      const midInt = Math.max(0.0, Math.min(2.0, Number(dSpec.mid_intensity ?? 1.0)));
      const farInt = Math.max(0.0, Math.min(2.0, Number(dSpec.far_intensity ?? 1.0)));
      const fogStr = Math.max(0.2, Math.min(2.0, Number(dSpec.fog_strength ?? 1.0)));
      const rimGain = Math.max(0.0, Math.min(2.0, Number(dSpec.rim_highlight ?? 1.0)));
      const floorReflGain = Math.max(0.0, Math.min(2.0, Number(dSpec.floor_reflection ?? 1.0)));
      const shadowLift = Math.max(0.0, Math.min(0.28, Number(dSpec.shadow_lift ?? 0.08)));

      const pA = presets[ws.prevLighting] || presets.establish_cool;
      const pB = presets[ws.curLighting] || presets.establish_cool;
      const k = clamp01(ws.blend ?? 1.0);
      const kp = clamp01(ws.pillarBlend ?? k);
      const atm = Math.max(0.2, Math.min(1.6, Number(ws.atmosphere ?? 0.95)));
      const depthM = Math.max(0.4, Math.min(1.6, Number(ws.depthMotion ?? 1.0)));
      const skyDim = clamp01(ws.skySafeDim ?? 0.0);

      lerpColorOklch(cTop, pA.skyTop, pB.skyTop, k);
      lerpColorOklch(cMid, pA.skyMid, pB.skyMid, k);
      lerpColorOklch(cLow, pA.skyLow, pB.skyLow, k);
      lerpColorOklch(cFog, pA.fog, pB.fog, k);
      lerpColorOklch(cPrimary, pA.primary, pB.primary, k);
      lerpColorOklch(cSecondary, pA.secondary, pB.secondary, k);
      lerpColorOklch(cAccent, pA.accent || pA.secondary, pB.accent || pB.secondary, k);
      lerpColorOklch(cPillarPrimary, pA.primary, pB.primary, kp);
      lerpColorOklch(cPillarSecondary, pA.secondary, pB.secondary, kp);
      lerpColorOklch(cPillarAccent, pA.accent || pA.secondary, pB.accent || pB.secondary, kp);

      cLift.copy(cMid).multiplyScalar(shadowLift * 0.95);
      cTop.add(cLift);
      cFog.add(cLift);

      if (sky && sky.uniforms) {
        sky.uniforms.uTop.value.copy(cTop);
        sky.uniforms.uMid.value.copy(cMid);
        sky.uniforms.uLow.value.copy(cLow);
        if (sky.uniforms.uSkySafeDim) sky.uniforms.uSkySafeDim.value = skyDim;
      }
      if (scene.fog) {
        scene.fog.color.copy(cFog);
        scene.fog.density = lerpNum(pA.fogDensity, pB.fogDensity, k) * atm * fogStr;
      }
      if (floorMat) {
        floorMat.emissive.copy(cFog).lerp(cMid, 0.28);
        floorMat.emissiveIntensity = 0.28 + shadowLift * 3.0;
      }
      for (let i = 0; i < hazeLayers.length; i++) {
        const hl = hazeLayers[i];
        hl.mat.color.copy(cFog).lerp(cLow, 0.42);
        hl.mat.opacity = clamp01(hl.baseAlpha * atm * fogStr * (0.75 + 0.25 * farInt));
      }
      if (lights) {
        if (lights.hemi) {
          lerpColorOklch(cHemiSky, pA.hemiSky, pB.hemiSky, k);
          lerpColorOklch(cHemiGnd, pA.hemiGround, pB.hemiGround, k);
          cHemiGnd.add(cLift);
          lights.hemi.color.copy(cHemiSky);
          lights.hemi.groundColor.copy(cHemiGnd);
          lights.hemi.intensity = lerpNum(pA.hemiInt, pB.hemiInt, k) * (1.0 + shadowLift * 1.3);
        }
        if (lights.keyLight) {
          lerpColorOklch(cKey, pA.keyColor, pB.keyColor, k);
          vKeyPos.copy(pA.keyPos).lerp(pB.keyPos, k);
          lights.keyLight.color.copy(cKey);
          lights.keyLight.intensity = lerpNum(pA.keyInt, pB.keyInt, k);
          lights.keyLight.position.copy(vKeyPos);
        }
        if (lights.moonRim) {
          lerpColorOklch(cRim, pA.rimColor, pB.rimColor, k);
          vRimPos.copy(pA.rimPos).lerp(pB.rimPos, k);
          lights.moonRim.color.copy(cRim);
          lights.moonRim.intensity = lerpNum(pA.rimInt, pB.rimInt, k) * rimGain;
          lights.moonRim.position.copy(vRimPos);
        }
        if (lights.warmFill) {
          lerpColorOklch(cFill, pA.fillColor, pB.fillColor, k);
          lights.warmFill.color.copy(cFill);
          const baseFill = lerpNum(pA.fillInt, pB.fillInt, k);
          lights.warmFill.intensity = showActor ? Math.max(lights.warmFill.intensity || 0.25, baseFill) : baseFill;
        }
      }
      if (renderer) {
        renderer.toneMappingExposure = lerpNum(pA.exposure, pB.exposure, k);
      }

      return {
        pA, pB, k, kp, atm, depthM, skyDim,
        nearInt, midInt, farInt, fogStr, rimGain, floorReflGain, shadowLift,
        cTop, cMid, cLow, cFog, cPrimary, cSecondary, cAccent,
        cPillarPrimary, cPillarSecondary, cPillarAccent, cLift,
      };
    },
  };
}

export function createQuantumVaultStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  const baseP = QUANTUM_LIGHTING_PRESETS.establish_cool;
  scene.fog = new THREE.FogExp2(baseP.fog.getHex(), baseP.fogDensity);

  // Explicit 3-tier spatial depth hierarchy: farGroup -> midGroup -> nearGroup
  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // ==================== FAR LAYER (z = -14.5 .. -32.0) ====================
  // 1. Deep-space sky dome with sky-stage readability protection & anti-dead-black shadow floor
  const sky = createSkyBackdrop(baseP.skyTop.getHex(), baseP.skyMid.getHex(), baseP.skyLow.getHex());
  farGroup.add(sky.mesh);

  // 2. Crisp distant quantum starfield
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
    opacity: 0.76,
    depthWrite: false,
    fog: false,
  });
  farGroup.add(new THREE.Points(starGeo, starMat));

  // 3. Distant 3D Volumetric Gyroscopic Quantum Core (shaded Fresnel inner body + lattice + rings)
  const vaultCoreGroup = new THREE.Group();
  vaultCoreGroup.position.set(0, 2.95, -16.2);

  // True 3D Fresnel-lit faceted obsidian inner core so the distant centerpiece reads as solid 3D volume, not a 2D wireframe
  const coreShellUniforms = {
    uBaseColor: { value: new THREE.Color(0x0c1b36) },
    uRimColor: { value: new THREE.Color(0x38bdf8) },
    uRimStrength: { value: 0.95 },
    uOpacity: { value: 0.88 },
  };
  const coreShellMat = new THREE.ShaderMaterial({
    uniforms: coreShellUniforms,
    transparent: true,
    vertexShader: `
      varying vec3 vNormalV;
      varying vec3 vViewPos;
      void main() {
        vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
        vViewPos = -mvPos.xyz;
        vNormalV = normalize(normalMatrix * normal);
        gl_Position = projectionMatrix * mvPos;
      }
    `,
    fragmentShader: `
      uniform vec3 uBaseColor;
      uniform vec3 uRimColor;
      uniform float uRimStrength;
      uniform float uOpacity;
      varying vec3 vNormalV;
      varying vec3 vViewPos;
      void main() {
        vec3 N = normalize(vNormalV);
        vec3 V = normalize(vViewPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        float fresnel = pow(max(0.0, 1.0 - ndv), 2.3) * uRimStrength;
        float topLight = 0.35 + 0.65 * clamp(N.y * 0.5 + 0.5, 0.0, 1.0);
        vec3 col = uBaseColor * topLight + uRimColor * fresnel * 0.85;
        gl_FragColor = vec4(col, uOpacity);
        #include <colorspace_fragment>
      }
    `,
  });
  const coreSolidMesh = new THREE.Mesh(new THREE.IcosahedronGeometry(2.15, 1), coreShellMat);

  const outerRingMat = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.38 });
  const outerRing = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(3.30, 1)),
    outerRingMat
  );
  const innerGoldMat = new THREE.LineBasicMaterial({ color: 0xffd166, transparent: true, opacity: 0.72 });
  const innerGold = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.OctahedronGeometry(1.55, 0)),
    innerGoldMat
  );
  const gyroMatA = new THREE.MeshStandardMaterial({
    color: 0x16294a,
    emissive: 0x38bdf8,
    emissiveIntensity: 0.75,
    roughness: 0.28,
    metalness: 0.82,
    transparent: true,
    opacity: 0.78,
  });
  const gyroRingA = new THREE.Mesh(new THREE.TorusGeometry(3.92, 0.048, 12, 64), gyroMatA);
  const gyroMatB = new THREE.MeshStandardMaterial({
    color: 0x2a2438,
    emissive: 0xffd166,
    emissiveIntensity: 0.82,
    roughness: 0.25,
    metalness: 0.85,
    transparent: true,
    opacity: 0.82,
  });
  const gyroRingB = new THREE.Mesh(new THREE.TorusGeometry(2.72, 0.038, 12, 56), gyroMatB);
  gyroRingB.rotation.x = Math.PI * 0.35;

  const coreGlowMat = new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 226, 155, 0.62)'],
      [0.35, 'rgba(56, 189, 248, 0.28)'],
      [1.0, 'rgba(10, 30, 75, 0.0)'],
    ]),
    transparent: true,
    opacity: 0.56,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    fog: false,
  });
  const coreGlow = new THREE.Sprite(coreGlowMat);
  coreGlow.scale.set(7.4, 7.4, 1);
  vaultCoreGroup.add(coreSolidMesh, outerRing, innerGold, gyroRingA, gyroRingB, coreGlow);
  farGroup.add(vaultCoreGroup);

  // 4. Layered Atmospheric Depth Haze Curtains (aerial perspective & subtle DOF separation across Z)
  const hazeLayers = [];
  const hazeSpecs = [
    { z: -7.8, w: 18, h: 11, y: 3.4, baseAlpha: 0.14 },
    { z: -13.6, w: 26, h: 15, y: 3.8, baseAlpha: 0.20 },
    { z: -20.8, w: 38, h: 20, y: 4.4, baseAlpha: 0.26 },
  ];
  const hazeTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 0.90)'],
    [0.52, 'rgba(255, 255, 255, 0.38)'],
    [1.0, 'rgba(255, 255, 255, 0.0)'],
  ], 256);
  for (const hs of hazeSpecs) {
    const hMat = new THREE.MeshBasicMaterial({
      map: hazeTex,
      color: 0x163864,
      transparent: true,
      opacity: hs.baseAlpha,
      blending: THREE.NormalBlending,
      depthWrite: false,
      fog: false,
    });
    const hPlane = new THREE.Mesh(new THREE.PlaneGeometry(hs.w, hs.h), hMat);
    hPlane.position.set(0, hs.y, hs.z);
    farGroup.add(hPlane);
    hazeLayers.push({ mesh: hPlane, mat: hMat, baseAlpha: hs.baseAlpha });
  }

  // ==================== MID LAYER (z = -2.8 .. -23.6) ====================
  // 5. Architectural 3D Quantum Cathedral Arches (lifted metallic body + specular rim highlights + floor sheen)
  const archGroup = new THREE.Group();
  const archBodyMat = new THREE.MeshStandardMaterial({
    color: 0x182744,
    emissive: 0x091428,
    emissiveIntensity: 0.45,
    roughness: 0.30,
    metalness: 0.72,
    envMapIntensity: 1.05,
  });
  const archBevelMat = new THREE.MeshStandardMaterial({
    color: 0x2b436e,
    emissive: 0x18345c,
    emissiveIntensity: 0.55,
    roughness: 0.22,
    metalness: 0.85,
    envMapIntensity: 1.25,
  });
  const archTrimMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8,
    transparent: true,
    opacity: 0.62,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const archFloorReflTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 0.55)'],
    [0.45, 'rgba(255, 255, 255, 0.18)'],
    [1.0, 'rgba(255, 255, 255, 0.0)'],
  ], 128);
  const archFloorReflMat = new THREE.MeshBasicMaterial({
    map: archFloorReflTex,
    color: 0x38bdf8,
    transparent: true,
    opacity: 0.30,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  const archDepths = [-2.8, -6.2, -10.0, -14.2, -18.8, -23.6];
  const archPortals = [];
  for (let i = 0; i < archDepths.length; i++) {
    const az = archDepths[i];
    const k = i / (archDepths.length - 1);
    const halfW = lerpNum(2.45, 4.95, k);
    const archH = lerpNum(5.9, 9.6, k);
    const colW = lerpNum(0.24, 0.44, k);
    const colD = lerpNum(0.34, 0.58, k);
    const portal = new THREE.Group();
    portal.position.set(0, 0, az);

    // Left & right monolithic columns
    const colGeo = new THREE.BoxGeometry(colW, archH, colD);
    const leftCol = new THREE.Mesh(colGeo, archBodyMat);
    leftCol.position.set(-halfW, archH * 0.5, 0);
    leftCol.rotation.z = -0.055;
    const rightCol = new THREE.Mesh(colGeo, archBodyMat);
    rightCol.position.set(halfW, archH * 0.5, 0);
    rightCol.rotation.z = 0.055;

    // Chamfered metallic inner specular highlight ribs (catches directional rim light)
    const bevelGeo = new THREE.BoxGeometry(colW * 0.24, archH * 0.96, colD * 0.36);
    const bevelL = new THREE.Mesh(bevelGeo, archBevelMat);
    bevelL.position.set(-halfW + colW * 0.44, archH * 0.49, colD * 0.36);
    bevelL.rotation.z = -0.055;
    const bevelR = new THREE.Mesh(bevelGeo, archBevelMat);
    bevelR.position.set(halfW - colW * 0.44, archH * 0.49, colD * 0.36);
    bevelR.rotation.z = 0.055;

    // Overhead bridge lintel beam
    const topW = halfW * 2.0 - archH * 0.09;
    const lintel = new THREE.Mesh(new THREE.BoxGeometry(topW + colW, colW * 0.9, colD), archBodyMat);
    lintel.position.set(0, archH, 0);

    // Inner glowing architectural edge trim strips
    const stripGeo = new THREE.BoxGeometry(0.038, archH * 0.94, 0.04);
    const stripL = new THREE.Mesh(stripGeo, archTrimMat);
    stripL.position.set(-halfW + colW * 0.58, archH * 0.48, colD * 0.52);
    stripL.rotation.z = -0.055;
    const stripR = new THREE.Mesh(stripGeo, archTrimMat);
    stripR.position.set(halfW - colW * 0.58, archH * 0.48, colD * 0.52);
    stripR.rotation.z = 0.055;
    const stripTop = new THREE.Mesh(new THREE.BoxGeometry(topW * 0.92, 0.038, 0.04), archTrimMat);
    stripTop.position.set(0, archH - colW * 0.48, colD * 0.52);

    // Subtle reflected light pool on obsidian floor at each column base
    const reflL = new THREE.Mesh(new THREE.PlaneGeometry(1.15, 2.2), archFloorReflMat);
    reflL.rotation.x = -Math.PI * 0.5;
    reflL.position.set(-halfW + 0.18, 0.008, 0.45);
    const reflR = new THREE.Mesh(new THREE.PlaneGeometry(1.15, 2.2), archFloorReflMat);
    reflR.rotation.x = -Math.PI * 0.5;
    reflR.position.set(halfW - 0.18, 0.008, 0.45);

    portal.add(leftCol, rightCol, bevelL, bevelR, lintel, stripL, stripR, stripTop, reflL, reflR);
    archGroup.add(portal);
    archPortals.push({ portal, baseZ: az, parallax: lerpNum(0.50, 0.14, k) });
  }
  midGroup.add(archGroup);

  // 6. True 3D Crossed-Plane Volumetric Light Pillars + Crystals + Elongated Floor Reflections
  const pillarMatShader = (hex, depthFade) => new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uColor: { value: new THREE.Color(hex) },
      uTime: { value: 0.0 },
      uGain: { value: 0.34 },
      uSkyDim: { value: 0.0 },
      uDepthFade: { value: depthFade },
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
      uniform float uGain;
      uniform float uSkyDim;
      uniform float uDepthFade;
      varying vec2 vUv;
      void main() {
        float h = pow(max(0.0, sin(vUv.x * 3.14159265)), 2.1);
        float v = smoothstep(0.0, 0.14, vUv.y) * smoothstep(1.0, 0.20, vUv.y);
        float scan = 0.80 + 0.20 * sin(vUv.y * 16.0 - uTime * 2.1);
        float skyBand = smoothstep(0.32, 0.54, vUv.y) * smoothstep(0.95, 0.72, vUv.y);
        float safeMask = 1.0 - skyBand * clamp(uSkyDim, 0.0, 1.0) * 0.45;
        gl_FragColor = vec4(uColor, h * v * scan * uGain * safeMask * uDepthFade);
      }
    `,
  });

  const pillarGroup = new THREE.Group();
  const pillars = [];
  const pillarCoords = [
    [-2.5, -3.2, 0], [2.5, -3.2, 1],
    [-3.8, -6.5, 1], [3.8, -6.5, 0],
    [-5.2, -10.5, 0], [5.2, -10.5, 1],
    [-1.85, -8.8, 1], [1.85, -8.8, 0],
  ];
  const pillarReflTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 0.58)'],
    [0.45, 'rgba(255, 255, 255, 0.20)'],
    [1.0, 'rgba(255, 255, 255, 0.0)'],
  ], 128);
  for (let i = 0; i < pillarCoords.length; i++) {
    const [px, pz, slot] = pillarCoords[i];
    const initHex = slot === 0 ? 0x38bdf8 : 0xffd166;
    // Distance attenuation so distant pillars feel naturally deeper in fog
    const depthFade = lerpNum(1.0, 0.58, clamp01((-pz - 3.0) / 9.0));
    const pMat = pillarMatShader(initHex, depthFade);
    const beamGeo = new THREE.PlaneGeometry(0.60, 7.8);
    const beamA = new THREE.Mesh(beamGeo, pMat);
    beamA.position.set(px, 3.9, pz);
    const beamB = new THREE.Mesh(beamGeo, pMat);
    beamB.position.set(px, 3.9, pz);
    beamB.rotation.y = Math.PI * 0.5;
    pillarGroup.add(beamA, beamB);

    const crystalMat = new THREE.LineBasicMaterial({ color: initHex, transparent: true, opacity: 0.85 * depthFade });
    const crystal = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.OctahedronGeometry(0.28, 0)),
      crystalMat
    );
    crystal.position.set(px, 1.85 + (i % 3) * 0.55, pz);
    pillarGroup.add(crystal);

    const ringMat = new THREE.MeshBasicMaterial({
      color: initHex,
      transparent: true,
      opacity: 0.46 * depthFade,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const baseRing = new THREE.Mesh(new THREE.RingGeometry(0.26, 0.37, 24), ringMat);
    baseRing.rotation.x = -Math.PI * 0.5;
    baseRing.position.set(px, 0.009, pz);
    pillarGroup.add(baseRing);

    // Soft elongated specular reflection streak on obsidian floor under each pillar
    const reflMat = new THREE.MeshBasicMaterial({
      map: pillarReflTex,
      color: initHex,
      transparent: true,
      opacity: 0.34 * depthFade,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const floorRefl = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 3.6), reflMat);
    floorRefl.rotation.x = -Math.PI * 0.5;
    floorRefl.position.set(px, 0.006, pz + 1.35);
    pillarGroup.add(floorRefl);

    pillars.push({
      beamA, beamB, crystal, crystalMat, ringMat, reflMat, pMat, slot, depthFade, baseY: crystal.position.y, ph: i * 1.1,
    });
  }
  midGroup.add(pillarGroup);

  // 7. High-Reflectance Mirrored Obsidian Glass Floor + Perspective Depth Energy Rails
  const { map: floorMap, roughnessMap: floorRough } = makeQuantumFloorTextures();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    roughnessMap: floorRough,
    color: 0xdceaff,
    emissive: 0x0b162a,
    emissiveIntensity: 0.48,
    roughness: 0.18,
    metalness: 0.64,
    envMapIntensity: 1.18,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 36), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  midGroup.add(floor);

  const railUniforms = {
    uColor: { value: new THREE.Color(0x38bdf8) },
    uTime: { value: 0.0 },
    uGain: { value: 0.52 },
  };
  const railMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: railUniforms,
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
      uniform float uGain;
      varying vec2 vUv;
      void main() {
        float across = pow(max(0.0, sin(vUv.x * 3.14159265)), 2.0);
        float pulse = 0.48 + 0.52 * pow(0.5 + 0.5 * sin(vUv.y * 24.0 - uTime * 2.8), 3.0);
        float fade = smoothstep(0.0, 0.12, vUv.y) * smoothstep(1.0, 0.10, vUv.y);
        gl_FragColor = vec4(uColor, across * pulse * fade * uGain);
      }
    `,
  });
  const railGroup = new THREE.Group();
  for (const rxPos of [-1.45, 1.45, -2.85, 2.85]) {
    const rail = new THREE.Mesh(new THREE.PlaneGeometry(0.12, 28.0), railMat);
    rail.rotation.x = -Math.PI * 0.5;
    rail.position.set(rxPos, 0.011, -10.5);
    railGroup.add(rail);
  }
  midGroup.add(railGroup);

  // Subtle ambient corridor reflection sheen along central floor axis
  const floorSheenMat = new THREE.MeshBasicMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 255, 255, 0.34)'],
      [0.45, 'rgba(255, 255, 255, 0.14)'],
      [1.0, 'rgba(255, 255, 255, 0.0)'],
    ], 256),
    color: 0x38bdf8,
    transparent: true,
    opacity: 0.28,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const floorSheen = new THREE.Mesh(new THREE.PlaneGeometry(6.2, 22.0), floorSheenMat);
  floorSheen.rotation.x = -Math.PI * 0.5;
  floorSheen.position.set(0, 0.005, -7.8);
  midGroup.add(floorSheen);

  // Dual cyan-gold reflection halo under robot (automatically hidden in background_only mode!)
  const robotFloorGlowMat = new THREE.MeshBasicMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(56, 189, 248, 0.44)'],
      [0.42, 'rgba(255, 209, 102, 0.18)'],
      [1.0, 'rgba(8, 24, 60, 0.0)'],
    ]),
    color: 0xffffff,
    transparent: true,
    opacity: 0.82,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const robotFloorGlow = new THREE.Mesh(new THREE.PlaneGeometry(1.6, 2.7), robotFloorGlowMat);
  robotFloorGlow.rotation.x = -Math.PI * 0.5;
  robotFloorGlow.position.set(0, 0.007, 0.35);
  midGroup.add(robotFloorGlow);

  // ==================== NEAR LAYER (z = +0.8 .. -1.6) ====================
  // 8. Foreground Depth-Parallax Floating Obsidian Prisms with rim-lit edge highlights
  const shardGroup = new THREE.Group();
  const shardBodyMat = new THREE.MeshStandardMaterial({
    color: 0x162645,
    emissive: 0x0a162c,
    emissiveIntensity: 0.52,
    roughness: 0.24,
    metalness: 0.84,
    envMapIntensity: 1.25,
  });
  const shardEdgeMat = new THREE.LineBasicMaterial({
    color: 0x38bdf8,
    transparent: true,
    opacity: 0.72,
  });
  const shardSpecs = [
    [-2.25, 1.15, 0.65, 0.24],
    [2.30, 1.45, 0.45, 0.22],
    [-2.55, 2.65, -0.55, 0.28],
    [2.60, 2.45, -0.70, 0.26],
    [-2.05, 0.72, -1.35, 0.20],
    [2.10, 0.88, -1.45, 0.21],
  ];
  const shards = [];
  for (let i = 0; i < shardSpecs.length; i++) {
    const [sx, sy, sz, sc] = shardSpecs[i];
    const g = new THREE.Group();
    const geo = new THREE.OctahedronGeometry(sc, 0);
    const body = new THREE.Mesh(geo, shardBodyMat);
    body.scale.set(0.7, 1.45, 0.7);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geo), shardEdgeMat);
    edges.scale.set(0.71, 1.46, 0.71);
    g.add(body, edges);
    g.position.set(sx, sy, sz);
    shardGroup.add(g);
    shards.push({ g, bx: sx, by: sy, bz: sz, ph: i * 1.37 });
  }
  nearGroup.add(shardGroup);

  // 9. Rising Quantum Photons across depth corridor
  const pRng = mulberry32(991);
  const pCount = 56;
  const pPos = new Float32Array(pCount * 3);
  const pBase = [];
  for (let i = 0; i < pCount; i++) {
    const bx = (pRng() - 0.5) * 10.5;
    const by = pRng() * 5.6;
    const bz = -1.0 - pRng() * 11.5;
    pBase.push({ bx, by, bz, sp: 0.35 + pRng() * 0.55 });
    pPos[i * 3] = bx; pPos[i * 3 + 1] = by; pPos[i * 3 + 2] = bz;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
  const photonMat = new THREE.PointsMaterial({
    size: 0.13,
    color: 0xffffff,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 240, 190, 1.0)'],
      [0.5, 'rgba(130, 215, 255, 0.58)'],
      [1.0, 'rgba(0,0,0,0)'],
    ], 64),
    transparent: true,
    opacity: 0.85,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const photons = new THREE.Points(pGeo, photonMat);
  midGroup.add(photons);

  // 10. Real 3D Dynamic Accent PointLights illuminating arches, floor & optional actor
  const lightPrimary = new THREE.PointLight(0x38bdf8, 3.4, 13.5, 1.40);
  lightPrimary.position.set(-2.3, 2.5, 1.2);
  const lightSecondary = new THREE.PointLight(0xffd166, 3.0, 13.5, 1.40);
  lightSecondary.position.set(2.4, 2.8, 0.8);
  scene.add(lightPrimary, lightSecondary);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 214, 110, 0.36)', 'rgba(255, 196, 85, 0.16)', 'rgba(255, 214, 110, 0.24)'],
    ['rgba(56, 189, 248, 0.36)', 'rgba(30, 150, 235, 0.15)', 'rgba(56, 189, 248, 0.24)'],
    4096
  );

  // Reusable scratch Colors & Vectors (zero per-frame GC churn)
  const cTop = new THREE.Color();
  const cMid = new THREE.Color();
  const cLow = new THREE.Color();
  const cFog = new THREE.Color();
  const cPrimary = new THREE.Color();
  const cSecondary = new THREE.Color();
  const cPillarPrimary = new THREE.Color();
  const cPillarSecondary = new THREE.Color();
  const cArchTrim = new THREE.Color();
  const cHemiSky = new THREE.Color();
  const cHemiGnd = new THREE.Color();
  const cKey = new THREE.Color();
  const cRim = new THREE.Color();
  const cFill = new THREE.Color();
  const cLift = new THREE.Color();
  const vKeyPos = new THREE.Vector3();
  const vRimPos = new THREE.Vector3();

  function update({
    t,
    cx = 0,
    rx = 0,
    mouth = 0,
    showActor = true,
    bokehStrength = 0.0,
    worldState = null,
    worldSpec = null,
    lights = null,
    renderer = null,
  }) {
    const ws = worldState || {
      prevLighting: 'establish_cool',
      curLighting: 'establish_cool',
      blend: 1.0,
      pillarBlend: 1.0,
      atmosphere: 0.9,
      depthMotion: 0.95,
      skySafeDim: 0.72,
    };
    const dSpec = (worldSpec && worldSpec.depth) ? worldSpec.depth : {};
    const nearInt = Math.max(0.0, Math.min(2.0, Number(dSpec.near_intensity ?? 1.0)));
    const midInt = Math.max(0.0, Math.min(2.0, Number(dSpec.mid_intensity ?? 1.0)));
    const farInt = Math.max(0.0, Math.min(2.0, Number(dSpec.far_intensity ?? 1.0)));
    const fogStr = Math.max(0.2, Math.min(2.0, Number(dSpec.fog_strength ?? 1.0)));
    const rimGain = Math.max(0.0, Math.min(2.0, Number(dSpec.rim_highlight ?? 1.0)));
    const floorReflGain = Math.max(0.0, Math.min(2.0, Number(dSpec.floor_reflection ?? 1.0)));
    const shadowLift = Math.max(0.0, Math.min(0.28, Number(dSpec.shadow_lift ?? 0.08)));

    const pA = QUANTUM_LIGHTING_PRESETS[ws.prevLighting] || QUANTUM_LIGHTING_PRESETS.establish_cool;
    const pB = QUANTUM_LIGHTING_PRESETS[ws.curLighting] || QUANTUM_LIGHTING_PRESETS.establish_cool;
    const k = clamp01(ws.blend ?? 1.0);
    const kp = clamp01(ws.pillarBlend ?? k);
    const atm = Math.max(0.2, Math.min(1.6, Number(ws.atmosphere ?? 0.95)));
    const depthM = Math.max(0.4, Math.min(1.6, Number(ws.depthMotion ?? 1.0)));
    const skyDim = clamp01(ws.skySafeDim ?? 0.0);

    // 1. Interpolate 4-state sky, fog & accent color system in perceptual Oklch space
    lerpColorOklch(cTop, pA.skyTop, pB.skyTop, k);
    lerpColorOklch(cMid, pA.skyMid, pB.skyMid, k);
    lerpColorOklch(cLow, pA.skyLow, pB.skyLow, k);
    lerpColorOklch(cFog, pA.fog, pB.fog, k);
    lerpColorOklch(cPrimary, pA.primary, pB.primary, k);
    lerpColorOklch(cSecondary, pA.secondary, pB.secondary, k);
    lerpColorOklch(cPillarPrimary, pA.primary, pB.primary, kp);
    lerpColorOklch(cPillarSecondary, pA.secondary, pB.secondary, kp);
    lerpColorOklch(cArchTrim, pA.archTrim, pB.archTrim, kp);

    // Gentle shadow lift prevents crushed dead-black patches while keeping deep contrast
    cLift.copy(cMid).multiplyScalar(shadowLift * 0.95);
    cTop.add(cLift);
    cFog.add(cLift);

    sky.uniforms.uTop.value.copy(cTop);
    sky.uniforms.uMid.value.copy(cMid);
    sky.uniforms.uLow.value.copy(cLow);
    sky.uniforms.uSkySafeDim.value = skyDim;

    if (scene.fog) {
      scene.fog.color.copy(cFog);
      scene.fog.density = lerpNum(pA.fogDensity, pB.fogDensity, k) * atm * fogStr;
    }

    // 2. Sync global 3-point lighting + tone exposure with background world state
    if (lights) {
      if (lights.hemi) {
        lerpColorOklch(cHemiSky, pA.hemiSky, pB.hemiSky, k);
        lerpColorOklch(cHemiGnd, pA.hemiGround, pB.hemiGround, k);
        cHemiGnd.add(cLift);
        lights.hemi.color.copy(cHemiSky);
        lights.hemi.groundColor.copy(cHemiGnd);
        lights.hemi.intensity = lerpNum(pA.hemiInt, pB.hemiInt, k) * (1.0 + shadowLift * 1.4);
      }
      if (lights.keyLight) {
        lerpColorOklch(cKey, pA.keyColor, pB.keyColor, k);
        vKeyPos.copy(pA.keyPos).lerp(pB.keyPos, k);
        lights.keyLight.color.copy(cKey);
        lights.keyLight.intensity = lerpNum(pA.keyInt, pB.keyInt, k);
        lights.keyLight.position.copy(vKeyPos);
      }
      if (lights.moonRim) {
        lerpColorOklch(cRim, pA.rimColor, pB.rimColor, k);
        vRimPos.copy(pA.rimPos).lerp(pB.rimPos, k);
        lights.moonRim.color.copy(cRim);
        lights.moonRim.intensity = lerpNum(pA.rimInt, pB.rimInt, k) * rimGain;
        lights.moonRim.position.copy(vRimPos);
      }
      if (lights.warmFill) {
        lerpColorOklch(cFill, pA.fillColor, pB.fillColor, k);
        lights.warmFill.color.copy(cFill);
        const baseFill = lerpNum(pA.fillInt, pB.fillInt, k);
        lights.warmFill.intensity = showActor ? Math.max(lights.warmFill.intensity || 0.25, baseFill) : baseFill;
      }
    }
    if (renderer) {
      renderer.toneMappingExposure = lerpNum(pA.exposure, pB.exposure, k);
    }

    // 3. Stage accent PointLights breathe smoothly across corridor
    const lightPulse = 0.94 + 0.06 * Math.sin(t * 1.65) + (showActor ? 0.14 * mouth : 0.0);
    lightPrimary.color.copy(cPillarPrimary);
    lightPrimary.intensity = 3.4 * lightPulse * (0.85 + 0.20 * atm);
    lightPrimary.position.set(-2.3 + Math.sin(t * 0.35) * 0.35, 2.55, 1.2 + Math.cos(t * 0.35) * 0.25);

    lightSecondary.color.copy(cPillarSecondary);
    lightSecondary.intensity = 3.1 * lightPulse * (0.85 + 0.20 * atm);
    lightSecondary.position.set(2.4 + Math.cos(t * 0.32) * 0.35, 2.80, 0.8 + Math.sin(t * 0.32) * 0.25);

    // 4. FAR LAYER: 3D Fresnel Core + Gyroscopic Rings + Layered Depth Haze Curtains
    farGroup.visible = farInt > 0.01;
    const rotRate = depthM;
    vaultCoreGroup.visible = farInt > 0.01;
    vaultCoreGroup.rotation.y = t * 0.13 * rotRate + cx * 0.05;
    vaultCoreGroup.rotation.x = Math.sin(t * 0.20 * rotRate) * 0.14;
    innerGold.rotation.y = -t * 0.30 * rotRate;
    innerGold.rotation.z = t * 0.18 * rotRate;
    gyroRingA.rotation.x = Math.PI * 0.22 + t * 0.20 * rotRate;
    gyroRingA.rotation.y = t * 0.15 * rotRate;
    gyroRingB.rotation.z = -t * 0.25 * rotRate;

    coreShellUniforms.uBaseColor.value.copy(cMid).multiplyScalar(0.60).add(cLift);
    coreShellUniforms.uRimColor.value.copy(cPrimary);
    coreShellUniforms.uRimStrength.value = 0.88 * rimGain * farInt * (1.0 - 0.34 * skyDim);
    outerRingMat.color.copy(cPrimary);
    outerRingMat.opacity = 0.34 * farInt * (1.0 - 0.25 * skyDim);
    innerGoldMat.color.copy(cSecondary);
    innerGoldMat.opacity = 0.68 * farInt * (1.0 - 0.25 * skyDim);
    gyroMatA.emissive.copy(cPrimary);
    gyroMatA.emissiveIntensity = 0.68 * rimGain * farInt * (1.0 - 0.36 * skyDim);
    gyroMatB.emissive.copy(cSecondary);
    gyroMatB.emissiveIntensity = 0.72 * rimGain * farInt * (1.0 - 0.36 * skyDim);
    coreGlowMat.color.copy(cPrimary).lerp(cSecondary, 0.45);
    coreGlowMat.opacity = lerpNum(pA.coreOpacity, pB.coreOpacity, k) * farInt * (1.0 - 0.48 * skyDim);

    for (let i = 0; i < hazeLayers.length; i++) {
      const hl = hazeLayers[i];
      hl.mat.color.copy(cFog).lerp(cLow, 0.42);
      hl.mat.opacity = clamp01(hl.baseAlpha * atm * fogStr * (0.75 + 0.25 * farInt));
    }

    // 5. MID LAYER: Lifted Cathedral Arches + Specular Bevels + Crossed 3D Light Pillars + Floor Reflections
    midGroup.visible = midInt > 0.01;
    archBodyMat.emissive.copy(cFog).lerp(cMid, 0.35);
    archBodyMat.emissiveIntensity = 0.32 + shadowLift * 3.0;
    archBevelMat.emissive.copy(cArchTrim).multiplyScalar(0.45);
    archBevelMat.emissiveIntensity = 0.45 * rimGain * midInt;
    archTrimMat.color.copy(cArchTrim);
    archTrimMat.opacity = clamp01((0.46 + 0.16 * atm) * rimGain * midInt * (1.0 - 0.26 * skyDim));
    archFloorReflMat.color.copy(cArchTrim);
    archFloorReflMat.opacity = clamp01(0.28 * floorReflGain * midInt);

    for (let i = 0; i < archPortals.length; i++) {
      const ap = archPortals[i];
      ap.portal.position.x = -cx * ap.parallax * 0.35;
    }

    const pGain = lerpNum(pA.pillarGain, pB.pillarGain, kp) * (0.85 + 0.20 * atm) * midInt;
    pillarGroup.position.x = -((cx * 0.35) % 8.0);
    for (const p of pillars) {
      const col = p.slot === 0 ? cPillarPrimary : cPillarSecondary;
      p.pMat.uniforms.uColor.value.copy(col);
      p.pMat.uniforms.uTime.value = t * depthM;
      p.pMat.uniforms.uGain.value = pGain;
      p.pMat.uniforms.uSkyDim.value = skyDim;
      p.crystalMat.color.copy(col);
      p.ringMat.color.copy(col);
      p.reflMat.color.copy(col);
      p.reflMat.opacity = clamp01(0.32 * floorReflGain * p.depthFade * midInt);
      p.crystal.rotation.y = t * 0.72 * depthM + p.ph;
      p.crystal.position.y = p.baseY + Math.sin(t * 1.35 + p.ph) * 0.14;
    }

    // Floor albedo lift + perspective rails + central corridor reflection sheen
    floorMat.emissive.copy(cFog).lerp(cMid, 0.30);
    floorMat.emissiveIntensity = 0.36 + shadowLift * 3.4;
    floorMap.offset.x = cx * (22 / 80);
    floorRough.offset.x = cx * (16 / 80);
    railUniforms.uColor.value.copy(cPillarPrimary);
    railUniforms.uTime.value = t * depthM;
    railUniforms.uGain.value = lerpNum(pA.railGain, pB.railGain, kp) * floorReflGain * midInt;
    railGroup.position.x = -cx * 0.20;

    floorSheenMat.color.copy(cPillarPrimary).lerp(cPillarSecondary, 0.35);
    floorSheenMat.opacity = clamp01(0.24 * floorReflGain * midInt * (0.8 + 0.2 * atm));

    robotFloorGlow.visible = Boolean(showActor);
    if (showActor) {
      robotFloorGlow.position.x = rx - cx;
      robotFloorGlowMat.color.copy(cPrimary).lerp(new THREE.Color(0xffffff), 0.35);
      robotFloorGlowMat.opacity = 0.62 + 0.24 * mouth;
    }

    // 6. NEAR LAYER: Foreground Depth-Parallax Shards with rim highlights
    nearGroup.visible = nearInt > 0.01;
    shardBodyMat.emissive.copy(cFog).lerp(cMid, 0.45);
    shardBodyMat.emissiveIntensity = 0.38 + shadowLift * 2.8;
    shardEdgeMat.color.copy(cPillarPrimary);
    shardEdgeMat.opacity = clamp01(0.68 * rimGain * nearInt);
    for (let i = 0; i < shards.length; i++) {
      const sh = shards[i];
      sh.g.position.x = sh.bx - cx * 0.52;
      sh.g.position.y = sh.by + Math.sin(t * 0.85 * depthM + sh.ph) * 0.11;
      sh.g.rotation.y = t * 0.40 * depthM + sh.ph;
      sh.g.rotation.x = Math.sin(t * 0.52 + sh.ph) * 0.20;
    }

    // 7. Rising quantum photons
    const arr = pGeo.attributes.position.array;
    for (let i = 0; i < pCount; i++) {
      const b = pBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * 0.72 + i) * 0.11;
      arr[i * 3 + 1] = ((b.by + t * b.sp * depthM) % 5.8);
    }
    pGeo.attributes.position.needsUpdate = true;
    photonMat.color.copy(cPillarSecondary).lerp(cPillarPrimary, 0.5);
    photonMat.opacity = clamp01((0.76 + 0.12 * atm) * midInt * (1.0 - 0.30 * skyDim));

    starMat.opacity = clamp01((0.68 + 0.08 * Math.sin(t * 1.25)) * farInt * (1.0 - 0.25 * skyDim));
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// ============================================================================
// THEME 2: `rainy_metropolis` — Rainy rooftop + neon skyscraper skyline + falling rain + wet floor
// ============================================================================
function makeBuildingFacadePBR(seed = 101, style = 0) {
  const w = 256;
  const h = 512;
  const colC = document.createElement('canvas');
  colC.width = w; colC.height = h;
  const ctx = colC.getContext('2d');

  const emC = document.createElement('canvas');
  emC.width = w; emC.height = h;
  const ectx = emC.getContext('2d');

  const roughC = document.createElement('canvas');
  roughC.width = w; roughC.height = h;
  const rctx = roughC.getContext('2d');

  const bumpC = document.createElement('canvas');
  bumpC.width = w; bumpC.height = h;
  const bctx = bumpC.getContext('2d');

  const rng = mulberry32(seed);

  // Base structural aluminum/concrete spandrel shell (matte, raised in bump)
  const spandrelHex = style % 3 === 0 ? '#11192b' : (style % 3 === 1 ? '#151c2c' : '#101726');
  ctx.fillStyle = spandrelHex;
  ctx.fillRect(0, 0, w, h);
  ectx.fillStyle = '#000000';
  ectx.fillRect(0, 0, w, h);
  rctx.fillStyle = '#c8c8c8'; // matte structural mullions & slabs (~0.78 roughness)
  rctx.fillRect(0, 0, w, h);
  bctx.fillStyle = '#d8d8d8'; // raised structural frames
  bctx.fillRect(0, 0, w, h);

  const cols = style % 2 === 0 ? 8 : 10;
  const rows = style % 2 === 0 ? 22 : 26;
  const cw = w / cols;
  const rh = h / rows;
  const mullionX = style % 2 === 0 ? 3.5 : 2.8;
  const spandrelY = style % 2 === 0 ? 6.5 : 5.2;

  // Mechanical refuge floor rows (dark louvered structural bands every ~8-9 floors)
  const mechRows = new Set([Math.floor(rows * 0.36), Math.floor(rows * 0.72)]);

  for (let r = 0; r < rows; r++) {
    const y0 = r * rh;
    if (mechRows.has(r)) {
      ctx.fillStyle = '#0a0f1c';
      ctx.fillRect(0, y0, w, rh);
      rctx.fillStyle = '#b4b4b4';
      rctx.fillRect(0, y0, w, rh);
      bctx.fillStyle = '#505050';
      for (let ly = y0 + 2; ly < y0 + rh - 2; ly += 4) {
        bctx.fillRect(4, ly, w - 8, 2);
      }
      continue;
    }

    // Realistic office suite clustering: contiguous runs of lit bays on active floors
    const floorActive = rng() > 0.24;
    const floorWarmBias = rng() > 0.42;
    let suiteLit = floorActive && rng() > 0.35;
    let suiteRun = 2 + Math.floor(rng() * 4);

    for (let col = 0; col < cols; col++) {
      if (suiteRun <= 0) {
        suiteLit = floorActive && rng() > 0.44;
        suiteRun = 2 + Math.floor(rng() * 4);
      }
      suiteRun -= 1;

      const x0 = col * cw + mullionX * 0.5;
      const pw = cw - mullionX;
      const py = y0 + spandrelY * 0.5;
      const ph = rh - spandrelY;

      // Recessed reflective curtain-wall glass pane
      const glassTone = 22 + Math.floor(rng() * 14);
      ctx.fillStyle = `rgb(${glassTone}, ${glassTone + 11}, ${glassTone + 28})`;
      ctx.fillRect(x0, py, pw, ph);
      // Wet glossy glass roughness (~0.14..0.24) -> catches real city & sky reflections!
      const rv = 34 + Math.floor(rng() * 24);
      rctx.fillStyle = `rgb(${rv}, ${rv}, ${rv})`;
      rctx.fillRect(x0, py, pw, ph);
      // Recessed window bay in bump map
      bctx.fillStyle = '#383838';
      bctx.fillRect(x0, py, pw, ph);

      if (suiteLit && rng() > 0.14) {
        const warm = floorWarmBias ? (rng() > 0.18) : (rng() > 0.72);
        const bright = 0.50 + rng() * 0.48;
        const g = ectx.createLinearGradient(x0, py, x0, py + ph);
        if (warm) {
          const gCh = 196 + Math.floor(rng() * 42);
          const bCh = 115 + Math.floor(rng() * 56);
          g.addColorStop(0.0, `rgba(255, ${gCh}, ${bCh}, ${bright})`);
          g.addColorStop(0.68, `rgba(242, ${Math.max(130, gCh - 24)}, ${Math.max(70, bCh - 22)}, ${bright * 0.78})`);
          g.addColorStop(1.0, `rgba(110, 82, 60, ${bright * 0.34})`);
        } else {
          const gCh = 205 + Math.floor(rng() * 42);
          g.addColorStop(0.0, `rgba(135, ${gCh}, 255, ${bright * 0.94})`);
          g.addColorStop(0.68, `rgba(88, ${Math.max(135, gCh - 32)}, 235, ${bright * 0.68})`);
          g.addColorStop(1.0, `rgba(46, 74, 120, ${bright * 0.28})`);
        }
        ectx.fillStyle = g;
        ectx.fillRect(x0 + 1, py + 1, Math.max(1, pw - 2), Math.max(1, ph - 2));

        // Occasional venetian blinds or interior partition bar for realism
        if (rng() > 0.62) {
          ectx.fillStyle = 'rgba(8, 12, 22, 0.48)';
          ectx.fillRect(x0 + 1, py + 1, Math.max(1, pw - 2), Math.max(1, ph * 0.34));
        }
      }
    }
  }

  // Subtle horizontal concrete slab highlight lines
  ctx.fillStyle = 'rgba(130, 165, 215, 0.08)';
  for (let r = 0; r < rows; r++) {
    ctx.fillRect(0, r * rh, w, 1.2);
  }

  const map = new THREE.CanvasTexture(colC);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.colorSpace = THREE.SRGBColorSpace;
  const emissiveMap = new THREE.CanvasTexture(emC);
  emissiveMap.wrapS = emissiveMap.wrapT = THREE.RepeatWrapping;
  emissiveMap.colorSpace = THREE.SRGBColorSpace;
  const roughnessMap = new THREE.CanvasTexture(roughC);
  roughnessMap.wrapS = roughnessMap.wrapT = THREE.RepeatWrapping;
  const bumpMap = new THREE.CanvasTexture(bumpC);
  bumpMap.wrapS = bumpMap.wrapT = THREE.RepeatWrapping;
  return { map, emissiveMap, roughnessMap, bumpMap };
}

function buildSkyscraper3D({
  rng,
  archetype,
  bw,
  bh,
  bd,
  facadeMat,
  roofMat,
  metalMat,
  neonMat,
  isHero = true,
  beacons = [],
}) {
  const g = new THREE.Group();

  const addCornice = (w, d, y) => {
    const ledge = new THREE.Mesh(new THREE.BoxGeometry(w + 0.09, 0.065, d + 0.09), metalMat);
    ledge.position.y = y;
    g.add(ledge);
  };

  const addRooftopEquipment = (topW, topD, topY, addSpire = false) => {
    const pH = 0.09;
    const pT = 0.05;
    const frontP = new THREE.Mesh(new THREE.BoxGeometry(topW, pH, pT), roofMat);
    frontP.position.set(0, topY + pH * 0.5, topD * 0.5 - pT * 0.5);
    const leftP = new THREE.Mesh(new THREE.BoxGeometry(pT, pH, topD), roofMat);
    leftP.position.set(-topW * 0.5 + pT * 0.5, topY + pH * 0.5, 0);
    const rightP = new THREE.Mesh(new THREE.BoxGeometry(pT, pH, topD), roofMat);
    rightP.position.set(topW * 0.5 - pT * 0.5, topY + pH * 0.5, 0);
    g.add(frontP, leftP, rightP);

    if (isHero) {
      const phW = topW * (0.42 + rng() * 0.16);
      const phH = 0.24 + rng() * 0.24;
      const phD = topD * (0.38 + rng() * 0.16);
      const penthouse = new THREE.Mesh(new THREE.BoxGeometry(phW, phH, phD), roofMat);
      penthouse.position.set((rng() - 0.5) * topW * 0.18, topY + phH * 0.5, (rng() - 0.5) * topD * 0.16);
      g.add(penthouse);

      const hvac = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.12, 0.16, 10), metalMat);
      hvac.position.set(topW * 0.24, topY + 0.08, topD * 0.18);
      g.add(hvac);
    }

    if (addSpire) {
      const spireH = 0.85 + rng() * 1.15;
      const mastBase = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.095, 0.28, 8), metalMat);
      mastBase.position.set(0, topY + 0.14, 0);
      const spire = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.036, spireH, 6), metalMat);
      spire.position.set(0, topY + 0.28 + spireH * 0.5, 0);
      g.add(mastBase, spire);

      const bDot = new THREE.Sprite(new THREE.SpriteMaterial({
        map: makeRadialSpriteTexture([
          [0.0, 'rgba(255, 92, 110, 1.0)'],
          [0.42, 'rgba(255, 65, 90, 0.42)'],
          [1.0, 'rgba(255, 40, 70, 0.0)'],
        ], 64),
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }));
      bDot.scale.set(0.30, 0.30, 1);
      bDot.position.set(0, topY + 0.30 + spireH, 0);
      g.add(bDot);
      beacons.push({ sp: bDot, ph: rng() * Math.PI * 2 });
    }
  };

  if (archetype === 0) {
    // ARCHETYPE 0: Stepped Setback Landmark Tower (阶梯退台摩天楼)
    const h1 = bh * 0.58;
    const h2 = bh * 0.26;
    const h3 = bh * 0.16;
    const t1 = new THREE.Mesh(new THREE.BoxGeometry(bw, h1, bd), facadeMat);
    t1.position.y = h1 * 0.5;
    const t2 = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.78, h2, bd * 0.80), facadeMat);
    t2.position.y = h1 + h2 * 0.5;
    const t3 = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.56, h3, bd * 0.60), facadeMat);
    t3.position.y = h1 + h2 + h3 * 0.5;
    g.add(t1, t2, t3);

    addCornice(bw, bd, h1);
    addCornice(bw * 0.78, bd * 0.80, h1 + h2);

    const crownBand = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.60, 0.075, bd * 0.64), neonMat);
    crownBand.position.y = bh - 0.06;
    g.add(crownBand);

    addRooftopEquipment(bw * 0.56, bd * 0.60, bh, bh > 4.4);
  } else if (archetype === 1) {
    // ARCHETYPE 1: Slanted-Crown Glass Financial Tower (斜顶玻璃金融塔 + 金属结构竖肋)
    const shaftH = bh * 0.86;
    const crownH = bh * 0.14;
    const shaft = new THREE.Mesh(new THREE.BoxGeometry(bw, shaftH, bd), facadeMat);
    shaft.position.y = shaftH * 0.5;
    g.add(shaft);

    if (isHero) {
      for (const sx of [-1, 1]) {
        for (const sz of [-1, 1]) {
          const fin = new THREE.Mesh(new THREE.BoxGeometry(0.055, shaftH, 0.055), metalMat);
          fin.position.set(sx * (bw * 0.5 + 0.015), shaftH * 0.5, sz * (bd * 0.5 + 0.015));
          g.add(fin);
        }
      }
    }

    const crownGeo = new THREE.BoxGeometry(bw * 0.94, crownH, bd * 0.92);
    const posAttr = crownGeo.attributes.position;
    const slantDir = rng() > 0.5 ? 1 : -1;
    for (let vi = 0; vi < posAttr.count; vi++) {
      if (posAttr.getY(vi) > 0 && posAttr.getX(vi) * slantDir > 0) {
        posAttr.setY(vi, posAttr.getY(vi) - crownH * 0.72);
      }
    }
    crownGeo.computeVertexNormals();
    const crown = new THREE.Mesh(crownGeo, facadeMat);
    crown.position.y = shaftH + crownH * 0.5;
    g.add(crown);

    const crestBar = new THREE.Mesh(new THREE.BoxGeometry(0.075, 0.08, bd * 0.96), neonMat);
    crestBar.position.set(-slantDir * bw * 0.46, bh - 0.03, 0);
    g.add(crestBar);
    addCornice(bw, bd, shaftH);

    if (bh > 4.8) {
      addRooftopEquipment(bw * 0.48, bd * 0.52, shaftH + crownH * 0.42, true);
    }
  } else if (archetype === 2) {
    // ARCHETYPE 2: Twin-Core Corporate Tower with Glowing Skybridge (双子塔空中连廊)
    const gap = bw * 0.16;
    const subW = (bw - gap) * 0.5;
    const hL = bh;
    const hR = bh * (0.78 + rng() * 0.14);
    const tL = new THREE.Mesh(new THREE.BoxGeometry(subW, hL, bd * 0.88), facadeMat);
    tL.position.set(-(subW * 0.5 + gap * 0.5), hL * 0.5, 0);
    const tR = new THREE.Mesh(new THREE.BoxGeometry(subW, hR, bd * 0.88), facadeMat);
    tR.position.set(+(subW * 0.5 + gap * 0.5), hR * 0.5, 0);
    g.add(tL, tR);

    const bridgeY = Math.min(hL, hR) * 0.66;
    const bridge = new THREE.Mesh(new THREE.BoxGeometry(gap + subW * 0.4, 0.34, bd * 0.52), roofMat);
    bridge.position.set(0, bridgeY, 0);
    const bridgeGlow = new THREE.Mesh(new THREE.BoxGeometry(gap + subW * 0.35, 0.038, bd * 0.56), neonMat);
    bridgeGlow.position.set(0, bridgeY - 0.16, 0);
    g.add(bridge, bridgeGlow);

    const bDot = new THREE.Sprite(new THREE.SpriteMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(255, 92, 110, 0.95)'],
        [0.45, 'rgba(255, 65, 90, 0.36)'],
        [1.0, 'rgba(255, 40, 70, 0.0)'],
      ], 64),
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    bDot.scale.set(0.28, 0.28, 1);
    bDot.position.set(-(subW * 0.5 + gap * 0.5), hL + 0.18, 0);
    g.add(bDot);
    beacons.push({ sp: bDot, ph: rng() * Math.PI * 2 });
  } else if (archetype === 3) {
    // ARCHETYPE 3: Terraced Cantilever Skyscraper with Sky-Garden Band (现代阶梯露台大厦)
    const hBot = bh * 0.52;
    const hTop = bh * 0.48;
    const bot = new THREE.Mesh(new THREE.BoxGeometry(bw, hBot, bd), facadeMat);
    bot.position.y = hBot * 0.5;
    const top = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.82, hTop, bd * 0.82), facadeMat);
    const offX = (rng() > 0.5 ? 1 : -1) * bw * 0.08;
    top.position.set(offX, hBot + hTop * 0.5, 0);
    g.add(bot, top);

    const terraceBand = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.98, 0.08, bd * 0.98), neonMat);
    terraceBand.position.y = hBot + 0.02;
    g.add(terraceBand);
    addCornice(bw, bd, hBot);
    addRooftopEquipment(bw * 0.82, bd * 0.82, bh, bh > 4.6);
  } else {
    // ARCHETYPE 4: Cyber-Noir Commercial High-Rise with Protruding 3D Vertical Neon Blade Sign
    const main = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), facadeMat);
    main.position.y = bh * 0.5;
    g.add(main);
    addCornice(bw, bd, bh * 0.65);

    if (isHero) {
      const side = rng() > 0.5 ? 1 : -1;
      const signH = Math.min(bh * 0.48, 2.2);
      const signY = bh * 0.56;
      const signFrame = new THREE.Mesh(new THREE.BoxGeometry(0.16, signH, 0.10), metalMat);
      signFrame.position.set(side * (bw * 0.5 + 0.15), signY, bd * 0.36);
      const signGlow = new THREE.Mesh(new THREE.BoxGeometry(0.09, signH * 0.92, 0.13), neonMat);
      signGlow.position.set(side * (bw * 0.5 + 0.17), signY, bd * 0.36);
      const bracketA = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.04, 0.04), metalMat);
      bracketA.position.set(side * (bw * 0.5 + 0.06), signY + signH * 0.32, bd * 0.36);
      const bracketB = bracketA.clone();
      bracketB.position.y = signY - signH * 0.32;
      g.add(signFrame, signGlow, bracketA, bracketB);
    }

    const topStrip = new THREE.Mesh(new THREE.BoxGeometry(bw * 0.88, 0.075, 0.075), neonMat);
    topStrip.position.set(0, bh + 0.04, bd * 0.48);
    g.add(topStrip);
    addRooftopEquipment(bw, bd, bh, bh > 4.5);
  }

  return g;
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

const RAINY_LIGHTING_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x060a16), skyMid: new THREE.Color(0x14203f), skyLow: new THREE.Color(0x2d2444),
    fog: new THREE.Color(0x0c1328), fogDensity: 0.022,
    primary: new THREE.Color(0x38bdf8), secondary: new THREE.Color(0xff6b82), accent: new THREE.Color(0x93c5fd),
    hemiSky: new THREE.Color(0x9ad8ff), hemiGround: new THREE.Color(0x111528), hemiInt: 1.14,
    keyColor: new THREE.Color(0xe6f2ff), keyInt: 2.22, keyPos: new THREE.Vector3(-2.6, 3.8, 4.0),
    rimColor: new THREE.Color(0x4fc3ff), rimInt: 3.35, rimPos: new THREE.Vector3(2.8, 4.1, -2.6),
    fillColor: new THREE.Color(0xff8c6b), fillInt: 0.42, exposure: 1.12,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x080d1d), skyMid: new THREE.Color(0x1b294d), skyLow: new THREE.Color(0x44334c),
    fog: new THREE.Color(0x111830), fogDensity: 0.019,
    primary: new THREE.Color(0xfbbf24), secondary: new THREE.Color(0x38bdf8), accent: new THREE.Color(0xff9f68),
    hemiSky: new THREE.Color(0xffe4b8), hemiGround: new THREE.Color(0x15172a), hemiInt: 1.24,
    keyColor: new THREE.Color(0xfff4e0), keyInt: 2.38, keyPos: new THREE.Vector3(-1.9, 4.3, 4.2),
    rimColor: new THREE.Color(0xfbbf24), rimInt: 3.75, rimPos: new THREE.Vector3(2.3, 4.4, -2.5),
    fillColor: new THREE.Color(0xffb066), fillInt: 0.72, exposure: 1.16,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x0e0816), skyMid: new THREE.Color(0x281632), skyLow: new THREE.Color(0x52253c),
    fog: new THREE.Color(0x190e20), fogDensity: 0.025,
    primary: new THREE.Color(0xff5a6e), secondary: new THREE.Color(0xfb923c), accent: new THREE.Color(0x38bdf8),
    hemiSky: new THREE.Color(0xffc2ce), hemiGround: new THREE.Color(0x1a0e1d), hemiInt: 1.08,
    keyColor: new THREE.Color(0xffe6ea), keyInt: 2.18, keyPos: new THREE.Vector3(-3.3, 3.2, 3.4),
    rimColor: new THREE.Color(0xff5a6e), rimInt: 3.95, rimPos: new THREE.Vector3(3.1, 3.6, -2.2),
    fillColor: new THREE.Color(0xff785a), fillInt: 0.82, exposure: 1.11,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x060b17), skyMid: new THREE.Color(0x13223e), skyLow: new THREE.Color(0x283650),
    fog: new THREE.Color(0x0b1528), fogDensity: 0.018,
    primary: new THREE.Color(0x67e8f9), secondary: new THREE.Color(0xfcd34d), accent: new THREE.Color(0x93c5fd),
    hemiSky: new THREE.Color(0xc2e8ff), hemiGround: new THREE.Color(0x0f182a), hemiInt: 1.18,
    keyColor: new THREE.Color(0xf0f8ff), keyInt: 2.22, keyPos: new THREE.Vector3(-2.2, 3.9, 4.1),
    rimColor: new THREE.Color(0x7dd3fc), rimInt: 3.15, rimPos: new THREE.Vector3(2.4, 4.0, -2.8),
    fillColor: new THREE.Color(0xfcd34d), fillInt: 0.48, exposure: 1.13,
  },
};

function makeOfficeInteriorDepthTexture(variant = 0) {
  const w = 128;
  const h = 128;
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d');
  const rng = mulberry32(7100 + variant * 97);

  // Canvas y=0 -> UV v=1 (top ceiling of window bay); y=h -> UV v=0 (bottom window sill)
  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0.0, '#1a1d26');  // top lintel / venetian blind box
  g.addColorStop(0.16, '#fff8eb'); // bright recessed ceiling light strip
  g.addColorStop(0.42, '#d8c8b0'); // upper office wall bounce
  g.addColorStop(0.72, '#6c6872'); // mid-lower workspace / desk zone
  g.addColorStop(1.0, '#181c26');  // dark lower sill & desk shadow
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);

  // Overhead ceiling fluorescent light bars
  ctx.fillStyle = 'rgba(255, 255, 255, 0.85)';
  ctx.fillRect(14, 15, w - 28, 7);
  ctx.fillStyle = 'rgba(255, 245, 225, 0.45)';
  ctx.fillRect(22, 27, w - 44, 4);

  // Subtle interior vertical glass divider / structural column
  const divX = variant === 0 ? w * 0.48 : (variant === 1 ? w * 0.34 : w * 0.64);
  ctx.fillStyle = 'rgba(10, 14, 24, 0.56)';
  ctx.fillRect(divX, 0, 5, h);

  // Venetian blinds partially drawn on upper third (varies by variant)
  const blindStop = variant === 0 ? 44 : (variant === 1 ? 30 : 54);
  ctx.fillStyle = 'rgba(12, 16, 28, 0.42)';
  for (let y = 8; y < blindStop; y += 7) {
    ctx.fillRect(4, y, w - 8, 2.5);
  }

  // Subtle desk & monitor silhouettes in lower half for lived-in office depth
  ctx.fillStyle = 'rgba(14, 18, 30, 0.55)';
  ctx.fillRect(10, h - 30, w - 20, 26);
  for (let i = 0; i < 2; i++) {
    const mx = 18 + i * 54 + Math.floor(rng() * 10);
    ctx.fillStyle = 'rgba(200, 230, 255, 0.38)';
    ctx.fillRect(mx, h - 46, 20, 14);
  }

  // Outer perimeter window frame darkening (subtle AO inside physical recessed bay)
  ctx.strokeStyle = 'rgba(8, 12, 20, 0.68)';
  ctx.lineWidth = 8;
  ctx.strokeRect(2, 2, w - 4, h - 4);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeWetArchitectureSurfacePBR() {
  const s = 256;
  const roughC = document.createElement('canvas');
  roughC.width = s; roughC.height = s;
  const rctx = roughC.getContext('2d');

  const bumpC = document.createElement('canvas');
  bumpC.width = s; bumpC.height = s;
  const bctx = bumpC.getContext('2d');

  const rng = mulberry32(9091);

  // Damp architectural base roughness (~0.66)
  rctx.fillStyle = '#a8a8a8';
  rctx.fillRect(0, 0, s, s);
  bctx.fillStyle = '#808080';
  bctx.fillRect(0, 0, s, s);

  // Subtle architectural cladding panel grid seams
  bctx.strokeStyle = '#3a3a3a';
  bctx.lineWidth = 2;
  rctx.strokeStyle = '#d0d0d0';
  rctx.lineWidth = 2;
  for (let p = 0; p < s; p += 64) {
    bctx.beginPath(); bctx.moveTo(0, p); bctx.lineTo(s, p); bctx.stroke();
    bctx.beginPath(); bctx.moveTo(p, 0); bctx.lineTo(p, s); bctx.stroke();
    rctx.beginPath(); rctx.moveTo(0, p); rctx.lineTo(s, p); rctx.stroke();
  }

  // Vertical rain-runoff glossy water streaks (dark in roughnessMap = glossy wet!)
  for (let i = 0; i < 65; i++) {
    const x = rng() * s;
    const y = rng() * s;
    const rw = 2 + rng() * 7;
    const rh = 45 + rng() * 140;
    const g = rctx.createLinearGradient(x, y, x, y + rh);
    g.addColorStop(0.0, 'rgba(32, 32, 32, 0.0)');
    g.addColorStop(0.3, 'rgba(28, 28, 28, 0.72)');
    g.addColorStop(1.0, 'rgba(32, 32, 32, 0.0)');
    rctx.fillStyle = g;
    rctx.fillRect(x, y, rw, rh);
  }

  // Fine weathered concrete / brushed-metal surface micro-grain
  for (let i = 0; i < 1600; i++) {
    const x = rng() * s;
    const y = rng() * s;
    const v = 104 + Math.floor(rng() * 48);
    bctx.fillStyle = `rgb(${v},${v},${v})`;
    bctx.fillRect(x, y, 2, 2);
  }

  const roughnessMap = new THREE.CanvasTexture(roughC);
  roughnessMap.wrapS = roughnessMap.wrapT = THREE.RepeatWrapping;
  const bumpMap = new THREE.CanvasTexture(bumpC);
  bumpMap.wrapS = bumpMap.wrapT = THREE.RepeatWrapping;
  return { roughnessMap, bumpMap };
}

const _glbAssetCache = new Map();
const _photoPbrCache = new Map();

async function loadPhotoPbrLibrary(manifestUrl = '/assets/rainy_city/photo_pbr/manifest.json') {
  if (_photoPbrCache.has(manifestUrl)) {
    return _photoPbrCache.get(manifestUrl);
  }
  const resp = await fetch(manifestUrl);
  if (!resp.ok) throw new Error(`HTTP ${resp.status} loading ${manifestUrl}`);
  const manifest = await resp.json();
  const baseDir = manifestUrl.slice(0, manifestUrl.lastIndexOf('/') + 1);
  const loader = new THREE.TextureLoader();

  const loadTex = (url, isColor = true) =>
    new Promise((resolve, reject) => {
      loader.load(
        url,
        (tex) => {
          tex.wrapS = THREE.RepeatWrapping;
          tex.wrapT = THREE.RepeatWrapping;
          if (isColor) tex.colorSpace = THREE.SRGBColorSpace;
          resolve(tex);
        },
        undefined,
        reject
      );
    });

  const facades = await Promise.all(
    (manifest.facades || []).map(async (f) => {
      const [albedo, emissive, roughness, bump] = await Promise.all([
        loadTex(`${baseDir}${f.albedo}`, true),
        f.emissive ? loadTex(`${baseDir}${f.emissive}`, true) : Promise.resolve(null),
        loadTex(`${baseDir}${f.roughness}`, false),
        loadTex(`${baseDir}${f.bump}`, false),
      ]);
      return { id: f.id, albedo, emissive, roughness, bump };
    })
  );

  let skylineTex = null;
  if (manifest.skyline) {
    skylineTex = await loadTex(`${baseDir}${manifest.skyline}`, true);
    skylineTex.wrapS = THREE.ClampToEdgeWrapping;
    skylineTex.wrapT = THREE.ClampToEdgeWrapping;
  }
  const res = { facades, skylineTex };
  _photoPbrCache.set(manifestUrl, res);
  return res;
}

async function loadGlbBuildingLibrary(manifestUrl = '/assets/rainy_city/manifest.json') {
  if (_glbAssetCache.has(manifestUrl)) {
    return _glbAssetCache.get(manifestUrl);
  }
  const resp = await fetch(manifestUrl);
  if (!resp.ok) throw new Error(`HTTP ${resp.status} loading ${manifestUrl}`);
  const manifest = await resp.json();
  const baseDir = manifestUrl.slice(0, manifestUrl.lastIndexOf('/') + 1);
  const loader = new GLTFLoader();
  const entries = Array.isArray(manifest.buildings) ? manifest.buildings : [];

  const loaded = await Promise.all(
    entries.map(async (entry) => {
      const url = entry.url || `${baseDir}${entry.file}`;
      const gltf = await loader.loadAsync(url);
      const raw = gltf.scene;
      raw.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(raw);
      const size = new THREE.Vector3();
      const center = new THREE.Vector3();
      box.getSize(size);
      box.getCenter(center);

      // Wrap in unit-height normalized container (bottom at y=0, centered X/Z, height=1.0)
      const norm = new THREE.Group();
      const h = Math.max(0.001, size.y);
      raw.position.set(-center.x / h, -box.min.y / h, -center.z / h);
      raw.scale.setScalar(1.0 / h);
      norm.add(raw);
      return { name: entry.name || entry.file, template: norm, aspectX: size.x / h, aspectZ: size.z / h };
    })
  );
  _glbAssetCache.set(manifestUrl, loaded);
  return loaded;
}

function makeMorningTerraceTextures() {
  // Architectural warm-slate granite terrace pavers (inspired by Shenzhen Bay morning plaza)
  const w = 512, h = 512;
  const colC = document.createElement('canvas');
  colC.width = w; colC.height = h;
  const ctx = colC.getContext('2d');
  ctx.fillStyle = '#5a6370';
  ctx.fillRect(0, 0, w, h);

  const roughC = document.createElement('canvas');
  roughC.width = w; roughC.height = h;
  const rctx = roughC.getContext('2d');
  rctx.fillStyle = '#c8c8c8';
  rctx.fillRect(0, 0, w, h);

  const rng = mulberry32(4092);
  const cols = 4, rows = 8;
  const tw = w / cols, th = h / rows;
  for (let gy = 0; gy < rows; gy++) {
    const stagger = (gy % 2) * (tw * 0.5);
    for (let gx = -1; gx <= cols; gx++) {
      const x = gx * tw + stagger;
      const y = gy * th;
      const tone = 92 + Math.floor(rng() * 24);
      const warm = Math.floor(rng() * 8);
      ctx.fillStyle = `rgb(${tone + warm}, ${tone + Math.floor(warm * 0.6)}, ${tone + 6})`;
      ctx.fillRect(x + 2, y + 2, tw - 4, th - 4);
      // Subtle mineral granite speckle inside each paver
      for (let s = 0; s < 38; s++) {
        const sx = x + 3 + rng() * (tw - 6);
        const sy = y + 3 + rng() * (th - 6);
        const sp = 75 + Math.floor(rng() * 60);
        ctx.fillStyle = `rgba(${sp}, ${sp}, ${sp + 6}, 0.26)`;
        ctx.fillRect(sx, sy, 2 + rng() * 3, 2);
      }
      const rv = 158 + Math.floor(rng() * 48);
      rctx.fillStyle = `rgb(${rv}, ${rv}, ${rv})`;
      rctx.fillRect(x + 2, y + 2, tw - 4, th - 4);
    }
  }
  // Crisp mortar grout joints
  ctx.strokeStyle = 'rgba(32, 38, 48, 0.72)';
  ctx.lineWidth = 2.2;
  for (let gy = 0; gy <= rows; gy++) {
    ctx.beginPath(); ctx.moveTo(0, gy * th); ctx.lineTo(w, gy * th); ctx.stroke();
  }
  for (let gy = 0; gy < rows; gy++) {
    const stagger = (gy % 2) * (tw * 0.5);
    for (let gx = 0; gx <= cols; gx++) {
      const x = (gx * tw + stagger) % w;
      ctx.beginPath(); ctx.moveTo(x, gy * th); ctx.lineTo(x, (gy + 1) * th); ctx.stroke();
    }
  }

  const map = new THREE.CanvasTexture(colC);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(22, 10);
  const roughnessMap = new THREE.CanvasTexture(roughC);
  roughnessMap.wrapS = roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.repeat.set(22, 10);
  return { map, roughnessMap };
}

const MORNING_METROPOLIS_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x0f2444), skyMid: new THREE.Color(0x1f4270), skyLow: new THREE.Color(0x6d93ba),
    fog: new THREE.Color(0x36567c), fogDensity: 0.0046,
    primary: new THREE.Color(0x7dd3fc), secondary: new THREE.Color(0xfcd34d), accent: new THREE.Color(0xdbeafe),
    hemiSky: new THREE.Color(0xdbeeff), hemiGround: new THREE.Color(0x343c48), hemiInt: 1.48,
    keyColor: new THREE.Color(0xfff5e6), keyInt: 2.85, keyPos: new THREE.Vector3(-4.2, 6.2, 4.8),
    rimColor: new THREE.Color(0xffdfa6), rimInt: 2.55, rimPos: new THREE.Vector3(4.5, 5.4, -3.2),
    fillColor: new THREE.Color(0x93c5fd), fillInt: 0.65, exposure: 1.06,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x122a4e), skyMid: new THREE.Color(0x274d7d), skyLow: new THREE.Color(0xc2936b),
    fog: new THREE.Color(0x46607d), fogDensity: 0.0044,
    primary: new THREE.Color(0xfde68a), secondary: new THREE.Color(0x7dd3fc), accent: new THREE.Color(0xfff0d6),
    hemiSky: new THREE.Color(0xfff0da), hemiGround: new THREE.Color(0x3c414d), hemiInt: 1.56,
    keyColor: new THREE.Color(0xffebd0), keyInt: 3.05, keyPos: new THREE.Vector3(-3.0, 6.8, 5.0),
    rimColor: new THREE.Color(0xffcf7a), rimInt: 2.85, rimPos: new THREE.Vector3(4.2, 5.8, -3.0),
    fillColor: new THREE.Color(0xfcd34d), fillInt: 0.74, exposure: 1.09,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x122645), skyMid: new THREE.Color(0x2a456e), skyLow: new THREE.Color(0xb87e5e),
    fog: new THREE.Color(0x42536e), fogDensity: 0.0052,
    primary: new THREE.Color(0xfba96c), secondary: new THREE.Color(0x7dd3fc), accent: new THREE.Color(0xffe4cc),
    hemiSky: new THREE.Color(0xffe6d2), hemiGround: new THREE.Color(0x363a45), hemiInt: 1.46,
    keyColor: new THREE.Color(0xffe6cf), keyInt: 2.82, keyPos: new THREE.Vector3(-4.6, 5.2, 4.4),
    rimColor: new THREE.Color(0xffa468), rimInt: 2.75, rimPos: new THREE.Vector3(4.5, 4.9, -2.9),
    fillColor: new THREE.Color(0xfb923c), fillInt: 0.70, exposure: 1.06,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x10274a), skyMid: new THREE.Color(0x224878), skyLow: new THREE.Color(0x7097be),
    fog: new THREE.Color(0x385a82), fogDensity: 0.0044,
    primary: new THREE.Color(0x93c5fd), secondary: new THREE.Color(0xfde68a), accent: new THREE.Color(0xe0f2fe),
    hemiSky: new THREE.Color(0xe0f1ff), hemiGround: new THREE.Color(0x36404d), hemiInt: 1.52,
    keyColor: new THREE.Color(0xfafcff), keyInt: 2.90, keyPos: new THREE.Vector3(-3.4, 6.4, 4.9),
    rimColor: new THREE.Color(0xbae6fd), rimInt: 2.50, rimPos: new THREE.Vector3(4.0, 5.6, -3.2),
    fillColor: new THREE.Color(0xfde68a), fillInt: 0.64, exposure: 1.08,
  },
};

export function createRainyMetropolisStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  const cityMode = String((plan && plan.world_spec && plan.world_spec.city_mode) || 'photo_hybrid').toLowerCase();
  const isMorning = cityMode === 'morning_clear';
  const activePresets = isMorning ? MORNING_METROPOLIS_PRESETS : RAINY_LIGHTING_PRESETS;
  const baseP = activePresets.establish_cool;
  scene.fog = new THREE.FogExp2(baseP.fog.getHex(), baseP.fogDensity);

  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // 1. Moody rainy neon metropolis sky + layered city-mist depth curtains
  const sky = createSkyBackdrop(baseP.skyTop.getHex(), baseP.skyMid.getHex(), baseP.skyLow.getHex());
  farGroup.add(sky.mesh);
  const hazeLayers = createDepthHazeCurtains(farGroup, [
    { z: -9.5, w: 24, h: 9.5, y: 2.5, baseAlpha: 0.13, color: 0x1a2648 },
    { z: -17.5, w: 34, h: 13.5, y: 3.4, baseAlpha: 0.19, color: 0x222042 },
  ]);

  // 2. Three-Tier 3D Metropolis:
  //    - Far Horizon Skyline (lightweight 3D towers for fast skyline extension)
  //    - Mid Hero + Near Flanking Canyon Towers: Real Sculpted External .glb Skyscraper Models via GLTFLoader!
  const farCity = new THREE.Group();
  const midCity = new THREE.Group();
  const nearCity = new THREE.Group();
  const rng = mulberry32(2049);
  const beacons = [];

  // Shared lightweight PBR materials for far horizon skyline (and fallback if .glb absent)
  const facadePoolMid = [];
  const facadePoolFar = [];
  for (let fi = 0; fi < 6; fi++) {
    const pbr = makeBuildingFacadePBR(310 + fi * 47, fi);
    facadePoolMid.push(new THREE.MeshStandardMaterial({
      map: pbr.map,
      emissiveMap: pbr.emissiveMap,
      emissive: new THREE.Color(0xffffff),
      emissiveIntensity: 1.05,
      roughnessMap: pbr.roughnessMap,
      roughness: 1.0,
      bumpMap: pbr.bumpMap,
      bumpScale: 0.045,
      metalness: 0.58,
      envMapIntensity: 1.30,
    }));
    facadePoolFar.push(new THREE.MeshStandardMaterial({
      map: pbr.map,
      emissiveMap: pbr.emissiveMap,
      emissive: new THREE.Color(0xdce8ff),
      emissiveIntensity: 0.62,
      roughnessMap: pbr.roughnessMap,
      roughness: 1.0,
      metalness: 0.48,
      envMapIntensity: 0.95,
    }));
  }

  const roofConcreteMat = new THREE.MeshStandardMaterial({
    color: 0x1d2940,
    roughness: 0.70,
    metalness: 0.32,
    emissive: 0x0d1628,
    emissiveIntensity: 0.30,
  });
  const archMetalMat = new THREE.MeshStandardMaterial({
    color: 0x354868,
    roughness: 0.28,
    metalness: 0.82,
    emissive: 0x14223a,
    emissiveIntensity: 0.30,
  });

  const neonPrimaryMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8, transparent: true, opacity: 0.94,
  });
  const neonSecondaryMat = new THREE.MeshBasicMaterial({
    color: 0xff6b82, transparent: true, opacity: 0.92,
  });
  const neonAccentMat = new THREE.MeshBasicMaterial({
    color: 0xffd166, transparent: true, opacity: 0.90,
  });
  const neonMatPool = [neonPrimaryMat, neonSecondaryMat, neonAccentMat];

  // Dynamic material buckets populated from loaded photo-PBR / .glb hero skyscrapers
  const glbNeonPrimaryMats = [];
  const glbNeonSecondaryMats = [];
  const glbWindowMats = [];
  const glbBeaconMats = [];
  const photoFacadeMats = [];
  let photoSkylineMat = null;

  // Deterministic placement blueprint for Mid Hero & Near Flanking Canyon 3D Skyscrapers
  // Keep central corridor (|x| < 1.8) open enough to showcase the real Shenzhen Bay Spring Bamboo skyline!
  const midPlacements = [
    { bx: -9.8, bz: -15.5, bw: 2.3, bd: 2.3, bh: 6.4, yaw: 0.24, arch: 0, idx: 0 },
    { bx: -7.4, bz: -14.2, bw: 2.1, bd: 2.2, bh: 5.8, yaw: 0.26, arch: 1, idx: 1 },
    { bx: -5.2, bz: -15.0, bw: 2.0, bd: 2.1, bh: 5.1, yaw: 0.28, arch: 3, idx: 2 },
    { bx: -3.2, bz: -16.8, bw: 1.9, bd: 2.0, bh: 4.5, yaw: 0.22, arch: 4, idx: 3 },
    { bx: -1.4, bz: -18.5, bw: 1.6, bd: 1.8, bh: 3.1, yaw: 0.16, arch: 0, idx: 0 },
    { bx: 1.6, bz: -18.2, bw: 1.7, bd: 1.8, bh: 3.3, yaw: -0.18, arch: 3, idx: 1 },
    { bx: 3.5, bz: -16.2, bw: 2.0, bd: 2.1, bh: 4.8, yaw: -0.24, arch: 2, idx: 2 },
    { bx: 5.6, bz: -14.6, bw: 2.1, bd: 2.2, bh: 5.6, yaw: -0.26, arch: 1, idx: 0 },
    { bx: 7.9, bz: -14.0, bw: 2.2, bd: 2.3, bh: 6.3, yaw: -0.24, arch: 0, idx: 3 },
    { bx: 10.2, bz: -15.2, bw: 2.4, bd: 2.3, bh: 6.7, yaw: -0.22, arch: 4, idx: 1 },
  ];
  const nearPlacements = [
    { bx: -3.55, bz: -7.9, bw: 2.15, bd: 2.35, bh: 7.5, yaw: 0.34, arch: 4, idx: 0 },
    { bx: 3.65, bz: -8.1, bw: 2.20, bd: 2.40, bh: 7.9, yaw: -0.32, arch: 1, idx: 3 },
    { bx: -6.35, bz: -9.2, bw: 2.40, bd: 2.50, bh: 8.6, yaw: 0.26, arch: 0, idx: 1 },
    { bx: 6.45, bz: -8.9, bw: 2.35, bd: 2.45, bh: 8.4, yaw: -0.26, arch: 3, idx: 2 },
  ];

  // Shared v3 cinema PBR textures for .glb interior window depth & rain-streaked wet walls
  const officeTexPool = [
    makeOfficeInteriorDepthTexture(0),
    makeOfficeInteriorDepthTexture(1),
    makeOfficeInteriorDepthTexture(2),
  ];
  const wetArchPBR = makeWetArchitectureSurfacePBR();

  const photoManifestUrl = (plan && plan.world_spec && plan.world_spec.city_photo_manifest)
    || (isMorning ? '/assets/rainy_city/photo_pbr_morning/manifest.json' : '/assets/rainy_city/photo_pbr/manifest.json');
  const manifestUrl = (plan && plan.world_spec && plan.world_spec.city_glb_manifest)
    || '/assets/rainy_city/manifest.json';

  const populateProceduralFarSkyline = () => {
    const farCount = 16;
    for (let i = 0; i < farCount; i++) {
      const bx = (i - (farCount - 1) * 0.5) * 2.55 + (rng() - 0.5) * 0.65;
      const wingBoost = Math.min(1.0, Math.abs(bx) / 5.5);
      const bw = 1.55 + rng() * 1.15;
      const bd = 1.60 + rng() * 1.10;
      const bh = 3.8 + wingBoost * 2.6 + rng() * 2.8;
      const bldg = buildSkyscraper3D({
        rng,
        archetype: i % 4,
        bw,
        bh,
        bd,
        facadeMat: facadePoolFar[i % facadePoolFar.length],
        roofMat: roofConcreteMat,
        metalMat: archMetalMat,
        neonMat: neonMatPool[i % neonMatPool.length],
        isHero: false,
        beacons,
      });
      bldg.position.set(bx, -0.25, -24.0 - rng() * 4.8);
      bldg.rotation.y = (bx > 0 ? -1 : 1) * (0.10 + rng() * 0.16);
      farCity.add(bldg);
    }
  };

  const ready = (async () => {
    // Primary v4 Cinema Photo-Hybrid Pipeline: Real Camera Photo PBR Facades + Real Shenzhen Night Skyline!
    if (cityMode !== 'glb') {
      try {
        const photoLib = await loadPhotoPbrLibrary(photoManifestUrl);
        if (photoLib && photoLib.facades && photoLib.facades.length > 0) {
          for (let fi = 0; fi < photoLib.facades.length; fi++) {
            const pf = photoLib.facades[fi];
            const mat = isMorning
              ? new THREE.MeshStandardMaterial({
                  map: pf.albedo,
                  roughnessMap: pf.roughness,
                  roughness: 0.72,
                  bumpMap: pf.bump,
                  bumpScale: 0.038,
                  metalness: 0.36,
                  envMapIntensity: 0.95,
                  color: 0xffffff,
                })
              : new THREE.MeshStandardMaterial({
                  map: pf.albedo,
                  emissiveMap: pf.emissive,
                  emissive: new THREE.Color(0xfff4e4),
                  emissiveIntensity: 1.05,
                  roughnessMap: pf.roughness,
                  roughness: 0.92,
                  bumpMap: pf.bump,
                  bumpScale: 0.045,
                  metalness: 0.48,
                  envMapIntensity: 0.42,
                });
            photoFacadeMats.push(mat);
          }

          // 1) Far Horizon: Real Shenzhen Bay Spring Bamboo panoramic skyline (Night or Straightened Crisp Morning!)
          if (photoLib.skylineTex) {
            photoSkylineMat = new THREE.MeshBasicMaterial({
              map: photoLib.skylineTex,
              color: isMorning ? 0xd2e0f0 : 0xd8e8ff,
              transparent: true,
              opacity: isMorning ? 0.98 : 0.96,
              depthWrite: false,
              fog: !isMorning,
            });
            const skyMesh = new THREE.Mesh(new THREE.PlaneGeometry(34.0, isMorning ? 14.2 : 12.75), photoSkylineMat);
            skyMesh.position.set(isMorning ? -2.2 : -2.4, isMorning ? 4.45 : 5.25, -24.5);
            farCity.add(skyMesh);

            if (!isMorning) {
              const sbDot = new THREE.Sprite(new THREE.SpriteMaterial({
                map: makeRadialSpriteTexture([
                  [0.0, 'rgba(255, 92, 110, 1.0)'],
                  [0.45, 'rgba(255, 65, 90, 0.42)'],
                  [1.0, 'rgba(255, 40, 70, 0.0)'],
                ], 64),
                transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false,
              }));
              sbDot.scale.set(0.36, 0.36, 1);
              sbDot.position.set(0.62, 10.65, -24.2);
              farCity.add(sbDot);
              beacons.push({ sp: sbDot, ph: 0.5 });
            }
          } else {
            populateProceduralFarSkyline();
          }

          // 2) Mid Hero + Near Flanking Canyon: True 3D architectural towers wrapped in REAL PHOTO PBR facades!
          for (let mi = 0; mi < midPlacements.length; mi++) {
            const p = midPlacements[mi];
            const bldg = buildSkyscraper3D({
              rng,
              archetype: p.arch,
              bw: p.bw,
              bh: p.bh,
              bd: p.bd,
              facadeMat: photoFacadeMats[p.idx % photoFacadeMats.length],
              roofMat: roofConcreteMat,
              metalMat: archMetalMat,
              neonMat: neonMatPool[mi % neonMatPool.length],
              isHero: true,
              beacons,
            });
            bldg.position.set(p.bx, -0.25, p.bz);
            bldg.rotation.y = p.yaw;
            midCity.add(bldg);
          }
          for (let ni = 0; ni < nearPlacements.length; ni++) {
            const p = nearPlacements[ni];
            const bldg = buildSkyscraper3D({
              rng,
              archetype: p.arch,
              bw: p.bw,
              bh: p.bh,
              bd: p.bd,
              facadeMat: photoFacadeMats[p.idx % photoFacadeMats.length],
              roofMat: roofConcreteMat,
              metalMat: archMetalMat,
              neonMat: neonMatPool[(ni + 1) % neonMatPool.length],
              isHero: true,
              beacons,
            });
            bldg.position.set(p.bx, -0.30, p.bz);
            bldg.rotation.y = p.yaw;
            nearCity.add(bldg);
          }
          console.log(`[RainyMetropolis v4] Loaded ${photoFacadeMats.length} real-photo PBR facades + Shenzhen night skyline`);
          return;
        }
      } catch (err) {
        console.warn('[RainyMetropolis v4] Photo-PBR pack unavailable, falling back to .glb library:', err);
      }
    }

    // Secondary Route B: Sculpted Blender / External Sketchfab .glb Skyscraper Pipeline
    populateProceduralFarSkyline();
    try {
      const lib = await loadGlbBuildingLibrary(manifestUrl);
      if (!lib || lib.length === 0) throw new Error('Empty GLB building library');

      const registerAndClone = (entry, targetH, scaleW = 1.0, variantSeed = 0) => {
        const inst = entry.template.clone(true);
        inst.scale.set(targetH * scaleW, targetH, targetH * scaleW);
        inst.traverse((obj) => {
          if (!obj.isMesh || !obj.material) return;
          const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
          const cloned = mats.map((m) => {
            const cm = m.clone();
            const nm = String(cm.name || '').toLowerCase();
            if ('envMapIntensity' in cm) {
              cm.envMapIntensity = nm.includes('glass') ? 0.30 : (nm.includes('steel') ? 0.38 : 0.26);
            }
            if (nm.includes('glass')) {
              cm.roughnessMap = wetArchPBR.roughnessMap;
              cm.bumpMap = wetArchPBR.bumpMap;
              cm.bumpScale = 0.015;
              cm.roughness = 0.32;
              cm.needsUpdate = true;
            } else if (nm.includes('arch_concrete') || nm.includes('arch_stone') || nm.includes('arch_steel')) {
              cm.roughnessMap = wetArchPBR.roughnessMap;
              cm.bumpMap = wetArchPBR.bumpMap;
              cm.bumpScale = nm.includes('steel') ? 0.020 : 0.036;
              cm.roughness = nm.includes('steel') ? 0.56 : 0.88;
              cm.needsUpdate = true;
            }
            if (nm.includes('neon_primary') || nm.includes('crown')) {
              glbNeonPrimaryMats.push(cm);
            } else if (nm.includes('neon_secondary') || nm.includes('sign')) {
              glbNeonSecondaryMats.push(cm);
            } else if (nm.includes('win_interior') || nm.includes('window')) {
              if (!nm.includes('dim')) {
                const texIdx = nm.includes('warm') ? 0 : (nm.includes('gold') ? 1 : 2);
                const interiorTex = officeTexPool[(texIdx + variantSeed) % officeTexPool.length];
                cm.map = interiorTex;
                cm.emissiveMap = interiorTex;
                if (cm.color) cm.color.multiplyScalar(0.32);
                cm.userData._baseEmissive = 0.42;
                cm.emissiveIntensity = 0.42;
                cm.needsUpdate = true;
                glbWindowMats.push(cm);
              }
            } else if (nm.includes('beacon')) {
              glbBeaconMats.push({ mat: cm, ph: rng() * Math.PI * 2 });
            }
            return cm;
          });
          obj.material = Array.isArray(obj.material) ? cloned : cloned[0];
        });
        return inst;
      };

      for (let mi = 0; mi < midPlacements.length; mi++) {
        const p = midPlacements[mi];
        const entry = lib[p.idx % lib.length];
        const inst = registerAndClone(entry, p.bh, 0.92, mi);
        inst.position.set(p.bx, -0.25, p.bz);
        inst.rotation.y = p.yaw;
        midCity.add(inst);
      }
      for (let ni = 0; ni < nearPlacements.length; ni++) {
        const p = nearPlacements[ni];
        const entry = lib[p.idx % lib.length];
        const inst = registerAndClone(entry, p.bh, 0.88, ni + 1);
        inst.position.set(p.bx, -0.30, p.bz);
        inst.rotation.y = p.yaw;
        nearCity.add(inst);
      }
      console.log(`[RainyMetropolis v3] Loaded ${lib.length} UV+PBR .glb skyscrapers (${midPlacements.length} mid + ${nearPlacements.length} near)`);
    } catch (err) {
      console.warn('[RainyMetropolis] .glb skyline load failed, using procedural fallback:', err);
      for (const p of midPlacements) {
        const bldg = buildSkyscraper3D({
          rng,
          archetype: p.arch,
          bw: p.bw,
          bh: p.bh,
          bd: p.bd,
          facadeMat: facadePoolMid[p.idx % facadePoolMid.length],
          roofMat: roofConcreteMat,
          metalMat: archMetalMat,
          neonMat: neonMatPool[p.idx % neonMatPool.length],
          isHero: true,
          beacons,
        });
        bldg.position.set(p.bx, -0.20, p.bz);
        bldg.rotation.y = p.yaw;
        midCity.add(bldg);
      }
    }
  })();

  farGroup.add(farCity);
  midGroup.add(midCity, nearCity);

  // Raking directional architectural rim lights (subtle nocturnal edge grazing, zero daylight washout!)
  const skylineRimLight = new THREE.DirectionalLight(0x6eb8f0, 0.92);
  skylineRimLight.position.set(-10.0, 9.5, -2.0);
  const skylineCounterRim = new THREE.DirectionalLight(0xe86c84, 0.56);
  skylineCounterRim.position.set(10.0, 6.5, -1.5);
  scene.add(skylineRimLight, skylineCounterRim);

  // Dynamic animated street-canyon mist ribbons rising between Near / Mid / Far skyscraper tiers
  const hazeUniforms = {
    uTime: { value: 0.0 },
    uColorA: { value: new THREE.Color(0x38bdf8) },
    uColorB: { value: new THREE.Color(0xff5a6e) },
    uGain: { value: 0.24 },
  };
  const hazeMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    uniforms: hazeUniforms,
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uColorA;
      uniform vec3 uColorB;
      uniform float uGain;
      varying vec2 vUv;
      void main() {
        float h = exp(-pow(abs((vUv.y - 0.24) / 0.26), 2.0));
        float wave = 0.82 + 0.18 * sin(vUv.x * 16.0 - uTime * 0.45 + vUv.y * 5.0);
        float wisp = 0.84 + 0.16 * cos(vUv.x * 9.0 + uTime * 0.30);
        vec3 col = mix(uColorA, uColorB, clamp(vUv.x + 0.12 * sin(uTime * 0.25), 0.0, 1.0));
        gl_FragColor = vec4(col, h * wave * wisp * uGain);
      }
    `,
  });
  const haze = new THREE.Mesh(new THREE.PlaneGeometry(54, 6.2), hazeMat);
  haze.position.set(0, 1.55, -10.4);
  const farCanyonMist = new THREE.Mesh(new THREE.PlaneGeometry(66, 8.2), hazeMat);
  farCanyonMist.position.set(0, 2.1, -19.8);
  midGroup.add(haze, farCanyonMist);

  // Restrained additive volumetric neon bloom halos on flanking .glb blade signs & crowns (outside center sky card zone!)
  const neonHaloTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 0.56)'],
    [0.32, 'rgba(255, 255, 255, 0.20)'],
    [0.70, 'rgba(255, 255, 255, 0.05)'],
    [1.0, 'rgba(255, 255, 255, 0.0)'],
  ], 128);
  const neonHaloSpecs = [
    { x: -2.45, y: 4.55, z: -7.2, sx: 2.2, sy: 4.0, isPrimary: false },
    { x: 2.60, y: 5.85, z: -7.5, sx: 2.4, sy: 3.4, isPrimary: true },
    { x: -1.85, y: 2.75, z: -11.5, sx: 2.6, sy: 2.0, isPrimary: true },
    { x: 1.95, y: 3.05, z: -12.0, sx: 2.6, sy: 2.0, isPrimary: false },
  ];
  const neonHalos = [];
  for (const nh of neonHaloSpecs) {
    const hMat = new THREE.SpriteMaterial({
      map: neonHaloTex,
      color: nh.isPrimary ? 0x38bdf8 : 0xff6b82,
      transparent: true,
      opacity: 0.34,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      fog: false,
    });
    const sp = new THREE.Sprite(hMat);
    sp.position.set(nh.x, nh.y, nh.z);
    sp.scale.set(nh.sx, nh.sy, 1);
    midGroup.add(sp);
    neonHalos.push({ sp, mat: hMat, bx: nh.x, isPrimary: nh.isPrimary });
  }

  // 3. Sculpted Wet Rooftop Parapet Wall + Far-Margin Architectural HVAC/Railings + Elongated Shimmering Reflections
  const parapetMat = new THREE.MeshStandardMaterial({
    color: 0x161f30,
    roughnessMap: wetArchPBR.roughnessMap,
    bumpMap: wetArchPBR.bumpMap,
    bumpScale: 0.03,
    roughness: 0.72,
    metalness: 0.28,
    emissive: 0x0a1120,
    emissiveIntensity: 0.25,
  });
  const copingMat = new THREE.MeshStandardMaterial({
    color: 0x26344d,
    roughness: 0.26,
    metalness: 0.76,
    emissive: 0x0f1a2c,
    emissiveIntensity: 0.24,
  });
  // Solid weathered concrete parapet wall + beveled stone/metal coping ledge
  const parapetWall = new THREE.Mesh(new THREE.BoxGeometry(64, 0.42, 0.26), parapetMat);
  parapetWall.position.set(0, 0.21, -3.18);
  const rail = new THREE.Mesh(new THREE.BoxGeometry(64, 0.08, 0.34), copingMat);
  rail.position.set(0, 0.44, -3.16);
  const railEdgeMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8, transparent: true, opacity: 0.44, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const railEdge = new THREE.Mesh(new THREE.BoxGeometry(64, 0.022, 0.024), railEdgeMat);
  railEdge.position.set(0, 0.49, -2.99);
  midGroup.add(parapetWall, rail, railEdge);

  // Far-margin 3D rooftop mechanical props (|x| >= 2.38, never obstructing robot or center composition!)
  const roofPropsGroup = new THREE.Group();
  const hvacBody = new THREE.Mesh(new THREE.BoxGeometry(0.92, 0.74, 0.85), parapetMat);
  hvacBody.position.set(-2.55, 0.37, -2.35);
  const hvacCap = new THREE.Mesh(new THREE.BoxGeometry(0.98, 0.06, 0.90), copingMat);
  hvacCap.position.set(-2.55, 0.76, -2.35);
  const hvacStack = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.16, 0.48, 12), copingMat);
  hvacStack.position.set(-2.38, 1.00, -2.42);
  const pipeRailL = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 1.4, 8), copingMat);
  pipeRailL.rotation.z = Math.PI * 0.5;
  pipeRailL.position.set(-2.40, 0.82, -3.02);
  // Right-side industrial junction box + conduit + subtle wet beacon LED
  const juncBox = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.92, 0.56), parapetMat);
  juncBox.position.set(2.58, 0.46, -2.45);
  const juncTop = new THREE.Mesh(new THREE.BoxGeometry(0.74, 0.06, 0.62), copingMat);
  juncTop.position.set(2.58, 0.94, -2.45);
  const juncLedMat = new THREE.MeshBasicMaterial({ color: 0xff6b82, transparent: true, opacity: 0.85 });
  const juncLed = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.035, 0.04), juncLedMat);
  juncLed.position.set(2.38, 0.74, -2.16);
  const pipeRailR = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 1.4, 8), copingMat);
  pipeRailR.rotation.z = Math.PI * 0.5;
  pipeRailR.position.set(2.42, 0.82, -3.02);
  roofPropsGroup.add(hvacBody, hvacCap, hvacStack, pipeRailL, juncBox, juncTop, juncLed, pipeRailR);
  midGroup.add(roofPropsGroup);

  const { map: floorMap, roughnessMap: floorRough } = isMorning ? makeMorningTerraceTextures() : makeWetRooftopTextures();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    roughnessMap: floorRough,
    color: isMorning ? 0xe4e8ee : 0xdce8ff,
    emissive: isMorning ? 0x10151e : 0x0c1428,
    emissiveIntensity: isMorning ? 0.14 : 0.40,
    roughness: isMorning ? 0.82 : 0.34,
    metalness: isMorning ? 0.08 : 0.38,
    envMapIntensity: isMorning ? 0.55 : 0.75,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 32), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  midGroup.add(floor);

  // Cinematic GPU Shader: Elongated Shimmering Vertical Wet-Asphalt Skyscraper & Neon Reflections!
  const reflectUniforms = {
    uTime: { value: 0.0 },
    uShiftX: { value: 0.0 },
    uPrimary: { value: new THREE.Color(0x38bdf8) },
    uSecondary: { value: new THREE.Color(0xff6b82) },
    uWarm: { value: new THREE.Color(0xffb45c) },
    uGain: { value: 1.0 },
  };
  const rooftopReflectMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: reflectUniforms,
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      uniform float uShiftX;
      uniform vec3 uPrimary;
      uniform vec3 uSecondary;
      uniform vec3 uWarm;
      uniform float uGain;
      varying vec2 vUv;

      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float vnoise(vec2 p) {
        vec2 i = floor(p); vec2 f = fract(p);
        vec2 u = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
          mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
          u.y
        );
      }

      void main() {
        // vUv.y = 1 near parapet (z=-3.0), vUv.y = 0 toward foreground camera (z=+4.2)
        float sx = vUv.x - 0.5 + uShiftX * 0.028;
        // Organic rain-puddle mask so reflections break up across wet pools vs damp concrete tiles
        float puddle = smoothstep(0.32, 0.68, vnoise(vec2(sx * 7.5, vUv.y * 4.5)) * 0.72 + vnoise(vec2(sx * 16.0, vUv.y * 12.0)) * 0.28);
        // Fine horizontal rain-ripple shimmer along vertical reflection columns
        float ripple = 0.74 + 0.26 * sin(vUv.y * 86.0 - uTime * 4.2 + sx * 18.0);
        float micro = 0.80 + 0.20 * sin(vUv.y * 165.0 + uTime * 6.5);
        float depthFade = smoothstep(0.02, 0.34, vUv.y) * smoothstep(1.0, 0.72, vUv.y);

        // 6 elongated vertical reflection columns aligned beneath flanking & mid skyscrapers
        float c1 = exp(-pow(abs((sx + 0.24) / 0.055), 2.0)); // Left flanking warm windows + neon
        float c2 = exp(-pow(abs((sx + 0.16) / 0.032), 2.0)); // Left blade sign streak
        float c3 = exp(-pow(abs((sx + 0.05) / 0.048), 2.0)); // Mid-left tower warm reflection
        float c4 = exp(-pow(abs((sx - 0.07) / 0.052), 2.0)); // Mid-right stepped tower reflection
        float c5 = exp(-pow(abs((sx - 0.17) / 0.036), 2.0)); // Right slanted crown cyan streak
        float c6 = exp(-pow(abs((sx - 0.26) / 0.058), 2.0)); // Right flanking glass tower reflection

        vec3 col = vec3(0.0);
        col += uWarm * (c1 * 0.24 + c3 * 0.18 + c4 * 0.16) * (0.72 + 0.28 * sin(vUv.y * 28.0));
        col += uSecondary * (c2 * 0.42 + c1 * 0.14);
        col += uPrimary * (c5 * 0.44 + c6 * 0.24 + c4 * 0.10);

        float alpha = clamp((puddle * 0.72 + 0.28) * ripple * micro * depthFade * 0.56 * uGain, 0.0, 0.65);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
  const reflectPlane = new THREE.Mesh(new THREE.PlaneGeometry(12.0, 7.6), rooftopReflectMat);
  reflectPlane.rotation.x = -Math.PI * 0.5;
  reflectPlane.position.set(0, 0.008, 0.65);
  midGroup.add(reflectPlane);

  // 4. Near-Layer Rooftop Corner Framing Stanchions (far margins |x| >= 2.55) + Live Falling Rain
  const nearPostMat = new THREE.MeshStandardMaterial({ color: 0x1a2338, roughness: 0.35, metalness: 0.72 });
  const nearRimMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8, transparent: true, opacity: 0.42, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const nearPosts = [];
  for (const side of [-1, 1]) {
    const g = new THREE.Group();
    const post = new THREE.Mesh(new THREE.BoxGeometry(0.14, 3.6, 0.16), nearPostMat);
    const rim = new THREE.Mesh(new THREE.BoxGeometry(0.024, 3.5, 0.03), nearRimMat);
    rim.position.set(-side * 0.08, 0, 0.08);
    g.add(post, rim);
    g.position.set(side * 2.68, 1.8, -0.4);
    nearGroup.add(g);
    nearPosts.push({ g, bx: side * 2.68 });
  }

  const cinema = plan.cinematic !== false;
  const rainCount = !isMorning && cinema ? 500 : 150;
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
  const rainMat = new THREE.LineBasicMaterial({ color: 0xaad8ff, transparent: true, opacity: 0.26, depthWrite: false });
  const rainLines = new THREE.LineSegments(rainGeo, rainMat);
  nearGroup.add(rainLines);

  // Dual cyber-noir rooftop rim lights (positioned higher to avoid floor specular hotspot)
  const cityCyan = new THREE.PointLight(0x4fc3ff, 3.2, 13.5, 1.45);
  cityCyan.position.set(-3.2, 4.0, -2.0);
  const cityWarm = new THREE.PointLight(0xff8c6b, 3.0, 13.5, 1.45);
  cityWarm.position.set(3.2, 3.8, -1.6);
  scene.add(cityCyan, cityWarm);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 120, 145, 0.36)', 'rgba(255, 165, 100, 0.18)', 'rgba(255, 120, 145, 0.24)'],
    ['rgba(75, 200, 255, 0.36)', 'rgba(130, 110, 255, 0.16)', 'rgba(75, 200, 255, 0.24)'],
    8088
  );
  const driver = createWorldLightingDriver(activePresets, { scene, sky, hazeLayers, floorMat });
  if (isMorning) {
    // Crisp clear morning terrace: open panoramic architectural granite deck (zero rain, zero wet puddles, zero foreground stanchion posts, zero neon halos)
    rainLines.visible = false;
    reflectPlane.visible = false;
    for (const np of nearPosts) np.g.visible = false;
    for (const nh of neonHalos) nh.sp.visible = false;
    for (const hl of hazeLayers) hl.baseAlpha *= 0.22;
    parapetMat.color.setHex(0x6c7685);
    parapetMat.emissive.setHex(0x1a202c);
    parapetMat.emissiveIntensity = 0.14;
    copingMat.color.setHex(0x9aa6b5);
    copingMat.emissive.setHex(0x28303e);
    copingMat.emissiveIntensity = 0.16;
    roofConcreteMat.color.setHex(0x606d80);
    archMetalMat.color.setHex(0x94a4b8);
    juncLedMat.color.setHex(0x94a3b8);
    juncLedMat.opacity = 0.35;
  }

  function update({ t, cx = 0, rx = 0, mouth = 0, showActor = true, bokehStrength = 0.0, worldState = null, worldSpec = null, lights = null, renderer = null }) {
    const s = driver.apply({ worldState, worldSpec, showActor, lights, renderer });
    farGroup.visible = s.farInt > 0.01;
    midGroup.visible = s.midInt > 0.01;
    nearGroup.visible = s.nearInt > 0.01;

    farCity.position.x = -((cx * 0.14) % 16.0);
    midCity.position.x = -((cx * 0.28) % 14.0);
    nearCity.position.x = -cx * 0.42;
    floorMap.offset.x = cx * (22 / 80);
    floorRough.offset.x = cx * (16 / 80);

    // Sync 3D skyscraper neon trims, glass specular rim & emissive luminance with 4-act Oklch lighting
    const neonFade = 1.0 - 0.16 * s.skyDim;
    neonPrimaryMat.color.copy(s.cPillarPrimary);
    neonPrimaryMat.opacity = clamp01(0.95 * neonFade * s.rimGain);
    neonSecondaryMat.color.copy(s.cPillarSecondary);
    neonSecondaryMat.opacity = clamp01(0.92 * neonFade * s.rimGain);
    neonAccentMat.color.copy(s.cPillarAccent);
    neonAccentMat.opacity = clamp01(0.90 * neonFade);
    skylineRimLight.color.copy(s.cPrimary).lerp(s.cAccent, 0.45);
    skylineRimLight.intensity = (isMorning ? 2.45 : 0.90) * s.rimGain;
    skylineCounterRim.color.copy(s.cSecondary);
    skylineCounterRim.intensity = (isMorning ? 1.45 : 0.54) * s.rimGain;
    for (const nm of glbNeonPrimaryMats) {
      if (nm.color) nm.color.copy(s.cPillarPrimary);
      if (nm.emissive) nm.emissive.copy(s.cPillarPrimary);
      if ('emissiveIntensity' in nm) nm.emissiveIntensity = 1.45 * neonFade * s.rimGain;
    }
    for (const nm of glbNeonSecondaryMats) {
      if (nm.color) nm.color.copy(s.cPillarSecondary);
      if (nm.emissive) nm.emissive.copy(s.cPillarSecondary);
      if ('emissiveIntensity' in nm) nm.emissiveIntensity = 1.35 * neonFade * s.rimGain;
    }
    for (const wm of glbWindowMats) {
      const baseE = wm.userData._baseEmissive || 0.65;
      wm.emissiveIntensity = baseE * (0.85 + 0.12 * s.atm) * (1.0 - 0.24 * s.skyDim);
    }
    for (const bm of glbBeaconMats) {
      bm.mat.emissiveIntensity = 1.4 + 3.2 * (0.5 + 0.5 * Math.sin(t * 2.6 + bm.ph));
    }
    for (const pm of photoFacadeMats) {
      if (!isMorning) {
        pm.emissiveIntensity = (1.10 + 0.14 * s.atm) * (1.0 - 0.14 * s.skyDim);
      }
    }
    if (photoSkylineMat) {
      if (isMorning) {
        // Subtle atmospheric aerial-perspective softening (~78% value) so foreground towers pop & upper sky stays crisp
        photoSkylineMat.color.copy(s.cAccent).lerp(new THREE.Color(0xc4d4e8), 0.76);
        photoSkylineMat.opacity = 0.98;
      } else {
        photoSkylineMat.color.copy(s.cAccent).lerp(new THREE.Color(0xffffff), 0.55);
        photoSkylineMat.opacity = clamp01(0.95 * (1.0 - 0.16 * s.skyDim));
      }
    }
    for (const fm of facadePoolMid) {
      fm.emissiveIntensity = (1.12 + 0.12 * s.atm) * (1.0 - 0.12 * s.skyDim);
    }
    for (const ff of facadePoolFar) {
      ff.emissiveIntensity = (0.72 + 0.08 * s.atm) * (1.0 - 0.16 * s.skyDim);
    }

    hazeUniforms.uTime.value = t * s.depthM;
    hazeUniforms.uColorA.value.copy(s.cPillarPrimary);
    hazeUniforms.uColorB.value.copy(s.cPillarSecondary);
    hazeUniforms.uGain.value = clamp01((isMorning ? 0.08 : 0.24) * s.atm * (1.0 - 0.32 * s.skyDim));
    for (const nh of neonHalos) {
      nh.sp.visible = !isMorning;
      nh.sp.position.x = nh.bx - cx * 0.36;
      nh.mat.color.copy(nh.isPrimary ? s.cPillarPrimary : s.cPillarSecondary);
      nh.mat.opacity = clamp01(0.32 * s.rimGain * (1.0 - 0.34 * s.skyDim));
    }
    railEdgeMat.color.copy(s.cPillarPrimary);
    railEdgeMat.opacity = clamp01((isMorning ? 0.14 : 0.42) * s.rimGain);
    juncLedMat.color.copy(s.cPillarSecondary);
    roofPropsGroup.position.x = -cx * 0.48;
    if (cinema) roofPropsGroup.visible = false;
    nearRimMat.color.copy(s.cPillarPrimary);
    nearRimMat.opacity = clamp01((isMorning ? 0.12 : 0.42) * s.rimGain * s.nearInt);
    for (const np of nearPosts) np.g.position.x = np.bx - cx * 0.45;

    reflectUniforms.uTime.value = t * s.depthM;
    reflectUniforms.uShiftX.value = cx;
    reflectUniforms.uPrimary.value.copy(s.cPillarPrimary);
    reflectUniforms.uSecondary.value.copy(s.cPillarSecondary);
    reflectUniforms.uWarm.value.copy(s.cPillarAccent).lerp(new THREE.Color(0xffb45c), 0.55);
    reflectUniforms.uGain.value = clamp01((isMorning ? 0.35 : 0.92) * s.floorReflGain * s.midInt);

    if (isMorning) {
      // Prevent createWorldLightingDriver's night-floor blue emissive lift from tinting dry morning granite terrace blue!
      floorMat.emissive.setHex(0x121720);
      floorMat.emissiveIntensity = 0.12;
      for (const nm of neonMatPool) nm.opacity = 0.10;
      for (const b of beacons) b.sp.visible = false;
    }

    const pulse = 0.94 + 0.06 * Math.sin(t * 1.6) + (showActor ? 0.12 * mouth : 0.0);
    if (isMorning) {
      cityCyan.color.setHex(0xd8ecff);
      cityCyan.intensity = 0.85 * pulse;
      cityWarm.color.setHex(0xffe8c8);
      cityWarm.intensity = 1.15 * pulse;
    } else {
      cityCyan.color.copy(s.cPillarPrimary);
      cityCyan.intensity = 3.1 * pulse;
      cityWarm.color.copy(s.cPillarSecondary);
      cityWarm.intensity = 2.9 * pulse;
    }

    for (const b of beacons) {
      b.sp.material.opacity = (0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 2.6 + b.ph))) * (1.0 - 0.35 * s.skyDim);
    }

    rainMat.opacity = clamp01(0.26 * s.nearInt * (1.0 - 0.25 * s.skyDim));
    const pos = rainGeo.attributes.position.array;
    for (let i = 0; i < rainCount; i++) {
      const r = rainData[i];
      const y = ((r.y - t * r.spd * s.depthM) % 8.2 + 8.2) % 8.2;
      const x = r.x - (8.2 - y) * 0.06;
      pos[i * 6 + 0] = x;
      pos[i * 6 + 1] = y;
      pos[i * 6 + 2] = r.z;
      pos[i * 6 + 3] = x + 0.025;
      pos[i * 6 + 4] = y + r.len;
      pos[i * 6 + 5] = r.z;
    }
    rainGeo.attributes.position.needsUpdate = true;
    if (cinema && isMorning) {
      skylineRimLight.intensity *= .31;
      skylineCounterRim.intensity *= .36;
      floorMat.color.setHex(0xc4a594);
      if (photoSkylineMat) photoSkylineMat.opacity = .86;
    }
    updateBokeh(t, cinema ? 0 : bokehStrength);
  }

  return { group: stageGroup, update, ready };
}

export function createMorningMetropolisStage3D(scene, plan = {}) {
  const morningPlan = {
    ...plan,
    world_spec: {
      ...(plan && plan.world_spec ? plan.world_spec : {}),
      city_mode: 'morning_clear',
    },
  };
  return createRainyMetropolisStage3D(scene, morningPlan);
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

export const ATELIER_LIGHTING_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x16111c), skyMid: new THREE.Color(0x3f262a), skyLow: new THREE.Color(0x7e4d34),
    fog: new THREE.Color(0x201415), fogDensity: 0.020,
    primary: new THREE.Color(0xf6be74), secondary: new THREE.Color(0xffe0aa), accent: new THREE.Color(0xffb468),
    hemiSky: new THREE.Color(0xffe1ba), hemiGround: new THREE.Color(0x211412), hemiInt: 1.15,
    keyColor: new THREE.Color(0xfff1dc), keyInt: 2.25, keyPos: new THREE.Vector3(2.4, 3.9, 3.8),
    rimColor: new THREE.Color(0xffc980), rimInt: 3.25, rimPos: new THREE.Vector3(-2.6, 4.1, -2.5),
    fillColor: new THREE.Color(0xffb870), fillInt: 0.48, exposure: 1.10,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x1d131a), skyMid: new THREE.Color(0x553028), skyLow: new THREE.Color(0xab6b3c),
    fog: new THREE.Color(0x291815), fogDensity: 0.017,
    primary: new THREE.Color(0xffd27a), secondary: new THREE.Color(0xfff0c8), accent: new THREE.Color(0xffc168),
    hemiSky: new THREE.Color(0xffeec8), hemiGround: new THREE.Color(0x291814), hemiInt: 1.24,
    keyColor: new THREE.Color(0xfff6e5), keyInt: 2.42, keyPos: new THREE.Vector3(2.0, 4.3, 4.0),
    rimColor: new THREE.Color(0xffd166), rimInt: 3.70, rimPos: new THREE.Vector3(-2.2, 4.4, -2.5),
    fillColor: new THREE.Color(0xffcc7a), fillInt: 0.72, exposure: 1.15,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x160c10), skyMid: new THREE.Color(0x3e1c1a), skyLow: new THREE.Color(0x763423),
    fog: new THREE.Color(0x241110), fogDensity: 0.023,
    primary: new THREE.Color(0xf9844a), secondary: new THREE.Color(0xffc078), accent: new THREE.Color(0xf97316),
    hemiSky: new THREE.Color(0xffcfa8), hemiGround: new THREE.Color(0x20100e), hemiInt: 1.08,
    keyColor: new THREE.Color(0xffe7cf), keyInt: 2.18, keyPos: new THREE.Vector3(3.1, 3.3, 3.3),
    rimColor: new THREE.Color(0xf9844a), rimInt: 3.80, rimPos: new THREE.Vector3(-3.0, 3.6, -2.2),
    fillColor: new THREE.Color(0xf97316), fillInt: 0.76, exposure: 1.09,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x15111b), skyMid: new THREE.Color(0x41282a), skyLow: new THREE.Color(0x845539),
    fog: new THREE.Color(0x211515), fogDensity: 0.018,
    primary: new THREE.Color(0xfde68a), secondary: new THREE.Color(0xffd6a5), accent: new THREE.Color(0xf5b971),
    hemiSky: new THREE.Color(0xffe6c4), hemiGround: new THREE.Color(0x221513), hemiInt: 1.18,
    keyColor: new THREE.Color(0xfff4e4), keyInt: 2.24, keyPos: new THREE.Vector3(2.2, 4.0, 3.9),
    rimColor: new THREE.Color(0xfcd38d), rimInt: 3.10, rimPos: new THREE.Vector3(-2.4, 4.0, -2.7),
    fillColor: new THREE.Color(0xfde68a), fillInt: 0.54, exposure: 1.11,
  },
};

export function createWarmAtelierStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  const baseP = ATELIER_LIGHTING_PRESETS.establish_cool;
  scene.fog = new THREE.FogExp2(baseP.fog.getHex(), baseP.fogDensity);

  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // 1. Warm amber dusk / sunset study sky + soft golden orb + depth haze
  const sky = createSkyBackdrop(baseP.skyTop.getHex(), baseP.skyMid.getHex(), baseP.skyLow.getHex());
  farGroup.add(sky.mesh);
  const hazeLayers = createDepthHazeCurtains(farGroup, [
    { z: -8.0, w: 22, h: 10.5, y: 2.8, baseAlpha: 0.11, color: 0x4b2a22 },
    { z: -15.0, w: 32, h: 14.0, y: 3.6, baseAlpha: 0.16, color: 0x5c3426 },
  ]);

  const sunGlowMat = new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 240, 200, 0.90)'],
      [0.24, 'rgba(255, 200, 125, 0.42)'],
      [0.62, 'rgba(235, 130, 72, 0.14)'],
      [1.0, 'rgba(120, 50, 30, 0.0)'],
    ]),
    transparent: true, opacity: 0.72, blending: THREE.AdditiveBlending, depthWrite: false, fog: false,
  });
  const sunGlow = new THREE.Sprite(sunGlowMat);
  sunGlow.scale.set(6.2, 6.2, 1);
  sunGlow.position.set(3.2, 6.2, -26.0);
  farGroup.add(sunGlow);

  // 2. Classical Warm Walnut Colonnade & Warm-Lit Bookshelf Niches
  const colonnade = new THREE.Group();
  const pillarMat = new THREE.MeshStandardMaterial({ color: 0x3a241d, roughness: 0.64, metalness: 0.12 });
  const shelfTex = makeBookshelfTexture(73);
  const shelfMat = new THREE.MeshStandardMaterial({
    map: shelfTex,
    emissiveMap: shelfTex,
    emissive: new THREE.Color(0xffb468),
    emissiveIntensity: 0.42,
    roughness: 0.80,
  });
  const sconceMats = [];
  for (let i = -3; i <= 3; i++) {
    const px = (i + 0.5) * 3.1;
    const col = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 5.4, 14), pillarMat);
    col.position.set(px, 2.7, -5.2);
    colonnade.add(col);
    if (i < 3) {
      const panel = new THREE.Mesh(new THREE.PlaneGeometry(2.65, 3.6), shelfMat);
      panel.position.set(px + 1.55, 1.85, -6.2);
      colonnade.add(panel);
    }
    const sm = new THREE.SpriteMaterial({
      map: makeRadialSpriteTexture([
        [0.0, 'rgba(255, 232, 175, 0.92)'],
        [0.35, 'rgba(255, 178, 95, 0.36)'],
        [1.0, 'rgba(180, 90, 40, 0.0)'],
      ], 128),
      transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false,
    });
    const sconce = new THREE.Sprite(sm);
    sconce.scale.set(1.4, 1.4, 1);
    sconce.position.set(px, 2.35, -4.9);
    colonnade.add(sconce);
    sconceMats.push(sm);
  }
  midGroup.add(colonnade);

  // 3. Diagonal Volumetric Golden Sunbeams (God Rays across the atelier)
  const rayUniforms = {
    uTime: { value: 0.0 },
    uColor: { value: new THREE.Color(0xffcc7a) },
    uGain: { value: 0.24 },
    uSkyDim: { value: 0.0 },
  };
  const rayMat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: rayUniforms,
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uColor;
      uniform float uGain;
      uniform float uSkyDim;
      varying vec2 vUv;
      void main() {
        float w = pow(max(0.0, sin(vUv.x * 3.14159265)), 2.4);
        float l = smoothstep(0.0, 0.20, vUv.y) * smoothstep(1.0, 0.15, vUv.y);
        float breathe = 0.85 + 0.15 * sin(uTime * 1.0 + vUv.x * 4.0);
        float skyBand = smoothstep(0.32, 0.54, vUv.y) * smoothstep(0.95, 0.72, vUv.y);
        float safeMask = 1.0 - skyBand * clamp(uSkyDim, 0.0, 1.0) * 0.45;
        gl_FragColor = vec4(uColor, w * l * breathe * uGain * safeMask);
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
  midGroup.add(raysGroup);

  // 4. Warm Walnut Atelier Floor + Optional Actor Pool
  const floorMap = makeWarmWoodFloorTextures();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    emissive: 0x1a0f0d,
    emissiveIntensity: 0.36,
    roughness: 0.42,
    metalness: 0.14,
    envMapIntensity: 0.65,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 32), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  midGroup.add(floor);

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
  midGroup.add(warmFloorGlow);

  // 5. Near-Layer Walnut Arch Framing Columns (far margins |x| >= 2.72) + Floating Golden Dust Motes
  const nearCols = [];
  for (const side of [-1, 1]) {
    const cMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.20, 5.2, 12), pillarMat);
    cMesh.position.set(side * 2.75, 2.6, -0.55);
    nearGroup.add(cMesh);
    nearCols.push({ mesh: cMesh, bx: side * 2.75 });
  }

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
  const dustMat = new THREE.PointsMaterial({
    size: 0.10,
    color: 0xffffff,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 240, 195, 1.0)'],
      [0.45, 'rgba(255, 196, 110, 0.55)'],
      [1.0, 'rgba(255, 160, 80, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.82, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const dust = new THREE.Points(dGeo, dustMat);
  nearGroup.add(dust);

  const amberKey = new THREE.PointLight(0xffcb84, 3.4, 13.5, 1.45);
  amberKey.position.set(2.8, 4.0, -1.0);
  const softFill = new THREE.PointLight(0xffe4be, 2.2, 12.5, 1.5);
  softFill.position.set(-2.8, 3.4, -1.2);
  scene.add(amberKey, softFill);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 214, 130, 0.40)', 'rgba(245, 165, 85, 0.20)', 'rgba(255, 214, 130, 0.28)'],
    ['rgba(255, 238, 195, 0.34)', 'rgba(235, 145, 95, 0.16)', 'rgba(255, 224, 165, 0.24)'],
    7077
  );
  const driver = createWorldLightingDriver(ATELIER_LIGHTING_PRESETS, { scene, sky, hazeLayers, floorMat });

  function update({ t, cx = 0, rx = 0, mouth = 0, showActor = true, bokehStrength = 0.0, worldState = null, worldSpec = null, lights = null, renderer = null }) {
    const s = driver.apply({ worldState, worldSpec, showActor, lights, renderer });
    farGroup.visible = s.farInt > 0.01;
    midGroup.visible = s.midInt > 0.01;
    nearGroup.visible = s.nearInt > 0.01;

    colonnade.position.x = -((cx * 0.32) % 3.1);
    raysGroup.position.x = -((cx * 0.18) % 2.4);
    rayUniforms.uTime.value = t * s.depthM;
    rayUniforms.uColor.value.copy(s.cPillarPrimary);
    rayUniforms.uGain.value = clamp01(0.24 * s.atm * s.rimGain);
    rayUniforms.uSkyDim.value = s.skyDim;

    sunGlowMat.opacity = clamp01(0.68 * s.farInt * (1.0 - 0.38 * s.skyDim));
    shelfMat.emissive.copy(s.cPillarAccent);
    shelfMat.emissiveIntensity = 0.38 * s.rimGain * (1.0 - 0.24 * s.skyDim);
    for (const sm of sconceMats) {
      sm.color.copy(s.cPillarPrimary).lerp(new THREE.Color(0xffffff), 0.35);
      sm.opacity = clamp01(0.82 * s.rimGain * (1.0 - 0.28 * s.skyDim));
    }

    floorMap.offset.x = cx * (20 / 80);
    warmFloorGlow.visible = Boolean(showActor);
    if (showActor) {
      warmFloorGlow.position.x = rx - cx;
      warmFloorGlow.material.opacity = 0.65 + 0.18 * mouth;
    }

    for (const nc of nearCols) nc.mesh.position.x = nc.bx - cx * 0.45;
    amberKey.color.copy(s.cPillarPrimary);
    amberKey.intensity = 3.2 * (0.94 + 0.06 * Math.sin(t * 1.4));
    softFill.color.copy(s.cPillarSecondary);

    const arr = dGeo.attributes.position.array;
    for (let i = 0; i < dCount; i++) {
      const b = dBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp * s.depthM + b.ph) * 0.18;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.7 * s.depthM + b.ph) * 0.14;
    }
    dGeo.attributes.position.needsUpdate = true;
    dustMat.opacity = clamp01(0.80 * s.nearInt * (1.0 - 0.30 * s.skyDim));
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

const EDITORIAL_LIGHTING_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x0d0e13), skyMid: new THREE.Color(0x1a1d24), skyLow: new THREE.Color(0x2b2f38),
    fog: new THREE.Color(0x14161c), fogDensity: 0.018,
    primary: new THREE.Color(0xf8f6f2), secondary: new THREE.Color(0xe11d48), accent: new THREE.Color(0xf43f5e),
    hemiSky: new THREE.Color(0xeef2f7), hemiGround: new THREE.Color(0x14161c), hemiInt: 1.15,
    keyColor: new THREE.Color(0xfffaf2), keyInt: 2.30, keyPos: new THREE.Vector3(2.4, 4.0, 3.8),
    rimColor: new THREE.Color(0xe2e8f0), rimInt: 3.10, rimPos: new THREE.Vector3(-2.6, 4.1, -2.5),
    fillColor: new THREE.Color(0xf43f5e), fillInt: 0.32, exposure: 1.10,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x111218), skyMid: new THREE.Color(0x242730), skyLow: new THREE.Color(0x3a3d47),
    fog: new THREE.Color(0x1a1c24), fogDensity: 0.016,
    primary: new THREE.Color(0xfff9ee), secondary: new THREE.Color(0xf43f5e), accent: new THREE.Color(0xfb7185),
    hemiSky: new THREE.Color(0xfff8ee), hemiGround: new THREE.Color(0x1a1c24), hemiInt: 1.24,
    keyColor: new THREE.Color(0xfffcf5), keyInt: 2.46, keyPos: new THREE.Vector3(2.0, 4.4, 4.0),
    rimColor: new THREE.Color(0xffffff), rimInt: 3.50, rimPos: new THREE.Vector3(-2.2, 4.4, -2.5),
    fillColor: new THREE.Color(0xfb7185), fillInt: 0.55, exposure: 1.15,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x0c0b10), skyMid: new THREE.Color(0x20171f), skyLow: new THREE.Color(0x3c1f29),
    fog: new THREE.Color(0x171117), fogDensity: 0.022,
    primary: new THREE.Color(0xffeef2), secondary: new THREE.Color(0xff3b5c), accent: new THREE.Color(0xe11d48),
    hemiSky: new THREE.Color(0xffdde4), hemiGround: new THREE.Color(0x1a1116), hemiInt: 1.08,
    keyColor: new THREE.Color(0xfff0f2), keyInt: 2.20, keyPos: new THREE.Vector3(3.1, 3.4, 3.3),
    rimColor: new THREE.Color(0xff3b5c), rimInt: 3.85, rimPos: new THREE.Vector3(-3.0, 3.6, -2.2),
    fillColor: new THREE.Color(0xe11d48), fillInt: 0.78, exposure: 1.09,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x0e1015), skyMid: new THREE.Color(0x1d2027), skyLow: new THREE.Color(0x30343e),
    fog: new THREE.Color(0x15181f), fogDensity: 0.017,
    primary: new THREE.Color(0xf4f6f9), secondary: new THREE.Color(0xe11d48), accent: new THREE.Color(0xf43f5e),
    hemiSky: new THREE.Color(0xeff4fa), hemiGround: new THREE.Color(0x16181f), hemiInt: 1.18,
    keyColor: new THREE.Color(0xfffaf4), keyInt: 2.26, keyPos: new THREE.Vector3(2.2, 4.0, 3.9),
    rimColor: new THREE.Color(0xdbe4f0), rimInt: 3.00, rimPos: new THREE.Vector3(-2.4, 4.0, -2.7),
    fillColor: new THREE.Color(0xf43f5e), fillInt: 0.36, exposure: 1.11,
  },
};

export function createEditorialStudioStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  const baseP = EDITORIAL_LIGHTING_PRESETS.establish_cool;
  scene.fog = new THREE.FogExp2(baseP.fog.getHex(), baseP.fogDensity);

  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // 1. Matte graphite-charcoal cyclorama backdrop + subtle depth haze
  const sky = createSkyBackdrop(baseP.skyTop.getHex(), baseP.skyMid.getHex(), baseP.skyLow.getHex());
  farGroup.add(sky.mesh);
  const hazeLayers = createDepthHazeCurtains(farGroup, [
    { z: -7.5, w: 20, h: 10.0, y: 2.8, baseAlpha: 0.10, color: 0x1e2028 },
    { z: -14.0, w: 30, h: 14.0, y: 3.4, baseAlpha: 0.15, color: 0x262932 },
  ]);

  // 2. Two-Row Overhead Suspended Softbox Light Array + Subtle Downward Volumetric Cones
  const rigGroup = new THREE.Group();
  const housingMat = new THREE.MeshStandardMaterial({ color: 0x1c1e26, roughness: 0.42, metalness: 0.65 });
  const diffuserMat = new THREE.MeshBasicMaterial({ color: 0xfaf7f2 });
  const coneUniforms = { uTime: { value: 0.0 }, uColor: { value: new THREE.Color(0xfaf6f0) }, uGain: { value: 0.13 }, uSkyDim: { value: 0.0 } };
  const coneMat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: coneUniforms,
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uColor;
      uniform float uGain;
      uniform float uSkyDim;
      varying vec2 vUv;
      void main() {
        float w = pow(max(0.0, sin(vUv.x * 3.14159265)), 1.9);
        float v = smoothstep(0.0, 0.35, vUv.y) * smoothstep(1.0, 0.12, vUv.y);
        float breathe = 0.90 + 0.10 * sin(uTime * 0.8 + vUv.x * 3.0);
        float skyBand = smoothstep(0.32, 0.54, vUv.y) * smoothstep(0.95, 0.72, vUv.y);
        float safeMask = 1.0 - skyBand * clamp(uSkyDim, 0.0, 1.0) * 0.42;
        gl_FragColor = vec4(uColor, w * v * breathe * uGain * safeMask);
      }
    `,
  });

  for (const rowZ of [-3.2, -7.4]) {
    const scaleRow = rowZ < -5 ? 1.15 : 1.0;
    for (const bx of [-2.8, 0.0, 2.8]) {
      const housing = new THREE.Mesh(new THREE.BoxGeometry(1.85 * scaleRow, 0.12, 0.72), housingMat);
      housing.position.set(bx * scaleRow, 5.8, rowZ);
      rigGroup.add(housing);
      const diffuser = new THREE.Mesh(new THREE.PlaneGeometry(1.72 * scaleRow, 0.58), diffuserMat);
      diffuser.rotation.x = Math.PI * 0.5;
      diffuser.position.set(bx * scaleRow, 5.73, rowZ);
      rigGroup.add(diffuser);
      if (rowZ > -5) {
        const cone = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 6.2), coneMat);
        cone.position.set(bx, 2.8, rowZ - 0.2);
        rigGroup.add(cone);
      }
    }
  }

  // Architectural matte acoustic slats flanking left/right + signature crimson vertical hairline & horizon bar
  const slatMat = new THREE.MeshStandardMaterial({ color: 0x222530, roughness: 0.65, metalness: 0.22 });
  const crimsonMat = new THREE.MeshBasicMaterial({ color: 0xe11d48 });
  for (const side of [-1, 1]) {
    for (let k = 0; k < 5; k++) {
      const slat = new THREE.Mesh(new THREE.BoxGeometry(0.18, 5.6, 0.14), slatMat);
      slat.position.set(side * (2.95 + k * 0.52), 2.8, -6.4);
      rigGroup.add(slat);
    }
    const vStrip = new THREE.Mesh(new THREE.BoxGeometry(0.032, 4.8, 0.05), crimsonMat);
    vStrip.position.set(side * 2.62, 2.4, -6.2);
    rigGroup.add(vStrip);
  }
  const horizonBar = new THREE.Mesh(new THREE.BoxGeometry(22, 0.036, 0.08), crimsonMat);
  horizonBar.position.set(0, 0.06, -6.1);
  rigGroup.add(horizonBar);
  const crimsonHaloMat = new THREE.MeshBasicMaterial({
    color: 0xe11d48, transparent: true, opacity: 0.16, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const crimsonHalo = new THREE.Mesh(new THREE.PlaneGeometry(22, 0.72), crimsonHaloMat);
  crimsonHalo.position.set(0, 0.24, -6.05);
  rigGroup.add(crimsonHalo);
  midGroup.add(rigGroup);

  // 3. Minimalist Matte-Gloss Studio Floor + Optional Actor Pool
  const floorMap = makeEditorialStudioFloorTexture();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    emissive: 0x12141a,
    emissiveIntensity: 0.36,
    roughness: 0.42,
    metalness: 0.22,
    envMapIntensity: 0.78,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 32), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  midGroup.add(floor);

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
  midGroup.add(keyPool);

  // 4. Near-Layer Minimal Matte Side Baffles (|x| >= 2.75) + Subtle Monochrome Air Dust
  const nearBaffles = [];
  for (const side of [-1, 1]) {
    const g = new THREE.Group();
    const baffle = new THREE.Mesh(new THREE.BoxGeometry(0.14, 4.6, 0.20), slatMat);
    const edge = new THREE.Mesh(new THREE.BoxGeometry(0.018, 4.4, 0.02), crimsonMat);
    edge.position.set(-side * 0.08, 0, 0.10);
    g.add(baffle, edge);
    g.position.set(side * 2.78, 2.3, -0.5);
    nearGroup.add(g);
    nearBaffles.push({ g, bx: side * 2.78 });
  }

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
  const specksMat = new THREE.PointsMaterial({
    size: 0.065,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 255, 255, 0.9)'],
      [0.5, 'rgba(220, 224, 232, 0.35)'],
      [1.0, 'rgba(255, 255, 255, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.52, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  nearGroup.add(new THREE.Points(pGeo, specksMat));

  const studioKey = new THREE.PointLight(0xfff6eb, 3.4, 14.0, 1.45);
  studioKey.position.set(2.8, 4.3, -0.6);
  const coolFill = new THREE.PointLight(0xdce8ff, 2.0, 13.0, 1.5);
  coolFill.position.set(-2.8, 3.8, -0.8);
  const crimsonRim = new THREE.PointLight(0xf43f5e, 1.45, 12.0, 1.5);
  crimsonRim.position.set(0.0, 3.2, -4.6);
  scene.add(studioKey, coolFill, crimsonRim);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(255, 250, 245, 0.34)', 'rgba(200, 205, 215, 0.16)', 'rgba(255, 255, 255, 0.24)'],
    ['rgba(244, 63, 94, 0.36)', 'rgba(225, 29, 72, 0.16)', 'rgba(251, 113, 133, 0.22)'],
    8101
  );
  const driver = createWorldLightingDriver(EDITORIAL_LIGHTING_PRESETS, { scene, sky, hazeLayers, floorMat });

  function update({ t, cx = 0, rx = 0, mouth = 0, showActor = true, bokehStrength = 0.0, worldState = null, worldSpec = null, lights = null, renderer = null }) {
    const s = driver.apply({ worldState, worldSpec, showActor, lights, renderer });
    farGroup.visible = s.farInt > 0.01;
    midGroup.visible = s.midInt > 0.01;
    nearGroup.visible = s.nearInt > 0.01;

    rigGroup.position.x = -((cx * 0.22) % 2.8);
    coneUniforms.uTime.value = t * s.depthM;
    coneUniforms.uColor.value.copy(s.cPillarPrimary);
    coneUniforms.uGain.value = clamp01(0.13 * s.atm * s.rimGain);
    coneUniforms.uSkyDim.value = s.skyDim;

    crimsonMat.color.copy(s.cPillarSecondary);
    crimsonHaloMat.color.copy(s.cPillarSecondary);
    crimsonHaloMat.opacity = clamp01((0.14 + 0.04 * Math.sin(t * 1.4)) * s.rimGain * s.atm);
    crimsonRim.color.copy(s.cPillarSecondary);
    crimsonRim.intensity = 1.45 * s.atm * s.rimGain;
    studioKey.color.copy(s.cPillarPrimary);

    floorMap.offset.x = cx * (18 / 80);
    keyPool.visible = Boolean(showActor);
    if (showActor) {
      keyPool.position.x = rx - cx;
      keyPool.material.opacity = 0.72 + 0.18 * mouth;
    }

    for (const nb of nearBaffles) nb.g.position.x = nb.bx - cx * 0.45;
    const arr = pGeo.attributes.position.array;
    for (let i = 0; i < pCount; i++) {
      const b = pBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp * s.depthM + b.ph) * 0.14;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.7 * s.depthM + b.ph) * 0.10;
    }
    pGeo.attributes.position.needsUpdate = true;
    specksMat.opacity = clamp01(0.52 * s.nearInt * (1.0 - 0.28 * s.skyDim));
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

  ctx.fillStyle = '#091813';
  ctx.fillRect(0, 0, s, s);

  // Subtle brushed obsidian-jade metallic floor sheen (prevents crushed dead black)
  const g = ctx.createLinearGradient(0, 0, s, s);
  g.addColorStop(0.0, 'rgba(24, 78, 60, 0.16)');
  g.addColorStop(0.5, 'rgba(10, 32, 24, 0.04)');
  g.addColorStop(1.0, 'rgba(32, 92, 70, 0.14)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, s, s);

  // Subtle emerald tactical coordinate grid
  ctx.strokeStyle = 'rgba(24, 210, 148, 0.22)';
  ctx.lineWidth = 1.2;
  for (let i = 0; i <= s; i += 64) {
    ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, s); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(s, i); ctx.stroke();
  }
  // Amber major grid crosshairs
  ctx.strokeStyle = 'rgba(245, 175, 48, 0.36)';
  ctx.lineWidth = 1.6;
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(s, 0); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, s); ctx.stroke();
  ctx.fillStyle = 'rgba(251, 198, 62, 0.72)';
  ctx.fillRect(0, 0, 6, 6);

  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(22, 10);
  map.anisotropy = 8;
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

const WARROOM_LIGHTING_PRESETS = {
  // All 4 states preserve the signature Emerald-Obsidian + Warm Amber-Gold identity of 05_macro_warroom,
  // evolving smoothly through atmospheric depth, emerald glow, and amber-gold tactical accent energy.
  establish_cool: {
    skyTop: new THREE.Color(0x030c09),
    skyMid: new THREE.Color(0x082018),
    skyLow: new THREE.Color(0x11362b),
    fog: new THREE.Color(0x061812),
    fogDensity: 0.018,
    primary: new THREE.Color(0x10b981),    // core emerald
    secondary: new THREE.Color(0x34d399),  // mint jade
    accent: new THREE.Color(0xd99b26),     // restrained brass amber
    radarGain: 0.90,
    coreOpacity: 0.44,
    hemiSky: new THREE.Color(0xa6f4d8),
    hemiGround: new THREE.Color(0x091c15),
    hemiInt: 1.16,
    keyColor: new THREE.Color(0xeafff7),
    keyInt: 2.25,
    keyPos: new THREE.Vector3(-2.5, 3.8, 4.0),
    rimColor: new THREE.Color(0x10b981),
    rimInt: 3.35,
    rimPos: new THREE.Vector3(2.8, 4.2, -2.6),
    fillColor: new THREE.Color(0xf59e0b),
    fillInt: 0.34,
    exposure: 1.12,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x040f0c),
    skyMid: new THREE.Color(0x0c2920),
    skyLow: new THREE.Color(0x194536),
    fog: new THREE.Color(0x081f17),
    fogDensity: 0.016,
    primary: new THREE.Color(0x14d498),    // luminous emerald-jade
    secondary: new THREE.Color(0x5eead4),  // bright jade highlight
    accent: new THREE.Color(0xfbbf24),     // elevated amber-gold orbital & beacon glow
    radarGain: 1.06,
    coreOpacity: 0.54,
    hemiSky: new THREE.Color(0xcffae8),
    hemiGround: new THREE.Color(0x0c231b),
    hemiInt: 1.24,
    keyColor: new THREE.Color(0xf6fff9),
    keyInt: 2.40,
    keyPos: new THREE.Vector3(-1.9, 4.3, 4.2),
    rimColor: new THREE.Color(0x34d399),
    rimInt: 3.85,
    rimPos: new THREE.Vector3(2.3, 4.5, -2.5),
    fillColor: new THREE.Color(0xfbbf24),
    fillInt: 0.68,
    exposure: 1.16,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x020a08),
    skyMid: new THREE.Color(0x081d17),
    skyLow: new THREE.Color(0x183126),
    fog: new THREE.Color(0x071913),
    fogDensity: 0.023,
    primary: new THREE.Color(0x0ea976),    // deep tactical emerald
    secondary: new THREE.Color(0xf59e0b),  // heightened amber-gold alert
    accent: new THREE.Color(0xfb923c),     // crisp amber-copper alert beacons & outer radar
    radarGain: 1.14,
    coreOpacity: 0.50,
    hemiSky: new THREE.Color(0xbcebd8),
    hemiGround: new THREE.Color(0x0c1b15),
    hemiInt: 1.10,
    keyColor: new THREE.Color(0xf4f8ee),
    keyInt: 2.22,
    keyPos: new THREE.Vector3(-3.3, 3.3, 3.5),
    rimColor: new THREE.Color(0xf59e0b),
    rimInt: 3.75,
    rimPos: new THREE.Vector3(3.1, 3.6, -2.2),
    fillColor: new THREE.Color(0xfb923c),
    fillInt: 0.78,
    exposure: 1.11,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x030c0a),
    skyMid: new THREE.Color(0x09231d),
    skyLow: new THREE.Color(0x143b33),
    fog: new THREE.Color(0x071915),
    fogDensity: 0.015,
    primary: new THREE.Color(0x2dd4bf),    // serene jade-aqua
    secondary: new THREE.Color(0x34d399),  // soft emerald
    accent: new THREE.Color(0xfcd34d),     // calm champagne-amber
    radarGain: 0.88,
    coreOpacity: 0.42,
    hemiSky: new THREE.Color(0xbff6ea),
    hemiGround: new THREE.Color(0x0a1e19),
    hemiInt: 1.18,
    keyColor: new THREE.Color(0xf0fffb),
    keyInt: 2.22,
    keyPos: new THREE.Vector3(-2.2, 3.9, 4.1),
    rimColor: new THREE.Color(0x5eead4),
    rimInt: 3.15,
    rimPos: new THREE.Vector3(2.4, 4.0, -2.8),
    fillColor: new THREE.Color(0xfcd34d),
    fillInt: 0.46,
    exposure: 1.13,
  },
};

export function createMacroWarroomStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  const baseP = WARROOM_LIGHTING_PRESETS.establish_cool;
  scene.fog = new THREE.FogExp2(baseP.fog.getHex(), baseP.fogDensity);

  // Explicit 3-tier spatial depth hierarchy: farGroup -> midGroup -> nearGroup
  // Preserves the open, airy, emerald-obsidian panoramic command-room aesthetic of 05_macro_warroom
  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // ==================== FAR LAYER (z = -9.5 .. -32.0) ====================
  // 1. Deep obsidian-emerald strategic command sky with sky-stage readability veil
  const sky = createSkyBackdrop(baseP.skyTop.getHex(), baseP.skyMid.getHex(), baseP.skyLow.getHex());
  farGroup.add(sky.mesh);

  // Delicate distant tactical star/satellite field
  const starRng = mulberry32(5211);
  const starCount = 190;
  const starPos = new Float32Array(starCount * 3);
  for (let i = 0; i < starCount; i++) {
    starPos[i * 3 + 0] = (starRng() - 0.5) * 44;
    starPos[i * 3 + 1] = 2.4 + starRng() * 16.5;
    starPos[i * 3 + 2] = -27 - starRng() * 3;
  }
  const starGeo = new THREE.BufferGeometry();
  starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
  const starMat = new THREE.PointsMaterial({
    color: 0xa7f3d0,
    size: 0.10,
    transparent: true,
    opacity: 0.62,
    depthWrite: false,
    fog: false,
  });
  farGroup.add(new THREE.Points(starGeo, starMat));

  // 2. Signature Airy Translucent 3D Holographic Geopolitical Globe + Dual Orbital Rings + Amber Hub Beacons
  const globeGroup = new THREE.Group();
  globeGroup.position.set(0, 3.05, -9.8);

  // Translucent dark-emerald glass core with subtle Fresnel limb & lat/lon shimmer (airy, never heavy/opaque!)
  const globeCoreUniforms = {
    uBaseColor: { value: new THREE.Color(0x061e16) },
    uRimColor: { value: new THREE.Color(0x10b981) },
    uRimStrength: { value: 0.78 },
    uOpacity: { value: 0.46 },
  };
  const globeCoreMat = new THREE.ShaderMaterial({
    uniforms: globeCoreUniforms,
    transparent: true,
    depthWrite: false,
    vertexShader: `
      varying vec3 vNormalV;
      varying vec3 vViewPos;
      varying vec2 vUv;
      void main() {
        vUv = uv;
        vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
        vViewPos = -mvPos.xyz;
        vNormalV = normalize(normalMatrix * normal);
        gl_Position = projectionMatrix * mvPos;
      }
    `,
    fragmentShader: `
      uniform vec3 uBaseColor;
      uniform vec3 uRimColor;
      uniform float uRimStrength;
      uniform float uOpacity;
      varying vec3 vNormalV;
      varying vec3 vViewPos;
      varying vec2 vUv;
      void main() {
        vec3 N = normalize(vNormalV);
        vec3 V = normalize(vViewPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        float fresnel = pow(max(0.0, 1.0 - ndv), 2.5) * uRimStrength;
        float lat = smoothstep(0.055, 0.0, abs(fract(vUv.y * 12.0) - 0.5)) * 0.18;
        float lon = smoothstep(0.045, 0.0, abs(fract(vUv.x * 20.0) - 0.5)) * 0.14;
        vec3 col = uBaseColor + uRimColor * (fresnel * 0.85 + (lat + lon) * uRimStrength * 0.42);
        float alpha = clamp(uOpacity * (0.45 + 0.55 * fresnel) + (lat + lon) * 0.18, 0.0, 0.82);
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }
    `,
  });
  const globeCore = new THREE.Mesh(new THREE.SphereGeometry(2.72, 32, 22), globeCoreMat);
  globeGroup.add(globeCore);

  // Crisp signature emerald wireframe geodesic globe shell
  const globeWireMat = new THREE.LineBasicMaterial({ color: 0x10b981, transparent: true, opacity: 0.30 });
  const globeWire = new THREE.LineSegments(
    new THREE.WireframeGeometry(new THREE.SphereGeometry(2.82, 24, 16)),
    globeWireMat
  );
  globeGroup.add(globeWire);

  // Fine slender 3D metallic strategic orbital rings (amber-gold & emerald)
  const ringMatA = new THREE.MeshStandardMaterial({
    color: 0x2a2414,
    emissive: 0xf59e0b,
    emissiveIntensity: 0.78,
    roughness: 0.28,
    metalness: 0.84,
    transparent: true,
    opacity: 0.72,
  });
  const eqRing = new THREE.Mesh(new THREE.TorusGeometry(3.26, 0.022, 10, 84), ringMatA);
  eqRing.rotation.x = Math.PI * 0.44;
  eqRing.rotation.y = 0.22;
  globeGroup.add(eqRing);

  const ringMatB = new THREE.MeshStandardMaterial({
    color: 0x102921,
    emissive: 0x34d399,
    emissiveIntensity: 0.68,
    roughness: 0.28,
    metalness: 0.82,
    transparent: true,
    opacity: 0.58,
  });
  const orbitRingB = new THREE.Mesh(new THREE.TorusGeometry(3.66, 0.018, 10, 84), ringMatB);
  orbitRingB.rotation.x = Math.PI * 0.58;
  orbitRingB.rotation.z = -0.35;
  globeGroup.add(orbitRingB);

  // 20 Strategic glowing amber-gold hub beacons scattered across the 3D globe surface
  const bRng = mulberry32(5252);
  const beaconMat = new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 246, 205, 1.0)'],
      [0.42, 'rgba(251, 191, 36, 0.72)'],
      [1.0, 'rgba(245, 158, 11, 0.0)'],
    ], 64),
    color: 0xffffff,
    transparent: true,
    opacity: 0.88,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  for (let i = 0; i < 20; i++) {
    const phi = Math.acos(2 * bRng() - 1);
    const theta = bRng() * Math.PI * 2;
    const sp = new THREE.Sprite(beaconMat);
    const sz = 0.20 + bRng() * 0.14;
    sp.scale.set(sz, sz, 1);
    sp.position.set(
      2.84 * Math.sin(phi) * Math.cos(theta),
      2.84 * Math.cos(phi),
      2.84 * Math.sin(phi) * Math.sin(theta)
    );
    globeGroup.add(sp);
  }

  // Soft atmospheric emerald aura behind the globe
  const globeGlowMat = new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(52, 211, 153, 0.44)'],
      [0.45, 'rgba(16, 185, 129, 0.18)'],
      [1.0, 'rgba(4, 18, 13, 0.0)'],
    ], 256),
    color: 0xffffff,
    transparent: true,
    opacity: 0.44,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    fog: false,
  });
  const globeGlow = new THREE.Sprite(globeGlowMat);
  globeGlow.scale.set(8.6, 8.6, 1);
  globeGroup.add(globeGlow);
  farGroup.add(globeGroup);

  // Subtle emerald atmospheric depth haze sheets for aerial perspective & DOF separation
  const hazeLayers = [];
  const hazeTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 0.86)'],
    [0.52, 'rgba(255, 255, 255, 0.34)'],
    [1.0, 'rgba(255, 255, 255, 0.0)'],
  ], 256);
  for (const hs of [
    { z: -6.2, w: 18, h: 11, y: 3.1, baseAlpha: 0.10 },
    { z: -11.8, w: 26, h: 15, y: 3.6, baseAlpha: 0.16 },
    { z: -19.5, w: 38, h: 20, y: 4.2, baseAlpha: 0.22 },
  ]) {
    const hMat = new THREE.MeshBasicMaterial({
      map: hazeTex,
      color: 0x0b2d22,
      transparent: true,
      opacity: hs.baseAlpha,
      blending: THREE.NormalBlending,
      depthWrite: false,
      fog: false,
    });
    const hPlane = new THREE.Mesh(new THREE.PlaneGeometry(hs.w, hs.h), hMat);
    hPlane.position.set(0, hs.y, hs.z);
    farGroup.add(hPlane);
    hazeLayers.push({ mesh: hPlane, mat: hMat, baseAlpha: hs.baseAlpha });
  }

  // ==================== MID LAYER (z = -3.2 .. -12.0) ====================
  // 3. Multi-Depth Curved Panoramic Tactical Telemetry Arc Wall (true 3D curved screens, zero bulky arches!)
  const arcTex = makeWarroomTelemetryArcTexture();
  const arcsGroup = new THREE.Group();
  const arcScreens = [];
  const arcFloorReflTex = makeRadialSpriteTexture([
    [0.0, 'rgba(255, 255, 255, 0.45)'],
    [0.5, 'rgba(255, 255, 255, 0.14)'],
    [1.0, 'rgba(255, 255, 255, 0.0)'],
  ], 128);

  // Two concentric curved holographic telemetry tiers wrapping the panoramic command deck
  const arcSpecs = [
    // Inner flanking curved consoles (closest to action, clear outside center sky-stage)
    { radius: 4.3, height: 4.3, arcLen: 0.50, thetaStart: Math.PI * 0.72, y: 2.30, zOff: -1.8, fade: 1.0, ph: 0.2 },
    { radius: 4.3, height: 4.3, arcLen: 0.50, thetaStart: -Math.PI * 0.72 - 0.50, y: 2.30, zOff: -1.8, fade: 1.0, ph: 1.7 },
    // Outer deep flanking panoramic telemetry wall (creates deep 3D parallax during camera orbit/dolly!)
    { radius: 6.4, height: 5.4, arcLen: 0.54, thetaStart: Math.PI * 0.74, y: 2.85, zOff: -4.2, fade: 0.64, ph: 3.1 },
    { radius: 6.4, height: 5.4, arcLen: 0.54, thetaStart: -Math.PI * 0.74 - 0.54, y: 2.85, zOff: -4.2, fade: 0.64, ph: 4.5 },
  ];
  for (const sp of arcSpecs) {
    const geo = new THREE.CylinderGeometry(sp.radius, sp.radius, sp.height, 20, 1, true, sp.thetaStart, sp.arcLen);
    const mat = new THREE.MeshBasicMaterial({
      map: arcTex,
      color: 0xffffff,
      transparent: true,
      opacity: 0.62 * sp.fade,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const panel = new THREE.Mesh(geo, mat);
    panel.position.set(0, sp.y, sp.zOff);
    arcsGroup.add(panel);

    // Delicate glowing top/bottom edge rim wires on each curved glass telemetry arc
    const edgeMat = new THREE.LineBasicMaterial({
      color: 0x34d399,
      transparent: true,
      opacity: 0.52 * sp.fade,
    });
    const edgeWire = new THREE.LineSegments(new THREE.EdgesGeometry(geo, 22), edgeMat);
    edgeWire.position.copy(panel.position);
    arcsGroup.add(edgeWire);

    // Soft reflected light pool on tactical floor underneath each curved screen
    const midTheta = sp.thetaStart + sp.arcLen * 0.5;
    const fx = Math.sin(midTheta) * sp.radius * 0.92;
    const fz = Math.cos(midTheta) * sp.radius * 0.92 + sp.zOff;
    const reflMat = new THREE.MeshBasicMaterial({
      map: arcFloorReflTex,
      color: 0x10b981,
      transparent: true,
      opacity: 0.24 * sp.fade,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const refl = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 2.8), reflMat);
    refl.rotation.x = -Math.PI * 0.5;
    refl.position.set(fx, 0.006, fz);
    arcsGroup.add(refl);

    arcScreens.push({ panel, edgeWire, mat, edgeMat, reflMat, fade: sp.fade, baseY: sp.y, ph: sp.ph });
  }
  midGroup.add(arcsGroup);

  // Subtle ambient horizon rim arc behind the telemetry floor (ties far & mid together without bulky pillars)
  const horizonRingMat = new THREE.MeshBasicMaterial({
    color: 0x10b981,
    transparent: true,
    opacity: 0.24,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const horizonRing = new THREE.Mesh(new THREE.RingGeometry(8.2, 8.32, 96), horizonRingMat);
  horizonRing.rotation.x = -Math.PI * 0.5;
  horizonRing.position.set(0, 0.008, -2.5);
  midGroup.add(horizonRing);

  // 4. Open Strategic Sandtable Floor + Upgraded Dual-Tone Live Rotating Emerald/Amber Radar Sweep
  const floorMap = makeWarroomFloorTexture();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    color: 0xdffef2,
    emissive: 0x071b14,
    emissiveIntensity: 0.44,
    roughness: 0.38,
    metalness: 0.36,
    envMapIntensity: 0.92,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 34), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  midGroup.add(floor);

  const radarUniforms = {
    uTime: { value: 0.0 },
    uPrimary: { value: new THREE.Color(0x10b981) },
    uSecondary: { value: new THREE.Color(0xf59e0b) },
    uGain: { value: 0.90 },
  };
  const radarMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: radarUniforms,
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uPrimary;
      uniform vec3 uSecondary;
      uniform float uGain;
      varying vec2 vUv;
      void main() {
        vec2 p = (vUv - 0.5) * 2.0;
        float r = length(p);
        if (r > 1.0) discard;
        float rings = smoothstep(0.022, 0.0, abs(fract(r * 3.5) - 0.5)) * 0.32;
        float outerRing = smoothstep(0.018, 0.0, abs(r - 0.86)) * 0.34;
        float crossH = (smoothstep(0.010, 0.0, abs(p.x)) + smoothstep(0.010, 0.0, abs(p.y))) * 0.12;
        float ang = atan(p.y, p.x);
        float sweep = mod(ang - uTime * 0.62, 6.2831853);
        float beam = exp(-sweep * 4.2) * (1.0 - r * 0.32) * 0.38;
        vec3 col = mix(uPrimary, uSecondary, smoothstep(0.42, 0.96, r));
        float edgeFade = smoothstep(1.0, 0.74, r);
        gl_FragColor = vec4(col, (rings + outerRing + crossH + beam) * edgeFade * uGain);
      }
    `,
  });
  const radarDisc = new THREE.Mesh(new THREE.PlaneGeometry(7.6, 7.6), radarMat);
  radarDisc.rotation.x = -Math.PI * 0.5;
  radarDisc.position.set(0, 0.010, -0.8);
  midGroup.add(radarDisc);

  // Subtle ambient emerald reflection sheen on floor beneath the globe & radar
  const floorSheenMat = new THREE.MeshBasicMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 255, 255, 0.34)'],
      [0.48, 'rgba(255, 255, 255, 0.14)'],
      [1.0, 'rgba(255, 255, 255, 0.0)'],
    ], 256),
    color: 0x10b981,
    transparent: true,
    opacity: 0.24,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const floorSheen = new THREE.Mesh(new THREE.PlaneGeometry(8.5, 16.0), floorSheenMat);
  floorSheen.rotation.x = -Math.PI * 0.5;
  floorSheen.position.set(0, 0.005, -4.8);
  midGroup.add(floorSheen);

  // ==================== NEAR LAYER (z = +0.5 .. -1.6) ====================
  // 5. Ultra-Restrained Translucent Foreground Tactical HUD Edge Brackets (far margins |x| >= 2.35)
  const nearEdgeMat = new THREE.LineBasicMaterial({
    color: 0x34d399,
    transparent: true,
    opacity: 0.42,
  });
  const nearAccentMat = new THREE.MeshBasicMaterial({
    color: 0xf59e0b,
    transparent: true,
    opacity: 0.52,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const nearBrackets = [];
  for (const side of [-1, 1]) {
    const g = new THREE.Group();
    // Slender vertical HUD scale ruler on far edge (keeps center completely open like ref 05_macro_warroom)
    const railPts = [
      new THREE.Vector3(0, -1.2, 0),
      new THREE.Vector3(0, 1.2, 0),
      new THREE.Vector3(0, 1.2, 0),
      new THREE.Vector3(-side * 0.24, 1.2, 0),
      new THREE.Vector3(0, -1.2, 0),
      new THREE.Vector3(-side * 0.24, -1.2, 0),
    ];
    for (let ti = -4; ti <= 4; ti++) {
      const ty = ti * 0.24;
      railPts.push(new THREE.Vector3(0, ty, 0), new THREE.Vector3(-side * 0.10, ty, 0));
    }
    const lineGeo = new THREE.BufferGeometry().setFromPoints(railPts);
    const frame = new THREE.LineSegments(lineGeo, nearEdgeMat);
    const pip = new THREE.Mesh(new THREE.PlaneGeometry(0.05, 0.22), nearAccentMat);
    pip.position.set(-side * 0.04, 0.0, 0.01);
    g.add(frame, pip);
    g.position.set(side * 2.48, 2.05, 0.35);
    g.rotation.y = -side * 0.24;
    nearGroup.add(g);
    nearBrackets.push({ g, pip, bx: side * 2.48, by: 2.05, side });
  }

  // 6. Floating Amber & Emerald Telemetry Motes across Near/Mid/Far depth
  const mRng = mulberry32(5299);
  const mCount = 58;
  const mPos = new Float32Array(mCount * 3);
  const mBase = [];
  for (let i = 0; i < mCount; i++) {
    const bx = (mRng() - 0.5) * 9.8;
    const by = 0.4 + mRng() * 5.0;
    const bz = -9.5 + mRng() * 10.2;
    mBase.push({ bx, by, bz, sp: 0.28 + mRng() * 0.42, ph: mRng() * Math.PI * 2 });
    mPos[i * 3] = bx; mPos[i * 3 + 1] = by; mPos[i * 3 + 2] = bz;
  }
  const mGeo = new THREE.BufferGeometry();
  mGeo.setAttribute('position', new THREE.BufferAttribute(mPos, 3));
  const moteMat = new THREE.PointsMaterial({
    size: 0.10,
    color: 0xffffff,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(255, 236, 175, 1.0)'],
      [0.5, 'rgba(52, 211, 153, 0.56)'],
      [1.0, 'rgba(0, 0, 0, 0.0)'],
    ], 64),
    transparent: true,
    opacity: 0.78,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const motes = new THREE.Points(mGeo, moteMat);
  midGroup.add(motes);

  // 7. Strategic Amber Key + Emerald Tactical Rim Lights
  const lightPrimary = new THREE.PointLight(0x10b981, 2.8, 14.5, 1.45);
  lightPrimary.position.set(-3.4, 4.4, -3.6);
  const lightSecondary = new THREE.PointLight(0xffcb6b, 3.0, 14.0, 1.45);
  lightSecondary.position.set(2.8, 4.2, -1.6);
  scene.add(lightPrimary, lightSecondary);

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(245, 158, 11, 0.42)', 'rgba(217, 119, 6, 0.18)', 'rgba(251, 191, 36, 0.28)'],
    ['rgba(52, 211, 153, 0.38)', 'rgba(16, 185, 129, 0.18)', 'rgba(110, 231, 183, 0.24)'],
    8202
  );

  // Reusable scratch Colors & Vectors (zero per-frame GC churn)
  const cTop = new THREE.Color();
  const cMid = new THREE.Color();
  const cLow = new THREE.Color();
  const cFog = new THREE.Color();
  const cPrimary = new THREE.Color();
  const cSecondary = new THREE.Color();
  const cAccent = new THREE.Color();
  const cPillarPrimary = new THREE.Color();
  const cPillarAccent = new THREE.Color();
  const cHemiSky = new THREE.Color();
  const cHemiGnd = new THREE.Color();
  const cKey = new THREE.Color();
  const cRim = new THREE.Color();
  const cFill = new THREE.Color();
  const cLift = new THREE.Color();
  const vKeyPos = new THREE.Vector3();
  const vRimPos = new THREE.Vector3();

  function update({
    t,
    cx = 0,
    rx = 0,
    mouth = 0,
    showActor = true,
    bokehStrength = 0.0,
    worldState = null,
    worldSpec = null,
    lights = null,
    renderer = null,
  }) {
    const ws = worldState || {
      prevLighting: 'establish_cool',
      curLighting: 'establish_cool',
      blend: 1.0,
      pillarBlend: 1.0,
      atmosphere: 0.9,
      depthMotion: 0.95,
      skySafeDim: 0.72,
    };
    const dSpec = (worldSpec && worldSpec.depth) ? worldSpec.depth : {};
    const nearInt = Math.max(0.0, Math.min(2.0, Number(dSpec.near_intensity ?? 1.0)));
    const midInt = Math.max(0.0, Math.min(2.0, Number(dSpec.mid_intensity ?? 1.0)));
    const farInt = Math.max(0.0, Math.min(2.0, Number(dSpec.far_intensity ?? 1.0)));
    const fogStr = Math.max(0.2, Math.min(2.0, Number(dSpec.fog_strength ?? 1.0)));
    const rimGain = Math.max(0.0, Math.min(2.0, Number(dSpec.rim_highlight ?? 1.0)));
    const floorReflGain = Math.max(0.0, Math.min(2.0, Number(dSpec.floor_reflection ?? 1.0)));
    const shadowLift = Math.max(0.0, Math.min(0.28, Number(dSpec.shadow_lift ?? 0.08)));

    const pA = WARROOM_LIGHTING_PRESETS[ws.prevLighting] || WARROOM_LIGHTING_PRESETS.establish_cool;
    const pB = WARROOM_LIGHTING_PRESETS[ws.curLighting] || WARROOM_LIGHTING_PRESETS.establish_cool;
    const k = clamp01(ws.blend ?? 1.0);
    const kp = clamp01(ws.pillarBlend ?? k);
    const atm = Math.max(0.2, Math.min(1.6, Number(ws.atmosphere ?? 0.95)));
    const depthM = Math.max(0.4, Math.min(1.6, Number(ws.depthMotion ?? 1.0)));
    const skyDim = clamp01(ws.skySafeDim ?? 0.0);

    // 1. Perceptual Oklch emerald-spectrum 4-state interpolation
    lerpColorOklch(cTop, pA.skyTop, pB.skyTop, k);
    lerpColorOklch(cMid, pA.skyMid, pB.skyMid, k);
    lerpColorOklch(cLow, pA.skyLow, pB.skyLow, k);
    lerpColorOklch(cFog, pA.fog, pB.fog, k);
    lerpColorOklch(cPrimary, pA.primary, pB.primary, k);
    lerpColorOklch(cSecondary, pA.secondary, pB.secondary, k);
    lerpColorOklch(cAccent, pA.accent, pB.accent, k);
    lerpColorOklch(cPillarPrimary, pA.primary, pB.primary, kp);
    lerpColorOklch(cPillarAccent, pA.accent, pB.accent, kp);

    cLift.copy(cMid).multiplyScalar(shadowLift * 0.95);
    cTop.add(cLift);
    cFog.add(cLift);

    sky.uniforms.uTop.value.copy(cTop);
    sky.uniforms.uMid.value.copy(cMid);
    sky.uniforms.uLow.value.copy(cLow);
    sky.uniforms.uSkySafeDim.value = skyDim;

    if (scene.fog) {
      scene.fog.color.copy(cFog);
      scene.fog.density = lerpNum(pA.fogDensity, pB.fogDensity, k) * atm * fogStr;
    }

    // 2. Sync global 3-point lighting & exposure
    if (lights) {
      if (lights.hemi) {
        lerpColorOklch(cHemiSky, pA.hemiSky, pB.hemiSky, k);
        lerpColorOklch(cHemiGnd, pA.hemiGround, pB.hemiGround, k);
        cHemiGnd.add(cLift);
        lights.hemi.color.copy(cHemiSky);
        lights.hemi.groundColor.copy(cHemiGnd);
        lights.hemi.intensity = lerpNum(pA.hemiInt, pB.hemiInt, k) * (1.0 + shadowLift * 1.4);
      }
      if (lights.keyLight) {
        lerpColorOklch(cKey, pA.keyColor, pB.keyColor, k);
        vKeyPos.copy(pA.keyPos).lerp(pB.keyPos, k);
        lights.keyLight.color.copy(cKey);
        lights.keyLight.intensity = lerpNum(pA.keyInt, pB.keyInt, k);
        lights.keyLight.position.copy(vKeyPos);
      }
      if (lights.moonRim) {
        lerpColorOklch(cRim, pA.rimColor, pB.rimColor, k);
        vRimPos.copy(pA.rimPos).lerp(pB.rimPos, k);
        lights.moonRim.color.copy(cRim);
        lights.moonRim.intensity = lerpNum(pA.rimInt, pB.rimInt, k) * rimGain;
        lights.moonRim.position.copy(vRimPos);
      }
      if (lights.warmFill) {
        lerpColorOklch(cFill, pA.fillColor, pB.fillColor, k);
        lights.warmFill.color.copy(cFill);
        const baseFill = lerpNum(pA.fillInt, pB.fillInt, k);
        lights.warmFill.intensity = showActor ? Math.max(lights.warmFill.intensity || 0.25, baseFill) : baseFill;
      }
    }
    if (renderer) {
      renderer.toneMappingExposure = lerpNum(pA.exposure, pB.exposure, k);
    }

    // 3. Stage accent PointLights
    const pulse = 0.94 + 0.06 * Math.sin(t * 1.5) + (showActor ? 0.14 * mouth : 0.0);
    lightPrimary.color.copy(cPillarPrimary);
    lightPrimary.intensity = 2.7 * pulse * (0.85 + 0.20 * atm);
    lightPrimary.position.set(-3.4 + Math.sin(t * 0.32) * 0.35, 4.4, -3.6 + Math.cos(t * 0.32) * 0.25);

    lightSecondary.color.copy(cPillarAccent);
    lightSecondary.intensity = 2.9 * pulse * (0.85 + 0.20 * atm);
    lightSecondary.position.set(2.8 + Math.cos(t * 0.28) * 0.35, 4.2, -1.6 + Math.sin(t * 0.28) * 0.25);

    // 4. FAR LAYER: Airy Translucent 3D Holographic Globe + Orbital Rings + Haze Curtains
    farGroup.visible = farInt > 0.01;
    globeGroup.rotation.y = t * 0.15 * depthM + cx * 0.05;
    globeGroup.rotation.x = 0.16 + Math.sin(t * 0.26 * depthM) * 0.06;
    eqRing.rotation.z = t * 0.20 * depthM;
    orbitRingB.rotation.z = -0.35 - t * 0.15 * depthM;

    globeCoreUniforms.uBaseColor.value.copy(cMid).multiplyScalar(0.50).add(cLift);
    globeCoreUniforms.uRimColor.value.copy(cPrimary);
    globeCoreUniforms.uRimStrength.value = 0.78 * rimGain * farInt * (1.0 - 0.34 * skyDim);
    globeCoreUniforms.uOpacity.value = 0.44 * farInt;
    globeWireMat.color.copy(cPrimary);
    globeWireMat.opacity = 0.30 * farInt * (1.0 - 0.22 * skyDim);
    ringMatA.emissive.copy(cAccent);
    ringMatA.emissiveIntensity = 0.76 * rimGain * farInt * (1.0 - 0.30 * skyDim);
    ringMatB.emissive.copy(cSecondary);
    ringMatB.emissiveIntensity = 0.64 * rimGain * farInt * (1.0 - 0.30 * skyDim);
    beaconMat.color.copy(cAccent).lerp(new THREE.Color(0xffffff), 0.38);
    beaconMat.opacity = 0.86 * farInt * (1.0 - 0.32 * skyDim);
    globeGlowMat.color.copy(cPrimary).lerp(cSecondary, 0.35);
    globeGlowMat.opacity = lerpNum(pA.coreOpacity, pB.coreOpacity, k) * farInt * (1.0 - 0.46 * skyDim);

    for (let i = 0; i < hazeLayers.length; i++) {
      const hl = hazeLayers[i];
      hl.mat.color.copy(cFog).lerp(cLow, 0.42);
      hl.mat.opacity = clamp01(hl.baseAlpha * atm * fogStr * (0.75 + 0.25 * farInt));
    }

    // 5. MID LAYER: Panoramic Curved Telemetry Screens + Open Sandtable Floor + Live Radar Sweep
    midGroup.visible = midInt > 0.01;
    arcsGroup.position.x = -cx * 0.22;
    for (const sc of arcScreens) {
      sc.mat.color.copy(cPillarPrimary).lerp(new THREE.Color(0xffffff), 0.68);
      sc.mat.opacity = clamp01(0.58 * sc.fade * midInt * (1.0 - 0.24 * skyDim));
      sc.edgeMat.color.copy(cPillarAccent).lerp(cPillarPrimary, 0.55);
      sc.edgeMat.opacity = clamp01(0.50 * sc.fade * rimGain * midInt * (1.0 - 0.24 * skyDim));
      sc.reflMat.color.copy(cPillarPrimary);
      sc.reflMat.opacity = clamp01(0.24 * sc.fade * floorReflGain * midInt);
      const bob = Math.sin(t * 0.55 + sc.ph) * 0.04;
      sc.panel.position.y = sc.baseY + bob;
      sc.edgeWire.position.y = sc.baseY + bob;
    }

    horizonRingMat.color.copy(cPillarPrimary).lerp(cPillarAccent, 0.28);
    horizonRingMat.opacity = clamp01(0.24 * floorReflGain * midInt);

    floorMat.emissive.copy(cFog).lerp(cMid, 0.28);
    floorMat.emissiveIntensity = 0.34 + shadowLift * 3.2;
    floorMap.offset.x = cx * (22 / 80);

    radarUniforms.uTime.value = t * depthM;
    radarUniforms.uPrimary.value.copy(cPillarPrimary);
    radarUniforms.uSecondary.value.copy(cPillarAccent);
    radarUniforms.uGain.value = lerpNum(pA.radarGain, pB.radarGain, kp) * floorReflGain * midInt;
    radarDisc.position.x = showActor ? (rx - cx) * 0.5 : 0.0;

    floorSheenMat.color.copy(cPillarPrimary).lerp(cPillarAccent, 0.22);
    floorSheenMat.opacity = clamp01(0.24 * floorReflGain * midInt * (0.8 + 0.2 * atm));

    // 6. NEAR LAYER: Restrained Translucent Margin HUD Scale Brackets
    nearGroup.visible = nearInt > 0.01;
    nearEdgeMat.color.copy(cPillarPrimary);
    nearEdgeMat.opacity = clamp01(0.42 * rimGain * nearInt);
    nearAccentMat.color.copy(cPillarAccent);
    nearAccentMat.opacity = clamp01(0.56 * rimGain * nearInt);
    for (const nb of nearBrackets) {
      nb.g.position.x = nb.bx - cx * 0.45;
      nb.pip.position.y = Math.sin(t * 0.75 * depthM + nb.side) * 0.82;
    }

    // 7. Telemetry motes & starfield
    const arr = mGeo.attributes.position.array;
    for (let i = 0; i < mCount; i++) {
      const b = mBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp + b.ph) * 0.16;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.8 + b.ph) * 0.13;
    }
    mGeo.attributes.position.needsUpdate = true;
    moteMat.color.copy(cPillarAccent).lerp(cPillarPrimary, 0.50);
    moteMat.opacity = clamp01((0.76 + 0.12 * atm) * midInt * (1.0 - 0.30 * skyDim));
    starMat.opacity = clamp01((0.60 + 0.08 * Math.sin(t * 1.2)) * farInt * (1.0 - 0.25 * skyDim));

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

const ZEN_LIGHTING_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x0f181d),
    skyMid: new THREE.Color(0x1f2e34),
    skyLow: new THREE.Color(0x3a4d52),
    fog: new THREE.Color(0x1b272c),
    fogDensity: 0.018,
    primary: new THREE.Color(0xa7d7c5),
    secondary: new THREE.Color(0xfff0d4),
    accent: new THREE.Color(0xc2ded4),
    mtnTint: new THREE.Color(0xd2e0dc),
    hemiSky: new THREE.Color(0xd8eae4),
    hemiGround: new THREE.Color(0x182428),
    hemiInt: 1.06,
    keyColor: new THREE.Color(0xfff4e0),
    keyInt: 2.10,
    keyPos: new THREE.Vector3(2.5, 4.3, 3.6),
    rimColor: new THREE.Color(0xa7d7c5),
    rimInt: 2.85,
    rimPos: new THREE.Vector3(-3.0, 4.1, -3.2),
    fillColor: new THREE.Color(0x88b8ac),
    fillInt: 0.56,
    exposure: 1.04,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x151d20),
    skyMid: new THREE.Color(0x2a3636),
    skyLow: new THREE.Color(0x4c584e),
    fog: new THREE.Color(0x242e2c),
    fogDensity: 0.017,
    primary: new THREE.Color(0xf4d594),
    secondary: new THREE.Color(0xa7d7c5),
    accent: new THREE.Color(0xffe5b2),
    mtnTint: new THREE.Color(0xe6dfd0),
    hemiSky: new THREE.Color(0xf7ecd4),
    hemiGround: new THREE.Color(0x222a27),
    hemiInt: 1.18,
    keyColor: new THREE.Color(0xfff0cc),
    keyInt: 2.38,
    keyPos: new THREE.Vector3(2.0, 4.6, 3.8),
    rimColor: new THREE.Color(0xf4d594),
    rimInt: 3.10,
    rimPos: new THREE.Vector3(-2.6, 4.4, -3.0),
    fillColor: new THREE.Color(0xe8c78a),
    fillInt: 0.68,
    exposure: 1.10,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x19171e),
    skyMid: new THREE.Color(0x2f2830),
    skyLow: new THREE.Color(0x523f42),
    fog: new THREE.Color(0x272026),
    fogDensity: 0.020,
    primary: new THREE.Color(0xe8a074),
    secondary: new THREE.Color(0x8db8b0),
    accent: new THREE.Color(0xf2bc94),
    mtnTint: new THREE.Color(0xdccac8),
    hemiSky: new THREE.Color(0xecd6cc),
    hemiGround: new THREE.Color(0x241d22),
    hemiInt: 1.02,
    keyColor: new THREE.Color(0xffe2cc),
    keyInt: 2.15,
    keyPos: new THREE.Vector3(-2.4, 4.0, 3.4),
    rimColor: new THREE.Color(0xe8a074),
    rimInt: 3.15,
    rimPos: new THREE.Vector3(2.8, 3.9, -2.8),
    fillColor: new THREE.Color(0xd98c68),
    fillInt: 0.62,
    exposure: 1.04,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x0f1a20),
    skyMid: new THREE.Color(0x21343a),
    skyLow: new THREE.Color(0x3e565c),
    fog: new THREE.Color(0x1b2b30),
    fogDensity: 0.016,
    primary: new THREE.Color(0x9cd6c4),
    secondary: new THREE.Color(0xf2e6cc),
    accent: new THREE.Color(0xc2e6dc),
    mtnTint: new THREE.Color(0xd6e6e2),
    hemiSky: new THREE.Color(0xdcf0ea),
    hemiGround: new THREE.Color(0x18262b),
    hemiInt: 1.12,
    keyColor: new THREE.Color(0xfaf4e6),
    keyInt: 2.18,
    keyPos: new THREE.Vector3(2.2, 4.3, 3.7),
    rimColor: new THREE.Color(0x9cd6c4),
    rimInt: 2.75,
    rimPos: new THREE.Vector3(-2.8, 4.2, -3.1),
    fillColor: new THREE.Color(0xd8d0b8),
    fillInt: 0.54,
    exposure: 1.07,
  },
};

function makeZenLakeFloorTexture() {
  const s = 512;
  const c = document.createElement('canvas');
  c.width = s; c.height = s;
  const ctx = c.getContext('2d');
  const rng = mulberry32(6303);

  ctx.fillStyle = '#142126';
  ctx.fillRect(0, 0, s, s);

  // Subtle horizontal ink-water silk shimmer lines
  for (let i = 0; i < 180; i++) {
    const x = rng() * s;
    const y = rng() * s;
    const len = 34 + rng() * 115;
    ctx.fillStyle = `rgba(186, 212, 206, ${0.025 + rng() * 0.05})`;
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
  const baseP = ZEN_LIGHTING_PRESETS.establish_cool;
  scene.fog = new THREE.FogExp2(baseP.fog.getHex(), baseP.fogDensity);

  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // ==================== FAR LAYER ====================
  // 1. Xuan-paper twilight ink-wash sky gradient (luminous mist horizon, readability-protected upper zone)
  const sky = createSkyBackdrop(baseP.skyTop.getHex(), baseP.skyMid.getHex(), baseP.skyLow.getHex());
  farGroup.add(sky.mesh);

  // Pale ivory-jade ink moon halo in upper right
  const moonHaloMat = new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(248, 244, 232, 0.90)'],
      [0.20, 'rgba(232, 236, 224, 0.48)'],
      [0.52, 'rgba(168, 198, 190, 0.14)'],
      [1.0, 'rgba(80, 100, 105, 0.0)'],
    ]),
    color: 0xffffff,
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false,
  });
  const moonHalo = new THREE.Sprite(moonHaloMat);
  moonHalo.scale.set(4.8, 4.8, 1);
  moonHalo.position.set(2.85, 5.85, -25.0);
  farGroup.add(moonHalo);

  // Atmospheric ink-mist depth curtains separating mountain silhouettes
  const hazeLayers = createDepthHazeCurtains(farGroup, [
    { z: -22.5, y: 2.2, w: 32, h: 6.4, color: 0x2d3f44, baseAlpha: 0.24 },
    { z: -15.2, y: 1.5, w: 26, h: 4.8, color: 0x26373c, baseAlpha: 0.20 },
  ]);

  // ==================== MID LAYER ====================
  // 2. Three Parallax Layers of Sumi-e Ink Mountains + Distant Pavilion Silhouette
  const mountainLayers = [];
  const layerSpecs = [
    { z: -20.5, y: 3.1, w: 34, h: 9.2, seed: 611, top: 'rgba(38, 49, 55, 0.72)', bot: 'rgba(56, 70, 76, 0.32)', pav: false, par: 0.06, parent: farGroup },
    { z: -13.5, y: 2.3, w: 26, h: 7.4, seed: 622, top: 'rgba(24, 34, 40, 0.88)', bot: 'rgba(38, 50, 56, 0.42)', pav: true, par: 0.12, parent: midGroup },
    { z: -8.2, y: 1.55, w: 20, h: 5.4, seed: 633, top: 'rgba(15, 23, 28, 0.95)', bot: 'rgba(24, 34, 40, 0.46)', pav: false, par: 0.20, parent: midGroup },
  ];
  for (const sp of layerSpecs) {
    const tex = makeInkMountainTexture(sp.seed, sp.top, sp.bot, sp.pav);
    const mat = new THREE.MeshBasicMaterial({ map: tex, color: 0xd2e0dc, transparent: true, depthWrite: false });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(sp.w, sp.h), mat);
    mesh.position.set(0, sp.y, sp.z);
    sp.parent.add(mesh);
    mountainLayers.push({ mesh, mat, par: sp.par });
  }

  // 3. Drifting Xuan-Paper Valley Mist Ribbons
  const mistTex = makeRadialSpriteTexture([
    [0.0, 'rgba(225, 234, 230, 0.22)'],
    [0.5, 'rgba(176, 198, 195, 0.09)'],
    [1.0, 'rgba(100, 120, 125, 0.0)'],
  ], 128);
  const mistSprites = [];
  for (let i = 0; i < 6; i++) {
    const mat = new THREE.SpriteMaterial({
      map: mistTex, color: 0xdceae6, transparent: true, depthWrite: false, opacity: 0.52,
    });
    const sp = new THREE.Sprite(mat);
    sp.scale.set(9.5 + (i % 3) * 3.0, 2.2, 1);
    const bx = (i - 2.5) * 4.2;
    const by = 0.95 + (i % 2) * 0.75;
    const bz = -7.0 - (i % 3) * 4.2;
    sp.position.set(bx, by, bz);
    midGroup.add(sp);
    mistSprites.push({ sp, mat, bx, spd: 0.14 + (i % 3) * 0.05 });
  }

  // 4. Mirror Lake Floor + Animated Concentric Water Ripples (湖面镜水涟漪)
  const floorMap = makeZenLakeFloorTexture();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    roughness: 0.40,
    metalness: 0.30,
    envMapIntensity: 0.72,
    emissive: 0x162429,
    emissiveIntensity: 0.44,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 28), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  midGroup.add(floor);

  const rippleMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0.0 },
      uColor: { value: new THREE.Color(0xc2e2da) },
      uGain: { value: 1.0 },
    },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uColor;
      uniform float uGain;
      varying vec2 vUv;
      void main() {
        vec2 p = (vUv - 0.5) * 2.0;
        float r = length(p);
        if (r > 1.0) discard;
        float wave = sin(r * 22.0 - uTime * 2.4);
        float ring = smoothstep(0.84, 1.0, wave) * (1.0 - r);
        float softPool = exp(-r * r * 3.2) * 0.14;
        gl_FragColor = vec4(uColor, (ring * 0.22 + softPool) * uGain * smoothstep(1.0, 0.55, r));
      }
    `,
  });
  const rippleDisc = new THREE.Mesh(new THREE.PlaneGeometry(6.0, 6.0), rippleMat);
  rippleDisc.rotation.x = -Math.PI * 0.5;
  rippleDisc.position.set(0, 0.008, -0.35);
  midGroup.add(rippleDisc);

  // ==================== NEAR LAYER ====================
  // Subtle dark-ink bamboo/stone frame silhouettes on far left/right edges for 3D parallax
  const inkFrameMat = new THREE.MeshStandardMaterial({
    color: 0x10191e,
    roughness: 0.62,
    metalness: 0.14,
    emissive: 0x1a2c30,
    emissiveIntensity: 0.22,
  });
  for (const side of [-1, 1]) {
    const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.044, 6.2, 8), inkFrameMat);
    stalk.position.set(side * 2.74, 3.0, 0.85);
    stalk.rotation.z = side * 0.04;
    nearGroup.add(stalk);
  }

  // 5. Gentle Floating Pale-Jade Ink Fireflies
  const jRng = mulberry32(6363);
  const jCount = 48;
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
  const motesMat = new THREE.PointsMaterial({
    size: 0.085,
    color: 0xf4f0e0,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(248, 245, 232, 0.95)'],
      [0.5, 'rgba(167, 215, 197, 0.45)'],
      [1.0, 'rgba(120, 160, 150, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.76, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const motes = new THREE.Points(jGeo, motesMat);
  nearGroup.add(motes);

  // Serene Moonlit Ivory Key + Celadon Jade Rim Lights (elevated to avoid floor glare)
  const ivoryKey = new THREE.PointLight(0xfff4e0, 2.8, 12.5, 1.45);
  ivoryKey.position.set(2.6, 4.3, -1.2);
  const jadeRim = new THREE.PointLight(0xa7d7c5, 2.0, 13.0, 1.5);
  jadeRim.position.set(-3.4, 4.0, -3.8);
  scene.add(ivoryKey, jadeRim);

  const lightingDriver = createWorldLightingDriver(ZEN_LIGHTING_PRESETS, {
    scene,
    sky,
    hazeLayers,
    floorMat,
  });
  const cMtnTint = new THREE.Color();

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(248, 244, 230, 0.36)', 'rgba(204, 218, 212, 0.16)', 'rgba(242, 238, 224, 0.24)'],
    ['rgba(167, 215, 197, 0.34)', 'rgba(116, 172, 158, 0.16)', 'rgba(190, 228, 214, 0.22)'],
    8303
  );

  function update({
    t,
    cx = 0,
    rx = 0,
    mouth = 0,
    bokehStrength = 0.0,
    worldState = null,
    worldSpec = null,
    showActor = true,
    lights = null,
    renderer = null,
  }) {
    const st = lightingDriver.apply({ worldState, worldSpec, showActor, lights, renderer });
    nearGroup.visible = st.nearInt > 0.02;
    midGroup.visible = st.midInt > 0.02;
    farGroup.visible = st.farInt > 0.02;

    lerpColorOklch(cMtnTint, st.pA.mtnTint, st.pB.mtnTint, st.k);
    for (const ml of mountainLayers) {
      ml.mesh.position.x = -cx * ml.par;
      ml.mat.color.copy(cMtnTint);
    }
    moonHaloMat.color.copy(st.cSecondary);
    moonHaloMat.opacity = clamp01(0.88 - st.skyDim * 0.24);
    for (const ms of mistSprites) {
      ms.sp.position.x = ms.bx + Math.sin(t * ms.spd * st.depthM) * 1.4 - cx * 0.12;
      ms.mat.color.copy(st.cAccent);
      ms.mat.opacity = clamp01(0.46 * st.atm * st.fogStr);
    }

    floorMap.offset.x = cx * (16 / 80);
    floorMat.roughness = Math.max(0.32, Math.min(0.60, 0.44 - (st.floorReflGain - 1.0) * 0.10));
    rippleMat.uniforms.uTime.value = t * st.depthM;
    rippleMat.uniforms.uColor.value.copy(st.cPrimary).lerp(st.cSecondary, 0.35);
    rippleMat.uniforms.uGain.value = (0.76 + 0.24 * st.floorReflGain) * st.midInt;
    rippleDisc.position.x = showActor ? (rx - cx) : -cx * 0.15;

    ivoryKey.color.copy(st.cSecondary);
    ivoryKey.intensity = (2.7 + (showActor ? 0.3 * mouth : 0.0)) * (0.85 + 0.15 * st.atm);
    jadeRim.color.copy(st.cPrimary);
    jadeRim.intensity = 2.0 * st.rimGain;
    inkFrameMat.emissive.copy(st.cFog);
    motesMat.color.copy(st.cAccent);
    motesMat.opacity = clamp01(0.74 * st.nearInt);

    const arr = jGeo.attributes.position.array;
    for (let i = 0; i < jCount; i++) {
      const b = jBase[i];
      arr[i * 3 + 0] = b.bx + Math.sin(t * b.sp * st.depthM + b.ph) * 0.20;
      arr[i * 3 + 1] = b.by + Math.cos(t * b.sp * 0.65 * st.depthM + b.ph) * 0.14;
    }
    jGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}

// =============================================================================
// THEME 8: BIO HORIZON (洁净科研实验室 / 生命科学光感)
// =============================================================================
const BIO_LIGHTING_PRESETS = {
  establish_cool: {
    skyTop: new THREE.Color(0x081720),
    skyMid: new THREE.Color(0x112f3d),
    skyLow: new THREE.Color(0x1e4a5a),
    fog: new THREE.Color(0x0e2531),
    fogDensity: 0.017,
    primary: new THREE.Color(0x5eead4),
    secondary: new THREE.Color(0x38bdf8),
    accent: new THREE.Color(0xbceef5),
    hemiSky: new THREE.Color(0xc4ebf5),
    hemiGround: new THREE.Color(0x0d212c),
    hemiInt: 1.02,
    keyColor: new THREE.Color(0xe6f7fc),
    keyInt: 1.95,
    keyPos: new THREE.Vector3(2.4, 4.4, 3.6),
    rimColor: new THREE.Color(0x5eead4),
    rimInt: 2.85,
    rimPos: new THREE.Vector3(-3.0, 4.2, -3.2),
    fillColor: new THREE.Color(0x38bdf8),
    fillInt: 0.56,
    exposure: 1.04,
  },
  revelation_gold: {
    skyTop: new THREE.Color(0x0a1d24),
    skyMid: new THREE.Color(0x153a46),
    skyLow: new THREE.Color(0x28585f),
    fog: new THREE.Color(0x122d36),
    fogDensity: 0.016,
    primary: new THREE.Color(0x7eead4),
    secondary: new THREE.Color(0xf6df8e),
    accent: new THREE.Color(0xd2f5ee),
    hemiSky: new THREE.Color(0xdcf5ec),
    hemiGround: new THREE.Color(0x11282e),
    hemiInt: 1.10,
    keyColor: new THREE.Color(0xf7f3dc),
    keyInt: 2.10,
    keyPos: new THREE.Vector3(1.8, 4.7, 3.9),
    rimColor: new THREE.Color(0x8beed8),
    rimInt: 3.05,
    rimPos: new THREE.Vector3(-2.6, 4.5, -3.0),
    fillColor: new THREE.Color(0xf6df8e),
    fillInt: 0.60,
    exposure: 1.04,
  },
  tension_amber: {
    skyTop: new THREE.Color(0x0c1826),
    skyMid: new THREE.Color(0x182d44),
    skyLow: new THREE.Color(0x2d435a),
    fog: new THREE.Color(0x132336),
    fogDensity: 0.019,
    primary: new THREE.Color(0x38bdf8),
    secondary: new THREE.Color(0xf2b06e),
    accent: new THREE.Color(0xa6dcf5),
    hemiSky: new THREE.Color(0xc8dff5),
    hemiGround: new THREE.Color(0x101f30),
    hemiInt: 1.00,
    keyColor: new THREE.Color(0xe8f0fa),
    keyInt: 1.98,
    keyPos: new THREE.Vector3(-2.6, 4.1, 3.4),
    rimColor: new THREE.Color(0xf2b06e),
    rimInt: 3.10,
    rimPos: new THREE.Vector3(2.8, 4.0, -2.8),
    fillColor: new THREE.Color(0x38bdf8),
    fillInt: 0.64,
    exposure: 1.05,
  },
  resolve_calm: {
    skyTop: new THREE.Color(0x081720),
    skyMid: new THREE.Color(0x112f3c),
    skyLow: new THREE.Color(0x1e4a58),
    fog: new THREE.Color(0x0e242f),
    fogDensity: 0.016,
    primary: new THREE.Color(0x67e8f9),
    secondary: new THREE.Color(0x6ee7b7),
    accent: new THREE.Color(0xc8eef7),
    hemiSky: new THREE.Color(0xc8ecf5),
    hemiGround: new THREE.Color(0x0d212b),
    hemiInt: 1.06,
    keyColor: new THREE.Color(0xeaf8fc),
    keyInt: 1.98,
    keyPos: new THREE.Vector3(2.2, 4.4, 3.8),
    rimColor: new THREE.Color(0x6ee7b7),
    rimInt: 2.75,
    rimPos: new THREE.Vector3(-2.8, 4.2, -3.1),
    fillColor: new THREE.Color(0x67e8f9),
    fillInt: 0.54,
    exposure: 1.06,
  },
};

function makeBioLabFloorTexture() {
  const s = 512;
  const c = document.createElement('canvas');
  c.width = s; c.height = s;
  const ctx = c.getContext('2d');

  ctx.fillStyle = '#112835';
  ctx.fillRect(0, 0, s, s);

  // Subtle translucent bio-hex micro-lattice on cleanroom floor
  ctx.strokeStyle = 'rgba(94, 234, 212, 0.16)';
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
  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(16, 6);
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

export function createBioHorizonStage3D(scene, plan = {}) {
  const stageGroup = new THREE.Group();
  const baseP = BIO_LIGHTING_PRESETS.establish_cool;
  scene.fog = new THREE.FogExp2(baseP.fog.getHex(), baseP.fogDensity);

  const farGroup = new THREE.Group();
  const midGroup = new THREE.Group();
  const nearGroup = new THREE.Group();
  stageGroup.add(farGroup, midGroup, nearGroup);

  // ==================== FAR LAYER ====================
  // 1. Crisp Nordic ice-teal glass dome sky (readability-protected cleanroom tone)
  const sky = createSkyBackdrop(baseP.skyTop.getHex(), baseP.skyMid.getHex(), baseP.skyLow.getHex());
  farGroup.add(sky.mesh);

  // Overhead skylight dome zenith glow (restrained so portrait sky card zone stays readable)
  const domeGlowMat = new THREE.SpriteMaterial({
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(215, 246, 252, 0.58)'],
      [0.32, 'rgba(94, 234, 212, 0.22)'],
      [0.70, 'rgba(34, 140, 165, 0.07)'],
      [1.0, 'rgba(0, 0, 0, 0.0)'],
    ]),
    color: 0xffffff,
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false,
  });
  const domeGlow = new THREE.Sprite(domeGlowMat);
  domeGlow.scale.set(10.0, 4.4, 1);
  domeGlow.position.set(0, 7.3, -15.5);
  farGroup.add(domeGlow);

  const hazeLayers = createDepthHazeCurtains(farGroup, [
    { z: -18.5, y: 2.5, w: 30, h: 8.5, color: 0x174454, baseAlpha: 0.24 },
    { z: -11.5, y: 1.9, w: 24, h: 6.2, color: 0x133847, baseAlpha: 0.18 },
  ]);

  // ==================== MID LAYER ====================
  // 2. Five Receding Cleanroom Frosted Anodized Glass Dome Ribs (refined teal-slate, never blows out sky zone)
  const archesGroup = new THREE.Group();
  const ribMat = new THREE.MeshStandardMaterial({
    color: 0x326273,
    emissive: 0x248aa8,
    emissiveIntensity: 0.14,
    roughness: 0.40,
    metalness: 0.52,
  });
  const glassBandMat = new THREE.MeshBasicMaterial({
    color: 0x7ae6d4,
    transparent: true,
    opacity: 0.055,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  for (const az of [-5.2, -8.6, -12.0, -15.4, -18.8]) {
    const arch = new THREE.Mesh(new THREE.TorusGeometry(4.85, 0.048, 10, 48, Math.PI), ribMat);
    arch.position.set(0, 0.2, az);
    archesGroup.add(arch);

    const glassArc = new THREE.Mesh(new THREE.RingGeometry(4.72, 4.96, 48, 1, 0, Math.PI), glassBandMat);
    glassArc.position.set(0, 0.2, az);
    archesGroup.add(glassArc);
  }
  midGroup.add(archesGroup);

  // 3. Soft Overhead Ice-White & Bio-Mint Tyndall Light Shafts (柔和丁达尔顶光)
  const tyndallMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0.0 },
      uColorA: { value: new THREE.Color(0x5eead4) },
      uColorB: { value: new THREE.Color(0xeafaff) },
      uGain: { value: 0.18 },
    },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uColorA;
      uniform vec3 uColorB;
      uniform float uGain;
      varying vec2 vUv;
      void main() {
        float w = pow(max(0.0, sin(vUv.x * 3.14159265)), 2.2);
        float l = smoothstep(0.0, 0.22, vUv.y) * smoothstep(1.0, 0.12, vUv.y);
        float pulse = 0.86 + 0.14 * sin(uTime * 0.9 + vUv.x * 3.5);
        vec3 col = mix(uColorA, uColorB, vUv.y);
        gl_FragColor = vec4(col, w * l * pulse * uGain);
      }
    `,
  });
  const raysGroup = new THREE.Group();
  for (const rx of [-2.4, 0.0, 2.4]) {
    const shaft = new THREE.Mesh(new THREE.PlaneGeometry(1.9, 9.2), tyndallMat);
    shaft.position.set(rx, 4.1, -4.4);
    shaft.rotation.z = -0.18;
    raysGroup.add(shaft);
  }
  midGroup.add(raysGroup);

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
    hMeta.push({ side, y, phase, radius: 0.44, baseX: side * 2.1, baseZ: -6.2 });
    hPos[i * 3] = side * 2.1; hPos[i * 3 + 1] = y; hPos[i * 3 + 2] = -6.2;
  }
  const hGeo = new THREE.BufferGeometry();
  hGeo.setAttribute('position', new THREE.BufferAttribute(hPos, 3));
  const helixMat = new THREE.PointsMaterial({
    size: 0.12,
    color: 0xffffff,
    map: makeRadialSpriteTexture([
      [0.0, 'rgba(240, 255, 255, 1.0)'],
      [0.45, 'rgba(94, 234, 212, 0.68)'],
      [1.0, 'rgba(56, 189, 248, 0.0)'],
    ], 64),
    transparent: true, opacity: 0.86, blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const helixPts = new THREE.Points(hGeo, helixMat);
  midGroup.add(helixPts);

  // 5. Frosted Cleanroom Glass Floor + Soft Bio-Cyan Key Pool
  const floorMap = makeBioLabFloorTexture();
  const floorMat = new THREE.MeshStandardMaterial({
    map: floorMap,
    roughness: 0.40,
    metalness: 0.26,
    envMapIntensity: 0.72,
    emissive: 0x0e2530,
    emissiveIntensity: 0.44,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 28), floorMat);
  floor.rotation.x = -Math.PI * 0.5;
  floor.position.set(0, 0, 2.5);
  midGroup.add(floor);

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
  midGroup.add(labFloorGlow);

  // ==================== NEAR LAYER ====================
  // Subtle frosted-glass cleanroom side bevels on far left/right edges
  const fgGlassMat = new THREE.MeshStandardMaterial({
    color: 0x163846,
    emissive: 0x226878,
    emissiveIntensity: 0.22,
    roughness: 0.32,
    metalness: 0.48,
  });
  for (const side of [-1, 1]) {
    const bevel = new THREE.Mesh(new THREE.BoxGeometry(0.11, 5.6, 0.22), fgGlassMat);
    bevel.position.set(side * 2.72, 2.8, 0.82);
    nearGroup.add(bevel);
  }

  // Clinical Daylight-White Key + Bio-Mint Cyan Rim Lights (elevated to prevent floor glare)
  const bioKey = new THREE.PointLight(0xf0fbff, 3.0, 12.5, 1.42);
  bioKey.position.set(2.4, 4.4, -1.4);
  const mintRim = new THREE.PointLight(0x5eead4, 2.2, 13.0, 1.48);
  mintRim.position.set(-3.4, 4.1, -4.0);
  scene.add(bioKey, mintRim);

  const lightingDriver = createWorldLightingDriver(BIO_LIGHTING_PRESETS, {
    scene,
    sky,
    hazeLayers,
    floorMat,
  });

  const updateBokeh = createBokehLayer(
    stageGroup,
    ['rgba(235, 252, 255, 0.42)', 'rgba(125, 211, 252, 0.18)', 'rgba(224, 242, 254, 0.28)'],
    ['rgba(94, 234, 212, 0.40)', 'rgba(45, 212, 191, 0.18)', 'rgba(153, 246, 228, 0.26)'],
    8404
  );

  function update({
    t,
    cx = 0,
    rx = 0,
    mouth = 0,
    bokehStrength = 0.0,
    worldState = null,
    worldSpec = null,
    showActor = true,
    lights = null,
    renderer = null,
  }) {
    const st = lightingDriver.apply({ worldState, worldSpec, showActor, lights, renderer });
    nearGroup.visible = st.nearInt > 0.02;
    midGroup.visible = st.midInt > 0.02;
    farGroup.visible = st.farInt > 0.02;

    archesGroup.position.x = -((cx * 0.24) % 3.2);
    raysGroup.position.x = -((cx * 0.14) % 2.4);

    ribMat.emissive.copy(st.cPillarSecondary);
    ribMat.emissiveIntensity = 0.12 + 0.06 * st.rimGain;
    glassBandMat.color.copy(st.cPillarPrimary);
    glassBandMat.opacity = clamp01(0.045 * st.atm);
    domeGlowMat.color.copy(st.cAccent);
    domeGlowMat.opacity = clamp01(0.46 - st.skyDim * 0.24);

    tyndallMat.uniforms.uTime.value = t * st.depthM;
    tyndallMat.uniforms.uColorA.value.copy(st.cPrimary);
    tyndallMat.uniforms.uColorB.value.copy(st.cAccent);
    tyndallMat.uniforms.uGain.value = (0.10 + 0.04 * st.atm) * (1.0 - st.skyDim * 0.36);

    floorMap.offset.x = cx * (16 / 80);
    floorMat.roughness = Math.max(0.32, Math.min(0.60, 0.44 - (st.floorReflGain - 1.0) * 0.10));
    labFloorGlow.visible = Boolean(showActor);
    labFloorGlow.position.x = rx - cx;
    labFloorGlow.material.opacity = 0.72 + 0.18 * mouth;

    fgGlassMat.emissive.copy(st.cPillarPrimary).multiplyScalar(0.35);
    bioKey.color.copy(st.cAccent);
    bioKey.intensity = 2.9 * (0.85 + 0.15 * st.atm);
    mintRim.color.copy(st.cPrimary);
    mintRim.intensity = 2.2 * st.rimGain;
    helixMat.color.copy(st.cPrimary).lerp(st.cSecondary, 0.30);

    const arr = hGeo.attributes.position.array;
    for (let i = 0; i < hCount; i++) {
      const m = hMeta[i];
      const ang = m.phase + t * 0.9 * st.depthM * m.side;
      arr[i * 3 + 0] = m.baseX + Math.cos(ang) * m.radius - cx * 0.16;
      arr[i * 3 + 1] = m.y + Math.sin(t * 0.55 * st.depthM + m.phase) * 0.08;
      arr[i * 3 + 2] = m.baseZ + Math.sin(ang) * m.radius;
    }
    hGeo.attributes.position.needsUpdate = true;
    updateBokeh(t, bokehStrength);
  }

  return { group: stageGroup, update };
}
