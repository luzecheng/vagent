/**
 * 3D Spatial Holographic Panel (Mode D), Floating TED Quote (Mode C),
 * and Built-in Full-Screen Editorial Canvas (Mode A) for Vagent's Three.js Engine.
 *
 * Key breakthrough (Mode D — `holo_split`):
 *   - Renders structured comparison / timeline / mechanism cards onto a live 1024x720
 *     CanvasTexture mounted on a physical 3D glass mesh inside the Three.js scene.
 *   - Receives real-time lighting & specular clearcoat reflections from nearby 3D streetlamps.
 *   - Casts a real colored PointLight onto the ceramic robot & wet asphalt.
 *   - Renders a vertically-flipped rippled wet-asphalt reflection directly onto the road!
 */
import * as THREE from '../node_modules/three/build/three.module.js';

function clamp01(x) {
  return Math.max(0, Math.min(1, x));
}

function roundRect(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w * 0.5, h * 0.5);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function wrapLines(ctx, text, maxW, maxLines = 3) {
  const s = String(text || '').trim();
  if (!s) return [];
  const hasSpaces = /\s/.test(s) && !/[\u4e00-\u9fff]/.test(s);
  const tokens = hasSpaces ? s.split(/\s+/) : Array.from(s);
  const lines = [];
  let cur = '';
  for (const tok of tokens) {
    const sep = hasSpaces && cur ? ' ' : '';
    const cand = cur + sep + tok;
    if (ctx.measureText(cand).width <= maxW || !cur) {
      cur = cand;
    } else {
      lines.push(cur);
      cur = tok;
      if (lines.length >= maxLines - 1) break;
    }
  }
  if (cur && lines.length < maxLines) lines.push(cur);
  // Append ellipsis cleanly if truncated
  const consumed = hasSpaces ? lines.join(' ').length : lines.join('').length;
  if (consumed < s.length && lines.length > 0) {
    lines[lines.length - 1] = lines[lines.length - 1].replace(/[，,、.\s]+$/, '') + '…';
  }
  return lines;
}

const FONT_STACK = '"Noto Sans CJK SC", "PingFang SC", "Inter", system-ui, -apple-system, sans-serif';

function drawHoloCardCanvas(ctx, pixelW, pixelH, card, t, shotProgress) {
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, pixelW, pixelH);

  // Logical coordinate system 1024x600 rendered at high-DPI pixel resolution for razor-sharp typography
  const w = 1024;
  const h = 600;
  ctx.scale(pixelW / w, pixelH / h);

  const accent = card.accent || '#34E8B8';
  const kind = card.kind || 'insight';

  // 1. Soft dark drop-shadow halo lifting the card cleanly off bright background windows
  ctx.save();
  ctx.shadowColor = 'rgba(2, 5, 14, 0.88)';
  ctx.shadowBlur = 28;
  ctx.shadowOffsetX = 0;
  ctx.shadowOffsetY = 12;
  roundRect(ctx, 24, 20, w - 48, h - 44, 30);
  ctx.fillStyle = '#080E1C';
  ctx.fill();
  ctx.restore();

  // Solid deep-obsidian card base (99% opaque so bright city windows NEVER bleed through text)
  const bg = ctx.createLinearGradient(0, 20, w, h - 24);
  bg.addColorStop(0.0, 'rgba(9, 15, 30, 0.99)');
  bg.addColorStop(0.5, 'rgba(13, 21, 42, 0.99)');
  bg.addColorStop(1.0, 'rgba(8, 13, 26, 0.99)');
  roundRect(ctx, 24, 20, w - 48, h - 44, 30);
  ctx.fillStyle = bg;
  ctx.fill();

  // Clipped interior refined accents (whisper sheen + soft top aura, zero noisy grid)
  ctx.save();
  roundRect(ctx, 24, 20, w - 48, h - 44, 30);
  ctx.clip();

  const topGlow = ctx.createRadialGradient(w * 0.5, 24, 10, w * 0.5, 24, w * 0.52);
  topGlow.addColorStop(0.0, accent + '22');
  topGlow.addColorStop(1.0, 'rgba(0,0,0,0)');
  ctx.fillStyle = topGlow;
  ctx.fillRect(24, 20, w - 48, 220);

  // Subtle top glass rim highlight
  const topRim = ctx.createLinearGradient(80, 20, w - 80, 20);
  topRim.addColorStop(0.0, 'rgba(255, 255, 255, 0.0)');
  topRim.addColorStop(0.5, 'rgba(255, 255, 255, 0.22)');
  topRim.addColorStop(1.0, 'rgba(255, 255, 255, 0.0)');
  ctx.fillStyle = topRim;
  ctx.fillRect(64, 20, w - 128, 2.5);

  // Gentle animated diagonal satin sheen (restrained so text contrast never drops)
  const sweepX = ((t * 0.24) % 1.8) * (w + 320) - 240;
  const sheen = ctx.createLinearGradient(sweepX - 100, 0, sweepX + 100, h);
  sheen.addColorStop(0.0, 'rgba(255, 255, 255, 0.0)');
  sheen.addColorStop(0.5, 'rgba(255, 255, 255, 0.038)');
  sheen.addColorStop(1.0, 'rgba(255, 255, 255, 0.0)');
  ctx.fillStyle = sheen;
  ctx.fillRect(24, 20, w - 48, h - 44);
  ctx.restore();

  // Crisp outer satin bezel border
  roundRect(ctx, 24, 20, w - 48, h - 44, 30);
  ctx.strokeStyle = accent + 'A8';
  ctx.lineWidth = 2.6;
  ctx.stroke();

  // 2. Top Kicker Pill
  const kicker = String(card.kicker || 'KEY CONTRAST').toUpperCase();
  ctx.font = `700 22px ${FONT_STACK}`;
  const kw = Math.min(w - 160, ctx.measureText(kicker).width + 48);
  roundRect(ctx, 64, 52, kw, 42, 21);
  ctx.fillStyle = accent + '1F';
  ctx.fill();
  ctx.strokeStyle = accent + 'CC';
  ctx.lineWidth = 1.8;
  ctx.stroke();
  ctx.fillStyle = accent;
  ctx.textBaseline = 'middle';
  ctx.fillText(kicker, 88, 73);

  // Subtle live accent dot top-right
  const pulse = 0.62 + 0.38 * Math.sin(t * 3.6);
  ctx.beginPath();
  ctx.arc(w - 78, 73, 6.5, 0, Math.PI * 2);
  ctx.fillStyle = accent;
  ctx.globalAlpha = pulse;
  ctx.fill();
  ctx.globalAlpha = 1.0;

  // 3. Card Body by kind (`compare` | `timeline` | `insight`)
  if (kind === 'compare' && card.right_label) {
    // Crisp Header Title
    ctx.font = `800 44px ${FONT_STACK}`;
    ctx.fillStyle = '#F8FAFC';
    ctx.textBaseline = 'top';
    const titleLines = wrapLines(ctx, card.title || '', w - 128, 1);
    ctx.fillText(titleLines[0] || '', 64, 114);

    // Dual Side-by-Side Keynote Obsidian Comparison Panels (balanced vertical proportion, no redundant body box)
    const boxY = 190;
    const boxH = 310;
    const gap = 42;
    const boxW = (w - 128 - gap) * 0.5;

    const drawCompareBox = (bx, tagText, bodyStr, tintFill, strokeCol, accentCol) => {
      roundRect(ctx, bx, boxY, boxW, boxH, 22);
      ctx.fillStyle = tintFill;
      ctx.fill();
      ctx.strokeStyle = strokeCol;
      ctx.lineWidth = 2.4;
      ctx.stroke();

      // Top color accent bar inside panel
      roundRect(ctx, bx + 28, boxY + 22, 64, 5, 3);
      ctx.fillStyle = accentCol;
      ctx.fill();

      ctx.font = `700 22px ${FONT_STACK}`;
      ctx.fillStyle = accentCol;
      ctx.textBaseline = 'top';
      ctx.fillText(tagText, bx + 28, boxY + 42);

      const cleanStr = String(bodyStr || '');
      const fSize = cleanStr.length > 12 ? 32 : cleanStr.length > 8 ? 38 : 44;
      const fStep = Math.round(fSize * 1.32);
      ctx.font = `800 ${fSize}px ${FONT_STACK}`;
      ctx.fillStyle = '#FFFFFF';
      const lines = wrapLines(ctx, cleanStr, boxW - 56, 3);
      const totalH = lines.length * fStep - (fStep - fSize);
      const textStartY = boxY + 94 + Math.max(0, (boxH - 124 - totalH) * 0.45);
      lines.forEach((ln, idx) => ctx.fillText(ln, bx + 28, textStartY + idx * fStep));
    };

    drawCompareBox(64, '01 · REALITY', card.left_label, '#0D212B', 'rgba(52, 232, 184, 0.72)', '#34E8B8');
    drawCompareBox(64 + boxW + gap, '02 · CONTRAST', card.right_label, '#261320', 'rgba(255, 90, 110, 0.72)', '#FF5A6E');

    // Crisp VS medallion in center
    ctx.beginPath();
    ctx.arc(w * 0.5, boxY + boxH * 0.5, 34, 0, Math.PI * 2);
    ctx.fillStyle = '#0B1224';
    ctx.fill();
    ctx.strokeStyle = '#FFD166';
    ctx.lineWidth = 3.2;
    ctx.stroke();
    ctx.font = `900 25px ${FONT_STACK}`;
    ctx.fillStyle = '#FFD166';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('VS', w * 0.5, boxY + boxH * 0.5 + 1);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
  } else if (kind === 'timeline') {
    ctx.font = `800 44px ${FONT_STACK}`;
    ctx.fillStyle = '#F8FAFC';
    ctx.textBaseline = 'top';
    const titleLines = wrapLines(ctx, card.title || card.left_label || '', w - 128, 1);
    ctx.fillText(titleLines[0] || '', 64, 118);

    const trackY = 296;
    const x0 = 114;
    const x1 = w - 114;
    ctx.strokeStyle = 'rgba(148, 178, 224, 0.28)';
    ctx.lineWidth = 8;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(x0, trackY);
    ctx.lineTo(x1, trackY);
    ctx.stroke();

    const fillX = x0 + (x1 - x0) * clamp01(0.25 + 0.75 * shotProgress);
    const tg = ctx.createLinearGradient(x0, trackY, fillX, trackY);
    tg.addColorStop(0, '#38BDF8');
    tg.addColorStop(1, '#FFD166');
    ctx.strokeStyle = tg;
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.moveTo(x0, trackY);
    ctx.lineTo(fillX, trackY);
    ctx.stroke();

    const nodes = [
      { x: x0, lbl: card.left_label || 'NOW', col: '#38BDF8' },
      { x: (x0 + x1) * 0.5, lbl: card.badge || 'ACTION', col: '#FFD166' },
      { x: x1, lbl: card.right_label || 'TARGET', col: '#34E8B8' },
    ];
    for (let i = 0; i < nodes.length; i++) {
      const nd = nodes[i];
      ctx.beginPath();
      ctx.arc(nd.x, trackY, 20, 0, Math.PI * 2);
      ctx.fillStyle = '#0A1328';
      ctx.fill();
      ctx.strokeStyle = nd.col;
      ctx.lineWidth = 5;
      ctx.stroke();

      ctx.font = `700 30px ${FONT_STACK}`;
      ctx.fillStyle = '#FFFFFF';
      ctx.textAlign = 'center';
      const nLines = wrapLines(ctx, nd.lbl, 240, 2);
      nLines.forEach((ln, li) => ctx.fillText(ln, nd.x, trackY + 42 + li * 40));
    }
    ctx.textAlign = 'left';
  } else {
    // High-craft Insight Card
    ctx.fillStyle = accent;
    roundRect(ctx, 64, 136, 9, 250, 5);
    ctx.fill();

    ctx.font = `800 50px ${FONT_STACK}`;
    ctx.fillStyle = '#FFFFFF';
    ctx.textBaseline = 'top';
    const tLines = wrapLines(ctx, card.title || card.left_label || '', w - 168, 2);
    tLines.forEach((ln, idx) => ctx.fillText(ln, 96, 138 + idx * 68));

    if (Array.isArray(card.bullets) && card.bullets.length) {
      const startY = 138 + Math.max(1, tLines.length) * 68 + 20;
      card.bullets.slice(0, 3).forEach((b, bi) => {
        const by = startY + bi * 56;
        ctx.beginPath();
        ctx.arc(108, by + 18, 7, 0, Math.PI * 2);
        ctx.fillStyle = accent;
        ctx.fill();
        ctx.font = `600 32px ${FONT_STACK}`;
        ctx.fillStyle = '#E2E8F0';
        const bLines = wrapLines(ctx, String(b), w - 200, 1);
        ctx.fillText(bLines[0] || '', 132, by);
      });
    } else if (card.right_label) {
      ctx.font = `700 34px ${FONT_STACK}`;
      ctx.fillStyle = '#FFD166';
      ctx.fillText(`→  ${card.right_label}`, 96, 304);
    }
  }

  // 4. Clean Animated Bottom Progress Bar (no duplicate subtitle box)
  const barW = (w - 128) * clamp01(0.12 + 0.88 * shotProgress);
  roundRect(ctx, 64, h - 56, w - 128, 6, 3);
  ctx.fillStyle = 'rgba(255, 255, 255, 0.10)';
  ctx.fill();
  roundRect(ctx, 64, h - 56, barW, 6, 3);
  ctx.fillStyle = accent;
  ctx.fill();
  ctx.restore();
}

function drawFloatingQuoteCanvas(ctx, w, h, quoteText, t) {
  ctx.clearRect(0, 0, w, h);
  if (!quoteText) return;

  // Soft warm radial halo behind floating quote
  const glow = ctx.createRadialGradient(w * 0.5, h * 0.5, 20, w * 0.5, h * 0.5, w * 0.48);
  glow.addColorStop(0.0, 'rgba(255, 209, 102, 0.16)');
  glow.addColorStop(0.55, 'rgba(18, 28, 56, 0.36)');
  glow.addColorStop(1.0, 'rgba(0, 0, 0, 0.0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, w, h);

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = `800 56px ${FONT_STACK}`;
  const lines = wrapLines(ctx, quoteText, w - 120, 3);
  const lh = 76;
  const startY = h * 0.5 - ((lines.length - 1) * lh) * 0.5;
  lines.forEach((ln, i) => {
    ctx.shadowColor = 'rgba(255, 209, 102, 0.45)';
    ctx.shadowBlur = 18;
    ctx.fillStyle = i === lines.length - 1 ? '#FFD166' : '#F6F8FF';
    ctx.fillText(ln, w * 0.5, startY + i * lh);
  });
  ctx.shadowBlur = 0;

  // Breathing gold underline
  const ulW = 180 + 24 * Math.sin(t * 2.2);
  ctx.fillStyle = '#FFD166';
  roundRect(ctx, w * 0.5 - ulW * 0.5, startY + lines.length * lh - 14, ulW, 5, 3);
  ctx.fill();
}

function drawEditorialCanvas(ctx, w, h, card, t, shotProgress) {
  ctx.clearRect(0, 0, w, h);
  if (!card) return;

  // Full-screen Vox / Keynote editorial dark indigo-slate grid canvas
  const bg = ctx.createLinearGradient(0, 0, 0, h);
  bg.addColorStop(0.0, '#070D1E');
  bg.addColorStop(0.55, '#0C1630');
  bg.addColorStop(1.0, '#060A16');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  // Architectural dot/grid texture
  ctx.strokeStyle = 'rgba(142, 186, 255, 0.075)';
  ctx.lineWidth = 1.5;
  for (let x = 0; x < w; x += 64) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, h);
    ctx.stroke();
  }
  for (let y = 0; y < h; y += 64) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }

  const accent = card.accent || '#FFD166';

  // Radial spotlight behind headline
  const spot = ctx.createRadialGradient(w * 0.5, h * 0.38, 40, w * 0.5, h * 0.38, w * 0.62);
  spot.addColorStop(0.0, accent + '26');
  spot.addColorStop(1.0, 'rgba(0,0,0,0)');
  ctx.fillStyle = spot;
  ctx.fillRect(0, 0, w, h);

  // Top Kicker Pill
  const kicker = String(card.kicker || 'EDITORIAL IMPACT').toUpperCase();
  ctx.font = `800 28px ${FONT_STACK}`;
  const kw = Math.min(w - 180, ctx.measureText(kicker).width + 68);
  roundRect(ctx, 108, 340, kw, 58, 29);
  ctx.fillStyle = accent + '24';
  ctx.fill();
  ctx.strokeStyle = accent;
  ctx.lineWidth = 2.5;
  ctx.stroke();
  ctx.fillStyle = accent;
  ctx.textBaseline = 'middle';
  ctx.fillText(kicker, 142, 369);

  // Giant Editorial Headline
  ctx.font = `900 84px ${FONT_STACK}`;
  ctx.fillStyle = '#FFFFFF';
  ctx.textBaseline = 'top';
  const hLines = wrapLines(ctx, card.headline || '', w - 216, 3);
  hLines.forEach((ln, i) => ctx.fillText(ln, 108, 444 + i * 108));

  // Animated Vox-style Highlighter Sweep under key highlight phrase
  const hlY = 444 + hLines.length * 108 + 38;
  if (card.highlight) {
    ctx.font = `800 44px ${FONT_STACK}`;
    const hlw = Math.min(w - 240, ctx.measureText(card.highlight).width + 44);
    const sweepW = hlw * clamp01(shotProgress * 2.2 + 0.15);
    roundRect(ctx, 108, hlY, sweepW, 66, 14);
    ctx.fillStyle = '#FFD166';
    ctx.fill();
    ctx.fillStyle = '#091022';
    ctx.textBaseline = 'middle';
    ctx.fillText(card.highlight, 130, hlY + 34);
  }

  // Editorial Subline Card
  if (card.subline) {
    const sy = hlY + 120;
    roundRect(ctx, 108, sy, w - 216, 230, 26);
    ctx.fillStyle = 'rgba(255, 255, 255, 0.06)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(180, 208, 255, 0.22)';
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.font = `600 38px ${FONT_STACK}`;
    ctx.fillStyle = '#E5EEFF';
    ctx.textBaseline = 'top';
    const sLines = wrapLines(ctx, card.subline, w - 280, 4);
    sLines.forEach((ln, i) => ctx.fillText(ln, 140, sy + 36 + i * 50));
  }

  // Bottom-right circular PiP guide ring (if robot PiP is active)
  if (card._showPipRing) {
    const px = w * 0.805;
    const py = h * 0.815;
    const pr = 148;
    const ringPulse = 0.78 + 0.22 * Math.sin(t * 3.0);
    ctx.save();
    ctx.beginPath();
    ctx.arc(px, py, pr, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(10, 20, 44, 0.78)';
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.globalAlpha = ringPulse;
    ctx.lineWidth = 5;
    ctx.stroke();
    ctx.restore();
  }
}

export function createHoloPanelSystem(scene) {
  const root = new THREE.Group();
  scene.add(root);

  // ── 1. Mode D: 3D Spatial Holographic Panel + Wet-Asphalt Reflection + Colored PointLight ──
  const holoGroup = new THREE.Group();
  root.add(holoGroup);

  const holoCanvas = document.createElement('canvas');
  holoCanvas.width = 1536;
  holoCanvas.height = 900;
  const holoCtx = holoCanvas.getContext('2d');
  const holoTex = new THREE.CanvasTexture(holoCanvas);
  holoTex.colorSpace = THREE.SRGBColorSpace;
  holoTex.anisotropy = 16;
  holoTex.minFilter = THREE.LinearMipmapLinearFilter;
  holoTex.magFilter = THREE.LinearFilter;

  const panelW = 1.54;
  const panelH = 0.90;

  // Crisp true-color unlit obsidian screen (zero clearcoat glare, zero Bloom haze, zero background bleed-through)
  const panelMat = new THREE.MeshBasicMaterial({
    map: holoTex,
    transparent: true,
    opacity: 0.0,
    toneMapped: false,
    fog: false,
    side: THREE.DoubleSide,
  });
  const panelMesh = new THREE.Mesh(new THREE.PlaneGeometry(panelW, panelH), panelMat);
  holoGroup.add(panelMesh);

  // Disabled foggy bottom projection beam (previously washed out card contrast)
  const beamMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uColor: { value: new THREE.Color(0x34e8b8) },
      uOpacity: { value: 0.0 },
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
      uniform float uOpacity;
      varying vec2 vUv;
      void main() {
        gl_FragColor = vec4(uColor, 0.0);
      }
    `,
  });
  const beamMesh = new THREE.Mesh(new THREE.PlaneGeometry(panelW * 0.92, 0.92), beamMat);
  beamMesh.visible = false;
  holoGroup.add(beamMesh);

  // Rippled Wet-Asphalt Ground Reflection (flipped UV + wave distortion + fresnel fade)
  const reflMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uMap: { value: holoTex },
      uTime: { value: 0.0 },
      uOpacity: { value: 0.0 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform sampler2D uMap;
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      void main() {
        float ripple = sin(vUv.y * 44.0 - uTime * 2.4) * 0.011 * (1.0 - vUv.y);
        vec2 uv = vec2(clamp(vUv.x + ripple, 0.01, 0.99), 1.0 - vUv.y);
        vec4 c = texture2D(uMap, uv);
        float fade = pow(vUv.y, 1.55) * smoothstep(0.0, 0.14, vUv.x) * smoothstep(1.0, 0.86, vUv.x);
        gl_FragColor = vec4(c.rgb * 1.15, c.a * fade * uOpacity * 0.42);
      }
    `,
  });
  const reflMesh = new THREE.Mesh(new THREE.PlaneGeometry(panelW * 1.04, 1.35), reflMat);
  reflMesh.rotation.x = -Math.PI * 0.5;
  root.add(reflMesh);

  // Real 3D Colored PointLight projecting holographic bounce light onto the robot & wet road!
  const holoLight = new THREE.PointLight(0x34e8b8, 0.0, 5.8, 1.6);
  scene.add(holoLight);

  // ── 2. Mode C: Floating Behind-Shoulder Quote Depth Plane ──
  const quoteCanvas = document.createElement('canvas');
  quoteCanvas.width = 1024;
  quoteCanvas.height = 360;
  const quoteCtx = quoteCanvas.getContext('2d');
  const quoteTex = new THREE.CanvasTexture(quoteCanvas);
  quoteTex.colorSpace = THREE.SRGBColorSpace;

  const quoteMat = new THREE.MeshBasicMaterial({
    map: quoteTex,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
  });
  const quoteMesh = new THREE.Mesh(new THREE.PlaneGeometry(2.35, 0.82), quoteMat);
  root.add(quoteMesh);

  // ── 3. Mode A: Full-Screen Editorial Backdrop Plane (attached in world space facing camera) ──
  const edCanvas = document.createElement('canvas');
  edCanvas.width = 1080;
  edCanvas.height = 1920;
  const edCtx = edCanvas.getContext('2d');
  const edTex = new THREE.CanvasTexture(edCanvas);
  edTex.colorSpace = THREE.SRGBColorSpace;

  const edMat = new THREE.MeshBasicMaterial({
    map: edTex,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
    fog: false,
  });
  const edMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), edMat);
  root.add(edMesh);

  function update({ t, camera, state, plan }) {
    const mw = state.modeWeights || { editorial: 0, sky_stage: 1, ted_closeup: 0, holo_split: 0 };
    const cur = state.curShot || {};
    const shotDur = Math.max(0.25, (cur.end || 1) - (cur.start || 0));
    const shotProgress = clamp01((t - (cur.start || 0)) / shotDur);
    const relX = (state.st?.rx || 0) - (state.st?.cx || 0);

    // 1. Update Mode D Holographic Panel
    const holoW = clamp01(mw.holo_split || 0);
    const card = state.activeHoloCard;
    if (holoW > 0.005 && card) {
      holoGroup.visible = true;
      reflMesh.visible = true;
      const side = (card.side || 1) >= 0 ? 1 : -1;
      const accentCol = new THREE.Color(card.accent || '#34E8B8');

      drawHoloCardCanvas(holoCtx, holoCanvas.width, holoCanvas.height, card, t, shotProgress);
      holoTex.needsUpdate = true;

      // Elastic entrance scale & gentle living float
      const scaleIn = 0.88 + 0.12 * holoW;
      const floatY = Math.sin(t * 1.6) * 0.018;
      const px = relX + side * 0.38;
      const py = 2.02 + floatY;
      const pz = -0.25;

      holoGroup.position.set(px, py, pz);
      holoGroup.rotation.set(0.008 * Math.sin(t * 1.0), -side * 0.075, 0);
      holoGroup.scale.setScalar(scaleIn);

      panelMat.opacity = holoW;
      beamMat.uniforms.uColor.value.copy(accentCol);
      beamMat.uniforms.uOpacity.value = 0.0;

      // Ground reflection locked below panel on wet asphalt (subtle)
      reflMesh.position.set(px, 0.011, pz + 0.58);
      reflMesh.rotation.z = -side * 0.07;
      reflMat.uniforms.uTime.value = t;
      reflMat.uniforms.uOpacity.value = holoW * 0.45;

      // Subtle rim bounce light onto robot side
      holoLight.color.copy(accentCol);
      holoLight.position.set(px - side * 0.65, 1.25, pz + 0.55);
      holoLight.intensity = 1.2 * holoW;
    } else {
      holoGroup.visible = false;
      reflMesh.visible = false;
      holoLight.intensity = 0.0;
    }

    // 2. Update Mode C Floating Behind-Shoulder Quote (dynamically fit to camera frustum so text never clips!)
    const tedW = clamp01(mw.ted_closeup || 0);
    const showFloatingQuote = tedW > 0.02 && cur.floating_quote && !plan.has_sky_overlay;
    if (showFloatingQuote) {
      quoteMesh.visible = true;
      drawFloatingQuoteCanvas(quoteCtx, quoteCanvas.width, quoteCanvas.height, cur.floating_quote, t);
      quoteTex.needsUpdate = true;
      const qz = -0.62;
      const qDist = Math.max(1.5, camera.position.z - qz);
      const qVisH = 2.0 * Math.tan(THREE.MathUtils.degToRad(camera.fov * 0.5)) * qDist;
      const qVisW = qVisH * (camera.aspect || 9 / 16);
      const targetW = Math.min(2.25, qVisW * 0.92);
      const targetH = targetW * (quoteCanvas.height / quoteCanvas.width);
      quoteMesh.scale.set(targetW / 2.35, targetH / 0.82, 1);
      quoteMesh.position.set(relX, 2.22 + Math.sin(t * 1.4) * 0.018, qz);
      quoteMat.opacity = tedW * 0.95;
    } else {
      quoteMesh.visible = false;
      quoteMat.opacity = 0.0;
    }

    // 3. Update Mode A Full-Screen Editorial Backdrop (when no external editorial_asset overrides it)
    const edW = clamp01(mw.editorial || 0);
    const edCard = state.activeEditorialCard;
    if (edW > 0.005 && edCard && !cur.editorial_asset) {
      edMesh.visible = true;
      edCard._showPipRing = cur.pip_mode !== 'hidden';
      drawEditorialCanvas(edCtx, edCanvas.width, edCanvas.height, edCard, t, shotProgress);
      edTex.needsUpdate = true;

      // Place editorial backdrop behind the foreground PiP robot (`pipZ = 0.65`) with normal depth testing
      // so the opaque 3D robot cleanly sits INSIDE the glowing bottom-right circular PiP ring!
      const edZ = 0.10;
      const dist = Math.max(1.2, camera.position.z - edZ);
      const visH = 2.0 * Math.tan(THREE.MathUtils.degToRad(camera.fov * 0.5)) * dist;
      const visW = visH * camera.aspect;
      edMesh.scale.set(visW * 1.02, visH * 1.02, 1);
      edMesh.position.set(camera.position.x, camera.position.y, edZ);
      edMesh.lookAt(camera.position.x, camera.position.y, camera.position.z + 10);
      edMat.depthTest = true;
      edMat.depthWrite = false;
      edMesh.renderOrder = 0;
      edMat.opacity = edW;
    } else {
      edMesh.visible = false;
      edMat.opacity = 0.0;
    }
  }

  return { root, holoGroup, reflMesh, holoLight, update };
}
