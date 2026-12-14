/**
 * Blender-Baked 360° HDRI IBL + AgX Filmic Tone Mapping module for VAgent Three.js Engine.
 *
 * Loads true 32-bit Radiance `.hdr` environment maps baked by
 * `blender_robot/bake_hdri_envs.py` under `/assets/hdri/` and converts them via
 * `THREE.PMREMGenerator` so the ceramic-white IP robot shell reflects authentic
 * physical sunset / blue-hour / morning sky light instead of synthetic box panels.
 */
import * as THREE from '../node_modules/three/build/three.module.js';
import { RGBELoader } from '../node_modules/three/examples/jsm/loaders/RGBELoader.js';

// Outdoor / natural-light themes automatically inherit Blender-baked 360° real-world HDRI IBL.
// Dark indoor/studio themes (quantum_vault, midnight_forest, editorial_studio, etc.) keep their
// high-contrast low-key studio panel IBL by default (can still opt in via `plan.hdri_env`).
export const THEME_HDRI_MAP = {
  lakeside_golden: '/assets/hdri/lakeside_golden.hdr',
  lakeside_cobalt: '/assets/hdri/lakeside_cobalt.hdr',
  lakeside_pier_real: '/assets/hdri/lakeside_golden.hdr',
  midnight_road_real: '/assets/hdri/midnight_road.hdr',
  zen_ink_pavilion: '/assets/hdri/lakeside_golden.hdr',
  warm_atelier: '/assets/hdri/lakeside_golden.hdr',
  cloud_observatory: '/assets/hdri/lakeside_golden.hdr',
  morning_metropolis: '/assets/hdri/alpine_morning.hdr',
  bio_horizon: '/assets/hdri/alpine_morning.hdr',
};

/**
 * Resolve which Blender-baked `.hdr` URL to use for a given speech_plan.
 * Supports explicit `plan.hdri_env` (name or path) or automatic mapping from `plan.world_theme`.
 * Pass `plan.hdri_env === 'none'` or `?hdri=0` to disable HDRI (e.g. for A/B comparison).
 */
export function resolveHdriUrl(plan, urlParams = null) {
  if (urlParams && urlParams.get('hdri') === '0') return null;
  const override = urlParams ? urlParams.get('hdri') : null;
  const raw = override || (plan && plan.hdri_env) || null;
  if (raw === 'none' || raw === 'off' || raw === 'false') return null;
  if (raw) {
    if (raw.startsWith('/') || raw.endsWith('.hdr')) {
      return raw.startsWith('/') ? raw : `/assets/hdri/${raw}`;
    }
    return THEME_HDRI_MAP[raw.toLowerCase()] || `/assets/hdri/${raw}.hdr`;
  }
  const theme = String((plan && plan.world_theme) || 'midnight_forest').toLowerCase();
  return THEME_HDRI_MAP[theme] || null;
}

/**
 * Configure cinema-grade AgX tone mapping (Three.js r155+ native) with optional A/B fallback.
 */
export function configureCinemaToneMapping(renderer, { mode = 'agx', exposure = 1.05 } = {}) {
  const m = String(mode || 'agx').toLowerCase();
  if (m === 'aces' || !('AgXToneMapping' in THREE)) {
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
  } else {
    renderer.toneMapping = THREE.AgXToneMapping;
  }
  renderer.toneMappingExposure = exposure;
}

/**
 * Load an equirectangular Radiance `.hdr` file and prefilter it via PMREMGenerator.
 * Returns `{ envMap, rawTexture, url }` or `null` on graceful fallback.
 */
export async function loadBlenderHdriEnvironment(renderer, hdrUrl, { setBackground = false, envIntensity = 1.0, bgIntensity = 1.0 } = {}) {
  if (!hdrUrl) return null;
  const loader = new RGBELoader();
  loader.setDataType(THREE.HalfFloatType);

  const rawTexture = await new Promise((resolve, reject) => {
    loader.load(hdrUrl, resolve, undefined, reject);
  });
  rawTexture.mapping = THREE.EquirectangularReflectionMapping;
  rawTexture.colorSpace = THREE.LinearSRGBColorSpace;
  rawTexture.minFilter = THREE.LinearFilter;
  rawTexture.magFilter = THREE.LinearFilter;

  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();
  const rt = pmrem.fromEquirectangular(rawTexture);
  pmrem.dispose();

  return {
    url: hdrUrl,
    envMap: rt.texture,
    rawTexture,
    envIntensity,
    bgIntensity,
    setBackground,
    dispose() {
      rt.dispose();
      rawTexture.dispose();
    },
  };
}
