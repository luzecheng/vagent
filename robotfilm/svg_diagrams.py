"""Progressively drawn SVG-style diagrams for the Robot world.

The icons come from the repository's SVG stroke paths.  Cairo reveals those
paths over time and draws connecting arrows progressively, so diagrams live
inside the walking Robot scene instead of replacing it with a whiteboard.
"""
from __future__ import annotations

import math
from typing import Any

import cairo

from story.stage import GOLD, WHITE, ramp, text
from vagent.render.icons import strokes
from .diagram_planner import correct_motif, renderer_plans

INK = (0.96, 0.98, 1.0)
RED = (1.0, 0.56, 0.30)


def _shown(value: Any, limit: int = 12) -> str:
    value = " ".join(str(value or "").split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def auto_plan(timeline: dict, storyboard: dict | None = None, lang: str = "zh") -> dict[int, dict]:
    """Create a conservative diagram plan from existing shot/storyboard semantics."""
    # The semantic planner is the primary path.  The older keyword mapper below
    # remains as a compatibility fallback for incomplete legacy folders.
    if storyboard and timeline.get("shots") and storyboard.get("shots"):
        return renderer_plans(timeline, storyboard, lang)
    raw_board = storyboard or {}
    board = {int(s.get("id")): s for s in raw_board.get("shots", []) if s.get("id") is not None}
    scene_board = list(raw_board.get("scenes", []))
    timed_scenes = []
    for lang_timing in (raw_board.get("timing", {}).get(lang, []), raw_board.get("timing", {}).get("zh", [])):
        if lang_timing:
            timed_scenes = lang_timing
            break
    plans: dict[int, dict] = {}
    for index, shot in enumerate(timeline.get("shots", [])):
        sid = int(shot.get("id", index + 1))
        src = board.get(sid, {})
        if not src and scene_board and timed_scenes:
            midpoint = (float(shot.get("start", 0)) + float(shot.get("end", 0))) / 2
            match = next((n for n, timed in enumerate(timed_scenes)
                          if float(timed.get("start", 0)) <= midpoint < float(timed.get("end", 0))), None)
            src = scene_board[match] if match is not None and match < len(scene_board) else {}
        if not src:
            src = scene_board[index] if index < len(scene_board) else {}
        structured = src.get("diagram_en" if lang == "en" else "diagram_zh") or src.get("diagram")
        subs = shot.get("subs") or []
        timing = {}
        if subs:
            timing = {"reveal_at": max(0.15, float(subs[0]["start"]) - float(shot.get("start", 0))),
                      "hold_until": max(0.2, float(subs[-1]["end"]) - float(shot.get("start", 0)))}
        if structured:
            labels = structured.get("labels") or []
            icons = structured.get("icons") or ["message-circle", "tool", "bulb"]
            shown_labels = [_shown(x) for x in labels[:2]]
            keyword_hits = [sub for sub in subs if any(label and label in str(sub.get("text", "")) for label in shown_labels)]
            keyword_windows = [[max(0.0, float(sub["start"]) - float(shot.get("start", 0)) - 0.18),
                                min(float(shot.get("end", 0)) - float(shot.get("start", 0)),
                                    float(sub["end"]) - float(shot.get("start", 0)) + 0.22)]
                               for sub in keyword_hits]
            return_plan = {"kind": structured.get("kind", "flow"),
                           "motif": _semantic_motif(structured.get("motif", "generic"), src, shown_labels, lang),
                           "labels": shown_labels,
                           "color": RED if index % 2 else INK,
                           "icons": icons[:3],
                           "phase_starts": structured.get("phase_starts"),
                           "keyword_windows": keyword_windows,
                           **timing}
            plans[sid] = return_plan
            continue
        narration = str(shot.get("narration", ""))
        haystack = " ".join([narration, src.get("act", ""), src.get("visual", ""), src.get("quote", "")]).lower()
        if any(w in haystack for w in ("聊天框", "聊天", "chat", "message")):
            motif = "chat_wall"
        elif any(w in haystack for w in ("录音转文字", "语音转文字", "音频转文字", "voice to text", "speech to text")):
            motif = "voice_to_app"
        elif any(w in haystack for w in ("可以使用的软件", "可用的软件", "working app", "usable app")):
            motif = "app_result"
        elif any(w in haystack for w in ("描述", "告诉 ai", "直接告诉", "小工具", "describe", "tell ai")):
            motif = "task_prompt"
        elif any(w in haystack for w in ("终端", "命令行", "cli", "codex", "terminal")):
            motif = "terminal_to_tool"
        elif any(w in haystack for w in ("循环", "不断", "修改", "学习", "retry", "again", "repeat")):
            motif = "cycle"
        else:
            motif = None
        if motif:
            kind = "cycle" if motif == "cycle" else "flow"
        elif any(w in haystack for w in ("循环", "不断", "修改", "学习", "retry", "again", "repeat")):
            kind = "cycle"
        elif any(w in haystack for w in ("问题", "问号", "能不能", "为什么", "question", "could", "can i")):
            kind = "questions"
        elif any(w in haystack for w in ("从", "变成", "经过", "不再", "通向", "from ", "become", "into")):
            kind = "flow"
        elif any(w in haystack for w in ("增长", "上升", "趋势", "trend", "grow")):
            kind = "trend"
        else:
            kind = "flow"
        labels = (src.get("highlight_en") if lang == "en" else src.get("highlight")) or []
        if not labels:
            quote = src.get("quote_en" if lang == "en" else "quote") or shot.get("quote")
            labels = [quote] if quote else []
        labels = [_shown(x) for x in labels if str(x).strip()][:2]
        if not labels:
            labels = [_shown(src.get("act") or shot.get("quote") or narration, 12)]
        keyword_hits = [sub for sub in subs if any(label and label in str(sub.get("text", "")) for label in labels)]
        keyword_windows = [[max(0.0, float(sub["start"]) - float(shot.get("start", 0)) - 0.18),
                            min(float(shot.get("end", 0)) - float(shot.get("start", 0)),
                                float(sub["end"]) - float(shot.get("start", 0)) + 0.22)]
                           for sub in keyword_hits]
        plans[sid] = {"kind": kind, "motif": motif or "generic", "labels": labels, "color": RED if index % 2 else INK,
                      "icons": ["message-circle", "tool", "bulb"], "keyword_windows": keyword_windows, **timing}
    return plans


def _partial_line(cr, points: list[tuple[float, float]], progress: float, width: float, color, alpha: float) -> None:
    if len(points) < 2 or progress <= 0 or alpha <= 0:
        return
    progress = max(0.0, min(1.0, progress))
    lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])]
    remaining = sum(lengths) * progress
    out = [points[0]]
    for a, b, length in zip(points, points[1:], lengths):
        if remaining >= length:
            out.append(b)
            remaining -= length
        else:
            k = remaining / length if length else 0
            out.append((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
            break
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_width(width)
    cr.set_source_rgba(*color, alpha)
    cr.move_to(*out[0])
    for point in out[1:]:
        cr.line_to(*point)
    cr.stroke()
    cr.restore()


def _icon(cr, name: str, cx: float, cy: float, size: float, progress: float, color, alpha: float) -> None:
    try:
        path_strokes = strokes(name)
    except (FileNotFoundError, ValueError):
        return
    for stroke in path_strokes:
        points = [(cx + (x - 12) * size / 24, cy + (y - 12) * size / 24) for x, y in stroke]
        _partial_line(cr, points, progress, max(2.2, size * 0.035), color, alpha)


def _arrow(cr, x1: float, y1: float, x2: float, y2: float, progress: float, color, alpha: float, width: float) -> None:
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    head = min(22.0, length * 0.22)
    _partial_line(cr, [(x1, y1), (x2, y2)], min(1.0, progress * 1.18), width, color, alpha)
    if progress > 0.78:
        k = ramp(progress, 0.78, 1.0)
        left = (x2 - ux * head - uy * head * 0.55, y2 - uy * head + ux * head * 0.55)
        right = (x2 - ux * head + uy * head * 0.55, y2 - uy * head - ux * head * 0.55)
        _partial_line(cr, [left, (x2, y2), right], k, width, color, alpha)


def _label(cr, value: str, x: float, y: float, size: float, color, alpha: float) -> None:
    if value and alpha > 0:
        text(cr, value, size, x, y, color, a=alpha, weight=1)


def _diagram_card(cr, x: float, y: float, w: float, h: float, alpha: float, unit: float) -> None:
    """Give the thin SVG strokes a shared visual home that matches the 3D props."""
    radius = 18 * unit
    cr.save()
    cr.new_sub_path()
    cr.arc(x + w - radius, y + radius, radius, -math.pi / 2, 0)
    cr.arc(x + w - radius, y + h - radius, radius, 0, math.pi / 2)
    cr.arc(x + radius, y + h - radius, radius, math.pi / 2, math.pi)
    cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()
    cr.set_source_rgba(0.015, 0.035, 0.09, alpha * 0.48)
    cr.fill_preserve()
    cr.set_line_width(2.2 * unit)
    cr.set_source_rgba(0.32, 0.82, 1.0, alpha * 0.42)
    cr.stroke()
    cr.set_line_width(3.2 * unit)
    cr.set_source_rgba(1.0, 0.70, 0.30, alpha * 0.62)
    cr.move_to(x + 26 * unit, y + 14 * unit)
    cr.line_to(x + 76 * unit, y + 14 * unit)
    cr.stroke()
    cr.restore()


def _mini_card(cr, x: float, y: float, w: float, h: float, label: str,
               color, alpha: float, unit: float, active: float = 1.0) -> None:
    radius = 12 * unit
    cr.save()
    cr.new_sub_path()
    cr.arc(x + w - radius, y + radius, radius, -math.pi / 2, 0)
    cr.arc(x + w - radius, y + h - radius, radius, 0, math.pi / 2)
    cr.arc(x + radius, y + h - radius, radius, math.pi / 2, math.pi)
    cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()
    cr.set_source_rgba(*color, alpha * 0.12 * active)
    cr.fill_preserve()
    cr.set_line_width(2.2 * unit)
    cr.set_source_rgba(*color, alpha * (0.72 if active > 0.5 else 0.28))
    cr.stroke()
    cr.restore()
    _label(cr, label, x + w * 0.50, y + h * 0.68, 23 * unit, GOLD, alpha * (0.95 if active > 0.5 else 0.38))


def _draw_comparison(cr, x0: float, y0: float, width: float, height: float,
                     color, alpha: float, unit: float, labels: list[str]) -> None:
    """Place two concepts side by side; never imply that one becomes the other."""
    card_w, card_h = width * 0.34, height * 0.52
    y = y0 - height * 0.12
    _mini_card(cr, x0 + width * 0.03, y, card_w, card_h, labels[0] if labels else "反应",
               color, alpha, unit)
    _mini_card(cr, x0 + width * 0.63, y, card_w, card_h, labels[1] if len(labels) > 1 else "事实",
               (0.35, 0.86, 1.0), alpha, unit)
    _label(cr, "≠", x0 + width * 0.50, y + card_h * 0.68, 34 * unit, GOLD, alpha)


def _draw_triad(cr, x0: float, y0: float, width: float, height: float,
                color, alpha: float, unit: float, labels: list[str], focus_index: int | None = None) -> None:
    """Three parallel slots for a classification or a three-question progression."""
    labels = (labels + ["", "", ""])[:3]
    gap = width * 0.045
    card_w = (width * 0.91 - gap * 2) / 3
    y = y0 - height * 0.10
    palette = [(0.35, 0.86, 1.0), (1.0, 0.70, 0.30), (0.92, 0.42, 0.36)]
    for index, label in enumerate(labels):
        active = 1.0 if focus_index is None or focus_index == index else 0.28
        x = x0 + width * 0.045 + index * (card_w + gap)
        _mini_card(cr, x, y, card_w, height * 0.50, label, palette[index], alpha, unit, active)


def _semantic_price_wave(cr, x0: float, y0: float, width: float, height: float,
                         progress: float, color, alpha: float, unit: float,
                         labels: list[str]) -> None:
    """A price line with an explicit price label, not an unqualified trend icon."""
    base = y0 + height * 0.22
    points = [(x0, base), (x0 + width * 0.16, base - height * 0.05),
              (x0 + width * 0.31, base + height * 0.03),
              (x0 + width * 0.45, base - height * 0.12),
              (x0 + width * 0.59, base - height * 0.04),
              (x0 + width * 0.72, base - height * 0.20),
              (x0 + width * 0.86, base + height * 0.02),
              (x0 + width, base - height * 0.15)]
    _partial_line(cr, points, progress, 5 * unit, color, alpha)
    # The last leg turns orange/red during the panic drop, making the event legible.
    panic = [(x0 + width * 0.72, base - height * 0.20),
             (x0 + width * 0.86, base + height * 0.02),
             (x0 + width, base - height * 0.15)]
    _partial_line(cr, panic, ramp(progress, 0.58, 0.95), 6 * unit, RED, alpha)
    _label(cr, labels[0] if labels else "价格波动", x0 + width * 0.08,
           base + 34 * unit, 27 * unit, GOLD, alpha)
    if len(labels) > 1:
        _label(cr, labels[1], x0 + width * 0.67, base + 34 * unit,
               25 * unit, GOLD, alpha * ramp(progress, 0.55, 0.85))


def _semantic_order_queue(cr, x: float, y: float, width: float, height: float,
                          progress: float, color, alpha: float, unit: float, label: str) -> None:
    """Orders/queue: a concrete demand cue with no causal arrow to the next concept."""
    for i in range(3):
        yy = y + i * height * 0.27
        p = ramp(progress, i * 0.12, 0.45 + i * 0.12)
        cr.set_source_rgba(0.02, 0.05, 0.12, alpha * 0.82 * p)
        cr.rectangle(x, yy, width, height * 0.19)
        cr.fill()
        cr.set_source_rgba(*color, alpha * p)
        cr.set_line_width(2.5 * unit)
        cr.rectangle(x, yy, width, height * 0.19)
        cr.stroke()
        _partial_line(cr, [(x + width * 0.12, yy + height * 0.095),
                           (x + width * (0.45 + i * 0.10), yy + height * 0.095)],
                      p, 3 * unit, RED, alpha)
    _label(cr, label or "需求", x + width * 0.22, y + height * 0.92,
           27 * unit, GOLD, alpha)


def _semantic_inventory(cr, x: float, y: float, width: float, height: float,
                        progress: float, color, alpha: float, unit: float, label: str) -> None:
    """Finite inventory: full, dimmed and empty slots communicate scarcity directly."""
    gap = width * 0.08
    box_w = (width - gap * 3) / 4
    for i in range(4):
        bx = x + i * (box_w + gap)
        p = ramp(progress, i * 0.10, 0.48 + i * 0.10)
        cr.set_source_rgba(0.02, 0.05, 0.12, alpha * 0.80 * p)
        cr.rectangle(bx, y, box_w, height * 0.50)
        cr.fill()
        cr.set_source_rgba(*color, alpha * p)
        cr.set_line_width(2.5 * unit)
        cr.rectangle(bx, y, box_w, height * 0.50)
        cr.stroke()
        if i < 2:
            cr.set_source_rgba(GOLD[0], GOLD[1], GOLD[2], alpha * GOLD[3] * p)
            cr.rectangle(bx + box_w * 0.20, y + height * 0.12,
                         box_w * 0.60, height * 0.25)
            cr.fill()
        elif i == 2:
            _partial_line(cr, [(bx + box_w * 0.25, y + height * 0.25),
                               (bx + box_w * 0.75, y + height * 0.25)],
                          p, 3 * unit, RED, alpha)
    _label(cr, label or "稀缺性", x + width * 0.25, y + height * 0.86,
           27 * unit, GOLD, alpha)


def _semantic_output(cr, x: float, y: float, width: float, height: float,
                     progress: float, color, alpha: float, unit: float, label: str) -> None:
    """Visible production/output: input line becomes tangible glowing products."""
    base = y + height * 0.60
    _partial_line(cr, [(x, base), (x + width * 0.28, base)], progress,
                  4 * unit, color, alpha)
    for i in range(3):
        bx = x + width * (0.36 + i * 0.20)
        p = ramp(progress, 0.18 + i * 0.14, 0.62 + i * 0.14)
        cr.set_source_rgba(GOLD[0], GOLD[1], GOLD[2], alpha * GOLD[3] * 0.85 * p)
        cr.rectangle(bx, base - height * (0.16 + i * 0.05), width * 0.11,
                     height * (0.16 + i * 0.05))
        cr.fill()
        cr.set_source_rgba(*color, alpha * p)
        cr.set_line_width(2.5 * unit)
        cr.rectangle(bx, base - height * (0.16 + i * 0.05), width * 0.11,
                     height * (0.16 + i * 0.05))
        cr.stroke()
    _label(cr, label or "持续创造", x + width * 0.26, y + height * 0.90,
           27 * unit, GOLD, alpha)


def _app_card(cr, cx: float, cy: float, width: float, progress: float, color, alpha: float,
              unit: float, large: bool = False) -> None:
    """Draw a recognizable, intentionally simulated voice-to-text app result."""
    w, h = width, width * (0.62 if large else 0.78)
    x, y = cx - w / 2, cy - h / 2
    p = ramp(progress, 0.0, 0.85)
    cr.set_source_rgba(0.03, 0.06, 0.12, alpha * 0.88 * p)
    cr.rectangle(x, y, w, h)
    cr.fill()
    cr.set_source_rgba(*color, alpha * p)
    cr.set_line_width(3 * unit)
    cr.rectangle(x, y, w, h)
    cr.stroke()
    _label(cr, "VOICE / TEXT", x + w * 0.18, y + h * 0.18, 16 * unit, GOLD, alpha * p)
    # microphone button, waveform, transcript area, and a completed check mark
    cr.arc(x + w * 0.18, y + h * 0.49, min(w, h) * 0.13, 0, 2 * math.pi)
    cr.set_source_rgba(*RED, alpha * ramp(progress, 0.18, 0.58))
    cr.fill()
    wave = [(x + w * 0.34, y + h * 0.50), (x + w * 0.43, y + h * 0.40),
            (x + w * 0.52, y + h * 0.55), (x + w * 0.61, y + h * 0.43),
            (x + w * 0.70, y + h * 0.50)]
    _partial_line(cr, wave, ramp(progress, 0.28, 0.72), 3 * unit, RED, alpha)
    for row, frac in enumerate((0.72, 0.58, 0.66)):
        yy = y + h * (0.68 + row * 0.09)
        _partial_line(cr, [(x + w * 0.10, yy), (x + w * (0.10 + frac * 0.78), yy)],
                      ramp(progress, 0.48 + row * 0.08, 0.86 + row * 0.08),
                      2.5 * unit, color, alpha)
    if progress > 0.78:
        k = ramp(progress, 0.78, 1.0)
        _partial_line(cr, [(x + w * 0.82, y + h * 0.18), (x + w * 0.86, y + h * 0.23),
                           (x + w * 0.94, y + h * 0.12)], k, 3 * unit, (0.35, 1.0, 0.58), alpha)


def _semantic_motif(raw: str, src: dict, labels: list[str], lang: str) -> str:
    """Correct a visually plausible but semantically wrong generated motif."""
    return correct_motif(raw, src, labels, lang)


def price_state_phase(local: float, state: dict, duration: float) -> str:
    """Return the narration-anchored phase used by the price renderer."""
    event_at = min(duration, max(0.0, float(state.get("event_at", duration * 0.60))))
    outcome_at = min(duration, max(event_at, float(state.get("outcome_at", duration * 0.82))))
    if local < event_at:
        return "volatility"
    if local < outcome_at:
        return "shock"
    return "conditional_drop"


def price_state_points(width: float, height: float) -> list[tuple[float, float]]:
    """Relative price path: pre-shock fluctuation, then one downward move and hold."""
    return [(0.0, 0.0), (width * 0.20, -height * 0.05),
            (width * 0.38, height * 0.04), (width * 0.53, -height * 0.09),
            (width * 0.66, -height * 0.03), (width * 0.78, -height * 0.16),
            (width * 0.90, height * 0.16), (width, height * 0.16)]


def _draw_price_state(film, cr, plan: dict, state: dict, t: float, start: float, end: float) -> None:
    """Show one price entity moving from volatility into a conditional drop.

    The lower state is deliberately held; there is no recovery checkmark or
    profit cue because the narration only says an asset *may* fall in panic.
    """
    local = max(0.0, min(end - start, t - start))
    duration = max(0.1, end - start)
    p = ramp(local / duration, 0.03, 0.92)
    alpha = ramp(local, 0.15, 0.85)
    x0 = film.W * (0.52 if film.portrait else 0.58)
    # Keep the semantic diagram in the upper sky band: the subtitle panel owns
    # the lower band, while the robot and props own the horizon band.
    y0 = film.ground - film.height * (0.85 if film.portrait else 0.77)
    width = film.W * (0.34 if film.portrait else 0.24)
    height = film.height * (0.25 if film.portrait else 0.32)
    base = y0 + height * 0.42
    points = [(x0 + px, base + py) for px, py in price_state_points(width, height)]
    event_at = min(duration, max(0.0, float(state.get("event_at", duration * 0.60))))
    outcome_at = min(duration, max(event_at, float(state.get("outcome_at", duration * 0.82))))
    wave_progress = min(1.0, local / max(event_at, 0.1)) if local < event_at else 1.0
    drop_progress = ramp(local, outcome_at, min(duration, outcome_at + 0.9))
    cr.save()
    # Before the outcome anchor, only the pre-shock price path is drawn.  This
    # prevents a second, still-rising curve from surviving beside the drop.
    _partial_line(cr, points[:6], wave_progress, 6 * film.u, INK, alpha)
    _partial_line(cr, points[5:], drop_progress, 8 * film.u, RED, alpha)
    phase = price_state_phase(local, state, duration)
    if phase == "volatility":
        label = state.get("initial_state", "价格波动")
        colour = GOLD
    elif phase == "shock":
        label = state.get("change_condition", "恐慌冲击")
        colour = RED
    else:
        label = state.get("subsequent_state", "可能下跌")
        colour = GOLD
    _label(cr, state.get("display", "价格线"), x0 + width * 0.06, base - height * 0.30,
           27 * film.u, GOLD, alpha)
    label_colour = colour if len(colour) == 4 else (*colour, 1.0)
    _label(cr, label, x0 + width * 0.52, base + height * 0.62,
           24 * film.u, label_colour, alpha)
    # The event marker is a warning, not a success icon.
    if local >= outcome_at:
        bx, by = points[6]
        cr.arc(bx, by, 17 * film.u, 0, 2 * math.pi)
        cr.set_source_rgba(*RED, alpha * drop_progress)
        cr.set_line_width(4 * film.u)
        cr.stroke()
    cr.restore()


def _draw_object_state(film, cr, plan: dict, t: float, start: float, end: float) -> None:
    """Draw one recognizable artifact moving through generic states.

    This is intentionally a small adapter over the existing SVG/Cairo primitives,
    not a new scene system.  It gives ``object_state`` a real renderer path while
    keeping the artifact vocabulary supplied by the director plan.
    """
    if not plan or end <= start:
        return
    local = max(0.0, min(end - start, t - start))
    duration = end - start
    progress = local / max(duration, 0.1)
    reveal_at = float(plan.get("reveal_at", 0.2))
    alpha = ramp(local, reveal_at, min(duration, reveal_at + 0.7))
    if alpha <= 0:
        return
    # Keep the state artifact inside the portrait safe area even when the
    # legacy Robot camera is close on the left-side character.
    x0 = film.W * (0.52 if film.portrait else 0.58)
    y0 = film.ground - film.height * (0.84 if film.portrait else 0.78)
    width = film.W * (0.34 if film.portrait else 0.24)
    color = plan.get("color", INK)
    state = plan.get("state_model") or {}
    if state.get("entity") == "asset_price":
        _draw_price_state(film, cr, plan, state, t, start, end)
        return
    labels = list(plan.get("state_labels") or plan.get("labels") or [])
    labels = (labels + ["状态变化", "结果"])[:3]
    cx = x0 + width * 0.50
    cy = y0 + film.height * 0.08
    # The same artifact remains on screen; its internal structure changes after
    # the deficiency marker, rather than replacing it with an unrelated icon.
    p = ramp(progress, 0.04, 0.90)
    stage = 0 if p < 0.34 else (1 if p < 0.68 else 2)
    artifact_x = x0 + width * (0.14 + 0.72 * p)
    artifact_y = cy + 18 * math.sin(p * math.pi) * film.u
    size = width * 0.18
    cr.save()
    cr.set_line_width(4 * film.u)
    cr.set_source_rgba(*color, alpha)
    cr.arc(artifact_x, artifact_y, size * 0.56, 0, 2 * math.pi)
    cr.stroke()
    if stage == 0:
        _partial_line(cr, [(artifact_x - size * 0.32, artifact_y - size * 0.10),
                           (artifact_x + size * 0.25, artifact_y + size * 0.16)],
                      1.0, 4 * film.u, RED, alpha)
        _label(cr, labels[0], artifact_x, artifact_y + size * 0.95, 24 * film.u, GOLD, alpha)
    elif stage == 1:
        _partial_line(cr, [(artifact_x - size * 0.32, artifact_y - size * 0.18),
                           (artifact_x + size * 0.30, artifact_y - size * 0.18),
                           (artifact_x + size * 0.30, artifact_y + size * 0.22)],
                      1.0, 4 * film.u, RED, alpha)
        cr.arc(artifact_x, artifact_y, size * 0.75, 0, 2 * math.pi)
        cr.set_source_rgba(*RED, alpha * 0.75)
        cr.stroke()
        _label(cr, labels[1], artifact_x, artifact_y + size * 0.95, 24 * film.u, GOLD, alpha)
    else:
        _partial_line(cr, [(artifact_x - size * 0.34, artifact_y),
                           (artifact_x - size * 0.08, artifact_y + size * 0.24),
                           (artifact_x + size * 0.38, artifact_y - size * 0.28)],
                      1.0, 5 * film.u, (0.35, 1.0, 0.58), alpha)
        _label(cr, labels[2], artifact_x, artifact_y + size * 0.95, 24 * film.u, GOLD, alpha)
    # A single path documents movement of the same artifact, not a relationship
    # between unrelated nodes.
    _partial_line(cr, [(x0 + width * 0.08, cy), (x0 + width * 0.92, cy)],
                  p, 3 * film.u, color, alpha * 0.45)
    cr.restore()


def draw_strategy(film, cr, plan: dict, strategy: str, t: float, start: float, end: float) -> dict:
    """Dispatch a director strategy to an existing renderer and return trace data."""
    if strategy == "informational_diagram":
        draw(film, cr, plan, t, start, end)
        return {"strategy": strategy, "renderer": "robotfilm.svg_diagrams.draw",
                "parameters": {"kind": plan.get("kind"), "motif": plan.get("motif"),
                               "labels": plan.get("labels", [])}}
    if strategy == "object_state":
        _draw_object_state(film, cr, plan, t, start, end)
        return {"strategy": strategy, "renderer": "robotfilm.svg_diagrams._draw_object_state",
                "parameters": {"state_labels": plan.get("state_labels", plan.get("labels", [])),
                               "primary_subject": plan.get("primary_subject", "")}}
    # The legacy Robot scene has no independent contextual-demo renderer.  Keep
    # the existing diagram as an explicit, reviewable fallback rather than
    # silently pretending to have rendered a contextual scene.
    draw(film, cr, plan, t, start, end)
    return {"strategy": strategy, "renderer": "robotfilm.svg_diagrams.draw (fallback)",
            "parameters": {"unsupported": "contextual_demonstration"}}


def _draw_fde_semantic(cr, motif: str, x0: float, y0: float, width: float,
                       height: float, reveal: float, color, alpha: float, unit: float,
                       labels: list[str]) -> None:
    """Show the FDE claim as objects and relationships, not decorative motion.

    The phone-safe panel has three visual roles: technical capability, the FDE
    handoff, and the operating/business result. Labels are deliberately sparse;
    the icons carry the object identity and the arrows carry the relationship.
    """
    labels = (labels + ["业务结果"])[:2]
    if motif == "fde_loop":
        cx, cy = x0 + width * 0.50, y0 + height * 0.38
        radius = min(width * 0.28, height * 0.30)
        nodes = [(cx, cy - radius, "brain"), (cx + radius, cy, "building-skyscraper"),
                 (cx, cy + radius, "tools"), (cx - radius, cy, "repeat")]
        p = ramp(reveal, 0.0, 0.8)
        for i, ((ax, ay, icon), (bx, by, _)) in enumerate(zip(nodes, nodes[1:] + nodes[:1])):
            _arrow(cr, ax, ay, bx, by, ramp(p, i * 0.14, 0.55 + i * 0.12), RED, alpha, 3.5 * unit)
        for i, (nx, ny, icon) in enumerate(nodes):
            _icon(cr, icon, nx, ny, width * 0.18, ramp(p, i * 0.12, 0.55 + i * 0.12),
                  color if i != 1 else RED, alpha)
        _label(cr, labels[0], cx, cy - radius - width * 0.12, 22 * unit, GOLD, alpha)
        _label(cr, labels[1], cx + radius * 0.72, cy + radius + width * 0.10, 22 * unit, GOLD, alpha)
        return

    if motif == "fde_compare":
        left, right = x0 + width * 0.20, x0 + width * 0.80
        cy = y0 + height * 0.40
        p = ramp(reveal, 0.0, 0.8)
        _icon(cr, "tools", left, cy, width * 0.22, p, color, alpha)
        _icon(cr, "briefcase", right, cy, width * 0.22, p, RED, alpha)
        _arrow(cr, left + width * 0.14, cy, right - width * 0.14, cy, ramp(p, 0.25, 0.85), RED, alpha, 4 * unit)
        _icon(cr, "target", x0 + width * 0.50, cy, width * 0.14, ramp(p, 0.55, 1.0), GOLD[:3], alpha)
        _label(cr, labels[0], left, cy + width * 0.20, 22 * unit, WHITE, alpha)
        _label(cr, labels[1], right, cy + width * 0.20, 22 * unit, GOLD, alpha)
        _label(cr, "FDE", x0 + width * 0.50, cy - width * 0.16, 20 * unit, GOLD, alpha)
        return

    if motif == "fde_gap":
        left, right = x0 + width * 0.18, x0 + width * 0.82
        cy = y0 + height * 0.40
        p = ramp(reveal, 0.0, 0.75)
        _icon(cr, "brain", left, cy, width * 0.24, p, color, alpha)
        _icon(cr, "building-skyscraper", right, cy, width * 0.24, ramp(p, 0.18, 0.9), RED, alpha)
        _arrow(cr, left + width * 0.15, cy, right - width * 0.15, cy, ramp(p, 0.25, 0.65), RED, alpha, 4 * unit)
        _icon(cr, "tools", x0 + width * 0.50, cy, width * 0.16, ramp(p, 0.40, 0.9), GOLD[:3], alpha)
        _label(cr, labels[0], left, cy + width * 0.20, 22 * unit, WHITE, alpha)
        _label(cr, labels[1], right, cy + width * 0.20, 22 * unit, GOLD, alpha)
        _label(cr, "FDE", x0 + width * 0.50, cy - width * 0.15, 20 * unit, GOLD, alpha)
        return

    # fde_pipeline / fde_result: capability -> integration -> operating result.
    xs = [x0 + width * 0.17, x0 + width * 0.50, x0 + width * 0.83]
    cy = y0 + height * 0.40
    icons = ("brain", "tools", "target")
    p = ramp(reveal, 0.0, 0.82)
    for i, icon in enumerate(icons):
        _icon(cr, icon, xs[i], cy, width * 0.20, ramp(p, i * 0.18, 0.58 + i * 0.15),
              color if i < 2 else RED, alpha)
        if i < 2:
            _arrow(cr, xs[i] + width * 0.12, cy, xs[i + 1] - width * 0.12, cy,
                   ramp(p, 0.20 + i * 0.18, 0.68 + i * 0.15), RED, alpha, 3.5 * unit)
    _label(cr, labels[0], xs[0], cy + width * 0.20, 21 * unit, WHITE, alpha)
    _label(cr, "FDE", xs[1], cy - width * 0.15, 20 * unit, GOLD, alpha)
    _label(cr, labels[1], xs[2], cy + width * 0.20, 21 * unit, GOLD, alpha)


def draw(film, cr, plan: dict, t: float, start: float, end: float) -> None:
    """Draw one diagram in the sky/world layer of the current Robot shot."""
    if not plan or end <= start:
        return
    local = t - start
    reveal_at = float(plan.get("reveal_at", 0.35))
    hold_until = min(end - start, float(plan.get("hold_until", end - start)))
    reveal = ramp(local, reveal_at, min(reveal_at + 1.0, max(reveal_at + 0.35, hold_until)))
    fade = 1 - ramp(local, max(reveal_at, hold_until - 0.45), hold_until + 0.18)
    alpha = reveal * fade * 0.95
    keyword_windows = plan.get("keyword_windows") or []
    if keyword_windows:
        # The diagram is visible only while a matching subtitle keyword is
        # being spoken, with a short lead/lag fade instead of a full-shot hold.
        keyword_alpha = 0.0
        for window_start, window_end in keyword_windows:
            keyword_alpha = max(keyword_alpha,
                                 ramp(local, float(window_start) - 0.12, float(window_start) + 0.10) *
                                 (1 - ramp(local, float(window_end) - 0.12, float(window_end) + 0.16)))
        alpha *= keyword_alpha
    if alpha <= 0:
        return
    # Portrait diagrams are a narrow upper-band companion to the subject, not
    # a landscape card squeezed into a phone frame.
    width = film.W * (0.29 if film.portrait else 0.28)
    # Keep diagrams consistently to the robot's right.  The previous
    # left/right auto-placement could put the diagram behind the robot when a
    # prop occupied the right side, which made the layer feel like an overlap.
    # A narrower landscape card leaves a reliable gap beside the robot.
    x0 = film.W * (0.60 if film.portrait else 0.58)
    y0 = film.ground - film.height * (1.05 if film.portrait else 0.83)
    card_h = film.height * (0.27 if film.portrait else 0.38)
    color = plan.get("color", INK)
    labels = plan.get("labels") or [""]
    kind = plan.get("kind", "flow")
    motif = plan.get("motif", "generic")
    if motif.startswith("fde_"):
        _draw_fde_semantic(cr, motif, x0, y0, width, card_h, reveal, color, alpha, film.u, labels)
        return
    _diagram_card(cr, x0 - width * 0.06, y0 - film.height * (0.06 if film.portrait else 0.10),
                  width * 1.06, card_h, alpha, film.u)
    cr.save()
    if motif == "price_labeled_wave":
        _semantic_price_wave(cr, x0, y0, width, film.height * 0.28, reveal,
                             color, alpha, film.u, labels)
    elif motif == "value_drivers_sequence":
        # These are independent evidence cards. They replace the old arrow chain
        # so demand, scarcity, and output are not falsely presented as a pipeline.
        phase_starts = plan.get("phase_starts") or [3.67, 5.75, 7.95]
        phase = 0
        for idx, phase_start in enumerate(phase_starts[:3]):
            if local >= float(phase_start):
                phase = idx
        phase_progress = ramp(local, float(phase_starts[phase]), float(phase_starts[phase]) + 0.9)
        card_x = x0 + width * 0.04
        card_y = y0 - film.height * 0.02
        if phase == 0:
            _semantic_order_queue(cr, card_x, card_y, width * 0.88, width * 0.54,
                                  phase_progress, color, alpha, film.u,
                                  labels[0] if labels else "需求")
        elif phase == 1:
            _semantic_inventory(cr, card_x, card_y, width * 0.88, width * 0.54,
                                phase_progress, color, alpha, film.u,
                                labels[1] if len(labels) > 1 else "稀缺性")
        else:
            _semantic_output(cr, card_x, card_y, width * 0.88, width * 0.54,
                             phase_progress, color, alpha, film.u,
                             labels[2] if len(labels) > 2 else "持续创造")
    elif motif == "order_queue":
        _semantic_order_queue(cr, x0 + width * 0.04, y0 - film.height * 0.02,
                              width * 0.88, width * 0.54, reveal, color, alpha,
                              film.u, labels[0] if labels else "需求")
    elif motif == "limited_inventory":
        _semantic_inventory(cr, x0 + width * 0.04, y0 - film.height * 0.02,
                            width * 0.88, width * 0.54, reveal, color, alpha,
                            film.u, labels[0] if labels else "稀缺性")
    elif motif == "visible_output":
        _semantic_output(cr, x0 + width * 0.04, y0 - film.height * 0.02,
                         width * 0.88, width * 0.54, reveal, color, alpha,
                         film.u, labels[0] if labels else "持续创造")
    elif motif == "terminal_door":
        door_x, door_y = x0 + width * 0.18, y0 + film.height * 0.05
        p = ramp(reveal, 0.0, 0.65)
        _icon(cr, "door", door_x, door_y, width * 0.34, p, color, alpha)
        _icon(cr, "tool", door_x + width * 0.55, door_y, width * 0.25, ramp(reveal, 0.22, 0.85), RED, alpha)
        _arrow(cr, door_x + width * 0.20, door_y, door_x + width * 0.42, door_y,
               ramp(reveal, 0.3, 0.8), RED, alpha, 4 * film.u)
        _label(cr, labels[0], door_x, door_y + width * 0.20, 28 * film.u, GOLD, alpha)
        _label(cr, labels[-1], door_x + width * 0.55, door_y + width * 0.20, 28 * film.u, GOLD, alpha)
    elif motif == "computer_workshop":
        cx, cy = x0 + width * 0.28, y0 + film.height * 0.08
        p = ramp(reveal, 0.0, 0.8)
        _icon(cr, "device-mobile", cx, cy, width * 0.28, p, color, alpha)
        _icon(cr, "bulb", cx + width * 0.62, cy, width * 0.25, ramp(reveal, 0.2, 0.95), RED, alpha)
        _arrow(cr, cx + width * 0.18, cy, cx + width * 0.52, cy, ramp(reveal, 0.2, 0.75), RED, alpha, 4 * film.u)
        _label(cr, labels[0], cx, cy + width * 0.20, 27 * film.u, WHITE, alpha)
        _label(cr, labels[-1], cx + width * 0.62, cy + width * 0.20, 27 * film.u, GOLD, alpha)
    elif motif == "chat_wall":
        cx, cy = x0 + width * 0.18, y0 + film.height * 0.08
        _icon(cr, "message-circle", cx, cy, width * 0.25, ramp(reveal, 0.0, 0.55), color, alpha)
        _arrow(cr, cx + width * 0.16, cy, cx + width * 0.40, cy, ramp(reveal, 0.2, 0.7), RED, alpha, 4 * film.u)
        icons = ["tool", "bulb", "target"]
        for j, name in enumerate(icons):
            xx = x0 + width * (0.52 + j * 0.22)
            _icon(cr, name, xx, cy, width * 0.18, ramp(reveal, 0.35 + j * 0.12, 0.72 + j * 0.12), RED, alpha)
        _label(cr, labels[0], cx, cy + width * 0.19, 26 * film.u, GOLD, alpha)
        _label(cr, labels[-1], x0 + width * 0.72, cy + width * 0.19, 26 * film.u, GOLD, alpha)
    elif motif == "terminal_to_tool":
        # Keep the explanatory layer above world props (the Robot scene remains visible below).
        panel_x, panel_y = x0 + width * 0.02, y0 - film.height * 0.23
        panel_w, panel_h = width * 0.42, width * 0.30
        p = ramp(reveal, 0.0, 0.58)
        cr.set_line_width(4 * film.u)
        cr.set_source_rgba(*color, alpha * p)
        cr.rectangle(panel_x, panel_y, panel_w, panel_h)
        cr.stroke()
        for dot_x in (panel_x + panel_w * 0.08, panel_x + panel_w * 0.15, panel_x + panel_w * 0.22):
            cr.arc(dot_x, panel_y + panel_h * 0.12, 3.5 * film.u, 0, 2 * math.pi)
            cr.set_source_rgba(*RED, alpha * p)
            cr.fill()
        _label(cr, "CLI", panel_x + panel_w * 0.72, panel_y + panel_h * 0.15,
               22 * film.u, GOLD, alpha * p)
        for row, frac in enumerate((0.72, 0.56, 0.8)):
            yy = panel_y + panel_h * (0.34 + row * 0.19)
            _partial_line(cr, [(panel_x + panel_w * 0.10, yy),
                               (panel_x + panel_w * (0.10 + frac * 0.76), yy)],
                          ramp(reveal, 0.12 + row * 0.08, 0.62 + row * 0.08),
                          3 * film.u, RED if row == 0 else color, alpha)
        tool_x = x0 + width * 0.82
        tool_y = panel_y + panel_h * 0.5
        _arrow(cr, panel_x + panel_w, tool_y, tool_x - width * 0.13, tool_y,
               ramp(reveal, 0.38, 0.82), RED, alpha, 4 * film.u)
        _icon(cr, "tool", tool_x, tool_y, width * 0.25, ramp(reveal, 0.58, 1.0), RED, alpha)
        _label(cr, labels[0] if labels else "终端", panel_x + panel_w * 0.5,
               panel_y + panel_h * 0.88, 22 * film.u, GOLD, alpha)
        _label(cr, labels[-1] if labels else "工具", tool_x, tool_y + panel_h * 0.85,
               22 * film.u, GOLD, alpha)
    elif motif == "task_prompt":
        card_x, card_y = x0 + width * 0.04, y0 - film.height * 0.14
        card_w, card_h = width * 0.48, width * 0.25
        p = ramp(reveal, 0.0, 0.62)
        cr.set_source_rgba(0.02, 0.04, 0.10, alpha * 0.78 * p)
        cr.rectangle(card_x, card_y, card_w, card_h)
        cr.fill()
        cr.set_source_rgba(*color, alpha * p)
        cr.set_line_width(3 * film.u)
        cr.rectangle(card_x, card_y, card_w, card_h)
        cr.stroke()
        _label(cr, "任务", card_x + card_w * 0.14, card_y + card_h * 0.25, 22 * film.u, GOLD, alpha * p)
        for row, frac in enumerate((0.74, 0.56)):
            yy = card_y + card_h * (0.52 + row * 0.22)
            _partial_line(cr, [(card_x + card_w * 0.12, yy),
                               (card_x + card_w * (0.12 + frac * 0.78), yy)],
                          ramp(reveal, 0.18 + row * 0.12, 0.66 + row * 0.12),
                          3 * film.u, RED if row == 0 else color, alpha)
        _arrow(cr, card_x + card_w, card_y + card_h * 0.5, x0 + width * 0.80, card_y + card_h * 0.5,
               ramp(reveal, 0.42, 0.88), RED, alpha, 4 * film.u)
        _icon(cr, "tool", x0 + width * 0.84, card_y + card_h * 0.5, width * 0.24,
              ramp(reveal, 0.62, 1.0), color, alpha)
        _label(cr, labels[-1] if labels else "小工具", x0 + width * 0.84,
               card_y + card_h * 0.82, 22 * film.u, GOLD, alpha)
    elif motif == "voice_to_app":
        cx, cy = x0 + width * 0.12, y0 - film.height * 0.12
        _icon(cr, "microphone", cx, cy, width * 0.20, ramp(reveal, 0.0, 0.45), color, alpha)
        _arrow(cr, cx + width * 0.14, cy, x0 + width * 0.47, cy,
               ramp(reveal, 0.22, 0.58), RED, alpha, 4 * film.u)
        code_x, code_y = x0 + width * 0.44, cy - width * 0.14
        cr.set_source_rgba(0.02, 0.04, 0.10, alpha * 0.72)
        cr.rectangle(code_x, code_y, width * 0.27, width * 0.28)
        cr.fill()
        cr.set_source_rgba(*RED, alpha)
        cr.set_line_width(3 * film.u)
        cr.rectangle(code_x, code_y, width * 0.27, width * 0.28)
        cr.stroke()
        for row, frac in enumerate((0.72, 0.48, 0.62)):
            yy = code_y + width * (0.08 + row * 0.07)
            _partial_line(cr, [(code_x + width * 0.04, yy),
                               (code_x + width * (0.04 + frac * 0.20), yy)],
                          ramp(reveal, 0.42 + row * 0.08, 0.78 + row * 0.08),
                          2.5 * film.u, color, alpha)
        _arrow(cr, code_x + width * 0.27, cy, x0 + width * 0.84, cy,
               ramp(reveal, 0.62, 0.90), RED, alpha, 4 * film.u)
        _app_card(cr, x0 + width * 0.70, cy, width * 0.28, reveal, color, alpha, film.u)
    elif motif == "app_result":
        _app_card(cr, x0 + width * 0.36, y0 - film.height * 0.13, width * 0.52,
                  reveal, color, alpha, film.u, large=True)
        _label(cr, labels[-1] if labels else "可以使用的软件", x0 + width * 0.55,
               y0 + width * 0.08, 22 * film.u, GOLD, alpha)
    elif motif == "audio_to_text":
        cx, cy = x0 + width * 0.15, y0 + film.height * 0.08
        _icon(cr, "microphone", cx, cy, width * 0.22, ramp(reveal, 0.0, 0.55), color, alpha)
        wave = [(cx + width * 0.16, cy), (cx + width * 0.25, cy - 20 * film.u),
                (cx + width * 0.34, cy + 18 * film.u), (cx + width * 0.43, cy - 10 * film.u)]
        _partial_line(cr, wave, ramp(reveal, 0.15, 0.7), 4 * film.u, RED, alpha)
        _arrow(cr, cx + width * 0.43, cy, cx + width * 0.64, cy, ramp(reveal, 0.38, 0.85), RED, alpha, 4 * film.u)
        _icon(cr, "file-text", cx + width * 0.78, cy, width * 0.24, ramp(reveal, 0.6, 1.0), color, alpha)
        _label(cr, labels[0], cx, cy + width * 0.19, 25 * film.u, WHITE, alpha)
        _label(cr, labels[-1], cx + width * 0.78, cy + width * 0.19, 25 * film.u, GOLD, alpha)
    elif motif == "idea_to_tool":
        cx, cy = x0 + width * 0.18, y0 + film.height * 0.08
        _icon(cr, "bulb", cx, cy, width * 0.24, ramp(reveal, 0.0, 0.55), RED, alpha)
        _arrow(cr, cx + width * 0.16, cy, cx + width * 0.62, cy, ramp(reveal, 0.2, 0.8), RED, alpha, 4 * film.u)
        _icon(cr, "tool", cx + width * 0.80, cy, width * 0.25, ramp(reveal, 0.55, 1.0), color, alpha)
        _label(cr, labels[0], cx, cy + width * 0.19, 26 * film.u, GOLD, alpha)
        _label(cr, labels[-1], cx + width * 0.80, cy + width * 0.19, 26 * film.u, GOLD, alpha)
    elif kind == "comparison_split":
        _draw_comparison(cr, x0, y0, width, film.height * 0.28,
                         color, alpha, film.u, labels)
    elif kind in {"question_triad", "triad_sort"}:
        _draw_triad(cr, x0, y0, width, film.height * 0.30,
                    color, alpha, film.u, labels, plan.get("focus_index"))
    elif kind == "questions":
        for i, label in enumerate(labels[:2]):
            yy = y0 + i * film.height * 0.11
            p = ramp(reveal, i * 0.18, min(1.0, 0.45 + i * 0.18))
            _icon(cr, "question-mark", x0 + width * 0.18, yy, width * 0.22, p, color, alpha)
            _label(cr, label, x0 + width * 0.42, yy + 8, 30 * film.u, GOLD, alpha * p)
    elif kind == "cycle":
        cx, cy = x0 + width * 0.48, y0 + film.height * 0.10
        radius = min(width * 0.32, film.height * 0.13)
        p = ramp(reveal, 0.0, 0.9)
        cr.set_source_rgba(*color, alpha)
        cr.set_line_width(5 * film.u)
        cr.arc(cx, cy, radius, -math.pi * 0.85, -math.pi * 0.85 + math.pi * 1.75 * p)
        cr.stroke()
        _icon(cr, "repeat", cx, cy, radius * 0.9, p, color, alpha)
        for i, label in enumerate(labels[:3]):
            angle = -math.pi * 0.7 + i * math.pi * 0.65
            _label(cr, label, cx + math.cos(angle) * radius * 1.4, cy + math.sin(angle) * radius * 1.4,
                   27 * film.u, GOLD, alpha * ramp(p, 0.35 + i * 0.12, 0.65 + i * 0.12))
    elif kind == "trend":
        base = y0 + film.height * 0.22
        pts = [(x0, base), (x0 + width * 0.35, base - film.height * 0.08),
               (x0 + width * 0.62, base - film.height * 0.05), (x0 + width, base - film.height * 0.19)]
        _partial_line(cr, pts, reveal, 5 * film.u, color, alpha)
        _icon(cr, "trending-up", x0 + width * 0.78, base - film.height * 0.12, width * 0.22, reveal, color, alpha)
        _label(cr, labels[0], x0 + width * 0.16, base + 34 * film.u, 28 * film.u, GOLD, alpha)
    else:
        count = min(2, max(1, len(labels)))
        gap = width / max(1, count - 1)
        icons = plan.get("icons") or ["bulb"]
        for i in range(count):
            cx = x0 + gap * i
            p = ramp(reveal, i * 0.18, min(1.0, 0.45 + i * 0.18))
            _icon(cr, icons[i % len(icons)], cx, y0, width * 0.20, p, color, alpha)
            if i < count - 1:
                _arrow(cr, cx + width * 0.12, y0, cx + gap - width * 0.12, y0,
                       ramp(reveal, 0.18 + i * 0.18, 0.65 + i * 0.18), RED, alpha, 4 * film.u)
            _label(cr, labels[i % len(labels)], cx, y0 + width * 0.18, 27 * film.u,
                   GOLD if i == count - 1 else WHITE, alpha * p)
    cr.restore()
