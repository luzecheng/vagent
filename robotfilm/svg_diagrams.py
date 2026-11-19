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
            shown_labels = [_shown(x) for x in labels[:3]]
            return_plan = {"kind": structured.get("kind", "flow"),
                           "motif": _semantic_motif(structured.get("motif", "generic"), src, shown_labels, lang),
                           "labels": shown_labels,
                           "color": RED if index % 2 else INK,
                           "icons": icons[:3],
                           "phase_starts": structured.get("phase_starts"),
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
        labels = [_shown(x) for x in labels if str(x).strip()][:3]
        if not labels:
            labels = [_shown(src.get("act") or shot.get("quote") or narration, 12)]
        plans[sid] = {"kind": kind, "motif": motif or "generic", "labels": labels, "color": RED if index % 2 else INK,
                      "icons": ["message-circle", "tool", "bulb"], **timing}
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
    if alpha <= 0:
        return
    x0 = film.W * (0.56 if film.portrait else 0.53)
    y0 = film.ground - film.height * (0.83 if film.portrait else 0.78)
    width = film.W * (0.34 if film.portrait else 0.28)
    color = plan.get("color", INK)
    labels = plan.get("labels") or [""]
    kind = plan.get("kind", "flow")
    motif = plan.get("motif", "generic")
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
    elif kind == "questions":
        for i, label in enumerate(labels[:3]):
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
        count = min(3, max(2, len(labels)))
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
