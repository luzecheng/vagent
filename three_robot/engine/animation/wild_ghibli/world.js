// Ghibli / Breath-of-the-Wild stylized forest valley, sky dome, fluffy foliage & painterly flood shader.
import * as T from 'three';
import { PALETTE, painterMat, makeCloudPuffGeometry, makeMistPuffTexture } from './painter.js';

const { sin, cos, PI, abs, max, min, exp } = Math;

export const V = (...xs) => new T.Vector3(...xs);
export const clamp = (x) => min(1, max(0, x));
export function ease(a, b, v) {
  const x = clamp((v - a) / (b - a));
  return x * x * (3 - 2 * x);
}
export const pulse = (t, a, b, c, d) => ease(a, b, t) * (1 - ease(c, d, t));
export function group(p, x = 0, y = 0, z = 0) {
  const g = new T.Group();
  p.add(g);
  g.position.set(x, y, z);
  return g;
}

// Shared wave height model (JS mirrors GLSL exactly so drifting logs & spray ride the real crest).
export function waveHeight(x, z, t, front, wave, height0) {
  const q = z - front + 0.35 * sin(x * 0.72 + t * 1.45) + 0.14 * sin(x * 1.65 - t * 2.8);
  const smoothstep = (e0, e1, v) => {
    const u = clamp((v - e0) / (e1 - e0));
    return u * u * (3 - 2 * u);
  };
  const ridge = 1.0 - smoothstep(-2.4, 2.8, q);
  const crest = exp(-q * q * 0.28);
  const swell =
    0.34 * sin(z * 1.35 - t * 4.2 + x * 0.55) +
    0.22 * cos(x * 1.85 + z * 0.95 + t * 3.1) +
    0.10 * sin(x * 3.1 - z * 2.4 + t * 5.2);
  const calm = 0.025 * cos(2.2 * x + z * 1.5 - t * 2.1) + 0.018 * sin(z * 4.2 - t * 2.8 + x * 1.3);
  return height0 + calm + wave * (ridge * 1.75 + crest * 1.25 + swell * (0.28 + 0.65 * ridge + 0.42 * crest));
}

function makeMountainRibbon(width, zPos, baseH, ampH, seed, baseColor, topColor, segs = 90) {
  const geo = new T.PlaneGeometry(width, 1, segs, 6);
  const pos = geo.attributes.position;
  const cols = new Float32Array(pos.count * 3);
  const c0 = new T.Color(baseColor);
  const c1 = new T.Color(topColor);
  const tmp = new T.Color();

  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const v = pos.getY(i) + 0.5; // 0 at bottom, 1 at crest
    const nx = x * 0.058 + seed;
    // Layered smooth storybook mountain silhouette (no harsh jagged cones)
    const ridge =
      0.52 * abs(sin(nx * 1.3 + 0.4)) +
      0.28 * sin(nx * 2.7 + seed * 1.9) * 0.5 +
      0.22 * cos(nx * 0.65 - seed) * 0.5 +
      0.16 * abs(cos(nx * 4.1 + seed * 2.3));
    const valleyDip = 1.0 - 0.36 * exp(-(x * x) / 210.0); // gentle valley dip in center framing sun
    const h = (baseH + ampH * max(0.15, ridge)) * valleyDip;
    const y = -3.8 + v * h;
    const zCurve = zPos - (1.0 - v) * 2.2 + sin(nx * 2.0) * 1.4;
    pos.setXYZ(i, x, y, zCurve);

    tmp.lerpColors(c0, c1, Math.pow(v, 1.35));
    cols[i * 3] = tmp.r;
    cols[i * 3 + 1] = tmp.g;
    cols[i * 3 + 2] = tmp.b;
  }
  geo.setAttribute('color', new T.BufferAttribute(cols, 3));
  geo.computeVertexNormals();
  return geo;
}

function makeCurvedGrassGeometry() {
  // Single curved tapered blade cluster (3 splayed blades per tuft) with root-to-tip vertex color gradient
  const verts = [];
  const colors = [];
  const indices = [];
  const cRoot = new T.Color(0x284e34);
  const cMid = new T.Color(0x5d8d44);
  const cTip = new T.Color(0xaed062);
  const tmp = new T.Color();

  const blades = [
    { ang: 0.0, lean: 0.16, h: 1.0, w: 0.048, ox: 0, oz: 0 },
    { ang: 2.1, lean: 0.22, h: 0.82, w: 0.042, ox: 0.02, oz: 0.015 },
    { ang: 4.3, lean: 0.19, h: 0.72, w: 0.038, ox: -0.02, oz: 0.01 },
  ];

  let vOffset = 0;
  for (const b of blades) {
    const segs = 4;
    const ca = cos(b.ang);
    const sa = sin(b.ang);
    for (let s = 0; s <= segs; s++) {
      const u = s / segs;
      const w = b.w * (1.0 - u * 0.92);
      const bend = b.lean * u * u;
      const y = b.h * u;
      const cx = b.ox + ca * bend;
      const cz = b.oz + sa * bend;
      const px = -sa * w;
      const pz = ca * w;
      tmp.copy(u < 0.5 ? cRoot.clone().lerp(cMid, u * 2) : cMid.clone().lerp(cTip, (u - 0.5) * 2));
      verts.push(cx - px, y, cz - pz, cx + px, y, cz + pz);
      colors.push(tmp.r, tmp.g, tmp.b, tmp.r, tmp.g, tmp.b);
      if (s < segs) {
        const a = vOffset + s * 2;
        indices.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
      }
    }
    vOffset += (segs + 1) * 2;
  }

  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.Float32BufferAttribute(verts, 3));
  geo.setAttribute('color', new T.Float32BufferAttribute(colors, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  // Tilt normals upward so grass catches lush overhead sky light cleanly
  const n = geo.attributes.normal;
  for (let i = 0; i < n.count; i++) {
    const v = new T.Vector3(n.getX(i) * 0.35, 0.92, n.getZ(i) * 0.35).normalize();
    n.setXYZ(i, v.x, v.y, v.z);
  }
  return geo;
}

export function landscape(scene) {
  let seed = 9412;
  const rand = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
  const R = (a, b) => a + (b - a) * rand();
  const pick = (a) => a[Math.floor(rand() * a.length)];

  // ── 1. Hand-Painted Ghibli Cumulus Sky Dome ──────────────────────────────────────────────
  const skyUniforms = {
    hi: { value: new T.Color(0x3a6fa8) },
    mid: { value: new T.Color(0xeda988) },
    lo: { value: new T.Color(0xffdfa3) },
    sunCol: { value: new T.Color(0xfff1c4) },
    cloudLit: { value: new T.Color(0xfff4dd) },
    cloudShade: { value: new T.Color(0x7c86ad) },
    sunDir: { value: new T.Vector3(0.14, 0.25, -0.96).normalize() },
    sunVis: { value: 1.0 },
    cloudCover: { value: 0.42 },
    t: { value: 0 },
  };

  const sky = new T.Mesh(
    new T.SphereGeometry(128, 48, 32),
    new T.ShaderMaterial({
      side: T.BackSide,
      depthWrite: false,
      uniforms: skyUniforms,
      vertexShader: `varying vec3 vRay;
      void main() {
        vRay = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
      fragmentShader: `
      uniform vec3 hi, mid, lo, sunCol, cloudLit, cloudShade, sunDir;
      uniform float sunVis, cloudCover, t;
      varying vec3 vRay;

      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
      float noise(vec2 p) {
        vec2 i = floor(p), f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
          mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x),
          f.y
        );
      }
      float fbm(vec2 p) {
        float v = 0.0, a = 0.5;
        mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
        for (int i = 0; i < 5; i++) {
          v += a * noise(p);
          p = rot * p * 2.03 + vec2(1.7, 9.2);
          a *= 0.5;
        }
        return v;
      }

      void main() {
        vec3 d = normalize(vRay);
        float y = clamp(d.y, 0.0, 1.0);

        // 3-stop painterly sky gradient
        vec3 col = mix(lo, mid, smoothstep(0.0, 0.24, y));
        col = mix(col, hi, smoothstep(0.20, 0.72, y));

        // Sun glow & crisp warm disc
        float sDot = max(0.0, dot(d, normalize(sunDir)));
        float sAngle = acos(clamp(sDot, -1.0, 1.0));
        col += sunCol * sunVis * (0.28 * exp(-sAngle * 3.2) + 0.62 * exp(-sAngle * 11.0));
        float disc = (1.0 - smoothstep(0.048, 0.056, sAngle)) * sunVis;
        col = mix(col, sunCol * 1.45, disc);

        // Ghibli sculpted cumulus clouds with sunlit upper-edge lighting
        if (d.y > 0.01) {
          vec2 uv = d.xz / (d.y + 0.16) * 1.15 + vec2(t * 0.014, t * 0.004);
          vec2 warp = vec2(fbm(uv * 1.3 + 2.1), fbm(uv * 1.3 - 3.4));
          float n1 = fbm(uv + warp * 0.55);
          // Second sample shifted toward sun for crisp hand-painted top rim lighting
          vec2 sunOff = normalize(sunDir.xz + vec2(0.001)) * 0.18;
          float nSun = fbm(uv + warp * 0.55 - sunOff);

          float thresh = mix(0.62, 0.34, cloudCover);
          float cloudMask = smoothstep(thresh, thresh + 0.14, n1) * smoothstep(0.02, 0.16, y);

          // Painterly billow shading: sunlit puff tops vs cool lavender undersides
          float puffLight = smoothstep(-0.08, 0.12, n1 - nSun) * 0.65 + smoothstep(thresh, thresh + 0.28, n1) * 0.35;
          puffLight = clamp(puffLight + pow(sDot, 4.0) * 0.35 * sunVis, 0.0, 1.0);
          // Subtle cel-stepped gouache cloud contour
          float banded = mix(puffLight, smoothstep(0.25, 0.45, puffLight) * 0.55 + smoothstep(0.60, 0.80, puffLight) * 0.45, 0.55);

          vec3 cCol = mix(cloudShade, cloudLit, banded);
          // Warm golden rim along cloud edges facing the sun
          float silverLining = smoothstep(thresh, thresh + 0.06, n1) * (1.0 - smoothstep(thresh + 0.06, thresh + 0.17, n1));
          cCol += sunCol * silverLining * (0.28 + 0.72 * pow(sDot, 3.0)) * sunVis * 0.65;

          col = mix(col, cCol, cloudMask * mix(0.78, 0.94, cloudCover));
        }

        // Horizon atmospheric blend
        col = mix(col, lo, smoothstep(0.09, -0.02, d.y) * 0.55);

        // Output linear HDR (OutputPass applies AgXToneMapping + sRGB once!)
        gl_FragColor = vec4(col, 1.0);
      }`,
    })
  );
  sky.renderOrder = -10;
  scene.add(sky);

  // ── 2. Lighting & Atmospheric Fog ────────────────────────────────────────────────────────
  const fog = (scene.fog = new T.FogExp2(0xffd2a6, 0.022));

  const hemi = new T.HemisphereLight(0xfff0d4, 0x5c6e78, 1.15);
  scene.add(hemi);

  const sun = new T.DirectionalLight(0xffe7bd, 1.95);
  sun.position.set(-4.5, 8.5, 4.2);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -7.5, right: 7.5, top: 7.5, bottom: -5.5, near: 0.5, far: 30 });
  sun.shadow.bias = -0.00035;
  sun.shadow.normalBias = 0.018;
  scene.add(sun);
  scene.add(sun.target);

  const bounce = new T.DirectionalLight(0x8ec5d6, 0.45);
  bounce.position.set(4, 2, 5);
  scene.add(bounce);

  // ── 3. Three-Layer Atmospheric Mountain Ridges (Storybook / Firewatch depth) ────────────
  const mtnGroup = group(scene);
  const mtnFarMat = painterMat(0xffffff, { vertexColors: true, rim: 0.14, brush: 0.04, shadowStrength: 0.25 });
  const mtnMidMat = painterMat(0xffffff, { vertexColors: true, rim: 0.18, brush: 0.05, shadowStrength: 0.35 });
  const mtnNearMat = painterMat(0xffffff, { vertexColors: true, rim: 0.22, brush: 0.06, shadowStrength: 0.4 });

  const mtnFar = new T.Mesh(makeMountainRibbon(130, -54, 14.5, 16.0, 1.2, 0x6f7da3, 0xb9b4cc), mtnFarMat);
  const mtnMid = new T.Mesh(makeMountainRibbon(105, -36, 9.2, 10.5, 3.8, 0x4b6a7a, 0x799699), mtnMidMat);
  const mtnNear = new T.Mesh(makeMountainRibbon(82, -21, 4.8, 5.6, 7.1, 0x355c57, 0x5c876c), mtnNearMat);
  mtnGroup.add(mtnFar, mtnMid, mtnNear);

  // ── 4. Ghibli Fluffy Cloud-Cluster Forest Trees ──────────────────────────────────────────
  const dummy = new T.Object3D();
  function buildInstanced(parent, geo, rows, material, cast = false, receive = true) {
    const m = new T.InstancedMesh(geo, material, rows.length);
    const col = new T.Color();
    rows.forEach(([x, y, z, sx, sy, sz, hex, rx, ry, rz], i) => {
      dummy.position.set(x, y, z);
      dummy.scale.set(sx, sy, sz);
      dummy.rotation.set(rx || 0, ry || 0, rz || 0);
      dummy.updateMatrix();
      m.setMatrixAt(i, dummy.matrix);
      m.setColorAt(i, col.setHex(hex));
    });
    m.castShadow = cast;
    m.receiveShadow = receive;
    parent.add(m);
    return m;
  }

  const trunkRows = [];
  const puffRowsA = [];
  const puffRowsB = [];

  const pinePalettes = [
    [0x244c44, 0x2f644d, 0x458057, 0x6ba262, 0x8ebc69],
    [0x1f424a, 0x2a5a56, 0x3d7661, 0x5c946b, 0x82b274],
    [0x2a503f, 0x3b6c4a, 0x548a54, 0x77a95f, 0xa2c76e],
  ];

  function addGhibliTree(x, y, z, h, detail = true) {
    const lean = R(-0.07, 0.07);
    const pal = pick(pinePalettes);
    const trunkR = h * 0.032;
    trunkRows.push([x, y + h * 0.42, z, trunkR, h * 0.85, trunkR, pick([0x5a4036, 0x6a4b3d, 0x4c3732]), 0, rand() * PI, lean]);

    const tiers = detail ? 6 : 5;
    const baseW = h * R(0.22, 0.27);
    for (let t = 0; t < tiers; t++) {
      const u = t / (tiers - 1);
      const ty = y + h * (0.18 + u * 0.78);
      const tw = baseW * (1.0 - 0.72 * u);
      const col = pal[min(pal.length - 1, Math.floor(u * pal.length))];
      const tx = x - lean * (ty - y);
      // Tall overlapping billowy conifer crown puff (lush continuous forest silhouette, no floating pancakes!)
      puffRowsA.push([tx, ty, z, tw * 0.96, tw * 1.18, tw * 0.96, col, R(-0.12, 0.12), rand() * PI * 2, R(-0.12, 0.12)]);
      const ringCount = detail ? (u < 0.75 ? 5 : 3) : 4;
      for (let k = 0; k < ringCount; k++) {
        const ang = (k / ringCount) * PI * 2 + t * 0.9 + rand() * 0.35;
        const rad = tw * 0.48;
        const subCol = pal[min(pal.length - 1, max(0, Math.floor(u * pal.length) + (k % 2 === 0 ? 1 : 0)))];
        const target = (k + t) % 2 === 0 ? puffRowsA : puffRowsB;
        target.push([
          tx + cos(ang) * rad,
          ty - tw * 0.12 + R(-0.08, 0.10),
          z + sin(ang) * rad,
          tw * R(0.58, 0.76),
          tw * R(0.68, 0.88),
          tw * R(0.58, 0.76),
          subCol,
          R(-0.18, 0.18),
          ang,
          R(-0.18, 0.18),
        ]);
      }
    }
  }

  // Far hillside trees
  for (let i = 0; i < 110; i++) {
    const x = R(-28, 28);
    const z = R(-22, -12.5);
    addGhibliTree(x, R(-1.6, -0.7), z, R(3.2, 6.2) + abs(x) * 0.1, false);
  }
  // Mid valley forest framing the river channel (keeping center clear for flood vista!)
  for (const side of [-1, 1]) {
    for (let i = 0; i < 24; i++) {
      const x = side * R(4.6, 20.5);
      const z = R(-11.5, -4.8);
      addGhibliTree(x, -1.25, z, R(5.0, 9.2), true);
    }
  }
  // Near riverbank sentinel trees
  for (const side of [-1, 1]) {
    for (let i = 0; i < 5; i++) {
      addGhibliTree(side * (3.6 + i * 2.1), -0.55, -2.5 - R(0.2, 1.3), R(4.8, 8.2), true);
    }
  }

  const trunkMat = painterMat(0xffffff, { rim: 0.22, brush: 0.08, shadowStrength: 0.48 });
  const foliageMat = painterMat(0xffffff, { foliage: true, wind: 0.032, rim: 0.36, rimPower: 2.3, brush: 0.065, shadowStrength: 0.44 });

  buildInstanced(scene, new T.CylinderGeometry(0.45, 1.0, 1.0, 9), trunkRows, trunkMat, false, true);
  buildInstanced(scene, makeCloudPuffGeometry(1.0, 2, 0.78, 1.3), puffRowsA, foliageMat, false, true);
  buildInstanced(scene, makeCloudPuffGeometry(1.0, 2, 0.72, 4.7), puffRowsB, foliageMat, false, true);

  // ── 5. Graceful Storybook Framing Boughs (Replaces old "broccoli sphere grid" giant!) ───
  const framingBoughs = group(scene);
  const boughPuffGeo = makeCloudPuffGeometry(1.0, 2, 0.65, 2.9);
  const boughDarkMat = painterMat(0x285641, { foliage: true, wind: 0.04, rim: 0.42, brush: 0.07 });
  const boughLitMat = painterMat(0x4f8d53, { foliage: true, wind: 0.048, rim: 0.52, brush: 0.06 });
  const boughGoldMat = painterMat(0x88b861, { foliage: true, wind: 0.055, rim: 0.6, brush: 0.05 });
  const branchMat = painterMat(0x4c362d, { rim: 0.24, brush: 0.08 });

  for (const side of [-1, 1]) {
    const bGroup = group(framingBoughs, side * 3.1, 0, -0.35);
    // Curved overhanging branch silhouette
    const curve = new T.CatmullRomCurve3([
      V(0, 0.5, 0),
      V(-side * 0.25, 2.4, 0.2),
      V(-side * 1.15, 3.65, 0.55),
      V(-side * 2.15, 3.95, 0.85),
    ]);
    const branch = new T.Mesh(new T.TubeGeometry(curve, 16, 0.14, 8, false), branchMat);
    bGroup.add(branch);

    // Organic asymmetrical clusters of sunlit painterly leaf puffs hanging gracefully in top corners
    const clusters = [
      [-side * 1.15, 3.72, 0.55, 0.85, 0.52, 0.65, boughDarkMat],
      [-side * 1.72, 3.98, 0.72, 0.78, 0.48, 0.62, boughLitMat],
      [-side * 2.15, 3.78, 0.92, 0.62, 0.38, 0.52, boughGoldMat],
      [-side * 0.65, 3.25, 0.38, 0.72, 0.46, 0.58, boughDarkMat],
      [-side * 1.42, 3.46, 0.68, 0.56, 0.36, 0.48, boughLitMat],
      [-side * 1.92, 4.22, 0.75, 0.66, 0.42, 0.52, boughGoldMat],
    ];
    for (const [cx, cy, cz, sx, sy, sz, mat] of clusters) {
      const puff = new T.Mesh(boughPuffGeo, mat);
      puff.position.set(cx, cy, cz);
      puff.scale.set(sx, sy, sz);
      puff.rotation.set(R(-0.3, 0.3), R(0, PI), R(-0.25, 0.25));
      bGroup.add(puff);
    }
  }

  // ── 6. Volumetric Sunbeams / God-Ray Light Shafts (Storybook atmosphere!) ───────────────
  const sunbeams = group(scene);
  const beamMat = new T.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: T.AdditiveBlending,
    side: T.DoubleSide,
    uniforms: {
      uColor: { value: new T.Color(0xffe6a8) },
      uOpacity: { value: 0.18 },
      uTime: PALETTE.uTime,
    },
    vertexShader: `varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `uniform vec3 uColor; uniform float uOpacity, uTime; varying vec2 vUv;
    void main() {
      float edge = smoothstep(0.0, 0.38, vUv.x) * (1.0 - smoothstep(0.62, 1.0, vUv.x));
      float vert = smoothstep(0.0, 0.32, vUv.y) * (1.0 - smoothstep(0.55, 1.0, vUv.y));
      float shimmer = 0.82 + 0.18 * sin(uTime * 1.4 + vUv.x * 5.0);
      float a = edge * vert * uOpacity * shimmer;
      gl_FragColor = vec4(uColor, a);
    }`,
  });
  const beamSpecs = [
    [-1.4, 2.8, -1.6, 1.5, 6.8, -0.34],
    [0.5, 3.1, -2.2, 1.9, 7.4, -0.32],
    [1.8, 2.6, -1.2, 1.3, 6.2, -0.36],
  ];
  for (const [bx, by, bz, bw, bh, rot] of beamSpecs) {
    const q = new T.Mesh(new T.PlaneGeometry(bw, bh), beamMat);
    q.position.set(bx, by, bz);
    q.rotation.z = rot;
    sunbeams.add(q);
  }

  // ── 7. Sculpted Undulating Riverbank Meadow & Windswept Grass ────────────────────────────
  const bank = group(scene);
  const terrainGeo = new T.PlaneGeometry(44, 11.5, 88, 28);
  terrainGeo.rotateX(-PI / 2);
  const tPos = terrainGeo.attributes.position;
  const tCol = new Float32Array(tPos.count * 3);
  const cBankGrass = new T.Color(0x528148);
  const cBankMoss = new T.Color(0x3f6942);
  const cBankShore = new T.Color(0x887d5e);
  const tmpC = new T.Color();

  for (let i = 0; i < tPos.count; i++) {
    const x = tPos.getX(i);
    const z = tPos.getZ(i) + 2.35; // spans z from -3.4 to +8.1
    // Keep z around [-0.9, +1.5] flat at y=0 for clean paw contact; slope down to river at z < -1.1
    const shoreSlope = ease(-1.05, -2.85, z);
    const hillSlope = ease(2.2, 6.5, z);
    const undul = (0.08 * sin(x * 0.45) + 0.05 * cos(x * 1.1 + z)) * (1.0 - pulse(z, -1.2, -0.7, 1.1, 1.8));
    const y = -0.02 - shoreSlope * 1.05 + hillSlope * 0.65 + undul;
    tPos.setXYZ(i, x, y, z);

    tmpC.copy(cBankGrass).lerp(cBankMoss, 0.5 + 0.5 * sin(x * 0.6 + z * 0.9));
    tmpC.lerp(cBankShore, shoreSlope * 0.85);
    tCol[i * 3] = tmpC.r;
    tCol[i * 3 + 1] = tmpC.g;
    tCol[i * 3 + 2] = tmpC.b;
  }
  terrainGeo.setAttribute('color', new T.BufferAttribute(tCol, 3));
  terrainGeo.computeVertexNormals();
  const soil = new T.Mesh(
    terrainGeo,
    painterMat(0xffffff, { vertexColors: true, rim: 0.16, brush: 0.075, shadowStrength: 0.45 })
  );
  soil.receiveShadow = true;
  bank.add(soil);

  // Smooth river boulders & pebbles
  const rockGeo = makeCloudPuffGeometry(1.0, 1, 0.62, 6.2);
  const rockRows = [];
  for (let i = 0; i < 240; i++) {
    const nearShore = i < 165;
    const x = R(-16, 16);
    const z = nearShore ? R(-2.2, -1.12) : R(2.1, 4.4);
    const w = R(0.14, 0.58);
    const y = nearShore ? -0.18 - ease(-1.1, -2.2, z) * 0.45 : -0.08;
    rockRows.push([x, y, z, w, w * R(0.45, 0.78), w * R(0.62, 0.92), pick([0x727882, 0x626c75, 0x867b72, 0x5c6866]), R(-0.2, 0.2), rand() * PI * 2, R(-0.2, 0.2)]);
  }
  const rockMat = painterMat(0xffffff, { rim: 0.26, brush: 0.09, shadowStrength: 0.5 });
  buildInstanced(bank, rockGeo, rockRows, rockMat, true, true);

  // Lush curved grass tufts with root-to-tip gradient & traveling wind waves
  const grassGeo = makeCurvedGrassGeometry();
  const grassMat = painterMat(0xffffff, {
    vertexColors: true,
    foliage: true,
    wind: 0.075,
    rim: 0.34,
    brush: 0.04,
    side: T.DoubleSide,
    shadowStrength: 0.38,
  });

  const grassRows = [];
  const flowerRows = [];
  const flowerCenterRows = [];
  for (let i = 0; i < 2800; i++) {
    const x = R(-14.5, 14.5);
    const z = R(-1.32, 4.2);
    // Keep narrow footpath slightly shorter so wolf paws stay cleanly readable
    const pathFactor = abs(z) < 0.55 ? 0.48 : 1.0;
    const h = R(0.16, 0.42) * pathFactor;
    const y = -0.02 - ease(-1.05, -2.85, z) * 1.05 + ease(2.2, 6.5, z) * 0.65;
    const tint = pick([0xd9f0b8, 0xe8f5c4, 0xc3e6a8, 0xf2f0b5, 0xb6dba4]);
    grassRows.push([x, y, z, R(0.85, 1.35), h, R(0.85, 1.35), tint, R(-0.1, 0.1), rand() * PI * 2, R(-0.1, 0.1)]);

    if (i % 14 === 0 && abs(z) > 0.62) {
      const fCol = pick([0xffe066, 0xffb36b, 0xff9eb5, 0xb8c7ff, 0xfff4c2]);
      flowerRows.push([x, y + h * 0.88, z, 0.068, 0.032, 0.068, fCol, R(-0.25, 0.25), rand() * PI, R(-0.25, 0.25)]);
      flowerCenterRows.push([x, y + h * 0.91, z, 0.024, 0.024, 0.024, 0xff9838, 0, 0, 0]);
    }
  }
  buildInstanced(bank, grassGeo, grassRows, grassMat, false, true);
  const flowerMat = painterMat(0xffffff, { foliage: true, wind: 0.082, rim: 0.45, brush: 0.03 });
  buildInstanced(bank, makeCloudPuffGeometry(1.0, 1, 0.5, 1.1), flowerRows, flowerMat, false, true);
  buildInstanced(bank, new T.SphereGeometry(1, 8, 6), flowerCenterRows, flowerMat, false, false);

  // ── 8. Broad Mossy Overlook & Ridge Trail (Upgraded ledge for Dusk & Reveal) ────────────
  const ledge = group(scene);
  const ledgeGeo = new T.CylinderGeometry(3.8, 4.6, 2.8, 20, 1);
  // Elongate along X so Shot 17 walk stays on solid mossy ridge trail!
  ledgeGeo.scale(1.65, 1.0, 0.92);
  const ledgeTop = new T.Mesh(
    ledgeGeo,
    painterMat(0x526b5c, { rim: 0.22, brush: 0.08, shadowStrength: 0.48 })
  );
  ledgeTop.position.set(0.5, -1.42, 0.6);
  ledgeTop.receiveShadow = true;
  ledge.add(ledgeTop);

  const ledgeRocks = [];
  for (let i = 0; i < 42; i++) {
    const a = (i / 42) * PI * 2;
    ledgeRocks.push([
      0.5 + 6.0 * cos(a),
      R(-1.4, -0.32),
      0.6 + 3.4 * sin(a),
      R(0.55, 1.15),
      R(0.45, 0.78),
      R(0.55, 0.95),
      pick([0x5a616d, 0x6b6f78, 0x4f5a64]),
      R(-0.2, 0.2),
      a,
      R(-0.2, 0.2),
    ]);
  }
  buildInstanced(ledge, rockGeo, ledgeRocks, rockMat, false, true);
  const ledgeGrass = grassRows
    .slice(0, 650)
    .map((r) => [r[0] * 0.36 + 0.4, -0.01, r[2] * 0.62, r[3], r[4] * 0.78, r[5], 0x9ec4a8, r[7], r[8], r[9]]);
  buildInstanced(ledge, grassGeo, ledgeGrass, grassMat, false, true);

  // ── 9. Zelda / Ghibli Stylized Water & Roaring Flood Shader ──────────────────────────────
  const waterGeo = new T.PlaneGeometry(58, 44, 240, 200);
  waterGeo.rotateX(-PI / 2);

  const waterUni = {
    uTime: { value: 0 },
    uWave: { value: 0 },
    uHeight0: { value: -0.36 },
    uFront: { value: -6.0 },
    uDeep: { value: new T.Color(0x16687a) },
    uShallow: { value: new T.Color(0x56c6be) },
    uFoam: { value: new T.Color(0xfff9ea) },
    uCrestGlow: { value: new T.Color(0x8be2d8) },
    uFogColor: { value: new T.Color(0xffd2a6) },
    uFogDensity: { value: 0.022 },
    uSunDir: PALETTE.uSunDir,
  };

  const water = new T.Mesh(
    waterGeo,
    new T.ShaderMaterial({
      side: T.DoubleSide,
      uniforms: waterUni,
      vertexShader: `
      uniform float uTime, uFront, uWave, uHeight0;
      varying vec3 vPos;
      varying vec3 vNormal;
      varying float vCrest;
      varying float vRidge;

      float evalH(float x, float z, out float crestOut, out float ridgeOut) {
        float t = uTime;
        float q = z - uFront + 0.35 * sin(x * 0.72 + t * 1.45) + 0.14 * sin(x * 1.65 - t * 2.8);
        ridgeOut = 1.0 - smoothstep(-2.4, 2.8, q);
        crestOut = exp(-q * q * 0.28);
        float swell = 0.34 * sin(z * 1.35 - t * 4.2 + x * 0.55)
                    + 0.22 * cos(x * 1.85 + z * 0.95 + t * 3.1)
                    + 0.10 * sin(x * 3.1 - z * 2.4 + t * 5.2);
        float calm = 0.025 * cos(2.2 * x + z * 1.5 - t * 2.1)
                   + 0.018 * sin(z * 4.2 - t * 2.8 + x * 1.3);
        return uHeight0 + calm + uWave * (ridgeOut * 1.75 + crestOut * 1.25 + swell * (0.28 + 0.65 * ridgeOut + 0.42 * crestOut));
      }

      void main() {
        float x = position.x;
        float z = position.z - 14.5;
        float c0, r0, cx, rx, cz, rz;
        float y = evalH(x, z, c0, r0);
        // Smooth finite-difference analytical normal -> zero faceted triangles!
        float eps = 0.14;
        float yx = evalH(x + eps, z, cx, rx);
        float yz = evalH(x, z + eps, cz, rz);
        vec3 n = normalize(vec3(y - yx, eps, y - yz));

        vPos = vec3(x, y, z);
        vNormal = n;
        vCrest = c0;
        vRidge = r0;
        gl_Position = projectionMatrix * viewMatrix * vec4(vPos, 1.0);
      }`,
      fragmentShader: `
      uniform vec3 uDeep, uShallow, uFoam, uCrestGlow, uFogColor, uSunDir;
      uniform float uTime, uWave, uFogDensity;
      varying vec3 vPos;
      varying vec3 vNormal;
      varying float vCrest;
      varying float vRidge;

      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float noise(vec2 p) {
        vec2 i = floor(p), f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
          mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x),
          f.y
        );
      }
      float fbm(vec2 p) {
        float v = 0.0, a = 0.5;
        for (int i = 0; i < 4; i++) { v += a * noise(p); p *= 2.05; a *= 0.5; }
        return v;
      }

      void main() {
        vec3 N = normalize(vNormal);
        vec3 V = normalize(cameraPosition - vPos);
        float dist = length(cameraPosition - vPos);
        float t = uTime;

        // Flow-advected painterly ripples + dramatic directional flood streaks
        vec2 flowUv = vPos.xz * (uWave > 0.1 ? vec2(0.52, 0.24) : vec2(0.55, 0.65))
                    + vec2(t * 0.16, -t * (0.45 + uWave * 2.55));
        float nA = fbm(flowUv);
        float nB = fbm(flowUv * 2.35 + vec2(nA * 1.1, -t * 0.85));
        float rushStreaks = fbm(vec2(vPos.x * 1.55 + nA * 1.2, vPos.z * 0.32 - t * 3.6));

        // Perturb normal slightly for painterly liquid shimmer without losing smoothness
        N = normalize(N + vec3((nA - 0.5) * 0.26, 0.0, (nB - 0.5) * 0.26));
        float fresnel = pow(1.0 - clamp(dot(N, V), 0.0, 1.0), 3.0);
        float ndl = dot(N, normalize(uSunDir)) * 0.5 + 0.5;

        // Stylized Ghibli / Zelda cel-banded water tone with dramatic torrent current bands
        float band = smoothstep(0.28, 0.38, ndl) * 0.42 + smoothstep(0.58, 0.72, ndl) * 0.34 + fresnel * 0.32;
        float currentMod = mix((nA - 0.45) * 0.25, (rushStreaks - 0.48) * 0.85 + (nB - 0.5) * 0.4, uWave);
        vec3 col = mix(uDeep, uShallow, clamp(band + currentMod, 0.0, 1.0));

        // Dark turbulent trough shading in roaring flood for strong depth & drama
        float trough = uWave * (1.0 - smoothstep(-0.35, 0.65, vPos.y)) * (0.4 + 0.6 * (1.0 - rushStreaks));
        col = mix(col, uDeep * 0.58, clamp(trough * 0.75, 0.0, 0.7));

        // Translucent crest highlight (subtle warm muddy-amber / foam-teal backlit edge)
        float subGlow = uWave * vCrest * smoothstep(0.45, 0.78, rushStreaks);
        col = mix(col, uCrestGlow, clamp(subGlow * 0.42, 0.0, 0.45));

        // Hand-painted foam ribbons: shoreline rings in calm river; swirling lacy white foam ribbons in flood
        float shoreBand = (1.0 - uWave) * smoothstep(-3.3, -1.65, vPos.z);
        float calmFoam = smoothstep(0.60, 0.66, nB + shoreBand * 0.42) * (0.26 + 0.74 * shoreBand);

        // Swirling Ghibli foam lace: crisp ribbons riding along crest & turbulent streaks (~28% coverage, never solid grey!)
        float slope = 1.0 - clamp(N.y, 0.0, 1.0);
        float lace = fbm(vec2(vPos.x * 1.15 + nB * 1.6, vPos.z * 0.55 - t * 3.1));
        float crestBand = smoothstep(0.42, 0.92, vCrest) * smoothstep(0.46, 0.64, lace);
        float streakFoam = smoothstep(0.66, 0.75, rushStreaks * 0.75 + slope * 0.55) * (0.35 + 0.65 * vRidge);
        float floodFoam = uWave * clamp(crestBand * 0.88 + streakFoam * 0.72, 0.0, 0.90);

        col = mix(col, uFoam, clamp(calmFoam + floodFoam, 0.0, 0.90));

        // Crisp stylized sun sparkle glints
        vec3 H = normalize(V + normalize(uSunDir));
        float spec = pow(max(0.0, dot(N, H)), 38.0);
        float sparkle = smoothstep(0.32, 0.45, spec + (nB - 0.55) * 0.45) * (1.0 - uWave * 0.65);
        col += uFoam * sparkle * 0.65;

        // Exact FogExp2 match so horizon blends seamlessly into valley mist
        float fogFactor = 1.0 - exp(-uFogDensity * uFogDensity * dist * dist);
        col = mix(col, uFogColor, clamp(fogFactor, 0.0, 1.0));

        // Output linear HDR (OutputPass applies AgXToneMapping + sRGB once!)
        gl_FragColor = vec4(col, 1.0);
      }`,
    })
  );
  water.frustumCulled = false;
  scene.add(water);

  // ── 10. Flood Drifting Logs, Boulders & Soft Watercolor Mist Puffs ───────────────────────
  const debris = [];
  const logMat = painterMat(0x4f3224, { rim: 0.24, brush: 0.09 });
  const cutMat = painterMat(0xc99665, { rim: 0.2, brush: 0.06 });
  const wetRockMat = painterMat(0x3a393c, { rim: 0.14, brush: 0.08 });
  for (let i = 0; i < 28; i++) {
    const obj = group(scene);
    debris.push([obj, R(-6.2, 6.2), R(-4.2, 1.4), R(0.45, 0.92), R(0, PI * 2)]);
    if (i % 3 === 0) {
      const rock = new T.Mesh(rockGeo, wetRockMat);
      rock.scale.set(0.58, 0.45, 0.72);
      obj.add(rock);
    } else {
      const trunk = new T.Mesh(new T.CylinderGeometry(0.15, 0.23, 2.7, 9), logMat);
      trunk.rotation.z = PI / 2;
      obj.add(trunk);
      const cut = new T.Mesh(new T.CylinderGeometry(0.145, 0.145, 0.04, 9), cutMat);
      cut.rotation.z = PI / 2;
      cut.position.x = 1.35;
      obj.add(cut);
      const stub = new T.Mesh(new T.CylinderGeometry(0.04, 0.09, 0.75, 7), logMat);
      stub.position.set(0.25, 0.32, 0.12);
      stub.rotation.set(0.4, 0.2, -0.55);
      obj.add(stub);
    }
  }

  // Soft watercolor spray / mist puffs (replaces opaque gravel icosahedrons!)
  const sprayCount = 520;
  const sprayPos = new Float32Array(sprayCount * 3);
  const sprayGeo = new T.BufferGeometry();
  sprayGeo.setAttribute('position', new T.BufferAttribute(sprayPos, 3));
  const mistTex = makeMistPuffTexture();
  const spray = new T.Points(
    sprayGeo,
    new T.PointsMaterial({
      map: mistTex,
      color: 0xece6d8,
      size: 0.46,
      transparent: true,
      opacity: 0.44,
      depthWrite: false,
      sizeAttenuation: true,
    })
  );
  spray.frustumCulled = false;
  scene.add(spray);

  // Stylized slanting rain streaks
  const rainPts = [];
  for (let i = 0; i < 2400; i++) {
    const rx = R(-11, 11);
    const ry = R(-5, 13);
    const rz = R(-9, 6);
    rainPts.push(rx, ry, rz, rx - 0.085, ry - 0.34, rz + 0.015);
  }
  const rain = new T.LineSegments(
    new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(rainPts, 3)),
    new T.LineBasicMaterial({ transparent: true, color: 0xdff0ff, opacity: 0.34, depthWrite: false })
  );
  scene.add(rain);

  // Warm floating forest pollen / golden dust motes
  const motePts = [];
  for (let i = 0; i < 360; i++) motePts.push(R(-12, 12), R(0.1, 7.5), R(-8, 3.2));
  const motes = new T.Points(
    new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(motePts, 3)),
    new T.PointsMaterial({
      map: mistTex,
      color: 0xffe99d,
      size: 0.14,
      transparent: true,
      opacity: 0.85,
      depthWrite: false,
      blending: T.AdditiveBlending,
    })
  );
  scene.add(motes);

  // ── 11. World Mood Palettes (Vivid Ghibli Warm-Lit / Cool-Shadow Harmony) ────────────────
  const worlds = {
    sunset: {
      skyHi: 0x1e5aa3,
      skyMid: 0xe68460,
      skyLo: 0xffd082,
      sunCol: 0xfff0ad,
      cloudLit: 0xfff2cf,
      cloudShade: 0x6b6a9c,
      sunDir: [0.06, 0.19, -0.98],
      sunVis: 1.0,
      cloudCover: 0.42,
      fog: 0xf2bc8a,
      fogDen: 0.0105,
      shadowTint: 0x384b82,
      rim: 0xffdc88,
      sunLight: 0xffe0a6,
      sunInt: 2.38,
      hemiSky: 0xffe8c2,
      hemiGnd: 0x3b5463,
      hemiInt: 0.76,
      wDeep: 0x0d5870,
      wShallow: 0x40bdb8,
      wFoam: 0xfff7e2,
      wCrest: 0x80ded4,
      wind: 0.38,
      beams: 0.14,
      memory: 0.0,
    },
    overcast: {
      skyHi: 0x2a4060,
      skyMid: 0x738b9c,
      skyLo: 0xb4c4c4,
      sunCol: 0xffe9c8,
      cloudLit: 0xdce6e8,
      cloudShade: 0x52657a,
      sunDir: [0.22, 0.34, -0.91],
      sunVis: 0.28,
      cloudCover: 0.74,
      fog: 0x99b0b8,
      fogDen: 0.0145,
      shadowTint: 0x324869,
      rim: 0xcbe8f0,
      sunLight: 0xe6f0ee,
      sunInt: 1.92,
      hemiSky: 0xcfe4eb,
      hemiGnd: 0x3b5250,
      hemiInt: 0.84,
      wDeep: 0x154a60,
      wShallow: 0x4e999e,
      wFoam: 0xeaf5f2,
      wCrest: 0x7cc0be,
      wind: 0.95,
      beams: 0.03,
      memory: 0.0,
    },
    storm: {
      skyHi: 0x0b1429,
      skyMid: 0x283e57,
      skyLo: 0x536b7d,
      sunCol: 0x8ebde0,
      cloudLit: 0x677f94,
      cloudShade: 0x1c2a40,
      sunDir: [-0.25, 0.45, -0.85],
      sunVis: 0.04,
      cloudCover: 0.95,
      fog: 0x4c6375,
      fogDen: 0.019,
      shadowTint: 0x1c2e4d,
      rim: 0x8cd0ff,
      sunLight: 0xb2d4f5,
      sunInt: 1.68,
      hemiSky: 0x8db2d4,
      hemiGnd: 0x263542,
      hemiInt: 0.72,
      wDeep: 0x211813,
      wShallow: 0x6b4c30,
      wFoam: 0xf4ecdc,
      wCrest: 0x8c7054,
      wind: 2.3,
      beams: 0.0,
      memory: 0.0,
    },
    flood: {
      skyHi: 0x14223b,
      skyMid: 0x445c70,
      skyLo: 0x758b99,
      sunCol: 0xc9b49c,
      cloudLit: 0x8ea2b0,
      cloudShade: 0x2d3d54,
      sunDir: [-0.15, 0.32, -0.93],
      sunVis: 0.14,
      cloudCover: 0.86,
      fog: 0x6b8291,
      fogDen: 0.018,
      shadowTint: 0x233552,
      rim: 0xaad0ed,
      sunLight: 0xc8dcf0,
      sunInt: 1.75,
      hemiSky: 0xa4bed4,
      hemiGnd: 0x313e4a,
      hemiInt: 0.78,
      wDeep: 0x26201f,
      wShallow: 0x75593f,
      wFoam: 0xf2eadb,
      wCrest: 0x68857c,
      wind: 1.65,
      beams: 0.0,
      memory: 0.0,
    },
    after: {
      skyHi: 0x2a4a80,
      skyMid: 0xde8c6e,
      skyLo: 0xffc694,
      sunCol: 0xffdf9e,
      cloudLit: 0xffe4c4,
      cloudShade: 0x656994,
      sunDir: [0.16, 0.18, -0.97],
      sunVis: 0.85,
      cloudCover: 0.48,
      fog: 0xd1aa9f,
      fogDen: 0.013,
      shadowTint: 0x394875,
      rim: 0xffc488,
      sunLight: 0xffd7a8,
      sunInt: 2.1,
      hemiSky: 0xf7dfc9,
      hemiGnd: 0x465263,
      hemiInt: 0.76,
      wDeep: 0x1b3c57,
      wShallow: 0x6592a3,
      wFoam: 0xffedd6,
      wCrest: 0x89b5bf,
      wind: 0.52,
      beams: 0.10,
      memory: 0.0,
    },
    memory: {
      skyHi: 0x3f78b5,
      skyMid: 0xf0ad69,
      skyLo: 0xffe096,
      sunCol: 0xfff0b8,
      cloudLit: 0xfff5d6,
      cloudShade: 0x8787a8,
      sunDir: [0.12, 0.28, -0.95],
      sunVis: 1.0,
      cloudCover: 0.36,
      fog: 0xfad298,
      fogDen: 0.0105,
      shadowTint: 0x5d5885,
      rim: 0xffe291,
      sunLight: 0xffe3a3,
      sunInt: 2.42,
      hemiSky: 0xfff0cc,
      hemiGnd: 0x636658,
      hemiInt: 0.82,
      wDeep: 0x16636b,
      wShallow: 0x5cc4b5,
      wFoam: 0xfff9e2,
      wCrest: 0x94e3cf,
      wind: 0.32,
      beams: 0.17,
      memory: 0.28,
    },
    dusk: {
      skyHi: 0x151c45,
      skyMid: 0x6b4570,
      skyLo: 0xcc7668,
      sunCol: 0xff9a66,
      cloudLit: 0xeba388,
      cloudShade: 0x352f59,
      // Sun tucked low at horizon behind twilight ridge -> no awkward blazing circle behind the raven!
      sunDir: [0.28, 0.04, -0.96],
      sunVis: 0.28,
      cloudCover: 0.45,
      fog: 0x68557a,
      fogDen: 0.0145,
      shadowTint: 0x262652,
      rim: 0xff9e7a,
      sunLight: 0xffae88,
      sunInt: 1.72,
      hemiSky: 0xa692c9,
      hemiGnd: 0x2e2f4f,
      hemiInt: 0.72,
      wDeep: 0x132345,
      wShallow: 0x4b5e8a,
      wFoam: 0xdfd3f5,
      wCrest: 0x6c82ab,
      wind: 0.48,
      beams: 0.0,
      memory: 0.0,
    },
  };

  function animate(s, t, u, cam, focusX) {
    const { world: w, action: a } = s;
    const cfg = worlds[w] || worlds.sunset;
    const late = ['after', 'flood', 'dusk'].includes(w);
    const wet = w === 'storm' || w === 'flood';
    const surge = a === 'surge';

    PALETTE.uTime.value = t;
    PALETTE.uWind.value = cfg.wind;
    PALETTE.uShadowTint.value.setHex(cfg.shadowTint);
    PALETTE.uRimColor.value.setHex(cfg.rim);
    PALETTE.uSunDir.value.set(...cfg.sunDir).normalize();
    PALETTE.uMemoryWarm.value = cfg.memory;

    // Sky sync
    sky.position.copy(cam.position);
    skyUniforms.hi.value.setHex(cfg.skyHi);
    skyUniforms.mid.value.setHex(cfg.skyMid);
    skyUniforms.lo.value.setHex(cfg.skyLo);
    skyUniforms.sunCol.value.setHex(cfg.sunCol);
    skyUniforms.cloudLit.value.setHex(cfg.cloudLit);
    skyUniforms.cloudShade.value.setHex(cfg.cloudShade);
    skyUniforms.sunDir.value.copy(PALETTE.uSunDir.value);
    skyUniforms.sunVis.value = cfg.sunVis;
    skyUniforms.cloudCover.value = cfg.cloudCover;
    skyUniforms.t.value = t * (wet ? 2.6 : 1.0);

    // Fog & lights
    fog.color.setHex(cfg.fog);
    fog.density = cfg.fogDen + (s.camera === 'close' ? 0.006 : 0);
    hemi.color.setHex(cfg.hemiSky);
    hemi.groundColor.setHex(cfg.hemiGnd);
    hemi.intensity = cfg.hemiInt;

    // Dramatic lightning flash during storm surge
    if (wet) {
      const bolt = pulse(u, 0.145, 0.16, 0.175, 0.21) + 0.65 * pulse(u, 0.56, 0.575, 0.59, 0.625);
      hemi.intensity += 1.45 * bolt;
      skyUniforms.cloudLit.value.lerp(new T.Color(0xeef6ff), bolt * 0.8);
    }

    sun.color.setHex(cfg.sunLight);
    sun.intensity = cfg.sunInt;
    sun.position.set(focusX - 4.2, 8.2, 4.0);
    sun.target.position.set(focusX, 0.3, 0);
    sun.target.updateMatrixWorld();

    // Sunbeams & framing boughs visibility
    sunbeams.visible = cfg.beams > 0.01 && !surge && ['drink', 'nuzzle', 'watch'].includes(a);
    beamMat.uniforms.uOpacity.value = cfg.beams;
    beamMat.uniforms.uColor.value.setHex(cfg.sunCol);
    framingBoughs.visible = ['drink', 'nuzzle'].includes(a);

    // Water & flood
    const front = surge ? -15.2 + 16.8 * ease(-0.08, 1.18, u) : a === 'run' || a === 'fall' ? -4.8 + u * 1.3 : -6.6;
    const wave = wet ? (a === 'climb' ? 0.25 : 1.0) : 0.0;
    const height0 = late && !surge ? -1.15 : wet ? -0.68 : -0.34;

    waterUni.uTime.value = t;
    waterUni.uWave.value = wave;
    waterUni.uFront.value = front;
    waterUni.uHeight0.value = height0;
    waterUni.uDeep.value.setHex(cfg.wDeep);
    waterUni.uShallow.value.setHex(cfg.wShallow);
    waterUni.uFoam.value.setHex(cfg.wFoam);
    waterUni.uCrestGlow.value.setHex(cfg.wCrest);
    waterUni.uFogColor.value.copy(fog.color);
    waterUni.uFogDensity.value = fog.density;

    bank.visible = !late && !surge;
    ledge.visible = late && !surge;
    ledge.rotation.x = a === 'climb' ? 0.16 : 0;
    ledge.position.y = a === 'climb' ? 0.1 : 0;

    // Drifting logs & rocks ride the ACTUAL water surface height and slope!
    for (const [m, mx, mz, k, b] of debris) {
      m.visible = wet && a !== 'climb';
      if (!m.visible) continue;
      const dx = mx + 0.45 * sin(t * 1.4 + b);
      const dz = front + mz;
      const h0 = waveHeight(dx, dz, t, front, wave, height0);
      const hz = waveHeight(dx, dz + 0.45, t, front, wave, height0);
      const hx = waveHeight(dx + 0.45, dz, t, front, wave, height0);
      m.position.set(dx, h0 - 0.06, dz);
      m.rotation.set(Math.atan2(h0 - hz, 0.45) + 0.15 * sin(t * 2 + b), b + t * 0.42, Math.atan2(hx - h0, 0.45));
      m.scale.setScalar(k);
    }

    // Watercolor mist/spray puffs erupting along the surging crest
    spray.visible = wet && a !== 'climb';
    if (spray.visible) {
      const posAttr = sprayGeo.attributes.position;
      for (let i = 0; i < sprayCount; i++) {
        const life = (t * 1.35 + i * 0.381966) % 1.0;
        const sx = sin(86.17 * i) * 7.8;
        const sz = front + 0.9 * cos(i * 31.7) + life * 1.85;
        const baseY = waveHeight(sx, sz, t, front, wave, height0);
        const arcY = baseY + 0.15 + life * (1.0 - life) * (2.6 + 2.8 * abs(sin(i * 11.3)));
        posAttr.setXYZ(i, sx + 0.55 * life * sin(i * 7.1), arcY, sz);
      }
      posAttr.needsUpdate = true;
    }

    rain.visible = wet;
    rain.position.set(focusX - ((t * 3.1) % 1.45), -((t * 13.5) % 3.4), 0);
    rain.material.opacity = a === 'climb' ? 0.22 * (1 - u) : 0.34;

    motes.visible = !wet && w !== 'dusk';
    motes.position.set(0.45 * sin(t * 0.7), 0.25 * cos(t * 1.1), 0.2 * cos(t * 0.8));
  }

  return animate;
}
