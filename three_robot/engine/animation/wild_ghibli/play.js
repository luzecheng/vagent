// Ghibli / Storybook 3D Player with AgX Tone Mapping, UnrealBloomPass, and fixed choreography.
import * as T from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

import { landscape, group, ease, pulse, clamp } from './world.js';
import { wolf, raven, createButterfly } from './cast.js';
import { painterMat, makeCloudPuffGeometry } from './painter.js';

const { cos, sin, PI, max, min, abs } = Math;

const plan = await (await fetch('/plan.json')).json();

const renderer = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setSize(innerWidth, innerHeight);
renderer.setPixelRatio(1);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = T.PCFSoftShadowMap;
renderer.toneMapping = T.AgXToneMapping;
renderer.toneMappingExposure = 1.04;
renderer.outputColorSpace = T.SRGBColorSpace;
document.body.appendChild(renderer.domElement);

const scene = new T.Scene();
const cam = new T.PerspectiveCamera(38, innerWidth / innerHeight, 0.05, 165);

// Film post-processing pipeline: linear RenderPass -> subtle dreamy UnrealBloomPass -> AgX OutputPass
const rt = new T.WebGLRenderTarget(innerWidth, innerHeight, {
  type: T.HalfFloatType,
  samples: 4,
});
const composer = new EffectComposer(renderer, rt);
composer.addPass(new RenderPass(scene, cam));
const bloomPass = new UnrealBloomPass(new T.Vector2(innerWidth, innerHeight), 0.22, 0.65, 0.86);
composer.addPass(bloomPass);
composer.addPass(new OutputPass());

const environment = landscape(scene);
const ash = wolf(scene, false);
const mum = wolf(scene, true);
const ink = raven(scene);
const butterfly = createButterfly(scene);

// ── Fixed Fallen Tree (Canopy properly attached to trunk at y=5.4..7.8!) ────────────────
const fall = group(scene);
const log = group(fall);
const barkMat = painterMat(0x5d3d2e, { rim: 0.34, brush: 0.09 });
const pineCrownMat = painterMat(0x2e5e46, { foliage: true, wind: 0.03, rim: 0.38, brush: 0.06 });
const trunk = new T.Mesh(new T.CylinderGeometry(0.17, 0.33, 7.0, 12), barkMat);
trunk.position.y = 3.5;
trunk.castShadow = true;
trunk.receiveShadow = true;
log.add(trunk);
for (let j = 0; j < 7; j++) {
  const ang = j * 1.9 + 0.4;
  const br = new T.Mesh(new T.CylinderGeometry(0.035, 0.085, 1.35, 7), barkMat);
  br.position.set(cos(ang) * 0.42, 2.2 + j * 0.55, sin(ang) * 0.42);
  br.rotation.set(sin(ang) * 0.85, 0, -cos(ang) * 0.85);
  br.castShadow = true;
  log.add(br);
}
const crownPuff = makeCloudPuffGeometry(1.0, 2, 0.72, 3.1);
for (let j = 0; j < 4; j++) {
  const c = new T.Mesh(crownPuff, pineCrownMat);
  c.position.set(0, 5.4 + j * 0.75, 0);
  const sc = 1.25 - j * 0.24;
  c.scale.set(sc, sc * 0.75, sc);
  c.castShadow = true;
  log.add(c);
}

// ── Lush Painterly Twilight Bushes for Shot 18 Reveal (Replaces uniform green capsules!) ──
const shrub = group(scene);
const bushBranches = [];
const leafPuffA = makeCloudPuffGeometry(1.0, 2, 0.68, 5.2);
const leafPuffB = makeCloudPuffGeometry(1.0, 2, 0.74, 8.1);
const bushColors = [0x1c4a46, 0x2a624f, 0x387859, 0x224857, 0x4b8760];
const bushMats = bushColors.map((c) => painterMat(c, { foliage: true, wind: 0.035, rim: 0.48, rimPower: 2.3, brush: 0.065 }));
const stemMat = painterMat(0x3a3242, { rim: 0.25 });

for (let j = 0; j < 10; j++) {
  const side = j % 2 === 0 ? -1 : 1;
  const tier = Math.floor(j / 2); // 0..4
  const bx = side * (0.28 + tier * 0.29 + (j % 3) * 0.05);
  const bz = 0.58 + (tier % 2) * 0.18 + (j % 3) * 0.07;
  const b = group(shrub, bx, 0, bz);
  bushBranches.push({ g: b, bx, side, idx: j });

  const stem = new T.Mesh(new T.CylinderGeometry(0.02, 0.04, 1.45, 7), stemMat);
  stem.position.set(side * 0.08, 0.7, 0);
  stem.rotation.z = -side * 0.14;
  b.add(stem);

  // Overlapping organic painted foliage puffs with delicate fern/leaf tips
  const puffs = 5;
  for (let i = 0; i < puffs; i++) {
    const u = i / (puffs - 1);
    const m = new T.Mesh(i % 2 === 0 ? leafPuffA : leafPuffB, bushMats[(j + i) % bushMats.length]);
    m.position.set(
      side * (0.04 + 0.14 * sin(i * 1.8)),
      0.34 + u * 1.12,
      (i % 2 === 0 ? 0.06 : -0.06)
    );
    const s = 0.24 + 0.11 * sin(u * PI);
    m.scale.set(s * 1.25, s * 0.88, s * 0.85);
    m.rotation.set(-0.18, j * 1.1 + i, side * (0.25 + 0.15 * u));
    m.castShadow = true;
    m.receiveShadow = true;
    b.add(m);
  }
}

const $ = (id) => document.getElementById(id);
$('meta').textContent = '第' + ('一二三四五六七八九'[plan.season - 1] || plan.season) + '季　·　' + plan.arc;
$('name').textContent = plan.series;
$('ep').textContent = String(plan.episode).padStart(2, '0') + '　' + plan.title;
$('next').textContent = plan.hook;

function frame(t) {
  const s = plan.lines.find((v) => v.until > t) || plan.lines.at(-1);
  const a = s.action;
  const begin = s === plan.lines[0] ? 0 : s.start;
  const elapsed = t - begin;
  const shotDur = max(0.01, s.until - begin);
  const u = clamp(elapsed / shotDur);
  const v = ease(0, 1, u);

  const run = a === 'run' || a === 'chase' || a === 'fall';
  const walking = a === 'walk' || a === 'climb';
  const motion = run || walking;
  const movingTime = a === 'fall' ? min(elapsed, 0.78) : elapsed;
  let x = (a === 'fall' ? -4.5 : 0) + (motion ? (movingTime - (a === 'fall' ? 0 : shotDur / 2)) * (run ? (a === 'chase' ? 3.55 : 4.5) : 0.92) : 0);
  if (a === 'climb') x = 0;
  if (a === 'fall') x = min(-1.08, x);
  if (a === 'walk') x = clamp((x + 1.8) / 3.6) * 3.4 - 1.5; // stays well inside broad mossy ridge trail!

  const behind = s.camera === 'behind' || s.camera === 'vista';
  const wet = s.world === 'storm' || s.world === 'flood';
  let aim = a === 'chase' ? 1.42 : run ? 1.48 : walking ? 1.24 : behind ? 2.91 : a === 'howl' ? 0.72 : a === 'drink' ? 0.34 : 0.18;
  let Y = 0.0;
  let z = 0;

  if (a === 'drink') {
    // Positioned slightly closer to the shimmering riverbank!
    x = -0.05;
    z = -0.35;
  }
  if (a === 'fall') aim = 1.26 - 0.34 * ease(0.18, 0.46, u);
  if (a === 'climb') {
    aim = 3.09;
    z = 2.4 - 3.0 * ease(0, 0.67, u);
    Y = 0.01 + 0.16 * (0.64 - z);
  }
  if (a === 'nuzzle') {
    // Cleanly separated spacing so Ash & Mother cheeks nestle warmly with ZERO snout clipping!
    x = -0.94;
    z = 0.20;
    aim = 0.50;
  }

  ash.root.visible = !['surge', 'warn', 'reveal'].includes(a);
  ash.root.position.set(x, Y, z);
  ash.root.rotation.set(a === 'climb' ? 0.16 : 0, aim, 0);
  const ashAction = (a === 'fall' && x >= -1.08) || (a === 'climb' && u > 0.58) ? 'listen' : a;
  ash.pose(t, ashAction, s.mood, u, 0);

  if (a === 'nuzzle') {
    ash.head.rotation.x = -0.22 * ease(0.18, 0.48, u);
    ash.head.rotation.y = 0.24 * ease(0.15, 0.45, u);
    ash.head.rotation.z = -0.14 * ease(0.18, 0.48, u);
  }
  if (a === 'watch' && behind) ash.head.rotation.y = 0.6 * sin(3 * u);
  if (a === 'walk') ash.root.rotation.y = 1.46;

  // Mother Wolf
  mum.root.visible = a === 'warn' || a === 'nuzzle';
  mum.root.position.set(a === 'warn' ? 0 : 1.04, 0, a === 'warn' ? 0 : -0.04);
  mum.root.rotation.y = a === 'warn' ? -0.25 : -0.54;
  const mouthIdx = min((plan.mouth?.length || 1) - 1, max(0, Math.floor(t * 30)));
  mum.pose(t + 0.86, a, s.mood, u, a === 'warn' ? (plan.mouth?.[mouthIdx] || 0) : 0);
  if (a === 'nuzzle') {
    mum.head.rotation.x = 0.16 + 0.24 * pulse(u, 0.14, 0.42, 0.72, 0.94);
    mum.head.rotation.y = -0.22 * ease(0.14, 0.42, u);
    mum.head.rotation.z = 0.15 * pulse(u, 0.14, 0.42, 0.72, 0.94);
  }
  if (a === 'warn') mum.head.rotation.x = -0.09 - 0.11 * sin(t * 6);

  // Storybook Butterfly
  butterfly.root.visible = a === 'chase' || a === 'drink';
  if (a === 'drink') {
    butterfly.root.position.set(-0.76 + 0.24 * sin(t * 1.9), 1.32 + 0.22 * cos(t * 2.8), 0.35);
    butterfly.root.rotation.y = 0.45 + 0.3 * sin(t * 1.9);
  } else {
    butterfly.root.position.set(x + 1.45, 1.34 + 0.34 * sin(t * 4.8), 0.22 + 0.4 * sin(t * 2.4));
    butterfly.root.rotation.y = 0.8 + 0.4 * sin(t * 3.1);
  }
  for (const [wing, k] of butterfly.wings) wing.rotation.y = k * 1.18 * sin(t * 28);

  // Fallen tree
  fall.visible = a === 'fall';
  fall.position.set(0.76, 0.26, -3.05);
  fall.rotation.set(1.54 * ease(0.02, 0.45, u) + 0.05 * pulse(u, 0.45, 0.47, 0.49, 0.56), 0.38, -0.08);

  // Raven (Ink) & parting painterly bushes (Shot 18)
  ink.root.visible = shrub.visible = a === 'reveal';
  const reveal = ease(0.32, 0.62, u);
  ink.root.position.set(0.02, 0.86 + 0.05 * reveal, -0.18);
  ink.animateRaven(t, u, reveal);
  for (const { g, bx, side, idx } of bushBranches) {
    const rustle = 0.065 * cos(t * 26 + idx * 1.7) * pulse(u, 0.12, 0.22, 0.34, 0.54);
    g.rotation.z = -side * (0.04 + 0.34 * reveal) + rustle;
    g.position.x = bx + side * (0.34 * reveal);
    g.position.y = -0.26 * reveal * max(0, 1 - abs(bx) * 1.4);
  }

  // Camera Rig
  function look(eye, at, lens = 38) {
    cam.position.set(...eye);
    cam.fov = lens;
    cam.updateProjectionMatrix();
    let shake = wet ? (a === 'surge' ? 0.036 : 0.015) : 0;
    if (a === 'fall') shake += 0.095 * pulse(u, 0.41, 0.45, 0.48, 0.61);
    cam.position.y += shake * sin(t * 26);
    cam.lookAt(...at);
    cam.rotateZ(shake * 0.42 * cos(t * 31));
  }

  switch (s.camera) {
    case 'portrait':
      if (a === 'warn') look([-0.7 + 0.28 * v, 1.56, 6.2 - 0.45 * v], [0, 1.46, 0.42], 37);
      else look([-0.92 + 1.48 * v, 1.18 + 0.22 * v, 6.45 - 1.15 * v], [0, 1.42 - 0.32 * v, -0.18], 37);
      break;
    case 'close':
      look([0.62 - 1.38 * v, 1.24 + 0.26 * v, 4.55 - 0.25 * v], [0.02, 1.32, 0.48], 37);
      break;
    case 'track':
      look([x + 2.35 - 1.38 * v, 1.42 - 0.48 * v, run ? 8.1 : 7.55], [x + 0.45, 1.06, 0], run ? 41 : 43);
      break;
    case 'wide':
      look([x * 0.48 - 0.82, 2.08 + 1.35 * v, 10.2 - 0.6 * v], [x * 0.5 + 0.26, 1.16, -0.07], 42);
      break;
    case 'ridge':
      look([-0.92, 0.82, 7.6 - 1.15 * v], [0, 2.45 - 1.15 * v, 0], 45);
      break;
    case 'river':
      look([0.04 + v * 0.52, 2.55 + v * 0.85, 0.95 + v * 3.65], [0.02, 1.65, -8.2 + 5.0 * v], 46);
      break;
    case 'vista':
      look([-1.6 + 1.8 * v, 6.2 + 1.75 * v, 10.4 - 1.1 * v], [0, -1.0, -5.2], 45);
      break;
    case 'behind':
      look([1.25 - 2.1 * v, 2.15 + 5.8 * v, 8.35 + 3.0 * v], [0, 1.55 - 2.85 * v, -1.55 - 3.2 * v], 42);
      break;
    case 'profile':
      look([-1.02 - 0.24 * v, 1.05 + v * 0.72, 6.7 - 1.0 * v], [0.25, 1.24, 0.28], 39);
      break;
    case 'pair':
      look([0.06 - 0.28 * v, 1.44 + 0.2 * v, 7.65 - 0.58 * v], [0.02, 1.22, 0.14], 39);
      break;
    case 'bush':
      // Framed so Ink sits cleanly in upper-middle golden ratio, leaving dark foliage below for End Card!
      look([0.24 - 0.22 * v, 1.36 - 0.08 * reveal, 6.15 - 2.85 * reveal], [0.0, 1.04 - 0.06 * reveal, -0.15], 38);
      break;
  }

  environment(s, t, u, cam, x);

  // Subtle bloom intensity shift for warm dreamy memory & golden sunset
  bloomPass.strength = s.world === 'memory' ? 0.22 : s.world === 'sunset' ? 0.18 : wet ? 0.12 : 0.15;
  bloomPass.threshold = s.world === 'memory' ? 0.82 : 0.88;

  // UI Overlays & Smooth Memory Transition
  const hasCard = plan.showCard !== false;
  $('card').style.opacity = hasCard ? 1 - ease(2.2, 2.85, t) : 0;
  $('card').style.transform = 'translateY(' + -0.9 * min(3, t) + '%)';

  const sub = plan.subs.find((z) => z.start <= t && z.end > t);
  $('cc').textContent = sub?.text || '';
  $('cc').style.color = sub?.speaker === 'mother' ? '#ffdf8c' : '#fffdf5';

  // Soft golden vignette + gentle bloom fade in/out for memory flashback
  const memAlpha = s.world === 'memory' ? 0.48 * pulse(u, 0.0, 0.12, 0.88, 1.0) : 0;
  $('mem').style.opacity = memAlpha.toFixed(3);

  const hasEnd = plan.showEnd !== false;
  $('end').style.opacity = hasEnd ? ease(plan.duration - 3.4, plan.duration - 2.5, t) : 0;
  $('shade').style.opacity = hasEnd ? 0.78 * ease(plan.duration - 0.75, plan.duration, t) : 0;

  composer.render();
}

window.__seek = (t) => frame(plan.qa ? plan.qa[min(plan.qa.length - 1, Math.round(t * (plan.qaFps || 10)))] : t);
window.__seek(0);
window.__ready = true;
