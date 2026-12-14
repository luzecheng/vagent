"""Production `robot_lakeside_skip` preset for VAgent's Blender Physics Hero B-Roll engine.

Features:
- Ceramic-white commercial IP robot (matching ``three_robot/engine/vagent_robot_v2.js``)
  standing on a weathered cedar lakeside wooden pier beside a mirror-calm alpine lake.
- Authentic human stone-skipping biomechanics:
  1) Relaxed upright idle + cute blink
  2) Side-on pivot + wide split lunge (right foot forward, left foot braced back, both
     boots mathematically grounded flush on the cedar planks!)
  3) Center of gravity driven onto the bent front right leg + kinetic-chain torso & right-arm
     sidearm whip releasing a flat river stone seamlessly from the robot's fingertips!
  4) N-skip ballistic stone bounces (configurable 3..10 skips) with 3D dispersive circular
     water ripples & crystal-clear refractive splash droplets
  5) Smooth push-off and upright standing recovery ('站立回正') turning toward the camera
     with joyful '^ ^' glowing OLED eyes and presenting gesture!
- Automatically adapts to any VAgent ``world_theme`` optics and any Hero B-Roll duration (2.5–5.0s).
"""

from __future__ import annotations

import json
import math
import time
import wave
from pathlib import Path
from typing import Any

PIER_TOP_Z = 0.14
ROBOT_POS = (-1.18, -1.05, PIER_TOP_Z)
ROBOT_BASE_YAW = math.radians(12.0)
SKIP_ANGLE_DEG = 48.0
SKIP_ANGLE_RAD = math.radians(SKIP_ANGLE_DEG)
SKIP_DIR_X = math.cos(SKIP_ANGLE_RAD)
SKIP_DIR_Y = math.sin(SKIP_ANGLE_RAD)


def _smoothstep(a: float, b: float, x: float) -> float:
    u = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
    return u * u * (3.0 - 2.0 * u)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def compute_robot_lakeside_skip_plan(
    *,
    duration: float = 4.5,
    fps: int = 24,
    skips: int = 5,
    is_portrait: bool = True,
) -> dict[str, Any]:
    """Compute time-scaled choreography milestones & N-skip arc specs for any 2.5–5.0s slot."""
    dur = max(2.5, float(duration))
    n_skips = max(3, min(10, int(skips)))
    total_frames = max(1, int(round(dur * fps)))

    # Scale choreography milestones cleanly to fit duration (reference baseline = 4.5s)
    scale = dur / 4.5
    t_windup_start = round(0.16 * scale, 4)
    t_windup_peak = round(0.60 * scale, 4)
    t_release = round(0.82 * scale, 4)
    t_flight_in = round(0.26 * scale, 4)
    t_skip1 = round(t_release + t_flight_in, 4)

    # Allocate ~46% of clip to the N-skip bounce chain so final sink + ripple hold + stand-up read cleanly
    skip_window = dur * 0.46
    decay = 0.87 if n_skips <= 6 else 0.90
    w_time = [decay**i for i in range(n_skips)]
    w_sum = sum(w_time)
    dts = [skip_window * (w / w_sum) for w in w_time]

    total_span = 8.5 if is_portrait else 11.2
    w_dist = [(decay * 0.96) ** i for i in range(n_skips)]
    d_sum = sum(w_dist)
    dss = [total_span * (w / d_sum) for w in w_dist]

    g_eff = round(6.8 / max(0.55, scale**1.2), 3)

    arc_specs = []
    for i in range(n_skips):
        frac = i / max(1, n_skips - 1)
        arc_specs.append(
            {
                "index": i + 1,
                "dt": round(dts[i], 4),
                "ds": round(dss[i], 4),
                "ripple_amp": round(1.0 - 0.40 * frac, 3),
                "splash_scale": round(1.0 - 0.48 * frac, 3),
            }
        )

    # Preview timestamps (exact impact XY coordinates are anchored to release_world_pos inside Blender)
    preview_events = []
    t_cur = t_skip1
    s_cur = 0.0
    for sp in arc_specs:
        preview_events.append(
            {
                "index": sp["index"],
                "kind": "skip",
                "t": round(t_cur, 4),
                "frame": int(round(t_cur * fps)),
                "s": round(s_cur, 4),
                "dt_next": sp["dt"],
                "ds_next": sp["ds"],
                "vx_hor": round(sp["ds"] / max(1e-4, sp["dt"]), 4),
                "vz_out": round(0.5 * g_eff * sp["dt"], 4),
                "ripple_amp": sp["ripple_amp"],
                "splash_scale": sp["splash_scale"],
            }
        )
        t_cur += sp["dt"]
        s_cur += sp["ds"]

    preview_events.append(
        {
            "index": n_skips + 1,
            "kind": "sink",
            "t": round(t_cur, 4),
            "frame": int(round(t_cur * fps)),
            "s": round(s_cur, 4),
            "dt_next": 0.0,
            "ds_next": 0.0,
            "vx_hor": 0.0,
            "vz_out": 0.0,
            "ripple_amp": 0.95,
            "splash_scale": 0.88,
        }
    )

    return {
        "scene": "robot_lakeside_skip",
        "duration": dur,
        "fps": int(fps),
        "total_frames": total_frames,
        "skips": n_skips,
        "is_portrait": bool(is_portrait),
        "g_eff": g_eff,
        "t_windup_start": t_windup_start,
        "t_windup_peak": t_windup_peak,
        "t_release": t_release,
        "t_flight_in": t_flight_in,
        "t_stand_start": round(min(dur * 0.36, t_cur - 0.45 * scale), 4),
        "t_stand_end": round(min(dur * 0.62, t_cur + 0.15 * scale), 4),
        "t_cheer_start": round(dur * 0.50, 4),
        "t_cheer_end": round(dur * 0.64, 4),
        "t_turn_start": round(dur * 0.70, 4),
        "t_turn_end": round(dur * 0.90, 4),
        "angle_deg": SKIP_ANGLE_DEG,
        "dir_x": SKIP_DIR_X,
        "dir_y": SKIP_DIR_Y,
        "arc_specs": arc_specs,
        "events": preview_events,
    }


def generate_visor_textures_pil(out_dir: Path) -> dict[str, str]:
    """Generate 5 Pixar-grade 1024x448 curved OLED visor face textures using Pillow."""
    from PIL import Image, ImageDraw, ImageFilter

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = 1024, 448

    def render_face(
        name: str,
        *,
        gaze_x: float = 0.0,
        gaze_y: float = 0.0,
        happy_arc: bool = False,
        blink: bool = False,
        blush: float = 0.35,
        mouth_open: float = 0.0,
    ) -> str:
        img = Image.new("RGBA", (w, h), (5, 12, 26, 255))
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        draw = ImageDraw.Draw(img)

        for y in range(0, h, 8):
            draw.line([(0, y), (w, y)], fill=(12, 30, 56, 255), width=1)

        cx = w * 0.5 + gaze_x * 65.0
        cy = h * 0.45 + gaze_y * 32.0
        eye_span = 158.0

        if blush > 0.05:
            b_alpha = int(175 * blush)
            for side in (-1, 1):
                bx = cx + side * (eye_span + 68)
                by = cy + 86
                gd.ellipse([bx - 58, by - 26, bx + 58, by + 26], fill=(255, 130, 120, b_alpha))

        cyan_glow = (78, 224, 255, 255)
        cyan_core = (228, 252, 255, 255)

        for side in (-1, 1):
            ex = cx + side * eye_span
            ey = cy
            if blink:
                gd.line([(ex - 54, ey), (ex + 54, ey)], fill=cyan_glow, width=14)
                draw.line([(ex - 52, ey), (ex + 52, ey)], fill=cyan_core, width=7)
            elif happy_arc:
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

            brow_y = ey - (84 if not happy_arc else 72)
            tilt = 10 if (not happy_arc and side > 0) else 0
            b_pts = [
                (ex - 48, brow_y + 10 - tilt * 0.3),
                (ex, brow_y - 8 - tilt * 0.5),
                (ex + 48, brow_y + 10),
            ]
            gd.line(b_pts, fill=(110, 232, 255, 220), width=11, joint="curve")
            draw.line(b_pts, fill=cyan_core, width=5, joint="curve")

        my = h * 0.77 + gaze_y * 12.0
        mx = w * 0.5 + gaze_x * 28.0
        smile_depth = 30 if happy_arc else 20
        m_pts = [
            (mx - 94 + (k / 28.0) * 188, my - 12 + math.sin((k / 28.0) * math.pi) * smile_depth)
            for k in range(29)
        ]
        gd.line(m_pts, fill=cyan_glow, width=16, joint="curve")
        draw.line(m_pts, fill=cyan_core, width=8, joint="curve")

        if mouth_open > 0.1:
            m2 = [(x, y + 18 * mouth_open * math.sin(i / 28.0 * math.pi)) for i, (x, y) in enumerate(m_pts)]
            gd.line(m2, fill=(78, 224, 255, 180), width=10, joint="curve")

        out_img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(radius=14)))
        path = out_dir / f"visor_{name}.png"
        out_img.convert("RGB").save(path)
        return str(path)

    return {
        "greet": render_face("greet", gaze_x=0.0, gaze_y=0.0, blush=0.40, mouth_open=0.25),
        "blink": render_face("blink", gaze_x=0.0, gaze_y=0.0, blink=True, blush=0.40),
        "focus_lake": render_face("focus_lake", gaze_x=0.42, gaze_y=0.05, blush=0.25),
        "happy_watch": render_face("happy_watch", gaze_x=0.32, gaze_y=-0.05, happy_arc=True, blush=0.85, mouth_open=0.45),
        "happy_cam": render_face("happy_cam", gaze_x=0.0, gaze_y=0.0, happy_arc=True, blush=0.80, mouth_open=0.35),
    }


def synth_robot_lakeside_sfx(out_wav: Path, plan: dict[str, Any], events: list[dict[str, Any]]) -> str:
    """Synthesize synchronized stereo water-skipping + robot chime foley WAV sidecar."""
    import numpy as np

    sr = 48000
    dur = float(plan["duration"])
    t_rel = float(plan["t_release"])
    n_total = int(round(dur * sr))
    t_all = np.arange(n_total) / sr
    rng = np.random.default_rng(2026)

    def _lp(x, fc):
        f = np.fft.rfftfreq(len(x), d=1.0 / sr)
        return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1.0 + (f / max(1.0, fc)) ** 4), n=len(x))

    def _bp(x, flo, fhi):
        f = np.fft.rfftfreq(len(x), d=1.0 / sr)
        h = (1.0 / np.sqrt(1.0 + (flo / np.maximum(f, 1.0)) ** 4)) * (1.0 / np.sqrt(1.0 + (f / max(1.0, fhi)) ** 4))
        h[0] = 0.0
        return np.fft.irfft(np.fft.rfft(x) * h, n=len(x))

    def _add(bl, br, mono, start_s, pan=0.0, gain=1.0):
        i0 = int(round(start_s * sr))
        if i0 >= len(bl):
            return
        if i0 < 0:
            mono = mono[-i0:]
            i0 = 0
        end = min(len(bl), i0 + len(mono))
        seg = mono[: end - i0] * gain
        ang = (max(-1.0, min(1.0, pan)) + 1.0) * 0.25 * math.pi
        bl[i0:end] += seg * math.cos(ang)
        br[i0:end] += seg * math.sin(ang)

    bl_n = _bp(rng.standard_normal(n_total), 120.0, 880.0) * (0.75 + 0.25 * np.sin(2 * math.pi * 0.21 * t_all))
    br_n = _bp(rng.standard_normal(n_total), 120.0, 880.0) * (0.75 + 0.25 * np.sin(2 * math.pi * 0.23 * t_all + 1.4))
    buf_l = 0.016 * bl_n / (np.std(bl_n) + 1e-9)
    buf_r = 0.016 * br_n / (np.std(br_n) + 1e-9)

    n_w = int(0.32 * sr)
    tw = np.arange(n_w) / sr
    whoosh = _bp(rng.standard_normal(n_w), 300.0, 1400.0)
    whoosh = whoosh / (np.max(np.abs(whoosh)) + 1e-9) * (np.sin(math.pi * tw / 0.32) ** 1.5) * 0.16
    servo = np.sin(2 * math.pi * (420 * tw + 260 * (tw**2))) * (np.sin(math.pi * tw / 0.32) ** 2.0) * 0.032
    _add(buf_l, buf_r, whoosh + servo, max(0.0, t_rel - 0.16), pan=-0.42)

    n_skips = max(1, plan["skips"])
    for ev in events:
        pan = -0.25 + 0.72 * ((ev["index"] - 1) / max(1, len(events) - 1))
        if ev["kind"] == "skip":
            n = int(0.28 * sr)
            t = np.arange(n) / sr
            slap = _bp(rng.standard_normal(n), 780.0, 3500.0)
            slap = slap / (np.std(slap) + 1e-9) * np.exp(-t / 0.011) * (1.0 - np.exp(-t / 0.0012)) * 0.34
            f0 = 330.0 + (220.0 / n_skips) * (ev["index"] - 1)
            f1 = f0 * 1.85
            tau = 0.025
            ph = 2 * math.pi * (f1 * t + (f1 - f0) * tau * (np.exp(-t / tau) - 1.0))
            plip = (np.sin(ph) + 0.22 * np.sin(2 * ph)) * np.exp(-t / 0.028) * (1.0 - np.exp(-t / 0.0016)) * 0.46
            t_sp = np.maximum(0.0, t - 0.010)
            spray = _bp(rng.standard_normal(n), 1800.0, 7000.0)
            spray = spray / (np.std(spray) + 1e-9) * np.where(t >= 0.010, np.exp(-t_sp / 0.065), 0.0) * 0.14
            sig = (slap + plip + spray) * (0.52 + 0.48 * ev["ripple_amp"])
            gain = 1.0 - 0.18 * ((ev["index"] - 1) / max(1, n_skips - 1))
            _add(buf_l, buf_r, sig, ev["t"], pan=pan, gain=gain)
            _add(buf_l, buf_r, _lp(sig, 1100.0), ev["t"] + 0.15, pan=pan * 0.35, gain=gain * 0.11)
        else:
            n = int(0.68 * sr)
            t = np.arange(n) / sr
            sp = _bp(rng.standard_normal(n), 320.0, 3100.0)
            sp = sp / (np.std(sp) + 1e-9) * np.exp(-t / 0.08) * (1.0 - np.exp(-t / 0.003)) * 0.28
            tb = np.maximum(0.0, t - 0.020)
            ph = 2 * math.pi * (470.0 * tb + 290.0 * 0.052 * (np.exp(-tb / 0.052) - 1.0))
            bloop = (np.sin(ph) + 0.18 * np.sin(2 * ph)) * np.where(t >= 0.020, np.exp(-tb / 0.068), 0.0) * 0.56
            _add(buf_l, buf_r, sp + bloop, ev["t"], pan=pan, gain=0.88)

    # Joyful Pixar robot chime as it stands upright facing camera
    t_chime = float(plan["t_turn_start"]) + 0.15
    for dt_n, freq in [(t_chime, 784.0), (t_chime + 0.12, 1046.5)]:
        if dt_n < dur - 0.25:
            nn = int(0.24 * sr)
            tn = np.arange(nn) / sr
            env = np.exp(-tn / 0.065) * (1.0 - np.exp(-tn / 0.004))
            tone = (np.sin(2 * math.pi * freq * tn) + 0.22 * np.sin(2 * math.pi * freq * 2.0 * tn)) * env * 0.12
            _add(buf_l, buf_r, tone, dt_n, pan=-0.38)

    fi, fo = int(0.18 * sr), int(0.42 * sr)
    buf_l[:fi] *= np.linspace(0, 1, fi)
    buf_r[:fi] *= np.linspace(0, 1, fi)
    buf_l[-fo:] *= np.linspace(1, 0, fo)
    buf_r[-fo:] *= np.linspace(1, 0, fo)

    peak = max(float(np.max(np.abs(buf_l))), float(np.max(np.abs(buf_r))), 1e-6)
    sc = min(2.0, 0.84 / peak) if peak < 0.84 else (0.84 / peak)
    buf_l *= sc
    buf_r *= sc

    inter = np.empty(n_total * 2, dtype=np.int16)
    inter[0::2] = np.clip(buf_l * 32767.0, -32768, 32767).astype(np.int16)
    inter[1::2] = np.clip(buf_r * 32767.0, -32768, 32767).astype(np.int16)
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(inter.tobytes())
    return str(out_wav)


# ─────────────────────────────────────────────────────────────────────────────
# Headless Blender 5.x Cycles Worker for `robot_lakeside_skip`
# ─────────────────────────────────────────────────────────────────────────────


def render_robot_lakeside_in_blender(spec: dict[str, Any], optics: dict[str, Any]) -> dict[str, Any]:
    """Build and render the complete interactive robot-on-pier stone-skipping shot inside Blender."""
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Euler, Vector

    plan = spec["plan"]
    width = int(spec["width"])
    height = int(spec["height"])
    fps = int(spec["fps"])
    samples = int(spec["samples"])
    frames_dir = Path(spec["frames_dir"])
    visor_paths: dict[str, str] = spec["visor_paths"]
    is_portrait = bool(plan["is_portrait"])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    # Default to CPU + persistent data (100% glitch-free with per-frame dynamic water vertex
    # deformation and faster on M1 than Metal RTAS rebuilds). Opt in to Metal via VAGENT_BLENDER_DEVICE=METAL.
    import os as _os

    device_used = "CPU"
    scene.cycles.device = "CPU"
    use_persistent = True
    if _os.environ.get("VAGENT_BLENDER_DEVICE", "").strip().upper() in {"METAL", "GPU"}:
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
                # Dynamic per-frame mesh vertex updates require persistent_data=False on Metal
                use_persistent = False
        except Exception:
            scene.cycles.device = "CPU"
            use_persistent = True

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
    scene.render.image_settings.file_format = "PNG"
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

    # Helper builders
    def make_lathe(name, profile, segments=36, scale=(1.0, 1.0, 1.0)):
        bm = bmesh.new()
        rings = []
        for r, z in profile:
            rings.append(
                [
                    bm.verts.new(
                        (
                            r * math.cos(s / segments * math.tau) * scale[0],
                            r * math.sin(s / segments * math.tau) * scale[1],
                            z * scale[2],
                        )
                    )
                    for s in range(segments)
                ]
            )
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
                    bm.verts.new(
                        (
                            radius * math.sin(theta) * math.cos(phi) * scale[0],
                            radius * math.sin(theta) * math.sin(phi) * scale[1],
                            radius * math.cos(theta) * scale[2],
                        )
                    )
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

    # Materials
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

    # World Physical Sky + soft warm cloud bounce key for sculptural backlit ceramic robot
    world = bpy.data.worlds.new("RobotLakeWorld")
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
    wbg.inputs["Strength"].default_value = float(optics["bg_strength"])
    nt.links.new(sky.outputs["Color"], wbg.inputs["Color"])
    nt.links.new(wbg.outputs["Background"], wout.inputs["Surface"])

    ldata = bpy.data.lights.new("WarmCloudBounce", type="AREA")
    ldata.energy = 28.0
    ldata.size = 2.6
    ldata.color = (1.0, 0.92, 0.84)
    lobj = bpy.data.objects.new("WarmCloudBounce", ldata)
    scene.collection.objects.link(lobj)
    lobj.location = (-2.4, -3.6, 2.4)
    lobj.rotation_euler = (Vector((-1.15, -1.05, 0.95)) - lobj.location).to_track_quat("-Z", "Y").to_euler()

    # Lake water mesh (high-res ripple corridor + seamless outer lake)
    wx0, wx1, wy0, wy1 = -5.5, 11.5, -4.5, 13.5
    nx, ny = 220, 200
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

    # Ridged distant alpine mountains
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

    # Ceramic-White IP Robot Rig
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
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.048)
        pm = bpy.context.active_object
        pm.parent = hnd
        pm.scale = (0.92, 0.72, 1.15)
        pm.data.polygons.foreach_set("use_smooth", [True] * len(pm.data.polygons))
        pm.data.materials.append(mats["ceramic"])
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
    dur = float(plan["duration"])
    g_eff = float(plan["g_eff"])

    def pose_robot(t: float):
        p_step_in = _smoothstep(t_ws, t_wp - 0.04, t)
        p_stand_up = _smoothstep(t_st0, t_st1, t)
        lunge = p_step_in * (1.0 - p_stand_up)

        p_coil = _smoothstep(t_ws + 0.04, t_wp, t)
        p_whip_body = _smoothstep(t_wp - 0.02, t_rel + 0.02, t)
        p_whip_arm = _smoothstep(t_wp + 0.04, t_rel + 0.05, t)
        p_follow_settle = _smoothstep(t_rel + 0.18, t_st1, t)
        p_cheer = _smoothstep(t_ch0, t_ch1, t)
        p_turn_cam = _smoothstep(t_tu0, t_tu1, t)

        r_hip_x = math.radians(-46.0) * lunge
        r_hip_y = math.radians(-8.0) * lunge
        r_knee_x = math.radians(46.0) * lunge
        r_foot_x = -(r_hip_x + r_knee_x)

        l_hip_x = math.radians(28.0) * lunge
        l_hip_y = math.radians(6.0) * lunge
        l_knee_x = math.radians(6.0) * lunge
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

        breath = 0.010 * math.sin(t * 3.4) * (1.0 - 0.7 * lunge)
        happy_hop = 0.026 * math.sin(max(0.0, t - t_st1) * 8.0) * math.exp(-max(0.0, t - t_st1) * 1.9) if t > t_st1 else 0.0
        w_drive = _smoothstep(t_wp - 0.04, t_rel + 0.14, t) * (1.0 - p_stand_up)

        hips_yaw = math.radians(66.0) * lunge + math.radians(12.0) * w_drive
        rig["hips"].location = (0.14 * lunge + 0.10 * w_drive, -0.05 * lunge - 0.04 * w_drive, ground_z + breath + happy_hop)
        rig["hips"].rotation_euler = Euler((0.0, 0.0, hips_yaw), "XYZ")

        torso_yaw = math.radians(-50.0) * p_coil * (1.0 - p_whip_body) + math.radians(40.0) * p_whip_body * (1.0 - p_stand_up)
        torso_pitch = math.radians(24.0) * lunge + math.radians(12.0) * p_whip_body * (1.0 - p_stand_up)
        torso_roll = math.radians(-14.0) * p_coil * (1.0 - p_stand_up) - math.radians(6.0) * p_whip_body * (1.0 - p_stand_up)
        rig["spine"].rotation_euler = Euler((torso_pitch, torso_roll, torso_yaw), "XYZ")

        head_yaw = math.radians(44.0) * p_coil * (1.0 - p_whip_body) - math.radians(28.0) * p_whip_body * (1.0 - p_stand_up) + math.radians(4.0) * p_turn_cam
        head_pitch = math.radians(-22.0) * lunge - math.radians(10.0) * p_whip_body * (1.0 - p_stand_up)
        head_roll = math.radians(5.0) * p_cheer * math.sin(t * 3.6) - torso_roll * 0.65
        rig["head"].rotation_euler = Euler((head_pitch, head_roll, head_yaw), "XYZ")

        r_sh_x = math.radians(-6.0) + math.radians(46.0) * p_coil * (1.0 - p_whip_arm) - math.radians(82.0) * p_whip_arm * (1.0 - p_stand_up) - math.radians(26.0) * p_turn_cam
        r_sh_y = math.radians(-14.0) - math.radians(64.0) * p_coil * (1.0 - p_follow_settle) - math.radians(10.0) * p_cheer
        r_sh_z = math.radians(-22.0) * p_coil * (1.0 - p_whip_arm) + math.radians(38.0) * p_whip_arm * (1.0 - p_stand_up)
        r_elb_x = math.radians(-16.0) - math.radians(48.0) * p_coil * (1.0 - p_whip_arm) - math.radians(10.0) * p_whip_arm * (1.0 - p_stand_up) - math.radians(46.0) * p_turn_cam
        rig["arms"]["right"]["shoulder"].rotation_euler = Euler((r_sh_x, r_sh_y, r_sh_z), "XYZ")
        rig["arms"]["right"]["elbow"].rotation_euler = Euler((r_elb_x, 0.0, 0.0), "XYZ")

        l_sh_x = math.radians(-6.0) - math.radians(58.0) * p_coil * (1.0 - p_whip_body) + math.radians(48.0) * p_whip_body * (1.0 - p_stand_up) - math.radians(26.0) * p_turn_cam
        l_sh_y = math.radians(14.0) + math.radians(30.0) * lunge + math.radians(14.0) * p_cheer
        l_elb_x = math.radians(-16.0) - math.radians(28.0) * p_whip_body * (1.0 - p_stand_up) - math.radians(42.0) * p_turn_cam
        rig["arms"]["left"]["shoulder"].rotation_euler = Euler((l_sh_x, l_sh_y, 0.0), "XYZ")
        rig["arms"]["left"]["elbow"].rotation_euler = Euler((l_elb_x, 0.0, 0.0), "XYZ")

        vt_n = mats["visor_tex_node"]
        vi = mats["visor_imgs"]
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

    # Anchor Skip #1 seamlessly to robot's right-hand release world coordinate at t_rel
    pose_robot(t_rel)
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
        n_d = 54 if is_sink else int(round(28 + 20 * ev["splash_scale"]))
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
    if is_portrait:
        cam_data.sensor_fit = "HORIZONTAL"
    cam_obj = bpy.data.objects.new("RobotLakeCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    t_first = events[0]["t"]
    t_sink = events[-1]["t"]
    n_skips = int(plan["skips"])
    g_drop = g_eff * 1.15
    total_frames = int(plan["total_frames"])
    t_start = time.time()

    for f in range(total_frames):
        t = f / fps
        pose_robot(t)
        bpy.context.view_layer.update()
        grip_pos = rig["arms"]["right"]["grip"].matrix_world.translation.copy()

        # Stone state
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

        # Water ripples
        z = np.zeros_like(base_x)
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
                amp = ((0.044 if is_sink else 0.036) * ev["ripple_amp"]) / np.sqrt(1.0 + ra / 0.36) * math.exp(-0.17 * dt)
                z[active] += amp * env * np.sin(phase)
            if dt < 0.20:
                cm = r < 0.40
                if np.any(cm):
                    rc = r[cm]
                    z[cm] -= (0.060 if is_sink else 0.040) * ev["ripple_amp"] * math.sin((dt / 0.20) * math.pi) * np.exp(-((rc / 0.13) ** 2))
        z *= edge_fade
        coords = np.empty(base_x.size * 3, dtype=np.float32)
        coords[0::3], coords[1::3], coords[2::3] = base_x, base_y, z
        water_obj.data.vertices.foreach_set("co", coords)
        water_obj.data.update()

        # Splash droplets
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

        # Camera (keeps robot 100% framed in left third + ripples across center-right + sky headroom!)
        p_pan = _smoothstep(t_rel, dur * 0.82, t)
        p_settle = _smoothstep(dur * 0.72, dur, t)
        if is_portrait:
            cloc = Vector((-0.58 + 0.55 * p_pan - 0.15 * p_settle, -4.55 + 0.10 * p_pan - 0.35 * p_settle, 1.15 + 0.22 * p_pan + 0.12 * p_settle))
            tloc = Vector((-0.45 + 0.72 * p_pan - 0.22 * p_settle, -0.35 + 1.55 * p_pan - 0.25 * p_settle, 0.94 + 0.06 * p_pan))
            flen = 26.5 - 3.8 * p_pan
        else:
            cloc = Vector((-0.25 + 0.75 * p_pan, -4.45 + 0.20 * p_pan, 1.08 + 0.28 * p_pan))
            tloc = Vector((0.35 + 1.15 * p_pan, 0.15 + 1.65 * p_pan, 0.62 + 0.08 * p_pan))
            flen = 34.0 - 5.0 * p_pan

        cam_obj.location = cloc
        cam_obj.rotation_euler = (tloc - cloc).to_track_quat("-Z", "Y").to_euler()
        cam_obj.data.lens = flen

        scene.render.filepath = str(frames_dir / f"frame_{f:04d}.png")
        bpy.ops.render.render(write_still=True)

    return {
        "device": device_used,
        "frames_rendered": total_frames,
        "elapsed_sec": round(time.time() - t_start, 2),
        "events": events,
    }
