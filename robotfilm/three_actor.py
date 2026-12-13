"""Three.js 3D talking robot foreground actor integration for Vagent's robot_story pipeline.

Renders alpha-transparent 3D robot PNG frames once via a single persistent Headless Chrome CDP
session (``three_robot/engine/render_actor.mjs``), caches them cleanly under
``<episode>/robot2/three3d_cache_<lang>/``, and composites them seamlessly onto Cairo inside
``Film.draw()`` while keeping Manim sky stages, subtitles, Micro-SFX, and all 6 QA gates intact.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
from collections import OrderedDict
from pathlib import Path
from typing import Any

import cairo

from .speech_driver import build_speech_plan, write_speech_plan

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = REPO_ROOT / "three_robot" / "engine"
RENDER_SCRIPT = ENGINE_DIR / "render_actor.mjs"


def _node_is_healthy(node_bin: str) -> bool:
    """Return True if *node_bin* executes cleanly (guards against broken Homebrew dylib symlinks)."""
    try:
        res = subprocess.run(
            [node_bin, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except OSError:
        return False


def resolve_node_bin() -> str:
    """Locate a working Node.js binary, automatically falling back if PATH's node is broken."""
    candidates: list[str] = []
    env_node = os.environ.get("VAGENT_NODE_BIN")
    if env_node:
        candidates.append(env_node)
    path_node = shutil.which("node")
    if path_node:
        candidates.append(path_node)
    candidates.extend([
        "/opt/homebrew/opt/node@22/bin/node",
        "/opt/homebrew/opt/node@20/bin/node",
        "/opt/homebrew/bin/node",
        "/usr/local/opt/node@22/bin/node",
        "/usr/local/bin/node",
    ])
    seen: set[str] = set()
    for cand in candidates:
        if not cand or cand in seen:
            continue
        seen.add(cand)
        if Path(cand).is_file() and _node_is_healthy(cand):
            return cand
    return path_node or "node"


def engine_fingerprint() -> str:
    """Hash Three.js engine source files so visual upgrades invalidate stale frame caches."""
    h = hashlib.sha256()
    for name in (
        "vagent_robot_v2.js",
        "glb_loader.js",
        "choreographer.js",
        "stage_world.js",
        "world_themes.js",
        "cinema.js",
        "observatory.js",
        "performance.js",
        "set_dressing.js",
        "holo_panel.js",
        "index.html",
        "render_actor.mjs",
    ):
        p = ENGINE_DIR / name
        if p.is_file():
            h.update(name.encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def compute_stage_roi(plan: dict[str, Any], width: int, height: int) -> dict[str, int] | None:
    """Compute a tight vertical ROI band for portrait stage/medium renders so Chrome skips empty sky pixels."""
    if os.environ.get("VAGENT_THREE3D_ROI", "1").lower() in {"0", "false", "no"}:
        return None
    if height <= width:
        return None
    default_framing = str(plan.get("default_framing") or "stage").lower()
    shots = plan.get("shots") or []
    framings = {str(s.get("framing") or default_framing).lower() for s in shots} or {default_framing}
    if "closeup" in framings:
        return None
    # Mode A (`editorial`) draws a full-screen 1080x1920 editorial canvas whose kicker & giant
    # headline sit in the top 32% (y=340..620), so ROI cropping would slice the headline off!
    if any(str(s.get("layout_mode") or "").lower() == "editorial" for s in shots):
        return None
    g_ratio = float(plan.get("ground_y_ratio", 0.70)) + 0.025
    h_frac = 0.198
    if "medium" in framings:
        # Waist-up medium push-in stays strictly in the lower ~68% of the portrait canvas (below sky/moon header)
        y0 = max(0, int(math.floor(0.32 * height)) & ~1)
        y1 = int(height)
    else:
        # Pure stage mode: generous 1.65x robot height above ground + 0.095*H below feet
        y0 = max(0, int(math.floor((g_ratio - h_frac * 1.65) * height)) & ~1)
        y1 = min(height, (int(math.ceil((g_ratio + 0.095) * height)) + 1) & ~1)
    roi_h = y1 - y0
    if roi_h <= 0 or roi_h >= int(height * 0.78):
        return None
    return {"x": 0, "y": y0, "w": int(width), "h": int(roi_h), "full_w": int(width), "full_h": int(height)}


def compute_cache_key(
    plan: dict[str, Any],
    width: int,
    height: int,
    fps: int,
    *,
    roi: dict[str, int] | None = None,
) -> str:
    h = hashlib.sha256()
    h.update(engine_fingerprint().encode("utf-8"))
    h.update(f"{width}x{height}@{fps}".encode("utf-8"))
    if roi:
        h.update(f"roi:{roi['x']},{roi['y']},{roi['w']},{roi['h']}".encode("utf-8"))
    glb = plan.get("glb_model")
    if glb:
        gp = Path(str(glb))
        if gp.is_file():
            st = gp.stat()
            h.update(f"glb:{gp.resolve()}:{st.st_mtime_ns}:{st.st_size}".encode("utf-8"))
    h.update(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()[:16]


class Three3DActor:
    """Transparent RGBA 3D robot layer reader with lightweight LRU surface cache."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        fps: int = 30,
        width: int = 1080,
        height: int = 1920,
        qa_time_map: dict[int, Path] | None = None,
        plan_path: Path | None = None,
        roi: dict[str, int] | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.fps = int(fps)
        self.width = int(width)
        self.height = int(height)
        self.qa_time_map = dict(qa_time_map) if qa_time_map else {}
        self.plan_path = Path(plan_path) if plan_path else (self.cache_dir.parent / "speech_plan.json")
        self.roi: dict[str, int] | None = dict(roi) if roi else None
        if self.roi is None:
            meta_path = self.cache_dir.parent / "render_meta.json"
            if meta_path.is_file():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    if isinstance(meta.get("roi"), dict):
                        self.roi = meta["roi"]
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    self.roi = None
        self._lru: OrderedDict[Path, cairo.ImageSurface] = OrderedDict()
        self._max_lru = 6
        self._stage_track: list[dict[str, Any]] = []
        self._px_per_meter: float = (float(height) * (0.198 if height > width else 0.34)) / 1.72
        if self.plan_path.is_file():
            try:
                plan_data = json.loads(self.plan_path.read_text(encoding="utf-8"))
                self._stage_track = list(plan_data.get("stage_track") or [])
                if plan_data.get("px_per_meter"):
                    self._px_per_meter = float(plan_data["px_per_meter"])
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                self._stage_track = []

    def world_travel_at(self, t: float) -> float:
        """Return world.py camera travel in pixels locked 1:1 to the 3D Steadicam ``cam_world_x``."""
        if not self._stage_track:
            return 0.0
        f = max(0.0, min(len(self._stage_track) - 1, float(t) * self.fps))
        i0 = int(f)
        i1 = min(len(self._stage_track) - 1, i0 + 1)
        k = f - i0
        cx0 = float(self._stage_track[i0].get("cx", 0.0))
        cx1 = float(self._stage_track[i1].get("cx", 0.0))
        cam_m = cx0 + (cx1 - cx0) * k
        return cam_m * self._px_per_meter

    def _load_surface(self, path: Path) -> cairo.ImageSurface | None:
        if path in self._lru:
            self._lru.move_to_end(path)
            return self._lru[path]
        if not path.is_file():
            return None
        try:
            surf = cairo.ImageSurface.create_from_png(str(path))
        except (OSError, cairo.Error):
            return None
        self._lru[path] = surf
        while len(self._lru) > self._max_lru:
            self._lru.popitem(last=False)
        return surf

    def frame_path_at(self, t: float) -> Path | None:
        t_clamped = max(0.0, float(t))
        if self.qa_time_map:
            key = int(round(t_clamped * 1000))
            if key in self.qa_time_map:
                return self.qa_time_map[key]
            # Nearest QA frame within 150ms
            best_k = min(self.qa_time_map.keys(), key=lambda k: abs(k - key))
            if abs(best_k - key) <= 150:
                return self.qa_time_map[best_k]

        idx = int(round(t_clamped * self.fps))
        p = self.cache_dir / f"frame_{idx:05d}.png"
        if p.is_file():
            return p
        # Clamp to last rendered frame if t slightly exceeds duration
        if idx > 0:
            for back in (idx - 1, idx - 2):
                if back >= 0:
                    cand = self.cache_dir / f"frame_{back:05d}.png"
                    if cand.is_file():
                        return cand
        return None

    def draw(self, cr: cairo.Context, t: float, *, alpha: float = 1.0, W: int | None = None, H: int | None = None) -> bool:
        path = self.frame_path_at(t)
        if path is None or alpha <= 0.005:
            return False
        surf = self._load_surface(path)
        if surf is None:
            return False
        tw = W or self.width
        th = H or self.height
        sw, sh = surf.get_width(), surf.get_height()
        cr.save()
        if self.roi and sw == int(self.roi.get("w", -1)) and sh == int(self.roi.get("h", -1)):
            full_w = max(1, int(self.roi.get("full_w", self.width)))
            full_h = max(1, int(self.roi.get("full_h", self.height)))
            if full_w != tw or full_h != th:
                cr.scale(tw / full_w, th / full_h)
            cr.set_source_surface(surf, float(self.roi.get("x", 0)), float(self.roi.get("y", 0)))
        else:
            if sw != tw or sh != th:
                cr.scale(tw / max(1, sw), th / max(1, sh))
            cr.set_source_surface(surf, 0, 0)
        cr.paint_with_alpha(float(alpha))
        cr.restore()
        return True


def prepare_three3d_actor(
    folder: Path,
    timeline: dict[str, Any],
    beats_mod: Any,
    lang: str,
    width: int,
    height: int,
    voice_wav: Path | None,
    *,
    fps: int = 30,
    ground_y_ratio: float = 0.71,
    has_sky_overlay: bool = True,
    cover_end: float = 1.55,
    clip_start: float = 0.0,
    qa_times: list[float] | None = None,
    qa_full_stage: bool = False,
    fast_hook: bool = False,
) -> Three3DActor:
    """Build speech_plan.json and render transparent 3D robot PNGs via Three.js + Chrome CDP."""
    if not RENDER_SCRIPT.is_file():
        raise FileNotFoundError(f"Missing Three.js actor renderer: {RENDER_SCRIPT}")

    plan = build_speech_plan(
        voice_wav,
        timeline,
        beats_mod,
        fps=fps,
        width=width,
        height=height,
        ground_y_ratio=ground_y_ratio,
        has_sky_overlay=has_sky_overlay,
        cover_end=cover_end,
        clip_start=clip_start,
        episode_folder=Path(folder),
        fast_hook=fast_hook,
    )
    full_stage = bool(qa_times and qa_full_stage)
    roi = None if full_stage else compute_stage_roi(plan, width, height)
    key = compute_cache_key(plan, width, height, fps, roi=roi)
    cache_root = Path(folder) / "robot2" / f"three3d_cache_{lang}" / key
    if qa_times:
        out_dir = cache_root / ("qa_stage" if full_stage else "qa")
    else:
        out_dir = cache_root / "frames"
    out_dir.mkdir(parents=True, exist_ok=True)

    plan_path = cache_root / "speech_plan.json"
    write_speech_plan(plan, plan_path)
    meta_path = cache_root / "render_meta.json"
    meta_path.write_text(
        json.dumps({"width": width, "height": height, "fps": fps, "roi": roi}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    cmd = [
        resolve_node_bin(),
        str(RENDER_SCRIPT),
        "--plan", str(plan_path),
        "--out-dir", str(out_dir),
        "--width", str(width),
        "--height", str(height),
        "--fps", str(fps),
    ]
    if roi:
        cmd.extend(["--clip", f"{roi['x']},{roi['y']},{roi['w']},{roi['h']}"])
    qa_map: dict[int, Path] = {}
    if qa_times:
        if full_stage:
            cmd.append("--stage-world")
        norm_times = [round(max(0.0, float(ts)), 4) for ts in qa_times]
        cmd.extend(["--times", ",".join(f"{ts:.4f}" for ts in norm_times)])
        for idx, ts in enumerate(norm_times):
            qa_map[int(round(ts * 1000))] = out_dir / f"qa_{idx:03d}.png"
        subprocess.run(cmd, check=True)
    else:
        n_frames = int(plan["n_frames"])
        # Skip spawning Chrome if every frame is already cached!
        missing = [i for i in range(n_frames) if not (out_dir / f"frame_{i:05d}.png").is_file()]
        if missing:
            cmd.extend(["--start-frame", "0", "--end-frame", str(n_frames)])
            subprocess.run(cmd, check=True)

    return Three3DActor(
        out_dir,
        fps=fps,
        width=width,
        height=height,
        qa_time_map=qa_map if qa_times else None,
        plan_path=plan_path,
        roi=roi,
    )


def prepare_three3d_stage_mp4(
    folder: Path,
    timeline: dict[str, Any],
    beats_mod: Any,
    lang: str,
    width: int,
    height: int,
    voice_wav: Path | None,
    *,
    fps: int = 30,
    ground_y_ratio: float = 0.71,
    has_sky_overlay: bool = True,
    cover_end: float = 1.55,
    clip_start: float = 0.0,
    jpeg_quality: int = 92,
    fast_hook: bool = False,
) -> Path:
    """Render the full unified Three.js 3D Midnight Stage + 3D robot directly into an H.264 MP4."""
    if not RENDER_SCRIPT.is_file():
        raise FileNotFoundError(f"Missing Three.js actor renderer: {RENDER_SCRIPT}")

    plan = build_speech_plan(
        voice_wav,
        timeline,
        beats_mod,
        fps=fps,
        width=width,
        height=height,
        ground_y_ratio=ground_y_ratio,
        has_sky_overlay=has_sky_overlay,
        cover_end=cover_end,
        clip_start=clip_start,
        episode_folder=Path(folder),
        fast_hook=fast_hook,
    )
    key = compute_cache_key(
        plan,
        width,
        height,
        fps,
        roi={"x": 0, "y": 0, "w": int(width), "h": int(height)},
    )
    cache_root = Path(folder) / "robot2" / f"three3d_stage_cache_{lang}" / f"{key}_q{int(jpeg_quality)}"
    cache_root.mkdir(parents=True, exist_ok=True)
    plan_path = cache_root / "speech_plan.json"
    write_speech_plan(plan, plan_path)

    stage_mp4 = cache_root / "stage_3d.mp4"
    if stage_mp4.is_file() and stage_mp4.stat().st_size > 10_000:
        print(f"Three3D stage3d cache hit: {stage_mp4}", flush=True)
        return stage_mp4

    n_frames = int(plan["n_frames"])
    cmd = [
        resolve_node_bin(),
        str(RENDER_SCRIPT),
        "--plan", str(plan_path),
        "--stage-mp4", str(stage_mp4),
        "--width", str(width),
        "--height", str(height),
        "--fps", str(fps),
        "--jpeg-quality", str(int(jpeg_quality)),
        "--start-frame", "0",
        "--end-frame", str(n_frames),
    ]
    subprocess.run(cmd, check=True)
    if not stage_mp4.is_file() or stage_mp4.stat().st_size < 10_000:
        raise RuntimeError(f"Three3D stage MP4 was not created: {stage_mp4}")
    return stage_mp4


def adjust_world_spec_for_stability(
    plan: dict[str, Any],
    stability_report: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Return a deep-copied plan with bounded World Spec adjustments addressing stability QA issues."""
    updated = json.loads(json.dumps(plan))
    ws = updated.setdefault("world_spec", {})
    depth = ws.setdefault("depth", {})
    camera = ws.setdefault("camera", {})
    lighting = ws.setdefault("lighting", {})
    adj = dict(stability_report.get("recommended_adjustments") or {})
    notes: list[str] = []

    if adj.get("camera_lock_framing"):
        camera["lock_framing"] = True
        camera["curve"] = "ease_in_out"
        notes.append("camera.lock_framing=True, curve=ease_in_out")
    if adj.get("camera_motion_scale_mult"):
        cur = float(camera.get("motion_scale", 1.0))
        nxt = round(max(0.35, min(1.8, cur * float(adj["camera_motion_scale_mult"]))), 3)
        camera["motion_scale"] = nxt
        notes.append(f"camera.motion_scale {cur:.2f}->{nxt:.2f}")
    if adj.get("transition_s_mult"):
        mult = float(adj["transition_s_mult"])
        cur_ct = float(camera.get("transition_s", 1.35))
        cur_lt = float(lighting.get("transition_s", 1.35))
        cur_pt = float(lighting.get("pillar_smooth_s", 1.2))
        camera["transition_s"] = round(min(2.6, max(0.4, cur_ct * mult)), 3)
        lighting["transition_s"] = round(min(2.6, max(0.4, cur_lt * mult)), 3)
        lighting["pillar_smooth_s"] = round(min(2.6, max(0.4, cur_pt * mult)), 3)
        for seg in updated.get("world_timeline") or []:
            if float(seg.get("start", 0.0)) > 0.0:
                seg_dur = max(0.2, float(seg.get("end", 1.0)) - float(seg.get("start", 0.0)))
                seg_tr = float(seg.get("transition_s", cur_lt))
                seg["transition_s"] = round(min(2.6, seg_dur * 0.75, max(0.4, seg_tr * mult)), 3)
        notes.append(f"transition_s {cur_lt:.2f}->{lighting['transition_s']:.2f}")
    if adj.get("shadow_lift_delta"):
        cur = float(depth.get("shadow_lift", 0.08))
        nxt = round(min(0.26, cur + float(adj["shadow_lift_delta"])), 3)
        depth["shadow_lift"] = nxt
        notes.append(f"depth.shadow_lift {cur:.3f}->{nxt:.3f}")
    if adj.get("floor_reflection_mult"):
        cur = float(depth.get("floor_reflection", 1.0))
        nxt = round(min(1.8, cur * float(adj["floor_reflection_mult"])), 3)
        depth["floor_reflection"] = nxt
        notes.append(f"depth.floor_reflection {cur:.2f}->{nxt:.2f}")
    if adj.get("sky_safe_dim_delta"):
        delta = float(adj["sky_safe_dim_delta"])
        for seg in updated.get("world_timeline") or []:
            cur_d = float(seg.get("sky_safe_dim", 0.72))
            seg["sky_safe_dim"] = round(min(0.96, cur_d + delta), 3)
        notes.append(f"sky_safe_dim +{delta:.2f}")
    if adj.get("rim_highlight_mult"):
        cur = float(depth.get("rim_highlight", 1.0))
        nxt = round(max(0.45, cur * float(adj["rim_highlight_mult"])), 3)
        depth["rim_highlight"] = nxt
        notes.append(f"depth.rim_highlight {cur:.2f}->{nxt:.2f}")

    return updated, notes


def render_world_background_mp4(
    plan: dict[str, Any],
    out_mp4: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    jpeg_quality: int = 92,
    show_actor: bool = False,
    max_stability_retries: int = 1,
    stability_thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a decoupled 3D background MP4 (actor hidden by default) with temporal stability QA & bounded auto-retry."""
    from vagent.qa.look_metrics import evaluate_video_stability

    if not RENDER_SCRIPT.is_file():
        raise FileNotFoundError(f"Missing Three.js renderer: {RENDER_SCRIPT}")

    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cur_plan = json.loads(json.dumps(plan))
    ws = cur_plan.setdefault("world_spec", {})
    ws["show_actor"] = bool(show_actor)
    ws["background_only"] = not bool(show_actor)
    if not show_actor:
        ws.setdefault("camera", {})["lock_framing"] = True

    thresholds = dict(stability_thresholds or {})
    attempts: list[dict[str, Any]] = []
    repaired = False
    plan_path = out_mp4.with_suffix(".plan.json")

    for attempt_idx in range(max(0, int(max_stability_retries)) + 1):
        write_speech_plan(cur_plan, plan_path)
        n_frames = int(cur_plan["n_frames"])
        cmd = [
            resolve_node_bin(),
            str(RENDER_SCRIPT),
            "--plan", str(plan_path),
            "--stage-mp4", str(out_mp4),
            "--background-only" if not show_actor else "--show-actor",
            "--width", str(int(width)),
            "--height", str(int(height)),
            "--fps", str(int(fps)),
            "--jpeg-quality", str(int(jpeg_quality)),
            "--start-frame", "0",
            "--end-frame", str(n_frames),
        ]
        subprocess.run(cmd, check=True)
        if not out_mp4.is_file() or out_mp4.stat().st_size < 10_000:
            raise RuntimeError(f"Three3D world background MP4 was not created: {out_mp4}")

        stability = evaluate_video_stability(
            out_mp4,
            world_timeline=cur_plan.get("world_timeline"),
            **thresholds,
        )
        rec = {
            "attempt": attempt_idx + 1,
            "ok": bool(stability["ok"]),
            "metrics": stability["metrics"],
            "issues": stability["issues"],
            "adjustments": [],
        }
        attempts.append(rec)
        if stability["ok"] or attempt_idx >= int(max_stability_retries):
            return {
                "mp4": out_mp4,
                "plan_path": plan_path,
                "stability": stability,
                "attempts": attempts,
                "repaired": repaired,
                "world_spec": cur_plan.get("world_spec"),
            }
        # Save failed attempt snapshot for A/B inspection before retrying with adjusted parameters
        fail_copy = out_mp4.with_name(f"{out_mp4.stem}_attempt{attempt_idx + 1}_failed{out_mp4.suffix}")
        shutil.copy2(out_mp4, fail_copy)
        cur_plan, notes = adjust_world_spec_for_stability(cur_plan, stability)
        rec["adjustments"] = notes
        repaired = True

    raise RuntimeError("Unreachable retry loop termination")


def prepare_world_background_mp4(
    folder: Path,
    timeline: dict[str, Any],
    beats_mod: Any,
    lang: str,
    width: int,
    height: int,
    voice_wav: Path | None,
    *,
    fps: int = 30,
    ground_y_ratio: float = 0.71,
    has_sky_overlay: bool = True,
    cover_end: float = 1.55,
    clip_start: float = 0.0,
    jpeg_quality: int = 92,
    fast_hook: bool = False,
    world_spec: dict[str, Any] | None = None,
    max_stability_retries: int = 1,
) -> dict[str, Any]:
    """Cached episode-level pure 3D background renderer (actor hidden, stability QA + bounded auto-retry)."""
    plan = build_speech_plan(
        voice_wav,
        timeline,
        beats_mod,
        fps=fps,
        width=width,
        height=height,
        ground_y_ratio=ground_y_ratio,
        has_sky_overlay=has_sky_overlay,
        cover_end=cover_end,
        clip_start=clip_start,
        episode_folder=Path(folder),
        fast_hook=fast_hook,
        background_only=True,
        world_spec=world_spec,
    )
    key = compute_cache_key(
        plan,
        width,
        height,
        fps,
        roi={"x": 0, "y": 0, "w": int(width), "h": int(height)},
    )
    cache_root = Path(folder) / "robot2" / f"three3d_bg_cache_{lang}" / f"{key}_q{int(jpeg_quality)}"
    cache_root.mkdir(parents=True, exist_ok=True)
    bg_mp4 = cache_root / "world_bg_3d.mp4"
    plan_path = bg_mp4.with_suffix(".plan.json")
    report_path = cache_root / "stability_report.json"

    if bg_mp4.is_file() and bg_mp4.stat().st_size > 10_000 and plan_path.is_file():
        print(f"Three3D world_bg cache hit: {bg_mp4}", flush=True)
        stability = None
        if report_path.is_file():
            try:
                stability = json.loads(report_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                stability = None
        return {
            "mp4": bg_mp4,
            "plan_path": plan_path,
            "stability": stability,
            "attempts": [],
            "repaired": False,
            "cache_hit": True,
        }

    res = render_world_background_mp4(
        plan,
        bg_mp4,
        width=width,
        height=height,
        fps=fps,
        jpeg_quality=jpeg_quality,
        show_actor=False,
        max_stability_retries=max_stability_retries,
    )
    if res.get("stability") is not None:
        report_path.write_text(json.dumps(res["stability"], ensure_ascii=False, indent=2), encoding="utf-8")
    res["cache_hit"] = False
    return res
