"""Deterministic Blender Cycles Procedural Physics Hero B-Roll Engine.

Dual-purpose module:
1. Imported by ``robotfilm.broll`` (pure Python, zero ``bpy`` dependency at import time)
   to validate/resolve Blender, compute deterministic physics timelines, and invoke
   headless Blender Cycles rendering into a clean H.264 Hero B-Roll MP4.
2. Executed directly by ``blender -b --python robotfilm/blender_physics_broll.py -- --spec <json>``
   to build and ray-trace photorealistic physics metaphors (with automatic Apple Silicon
   Metal GPU acceleration and seamless CPU+OIDN fallback).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

PHYSICS_SCENES: tuple[str, ...] = ("stone_skipping", "robot_lakeside_skip")
DEFAULT_PHYSICS_SCENE = "stone_skipping"
DEFAULT_BLENDER_SAMPLES = 12

# Theme-driven physical sky + water optics so Hero B-Roll blends naturally into
# each VAgent 3D stage world theme and leaves crisp headroom for kinetic titles.
_THEME_OPTICS: dict[str, dict[str, Any]] = {
    "zen_ink_pavilion": {
        "sun_elevation_deg": 3.6,
        "sun_rotation_deg": 6.0,
        "aerosol": 2.65,
        "ozone": 2.4,
        "air": 1.55,
        "bg_strength": 0.86,
        "exposure": -0.20,
        "water_base": (0.004, 0.015, 0.026),
        "mtn_near": (0.022, 0.030, 0.046),
        "mtn_far": (0.038, 0.046, 0.070),
    },
    "warm_atelier": {
        "sun_elevation_deg": 3.2,
        "sun_rotation_deg": 5.0,
        "aerosol": 3.1,
        "ozone": 2.1,
        "air": 1.65,
        "bg_strength": 0.84,
        "exposure": -0.22,
        "water_base": (0.008, 0.014, 0.022),
        "mtn_near": (0.028, 0.024, 0.034),
        "mtn_far": (0.048, 0.040, 0.056),
    },
    "quantum_vault": {
        "sun_elevation_deg": 1.6,
        "sun_rotation_deg": 6.0,
        "aerosol": 2.2,
        "ozone": 4.4,
        "air": 1.75,
        "bg_strength": 0.62,
        "exposure": -0.35,
        "water_base": (0.002, 0.008, 0.022),
        "mtn_near": (0.012, 0.018, 0.036),
        "mtn_far": (0.022, 0.030, 0.058),
    },
    "rainy_metropolis": {
        "sun_elevation_deg": 1.8,
        "sun_rotation_deg": 6.0,
        "aerosol": 2.8,
        "ozone": 3.8,
        "air": 1.70,
        "bg_strength": 0.65,
        "exposure": -0.35,
        "water_base": (0.003, 0.010, 0.020),
        "mtn_near": (0.015, 0.020, 0.034),
        "mtn_far": (0.026, 0.032, 0.052),
    },
    "midnight_forest": {
        "sun_elevation_deg": 1.4,
        "sun_rotation_deg": 6.0,
        "aerosol": 2.0,
        "ozone": 4.6,
        "air": 1.65,
        "bg_strength": 0.58,
        "exposure": -0.38,
        "water_base": (0.002, 0.012, 0.018),
        "mtn_near": (0.010, 0.022, 0.028),
        "mtn_far": (0.020, 0.034, 0.044),
    },
    "morning_metropolis": {
        "sun_elevation_deg": 5.2,
        "sun_rotation_deg": 6.0,
        "aerosol": 1.7,
        "ozone": 1.9,
        "air": 1.35,
        "bg_strength": 0.82,
        "exposure": -0.25,
        "water_base": (0.005, 0.018, 0.032),
        "mtn_near": (0.026, 0.036, 0.056),
        "mtn_far": (0.046, 0.058, 0.086),
    },
}


def resolve_blender_bin(explicit_bin: str | None = None) -> str | None:
    """Locate a usable Blender executable on macOS / Linux."""
    candidates = [
        explicit_bin,
        os.environ.get("VAGENT_BLENDER_BIN"),
        os.environ.get("BLENDER_BIN"),
        shutil.which("blender"),
        "/opt/homebrew/bin/blender",
        "/usr/local/bin/blender",
        "/Applications/Blender.app/Contents/MacOS/Blender",
    ]
    for cand in candidates:
        if cand and Path(cand).is_file():
            return str(cand)
    return None


def infer_physics_scene(prompt: str = "", world_theme: str = "") -> str:
    """Map prompt/theme cues to a deterministic Blender physics scene preset."""
    text = f"{prompt} {world_theme}".lower()
    has_lake = any(k in text for k in ("水漂", "涟漪", "湖", "栈桥", "stone", "skip", "ripple", "lake", "pier", "zen_ink"))
    has_robot = any(k in text for k in ("机器人", "小机", "robot", "host", "ip", "互动", "抛"))
    if has_lake and has_robot:
        return "robot_lakeside_skip"
    if has_lake:
        return "stone_skipping"
    return DEFAULT_PHYSICS_SCENE


def compute_stone_skipping_events(
    *,
    duration: float = 4.0,
    fps: int = 24,
    skips: int = 5,
    is_portrait: bool = True,
) -> dict[str, Any]:
    """Compute exact deterministic N-skip stone trajectory + final sink within ``duration``.

    Designed so all ``skips`` bounces + final plunge + serene concentric ripple
    aftermath fit comfortably inside a 2.5–5.0s Hero B-Roll slot.
    """
    n_skips = max(2, min(12, int(skips)))
    dur = max(2.0, float(duration))
    total_frames = max(1, int(round(dur * fps)))

    # Allocate timeline: ~9% entry glide, ~63% N-skip sequence, ~28% plunge + ripple hold
    t_first = round(dur * 0.09, 4)
    active_window = dur * 0.63

    # Geometrically decreasing arc durations (authentic accelerating "pitter-patter" cadence)
    decay = 0.88 if n_skips <= 6 else 0.91
    raw_weights = [decay**i for i in range(n_skips)]
    weight_sum = sum(raw_weights)
    dts = [active_window * (w / weight_sum) for w in raw_weights]

    # Portrait 9:16 angles trajectory deeper into +Y so all skips stay framed cleanly
    angle_deg = 42.0 if is_portrait else 16.0
    angle_rad = math.radians(angle_deg)
    dir_x = math.cos(angle_rad)
    dir_y = math.sin(angle_rad)

    start_x = -3.6 if is_portrait else -6.8
    start_y = -2.4 if is_portrait else -1.5
    total_span = 11.2 if is_portrait else 15.8

    # Effective gravity tuned so bounce heights read gracefully at any N and duration
    g_eff = 7.2 if dur <= 5.0 else 5.4

    step_weights = [(decay * 0.96) ** i for i in range(n_skips)]
    step_sum = sum(step_weights)
    ds_list = [total_span * (w / step_sum) for w in step_weights]

    events: list[dict[str, Any]] = []
    t = t_first
    s = 0.0
    for idx in range(1, n_skips + 1):
        dt = dts[idx - 1]
        ds = ds_list[idx - 1]
        frac = (idx - 1) / max(1, n_skips - 1)
        x = start_x + s * dir_x
        y = start_y + s * dir_y
        vz_out = 0.5 * g_eff * dt
        peak_h = 0.125 * g_eff * dt * dt
        events.append(
            {
                "index": idx,
                "kind": "skip",
                "t": round(t, 4),
                "frame": int(round(t * fps)),
                "x": round(x, 4),
                "y": round(y, 4),
                "s": round(s, 4),
                "dt_next": round(dt, 4),
                "ds_next": round(ds, 4),
                "vx_hor": round(ds / max(1e-4, dt), 4),
                "vz_out": round(vz_out, 4),
                "peak_h": round(peak_h, 4),
                "ripple_amp": round(1.0 - 0.42 * frac, 3),
                "splash_scale": round(1.0 - 0.48 * frac, 3),
            }
        )
        t += dt
        s += ds

    # Final plunge/sink contact after completing all N skips
    events.append(
        {
            "index": n_skips + 1,
            "kind": "sink",
            "t": round(t, 4),
            "frame": int(round(t * fps)),
            "x": round(start_x + s * dir_x, 4),
            "y": round(start_y + s * dir_y, 4),
            "s": round(s, 4),
            "dt_next": 0.0,
            "ds_next": 0.0,
            "vx_hor": 0.0,
            "vz_out": 0.0,
            "peak_h": 0.0,
            "ripple_amp": 0.92,
            "splash_scale": 0.86,
        }
    )

    return {
        "scene": "stone_skipping",
        "duration": dur,
        "fps": fps,
        "total_frames": total_frames,
        "skips": n_skips,
        "is_portrait": is_portrait,
        "g_eff": g_eff,
        "angle_deg": angle_deg,
        "dir_x": dir_x,
        "dir_y": dir_y,
        "start_x": start_x,
        "start_y": start_y,
        "events": events,
    }


def _stone_state_from_plan(plan: dict[str, Any], t: float):
    events = plan["events"]
    n_skips = plan["skips"]
    g_eff = plan["g_eff"]
    dir_x, dir_y = plan["dir_x"], plan["dir_y"]
    sx0, sy0 = plan["start_x"], plan["start_y"]
    stone_rz = 0.020
    t_first = events[0]["t"]
    t_sink = events[-1]["t"]
    spin_z = 26.0 * t

    if t < t_first:
        dt_in = t_first - t
        v_hor_in = events[0]["vx_hor"] * 1.10
        s = -v_hor_in * dt_in
        z = max(stone_rz, stone_rz + 1.55 * dt_in - 0.35 * g_eff * (dt_in**2))
        return (sx0 + s * dir_x, sy0 + s * dir_y, z), (math.radians(3.0), math.radians(-17.0), spin_z), True

    if t >= t_sink:
        dt_sub = t - t_sink
        vx_rem = events[-2]["vx_hor"] * 0.42
        drag = 3.4
        s = events[-1]["s"] + (vx_rem / drag) * (1.0 - math.exp(-drag * dt_sub))
        z = stone_rz - 1.25 * dt_sub - 0.35 * (dt_sub**2)
        pitch = math.radians(-12.0 + 68.0 * min(1.0, dt_sub * 2.5))
        roll = math.radians(28.0 * min(1.0, dt_sub * 2.5))
        return (sx0 + s * dir_x, sy0 + s * dir_y, z), (roll, pitch, spin_z), (dt_sub < 1.0)

    for i in range(n_skips):
        ev = events[i]
        ev_next = events[i + 1]
        if ev["t"] <= t < ev_next["t"]:
            u = t - ev["t"]
            dt = max(1e-4, ev["dt_next"])
            frac = u / dt
            s = ev["s"] + ev["ds_next"] * frac
            z = stone_rz + ev["vz_out"] * u - 0.5 * g_eff * (u**2)
            pitch = math.radians(-16.0 + 2.5 * math.cos(frac * math.pi))
            roll = math.radians((2.0 + 0.6 * i) * math.sin(t * 15.0 + i))
            return (sx0 + s * dir_x, sy0 + s * dir_y, z), (roll, pitch, spin_z), True

    return (events[-1]["x"], events[-1]["y"], -1.0), (0.0, 0.0, 0.0), False


def _camera_state_from_plan(plan: dict[str, Any], t: float):
    def smoothstep(a: float, b: float, x: float) -> float:
        u = max(0.0, min(1.0, (x - a) / max(1e-5, b - a)))
        return u * u * (3.0 - 2.0 * u)

    dur = plan["duration"]
    events = plan["events"]
    t_sink = events[-1]["t"]
    p_track = smoothstep(0.0, t_sink * 1.05, t)
    p_reveal = smoothstep(t_sink * 0.85, dur, t)

    t_clamped = min(t, t_sink)
    (sx, sy, _), _, _ = _stone_state_from_plan(plan, t_clamped)
    mid_x = 0.5 * (events[0]["x"] + events[-1]["x"])
    mid_y = 0.5 * (events[0]["y"] + events[-1]["y"])

    if plan["is_portrait"]:
        # 9:16 vertical Hero B-Roll composition:
        # Upper ~38% = serene twilight sky negative space (clean canvas for kinetic headline)
        # Middle ~60% horizon = crisp alpine mountain silhouette
        # Lower ~60% = mirror-calm lake + spinning stone + expanding concentric ripples!
        cam_x = -4.2 + 5.8 * p_track - 0.8 * p_reveal
        cam_y = -8.4 + 2.2 * p_track - 1.6 * p_reveal
        cam_z = 1.25 + 0.35 * p_track + 0.95 * p_reveal

        anchor_x = sx * 0.72 + mid_x * 0.28
        anchor_y = sy * 0.72 + mid_y * 0.28
        tgt_x = anchor_x * (1.0 - p_reveal) + mid_x * p_reveal
        tgt_y = anchor_y * (1.0 - p_reveal) + (mid_y + 0.8) * p_reveal
        # Aim slightly higher so horizon sits around ~58-62% frame height, leaving dark/golden
        # clean negative space in the upper third for deterministic typography!
        tgt_z = 0.85 + 0.12 * p_track + 0.15 * p_reveal
        focal_mm = 30.0 - 6.0 * p_reveal
    else:
        cam_x = -8.2 + 10.8 * p_track - 1.5 * p_reveal
        cam_y = -6.2 + 2.0 * p_track - 2.0 * p_reveal
        cam_z = 0.95 + 0.35 * p_track + 0.85 * p_reveal

        anchor_x = sx * 0.76 + mid_x * 0.24
        anchor_y = sy * 0.76 + mid_y * 0.24
        tgt_x = anchor_x * (1.0 - p_reveal) + mid_x * p_reveal
        tgt_y = anchor_y * (1.0 - p_reveal) + mid_y * p_reveal
        tgt_z = 0.42 + 0.14 * p_track + 0.18 * p_reveal
        focal_mm = 40.0 - 11.0 * p_reveal

    return (cam_x, cam_y, cam_z), (tgt_x, tgt_y, tgt_z), focal_mm


def render_blender_physics_clip(
    out_mp4: Path,
    *,
    scene: str = DEFAULT_PHYSICS_SCENE,
    width: int = 1080,
    height: int = 1920,
    fps: int = 24,
    duration: float = 4.0,
    world_theme: str = "zen_ink_pavilion",
    samples: int = DEFAULT_BLENDER_SAMPLES,
    scene_params: dict[str, Any] | None = None,
    blender_bin: str | None = None,
    keep_preview_frames: Path | None = None,
    timeout: int = 900,
) -> dict[str, Any]:
    """Invoke headless Blender Cycles to render a text-free physics Hero B-Roll MP4."""
    blender = resolve_blender_bin(blender_bin)
    if not blender:
        raise FileNotFoundError(
            "Blender executable not found (checked PATH, /opt/homebrew/bin/blender, /Applications/Blender.app)"
        )
    if scene not in PHYSICS_SCENES:
        raise ValueError(f"Unknown physics scene {scene!r} (expected one of {PHYSICS_SCENES})")

    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"

    params = dict(scene_params or {})
    skips = int(params.get("skips", 5))
    r_width = int(params.get("render_width") or width)
    r_height = int(params.get("render_height") or height)
    r_fps = int(params.get("render_fps") or fps)
    is_portrait = height > width

    from .blender_robot_lakeside import (
        compute_robot_lakeside_skip_plan,
        generate_visor_textures_pil,
        synth_robot_lakeside_sfx,
    )

    if scene == "robot_lakeside_skip":
        plan = compute_robot_lakeside_skip_plan(
            duration=duration,
            fps=r_fps,
            skips=skips,
            is_portrait=is_portrait,
        )
    else:
        plan = compute_stone_skipping_events(
            duration=duration,
            fps=r_fps,
            skips=skips,
            is_portrait=is_portrait,
        )

    with tempfile.TemporaryDirectory(prefix="vagent_blender_physics_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        frames_dir = tmp_path / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        spec_path = tmp_path / "spec.json"
        result_path = tmp_path / "result.json"

        spec_payload: dict[str, Any] = {
            "scene": scene,
            "width": r_width,
            "height": r_height,
            "fps": r_fps,
            "duration": float(duration),
            "world_theme": str(world_theme),
            "samples": max(4, int(samples)),
            "frames_dir": str(frames_dir),
            "result_path": str(result_path),
            "plan": plan,
        }
        if scene == "robot_lakeside_skip":
            spec_payload["visor_paths"] = generate_visor_textures_pil(tmp_path / "visor")

        spec_path.write_text(json.dumps(spec_payload, indent=2), encoding="utf-8")

        cmd = [
            blender,
            "-b",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--spec",
            str(spec_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "")[-1200:]
            raise RuntimeError(f"Blender physics render failed (exit {proc.returncode}): {tail}")

        if not result_path.is_file():
            raise RuntimeError("Blender physics render completed without writing result.json")
        render_meta = json.loads(result_path.read_text(encoding="utf-8"))

        # Optionally preserve a few key PNGs for visual QA / debugging
        if keep_preview_frames is not None:
            keep_preview_frames.mkdir(parents=True, exist_ok=True)
            total = plan["total_frames"]
            sample_indices = sorted({0, total // 4, total // 2, (3 * total) // 4, max(0, total - 1)})
            for idx in sample_indices:
                src_png = frames_dir / f"frame_{idx:04d}.png"
                if src_png.is_file():
                    shutil.copy2(src_png, keep_preview_frames / src_png.name)

        # Encode clean text-free, audio-free (-an) H.264 Hero B-Roll MP4 at exact target size & fps
        vf_parts = []
        if r_width != int(width) or r_height != int(height):
            vf_parts.append(f"scale={int(width)}:{int(height)}:flags=lanczos")
        if r_fps != int(fps):
            vf_parts.append(f"fps={int(fps)}")
        ff_cmd = [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-framerate",
            str(r_fps),
            "-i",
            str(frames_dir / "frame_%04d.png"),
            "-an",
        ]
        if vf_parts:
            ff_cmd.extend(["-vf", ",".join(vf_parts)])
        ff_cmd.extend([
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ])
        subprocess.run(ff_cmd, check=True)

    final_events = render_meta.get("events") or plan["events"]
    sfx_wav: str | None = None
    if params.get("emit_sfx") and scene == "robot_lakeside_skip":
        sfx_wav = synth_robot_lakeside_sfx(out_mp4.with_suffix(".sfx.wav"), plan, final_events)

    return {
        "provider": "blender_physics",
        "scene": scene,
        "world_theme": world_theme,
        "skips": skips,
        "width": int(width),
        "height": int(height),
        "fps": int(fps),
        "duration": float(duration),
        "samples": int(samples),
        "device": render_meta.get("device", "CPU"),
        "elapsed_sec": render_meta.get("elapsed_sec", 0.0),
        "events": final_events,
        "sfx_wav": sfx_wav,
        "video": str(out_mp4),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Headless Blender 5.x Cycles Execution Entry Point
# ─────────────────────────────────────────────────────────────────────────────


def _run_blender_worker(spec_path: str) -> None:
    import sys as _sys

    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    result_path = Path(spec["result_path"])
    optics = _THEME_OPTICS.get(spec["world_theme"], _THEME_OPTICS["zen_ink_pavilion"])

    if spec.get("scene") == "robot_lakeside_skip":
        here = str(Path(__file__).resolve().parent)
        if here not in _sys.path:
            _sys.path.insert(0, here)
        from blender_robot_lakeside import render_robot_lakeside_in_blender

        meta = render_robot_lakeside_in_blender(spec, optics)
        result_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return

    import bmesh
    import bpy
    import numpy as np
    from mathutils import Euler, Vector

    plan = spec["plan"]
    events = plan["events"]
    width = int(spec["width"])
    height = int(spec["height"])
    fps = int(spec["fps"])
    samples = int(spec["samples"])
    frames_dir = Path(spec["frames_dir"])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    # Default to CPU + persistent data (glitch-free with dynamic per-frame water vertex updates);
    # opt in to Metal GPU via VAGENT_BLENDER_DEVICE=METAL (automatically disables persistent_data).
    device_used = "CPU"
    scene.cycles.device = "CPU"
    use_persistent = True
    if os.environ.get("VAGENT_BLENDER_DEVICE", "").strip().upper() in {"METAL", "GPU"}:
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

    # World Physical Sky
    world = bpy.data.worlds.new("HeroPhysicsWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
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
    bg.inputs["Strength"].default_value = float(optics["bg_strength"])
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Water material (mirror-calm IOR 1.333 + subtle micro-shimmer)
    water_mat = bpy.data.materials.new("HeroLakeWater")
    wnt = water_mat.node_tree
    wnt.nodes.clear()
    w_out = wnt.nodes.new("ShaderNodeOutputMaterial")
    w_bsdf = wnt.nodes.new("ShaderNodeBsdfPrincipled")
    w_bsdf.inputs["Base Color"].default_value = (*optics["water_base"], 1.0)
    w_bsdf.inputs["Roughness"].default_value = 0.010
    w_bsdf.inputs["IOR"].default_value = 1.333
    if "Specular IOR Level" in w_bsdf.inputs:
        w_bsdf.inputs["Specular IOR Level"].default_value = 0.78
    if "Coat Weight" in w_bsdf.inputs:
        w_bsdf.inputs["Coat Weight"].default_value = 0.70
    if "Coat Roughness" in w_bsdf.inputs:
        w_bsdf.inputs["Coat Roughness"].default_value = 0.006
    tc = wnt.nodes.new("ShaderNodeTexCoord")
    ns = wnt.nodes.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = 18.0
    ns.inputs["Detail"].default_value = 3.0
    bp = wnt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.0045
    bp.inputs["Distance"].default_value = 0.012
    wnt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    wnt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
    wnt.links.new(bp.outputs["Normal"], w_bsdf.inputs["Normal"])
    wnt.links.new(w_bsdf.outputs["BSDF"], w_out.inputs["Surface"])

    # Stone material
    stone_mat = bpy.data.materials.new("HeroRiverStone")
    snt = stone_mat.node_tree
    snt.nodes.clear()
    s_out = snt.nodes.new("ShaderNodeOutputMaterial")
    s_bsdf = snt.nodes.new("ShaderNodeBsdfPrincipled")
    s_bsdf.inputs["Base Color"].default_value = (0.08, 0.085, 0.09, 1.0)
    s_bsdf.inputs["Roughness"].default_value = 0.20
    if "Coat Weight" in s_bsdf.inputs:
        s_bsdf.inputs["Coat Weight"].default_value = 0.92
    if "Coat Roughness" in s_bsdf.inputs:
        s_bsdf.inputs["Coat Roughness"].default_value = 0.04
    snt.links.new(s_bsdf.outputs["BSDF"], s_out.inputs["Surface"])

    # Crystal clear water splash material
    splash_mat = bpy.data.materials.new("HeroSplashWater")
    spnt = splash_mat.node_tree
    spnt.nodes.clear()
    sp_out = spnt.nodes.new("ShaderNodeOutputMaterial")
    sp_mix = spnt.nodes.new("ShaderNodeMixShader")
    sp_glass = spnt.nodes.new("ShaderNodeBsdfGlass")
    sp_gloss = spnt.nodes.new("ShaderNodeBsdfGlossy")
    sp_glass.inputs["Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    sp_glass.inputs["Roughness"].default_value = 0.015
    sp_glass.inputs["IOR"].default_value = 1.333
    sp_gloss.inputs["Color"].default_value = (1.0, 0.95, 0.86, 1.0)
    sp_gloss.inputs["Roughness"].default_value = 0.08
    sp_mix.inputs["Fac"].default_value = 0.18
    spnt.links.new(sp_glass.outputs["BSDF"], sp_mix.inputs[1])
    spnt.links.new(sp_gloss.outputs["BSDF"], sp_mix.inputs[2])
    spnt.links.new(sp_mix.outputs["Shader"], sp_out.inputs["Surface"])

    # Adaptive inner water mesh tightly bounding all ripple centers + seamless outer lake
    xs_ev = [e["x"] for e in events]
    ys_ev = [e["y"] for e in events]
    wx0, wx1 = min(xs_ev) - 5.5, max(xs_ev) + 6.5
    wy0, wy1 = min(ys_ev) - 5.5, max(ys_ev) + 7.5
    nx, ny = 220, 180
    xs = np.linspace(wx0, wx1, nx, dtype=np.float64)
    ys = np.linspace(wy0, wy1, ny, dtype=np.float64)
    xx, yy = np.meshgrid(xs, ys, indexing="xy")
    base_x = xx.ravel()
    base_y = yy.ravel()

    def _edge_win(arr, lo, hi, margin=1.5):
        w = np.clip((arr - lo) / margin, 0.0, 1.0) * np.clip((hi - arr) / margin, 0.0, 1.0)
        return w * w * (3.0 - 2.0 * w)

    edge_fade = _edge_win(base_x, wx0, wx1, 1.6) * _edge_win(base_y, wy0, wy1, 1.6)
    verts = np.column_stack([base_x, base_y, np.zeros_like(base_x)]).tolist()
    faces = [
        (j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i)
        for j in range(ny - 1)
        for i in range(nx - 1)
    ]
    w_mesh = bpy.data.meshes.new("WaterInnerMesh")
    w_mesh.from_pydata(verts, [], faces)
    w_mesh.polygons.foreach_set("use_smooth", [True] * len(w_mesh.polygons))
    w_mesh.update()
    water_obj = bpy.data.objects.new("WaterInner", w_mesh)
    scene.collection.objects.link(water_obj)
    water_obj.data.materials.append(water_mat)

    outer_verts = [
        (-340.0, -60.0, 0.0), (340.0, -60.0, 0.0), (340.0, 320.0, 0.0), (-340.0, 320.0, 0.0),
        (wx0, wy0, 0.0), (wx1, wy0, 0.0), (wx1, wy1, 0.0), (wx0, wy1, 0.0),
    ]
    outer_faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    o_mesh = bpy.data.meshes.new("WaterOuterMesh")
    o_mesh.from_pydata(outer_verts, [], outer_faces)
    o_mesh.update()
    outer_obj = bpy.data.objects.new("WaterOuter", o_mesh)
    scene.collection.objects.link(outer_obj)
    outer_obj.data.materials.append(water_mat)

    # Ridged distant alpine mountain silhouettes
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
        ("MidAlps", 172.0, 320.0, 14.0, optics["mtn_near"], 1.4),
        ("FarAlps", 248.0, 420.0, 27.0, optics["mtn_far"], 3.7),
    ]:
        mnx, mny = 260, 8
        mxs = np.linspace(-x_span, x_span, mnx)
        mys = np.linspace(y_dist - 10.0, y_dist + 28.0, mny)
        u = mxs / (46.0 if h_scale > 5.0 else 10.0)
        skyline = _ridged(u, seed=seed)
        sun_x = -y_dist * math.tan(math.radians(float(optics["sun_rotation_deg"])))
        valley = 1.0 - 0.58 * np.exp(-((mxs - sun_x) / (0.28 * y_dist)) ** 2)
        mverts = []
        for j, y in enumerate(mys):
            denv = math.sin((j / (mny - 1)) * math.pi) ** 0.75
            snoise = 0.90 + 0.20 * _ridged(u * 2.1 + j * 0.4, seed=seed + 7.0)
            mzs = np.maximum(-0.4, h_scale * skyline * valley * denv * snoise - 0.25)
            for i in range(mnx):
                mverts.append((float(mxs[i]), float(y), float(mzs[i])))
        mfaces = [
            (j * mnx + i, j * mnx + i + 1, (j + 1) * mnx + i + 1, (j + 1) * mnx + i)
            for j in range(mny - 1)
            for i in range(mnx - 1)
        ]
        mm = bpy.data.meshes.new(m_name + "Mesh")
        mm.from_pydata(mverts, [], mfaces)
        mm.polygons.foreach_set("use_smooth", [True] * len(mm.polygons))
        mm.update()
        mobj = bpy.data.objects.new(m_name, mm)
        scene.collection.objects.link(mobj)
        mmat = bpy.data.materials.new(m_name + "Mat")
        mnt = mmat.node_tree
        mbsdf = mnt.nodes.get("Principled BSDF")
        mbsdf.inputs["Base Color"].default_value = (*m_col, 1.0)
        mbsdf.inputs["Roughness"].default_value = 0.96
        mobj.data.materials.append(mmat)

    # Flat river skipping stone
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        zf = math.copysign(abs(z) ** 0.78, z)
        asym = 1.0 + 0.06 * math.sin(x * 3.1 + 0.4) + 0.04 * math.cos(y * 4.2 - 0.7)
        v.co = Vector((x * 0.115 * asym, y * 0.092 * asym, zf * 0.022))
    st_mesh = bpy.data.meshes.new("HeroStoneMesh")
    bm.to_mesh(st_mesh)
    bm.free()
    st_mesh.polygons.foreach_set("use_smooth", [True] * len(st_mesh.polygons))
    st_mesh.update()
    stone_obj = bpy.data.objects.new("HeroStone", st_mesh)
    scene.collection.objects.link(stone_obj)
    stone_obj.data.materials.append(stone_mat)

    # Ballistic crystal water droplets
    rng = np.random.default_rng(108)
    drop_specs = []
    dir_ang = math.atan2(plan["dir_y"], plan["dir_x"])
    for ev in events:
        is_sink = ev["kind"] == "sink"
        n_d = 56 if is_sink else int(round(28 + 20 * ev["splash_scale"]))
        sc = ev["splash_scale"]
        for k in range(n_d):
            if is_sink:
                ang = rng.uniform(0.0, 2.0 * math.pi)
                spd = rng.uniform(0.05, 0.35) if k < 14 else rng.uniform(0.45, 1.35)
                vz = rng.uniform(1.6, 2.7) if k < 14 else rng.uniform(0.9, 1.95)
                rad = rng.uniform(0.007, 0.016)
                delay = rng.uniform(0.0, 0.04)
            else:
                side = rng.choice([-1.0, 1.0]) * rng.uniform(0.35, 1.15) if rng.random() < 0.5 else rng.normal(0.0, 0.42)
                ang = dir_ang + side
                spd = (0.45 + 0.32 * ev["vx_hor"]) * rng.uniform(0.4, 1.05) * (0.55 + 0.45 * sc)
                vz = rng.uniform(0.8, 1.9) * (0.55 + 0.5 * sc)
                rad = rng.uniform(0.006, 0.0145) * (0.72 + 0.35 * sc)
                delay = rng.uniform(0.0, 0.025)
            drop_specs.append(
                {
                    "t0": ev["t"] + delay,
                    "ox": ev["x"] + rng.uniform(-0.04, 0.04),
                    "oy": ev["y"] + rng.uniform(-0.04, 0.04),
                    "vx": math.cos(ang) * spd,
                    "vy": math.sin(ang) * spd,
                    "vz": vz,
                    "rad": rad,
                }
            )

    bm_d = bmesh.new()
    bmesh.ops.create_icosphere(bm_d, subdivisions=2, radius=1.0)
    d_mesh = bpy.data.meshes.new("DropMesh")
    bm_d.to_mesh(d_mesh)
    bm_d.free()
    d_mesh.polygons.foreach_set("use_smooth", [True] * len(d_mesh.polygons))
    d_mesh.update()
    d_mesh.materials.append(splash_mat)

    drop_objs = []
    for i, sp in enumerate(drop_specs):
        o = bpy.data.objects.new(f"Drop_{i}", d_mesh)
        o.location = (0.0, 0.0, -5.0)
        scene.collection.objects.link(o)
        drop_objs.append((o, sp))

    # Camera
    cam_data = bpy.data.cameras.new("HeroCam")
    cam_data.clip_start = 0.05
    cam_data.clip_end = 800.0
    cam_data.sensor_width = 36.0
    if plan["is_portrait"]:
        cam_data.sensor_fit = "HORIZONTAL"
    cam_obj = bpy.data.objects.new("HeroCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    g_drop = plan["g_eff"] * 1.15
    total_frames = plan["total_frames"]
    t_start = time.time()

    for f in range(total_frames):
        t = f / fps

        # Update multi-source ripple surface
        z = np.zeros_like(base_x)
        for ev in events:
            dt = t - ev["t"]
            if dt <= 0.0:
                continue
            dx = base_x - ev["x"]
            dy = base_y - ev["y"]
            r = np.sqrt(dx * dx + dy * dy)
            is_sink = ev["kind"] == "sink"
            c_w = 1.48 if is_sink else (1.58 - 0.025 * (ev["index"] - 1))
            trail = c_w * dt - r
            active = (trail > -0.28) & (trail < (3.8 + 0.5 * dt))
            if np.any(active):
                tr = trail[active]
                ra = r[active]
                lead = 0.5 * (1.0 + np.tanh(tr / 0.11))
                env = lead * np.exp(-((tr - 0.62) / (0.72 + 0.22 * dt)) ** 2)
                kw = 10.2 if is_sink else 12.2
                phase = kw * tr + 0.85 * (np.maximum(0.0, tr) ** 1.35)
                amp = ((0.044 if is_sink else 0.036) * ev["ripple_amp"]) / np.sqrt(1.0 + ra / 0.36) * math.exp(-0.17 * dt)
                z[active] += amp * env * np.sin(phase)
            if dt < 0.20:
                cm = r < 0.40
                if np.any(cm):
                    rc = r[cm]
                    cd = (0.060 if is_sink else 0.040) * ev["ripple_amp"] * math.sin((dt / 0.20) * math.pi)
                    z[cm] -= cd * np.exp(-((rc / 0.13) ** 2))
        z *= edge_fade
        coords = np.empty(base_x.size * 3, dtype=np.float32)
        coords[0::3] = base_x
        coords[1::3] = base_y
        coords[2::3] = z
        water_obj.data.vertices.foreach_set("co", coords)
        water_obj.data.update()

        # Stone
        pos, rot, vis = _stone_state_from_plan(plan, t)
        stone_obj.location = pos
        stone_obj.rotation_euler = Euler(rot, "XYZ")
        stone_obj.hide_render = not vis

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

        # Camera
        cloc, tloc, flen = _camera_state_from_plan(plan, t)
        cam_obj.location = cloc
        cam_obj.rotation_euler = (Vector(tloc) - Vector(cloc)).to_track_quat("-Z", "Y").to_euler()
        cam_obj.data.lens = flen

        scene.render.filepath = str(frames_dir / f"frame_{f:04d}.png")
        bpy.ops.render.render(write_still=True)

    elapsed = round(time.time() - t_start, 2)
    result_path.write_text(
        json.dumps(
            {
                "device": device_used,
                "frames_rendered": total_frames,
                "elapsed_sec": elapsed,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    import sys

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", required=True)
    ns = parser.parse_args(argv)
    _run_blender_worker(ns.spec)
