import * as THREE from '../node_modules/three/build/three.module.js';

function clamp01(x) {
  return Math.max(0, Math.min(1, x));
}

function smoothstep(e0, e1, x) {
  const t = clamp01((x - e0) / Math.max(1e-6, e1 - e0));
  return t * t * (3 - 2 * t);
}

function lerp(a, b, t) {
  return a + (b - a) * t;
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
 * Apply unified Stage-Camera + Biomechanical Human Walk + Storytelling Choreography:
 * - Robot walks in calmly from the left (~0.73 m/s, 3 exact steps) while camera waits at x=0.
 * - While on stage, Steadicam `cx` tracks `rx` smoothly, driving `world.py` parallax 1:1!
 * - Robot alternates naturally between calm 2-3 step stroll-and-talk AND planted contrapposto standing.
 */
export function applyEpisodeChoreography({ t, plan, robotObj, camera, lights }) {
  const sp = sampleSpeech(plan, t);
  const peak = computePeakPulse(plan, t);
  const st = sampleStageTrack(plan, t);
  const { rig, visorFace, fx } = robotObj;
  const { cur, prev, mix } = findShotWindow(plan.shots, t);

  const pPrev = evalArchetype(prev.archetype, t, sp, peak, prev.hand_side || -1);
  const pCur = evalArchetype(cur.archetype, t, sp, peak, cur.hand_side || -1);
  const pose = blendPoses(pPrev, pCur, mix);

  const breath = Math.sin(t * 2.05);
  const contrapposto = Math.sin(t * 0.62); // gentle relaxed standing weight-shift between hips

  const walk = st.walk;
  const prof = st.prof; // 1.0 = clean side-profile walking; 0.0 = turned to face camera standing & talking
  const inEnt = st.ent;
  const gait = evalHumanGait(st.phase);

  // Robot screen-relative world offset: exact `rx - cx` locks feet 1:1 with `world.py`'s `travel = cx * px_per_meter`!
  const relX = st.rx - st.cx;
  const standShiftX = contrapposto * 0.022 * (1.0 - prof);

  // Clean natural human orientation:
  // - Opening entrance (`inEnt > 0`): walks calmly in from left with natural swinging arms while
  //   turning head warmly to look at the audience (no arm wave).
  // - After opening entrance (`inEnt == 0`), ALL mid-episode walks (`prof > 0`) stay 100% pure
  //   side-profile (~81°) facing strictly along the walking direction (zero awkward neck twist!).
  // - When stopped (`prof -> 0`): smoothly pivots whole body to face the camera and talk!
  const entLook = clamp01(inEnt * prof);
  const pureSideProf = clamp01(prof * (1.0 - entLook));
  const profileYaw = st.dir * 1.42; // ~81° crisp natural side profile (right=+1.42, left=-1.42)
  const entranceYaw = st.dir * 1.18; // ~68° natural walk-in so face/eyes look comfortably toward viewer
  const activeWalkYaw = lerp(profileYaw, entranceYaw, entLook);
  const standYaw = pose.bodyYaw + contrapposto * 0.035;
  const rootYaw = lerp(standYaw, activeWalkYaw, prof);

  // 1. Root & Hips
  robotObj.root.position.set(relX + standShiftX, 0, 0);
  robotObj.root.rotation.y = rootYaw;

  rig.hips.position.y = 0.85 + breath * 0.005 * (1.0 - walk) + gait.hipY * walk;
  rig.hips.rotation.y = gait.hipYaw * walk;
  rig.hips.rotation.z = contrapposto * 0.026 * (1.0 - prof) + gait.hipRoll * walk;

  // Spine & chest: pure forward alignment on mid-walks; subtle welcoming open toward viewer during walk-in
  const entTorsoTurn = -st.dir * 0.18 * entLook;
  rig.spine.rotation.set(
    lerp(pose.spineX + breath * 0.015, 0.045 + breath * 0.01, prof),
    lerp(-standYaw * 0.25, -gait.hipYaw * 0.72 * walk + entTorsoTurn * 0.65, prof),
    lerp(pose.spineZ - contrapposto * 0.022, 0.0, prof)
  );
  rig.chest.rotation.set(
    lerp(breath * 0.016 + sp.onset * 0.018, 0.012, prof),
    lerp(0.03 * (pose.bodyYaw < 0 ? 1 : -1), -gait.hipYaw * 0.28 * walk + entTorsoTurn * 0.35, prof),
    0
  );

  // 2. Neck & Head:
  // - Mid-episode walks (`pureSideProf`): body walks in clean side profile (~81°) while head turns a
  //   gentle, effortless ~16° toward the audience (`-st.dir * 0.28`) so the glowing visor stays connected
  // - Opening entrance (`entLook`): turns head warmly to look directly at the audience!
  // - Stopped (`prof == 0`): locks eyes on viewer with natural speaking nods
  const syllableNod = (sp.onset * 0.075 + peak * 0.07) * (1.0 - 0.75 * prof);
  const standHeadYaw = -(standYaw + rig.spine.rotation.y + rig.chest.rotation.y) * 0.85;
  const entHeadYaw = -(rootYaw + rig.hips.rotation.y + rig.spine.rotation.y + rig.chest.rotation.y) * 0.90;
  const midWalkHeadYaw = -st.dir * 0.28; // ~16° natural glance toward audience while strolling
  const walkHeadYaw = lerp(midWalkHeadYaw, entHeadYaw, entLook);
  const headYawTarget = lerp(standHeadYaw + pose.headY, walkHeadYaw, prof);

  rig.neck.rotation.set(
    lerp(pose.headX * 0.42 + syllableNod * 0.42, lerp(0.02, -0.01, entLook), prof),
    headYawTarget * 0.48,
    0
  );
  rig.head.rotation.set(
    lerp(pose.headX * 0.58 + syllableNod * 0.68 + breath * 0.012, lerp(0.02, -0.02, entLook) + breath * 0.01, prof),
    headYawTarget * 0.52 + Math.sin(t * 1.05) * 0.028 * sp.speaking * (1.0 - prof),
    lerp(pose.headZ, -0.04 * st.dir * entLook, prof)
  );

  // 3. Arms: clean natural counter-swinging human walk arms on ALL walks (including walk-in);
  //    full expressive two-hand storytelling gestures when stopped & facing camera!
  const armWalkBlend = prof;
  const walkRShX = gait.armSwing * walk;
  const walkLShX = -gait.armSwing * walk;
  const walkRElbX = -0.14 - 0.18 * Math.max(0, -gait.armSwing) * walk;
  const walkLElbX = -0.14 - 0.18 * Math.max(0, gait.armSwing) * walk;

  rig.armR.shoulder.rotation.set(
    lerp(pose.rShX, walkRShX, armWalkBlend),
    lerp(pose.rShY, 0.02, armWalkBlend),
    lerp(pose.rShZ, -0.06, armWalkBlend)
  );
  rig.armR.elbow.rotation.set(lerp(pose.rElbX, walkRElbX, armWalkBlend), lerp(pose.rElbY, 0.02, armWalkBlend), 0);
  rig.armR.wrist.rotation.set(lerp(pose.rWristX, -0.04, armWalkBlend), lerp(0.28, 0.02, armWalkBlend), -0.08);
  rig.armR.fingers.rotation.x = lerp(pose.rFing, -0.32, armWalkBlend);

  rig.armL.shoulder.rotation.set(
    lerp(pose.lShX, walkLShX, armWalkBlend),
    lerp(pose.lShY, -0.02, armWalkBlend),
    lerp(pose.lShZ, 0.06, armWalkBlend)
  );
  rig.armL.elbow.rotation.set(lerp(pose.lElbX, walkLElbX, armWalkBlend), lerp(pose.lElbY, -0.02, armWalkBlend), 0);
  rig.armL.wrist.rotation.set(lerp(pose.lWristX, -0.04, armWalkBlend), lerp(-0.28, -0.02, armWalkBlend), 0.08);
  rig.armL.fingers.rotation.x = lerp(pose.lFing, -0.32, armWalkBlend);

  // 4. Legs: Real 8-keyframe biomechanical walk OR relaxed contrapposto standing stance!
  const standLeftSoft = Math.max(0, contrapposto) * 0.08;
  const standRightSoft = Math.max(0, -contrapposto) * 0.08;

  rig.legL.hip.rotation.set(
    lerp(-0.03 - standLeftSoft * 0.5, gait.lHip, walk),
    lerp(0.08, 0.01, walk),
    lerp(0.045, 0.01, walk)
  );
  rig.legL.knee.rotation.x = lerp(0.05 + standLeftSoft, gait.lKnee, walk);
  rig.legL.ankle.rotation.x = lerp(-standLeftSoft * 0.4, gait.lAnkle, walk);

  rig.legR.hip.rotation.set(
    lerp(-0.02 - standRightSoft * 0.5, gait.rHip, walk),
    lerp(-0.08, -0.01, walk),
    lerp(-0.045, -0.01, walk)
  );
  rig.legR.knee.rotation.x = lerp(0.04 + standRightSoft, gait.rKnee, walk);
  rig.legR.ankle.rotation.x = lerp(-standRightSoft * 0.4, gait.rAnkle, walk);

  // 5. OLED Visor Face:
  // - Opening walk-in: warm friendly eyes looking directly at the audience
  // - Mid-episode pure side-profile walk: neutral engaged eyes looking straight ahead along the path
  // - Standing & talking: full expressive moods + gaze + 7-band mouth waveform
  const blink = computeBlink(plan, t);
  const mood = entLook > 0.35 ? 'happy' : pureSideProf > 0.45 ? 'engaged' : mix < 0.45 ? prev.mood : cur.mood;
  visorFace.update({
    t,
    mouth: sp.mouth,
    speaking: sp.speaking,
    bands: sp.bands,
    blink,
    gazeX: (pose.gazeX + Math.sin(t * 0.80) * 0.045) * (1.0 - pureSideProf) - st.dir * 0.14 * pureSideProf,
    gazeY: pose.gazeY * (1.0 - prof),
    mood,
    warmth: Math.max(pose.warmth * (1.0 - pureSideProf), 0.55 * entLook),
  });

  // Chest Arc Core optical bloom
  const corePulse = 2.1 + 0.45 * breath + sp.mouth * 1.55 + peak * 0.85;
  if (fx.coreOrb?.material) fx.coreOrb.material.emissiveIntensity = corePulse;
  const haloScale = 0.25 + 0.06 * sp.mouth + 0.03 * breath;
  if (fx.coreHalo) {
    fx.coreHalo.scale.set(haloScale, haloScale, 1);
    if (fx.coreHalo.material) fx.coreHalo.material.opacity = 0.64 + 0.28 * sp.mouth;
  }
  if (fx.coreLight) fx.coreLight.intensity = 0.95 + sp.mouth * 0.85 + peak * 0.45;

  if (lights && lights.warmFill) {
    lights.warmFill.intensity = lerp(0.25, 1.55, Math.max(pose.warmth, 0.40 * entLook));
  }

  // 6. Camera Framing (TED-talk / Standup 3-level smooth dolly: stage | medium | closeup)
  // Always smoothly pulls back to stage whenever walking (`prof > 0`) so foot-ground parallax stays 1:1!
  const framingScale = (f) => (f === 'closeup' ? 1.0 : f === 'medium' ? 0.52 : 0.0);
  const dollyMix = mix;
  const rawZoom = lerp(framingScale(prev.framing), framingScale(cur.framing), dollyMix);
  const zoom = rawZoom * (1.0 - smoothstep(0.05, 0.45, prof));

  const isPortrait = (plan.height || 1920) > (plan.width || 1080);
  const gRatio = (plan.ground_y_ratio || 0.70) + (isPortrait ? 0.025 : 0.0);
  const hFrac = isPortrait ? 0.198 : 0.34;
  const spanY = 1.72 / hFrac;
  const halfFovRad = THREE.MathUtils.degToRad(camera.fov * 0.5);
  const stageCamZ = (spanY * 0.5) / Math.tan(halfFovRad);
  const stageTargetY = (gRatio - 0.5) * spanY;

  // Medium (waist-up TED-talk push-in): ~1.52x larger robot keeping head cleanly below the sky panel (y >= 995)
  const medSpanY = isPortrait ? 1.72 / 0.30 : 1.72 / 0.52;
  const medCamZ = (medSpanY * 0.5) / Math.tan(halfFovRad);
  const medTargetY = isPortrait ? (0.76 - 0.5) * medSpanY + 0.28 : 1.12;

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
    camZ = lerp(medCamZ, closeCamZ, u);
    targetY = lerp(medTargetY, closeTargetY, u);
  }

  // Subtle slow cinema push-in while holding a medium/closeup shot
  const microDolly = zoom > 0.15 ? -0.05 * Math.sin(t * 0.55) * zoom : 0.0;
  const camY = targetY + lerp(0.08, 0.10, zoom) + Math.sin(t * 0.72) * 0.006;

  if (fx.contactShadow) fx.contactShadow.visible = zoom < 0.35;
  camera.position.set(0, camY, camZ + microDolly);
  camera.lookAt(0, targetY, 0);
}
