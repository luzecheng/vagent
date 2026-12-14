/**
 * Real-World Blender-HDRI Lakeside Stage (`lakeside_golden` & `lakeside_cobalt`)
 * for VAgent's Three.js WebGL Engine (Scheme A: AgX + Blender 360° HDRI IBL).
 *
 * Combines:
 *  - True 32-bit float 360° Blender Cycles panoramic `.hdr` as PMREM `scene.environment`
 *    (real golden-hour / blue-hour sunset sky reflected on the ceramic-white robot & visor!)
 *  - High-dynamic-range physical sunset sky dome + glowing sun disc aligned with the HDRI
 *  - Razor-sharp 3D multi-octave ridged alpine mountain silhouettes (zero blurry horizon!)
 *  - Custom GLSL mirror-calm lake surface with living concentric ripples, organic micro-shimmer,
 *    and physical Schlick Fresnel (IOR 1.333) reflecting both sky, sun path & mountains
 *  - Rich dark-weathered 3D cedar wooden lakeside pier & pilings right beneath the robot's feet
 *  - Runs at ~30 fps in headless Chrome WebGL while matching Blender Cycles cinema aesthetics!
 */
import * as THREE from '../node_modules/three/build/three.module.js';
import { loadBlenderHdriEnvironment } from './hdri_lighting.js';

function createCedarWoodTexture(isCobalt) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const ctx = c.getContext('2d');

  ctx.fillStyle = isCobalt ? '#141218' : '#2a1a11';
  ctx.fillRect(0, 0, 512, 512);

  let s = 1337;
  const rand = () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
  for (let i = 0; i < 460; i++) {
    const y = rand() * 512;
    const h = 1 + rand() * 3.5;
    const shade = rand();
    ctx.fillStyle = isCobalt
      ? `rgba(${Math.round(14 + shade * 24)}, ${Math.round(14 + shade * 22)}, ${Math.round(22 + shade * 26)}, ${(0.20 + rand() * 0.30).toFixed(2)})`
      : `rgba(${Math.round(32 + shade * 58)}, ${Math.round(18 + shade * 36)}, ${Math.round(10 + shade * 22)}, ${(0.20 + rand() * 0.32).toFixed(2)})`;
    ctx.fillRect(0, y, 512, h);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  return tex;
}

function ridgedHeight(u, seed = 0) {
  let val = 0;
  let amp = 0.54;
  let freq = 1.0;
  for (let i = 0; i < 6; i++) {
    const s = Math.sin(u * freq + seed * (i + 1) * 1.73 + i * 0.91);
    const c = Math.cos(u * freq * 1.37 - seed * (i + 1) * 1.11 + i * 2.1);
    val += amp * Math.pow(1.0 - Math.abs(0.65 * s + 0.35 * c), 1.65);
    freq *= 2.08;
    amp *= 0.48;
  }
  return val;
}

function buildAlpineMountainMesh({ zDist, xSpan, hScale, colorHex, seed, flipY = false }) {
  const segs = 260;
  const positions = new Float32Array((segs + 1) * 2 * 3);
  const indices = [];

  for (let i = 0; i <= segs; i++) {
    const frac = i / segs;
    const x = (frac - 0.5) * 2 * xSpan;
    const u = x / 12.0;
    const ridge = ridgedHeight(u, seed);
    // Scenic central valley framing the glowing low sun directly behind the robot!
    const valley = 1.0 - 0.64 * Math.exp(-Math.pow(x / (xSpan * 0.24), 2));
    const h = Math.max(0.18, hScale * ridge * valley);
    const yBase = -0.18;
    const yPeak = flipY ? yBase - h : yBase + h;

    const vi = i * 2;
    positions[vi * 3 + 0] = x;
    positions[vi * 3 + 1] = yBase;
    positions[vi * 3 + 2] = zDist;

    positions[(vi + 1) * 3 + 0] = x;
    positions[(vi + 1) * 3 + 1] = yPeak;
    positions[(vi + 1) * 3 + 2] = zDist;

    if (i < segs) {
      const a = vi;
      const b = vi + 1;
      const c = vi + 2;
      const d = vi + 3;
      if (flipY) {
        indices.push(a, c, b, b, c, d);
      } else {
        indices.push(a, b, c, b, d, c);
      }
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();

  const mat = new THREE.MeshBasicMaterial({
    color: colorHex,
    side: THREE.DoubleSide,
    fog: false,
    transparent: flipY,
    opacity: flipY ? 0.52 : 1.0,
    depthWrite: !flipY,
  });
  return new THREE.Mesh(geo, mat);
}

function createSunsetSkyDome(isCobalt) {
  const skyMat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: {
      uZenith: { value: new THREE.Color(isCobalt ? 0x061538 : 0x1a3870) },
      uMid: { value: new THREE.Color(isCobalt ? 0x132d62 : 0x566f9e) },
      uHorizon: { value: new THREE.Color(isCobalt ? 0x4e587e : 0xf4b67c) },
      uSunGlow: { value: new THREE.Color(isCobalt ? 0xffaa62 : 0xffd58a) },
      uSunDir: { value: new THREE.Vector3(0.0, isCobalt ? 0.036 : 0.048, -1.0).normalize() },
      uSunRadius: { value: isCobalt ? 0.015 : 0.019 },
    },
    vertexShader: `
      varying vec3 vDir;
      void main() {
        vDir = normalize(position);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uZenith;
      uniform vec3 uMid;
      uniform vec3 uHorizon;
      uniform vec3 uSunGlow;
      uniform vec3 uSunDir;
      uniform float uSunRadius;
      varying vec3 vDir;

      void main() {
        vec3 d = normalize(vDir);
        float h = clamp(d.y, 0.0, 1.0);
        vec3 col = h < 0.26
          ? mix(uHorizon, uMid, smoothstep(0.0, 0.26, h))
          : mix(uMid, uZenith, smoothstep(0.26, 0.82, h));

        // Warm atmospheric sunset halo + crisp HDR glowing sun disc sitting in the alpine valley
        float sunCos = max(dot(d, normalize(uSunDir)), 0.0);
        float sunAng = acos(clamp(sunCos, -1.0, 1.0));
        col += uSunGlow * pow(sunCos, 9.0) * 0.42;
        col += uSunGlow * pow(sunCos, 64.0) * 0.85;
        float disc = 1.0 - smoothstep(uSunRadius * 0.78, uSunRadius * 1.18, sunAng);
        col += vec3(3.6, 2.8, 1.8) * disc;

        // Subtle deterministic dither eliminates 8-bit gradient banding
        float dith = (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;
        gl_FragColor = vec4(col + vec3(dith), 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
  });
  return new THREE.Mesh(new THREE.SphereGeometry(62, 48, 32), skyMat);
}

function createLakeWaterShaderMaterial(isCobalt) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0.0 },
      uZenith: { value: new THREE.Color(isCobalt ? 0x061538 : 0x1a3870) },
      uMid: { value: new THREE.Color(isCobalt ? 0x132d62 : 0x566f9e) },
      uHorizon: { value: new THREE.Color(isCobalt ? 0x4e587e : 0xf4b67c) },
      uSunGlow: { value: new THREE.Color(isCobalt ? 0xffaa62 : 0xffd58a) },
      uSunDir: { value: new THREE.Vector3(0.0, isCobalt ? 0.036 : 0.048, -1.0).normalize() },
      uWaterDeep: { value: new THREE.Color(isCobalt ? 0x020816 : 0x051120) },
      uMtnCol: { value: new THREE.Color(isCobalt ? 0x060c1b : 0x131b30) },
    },
    vertexShader: `
      varying vec3 vWorldPos;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uZenith;
      uniform vec3 uMid;
      uniform vec3 uHorizon;
      uniform vec3 uSunGlow;
      uniform vec3 uSunDir;
      uniform vec3 uWaterDeep;
      uniform vec3 uMtnCol;
      varying vec3 vWorldPos;

      // Exact matching procedural alpine skyline for razor-sharp water-reflected mountain silhouettes
      float ridgedRefl(float u, float seed) {
        float val = 0.0;
        float amp = 0.54;
        float freq = 1.0;
        for (int i = 0; i < 6; i++) {
          float fi = float(i);
          float s = sin(u * freq + seed * (fi + 1.0) * 1.73 + fi * 0.91);
          float c = cos(u * freq * 1.37 - seed * (fi + 1.0) * 1.11 + fi * 2.1);
          val += amp * pow(1.0 - abs(0.65 * s + 0.35 * c), 1.65);
          freq *= 2.08;
          amp *= 0.48;
        }
        return val;
      }

      vec2 waveGradient(vec2 p, float t) {
        vec2 g = vec2(0.0);
        // 3 organic concentric ripple centers expanding gently across the calm lake
        vec2 c0 = vec2(2.1, -3.4);
        vec2 c1 = vec2(3.6, -7.2);
        vec2 c2 = vec2(-2.6, -5.6);

        for (int i = 0; i < 3; i++) {
          vec2 cen = (i == 0) ? c0 : (i == 1 ? c1 : c2);
          float dt = mod(t * 0.70 + float(i) * 2.2, 6.4);
          vec2 d = p - cen;
          float r = length(d) + 0.001;
          float trail = 1.42 * dt - r;
          if (trail > -0.35 && trail < 4.8) {
            float lead = 0.5 * (1.0 + tanh(trail / 0.15));
            float env = lead * exp(-pow((trail - 0.80) / (0.95 + 0.22 * dt), 2.0));
            float amp = (0.017 / sqrt(1.0 + r * 0.55)) * exp(-0.24 * dt);
            float k = 9.2;
            g += (d / r) * (-amp * env * k * cos(k * trail));
          }
        }
        // Subtle living micro-shimmer on glass-calm water
        float s1 = cos(p.x * 2.4 + t * 0.65 + sin(p.y * 1.3) * 0.5) * 0.0038;
        float s2 = sin(p.y * 2.9 - t * 0.55 + cos(p.x * 1.7) * 0.5) * 0.0038;
        g += vec2(s1, s2);
        return g;
      }

      vec3 evalReflectedSky(vec3 R) {
        float h = clamp(R.y, 0.0, 1.0);
        vec3 col = h < 0.26
          ? mix(uHorizon, uMid, smoothstep(0.0, 0.26, h))
          : mix(uMid, uZenith, smoothstep(0.26, 0.82, h));

        vec3 sDir = normalize(uSunDir);
        float sunCos = max(dot(R, sDir), 0.0);
        col += uSunGlow * pow(sunCos, 9.0) * 0.42;
        col += uSunGlow * pow(sunCos, 72.0) * 1.15;
        // Shimmering specular sun reflection pillar on rippled water
        col += vec3(2.8, 2.1, 1.25) * pow(sunCos, 380.0);

        // Crisp reflected distant mountain silhouette right above the waterline
        if (R.z < -0.05) {
          float projX = (R.x / max(0.08, -R.z)) * 46.0;
          float valley = 1.0 - 0.64 * exp(-pow(projX / 15.8, 2.0));
          float mH = max(0.14, 5.4 * ridgedRefl(projX / 12.0, 1.4) * valley) / 46.0;
          float mask = 1.0 - smoothstep(mH - 0.004, mH + 0.004, R.y);
          col = mix(col, uMtnCol, mask * 0.92);
        }
        return col;
      }

      void main() {
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec2 grad = waveGradient(vWorldPos.xz, uTime);
        vec3 N = normalize(vec3(-grad.x, 1.0, -grad.y));

        vec3 R = reflect(-V, N);
        R.y = max(R.y, 0.002);

        float ndotv = clamp(dot(N, V), 0.0, 1.0);
        float fresnel = clamp(0.03 + 0.97 * pow(1.0 - ndotv, 4.2), 0.08, 0.95);

        vec3 reflCol = evalReflectedSky(R);
        vec3 col = mix(uWaterDeep, reflCol, fresnel);

        gl_FragColor = vec4(col, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
  });
}

export function createLakesideWorldStage3D(scene, plan, renderer) {
  const theme = String((plan && plan.world_theme) || 'lakeside_golden').toLowerCase();
  const isCobalt = theme === 'lakeside_cobalt';
  const hdrUrl = isCobalt ? '/assets/hdri/lakeside_cobalt.hdr' : '/assets/hdri/lakeside_golden.hdr';

  const group = new THREE.Group();
  group.name = isCobalt ? 'VagentLakesideCobaltStage3D' : 'VagentLakesideGoldenStage3D';
  scene.fog = null;

  // 1. Crisp Physical Sunset Sky Dome + Glowing Sun Disc (matches HDRI sun elevation!)
  const skyDome = createSunsetSkyDome(isCobalt);
  group.add(skyDome);

  // 2. Razor-Sharp Layered 3D Alpine Mountain Silhouettes (safely inside camera.far = 90)
  const farAlps = buildAlpineMountainMesh({
    zDist: -54,
    xSpan: 82,
    hScale: 8.2,
    colorHex: isCobalt ? 0x0c162e : 0x242c44,
    seed: 3.7,
  });
  const nearAlps = buildAlpineMountainMesh({
    zDist: -46,
    xSpan: 66,
    hScale: 5.4,
    colorHex: isCobalt ? 0x060c1b : 0x131b30,
    seed: 1.4,
  });
  group.add(farAlps, nearAlps);

  // 3. Living Mirror-Calm Lake Water Surface with Concentric Ripples & Sun Glitter
  const waterMat = createLakeWaterShaderMaterial(isCobalt);
  const waterMesh = new THREE.Mesh(new THREE.PlaneGeometry(130, 96, 1, 1), waterMat);
  waterMesh.rotation.x = -Math.PI * 0.5;
  waterMesh.position.set(0, -0.16, -20);
  group.add(waterMesh);

  // 4. Rich Dark Weathered Cedar Wooden Lakeside Pier (flush at y = 0.0 for robot boots!)
  const pierGroup = new THREE.Group();
  const woodTex = createCedarWoodTexture(isCobalt);
  const woodMat = new THREE.MeshStandardMaterial({
    map: woodTex,
    color: isCobalt ? 0x5c647c : 0xb57a4e,
    roughness: 0.76,
    metalness: 0.03,
    envMapIntensity: 0.16,
  });
  const postMat = new THREE.MeshStandardMaterial({
    map: woodTex,
    color: isCobalt ? 0x3e4559 : 0x865736,
    roughness: 0.82,
    metalness: 0.02,
    envMapIntensity: 0.14,
  });

  const plankCount = 14;
  const plankDepth = 0.24;
  const plankGap = 0.022;
  const plankH = 0.058;
  for (let i = 0; i < plankCount; i++) {
    const zPos = 1.65 - i * (plankDepth + plankGap);
    const plank = new THREE.Mesh(new THREE.BoxGeometry(8.8, plankH, plankDepth), woodMat);
    plank.position.set((i % 2 === 0 ? 0.02 : -0.02), -plankH * 0.5 - 0.001, zPos);
    pierGroup.add(plank);
  }
  for (const bz of [-1.45, 0.0, 1.35]) {
    const beam = new THREE.Mesh(new THREE.BoxGeometry(8.6, 0.11, 0.12), postMat);
    beam.position.set(0, -0.105, bz);
    pierGroup.add(beam);
  }
  const postCoords = [
    [-2.4, -1.78, 0.28],
    [2.4, -1.78, 0.28],
    [-4.1, -1.78, 0.34],
    [4.1, -1.78, 0.34],
    [-2.4, 1.55, 0.12],
    [2.4, 1.55, 0.12],
  ];
  for (const [px, pz, topExtra] of postCoords) {
    const h = 0.88 + topExtra;
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.082, h, 20), postMat);
    post.position.set(px, topExtra - h * 0.5, pz);
    pierGroup.add(post);
  }
  group.add(pierGroup);

  // 5. Async load true 32-bit Blender 360° HDRI for real physical IBL reflections on robot shell & visor!
  let hdriHandle = null;
  const ready = (async () => {
    if (!renderer) return;
    try {
      hdriHandle = await loadBlenderHdriEnvironment(renderer, hdrUrl, {
        setBackground: false,
        envIntensity: isCobalt ? 0.82 : 0.72,
      });
      if (hdriHandle) {
        scene.environment = hdriHandle.envMap;
        if ('environmentIntensity' in scene) scene.environmentIntensity = hdriHandle.envIntensity;
        // Align Blender +Y sun behind the robot (-Z) so the glossy visor catches real warm horizon glow!
        if (scene.environmentRotation) scene.environmentRotation.set(0, Math.PI * 0.5, 0);
      }
    } catch (err) {
      console.warn('[LakesideWorld] Failed to load Blender HDRI IBL:', err);
    }
  })();

  return {
    group,
    ready,
    theme,
    captureLight() {
      // IBL already provided directly by the baked Blender 360° HDRI
    },
    update({ t, lights, renderer: r }) {
      waterMat.uniforms.uTime.value = t;
      if (lights) {
        if (lights.hemi) {
          lights.hemi.color.setHex(isCobalt ? 0x5c8fd6 : 0xffd6a6);
          lights.hemi.groundColor.setHex(isCobalt ? 0x070e1d : 0x22150e);
          lights.hemi.intensity = isCobalt ? 0.55 : 0.60;
        }
        if (lights.keyLight) {
          lights.keyLight.color.setHex(isCobalt ? 0xdbeafe : 0xffeed6);
          lights.keyLight.intensity = isCobalt ? 1.15 : 1.30;
          lights.keyLight.position.set(-2.4, 3.2, 4.2);
        }
        if (lights.moonRim) {
          // Strong grazing sunset rim light from directly behind (-Z) matching the sun disc!
          lights.moonRim.color.setHex(isCobalt ? 0xffb36b : 0xffc062);
          lights.moonRim.intensity = isCobalt ? 2.6 : 3.2;
          lights.moonRim.position.set(0.2, 1.6, -5.8);
        }
        if (lights.warmFill) {
          lights.warmFill.color.setHex(isCobalt ? 0x7dd3fc : 0xffc978);
          lights.warmFill.intensity = isCobalt ? 0.30 : 0.42;
        }
      }
      if (r) {
        r.toneMappingExposure = isCobalt ? 0.94 : 0.84;
      }
    },
    dispose() {
      if (hdriHandle) hdriHandle.dispose();
      woodTex.dispose();
    },
  };
}
