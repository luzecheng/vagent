"""Robot story film: the side-view robot (walker.py) walks one continuous road through the night world (world.py),
stops at props (Codex-drawn, cut out of a props sheet) and acts each shot out, with code-drawn coins, charts,
arrows and fog.  Voice, subtitles, quotes and the cover come from the episode's timeline (story.render --stills)
and are drawn like robotfilm/compose.py.

    .venv/bin/python -m robotfilm.robot_story <episode folder> [--lang zh|en|all] [--world robot|story] [--preview] [--sheet]

The episode folder holds robot2/beats.py: BEATS[shot id] = dict(walk=seconds of walking at the start of the
shot, pose=walker pose or callable(lt, dur) -> pose, stations=[(prop, screen x as a share of the width, height
px, ...)], fx=callable(film, cr, ctx) drawing the shot's own elements and optionally returning a dict with
"lift" (px the robot stands above the ground) and "items" (things it holds)).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import io
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path

import cairo
import numpy as np
from PIL import Image
from scipy import ndimage

from vagent import config as configmod
from vagent.episode.beats_ast import require_active_actor
from vagent.episode.scaffold import EPISODE_ACTORS, saved_actor
from story import narrate as narration
from story.render import FPS
from story.stage import GOLD, WHITE, ramp, text

from .compose import Film as WordsFilm, merged_timeline
from .front import Front
from .puppet import ICE, _surface
from .poses import resolve
from .series_assets import validate as validate_series_assets
from .walker import STAND, Walker, blend, blend_elastic, cutout, load_side_parts, walk_pose
from .three_actor import (
    Three3DActor,
    prepare_three3d_actor,
    prepare_three3d_stage_mp4,
    prepare_world_background_mp4,
)
from .fast_compose import compose_fast3d_mp4
from .derivatives import generate_episode_derivatives
from .world import HORIZON, WIDE, StoryWorld, World, layer_camera, soft_ellipse
from .broll import prepare as prepare_broll
from .manim_selector import extract_overlay_frame, prepare_sky_overlay, select_and_render
from vagent.visual.director import build_and_write

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).parent / "assets"      # the robot as Codex drew it (see tests/robot-figure, robot-puppet)
SIDE_PARTS = ASSETS / "side_parts.png"
FRONT = [ASSETS / "front_00_stand.png", ASSETS / "front_03_arm_shoulder.png", ASSETS / "front_01_hand_up.png"]
ANGLES = ASSETS / "angles"       # the robot from other camera angles (Codex; prompts in examples/角度图提示词, -i front_00)
ANGLE_SCALE = {"back": 1.0, "three_quarter": 1.0, "low": 1.35, "high": 0.8}   # x the robot's height
TILT = {"low": 0.10, "high": -0.10}   # camera tilt as a share of the frame height: up shows sky, down ground
ANGLE_FADE = 0.7                 # s: another angle dissolves in and out, never a hard cut (used once or twice a film)
PROPS = ["city", "terminal", "factory", "scale", "bench", "stairs", "book", "tablet", "bag"]
# The Robot series is portrait-first: every formal output is phone-native.
# Landscape is no longer a production format for this renderer.
FORMATS = {"zh": ("portrait", 1080, 1920), "en": ("portrait", 1080, 1920)}
BLEND = 0.3                      # walk <-> action pose blending
ROBOT_X = 0.38                   # the robot stands on the left-third line (props go toward the right one)
CAM_TALK = (1.05, 1.11)          # "full" shots push in a little, alternating shot by shot
CAM_SIZES = {"medium": (1.6, 1.35), "close": (2.2, 1.8)}  # zoom on the robot (portrait, landscape)
ORDER = ("full", "medium", "close")
CAM_RATE = 0.2                   # the zoom changes by at most ~22 % per second (log units): never dizzying
TURNS = ("medium", "full", "close")                        # talking shots take turns
OPENING_WALK = 3.0               # s: the opening shot walks the robot in unless the beat says still_open=True
FG_MIN_WALK = 0.2                # frame widths the camera must travel in one walk for grass to pass in front
LEAF_COLOURS = [(0.86, 0.52, 0.18), (0.93, 0.74, 0.25), (0.62, 0.72, 0.3), (0.8, 0.36, 0.2)]
SHADOW = (0.0, 0.0, 0.02)
SMOKE = (0.85, 0.86, 0.9)
WARM_LIGHT = (1.0, 0.72, 0.38)     # station glow=True: firelight / lamplight
RED = (1.0, 0.56, 0.30)
smooth = lambda k: k * k * (3 - 2 * k)

# Standardized HD BT.709 + TV-range color conversion & metadata tags for consistent
# playback across iOS, WeChat Channels, YouTube, X, and Chrome.
BT709_VF = (
    "scale=out_color_matrix=bt709:out_range=tv,"
    "format=yuv420p,"
    "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
)
BT709_FFMPEG_FLAGS = [
    "-color_primaries", "bt709",
    "-color_trc", "bt709",
    "-colorspace", "bt709",
    "-color_range", "tv",
]


def probe_media_duration(path: Path) -> float | None:
    """Return media duration in seconds via ffprobe, or None if unavailable."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not Path(path).is_file():
        return None
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        dur = json.loads(proc.stdout).get("format", {}).get("duration")
        return float(dur) if dur is not None else None
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def verify_mp4_output(
    path: Path,
    *,
    expected_frames: int | None = None,
    expected_size: tuple[int, int] | None = None,
    require_audio: bool = True,
    require_bt709: bool = True,
) -> dict:
    """Verify exported MP4 streams, resolution, color tags, and exact frame count via ffprobe."""
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        raise RuntimeError(f"MP4 export missing or empty: {p}")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe not found on PATH; cannot verify exported MP4")
    proc = subprocess.run(
        [
            ffprobe, "-v", "error", "-count_packets",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,pix_fmt,color_space,color_primaries,color_transfer,nb_read_packets,nb_frames,r_frame_rate:stream_disposition=attached_pic",
            "-show_entries", "format=duration",
            "-of", "json", str(p),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"ffprobe failed on {p}: {proc.stderr.strip()[:300]}")
    data = json.loads(proc.stdout)
    streams = data.get("streams") or []
    video_streams = [
        s for s in streams
        if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")
    ]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    if not video_streams:
        raise RuntimeError(f"MP4 has no primary video stream: {p}")
    if require_audio and not audio_streams:
        raise RuntimeError(f"MP4 has no audio stream: {p}")

    vs = video_streams[0]
    w, h = int(vs.get("width") or 0), int(vs.get("height") or 0)
    if expected_size is not None and (w, h) != tuple(expected_size):
        raise RuntimeError(f"MP4 resolution mismatch for {p}: got {w}x{h}, expected {expected_size[0]}x{expected_size[1]}")
    pix_fmt = str(vs.get("pix_fmt") or "")
    if pix_fmt and pix_fmt != "yuv420p":
        raise RuntimeError(f"MP4 pixel format must be yuv420p for {p}, got {pix_fmt!r}")

    raw_frames = vs.get("nb_read_packets") or vs.get("nb_frames")
    actual_frames = int(raw_frames) if raw_frames and str(raw_frames).isdigit() else 0
    if actual_frames <= 0:
        raise RuntimeError(f"MP4 has 0 readable video frames: {p}")
    if expected_frames is not None and expected_frames > 0:
        tol = max(3, int(round(expected_frames * 0.025)))
        if abs(actual_frames - expected_frames) > tol:
            raise RuntimeError(
                f"MP4 frame-count mismatch for {p}: got {actual_frames} frames, "
                f"expected {expected_frames} (±{tol})"
            )

    color_space = str(vs.get("color_space") or "")
    color_primaries = str(vs.get("color_primaries") or "")
    color_transfer = str(vs.get("color_transfer") or "")
    if require_bt709 and color_space != "bt709":
        raise RuntimeError(f"MP4 missing bt709 color_space tag for {p}: got {color_space!r}")

    dur_raw = (data.get("format") or {}).get("duration")
    duration = float(dur_raw) if dur_raw is not None else 0.0
    return {
        "path": str(p),
        "width": w,
        "height": h,
        "frames": actual_frames,
        "duration": round(duration, 3),
        "pix_fmt": pix_fmt,
        "color_space": color_space,
        "color_primaries": color_primaries,
        "color_transfer": color_transfer,
        "has_audio": bool(audio_streams),
    }


def director_visibility(state_model: dict | None) -> dict[str, bool]:
    """Resolve semantic-layer visibility once for trace and drawing."""
    state_model = state_model or {}
    artifact = state_model.get("focus") == "artifact"
    return {"robot": not artifact, "legacy_fx": not artifact,
            "story_state": not artifact, "background_decoration": not artifact,
            "single_price_entity": state_model.get("entity") == "asset_price"}


@dataclass
class Sprite:
    surf: cairo.ImageSurface
    dim: cairo.ImageSurface
    w: int
    h: int

    def draw(self, cr, cx, base, height, alpha=1.0, dim=0.0, flip=False):
        """Bottom-centre at (cx, base), scaled to `height` px tall; `dim` 0..1 fades it toward its dark copy."""
        k = height / self.h
        cr.save()
        cr.translate(cx, base)
        cr.scale(-k if flip else k, k)
        cr.translate(-self.w / 2, -self.h)
        for surf, a in ((self.surf, alpha * (1 - dim)), (self.dim, alpha * dim)):
            if a > 0.003:
                cr.set_source_surface(surf, 0, 0)
                cr.get_source().set_filter(cairo.FILTER_GOOD)
                cr.paint_with_alpha(a)
        cr.restore()


def _sprite(rgb, mask=None, inside=0.62):
    """A prop cut out of its sheet.  `inside` is how opaque its dark inside is: 0.62 for the white line drawings
    (a little of the world shows through), 1.0 for props drawn in full colour (solid objects)."""
    ys, xs = np.where((rgb.max(2) > 22) if mask is None else mask)
    y0, y1, x0, x1 = max(0, ys.min() - 8), ys.max() + 8, max(0, xs.min() - 8), xs.max() + 8
    rgb = rgb[y0:y1, x0:x1]
    m = None if mask is None else mask[y0:y1, x0:x1]
    alpha = cutout(rgb, None if m is None else ndimage.binary_dilation(m, iterations=10), inside)
    gray = rgb.mean(2, keepdims=True)
    return Sprite(_surface(rgb, alpha), _surface(gray * 0.35 + rgb * 0.05, alpha), x1 - x0, y1 - y0)


def load_props(sheet: Path, machine: Path | None, names=PROPS, solid_props: bool = False) -> dict[str, Sprite]:
    out = {}
    if names:
        a = np.asarray(Image.open(sheet).convert("RGB")).astype(np.float32)
        lum = a.max(2)
        # props drawn close together merge through their glow: try tighter cut-outs until each prop is one island
        for thr, grow in ((22, 6), (40, 3), (40, 1), (60, 1)):
            solid = ndimage.binary_fill_holes(ndimage.binary_closing(lum > thr, iterations=4))
            lab, _ = ndimage.label(ndimage.binary_dilation(solid, iterations=grow))
            boxes = [(sl, i) for i, sl in enumerate(ndimage.find_objects(lab), 1)
                     if (sl[0].stop - sl[0].start) * (sl[1].stop - sl[1].start) > 2000]
            if len(boxes) == len(names):
                break
        if len(boxes) != len(names):
            raise ValueError(f"props sheet: found {len(boxes)} props, expected {len(names)}")
        H = a.shape[0]
        row = lambda sl: min(2, int((sl[0].start + sl[0].stop) / 2 / (H / 3)))
        boxes.sort(key=lambda b: (row(b[0]), b[0][1].start))
        for name, (sl, i) in zip(names, boxes):
            out[name] = _sprite(a, lab == i, 1.0 if solid_props else 0.62)
    if machine is None:
        return out
    b = np.asarray(Image.open(machine).convert("RGB")).astype(np.float32)
    solid = ndimage.binary_fill_holes(ndimage.binary_closing(b.max(2) > 22, iterations=4))
    lab, n = ndimage.label(ndimage.binary_dilation(solid, iterations=6))
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    out["machine"] = _sprite(b, lab == (int(np.argmax(sizes)) + 1))
    return out


# ---------- small code-drawn things ----------
def coin(cr, x, y, r, a=1.0, glow=1.0):
    if a <= 0:
        return
    g = cairo.RadialGradient(x, y, 0, x, y, r * 2.4)
    g.add_color_stop_rgba(0, *ICE, 0.35 * a * glow)
    g.add_color_stop_rgba(1, *ICE, 0)
    cr.set_source(g)
    cr.arc(x, y, r * 2.4, 0, 2 * math.pi)
    cr.fill()
    cr.save()
    cr.translate(x, y)
    cr.scale(1, 0.42)
    cr.arc(0, 0, r, 0, 2 * math.pi)
    cr.restore()
    cr.set_source_rgba(0.05, 0.12, 0.2, a)
    cr.fill_preserve()
    cr.set_source_rgba(*ICE, a)
    cr.set_line_width(max(1.5, r * 0.18))
    cr.stroke()


def coin_stack(cr, x, base, r, n, a=1.0):
    for k in range(int(n)):
        coin(cr, x, base - k * r * 0.42, r, a, glow=0.4)


def glow_line(cr, pts, width, col, a, glow=True):
    if len(pts) < 2 or a <= 0:
        return
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    for w, k in ([(width * 4, 0.1), (width * 2, 0.22), (width, 1.0)] if glow else [(width, 1.0)]):
        cr.move_to(*pts[0])
        for p in pts[1:]:
            cr.line_to(*p)
        cr.set_line_width(w)
        cr.set_source_rgba(*col[:3], a * k)
        cr.stroke()
    cr.restore()


def orb(cr, x, y, r, a=1.0, col=ICE):
    if a <= 0:
        return
    g = cairo.RadialGradient(x, y, 0, x, y, r * 2.2)
    g.add_color_stop_rgba(0, 1, 1, 1, a)
    g.add_color_stop_rgba(0.25, *col, 0.9 * a)
    g.add_color_stop_rgba(1, *col, 0)
    cr.set_source(g)
    cr.arc(x, y, r * 2.2, 0, 2 * math.pi)
    cr.fill()


class Angles:
    """The robot from other angles (back, three-quarter, low, high: full figures standing on their feet;
    over_shoulder: the back of its head and shoulder, cut by the left and bottom edges of its drawing)."""

    def __init__(self, folder: Path):
        self.sprites = {}
        for p in sorted(Path(folder).glob("*.png")):
            rgb = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
            ys, xs = np.where(rgb.max(2) > 60)
            top, feet = ys.min(), ys.max()
            low = ys > feet - 12
            self.sprites[p.stem] = (_surface(rgb, cutout(rgb)), top, feet, (xs[low].min() + xs[low].max()) / 2,
                                    rgb.shape[0])

    def stand(self, cr, name, x, ground, height, t, alpha=1.0):
        """Feet at (x, ground), `height` px tall, breathing a little."""
        surf, top, feet, fx, _ = self.sprites[name]
        k = height / (feet - top)
        cr.save()
        cr.translate(x, ground)
        cr.scale(k, k * (1 + 0.008 * math.sin(t * 2.1)))
        cr.translate(-fx, -feet)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint_with_alpha(alpha)
        cr.restore()

    def over_shoulder(self, cr, W, H, bottom, height, t, alpha=1.0, shift=0.0):
        """The over-the-shoulder close-up in the bottom-left foreground: its drawing's left edge on the frame's
        left edge, its bottom edge at `bottom`, `height` px tall; it sways a hair, like a held camera."""
        surf, _, _, _, ih = self.sprites["over_shoulder"]
        k = height / ih
        cr.save()
        cr.translate(shift - 6 + 4 * math.sin(t * 0.7), bottom - height + 3 * math.sin(t * 0.9))
        cr.scale(k, k)
        cr.set_source_surface(surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint_with_alpha(alpha)
        cr.restore()


@lru_cache(maxsize=None)
def _angles(folder: str) -> Angles:
    """Cut out once per process: every Film (both formats, every render worker) shares them."""
    return Angles(Path(folder))


def _beats_with_sky_fps(beats, sky_fps: int):
    """Return a thin read-only proxy over ``beats`` overriding Manim sky fps for fast QA preflight."""
    fps_val = max(1, int(sky_fps))
    raw_overlay = getattr(beats, "MANIM_SKY_OVERLAY", None)
    patched_overlay = raw_overlay
    if isinstance(raw_overlay, dict) and raw_overlay:
        patched_overlay = {}
        for k, v in raw_overlay.items():
            if isinstance(v, dict):
                copy_v = dict(v)
                copy_v["fps"] = fps_val
                patched_overlay[k] = copy_v
            else:
                patched_overlay[k] = v
        if "script" in patched_overlay or "video" in patched_overlay:
            patched_overlay["fps"] = fps_val

    class _BeatsProxy:
        def __getattr__(self, name: str):
            if name == "MANIM_DIAGRAM_FPS":
                return fps_val
            if name == "MANIM_SKY_OVERLAY":
                return patched_overlay
            return getattr(beats, name)

    return _BeatsProxy()


class Film(WordsFilm):
    """One language, one format.  Words (cover, quotes, subtitles, ①②③) come from compose.Film."""

    def __init__(self, folder: Path, timeline: dict, W: int, H: int, beats, lang: str, world: str = "robot",
                 svg_diagrams: bool | None = None, director_plan_path: Path | None = None,
                 director_strategy_dispatch: bool = False, render_sky_overlay_in_cairo: bool = True,
                 sky_overlay_time_offset: float = 0.0, sky_fps_override: int | None = None,
                 three3d_actor: Three3DActor | None = None):
        self.W, self.H, self.portrait = W, H, H > W
        self.three3d_actor = three3d_actor
        self.u = min(W, H) / 1080
        self.tl, self.shots, self.lang = timeline, timeline["shots"], lang
        self.folder = Path(folder)
        self.ep = beats
        self.beats = beats.BEATS
        self.secondary_timeline = None
        # Single-language clean native subtitles by default (no secondary English track on Chinese videos).
        # Bilingual companion subtitles can still be explicitly opted into via BILINGUAL_SUBTITLES=True on beats.
        if getattr(beats, "BILINGUAL_SUBTITLES", False):
            secondary_path = folder / ("timeline_en.json" if lang == "zh" else "timeline.json")
            if secondary_path.exists():
                self.secondary_timeline = json.loads(secondary_path.read_text(encoding="utf-8"))
        # SVG diagram overlays are retired from production. Explanations now
        # use Manim overlays or the native robot animation layer. Keep the
        # attribute for old callers, but never route a new episode to SVG.
        self.svg_diagrams = False
        # Legacy metadata remains readable for compatibility.
        self.svg_props = set(getattr(beats, "SVG_PROPS", ()))
        self.prop_roles = dict(getattr(beats, "PROP_ROLES", {}))
        # Optional semantic integration: selected information is drawn inside an
        # existing prop and the redundant floating SVG is suppressed for that shot.
        self.prop_info = dict(getattr(beats, "PROP_INFO", {}))
        # Reusable episode-level composition policy.  It is intentionally small:
        # keep important props inside a safe edge margin before camera scaling.
        self.composition_rules = dict(getattr(beats, "COMPOSITION_RULES", {}) or {})
        self.director_shots = {}
        director_path = director_plan_path or (folder / "robot2" / "review" / f"visual_director_plan_{lang}.json")
        if director_path.is_file():
            try:
                data = json.loads(director_path.read_text(encoding="utf-8"))
                self.director_shots = {int(row["shot_id"]): row for row in data.get("plan", {}).get("shots", [])}
            except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
                self.director_shots = {}
        if self.director_shots:
            if self.portrait:
                self.composition_rules.setdefault("safe_margin", 0.06)
            else:
                self.composition_rules.setdefault("safe_margin", 0.04)
        board_path = folder / "storyboard.json"
        board = json.loads(board_path.read_text(encoding="utf-8")) if board_path.is_file() else None
        self.diagram_plans = {}
        sky_beats = _beats_with_sky_fps(beats, sky_fps_override) if sky_fps_override else beats
        sky_fps = int(sky_fps_override) if sky_fps_override else int(getattr(beats, "MANIM_DIAGRAM_FPS", 30))
        self.sky_overlay = prepare_sky_overlay(
            folder, sky_beats, lang,
            fps=sky_fps,
            timeline=timeline,
            storyboard=board,
        )
        self.render_sky_overlay_in_cairo = bool(render_sky_overlay_in_cairo)
        self.sky_overlay_time_offset = float(sky_overlay_time_offset)
        self._sky_overlay_frame_cache = {}
        self.auto_manim_diagrams = select_and_render(
            folder, timeline, board, lang,
            enabled=bool(getattr(beats, "MANIM_AUTO", True)) and not bool(self.sky_overlay),
            fps=30,
        )
        self.director_dispatch = {}
        if director_strategy_dispatch:
            self._build_director_dispatch()
        self.renderer_trace = [{"shot_id": sid, **item} for sid, item in sorted(self.director_dispatch.items())]
        self.visual_roles = {}
        self.background_modes = {
            int(s.get("id", i + 1)): (
                "default" if self.sky_overlay
                else self._background_mode(s, self.diagram_plans.get(int(s.get("id", i + 1)), {}), board, lang)
            )
            for i, s in enumerate(timeline.get("shots", []))
        }
        self.subtitle_panel = getattr(beats, "SUBTITLE_PANEL", False)
        # Optional Manim overlays: pre-rendered transparent PNG sequences keyed
        # by shot id.  Manim owns the technical diagram; Cairo still owns the
        # robot, world, subtitles, and final compositing.
        self.manim_diagrams = {}
        manim_specs = dict(self.auto_manim_diagrams)
        manim_specs.update(getattr(beats, "MANIM_DIAGRAMS", {}) or {})
        self.manim_fps = float(getattr(beats, "MANIM_DIAGRAM_FPS", 30.0))
        for shot_id, spec in manim_specs.items():
            frame_dir = Path(spec)
            if not frame_dir.is_absolute():
                frame_dir = folder / frame_dir
            frames = []
            for path in sorted(frame_dir.glob("*.png")):
                try:
                    frames.append(cairo.ImageSurface.create_from_png(str(path)))
                except (OSError, cairo.Error):
                    continue
            if frames:
                self.manim_diagrams[int(shot_id)] = frames
        self.broll = prepare_broll(folder, lang, getattr(beats, "BROLL_CLIPS", None), fps=30)
        prop_names = list(getattr(beats, "PROPS", ()))
        self.asset_manifest = validate_series_assets(folder, prop_names, ASSETS)
        # while it plays only the subtitles carry words (the user's choice, 2026-11-12): no sky words or gold quotes
        # unless an episode asks with SKY_WORDS / QUOTES = True; the opening title card stays (COVER_TITLE = False
        # to drop it)
        self.sky_words = getattr(beats, "SKY_WORDS", False)
        self.show_quotes = getattr(beats, "QUOTES", False)
        self.show_cover = getattr(beats, "COVER_TITLE", True)
        # robot (default): dark blue-black silhouettes with thin white outlines; story: the 「一笔」 night world
        self.actor_specs = dict(getattr(beats, "ACTORS", {}) or {})
        self.primary_actor = getattr(beats, "PRIMARY_ACTOR", "ben")
        minimal_world = getattr(beats, "WORLD_DECORATION", "default") == "minimal"
        world = getattr(beats, "WORLD", getattr(beats, "PALETTE", world))
        palette = world if world in {"color", "night", "dusk"} else ("color" if world == "color" else "night")
        self.world = StoryWorld(W, H) if world == "story" else World(
            W, H, palette=palette, minimal=minimal_world)
        # Artifact-focused shots may hide the Robot and legacy semantic effects,
        # but they must not turn the whole episode into a minimal world.  The
        # old global switch made one object-state shot remove the mountains,
        # moon, pines, and clouds from every other shot in the episode.
        self.walker = Walker(load_side_parts(SIDE_PARTS))
        machine = getattr(beats, "MACHINE", None)
        self.props = load_props(folder / "robot2/frames/道具图_v1.png", machine, prop_names,
                                getattr(beats, "SOLID_PROPS", False)) if (prop_names or machine is not None) else {}
        portrait_height = float(getattr(beats, "PORTRAIT_ROBOT_HEIGHT", 250))
        landscape_height = float(getattr(beats, "LANDSCAPE_ROBOT_HEIGHT", 300))
        self.height = (portrait_height if self.portrait else landscape_height) * self.u
        self.front = Front(FRONT, self.height * 1.02)
        self.angles = _angles(str(ANGLES))
        self.gltf_actor_frames = []
        gltf_frames = getattr(beats, "GLTF_ACTOR_FRAMES", None)
        if gltf_frames:
            frame_dir = Path(gltf_frames)
            if not frame_dir.is_absolute():
                frame_dir = folder / frame_dir
            self.gltf_actor_frames = [cairo.ImageSurface.create_from_png(str(p))
                                      for p in sorted(frame_dir.glob("frame_*.png"))]
            self.gltf_actor_fps = float(getattr(beats, "GLTF_ACTOR_FPS", 6.0))
        self.hip_x = W * ROBOT_X
        self.fg = _foreground(W, H, self.u) if world in {"color", "dusk"} else None   # blurred grass passing close by
        self.ground = self.world.horizon
        self._plan()

    def _build_director_dispatch(self):
        for shot in self.shots:
            sid = int(shot.get("id", 0))
            director = self.director_shots.get(sid, {})
            strategy = director.get("strategy")
            if strategy in {"informational_diagram", "object_state", "contextual_demonstration"}:
                diagram = dict(self.diagram_plans.get(sid, {}))
                if strategy == "object_state":
                    labels = list(diagram.get("labels") or [])
                    diagram["state_labels"] = (labels + ["状态变化", "结果"])[:2]
                    diagram["primary_subject"] = director.get("primary_subject", "")
                    diagram["state_model"] = director.get("state_model", {})
                self.director_dispatch[sid] = {
                    "strategy": strategy,
                    "primary_subject": director.get("primary_subject", ""),
                    "observable_change": director.get("observable_change", []),
                    "state_model": director.get("state_model", {}),
                    "diagram": diagram,
                    "visibility": director_visibility(director.get("state_model")),
                    "renderer": "manim overlay or native robot animation",
                }

    def _is_artifact_focus(self, shot_id: int) -> bool:
        """Return True only when legacy artifact-focus mode should hide the robot.

        In Prop-Free Robot + Manim Sky Stage mode (SVG diagrams disabled), the
        sky stage sits in the upper sky and never replaces the robot on the road.
        """
        dispatch = self.director_dispatch.get(int(shot_id))
        if not dispatch or dispatch["visibility"]["robot"]:
            return False
        if self.sky_overlay and not self.svg_diagrams and not getattr(self.ep, "ALLOW_ARTIFACT_FOCUS_HIDE_ROBOT", False):
            return False
        return True
    @staticmethod
    def _background_mode(shot, plan, board, lang):
        src = {}
        if board:
            src = next((item for item in board.get("shots", []) if item.get("id") == shot.get("id")), {})
        text_blob = " ".join([
            str(shot.get("narration", "")), str(src.get("narration", "")),
            str(src.get("visual", "")), str(src.get("quote", "")), str(plan.get("motif", "")),
        ]).lower()
        motif = plan.get("motif", "")
        if motif.startswith("fde_"):
            # FDE diagrams own the explanatory layer. Do not add a second
            # terminal/workshop panel behind them.
            return "default"
        if motif == "chat_wall" or any(word in text_blob for word in ("聊天框", "聊天", "chat", "message")):
            return "chat"
        if motif in ("terminal_door", "terminal_to_tool", "task_prompt", "voice_to_app", "audio_to_text") or any(
                word in text_blob for word in ("终端", "命令行", "cli", "terminal", "代码", "codex")):
            return "terminal"
        if motif in ("computer_workshop", "idea_to_tool", "app_result") or any(
                word in text_blob for word in ("电脑", "工具", "创造", "小工具", "build", "create")):
            return "workshop"
        if any(word in text_blob for word in ("实现", "想法", "idea", "build")):
            return "create"
        return "default"

    # ---------- timing ----------
    def beat(self, i):
        b = self.beats.get(self.shots[i]["id"], {})
        if i == 0 and not b.get("walk") and not b.get("still_open"):
            # the film opens moving: the robot walks in from the left while the camera waits on the first place
            dur = self.shots[0]["end"] - self.shots[0]["start"]
            b = {**b, "walk": min(OPENING_WALK, max(0.0, dur - 0.5)), "enter": True}
        return b

    def shot_at(self, t):
        for i, s in enumerate(self.shots):
            if s["start"] <= t < s["end"]:
                return i
        return len(self.shots) - 1

    def _eval_action_item(self, action: dict, elapsed: float, duration: float) -> dict:
        if action.get("walk"):
            return walk_pose(elapsed + float(action.get("phase", 0.0)))
        p = resolve(action.get("pose", "stand"))
        return p(elapsed, duration) if callable(p) else p

    def action_pose(self, i, lt):
        b, s = self.beat(i), self.shots[i]
        actions = b.get("actions")
        if actions:
            elapsed = max(0.0, lt)
            action_blend = 0.34
            prev_action = None
            prev_dur = 0.0
            for action in actions:
                duration = float(action.get("duration", 0.0))
                if elapsed <= duration or action is actions[-1]:
                    cur_q = self._eval_action_item(action, elapsed, duration)
                    if prev_action is not None and elapsed < action_blend:
                        prev_q = self._eval_action_item(prev_action, prev_dur, prev_dur)
                        return blend_elastic(prev_q, cur_q, elapsed / action_blend)
                    return cur_q
                elapsed -= duration
                prev_action = action
                prev_dur = duration
        p = resolve(b.get("pose", STAND))
        return p(lt, s["end"] - s["start"]) if callable(p) else p

    def _is_locomoting(self, t: float) -> bool:
        """True when the robot is actively walking/running forward so foot contact should scroll the road."""
        i = self.shot_at(t)
        s, b = self.shots[i], self.beat(i)
        lt = t - s["start"]
        w = b.get("walk", 0.0)
        if b.get("leave") and lt >= (s["end"] - s["start"] - b["leave"]):
            return True
        if w > 0 and lt <= w:
            return True
        actions = b.get("actions")
        if actions:
            elapsed = max(0.0, lt - w)
            for action in actions:
                dur = float(action.get("duration", 0.0))
                if elapsed <= dur or action is actions[-1]:
                    return bool(action.get("walk")) or str(action.get("pose", "")).lower() in {"run"}
                elapsed -= dur
        return str(b.get("pose", "")).lower() in {"run"}

    def pose(self, t):
        i = self.shot_at(t)
        s, b = self.shots[i], self.beat(i)
        lt = t - s["start"]
        w = b.get("walk", 0.0)
        act = self.action_pose(i, max(0.0, lt - w))
        if b.get("leave"):                        # sets off again before the shot ends and walks out of frame
            off = lt - (s["end"] - s["start"] - b["leave"])
            if off >= 0:
                return blend(act, walk_pose(t), smooth(min(1.0, off / BLEND)))
        if w <= 0:
            if lt < 0.34 and i > 0:
                prev_s = self.shots[i - 1]
                prev_w = self.beat(i - 1).get("walk", 0.0)
                prev_lt = max(0.0, (prev_s["end"] - prev_s["start"]) - prev_w)
                prev_q = self.action_pose(i - 1, prev_lt)
                return blend_elastic(prev_q, act, lt / 0.34)
            return act
        if lt < w:
            q = walk_pose(t)
            if lt < BLEND and i > 0 and not self.beat(i - 1).get("walk_end"):   # from the last shot's pose
                prev = self.action_pose(i - 1, self.shots[i - 1]["end"] - self.shots[i - 1]["start"])
                return blend(prev, q, smooth(lt / BLEND))
            return q
        if lt - w < BLEND:
            return blend_elastic(walk_pose(t), act, (lt - w) / BLEND)
        return act

    def _plan(self):
        n = int(math.ceil(self.tl["duration"] * FPS)) + 2
        s = self.walker.scale_for(self.height)
        self.travel = [0.0]
        prev = self.walker.solve(self.pose(0.0))
        for f in range(1, n):
            ft = f / FPS
            cur = self.walker.solve(self.pose(ft))
            side = prev["support"]
            dx = (prev["leg_" + side][-1][0] - cur["leg_" + side][-1][0]) * s if self._is_locomoting(ft) else 0.0
            self.travel.append(self.travel[-1] + max(0.0, dx))
            prev = cur
        # stations: props placed in the world where the robot stops for that shot
        self.stations = []
        for i, sh in enumerate(self.shots):
            b = self.beat(i)
            arrive = self.trav(min(sh["end"], sh["start"] + b.get("walk", 0.0)))   # walking all shot: its end
            for st in b.get("stations", []):
                name, fx, height = st[:3]
                opts = dict(st[3]) if len(st) > 3 else {}
                per_shot = getattr(self.ep, "PROP_SCALE_BY_SHOT", {})
                shot_scale = per_shot.get(sh.get("id"), per_shot.get(str(sh.get("id")), 1.0)) if isinstance(per_shot, dict) else 1.0
                h = height * self.u * float(getattr(self.ep, "PROP_SCALE", 1.0)) * float(shot_scale)
                w = h * self.props[name].w / self.props[name].h
                if "left_at" in opts:            # its left edge reaches the robot's hip at that moment of the shot
                    x = self.trav(sh["start"] + opts["left_at"]) + self.hip_x + w / 2
                elif "after" in opts:            # right behind the station with that key
                    prev = next(p for p in self.stations if p.get("key") == opts["after"])
                    x = prev["x"] + prev["w"] / 2 + w / 2 - opts.get("overlap", 0) * self.u
                else:
                    if "portrait_x" in opts:
                        fx = float(opts["portrait_x"])
                    x = arrive + fx * self.W
                safe_margin = float(self.composition_rules.get("safe_margin", 0.0))
                if safe_margin > 0:
                    # Anchors are local to the robot's arrival point, not
                    # absolute world coordinates.  Clamping against W alone
                    # would push later-shot props behind the camera.
                    lo = arrive + self.W * safe_margin + w / 2
                    hi = arrive + self.W * (1 - safe_margin) - w / 2
                    if lo <= hi:
                        x = max(lo, min(hi, x))
                info = None
                shot_info = self.prop_info.get(sh.get("id"), self.prop_info.get(str(sh.get("id"))))
                if isinstance(shot_info, dict) and shot_info.get("station") == name:
                    info = shot_info
                if info is None and opts.get("info_label"):
                    info = {"kind": "prop_label", "label": opts["info_label"]}
                if "windows" in opts:
                    opts["windows"] = [
                        (self.shots[i]["start"] + float(a),
                         None if b is None else self.shots[i]["start"] + float(b))
                        for a, b in opts["windows"]
                    ]
                self.stations.append({"name": name, "x": x, "h": h, "w": w, "i": i, "info": info, **opts})
        # each prop is there from its shot until the next shot that brings its own props (fading in and out
        # while the robot walks), so the road never piles up with things from earlier shots
        with_props = [k for k, sh in enumerate(self.shots) if self.beat(k).get("stations")]
        for st in self.stations:
            later = [k for k in with_props if k > st["i"] and not (st.get("key") and any(
                o["i"] == k and o.get("after") == st["key"] for o in self.stations))]
            # a station built onto another ("after") is part of the same structure and comes with it: the robot
            # may reach it before its own shot begins (down the far side of stairs it climbed in the last shot)
            base = next((p for p in self.stations if p.get("key") == st["after"]), st) if "after" in st else st
            st["t_in"] = self.shots[base["i"]]["start"] + float(st.get("in_at", 0.0))
            st["t_out"] = self.shots[later[0]]["start"] + 0.9 if later else 1e9
            if "out_at" in st:
                st["t_out"] = self.shots[st["i"]]["start"] + float(st["out_at"])
            if "out" in st:                      # gone as the shot with that id begins (earlier or later than usual)
                k = next((k for k, sh in enumerate(self.shots) if sh["id"] == st["out"]), None)
                st["t_out"] = (self.shots[k]["start"] + 0.9
                                if k is not None else self.shots[-1]["end"])
        self._plan_holds()
        self._plan_foreground()
        self._plan_camera()
        self._plan_moods()

    # ---------- emotional sky mood lighting (cinema atmosphere) ----------
    MOOD_TINTS = {
        "calm": (0.10, 0.24, 0.56, 0.0),         # pure default midnight navy
        "tension": (0.74, 0.14, 0.24, 0.22),     # subtle crimson-burgundy risk/conflict tension
        "warning": (0.78, 0.22, 0.16, 0.22),     # warm red-orange alert
        "warm": (0.88, 0.58, 0.20, 0.16),        # warm amber-gold hope/cooperation/reform
        "clarity": (0.16, 0.62, 0.68, 0.15),     # crisp teal-cyan synthesis/verification
    }

    @classmethod
    def _infer_shot_mood(cls, shot: dict, beat: dict) -> str:
        explicit = str(beat.get("mood") or shot.get("mood") or "").strip().lower()
        if explicit in cls.MOOD_TINTS:
            return explicit
        parts = [
            str(shot.get("act") or ""),
            str(shot.get("narration") or ""),
            str(shot.get("narration_zh") or ""),
            str(shot.get("narration_en") or ""),
        ]
        for k in ("diagram_zh", "diagram_en"):
            d = shot.get(k)
            if isinstance(d, dict):
                parts.append(str(d.get("title") or ""))
        blob = " ".join(parts).lower()
        tension_kw = (
            "冲突", "风险", "危机", "争执", "对抗", "极端", "失灵", "恐慌", "收益率", "债务",
            "分歧", "争斗", "不确定", "压力", "警告", "破裂", "tension", "risk", "crisis",
            "conflict", "clash", "yield", "shock", "debt", "spike", "gridlock", "dysfunction",
            "extreme", "warning", "uncertain", "turmoil", "fragile",
        )
        clarity_kw = (
            "检验", "验证", "真相", "清晰", "共识", "结论", "规律", "框架",
            "verify", "clarity", "truth", "consensus", "framework", "evidence",
        )
        warm_kw = (
            "合作", "温和", "希望", "成长", "复利", "桥梁", "改革", "共赢", "解方", "突破",
            "cooperat", "moderate", "hope", "compound", "bridge", "reform", "solution", "warm",
        )
        if any(w in blob for w in tension_kw):
            return "tension"
        if any(w in blob for w in clarity_kw):
            return "clarity"
        if any(w in blob for w in warm_kw):
            return "warm"
        return "calm"

    def _plan_moods(self):
        self.shot_moods = [
            self._infer_shot_mood(sh, self.beat(i))
            for i, sh in enumerate(self.shots)
        ]

    def _mood_tint_at(self, t: float) -> tuple[float, float, float, float] | None:
        if not getattr(self.ep, "MOOD_LIGHTING", True) or not self.shots:
            return None
        i = self.shot_at(t)
        sh = self.shots[i]
        cur = self.MOOD_TINTS.get(self.shot_moods[i], self.MOOD_TINTS["calm"])
        fade = 0.70  # half-window of a 1.4s smooth crossfade across shot boundaries
        rgba = cur
        if i > 0 and (t - sh["start"]) < fade:
            prev = self.MOOD_TINTS.get(self.shot_moods[i - 1], self.MOOD_TINTS["calm"])
            k = 0.5 + 0.5 * ramp(t, sh["start"], sh["start"] + fade)
            rgba = tuple(prev[c] * (1.0 - k) + cur[c] * k for c in range(4))
        elif i + 1 < len(self.shots) and (sh["end"] - t) < fade:
            nxt = self.MOOD_TINTS.get(self.shot_moods[i + 1], self.MOOD_TINTS["calm"])
            k = 0.5 * ramp(t, sh["end"] - fade, sh["end"])
            rgba = tuple(cur[c] * (1.0 - k) + nxt[c] * k for c in range(4))
        return rgba if rgba[3] > 0.002 else None

    # ---------- still camera: the robot walks into or out of a frame that holds still ----------
    def _plan_holds(self):
        """enter=True: the camera waits at the robot's mark while it walks in (the walk of that shot);
        leave=<s>: the camera stays put for the last s of the shot while the robot walks off to the right."""
        self.holds = []
        for i, s in enumerate(self.shots):
            b, dur = self.beat(i), s["end"] - s["start"]
            w = min(b.get("walk", 0.0), dur)
            if b.get("enter") and w > 0:
                self.holds.append((s["start"], s["start"] + w, self.trav(s["start"] + w)))
            if b.get("leave"):
                t0 = s["end"] - min(b["leave"], dur)
                self.holds.append((t0, s["end"], self.trav(t0)))

    def view_trav(self, t):
        """How far the camera has travelled: with the robot, except while it holds still."""
        for t0, t1, v in self.holds:
            if t0 <= t <= t1:
                return v
        return self.trav(t)

    def robot_x(self, t):
        return self.hip_x + self.trav(t) - self.view_trav(t)

    # ---------- camera ----------
    # The camera is an affine map: screen = a + z * point (z zoom, a offset), eased from shot to shot.
    def _plan_camera(self):
        """The shot size each shot ends on, and the camera that gives it.

        full: the whole place, pushing in a little (1.05 / 1.11 in turn); medium: the robot from close by;
        close: the robot's head and shoulders.  A shot that walks or brings props ends full (it shows the place),
        unless it would be the third full in a row and has 4 s left after arriving (then it pushes in to medium);
        a quote shot is a close-up, the rest take turns medium / full / close, never three of one size in a row.
        The shot before a walk and very short shots don't go close (the camera would have to rush).  A beat can
        choose with cam="full" | "medium" | "close"."""
        n = len(self.shots)
        steady_camera = bool(getattr(self.ep, "STEADY_CAMERA", True))
        walks = [self.beat(i).get("walk", 0.0) > 0 for i in range(n)]
        names, turn = [], 0
        for i, s in enumerate(self.shots):
            b, dur = self.beat(i), s["end"] - s["start"]
            if steady_camera:
                names.append("full")
                continue
            director = self.director_shots.get(int(s.get("id", i + 1)), {})
            if director.get("recommended_camera") and not b.get("camera_lock", False):
                name = director["recommended_camera"]
            elif b.get("cam") in CAM_SIZES:
                name = b["cam"]
            elif b.get("angle") == "over_shoulder":   # looks past the robot at the place: must show it whole
                name = "full"
            elif walks[i] or b.get("stations"):
                # shows the place; but after two full shots, a long one pushes in once the robot is there
                settled = dur - min(b.get("walk", 0.0), dur)
                name = "medium" if len(names) >= 2 and names[-1] == names[-2] == "full" and settled >= 4.0 else "full"
            elif s.get("quote"):
                name = "close"
            elif dur < 2.5 and names:
                name = names[-1] if names[-1] != "close" else "medium"
            else:
                name = TURNS[turn % len(TURNS)]
                turn += 1
                if len(names) >= 2 and names[-1] == names[-2] == name:
                    name = TURNS[turn % len(TURNS)]
                    turn += 1
            if name == "close" and (i + 1 < n and walks[i + 1]):
                name = "medium"
            prev = names[-1] if names else "full"
            if b.get("cam") not in CAM_SIZES:
                if dur < 3.0:                     # too short to change size gently: keep the last one
                    name = prev
                elif abs(ORDER.index(name) - ORDER.index(prev)) == 2:
                    name = "medium"               # one step per shot: full <-> medium <-> close
            names.append(name)
        self.sizes = names
        talk = 0
        self.cam_in, self.cam_to = [], []
        self.camera_stages = []
        c = WIDE
        for i, name in enumerate(names):
            if steady_camera:
                want = self._full(1.05)
            elif name == "full":
                want = self._full(CAM_TALK[talk % 2])
                talk += 1
            else:
                want = self._on_robot(name, ANGLE_SCALE.get(self.beat(i).get("angle"), 1.0))
            s = self.shots[i]
            # never faster than CAM_RATE: smooth() peaks at 1.5x its mean speed, so over a shot of d seconds the
            # zoom may change by at most exp(CAM_RATE * d / 1.5); a bigger change stops part of the way
            room = CAM_RATE * (s["end"] - s["start"]) / 1.5
            need = abs(math.log(want[0] / c[0]))
            to = want if need <= room else _mix(c, want, _part(c[0], want[0], room))
            self.cam_in.append(c)
            self.cam_to.append(to)
            c = to
        for i, s in enumerate(self.shots):
            c0, c1 = self.cam_in[i], self.cam_to[i]
            duration = s["end"] - s["start"]
            if steady_camera or not self.svg_diagrams or duration < 8.0:
                self.camera_stages.append(((0.0, c0), (1.0, c1)))
                continue
            # A single restrained internal push gives long shots a visual
            # sentence: establish -> focus -> settle.  Keep the focal point
            # near the centre so the Robot and diagram do not jump.
            mid = _mix(c0, c1, 0.52)
            focus_z = min(2.25, max(mid[0], c0[0], c1[0]) * 1.08)
            fx, fy = self.W * 0.50, self.H * (0.42 if self.portrait else 0.38)
            world_x = (fx - mid[1]) / mid[0]
            world_y = (fy - mid[2]) / mid[0]
            focus = (focus_z, fx - focus_z * world_x, fy - focus_z * world_y)
            self.camera_stages.append(((0.0, c0), (0.50, focus), (1.0, c1)))

    def _full(self, z):
        """Pushed in a little on the middle of the place, between the robot and its props."""
        top = self.H * (0.13 if self.portrait else 0.10)
        fx, fy = self.W * 0.5, (top + self.ground) / 2
        return (z, fx * (1 - z), fy * (1 - z))

    def _on_robot(self, name, scale=1.0):
        """Closer on the robot, its head kept on the left-third line and in the upper part of the frame
        (`scale`: how tall it is drawn in this shot, e.g. larger from a low angle)."""
        z = CAM_SIZES[name][0 if self.portrait else 1]
        hx, hy = self.hip_x, self.ground - self.height * 0.92 * scale
        tx, ty = self.W * ROBOT_X, self.H * (0.40 if self.portrait else 0.36)
        return (z, tx - z * hx, ty - z * hy)

    def shot_size(self, i):
        return self.sizes[i]

    def camera(self, t):
        """(z, ax, ay) at time t: a point p of the frame is drawn at (ax + z * px, ay + z * py)."""
        i = self.shot_at(t)
        s = self.shots[i]
        lt, dur = t - s["start"], s["end"] - s["start"]
        if not self.svg_diagrams:
            base = _mix(self.cam_in[i], self.cam_to[i], smooth(min(1.0, lt / dur))) if dur > 0 else self.cam_to[i]
        else:
            stages = self.camera_stages[i]
            if dur <= 0:
                base = stages[-1][1]
            else:
                p = smooth(min(1.0, lt / dur))
                base = stages[-1][1]
                for (p0, c0), (p1, c1) in zip(stages, stages[1:]):
                    if p <= p1:
                        k = (p - p0) / max(1e-6, p1 - p0)
                        base = _mix(c0, c1, smooth(k))
                        break
        # Breathing Cinema Camera: even under STEADY_CAMERA=True, add an ultra-smooth Ken Burns
        # slow push/breath (zero cuts, <= +0.036 zoom) so the 5-layer parallax world feels alive.
        if (
            bool(getattr(self.ep, "STEADY_CAMERA", True))
            and bool(getattr(self.ep, "BREATHING_CAMERA", True))
            and t > 0.0
        ):
            total_dur = max(12.0, float(self.tl.get("duration") or 12.0))
            breath = 0.016 * (0.5 - 0.5 * math.cos(t * math.tau / 24.0))
            slow_push = 0.018 * smooth(min(1.0, t / total_dur))
            target_z = base[0] + breath + slow_push
            return self._full(target_z)
        return base

    def world_camera(self, camera):
        if self.portrait and getattr(self.ep, "PORTRAIT_LOCK_BACKGROUND", False):
            return WIDE
        return camera

    def zoom(self, t):
        return self.camera(t)[0]

    def angle_mix(self, t):
        """(angle, k): which other view of the robot shows at t and how far it has dissolved in (0..1). An angle
        shot dissolves in over its first ANGLE_FADE s and back out over the first ANGLE_FADE s of the next shot:
        no hard cuts."""
        i = self.shot_at(t)
        lt = t - self.shots[i]["start"]
        cur = self.beat(i).get("angle")
        prev = self.beat(i - 1).get("angle") if i > 0 else None
        if cur:
            return cur, (1.0 if prev == cur else smooth(min(1.0, lt / ANGLE_FADE)))
        if prev and lt < ANGLE_FADE:
            return prev, 1 - smooth(lt / ANGLE_FADE)
        return None, 0.0

    def tilt(self, t):
        """Vertical shift of the whole picture for low / high angles, easing in and out with the dissolve."""
        name, k = self.angle_mix(t)
        return TILT.get(name, 0.0) * self.H * k

    def shot_index(self, shot_id):
        return next(k for k, sh in enumerate(self.shots) if sh["id"] == shot_id)

    def show_station(self, station_name: str, shot_id: int | None = None) -> bool:
        if not self.svg_diagrams:
            return True
        if station_name in self.svg_props:
            return True
        roles = self.visual_roles.get(int(shot_id)) if shot_id is not None else None
        return bool(roles and self.prop_roles.get(station_name) in roles)

    def _draw_prop_info(self, cr, st, x, base, h, alpha, t):
        """Draw a small semantic information layer inside an existing prop.

        The station owns the information spatially; no new floating diagram or
        layout system is introduced.  Coordinates are local to the prop box.
        """
        info = st.get("info")
        if not isinstance(info, dict) or alpha <= 0:
            return
        kind = info.get("kind", "")
        sp = self.props[st["name"]]
        w = h * sp.w / sp.h
        left, top = x - w * 0.44, base - h * 0.78
        box_w, box_h = w * 0.88, h * 0.45
        cr.save()
        if kind == "prop_label":
            # A label is a small prop-mounted nameplate: large enough to read,
            # but styled like the blue/orange hardware rather than a generic
            # floating diagram panel.
            label = str(info.get("label", ""))
            size = max(10, h * 0.065)
            pad_x, pad_y = max(10, h * 0.070), max(7, h * 0.045)
            label_w = size * (0.58 * max(1, len(label)))
            label_h = size * 1.25
            small_w = min(box_w * 0.92, label_w + 4 * pad_x)
            small_h = min(box_h * 0.55, label_h + 4 * pad_y)
            sx, sy = x - small_w * 0.5, top + box_h * 0.42 - small_h * 0.5
            # Soft shadow and glow keep the plate integrated with the prop.
            cr.set_source_rgba(0.0, 0.0, 0.0, 0.45 * alpha)
            cr.rectangle(sx + 4 * self.u, sy + 4 * self.u, small_w, small_h)
            cr.fill()
            cr.set_source_rgba(0.01, 0.035, 0.075, 0.88 * alpha)
            cr.rectangle(sx, sy, small_w, small_h)
            cr.fill()
            cr.set_line_width(max(3.0, 4.0 * self.u))
            cr.set_source_rgba(*WARM_LIGHT, 0.14 * alpha)
            cr.rectangle(sx, sy, small_w, small_h)
            cr.stroke()
            cr.set_line_width(max(1.0, 1.6 * self.u))
            cr.set_source_rgba(*WARM_LIGHT, 0.76 * alpha)
            cr.rectangle(sx, sy, small_w, small_h)
            cr.stroke()
            # Two short cyan ticks echo the screens without adding another icon.
            cr.set_line_width(max(1.0, 1.8 * self.u))
            cr.set_source_rgba(*ICE, 0.72 * alpha)
            cr.move_to(sx + 8 * self.u, sy + small_h * 0.28)
            cr.line_to(sx + 18 * self.u, sy + small_h * 0.28)
            cr.move_to(sx + small_w - 18 * self.u, sy + small_h * 0.72)
            cr.line_to(sx + small_w - 8 * self.u, sy + small_h * 0.72)
            cr.stroke()
            text(cr, label, size, x, sy + small_h * 0.65, WHITE, a=alpha, weight=1)
            cr.restore()
            return
        cr.set_source_rgba(0.015, 0.035, 0.08, 0.92 * alpha)
        cr.rectangle(left, top, box_w, box_h)
        cr.fill()
        cr.set_line_width(max(1.5, 2.2 * self.u))
        cr.set_source_rgba(*ICE, 0.85 * alpha)
        cr.rectangle(left, top, box_w, box_h)
        cr.stroke()
        if kind == "code_debug":
            # The same computer screen changes from a failing build to a fixed build.
            local = t - self.shots[st["i"]]["start"]
            events = info.get("events", {})
            failure_at = float(events.get("code_failure", 0.0))
            testing_at = float(events.get("testing", failure_at))
            result_at = float(events.get("result", testing_at))
            if local < failure_at:
                state = "running"
            elif local < testing_at:
                state = "error"
            elif local < result_at:
                state = "testing"
            else:
                state = "pass"
            for row, frac in enumerate((0.62, 0.78, 0.48)):
                yy = top + box_h * (0.28 + row * 0.19)
                is_error = state == "error" and row == 1
                cr.set_source_rgba(*(RED if is_error else ICE), (0.9 if is_error else 0.58) * alpha)
                cr.rectangle(left + box_w * 0.10, yy, box_w * frac, max(2.0, h * 0.018))
                cr.fill()
            if state == "running":
                text(cr, "RUNNING", max(10, h * 0.065), left + box_w * 0.50,
                     top + box_h * 0.90, (*ICE, 1), a=alpha, weight=1)
            elif state == "error":
                cr.set_source_rgba(*RED, alpha)
                cr.arc(left + box_w * 0.84, top + box_h * 0.24, h * 0.045,
                       0, 2 * math.pi)
                cr.fill()
                text(cr, "ERROR", max(11, h * 0.075), left + box_w * 0.52,
                     top + box_h * 0.88, (*RED, 1), a=alpha, weight=1)
            elif state == "testing":
                text(cr, "TESTING", max(10, h * 0.065), left + box_w * 0.50,
                     top + box_h * 0.90, (*WARM_LIGHT, 1), a=alpha, weight=1)
            else:
                cr.set_source_rgba(0.35, 1.0, 0.58, alpha)
                cr.set_line_width(max(2.0, h * 0.025))
                cr.move_to(left + box_w * 0.78, top + box_h * 0.68)
                cr.line_to(left + box_w * 0.84, top + box_h * 0.78)
                cr.line_to(left + box_w * 0.94, top + box_h * 0.54)
                cr.stroke()
                text(cr, "TEST PASS", max(10, h * 0.065), left + box_w * 0.48,
                     top + box_h * 0.90, (0.35, 1.0, 0.58, 1), a=alpha, weight=1)
        elif kind == "roles":
            # The whiteboard is the role-assignment surface; cards appear only as
            # the task calls for them, instead of a second workflow diagram.
            labels = ("TASK", "PLAN", "CODE")
            local = t - self.shots[st["i"]]["start"]
            events = info.get("events", {})
            starts = (
                float(events.get("task", 0.0)),
                float(events.get("planning", 1e9)),
                float(events.get("coding", 1e9)),
            )
            for i, label in enumerate(labels):
                p = ramp(local, starts[i], starts[i] + 0.65)
                if p <= 0:
                    continue
                bx = left + box_w * (0.08 + i * 0.30)
                by = top + box_h * 0.16
                bw = box_w * 0.23
                cr.set_source_rgba(1.0, 0.72, 0.38, 0.18 * alpha * p)
                cr.rectangle(bx, by, bw, box_h * 0.58)
                cr.fill()
                cr.set_source_rgba(*WARM_LIGHT, 0.9 * alpha * p)
                cr.set_line_width(max(1.3, 1.8 * self.u))
                cr.rectangle(bx, by, bw, box_h * 0.58)
                cr.stroke()
                text(cr, label, max(10, h * 0.065), bx + bw * 0.5,
                     by + box_h * 0.38, WHITE, a=alpha * p, weight=1)
        elif kind in {"overload", "principles", "system", "idea"}:
            # General event-driven prop information.  The renderer only knows
            # how to reveal short semantic states; the episode supplies the
            # event times and labels from its real subtitle timeline.
            presets = {
                "overload": (("PLAN", "plan"), ("EXEC", "execute"),
                             ("CHECK", "inspect"), ("MANAGE", "manage")),
                "principles": (("TASK", "task"), ("RUN", "run"),
                               ("RESULT", "principles")),
                "system": (("GOAL", "goal"), ("EXECUTE", "execute"),
                           ("FIND", "find"), ("IMPROVE", "improve")),
                "idea": (("SKILLS", "skills"), ("ORGANIZE", "organize"),
                         ("REALITY", "reality")),
            }
            local = t - self.shots[st["i"]]["start"]
            events = info.get("events", {})
            for i, (label, event_name) in enumerate(presets[kind]):
                start = float(events.get(event_name, 1e9))
                p = ramp(local, start, start + 0.55)
                if p <= 0:
                    continue
                cols = len(presets[kind])
                bx = left + box_w * (0.06 + i * (0.90 / cols))
                bw = box_w * (0.82 / cols)
                by = top + box_h * 0.18
                cr.set_source_rgba(1.0, 0.72, 0.38, 0.16 * alpha * p)
                cr.rectangle(bx, by, bw, box_h * 0.54)
                cr.fill()
                cr.set_source_rgba(*WARM_LIGHT, 0.88 * alpha * p)
                cr.set_line_width(max(1.2, 1.7 * self.u))
                cr.rectangle(bx, by, bw, box_h * 0.54)
                cr.stroke()
                text(cr, label, max(8, h * 0.048), bx + bw * 0.5,
                     by + box_h * 0.34, WHITE, a=alpha * p, weight=1)
        elif kind == "comparison":
            local = t - self.shots[st["i"]]["start"]
            events = info.get("events", {})
            first = ramp(local, float(events.get("first", 0.0)), float(events.get("first", 0.0)) + 0.55)
            second = ramp(local, float(events.get("second", 1e9)), float(events.get("second", 1e9)) + 0.55)
            for i, (label, p, col) in enumerate((("10 AGENTS", first, ICE), ("2 AGENTS", second, WARM_LIGHT))):
                bx = left + box_w * (0.10 + i * 0.45)
                by = top + box_h * 0.68
                bw = box_w * 0.30
                cr.set_source_rgba(*col, 0.35 * alpha * p)
                cr.rectangle(bx, by - box_h * (0.25 if i == 0 else 0.50) * p,
                             bw, box_h * (0.25 if i == 0 else 0.50) * p)
                cr.fill()
                text(cr, label, max(8, h * 0.045), bx + bw * 0.5, top + box_h * 0.90,
                     (*col, 1), a=alpha * p, weight=1)
        elif kind == "metrics":
            local = t - self.shots[st["i"]]["start"]
            events = info.get("events", {})
            labels = (("SPEED", "speed"), ("QUALITY", "quality"), ("INTERV", "intervention"))
            for i, (label, event_name) in enumerate(labels):
                p = ramp(local, float(events.get(event_name, 1e9)), float(events.get(event_name, 1e9)) + 0.5)
                bx = left + box_w * (0.07 + i * 0.31)
                yy = top + box_h * (0.30 + i * 0.16)
                cr.set_source_rgba(*(WARM_LIGHT if i == 1 else ICE), 0.78 * alpha * p)
                cr.rectangle(bx, yy, box_w * (0.25 + 0.08 * i) * p, max(2.0, h * 0.025))
                cr.fill()
                text(cr, label, max(8, h * 0.043), bx + box_w * 0.15,
                     yy - h * 0.025, WHITE, a=alpha * p, weight=1)
        elif kind == "autonomy":
            local = t - self.shots[st["i"]]["start"]
            events = info.get("events", {})
            coord = ramp(local, float(events.get("coordinate", 0.0)), float(events.get("coordinate", 0.0)) + 0.45)
            more = ramp(local, float(events.get("complete", 1e9)), float(events.get("complete", 1e9)) + 0.55)
            cr.set_source_rgba(*WARM_LIGHT, 0.85 * alpha * (1 - 0.72 * more))
            cr.rectangle(left + box_w * 0.10, top + box_h * 0.30, box_w * 0.32, max(3.0, h * 0.025))
            cr.fill()
            cr.set_source_rgba(*ICE, 0.85 * alpha * more)
            cr.rectangle(left + box_w * 0.54, top + box_h * 0.58, box_w * 0.32 * more, max(3.0, h * 0.025))
            cr.fill()
            text(cr, "COORD", max(8, h * 0.043), left + box_w * 0.26, top + box_h * 0.24,
                 (*WARM_LIGHT, 1), a=alpha * coord, weight=1)
            text(cr, "AUTONOMY", max(8, h * 0.043), left + box_w * 0.70, top + box_h * 0.52,
                 (*ICE, 1), a=alpha * more, weight=1)
        cr.restore()

    def _actor_command(self, actor: str, i: int) -> dict:
        beat = self.beat(i)
        commands = beat.get("actors", {})
        command = commands.get(actor, {}) if isinstance(commands, dict) else {}
        return command if isinstance(command, dict) else {}

    def _actor_pose(self, actor: str, i: int, lt: float):
        spec = self.actor_specs.get(actor, {})
        command = self._actor_command(actor, i)
        actions = command.get("actions", spec.get("actions", []))
        if isinstance(actions, list) and actions:
            elapsed = max(0.0, lt)
            for action in actions:
                duration = float(action.get("duration", 0.0))
                if elapsed <= duration or action is actions[-1]:
                    if action.get("walk"):
                        return walk_pose(elapsed + float(action.get("phase", 0.0)))
                    p = resolve(action.get("pose", "stand"))
                    return p(elapsed, duration) if callable(p) else p
                elapsed -= duration
        if command.get("walk", spec.get("walk", False)):
            return walk_pose(lt + float(command.get("phase", spec.get("phase", 0.0))))
        p = resolve(command.get("pose", spec.get("pose", "stand")))
        return p(lt, self.shots[i]["end"] - self.shots[i]["start"]) if callable(p) else p

    def _draw_extra_actors(self, cr, t: float, i: int, travel: float):
        """Draw declared secondary actors in the same camera/world coordinate system as the lead robot."""
        if not self.actor_specs:
            return
        lt = t - self.shots[i]["start"]
        base_x = self.trav(t) - self.view_trav(t)
        for name, spec in self.actor_specs.items():
            if name == self.primary_actor or not isinstance(spec, dict):
                continue
            command = self._actor_command(name, i)
            if command.get("visible", spec.get("visible", True)) is False:
                continue
            offset = command.get("offset", spec.get("offset"))
            moving = bool(command.get("move", command.get("walk", spec.get("move", spec.get("walk", False)))))
            if offset is not None:
                if not isinstance(offset, (int, float)):
                    continue
                lead_world = self.trav(t) + self.hip_x
                if moving:
                    actor_world_x = lead_world + float(offset) * self.W
                else:
                    actor_world_x = (self.trav(self.shots[i]["start"]) + self.hip_x
                                     + float(offset) * self.W)
            else:
                # Backward-compatible absolute frame position: anchor it at shot start,
                # so a moving camera cannot make a stationary actor slide in place.
                x = command.get("x", spec.get("x", 0.62))
                if not isinstance(x, (int, float)):
                    continue
                actor_world_x = self.trav(self.shots[i]["start"]) + float(x) * self.W
            actor_x = actor_world_x - self.view_trav(t)
            height = self.height * float(command.get("scale", spec.get("scale", 0.86)))
            ground = self.ground + float(command.get("ground_offset", spec.get("ground_offset", 0.0))) * self.u
            soft_ellipse(cr, actor_x + height * 0.02, ground + 3 * self.u, height * 0.21,
                         height * 0.035, SHADOW, 0.6)
            joints = self.robot(cr, actor_x, ground, self._actor_pose(name, i, lt),
                                alpha=float(command.get("alpha", spec.get("alpha", 1.0))),
                                flip=bool(command.get("flip", spec.get("flip", False))), height=height)
            accent = command.get("accent", spec.get("accent"))
            if accent and joints and "chest" in joints:
                cx, cy = joints["chest"]
                cr.set_source_rgba(*accent, 0.9)
                cr.arc(cx, cy, height * 0.035, 0, 2 * math.pi)
                cr.fill()
            hold = command.get("hold", spec.get("hold"))
            if joints and hold:
                name, hh, *since = hold
                if name in self.props:
                    k = ramp(lt, since[0], since[0] + 0.25) if since else 1.0
                    hx, hy = self.hand(joints)
                    self.props[name].draw(cr, hx + 6 * self.u, hy + hh * self.u * 0.35, hh * self.u, k,
                                          flip=bool(command.get("flip", spec.get("flip", False))))

    def trav(self, t):
        return self.travel[min(len(self.travel) - 1, max(0, int(round(t * FPS))))]

    def climb(self, travel):
        """Height of the stairs under the robot's hip (stations with "climb": up or down)."""
        best = 0.0
        for st in self.stations:
            if not st.get("climb"):
                continue
            left = st["x"] - st["w"] / 2 - travel
            f = (self.hip_x - left) / st["w"]
            if st.get("flip"):
                f = 1 - f
            if 0 <= f <= 1:
                best = max(best, min(1.0, f / 0.86) * st["h"] * 0.93)
        return best

    # ---------- helpers for beats ----------
    def screen_x(self, world_x, t):
        return world_x - self.trav(t)

    def _robot_expression(self, i: int, t: float) -> str:
        """Resolve the robot's visor eye expression from active pose and emotional mood."""
        b = self.beat(i)
        lt = max(0.0, t - self.shots[i]["start"])
        pose_name = str(b.get("pose", "") or "").lower()
        actions = b.get("actions")
        if isinstance(actions, (list, tuple)) and actions:
            acc = float(b.get("walk", 0.0))
            if lt >= acc:
                for act in actions:
                    if isinstance(act, dict):
                        dur = float(act.get("duration", 1.5))
                        pose_name = str(act.get("pose", pose_name) or "").lower()
                        acc += dur
                        if lt < acc:
                            break
        mood = str(b.get("mood", "") or "").lower()
        if (
            pose_name in {
                "heart", "wave", "breathe", "dance", "dance_groove", "celebrate", "jump", "clap", "stretch",
                "mocap_dance", "mocap_leap", "mocap_jump", "mocap_bboy", "mocap_footwork",
            }
            or mood == "warm"
        ):
            return "warm"
        if pose_name in {"think", "reflect", "read", "crouch"}:
            return "think"
        if pose_name in {"shrug", "cross_arms", "shake_head"} or mood == "tension":
            return "tension"
        return "calm"

    def _robot_rim_rgb(self, t: float) -> tuple[float, float, float]:
        """Subtle top-down rim light blending moon-cyan with the active emotional sky tint."""
        base = (0.66, 0.86, 1.0)
        mt = self._mood_tint_at(t)
        if mt is not None and len(mt) == 4 and float(mt[3]) > 0.005:
            w = min(0.55, float(mt[3]) * 2.5)
            return (
                base[0] * (1.0 - w) + float(mt[0]) * w,
                base[1] * (1.0 - w) + float(mt[1]) * w,
                base[2] * (1.0 - w) + float(mt[2]) * w,
            )
        return base

    def _draw_robot_reflection(self, cr, x, ground, q, alpha, height, flip=False):
        """Soft vertical mirror reflection of the robot on the wet night asphalt."""
        if alpha <= 0.02 or self.gltf_actor_frames:
            return
        h = height or self.height
        cr.save()
        cr.push_group()
        cr.save()
        cr.translate(x, ground)
        cr.scale(-1.0 if flip else 1.0, -0.40)
        cr.translate(-x, -ground)
        self.walker.draw(cr, x, ground, q, h, alpha * 0.72, show_eye=False)
        cr.restore()
        pat = cr.pop_group()
        mask = cairo.LinearGradient(0, ground, 0, ground + h * 0.42)
        mask.add_color_stop_rgba(0.0, 1, 1, 1, 0.24 * alpha)
        mask.add_color_stop_rgba(0.45, 1, 1, 1, 0.09 * alpha)
        mask.add_color_stop_rgba(1.0, 1, 1, 1, 0.0)
        cr.set_source(pat)
        cr.mask(mask)
        cr.restore()

    def _draw_cinema_vignette(self, cr, i: int) -> None:
        """Restrained cinema edge vignette that deepens slightly on tension/warm emotional peaks."""
        if not getattr(self.ep, "CINEMA_VIGNETTE", True):
            return
        mood = str(self.beat(i).get("mood", "") or "").lower()
        edge_a = 0.25 if mood in {"tension", "warm"} else 0.16
        cx, cy = self.W * 0.5, self.H * 0.48
        r_in = max(self.W, self.H) * 0.44
        r_out = max(self.W, self.H) * 0.86
        vg = cairo.RadialGradient(cx, cy, r_in, cx, cy, r_out)
        vg.add_color_stop_rgba(0.0, 0.01, 0.015, 0.04, 0.0)
        vg.add_color_stop_rgba(0.65, 0.01, 0.015, 0.04, edge_a * 0.42)
        vg.add_color_stop_rgba(1.0, 0.01, 0.015, 0.04, edge_a)
        cr.set_source(vg)
        cr.rectangle(0, 0, self.W, self.H)
        cr.fill()

    def robot(self, cr, x, ground, q, alpha=1.0, flip=False, height=None, chest=1.0, t=None,
              expression: str = "calm", rim_rgb: tuple[float, float, float] | None = None):
        """Draw a robot (also the extra ones); returns joints in screen space and its chest-core position."""
        h = height or self.height
        if self.gltf_actor_frames and t is not None:
            frame = self.gltf_actor_frames[int(max(0.0, t) * self.gltf_actor_fps) % len(self.gltf_actor_frames)]
            iw, ih = frame.get_width(), frame.get_height()
            scale = h / max(1, ih)
            cr.save()
            cr.translate(x - iw * scale * 0.5, ground - ih * scale)
            cr.scale(scale, scale)
            cr.set_source_surface(frame, 0, 0)
            cr.paint_with_alpha(alpha)
            cr.restore()
            J = {
                "hip": (x, ground - h * 0.46),
                "neck": (x, ground - h * 0.84),
                "arm_f": [(x - h * 0.14, ground - h * 0.68),
                           (x - h * 0.22, ground - h * 0.52),
                           (x - h * 0.28, ground - h * 0.40)],
                "arm_b": [(x + h * 0.14, ground - h * 0.68),
                           (x + h * 0.22, ground - h * 0.52),
                           (x + h * 0.28, ground - h * 0.40)],
            }
            J["chest"] = self.chest(J, h)
            return J
        if flip:
            cr.save()
            cr.translate(2 * x, 0)
            cr.scale(-1, 1)
        J = self.walker.draw(
            cr, x, ground, q, h, alpha,
            t=0.0 if t is None else float(t),
            expression=expression,
            rim_rgb=rim_rgb,
        )
        c = self.chest(J, h)
        if chest < 1:          # the chest core dims: a dark disc over it
            cr.arc(c[0], c[1], h * 0.03, 0, 2 * math.pi)
            cr.set_source_rgba(0.04, 0.05, 0.08, (1 - chest) * alpha)
            cr.fill()
        if flip:
            cr.restore()
            mirror = lambda p: (2 * x - p[0], p[1])
            J = {k: (mirror(v) if isinstance(v, tuple) else [mirror(p) for p in v] if isinstance(v, list) else v)
                 for k, v in J.items()}
            c = mirror(c)
        J["chest"] = c
        return J

    def chest(self, J, h):
        neck, hip = J["neck"], J["hip"]
        return (neck[0] + (hip[0] - neck[0]) * 0.22 + h * 0.035, neck[1] + (hip[1] - neck[1]) * 0.22)

    def hand(self, J):
        sh, el, wr = J["arm_f"]
        d = (wr[0] - el[0], wr[1] - el[1])
        n = math.hypot(*d) or 1
        k = self.walker.hand * self.walker.scale_for(self.height) * 0.6
        return wr[0] + d[0] / n * k, wr[1] + d[1] / n * k

    # ---------- a frame ----------
    def draw(self, cr, t, lang=None):
        i = self.shot_at(t)
        s = self.shots[i]
        lt = t - s["start"]
        b = self.beat(i)
        travel = self.three3d_actor.world_travel_at(t) if self.three3d_actor is not None else self.view_trav(t)
        rx = self.robot_x(t)
        cam = self.camera(t)
        angle, ak = self.angle_mix(t)
        cr.save()                                 # low / high angle: the whole scene tilts (not the subtitles)
        cr.translate(0, self.tilt(t))
        mode = self.background_modes.get(s.get("id"), "default")
        artifact_focus = self._is_artifact_focus(int(s.get("id", i + 1)))
        # Keep world background camera synchronized with the foreground subject
        # so hills, sky, props and robot footing remain locked to the horizon.
        world_cam = self.world_camera(cam)
        self.world.draw(
            cr,
            travel,
            t,
            world_cam,
            mode="default" if artifact_focus else mode,
            mood_tint=self._mood_tint_at(t),
        )
        cr.save()                                 # the camera moves the props, the robot and what it does ...
        z, ax, ay = cam
        cr.translate(ax, ay)
        cr.scale(z, z)
        for st in self.stations:
            if not self.show_station(st["name"], st.get("i")):
                continue
            x = st["x"] - travel
            windows = st.get("windows")
            active_window = None
            if windows:
                for w0, w1 in windows:
                    if t >= w0 and (w1 is None or t <= w1):
                        active_window = (w0, w1)
                        break
            visible = ((active_window is not None) if windows else
                       (st["t_in"] - 0.01 <= t <= st["t_out"]))
            if -self.W * 0.6 < x < self.W * 1.6 and visible:
                if active_window is not None:
                    w0, w1 = active_window
                    a = st.get("alpha", 1.0) * ramp(t, w0 - 0.01, w0 + 0.25)
                    if w1 is not None:
                        a *= 1 - ramp(t, w1 - 0.25, w1)
                else:
                    a = st.get("alpha", 1.0) * ramp(t, st["t_in"] - 0.01, st["t_in"] + 0.7) * (1 - ramp(t, st["t_out"] - 0.9, st["t_out"]))
                if st["i"] == 0 and "in_at" not in st and not windows:
                    a = st.get("alpha", 1.0) * (1 - ramp(t, st["t_out"] - 0.9, st["t_out"]))   # there from the first frame
                if "taken" in st:                 # picked up by the robot that many seconds into its shot
                    a *= 1 - ramp(t, st["t_in"] + st["taken"], st["t_in"] + st["taken"] + 0.25)
                dim = st["dim"](t, self) if callable(st.get("dim")) else st.get("dim", 0.0)
                base = self.ground + st.get("sink", 0) * self.u
                h = st["h"] * (0.35 + 0.65 * smooth(ramp(t, st["t_in"] + 0.6, st["t_in"] + 3.5))) if st.get("grow") else st["h"]
                sp = self.props[st["name"]]
                if st.get("glow"):                # a prop that gives light: a halo and a pool of it on the ground
                    col = st["glow"] if isinstance(st["glow"], tuple) else WARM_LIGHT
                    f = (0.82 + 0.18 * math.sin(t * 9.0 + x * 0.01) * math.sin(t * 5.3)) if st.get("flicker") else 1.0
                    k = a * f * (1 - dim)
                    soft_ellipse(cr, x, base - h * 0.45, h * 1.1, h * 1.1, col, 0.30 * k)
                    soft_ellipse(cr, x, base + 10 * self.u, h * 1.9, h * 0.26, col, 0.48 * k)
                w = h * sp.w / sp.h                    # soft contact shadow, so it stands on the ground
                soft_ellipse(cr, x, base + 3 * self.u, w * 0.55, max(5 * self.u, w * 0.06), SHADOW, 0.55 * a)
                if st.get("sway"):                # trees and plants: a gentle wind, the base stays put
                    cr.save()
                    cr.translate(x, base)
                    cr.rotate(0.035 * math.sin(t * 1.3 + x * 0.002) + 0.012 * math.sin(t * 2.9 + 1.0))
                    cr.translate(-x, -base)
                sp.draw(cr, x, base, h, a, dim, st.get("flip", False))
                self._draw_prop_info(cr, st, x, base, h, a, t)
                if st.get("sway"):
                    cr.restore()
                if st.get("smoke"):               # smoke or steam rising from it and drifting away
                    self._smoke(cr, x, base - h * (st["smoke"] if not isinstance(st["smoke"], bool) else 0.85), h, t,
                                a * (1 - 0.6 * dim))
        if not artifact_focus:
            self._draw_extra_actors(cr, t, i, travel)
        ctx = {"i": i, "t": t, "lt": lt, "dur": s["end"] - s["start"], "walk": b.get("walk", 0.0),
               "voice": s["voice_end"] - s["start"], "lang": self.lang}
        q = self.pose(t)
        front = b.get("front")
        pre = b.get("before")
        if pre:
            pre(self, cr, ctx)
        extra = {}
        fx = b.get("fx")
        if fx and b.get("fx_behind") and not artifact_focus:
            extra = fx(self, cr, ctx) or {}
        q_jump = max(0.0, float(q.get("jump", 0.0))) * self.height
        q_draw = {**q, "jump": 0.0} if q_jump > 0.0 else q
        robot_flip = bool(b.get("flip", False) or q.get("flip", False))
        lift = extra.get("lift", 0.0) + self.climb(self.trav(t)) + q_jump
        if "settle" in b:                 # comes back down from where the last shot left it
            lift += b["settle"] * self.height * (1 - smooth(ramp(lt, 0.0, 0.8)))
        if self.three3d_actor is not None:
            J = None
        else:
            shade = max(0.0, 1 - lift / (self.height * 0.6))     # the robot's own shadow, fainter when it is lifted
            soft_ellipse(cr, rx + self.height * 0.02, self.ground + 3 * self.u, self.height * (0.14 + 0.07 * shade),
                         self.height * 0.035, SHADOW, 0.8 * shade)
            if front is not None and lt >= front[0] and not artifact_focus:
                self._front(cr, ctx, front)
                J = None
            else:                                     # the side view, dissolving into another angle when there is one
                if not artifact_focus and ak < 1 and shade > 0.15:
                    self._draw_robot_reflection(
                        cr, rx, self.ground + lift * 0.22, q_draw, (1 - ak) * shade, self.height, flip=robot_flip,
                    )
                J = (
                    self.robot(
                        cr, rx, self.ground - lift, q_draw, alpha=1 - ak, flip=robot_flip,
                        chest=extra.get("chest", 1.0), t=t,
                        expression=self._robot_expression(i, t),
                        rim_rgb=self._robot_rim_rgb(t),
                    )
                    if not artifact_focus and ak < 1
                    else None
                )
                if not artifact_focus and angle and angle != "over_shoulder" and ak > 0:
                    self.angles.stand(cr, angle, rx, self.ground - lift, self.height * ANGLE_SCALE[angle], t, ak)
                if ak > 0:
                    J = None
        ctx["J"] = J
        if J is not None and b.get("hold"):      # the robot holds a prop: hold=(prop, height in design px[, from s])
            name, hh, *since = b["hold"]
            k = ramp(lt, since[0], since[0] + 0.25) if since else 1.0
            hx, hy = self.hand(J)
            self.props[name].draw(cr, hx + 6 * self.u, hy + hh * self.u * 0.35, hh * self.u, k)
        if fx and not b.get("fx_behind") and not artifact_focus:
            fx(self, cr, ctx)
        cr.restore()                              # ... but not the subtitles and quotes: they stay put
        cr.restore()                              # (the tilt)
        if self.three3d_actor is not None and not artifact_focus:
            self.three3d_actor.draw(cr, t, alpha=1.0, W=self.W, H=self.H)
        # Manim is the only explanatory overlay renderer.  If a shot has no
        # Manim asset, its meaning is carried by the robot, props and native
        # motion rather than by a second diagram system.
        self._draw_manim_diagram(cr, int(s.get("id", i + 1)), lt, t)
        self._draw_broll(cr, int(s.get("id", i + 1)), lt)
        if angle == "over_shoulder" and ak > 0:    # the robot is the camera's shoulder, in front, below
            # its drawing is cut by its own left and bottom edges: put those beyond the frame's edges
            # (portrait: smaller and further off the left edge, so the place still fills most of the frame)
            self.angles.over_shoulder(cr, self.W, self.H, self.H + 8 * self.u, self.H * (0.46 if self.portrait else 0.62),
                                      t, ak, shift=-self.W * (0.12 if self.portrait else 0.0))
        if b.get("drift"):                       # leaves or paper drifting across a still shot, near the lens
            self._drift(cr, b["drift"], lt, t)
        if not getattr(self, "qa_full_stage", False):
            self._foreground(cr, t)
            self._draw_cinema_vignette(cr, i)
        self._words(cr, i, t)
        # Closing 0.65s cinema midnight fade-out (smooth finish instead of hard cut; opt-out via CLOSING_FADE=False)
        if getattr(self.ep, "CLOSING_FADE", True):
            dur = float(self.tl.get("duration", 0.0))
            fade_dur = 0.65
            if dur >= 4.0 and t > dur - fade_dur:
                fk = ramp(t, dur - fade_dur, dur)
                cr.set_source_rgba(0.015, 0.024, 0.055, 0.88 * (fk ** 1.6))
                cr.rectangle(0, 0, self.W, self.H)
                cr.fill()

    def _sky_overlay_cover_window(self) -> tuple[float, float]:
        """Return (fade_in_start_s, fade_in_dur_s) so the opening cover card stays unobstructed."""
        cover = self.tl.get("cover") or {}
        if not self.show_cover or not cover.get("title") or not self.shots:
            return 0.0, 0.0
        cover_end = float(self.shots[0]["start"]) + float(narration.LEAD_IN)
        fade_dur = 0.45
        fade_start = max(0.0, cover_end - fade_dur)
        return fade_start, fade_dur

    def _sky_overlay_rect(self):
        spec = self.sky_overlay
        if not spec:
            return None
        _, ref_w, ref_h = FORMATS.get(self.lang, ("portrait", 1080, 1920))
        sx = self.W / max(1, ref_w)
        sy = self.H / max(1, ref_h)
        raw_x, raw_y = spec["x"], spec["y"]
        x = raw_x * self.W if 0.0 <= raw_x <= 1.0 else raw_x * sx
        y = raw_y * self.H if 0.0 <= raw_y <= 1.0 else raw_y * sy
        w = spec["width"] * sx if spec.get("width") is not None else None
        h = spec["height"] * sy if spec.get("height") is not None else None
        return x, y, w, h, sx, sy

    def _draw_manim_diagram(self, cr, shot_id, lt, t=None):
        if self.sky_overlay:
            if not self.render_sky_overlay_in_cairo:
                return
            abs_t = (0.0 if t is None else float(t)) + self.sky_overlay_time_offset
            fade_start, fade_dur = self._sky_overlay_cover_window()
            cover_k = ramp(abs_t, fade_start, fade_start + fade_dur) if fade_dur > 0.0 else 1.0
            if cover_k <= 0.001:
                return
            ts = abs_t + float(self.sky_overlay.get("start_offset", 0.0))
            key = round(max(0.0, ts), 2)
            surf = self._sky_overlay_frame_cache.get(key)
            if surf is None:
                png_bytes = extract_overlay_frame(self.sky_overlay["video"], key)
                if not png_bytes:
                    return
                try:
                    surf = cairo.ImageSurface.create_from_png(io.BytesIO(png_bytes))
                except (OSError, cairo.Error):
                    return
                self._sky_overlay_frame_cache[key] = surf
            iw, ih = surf.get_width(), surf.get_height()
            x, y, w, h, sx, sy = self._sky_overlay_rect()
            scale_x = (w / max(1, iw)) if w is not None else sx
            scale_y = (h / max(1, ih)) if h is not None else sy
            cr.save()
            cr.translate(x, y)
            cr.scale(scale_x, scale_y)
            cr.set_source_surface(surf, 0, 0)
            cr.paint_with_alpha(float(self.sky_overlay.get("alpha", 1.0)) * cover_k)
            cr.restore()
            return
        frames = self.manim_diagrams.get(shot_id)
        if not frames:
            return
        frame = frames[min(len(frames) - 1, max(0, int(lt * self.manim_fps)))]
        iw, ih = frame.get_width(), frame.get_height()
        max_w, max_h = self.W * 0.88, self.H * 0.27
        scale = min(max_w / max(1, iw), max_h / max(1, ih))
        dw, dh = iw * scale, ih * scale
        x, y = (self.W - dw) * 0.5, self.H * 0.11
        cr.save()
        cr.translate(x, y)
        cr.scale(scale, scale)
        cr.set_source_surface(frame, 0, 0)
        cr.paint_with_alpha(0.96)
        cr.restore()

    def _draw_broll(self, cr, shot_id, lt):
        spec = self.broll.get(shot_id)
        if not spec or not spec.get("frames"):
            return
        paths = spec["frames"]
        frame = cairo.ImageSurface.create_from_png(paths[min(len(paths) - 1, max(0, int(lt * spec["fps"])))])
        iw, ih = frame.get_width(), frame.get_height()
        width = float(spec.get("width", 420)) * self.u
        scale = width / max(1, iw)
        height = ih * scale
        x = float(spec.get("x", 0.55)) * self.W
        y = float(spec.get("y", 0.12)) * self.H
        cr.save()
        cr.translate(x, y)
        cr.scale(scale, scale)
        cr.set_source_surface(frame, 0, 0)
        cr.paint_with_alpha(float(spec.get("alpha", 0.96)))
        cr.restore()

    # ---------- foreground and things drifting by ----------
    def _plan_foreground(self):
        """Blurred grass right in front of the lens, passing during the longer walks only.  Each clump is a thing
        beside the road: it is just outside the right edge when the walk starts and has gone past the left edge
        by the time the robot stops, so it only ever comes in and goes out at the edges -- never fades, never
        stays in frame.  Its nearness (how fast it passes) is chosen to cross the whole frame within the walk;
        a walk too short for that gets none (it would whip past), and only every other long walk has one."""
        self.fg_passes = []
        if self.fg is None:
            return
        cw = self.fg.get_width()
        long_walks = 0
        for i, s in enumerate(self.shots):
            b = self.beat(i)
            w = min(b.get("walk", 0.0), s["end"] - s["start"])
            if w <= 0 or b.get("enter"):
                continue
            t0, t1 = s["start"], s["start"] + w
            dv = self.view_trav(t1) - self.view_trav(t0)
            if dv < FG_MIN_WALK * self.W:
                continue
            long_walks += 1
            if long_walks % 2 == 1:
                self.fg_passes.append((t0, self.view_trav(t0), (self.W + cw) / dv))

    def foreground_clumps(self, t):
        """[(left x, width)] of the foreground clumps in frame at t."""
        cw, out, v = self.fg.get_width() if self.fg is not None else 0, [], self.view_trav(t)
        for t0, v0, near in self.fg_passes:
            x = self.W - (v - v0) * near
            if -cw < x < self.W:
                out.append((x, cw))
        return out

    def foreground_cover(self, t):
        return 1.0 if self.foreground_clumps(t) else 0.0

    def _foreground(self, cr, t):
        for x, _ in self.foreground_clumps(t):
            cr.set_source_surface(self.fg, x, self.H - self.fg.get_height())
            cr.paint_with_alpha(0.95)

    def _drift(self, cr, kind, lt, t):
        """A few leaves (or sheets of paper) blown across the frame from right to left, turning as they go."""
        u = self.u
        for k in range(4):
            f = (lt * 0.16 + k * 0.29) % 1.25
            x = self.W * (1.1 - f)
            y = self.H * (0.24 + 0.09 * k) + 40 * u * math.sin(lt * 1.3 + k * 2) + f * 60 * u
            spin = lt * (1.6 + 0.4 * k) + k
            cr.save()
            cr.translate(x, y)
            cr.rotate(spin)
            if kind == "paper":
                cr.scale(max(0.15, abs(math.cos(spin * 0.7))), 1)
                cr.rectangle(-30 * u, -40 * u, 60 * u, 80 * u)
                cr.set_source_rgba(0.95, 0.94, 0.9, 0.9)
                cr.fill()
            else:
                cr.scale(1, 0.45)
                cr.arc(0, 0, 20 * u, 0, 2 * math.pi)
                cr.set_source_rgba(*LEAF_COLOURS[k % len(LEAF_COLOURS)], 0.92)
                cr.fill()
            cr.restore()

    def _smoke(self, cr, x, top, h, t, a):
        """Soft puffs rising from (x, top), growing and fading as they drift up and to the right."""
        for k in range(10):
            ph = (t * 0.35 + k / 10) % 1.0
            px = x + math.sin(ph * 3 + k) * h * 0.12 + ph * h * 0.25
            py = top - ph * h * 1.5
            r = h * (0.07 + 0.14 * ph)
            soft_ellipse(cr, px, py, r, r, SMOKE, 0.22 * a * math.sin(math.pi * ph))

    def _front(self, cr, ctx, front):
        """Turn to the viewer: a hard cut with a short white flash, then the front drawings cross-fading (only the
        arm changes between them)."""
        at, fades = front
        lt = ctx["lt"]
        j0 = self.walker.solve(STAND)
        s = self.walker.scale_for(self.height)
        fp = self.walker.p["foot"]
        foot_mid = (j0["leg_f"][-1][0] + j0["leg_b"][-1][0]) / 2
        x = self.hip_x + (foot_mid + (sum(px for px, _ in fp.sole) / 2 - fp.top[0])) * s
        starts = [at] + list(fades)
        for k, t0 in enumerate(starts):
            a = 1.0 if k == 0 else smooth(ramp(lt, t0, t0 + 0.3))
            if k + 1 < len(starts) and lt >= starts[k + 1] + 0.3:
                continue
            if a > 0:
                self.front.draw(cr, k, x, self.ground, a)
        flash = 1 - min(1.0, abs(lt - at) / (1.5 / FPS))
        if flash > 0:
            orb(cr, x, self.ground - self.height * 0.5, self.height * 0.35, flash)


def _mix(p, q, k):
    return tuple(x + (y - x) * k for x, y in zip(p, q))


def _part(z0, z1, room):
    """How far from camera z0 toward z1 one may go so the zoom changes by exactly exp(room)."""
    target = z0 * math.exp(room if z1 > z0 else -room)
    return (target - z0) / (z1 - z0)


def _foreground(W, H, u):
    """A clump of tall grass, dark and out of focus (drawn small and scaled up, which blurs it)."""
    k = 6                                                     # drawn at 1/6 size
    w, h = int(W * 0.42 / k), int((H * (1 - HORIZON) + H * 0.15) / k)   # rises well above the road line
    small = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    sc = cairo.Context(small)
    rnd = random.Random(23)
    for _ in range(26):
        bx = rnd.uniform(0.1, 0.9) * w
        top = rnd.uniform(0.0, 0.5) * h
        lean = rnd.uniform(-0.25, 0.25) * w
        half = rnd.uniform(0.02, 0.05) * w
        sc.move_to(bx - half, h)
        sc.curve_to(bx - half, h * 0.6, bx + lean * 0.5, top + h * 0.2, bx + lean, top)
        sc.curve_to(bx + lean * 0.5 + half, top + h * 0.25, bx + half, h * 0.6, bx + half, h)
        sc.close_path()
        sc.set_source_rgba(0.03, 0.08, 0.05, 1.0)
        sc.fill_preserve()
        sc.set_line_width(0.6)                                # a faint moonlit rim on each blade
        sc.set_source_rgba(0.45, 0.55, 0.65, 0.35)
        sc.stroke()
    big = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * k, h * k)
    bc = cairo.Context(big)
    bc.scale(k, k)
    bc.set_source_surface(small, 0, 0)
    bc.get_source().set_filter(cairo.FILTER_BILINEAR)
    bc.paint()
    return big


def load_beats(folder: Path) -> dict:
    spec = importlib.util.spec_from_file_location("beats", folder / "robot2/beats.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def normalize_timeline(timeline: dict) -> dict:
    """Keep subtitle/voice markers inside the actual episode duration.

    Sentence-level narration can carry a small trailing pause beyond the
    episode cut.  Robot must not show a subtitle after the audio stream ends.
    """
    tl = copy.deepcopy(timeline)
    duration = float(tl.get("duration", 0.0))
    for shot in tl.get("shots", []):
        cleaned = []
        for sub in shot.get("subs", []):
            start = max(0.0, min(float(sub.get("start", 0.0)), duration))
            end = max(start, min(float(sub.get("end", start)), duration))
            if end > start:
                sub["start"], sub["end"] = round(start, 3), round(end, 3)
                cleaned.append(sub)
        shot["subs"] = cleaned
        last_sub = max((s["end"] for s in cleaned), default=float(shot.get("start", 0.0)))
        shot["voice_end"] = round(min(duration, max(float(shot.get("voice_end", 0.0)), last_sub)), 3)
    return tl


def clip_timeline(timeline: dict, start: float, end: float) -> dict:
    """Return a time-shifted local clip without changing the source timeline."""
    start = max(0.0, float(start))
    end = min(float(timeline.get("duration", end)), float(end))
    if end <= start:
        raise ValueError("clip end must be greater than clip start")
    out = copy.deepcopy(timeline)
    shots = []
    for shot in out.get("shots", []):
        old_start, old_end = float(shot.get("start", 0.0)), float(shot.get("end", 0.0))
        if old_end <= start or old_start >= end:
            continue
        shot["start"] = max(0.0, old_start - start)
        shot["end"] = min(end - start, old_end - start)
        shot["voice_end"] = min(shot["end"], max(0.0, float(shot.get("voice_end", old_end)) - start))
        subs = []
        for sub in shot.get("subs", []):
            sub_start = max(0.0, float(sub.get("start", 0.0)) - start)
            sub_end = min(end - start, float(sub.get("end", 0.0)) - start)
            if sub_end > sub_start:
                sub["start"], sub["end"] = round(sub_start, 3), round(sub_end, 3)
                subs.append(sub)
        if shot.get("subs") and not subs:
            shot["_clipped_subtitle_gap"] = True
        shot["subs"] = subs
        shots.append(shot)
    out["shots"] = shots
    out["duration"] = round(end - start, 3)
    out["voice_offset"] = timeline.get("voice_offset", 0) + start
    return out


def _render_part(args):
    three3d_cache_dir = None
    three3d_fps = FPS
    if len(args) >= 15:
        (folder, tl, W, H, lang, fps, first, last, out, world, svg_diagrams,
         director_plan_path, director_dispatch, three3d_cache_dir, three3d_fps) = args[:15]
    else:
        folder, tl, W, H, lang, fps, first, last, out, world, svg_diagrams, director_plan_path, director_dispatch = args
    actor = (
        Three3DActor(Path(three3d_cache_dir), fps=int(three3d_fps), width=W, height=H)
        if three3d_cache_dir
        else None
    )
    film = Film(Path(folder), tl, W, H, load_beats(Path(folder)), lang, world, svg_diagrams,
                Path(director_plan_path) if director_plan_path else None, director_dispatch,
                render_sky_overlay_in_cairo=False, three3d_actor=actor)
    preset = os.environ.get("ROBOT_X264_PRESET", "fast")
    ff = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
        "-r", str(fps), "-i", "-", "-vf", BT709_VF,
        "-c:v", "libx264", "-profile:v", "high", "-preset", preset, "-tune", "animation",
        "-crf", "18", "-pix_fmt", "yuv420p", *BT709_FFMPEG_FLAGS, "-movflags", "+faststart", out,
    ], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    for f in range(first, last):
        film.draw(cairo.Context(surf), f / fps)
        surf.flush()
        ff.stdin.write(surf.get_data())
    ff.stdin.close()
    assert ff.wait() == 0
    return out


def layout_samples(film):
    """Preview the opening crossfade and settled views at act or camera changes."""
    samples = [("cover", 0.0)]
    cover_start, cover_fade = film._sky_overlay_cover_window()
    if cover_fade:
        samples.append(("cover fade", cover_start + cover_fade * 0.5))
    previous = (None, None)
    for i, shot in enumerate(film.shots):
        new = (shot.get("act"), film.beat(i).get("angle"))
        if i == 0 or new != previous:
            offset = min(max(ANGLE_FADE, 0.15), (shot["end"] - shot["start"]) * 0.85)
            t = shot["start"] + offset
            if i == 0:
                t = min(shot["end"] - 0.001, max(t, cover_start + cover_fade + 0.65))
            samples.append((f"{shot['id']} / {t:.2f}s", t))
        previous = new
    return samples


def sky_layout_warnings(film, samples) -> list[str]:
    rect = film._sky_overlay_rect()
    if rect is None or not isinstance(film.world, World) or film.world.minimal:
        return []
    x, y, width, height, _, _ = rect
    if width is None or height is None:
        return []
    fade_start, fade_duration = film._sky_overlay_cover_window()
    mx, my, radius = film.world.moon_disc()
    warnings = []
    for label, timestamp in samples:
        if timestamp < fade_start + fade_duration:
            continue
        zoom, tx, ty = layer_camera(film.world_camera(film.camera(timestamp)), 0.1)
        moon_x = mx * zoom + tx
        moon_y = my * zoom + ty + film.tilt(timestamp)
        distance = math.hypot(max(x - moon_x, 0, moon_x - x - width),
                              max(y - moon_y, 0, moon_y - y - height))
        if distance < radius * zoom:
            warnings.append(f"{label} 的月亮与 Manim 图解区域重叠")
    return warnings


def sheet(film, out, cols=6, at=0.7, *, samples=None):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    label_offset = film.W // 8 if samples is not None else 24
    if samples is None:
        samples = [(str(s["id"]), s["start"] + (s["end"] - s["start"]) * at) for s in film.shots]
    tw, th = film.W // 4, film.H // 4
    big = cairo.ImageSurface(cairo.FORMAT_ARGB32, tw * cols, th * math.ceil(len(samples) / cols))
    sc = cairo.Context(big)
    frame = cairo.ImageSurface(cairo.FORMAT_ARGB32, film.W, film.H)
    for n, (label, timestamp) in enumerate(samples):
        film.draw(cairo.Context(frame), timestamp)
        sc.save()
        sc.translate((n % cols) * tw, (n // cols) * th)
        sc.scale(0.25, 0.25)
        sc.set_source_surface(frame, 0, 0)
        sc.paint()
        sc.restore()
        text(sc, label, 26, (n % cols) * tw + label_offset, (n // cols) * th + 24, GOLD)
    big.write_to_png(str(out))


def _has_active_sub(film, timestamp: float) -> bool:
    for shot in film.shots:
        for sub in shot.get("subs") or []:
            if sub["start"] <= timestamp <= sub["end"]:
                return True
    return False


def _pick_sub_time(film, start: float, end: float, target: float) -> float:
    """Snap ``target`` slightly toward an active subtitle inside ``[start, end]`` if one exists."""
    if _has_active_sub(film, target):
        return target
    best_t = target
    best_dist = float("inf")
    for shot in film.shots:
        if shot["end"] < start or shot["start"] > end:
            continue
        for sub in shot.get("subs") or []:
            mid = 0.5 * (sub["start"] + sub["end"])
            if start <= mid <= end:
                dist = abs(mid - target)
                if dist < best_dist:
                    best_dist = dist
                    best_t = mid
    return best_t


def qa_preflight_samples(film, max_samples: int = 8) -> list[tuple[str, str, float]]:
    """Select 6-8 high-signal timestamps: cover, cover crossfade, per-act peaks, and closing fade."""
    duration = float(film.tl.get("duration") or (film.shots[-1]["end"] if film.shots else 1.0))
    samples: list[tuple[str, str, float]] = []

    t_cover = min(0.25, max(0.0, duration * 0.5))
    samples.append(("01_cover", f"cover / {t_cover:.2f}s", t_cover))

    fade_start, fade_dur = film._sky_overlay_cover_window()
    if fade_dur > 0.0 and fade_start + fade_dur < duration:
        t_fade = min(duration - 0.1, fade_start + fade_dur * 0.55)
        samples.append(("02_cover_fade", f"cover_fade / {t_fade:.2f}s", t_fade))

    # Group contiguous shots by act/mood or fallback to individual shots
    acts: list[tuple[str, float, float]] = []
    beats_acts = getattr(film.ep, "ACTS", None)
    if isinstance(beats_acts, (list, tuple)) and beats_acts:
        for idx, act in enumerate(beats_acts, 1):
            if isinstance(act, dict):
                a_start = float(act.get("start", 0.0))
                a_end = float(act.get("end", duration))
                a_name = str(act.get("name") or act.get("id") or f"act{idx}")
                acts.append((a_name, a_start, a_end))
    if not acts:
        # Partition post-cover timeline into up to 5 evenly-spaced act windows
        post_start = min(duration - 0.2, fade_start + fade_dur + 0.4)
        post_end = max(post_start + 0.2, duration - 0.7)
        n_windows = min(max(1, len(film.shots)), max(1, max_samples - len(samples) - 1))
        step = (post_end - post_start) / n_windows
        for k in range(n_windows):
            w0 = post_start + k * step
            w1 = post_start + (k + 1) * step
            acts.append((f"act{k + 1}", w0, w1))

    body_budget = max(1, max_samples - len(samples) - 1)
    if len(acts) > body_budget:
        idxs = [int(round(k * (len(acts) - 1) / max(1, body_budget - 1))) for k in range(body_budget)]
        acts = [acts[i] for i in dict.fromkeys(idxs)]

    for a_name, w0, w1 in acts:
        raw_t = min(max(0.0, w0 + (w1 - w0) * 0.62), max(0.0, duration - 0.5))
        t = _pick_sub_time(film, w0, min(w1, max(w0, duration - 0.45)), raw_t)
        slug = f"{len(samples) + 1:02d}_{a_name.lower().replace(' ', '_')[:18]}"
        samples.append((slug, f"{a_name} / {t:.2f}s", t))

    t_end = max(0.0, duration - 0.18)
    samples.append((f"{len(samples) + 1:02d}_ending", f"ending / {t_end:.2f}s", t_end))
    return samples


def _edge_bright_rows(surface: cairo.ImageSurface, y0: int, y1: int, edge_px: int,
                      *, min_r: int = 210, min_g: int = 190, min_b: int = 120) -> tuple[int, int]:
    """Count distinct vertical rows with bright text-like pixels touching left/right edges."""
    w, h = surface.get_width(), surface.get_height()
    y0 = max(0, min(h, int(y0)))
    y1 = max(y0, min(h, int(y1)))
    if y1 <= y0 or edge_px <= 0:
        return 0, 0
    arr = np.frombuffer(surface.get_data(), dtype=np.uint8).reshape((h, w, 4))
    # Cairo ARGB32 on little-endian stores bytes as B, G, R, A
    band = arr[y0:y1]
    bright = (band[:, :, 2] >= min_r) & (band[:, :, 1] >= min_g) & (band[:, :, 0] >= min_b)
    left_rows = int(bright[:, :edge_px].any(axis=1).sum())
    right_rows = int(bright[:, max(0, w - edge_px):].any(axis=1).sum())
    return left_rows, right_rows


def check_film_continuity(film, *, sample_fps: float = 10.0) -> dict:
    """Scan timeline, robot visibility/position, camera stability, and sky-overlay duration.

    Inspired by papercraft's ``checkContinuity()``: catches invisible-robot regressions,
    non-finite coordinates, single-step teleports, and truncated Manim sky overlays in <0.5s
    before committing to a multi-minute 30fps render.
    """
    errors: list[dict] = []
    warnings: list[dict] = []
    if not hasattr(film, "W") or not hasattr(film, "H") or not hasattr(film, "tl"):
        return {"ok": True, "errors": errors, "warnings": warnings, "samples": 0}
    W, H = float(film.W), float(film.H)
    shots = list(film.shots or [])
    duration = float(film.tl.get("duration") or (shots[-1]["end"] if shots else 0.0))

    # 1. Shot timeline monotonicity
    prev_end = -1e-6
    for shot in shots:
        sid = int(shot.get("id", 0))
        st, en = float(shot.get("start", 0.0)), float(shot.get("end", 0.0))
        if en <= st:
            errors.append({
                "code": "TIMELINE_NON_MONOTONIC",
                "frame": f"shot_{sid}",
                "message": f"镜头 {sid} 时长非法（start={st:.3f}s >= end={en:.3f}s）",
            })
        elif st < prev_end - 0.05:
            warnings.append({
                "code": "TIMELINE_OVERLAP",
                "frame": f"shot_{sid}",
                "message": f"镜头 {sid} 起点 {st:.3f}s 早于上一镜终点 {prev_end:.3f}s",
            })
        prev_end = max(prev_end, en)

    # 2. Per-shot robot visibility guard (catch unexpected artifact_focus disappearance)
    for idx, shot in enumerate(shots):
        sid = int(shot.get("id", idx + 1))
        if film._is_artifact_focus(sid):
            # Only warn if legacy artifact_focus is intentionally active without sky_overlay
            if film.sky_overlay and not film.svg_diagrams:
                errors.append({
                    "code": "ROBOT_DISAPPEAR",
                    "frame": f"shot_{sid}",
                    "message": f"镜头 {sid} 在天空舞台模式下被 artifact_focus 隐藏了机器人",
                })

    # 3. Frame-stepped robot_x, camera, and tilt continuity
    dt = 1.0 / max(1.0, float(sample_fps))
    n_steps = max(1, int(math.ceil(max(0.0, duration) / dt)))
    steady_camera = bool(getattr(film.ep, "STEADY_CAMERA", True))
    prev_rx: float | None = None
    prev_cam: tuple[float, float, float] | None = None
    prev_tilt: float | None = None
    rx_jump_flagged = False
    cam_jump_flagged = False
    offscreen_flagged = False

    for step_idx in range(n_steps + 1):
        t = min(duration, step_idx * dt)
        rx = float(film.robot_x(t))
        cam = film.camera(t)
        tilt_v = float(film.tilt(t))
        if not (math.isfinite(rx) and all(math.isfinite(float(c)) for c in cam) and math.isfinite(tilt_v)):
            errors.append({
                "code": "CONTINUITY_NAN",
                "frame": f"t={t:.2f}s",
                "message": f"t={t:.2f}s 出现非有限坐标（rx={rx}, cam={cam}, tilt={tilt_v}）",
            })
            break
        # Check robot stays inside frame bounds (except brief opening walk-in t < 0.8s)
        if not offscreen_flagged and t >= 0.8 and (rx < -0.05 * W or rx > 1.05 * W):
            offscreen_flagged = True
            errors.append({
                "code": "ROBOT_OFFSCREEN",
                "frame": f"t={t:.2f}s",
                "message": f"t={t:.2f}s 机器人水平位置出画（rx={rx:.1f}px，画宽 {W:.0f}px）",
            })
        if prev_rx is not None and not rx_jump_flagged:
            if abs(rx - prev_rx) > 0.14 * W:
                rx_jump_flagged = True
                errors.append({
                    "code": "ROBOT_TELEPORT",
                    "frame": f"t={t:.2f}s",
                    "message": f"t={t:.2f}s 机器人位置突变（Δx={rx - prev_rx:+.1f}px / {dt:.2f}s）",
                })
        if steady_camera and prev_cam is not None and not cam_jump_flagged:
            dz = abs(float(cam[0]) - prev_cam[0])
            dtilt = abs(tilt_v - (prev_tilt or 0.0))
            if dz > 0.30 or dtilt > 0.14 * H:
                cam_jump_flagged = True
                errors.append({
                    "code": "CAM_TELEPORT",
                    "frame": f"t={t:.2f}s",
                    "message": f"t={t:.2f}s 稳态镜头突变（Δzoom={dz:.3f}, Δtilt={dtilt:.1f}px）",
                })
        prev_rx = rx
        prev_cam = (float(cam[0]), float(cam[1]), float(cam[2]))
        prev_tilt = tilt_v

    # 4. Sky overlay video duration coverage
    if film.sky_overlay and film.sky_overlay.get("video"):
        ov_dur = probe_media_duration(Path(film.sky_overlay["video"]))
        if ov_dur is not None and duration > 0.0:
            ov_offset = float(film.sky_overlay.get("start_offset", 0.0))
            usable = max(0.0, ov_dur - ov_offset)
            shortfall = duration - usable
            if shortfall > 1.5:
                warnings.append({
                    "code": "SKY_DURATION_SHORT",
                    "frame": "sky_overlay",
                    "message": (
                        f"Manim 天空舞台视频时长 {usable:.2f}s 短于成片 {duration:.2f}s "
                        f"（相差 {shortfall:.2f}s，结尾可能提前定格或截断）"
                    ),
                })

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "samples_checked": n_steps + 1,
    }


def draw_safe_area_overlay(cr: cairo.Context, W: int, H: int) -> None:
    """Draw non-destructive 9:16 social-platform UI safe-area guides onto QA preview frames."""
    if H <= W:
        return
    sx, sy = W / 1080.0, H / 1920.0
    x0, y0, x1, y1 = 120.0 * sx, 288.0 * sy, 888.0 * sx, 1248.0 * sy
    cr.save()
    # Dimmed platform chrome occlusion bands (top header, right button column, lower-third caption)
    cr.set_source_rgba(1.0, 0.35, 0.43, 0.14)
    cr.rectangle(0, 0, W, y0)
    cr.rectangle(0, y1, W, H - y1)
    cr.rectangle(x1, y0, W - x1, y1 - y0)
    cr.rectangle(0, y0, x0, y1 - y0)
    cr.fill()
    # Dashed cyan safe-box outline
    cr.set_source_rgba(0.20, 0.91, 0.72, 0.85)
    cr.set_line_width(max(2.0, 2.5 * sx))
    cr.set_dash([12.0 * sx, 8.0 * sx])
    cr.rectangle(x0, y0, x1 - x0, y1 - y0)
    cr.stroke()
    cr.set_dash([])
    text(cr, "UNIVERSAL SAFE ZONE (x:120..888, y:288..1248)", max(16, int(18 * sx)), W * 0.5, y0 - 16 * sy, (0.20, 0.91, 0.72, 0.95))
    cr.restore()


def run_visual_preflight_gates(
    film,
    samples: list[tuple[str, str, float]],
    folder: Path,
    lang: str,
    *,
    surfaces: dict[str, cairo.ImageSurface] | None = None,
) -> dict:
    """Run automated pixel + contract gates on rendered QA preflight frames."""
    errors: list[dict] = []
    warnings: list[dict] = []
    W, H = film.W, film.H

    def _get_surface(slug: str, ts: float) -> cairo.ImageSurface:
        if surfaces and slug in surfaces:
            return surfaces[slug]
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        film.draw(cairo.Context(surf), ts)
        return surf

    def _words_surface(slug: str, ts: float) -> cairo.ImageSurface:
        # Full-stage reflections, rim lights and metalwork can be as bright as subtitles.
        # Measure the same foreground pass in isolation, retaining the real clipping bounds.
        if not getattr(film, "qa_full_stage", False):
            return _get_surface(slug, ts)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        film._words(cairo.Context(surf), film.shot_at(ts), ts)
        return surf

    # Gate 1: Cover title/subtitle edge clipping
    cover_entry = next((item for item in samples if item[0].endswith("_cover")), samples[0] if samples else None)
    if cover_entry is not None:
        slug, label, ts = cover_entry
        surf = _words_surface(slug, ts)
        y0, y1 = (int(0.12 * H), int(0.56 * H)) if film.portrait else (int(0.55 * H), int(0.96 * H))
        edge_px = max(12, int(round(18 * film.u)))
        l_rows, r_rows = _edge_bright_rows(surf, y0, y1, edge_px)
        if l_rows >= 18 or r_rows >= 18:
            errors.append({
                "code": "COVER_CLIP",
                "frame": slug,
                "message": f"封面文字疑似触边被裁切（左边缘 {l_rows} 行 / 右边缘 {r_rows} 行高亮像素，{label}）",
            })

    # Gate 2: Subtitle edge clipping on body frames with active subtitles
    sub_y0, sub_y1 = int(0.70 * H), int(0.96 * H)
    sub_edge_px = max(10, int(round(16 * film.u)))
    for slug, label, ts in samples:
        if slug.endswith("_cover") or slug.endswith("_ending"):
            continue
        if not _has_active_sub(film, ts):
            continue
        surf = _words_surface(slug, ts)
        l_rows, r_rows = _edge_bright_rows(surf, sub_y0, sub_y1, sub_edge_px, min_r=210, min_g=200, min_b=120)
        if l_rows >= 14 or r_rows >= 14:
            errors.append({
                "code": "SUBTITLE_CLIP",
                "frame": slug,
                "message": f"字幕疑似触边被裁切（左边缘 {l_rows} 行 / 右边缘 {r_rows} 行高亮像素，{label}）",
            })

    # Gate 3: Anti-degradation check (bespoke Manim sky fell back to AutoSky/Cairo)
    rec_path = folder / "robot2/review" / f"sky_recovery_{lang}.json"
    if rec_path.is_file():
        try:
            rec = json.loads(rec_path.read_text(encoding="utf-8"))
            if rec.get("degraded"):
                errors.append({
                    "code": "SKY_DEGRADED",
                    "frame": "sky_overlay",
                    "message": (
                        f"定制 Manim 脚本已降级为 {rec.get('selected_tool')}，"
                        f"请先修复 robot2/manim_sky_{lang}.py（详情见 {rec_path}）"
                    ),
                })
        except (OSError, json.JSONDecodeError):
            pass

    # Gate 4: Moon / sky-stage layout collision warnings
    for warn_msg in sky_layout_warnings(film, [(label, ts) for _, label, ts in samples]):
        warnings.append({"code": "SKY_LAYOUT", "frame": "sky_overlay", "message": warn_msg})

    # Gate 5: Continuity probe (robot visibility, offscreen/teleport, sky duration coverage)
    continuity = check_film_continuity(film)
    errors.extend(continuity["errors"])
    warnings.extend(continuity["warnings"])

    # Gate 6: Visual look-metrics telemetry on body frames (non-blocking warnings for tone/contrast/empty stage)
    look_metrics: dict[str, dict] = {}
    look_profile = getattr(film, "qa_look_profile", "robot_night")
    try:
        from vagent.qa.look_metrics import evaluate_gates as eval_look, measure_cairo_surface

        for slug, label, ts in samples:
            if slug.endswith("_cover") or slug.endswith("_cover_fade") or slug.endswith("_ending"):
                continue
            surf = _get_surface(slug, ts)
            m = measure_cairo_surface(surf)
            ev = eval_look(m, profile=look_profile)
            look_metrics[slug] = m
            for w_item in ev["warnings"]:
                warnings.append({
                    "code": "LOOK_METRIC",
                    "frame": slug,
                    "message": f"[{w_item['metric']}={w_item['value']}] {w_item['hint']}（{label}）",
                })
            # Sky-stage background readability guard (median luma is robust against bright foreground text)
            if getattr(film, "sky_overlay", None) and float(m.get("skyZoneLumaP50", 0.0)) > 0.45:
                warnings.append({
                    "code": "BG_SKY_WASHED_OUT",
                    "frame": slug,
                    "message": (
                        f"天空舞台区(y=385..985)背景中位亮度偏高 "
                        f"(skyZoneLumaP50={m['skyZoneLumaP50']:.3f} > 0.45)，建议提高 sky_safe_dim（{label}）"
                    ),
                })
    except Exception:
        pass

    # Gate 7: 3D World Background temporal stability & cross-act evolution summary (when cached)
    world_bg_stability: dict | None = None
    bg_cache_dir = Path(folder) / "robot2" / f"three3d_bg_cache_{lang}"
    if bg_cache_dir.is_dir():
        stab_files = sorted(
            bg_cache_dir.glob("*/stability_report.json"),
            key=lambda p: p.stat().st_mtime_ns,
            reverse=True,
        )
        if stab_files:
            try:
                world_bg_stability = json.loads(stab_files[0].read_text(encoding="utf-8"))
                hard_codes = {"adjacent_jump", "static_dead_screen", "overexposure", "black_crush"}
                for iss in world_bg_stability.get("issues") or []:
                    code = str(iss.get("code") or "unknown")
                    entry = {
                        "code": f"BG_STABILITY_{code.upper()}",
                        "frame": "world_bg_3d",
                        "message": f"@{iss.get('at_sec', 0)}s {iss.get('message', '')}",
                    }
                    if code in hard_codes:
                        errors.append(entry)
                    else:
                        warnings.append(entry)
            except (OSError, json.JSONDecodeError):
                world_bg_stability = None

    return {
        "lang": lang,
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "continuity": continuity,
        "look_profile": look_profile,
        "look_metrics": look_metrics,
        "world_bg_stability": world_bg_stability,
    }


def render_qa_frames(
    film,
    folder: Path,
    lang: str,
    *,
    max_samples: int = 8,
    safe_overlay: bool = False,
    vlm: str = "auto",
    vlm_json: Path | None = None,
    auto_repair: bool = False,
    aesthetic_threshold: int = 85,
) -> dict:
    """Render full-res QA key frames + contact sheet + preflight gates + VLM Aesthetic Critic (~15s)."""
    samples = qa_preflight_samples(film, max_samples=max_samples)
    out_dir = folder / "robot2/review" / f"qa_frames_{lang}"
    out_dir.mkdir(parents=True, exist_ok=True)
    surfaces: dict[str, cairo.ImageSurface] = {}
    frame_records: list[dict] = []

    for slug, label, ts in samples:
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, film.W, film.H)
        film.draw(cairo.Context(surf), ts)
        png_path = out_dir / f"{slug}.png"
        if safe_overlay:
            vis = cairo.ImageSurface(cairo.FORMAT_ARGB32, film.W, film.H)
            vc = cairo.Context(vis)
            vc.set_source_surface(surf, 0, 0)
            vc.paint()
            draw_safe_area_overlay(vc, film.W, film.H)
            vis.write_to_png(str(png_path))
        else:
            surf.write_to_png(str(png_path))
        surfaces[slug] = surf
        frame_records.append({"slug": slug, "label": label, "time": round(ts, 3), "path": str(png_path)})

    # Build a 4-column montage directly from rendered surfaces (zero re-drawing)
    cols = min(4, max(1, len(samples)))
    rows = math.ceil(len(samples) / cols)
    tw, th = film.W // 4, film.H // 4
    grid_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, tw * cols, th * rows)
    gc = cairo.Context(grid_surf)
    for idx, (slug, label, _ts) in enumerate(samples):
        gc.save()
        gc.translate((idx % cols) * tw, (idx // cols) * th)
        gc.scale(0.25, 0.25)
        gc.set_source_surface(surfaces[slug], 0, 0)
        gc.paint()
        if safe_overlay:
            draw_safe_area_overlay(gc, film.W, film.H)
        gc.restore()
        text(gc, label, 22, (idx % cols) * tw + tw * 0.5, (idx // cols) * th + 22, GOLD)
    grid_path = folder / "robot2/review" / f"qa_grid_{lang}.png"
    grid_surf.write_to_png(str(grid_path))

    report = run_visual_preflight_gates(film, samples, folder, lang, surfaces=surfaces)
    report["frames"] = frame_records
    report["grid"] = str(grid_path)
    try:
        from vagent.qa.aesthetic_critic import run_aesthetic_critic

        aesthetic = run_aesthetic_critic(
            folder,
            lang,
            grid_path=grid_path,
            frame_records=frame_records,
            preflight_report=report,
            vlm=vlm,
            vlm_json=vlm_json,
            threshold=aesthetic_threshold,
            auto_repair=auto_repair,
        )
        report["aesthetic"] = aesthetic
    except Exception as exc:
        report["aesthetic_error"] = str(exc)
    report_path = folder / "robot2/review" / f"qa_preflight_{lang}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path)
    return report


def _antigravity_gate(folder: Path, langs: list[str]) -> None:
    """Run the read-only Antigravity review before a real Robot render."""
    from vagent.antigravity_review import ReviewBridgeError, episode_package, review

    timeout = int(os.environ.get("ANTIGRAVITY_REVIEW_TIMEOUT", "300"))
    review_dir = folder / "robot2" / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    for lang in langs:
        out = review_dir / f"antigravity_review_{lang}.json"
        try:
            package = episode_package(folder, lang)
            digest = hashlib.sha256(json.dumps(package, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
            cached = None
            if out.is_file():
                try:
                    cached = json.loads(out.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    cached = None
            if cached and cached.get("input_digest") == digest and cached.get("status") in {"ok", "needs_review"}:
                result = cached
                print(f"using cached Antigravity review {lang}", flush=True)
            else:
                print(f"running Antigravity review {lang}", flush=True)
                result = review(package, timeout_s=timeout)
                result["input_digest"] = digest
                out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            high = [item for item in result.get("findings", [])
                    if str(item.get("severity", item.get("level", ""))).lower() in {"high", "critical"}]
            if high:
                print(f"Antigravity found {len(high)} high-severity issue(s); see {out}", flush=True)
                raise SystemExit(2)
            print(f"Antigravity review {lang}: {result.get('status', 'unknown')}; see {out}", flush=True)
        except ReviewBridgeError as exc:
            from vagent.antigravity_review import local_heuristic_review
            reason = "sandbox/environment restricted" if "operation not permitted" in str(exc).lower() else str(exc).splitlines()[-1][:120]
            result = local_heuristic_review(package)
            result["input_digest"] = digest
            result["fallback_reason"] = reason
            out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"Antigravity review {lang}: {result.get('status', 'ok')} (local fallback: {reason}); see {out}", flush=True)


def _extract_manim_sfx_events(script_path: Path, duration: float) -> list[tuple[float, str, float]]:
    """Parse ``sync_to`` / ``fade_out_act`` / motif beats from bespoke ``manim_sky_*.py`` for automatic Micro-SFX."""
    import re
    if not script_path.is_file():
        return []
    try:
        src = script_path.read_text(encoding="utf-8")
    except OSError:
        return []

    raw_events: list[tuple[float, str, float]] = []
    cur_t = 0.0
    for line in src.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m_panel = re.search(r"fade_in_panel\([^)]*at\s*=\s*([0-9.]+)", s)
        if m_panel:
            cur_t = float(m_panel.group(1))
            raw_events.append((cur_t + 0.05, "pop", 0.24))
            continue
        m_sync = re.search(r"sync_to\(\s*([0-9.]+)\s*\)", s)
        if m_sync:
            cur_t = float(m_sync.group(1))
            continue
        m_out = re.search(r"(fade_out_act|slide_out_act|dive_out_act)\([^)]*before_t\s*=\s*([0-9.]+)", s)
        if m_out:
            kind_out = m_out.group(1)
            t_out = float(m_out.group(2))
            gain_out = 0.25 if kind_out in ("slide_out_act", "dive_out_act") else 0.24
            raw_events.append((max(0.0, t_out - 0.16), "whoosh-short", gain_out))
            cur_t = t_out
            continue
        if "slide_in_act(" in s:
            raw_events.append((cur_t + 0.04, "whoosh-short", 0.20))
            continue
        if "reflow_to_dock" in s:
            raw_events.append((cur_t, "whoosh-short", 0.22))
        elif "enter_row(" in s:
            m_idx = re.search(r"enter_row\(\s*(\d+)\s*\)", s)
            idx = int(m_idx.group(1)) if m_idx else 0
            raw_events.append((cur_t, "chime" if idx >= 2 else "pop", 0.26 if idx >= 2 else 0.24))
        elif 'progress"].animate.set_value(1.0)' in s or "progress'].animate.set_value(1.0)" in s:
            m_rt = re.search(r"run_time\s*=\s*([0-9.]+)", s)
            rt = float(m_rt.group(1)) if m_rt else 3.5
            raw_events.append((cur_t + 0.15, "click", 0.24))
            raw_events.append((cur_t + rt * 0.84, "chime", 0.26))
        elif ".animate.set_value(" in s and ('"shock"' in s or "'shock'" in s):
            m_rt = re.search(r"run_time\s*=\s*([0-9.]+)", s)
            rt = float(m_rt.group(1)) if m_rt else 1.8
            raw_events.append((cur_t + rt * 0.22, "impact-bass-1", 0.30))
            raw_events.append((cur_t + rt * 0.82, "chime", 0.24))
        elif ".animate.set_value(" in s and any(k in s for k in ('"beam"', "'beam'", '"focus"', "'focus'", '"tilt"', "'tilt'")):
            m_rt = re.search(r"run_time\s*=\s*([0-9.]+)", s)
            rt = float(m_rt.group(1)) if m_rt else 1.8
            raw_events.append((cur_t + 0.06, "whoosh-short", 0.22))
            raw_events.append((cur_t + rt * 0.78, "chime", 0.26))
        elif ".animate.set_value(" in s and any(k in s for k in ('"stage"', "'stage'", '"expand"', "'expand'", '"grow"', "'grow'", '"spent"', "'spent'", '"reveal"', "'reveal'", '"flow"', "'flow'")):
            raw_events.append((cur_t + 0.08, "whoosh-short", 0.22))
        elif ".animate.set_value(" in s and ("compress" in s or "meter" in s or "tracker_b" in s):
            raw_events.append((cur_t + 0.05, "pop", 0.22))
        elif "self.go(" in s and cur_t > 2.2 and cur_t < max(0.0, duration - 1.5):
            raw_events.append((cur_t, "click", 0.18))

    # Deduplicate nearby cues (prioritizing sub-bass impact and chime over generic clicks)
    prio = {"impact-bass-1": 5, "chime": 4, "whoosh-short": 3, "pop": 2, "click": 1}
    raw_events.sort(key=lambda item: (item[0], -prio.get(item[1], 0)))
    deduped: list[tuple[float, str, float]] = []
    for t, name, gain in raw_events:
        if t < 0.0 or t >= max(0.5, duration - 0.4):
            continue
        if deduped and abs(t - deduped[-1][0]) < 1.35:
            if prio.get(name, 0) > prio.get(deduped[-1][1], 0):
                deduped[-1] = (t, name, gain)
            continue
        deduped.append((round(t, 3), name, gain))
    return deduped


def _resolve_breath_vacuums(tl: dict, clip_start: float = 0.0) -> list[float]:
    """Return clip-relative quote onset timestamps for 0.25s pre-quote breath vacuums."""
    vacuums: list[float] = []
    for shot in tl.get("shots") or []:
        if shot.get("quote"):
            t_q = float(shot.get("start", 0.0)) - float(clip_start)
            if t_q >= 0.35:
                vacuums.append(round(t_q, 3))
    return vacuums


def _semantic_foley_from_beats(
    beats,
    tl: dict,
    clip_start: float = 0.0,
) -> list[tuple[float, str, float]]:
    """Auto-derive semantic Foley cues (paper_turn, highlighter_sweep, glass_tap, sub_drop, key_tap)
    from episode plugins (`HERO_BROLL`, `EVIDENCE_CARDS`, `BEATS` layout modes, and `quote` shots)."""
    events: list[tuple[float, str, float]] = []
    shots = tl.get("shots") or []
    shots_by_id = {int(s.get("id", idx + 1)): s for idx, s in enumerate(shots)}
    beat_map = getattr(beats, "BEATS", {}) or {}

    if getattr(beats, "HERO_BROLL", None):
        hero_list = beats.HERO_BROLL if isinstance(beats.HERO_BROLL, list) else [beats.HERO_BROLL]
        for h in hero_list[:2]:
            st = max(0.04, float(h.get("start", 0.0)))
            dur = float(h.get("duration", 4.0))
            events.append((st, "sub_drop", 0.26))
            events.append((max(0.4, st + dur - 0.42), "whoosh-short", 0.22))

    ev_cards = getattr(beats, "EVIDENCE_CARDS", None)
    if isinstance(ev_cards, dict):
        for raw_sid, _spec in ev_cards.items():
            sh = shots_by_id.get(int(raw_sid))
            if not sh:
                continue
            st = float(sh.get("start", 0.0)) - float(clip_start)
            if st >= 0.0:
                events.append((st, "paper_turn", 0.24))
                events.append((st + 0.90, "highlighter_sweep", 0.22))
                events.append((st + 1.95, "highlighter_sweep", 0.20))
                events.append((st + 2.85, "sub_drop", 0.18))

    for sh in shots:
        sid = int(sh.get("id", 0))
        b = beat_map.get(sid) or {}
        st = float(sh.get("start", 0.0)) - float(clip_start)
        if st < 0.0:
            continue
        lmode = str(b.get("layout_mode") or "").lower()
        if lmode == "holo_split":
            events.append((st, "glass_tap", 0.22))
        elif sh.get("quote"):
            events.append((st + 0.04, "chime", 0.22))
        elif sid > 1 and str(b.get("three3d_style") or "") == "enumerate_123":
            events.append((st, "key_tap", 0.19))
    return events


def _resolve_sfx_events(
    beats,
    tl: dict,
    lang: str,
    clip_start: float = 0.0,
    folder: Path | None = None,
) -> list[tuple[float, str, float]]:
    """Resolve explicit or automatic tactile Micro-SFX cues for EVERY Robot episode.

    Priority:
    1. ``MICRO_SFX = False`` disables SFX completely.
    2. Explicit ``SFX_EVENTS`` (list or ``{lang: list}``) in ``robot2/beats.py``.
    3. Automatic beat-synced extraction from ``MANIM_SKY_OVERLAY[lang]["script"]``.
    4. Automatic timeline fallback using ``act`` / ``diagram`` / shot cadence (never silent when ``act`` is omitted).
    """
    if not getattr(beats, "MICRO_SFX", True):
        return []
    raw = getattr(beats, "SFX_EVENTS", None)
    if isinstance(raw, dict):
        raw = raw.get(lang)
    events: list[tuple[float, str, float]] = []
    if isinstance(raw, (list, tuple)) and raw:
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                t = float(item[0]) - float(clip_start)
                if t >= 0.0:
                    events.append((t, str(item[1]), float(item[2]) if len(item) >= 3 else 0.24))
        return events

    duration = float(tl.get("duration", 0.0))
    # Priority 3: extract directly from the episode's bespoke manim_sky_<lang>.py
    if folder is not None:
        overlay_cfg = getattr(beats, "MANIM_SKY_OVERLAY", None)
        spec = overlay_cfg.get(lang) if isinstance(overlay_cfg, dict) else None
        script_rel = spec.get("script") if isinstance(spec, dict) else None
        if script_rel:
            sp = Path(script_rel)
            if not sp.is_absolute():
                sp = folder / sp
            extracted = _extract_manim_sfx_events(sp, duration)
            if extracted:
                out = [(max(0.0, t - float(clip_start)), n, g) for t, n, g in extracted if t >= float(clip_start)]
                if out:
                    return out

    # Priority 3b: semantic Foley cues from HERO_BROLL / EVIDENCE_CARDS / Mode D / quotes
    semantic = _semantic_foley_from_beats(beats, tl, clip_start=clip_start)
    if semantic:
        return semantic

    # Priority 4: resilient timeline fallback (works even if shots have no `act` field!)
    shots = tl.get("shots") or []
    diag_key = "diagram_zh" if lang == "zh" else "diagram_en"
    prev_group = None
    group_starts: list[float] = []
    for shot in shots:
        grp = str(shot.get("act") or "").strip()
        if not grp:
            diag = shot.get(diag_key) or shot.get("diagram_zh") or {}
            if isinstance(diag, dict):
                grp = str(diag.get("title") or "").strip()
        if grp and grp != prev_group:
            group_starts.append(float(shot.get("start", 0.0)))
            prev_group = grp

    if len(group_starts) >= 2:
        events.append((max(0.0, 1.55 - float(clip_start)), "pop", 0.22))
        for idx, t in enumerate(group_starts[1:], start=1):
            rel_t = t - float(clip_start) - 0.14
            if rel_t >= 0.0:
                if idx == len(group_starts) - 1:
                    events.append((rel_t, "chime", 0.26))
                else:
                    events.append((rel_t, "whoosh-short", 0.24))
    elif len(shots) >= 2:
        # Even bare timelines without act/diagram get gentle rhythmic beats every ~10s + closing chime
        events.append((max(0.0, 1.55 - float(clip_start)), "pop", 0.22))
        last_t = 1.55
        for shot in shots[1:-1]:
            st = float(shot.get("start", 0.0))
            if st - last_t >= 8.0:
                rel_t = st - float(clip_start) - 0.12
                if rel_t >= 0.0:
                    events.append((rel_t, "whoosh-short", 0.22))
                    last_t = st
        end_st = float(shots[-1].get("start", max(0.0, duration - 4.0))) - float(clip_start)
        if end_st > 2.0:
            events.append((end_st, "chime", 0.26))
    return events


def _resolve_actor(requested, beats):
    """An archived episode's actor is not a new request for the legacy stage.

    Presenter episodes in ``beats.py`` are respected in
    ``auto`` mode, while legacy ``three3d``/``2d`` episodes upgrade to the default
    ``cycles_lakeside`` stage unless explicitly overridden via ``--actor``.
    """
    option = str(requested or "auto").lower()
    require_active_actor(option)
    if option != "auto":
        return option
    saved = str(getattr(beats, "ACTOR", "") or "").lower()
    require_active_actor(saved)
    if saved == "real_pip":
        return saved
    if saved in {"three3d", "2d"}:
        print(f"Using cycles_lakeside for this rerender. To reproduce the archived stage, "
              f"pass --actor {saved}.", flush=True)
    return "cycles_lakeside"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--lang", choices=["zh", "en", "all"], default="all")
    ap.add_argument("--skip-antigravity", action="store_true",
                    help="skip the Antigravity review during rendering")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--qa-frames", action="store_true",
                    help="fast (~15s) pre-render visual QA: compile Manim at --qa-fps, export 6-8 full-res "
                         "composited PNGs + grid, and run automated edge-clip / anti-degradation gates")
    ap.add_argument("--qa-fps", type=int, default=2,
                    help="Manim preview fps used with --qa-frames (default: 2; separate cache from 30fps)")
    ap.add_argument("--no-strict-qa", action="store_true",
                    help="with --qa-frames, report gate errors without exiting non-zero")
    ap.add_argument("--safe-overlay", action="store_true",
                    help="with --qa-frames, draw universal 9:16 platform UI safe-area guides on preview PNGs")
    ap.add_argument("--vlm", default="auto",
                    help="VLM Aesthetic Critic backend for --qa-frames: auto | gemini | openai | ollama:<model> | off")
    ap.add_argument("--vlm-json", type=Path, default=None,
                    help="offline reviewed VLM JSON for --qa-frames aesthetic critic")
    ap.add_argument("--auto-repair", action="store_true",
                    help="automatically apply targeted repairs to beats.py / storyboard.json when aesthetic score < threshold")
    ap.add_argument("--aesthetic-threshold", type=int, default=85,
                    help="pass score threshold (0-100) for the 5-metric VLM Aesthetic Critic (default: 85)")
    ap.add_argument("--at", type=float, default=0.7)
    ap.add_argument("--world", choices=["robot", "color", "story", "dusk"], default="color",
                    help="color: the user's favourite night in colour (navy sky, big soft lit clouds, green hills; "
                         "the default since 2026-11-11); dusk: warm twilight and sunset glow; "
                         "robot: the original blue-black silhouettes; story: the 「一笔」 forested night world")
    ap.add_argument("--svg-diagrams", dest="svg_diagrams", action="store_true", default=None,
                    help="legacy compatibility flag; SVG diagrams are retired and this is ignored")
    ap.add_argument("--no-svg-diagrams", dest="svg_diagrams", action="store_false", default=None,
                    help="legacy compatibility flag; SVG diagrams are already disabled")
    ap.add_argument("--director-plan", type=Path, default=None,
                    help="optional visual director plan for a local experiment; default pipeline is unchanged")
    ap.add_argument("--clip-end", type=float, default=None,
                    help="optional output duration in seconds for a local short render")
    ap.add_argument("--clip-start", type=float, default=0.0,
                    help="optional source-timeline start in seconds for a local short render")
    ap.add_argument("--director-strategy-dispatch", action=argparse.BooleanOptionalAction, default=True,
                    help="dispatch the local Visual Director strategy to renderers (default: enabled)")
    ap.add_argument("--actor", choices=("auto", *EPISODE_ACTORS), default="auto",
                    help="auto reads the episode actor, real_pip defaults to Chinese MuseTalk and presenter-free English, "
                         "cycles_lakeside (Blender Cycles lakeside cinema), "
                         "three3d (Three.js 3D stage), or 2d (legacy Cairo puppet)")
    ap.add_argument("--render-mode", choices=["auto", "fast3d", "cairo"], default="auto",
                    help="compositing pipeline: auto (uses fast3d for three3d unless beats.THREE3D_FULL_STAGE=False), "
                         "fast3d (FFmpeg hardware compose for Cycles or Three.js), "
                         "or cairo (classic per-frame Cairo background compositor)")
    ap.add_argument("--bg-layer-mode", choices=["auto", "unified", "bg_only", "decoupled"], default="auto",
                    help="3D background composition mode: auto (respects beats.THREE3D_BACKGROUND_ONLY / THREE3D_DECOUPLED_BG), "
                         "unified (default single-pass 3D stage+actor), bg_only (pure 3D background + sky/subtitles), "
                         "or decoupled (pure 3D background + transparent RGBA foreground actor overlay)")
    ap.add_argument("--out-name", type=str, default=None,
                    help="optional custom output filename under <episode>/robot2/ (useful for A/B comparison clips)")
    ap.add_argument("--fast-hook", action=argparse.BooleanOptionalAction, default=None,
                    help="0.3s viral fast-hook opening: trims leading silence so speech hits at 0.28s, "
                         "snappy 0.78s cover flash, IP protagonist starts center-stage facing viewer "
                         "(default: follows beats.FAST_HOOK)")
    ap.add_argument("--derivatives", action=argparse.BooleanOptionalAction, default=None,
                    help="auto-generate 15-25s viral highlight clip + 2 high-CTR thumbnail variants under "
                         "<episode>/robot2/derivatives/ (default: auto-enabled on full renders)")
    args = ap.parse_args(argv)
    folder = args.folder.resolve()
    try:
        saved_actor(folder)  # Reject retired stages before audio locks, QA reports or the render manifest.
    except ValueError as exc:
        ap.error(str(exc))
    if (args.lang in ("zh", "all") and not args.sheet and not args.preview and not args.qa_frames
            and folder.is_dir() and (args.lang == "zh" or (folder / "timeline.json").exists()
                                    or (folder / "build/voice_review_zh.json").exists())):
        from vagent.episode.voice_review import audio_lock, check
        with audio_lock(folder, writing=False):
            check(folder)
            return _render(folder, args)
    return _render(folder, args)


def _render(folder, args):
    from vagent.episode.check import CheckFatal, check_folder, format_text
    from vagent.episode.beats_ast import parse as parse_beats
    from .diagram_planner import write_prop_roles_suggestion

    # Produce a reviewable suggestion before the hard check; never mutate beats.py.
    try:
        beats_path = folder / "robot2/beats.py"
        parsed = parse_beats(beats_path)
        props = list(parsed.props) if isinstance(parsed.props, (list, tuple)) else []
        write_prop_roles_suggestion(folder, props)
    except Exception:
        # Malformed/dynamic beats are reported by check_folder with normal codes.
        pass

    langs = ["zh", "en"] if args.lang == "all" else [args.lang]
    try:
        report = check_folder(folder, phase="pre-render", strict=True, langs=langs)
    except CheckFatal as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(2)
    if not report.ok:
        print(format_text(report), file=sys.stderr)
        raise SystemExit(2)
    review_langs = ["zh", "en"] if args.lang == "all" else [args.lang]
    skip_antigravity = args.skip_antigravity or (
        os.environ.get("VAGENT_SKIP_ANTIGRAVITY", "").lower() in {"1", "true", "yes"}
    )
    if not args.sheet and not args.qa_frames and not skip_antigravity:
        _antigravity_gate(folder, review_langs)
    from vagent.run_manifest import update as update_manifest
    source_path = folder / "script_zh.txt"
    source_text = source_path.read_text(encoding="utf-8") if source_path.is_file() else ""
    common_artifacts = [folder / "storyboard.json", folder / "robot2/beats.py",
                        folder / "robot2/frames/道具图_v1.png", folder / "robot2/review/diagram_plan_zh.json",
                        folder / "robot2/review/diagram_plan_en.json",
                        folder / "robot2/review/visual_director_plan_zh.json",
                        folder / "robot2/review/visual_director_plan_en.json"]
    update_manifest(folder, phase="render-start", source_text=source_text, origin=str(folder),
                    renderer={"pipeline": "robot_story", "lang": args.lang, "world": args.world,
                              "svg_diagrams": args.svg_diagrams, "fps": FPS},
                    artifacts=common_artifacts)
    from vagent.audio.mix import mix
    from vagent.render.engine import embed_artwork
    beats = load_beats(folder)
    actor_mode = _resolve_actor(getattr(args, "actor", "auto"), beats)
    print(f"Robot stage: {actor_mode}", flush=True)
    qa_had_errors = False
    for lang in (["zh", "en"] if args.lang == "all" else [args.lang]):
        tag = "" if lang == "zh" else f"_{lang}"
        name, W, H = FORMATS[lang]
        tl = normalize_timeline(merged_timeline(folder, lang))
        if actor_mode == "real_pip":
            # Build the timed content on the full timeline before slicing a clip.
            spec = getattr(beats, "SKY_OVERLAY", None) or getattr(beats, "MANIM_SKY_OVERLAY", {}) or {}
            if isinstance(spec, dict):
                spec = spec.get(lang, spec.get("default", spec))
                if spec.get("script") == f"robot2/manim_sky_{lang}.py":
                    from vagent.episode.director import ensure_real_pip_content
                    ensure_real_pip_content(folder, tl, lang)
            for shot in tl["shots"]:
                for number, sub in enumerate(shot.get("subs", []), 1):
                    sub["_real_pip_index"] = number
        original_takes = tl.get("sentences", [])
        tts_eng = tl.get("tts_engine") if isinstance(tl.get("tts_engine"), dict) else {}
        if lang == "zh" and (tts_eng.get("mode") == "fast" or tts_eng.get("provider") == "kokoro"):
            print(
                f"🟡 [DRAFT VOICE] timeline.json uses fast Chinese TTS "
                f"({tts_eng.get('provider')}:{tts_eng.get('voice')}); "
                f"re-run `story.render --stills --tts final` for CosyVoice 2",
                flush=True,
            )
        source_voice = folder / "build" / f"voice{tag}.wav"
        fast_hook_arg = getattr(args, "fast_hook", None)
        use_fast_hook = bool(getattr(beats, "FAST_HOOK", False)) if fast_hook_arg is None else bool(fast_hook_arg)
        clip_start = 0.0
        req_clip_start = max(0.0, float(args.clip_start)) if args.clip_start else 0.0
        req_clip_end = float(args.clip_end) if args.clip_end is not None else None
        hook_trim = 0.0
        if use_fast_hook and req_clip_start <= 0.05 and tl.get("shots"):
            first_subs = tl["shots"][0].get("subs") or []
            if first_subs:
                first_speech = float(first_subs[0].get("start", 0.0))
                if first_speech > 0.38:
                    hook_trim = round(first_speech - 0.28, 3)
        if req_clip_start or req_clip_end is not None or hook_trim > 0.0:
            clip_start = req_clip_start + hook_trim
            clip_end = (
                min(float(tl["duration"]), req_clip_end + hook_trim)
                if req_clip_end is not None
                else float(tl["duration"])
            )
            tl = clip_timeline(tl, clip_start, clip_end)
            clipped_voice = folder / "build" / f"voice{tag}_{'hook' if hook_trim > 0.0 and req_clip_end is None else 'clip'}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(clip_start), "-t", str(tl["duration"]),
                            "-i", str(source_voice), "-ar", "48000", "-ac", "1", str(clipped_voice)], check=True)
            source_voice = clipped_voice
            if hook_trim > 0.0:
                print(f"fast-hook ({lang}): trimmed {hook_trim:.2f}s leading silence -> speech starts at ~0.28s", flush=True)
        director_plan_path = args.director_plan.resolve() if args.director_plan else build_and_write(folder, beats, lang)
        if director_plan_path:
            print("using director plan", director_plan_path, flush=True)
        film = Film(
            folder, tl, W, H, beats, lang, args.world, args.svg_diagrams, director_plan_path,
            args.director_strategy_dispatch, sky_overlay_time_offset=clip_start,
            sky_fps_override=args.qa_fps if args.qa_frames else None,
        )
        rec_path = folder / "robot2/review" / f"sky_recovery_{lang}.json"
        if rec_path.is_file():
            try:
                rec = json.loads(rec_path.read_text(encoding="utf-8"))
                if rec.get("degraded"):
                    print(
                        f"🟡 [DEGRADED] sky_{lang} fell back to {rec.get('selected_tool')} "
                        f"— fix bespoke manim_sky_{lang}.py (details: {rec_path})",
                        flush=True,
                    )
            except (OSError, json.JSONDecodeError):
                pass
        render_mode_opt = str(getattr(args, "render_mode", "auto") or "auto").lower()
        use_fast3d = (
            actor_mode in {"three3d", "cycles_lakeside"}
            and (
                render_mode_opt == "fast3d"
                or (render_mode_opt == "auto" and (actor_mode == "cycles_lakeside" or bool(getattr(beats, "THREE3D_FULL_STAGE", True))))
            )
        )
        if args.qa_frames or (args.sheet and actor_mode == "real_pip"):
            if actor_mode == "real_pip":
                from .real_pip import render_real_pip_qa_frames
                qa_samples = qa_preflight_samples(film, max_samples=6)
                qa_report = render_real_pip_qa_frames(
                    folder,
                    tl,
                    beats,
                    lang,
                    W,
                    H,
                    qa_samples=qa_samples,
                    sky_overlay=getattr(film, "sky_overlay", None),
                    clip_start=clip_start,
                    driving_voice=source_voice,
                )
                print(f"wrote QA grid ({lang}): {qa_report['grid']}", flush=True)
                for item in qa_report["frames"]:
                    print(f"  QA frame [{item['label']}]: {item['path']}", flush=True)
                for err in qa_report["errors"]:
                    print(f"🔴 [{err['code']}] {err['message']}", flush=True)
                for warn in qa_report["warnings"]:
                    print(f"🟡 [{warn['code']}] {warn['message']}", flush=True)
                print(f"wrote QA preflight report ({lang}): {qa_report['report_path']}", flush=True)
                if not qa_report["ok"]:
                    qa_had_errors = True
                continue
            if actor_mode == "three3d":
                ground_ratio = float(getattr(film, "ground", H * 0.71)) / max(1.0, float(getattr(film, "H", H)))
                cover_st, cover_dur = film._sky_overlay_cover_window()
                film.qa_full_stage = use_fast3d
                qa_samples = qa_preflight_samples(film, max_samples=8)
                film.three3d_actor = prepare_three3d_actor(
                    folder, tl, beats, lang, W, H, source_voice,
                    fps=FPS,
                    ground_y_ratio=ground_ratio,
                    has_sky_overlay=bool(getattr(film, "sky_overlay", None)),
                    cover_end=cover_st + cover_dur,
                    clip_start=clip_start,
                    qa_times=[ts for _, _, ts in qa_samples],
                    qa_full_stage=use_fast3d,
                    fast_hook=use_fast_hook,
                )
                if getattr(film.three3d_actor, "plan_path", None) and film.three3d_actor.plan_path.is_file():
                    try:
                        _plan_data = json.loads(film.three3d_actor.plan_path.read_text(encoding="utf-8"))
                        from .fast_compose import _has_opening_editorial
                        if use_fast3d:
                            from vagent.qa.look_metrics import robot_look_profile
                            film.qa_look_profile = robot_look_profile(_plan_data)
                        if _has_opening_editorial(_plan_data.get("layout_segments"), 0.0, cover_end=cover_st + cover_dur):
                            film.show_cover = False
                    except (OSError, ValueError, TypeError, json.JSONDecodeError):
                        pass
            qa_report = render_qa_frames(
                film,
                folder,
                lang,
                safe_overlay=args.safe_overlay,
                vlm=args.vlm,
                vlm_json=args.vlm_json,
                auto_repair=args.auto_repair,
                aesthetic_threshold=args.aesthetic_threshold,
            )
            print(f"wrote QA grid ({lang}): {qa_report['grid']}", flush=True)
            for item in qa_report["frames"]:
                print(f"  QA frame [{item['label']}]: {item['path']}", flush=True)
            for err in qa_report["errors"]:
                print(f"🔴 [{err['code']}] {err['message']}", flush=True)
            for warn in qa_report["warnings"]:
                print(f"🟡 [{warn['code']}] {warn['message']}", flush=True)
            aes = qa_report.get("aesthetic")
            if isinstance(aes, dict):
                status_icon = "✅" if aes.get("passed") else "⚠️"
                sc = aes.get("scores") or {}
                print(
                    f"{status_icon} VLM Aesthetic Critic ({lang}, {aes.get('backend')}): "
                    f"{aes.get('overall_score')}/100 (threshold={aes.get('threshold')}) | "
                    f"Hook={sc.get('hook_punch')} Typo={sc.get('typography_hygiene')} "
                    f"Entropy={sc.get('visual_entropy')} Layer={sc.get('layer_harmony')} "
                    f"Metaphor={sc.get('metaphor_fidelity')}",
                    flush=True,
                )
                for sug in aes.get("suggestions") or []:
                    print(f"  💡 [{sug.get('metric')}] {sug.get('detail')}", flush=True)
                for rep in aes.get("repairs_applied") or []:
                    print(f"  🔧 Auto-repair: {rep.get('setting')} = {rep.get('value')} ({rep.get('reason')})", flush=True)
                print(f"wrote aesthetic report ({lang}): {aes.get('md_path')}", flush=True)
            print(f"wrote QA preflight report ({lang}): {qa_report['report_path']}", flush=True)
            if not qa_report["ok"]:
                qa_had_errors = True
            continue
        three3d_cache_dir = None
        three3d_fps = 15 if args.preview else FPS
        if actor_mode == "three3d" and not use_fast3d:
            ground_ratio = float(getattr(film, "ground", H * 0.71)) / max(1.0, float(getattr(film, "H", H)))
            cover_st, cover_dur = film._sky_overlay_cover_window()
            render_w = W // 2 if args.preview else W
            render_h = H // 2 if args.preview else H
            print(f"preparing Three.js 3D talking actor ({lang}, {render_w}x{render_h}@{three3d_fps}fps)...", flush=True)
            actor_obj = prepare_three3d_actor(
                folder, tl, beats, lang, render_w, render_h, source_voice,
                fps=three3d_fps,
                ground_y_ratio=ground_ratio,
                has_sky_overlay=bool(getattr(film, "sky_overlay", None)),
                cover_end=cover_st + cover_dur,
                clip_start=clip_start,
                fast_hook=use_fast_hook,
            )
            film.three3d_actor = actor_obj
            three3d_cache_dir = str(actor_obj.cache_dir)
            if getattr(actor_obj, "plan_path", None) and actor_obj.plan_path.is_file():
                try:
                    _plan_data = json.loads(actor_obj.plan_path.read_text(encoding="utf-8"))
                    from .fast_compose import _has_opening_editorial
                    if _has_opening_editorial(_plan_data.get("layout_segments"), 0.0, cover_end=cover_st + cover_dur):
                        film.show_cover = False
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    pass
        continuity = check_film_continuity(film)
        for warn in continuity["warnings"]:
            print(f"🟡 [{warn['code']}] {warn['message']}", flush=True)
        if not continuity["ok"]:
            for err in continuity["errors"]:
                print(f"🔴 [{err['code']}] {err['message']}", file=sys.stderr, flush=True)
            raise SystemExit(2)
        trace_path = folder / "robot2/review" / f"renderer_trace_{lang}.json"
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        trace_path.write_text(json.dumps({"director_plan": str(director_plan_path) if director_plan_path else None,
                                          "shots": film.renderer_trace}, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
        print("wrote renderer trace", trace_path, flush=True)
        if actor_mode != "real_pip":
            sheet(film, folder / f"robot2/review/sheet{tag}_{name}.png", at=args.at)
            print("wrote sheet", lang, flush=True)
            samples = layout_samples(film)
            for warning in sky_layout_warnings(film, samples):
                print(f"🟡 {warning}", flush=True)
            if args.sheet:
                sheet(film, folder / f"robot2/review/layout{tag}_{name}.png", samples=samples)
                continue
        elif args.sheet:
            continue
        custom_out = getattr(args, "out_name", None)
        cover_png = (
            folder / "robot2" / f"{Path(custom_out).stem}_cover.png"
            if custom_out
            else folder / f"robot2/cover{tag}_{name}.png"
        )
        if not use_fast3d and actor_mode != "real_pip":
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
            film.draw(cairo.Context(surf), 0.0)
            surf.write_to_png(str(cover_png))
        render_duration = float(tl["duration"])
        sfx_events = _resolve_sfx_events(beats, tl, lang, clip_start, folder=folder)
        if use_fast_hook:
            # Crisp 0.04s opening pop snap to arrest scroll immediately alongside 0.28s voice entry
            if not any(abs(ev[0] - 0.04) < 0.15 for ev in sfx_events):
                sfx_events = [(0.04, "pop", 0.24), *sfx_events]
        ambient_override = getattr(beats, "AMBIENT_MUSIC", None)
        use_music = configmod.music() if ambient_override is None else bool(ambient_override)
        raw_room_tone = getattr(beats, "ROOM_TONE", False)
        if raw_room_tone is True or str(raw_room_tone).strip().lower() == "auto":
            from .speech_driver import resolve_episode_world_theme

            resolved_room_tone: str | None = resolve_episode_world_theme(tl, beats, folder)
        elif isinstance(raw_room_tone, str) and raw_room_tone.strip():
            resolved_room_tone = raw_room_tone.strip().lower()
        else:
            resolved_room_tone = None
        breath_vacuums = _resolve_breath_vacuums(tl, clip_start=clip_start) if getattr(beats, "BREATH_VACUUM", True) else []
        final, stats = mix(
            source_voice,
            render_duration,
            19,
            folder / "build" / f"robot2_{lang}",
            music=use_music,
            sfx_events=sfx_events,
            broadcast_polish=bool(getattr(beats, "BROADCAST_VOICE_POLISH", True)),
            room_tone=resolved_room_tone,
            breath_vacuums=breath_vacuums,
        )
        music_note = f", music={stats['music_lufs']:.1f} LUFS" if stats.get("music_lufs") is not None else ""
        rt_note = (
            f", room_tone={stats['room_tone_theme']}({stats['room_tone_lufs']:.1f} LUFS)"
            if stats.get("room_tone_lufs") is not None
            else ""
        )
        vac_note = f", vacuums={stats['breath_vacuum_count']}" if stats.get("breath_vacuum_count") else ""
        print(
            f"audio mix {lang}: {stats['final_lufs']:.1f} LUFS{music_note}{rt_note}, "
            f"sfx={stats.get('sfx_count', 0)} cues{vac_note}",
            flush=True,
        )
        fps = FPS
        if args.preview:
            W, H, fps = W // 2, H // 2, 15
        frames = int(math.ceil(render_duration * fps))
        if custom_out:
            out = folder / "robot2" / Path(custom_out).name
        else:
            out = folder / "robot2" / (f"preview{tag}_{name}.mp4" if args.preview else f"robot2{tag}_{name}.mp4")
        stage_mp4: Path | None = None
        if actor_mode == "real_pip":
            from .real_pip import render_real_pip_episode
            pip_res = render_real_pip_episode(
                folder,
                tl,
                beats,
                lang,
                W,
                H,
                source_voice,
                final,
                out,
                cover_png,
                sky_overlay=getattr(film, "sky_overlay", None),
                clip_start=clip_start,
                duration=render_duration,
                closing_fade=bool(getattr(beats, "CLOSING_FADE", True)),
            )
            fps = int(pip_res["fps"])
            frames = int(pip_res["frames"])
            stage_mp4 = out
            print(f"{actor_mode} compose {lang}: pack={pip_res['pack_name']}, fps={fps}, "
                  f"frames={frames}, repaired={pip_res.get('repaired_frames', frames)}", flush=True)
        elif use_fast3d:
            ground_ratio = float(getattr(film, "ground", H * 0.71)) / max(1.0, float(getattr(film, "H", H)))
            cover_st, cover_dur = film._sky_overlay_cover_window()
            bg_mode = str(getattr(args, "bg_layer_mode", "auto") or "auto").lower()
            if bg_mode == "auto":
                if bool(getattr(beats, "THREE3D_DECOUPLED_BG", False)):
                    bg_mode = "decoupled"
                elif bool(getattr(beats, "THREE3D_BACKGROUND_ONLY", False)):
                    bg_mode = "bg_only"
                else:
                    bg_mode = "unified"

            actor_overlay_spec: dict[str, Any] | None = None
            opening_headline_ov: dict[str, Any] | None = None
            is_cycles_lakeside = actor_mode == "cycles_lakeside"
            if is_cycles_lakeside:
                from .blender_cycles_episode import mix_hook_sfx_into_audio, prepare_cycles_lakeside_stage

                cycles_res = prepare_cycles_lakeside_stage(
                    folder, tl, beats, lang, W, H, source_voice,
                    fps=fps,
                    clip_start=0.0,
                    duration=render_duration,
                )
                stage_mp4 = cycles_res["mp4"]
                if cycles_res.get("sfx_wav") and Path(cycles_res["sfx_wav"]).is_file():
                    mixed_with_hook = folder / "build" / f"robot2_{lang}_with_hook_sfx.wav"
                    final = mix_hook_sfx_into_audio(
                        final, Path(cycles_res["sfx_wav"]), mixed_with_hook, duration=render_duration
                    )
                if cycles_res.get("headline_mov") and Path(cycles_res["headline_mov"]).is_file():
                    opening_headline_ov = {
                        "path": str(cycles_res["headline_mov"]),
                        "duration": float(cycles_res.get("hook_duration", 4.5)) + 0.05,
                    }
            elif bg_mode in {"bg_only", "decoupled"}:
                print(f"rendering decoupled pure 3D World Background ({lang}, {W}x{H}@{fps}fps, mode={bg_mode})...", flush=True)
                bg_res = prepare_world_background_mp4(
                    folder, tl, beats, lang, W, H, source_voice,
                    fps=fps,
                    ground_y_ratio=ground_ratio,
                    has_sky_overlay=bool(getattr(film, "sky_overlay", None)),
                    cover_end=cover_st + cover_dur,
                    clip_start=clip_start,
                    fast_hook=use_fast_hook,
                )
                stage_mp4 = bg_res["mp4"]
                if bg_mode == "decoupled":
                    print(f"rendering transparent 3D foreground actor overlay ({lang}, {W}x{H}@{fps}fps)...", flush=True)
                    fg_actor = prepare_three3d_actor(
                        folder, tl, beats, lang, W, H, source_voice,
                        fps=fps,
                        ground_y_ratio=ground_ratio,
                        has_sky_overlay=bool(getattr(film, "sky_overlay", None)),
                        cover_end=cover_st + cover_dur,
                        clip_start=clip_start,
                        fast_hook=use_fast_hook,
                    )
                    actor_overlay_spec = {
                        "frames_dir": str(fg_actor.cache_dir),
                        "pattern": "frame_%05d.png",
                        "fps": fps,
                        "roi": fg_actor.roi,
                        "z_order": "below_sky",
                    }
            else:
                print(f"rendering unified Three.js 3D Midnight Stage ({lang}, {W}x{H}@{fps}fps)...", flush=True)
                stage_mp4 = prepare_three3d_stage_mp4(
                    folder, tl, beats, lang, W, H, source_voice,
                    fps=fps,
                    ground_y_ratio=ground_ratio,
                    has_sky_overlay=bool(getattr(film, "sky_overlay", None)),
                    cover_end=cover_st + cover_dur,
                    clip_start=clip_start,
                    fast_hook=use_fast_hook,
                )
            compose_film = (
                Film(folder, tl, W, H, beats, lang, args.world, args.svg_diagrams,
                     director_plan_path, args.director_strategy_dispatch,
                     render_sky_overlay_in_cairo=False, sky_overlay_time_offset=clip_start)
                if args.preview
                else film
            )
            _, ref_w, ref_h = FORMATS[lang]
            fast_stats = compose_fast3d_mp4(
                compose_film,
                stage_mp4,
                final,
                out,
                cover_png,
                width=W,
                height=H,
                fps=fps,
                duration=render_duration,
                ref_size=(ref_w, ref_h),
                clip_start=clip_start,
                closing_fade=bool(getattr(beats, "CLOSING_FADE", True)),
                fast_hook=use_fast_hook,
                actor_overlay=actor_overlay_spec,
                opening_headline_overlay=opening_headline_ov,
                skip_hero_broll=is_cycles_lakeside,
            )
            print(
                f"fast3d compose {lang}: codec={fast_stats['codec']}, subs={fast_stats['unique_sub_cues']} cues, "
                f"total={fast_stats['total_s']}s (cover={fast_stats['cover_s']}s, subs={fast_stats['subs_s']}s, "
                f"ffmpeg={fast_stats['ffmpeg_s']}s)",
                flush=True,
            )
        else:
            workers = max(1, min(int(os.environ.get("ROBOT_RENDER_WORKERS", os.cpu_count() or 4)), 16))
            with tempfile.TemporaryDirectory(prefix="robot2-") as tmp:
                cuts = [frames * k // workers for k in range(workers + 1)]
                jobs = [(str(folder), tl, W, H, lang, fps, cuts[k], cuts[k + 1], f"{tmp}/part{k}.mp4", args.world,
                         args.svg_diagrams, str(director_plan_path) if director_plan_path else None,
                         args.director_strategy_dispatch, three3d_cache_dir, three3d_fps)
                        for k in range(workers)]
                with get_context("spawn").Pool(workers) as pool:
                    parts = pool.map(_render_part, jobs)
                listing = Path(tmp) / "parts.txt"
                listing.write_text("".join(f"file '{p}'\n" for p in parts))
                if film.sky_overlay:
                    ov = film.sky_overlay
                    _, ref_w, ref_h = FORMATS[lang]
                    sx, sy = W / max(1, ref_w), H / max(1, ref_h)
                    ox = int(round(ov["x"] * W)) if 0.0 <= ov["x"] <= 1.0 else int(round(ov["x"] * sx))
                    oy = int(round(ov["y"] * H)) if 0.0 <= ov["y"] <= 1.0 else int(round(ov["y"] * sy))
                    ov_filters = []
                    if ov.get("width") is not None and ov.get("height") is not None:
                        ov_filters.append(f"scale={int(round(ov['width'] * sx))}:{int(round(ov['height'] * sy))}")
                    elif abs(sx - 1.0) > 1e-3 or abs(sy - 1.0) > 1e-3:
                        ov_filters.append(f"scale=iw*{sx:.6f}:ih*{sy:.6f}")
                    alpha = float(ov.get("alpha", 1.0))
                    if alpha < 0.999:
                        ov_filters.append(f"format=rgba,colorchannelmixer=aa={alpha:.3f}")
                    fade_start, fade_dur = film._sky_overlay_cover_window()
                    if fade_dur > 0.0 and clip_start < fade_start + fade_dur:
                        rel_st = max(0.0, fade_start - clip_start)
                        rel_dur = max(0.05, fade_start + fade_dur - max(clip_start, fade_start))
                        ov_filters.append(f"format=rgba,fade=t=in:st={rel_st:.3f}:d={rel_dur:.3f}:alpha=1")
                    if getattr(beats, "CLOSING_FADE", True) and render_duration >= 4.0:
                        out_st = max(0.0, render_duration - 0.65)
                        ov_filters.append(f"format=rgba,fade=t=out:st={out_st:.3f}:d=0.650:alpha=1")
                    ov_chain = f"[1:v]{','.join(ov_filters)}[ov]" if ov_filters else "[1:v]null[ov]"
                    filter_complex = f"{ov_chain};[0:v][ov]overlay={ox}:{oy}:shortest=1:format=auto,{BT709_VF}[v]"
                    ov_seek = max(0.0, clip_start + float(ov.get("start_offset", 0.0)))
                    ov_cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing)]
                    if ov_seek > 0.0:
                        ov_cmd.extend(["-ss", f"{ov_seek:.3f}"])
                    preset = os.environ.get("ROBOT_X264_PRESET", "fast")
                    ov_cmd.extend([
                        "-i", str(ov["video"]),
                        "-i", str(final),
                        "-filter_complex", filter_complex,
                        "-map", "[v]", "-map", "2:a",
                        "-c:v", "libx264", "-profile:v", "high", "-preset", preset, "-tune", "animation",
                        "-crf", "18", "-pix_fmt", "yuv420p", *BT709_FFMPEG_FLAGS,
                        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out),
                    ])
                    subprocess.run(ov_cmd, check=True)
                else:
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                                    "-i", str(final), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a",
                                    "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
        embed_artwork(out, cover_png)
        mp4_meta = verify_mp4_output(
            out,
            expected_frames=frames,
            expected_size=(W, H),
            require_audio=True,
            require_bt709=True,
        )
        print(
            f"verified {out.name}: {mp4_meta['frames']} frames, {mp4_meta['width']}x{mp4_meta['height']}, "
            f"{mp4_meta['color_space']}, audio={'ok' if mp4_meta['has_audio'] else 'missing'}",
            flush=True,
        )
        if lang == "zh" and not args.preview and not req_clip_start and req_clip_end is None:
            from vagent.qa.speaker import audit_track, profile_of
            from vagent.tts.base import SR

            if any(profile_of(s.get("notes", [])) for s in original_takes):
                pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(out),
                                               "-vn", "-ar", str(SR), "-ac", "1", "-f", "f32le", "-"])
                checks = audit_track(np.frombuffer(pcm, dtype="<f4"), original_takes, offset=clip_start)
                report = folder / "build/speaker_final_zh.json"
                report.write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
                flagged = [row["id"] for row in checks if row["flagged"]]
                if flagged:
                    raise ValueError(f"成片音色需要复核，录音段 {flagged}，详见 {report}")
        if not args.preview and (use_fast3d or actor_mode == "real_pip") and not req_clip_start and req_clip_end is None:
            from story.captions import write_srt
            write_srt(tl, folder / f"字幕_{lang}.srt")
            if use_fast3d:
                from .final_review import inspect_movie
                audit = inspect_movie(out, tl, lang, folder / "robot2/review", stage=stage_mp4,
                                      subtitle_y=float(getattr(beats, "SUBTITLE_Y", .775)))
                if audit["warnings"]:
                    print(f"Review sampled frames ({lang}): {audit['warnings']}", flush=True)
        deriv_arg = getattr(args, "derivatives", None)
        run_derivs = (
            bool(deriv_arg)
            if deriv_arg is not None
            else (not args.preview and args.clip_end is None and render_duration >= 12.0)
        )
        deriv_meta = None
        if run_derivs:
            deriv_meta = generate_episode_derivatives(
                folder,
                lang=lang,
                source_mp4=out,
                stage_mp4=stage_mp4,
                timeline=tl,
                beats_mod=beats,
            )
            print(
                f"derivatives ({lang}): highlight {deriv_meta['start']:.1f}s-{deriv_meta['end']:.1f}s "
                f"({deriv_meta['duration']:.1f}s, score={deriv_meta['score']}) -> {Path(deriv_meta['highlight_mp4']).name}, "
                f"covers={[Path(p).name for p in deriv_meta['covers']]} ({deriv_meta['elapsed_s']}s)",
                flush=True,
            )
        update_manifest(folder, phase="render-complete", source_text=source_text, origin=str(folder),
                        renderer={"pipeline": "robot_story", "lang": args.lang, "world": args.world,
                                  "actor": actor_mode,
                                  "render_mode": actor_mode if actor_mode == "real_pip" else ("fast3d" if use_fast3d else "cairo"),
                                  "fast_hook": use_fast_hook,
                                  "derivatives": deriv_meta,
                                  "svg_diagrams": args.svg_diagrams, "fps": fps, "mp4_verify": mp4_meta},
                        artifacts=common_artifacts, outputs=[out])
        print("wrote", out, flush=True)
    if args.qa_frames and qa_had_errors and not args.no_strict_qa:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
