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
    "generic": {
        "lumaP50": _gate(0.02, 0.96, 0.20, "画面疑似全黑", "画面疑似全白"),
        "clipPct": _gate(None, 25.0, None, "", "过曝像素过多"),
        "localContrast": _gate(0.010, None, None, "画面几乎无边缘细节（疑似黑屏或静止纯色）", ""),
    },
}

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
    else:
        stage_edge = local_contrast

    return {
        "lumaP5": round(float(p5), 4),
        "lumaP50": round(float(p50), 4),
        "lumaP95": round(float(p95), 4),
        "lumaMean": round(luma_mean, 4),
        "clipPct": round(clip_pct, 2),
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Measure Vagent visual look metrics on images or MP4 frames.")
    ap.add_argument("inputs", nargs="+", help="PNG/JPG image(s) or MP4 video(s)")
    ap.add_argument("--profile", choices=sorted(PROFILES), default="robot_night")
    ap.add_argument("--target", type=Path, help="optional reference image for delta comparison")
    ap.add_argument("--at", default="", help="comma-separated timestamps in seconds when measuring MP4 inputs")
    ap.add_argument("--compact", action="store_true", help="one summary row per frame")
    ap.add_argument("--json", dest="as_json", action="store_true", help="emit JSON to stdout")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any gate warns")
    args = ap.parse_args(argv)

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
