"""Deterministic visual look-metrics & gates for Vagent frames and MP4 videos.

Inspired by papercraft's ``measure.py`` (pure numpy + Pillow; ffmpeg only for MP4 input).
Computes repeatable tone, saturation, shadow warmth, vignette balance, local contrast,
empty-tile share (``barePct``), and sky-stage edge energy across Vagent visual profiles:

- ``robot_night``: default Prop-Free Robot + below-the-moon transparent Manim sky stage
- ``grace_editorial``: ～GRACE full-screen editorial typography & data layouts
- ``generic``: loose universal sanity checks (black frames, blown highlights, empty screens)
"""
from __future__ import annotations

import argparse
import io
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}


def _gate(
    lo: float | None = None,
    hi: float | None = None,
    tol: float | None = None,
    low: str = "",
    high: str = "",
) -> dict[str, Any]:
    return {"min": lo, "max": hi, "tol": tol, "low": low, "high": high}


PROFILES: dict[str, dict[str, dict[str, Any]]] = {
    "robot_night": {
        "lumaP5": _gate(0.01, 0.20, 0.06, "暗部死黑过重：略提夜空底色或地平线环境光", "暗部发灰发飘：加深夜空与地面暗部"),
        "lumaP50": _gate(0.04, 0.34, 0.10, "画面整体偏暗：提升天空雾光或月光照明", "夜色过亮偏白：压低背景亮度以突出舞台文字"),
        "lumaP95": _gate(0.22, 0.90, 0.12, "缺乏亮部主视觉：检查天空舞台文字、月亮与机器人线条亮度", "高亮过曝：降低辉光强度或白色填充"),
        "clipPct": _gate(None, 3.5, 1.5, "", "高光溢出色块过多：压低过亮纯白区域"),
        "satMean": _gate(0.14, 0.72, 0.14, "色彩过于灰淡：加强珊瑚红/薄荷绿/金色的语义点缀", "饱和度过高显得刺眼：收敛背景与卡片饱和度"),
        "shadowWarmth": _gate(None, 0.12, 0.18, "", "夜景暗部偏棕暖：保持深蓝/靛青夜色基调"),
        "cornerCentre": _gate(0.12, 1.35, 0.25, "四角压暗过重接近纯黑：减弱暗角强度", "四角比中心更亮：检查主体舞台对比度"),
        "localContrast": _gate(0.018, None, 0.020, "主体与背景局部对比度偏低：增强文字与卡片边线对比", ""),
        "barePct": _gate(None, 75.0, 15.0, "", "画面大面积空洞无细节：检查天空舞台或主体是否缺失"),
        "stageEdgeEnergy": _gate(0.015, None, 0.015, "天空舞台区域边缘能量极低：疑似空面板或 Manim 动画未入场", ""),
    },
    "grace_editorial": {
        "lumaP5": _gate(0.02, 0.55, 0.10, "文字或暗色块死黑：优先使用深墨蓝而非纯黑", "缺乏深色文字锚点：增强排版对比"),
        "lumaP50": _gate(0.06, 0.94, 0.18, "版面整体偏暗：核查底色与文字可读性", "版面过亮刺眼：改用柔纸白而非纯白"),
        "lumaP95": _gate(0.45, 0.99, 0.10, "高光/主标题偏暗：提高标题文字对比度", ""),
        "clipPct": _gate(None, 18.0, 8.0, "", "纯白过曝面积偏大：使用暖纸底色代替纯 #FFFFFF"),
        "satMean": _gate(0.03, 0.65, 0.14, "版面缺乏色彩层次", "饱和度过高失去杂志克制感"),
        "localContrast": _gate(0.020, None, 0.020, "图文局部对比偏弱", ""),
        "barePct": _gate(None, 88.0, 15.0, "", "内容区空洞比例偏高：检查组件是否按时入场"),
    },
    "world_bg_3d": {
        "lumaP5": _gate(0.015, 0.22, 0.06, "背景暗部死黑过重：提高 depth.shadow_lift 或环境光底噪", "背景暗部偏灰：略降 shadow_lift 保持深邃纵深"),
        "lumaP50": _gate(0.05, 0.34, 0.10, "背景整体偏暗：提升中景反光或雾效环境光", "背景整体过亮：压低背景曝光以突出前景合成层"),
        "lumaP95": _gate(0.18, 0.86, 0.12, "背景缺乏高光边缘层次：增强 rim_highlight 或光柱能量", "背景高光过曝：压低 rim_highlight 或辉光强度"),
        "clipPct": _gate(None, 2.5, 1.0, "", "背景过曝纯白像素过多：收敛高亮元素并提高 sky_safe_dim"),
        "blackCrushPct": _gate(None, 18.0, 8.0, "", "背景极端死黑面积占比偏高：提高 depth.shadow_lift 与地面微弱反光"),
        "skyZoneLumaP90": _gate(None, 0.44, 0.10, "", "天空舞台合成区(y=385..985)背景偏亮：提高 sky_safe_dim 保护文字可读性"),
        "localContrast": _gate(0.004, None, 0.012, "背景空间层次与边缘对比偏弱（疑似空白纯色屏）：增强纵深结构与轮廓层次", ""),
    },
    "generic": {
        "lumaP50": _gate(0.02, 0.96, 0.20, "画面疑似全黑", "画面疑似全白"),
        "clipPct": _gate(None, 25.0, None, "", "过曝像素过多"),
        "localContrast": _gate(0.010, None, None, "画面几乎无边缘细节（疑似黑屏或静止纯色）", ""),
    },
}

# Daylight has a higher black floor and a brighter midtone than moonlight.
# Keep the same clipping, contrast, detail and stage readability checks.
PROFILES["robot_morning"] = {
    **PROFILES["robot_night"],
    "lumaP5": _gate(0.02, 0.32, 0.06, "晨景暗部细节丢失", "晨景缺乏深色层次"),
    "lumaP50": _gate(0.20, 0.63, 0.10, "晨景整体偏暗", "晨景整体过亮，检查主体对比度"),
    "shadowWarmth": _gate(None, 0.32, 0.18, "", "晨景阴影偏色过重"),
}


def robot_look_profile(plan: dict) -> str:
    theme = plan.get("world_theme")
    mode = (plan.get("world_spec") or {}).get("city_mode")
    if theme == "morning_metropolis" or (theme == "rainy_metropolis" and mode == "morning_clear"):
        return "robot_morning"
    return "robot_night"


SUMMARY_KEYS = (
    "lumaP5", "lumaP50", "lumaP95", "clipPct",
    "satMean", "shadowWarmth", "cornerCentre",
    "localContrast", "barePct", "stageEdgeEnergy",
)


def extract_video_frame(path: Path, at_sec: float) -> Image.Image:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH; required to measure MP4 frames")
    cmd = [
        exe, "-v", "error", "-ss", f"{float(at_sec):.3f}", "-i", str(path),
        "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"ffmpeg could not read frame at {at_sec}s from {path}: {proc.stderr.decode(errors='ignore')[:240]}")
    return Image.open(io.BytesIO(proc.stdout)).convert("RGB")


def _prepare_rgb(im: Image.Image, short_side: int = 540) -> np.ndarray:
    if im.mode != "RGB":
        im = im.convert("RGB")
    w0, h0 = im.size
    scale = short_side / max(1, min(w0, h0))
    if abs(scale - 1.0) > 0.02:
        w, h = max(1, int(round(w0 * scale))), max(1, int(round(h0 * scale)))
        im = im.resize((w, h), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.uint8)


def _sobel_mag(luma: np.ndarray) -> np.ndarray:
    p = np.pad(luma, 1, mode="edge")
    gx = (
        -p[:-2, :-2] + p[:-2, 2:]
        - 2.0 * p[1:-1, :-2] + 2.0 * p[1:-1, 2:]
        - p[2:, :-2] + p[2:, 2:]
    ) * 0.25
    gy = (
        -p[:-2, :-2] - 2.0 * p[:-2, 1:-1] - p[:-2, 2:]
        + p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]
    ) * 0.25
    return np.hypot(gx, gy)


def measure_rgb(rgb_u8: np.ndarray) -> dict[str, float]:
    """Compute core visual look metrics on an ``(H, W, 3)`` uint8 RGB image."""
    arr = np.asarray(rgb_u8, dtype=np.float32) / 255.0
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError(f"Expected (H, W, 3+) RGB array, got shape {arr.shape}")
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    h, w = r.shape

    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    p5, p50, p95 = np.percentile(luma, [5, 50, 95])
    luma_mean = float(np.mean(luma))
    clip_pct = float(np.mean((r >= 250.0 / 255.0) & (g >= 250.0 / 255.0) & (b >= 250.0 / 255.0)) * 100.0)
    black_crush_pct = float(np.mean(luma < 0.012) * 100.0)

    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    sat = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    sat_mean = float(np.mean(sat))
    chroma_p95 = float(np.percentile(delta * 100.0, 95))

    # Shadow warmth on darkest 20% pixels: positive = warm brown/amber, negative = cool navy/indigo
    dark_thr = float(np.percentile(luma, 20))
    dark_mask = luma <= max(dark_thr, 1e-4)
    if np.any(dark_mask):
        dr = float(np.mean(r[dark_mask]))
        db = float(np.mean(b[dark_mask]))
        shadow_warmth = (dr - db) / max(0.05, dr + db)
    else:
        shadow_warmth = 0.0

    # Corner vs centre luma ratio (vignette / framing balance)
    cw, ch = max(1, w // 6), max(1, h // 6)
    corners = np.concatenate([
        luma[:ch, :cw].ravel(),
        luma[:ch, -cw:].ravel(),
        luma[-ch:, :cw].ravel(),
        luma[-ch:, -cw:].ravel(),
    ])
    centre = luma[h // 4 : (3 * h) // 4, w // 4 : (3 * w) // 4]
    corner_centre = float(np.mean(corners) / max(1e-4, float(np.mean(centre))))

    # Edge energy / local contrast + empty-tile share in main content band (y in 15%..85%)
    edges = _sobel_mag(luma)
    by0, by1 = int(0.15 * h), int(0.85 * h)
    band = edges[by0:by1, :]
    local_contrast = float(np.mean(band))

    tile = max(8, min(32, min(w, h) // 16))
    bh, bw = band.shape
    ny, nx = max(1, bh // tile), max(1, bw // tile)
    cropped = band[: ny * tile, : nx * tile].reshape(ny, tile, nx, tile)
    tile_means = cropped.mean(axis=(1, 3))
    bare_pct = float(np.mean(tile_means < 0.012) * 100.0)

    # Below-the-moon sky stage box on 9:16 portrait (x: 40..1040/1080, y: 385..985/1920)
    if h > w:
        sx0, sx1 = int(round(40 / 1080 * w)), int(round(1040 / 1080 * w))
        sy0, sy1 = int(round(385 / 1920 * h)), int(round(985 / 1920 * h))
        stage_edge = float(np.mean(edges[sy0:sy1, sx0:sx1]))
        sky_band = luma[sy0:sy1, sx0:sx1]
        sky_zone_p50 = float(np.percentile(sky_band, 50))
        sky_zone_p90 = float(np.percentile(sky_band, 90))
    else:
        stage_edge = local_contrast
        sky_zone_p50 = float(p50)
        sky_zone_p90 = float(p95)

    return {
        "lumaP5": round(float(p5), 4),
        "lumaP50": round(float(p50), 4),
        "lumaP95": round(float(p95), 4),
        "lumaMean": round(luma_mean, 4),
        "clipPct": round(clip_pct, 2),
        "blackCrushPct": round(black_crush_pct, 2),
        "skyZoneLumaP50": round(sky_zone_p50, 4),
        "skyZoneLumaP90": round(sky_zone_p90, 4),
        "satMean": round(sat_mean, 4),
        "chromaP95": round(chroma_p95, 1),
        "shadowWarmth": round(float(shadow_warmth), 4),
        "cornerCentre": round(corner_centre, 3),
        "localContrast": round(local_contrast, 4),
        "barePct": round(bare_pct, 1),
        "stageEdgeEnergy": round(stage_edge, 4),
    }


def measure_cairo_surface(surface, *, short_side: int = 540) -> dict[str, float]:
    """Measure a Cairo ARGB32 surface directly without disk I/O."""
    w, h = surface.get_width(), surface.get_height()
    bgra = np.frombuffer(surface.get_data(), dtype=np.uint8).reshape((h, w, 4))
    rgb = bgra[:, :, [2, 1, 0]].copy()
    im = Image.fromarray(rgb, mode="RGB")
    return measure_rgb(_prepare_rgb(im, short_side=short_side))


def evaluate_gates(
    metrics: dict[str, float],
    *,
    profile: str = "robot_night",
    target_metrics: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Check metrics against profile ranges (and optional target tolerances)."""
    if profile not in PROFILES:
        raise ValueError(f"Unknown look profile {profile!r}; choose from {sorted(PROFILES)}")
    gates = PROFILES[profile]
    checks: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for key, spec in gates.items():
        if key not in metrics:
            continue
        val = float(metrics[key])
        lo, hi, tol = spec["min"], spec["max"], spec["tol"]
        status = "PASS"
        hint = ""
        if lo is not None and val < lo:
            status = "WARN"
            hint = spec["low"] or f"{key}={val} below min {lo}"
        elif hi is not None and val > hi:
            status = "WARN"
            hint = spec["high"] or f"{key}={val} above max {hi}"
        elif target_metrics is not None and tol is not None and key in target_metrics:
            diff = val - float(target_metrics[key])
            if abs(diff) > tol:
                status = "WARN"
                hint = f"drifted {diff:+.3f} from target {target_metrics[key]} (tol ±{tol})"
        row = {
            "metric": key,
            "value": val,
            "min": lo,
            "max": hi,
            "target": target_metrics.get(key) if target_metrics else None,
            "status": status,
            "hint": hint,
        }
        checks.append(row)
        if status == "WARN":
            warnings.append({"metric": key, "value": val, "hint": hint})

    return {
        "profile": profile,
        "ok": len(warnings) == 0,
        "metrics": metrics,
        "checks": checks,
        "warnings": warnings,
    }


def measure_image(
    path: Path,
    *,
    profile: str = "robot_night",
    target: Path | None = None,
    short_side: int = 540,
) -> dict[str, Any]:
    rgb = _prepare_rgb(Image.open(path), short_side=short_side)
    metrics = measure_rgb(rgb)
    target_metrics = None
    if target is not None:
        target_metrics = measure_rgb(_prepare_rgb(Image.open(target), short_side=short_side))
    res = evaluate_gates(metrics, profile=profile, target_metrics=target_metrics)
    res["source"] = str(path)
    return res


def format_report_text(results: list[dict[str, Any]], *, compact: bool = False) -> str:
    lines: list[str] = []
    if compact:
        header = "source | ok | " + " | ".join(SUMMARY_KEYS)
        lines.append(header)
        lines.append("-" * len(header))
        for res in results:
            m = res["metrics"]
            tag = "PASS" if res["ok"] else f"WARN({len(res['warnings'])})"
            vals = " | ".join(f"{m.get(k, '-')}" for k in SUMMARY_KEYS)
            lines.append(f"{res.get('label') or Path(res['source']).name} | {tag} | {vals}")
        return "\n".join(lines)

    for res in results:
        name = res.get("label") or res.get("source", "frame")
        lines.append(f"=== {name} (profile={res['profile']}, ok={res['ok']}) ===")
        for chk in res["checks"]:
            rng = f"[{chk['min'] if chk['min'] is not None else '-'}, {chk['max'] if chk['max'] is not None else '-'}]"
            tgt = f" tgt={chk['target']}" if chk["target"] is not None else ""
            hint = f" -> {chk['hint']}" if chk["hint"] else ""
            lines.append(f"  {chk['status']:4s}  {chk['metric']:16s} = {chk['value']:<8} {rng}{tgt}{hint}")
    return "\n".join(lines)


def evaluate_frames_stability(
    frames_rgb_u8: list[np.ndarray],
    *,
    sample_fps: float = 6.0,
    max_step_delta: float = 0.045,
    max_flicker_ratio: float = 3.5,
    flicker_delta_floor: float = 0.028,
    min_motion_delta: float = 0.0012,
    max_black_crush_pct: float = 20.0,
    max_clip_pct: float = 2.5,
    max_sky_luma_p90: float = 0.45,
    world_timeline: list[dict[str, Any]] | None = None,
    min_act_color_delta: float = 0.008,
) -> dict[str, Any]:
    """Check temporal visual stability across sampled RGB frames.

    Detects:
      - ``adjacent_jump``: sudden cut/zoom jump between adjacent sampled frames
      - ``flicker_spike``: transient spike above steady motion floor (``flicker_delta_floor=0.028``)
      - ``static_dead_screen``: frozen/unanimated background across >=4 sampled frames
      - ``lighting_state_noop``: distinct ``lighting_state`` segments in ``world_timeline`` with near-zero RGB shift
      - ``black_crush`` / ``overexposure`` / ``sky_overbright``: tonal & foreground-legibility guardrails
    """
    if not frames_rgb_u8:
        raise ValueError("No frames supplied to evaluate_frames_stability")

    step_deltas: list[float] = []
    luma_jumps: list[float] = []
    black_crushes: list[float] = []
    clip_pcts: list[float] = []
    sky_p90s: list[float] = []
    frame_rgb_means: list[np.ndarray] = []
    prev_f: np.ndarray | None = None
    prev_luma_mean: float | None = None

    for fr in frames_rgb_u8:
        arr = np.asarray(fr, dtype=np.float32) / 255.0
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
        h, w = luma.shape
        frame_rgb_means.append(arr.mean(axis=(0, 1)))
        black_crushes.append(float(np.mean(luma < 0.012) * 100.0))
        clip_pcts.append(float(np.mean((r >= 250.0 / 255.0) & (g >= 250.0 / 255.0) & (b >= 250.0 / 255.0)) * 100.0))
        if h > w:
            sx0, sx1 = int(round(40 / 1080 * w)), int(round(1040 / 1080 * w))
            sy0, sy1 = int(round(385 / 1920 * h)), int(round(985 / 1920 * h))
            sky_p90s.append(float(np.percentile(luma[sy0:sy1, sx0:sx1], 90)))
        else:
            sky_p90s.append(float(np.percentile(luma, 90)))
        lm = float(np.mean(luma))
        if prev_f is not None:
            step_deltas.append(float(np.mean(np.abs(arr - prev_f))))
            luma_jumps.append(abs(lm - float(prev_luma_mean or 0.0)))
        prev_f = arr
        prev_luma_mean = lm

    max_delta = max(step_deltas) if step_deltas else 0.0
    max_delta_idx = int(np.argmax(step_deltas)) + 1 if step_deltas else 0
    median_delta = float(np.median(step_deltas)) if step_deltas else 0.0
    max_luma_jump = max(luma_jumps) if luma_jumps else 0.0
    flicker_ratio = float(max_delta / max(0.004, median_delta)) if step_deltas else 1.0

    max_black = max(black_crushes)
    max_black_idx = int(np.argmax(black_crushes))
    mean_black = float(np.mean(black_crushes))
    max_clip = max(clip_pcts)
    max_clip_idx = int(np.argmax(clip_pcts))
    max_sky = max(sky_p90s)
    max_sky_idx = int(np.argmax(sky_p90s))

    issues: list[dict[str, Any]] = []
    if len(frames_rgb_u8) >= 4 and max_delta < min_motion_delta:
        issues.append({
            "code": "static_dead_screen",
            "at_sec": 0.0,
            "value": round(max_delta, 5),
            "limit": float(min_motion_delta),
            "message": f"背景疑似静帧死屏（全程最大帧差 {max_delta:.5f} < {min_motion_delta:.4f}）",
        })
    if max_delta > max_step_delta:
        issues.append({
            "code": "adjacent_jump",
            "at_sec": round(max_delta_idx / max(0.1, sample_fps), 3),
            "value": round(max_delta, 4),
            "limit": float(max_step_delta),
            "message": f"检测到相邻采样帧突变 (delta={max_delta:.4f} > {max_step_delta:.4f})",
        })
    if max_delta >= flicker_delta_floor and flicker_ratio > max_flicker_ratio:
        issues.append({
            "code": "flicker_spike",
            "at_sec": round(max_delta_idx / max(0.1, sample_fps), 3),
            "value": round(flicker_ratio, 2),
            "limit": float(max_flicker_ratio),
            "message": f"检测到瞬时闪烁/跳变尖峰 (peak/median={flicker_ratio:.2f}x > {max_flicker_ratio:.2f}x)",
        })
    if max_black > max_black_crush_pct:
        issues.append({
            "code": "black_crush",
            "at_sec": round(max_black_idx / max(0.1, sample_fps), 3),
            "value": round(max_black, 2),
            "limit": float(max_black_crush_pct),
            "message": f"极端死黑像素占比过高 ({max_black:.2f}% > {max_black_crush_pct:.1f}%)",
        })
    if max_clip > max_clip_pct:
        issues.append({
            "code": "overexposure",
            "at_sec": round(max_clip_idx / max(0.1, sample_fps), 3),
            "value": round(max_clip, 2),
            "limit": float(max_clip_pct),
            "message": f"高光过曝占比过高 ({max_clip:.2f}% > {max_clip_pct:.1f}%)",
        })
    if max_sky > max_sky_luma_p90:
        issues.append({
            "code": "sky_overbright",
            "at_sec": round(max_sky_idx / max(0.1, sample_fps), 3),
            "value": round(max_sky, 4),
            "limit": float(max_sky_luma_p90),
            "message": f"天空合成区偏亮 (skyZoneLumaP90={max_sky:.3f} > {max_sky_luma_p90:.3f})",
        })

    # Cross-act lighting evolution check when world_timeline declares >=2 distinct lighting states
    distinct_lights: list[str] = []
    max_act_color_delta: float | None = None
    if world_timeline and len(frames_rgb_u8) >= 2:
        act_samples: list[tuple[str, np.ndarray, float]] = []
        n_fr = len(frames_rgb_u8)
        for seg in world_timeline:
            ls = str(seg.get("lighting_state") or "").strip()
            if not ls:
                continue
            st = float(seg.get("start", 0.0))
            en = float(seg.get("end", st))
            tr = float(seg.get("transition_s", 0.0))
            # Sample past transition tail near segment's settled plateau
            t_settle = min(en - 0.05, max(st + min(tr, (en - st) * 0.6), (st + en) * 0.65))
            idx_fr = max(0, min(n_fr - 1, int(round(max(0.0, t_settle) * sample_fps))))
            act_samples.append((ls, frame_rgb_means[idx_fr], t_settle))
            if ls not in distinct_lights:
                distinct_lights.append(ls)
        if len(distinct_lights) >= 2:
            best_diff = 0.0
            for i in range(len(act_samples)):
                for j in range(i + 1, len(act_samples)):
                    if act_samples[i][0] == act_samples[j][0]:
                        continue
                    diff = float(np.linalg.norm(act_samples[i][1] - act_samples[j][1]))
                    if diff > best_diff:
                        best_diff = diff
            max_act_color_delta = round(best_diff, 4)
            if best_diff < min_act_color_delta:
                issues.append({
                    "code": "lighting_state_noop",
                    "at_sec": round(act_samples[-1][2], 3),
                    "value": max_act_color_delta,
                    "limit": float(min_act_color_delta),
                    "message": (
                        f"配置了 {len(distinct_lights)} 种 lighting_state 但跨幕色温/亮度变化极微 "
                        f"(delta={max_act_color_delta:.4f} < {min_act_color_delta:.4f})，疑似未响应世界状态参数"
                    ),
                })

    codes = {i["code"] for i in issues}
    adjustments: dict[str, Any] = {}
    if "adjacent_jump" in codes or "flicker_spike" in codes:
        adjustments["camera_lock_framing"] = True
        adjustments["camera_motion_scale_mult"] = 0.68
        adjustments["transition_s_mult"] = 1.45
    if "black_crush" in codes:
        adjustments["shadow_lift_delta"] = 0.06
        adjustments["floor_reflection_mult"] = 1.25
    if "overexposure" in codes or "sky_overbright" in codes:
        adjustments["sky_safe_dim_delta"] = 0.14
        adjustments["rim_highlight_mult"] = 0.78

    metrics_out: dict[str, Any] = {
        "frames_checked": len(frames_rgb_u8),
        "sample_fps": float(sample_fps),
        "max_step_delta": round(max_delta, 4),
        "median_step_delta": round(median_delta, 4),
        "max_luma_jump": round(max_luma_jump, 4),
        "flicker_ratio": round(flicker_ratio, 2),
        "max_jump_at_sec": round(max_delta_idx / max(0.1, sample_fps), 3),
        "max_black_crush_pct": round(max_black, 2),
        "mean_black_crush_pct": round(mean_black, 2),
        "max_clip_pct": round(max_clip, 2),
        "max_sky_luma_p90": round(max_sky, 4),
    }
    if distinct_lights:
        metrics_out["distinct_lighting_states"] = len(distinct_lights)
    if max_act_color_delta is not None:
        metrics_out["max_act_color_delta"] = max_act_color_delta

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "metrics": metrics_out,
        "recommended_adjustments": adjustments,
    }


def evaluate_video_stability(
    video_path: Path,
    *,
    sample_fps: float = 6.0,
    scale_w: int = 270,
    max_step_delta: float = 0.045,
    max_flicker_ratio: float = 3.5,
    flicker_delta_floor: float = 0.028,
    min_motion_delta: float = 0.0012,
    max_black_crush_pct: float = 20.0,
    max_clip_pct: float = 2.5,
    max_sky_luma_p90: float = 0.45,
    world_timeline: list[dict[str, Any]] | None = None,
    min_act_color_delta: float = 0.008,
) -> dict[str, Any]:
    """Fast single-pass FFmpeg temporal stability QA for rendered 3D background MP4 clips."""
    exe = shutil.which("ffmpeg")
    probe = shutil.which("ffprobe")
    if not exe or not probe:
        raise RuntimeError("ffmpeg and ffprobe are required for evaluate_video_stability")
    video_path = Path(video_path)
    p = subprocess.run(
        [
            probe, "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    w0, h0 = [int(x) for x in p.stdout.strip().splitlines()[0].split("x")]
    out_w = max(64, int(scale_w) & ~1)
    out_h = max(64, int(round(h0 * (out_w / max(1, w0)))) & ~1)

    cmd = [
        exe, "-v", "error", "-i", str(video_path),
        "-vf", f"fps={float(sample_fps):.3f},scale={out_w}:{out_h}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"ffmpeg stability sampling failed: {proc.stderr.decode(errors='ignore')[:240]}")
    frame_bytes = out_w * out_h * 3
    n_frames = len(proc.stdout) // frame_bytes
    if n_frames <= 0:
        raise RuntimeError(f"No frames decoded from {video_path}")
    raw = np.frombuffer(proc.stdout[: n_frames * frame_bytes], dtype=np.uint8).reshape((n_frames, out_h, out_w, 3))
    report = evaluate_frames_stability(
        [raw[i] for i in range(n_frames)],
        sample_fps=sample_fps,
        max_step_delta=max_step_delta,
        max_flicker_ratio=max_flicker_ratio,
        flicker_delta_floor=flicker_delta_floor,
        min_motion_delta=min_motion_delta,
        max_black_crush_pct=max_black_crush_pct,
        max_clip_pct=max_clip_pct,
        max_sky_luma_p90=max_sky_luma_p90,
        world_timeline=world_timeline,
        min_act_color_delta=min_act_color_delta,
    )
    report["source"] = str(video_path)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Measure Vagent visual look metrics on images or MP4 frames.")
    ap.add_argument("inputs", nargs="+", help="PNG/JPG image(s) or MP4 video(s)")
    ap.add_argument("--profile", choices=sorted(PROFILES), default="robot_night")
    ap.add_argument("--target", type=Path, help="optional reference image for delta comparison")
    ap.add_argument("--at", default="", help="comma-separated timestamps in seconds when measuring MP4 inputs")
    ap.add_argument("--stability", action="store_true", help="run temporal anti-jump/flicker/black-crush stability check on MP4 inputs")
    ap.add_argument("--plan", type=Path, default=None, help="optional speech_plan.json / *.plan.json for cross-act lighting_state evolution checks")
    ap.add_argument("--sample-fps", type=float, default=6.0, help="sampling rate for --stability mode")
    ap.add_argument("--compact", action="store_true", help="one summary row per frame")
    ap.add_argument("--json", dest="as_json", action="store_true", help="emit JSON to stdout")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any gate warns")
    args = ap.parse_args(argv)

    if args.stability:
        wt_cli = None
        if args.plan and args.plan.is_file():
            wt_cli = json.loads(args.plan.read_text(encoding="utf-8")).get("world_timeline")
        stab_reports = []
        for raw in args.inputs:
            vp = Path(raw)
            wt_use = wt_cli
            if wt_use is None:
                auto_plan = vp.with_suffix(".plan.json")
                if auto_plan.is_file():
                    try:
                        wt_use = json.loads(auto_plan.read_text(encoding="utf-8")).get("world_timeline")
                    except (OSError, json.JSONDecodeError):
                        wt_use = None
            stab_reports.append(evaluate_video_stability(vp, sample_fps=args.sample_fps, world_timeline=wt_use))
        if args.as_json:
            print(json.dumps(stab_reports, ensure_ascii=False, indent=2))
        else:
            for rep in stab_reports:
                m = rep["metrics"]
                tag = "PASS" if rep["ok"] else f"FAIL({len(rep['issues'])})"
                act_str = (
                    f" | act_delta={m['max_act_color_delta']} ({m['distinct_lighting_states']} states)"
                    if "max_act_color_delta" in m
                    else ""
                )
                print(
                    f"=== {Path(rep['source']).name} [stability={tag}] ===\n"
                    f"  frames={m['frames_checked']}@{m['sample_fps']}fps | "
                    f"max_step_delta={m['max_step_delta']} (at {m['max_jump_at_sec']}s) | "
                    f"flicker_ratio={m['flicker_ratio']}x | "
                    f"max_black_crush={m['max_black_crush_pct']}% | "
                    f"max_clip={m['max_clip_pct']}% | skyP90={m['max_sky_luma_p90']}{act_str}"
                )
                for iss in rep["issues"]:
                    print(f"  WARN [{iss['code']}] @{iss['at_sec']}s: {iss['message']}")
        if args.strict and any(not r["ok"] for r in stab_reports):
            return 1
        return 0

    target_metrics = None
    if args.target:
        target_metrics = measure_rgb(_prepare_rgb(Image.open(args.target)))

    times = [float(x.strip()) for x in args.at.split(",") if x.strip()]
    results: list[dict[str, Any]] = []
    for raw in args.inputs:
        p = Path(raw)
        if p.suffix.lower() in VIDEO_EXT:
            sample_ts = times or [5.0]
            for ts in sample_ts:
                im = extract_video_frame(p, ts)
                m = measure_rgb(_prepare_rgb(im))
                r = evaluate_gates(m, profile=args.profile, target_metrics=target_metrics)
                r["source"] = str(p)
                r["label"] = f"{p.name}@{ts:g}s"
                results.append(r)
        else:
            r = evaluate_gates(
                measure_rgb(_prepare_rgb(Image.open(p))),
                profile=args.profile,
                target_metrics=target_metrics,
            )
            r["source"] = str(p)
            r["label"] = p.name
            results.append(r)

    if args.as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(format_report_text(results, compact=args.compact))

    if args.strict and any(not r["ok"] for r in results):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
