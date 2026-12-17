// Painterly Ghibli / Storybook NPR material & procedural canvas texture library for Three.js 0.180.
import * as T from 'three';

// Shared scene-wide lighting & mood uniforms synced each frame by world.js.
export const PALETTE = {
  uTime: { value: 0 },
  uWind: { value: 0.45 },
  uShadowTint: { value: new T.Color(0x4b5c8a) },
  uRimColor: { value: new T.Color(0xffe19c) },
  uSunDir: { value: new T.Vector3(-0.45, 0.65, -0.6).normalize() },
  uAmbientLift: { value: 0.22 },
  uMemoryWarm: { value: 0.0 },
};

function makeRampTexture(stops) {
  const w = 256;
  const data = new Uint8Array(w * 4);
  for (let i = 0; i < w; i++) {
    const x = i / (w - 1);
    let y = stops[stops.length - 1][1];
    for (let s = 0; s < stops.length - 1; s++) {
      const [x0, y0] = stops[s];
      const [x1, y1] = stops[s + 1];
      if (x >= x0 && x <= x1) {
        const u = (x - x0) / Math.max(1e-5, x1 - x0);
        const sm = u * u * (3 - 2 * u);
        y = y0 + (y1 - y0) * sm;
        break;
      }
    }
    const v = Math.max(0, Math.min(255, Math.round(y * 255)));
    data[i * 4] = v;
    data[i * 4 + 1] = v;
    data[i * 4 + 2] = v;
    data[i * 4 + 3] = 255;
  }
  const tex = new T.DataTexture(data, w, 1, T.RGBAFormat);
  tex.minFilter = T.LinearFilter;
  tex.magFilter = T.LinearFilter;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  return tex;
}

// Soft 3-band Ghibli gouache ramp: rich luminous cool shadow -> crisp painterly terminator -> vivid midtone -> sunlit highlight
export const RAMP_SOFT = makeRampTexture([
  [0.0, 0.16],
  [0.34, 0.24],
  [0.46, 0.72],
  [0.74, 0.90],
  [0.88, 1.0],
  [1.0, 1.0],
]);

// Foliage ramp: rich shadow contrast while keeping sunlit tops luminous
export const RAMP_FOLIAGE = makeRampTexture([
  [0.0, 0.24],
  [0.30, 0.34],
  [0.45, 0.78],
  [0.74, 0.95],
  [0.90, 1.0],
  [1.0, 1.0],
]);

const matCache = new Map();

/**
 * Create a Ghibli / Storybook painterly toon material that natively supports
 * PCFSoftShadowMap casting/receiving, InstancedMesh, vertexColors, FogExp2, and AgX tone mapping.
 */
export function painterMat(color, opts = {}) {
  const {
    rim = 0.38,
    rimPower = 2.6,
    brush = 0.055,
    foliage = false,
    wind = 0.0,
    shadowStrength = 0.42,
    vertexColors = false,
    side = T.FrontSide,
    transparent = false,
    opacity = 1.0,
    alphaTest = 0.0,
    map = null,
    emissive = 0x000000,
    emissiveIntensity = 0.0,
    depthWrite = true,
  } = opts;

  const key =
    !map && !transparent && emissive === 0
      ? `${color}|${rim}|${rimPower}|${brush}|${foliage}|${wind}|${shadowStrength}|${vertexColors}|${side}`
      : null;
  if (key && matCache.has(key)) return matCache.get(key);

  const m = new T.MeshToonMaterial({
    color,
    gradientMap: foliage ? RAMP_FOLIAGE : RAMP_SOFT,
    vertexColors,
    side,
    transparent,
    opacity,
    alphaTest,
    map,
    emissive,
    emissiveIntensity,
    depthWrite,
  });

  const localUniforms = {
    uRimStrength: { value: rim },
    uRimPower: { value: rimPower },
    uBrushAmp: { value: brush },
    uWindAmp: { value: wind },
    uShadowStrength: { value: shadowStrength },
    uIsFoliage: { value: foliage ? 1.0 : 0.0 },
  };

  m.customProgramCacheKey = () =>
    `ghibli_toon_v1_${wind > 0 ? 'w' : 's'}_${foliage ? 'f' : 'b'}`;

  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, PALETTE, localUniforms);

    shader.vertexShader = shader.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
        uniform float uTime, uWind, uWindAmp;
        varying vec3 vGWorldPos;
        varying vec3 vGWorldNormal;`
      )
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
        if (uWindAmp > 0.0001) {
          vec4 wBase = modelMatrix * vec4(transformed, 1.0);
          #ifdef USE_INSTANCING
            wBase = modelMatrix * instanceMatrix * vec4(transformed, 1.0);
          #endif
          float hFactor = clamp((transformed.y + 0.35) * 1.15, 0.0, 1.6);
          float gust = sin(uTime * (2.4 + uWind * 1.4) + wBase.x * 0.85 + wBase.z * 0.65)
                     + 0.45 * sin(uTime * 4.7 + wBase.x * 2.1 - wBase.z * 1.7);
          transformed.x += gust * uWindAmp * uWind * hFactor * hFactor;
          transformed.z += cos(uTime * 2.1 + wBase.x * 1.1) * uWindAmp * 0.45 * uWind * hFactor * hFactor;
        }`
      )
      .replace(
        '#include <worldpos_vertex>',
        `#include <worldpos_vertex>
        vec4 gp = vec4(transformed, 1.0);
        #ifdef USE_INSTANCING
          gp = instanceMatrix * gp;
        #endif
        vGWorldPos = (modelMatrix * gp).xyz;
        vec3 gn = objectNormal;
        #ifdef USE_INSTANCING
          gn = mat3(instanceMatrix) * gn;
        #endif
        vGWorldNormal = normalize(mat3(modelMatrix) * gn);`
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
        uniform vec3 uShadowTint, uRimColor, uSunDir;
        uniform float uRimStrength, uRimPower, uBrushAmp, uShadowStrength, uIsFoliage, uMemoryWarm;
        varying vec3 vGWorldPos;
        varying vec3 vGWorldNormal;
        float gHash(vec3 p) {
          p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
          p *= 17.0;
          return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
        }
        float gNoise(vec3 x) {
          vec3 i = floor(x);
          vec3 f = fract(x);
          f = f * f * (3.0 - 2.0 * f);
          return mix(
            mix(mix(gHash(i + vec3(0,0,0)), gHash(i + vec3(1,0,0)), f.x),
                mix(gHash(i + vec3(0,1,0)), gHash(i + vec3(1,1,0)), f.x), f.y),
            mix(mix(gHash(i + vec3(0,0,1)), gHash(i + vec3(1,0,1)), f.x),
                mix(gHash(i + vec3(0,1,1)), gHash(i + vec3(1,1,1)), f.x), f.y),
            f.z
          );
        }`
      )
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
        if (uBrushAmp > 0.001) {
          float b1 = gNoise(vGWorldPos * 3.4);
          float b2 = gNoise(vGWorldPos * 9.5 + vec3(4.1, 1.7, 2.3));
          float stroke = (b1 * 0.65 + b2 * 0.35 - 0.5) * 2.0;
          diffuseColor.rgb *= (1.0 + stroke * uBrushAmp);
        }`
      )
      .replace(
        'vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;',
        `vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;
        // Ghibli warm-lit / cool-shadow hue shift so shadows feel lush & luminous instead of muddy grey
        float directLum = dot(reflectedLight.directDiffuse, vec3(0.299, 0.587, 0.114));
        float shadowMask = 1.0 - smoothstep(0.06, 0.52, directLum);
        vec3 coolShadow = diffuseColor.rgb * uShadowTint * (uIsFoliage > 0.5 ? 0.78 : 0.65);
        outgoingLight = mix(outgoingLight, mix(outgoingLight * 0.62, coolShadow, 0.72), shadowMask * uShadowStrength);

        // Foliage translucent crown sunlight lift
        if (uIsFoliage > 0.5) {
          float sunUp = smoothstep(-0.15, 0.85, dot(normalize(vGWorldNormal), normalize(uSunDir + vec3(0.0, 0.55, 0.0))));
          outgoingLight += diffuseColor.rgb * uRimColor * sunUp * 0.14;
        }

        // Crisp warm Ghibli / Breath-of-the-Wild Fresnel rim light
        vec3 viewDir = normalize(vViewPosition);
        float fresnel = pow(1.0 - clamp(dot(normalize(normal), viewDir), 0.0, 1.0), uRimPower);
        float rimAlign = smoothstep(-0.35, 0.65, dot(normalize(vGWorldNormal), normalize(uSunDir + vec3(0.0, 0.35, 0.0))));
        float rimAmount = fresnel * (0.35 + 0.65 * rimAlign) * uRimStrength;
        outgoingLight += uRimColor * rimAmount * (0.45 + 0.55 * diffuseColor.rgb);

        // Subtle golden memory glow
        if (uMemoryWarm > 0.01) {
          outgoingLight = mix(outgoingLight, outgoingLight * vec3(1.09, 1.02, 0.91) + vec3(0.04, 0.025, 0.008), uMemoryWarm);
        }`
      );
  };

  if (key) matCache.set(key, m);
  return m;
}

/**
 * Hand-painted luminous wolf iris texture via offscreen Canvas2D.
 */
export function makeEyeTexture(outerHex = '#5d270e', midHex = '#e68419', glowHex = '#ffd76b') {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext('2d');
  // Sclera base (warm ivory)
  ctx.fillStyle = '#fff5e0';
  ctx.fillRect(0, 0, 256, 256);

  const cx = 128;
  const cy = 128;
  // Soft outer limbal shadow
  const limbal = ctx.createRadialGradient(cx, cy, 42, cx, cy, 98);
  limbal.addColorStop(0, midHex);
  limbal.addColorStop(0.68, outerHex);
  limbal.addColorStop(0.92, '#241418');
  limbal.addColorStop(1, '#fff5e0');
  ctx.fillStyle = limbal;
  ctx.beginPath();
  ctx.arc(cx, cy, 98, 0, Math.PI * 2);
  ctx.fill();

  // Warm lower crescent bounce (classic Ghibli/anime expressive eye)
  const bounce = ctx.createRadialGradient(cx, cy + 34, 8, cx, cy + 28, 62);
  bounce.addColorStop(0, glowHex);
  bounce.addColorStop(0.65, 'rgba(255,190,70,0.45)');
  bounce.addColorStop(1, 'rgba(255,190,70,0)');
  ctx.fillStyle = bounce;
  ctx.beginPath();
  ctx.arc(cx, cy, 86, 0, Math.PI * 2);
  ctx.fill();

  // Subtle radial iris fibers
  ctx.save();
  ctx.translate(cx, cy);
  for (let i = 0; i < 42; i++) {
    const a = (i / 42) * Math.PI * 2;
    ctx.strokeStyle = i % 2 ? 'rgba(255,220,120,0.16)' : 'rgba(60,20,8,0.18)';
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * 34, Math.sin(a) * 34);
    ctx.lineTo(Math.cos(a) * 82, Math.sin(a) * 82);
    ctx.stroke();
  }
  ctx.restore();

  // Upper eyelid soft ambient cast shadow across top of iris
  const topShade = ctx.createLinearGradient(0, cy - 95, 0, cy + 10);
  topShade.addColorStop(0, 'rgba(24,18,38,0.68)');
  topShade.addColorStop(0.55, 'rgba(24,18,38,0.18)');
  topShade.addColorStop(1, 'rgba(24,18,38,0)');
  ctx.fillStyle = topShade;
  ctx.beginPath();
  ctx.arc(cx, cy, 92, 0, Math.PI * 2);
  ctx.fill();

  // Deep glossy pupil
  ctx.fillStyle = '#12101c';
  ctx.beginPath();
  ctx.ellipse(cx, cy - 2, 42, 48, 0, 0, Math.PI * 2);
  ctx.fill();

  // Twin luminous Ghibli catchlights
  ctx.fillStyle = '#fffdf6';
  ctx.beginPath();
  ctx.ellipse(cx - 26, cy - 30, 17, 20, -0.3, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = 'rgba(255,250,235,0.85)';
  ctx.beginPath();
  ctx.arc(cx + 24, cy + 24, 8, 0, Math.PI * 2);
  ctx.fill();

  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Soft watercolor cloud/mist puff sprite texture for flood spray & drifting forest mist.
 */
export function makeMistPuffTexture() {
  const c = document.createElement('canvas');
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext('2d');
  ctx.clearRect(0, 0, 128, 128);
  const lobes = [
    [64, 64, 46, 0.72],
    [46, 58, 34, 0.55],
    [82, 60, 32, 0.55],
    [62, 46, 30, 0.50],
    [66, 78, 32, 0.45],
  ];
  for (const [x, y, r, a] of lobes) {
    const g = ctx.createRadialGradient(x, y, 2, x, y, r);
    g.addColorStop(0, `rgba(255,252,244,${a})`);
    g.addColorStop(0.55, `rgba(244,248,255,${a * 0.55})`);
    g.addColorStop(1, 'rgba(244,248,255,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Create a Ghibli spherical-normal billowing foliage cluster geometry.
 * By projecting vertex normals outward from a slightly lower center, the entire cluster
 * shades like a soft hand-painted cloud instead of sharp faceted triangles.
 */
export function makeCloudPuffGeometry(radius = 1, detail = 2, squashY = 0.78, seed = 1) {
  const geo = new T.IcosahedronGeometry(radius, detail);
  const pos = geo.attributes.position;
  const norm = new Float32Array(pos.count * 3);
  const v = new T.Vector3();
  const n = new T.Vector3();
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    const a = Math.atan2(v.z, v.x);
    const e = Math.asin(Math.max(-1, Math.min(1, v.y / radius)));
    // Soft multi-lobe organic cloud puff displacement
    const lobe =
      1.0 +
      0.16 * Math.sin(3 * a + seed) * Math.cos(2 * e) +
      0.11 * Math.cos(5 * a - seed * 1.7) * Math.cos(e) +
      0.08 * Math.sin(4 * e + seed * 0.9);
    v.multiplyScalar(lobe);
    v.y *= squashY;
    // Slight dome lift so bottom is flatter like painted foliage boughs
    if (v.y < 0) v.y *= 0.65;
    pos.setXYZ(i, v.x, v.y, v.z);

    // Spherical normal projected from slightly below center -> luminous painted top, soft cool underside
    n.set(v.x, v.y + radius * 0.32, v.z).normalize();
    norm[i * 3] = n.x;
    norm[i * 3 + 1] = n.y;
    norm[i * 3 + 2] = n.z;
  }
  geo.setAttribute('normal', new T.BufferAttribute(norm, 3));
  return geo;
}
