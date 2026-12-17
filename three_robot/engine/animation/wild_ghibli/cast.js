// Streamlined Ghibli / Storybook organic characters: Ash, Mother Wolf, Raven (Ink), Butterfly.
// Features seamless dynamic-lofted legs (no PVC pipe seams), sculpted eyelids, painted eyes,
// vertex-color fur gradients, and per-paw dynamic contact shadows.
import * as T from 'three';
import { painterMat, makeEyeTexture } from './painter.js';
import { V, clamp, ease, pulse, group } from './world.js';

const { sin, cos, PI, abs, max, min, pow, sqrt, exp } = Math;

const unitSphere = new T.SphereGeometry(1, 24, 18);

function makeMesh(parent, geo, mat, x = 0, y = 0, z = 0) {
  const m = new T.Mesh(geo, mat);
  m.position.set(x, y, z);
  m.castShadow = true;
  m.receiveShadow = true;
  parent.add(m);
  return m;
}

function makeBall(parent, mat, x, y, z, sx, sy = sx, sz = sx) {
  const m = makeMesh(parent, unitSphere, mat, x, y, z);
  m.scale.set(sx, sy, sz);
  return m;
}

/**
 * Build a smooth organic loft along Y (or arbitrary axis) with per-ring vertex color blending.
 * Each ring: { y, rx, rz, ox=0, oz=0, color, bellyColor=null }
 */
function buildLoft(rings, radialSegs = 22) {
  const verts = [];
  const colors = [];
  const indices = [];
  const cTop = new T.Color();
  const cBot = new T.Color();
  const cMix = new T.Color();

  rings.forEach((r, i) => {
    const ox = r.ox || 0;
    const oz = r.oz || 0;
    cTop.setHex(r.color);
    cBot.setHex(r.bellyColor != null ? r.bellyColor : r.color);
    for (let j = 0; j < radialSegs; j++) {
      const a = (2 * PI * j) / radialSegs;
      const ca = cos(a);
      const sa = sin(a);
      verts.push(ox + r.rx * ca, r.y, oz + r.rz * sa);
      // Smoothly blend belly color on the forward/bottom side (+Z or -Y depending on axis)
      const bellyMix = r.bellyColor != null ? clamp((sa * 0.5 + 0.5) * 1.15 - 0.1) : 0;
      cMix.copy(cTop).lerp(cBot, bellyMix);
      colors.push(cMix.r, cMix.g, cMix.b);
      if (i > 0) {
        const cur = i * radialSegs + j;
        const next = i * radialSegs + ((j + 1) % radialSegs);
        const prev = cur - radialSegs;
        const prevNext = next - radialSegs;
        indices.push(prev, cur, next, next, prevNext, prev);
      }
    }
  });

  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.Float32BufferAttribute(verts, 3));
  geo.setAttribute('color', new T.Float32BufferAttribute(colors, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/**
 * Build a smooth organic horizontal torso loft along Z with top-back-to-belly vertex color gradient!
 * Each ring: { z, rx, ry, oy=0, topHex, midHex, bellyHex }
 */
function buildTorsoLoft(rings, radialSegs = 24) {
  const verts = [];
  const colors = [];
  const indices = [];
  const cTop = new T.Color();
  const cMid = new T.Color();
  const cBelly = new T.Color();
  const cOut = new T.Color();

  rings.forEach((r, i) => {
    const oy = r.oy || 0;
    cTop.setHex(r.topHex);
    cMid.setHex(r.midHex);
    cBelly.setHex(r.bellyHex);
    for (let j = 0; j < radialSegs; j++) {
      const a = (2 * PI * j) / radialSegs;
      const ca = cos(a);
      const sa = sin(a); // +1 top, -1 belly
      verts.push(r.rx * ca, oy + r.ry * sa, r.z);
      if (sa >= 0) cOut.copy(cMid).lerp(cTop, pow(sa, 0.75));
      else cOut.copy(cMid).lerp(cBelly, pow(-sa, 0.7));
      colors.push(cOut.r, cOut.g, cOut.b);
      if (i > 0) {
        const cur = i * radialSegs + j;
        const next = i * radialSegs + ((j + 1) % radialSegs);
        const prev = cur - radialSegs;
        const prevNext = next - radialSegs;
        indices.push(prev, next, cur, next, prev, prevNext);
      }
    }
  });

  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.Float32BufferAttribute(verts, 3));
  geo.setAttribute('color', new T.Float32BufferAttribute(colors, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/**
 * Seamless dynamic-skinning organic leg mesh!
 * Single continuous 10-ring tube updated smoothly along the 2-bone IK curve each frame -> ZERO seams or pipes!
 */
function createSeamlessLeg(parent, mat, cHipHex, cMidHex, cPawHex, front = true) {
  const ringCount = 10;
  const radialSegs = 12;
  const vertCount = ringCount * radialSegs;
  const positions = new Float32Array(vertCount * 3);
  const colors = new Float32Array(vertCount * 3);
  const indices = [];

  const cHip = new T.Color(cHipHex);
  const cMid = new T.Color(cMidHex);
  const cPaw = new T.Color(cPawHex);
  const cTmp = new T.Color();

  // Radius profile from hip (0) -> thigh -> knee -> shin -> ankle -> paw (1)
  const radii = front
    ? [0.145, 0.132, 0.112, 0.098, 0.090, 0.082, 0.074, 0.072, 0.080, 0.048]
    : [0.175, 0.162, 0.135, 0.108, 0.095, 0.084, 0.075, 0.072, 0.080, 0.048];

  for (let i = 0; i < ringCount; i++) {
    const u = i / (ringCount - 1);
    // Smooth organic fur gradient from dark shoulder to warm cream socks!
    if (u < 0.58) cTmp.copy(cHip).lerp(cMid, ease(0.12, 0.58, u));
    else cTmp.copy(cMid).lerp(cPaw, ease(0.58, 0.84, u));

    for (let j = 0; j < radialSegs; j++) {
      const idx = i * radialSegs + j;
      colors[idx * 3] = cTmp.r;
      colors[idx * 3 + 1] = cTmp.g;
      colors[idx * 3 + 2] = cTmp.b;
      if (i > 0) {
        const cur = i * radialSegs + j;
        const next = i * radialSegs + ((j + 1) % radialSegs);
        const prev = cur - radialSegs;
        const prevNext = next - radialSegs;
        indices.push(prev, cur, next, next, prevNext, prev);
      }
    }
  }

  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.BufferAttribute(positions, 3));
  geo.setAttribute('color', new T.BufferAttribute(colors, 3));
  geo.setIndex(indices);

  const mesh = new T.Mesh(geo, mat);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  parent.add(mesh);

  const pts = [new T.Vector3(), new T.Vector3(), new T.Vector3(), new T.Vector3()];
  const curve = new T.CatmullRomCurve3(pts, false, 'centripetal', 0.45);
  const p = new T.Vector3();
  const tangent = new T.Vector3();
  const right = new T.Vector3(1, 0, 0);
  const fwd = new T.Vector3();

  function update(hipPos, kneePos, anklePos, pawPos) {
    pts[0].copy(hipPos);
    pts[1].copy(kneePos);
    pts[2].copy(anklePos);
    pts[3].copy(pawPos);

    const posAttr = geo.attributes.position;
    for (let i = 0; i < ringCount; i++) {
      const u = i / (ringCount - 1);
      curve.getPoint(u, p);
      curve.getTangent(u, tangent).normalize();
      // Keep cross-section aligned cleanly with body X axis
      fwd.crossVectors(right, tangent).normalize();
      const rx = radii[i];
      const rz = radii[i] * (u < 0.35 ? 1.15 : 1.0);
      for (let j = 0; j < radialSegs; j++) {
        const a = (2 * PI * j) / radialSegs;
        const ca = cos(a);
        const sa = sin(a);
        const idx = i * radialSegs + j;
        posAttr.setXYZ(
          idx,
          p.x + right.x * ca * rx + fwd.x * sa * rz,
          p.y + right.y * ca * rx + fwd.y * sa * rz,
          p.z + right.z * ca * rx + fwd.z * sa * rz
        );
      }
    }
    posAttr.needsUpdate = true;
    geo.computeVertexNormals();
  }

  return { mesh, update };
}

/**
 * Per-paw feathered contact shadow decal (inspired by cinema.js soles, fades smoothly as paw lifts).
 */
function createContactShadow(parent, radius = 0.24) {
  const mat = new T.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: { uStrength: { value: 0.45 } },
    vertexShader: `varying vec2 vP;
    void main() { vP = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `varying vec2 vP; uniform float uStrength;
    void main() {
      float d = dot(vP, vP);
      float a = uStrength * (0.58 * exp(-4.8 * d) + 0.24 * exp(-2.2 * d));
      gl_FragColor = vec4(0.08, 0.12, 0.20, a);
    }`,
  });
  const m = new T.Mesh(new T.PlaneGeometry(radius * 2, radius * 2.2), mat);
  m.rotation.x = -PI / 2;
  m.position.y = 0.012;
  m.renderOrder = 2;
  parent.add(m);
  return { mesh: m, mat };
}

export function wolf(parent, adult = false) {
  const root = group(parent);
  root.scale.setScalar(adult ? 1.24 : 1.0);

  // Harmonious Ghibli storybook fur palettes (richer contrast so characters pop crisply!)
  const darkHex = adult ? 0x54403b : 0x313c54;
  const furHex = adult ? 0x94735e : 0x546482;
  const midHex = adult ? 0xc4a084 : 0x8d9db8;
  const creamHex = 0xfff1d8;
  const earPinkHex = adult ? 0xc4827a : 0xd68c88;

  const vtxMat = painterMat(0xffffff, { vertexColors: true, rim: 0.44, rimPower: 2.5, brush: 0.055, shadowStrength: 0.44 });
  const darkMat = painterMat(darkHex, { rim: 0.42, rimPower: 2.6, brush: 0.055 });
  const furMat = painterMat(furHex, { rim: 0.44, rimPower: 2.5, brush: 0.055 });
  const midMat = painterMat(midHex, { rim: 0.42, rimPower: 2.5, brush: 0.05 });
  const creamMat = painterMat(creamHex, { rim: 0.36, rimPower: 2.4, brush: 0.045 });
  const earPinkMat = painterMat(earPinkHex, { rim: 0.28, brush: 0.04 });
  const noseMat = new T.MeshStandardMaterial({ color: 0x1a1826, roughness: 0.22, metalness: 0.05 });
  const mouthMat = painterMat(0x522434, { rim: 0.08, brush: 0.02 });
  const tongueMat = painterMat(0xeb8486, { rim: 0.22, brush: 0.02 });

  const body = group(root, 0, 0.86, 0);

  // ── Seamless Organic Lofted Torso (with smooth dorsal-to-cream gradient!) ──────────────
  const torsoLen = adult ? 1.12 : 1.0;
  const torsoGeo = buildTorsoLoft([
    { z: -0.68 * torsoLen, rx: 0.04, ry: 0.04, oy: 0.04, topHex: darkHex, midHex: furHex, bellyHex: midHex },
    { z: -0.52 * torsoLen, rx: 0.26, ry: 0.28, oy: 0.05, topHex: darkHex, midHex: furHex, bellyHex: midHex },
    { z: -0.22 * torsoLen, rx: 0.31, ry: 0.33, oy: 0.04, topHex: darkHex, midHex: furHex, bellyHex: creamHex },
    { z: 0.08 * torsoLen, rx: 0.29, ry: 0.32, oy: 0.04, topHex: darkHex, midHex: furHex, bellyHex: creamHex },
    { z: 0.36 * torsoLen, rx: 0.36, ry: 0.40, oy: 0.09, topHex: furHex, midHex: midHex, bellyHex: creamHex },
    { z: 0.56 * torsoLen, rx: 0.33, ry: 0.36, oy: 0.11, topHex: furHex, midHex: creamHex, bellyHex: creamHex },
    { z: 0.70 * torsoLen, rx: 0.18, ry: 0.21, oy: 0.12, topHex: midHex, midHex: creamHex, bellyHex: creamHex },
    { z: 0.76 * torsoLen, rx: 0.03, ry: 0.03, oy: 0.12, topHex: creamHex, midHex: creamHex, bellyHex: creamHex },
  ]);
  makeMesh(body, torsoGeo, vtxMat);

  // Soft layered chest ruff (smooth rounded cloud-like fur ruff, NOT pointy thorns!)
  const ruffGeo = buildLoft([
    { y: -0.34, rx: 0.03, rz: 0.02, oz: 0.04, color: creamHex },
    { y: -0.18, rx: 0.24, rz: 0.17, oz: 0.05, color: creamHex },
    { y: 0.02, rx: 0.32, rz: 0.21, oz: 0.02, color: creamHex },
    { y: 0.20, rx: 0.24, rz: 0.15, oz: -0.02, color: midHex },
  ]);
  const ruff = makeMesh(body, ruffGeo, vtxMat, 0, 0.05, 0.55 * torsoLen);
  ruff.rotation.x = 0.24;

  // ── Seamless Curved Neck ───────────────────────────────────────────────────────────────
  const neck = group(body, 0, 0.24, 0.42 * torsoLen);
  const neckGeo = buildLoft([
    { y: -0.18, rx: 0.29, rz: 0.28, oz: -0.02, color: furHex, bellyColor: creamHex },
    { y: 0.04, rx: 0.26, rz: 0.26, oz: 0.02, color: furHex, bellyColor: creamHex },
    { y: 0.26, rx: 0.24, rz: 0.24, oz: 0.05, color: midHex, bellyColor: creamHex },
    { y: 0.38, rx: 0.18, rz: 0.18, oz: 0.06, color: furHex, bellyColor: creamHex },
  ]);
  makeMesh(neck, neckGeo, vtxMat);

  // ── Expressive Storybook Head ──────────────────────────────────────────────────────────
  const head = group(neck, 0, 0.24, 0.12);
  const hs = adult ? 0.86 : 0.94;
  head.scale.set(hs, hs, hs * (adult ? 1.12 : 1.0)); // Adult wolf has sleeker, longer head!

  // Sculpted cranium with soft vertex color gradient (dark cap -> slate/taupe -> cream cheeks)
  const craniumGeo = buildLoft([
    { y: -0.36, rx: 0.12, rz: 0.14, oz: 0.06, color: creamHex },
    { y: -0.22, rx: 0.46, rz: 0.42, oz: 0.08, color: midHex, bellyColor: creamHex },
    { y: -0.02, rx: 0.54, rz: 0.49, oz: 0.03, color: furHex, bellyColor: midHex },
    { y: 0.20, rx: 0.51, rz: 0.46, oz: -0.02, color: darkHex, bellyColor: furHex },
    { y: 0.39, rx: 0.36, rz: 0.35, oz: -0.04, color: darkHex },
    { y: 0.50, rx: 0.06, rz: 0.06, oz: -0.04, color: darkHex },
  ], 26);
  makeMesh(head, craniumGeo, vtxMat);

  // Soft hair tuft on crown
  for (let j = -1; j <= 1; j++) {
    const tuftGeo = buildLoft([
      { y: 0, rx: 0.11, rz: 0.10, color: darkHex },
      { y: 0.11, rx: 0.08, rz: 0.08, oz: -0.03, ox: j * 0.02, color: furHex },
      { y: 0.20 - 0.03 * abs(j), rx: 0.01, rz: 0.01, oz: -0.10, ox: j * 0.05, color: midHex },
    ], 12);
    const t = makeMesh(head, tuftGeo, vtxMat, j * 0.075, 0.44, 0.02);
    t.rotation.z = -0.24 * j;
  }

  // Soft sculpted cheek fluff & brow masks (organic rounded curves, no detached balls!)
  const eyes = [];
  const ears = [];
  const brows = [];
  const eyeTex = makeEyeTexture(
    adult ? '#592e14' : '#63290e',
    adult ? '#d4862a' : '#ef931d',
    adult ? '#ffe082' : '#ffdf6b'
  );
  const eyeMat = new T.MeshBasicMaterial({ map: eyeTex });

  for (const k of [-1, 1]) {
    // Graceful large wolf ear (organic tapered shell + pink inner ear)
    const ear = group(head, k * 0.30, 0.34, -0.06);
    ears.push([ear, k]);
    const earOutGeo = buildLoft([
      { y: -0.08, rx: 0.17, rz: 0.12, color: darkHex },
      { y: 0.10, rx: 0.21, rz: 0.13, ox: k * 0.02, color: darkHex },
      { y: 0.30, rx: 0.16, rz: 0.09, ox: k * 0.05, color: darkHex },
      { y: 0.50, rx: 0.075, rz: 0.045, ox: k * 0.08, color: furHex },
      { y: 0.61, rx: 0.015, rz: 0.012, ox: k * 0.095, color: darkHex },
    ], 16);
    makeMesh(ear, earOutGeo, vtxMat);
    const earInGeo = buildLoft([
      { y: 0.02, rx: 0.08, rz: 0.03, oz: 0.09, ox: k * 0.01, color: earPinkHex },
      { y: 0.18, rx: 0.125, rz: 0.035, oz: 0.085, ox: k * 0.03, color: earPinkHex },
      { y: 0.38, rx: 0.065, rz: 0.02, oz: 0.055, ox: k * 0.06, color: earPinkHex },
      { y: 0.48, rx: 0.01, rz: 0.01, oz: 0.04, ox: k * 0.075, color: earPinkHex },
    ], 14);
    makeMesh(ear, earInGeo, earPinkMat);

    // Sweeping soft cheek fur tuft
    const cheekGeo = buildLoft([
      { y: -0.18, rx: 0.015, rz: 0.015, ox: k * 0.18, oz: -0.02, color: creamHex },
      { y: -0.08, rx: 0.13, rz: 0.14, ox: k * 0.07, oz: 0.02, color: creamHex },
      { y: 0.05, rx: 0.17, rz: 0.19, ox: 0, oz: 0.01, color: midHex },
      { y: 0.15, rx: 0.08, rz: 0.10, ox: -k * 0.04, color: furHex },
    ], 14);
    const cheek = makeMesh(head, cheekGeo, vtxMat, k * 0.39, -0.09, 0.04);
    cheek.rotation.x = -0.14;

    // Soft rounded lower cheek pillow
    makeBall(head, creamMat, k * 0.23, -0.16, 0.24, 0.24, 0.19, 0.23).rotation.z = k * 0.22;

    // Eye socket with hand-painted iris sphere + INDEPENDENT SCULPTED EYELID SHELLS!
    const socket = group(head, k * 0.225, 0.075, 0.395);
    socket.rotation.y = k * 0.34;
    const eyeScale = adult ? 0.90 : 1.02;
    socket.scale.setScalar(eyeScale);

    // Subtle dark eyelash rim
    makeBall(socket, darkMat, 0, 0.006, -0.01, 0.158, 0.182, 0.105);
    // Painted glossy eyeball (oriented so painted iris faces +Z)
    const eyeball = new T.Mesh(new T.SphereGeometry(0.148, 22, 18), eyeMat);
    eyeball.scale.set(1.0, 1.12, 0.72);
    eyeball.rotation.y = -PI / 2;
    socket.add(eyeball);

    // Sculpted upper & lower curved eyelid shells (rotate smoothly to blink / squint — NO eyeball squashing!)
    const lidGeo = new T.SphereGeometry(0.162, 18, 12, 0, PI * 2, 0, PI * 0.52);
    const lidTop = new T.Mesh(lidGeo, furMat);
    lidTop.scale.set(1.02, 1.15, 0.80);
    lidTop.rotation.x = -0.78; // open resting angle
    socket.add(lidTop);

    const lidBot = new T.Mesh(lidGeo, creamMat);
    lidBot.scale.set(1.02, 1.12, 0.78);
    lidBot.rotation.x = PI + 0.92; // open resting angle
    socket.add(lidBot);

    eyes.push({ socket, eyeball, lidTop, lidBot, k });

    // Expressive eyebrow ridge
    const brow = group(socket, 0, 0.20, 0.015);
    brows.push([brow, k]);
    makeBall(brow, darkMat, 0, 0, 0, 0.135, 0.028, 0.036);
    makeBall(brow, midMat, -k * 0.02, 0.025, -0.03, 0.088, 0.032, 0.045);
  }

  // ── Sleek Tapered Snout & Articulated Jaw ──────────────────────────────────────────────
  const snoutLen = adult ? 1.18 : 1.0;
  const muzzleGeo = buildTorsoLoft([
    { z: 0.34, rx: 0.24, ry: 0.18, oy: -0.09, topHex: midHex, midHex: creamHex, bellyHex: creamHex },
    { z: 0.54 * snoutLen, rx: 0.19, ry: 0.14, oy: -0.10, topHex: creamHex, midHex: creamHex, bellyHex: creamHex },
    { z: 0.70 * snoutLen, rx: 0.13, ry: 0.10, oy: -0.09, topHex: creamHex, midHex: creamHex, bellyHex: creamHex },
    { z: 0.76 * snoutLen, rx: 0.05, ry: 0.04, oy: -0.08, topHex: creamHex, midHex: creamHex, bellyHex: creamHex },
  ], 18);
  makeMesh(head, muzzleGeo, vtxMat);

  // Cute whisker dimples & wet glossy nose
  for (const k of [-1, 1]) {
    for (let j = 0; j < 2; j++) {
      makeBall(head, darkMat, k * (0.095 + 0.04 * j), -0.14 + 0.015 * j, 0.66 * snoutLen - 0.02 * j, 0.008);
    }
  }
  const nose = makeBall(head, noseMat, 0, -0.065, 0.73 * snoutLen, 0.125, 0.088, 0.085);
  nose.castShadow = false;
  // Soft specular highlight on wet nose
  makeBall(head, new T.MeshBasicMaterial({ color: 0xfff8e8 }), -0.028, -0.028, 0.79 * snoutLen, 0.032, 0.014, 0.012);

  // Lower jaw & tongue
  const jaw = group(head, 0, -0.175, 0.38);
  makeBall(jaw, creamMat, 0, -0.065, 0.16 * snoutLen, 0.155, 0.082, 0.19 * snoutLen);
  makeBall(jaw, mouthMat, 0, -0.028, 0.155 * snoutLen, 0.14, 0.068, 0.18 * snoutLen);
  const tongue = makeBall(jaw, tongueMat, 0, -0.012, 0.22 * snoutLen, 0.098, 0.05, 0.115);

  // ── Lush Sweeping Fluffy Tail (Single smooth loft with gradient!) ──────────────────────
  const tail = group(body, 0, 0.09, -0.58 * torsoLen);
  const tailGeo = buildLoft([
    { y: 0.0, rx: 0.10, rz: 0.10, color: furHex },
    { y: -0.22, rx: 0.15, rz: 0.15, oz: -0.05, color: furHex },
    { y: -0.52, rx: 0.20, rz: 0.21, oz: -0.08, color: midHex },
    { y: -0.82, rx: 0.16, rz: 0.16, oz: -0.01, color: creamHex },
    { y: -1.04, rx: 0.08, rz: 0.08, oz: 0.11, color: creamHex },
    { y: -1.16, rx: 0.012, rz: 0.012, oz: 0.18, color: creamHex },
  ], 18);
  makeMesh(tail, tailGeo, vtxMat);

  // ── 4 Seamless Dynamic-Skinning Organic Legs + Per-Paw Contact Shadows ─────────────────
  const legs = [];
  for (const f of [-1, 1]) {
    for (const k of [-1, 1]) {
      const tube = createSeamlessLeg(root, vtxMat, furHex, midHex, creamHex, f > 0);
      const foot = group(root);
      // Sculpted organic paw & soft toes
      makeBall(foot, creamMat, 0, 0.028, 0.032, 0.102, 0.072, 0.138);
      for (let j = -1; j <= 1; j++) {
        makeBall(foot, creamMat, j * 0.048, 0.014, 0.105, 0.042, 0.048, 0.062);
      }
      const contactShadow = createContactShadow(root, 0.23);
      legs.push({ f, k, tube, foot, contactShadow });
    }
  }

  // Soft body ambient shadow on ground (subtle, scales down when leaping!)
  const bodyShadow = createContactShadow(root, 0.56);

  function pose(t, action, mood, u, mouth = 0) {
    const joy = mood === 'joy';
    const sad = mood === 'sad';
    const fear = mood === 'fear';
    const warm = mood === 'warm';
    const run = ['run', 'chase', 'fall'].includes(action);
    const walking = action === 'walk' || action === 'climb';
    const move = run || walking;
    const speed = run ? (action === 'chase' ? 1.85 : 2.3) : 1.15;
    const cyc = t * speed;
    const phase = 2 * PI * cyc;
    const leap = action === 'chase' ? 0.34 * pulse(u, 0.48, 0.60, 0.65, 0.78) : 0;
    const bounce = run ? 0.095 * sin(phase - 0.8) + leap : walking ? 0.028 * sin(2 * phase) : 0.016 * sin(t * 2.6);

    body.position.y = 0.85 + bounce;
    body.rotation.x = run ? 0.13 * sin(phase - 0.45) : 0;
    body.rotation.z = walking ? 0.048 * sin(phase) : 0;

    const howl = action === 'howl' ? pulse(u, 0.08, 0.2, 0.36, 0.44) + pulse(u, 0.5, 0.62, 0.78, 0.9) : 0;
    const wipe = action === 'wipe' ? pulse(u, 0.10, 0.26, 0.46, 0.60) : 0;
    // Gentle attentive dip in Shot 1 (drink) toward sparkling water/butterfly
    const dip = action === 'drink' ? 0.26 * pulse(u, 0.26, 0.44, 0.58, 0.76) : 0;

    neck.position.y = 0.24 - 0.16 * dip - 0.06 * wipe - 0.04 * (sad ? 1 : 0);
    head.rotation.x = (sad ? 0.18 : fear ? -0.07 : 0.02) + 0.032 * cos(t * 2.1) + dip - 0.68 * howl + 0.14 * wipe;
    head.rotation.y =
      0.07 * sin(t * 1.9) +
      (action === 'listen'
        ? -0.58 * ease(0.1, 0.4, u)
        : action === 'chase'
          ? -0.18
          : action === 'wipe'
            ? 0.24 * wipe + 0.52 * ease(0.55, 0.95, u)
            : 0);
    head.rotation.z = (action === 'listen' ? -0.16 : joy ? 0.08 : 0.025) * cos(t * 1.5) - 0.18 * wipe;

    tail.rotation.x = (joy ? 1.92 : warm ? 1.55 : sad ? 0.55 : 1.15) + 0.14 * sin(t * 4.8);
    tail.rotation.z = (joy ? 0.58 : warm ? 0.35 : 0.22) * sin(t * (joy ? 8.5 : 3.8));

    // Smooth natural blinking & expressive sculpted eyelids!
    const blinkAmt = pow(max(0, cos(2.05 * t + 0.21)), 220);
    const closeAmt = clamp(max(blinkAmt, howl * 0.85, wipe * 0.82, warm && adult ? 0.78 * pulse(u, 0.18, 0.38, 0.72, 0.92) : 0));

    for (const e of eyes) {
      // Wide bright curious eyes when open; smooth sculpted eyelid rotation when blinking/closing!
      const sadDroop = sad ? 0.32 : warm ? 0.16 : 0;
      e.lidTop.rotation.x = -1.10 + sadDroop + closeAmt * (1.26 - sadDroop);
      e.lidBot.rotation.x = PI + 1.12 - closeAmt * 1.04 - (joy || warm ? 0.14 : 0);
      // Subtle lively eye gaze saccades
      e.eyeball.rotation.y = -PI / 2 + 0.06 * sin(1.7 * t);
      e.eyeball.rotation.x = sad ? 0.08 : 0.03 * cos(1.3 * t);
    }

    for (const [b, k] of brows) {
      b.position.y = (fear ? 0.235 : 0.20) + 0.01 * cos(t * 2.8 + k);
      b.rotation.z = k * (sad ? -0.34 : fear ? -0.26 : mood === 'brave' ? 0.26 : joy ? -0.08 : 0.06);
    }

    for (const [m, k] of ears) {
      m.rotation.z = -k * ((sad ? 0.58 : fear ? 0.42 : 0.12) + 0.042 * sin(3.8 * t + k) + 0.06 * sin(phase) * Number(run));
      m.rotation.x = (run ? -0.42 : sad ? -0.24 : 0) + 0.07 * sin(t * 3.8 + k) + 0.18 * pow(max(0, sin(t * 2.8 + k)), 8);
    }

    tongue.visible = joy || run || mouth > 0.2;
    jaw.position.y = -0.175 + (joy || run || howl || mouth ? 0 : 0.035);
    jaw.rotation.x = 0.02 + (joy ? 0.12 : 0) + 0.15 * Number(run) + 0.05 * sin(t * 8) * Number(run) + 0.44 * howl + 0.58 * mouth;

    // Body ambient ground shadow softens as Ash jumps!
    bodyShadow.mat.uniforms.uStrength.value = 0.34 * exp(-leap * 3.2);
    bodyShadow.mesh.scale.setScalar(1.0 + leap * 0.65);

    // Solve 2-bone IK & update seamless lofted legs + per-paw contact shadows!
    for (const { f, k, tube, foot, contactShadow } of legs) {
      const x = k * 0.21;
      const z = f * 0.41 * torsoLen;
      const hipPos = V(x, body.position.y - 0.06, z);
      const step = (cyc + (run ? (f === 1 ? 0 : 0.45) + 0.07 * k : (k > 0 ? 0.5 : 0) + (f > 0 ? 0.75 : 0)) + 1) % 1;
      const duty = run ? 0.36 : 0.61;
      const swing = max(0, (step - duty) / (1 - duty));
      const reach = run ? 0.36 : 0.24;
      const stride = step < duty ? 1 - (2 * step) / duty : -cos(swing * PI);
      const lift = move ? (run ? 0.28 : 0.13) * sin(PI * swing) : 0;

      const paw = V(x, 0.055 + lift + leap, z + (move ? reach * stride : 0.04 * k * f));
      // FIXED wipe pose: sweeps gently along outer side of nose without penetrating snout!
      if (f === 1 && k === -1 && wipe > 0.001) {
        paw.lerp(V(-0.22, 0.86, 0.96), wipe);
      }

      foot.position.copy(paw);
      foot.rotation.x = 0.44 * sin(swing * 2 * PI) * Number(move) - 0.65 * wipe * Number(f === 1 && k === -1);

      const ankle = paw.clone().add(V(0, 0.165, -0.025 - (f < 0 ? 0.15 : 0) - lift * 0.16));
      const delta = ankle.clone().sub(hipPos);
      const bend = sqrt(max(0.004, 0.325 ** 2 - delta.lengthSq() * 0.25));
      const knee = hipPos
        .clone()
        .lerp(ankle, 0.5)
        .addScaledVector(V(0, -delta.z, delta.y).normalize(), bend * f);
      // Keep elbow slightly outward during wipe so leg doesn't cut through chest
      if (f === 1 && k === -1 && wipe > 0.001) knee.x -= 0.16 * wipe;

      tube.update(hipPos, knee, ankle, paw);

      // Update per-paw contact shadow directly under paw, fading smoothly with height!
      const hAbove = max(0, paw.y - 0.055);
      contactShadow.mesh.position.set(paw.x, 0.015, paw.z + 0.03);
      contactShadow.mat.uniforms.uStrength.value = 0.46 * exp(-hAbove * 5.2);
      contactShadow.mesh.scale.setScalar(1.0 + hAbove * 0.85);
    }
  }

  return { root, body, neck, head, pose };
}

/**
 * Redesigned Sleek Corvid Raven (墨羽 / Ink) — unmistakably a clever, mysterious Ghibli raven!
 */
export function raven(parent) {
  const root = group(parent);

  const inkMat = painterMat(0xffffff, { vertexColors: true, rim: 0.56, rimPower: 2.3, brush: 0.05, shadowStrength: 0.42 });
  const wingMat = painterMat(0x212747, { rim: 0.62, rimPower: 2.2, brush: 0.06 });
  const featherTipMat = painterMat(0x2d3f6b, { rim: 0.65, rimPower: 2.0, brush: 0.05 });
  const beakMat = painterMat(0x272a36, { rim: 0.42, rimPower: 2.4, brush: 0.04 });
  const eyeMat = new T.MeshStandardMaterial({ color: 0x0b0c18, roughness: 0.12, metalness: 0.1 });
  const glintMat = new T.MeshBasicMaterial({ color: 0xfff8ec });
  const branchMat = painterMat(0x47352c, { rim: 0.28, brush: 0.09 });

  // Mossy perch branch under Ink's claws
  const perch = makeMesh(root, new T.CylinderGeometry(0.065, 0.082, 2.2, 10), branchMat, 0, -0.02, 0.02);
  perch.rotation.z = PI / 2 - 0.07;

  const bodyGrp = group(root, 0, 0.36, 0);

  // Sleek pitched corvid body loft (midnight indigo with subtle teal-violet iridescence)
  const torsoGeo = buildLoft([
    { y: -0.34, rx: 0.16, rz: 0.22, oz: -0.14, color: 0x16192e, bellyColor: 0x242c4d },
    { y: -0.14, rx: 0.29, rz: 0.34, oz: -0.04, color: 0x1a1e38, bellyColor: 0x2b365c },
    { y: 0.08, rx: 0.30, rz: 0.32, oz: 0.03, color: 0x1d2340, bellyColor: 0x2d3a63 },
    { y: 0.28, rx: 0.23, rz: 0.23, oz: 0.06, color: 0x191d36, bellyColor: 0x263154 },
    { y: 0.42, rx: 0.14, rz: 0.15, oz: 0.07, color: 0x171a30 },
  ], 20);
  const torso = makeMesh(bodyGrp, torsoGeo, inkMat);
  torso.rotation.x = 0.22;

  // Fanned tail feathers extending cleanly behind perch
  for (let j = -2; j <= 2; j++) {
    const tf = makeMesh(bodyGrp, new T.BoxGeometry(0.09, 0.52, 0.022), j % 2 ? wingMat : featherTipMat, j * 0.055, -0.44, -0.26);
    tf.rotation.set(0.62, 0, j * 0.12);
  }

  // Layered folded wings with sculpted primary feathers
  const wings = [];
  for (const k of [-1, 1]) {
    const wg = group(bodyGrp, k * 0.25, 0.14, -0.02);
    wg.rotation.set(0.24, -k * 0.12, k * 0.16);
    wings.push([wg, k]);
    makeBall(wg, wingMat, 0, -0.12, 0, 0.13, 0.34, 0.25);
    for (let f = 0; f < 4; f++) {
      const feather = makeMesh(
        wg,
        new T.ConeGeometry(0.062 - f * 0.008, 0.44 - f * 0.03, 7),
        f % 2 ? featherTipMat : wingMat,
        k * (0.04 + f * 0.012),
        -0.28 - f * 0.07,
        -0.06 - f * 0.045
      );
      feather.rotation.set(PI + 0.32, 0, k * (0.14 + f * 0.04));
    }
  }

  // Aristocratic sculpted raven head (narrower than owl, sleek crown feathers, distinct brow ridge!)
  const head = group(bodyGrp, 0, 0.44, 0.09);
  const headGeo = buildLoft([
    { y: -0.12, rx: 0.19, rz: 0.20, color: 0x181c34 },
    { y: 0.04, rx: 0.26, rz: 0.28, oz: 0.03, color: 0x1e2442, bellyColor: 0x263156 },
    { y: 0.20, rx: 0.23, rz: 0.26, oz: -0.01, color: 0x1a1f3a },
    { y: 0.30, rx: 0.12, rz: 0.15, oz: -0.05, color: 0x15182e },
  ], 20);
  makeMesh(head, headGeo, inkMat);

  // Subtle ruffled crown crest feathers (gives unmistakable clever crow/raven silhouette!)
  for (let j = -1; j <= 1; j++) {
    const crest = makeMesh(head, new T.ConeGeometry(0.048, 0.18, 6), featherTipMat, j * 0.055, 0.28, -0.09);
    crest.rotation.set(-0.75, 0, -j * 0.22);
  }

  // Long, strong, curved raven beak (sleek closed corvid mandible)
  const upperBeakGeo = buildLoft([
    { y: 0.0, rx: 0.068, rz: 0.072, color: 0x1d202e },
    { y: 0.18, rx: 0.048, rz: 0.056, oz: -0.022, color: 0x272c3d },
    { y: 0.38, rx: 0.024, rz: 0.030, oz: -0.072, color: 0x1d212e },
    { y: 0.52, rx: 0.006, rz: 0.008, oz: -0.132, color: 0x12141e },
  ], 12);
  const upperBeak = makeMesh(head, upperBeakGeo, beakMat, 0, 0.028, 0.22);
  upperBeak.rotation.x = PI / 2 + 0.18;

  const lowerBeak = makeMesh(head, new T.ConeGeometry(0.044, 0.34, 10), beakMat, 0, -0.022, 0.34);
  lowerBeak.rotation.x = PI / 2 + 0.20;

  // Intelligent luminous raven eyes set at slight side-forward angle with sleek sculpted feathered brow
  const eyelids = [];
  for (const k of [-1, 1]) {
    const eyeGrp = group(head, k * 0.155, 0.095, 0.19);
    eyeGrp.rotation.y = k * 0.38;
    // Soft luminous ring around dark eye so it pops against dark plumage
    makeBall(eyeGrp, painterMat(0x4a5a94, { rim: 0.55 }), 0, 0, -0.01, 0.084, 0.080, 0.052);
    makeBall(eyeGrp, eyeMat, 0, 0, 0.014, 0.070, 0.070, 0.060);
    // Bright crisp catchlights
    makeBall(eyeGrp, glintMat, -0.020, 0.024, 0.070, 0.017);
    makeBall(eyeGrp, glintMat, 0.018, -0.016, 0.072, 0.008);
    // Sleek sculpted brow ridge (blended smoothly into head, no square blocks!)
    const brow = makeBall(eyeGrp, featherTipMat, -k * 0.01, 0.068, 0.01, 0.078, 0.022, 0.045);
    brow.rotation.z = -k * 0.22;
    // Blinking eyelid
    const lid = makeMesh(eyeGrp, new T.SphereGeometry(0.078, 14, 10, 0, PI * 2, 0, PI * 0.55), wingMat);
    lid.rotation.x = -1.05;
    eyelids.push(lid);
  }

  // Slender corvid claws gripping the mossy perch
  for (const k of [-1, 1]) {
    makeMesh(root, new T.CylinderGeometry(0.02, 0.022, 0.16, 7), beakMat, k * 0.12, 0.06, 0.04);
    for (let t = -1; t <= 1; t++) {
      const toe = makeMesh(root, new T.CylinderGeometry(0.012, 0.008, 0.11, 6), beakMat, k * 0.12 + t * 0.028, 0.02, 0.09);
      toe.rotation.x = 1.2;
    }
  }

  function animateRaven(t, u, reveal) {
    // Curious 3/4 bird head turn so the curved raven beak silhouette reads immediately!
    const cock = 0.22 * ease(0.55, 0.72, u) - 0.14 * ease(0.78, 0.92, u);
    head.rotation.z = cock + 0.035 * sin(t * 2.2);
    head.rotation.y = 0.34 * reveal + 0.14 * sin(u * 4.2);
    head.rotation.x = -0.04 + 0.035 * sin(t * 3.1);
    bodyGrp.position.y = 0.36 + 0.014 * sin(t * 3.6);
    const blink = pow(max(0, cos(1.85 * t + 0.9)), 240);
    for (const lid of eyelids) lid.rotation.x = -1.06 + blink * 1.18;
    for (const [wg, k] of wings) wg.rotation.z = k * (0.16 + 0.04 * pulse(u, 0.35, 0.45, 0.52, 0.65));
  }

  return { root, animateRaven };
}

/**
 * Storybook Monarch Butterfly with sculpted flat-curved wings (not overlapping spheres!).
 */
export function createButterfly(parent) {
  const root = group(parent);
  const bodyMat = painterMat(0x281c2e, { rim: 0.3 });
  makeBall(root, bodyMat, 0, 0, 0, 0.018, 0.095, 0.018);

  const shape = new T.Shape();
  shape.moveTo(0, 0.01);
  shape.bezierCurveTo(0.06, 0.14, 0.20, 0.18, 0.22, 0.08);
  shape.bezierCurveTo(0.23, 0.01, 0.15, -0.02, 0.12, -0.03);
  shape.bezierCurveTo(0.17, -0.07, 0.16, -0.15, 0.08, -0.14);
  shape.bezierCurveTo(0.03, -0.13, 0.01, -0.05, 0, -0.02);

  const wingGeo = new T.ShapeGeometry(shape, 12);
  const borderMat = painterMat(0x3a1e2e, { side: T.DoubleSide, rim: 0.35 });
  const amberMat = painterMat(0xffa724, { side: T.DoubleSide, rim: 0.5, emissive: 0xff8c00, emissiveIntensity: 0.22 });
  const goldSpotMat = new T.MeshBasicMaterial({ color: 0xfff2a8, side: T.DoubleSide });

  const wings = [];
  for (const k of [-1, 1]) {
    const wg = group(root);
    wings.push([wg, k]);
    const outer = new T.Mesh(wingGeo, borderMat);
    outer.scale.set(k, 1, 1);
    wg.add(outer);

    const inner = new T.Mesh(wingGeo, amberMat);
    inner.scale.set(k * 0.80, 0.80, 1);
    inner.position.set(k * 0.018, 0.005, 0.004);
    wg.add(inner);

    const spot = new T.Mesh(new T.CircleGeometry(0.022, 10), goldSpotMat);
    spot.position.set(k * 0.145, 0.08, 0.008);
    wg.add(spot);
  }

  return { root, wings };
}
