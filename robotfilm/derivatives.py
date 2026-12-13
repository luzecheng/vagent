"""One-click viral derivatives generator for Vagent episodes.

Automatically turns any rendered portrait episode into ready-to-post growth assets under
``<episode>/robot2/derivatives/``:
  1. ``highlight_clip_<lang>.mp4`` (15-25s highest-impact golden-quote clip snapped to clean
     sentence boundaries, ready for X / Xiaohongshu / Moments traffic funnels) + JSON metadata.
  2. ``cover_ctr_a_<lang>.png`` (High-impact bold amber/white feed headline variant) &
     ``cover_ctr_b_<lang>.png`` (Editorial obsidian-glass card + hook quote variant),
     composited cleanly over a crisp hero frame of the 3D IP protagonist.

Standalone CLI usage:
    .venv/bin/python -m robotfilm.derivatives <episode_folder> [--lang zh|en|all]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import cairo

from story.render import quote_lines
from story.stage import FONT, GOLD, WHITE, text
from .compose import merged_timeline, smart_fit_rows
from .fast_compose import BT709_FFMPEG_FLAGS, BT709_VF, has_h264_videotoolbox

_RE_HOOK_STRONG = re.compile(
    r"(vs\.?|不是.+而是|而不是|不要|千万别|反常识|真相|其实|本质|核心|最关键|颠覆|翻倍|\d+\s*[万千百亿%倍元块]|"
    r"\binstead of\b|\bwhy settle\b|\bstop\b|\btruth\b|\bsecret\b|\bmatters\b|\b3x\b|\b10x\b|\blive 3d\b|\bflat cutout\b)",
    re.IGNORECASE,
)
_RE_QUESTION = re.compile(r"([?？]|为什么|问自己|难道|有没有想过|\bwhy\b|\bhow\b|\bask yourself\b)", re.IGNORECASE)
_RE_SENTENCE_END = re.compile(r"[。！？.!?…\"”」】]$")


def _flatten_subs(timeline: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for s_idx, sh in enumerate(timeline.get("shots") or []):
        has_quote = bool(str(sh.get("quote") or "").strip())
        subs = sh.get("subs") or []
        if not subs:
            txt = str(sh.get("narration") or sh.get("text") or "").strip()
            if txt:
                subs = [{"start": float(sh.get("start", 0.0)), "end": float(sh.get("end", 0.0)), "text": txt}]
        for sub in subs:
            st = float(sub.get("start", 0.0))
            en = float(sub.get("end", st))
            txt = str(sub.get("text") or "").strip()
            if en > st and txt:
                items.append({
                    "start": st,
                    "end": en,
                    "text": txt,
                    "shot_id": int(sh.get("id", s_idx + 1)),
                    "shot_idx": s_idx,
                    "has_quote": has_quote,
                    "is_shot_start": False,
                })
    seen_shots: set[int] = set()
    for it in items:
        if it["shot_idx"] not in seen_shots:
            it["is_shot_start"] = True
            seen_shots.add(it["shot_idx"])
    return items


def _complete_hook_sentence(window_items: list[dict[str, Any]], best_idx: int) -> str:
    """Extend a high-scoring Whisper subtitle chunk to its natural sentence end so cover hooks never truncate mid-clause."""
    if not window_items:
        return ""
    parts = [window_items[best_idx]["text"].strip()]
    is_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in parts[0])
    max_len = 34 if is_cjk else 82
    sep = "" if is_cjk else " "
    cur = parts[0]
    k = best_idx + 1
    while k < len(window_items) and not _RE_SENTENCE_END.search(cur):
        nxt = window_items[k]["text"].strip()
        cand = f"{cur}{sep}{nxt}"
        if len(cand) > max_len:
            break
        cur = cand
        k += 1
    return cur
def _score_subtitle_text(txt: str) -> float:
    score = 0.0
    if _RE_HOOK_STRONG.search(txt):
        score += 2.6
    if _RE_QUESTION.search(txt):
        score += 2.0
    if re.search(r"\d+", txt):
        score += 0.9
    return score


def pick_best_highlight_window(
    timeline: dict[str, Any],
    *,
    min_s: float = 15.0,
    max_s: float = 25.0,
    voice=None,
) -> dict[str, Any]:
    """Select the highest-impact 15-25s sentence-aligned highlight clip from an episode timeline."""
    if not 0 < min_s <= max_s:
        raise ValueError("Invalid highlight duration range")
    if timeline.get("sentences") and timeline.get("duration"):
        from .highlights import select
        return select(timeline, min_s, max_s, _score_subtitle_text, voice)
    duration = float(timeline.get("duration") or 0.0)
    items = _flatten_subs(timeline)
    if duration <= 0.0 and items:
        duration = max(it["end"] for it in items)
    duration = max(1.0, duration)

    if not items:
        end_t = min(duration, max_s)
        return {
            "start": 0.0,
            "end": round(end_t, 3),
            "duration": round(end_t, 3),
            "score": 0.0,
            "hook_line": str((timeline.get("cover") or {}).get("title") or ""),
            "full_text": "",
            "shot_ids": [],
        }

    # For short videos (<= max_s), trim leading silence and keep the punchiest ~15-20s span if possible
    eff_min = min(min_s, max(5.0, duration * 0.55))
    eff_max = min(max_s, duration)

    best: dict[str, Any] | None = None
    n = len(items)
    for i in range(n):
        t0 = items[i]["start"]
        for j in range(i, n):
            t1 = items[j]["end"]
            span = t1 - t0
            if span < eff_min:
                continue
            if span > eff_max:
                break

            window_items = items[i : j + 1]
            # Weighted score: opening 2 lines of the clip matter 1.6x more for immediate scroll-stop!
            score = 0.0
            for offset, it in enumerate(window_items):
                mult = 1.65 if offset < 2 else 1.0
                score += _score_subtitle_text(it["text"]) * mult
                if it["has_quote"]:
                    score += 2.2 * mult

            # Reward clean sentence/shot boundaries so the clip feels intentional and complete
            if items[i]["is_shot_start"] or i == 0 or _RE_SENTENCE_END.search(items[i - 1]["text"]):
                score += 1.6
            if _RE_SENTENCE_END.search(items[j]["text"]) or j == n - 1 or (
                j + 1 < n and items[j + 1]["is_shot_start"]
            ):
                score += 1.5

            # Sweet-spot duration bonus centered around 19.5s
            target_mid = min(20.0, (eff_min + eff_max) * 0.5)
            score += max(0.0, 1.4 - abs(span - target_mid) * 0.14)

            # Slight preference for strong early-to-mid body hooks over trailing outro
            rel_pos = t0 / max(1.0, duration)
            if 0.05 <= rel_pos <= 0.65:
                score += 0.6

            if best is None or score > best["score"]:
                pad_pre = min(.16, max(0, t0-items[i-1]["end"])*.45) if i else .16
                pad_post = min(.22, max(0, items[j+1]["start"]-t1)*.45) if j+1 < n else .22
                c_start = max(0.0, t0 - pad_pre)
                c_end = min(duration, t1 + pad_post)
                # Keep padded span cleanly <= max_s
                if c_end - c_start > max_s:
                    c_start = max(0, t1 - max_s)
                    c_end = t1
                # Choose punchiest sentence inside window as the hook caption (extended to sentence end!)
                best_idx = max(
                    range(len(window_items)),
                    key=lambda idx_w: _score_subtitle_text(window_items[idx_w]["text"])
                    + (1.5 if window_items[idx_w]["has_quote"] else 0.0),
                )
                hook_line = _complete_hook_sentence(window_items, best_idx)
                best = {
                    "start": round(c_start, 3),
                    "end": round(c_end, 3),
                    "duration": round(c_end - c_start, 3),
                    "score": round(score, 3),
                    "hook_line": hook_line,
                    "full_text": " ".join(x["text"] for x in window_items),
                    "shot_ids": sorted({x["shot_id"] for x in window_items}),
                }

    if best is None:
        # Fallback: first subtitle up to max_s
        c_start = max(0.0, items[0]["start"] - 0.16)
        c_end = min(duration, c_start + min(max_s, max(eff_min, duration - c_start)))
        best = {
            "start": round(c_start, 3),
            "end": round(c_end, 3),
            "duration": round(c_end - c_start, 3),
            "score": 0.5,
            "hook_line": items[0]["text"],
            "full_text": " ".join(x["text"] for x in items if x["start"] < c_end),
            "shot_ids": sorted({x["shot_id"] for x in items if x["start"] < c_end}),
        }
    return best


def cut_highlight_clip(
    source_mp4: Path,
    out_mp4: Path,
    *,
    start: float,
    end: float,
    cover_png: Path | None = None,
) -> dict[str, Any]:
    """Cut a standalone social-ready 15-25s highlight reel with smooth audio/video fades & BT.709 tags."""
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    dur = float(end) - float(start)
    if dur <= 0:
        raise ValueError("Empty highlight")
    fade_out_st = max(0.0, dur - 0.16)

    vf = f"fade=t=in:st=0:d=0.14:color=#04060E,fade=t=out:st={fade_out_st:.3f}:d=0.16:color=#04060E,{BT709_VF}"
    af = f"afade=t=in:st=0:d=0.035,afade=t=out:st={max(0.0, dur - 0.06):.3f}:d=0.06"

    def _run_encode(use_vt: bool) -> subprocess.CompletedProcess[str]:
        codec_args = (
            ["-c:v", "h264_videotoolbox", "-b:v", "11M", "-profile:v", "high", "-allow_sw", "1"]
            if use_vt
            else ["-c:v", "libx264", "-profile:v", "high", "-preset", "fast", "-crf", "18"]
        )
        cmd = [
            "ffmpeg", "-v", "error", "-y",
            "-ss", f"{start:.3f}",
            "-t", f"{dur:.3f}",
            "-i", str(source_mp4),
            "-vf", vf,
            "-af", af,
            *codec_args,
            "-pix_fmt", "yuv420p",
            *BT709_FFMPEG_FLAGS,
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart+write_colr",
            str(out_mp4),
        ]
        return subprocess.run(cmd, capture_output=True, text=True, check=False)

    use_vt = has_h264_videotoolbox()
    codec = "h264_videotoolbox" if use_vt else "libx264"
    res = _run_encode(use_vt)
    if res.returncode != 0 and use_vt:
        codec = "libx264"
        res = _run_encode(False)
    if res.returncode != 0:
        raise RuntimeError(f"Failed to cut highlight clip ({res.returncode}): {res.stderr}")

    if cover_png and Path(cover_png).is_file():
        try:
            from vagent.render.engine import embed_artwork
            embed_artwork(out_mp4, Path(cover_png))
        except Exception:
            pass

    return {"path": str(out_mp4), "duration": round(dur, 3), "codec": codec}


def _load_layout_segments(
    folder: Path,
    lang: str,
    stage_mp4: Path | None = None,
) -> list[dict[str, Any]]:
    """Load director layout_segments from speech_plan.json when available."""
    candidates: list[Path] = []
    if stage_mp4 is not None:
        candidates.append(Path(stage_mp4).parent / "speech_plan.json")
    candidates.extend([
        folder / "robot2" / f"three3d_stage_{lang}" / "speech_plan.json",
        folder / "robot2" / f"three3d_cache_{lang}" / "speech_plan.json",
    ])
    for cand in candidates:
        if not cand.is_file():
            continue
        try:
            data = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
        segs = data.get("layout_segments")
        if isinstance(segs, list) and segs:
            return segs
    return []


def _pick_hero_timestamp(
    timeline: dict[str, Any],
    *,
    layout_segments: list[dict[str, Any]] | None = None,
) -> float:
    """Pick a clean standing-and-speaking timestamp that avoids editorial/holo headlines."""
    dur = float(timeline.get("duration") or 10.0)
    safe_max = max(0.5, dur - 2.0)

    # 1. Prefer an explicit sky_stage segment (then ted_closeup), strictly skipping editorial & holo_split
    if layout_segments:
        for preferred in ("sky_stage", "ted_closeup"):
            for seg in layout_segments:
                if str(seg.get("mode") or "").lower() != preferred:
                    continue
                st = max(0.0, float(seg.get("start", 0.0)))
                en = min(safe_max, float(seg.get("end", 0.0)))
                if en - st >= 1.2:
                    # Pick a settled moment after the mode transition settles (~0.6s in or 35% through)
                    cand = min(en - 0.4, max(st + 0.6, st + (en - st) * 0.35))
                    return round(max(0.0, min(safe_max, cand)), 3)

    # 2. Fallback without speech_plan: skip Shot 0 (default Mode A editorial hook) so CTR covers never overlap headlines
    shots = timeline.get("shots") or []
    if len(shots) >= 2:
        for idx in range(1, len(shots)):
            sh = shots[idx]
            mode = str(sh.get("layout_mode") or "").strip().lower()
            if mode in {"editorial", "mode_a", "fullscreen", "full_screen", "holo_split", "mode_d", "split", "holo"}:
                continue
            diag = sh.get("diagram_zh") or sh.get("diagram_en") or {}
            if idx == 1 and str(diag.get("kind") or "").strip().lower() == "comparison_split" and len(shots) >= 3:
                continue
            st = float(sh.get("start", 0.0))
            en = min(safe_max, float(sh.get("end", st + 3.0)))
            if en - st >= 1.2:
                return round(max(0.0, min(safe_max, st + (en - st) * 0.45)), 3)

    s0_end = float(shots[0].get("end", 0.0)) if shots else 0.0
    fallback = max(s0_end + 0.8, dur * 0.28) if dur > s0_end + 2.5 else dur * 0.5
    return round(min(fallback, safe_max), 3)


def extract_hero_stage_frame(
    video_path: Path,
    timestamp: float,
    out_png: Path,
) -> Path:
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-ss", f"{max(0.0, float(timestamp)):.3f}",
            "-i", str(video_path),
            "-frames:v", "1",
            str(out_png),
        ],
        check=True,
    )
    return out_png


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _format_duration_badge(seconds: float) -> str:
    sec = max(1, int(round(seconds)))
    return f"{sec // 60}:{sec % 60:02d}"


def _derive_cover_copy(
    timeline: dict[str, Any],
    *,
    lang: str,
    beats_mod: Any = None,
    highlight_meta: dict[str, Any] | None = None,
) -> dict[str, str]:
    from story.captions import cover_labels
    cover = cover_labels(timeline, lang)
    title = str(cover.get("title") or "").strip()
    subtitle = str(cover.get("subtitle") or "").strip()
    kicker = cover.get("kicker") or getattr(beats_mod, "COVER_KICKER", None)
    if isinstance(kicker, dict):
        kicker = kicker.get(lang) or kicker.get("zh") or kicker.get("en")
    kicker_str = str(kicker or "").strip()
    if not kicker_str:
        kicker_str = ("观点与生活" if lang == "zh" else "PERSPECTIVES") if cover.get("question") else (
            "深度洞察 · 必看" if lang == "zh" else "KEY INSIGHT")
    hook = str((highlight_meta or {}).get("hook_line") or subtitle or "").strip()
    if cover.get("question"):
        hook = subtitle
    if not title:
        title = hook[:20] if hook else ("深度思考" if lang == "zh" else "Deep Insight")
    if not subtitle and hook and hook != title:
        subtitle = hook
    return {
        "kicker": kicker_str,
        "title": title,
        "subtitle": subtitle,
        "hook": hook,
    }


def render_ctr_cover_variants(
    base_frame_png: Path,
    timeline: dict[str, Any],
    out_dir: Path,
    *,
    lang: str = "zh",
    beats_mod: Any = None,
    highlight_meta: dict[str, Any] | None = None,
    has_clean_stage_bg: bool = True,
) -> list[Path]:
    """Render 2 distinct high-CTR 1080x1920 thumbnail variants over a clean 3D IP protagonist hero frame."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bg_surf = cairo.ImageSurface.create_from_png(str(base_frame_png))
    W, H = bg_surf.get_width(), bg_surf.get_height()
    u = min(W, H) / 1080.0
    copy_data = _derive_cover_copy(timeline, lang=lang, beats_mod=beats_mod, highlight_meta=highlight_meta)
    duration_s = float(timeline.get("duration") or 0.0)

    out_a = out_dir / f"cover_ctr_a_{lang}.png"
    out_b = out_dir / f"cover_ctr_b_{lang}.png"

    # =====================================================================
    # Variant A: High-Impact Feed Poster (Amber/Gold Eyebrow Pill + Giant 2-Tone Headline)
    # Optimized for Xiaohongshu / WeChat Channels grid scroll-stop!
    # =====================================================================
    surf_a = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf_a)
    cr.set_source_surface(bg_surf, 0, 0)
    cr.paint()

    # Upper readability scrim (stronger if source wasn't clean stage_3d.mp4 so old overlays disappear)
    top_scrim = cairo.LinearGradient(0, 0, 0, H * 0.56)
    top_a = 0.88 if not has_clean_stage_bg else 0.72
    top_scrim.add_color_stop_rgba(0.0, 0.02, 0.03, 0.09, top_a)
    top_scrim.add_color_stop_rgba(0.68, 0.03, 0.04, 0.11, top_a * 0.72)
    top_scrim.add_color_stop_rgba(1.0, 0.03, 0.04, 0.11, 0.0)
    cr.set_source(top_scrim)
    cr.rectangle(0, 0, W, H * 0.58)
    cr.fill()

    # Subtle bottom dark gradient to frame the punchy bottom subtitle bar cleanly
    bot_scrim = cairo.LinearGradient(0, H * 0.76, 0, H)
    bot_scrim.add_color_stop_rgba(0.0, 0.015, 0.02, 0.06, 0.0)
    bot_scrim.add_color_stop_rgba(0.55, 0.015, 0.02, 0.06, 0.78)
    bot_scrim.add_color_stop_rgba(1.0, 0.01, 0.015, 0.04, 0.94)
    cr.set_source(bot_scrim)
    cr.rectangle(0, H * 0.75, W, H * 0.25)
    cr.fill()

    # Soft golden spotlight aura behind the 3D IP protagonist so it pops in tiny feed thumbnails
    aura = cairo.RadialGradient(W * 0.5, H * 0.63, 20 * u, W * 0.5, H * 0.63, 340 * u)
    aura.add_color_stop_rgba(0.0, 1.0, 0.84, 0.45, 0.16)
    aura.add_color_stop_rgba(0.6, 0.40, 0.78, 1.0, 0.07)
    aura.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
    cr.set_source(aura)
    cr.paint()

    cx = W * 0.5
    safe_w = W * 0.84

    # Vibrant Coral-Amber Eyebrow Pill
    kicker_txt = copy_data["kicker"]
    k_size = 32 * u
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(k_size)
    kw = cr.text_extents(kicker_txt).x_advance
    pill_w = min(safe_w * 0.78, kw + 64 * u)
    pill_h = 62 * u
    pill_x = cx - pill_w * 0.5
    pill_y = H * 0.135
    _rounded_rect(cr, pill_x, pill_y, pill_w, pill_h, pill_h * 0.5)
    pg = cairo.LinearGradient(pill_x, pill_y, pill_x + pill_w, pill_y + pill_h)
    pg.add_color_stop_rgba(0.0, 0.98, 0.62, 0.18, 0.96)
    pg.add_color_stop_rgba(1.0, 0.94, 0.36, 0.24, 0.96)
    cr.set_source(pg)
    cr.fill()
    text(cr, kicker_txt, k_size, cx, pill_y + pill_h * 0.52, (1.0, 0.99, 0.96, 1.0), a=1.0,
         weight=cairo.FONT_WEIGHT_BOLD, shadow=False)

    # Oversized 2-Tone Punch Headline (Line 1 Crisp Snow-White, Line 2 Electric Gold!)
    title_rows, t_size = quote_lines(cr, copy_data["title"], safe_w, (132 if lang == "zh" else 118) * u)
    # A large white robot may fill the usual lower-third capsule. Keep the label up with the headline.
    from PIL import Image
    with Image.open(base_frame_png) as hero:
        band = hero.crop((int(W*.37), int(H*.78), int(W*.63), int(H*.84))).convert("L")
        close_actor = sum(band.histogram()[205:]) > .08 * band.width * band.height
    t_size = min(t_size, H * (.181 if close_actor else .235) / (1.26 * len(title_rows)))
    t_top = pill_y + pill_h + 52 * u
    for idx_r, row in enumerate(title_rows):
        col = GOLD if (idx_r == len(title_rows) - 1 and len(title_rows) > 1) or len(title_rows) == 1 else WHITE
        text(
            cr,
            row,
            t_size,
            cx,
            t_top + t_size * 0.62 + idx_r * t_size * 1.26,
            col,
            a=1.0,
            weight=cairo.FONT_WEIGHT_BOLD,
            glow=0.95 if col is GOLD else 0.35,
        )

    # Bottom Hook Callout Capsule (safe above mobile UI bar)
    sub_txt = copy_data["subtitle"] or copy_data["hook"]
    if sub_txt:
        s_rows, s_size = smart_fit_rows(cr, sub_txt, 42 * u, W * 0.80)
        s_rows = s_rows[:2]
        line_h = s_size * 1.32
        box_h = len(s_rows) * line_h + 36 * u
        box_w = W * 0.86
        box_x = cx - box_w * 0.5
        box_y = (t_top + len(title_rows)*t_size*1.26 + 19*u if close_actor else H * 0.805 - box_h * 0.5)
        _rounded_rect(cr, box_x, box_y, box_w, box_h, 22 * u)
        cr.set_source_rgba(0.03, 0.05, 0.12, 0.82)
        cr.fill_preserve()
        cr.set_line_width(2.4 * u)
        cr.set_source_rgba(GOLD[0], GOLD[1], GOLD[2], 0.72)
        cr.stroke()
        for idx_s, srow in enumerate(s_rows):
            text(cr, srow, s_size, cx, box_y + 24 * u + s_size * 0.75 + idx_s * line_h,
                 WHITE, a=0.98, weight=cairo.FONT_WEIGHT_BOLD)

    surf_a.flush()
    surf_a.write_to_png(str(out_a))

    # =====================================================================
    # Variant B: Obsidian-Glass Editorial Magazine Card (Clean Authority + Curiosity Hook)
    # Optimized for X / YouTube Shorts / Knowledge IP Branding!
    # =====================================================================
    surf_b = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf_b)
    cr.set_source_surface(bg_surf, 0, 0)
    cr.paint()

    # Subtle ambient dark top edge so card glows sharply
    top_dim = cairo.LinearGradient(0, 0, 0, H * 0.45)
    top_dim.add_color_stop_rgba(0.0, 0.02, 0.03, 0.08, 0.58 if has_clean_stage_bg else 0.84)
    top_dim.add_color_stop_rgba(1.0, 0.02, 0.03, 0.08, 0.0)
    cr.set_source(top_dim)
    cr.rectangle(0, 0, W, H * 0.48)
    cr.fill()

    card_w = W * 0.86
    card_x = (W - card_w) * 0.5
    card_y = H * 0.145
    t_rows_b, t_size_b = quote_lines(cr, copy_data["title"], card_w - 84 * u, (104 if lang == "zh" else 92) * u)
    hook_txt = copy_data["hook"] if copy_data["hook"] and copy_data["hook"] != copy_data["title"] else copy_data["subtitle"]
    h_rows_b, h_size_b = (
        smart_fit_rows(cr, hook_txt, 38 * u, card_w - 96 * u) if hook_txt else ([], 38 * u)
    )
    h_rows_b = h_rows_b[:2]
    t_size_b = min(t_size_b, (H * .36 - 210*u - len(h_rows_b)*h_size_b*1.36)/(1.28*len(t_rows_b)))

    card_h = (
        76 * u
        + len(t_rows_b) * t_size_b * 1.28
        + (44 * u + len(h_rows_b) * h_size_b * 1.36 if h_rows_b else 12 * u)
        + 76 * u
    )
    card_h = min(card_h, H * 0.36)

    # Card drop shadow
    _rounded_rect(cr, card_x + 8 * u, card_y + 14 * u, card_w, card_h, 30 * u)
    cr.set_source_rgba(0.0, 0.01, 0.04, 0.52)
    cr.fill()

    # Frosted dark obsidian card body
    _rounded_rect(cr, card_x, card_y, card_w, card_h, 30 * u)
    cg = cairo.LinearGradient(card_x, card_y, card_x, card_y + card_h)
    cg.add_color_stop_rgba(0.0, 0.05, 0.08, 0.17, 0.88)
    cg.add_color_stop_rgba(1.0, 0.03, 0.05, 0.12, 0.92)
    cr.set_source(cg)
    cr.fill_preserve()

    # Cyan-to-Gold precision luminous border
    bg_b = cairo.LinearGradient(card_x, card_y, card_x + card_w, card_y + card_h)
    bg_b.add_color_stop_rgba(0.0, 0.42, 0.84, 1.0, 0.85)
    bg_b.add_color_stop_rgba(0.55, GOLD[0], GOLD[1], GOLD[2], 0.82)
    bg_b.add_color_stop_rgba(1.0, 0.42, 0.84, 1.0, 0.65)
    cr.set_line_width(2.6 * u)
    cr.set_source(bg_b)
    cr.stroke()

    # Top gold accent bar inside card
    bar_w = 136 * u
    _rounded_rect(cr, cx - bar_w * 0.5, card_y + 22 * u, bar_w, 6 * u, 3 * u)
    cr.set_source_rgba(GOLD[0], GOLD[1], GOLD[2], 0.92)
    cr.fill()

    # Card eyebrow kicker
    text(cr, copy_data["kicker"], 28 * u, cx, card_y + 58 * u, (0.58, 0.88, 1.0, 1.0),
         a=0.95, weight=cairo.FONT_WEIGHT_BOLD, shadow=False)

    # Card bold title
    cur_y = card_y + 92 * u
    for idx_r, row in enumerate(t_rows_b):
        col = GOLD if idx_r == 0 else WHITE
        text(cr, row, t_size_b, cx, cur_y + t_size_b * 0.62 + idx_r * t_size_b * 1.28,
             col, a=1.0, weight=cairo.FONT_WEIGHT_BOLD, glow=0.72 if col is GOLD else 0.15)
    cur_y += len(t_rows_b) * t_size_b * 1.28 + 16 * u

    # Tapered divider + curiosity hook quote
    if h_rows_b:
        dw = card_w * 0.42
        dg = cairo.LinearGradient(cx - dw * 0.5, cur_y, cx + dw * 0.5, cur_y)
        dg.add_color_stop_rgba(0.0, GOLD[0], GOLD[1], GOLD[2], 0.0)
        dg.add_color_stop_rgba(0.5, GOLD[0], GOLD[1], GOLD[2], 0.72)
        dg.add_color_stop_rgba(1.0, GOLD[0], GOLD[1], GOLD[2], 0.0)
        cr.set_source(dg)
        cr.set_line_width(2.0 * u)
        cr.move_to(cx - dw * 0.5, cur_y)
        cr.line_to(cx + dw * 0.5, cur_y)
        cr.stroke()
        cur_y += 24 * u
        for idx_h, hrow in enumerate(h_rows_b):
            text(cr, hrow, h_size_b, cx, cur_y + h_size_b * 0.65 + idx_h * h_size_b * 1.36,
                 (0.90, 0.94, 1.0, 1.0), a=0.94, shadow=False)

    # Bottom-right sleek duration badge inside card (vector Cairo play triangle -> zero font glyph issues!)
    if duration_s >= 1.0:
        badge_txt = _format_duration_badge(duration_s)
        bw, bh = 134 * u, 42 * u
        bx, by = card_x + card_w - bw - 26 * u, card_y + card_h - bh - 18 * u
        _rounded_rect(cr, bx, by, bw, bh, bh * 0.5)
        cr.set_source_rgba(GOLD[0], GOLD[1], GOLD[2], 0.22)
        cr.fill_preserve()
        cr.set_line_width(1.5 * u)
        cr.set_source_rgba(GOLD[0], GOLD[1], GOLD[2], 0.72)
        cr.stroke()
        # Crisp vector play icon
        tri_x = bx + 26 * u
        tri_cy = by + bh * 0.5
        tri_r = 7.5 * u
        cr.move_to(tri_x - tri_r * 0.6, tri_cy - tri_r)
        cr.line_to(tri_x + tri_r * 1.1, tri_cy)
        cr.line_to(tri_x - tri_r * 0.6, tri_cy + tri_r)
        cr.close_path()
        cr.set_source_rgba(GOLD[0], GOLD[1], GOLD[2], 0.98)
        cr.fill()
        text(cr, badge_txt, 24 * u, bx + bw * 0.5 + 11 * u, by + bh * 0.52, GOLD, a=0.98,
             weight=cairo.FONT_WEIGHT_BOLD, shadow=False)

    surf_b.flush()
    surf_b.write_to_png(str(out_b))
    return [out_a, out_b]


def _load_beats_if_present(folder: Path) -> Any:
    beats_path = folder / "robot2/beats.py"
    if not beats_path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("beats", beats_path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def generate_episode_derivatives(
    folder: Path,
    *,
    lang: str = "zh",
    source_mp4: Path | None = None,
    stage_mp4: Path | None = None,
    timeline: dict[str, Any] | None = None,
    beats_mod: Any = None,
    min_clip_s: float = 15.0,
    max_clip_s: float = 25.0,
    output_dir: Path | None = None,
    hero_png: Path | None = None,
) -> dict[str, Any]:
    """Generate 1 viral 15-25s highlight clip + 2 high-CTR thumbnail variants for an episode."""
    t0 = time.perf_counter()
    folder = Path(folder).resolve()
    tag = "" if lang == "zh" else f"_{lang}"
    if source_mp4 is None:
        cand_r2 = folder / "robot2" / f"robot2{tag}_portrait.mp4"
        cand_root = folder / f"robot2{tag}_portrait.mp4"
        source_mp4 = cand_r2 if cand_r2.is_file() else cand_root
    source_mp4 = Path(source_mp4)
    if not source_mp4.is_file():
        raise FileNotFoundError(f"Source portrait MP4 not found: {source_mp4}")

    if timeline is None:
        timeline = (merged_timeline(folder, lang) if (folder / "storyboard.json").is_file()
                    else json.loads((folder / f"timeline{tag}.json").read_text()))
        # Archived timelines predate FAST_HOOK trimming. Accept only a matching measured duration.
        seconds = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
            "format=duration", "-of", "csv=p=0", str(source_mp4)]))
        subs = timeline["shots"][0].get("subs") or []
        shift = subs[0]["start"] - .28 if subs else 0
        delta = timeline["duration"] - seconds
        if abs(delta) > .08:
            if shift <= .1 or abs(delta-shift) > .08:
                raise ValueError("Timeline and source duration differ. Supply an aligned timeline.")
            from .robot_story import clip_timeline
            timeline = clip_timeline(timeline, shift, timeline["duration"])
    if beats_mod is None:
        beats_mod = _load_beats_if_present(folder)

    out_dir = Path(output_dir).resolve() if output_dir else folder / "robot2" / "derivatives"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Pick best 15-25s golden-quote window
    from .highlights import verify_tail
    import soundfile as sf
    from vagent.tts.base import SR
    voice_file = folder / "build" / f"voice{tag}.wav"
    voice = None
    if voice_file.is_file() and timeline.get("sentences"):
        samples, rate = sf.read(voice_file, dtype="float32")
        if rate == SR and samples.ndim == 1:
            voice = samples
    timeline = {**timeline, "lang": lang}
    highlight_meta = pick_best_highlight_window(timeline, min_s=min_clip_s, max_s=max_clip_s, voice=voice)

    # 2. Extract clean hero frame (prefer stage_mp4 if present so top area is 100% clutter-free!)
    layout_segments = _load_layout_segments(folder, lang, stage_mp4=stage_mp4)
    hero_ts = _pick_hero_timestamp(timeline, layout_segments=layout_segments)
    has_clean_stage = stage_mp4 is not None and Path(stage_mp4).is_file()
    hero_src = Path(stage_mp4) if has_clean_stage else source_mp4

    with tempfile.TemporaryDirectory(prefix="vagent-deriv-") as tmp:
        hero_frame = hero_png or extract_hero_stage_frame(hero_src, hero_ts, Path(tmp) / "hero_frame.png")
        covers = render_ctr_cover_variants(
            hero_frame,
            timeline,
            out_dir,
            lang=lang,
            beats_mod=beats_mod,
            highlight_meta=highlight_meta,
            has_clean_stage_bg=has_clean_stage,
        )

    # 3. Cut standalone 15-25s highlight clip & embed Variant A as crisp social preview artwork
    clip_out = out_dir / f"highlight_clip_{lang}.mp4"
    clip_stats = cut_highlight_clip(
        source_mp4,
        clip_out,
        start=highlight_meta["start"],
        end=highlight_meta["end"],
        cover_png=covers[0],
    )

    highlight_meta["audio_check"] = verify_tail(clip_out, highlight_meta, voice, timeline.get("voice_offset", 0))
    meta_out = out_dir / f"highlight_meta_{lang}.json"
    full_meta = {
        **highlight_meta,
        "lang": lang,
        "source_mp4": str(source_mp4),
        "highlight_mp4": str(clip_out),
        "covers": [str(p) for p in covers],
        "codec": clip_stats["codec"],
        "elapsed_s": round(time.perf_counter() - t0, 3),
    }
    portable = dict(full_meta, source_mp4=os.path.relpath(source_mp4, out_dir),
                    highlight_mp4=clip_out.name, covers=[p.name for p in covers])
    meta_out.write_text(json.dumps(portable, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return full_meta


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Generate 15-25s viral highlight clip + 2 CTR covers.")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--lang", choices=["zh", "en", "all"], default="all")
    ap.add_argument("--source-mp4", type=Path, default=None)
    ap.add_argument("--stage-mp4", type=Path, default=None)
    ap.add_argument("--min-s", type=float, default=15.0)
    ap.add_argument("--max-s", type=float, default=25.0)
    args = ap.parse_args(argv)

    folder = args.folder.resolve()
    langs = ["zh", "en"] if args.lang == "all" else [args.lang]
    for lang in langs:
        tag = "" if lang == "zh" else f"_{lang}"
        if args.source_mp4 and len(langs) == 1:
            mp4 = args.source_mp4
        else:
            cand_r2 = folder / "robot2" / f"robot2{tag}_portrait.mp4"
            cand_root = folder / f"robot2{tag}_portrait.mp4"
            mp4 = cand_r2 if cand_r2.is_file() else cand_root
        if not mp4.is_file():
            continue
        res = generate_episode_derivatives(
            folder,
            lang=lang,
            source_mp4=mp4,
            stage_mp4=args.stage_mp4,
            min_clip_s=args.min_s,
            max_clip_s=args.max_s,
        )
        print(
            f"derivatives ({lang}): highlight {res['start']:.1f}s-{res['end']:.1f}s "
            f"({res['duration']:.1f}s, score={res['score']}) -> {res['highlight_mp4']} | "
            f"covers={[Path(p).name for p in res['covers']]} ({res['elapsed_s']}s)",
            flush=True,
        )


if __name__ == "__main__":
    main()
