/**
 * Real-Plate Hollywood VFX Stage Engine (`real_plate_world.js`) for VAgent's Three.js WebGL Engine.
 *
 * Replaces procedural CG backgrounds with 100% real-photography-grade backplates (or real filmed
 * empty plates) fused seamlessly with VAgent's 3D Ceramic-White IP Robot at ~30+ fps via:
 *   1. True 32-bit Blender-baked 360° HDRI PMREM IBL + AgX cinema tone mapping
 *   2. Exact camera-frustum-matched high-res photographic backplate with subtle 2.5D cinema parallax
 *      and linear-HDR highlight preservation (zero double-gamma washout under cinema.js AgX!)
 *   3. Plate-matched directional real-world lighting (e.g., Left 2400K vintage streetlamp casting
 *      live PCFSoftShadowMap shadows onto an invisible Shadow Catcher ground + Upper-Right silver
 *      full moon rim light!)
 *   4. Custom GLSL invisible Wet-Ground Contact & Specular Reflection Catcher right beneath the
 *      robot's boots (physically grounded contact occlusion + subtle asphalt-textured leg/core sheen!)
 *
 * Adding any new real-world stage (sunlit study, alpine observatory, rainy Tokyo street, sunset beach)
 * only requires dropping a photorealistic plate under `/assets/plates/` + adding a preset entry below.
 */
import * as THREE from '../node_modules/three/build/three.module.js';
import { loadBlenderHdriEnvironment } from './hdri_lighting.js';

export const REAL_PLATE_PRESETS = {
  midnight_road_real: {
    plateUrl: '/assets/plates/midnight_road_real.jpg',
    hdriUrl: '/assets/hdri/midnight_road.hdr',
    envIntensity: 0.92,
    envRotationY: Math.PI * 0.5,
    bgColor: 0x030712,
    // Left 2400K cast-iron streetlamp key casting shadow diagonally right-front across the damp asphalt
    keyColor: 0xffb358,
    keyIntensity: 2.35,
    keyPos: [-2.85, 3.85, -1.65],
    // Upper-right radiant full moon cool silver-blue rim sculpting the right helmet & shoulder
    rimColor: 0x9ac6ff,
    rimIntensity: 2.95,
    rimPos: [3.2, 5.2, -3.4],
    // Cool moonlit night sky zenith + dark warm damp-asphalt ground bounce
    hemiSky: 0x5d82ba,
    hemiGround: 0x1a1410,
    hemiIntensity: 0.56,
    warmFillColor: 0xffba66,
    warmFillIntensity: 0.42,
    warmFillPos: [-1.8, 0.9, 1.8],
    exposure: 1.04,
    // Wet-road reflection & shadow catcher tuning
    shadowOpacity: 0.62,
    wetReflectionGain: 0.34,
    wetTint: 0x8cc8ff,
    warmPoolTint: 0xffb866,
    plateScalePad: 1.10,
    plateLiftY: 0.0,
    plateHighlightBoost: 0.42,
  },
  lakeside_pier_real: {
    plateUrl: '/assets/plates/lakeside_pier_real.jpg',
    hdriUrl: '/assets/hdri/lakeside_golden.hdr',
    envIntensity: 0.54,
    envRotationY: Math.PI * 0.5,
    bgColor: 0x0c172c,
    // Low golden sunset behind lake (-Z) casting crisp forward shadow across cedar planks + warm rim!
    keyColor: 0xffc478,
    keyIntensity: 2.85,
    keyPos: [-1.45, 2.35, -4.4],
    // Intense golden-amber sunset horizon rim sculpting ceramic helmet, shoulders & legs (matching Cycles!)
    rimColor: 0xffa648,
    rimIntensity: 4.35,
    rimPos: [0.45, 1.75, -5.0],
    // Cool twilight sapphire front sky bounce + deep warm dark cedar under-bounce (strong 3D chiaroscuro!)
    hemiSky: 0x7b98c4,
    hemiGround: 0x1a100a,
    hemiIntensity: 0.34,
    // Subtle cool sky front-right sculpting fill (keeps ceramic front dimensional, NEVER flat washed white!)
    warmFillColor: 0x9ab6de,
    warmFillIntensity: 0.14,
    warmFillPos: [1.8, 1.9, 3.2],
    exposure: 0.96,
    shadowOpacity: 0.66,
    wetReflectionGain: 0.05,
    wetTint: 0xffc880,
    warmPoolTint: 0xffb866,
    plateScalePad: 1.06,
    plateLiftY: 0.0,
    plateHighlightBoost: 0.32,
    lakeLive: 1.0,
    shadowOffsetX: 0.14,
    shadowOffsetZ: 0.38,
    shadowRot: -0.18,
  },
};

export function isRealPlateTheme(theme) {
  const key = String(theme || '').toLowerCase();
  return key in REAL_PLATE_PRESETS || key === 'real_plate';
}

/**
 * Create a linear-HDR-compensated photographic backplate mesh that lives at far depth (-36m)
 * so gentle Steadicam breathing / slow dolly push-ins create authentic 2.5D cinema parallax
 * while preserving the exact moon/streetlamp brilliance through cinema.js's AgX pass!
 */
function createPhotographicPlateMesh(texture, preset, directOutput) {
  const outChunk = directOutput ? '#include <tonemapping_fragment>\n#include <colorspace_fragment>' : '';
  const mat = new THREE.ShaderMaterial({
    depthWrite: false,
    fog: false,
    uniforms: {
      uPlate: { value: texture },
      uHighlightBoost: { value: preset.plateHighlightBoost ?? 0.38 },
      uSkySafeDim: { value: 0.0 },
      uGain: { value: 1.08 },
      uTime: { value: 0.0 },
      uLakeLive: { value: preset.lakeLive ?? 0.0 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform sampler2D uPlate;
      uniform float uHighlightBoost;
      uniform float uSkySafeDim;
      uniform float uGain;
      uniform float uTime;
      uniform float uLakeLive;
      varying vec2 vUv;

      void main() {
        vec2 uv = vUv;
        float sunSparkle = 0.0;
        if (uLakeLive > 0.5) {
          // Live gentle alpine-lake mirror breeze strictly on open water (keeps pier, mountains & sky razor-sharp!)
          float waterBand = smoothstep(0.27, 0.36, uv.y) * smoothstep(0.505, 0.475, uv.y);
          // Exclude foreground centered cedar pier trapezoid (narrower at y=0.38, wider at bottom)
          float pierHalfW = mix(0.50, 0.28, clamp((uv.y - 0.18) / 0.22, 0.0, 1.0));
          float outsidePier = smoothstep(pierHalfW - 0.02, pierHalfW + 0.04, abs(uv.x - 0.5))
                            + smoothstep(0.365, 0.395, uv.y);
          float waterMask = waterBand * clamp(outsidePier, 0.0, 1.0);
          float depthScale = mix(1.0, 0.35, clamp((uv.y - 0.28) / 0.22, 0.0, 1.0));
          float w1 = sin(uv.y * 135.0 - uTime * 1.9 + uv.x * 16.0);
          float w2 = sin(uv.y * 210.0 + uTime * 1.35 - uv.x * 24.0);
          float dx = (w1 * 0.65 + w2 * 0.35) * 0.0011 * waterMask * depthScale;
          float dy = (w1 * 0.45 - w2 * 0.55) * 0.0005 * waterMask * depthScale;
          uv += vec2(dx, dy);
          // Whisper-soft shimmering golden sunset glints along the water reflection path
          float sunCol = exp(-pow((vUv.x - 0.50) / 0.075, 2.0));
          float glint = pow(max(0.0, 0.5 + 0.5 * sin(vUv.y * 190.0 - uTime * 2.4 + sin(vUv.x * 55.0 + uTime * 0.7))), 6.0);
          sunSparkle = sunCol * waterMask * glint * 0.22;
        }

        vec3 col = texture2D(uPlate, clamp(uv, 0.001, 0.999)).rgb;
        col += vec3(1.0, 0.78, 0.46) * sunSparkle;
        // Compensate gently for single-pass AgX highlight compression so bright full moon & sunset stay radiant!
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        float hi = smoothstep(0.32, 0.95, lum);
        col *= uGain * (1.0 + uHighlightBoost * hi * hi);

        // Optional subtle upper-sky contrast veil only when Manim sky cards are active
        float safeBand = smoothstep(0.56, 0.70, vUv.y) * smoothstep(0.96, 0.82, vUv.y);
        col *= (1.0 - clamp(uSkySafeDim, 0.0, 1.0) * 0.14 * safeBand);

        gl_FragColor = vec4(max(vec3(0.0), col), 1.0);
        ${outChunk}
      }
    `,
  });

  // Base 1x1 plane; exact frustum size is computed dynamically from camera FOV & aspect
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mat);
  mesh.renderOrder = -100;
  return { mesh, mat };
}

/**
 * Invisible Damp-Road Contact Occlusion & Shimmering Micro-Reflection Catcher at y = 0.002.
 * Works alongside Three.js's PCFSoftShadowMap ShadowMaterial to ground the robot's boots
 * into real cracked wet asphalt with realistic soft AO + damp vertical sheen!
 */
function createWetGroundCatcher(preset, directOutput) {
  const outChunk = directOutput ? '#include <tonemapping_fragment>\n#include <colorspace_fragment>' : '';
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    uniforms: {
      uRobotPos: { value: new THREE.Vector3(0, 0, 0) },
      uShowActor: { value: 1.0 },
      uMouth: { value: 0.0 },
      uWalk: { value: 0.0 },
      uPhase: { value: 0.0 },
      uWetGain: { value: preset.wetReflectionGain ?? 0.34 },
      uWetTint: { value: new THREE.Color(preset.wetTint ?? 0x8cc8ff) },
      uWarmTint: { value: new THREE.Color(preset.warmPoolTint ?? 0xffb866) },
      uShadowOffset: { value: new THREE.Vector2(preset.shadowOffsetX ?? 0.34, preset.shadowOffsetZ ?? 0.24) },
      uShadowRot: { value: preset.shadowRot ?? -0.42 },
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
      uniform vec3 uRobotPos;
      uniform float uShowActor;
      uniform float uMouth;
      uniform float uWalk;
      uniform float uPhase;
      uniform float uWetGain;
      uniform vec3 uWetTint;
      uniform vec3 uWarmTint;
      uniform vec2 uShadowOffset;
      uniform float uShadowRot;
      varying vec3 vWorldPos;

      float hash21(vec2 p) {
        p = fract(p * vec2(127.1, 311.7));
        p += dot(p, p + 34.53);
        return fract(p.x * p.y);
      }

      float vnoise(vec2 p) {
        vec2 i = floor(p);
        vec2 f = fract(p);
        vec2 u = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash21(i + vec2(0.0, 0.0)), hash21(i + vec2(1.0, 0.0)), u.x),
          mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
          u.y
        );
      }

      void main() {
        if (uShowActor < 0.5) discard;
        vec2 d = vWorldPos.xz - uRobotPos.xz;

        // 1. Directional grounded soft cast shadow aligned to preset key light!
        vec2 shCoord = vec2(d.x - uShadowOffset.x, d.y - uShadowOffset.y);
        float rotA = uShadowRot;
        vec2 shRot = vec2(
          shCoord.x * cos(rotA) - shCoord.y * sin(rotA),
          shCoord.x * sin(rotA) + shCoord.y * cos(rotA)
        );
        float castShadow = exp(-(shRot.x * shRot.x * 1.9 + shRot.y * shRot.y * 5.8)) * 0.56;

        // 2. Tight dual-boot contact ambient occlusion directly beneath left & right soles
        float stride = sin(uPhase * 3.14159265) * 0.14 * uWalk;
        float footL = exp(-(pow((d.x + 0.115) / 0.13, 2.0) + pow((d.y - stride) / 0.17, 2.0)));
        float footR = exp(-(pow((d.x - 0.115) / 0.13, 2.0) + pow((d.y + stride) / 0.17, 2.0)));
        float contactAO = clamp((footL + footR) * 0.78 + exp(-(d.x * d.x * 5.2 + d.y * d.y * 6.5)) * 0.34, 0.0, 0.84);

        // 3. Asphalt-grain-broken wet reflection of ceramic legs & glowing cyan chest core toward camera (+Z)
        float asphaltGrain = 0.55 + 0.45 * (vnoise(vWorldPos.xz * 24.0) * 0.6 + vnoise(vWorldPos.xz * 62.0) * 0.4);
        float legStreak = exp(-(pow(d.x / 0.26, 2.0) + pow((d.y - 0.42) / 0.48, 2.0))) * smoothstep(-0.02, 0.14, d.y);
        float coreGlow = exp(-(pow(d.x / 0.34, 2.0) + pow((d.y - 0.68) / 0.62, 2.0))) * smoothstep(0.02, 0.28, d.y);

        float darkAlpha = clamp(contactAO + castShadow * (1.0 - contactAO * 0.65), 0.0, 0.86);
        vec3 reflCol = (uWarmTint * 0.22 + vec3(0.42, 0.50, 0.64) * 0.36) * legStreak
                     + uWetTint * 0.42 * coreGlow * (0.85 + 0.25 * uMouth);
        reflCol *= uWetGain * asphaltGrain;
        float reflLum = max(reflCol.r, max(reflCol.g, reflCol.b));

        // Blend shadow darkening & subtle wet-asphalt reflection cleanly in single transparent pass
        vec3 outCol = reflCol / max(0.001, darkAlpha + reflLum);
        float outAlpha = clamp(darkAlpha + reflLum * 0.85, 0.0, 0.90);
        if (outAlpha < 0.004) discard;

        // Soft tint shadows toward deep cool night asphalt rather than dead flat neutral black
        vec3 shadowTint = vec3(0.004, 0.007, 0.014);
        vec3 finalRgb = mix(shadowTint, outCol, clamp(reflLum / max(0.001, darkAlpha + reflLum), 0.0, 1.0));
        gl_FragColor = vec4(finalRgb, outAlpha);
        ${outChunk}
      }
    `,
  });

  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), mat);
  mesh.rotation.x = -Math.PI * 0.5;
  mesh.position.set(0, 0.002, 0);
  mesh.renderOrder = 1;
  return { mesh, mat };
}

export function createRealPlateStage3D(scene, plan, renderer = null) {
  const themeKey = String((plan && plan.world_theme) || 'midnight_road_real').toLowerCase();
  const basePreset = REAL_PLATE_PRESETS[themeKey] || REAL_PLATE_PRESETS.midnight_road_real;
  const custom = (plan && plan.real_plate) || {};
  const preset = { ...basePreset, ...custom };
  const directOutput = plan.cinematic === false;

  const group = new THREE.Group();
  group.name = `VagentRealPlateStage3D_${themeKey}`;

  scene.background = new THREE.Color(preset.bgColor);
  scene.fog = null; // Real photograph already carries true atmospheric perspective!

  // 1. Invisible Three.js ShadowMaterial Catcher at y = 0 (receives live PCFSoftShadowMap from robot!)
  const shadowCatcherMat = new THREE.ShadowMaterial({
    color: 0x02040a,
    opacity: preset.shadowOpacity ?? 0.62,
  });
  const shadowFloor = new THREE.Mesh(new THREE.PlaneGeometry(24, 24), shadowCatcherMat);
  shadowFloor.rotation.x = -Math.PI * 0.5;
  shadowFloor.position.set(0, 0.001, 0);
  shadowFloor.receiveShadow = true;
  group.add(shadowFloor);

  // 2. Invisible Wet-Ground Contact AO + Damp Asphalt Reflection Catcher
  const wetCatcher = createWetGroundCatcher(preset, directOutput);
  group.add(wetCatcher.mesh);

  // 3. Async load high-resolution real photographic backplate + matched 360° Blender HDRI IBL!
  let plateObj = null;
  let plateTex = null;
  let hdriHandle = null;

  const ready = (async () => {
    const texLoader = new THREE.TextureLoader();
    const platePromise = new Promise((resolve, reject) => {
      texLoader.load(preset.plateUrl, resolve, undefined, reject);
    })
      .then((tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.minFilter = THREE.LinearMipmapLinearFilter;
        tex.magFilter = THREE.LinearFilter;
        tex.anisotropy = 8;
        plateTex = tex;
        plateObj = createPhotographicPlateMesh(tex, preset, directOutput);
        group.add(plateObj.mesh);
      })
      .catch((err) => {
        console.warn('[RealPlateStage] Failed to load backplate:', preset.plateUrl, err);
      });

    const hdriPromise =
      renderer && preset.hdriUrl
        ? loadBlenderHdriEnvironment(renderer, preset.hdriUrl, {
            setBackground: false,
            envIntensity: preset.envIntensity ?? 0.92,
          })
            .then((h) => {
              hdriHandle = h;
              if (h) {
                scene.environment = h.envMap;
                if ('environmentIntensity' in scene) scene.environmentIntensity = h.envIntensity;
                if (scene.environmentRotation) scene.environmentRotation.set(0, preset.envRotationY ?? Math.PI * 0.5, 0);
              }
            })
            .catch((err) => {
              console.warn('[RealPlateStage] Failed to load HDRI:', preset.hdriUrl, err);
            })
        : Promise.resolve();

    await Promise.all([platePromise, hdriPromise]);
  })();

  // Lock the real-world backplate cleanly behind the stage frustum at z = -34m
  // Sized exactly to match stage camera FOV + subtle 10% bleed so slow dolly/breathing feels like real 2.5D film!
  let plateFitted = false;
  function fitPlateToStage(isPortrait) {
    if (!plateObj || plateFitted) return;
    const plateZ = -34.0;
    const approxCamZ = isPortrait ? 14.2 : 8.5;
    const approxCamY = isPortrait ? 1.85 : 1.15;
    const dist = approxCamZ - plateZ;
    const halfFov = THREE.MathUtils.degToRad(34.0 * 0.5);
    const visH = 2.0 * Math.tan(halfFov) * dist;
    const aspect = (plan.width || 1080) / (plan.height || 1920);
    const imgAspect = plateTex?.image ? plateTex.image.width / plateTex.image.height : aspect;
    const pad = preset.plateScalePad ?? 1.10;
    let w = visH * aspect * pad;
    let h = visH * pad;
    if (w / h < imgAspect) {
      w = h * imgAspect;
    } else {
      h = w / imgAspect;
    }
    plateObj.mesh.scale.set(w, h, 1);
    plateObj.mesh.position.set(0, approxCamY + (preset.plateLiftY || 0), plateZ);
    plateFitted = true;
  }

  const isPortrait = (plan.height || 1920) > (plan.width || 1080);

  function update({
    t = 0,
    cx = 0,
    rx = 0,
    mouth = 0,
    worldState = null,
    showActor = true,
    lights = null,
    renderer: r = null,
    st = null,
  }) {
    fitPlateToStage(isPortrait);

    if (plateObj) {
      const skyDim = worldState && worldState.active ? Math.max(0, Math.min(1, worldState.skySafeDim || 0)) : 0.0;
      plateObj.mat.uniforms.uSkySafeDim.value = skyDim;
      plateObj.mat.uniforms.uTime.value = Number(t) || 0.0;
    }

    // Track robot's exact screen-space world X on the real road for grounded shadow & damp asphalt reflection!
    const relX = rx - cx;
    wetCatcher.mat.uniforms.uRobotPos.value.set(relX, 0, 0);
    wetCatcher.mat.uniforms.uShowActor.value = showActor ? 1.0 : 0.0;
    wetCatcher.mat.uniforms.uMouth.value = mouth;
    wetCatcher.mat.uniforms.uWalk.value = st ? st.walk || 0 : 0;
    wetCatcher.mat.uniforms.uPhase.value = st ? st.phase || 0 : 0;

    // Apply exact plate-matched real-world directional lighting (warm 2400K left streetlamp + cool right moon rim!)
    if (lights) {
      if (lights.hemi) {
        lights.hemi.color.setHex(preset.hemiSky);
        lights.hemi.groundColor.setHex(preset.hemiGround);
        lights.hemi.intensity = preset.hemiIntensity;
      }
      if (lights.keyLight) {
        lights.keyLight.color.setHex(preset.keyColor);
        lights.keyLight.intensity = preset.keyIntensity;
        lights.keyLight.position.set(preset.keyPos[0], preset.keyPos[1], preset.keyPos[2]);
      }
      if (lights.moonRim) {
        lights.moonRim.color.setHex(preset.rimColor);
        lights.moonRim.intensity = preset.rimIntensity;
        lights.moonRim.position.set(preset.rimPos[0], preset.rimPos[1], preset.rimPos[2]);
      }
      if (lights.warmFill) {
        lights.warmFill.color.setHex(preset.warmFillColor);
        lights.warmFill.intensity = preset.warmFillIntensity;
        lights.warmFill.position.set(preset.warmFillPos[0], preset.warmFillPos[1], preset.warmFillPos[2]);
      }
    }
    if (r) {
      r.toneMappingExposure = preset.exposure ?? 1.04;
    }
  }

  return {
    group,
    ready,
    theme: themeKey,
    captureLight() {
      // IBL already provided directly by the matched 360° Blender HDRI
    },
    update,
    dispose() {
      if (hdriHandle) hdriHandle.dispose();
      if (plateTex) plateTex.dispose();
    },
  };
}
