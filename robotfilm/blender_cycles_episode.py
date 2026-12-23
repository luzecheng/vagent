"""Full-Episode 100% Blender Cycles Raytraced Lakeside Cinema Engine (方案 B).

Renders an ENTIRE portrait knowledge video (e.g. 50–70s) as ONE CONTINUOUS, UNBROKEN
Blender Cycles raytraced shot with ZERO visual-quality transition drop:
  - Phase 1 (0.0s .. hook_dur): Exact `robot_lakeside_skip` 5-skip stone-skipping hook
    with split-lunge biomechanics, splash droplets, and dispersive 3D water ripples.
  - Phase 2 (hook_dur .. total_dur): Seamless Steadicam camera glide right into an
    intimate lakeside pier talking composition on the EXACT SAME cedar pier, driven by
    real audio RMS lip-sync on the curved OLED visor, expressive talking hand gestures,
    rhythmic speech nods, natural blinking, and live gentle alpine-lake breeze ripples.
  - Upper twilight sky is smoothly graded in Cycles (32-bit float -> zero banding) so
    100% FRAMELESS transparent Manim sky animations float directly in the dusk sky
    with ZERO gray box or border!
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from robotfilm.blender_physics_broll import _THEME_OPTICS, resolve_blender_bin
from robotfilm.blender_robot_lakeside import (
    PIER_TOP_Z,
    ROBOT_BASE_YAW,
    ROBOT_POS,
    SKIP_ANGLE_RAD,
    SKIP_DIR_X,
    SKIP_DIR_Y,
    _lerp,
    _smoothstep,
    compute_robot_lakeside_skip_plan,
    generate_visor_textures_pil,
    synth_robot_lakeside_sfx,
)


def generate_talking_visor_textures_pil(out_dir: Path) -> dict[str, str]:
    """Generate both stone-skipping hook & audio-driven talking lip-sync OLED visor faces."""
    from PIL import Image, ImageDraw, ImageFilter

    out_dir = Path(out_dir)
    base = generate_visor_textures_pil(out_dir)
    w, h = 1024, 448

    def render_talk_face(
        name: str,
        *,
        mouth_level: float,
        happy_eyes: bool = False,
        gaze_x: float = 0.0,
        gaze_y: float = 0.0,
        curious_brow: bool = False,
    ) -> str:
        img = Image.new("RGBA", (w, h), (5, 12, 26, 255))
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        draw = ImageDraw.Draw(img)

        for y in range(0, h, 8):
            draw.line([(0, y), (w, y)], fill=(12, 30, 56, 255), width=1)

        cx = w * 0.5 + gaze_x * 54.0
        cy = h * 0.44 + gaze_y * 34.0
        eye_span = 158.0

        # Subtle warm cheek blush
        b_alpha = int(175 * (0.72 if happy_eyes else 0.42))
        for side in (-1, 1):
            bx = cx + side * (eye_span + 68)
            by = cy + 84
            gd.ellipse([bx - 58, by - 26, bx + 58, by + 26], fill=(255, 130, 120, b_alpha))

        cyan_glow = (78, 224, 255, 255)
        cyan_core = (228, 252, 255, 255)

        for side in (-1, 1):
            ex = cx + side * eye_span
            ey = cy
            if happy_eyes:
                pts = [
                    (ex - 56 + (k / 24.0) * 112, ey + 20 - math.sin((k / 24.0) * math.pi) * 52)
                    for k in range(25)
                ]
                gd.line(pts, fill=cyan_glow, width=22, joint="curve")
                draw.line(pts, fill=cyan_core, width=11, joint="curve")
            else:
                rx, ry = 54, 62
                gd.ellipse([ex - rx - 8, ey - ry - 8, ex + rx + 8, ey + ry + 8], fill=(60, 210, 255, 190))
                draw.ellipse([ex - rx, ey - ry, ex + rx, ey + ry], fill=cyan_glow)
                draw.ellipse([ex - rx + 10, ey - ry + 10, ex + rx - 10, ey + ry - 10], fill=(165, 244, 255, 255))
                draw.ellipse([ex - 28, ey - 32, ex + 28, ey + 34], fill=(18, 95, 145, 255))
                draw.ellipse([ex - 20, ey - 24, ex + 20, ey + 24], fill=(10, 48, 86, 255))
                draw.ellipse([ex - 32, ey - 40, ex - 6, ey - 14], fill=(255, 255, 255, 255))
                draw.ellipse([ex + 10, ey + 14, ex + 24, ey + 28], fill=(210, 250, 255, 255))

            brow_y = ey - (72 if happy_eyes else 84)
            tilt = (14 if side > 0 else -6) if curious_brow else 0
            b_pts = [(ex - 48, brow_y + 10 - tilt * 0.3), (ex, brow_y - 8 - tilt * 0.6), (ex + 48, brow_y + 10)]
            gd.line(b_pts, fill=(110, 232, 255, 220), width=11, joint="curve")
            draw.line(b_pts, fill=cyan_core, width=5, joint="curve")

        # Dynamic lip-sync mouth
        my = h * 0.76 + gaze_y * 10.0
        mx = cx
        if mouth_level < 0.08:
            m_pts = [
                (mx - 88 + (k / 28.0) * 176, my - 10 + math.sin((k / 28.0) * math.pi) * 20)
                for k in range(29)
            ]
            gd.line(m_pts, fill=cyan_glow, width=16, joint="curve")
            draw.line(m_pts, fill=cyan_core, width=8, joint="curve")
        else:
            mw = 68.0 + 46.0 * mouth_level
            mh = 14.0 + 34.0 * mouth_level
            gd.rounded_rectangle([mx - mw - 6, my - mh - 6, mx + mw + 6, my + mh + 6], radius=int(mh + 6), fill=(68, 218, 255, 165))
            draw.rounded_rectangle([mx - mw, my - mh, mx + mw, my + mh], radius=int(mh), fill=(18, 88, 138, 255), outline=cyan_core, width=7)

        out_img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(radius=14)))
        path = out_dir / f"visor_{name}.png"
        out_img.convert("RGB").save(path)
        return str(path)

    base["talk_0"] = render_talk_face("talk_0", mouth_level=0.0)
    base["talk_1"] = render_talk_face("talk_1", mouth_level=0.35)
    base["talk_2"] = render_talk_face("talk_2", mouth_level=0.68)
    base["talk_3"] = render_talk_face("talk_3", mouth_level=1.0)
    base["talk_happy"] = render_talk_face("talk_happy", mouth_level=0.55, happy_eyes=True)
    base["talk_up_r"] = render_talk_face("talk_up_r", mouth_level=0.55, gaze_x=-0.32, gaze_y=-0.42)
    base["talk_up_l"] = render_talk_face("talk_up_l", mouth_level=0.55, gaze_x=0.32, gaze_y=-0.42)
    base["talk_think"] = render_talk_face("talk_think", mouth_level=0.25, gaze_x=0.22, gaze_y=-0.18, curious_brow=True)
    return base


def classify_semantic_gesture(text: str, *, prev_gesture: str = "", idx: int = 0) -> str:
    """Map spoken Chinese/English narration text to a rich full-body TED-talk acting archetype."""
    s = str(text or "").strip()
    low = s.lower()

    # 1. Explicit physical acting & literal body metaphors (highest priority!)
    if any(k in s or k in low for k in ("转过身", "回头", "依然存在", "turn around", "look back", "still there")):
        return "look_back_check"
    if any(k in s or k in low for k in ("推动", "物理规律", "推倒", "力学", "碰撞", "push", "physics", "force", "momentum")):
        return "push_physics"

    # 2. Sky-pointing / presenting visual worlds overhead
    if any(k in s or k in low for k in ("飞行汽车", "城市上空", "自由探索", "翱翔", "飞越", "flying car", "soar", "fly over", "explore")):
        return "sky_sweep_arc"
    if any(k in s or k in low for k in ("未来城市", "创造", "想象", "上空", "抬头", "看看", "future city", "create", "imagine", "sky", "look up")):
        return "sky_point_right"

    # 3. Welcoming both-palms-up world / environment presentation
    if any(k in s or k in low for k in ("互动的世界", "与之互动", "持续交互", "持续运行", "整个世界", "世界模型", "interactive world", "world model", "environment", "living world")):
        return "open_world_palms"

    # 4. Counting / stepping evolution sequence
    if any(k in s or k in low for k in ("生成文字", "生成图片", "生成视频", "后来", "再后来", "第一", "第二", "第三", "first", "then", "next", "finally")):
        return "count_sequence"

    # 5. Contrast / comparison A vs B
    if any(k in s or k in low for k in ("从生成", "到生成", "不只是", "而是", "对比", "相比", "not just", "instead", "versus", "from ", " to ")):
        return "compare_left_right"

    # 6. Thoughtful challenge / question
    if any(k in s or k in low for k in ("困难", "难题", "为什么", "不是让画面", "难道", "？", "?", "hard", "difficult", "challenge", "why")):
        return "think_ponder"

    # 7. Core insight / heartfelt elevation
    if any(k in s or k in low for k in ("跃迁", "核心", "本质", "真正", "重要", "价值", "意义", "leap", "truly", "breakthrough", "core", "important")):
        return "heart_sincere"

    # 8. Emphasize / frame consistency or key point
    if any(k in s or k in low for k in ("保持一致", "一致", "稳定", "规律", "consistent", "stable", "rule")):
        return "frame_emphasize"

    # 8b. Conversational direct address ("you just tell AI...")
    if any(k in s or k in low for k in ("告诉", "只需", "只要", "tell ", "just ask")):
        return "conversational_left"

    # 9. Natural varied conversational fallback (never repeat the same pose back-to-back!)
    cycle = ("conversational_right", "sky_point_left", "conversational_left", "frame_emphasize")
    cand = cycle[idx % len(cycle)]
    if cand == prev_gesture:
        cand = cycle[(idx + 1) % len(cycle)]
    return cand


def build_semantic_gesture_timeline(
    tl: dict[str, Any] | None,
    *,
    clip_start: float = 0.0,
    hook_duration: float = 4.5,
    total_duration: float = 60.0,
) -> list[dict[str, Any]]:
    """Build time-aligned full-body semantic acting cues directly from timeline subtitles/shots."""
    if not tl:
        return []
    raw_cues: list[tuple[float, float, str]] = []
    for sh in tl.get("shots") or []:
        subs = sh.get("subs") or []
        if subs:
            for sub in subs:
                st = max(0.0, float(sub.get("start", 0.0)) - float(clip_start))
                en = max(st + 0.4, float(sub.get("end", st + 2.0)) - float(clip_start))
                raw_cues.append((st, en, str(sub.get("text") or "")))
        else:
            st = max(0.0, float(sh.get("start", 0.0)) - float(clip_start))
            en = max(st + 0.8, float(sh.get("end", st + 3.0)) - float(clip_start))
            raw_cues.append((st, en, str(sh.get("narration") or sh.get("text") or "")))

    # Multi-line physical arcs that read dramatically better as ONE continuous two-beat choreography
    _MERGEABLE_ARCS = {"sky_sweep_arc", "look_back_check", "push_physics"}
    # Complementary lead-ins when two consecutive non-mergeable cues classify identically
    _COMPLEMENT = {
        "open_world_palms": "sky_point_left",
        "think_ponder": "frame_emphasize",
        "sky_point_right": "sky_point_left",
        "sky_point_left": "conversational_right",
        "frame_emphasize": "conversational_right",
        "heart_sincere": "open_world_palms",
    }

    cues: list[dict[str, Any]] = []
    prev_g = ""
    count_step = 0
    for idx, (st, en, txt) in enumerate(raw_cues):
        if en <= hook_duration + 0.15:
            continue
        g = classify_semantic_gesture(txt, prev_gesture=prev_g, idx=idx)
        c_st = round(max(hook_duration, st), 3)
        c_en = round(min(total_duration, en), 3)

        # Merge consecutive paired physical arcs (e.g. "当你转过身再回头" + "刚才那栋建筑依然存在")
        if cues and g in _MERGEABLE_ARCS and cues[-1]["gesture"] == g and (c_st - cues[-1]["end"]) <= 0.45:
            cues[-1]["end"] = c_en
            cues[-1]["text"] = (cues[-1]["text"] + " / " + txt)[:48]
            prev_g = g
            continue

        # Vary back-to-back non-sequence repeats so the presenter stays lively and never freezes
        if cues and g != "count_sequence" and cues[-1]["gesture"] == g:
            # Promote the earlier setup line into a complementary gesture while keeping the climax line intact
            cues[-1]["gesture"] = _COMPLEMENT.get(g, "conversational_right")

        # Keep adjacent count_sequence cues stepping 0 -> 1 -> 2 across Text -> Image -> Video!
        if g == "count_sequence":
            step_i = count_step % 3
            count_step += 1
        else:
            step_i = 0
            count_step = 0
        cues.append({
            "start": c_st,
            "end": c_en,
            "gesture": g,
            "step": step_i,
            "text": txt[:28],
        })
        prev_g = g
    return cues


def plan_presenter(tl, beats, voice_wav, *, clip_start=0.0, hook_duration=4.5,
                   total_duration=None, enabled=True):
    """Shared by the CLI preview and the actual Cycles stage, before cache lookup."""
    from vagent.motions.presenter import VERSION, direct
    from vagent.motions.timeline import dance_cues

    limit = float(total_duration) if total_duration is not None else float(tl["duration"]) - clip_start
    timing = dict(clip_start=clip_start, hook_duration=hook_duration, total_duration=limit)
    legacy = build_semantic_gesture_timeline(tl, **timing)
    gestures = direct(tl, beats, voice_wav, legacy, **timing) if enabled else legacy
    return {"version": VERSION, "enabled": enabled, "gesture_cues": gestures,
            "dance_cues": dance_cues(tl, beats, clip_start=clip_start)}


def compute_audio_mouth_envelope(
    voice_wav: Path,
    *,
    fps: int,
    total_frames: int,
    clip_start: float = 0.0,
) -> list[float]:
    """Compute per-frame normalized [0..1] mouth energy envelope from voice.wav."""
    with wave.open(str(voice_wav), "rb") as w:
        sr = w.getframerate()
        nch = w.getnchannels()
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if nch > 1:
        raw = raw.reshape(-1, nch).mean(axis=1)

    win = max(1, int(round(sr / fps)))
    rms_vals = np.zeros(total_frames, dtype=np.float32)
    for f in range(total_frames):
        t = clip_start + f / float(fps)
        c = int(round(t * sr))
        i0 = max(0, c - win // 2)
        i1 = min(len(raw), i0 + win)
        if i1 > i0:
            rms_vals[f] = float(np.sqrt(np.mean(raw[i0:i1] ** 2) + 1e-12))

    # Normalize against 92nd percentile active speech RMS
    active = rms_vals[rms_vals > 0.012]
    ref = float(np.percentile(active, 92)) if active.size > 10 else 0.12
    norm = np.clip((rms_vals - 0.012) / max(0.02, ref - 0.012), 0.0, 1.0)
    # Light 3-frame smoothing so mouth transitions look lively but never strobe
    if len(norm) >= 3:
        sm = np.convolve(norm, np.array([0.22, 0.56, 0.22], dtype=np.float32), mode="same")
    else:
        sm = norm
    return [round(float(v), 3) for v in sm]


def _render_full_episode_in_blender(spec: dict[str, Any]) -> dict[str, Any]:
    """Executed inside headless Blender 5.x to render the unbroken 100% Cycles episode."""
    import bmesh
    import bpy
    from mathutils import Euler, Vector

    plan = spec["plan"]
    optics = spec["optics"]
    width = int(spec["width"])
    height = int(spec["height"])
    fps = int(spec["fps"])
    samples = int(spec["samples"])
    total_frames = int(spec["total_frames"])
    hook_dur = float(plan["duration"])
    total_dur = float(spec["total_duration"])
    frames_dir = Path(spec["frames_dir"])
    visor_paths: dict[str, str] = spec["visor_paths"]
    mouth_env: list[float] = spec["mouth_env"]
    shot_starts: list[float] = spec.get("shot_starts", [])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    want_device = str(spec.get("device") or os.environ.get("VAGENT_BLENDER_DEVICE") or "CPU").strip().upper()
    device_used = "CPU"
    scene.cycles.device = "CPU"
    # Always keep persistent_data=False in Blender 5.x Cycles: persistent shader/BVH caching
    # corrupts the glossy lake material to pitch-black [0,0,0] across frames whenever visor
    # textures (vt_n.image) swap alongside deforming water meshes or border ROI renders!
    use_persistent = False
    if want_device in {"METAL", "GPU"}:
        try:
            cprefs = bpy.context.preferences.addons["cycles"].preferences
            cprefs.compute_device_type = "METAL"
            cprefs.refresh_devices()
            metal_devs = [d for d in cprefs.devices if d.type == "METAL"]
            if metal_devs:
                for d in cprefs.devices:
                    d.use = d.type == "METAL"
                scene.cycles.device = "GPU"
                device_used = f"METAL ({metal_devs[0].name})"
        except Exception:
            scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.06
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = use_persistent
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 96
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = fps

    scene.view_settings.view_transform = "AgX"
    for look_name in ("AgX - Punchy", "AgX - Medium High Contrast"):
        try:
            scene.view_settings.look = look_name
            break
        except Exception:
            pass
    scene.view_settings.exposure = float(optics["exposure"])

    # Helper builders (exact match to blender_robot_lakeside.py)
    def make_lathe(name, profile, segments=36, scale=(1.0, 1.0, 1.0)):
        bm = bmesh.new()
        rings = []
        for r, z in profile:
            rings.append([
                bm.verts.new((
                    r * math.cos(s / segments * math.tau) * scale[0],
                    r * math.sin(s / segments * math.tau) * scale[1],
                    z * scale[2],
                ))
                for s in range(segments)
            ])
        for j in range(len(rings) - 1):
            r0, r1 = rings[j], rings[j + 1]
            for s in range(segments):
                sn = (s + 1) % segments
                bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        m = bpy.data.meshes.new(name)
        bm.to_mesh(m)
        bm.free()
        m.polygons.foreach_set("use_smooth", [True] * len(m.polygons))
        m.update()
        return m

    def make_limb(name, top_r, mid_r, bot_r, length, flare=1.0):
        return make_lathe(
            name,
            [
                (top_r * 0.55, 0.0),
                (top_r * 0.96, -length * 0.12),
                (mid_r, -length * 0.45),
                (bot_r * flare, -length * 0.85),
                (bot_r * 0.78, -length),
            ],
            segments=32,
        )

    def make_obj(name, mesh, mat=None, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
        o = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(o)
        if parent is not None:
            o.parent = parent
        o.location = loc
        o.rotation_euler = Euler(rot, "XYZ")
        o.scale = scale
        if mat is not None and mesh is not None:
            o.data.materials.append(mat)
        return o

    def make_empty(name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
        o = bpy.data.objects.new(name, None)
        scene.collection.objects.link(o)
        if parent is not None:
            o.parent = parent
        o.location = loc
        o.rotation_euler = Euler(rot, "XYZ")
        return o

    def create_visor_patch(name, radius, phi_half, theta_min, theta_max, scale=(1.14, 0.98, 0.92)):
        bm = bmesh.new()
        uv_layer = bm.loops.layers.uv.new("UVMap")
        nu, nv = 36, 20
        grid = []
        for j in range(nv + 1):
            theta = theta_min + (theta_max - theta_min) * (j / nv)
            row = []
            for i in range(nu + 1):
                phi = -math.pi * 0.5 + (i / nu - 0.5) * 2.0 * phi_half
                row.append(
                    bm.verts.new((
                        radius * math.sin(theta) * math.cos(phi) * scale[0],
                        radius * math.sin(theta) * math.sin(phi) * scale[1],
                        radius * math.cos(theta) * scale[2],
                    ))
                )
            grid.append(row)
        for j in range(nv):
            for i in range(nu):
                f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
                uvs = [
                    (i / nu, 1.0 - j / nv),
                    ((i + 1) / nu, 1.0 - j / nv),
                    ((i + 1) / nu, 1.0 - (j + 1) / nv),
                    (i / nu, 1.0 - (j + 1) / nv),
                ]
                for loop, uv in zip(f.loops, uvs):
                    loop[uv_layer].uv = uv
        m = bpy.data.meshes.new(name)
        bm.to_mesh(m)
        bm.free()
        m.polygons.foreach_set("use_smooth", [True] * len(m.polygons))
        m.update()
        return m

    # Materials (100% identical to robot_lakeside_skip)
    mats: dict[str, Any] = {}
    m_cer = bpy.data.materials.new("CeramicWhiteIP")
    b = m_cer.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.91, 0.94, 0.98, 1.0)
    b.inputs["Metallic"].default_value = 0.06
    b.inputs["Roughness"].default_value = 0.20
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = 0.92
    if "Coat Roughness" in b.inputs:
        b.inputs["Coat Roughness"].default_value = 0.08
    mats["ceramic"] = m_cer

    m_joint = bpy.data.materials.new("MidnightTitanium")
    b = m_joint.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.045, 0.065, 0.11, 1.0)
    b.inputs["Metallic"].default_value = 0.55
    b.inputs["Roughness"].default_value = 0.42
    mats["joint"] = m_joint

    m_trim = bpy.data.materials.new("SilverTrim")
    b = m_trim.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.58, 0.66, 0.76, 1.0)
    b.inputs["Metallic"].default_value = 0.85
    b.inputs["Roughness"].default_value = 0.24
    mats["trim"] = m_trim

    m_glow = bpy.data.materials.new("CyanCoreGlow")
    b = m_glow.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.55, 0.94, 1.0, 1.0)
    b.inputs["Roughness"].default_value = 0.15
    if "Emission Color" in b.inputs:
        b.inputs["Emission Color"].default_value = (0.30, 0.84, 1.0, 1.0)
    if "Emission Strength" in b.inputs:
        b.inputs["Emission Strength"].default_value = 3.2
    mats["glow"] = m_glow

    m_vis = bpy.data.materials.new("OLEDVisorFace")
    vnt = m_vis.node_tree
    vnt.nodes.clear()
    vo = vnt.nodes.new("ShaderNodeOutputMaterial")
    vb = vnt.nodes.new("ShaderNodeBsdfPrincipled")
    vt = vnt.nodes.new("ShaderNodeTexImage")
    vt.extension = "CLIP"
    vb.inputs["Roughness"].default_value = 0.07
    if "Coat Weight" in vb.inputs:
        vb.inputs["Coat Weight"].default_value = 1.0
    if "Emission Strength" in vb.inputs:
        vb.inputs["Emission Strength"].default_value = 1.75
    vnt.links.new(vt.outputs["Color"], vb.inputs["Base Color"])
    if "Emission Color" in vb.inputs:
        vnt.links.new(vt.outputs["Color"], vb.inputs["Emission Color"])
    vnt.links.new(vb.outputs["BSDF"], vo.inputs["Surface"])
    loaded_imgs = {k: bpy.data.images.load(p) for k, p in visor_paths.items()}
    vt.image = loaded_imgs["greet"]
    mats["visor"] = m_vis
    mats["visor_tex_node"] = vt
    mats["visor_imgs"] = loaded_imgs

    m_wood = bpy.data.materials.new("CedarPierWood")
    wnt = m_wood.node_tree
    wnt.nodes.clear()
    wo = wnt.nodes.new("ShaderNodeOutputMaterial")
    wb = wnt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = wnt.nodes.new("ShaderNodeTexCoord")
    mp = wnt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.5, 11.0, 2.0)
    ns = wnt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 8.0
    ns.inputs["Detail"].default_value = 8.0
    rmp = wnt.nodes.new("ShaderNodeValToRGB")
    rmp.color_ramp.elements[0].position = 0.25
    rmp.color_ramp.elements[0].color = (0.055, 0.036, 0.024, 1.0)
    rmp.color_ramp.elements[1].position = 0.78
    rmp.color_ramp.elements[1].color = (0.165, 0.112, 0.072, 1.0)
    bp = wnt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.24
    bp.inputs["Distance"].default_value = 0.015
    wb.inputs["Roughness"].default_value = 0.64
    if "Coat Weight" in wb.inputs:
        wb.inputs["Coat Weight"].default_value = 0.18
    wnt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    wnt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
    wnt.links.new(ns.outputs["Fac"], rmp.inputs["Fac"])
    wnt.links.new(rmp.outputs["Color"], wb.inputs["Base Color"])
    wnt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
    wnt.links.new(bp.outputs["Normal"], wb.inputs["Normal"])
    wnt.links.new(wb.outputs["BSDF"], wo.inputs["Surface"])
    mats["wood"] = m_wood

    m_water = bpy.data.materials.new("HeroLakeWater")
    lnt = m_water.node_tree
    lnt.nodes.clear()
    lo = lnt.nodes.new("ShaderNodeOutputMaterial")
    lb = lnt.nodes.new("ShaderNodeBsdfPrincipled")
    lb.inputs["Base Color"].default_value = (*optics["water_base"], 1.0)
    lb.inputs["Roughness"].default_value = 0.010
    lb.inputs["IOR"].default_value = 1.333
    if "Specular IOR Level" in lb.inputs:
        lb.inputs["Specular IOR Level"].default_value = 0.78
    if "Coat Weight" in lb.inputs:
        lb.inputs["Coat Weight"].default_value = 0.72
    if "Coat Roughness" in lb.inputs:
        lb.inputs["Coat Roughness"].default_value = 0.006
    ltc = lnt.nodes.new("ShaderNodeTexCoord")
    lns = lnt.nodes.new("ShaderNodeTexNoise")
    lns.inputs["Scale"].default_value = 18.0
    lns.inputs["Detail"].default_value = 3.0
    lbp = lnt.nodes.new("ShaderNodeBump")
    lbp.inputs["Strength"].default_value = 0.0045
    lbp.inputs["Distance"].default_value = 0.012
    lnt.links.new(ltc.outputs["Object"], lns.inputs["Vector"])
    lnt.links.new(lns.outputs["Fac"], lbp.inputs["Height"])
    lnt.links.new(lbp.outputs["Normal"], lb.inputs["Normal"])
    lnt.links.new(lb.outputs["BSDF"], lo.inputs["Surface"])
    mats["water"] = m_water

    m_stone = bpy.data.materials.new("WetRiverStone")
    sb = m_stone.node_tree.nodes["Principled BSDF"]
    sb.inputs["Base Color"].default_value = (0.075, 0.080, 0.088, 1.0)
    sb.inputs["Roughness"].default_value = 0.18
    if "Coat Weight" in sb.inputs:
        sb.inputs["Coat Weight"].default_value = 0.92
    mats["stone"] = m_stone

    m_sp = bpy.data.materials.new("CrystalSplashWater")
    spnt = m_sp.node_tree
    spnt.nodes.clear()
    spo = spnt.nodes.new("ShaderNodeOutputMaterial")
    spmix = spnt.nodes.new("ShaderNodeMixShader")
    spg = spnt.nodes.new("ShaderNodeBsdfGlass")
    spgl = spnt.nodes.new("ShaderNodeBsdfGlossy")
    spg.inputs["Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    spg.inputs["Roughness"].default_value = 0.015
    spg.inputs["IOR"].default_value = 1.333
    spgl.inputs["Color"].default_value = (1.0, 0.95, 0.86, 1.0)
    spgl.inputs["Roughness"].default_value = 0.08
    spmix.inputs["Fac"].default_value = 0.18
    spnt.links.new(spg.outputs["BSDF"], spmix.inputs[1])
    spnt.links.new(spgl.outputs["BSDF"], spmix.inputs[2])
    spnt.links.new(spmix.outputs["Shader"], spo.inputs["Surface"])
    mats["splash"] = m_sp

    # World Physical Sky with smooth dusk sapphire upper-sky zenith gradient
    # (gives 100% FRAMELESS transparent Manim animations crystal-clear readability with ZERO gray box!)
    world = bpy.data.worlds.new("RobotLakeFullWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    wout = nt.nodes.new("ShaderNodeOutputWorld")
    wbg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    for stype in ("MULTIPLE_SCATTERING", "NISHITA"):
        try:
            sky.sky_type = stype
            break
        except Exception:
            pass
    sky.sun_disc = True
    sky.sun_size = math.radians(1.6)
    sky.sun_intensity = 1.1
    sky.sun_elevation = math.radians(float(optics["sun_elevation_deg"]))
    sky.sun_rotation = math.radians(float(optics["sun_rotation_deg"]))
    sky.altitude = 400.0
    sky.air_density = float(optics["air"])
    if hasattr(sky, "aerosol_density"):
        sky.aerosol_density = float(optics["aerosol"])
    elif hasattr(sky, "dust_density"):
        sky.dust_density = float(optics["aerosol"])
    sky.ozone_density = float(optics["ozone"])

    # Smooth twilight deepening ONLY high in the upper sky (Z > 0.12) while keeping the sunset horizon 100% radiant!
    wtc = nt.nodes.new("ShaderNodeTexCoord")
    wsep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(wtc.outputs["Generated"], wsep.inputs["Vector"])
    wmap = nt.nodes.new("ShaderNodeMapRange")
    wmap.interpolation_type = "SMOOTHERSTEP"
    wmap.inputs["From Min"].default_value = 0.06
    wmap.inputs["From Max"].default_value = 0.56
    wmap.inputs["To Min"].default_value = 0.0
    wmap.inputs["To Max"].default_value = 0.76
    wmap.clamp = True
    nt.links.new(wsep.outputs["Z"], wmap.inputs["Value"])

    # Dynamic dusk transition: 0.25 during 4.5s hook -> 1.0 after hook so frameless Manim pops effortlessly!
    wmul = nt.nodes.new("ShaderNodeMath")
    wmul.operation = "MULTIPLY"
    wmul.inputs[1].default_value = 0.28
    nt.links.new(wmap.outputs["Result"], wmul.inputs[0])

    wmix = nt.nodes.new("ShaderNodeMix")
    wmix.data_type = "RGBA"
    wmix.inputs["B"].default_value = (0.008, 0.020, 0.056, 1.0)
    nt.links.new(wmul.outputs["Value"], wmix.inputs["Factor"])
    nt.links.new(sky.outputs["Color"], wmix.inputs["A"])

    wbg.inputs["Strength"].default_value = float(optics["bg_strength"])
    nt.links.new(wmix.outputs["Result"], wbg.inputs["Color"])
    nt.links.new(wbg.outputs["Background"], wout.inputs["Surface"])

    ldata = bpy.data.lights.new("WarmCloudBounce", type="AREA")
    ldata.energy = 28.0
    ldata.size = 2.6
    ldata.color = (1.0, 0.92, 0.84)
    lobj = bpy.data.objects.new("WarmCloudBounce", ldata)
    scene.collection.objects.link(lobj)
    lobj.location = (-2.4, -3.6, 2.4)
    lobj.rotation_euler = (Vector((-1.15, -1.05, 0.95)) - lobj.location).to_track_quat("-Z", "Y").to_euler()

    # Lake water mesh
    wx0, wx1, wy0, wy1 = -5.5, 11.5, -4.5, 13.5
    nx, ny = 200, 180
    xs = np.linspace(wx0, wx1, nx, dtype=np.float64)
    ys = np.linspace(wy0, wy1, ny, dtype=np.float64)
    xx, yy = np.meshgrid(xs, ys, indexing="xy")
    base_x, base_y = xx.ravel(), yy.ravel()

    def _ew(arr, lo, hi, m=1.6):
        w = np.clip((arr - lo) / m, 0.0, 1.0) * np.clip((hi - arr) / m, 0.0, 1.0)
        return w * w * (3.0 - 2.0 * w)

    edge_fade = _ew(base_x, wx0, wx1) * _ew(base_y, wy0, wy1)
    wverts = np.column_stack([base_x, base_y, np.zeros_like(base_x)]).tolist()
    wfaces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(ny - 1) for i in range(nx - 1)]
    wm = bpy.data.meshes.new("WaterInnerMesh")
    wm.from_pydata(wverts, [], wfaces)
    wm.polygons.foreach_set("use_smooth", [True] * len(wm.polygons))
    wm.update()
    water_obj = make_obj("WaterInner", wm, mats["water"])

    ov = [
        (-340.0, -60.0, 0.0), (340.0, -60.0, 0.0), (340.0, 320.0, 0.0), (-340.0, 320.0, 0.0),
        (wx0, wy0, 0.0), (wx1, wy0, 0.0), (wx1, wy1, 0.0), (wx0, wy1, 0.0),
    ]
    om = bpy.data.meshes.new("WaterOuterMesh")
    om.from_pydata(ov, [], [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    om.update()
    make_obj("WaterOuter", om, mats["water"])

    # Distant alpine mountains
    def _ridged(u_arr, seed=0.0):
        val = np.zeros_like(u_arr)
        amp, freq = 0.55, 1.0
        for oi in range(6):
            s = np.sin(u_arr * freq + seed * (oi + 1) * 1.73 + oi * 0.91)
            c = np.cos(u_arr * freq * 1.37 - seed * (oi + 1) * 1.11 + oi * 2.1)
            val += amp * ((1.0 - np.abs(0.65 * s + 0.35 * c)) ** 1.65)
            freq *= 2.08
            amp *= 0.48
        return val

    for m_name, y_dist, x_span, h_scale, m_col, seed in [
        ("ShoreLine", 132.0, 260.0, 2.0, (0.012, 0.018, 0.018), 5.1),
        ("MidAlps", 172.0, 320.0, 14.5, optics["mtn_near"], 1.4),
        ("FarAlps", 248.0, 420.0, 28.0, optics["mtn_far"], 3.7),
    ]:
        mnx, mny = 260, 8
        mxs = np.linspace(-x_span, x_span, mnx)
        mys = np.linspace(y_dist - 10.0, y_dist + 28.0, mny)
        u = mxs / (46.0 if h_scale > 5.0 else 10.0)
        skyline = _ridged(u, seed=seed)
        sun_x = -y_dist * math.tan(math.radians(float(optics["sun_rotation_deg"])))
        valley = 1.0 - 0.58 * np.exp(-((mxs - sun_x) / (0.28 * y_dist)) ** 2)
        mv = []
        for j, y in enumerate(mys):
            denv = math.sin((j / (mny - 1)) * math.pi) ** 0.75
            snoise = 0.90 + 0.20 * _ridged(u * 2.1 + j * 0.4, seed=seed + 7.0)
            mzs = np.maximum(-0.4, h_scale * skyline * valley * denv * snoise - 0.25)
            for i in range(mnx):
                mv.append((float(mxs[i]), float(y), float(mzs[i])))
        mf = [(j * mnx + i, j * mnx + i + 1, (j + 1) * mnx + i + 1, (j + 1) * mnx + i) for j in range(mny - 1) for i in range(mnx - 1)]
        mm = bpy.data.meshes.new(m_name + "Mesh")
        mm.from_pydata(mv, [], mf)
        mm.polygons.foreach_set("use_smooth", [True] * len(mm.polygons))
        mm.update()
        mmat = bpy.data.materials.new(m_name + "Mat")
        mbsdf = mmat.node_tree.nodes["Principled BSDF"]
        mbsdf.inputs["Base Color"].default_value = (*m_col, 1.0)
        mbsdf.inputs["Roughness"].default_value = 0.96
        make_obj(m_name, mm, mmat)

    # Weathered Cedar Wooden Pier
    pier = make_empty("LakesidePier")
    rng_p = np.random.default_rng(77)
    for i in range(12):
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        p = bpy.context.active_object
        p.parent = pier
        p.location = (-1.62 + rng_p.uniform(-0.025, 0.025), -2.80 + i * 0.228, PIER_TOP_Z - 0.024 + rng_p.uniform(-0.003, 0.003))
        p.scale = (1.95, 0.21, 0.048)
        bpy.ops.object.modifier_add(type="BEVEL")
        p.modifiers["Bevel"].width = 0.008
        p.modifiers["Bevel"].segments = 2
        p.data.materials.append(mats["wood"])
    for bx in (-2.30, -0.92):
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        bm_o = bpy.context.active_object
        bm_o.parent = pier
        bm_o.location = (bx, -1.55, PIER_TOP_Z - 0.095)
        bm_o.scale = (0.11, 2.85, 0.10)
        bm_o.data.materials.append(mats["wood"])
    for px, py, top_e in [(-0.72, -0.32, 0.26), (-0.72, -1.65, 0.08), (-0.72, -2.70, 0.08), (-2.35, -0.32, 0.34), (-2.35, -1.65, 0.08)]:
        ht = 0.75 + top_e
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.068, depth=ht)
        po = bpy.context.active_object
        po.parent = pier
        po.location = (px, py, PIER_TOP_Z + top_e - ht * 0.5)
        po.data.polygons.foreach_set("use_smooth", [True] * len(po.data.polygons))
        po.data.materials.append(mats["wood"])
    for sx, sy, sc in [(-0.88, -0.58, (0.06, 0.05, 0.018)), (-0.79, -0.66, (0.045, 0.038, 0.014))]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0)
        rk = bpy.context.active_object
        rk.parent = pier
        rk.location = (sx, sy, PIER_TOP_Z + sc[2] * 0.8)
        rk.scale = sc
        rk.data.polygons.foreach_set("use_smooth", [True] * len(rk.data.polygons))
        rk.data.materials.append(mats["stone"])

    # Ceramic-White IP Robot Rig (100% identical to robot_lakeside_skip)
    root = make_empty("VagentRobotRoot", loc=ROBOT_POS, rot=(0.0, 0.0, ROBOT_BASE_YAW))
    root.scale = (0.86, 0.86, 0.86)
    hips = make_empty("Hips", parent=root, loc=(0.0, 0.0, 0.68))
    make_obj("Pelvis", make_lathe("PelvisM", [(0.06, -0.095), (0.145, -0.025), (0.168, 0.055), (0.142, 0.115), (0.112, 0.135)], scale=(1.12, 0.86, 1.0)), mats["ceramic"], parent=hips)

    spine = make_empty("Spine", parent=hips, loc=(0.0, 0.0, 0.115))
    for b_i in range(3):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.112 - b_i * 0.004, minor_radius=0.017, major_segments=32, minor_segments=12)
        to = bpy.context.active_object
        to.parent = spine
        to.location = (0.0, 0.0, 0.022 + b_i * 0.028)
        to.scale = (1.04, 0.84, 1.0)
        to.data.polygons.foreach_set("use_smooth", [True] * len(to.data.polygons))
        to.data.materials.append(mats["joint"])

    chest = make_empty("Chest", parent=spine, loc=(0.0, 0.0, 0.105))
    make_obj("Torso", make_lathe("TorsoM", [(0.105, 0.0), (0.172, 0.065), (0.205, 0.165), (0.190, 0.255), (0.138, 0.305), (0.096, 0.320)], scale=(1.10, 0.84, 1.0)), mats["ceramic"], parent=chest)
    make_obj("Collar", make_lathe("CollarM", [(0.118, 0.275), (0.134, 0.312), (0.115, 0.342), (0.088, 0.342)], scale=(1.06, 0.94, 1.0)), mats["joint"], parent=chest)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=1.0)
    bp_o = bpy.context.active_object
    bp_o.parent = chest
    bp_o.location = (0.0, 0.165, 0.175)
    bp_o.scale = (0.11, 0.068, 0.14)
    bp_o.data.polygons.foreach_set("use_smooth", [True] * len(bp_o.data.polygons))
    bp_o.data.materials.append(mats["ceramic"])

    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.058, depth=0.020)
    ch = bpy.context.active_object
    ch.parent = chest
    ch.location = (0.0, -0.164, 0.175)
    ch.rotation_euler = Euler((math.pi * 0.5, 0.0, 0.0), "XYZ")
    ch.data.materials.append(mats["joint"])

    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=0.042)
    co = bpy.context.active_object
    co.parent = chest
    co.location = (0.0, -0.172, 0.175)
    co.scale = (1.0, 0.42, 1.0)
    co.data.polygons.foreach_set("use_smooth", [True] * len(co.data.polygons))
    co.data.materials.append(mats["glow"])

    neck = make_empty("Neck", parent=chest, loc=(0.0, 0.0, 0.318))
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.070, depth=0.082)
    nk = bpy.context.active_object
    nk.parent = neck
    nk.location = (0.0, 0.0, 0.036)
    nk.data.materials.append(mats["joint"])

    head = make_empty("Head", parent=neck, loc=(0.0, 0.0, 0.070))
    hr = 0.268
    bpy.ops.mesh.primitive_uv_sphere_add(segments=56, ring_count=36, radius=hr)
    hm = bpy.context.active_object
    hm.parent = head
    hm.location = (0.0, 0.0, 0.242)
    hm.scale = (1.14, 0.98, 0.92)
    hm.data.polygons.foreach_set("use_smooth", [True] * len(hm.data.polygons))
    hm.data.materials.append(mats["ceramic"])

    make_obj("VisorBezel", create_visor_patch("VB", hr * 1.010, math.radians(68.0), math.radians(46.0), math.radians(130.0)), mats["joint"], parent=head, loc=(0.0, 0.0, 0.238))
    make_obj("VisorScreen", create_visor_patch("VS", hr * 1.022, math.radians(61.0), math.radians(52.0), math.radians(124.0)), mats["visor"], parent=head, loc=(0.0, 0.0, 0.238))

    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.026, depth=0.028)
    ab = bpy.context.active_object
    ab.parent = head
    ab.location = (0.0, 0.02, 0.482)
    ab.data.materials.append(mats["trim"])
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.011, depth=0.11)
    as_o = bpy.context.active_object
    as_o.parent = head
    as_o.location = (0.0, 0.045, 0.538)
    as_o.rotation_euler = Euler((math.radians(-24.0), 0.0, 0.0), "XYZ")
    as_o.data.materials.append(mats["trim"])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.024)
    at = bpy.context.active_object
    at.parent = head
    at.location = (0.0, 0.068, 0.592)
    at.data.polygons.foreach_set("use_smooth", [True] * len(at.data.polygons))
    at.data.materials.append(mats["glow"])

    for side in (-1, 1):
        ear = make_empty(f"Ear_{side}", parent=head, loc=(side * 0.302, 0.010, 0.240))
        bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.068, depth=0.036)
        ec = bpy.context.active_object
        ec.parent = ear
        ec.rotation_euler = Euler((0.0, math.pi * 0.5, 0.0), "XYZ")
        ec.data.materials.append(mats["ceramic"])
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.045, depth=0.044)
        ei = bpy.context.active_object
        ei.parent = ear
        ei.rotation_euler = Euler((0.0, math.pi * 0.5, 0.0), "XYZ")
        ei.data.materials.append(mats["joint"])
        bpy.ops.mesh.primitive_torus_add(major_radius=0.046, minor_radius=0.006, major_segments=28, minor_segments=10)
        er = bpy.context.active_object
        er.parent = ear
        er.location = (side * 0.022, 0.0, 0.0)
        er.rotation_euler = Euler((0.0, math.pi * 0.5, 0.0), "XYZ")
        er.data.materials.append(mats["glow"])

    arms: dict[str, dict[str, Any]] = {}
    for arm_name, side in (("right", -1), ("left", 1)):
        sh = make_empty(f"Sh_{arm_name}", parent=chest, loc=(side * 0.242, 0.0, 0.240))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.052)
        bpy.context.active_object.parent = sh
        bpy.context.active_object.data.materials.append(mats["joint"])
        make_obj(f"UA_{arm_name}", make_limb(f"UAM_{arm_name}", 0.056, 0.054, 0.045, 0.225), mats["ceramic"], parent=sh)
        elb = make_empty(f"Elb_{arm_name}", parent=sh, loc=(0.0, 0.0, -0.230))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.044)
        bpy.context.active_object.parent = elb
        bpy.context.active_object.data.materials.append(mats["joint"])
        make_obj(f"FA_{arm_name}", make_limb(f"FAM_{arm_name}", 0.046, 0.054, 0.050, 0.215, flare=1.08), mats["ceramic"], parent=elb)
        hnd = make_empty(f"Hnd_{arm_name}", parent=elb, loc=(0.0, 0.0, -0.235))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.050)
        pm = bpy.context.active_object
        pm.parent = hnd
        pm.scale = (1.02, 0.56, 1.24)
        pm.data.polygons.foreach_set("use_smooth", [True] * len(pm.data.polygons))
        pm.data.materials.append(mats["ceramic"])
        # Cute Pixar-style sculpted thumb so open-palm-up & sky-pointing gestures read clearly!
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.022)
        th = bpy.context.active_object
        th.parent = hnd
        th.location = (-side * 0.044, -0.016, -0.012)
        th.scale = (1.15, 0.78, 1.45)
        th.rotation_euler = Euler((math.radians(-18.0), side * math.radians(28.0), 0.0), "XYZ")
        th.data.polygons.foreach_set("use_smooth", [True] * len(th.data.polygons))
        th.data.materials.append(mats["ceramic"])
        grip = make_empty(f"Grip_{arm_name}", parent=hnd, loc=(0.0, -0.04, -0.045))
        arms[arm_name] = {"shoulder": sh, "elbow": elb, "hand": hnd, "grip": grip}

    legs: dict[str, dict[str, Any]] = {}
    for leg_name, side in (("right", -1), ("left", 1)):
        hp = make_empty(f"Hip_{leg_name}", parent=hips, loc=(side * 0.118, 0.0, -0.055))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.054)
        bpy.context.active_object.parent = hp
        bpy.context.active_object.data.materials.append(mats["joint"])
        make_obj(f"Th_{leg_name}", make_limb(f"ThM_{leg_name}", 0.072, 0.068, 0.056, 0.255), mats["ceramic"], parent=hp)
        kn = make_empty(f"Kn_{leg_name}", parent=hp, loc=(0.0, 0.0, -0.262))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.050)
        bpy.context.active_object.parent = kn
        bpy.context.active_object.data.materials.append(mats["joint"])
        make_obj(f"Shn_{leg_name}", make_limb(f"ShnM_{leg_name}", 0.058, 0.068, 0.074, 0.265, flare=1.12), mats["ceramic"], parent=kn)
        ft = make_empty(f"Ft_{leg_name}", parent=kn, loc=(0.0, -0.025, -0.310))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.088)
        bt = bpy.context.active_object
        bt.parent = ft
        bt.scale = (0.95, 1.48, 0.62)
        bt.data.polygons.foreach_set("use_smooth", [True] * len(bt.data.polygons))
        bt.data.materials.append(mats["ceramic"])
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.082, depth=0.024)
        sl = bpy.context.active_object
        sl.parent = ft
        sl.location = (0.0, -0.01, -0.044)
        sl.scale = (0.95, 1.45, 1.0)
        sl.data.materials.append(mats["joint"])
        legs[leg_name] = {"hip": hp, "knee": kn, "foot": ft}

    rig = {"root": root, "hips": hips, "spine": spine, "chest": chest, "head": head, "arms": arms, "legs": legs}

    t_ws = float(plan["t_windup_start"])
    t_wp = float(plan["t_windup_peak"])
    t_rel = float(plan["t_release"])
    t_st0 = float(plan["t_stand_start"])
    t_st1 = float(plan["t_stand_end"])
    t_ch0 = float(plan["t_cheer_start"])
    t_ch1 = float(plan["t_cheer_end"])
    t_tu0 = float(plan["t_turn_start"])
    t_tu1 = float(plan["t_turn_end"])
    g_eff = float(plan["g_eff"])
    ground_neutral = 0.055 + 0.262 + 0.366

    gesture_cues: list[dict[str, Any]] = list(spec.get("gesture_cues") or [])

    def _smootherstep(a: float, b: float, x: float) -> float:
        u = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
        return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)

    def _eval_semantic_pose(gesture: str, u: float, step_i: int, t: float, mouth: float) -> dict[str, Any]:
        """Compute full-body 22-DOF TED-talk presenter pose (degrees & meters) for one semantic archetype.

        Verified rig axes:
          - Robot faces -Y (camera). Right arm = -X (viewer left), Left arm = +X (viewer right).
          - arm rx < 0 raises arm FORWARD/UP (-90° = straight fwd, -142° = high sky point!).
          - arm ry > 0 moves arm toward -X (viewer left); ry < 0 moves arm toward +X (viewer right).
          - hips/spine/head rz > 0 turns toward +X (viewer right); rz < 0 turns toward -X (viewer left).
          - head rx < 0 looks UP toward sky diagram; spine rx > 0 leans gently forward.
        """
        em = 0.35 + 0.65 * mouth
        # Smooth bell pulse inside each cue so gesture rises into peak hold & breathes organically
        arc = math.sin(max(0.0, min(1.0, u)) * math.pi)
        pulse = 0.65 + 0.35 * arc
        nod = 2.8 * math.sin(t * 2.1) * em

        # Base natural relaxed asymmetric presenter stance (zero mechanical symmetry!)
        p: dict[str, Any] = {
            "hips_x": 0.0,
            "hips_z_add": 0.0,
            "hips_yaw": -10.0,  # cancels ROBOT_BASE_YAW=+12° so robot faces camera naturally
            "spine_rx": 2.0 + 1.8 * mouth,
            "spine_ry": 0.0,
            "spine_rz": 0.0,
            "head_rx": -1.5 - 2.2 * mouth + nod,
            "head_ry": 2.0 * math.sin(t * 0.8),
            "head_rz": 0.0,
            "r_sh": (-16.0, 10.0, 0.0),
            "r_elb": (-34.0, 0.0, 0.0),
            "r_hnd": (0.0, 0.0, 0.0),
            "l_sh": (-12.0, -10.0, 0.0),
            "l_elb": (-26.0, 0.0, 0.0),
            "l_hnd": (0.0, 0.0, 0.0),
            "r_leg_x": 0.0,
            "l_leg_x": 0.0,
            "gaze": "cam",
        }

        if gesture == "rest":
            return p
        if gesture == "step_forward":
            p.update({"spine_rx": 5 + 5 * arc, "hips_x": -0.035 * arc,
                      "head_rx": -5 * arc, "r_sh": (-28.0 - 33 * arc, 18.0, -8.0),
                      "r_elb": (-32.0, 0.0, -23.0), "l_sh": (-8.0, -12.0, 8.0),
                      "r_leg_x": -8 * arc, "l_leg_x": 4 * arc})
        elif gesture == "greet":
            p.update({"r_sh": (-131., -36., -18.), "r_elb": (-26.-22.*math.sin(t*6.5), 0., -28.),
                      "r_hnd": (12., 0., 14.*math.sin(t*6.5)), "gaze": "happy"})
        elif gesture == "sky_point_right":
            # Body turns ~24° side-on, shifts weight, right arm sweeps HIGH & OUTWARD (-X, clear of head!) pointing at sky graphic!
            # Note: in XYZ Euler, when rx < -90° (+Z up), ry < 0 abducts OUTWARD to -X (viewer's left)!
            glance = _smootherstep(0.08, 0.28, u) * (1.0 - _smootherstep(0.62, 0.86, u))
            p.update({
                "hips_x": 0.055 * pulse,
                "hips_yaw": -10.0 - 18.0 * pulse,
                "spine_rx": -5.0 * pulse,
                "spine_ry": 6.0 * pulse,
                "spine_rz": -12.0 * pulse,
                "head_rx": -16.0 * glance - 3.5 * mouth + nod * 0.6,
                "head_ry": -5.0 * pulse,
                "head_rz": 18.0 * pulse - 8.0 * glance,
                "r_sh": (-144.0 - 8.0 * em * pulse, -38.0 - 6.0 * pulse, -14.0),
                "r_elb": (-14.0 - 6.0 * math.sin(t * 2.2) * em, 0.0, -18.0),
                "r_hnd": (-18.0, 0.0, 12.0),
                "l_sh": (-14.0, -16.0, 0.0),
                "l_elb": (-34.0, 0.0, 0.0),
                "l_hnd": (8.0, 0.0, 0.0),
                "r_leg_x": -6.0 * pulse,
                "l_leg_x": 4.0 * pulse,
                "gaze": "up_r" if glance > 0.30 else "cam",
            })
        elif gesture == "sky_point_left":
            # Mirror 3/4 turn pointing HIGH & OUTWARD (+X, clear of head!) toward upper-right sky graphic!
            glance = _smootherstep(0.08, 0.28, u) * (1.0 - _smootherstep(0.62, 0.86, u))
            p.update({
                "hips_x": -0.055 * pulse,
                "hips_yaw": -10.0 + 18.0 * pulse,
                "spine_rx": -5.0 * pulse,
                "spine_ry": -6.0 * pulse,
                "spine_rz": 12.0 * pulse,
                "head_rx": -16.0 * glance - 3.5 * mouth + nod * 0.6,
                "head_ry": 5.0 * pulse,
                "head_rz": -18.0 * pulse + 8.0 * glance,
                "l_sh": (-144.0 - 8.0 * em * pulse, 38.0 + 6.0 * pulse, 14.0),
                "l_elb": (-14.0 - 6.0 * math.sin(t * 2.2) * em, 0.0, 18.0),
                "l_hnd": (-18.0, 0.0, -12.0),
                "r_sh": (-14.0, 16.0, 0.0),
                "r_elb": (-34.0, 0.0, 0.0),
                "r_hnd": (8.0, 0.0, 0.0),
                "r_leg_x": 4.0 * pulse,
                "l_leg_x": -6.0 * pulse,
                "gaze": "up_l" if glance > 0.30 else "cam",
            })
        elif gesture == "sky_sweep_arc":
            # Sweeping elevated soaring arc across the upper sky following the flying car!
            # Right arm starts high-left (-X, ry=-48°) and gracefully arcs high upward across sky (-14°) while left arm opens wide!
            sweep = _smootherstep(0.06, 0.92, u)
            ang_y = _lerp(-48.0, -14.0, sweep)
            p.update({
                "hips_x": _lerp(-0.045, 0.055, sweep),
                "hips_yaw": -10.0 + _lerp(-16.0, 14.0, sweep),
                "spine_rx": -5.5 * pulse,
                "spine_ry": _lerp(6.0, -5.0, sweep),
                "spine_rz": _lerp(-12.0, 12.0, sweep),
                "head_rx": -14.0 * (0.45 + 0.55 * arc) - 2.0 * mouth,
                "head_ry": _lerp(-5.0, 5.0, sweep),
                "head_rz": _lerp(-10.0, 12.0, sweep) * 0.6,
                "r_sh": (-136.0 - 12.0 * arc, ang_y, -12.0),
                "r_elb": (-18.0 + 6.0 * arc, 0.0, -24.0),
                "r_hnd": (-16.0, 0.0, 15.0),
                "l_sh": (-28.0 - 18.0 * sweep, -20.0 - 14.0 * sweep, 14.0 * sweep),
                "l_elb": (-42.0, 0.0, 28.0 * sweep),
                "l_hnd": (14.0, 0.0, 0.0),
                "r_leg_x": -4.0 * pulse,
                "l_leg_x": 4.0 * pulse,
                "gaze": "up_r" if sweep < 0.48 else ("up_l" if sweep > 0.62 else "cam"),
            })
        elif gesture == "open_world_palms":
            # Proud lifted chest, BOTH arms sweep wide & forward with PALMS ROTATED UPWARD presenting the world!
            open_w = 0.72 + 0.28 * arc
            p.update({
                "hips_x": 0.015 * math.sin(t * 1.1),
                "hips_z_add": 0.012 * open_w,
                "hips_yaw": -10.0 + 3.0 * math.sin(t * 0.9),
                "spine_rx": -4.0 * open_w + 2.0 * mouth,
                "spine_ry": 1.8 * math.sin(t * 0.9),
                "spine_rz": 0.0,
                "head_rx": -4.5 * open_w - 2.5 * mouth + nod,
                "head_ry": 3.0 * math.sin(t * 1.0),
                "head_rz": 0.0,
                # Both arms open wide (~38° outward), forearms forward & supinated palms-up!
                "r_sh": (-56.0 - 10.0 * em, 38.0 * open_w, -32.0 * open_w),
                "r_elb": (-46.0 - 8.0 * em, 0.0, -68.0 * open_w),
                "r_hnd": (24.0 * open_w, 0.0, -20.0 * open_w),
                "l_sh": (-56.0 - 10.0 * em, -38.0 * open_w, 32.0 * open_w),
                "l_elb": (-46.0 - 8.0 * em, 0.0, 68.0 * open_w),
                "l_hnd": (24.0 * open_w, 0.0, 20.0 * open_w),
                "r_leg_x": -3.0 * open_w,
                "l_leg_x": -3.0 * open_w,
                "gaze": "cam",
            })
        elif gesture == "compare_left_right":
            # Dynamic TED-talk A-vs-B weight shift: left palm presents A, then pivots right presenting B!
            side_b = _smootherstep(0.42, 0.62, u)
            a_w = 1.0 - side_b
            b_w = side_b
            p.update({
                "hips_x": _lerp(-0.055, 0.055, side_b),
                "hips_yaw": -10.0 + _lerp(-14.0, 14.0, side_b),
                "spine_rx": 3.0 + 2.0 * mouth,
                "spine_ry": _lerp(5.5, -5.5, side_b),
                "spine_rz": _lerp(-8.0, 8.0, side_b),
                "head_rx": -2.0 - 2.5 * mouth + nod,
                "head_ry": _lerp(-4.5, 4.5, side_b),
                "head_rz": _lerp(12.0, -12.0, side_b),
                "r_sh": (-58.0 * a_w - 18.0 * b_w - 6.0 * em, 34.0 * a_w + 12.0 * b_w, -24.0 * a_w),
                "r_elb": (-54.0 * a_w - 30.0 * b_w, 0.0, -58.0 * a_w),
                "r_hnd": (22.0 * a_w, 0.0, -14.0 * a_w),
                "l_sh": (-18.0 * a_w - 64.0 * b_w - 6.0 * em, -12.0 * a_w - 36.0 * b_w, 24.0 * b_w),
                "l_elb": (-30.0 * a_w - 52.0 * b_w, 0.0, 58.0 * b_w),
                "l_hnd": (22.0 * b_w, 0.0, 14.0 * b_w),
                "r_leg_x": -6.0 * a_w + 3.0 * b_w,
                "l_leg_x": 3.0 * a_w - 6.0 * b_w,
                "gaze": "cam",
            })
        elif gesture == "count_sequence":
            # Crisp 3-beat ascending presentation (step 0: left -> step 1: center -> step 2: right/high!)
            s_idx = int(step_i) % 3
            beat = 0.5 + 0.5 * math.sin(min(1.0, u * 1.4) * math.pi)
            if s_idx == 0:
                p.update({
                    "hips_x": -0.045, "hips_yaw": -20.0, "spine_rz": -6.0, "head_rz": 12.0,
                    "r_sh": (-66.0 - 12.0 * beat, 34.0, -18.0), "r_elb": (-48.0, 0.0, -50.0), "r_hnd": (18.0, 0.0, 0.0),
                    "l_sh": (-14.0, -12.0, 0.0), "l_elb": (-28.0, 0.0, 0.0),
                })
            elif s_idx == 1:
                p.update({
                    "hips_x": 0.0, "hips_yaw": -10.0, "spine_rz": 0.0, "head_rz": 0.0,
                    "r_sh": (-78.0 - 12.0 * beat, 12.0, -10.0), "r_elb": (-44.0, 0.0, -55.0), "r_hnd": (20.0, 0.0, 0.0),
                    "l_sh": (-34.0, -18.0, 10.0), "l_elb": (-46.0, 0.0, 35.0),
                })
            else:
                p.update({
                    "hips_x": 0.048, "hips_yaw": 4.0, "spine_rz": 7.0, "head_rz": -8.0, "head_rx": -10.0 - 2.0 * mouth,
                    "l_sh": (-128.0 - 14.0 * beat, 34.0, 18.0), "l_elb": (-20.0, 0.0, 42.0), "l_hnd": (12.0, 0.0, 0.0),
                    "r_sh": (-38.0, 22.0, -12.0), "r_elb": (-48.0, 0.0, -35.0),
                    "gaze": "up_l" if beat > 0.55 else "cam",
                })
        elif gesture == "think_ponder":
            # Classic thoughtful stance: weight back-right, head tilted curiously, right hand raised near chin!
            p.update({
                "hips_x": -0.045 * pulse,
                "hips_yaw": -10.0 - 8.0 * pulse,
                "spine_rx": 3.5 * pulse,
                "spine_ry": 5.0 * pulse,
                "spine_rz": -5.0 * pulse,
                "head_rx": -4.0 - 2.0 * mouth,
                "head_ry": 8.5 * pulse,
                "head_rz": 10.0 * pulse,
                "r_sh": (-72.0 * pulse, -14.0 * pulse, 22.0 * pulse),
                "r_elb": (-108.0 * pulse, 0.0, 24.0 * pulse),
                "r_hnd": (-12.0, 0.0, 0.0),
                "l_sh": (-24.0, -8.0, -16.0),
                "l_elb": (-68.0, 0.0, -20.0),
                "r_leg_x": 5.0 * pulse,
                "l_leg_x": -6.0 * pulse,
                "gaze": "think" if u < 0.65 else "cam",
            })
        elif gesture == "frame_emphasize":
            # Both hands framing a crisp central box in front of chest with firm affirmative nods!
            p.update({
                "hips_x": 0.0,
                "hips_yaw": -10.0,
                "spine_rx": 5.5 + 3.0 * mouth,
                "spine_ry": 0.0,
                "spine_rz": 0.0,
                "head_rx": 1.5 - 3.5 * mouth + nod * 1.3,
                "r_sh": (-46.0 - 10.0 * em, 16.0, -8.0),
                "r_elb": (-76.0 - 8.0 * em, 0.0, -18.0),
                "r_hnd": (0.0, 0.0, 0.0),
                "l_sh": (-46.0 - 10.0 * em, -16.0, 8.0),
                "l_elb": (-76.0 - 8.0 * em, 0.0, 18.0),
                "l_hnd": (0.0, 0.0, 0.0),
                "r_leg_x": -4.0,
                "l_leg_x": -4.0,
                "gaze": "cam",
            })
        elif gesture == "look_back_check":
            # Literal two-beat acting: turns body & head ~38° looking back over shoulder,
            # then turns cleanly back and sweeps right arm HIGH & OUTWARD (-X) pointing at the intact building!
            turn_away = _smootherstep(0.05, 0.24, u) * (1.0 - _smootherstep(0.42, 0.58, u))
            check_up = _smootherstep(0.52, 0.70, u) * (1.0 - _smootherstep(0.90, 1.0, u))
            rest_w = max(0.0, 1.0 - turn_away - check_up)
            p.update({
                "hips_x": -0.045 * turn_away + 0.045 * check_up,
                "hips_yaw": -10.0 - 26.0 * turn_away - 14.0 * check_up,
                "spine_rx": 3.5 * turn_away - 5.0 * check_up,
                "spine_ry": 5.5 * turn_away + 5.0 * check_up,
                "spine_rz": -26.0 * turn_away - 10.0 * check_up,
                "head_rx": -2.0 * turn_away - 15.0 * check_up - 2.0 * mouth,
                "head_ry": -6.0 * turn_away - 4.0 * check_up,
                "head_rz": -30.0 * turn_away + 14.0 * check_up,
                "r_sh": (
                    -32.0 * turn_away - 144.0 * check_up - 16.0 * rest_w,
                    14.0 * turn_away - 38.0 * check_up + 10.0 * rest_w,
                    -14.0 * check_up,
                ),
                "r_elb": (-48.0 * turn_away - 14.0 * check_up - 32.0 * rest_w, 0.0, -18.0 * check_up),
                "r_hnd": (-16.0 * check_up, 0.0, 12.0 * check_up),
                "l_sh": (-18.0, -16.0, 0.0),
                "l_elb": (-38.0, 0.0, 0.0),
                "r_leg_x": -8.0 * turn_away - 5.0 * check_up,
                "l_leg_x": 6.0 * turn_away + 4.0 * check_up,
                "gaze": "up_r" if check_up > 0.30 else "cam",
            })
        elif gesture == "push_physics":
            # Literal 3/4-profile physical acting: coils slightly left, then pivots 3/4 toward viewer's right
            # pushing BOTH upright palms cleanly forward-right in crisp un-foreshortened silhouette!
            coil = _smootherstep(0.04, 0.22, u) * (1.0 - _smootherstep(0.24, 0.38, u))
            push = _smootherstep(0.24, 0.50, u) * (1.0 - _smootherstep(0.76, 0.96, u))
            rest_w = max(0.0, 1.0 - coil - push)
            p.update({
                "hips_x": -0.05 * coil + 0.065 * push,
                "hips_yaw": -10.0 - 16.0 * coil + 34.0 * push,
                "spine_rx": -3.5 * coil + 13.0 * push,
                "spine_ry": 5.0 * coil - 7.0 * push,
                "spine_rz": -14.0 * coil + 24.0 * push,
                "head_rx": -2.0 * push - 2.0 * mouth,
                "head_ry": -4.0 * push,
                "head_rz": 12.0 * coil - 26.0 * push,
                # Both arms extend cleanly in 3/4 profile pushing an object across the frame!
                "r_sh": (-34.0 * coil - 84.0 * push - 18.0 * rest_w, 16.0 * coil - 12.0 * push + 10.0 * rest_w, -8.0 * push),
                "r_elb": (-94.0 * coil - 14.0 * push - 34.0 * rest_w, 0.0, -16.0 * push),
                "r_hnd": (-58.0 * push, 0.0, 0.0),
                "l_sh": (-28.0 * coil - 82.0 * push - 14.0 * rest_w, -14.0 * coil - 28.0 * push - 10.0 * rest_w, 8.0 * push),
                "l_elb": (-84.0 * coil - 18.0 * push - 30.0 * rest_w, 0.0, 16.0 * push),
                "l_hnd": (-56.0 * push, 0.0, 0.0),
                "r_leg_x": 6.0 * coil - 12.0 * push,
                "l_leg_x": -5.0 * coil + 10.0 * push,
                "gaze": "cam",
            })
        elif gesture == "heart_sincere":
            # Warm sincere lean toward viewer: right hand draws to glowing cyan chest core, then opens gently outward!
            to_heart = _smootherstep(0.05, 0.35, u) * (1.0 - _smootherstep(0.55, 0.80, u))
            open_out = _smootherstep(0.55, 0.88, u)
            p.update({
                "hips_x": 0.0,
                "hips_yaw": -10.0,
                "spine_rx": 6.0 * to_heart - 2.5 * open_out + 2.0 * mouth,
                "spine_ry": 2.5 * to_heart,
                "head_rx": -2.0 - 2.5 * mouth + nod,
                "head_ry": -5.0 * to_heart + 3.0 * open_out,
                "r_sh": (-42.0 * to_heart - 58.0 * open_out, -24.0 * to_heart + 34.0 * open_out, 36.0 * to_heart - 28.0 * open_out),
                "r_elb": (-94.0 * to_heart - 44.0 * open_out, 0.0, 42.0 * to_heart - 60.0 * open_out),
                "r_hnd": (22.0 * open_out, 0.0, -16.0 * open_out),
                "l_sh": (-16.0 * to_heart - 54.0 * open_out, -12.0 * to_heart - 34.0 * open_out, 28.0 * open_out),
                "l_elb": (-34.0 * to_heart - 44.0 * open_out, 0.0, 60.0 * open_out),
                "l_hnd": (22.0 * open_out, 0.0, 16.0 * open_out),
                "gaze": "happy" if open_out > 0.35 else "cam",
            })
        elif gesture == "conversational_left":
            p.update({
                "hips_x": 0.032 * pulse,
                "hips_yaw": -10.0 + 8.0 * pulse,
                "spine_rx": 3.5 + 2.5 * mouth,
                "spine_ry": -3.5 * pulse,
                "spine_rz": 5.0 * pulse,
                "head_rz": -6.0 * pulse,
                "l_sh": (-48.0 - 14.0 * em, -22.0 - 8.0 * arc, 16.0),
                "l_elb": (-58.0 - 12.0 * em, 0.0, 46.0),
                "l_hnd": (16.0, 0.0, 10.0),
                "r_sh": (-12.0, 12.0, 0.0),
                "r_elb": (-28.0, 0.0, 0.0),
            })
        else:  # conversational_right
            p.update({
                "hips_x": -0.032 * pulse,
                "hips_yaw": -10.0 - 8.0 * pulse,
                "spine_rx": 3.5 + 2.5 * mouth,
                "spine_ry": 3.5 * pulse,
                "spine_rz": -5.0 * pulse,
                "head_rz": 6.0 * pulse,
                "r_sh": (-48.0 - 14.0 * em, 22.0 + 8.0 * arc, -16.0),
                "r_elb": (-58.0 - 12.0 * em, 0.0, -46.0),
                "r_hnd": (16.0, 0.0, -10.0),
                "l_sh": (-12.0, -12.0, 0.0),
                "l_elb": (-28.0, 0.0, 0.0),
            })
        return p

    def _blend_pose(a: dict[str, Any], b: dict[str, Any], w: float) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, va in a.items():
            vb = b[k]
            if isinstance(va, tuple):
                out[k] = tuple(_lerp(va[i], vb[i], w) for i in range(len(va)))
            elif isinstance(va, (int, float)):
                out[k] = _lerp(float(va), float(vb), w)
            else:
                out[k] = vb if w >= 0.5 else va
        return out

    directed = bool(gesture_cues) and all("accent" in cue for cue in gesture_cues)
    accents = [cue["motion"] for cue in gesture_cues if cue.get("motion")]
    if directed or spec.get("dance_cues"):
        # Headless Blender has a separate interpreter from the editable install.
        src = str(Path(_REPO_ROOT) / "src")
        if src not in sys.path:
            sys.path.insert(0, src)
        from vagent.motions.timeline import speech_layers

    def _directed_pose(t: float, mouth: float) -> dict[str, Any]:
        pose = _eval_semantic_pose("rest", 0, 0, t, mouth)
        for cue, u, weight in speech_layers(gesture_cues, t):
            active = _eval_semantic_pose(cue["gesture"], u, cue["step"], t, mouth)
            focus = math.exp(-((t - cue["accent"]) / 0.18) ** 2)
            if cue["intent"] == "question":
                active["head_ry"] += 5.0 * focus
            elif cue["intent"] == "takeaway":
                active["spine_rx"] += 5.0 * focus
            elif cue["intent"] in ("discovery", "welcome"):
                active["head_rx"] -= 6.0 * focus
            elif cue["gesture"] != "rest":
                active["head_rx"] += 3.0 * focus
            pose = _blend_pose(pose, active, weight)
        return pose

    def _sample_talking_pose(t: float, mouth: float) -> dict[str, Any]:
        if directed:
            return _directed_pose(t, mouth)
        if not gesture_cues:
            return _eval_semantic_pose("conversational_right", (t % 4.0) / 4.0, 0, t, mouth)
        # Find active cue + smooth 0.42s C2 crossfade across cue transitions!
        idx = 0
        for i, c in enumerate(gesture_cues):
            if t >= float(c["start"]):
                idx = i
            else:
                break
        cur = gesture_cues[idx]
        c_st, c_en = float(cur["start"]), float(cur["end"])
        u = max(0.0, min(1.0, (t - c_st) / max(0.25, c_en - c_st)))
        pose_cur = _eval_semantic_pose(cur["gesture"], u, int(cur.get("step", 0)), t, mouth)

        blend_s = 0.44
        if idx > 0 and (t - c_st) < blend_s:
            prev = gesture_cues[idx - 1]
            pose_prev = _eval_semantic_pose(prev["gesture"], 1.0, int(prev.get("step", 0)), t, mouth)
            w = _smootherstep(0.0, blend_s, t - c_st)
            return _blend_pose(pose_prev, pose_cur, w)
        return pose_cur

    def pose_robot(t: float, mouth: float):
        # Smoothly blend from Phase 1 (stone-skipping hook) into Phase 2 (semantic full-body talking presenter!)
        p_talk = _smoothstep(hook_dur - 0.55, hook_dur + 0.65, t)
        # A serious closing observation should retain its own gesture.
        is_ending = 0.0 if directed else _smoothstep(total_dur - 3.2, total_dur - 1.6, t)

        # Phase 1 biomechanics (exact beloved stone-skipping hook)
        p_step_in = _smoothstep(t_ws, t_wp - 0.04, t)
        p_stand_up = _smoothstep(t_st0, t_st1, t)
        lunge = p_step_in * (1.0 - p_stand_up)

        p_coil = _smoothstep(t_ws + 0.04, t_wp, t)
        p_whip_body = _smoothstep(t_wp - 0.02, t_rel + 0.02, t)
        p_whip_arm = _smoothstep(t_wp + 0.04, t_rel + 0.05, t)
        p_follow_settle = _smoothstep(t_rel + 0.18, t_st1, t)
        p_cheer = _smoothstep(t_ch0, t_ch1, t) * (1.0 - p_talk)
        p_turn_cam = _smoothstep(t_tu0, t_tu1, t) * (1.0 - p_talk)

        # Sample semantic full-body talking pose for Phase 2
        tp = _sample_talking_pose(t, mouth)
        if is_ending > 0.01:
            wave_pose = {
                "hips_x": 0.0, "hips_z_add": 0.010, "hips_yaw": -10.0,
                "spine_rx": -3.0, "spine_ry": -3.0, "spine_rz": 0.0,
                "head_rx": -4.0, "head_ry": 5.0 * math.sin(t * 2.4), "head_rz": 0.0,
                "r_sh": (-134.0, -36.0, -18.0),
                "r_elb": (-26.0 - 22.0 * math.sin(t * 6.5), 0.0, -28.0),
                "r_hnd": (12.0, 0.0, 14.0 * math.sin(t * 6.5)),
                "l_sh": (-26.0, -20.0, 10.0), "l_elb": (-38.0, 0.0, 20.0), "l_hnd": (10.0, 0.0, 0.0),
                "r_leg_x": 0.0, "l_leg_x": 0.0, "gaze": "happy",
            }
            tp = _blend_pose(tp, wave_pose, is_ending)

        # Grounded legs: Phase 1 lunge + Phase 2 natural micro knee/hip weight shifts keeping boots flush on pier!
        r_hip_x = math.radians(-46.0) * lunge + math.radians(tp["r_leg_x"]) * p_talk
        r_hip_y = math.radians(-8.0) * lunge - math.radians(tp["hips_x"] * 55.0) * p_talk
        r_knee_x = math.radians(46.0) * lunge + math.radians(max(0.0, -tp["r_leg_x"]) * 1.15) * p_talk
        r_foot_x = -(r_hip_x + r_knee_x)

        l_hip_x = math.radians(28.0) * lunge + math.radians(tp["l_leg_x"]) * p_talk
        l_hip_y = math.radians(6.0) * lunge - math.radians(tp["hips_x"] * 55.0) * p_talk
        l_knee_x = math.radians(6.0) * lunge + math.radians(max(0.0, -tp["l_leg_x"]) * 1.15) * p_talk
        l_foot_x = -(l_hip_x + l_knee_x) + math.radians(10.0) * p_whip_body * (1.0 - p_stand_up)

        rig["legs"]["right"]["hip"].rotation_euler = Euler((r_hip_x, r_hip_y, 0.0), "XYZ")
        rig["legs"]["right"]["knee"].rotation_euler = Euler((r_knee_x, 0.0, 0.0), "XYZ")
        rig["legs"]["right"]["foot"].rotation_euler = Euler((r_foot_x, 0.0, 0.0), "XYZ")
        rig["legs"]["left"]["hip"].rotation_euler = Euler((l_hip_x, l_hip_y, 0.0), "XYZ")
        rig["legs"]["left"]["knee"].rotation_euler = Euler((l_knee_x, 0.0, 0.0), "XYZ")
        rig["legs"]["left"]["foot"].rotation_euler = Euler((l_foot_x, 0.0, 0.0), "XYZ")

        drop_r = 0.055 + 0.262 * math.cos(r_hip_x) + 0.366 * math.cos(r_hip_x + r_knee_x)
        drop_l = 0.055 + 0.262 * math.cos(l_hip_x) + 0.366 * math.cos(l_hip_x + l_knee_x)
        ground_z = max(drop_r, drop_l)

        breath = 0.009 * math.sin(t * 2.2) * (1.0 - 0.7 * lunge)
        happy_hop = 0.026 * math.sin(max(0.0, t - t_st1) * 8.0) * math.exp(-max(0.0, t - t_st1) * 1.9) if (t > t_st1 and t < hook_dur + 1.0) else 0.0
        w_drive = _smoothstep(t_wp - 0.04, t_rel + 0.14, t) * (1.0 - p_stand_up)

        hips_yaw = math.radians(66.0) * lunge + math.radians(12.0) * w_drive + math.radians(tp["hips_yaw"]) * p_talk
        rig["hips"].location = (
            0.14 * lunge + 0.10 * w_drive + tp["hips_x"] * p_talk,
            -0.05 * lunge - 0.04 * w_drive,
            ground_z + breath + happy_hop + tp["hips_z_add"] * p_talk,
        )
        rig["hips"].rotation_euler = Euler((0.0, 0.0, hips_yaw), "XYZ")

        torso_yaw = math.radians(-50.0) * p_coil * (1.0 - p_whip_body) + math.radians(40.0) * p_whip_body * (1.0 - p_stand_up) + math.radians(tp["spine_rz"]) * p_talk
        torso_pitch = math.radians(24.0) * lunge + math.radians(12.0) * p_whip_body * (1.0 - p_stand_up) + math.radians(tp["spine_rx"]) * p_talk
        torso_roll = math.radians(-14.0) * p_coil * (1.0 - p_stand_up) - math.radians(6.0) * p_whip_body * (1.0 - p_stand_up) + math.radians(tp["spine_ry"]) * p_talk
        rig["spine"].rotation_euler = Euler((torso_pitch, torso_roll, torso_yaw), "XYZ")

        head_yaw = math.radians(44.0) * p_coil * (1.0 - p_whip_body) - math.radians(28.0) * p_whip_body * (1.0 - p_stand_up) + math.radians(4.0) * p_turn_cam + math.radians(tp["head_rz"]) * p_talk
        head_pitch = math.radians(-22.0) * lunge - math.radians(10.0) * p_whip_body * (1.0 - p_stand_up) + math.radians(tp["head_rx"]) * p_talk
        head_roll = math.radians(5.0) * p_cheer * math.sin(t * 3.6) - torso_roll * 0.45 * (1.0 - p_talk) + math.radians(tp["head_ry"]) * p_talk
        rig["head"].rotation_euler = Euler((head_pitch, head_roll, head_yaw), "XYZ")

        # Articulated shoulders, elbows (with forearm twist!), and wrists/palms!
        r_sh_x = math.radians(-6.0) * (1.0 - p_talk) + math.radians(46.0) * p_coil * (1.0 - p_whip_arm) - math.radians(82.0) * p_whip_arm * (1.0 - p_stand_up) - math.radians(26.0) * p_turn_cam + math.radians(tp["r_sh"][0]) * p_talk
        r_sh_y = math.radians(-14.0) * (1.0 - p_talk) - math.radians(64.0) * p_coil * (1.0 - p_follow_settle) - math.radians(10.0) * p_cheer + math.radians(tp["r_sh"][1]) * p_talk
        r_sh_z = math.radians(-22.0) * p_coil * (1.0 - p_whip_arm) + math.radians(38.0) * p_whip_arm * (1.0 - p_stand_up) + math.radians(tp["r_sh"][2]) * p_talk
        r_elb_x = math.radians(-16.0) * (1.0 - p_talk) - math.radians(48.0) * p_coil * (1.0 - p_whip_arm) - math.radians(10.0) * p_whip_arm * (1.0 - p_stand_up) - math.radians(46.0) * p_turn_cam + math.radians(tp["r_elb"][0]) * p_talk
        r_elb_z = math.radians(tp["r_elb"][2]) * p_talk
        rig["arms"]["right"]["shoulder"].rotation_euler = Euler((r_sh_x, r_sh_y, r_sh_z), "XYZ")
        rig["arms"]["right"]["elbow"].rotation_euler = Euler((r_elb_x, 0.0, r_elb_z), "XYZ")
        rig["arms"]["right"]["hand"].rotation_euler = Euler(
            (math.radians(tp["r_hnd"][0]) * p_talk, math.radians(tp["r_hnd"][1]) * p_talk, math.radians(tp["r_hnd"][2]) * p_talk), "XYZ"
        )

        l_sh_x = math.radians(-6.0) * (1.0 - p_talk) - math.radians(58.0) * p_coil * (1.0 - p_whip_body) + math.radians(48.0) * p_whip_body * (1.0 - p_stand_up) - math.radians(26.0) * p_turn_cam + math.radians(tp["l_sh"][0]) * p_talk
        l_sh_y = math.radians(14.0) * (1.0 - p_talk) + math.radians(30.0) * lunge + math.radians(14.0) * p_cheer + math.radians(tp["l_sh"][1]) * p_talk
        l_sh_z = math.radians(tp["l_sh"][2]) * p_talk
        l_elb_x = math.radians(-16.0) * (1.0 - p_talk) - math.radians(28.0) * p_whip_body * (1.0 - p_stand_up) - math.radians(42.0) * p_turn_cam + math.radians(tp["l_elb"][0]) * p_talk
        l_elb_z = math.radians(tp["l_elb"][2]) * p_talk
        rig["arms"]["left"]["shoulder"].rotation_euler = Euler((l_sh_x, l_sh_y, l_sh_z), "XYZ")
        rig["arms"]["left"]["elbow"].rotation_euler = Euler((l_elb_x, 0.0, l_elb_z), "XYZ")
        rig["arms"]["left"]["hand"].rotation_euler = Euler(
            (math.radians(tp["l_hnd"][0]) * p_talk, math.radians(tp["l_hnd"][1]) * p_talk, math.radians(tp["l_hnd"][2]) * p_talk), "XYZ"
        )

        # Visor expression, dynamic eye gaze toward sky diagrams & live lip-sync!
        vt_n = mats["visor_tex_node"]
        vi = mats["visor_imgs"]
        if t < hook_dur - 0.15:
            if 0.14 <= t <= 0.22:
                vt_n.image = vi["blink"]
            elif t < t_ws + 0.12:
                vt_n.image = vi["greet"]
            elif t < t_ch0:
                vt_n.image = vi["focus_lake"]
            elif t < t_tu0 + 0.15:
                vt_n.image = vi["happy_watch"]
            else:
                vt_n.image = vi["happy_cam"]
        else:
            blink_mod = (t - hook_dur) % 3.45
            gaze = tp.get("gaze", "cam")
            if 2.90 <= blink_mod <= 3.04:
                vt_n.image = vi["blink"]
            elif is_ending > 0.45 or gaze == "happy":
                vt_n.image = vi["talk_happy"] if mouth > 0.22 else vi["happy_cam"]
            elif gaze == "up_r" and "talk_up_r" in vi:
                vt_n.image = vi["talk_up_r"]
            elif gaze == "up_l" and "talk_up_l" in vi:
                vt_n.image = vi["talk_up_l"]
            elif gaze == "think" and "talk_think" in vi and mouth < 0.45:
                vt_n.image = vi["talk_think"]
            elif mouth > 0.68:
                vt_n.image = vi["talk_3"]
            elif mouth > 0.38:
                vt_n.image = vi["talk_2"]
            elif mouth > 0.14:
                vt_n.image = vi["talk_1"]
            else:
                vt_n.image = vi["talk_0"]

    # Anchor Skip #1 to robot right-hand release position
    pose_robot(t_rel, 0.0)
    bpy.context.view_layer.update()
    rel_pos = rig["arms"]["right"]["grip"].matrix_world.translation.copy()
    skip1_x = rel_pos.x + 1.55 * SKIP_DIR_X
    skip1_y = rel_pos.y + 1.55 * SKIP_DIR_Y

    events: list[dict[str, Any]] = []
    for ev in plan["events"]:
        ev_c = dict(ev)
        ev_c["x"] = round(skip1_x + ev["s"] * SKIP_DIR_X, 4)
        ev_c["y"] = round(skip1_y + ev["s"] * SKIP_DIR_Y, 4)
        events.append(ev_c)

    # Skipping stone
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        v.co = Vector((x * 0.088, y * 0.072, math.copysign(abs(z) ** 0.78, z) * 0.019))
    st_m = bpy.data.meshes.new("HeroStoneMesh")
    bm.to_mesh(st_m)
    bm.free()
    st_m.polygons.foreach_set("use_smooth", [True] * len(st_m.polygons))
    st_m.update()
    stone_obj = make_obj("HeroStone", st_m, mats["stone"])

    # Splash droplets
    rng = np.random.default_rng(2026)
    drop_specs = []
    for ev in events:
        is_sink = ev["kind"] == "sink"
        n_d = 50 if is_sink else int(round(26 + 18 * ev["splash_scale"]))
        sc = ev["splash_scale"]
        for k in range(n_d):
            if is_sink:
                ang = rng.uniform(0.0, math.tau)
                spd = rng.uniform(0.05, 0.32) if k < 14 else rng.uniform(0.42, 1.30)
                vz = rng.uniform(1.6, 2.65) if k < 14 else rng.uniform(0.9, 1.9)
                rad = rng.uniform(0.007, 0.0155)
                delay = rng.uniform(0.0, 0.04)
            else:
                side = rng.choice([-1.0, 1.0]) * rng.uniform(0.35, 1.15) if rng.random() < 0.5 else rng.normal(0.0, 0.42)
                ang = SKIP_ANGLE_RAD + side
                spd = (0.45 + 0.30 * ev["vx_hor"]) * rng.uniform(0.4, 1.05) * (0.55 + 0.45 * sc)
                vz = rng.uniform(0.8, 1.85) * (0.55 + 0.5 * sc)
                rad = rng.uniform(0.006, 0.014) * (0.72 + 0.35 * sc)
                delay = rng.uniform(0.0, 0.025)
            drop_specs.append({
                "t0": ev["t"] + delay,
                "ox": ev["x"] + rng.uniform(-0.04, 0.04),
                "oy": ev["y"] + rng.uniform(-0.04, 0.04),
                "vx": math.cos(ang) * spd,
                "vy": math.sin(ang) * spd,
                "vz": vz,
                "rad": rad,
            })

    bm_d = bmesh.new()
    bmesh.ops.create_icosphere(bm_d, subdivisions=2, radius=1.0)
    d_mesh = bpy.data.meshes.new("DropMesh")
    bm_d.to_mesh(d_mesh)
    bm_d.free()
    d_mesh.polygons.foreach_set("use_smooth", [True] * len(d_mesh.polygons))
    d_mesh.update()
    d_mesh.materials.append(mats["splash"])
    drop_objs = []
    for i, sp in enumerate(drop_specs):
        o = bpy.data.objects.new(f"Drop_{i}", d_mesh)
        o.location = (0.0, 0.0, -5.0)
        scene.collection.objects.link(o)
        drop_objs.append((o, sp))

    # Camera
    cam_data = bpy.data.cameras.new("RobotLakeCam")
    cam_data.clip_start = 0.05
    cam_data.clip_end = 800.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "HORIZONTAL"
    cam_obj = bpy.data.objects.new("RobotLakeCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    t_first = events[0]["t"]
    t_sink = events[-1]["t"]
    n_skips = int(plan["skips"])
    g_drop = g_eff * 1.15
    t_start = time.time()

    # Hook end camera pose (t = hook_dur) -> smooth glide into intimate lakeside talking framing!
    hook_end_cloc = Vector((-0.18, -4.80, 1.49))
    hook_end_tloc = Vector((0.05, 0.95, 1.00))
    hook_end_flen = 22.7

    # Talking camera pose: robot centered cleanly on the cedar pier at lower-center,
    # mirror-calm sunset lake + mountains spanning behind him, deep dusk sky cleanly above for frameless Manim!
    talk_cloc = Vector((-1.08, -4.35, 1.24))
    talk_tloc = Vector((-1.08, 0.85, 1.38))
    talk_flen = 25.5

    # Exact ROI region-of-interest acceleration once camera settles & stone ripples calm to mirror glass!
    # Saves ~75% raytracing time while keeping 100% genuine Blender Cycles path-traced robot & pier shadows!
    import shutil as _shutil

    t_roi_start = hook_dur + 3.2
    # Generous ROI covering raised pointing fingertips, wide open-palm arms, AND full pier shadow!
    roi_box = (0.16, 0.78, 0.14, 0.68)  # (min_x, max_x, min_y, max_y) in Blender bottom-left [0..1]
    roi_bg_saved = False
    roi_border_configured = False
    roi_crop_frames: list[int] = []
    water_flattened = False

    only_frames = set(int(x) for x in spec["only_frames"]) if spec.get("only_frames") else None
    use_roi_accel = bool(spec.get("use_roi_accel", True))
    dance_phrases = []
    if spec.get("dance_cues") or accents:
        from vagent.motions.blender import apply as apply_dance
        from vagent.motions.timeline import accent_at, phrases

        dance_phrases = phrases(spec.get("dance_cues") or [])
        core = mats["glow"].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        base_glow = core.default_value

    for f in range(total_frames):
        if only_frames is not None and f not in only_frames:
            continue
        t = f / float(fps)
        m_val = mouth_env[f] if f < len(mouth_env) else 0.0
        pose_robot(t, m_val)
        dancing = False
        if dance_phrases:
            core.default_value = base_glow
            for phrase in dance_phrases:
                sample = phrase.at(t, hook=hook_dur, limit=total_dur)
                if sample is not None:
                    body, weight = sample
                    apply_dance(rig, body, weight=weight, mats=mats, speaking=m_val > 0.14, base_glow=base_glow)
                    dancing = True
                    break
        if not dancing and accents:
            for motion in accents:
                sample = accent_at(motion, t)
                if sample is not None:
                    # Leave the host visor, gaze and speech energy in control.
                    body, weight = sample
                    apply_dance(rig, body, weight=weight, presenter=True)
                    break
        bpy.context.view_layer.update()
        grip_pos = rig["arms"]["right"]["grip"].matrix_world.translation.copy()

        # Deepen upper sky dusk smoothly right after hook so frameless Manim diagrams shine brightly!
        p_dusk = _smoothstep(hook_dur - 0.3, hook_dur + 1.1, t)
        wmul.inputs[1].default_value = _lerp(0.28, 0.96, p_dusk)

        # Stone state (hidden cleanly after sink)
        if t < t_sink + 0.95:
            stone_rz = 0.020
            spin_z = 26.0 * max(0.0, t - t_rel)
            if t <= t_rel:
                s_pos, s_rot, s_vis = grip_pos, (0.0, math.radians(-18.0), 0.0), True
            elif t < t_first:
                dt_tot = max(1e-4, t_first - t_rel)
                dt_now = t - t_rel
                u = dt_now / dt_tot
                vz0 = (stone_rz - rel_pos.z + 0.5 * g_eff * (dt_tot**2)) / dt_tot
                s_pos = Vector((_lerp(rel_pos.x, events[0]["x"], u), _lerp(rel_pos.y, events[0]["y"], u), max(stone_rz, rel_pos.z + vz0 * dt_now - 0.5 * g_eff * (dt_now**2))))
                s_rot, s_vis = (0.0, math.radians(-16.0), spin_z), True
            elif t >= t_sink:
                dt_sub = t - t_sink
                s_extra = (events[-2]["vx_hor"] * 0.4 / 3.4) * (1.0 - math.exp(-3.4 * dt_sub))
                s_pos = Vector((events[-1]["x"] + s_extra * SKIP_DIR_X, events[-1]["y"] + s_extra * SKIP_DIR_Y, stone_rz - 1.25 * dt_sub - 0.35 * (dt_sub**2)))
                s_rot, s_vis = (math.radians(25.0), math.radians(45.0), spin_z), (dt_sub < 0.9)
            else:
                s_pos, s_rot, s_vis = Vector((events[-1]["x"], events[-1]["y"], -1.0)), (0.0, 0.0, 0.0), False
                for i in range(n_skips):
                    ev, ev_n = events[i], events[i + 1]
                    if ev["t"] <= t < ev_n["t"]:
                        u = t - ev["t"]
                        fr = u / max(1e-4, ev["dt_next"])
                        s_pos = Vector((_lerp(ev["x"], ev_n["x"], fr), _lerp(ev["y"], ev_n["y"], fr), stone_rz + ev["vz_out"] * u - 0.5 * g_eff * (u**2)))
                        s_rot, s_vis = (math.radians(3.0 * math.sin(t * 16.0)), math.radians(-16.0), spin_z), True
                        break
            stone_obj.location = s_pos
            stone_obj.rotation_euler = Euler(s_rot, "XYZ")
            stone_obj.hide_render = not s_vis
        else:
            stone_obj.hide_render = True

        # Water ripples: real stone-skipping ripples during & after hook, smoothly decaying to crystal mirror lake!
        # The presenter crop can clip a sideways step. Re-arm it after the dance.
        in_roi_phase = use_roi_accel and not dancing and (t >= t_roi_start)
        if dancing:
            roi_border_configured = False
        if not in_roi_phase:
            ripple_fade = 1.0 - _smoothstep(t_roi_start - 1.4, t_roi_start, t)
            z = np.zeros_like(base_x)
            if ripple_fade > 1e-4:
                for ev in events:
                    dt = t - ev["t"]
                    if dt <= 0.0:
                        continue
                    dx, dy = base_x - ev["x"], base_y - ev["y"]
                    r = np.sqrt(dx * dx + dy * dy)
                    is_sink = ev["kind"] == "sink"
                    c_w = 1.48 if is_sink else (1.58 - 0.025 * (ev["index"] - 1))
                    trail = c_w * dt - r
                    active = (trail > -0.28) & (trail < (3.8 + 0.5 * dt))
                    if np.any(active):
                        tr, ra = trail[active], r[active]
                        env = 0.5 * (1.0 + np.tanh(tr / 0.11)) * np.exp(-((tr - 0.62) / (0.72 + 0.22 * dt)) ** 2)
                        phase = (10.2 if is_sink else 12.2) * tr + 0.85 * (np.maximum(0.0, tr) ** 1.35)
                        amp = ((0.044 if is_sink else 0.036) * ev["ripple_amp"]) / np.sqrt(1.0 + ra / 0.36) * math.exp(-0.22 * dt)
                        z[active] += amp * env * np.sin(phase)
                    if dt < 0.20:
                        cm = r < 0.40
                        if np.any(cm):
                            rc = r[cm]
                            z[cm] -= (0.060 if is_sink else 0.040) * ev["ripple_amp"] * math.sin((dt / 0.20) * math.pi) * np.exp(-((rc / 0.13) ** 2))
            z *= edge_fade * ripple_fade
            coords = np.empty(base_x.size * 3, dtype=np.float32)
            coords[0::3], coords[1::3], coords[2::3] = base_x, base_y, z
            water_obj.data.vertices.foreach_set("co", coords)
            water_obj.data.update()
        elif not water_flattened:
            # Lock lake to pristine mirror glass ONCE so BVH stays cached across all talking frames!
            coords = np.empty(base_x.size * 3, dtype=np.float32)
            coords[0::3], coords[1::3], coords[2::3] = base_x, base_y, 0.0
            water_obj.data.vertices.foreach_set("co", coords)
            water_obj.data.update()
            water_flattened = True

        # Splash droplets (only active during hook)
        if t < t_sink + 1.35:
            for o, sp in drop_objs:
                dt = t - sp["t0"]
                if dt <= 0.0 or dt > 1.15:
                    o.hide_render = True
                    continue
                dz = 0.012 + sp["vz"] * dt - 0.5 * g_drop * (dt**2)
                if dz < -0.012:
                    o.hide_render = True
                    continue
                o.hide_render = False
                o.location = (sp["ox"] + sp["vx"] * dt, sp["oy"] + sp["vy"] * dt, dz)
                vel = Vector((sp["vx"], sp["vy"], sp["vz"] - g_drop * dt))
                spd = vel.length
                rad = sp["rad"]
                if spd > 0.05:
                    o.rotation_euler = vel.to_track_quat("Z", "Y").to_euler()
                    stretch = 1.0 + min(1.35, spd * 0.25)
                else:
                    stretch = 1.0
                o.scale = (rad * 0.85, rad * 0.85, rad * stretch)
        elif f == int(round((t_sink + 1.35) * fps)):
            for o, _ in drop_objs:
                o.hide_render = True

        # Camera: seamless continuous cinema glide from Hook -> Locked Talking Pier Presenter!
        if t <= hook_dur:
            p_pan = _smoothstep(t_rel, hook_dur * 0.82, t)
            p_settle = _smoothstep(hook_dur * 0.72, hook_dur, t)
            cloc = Vector((-0.58 + 0.55 * p_pan - 0.15 * p_settle, -4.55 + 0.10 * p_pan - 0.35 * p_settle, 1.15 + 0.22 * p_pan + 0.12 * p_settle))
            tloc = Vector((-0.45 + 0.72 * p_pan - 0.22 * p_settle, -0.35 + 1.55 * p_pan - 0.25 * p_settle, 0.94 + 0.06 * p_pan))
            flen = 26.5 - 3.8 * p_pan
        else:
            p_glide = _smoothstep(hook_dur, hook_dur + 1.55, t)
            cloc = hook_end_cloc.lerp(talk_cloc, p_glide)
            tloc = hook_end_tloc.lerp(talk_tloc, p_glide)
            flen = _lerp(hook_end_flen, talk_flen, p_glide)

        cam_obj.location = cloc
        cam_obj.rotation_euler = (tloc - cloc).to_track_quat("-Z", "Y").to_euler()
        cam_obj.data.lens = flen

        out_path = frames_dir / f"frame_{f:05d}.jpg"
        if in_roi_phase:
            bg_path = frames_dir / "_roi_master_bg.jpg"
            if not roi_bg_saved and not bg_path.is_file():
                # Render ONE full 24-sample pristine Cycles master frame for the locked camera!
                scene.render.use_border = False
                scene.render.use_crop_to_border = False
                scene.cycles.samples = max(samples, 24)
                scene.render.filepath = str(bg_path)
                bpy.ops.render.render(write_still=True)
                _shutil.copy2(bg_path, out_path)
                roi_bg_saved = True
                scene.cycles.samples = samples
            else:
                if not roi_border_configured:
                    roi_bg_saved = True
                    # Disable persistent_data during border ROI renders to prevent Blender 5.x Cycles
                    # persistent shader-cache corruption (black glossy water) when swapping visor textures!
                    scene.render.use_persistent_data = False
                    scene.render.use_border = True
                    scene.render.use_crop_to_border = True
                    scene.render.border_min_x = roi_box[0]
                    scene.render.border_max_x = roi_box[1]
                    scene.render.border_min_y = roi_box[2]
                    scene.render.border_max_y = roi_box[3]
                    roi_border_configured = True
                crop_path = frames_dir / f"crop_{f:05d}.jpg"
                scene.render.filepath = str(crop_path)
                bpy.ops.render.render(write_still=True)
                roi_crop_frames.append(f)
        else:
            scene.render.use_border = False
            scene.render.use_crop_to_border = False
            scene.render.filepath = str(out_path)
            bpy.ops.render.render(write_still=True)

        if (f + 1) % 40 == 0 or f + 1 == total_frames:
            el = time.time() - t_start
            fps_r = (f + 1) / max(0.1, el)
            eta = (total_frames - f - 1) / max(0.01, fps_r)
            print(f"[CYCLES-FULL] {f+1}/{total_frames} frames ({el:.1f}s elapsed, {fps_r:.2f} f/s, ETA {eta:.0f}s)", flush=True)

    return {
        "frames_rendered": total_frames,
        "elapsed_sec": round(time.time() - t_start, 2),
        "events": events,
        "roi_box": list(roi_box),
        "roi_crop_frames": roi_crop_frames,
    }


def detect_black_water_frames(
    frames_dir: Path,
    frame_indices: list[int] | range,
    *,
    min_luma: float = 22.0,
) -> list[tuple[int, float]]:
    """Scan rendered Cycles lake frames and return any (frame_idx, water_luma) whose lake turned black.

    Samples the open lake-reflection patch on the right of the cedar pier
    (x in [0.76W..0.95W], y in [0.54H..0.66H]), which is always bright sky-mirror water
    (>110/255) during both the stone-skipping hook and the talking phase.
    """
    from PIL import Image as _PILImage

    bad: list[tuple[int, float]] = []
    for f in frame_indices:
        p = frames_dir / f"frame_{int(f):05d}.jpg"
        if not p.is_file():
            bad.append((int(f), -1.0))
            continue
        im = _PILImage.open(p).convert("RGB")
        w, h = im.size
        patch = im.crop((int(w * 0.76), int(h * 0.54), int(w * 0.95), int(h * 0.66)))
        luma = float(np.asarray(patch, dtype=np.float32).mean())
        if luma < min_luma:
            bad.append((int(f), round(luma, 2)))
    return bad


def render_full_cycles_episode_video(
    *,
    voice_wav: Path,
    total_duration: float,
    out_mp4: Path,
    out_sfx_wav: Path,
    clip_start: float = 0.0,
    hook_duration: float = 4.5,
    skips: int = 5,
    render_width: int = 540,
    render_height: int = 960,
    render_fps: int = 20,
    out_width: int = 1080,
    out_height: int = 1920,
    out_fps: int = 30,
    samples: int = 10,
    world_theme: str = "zen_ink_pavilion",
    shot_starts: list[float] | None = None,
    gesture_cues: list[dict[str, Any]] | None = None,
    dance_cues: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render 100% Blender Cycles unbroken lakeside episode -> 1080x1920@30fps MP4 + hook SFX WAV."""
    blender = resolve_blender_bin()
    if not blender:
        raise RuntimeError("Blender binary not found")

    plan = compute_robot_lakeside_skip_plan(
        duration=hook_duration,
        fps=render_fps,
        skips=skips,
        is_portrait=True,
    )
    total_frames = max(1, int(round(total_duration * render_fps)))
    mouth_env = compute_audio_mouth_envelope(
        voice_wav,
        fps=render_fps,
        total_frames=total_frames,
        clip_start=clip_start,
    )
    optics = _THEME_OPTICS.get(world_theme, _THEME_OPTICS["zen_ink_pavilion"])

    with tempfile.TemporaryDirectory(prefix="vagent_cycles_ep_") as tmp:
        tmp_dir = Path(tmp)
        frames_dir = tmp_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        visor_paths = generate_talking_visor_textures_pil(tmp_dir / "visors")
        spec_path = tmp_dir / "spec.json"
        res_path = tmp_dir / "result.json"

        # Render in clean <=350-frame Blender batches so Cycles 5.x persistent_data
        # never hits its ~700-frame glossy-water BVH leak on long 60s+ episodes!
        batch_size = 320
        all_crop_frames: list[int] = []
        meta: dict[str, Any] = {}
        for f0 in range(0, total_frames, batch_size):
            f1 = min(total_frames, f0 + batch_size)
            spec = {
                "plan": plan,
                "optics": optics,
                "width": render_width,
                "height": render_height,
                "fps": render_fps,
                "samples": samples,
                "total_frames": total_frames,
                "total_duration": total_duration,
                "frames_dir": str(frames_dir),
                "visor_paths": visor_paths,
                "mouth_env": mouth_env,
                "shot_starts": shot_starts or [],
                "gesture_cues": gesture_cues or [],
                "dance_cues": dance_cues or [],
                "only_frames": list(range(f0, f1)),
            }
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            cmd = [
                blender, "-b", "--factory-startup",
                "--python", str(Path(__file__).resolve()),
                "--", str(spec_path), str(res_path),
            ]
            subprocess.run(cmd, check=True)
            b_meta = json.loads(res_path.read_text(encoding="utf-8"))
            if not meta:
                meta = dict(b_meta)
            else:
                meta["elapsed_sec"] = round(float(meta.get("elapsed_sec", 0.0)) + float(b_meta.get("elapsed_sec", 0.0)), 2)
            all_crop_frames.extend(b_meta.get("roi_crop_frames") or [])
        meta["roi_crop_frames"] = all_crop_frames

        # Composite ROI Cycles crops seamlessly onto the 24-sample full Cycles master background
        crop_frames = meta.get("roi_crop_frames") or []
        bg_path = frames_dir / "_roi_master_bg.jpg"
        if crop_frames and bg_path.is_file():
            from PIL import Image as _PILImage

            roi_box = meta["roi_box"]
            bg_master = _PILImage.open(bg_path).convert("RGB")
            first_crop = _PILImage.open(frames_dir / f"crop_{crop_frames[0]:05d}.jpg")
            cw, ch = first_crop.size
            x0 = int(round(roi_box[0] * render_width))
            y0 = int(round((1.0 - roi_box[3]) * render_height))
            m_arr = np.full((ch, cw), 255.0, dtype=np.float32)
            f_px = 8
            for k in range(f_px):
                v = 255.0 * (k + 0.5) / f_px
                m_arr[k, :] = np.minimum(m_arr[k, :], v)
                m_arr[ch - 1 - k, :] = np.minimum(m_arr[ch - 1 - k, :], v)
                m_arr[:, k] = np.minimum(m_arr[:, k], v)
                m_arr[:, cw - 1 - k] = np.minimum(m_arr[:, cw - 1 - k], v)
            mask = _PILImage.fromarray(m_arr.astype(np.uint8), mode="L")
            for cf in crop_frames:
                cp = frames_dir / f"crop_{cf:05d}.jpg"
                crop = _PILImage.open(cp).convert("RGB")
                frame_img = bg_master.copy()
                frame_img.paste(crop, (x0, y0), mask)
                frame_img.save(frames_dir / f"frame_{cf:05d}.jpg", quality=96)
                cp.unlink(missing_ok=True)
            bg_path.unlink(missing_ok=True)

        # Automated water-blackout guard: verify EVERY frame has bright lake reflections;
        # if any frame ever renders black water, auto-heal it in a fresh non-ROI Blender pass!
        bad_water = detect_black_water_frames(frames_dir, range(total_frames), min_luma=22.0)
        if bad_water:
            bad_indices = [f for f, _ in bad_water]
            print(
                f"[CYCLES-GUARD] Detected {len(bad_indices)} dark-water frame(s): {bad_water[:8]} -> auto-healing...",
                flush=True,
            )
            heal_spec = {
                "plan": plan,
                "optics": optics,
                "width": render_width,
                "height": render_height,
                "fps": render_fps,
                "samples": samples,
                "total_frames": total_frames,
                "total_duration": total_duration,
                "frames_dir": str(frames_dir),
                "visor_paths": visor_paths,
                "mouth_env": mouth_env,
                "shot_starts": shot_starts or [],
                "gesture_cues": gesture_cues or [],
                "dance_cues": dance_cues or [],
                "only_frames": bad_indices,
                "use_roi_accel": False,
            }
            spec_path.write_text(json.dumps(heal_spec), encoding="utf-8")
            subprocess.run(
                [
                    blender, "-b", "--factory-startup",
                    "--python", str(Path(__file__).resolve()),
                    "--", str(spec_path), str(res_path),
                ],
                check=True,
            )
            still_bad = detect_black_water_frames(frames_dir, bad_indices, min_luma=22.0)
            if still_bad:
                raise RuntimeError(
                    f"Cycles lakeside water-blackout guard failed after auto-heal on frames: {still_bad[:10]}"
                )
            print(f"[CYCLES-GUARD] Auto-healed {len(bad_indices)} frame(s) cleanly!", flush=True)

        # Synthesize synchronized 4.5s stone-skipping Foley SFX WAV
        synth_robot_lakeside_sfx(out_sfx_wav, plan, meta["events"])

        # Encode clean Lanczos 1080x1920@30fps BT.709 H.264 master
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        vf = f"scale={out_width}:{out_height}:flags=lanczos,fps={out_fps},format=yuv420p"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-framerate", str(render_fps),
                "-i", str(frames_dir / "frame_%05d.jpg"),
                "-vf", vf,
                "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True,
        )
    meta["out_mp4"] = str(out_mp4)
    meta["out_sfx_wav"] = str(out_sfx_wav)
    return meta


def prepare_cycles_lakeside_stage(
    folder: Path,
    tl: dict[str, Any],
    beats: Any,
    lang: str,
    width: int,
    height: int,
    voice_wav: Path,
    *,
    fps: int = 30,
    clip_start: float = 0.0,
    duration: float | None = None,
) -> dict[str, Any]:
    """Cached entrypoint used by ``robotfilm.robot_story`` when ``ACTOR = 'cycles_lakeside'``.

    Renders the entire episode as ONE unbroken 100% Blender Cycles lakeside shot
    (4.5s stone-skipping hook -> smooth camera glide -> live lip-sync talking on the
    exact same cedar pier), synthesizes matching stone-skipping Foley SFX, and optionally
    prepares the transparent 4.5s bilingual opening kinetic headline overlay.
    """
    import hashlib

    cfg = dict(getattr(beats, "CYCLES_LAKESIDE", None) or {})
    hook_dur = float(cfg.get("hook_duration", 4.5))
    skips = int(cfg.get("skips", 5))
    render_w = int(cfg.get("render_width", min(540, width)))
    render_h = int(cfg.get("render_height", min(960, height)))
    render_fps = int(cfg.get("render_fps", 16))
    samples = int(cfg.get("samples", 8))
    world_theme = str(cfg.get("world_theme", "zen_ink_pavilion"))
    total_dur = float(duration) if duration is not None else max(6.0, float(tl.get("duration", 10.0)) - float(clip_start))

    from vagent.motions.timeline import CACHE_VERSION

    plan = plan_presenter(tl, getattr(beats, "BEATS", None) or {}, voice_wav,
                          clip_start=float(clip_start), hook_duration=hook_dur,
                          total_duration=total_dur, enabled=cfg.get("auto_motion", True))
    gesture_cues = plan["gesture_cues"]
    dances = plan["dance_cues"]
    voice_bytes = voice_wav.read_bytes() if voice_wav.is_file() else b""
    voice_sha = hashlib.sha256(voice_bytes).hexdigest()[:16]
    gesture_sha = hashlib.sha256(json.dumps(gesture_cues, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    cache_key = hashlib.sha256(
        json.dumps(
            {
                "v": 4,
                "voice_sha": voice_sha,
                "gesture_sha": gesture_sha,
                **({"dance": [CACHE_VERSION, dances]} if dances else {}),
                **({"presenter": plan["version"]} if any("accent" in c for c in gesture_cues) else {}),
                "clip_start": round(float(clip_start), 3),
                "total_dur": round(total_dur, 3),
                "out": [int(width), int(height), int(fps)],
                "render": [render_w, render_h, render_fps, samples],
                "hook": [round(hook_dur, 3), skips, world_theme],
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:14]

    cache_dir = Path(folder) / "robot2" / f"cycles_stage_cache_{lang}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    plan_path = cache_dir.parent / f"motion_plan_{lang}.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    out_mp4 = cache_dir / f"cycles_{cache_key}.mp4"
    out_sfx = cache_dir / f"cycles_{cache_key}.sfx.wav"

    if out_mp4.is_file() and out_mp4.stat().st_size > 250_000 and out_sfx.is_file():
        print(f"Cycles lakeside stage cache hit ({lang}): {out_mp4}", flush=True)
    else:
        print(
            f"rendering 100% full-episode Blender Cycles lakeside stage "
            f"({lang}, {render_w}x{render_h}@{render_fps}fps -> {width}x{height}@{fps}fps, {samples}spp)...",
            flush=True,
        )
        shot_starts = [float(s.get("start", 0.0)) - float(clip_start) for s in (tl.get("shots") or [])]
        render_full_cycles_episode_video(
            voice_wav=voice_wav,
            total_duration=total_dur,
            out_mp4=out_mp4,
            out_sfx_wav=out_sfx,
            clip_start=float(clip_start),
            hook_duration=hook_dur,
            skips=skips,
            render_width=render_w,
            render_height=render_h,
            render_fps=render_fps,
            out_width=int(width),
            out_height=int(height),
            out_fps=int(fps),
            samples=samples,
            world_theme=world_theme,
            shot_starts=shot_starts,
            gesture_cues=gesture_cues,
            dance_cues=dances,
        )

    # Optional bilingual transparent 4.5s opening kinetic headline over the stone-skipping hook
    headline_mov: Path | None = None
    hero_specs = getattr(beats, "HERO_BROLL", None)
    hero0: dict[str, Any] = {}
    if isinstance(hero_specs, list) and hero_specs and isinstance(hero_specs[0], dict):
        hero0 = hero_specs[0]
    elif isinstance(hero_specs, dict):
        sub = hero_specs.get(lang)
        hero0 = sub[0] if isinstance(sub, list) and sub else (sub if isinstance(sub, dict) else hero_specs)

    cover = tl.get("cover") or {}
    hl_text = str(
        (hero0.get("headline_en") if lang == "en" else None)
        or (cfg.get("headline_en") if lang == "en" else None)
        or hero0.get("headline")
        or cfg.get("headline")
        or cover.get("title")
        or tl.get("title")
        or ""
    ).strip()
    eyebrow = str(
        (hero0.get("eyebrow_en") if lang == "en" else None)
        or (cfg.get("eyebrow_en") if lang == "en" else None)
        or hero0.get("eyebrow")
        or cfg.get("eyebrow")
        or ("INSIGHT · DEEP DIVE" if lang == "en" else "深度洞察 · 思想边界")
    ).strip()
    subtitle = str(
        (hero0.get("subtitle_en") if lang == "en" else None)
        or (cfg.get("subtitle_en") if lang == "en" else None)
        or hero0.get("subtitle")
        or cfg.get("subtitle")
        or cover.get("subtitle")
        or ""
    ).strip()

    if hl_text and bool(cfg.get("opening_headline", True)):
        try:
            from robotfilm.broll import render_hero_headline_overlay

            ov_hash = hashlib.sha256(
                f"{lang}|{hl_text}|{eyebrow}|{subtitle}|{hook_dur:.2f}|{width}x{height}".encode("utf-8")
            ).hexdigest()[:12]
            ov_mov = cache_dir / f"opening_headline_{ov_hash}.mov"
            if not (ov_mov.is_file() and ov_mov.stat().st_size > 10_000):
                render_hero_headline_overlay(
                    hl_text,
                    ov_mov,
                    eyebrow=eyebrow,
                    subtitle=subtitle,
                    width=int(width),
                    height=int(height),
                    duration=hook_dur,
                    fps=int(fps),
                    lang=lang,
                )
            if ov_mov.is_file() and ov_mov.stat().st_size > 10_000:
                headline_mov = ov_mov
        except Exception as exc:
            print(f"note: opening kinetic headline overlay skipped ({exc})", flush=True)

    return {
        "mp4": out_mp4,
        "sfx_wav": out_sfx,
        "headline_mov": headline_mov,
        "hook_duration": hook_dur,
    }


def mix_hook_sfx_into_audio(
    voice_mix_wav: Path,
    hook_sfx_wav: Path,
    out_wav: Path,
    *,
    duration: float,
    sfx_gain: float = 0.26,
) -> Path:
    """Blend the synchronized 4.5s stone-skipping Foley SFX cleanly under the final voice mix."""
    if not hook_sfx_wav.is_file():
        return voice_mix_wav
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(voice_mix_wav),
            "-i", str(hook_sfx_wav),
            "-filter_complex",
            f"[1:a]volume={sfx_gain:.3f},apad=whole_dur={duration:.3f}[s];"
            "[0:a][s]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]",
            "-map", "[aout]",
            "-ar", "48000", "-ac", "2",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


if __name__ == "__main__":
    # Headless Blender worker entrypoint: blender -b -P blender_cycles_episode.py -- spec.json res.json
    if "--" in sys.argv:
        idx = sys.argv.index("--")
        sp_p, rs_p = Path(sys.argv[idx + 1]), Path(sys.argv[idx + 2])
        repo_root = str(Path(__file__).resolve().parents[1])
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        spec_obj = json.loads(sp_p.read_text(encoding="utf-8"))
        out_meta = _render_full_episode_in_blender(spec_obj)
        rs_p.write_text(json.dumps(out_meta, indent=2), encoding="utf-8")
