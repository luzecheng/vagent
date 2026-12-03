"""Fast FFmpeg + hardware-encoded compositor for the Full-3D Three.js Stage pipeline (Plan 2).

Instead of rendering 3,000+ full-screen background & subtitle frames in Python/Cairo,
this module:
  1. Pre-renders the opening golden hero cover card ONCE as a single transparent RGBA PNG (<0.05s).
  2. Pre-renders each distinct subtitle / quote cue ONCE as a tight transparent RGBA PNG strip
     using the exact same ``Film._words()`` Cairo typography + frosted-glass capsule (<0.3s total)
     and writes a frame-accurate FFmpeg ``ffconcat`` stream.
  3. Composites the full 3D WebGL stage MP4 + transparent Manim sky stage + cover fade-out +
     subtitle stream + closing cinema fade + mixed audio in ONE hardware-accelerated FFmpeg pass
     (``h264_videotoolbox`` on Apple Silicon with automatic ``libx264`` fallback), emitting
     strict BT.709 / TV-range H.264 ready for ``verify_mp4_output()``.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import cairo

from story import narrate as narration

BT709_VF = (
    "scale=out_color_matrix=bt709:out_range=tv,"
    "format=yuv420p,"
    "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
)
BT709_FFMPEG_FLAGS = [
    "-colorspace", "bt709",
    "-color_primaries", "bt709",
    "-color_trc", "bt709",
    "-color_range", "tv",
]


@lru_cache(maxsize=1)
def has_h264_videotoolbox() -> bool:
    """Return True when macOS Apple Silicon / VideoToolbox H.264 hardware encoder is available."""
    if sys.platform != "darwin":
        return False
    if os.environ.get("VAGENT_DISABLE_VIDEOTOOLBOX") == "1":
        return False
    try:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return res.returncode == 0 and "h264_videotoolbox" in (res.stdout or "")
    except OSError:
        return False


def render_cover_overlay(
    film: Any,
    out_png: Path,
    *,
    clip_start: float = 0.0,
    fast_hook: bool = False,
) -> dict[str, Any] | None:
    """Render the opening golden hero cover card ONCE as a transparent RGBA PNG."""
    cover = (film.tl.get("cover") or {}) if hasattr(film, "tl") else {}
    if not getattr(film, "show_cover", True) or not cover.get("title") or not getattr(film, "shots", None):
        return None
    if fast_hook:
        # 0.3s Fast-Hook Mode: crisp frame-0 title thumbnail that snaps out cleanly by 0.78s
        # so the Manim sky stage & first spoken hook sentence command attention immediately!
        cover_end = 0.78
        fade_start = 0.38
        fade_dur = 0.40
    else:
        cover_end = float(film.shots[0]["start"]) + float(narration.LEAD_IN)
        if clip_start >= cover_end:
            return None
        fade_dur = min(0.8, max(0.2, cover_end))
        fade_start = max(0.0, cover_end - fade_dur)
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(film.W), int(film.H))
    cr = cairo.Context(surf)
    film._cover(cr, 0.0)
    surf.flush()
    surf.write_to_png(str(out_png))

    return {
        "path": out_png,
        "fade_start": round(fade_start, 4),
        "fade_dur": round(fade_dur, 4),
        "end": round(cover_end, 4),
    }


def _collect_word_boundaries(film: Any, duration: float, fps: int) -> list[int]:
    """Collect frame-aligned boundary indices where subtitles, quotes, or corner badges change."""
    n_frames = max(1, int(math.ceil(duration * fps)))
    pts: set[int] = {0, n_frames}

    def add_t(t_val: float) -> None:
        f = int(round(max(0.0, min(duration, float(t_val))) * fps))
        pts.add(f)

    for shot in film.shots:
        if shot.get("corner"):
            add_t(shot["start"])
            add_t(shot["end"])
        if getattr(film, "show_quotes", True) and shot.get("quote"):
            q0 = float(shot.get("quote_at", shot["start"]))
            q1 = max(float(shot["end"]), q0 + 2.6) + 0.5
            add_t(q0)
            add_t(q1)
        for sub in shot.get("subs") or []:
            add_t(sub["start"])
            add_t(sub["end"])

    secondary = getattr(film, "secondary_timeline", None)
    if secondary:
        sec_by_id = {sh.get("id"): sh for sh in secondary.get("shots", [])}
        for primary in film.shots:
            sec = sec_by_id.get(primary.get("id"))
            if not sec:
                continue
            p_start = float(primary["start"])
            p_dur = max(0.01, float(primary["end"]) - p_start)
            s_start = float(sec["start"])
            s_dur = max(0.01, float(sec["end"]) - s_start)
            for sub in sec.get("subs") or []:
                t0 = p_start + (float(sub["start"]) - s_start) * p_dur / s_dur
                t1 = p_start + (float(sub["end"]) - s_start) * p_dur / s_dur
                add_t(t0)
                add_t(t1)

    return sorted(pts)


def _words_signature_at(film: Any, t: float) -> tuple[Any, ...]:
    """Compute a deterministic key describing active subtitle/quote/corner text at time t."""
    i = film.shot_at(t)
    items: list[Any] = []
    if getattr(film, "show_quotes", True):
        for j in (i - 1, i):
            if 0 <= j < len(film.shots) and film.shots[j].get("quote"):
                q = film.shots[j]
                t0 = float(q["quote_at"])
                t1 = max(float(q["end"]), t0 + 2.6) + 0.5
                if t0 <= t <= t1:
                    items.append(("q", j, str(q["quote"])))
    shot = film.shots[i]
    if shot.get("corner") and float(shot["start"]) <= t <= float(shot["end"]):
        items.append(("c", i, str(shot["corner"])))
    for j in (i - 1, i, i + 1):
        if not 0 <= j < len(film.shots):
            continue
        for k_idx, sub in enumerate(film.shots[j].get("subs") or []):
            if float(sub["start"]) <= t <= float(sub["end"]):
                items.append(("s", j, k_idx, str(sub["text"])))
    secondary = getattr(film, "secondary_timeline", None)
    if secondary:
        sec = next((sh for sh in secondary.get("shots", []) if sh.get("id") == shot.get("id")), None)
        if sec:
            p_dur = max(0.01, float(shot["end"]) - float(shot["start"]))
            s_dur = max(0.01, float(sec["end"]) - float(sec["start"]))
            sec_t = float(sec["start"]) + (t - float(shot["start"])) * s_dur / p_dur
            for k_idx, sub in enumerate(sec.get("subs") or []):
                if float(sub["start"]) <= sec_t <= float(sub["end"]):
                    items.append(("s2", i, k_idx, str(sub["text"])))
    return tuple(items)


def render_subtitle_stream(
    film: Any,
    out_dir: Path,
    *,
    duration: float,
    fps: int,
) -> dict[str, Any]:
    """Pre-render unique Cairo subtitle/quote PNG strips and write a frame-accurate ffconcat script."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    W, H = int(film.W), int(film.H)
    n_frames = max(1, int(math.ceil(duration * fps)))

    has_upper_words = any(
        (getattr(film, "show_quotes", True) and sh.get("quote")) or sh.get("corner")
        for sh in film.shots
    )
    sub_y0 = 0 if has_upper_words else max(0, int(H * 0.62) & ~1)
    sub_h = H - sub_y0

    blank_png = out_dir / "sub_blank.png"
    blank_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, sub_h)
    blank_surf.write_to_png(str(blank_png))

    bounds = _collect_word_boundaries(film, duration, fps)
    sig_to_png: dict[tuple[Any, ...], Path] = {(): blank_png}
    segments: list[dict[str, Any]] = []

    saved_show_cover = film.show_cover
    try:
        film.show_cover = False
        for f0, f1 in zip(bounds[:-1], bounds[1:]):
            if f1 <= f0:
                continue
            t_mid = ((f0 + f1) * 0.5) / fps
            sig = _words_signature_at(film, t_mid)
            png_path = sig_to_png.get(sig)
            if png_path is None:
                idx = len(sig_to_png)
                png_path = out_dir / f"sub_{idx:04d}.png"
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, sub_h)
                cr = cairo.Context(surf)
                if sub_y0 > 0:
                    cr.translate(0, -sub_y0)
                shot_idx = film.shot_at(t_mid)
                # Sample safely away from 0.12s ramp edges when possible so opacity is crisp 1.0
                film._words(cr, shot_idx, t_mid)
                surf.flush()
                surf.write_to_png(str(png_path))
                sig_to_png[sig] = png_path

            # Merge adjacent identical segments
            if segments and segments[-1]["png"] == png_path:
                segments[-1]["f1"] = f1
            else:
                segments.append({"f0": f0, "f1": f1, "png": png_path})
    finally:
        film.show_cover = saved_show_cover

    if not segments:
        segments = [{"f0": 0, "f1": n_frames, "png": blank_png}]

    ffconcat = out_dir / "subs.ffconcat"
    lines = ["ffconcat version 1.0"]
    for seg in segments:
        dur_s = (seg["f1"] - seg["f0"]) / float(fps)
        escaped = str(seg["png"].resolve()).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        lines.append(f"duration {dur_s:.6f}")
    # FFmpeg concat demuxer requires repeating the final file entry so its duration is honored
    last_escaped = str(segments[-1]["png"].resolve()).replace("'", "'\\''")
    lines.append(f"file '{last_escaped}'")
    ffconcat.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "ffconcat": ffconcat,
        "sub_y0": sub_y0,
        "sub_h": sub_h,
        "unique_cues": max(0, len(sig_to_png) - 1),
        "segments": segments,
        "n_frames": n_frames,
    }


def extract_cover_artwork(
    stage_mp4: Path,
    cover_info: dict[str, Any] | None,
    out_cover_png: Path,
) -> Path:
    """Generate a crisp 1080x1920 cover thumbnail by compositing cover_overlay.png onto frame 0 of stage_mp4."""
    out_cover_png = Path(out_cover_png)
    out_cover_png.parent.mkdir(parents=True, exist_ok=True)
    if cover_info and Path(cover_info["path"]).is_file():
        cmd = [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(stage_mp4),
            "-i", str(cover_info["path"]),
            "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto",
            "-frames:v", "1",
            str(out_cover_png),
        ]
    else:
        cmd = [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(stage_mp4),
            "-frames:v", "1",
            str(out_cover_png),
        ]
    subprocess.run(cmd, check=True)
    return out_cover_png


def build_fast3d_ffmpeg_cmd(
    *,
    stage_mp4: Path,
    audio_wav: Path,
    out_mp4: Path,
    width: int,
    height: int,
    fps: int,
    expected_frames: int,
    duration: float,
    sky_overlay: dict[str, Any] | None = None,
    ref_size: tuple[int, int] = (1080, 1920),
    sky_fade_in: tuple[float, float] = (0.0, 0.0),
    clip_start: float = 0.0,
    cover_info: dict[str, Any] | None = None,
    subtitle_info: dict[str, Any] | None = None,
    closing_fade: bool = True,
    use_videotoolbox: bool | None = None,
) -> tuple[list[str], str]:
    """Assemble the single-pass FFmpeg filter_complex command for Fast3D stage compositing."""
    use_vt = has_h264_videotoolbox() if use_videotoolbox is None else bool(use_videotoolbox)
    codec_name = "h264_videotoolbox" if use_vt else "libx264"

    cmd: list[str] = ["ffmpeg", "-v", "error", "-y", "-i", str(stage_mp4)]
    next_idx = 1
    chains: list[str] = []
    cur_v = "0:v"

    # 1. Optional transparent Manim sky stage overlay
    if sky_overlay and Path(sky_overlay["video"]).is_file():
        ov = sky_overlay
        ov_seek = max(0.0, clip_start + float(ov.get("start_offset", 0.0)))
        if ov_seek > 0.0:
            cmd.extend(["-ss", f"{ov_seek:.3f}"])
        cmd.extend(["-i", str(ov["video"])])
        ov_idx = next_idx
        next_idx += 1

        ref_w, ref_h = ref_size
        sx = width / max(1, ref_w)
        sy = height / max(1, ref_h)
        ox = int(round(ov["x"] * width)) if 0.0 <= ov["x"] <= 1.0 else int(round(ov["x"] * sx))
        oy = int(round(ov["y"] * height)) if 0.0 <= ov["y"] <= 1.0 else int(round(ov["y"] * sy))

        ov_filters: list[str] = []
        if ov.get("width") is not None and ov.get("height") is not None:
            ov_filters.append(f"scale={int(round(ov['width'] * sx))}:{int(round(ov['height'] * sy))}")
        elif abs(sx - 1.0) > 1e-3 or abs(sy - 1.0) > 1e-3:
            ov_filters.append(f"scale=iw*{sx:.6f}:ih*{sy:.6f}")

        alpha = float(ov.get("alpha", 1.0))
        if alpha < 0.999:
            ov_filters.append(f"format=rgba,colorchannelmixer=aa={alpha:.3f}")

        fade_start, fade_dur = sky_fade_in
        if fade_dur > 0.0 and clip_start < fade_start + fade_dur:
            rel_st = max(0.0, fade_start - clip_start)
            rel_dur = max(0.05, fade_start + fade_dur - max(clip_start, fade_start))
            ov_filters.append(f"format=rgba,fade=t=in:st={rel_st:.3f}:d={rel_dur:.3f}:alpha=1")

        if closing_fade and duration >= 4.0:
            out_st = max(0.0, duration - 0.65)
            ov_filters.append(f"format=rgba,fade=t=out:st={out_st:.3f}:d=0.650:alpha=1")

        ov_chain = f"[{ov_idx}:v]{','.join(ov_filters)}[sky_ov]" if ov_filters else f"[{ov_idx}:v]null[sky_ov]"
        chains.append(ov_chain)
        chains.append(f"[{cur_v}][sky_ov]overlay={ox}:{oy}:eof_action=pass:format=auto[v_sky]")
        cur_v = "v_sky"

    # 2. Optional Cairo golden hero cover overlay with smooth alpha fade-out
    if cover_info and Path(cover_info["path"]).is_file():
        cover_end = float(cover_info["end"])
        fade_start = float(cover_info["fade_start"])
        fade_dur = float(cover_info["fade_dur"])
        cmd.extend([
            "-loop", "1",
            "-framerate", str(fps),
            "-t", f"{cover_end + 0.15:.3f}",
            "-i", str(cover_info["path"]),
        ])
        cov_idx = next_idx
        next_idx += 1
        chains.append(
            f"[{cov_idx}:v]format=rgba,fade=t=out:st={fade_start:.3f}:d={fade_dur:.3f}:alpha=1[cov_ov]"
        )
        chains.append(f"[{cur_v}][cov_ov]overlay=0:0:eof_action=pass:format=auto[v_cov]")
        cur_v = "v_cov"

    # 3. Optional Cairo frosted-glass subtitle / quote stream via ffconcat
    if subtitle_info and subtitle_info.get("unique_cues", 0) > 0 and Path(subtitle_info["ffconcat"]).is_file():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(subtitle_info["ffconcat"])])
        sub_idx = next_idx
        next_idx += 1
        sub_y0 = int(subtitle_info.get("sub_y0", 0))
        sub_filters = [f"fps={fps}", "format=rgba"]
        if closing_fade and duration >= 4.0:
            out_st = max(0.0, duration - 0.65)
            sub_filters.append(f"fade=t=out:st={out_st:.3f}:d=0.650:alpha=1")
        chains.append(f"[{sub_idx}:v]{','.join(sub_filters)}[sub_ov]")
        chains.append(f"[{cur_v}][sub_ov]overlay=0:{sub_y0}:eof_action=pass:format=auto[v_sub]")
        cur_v = "v_sub"

    # 4. Audio input
    cmd.extend(["-i", str(audio_wav)])
    audio_idx = next_idx

    # 5. Final cinema closing fade + BT.709 / TV-range color conversion
    final_vf: list[str] = []
    if closing_fade and duration >= 4.0:
        out_st = max(0.0, duration - 0.65)
        final_vf.append(f"fade=t=out:st={out_st:.3f}:d=0.650:color=#04060E")
    final_vf.append(BT709_VF)
    chains.append(f"[{cur_v}]{','.join(final_vf)}[v_out]")

    codec_args = (
        ["-c:v", "h264_videotoolbox", "-b:v", "12M", "-profile:v", "high", "-allow_sw", "1"]
        if use_vt
        else [
            "-c:v", "libx264", "-profile:v", "high",
            "-preset", os.environ.get("ROBOT_X264_PRESET", "fast"),
            "-tune", "animation", "-crf", "18",
        ]
    )

    cmd.extend([
        "-filter_complex", ";".join(chains),
        "-map", "[v_out]",
        "-map", f"{audio_idx}:a",
        *codec_args,
        "-pix_fmt", "yuv420p",
        *BT709_FFMPEG_FLAGS,
        "-r", str(fps),
        "-frames:v", str(expected_frames),
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart+write_colr",
        str(out_mp4),
    ])
    return cmd, codec_name


def compose_fast3d_mp4(
    film: Any,
    stage_mp4: Path,
    audio_wav: Path,
    out_mp4: Path,
    cover_png: Path,
    *,
    width: int,
    height: int,
    fps: int,
    duration: float,
    ref_size: tuple[int, int] = (1080, 1920),
    clip_start: float = 0.0,
    closing_fade: bool = True,
    fast_hook: bool = False,
) -> dict[str, Any]:
    """Run the full Fast3D compositing stage (Cairo cover + Cairo subtitles + single FFmpeg HW mux)."""
    t0 = time.perf_counter()
    expected_frames = max(1, int(math.ceil(duration * fps)))
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="vagent-fast3d-") as tmp:
        tmp_dir = Path(tmp)
        cover_info = render_cover_overlay(
            film, tmp_dir / "cover_overlay.png", clip_start=clip_start, fast_hook=fast_hook
        )
        t_cov = time.perf_counter()

        sub_info = render_subtitle_stream(film, tmp_dir / "subs", duration=duration, fps=fps)
        t_sub = time.perf_counter()

        extract_cover_artwork(stage_mp4, cover_info, cover_png)

        if fast_hook:
            sky_fade_in = (clip_start + 0.42, 0.34)
        else:
            sky_fade_in = film._sky_overlay_cover_window() if hasattr(film, "_sky_overlay_cover_window") else (0.0, 0.0)
        cmd, codec = build_fast3d_ffmpeg_cmd(
            stage_mp4=stage_mp4,
            audio_wav=audio_wav,
            out_mp4=out_mp4,
            width=width,
            height=height,
            fps=fps,
            expected_frames=expected_frames,
            duration=duration,
            sky_overlay=getattr(film, "sky_overlay", None),
            ref_size=ref_size,
            sky_fade_in=sky_fade_in,
            clip_start=clip_start,
            cover_info=cover_info,
            subtitle_info=sub_info,
            closing_fade=closing_fade,
        )
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 and codec == "h264_videotoolbox":
            # Automatic software fallback if VideoToolbox ever fails in a headless/CI environment
            cmd_fb, codec = build_fast3d_ffmpeg_cmd(
                stage_mp4=stage_mp4,
                audio_wav=audio_wav,
                out_mp4=out_mp4,
                width=width,
                height=height,
                fps=fps,
                expected_frames=expected_frames,
                duration=duration,
                sky_overlay=getattr(film, "sky_overlay", None),
                ref_size=ref_size,
                sky_fade_in=sky_fade_in,
                clip_start=clip_start,
                cover_info=cover_info,
                subtitle_info=sub_info,
                closing_fade=closing_fade,
                use_videotoolbox=False,
            )
            subprocess.run(cmd_fb, check=True)
        elif res.returncode != 0:
            raise RuntimeError(f"FFmpeg Fast3D compose failed ({res.returncode}): {res.stderr}")

        t_end = time.perf_counter()

    return {
        "codec": codec,
        "unique_sub_cues": sub_info["unique_cues"],
        "has_cover": cover_info is not None,
        "has_sky_overlay": bool(getattr(film, "sky_overlay", None)),
        "cover_s": round(t_cov - t0, 3),
        "subs_s": round(t_sub - t_cov, 3),
        "ffmpeg_s": round(t_end - t_sub, 3),
        "total_s": round(t_end - t0, 3),
    }
