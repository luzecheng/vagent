/**
 * Pluggable high-precision `.glb` robot shell loader for Vagent's Three.js 3D Actor Engine.
 *
 * Binds any Blender / Mixamo / CAD exported `.glb` robot model directly onto Vagent's
 * `choreographer.js` skeleton + live OLED `VisorFaceV2` mouth/eyes + speech-reactive `ArcCore`
 * pulse, normalizing height cleanly to 1.72 m with feet grounded at y = 0.
 *
 * See `GLB_RIG_SPEC.md` for bone/mesh naming conventions.
 */
import * as THREE from '../node_modules/three/build/three.module.js';
import { GLTFLoader } from '../node_modules/three/examples/jsm/loaders/GLTFLoader.js';
import { VisorFaceV2 } from './vagent_robot_v2.js';

function findNode(root, candidates) {
  const lowerMap = new Map();
  root.traverse((obj) => {
    if (!obj.name) return;
    const raw = obj.name.toLowerCase();
    const stripped = raw.replace(/^mixamorig\d*:?/i, '').replace(/[^a-z0-9]/g, '');
    if (!lowerMap.has(raw)) lowerMap.set(raw, obj);
    if (!lowerMap.has(stripped)) lowerMap.set(stripped, obj);
  });
  for (const cand of candidates) {
    const key = cand.toLowerCase();
    if (lowerMap.has(key)) return lowerMap.get(key);
    const stripped = key.replace(/[^a-z0-9]/g, '');
    if (lowerMap.has(stripped)) return lowerMap.get(stripped);
  }
  return null;
}

function makeDummyNode(name) {
  const g = new THREE.Group();
  g.name = `__proxy_${name}`;
  return g;
}

function makeRadialContactShadow() {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(128, 128, 12, 128, 128, 122);
  g.addColorStop(0.0, 'rgba(2, 6, 16, 0.72)');
  g.addColorStop(0.45, 'rgba(3, 8, 22, 0.36)');
  g.addColorStop(1.0, 'rgba(3, 8, 22, 0.0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(0.95, 0.62),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false })
  );
  mesh.rotation.x = -Math.PI * 0.5;
  mesh.position.set(0, 0.004, 0);
  return mesh;
}

/**
 * Load a custom `.glb` robot shell and adapt it to the exact `{ root, rig, visorFace, fx }` contract
 * consumed by `applyEpisodeChoreography()` in `choreographer.js`.
 */
export async function loadCustomRobotGlb(url) {
  const loader = new GLTFLoader();
  const gltf = await loader.loadAsync(url);
  const model = gltf.scene || gltf.scenes[0];
  if (!model) {
    throw new Error(`GLB contains no scene: ${url}`);
  }

  // Normalize height cleanly to Vagent's 1.72 m stage standard & ground feet at y = 0
  model.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(model);
  const size = new THREE.Vector3();
  const center = new THREE.Vector3();
  box.getSize(size);
  box.getCenter(center);
  const targetHeight = 1.72;
  const scale = size.y > 0.01 ? targetHeight / size.y : 1.0;
  model.scale.multiplyScalar(scale);
  model.position.set(-center.x * scale, -box.min.y * scale, -center.z * scale);

  const root = new THREE.Group();
  root.name = 'VagentCustomGLBRoot';
  root.add(model);

  const contactShadow = makeRadialContactShadow();
  root.add(contactShadow);

  // Map Blender / Mixamo / Vagent bones cleanly with non-throwing proxy fallbacks
  const hips = findNode(model, ['Hips', 'Pelvis', 'RootBone', 'hips']) || makeDummyNode('hips');
  const spine = findNode(model, ['Spine', 'Spine1', 'Torso', 'spine']) || makeDummyNode('spine');
  const chest = findNode(model, ['Chest', 'Spine2', 'UpperChest', 'chest']) || makeDummyNode('chest');
  const neck = findNode(model, ['Neck', 'neck']) || makeDummyNode('neck');
  const head = findNode(model, ['Head', 'head']) || makeDummyNode('head');

  const armL = {
    shoulder: findNode(model, ['Shoulder_L', 'LeftArm', 'UpperArm_L', 'Arm_L', 'armL_shoulder']) || makeDummyNode('shoulderL'),
    elbow: findNode(model, ['Elbow_L', 'LeftForeArm', 'Forearm_L', 'elbowL']) || makeDummyNode('elbowL'),
    wrist: findNode(model, ['Wrist_L', 'LeftHand', 'Hand_L', 'wristL']) || makeDummyNode('wristL'),
    fingers: findNode(model, ['Fingers_L', 'LeftHandIndex1', 'fingersL']) || makeDummyNode('fingersL'),
  };
  const armR = {
    shoulder: findNode(model, ['Shoulder_R', 'RightArm', 'UpperArm_R', 'Arm_R', 'armR_shoulder']) || makeDummyNode('shoulderR'),
    elbow: findNode(model, ['Elbow_R', 'RightForeArm', 'Forearm_R', 'elbowR']) || makeDummyNode('elbowR'),
    wrist: findNode(model, ['Wrist_R', 'RightHand', 'Hand_R', 'wristR']) || makeDummyNode('wristR'),
    fingers: findNode(model, ['Fingers_R', 'RightHandIndex1', 'fingersR']) || makeDummyNode('fingersR'),
  };

  const legL = {
    hip: findNode(model, ['Hip_L', 'LeftUpLeg', 'Thigh_L', 'legL_hip']) || makeDummyNode('hipL'),
    knee: findNode(model, ['Knee_L', 'LeftLeg', 'Shin_L', 'legL_knee']) || makeDummyNode('kneeL'),
    ankle: findNode(model, ['Ankle_L', 'LeftFoot', 'Foot_L', 'legL_ankle']) || makeDummyNode('ankleL'),
  };
  const legR = {
    hip: findNode(model, ['Hip_R', 'RightUpLeg', 'Thigh_R', 'legR_hip']) || makeDummyNode('hipR'),
    knee: findNode(model, ['Knee_R', 'RightLeg', 'Shin_R', 'legR_knee']) || makeDummyNode('kneeR'),
    ankle: findNode(model, ['Ankle_R', 'RightFoot', 'Foot_R', 'legR_ankle']) || makeDummyNode('ankleR'),
  };

  // Bind live audio-reactive OLED visor onto any mesh named VisorScreen / Visor / FaceScreen
  const visorFace = new VisorFaceV2();
  const visorMesh = findNode(model, ['VisorScreen', 'Visor', 'FaceScreen', 'OLEDVisor']);
  if (visorMesh && visorMesh.isMesh) {
    visorMesh.material = new THREE.MeshBasicMaterial({
      map: visorFace.texture,
      toneMapped: false,
    });
  }

  // Bind speech-synced ArcCore emissive glow if the GLB includes an ArcCore / ChestCore mesh
  const coreMesh = findNode(model, ['ArcCore', 'ChestCore', 'CoreOrb']);
  const coreOrb = coreMesh && coreMesh.isMesh
    ? coreMesh
    : { material: { emissiveIntensity: 2.1 } };
  const coreLight = new THREE.PointLight(0x58dcff, 1.0, 2.2, 1.8);
  coreLight.position.set(0, 1.18, 0.25);
  root.add(coreLight);

  return {
    root,
    rig: { hips, spine, chest, neck, head, armL, armR, legL, legR },
    visorFace,
    fx: {
      coreOrb,
      coreHalo: null,
      coreLight,
      contactShadow,
      armorMat: null,
      helmetMat: null,
    },
    isCustomGlb: true,
  };
}
