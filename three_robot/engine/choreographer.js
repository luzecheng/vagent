import { expression, articulate, cameraBeat } from './performance.js';
import * as THREE from '../node_modules/three/build/three.module.js';

function clamp01(x) {
  return Math.max(0, Math.min(1, x));
}

function smoothstep(e0, e1, x) {
  const t = clamp01((x - e0) / Math.max(1e-6, e1 - e0));
  return t * t * (3 - 2 * t);
}

function smootherstep(e0, e1, x) {
  const u = clamp01((x - e0) / Math.max(1e-6, e1 - e0));
  return u * u * u * (u * (u * 6 - 15) + 10);
}

function evalCameraCurve(curve, u) {
  const c = clamp01(u);
  if (curve === 'linear') return c;
  if (curve === 'sine') return 0.5 - 0.5 * Math.cos(Math.PI * c);
  return c * c * c * (c * (c * 6 - 15) + 10);
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

const DEFAULT_WORLD_SEG = {
  start: 0,
  end: 9999,
  lighting_state: 'establish_cool',
  camera_rig: 'wide_establish',
  atmosphere: 0.9,
  depth_motion: 0.95,
  sky_safe_dim: 0.72,
  transition_s: 0.0,
};

function sampleWorldState(plan, t) {
  const hasTimeline = Array.isArray(plan?.world_timeline) && plan.world_timeline.length > 0;
  const timeline = hasTimeline ? plan.world_timeline : [DEFAULT_WORLD_SEG];
  const spec = plan?.world_spec || {};
  const camSpec = spec.camera || {};
  const lightSpec = spec.lighting || {};
  const curve = String(camSpec.curve || 'ease_in_out');

  let idx = 0;
  for (let i = 0; i < timeline.length; i++) {
    if (t >= Number(timeline[i].start || 0)) idx = i;
    else break;
  }
  const cur = timeline[idx] || DEFAULT_WORLD_SEG;
  const prev = idx > 0 ? timeline[idx - 1] : cur;
  const segStart = Number(cur.start || 0);
  const segEnd = Math.max(segStart + 0.1, Number(cur.end || (plan?.duration || 10)));
  const segDur = Math.max(0.1, segEnd - segStart);

  const rawTr = Number(cur.transition_s ?? lightSpec.transition_s ?? 1.35);
  const lightTr = Math.min(segDur * 0.85, Math.max(0.0, rawTr));
  const camTr = Math.min(segDur * 0.85, Math.max(0.0, Number(camSpec.transition_s ?? rawTr)));
  const pillarTr = Math.min(segDur * 0.90, Math.max(0.0, Number(lightSpec.pillar_smooth_s ?? rawTr)));

  const blend = (idx === 0 || lightTr <= 0.001) ? 1.0 : evalCameraCurve(curve, (t - segStart) / lightTr);
  const camBlend = (idx === 0 || camTr <= 0.001) ? 1.0 : evalCameraCurve(curve, (t - segStart) / camTr);
  const pillarBlend = (idx === 0 || pillarTr <= 0.001) ? 1.0 : evalCameraCurve(curve, (t - segStart) / pillarTr);

  const prevAtm = Number(prev.atmosphere ?? 0.9);
  const curAtm = Number(cur.atmosphere ?? 0.9);
  const prevDepth = Number(prev.depth_motion ?? 0.95);
  const curDepth = Number(cur.depth_motion ?? 0.95);
  const prevDim = Number(prev.sky_safe_dim ?? 0.72);
  const curDim = Number(cur.sky_safe_dim ?? 0.72);
  const totalDur = Math.max(0.5, Number(plan?.duration || 12.0));

  return {
    active: hasTimeline,
    prevLighting: String(prev.lighting_state || 'establish_cool'),
    curLighting: String(cur.lighting_state || 'establish_cool'),
    prevRig: String(prev.camera_rig || 'wide_establish'),
    curRig: String(cur.camera_rig || 'wide_establish'),
    curve,
    blend,
    camBlend,
    pillarBlend,
    atmosphere: lerp(prevAtm, curAtm, blend),
    depthMotion: lerp(prevDepth, curDepth, blend),
    skySafeDim: lerp(prevDim, curDim, blend),
    segElapsed: Math.max(0, t - segStart),
    segProgress: clamp01((t - segStart) / segDur),
    globalProgress: clamp01(t / totalDur),
  };
}

function evalCameraRigOffset(rig, t, segProgress, globalProgress, isPortrait, curve, breathAmp) {
  const s = isPortrait ? 1.0 : 0.75;
  const gPush = evalCameraCurve(curve, globalProgress);
  const segEased = evalCameraCurve(curve, segProgress);
  const breathY = Math.sin(t * 0.65) * breathAmp * s;
  const breathZ = Math.cos(t * 0.48) * breathAmp * 1.4 * s;
  // Smooth global slow dolly-in across the whole clip (avoids sudden step zooms between shots)
  const baseGlobalDz = lerp(0.32, -0.34, gPush) * s;

  switch (rig) {
    case 'orbit_drift': {
      const ph = t * 0.36;
      return {
        dx: Math.sin(ph) * 0.56 * s,
        dy: (0.03 + Math.sin(t * 0.28) * 0.04) * s + breathY,
        dz: baseGlobalDz + (-0.08 + Math.cos(ph) * 0.10) * s + breathZ,
        lookX: Math.sin(ph) * 0.08 * s,
        lookY: 0.02 * s,
      };
    }
    case 'dolly_focus': {
      return {
        dx: Math.sin(t * 0.28) * 0.14 * s,
        dy: lerp(0.01, -0.04, segEased) * s + breathY,
        dz: baseGlobalDz + lerp(0.02, -0.26, segEased) * s + breathZ,
        lookX: Math.sin(t * 0.28) * 0.03 * s,
        lookY: lerp(0.01, 0.05, segEased) * s,
      };
    }
    case 'low_hero': {
      return {
        dx: Math.sin(t * 0.26) * 0.16 * s,
        dy: lerp(-0.10, -0.18, segEased) * s + breathY,
        dz: baseGlobalDz + lerp(-0.08, -0.22, segEased) * s + breathZ,
        lookX: Math.sin(t * 0.26) * 0.04 * s,
        lookY: lerp(0.08, 0.14, segEased) * s,
      };
    }
    case 'wide_establish':
    default: {
      return {
        dx: Math.sin(t * 0.24) * 0.12 * s,
        dy: lerp(0.08, 0.02, segEased) * s + breathY,
        dz: baseGlobalDz + lerp(0.20, 0.02, segEased) * s + breathZ,
        lookX: 0.0,
        lookY: lerp(0.03, 0.01, segEased) * s,
      };
    }
  }
}

function sampleSpeech(plan, t) {
  const frames = plan.frames;
  if (!frames || frames.length === 0) {
    return { rms: 0, mouth: 0, speaking: 0, onset: 0, bands: [0, 0, 0, 0, 0, 0, 0] };
  }
  const f = Math.max(0, Math.min(frames.length - 1, t * plan.fps));
  const i0 = Math.floor(f);
  const i1 = Math.min(frames.length - 1, i0 + 1);
  const k = f - i0;
  const a = frames[i0];
  const b = frames[i1];
  return {
    rms: lerp(a.rms, b.rms, k),
    mouth: lerp(a.mouth, b.mouth, k),
    speaking: lerp(a.speaking, b.speaking, k),
    onset: lerp(a.onset, b.onset, k),
    bands: a.bands.map((v, idx) => lerp(v, b.bands[idx], k)),
  };
}

function sampleStageTrack(plan, t) {
  const track = plan.stage_track;
  if (!track || track.length === 0) {
    return { rx: 0, cx: 0, phase: 0, walk: 0, prof: 0, dir: 1, ent: 0 };
  }
  const f = Math.max(0, Math.min(track.length - 1, t * plan.fps));
  const i0 = Math.floor(f);
  const i1 = Math.min(track.length - 1, i0 + 1);
  const k = f - i0;
  const a = track[i0];
  const b = track[i1];
  const phase = Math.abs(b.phase - a.phase) > 0.6 ? a.phase : lerp(a.phase, b.phase, k);
  return {
    rx: lerp(a.rx, b.rx, k),
    cx: lerp(a.cx, b.cx, k),
    phase,
    walk: lerp(a.walk, b.walk, k),
    prof: lerp(a.prof ?? a.walk ?? 0, b.prof ?? b.walk ?? 0, k),
    dir: k < 0.5 ? a.dir : b.dir,
    ent: lerp(a.ent, b.ent, k),
  };
}

function computeBlink(plan, t) {
  let b = 0;
  for (const bt of plan.blinks || []) {
    const d = Math.abs(t - bt);
    if (d < 0.095) {
      b = Math.max(b, Math.cos((d / 0.095) * Math.PI * 0.5) ** 1.4);
    }
  }
  return b;
}

function computePeakPulse(plan, t) {
  let p = 0;
  for (const pk of plan.emphasis_peaks || []) {
    const d = (t - pk.t) / 0.34;
    if (Math.abs(d) < 3.0) {
      p = Math.max(p, Math.exp(-d * d) * (pk.strength || 0.8));
    }
  }
  return p;
}

/**
 * Biomechanical 8-Keyframe Human Walk Cycle (Contact -> Down -> Passing -> Up -> mirror).
 * `stepPhase` advances by 1.0 per step (2.0 = full 2-step cycle).
 * Three.js leg coords: hipX < 0 swings thigh forward (+Z), kneeX > 0 bends shin backward (-Z),
 * ankleX < 0 lifts toes upward.
 */
const GAIT_HALF = [
  // 0.00 Contact: Left heel strike front, Right toe push-off behind
  { lHip: -0.34, lKnee: 0.06, lAnkle: -0.14, rHip: 0.28, rKnee: 0.16, rAnkle: 0.24, hipY: -0.010, hipYaw: 0.08, hipRoll: -0.022, armSwing: 0.28 },
  // 0.25 Down: Body weight settles onto flat Left stance foot, Right leg lifts behind
  { lHip: -0.20, lKnee: 0.20, lAnkle: 0.02,  rHip: 0.16, rKnee: 0.54, rAnkle: 0.28, hipY: -0.028, hipYaw: 0.05, hipRoll: -0.032, armSwing: 0.18 },
  // 0.50 Passing: Left stance leg straight under hip, Right knee swings cleanly forward
  { lHip: 0.02,  lKnee: 0.05, lAnkle: -0.02, rHip: -0.16, rKnee: 0.68, rAnkle: -0.04, hipY: 0.016,  hipYaw: 0.00, hipRoll: -0.012, armSwing: 0.00 },
  // 0.75 Up/Reach: Left pushes off ground, Right shin extends forward for next contact
  { lHip: 0.20,  lKnee: 0.08, lAnkle: 0.16,  rHip: -0.35, rKnee: 0.14, rAnkle: -0.15, hipY: 0.012,  hipYaw: -0.05, hipRoll: 0.012, armSwing: -0.18 },
];

const GAIT_CYCLE = [
  ...GAIT_HALF,
  ...GAIT_HALF.map((k) => ({
    lHip: k.rHip,
    lKnee: k.rKnee,
    lAnkle: k.rAnkle,
    rHip: k.lHip,
    rKnee: k.lKnee,
    rAnkle: k.lAnkle,
    hipY: k.hipY,
    hipYaw: -k.hipYaw,
    hipRoll: -k.hipRoll,
    armSwing: -k.armSwing,
  })),
];

function evalHumanGait(stepPhase) {
  const n = GAIT_CYCLE.length; // 8 keyframes cover 2.0 steps
  const cyc = (((stepPhase % 2.0) + 2.0) % 2.0) * 4.0; // 0..8
  const i0 = Math.floor(cyc) % n;
  const i1 = (i0 + 1) % n;
  const u = cyc - Math.floor(cyc);
  // Smooth cosine ease between biomechanic poses
  const k = 0.5 - 0.5 * Math.cos(u * Math.PI);
  const a = GAIT_CYCLE[i0];
  const b = GAIT_CYCLE[i1];
  return {
    lHip: lerp(a.lHip, b.lHip, k),
    lKnee: lerp(a.lKnee, b.lKnee, k),
    lAnkle: lerp(a.lAnkle, b.lAnkle, k),
    rHip: lerp(a.rHip, b.rHip, k),
    rKnee: lerp(a.rKnee, b.rKnee, k),
    rAnkle: lerp(a.rAnkle, b.rAnkle, k),
    hipY: lerp(a.hipY, b.hipY, k),
    hipYaw: lerp(a.hipYaw, b.hipYaw, k),
    hipRoll: lerp(a.hipRoll, b.hipRoll, k),
    armSwing: lerp(a.armSwing, b.armSwing, k),
  };
}

/**
 * Evaluate one of 6 expressive 3D storytelling archetypes into normalized upper-body angles.
 */
function evalArchetype(arch, t, sp, peak, handSide) {
  const beatWave = Math.sin(t * 3.6) * 0.068 * sp.speaking + sp.onset * 0.10 + peak * 0.13;
  const subWave = Math.sin(t * 2.9 + 1.3) * 0.048 * sp.speaking + sp.onset * 0.05;

  const pose = {
    bodyYaw: 0.12,
    spineX: 0.025,
    spineZ: 0.0,
    headX: 0.0,
    headY: 0.0,
    headZ: 0.0,
    gazeX: 0.0,
    gazeY: 0.0,
    warmth: 0.0,
    rShX: -0.46, rShY: 0.12, rShZ: -0.14, rElbX: -1.05, rElbY: 0.20, rWristX: -0.18, rFing: -0.22,
    lShX: -0.22, lShY: -0.08, lShZ: 0.12, lElbX: -0.52, lElbY: -0.12, lWristX: -0.15, lFing: -0.30,
  };

  if (arch === 'hook_direct') {
    const domR = handSide < 0 ? 1.0 : 0.35;
    const domL = handSide > 0 ? 1.0 : 0.35;
    pose.bodyYaw = handSide < 0 ? 0.14 : -0.14;
    pose.headZ = Math.sin(t * 1.4) * 0.042 * sp.speaking;
    pose.rShX = -0.52 - 0.28 * domR * (0.4 + 0.6 * peak) - beatWave * domR;
    pose.rShZ = -0.15 - 0.10 * domR * peak;
    pose.rElbX = -1.16 + 0.18 * domR * peak;
    pose.lShX = -0.32 - 0.32 * domL * (0.4 + 0.6 * peak) - subWave * domL;
    pose.lShZ = 0.14 + 0.10 * domL * peak;
    pose.lElbX = -0.78 - 0.26 * domL + 0.16 * domL * peak;
  } else if (arch === 'empathy_shrug') {
    pose.bodyYaw = 0.06;
    pose.spineX = 0.05;
    pose.spineZ = 0.028;
    pose.headZ = 0.11 + 0.038 * peak;
    pose.gazeY = -0.05;
    pose.rShX = -0.74 - 0.20 * peak - beatWave * 0.7;
    pose.rShY = 0.26;
    pose.rShZ = -0.26 - 0.10 * peak;
    pose.rElbX = -1.22 + 0.14 * peak;
    pose.rElbY = 0.36;
    pose.rWristX = -0.24;
    pose.lShX = -0.72 - 0.18 * peak - subWave * 0.7;
    pose.lShY = -0.24;
    pose.lShZ = 0.24 + 0.10 * peak;
    pose.lElbX = -1.20 + 0.14 * peak;
    pose.lElbY = -0.34;
    pose.lWristX = -0.22;
    pose.rFing = -0.08;
    pose.lFing = -0.08;
  } else if (arch === 'enumerate_123') {
    const alt = Math.sin(t * 2.0);
    const rActive = clamp01(0.5 + 0.5 * alt);
    const lActive = 1.0 - rActive;
    pose.bodyYaw = lerp(-0.10, 0.10, rActive);
    pose.headZ = lerp(-0.045, 0.045, rActive) * sp.speaking;
    pose.rShX = -0.44 - 0.40 * rActive - 0.16 * peak * rActive - beatWave * 0.6;
    pose.rShZ = -0.14 - 0.14 * rActive;
    pose.rElbX = -1.02 - 0.22 * rActive + 0.20 * peak * rActive;
    pose.lShX = -0.44 - 0.40 * lActive - 0.16 * peak * lActive - subWave * 0.6;
    pose.lShZ = 0.14 + 0.14 * lActive;
    pose.lElbX = -1.02 - 0.22 * lActive + 0.20 * peak * lActive;
  } else if (arch === 'present_sky') {
    const lookCycle = 0.5 + 0.5 * Math.sin(t * 1.4 - 0.4);
    const lookUp = smoothstep(0.22, 0.78, lookCycle);
    const useRight = handSide <= 0;

    pose.bodyYaw = useRight ? -0.16 : 0.16;
    pose.spineX = -0.028;
    pose.headX = -0.28 * lookUp;
    pose.headY = (useRight ? 0.10 : -0.10) * lookUp;
    pose.headZ = (useRight ? -0.045 : 0.045) * lookUp;
    pose.gazeY = 0.56 * lookUp;
    pose.gazeX = (useRight ? -0.12 : 0.12) * lookUp;
    pose.warmth = 0.45;

    if (useRight) {
      pose.rShX = -1.44 - 0.20 * peak - beatWave * 0.5;
      pose.rShY = -0.14;
      pose.rShZ = -0.36 - 0.08 * peak;
      pose.rElbX = -0.68 + 0.14 * peak;
      pose.rElbY = -0.18;
      pose.rWristX = -0.32;
      pose.rFing = -0.04;
      pose.lShX = -0.28 - subWave * 0.5;
      pose.lShZ = 0.16;
      pose.lElbX = -0.66;
    } else {
      pose.lShX = -1.44 - 0.20 * peak - beatWave * 0.5;
      pose.lShY = 0.14;
      pose.lShZ = 0.36 + 0.08 * peak;
      pose.lElbX = -0.68 + 0.14 * peak;
      pose.lElbY = 0.18;
      pose.lWristX = -0.32;
      pose.lFing = -0.04;
      pose.rShX = -0.28 - subWave * 0.5;
      pose.rShZ = -0.16;
      pose.rElbX = -0.66;
    }
  } else if (arch === 'chest_sincere') {
    pose.bodyYaw = 0.08;
    pose.spineX = 0.04;
    pose.headZ = 0.045 * Math.sin(t * 1.1);
    pose.warmth = 0.72;
    pose.lShX = -0.92 - 0.16 * peak - subWave * 0.4;
    pose.lShY = 0.34;
    pose.lShZ = 0.04;
    pose.lElbX = -1.46 - 0.14 * peak;
    pose.lElbY = 0.26;
    pose.rShX = -0.48 - 0.18 * peak - beatWave * 0.6;
    pose.rShZ = -0.18 - 0.08 * peak;
    pose.rElbX = -0.96 + 0.16 * peak;
  } else if (arch === 'confident_closer') {
    pose.bodyYaw = 0.04;
    pose.spineX = 0.032;
    pose.headZ = 0.032 * Math.sin(t * 1.15);
    pose.warmth = 0.95;
    pose.rShX = -0.66 - 0.20 * peak - beatWave * 0.6;
    pose.rShY = 0.22;
    pose.rShZ = -0.26 - 0.08 * peak;
    pose.rElbX = -0.98 + 0.18 * peak;
    pose.rElbY = 0.24;
    pose.rFing = -0.06;
    pose.lShX = -0.64 - 0.18 * peak - subWave * 0.6;
    pose.lShY = -0.22;
    pose.lShZ = 0.26 + 0.08 * peak;
    pose.lElbX = -0.96 + 0.18 * peak;
    pose.lElbY = -0.24;
    pose.lFing = -0.06;
  }
  return pose;
}

function blendPoses(a, b, k) {
  const out = {};
  for (const key of Object.keys(a)) out[key] = lerp(a[key], b[key], k);
  return out;
}

function findShotWindow(shots, t) {
  let idx = 0;
  for (let i = 0; i < shots.length; i++) {
    if (t >= shots[i].start) idx = i;
  }
  const cur = shots[idx];
  const prev = idx > 0 ? shots[idx - 1] : cur;
  const blendDur = 0.52;
  const mix = idx > 0 ? smoothstep(cur.start, cur.start + blendDur, t) : 1.0;
  return { cur, prev, mix, idx };
}

/**
 * Evaluate active subtitle/keyframe semantic gesture & gaze anchors (`plan.semantic_cues`):
 *   - `compare_ab`: left hand cups low (option A) -> right hand lifts higher (option B) with gaze shift
 *   - `think_temple`: right index finger taps temple + curious head tilt + asymmetric Pixar brows
 *   - `sky_guide`: looks up at Manim sky animation -> turns back to audience -> warm 2-beat confirmation nod
 *   - `count_steps`: crisp alternating open-hand enumeration
 *   - `heart_sincere`: left hand over glowing heart core + warm open right hand
 */
function evalSemanticCue(plan, t, sp, peak) {
  const cues = plan.semantic_cues || [];
  let active = null;
  let weight = 0.0;
  for (const c of cues) {
    if (t >= c.t_start - 0.12 && t <= c.t_end + 0.16) {
      const att = smoothstep(c.t_start - 0.08, c.t_start + 0.28, t);
      const rel = 1.0 - smoothstep(c.t_end - 0.30, c.t_end + 0.14, t);
      const w = att * rel * (c.strength || 0.9);
      if (w > weight) {
        weight = w;
        active = c;
      }
    }
  }
  if (!active || weight <= 0.01) return null;

  const dur = Math.max(0.4, active.t_end - active.t_start);
  const u = clamp01((t - active.t_start) / dur);
  const out = {
    weight,
    kind: active.kind,
    pose: {},
    rIndexPoint: 0.0,
    lIndexPoint: 0.0,
    browRaiseL: 0.0,
    browRaiseR: 0.0,
    moodOverride: null,
  };

  if (active.kind === 'compare_ab') {
    // Phase 1: Left hand cups forward (option A); Phase 2: Right hand rises noticeably higher (option B)
    const phaseA = smoothstep(0.0, 0.30, u);
    const phaseB = smoothstep(0.38, 0.68, u);
    const backToCam = smoothstep(0.76, 0.94, u);
    const liftPulse = Math.sin(t * 4.2) * 0.04 * sp.speaking;

    out.pose = {
      bodyYaw: lerp(0.14, -0.14, phaseB) * (1.0 - backToCam * 0.6),
      spineX: 0.03,
      spineZ: lerp(-0.03, 0.035, phaseB),
      headX: 0.04 * backToCam * Math.sin(u * Math.PI * 3.0),
      headY: lerp(-0.14 * phaseA, 0.15 * phaseB, phaseB) * (1.0 - backToCam),
      headZ: lerp(-0.05, 0.06, phaseB) * (1.0 - backToCam * 0.5),
      gazeX: lerp(0.30 * phaseA, -0.32 * phaseB, phaseB) * (1.0 - backToCam),
      gazeY: 0.10 * phaseB,
      warmth: 0.32,
      // Left hand holds palm-up option A at chest/waist level
      lShX: -0.78 * phaseA - 0.12 - liftPulse * 0.5,
      lShY: -0.22,
      lShZ: 0.28 * phaseA + 0.08,
      lElbX: -1.08 * phaseA - 0.22,
      lElbY: -0.34,
      lWristX: 0.24,
      lFing: -0.06,
      // Right hand elevates higher for option B contrast
      rShX: lerp(-0.42, -1.32, phaseB) - liftPulse,
      rShY: 0.24,
      rShZ: lerp(-0.14, -0.34, phaseB),
      rElbX: lerp(-0.88, -0.78, phaseB) + 0.10 * peak,
      rElbY: 0.32,
      rWristX: 0.22,
      rFing: -0.04,
    };
    out.browRaiseR = 0.38 * phaseB;
    out.browRaiseL = 0.22 * phaseA;
  } else if (active.kind === 'think_temple') {
    // Classic curious "ask yourself": right index finger gracefully taps near right temple + asymmetric brows!
    const tap = Math.sin(t * 7.2) * 0.045;
    out.pose = {
      bodyYaw: -0.10,
      spineX: 0.035,
      spineZ: 0.045,
      headX: -0.04,
      headY: -0.07,
      headZ: 0.15 + 0.02 * Math.sin(t * 2.2),
      gazeX: -0.18 * (1.0 - smoothstep(0.60, 0.88, u)),
      gazeY: 0.22 * (1.0 - smoothstep(0.60, 0.88, u)),
      warmth: 0.20,
      // Right hand lifts cleanly up beside the right temple with index finger extended!
      rShX: -1.74 + tap,
      rShY: -0.24,
      rShZ: -0.16,
      rElbX: -1.78 - tap * 0.8,
      rElbY: -0.18,
      rWristX: -0.16,
      rFing: -1.15, // curl middle/ring/pinky softly while indexFinger stays straight!
      // Left arm relaxed resting across waist
      lShX: -0.34,
      lShY: 0.18,
      lShZ: 0.14,
      lElbX: -0.95,
      lElbY: 0.16,
      lWristX: -0.12,
      lFing: -0.28,
    };
    out.rIndexPoint = 1.0;
    out.browRaiseR = 0.78;
    out.browRaiseL = -0.22;
    out.moodOverride = 'think';
  } else if (active.kind === 'sky_guide') {
    // 3-Phase Cinematic Eye-Guidance:
    //   Phase 1 (0.00..0.55): Look up at Manim sky animation + gesture gently upward
    //   Phase 2 (0.55..0.72): Smoothly return eye contact to audience
    //   Phase 3 (0.66..1.00): Warm 2-beat confirmation nod with eye-smile!
    const lookUp = smoothstep(0.0, 0.20, u) * (1.0 - smoothstep(0.44, 0.64, u));
    const nodWin = smoothstep(0.60, 0.70, u) * (1.0 - smoothstep(0.90, 1.0, u));
    const nodWave = Math.max(0, Math.sin(((u - 0.60) / 0.36) * Math.PI * 2.0));
    const nodPitch = nodWin * nodWave * 0.21;
    const useRight = (active.side || -1) <= 0;

    out.pose = {
      bodyYaw: (useRight ? -0.12 : 0.12) * lookUp,
      spineX: -0.03 * lookUp + 0.025 * nodWin,
      spineZ: (useRight ? -0.03 : 0.03) * lookUp,
      headX: -0.34 * lookUp + nodPitch,
      headY: (useRight ? 0.10 : -0.10) * lookUp,
      headZ: (useRight ? -0.05 : 0.05) * lookUp,
      gazeX: (useRight ? -0.12 : 0.12) * lookUp,
      gazeY: 0.68 * lookUp,
      warmth: lerp(0.35, 0.85, nodWin),
    };
    if (useRight) {
      out.pose.rShX = lerp(-0.56, -1.66, lookUp);
      out.pose.rShY = -0.14 * lookUp;
      out.pose.rShZ = lerp(-0.18, -0.38, lookUp);
      out.pose.rElbX = lerp(-0.98, -0.56, lookUp);
      out.pose.rElbY = -0.14 * lookUp;
      out.pose.rWristX = -0.26 * lookUp;
      out.pose.rFing = lerp(-0.18, -0.82, lookUp);
      out.rIndexPoint = lookUp * 0.90;
    } else {
      out.pose.lShX = lerp(-0.56, -1.66, lookUp);
      out.pose.lShY = 0.14 * lookUp;
      out.pose.lShZ = lerp(0.18, 0.38, lookUp);
      out.pose.lElbX = lerp(-0.98, -0.56, lookUp);
      out.pose.lElbY = 0.14 * lookUp;
      out.pose.lWristX = -0.26 * lookUp;
      out.pose.lFing = lerp(-0.18, -0.82, lookUp);
      out.lIndexPoint = lookUp * 0.90;
    }
    out.browRaiseL = 0.48 * lookUp + 0.25 * nodWin;
    out.browRaiseR = 0.48 * lookUp + 0.25 * nodWin;
    if (nodWin > 0.38) out.moodOverride = 'happy';
  } else if (active.kind === 'count_steps') {
    const beat = 0.5 + 0.5 * Math.sin(t * 2.8);
    out.pose = {
      bodyYaw: lerp(-0.09, 0.09, beat),
      rShX: -0.62 - 0.38 * beat - 0.12 * peak,
      rShZ: -0.18 - 0.12 * beat,
      rElbX: -1.10 + 0.18 * peak,
      rFing: -0.75,
      lShX: -0.62 - 0.38 * (1 - beat) - 0.12 * peak,
      lShZ: 0.18 + 0.12 * (1 - beat),
      lElbX: -1.10 + 0.18 * peak,
      lFing: -0.10,
      warmth: 0.30,
    };
    out.rIndexPoint = beat * 0.85;
  } else if (active.kind === 'heart_sincere') {
    out.pose = {
      bodyYaw: 0.08,
      spineX: 0.045,
      headZ: 0.06 * Math.sin(t * 1.2),
      warmth: 0.90,
      lShX: -0.96,
      lShY: 0.38,
      lShZ: 0.04,
      lElbX: -1.48,
      lElbY: 0.28,
      lFing: -0.10,
      rShX: -0.58 - 0.15 * peak,
      rShY: 0.22,
      rShZ: -0.24,
      rElbX: -0.96 + 0.14 * peak,
      rFing: -0.06,
    };
    out.moodOverride = 'happy';
  }
  return out;
}

/**
 * Apply unified Always-Forward Road Walk + Zero-Twist Choreography + Semantic Precision Gestures:
 * - Walks naturally forward along the road looking straight ahead (ZERO awkward neck-twist!).
 * - On arriving at each speaking stop mark, pivots the whole body smoothly to face the audience.
 * - Layers subtitle/keyframe semantic gestures (`compare_ab`, `think_temple`, `sky_guide`, etc.)
 *   with expressive Pixar eyebrows, articulated index finger, and springy crown antenna bounce!
 */
export function applyEpisodeChoreography({ t, plan, robotObj, camera, lights, showActor = true }) {
  const sp = sampleSpeech(plan, t);
  const peak = computePeakPulse(plan, t);
  const st = sampleStageTrack(plan, t);
  const { rig, visorFace, fx } = robotObj;
  const { cur, prev, mix } = findShotWindow(plan.shots, t);

  const pPrev = evalArchetype(prev.archetype, t, sp, peak, prev.hand_side || -1);
  const pCur = evalArchetype(cur.archetype, t, sp, peak, cur.hand_side || -1);
  const pose = blendPoses(pPrev, pCur, mix);



  const walk = st.walk;
  const prof = st.prof; // 1.0 = clean forward road walk; 0.0 = turned to face audience standing & talking
  const gait = evalHumanGait(st.phase);

  // 4-Mode Director Layout Weights (`editorial` | `sky_stage` | `ted_closeup` | `holo_split`)
  const standFactor = 1.0 - smoothstep(0.05, 0.45, prof);
  const prevMode = prev.layout_mode || (prev.framing === 'medium' || prev.framing === 'closeup' ? 'ted_closeup' : 'sky_stage');
  const curMode = cur.layout_mode || (cur.framing === 'medium' || cur.framing === 'closeup' ? 'ted_closeup' : 'sky_stage');
  const modeWeights = { editorial: 0, sky_stage: 0, ted_closeup: 0, holo_split: 0 };
  if (modeWeights[prevMode] !== undefined) modeWeights[prevMode] += (1.0 - mix);
  if (modeWeights[curMode] !== undefined) modeWeights[curMode] += mix;
  // While walking along the road, smoothly keep classic stage framing so foot-ground parallax stays 1:1
  const holoW = modeWeights.holo_split * standFactor;
  const tedW = modeWeights.ted_closeup * standFactor;
  const edW = modeWeights.editorial;
  modeWeights.holo_split = holoW;
  modeWeights.ted_closeup = tedW;
  modeWeights.sky_stage = clamp01(1.0 - holoW - tedW - edW);

  const activeHoloCard = cur.holo_card || prev.holo_card || null;
  const activeEditorialCard = cur.editorial_card || prev.editorial_card || null;
  const holoSide = activeHoloCard && (activeHoloCard.side || 1) < 0 ? -1 : 1;

  // In Mode D (`holo_split`), robot glances naturally between audience & adjacent 3D holo panel
  if (holoW > 0.01) {
    const glance = smoothstep(0.28, 0.72, 0.5 + 0.5 * Math.sin(t * 1.15 - 0.5)) * holoW;
    pose.bodyYaw = lerp(pose.bodyYaw, holoSide * 0.22, holoW * 0.75);
    pose.headY = lerp(pose.headY, holoSide * 0.22 * glance, holoW);
    pose.gazeX = lerp(pose.gazeX, -holoSide * 0.34 * glance, holoW);
    pose.gazeY = lerp(pose.gazeY, 0.14 * glance, holoW);
    // Presenting arm gestures gently toward the 3D holographic panel
    if (holoSide > 0) {
      pose.lShX = lerp(pose.lShX, -0.92 - 0.10 * peak, holoW * 0.65);
      pose.lShZ = lerp(pose.lShZ, 0.30, holoW * 0.65);
      pose.lElbX = lerp(pose.lElbX, -0.82, holoW * 0.65);
    } else {
      pose.rShX = lerp(pose.rShX, -0.92 - 0.10 * peak, holoW * 0.65);
      pose.rShZ = lerp(pose.rShZ, -0.30, holoW * 0.65);
      pose.rElbX = lerp(pose.rElbX, -0.82, holoW * 0.65);
    }
  }

  // Layer semantic precision gestures & gaze smoothly whenever standing & facing audience
  const sem = evalSemanticCue(plan, t, sp, peak);
  const semW = sem ? sem.weight * (1.0 - smoothstep(0.02, 0.35, prof)) : 0.0;
  if (sem && semW > 0.005) {
    for (const [k, val] of Object.entries(sem.pose)) {
      if (typeof pose[k] === 'number' && typeof val === 'number') {
        pose[k] = lerp(pose[k], val, semW);
      }
    }
  }

  const face = cur.performance && expression(cur, t, sp, standFactor*(1-edW)*(1-holoW), semW);
  const breath = face ? face.breath : Math.sin(t * 2.05);
  const contrapposto = face ? face.shift : Math.sin(t * 0.62);
  if (face) {
    pose.gazeX += face.x;
    pose.gazeY += face.y;
    pose.headZ += face.tilt;
    pose.headX += face.nod;
    pose.spineZ -= .038*contrapposto*(1-prof);
  }

  // Robot screen-relative world offset: exact `rx - cx` locks boots 1:1 with the 3D road!
  const relX = st.rx - st.cx;
  const standShiftX = contrapposto * 0.020 * (1.0 - prof);

  // Clean zero-twist Pixar orientation:
  // - Whenever walking (`prof > 0`, including opening walk-in): body & head face naturally forward
  //   along the road (~80° clean profile, ZERO awkward owl-neck twist!).
  // - Upon stopping (`prof -> 0`): smoothly pivots whole body to face the camera and talk!
  const walkYaw = st.dir * 1.40;
  const standYaw = pose.bodyYaw + contrapposto * 0.032;
  const rootYaw = lerp(standYaw, walkYaw, prof);

  // 1. Root & Hips
  const holoRobotShiftX = -holoSide * 0.56 * holoW;
  const hideForEditorial = edW > 0.5 && cur.pip_mode === 'hidden';
  robotObj.root.visible = !hideForEditorial;
  robotObj.root.position.set(relX + standShiftX + holoRobotShiftX, 0, 0);
  robotObj.root.rotation.y = rootYaw;
  robotObj.root.scale.setScalar(1.0);

  const baseHipY = rig.hipsBaseY ?? 0.85;
  rig.hips.position.y = baseHipY + breath * 0.006 * (1.0 - walk) + gait.hipY * 1.15 * walk;
  rig.hips.rotation.y = gait.hipYaw * walk;
  rig.hips.rotation.z = contrapposto * 0.024 * (1.0 - prof) + gait.hipRoll * walk;

  // Spine & chest: natural slight forward lean while strolling, expressive stance when talking
  rig.spine.rotation.set(
    lerp(pose.spineX + breath * 0.014, 0.06 + breath * 0.01, prof),
    lerp(-standYaw * 0.24, -gait.hipYaw * 0.68 * walk, prof),
    lerp(pose.spineZ - contrapposto * 0.020, 0.0, prof)
  );
  rig.chest.rotation.set(
    lerp(breath * 0.015 + sp.onset * 0.016, 0.016, prof),
    lerp(0.025 * (pose.bodyYaw < 0 ? 1 : -1), -gait.hipYaw * 0.28 * walk, prof),
    0
  );

  // 2. Neck & Head:
  // - Walking (`prof == 1`): looks naturally straight ahead along the path (0° neck twist!)
  //   with a joyful subtle walking head bob!
  // - Standing (`prof == 0`): locks eyes on audience + semantic sky check-ins & confirmation nods!
  const syllableNod = (sp.onset * 0.072 + peak * 0.068) * (1.0 - 0.80 * prof);
  const standHeadYaw = -(standYaw + rig.spine.rotation.y + rig.chest.rotation.y) * 0.85;
  const headYawTarget = lerp(standHeadYaw + pose.headY, 0.0, prof);
  const walkHeadBob = Math.sin(st.phase * Math.PI * 2.0 - 0.5) * 0.032 * walk;

  rig.neck.rotation.set(
    lerp(pose.headX * 0.42 + syllableNod * 0.42, 0.02 + walkHeadBob * 0.4, prof),
    headYawTarget * 0.48,
    0
  );
  rig.head.rotation.set(
    lerp(pose.headX * 0.58 + syllableNod * 0.68 + breath * 0.012, 0.02 + walkHeadBob * 0.6, prof),
    headYawTarget * 0.52 + Math.sin(t * 1.05) * 0.025 * sp.speaking * (1.0 - prof),
    lerp(pose.headZ, 0.0, prof)
  );

  // Secondary Pixar spring follow-through on the crown antenna!
  if (rig.antennaGroup) {
    const bounce = -gait.hipY * 7.5 * walk + sp.onset * 0.16 + Math.sin(t * 3.1) * 0.04;
    rig.antennaGroup.rotation.x = clamp01(0.5 + bounce) * 0.36 - 0.18;
    rig.antennaGroup.rotation.z = -rig.head.rotation.z * 0.65 + Math.sin(t * 2.3) * 0.05;
  }

  // 3. Arms + Articulated Index Finger
  const armWalkBlend = prof;
  const walkRShX = gait.armSwing * 1.08 * walk;
  const walkLShX = -gait.armSwing * 1.08 * walk;
  const walkRElbX = -0.16 - 0.22 * Math.max(0, -gait.armSwing) * walk;
  const walkLElbX = -0.16 - 0.22 * Math.max(0, gait.armSwing) * walk;

  const rIdxPoint = sem ? sem.rIndexPoint * semW : 0.0;
  const lIdxPoint = sem ? sem.lIndexPoint * semW : 0.0;

  rig.armR.shoulder.rotation.set(
    lerp(pose.rShX, walkRShX, armWalkBlend),
    lerp(pose.rShY, 0.02, armWalkBlend),
    lerp(pose.rShZ, -0.07, armWalkBlend)
  );
  rig.armR.elbow.rotation.set(lerp(pose.rElbX, walkRElbX, armWalkBlend), lerp(pose.rElbY, 0.02, armWalkBlend), 0);
  rig.armR.wrist.rotation.set(lerp(pose.rWristX, -0.04, armWalkBlend), lerp(0.26, 0.02, armWalkBlend), -0.08);
  rig.armR.fingers.rotation.x = lerp(pose.rFing, -0.32, armWalkBlend);
  if (rig.armR.indexFinger) {
    rig.armR.indexFinger.rotation.x = lerp(rig.armR.fingers.rotation.x, 0.05, rIdxPoint);
  }

  rig.armL.shoulder.rotation.set(
    lerp(pose.lShX, walkLShX, armWalkBlend),
    lerp(pose.lShY, -0.02, armWalkBlend),
    lerp(pose.lShZ, 0.07, armWalkBlend)
  );
  rig.armL.elbow.rotation.set(lerp(pose.lElbX, walkLElbX, armWalkBlend), lerp(pose.lElbY, -0.02, armWalkBlend), 0);
  rig.armL.wrist.rotation.set(lerp(pose.lWristX, -0.04, armWalkBlend), lerp(-0.26, -0.02, armWalkBlend), 0.08);
  rig.armL.fingers.rotation.x = lerp(pose.lFing, -0.32, armWalkBlend);
  if (rig.armL.indexFinger) {
    rig.armL.indexFinger.rotation.x = lerp(rig.armL.fingers.rotation.x, 0.05, lIdxPoint);
  }

  if (face) articulate(rig, face, t, sp, semW);

  // 4. Legs: Real 8-keyframe biomechanical walk OR relaxed contrapposto standing stance
  const standLeftSoft = Math.max(0, contrapposto) * 0.07;
  const standRightSoft = Math.max(0, -contrapposto) * 0.07;

  rig.legL.hip.rotation.set(
    lerp(-0.025 - standLeftSoft * 0.5, gait.lHip, walk),
    lerp(0.07, 0.01, walk),
    lerp(0.04, 0.01, walk)
  );
  rig.legL.knee.rotation.x = lerp(0.04 + standLeftSoft, gait.lKnee, walk);
  rig.legL.ankle.rotation.x = lerp(-standLeftSoft * 0.4, gait.lAnkle, walk);

  rig.legR.hip.rotation.set(
    lerp(-0.02 - standRightSoft * 0.5, gait.rHip, walk),
    lerp(-0.07, -0.01, walk),
    lerp(-0.04, -0.01, walk)
  );
  rig.legR.knee.rotation.x = lerp(0.035 + standRightSoft, gait.rKnee, walk);
  rig.legR.ankle.rotation.x = lerp(-standRightSoft * 0.4, gait.rAnkle, walk);

  // 5. Pixar-Grade OLED Visor Face (eyebrows, double catchlights, semantic mood & gaze)
  const blink = computeBlink(plan, t);
  const baseMood = prof > 0.45 ? 'engaged' : mix < 0.45 ? prev.mood : cur.mood;
  const mood = sem && semW > 0.35 && sem.moodOverride ? sem.moodOverride : baseMood;
  visorFace.update({
    t,
    mouth: sp.mouth,
    speaking: sp.speaking,
    bands: sp.bands,
    blink,
    gazeX: (pose.gazeX + Math.sin(t * 0.80) * 0.04) * (1.0 - prof),
    gazeY: pose.gazeY * (1.0 - prof),
    mood,
    warmth: Math.max(pose.warmth * (1.0 - prof), 0.16 * prof),
    squint: face?.squint, smile: face?.smile,
    browRaiseL: (sem ? sem.browRaiseL * semW : 0.0) + (face?.left || 0),
    browRaiseR: (sem ? sem.browRaiseR * semW : 0.0) + (face?.right || 0),
  });

  // Chest Arc Core optical bloom
  const corePulse = 1.85 + 0.40 * breath + sp.mouth * 1.40 + peak * 0.75;
  if (fx.coreOrb?.material) fx.coreOrb.material.emissiveIntensity = corePulse;
  const haloScale = 0.24 + 0.055 * sp.mouth + 0.025 * breath;
  if (fx.coreHalo) {
    fx.coreHalo.scale.set(haloScale, haloScale, 1);
    if (fx.coreHalo.material) fx.coreHalo.material.opacity = 0.58 + 0.26 * sp.mouth;
  }
  if (fx.coreLight) fx.coreLight.intensity = 0.82 + sp.mouth * 0.72 + peak * 0.38;

  if (lights && lights.warmFill) {
    lights.warmFill.intensity = lerp(0.28, 1.35, pose.warmth * (1.0 - prof));
  }

  // 6. Camera Framing (4-Mode Director: editorial | sky_stage | ted_closeup | holo_split)
  // Always smoothly pulls back to stage whenever walking (`prof > 0`) so foot-ground parallax stays 1:1!
  // In `background_only` or `lock_framing` mode, lock framing cleanly to stage distance (zero sudden zoom-in!).
  const camSpec = plan?.world_spec?.camera || {};
  const lockFraming = (!showActor) || Boolean(camSpec.lock_framing);
  const framingScale = (f) => (f === 'closeup' ? 1.0 : f === 'medium' ? 0.52 : 0.0);
  // A move to a portrait travels much farther than a pose cross-fade.
  const portraitMove = cur.performance && prev !== cur && prev.framing !== cur.framing &&
    (prev.framing === 'closeup' || cur.framing === 'closeup');
  const dollyMix = portraitMove
    ? smoothstep(cur.start, cur.start + Math.min(2.1, (cur.end-cur.start)*.65), t)
    : mix;
  const rawZoom = lockFraming
    ? 0.0
    : Math.max(
        lerp(framingScale(prev.framing), framingScale(cur.framing), dollyMix),
        tedW * 0.58,
        holoW * 0.28
      );
  const zoom = rawZoom * standFactor;

  const isPortrait = (plan.height || 1920) > (plan.width || 1080);
  const gRatio = (plan.ground_y_ratio || 0.70) + (isPortrait ? 0.025 : 0.0);
  const hFrac = isPortrait ? 0.198 : 0.34;
  const spanY = 1.72 / hFrac;
  const halfFovRad = THREE.MathUtils.degToRad(camera.fov * 0.5);
  const stageCamZ = (spanY * 0.5) / Math.tan(halfFovRad);
  const stageTargetY = (gRatio - 0.5) * spanY;

  // Medium / TED Close-Up (waist-up push-in with bokeh depth separation)
  // Leave the lower caption band clear while the sky scene is explaining a concept.
  const reserveCaptions = isPortrait && plan.reserve_caption_space;
  const medSpanY = isPortrait ? 1.72 / (reserveCaptions ? 0.245 : 0.30) : 1.72 / 0.52;
  const medCamZ = (medSpanY * 0.5) / Math.tan(halfFovRad);
  const medTargetY = reserveCaptions ? 0.203 * medSpanY : (isPortrait ? 0.26 * medSpanY + 0.28 : 1.12);

  // Closeup (chest-up tight shot): showcases OLED visor eyes, mouth waveform & sincere gestures
  const closeCamZ = isPortrait ? 2.72 : 2.15;
  const closeTargetY = 1.25;

  let camZ;
  let targetY;
  if (zoom <= 0.52) {
    const u = smoothstep(0.0, 0.52, zoom);
    camZ = lerp(stageCamZ, medCamZ, u);
    targetY = lerp(stageTargetY, medTargetY, u);
  } else {
    const u = smoothstep(0.52, 1.0, zoom);
    camZ = cur.performance ? Math.exp(lerp(Math.log(medCamZ), Math.log(closeCamZ), u)) : lerp(medCamZ, closeCamZ, u);
    targetY = lerp(medTargetY, closeTargetY, u);
  }

  // Mode D (`holo_split`): Over-the-Shoulder 3D parallax arc showcasing panel + wet-asphalt reflection!
  const holoCamZ = isPortrait ? 7.75 : 4.65;
  const holoTargetY = isPortrait ? 1.52 : 1.18;
  camZ = lerp(camZ, holoCamZ, holoW);
  targetY = lerp(targetY, holoTargetY, holoW);
  const holoOrbitX = (holoSide * 0.14 + Math.sin(t * 0.48) * 0.12) * holoW;
  const holoLookX = (relX + holoSide * 0.06) * holoW;

  // Subtle slow cinema push-in while holding a medium/closeup shot
  const microDolly = zoom > 0.15 ? -0.05 * Math.sin(t * 0.55) * zoom : 0.0;
  const camY = targetY + lerp(0.08, 0.10, zoom) + Math.sin(t * 0.72) * 0.006;

  // Mode A (`editorial`) bottom-right circular PiP placement: fits robot head & torso neatly inside the ring!
  if (edW > 0.01 && cur.pip_mode !== 'hidden') {
    const pipZ = 0.65;
    const pipDist = Math.max(1.2, camZ - pipZ);
    const visH = 2.0 * Math.tan(halfFovRad) * pipDist;
    const visW = visH * (camera.aspect || (isPortrait ? 9 / 16 : 16 / 9));
    // Match drawEditorialCanvas ring center (x=0.805*W -> +0.305*visW, y=0.815*H -> -0.315*visH)
    const pipScale = (visH * 0.145) / 1.72;
    const pipX = visW * 0.305;
    const pipY = camY - visH * 0.315 - 1.02 * pipScale;
    robotObj.root.position.set(
      lerp(robotObj.root.position.x, pipX, edW),
      lerp(0, pipY, edW),
      lerp(0, pipZ, edW)
    );
    robotObj.root.scale.setScalar(lerp(1.0, pipScale, edW));
    robotObj.root.traverse((obj) => {
      if (obj.isMesh) obj.renderOrder = 20;
    });
  } else {
    robotObj.root.traverse((obj) => {
      if (obj.isMesh && obj.renderOrder === 20) obj.renderOrder = 0;
    });
  }

  const worldState = sampleWorldState(plan, t);
  const motionScale = Math.max(0.0, Math.min(1.8, Number(camSpec.motion_scale ?? 1.0)));
  const breathAmp = Math.max(0.0, Math.min(0.25, Number(camSpec.breath_amp ?? 0.04)));
  const rigA = evalCameraRigOffset(
    worldState.prevRig, t, 1.0, worldState.globalProgress, isPortrait, worldState.curve, breathAmp
  );
  const rigB = evalCameraRigOffset(
    worldState.curRig, t, worldState.segProgress, worldState.globalProgress, isPortrait, worldState.curve, breathAmp
  );
  const rigWeight = (worldState.active ? 1.0 : 0.0) * (1.0 - edW) * (1.0 - holoW * 0.65) * motionScale;
  const orbitWalkDamp = showActor ? lerp(1.0, 0.38, prof) : 1.0;
  const rigDx = lerp(rigA.dx, rigB.dx, worldState.camBlend) * rigWeight * orbitWalkDamp;
  const rigDy = lerp(rigA.dy, rigB.dy, worldState.camBlend) * rigWeight;
  const rigDz = lerp(rigA.dz, rigB.dz, worldState.camBlend) * rigWeight;
  const rigLookX = lerp(rigA.lookX, rigB.lookX, worldState.camBlend) * rigWeight * orbitWalkDamp;
  const rigLookY = lerp(rigA.lookY, rigB.lookY, worldState.camBlend) * rigWeight;

  if (fx.contactShadow) fx.contactShadow.visible = showActor && zoom < 0.35 && edW < 0.25;
  const baseOrbitX = showActor ? holoOrbitX : 0.0;
  const baseLookX = showActor ? holoLookX : 0.0;
  const beat = cameraBeat(cur,t,st,camZ,zoom,
    lockFraming ? 0 : motionScale*(1-edW)*(1-.7*holoW), reserveCaptions ? 1 : 0);
  camera.position.set(baseOrbitX + rigDx + beat.x, camY + rigDy + beat.y, camZ + microDolly + rigDz + beat.z);
  camera.lookAt(baseLookX + rigLookX + beat.pan, targetY + rigLookY, 0);

  return {
    st,
    sp,
    focusOffset: beat.focus,
    prevMood: prev.mood || 'calm',
    curMood: cur.mood || 'calm',
    moodMix: mix,
    zoom,
    modeWeights,
    bokehStrength: clamp01(tedW * 0.92 + Math.max(0, zoom - 0.55) * 0.65),
    activeHoloCard,
    activeEditorialCard,
    curShot: cur,
    worldState,
  };
}
