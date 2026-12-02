# Vagent Three.js Pluggable `.glb` Robot Shell Specification

Vagent's 3D choreography (`choreographer.js`) and audio-driven facial/chest expression (`speech_driver.py` + `VisorFaceV2`) are completely decoupled from the procedural robot mesh (`vagent_robot_v2.js`).

To swap in a high-precision Blender-sculpted `.glb` robot shell for any episode, set one flag in `robot2/beats.py`:

```python
ACTOR = "three3d"
THREE3D_GLB_MODEL = "robot2/assets/my_robot.glb"  # relative to episode folder, or absolute path
```

## Export Requirements (Blender → glTF 2.0 `.glb`)

1. **Orientation & Grounding**: Face `+Z` (toward camera), upright `+Y` (standard glTF export with `+Y Up` enabled). Height is auto-normalized to `1.72 m` and feet are grounded to `y = 0`.
2. **Bone / Node Names** (case-insensitive; Mixamo `mixamorig:*` prefixes are stripped automatically):

| Vagent Slot | Accepted Names |
|---|---|
| `hips` | `Hips`, `Pelvis`, `RootBone` |
| `spine` | `Spine`, `Spine1`, `Torso` |
| `chest` | `Chest`, `Spine2`, `UpperChest` |
| `neck` / `head` | `Neck` / `Head` |
| `armL` (`shoulder/elbow/wrist/fingers`) | `Shoulder_L` (`LeftArm`), `Elbow_L` (`LeftForeArm`), `Wrist_L` (`LeftHand`), `Fingers_L` |
| `armR` (`shoulder/elbow/wrist/fingers`) | `Shoulder_R` (`RightArm`), `Elbow_R` (`RightForeArm`), `Wrist_R` (`RightHand`), `Fingers_R` |
| `legL` (`hip/knee/ankle`) | `Hip_L` (`LeftUpLeg`), `Knee_L` (`LeftLeg`), `Ankle_L` (`LeftFoot`) |
| `legR` (`hip/knee/ankle`) | `Hip_R` (`RightUpLeg`), `Knee_R` (`RightLeg`), `Ankle_R` (`RightFoot`) |

3. **Live Audio-Driven OLED Visor & Chest Core (optional)**:
   - Name the curved visor screen mesh **`VisorScreen`** (or `Visor` / `FaceScreen`) with clean `[0..1]` UV mapping — Vagent automatically attaches the live 1024×384 `VisorFaceV2` OLED eyes + 7-band voice waveform texture to it.
   - Name the chest glow mesh **`ArcCore`** (or `ChestCore`) with an emissive `MeshStandardMaterial` — Vagent automatically drives its `emissiveIntensity` in sync with speech energy and emphasis peaks.
4. **Caching**: `three_actor.py` automatically hashes the `.glb` file's `mtime` and byte size into the frame cache key, so updating the `.glb` automatically triggers a clean re-render.
