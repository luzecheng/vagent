import * as THREE from '../node_modules/three/build/three.module.js';

/**
 * Build a midnight cinema studio PMREM environment map so the robot's obsidian
 * titanium armor reflects soft moonlight, cool studio strips, and subtle cyan bounce
 * (closing ~80% of the material gap with Blender EEVEE while staying WebGL-fast).
 */
export function createNightEnvironmentMap(renderer) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();

  const envScene = new THREE.Scene();
  envScene.background = new THREE.Color(0x060c18);

  const addPanel = (color, intensity, w, h, pos, lookAt = [0, 0, 0]) => {
    const mat = new THREE.MeshBasicMaterial({
      color: new THREE.Color(color).multiplyScalar(intensity),
      side: THREE.DoubleSide,
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
    mesh.position.set(...pos);
    mesh.lookAt(...lookAt);
    envScene.add(mesh);
  };

  // Overhead soft moonlight strip (creates sleek top-of-helmet specular wrap)
  addPanel(0xd8efff, 3.2, 6.0, 2.2, [0.5, 5.2, 1.2]);
  // Key studio softbox left-front
  addPanel(0xeef7ff, 2.4, 3.6, 4.4, [-4.8, 2.6, 3.8]);
  // Ice-blue rim strip right-back
  addPanel(0x64d0ff, 3.8, 3.2, 5.0, [4.2, 3.0, -3.5]);
  // Cyan-teal subtle horizon bounce band
  addPanel(0x2884b8, 1.5, 10.0, 1.6, [0, -1.6, 4.5]);
  // Subtle warm fill accent on lower left
  addPanel(0xffd092, 0.9, 3.0, 2.4, [-3.8, 0.8, 2.5]);

  const rt = pmrem.fromScene(envScene, 0.04);
  pmrem.dispose();
  return rt.texture;
}

/**
 * Create a smooth alpha-safe radial glow texture for Pixar-style optical halation
 * that works cleanly even on fully transparent RGBA canvases.
 */
function createGlowSpriteTexture(innerRgba, midRgba, outerRgba) {
  const c = document.createElement('canvas');
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(64, 64, 2, 64, 64, 62);
  g.addColorStop(0.0, innerRgba);
  g.addColorStop(0.28, midRgba);
  g.addColorStop(0.65, outerRgba);
  g.addColorStop(1.0, 'rgba(0, 0, 0, 0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createContourTextures({ lines = 50, twist = 0.08, accent = '#d4eeff' } = {}) {
  const w = 512;
  const h = 512;

  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#060a14';
  ctx.fillRect(0, 0, w, h);

  const bgGrad = ctx.createLinearGradient(0, 0, w, h);
  bgGrad.addColorStop(0, 'rgba(34, 58, 96, 0.28)');
  bgGrad.addColorStop(0.5, 'rgba(10, 18, 32, 0.08)');
  bgGrad.addColorStop(1, 'rgba(46, 82, 130, 0.25)');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, w, h);

  ctx.lineWidth = 1.5;
  for (let i = 0; i < lines; i++) {
    const y0 = (i / lines) * h;
    ctx.beginPath();
    for (let x = 0; x <= w; x += 16) {
      const u = x / w;
      const wave =
        Math.sin(u * Math.PI * 2 + i * 0.26) * (4.2 + twist * 8.0) +
        Math.cos(u * Math.PI * 4 - i * 0.14) * 1.8;
      const y = (y0 + wave + h) % h;
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    const alpha = 0.24 + 0.15 * Math.sin(i * 0.7);
    ctx.strokeStyle = `rgba(220, 238, 255, ${alpha.toFixed(3)})`;
    ctx.stroke();
  }

  const map = new THREE.CanvasTexture(c);
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 4;

  const em = document.createElement('canvas');
  em.width = w;
  em.height = h;
  const ectx = em.getContext('2d');
  ectx.fillStyle = '#000000';
  ectx.fillRect(0, 0, w, h);
  ectx.strokeStyle = accent;
  ectx.lineWidth = 1.25;
  for (let i = 0; i < lines; i++) {
    const y0 = (i / lines) * h;
    ectx.beginPath();
    for (let x = 0; x <= w; x += 16) {
      const u = x / w;
      const wave =
        Math.sin(u * Math.PI * 2 + i * 0.26) * (4.2 + twist * 8.0) +
        Math.cos(u * Math.PI * 4 - i * 0.14) * 1.8;
      const y = (y0 + wave + h) % h;
      if (x === 0) ectx.moveTo(x, y);
      else ectx.lineTo(x, y);
    }
    ectx.globalAlpha = 0.36;
    ectx.stroke();
  }
  const emissiveMap = new THREE.CanvasTexture(em);
  emissiveMap.wrapS = THREE.RepeatWrapping;
  emissiveMap.wrapT = THREE.RepeatWrapping;
  emissiveMap.colorSpace = THREE.SRGBColorSpace;

  return { map, emissiveMap };
}

function createVagentArmorMaterial({ lines = 48, twist = 0.10, rimColor = 0xb8e6ff, rimIntensity = 0.92 } = {}) {
  const { map, emissiveMap } = createContourTextures({ lines, twist });
  const mat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(0x132034),
    map,
    emissive: new THREE.Color(0x9bd6ff),
    emissiveMap,
    emissiveIntensity: 0.44,
    metalness: 0.74,
    roughness: 0.23,
    clearcoat: 0.85,
    clearcoatRoughness: 0.12,
    envMapIntensity: 1.55,
  });

  mat.userData.rimUniforms = {
    uRimColor: { value: new THREE.Color(rimColor) },
    uRimIntensity: { value: rimIntensity },
    uRimPower: { value: 2.45 },
  };

  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uRimColor = mat.userData.rimUniforms.uRimColor;
    shader.uniforms.uRimIntensity = mat.userData.rimUniforms.uRimIntensity;
    shader.uniforms.uRimPower = mat.userData.rimUniforms.uRimPower;

    shader.fragmentShader =
      `uniform vec3 uRimColor;\nuniform float uRimIntensity;\nuniform float uRimPower;\n` +
      shader.fragmentShader;

    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <dithering_fragment>',
      `
      vec3 viewDirFrag = normalize(vViewPosition);
      float fresnelTerm = pow(1.0 - clamp(abs(dot(normalize(vNormal), viewDirFrag)), 0.0, 1.0), uRimPower);
      gl_FragColor.rgb += uRimColor * fresnelTerm * uRimIntensity;
      #include <dithering_fragment>
      `
    );
  };
  return mat;
}

/**
 * High-DPI OLED Visor Face Renderer v2:
 * Supports 4 moods ('engaged', 'empathy', 'think', 'happy'), smooth gaze tracking,
 * blinking, catchlight sparkle, and 7-band audio-reactive glowing voice waveform.
 */
export class VisorFaceV2 {
  constructor() {
    this.w = 1024;
    this.h = 384;
    this.canvas = document.createElement('canvas');
    this.canvas.width = this.w;
    this.canvas.height = this.h;
    this.ctx = this.canvas.getContext('2d');
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.texture.anisotropy = 4;
    this.update({});
  }

  update({
    t = 0,
    mouth = 0,
    speaking = 0,
    bands = [0, 0, 0, 0, 0, 0, 0],
    blink = 0,
    gazeX = 0,
    gazeY = 0,
    mood = 'engaged',
    warmth = 0,
  }) {
    const { ctx, w, h } = this;
    ctx.clearRect(0, 0, w, h);

    const bg = ctx.createLinearGradient(0, 0, 0, h);
    bg.addColorStop(0, '#030711');
    bg.addColorStop(0.5, '#071226');
    bg.addColorStop(1, '#03060f');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    // Subtle OLED micro-scanlines
    ctx.fillStyle = 'rgba(120, 212, 255, 0.032)';
    for (let y = 0; y < h; y += 8) ctx.fillRect(0, y, w, 2);

    // Crisp metallic top & bottom visor bezels
    const edgeGlow = ctx.createLinearGradient(0, 0, 0, h);
    edgeGlow.addColorStop(0, 'rgba(195, 238, 255, 0.94)');
    edgeGlow.addColorStop(0.025, 'rgba(110, 215, 255, 0.48)');
    edgeGlow.addColorStop(0.09, 'rgba(95, 210, 255, 0.0)');
    edgeGlow.addColorStop(0.91, 'rgba(95, 210, 255, 0.0)');
    edgeGlow.addColorStop(0.975, 'rgba(110, 215, 255, 0.48)');
    edgeGlow.addColorStop(1, 'rgba(195, 238, 255, 0.94)');
    ctx.fillStyle = edgeGlow;
    ctx.fillRect(0, 0, w, h);

    const gx = gazeX * 58;
    const gy = -gazeY * 28;
    const eyeY = h * 0.42 + gy;
    const eyeSpan = 136;
    const open = Math.max(0.06, 1.0 - blink * 0.94);

    const r = Math.round(94 + warmth * 68);
    const g = Math.round(224 + warmth * 20);
    const b = Math.round(255 - warmth * 24);
    const mainColor = `rgb(${r}, ${g}, ${b})`;
    const glowColor = `rgba(${r}, ${g}, ${b}, 0.90)`;

    const drawEye = (cx, side) => {
      ctx.save();
      ctx.translate(cx, eyeY);
      ctx.shadowColor = glowColor;
      ctx.shadowBlur = 32;

      if (mood === 'happy' && blink < 0.35) {
        const arcH = 40 * open;
        ctx.lineCap = 'round';
        ctx.strokeStyle = mainColor;
        ctx.lineWidth = 23;
        ctx.beginPath();
        ctx.moveTo(-55, 14);
        ctx.quadraticCurveTo(0, -arcH - 18, 55, 14);
        ctx.stroke();

        ctx.shadowBlur = 10;
        ctx.strokeStyle = '#f2fcff';
        ctx.lineWidth = 9.5;
        ctx.beginPath();
        ctx.moveTo(-47, 10);
        ctx.quadraticCurveTo(0, -arcH - 11, 47, 10);
        ctx.stroke();
      } else {
        const rx = mood === 'think' ? 48 : 52;
        const ryBase = mood === 'empathy' ? 30 : mood === 'think' ? 28 : 40;
        const ry = ryBase * open * (1 + mouth * 0.06);

        ctx.fillStyle = mainColor;
        ctx.beginPath();
        ctx.ellipse(0, 0, rx, Math.max(4, ry), 0, 0, Math.PI * 2);
        ctx.fill();

        ctx.shadowBlur = 8;
        ctx.fillStyle = '#ecfcff';
        ctx.beginPath();
        ctx.ellipse(gx * 0.06, gy * 0.08 - ry * 0.08, rx * 0.68, Math.max(2, ry * 0.58), 0, 0, Math.PI * 2);
        ctx.fill();

        if (open > 0.35) {
          ctx.shadowBlur = 0;
          ctx.fillStyle = 'rgba(255, 255, 255, 0.96)';
          ctx.beginPath();
          ctx.arc(-15 + gx * 0.05, -ry * 0.32, 9.5, 0, Math.PI * 2);
          ctx.fill();
        }

        if (mood === 'empathy' && open > 0.25) {
          ctx.shadowBlur = 0;
          ctx.fillStyle = '#061020';
          ctx.beginPath();
          ctx.moveTo(-64, -46);
          ctx.lineTo(64, -46);
          ctx.lineTo(64, side < 0 ? -16 : -2);
          ctx.lineTo(-64, side < 0 ? -2 : -16);
          ctx.closePath();
          ctx.fill();
        } else if (mood === 'think' && side > 0 && open > 0.25) {
          // Subtle curious asymmetric raised brow on right eye
          ctx.shadowBlur = 0;
          ctx.fillStyle = '#061020';
          ctx.fillRect(-60, -48, 120, 20);
        }
      }
      ctx.restore();
    };

    drawEye(w * 0.5 - eyeSpan + gx, -1);
    drawEye(w * 0.5 + eyeSpan + gx, 1);

    // --- Audio-reactive luminous voice-wave mouth ---
    const mouthY = h * 0.74 + gy * 0.35;
    const mouthHalfW = 152 + mouth * 34;
    const sampleCount = 38;
    const ampScale = 4.0 + mouth * 36.0;

    ctx.save();
    ctx.translate(w * 0.5 + gx * 0.44, mouthY);
    ctx.shadowColor = glowColor;
    ctx.shadowBlur = 20 + mouth * 18;

    const topPts = [];
    const botPts = [];
    for (let i = 0; i <= sampleCount; i++) {
      const u = i / sampleCount;
      const x = (u - 0.5) * 2 * mouthHalfW;
      const env = Math.sin(u * Math.PI) ** 1.35;
      const distC = Math.abs(u - 0.5) * 2;
      const bIdx = Math.min(bands.length - 1, Math.floor(distC * bands.length));
      const bVal = bands[bIdx] || 0;
      const ripple =
        0.55 * bVal +
        0.30 * mouth +
        0.15 * Math.abs(Math.sin(t * 24.0 + u * Math.PI * 5.0)) * speaking;
      const smileLift = mood === 'happy' ? -Math.pow(distC, 2) * 14 : 0;
      const dy = env * (1.9 + ripple * ampScale);
      topPts.push([x, -dy + smileLift]);
      botPts.push([x, dy + smileLift]);
    }

    if (mouth > 0.05) {
      ctx.beginPath();
      ctx.moveTo(topPts[0][0], topPts[0][1]);
      for (let i = 1; i <= sampleCount; i++) ctx.lineTo(topPts[i][0], topPts[i][1]);
      for (let i = sampleCount; i >= 0; i--) ctx.lineTo(botPts[i][0], botPts[i][1]);
      ctx.closePath();
      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${(0.26 + 0.30 * mouth).toFixed(3)})`;
      ctx.fill();
    }

    ctx.lineCap = 'round';
    ctx.strokeStyle = mainColor;
    ctx.lineWidth = 6.8;
    for (const pts of [topPts, botPts]) {
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i <= sampleCount; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      ctx.stroke();
    }

    ctx.shadowBlur = 6;
    ctx.strokeStyle = '#f2fdff';
    ctx.lineWidth = 2.6;
    for (const pts of [topPts, botPts]) {
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1] * 0.55);
      for (let i = 1; i <= sampleCount; i++) ctx.lineTo(pts[i][0], pts[i][1] * 0.55);
      ctx.stroke();
    }

    ctx.restore();
    this.texture.needsUpdate = true;
  }
}

function makeSculptedLimb(topR, midR, botR, length, mat) {
  const pts = [
    new THREE.Vector2(topR * 0.72, 0),
    new THREE.Vector2(topR, -length * 0.14),
    new THREE.Vector2(midR, -length * 0.44),
    new THREE.Vector2(botR * 1.04, -length * 0.84),
    new THREE.Vector2(botR * 0.76, -length),
  ];
  return new THREE.Mesh(new THREE.LatheGeometry(pts, 32), mat);
}

/**
 * Create the cinema-upgraded 3D Vagent Storytelling Robot (v2).
 * Features PMREM metallic reflections, alpha-safe optical bloom sprites on joints & chest core,
 * refined proportions, articulated palms/fingers, and subtle ground contact shadow.
 */
export function createVagentRobotV2() {
  const root = new THREE.Group();
  root.name = 'vagent_robot_v2';

  const armorMat = createVagentArmorMaterial({ lines: 48, twist: 0.10, rimColor: 0xc2ebff, rimIntensity: 0.94 });
  const helmetMat = createVagentArmorMaterial({ lines: 58, twist: 0.04, rimColor: 0xdcf4ff, rimIntensity: 1.06 });
  const latticeMat = new THREE.MeshStandardMaterial({
    color: 0x0b1322,
    metalness: 0.82,
    roughness: 0.34,
    emissive: 0x244870,
    emissiveIntensity: 0.25,
    envMapIntensity: 1.4,
  });
  const jointMat = new THREE.MeshStandardMaterial({
    color: 0xa0ecff,
    emissive: new THREE.Color(0x52d4ff),
    emissiveIntensity: 2.6,
    roughness: 0.14,
    metalness: 0.1,
  });

  const cyanGlowTex = createGlowSpriteTexture(
    'rgba(220, 250, 255, 0.95)',
    'rgba(86, 214, 255, 0.42)',
    'rgba(48, 172, 240, 0.08)'
  );
  const coreGlowTex = createGlowSpriteTexture(
    'rgba(235, 252, 255, 1.0)',
    'rgba(82, 218, 255, 0.56)',
    'rgba(45, 185, 245, 0.12)'
  );

  const makeGlowSprite = (tex, scale, opacity = 0.65) => {
    const sm = new THREE.SpriteMaterial({
      map: tex,
      transparent: true,
      opacity,
      depthWrite: false,
    });
    const sp = new THREE.Sprite(sm);
    sp.scale.set(scale, scale, 1);
    return sp;
  };

  const makeJoint = (r) => {
    const g = new THREE.Group();
    const orb = new THREE.Mesh(new THREE.SphereGeometry(r, 24, 18), jointMat);
    const halo = makeGlowSprite(cyanGlowTex, r * 3.8, 0.52);
    g.add(orb, halo);
    return g;
  };

  // Soft ground contact shadow disc (visible in stage mode to ground feet onto world.py horizon)
  const shadowTex = createGlowSpriteTexture(
    'rgba(2, 5, 12, 0.72)',
    'rgba(2, 5, 12, 0.38)',
    'rgba(2, 5, 12, 0.08)'
  );
  const contactShadow = new THREE.Mesh(
    new THREE.PlaneGeometry(0.76, 0.34),
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity: 0.85, depthWrite: false })
  );
  contactShadow.rotation.x = -Math.PI * 0.5;
  contactShadow.position.set(0, 0.004, 0.02);
  root.add(contactShadow);

  // --- Hips / Pelvis (y = 0.85) ---
  const hips = new THREE.Group();
  hips.position.set(0, 0.85, 0);
  root.add(hips);

  const pelvisMesh = new THREE.Mesh(
    new THREE.LatheGeometry(
      [
        new THREE.Vector2(0.056, -0.09),
        new THREE.Vector2(0.116, -0.02),
        new THREE.Vector2(0.136, 0.055),
        new THREE.Vector2(0.104, 0.11),
        new THREE.Vector2(0.084, 0.13),
      ],
      36
    ),
    armorMat
  );
  pelvisMesh.scale.set(1.12, 1.0, 0.82);
  hips.add(pelvisMesh);

  // --- Spine & Chest ---
  const spine = new THREE.Group();
  spine.position.set(0, 0.12, 0);
  hips.add(spine);

  const waistMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.080, 0.090, 0.14, 28), latticeMat);
  waistMesh.position.y = 0.06;
  waistMesh.scale.set(1.05, 1, 0.82);
  spine.add(waistMesh);

  const abMesh = new THREE.Mesh(new THREE.SphereGeometry(0.104, 28, 20), armorMat);
  abMesh.position.set(0, 0.13, 0.01);
  abMesh.scale.set(1.02, 0.60, 0.84);
  spine.add(abMesh);

  const chest = new THREE.Group();
  chest.position.set(0, 0.18, 0);
  spine.add(chest);

  const torsoMesh = new THREE.Mesh(
    new THREE.LatheGeometry(
      [
        new THREE.Vector2(0.092, 0.0),
        new THREE.Vector2(0.148, 0.072),
        new THREE.Vector2(0.172, 0.172),
        new THREE.Vector2(0.150, 0.242),
        new THREE.Vector2(0.086, 0.280),
      ],
      36
    ),
    armorMat
  );
  torsoMesh.scale.set(1.16, 1.0, 0.78);
  chest.add(torsoMesh);

  // Iconic Glowing Chest Arc Core + Optical Bloom Sprite
  const chestCore = new THREE.Group();
  chestCore.position.set(0, 0.155, 0.126);
  chest.add(chestCore);

  const coreBezel = new THREE.Mesh(
    new THREE.TorusGeometry(0.043, 0.0065, 16, 36),
    new THREE.MeshStandardMaterial({
      color: 0xaadfff,
      metalness: 0.92,
      roughness: 0.16,
      emissive: 0x3ca8e2,
      emissiveIntensity: 0.65,
      envMapIntensity: 1.6,
    })
  );
  const coreOrb = new THREE.Mesh(new THREE.SphereGeometry(0.036, 28, 22), jointMat.clone());
  coreOrb.scale.set(1, 1, 0.45);
  const coreHalo = makeGlowSprite(coreGlowTex, 0.26, 0.78);
  coreHalo.position.z = 0.015;
  chestCore.add(coreBezel, coreOrb, coreHalo);

  const coreLight = new THREE.PointLight(0x52ccff, 1.15, 1.8, 2);
  coreLight.position.set(0, 0.16, 0.24);
  chest.add(coreLight);

  // --- Neck & Head ---
  const neck = new THREE.Group();
  neck.position.set(0, 0.275, 0);
  chest.add(neck);

  const neckMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.046, 0.056, 0.095, 24), latticeMat);
  neckMesh.position.y = 0.045;
  neck.add(neckMesh);

  const collarRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.068, 0.005, 12, 36),
    new THREE.MeshStandardMaterial({ color: 0x8be2ff, emissive: 0x52ccff, emissiveIntensity: 1.2, metalness: 0.7, roughness: 0.2 })
  );
  collarRing.rotation.x = Math.PI * 0.5;
  collarRing.position.y = 0.015;
  neck.add(collarRing);

  const head = new THREE.Group();
  head.position.set(0, 0.095, 0);
  neck.add(head);

  const helmetRadius = 0.230;
  const helmetMesh = new THREE.Mesh(new THREE.SphereGeometry(helmetRadius, 56, 40), helmetMat);
  helmetMesh.position.y = 0.21;
  helmetMesh.scale.set(1.07, 0.95, 1.02);
  head.add(helmetMesh);

  const visorFace = new VisorFaceV2();
  const visorGeo = new THREE.SphereGeometry(
    helmetRadius * 1.022,
    56,
    28,
    Math.PI * 0.14,
    Math.PI * 0.72,
    Math.PI * 0.34,
    Math.PI * 0.34
  );
  const visorMat = new THREE.MeshPhysicalMaterial({
    map: visorFace.texture,
    emissive: new THREE.Color(0xffffff),
    emissiveMap: visorFace.texture,
    emissiveIntensity: 1.32,
    roughness: 0.12,
    metalness: 0.08,
    clearcoat: 0.85,
    clearcoatRoughness: 0.10,
    envMapIntensity: 0.85,
  });
  const visorMesh = new THREE.Mesh(visorGeo, visorMat);
  visorMesh.position.y = 0.205;
  visorMesh.scale.set(1.07, 0.95, 1.03);
  head.add(visorMesh);

  for (const side of [-1, 1]) {
    const pod = new THREE.Mesh(new THREE.CylinderGeometry(0.042, 0.042, 0.025, 28), armorMat);
    pod.rotation.z = Math.PI * 0.5;
    pod.position.set(side * 0.244, 0.205, -0.01);
    const podRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.032, 0.0042, 10, 28),
      new THREE.MeshBasicMaterial({ color: 0x72dfff })
    );
    podRing.rotation.y = Math.PI * 0.5;
    podRing.position.set(side * 0.257, 0.205, -0.01);
    head.add(pod, podRing);
  }

  // --- Articulated 3D Arms ---
  function buildArm(side) {
    const shoulder = new THREE.Group();
    shoulder.position.set(side * 0.218, 0.215, 0.0);
    chest.add(shoulder);
    shoulder.add(makeJoint(0.046));

    const pauldron = new THREE.Mesh(
      new THREE.SphereGeometry(0.068, 24, 16, 0, Math.PI * 2, 0, Math.PI * 0.56),
      armorMat
    );
    pauldron.position.set(side * 0.015, 0.018, 0);
    pauldron.rotation.z = -side * 0.44;
    shoulder.add(pauldron);

    const upperLen = 0.265;
    shoulder.add(makeSculptedLimb(0.052, 0.049, 0.038, upperLen, armorMat));

    const elbow = new THREE.Group();
    elbow.position.set(0, -upperLen, 0);
    shoulder.add(elbow);
    elbow.add(makeJoint(0.036));

    const foreLen = 0.245;
    elbow.add(makeSculptedLimb(0.042, 0.044, 0.030, foreLen, armorMat));

    const wrist = new THREE.Group();
    wrist.position.set(0, -foreLen, 0);
    elbow.add(wrist);
    wrist.add(makeJoint(0.025));

    const hand = new THREE.Group();
    wrist.add(hand);

    const palm = new THREE.Mesh(new THREE.BoxGeometry(0.056, 0.070, 0.022), armorMat);
    palm.position.set(0, -0.042, 0);
    hand.add(palm);

    const fingers = new THREE.Group();
    fingers.position.set(0, -0.075, 0);
    hand.add(fingers);

    for (let f = 0; f < 4; f++) {
      const fx = -0.021 + f * 0.014;
      const flen = f === 1 || f === 2 ? 0.056 : 0.046;
      const finger = new THREE.Mesh(new THREE.CapsuleGeometry(0.006, flen * 0.72, 6, 10), armorMat);
      finger.position.set(fx, -flen * 0.5, 0);
      fingers.add(finger);
    }

    const thumb = new THREE.Group();
    thumb.position.set(-side * 0.030, -0.034, 0.012);
    thumb.rotation.set(0.15, side * 0.35, -side * 0.55);
    const thumbMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.0068, 0.032, 6, 10), armorMat);
    thumbMesh.position.y = -0.02;
    thumb.add(thumbMesh);
    hand.add(thumb);

    return { shoulder, elbow, wrist, hand, fingers, thumb };
  }

  const armL = buildArm(1);
  const armR = buildArm(-1);

  // --- Articulated 3D Legs ---
  function buildLeg(side) {
    const hip = new THREE.Group();
    hip.position.set(side * 0.115, -0.02, 0);
    hips.add(hip);
    hip.add(makeJoint(0.047));

    const thighLen = 0.40;
    hip.add(makeSculptedLimb(0.068, 0.074, 0.050, thighLen, armorMat));

    const knee = new THREE.Group();
    knee.position.set(0, -thighLen, 0);
    hip.add(knee);
    knee.add(makeJoint(0.043));

    const shinLen = 0.37;
    knee.add(makeSculptedLimb(0.054, 0.058, 0.038, shinLen, armorMat));

    const ankle = new THREE.Group();
    ankle.position.set(0, -shinLen, 0);
    knee.add(ankle);

    const foot = new THREE.Mesh(new THREE.CapsuleGeometry(0.045, 0.09, 10, 16), armorMat);
    foot.rotation.x = Math.PI * 0.5;
    foot.scale.set(1.0, 1.0, 0.58);
    foot.position.set(0, -0.03, 0.036);
    ankle.add(foot);

    return { hip, knee, ankle };
  }

  const legL = buildLeg(1);
  const legR = buildLeg(-1);

  return {
    root,
    rig: { hips, spine, chest, neck, head, armL, armR, legL, legR },
    visorFace,
    fx: {
      coreOrb,
      coreHalo,
      coreLight,
      contactShadow,
      armorMat,
      helmetMat,
    },
  };
}
