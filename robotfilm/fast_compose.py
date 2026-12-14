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

import json
import math
import os
import re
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


def _has_opening_editorial(
    segments: list[dict[str, Any]] | None,
    clip_offset: float,
    *,
    cover_end: float | None = None,
) -> bool:
    """An opening editorial layout supplies its own headline, with or without an asset."""
    window_end = (clip_offset + float(cover_end)) if cover_end is not None else (clip_offset + 0.25)
    return any(
        str(seg.get("mode") or "") == "editorial"
        and (
            float(seg.get("start", 99.0)) < window_end
            if cover_end is not None
            else float(seg.get("start", 99.0)) <= window_end
        )
        and float(seg.get("end", 0.0)) > clip_offset
        for seg in segments or []
    )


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


# ─────────────────────────────────────────────────────────────────────────────
# Word-Synced Kinetic Captions (Whisper millisecond `units` -> 1.08x gold active word
# + borderless high-contrast embossed hero display type for quotes & numeric punches)
# ─────────────────────────────────────────────────────────────────────────────

_RE_NUMERIC_TOKEN = re.compile(
    r"(?:20\d{2}年\d{1,2}月(?:\d{1,2}日|底|初)?|明年\d{1,2}月(?:\d{1,2}日|底|初)?|\d{1,2}月\d{1,2}日|"
    r"数以[百千万亿]+计(?:的[\u4e00-\u9fff]{1,3})?|[一二三四五六七八九十百千万\d]+(?:名|位|家|个|倍|年|月|天|小时|分钟|秒)|"
    r"\$\d+(?:\.\d+)?[BMKTbmkt]?|\d+(?:,\d{3})*(?:\.\d+)?%?|"
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,4}\b|"
    r"\b20\d{2}\b)",
    re.I,
)
_ZH_MERGE_PARTICLES = frozenset("的了着地得在和与对是让将把被而也却就都仍仍还")


def is_numeric_punch_token(tok: str) -> bool:
    """Return True if a caption token represents a date, count, percentage, or scale anchor."""
    s = (tok or "").strip()
    if not s:
        return False
    return bool(_RE_NUMERIC_TOKEN.fullmatch(s) or re.search(r"\d|数以[百千万亿]+计|九名|十名|百万|千万|亿", s))


def classify_caption_style(shot: dict[str, Any], sub_text: str) -> str:
    """Choose between restrained frosted-glass kinetic (`standard`) and borderless embossed hero (`quote_hero` | `numeric_hero`)."""
    txt = (sub_text or "").strip()
    if not txt:
        return "standard"
    quote = str(shot.get("quote") or "").strip()
    if quote:
        # Match if sub_text is part of the golden quote (or shares core clause with it)
        clean_q = re.sub(r"[，。！？、,.\s“”\"'：:；;]", "", quote)
        clean_t = re.sub(r"[，。！？、,.\s“”\"'：:；;]", "", txt)
        if clean_t and (clean_t in clean_q or clean_q in clean_t):
            return "quote_hero"
    # High-impact numeric / date burst lines (keep concise lines punchy in borderless embossed hero type)
    if _RE_NUMERIC_TOKEN.search(txt) and len(txt) <= 22:
        return "numeric_hero"
    return "standard"


def tokenize_caption_text(text_s: str, lang: str = "zh") -> list[str]:
    """Split a caption line into natural spoken kinetic tokens while keeping dates/numbers intact."""
    s = (text_s or "").strip()
    if not s:
        return []
    is_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in s)
    if not is_cjk or str(lang).lower().startswith("en"):
        # English / Latin: word-level tokens preserving single trailing space for layout fidelity
        raw = re.findall(r"\S+", s)
        return [tok + (" " if idx < len(raw) - 1 else "") for idx, tok in enumerate(raw)]

    # Protect numeric/date/actor spans before jieba segmentation so `2027年1月底` / `12月3日` stay atomic
    from .compose import _get_jieba

    jb = _get_jieba()
    chunks: list[str] = []
    cursor = 0
    for m in _RE_NUMERIC_TOKEN.finditer(s):
        if m.start() > cursor:
            seg = s[cursor:m.start()]
            if jb is not None:
                chunks.extend(tok for tok in jb.lcut(seg, HMM=True) if tok)
            else:
                chunks.extend(re.findall(r"[\u4e00-\u9fff]{1,2}|[A-Za-z0-9]+|\s+|[^\s]", seg))
        chunks.append(m.group(0))
        cursor = m.end()
    if cursor < len(s):
        seg = s[cursor:]
        if jb is not None:
            chunks.extend(tok for tok in jb.lcut(seg, HMM=True) if tok)
        else:
            chunks.extend(re.findall(r"[\u4e00-\u9fff]{1,2}|[A-Za-z0-9]+|\s+|[^\s]", seg))

    # Merge stray single-char particles / whitespace onto adjacent tokens so highlight cadence feels calm & natural
    merged: list[str] = []
    for tok in chunks:
        if not tok:
            continue
        if merged and (tok.isspace() or (len(tok) == 1 and tok in _ZH_MERGE_PARTICLES and len(merged[-1]) <= 4)):
            merged[-1] = merged[-1] + tok
        elif merged and len(merged[-1]) == 1 and merged[-1] in _ZH_MERGE_PARTICLES and not is_numeric_punch_token(tok):
            merged[-1] = merged[-1] + tok
        else:
            merged.append(tok)
    return merged


def _extract_whisper_units_for_shot(
    film: Any,
    shot_id: Any,
    *,
    clip_start: float = 0.0,
) -> list[tuple[float, float, str]]:
    """Return sorted `(t_start, t_end, text)` Whisper alignment units in clip time for `shot_id`."""
    tl = getattr(film, "tl", None) or {}
    sentences = tl.get("sentences") or []
    if not sentences:
        return []
    sr = float(tl.get("sample_rate") or 48000.0)
    out: list[tuple[float, float, str]] = []
    for sent in sentences:
        sids = sent.get("shot_ids") or []
        if shot_id not in sids:
            continue
        base_t = float(sent.get("start_sample", 0)) / sr - float(clip_start)
        for u in sent.get("units") or []:
            u0 = base_t + float(u.get("start", 0.0))
            u1 = base_t + float(u.get("end", u.get("start", 0.0) + 0.08))
            if u1 < u0:
                u1 = u0 + 0.04
            out.append((u0, u1, str(u.get("text") or "")))
    out.sort(key=lambda item: item[0])
    return out


def align_caption_tokens(
    film: Any,
    shot_idx: int,
    sub: dict[str, Any],
    *,
    clip_start: float = 0.0,
) -> list[dict[str, Any]]:
    """Map tokenized caption words onto Whisper millisecond `units` inside `[sub.start, sub.end]`."""
    sub_text = str(sub.get("text") or "").strip()
    t0 = float(sub.get("start", 0.0))
    t1 = float(sub.get("end", t0 + 0.5))
    if not sub_text or t1 <= t0:
        return []

    lang = str(getattr(film, "lang", "zh"))
    tokens = tokenize_caption_text(sub_text, lang=lang)
    if not tokens:
        return []

    shot = film.shots[shot_idx] if 0 <= shot_idx < len(film.shots) else {}
    units = _extract_whisper_units_for_shot(film, shot.get("id"), clip_start=clip_start)
    # Filter Whisper units overlapping this subtitle cue window
    win_units = [u for u in units if u[1] >= t0 - 0.14 and u[0] <= t1 + 0.14]

    weights = [max(1, len(tok.strip())) for tok in tokens]
    total_w = float(sum(weights))
    aligned: list[dict[str, Any]] = []

    if win_units:
        # Map tokens proportionally across sorted Whisper units inside this cue so speech pauses
        # and cadence bursts are tracked faithfully even across digit <-> Chinese numeral forms
        n_u = len(win_units)
        acc = 0.0
        for idx, (tok, w) in enumerate(zip(tokens, weights)):
            u_start_i = min(n_u - 1, int(math.floor((acc / total_w) * n_u)))
            acc += w
            u_end_i = min(n_u - 1, max(u_start_i, int(math.ceil((acc / total_w) * n_u)) - 1))
            tok_s = max(t0, min(t1, win_units[u_start_i][0]))
            tok_e = max(tok_s + 0.05, min(t1, win_units[u_end_i][1]))
            if idx == 0:
                tok_s = t0
            if idx == len(tokens) - 1:
                tok_e = t1
            aligned.append({
                "text": tok,
                "start": round(tok_s, 4),
                "end": round(tok_e, 4),
                "is_numeric": is_numeric_punch_token(tok),
            })
        # Ensure contiguous monotonic handoff between consecutive tokens (no dead flicker gaps)
        for idx in range(len(aligned) - 1):
            mid = max(aligned[idx]["start"] + 0.04, aligned[idx + 1]["start"])
            aligned[idx]["end"] = round(min(t1, mid), 4)
            aligned[idx + 1]["start"] = aligned[idx]["end"]
    else:
        acc = 0.0
        span = max(0.05, t1 - t0)
        for tok, w in zip(tokens, weights):
            tok_s = t0 + span * (acc / total_w)
            acc += w
            tok_e = t0 + span * (acc / total_w)
            aligned.append({
                "text": tok,
                "start": round(tok_s, 4),
                "end": round(tok_e, 4),
                "is_numeric": is_numeric_punch_token(tok),
            })
    return aligned


def _kinetic_captions_enabled(film: Any, kinetic_captions: bool | None) -> bool:
    if kinetic_captions is not None:
        return bool(kinetic_captions)
    ep = getattr(film, "ep", None)
    if ep is not None and getattr(ep, "KINETIC_CAPTIONS", None) is not None:
        return bool(getattr(ep, "KINETIC_CAPTIONS"))
    # Default off: clean static borderless subtitles (no kinetic pop/moving-pill animation)
    return False


def _build_kinetic_plan(film: Any, *, clip_start: float = 0.0) -> dict[tuple[int, int], dict[str, Any]]:
    """Precompute aligned kinetic tokens and style mode for every `(shot_idx, sub_idx)` cue."""
    plan: dict[tuple[int, int], dict[str, Any]] = {}
    for j, shot in enumerate(film.shots):
        for k_idx, sub in enumerate(shot.get("subs") or []):
            tokens = align_caption_tokens(film, j, sub, clip_start=clip_start)
            style = classify_caption_style(shot, str(sub.get("text") or ""))
            plan[(j, k_idx)] = {"tokens": tokens, "style": style}
    return plan


KINETIC_POP_DUR = 0.145
KINETIC_POP_STEPS: tuple[float, ...] = (0.04, 0.08, 0.135)
KINETIC_HOOK_PUNCH_S = 3.0


def caption_spring_ease(u: float, *, damping: float = 17.0, stiffness: float = 240.0) -> float:
    """Remotion-style damped spring curve for moving-pill glide & popping-word overshoot (``0 -> ~1.09 -> 1``)."""
    t = float(u)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    horizon = 0.72
    w0 = math.sqrt(max(1.0, float(stiffness)))
    zeta = max(0.1, min(0.95, float(damping) / (2.0 * w0)))
    wd = w0 * math.sqrt(1.0 - zeta * zeta)

    def _raw(tau: float) -> float:
        env = math.exp(-zeta * w0 * tau)
        return 1.0 - env * (math.cos(wd * tau) + (zeta / math.sqrt(1.0 - zeta * zeta)) * math.sin(wd * tau))

    raw = _raw(t * horizon)
    raw_end = _raw(horizon)
    return raw + (1.0 - raw_end) * (t ** 3)


def _kinetic_caption_style(film: Any) -> str:
    ep = getattr(film, "ep", None)
    raw = str(getattr(ep, "KINETIC_CAPTION_STYLE", "moving_pill") or "moving_pill").strip().lower()
    return raw if raw in {"moving_pill", "classic"} else "moving_pill"


def _kinetic_hook_punch_s(film: Any) -> float:
    ep = getattr(film, "ep", None)
    try:
        return max(0.0, float(getattr(ep, "KINETIC_HOOK_PUNCH_S", KINETIC_HOOK_PUNCH_S)))
    except (TypeError, ValueError):
        return KINETIC_HOOK_PUNCH_S


def _is_opening_hook_punch(film: Any, t: float, shot_idx: int, avoid_bottom_right_pip: bool) -> bool:
    """First ~3s opening hook (especially Mode A editorial) gets bold Remotion popping-word punch."""
    punch_s = _kinetic_hook_punch_s(film)
    return punch_s > 0.0 and float(t) < punch_s and (avoid_bottom_right_pip or shot_idx == 0)


def _token_spring_phase(tokens: list[dict[str, Any]], active_idx: int, t: float) -> int:
    """Quantize elapsed time inside the active word into 4 motion phases (0=launch, 1=peak, 2=rebound, 3=settled)."""
    if active_idx < 0 or active_idx >= len(tokens):
        return 3
    dt = max(0.0, float(t) - float(tokens[active_idx]["start"]))
    if dt < KINETIC_POP_STEPS[0]:
        return 0
    if dt < KINETIC_POP_STEPS[1]:
        return 1
    if dt < KINETIC_POP_STEPS[2]:
        return 2
    return 3


def compute_moving_pill_box(
    cur_slot: dict[str, float],
    prev_slot: dict[str, float] | None,
    u_spring: float,
    *,
    pad_x: float,
    pad_y: float,
) -> tuple[float, float, float, float]:
    """Compute smoothly gliding/morphing Moving Pill rect ``(x, y, w, h)`` around active word."""
    sp = caption_spring_ease(u_spring)
    cur_w = float(cur_slot["adv"]) + pad_x * 2.0
    cur_h = float(cur_slot["size"]) + pad_y * 2.0
    cur_cx = float(cur_slot["cx"])
    cur_cy = float(cur_slot["cy"])

    if prev_slot is not None and abs(float(prev_slot["cy"]) - cur_cy) < float(cur_slot["size"]) * 0.5:
        prev_w = float(prev_slot["adv"]) + pad_x * 2.0
        prev_cx = float(prev_slot["cx"])
        pill_cx = prev_cx + (cur_cx - prev_cx) * sp
        pill_w = max(20.0, prev_w + (cur_w - prev_w) * sp)
        pill_h = cur_h
    else:
        # First word on a new row: spring-pop smoothly open right in place
        pop_scale = 0.74 + 0.26 * sp
        pill_cx = cur_cx
        pill_w = max(20.0, cur_w * pop_scale)
        pill_h = max(18.0, cur_h * pop_scale)

    return (pill_cx - pill_w * 0.5, cur_cy - pill_h * 0.5, pill_w, pill_h)


def _draw_rounded_rect_path(cr: cairo.Context, x: float, y: float, w: float, h: float, radius: float) -> None:
    r = max(0.0, min(float(radius), w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3.0 * math.pi / 2.0)
    cr.close_path()


def _active_token_index(tokens: list[dict[str, Any]], t: float) -> int:
    for idx, tok in enumerate(tokens):
        if float(tok["start"]) <= t < float(tok["end"]):
            return idx
    if tokens and t >= float(tokens[-1]["start"]):
        return len(tokens) - 1
    return -1


def _split_tokens_into_rows(rows: list[str], tokens: list[dict[str, Any]]) -> list[list[tuple[int, dict[str, Any]]]]:
    """Distribute aligned tokens cleanly across wrapped `rows` preserving exact text & token index."""
    if not rows:
        return []
    row_buckets: list[list[tuple[int, dict[str, Any]]]] = [[] for _ in rows]
    r_idx = 0
    rem = rows[0]
    for t_idx, tok in enumerate(tokens):
        piece = tok["text"]
        while r_idx < len(rows) - 1 and not rem.strip():
            r_idx += 1
            rem = rows[r_idx]
        if not rem:
            row_buckets[min(r_idx, len(rows) - 1)].append((t_idx, tok))
            continue
        p_strip = piece.strip()
        r_strip = rem.lstrip()
        if p_strip and r_strip.startswith(p_strip):
            lead_spaces = len(rem) - len(r_strip)
            consume = lead_spaces + len(p_strip)
            # Also swallow trailing space if present on same row
            if piece.endswith(" ") and consume < len(rem) and rem[consume] == " ":
                consume += 1
            row_buckets[r_idx].append((t_idx, tok))
            rem = rem[consume:]
        elif len(piece) <= len(rem):
            row_buckets[r_idx].append((t_idx, tok))
            rem = rem[len(piece):]
        else:
            # Token straddles row wrap: split display text across rows while keeping same active token idx!
            take = len(rem)
            if take > 0:
                row_buckets[r_idx].append((t_idx, {**tok, "text": piece[:take]}))
                leftover = piece[take:]
            else:
                leftover = piece
            if r_idx < len(rows) - 1:
                r_idx += 1
                rem = rows[r_idx]
                if leftover:
                    row_buckets[r_idx].append((t_idx, {**tok, "text": leftover}))
                    rem = rem[len(leftover):] if len(leftover) <= len(rem) else ""
    return row_buckets


def _has_editorial_corner_pip_at(
    segments: list[dict[str, Any]] | None,
    t: float,
    clip_offset: float = 0.0,
) -> bool:
    """Return True when time *t* (clip coords) sits inside a Mode A editorial shot with bottom-right PiP."""
    if not segments:
        return False
    seg_t = float(t) + float(clip_offset)
    for seg in segments:
        if str(seg.get("mode") or "") != "editorial":
            continue
        pip_mode = str(seg.get("pip_mode") or "corner_circle").strip().lower()
        if pip_mode in {"hidden", "top_right_circle"}:
            continue
        st = float(seg.get("start", 0.0))
        en = float(seg.get("end", 0.0))
        if st - 0.05 <= seg_t <= en + 0.05:
            return True
    return False


def draw_kinetic_subtitle_frame(
    cr: cairo.Context,
    film: Any,
    shot_idx: int,
    t: float,
    kinetic_plan: dict[tuple[int, int], dict[str, Any]],
    *,
    avoid_bottom_right_pip: bool = False,
) -> None:
    """Render word-synced kinetic captions (1.08x gold active word + borderless embossed hero quotes/numbers)."""
    from story.render import PORTRAIT_WORDS as PW, SUB_SIZE, quote_lines
    from story.stage import FONT, GOLD, circle, ramp, text as stage_text
    from .compose import smart_fit_rows

    W, H = float(film.W), float(film.H)
    u = float(getattr(film, "u", min(W, H) / 1080.0))
    portrait = bool(getattr(film, "portrait", H > W))
    shot = film.shots[shot_idx]

    # Upper corner badge & upper gold quote (preserved identically when enabled)
    if getattr(film, "show_quotes", True):
        for j in (shot_idx - 1, shot_idx):
            if j < 0 or not film.shots[j].get("quote"):
                continue
            q = film.shots[j]
            t0 = float(q.get("quote_at", q["start"]))
            t1 = max(float(q["end"]), t0 + 2.6)
            a = ramp(t, t0, t0 + 0.7) * (1 - ramp(t, t1 - 0.3, t1 + 0.5))
            if a <= 0:
                continue
            rise = (1 - ramp(t, t0, t0 + 1.0)) * 24 * u
            rows_q, size_q = quote_lines(
                cr, q["quote"], W * (PW["width"] if portrait else 0.86), (92 if portrait else 84) * u
            )
            yq = H * (PW["quote"] if portrait else 0.10) + rise
            for n_i, row_q in enumerate(rows_q):
                stage_text(
                    cr, row_q, size_q, W * PW["x"] if portrait else W / 2,
                    yq + n_i * size_q * 1.3, GOLD, a=a, weight=cairo.FONT_WEIGHT_BOLD, glow=a,
                )

    if shot.get("corner"):
        a_c = ramp(t, shot["start"], shot["start"] + 0.6) * (1 - ramp(t, shot["end"] - 0.4, shot["end"]))
        if a_c > 0:
            x_c, y_c = (W * PW["corner"][0], H * PW["corner"][1]) if portrait else (110 * u, 110 * u)
            circle(cr, x_c, y_c, 44 * u, 3 * u, GOLD, a=a_c)
            number = str("①②③④⑤".index(shot["corner"]) + 1)
            stage_text(cr, number, 50 * u, x_c, y_c - 2 * u, GOLD, a=a_c, weight=cairo.FONT_WEIGHT_BOLD, shadow=False)

    ep = getattr(film, "ep", None)
    default_size = SUB_SIZE["portrait" if portrait else "landscape"]
    base_sub_size = float(getattr(ep, "SUBTITLE_SIZE", default_size)) * u
    width_frac = float(getattr(ep, "SUBTITLE_WIDTH", PW["width"] if portrait else 0.82))
    y_frac = float(getattr(ep, "SUBTITLE_Y", PW["sub"] if portrait else 0.895))
    if portrait and avoid_bottom_right_pip:
        # Lift captions cleanly above the bottom-right Mode A circular PiP ring (top ~0.725*H)
        # while staying comfortably below the upper Editorial subline card (bottom ~0.56*H).
        y_frac = min(y_frac, 0.675)
    center_x = W * (PW["x"] if portrait else 0.5)

    for j in (shot_idx - 1, shot_idx, shot_idx + 1):
        if not 0 <= j < len(film.shots):
            continue
        keys = film.shots[j].get("highlight") or []
        for k_idx, sub in enumerate(film.shots[j].get("subs") or []):
            s0, s1 = float(sub["start"]), float(sub["end"])
            if not (s0 <= t <= s1):
                continue
            info = kinetic_plan.get((j, k_idx)) or {}
            tokens = info.get("tokens") or []
            style = str(info.get("style") or "standard")
            is_hero = style in {"quote_hero", "numeric_hero"}

            # Crisp full alpha inside ffconcat discrete PNGs (avoids faded first/last words)
            a = 1.0
            cap_style = _kinetic_caption_style(film)
            use_moving_pill = cap_style == "moving_pill"
            is_hook = use_moving_pill and _is_opening_hook_punch(film, t, shot_idx, avoid_bottom_right_pip)
            size_mult = 1.18 if is_hook else (1.16 if is_hero else 1.0)
            req_size = base_sub_size * size_mult
            max_w = W * (min(0.90, width_frac + 0.06) if (is_hero or is_hook) else width_frac)
            rows, size = smart_fit_rows(cr, str(sub["text"]), req_size, max_w, keep=keys)
            line_h = size * (1.36 if (is_hero or is_hook) else 1.32)
            base_y = H * y_frac - (len(rows) - 1) * line_h

            # Frosted-glass midnight capsule only when explicitly enabled via SUBTITLE_PANEL = True (default off)
            if not is_hero and getattr(film, "subtitle_panel", False):
                cr.save()
                cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                cr.set_font_size(size)
                widths = [cr.text_extents(row).x_advance for row in rows]
                panel_w = min(W * (0.90 if portrait else 0.82), max(widths) + (68 if use_moving_pill else 56) * u)
                panel_h = len(rows) * line_h + (36 if use_moving_pill else 30) * u
                panel_x = center_x - panel_w / 2.0
                panel_y = base_y - size - (17 if use_moving_pill else 14) * u
                _draw_rounded_rect_path(cr, panel_x, panel_y, panel_w, panel_h, 22 * u)
                cr.set_source_rgba(0.015, 0.028, 0.068, (0.82 if is_hook else 0.74) * a)
                cr.fill_preserve()
                cr.set_line_width((2.0 if is_hook else 1.4) * u)
                if is_hook:
                    cr.set_source_rgba(1.0, 0.82, 0.40, 0.34 * a)
                else:
                    cr.set_source_rgba(0.76, 0.88, 1.0, 0.16 * a)
                cr.stroke()
                cr.restore()

            row_buckets = _split_tokens_into_rows(rows, tokens)
            active_idx = _active_token_index(tokens, t)
            active_dt = (
                max(0.0, float(t) - float(tokens[active_idx]["start"]))
                if 0 <= active_idx < len(tokens)
                else KINETIC_POP_DUR
            )
            u_spring = min(1.0, active_dt / KINETIC_POP_DUR)
            pop_pulse = math.sin(u_spring * math.pi) * (1.0 - 0.35 * u_spring) if use_moving_pill else 0.0

            # Precompute exact unscaled slot geometry across rows for smooth Moving Pill glide
            row_slots: list[list[dict[str, Any]]] = []
            slot_by_tidx: dict[int, dict[str, Any]] = {}
            for r_i, bucket in enumerate(row_buckets):
                if not bucket:
                    row_slots.append([])
                    continue
                y_line = base_y + r_i * line_h
                cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if (is_hero or is_hook) else cairo.FONT_WEIGHT_NORMAL)
                cr.set_font_size(size)
                advances = [cr.text_extents(tok["text"]).x_advance for _, tok in bucket]
                total_row_w = sum(advances)
                cur_x = center_x - total_row_w / 2.0
                slots_here: list[dict[str, Any]] = []
                for (t_idx, tok), adv in zip(bucket, advances):
                    sl = {
                        "t_idx": t_idx,
                        "tok": tok,
                        "x0": cur_x,
                        "adv": adv,
                        "cx": cur_x + adv * 0.5,
                        "cy": y_line - size * 0.37,
                        "y_line": y_line,
                        "size": size,
                    }
                    slots_here.append(sl)
                    if t_idx not in slot_by_tidx:
                        slot_by_tidx[t_idx] = sl
                    cur_x += adv
                row_slots.append(slots_here)

            # Pass 1: Draw Remotion-style Moving Pill smoothly gliding behind the active spoken word
            if use_moving_pill and active_idx in slot_by_tidx:
                cur_sl = slot_by_tidx[active_idx]
                prev_sl = slot_by_tidx.get(active_idx - 1)
                is_cjk_tok = any("\u4e00" <= ch <= "\u9fff" for ch in str(cur_sl["tok"].get("text") or ""))
                pill_pad_x = ((7.5 if is_hook else 6.0) if is_cjk_tok else (13.0 if is_hook else 11.0)) * u
                pill_pad_y = (7.5 if is_hook else 6.0) * u
                px, py, pw, ph = compute_moving_pill_box(
                    cur_sl,
                    prev_sl,
                    u_spring,
                    pad_x=pill_pad_x,
                    pad_y=pill_pad_y,
                )
                pill_r = min(ph * 0.42, (15.0 if is_hook else 13.0) * u)
                cr.save()
                # Soft luminous outer glow halo behind the moving pill
                _draw_rounded_rect_path(cr, px - 4 * u, py - 3 * u, pw + 8 * u, ph + 6 * u, pill_r + 3 * u)
                if is_hook:
                    cr.set_source_rgba(1.0, 0.82, 0.32, (0.28 + 0.14 * pop_pulse) * a)
                elif is_hero:
                    cr.set_source_rgba(1.0, 0.84, 0.38, (0.22 + 0.12 * pop_pulse) * a)
                else:
                    cr.set_source_rgba(0.28, 0.78, 1.0, (0.16 + 0.10 * pop_pulse) * a)
                cr.fill()

                # Crisp moving pill body + luminous rim
                _draw_rounded_rect_path(cr, px, py, pw, ph, pill_r)
                if is_hook:
                    # High-contrast viral gold pill (paired with obsidian dark active text!)
                    cr.set_source_rgba(1.0, 0.82, 0.36, 0.96 * a)
                    cr.fill_preserve()
                    cr.set_line_width(1.8 * u)
                    cr.set_source_rgba(1.0, 0.95, 0.74, 0.85 * a)
                    cr.stroke()
                elif is_hero:
                    cr.set_source_rgba(1.0, 0.82, 0.34, 0.28 * a)
                    cr.fill_preserve()
                    cr.set_line_width(2.0 * u)
                    cr.set_source_rgba(1.0, 0.87, 0.48, 0.82 * a)
                    cr.stroke()
                else:
                    cr.set_source_rgba(1.0, 0.83, 0.38, 0.24 * a)
                    cr.fill_preserve()
                    cr.set_line_width(1.6 * u)
                    cr.set_source_rgba(1.0, 0.86, 0.48, 0.76 * a)
                    cr.stroke()
                cr.restore()

            # Pass 2: Draw word tokens on top with Spring Popping-Word overshoot & micro-hop
            for slots_here in row_slots:
                for sl in slots_here:
                    t_idx = sl["t_idx"]
                    tok = sl["tok"]
                    txt = tok["text"]
                    is_active = (t_idx == active_idx)
                    is_key = any(k and k in txt for k in keys) or bool(tok.get("is_numeric"))
                    if is_active:
                        if use_moving_pill:
                            scale = (1.10 + 0.11 * pop_pulse) if is_hook else (1.07 + 0.085 * pop_pulse)
                            lift_y = -(6.5 if is_hook else 4.2) * u * pop_pulse
                        else:
                            scale = 1.08
                            lift_y = 0.0
                    else:
                        scale = 1.0
                        lift_y = 0.0
                    weight = cairo.FONT_WEIGHT_BOLD if (is_hero or is_hook or is_active or is_key) else cairo.FONT_WEIGHT_NORMAL

                    cr.save()
                    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, weight)
                    cr.set_font_size(size)
                    ext = cr.text_extents(txt)
                    cr.translate(sl["cx"], sl["cy"] + lift_y)
                    if scale != 1.0:
                        cr.scale(scale, scale)
                    dx = -ext.x_advance * 0.5
                    dy = size * 0.34

                    if is_active and not is_hook:
                        # Restrained champagne-gold luminous bloom behind currently spoken word
                        for g_r, g_a in ((4.0 * u, 0.15), (1.9 * u, 0.26)):
                            cr.move_to(dx, dy)
                            cr.text_path(txt)
                            cr.set_source_rgba(1.0, 0.84, 0.38, g_a * a)
                            cr.set_line_width(g_r * 2.0)
                            cr.set_line_join(cairo.LINE_JOIN_ROUND)
                            cr.stroke()

                    if is_active and is_hook:
                        # Crisp obsidian dark text on solid champagne-gold viral hook pill (maximum legibility!)
                        cr.move_to(dx, dy)
                        cr.text_path(txt)
                        cr.set_source_rgba(0.03, 0.06, 0.13, a)
                        cr.fill()
                        cr.restore()
                        continue

                    if is_hero:
                        # High-contrast multi-layer embossed shadow + crisp dark bevel contour (no black box!)
                        cr.move_to(dx, dy + 6.5 * u)
                        cr.text_path(txt)
                        cr.set_source_rgba(0.01, 0.02, 0.06, 0.72 * a)
                        cr.fill()

                        cr.move_to(dx, dy + 2.8 * u)
                        cr.text_path(txt)
                        cr.set_source_rgba(0.0, 0.0, 0.0, 0.90 * a)
                        cr.fill()

                        cr.move_to(dx, dy)
                        cr.text_path(txt)
                        cr.set_source_rgba(0.01, 0.02, 0.08, 0.94 * a)
                        cr.set_line_width(max(3.2 * u, size * 0.105))
                        cr.set_line_join(cairo.LINE_JOIN_ROUND)
                        cr.stroke()
                    else:
                        # Subtle crisp dark contour inside frosted glass capsule
                        cr.move_to(dx, dy + 1.5 * u)
                        cr.text_path(txt)
                        cr.set_source_rgba(0.01, 0.02, 0.06, 0.65 * a)
                        cr.fill()
                        cr.move_to(dx, dy)
                        cr.text_path(txt)
                        cr.set_source_rgba(0.01, 0.02, 0.06, 0.82 * a)
                        cr.set_line_width(max(1.8 * u, size * 0.055))
                        cr.set_line_join(cairo.LINE_JOIN_ROUND)
                        cr.stroke()

                    # Foreground fill: active word glows champagne gold; hero numbers warm gold; others crisp white
                    cr.move_to(dx, dy)
                    cr.text_path(txt)
                    if is_active:
                        cr.set_source_rgba(1.0, 0.90, 0.50, a)
                    elif is_key:
                        cr.set_source_rgba(1.0, 0.88, 0.56, a)
                    else:
                        cr.set_source_rgba(0.96, 0.975, 1.0, a)
                    cr.fill()
                    cr.restore()


def _collect_word_boundaries(
    film: Any,
    duration: float,
    fps: int,
    *,
    kinetic_plan: dict[tuple[int, int], dict[str, Any]] | None = None,
    layout_segments: list[dict[str, Any]] | None = None,
    layout_clip_start: float = 0.0,
) -> list[int]:
    """Collect frame-aligned boundary indices where subtitles, kinetic words, quotes, or corner badges change."""
    n_frames = max(1, int(math.ceil(duration * fps)))
    pts: set[int] = {0, n_frames}

    def add_t(t_val: float) -> None:
        f = int(round(max(0.0, min(duration, float(t_val))) * fps))
        pts.add(f)

    for j, shot in enumerate(film.shots):
        if shot.get("corner"):
            add_t(shot["start"])
            add_t(shot["end"])
        if getattr(film, "show_quotes", True) and shot.get("quote"):
            q0 = float(shot.get("quote_at", shot["start"]))
            q1 = max(float(shot["end"]), q0 + 2.6) + 0.5
            add_t(q0)
            add_t(q1)
        for k_idx, sub in enumerate(shot.get("subs") or []):
            add_t(sub["start"])
            add_t(sub["end"])
            if kinetic_plan:
                use_mp = _kinetic_caption_style(film) == "moving_pill"
                for tok in (kinetic_plan.get((j, k_idx)) or {}).get("tokens") or []:
                    ts = float(tok["start"])
                    te = float(tok["end"])
                    add_t(ts)
                    add_t(te)
                    if use_mp:
                        for dt_step in KINETIC_POP_STEPS:
                            if ts + dt_step < te - 0.015:
                                add_t(ts + dt_step)

    hook_s = _kinetic_hook_punch_s(film)
    if kinetic_plan and hook_s > 0.0 and hook_s < duration:
        add_t(hook_s)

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

    for seg in layout_segments or []:
        if str(seg.get("mode") or "") == "editorial":
            add_t(float(seg.get("start", 0.0)) - float(layout_clip_start))
            add_t(float(seg.get("end", 0.0)) - float(layout_clip_start))

    return sorted(pts)


def _words_signature_at(
    film: Any,
    t: float,
    *,
    kinetic_plan: dict[tuple[int, int], dict[str, Any]] | None = None,
    avoid_bottom_right_pip: bool = False,
) -> tuple[Any, ...]:
    """Compute a deterministic key describing active subtitle/kinetic-word/quote/corner text at time t."""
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
                if kinetic_plan and (j, k_idx) in kinetic_plan:
                    toks = kinetic_plan[(j, k_idx)]["tokens"]
                    act_i = _active_token_index(toks, t)
                    if _kinetic_caption_style(film) == "moving_pill":
                        ph = _token_spring_phase(toks, act_i, t)
                        hk = _is_opening_hook_punch(film, t, i, avoid_bottom_right_pip)
                        items.append(("sk", j, k_idx, act_i, ph, hk, kinetic_plan[(j, k_idx)]["style"]))
                    else:
                        items.append(("sk", j, k_idx, act_i, kinetic_plan[(j, k_idx)]["style"]))
                else:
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
    if avoid_bottom_right_pip and items:
        items.append(("pip_lift", True))
    return tuple(items)


def render_subtitle_stream(
    film: Any,
    out_dir: Path,
    *,
    duration: float,
    fps: int,
    clip_start: float = 0.0,
    kinetic_captions: bool | None = None,
    layout_segments: list[dict[str, Any]] | None = None,
    layout_clip_start: float = 0.0,
) -> dict[str, Any]:
    """Pre-render unique Cairo subtitle/kinetic-word/quote PNG strips and write a frame-accurate ffconcat script."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    W, H = int(film.W), int(film.H)
    n_frames = max(1, int(math.ceil(duration * fps)))

    use_kinetic = _kinetic_captions_enabled(film, kinetic_captions)
    kinetic_plan = _build_kinetic_plan(film, clip_start=clip_start) if use_kinetic else None

    has_upper_words = any(
        (getattr(film, "show_quotes", True) and sh.get("quote")) or sh.get("corner")
        for sh in film.shots
    )
    has_editorial_pip = any(
        str(seg.get("mode") or "") == "editorial"
        and str(seg.get("pip_mode") or "corner_circle").strip().lower() not in {"hidden", "top_right_circle"}
        for seg in (layout_segments or [])
    )
    sub_y0 = 0 if has_upper_words else max(0, int(H * (0.54 if has_editorial_pip else 0.62)) & ~1)
    sub_h = H - sub_y0

    blank_png = out_dir / "sub_blank.png"
    blank_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, sub_h)
    blank_surf.write_to_png(str(blank_png))

    bounds = _collect_word_boundaries(
        film,
        duration,
        fps,
        kinetic_plan=kinetic_plan,
        layout_segments=layout_segments,
        layout_clip_start=layout_clip_start,
    )
    sig_to_png: dict[tuple[Any, ...], Path] = {(): blank_png}
    segments: list[dict[str, Any]] = []

    saved_show_cover = film.show_cover
    try:
        film.show_cover = False
        for f0, f1 in zip(bounds[:-1], bounds[1:]):
            if f1 <= f0:
                continue
            t_mid = ((f0 + f1) * 0.5) / fps
            avoid_pip = _has_editorial_corner_pip_at(layout_segments, t_mid, layout_clip_start)
            sig = _words_signature_at(
                film,
                t_mid,
                kinetic_plan=kinetic_plan,
                avoid_bottom_right_pip=avoid_pip,
            )
            png_path = sig_to_png.get(sig)
            if png_path is None:
                idx = len(sig_to_png)
                png_path = out_dir / f"sub_{idx:04d}.png"
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, sub_h)
                cr = cairo.Context(surf)
                if sub_y0 > 0:
                    cr.translate(0, -sub_y0)
                shot_idx = film.shot_at(t_mid)
                if kinetic_plan is not None:
                    draw_kinetic_subtitle_frame(
                        cr,
                        film,
                        shot_idx,
                        t_mid,
                        kinetic_plan,
                        avoid_bottom_right_pip=avoid_pip,
                    )
                else:
                    if avoid_pip and H > W:
                        cr.save()
                        cr.translate(0, -H * 0.14)
                        film._words(cr, shot_idx, t_mid)
                        cr.restore()
                    else:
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
        "kinetic": bool(use_kinetic),
    }


def extract_cover_artwork(
    stage_mp4: Path,
    cover_info: dict[str, Any] | None,
    out_cover_png: Path,
) -> Path:
    """Generate a crisp 1080x1920 cover thumbnail by compositing cover_overlay.png onto frame 0 of stage_mp4."""
    out_cover_png = Path(out_cover_png)
    out_cover_png.parent.mkdir(parents=True, exist_ok=True)
    if opening_headline_overlay and Path(opening_headline_overlay["path"]).is_file():
        hl_dur = float(opening_headline_overlay.get("duration", 4.55))
        cmd.extend(["-i", str(opening_headline_overlay["path"])])
        hl_idx = next_idx
        next_idx += 1
        chains.append(f"[{hl_idx}:v]fps={fps},format=rgba[hl_ov]")
        chains.append(
            f"[{cur_v}][hl_ov]overlay=0:0:enable='between(t,0,{hl_dur:.3f})':eof_action=pass:format=auto[v_hl]"
        )
        cur_v = "v_hl"
    elif cover_info and Path(cover_info["path"]).is_file():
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


def build_sky_enable_expr(
    layout_segments: list[dict[str, Any]] | None,
    *,
    clip_start: float = 0.0,
    exit_guard_s: float = 0.55,
    enter_guard_s: float = 0.25,
) -> str | None:
    """Return an FFmpeg ``enable`` expression so the 2D sky overlay hides during Mode A/D segments.

    - Mode B (``sky_stage``) and Mode C (``ted_closeup``): keep the Manim sky overlay visible.
    - Mode A (``editorial``) and Mode D (``holo_split``): Three.js renders its own full-screen
      editorial canvas or 3D spatial holographic panel, so the flat 2D sky overlay steps aside
      cleanly to prevent visual overlap.
    - Applies transition guard margins at boundaries adjacent to ``editorial`` / ``holo_split``
      so Three.js's ~0.45s mode crossfade finishes before the 2D sky overlay reappears (prevents
      stale Manim tail frames from flashing over fading 3D cards).
    - Returns ``None`` when every segment keeps the sky overlay (preserving legacy filter graphs).
    """
    if not layout_segments:
        return None
    hide_modes = {"editorial", "holo_split"}
    has_hide_mode = any(
        str(seg.get("mode") or "") in hide_modes
        for seg in layout_segments
    )
    if not has_hide_mode:
        return None
    terms: list[str] = []
    n_segs = len(layout_segments)
    for idx, seg in enumerate(layout_segments):
        mode = str(seg.get("mode") or "sky_stage")
        if mode in hide_modes:
            continue
        t0 = max(0.0, float(seg.get("start", 0.0)) - float(clip_start))
        t1 = max(0.0, float(seg.get("end", 0.0)) - float(clip_start))
        seg_dur = t1 - t0
        if seg_dur <= 0.05:
            continue
        if idx > 0 and str(layout_segments[idx - 1].get("mode") or "") in hide_modes:
            t0 += min(float(exit_guard_s), max(0.0, seg_dur * 0.35))
        if idx + 1 < n_segs and str(layout_segments[idx + 1].get("mode") or "") in hide_modes:
            t1 -= min(float(enter_guard_s), max(0.0, seg_dur * 0.25))
        if t1 > t0 + 0.02:
            terms.append(f"between(t,{t0:.3f},{t1:.3f})")
    if not terms:
        return "0"
    return "+".join(terms)


def _append_actor_overlay_chain(
    cmd: list[str],
    chains: list[str],
    cur_v: str,
    next_idx: int,
    actor_overlay: dict[str, Any],
    *,
    width: int,
    height: int,
    fps: int,
    duration: float,
    ref_size: tuple[int, int],
    clip_start: float,
    closing_fade: bool,
) -> tuple[str, int]:
    """Append a decoupled transparent RGBA foreground actor overlay (video or PNG sequence) onto *cur_v*."""
    video_raw = actor_overlay.get("video")
    frames_dir_raw = actor_overlay.get("frames_dir")
    has_video = bool(video_raw and Path(str(video_raw)).is_file())
    has_frames = bool(frames_dir_raw and Path(str(frames_dir_raw)).is_dir())
    if not has_video and not has_frames:
        return cur_v, next_idx

    if has_video:
        ov_seek = max(0.0, clip_start + float(actor_overlay.get("start_offset", 0.0)))
        if ov_seek > 0.0:
            cmd.extend(["-ss", f"{ov_seek:.3f}"])
        cmd.extend(["-i", str(video_raw)])
    else:
        pattern = str(actor_overlay.get("pattern") or "frame_%05d.png")
        start_num = int(actor_overlay.get("start_number", 0))
        seq_fps = int(actor_overlay.get("fps", fps))
        cmd.extend([
            "-framerate", str(seq_fps),
            "-start_number", str(start_num),
            "-i", str(Path(str(frames_dir_raw)) / pattern),
        ])

    act_idx = next_idx
    next_idx += 1

    roi = actor_overlay.get("roi") if isinstance(actor_overlay.get("roi"), dict) else None
    ref_w, ref_h = ref_size
    if roi:
        full_w = max(1, int(roi.get("full_w", ref_w)))
        full_h = max(1, int(roi.get("full_h", ref_h)))
        sx = width / float(full_w)
        sy = height / float(full_h)
        ox = int(round(float(roi.get("x", 0)) * sx))
        oy = int(round(float(roi.get("y", 0)) * sy))
        tw = int(round(float(roi.get("w", full_w)) * sx))
        th = int(round(float(roi.get("h", full_h)) * sy))
    else:
        sx = width / max(1, ref_w)
        sy = height / max(1, ref_h)
        raw_x = actor_overlay.get("x", 0)
        raw_y = actor_overlay.get("y", 0)
        ox = int(round(raw_x * width)) if (isinstance(raw_x, float) and 0.0 <= raw_x <= 1.0) else int(round(float(raw_x) * sx))
        oy = int(round(raw_y * height)) if (isinstance(raw_y, float) and 0.0 <= raw_y <= 1.0) else int(round(float(raw_y) * sy))
        tw = int(round(float(actor_overlay["width"]) * sx)) if actor_overlay.get("width") is not None else None
        th = int(round(float(actor_overlay["height"]) * sy)) if actor_overlay.get("height") is not None else None

    act_filters: list[str] = ["format=rgba"]
    if tw is not None and th is not None and (roi is None or abs(sx - 1.0) > 1e-3 or abs(sy - 1.0) > 1e-3):
        act_filters.append(f"scale={max(2, tw & ~1)}:{max(2, th & ~1)}")
    elif roi is None and (abs(sx - 1.0) > 1e-3 or abs(sy - 1.0) > 1e-3):
        act_filters.append(f"scale=iw*{sx:.6f}:ih*{sy:.6f}")

    alpha = float(actor_overlay.get("alpha", 1.0))
    if alpha < 0.999:
        act_filters.append(f"colorchannelmixer=aa={alpha:.3f}")
    if closing_fade and duration >= 4.0:
        out_st = max(0.0, duration - 0.65)
        act_filters.append(f"fade=t=out:st={out_st:.3f}:d=0.650:alpha=1")

    chains.append(f"[{act_idx}:v]{','.join(act_filters)}[act_ov]")
    enable_raw = actor_overlay.get("enable")
    enable_opt = f":enable='{enable_raw}'" if enable_raw else ""
    chains.append(f"[{cur_v}][act_ov]overlay={ox}:{oy}:eof_action=pass:format=auto{enable_opt}[v_act]")
    return "v_act", next_idx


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
    actor_overlay: dict[str, Any] | None = None,
    ref_size: tuple[int, int] = (1080, 1920),
    sky_fade_in: tuple[float, float] = (0.0, 0.0),
    clip_start: float = 0.0,
    cover_info: dict[str, Any] | None = None,
    subtitle_info: dict[str, Any] | None = None,
    layout_segments: list[dict[str, Any]] | None = None,
    layout_clip_start: float | None = None,
    closing_fade: bool = True,
    use_videotoolbox: bool | None = None,
    opening_headline_overlay: dict[str, Any] | None = None,
) -> tuple[list[str], str]:
    """Assemble the single-pass FFmpeg filter_complex command for Fast3D stage compositing."""
    use_vt = has_h264_videotoolbox() if use_videotoolbox is None else bool(use_videotoolbox)
    codec_name = "h264_videotoolbox" if use_vt else "libx264"
    seg_clip_start = float(clip_start) if layout_clip_start is None else float(layout_clip_start)
    # Fail closed at the final composition boundary if two title owners overlap.
    if cover_info and _has_opening_editorial(
        layout_segments, seg_clip_start, cover_end=float(cover_info.get("end", 0.78))
    ):
        raise ValueError("COVER_DUPLICATE: opening editorial headline and cover overlay cannot both be rendered")

    cmd: list[str] = ["ffmpeg", "-v", "error", "-y", "-i", str(stage_mp4)]
    next_idx = 1
    chains: list[str] = []
    cur_v = "0:v"

    # 0b. Optional decoupled transparent foreground actor overlay (below sky stage by default)
    actor_z = str((actor_overlay or {}).get("z_order") or "below_sky").strip().lower()
    if actor_overlay and actor_z != "above_sky":
        cur_v, next_idx = _append_actor_overlay_chain(
            cmd, chains, cur_v, next_idx, actor_overlay,
            width=width, height=height, fps=fps, duration=duration,
            ref_size=ref_size, clip_start=clip_start, closing_fade=closing_fade,
        )

    # 1. Optional transparent Manim / HTML5 sky stage overlay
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
        sky_enable = build_sky_enable_expr(layout_segments, clip_start=seg_clip_start)
        enable_opt = f":enable='{sky_enable}'" if sky_enable is not None else ""
        chains.append(f"[{cur_v}][sky_ov]overlay={ox}:{oy}:eof_action=pass:format=auto{enable_opt}[v_sky]")
        cur_v = "v_sky"

    if actor_overlay and actor_z == "above_sky":
        cur_v, next_idx = _append_actor_overlay_chain(
            cmd, chains, cur_v, next_idx, actor_overlay,
            width=width, height=height, fps=fps, duration=duration,
            ref_size=ref_size, clip_start=clip_start, closing_fade=closing_fade,
        )

    # 1b. Optional Mode A external full-screen editorial assets (HyperFrames / Vox evidence card / 4s GenAI Hero B-Roll)
    if layout_segments:
        ed_idx_n = 0
        for seg in layout_segments:
            if str(seg.get("mode") or "") != "editorial":
                continue
            asset_raw = seg.get("editorial_asset")
            if not asset_raw:
                continue
            asset_path = Path(str(asset_raw))
            if not asset_path.is_file():
                continue
            t0 = max(0.0, float(seg.get("start", 0.0)) - seg_clip_start)
            t1 = max(0.0, float(seg.get("end", 0.0)) - seg_clip_start)
            if t1 <= t0 + 0.05:
                continue
            seg_dur = t1 - t0
            is_img = asset_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            if is_img:
                cmd.extend(["-loop", "1", "-framerate", str(fps), "-t", f"{seg_dur + 0.1:.3f}", "-i", str(asset_path)])
            else:
                cmd.extend(["-i", str(asset_path)])
            in_i = next_idx
            next_idx += 1
            ed_tag = f"ed_ov_{ed_idx_n}"
            out_tag = f"v_ed_{ed_idx_n}"
            ed_idx_n += 1

            chains.append(
                f"[{in_i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},setsar=1,setpts=PTS-STARTPTS+{t0:.3f}/TB[{ed_tag}]"
            )
            ed_stream = ed_tag

            # Optional deterministic kinetic headline overlay (transparent .mov/.png) composited above text-free Hero B-Roll
            overlay_raw = seg.get("editorial_overlay")
            if overlay_raw and Path(str(overlay_raw)).is_file():
                ov_path = Path(str(overlay_raw))
                ov_is_img = ov_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
                if ov_is_img:
                    cmd.extend(["-loop", "1", "-framerate", str(fps), "-t", f"{seg_dur + 0.1:.3f}", "-i", str(ov_path)])
                else:
                    cmd.extend(["-i", str(ov_path)])
                ov_in = next_idx
                next_idx += 1
                ov_tag = f"ed_txt_{ed_idx_n}"
                comp_tag = f"ed_comp_{ed_idx_n}"
                chains.append(
                    f"[{ov_in}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x00000000,"
                    f"format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB[{ov_tag}]"
                )
                chains.append(
                    f"[{ed_stream}][{ov_tag}]overlay=0:0:eof_action=pass:format=auto[{comp_tag}]"
                )
                ed_stream = comp_tag

            # Optional seamless Zoom-Out or Alpha-Fade handoff into the 3D robot stage
            trans_out = str(seg.get("transition_out") or "none").strip().lower()
            td = min(max(0.15, float(seg.get("transition_dur", 0.45))), max(0.15, seg_dur * 0.40))
            t_out = max(t0, t1 - td)
            if trans_out == "zoom_out" and seg_dur >= 0.4:
                zo_tag = f"ed_zo_{ed_idx_n}"
                chains.append(
                    f"[{ed_stream}]format=rgba,"
                    f"fade=t=out:st={t_out:.3f}:d={td:.3f}:alpha=1,"
                    f"scale=w='max(16,trunc(iw*(1-0.28*pow(max(0,(t-{t_out:.3f})/{td:.3f}),2))/2)*2)':"
                    f"h='max(16,trunc(ih*(1-0.28*pow(max(0,(t-{t_out:.3f})/{td:.3f}),2))/2)*2)':eval=frame[{zo_tag}]"
                )
                chains.append(
                    f"[{cur_v}][{zo_tag}]overlay=x=(W-w)/2:y=(H-h)/2:eval=frame:eof_action=pass:format=auto:"
                    f"enable='between(t,{t0:.3f},{t1:.3f})'[{out_tag}]"
                )
            elif trans_out == "fade" and seg_dur >= 0.3:
                fd_tag = f"ed_fd_{ed_idx_n}"
                chains.append(
                    f"[{ed_stream}]format=rgba,fade=t=out:st={t_out:.3f}:d={td:.3f}:alpha=1[{fd_tag}]"
                )
                chains.append(
                    f"[{cur_v}][{fd_tag}]overlay=0:0:eof_action=pass:format=auto:"
                    f"enable='between(t,{t0:.3f},{t1:.3f})'[{out_tag}]"
                )
            else:
                chains.append(
                    f"[{cur_v}][{ed_stream}]overlay=0:0:eof_action=pass:format=auto:"
                    f"enable='between(t,{t0:.3f},{t1:.3f})'[{out_tag}]"
                )
            cur_v = out_tag
            # Optional circular robot PiP punched cleanly from the 3D stage stream
            pip_mode_str = str(seg.get("pip_mode") or "corner_circle")
            if pip_mode_str in {"corner_circle", "top_right_circle"}:
                pip_d = max(160, int(round(min(width, height) * 0.24)) & ~1)
                pip_r = pip_d // 2
                pip_x = width - pip_d - int(round(width * 0.05))
                if pip_mode_str == "top_right_circle":
                    pip_y = int(round(height * 0.075))
                else:
                    pip_y = height - pip_d - int(round(height * 0.14))
                pip_tag = f"pip_ov_{ed_idx_n}"
                pip_out = f"v_pip_{ed_idx_n}"
                chains.append(
                    f"[0:v]crop=iw*0.44:ih*0.25:iw*0.28:ih*0.47,scale={pip_d}:{pip_d}:force_original_aspect_ratio=increase,"
                    f"crop={pip_d}:{pip_d},format=rgba,"
                    f"geq=r='if(between(hypot(X-{pip_r},Y-{pip_r}),{pip_r - 5},{pip_r - 1}),251,r(X,Y))':"
                    f"g='if(between(hypot(X-{pip_r},Y-{pip_r}),{pip_r - 5},{pip_r - 1}),191,g(X,Y))':"
                    f"b='if(between(hypot(X-{pip_r},Y-{pip_r}),{pip_r - 5},{pip_r - 1}),36,b(X,Y))':"
                    f"a='if(lte(hypot(X-{pip_r},Y-{pip_r}),{pip_r - 1}),255,0)'[{pip_tag}]"
                )
                chains.append(
                    f"[{cur_v}][{pip_tag}]overlay={pip_x}:{pip_y}:eof_action=pass:format=auto:enable='between(t,{t0:.3f},{t1:.3f})'[{pip_out}]"
                )
                cur_v = pip_out

    # 2. Optional Cairo golden hero cover overlay with smooth alpha fade-out
    if opening_headline_overlay and Path(opening_headline_overlay["path"]).is_file():
        hl_dur = float(opening_headline_overlay.get("duration", 4.55))
        cmd.extend(["-i", str(opening_headline_overlay["path"])])
        hl_idx = next_idx
        next_idx += 1
        chains.append(f"[{hl_idx}:v]fps={fps},format=rgba[hl_ov]")
        chains.append(
            f"[{cur_v}][hl_ov]overlay=0:0:enable='between(t,0,{hl_dur:.3f})':eof_action=pass:format=auto[v_hl]"
        )
        cur_v = "v_hl"
    elif cover_info and Path(cover_info["path"]).is_file():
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
    layout_segments: list[dict[str, Any]] | None = None,
    actor_overlay: dict[str, Any] | None = None,
    opening_headline_overlay: dict[str, Any] | None = None,
    skip_hero_broll: bool = False,
) -> dict[str, Any]:
    """Run the full Fast3D compositing stage (Cairo cover + Cairo subtitles + single FFmpeg HW mux)."""
    t0 = time.perf_counter()
    expected_frames = max(1, int(math.ceil(duration * fps)))
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Auto-load director layout_segments from sibling speech_plan.json when not supplied explicitly
    resolved_segments = layout_segments
    plan_world_theme = "midnight_forest"
    segments_in_clip_time = False
    if resolved_segments is None:
        plan_json = Path(stage_mp4).parent / "speech_plan.json"
        if not plan_json.is_file():
            alt_plan = Path(stage_mp4).with_suffix(".plan.json")
            if alt_plan.is_file():
                plan_json = alt_plan
        if plan_json.is_file():
            try:
                plan_data = json.loads(plan_json.read_text(encoding="utf-8"))
                plan_world_theme = str(plan_data.get("world_theme") or plan_world_theme)
                if plan_data.get("multi_layout_enabled") and isinstance(plan_data.get("layout_segments"), list):
                    resolved_segments = plan_data["layout_segments"]
                    segments_in_clip_time = True
            except (OSError, json.JSONDecodeError):
                resolved_segments = None

    # Optional plugins declared on episode beats.py: HERO_BROLL (4s GenAI Hero slot) & EVIDENCE_CARDS (Vox cards)
    beats_mod = getattr(film, "ep", None) or getattr(film, "beats", None)
    ep_folder = Path(getattr(film, "folder", out_mp4.resolve().parent.parent))
    hero_specs = None if skip_hero_broll else (getattr(beats_mod, "HERO_BROLL", None) if beats_mod is not None else None)
    if hero_specs:
        try:
            from .broll import prepare_hero_broll_slots
            from .speech_driver import apply_hero_broll_to_layout_segments

            lang = str(getattr(film, "lang", "zh"))
            if isinstance(hero_specs, dict) and lang in hero_specs:
                hero_specs = hero_specs[lang]
            script_txt = "\n".join(str(s.get("text") or s.get("narration") or "") for s in getattr(film, "shots", []))
            hero_slots = prepare_hero_broll_slots(
                ep_folder,
                lang,
                hero_specs,
                script_text=script_txt,
                title=str(getattr(film, "title", "") or getattr(film, "tl", {}).get("title", "")),
                world_theme=plan_world_theme,
                width=width,
                height=height,
                fps=fps,
            )
            if hero_slots:
                resolved_segments = apply_hero_broll_to_layout_segments(resolved_segments or [], hero_slots)
        except Exception as exc:
            print(f"warning: HERO_BROLL plugin skipped: {exc}", flush=True)

    evidence_specs = getattr(beats_mod, "EVIDENCE_CARDS", None) if beats_mod is not None else None
    if isinstance(evidence_specs, dict) and evidence_specs:
        try:
            from .evidence_capture import render_vox_evidence_card
            from .speech_driver import apply_hero_broll_to_layout_segments

            lang = str(getattr(film, "lang", "zh"))
            if lang in evidence_specs and isinstance(evidence_specs[lang], dict):
                evidence_specs = evidence_specs[lang]
            ev_dir = ep_folder / "robot2" / "evidence" / lang
            ev_slots: list[dict[str, Any]] = []
            shots_by_id = {int(s.get("id", idx + 1)): s for idx, s in enumerate(getattr(film, "shots", []))}
            for raw_sid, raw_spec in evidence_specs.items():
                sid = int(raw_sid)
                shot = shots_by_id.get(sid)
                if not shot:
                    continue
                raw_st = float(shot.get("start", 0.0))
                end_sid = int(raw_spec.get("end_shot_id", sid)) if isinstance(raw_spec, dict) else sid
                end_shot = shots_by_id.get(end_sid, shot)
                raw_en = float(end_shot.get("end", raw_st + 4.0))
                # Convert film.shots (untrimmed timeline coords) into clip time if layout_segments are in clip time
                offset = float(clip_start) if segments_in_clip_time else 0.0
                st = max(0.0, raw_st - offset)
                en = max(st + 0.5, raw_en - offset)
                dur = max(2.0, en - st)
                out_card = ev_dir / f"vox_shot_{sid:03d}_{width}x{height}@{fps}.mp4"
                card_theme = str(raw_spec.get("theme", "vox_cream")) if isinstance(raw_spec, dict) else "vox_cream"
                render_vox_evidence_card(
                    raw_spec,
                    out_card,
                    width=width,
                    height=height,
                    duration=dur,
                    fps=fps,
                    mode="fullscreen",
                    lang=lang,
                    theme=card_theme,
                    cache_dir=ev_dir,
                )
                ev_slots.append({
                    "slot": f"evidence_{sid}",
                    "shot_id": sid,
                    "start": st,
                    "end": en,
                    "editorial_asset": str(out_card),
                    "pip_mode": str(raw_spec.get("pip_mode", "corner_circle")) if isinstance(raw_spec, dict) else "corner_circle",
                    "transition_out": str(raw_spec.get("transition_out", "fade")) if isinstance(raw_spec, dict) else "fade",
                    "transition_dur": float(raw_spec.get("transition_dur", 0.40)) if isinstance(raw_spec, dict) else 0.40,
                })
            if ev_slots:
                resolved_segments = apply_hero_broll_to_layout_segments(resolved_segments or [], ev_slots)
        except Exception as exc:
            print(f"warning: EVIDENCE_CARDS plugin skipped: {exc}", flush=True)

    # Opening editorial layouts already draw their own headline, including the native
    # Three.js card when no external editorial asset is present.
    seg_clip_offset = 0.0 if segments_in_clip_time else float(clip_start)

    with tempfile.TemporaryDirectory(prefix="vagent-fast3d-") as tmp:
        tmp_dir = Path(tmp)
        cover_info = render_cover_overlay(
            film, tmp_dir / "cover_overlay.png", clip_start=clip_start, fast_hook=fast_hook
        )
        t_cov = time.perf_counter()

        has_opening_editorial = _has_opening_editorial(
            resolved_segments,
            seg_clip_offset,
            cover_end=float(cover_info["end"]) if cover_info else None,
        )
        video_cover_info = None if (has_opening_editorial or opening_headline_overlay) else cover_info

        sub_info = render_subtitle_stream(
            film,
            tmp_dir / "subs",
            duration=duration,
            fps=fps,
            clip_start=clip_start,
            layout_segments=resolved_segments,
            layout_clip_start=seg_clip_offset,
        )
        t_sub = time.perf_counter()

        extract_cover_artwork(stage_mp4, video_cover_info, cover_png)

        if fast_hook or has_opening_editorial:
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
            actor_overlay=actor_overlay,
            ref_size=ref_size,
            sky_fade_in=sky_fade_in,
            clip_start=clip_start,
            cover_info=video_cover_info,
            subtitle_info=sub_info,
            layout_segments=resolved_segments,
            layout_clip_start=seg_clip_offset,
            closing_fade=closing_fade,
            opening_headline_overlay=opening_headline_overlay,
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
                actor_overlay=actor_overlay,
                ref_size=ref_size,
                sky_fade_in=sky_fade_in,
                clip_start=clip_start,
                cover_info=video_cover_info,
                subtitle_info=sub_info,
                layout_segments=resolved_segments,
                layout_clip_start=seg_clip_offset,
                closing_fade=closing_fade,
                use_videotoolbox=False,
                opening_headline_overlay=opening_headline_overlay,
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
        "has_actor_overlay": bool(actor_overlay),
        "cover_s": round(t_cov - t0, 3),
        "subs_s": round(t_sub - t_cov, 3),
        "ffmpeg_s": round(t_end - t_sub, 3),
        "total_s": round(t_end - t0, 3),
    }
