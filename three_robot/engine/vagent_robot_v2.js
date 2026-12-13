import * as THREE from '../node_modules/three/build/three.module.js';

/**
 * Midnight Cinema Studio PMREM environment map tailored for pearlescent ceramic-white
 * and midnight-titanium materials: casts crisp moonlight top wrap, cool blue rim,
 * and subtle warm key bounce so the IP protagonist pops vividly off the night stage.
 */
export function createNightEnvironmentMap(renderer) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();

  const envScene = new THREE.Scene();
  envScene.background = new THREE.Color(0x0c1428);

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

  // Overhead soft moonlight wrap
  addPanel(0xe6f2ff, 2.6, 6.5, 2.6, [0.4, 5.4, 1.4]);
  // Front-left warm-neutral cinema key softbox
  addPanel(0xfff5e8, 2.2, 4.2, 4.8, [-4.6, 2.8, 4.2]);
  // Right-back cool moonlight rim strip
  addPanel(0x7cd6ff, 3.0, 3.6, 5.2, [4.5, 3.2, -3.4]);
  // Gentle horizon bounce so lower ceramic curves stay sculptural
  addPanel(0x3a6494, 1.2, 10.0, 1.8, [0, -1.8, 4.5]);
  // Warm streetlamp bounce accent
  addPanel(0xffd28c, 1.4, 3.2, 2.8, [3.6, 1.2, 2.4]);

  const rt = pmrem.fromScene(envScene, 0.04);
  pmrem.dispose();
  return rt.texture;
}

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

/**
 * Satin pearlescent ceramic-white industrial design material with subtle cool Fresnel rim
 * so silhouettes read effortlessly against midnight skies while catching warm streetlamp light.
 */
function createCeramicShellMaterial({
  baseHex = 0xeef3fa,
  roughness = 0.24,
  metalness = 0.08,
  clearcoat = 0.82,
  rimColor = 0xb8e4ff,
  rimIntensity = 0.24,
} = {}) {
  const mat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(baseHex),
    roughness,
    metalness,
    clearcoat,
    clearcoatRoughness: 0.14,
    envMapIntensity: 1.22,
  });

  mat.userData.rimUniforms = {
    uRimColor: { value: new THREE.Color(rimColor) },
    uRimIntensity: { value: rimIntensity },
    uRimPower: { value: 2.8 },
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
 * Pixar-grade High-DPI Curved OLED Visor Face Renderer (v3):
 * - Big expressive glossy eyes with double specular catchlights
 * - Dynamic arched eyebrows (curious asymmetric raise, warm lift, empathetic tilt)
 * - Soft glowing rosy-amber cheek blushes on warm/happy beats
 * - Crisp 7-band audio-reactive glowing voice-wave / friendly smile mouth
 */
export class VisorFaceV2 {
  constructor() {
    this.w = 1024;
    this.h = 448;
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
    browTilt = 0,
    browRaiseL = 0,
    browRaiseR = 0,
    squint = 0, smile = 0,
  }) {
    const { ctx, w, h } = this;
    ctx.clearRect(0, 0, w, h);

    // Deep sapphire-obsidian glossy OLED backing
    const bg = ctx.createRadialGradient(w * 0.5, h * 0.42, 40, w * 0.5, h * 0.5, w * 0.62);
    bg.addColorStop(0, '#0a1730');
    bg.addColorStop(0.65, '#050c1d');
    bg.addColorStop(1, '#02050d');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    // Very fine OLED micro-texture
    ctx.fillStyle = 'rgba(130, 215, 255, 0.022)';
    for (let y = 0; y < h; y += 8) ctx.fillRect(0, y, w, 2);

    const gx = gazeX * 64;
    const gy = -gazeY * 34;
    const eyeY = h * 0.44 + gy;
    const eyeSpan = 148;
    const open = Math.max(0.06, 1.0 - blink * 0.94 - squint);

    // Vivid sky-cyan shifting gently toward warm cream-aqua on warm/sincere moments
    const r = Math.round(92 + warmth * 82);
    const g = Math.round(230 + warmth * 16);
    const b = Math.round(255 - warmth * 26);
    const mainColor = `rgb(${r}, ${g}, ${b})`;
    const glowColor = `rgba(${r}, ${g}, ${b}, 0.92)`;

    // Soft warm-peach cheek blush glows on warm/happy beats
    const blushA = Math.max(warmth * 0.34, mood === 'happy' ? 0.28 : 0.08);
    if (blushA > 0.03) {
      for (const side of [-1, 1]) {
        const bx = w * 0.5 + side * (eyeSpan + 72) + gx * 0.55;
        const by = eyeY + 86;
        const bgGrad = ctx.createRadialGradient(bx, by, 4, bx, by, 68);
        bgGrad.addColorStop(0, `rgba(255, 168, 138, ${blushA.toFixed(3)})`);
        bgGrad.addColorStop(0.55, `rgba(255, 145, 128, ${(blushA * 0.38).toFixed(3)})`);
        bgGrad.addColorStop(1, 'rgba(255, 130, 120, 0)');
        ctx.fillStyle = bgGrad;
        ctx.beginPath();
        ctx.ellipse(bx, by, 68, 36, 0, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    const drawBrow = (cx, side) => {
      const raise = side < 0 ? browRaiseL : browRaiseR;
      const defaultRaise = mood === 'happy' ? 14 : mood === 'think' ? (side > 0 ? 18 : -6) : mood === 'empathy' ? 8 : 4;
      const tilt =
        browTilt !== 0
          ? browTilt * side
          : mood === 'empathy'
            ? -0.24 * side
            : mood === 'think'
              ? (side > 0 ? -0.14 : 0.16)
              : -0.05 * side;
      ctx.save();
      ctx.translate(cx, eyeY - 76 - defaultRaise - raise * 26);
      ctx.rotate(tilt);
      ctx.lineCap = 'round';
      ctx.shadowColor = glowColor;
      ctx.shadowBlur = 14;
      ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, 0.85)`;
      ctx.lineWidth = 11;
      ctx.beginPath();
      ctx.moveTo(-42, 4);
      ctx.quadraticCurveTo(0, -10, 42, 4);
      ctx.stroke();
      ctx.restore();
    };

    const drawEye = (cx, side) => {
      ctx.save();
      ctx.translate(cx, eyeY);
      ctx.shadowColor = glowColor;
      ctx.shadowBlur = this.cinematic ? 15 : 34;

      if (mood === 'happy' && blink < 0.35) {
        // Joyful Pixar crescent smile-eyes
        const arcH = 44 * open;
        ctx.lineCap = 'round';
        ctx.strokeStyle = mainColor;
        ctx.lineWidth = 26;
        ctx.beginPath();
        ctx.moveTo(-60, 16);
        ctx.quadraticCurveTo(0, -arcH - 22, 60, 16);
        ctx.stroke();

        ctx.shadowBlur = 10;
        ctx.strokeStyle = '#f5fdff';
        ctx.lineWidth = 10.5;
        ctx.beginPath();
        ctx.moveTo(-51, 11);
        ctx.quadraticCurveTo(0, -arcH - 14, 51, 11);
        ctx.stroke();
      } else {
        const rx = mood === 'think' ? 52 : 58;
        const ryBase = mood === 'empathy' ? 40 : mood === 'think' ? 36 : (this.cinematic ? 58 : 52);
        const ry = ryBase * open * (1 + mouth * 0.05);

        // Luminous outer iris glow
        ctx.fillStyle = mainColor;
        ctx.beginPath();
        ctx.ellipse(0, 0, rx, Math.max(5, ry), 0, 0, Math.PI * 2);
        ctx.fill();

        // A translucent iris and two fixed catchlights stay legible even on a moving visor.
        if (this.cinematic) {
          ctx.save();
          ctx.clip();
          ctx.shadowBlur = 0;
          ctx.scale(1, Math.max(.1, open));
          const iris = ctx.createLinearGradient(0, -52, 0, 52);
          iris.addColorStop(0, '#0b4d7c');
          iris.addColorStop(.57, '#14aed1');
          iris.addColorStop(1, '#a2fffb');
          ctx.fillStyle = iris;
          ctx.beginPath();
          ctx.ellipse(0, 0, rx*.89, ryBase*.94, 0, 0, 2*Math.PI);
          ctx.fill();
          ctx.fillStyle = '#02112d';
          ctx.beginPath();
          ctx.ellipse(gx*.38 - side*3, gy*.4-4, rx*.60, ryBase*.68, 0, 0, 2*Math.PI);
          ctx.fill();
          ctx.restore();
        } else {
          // Bright core inner glow
          ctx.shadowBlur = 8;
          ctx.fillStyle = '#ebfcff';
          ctx.beginPath();
          ctx.ellipse(gx * 0.07, gy * 0.08 - ry * 0.04, rx * 0.72, Math.max(3, ry * 0.64), 0, 0, Math.PI * 2);
          ctx.fill();
        }
        // Double Pixar specular catchlights for soulful eye contact
        if (open > 0.35) {
          ctx.shadowBlur = 0;
          ctx.fillStyle = 'rgba(255, 255, 255, 0.98)';
          ctx.beginPath();
          ctx.arc(-18 + gx * 0.05, -ry * 0.34, 12.5, 0, Math.PI * 2);
          ctx.fill();

          ctx.fillStyle = 'rgba(255, 255, 255, 0.85)';
          ctx.beginPath();
          ctx.arc(16 + gx * 0.05, ry * 0.24, 5.5, 0, Math.PI * 2);
          ctx.fill();
        }

        // Expressive eyelid shaping
        if (mood === 'empathy' && open > 0.25) {
          ctx.shadowBlur = 0;
          ctx.fillStyle = '#061022';
          ctx.beginPath();
          ctx.moveTo(-68, -60);
          ctx.lineTo(68, -60);
          ctx.lineTo(68, side < 0 ? -24 : -6);
          ctx.lineTo(-68, side < 0 ? -6 : -24);
          ctx.closePath();
          ctx.fill();
        } else if (mood === 'think' && side < 0 && open > 0.25) {
          // Subtle squinting left eye paired with raised right brow = curious "hmmm?" expression!
          ctx.shadowBlur = 0;
          ctx.fillStyle = '#061022';
          ctx.fillRect(-66, -60, 132, 26);
        }
      }
      ctx.restore();
    };

    const lx = w * 0.5 - eyeSpan + gx;
    const rxPos = w * 0.5 + eyeSpan + gx;
    drawEye(lx, -1);
    drawEye(rxPos, 1);
    drawBrow(lx, -1);
    drawBrow(rxPos, 1);

    // --- Expressive Glowing Mouth (friendly smile at rest -> 7-band audio wave while speaking) ---
    const mouthY = h * 0.75 + gy * 0.30;
    const mouthHalfW = 112 + mouth * 46;
    const sampleCount = 36;
    const ampScale = 3.0 + mouth * 34.0;

    ctx.save();
    ctx.translate(w * 0.5 + gx * 0.40, mouthY);
    ctx.shadowColor = glowColor;
    ctx.shadowBlur = 18 + mouth * 16;

    const topPts = [];
    const botPts = [];
    const smileFactor = (mood === 'happy' ? 18 : mood === 'think' ? 2 : 10) + 7 * smile;
    for (let i = 0; i <= sampleCount; i++) {
      const u = i / sampleCount;
      const x = (u - 0.5) * 2 * mouthHalfW;
      const env = Math.sin(u * Math.PI) ** 1.3;
      const distC = Math.abs(u - 0.5) * 2;
      const bIdx = Math.min(bands.length - 1, Math.floor(distC * bands.length));
      const bVal = bands[bIdx] || 0;
      const ripple =
        0.55 * bVal +
        0.30 * mouth +
        0.15 * Math.abs(Math.sin(t * 24.0 + u * Math.PI * 5.0)) * speaking;
      const smileCurve = -Math.pow(distC, 2) * smileFactor;
      const dy = env * (1.8 + ripple * ampScale);
      topPts.push([x, -dy + smileCurve]);
      botPts.push([x, dy + smileCurve]);
    }

    if (mouth > 0.05) {
      ctx.beginPath();
      ctx.moveTo(topPts[0][0], topPts[0][1]);
      for (let i = 1; i <= sampleCount; i++) ctx.lineTo(topPts[i][0], topPts[i][1]);
      for (let i = sampleCount; i >= 0; i--) ctx.lineTo(botPts[i][0], botPts[i][1]);
      ctx.closePath();
      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${(0.28 + 0.30 * mouth).toFixed(3)})`;
      ctx.fill();
    }

    ctx.lineCap = 'round';
    ctx.strokeStyle = mainColor;
    ctx.lineWidth = 7.2;
    for (const pts of [topPts, botPts]) {
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i <= sampleCount; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      ctx.stroke();
    }

    ctx.shadowBlur = 6;
    ctx.strokeStyle = '#f5feff';
    ctx.lineWidth = 2.8;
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

function makeSculptedLimb(topR, midR, botR, length, mat, { flare = 1.0 } = {}) {
  const pts = [
    new THREE.Vector2(topR * 0.65, 0),
    new THREE.Vector2(topR * 0.96, -length * 0.12),
    new THREE.Vector2(midR, -length * 0.45),
    new THREE.Vector2(botR * flare, -length * 0.85),
    new THREE.Vector2(botR * 0.82, -length),
  ];
  return new THREE.Mesh(new THREE.LatheGeometry(pts, 36), mat);
}

/**
 * Commercial-Grade IP Animation Protagonist (v3):
 * - ~3.1-head heroic Pixar / Astro-Bot silhouette (total height ~1.68m, zero stick-man geometry!)
 * - Satin pearlescent ceramic-white curved shell + matte midnight-titanium recessed joints/bellows
 *   (ZERO ugly white ball joints!)
 * - Sculpted wrap-around glossy obsidian OLED visor with eyebrows, catchlights & blush
 * - Cute compact rounded backpack, sleek tapered forearm gauntlets, articulated index finger
 *   for semantic pointing/thinking gestures, and sturdy rounded mecha sneaker boots.
 */
export function createVagentRobotV2() {
  const root = new THREE.Group();
  root.name = 'vagent_robot_ip_v3';

  const ceramicMat = createCeramicShellMaterial({
    baseHex: 0xf0f4fb,
    roughness: 0.23,
    metalness: 0.07,
    clearcoat: 0.84,
    rimColor: 0xbce6ff,
    rimIntensity: 0.24,
  });
  const helmetMat = createCeramicShellMaterial({
    baseHex: 0xf4f7fc,
    roughness: 0.20,
    metalness: 0.06,
    clearcoat: 0.90,
    rimColor: 0xccecff,
    rimIntensity: 0.28,
  });
  const darkJointMat = new THREE.MeshStandardMaterial({
    color: 0x1d263b,
    metalness: 0.45,
    roughness: 0.48,
    envMapIntensity: 0.95,
  });
  const titaniumTrimMat = new THREE.MeshStandardMaterial({
    color: 0x9aaec9,
    metalness: 0.78,
    roughness: 0.28,
    envMapIntensity: 1.35,
  });
  const soleMat = new THREE.MeshStandardMaterial({
    color: 0x141b2c,
    metalness: 0.18,
    roughness: 0.74,
  });
  const accentGlowMat = new THREE.MeshStandardMaterial({
    color: 0x9ef0ff,
    emissive: new THREE.Color(0x4ed4ff),
    emissiveIntensity: 2.1,
    roughness: 0.16,
    metalness: 0.12,
  });

  const coreGlowTex = createGlowSpriteTexture(
    'rgba(235, 252, 255, 0.95)',
    'rgba(82, 218, 255, 0.48)',
    'rgba(45, 185, 245, 0.10)'
  );
  const makeGlowSprite = (tex, scale, opacity = 0.65) => {
    const sp = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: tex,
        transparent: true,
        opacity,
        depthWrite: false,
      })
    );
    sp.scale.set(scale, scale, 1);
    return sp;
  };

  // Soft ground contact shadow disc grounding boots flush onto the road
  const shadowTex = createGlowSpriteTexture(
    'rgba(2, 5, 12, 0.74)',
    'rgba(2, 5, 12, 0.36)',
    'rgba(2, 5, 12, 0.06)'
  );
  const contactShadow = new THREE.Mesh(
    new THREE.PlaneGeometry(0.84, 0.38),
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity: 0.85, depthWrite: false })
  );
  contactShadow.rotation.x = -Math.PI * 0.5;
  contactShadow.position.set(0, 0.004, 0.02);
  root.add(contactShadow);

  // --- Hips / Pelvis (y = 0.68 -> sturdy heroic legs + iconic large expressive head = ~1.68m total) ---
  const hipsBaseY = 0.68;
  const hips = new THREE.Group();
  hips.position.set(0, hipsBaseY, 0);
  root.add(hips);

  const pelvisMesh = new THREE.Mesh(
    new THREE.LatheGeometry(
      [
        new THREE.Vector2(0.06, -0.095),
        new THREE.Vector2(0.145, -0.025),
        new THREE.Vector2(0.168, 0.055),
        new THREE.Vector2(0.142, 0.115),
        new THREE.Vector2(0.112, 0.135),
      ],
      40
    ),
    ceramicMat
  );
  pelvisMesh.scale.set(1.12, 1.0, 0.86);
  hips.add(pelvisMesh);

  // Subtle dark-navy sculpted belt band
  const beltRing = new THREE.Mesh(new THREE.TorusGeometry(0.144, 0.014, 14, 40), darkJointMat);
  beltRing.rotation.x = Math.PI * 0.5;
  beltRing.position.y = 0.095;
  beltRing.scale.set(1.06, 0.84, 1.0);
  hips.add(beltRing);

  // --- Spine & Sculpted Ceramic Chest ---
  const spine = new THREE.Group();
  spine.position.set(0, 0.115, 0);
  hips.add(spine);

  // Ribbed dark titanium flexible waist bellows (cleanly hides waist articulation!)
  for (let b = 0; b < 3; b++) {
    const bellow = new THREE.Mesh(new THREE.TorusGeometry(0.112 - b * 0.004, 0.017, 12, 32), darkJointMat);
    bellow.rotation.x = Math.PI * 0.5;
    bellow.position.y = 0.022 + b * 0.028;
    bellow.scale.set(1.04, 0.84, 1.0);
    spine.add(bellow);
  }

  const chest = new THREE.Group();
  chest.position.set(0, 0.105, 0);
  spine.add(chest);

  // Smooth pear-sculpted pearlescent ceramic chest armor
  const torsoMesh = new THREE.Mesh(
    new THREE.LatheGeometry(
      [
        new THREE.Vector2(0.105, 0.0),
        new THREE.Vector2(0.172, 0.065),
        new THREE.Vector2(0.205, 0.165),
        new THREE.Vector2(0.190, 0.255),
        new THREE.Vector2(0.138, 0.305),
        new THREE.Vector2(0.096, 0.320),
      ],
      44
    ),
    ceramicMat
  );
  torsoMesh.scale.set(1.10, 1.0, 0.84);
  chest.add(torsoMesh);

  // Dark ergonomic collar shroud (eliminates any skinny stick-neck appearance!)
  const collarShroud = new THREE.Mesh(
    new THREE.LatheGeometry(
      [
        new THREE.Vector2(0.118, 0.275),
        new THREE.Vector2(0.134, 0.312),
        new THREE.Vector2(0.115, 0.342),
        new THREE.Vector2(0.088, 0.342),
      ],
      36
    ),
    darkJointMat
  );
  collarShroud.scale.set(1.06, 1.0, 0.94);
  chest.add(collarShroud);

  // Cute sleek rounded power backpack on back (gives rich iconic side-profile walking silhouette!)
  const backpack = new THREE.Group();
  backpack.position.set(0, 0.175, -0.165);
  const packShell = new THREE.Mesh(new THREE.CapsuleGeometry(0.095, 0.115, 16, 28), ceramicMat);
  packShell.scale.set(1.16, 1.0, 0.62);
  const packTrim = new THREE.Mesh(new THREE.TorusGeometry(0.082, 0.008, 12, 32), titaniumTrimMat);
  packTrim.position.z = -0.056;
  packTrim.scale.set(1.12, 1.25, 1.0);
  const packLight = new THREE.Mesh(new THREE.CapsuleGeometry(0.012, 0.058, 8, 12), accentGlowMat);
  packLight.position.set(0, 0.01, -0.062);
  backpack.add(packShell, packTrim, packLight);
  chest.add(backpack);

  // Iconic Recessed Glowing Chest Heart Core
  const chestCore = new THREE.Group();
  chestCore.position.set(0, 0.175, 0.164);
  chest.add(chestCore);

  const coreHousing = new THREE.Mesh(new THREE.CylinderGeometry(0.056, 0.062, 0.018, 32), darkJointMat);
  coreHousing.rotation.x = Math.PI * 0.5;
  const coreBezel = new THREE.Mesh(new THREE.TorusGeometry(0.049, 0.007, 16, 36), titaniumTrimMat);
  coreBezel.position.z = 0.008;
  const coreOrb = new THREE.Mesh(new THREE.SphereGeometry(0.040, 28, 22), accentGlowMat.clone());
  coreOrb.scale.set(1, 1, 0.42);
  coreOrb.position.z = 0.008;
  const coreHalo = makeGlowSprite(coreGlowTex, 0.25, 0.68);
  coreHalo.position.z = 0.022;
  chestCore.add(coreHousing, coreBezel, coreOrb, coreHalo);

  const coreLight = new THREE.PointLight(0x52ccff, 0.85, 1.6, 2);
  coreLight.position.set(0, 0.18, 0.28);
  chest.add(coreLight);

  // --- Compact Sturdy Neck & Iconic Pixar/Astro-Bot Helmet ---
  const neck = new THREE.Group();
  neck.position.set(0, 0.318, 0);
  chest.add(neck);

  const neckMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.064, 0.078, 0.082, 28), darkJointMat);
  neckMesh.position.y = 0.036;
  neck.add(neckMesh);

  const head = new THREE.Group();
  head.position.set(0, 0.070, 0);
  neck.add(head);

  // Sculpted cushion/pill ceramic helmet (heroic ~3.1-head commercial IP proportion)
  const helmetRadius = 0.268;
  const helmetMesh = new THREE.Mesh(new THREE.SphereGeometry(helmetRadius, 64, 48), helmetMat);
  helmetMesh.position.y = 0.242;
  helmetMesh.scale.set(1.14, 0.92, 0.98);
  head.add(helmetMesh);

  // Recessed dark sapphire visor frame bezel wrapping cleanly around the curved face
  const visorBezel = new THREE.Mesh(
    new THREE.SphereGeometry(
      helmetRadius * 1.008,
      56,
      32,
      Math.PI * 0.11,
      Math.PI * 0.78,
      Math.PI * 0.25,
      Math.PI * 0.48
    ),
    darkJointMat
  );
  visorBezel.position.y = 0.238;
  visorBezel.scale.set(1.14, 0.92, 0.995);
  head.add(visorBezel);

  // Curved Glossy OLED Face Screen sitting flush inside the bezel
  const visorFace = new VisorFaceV2();
  const visorGeo = new THREE.SphereGeometry(
    helmetRadius * 1.018,
    56,
    32,
    Math.PI * 0.14,
    Math.PI * 0.72,
    Math.PI * 0.29,
    Math.PI * 0.41
  );
  const visorMat = new THREE.MeshPhysicalMaterial({
    map: visorFace.texture,
    emissive: new THREE.Color(0xffffff),
    emissiveMap: visorFace.texture,
    emissiveIntensity: 1.24,
    roughness: 0.10,
    metalness: 0.06,
    clearcoat: 0.92,
    clearcoatRoughness: 0.08,
    envMapIntensity: 0.75,
  });
  const visorMesh = new THREE.Mesh(visorGeo, visorMat);
  visorMesh.position.y = 0.238;
  visorMesh.scale.set(1.14, 0.92, 1.005);
  head.add(visorMesh);

  // Iconic Crown Antenna / Halo Crest (instantly recognizable brand-IP silhouette!)
  const antennaGroup = new THREE.Group();
  antennaGroup.position.set(0, 0.478, -0.025);
  const antBase = new THREE.Mesh(new THREE.CylinderGeometry(0.026, 0.042, 0.026, 24), titaniumTrimMat);
  const antCurve = new THREE.QuadraticBezierCurve3(
    new THREE.Vector3(0, 0.01, 0),
    new THREE.Vector3(0, 0.065, -0.028),
    new THREE.Vector3(0, 0.102, -0.062)
  );
  const antStem = new THREE.Mesh(new THREE.TubeGeometry(antCurve, 14, 0.010, 12, false), titaniumTrimMat);
  const antTip = new THREE.Mesh(new THREE.SphereGeometry(0.022, 20, 16), accentGlowMat);
  antTip.position.set(0, 0.104, -0.064);
  antennaGroup.add(antBase, antStem, antTip);
  head.add(antennaGroup);

  // Layered Ceramic Acoustic Ear-Pods with recessed titanium core & soft cyan trim
  for (const side of [-1, 1]) {
    const ear = new THREE.Group();
    ear.position.set(side * 0.302, 0.240, -0.012);
    const outerCup = new THREE.Mesh(new THREE.CylinderGeometry(0.066, 0.072, 0.036, 32), ceramicMat);
    outerCup.rotation.z = Math.PI * 0.5;
    const innerCore = new THREE.Mesh(new THREE.CylinderGeometry(0.044, 0.044, 0.042, 28), darkJointMat);
    innerCore.rotation.z = Math.PI * 0.5;
    const earRing = new THREE.Mesh(new THREE.TorusGeometry(0.046, 0.0055, 12, 32), accentGlowMat);
    earRing.rotation.y = Math.PI * 0.5;
    earRing.position.x = side * 0.022;
    ear.add(outerCup, innerCore, earRing);
    head.add(ear);
  }

  // --- Sculpted Tapered Ceramic Arms with Articulated Index Finger ---
  function buildArm(side) {
    const shoulder = new THREE.Group();
    shoulder.position.set(side * 0.242, 0.240, 0.0);
    chest.add(shoulder);

    // Dark recessed mechanical socket (NO glowing white ping-pong balls!)
    const socket = new THREE.Mesh(new THREE.SphereGeometry(0.052, 24, 18), darkJointMat);
    shoulder.add(socket);

    // Sleek sculpted pearl-white shoulder pauldron cap
    const pauldron = new THREE.Mesh(
      new THREE.SphereGeometry(0.078, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.54),
      ceramicMat
    );
    pauldron.position.set(side * 0.012, 0.020, 0);
    pauldron.rotation.z = -side * 0.42;
    shoulder.add(pauldron);

    const upperLen = 0.225;
    shoulder.add(makeSculptedLimb(0.056, 0.054, 0.045, upperLen, ceramicMat));

    const elbow = new THREE.Group();
    elbow.position.set(0, -upperLen, 0);
    shoulder.add(elbow);
    const elbowJoint = new THREE.Mesh(new THREE.SphereGeometry(0.042, 22, 16), darkJointMat);
    elbow.add(elbowJoint);

    const foreLen = 0.215;
    // Sleek gently flared futuristic gauntlet forearm
    elbow.add(makeSculptedLimb(0.046, 0.054, 0.052, foreLen, ceramicMat, { flare: 1.06 }));

    // Delicate glowing cyan wrist cuff hairline
    const wristRing = new THREE.Mesh(new THREE.TorusGeometry(0.048, 0.0045, 10, 28), accentGlowMat);
    wristRing.rotation.x = Math.PI * 0.5;
    wristRing.position.y = -foreLen + 0.024;
    elbow.add(wristRing);

    const wrist = new THREE.Group();
    wrist.position.set(0, -foreLen, 0);
    elbow.add(wrist);
    wrist.add(new THREE.Mesh(new THREE.SphereGeometry(0.032, 18, 14), darkJointMat));

    const hand = new THREE.Group();
    wrist.add(hand);

    // Rounded Pixar sculpted ceramic hand palm
    const palm = new THREE.Mesh(new THREE.SphereGeometry(0.048, 24, 18), ceramicMat);
    palm.scale.set(1.06, 1.15, 0.62);
    palm.position.set(0, -0.044, 0);
    hand.add(palm);

    // Articulated index finger (separated so pointing / thinking-temple gestures read crisply!)
    const indexFinger = new THREE.Group();
    indexFinger.position.set(-side * 0.020, -0.078, 0.004);
    const idxMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.0115, 0.046, 8, 12), ceramicMat);
    idxMesh.position.y = -0.028;
    indexFinger.add(idxMesh);
    hand.add(indexFinger);

    // Grouped gesture plus independent knuckle pivots
    const digits = [];
    const fingers = new THREE.Group();
    fingers.position.set(0, -0.078, 0);
    hand.add(fingers);
    for (let f = 0; f < 3; f++) {
      const fx = side * (0.002 + f * 0.017);
      const flen = f === 0 ? 0.044 : f === 1 ? 0.040 : 0.033;
      const finger = new THREE.Mesh(new THREE.CapsuleGeometry(0.0105, flen, 8, 12), ceramicMat);
      const pivot = new THREE.Group();
      pivot.position.x = fx;
      finger.position.y = -flen * .60;
      pivot.add(finger);
      fingers.add(pivot);
      digits.push(pivot);
    }

    const thumb = new THREE.Group();
    thumb.position.set(-side * 0.042, -0.038, 0.016);
    thumb.rotation.set(0.18, side * 0.35, -side * 0.58);
    const thumbMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.0115, 0.032, 8, 12), ceramicMat);
    thumbMesh.position.y = -0.020;
    thumb.add(thumbMesh);
    hand.add(thumb);

    return { shoulder, elbow, wrist, hand, fingers, indexFinger, thumb, digits };
  }

  const armL = buildArm(1);
  const armR = buildArm(-1);

  // --- Sturdy Sculpted Legs & Chunky Rounded Sci-Fi Sneaker Boots ---
  function buildLeg(side) {
    const hip = new THREE.Group();
    hip.position.set(side * 0.122, -0.035, 0);
    hips.add(hip);
    hip.add(new THREE.Mesh(new THREE.SphereGeometry(0.056, 22, 16), darkJointMat));

    const thighLen = 0.285;
    hip.add(makeSculptedLimb(0.078, 0.080, 0.062, thighLen, ceramicMat));

    const knee = new THREE.Group();
    knee.position.set(0, -thighLen, 0);
    hip.add(knee);
    knee.add(new THREE.Mesh(new THREE.SphereGeometry(0.054, 22, 16), darkJointMat));

    // Subtle contoured titanium knee-pad shield (clean industrial design, zero glowing white balls!)
    const kneeCap = new THREE.Mesh(new THREE.SphereGeometry(0.046, 20, 14, 0, Math.PI, 0, Math.PI), titaniumTrimMat);
    kneeCap.position.set(0, 0, 0.018);
    knee.add(kneeCap);

    const shinLen = 0.275;
    // Gently flared Astro-Bot style lower boot leg
    knee.add(makeSculptedLimb(0.062, 0.072, 0.076, shinLen, ceramicMat, { flare: 1.08 }));

    const ankle = new THREE.Group();
    ankle.position.set(0, -shinLen, 0);
    knee.add(ankle);

    // Chunky rounded sneaker-mecha boot: white ceramic upper + dark rubber sole + cyan heel accent
    const bootUpper = new THREE.Mesh(new THREE.CapsuleGeometry(0.068, 0.092, 14, 24), ceramicMat);
    bootUpper.rotation.x = Math.PI * 0.5;
    bootUpper.scale.set(1.06, 1.0, 0.72);
    bootUpper.position.set(0, -0.030, 0.044);
    ankle.add(bootUpper);

    const bootSole = new THREE.Mesh(new THREE.CapsuleGeometry(0.072, 0.098, 12, 24), soleMat);
    bootSole.rotation.x = Math.PI * 0.5;
    bootSole.scale.set(1.08, 1.0, 0.34);
    bootSole.position.set(0, -0.062, 0.044);
    ankle.add(bootSole);

    const heelStrip = new THREE.Mesh(new THREE.TorusGeometry(0.054, 0.005, 10, 24), accentGlowMat);
    heelStrip.rotation.x = Math.PI * 0.5;
    heelStrip.position.set(0, -0.012, 0.005);
    ankle.add(heelStrip);

    return { hip, knee, ankle };
  }

  const legL = buildLeg(1);
  const legR = buildLeg(-1);

  return {
    root,
    rig: { hips, hipsBaseY, spine, chest, neck, head, antennaGroup, armL, armR, legL, legR },
    visorFace,
    fx: {
      coreOrb,
      coreHalo,
      coreLight,
      contactShadow,
      visorMat, titaniumTrimMat, chestCore, armorMat: ceramicMat,
      helmetMat,
    },
  };
}
